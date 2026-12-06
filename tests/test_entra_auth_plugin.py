from datetime import UTC, datetime, timedelta

import pytest
from flask import redirect

from app import create_app
from app.plugins.entra_auth.models import EntraUser, OAuthToken, Role
from app.plugins.entra_auth.services import (
    OAuthTokenService,
    OAuthTokenUnavailableError,
    RoleHierarchy,
    normalize_string_values,
)
from config import TestConfig


class EntraTestConfig(TestConfig):
    ENTRA_AUTH_ENABLED = True
    ENTRA_TENANT_ID = "example-tenant"
    ENTRA_CLIENT_ID = "example-client"
    ENTRA_CLIENT_SECRET = "not-a-real-secret"
    ENTRA_ROLE_HIERARCHY = '{"Admin":["Developer","Reader"],"Developer":"Reader"}'
    ENTRA_ROLE_PERMISSIONS = (
        '{"Reader":"dashboard.view","Developer":["reports.export","snowflake.query"]}'
    )


class FakeOAuthClient:
    def authorize_redirect(self, redirect_uri):
        return redirect(f"https://identity.example/authorize?redirect_uri={redirect_uri}")

    def authorize_access_token(self):
        return {
            "access_token": "test-access-token",
            "expires_in": 3600,
            "userinfo": {
                "sub": "user-123",
                "name": "Example User",
                "preferred_username": "user@example.com",
                "roles": ["Admin"],
            },
        }


def test_plugins_are_not_registered_by_default(app, client):
    assert client.get("/auth/login").status_code == 404
    assert "entra_oauth" not in app.extensions
    assert "snowflake_oauth" not in app.extensions


def test_entra_plugin_requires_configuration():
    class MissingEntraConfig(TestConfig):
        ENTRA_AUTH_ENABLED = True

    with pytest.raises(RuntimeError, match="ENTRA_CLIENT_ID"):
        create_app(MissingEntraConfig)


def test_entra_callback_attaches_token_and_resolves_roles(monkeypatch):
    app = create_app(EntraTestConfig)
    fake_client = FakeOAuthClient()
    monkeypatch.setattr(app.extensions["entra_oauth"], "create_client", lambda _name: fake_client)
    client = app.test_client()

    login_response = client.get("/auth/login?next=/auth/me")
    assert login_response.status_code == 302
    assert login_response.location.startswith("https://identity.example/authorize")

    callback_response = client.get("/auth/callback")
    assert callback_response.status_code == 302
    assert callback_response.location == "/auth/me"

    response = client.get("/auth/me")
    assert response.status_code == 200
    assert response.get_json() == {
        "id": "user-123",
        "name": "Example User",
        "email": "user@example.com",
        "direct_roles": ["Admin"],
        "effective_roles": ["Admin", "Developer", "Reader"],
        "permissions": ["dashboard.view", "reports.export", "snowflake.query"],
        "permission_checks_enabled": False,
        "oauth_token": {"available": True, "reason": None},
    }

    with app.test_request_context():
        stored_user = app.extensions["entra_user_store"].get("user-123")
        assert stored_user.oauth_token.access_token == "test-access-token"

    assert client.get("/auth/logout").status_code == 302
    assert app.extensions["entra_user_store"].get("user-123") is None


def test_callback_rejects_missing_verified_user_information(monkeypatch):
    app = create_app(EntraTestConfig)

    class MissingUserInfoClient(FakeOAuthClient):
        def authorize_access_token(self):
            return {"access_token": "test-access-token", "expires_in": 3600}

    monkeypatch.setattr(
        app.extensions["entra_oauth"],
        "create_client",
        lambda _name: MissingUserInfoClient(),
    )

    assert app.test_client().get("/auth/callback").status_code == 400


@pytest.mark.parametrize(
    ("claim", "expected"),
    [
        ("Reader", ("Reader",)),
        (["Reader", "Admin", "Reader"], ("Admin", "Reader")),
        (["Reader", 123], ("Reader",)),
        (None, ()),
    ],
)
def test_role_claim_accepts_single_or_multiple_values(claim, expected):
    assert normalize_string_values(claim) == expected


def test_role_hierarchy_rejects_cycles():
    with pytest.raises(ValueError, match="cycle"):
        RoleHierarchy('{"Admin":"Reader","Reader":"Admin"}')


def test_token_service_accepts_valid_token_and_rejects_expired_token():
    now = datetime(2026, 1, 1, tzinfo=UTC)
    user = EntraUser(
        id="user-123",
        full_name="Example User",
        email="user@example.com",
        roles=(Role("Reader"),),
        oauth_token=OAuthToken(
            access_token="test-token",
            expires_at=now + timedelta(minutes=5),
        ),
    )
    token_service = OAuthTokenService(expiry_skew_seconds=60)

    assert token_service.access_token(user, now=now) == "test-token"

    user.oauth_token.expires_at = now
    with pytest.raises(OAuthTokenUnavailableError, match="expired"):
        token_service.access_token(user, now=now)

    user.oauth_token.expires_at = None
    with pytest.raises(OAuthTokenUnavailableError, match="invalid"):
        token_service.access_token(user, now=now)
