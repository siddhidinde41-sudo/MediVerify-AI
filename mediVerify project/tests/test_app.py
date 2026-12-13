"""Focused tests for MediVerify's pages, APIs, and core modules."""

from datetime import date, timedelta
from io import BytesIO
import os
import shutil
import subprocess
import sys
import time

import pytest
from PIL import Image, ImageDraw, ImageFont

import app as mediverify_app
from config import TESSERACT_CMD
from database.db import get_db_connection
from database.seed_medicines import seed_database
from modules.ai_predictor import extract_features, predict
from modules.info_extractor import extract_medicine_info
from modules.ocr_module import extract_text, preprocess_image


@pytest.fixture(scope="session", autouse=True)
def seeded_database():
    seed_database()


@pytest.fixture
def client():
    mediverify_app.app.config.update(TESTING=True, SECRET_KEY="test-secret")
    client = mediverify_app.app.test_client()
    with client.session_transaction() as session:
        with get_db_connection() as connection:
            user = connection.execute(
                "SELECT id, username, role FROM users WHERE email = ?",
                ("admin@mediverify.local",),
            ).fetchone()
        session.update(user_id=user["id"], username=user["username"], role=user["role"])
    return client


def png_upload(image=None, filename="label.png"):
    image = image or Image.new("RGB", (480, 240), "white")
    stream = BytesIO()
    image.save(stream, format="PNG")
    stream.seek(0)
    return {"image": (stream, filename)}


def test_tc01_dashboard_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Dashboard" in response.data


def test_tc02_valid_image_upload(client):
    response = client.post("/api/upload", data=png_upload(), content_type="multipart/form-data")
    assert response.status_code == 200, response.get_json()
    assert response.json["success"] is True
    assert "medicine_name" in response.json["fields"]
    assert "intelligence" in response.json


def test_tc03_ocr_clear_image_and_extractor():
    image = Image.new("RGB", (900, 400), "white")
    ImageDraw.Draw(image).text((40, 35), "Amoxicillin 500 mg Batch No: MV00000001", fill="black")
    processed = preprocess_image(image)
    assert processed.shape == (400, 900)
    text, confidence = extract_text(image)
    assert isinstance(text, str)
    assert 0 <= confidence <= 100
    fields = extract_medicine_info(
        "Amoxicillin 500 mg\nBatch No: MV00000001\nMfg by: Cipla\nMfg Date: 01/2025\nExp: 06/2027"
    )
    assert fields == {
        "medicine_name": "Amoxicillin 500 mg",
        "batch_number": "MV00000001",
        "manufacturer": "Cipla",
        "mfg_date": "01/2025",
        "expiry_date": "06/2027",
    }
    full_dates = extract_medicine_info(
        "Amoxicillin 500 mg\nMfg Date: 01/12/2025\nExpiry Date: 31/12/2027."
    )
    assert full_dates["mfg_date"] == "01/12/2025"
    assert full_dates["expiry_date"] == "31/12/2027"


def test_ocr_preserves_lines_for_field_extraction(monkeypatch):
    import pytesseract

    def image_to_data(*_args, **_kwargs):
        return {
            "text": [
                "Amoxicillin", "500", "mg", "Batch", "No:",
                "MV00000001", "Mfg", "Date:", "01/2025",
            ],
            "conf": ["90"] * 9,
            "block_num": [1] * 9,
            "par_num": [1] * 9,
            "line_num": [1, 1, 1, 2, 2, 2, 3, 3, 3],
        }

    monkeypatch.setattr(pytesseract, "image_to_data", image_to_data)
    text, _confidence = extract_text(Image.new("RGB", (480, 240), "white"))

    assert text == "Amoxicillin 500 mg\nBatch No: MV00000001\nMfg Date: 01/2025"
    fields = extract_medicine_info(text)
    assert fields["batch_number"] == "MV00000001"
    assert fields["mfg_date"] == "01/2025"


