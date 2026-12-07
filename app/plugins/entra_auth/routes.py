"""Browser routes exposed only when the optional Entra plugin is enabled."""

from __future__ import annotations

import hmac
import secrets
from collections.abc import Mapping
from urllib.parse import unquote, urlsplit

from flask import Blueprint, abort, current_app, jsonify, redirect, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.errors.responses import json_errors
from app.plugins.entra_auth.models import OAuthToken
from app.plugins.entra_auth.services import AccessControlService, UserStore, user_from_claims

bp = Blueprint("entra_auth", __name__, url_prefix="/auth")
_LOGOUT_CSRF_SESSION_KEY = "entra_logout_csrf_token"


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


@bp.post("/logout")
@login_required
def logout():
    """Clear the local authenticated session and its server-side token."""
    if not _valid_logout_csrf_token(request.form.get("csrf_token")):
        abort(400, description="The logout request could not be verified.")

    user_id = current_user.get_id()
    logout_user()
    session.pop(_LOGOUT_CSRF_SESSION_KEY, None)
    if user_id:
        _user_store().delete(user_id)
    return redirect(url_for("main.index"))


@bp.get("/me")
@json_errors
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


def logout_csrf_token() -> str:
    """Return the session-bound token used by the local logout form."""
    token = session.get(_LOGOUT_CSRF_SESSION_KEY)
    if not isinstance(token, str) or not token:
        token = secrets.token_urlsafe(32)
        session[_LOGOUT_CSRF_SESSION_KEY] = token
    return token


def _valid_logout_csrf_token(supplied_token: str | None) -> bool:
    expected_token = session.get(_LOGOUT_CSRF_SESSION_KEY)
    return (
        isinstance(expected_token, str)
        and isinstance(supplied_token, str)
        and hmac.compare_digest(expected_token, supplied_token)
    )


def _is_safe_local_url(value: str) -> bool:
    decoded_value = unquote(value)
    if (
        not decoded_value.startswith("/")
        or decoded_value.startswith("//")
        or "\\" in decoded_value
        or any(ord(character) < 32 or ord(character) == 127 for character in decoded_value)
    ):
        return False
    parsed_value = urlsplit(value)
    return not parsed_value.scheme and not parsed_value.netloc
