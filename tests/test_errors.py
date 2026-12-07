import pytest
from flask import abort, jsonify, request

from app import create_app
from app.errors.responses import json_errors
from config import TestConfig


def test_unknown_page_keeps_friendly_html_error(client):
    response = client.get("/missing-page")

    assert response.status_code == 404
    assert response.content_type.startswith("text/html")
    assert b"That page is not here" in response.data


def test_api_prefix_returns_structured_json_for_routing_error(client):
    response = client.get("/api/missing-resource")

    assert response.status_code == 404
    assert response.content_type.startswith("application/json")
    payload = response.get_json()
    assert payload["error"]["code"] == 404
    assert payload["error"]["name"] == "Not Found"
    assert "not found" in payload["error"]["message"].lower()


def test_accept_header_requests_json_error_outside_api_prefix(client):
    response = client.get(
        "/missing-resource",
        headers={"Accept": "application/json"},
    )

    assert response.status_code == 404
    assert response.is_json


def test_neutral_accept_header_defaults_to_html(client):
    response = client.get(
        "/missing-resource",
        headers={"Accept": "*/*"},
    )

    assert response.status_code == 404
    assert response.content_type.startswith("text/html")


def test_json_errors_decorator_marks_a_json_route(app):
    @app.get("/reports/data")
    @json_errors
    def report_data():
        abort(422, description="The date range is invalid.")

    response = app.test_client().get("/reports/data")

    assert response.status_code == 422
    assert response.get_json() == {
        "error": {
            "code": 422,
            "name": "Unprocessable Entity",
            "message": "The date range is invalid.",
        }
    }


def test_json_request_body_selects_json_error(app):
    @app.post("/imports")
    def create_import():
        abort(400, description="The import document is incomplete.")

    response = app.test_client().post(
        "/imports",
        json={"name": "example"},
    )

    assert response.status_code == 400
    assert response.get_json()["error"]["message"] == "The import document is incomplete."


def test_malformed_json_uses_the_same_error_envelope(app):
    @app.post("/imports/parse")
    def parse_import():
        return jsonify(request.get_json())

    response = app.test_client().post(
        "/imports/parse",
        data="{not-valid-json",
        content_type="application/json",
    )

    assert response.status_code == 400
    assert response.get_json()["error"]["name"] == "Bad Request"


def test_generic_http_error_gets_a_friendly_page(app):
    @app.get("/invalid-request")
    def invalid_request():
        abort(400, description="Choose a valid report period.")

    response = app.test_client().get("/invalid-request")

    assert response.status_code == 400
    assert response.content_type.startswith("text/html")
    assert b"Bad Request" in response.data
    assert b"Choose a valid report period" in response.data


def test_json_method_error_preserves_allow_header(app):
    @app.get("/api/items")
    def list_items():
        return jsonify(items=[])

    response = app.test_client().post("/api/items")

    assert response.status_code == 405
    assert response.is_json
    assert "GET" in response.headers["Allow"]
    assert response.get_json()["error"]["name"] == "Method Not Allowed"


def test_json_500_hides_exception_details():
    class HandledExceptionConfig(TestConfig):
        PROPAGATE_EXCEPTIONS = False

    app = create_app(HandledExceptionConfig)

    @app.get("/api/crash")
    def api_crash():
        raise RuntimeError("private database details")

    response = app.test_client().get("/api/crash")

    assert response.status_code == 500
    assert response.get_json() == {
        "error": {
            "code": 500,
            "name": "Internal Server Error",
            "message": "The server could not complete the request. Please try again later.",
        }
    }
    assert b"private database details" not in response.data


def test_html_500_hides_exception_details():
    class HandledExceptionConfig(TestConfig):
        PROPAGATE_EXCEPTIONS = False

    app = create_app(HandledExceptionConfig)

    @app.get("/crash")
    def page_crash():
        raise RuntimeError("private database details")

    response = app.test_client().get("/crash")

    assert response.status_code == 500
    assert response.content_type.startswith("text/html")
    assert b"Something went wrong" in response.data
    assert b"private database details" not in response.data


def test_json_error_prefixes_are_configurable():
    class CustomPrefixConfig(TestConfig):
        JSON_ERROR_PATH_PREFIXES = ("/service",)

    app = create_app(CustomPrefixConfig)
    client = app.test_client()

    assert client.get("/service/missing").is_json
    assert not client.get("/api/missing").is_json


@pytest.mark.parametrize("path", ["/api", "/api/", "/api/items/1"])
def test_api_prefix_matches_only_complete_path_segments(client, path):
    assert client.get(path).is_json


def test_similar_non_api_prefix_keeps_html(client):
    response = client.get("/apiary/missing")

    assert not response.is_json
