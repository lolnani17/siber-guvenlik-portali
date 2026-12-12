"""The talking avatar: consent first, then role, limit, configuration and ownership."""

import asyncio
import json
import sys
from datetime import date
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, update

from app.auth.deps import current_user
from app.auth.schemas import CurrentUser
from app.core.config import Settings
from app.courses.models import Course, Enrollment
from app.main import app
from app.twin import router as twin_router
from app.twin.consented import ConsentedTalkingHead, video_label
from app.twin.ports import TwinUnavailable, TwinVideo
from app.twin.sadtalker import SadTalkerEngine, SadTalkerOptions
from app.twin.setup import build_talking_head, enhancer_option
from app.voice.clone import ClonedVoiceTTS
from app.voice.consent import MediaIdentity
from app.voice.ports import SpeechAudio
from app.tutor_api.models import TutorConversation

# DB-backed fixtures from the tutor API tests (skip without COURSE_TEST_DATABASE_URL).
from tests.test_tutor_api import FakeProvider, tutor_db, tutor_scenario  # noqa: F401

TODAY = date(2026, 12, 1)
SPEECH = SpeechAudio(data=b"RIFF....WAVE", media_type="audio/wav")


def _consent(path: Path, **overrides) -> Path:
    record = {
        "speaker": "Şeref Hoca",
        "course_id": "00000000-0000-4000-8000-000000000001",
        "teacher_user_id": "00000000-0000-4000-8000-000000000002",
        "signed_on": "2026-11-20",
        "document_ref": "İmzalı rıza formu, arşiv no 12",
        "scopes": ["tutor_answers", "twin_video"],
        "expires_on": "2027-06-30",
        "withdrawn_on": None,
    }
    record.update(overrides)
    path.write_text(json.dumps(record), "utf-8")
    return path


class FakeEngine:
    def __init__(self):
        self.calls = []

    async def render(self, speech):
        self.calls.append(speech)
        return TwinVideo(data=b"MP4", media_type="video/mp4")


# --- consent -------------------------------------------------------------------------------


def test_voice_consent_alone_does_not_allow_the_face(tmp_path):
    consent = _consent(tmp_path / "c.json", scopes=["tutor_answers"])
    with pytest.raises(TwinUnavailable):
        ConsentedTalkingHead(FakeEngine(), consent, today=lambda: TODAY)


@pytest.mark.parametrize(
    "overrides",
    [{"withdrawn_on": "2026-11-30"}, {"expires_on": "2026-11-30"}, {"signed_on": "2026-12-02"}],
)
def test_withdrawn_expired_or_future_consent_starts_nothing(tmp_path, overrides):
    consent = _consent(tmp_path / "c.json", **overrides)
    with pytest.raises(TwinUnavailable):
        ConsentedTalkingHead(FakeEngine(), consent, today=lambda: TODAY)


def test_missing_consent_file_starts_nothing(tmp_path):
    with pytest.raises(TwinUnavailable):
        ConsentedTalkingHead(FakeEngine(), tmp_path / "none.json", today=lambda: TODAY)


def test_withdrawal_stops_the_next_video_without_a_restart(tmp_path):
    consent = _consent(tmp_path / "c.json")
    engine = FakeEngine()
    head = ConsentedTalkingHead(engine, consent, today=lambda: TODAY)
    assert asyncio.run(head.render(SPEECH)).data == b"MP4"
    _consent(consent, withdrawn_on="2026-12-01")
    with pytest.raises(TwinUnavailable):
        asyncio.run(head.render(SPEECH))
    assert len(engine.calls) == 1  # the engine never saw the second request


def test_label_names_the_professor_and_says_it_is_generated(tmp_path):
    head = ConsentedTalkingHead(FakeEngine(), _consent(tmp_path / "c.json"), today=lambda: TODAY)
    assert head.video_label == video_label("Şeref Hoca")
    assert "Şeref Hoca" in head.video_label and "yapay zekâ" in head.video_label
    assert "onaylanmamıştır" in head.video_label


# --- start-up settings ---------------------------------------------------------------------


