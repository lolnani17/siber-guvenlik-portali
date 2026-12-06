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
