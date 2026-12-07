import pytest
from flask import Flask

from app import create_app
from app.errors.responses import json_errors
from app.plugins.entra_auth.access import permission_required
from app.plugins.entra_auth.models import EntraUser, Role
from config import TestConfig


class PermissionTestConfig(TestConfig):
    ENTRA_AUTH_ENABLED = True
    ENTRA_PERMISSION_CHECKS_ENABLED = True
    ENTRA_TENANT_ID = "example-tenant"
    ENTRA_CLIENT_ID = "example-client"
    ENTRA_CLIENT_SECRET = "not-a-real-secret"
    ENTRA_ROLE_HIERARCHY = '{"Admin":"Developer","Developer":"Reader"}'
    ENTRA_ROLE_PERMISSIONS = (
        '{"Reader":"dashboard.view",'
        '"Developer":["reports.export","snowflake.query"],'
        '"Admin":"users.manage"}'
    )


def register_protected_routes(app: Flask) -> None:
    @app.get("/dashboard")
    @permission_required("dashboard.view")
    def dashboard():
        return "dashboard"

    @app.get("/reports")
    @permission_required("dashboard.view", "reports.export")
    def reports():
        return "reports"

    @app.get("/reports-or-dashboard")
    @permission_required("dashboard.view", "reports.export", require_all=False)
    def reports_or_dashboard():
        return "reports or dashboard"

    @app.get("/reports/data")
    @json_errors
    @permission_required("reports.export")
    def report_data():
        return {"items": []}


def sign_in(client, app, *role_codes: str) -> None:
    user = EntraUser(
        id="permission-user",
        full_name="Permission User",
        email="permission.user@example.com",
        roles=tuple(Role(code) for code in role_codes),
    )
    app.extensions["entra_user_store"].save(user)
    with client.session_transaction() as session:
        session["_user_id"] = user.id
        session["_fresh"] = True


def test_permission_decorator_fails_closed_when_checks_are_disabled():
    app = create_app(TestConfig)

    @app.get("/optional-page")
    @permission_required("dashboard.view")
    def optional_page():
        return "base template remains available"

    response = app.test_client().get("/optional-page")

    assert response.status_code == 403
    assert b"You do not have access to this page" in response.data
    assert "entra_access_control" not in app.extensions


def test_public_fallback_requires_an_explicit_decorator_option():
    app = create_app(TestConfig)

    @app.get("/public-fallback")
    @permission_required("dashboard.view", allow_when_disabled=True)
    def public_fallback():
        return "deliberately public"

    response = app.test_client().get("/public-fallback")

    assert response.status_code == 200
    assert response.text == "deliberately public"


def test_permission_decorator_fails_closed_when_entra_is_enabled_without_checks():
    class EntraWithoutPermissionChecksConfig(PermissionTestConfig):
        ENTRA_PERMISSION_CHECKS_ENABLED = False

    app = create_app(EntraWithoutPermissionChecksConfig)
    register_protected_routes(app)

    response = app.test_client().get("/reports")

    assert response.status_code == 403
    assert "snowflake_oauth" not in app.extensions


def test_permission_checks_require_entra_authentication():
    class PermissionWithoutEntraConfig(TestConfig):
        ENTRA_PERMISSION_CHECKS_ENABLED = True

    with pytest.raises(RuntimeError, match="requires ENTRA_AUTH_ENABLED"):
        create_app(PermissionWithoutEntraConfig)


def test_role_permission_mapping_must_be_a_json_object():
    class InvalidPermissionMappingConfig(PermissionTestConfig):
        ENTRA_ROLE_PERMISSIONS = '["dashboard.view"]'

    with pytest.raises(ValueError, match="must be a JSON object"):
        create_app(InvalidPermissionMappingConfig)


def test_role_permission_values_must_be_strings_or_lists():
    class InvalidPermissionValuesConfig(PermissionTestConfig):
        ENTRA_ROLE_PERMISSIONS = '{"Reader":{"dashboard.view":true}}'

    with pytest.raises(ValueError, match="values must be a string or a list"):
        create_app(InvalidPermissionValuesConfig)


def test_anonymous_user_is_redirected_to_entra_login():
    app = create_app(PermissionTestConfig)
    register_protected_routes(app)

    response = app.test_client().get("/dashboard")

    assert response.status_code == 302
    assert "/auth/login" in response.location
    assert "next=" in response.location


def test_anonymous_user_receives_json_401_for_marked_api_route():
    app = create_app(PermissionTestConfig)
    register_protected_routes(app)

    response = app.test_client().get("/reports/data")

    assert response.status_code == 401
    assert response.is_json
    assert response.get_json()["error"] == {
        "code": 401,
        "name": "Unauthorized",
        "message": "Authentication is required.",
    }


def test_direct_role_permission_allows_page():
    app = create_app(PermissionTestConfig)
    register_protected_routes(app)
    client = app.test_client()
    sign_in(client, app, "Reader")

    response = client.get("/dashboard")

    assert response.status_code == 200
    assert response.text == "dashboard"


def test_inherited_role_permissions_allow_page():
    app = create_app(PermissionTestConfig)
    register_protected_routes(app)
    client = app.test_client()
    sign_in(client, app, "Admin")

    assert client.get("/reports").status_code == 200

    access_control = app.extensions["entra_access_control"]
    user = app.extensions["entra_user_store"].get("permission-user")
    assert [permission.code for permission in access_control.permissions(user)] == [
        "dashboard.view",
        "reports.export",
        "snowflake.query",
        "users.manage",
    ]


def test_missing_permission_returns_friendly_forbidden_page():
    app = create_app(PermissionTestConfig)
    register_protected_routes(app)
    client = app.test_client()
    sign_in(client, app, "Reader")

    response = client.get("/reports")

    assert response.status_code == 403
    assert b"You do not have access to this page" in response.data


def test_missing_permission_returns_json_for_marked_api_route():
    app = create_app(PermissionTestConfig)
    register_protected_routes(app)
    client = app.test_client()
    sign_in(client, app, "Reader")

    response = client.get("/reports/data")

    assert response.status_code == 403
    error = response.get_json()["error"]
    assert error["code"] == 403
    assert error["name"] == "Forbidden"
    assert error["message"]


def test_any_permission_mode_accepts_one_matching_permission():
    app = create_app(PermissionTestConfig)
    register_protected_routes(app)
    client = app.test_client()
    sign_in(client, app, "Reader")

    assert client.get("/reports-or-dashboard").status_code == 200


@pytest.mark.parametrize("permission_codes", [(), ("",), ("dashboard.view", None)])
def test_permission_decorator_rejects_empty_or_invalid_codes(permission_codes):
    with pytest.raises(ValueError, match="one or more non-empty"):
        permission_required(*permission_codes)
