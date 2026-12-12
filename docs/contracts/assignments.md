# Assignment API Contract — DRAFT M0

**State: PROPOSED — NOT APPROVED.** This documents a minimum text-submission and teacher-approved grading workflow. It is not implemented. All paths are relative to `/api/v1`.

## 1. Roles and data boundaries

- Authenticate with the existing verified Keycloak access-token dependency and resolve the local user by verified `sub`. Never trust client-supplied student, teacher, role, owner, or grade identity.
- Only the owning teacher/admin may create, edit, publish, or grade assignments in a course. Students need active enrollment to list/read published assignments and may read/write only their own submission. A teacher may list/read submissions only for an assignment in an owned course.
- Submission text, rubric feedback and grades are private educational records. No student may read another student's work. Keep behavior in an assignment module/service and its own tables; do not directly write course, quiz, or user module tables.
- M0 proposes text-only submissions to avoid inventing file/object storage. File uploads, plagiarism checks and resubmission/version policy are **UNDECIDED**.

## 2. Proposed endpoints

| Method and path | Role / scope | Result |
|---|---|---|
| `POST /courses/{course_id}/assignments` | Owning teacher/admin | Create draft; `201` |
| `GET /courses/{course_id}/assignments` | Owner sees all; enrolled student sees published only | `200` |
| `GET /courses/{course_id}/assignments/{assignment_id}` | Owner or enrolled student | `200`, role/state-safe representation |
| `PATCH /courses/{course_id}/assignments/{assignment_id}` | Owner/admin, draft only | `200`; immutable after first submission unless a future explicit versioning policy is approved |
| `POST /courses/{course_id}/assignments/{assignment_id}/publish` | Owner/admin | `200` |
| `PUT /assignments/{assignment_id}/submissions/me` | Enrolled student, published/open assignment | Create or replace own text submission; `201` create / `200` update |
| `GET /assignments/{assignment_id}/submissions/me` | Enrolled student | Own submission and released grade only; `200` |
| `GET /courses/{course_id}/assignments/{assignment_id}/submissions` | Owning teacher/admin | Course roster submissions; `200` |
| `PUT /assignment-submissions/{submission_id}/grade` | Owning teacher/admin | Save a provisional rubric grade; `200` |
| `POST /assignment-submissions/{submission_id}/grade/approve` | Owning teacher only | Approve/release final grade; `200` |
| `POST /assignment-submissions/{submission_id}/ai-grade-suggestion` | Owning teacher/admin, if later approved | Optional non-final suggestion; disabled until A/B approval |

Assignment create request:

```json
{
  "title": "Explain parameterized SQL",
  "instructions": "Describe the defense and give an example.",
  "due_at": "2026-12-20T20:00:00Z",
  "rubric": [
    {"criterion_id": "correctness", "description": "Technical correctness", "max_points": 5},
    {"criterion_id": "example", "description": "Safe query example", "max_points": 5}
  ]
}
```

Submission request:

```json
{
  "client_request_id": "uuid",
  "text": "Parameterized queries bind user values separately from SQL structure..."
}
```

The exact text size limit, late-submission rule, whether edits are allowed after submission, and whether a submission can be returned for revision are **UNDECIDED**. Do not infer acceptance of late work from a request field.

## 2a. M3 implementation (Developer A, 2026-12-06) — still PROPOSED

The endpoints in §2 are implemented in `backend/app/assignments/` (migration `0007_assignments`)
except the AI suggestion, which is **not** implemented. The contract state above is unchanged:
the team still has to approve it. Where §2 left a rule open, the implementation chose the
following; each is one place in `service.py` and can change:

| Open point | Implemented rule |
|---|---|
| Text limit | 1–20,000 characters, not blank; whitespace kept as written |
| Late work | Refused after `due_at` (`409 deadline_passed`); no `due_at` means no deadline |
| Edits after submitting | Allowed until a teacher saves a grade (`409 submission_locked` afterwards) |
| Rubric changes | A draft may change freely; a published assignment cannot be edited (`409 assignment_not_draft`). Students cannot submit to a draft, so a rubric never changes under a submission. |
| Points | Whole numbers, 0..criterion maximum; every criterion graded exactly once (`422` otherwise) |
| Approval | Repeating approve returns `200` unchanged; grading after approval is `409 grade_finalized`; approving without a grade is `409 grade_missing` |
| Unenrolled after submitting | The submission still appears in the teacher roster |

Response shapes (all under `/api/v1`, `Cache-Control: no-store` on reads and submissions):

- `Assignment`: `id, course_id, title, instructions, due_at, status ("draft"|"published"), rubric, max_points, published_at, created_at, updated_at`, plus `counts {students, submitted, pending_approval, approved}` for the owning teacher/admin (else `null`) and `submission_status ("not_submitted"|"submitted"|"graded")` for a student (else `null`). Lists are `{items, total}`.
- Student submission (`PUT`/`GET /assignments/{id}/submissions/me`): `id, assignment_id, text, submitted_at, updated_at, status ("submitted"|"graded"), grade`. `grade` is `null` until the teacher approves it: a provisional grade is never shown to the student. `PUT` returns `201` the first time and `200` for an update or a replay of the same `client_request_id` + text.
- Teacher roster (`GET /courses/{cid}/assignments/{id}/submissions`): `{items: [{student {user_id, display_name}, submission | null}], total}`; every enrolled student is listed, with `null` when nothing was submitted. `submission.status` is `"submitted"|"pending_approval"|"approved"`.
- `grade`: `criteria [{criterion_id, points, max_points, feedback}], overall_feedback, total_points, max_points, graded_at, approved_at`. Grade `PUT` and approve `POST` return one roster item.
- Errors are `application/problem+json` with `type urn:portal:assignment:error:<code>`. Another teacher's course, assignment or submission is `404`; a student calling a teacher route is `403`.