def test_missing_settings_are_named():
    settings = Settings(_env_file=None, twin_provider="sadtalker")
    with pytest.raises(TwinUnavailable) as exc:
        build_talking_head(settings)
    for name in ("TWIN_CONSENT_FILE", "TWIN_SOURCE_IMAGE", "TWIN_SADTALKER_DIR"):
        assert name in str(exc.value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, None), ("", None), ("none", None), (" None ", None), ("gfpgan", "gfpgan")],
)
def test_enhancer_none_turns_face_restoration_off(value, expected):
    # "none" must never reach SadTalker: it would fail every render as an unknown enhancer.
    assert enhancer_option(value) == expected


def test_defaults_fit_the_rtx_4060_measurements():
    settings = Settings(_env_file=None)
    assert settings.twin_sadtalker_preprocess == "crop"
    assert enhancer_option(settings.twin_sadtalker_enhancer) is None
    assert settings.twin_max_chars == 300


def test_unknown_provider_is_refused():
    with pytest.raises(TwinUnavailable):
        build_talking_head(Settings(_env_file=None, twin_provider="musetalk"))


def test_consent_is_checked_before_the_engine_is_looked_at(tmp_path):
    settings = Settings(
        _env_file=None,
        twin_provider="sadtalker",
        twin_consent_file=str(_consent(tmp_path / "c.json", scopes=["tutor_answers"])),
        twin_source_image=str(tmp_path / "missing.jpg"),
        twin_sadtalker_dir=str(tmp_path / "missing"),
        twin_sadtalker_python=str(tmp_path / "missing-python"),
    )
    with pytest.raises(TwinUnavailable) as exc:
        build_talking_head(settings)
    assert "consent" in str(exc.value).lower()


# --- SadTalker engine (a stand-in inference.py, run as a real process) ---------------------

FAKE_INFERENCE = """
import argparse, pathlib, sys
p = argparse.ArgumentParser()
for a in ("--driven_audio", "--source_image", "--result_dir", "--size", "--preprocess", "--enhancer"):
    p.add_argument(a)
p.add_argument("--still", action="store_true")
args = p.parse_args()
if "{mode}" == "fail":
    sys.stderr.write("CUDA out of memory"); sys.exit(1)
if "{mode}" == "slow":
    import time; time.sleep(5)
out = pathlib.Path(args.result_dir); out.mkdir(parents=True)
(out / "2026_12_06_10.00.00").mkdir()  # SadTalker's working folder sits next to the video
if "{mode}" != "novideo":
    audio = pathlib.Path(args.driven_audio).read_bytes()
    flags = f"{{args.size}}|{{args.preprocess}}|{{args.still}}|{{args.enhancer}}"
    (out / "2026_12_06_10.00.00.mp4").write_bytes(b"MP4:" + audio + b":" + flags.encode())
"""


def _engine(tmp_path, mode="ok", **options):
    repo = tmp_path / "SadTalker"
    repo.mkdir()
    (repo / "inference.py").write_text(FAKE_INFERENCE.format(mode=mode), "utf-8")
    portrait = tmp_path / "hoca.jpg"
    portrait.write_bytes(b"JPEG")
    return SadTalkerEngine(
        SadTalkerOptions(python=Path(sys.executable), repo_dir=repo, source_image=portrait, **options)
    )


def test_engine_renders_the_audio_into_an_mp4(tmp_path):
    video = asyncio.run(_engine(tmp_path).render(SPEECH))
    assert video.media_type == "video/mp4"
    assert video.data == b"MP4:RIFF....WAVE:256|crop|True|None"  # the RTX 4060 defaults


def test_engine_passes_the_configured_quality_flags(tmp_path):
    engine = _engine(tmp_path, size=512, preprocess="full", still=False, enhancer="gfpgan")
    assert asyncio.run(engine.render(SPEECH)).data.endswith(b":512|full|False|gfpgan")


@pytest.mark.parametrize("mode", ["fail", "novideo"])
def test_engine_failures_become_twin_unavailable(tmp_path, mode):
    with pytest.raises(TwinUnavailable):
        asyncio.run(_engine(tmp_path, mode=mode).render(SPEECH))


def test_engine_gives_up_after_the_timeout(tmp_path):
    with pytest.raises(TwinUnavailable, match="too long"):
        asyncio.run(_engine(tmp_path, mode="slow", timeout_seconds=0.5).render(SPEECH))


