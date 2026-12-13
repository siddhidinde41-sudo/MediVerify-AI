"""Flask entry point for the MediVerify medicine authentication demo."""

import os
import secrets
import uuid
from io import BytesIO
from functools import wraps
from math import isfinite

import cv2
from flask import Flask, jsonify, redirect, render_template, request, send_file, session, url_for
from flask_cors import CORS
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from config import (
    ALLOWED_EXTENSIONS,
    CORS_ORIGINS,
    FLASK_ENV,
    MAX_CONTENT_LENGTH,
    SECRET_KEY,
    UPLOAD_FOLDER,
)
from database.db import get_db_connection, row_to_dict
from database.init_db import initialize_database
from modules.ai_predictor import extract_features, predict
from modules.barcode_module import decode_barcode
from modules.info_extractor import extract_medicine_info
from modules.medicine_intelligence import analyze_medicine_fields
from modules.ocr_module import extract_text, image_blur_score
from modules.verification import verify_medicine


app = Flask(__name__)
app.config.update(
    SECRET_KEY=SECRET_KEY,
    MAX_CONTENT_LENGTH=MAX_CONTENT_LENGTH,
    UPLOAD_FOLDER=UPLOAD_FOLDER,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=FLASK_ENV == "production",
)
if CORS_ORIGINS:
    CORS(app, origins=CORS_ORIGINS, supports_credentials=True)
if app.config["SECRET_KEY"] is None:
    raise RuntimeError("MEDIVERIFY_SECRET_KEY must be set in production.")
initialize_database()
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


@app.before_request
def protect_state_changing_requests():
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"} or app.config.get("TESTING"):
        return None
    supplied = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token")
    if not supplied or supplied != session.get("csrf_token"):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Invalid or missing CSRF token."}), 403
        return "Invalid or missing CSRF token.", 403
    return None


@app.context_processor
def inject_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return {"csrf_token": session["csrf_token"]}

with get_db_connection() as connection:
    has_users = connection.execute("SELECT EXISTS(SELECT 1 FROM users)").fetchone()[0]
    has_medicines = connection.execute("SELECT EXISTS(SELECT 1 FROM medicines)").fetchone()[0]
if not has_users or not has_medicines:
    from database.seed_medicines import seed_database

    seed_database()


