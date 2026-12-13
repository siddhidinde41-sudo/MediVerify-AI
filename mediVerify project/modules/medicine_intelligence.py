"""Catalogue-based medicine label suggestions using lightweight character TF-IDF."""

import re
import unicodedata
from datetime import datetime
from decimal import Decimal
from difflib import SequenceMatcher

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


RELIABLE_MATCH_THRESHOLD = 0.72
UNCERTAIN_MATCH_THRESHOLD = 0.45
FIELD_NAMES = (
    "medicine_name",
    "batch_number",
    "manufacturer",
    "mfg_date",
    "expiry_date",
)

_DOSAGE_PATTERN = re.compile(
    r"(?<![a-z0-9])(\d+(?:[.,]\d+)?)\s*"
    r"(micrograms?|mcg|[μµ]g|milligrams?|mg|grams?|g|"
    r"millilit(?:er|re)s?|ml|international\s+units?|iu|units?|u|%)"
    r"(?![a-z])",
    re.IGNORECASE,
)
_DOSAGE_FACTORS = {
    "g": ("mg", Decimal("1000")),
    "gram": ("mg", Decimal("1000")),
    "grams": ("mg", Decimal("1000")),
    "mg": ("mg", Decimal("1")),
    "milligram": ("mg", Decimal("1")),
    "milligrams": ("mg", Decimal("1")),
    "mcg": ("mg", Decimal("0.001")),
    "μg": ("mg", Decimal("0.001")),
    "µg": ("mg", Decimal("0.001")),
    "microgram": ("mg", Decimal("0.001")),
    "micrograms": ("mg", Decimal("0.001")),
    "ml": ("ml", Decimal("1")),
    "milliliter": ("ml", Decimal("1")),
    "milliliters": ("ml", Decimal("1")),
    "millilitre": ("ml", Decimal("1")),
    "millilitres": ("ml", Decimal("1")),
    "iu": ("iu", Decimal("1")),
    "u": ("iu", Decimal("1")),
    "unit": ("iu", Decimal("1")),
    "units": ("iu", Decimal("1")),
    "%": ("%", Decimal("1")),
}


def _format_decimal(value):
    normalized = format(value.normalize(), "f")
    return normalized.rstrip("0").rstrip(".") if "." in normalized else normalized


def normalize_dosage(value):
    """Return comparable normalized dosage tokens from a label or catalogue name."""
    dosages = []
    for match in _DOSAGE_PATTERN.finditer(value or ""):
        amount = Decimal(match.group(1).replace(",", "."))
        unit = match.group(2).casefold()
        canonical_unit, factor = _DOSAGE_FACTORS[unit]
        dosages.append(f"{_format_decimal(amount * factor)} {canonical_unit}")
    return tuple(dosages)


def normalize_medicine_text(value):
    """Normalize casing, dosage units, punctuation, and whitespace for NLP."""
    text = unicodedata.normalize("NFKC", value or "").casefold()

    def replace_dosage(match):
        amount = Decimal(match.group(1).replace(",", "."))
        unit = match.group(2).casefold()
        canonical_unit, factor = _DOSAGE_FACTORS[unit]
        return f" {_format_decimal(amount * factor)} {canonical_unit} "

    text = _DOSAGE_PATTERN.sub(replace_dosage, text)
    text = re.sub(r"(?<=\d)\.(?=\d)", "\ue000", text)
    text = re.sub(r"[^a-z0-9%\ue000]+", " ", text)
    text = text.replace("\ue000", ".")
    return " ".join(text.split())


def _row_value(row, key):
    try:
        return row[key] or ""
    except (KeyError, IndexError, TypeError):
        return ""


def _spelling_explanation(query_tokens, candidate_tokens):
    query_words = [token for token in query_tokens if not token.isdigit()]
    candidate_words = [token for token in candidate_tokens if not token.isdigit()]
    pairs = [
        (SequenceMatcher(None, left, right).ratio(), left, right)
        for left in query_words
        for right in candidate_words
        if left != right
    ]
    if pairs:
        score, query_word, candidate_word = max(pairs)
        if score >= 0.55:
            return (
                f"Possible spelling difference: OCR token '{query_word}' resembles "
                f"catalogue token '{candidate_word}'."
            )
    return "The name may contain a spelling or spacing difference."


