"""Database-backed medicine matching and status decisions."""

import calendar
from datetime import date, datetime
from difflib import SequenceMatcher


def _normalize(value):
    return " ".join((value or "").strip().casefold().split())


def _parse_expiry(value):
    """Return an expiry date and its precision, or None for invalid input."""
    if not isinstance(value, str) or not value.strip():
        return None

    value = value.strip()
    for pattern in (
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d %b %Y",
        "%d %B %Y",
    ):
        try:
            return datetime.strptime(value, pattern).date(), "day"
        except ValueError:
            continue

    for pattern in ("%m/%Y", "%m-%Y", "%m.%Y"):
        try:
            parsed = datetime.strptime(value, pattern).date()
            last_day = calendar.monthrange(parsed.year, parsed.month)[1]
            return parsed.replace(day=last_day), "month"
        except ValueError:
            continue

    return None


def _expiry_matches(submitted, registered):
    submitted_expiry = _parse_expiry(submitted)
    registered_expiry = _parse_expiry(registered)
    if not submitted_expiry or not registered_expiry:
        return False

    submitted_date, precision = submitted_expiry
    registered_date, _ = registered_expiry
    if precision == "month":
        return (submitted_date.year, submitted_date.month) == (
            registered_date.year,
            registered_date.month,
        )
    return submitted_date == registered_date


