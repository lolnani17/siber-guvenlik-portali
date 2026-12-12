"""The professor's written consent, checked before every use of a cloned voice.

A voice is biometric personal data (KVKK), and the architecture (§10.1) makes written,
withdrawable consent a precondition. The record is a small JSON file kept outside Git
(VOICE_CLONE_CONSENT_FILE), filled in from the signed form:

    {
      "speaker": "Şeref Hoca",
      "course_id": "<izinli-ders-uuid>",
      "teacher_user_id": "<ogretmen-portal-profil-uuid>",
      "signed_on": "2026-11-20",
      "document_ref": "Rıza formu, imzalı tarama: arşiv no 12",
      "scopes": ["tutor_answers", "lectures"],
      "expires_on": "2027-06-30",
      "withdrawn_on": null
    }

The file is read again on every synthesis, so marking it withdrawn takes effect at once.
"""

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from uuid import UUID

from app.voice.ports import VoiceUnavailable

TUTOR_ANSWERS = "tutor_answers"


class ConsentMissing(VoiceUnavailable):
    """No valid consent for this use; the cloned voice must not be produced."""


@dataclass(frozen=True)
class MediaIdentity:
    course_id: UUID
    teacher_user_id: UUID
    speaker: str


@dataclass(frozen=True)
class VoiceConsent:
    speaker: str
    signed_on: date
    document_ref: str
    scopes: frozenset[str]
    expires_on: date | None
    withdrawn_on: date | None
    media_identity: MediaIdentity

    def allows(self, scope: str, today: date) -> bool:
        return (
            self.withdrawn_on is None
            and self.signed_on <= today
            and (self.expires_on is None or today <= self.expires_on)
            and scope in self.scopes
        )


def _date(value: object, field: str, *, required: bool) -> date | None:
    if value is None and not required:
        return None
    if not isinstance(value, str):
        raise ConsentMissing(f"Consent record field {field!r} must be a YYYY-MM-DD date.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ConsentMissing(f"Consent record field {field!r} must be a YYYY-MM-DD date.") from exc


def load_consent(path: Path) -> VoiceConsent:
    try:
        raw = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError) as exc:
        raise ConsentMissing("No readable consent record for the cloned voice.") from exc
    if not isinstance(raw, dict):
        raise ConsentMissing("The consent record must be a JSON object.")
    speaker = raw.get("speaker")
    document_ref = raw.get("document_ref")
    scopes = raw.get("scopes")
    if not isinstance(speaker, str) or not speaker.strip():
        raise ConsentMissing("The consent record must name the speaker.")
    if not isinstance(document_ref, str) or not document_ref.strip():
        raise ConsentMissing("The consent record must point to the signed document.")
    if not isinstance(scopes, list) or not all(isinstance(s, str) for s in scopes):
        raise ConsentMissing("The consent record must list its scopes.")
    try:
        media_identity = MediaIdentity(
            UUID(raw["course_id"]), UUID(raw["teacher_user_id"]), speaker.strip()
        )
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        raise ConsentMissing("Consent must identify the approved course and teacher profile.") from exc
    return VoiceConsent(
        media_identity=media_identity,
        speaker=speaker.strip(),
        signed_on=_date(raw.get("signed_on"), "signed_on", required=True),
        document_ref=document_ref.strip(),
        scopes=frozenset(scopes),
        expires_on=_date(raw.get("expires_on"), "expires_on", required=False),
        withdrawn_on=_date(raw.get("withdrawn_on"), "withdrawn_on", required=False),
    )


def require_consent(path: Path, scope: str, today: date | None = None) -> VoiceConsent:
    consent = load_consent(path)
    if not consent.allows(scope, today or date.today()):
        raise ConsentMissing("Consent for the cloned voice is withdrawn, expired or out of scope.")
    return consent