def rank_medicine_candidates(connection, extracted_name, limit=3):
    """Rank the catalogue by character TF-IDF similarity to the OCR medicine name."""
    query = normalize_medicine_text(extracted_name)
    if not query:
        return []

    rows = connection.execute(
        """SELECT id, name, generic_name, batch_number, manufacturer, mfg_date, expiry_date
           FROM medicines ORDER BY id"""
    ).fetchall()
    if not rows:
        return []

    aliases = []
    alias_owners = []
    for row in rows:
        for field in ("name", "generic_name"):
            alias = normalize_medicine_text(_row_value(row, field))
            if alias:
                aliases.append(alias)
                alias_owners.append((row, field))
    if not aliases:
        return []

    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=False)
    try:
        matrix = vectorizer.fit_transform([query] + aliases)
    except ValueError:
        return []
    similarities = cosine_similarity(matrix[0:1], matrix[1:]).ravel()
    query_dosages = normalize_dosage(extracted_name)
    query_tokens = query.split()
    ranked = {}

    for (row, field), raw_similarity in zip(alias_owners, similarities):
        name = _row_value(row, "name")
        generic_name = _row_value(row, "generic_name")
        candidate_dosages = normalize_dosage(f"{name} {generic_name}")
        alias = normalize_medicine_text(_row_value(row, field))
        alias_tokens = alias.split()
        token_union = set(query_tokens).union(alias_tokens)
        token_similarity = (
            len(set(query_tokens).intersection(alias_tokens)) / len(token_union)
            if token_union
            else 0.0
        )
        score = 0.85 * float(raw_similarity) + 0.15 * token_similarity
        reasons = []
        if score >= 0.999:
            reasons.append("The normalized OCR text exactly matches this catalogue name.")
        elif field == "generic_name":
            reasons.append("The OCR text is similar to the registered generic name.")
        else:
            reasons.append("The OCR text is similar to the registered medicine name.")
        if score < 0.999 and field == "name":
            reasons.append(_spelling_explanation(query_tokens, alias_tokens))

        if query_dosages and candidate_dosages:
            if set(query_dosages).intersection(candidate_dosages):
                reasons.append("Dosage information is compatible.")
            else:
                score *= 0.78
                reasons.append("Dosage differs from the catalogue entry, reducing the score.")

        owner_id = row["id"]
        current = ranked.get(owner_id)
        if current is None or score > current["score"]:
            ranked[owner_id] = {
                "row": row,
                "score": score,
                "reasons": reasons,
                "matched_as": field,
            }

    candidates = []
    for item in ranked.values():
        row = item["row"]
        candidates.append({
            "medicine_id": row["id"],
            "medicine_name": _row_value(row, "name"),
            "generic_name": _row_value(row, "generic_name"),
            "similarity_score": round(max(0.0, min(item["score"], 1.0)), 3),
            "match_explanation": " ".join(item["reasons"]),
            "matched_as": item["matched_as"],
            "catalogue_reference": {
                "batch_number": _row_value(row, "batch_number"),
                "manufacturer": _row_value(row, "manufacturer"),
                "mfg_date": _row_value(row, "mfg_date"),
                "expiry_date": _row_value(row, "expiry_date"),
            },
        })

    candidates.sort(key=lambda candidate: (-candidate["similarity_score"], candidate["medicine_id"]))
    possible_matches = [
        candidate for candidate in candidates
        if candidate["similarity_score"] >= UNCERTAIN_MATCH_THRESHOLD
    ]
    return possible_matches[:max(1, min(int(limit), 3))]


def _valid_date(value):
    value = (value or "").strip()
    if not value:
        return False
    for pattern in (
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d %b %Y",
        "%d %B %Y",
        "%m/%Y",
        "%m-%Y",
        "%m.%Y",
    ):
        try:
            datetime.strptime(value, pattern)
            return True
        except ValueError:
            continue
    return False


def _try_parse(value, pattern):
    try:
        datetime.strptime(value, pattern)
        return True
    except ValueError:
        return False


def _date_values_match(left, right):
    formats = (
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d %b %Y",
        "%d %B %Y",
        "%m/%Y",
        "%m-%Y",
        "%m.%Y",
    )
    parsed_left = next(
        (datetime.strptime(left, pattern) for pattern in formats if _try_parse(left, pattern)),
        None,
    )
    parsed_right = next(
        (datetime.strptime(right, pattern) for pattern in formats if _try_parse(right, pattern)),
        None,
    )
    if not parsed_left or not parsed_right:
        return left.casefold() == right.casefold()
    left_is_month = len(left.strip()) <= 7
    right_is_month = len(right.strip()) <= 7
    if left_is_month or right_is_month:
        return (parsed_left.year, parsed_left.month) == (parsed_right.year, parsed_right.month)
    return parsed_left.date() == parsed_right.date()