def verify_medicine(connection, data):
    """Compare submitted label fields with registered products and reports."""
    raw_name = data.get("name") or data.get("medicine_name")
    name = raw_name.strip() if isinstance(raw_name, str) else ""
    batch_value = data.get("batch_number")
    manufacturer_value = data.get("manufacturer")
    expiry_value = data.get("expiry_date")
    batch = batch_value.strip() if isinstance(batch_value, str) else ""
    manufacturer = manufacturer_value.strip() if isinstance(manufacturer_value, str) else ""
    mfg_value = data.get("mfg_date")
    mfg_date = mfg_value.strip() if isinstance(mfg_value, str) else ""
    expiry_date = expiry_value.strip() if isinstance(expiry_value, str) else ""

    candidates = connection.execute("SELECT * FROM medicines ORDER BY id").fetchall()
    rows = []
    if name:
        rows = [
            row for row in candidates
            if _normalize(row["name"]) == _normalize(name)
            or (_normalize(row["generic_name"]) == _normalize(name) if "generic_name" in row.keys() else False)
        ]
    name_score = 1.0 if rows else 0.0
    if not rows and name:
        name_score = max(
            (
                max(
                    SequenceMatcher(None, _normalize(name), _normalize(row["name"])).ratio(),
                    SequenceMatcher(
                        None,
                        _normalize(name),
                        _normalize(row["generic_name"]),
                    ).ratio() if "generic_name" in row.keys() else 0.0,
                )
                for row in candidates
            ),
            default=0.0,
        )

    matched = next((row for row in rows if batch and _normalize(row["batch_number"]) == _normalize(batch)), None)
    manufacturer_match = bool(matched and manufacturer and _normalize(matched["manufacturer"]) == _normalize(manufacturer))
    batch_match = bool(matched)
    mfg_match = bool(
        matched
        and mfg_date
        and "mfg_date" in matched.keys()
        and _expiry_matches(mfg_date, matched["mfg_date"])
    )
    fake_reports = connection.execute(
        """SELECT medicine_name FROM fake_reports
           WHERE status = 'confirmed' OR status = 'fake'"""
    ).fetchall()
    fake_report = any(
        _normalize(row["medicine_name"]) == _normalize(name) for row in fake_reports
    )

    parsed_expiry = _parse_expiry(expiry_date)
    expiry_valid = bool(parsed_expiry and parsed_expiry[0] >= date.today())
    expiry_match = bool(matched and _expiry_matches(expiry_date, matched["expiry_date"]))

    if fake_report:
        status = "fake"
        message = "This product matches a confirmed fake medicine report."
    elif matched and _normalize(matched["status"]) == "fake":
        status = "fake"
        message = "The registered record marks this product as fake."
    elif parsed_expiry and parsed_expiry[0] < date.today():
        status = "expired"
        message = "The submitted medicine expiry date has passed."
    elif (
        matched
        and _normalize(matched["status"]) == "genuine"
        and expiry_valid
        and expiry_match
        and manufacturer_match
        and (not mfg_date or mfg_match)
        and (not data.get("barcode_present") or data.get("barcode_match", True))
    ):
        status = "genuine"
        message = (
            "Name, batch number, manufacturer, manufacturing date, and expiry match a registered product."
            if mfg_date
            else "Name, batch number, manufacturer, and expiry match a registered product."
        )
    elif rows:
        status = "suspicious"
        if matched and _normalize(matched["status"]) != "genuine":
            message = "The registered product is not marked as genuine and needs review."
        elif matched and not expiry_match:
            message = "The submitted expiry does not match the registered product."
        elif matched and not manufacturer_match:
            message = "The manufacturer does not match the registered batch."
        elif matched and mfg_date and not mfg_match:
            message = "The manufacturing date does not match the registered batch."
        elif data.get("barcode_present") and not data.get("barcode_match", True):
            message = "The barcode does not match the registered medicine record."
        else:
            message = "The medicine is listed, but its batch, manufacturer, or expiry needs review."
    elif name_score >= 0.60:
        status = "suspicious"
        message = "The name is similar to a registered product, but no exact record was found."
    else:
        status = "unknown"
        message = "No matching medicine was found in the local database."

    severity = {
        "genuine": "success",
        "fake": "danger",
        "suspicious": "warning",
        "unknown": "info",
        "expired": "warning",
    }[status]
    details = dict(matched or (rows[0] if rows else {}))
    barcode_present = bool(data.get("barcode_present"))
    barcode_match = bool(data.get("barcode_match", True)) if barcode_present else None
    missing_fields = [
        label for label, value in (
            ("medicine name", name),
            ("batch number", batch),
            ("manufacturer", manufacturer),
            ("manufacturing date", mfg_date),
            ("expiry date", expiry_date),
        ) if not value
    ]

    reasons = []
    risk_score = 0
    if not matched:
        reasons.append("The submitted batch does not match a registered sample record.")
        risk_score += 25
    if matched and manufacturer and not manufacturer_match:
        reasons.append("Manufacturer mismatch.")
        risk_score += 15
    if matched and mfg_date and not mfg_match:
        reasons.append("Manufacturing date differs from the registered batch.")
        risk_score += 15
    if name_score < 0.60:
        reasons.append("Medicine name is missing or does not resemble a registered name.")
        risk_score += 20
    elif name_score < 1.0:
        reasons.append("Medicine name requires manual review.")
        risk_score += 10
    if expiry_date and not expiry_valid:
        reasons.append("Expiry date is missing, invalid, or in the past.")
        risk_score += 20
    elif matched and not expiry_match:
        reasons.append("Submitted expiry differs from the registered batch.")
        risk_score += 20
    if not matched or not rows:
        reasons.append("No complete medicine database match is available.")
        risk_score += 25
    if barcode_present and barcode_match is False:
        reasons.append("Barcode mismatch.")
        risk_score += 15
    if missing_fields:
        reasons.append("Missing fields: " + ", ".join(missing_fields) + ".")
        risk_score += min(15, 5 * len(missing_fields))

    ocr_confidence = 0.0
    try:
        ocr_confidence = float(data.get("ocr_confidence", 0))
    except (TypeError, ValueError):
        pass
    if ocr_confidence < 30:
        reasons.append("OCR confidence is low or unavailable.")
        risk_score += 15
    risk_score = min(100, risk_score)
    if risk_score >= 75:
        risk_category = "critical"
    elif risk_score >= 50:
        risk_category = "high"
    elif risk_score >= 25:
        risk_category = "medium"
    else:
        risk_category = "low"

    return {
        "status": status,
        "severity": severity,
        "message": message,
        "name_match_score": round(name_score, 3),
        "batch_match": batch_match,
        "manufacturer_match": manufacturer_match,
        "mfg_match": mfg_match if mfg_date else None,
        "expiry_valid": expiry_valid,
        "expiry_match": expiry_match,
        "barcode_present": barcode_present,
        "barcode_match": barcode_match,
        "details": details,
        "risk": {
            "score": risk_score,
            "category": risk_category,
            "reasons": reasons,
        },
    }
