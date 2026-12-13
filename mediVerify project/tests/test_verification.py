"""Unit tests for database-backed medicine verification decisions."""

import calendar
import sqlite3
from datetime import date, timedelta

import pytest

from modules.verification import verify_medicine


@pytest.fixture
def connection():
    database = sqlite3.connect(":memory:")
    database.row_factory = sqlite3.Row
    database.executescript(
        """
        CREATE TABLE medicines (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            batch_number TEXT NOT NULL,
            manufacturer TEXT NOT NULL,
            expiry_date TEXT NOT NULL,
            status TEXT NOT NULL
        );
        CREATE TABLE fake_reports (
            id INTEGER PRIMARY KEY,
            medicine_name TEXT NOT NULL,
            status TEXT NOT NULL
        );
        """
    )
    expiry = (date.today() + timedelta(days=500)).isoformat()
    database.execute(
        """INSERT INTO medicines
           (name, batch_number, manufacturer, expiry_date, status)
           VALUES (?, ?, ?, ?, ?)""",
        ("Test Medicine 10 mg", "BATCH-1234", "Example Pharma", expiry, "genuine"),
    )
    yield database
    database.close()


def valid_label(connection, **overrides):
    registered_expiry = connection.execute(
        "SELECT expiry_date FROM medicines"
    ).fetchone()["expiry_date"]
    data = {
        "name": " test medicine 10 mg ",
        "batch_number": "BATCH-1234",
        "manufacturer": "Example Pharma",
        "expiry_date": registered_expiry,
    }
    data.update(overrides)
    return data


def test_exact_complete_record_with_matching_future_expiry_is_genuine(connection):
    result = verify_medicine(connection, valid_label(connection))

    assert result["status"] == "genuine"
    assert result["batch_match"] is True
    assert result["expiry_valid"] is True
    assert result["expiry_match"] is True


def test_month_year_expiry_matches_registered_date_in_same_month(connection):
    expiry = date.fromisoformat(
        connection.execute("SELECT expiry_date FROM medicines").fetchone()["expiry_date"]
    )
    result = verify_medicine(connection, valid_label(connection, expiry_date=expiry.strftime("%m/%Y")))

    assert result["status"] == "genuine"
    assert result["expiry_match"] is True


def test_full_text_expiry_date_matches_registered_record(connection):
    expiry = date.fromisoformat(
        connection.execute("SELECT expiry_date FROM medicines").fetchone()["expiry_date"]
    )
    result = verify_medicine(
        connection,
        valid_label(connection, expiry_date=expiry.strftime("%d %B %Y")),
    )

    assert result["status"] == "genuine"
    assert result["expiry_match"] is True


def test_current_month_expiry_is_valid_through_month_end(connection):
    today = date.today()
    month_end = date(today.year, today.month, calendar.monthrange(today.year, today.month)[1])
    connection.execute(
        "UPDATE medicines SET expiry_date = ?",
        (month_end.isoformat(),),
    )
    result = verify_medicine(
        connection,
        valid_label(connection, expiry_date=today.strftime("%m/%Y")),
    )

    assert result["status"] == "genuine"
    assert result["expiry_valid"] is True
    assert result["expiry_match"] is True


def test_different_future_expiry_does_not_match_registered_record(connection):
    wrong_expiry = (date.today() + timedelta(days=700)).isoformat()
    result = verify_medicine(connection, valid_label(connection, expiry_date=wrong_expiry))

    assert result["status"] == "suspicious"
    assert result["expiry_valid"] is True
    assert result["expiry_match"] is False


def test_expired_registered_date_is_not_genuine(connection):
    expired = (date.today() - timedelta(days=1)).isoformat()
    connection.execute("UPDATE medicines SET expiry_date = ?", (expired,))

    result = verify_medicine(connection, valid_label(connection, expiry_date=expired))

    assert result["status"] == "expired"
    assert result["expiry_valid"] is False
    assert result["expiry_match"] is True


@pytest.mark.parametrize(
    "field,value",
    [
        ("batch_number", ""),
        ("manufacturer", ""),
        ("expiry_date", ""),
        ("expiry_date", "not-a-date"),
    ],
)
def test_missing_or_invalid_fields_never_produce_genuine(connection, field, value):
    result = verify_medicine(connection, valid_label(connection, **{field: value}))

    assert result["status"] == "suspicious"


@pytest.mark.parametrize("record_status,expected", [("recalled", "suspicious"), ("fake", "fake")])
def test_registered_medicine_status_is_respected(connection, record_status, expected):
    connection.execute("UPDATE medicines SET status = ?", (record_status,))

    result = verify_medicine(connection, valid_label(connection))

    assert result["status"] == expected


def test_non_string_ocr_values_are_treated_as_missing(connection):
    result = verify_medicine(connection, valid_label(connection, batch_number=123))

    assert result["status"] == "suspicious"
