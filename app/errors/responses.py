"""Choose safe HTML or JSON error responses for the current request."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from flask import current_app, request

_JSON_ERRORS_ATTRIBUTE = "_uses_json_error_responses"


def json_errors[ViewFunction: Callable[..., Any]](
    view_function: ViewFunction,
) -> ViewFunction:
    """Mark a route as an API endpoint that should receive JSON errors."""
    setattr(view_function, _JSON_ERRORS_ATTRIBUTE, True)
    return view_function


def request_uses_json_errors() -> bool:
    """Return whether the current request should receive a JSON error body."""
    if _endpoint_uses_json_errors() or _path_uses_json_errors():
        return True
    if request.is_json:
        return True

    accepted_types = request.accept_mimetypes
    return accepted_types["application/json"] > accepted_types["text/html"]


def _endpoint_uses_json_errors() -> bool:
    if request.endpoint is None:
        return False
    view_function = current_app.view_functions.get(request.endpoint)
    return bool(view_function and getattr(view_function, _JSON_ERRORS_ATTRIBUTE, False))


def _path_uses_json_errors() -> bool:
    for configured_prefix in current_app.config.get("JSON_ERROR_PATH_PREFIXES", ()):
        prefix = f"/{str(configured_prefix).strip('/')}"
        if prefix == "/" or request.path == prefix or request.path.startswith(f"{prefix}/"):
            return True
    return False
