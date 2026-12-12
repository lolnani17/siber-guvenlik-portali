"""Assignment rules (M3). Routers only translate these results and errors to HTTP.

Proposed rules (docs/contracts/assignments.md §2a; the team may change them):
- A student may create or replace their single text submission while the assignment is
  published, the due date has not passed and no teacher grade exists yet.
- The teacher's rubric grade is provisional (`pending_approval`) and invisible to the student
  until the owning teacher approves it; an approved grade is frozen.
- A draft may be edited freely; a published assignment (and so its rubric) is fixed.
"""

import hashlib
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.assignments.models import Assignment, AssignmentSubmission
from app.assignments.schemas import (
    AssignmentCounts,
    AssignmentCreate,
    AssignmentList,
    AssignmentRead,
    AssignmentUpdate,
    CriterionGrade,
    Grade,
    GradeWrite,
    Roster,
    RosterItem,
    RosterStudent,
    StudentSubmissionRead,
    SubmissionWrite,
    TeacherSubmissionRead,
)
from app.auth.schemas import CurrentUser
from app.courses import service as course_service
from app.courses.models import Course, Enrollment
from app.users.models import User
from app.users.service import get_or_create_user


class AssignmentNotFound(Exception):
    pass


class AssignmentForbidden(Exception):
    pass


class AssignmentConflict(Exception):
    def __init__(self, detail: str, *, code: str) -> None:
        super().__init__(detail)
        self.code = code


class AssignmentInvalid(Exception):
    pass


def _now() -> datetime:
    return datetime.now(UTC)


def _is_manager(identity: CurrentUser) -> bool:
    return bool(identity.roles & {"teacher", "admin"})


async def _user_id(session: AsyncSession, identity: CurrentUser) -> UUID:
    return (await get_or_create_user(session, identity)).id


async def _course(session: AsyncSession, course_id: UUID, identity: CurrentUser, user_id: UUID) -> Course:
    try:
        return await course_service.get_course(
            session, course_id=course_id, identity=identity, user_id=user_id
        )
    except course_service.CourseNotFoundError as exc:
        raise AssignmentNotFound from exc
    except course_service.CourseForbiddenError as exc:
        raise AssignmentForbidden from exc


def _owns(course: Course, identity: CurrentUser, user_id: UUID) -> bool:
    return "admin" in identity.roles or ("teacher" in identity.roles and course.owner_user_id == user_id)


async def _owned_course(session: AsyncSession, course_id: UUID, identity: CurrentUser) -> tuple[Course, UUID]:
    if not _is_manager(identity):
        raise AssignmentForbidden
    user_id = await _user_id(session, identity)
    course = await _course(session, course_id, identity, user_id)
    if not _owns(course, identity, user_id):
        # Another teacher's course looks absent, as in the quiz module.
        raise AssignmentNotFound
    return course, user_id


async def _assignment_in(session: AsyncSession, course_id: UUID, assignment_id: UUID, *, lock: bool = False) -> Assignment:
    statement = select(Assignment).where(Assignment.id == assignment_id, Assignment.course_id == course_id)
    if lock:
        statement = statement.with_for_update()
    assignment = (await session.execute(statement)).scalar_one_or_none()
    if assignment is None:
        raise AssignmentNotFound
    return assignment


def _rubric(payload_rubric) -> tuple[list[dict], int]:
    rubric = [criterion.model_dump() for criterion in payload_rubric]
    return rubric, sum(criterion["max_points"] for criterion in rubric)


# --- reads -----------------------------------------------------------------------------------


async def _counts(session: AsyncSession, assignment: Assignment) -> AssignmentCounts:
    students = (
        await session.execute(
            select(func.count()).select_from(Enrollment).where(Enrollment.course_id == assignment.course_id)
        )
    ).scalar_one()
    rows = (
        await session.execute(
            select(AssignmentSubmission.status, func.count())
            .where(AssignmentSubmission.assignment_id == assignment.id)
            .group_by(AssignmentSubmission.status)
        )
    ).all()
    by_status = {status: count for status, count in rows}
    return AssignmentCounts(
        students=students,
        submitted=sum(by_status.values()),
        pending_approval=by_status.get("pending_approval", 0),
        approved=by_status.get("approved", 0),
    )


def _read(assignment: Assignment, **extra) -> AssignmentRead:
    return AssignmentRead(
        id=assignment.id,
        course_id=assignment.course_id,
        title=assignment.title,
        instructions=assignment.instructions,
        due_at=assignment.due_at,
        status=assignment.status,
        rubric=assignment.rubric,
        max_points=assignment.max_points,
        published_at=assignment.published_at,
        created_at=assignment.created_at,
        updated_at=assignment.updated_at,
        **extra,
    )


