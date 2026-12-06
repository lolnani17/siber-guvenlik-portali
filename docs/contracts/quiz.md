# Quiz API Contract — DRAFT M0

**State: PROPOSED — NOT APPROVED.** This is a planning contract; these decisions remain subject to Developer A/B/C review. All paths are relative to `/api/v1`.

## 1. Scope and modes

The system has two distinct modes. Practice quizzes are formative and never contribute to official course grades. Teacher quizzes are official assessments and require a teacher who owns the course (or an explicitly authorized admin) to publish them.

### Practice quiz

An authenticated student with an active enrollment requests a quiz for a course they can access. The request contains a topic, `difficulty` (`easy`, `medium`, `hard`) and `question_count` (`5`, `10`, `20`). The initial question type is single-select MCQ with exactly four distinct options. Questions are generated from that course's authorized material through an in-process provider interface agreed with Developer A. Each accepted AI question must have at least one validated reference to a document/chunk in the same course. Unsupported questions, malformed output, or missing/invalid course-scoped references are rejected; they are not returned as valid questions.

Practice attempts are unlimited. Attempts and scores may be shown as practice history, but must be stored/labelled separately from official grades and excluded from teacher grade calculations.

### Teacher quiz

In M1, an owning teacher creates a quiz and supplies its questions. AI practice-quiz generation, and any workflow for importing AI-proposed questions into an official quiz, are reserved for M1.5 and are not implemented by PR #43. They remain separate from official grading. A teacher configures the attempt limit and answer visibility. Correct answers and grading keys are never sent to a student before that student's submission is finalized.

## 2. Authentication, ownership, and privacy

- All endpoints require a Keycloak **access token** accepted by the existing backend verifier. Resolve the local user using the verified `sub`; never accept a user ID, role, teacher identity, or ownership claim from request JSON.
- A student may access only published quizzes and their own attempts in courses where enrollment is active. A teacher may create/manage quizzes and view attempts only for courses they own. Re-check authorization on every request; inaccessible/foreign resources should use the project's non-disclosing `404` convention where appropriate.
- Quiz, question, attempt, answer and score data are private educational records. Students see only their own attempts; teachers see records only in their owned course. No cross-course retrieval or reporting.
- Keep domain rules in a quiz module/service and its own tables. Do not write another module's tables directly. Use the existing FastAPI application and PostgreSQL; no separate service, queue, or new infrastructure is implied by this draft.

## 3. Proposed HTTP endpoints

### Teacher authoring and publication

| Method and path | Role / scope | Proposed result |
|---|---|---|
| `POST /courses/{course_id}/quizzes` | Owning teacher/admin | Create a `draft`; `201` |
| `GET /courses/{course_id}/quizzes` | Owner sees all; enrolled student sees published only | `200` list; student representation omits answer keys |
| `GET /courses/{course_id}/quizzes/{quiz_id}` | Owner or enrolled student | `200`; role/state-specific redaction |
| `PATCH /courses/{course_id}/quizzes/{quiz_id}` | Owner/admin, editable draft only | `200`; reject edits after first attempt starts |
| `POST /courses/{course_id}/quizzes/{quiz_id}/publish` | Owner/admin | `200`; only a valid reviewed quiz can publish |
| `POST /courses/{course_id}/quizzes/{quiz_id}/archive` | Owner/admin | `200`; existing attempts remain readable |

Teacher create/edit request (initial scope):

```json
{
  "title": "SQL injection basics",
  "description": "",
  "attempt_limit": 2,
  "answer_visibility": "after_submission",
  "questions": [
    {
      "prompt": "Which choice uses a parameterized query?",
      "options": [
        {"id": "a", "text": "..."},
        {"id": "b", "text": "..."},
        {"id": "c", "text": "..."},
        {"id": "d", "text": "..."}
      ],
      "correct_option_id": "b",
      "explanation": "..."
    }
  ]
}
```

`attempt_limit` defaults to `1`; M1 accepts values from `1` through `100` and the backend enforces the limit. Unlimited teacher attempts are not supported in M1. `opens_at` and `closes_at` are optional timezone-aware timestamps. If neither is supplied, the quiz has no time restriction; if both are supplied, `opens_at` must be earlier than `closes_at`. `after_close` visibility requires a valid `closes_at`. `answer_visibility` is `after_submission`, `after_close`, or `never`; none permits pre-submission disclosure. Teacher-only authoring responses may include answer keys; student-facing quiz/attempt responses must not. These M1 choices are **PROPOSED — NOT APPROVED** pending team review.

Quiz-list and teacher-attempt-list endpoints use `limit`/`offset`. `limit` defaults to `20` and accepts `1`–`100`; `offset` defaults to `0` and accepts `0`–`1,000,000`. Responses contain `items`, `total`, `limit`, and `offset`. These bounds match the current M1 implementation and remain **PROPOSED — NOT APPROVED** pending team review.

### Student-requested AI practice quiz — M1.5 (not implemented in PR #43)

The following is a future proposal only. AI practice quizzes are reserved for M1.5, are not implemented by PR #43, and remain separate from official quiz grading.

