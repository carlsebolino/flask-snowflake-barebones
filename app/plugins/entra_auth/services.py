"""Role, token, and storage services for the optional Entra plugin."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import RLock
from typing import Any, Protocol

from app.plugins.entra_auth.models import EntraUser, OAuthToken, Permission, Role


def normalize_string_values(value: Any) -> tuple[str, ...]:
    """Normalize an Entra claim containing either one string or multiple values."""
    if value is None:
        return ()
    if isinstance(value, Mapping):
        return ()
    candidates = (value,) if isinstance(value, str) else value
    if not isinstance(candidates, Iterable):
        return ()

    normalized_values = {
        candidate.strip() for candidate in candidates if isinstance(candidate, str)
    }
    return tuple(sorted(item for item in normalized_values if item))


class RoleHierarchy:
    """Resolve direct roles and their configured inherited parent roles."""

    def __init__(self, hierarchy: str | Mapping[str, Any] | None = None) -> None:
        self._parents = self._normalize_hierarchy(hierarchy)
        self._validate_no_cycles()

    def resolve(self, direct_roles: Iterable[str]) -> tuple[Role, ...]:
        """Return direct and inherited roles without duplicates."""
        effective_roles: set[str] = set()

        def add_role(role_code: str) -> None:
            if role_code in effective_roles:
                return
            effective_roles.add(role_code)
            for parent_code in self._parents.get(role_code, ()):
                add_role(parent_code)

        for role_code in normalize_string_values(direct_roles):
            add_role(role_code)
        return tuple(Role(code=code) for code in sorted(effective_roles))

    @staticmethod
    def _normalize_hierarchy(
        hierarchy: str | Mapping[str, Any] | None,
    ) -> dict[str, tuple[str, ...]]:
        if not hierarchy:
            return {}
        parsed_hierarchy = json.loads(hierarchy) if isinstance(hierarchy, str) else hierarchy
        if not isinstance(parsed_hierarchy, Mapping):
            raise ValueError("ENTRA_ROLE_HIERARCHY must be a JSON object.")

        normalized_hierarchy: dict[str, tuple[str, ...]] = {}
        for role_code, parent_codes in parsed_hierarchy.items():
            normalized_role = str(role_code).strip()
            if not normalized_role:
                raise ValueError("ENTRA_ROLE_HIERARCHY cannot contain an empty role name.")
            normalized_hierarchy[normalized_role] = _normalize_config_values(
                parent_codes,
                setting_name="ENTRA_ROLE_HIERARCHY",
            )
        return normalized_hierarchy

    def _validate_no_cycles(self) -> None:
        visited: set[str] = set()
        active_path: set[str] = set()

        def visit(role_code: str) -> None:
            if role_code in active_path:
                raise ValueError(f"ENTRA_ROLE_HIERARCHY contains a cycle at {role_code!r}.")
            if role_code in visited:
                return
            active_path.add(role_code)
            for parent_code in self._parents.get(role_code, ()):
                visit(parent_code)
            active_path.remove(role_code)
            visited.add(role_code)

        for role_code in self._parents:
            visit(role_code)


class AccessControlService:
    """Resolve effective roles and the application permissions they grant."""

    def __init__(
        self,
        role_hierarchy: RoleHierarchy,
        role_permissions: str | Mapping[str, Any] | None = None,
    ) -> None:
        self._role_hierarchy = role_hierarchy
        self._role_permissions = self._normalize_role_permissions(role_permissions)

    def effective_roles(self, user: EntraUser) -> tuple[Role, ...]:
        """Return the user's direct and inherited roles."""
        return self._role_hierarchy.resolve(role.code for role in user.roles)

    def permissions(self, user: EntraUser) -> tuple[Permission, ...]:
        """Return the unique permissions granted by all effective roles."""
        permission_codes: set[str] = set()
        for role in self.effective_roles(user):
            permission_codes.update(self._role_permissions.get(role.code, ()))
        return tuple(Permission(code=code) for code in sorted(permission_codes))

    def has_permissions(
        self,
        user: EntraUser,
        required_permissions: Iterable[str],
        *,
        require_all: bool = True,
    ) -> bool:
        """Check all required permissions by default, or any when requested."""
        required_codes = set(normalize_string_values(required_permissions))
        if not required_codes:
            return False
        granted_codes = {permission.code for permission in self.permissions(user)}
        if require_all:
            return required_codes <= granted_codes
        return bool(required_codes & granted_codes)

    @staticmethod
    def _normalize_role_permissions(
        role_permissions: str | Mapping[str, Any] | None,
    ) -> dict[str, tuple[str, ...]]:
        if not role_permissions:
            return {}
        parsed_permissions = (
            json.loads(role_permissions) if isinstance(role_permissions, str) else role_permissions
        )
        if not isinstance(parsed_permissions, Mapping):
            raise ValueError("ENTRA_ROLE_PERMISSIONS must be a JSON object.")

        normalized_permissions: dict[str, tuple[str, ...]] = {}
        for role_code, permission_codes in parsed_permissions.items():
            normalized_role = str(role_code).strip()
            if not normalized_role:
                raise ValueError("ENTRA_ROLE_PERMISSIONS cannot contain an empty role name.")
            normalized_permissions[normalized_role] = _normalize_config_values(
                permission_codes,
                setting_name="ENTRA_ROLE_PERMISSIONS",
            )
        return normalized_permissions


