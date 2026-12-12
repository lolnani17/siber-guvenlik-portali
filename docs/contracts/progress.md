# Student Progress API Contract — DRAFT M0

**State: PROPOSED — NOT APPROVED.** Progress is derived from persisted course activity; this document does not introduce a new analytics platform or progress table. All paths are relative to `/api/v1`.

## 1. Authorization and privacy

- Require the existing verified Keycloak access token. Resolve identity from verified `sub`; do not accept a student ID as authority.
- A student may read only their own progress for a course with an active enrollment. The owning teacher/admin may read progress only for that course and its enrolled roster. Re-check course access for every request and avoid disclosing whether a foreign student's record exists.
- Never aggregate or expose data across courses. Do not include personal details not needed for the caller's role. Do not return mock/sample metrics as real progress.
- Practice quiz results are explicitly formative and excluded from official grade/progress totals. They may appear only in a separately labeled `practice` section. Official assessment metrics include published teacher-quiz attempts and teacher-approved assignment grades only.

## 2. Proposed endpoints

| Method and path | Role / scope | Result |
|---|---|---|
| `GET /courses/{course_id}/progress/me` | Enrolled student | `200`, caller's course progress only |
| `GET /courses/{course_id}/progress` | Owning teacher/admin | `200`, course roster summary; no arbitrary cross-course student lookup |
| `GET /courses/{course_id}/progress/students/{student_id}` | Owning teacher/admin, if explicitly approved | `200` for an enrolled student, otherwise non-disclosing `404`; inclusion in M0 is **UNDECIDED** |

Student response proposal:

```json
{
  "course_id": "uuid",
  "official": {
    "teacher_quizzes": {"submitted": 2, "available": 3, "average_percent": 80.0},
    "assignments": {"approved": 1, "available": 2, "average_percent": 90.0}
  },
  "practice": {
    "attempts": 4,
    "average_percent": 75.0
  }
}
```

Teacher roster response proposal:

```json
{
  "course_id": "uuid",
  "items": [
    {
      "student_id": "uuid",
      "teacher_quizzes": {"submitted": 2, "available": 3, "average_percent": 80.0},
      "assignments": {"approved": 1, "available": 2, "average_percent": 90.0}
    }
  ],
  "next_cursor": null
}
```

`student_id` in teacher-only output is a backend-issued local identifier, not a query parameter accepted as proof of access. Pagination, course roster identity fields, treatment of missing/ungraded results, weighting, rounding, and denominator rules are **UNDECIDED**. M0 must not invent an overall weighted score. Prefer reporting counts and per-activity results until A/B/C agree on aggregation semantics.

## 3. Calculation and data ownership

- Derive summaries from quiz attempts and assignment submissions/grades through their module services. Do not write directly to quiz/assignment tables and do not add a duplicate progress counter/table for the initial milestone.
- Official quiz data includes only submitted/graded teacher quizzes. Practice attempts are excluded even if their score is high.
- Assignment grade metrics include only explicitly teacher-approved/released final grades; AI suggestions and provisional teacher grading are excluded.
- Show missing, pending, and unavailable values distinctly; never treat them as zero or as completed. Averages must include only eligible finalized results and expose counts so the denominator is understandable.
- Progress data is personal educational data. Retention, export, deletion, and teacher access after enrollment ends require an institution policy; access after enrollment revocation should follow the same course-access rules unless a coordinated retention exception is approved.

## 4. Errors

Use the existing `application/problem+json` style:

| HTTP | Condition |
|---:|---|
| `401` | Invalid/missing token |
| `403` | Authenticated role is not allowed |
| `404` | Course/student inaccessible or not found |
| `422` | Invalid course/student UUID or pagination input |
| `429` | Rate limit if introduced, with `Retry-After` |

No writes, recalculation jobs, event broker, or background analytics process are introduced by these read endpoints.

## 5. Dependencies and decisions

1. Depends on quiz attempts and approved assignment grades; do not implement as an independently writable source of truth.
2. B owns backend aggregation and authorization. A is consulted only if later AI-derived learning insights are proposed; none are included here. C must consume this HTTP contract and must visually distinguish practice from official results.
3. A/B/C must approve aggregation, visibility, pagination and retention rules before implementation. M0 recommends per-activity results, no weighted overall score, and practice clearly separated.
4. Existing `docs/decisions.md` records quiz/assignment as deferred. This product milestone is a new direction from the owner; update the shared decision record only through explicit team coordination, not by silently rewriting historical decisions in this draft.

## 6. M2.1 student endpoint — implementation proposal

`GET /courses/{course_id}/progress/me` is the only endpoint in M2.1. It requires the verified access token, the `student` role, an existing local profile for the verified `sub`, and active course enrollment. The caller cannot supply a student ID. A missing/inaccessible course or missing local profile returns the non-disclosing `404` response. This endpoint does not implement the proposed teacher roster or per-student routes above.