def login_required(view):
    """Protect an HTML view and redirect anonymous users to the login screen."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def api_login_required(view):
    """Protect a JSON endpoint and return the API's documented 401 response."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify({"error": "Authentication required."}), 401
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    """Require an authenticated administrator for management operations."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify({"error": "Authentication required."}), 401
        if session.get("role") != "admin":
            return jsonify({"error": "Administrator access is required."}), 403
        return view(*args, **kwargs)
    return wrapped


def _json_error(error, status=500):
    return jsonify({"error": str(error)}), status


def _allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def _save_upload(file_storage):
    """Validate an image upload and save it under a random, safe filename."""
    filename = secure_filename(file_storage.filename or "")
    if not filename or not _allowed_file(filename):
        raise ValueError("Upload a PNG, JPG, JPEG, BMP, TIF, or TIFF image.")
    if file_storage.mimetype and not file_storage.mimetype.startswith("image/"):
        raise ValueError("The uploaded file must be an image.")
    file_storage.stream.seek(0, os.SEEK_END)
    file_size = file_storage.stream.tell()
    file_storage.stream.seek(0)
    if file_size >= 10 * 1024 * 1024:
        raise ValueError("Image size must be under 10 MB.")
    extension = filename.rsplit(".", 1)[1].lower()
    destination_name = f"{uuid.uuid4().hex}.{extension}"
    destination = os.path.join(app.config["UPLOAD_FOLDER"], destination_name)
    file_storage.save(destination)
    image = cv2.imread(destination)
    if image is None:
        os.remove(destination)
        raise ValueError("The uploaded image could not be decoded.")
    try:
        relative_path = os.path.relpath(destination, os.path.dirname(__file__))
    except ValueError:
        relative_path = os.path.join(os.path.basename(app.config["UPLOAD_FOLDER"]), destination_name)
    return destination, relative_path.replace("\\", "/"), image


def _severity_for(result):
    return {
        "genuine": "success",
        "fake": "danger",
        "suspicious": "warning",
        "unknown": "info",
    }.get(result, "info")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if session.get("user_id"):
            return redirect(url_for("dashboard"))
        return render_template("login.html")
    try:
        identifier = (request.form.get("identifier") or request.form.get("email") or "").strip().lower()
        password = request.form.get("password", "")
        with get_db_connection() as connection:
            user = connection.execute(
                "SELECT * FROM users WHERE lower(email) = ? OR lower(username) = ? LIMIT 1",
                (identifier, identifier),
            ).fetchone()
        if not user or not check_password_hash(user["password_hash"], password):
            return render_template("login.html", error="Invalid email or password."), 401
        session.clear()
        session.update(user_id=user["id"], username=user["username"], role=user["role"])
        return redirect(url_for("dashboard"))
    except Exception:
        app.logger.exception("Login failed")
        return render_template("login.html", error="Unable to sign in right now."), 500


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        if session.get("user_id"):
            return redirect(url_for("dashboard"))
        return render_template("register.html")
    try:
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if len(username) < 2 or "@" not in email or len(password) < 8:
            return render_template(
                "register.html",
                error="Enter a name, valid email, and password with at least 8 characters.",
            ), 400
        with get_db_connection() as connection:
            connection.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                (username, email, generate_password_hash(password)),
            )
        return redirect(url_for("login", registered="1"))
    except Exception as error:
        app.logger.exception("Registration failed")
        if "UNIQUE constraint failed" in str(error):
            return render_template("register.html", error="That email is already registered."), 409
        return render_template("register.html", error="Unable to create the account."), 500


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def dashboard():
    return render_template("dashboard.html", active_page="dashboard")


@app.route("/verify")
@login_required
def verify_page():
    return render_template("verify.html", active_page="verify")


@app.route("/history")
@login_required
def history_page():
    return render_template("history.html", active_page="history")


@app.route("/medicines")
@login_required
def medicines_page():
    return render_template("medicines.html", active_page="medicines")


@app.route("/report-fake")
@login_required
def report_page():
    return render_template("report.html", active_page="report")


@app.errorhandler(413)
def request_too_large(_error):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Image size must be under 10 MB."}), 413
    return "Upload is too large. Maximum image size is 10 MB.", 413


@app.post("/api/upload")
@api_login_required
def upload_image():
    try:
        uploaded = request.files.get("image")
        if uploaded is None:
            return _json_error("Choose an image to upload.", 400)
        image_path, relative_path, image = _save_upload(uploaded)
        text, confidence = extract_text(image)
        info = extract_medicine_info(text)
        try:
            with get_db_connection() as connection:
                intelligence = analyze_medicine_fields(connection, info, confidence)
        except Exception:
            app.logger.exception("Medicine intelligence analysis failed after OCR")
            intelligence = None
        blur_score = image_blur_score(image)
        warning = "Image appears blurred; OCR results may be unreliable." if blur_score < 50 else ""
        if confidence == 0:
            warning = warning or "OCR returned no readable text. Check the image or Tesseract installation."
        return jsonify({
            "success": True,
            "text": text,
            "fields": info,
            "intelligence": intelligence,
            "intelligence_available": intelligence is not None,
            "ocr_confidence": confidence,
            "blur_score": round(blur_score, 2),
            "low_confidence": blur_score < 50 or confidence < 30,
            "warning": warning,
            "image_path": relative_path,
        })
    except ValueError as error:
        return _json_error(str(error), 400)
    except Exception:
        app.logger.exception("Image upload failed")
        return _json_error("Image processing failed.", 500)


@app.post("/api/medicine-intelligence")
@api_login_required
def medicine_intelligence():
    if not request.is_json:
        return _json_error("Request body must be JSON.", 400)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _json_error("Request body must be a JSON object.", 400)
    fields = data.get("fields")
    if not isinstance(fields, dict):
        return _json_error("The fields property must be an object.", 400)
    allowed_fields = {
        "medicine_name",
        "name",
        "batch_number",
        "manufacturer",
        "mfg_date",
        "expiry_date",
    }
    if any(key not in allowed_fields for key in fields):
        return _json_error("The fields object contains an unsupported field.", 400)
    if any(not isinstance(value, str) for value in fields.values()):
        return _json_error("Medicine label fields must be text.", 400)
    if any(len(value) > 300 for value in fields.values()):
        return _json_error("Medicine label fields must be 300 characters or fewer.", 400)
    try:
        confidence = float(data.get("ocr_confidence", 0))
        if not isfinite(confidence) or not 0 <= confidence <= 100:
            return _json_error("OCR confidence must be between 0 and 100.", 400)
    except (TypeError, ValueError):
        return _json_error("OCR confidence must be a number.", 400)

    try:
        with get_db_connection() as connection:
            result = analyze_medicine_fields(connection, fields, confidence)
        return jsonify(result)
    except Exception:
        app.logger.exception("Medicine intelligence request failed")
        return _json_error("Medicine catalogue matching is temporarily unavailable.", 503)


@app.post("/check")
@app.post("/api/check")
@api_login_required
def check_medicine():
    try:
        data = request.get_json(silent=True) or request.form.to_dict()
        if not isinstance(data, dict):
            return _json_error("Request body must be an object.", 400)
        name = data.get("name") or data.get("medicine_name")
        if not isinstance(name, str) or not name.strip():
            return _json_error("Medicine name is required.", 400)
        for field in ("batch_number", "manufacturer", "mfg_date", "expiry_date"):
            if field in data and not isinstance(data[field], str):
                return _json_error(f"{field.replace('_', ' ').capitalize()} must be text.", 400)
        try:
            ocr_confidence = max(0.0, min(float(data.get("ocr_confidence", 0)), 100.0))
        except (TypeError, ValueError):
            return _json_error("OCR confidence must be a number.", 400)
        with get_db_connection() as connection:
            verification = verify_medicine(connection, data)
            features = extract_features(
                verification,
                ocr_confidence,
                bool(data.get("barcode_present", False)),
            )
            ai_prediction = predict(features)
            result = verification["status"]
            confidence = 100.0 - verification["risk"]["score"]
            details = verification["details"]
            connection.execute(
                """INSERT INTO verifications
                   (user_id, medicine_name, batch_number, manufacturer, expiry_date,
                    result, severity, confidence, ocr_confidence, ai_status, image_path)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    session["user_id"],
                    name.strip(),
                    data.get("batch_number", "").strip(),
                    data.get("manufacturer", "").strip(),
                    data.get("expiry_date", "").strip(),
                    result,
                    verification["severity"],
                    confidence,
                    ocr_confidence,
                    ai_prediction["status"],
                    data.get("image_path") or None,
                ),
            )
        return jsonify({
            "status": result,
                "message": verification["message"],
            "confidence": confidence,
            "details": details,
            "risk": verification["risk"],
            "ai_prediction": ai_prediction,
            "ai_status": ai_prediction["status"],
            "name_match_score": verification["name_match_score"],
        })
    except Exception:
        app.logger.exception("Medicine verification failed")
        return _json_error("Medicine verification failed.", 500)


