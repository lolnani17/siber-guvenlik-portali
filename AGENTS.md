# Agent and architecture rules

## Architecture
- Keep the backend a modular monolith: one FastAPI application and one PostgreSQL database.
- Put domain behavior behind module services. Routers handle HTTP input/output; one module must not write another module's tables directly.
- Use SQLAlchemy 2 async sessions. Schema changes go through Alembic; never create tables during application startup.
- Keep configuration in environment variables. Commit placeholders only, never credentials, tokens, or API keys.
- Do not add Redis, Celery, MinIO, Keycloak, Kubernetes, frontend features, quiz behavior, RAG, or LLM calls without an approved milestone.
- Link local user profiles to the verified Keycloak subject. Never trust client-supplied user IDs or roles.

## Team responsibilities
- Developer A: RAG, LLM, AI, and the professor's digital twin.
- Developer B: backend, database, authentication, APIs, orchestration, and integration.
- Developer C: Next.js frontend and UI.

Do not modify another developer's modules without explicit coordination. Keep
cross-team integration behind documented HTTP or Python interfaces. Preserve the
modular-monolith architecture: RAG and LLM modules run inside the existing FastAPI
application unless a separate architecture is explicitly approved.

## Mandatory team handover workflow

### Before starting work
- Every Codex agent must read `AGENTS.md`, `handover.md`, and the contracts relevant
  to the task before development.
- Verify the repository root, active branch, and `git status`. If the requested
  branch is not active, stop before modifying files.
- Check the latest merged state of `main` and inspect the existing modules, tests,
  migrations, and contracts relevant to the task. Do not treat an unmerged report
  as merged project state.
- Confirm the task stays within the developer's responsibility. Coordinate first
  before editing another developer's modules or changing shared interfaces.

### Handover updates
- After completing work, update only the current developer's clearly designated
  section in `handover.md`. Append to the history; never delete, rewrite, or
  overwrite another developer's entries.
- Include the date and developer name/letter (Developer A/B/C), completed tasks, changed or added
  files, API endpoint changes, database migrations, tests and results, pending
  tasks, integration blockers, and changes affecting other developers.
- Include the handover update in the same Pull Request as its corresponding code.
  If the file has no clearly designated section for the current developer, coordinate
  the section structure before editing it.

### Git, Pull Requests, and merges
- Work on a feature branch. Never push directly to `main`.
- Never automatically commit, push, or merge. Do so only with explicit user approval.
- Before opening a Pull Request, run relevant tests; review the complete Git diff;
  check for secrets and credentials, unexpected file changes, and API contract
  compatibility.
- Before merging, review conflicts, compare against current `main`, verify migrations
  and shared interfaces, and coordinate breaking changes with affected developers.
- After a Pull Request is merged, developers must fetch and pull updated `main`
  before starting integration work.
- GitHub Pull Requests, `handover.md`, and documented API contracts are the shared
  coordination record. Codex agents do not communicate with each other automatically
  or in real time.
- Do not claim another developer's task is complete without verifying the relevant
  code, tests, or merged Pull Request.

### Integration contracts and verified state
- Developer A must follow `docs/contracts/tutor.md` when connecting RAG/LLM to the
  asynchronous `TutorProvider` interface. Keep retrieval restricted to the verified
  course scope provided by the backend.
- Developer C must use documented FastAPI HTTP contracts; the frontend must not
  connect directly to PostgreSQL or internal Python modules.
- Mock implementations must be explicitly identified. Never present mock output as
  real AI output, real student progress, or real analytics.
- When `handover.md` disagrees with current code or a current contract, verified code
  and contracts take precedence. Report the discrepancy and coordinate a handover
  correction; do not silently change another developer's entry.

## Changes and verification
- Do not change `docs/architecture.pdf`.
- Add or update tests for implemented behavior and run the relevant test suite before reporting completion.
- Explain new dependencies in the change summary. Do not commit secrets.
