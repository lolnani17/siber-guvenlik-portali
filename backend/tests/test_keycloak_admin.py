import asyncio

import httpx
import pytest

from app.auth.keycloak_admin import (
    KeycloakAdminUnavailableError,
    KeycloakTargetNotEligibleError,
    verify_enabled_student,
)
from app.core.config import Settings

ISSUER = "http://localhost:8080/realms/siber-portal"


def settings() -> Settings:
    return Settings(
        oidc_issuer_url=ISSUER,
        keycloak_admin_client_id="portal-enrollment-reader",
        keycloak_admin_client_secret="test-secret-value",
    )


def mock_transport(*, enabled=True, roles=None, role_status=200):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/protocol/openid-connect/token"):
            assert request.method == "POST"
            assert b"grant_type=client_credentials" in request.content
            assert b"client_id=portal-enrollment-reader" in request.content
            return httpx.Response(200, json={"access_token": "in-memory-test-token"})
        if request.url.path.endswith("/admin/realms/siber-portal/users/user-sub"):
            return httpx.Response(200, json={"id": "user-sub", "enabled": enabled})
        if request.url.path.endswith("/role-mappings/realm/composite"):
            return httpx.Response(role_status, json=roles or [{"name": "student"}])
        return httpx.Response(404)

    return httpx.MockTransport(handler), seen


def test_keycloak_verifies_enabled_and_effective_student_role():
    transport, seen = mock_transport()
    asyncio.run(verify_enabled_student("user-sub", settings(), transport=transport))
    assert len(seen) == 3
    assert all(request.method in {"GET", "POST"} for request in seen)


@pytest.mark.parametrize(
    "enabled, roles",
    [(False, [{"name": "student"}]), (True, [{"name": "teacher"}])],
)
def test_keycloak_rejects_disabled_or_non_student_accounts(enabled, roles):
    transport, _ = mock_transport(enabled=enabled, roles=roles)
    with pytest.raises(KeycloakTargetNotEligibleError):
        asyncio.run(verify_enabled_student("user-sub", settings(), transport=transport))


def test_keycloak_denial_of_effective_roles_fails_closed():
    transport, _ = mock_transport(role_status=403)
    with pytest.raises(KeycloakAdminUnavailableError):
        asyncio.run(verify_enabled_student("user-sub", settings(), transport=transport))


def test_keycloak_missing_configuration_fails_closed():
    config = Settings(
        keycloak_admin_client_id=None,
        keycloak_admin_client_secret=None,
    )
    with pytest.raises(KeycloakAdminUnavailableError):
        asyncio.run(verify_enabled_student("user-sub", config))