def test_engine_refuses_to_start_without_its_files(tmp_path):
    options = SadTalkerOptions(
        python=Path(sys.executable), repo_dir=tmp_path, source_image=tmp_path / "x.jpg"
    )
    with pytest.raises(TwinUnavailable, match="inference.py"):
        SadTalkerEngine(options)


# --- SadTalker kept loaded between videos (a stand-in worker, run as a real process) --------

# Reads its behaviour for each request from mode.txt, so one test can make it fail, crash or
# stall and then see the engine recover. The reply carries the pid: the same pid means the same
# process served both videos.
FAKE_WORKER = """
import argparse, json, os, pathlib, sys, time
p = argparse.ArgumentParser()
for a in ("--source_image", "--size", "--preprocess", "--enhancer"):
    p.add_argument(a)
p.add_argument("--still", action="store_true")
args = p.parse_args()
mode = lambda: pathlib.Path("mode.txt").read_text().strip()
if mode() == "noboot":
    sys.stderr.write("no face found in the portrait"); sys.exit(1)
print("loading models...", flush=True)  # a stray line before the protocol starts
print(json.dumps({"ready": True}), flush=True)
for line in sys.stdin:
    request = json.loads(line)
    if mode() == "crash":
        sys.stderr.write("CUDA error: an illegal memory access"); sys.exit(3)
    if mode() == "slow":
        time.sleep(5)
    if mode() == "fail":
        print(json.dumps({"ok": False, "error": "RuntimeError: no audio"}), flush=True)
        continue
    audio = pathlib.Path(request["audio"]).read_bytes()
    flags = f"{args.size}|{args.preprocess}|{args.still}|{args.enhancer}"
    pathlib.Path(request["out"]).write_bytes(b"MP4:" + audio + f":{os.getpid()}:{flags}".encode())
    print(json.dumps({"ok": True}), flush=True)
"""


@pytest.fixture
def worker_engine(tmp_path):
    repo = tmp_path / "SadTalker"
    repo.mkdir()
    (repo / "inference.py").write_text("raise SystemExit('the worker must be used')", "utf-8")
    (repo / "mode.txt").write_text("ok", "utf-8")
    script = tmp_path / "fake_worker.py"
    script.write_text(FAKE_WORKER, "utf-8")
    portrait = tmp_path / "hoca.jpg"
    portrait.write_bytes(b"JPEG")
    engines = []

    def build(mode="ok", **options):
        (repo / "mode.txt").write_text(mode, "utf-8")
        engine = SadTalkerEngine(
            SadTalkerOptions(
                python=Path(sys.executable), repo_dir=repo, source_image=portrait,
                worker=True, worker_script=script, **options,
            )
        )  # fmt: skip
        engines.append(engine)
        return engine

    build.set_mode = lambda mode: (repo / "mode.txt").write_text(mode, "utf-8")
    yield build
    for engine in engines:
        engine.close()


def _pid(video: TwinVideo) -> bytes:
    return video.data.split(b":")[2]


def test_worker_serves_every_video_from_one_process(worker_engine):
    engine = worker_engine(size=512, preprocess="full", still=False, enhancer="gfpgan")
    first = asyncio.run(engine.render(SPEECH))
    second = asyncio.run(engine.render(SPEECH))
    assert first.media_type == "video/mp4"
    assert first.data.startswith(b"MP4:RIFF....WAVE:") and first.data.endswith(b":512|full|False|gfpgan")
    assert _pid(first) == _pid(second)  # the models stayed loaded


def test_worker_failure_is_reported_and_the_process_keeps_serving(worker_engine):
    engine = worker_engine()
    first = asyncio.run(engine.render(SPEECH))
    worker_engine.set_mode("fail")
    with pytest.raises(TwinUnavailable, match="no audio"):
        asyncio.run(engine.render(SPEECH))
    worker_engine.set_mode("ok")
    assert _pid(asyncio.run(engine.render(SPEECH))) == _pid(first)


