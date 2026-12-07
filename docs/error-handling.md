# Graceful error handling for pages and JSON APIs

> **For:** beginners, application developers, reviewers, and AI agents adding routes.
>
> **Purpose:** explain how Flask errors become useful HTML pages or predictable JSON without
> exposing private implementation details.

An HTTP error is still a normal HTTP response. It has a status code, headers, and a body that helps
the caller decide what to do next. This project uses one application-wide error boundary so pages
and API routes keep those HTTP details while presenting the body in the most useful format.

## The outcome

The same missing resource can be represented in two ways.

A person opening a page receives the styled 404 page:

```text
GET /missing-page
Accept: text/html

404 Not Found
Content-Type: text/html
```

An API client receives a stable JSON envelope:

```json
{
  "error": {
    "code": 404,
    "name": "Not Found",
    "message": "The requested URL was not found on the server."
  }
}
```

Both responses keep status `404`. A JSON error is not a successful `200` response with an error
message inside it.

## How Flask reaches the handler

```text
request
  -> Flask matches a route
      -> no matching URL: 404
      -> wrong HTTP method: 405
      -> route calls abort(...): chosen HTTP error
      -> unexpected exception: safe 500 in non-debug environments
  -> shared error boundary
      -> decide HTML or JSON
      -> keep the original status and protocol headers
      -> replace only the response body
```

`app/errors/handlers.py` registers application-wide handlers. Registering them for
`HTTPException` covers standard errors such as 400, 401, 403, 404, 405, 409, 415, and 422 without a
separate Python function for every status. The dedicated 500 registration also handles unexpected
production exceptions.

The handlers begin with Werkzeug's `error.get_response()`. That matters because it retains useful
headers—for example, a 405 response's `Allow` header—while the application replaces the default body
with HTML or JSON.

## How the application chooses JSON or HTML

`app/errors/responses.py` checks these signals in order:

1. The matched view uses `@json_errors`.
2. The URL is under a configured JSON prefix such as `/api`.
3. The request body has `Content-Type: application/json`.
4. The client prefers `application/json` over `text/html` in its `Accept` header.
5. With no clear JSON signal, the safer default for this web application is HTML.

This combination handles routing failures, ordinary browser pages, JavaScript calls, and API routes.
It also avoids treating a neutral `Accept: */*` request as JSON merely because JSON appeared first in
a server-side list.

### Automatic API path

Routes and missing URLs under `/api` automatically receive JSON errors. The prefix is configured in
root `config.py` and documented in `.env.example`:

```dotenv
JSON_ERROR_PATH_PREFIXES=/api
```

Use a comma-separated value when an application has more than one API area:

```dotenv
JSON_ERROR_PATH_PREFIXES=/api,/service,/integrations
```

Matching uses complete path segments. `/api` and `/api/pumps` match; `/apiary` does not.

### Explicit JSON route

A JSON route outside a configured prefix should declare its response behavior:

```python
from flask import Blueprint, abort, jsonify

from app.errors.responses import json_errors

bp = Blueprint("reports", __name__, url_prefix="/reports")


@bp.get("/data")
@json_errors
def report_data():
    report = find_report()
    if report is None:
        abort(404, description="The report was not found.")
    return jsonify(report)
```

Place `@json_errors` below the Flask route decorator, as shown. It changes only error rendering; it
does not modify a successful response. The existing `/health` JSON route uses this marker.

### Client-requested JSON

A caller can request JSON explicitly even outside an API prefix:

```http
GET /missing-resource HTTP/1.1
Accept: application/json
```

JavaScript can do the same:

```javascript
const response = await fetch("/reports/data", {
  headers: { Accept: "application/json" },
});
```

## Raise expected HTTP errors with `abort`

Use `abort` when the route understands the problem and knows the correct HTTP status:

```python
from flask import abort


def load_report(report_id: int):
    report = repository.find(report_id)
    if report is None:
        abort(404, description="The report was not found.")
    return report
```

Common statuses are:

| Status | Name                   | Use it when…                                                             |
| -----: | ---------------------- | ------------------------------------------------------------------------ |
|    400 | Bad Request            | The request shape or values are invalid.                                 |
|    401 | Unauthorized           | Authentication is required or no longer valid.                           |
|    403 | Forbidden              | The user is authenticated but lacks permission.                          |
|    404 | Not Found              | The URL or requested record does not exist.                              |
|    405 | Method Not Allowed     | The URL exists but not for the requested HTTP method. Flask raises this. |
|    409 | Conflict               | The request conflicts with current resource state.                       |
|    415 | Unsupported Media Type | The endpoint requires JSON but received another content type.            |
|    422 | Unprocessable Entity   | The format is valid but the supplied business values cannot be used.     |

Descriptions may be shown to users and API clients. Keep them helpful but free of SQL, tokens,
connection strings, stack traces, internal hostnames, or other private details.

## Friendly HTML pages

The project has tailored templates for the most common page errors:

| Status | Template                        |
| -----: | ------------------------------- |
|    403 | `app/templates/errors/403.html` |
|    404 | `app/templates/errors/404.html` |
|    500 | `app/templates/errors/500.html` |

Other HTTP statuses use `app/templates/errors/http_error.html`, which displays the status, standard
name, safe message, and a route back to the home page. Add a status-specific template only when the
user genuinely needs different guidance, then add it to `_PAGE_TEMPLATES` in
`app/errors/handlers.py`.

## Safe unexpected errors

An unexpected exception becomes a 500 response outside debug mode. Flask logs the original
exception, while this project returns only:

```json
{
  "error": {
    "code": 500,
    "name": "Internal Server Error",
    "message": "The server could not complete the request. Please try again later."
  }
}
```

The exception text is never inserted into the HTML or JSON response. That prevents a message from
revealing database details, secrets, source paths, or implementation internals.

During local development with `flask --debug --app main:app run`, Flask keeps its interactive
debugger for unexpected exceptions. The friendly 500 handler is intended for non-debug deployments;
do not enable debug mode in Azure production.

## Error handling with protected routes

`@permission_required` raises HTTP 403 when an authenticated user lacks access. The same shared
boundary handles it:

- a protected HTML page receives the friendly 403 template;
- a protected JSON route marked with `@json_errors` receives the JSON envelope;
- an anonymous browser page follows the local Entra sign-in redirect;
- an anonymous JSON route receives a JSON 401 response instead of HTML;
- a decorated route fails closed with 403 while permission enforcement is disabled, unless the
  route explicitly declares `allow_when_disabled=True` for a genuinely public fallback.

Decorators can be combined as follows:

```python
@bp.get("/api-data")
@json_errors
@permission_required("reports.view")
def api_data():
    return jsonify(items=[])
```

The Entra `/auth/me` route uses the same marker, so an unsigned caller receives the standard JSON
401 envelope. Authentication redirects are reserved for interactive HTML pages.

## Test new error behavior

Focused tests live in `tests/test_errors.py`. They cover HTML and JSON 404 responses, content
negotiation, explicit JSON routes, JSON request bodies, generic HTTP pages, preserved 405 headers,
safe 500 responses, configurable prefixes, and path-boundary matching.

Run them with:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_errors.py
```

When adding a route, test at least:

1. its successful response;
2. one expected failure raised with `abort`;
3. the exact status code and response format;
4. that private exception details are absent from any 500 response.

## Mistakes to avoid

- Do not catch every exception inside each route. Let unexpected failures reach Flask so they are
  logged and converted to a safe 500 response.
- Do not return status 200 for an error.
- Do not return HTML to a documented JSON API.
- Do not expose `str(exception)` or a traceback in an API response.
- Do not replace an `HTTPException` with a new response that loses headers such as `Allow` or
  `WWW-Authenticate`.
- Do not add a special error schema in one blueprint; clients should be able to rely on the shared
  envelope.

## Official references

- [Flask: Handling Application Errors](https://flask.palletsprojects.com/en/stable/errorhandling/)
- [Flask: Returning API Errors as JSON](https://flask.palletsprojects.com/en/stable/errorhandling/#returning-api-errors-as-json)
- [Werkzeug HTTP exceptions](https://werkzeug.palletsprojects.com/en/stable/exceptions/)