@app.post("/api/scan-barcode")
@api_login_required
def scan_barcode():
    try:
        uploaded = request.files.get("image")
        if uploaded is None:
            return _json_error("Choose an image containing a barcode.", 400)
        _, _, image = _save_upload(uploaded)
        decoded = decode_barcode(image)
        matches = []
        with get_db_connection() as connection:
            for item in decoded:
                row = connection.execute(
                    "SELECT * FROM medicines WHERE barcode = ?", (item["data"],)
                ).fetchone()
                matches.append({
                    "barcode": item["data"],
                    "type": item["type"],
                    "medicine": row_to_dict(row),
                })
        return jsonify({"barcodes": matches, "found": bool(matches)})
    except ValueError as error:
        return _json_error(str(error), 400)
    except Exception:
        app.logger.exception("Barcode scan failed")
        return _json_error("Barcode scanning failed.", 500)


@app.get("/api/dashboard")
@api_login_required
def dashboard_data():
    try:
        with get_db_connection() as connection:
            total_medicines = connection.execute("SELECT COUNT(*) AS n FROM medicines").fetchone()["n"]
            total_verifications = connection.execute(
                "SELECT COUNT(*) AS n FROM verifications WHERE user_id = ?",
                (session["user_id"],),
            ).fetchone()["n"]
            today_count = connection.execute(
                "SELECT COUNT(*) AS n FROM verifications WHERE user_id = ? AND date(created_at) = date('now', 'localtime')",
                (session["user_id"],),
            ).fetchone()["n"]
            week_count = connection.execute(
                "SELECT COUNT(*) AS n FROM verifications WHERE user_id = ? AND datetime(created_at) >= datetime('now', '-7 days')",
                (session["user_id"],),
            ).fetchone()["n"]
            breakdown = connection.execute(
                "SELECT severity, COUNT(*) AS count FROM verifications WHERE user_id = ? GROUP BY severity",
                (session["user_id"],),
            ).fetchall()
            status_breakdown = connection.execute(
                "SELECT result, COUNT(*) AS count FROM verifications WHERE user_id = ? GROUP BY result",
                (session["user_id"],),
            ).fetchall()
            categories = connection.execute(
                """SELECT c.name, COUNT(m.id) AS count FROM categories c
                   LEFT JOIN medicines m ON m.category = c.name
                   GROUP BY c.id ORDER BY count DESC, c.name"""
            ).fetchall()
            recent = connection.execute(
                "SELECT * FROM verifications WHERE user_id = ? ORDER BY datetime(created_at) DESC, id DESC LIMIT 5",
                (session["user_id"],),
            ).fetchall()
        results = {"success": 0, "danger": 0, "warning": 0}
        results.update({row["severity"]: row["count"] for row in breakdown if row["severity"] in results})
        return jsonify({
            "total_medicines": total_medicines,
            "total_verifications": total_verifications,
            "verifications_today": today_count,
            "this_week": week_count,
            "results": results,
            "status_counts": {row["result"]: row["count"] for row in status_breakdown},
            "categories": [dict(row) for row in categories],
            "recent": [dict(row) for row in recent],
        })
    except Exception:
        app.logger.exception("Dashboard data failed")
        return _json_error("Could not load dashboard data.", 500)