## 3. Rubric grading and approval

The server validates that each rubric criterion is defined by the assignment, each score is between zero and that criterion's maximum, and the total does not exceed the rubric total. Teacher grading is saved as `pending_approval` (or an equivalent provisional state) and is not an official grade until the owning teacher explicitly approves it. A future second reviewer/approval role is not implied.

Provisional grade request:

```json
{
  "criteria": [
    {"criterion_id": "correctness", "points": 4, "feedback": "Good explanation."},
    {"criterion_id": "example", "points": 5, "feedback": "Safe example."}
  ],
  "overall_feedback": "Clear and accurate."
}
```

Approval request body is empty. Approval freezes the final grade and makes it visible to the student. Corrections after approval require an explicit audited revision policy; M0 does not define one.

Optional AI grading is a suggestion only: it must be stored and returned distinctly from teacher rubric scores, never change `final_grade`, never mark a submission approved/released, and never be represented as teacher-authored feedback. The AI endpoint and A's in-process evaluation interface are **not approved or implemented** by this draft. No external service or new infrastructure is implied.

## 3a. AI suggestion implementation (Developer A, 2026-12-07) — still PROPOSED, needs A/B approval

Implemented in `backend/app/assignments/ai.py` (migration `0008_assignment_ai`), **off by default**
(`ASSIGNMENT_AI_SUGGESTIONS=false`). Enabling it requires the deployment operator to approve
a locally installed model and explicitly set `LLM_GRADING_PROVIDER=ollama_chat` and
`LLM_GRADING_MODEL=ollama_chat/<local-model>`. Run Ollama at `127.0.0.1:11434` with cloud
features disabled (`OLLAMA_NO_CLOUD=1`). Missing or unsupported settings return
`503 provider_unavailable` before dispatch. Grading uses only that local destination and
model. Tutor credentials, base URL, model and fallback chain are independent of grading.

- `POST /assignment-submissions/{submission_id}/ai-grade-suggestion` (owning teacher/admin, no
  body) → `201` suggestion. `GET` on the same path → the latest one, `404` if none.
- Suggestion: `id, submission_id, state ("suggested"|"failed"), criteria [{criterion_id, points,
  max_points, rationale}] | null, total_points, overall_rationale, error_code, model,
  prompt_version, created_at, stale, label`. `stale` is true when the student changed the text
  after the suggestion. `label` is the fixed text the UI must show with it.
- Stored in its own table (`assignment_ai_suggestions`), one row per request. It never changes the
  teacher's grade, its status or approval; it is never returned to the student. The UI may copy
  only the suggested **points** into the teacher's form; rationale is never copied into feedback.
- The student's text is untrusted input (fenced in the prompt; `app/llm/prompts/grading/v1.md`)
  and the model's answer untrusted output: every rubric criterion exactly once, whole points
  within its maximum, a rationale for each; anything else is refused (`502 invalid_suggestion`),
  recorded as `failed`, never repaired.
- Errors: `503 ai_suggestions_disabled`, `409 grade_finalized` (after approval), `429 rate_limited`
  (per teacher, `ASSIGNMENT_AI_REQUESTS_PER_MINUTE`, `Retry-After`), `503 provider_rate_limited`
  (`Retry-After`), `503 provider_unavailable`, `504 provider_timeout`, `502
  provider_outcome_unknown`. Timeouts and unknown outcomes are recorded as `failed` and never
  retried automatically.
- The roster (`GET .../submissions`) carries `ai_suggestions_enabled` so the UI can hide the panel.

## 4. States and idempotency

- Assignment: `draft` → `published` → `closed` (close/deadline transition details undecided).
- Submission: `submitted` → `pending_approval` → `approved`; optional future `returned` state requires an agreed resubmission policy.
- AI suggestion, if approved later: `not_requested` → `suggested` or `failed`; it is never a final grade.
- Repeating a submission with the same `client_request_id` and same payload returns the stored submission (`200`) and does not create another version. Same key with different payload returns `409 idempotency_key_reused`. A distinct key may update the student's single M0 submission only while editing is permitted; version history policy needs agreement.
- Grade writes and approval are teacher/course scoped and must be transactionally consistent. A retry of the same grade operation must not duplicate grade records.

## 5. Proposed errors

Responses use the existing `application/problem+json` envelope. Proposed mapping:

| HTTP | Condition |
|---:|---|
| `401` | Invalid/missing access token |
| `403` | Role or operation is not allowed |
| `404` | Assignment/submission absent or inaccessible |
| `409` | Assignment state/deadline conflict, conflicting idempotency reuse, or grade already finalized |
| `422` | Invalid rubric, points out of range, invalid text or unknown fields |
| `429` | Agreed rate limit, with `Retry-After` if applicable |
| `502` / `503` / `504` | Optional AI suggestion provider failure only; never convert provider output into a final grade |

## 6. Open decisions

1. B/C: text limits, attachments, deadline timezone/late policy, edit/resubmit rules and student-visible grade-release behavior.
2. A/B: whether AI evaluation is in scope, the typed in-process interface, privacy/retention rules, supported source context, and failure handling. AI must remain optional and non-final.
3. A/B/C: rubric authoring shape and whether rubric criteria may change after publication (M0 recommends immutable after first submission).
4. B: coordinate Alembic revision ordering with open PR #34 migration `0006_message_feedback`; no migration is part of M0.
