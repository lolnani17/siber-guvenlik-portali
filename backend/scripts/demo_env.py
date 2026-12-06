"""Run one classroom-demo process with only the settings it needs from .env.demo.

Profiles:
    python    backend tools and the API: read .env.demo instead of the developer's .env
    keycloak  the demo-account seeder: also gets the admin and demo-user passwords
    web       Next.js: only the public issuer, client id and API address, never a secret

Usage (repo root):
    backend/.venv/bin/python backend/scripts/demo_env.py --profile web -- npm run build
"""

import argparse
import os
import sys
from pathlib import Path

from dotenv import dotenv_values

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_ENV_FILE = REPO_ROOT / ".env.demo"
# Enough for interpreters, npm and Docker to run; nothing that names a database or a secret.
# The second line is Windows: without SYSTEMROOT Python cannot open a socket (WinError 10106),
# and npm needs APPDATA, COMSPEC and a temp folder.
OS_ESSENTIALS = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG", "LC_ALL", "TERM",
                 "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "USERPROFILE",
                 "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES")
KEYCLOAK_SEED_KEYS = (
    "OIDC_ISSUER_URL",
    "KC_BOOTSTRAP_ADMIN_USERNAME",
    "KC_BOOTSTRAP_ADMIN_PASSWORD",
    "DEMO_USER_PASSWORD",
)
WEB_KEYS = ("NEXT_PUBLIC_OIDC_ISSUER_URL", "NEXT_PUBLIC_OIDC_CLIENT_ID", "PORTAL_API_URL")
PROFILES = ("python", "keycloak", "web")


class DemoEnvError(ValueError):
    pass


def load_demo_values(env_file: Path = DEMO_ENV_FILE) -> dict[str, str]:
    if env_file.is_symlink() or not env_file.is_file():
        raise DemoEnvError(f"{env_file} must be a regular file; copy demo.env.example to .env.demo.")
    return {key: value for key, value in dotenv_values(env_file).items() if value is not None}


def child_environment(
    profile: str, values: dict[str, str], parent: dict[str, str], env_file: Path = DEMO_ENV_FILE
) -> dict[str, str]:
    if profile not in PROFILES:
        raise DemoEnvError(f"Unknown profile {profile!r}.")
    env = {key: parent[key] for key in OS_ESSENTIALS if key in parent}
    if profile == "web":
        env.update({key: values[key] for key in WEB_KEYS if key in values})
        env["NEXT_TELEMETRY_DISABLED"] = "1"
        return env
    # The backend reads this file instead of .env, so a setting missing from .env.demo falls
    # back to the code default, never to the developer's value. LiteLLM would otherwise load
    # the developer's .env into the process on import.
    env["PORTAL_ENV_FILE"] = str(env_file)
    # Always this checkout's code: an editable install may point `app` at another checkout,
    # whose settings would not know PORTAL_ENV_FILE and would fall back to its .env.
    env["PYTHONPATH"] = str(REPO_ROOT / "backend")
    env["LITELLM_MODE"] = "PRODUCTION"
    if profile == "keycloak":
        env.update({key: values[key] for key in KEYCLOAK_SEED_KEYS if key in values})
    return env


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--profile", choices=PROFILES, required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("give the command to run after --")
    try:
        env = child_environment(args.profile, load_demo_values(), dict(os.environ))
    except DemoEnvError as exc:
        print(f"demo_env: {exc}", file=sys.stderr)
        return 2
    os.execvpe(command[0], command, env)


if __name__ == "__main__":
    raise SystemExit(main())
