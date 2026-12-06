"""Initialize optional application features when their flags are enabled."""

from flask import Flask


def init_optional_plugins(app: Flask) -> None:
    """Register enabled plugins while keeping the base template dependency-free at runtime."""
    if app.config["ENTRA_PERMISSION_CHECKS_ENABLED"] and not app.config["ENTRA_AUTH_ENABLED"]:
        raise RuntimeError(
            "ENTRA_PERMISSION_CHECKS_ENABLED requires ENTRA_AUTH_ENABLED because permissions "
            "are resolved from the current user's Entra roles."
        )

    if app.config["ENTRA_AUTH_ENABLED"]:
        from app.plugins.entra_auth import init_entra_auth

        init_entra_auth(app)

    if app.config["SNOWFLAKE_OAUTH_ENABLED"]:
        if not app.config["ENTRA_AUTH_ENABLED"]:
            raise RuntimeError(
                "SNOWFLAKE_OAUTH_ENABLED requires ENTRA_AUTH_ENABLED because the client uses "
                "the current user's OAuth token."
            )

        from app.plugins.snowflake_oauth import init_snowflake_oauth

        init_snowflake_oauth(app)
