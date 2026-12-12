"""Builds the talking head from settings at start-up; any gap leaves the avatar switched off."""

from pathlib import Path

from app.core.config import Settings
from app.twin.consented import ConsentedTalkingHead, check_consent
from app.twin.ports import TwinUnavailable


def build_talking_head(settings: Settings) -> ConsentedTalkingHead:
    if settings.twin_provider != "sadtalker":
        raise TwinUnavailable(f"Unknown TWIN_PROVIDER {settings.twin_provider!r}.")
    missing = [
        name
        for name, value in (
            ("TWIN_CONSENT_FILE", settings.twin_consent_file),
            ("TWIN_SOURCE_IMAGE", settings.twin_source_image),
            ("TWIN_SADTALKER_DIR", settings.twin_sadtalker_dir),
            ("TWIN_SADTALKER_PYTHON", settings.twin_sadtalker_python),
        )
        if not value
    ]
    if missing:
        raise TwinUnavailable(f"Not set: {', '.join(missing)}.")

    # Imported here so the default install never loads the engine module.
    from app.twin.sadtalker import SadTalkerEngine, SadTalkerOptions

    # Consent first: without it nothing about the engine is even looked at.
    consent_file = Path(settings.twin_consent_file)
    check_consent(consent_file)
    engine = SadTalkerEngine(
        SadTalkerOptions(
            python=Path(settings.twin_sadtalker_python),
            repo_dir=Path(settings.twin_sadtalker_dir),
            source_image=Path(settings.twin_source_image),
            size=settings.twin_sadtalker_size,
            preprocess=settings.twin_sadtalker_preprocess,
            still=settings.twin_sadtalker_still,
            enhancer=enhancer_option(settings.twin_sadtalker_enhancer),
            timeout_seconds=settings.twin_render_timeout_seconds,
            worker=settings.twin_sadtalker_worker,
        )
    )
    return ConsentedTalkingHead(engine, consent_file)


def enhancer_option(value: str | None) -> str | None:
    """TWIN_SADTALKER_ENHANCER: empty or "none" means no face restoration. SadTalker itself
    would reject "none" as an unknown enhancer and fail every render."""
    if value is None or value.strip().lower() in ("", "none"):
        return None
    return value.strip()
