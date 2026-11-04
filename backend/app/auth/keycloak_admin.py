from urllib.parse import quote, urlsplit

import httpx

from app.core.config import Settings, get_settings


class KeycloakAdminUnavailableError(Exception):
    """The read-only Keycloak Admin API could not verify an account."""


class KeycloakTargetNotEligibleError(Exception):
    """The target account is missing, disabled, or lacks the student role."""


async def verify_enabled_student(
    keycloak_sub: str,
    settings: Settings | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    """Verify the profile's Keycloak subject is enabled and has the effective student role."""
    config = settings or get_settings()
    client_id = config.keycloak_admin_client_id
    client_secret = config.keycloak_admin_client_secret
    if not client_id or not client_secret:
        raise KeycloakAdminUnavailableError

    issuer = config.oidc_issuer_url.rstrip("/")
    issuer_parts = urlsplit(issuer)
    path_parts = issuer_parts.path.split("/")
    if (
        len(path_parts) != 3
        or path_parts[0] != ""
        or path_parts[1] != "realms"
    ):
        raise KeycloakAdminUnavailableError
    realm = path_parts[2]
    if not realm or issuer_parts.scheme not in {"http", "https"}:
        raise KeycloakAdminUnavailableError
    if issuer_parts.scheme == "http" and issuer_parts.hostname not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        raise KeycloakAdminUnavailableError

    timeout = httpx.Timeout(config.keycloak_admin_timeout_seconds)
    try:
        async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
            token_response = await client.post(
                f"{issuer}/protocol/openid-connect/token",
                data={
                    "grant_type": "client_credentials",
                    "client_id": client_id,
                    "client_secret": client_secret.get_secret_value(),
                },
            )
            if token_response.status_code != 200:
                raise KeycloakAdminUnavailableError
            token_document = token_response.json()
            token = token_document.get("access_token") if isinstance(token_document, dict) else None
            if not isinstance(token, str) or not token:
                raise KeycloakAdminUnavailableError

            user_url = (
                f"{issuer_parts.scheme}://{issuer_parts.netloc}/admin/realms/"
                f"{quote(realm, safe='')}/users/{quote(keycloak_sub, safe='')}"
            )
            headers = {"Authorization": f"Bearer {token}"}
            user_response = await client.get(user_url, headers=headers)
            if user_response.status_code == 404:
                raise KeycloakTargetNotEligibleError
            if user_response.status_code != 200:
                raise KeycloakAdminUnavailableError
            user_document = user_response.json()
            if not isinstance(user_document, dict):
                raise KeycloakAdminUnavailableError
            if user_document.get("id") != keycloak_sub:
                raise KeycloakAdminUnavailableError
            if user_document.get("enabled") is not True:
                raise KeycloakTargetNotEligibleError

            roles_url = f"{user_url}/role-mappings/realm/composite"
            roles_response = await client.get(roles_url, headers=headers)
            if roles_response.status_code == 404:
                raise KeycloakTargetNotEligibleError
            if roles_response.status_code != 200:
                raise KeycloakAdminUnavailableError
            roles_document = roles_response.json()
            if not isinstance(roles_document, list) or any(
                not isinstance(role, dict) or not isinstance(role.get("name"), str)
                for role in roles_document
            ):
                raise KeycloakAdminUnavailableError
            if "student" not in {role["name"] for role in roles_document}:
                raise KeycloakTargetNotEligibleError
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise KeycloakAdminUnavailableError from exc
