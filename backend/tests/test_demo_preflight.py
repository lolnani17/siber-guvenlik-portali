import asyncio
from pathlib import Path

import pytest

from scripts.demo_preflight import (
    DemoSafetyError,
    DemoTarget,
    _child_environment,
    make_target,
    plan_target,
    validate_compose_config,
    validate_container,
    validate_issuer_document,
    validate_postgres_endpoint_identity,
    validate_postgres_mount,
    with_volume_labels,
)


def values() -> dict[str, str]:
    password = "only-a-test-password-123"
    dsn = f"postgresql+asyncpg://portal_demo:{password}@127.0.0.1:55432/portal_demo"
    issuer = "http://127.0.0.1:8180/realms/siber-portal"
    return {
        "DEMO_COMPOSE_PROJECT": "siber-demo-unit-1234abcd",
        "DEMO_POSTGRES_PORT": "55432",
        "DEMO_KEYCLOAK_PORT": "8180",
        "DEMO_API_PORT": "8000",
        "DEMO_WEB_PORT": "3000",
        "POSTGRES_DB": "portal_demo",
        "POSTGRES_USER": "portal_demo",
        "POSTGRES_PASSWORD": password,
        "KEYCLOAK_DB_NAME": "keycloak_demo",
        "KEYCLOAK_DB_USER": "keycloak_demo",
        "KEYCLOAK_DB_PASSWORD": "only-a-test-keycloak-password",
        "KC_BOOTSTRAP_ADMIN_USERNAME": "demo-admin",
        "KC_BOOTSTRAP_ADMIN_PASSWORD": "only-a-test-admin-password",
        "DEMO_USER_PASSWORD": "only-a-test-user-password",
        "DATABASE_URL": dsn,
        "DEMO_DATABASE_URL": dsn,
        "OIDC_ISSUER_URL": issuer,
        "NEXT_PUBLIC_OIDC_ISSUER_URL": issuer,
        "NEXT_PUBLIC_OIDC_CLIENT_ID": "portal-web",
        "PORTAL_API_URL": "http://127.0.0.1:8000",
    }


def target(env: dict[str, str], tmp_path: Path) -> DemoTarget:
    root = tmp_path / "repo"
    root.mkdir(exist_ok=True)
    env_file = root / ".env.demo"
    env_file.write_text("# isolated unit-test environment\n", encoding="utf-8")
    return make_target(env, env_file=env_file, repo_root=root)


def compose_config(*, project: str = "siber-demo-unit-1234abcd", fixed_name: bool = False,
                   external_volume: bool = False, use_dev_port: bool = False) -> dict:
    env = values()
    config = {
        "name": project,
        "services": {
            "db": {
                "image": "pgvector/pgvector:0.8.7-pg16",
                "environment": {"POSTGRES_DB": "portal_demo", "POSTGRES_USER": "portal_demo"},
                "ports": [{"host_ip": "127.0.0.1", "published": str(5432 if use_dev_port else 55432), "target": 5432}],
                "volumes": [{"type": "volume", "source": "postgres_data", "target": "/var/lib/postgresql/data"}],
            },
            "keycloak-db-setup": {
                "environment": {"KEYCLOAK_DB_NAME": "keycloak_demo", "KEYCLOAK_DB_USER": "keycloak_demo"}
            },
            "keycloak": {
                "image": "quay.io/keycloak/keycloak:26.3.3",
                "environment": {
                    "KC_DB_URL_HOST": "db", "KC_DB_URL_DATABASE": "keycloak_demo",
                    "KC_DB_USERNAME": "keycloak_demo", "KC_HOSTNAME": "http://127.0.0.1:8180",
                },
                "ports": [{"host_ip": "127.0.0.1", "published": "8180", "target": 8080}],
                "volumes": [{
                    "type": "bind", "source": "/repo/infra/keycloak/realm-siber-portal.json",
                    "target": "/opt/keycloak/data/import/siber-portal-realm.json", "read_only": True,
                }],
            },
        },
        "volumes": {
            "postgres_data": {
                "name": f"{project}_postgres_data",
                "external": external_volume,
            }
        },
    }
    if fixed_name:
        config["services"]["db"]["container_name"] = "siber-portal-db"
    return config


