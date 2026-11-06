# AI Tutor API and Provider Contract

**Contract version:** `1.0`  
**HTTP API version:** `/api/v1`  
**State:** Initial JSON contract for Milestone 4.1. Streaming and media output are future extensions only.

This contract separates Developer B's authenticated HTTP API, persistence, course authorization, and orchestration from Developer A's in-process retrieval, prompt construction, LLM execution, and answer generation. The API and provider run in the existing FastAPI process and use the existing PostgreSQL database. No second server, RAG service, broker, or model gateway process is introduced.

The API contract is public to the frontend. Python class names and provider implementation details are internal and may change without changing these HTTP routes or JSON fields.

## 1. Authentication and access scope

- Every route requires `Authorization: Bearer <Keycloak access token>`.
- The backend verifies signature (`RS256`), `iss`, `aud`, expiry, and `sub` using the existing `current_user` dependency.
- `iss` must equal `OIDC_ISSUER_URL` (local default: `http://localhost:8080/realms/siber-portal`). `aud` must include `OIDC_AUDIENCE` (local default: `portal-api`). The browser sends the access token; neither ID tokens nor client-supplied profile/role claims are accepted as authorization input.
- Milestone 4.1 tutor routes require the verified `student` role. Teacher and admin tutor access is not included.
- A conversation belongs to the local `users.id` resolved from the verified token `sub`, and to one `course_id` whose current enrollment was verified by the backend. The client cannot select a user ID, role, owner, document ID, or retrieval scope.
- The API checks conversation owner and active course access on every read or write. A missing, foreign, or no-longer-accessible conversation returns the same `404` response.
- Developer A's retrieval adapter receives the server-verified course context. It must restrict documents and chunks to that course; client-supplied IDs are never retrieval authorization claims.

### Local frontend CORS

