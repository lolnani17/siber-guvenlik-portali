from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CourseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    code: str = Field(min_length=1, max_length=50)
    term: str = Field(min_length=1, max_length=50)
    title: str = Field(min_length=1, max_length=200)


class CourseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    code: str | None = Field(default=None, min_length=1, max_length=50)
    term: str | None = Field(default=None, min_length=1, max_length=50)
    title: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def validate_changes(self) -> "CourseUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one course field must be provided.")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Course fields cannot be null.")
        return self


class CourseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    term: str
    title: str
    created_at: datetime
    updated_at: datetime


class CourseList(BaseModel):
    items: list[CourseRead]
    total: int
    limit: int
    offset: int


class EnrollmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_user_id: UUID


class EnrollmentRead(BaseModel):
    id: UUID
    course_id: UUID
    student_user_id: UUID
    enrolled_at: datetime


class EnrolledStudentRead(BaseModel):
    student_user_id: UUID
    display_name: str
    enrolled_at: datetime


class EnrollmentList(BaseModel):
    items: list[EnrolledStudentRead]
    total: int
    limit: int
    offset: int