def test_crashed_worker_is_replaced_on_the_next_video(worker_engine):
    engine = worker_engine()
    first = asyncio.run(engine.render(SPEECH))
    worker_engine.set_mode("crash")
    with pytest.raises(TwinUnavailable, match="illegal memory access"):
        asyncio.run(engine.render(SPEECH))
    worker_engine.set_mode("ok")
    assert _pid(asyncio.run(engine.render(SPEECH))) != _pid(first)


def test_stuck_worker_is_killed_after_the_timeout_and_replaced(worker_engine):
    engine = worker_engine(timeout_seconds=2)
    first = asyncio.run(engine.render(SPEECH))
    worker_engine.set_mode("slow")
    with pytest.raises(TwinUnavailable, match="too long"):
        asyncio.run(engine.render(SPEECH))
    worker_engine.set_mode("ok")
    assert _pid(asyncio.run(engine.render(SPEECH))) != _pid(first)


def test_worker_that_cannot_load_gives_twin_unavailable(worker_engine):
    engine = worker_engine(mode="noboot")
    with pytest.raises(TwinUnavailable, match="no face found"):
        asyncio.run(engine.render(SPEECH))


def test_worker_mode_needs_its_script(tmp_path):
    (tmp_path / "inference.py").write_text("", "utf-8")
    (tmp_path / "hoca.jpg").write_bytes(b"JPEG")
    options = SadTalkerOptions(
        python=Path(sys.executable), repo_dir=tmp_path, source_image=tmp_path / "hoca.jpg",
        worker=True, worker_script=tmp_path / "missing.py",
    )  # fmt: skip
    with pytest.raises(TwinUnavailable, match="worker script"):
        SadTalkerEngine(options)


def test_real_worker_script_ships_with_the_app_and_is_off_by_default():
    script = SadTalkerOptions(python=Path(), repo_dir=Path(), source_image=Path()).worker_script
    # It runs under SadTalker's Python 3.10, so it must at least parse; it is never imported here.
    compile(script.read_text("utf-8"), str(script), "exec")
    assert Settings(_env_file=None).twin_sadtalker_worker is False


# --- routes --------------------------------------------------------------------------------


class FakeHead:
    media_identity = MediaIdentity(uuid4(), uuid4(), "Şeref Hoca")
    video_label = video_label("Şeref Hoca")

    def __init__(self):
        self.calls = []

    async def render(self, speech):
        self.calls.append(speech)
        return TwinVideo(data=b"MP4", media_type="video/mp4")

    def check_current_consent(self):
        pass


class FakeTTS:
    voice_label = "Genel Türkçe yapay ses (Hoca'nın sesi değildir)"

    def __init__(self):
        self.texts = []

    async def synthesize(self, text):
        self.texts.append(text)
        return SPEECH


def _as(roles):
    user = CurrentUser(sub=f"twin-{uuid4()}", roles=frozenset(roles))
    app.dependency_overrides[current_user] = lambda: user


@pytest.fixture
def configured():
    head, tts = FakeHead(), FakeTTS()
    app.state.talking_head, app.state.text_to_speech = head, tts
    try:
        yield head, tts
    finally:
        del app.state.talking_head, app.state.text_to_speech
        app.dependency_overrides.pop(current_user, None)


def test_config_gives_the_ui_both_labels(configured, monkeypatch):
    head, _ = configured

    async def authorize(session, media, *, course_id, student_sub):
        return course_id == media.course_id

    monkeypatch.setattr(twin_router, "can_use_media", authorize)
    _as({"student"})
    with TestClient(app) as client:
        assert client.get("/api/v1/twin/config").json()["video_output"] is False
        response = client.get("/api/v1/twin/config", params={"course_id": str(head.media_identity.course_id)})
    assert response.json() == {
        "video_output": True,
        "video_label": FakeHead.video_label,
        "voice_label": FakeTTS.voice_label,
    }
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize(
    "path", ["/api/v1/twin/config", f"/api/v1/twin/messages/{uuid4()}/video"]
)
def test_role_is_checked_before_a_disabled_avatar_answers(path):
    assert not hasattr(app.state, "talking_head")
    _as({"teacher"})
    try:
        with TestClient(app) as client:
            assert client.get(path).status_code == 403
    finally:
        app.dependency_overrides.pop(current_user, None)