def test_rejects_development_database_endpoint_even_if_demo_db_name_is_used(tmp_path):
    env = values()
    env["DATABASE_URL"] = "postgresql+asyncpg://portal_demo:pw@127.0.0.1:5432/portal_demo"
    env["DEMO_DATABASE_URL"] = env["DATABASE_URL"]
    with pytest.raises(DemoSafetyError, match="loopback Compose port"):
        target(env, tmp_path)


def test_rejects_mismatched_database_and_keycloak_targets(tmp_path):
    env = values()
    env["DEMO_DATABASE_URL"] = "postgresql+asyncpg://portal_demo:pw@127.0.0.1:55432/portal_demo"
    with pytest.raises(DemoSafetyError, match="exactly match"):
        target(env, tmp_path)
    env = values()
    env["OIDC_ISSUER_URL"] = "http://127.0.0.1:8080/realms/siber-portal"
    with pytest.raises(DemoSafetyError, match="isolated loopback demo realm"):
        target(env, tmp_path)


def test_rejects_remote_database_and_placeholder_credentials_without_echoing_values(tmp_path):
    env = values()
    env["DATABASE_URL"] = "postgresql+asyncpg://portal_demo:secret@db.internal:55432/portal_demo"
    env["DEMO_DATABASE_URL"] = env["DATABASE_URL"]
    with pytest.raises(DemoSafetyError) as exc:
        target(env, tmp_path)
    assert "secret" not in str(exc.value)
    env = values()
    env["KC_BOOTSTRAP_ADMIN_PASSWORD"] = "replace_with_password"
    with pytest.raises(DemoSafetyError, match="placeholder"):
        target(env, tmp_path)


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"fixed_name": True}, "fixed container_name"),
        ({"external_volume": True}, "non-external volume"),
        ({"use_dev_port": True}, "host port is not isolated"),
        ({"project": "siber-guvenlik-portali"}, "project name does not match"),
    ],
)
def test_rejects_reused_compose_resources(tmp_path, kwargs, message):
    with pytest.raises(DemoSafetyError, match=message):
        validate_compose_config(compose_config(**kwargs), target(values(), tmp_path))


def test_accepts_only_project_scoped_postgres_and_keycloak_resources(tmp_path):
    validate_compose_config(compose_config(), target(values(), tmp_path))


def test_rejects_dev_container_labels_and_shared_port_binding(tmp_path):
    demo = target(values(), tmp_path)
    inspect = {
        "Name": "/siber-portal-db",
        "Config": {"Labels": {
            "com.docker.compose.project": "siber-guvenlik-portali",
            "com.docker.compose.service": "db",
        }},
        "HostConfig": {
            "Binds": [],
            "PortBindings": {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "5432"}]},
        },
    }
    with pytest.raises(DemoSafetyError, match="not owned by the isolated Compose project"):
        validate_container(inspect, demo, "db")


def test_rejects_database_cluster_identity_mismatch(tmp_path):
    demo = target(values(), tmp_path)
    with pytest.raises(DemoSafetyError, match="does not reach the PostgreSQL cluster"):
        validate_postgres_endpoint_identity(
            demo, database="portal_demo", endpoint_cluster_id="wrong",
            container_cluster_id="right", keycloak_database_exists=True,
        )


def test_rejects_wrong_keycloak_issuer_document(tmp_path):
    demo = target(values(), tmp_path)
    with pytest.raises(DemoSafetyError, match="issuer does not match"):
        validate_issuer_document(demo, {"issuer": "http://localhost:8080/realms/siber-portal"})