def test_generated_label_upload_runs_ocr_and_intelligence(client, tmp_path, monkeypatch):
    import pytesseract

    tesseract = TESSERACT_CMD if os.path.isfile(TESSERACT_CMD) else shutil.which("tesseract")
    if not tesseract:
        pytest.skip("Tesseract is not installed; generated-image OCR integration requires it.")
    pytesseract.pytesseract.tesseract_cmd = tesseract
    try:
        pytesseract.get_tesseract_version()
    except pytesseract.TesseractNotFoundError:
        pytest.skip("Tesseract is not executable in this environment.")

    try:
        font = ImageFont.load_default(size=64)
    except TypeError:
        font_paths = (
            (r"C:\Windows\Fonts\arial.ttf",)
            if os.name == "nt"
            else ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",)
        )
        font_path = next((path for path in font_paths if os.path.isfile(path)), None)
        if not font_path:
            pytest.skip("A scalable test font is unavailable.")
        font = ImageFont.truetype(font_path, 64)

    monkeypatch.setitem(mediverify_app.app.config, "UPLOAD_FOLDER", str(tmp_path))
    label_lines = (
        "Amoxicillin 500 mg",
        "Batch: AB12345",
        "Mfg Date: 01/2026",
        "Exp Date: 06/2028",
    )
    image = Image.new("RGB", (1800, 1000), "white")
    draw = ImageDraw.Draw(image)
    for index, line in enumerate(label_lines):
        draw.text((100, 100 + index * 190), line, font=font, fill="black")

    response = client.post(
        "/api/upload",
        data=png_upload(image),
        content_type="multipart/form-data",
    )

    assert response.status_code == 200, response.get_json()
    result = response.get_json()
    expected_fields = {
        "medicine_name": "Amoxicillin 500 mg",
        "batch_number": "AB12345",
        "manufacturer": "",
        "mfg_date": "01/2026",
        "expiry_date": "06/2028",
    }
    assert result["text"] == "\n".join(label_lines)
    assert result["fields"] == expected_fields
    assert result["ocr_confidence"] > 0
    assistant = result["intelligence"]
    assert assistant["original_values"] == expected_fields
    assert assistant["candidates"][0]["medicine_name"] == "Amoxicillin 500 mg"
    assert assistant["confirmation_status"] == "pending_user_review"
    assert assistant["similarity_is_authenticity_confidence"] is False
    assert "manufacturer" in assistant["missing_fields"]


def test_tc04_blurred_image_warning(client):
    blurred = Image.new("RGB", (320, 200), "white")
    response = client.post(
        "/api/upload", data=png_upload(blurred), content_type="multipart/form-data"
    )
    assert response.status_code == 200
    assert response.json["low_confidence"] is True
    assert "blur" in response.json["warning"].lower()


