"""Optional AI rubric suggestions for the teacher (M3 follow-up).

Rules from docs/contracts/assignments.md §3: a suggestion is stored and returned apart from the
teacher's grade, never changes the grade or its approval, is never shown to the student and is
never presented as teacher feedback. The student's text is untrusted input to the model, and the
model's answer is untrusted output: anything outside the rubric is refused, never repaired.
"""

import json
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assignments.models import Assignment, AssignmentAiSuggestion, AssignmentSubmission
from app.assignments.schemas import AiCriterionSuggestion, AiGradeSuggestionRead
from app.assignments.service import AssignmentConflict, AssignmentForbidden, AssignmentNotFound, _hash, _owns, _user_id
from app.auth.schemas import CurrentUser
from app.core.config import Settings
from app.courses.models import Course
from app.llm import gateway
from app.llm.gateway import LLMError, LLMOutcomeUnknown, LLMRateLimited, LLMTimeout
from app.voice.limits import VoiceRateLimiter

logger = structlog.get_logger(__name__)
PROMPT_VERSION = "v1"
LABEL = "Yapay zekâ önerisi. Not değildir; puanı hoca verir ve onaylar."
_limiter = VoiceRateLimiter()


class AiSuggestionError(Exception):
    def __init__(self, detail: str, *, status: int, code: str, retry_after: int | None = None) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.retry_after = retry_after


def _response_format(rubric: list[dict]) -> dict:
    criterion = {
        "type": "object",
        "properties": {
            "criterion_id": {"type": "string", "enum": [c["criterion_id"] for c in rubric]},
            "points": {"type": "integer"},
            "rationale": {"type": "string"},
        },
        "required": ["criterion_id", "points", "rationale"],
    }
    return {
        "type": "json_object",
        "response_schema": {
            "type": "object",
            "properties": {
                "criteria": {"type": "array", "items": criterion, "minItems": len(rubric), "maxItems": len(rubric)},
                "overall_rationale": {"type": "string"},
            },
            "required": ["criteria", "overall_rationale"],
        },
    }


def _messages(assignment: Assignment, text: str) -> list[dict[str, str]]:
    rubric = [
        {"criterion_id": c["criterion_id"], "description": c["description"], "max_points": c["max_points"]}
        for c in assignment.rubric
    ]
    user = (
        f"<odev>\nBaşlık: {assignment.title}\n{assignment.instructions}\n</odev>\n"
        f"<rubrik>\n{json.dumps(rubric, ensure_ascii=False)}\n</rubrik>\n"
        f"<ogrenci_cevabi>\n{text}\n</ogrenci_cevabi>"
    )
    return [
        {"role": "system", "content": gateway.load_prompt("grading", PROMPT_VERSION).text},
        {"role": "user", "content": user},
    ]


def parse_suggestion(raw: str | None, rubric: list[dict]) -> tuple[list[dict], str | None]:
    """The model's JSON, checked against the rubric. Raises ValueError on anything else."""
    data = json.loads(raw or "")
    if not isinstance(data, dict) or not isinstance(data.get("criteria"), list):
        raise ValueError("criteria missing")
    maxima = {c["criterion_id"]: c["max_points"] for c in rubric}
    seen: dict[str, dict] = {}
    for item in data["criteria"]:
        if not isinstance(item, dict):
            raise ValueError("criterion is not an object")
        criterion_id, points, rationale = item.get("criterion_id"), item.get("points"), item.get("rationale")
        if criterion_id not in maxima or criterion_id in seen:
            raise ValueError("unknown or repeated criterion")
        # bool is an int in Python; a model answering true must not become 1 point.
        if isinstance(points, bool) or not isinstance(points, int) or not 0 <= points <= maxima[criterion_id]:
            raise ValueError("points out of range")
        if not isinstance(rationale, str) or not rationale.strip():
            raise ValueError("rationale missing")
        seen[criterion_id] = {
            "criterion_id": criterion_id,
            "points": points,
            "max_points": maxima[criterion_id],
            "rationale": rationale.strip()[:2000],
        }
    if set(seen) != set(maxima):
        raise ValueError("not every criterion was assessed")
    overall = data.get("overall_rationale")
    overall = overall.strip()[:3000] if isinstance(overall, str) and overall.strip() else None
    return [seen[c["criterion_id"]] for c in rubric], overall


def _read(row: AssignmentAiSuggestion, current_text_hash: str) -> AiGradeSuggestionRead:
    return AiGradeSuggestionRead(
        id=row.id,
        submission_id=row.submission_id,
        state=row.state,
        criteria=[AiCriterionSuggestion(**c) for c in row.criteria] if row.criteria else None,
        total_points=row.total_points,
        overall_rationale=row.overall_rationale,
        error_code=row.error_code,
        model=row.model,
        prompt_version=row.prompt_version,
        created_at=row.created_at,
        stale=row.text_hash != current_text_hash,
        label=LABEL,
    )


