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
            enhancer=settings.twin_sadtalker_enhancer or None,
            timeout_seconds=settings.twin_render_timeout_seconds,
        )
    )
    return ConsentedTalkingHead(engine, consent_file)
