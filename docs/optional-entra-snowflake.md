# Optional Entra ID and Snowflake OAuth plugins

These plugins add Microsoft Entra ID sign-in and token-authenticated Snowflake queries without
changing the basic Flask starter. Both features are switched off by default. A team can use this
repository in one of three modes:

| Mode                 | `ENTRA_AUTH_ENABLED` | `SNOWFLAKE_OAUTH_ENABLED` | Result                                                        |
| -------------------- | -------------------- | ------------------------- | ------------------------------------------------------------- |
| Flask starter only   | `false`              | `false`                   | No sign-in routes and no Snowflake connection are registered. |
| Entra authentication | `true`               | `false`                   | Adds sign-in, sign-out, user details, and role resolution.    |
| Entra plus Snowflake | `true`               | `true`                    | Also passes the current user's OAuth token to Snowflake.      |

This is a plug-in boundary under `app/plugins/`. The application factory imports and initializes a
plugin only when its feature flag is true.

## What happens during sign-in

1. A browser visits `/auth/login`.
2. Authlib starts the OpenID Connect authorization-code flow with Microsoft Entra ID.
3. Entra redirects the browser to `/auth/callback` after the user signs in.
4. Authlib validates the response and exposes the verified identity claims.
5. The app builds an `EntraUser`, attaches an `OAuthToken`, and signs in through Flask-Login.
6. Flask stores only the user's identifier in its signed browser session. The raw access token stays
   in the server-side user store and is never returned by `/auth/me`.
7. When Snowflake is enabled, `SnowflakeOAuthClient` takes the token from `current_user` and opens a
   connection with `authenticator="oauth"`.

The default user store is an in-memory implementation intended for local development, a prototype,
or a single process. It is erased on restart and is not shared by multiple Gunicorn workers or App
Service instances. Before production use, implement the `UserStore` contract with an approved
encrypted database or distributed cache and provide it as `ENTRA_USER_STORE` in application
configuration. Do not move access or refresh tokens into Flask's normal client-side session cookie;
that cookie is signed but not encrypted.

## One-time Entra and Snowflake administration

These steps normally need an Entra administrator and a Snowflake security administrator.

1. Register an application in Microsoft Entra ID.
2. Add `http://127.0.0.1:5001/auth/callback` as a local web redirect URI. Add the exact HTTPS
   callback URL for each deployed environment as well.
3. Create a client secret and place it only in local `.env` or Azure App Service settings.
4. If the app uses Entra app roles, define and assign them to users or groups. Entra normally places
   these values in the `roles` claim.
5. Configure Snowflake External OAuth for Entra ID. The issuer, JSON Web Key discovery URL, and
   audience configured in Snowflake must match the token issued by Entra.
6. Add the delegated Snowflake API scope supplied by your administrators to `ENTRA_SCOPES`. The
   token's audience and role scope must agree with the Snowflake security integration.

The project does not create tenant registrations or Snowflake security integrations automatically;
those are organization-level security decisions. Use the current vendor guides for exact admin
commands:

