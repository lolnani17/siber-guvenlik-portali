from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class QuizRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PracticeDifficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class PracticeQuizGenerateRequest(QuizRequest):
    client_request_id: UUID
    topic: str = Field(min_length=2, max_length=200)
    difficulty: PracticeDifficulty
    question_count: int = Field(ge=5, le=20)

    @model_validator(mode="after")
    def allowed_question_count(self) -> "PracticeQuizGenerateRequest":
        if self.question_count not in {5, 10, 20}:
            raise ValueError("question_count must be 5, 10, or 20.")
        return self


class GeneratedOption(QuizRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    id: str = Field(min_length=1, max_length=36, pattern=r"^[A-Za-z0-9_-]+$")
    text: str = Field(min_length=1, max_length=2000)


class GeneratedSourceEvidence(QuizRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    document_id: UUID
    chunk_id: UUID
    evidence_quote: str = Field(min_length=20, max_length=1000)


class GeneratedPracticeQuestion(QuizRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    prompt: str = Field(min_length=1, max_length=5000)
    options: list[GeneratedOption] = Field(min_length=4, max_length=4)
    correct_option_id: str = Field(min_length=1, max_length=36)
    explanation: str = Field(min_length=1, max_length=5000)
    topic: str = Field(min_length=2, max_length=200)
    difficulty: PracticeDifficulty
    sources: list[GeneratedSourceEvidence] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def validate_mcq(self) -> "GeneratedPracticeQuestion":
        option_ids = [option.id for option in self.options]
        if len(set(option_ids)) != 4 or self.correct_option_id not in option_ids:
            raise ValueError("Generated MCQ must have four distinct options and one correct option.")
        source_ids = [(source.document_id, source.chunk_id) for source in self.sources]
        if len(set(source_ids)) != len(source_ids):
            raise ValueError("Generated source references must be unique.")
        return self


class GeneratedPracticeQuiz(QuizRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    questions: list[GeneratedPracticeQuestion]


class PracticeQuizQuestionRead(BaseModel):
    id: UUID
    position: int
    prompt: str
    topic: str
    difficulty: PracticeDifficulty
    options: list[OptionRead]
    sources: list[QuestionSourceRead]


class PracticeQuizRead(BaseModel):
    id: UUID
    course_id: UUID
    mode: QuizMode
    status: QuizStatus
    topic: str
    difficulty: PracticeDifficulty
    question_count: int
    questions: list[PracticeQuizQuestionRead]
    created_at: datetime


class PracticeQuizList(BaseModel):
    items: list[PracticeQuizRead]
    total: int
    limit: int
    offset: int


class PracticeAttemptListItem(BaseModel):
    id: UUID
    quiz_id: UUID
    status: str
    started_at: datetime
    submitted_at: datetime | None
    score_points: int | None
    max_points: int | None
    score_percent: Decimal | None


class PracticeAttemptList(BaseModel):
    items: list[PracticeAttemptListItem]
    total: int
    limit: int
    offset: int


class QuizStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class QuizMode(StrEnum):
    TEACHER = "teacher"
    PRACTICE = "practice"


class AnswerVisibility(StrEnum):
    AFTER_SUBMISSION = "after_submission"
    AFTER_CLOSE = "after_close"
    NEVER = "never"


class OptionCreate(QuizRequest):
    id: str = Field(min_length=1, max_length=36, pattern=r"^[A-Za-z0-9_-]+$")
    text: str = Field(min_length=1, max_length=2000)


class QuestionCreate(QuizRequest):
    prompt: str = Field(min_length=1, max_length=5000)
    options: list[OptionCreate] = Field(min_length=4, max_length=4)
    correct_option_id: str = Field(min_length=1, max_length=36)
    explanation: str | None = Field(default=None, max_length=5000)

    @model_validator(mode="after")
    def validate_options(self) -> "QuestionCreate":
        keys = [option.id for option in self.options]
        if len(set(keys)) != 4:
            raise ValueError("Each question must have four distinct option IDs.")
        if self.correct_option_id not in keys:
            raise ValueError("correct_option_id must match one of the question options.")
        return self


class QuizCreate(QuizRequest):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    attempt_limit: int = Field(default=1, ge=1, le=100)
    answer_visibility: AnswerVisibility = AnswerVisibility.AFTER_SUBMISSION
    opens_at: datetime | None = None
    closes_at: datetime | None = None
    questions: list[QuestionCreate] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_window(self) -> "QuizCreate":
        for field_name in ("opens_at", "closes_at"):
            value = getattr(self, field_name)
            if value is not None and value.tzinfo is None:
                raise ValueError(f"{field_name} must include a timezone.")
        if self.opens_at and self.closes_at and self.closes_at <= self.opens_at:
            raise ValueError("closes_at must be later than opens_at.")
        if self.answer_visibility == AnswerVisibility.AFTER_CLOSE and self.closes_at is None:
            raise ValueError("closes_at is required when answer_visibility is after_close.")
        return self


class QuizUpdate(QuizRequest):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    attempt_limit: int | None = Field(default=None, ge=1, le=100)
    answer_visibility: AnswerVisibility | None = None
    opens_at: datetime | None = None
    closes_at: datetime | None = None
    questions: list[QuestionCreate] | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_changes(self) -> "QuizUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one quiz field must be provided.")
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("title cannot be null.")
        if "answer_visibility" in self.model_fields_set and self.answer_visibility is None:
            raise ValueError("answer_visibility cannot be null.")
        if self.opens_at and self.closes_at and self.closes_at <= self.opens_at:
            raise ValueError("closes_at must be later than opens_at.")
        for field_name in ("opens_at", "closes_at"):
            value = getattr(self, field_name)
            if value is not None and value.tzinfo is None:
                raise ValueError(f"{field_name} must include a timezone.")
        if "attempt_limit" in self.model_fields_set and self.attempt_limit is None:
            raise ValueError("attempt_limit cannot be null.")
        return self


class OptionRead(BaseModel):
    id: str
    text: str


class QuestionSourceRead(BaseModel):
    document_id: UUID
    chunk_id: UUID
    title: str
    section: str | None
    page: int | None


class QuestionStudentRead(BaseModel):
    id: UUID
    position: int
    prompt: str
    options: list[OptionRead]
    sources: list[QuestionSourceRead] = Field(default_factory=list)


class QuestionTeacherRead(QuestionStudentRead):
    correct_option_id: str
    explanation: str | None


class QuizStudentRead(BaseModel):
    id: UUID
    course_id: UUID
    title: str
    description: str | None
    mode: QuizMode
    status: QuizStatus
    attempt_limit: int | None
    answer_visibility: AnswerVisibility
    opens_at: datetime | None
    closes_at: datetime | None
    questions: list[QuestionStudentRead]
    created_at: datetime
    updated_at: datetime


class QuizTeacherRead(QuizStudentRead):
    created_by_user_id: UUID
    questions: list[QuestionTeacherRead]


class QuizListItem(BaseModel):
    id: UUID
    course_id: UUID
    title: str
    mode: QuizMode
    status: QuizStatus
    attempt_limit: int | None
    opens_at: datetime | None
    closes_at: datetime | None
    created_at: datetime


class QuizList(BaseModel):
    items: list[QuizListItem]
    total: int
    limit: int
    offset: int


class AttemptStartRequest(QuizRequest):
    client_request_id: UUID


class AttemptAnswer(QuizRequest):
    question_id: UUID
    selected_option_id: str = Field(min_length=1, max_length=36)


class AnswersUpdate(QuizRequest):
    answers: list[AttemptAnswer] = Field(max_length=100)

    @model_validator(mode="after")
    def unique_questions(self) -> "AnswersUpdate":
        ids = [answer.question_id for answer in self.answers]
        if len(set(ids)) != len(ids):
            raise ValueError("A question may appear only once in answers.")
        return self


class AttemptSubmitRequest(QuizRequest):
    client_request_id: UUID


class AttemptAnswerRead(BaseModel):
    question_id: UUID
    selected_option_id: str | None
    correct_option_id: str | None = None
    is_correct: bool | None = None
    explanation: str | None = None


class QuizAttemptRead(BaseModel):
    id: UUID
    quiz_id: UUID
    mode: QuizMode
    status: str
    started_at: datetime
    submitted_at: datetime | None
    score_points: int | None
    max_points: int | None
    score_percent: Decimal | None
    questions: list[QuestionStudentRead]
    answers: list[AttemptAnswerRead]


class TeacherAttemptRead(BaseModel):
    id: UUID
    quiz_id: UUID
    student_user_id: UUID
    status: str
    started_at: datetime
    submitted_at: datetime | None
    score_points: int | None
    max_points: int | None
    score_percent: Decimal | None


class TeacherAttemptList(BaseModel):
    items: list[TeacherAttemptRead]
    total: int
    limit: int
    offset: int
