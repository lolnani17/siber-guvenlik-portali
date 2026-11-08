from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.auth.deps import current_user
from app.auth.schemas import CurrentUser
from app.core.config import Settings, get_settings
from app.main import app
from app.voice.ports import AudioRejected, SpeechAudio
from app.voice.limits import VoiceRateLimiter
from app.voice.text import respell_for_turkish_voice, sentences, speakable

# DB-backed fixtures from the tutor API tests (skip without COURSE_TEST_DATABASE_URL).
from tests.test_tutor_api import FakeProvider, tutor_db, tutor_scenario  # noqa: F401


def test_speakable_drops_citations_and_markdown():
    answer = (
        "Phishing bir oltalama saldırısıdır [1][2].\n\n"
        "### Nasıl korunulur?\n"
        "- **Bağlantılara** dikkat et [3]\n"
        "- Şüpheli e-postayı bildir\n\n"
        "Ayrıntı için [NIST](https://example.org) belgesine bak [1, 2]."
    )
    assert speakable(answer) == (
        "Phishing bir oltalama saldırısıdır. Nasıl korunulur? Bağlantılara dikkat et. "
        "Şüpheli e-postayı bildir. Ayrıntı için NIST belgesine bak."
    )


def test_sentences_split_and_cap_length():
    assert sentences("Bir. İki! Üç?") == ["Bir.", "İki!", "Üç?"]
    long = ", ".join(["kelime"] * 120) + "."
    parts = sentences(long, max_chars=100)
    assert all(len(p) <= 100 for p in parts) and "".join(parts).replace(" ", "") == long.replace(
        " ", ""
    )


class FakeSTT:
    def __init__(self, text="Firewall nedir?", error=None):
        self.text, self.error, self.calls = text, error, []

    async def transcribe(self, audio, content_type):
        self.calls.append((len(audio), content_type))
        if self.error:
            raise self.error
        return self.text


class FakeTTS:
    voice_label = "Genel Türkçe yapay ses (Hoca'nın sesi değildir)"

    def __init__(self):
        self.texts = []

    async def synthesize(self, text):
        self.texts.append(text)
        return SpeechAudio(data=b"RIFF....WAVE", media_type="audio/wav")


@pytest.fixture
def voice_client():
    student = CurrentUser(sub=f"voice-{uuid4()}", roles=frozenset({"student"}))
    app.dependency_overrides[current_user] = lambda: student
    stt, tts = FakeSTT(), FakeTTS()
    app.state.speech_to_text, app.state.text_to_speech = stt, tts
    try:
        with TestClient(app) as client:
            yield client, stt, tts
    finally:
        app.dependency_overrides.pop(current_user, None)
        del app.state.speech_to_text, app.state.text_to_speech


def test_config_tells_the_ui_whose_voice_it_is(voice_client):
    client, _, tts = voice_client
    body = client.get("/api/v1/voice/config").json()
    assert body == {"speech_input": True, "speech_output": True, "voice_label": tts.voice_label}


def test_transcribe_accepts_raw_audio(voice_client):
    client, stt, _ = voice_client
    response = client.post(
        "/api/v1/voice/transcribe", content=b"\x1aE\xdf\xa3fake-webm",
        headers={"Content-Type": "audio/webm;codecs=opus"},
    )
    assert response.status_code == 200 and response.json() == {"text": "Firewall nedir?"}
    assert stt.calls == [(13, "audio/webm;codecs=opus")]


def test_transcribe_rejects_non_audio_and_oversized_uploads(voice_client, monkeypatch):
    client, stt, _ = voice_client
    assert client.post("/api/v1/voice/transcribe", content=b"x",
                       headers={"Content-Type": "text/plain"}).status_code == 415
    from app.core.config import Settings, get_settings
    app.dependency_overrides[get_settings] = lambda: Settings(voice_max_upload_bytes=10)
    try:
        too_big = client.post("/api/v1/voice/transcribe", content=b"0" * 11,
                              headers={"Content-Type": "audio/webm"})
    finally:
        app.dependency_overrides.pop(get_settings, None)
    assert too_big.status_code == 413 and stt.calls == []


def test_undecodable_audio_is_a_422(voice_client):
    client, stt, _ = voice_client
    stt.error = AudioRejected("audio_undecodable")
    response = client.post("/api/v1/voice/transcribe", content=b"junk",
                           headers={"Content-Type": "audio/webm"})
    assert response.status_code == 422


def test_teachers_cannot_use_student_voice_routes():
    teacher = CurrentUser(sub="t", roles=frozenset({"teacher"}))
    app.dependency_overrides[current_user] = lambda: teacher
    try:
        with TestClient(app) as client:
            assert client.get("/api/v1/voice/config").status_code == 403
    finally:
        app.dependency_overrides.pop(current_user, None)


def test_unconfigured_voice_is_503():
    student = CurrentUser(sub="s", roles=frozenset({"student"}))
    app.dependency_overrides[current_user] = lambda: student
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/voice/transcribe", content=b"x",
                                   headers={"Content-Type": "audio/webm"})
    finally:
        app.dependency_overrides.pop(current_user, None)
    assert response.status_code == 503


