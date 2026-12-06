from datetime import UTC, datetime, timedelta

import pytest

from app import create_app
from app.plugins.entra_auth.models import EntraUser, OAuthToken
from app.plugins.entra_auth.services import OAuthTokenUnavailableError
from app.plugins.snowflake_oauth.client import SnowflakeOAuthClient
from config import TestConfig


class SnowflakeTestConfig(TestConfig):
    ENTRA_AUTH_ENABLED = True
    ENTRA_TENANT_ID = "example-tenant"
    ENTRA_CLIENT_ID = "example-client"
    ENTRA_CLIENT_SECRET = "not-a-real-secret"
    SNOWFLAKE_OAUTH_ENABLED = True
    SNOWFLAKE_ACCOUNT = "example-account"
    SNOWFLAKE_WAREHOUSE = "EXAMPLE_WAREHOUSE"
    SNOWFLAKE_DATABASE = "EXAMPLE_DATABASE"
    SNOWFLAKE_SCHEMA = "PUBLIC"


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows
        self.execute_calls = []
        self.closed = False

    def execute(self, query, parameters=None):
        self.execute_calls.append((query, parameters))
        return self

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, rows):
        self.cursor_instance = FakeCursor(rows)
        self.closed = False

    def cursor(self):
        return self.cursor_instance

    def close(self):
        self.closed = True


def make_user(*, expired=False):
    expiry_delta = timedelta(minutes=-5 if expired else 5)
    return EntraUser(
        id="user-123",
        full_name="Example User",
        email="user@example.com",
        oauth_token=OAuthToken(
            access_token="snowflake-access-token",
            expires_at=datetime.now(UTC) + expiry_delta,
        ),
    )


def test_snowflake_plugin_requires_entra():
    class MissingEntraConfig(TestConfig):
        SNOWFLAKE_OAUTH_ENABLED = True
        SNOWFLAKE_ACCOUNT = "example-account"

    with pytest.raises(RuntimeError, match="requires ENTRA_AUTH_ENABLED"):
        create_app(MissingEntraConfig)


def test_snowflake_plugin_requires_account():
    class MissingAccountConfig(SnowflakeTestConfig):
        SNOWFLAKE_ACCOUNT = None

    with pytest.raises(RuntimeError, match="SNOWFLAKE_ACCOUNT"):
        create_app(MissingAccountConfig)


def test_client_uses_current_user_token_and_returns_rows_and_values():
    app = create_app(SnowflakeTestConfig)
    connections = []
    connection_options = []

    def fake_connector(**options):
        connection_options.append(options)
        connection = FakeConnection([("alpha", 1), ("beta", 2)])
        connections.append(connection)
        return connection

    client = SnowflakeOAuthClient(
        app.config,
        app.extensions["entra_token_service"],
        connector_factory=fake_connector,
    )
    user = make_user()

    assert client.fetch_one("select name, count from example", user=user) == ("alpha", 1)
    assert client.fetch_all("select name, count from example", user=user) == [
        ("alpha", 1),
        ("beta", 2),
    ]
    assert client.fetch_value("select name from example", user=user) == "alpha"
    assert client.fetch_values("select name from example", {"limit": 2}, user=user) == [
        "alpha",
        "beta",
    ]

    assert connection_options[0]["authenticator"] == "oauth"
    assert connection_options[0]["token"] == "snowflake-access-token"
    assert connection_options[0]["user"] == "user@example.com"
    assert connections[-1].cursor_instance.execute_calls == [
        ("select name from example", {"limit": 2})
    ]
    assert all(connection.closed for connection in connections)
    assert all(connection.cursor_instance.closed for connection in connections)


def test_client_rejects_an_expired_token():
    app = create_app(SnowflakeTestConfig)
    client = app.extensions["snowflake_oauth"]

    with pytest.raises(OAuthTokenUnavailableError, match="expired"):
        client.fetch_value("select 1", user=make_user(expired=True))
