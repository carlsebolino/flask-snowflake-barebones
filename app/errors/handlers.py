from flask import current_app, render_template
from werkzeug.exceptions import HTTPException, InternalServerError

from app.errors import bp
from app.errors.responses import request_uses_json_errors

_PAGE_TEMPLATES = {
    403: "errors/403.html",
    404: "errors/404.html",
    500: "errors/500.html",
}
_INTERNAL_ERROR_MESSAGE = "The server could not complete the request. Please try again later."


@bp.app_errorhandler(HTTPException)
def http_error(error: HTTPException):
    """Render every known HTTP error without losing its status or headers."""
    return _render_error_response(error)


@bp.app_errorhandler(500)
def internal_error(error: InternalServerError):
    """Hide exception details while returning the appropriate HTML or JSON response."""
    return _render_error_response(error)


def _render_error_response(error: HTTPException):
    response = error.get_response()
    status_code = error.code or 500
    error_name = error.name or "Internal Server Error"
    error_message = (
        _INTERNAL_ERROR_MESSAGE if status_code >= 500 else str(error.description or error_name)
    )

    if request_uses_json_errors():
        response.set_data(
            current_app.json.dumps(
                {
                    "error": {
                        "code": status_code,
                        "name": error_name,
                        "message": error_message,
                    }
                }
            )
        )
        response.content_type = "application/json"
        return response

    template_name = _PAGE_TEMPLATES.get(status_code, "errors/http_error.html")
    response.set_data(
        render_template(
            template_name,
            error_code=status_code,
            error_name=error_name,
            error_message=error_message,
        )
    )
    response.content_type = "text/html; charset=utf-8"
    return response