def test_tc05_rejects_unsupported_upload(client):
    response = client.post(
        "/api/upload",
        data={"image": (BytesIO(b"not an image"), "label.exe")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400


def test_tc06_genuine_verification(client):
    with get_db_connection() as connection:
        expiry = connection.execute(
            "SELECT expiry_date FROM medicines WHERE batch_number = ?",
            ("MV00000001",),
        ).fetchone()["expiry_date"]
    response = client.post("/check", json={
        "name": "Amoxicillin 500 mg",
        "batch_number": "MV00000001",
        "manufacturer": "Cipla",
        "expiry_date": expiry,
        "ocr_confidence": 96,
    })
    assert response.status_code == 200
    assert response.json["status"] == "genuine"
    assert "ai_prediction" in response.json


def test_mfg_date_mismatch_prevents_genuine_verification(client):
    with get_db_connection() as connection:
        medicine = connection.execute(
            "SELECT expiry_date FROM medicines WHERE batch_number = ?",
            ("MV00000001",),
        ).fetchone()
    response = client.post("/check", json={
        "name": "Amoxicillin 500 mg",
        "batch_number": "MV00000001",
        "manufacturer": "Cipla",
        "mfg_date": "01/2000",
        "expiry_date": medicine["expiry_date"],
        "ocr_confidence": 96,
    })
    assert response.status_code == 200
    assert response.json["status"] == "suspicious"
    assert response.json["details"]["mfg_date"] != "01/2000"


def test_full_text_manufacturing_date_matches_catalogue(client):
    with get_db_connection() as connection:
        medicine = connection.execute(
            "SELECT expiry_date, mfg_date FROM medicines WHERE batch_number = ?",
            ("MV00000001",),
        ).fetchone()
    mfg_date = date.fromisoformat(medicine["mfg_date"]).strftime("%d %B %Y")
    response = client.post("/check", json={
        "name": "Amoxicillin 500 mg",
        "batch_number": "MV00000001",
        "manufacturer": "Cipla",
        "mfg_date": mfg_date,
        "expiry_date": medicine["expiry_date"],
        "ocr_confidence": 96,
    })
    assert response.status_code == 200
    assert response.json["status"] == "genuine"


def test_medicine_intelligence_api_returns_structured_suggestions(client):
    response = client.post("/api/medicine-intelligence", json={
        "fields": {
            "medicine_name": "Amoxcillin 500 mg",
            "batch_number": "MV00000001",
            "manufacturer": "Cipla",
            "mfg_date": "",
            "expiry_date": "",
        },
        "ocr_confidence": 70,
    })
    assert response.status_code == 200
    assert response.json["original_values"]["medicine_name"] == "Amoxcillin 500 mg"
    assert response.json["candidates"][0]["medicine_name"] == "Amoxicillin 500 mg"
    assert "mfg_date" in response.json["missing_fields"]
    assert response.json["similarity_is_authenticity_confidence"] is False


def test_medicine_intelligence_api_accepts_empty_ocr_and_validates_payload(client):
    empty = client.post("/api/medicine-intelligence", json={"fields": {}, "ocr_confidence": 0})
    assert empty.status_code == 200
    assert empty.json["match_status"] == "no_match"
    assert "medicine_name" in empty.json["missing_fields"]

    invalid = client.post("/api/medicine-intelligence", json={"fields": {"medicine_name": 10}})
    assert invalid.status_code == 400
    invalid_confidence = client.post(
        "/api/medicine-intelligence",
        json={"fields": {}, "ocr_confidence": 101},
    )
    assert invalid_confidence.status_code == 400


def test_medicine_intelligence_api_requires_login():
    anonymous = mediverify_app.app.test_client()
    response = anonymous.post("/api/medicine-intelligence", json={"fields": {}})
    assert response.status_code == 401


def test_tc16_verification_rejects_non_text_ocr_fields(client):
    response = client.post("/check", json={
        "name": "Amoxicillin 500 mg",
        "batch_number": 123,
        "manufacturer": "Cipla",
        "expiry_date": "2027-01-01",
    })
    assert response.status_code == 400
    assert "Batch number must be text" in response.json["error"]


def test_tc07_confirmed_fake_verification(client):
    with get_db_connection() as connection:
        user_id = connection.execute(
            "SELECT id FROM users WHERE email = ?", ("admin@mediverify.local",)
        ).fetchone()["id"]
        connection.execute(
            """INSERT INTO fake_reports
               (user_id, medicine_name, batch_number, manufacturer, status)
               VALUES (?, ?, ?, ?, 'confirmed')""",
            (user_id, "Counterfeit Sample Product", "FAKE0001", "Unlisted Manufacturer"),
        )
    response = client.post("/check", json={
        "name": "Counterfeit Sample Product",
        "batch_number": "FAKE0001",
        "manufacturer": "Unlisted Manufacturer",
        "expiry_date": (date.today() + timedelta(days=200)).isoformat(),
    })
    assert response.status_code == 200
    assert response.json["status"] == "fake"


def test_tc08_barcode_scan(client, monkeypatch):
    monkeypatch.setattr(
        mediverify_app,
        "decode_barcode",
        lambda _image: [{"data": "8900000000001", "type": "EAN13"}],
    )
    response = client.post(
        "/api/scan-barcode", data=png_upload(), content_type="multipart/form-data"
    )
    assert response.status_code == 200
    assert response.json["barcodes"][0]["barcode"] == "8900000000001"
    assert response.json["barcodes"][0]["medicine"]["name"] == "Amoxicillin 500 mg"


def test_tc09_ml_prediction():
    features = extract_features(
        {"name_match_score": 1.0, "batch_match": True, "expiry_valid": True},
        95,
        True,
    )
    result = predict(features)
    assert result["status"] in {"genuine", "fake", "suspicious", "unknown"}
    assert 0 <= result["confidence"] <= 100


def test_ml_prediction_rejects_wrong_feature_count():
    with pytest.raises(ValueError, match="exactly 8 features"):
        predict([0.0] * 5)


def test_production_rejects_placeholder_secret(tmp_path):
    environment = os.environ.copy()
    environment.update({
        "FLASK_ENV": "production",
        "MEDIVERIFY_SECRET_KEY": "replace-with-a-long-random-secret",
        "MEDIVERIFY_DATABASE_PATH": str(tmp_path / "production.db"),
        "MEDIVERIFY_UPLOAD_FOLDER": str(tmp_path / "uploads"),
    })
    result = subprocess.run(
        [sys.executable, "-c", "import app"],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )

    assert result.returncode != 0
    assert "MEDIVERIFY_SECRET_KEY must be set in production." in result.stderr


def test_cors_rejects_wildcard_origin(tmp_path):
    environment = os.environ.copy()
    environment.update({
        "MEDIVERIFY_CORS_ORIGINS": "*",
        "MEDIVERIFY_DATABASE_PATH": str(tmp_path / "cors.db"),
        "MEDIVERIFY_UPLOAD_FOLDER": str(tmp_path / "uploads"),
    })
    result = subprocess.run(
        [sys.executable, "-c", "import config"],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )

    assert result.returncode != 0
    assert "must list explicit trusted origins" in result.stderr


def test_empty_tesseract_override_uses_configured_default(tmp_path):
    environment = os.environ.copy()
    environment.update({
        "TESSERACT_CMD": "",
        "MEDIVERIFY_DATABASE_PATH": str(tmp_path / "ocr.db"),
    })
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import config; print(config.TESSERACT_CMD)",
        ],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == r"C:\Program Files\Tesseract-OCR\tesseract.exe"


def test_seed_does_not_create_default_admin_without_password(tmp_path):
    environment = os.environ.copy()
    environment.update({
        "FLASK_ENV": "production",
        "MEDIVERIFY_SECRET_KEY": "test-production-secret",
        "MEDIVERIFY_DATABASE_PATH": str(tmp_path / "seed.db"),
        "MEDIVERIFY_UPLOAD_FOLDER": str(tmp_path / "uploads"),
    })
    environment.pop("MEDIVERIFY_DEMO_ADMIN_PASSWORD", None)
    script = """
from database.seed_medicines import seed_database
from database.db import get_db_connection
seed_database()
with get_db_connection() as connection:
    count = connection.execute(
        "SELECT COUNT(*) FROM users WHERE email='admin@mediverify.local'"
    ).fetchone()[0]
    print(f"ADMIN_COUNT={count}")
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "ADMIN_COUNT=0" in result.stdout


def test_cors_is_not_open_to_all_origins(client):
    response = client.get(
        "/api/dashboard",
        headers={"Origin": "https://untrusted.example"},
    )
    assert "Access-Control-Allow-Origin" not in response.headers


def test_verification_errors_do_not_expose_exception_details(client, monkeypatch):
    def fail_verification(*_args):
        raise RuntimeError("private database path")

    monkeypatch.setattr(mediverify_app, "verify_medicine", fail_verification)
    response = client.post("/check", json={"name": "Amoxicillin 500 mg"})

    assert response.status_code == 500
    assert response.json["error"] == "Medicine verification failed."
    assert "private database path" not in response.json["error"]


def test_tc10_history_api(client):
    response = client.get("/api/history")
    assert response.status_code == 200
    assert len(response.json["verifications"]) >= 1


def test_tc11_search_medicine(client):
    response = client.get("/api/medicines?search=Amoxicillin")
    assert response.status_code == 200
    assert any("Amoxicillin" in item["name"] for item in response.json["medicines"])


def test_tc12_report_fake(client):
    response = client.post("/api/report-fake", data={
        "medicine_name": "Suspected Test Tablet",
        "batch_number": "TEST001",
        "manufacturer": "Example Labs",
        "location": "Test City",
        "description": "Packaging seal was broken.",
    })
    assert response.status_code == 201
    assert response.json["success"] is True


def test_tc13_seeded_database_records():
    with get_db_connection() as connection:
        count = connection.execute("SELECT COUNT(*) AS n FROM medicines").fetchone()["n"]
        categories = connection.execute("SELECT COUNT(*) AS n FROM categories").fetchone()["n"]
    assert count == 115
    assert categories == 16


def test_tc14_dashboard_response_time(client):
    start = time.perf_counter()
    response = client.get("/api/dashboard")
    elapsed = time.perf_counter() - start
    assert response.status_code == 200
    assert elapsed < 3


def test_tc15_restricted_page_and_api_without_login():
    anonymous = mediverify_app.app.test_client()
    assert anonymous.get("/").status_code == 302
    assert anonymous.get("/api/history").status_code == 401
