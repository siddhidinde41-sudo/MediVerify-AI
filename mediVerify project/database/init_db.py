"""Create the MediVerify SQLite schema."""

import os
import sys

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from config import DATABASE_PATH, UPLOAD_FOLDER
from database.db import get_db_connection


def initialize_database():
    os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    with get_db_connection() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );
            CREATE TABLE IF NOT EXISTS medicines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                generic_name TEXT NOT NULL,
                batch_number TEXT NOT NULL,
                manufacturer TEXT NOT NULL,
                category TEXT NOT NULL,
                mfg_date TEXT NOT NULL,
                expiry_date TEXT NOT NULL,
                barcode TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'genuine'
            );
            CREATE INDEX IF NOT EXISTS idx_medicines_name ON medicines(name);
            CREATE INDEX IF NOT EXISTS idx_medicines_batch ON medicines(batch_number);
            CREATE TABLE IF NOT EXISTS verifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                medicine_name TEXT NOT NULL,
                batch_number TEXT,
                manufacturer TEXT,
                expiry_date TEXT,
                result TEXT NOT NULL CHECK (result IN
                    ('genuine', 'fake', 'suspicious', 'unknown', 'expired')),
                severity TEXT NOT NULL CHECK (severity IN
                    ('success', 'danger', 'warning', 'info')),
                confidence REAL NOT NULL,
                ocr_confidence REAL NOT NULL DEFAULT 0,
                ai_status TEXT NOT NULL DEFAULT 'unknown',
                image_path TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            CREATE INDEX IF NOT EXISTS idx_verifications_created
                ON verifications(created_at);
            CREATE TABLE IF NOT EXISTS fake_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                medicine_name TEXT NOT NULL,
                batch_number TEXT,
                manufacturer TEXT,
                location TEXT,
                description TEXT,
                image_path TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            """
        )
        schema = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='verifications'"
        ).fetchone()
        if schema and "'expired'" not in (schema["sql"] or ""):
            connection.executescript(
                """
                ALTER TABLE verifications RENAME TO verifications_legacy;
                CREATE TABLE verifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    medicine_name TEXT NOT NULL,
                    batch_number TEXT,
                    manufacturer TEXT,
                    expiry_date TEXT,
                    result TEXT NOT NULL CHECK (result IN
                        ('genuine', 'fake', 'suspicious', 'unknown', 'expired')),
                    severity TEXT NOT NULL CHECK (severity IN
                        ('success', 'danger', 'warning', 'info')),
                    confidence REAL NOT NULL,
                    ocr_confidence REAL NOT NULL DEFAULT 0,
                    ai_status TEXT NOT NULL DEFAULT 'unknown',
                    image_path TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );
                INSERT INTO verifications
                    (id, user_id, medicine_name, batch_number, manufacturer, expiry_date,
                     result, severity, confidence, ocr_confidence, ai_status, image_path, created_at)
                SELECT id, user_id, medicine_name, batch_number, manufacturer, expiry_date,
                       result, severity, confidence, ocr_confidence, ai_status, image_path, created_at
                FROM verifications_legacy;
                DROP TABLE verifications_legacy;
                CREATE INDEX IF NOT EXISTS idx_verifications_created
                    ON verifications(created_at);
                CREATE INDEX IF NOT EXISTS idx_verifications_user
                    ON verifications(user_id);
                """
            )


if __name__ == "__main__":
    initialize_database()
    print("MediVerify database tables are ready.")
