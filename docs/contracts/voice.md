# Voice API Contract — DRAFT v0.1

> **DRAFT - NOT APPROVED — Requires Developer A/B/C review.**
>
> This draft records the implementation found on PR #31 (`de707ae`) and PR #33
> (`1e3e266`). Neither PR is part of `origin/main` at the base used to prepare this
> draft. It describes observed behavior; proposed requirements and undecided items
> are labeled separately. It does not authorize runtime/API changes.

## 1. Scope and architecture

The voice routes are an optional module inside the existing FastAPI application.
They use the existing Keycloak-authenticated user and Tutor service; they do not add
a backend service, database, migration, or separate Tutor implementation. The browser
uses the same-origin Next.js `/api` proxy. Voice is disabled by default when the
providers are not configured. The current Piper output is a generic Turkish
synthetic voice, not the professor's voice.

This draft covers only:

- `GET /api/v1/voice/config`
- `POST /api/v1/voice/transcribe`
- `GET /api/v1/voice/messages/{message_id}/speech`

`message_id` is a UUID path value. The endpoints do not change the Tutor JSON
contract in `docs/contracts/tutor.md`.

## 2. Common observed behavior

### Authentication and authorization

- **Observed:** all three routes depend on the FastAPI `current_user` dependency,
  which verifies the bearer access token. The frontend sends it as
  `Authorization: Bearer <access token>`.
- **Observed:** the route body requires the verified `student` role and otherwise
  raises HTTP `403`. The frontend does not treat its UI visibility as authorization.
- **Observed:** `GET /speech` resolves a completed assistant message through the
  Tutor service using the authenticated local user. The service checks conversation
  ownership and current course enrollment; a missing, foreign, inaccessible, or
  non-completed answer is returned as `404`.
- **Observed caveat:** `/transcribe` and `/speech` resolve optional-provider
  dependencies before their route bodies execute `_student()`. If the relevant
  provider is unconfigured, `503` can therefore take precedence over the route's
  `403` role check. The desired precedence is **UNDECIDED** and needs a backend
  review; a disabled feature must not weaken authorization.
- Transcription is not attached to a course or message. The transcript is returned
  to the student; the frontend may let the student edit it, or send it immediately
  through the normal Tutor API when voice-chat mode is enabled.

### Error representation

**Observed:** voice errors use FastAPI's normal error response, generally
`application/json` with `{"detail": ...}`. They do not use Tutor's
`application/problem+json` envelope or stable Tutor `code` values. The `detail`
value can be a string or, for request/path validation, a validation-error array.
No additional error fields are part of this draft.

**UNDECIDED:** whether voice errors need a stable machine-readable error schema.
Do not silently map them into Tutor error codes; A/B/C must agree before changing
the API.

## 3. Endpoint contracts — observed implementation

### 3.1 `GET /api/v1/voice/config`

| Property | Observed behavior |
|---|---|
| Authentication | Keycloak bearer access token required. |
| Role | Student required; non-student receives `403`. |
| Course/message ownership | Not applicable; this is a feature-capability response. |
| Request body / Content-Type | No request body. |
| Success | `200 OK`, `application/json`. |
| Response schema | `speech_input: boolean`, `speech_output: boolean`, `voice_label: string \| null`. |
| Error statuses | `401` for missing/invalid identity; `403` for a verified non-student. Other behavior is **UNDECIDED**. |
| Rate limit | No limiter is called by this route. |
| `Retry-After` | Not emitted by this route. |
| Timeout | No route-level timeout is configured. |
| Cache | No explicit cache header is set; cache policy is **UNDECIDED**. |

Example response, matching the Python route:

```json
{
  "speech_input": true,
  "speech_output": true,
  "voice_label": "Genel Türkçe yapay ses (Hoca'nın sesi değildir)"
}
```

If a provider is absent, its corresponding capability is `false`; `voice_label` is
`null` when TTS is absent. This endpoint itself does not return `503` merely because
one or both capabilities are off.

**Frontend behavior:** `voiceConfig()` reads the JSON and hides voice controls on any
error by returning both capabilities as off. It currently also swallows `401` rather
than notifying the session handler.