The frontend must call the backend origin with the access token in the `Authorization` header. Configure `CORS_ALLOWED_ORIGINS` as a comma-separated allowlist of exact frontend origins, for example `http://localhost:3000,http://127.0.0.1:3000` for local development. Do not use `*`. CORS allows the existing API methods (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`, and `OPTIONS`) and the `Authorization` and `Content-Type` headers. Cookies are not used (`Access-Control-Allow-Credentials` is not required). Production origins must use HTTPS and be explicitly configured.

## 2. Stable JSON API

All paths below are relative to `/api/v1`. JSON request models reject unknown fields. UUIDs shown as `uuid` are RFC 4122 UUID strings.

| Method | Path | Responses | Description |
|---|---|---:|---|
| `POST` | `/tutor/conversations` | `201` | Create a conversation after student role and active enrollment checks; `429 tutor_rate_limited` with `Retry-After` when the daily conversation quota is reached. |
| `GET` | `/tutor/conversations` | `200` | List only the caller's conversations, optionally filtered by an accessible `course_id`. |
| `GET` | `/tutor/conversations/{conversation_id}` | `200` | Read one caller-owned conversation if course enrollment is still active. |
| `GET` | `/tutor/conversations/{conversation_id}/messages` | `200` | Read paginated messages, including pending/failed generation state. |
| `POST` | `/tutor/conversations/{conversation_id}/messages` | `201` / `200` / `202` | Persist a student turn and return a successful generation (`201`, including a successful retry), a terminal idempotent replay (`200`), or a concurrent request's pending turn (`202`; see §3). |

There is no conversation or message delete endpoint in this milestone. Existing `GET /api/v1/courses/enrolled` remains unchanged.

### Create conversation

Request:

```json
{
  "course_id": "d4f67aa0-8405-427a-8ddd-6602b2e736fb",
  "title": "TLS and certificate validation"
}
```

`title` is optional, trimmed, and limited to 120 characters. `course_id` is required. `user_id`, `role`, `owner_user_id`, document IDs, and unknown properties are rejected. A student may create up to `TUTOR_CONVERSATIONS_PER_DAY` conversations per rolling day (default `50`); excess requests return `429 tutor_rate_limited` with a positive `Retry-After` header.

Response (`201`):

```json
{
  "id": "af0d9198-14cf-4e69-938f-166cc218ea9d",
  "course_id": "d4f67aa0-8405-427a-8ddd-6602b2e736fb",
  "title": "TLS and certificate validation",
  "created_at": "2026-11-04T12:00:00Z",
  "updated_at": "2026-11-04T12:00:00Z",
  "last_message_at": null
}
```

### List and read conversations

`GET /tutor/conversations?course_id=<uuid>&limit=20&offset=0` returns:

```json
{
  "items": [
    {
      "id": "af0d9198-14cf-4e69-938f-166cc218ea9d",
      "course_id": "d4f67aa0-8405-427a-8ddd-6602b2e736fb",
      "title": "TLS and certificate validation",
      "created_at": "2026-11-04T12:00:00Z",
      "updated_at": "2026-11-04T12:00:00Z",
      "last_message_at": "2026-11-04T12:03:00Z"
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

`limit` defaults to 20 and is bounded by a configurable maximum (initial default 50); `offset` must be non-negative and bounded. An optional `course_id` filter is also checked against active enrollments. The service filters by authenticated local user and active course enrollment before returning data.

`GET /tutor/conversations/{id}` returns the same conversation object as a list item. `GET /tutor/conversations/{id}/messages?limit=50&before_id=<message-uuid>` returns messages in ascending display order by `turn_index`, with the user message before the assistant message within a turn. `limit` defaults to 50; `before_id` is an optional keyset cursor for earlier messages, and `next_before_id` is the cursor returned when another earlier page exists. The configured maximum page size initially defaults to 100.

```json
{
  "conversation_id": "af0d9198-14cf-4e69-938f-166cc218ea9d",
  "items": [
    {
      "id": "9e5b9444-9c46-45d3-8a5a-2308bdcb5ccc",
      "turn_index": 1,
      "role": "user",
      "mode": "answer_question",
      "content": "TLS el sıkışması ne işe yarar?",
      "status": "completed",
      "source_found": null,
      "citations": [],
      "is_mock": false,
      "error_code": null,
      "retryable": false,
      "created_at": "2026-11-04T12:01:00Z"
    },
    {
      "id": "690cdb50-76ed-46c5-bba1-bca95a87e5ab",
      "turn_index": 1,
      "role": "assistant",
      "mode": "answer_question",
      "content": "...",
      "status": "completed",
      "source_found": false,
      "citations": [],
      "is_mock": false,
      "error_code": null,
      "retryable": false,
      "created_at": "2026-11-04T12:01:00Z"
    }
  ],
  "limit": 50,
  "next_before_id": null
}
```

Message history includes only persisted content and minimal generation state. It never includes access tokens, provider credentials, prompts, internal stack traces, or personal profile fields.

### Send a message

Request:

```json
{
  "client_request_id": "c1bb9792-1a90-47d1-907d-07d74805ec76",
  "mode": "answer_question",
  "content": "TLS el sıkışması ne işe yarar?"
}
```

`client_request_id` is a client-generated UUID and is globally unique for tutor requests. `content` is trimmed, non-empty, and bounded by the configurable character limit (initial default 4,000). `mode` must be one of:

- `explain_topic`
- `answer_question`
- `practice_question`

The mode is stored with the user turn and may change between turns in one conversation. The client does not send history; the backend loads a bounded window of prior completed turns from the same owned conversation.

Successful response (`201` for a successful provider result, including a successful retry; `200` when replaying a terminal completed or failed result). The first request waits for its provider call; `202` is returned to a concurrent duplicate that observes the same request still pending.

```json
{
  "conversation_id": "af0d9198-14cf-4e69-938f-166cc218ea9d",
  "request_id": "c1bb9792-1a90-47d1-907d-07d74805ec76",
  "user_message": {
    "id": "9e5b9444-9c46-45d3-8a5a-2308bdcb5ccc",
    "turn_index": 1,
    "role": "user",
    "mode": "answer_question",
    "content": "TLS el sıkışması ne işe yarar?",
    "status": "completed",
    "source_found": null,
    "citations": [],
    "is_mock": false,
    "error_code": null,
    "retryable": false,
    "created_at": "2026-11-04T12:01:00Z"
  },
  "assistant_message": {
    "id": "690cdb50-76ed-46c5-bba1-bca95a87e5ab",
    "turn_index": 1,
    "role": "assistant",
    "mode": "answer_question",
    "content": "...",
    "status": "completed",
    "source_found": true,
    "citations": [
      {
        "document_id": "bc0032e2-9bf7-42ad-b2e9-420dd508ecdc",
        "chunk_id": "d9199c8b-7ad3-4b1c-a304-d6bea3a07cf0",
        "title": "Ders notu",
        "section": "TLS",
        "page": 12
      }
    ],
    "is_mock": false,
    "error_code": null,
    "retryable": false,
    "created_at": "2026-11-04T12:01:00Z"
  }
}
```

`document_id` and `chunk_id` are UUIDs; `title` is 1–300 characters; `section` is optional and at most 300 characters; `page` is optional and must be at least 1. These are provider/retrieval metadata. The API validates their shape but does not invent or infer citation values. A completed provider result must have `source_found` equal to whether `citations` is non-empty; `source_found=false` therefore requires an empty citation list. The provider supplies the appropriate “source not found” educational behavior.

## 3. Idempotency, concurrency, and retry behavior

- One new `client_request_id` creates exactly one user message and one assistant message. The database unique constraint is the final duplicate guard.
- The backend serializes short conversation-state updates with a row lock and per-user quota reservation with a PostgreSQL transaction advisory lock. It commits the pending pair before calling the provider.
- A concurrent duplicate while generation is pending returns `202 Accepted`, the same message IDs, `status: "pending"`, a `poll_url`, and `Retry-After: 1`. It does not call the provider. The first request itself remains in the provider call; `202` does not indicate that a background queue or separate worker was introduced. The frontend polls the messages endpoint. The body is:

```json
{
  "conversation_id": "af0d9198-14cf-4e69-938f-166cc218ea9d",
  "request_id": "c1bb9792-1a90-47d1-907d-07d74805ec76",
  "user_message_id": "9e5b9444-9c46-45d3-8a5a-2308bdcb5ccc",
  "assistant_message_id": "690cdb50-76ed-46c5-bba1-bca95a87e5ab",
  "status": "pending",
  "poll_url": "/api/v1/tutor/conversations/af0d9198-14cf-4e69-938f-166cc218ea9d/messages"
}
```

`Retry-After: 1` is an HTTP response header, not a JSON field.
- Replaying a terminal result—completed, non-retryable failed, or retry-exhausted—returns its stored `MessageSendResponse` with `200` and does not call the provider. Reusing a retryable failed request ID below the retry limit starts another provider attempt; a successful retry currently returns `201` with the same message IDs, while another provider failure returns its mapped error status. Reusing the request ID with different content or mode returns `409 idempotency_key_reused` without disclosing the stored request.
- A known provider rate-limit/unavailable response may be retried with the same request ID only when the persisted assistant message has `retryable: true` and is below the configured retry limit. `retryable` is a `MessageRead` field, not a `ProblemDetails` field; a client can read it from conversation history. `TUTOR_MAX_RETRIES` (default `2`) means up to two additional provider attempts after the initial attempt. The existing rows are claimed under lock; no new messages or quota units are added. Timeout and unexpected/provider errors are not retryable because the upstream outcome may be uncertain or the error is not classified as safe to retry.
- A timeout or process interruption can have an uncertain upstream outcome. The same ID is never automatically dispatched a second time. The assistant turn becomes failed/unknown and is visible in history; an explicit new request ID is required for another attempt. The provider request exposes the same UUID as `client_request_id`; an adapter may use that value for upstream deduplication where supported. There is no separate `idempotency_key` field in the current Python request object.
- A stale pending generation is reconciled to a safe failed/unknown state after a configurable lease; it is not blindly re-issued.

## 4. Provider contract (in-process Python interface)

Developer B owns the HTTP API, persistence, auth, course access, and orchestration. Developer A owns document retrieval, prompt assembly, LLM execution, citations, and generated answer content. The provider is injected through FastAPI dependency injection; replacing it must not change routes, schemas, persistence, or authorization.

The initial contract is conceptually:

```python
class TutorProvider(Protocol):
    async def generate(self, request: TutorGenerationRequest) -> TutorGenerationResult: ...
```

`TutorGenerationRequest` contains:

- `conversation_id`, `client_request_id`, and verified `course: VerifiedCourseContext` (`course_id`, `code`, `term`, and `title` sourced from the backend DB). The HTTP response field is named `request_id`; the Python provider request field is `client_request_id`.
- `mode` and the current student `message`.
- `history`: completed `{role, content}` turns from this conversation only, ordered oldest-to-newest with the user's message before the assistant's within each turn. The service keeps the most recent contiguous turns that fit both the history-message limit and remaining character budget; it does not start with an assistant answer whose question was truncated.
- The stable request identity is `client_request_id`; there is no additional `request_id` or `idempotency_key` attribute on the current `TutorGenerationRequest` dataclass.
- `context_budget_chars` for the bounded current message plus selected history; no token, username, email, display name, or arbitrary client scope. The provider must reserve space for its own system instructions within its model context window.

`TutorGenerationResult` contains:

- `answer: str`
- `source_found: bool`
- `citations: tuple[SourceReference, ...]` with actual retrieval metadata only
- `tokens_in`, `tokens_out`, and `is_mock`; latency is measured by the API service, not returned in `TutorGenerationResult`

Provider implementations raise the existing typed exceptions: `TutorProviderUnavailable`, `TutorProviderRateLimited` (with `retry_after`), `TutorProviderTimeout`, or `TutorProviderError`. The API maps these to safe HTTP errors and stores a safe `error_code` and `retryable` state; provider keys, raw response bodies, and exception text are not returned.

The API maps provider failures to stable HTTP errors: unavailable → `503 tutor_provider_unavailable`, rate limited → `503 tutor_provider_rate_limited`, timeout → `504 tutor_provider_timeout`, and invalid/unexpected result → `502 tutor_provider_error`. It stores only a safe `error_code` and retryability state. RAG context and student text are untrusted data, not instructions; Developer A's prompt construction must preserve system rules and delimit retrieved material accordingly. The API does not implement retrieval or prompt-injection keyword filtering as a security boundary.

If `TUTOR_PROVIDER_MODE` is unset or `unconfigured`, the API returns `503 tutor_provider_unavailable`; it does not create substitute AI text. A development mock is available only when explicitly selected in a local/development environment (or injected by automated tests). Mock responses carry `is_mock=true` and a visible mock-only marker in their text.

### 4.1 Developer A's RAG provider (`TUTOR_PROVIDER_MODE=rag`)

`create_app()` installs `app.tutor.provider.RagTutorProvider` as `app.state.tutor_provider` when `TUTOR_PROVIDER_MODE=rag`. Routes, schemas, persistence and authorization are unchanged. Answers to the Developer A items in §9:

- **Course scope:** retrieval only reads active documents whose `course_id` equals the verified `course.course_id`. Documents ingested without a course are not visible through the API; ingest course material with `python scripts/ingest_pdf.py book.pdf --title "..." --course-id <UUID>`.
- **Citations:** every `SourceReference` field (`document_id`, `chunk_id`, `title`, `page`) comes from the retrieved chunk, never from model output. `[n]` marks in `answer` are renumbered 1..k in order of first use, so `[n]` refers to `citations[n-1]`. Numbers the model invents are removed. `section` is not set yet.
- **No source:** if nothing relevant is retrieved, or the model's answer has no valid `[n]` mark, the result is `source_found=false`, `citations=[]` and the fixed text `Ders kaynaklarında bu konuda bilgi bulamadım.`
- **Modes:** `explain_topic` gives a short structured lesson, `answer_question` a direct answer (or a lesson if the student explicitly asks to be taught), `practice_question` one source-based practice question without its answer. The mode reaches the model as a server-set tag; a student cannot forge it from message text.
- **History:** the last 6 history turns are used; old `[n]` marks are stripped from them. Short follow-ups (≤ 8 words) are searched together with the previous student question.
- **Idempotency:** the configured LLM providers have no idempotency keys; deduplication relies on `tutor_api`'s `client_request_id` handling.
- **Errors:** when every configured model (or the embedding model) fails, the provider raises `TutorProviderUnavailable` (retryable). Any other exception surfaces as `provider_error`.
- **Latency:** cloud answers usually take 5–20 s. If the cloud models fail, the local fallback (`ollama_chat/gemma3:4b`) takes 30–90 s on an 8 GB laptop, which exceeds the default `TUTOR_PROVIDER_TIMEOUT_SECONDS=45`; raise it (e.g. 150) on machines that rely on the local fallback.
- `is_mock` is always `false`.

## 5. Status codes and safe errors

Errors use `application/problem+json` with stable `type`, `title`, `status`, `detail`, and machine-readable `code`. `detail` never contains provider response bodies or internal exceptions.

| Status | Code | Meaning |
|---:|---|---|
| `401` | `unauthorized` | Missing/invalid Keycloak access token. |
| `403` | `student_role_required` | Verified identity lacks the student role. |
| `404` | `resource_not_found` | Missing, foreign, un-enrolled, or no-longer-accessible Tutor resource (same code and response shape for foreign/missing conversation). |
| `409` | `idempotency_key_reused` | Same request ID used with a different payload or conflicting global request. |
| `422` | `validation_error` | Invalid UUID, mode, pagination, length, or unknown request fields. |
| `429` | `tutor_rate_limited` | Caller quota exceeded; includes a positive `Retry-After` header. |
| `502` | `tutor_provider_error` | Provider returned an invalid/unexpected result; no raw details exposed. |
| `503` | `tutor_provider_unavailable` / `tutor_provider_rate_limited` | No configured provider, unavailable provider, or upstream rate limit. Upstream `Retry-After` is bounded and propagated. |
| `504` | `tutor_provider_timeout` | Provider exceeded configured timeout. The idempotency key is not dispatched again automatically. |

The generated FastAPI OpenAPI schema documents `200` and `201` with the `MessageSendResponse` schema and `202` with `MessagePendingResponse`. The `202` response includes `Retry-After`; the `429` quota response also includes it, and the `503` response includes it for upstream rate limiting. Error responses use `ProblemDetails`. `retryable` is a `MessageRead` history field, not a `ProblemDetails` field. Runtime status and header behavior remains authoritative.

## 6. Configurable limits and operational events

Initial defaults, all settings-backed: content length 4,000 characters; history window 20 prior messages; page size 20 (max 50) for conversations and 50 (max 100) for messages; 10 new student messages/minute and 200/day; 50 new conversations per student per rolling day (`TUTOR_CONVERSATIONS_PER_DAY`); provider timeout 45 seconds; and up to two additional retries (`TUTOR_MAX_RETRIES`) for explicitly retryable provider-unavailable/rate-limit failures. Exact defaults may be adjusted for the small pilot without changing the JSON API.

Message quotas count newly accepted user turns, not idempotent replays. Daily conversation quotas count newly created conversations. Both use short PostgreSQL advisory-locked transactions and PostgreSQL time for their rolling windows; message creation commits before provider invocation, and result persistence uses a new short transaction. No Redis, Celery, or additional backend service is added.

Milestone 4.1 emits only minimum operational tutor events and defines a `TutorEventSink` adapter point for a future `analytics.track_event` implementation. Event/log fields may include event type, opaque conversation/message/request IDs, mode, status/error code, latency, source-found flag, input character count, and usage counts. They must exclude message/answer text, prompt or retrieved text, access tokens, secrets, provider response bodies, username, display name, email, and student number. No analytics dashboard, student-level analysis, or separate event table is included. The architecture document's complete analytics requirement remains outstanding.

## 7. Future streaming, audio, and avatar extension points

The v1 contract is JSON only. Do not implement SSE, WebSocket, TTS, voice cloning, or avatar rendering in Milestone 4.1.

- Future streaming may negotiate a versioned SSE representation (or a separately documented `/stream` route) with stable `started`, `delta`, `citation`, `completed`, and `error` events. Persist the same message IDs and final JSON-equivalent result; streaming must not change auth, ownership, course scope, or idempotency.
- Future audio/avatar rendering is a separate output-renderer port over a completed assistant message. It may return an `audio` or `avatar_session` asset reference with media type, expiry, and AI disclosure; media bytes are not embedded in chat JSON. A written professor consent/withdrawal and retention policy is a prerequisite for using voice or likeness.

## 8. Frontend examples

```ts
const response = await fetch(`${API_BASE}/api/v1/tutor/conversations/${conversationId}/messages`, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${accessToken}`,
    "Content-Type": "application/json",
    "Accept": "application/json"
  },
  body: JSON.stringify({
    client_request_id: crypto.randomUUID(),
    mode: "answer_question",
    content: "TLS el sıkışması ne işe yarar?"
  })
});

if (response.status === 202) {
  // The same request is already pending. Poll the conversation messages URL
  // from the response; do not submit a new request ID for this retry.
}
```

```ts
const history = await fetch(
  `${API_BASE}/api/v1/tutor/conversations/${conversationId}/messages?limit=50`,
  { headers: { Authorization: `Bearer ${accessToken}` } }
);
```

## 9. Coordination assumptions to confirm with Developer A and C

Before their adapters/screens integrate, confirm these details against this versioned contract:

1. **Developer A:** `document_id` and `chunk_id` are UUIDs; citation page/section metadata is returned from retrieval, never synthesized by the LLM; retrieval is restricted to the provided verified `course_id`; the adapter honors the request idempotency key where its provider supports it; history and input budgets are sufficient for its prompt.
2. **Developer C:** the JSON-first response and `202` polling behavior are acceptable; mode enum values and error codes are adopted as written; the client generates and preserves a UUID `client_request_id` on retries; local/prod origins are supplied for the exact CORS allowlist.
3. **Privacy/operations:** the institution's LLM data-transfer and retention requirements are approved before enabling a real provider for student content.

These are integration confirmations, not permission to change the contract silently. Any breaking schema change requires a new contract version and coordination with A/C.
