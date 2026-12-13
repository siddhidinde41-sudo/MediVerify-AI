import os
import tempfile


_test_dir = tempfile.TemporaryDirectory(prefix="mediverify-test-")
os.environ["MEDIVERIFY_DATABASE_PATH"] = os.path.join(_test_dir.name, "test.db")
os.environ["MEDIVERIFY_UPLOAD_FOLDER"] = os.path.join(_test_dir.name, "uploads")
os.environ["MEDIVERIFY_MODEL_PATH"] = os.path.join(_test_dir.name, "model.pkl")
os.environ["MEDIVERIFY_SECRET_KEY"] = "pytest-only-secret"
os.environ["MEDIVERIFY_DEMO_ADMIN_PASSWORD"] = "pytest-only-password"
os.environ.pop("MEDIVERIFY_CORS_ORIGINS", None)