@app.get("/api/history")
@api_login_required
def history_data():
    try:
        search = request.args.get("search", "").strip()
        result = request.args.get("result", "").strip().lower()
        if result and result not in {"genuine", "fake", "suspicious", "unknown", "expired"}:
            return _json_error("Invalid result filter.", 400)
        query = "SELECT * FROM verifications WHERE user_id = ?"
        parameters = [session["user_id"]]
        if search:
            query += " AND (medicine_name LIKE ? OR batch_number LIKE ? OR manufacturer LIKE ?)"
            term = f"%{search}%"
            parameters.extend([term, term, term])
        if result:
            query += " AND result = ?"
            parameters.append(result)
        query += " ORDER BY datetime(created_at) DESC, id DESC LIMIT 500"
        with get_db_connection() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return jsonify({"verifications": [dict(row) for row in rows]})
    except Exception:
        app.logger.exception("History query failed")
        return _json_error("Could not load verification history.", 500)


@app.get("/api/verifications/<int:verification_id>/pdf")
@api_login_required
def verification_pdf(verification_id):
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas

        with get_db_connection() as connection:
            row = connection.execute(
                "SELECT * FROM verifications WHERE id = ? AND user_id = ?",
                (verification_id, session["user_id"]),
            ).fetchone()
        if row is None:
            return _json_error("Verification not found.", 404)

        output = BytesIO()
        pdf = canvas.Canvas(output, pagesize=letter)
        pdf.setTitle("MediVerify Verification Report")
        pdf.drawString(72, 740, "MediVerify Verification Report")
        pdf.drawString(72, 720, f"Report ID: {row['id']}")
        pdf.drawString(72, 700, f"Medicine: {row['medicine_name']}")
        pdf.drawString(72, 680, f"Batch: {row['batch_number'] or 'Not provided'}")
        pdf.drawString(72, 660, f"Manufacturer: {row['manufacturer'] or 'Not provided'}")
        pdf.drawString(72, 640, f"Expiry: {row['expiry_date'] or 'Not provided'}")
        pdf.drawString(72, 620, f"Rule-based decision: {row['result']}")
        pdf.drawString(72, 600, f"ML risk status: {row['ai_status']}")
        pdf.drawString(72, 580, f"OCR confidence: {row['ocr_confidence']}%")
        pdf.drawString(72, 560, "This report is a demo risk assessment, not proof of authenticity.")
        pdf.save()
        output.seek(0)
        return send_file(
            output,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"mediverify_report_{verification_id}.pdf",
        )
    except Exception:
        app.logger.exception("PDF report generation failed")
        return _json_error("Could not generate the verification report.", 500)