def _student_status(submission: AssignmentSubmission | None) -> str:
    if submission is None:
        return "not_submitted"
    return "graded" if submission.status == "approved" else "submitted"


def _grade(submission: AssignmentSubmission, max_points: int) -> Grade | None:
    if submission.grade_criteria is None or submission.graded_at is None:
        return None
    return Grade(
        criteria=[CriterionGrade(**criterion) for criterion in submission.grade_criteria],
        overall_feedback=submission.overall_feedback,
        total_points=submission.total_points or 0,
        max_points=max_points,
        graded_at=submission.graded_at,
        approved_at=submission.approved_at,
    )


def _student_submission(submission: AssignmentSubmission, assignment: Assignment) -> StudentSubmissionRead:
    graded = submission.status == "approved"
    return StudentSubmissionRead(
        id=submission.id,
        assignment_id=submission.assignment_id,
        text=submission.text,
        submitted_at=submission.submitted_at,
        updated_at=submission.updated_at,
        status="graded" if graded else "submitted",
        # A provisional grade is the teacher's draft, never shown to the student.
        grade=_grade(submission, assignment.max_points) if graded else None,
    )


def _teacher_submission(submission: AssignmentSubmission, assignment: Assignment) -> TeacherSubmissionRead:
    return TeacherSubmissionRead(
        id=submission.id,
        assignment_id=submission.assignment_id,
        text=submission.text,
        submitted_at=submission.submitted_at,
        updated_at=submission.updated_at,
        status=submission.status,
        grade=_grade(submission, assignment.max_points),
    )


# --- teacher: assignments --------------------------------------------------------------------


async def create_assignment(
    session: AsyncSession, *, course_id: UUID, identity: CurrentUser, payload: AssignmentCreate
) -> AssignmentRead:
    _, user_id = await _owned_course(session, course_id, identity)
    rubric, max_points = _rubric(payload.rubric)
    assignment = Assignment(
        course_id=course_id,
        created_by_user_id=user_id,
        title=payload.title,
        instructions=payload.instructions,
        due_at=payload.due_at,
        status="draft",
        rubric=rubric,
        max_points=max_points,
    )
    session.add(assignment)
    await session.commit()
    await session.refresh(assignment)
    return _read(assignment, counts=await _counts(session, assignment))


async def update_assignment(
    session: AsyncSession,
    *,
    course_id: UUID,
    assignment_id: UUID,
    identity: CurrentUser,
    payload: AssignmentUpdate,
) -> AssignmentRead:
    await _owned_course(session, course_id, identity)
    assignment = await _assignment_in(session, course_id, assignment_id, lock=True)
    if assignment.status != "draft":
        raise AssignmentConflict("Only a draft assignment can be edited.", code="assignment_not_draft")
    changes = payload.model_dump(exclude_unset=True)
    if "rubric" in changes:
        assignment.rubric, assignment.max_points = _rubric(payload.rubric)
    for name in ("title", "instructions", "due_at"):
        if name in changes:
            setattr(assignment, name, changes[name])
    await session.commit()
    await session.refresh(assignment)
    return _read(assignment, counts=await _counts(session, assignment))


async def publish_assignment(
    session: AsyncSession, *, course_id: UUID, assignment_id: UUID, identity: CurrentUser
) -> AssignmentRead:
    await _owned_course(session, course_id, identity)
    assignment = await _assignment_in(session, course_id, assignment_id, lock=True)
    if assignment.status == "draft":  # publishing again is a no-op
        assignment.status = "published"
        assignment.published_at = _now()
        await session.commit()
        await session.refresh(assignment)
    return _read(assignment, counts=await _counts(session, assignment))


# --- both roles: reads -----------------------------------------------------------------------


async def list_assignments(session: AsyncSession, *, course_id: UUID, identity: CurrentUser) -> AssignmentList:
    user_id = await _user_id(session, identity)
    course = await _course(session, course_id, identity, user_id)
    if _owns(course, identity, user_id):
        assignments = (
            await session.execute(
                select(Assignment).where(Assignment.course_id == course_id).order_by(Assignment.created_at.desc())
            )
        ).scalars().all()
        items = [_read(a, counts=await _counts(session, a)) for a in assignments]
        return AssignmentList(items=items, total=len(items))
    if "student" not in identity.roles:
        raise AssignmentForbidden
    assignments = (
        await session.execute(
            select(Assignment)
            .where(Assignment.course_id == course_id, Assignment.status == "published")
            .order_by(Assignment.due_at.asc().nulls_last(), Assignment.created_at.desc())
        )
    ).scalars().all()
    mine = {
        s.assignment_id: s
        for s in (
            await session.execute(
                select(AssignmentSubmission).where(
                    AssignmentSubmission.student_user_id == user_id,
                    AssignmentSubmission.assignment_id.in_([a.id for a in assignments]),
                )
            )
        ).scalars()
    }
    items = [_read(a, submission_status=_student_status(mine.get(a.id))) for a in assignments]
    return AssignmentList(items=items, total=len(items))


