"""Optional Microsoft Entra ID authentication plugin."""

from collections.abc import Callable
from typing import cast

from authlib.integrations.flask_client import OAuth
from flask import Flask, abort, redirect, request, url_for
from flask_login import LoginManager
from werkzeug.utils import import_string

from app.errors.responses import request_uses_json_errors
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

    user_store = _create_user_store(app)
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

    @login_manager.unauthorized_handler
    def unauthorized():
        if request_uses_json_errors():
            abort(401, description="Authentication is required.")
        next_url = request.full_path.removesuffix("?")
        return redirect(url_for("entra_auth.login", next=next_url))

    @login_manager.user_loader
    def load_user(user_id: str):
        return user_store.get(user_id)

    app.extensions["entra_oauth"] = oauth
    app.extensions["entra_user_store"] = user_store
    app.extensions["entra_role_hierarchy"] = role_hierarchy
    app.extensions["entra_access_control"] = access_control
    app.extensions["entra_token_service"] = token_service
    app.extensions["entra_login_manager"] = login_manager

    from app.plugins.entra_auth.routes import bp, logout_csrf_token

    app.add_template_global(logout_csrf_token, "entra_logout_csrf_token")
    app.register_blueprint(bp)


def _create_user_store(app: Flask) -> UserStore:
    configured_store = app.config.get("ENTRA_USER_STORE")
    if configured_store is not None:
        return _validate_user_store(configured_store)

    factory_reference = app.config.get("ENTRA_USER_STORE_FACTORY")
    if factory_reference:
        factory = _resolve_user_store_factory(factory_reference)
        return _validate_user_store(factory(app))

    if str(app.config["APP_ENV"]).casefold() == "production":
        raise RuntimeError(
            "Entra authentication in production requires ENTRA_USER_STORE_FACTORY or an "
            "ENTRA_USER_STORE backed by shared server-side storage."
        )
    return InMemoryUserStore()


def _resolve_user_store_factory(reference: object) -> Callable[[Flask], object]:
    factory = import_string(reference) if isinstance(reference, str) else reference
    if not callable(factory):
        raise RuntimeError("ENTRA_USER_STORE_FACTORY must resolve to a callable.")
    return cast(Callable[[Flask], object], factory)


def _validate_user_store(store: object) -> UserStore:
    required_methods = ("get", "save", "delete")
    if any(not callable(getattr(store, method_name, None)) for method_name in required_methods):
        raise RuntimeError(
            "The Entra user store must provide callable get, save, and delete methods."
        )
    return cast(UserStore, store)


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
