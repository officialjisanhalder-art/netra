import os
from pathlib import Path
from dotenv import load_dotenv
from branding import BRANDING

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", f"sqlite:///{BASE_DIR / 'poster_report_card.db'}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    ADMIN_API_KEY = os.getenv("ADMIN_API_KEY", "")
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024  # 25 MB max upload
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "jfif", "bmp", "gif"}
    BRANDING = BRANDING
    CHAT_RATE_LIMIT_PER_MIN = int(os.getenv("CHAT_RATE_LIMIT_PER_MIN", "25"))