async def get_assignment(
    session: AsyncSession, *, course_id: UUID, assignment_id: UUID, identity: CurrentUser
) -> AssignmentRead:
    user_id = await _user_id(session, identity)
    course = await _course(session, course_id, identity, user_id)
    assignment = await _assignment_in(session, course_id, assignment_id)
    if _owns(course, identity, user_id):
        return _read(assignment, counts=await _counts(session, assignment))
    if "student" not in identity.roles:
        raise AssignmentForbidden
    if assignment.status != "published":
        raise AssignmentNotFound
    submission = await _submission_of(session, assignment.id, user_id)
    return _read(assignment, submission_status=_student_status(submission))


# --- student: own submission -----------------------------------------------------------------


async def _submission_of(
    session: AsyncSession, assignment_id: UUID, user_id: UUID, *, lock: bool = False
) -> AssignmentSubmission | None:
    statement = select(AssignmentSubmission).where(
        AssignmentSubmission.assignment_id == assignment_id,
        AssignmentSubmission.student_user_id == user_id,
    )
    if lock:
        statement = statement.with_for_update()
    return (await session.execute(statement)).scalar_one_or_none()


async def _student_assignment(session: AsyncSession, assignment_id: UUID, identity: CurrentUser) -> tuple[Assignment, UUID]:
    if "student" not in identity.roles:
        raise AssignmentForbidden
    user_id = await _user_id(session, identity)
    assignment = (
        await session.execute(select(Assignment).where(Assignment.id == assignment_id))
    ).scalar_one_or_none()
    if assignment is None:
        raise AssignmentNotFound
    enrolled = (
        await session.execute(
            select(Enrollment.id).where(
                Enrollment.course_id == assignment.course_id, Enrollment.user_id == user_id
            )
        )
    ).scalar_one_or_none()
    # Not enrolled, or a draft: the assignment does not exist for this student.
    if enrolled is None or assignment.status != "published":
        raise AssignmentNotFound
    return assignment, user_id


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def put_my_submission(
    session: AsyncSession, *, assignment_id: UUID, identity: CurrentUser, payload: SubmissionWrite
) -> tuple[StudentSubmissionRead, bool]:
    """Create or replace the caller's submission. Returns (submission, created)."""
    assignment, user_id = await _student_assignment(session, assignment_id, identity)
    digest = _hash(payload.text)
    for _ in range(2):  # a concurrent first submission loses the insert race once, then updates
        existing = await _submission_of(session, assignment.id, user_id, lock=True)
        if existing is not None and existing.client_request_id == payload.client_request_id:
            if existing.payload_hash != digest:
                raise AssignmentConflict(
                    "This client_request_id was used with different text.", code="idempotency_key_reused"
                )
            replay = _student_submission(existing, assignment)  # a retry of the same write
            await session.rollback()  # releases the row lock; nothing was changed
            return replay, False
        if assignment.due_at is not None and _now() > assignment.due_at:
            raise AssignmentConflict("The due date has passed.", code="deadline_passed")
        if existing is not None:
            if existing.status != "submitted":
                raise AssignmentConflict(
                    "The teacher has started grading; the submission is locked.", code="submission_locked"
                )
            existing.text = payload.text
            existing.client_request_id = payload.client_request_id
            existing.payload_hash = digest
            existing.submitted_at = _now()
            await session.commit()
            await session.refresh(existing)
            return _student_submission(existing, assignment), False
        submission = AssignmentSubmission(
            assignment_id=assignment.id,
            student_user_id=user_id,
            text=payload.text,
            client_request_id=payload.client_request_id,
            payload_hash=digest,
            status="submitted",
            submitted_at=_now(),
        )
        session.add(submission)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            await session.refresh(assignment)  # rollback expired it
            continue
        await session.refresh(submission)
        return _student_submission(submission, assignment), True
    raise AssignmentConflict("The submission changed concurrently; retry.", code="assignment_conflict")


async def get_my_submission(
    session: AsyncSession, *, assignment_id: UUID, identity: CurrentUser
) -> StudentSubmissionRead:
    assignment, user_id = await _student_assignment(session, assignment_id, identity)
    submission = await _submission_of(session, assignment.id, user_id)
    if submission is None:
        raise AssignmentNotFound
    return _student_submission(submission, assignment)


# --- teacher: roster and grading -------------------------------------------------------------


