"""Assignments (M3): a teacher's text assignment with a rubric, and one submission per student.

The grade lives on the submission row: a teacher's provisional rubric grade
(`pending_approval`) becomes the official, student-visible grade only when the owning teacher
approves it (`approved`). Nothing here is ever written by an AI.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Assignment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "assignments"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'published')", name="ck_assignments_status"),
        CheckConstraint("max_points > 0", name="ck_assignments_max_points"),
        Index("ix_assignments_course_status", "course_id", "status"),
    )

    course_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("courses.id", ondelete="RESTRICT"), nullable=False
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    instructions: Mapped[str] = mapped_column(Text, nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft", server_default="draft")
    # [{"criterion_id", "description", "max_points"}], validated by the service; fixed after the
    # first submission so every student is graded against the same rubric.
    rubric: Mapped[list[dict]] = mapped_column(JSONB, nullable=False)
    max_points: Mapped[int] = mapped_column(Integer, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    submissions: Mapped[list["AssignmentSubmission"]] = relationship(back_populates="assignment")


class AssignmentSubmission(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "assignment_submissions"
    __table_args__ = (
        UniqueConstraint("assignment_id", "student_user_id", name="uq_assignment_submissions_student"),
        CheckConstraint(
            "status IN ('submitted', 'pending_approval', 'approved')",
            name="ck_assignment_submissions_status",
        ),
        CheckConstraint(
            "status = 'submitted' OR (grade_criteria IS NOT NULL AND total_points IS NOT NULL"
            " AND graded_at IS NOT NULL)",
            name="ck_assignment_submissions_graded",
        ),
        CheckConstraint(
            "status <> 'approved' OR (approved_at IS NOT NULL AND approved_by_user_id IS NOT NULL)",
            name="ck_assignment_submissions_approved",
        ),
        Index("ix_assignment_submissions_assignment", "assignment_id", "status"),
    )

    assignment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("assignments.id", ondelete="RESTRICT"), nullable=False
    )
    student_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # Idempotency of the last write: same key + same text replays, same key + other text is 409.
    client_request_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="submitted", server_default="submitted"
    )
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Teacher rubric grade: [{"criterion_id", "points", "max_points", "feedback"}].
    grade_criteria: Mapped[list[dict] | None] = mapped_column(JSONB, nullable=True)
    overall_feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_points: Mapped[int | None] = mapped_column(Integer, nullable=True)
    graded_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    graded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    assignment: Mapped[Assignment] = relationship(back_populates="submissions")


class AssignmentAiSuggestion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An AI rubric suggestion for one submission, kept apart from the teacher's grade.

    It never changes the grade or its approval, and is never shown to the student. Each request
    adds a row; the newest one is the current suggestion.
    """

    __tablename__ = "assignment_ai_suggestions"
    __table_args__ = (
        CheckConstraint("state IN ('suggested', 'failed')", name="ck_assignment_ai_suggestions_state"),
        CheckConstraint(
            "state = 'failed' OR (criteria IS NOT NULL AND total_points IS NOT NULL)",
            name="ck_assignment_ai_suggestions_suggested",
        ),
        Index("ix_assignment_ai_suggestions_submission", "submission_id", "created_at"),
    )

    submission_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("assignment_submissions.id", ondelete="CASCADE"), nullable=False
    )
    requested_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    # [{"criterion_id", "points", "max_points", "rationale"}]
    criteria: Mapped[list[dict] | None] = mapped_column(JSONB, nullable=True)
    total_points: Mapped[int | None] = mapped_column(Integer, nullable=True)
    overall_rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # Hash of the submission text that was assessed: a later edit makes the suggestion stale.
    text_hash: Mapped[str] = mapped_column(String(64), nullable=False)
