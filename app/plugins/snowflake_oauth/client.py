"""Snowflake connector that reuses the current Entra user's OAuth token."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import Any

from flask_login import current_user
from snowflake.connector import connect as snowflake_connect

from app.plugins.entra_auth.models import EntraUser
from app.plugins.entra_auth.services import OAuthTokenService

ConnectorFactory = Callable[..., Any]


class SnowflakeOAuthClient:
    """Open token-authenticated connections and return rows or scalar values."""

    def __init__(
        self,
        config: Mapping[str, Any],
        token_service: OAuthTokenService,
        *,
        connector_factory: ConnectorFactory = snowflake_connect,
    ) -> None:
        self._config = config
        self._token_service = token_service
        self._connector_factory = connector_factory

    def connect(self, user: EntraUser | None = None):
        """Return an open Snowflake connection; the caller is responsible for closing it."""
        authenticated_user = self._authenticated_user(user)
        access_token = self._token_service.access_token(authenticated_user)
        configured_user = self._config.get("SNOWFLAKE_USER")
        connection_options = {
            "account": self._config["SNOWFLAKE_ACCOUNT"],
            "user": configured_user or authenticated_user.snowflake_username,
            "authenticator": "oauth",
            "token": access_token,
            "warehouse": self._config.get("SNOWFLAKE_WAREHOUSE"),
            "database": self._config.get("SNOWFLAKE_DATABASE"),
            "schema": self._config.get("SNOWFLAKE_SCHEMA"),
            "role": self._config.get("SNOWFLAKE_ROLE"),
        }
        return self._connector_factory(
            **{key: value for key, value in connection_options.items() if value not in {None, ""}}
        )

    @contextmanager
    def connection(self, user: EntraUser | None = None) -> Iterator[Any]:
        """Yield a connection and always close it afterward."""
        connection = self.connect(user)
        try:
            yield connection
        finally:
            connection.close()

    def fetch_one(
        self,
        query: str,
        parameters: Sequence[Any] | Mapping[str, Any] | None = None,
        *,
        user: EntraUser | None = None,
    ) -> tuple[Any, ...] | None:
        """Return one complete row, or None when the query has no rows."""
        return self._execute(query, parameters, many=False, user=user)

    def fetch_all(
        self,
        query: str,
        parameters: Sequence[Any] | Mapping[str, Any] | None = None,
        *,
        user: EntraUser | None = None,
    ) -> list[tuple[Any, ...]]:
        """Return all rows from a query."""
        return self._execute(query, parameters, many=True, user=user)

    def fetch_value(
        self,
        query: str,
        parameters: Sequence[Any] | Mapping[str, Any] | None = None,
        *,
        user: EntraUser | None = None,
    ) -> Any | None:
        """Return the first value from the first row, or None."""
        row = self.fetch_one(query, parameters, user=user)
        return row[0] if row else None

    def fetch_values(
        self,
        query: str,
        parameters: Sequence[Any] | Mapping[str, Any] | None = None,
        *,
        user: EntraUser | None = None,
    ) -> list[Any]:
        """Return the first value from every row."""
        return [row[0] for row in self.fetch_all(query, parameters, user=user) if row]

    def _execute(
        self,
        query: str,
        parameters: Sequence[Any] | Mapping[str, Any] | None,
        *,
        many: bool,
        user: EntraUser | None,
    ):
        with self.connection(user) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(query, parameters) if parameters is not None else cursor.execute(
                    query
                )
                rows = cursor.fetchall() if many else cursor.fetchone()
                if many:
                    return [tuple(row) for row in rows]
                return tuple(rows) if rows is not None else None
            finally:
                cursor.close()

    @staticmethod
    def _authenticated_user(user: EntraUser | None) -> EntraUser:
        resolved_user = user or current_user
        if not getattr(resolved_user, "is_authenticated", False):
            raise SnowflakeAuthenticationError("Sign in with Entra ID before querying Snowflake.")
        return resolved_user


class SnowflakeAuthenticationError(RuntimeError):
    """Raised when a Snowflake query has no authenticated application user."""