def test_speech_reads_only_the_callers_own_completed_answer(tutor_scenario):  # noqa: F811
    from app.tutor_api.ports import TutorGenerationResult

    class Cited(FakeProvider):
        async def generate(self, request):
            return TutorGenerationResult(answer="### Başlık\nGüvenlik duvarı [1] trafiği süzer.",
                                         source_found=False)

    tts = FakeTTS()
    app.state.text_to_speech = tts
    try:
        with tutor_scenario.as_user(provider=Cited()) as client:
            conversation = client.post("/api/v1/tutor/conversations",
                                       json={"course_id": str(tutor_scenario.course_id)}).json()
            sent = client.post(f"/api/v1/tutor/conversations/{conversation['id']}/messages",
                               json={"client_request_id": str(uuid4()),
                                     "mode": "answer_question", "content": "Firewall?"}).json()
            answer_id = sent["assistant_message"]["id"]
            user_message_id = sent["user_message"]["id"]
            own = client.get(f"/api/v1/voice/messages/{answer_id}/speech")
            not_an_answer = client.get(f"/api/v1/voice/messages/{user_message_id}/speech")
            missing = client.get(f"/api/v1/voice/messages/{uuid4()}/speech")
        with tutor_scenario.as_user(tutor_scenario.other) as client:
            foreign = client.get(f"/api/v1/voice/messages/{answer_id}/speech")
    finally:
        del app.state.text_to_speech

    assert own.status_code == 200 and own.headers["content-type"] == "audio/wav"
    assert tts.texts == ["Başlık. Güvenlik duvarı trafiği süzer."]
    assert not_an_answer.status_code == missing.status_code == foreign.status_code == 404


def test_limiter_counts_per_student_and_frees_up_after_a_minute():
    now = [100.0]
    limiter = VoiceRateLimiter(clock=lambda: now[0])

    assert limiter.retry_after("a", 2) is None
    now[0] += 10
    assert limiter.retry_after("a", 2) is None
    assert limiter.retry_after("a", 2) == 51  # the oldest call leaves the window in 50 s
    assert limiter.retry_after("b", 2) is None  # another student is unaffected
    now[0] += 50
    assert limiter.retry_after("a", 2) is None


def test_voice_routes_answer_429_with_retry_after_over_the_limit(voice_client):
    client, stt, _ = voice_client
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None, voice_requests_per_minute=1
    )
    try:
        audio = {"content": b"ses", "headers": {"Content-Type": "audio/webm"}}
        assert client.post("/api/v1/voice/transcribe", **audio).status_code == 200
        limited = client.post("/api/v1/voice/transcribe", **audio)
        speech = client.get(f"/api/v1/voice/messages/{uuid4()}/speech")
    finally:
        app.dependency_overrides.pop(get_settings, None)

    assert limited.status_code == 429 and int(limited.headers["Retry-After"]) >= 1
    assert len(stt.calls) == 1  # the over-limit recording never reached the model
    assert speech.status_code == 429  # one limit across both routes


@pytest.mark.parametrize(
    ("written", "spoken"),
    [
        ("Phishing nedir?", "fişing nedir?"),
        ("PHISHING ve phishing", "fişing ve fişing"),
        ("SQL injection zafiyeti", "es kü el incekşın zafiyeti"),
        ("injection tek başına", "incekşın tek başına"),
        ("Firewallun görevi", "fayırvolun görevi"),
        ("Phishing'in amacı", "fişing'in amacı"),
    ],
)
def test_english_terms_are_respelled_for_the_turkish_voice(written, spoken):
    assert respell_for_turkish_voice(written) == spoken


def test_terms_match_only_at_the_start_of_a_word():
    assert respell_for_turkish_voice("Kitapsql değil") == "Kitapsql değil"


def test_stored_and_displayed_text_is_not_respelled():
    assert speakable("Phishing nedir?") == "Phishing nedir?"


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("get", "/api/v1/voice/config", {}),
        ("post", "/api/v1/voice/transcribe", {"content": b"ses", "headers": {"Content-Type": "audio/webm"}}),
        ("get", f"/api/v1/voice/messages/{uuid4()}/speech", {}),
    ],
)
def test_role_is_checked_before_a_disabled_feature_answers(method, path, kwargs):
    teacher = CurrentUser(sub=f"teacher-{uuid4()}", roles=frozenset({"teacher"}))
    app.dependency_overrides[current_user] = lambda: teacher
    had_stt = hasattr(app.state, "speech_to_text")
    had_tts = hasattr(app.state, "text_to_speech")
    assert not had_stt and not had_tts  # voice is off: the case where 503 used to win
    try:
        with TestClient(app) as client:
            response = client.request(method, path, **kwargs)
    finally:
        app.dependency_overrides.pop(current_user, None)
    assert response.status_code == 403


def test_voice_responses_are_never_cached(voice_client):
    client, _, _ = voice_client
    config = client.get("/api/v1/voice/config")
    transcript = client.post(
        "/api/v1/voice/transcribe", content=b"ses", headers={"Content-Type": "audio/webm"}
    )
    assert config.headers["Cache-Control"] == "no-store"
    assert transcript.headers["Cache-Control"] == "no-store"


def test_spoken_answer_is_never_cached(tutor_scenario):  # noqa: F811
    with tutor_scenario.as_user(provider=FakeProvider()) as client:
        conversation = client.post(
            "/api/v1/tutor/conversations", json={"course_id": str(tutor_scenario.course_id)}
        ).json()
        path = f"/api/v1/tutor/conversations/{conversation['id']}/messages"
        client.post(path, json={"client_request_id": str(uuid4()), "mode": "answer_question", "content": "Soru"})
        answer = next(m for m in client.get(path).json()["items"] if m["role"] == "assistant")
        app.state.text_to_speech = FakeTTS()
        try:
            response = client.get(f"/api/v1/voice/messages/{answer['id']}/speech")
        finally:
            del app.state.text_to_speech
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
