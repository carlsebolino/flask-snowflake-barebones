# Architecture and scaling

> **For:** developers, technical reviewers, and AI coding agents adding Flask behavior.
>
> **Read first:** [Project files in plain language](project-files.md) if the repository structure is
> unfamiliar.

## Why the application is arranged this way

`main.py` is deliberately tiny. It imports `create_app()` from `app/__init__.py`, which constructs one
Flask instance, loads a configuration class, registers blueprints, and installs template helpers.
This is the application-factory pattern used in Miguel Grinberg's Flask examples. It lets tests make
isolated app instances and prevents feature modules from depending on a global application object.

Each product area is a blueprint. Today `main` owns the landing page and health endpoint, while
`errors` owns shared HTTP error handlers. As the product grows, add sibling packages instead of
adding unrelated routes to `main`.

```text
request
  -> create_app()
      -> configuration
      -> main blueprint
      -> errors blueprint
      -> Vite/Jinja helpers
  -> route
  -> service (when business logic is needed)
  -> adapter (when an external system is needed)
```

## Add a feature blueprint

For an `accounts` area, create the following files:

```text
app/accounts/
├── __init__.py
├── routes.py
├── services.py       # add only when there is reusable business logic
└── forms.py          # add only when forms exist
app/templates/accounts/
└── index.html
tests/
└── test_accounts.py
```

Declare `bp = Blueprint("accounts", __name__, url_prefix="/accounts")` in the package's
`__init__.py`, import its routes at the bottom of that file, and register it in `create_app()`. Refer
to endpoints as `url_for("accounts.index")`. This keeps route names explicit across packages.

## Configuration and secrets

Root `config.py` follows a single flow:

1. Resolve the repository root.
2. Load `.env` for local development with `python-dotenv`.
3. Read values from `os.environ` into a configuration class.
4. Pass that class to `app.config.from_object()` inside the factory.

The process environment wins over `.env`, so Azure App Service settings override local defaults.
`.env.example` documents names but contains no usable secret. `.env` is ignored by Git. Production
startup fails if the placeholder secret remains.

The committed `.flaskenv` contains only non-secret Flask CLI defaults. It selects local port 5001 so
the development command works on Windows machines where port 5000 is reserved. Deployment does not
use this development server; Azure starts Gunicorn on port 8000.

When configuration grows, add explicit keys to `Config` and `.env.example`. Keep access through
`current_app.config` inside request code. Do not call `load_dotenv` from blueprints and do not read
environment variables throughout the codebase; one configuration boundary is easier to test.

## Add Flask extensions

When the app needs SQLAlchemy, Flask-Migrate, login handling, caching, or similar extensions:

1. Create `app/extensions.py`.
2. Construct extensions there without an app, for example `db = SQLAlchemy()`.
3. Call `db.init_app(app)` in `create_app()`.
4. Import the extension instance—not the Flask app—from feature modules.

This preserves the factory and supports multiple test instances.

Relational persistence is not installed or required by the current starter. When a feature needs
it, follow [Backend development with Flask and SQLAlchemy](backend-development.md) for the shared
extension, configuration, model, service, transaction, testing, and deployment conventions. Use the
linked migration and seeding runbooks rather than inventing feature-specific database lifecycle
commands.

## Shared error boundary

The `errors` blueprint registers application-wide handlers for standard HTTP exceptions and safe
500 responses. The same handler preserves the original status and protocol headers, then selects a
friendly Jinja page or the shared JSON envelope. API selection uses an explicit `@json_errors`
marker, configured path prefixes, JSON request bodies, or the client's `Accept` header.

Do not duplicate broad error handlers inside product blueprints. A route should call `abort` with an
appropriate status and safe description, then let the shared boundary format the response. Read
[Graceful error handling for pages and JSON APIs](error-handling.md) before adding error behavior or
a JSON endpoint.

## Optional plugin boundary

Features that the starter must run without belong under `app/plugins/`. The application factory
calls `init_optional_plugins()` after the normal blueprints and Vite helpers are registered. That
function imports a plugin only when its configuration flag is enabled.

The included Entra and Snowflake plugins show the intended split:

```text
app/plugins/
├── entra_auth/         identity model, roles, permissions, token state, and auth routes
└── snowflake_oauth/    Snowflake adapter that consumes the authenticated user's token
```

Entra can be enabled alone. Snowflake requires Entra because its connection token comes from
`current_user`. Both are off by default, so a team can continue using the basic Flask template.
Keep provider-specific code inside its plugin and expose a small application-facing helper instead
of importing vendor APIs throughout route modules. See
[Optional Entra ID and Snowflake OAuth plugins](optional-entra-snowflake.md) for configuration,
security boundaries, and examples.

Route permissions are optional even when Entra sign-in is enabled: routes without a permission
decorator remain unchanged. Product blueprints may import `permission_required` from
`app.plugins.entra_auth.access`. A decorated view fails closed with HTTP 403 while permission checks
are disabled; when explicitly enabled, the access-control service resolves permissions from direct
and inherited roles. A deliberately public fallback requires the visible
`allow_when_disabled=True` decorator option.

Local development may use the in-memory user store. Production startup requires an importable
`ENTRA_USER_STORE_FACTORY` (or a programmatically supplied store) so all Gunicorn workers and App
Service instances share encrypted server-side identity and token state.

## Frontend boundary

Vite treats `frontend/src/main.js` as the only entry point. It imports the Sass theme and small
client-side behaviors. During development, Flask points at the Vite server. During build, Vite
writes hashed assets plus `.vite/manifest.json` under `app/static/dist`; `app/vite.py` resolves those
hashes for Jinja.

Change global brand tokens in `frontend/src/styles/main.scss`. Prefer Bootstrap utilities and
components for feature layouts. If a feature needs substantial CSS or JavaScript, give it a module
inside `frontend/src/components` and import that module from the entry point. Introduce a frontend
framework only after the team records why the additional lifecycle and bundle cost are justified.
Follow `docs/style-guide.md` for typography, color, borders, spacing, themes, and the approved font
CDN integration point.

## Growth checkpoints

- Add a service layer when route handlers start making decisions rather than translating HTTP.
- Add adapter interfaces before integrating Snowflake, queues, email, or third-party APIs.
- Add Flask-Migrate with the first persistent schema, commit the migration repository, and validate
  its revisions against an isolated database before any schema reaches a shared environment.
- Split pipeline templates only after more than one application consumes the same steps.
- Replace in-process work with a queue when a request would otherwise wait on slow or retryable work.
- Add structured logging and telemetry before production traffic, keeping credentials in App Service.

## Related guides

- [Project files in plain language](project-files.md)
- [Development and quality](development.md)
- [Backend development with Flask and SQLAlchemy](backend-development.md)
- [Database migrations](database-migrations.md)
- [Database seeding](database-seeding.md)
- [Graceful error handling](error-handling.md)
- [Optional Entra ID and Snowflake OAuth plugins](optional-entra-snowflake.md)
- [Interface style guide](style-guide.md)
