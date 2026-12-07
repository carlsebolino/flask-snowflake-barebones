import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _environment_flag(name: str, *, default: bool = False) -> bool:
    """Read a human-friendly boolean environment variable."""
    value = os.environ.get(name)
    if value is None:
        return default

    normalized_value = value.strip().lower()
    if normalized_value in {"1", "true", "yes", "on"}:
        return True
    if normalized_value in {"0", "false", "no", "off", ""}:
        return False
    raise ValueError(f"{name} must be true or false, not {value!r}.")


def _environment_csv(name: str, *, default: tuple[str, ...] = ()) -> tuple[str, ...]:
    """Read a comma-separated environment variable into a clean tuple."""
    value = os.environ.get(name)
    if value is None:
        return default
    return tuple(item.strip() for item in value.split(",") if item.strip())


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
    JSON_ERROR_PATH_PREFIXES = _environment_csv(
        "JSON_ERROR_PATH_PREFIXES",
        default=("/api",),
    )

    # Optional Microsoft Entra ID authentication plugin.
    ENTRA_AUTH_ENABLED = _environment_flag("ENTRA_AUTH_ENABLED")
    ENTRA_TENANT_ID = os.environ.get("ENTRA_TENANT_ID") or None
    ENTRA_CLIENT_ID = os.environ.get("ENTRA_CLIENT_ID") or None
    ENTRA_CLIENT_SECRET = os.environ.get("ENTRA_CLIENT_SECRET") or None
    ENTRA_SERVER_METADATA_URL = os.environ.get("ENTRA_SERVER_METADATA_URL") or None
    ENTRA_SCOPES = os.environ.get("ENTRA_SCOPES", "openid profile email")
    ENTRA_ROLE_CLAIM = os.environ.get("ENTRA_ROLE_CLAIM", "roles")
    ENTRA_ROLE_HIERARCHY = os.environ.get("ENTRA_ROLE_HIERARCHY", "{}")
    ENTRA_PERMISSION_CHECKS_ENABLED = _environment_flag("ENTRA_PERMISSION_CHECKS_ENABLED")
    ENTRA_ROLE_PERMISSIONS = os.environ.get("ENTRA_ROLE_PERMISSIONS", "{}")
    ENTRA_REDIRECT_URI = os.environ.get("ENTRA_REDIRECT_URI") or None
    ENTRA_TOKEN_EXPIRY_SKEW_SECONDS = int(os.environ.get("ENTRA_TOKEN_EXPIRY_SKEW_SECONDS", "60"))
    ENTRA_USER_STORE_FACTORY = os.environ.get("ENTRA_USER_STORE_FACTORY") or None
    ENTRA_USER_STORE = None

    # Optional Snowflake client plugin. It reuses the current Entra user's OAuth token.
    SNOWFLAKE_OAUTH_ENABLED = _environment_flag("SNOWFLAKE_OAUTH_ENABLED")
    SNOWFLAKE_ACCOUNT = os.environ.get("SNOWFLAKE_ACCOUNT") or None
    SNOWFLAKE_USER = os.environ.get("SNOWFLAKE_USER") or None
    SNOWFLAKE_WAREHOUSE = os.environ.get("SNOWFLAKE_WAREHOUSE") or None
    SNOWFLAKE_DATABASE = os.environ.get("SNOWFLAKE_DATABASE") or None
    SNOWFLAKE_SCHEMA = os.environ.get("SNOWFLAKE_SCHEMA") or None
    SNOWFLAKE_ROLE = os.environ.get("SNOWFLAKE_ROLE") or None


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key"
    VITE_DEV_SERVER_URL = "http://localhost:5173"
    ENTRA_AUTH_ENABLED = False
    ENTRA_ROLE_HIERARCHY = "{}"
    ENTRA_PERMISSION_CHECKS_ENABLED = False
    ENTRA_ROLE_PERMISSIONS = "{}"
    ENTRA_USER_STORE_FACTORY = None
    ENTRA_USER_STORE = None
    SNOWFLAKE_OAUTH_ENABLED = False
