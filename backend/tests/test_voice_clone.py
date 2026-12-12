"""The cloned voice is produced only under valid, written, unwithdrawn consent."""

import json
from datetime import date

import pytest

from app.voice import clone
from app.voice.clone import ClonedVoiceTTS, build_cloned_voice, voice_label
from app.voice.consent import ConsentMissing, load_consent, require_consent
from app.voice.ports import SpeechAudio, VoiceUnavailable

TODAY = date(2026, 12, 1)


def _write(path, **overrides):
    record = {
        "speaker": "Şeref Hoca",
        "course_id": "00000000-0000-4000-8000-000000000001",
        "teacher_user_id": "00000000-0000-4000-8000-000000000002",
        "signed_on": "2026-11-20",
        "document_ref": "İmzalı rıza formu, arşiv no 12",
        "scopes": ["tutor_answers"],
        "expires_on": "2027-06-30",
        "withdrawn_on": None,
    }
    record.update(overrides)
    path.write_text(json.dumps(record), "utf-8")
    return path


class FakeEngine:
    def __init__(self):
        self.texts = []

    async def synthesize(self, text):
        self.texts.append(text)
        return SpeechAudio(data=b"RIFF", media_type="audio/wav")


def test_valid_consent_is_read(tmp_path):
    consent = load_consent(_write(tmp_path / "c.json"))
    assert consent.speaker == "Şeref Hoca" and consent.allows("tutor_answers", TODAY)


@pytest.mark.parametrize(
    ("overrides", "why"),
    [
        ({"withdrawn_on": "2026-11-30"}, "withdrawn"),
        ({"expires_on": "2026-11-30"}, "expired"),
        ({"signed_on": "2026-12-02"}, "not signed yet"),
        ({"scopes": ["lectures"]}, "other use only"),
    ],
)
def test_consent_that_does_not_cover_today_or_this_use_is_refused(tmp_path, overrides, why):
    with pytest.raises(ConsentMissing):
        require_consent(_write(tmp_path / "c.json", **overrides), "tutor_answers", TODAY)


@pytest.mark.parametrize(
    "overrides",
    [
        {"speaker": " "}, {"document_ref": ""}, {"scopes": "tutor_answers"},
        {"signed_on": "20.11.2026"}, {"course_id": None}, {"teacher_user_id": "invalid"},
    ],
)
def test_incomplete_record_is_refused(tmp_path, overrides):
    with pytest.raises(ConsentMissing):
        load_consent(_write(tmp_path / "c.json", **overrides))


def test_missing_or_broken_file_is_refused(tmp_path):
    with pytest.raises(ConsentMissing):
        load_consent(tmp_path / "absent.json")
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", "utf-8")
    with pytest.raises(ConsentMissing):
        load_consent(broken)


@pytest.mark.anyio
async def test_cloned_voice_is_labelled_and_speaks_under_consent(tmp_path):
    engine = FakeEngine()
    tts = ClonedVoiceTTS(engine, _write(tmp_path / "c.json"), today=lambda: TODAY)
    assert tts.voice_label == voice_label("Şeref Hoca")
    assert "yapay zekâyla üretilmiş" in tts.voice_label
    await tts.synthesize("Merhaba")
    assert engine.texts == ["Merhaba"]


@pytest.mark.anyio
async def test_withdrawal_stops_the_voice_at_the_next_answer(tmp_path):
    record = _write(tmp_path / "c.json")
    engine = FakeEngine()
    tts = ClonedVoiceTTS(engine, record, today=lambda: TODAY)
    _write(record, withdrawn_on="2026-12-01")
    with pytest.raises(ConsentMissing):
        await tts.synthesize("Merhaba")
    assert engine.texts == []


def test_without_consent_the_voice_does_not_start(tmp_path):
    with pytest.raises(ConsentMissing):
        ClonedVoiceTTS(FakeEngine(), tmp_path / "absent.json", today=lambda: TODAY)


def test_no_engine_is_chosen_yet(tmp_path, monkeypatch):
    # Uses the real date, so the record must be valid today.
    record = _write(tmp_path / "c.json", signed_on="2026-01-01", expires_on="2099-01-01")
    with pytest.raises(VoiceUnavailable, match="choose and register"):
        build_cloned_voice("elevenlabs", str(record), {})
    with pytest.raises(VoiceUnavailable, match="CONSENT_FILE"):
        build_cloned_voice("elevenlabs", None, {})

    monkeypatch.setitem(clone.ENGINES, "fake", lambda _options: FakeEngine())
    assert isinstance(build_cloned_voice("fake", str(record), {}), ClonedVoiceTTS)


def test_app_without_consent_offers_no_voice_rather_than_the_wrong_one(tmp_path, monkeypatch):
    from app.core.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("VOICE_TTS_PROVIDER", "clone")
    monkeypatch.setenv("VOICE_CLONE_CONSENT_FILE", str(tmp_path / "absent.json"))
    get_settings.cache_clear()
    try:
        app = create_app()
        assert getattr(app.state, "text_to_speech", None) is None
    finally:
        get_settings.cache_clear()
