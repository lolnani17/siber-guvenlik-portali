# Third-Party Notices

This repository (`siber-guvenlik-portali`) is licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0-only)** — see [`LICENSE`](LICENSE).

This project relies on third-party software packages, external AI model weights (not distributed in this repository), and public benchmark documents. Each component retains its own license and terms of use. Full legal analysis and compatibility notes are documented in [`third_party_license_audit.md`](third_party_license_audit.md).

---

## 1. Software Dependencies (Code & Infrastructure)

These packages are installed from public registries (`PyPI`, `npm`) or container registries and are **not** vendored in source form inside this repository.

| Component | Locked / Target Version | License | Upstream / License Reference | Notes |
| --- | --- | --- | --- | --- |
| **PyMuPDF (`pymupdf`)** | `1.28.2` | **GNU AGPL-3.0** (or commercial Artifex license) | https://github.com/pymupdf/PyMuPDF/blob/main/COPYING | Directly imported by `backend/app/content/parsing.py`; drives this project's `AGPL-3.0-only` license choice. |
| **FastAPI** | `0.136.0` | MIT | https://github.com/fastapi/fastapi/blob/master/LICENSE | Backend HTTP framework. |
| **LiteLLM** | `1.108.1` | MIT | https://github.com/BerriAI/litellm/blob/main/LICENSE | LLM gateway (`backend/app/llm/gateway.py`). |
| **Next.js** | `16.3.1` | MIT | https://github.com/vercel/next.js/blob/canary/license.md | Frontend web application framework. |
| **Keycloak** | `26.3.3` (`quay.io/keycloak/keycloak:26.3.3`) | Apache-2.0 | https://github.com/keycloak/keycloak/blob/main/LICENSE.txt | OIDC identity provider container image. |
| **PostgreSQL** | `16` (`pgvector/pgvector:pg16`) | PostgreSQL License | https://www.postgresql.org/about/licence/ | Relational database engine. |
| **pgvector** | `0.4.2` (Python) / `pg16` image | PostgreSQL License | https://github.com/pgvector/pgvector/blob/master/LICENSE | Vector similarity search extension. |
| **faster-whisper** *(optional `[voice]`)* | `>=1.1,<2.0` | MIT | https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE | Local speech-to-text runtime. |
| **piper-tts** *(optional `[voice]`)* | `>=1.3,<2.0` | MIT | https://github.com/rhasspy/piper/blob/master/LICENSE.md | Local text-to-speech runtime; individual voice checkpoints carry their own licenses. |

---

## 2. External AI Models & Checkpoints (Not Distributed in This Repository)

No model weights, checkpoints, or binary archives are committed to this repository or included in source releases. Users who download and run these models locally must comply with each model's own license — **several models below are strictly non-commercial / research-only**:

| Model / System | Role in Prototype | Model License | Official Reference | Commercial Use |
| --- | --- | --- | --- | --- |
| **XTTS-v2** (`coqui/XTTS-v2`) | Local instructor voice cloning worker | **Coqui Public Model License 1.0.0 (CPML)** | https://coqui.ai/cpml | **No** (non-commercial only unless separately licensed) |
| **Qwen2.5-3B** (`qwen2.5:3b` via Ollama) | Local RAG Tutor LLM | **Qwen Research License** | https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE | **No** (research / non-commercial only; larger Qwen2.5 sizes use Apache-2.0) |
| **BGE-M3** (`BAAI/bge-m3` via Ollama) | Local multilingual embeddings (1024-d) | MIT | https://huggingface.co/BAAI/bge-m3 | Yes (MIT) |
| **SadTalker** + **GFPGAN** + **facexlib** | Local talking-head digital twin worker | Code: Apache-2.0 / BSD-3-Clause; Pretrained weights: **dataset-derived non-commercial / research restrictions** | https://github.com/OpenTalker/SadTalker/blob/main/LICENSE, https://github.com/TencentARC/GFPGAN/blob/master/LICENSE | **No** for pretrained checkpoints |
| **Piper Voice Models** *(optional)* | Generic local TTS voices | Model-specific (typically MIT / CC / public domain per voice card) | https://huggingface.co/rhasspy/piper-voices | Depends on selected voice |
| **Gemini API** *(external cloud API)* | Practice quiz generation (`LLM_QUIZ_MODEL`) | Google Gemini API Terms of Service | https://ai.google.dev/gemini-api/terms | Governed by Google API ToS & quota tier |

---

## 3. Public Benchmark Documents

| Resource | Usage | Status / License | Reference |
| --- | --- | --- | --- |
| **NIST SP 800-12 Rev. 1** (*An Introduction to Information Security*) | Public benchmark source for `backend/evals/nist_tr.jsonl` | U.S. Federal Government work (public domain under 17 U.S.C. § 105; attribution recommended) | https://csrc.nist.gov/pubs/sp/800/12/r1/final |

---

## 4. Private & Excluded Materials

The following materials are **never** included in this public repository or in any release archive:

- Real instructor photographs, reference voice recordings, and generated `.wav`/`.mp4` digital twin media.
- Signed consent records and local consent JSON files (`voice-data/`, `twin-data/`, `C:\twin\private\...`).
- Proprietary or copyrighted university course PDFs and instructor slide decks.
- `.env`, `.env.demo`, `.env.e2e`, API keys, client secrets, and database dumps.
- Pretrained model weights and checkpoints (`backend/models/`).