def analyze_medicine_fields(connection, fields, ocr_confidence=0):
    """Describe OCR fields and provide catalogue suggestions without modifying input."""
    original_values = {
        field: str(fields.get(field, "") or "").strip()
        for field in FIELD_NAMES
    }
    if not original_values["medicine_name"] and fields.get("name"):
        original_values["medicine_name"] = str(fields["name"]).strip()

    try:
        confidence = float(ocr_confidence)
    except (TypeError, ValueError):
        confidence = 0.0
    confidence = max(0.0, min(confidence, 100.0))

    candidates = rank_medicine_candidates(
        connection,
        original_values["medicine_name"],
        limit=3,
    )
    top_score = candidates[0]["similarity_score"] if candidates else 0.0
    if top_score >= RELIABLE_MATCH_THRESHOLD:
        match_status = "reliable_suggestion"
    elif top_score >= UNCERTAIN_MATCH_THRESHOLD:
        match_status = "uncertain"
    else:
        match_status = "no_match"

    selected_reference = (
        candidates[0]["catalogue_reference"]
        if candidates and top_score >= UNCERTAIN_MATCH_THRESHOLD
        else {}
    )
    missing_fields = []
    uncertain_fields = []
    field_reviews = {}
    labels = {
        "medicine_name": "Medicine name",
        "batch_number": "Batch number",
        "manufacturer": "Manufacturer",
        "mfg_date": "Manufacturing date",
        "expiry_date": "Expiry date",
    }

    for field in FIELD_NAMES:
        value = original_values[field]
        suggestion = ""
        state = "present"
        explanation = "OCR returned a value; review it against the package."
        reference = selected_reference.get(field, "")

        if not value:
            state = "missing"
            explanation = f"{labels[field]} was not extracted. Enter or confirm it manually."
            missing_fields.append(field)
        elif field in {"mfg_date", "expiry_date"} and not _valid_date(value):
            state = "uncertain"
            explanation = "The extracted date format could not be validated; check the package."
            uncertain_fields.append(field)
            suggestion = reference
        elif field == "medicine_name":
            if match_status == "no_match":
                state = "uncertain"
                explanation = "No catalogue candidate passed the minimum matching threshold."
                uncertain_fields.append(field)
            elif (
                candidates
                and normalize_medicine_text(candidates[0]["medicine_name"])
                != normalize_medicine_text(value)
            ):
                state = "uncertain"
                suggestion = candidates[0]["medicine_name"]
                explanation = candidates[0]["match_explanation"]
                uncertain_fields.append(field)
            elif confidence < 45:
                state = "uncertain"
                explanation = "OCR confidence is low; compare the name with the original package."
                uncertain_fields.append(field)
            else:
                explanation = "A catalogue match is available; similarity is not authenticity proof."
        elif reference and (
            not _date_values_match(value, str(reference))
            if field in {"mfg_date", "expiry_date"}
            else value.casefold() != str(reference).casefold()
        ):
            state = "uncertain"
            suggestion = str(reference)
            explanation = "This value differs from the leading catalogue reference; confirm the printed label."
            uncertain_fields.append(field)
        elif confidence < 30:
            state = "uncertain"
            explanation = "OCR confidence is low; manually inspect this field."
            uncertain_fields.append(field)

        field_reviews[field] = {
            "label": labels[field],
            "original_value": value,
            "suggested_value": suggestion,
            "catalogue_reference": str(reference) if reference else "",
            "status": state,
            "explanation": explanation,
            "user_confirmed": False,
        }

    if not original_values["medicine_name"]:
        match_status = "no_match"
    suggested_values = {
        field: review["suggested_value"]
        for field, review in field_reviews.items()
        if review["suggested_value"]
    }
    explanation = (
        "Catalogue similarity ranks possible labels only; it does not verify batch provenance "
        "or establish medicine authenticity. Confirm every suggested value against the package."
    )
    return {
        "original_values": original_values,
        "suggested_values": suggested_values,
        "candidates": candidates,
        "match_status": match_status,
        "thresholds": {
            "reliable_suggestion": RELIABLE_MATCH_THRESHOLD,
            "uncertain": UNCERTAIN_MATCH_THRESHOLD,
        },
        "field_reviews": field_reviews,
        "missing_fields": missing_fields,
        "uncertain_fields": uncertain_fields,
        "explanation": explanation,
        "confirmation_status": "pending_user_review",
        "similarity_is_authenticity_confidence": False,
    }
