import os
from pathlib import Path
from dotenv import load_dotenv
from branding import BRANDING

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

_raw_db_url = os.getenv(
    "DATABASE_URL", f"sqlite:///{BASE_DIR / 'poster_report_card.db'}"
)
if _raw_db_url.startswith("postgres://"):
    _raw_db_url = _raw_db_url.replace("postgres://", "postgresql://", 1)


class Config:
    SQLALCHEMY_DATABASE_URI = _raw_db_url
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    ADMIN_API_KEY = os.getenv("ADMIN_API_KEY", "")
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024  # 25 MB max upload
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "jfif", "bmp", "gif"}
    BRANDING = BRANDING
    CHAT_RATE_LIMIT_PER_MIN = int(os.getenv("CHAT_RATE_LIMIT_PER_MIN", "25"))
    AUTO_BOOTSTRAP_INDIA = os.getenv("AUTO_BOOTSTRAP_INDIA", "false").lower() == "true"