def test_unconfigured_avatar_is_503_and_config_says_off():
    _as({"student"})
    try:
        with TestClient(app) as client:
            assert client.get(f"/api/v1/twin/messages/{uuid4()}/video").status_code == 503
            assert client.get("/api/v1/twin/config").json()["video_output"] is False
    finally:
        app.dependency_overrides.pop(current_user, None)


def test_avatar_without_a_voice_is_off(configured):
    del app.state.text_to_speech
    app.state.text_to_speech = None
    _as({"student"})
    with TestClient(app) as client:
        assert client.get("/api/v1/twin/config").json()["video_output"] is False
        assert client.get(f"/api/v1/twin/messages/{uuid4()}/video").status_code == 503


def test_avatar_answers_429_with_retry_after_over_the_limit(monkeypatch):
    monkeypatch.setattr(twin_router, "_limiter", twin_router.VoiceRateLimiter())
    _as({"student"})
    app.dependency_overrides[twin_router.get_settings] = lambda: Settings(
        _env_file=None, twin_requests_per_minute=1
    )
    try:
        with TestClient(app) as client:
            path = f"/api/v1/twin/messages/{uuid4()}/video"
            first = client.get(path)  # 503 (avatar off) still counts: the limit comes first
            second = client.get(path)
    finally:
        app.dependency_overrides.pop(twin_router.get_settings, None)
        app.dependency_overrides.pop(current_user, None)
    assert first.status_code == 503
    assert second.status_code == 429 and int(second.headers["Retry-After"]) >= 1


def test_long_answers_are_cut_at_a_sentence_end():
    text = "Birinci cümle burada. İkinci cümle de burada. Üçüncü cümle çok daha uzun bir cümle."
    clipped, truncated = twin_router._clip(text, 50)
    assert truncated and clipped == "Birinci cümle burada. İkinci cümle de burada."
    assert twin_router._clip("Kısa.", 50) == ("Kısa.", False)


def test_video_shows_only_the_callers_own_completed_answer(tutor_scenario, monkeypatch):  # noqa: F811
    from app.tutor_api.ports import TutorGenerationResult

    class Cited(FakeProvider):
        async def generate(self, request):
            return TutorGenerationResult(
                answer="### Başlık\nGüvenlik duvarı [1] trafiği süzer.", source_found=False
            )

    monkeypatch.setattr(twin_router, "_limiter", twin_router.VoiceRateLimiter())
    head, tts = FakeHead(), FakeTTS()
    head.media_identity = MediaIdentity(tutor_scenario.course_id, tutor_scenario.user_id, "Şeref Hoca")
    app.state.talking_head, app.state.text_to_speech = head, tts
    try:
        with tutor_scenario.as_user(provider=Cited()) as client:
            conversation = client.post(
                "/api/v1/tutor/conversations", json={"course_id": str(tutor_scenario.course_id)}
            ).json()
            sent = client.post(
                f"/api/v1/tutor/conversations/{conversation['id']}/messages",
                json={"client_request_id": str(uuid4()), "mode": "answer_question", "content": "Firewall?"},
            ).json()
            answer_id = sent["assistant_message"]["id"]
            own = client.get(f"/api/v1/twin/messages/{answer_id}/video")
            not_an_answer = client.get(f"/api/v1/twin/messages/{sent['user_message']['id']}/video")
        with tutor_scenario.as_user(tutor_scenario.other) as client:
            foreign = client.get(f"/api/v1/twin/messages/{answer_id}/video")
    finally:
        del app.state.talking_head, app.state.text_to_speech

    assert own.status_code == 200 and own.headers["content-type"] == "video/mp4"
    assert own.headers["Cache-Control"] == "no-store"
    assert own.headers["X-Twin-Truncated"] == "false"
    assert tts.texts == ["Başlık. Güvenlik duvarı trafiği süzer."]  # citations never spoken
    assert len(head.calls) == 1
    assert not_an_answer.status_code == foreign.status_code == 404



