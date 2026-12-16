# Security Policy

## Scope and Deployment Disclaimer

**This repository is a local academic research prototype**, published on GitHub and Zenodo solely for academic source-code transparency, citation, and reproducibility.

- **Production deployment has NOT been validated.**
- **Do NOT expose this prototype directly to the public internet.**
- The included Docker Compose configuration (`infra/docker-compose.yml`) runs Keycloak in development mode (`start-dev`, `KC_HTTP_ENABLED=true`) with local-only development password placeholders (`*_dev_password`), bound to loopback / local development ports.
- Any future production or institutional deployment would require independent security hardening, mandatory TLS/HTTPS termination, Keycloak production mode (`start`), unique secret management, reverse-proxy rate limiting, and institutional data-protection (KVKK/GDPR) review.

---

## Known Security Limitations and Team-Approved Temporary Risk Acceptance

The following dependency findings remain **unresolved** in `v1.0.0`. They are **not** claimed to be fixed; instead, the project team has documented a temporary, scope-bound risk acceptance strictly for **local, single-user, isolated academic evaluation**:

### 1. `filelock==3.32.7` (Transitive Backend Dependency — Open)
- **Advisories:** 1 High (`CVE-2026-112940` / `GHSA-v4x8-3wr5-3wq8`), 13 Moderate, 26 Low (upstream fixes require `filelock 4.x`, up to `4.3.0`).
- **Technical Constraint:** `litellm==1.108.1` pins `filelock>=3.16.1,<4.0`, preventing an isolated lockfile upgrade without a broader `litellm` major/minor migration.
- **Verified Reachability:** Application code under `backend/app/` does **not** directly import or call `filelock` (verified via repository-wide search; `filelock` appears only as a transitive dependency in `backend/requirements.lock`).
- **Temporary Risk Acceptance & Mitigations (Local Research Use Only):**
  - Run the prototype exclusively on a **single-user, local, isolated workstation** (loopback interfaces `127.0.0.1` / `localhost`).
  - Do not share host temporary directories or local file-lock paths with untrusted local OS users.
  - Keep database and Keycloak instances isolated per evaluation environment (see [`docs/demo-isolation.md`](docs/demo-isolation.md)).
  - Track upstream `litellm` compatibility with `filelock>=4.3.0` for future releases.

### 2. `pytest==8.4.2` (Development/Test Dependency Only — Open)
- **Advisory:** 1 Moderate (`CVE-2025-71176` / `GHSA-6w46-j5rx-g56g`, Unix shared `/tmp` directory race; fixed in `pytest>=9.0.3`).
- **Technical Constraint:** `backend/pyproject.toml` pins `pytest>=8.3,<9.0`.
- **Risk Acceptance:** `pytest` is installed only in development/CI environments and is never part of runtime API execution.

### 3. Frontend Development Toolchain (`npm audit` — Open, Dev-Only)
- **Status:** `npm audit --omit=dev` reports **0 vulnerabilities** (`cross-spawn` updated to `7.1.2` in `frontend/package-lock.json`). Full `npm audit` reports **7 Moderate, 0 High, 0 Critical** advisories confined to development/test tooling.
- **Risk Acceptance:** Accepted for local academic builds and CI; production web hosting is out of scope for `v1.0.0`.

### 4. Static Analysis Notes (Bandit)
- Bandit 1.9.4 static analysis on the backend produced 14 alerts (1 High `B613` false positive on the documented bidirectional-character stripping regex in `backend/app/content/parsing.py`, 3 Medium, 10 Low; 0 confirmed exploitable vulnerabilities).

---

## Local Isolation & Operational Safeguards

When reproducing experiments locally:
1. Keep all services bound to `127.0.0.1` / `localhost`; do not port-forward PostgreSQL (`5432`), Keycloak (`8080`), FastAPI (`8000`), or Next.js (`3000`) to external networks.
2. Store API keys (`LLM_API_KEY`) and local credentials only in gitignored `.env` files — never commit secrets or paste them into logs, issues, or PRs.
3. Keep real instructor media, signed consent records, and copyrighted course PDFs outside the repository (`voice-data/`, `twin-data/`, `C:\twin\private\...`).
4. Do not send real student personal data to external cloud LLM APIs (such as Gemini) without prior institutional approval.

---

## Reporting a Vulnerability

If you discover a security vulnerability in this repository:
- Please open a **private GitHub Security Advisory** (if enabled on the repository) or contact the repository maintainers directly rather than posting exploit details in a public issue.
- Include reproduction steps, affected file paths, and potential impact. Because this is an academic research prototype, fixes are provided on a best-effort basis.
