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
| `POST /assignment-submissions/{submission_id}/grade/approve` | Owning teacher/admin | Approve/release final grade; `200` |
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