@app.route("/api/medicines", methods=["GET", "POST", "PUT", "DELETE"])
@app.route("/api/medicines/<int:medicine_id>", methods=["PUT", "DELETE"])
@api_login_required
def medicines_api(medicine_id=None):
    try:
        if request.method == "GET":
            search = request.args.get("search", "").strip()
            category = request.args.get("category", "").strip()
            query = "SELECT * FROM medicines WHERE 1 = 1"
            parameters = []
            if search:
                query += " AND (name LIKE ? OR generic_name LIKE ? OR manufacturer LIKE ? OR batch_number LIKE ?)"
                term = f"%{search}%"
                parameters.extend([term, term, term, term])
            if category:
                query += " AND category = ?"
                parameters.append(category)
            query += " ORDER BY name LIMIT 500"
            with get_db_connection() as connection:
                rows = connection.execute(query, parameters).fetchall()
                categories = connection.execute("SELECT name FROM categories ORDER BY name").fetchall()
            return jsonify({
                "medicines": [dict(row) for row in rows],
                "categories": [row["name"] for row in categories],
            })

        if session.get("role") != "admin":
            return _json_error("Administrator access is required.", 403)
        data = request.get_json(silent=True) or {}
        if request.method == "POST":
            required = ("name", "generic_name", "batch_number", "manufacturer", "category",
                        "mfg_date", "expiry_date", "barcode")
            if any(not str(data.get(field, "")).strip() for field in required):
                return _json_error("All medicine fields are required.", 400)
            with get_db_connection() as connection:
                cursor = connection.execute(
                    """INSERT INTO medicines
                       (name, generic_name, batch_number, manufacturer, category,
                        mfg_date, expiry_date, barcode, status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    tuple(data[field].strip() for field in required) + (data.get("status", "genuine"),),
                )
                created = connection.execute("SELECT * FROM medicines WHERE id = ?", (cursor.lastrowid,)).fetchone()
            return jsonify({"medicine": dict(created)}), 201

        medicine_id = medicine_id or data.get("id")
        if not medicine_id:
            return _json_error("Medicine id is required.", 400)
        if request.method == "PUT":
            fields = ("name", "generic_name", "batch_number", "manufacturer", "category",
                      "mfg_date", "expiry_date", "barcode", "status")
            if any(not str(data.get(field, "")).strip() for field in fields):
                return _json_error("All medicine fields are required.", 400)
            with get_db_connection() as connection:
                cursor = connection.execute(
                    """UPDATE medicines SET name=?, generic_name=?, batch_number=?, manufacturer=?,
                       category=?, mfg_date=?, expiry_date=?, barcode=?, status=? WHERE id=?""",
                    tuple(data[field].strip() for field in fields) + (medicine_id,),
                )
                if cursor.rowcount == 0:
                    return _json_error("Medicine not found.", 404)
            return jsonify({"success": True})
        with get_db_connection() as connection:
            cursor = connection.execute("DELETE FROM medicines WHERE id = ?", (medicine_id,))
            if cursor.rowcount == 0:
                return _json_error("Medicine not found.", 404)
        return jsonify({"success": True})
    except Exception as error:
        app.logger.exception("Medicine database operation failed")
        if "UNIQUE constraint failed" in str(error):
            return _json_error("A medicine with that barcode already exists.", 409)
        return _json_error("Medicine database operation failed.", 500)


@app.post("/api/report-fake")
@api_login_required
def report_fake():
    try:
        data = request.form.to_dict() if request.form else (request.get_json(silent=True) or {})
        name = data.get("medicine_name", "").strip()
        if not name:
            return _json_error("Medicine name is required.", 400)
        image_path = None
        uploaded = request.files.get("image")
        if uploaded and uploaded.filename:
            _, image_path, _ = _save_upload(uploaded)
        with get_db_connection() as connection:
            cursor = connection.execute(
                """INSERT INTO fake_reports
                   (user_id, medicine_name, batch_number, manufacturer, location, description, image_path)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    session["user_id"], name, data.get("batch_number", "").strip(),
                    data.get("manufacturer", "").strip(), data.get("location", "").strip(),
                    data.get("description", "").strip(), image_path,
                ),
            )
        return jsonify({"success": True, "report_id": cursor.lastrowid, "message": "Report submitted for review."}), 201
    except ValueError as error:
        return _json_error(str(error), 400)
    except Exception:
        app.logger.exception("Fake medicine report failed")
        return _json_error("Could not submit the report.", 500)