**Relevant tests:** PR #31 `backend/tests/test_voice.py::test_config_tells_the_ui_whose_voice_it_is`;
PR #33 `frontend/lib/voice.test.ts` tests the success shape, hiding on `403`/`503`,
and network failure. The `503` case is a frontend defensive test; the config route
does not currently produce that status for an unconfigured provider.

### 3.2 `POST /api/v1/voice/transcribe`

| Property | Observed behavior |
|---|---|
| Authentication | Keycloak bearer access token required. |
| Role | Student required when the route body is reached. |
| Course/message ownership | Not applicable; no course or message ID is accepted. The route returns a transcript and does not attach it to a user record. |
| Request Content-Type | Raw request body with a media type beginning `audio/`; no multipart envelope. The implementation does not enforce a specific audio subtype. |
| Request body | Audio bytes. Empty or undecodable audio is rejected by the STT adapter. |
| Size/duration | Maximum upload is `5,000,000` bytes; Whisper duration limit is `60` seconds. The browser stops at 60 seconds. |
| Success | `200 OK`, `application/json`, `{"text": string}`. |
| Error statuses | `401` authentication; `403` non-student when provider dependency succeeds; `413` body exceeds the byte limit; `415` Content-Type does not begin `audio/`; `422` adapter rejects empty, undecodable, or over-duration audio; `429` rate limit; `503` STT is unconfigured or unavailable. |
| Error precedence | If STT is unconfigured, its dependency can raise `503` before the route's role, quota, and Content-Type checks. Exact precedence is **UNDECIDED**. |
| Rate limit | Shared per-student voice limit: `20` accepted requests per rolling 60-second window across transcription and speech. The limiter is in process memory and resets on restart; multi-worker/global semantics are **UNDECIDED**. |
| `Retry-After` | A `429` includes a positive integer seconds value. No other transcribe response currently adds this header. |
| Timeout | No explicit request/model timeout or timeout status mapping is configured. Model work is serialized by an adapter lock. |
| Cache | No explicit response cache header is set. Browser fetch does not specify `cache: "no-store"`. A cache requirement is **UNDECIDED** for this JSON response; audio privacy requirements are in §5. |
| Idempotency/retry | There is no request ID or idempotency key. The frontend has no automatic retry; a new recording/transcribe call can perform the computation again. The Tutor request created from the transcript uses the existing Tutor `client_request_id` behavior. |

The frontend sends the `Blob` as the raw body and sets Content-Type to the recorder's
MIME type, falling back to `audio/webm`. When voice-chat mode is off, the student can
review/edit the transcript; when on, it is sent to Tutor immediately.

**Relevant tests:** PR #31 `test_transcribe_accepts_raw_audio`,
`test_transcribe_rejects_non_audio_and_oversized_uploads`,
`test_undecodable_audio_is_a_422`, `test_teachers_cannot_use_student_voice_routes`,
`test_unconfigured_voice_is_503`, `test_limiter_counts_per_student_and_frees_up_after_a_minute`,
and `test_voice_routes_answer_429_with_retry_after_over_the_limit`;
PR #33 `frontend/lib/voice.test.ts` checks raw-body/token forwarding and `401`
classification. These tests use fake providers; they do not prove real microphone,
Whisper, or Piper behavior.

### 3.3 `GET /api/v1/voice/messages/{message_id}/speech`

