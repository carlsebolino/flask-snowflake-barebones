"""Optional route-level permission checks for pages and API endpoints."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any, TypeVar, cast

from flask import abort, current_app
from flask_login import current_user

from app.plugins.entra_auth.services import AccessControlService

ViewFunction = TypeVar("ViewFunction", bound=Callable[..., Any])


def permission_required(
    *permission_codes: str,
    require_all: bool = True,
) -> Callable[[ViewFunction], ViewFunction]:
    """Protect a view when optional permission enforcement is enabled.

    Checks are an intentional no-op while ENTRA_PERMISSION_CHECKS_ENABLED is false. Once enabled,
    anonymous users follow Flask-Login's Entra sign-in redirect and authenticated users without the
    requested permission receive HTTP 403.
    """
    if not permission_codes or any(
        not isinstance(code, str) or not code.strip() for code in permission_codes
    ):
        raise ValueError("permission_required needs one or more non-empty permission codes.")
    normalized_codes = tuple(sorted({code.strip() for code in permission_codes}))

    def decorate(view_function: ViewFunction) -> ViewFunction:
        @wraps(view_function)
        def wrapped_view(*args: Any, **kwargs: Any):
            if not current_app.config.get("ENTRA_PERMISSION_CHECKS_ENABLED", False):
                return view_function(*args, **kwargs)

            if not current_user.is_authenticated:
                return current_app.extensions["entra_login_manager"].unauthorized()

            access_control: AccessControlService = current_app.extensions["entra_access_control"]
            if not access_control.has_permissions(
                current_user,
                normalized_codes,
                require_all=require_all,
            ):
                abort(403)
            return view_function(*args, **kwargs)

        return cast(ViewFunction, wrapped_view)

    return decorate
