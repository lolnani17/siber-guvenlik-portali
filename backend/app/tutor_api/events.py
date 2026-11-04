"""Privacy-minimal operational events; no IDs, prompts or profile data."""

import structlog

from app.tutor_api.ports import TutorEventSink

logger = structlog.get_logger(__name__)


class StructuredTutorEventSink:
    async def record(self, event_type: str, attributes: dict[str, str | int | bool]) -> None:
        logger.info("tutor_operational_event", event_type=event_type, **attributes)


class AnalyticsTrackEventAdapter:
    """Future adapter seam. No analytics module is invoked in this milestone."""

    def __init__(self, track_event) -> None:
        self._track_event = track_event

    async def record(self, event_type: str, attributes: dict[str, str | int | bool]) -> None:
        await self._track_event(event_type, attributes)


def get_tutor_event_sink() -> TutorEventSink:
    return StructuredTutorEventSink()
