import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_FOLDER = BASE_DIR / "uploads"
DATASET_FOLDER = BASE_DIR / "dataset"
ENCODINGS_FOLDER = BASE_DIR / "encodings"
ATTENDANCE_FOLDER = BASE_DIR / "attendance"
EXPORTS_FOLDER = BASE_DIR / "exports"
STATIC_FOLDER = BASE_DIR / "static"
TEMPLATES_FOLDER = BASE_DIR / "templates"
DATABASE_PATH = BASE_DIR / "database.db"

for folder in [UPLOAD_FOLDER, DATASET_FOLDER, ENCODINGS_FOLDER, ATTENDANCE_FOLDER, EXPORTS_FOLDER]:
    folder.mkdir(exist_ok=True)

SECRET_KEY = os.environ.get("SECRET_KEY", "ai-attendance-secret-key")
DEFAULT_ADMIN = {
    "username": "admin",
    "password": "admin123"
}