@app.get("/api/reports")
@api_login_required
def reports_data():
    try:
        with get_db_connection() as connection:
            if session.get("role") == "admin":
                reports = connection.execute(
                    """SELECT r.*, u.username FROM fake_reports r
                       JOIN users u ON u.id = r.user_id ORDER BY datetime(r.created_at) DESC LIMIT 500"""
                ).fetchall()
            else:
                reports = connection.execute(
                    """SELECT r.*, u.username FROM fake_reports r
                       JOIN users u ON u.id = r.user_id WHERE r.user_id = ?
                       ORDER BY datetime(r.created_at) DESC LIMIT 500""",
                    (session["user_id"],),
                ).fetchall()
        return jsonify({"reports": [dict(row) for row in reports]})
    except Exception:
        app.logger.exception("Fake reports query failed")
        return _json_error("Could not load reports.", 500)


@app.put("/api/reports/<int:report_id>")
@admin_required
def update_report_status(report_id):
    data = request.get_json(silent=True) or {}
    status = str(data.get("status", "")).strip().lower()
    if status not in {"pending", "reviewing", "confirmed", "rejected"}:
        return _json_error("Invalid report status.", 400)
    with get_db_connection() as connection:
        cursor = connection.execute(
            "UPDATE fake_reports SET status = ? WHERE id = ?",
            (status, report_id),
        )
    if cursor.rowcount == 0:
        return _json_error("Report not found.", 404)
    return jsonify({"success": True, "report_id": report_id, "status": status})


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "").lower() == "true")