- [Authlib Flask OAuth client](https://docs.authlib.org/en/latest/oauth2/client/web/flask.html)
- [Microsoft identity platform OpenID Connect](https://learn.microsoft.com/en-us/entra/identity-platform/v2-protocols-oidc)
- [Snowflake External OAuth with Microsoft Entra ID](https://docs.snowflake.com/en/user-guide/oauth-azure)
- [Snowflake external OAuth security integration](https://docs.snowflake.com/en/sql-reference/sql/create-security-integration-oauth-external)

## Enable it locally

The Python packages are already listed in `requirements.txt`. After pulling this feature, refresh
the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
```

Copy the optional section from `.env.example` into the private `.env` file and fill in values from
your administrators. A minimal Entra-only example looks like this:

```dotenv
ENTRA_AUTH_ENABLED=true
ENTRA_TENANT_ID=your-tenant-id
ENTRA_CLIENT_ID=your-client-id
ENTRA_CLIENT_SECRET=keep-this-private
ENTRA_SCOPES=openid profile email
ENTRA_ROLE_CLAIM=roles
ENTRA_ROLE_HIERARCHY={"Admin":["Developer","Reader"],"Developer":"Reader"}
SNOWFLAKE_OAUTH_ENABLED=false
```

For Snowflake, also set:

```dotenv
ENTRA_SCOPES=openid profile email api://your-snowflake-resource/your-delegated-scope
SNOWFLAKE_OAUTH_ENABLED=true
SNOWFLAKE_ACCOUNT=your-organization-your-account
SNOWFLAKE_WAREHOUSE=YOUR_WAREHOUSE
SNOWFLAKE_DATABASE=YOUR_DATABASE
SNOWFLAKE_SCHEMA=PUBLIC
```

Keep `SNOWFLAKE_USER` blank to use the current user's email or preferred username. Usually keep
`SNOWFLAKE_ROLE` blank as well, because the approved OAuth scope determines which Snowflake role is
available. Your Snowflake administrator can tell you whether either override is required.

Start the project in the same two terminals used by the base template:

```powershell
npm run dev
```

```powershell
.\.venv\Scripts\Activate.ps1
flask --debug --app main:app run
```

Open <http://127.0.0.1:5001/auth/login>. After sign-in,
<http://127.0.0.1:5001/auth/me> shows safe user details, direct roles, effective roles, and whether a
usable token exists. It never shows the token itself.

## Configuration reference

| Setting                           | Purpose                                                                      |
| --------------------------------- | ---------------------------------------------------------------------------- |
| `ENTRA_AUTH_ENABLED`              | Registers the Entra plugin when `true`; defaults to `false`.                 |
| `ENTRA_TENANT_ID`                 | Entra tenant used to derive the discovery URL.                               |
| `ENTRA_CLIENT_ID`                 | Application registration's public client identifier.                         |
| `ENTRA_CLIENT_SECRET`             | Private application secret; never commit it.                                 |
| `ENTRA_SERVER_METADATA_URL`       | Optional OpenID Connect discovery URL override.                              |
| `ENTRA_SCOPES`                    | Space-separated OIDC and delegated API scopes.                               |
| `ENTRA_ROLE_CLAIM`                | Claim holding one role string or a list; defaults to `roles`.                |
| `ENTRA_ROLE_HIERARCHY`            | JSON mapping a directly assigned role to one or more inherited roles.        |
| `ENTRA_REDIRECT_URI`              | Optional exact callback URL, recommended when Azure proxy detection differs. |
| `ENTRA_TOKEN_EXPIRY_SKEW_SECONDS` | Rejects tokens close to expiry; defaults to 60 seconds.                      |
| `SNOWFLAKE_OAUTH_ENABLED`         | Registers the Snowflake client; requires Entra authentication.               |
| `SNOWFLAKE_ACCOUNT`               | Required Snowflake account identifier.                                       |
| `SNOWFLAKE_USER`                  | Optional username override; blank uses the signed-in identity.               |
| `SNOWFLAKE_WAREHOUSE`             | Optional default compute warehouse.                                          |
| `SNOWFLAKE_DATABASE`              | Optional default database.                                                   |
| `SNOWFLAKE_SCHEMA`                | Optional default schema.                                                     |
| `SNOWFLAKE_ROLE`                  | Optional role override; leave blank unless administrators require it.        |

If `ENTRA_SERVER_METADATA_URL` is blank, the plugin derives Microsoft's tenant-specific discovery
URL. Enabling a plugin with a missing required setting stops startup with a readable error instead
of failing during a request.

## Roles: one value, many values, and inheritance

`ENTRA_ROLE_CLAIM` may contain one string or a list of strings. Duplicate and blank values are
removed. The hierarchy accepts the same two forms:

```dotenv
ENTRA_ROLE_HIERARCHY={"Admin":["Developer","Reader"],"Developer":"Reader"}
```

Here a user directly assigned `Admin` has the effective roles `Admin`, `Developer`, and `Reader`.
The direct roles remain available separately on `current_user.roles`. Cycles such as
`{"Admin":"Reader","Reader":"Admin"}` stop application startup with an error.

Inside a request:

```python
from flask import current_app
from flask_login import current_user

direct_codes = [role.code for role in current_user.roles]
effective_roles = current_app.extensions["entra_role_hierarchy"].resolve(direct_codes)
effective_codes = [role.code for role in effective_roles]
```

## Query Snowflake

Keep SQL in a service or adapter rather than a large route handler. Obtain the registered client
inside a Flask application or request context:

```python
from app.plugins.snowflake_oauth import get_snowflake_client


def current_warehouse() -> str | None:
    return get_snowflake_client().fetch_value("select current_warehouse()")


def pump_names(site_code: str) -> list[str]:
    return get_snowflake_client().fetch_values(
        "select name from pumps where site_code = %(site_code)s",
        {"site_code": site_code},
    )
```

Available result helpers are:

| Method         | Return value                              |
| -------------- | ----------------------------------------- |
| `fetch_one`    | One complete row as a tuple, or `None`.   |
| `fetch_all`    | All rows as a list of tuples.             |
| `fetch_value`  | The first column of the first row.        |
| `fetch_values` | The first column from every returned row. |

Pass values separately as query parameters as shown above; never build SQL by joining untrusted
text. Each helper closes its cursor and connection. `connect()` is available for advanced cases,
but its caller must close the returned connection. `connection()` is the safer context manager.

## Azure App Service checklist

- Keep both feature flags `false` until the tenant and Snowflake integration are ready.
- Add enabled settings through App Service Configuration for both the staging slot and production.
- Mark environment-specific secrets and callback settings as deployment-slot settings so a slot swap
  does not exchange them.
- Use an exact HTTPS `ENTRA_REDIRECT_URI` in each environment and register every URI in Entra.
- Replace `InMemoryUserStore` before running multiple Gunicorn workers or multiple App Service
  instances. Store tokens encrypted and apply an appropriate retention policy.
- Do not log token mappings, access tokens, refresh tokens, client secrets, or `.env` contents.
- Confirm that the Entra token audience and issuer match the Snowflake security integration before
  diagnosing query permissions.

## Troubleshooting

| Symptom                                      | Check                                                                                          |
| -------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| App stops during startup                     | Read the missing-setting error and compare `.env` with `.env.example`.                         |
| Entra says the redirect URI does not match   | Register the exact callback URL, including scheme, host, port, and path.                       |
| `/auth/me` has no roles                      | Confirm app-role assignment and `ENTRA_ROLE_CLAIM`; groups are not automatically app roles.    |
| User becomes signed out after restart        | The local in-memory store was cleared; use a production server-side `UserStore`.               |
| Snowflake reports invalid audience or issuer | Compare Entra token configuration with the Snowflake External OAuth integration.               |
| Snowflake reports an unauthorized role       | Verify the delegated scope and leave `SNOWFLAKE_ROLE` blank unless the integration permits it. |
| Snowflake client says the token is expired   | Sign in again; the starter does not silently refresh tokens.                                   |

For safety, a token without an expiry is treated as invalid rather than usable forever.
