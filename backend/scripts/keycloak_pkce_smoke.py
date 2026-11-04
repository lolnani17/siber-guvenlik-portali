"""Run a local OIDC PKCE flow and exercise the authenticated API endpoints."""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import hmac
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from uuid import UUID, uuid4
from urllib.parse import urlsplit

import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine

from app.auth.deps import ALLOWED_JWT_ALGORITHMS, OIDCConfigurationError, get_jwks_client
from app.core.config import get_settings

WEB_CLIENT_ID = "portal-web"
CALLBACK_HOST = "127.0.0.1"
CALLBACK_PORT = 3000
CALLBACK_PATH = "/oidc/callback"
CALLBACK_URI = f"http://{CALLBACK_HOST}:{CALLBACK_PORT}{CALLBACK_PATH}"
OIDC_TIMEOUT_SECONDS = 10
LOGIN_TIMEOUT_SECONDS = 600
EXPECTED_USERNAMES = {"student": "test_student", "teacher": "test_teacher"}


class SmokeTestError(Exception):
    """An expected, safely reportable local integration-test failure."""


def _read_json(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=OIDC_TIMEOUT_SECONDS) as response:
            data = json.loads(response.read(1_048_577))
    except (OSError, urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise SmokeTestError("Keycloak JSON endpoint could not be read.") from exc
    if not isinstance(data, dict):
        raise SmokeTestError("Keycloak returned an invalid JSON document.")
    return data


def _get_authorization_code(authorization_url: str, expected_state: str) -> str:
    callback: dict[str, str] = {}

    class CallbackHandler(BaseHTTPRequestHandler):
        server_version = "LocalOIDCCallback"
        sys_version = ""

        def _respond(self, status_code: int, body: bytes) -> None:
            self.send_response(status_code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            request_url = urllib.parse.urlsplit(self.path)
            if request_url.path != CALLBACK_PATH:
                self._respond(404, b"Not found.")
                return

            parameters = urllib.parse.parse_qs(request_url.query)
            if parameters.get("complete") == ["1"]:
                self._respond(200, b"Authorization complete. Return to the CLI and close this tab.")
                return
            returned_state = parameters.get("state", [""])[0]
            if not hmac.compare_digest(returned_state, expected_state):
                self._respond(400, b"Invalid authorization response.")
                return

            error = parameters.get("error", [""])[0]
            code = parameters.get("code", [""])[0]
            if error:
                callback["error"] = "Keycloak authorization was not completed."
            elif code:
                callback["code"] = code
            else:
                callback["error"] = "Keycloak callback did not contain an authorization code."

            if "code" in callback:
                self.send_response(303)
                self.send_header("Location", f"{CALLBACK_PATH}?complete=1")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._respond(400, b"Authorization did not complete. Return to the CLI.")

        def log_message(self, _format: str, *_args: Any) -> None:
            return

    try:
        server = HTTPServer((CALLBACK_HOST, CALLBACK_PORT), CallbackHandler)
    except OSError as exc:
        raise SmokeTestError(
            "Could not bind the local callback on port 3000; stop any app using that port and retry."
        ) from exc
    server.timeout = 1

    try:
        if not webbrowser.open(authorization_url, new=1):
            raise SmokeTestError("Could not open a browser for Keycloak authorization.")
        print("Tarayıcıda Keycloak ile giriş yapın; parolayı yalnızca Keycloak formuna girin.")
        deadline = time.monotonic() + LOGIN_TIMEOUT_SECONDS
        while not callback and time.monotonic() < deadline:
            server.handle_request()
    finally:
        server.server_close()

    if "code" not in callback:
        raise SmokeTestError(
            callback.get("error", "Authorization timed out before the callback arrived.")
        )
    return callback["code"]


def _exchange_code(
    token_endpoint: str,
    code: str,
    code_verifier: str,
    client_id: str,
) -> str:
    form = urllib.parse.urlencode(
        {
            "grant_type": "authorization_code",
            "client_id": client_id,
            "code": code,
            "redirect_uri": CALLBACK_URI,
            "code_verifier": code_verifier,
        }
    ).encode("ascii")
    request = urllib.request.Request(
        token_endpoint,
        data=form,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=OIDC_TIMEOUT_SECONDS) as response:
            token_response = json.loads(response.read(1_048_577))
    except urllib.error.HTTPError as exc:
        raise SmokeTestError(
            f"Keycloak authorization-code exchange failed (HTTP {exc.code})."
        ) from None
    except (OSError, urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise SmokeTestError("Keycloak authorization-code exchange failed.") from exc

    if not isinstance(token_response, dict) or token_response.get("token_type", "").lower() != "bearer":
        raise SmokeTestError("Keycloak did not return a bearer access token.")
    access_token = token_response.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        raise SmokeTestError("Keycloak response did not contain an access token.")
    return access_token


def _validate_and_report_claims(access_token: str, expected_role: str) -> tuple[str, set[str]]:
    settings = get_settings()
    try:
        header = jwt.get_unverified_header(access_token)
    except jwt.PyJWTError as exc:
        raise SmokeTestError("Keycloak returned a malformed access token.") from exc
    if header.get("alg") not in ALLOWED_JWT_ALGORITHMS or not header.get("kid"):
        raise SmokeTestError("Access token uses an unsupported signing algorithm or key id.")

    try:
        signing_key = (
            get_jwks_client(settings.oidc_issuer_url)
            .get_signing_key_from_jwt(access_token)
            .key
        )
        claims = jwt.decode(
            access_token,
            signing_key,
            algorithms=ALLOWED_JWT_ALGORITHMS,
            audience=settings.oidc_audience,
            issuer=settings.oidc_issuer_url.rstrip("/"),
            options={"require": ["exp", "iat", "iss", "sub", "aud"]},
        )
    except (jwt.PyJWTError, OIDCConfigurationError) as exc:
        raise SmokeTestError("Access token failed signature or claim validation.") from exc

    realm_access = claims.get("realm_access", {})
    roles = realm_access.get("roles", []) if isinstance(realm_access, dict) else []
    token_audience = claims["aud"]
    audiences = token_audience if isinstance(token_audience, list) else [token_audience]
    username = claims.get("preferred_username")
    expected_username = EXPECTED_USERNAMES[expected_role]
    if username != expected_username:
        raise SmokeTestError(
            f"The signed token username does not match {expected_username}; "
            "choose the requested account in the Keycloak browser."
        )
    if (
        not isinstance(roles, list)
        or any(not isinstance(role, str) for role in roles)
        or expected_role not in roles
    ):
        raise SmokeTestError(f"Access token does not include the expected {expected_role} role.")
    if settings.oidc_audience not in audiences:
        raise SmokeTestError("Access token is missing the configured API audience.")

    print(f"Token issuer: {claims['iss']}")
    print(f"Token audience: {', '.join(audiences)}")
    print(f"Expected realm role present: {expected_role}")
    print(f"Signed Keycloak username matches: {expected_username}")
    return claims["sub"], set(roles)


def _require_same_origin(issuer: str, endpoint: str, label: str) -> None:
    issuer_parts = urlsplit(issuer)
    endpoint_parts = urlsplit(endpoint)
    if (
        endpoint_parts.scheme not in {"http", "https"}
        or not endpoint_parts.netloc
        or endpoint_parts.username is not None
        or endpoint_parts.password is not None
        or endpoint_parts.fragment
        or (endpoint_parts.scheme, endpoint_parts.netloc.lower())
        != (issuer_parts.scheme, issuer_parts.netloc.lower())
    ):
        raise SmokeTestError(f"Keycloak {label} must use the configured issuer origin.")


def _call_api(url: str, access_token: str | None = None) -> tuple[int, dict[str, Any] | None]:
    headers = {"Accept": "application/json"}
    if access_token is not None:
        headers["Authorization"] = f"Bearer {access_token}"
    request = urllib.request.Request(
        url,
        headers=headers,
    )
    try:
        with urllib.request.urlopen(request, timeout=OIDC_TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read(1_048_577))
            return response.status, payload if isinstance(payload, dict) else None
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (OSError, urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise SmokeTestError("The local API could not be reached or returned invalid JSON.") from exc


def _call_json_api(
    url: str, *, method: str, access_token: str, body: dict[str, Any] | None = None
) -> tuple[int, dict[str, Any] | None, dict[str, str]]:
    payload = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Accept": "application/json, application/problem+json",
            "Authorization": f"Bearer {access_token}",
            **({"Content-Type": "application/json"} if body is not None else {}),
        },
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=OIDC_TIMEOUT_SECONDS) as response:
            raw = response.read(1_048_577)
            data = json.loads(raw) if raw else None
            return response.status, data if isinstance(data, dict) else None, dict(response.headers.items())
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read(1_048_577)
            data = json.loads(raw) if raw else None
        except (ValueError, OSError):
            data = None
        return exc.code, data if isinstance(data, dict) else None, dict(exc.headers.items())
    except (OSError, urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise SmokeTestError("The local tutor API could not be reached or returned invalid JSON.") from exc


def _seed_temporary_tutor_course(user_id: UUID) -> tuple[UUID, str]:
    from app.courses.models import Course, Enrollment

    _assert_isolated_tutor_db()
    settings = get_settings()

    course_id = uuid4()
    code = f"TUTOR-SMOKE-{course_id.hex[:8]}"
    async def seed() -> None:
        from sqlalchemy.ext.asyncio import async_sessionmaker

        engine = create_async_engine(settings.database_url, pool_pre_ping=True)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with sessions() as session, session.begin():
                course = Course(id=course_id, code=code, term="smoke-test", title="Temporary tutor smoke")
                session.add(course)
                await session.flush()
                session.add(Enrollment(user_id=user_id, course_id=course_id))
        finally:
            await engine.dispose()

    try:
        asyncio.run(seed())
    except Exception as exc:
        raise SmokeTestError("Could not prepare a temporary enrolled course in the isolated test database.") from exc
    return course_id, code


def _cleanup_temporary_tutor_data(course_id: UUID, conversation_id: UUID | None) -> None:
    from app.courses.models import Course, Enrollment
    from app.tutor_api.models import TutorConversation
    from sqlalchemy import delete

    _assert_isolated_tutor_db()
    async def cleanup() -> None:
        from sqlalchemy.ext.asyncio import async_sessionmaker

        engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with sessions() as session, session.begin():
                if conversation_id is not None:
                    await session.execute(delete(TutorConversation).where(TutorConversation.id == conversation_id))
                await session.execute(delete(Enrollment).where(Enrollment.course_id == course_id))
                await session.execute(delete(Course).where(Course.id == course_id))
        finally:
            await engine.dispose()

    try:
        asyncio.run(cleanup())
    except Exception as exc:
        raise SmokeTestError("Could not clean the scoped tutor smoke records from the isolated test database.") from exc


def _assert_isolated_tutor_db() -> None:
    database_url = urlsplit(get_settings().database_url)
    database_name = database_url.path.lstrip("/").lower()
    if database_name == "portal" or "test" not in database_name or database_url.hostname not in {
        "localhost", "127.0.0.1", "::1"
    }:
        raise SmokeTestError("Tutor smoke writes require an isolated loopback PostgreSQL test database.")


def _assert_tutor_api_results(api_base_url: str, access_token: str, user_id: UUID) -> None:
    course_id, _ = _seed_temporary_tutor_course(user_id)
    conversation_id: UUID | None = None
    failed = False
    try:
        base = f"{api_base_url}/api/v1/tutor"
        create_status, created, _ = _call_json_api(
            f"{base}/conversations", method="POST", access_token=access_token,
            body={"course_id": str(course_id), "title": "Temporary integration check"},
        )
        checks = [("conversation create", create_status, 201)]
        if create_status == 201 and created and isinstance(created.get("id"), str):
            conversation_id = UUID(created["id"])
        else:
            failed = True
        if conversation_id is None:
            for name, actual, expected in checks:
                print(f"{'PASS' if actual == expected else 'FAIL'} tutor {name}: HTTP {actual} (expected {expected})")
            raise SmokeTestError("Tutor conversation creation failed; remaining tutor calls were skipped.")

        list_status, listed, _ = _call_json_api(
            f"{base}/conversations?course_id={course_id}", method="GET", access_token=access_token
        )
        checks.append(("conversation list", list_status, 200))
        if list_status == 200 and listed and any(item.get("id") == str(conversation_id) for item in listed.get("items", [])):
            print("PASS tutor list contains the caller's conversation.")
        else:
            failed = True
            print("FAIL tutor list did not contain the caller's conversation.")

        detail_status, _, _ = _call_json_api(
            f"{base}/conversations/{conversation_id}", method="GET", access_token=access_token
        )
        checks.append(("conversation detail", detail_status, 200))
        missing_status, _, _ = _call_json_api(
            f"{base}/conversations/{uuid4()}", method="GET", access_token=access_token
        )
        checks.append(("missing conversation access", missing_status, 404))
        anonymous_status, _ = _call_api(f"{base}/conversations")
        checks.append(("conversation list without token", anonymous_status, 401))

        request_id = uuid4()
        message_path = f"{base}/conversations/{conversation_id}/messages"
        body = {"client_request_id": str(request_id), "mode": "answer_question", "content": "Tutor provider configuration check"}
        provider_status, provider_body, _ = _call_json_api(
            message_path, method="POST", access_token=access_token, body=body
        )
        checks.append(("unconfigured provider", provider_status, 503))
        messages_status, messages, _ = _call_json_api(
            message_path, method="GET", access_token=access_token
        )
        checks.append(("message polling", messages_status, 200))
        assistant = next((item for item in (messages or {}).get("items", []) if item.get("role") == "assistant"), None)
        if (
            provider_body is None or provider_body.get("code") != "tutor_provider_unavailable"
            or assistant is None or assistant.get("status") != "failed"
            or assistant.get("error_code") != "provider_unavailable"
        ):
            failed = True
            print("FAIL unconfigured provider did not return a safe failed message state.")
        else:
            print("PASS no provider response was fabricated; persisted assistant state is failed, not pending.")

        retry_status, _, _ = _call_json_api(
            message_path, method="POST", access_token=access_token, body=body
        )
        checks.append(("same-id safe retry", retry_status, 503))
        verify_status, verify_messages, _ = _call_json_api(
            message_path, method="GET", access_token=access_token
        )
        checks.append(("retry history polling", verify_status, 200))
        if verify_messages and len(verify_messages.get("items", [])) != 2:
            failed = True
            print("FAIL same-ID retry created duplicate messages.")

        for name, actual, expected in checks:
            passed = actual == expected
            print(f"{'PASS' if passed else 'FAIL'} tutor {name}: HTTP {actual} (expected {expected})")
            failed = failed or not passed
        if failed:
            raise SmokeTestError("One or more real-Keycloak tutor API checks failed.")
    finally:
        _cleanup_temporary_tutor_data(course_id, conversation_id)


async def _database_snapshot() -> dict[UUID, tuple[str | None, str, Any, Any]]:
    from app.users.models import User

    engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                select(
                    User.id,
                    User.keycloak_sub,
                    User.display_name,
                    User.created_at,
                    User.updated_at,
                )
            )
            return {
                row.id: (row.keycloak_sub, row.display_name, row.created_at, row.updated_at)
                for row in result
            }
    except Exception as exc:
        raise SmokeTestError("Could not safely read user profiles from the configured database.") from exc
    finally:
        await engine.dispose()


async def _profile_for_subject(subject: str) -> tuple[UUID, str | None] | None:
    from app.users.models import User

    engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                select(User.id, User.keycloak_sub).where(User.keycloak_sub == subject)
            )
            row = result.one_or_none()
            return (row.id, row.keycloak_sub) if row is not None else None
    except Exception as exc:
        raise SmokeTestError("Could not verify the portal profile in the configured database.") from exc
    finally:
        await engine.dispose()


def _assert_existing_profiles_preserved(
    before: dict[UUID, tuple[str | None, str, Any, Any]],
    after: dict[UUID, tuple[str | None, str, Any, Any]],
) -> None:
    if any(after.get(user_id) != old_profile for user_id, old_profile in before.items()):
        raise SmokeTestError("An existing PostgreSQL user profile changed during provisioning.")


def _assert_api_results(
    api_base_url: str,
    access_token: str,
    expected_role: str,
    token_subject: str,
    token_roles: set[str],
    *,
    read_only: bool,
) -> UUID:
    before_snapshot = asyncio.run(_database_snapshot())
    before_profile = asyncio.run(_profile_for_subject(token_subject))
    if read_only and before_profile is None:
        raise SmokeTestError(
            "Read-only mode requires an existing local user profile; no API request was sent."
        )
    me_status, me_body = _call_api(f"{api_base_url}/api/v1/auth/me", access_token)
    first_profile_status, first_profile = _call_api(f"{api_base_url}/api/v1/me", access_token)
    second_profile_status, second_profile = _call_api(f"{api_base_url}/api/v1/me", access_token)
    anonymous_status, _ = _call_api(f"{api_base_url}/api/v1/me")
    course_list_path = (
        "/api/v1/courses/enrolled"
        if expected_role == "student"
        else "/api/v1/courses/managed"
    )
    course_list_status, course_list_body = _call_api(
        f"{api_base_url}{course_list_path}", access_token
    )
    expected_teacher_status = 403 if expected_role == "student" else 200
    teacher_status, _ = _call_api(
        f"{api_base_url}/api/v1/auth/teacher-only",
        access_token,
    )

    checks = [
        ("/api/v1/auth/me", me_status, 200),
        ("/api/v1/me (first call)", first_profile_status, 200),
        ("/api/v1/me (repeat call)", second_profile_status, 200),
        ("/api/v1/me (no token)", anonymous_status, 401),
        (course_list_path, course_list_status, 200),
        ("/api/v1/auth/teacher-only", teacher_status, expected_teacher_status),
    ]
    failed = False
    for path, actual, expected in checks:
        passed = actual == expected
        print(f"{'PASS' if passed else 'FAIL'} {path}: HTTP {actual} (expected {expected})")
        failed = failed or not passed

    returned_roles = first_profile.get("roles") if first_profile is not None else None
    if first_profile_status == 200 and (
        not isinstance(returned_roles, list) or set(returned_roles) != token_roles
    ):
        failed = True
        print("FAIL /api/v1/me roles differ from the verified Keycloak token roles.")
    auth_roles = me_body.get("roles") if me_body is not None else None
    if me_status == 200 and (
        not isinstance(auth_roles, list) or set(auth_roles) != token_roles
    ):
        failed = True
        print("FAIL /api/v1/auth/me roles differ from the verified Keycloak token roles.")
    if course_list_status == 200 and (
        course_list_body is None
        or not isinstance(course_list_body.get("items"), list)
        or not isinstance(course_list_body.get("total"), int)
    ):
        failed = True
        print(f"FAIL {course_list_path} returned an invalid course-list response.")
    elif course_list_status == 200:
        print(f"PASS {course_list_path} returned a valid read-only course list.")

    first_id = first_profile.get("id") if first_profile is not None else None
    second_id = second_profile.get("id") if second_profile is not None else None
    try:
        parsed_first_id = UUID(first_id) if isinstance(first_id, str) else None
        parsed_second_id = UUID(second_id) if isinstance(second_id, str) else None
    except ValueError:
        parsed_first_id = parsed_second_id = None
    if parsed_first_id is None or parsed_first_id != parsed_second_id:
        failed = True
        print("FAIL repeated /api/v1/me calls did not return the same PostgreSQL user ID.")
    else:
        print("PASS repeated /api/v1/me calls returned the same PostgreSQL user ID.")

    profile = asyncio.run(_profile_for_subject(token_subject))
    if profile is None or profile[1] != token_subject or profile[0] != parsed_first_id:
        failed = True
        print("FAIL database keycloak_sub or user ID does not match the verified token/profile.")
    elif before_profile is None:
        print("PASS newly provisioned keycloak_sub matches the verified token subject.")
    else:
        print("PASS existing subject is linked to the same PostgreSQL profile.")

    after_snapshot = asyncio.run(_database_snapshot())
    _assert_existing_profiles_preserved(before_snapshot, after_snapshot)
    print("PASS all pre-existing PostgreSQL user profiles were preserved.")

    if failed:
        raise SmokeTestError("One or more local API integration checks failed.")
    assert parsed_first_id is not None
    return parsed_first_id


def _run_role(role: str, api_base_url: str, *, read_only: bool,
              tutor_smoke: bool = False) -> tuple[UUID, str]:
    settings = get_settings()
    issuer = settings.oidc_issuer_url.rstrip("/")
    issuer_parts = urlsplit(issuer)
    api_parts = urlsplit(api_base_url)
    if issuer_parts.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise SmokeTestError("This helper only permits a loopback Keycloak issuer.")
    if (
        api_parts.scheme not in {"http", "https"}
        or api_parts.hostname not in {"localhost", "127.0.0.1", "::1"}
        or api_parts.username is not None
        or api_parts.password is not None
        or api_parts.query
        or api_parts.fragment
    ):
        raise SmokeTestError("This helper only sends tokens to a loopback API.")

    discovery = _read_json(f"{issuer}/.well-known/openid-configuration")
    if discovery.get("issuer") != issuer:
        raise SmokeTestError("Keycloak discovery issuer does not match OIDC_ISSUER_URL.")
    authorization_endpoint = discovery.get("authorization_endpoint")
    token_endpoint = discovery.get("token_endpoint")
    if not isinstance(authorization_endpoint, str) or not isinstance(token_endpoint, str):
        raise SmokeTestError("Keycloak discovery document is missing required endpoints.")
    _require_same_origin(issuer, authorization_endpoint, "authorization endpoint")
    _require_same_origin(issuer, token_endpoint, "token endpoint")

    code_verifier = base64.urlsafe_b64encode(secrets.token_bytes(64)).rstrip(b"=").decode("ascii")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode("ascii")).digest())
    code_challenge = challenge.rstrip(b"=").decode("ascii")
    state = secrets.token_urlsafe(32)
    parameters = urllib.parse.urlencode(
        {
            "client_id": WEB_CLIENT_ID,
            "response_type": "code",
            "scope": "openid",
            "redirect_uri": CALLBACK_URI,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "login_hint": EXPECTED_USERNAMES[role],
            "prompt": "login",
        }
    )
    authorization_url = f"{authorization_endpoint}?{parameters}"
    print(
        f"PKCE sign-in for {EXPECTED_USERNAMES[role]}; "
        "enter credentials only in the Keycloak browser page."
    )
    authorization_code = _get_authorization_code(authorization_url, state)
    access_token = _exchange_code(
        token_endpoint,
        authorization_code,
        code_verifier,
        WEB_CLIENT_ID,
    )

    token_subject, token_roles = _validate_and_report_claims(access_token, role)
    user_id = _assert_api_results(
        api_base_url.rstrip("/"),
        access_token,
        role,
        token_subject,
        token_roles,
        read_only=read_only,
    )
    if tutor_smoke:
        if role != "student":
            raise SmokeTestError("Tutor smoke is limited to the test_student account.")
        _assert_tutor_api_results(api_base_url.rstrip("/"), access_token, user_id)
    return user_id, token_subject


