from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_SUBMISSION_CHARS = 20_000
MAX_CRITERIA = 20


class AssignmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RubricCriterion(AssignmentRequest):
    criterion_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,39}$")
    description: str = Field(min_length=1, max_length=500)
    max_points: int = Field(ge=1, le=100)


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        raise ValueError("due_at must include a timezone.")
    return value


def _unique_criteria(rubric: list[RubricCriterion] | None) -> list[RubricCriterion] | None:
    if rubric is not None and len({c.criterion_id for c in rubric}) != len(rubric):
        raise ValueError("criterion_id values must be unique.")
    return rubric


class AssignmentCreate(AssignmentRequest):
    title: str = Field(min_length=1, max_length=200)
    instructions: str = Field(min_length=1, max_length=20_000)
    due_at: datetime | None = None
    rubric: list[RubricCriterion] = Field(min_length=1, max_length=MAX_CRITERIA)

    _due = field_validator("due_at")(_aware)
    _rubric = field_validator("rubric")(_unique_criteria)


class AssignmentUpdate(AssignmentRequest):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    instructions: str | None = Field(default=None, min_length=1, max_length=20_000)
    due_at: datetime | None = None
    rubric: list[RubricCriterion] | None = Field(default=None, min_length=1, max_length=MAX_CRITERIA)

    _due = field_validator("due_at")(_aware)
    _rubric = field_validator("rubric")(_unique_criteria)

    @model_validator(mode="after")
    def no_null_required_fields(self) -> "AssignmentUpdate":
        for name in ("title", "instructions", "rubric"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null.")
        return self


class AssignmentCounts(BaseModel):
    students: int
    submitted: int  # every submission, whatever its grading state
    pending_approval: int
    approved: int


class AssignmentRead(BaseModel):
    id: UUID
    course_id: UUID
    title: str
    instructions: str
    due_at: datetime | None
    status: Literal["draft", "published"]
    rubric: list[RubricCriterion]
    max_points: int
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime
    counts: AssignmentCounts | None = None  # teacher/admin only
    submission_status: Literal["not_submitted", "submitted", "graded"] | None = None  # student only


class AssignmentList(BaseModel):
    items: list[AssignmentRead]
    total: int


class SubmissionWrite(AssignmentRequest):
    client_request_id: UUID
    # Whitespace is kept: indentation in code or lists is part of the student's answer.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    text: str = Field(min_length=1, max_length=MAX_SUBMISSION_CHARS)

    @field_validator("text")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("text must not be blank.")
        return value


class CriterionGradeWrite(AssignmentRequest):
    criterion_id: str = Field(min_length=1, max_length=40)
    points: int = Field(ge=0, le=100)
    feedback: str | None = Field(default=None, max_length=5_000)


class GradeWrite(AssignmentRequest):
    criteria: list[CriterionGradeWrite] = Field(min_length=1, max_length=MAX_CRITERIA)
    overall_feedback: str | None = Field(default=None, max_length=10_000)


class CriterionGrade(BaseModel):
    criterion_id: str
    points: int
    max_points: int
    feedback: str | None


class Grade(BaseModel):
    criteria: list[CriterionGrade]
    overall_feedback: str | None
    total_points: int
    max_points: int
    graded_at: datetime
    approved_at: datetime | None


class StudentSubmissionRead(BaseModel):
    id: UUID
    assignment_id: UUID
    text: str
    submitted_at: datetime
    updated_at: datetime
    status: Literal["submitted", "graded"]  # the provisional grade stays hidden until approved
    grade: Grade | None


class TeacherSubmissionRead(BaseModel):
    id: UUID
    assignment_id: UUID
    text: str
    submitted_at: datetime
    updated_at: datetime
    status: Literal["submitted", "pending_approval", "approved"]
    grade: Grade | None


class RosterStudent(BaseModel):
    user_id: UUID
    display_name: str


class RosterItem(BaseModel):
    student: RosterStudent
    submission: TeacherSubmissionRead | None


class Roster(BaseModel):
    items: list[RosterItem]
    total: int
    ai_suggestions_enabled: bool = False  # whether the grading screen may offer AI suggestions


class AiCriterionSuggestion(BaseModel):
    criterion_id: str
    points: int
    max_points: int
    rationale: str


class AiGradeSuggestionRead(BaseModel):
    """An AI suggestion for the teacher. Never a grade, never shown to the student."""

    id: UUID
    submission_id: UUID
    state: Literal["suggested", "failed"]
    criteria: list[AiCriterionSuggestion] | None
    total_points: int | None
    overall_rationale: str | None
    error_code: str | None
    model: str | None
    prompt_version: str | None
    created_at: datetime
    stale: bool  # the student changed the text after this suggestion was made
    label: str
