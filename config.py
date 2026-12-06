import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    """Application settings loaded once from the process environment."""

    APP_ENV = os.environ.get("APP_ENV", "development")
    SECRET_KEY = os.environ.get("SECRET_KEY") or "change-me-before-production"
    LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
    VITE_DEV_SERVER_URL = os.environ.get("VITE_DEV_SERVER_URL") or None
    VITE_MANIFEST_PATH = os.environ.get(
        "VITE_MANIFEST_PATH",
        str(BASE_DIR / "app" / "static" / "dist" / ".vite" / "manifest.json"),
    )


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key"
    VITE_DEV_SERVER_URL = "http://localhost:5173"
