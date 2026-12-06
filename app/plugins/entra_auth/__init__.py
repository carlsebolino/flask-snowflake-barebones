"""Optional Microsoft Entra ID authentication plugin."""

from authlib.integrations.flask_client import OAuth
from flask import Flask
from flask_login import LoginManager

from app.plugins.entra_auth.services import (
    AccessControlService,
    InMemoryUserStore,
    OAuthTokenService,
    RoleHierarchy,
    UserStore,
)


def init_entra_auth(app: Flask) -> None:
    """Configure Authlib, Flask-Login, role resolution, and the auth blueprint."""
    _validate_config(app)

    user_store: UserStore = app.config.get("ENTRA_USER_STORE") or InMemoryUserStore()
    role_hierarchy = RoleHierarchy(app.config["ENTRA_ROLE_HIERARCHY"])
    access_control = AccessControlService(
        role_hierarchy,
        app.config["ENTRA_ROLE_PERMISSIONS"],
    )
    token_service = OAuthTokenService(
        expiry_skew_seconds=app.config["ENTRA_TOKEN_EXPIRY_SKEW_SECONDS"]
    )

    oauth = OAuth(app)
    oauth.register(
        name="entra",
        client_id=app.config["ENTRA_CLIENT_ID"],
        client_secret=app.config["ENTRA_CLIENT_SECRET"],
        server_metadata_url=_metadata_url(app),
        client_kwargs={"scope": app.config["ENTRA_SCOPES"]},
    )

    login_manager = LoginManager()
    login_manager.login_view = "entra_auth.login"
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id: str):
        return user_store.get(user_id)

    app.extensions["entra_oauth"] = oauth
    app.extensions["entra_user_store"] = user_store
    app.extensions["entra_role_hierarchy"] = role_hierarchy
    app.extensions["entra_access_control"] = access_control
    app.extensions["entra_token_service"] = token_service
    app.extensions["entra_login_manager"] = login_manager

    from app.plugins.entra_auth.routes import bp

    app.register_blueprint(bp)


def _metadata_url(app: Flask) -> str:
    configured_url = app.config["ENTRA_SERVER_METADATA_URL"]
    if configured_url:
        return configured_url
    return (
        f"https://login.microsoftonline.com/{app.config['ENTRA_TENANT_ID']}"
        "/v2.0/.well-known/openid-configuration"
    )


def _validate_config(app: Flask) -> None:
    required_settings = ["ENTRA_CLIENT_ID", "ENTRA_CLIENT_SECRET"]
    if not app.config["ENTRA_SERVER_METADATA_URL"]:
        required_settings.append("ENTRA_TENANT_ID")
    missing_settings = [name for name in required_settings if not app.config[name]]
    if missing_settings:
        joined_settings = ", ".join(missing_settings)
        raise RuntimeError(
            f"Entra authentication is enabled but these settings are missing: {joined_settings}"
        )