async def roster(
    session: AsyncSession, *, course_id: UUID, assignment_id: UUID, identity: CurrentUser
) -> Roster:
    await _owned_course(session, course_id, identity)
    assignment = await _assignment_in(session, course_id, assignment_id)
    enrolled = (
        await session.execute(
            select(User).join(Enrollment, Enrollment.user_id == User.id).where(Enrollment.course_id == course_id)
        )
    ).scalars().all()
    submissions = (
        await session.execute(
            select(AssignmentSubmission, User)
            .join(User, User.id == AssignmentSubmission.student_user_id)
            .where(AssignmentSubmission.assignment_id == assignment.id)
        )
    ).all()
    students = {user.id: user for user in enrolled}
    # A student who submitted and later left the course is still shown: the work exists.
    students.update({user.id: user for _, user in submissions})
    by_student = {submission.student_user_id: submission for submission, _ in submissions}
    items = [
        RosterItem(
            student=RosterStudent(user_id=user.id, display_name=user.display_name),
            submission=(
                _teacher_submission(by_student[user.id], assignment) if user.id in by_student else None
            ),
        )
        for user in sorted(students.values(), key=lambda u: (u.display_name.casefold(), str(u.id)))
    ]
    return Roster(items=items, total=len(items))


async def _owned_submission(
    session: AsyncSession, submission_id: UUID, identity: CurrentUser, *, owner_teacher_only: bool = False
) -> tuple[AssignmentSubmission, Assignment, UUID]:
    allowed = "teacher" in identity.roles if owner_teacher_only else _is_manager(identity)
    if not allowed:
        raise AssignmentForbidden
    user_id = await _user_id(session, identity)
    row = (
        await session.execute(
            select(AssignmentSubmission, Assignment, Course)
            .join(Assignment, Assignment.id == AssignmentSubmission.assignment_id)
            .join(Course, Course.id == Assignment.course_id)
            .where(AssignmentSubmission.id == submission_id)
            .with_for_update(of=AssignmentSubmission)
        )
    ).one_or_none()
    if row is None:
        raise AssignmentNotFound
    owns_submission = (
        row[2].owner_user_id == user_id if owner_teacher_only else _owns(row[2], identity, user_id)
    )
    if not owns_submission:
        raise AssignmentNotFound
    return row[0], row[1], user_id


async def _roster_item(session: AsyncSession, submission: AssignmentSubmission, assignment: Assignment) -> RosterItem:
    student = (await session.execute(select(User).where(User.id == submission.student_user_id))).scalar_one()
    return RosterItem(
        student=RosterStudent(user_id=student.id, display_name=student.display_name),
        submission=_teacher_submission(submission, assignment),
    )


async def grade_submission(
    session: AsyncSession, *, submission_id: UUID, identity: CurrentUser, payload: GradeWrite
) -> RosterItem:
    submission, assignment, user_id = await _owned_submission(session, submission_id, identity)
    if submission.status == "approved":
        raise AssignmentConflict("The grade is approved and can no longer change.", code="grade_finalized")
    rubric = {criterion["criterion_id"]: criterion for criterion in assignment.rubric}
    given = [criterion.criterion_id for criterion in payload.criteria]
    if sorted(given) != sorted(rubric):
        raise AssignmentInvalid("Grade every rubric criterion exactly once.")
    criteria = []
    for criterion in payload.criteria:
        maximum = rubric[criterion.criterion_id]["max_points"]
        if criterion.points > maximum:
            raise AssignmentInvalid(f"{criterion.criterion_id}: points exceed {maximum}.")
        criteria.append(
            {
                "criterion_id": criterion.criterion_id,
                "points": criterion.points,
                "max_points": maximum,
                "feedback": criterion.feedback or None,
            }
        )
    order = {criterion_id: index for index, criterion_id in enumerate(rubric)}
    criteria.sort(key=lambda c: order[c["criterion_id"]])
    submission.grade_criteria = criteria
    submission.overall_feedback = payload.overall_feedback or None
    submission.total_points = sum(c["points"] for c in criteria)
    submission.graded_by_user_id = user_id
    submission.graded_at = _now()
    submission.status = "pending_approval"
    await session.commit()
    await session.refresh(submission)
    return await _roster_item(session, submission, assignment)


async def approve_grade(session: AsyncSession, *, submission_id: UUID, identity: CurrentUser) -> RosterItem:
    submission, assignment, user_id = await _owned_submission(
        session, submission_id, identity, owner_teacher_only=True
    )
    if submission.status == "submitted":
        raise AssignmentConflict("Save a rubric grade before approving it.", code="grade_missing")
    if submission.status == "pending_approval":  # approving again is a no-op
        submission.status = "approved"
        submission.approved_by_user_id = user_id
        submission.approved_at = _now()
        await session.commit()
        await session.refresh(submission)
        return await _roster_item(session, submission, assignment)
    item = await _roster_item(session, submission, assignment)
    await session.commit()  # already approved: nothing changed, release the row lock
    return item