def run(role: str, api_base_url: str, *, read_only: bool, tutor_smoke: bool = False) -> None:
    if tutor_smoke:
        if role != "student" or read_only:
            raise SmokeTestError("Use --role student without --read-only for tutor smoke.")
        _assert_isolated_tutor_db()
    roles = ("student", "teacher") if role == "both" else (role,)
    results = [_run_role(test_role, api_base_url, read_only=read_only,
                         tutor_smoke=tutor_smoke and test_role == "student") for test_role in roles]
    if len(results) == 2:
        if results[0][0] == results[1][0] or results[0][1] == results[1][1]:
            raise SmokeTestError("Student and teacher logins did not create separate user profiles.")
        print("PASS test_student and test_teacher resolve to separate PostgreSQL profiles.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Locally test Keycloak PKCE access tokens against the FastAPI auth endpoints."
    )
    parser.add_argument("--role", choices=("student", "teacher", "both"), required=True)
    parser.add_argument("--api-base-url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--read-only",
        action="store_true",
        help="Require an existing local profile before calling the profile endpoint.",
    )
    parser.add_argument(
        "--tutor-smoke", action="store_true",
        help="Also test tutor endpoints; requires the API and this script to use an isolated loopback PostgreSQL database whose name contains 'test'.",
    )
    args = parser.parse_args()

    try:
        run(args.role, args.api_base_url, read_only=args.read_only, tutor_smoke=args.tutor_smoke)
    except SmokeTestError as exc:
        print(f"Integration test failed: {exc}")
        return 1
    finally:
        get_jwks_client.cache_clear()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
