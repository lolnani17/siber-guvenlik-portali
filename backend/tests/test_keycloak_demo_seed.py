from __future__ import annotations

import copy
import importlib.util
import io
import json
import sys
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from urllib.request import Request

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = REPO_ROOT / "infra" / "keycloak" / "seed_demo_users.py"
SPEC = importlib.util.spec_from_file_location("keycloak_demo_seed", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
seed_module = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = seed_module
SPEC.loader.exec_module(seed_module)


class FakeAdmin:
    def __init__(self, users: dict[str, dict[str, Any]] | None = None) -> None:
        self.realm = {
            "bruteForceProtected": True,
            "failureFactor": 10,
            "waitIncrementSeconds": 60,
            "maxFailureWaitSeconds": 900,
            "permanentLockout": False,
        }
        self.mappers = [
            {
                "id": "portal-api-mapper",
                "name": "portal-api audience",
                "protocol": "openid-connect",
                "protocolMapper": "oidc-audience-mapper",
                "config": {
                    "included.client.audience": "portal-api",
                    "access.token.claim": "false",
                    "id.token.claim": "true",
                },
            },
            {
                "id": "other-mapper",
                "name": "other audience",
                "protocol": "openid-connect",
                "protocolMapper": "oidc-audience-mapper",
                "config": {
                    "included.client.audience": "other-api",
                    "access.token.claim": "false",
                    "id.token.claim": "true",
                },
            },
        ]
        self.users = users or {}
        self.calls: list[tuple[str, str, Any]] = []

    def authenticate(self) -> None:
        return None

    def request(self, method: str, path: str, payload: Any = None):
        self.calls.append((method, path, copy.deepcopy(payload)))
        parsed = urllib.parse.urlsplit(path)
        route = parsed.path
        if method == "GET" and route == "/admin/realms/siber-portal":
            return copy.deepcopy(self.realm), {}
        if method == "PUT" and route == "/admin/realms/siber-portal":
            self.realm.update(payload)
            return None, {}
        if method == "GET" and route.endswith("/clients"):
            return [{"id": "portal-web-id", "clientId": "portal-web"}], {}
        if method == "GET" and route.endswith("/protocol-mappers/models"):
            return copy.deepcopy(self.mappers), {}
        if method == "PUT" and "/protocol-mappers/models/" in route:
            mapper_id = route.rsplit("/", 1)[-1]
            for index, mapper in enumerate(self.mappers):
                if mapper["id"] == mapper_id:
                    self.mappers[index] = copy.deepcopy(payload)
                    return None, {}
            raise AssertionError(f"Unexpected mapper update: {route}")
        if route.endswith("/users") and method == "GET":
            username = urllib.parse.parse_qs(parsed.query).get("username", [""])[0]
            return ([copy.deepcopy(self.users[username])] if username in self.users else []), {}
        if route.endswith("/users") and method == "POST":
            user = copy.deepcopy(payload)
            user["id"] = f"id-{user['username']}"
            user["roles"] = []
            user["password"] = None
            self.users[user["username"]] = user
            return None, {}
        if method == "GET" and "/role-mappings/realm" in route:
            user_id = route.split("/users/", 1)[1].split("/", 1)[0]
            user = next(u for u in self.users.values() if u["id"] == user_id)
            return [{"name": role} for role in user["roles"]], {}
        if method == "PUT" and route.endswith("/reset-password"):
            user_id = route.split("/users/", 1)[1].split("/", 1)[0]
            user = next(u for u in self.users.values() if u["id"] == user_id)
            user["password"] = payload["value"]
            return None, {}
        if method == "GET" and "/roles/" in route:
            role_name = route.rsplit("/", 1)[-1]
            return {"id": f"role-{role_name}", "name": role_name}, {}
        if method == "POST" and route.endswith("/role-mappings/realm"):
            user_id = route.split("/users/", 1)[1].split("/", 1)[0]
            user = next(u for u in self.users.values() if u["id"] == user_id)
            user["roles"].extend(role["name"] for role in payload)
            return None, {}
        raise AssertionError(f"Unexpected request: {method} {path}")


def account_record(account, *, roles: list[str] | None = None, password: str = "old-password"):
    return {
        "id": f"id-{account.username}",
        "username": account.username,
        "enabled": True,
        "firstName": account.first_name,
        "lastName": account.last_name,
        "email": account.email,
        "emailVerified": True,
        "roles": roles or [account.role],
        "password": password,
    }


def user_writes(admin: FakeAdmin) -> list[tuple[str, str, Any]]:
    return [
        call
        for call in admin.calls
        if "/users" in call[1] and call[0] in {"POST", "PUT", "DELETE"}
    ]


def test_seed_is_repeatable_and_does_not_modify_existing_accounts() -> None:
    admin = FakeAdmin()
    demo_password = "synthetic-demo-password-sentinel"
    output = io.StringIO()
    with redirect_stdout(output):
        seed_module.seed_demo_accounts(admin, demo_password)
    snapshot = copy.deepcopy(admin.users)
    writes_after_first_run = len(user_writes(admin))

    seed_module.seed_demo_accounts(admin, "different-password-must-not-be-used")

    assert admin.users == snapshot
    assert demo_password not in output.getvalue()
    password_writes = [
        call for call in user_writes(admin)
        if call[1].endswith("/reset-password")
    ]
    assert len(password_writes) == 2
    assert all(call[2]["value"] == demo_password for call in password_writes)
    assert len(user_writes(admin)) == writes_after_first_run
    assert {user["username"] for user in admin.users.values()} == {"test_student", "test_teacher"}


@pytest.mark.parametrize(
    ("changed_field", "changed_value"),
    [("email", "someone-else@example.invalid"), ("roles", ["teacher"])],
)
def test_existing_identity_or_role_mismatch_is_reported_without_mutation(
    changed_field: str, changed_value: Any
) -> None:
    student = seed_module.DEMO_ACCOUNTS[0]
    existing = account_record(student)
    existing[changed_field] = changed_value
    admin = FakeAdmin({student.username: existing})
    snapshot = copy.deepcopy(admin.users)
    realm_snapshot = copy.deepcopy(admin.realm)
    mapper_snapshot = copy.deepcopy(admin.mappers)

    with pytest.raises(seed_module.SeedError, match="left unchanged"):
        seed_module.seed_demo_accounts(admin, "must-not-overwrite-existing-password")

    assert admin.users == snapshot
    assert user_writes(admin) == []
    assert admin.realm == realm_snapshot
    assert admin.mappers == mapper_snapshot


def test_missing_demo_password_fails_before_any_realm_or_user_write() -> None:
    admin = FakeAdmin()
    realm_snapshot = copy.deepcopy(admin.realm)
    mapper_snapshot = copy.deepcopy(admin.mappers)

    with pytest.raises(seed_module.SeedError, match="DEMO_USER_PASSWORD"):
        seed_module.seed_demo_accounts(admin, "")

    assert admin.users == {}
    assert admin.realm == realm_snapshot
    assert admin.mappers == mapper_snapshot
    assert not [call for call in admin.calls if call[0] in {"PUT", "POST", "DELETE"}]


def test_only_portal_api_mapper_is_enabled_for_access_tokens() -> None:
    admin = FakeAdmin()
    other_before = copy.deepcopy(admin.mappers[1])

    seed_module.seed_demo_accounts(admin, "test-only-demo-password")

    target = next(mapper for mapper in admin.mappers if mapper["id"] == "portal-api-mapper")
    assert target["config"]["included.client.audience"] == "portal-api"
    assert target["config"]["access.token.claim"] == "true"
    assert target["config"]["id.token.claim"] == "false"
    assert next(mapper for mapper in admin.mappers if mapper["id"] == "other-mapper") == other_before
    mapper_updates = [call for call in admin.calls if call[0] == "PUT" and "/protocol-mappers/models/" in call[1]]
    assert len(mapper_updates) == 1
    assert mapper_updates[0][1].endswith("/portal-api-mapper")


def test_existing_correct_users_keep_passwords_and_roles() -> None:
    users = {
        account.username: account_record(account, password=f"existing-{account.role}-password")
        for account in seed_module.DEMO_ACCOUNTS
    }
    admin = FakeAdmin(users)
    snapshot = copy.deepcopy(admin.users)
    output = io.StringIO()

    with redirect_stdout(output):
        seed_module.seed_demo_accounts(admin, "must-not-overwrite-existing-password")

    assert admin.users == snapshot
    assert user_writes(admin) == []
    assert "must-not-overwrite-existing-password" not in output.getvalue()


def test_demo_usernames_match_pkce_smoke_workflow() -> None:
    smoke_script = (REPO_ROOT / "backend/scripts/keycloak_pkce_smoke.py").read_text(encoding="utf-8")
    assert '"student": "test_student", "teacher": "test_teacher"' in smoke_script
    assert [account.username for account in seed_module.DEMO_ACCOUNTS] == [
        "test_student",
        "test_teacher",
    ]


def test_admin_and_demo_secrets_are_not_logged_or_persisted(tmp_path, monkeypatch) -> None:
    admin_password = "admin-secret-test-value"
    access_token = "access-token-test-value"
    seen_requests: list[Request] = []

    class Response:
        headers: dict[str, str] = {}

        def __init__(self, payload: dict[str, Any]) -> None:
            self.payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self) -> bytes:
            return json.dumps(self.payload).encode("utf-8")

    def opener(request: Request, timeout: int):
        assert timeout == seed_module.TIMEOUT_SECONDS
        seen_requests.append(request)
        if request.full_url.endswith("/protocol/openid-connect/token"):
            return Response({"access_token": access_token, "refresh_token": "refresh-token-test-value"})
        return Response({"ok": True})

    client = seed_module.KeycloakAdmin(
        "http://localhost:8080", "test-admin", admin_password, opener=opener
    )
    monkeypatch.chdir(tmp_path)
    output = io.StringIO()
    errors = io.StringIO()
    with redirect_stdout(output), redirect_stderr(errors):
        client.authenticate()
        client.request("GET", "/admin/realms/siber-portal")

    assert len(seen_requests) == 2
    assert admin_password.encode() in seen_requests[0].data
    assert admin_password not in seen_requests[0].full_url
    assert access_token not in seen_requests[1].full_url
    assert seen_requests[1].headers["Authorization"] == f"Bearer {access_token}"
    combined_output = output.getvalue() + errors.getvalue()
    for secret in (admin_password, access_token, "refresh-token-test-value"):
        assert secret not in combined_output
    assert client._access_token == access_token
    assert client._password == ""
    assert list(tmp_path.iterdir()) == []
