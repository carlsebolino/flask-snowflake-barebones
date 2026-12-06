"""Optional Snowflake OAuth client plugin."""

from flask import Flask, current_app

from app.plugins.snowflake_oauth.client import SnowflakeOAuthClient


def init_snowflake_oauth(app: Flask) -> None:
    """Validate Snowflake settings and expose the configured client as an extension."""
    if not app.config["SNOWFLAKE_ACCOUNT"]:
        raise RuntimeError("Snowflake OAuth is enabled but SNOWFLAKE_ACCOUNT is missing.")

    app.extensions["snowflake_oauth"] = SnowflakeOAuthClient(
        app.config,
        app.extensions["entra_token_service"],
    )


def get_snowflake_client() -> SnowflakeOAuthClient:
    """Return the client for use inside a Flask request or application context."""
    return current_app.extensions["snowflake_oauth"]
