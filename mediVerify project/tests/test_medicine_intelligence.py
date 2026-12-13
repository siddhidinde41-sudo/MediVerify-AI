import sqlite3

import pytest

from modules.medicine_intelligence import (
    analyze_medicine_fields,
    normalize_dosage,
    normalize_medicine_text,
    rank_medicine_candidates,
)


@pytest.fixture
def catalogue():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.executescript(
        """
        CREATE TABLE medicines (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            generic_name TEXT NOT NULL,
            batch_number TEXT NOT NULL,
            manufacturer TEXT NOT NULL,
            mfg_date TEXT NOT NULL,
            expiry_date TEXT NOT NULL
        );
        INSERT INTO medicines VALUES
            (1, 'Amoxicillin 500 mg', 'Amoxicillin', 'AMX500', 'Cipla',
             '2025-01-01', '2027-01-01'),
            (2, 'Amoxicillin 250 mg', 'Amoxicillin', 'AMX250', 'Example Pharma',
             '2025-02-01', '2027-02-01'),
            (3, 'Paracetamol 500 mg', 'Acetaminophen', 'PCM500', 'Sample Labs',
             '2025-03-01', '2027-03-01');
        """
    )
    yield connection
    connection.close()


def test_exact_medicine_name_matching(catalogue):
    results = rank_medicine_candidates(catalogue, "Amoxicillin 500 mg")
    assert results[0]["medicine_id"] == 1
    assert results[0]["similarity_score"] == 1.0
    assert "Amoxicillin 500 mg" == results[0]["medicine_name"]


def test_minor_spelling_mistake_suggests_catalogue_candidate(catalogue):
    result = analyze_medicine_fields(catalogue, {"medicine_name": "Amoxcillin 500 mg"}, 85)
    assert result["candidates"][0]["medicine_name"] == "Amoxicillin 500 mg"
    assert result["candidates"][0]["similarity_score"] >= result["thresholds"]["uncertain"]
    assert "spelling" in result["candidates"][0]["match_explanation"].lower()
    assert result["suggested_values"]["medicine_name"] == "Amoxicillin 500 mg"


def test_dosage_mismatch_reduces_matching_score(catalogue):
    results = rank_medicine_candidates(catalogue, "Amoxicillin 500 mg")
    lower_dosage_result = next(item for item in results if item["medicine_id"] == 2)
    assert lower_dosage_result["similarity_score"] < 1.0
    assert "dosage differs" in lower_dosage_result["match_explanation"].lower()


def test_generic_name_matching(catalogue):
    results = rank_medicine_candidates(catalogue, "Acetaminophen")
    assert results[0]["medicine_id"] == 3
    assert results[0]["matched_as"] == "generic_name"


def test_ranking_returns_multiple_unique_candidates(catalogue):
    results = rank_medicine_candidates(catalogue, "Amoxicillin")
    assert len(results) == 2
    assert len({item["medicine_id"] for item in results}) == 2


def test_no_catalogue_match_is_explicit(catalogue):
    result = analyze_medicine_fields(catalogue, {"medicine_name": "Unrelated compound"}, 90)
    assert result["match_status"] == "no_match"


def test_empty_ocr_output_reports_missing_fields(catalogue):
    result = analyze_medicine_fields(catalogue, {}, 0)
    assert result["match_status"] == "no_match"
    assert set(result["missing_fields"]) == {
        "medicine_name", "batch_number", "manufacturer", "mfg_date", "expiry_date"
    }


def test_missing_medicine_name_does_not_rank_candidates(catalogue):
    result = analyze_medicine_fields(catalogue, {"batch_number": "AMX500"}, 90)
    assert result["candidates"] == []
    assert "medicine_name" in result["missing_fields"]


def test_similarity_scores_are_bounded_and_dosages_normalize():
    assert normalize_dosage("0.5 g") == ("500 mg",)
    assert normalize_dosage("500 mcg") == normalize_dosage("0.5 mg") == ("0.5 mg",)
    assert normalize_medicine_text("AMOXICILLIN (0.5 g)") == "amoxicillin 500 mg"
    assert normalize_medicine_text("Vitamin D 500 mcg") == "vitamin d 0.5 mg"
    assert normalize_medicine_text("Vitamin D 500 mcg") == normalize_medicine_text("Vitamin D 0.5 mg")
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute(
        """CREATE TABLE medicines (
           id INTEGER, name TEXT, generic_name TEXT, batch_number TEXT,
           manufacturer TEXT, mfg_date TEXT, expiry_date TEXT)"""
    )
    connection.execute(
        "INSERT INTO medicines VALUES (1, 'Amoxicillin 500 mg', 'Amoxicillin', 'B1', 'A', '2025-01-01', '2027-01-01')"
    )
    scores = [item["similarity_score"] for item in rank_medicine_candidates(connection, "Amoxcillin 500 mg")]
    assert scores and all(0.0 <= score <= 1.0 for score in scores)
    connection.close()


def test_invalid_date_is_marked_uncertain_and_values_are_not_replaced(catalogue):
    fields = {
        "medicine_name": "Amoxcillin 500 mg",
        "batch_number": "AMX500",
        "manufacturer": "Cipla",
        "mfg_date": "not a date",
        "expiry_date": "2027-01-01",
    }
    result = analyze_medicine_fields(catalogue, fields, 80)
    assert result["original_values"]["medicine_name"] == "Amoxcillin 500 mg"
    assert "mfg_date" in result["uncertain_fields"]
    assert result["confirmation_status"] == "pending_user_review"
    assert result["similarity_is_authenticity_confidence"] is False