| Property | Observed behavior |
|---|---|
| Authentication | Keycloak bearer access token required. |
| Role | Student required when the route body is reached. |
| Ownership | Only a completed assistant message with non-empty content in the caller's owned conversation and currently accessible/enrolled course may be read. Missing, foreign, inaccessible, user, pending, or failed messages are intentionally indistinguishable as `404`. |
| Request body / Content-Type | No request body. `message_id` is a UUID path parameter. |
| Success | `200 OK`; binary response. Current Piper adapter returns `audio/wav` (WAV bytes); the route uses the adapter-provided media type. |
| Error statuses | `401` authentication; `403` non-student when provider dependency succeeds; `404` unavailable answer; `422` invalid UUID path; `429` rate limit; `503` TTS is unconfigured or unavailable. |
| Error precedence | If TTS is unconfigured, the dependency can raise `503` before the route's role, quota, and ownership checks. Exact precedence is **UNDECIDED**. |
| Rate limit | Same shared in-process per-student 20-per-minute limiter as transcription. |
| `Retry-After` | A `429` includes a positive integer seconds value. No `Retry-After` is currently added to `503`. |
| Timeout | No explicit TTS/model timeout is configured. The DB transaction is committed before synthesis so the DB connection is released while the provider runs. |
| Cache | **Current backend behavior:** `Cache-Control: private, max-age=3600`. **Current frontend behavior:** authenticated fetch uses the browser default cache mode and retains a Blob URL for replay while mounted. This differs from the proposed no-store requirement in §5. |
| Retry | The frontend does not automatically retry. A later click issues another GET and can run synthesis again. `Retry-After` is not currently read by the frontend. |

**Frontend playback:** it fetches the Blob, creates an object URL, and plays it in an
audio element. It attempts to revoke the URL on component unmount. A response that
arrives after unmount may create a URL after that cleanup has already run; cleanup
behavior needs a component test and fix.

**Relevant tests:** PR #31 `test_speech_reads_only_the_callers_own_completed_answer`,
`test_teachers_cannot_use_student_voice_routes`, `test_unconfigured_voice_is_503`,
and the voice rate-limit tests; PR #33 `frontend/lib/voice.test.ts` checks that a
`503` rejects as `ApiError`. The frontend test does not exercise playback lifecycle,
browser cache, or cross-account cache behavior.

## 4. Frontend/backend compatibility and current mismatches

| Area | PR #31 backend | PR #33 frontend | Status |
|---|---|---|---|
| Config | Student-authenticated JSON booleans and nullable label. | Uses those fields; hides controls on any fetch error. | Compatible shape; `401` is swallowed. |
| Upload | Raw `audio/*` bytes, maximum 5,000,000 bytes. | Sends raw `Blob`, recorder MIME type or `audio/webm`; no client-side size check. | Compatible; oversized upload becomes generic UI error. |
| Transcription result | `200 application/json` with `text`. | Reads `text`, then edits draft or sends through Tutor voice-chat mode. | Compatible. |
| Speech result | Binary response; current Piper is `audio/wav`. | Reads Blob and plays via object URL. | Compatible. |
| Authentication | Bearer token verified server side; student role enforced in route. | Forwards token in Authorization header. | Header matches; voice 401 does not call shared session-expiration handling. |
| `413` | Oversize body returns `413`. | Any non-401 becomes `voice_error`; UI reports generic transcription failure. | No specific user message or client size guard. |
| `415` / `422` | Wrong media type is `415`; rejected audio is `422`. | Both collapse into `voice_error`. | Status distinction is lost; API must not be silently rewritten to 422. |
| `429` | `Retry-After` seconds; shared voice quota. | Does not read the header or show a countdown; user sees generic error. | Concrete behavior mismatch. |
| `503` | Provider disabled/unavailable. | Controls usually hidden when config says off; request-time `503` becomes generic error. | No fabricated Tutor answer; message is not specific. |
| Cancellation/logout | Backend has no cancellation endpoint. | Stop means stop-and-transcribe; unmount cleanup stops tracks but may trigger `onstop` upload. | Security/lifecycle mismatch; fix before enabling. |
| Ownership | Speech endpoint checks message, conversation owner and course access. | Sends only server-issued message ID. | Compatible; authorization remains backend-owned. |
| Cache | TTS is explicitly cacheable for one hour (`private, max-age=3600`). | Fetch has default browser cache mode. | Conflicts with proposed private-audio `no-store` requirement. |
| Tutor flow | Voice routes do not alter Tutor APIs. | Existing Tutor `send()` creates/reuses request identity and renders normal text/citations; audio is additional. | Compatible with Tutor v1; voice itself has no idempotency key. |

The frontend's `MediaRecorder` setup is not feature-guarded. If the API exists but
`MediaRecorder` is unsupported or construction/start throws, the error is outside the
`getUserMedia` catch and the acquired stream may not be stopped. The microphone prompt
is user-triggered, and `Permissions-Policy: microphone=(self)` is present, but browser
compatibility is not verified by the current unit tests.

