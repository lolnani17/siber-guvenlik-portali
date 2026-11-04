import json
import threading
import time
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.auth import deps as auth_deps
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.main import app

API_AUDIENCE = "portal-api"


@pytest.fixture(scope="session")
def signing_keys():
    trusted_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = jwt.algorithms.RSAAlgorithm.to_jwk(trusted_key.public_key(), as_dict=True)
    public_jwk.update({"kid": "test-signing-key", "use": "sig", "alg": "RS256"})
    return trusted_key, other_key, public_jwk


@pytest.fixture(scope="session")
def oidc_issuer(signing_keys):
    _, _, public_jwk = signing_keys

    class OIDCHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/realms/siber-portal/.well-known/openid-configuration":
                body: dict[str, Any] = {
                    "issuer": issuer,
                    "jwks_uri": f"{issuer}/protocol/openid-connect/certs",
                }
            elif self.path == "/realms/siber-portal/protocol/openid-connect/certs":
                body = {"keys": [public_jwk]}
            else:
                self.send_error(404)
                return

            payload = json.dumps(body).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, _format: str, *_args: Any) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), OIDCHandler)
    issuer = f"http://127.0.0.1:{server.server_port}/realms/siber-portal"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield issuer
    server.shutdown()
    thread.join(timeout=2)
    server.server_close()


@pytest.fixture(autouse=True)
def use_test_oidc(oidc_issuer: str):
    auth_deps.get_jwks_client.cache_clear()
    previous_override = app.dependency_overrides.get(get_settings)
    app.dependency_overrides[get_settings] = lambda: Settings(
        oidc_issuer_url=oidc_issuer,
        oidc_audience=API_AUDIENCE,
    )
    yield
    if previous_override is None:
        app.dependency_overrides.pop(get_settings, None)
    else:
        app.dependency_overrides[get_settings] = previous_override
    auth_deps.get_jwks_client.cache_clear()


@pytest.fixture
def make_token(signing_keys, oidc_issuer: str):
    trusted_key, _, _ = signing_keys

    def build_token(
        *,
        key=None,
        iss: str | None = None,
        aud: str | list[str] = API_AUDIENCE,
        exp: int | None = None,
        roles: list[str] | None = None,
        alg: str = "RS256",
    ) -> str:
        now = int(time.time())
        payload = {
            "iss": iss or oidc_issuer,
            "sub": "student-123",
            "aud": aud,
            "iat": now,
            "exp": exp if exp is not None else now + 300,
            "preferred_username": "test-student",
            "realm_access": {"roles": roles if roles is not None else ["student"]},
        }
        return jwt.encode(
            payload,
            key or trusted_key,
            algorithm=alg,
            headers={"kid": "test-signing-key"},
        )

    return build_token


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_valid_access_token_returns_current_user(make_token) -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/auth/me", headers=bearer(make_token()))

    assert response.status_code == 200
    assert response.json() == {
        "sub": "student-123",
        "username": "test-student",
        "roles": ["student"],
    }


def test_teacher_role_can_access_teacher_endpoint(make_token) -> None:
    token = make_token(roles=["teacher"])

    with TestClient(app) as client:
        response = client.get("/api/v1/auth/teacher-only", headers=bearer(token))

    assert response.status_code == 200
    assert response.json()["roles"] == ["teacher"]


def test_missing_token_returns_401() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_malformed_token_returns_401() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/auth/me", headers=bearer("not-a-jwt"))

    assert response.status_code == 401


def test_expired_token_returns_401(make_token) -> None:
    token = make_token(exp=int(time.time()) - 60)

    with TestClient(app) as client:
        response = client.get("/api/v1/auth/me", headers=bearer(token))

    assert response.status_code == 401


def test_invalid_signature_returns_401(make_token, signing_keys) -> None:
    _, other_key, _ = signing_keys
    token = make_token(key=other_key)

    with TestClient(app) as client:
        response = client.get("/api/v1/auth/me", headers=bearer(token))

    assert response.status_code == 401


def test_wrong_issuer_returns_401(make_token) -> None:
    token = make_token(iss="http://issuer.invalid/realms/siber-portal")

    with TestClient(app) as client:
        response = client.get("/api/v1/auth/me", headers=bearer(token))

    assert response.status_code == 401


def test_wrong_audience_returns_401(make_token) -> None:
    token = make_token(aud="another-api")

    with TestClient(app) as client:
        response = client.get("/api/v1/auth/me", headers=bearer(token))

    assert response.status_code == 401


def test_student_cannot_access_teacher_endpoint(make_token) -> None:
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/auth/teacher-only",
            headers=bearer(make_token(roles=["student"])),
        )

    assert response.status_code == 403


def test_unsupported_algorithm_returns_401(make_token) -> None:
    token = make_token(key=b"untrusted-shared-secret-long-enough-for-hs256", alg="HS256")

    with TestClient(app) as client:
        response = client.get("/api/v1/auth/me", headers=bearer(token))

    assert response.status_code == 401


def test_get_my_profile_provisions_authenticated_identity(make_token) -> None:
    class Result:
        def __init__(self, user):
            self.user = user

        def scalar_one_or_none(self):
            return self.user

    class FakeSession:
        async def execute(self, statement):
            from app.users.models import User

            params = statement.compile().params
            return Result(
                User(
                    id=uuid4(),
                    keycloak_sub=params["keycloak_sub"],
                    display_name=params["display_name"],
                    created_at=datetime.now(UTC),
                    updated_at=datetime.now(UTC),
                )
            )

        async def commit(self):
            pass

    async def fake_session():
        yield FakeSession()

    app.dependency_overrides[get_db_session] = fake_session
    try:
        with TestClient(app) as client:
            response = client.get(
                "/api/v1/me",
                headers=bearer(make_token(roles=["teacher"])),
                params={"user_id": str(uuid4()), "role": "admin"},
            )
    finally:
        app.dependency_overrides.pop(get_db_session, None)

    assert response.status_code == 200
    assert response.json()["display_name"] == "test-student"
    assert response.json()["roles"] == ["teacher"]
    assert "keycloak_sub" not in response.json()


def test_get_my_profile_requires_authentication() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/me")

    assert response.status_code == 401
