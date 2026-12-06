"""Small, persistence-agnostic models for the optional Entra plugin."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from flask_login import UserMixin


@dataclass(frozen=True, slots=True)
class Role:
    """A role code supplied by Entra ID or inherited through the configured hierarchy."""

    code: str


@dataclass(frozen=True, slots=True)
class Permission:
    """An application capability granted through an effective role."""

    code: str


@dataclass(slots=True)
class OAuthToken:
    """The server-side token attached to an authenticated user."""

    access_token: str
    expires_at: datetime | None
    token_type: str = "Bearer"
    refresh_token: str | None = None

    @classmethod
    def from_mapping(
        cls,
        token: Mapping[str, Any],
        *,
        now: datetime | None = None,
    ) -> OAuthToken:
        """Normalize Authlib's token mapping into the application token model."""
        access_token = str(token.get("access_token") or "").strip()
        if not access_token:
            raise ValueError("The identity provider did not return an access token.")

        current_time = now or datetime.now(UTC)
        expires_at = _parse_expiry(token.get("expires_at"))
        if expires_at is None and token.get("expires_in") is not None:
            expires_at = current_time + timedelta(seconds=float(token["expires_in"]))

        return cls(
            access_token=access_token,
            expires_at=expires_at,
            token_type=str(token.get("token_type") or "Bearer"),
            refresh_token=_optional_string(token.get("refresh_token")),
        )


@dataclass(slots=True)
class EntraUser(UserMixin):
    """Authenticated user kept in a replaceable server-side user store."""

    id: str
    full_name: str
    email: str
    roles: tuple[Role, ...] = field(default_factory=tuple)
    oauth_token: OAuthToken | None = None
    preferred_username: str | None = None

    @property
    def snowflake_username(self) -> str:
        """Return the best available Snowflake login name for this identity."""
        return self.email or self.preferred_username or self.id


def _parse_expiry(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, int | float):
        return datetime.fromtimestamp(float(value), tz=UTC)
    if isinstance(value, str):
        normalized_value = value.strip().replace("Z", "+00:00")
        parsed_value = datetime.fromisoformat(normalized_value)
        return (
            parsed_value.astimezone(UTC)
            if parsed_value.tzinfo
            else parsed_value.replace(tzinfo=UTC)
        )
    raise ValueError("Unsupported OAuth token expiry value.")


def _optional_string(value: Any) -> str | None:
    normalized_value = str(value or "").strip()
    return normalized_value or None
