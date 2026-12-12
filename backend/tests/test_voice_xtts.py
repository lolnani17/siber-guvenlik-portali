"""XTTS-v2 as the professor's cloned voice: settings, start-up checks and the kept-loaded helper."""

import asyncio
import sys
from pathlib import Path

import pytest

from app.core.config import Settings
from app.voice import clone
from app.voice.ports import VoiceUnavailable
from app.voice.xtts import XttsOptions, XttsVoice, build_xtts, references

# A stand-in for xtts_worker.py, run as a real process. It "speaks" by writing a WAV-like file
# holding the text, the references it was given and its pid (same pid = same loaded process).
FAKE_WORKER = """
import argparse, json, os, pathlib, sys
p = argparse.ArgumentParser()
p.add_argument("--reference", action="append")
p.add_argument("--language")
args = p.parse_args()
assert os.environ.get("COQUI_TOS_AGREED") == "1"  # XTTS would otherwise ask on stdin
print(json.dumps({"ready": True}), flush=True)
for line in sys.stdin:
    request = json.loads(line)
    if request["text"] == "boom":
        print(json.dumps({"ok": False, "error": "RuntimeError: CUDA out of memory"}), flush=True)
        continue
    refs = ",".join(pathlib.Path(r).name for r in args.reference)
    body = f"RIFF|{request['text']}|{args.language}|{refs}|{os.getpid()}"
    pathlib.Path(request["out"]).write_bytes(body.encode("utf-8"))
    print(json.dumps({"ok": True}), flush=True)
"""


@pytest.fixture
def voice(tmp_path):
    script = tmp_path / "fake_xtts_worker.py"
    script.write_text(FAKE_WORKER, "utf-8")
    reference = tmp_path / "hoca.wav"
    reference.write_bytes(b"RIFF")
    engine = XttsVoice(
        XttsOptions(python=Path(sys.executable), references=(reference,), worker_script=script)
    )
    yield engine
    engine.close()


def test_speaks_turkish_in_the_reference_voice_from_one_loaded_process(voice):
    first = asyncio.run(voice.synthesize("Steganografi nedir?"))
    second = asyncio.run(voice.synthesize("İkinci cevap."))
    assert first.media_type == "audio/wav"
    text, language, refs, pid = first.data.decode("utf-8").split("|")[1:]
    assert (text, language, refs) == ("Steganografi nedir?", "tr", "hoca.wav")
    assert second.data.decode("utf-8").split("|")[-1] == pid  # the model stayed loaded


def test_a_failed_answer_is_voice_unavailable_and_the_next_one_works(voice):
    with pytest.raises(VoiceUnavailable, match="out of memory"):
        asyncio.run(voice.synthesize("boom"))
    assert asyncio.run(voice.synthesize("Tekrar.")).data.startswith(b"RIFF|Tekrar.|")


def test_references_accept_a_file_a_list_or_a_folder(tmp_path):
    folder = tmp_path / "referans"
    folder.mkdir()
    for name in ("b.wav", "a.wav", "notlar.txt"):
        (folder / name).write_bytes(b"x")
    assert references(str(folder)) == (folder / "a.wav", folder / "b.wav")
    assert references(f"{tmp_path / 'x.wav'}; {tmp_path / 'y.wav'}") == (
        tmp_path / "x.wav",
        tmp_path / "y.wav",
    )
    assert references(None) == () and references(" ; ") == ()


@pytest.mark.parametrize("missing", ["python", "reference", "none"])
def test_missing_files_keep_the_voice_off(tmp_path, missing):
    reference = tmp_path / "hoca.wav"
    if missing != "reference":
        reference.write_bytes(b"RIFF")
    options = XttsOptions(
        python=tmp_path / "python.exe" if missing == "python" else Path(sys.executable),
        references=() if missing == "none" else (reference,),
    )
    with pytest.raises(VoiceUnavailable):
        XttsVoice(options)


def test_factory_needs_the_xtts_python(monkeypatch):
    monkeypatch.setattr("app.core.config.get_settings", lambda: Settings(_env_file=None))
    with pytest.raises(VoiceUnavailable, match="VOICE_XTTS_PYTHON"):
        build_xtts({})


def test_xtts_is_the_registered_engine_and_its_worker_parses():
    assert "xtts" in clone.ENGINES
    script = XttsOptions(python=Path(), references=()).worker_script
    # It runs under the XTTS environment's Python 3.11, so it must at least parse here.
    compile(script.read_text("utf-8"), str(script), "exec")