def test_preflight_does_not_create_secret_or_temporary_config_files(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    env_file = root / ".env.demo"
    env_file.write_text("# invalid target\n", encoding="utf-8")
    before = set(root.iterdir())
    env = values()
    env["DATABASE_URL"] = "postgresql+asyncpg://portal_demo:pw@remote.invalid:55432/portal_demo"
    with pytest.raises(DemoSafetyError):
        make_target(env, env_file=env_file, repo_root=root)
    assert set(root.iterdir()) == before


def test_migration_environment_uses_only_the_explicit_test_database(tmp_path, monkeypatch):
    env = values()
    env["POSTGRES_DB"] = "portal_demo_test"
    env["DATABASE_URL"] = (
        "postgresql+asyncpg://portal_demo:only-a-test-password-123@127.0.0.1:55432/portal_demo_test"
    )
    env["DEMO_DATABASE_URL"] = env["DATABASE_URL"]
    env["COURSE_TEST_DATABASE_URL"] = "postgresql+asyncpg://do-not-use@127.0.0.1:5432/portal_test"
    target(env, tmp_path)
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://dev@127.0.0.1:5432/portal")
    monkeypatch.setenv("COURSE_TEST_DATABASE_URL", "postgresql+asyncpg://dev@127.0.0.1:5432/portal")
    child_env = _child_environment(env)
    assert child_env["DATABASE_URL"] == env["DEMO_DATABASE_URL"]
    assert "/portal_demo_test" in child_env["DATABASE_URL"]
    assert "COURSE_TEST_DATABASE_URL" not in child_env
    assert "KEYCLOAK_DB_PASSWORD" not in child_env
    assert "KC_BOOTSTRAP_ADMIN_PASSWORD" not in child_env
    assert "DEMO_USER_PASSWORD" not in child_env
    assert "LLM_API_KEY" not in child_env


def test_no_existing_keycloak_user_or_password_is_touched_by_preflight():
    # This utility only reads Compose metadata, PostgreSQL identity, and OIDC discovery.
    # User/account preservation remains the Keycloak seeder's separately tested contract.
    import inspect
    from scripts import demo_preflight

    source = inspect.getsource(demo_preflight)
    assert "/admin/realms/" not in source
    assert "reset-password" not in source
    assert "alembic stamp" not in source
    assert "volume rm" not in source
    assert "down -v" not in source


def _db_inspect(project: str, binds: list[str]) -> dict:
    # The shape Docker Compose v2 reports for the demo database (seen on a live run).
    return {
        "Name": f"/{project}-db-1",
        "Config": {"Labels": {
            "com.docker.compose.project": project,
            "com.docker.compose.service": "db",
        }},
        "HostConfig": {
            "Binds": binds,
            "PortBindings": {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "55432"}]},
        },
    }


def test_accepts_the_named_demo_volume_docker_reports_as_a_bind(tmp_path):
    demo = target(values(), tmp_path)
    project = values()["DEMO_COMPOSE_PROJECT"]
    validate_container(
        _db_inspect(project, [f"{project}_postgres_data:/var/lib/postgresql/data:rw"]), demo, "db"
    )


@pytest.mark.parametrize("bind", [
    "/Users/someone/pgdata:/var/lib/postgresql/data:rw",
    "siber-guvenlik-portali_postgres_data:/var/lib/postgresql/data:rw",
])
def test_rejects_host_paths_and_other_volumes_for_the_demo_database(tmp_path, bind):
    demo = target(values(), tmp_path)
    project = values()["DEMO_COMPOSE_PROJECT"]
    with pytest.raises(DemoSafetyError, match="cannot use a host bind mount"):
        validate_container(_db_inspect(project, [bind]), demo, "db")


def _db_mounts(project: str) -> dict:
    # Docker's container inspect: the data mount carries no labels of its own.
    return {"Mounts": [{
        "Type": "volume", "Name": f"{project}_postgres_data",
        "Destination": "/var/lib/postgresql/data",
    }]}


def test_volume_labels_come_from_the_volume_not_the_container(tmp_path):
    demo = target(values(), tmp_path)
    project = values()["DEMO_COMPOSE_PROJECT"]
    with pytest.raises(DemoSafetyError, match="not owned by the demo Compose project"):
        validate_postgres_mount(_db_mounts(project), demo)  # what the old code checked
    labels = {"com.docker.compose.project": project, "com.docker.compose.volume": "postgres_data"}
    validate_postgres_mount(with_volume_labels(_db_mounts(project), labels), demo)


def test_a_volume_labelled_for_another_project_is_still_refused(tmp_path):
    demo = target(values(), tmp_path)
    project = values()["DEMO_COMPOSE_PROJECT"]
    foreign = {"com.docker.compose.project": "siber-guvenlik-portali"}
    with pytest.raises(DemoSafetyError, match="not owned by the demo Compose project"):
        validate_postgres_mount(with_volume_labels(_db_mounts(project), foreign), demo)