## 5. Audio security requirements — proposed, not yet approved

These are **proposed requirements**, not statements that the current code already
meets them.

| Requirement | Current implementation status |
|---|---|
| Audio upload requires a valid authenticated user. | **Implemented** by `current_user`; student role is required when route reaches `_student()`. See the provider-dependency error-precedence caveat in §2. |
| Voice routes enforce ownership on the server. | **Implemented for TTS** using the caller's completed Tutor answer and active course access. Transcription has no stored resource/owner link. |
| Cancelled recordings are never uploaded. | **Not implemented.** No discard/cancel action exists; `onstop` always transcribes. Unmount may initiate that path. |
| Microphone tracks are released. | **Partial.** Tracks stop on normal `onstop` and unmount cleanup; permission-prompt/unmount race and MediaRecorder construction/start errors are not handled safely. |
| Logout/session expiration cancels recording and upload. | **Not implemented.** Voice 401 is not routed to shared `handleAuthError`; active capture/fetch is not aborted. |
| Private voice responses use `Cache-Control: no-store`. | **Not implemented.** Backend currently says `private, max-age=3600`. |
| Frontend voice fetch uses `cache: "no-store"`. | **Not implemented.** Current fetch uses default mode. |
| Student audio is not exposed to other users. | **Partial / needs tests.** Upload is processed in memory without a persisted audio resource; TTS ownership checks are present. Add tests for cross-user denial and cache isolation. |
| Audio and token data are not logged. | **No explicit logging found in the reviewed voice frontend/router/adapters.** Deployment/proxy access-log policy is **UNDECIDED**. |
| Temporary audio resources are cleaned up. | **Partial.** No uploaded audio file is created by these routes; browser tracks and ordinary object URLs have cleanup, but cancellation and late-response object URL cleanup are incomplete. |
| Generic Piper is not presented as professor voice. | **Implemented in current adapter/config:** `voice_label` is `Genel Türkçe yapay ses (Hoca'nın sesi değildir)` and the frontend displays the label. The frontend fallback `Yapay ses` is less explicit if the server unexpectedly returns a null label while speech is enabled. |
| No professor voice cloning without explicit authorization. | **No cloned-voice implementation exists in PR #31.** The current code does not enforce a consent/withdrawal record; any future clone requires an explicit approval and consent control before implementation. |

## 6. Limits, runtime, and operational questions

### Observed limits and execution model

- `VOICE_MAX_UPLOAD_BYTES`: `5,000,000` bytes (5 MB decimal).
- `VOICE_MAX_SECONDS`: `60` seconds; frontend also auto-stops at 60 seconds.
- `VOICE_REQUESTS_PER_MINUTE`: `20` per Keycloak subject, shared by transcription
  and speech requests. It is held in process memory; it resets at restart and does
  not provide a cross-worker/global quota.
- The STT and TTS adapters each have an `asyncio.Lock` and run model work in a worker
  thread. Requests of each kind serialize within one application process; no queue,
  explicit request timeout, or cancellation of model work is implemented.
- Whisper is lazily loaded as `small`, CPU `int8`; first use may download/load model
  data. Piper loads the configured local `.onnx` model lazily. Piper output is
  assembled as WAV bytes in memory.
- The routes do not persist uploaded audio bytes to PostgreSQL or disk. The frontend
  holds recorded chunks/Blob and generated playback Blob/object URL in browser memory.

### Open non-functional questions

1. **Concurrency/quota:** is a per-process limiter adequate in the supported runtime,
   or must it become shared without adding an unapproved service? How should queued
   STT/TTS calls be bounded?
2. **Browser support:** which browsers and MIME types are supported? Is `MediaRecorder`
   feature detection/fallback required, and how will real-device permission cases be
   tested?
3. **Model startup/performance:** what first-load and steady-state latency/resource
   limits are acceptable for Whisper/Piper on target hardware?
