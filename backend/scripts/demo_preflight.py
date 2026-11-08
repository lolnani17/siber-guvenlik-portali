"""Fail-closed preflight for a separately named local demo Compose project.

This script never creates or deletes Docker resources. `plan` checks the resolved
configuration and free loopback ports. `verify` confirms Docker labels, the attached
project volume, the live PostgreSQL cluster identity, and the Keycloak issuer. `migrate`
is the only command that invokes Alembic, and only after `verify` succeeds.

Run from the repository root with an ignored `.env.demo` copied from demo.env.example.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import socket
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping
from urllib.error import URLError
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen

import asyncpg
from dotenv import dotenv_values


class DemoSafetyError(RuntimeError):
    """A safe-to-display failure that never includes environment values."""


@dataclass(frozen=True)
class DemoTarget:
    project: str
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str = field(repr=False)
    keycloak_db_name: str = ""
    keycloak_db_user: str = ""
    keycloak_port: int = 0
    api_port: int = 0
    web_port: int = 0
    issuer: str = ""
    env_file: Path = Path()
    repo_root: Path = Path()


_PROJECT_RE = re.compile(r"^siber-demo-[a-z0-9]{2,16}-[a-f0-9]{8}$")
_DB_RE = re.compile(r"^portal_demo(?:_[a-z0-9]+)*$")
_KC_DB_RE = re.compile(r"^keycloak_demo(?:_[a-z0-9]+)*$")
_IDENT_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
_RESERVED_PORTS = {5432, 8080}
_SERVICES = {"db", "keycloak-db-setup", "keycloak"}


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise DemoSafetyError(message)


def _port(values: Mapping[str, str], key: str) -> int:
    raw = values.get(key, "")
    _require(raw.isdigit(), f"{key} must be explicitly set to a valid port.")
    port = int(raw)
    _require(1024 <= port <= 65535, f"{key} is outside the allowed port range.")
    _require(port not in _RESERVED_PORTS, f"{key} points to a development service port.")
    return port


def make_target(
    values: Mapping[str, str | None], *, env_file: Path, repo_root: Path
) -> DemoTarget:
    """Validate explicit demo-only environment values without opening a connection."""
    resolved_root = repo_root.resolve()
    expected_env = resolved_root / ".env.demo"
    _require(not env_file.is_symlink(), "The demo environment file must not be a symlink.")
    _require(env_file.resolve() == expected_env, "Use only the repository .env.demo file.")
    _require(env_file.is_file(), "The .env.demo file is missing.")

    env = {key: value for key, value in values.items() if isinstance(value, str)}
    required = {
        "DEMO_COMPOSE_PROJECT", "DEMO_POSTGRES_PORT", "DEMO_KEYCLOAK_PORT",
        "DEMO_API_PORT", "DEMO_WEB_PORT", "POSTGRES_DB", "POSTGRES_USER",
        "POSTGRES_PASSWORD", "KEYCLOAK_DB_NAME", "KEYCLOAK_DB_USER",
        "KEYCLOAK_DB_PASSWORD", "KC_BOOTSTRAP_ADMIN_USERNAME",
        "KC_BOOTSTRAP_ADMIN_PASSWORD", "DEMO_USER_PASSWORD", "DATABASE_URL",
        "DEMO_DATABASE_URL", "OIDC_ISSUER_URL", "NEXT_PUBLIC_OIDC_ISSUER_URL",
        "PORTAL_API_URL",
    }
    missing = sorted(key for key in required if not env.get(key, "").strip())
    _require(not missing, f"Missing explicit demo settings: {', '.join(missing)}.")

    project = env["DEMO_COMPOSE_PROJECT"]
    _require(bool(_PROJECT_RE.fullmatch(project)) and "user-" not in project,
             "Set a unique demo project name: siber-demo-<owner>-<8-hex-suffix>.")

    db_port = _port(env, "DEMO_POSTGRES_PORT")
    keycloak_port = _port(env, "DEMO_KEYCLOAK_PORT")
    api_port = _port(env, "DEMO_API_PORT")
    web_port = _port(env, "DEMO_WEB_PORT")
    ports = [db_port, keycloak_port, api_port, web_port]
    _require(len(set(ports)) == len(ports), "Demo service host ports must be distinct.")

    db_name = env["POSTGRES_DB"]
    db_user = env["POSTGRES_USER"]
    kc_db = env["KEYCLOAK_DB_NAME"]
    kc_user = env["KEYCLOAK_DB_USER"]
    _require(bool(_DB_RE.fullmatch(db_name)), "POSTGRES_DB must use a dedicated portal_demo name.")
    _require(bool(_IDENT_RE.fullmatch(db_user)) and db_user.startswith("portal_demo"),
             "POSTGRES_USER must be dedicated to the demo database.")
    _require(bool(_KC_DB_RE.fullmatch(kc_db)), "KEYCLOAK_DB_NAME must use a dedicated keycloak_demo name.")
    _require(bool(_IDENT_RE.fullmatch(kc_user)) and kc_user.startswith("keycloak_demo"),
             "KEYCLOAK_DB_USER must be dedicated to the demo Keycloak database.")
    _require(db_name != kc_db and db_user != kc_user, "Portal and Keycloak DB identities must be separate.")

    db_url = env["DATABASE_URL"]
    _require(db_url == env["DEMO_DATABASE_URL"], "DATABASE_URL must exactly match DEMO_DATABASE_URL.")
    parsed = urlsplit(db_url)
    _require(parsed.scheme == "postgresql+asyncpg", "The demo DATABASE_URL must use postgresql+asyncpg.")
    _require(parsed.hostname == "127.0.0.1" and parsed.port == db_port,
             "The demo database endpoint must be the configured loopback Compose port.")
    _require(unquote(parsed.path.lstrip("/")) == db_name, "DATABASE_URL database does not match POSTGRES_DB.")
    _require(unquote(parsed.username or "") == db_user and bool(parsed.password),
             "DATABASE_URL user/password does not match the explicit demo settings.")
    _require(unquote(parsed.password or "") == env["POSTGRES_PASSWORD"],
             "DATABASE_URL password does not match POSTGRES_PASSWORD.")
    _require(not parsed.query and not parsed.fragment, "DATABASE_URL options are ambiguous for preflight.")
    _require(not any(marker in (parsed.password or "").lower() for marker in ("replace_with", "change_me", "example")),
             "DATABASE_URL still contains a placeholder password.")
    _require(not any(env[key].lower().startswith(("replace_with", "change_me", "example")) for key in (
        "POSTGRES_PASSWORD", "KEYCLOAK_DB_PASSWORD", "KC_BOOTSTRAP_ADMIN_PASSWORD", "DEMO_USER_PASSWORD"
    )), "A demo password is still a placeholder.")

    issuer = env["OIDC_ISSUER_URL"].rstrip("/")
    issuer_parts = urlsplit(issuer)
    _require(issuer_parts.scheme == "http" and issuer_parts.hostname == "127.0.0.1"
             and issuer_parts.port == keycloak_port
             and issuer_parts.path == "/realms/siber-portal"
             and not issuer_parts.query and not issuer_parts.fragment,
             "OIDC_ISSUER_URL must identify the isolated loopback demo realm.")
    _require(env["NEXT_PUBLIC_OIDC_ISSUER_URL"].rstrip("/") == issuer,
             "Frontend and backend must use the same isolated Keycloak issuer.")
    expected_api = f"http://127.0.0.1:{api_port}"
    _require(env["PORTAL_API_URL"].rstrip("/") == expected_api,
             "PORTAL_API_URL must point to the explicitly configured local demo API.")
    _require(env.get("NEXT_PUBLIC_OIDC_CLIENT_ID", "portal-web") == "portal-web",
             "The demo frontend must use the portal-web public client.")

    return DemoTarget(
        project=project, db_host=parsed.hostname, db_port=db_port, db_name=db_name,
        db_user=db_user, db_password=unquote(parsed.password or ""),
        keycloak_db_name=kc_db, keycloak_db_user=kc_user, keycloak_port=keycloak_port,
        api_port=api_port, web_port=web_port, issuer=issuer, env_file=env_file.resolve(),
        repo_root=resolved_root,
    )


def _env_map(value: Any) -> dict[str, str]:
    if isinstance(value, dict):
        return {str(k): str(v) for k, v in value.items()}
    if isinstance(value, list):
        result: dict[str, str] = {}
        for item in value:
            if isinstance(item, str) and "=" in item:
                key, val = item.split("=", 1)
                result[key] = val
        return result
    return {}


def validate_compose_config(config: Mapping[str, Any], target: DemoTarget) -> None:
    """Reject reused container names, ports, volumes, DBs, or non-demo services."""
    _require(config.get("name") == target.project, "Resolved Compose project name does not match the demo target.")
    services = config.get("services")
    _require(isinstance(services, dict) and set(services) == _SERVICES,
             "Compose services differ from the approved isolated demo stack.")
    for service_name, service in services.items():
        _require(not service.get("container_name"), f"Compose service {service_name} has a fixed container_name.")

    db = services["db"]
    kc = services["keycloak"]
    _require(db.get("image") == "pgvector/pgvector:0.8.7-pg16", "Demo PostgreSQL image is not pinned as expected.")
    _require(kc.get("image") == "quay.io/keycloak/keycloak:26.3.3", "Demo Keycloak image is not pinned as expected.")
    db_env = _env_map(db.get("environment"))
    kc_env = _env_map(kc.get("environment"))
    setup_env = _env_map(services["keycloak-db-setup"].get("environment"))
    _require(db_env.get("POSTGRES_DB") == target.db_name and db_env.get("POSTGRES_USER") == target.db_user,
             "Resolved PostgreSQL database/user does not match the demo target.")
    _require(kc_env.get("KC_DB_URL_HOST") == "db"
             and kc_env.get("KC_DB_URL_DATABASE") == target.keycloak_db_name
             and kc_env.get("KC_DB_USERNAME") == target.keycloak_db_user,
             "Keycloak is not configured for its dedicated database in the demo project.")
    _require(setup_env.get("KEYCLOAK_DB_NAME") == target.keycloak_db_name
             and setup_env.get("KEYCLOAK_DB_USER") == target.keycloak_db_user,
             "Keycloak database provisioning does not match the isolated target.")
    _require(kc_env.get("KC_HOSTNAME") == f"http://127.0.0.1:{target.keycloak_port}",
             "Keycloak advertised hostname does not match its isolated port.")

    expected_ports = {"db": (target.db_port, 5432), "keycloak": (target.keycloak_port, 8080)}
    for service_name, (host_port, container_port) in expected_ports.items():
        entries = services[service_name].get("ports", [])
        _require(len(entries) == 1 and isinstance(entries[0], dict),
                 f"{service_name} must publish exactly one explicit loopback port.")
        port = entries[0]
        _require(port.get("host_ip") == "127.0.0.1"
                 and int(port.get("published", -1)) == host_port
                 and int(port.get("target", -1)) == container_port,
                 f"{service_name} host port is not isolated as configured.")

    declared = config.get("volumes", {}).get("postgres_data", {})
    _require(isinstance(declared, dict) and declared.get("external", False) is False
             and declared.get("name") == f"{target.project}_postgres_data",
             "PostgreSQL volume must be a project-owned, non-external volume.")
    db_mounts = db.get("volumes", [])
    _require(any(isinstance(mount, dict) and mount.get("type") == "volume"
                 and mount.get("source") == "postgres_data"
                 and mount.get("target") == "/var/lib/postgresql/data"
                 for mount in db_mounts),
             "PostgreSQL data must use the dedicated named project volume.")
    _require(not any(isinstance(mount, dict) and mount.get("type") == "bind"
                     and mount.get("target") == "/var/lib/postgresql/data" for mount in db_mounts),
             "PostgreSQL data cannot use a host bind mount.")
    kc_mounts = kc.get("volumes", [])
    _require(len(kc_mounts) == 1 and all(
        isinstance(mount, dict) and mount.get("type") == "bind"
        and mount.get("target") == "/opt/keycloak/data/import/siber-portal-realm.json"
        and mount.get("read_only") is True
        for mount in kc_mounts
    ), "Keycloak may mount only the read-only realm import file; persistent state belongs in its DB.")


def ensure_ports_free(target: DemoTarget) -> None:
    for port in (target.db_port, target.keycloak_port, target.api_port, target.web_port):
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError as exc:
            raise DemoSafetyError(f"Required demo loopback port {port} is already occupied.") from None
        finally:
            probe.close()


def validate_container(inspect: Mapping[str, Any], target: DemoTarget, service: str) -> None:
    labels = inspect.get("Config", {}).get("Labels", {}) or {}
    _require(labels.get("com.docker.compose.project") == target.project
             and labels.get("com.docker.compose.service") == service,
             f"Container for {service} is not owned by the isolated Compose project.")
    name = str(inspect.get("Name", ""))
    _require(name.startswith(f"/{target.project}-{service}-"),
             f"Container name for {service} is not project-scoped.")
    binds = inspect.get("HostConfig", {}).get("Binds") or []
    if service == "db":
        # Docker lists the named volume here too, as "<volume>:/var/lib/postgresql/data:rw".
        # Only that volume is allowed; any other entry would be a host path.
        _require(all(bind.split(":", 1)[0] == f"{target.project}_postgres_data" for bind in binds),
                 "PostgreSQL cannot use a host bind mount.")
    elif service == "keycloak":
        _require(len(binds) == 1 and binds[0].endswith(
            ":/opt/keycloak/data/import/siber-portal-realm.json:ro"
        ), "Keycloak may mount only its read-only realm import file.")
    expected_host_port, target_port = (target.db_port, 5432) if service == "db" else (target.keycloak_port, 8080)
    bindings = inspect.get("HostConfig", {}).get("PortBindings") or {}
    actual = bindings.get(f"{target_port}/tcp", [])
    _require(len(actual) == 1 and actual[0].get("HostIp") == "127.0.0.1"
             and actual[0].get("HostPort") == str(expected_host_port),
             f"Container {service} is not bound to its reserved loopback port.")


def validate_postgres_mount(inspect: Mapping[str, Any], target: DemoTarget) -> None:
    mounts = inspect.get("Mounts", [])
    data_mount = next((m for m in mounts if m.get("Destination") == "/var/lib/postgresql/data"), None)
    _require(data_mount is not None and data_mount.get("Type") == "volume"
             and data_mount.get("Name") == f"{target.project}_postgres_data",
             "Running PostgreSQL container is not using the dedicated demo volume.")
    labels = data_mount.get("Labels") or {}
    _require(labels.get("com.docker.compose.project") == target.project,
             "PostgreSQL data volume is not owned by the demo Compose project.")


def validate_postgres_endpoint_identity(
    target: DemoTarget, *, database: str, endpoint_cluster_id: str,
    container_cluster_id: str, keycloak_database_exists: bool,
) -> None:
    _require(database == target.db_name and endpoint_cluster_id == container_cluster_id,
             "DATABASE_URL does not reach the PostgreSQL cluster owned by the demo Compose project.")
    _require(keycloak_database_exists,
             "The dedicated Keycloak database is not present in the isolated PostgreSQL cluster.")


def validate_issuer_document(target: DemoTarget, document: Mapping[str, Any]) -> None:
    _require(document.get("issuer", "").rstrip("/") == target.issuer,
             "Keycloak discovery issuer does not match the isolated target.")


def _run(argv: list[str], *, cwd: Path, env: Mapping[str, str] | None = None) -> str:
    try:
        result = subprocess.run(argv, cwd=cwd, env=env, check=False, capture_output=True, text=True)
    except OSError:
        raise DemoSafetyError("A required local executable could not be started.") from None
    if result.returncode != 0:
        raise DemoSafetyError("A safety preflight command failed; no migration or seed was run.")
    return result.stdout.strip()


def _compose_prefix(target: DemoTarget) -> list[str]:
    return [
        "docker", "compose", "--project-name", target.project,
        "--env-file", str(target.env_file),
        "-f", str(target.repo_root / "infra" / "docker-compose.yml"),
        "-f", str(target.repo_root / "infra" / "docker-compose.demo.yml"),
    ]


def _resolved_config(target: DemoTarget) -> Mapping[str, Any]:
    raw = _run(_compose_prefix(target) + ["config", "--format", "json"], cwd=target.repo_root)
    try:
        config = json.loads(raw)
    except json.JSONDecodeError:
        raise DemoSafetyError("Resolved Compose configuration is invalid.") from None
    validate_compose_config(config, target)
    return config


def _container_inspect(target: DemoTarget, service: str) -> Mapping[str, Any]:
    ids = _run(_compose_prefix(target) + ["ps", "--all", "-q", service], cwd=target.repo_root).splitlines()
    _require(len(ids) == 1 and bool(ids[0]), f"Expected exactly one demo {service} container.")
    raw = _run(["docker", "inspect", ids[0]], cwd=target.repo_root)
    try:
        result = json.loads(raw)
    except json.JSONDecodeError:
        raise DemoSafetyError("Docker returned invalid container metadata.") from None
    _require(isinstance(result, list) and len(result) == 1, "Docker container identity is ambiguous.")
    return result[0]


def with_volume_labels(inspect: Mapping[str, Any], volume_labels: Mapping[str, str]) -> dict[str, Any]:
    """Container inspect output lists mounts without their volume's labels; Docker keeps those
    on the volume itself. Copy them onto the data mount so validate_postgres_mount can check them."""
    enriched = dict(inspect)
    enriched["Mounts"] = [
        {**mount, "Labels": dict(volume_labels)}
        if mount.get("Destination") == "/var/lib/postgresql/data" and mount.get("Type") == "volume"
        else mount
        for mount in inspect.get("Mounts", [])
    ]
    return enriched


def _volume_labels(target: DemoTarget) -> Mapping[str, str]:
    raw = _run(["docker", "volume", "inspect", f"{target.project}_postgres_data"], cwd=target.repo_root)
    try:
        result = json.loads(raw)
    except json.JSONDecodeError:
        raise DemoSafetyError("Docker returned invalid volume metadata.") from None
    _require(isinstance(result, list) and len(result) == 1, "Demo volume identity is ambiguous.")
    return result[0].get("Labels") or {}


async def _verify_database(target: DemoTarget, postgres_inspect: Mapping[str, Any]) -> None:
    env_values = dotenv_values(target.env_file)
    password = str(env_values.get("POSTGRES_PASSWORD") or "")
    _require(bool(password), "Demo PostgreSQL password is missing.")
    validate_postgres_mount(with_volume_labels(postgres_inspect, _volume_labels(target)), target)

    container_id = str(postgres_inspect.get("Id", ""))
    _require(bool(container_id), "PostgreSQL container identity is missing.")
    inside = _run(
        _compose_prefix(target) + [
            "exec", "-T", "db", "psql", "-X", "-qAt", "-U", target.db_user,
            "-d", target.db_name, "-c", "SELECT system_identifier::text FROM pg_control_system()",
        ], cwd=target.repo_root,
    )
    _require(bool(re.fullmatch(r"[0-9]+", inside)), "PostgreSQL container identity could not be verified.")
    try:
        connection = await asyncpg.connect(
            host=target.db_host, port=target.db_port, user=target.db_user, password=password,
            database=target.db_name, timeout=5,
            server_settings={"application_name": "portal_demo_preflight"},
        )
        try:
            actual_db, actual_cluster_id = await connection.fetchrow(
                "SELECT current_database(), system_identifier::text FROM pg_control_system()"
            )
            kc_db_exists = await connection.fetchval(
                "SELECT EXISTS (SELECT 1 FROM pg_database WHERE datname = $1)", target.keycloak_db_name
            )
        finally:
            await connection.close()
    except Exception:
        raise DemoSafetyError("Could not verify the live PostgreSQL endpoint; migrations are blocked.") from None
    validate_postgres_endpoint_identity(
        target, database=actual_db, endpoint_cluster_id=actual_cluster_id,
        container_cluster_id=inside, keycloak_database_exists=kc_db_exists,
    )


def _verify_keycloak(target: DemoTarget, inspect: Mapping[str, Any]) -> None:
    validate_container(inspect, target, "keycloak")
    env_items = inspect.get("Config", {}).get("Env", []) or []
    env = dict(item.split("=", 1) for item in env_items if isinstance(item, str) and "=" in item)
    _require(env.get("KC_DB_URL_HOST") == "db"
             and env.get("KC_DB_URL_DATABASE") == target.keycloak_db_name
             and env.get("KC_DB_USERNAME") == target.keycloak_db_user,
             "Running Keycloak container is not connected to its isolated database.")
    discovery = target.issuer + "/.well-known/openid-configuration"
    try:
        with urlopen(discovery, timeout=5) as response:
            document = json.loads(response.read().decode("utf-8"))
    except (OSError, URLError, json.JSONDecodeError, UnicodeDecodeError):
        raise DemoSafetyError("The isolated Keycloak issuer could not be verified.") from None
    validate_issuer_document(target, document)


async def verify_running_target(target: DemoTarget) -> None:
    _resolved_config(target)
    ensure_ports_free_for_app(target)
    db = _container_inspect(target, "db")
    kc = _container_inspect(target, "keycloak")
    validate_container(db, target, "db")
    _require(db.get("State", {}).get("Running") is True, "Demo PostgreSQL is not running.")
    _require(kc.get("State", {}).get("Running") is True, "Demo Keycloak is not running.")
    await _verify_database(target, db)
    _verify_keycloak(target, kc)


async def plan_target(target: DemoTarget) -> None:
    """Validate before any Compose side effect; permit only a fully verified repeat run."""
    _resolved_config(target)
    services = _run(
        _compose_prefix(target) + ["ps", "--all", "--format", "{{.Service}}"],
        cwd=target.repo_root,
    ).splitlines()
    volume_name = f"{target.project}_postgres_data"
    volumes = _run(
        ["docker", "volume", "ls", "--format", "{{.Name}}"], cwd=target.repo_root,
    ).splitlines()
    matching_volumes = [name for name in volumes if name == volume_name]

    if services:
        expected = sorted(_SERVICES)
        _require(sorted(services) == expected,
                 "Existing demo Compose resources are partial or unexpected; refusing reuse.")
        await verify_running_target(target)
        return

    _require(not matching_volumes,
             "An unverified demo PostgreSQL volume already exists; refusing to reuse it.")
    ensure_ports_free(target)


def ensure_ports_free_for_app(target: DemoTarget) -> None:
    for port in (target.api_port, target.web_port):
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            raise DemoSafetyError(f"Required demo application port {port} is already occupied.") from None
        finally:
            probe.close()


def _child_environment(values: Mapping[str, str | None]) -> dict[str, str]:
    # Inherit only OS essentials. In particular, a developer's DATABASE_URL or
    # COURSE_TEST_DATABASE_URL can never override the explicit .env.demo target.
    safe_os = {key: value for key, value in os.environ.items() if key.upper() in {
        "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME", "USERPROFILE",
        "LOCALAPPDATA", "APPDATA", "VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH",
    }}
    safe_os["DATABASE_URL"] = str(values["DEMO_DATABASE_URL"])
    safe_os["APP_ENV"] = "demo"
    safe_os["TUTOR_PROVIDER_MODE"] = "unconfigured"
    safe_os["LITELLM_MODE"] = "PRODUCTION"
    return safe_os


def _load_target(env_file_arg: str, repo_root: Path) -> tuple[DemoTarget, dict[str, str | None]]:
    env_file = Path(env_file_arg)
    if not env_file.is_absolute():
        env_file = repo_root / env_file
    _require(not env_file.is_symlink(), "The demo environment file must not be a symlink.")
    values = dotenv_values(env_file)
    target = make_target(values, env_file=env_file, repo_root=repo_root)
    return target, values


async def _main_async(command: str, env_file_arg: str, repo_root: Path) -> None:
    target, values = _load_target(env_file_arg, repo_root)
    if command == "plan":
        await plan_target(target)
        print("Demo target validated; new resources are clear or existing resources are verified.")
        return

    await verify_running_target(target)
    if command == "verify":
        print("Live demo PostgreSQL cluster and Keycloak issuer match the isolated project.")
        return

    if command == "migrate":
        backend = repo_root / "backend"
        command_result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=backend, env=_child_environment(values), check=False,
            capture_output=True, text=True,
        )
        _require(command_result.returncode == 0,
                 "Alembic upgrade failed on the verified demo database; output was suppressed to protect secrets.")
        print("Alembic upgrade completed on the verified isolated demo database.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("plan", "verify", "migrate"))
    parser.add_argument("--env-file", required=True, help="Must be the ignored repository .env.demo file.")
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[2]
    try:
        asyncio.run(_main_async(args.command, args.env_file, repo_root))
    except DemoSafetyError as exc:
        print(f"Demo preflight refused: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
