"""The classroom demo hands each process only what it needs from .env.demo."""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]


def _load():
    path = BACKEND / "scripts" / "demo_env.py"
    spec = importlib.util.spec_from_file_location("demo_env", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


DEMO = {
    "DATABASE_URL": "postgresql+asyncpg://portal_demo:db-secret@127.0.0.1:55433/portal_demo",
    "KC_BOOTSTRAP_ADMIN_USERNAME": "admin",
    "KC_BOOTSTRAP_ADMIN_PASSWORD": "kc-secret",
    "DEMO_USER_PASSWORD": "demo-secret",
    "POSTGRES_PASSWORD": "db-secret",
    "LLM_API_KEY": "llm-secret",
    "OIDC_ISSUER_URL": "http://127.0.0.1:8180/realms/siber-portal",
    "NEXT_PUBLIC_OIDC_ISSUER_URL": "http://127.0.0.1:8180/realms/siber-portal",
    "NEXT_PUBLIC_OIDC_CLIENT_ID": "portal-web",
    "PORTAL_API_URL": "http://127.0.0.1:8000",
}
PARENT = {
    "PATH": "/usr/bin",
    "HOME": "/home/x",
    "DATABASE_URL": "postgresql+asyncpg://portal:dev@localhost:5432/portal",
    "LLM_API_KEY": "developer-key",
}


def test_web_gets_public_settings_and_no_secret():
    env = _load().child_environment("web", DEMO, PARENT, Path("repo") / ".env.demo")
    assert env["NEXT_PUBLIC_OIDC_ISSUER_URL"] == DEMO["NEXT_PUBLIC_OIDC_ISSUER_URL"]
    assert env["PORTAL_API_URL"] == DEMO["PORTAL_API_URL"]
    assert env["PATH"] == "/usr/bin"
    assert not any("secret" in value or "dev@" in value for value in env.values())
    assert "DATABASE_URL" not in env and "PORTAL_ENV_FILE" not in env


def test_backend_reads_the_demo_file_and_never_the_developers_values():
    env = _load().child_environment("python", DEMO, PARENT, Path("repo") / ".env.demo")
    assert env["PORTAL_ENV_FILE"] == str(Path("repo") / ".env.demo")
    assert env["LITELLM_MODE"] == "PRODUCTION"
    assert Path(env["PYTHONPATH"]).name == "backend"  # never another checkout's code
    assert "DATABASE_URL" not in env  # comes from .env.demo through PORTAL_ENV_FILE
    assert "developer-key" not in env.values()
    assert "kc-secret" not in env.values() and "demo-secret" not in env.values()


def test_only_the_account_seeder_gets_the_keycloak_passwords():
    env = _load().child_environment("keycloak", DEMO, PARENT, Path("repo") / ".env.demo")
    assert env["KC_BOOTSTRAP_ADMIN_PASSWORD"] == "kc-secret"
    assert env["DEMO_USER_PASSWORD"] == "demo-secret"
    assert env["OIDC_ISSUER_URL"] == DEMO["OIDC_ISSUER_URL"]
    assert "llm-secret" not in env.values() and "developer-key" not in env.values()


def test_unknown_profile_and_symlinked_file_are_refused(tmp_path):
    module = _load()
    with pytest.raises(module.DemoEnvError):
        module.child_environment("everything", DEMO, PARENT, tmp_path / ".env.demo")
    real = tmp_path / "real.env"
    real.write_text("A=1\n")
    link = tmp_path / ".env.demo"
    try:
        link.symlink_to(real)
    except OSError:  # Windows without the symlink privilege
        pytest.skip("creating symlinks is not permitted here")
    with pytest.raises(module.DemoEnvError):
        module.load_demo_values(link)


def test_portal_env_file_replaces_the_developers_env(tmp_path):
    demo = tmp_path / "demo.env"
    demo.write_text("TUTOR_PROVIDER_MODE=mock\nRAG_TOP_K=3\n")
    code = (
        "from app.core.config import Settings; s = Settings(); "
        "print(s.tutor_provider_mode, s.rag_top_k, s.keycloak_admin_client_id)"
    )
    # Keep what the interpreter needs to start on any OS (SYSTEMROOT on Windows), nothing more.
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "WINDIR") if key in os.environ}
    env.update({"PORTAL_ENV_FILE": str(demo), "PYTHONPATH": str(BACKEND)})
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True)
    # Values from the demo file; a setting it lacks is the code default, not the developer's.
    assert out.stdout.split() == ["mock", "3", "None"]


def test_windows_essentials_are_passed_on():
    parent = {**PARENT, "SYSTEMROOT": "C:\\Windows", "TEMP": "C:\\Temp", "SECRET_TOKEN": "x"}
    env = _load().child_environment("web", DEMO, parent, Path("repo") / ".env.demo")
    assert env["SYSTEMROOT"] == "C:\\Windows" and env["TEMP"] == "C:\\Temp"
    assert "SECRET_TOKEN" not in env