The response is derived only from that student's **submitted** quiz attempts in the requested course. It contains no answer keys, selected option IDs, explanations, student identifiers, or cross-course data. A submitted answer means a persisted `quiz_attempt_answers` row; unanswered questions are not counted as incorrect answers. Scores still use the backend's persisted `score_points` / `max_points` and therefore retain the quiz grader's treatment of unanswered questions.

```json
{
  "course_id": "uuid",
  "completed_attempts": 3,
  "distinct_completed_quizzes": 2,
  "total_questions_answered": 15,
  "correct_answers": 11,
  "incorrect_answers": 4,
  "topic_performance": [
    {"topic": "SQL injection", "questions_answered": 5, "correct_answers": 4, "incorrect_answers": 1, "success_percent": 80.0}
  ],
  "chronological_score_history": {
    "items": [
      {"attempt_id": "uuid", "quiz_id": "uuid", "quiz_title": "Practice quiz", "mode": "practice", "started_at": "2026-12-01T10:00:00Z", "submitted_at": "2026-12-01T10:05:00Z", "score_points": 4, "max_points": 5, "score_percent": 80.0}
    ],
    "total": 37,
    "limit": 30,
    "offset": 0
  },
  "difficulty_breakdown": [
    {"difficulty": "easy", "questions_answered": 5, "correct_answers": 4, "incorrect_answers": 1, "success_percent": 80.0}
  ],
  "practice_quiz_statistics": {
    "completed_attempts": 2, "distinct_completed_quizzes": 1, "scored_attempts": 2,
    "total_questions_answered": 10, "correct_answers": 7, "incorrect_answers": 3,
    "average_score_percent": 70.0
  },
  "official_quiz_statistics": {
    "completed_attempts": 1, "distinct_completed_quizzes": 1, "scored_attempts": 1,
    "total_questions_answered": 5, "correct_answers": 4, "incorrect_answers": 1,
    "average_score_percent": 80.0
  },
  "repeated_attempt_information": [
    {"quiz_id": "uuid", "quiz_title": "Practice quiz", "mode": "practice", "completed_attempts": 2, "latest_submitted_at": "2026-12-02T10:05:00Z", "latest_score_percent": 60.0}
  ],
  "recent_activity": [
    {"attempt_id": "uuid", "quiz_id": "uuid", "quiz_title": "Practice quiz", "mode": "practice", "started_at": "2026-12-01T10:00:00Z", "submitted_at": "2026-12-01T10:05:00Z", "score_points": 4, "max_points": 5, "score_percent": 80.0}
  ]
}
```

Calculation rules for this endpoint are **PROPOSED — NOT APPROVED** pending A/C review:

- `completed_attempts` and `distinct_completed_quizzes` count submitted attempts across both modes; mode-specific statistics keep practice results separate from official teacher quizzes. Practice results are never represented as official grades.
- Mode-specific `average_score_percent` is weighted by persisted points (`sum(score_points) / sum(max_points) * 100`) over attempts with valid stored score fields. `scored_attempts` exposes that denominator. If no scored attempt exists, the average is `null`; empty counters and lists are zero/empty.
- Topic metadata uses the persisted question topic, falling back to quiz topic where present. Rows without either topic are omitted rather than assigned an invented category. Difficulty follows the same question-then-quiz fallback and only recognized `easy`/`medium`/`hard` values are grouped. Percentages are correct answers divided by answered question rows; these are descriptive counts, not mastery claims.
- `GET /courses/{course_id}/progress/me` accepts `limit` and `offset` for score history only. Proposed bounds are `limit=30` by default (`1`–`100`) and `offset=0` by default (`0`–`1,000,000`), matching repository query conventions while keeping the dashboard response bounded. The default page contains the latest 30 submissions; its `items` are ordered chronologically from oldest to newest. `total` is the number of all eligible submitted attempts; later offsets page to older history. The counters, topic/difficulty aggregates, mode statistics, repeated-attempt information and `recent_activity` are calculated over the full eligible dataset and are never truncated by the history page.
- `recent_activity` is always the latest 10 submitted attempts, newest first. Repeated-attempt rows are emitted only for a quiz with at least two submitted attempts by this student.
- For no activity, counts are `0`, all lists (including history `items`) are `[]`, `chronological_score_history.total` is `0`, and both mode-specific `average_score_percent` values are `null`. A mode with attempts but no valid score denominator also returns a `null` average and `scored_attempts: 0`.

