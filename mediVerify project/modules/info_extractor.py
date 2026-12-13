"""Extract common medicine label fields from OCR text."""

import re


_LABEL_DATE = (
    r"((?:0?[1-9]|[12]\d|3[01])[/.-](?:0?[1-9]|1[0-2])[/.-](?:20)?\d{2}|"
    r"(?:0?[1-9]|[12]\d|3[01])\s+[A-Za-z]{3,9}\s+\d{4}|"
    r"(?:0?[1-9]|1[0-2])[/.-](?:20)?\d{2})(?!\d|[/.-]\d)"
)


def _first_match(patterns, text):
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
        if match:
            return re.sub(r"\s+", " ", match.group(1)).strip(" :-,.;")
    return ""


def extract_medicine_info(text):
    """Extract common product, batch, manufacturer, and date fields from OCR text."""
    normalized = (text or "").replace("\r", "\n")
    batch = _first_match(
        [
            r"\b(?:batch(?:\s*(?:no|number))?|b\.?\s*no\.?)\s*[:#-]?\s*([A-Z0-9][A-Z0-9/-]{3,})",
            r"\bLOT\s*[:#-]?\s*([A-Z0-9][A-Z0-9/-]{3,})",
        ],
        normalized,
    )
    manufacturer = _first_match(
        [
            r"\b(?:mfg\.?\s*by|manufactured\s*by|manufacturer)\s*[:\-]?\s*([^\n,;]+)",
        ],
        normalized,
    )
    mfg_date = _first_match(
        [
            r"\b(?:mfg\.?|mfd\.?|manufacturing)\s*(?:date)?\s*[:\-]?\s*"
            + _LABEL_DATE,
        ],
        normalized,
    )
    expiry = _first_match(
        [
            r"\b(?:exp(?:iry|iration)?\.?|use\s*before)\s*(?:date\s*)?[:\-]?\s*"
            + _LABEL_DATE,
        ],
        normalized,
    )
    name = _first_match(
        [
            r"\b(?:medicine|product|brand)\s*name\s*[:\-]\s*([^\n,;]+)",
            r"^\s*([A-Z][A-Za-z0-9+()/-]*(?:\s+[A-Za-z0-9+()/-]+){0,4}\s+\d+\s*(?:mg|mcg|g|ml|iu))\b",
        ],
        normalized,
    )
    if not name:
        for line in normalized.splitlines():
            candidate = line.strip(" :-,.;")
            if (
                candidate
                and len(candidate) >= 4
                and not re.search(r"\b(batch|lot|exp|mfg|manufactur|address|tablet)\b", candidate, re.I)
                and not re.search(r"\d{4,}", candidate)
            ):
                name = candidate[:100]
                break
    return {
        "medicine_name": name,
        "batch_number": batch,
        "manufacturer": manufacturer,
        "mfg_date": mfg_date,
        "expiry_date": expiry,
    }