def test_clone_and_avatar_are_bound_to_the_consented_course_and_owner(tutor_scenario, tmp_path, monkeypatch):
    s = tutor_scenario
    other_course = uuid4()
    values = {"course_id": str(s.course_id), "teacher_user_id": str(s.user_id)}
    record = _consent(tmp_path / "consent.json", **values)
    video_engine, audio_engine = FakeEngine(), FakeTTS()
    head = ConsentedTalkingHead(video_engine, record, today=lambda: TODAY)
    voice = ClonedVoiceTTS(audio_engine, record, today=lambda: TODAY)
    monkeypatch.setattr(app.state, "talking_head", head, raising=False)
    monkeypatch.setattr(app.state, "text_to_speech", voice, raising=False)
    monkeypatch.setattr(twin_router, "_limiter", twin_router.VoiceRateLimiter())
    from app.voice import router as voice_router
    monkeypatch.setattr(voice_router, "_limiter", voice_router.VoiceRateLimiter())

    async def seed_other_course():
        async with s.db.sessions() as db, db.begin():
            db.add(Course(id=other_course, code=f"MEDIA-{other_course.hex[:8]}", term="2026",
                          title="Other teacher's course", owner_user_id=s.other_id))
            await db.flush()
            db.add(Enrollment(user_id=s.user_id, course_id=other_course))

    async def remove_other_course():
        async with s.db.sessions() as db, db.begin():
            await db.execute(delete(TutorConversation).where(TutorConversation.course_id == other_course))
            await db.execute(delete(Course).where(Course.id == other_course))

    async def change_owner():
        async with s.db.sessions() as db, db.begin():
            await db.execute(update(Course).where(Course.id == s.course_id).values(owner_user_id=s.other_id))

    def answer(client, course_id):
        conversation = client.post("/api/v1/tutor/conversations", json={"course_id": str(course_id)})
        assert conversation.status_code == 201
        sent = client.post(
            f"/api/v1/tutor/conversations/{conversation.json()['id']}/messages",
            json={"client_request_id": str(uuid4()), "mode": "answer_question", "content": "Test"},
        )
        assert sent.status_code == 201
        return sent.json()["assistant_message"]["id"]

    asyncio.run(seed_other_course())
    try:
        with s.as_user(provider=FakeProvider()) as client:
            app.dependency_overrides[twin_router.get_settings] = lambda: Settings(
                _env_file=None, app_env="test", twin_requests_per_minute=20,
                voice_requests_per_minute=20,
            )
            own_id, foreign_course_id = answer(client, s.course_id), answer(client, other_course)
            video = f"/api/v1/twin/messages/{own_id}/video"
            speech = f"/api/v1/voice/messages/{own_id}/speech"
            for course_id, expected in ((s.course_id, True), (other_course, False)):
                for module, field in (("voice", "speech_output"), ("twin", "video_output")):
                    config = client.get(f"/api/v1/{module}/config", params={"course_id": str(course_id)})
                    assert config.json()[field] is expected
            assert client.get(f"/api/v1/twin/messages/{foreign_course_id}/video").status_code == 404
            assert client.get(f"/api/v1/voice/messages/{foreign_course_id}/speech").status_code == 404
            assert video_engine.calls == [] and audio_engine.texts == []

            # A voice authorized for a different media identity cannot be used in the avatar.
            other_record = _consent(tmp_path / "other.json", course_id=str(other_course),
                                    teacher_user_id=str(s.other_id), speaker="Other teacher")
            other_voice = ClonedVoiceTTS(audio_engine, other_record, today=lambda: TODAY)
            with monkeypatch.context() as patch:
                patch.setattr(app.state, "text_to_speech", other_voice)
                assert client.get(video).status_code == 503
                assert video_engine.calls == [] and audio_engine.texts == []
            assert client.get(video).status_code == 200
            assert client.get(speech).status_code == 200

            _consent(record, **values, withdrawn_on=TODAY.isoformat())
            assert client.get(video).status_code == 503 and client.get(speech).status_code == 503
            assert client.get("/api/v1/twin/config", params={"course_id": str(s.course_id)}).json()["video_output"] is False
            assert len(video_engine.calls) == 1 and len(audio_engine.texts) == 2

            _consent(record, **values)
            asyncio.run(change_owner())
            assert client.get(video).status_code == 404 and client.get(speech).status_code == 404
            assert len(video_engine.calls) == 1 and len(audio_engine.texts) == 2
    finally:
        asyncio.run(remove_other_course())
