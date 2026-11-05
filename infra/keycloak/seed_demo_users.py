"""Safely seed the two local Keycloak accounts used by the PKCE smoke test.

Admin API credentials and tokens are held in process memory and request bodies /
headers only. This script does not use kcadm or persist access/refresh tokens.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

REALM = "siber-portal"
WEB_CLIENT_ID = "portal-web"
AUDIENCE_MAPPER_NAME = "portal-api audience"
AUDIENCE_CLIENT_ID = "portal-api"
ADMIN_CLIENT_ID = "admin-cli"
TIMEOUT_SECONDS = 10


class SeedError(RuntimeError):
    """A safe-to-display error that contains no credentials or response bodies."""


@dataclass(frozen=True)
class DemoAccount:
    username: str
    role: str
    first_name: str
    last_name: str
    email: str


DEMO_ACCOUNTS = (
    DemoAccount("test_student", "student", "Test", "Student", "test_student@demo.local"),
    DemoAccount("test_teacher", "teacher", "Test", "Teacher", "test_teacher@demo.local"),
)


class KeycloakAdmin:
    """Small Keycloak Admin REST client with in-memory-only token handling."""

    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        *,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.username = username
        self._password = password
        self._opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({})).open
        self._access_token: str | None = None

    def authenticate(self) -> None:
        request_body = urllib.parse.urlencode(
            {
                "grant_type": "password",
                "client_id": ADMIN_CLIENT_ID,
                "username": self.username,
                "password": self._password,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/realms/master/protocol/openid-connect/token",
            data=request_body,
            headers={"Accept": "application/json"},
            method="POST",
        )
        payload = self._open_json(request)
        token = payload.get("access_token")
        if not isinstance(token, str) or not token:
            raise SeedError("Keycloak did not return an admin access token.")
        self._access_token = token
        self._password = ""

    def request(
        self, method: str, path: str, payload: dict[str, Any] | list[Any] | None = None
    ) -> tuple[Any, dict[str, str]]:
        if self._access_token is None:
            raise SeedError("Keycloak admin authentication is not initialized.")
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {"Accept": "application/json", "Authorization": f"Bearer {self._access_token}"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            f"{self.base_url}{path}", data=body, headers=headers, method=method
        )
        return self._open_json(request, allow_empty=True)

    def _open_json(
        self, request: urllib.request.Request, *, allow_empty: bool = False
    ) -> tuple[Any, dict[str, str]] | Any:
        try:
            with self._opener(request, timeout=TIMEOUT_SECONDS) as response:
                raw = response.read()
                headers = dict(response.headers.items())
                if not raw and allow_empty:
                    return None, headers
                try:
                    result = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise SeedError("Keycloak returned an invalid JSON response.") from exc
                if allow_empty:
                    return result, headers
                return result
        except urllib.error.HTTPError as exc:
            # Never include the response body: identity-provider errors can contain
            # details that should stay out of terminal and CI logs.
            raise SeedError(f"Keycloak request failed with HTTP {exc.code}.") from None
        except (OSError, TimeoutError, urllib.error.URLError) as exc:
            raise SeedError("Keycloak could not be reached.") from None


def _realm_path(suffix: str = "") -> str:
    return f"/admin/realms/{REALM}{suffix}"


def _configure_realm(admin: KeycloakAdmin) -> None:
    path = _realm_path()
    current, _ = admin.request("GET", path)
    if not isinstance(current, dict):
        raise SeedError("Keycloak returned an invalid realm configuration.")
    desired = {
        "bruteForceProtected": True,
        "failureFactor": 10,
        "waitIncrementSeconds": 60,
        "maxFailureWaitSeconds": 900,
        "permanentLockout": False,
    }
    changed = {key: value for key, value in desired.items() if current.get(key) != value}
    if changed:
        admin.request("PUT", path, changed)


def _configure_portal_api_audience(admin: KeycloakAdmin) -> None:
    clients, _ = admin.request(
        "GET",
        f"{_realm_path()}/clients?clientId={urllib.parse.quote(WEB_CLIENT_ID)}",
    )
    if not isinstance(clients, list):
        raise SeedError("Keycloak returned an invalid client list.")
    web_clients = [item for item in clients if item.get("clientId") == WEB_CLIENT_ID]
    if len(web_clients) != 1 or not isinstance(web_clients[0].get("id"), str):
        raise SeedError("Expected exactly one portal-web client; no audience changes made.")

    client_uuid = urllib.parse.quote(web_clients[0]["id"], safe="")
    mappers, _ = admin.request(
        "GET", f"{_realm_path()}/clients/{client_uuid}/protocol-mappers/models"
    )
    if not isinstance(mappers, list):
        raise SeedError("Keycloak returned an invalid protocol-mapper list.")
    target = [
        mapper
        for mapper in mappers
        if mapper.get("name") == AUDIENCE_MAPPER_NAME
        and mapper.get("protocolMapper") == "oidc-audience-mapper"
    ]
    if len(target) != 1:
        raise SeedError("Expected exactly one portal-api audience mapper; no mapper changed.")

    mapper = target[0]
    config = mapper.get("config")
    if (
        not isinstance(mapper.get("id"), str)
        or not isinstance(config, dict)
        or config.get("included.client.audience") != AUDIENCE_CLIENT_ID
    ):
        raise SeedError("The named audience mapper is not configured for portal-api.")
    if config.get("access.token.claim") == "true" and config.get("id.token.claim") == "false":
        return

    updated = dict(mapper)
    updated_config = dict(config)
    updated_config["access.token.claim"] = "true"
    updated_config["id.token.claim"] = "false"
    updated["config"] = updated_config
    mapper_id = urllib.parse.quote(mapper["id"], safe="")
    admin.request(
        "PUT",
        f"{_realm_path()}/clients/{client_uuid}/protocol-mappers/models/{mapper_id}",
        updated,
    )


def _find_user(admin: KeycloakAdmin, username: str) -> dict[str, Any] | None:
    query = urllib.parse.urlencode({"username": username, "exact": "true"})
    users, _ = admin.request("GET", f"{_realm_path()}/users?{query}")
    if not isinstance(users, list):
        raise SeedError("Keycloak returned an invalid user list.")
    if len(users) > 1:
        raise SeedError(f"Multiple exact matches found for {username}; no account changes made.")
    return users[0] if users else None


def _verify_existing_user(admin: KeycloakAdmin, account: DemoAccount, user: dict[str, Any]) -> None:
    if user.get("username") != account.username or user.get("enabled") is not True:
        raise SeedError(
            f"Existing demo identity {account.username} does not match the expected enabled account; left unchanged."
        )
    expected_identity = {
        "firstName": account.first_name,
        "lastName": account.last_name,
        "email": account.email,
        "emailVerified": True,
    }
    if any(user.get(key) != value for key, value in expected_identity.items()):
        raise SeedError(
            f"Existing demo identity {account.username} has unexpected profile fields; left unchanged."
        )

    user_id = user.get("id")
    if not isinstance(user_id, str):
        raise SeedError(f"Existing demo identity {account.username} has no valid ID; left unchanged.")
    encoded_id = urllib.parse.quote(user_id, safe="")
    roles, _ = admin.request(
        "GET", f"{_realm_path()}/users/{encoded_id}/role-mappings/realm"
    )
    role_names = {role.get("name") for role in roles if isinstance(role, dict)}
    primary_roles = role_names.intersection({"student", "teacher", "admin"})
    if account.role not in role_names or primary_roles != {account.role}:
        raise SeedError(
            f"Existing demo identity {account.username} has a role mismatch; expected only {account.role}; left unchanged."
        )


def _create_user(admin: KeycloakAdmin, account: DemoAccount, demo_password: str) -> None:
    role, _ = admin.request("GET", f"{_realm_path()}/roles/{account.role}")
    if not isinstance(role, dict) or role.get("name") != account.role:
        raise SeedError(f"Expected realm role {account.role} is missing; no account created.")
    if not demo_password:
        raise SeedError("Set DEMO_USER_PASSWORD in .env before creating missing demo accounts.")
    user, _ = admin.request("POST", _realm_path("/users"), {
        "username": account.username,
        "enabled": True,
        "firstName": account.first_name,
        "lastName": account.last_name,
        "email": account.email,
        "emailVerified": True,
    })
    del user
    created = _find_user(admin, account.username)
    if created is None or not isinstance(created.get("id"), str):
        raise SeedError(f"Keycloak did not create {account.username} as expected.")
    encoded_id = urllib.parse.quote(created["id"], safe="")

    admin.request(
        "PUT",
        f"{_realm_path()}/users/{encoded_id}/reset-password",
        {"type": "password", "value": demo_password, "temporary": False},
    )
    admin.request(
        "POST",
        f"{_realm_path()}/users/{encoded_id}/role-mappings/realm",
        [role],
    )
    _verify_existing_user(admin, account, created)


def seed_demo_accounts(admin: KeycloakAdmin, demo_password: str) -> None:
    admin.authenticate()
    existing_accounts: dict[str, dict[str, Any] | None] = {}
    for account in DEMO_ACCOUNTS:
        existing = _find_user(admin, account.username)
        if existing is not None:
            _verify_existing_user(admin, account, existing)
        elif not demo_password:
            raise SeedError("Set DEMO_USER_PASSWORD in .env before creating missing demo accounts.")
        existing_accounts[account.username] = existing

    _configure_realm(admin)
    _configure_portal_api_audience(admin)
    for account in DEMO_ACCOUNTS:
        existing = existing_accounts[account.username]
        if existing is None:
            _create_user(admin, account, demo_password)
            print(f"Created demo account {account.username} with role {account.role}.")
        else:
            print(f"Verified demo account {account.username}; existing credentials and roles were left unchanged.")


def _read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return values
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key.strip()] = value
    return values


def _settings(repo_root: Path) -> tuple[str, str, str, str, str]:
    values = _read_env_file(repo_root / ".env")
    values.update(os.environ)
    admin_username = values.get("KC_BOOTSTRAP_ADMIN_USERNAME", "")
    admin_password = values.get("KC_BOOTSTRAP_ADMIN_PASSWORD", "")
    demo_password = values.get("DEMO_USER_PASSWORD", "")
    issuer = values.get("OIDC_ISSUER_URL", f"http://localhost:8080/realms/{REALM}").rstrip("/")
    realm_suffix = f"/realms/{REALM}"
    if not admin_username or not admin_password:
        raise SeedError("Set KC_BOOTSTRAP_ADMIN_USERNAME and KC_BOOTSTRAP_ADMIN_PASSWORD in .env.")
    if not issuer.endswith(realm_suffix):
        raise SeedError("OIDC_ISSUER_URL must identify the configured siber-portal realm.")
    issuer_parts = urlsplit(issuer)
    if (
        issuer_parts.scheme not in {"http", "https"}
        or issuer_parts.hostname not in {"localhost", "127.0.0.1", "::1"}
    ):
        raise SeedError("Demo seeding is restricted to a loopback Keycloak issuer.")
    return issuer[: -len(realm_suffix)], admin_username, admin_password, demo_password, issuer


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    try:
        base_url, username, password, demo_password, _issuer = _settings(repo_root)
        admin = KeycloakAdmin(base_url, username, password)
        seed_demo_accounts(admin, demo_password)
    except SeedError as exc:
        print(f"Keycloak demo seeding failed: {exc}", file=sys.stderr)
        return 1
    print("Keycloak demo accounts and portal-api access-token audience are ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
