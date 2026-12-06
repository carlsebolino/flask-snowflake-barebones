"""Browser routes exposed only when the optional Entra plugin is enabled."""

from __future__ import annotations

from collections.abc import Mapping
from urllib.parse import urlsplit

from flask import Blueprint, abort, current_app, jsonify, redirect, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.plugins.entra_auth.models import OAuthToken
from app.plugins.entra_auth.services import AccessControlService, UserStore, user_from_claims

bp = Blueprint("entra_auth", __name__, url_prefix="/auth")


@bp.get("/login")
def login():
    """Start the Entra OpenID Connect authorization-code flow."""
    session.pop("entra_next_url", None)
    next_url = request.args.get("next")
    if next_url and _is_safe_local_url(next_url):
        session["entra_next_url"] = next_url

    redirect_uri = current_app.config["ENTRA_REDIRECT_URI"] or url_for(
        "entra_auth.callback", _external=True
    )
    return _oauth_client().authorize_redirect(redirect_uri)


@bp.get("/callback")
def callback():
    """Finish sign-in and attach the server-side OAuth token to current_user."""
    token_mapping = _oauth_client().authorize_access_token()
    claims = token_mapping.get("userinfo")
    if not isinstance(claims, Mapping):
        current_app.logger.warning("Entra callback did not contain verified OIDC user information.")
        abort(400, description="The identity provider did not return user information.")

    token = OAuthToken.from_mapping(token_mapping)
    user = user_from_claims(
        claims,
        token,
        role_claim=current_app.config["ENTRA_ROLE_CLAIM"],
    )
    _user_store().save(user)
    login_user(user)
    return redirect(session.pop("entra_next_url", url_for("main.index")))


@bp.get("/logout")
@login_required
def logout():
    """Clear the local authenticated session and its server-side token."""
    user_id = current_user.get_id()
    logout_user()
    if user_id:
        _user_store().delete(user_id)
    return redirect(url_for("main.index"))


@bp.get("/me")
@login_required
def me():
    """Return safe identity details and direct/effective roles, never the raw token."""
    direct_roles = tuple(role.code for role in current_user.roles)
    effective_roles = _access_control().effective_roles(current_user)
    permissions = _access_control().permissions(current_user)
    token_state = current_app.extensions["entra_token_service"].state(current_user)
    return jsonify(
        {
            "id": current_user.get_id(),
            "name": current_user.full_name,
            "email": current_user.email,
            "direct_roles": direct_roles,
            "effective_roles": tuple(role.code for role in effective_roles),
            "permissions": tuple(permission.code for permission in permissions),
            "permission_checks_enabled": current_app.config["ENTRA_PERMISSION_CHECKS_ENABLED"],
            "oauth_token": {"available": token_state.is_valid, "reason": token_state.reason},
        }
    )


def _oauth_client():
    return current_app.extensions["entra_oauth"].create_client("entra")


def _user_store() -> UserStore:
    return current_app.extensions["entra_user_store"]


def _access_control() -> AccessControlService:
    return current_app.extensions["entra_access_control"]


def _is_safe_local_url(value: str) -> bool:
    parsed_value = urlsplit(value)
    return not parsed_value.scheme and not parsed_value.netloc and value.startswith("/")
