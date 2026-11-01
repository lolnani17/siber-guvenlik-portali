# Agent and architecture rules

## Architecture
- Keep the backend a modular monolith: one FastAPI application and one PostgreSQL database.
- Put domain behavior behind module services. Routers handle HTTP input/output; one module must not write another module's tables directly.
- Use SQLAlchemy 2 async sessions. Schema changes go through Alembic; never create tables during application startup.
- Keep configuration in environment variables. Commit placeholders only, never credentials, tokens, or API keys.
- Do not add Redis, Celery, MinIO, Keycloak, Kubernetes, frontend features, quiz behavior, RAG, or LLM calls without an approved milestone.
- Keep user records independent of any authentication provider until that decision is made.

## Team responsibilities
- Developer A: AI, RAG, embeddings, and the LLM gateway (later milestone).
- Developer B: backend, database, authentication, quiz, analytics, and infrastructure.
- Developer C: frontend, UI, and testing.

## Changes and verification
- Do not change `docs/architecture.pdf`.
- Add or update tests for implemented behavior and run the relevant test suite before reporting completion.
- Explain new dependencies in the change summary. Do not commit secrets.
