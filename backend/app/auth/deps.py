import json
from functools import lru_cache
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import urlopen

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError, PyJWTError

from app.auth.schemas import CurrentUser
from app.core.config import Settings, get_settings

ALLOWED_JWT_ALGORITHMS = ("RS256",)
DISCOVERY_TIMEOUT_SECONDS = 5
MAX_DISCOVERY_DOCUMENT_BYTES = 1_048_576

bearer_scheme = HTTPBearer(auto_error=False)


class OIDCConfigurationError(RuntimeError):
    pass


def _validate_jwks_uri(issuer: str, jwks_uri: str) -> None:
    issuer_parts = urlsplit(issuer)
    jwks_parts = urlsplit(jwks_uri)
    if (
        jwks_parts.scheme not in {"http", "https"}
        or not jwks_parts.netloc
        or (jwks_parts.scheme, jwks_parts.netloc.lower())
        != (issuer_parts.scheme, issuer_parts.netloc.lower())
    ):
        raise OIDCConfigurationError("JWKS URI must use the configured issuer origin.")


@lru_cache(maxsize=4)
def get_jwks_client(issuer_url: str) -> PyJWKClient:
    issuer = issuer_url.rstrip("/")
    issuer_parts = urlsplit(issuer)
    if issuer_parts.scheme not in {"http", "https"} or not issuer_parts.netloc:
        raise OIDCConfigurationError("Configured OIDC issuer URL is invalid.")
    if issuer_parts.scheme == "http" and issuer_parts.hostname not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        raise OIDCConfigurationError("HTTP is allowed only for a loopback OIDC issuer.")
    discovery_url = f"{issuer}/.well-known/openid-configuration"
    try:
        with urlopen(discovery_url, timeout=DISCOVERY_TIMEOUT_SECONDS) as response:
            document_bytes = response.read(MAX_DISCOVERY_DOCUMENT_BYTES + 1)
        if len(document_bytes) > MAX_DISCOVERY_DOCUMENT_BYTES:
            raise OIDCConfigurationError("OIDC discovery document is too large.")
        document = json.loads(document_bytes)
    except (
        OSError,
        URLError,
        TimeoutError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ValueError,
    ) as exc:
        raise OIDCConfigurationError("Could not load OIDC discovery metadata.") from exc

    if not isinstance(document, dict) or document.get("issuer") != issuer:
        raise OIDCConfigurationError("OIDC discovery issuer does not match configuration.")

    jwks_uri = document.get("jwks_uri")
    if not isinstance(jwks_uri, str):
        raise OIDCConfigurationError("OIDC discovery metadata has no JWKS URI.")
    _validate_jwks_uri(issuer, jwks_uri)
    return PyJWKClient(jwks_uri)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing bearer token.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> CurrentUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()

    try:
        token = credentials.credentials
        header = jwt.get_unverified_header(token)
        if header.get("alg") not in ALLOWED_JWT_ALGORITHMS or not header.get("kid"):
            raise _unauthorized()

        signing_key = (
            get_jwks_client(settings.oidc_issuer_url)
            .get_signing_key_from_jwt(token)
            .key
        )
        claims = jwt.decode(
            token,
            signing_key,
            algorithms=ALLOWED_JWT_ALGORITHMS,
            audience=settings.oidc_audience,
            issuer=settings.oidc_issuer_url.rstrip("/"),
            options={"require": ["exp", "iat", "iss", "sub", "aud"]},
        )
    except OIDCConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OIDC identity provider is unavailable or misconfigured.",
        ) from exc
    except PyJWKClientConnectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OIDC signing keys are unavailable.",
        ) from exc
    except PyJWTError as exc:
        raise _unauthorized() from exc

    realm_access = claims.get("realm_access", {})
    if not isinstance(realm_access, dict):
        raise _unauthorized()
    roles = realm_access.get("roles", [])
    if not isinstance(roles, list) or any(not isinstance(role, str) for role in roles):
        raise _unauthorized()

    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject:
        raise _unauthorized()
    username = claims.get("preferred_username")
    if username is not None and not isinstance(username, str):
        raise _unauthorized()

    return CurrentUser(sub=subject, username=username, roles=frozenset(roles))


def require_role(role: str):
    def role_dependency(user: CurrentUser = Depends(current_user)) -> CurrentUser:
        if role not in user.roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role.",
            )
        return user

    return role_dependency