def _normalize_config_values(value: Any, *, setting_name: str) -> tuple[str, ...]:
    if isinstance(value, str):
        return normalize_string_values(value)
    if isinstance(value, Iterable) and not isinstance(value, Mapping):
        values = tuple(value)
        if all(isinstance(item, str) for item in values):
            return normalize_string_values(values)
    raise ValueError(f"{setting_name} values must be a string or a list of strings.")


@dataclass(frozen=True, slots=True)
class TokenState:
    """Safe token status; it deliberately never contains the access token."""

    is_valid: bool
    reason: str | None = None


class OAuthTokenService:
    """Validate a user's OAuth token with a configurable clock-skew allowance."""

    def __init__(self, *, expiry_skew_seconds: int = 60) -> None:
        self._expiry_skew = timedelta(seconds=expiry_skew_seconds)

    def state(
        self,
        user: EntraUser,
        *,
        now: datetime | None = None,
    ) -> TokenState:
        token = user.oauth_token
        if token is None or not token.access_token.strip():
            return TokenState(False, "missing")
        if token.expires_at is None:
            return TokenState(False, "invalid")

        current_time = now or datetime.now(UTC)
        normalized_expiry = (
            token.expires_at.astimezone(UTC)
            if token.expires_at.tzinfo
            else token.expires_at.replace(tzinfo=UTC)
        )
        if normalized_expiry <= current_time + self._expiry_skew:
            return TokenState(False, "expired")
        return TokenState(True)

    def access_token(self, user: EntraUser, *, now: datetime | None = None) -> str:
        """Return the usable token or raise an error that never exposes its value."""
        token_state = self.state(user, now=now)
        if not token_state.is_valid:
            raise OAuthTokenUnavailableError(token_state.reason or "invalid")
        if user.oauth_token is None:  # Narrow the type after the state check.
            raise OAuthTokenUnavailableError("missing")
        return user.oauth_token.access_token


class OAuthTokenUnavailableError(RuntimeError):
    """Raised when the current user does not have a usable OAuth token."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"The current user's OAuth token is {reason}.")


class UserStore(Protocol):
    """Replaceable storage contract for authenticated user and token state."""

    def get(self, user_id: str) -> EntraUser | None: ...

    def save(self, user: EntraUser) -> None: ...

    def delete(self, user_id: str) -> None: ...


class InMemoryUserStore:
    """Thread-safe local/demo store; replace it for multi-instance production use."""

    def __init__(self) -> None:
        self._users: dict[str, EntraUser] = {}
        self._lock = RLock()

    def get(self, user_id: str) -> EntraUser | None:
        with self._lock:
            return self._users.get(user_id)

    def save(self, user: EntraUser) -> None:
        with self._lock:
            self._users[user.id] = user

    def delete(self, user_id: str) -> None:
        with self._lock:
            self._users.pop(user_id, None)


def user_from_claims(
    claims: Mapping[str, Any],
    token: OAuthToken,
    *,
    role_claim: str,
) -> EntraUser:
    """Build the lightweight current-user model from verified OIDC claims."""
    email = str(claims.get("email") or claims.get("preferred_username") or "").strip()
    user_id = str(claims.get("sub") or claims.get("oid") or email).strip()
    if not user_id:
        raise ValueError("The Entra identity does not contain a stable user identifier.")

    preferred_username = str(claims.get("preferred_username") or "").strip() or None
    return EntraUser(
        id=user_id,
        full_name=str(claims.get("name") or preferred_username or email or user_id),
        email=email,
        roles=tuple(Role(code=code) for code in normalize_string_values(claims.get(role_claim))),
        oauth_token=token,
        preferred_username=preferred_username,
    )
