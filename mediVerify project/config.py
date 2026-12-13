"""Application settings for MediVerify."""

import os
from dotenv import load_dotenv

load_dotenv()


BASE_DIR = os.path.abspath(os.path.dirname(__file__))
FLASK_ENV = os.environ.get("FLASK_ENV", "development").strip().lower()
DATABASE_PATH = os.environ.get(
    "MEDIVERIFY_DATABASE_PATH",
    os.path.join(BASE_DIR, "medicine.db"),
)
UPLOAD_FOLDER = os.environ.get(
    "MEDIVERIFY_UPLOAD_FOLDER",
    os.path.join(BASE_DIR, "uploads"),
)
MODEL_PATH = os.environ.get(
    "MEDIVERIFY_MODEL_PATH",
    os.path.join(BASE_DIR, "models", "medicine_classifier.pkl"),
)
MAX_CONTENT_LENGTH = 10 * 1024 * 1024 + 64 * 1024
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "bmp", "tif", "tiff"}
SECRET_KEY = os.environ.get("MEDIVERIFY_SECRET_KEY", "").strip()
if SECRET_KEY == "replace-with-a-long-random-secret":
    SECRET_KEY = ""
if not SECRET_KEY:
    SECRET_KEY = "development-only-change-me" if FLASK_ENV != "production" else None
TESSERACT_CMD = os.environ.get("TESSERACT_CMD", "").strip() or (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)
CORS_ORIGINS = tuple(
    origin.strip()
    for origin in os.environ.get("MEDIVERIFY_CORS_ORIGINS", "").split(",")
    if origin.strip()
)
if "*" in CORS_ORIGINS:
    raise ValueError("MEDIVERIFY_CORS_ORIGINS must list explicit trusted origins, not '*'.")