def test_plan_validates_compose_config_before_inspecting_resources(tmp_path, monkeypatch):
    demo = target(values(), tmp_path)
    calls = []

    def reject_config(_target):
        calls.append("config")
        raise DemoSafetyError("unsafe Compose project")

    monkeypatch.setattr("scripts.demo_preflight._resolved_config", reject_config)
    monkeypatch.setattr("scripts.demo_preflight._run", lambda *a, **k: calls.append("docker") or "")
    with pytest.raises(DemoSafetyError, match="unsafe Compose project"):
        asyncio.run(plan_target(demo))
    assert calls == ["config"]


def test_plan_rejects_partial_existing_resources_without_reuse(tmp_path, monkeypatch):
    demo = target(values(), tmp_path)
    monkeypatch.setattr("scripts.demo_preflight._resolved_config", lambda _target: {})
    monkeypatch.setattr("scripts.demo_preflight._run", lambda *a, **k: "db\n")
    monkeypatch.setattr("scripts.demo_preflight.verify_running_target", lambda _target: pytest.fail("partial resources must not be reused"))
    with pytest.raises(DemoSafetyError, match="partial or unexpected"):
        asyncio.run(plan_target(demo))


def test_plan_allows_repeat_only_after_full_target_verification(tmp_path, monkeypatch):
    demo = target(values(), tmp_path)
    calls = []
    monkeypatch.setattr("scripts.demo_preflight._resolved_config", lambda _target: {})

    def run(argv, **_kwargs):
        calls.append(argv)
        if "ps" in argv:
            return "db\nkeycloak-db-setup\nkeycloak\n"
        return f"{demo.project}_postgres_data\n"

    async def verify(_target):
        calls.append("verified")

    monkeypatch.setattr("scripts.demo_preflight._run", run)
    monkeypatch.setattr("scripts.demo_preflight.verify_running_target", verify)
    monkeypatch.setattr("scripts.demo_preflight.ensure_ports_free", lambda _target: pytest.fail("repeat run must verify existing services"))
    asyncio.run(plan_target(demo))
    assert calls[-1] == "verified"


def test_plan_refuses_orphaned_project_volume(tmp_path, monkeypatch):
    demo = target(values(), tmp_path)
    monkeypatch.setattr("scripts.demo_preflight._resolved_config", lambda _target: {})

    def run(argv, **_kwargs):
        return "" if "ps" in argv else f"{demo.project}_postgres_data\n"

    monkeypatch.setattr("scripts.demo_preflight._run", run)
    monkeypatch.setattr("scripts.demo_preflight.ensure_ports_free", lambda _target: pytest.fail("must reject orphan volume"))
    with pytest.raises(DemoSafetyError, match="unverified demo PostgreSQL volume"):
        asyncio.run(plan_target(demo))


def test_demo_shell_orders_plan_before_compose_up_and_migration():
    root = Path(__file__).resolve().parents[2]
    source = (root / "scripts" / "demo.sh").read_text(encoding="utf-8")
    assert "set -eu" in source
    plan = source.index("demo_preflight.py plan --env-file")
    project = source.index("PROJECT=$(env_value DEMO_COMPOSE_PROJECT)")
    compose_up = source.index("compose up -d db keycloak")
    verify = source.index("demo_preflight.py verify --env-file")
    migrate = source.index("demo_preflight.py migrate --env-file")
    assert plan < project < compose_up < verify < migrate
    assert source.index("Node.js (>= 20.9)") > plan
    assert 'if [ -n "$(compose ps' not in source
    assert source.index('mkdir -p "$LOGS"') > plan


def test_migration_does_not_run_when_preflight_verification_fails(tmp_path, monkeypatch):
    demo = target(values(), tmp_path)
    monkeypatch.setattr("scripts.demo_preflight._load_target", lambda *_args: (demo, values()))

    async def reject(_target):
        raise DemoSafetyError("verification failed")

    monkeypatch.setattr("scripts.demo_preflight.verify_running_target", reject)
    monkeypatch.setattr("scripts.demo_preflight.subprocess.run", lambda *a, **k: pytest.fail("migration must not run"))
    from scripts.demo_preflight import _main_async

    with pytest.raises(DemoSafetyError, match="verification failed"):
        asyncio.run(_main_async("migrate", ".env.demo", tmp_path))