No-activity response shape (the caller's `course_id` is still returned):

```json
{
  "course_id": "uuid",
  "completed_attempts": 0,
  "distinct_completed_quizzes": 0,
  "total_questions_answered": 0,
  "correct_answers": 0,
  "incorrect_answers": 0,
  "topic_performance": [],
  "chronological_score_history": {"items": [], "total": 0, "limit": 30, "offset": 0},
  "difficulty_breakdown": [],
  "practice_quiz_statistics": {"completed_attempts": 0, "distinct_completed_quizzes": 0, "scored_attempts": 0, "total_questions_answered": 0, "correct_answers": 0, "incorrect_answers": 0, "average_score_percent": null},
  "official_quiz_statistics": {"completed_attempts": 0, "distinct_completed_quizzes": 0, "scored_attempts": 0, "total_questions_answered": 0, "correct_answers": 0, "incorrect_answers": 0, "average_score_percent": null},
  "repeated_attempt_information": [],
  "recent_activity": []
}
```
- No assignment metrics are returned because no assignment/approved-grade backend tables exist in the current main. No weighted overall course grade is calculated. No LLM receives student results.

The endpoint is read-only, uses existing quiz tables through the Quiz module service, and requires no migration. Errors follow the existing `application/problem+json` conventions: `401` missing/invalid authentication, `403` student role, `404` inaccessible course/profile, and `422` invalid course UUID or pagination input. This concrete response, pagination, and proposed calculations require Developer A/B/C review before being treated as an approved shared contract.

## 7. M2.2 teacher course analytics — implementation proposal

**State: PROPOSED — NOT APPROVED.** M2.2 adds one owner-scoped read endpoint:

`GET /courses/{course_id}/progress?limit=20&offset=0`

It requires the verified Keycloak access token, the `teacher` role, and a local profile for its verified `sub`. The teacher must own the requested course. A caller without the teacher role receives `403`; a missing profile or course not owned by the teacher receives non-disclosing `404`. No teacher/student ID is accepted as proof of identity or ownership. The roster contains only users currently enrolled in that course.

Roster pagination uses `limit` (default `20`, range `1`–`100`) and `offset` (default `0`, max `1,000,000`). It affects only `students.items`; `students.total`, enrolled/completed-student counts, class performance and topic summaries always cover the full current roster and submitted activity, regardless of page.

```json
{
  "course_id": "uuid",
  "enrolled_student_count": 18,
  "students_with_completed_quizzes": 12,
  "class_performance": {
    "practice": {
      "completed_attempts": 31,
      "distinct_quiz_student_completions": 20,
      "scored_attempts": 31,
      "students_with_scores": 12,
      "average_student_score_percent": 72.5,
      "total_questions_answered": 155,
      "correct_answers": 113,
      "incorrect_answers": 42
    },
    "official": {
      "completed_attempts": 9,
      "distinct_quiz_student_completions": 9,
      "scored_attempts": 9,
      "students_with_scores": 8,
      "average_student_score_percent": 68.75,
      "total_questions_answered": 45,
      "correct_answers": 31,
      "incorrect_answers": 14
    }
  },
  "practice_topic_performance": [
    {"topic": "SQL injection", "answered_question_samples": 25, "student_samples": 10, "correct_answers": 18, "incorrect_answers": 7, "success_percent": 72.0}
  ],
  "official_topic_performance": [],
  "students": {
    "items": [
      {
        "student_id": "uuid",
        "display_name": "Student display name",
        "completed_attempts": 3,
        "distinct_completed_quizzes": 2,
        "practice_quiz_statistics": {"completed_attempts": 2, "distinct_completed_quizzes": 1, "scored_attempts": 2, "total_questions_answered": 10, "correct_answers": 8, "incorrect_answers": 2, "average_score_percent": 80.0},
        "official_quiz_statistics": {"completed_attempts": 1, "distinct_completed_quizzes": 1, "scored_attempts": 1, "total_questions_answered": 5, "correct_answers": 3, "incorrect_answers": 2, "average_score_percent": 60.0},
        "topic_performance": [],
        "repeated_attempt_information": [],
        "chronological_score_history": []
      }
    ],
    "total": 18,
    "limit": 20,
    "offset": 0
  }
}
```

Only `submitted` attempts with a persisted submission time and answer rows are included. In-progress attempts and un-enrolled users are excluded. Practice and official teacher quizzes stay separate. Per-student mode averages reuse M2.1's points-weighted calculation. `average_student_score_percent` is the arithmetic mean of eligible per-student mode averages, so a learner with many repeated attempts does not outweigh a learner with fewer attempts; `students_with_scores` states the sample size. It is a descriptive class summary, not a mastery or course-grade claim. No combined official grade is computed.

Topic ratios use persisted question/quiz topic metadata and actual submitted answer rows. `answered_question_samples` includes repeated attempts; `student_samples` counts distinct students contributing to that topic. Practice and official topics are separate. Rows without topic metadata are omitted. Student summaries identify repeated attempts and include the latest ten submitted scores in chronological order. No answer key, selected option, explanation, or other course's activity is returned. Empty roster/data returns zero counts, empty lists, and `null` averages.

No assignment metrics exist because the current schema has no assignment/final-grade records. The implementation reads the current roster and submitted activity to produce full-roster aggregates, so very large courses may require SQL-side aggregation and indexing optimization. A/B/C must review and approve these teacher visibility, aggregation, pagination, and roster identity choices before this proposal becomes an approved shared contract.