| Method and path | Role / scope | Proposed result |
|---|---|---|
| `POST /courses/{course_id}/practice-quizzes` | Enrolled student | Generate and persist one course-grounded practice quiz; `201` when complete |
| `GET /courses/{course_id}/practice-quizzes/{quiz_id}` | Creating student, active enrollment | `200`, student-safe fields only |
| `GET /courses/{course_id}/practice-quizzes` | Student, active enrollment | `200`, caller's practice quizzes only |

Request:

```json
{
  "client_request_id": "uuid",
  "topic": "SQL injection prevention",
  "difficulty": "medium",
  "question_count": 5
}
```

The backend derives the student and course scope from authentication and the path plus enrollment check. It passes only that verified course context to the agreed provider. The response includes the generated quiz and question source references (`document_id`, `chunk_id`, and available title/section/page metadata), but excludes `correct_option_id` and answer explanations until allowed after submission. Exact provider protocol, citation-validation policy, generation timeout, and whether generation needs durable asynchronous polling (`202`) are **UNDECIDED** and require A/B agreement. The first implementation should not imply a background worker or add one without approval.

### Attempts and scoring (both modes)

| Method and path | Role / scope | Proposed result |
|---|---|---|
| `POST /quizzes/{quiz_id}/attempts` | Enrolled student; published teacher quiz or own practice quiz | Start/freeze a snapshot; `201`, replay `200` |
| `PUT /quiz-attempts/{attempt_id}/answers` | Attempt owner, open attempt | Save selected options; `200` |
| `POST /quiz-attempts/{attempt_id}/submit` | Attempt owner | Finalize and score server-side; first `201`, idempotent replay `200` |
| `GET /quiz-attempts/{attempt_id}` | Student owner; owning teacher for official quiz | `200`, redacted by role and answer-visibility policy |
| `GET /courses/{course_id}/quizzes/{quiz_id}/attempts` | Owning teacher/admin; official quiz only | `200` roster/results, no practice data |

Start request: `{ "client_request_id": "uuid" }`. Answer request: `{ "answers": [{"question_id": "uuid", "selected_option_id": "a"}] }`. Submit request: `{ "client_request_id": "uuid" }`. Unknown question/option IDs, duplicate question answers, or answers outside the attempt snapshot are rejected. Correctness and score are calculated only by the backend. An attempt records its question/options snapshot when started; later quiz edits cannot change that attempt. A published quiz becomes immutable as soon as any attempt starts.

Submission idempotency is scoped to the authenticated student and attempt. Same key and same effective payload returns the stored result without a second attempt or grade calculation. Reusing a key with a different payload returns `409 idempotency_key_reused`. Attempt creation is unique per idempotency key. Teacher attempt limits count started attempts; reserve/check atomically to prevent concurrent overrun. Practice attempts have no count limit.

## 4. States and response rules

- Teacher quiz: `draft` → `published` → `archived` in M1. AI-generated-question import/review and any `pending_approval` workflow are reserved for M1.5. Once the first attempt begins, content and grading key are frozen.
- Practice quiz: `ready` or `generation_failed`; it is never an official quiz. A failed/unsupported generation is not exposed as a usable quiz.
- Attempt: `in_progress` → `submitted` → `graded` (the final two may be one transaction for auto-scored MCQ). A closed/expired state and timer policy are not decided in M0.
- Proposed success statuses: create `201`, read/update `200`; exact replay `200`; first submission `201`. `202` is not promised for AI generation until A/B approve durable polling semantics.

Student question fields before submission: question ID, prompt, four option IDs/texts, and (for AI practice) validated source references. Omit `correct_option_id`, correctness, explanation, and score-bearing data before submit. After submission, reveal correctness/explanation only according to `answer_visibility`; score is always server-calculated.

## 5. Errors

Use the existing `application/problem+json` envelope and stable project error-code style. Proposed codes (final names require contract review):

| HTTP | Proposed condition |
|---:|---|
| `401` | Missing/invalid/expired access token |
| `403` | Authenticated role is not allowed |
| `404` | Course/quiz/attempt absent or not visible to caller |
| `409` | Quiz locked/published state conflict, attempt limit reached, closed attempt, idempotency key reused with different payload |
| `422` | Invalid request, invalid MCQ shape, unsupported generated question, or unrecognized answer ID |
| `429` | Agreed request rate limit; include `Retry-After` if imposed |
| `502` / `503` / `504` | Only for AI practice generation provider failure / unavailable / timeout; generation must not be silently replaced with mock questions |

AI failure outcome persistence and retry safety must be agreed with the provider interface. Never generate a new question set on a replay of an already completed `client_request_id`.

## 6. Open decisions before implementation

1. A/B/C: typed in-process question-generation interface, retrieval inputs, source-reference validation, unsupported-question policy, timeout/error mapping, and whether M1.5 generation is synchronous or persistently pollable.
2. A/B/C: approval of the proposed M1 date-window fields and answer-release rules, including the `after_close` behavior.
3. A/B/C: approval of the proposed `limit`/`offset` pagination defaults and bounds.
4. A/B/C: approval of the proposed teacher attempt limit (default `1`, maximum `100`) or a different product rule.
5. A/B/C: whether M1.5 AI-generated questions can be imported into a teacher draft; they must remain unpublishable until explicit owner approval.
6. B: keep future assessment migrations on the current Alembic chain; M1 Quiz migration `2523e3a73c03` follows `0006_message_feedback`. Do not create competing Alembic heads.