4. **Windows/Linux/Docker:** verify wheels, `av<19`, Piper/espeak data paths, model
   download/cache location, image size, and CPU behavior per supported platform.
5. **Retention/privacy:** confirm institution policy for transient browser memory,
   proxy/server logs, model caches, and generated audio. Current backend route code
   does not write recording bytes to persistent storage.
6. **Real provider tests:** PR #31 route tests use fake providers. Its handover reports
   a local Piper→Whisper smoke with sample English security terms; PR #33 reports a
   browser flow using synthetic audio instead of a physical microphone. Those reports
   were not independently rerun for this draft. Physical-microphone E2E remains
   unverified.
7. **Dependency locking:** PR #31 adds the optional `.[voice]` extra
   (`faster-whisper`, `piper-tts`, `av>=11,<19`). The standard `requirements.lock`
   is not the voice environment lock. Decide and verify a reproducible optional voice
   lock for supported OS/Python/Docker targets; do not silently make voice packages
   mandatory for the base backend.
8. **Error and timeout contract:** decide stable voice error codes, auth/provider
   check precedence, 415 versus 422 ownership, explicit timeout/cancellation semantics,
   and whether any provider `503` has a `Retry-After` value.
9. **Cache contract:** decide whether all authenticated voice responses, including
   config/transcript/TTS, use `Cache-Control: no-store`; the proposal for private
   generated audio is no-store.

The implementation remains one FastAPI modular monolith with PostgreSQL. No separate
voice backend service is proposed.

## 7. A/B/C review and approval table

| Owner | Review/approval responsibility |
|---|---|
| **Developer A** | Voice routes, STT/TTS provider behavior, provider unavailability/timeouts, audio processing/privacy, generic-voice labeling, model installation and runtime limits. Confirm the PR #31 cache and role-check behavior. |
| **Developer B** | Keycloak authentication and verified identity, student authorization and message/course ownership, HTTP status/error contract, rate-limit semantics, cache/security headers, API documentation and integration/regression tests. |
| **Developer C** | Microphone permission/lifecycle, explicit cancel/discard behavior, logout/session-expiration cleanup, MediaRecorder/browser compatibility, playback/object URL lifecycle, client cache mode, `401`/`429 Retry-After`/provider error UI and frontend tests. |

### Decisions requiring joint A/B/C approval

- Stable error body/codes and exact precedence among authentication, role, provider,
  quota, and media validation failures.
- Whether `415` remains the unsupported-media status while `422` means invalid audio;
  the current implementation distinguishes them.
- Whether all authenticated voice responses are `no-store`; generated speech should
  not remain cacheable for an hour if the proposed privacy requirement is accepted.
- Cancellation guarantees when bytes have already reached the server, and whether
  transcriptions in voice-chat mode require an explicit confirmation.
- Per-process rate limits versus a supported multi-worker deployment; concurrency
  limits and timeouts that preserve the modular-monolith architecture.
- Retention, consent/withdrawal and any future professor voice cloning. Cloning is
  out of scope until explicit written authorization and institution approval.
- Supported browser/OS/model combinations and the optional voice dependency lock.

## 8. Implementation references

Observed against PR #31 head `de707ae75d3c47dd64947e1f32c9ef514c815605` and PR #33
head `1e3e266a5ff349872cc69781003f650904dad6f5`:

- Backend routes: `backend/app/voice/router.py`.
- Backend schemas/ports and adapters: `backend/app/voice/ports.py`,
  `backend/app/voice/local.py`, `backend/app/voice/limits.py`,
  `backend/app/voice/text.py`.
- Settings and optional dependencies: `backend/app/core/config.py`,
  `backend/pyproject.toml`, `.env.example`.
- Ownership bridge: `backend/app/tutor_api/service.py::get_completed_answer`.
- Backend tests: `backend/tests/test_voice.py`.
- Frontend API and tests: `frontend/lib/voice.ts`, `frontend/lib/voice.test.ts`.
- Frontend controls and policy: `frontend/components/voice-controls.tsx`,
  `frontend/components/tutor-chat.tsx`, `frontend/next.config.ts`.
- Related Tutor guarantees and future audio extension: `docs/contracts/tutor.md` §7.
