# Release Notes — v1.0.0 (Academic Research Prototype)

**Date:** 2026-12-16  
**License:** GNU Affero General Public License v3.0 (`AGPL-3.0-only`)  
**Scope:** Local academic research prototype published for source-code transparency, citation (Zenodo / GitHub), and experimental reproducibility. **Not validated for public internet or production deployment.**

---

## Highlights

- **Modular Monolith Backend & Web Portal:** FastAPI + SQLAlchemy 2 async + Alembic + PostgreSQL (`pgvector`) + Next.js web interface.
- **Authentication & Authorization:** Keycloak 26.3.3 OIDC with Authorization Code + PKCE (`S256`), `RS256` JWT validation, realm roles (`student`, `teacher`, `admin`), and course-level resource isolation.
- **Course-Grounded Local RAG Tutor:** Local Ollama `qwen2.5:3b` + `bge-m3` (1024-d) hybrid retrieval restricted to verified `course_id` materials, with document/page citations and refusal on out-of-scope queries.
- **Source-Verified AI Practice Quiz (Gemini API):** Structured JSON schema output with 3000-token output budget (`LLM_MAX_OUTPUT_TOKENS=3000`), strict chunk and verbatim `evidence_quote` verification, `422 insufficient_course_material` when evidence is insufficient, `503 provider_rate_limited` + `Retry-After` handling on API quota limits, backend scoring, answer secrecy, and Progress tracking.
- **Assignments Workflow:** Instructor creation/publishing, student submission, and manual grading/approval.
- **Consent-Gated Local Digital Twin (Non-Real-Time):** Local `XTTS-v2` voice synthesis and `SadTalker` talking-head video generation executed sequentially on an 8 GB VRAM GPU, protected by fail-closed consent, `course_id`, and `teacher_user_id` checks.
- **Reproducible Public Benchmark Harness:** `backend/evals/nist_tr.jsonl` (based on public-domain NIST SP 800-12 Rev. 1) and `backend/scripts/run_eval.py`.

---

## Excluded from This Release

The following assets are intentionally excluded from the repository and release archives:
- Real instructor photographs, reference audio recordings, and synthesized `.wav` / `.mp4` digital twin media.
- Signed consent documents and local consent JSON records.
- Proprietary or copyrighted university course PDFs.
- Environment files (`.env`, `.env.demo`, `.env.e2e`), API keys, secrets, and database dumps.
- Pretrained model weights and checkpoints (`Ollama`, `XTTS-v2`, `SadTalker`, `GFPGAN`, `Piper`, `faster-whisper`).

---

## Known Security & Licensing Notes

- **Security Policy & Temporary Risk Acceptance:** See [`SECURITY.md`](../SECURITY.md). `filelock==3.32.7` (transitive via `litellm==1.108.1`), `pytest==8.4.2` (dev-only), and 7 dev-only moderate frontend `npm audit` items remain open under documented single-user local academic risk acceptance (`npm audit --omit=dev` = 0 vulnerabilities).
- **Licensing:** Source code is licensed under **GNU AGPL-3.0** (`LICENSE`) for compatibility with `PyMuPDF` (`1.28.2`). External models (`XTTS-v2` CPML 1.0.0, `Qwen2.5-3B` Qwen Research License, `SadTalker`/`GFPGAN` checkpoints) carry **non-commercial / research-only** restrictions — see [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md).
- **Citation:** See [`CITATION.cff`](../CITATION.cff).
