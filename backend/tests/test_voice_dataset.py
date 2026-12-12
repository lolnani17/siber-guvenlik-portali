"""The recording check catches what makes a voice clone fail, and cuts clean clips."""

import csv
import importlib.util
import wave
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("av")  # optional voice dependency, absent in the base CI install


def _load():
    path = Path(__file__).resolve().parents[1] / "scripts" / "voice_dataset.py"
    spec = importlib.util.spec_from_file_location("voice_dataset", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vd = _load()
RATE = 44_100


def _speechlike(seconds=4.0, level=0.5, noise=0.0005, rate=RATE):
    """Bursts of a voiced tone with pauses, over a little background noise."""
    t = np.arange(int(seconds * rate)) / rate
    envelope = (np.sin(2 * np.pi * 1.5 * t) > 0).astype(np.float32)
    tone = level * np.sin(2 * np.pi * 180 * t) * envelope
    rng = np.random.default_rng(0)
    return (tone + rng.normal(0, noise, len(t))).astype(np.float32)


def _wav(path, samples, rate=RATE):
    vd.write_wav(path, samples, rate)
    return path


def test_clean_recording_passes():
    report = vd.measure("temiz.wav", _speechlike(), RATE)
    assert report.problems == []
    assert report.snr_db > vd.MIN_SNR_DB and report.noise_floor_dbfs < vd.MAX_NOISE_FLOOR_DBFS


@pytest.mark.parametrize(
    ("samples", "rate", "problem"),
    [
        (np.clip(_speechlike(level=3.0), -1, 1), RATE, "kesilme"),
        (_speechlike(noise=0.02), RATE, "gürültü"),
        (_speechlike(level=0.05), RATE, "kısık"),
        (_speechlike(rate=16_000), 16_000, "örnekleme"),
        (np.zeros(0, dtype=np.float32), RATE, "boş"),
    ],
    ids=["clipping", "noisy", "too-quiet", "low-sample-rate", "empty"],
)
def test_problem_recordings_are_flagged_with_a_reason(samples, rate, problem):
    report = vd.measure("kayit.wav", samples, rate)
    assert any(problem in p for p in report.problems)


def test_summary_counts_only_usable_minutes_against_the_target():
    good = vd.measure("a.wav", _speechlike(seconds=60), RATE)
    bad = vd.measure("b.wav", _speechlike(seconds=60, noise=0.02), RATE)
    text, enough = vd.summary([good, bad])
    assert not enough
    assert "Kullanılabilir toplam: 1.0 dk" in text and "TEKRAR KAYDET" in text


def test_decode_reads_the_files_it_writes(tmp_path):
    path = _wav(tmp_path / "k.wav", _speechlike(seconds=2))
    samples, rate = vd.decode(path)
    assert rate == RATE and abs(len(samples) - 2 * RATE) < 10


def test_segments_end_at_sentences_and_respect_clip_length():
    words = [(0.0, 0.5, "Bugün"), (0.5, 1.2, "risk"), (1.2, 2.4, "yönetimini."),
             (2.4, 2.8, "Kısa."), (2.8, 3.5, "Sonra"), (3.5, 5.6, "erişim"), (5.6, 6.0, "kontrolü.")]
    clips = vd.segment(words)
    assert [c[2] for c in clips] == ["Bugün risk yönetimini.", "Kısa. Sonra erişim kontrolü."]
    long_run = [(i * 1.0, i * 1.0 + 0.9, "kelime") for i in range(30)]
    assert all(end - start <= vd.MAX_CLIP_SECONDS for start, end, _ in vd.segment(long_run))


def test_build_writes_clips_and_metadata_and_skips_bad_recordings(tmp_path):
    rec = tmp_path / "kayitlar"
    rec.mkdir()
    _wav(rec / "ders1.wav", _speechlike(seconds=8))
    _wav(rec / "gurultulu.wav", _speechlike(seconds=8, noise=0.02))

    def fake_transcribe(path, _model):
        return [(0.2, 1.5, "Merhaba"), (1.5, 3.0, "arkadaşlar."), (3.2, 4.0, "Bugün"), (4.0, 6.5, "başlıyoruz.")]

    count = vd.build(vd.audio_files(rec), tmp_path / "out", transcribe=fake_transcribe)

    assert count == 2  # both clips from ders1, none from the noisy file
    rows = list(csv.reader((tmp_path / "out" / "metadata.csv").open(encoding="utf-8"), delimiter="|"))
    assert rows == [["ders1_0001", "Merhaba arkadaşlar."], ["ders1_0002", "Bugün başlıyoruz."]]
    with wave.open(str(tmp_path / "out" / "wavs" / "ders1_0001.wav")) as clip:
        assert (clip.getframerate(), clip.getnchannels()) == (vd.TARGET_RATE, 1)