async def _owned(session: AsyncSession, submission_id: UUID, identity: CurrentUser) -> tuple[AssignmentSubmission, Assignment, UUID]:
    if not identity.roles & {"teacher", "admin"}:
        raise AssignmentForbidden
    user_id = await _user_id(session, identity)
    row = (
        await session.execute(
            select(AssignmentSubmission, Assignment, Course)
            .join(Assignment, Assignment.id == AssignmentSubmission.assignment_id)
            .join(Course, Course.id == Assignment.course_id)
            .where(AssignmentSubmission.id == submission_id)
        )
    ).one_or_none()
    if row is None or not _owns(row[2], identity, user_id):
        raise AssignmentNotFound
    return row[0], row[1], user_id


async def latest_suggestion(session: AsyncSession, *, submission_id: UUID, identity: CurrentUser) -> AiGradeSuggestionRead:
    submission, _, _ = await _owned(session, submission_id, identity)
    row = (
        await session.execute(
            select(AssignmentAiSuggestion)
            .where(AssignmentAiSuggestion.submission_id == submission.id)
            .order_by(AssignmentAiSuggestion.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if row is None:
        raise AssignmentNotFound
    return _read(row, submission.payload_hash)


async def request_suggestion(
    session: AsyncSession, *, submission_id: UUID, identity: CurrentUser, settings: Settings
) -> AiGradeSuggestionRead:
    # Ownership before the feature switch, as elsewhere: a stranger learns nothing.
    submission, assignment, user_id = await _owned(session, submission_id, identity)
    if not settings.assignment_ai_suggestions:
        raise AiSuggestionError("AI suggestions are turned off.", status=503, code="ai_suggestions_disabled")
    if submission.status == "approved":
        raise AssignmentConflict("The grade is approved; a suggestion can no longer help.", code="grade_finalized")
    try:
        gateway.grading_model(settings)
    except LLMError as exc:
        raise AiSuggestionError(
            "No approved grading provider and model are configured.",
            status=503, code="provider_unavailable",
        ) from exc
    wait = _limiter.retry_after(identity.sub, settings.assignment_ai_requests_per_minute)
    if wait is not None:
        raise AiSuggestionError("Too many suggestion requests.", status=429, code="rate_limited", retry_after=wait)

    rubric = list(assignment.rubric)
    text = submission.text
    text_hash = _hash(text)
    messages = _messages(assignment, text)
    submission_db_id = submission.id
    await session.rollback()  # no connection is held while the model works

    def stored(state: str, **values) -> AssignmentAiSuggestion:
        row = AssignmentAiSuggestion(
            submission_id=submission_db_id,
            requested_by_user_id=user_id,
            state=state,
            text_hash=text_hash,
            prompt_version=PROMPT_VERSION,
            **values,
        )
        session.add(row)
        return row

    try:
        completion = await gateway.complete(
            messages, task="grading", prompt_version=PROMPT_VERSION, settings=settings,
            response_format=_response_format(rubric),
        )
    except LLMRateLimited as exc:
        raise AiSuggestionError("The AI provider is rate limited.", status=503, code="provider_rate_limited",
                                retry_after=exc.retry_after) from exc
    except LLMTimeout as exc:
        code, status = "provider_timeout", 504
        error = exc
    except LLMOutcomeUnknown as exc:
        code, status = "provider_outcome_unknown", 502
        error = exc
    except LLMError as exc:
        raise AiSuggestionError("The AI provider is unavailable.", status=503, code="provider_unavailable") from exc
    else:
        try:
            criteria, overall = parse_suggestion(completion.text, rubric)
        except (ValueError, TypeError, KeyError) as exc:
            # Logged without the model's text: it may quote the student's answer.
            logger.warning("assignment_ai_invalid", model=completion.model, error=str(exc))
            stored("failed", error_code="invalid_suggestion", model=completion.model)
            await session.commit()
            raise AiSuggestionError("The AI suggestion did not fit the rubric.", status=502,
                                    code="invalid_suggestion") from exc
        row = stored(
            "suggested",
            criteria=criteria,
            total_points=sum(c["points"] for c in criteria),
            overall_rationale=overall,
            model=completion.model,
        )
        await session.commit()
        await session.refresh(row)
        return _read(row, text_hash)
    # Timeouts and unknown outcomes are recorded: a model may have answered we never saw.
    stored("failed", error_code=code)
    await session.commit()
    raise AiSuggestionError("The AI suggestion could not be completed.", status=status, code=code) from error
