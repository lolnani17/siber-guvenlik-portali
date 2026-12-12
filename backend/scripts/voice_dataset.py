"""Check the professor's voice recordings and cut them into a training set (no engine needed).

    python scripts/voice_dataset.py check  recordings/          # quality report only
    python scripts/voice_dataset.py build  recordings/ out/     # + clips and metadata.csv

`check` decodes every audio file (wav, m4a, mp3, flac...), measures length, loudness,
clipping and background noise, and says what to re-record. `build` also transcribes the
recordings with local Whisper, cuts them at sentence ends into 2-12 s mono 22.05 kHz WAV
clips, and writes metadata.csv (`clip|text`, the LJSpeech layout most cloning tools read).
Clips are only an input; nothing here clones a voice. Use recordings only under the
professor's written consent (app/voice/consent.py); keep them and the output out of Git.
Needs the optional voice packages: pip install -e ".[voice]".
"""

import argparse
import csv
import math
import sys
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

AUDIO_SUFFIXES = {".wav", ".m4a", ".mp3", ".flac", ".ogg", ".aac", ".webm"}
TARGET_RATE = 22_050
FRAME_SECONDS = 0.05
NOISE_PERCENTILE = 2
# Thresholds for clean speech that cloning tools accept; see docs/voice-clone.md.
MIN_SAMPLE_RATE = 22_050
MAX_CLIPPED_RATIO = 0.001  # 0.1 % of samples at full scale
MAX_NOISE_FLOOR_DBFS = -50.0
MIN_SNR_DB = 25.0
MIN_PEAK_DBFS = -12.0  # quieter than this is hard to use without boosting the noise
TARGET_TOTAL_MINUTES = 30.0
MIN_CLIP_SECONDS, MAX_CLIP_SECONDS = 2.0, 12.0


@dataclass
class Report:
    name: str
    seconds: float
    sample_rate: int
    peak_dbfs: float
    clipped_ratio: float
    noise_floor_dbfs: float
    snr_db: float
    problems: list[str] = field(default_factory=list)


def _dbfs(value: float) -> float:
    return 20 * math.log10(max(value, 1e-9))


def decode(path: Path) -> tuple[np.ndarray, int]:
    """Mono float32 samples in [-1, 1] and the file's own sample rate."""
    import av  # optional voice dependency

    with av.open(str(path)) as container:
        stream = next(s for s in container.streams if s.type == "audio")
        rate = stream.codec_context.sample_rate
        resampler = av.AudioResampler(format="flt", layout="mono", rate=rate)
        parts = []
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                parts.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):
            parts.append(out.to_ndarray().reshape(-1))
    samples = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)
    return samples.astype(np.float32), rate


def measure(name: str, samples: np.ndarray, rate: int) -> Report:
    seconds = len(samples) / rate if rate else 0.0
    if not len(samples):
        return Report(name, 0.0, rate, -180.0, 0.0, -180.0, 0.0, ["boş ya da çözülemedi"])
    frame = max(1, int(rate * FRAME_SECONDS))
    usable = len(samples) // frame * frame
    frames = samples[:usable].reshape(-1, frame) if usable else samples.reshape(1, -1)
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1))
    # The quietest frames are the pauses between words. Dense speech has few of them (2-5 % in a
    # tested synthetic sample), so a higher percentile would measure speech, not the room.
    noise = _dbfs(float(np.percentile(rms, NOISE_PERCENTILE)))
    speech = _dbfs(float(np.percentile(rms, 90)))
    report = Report(
        name=name,
        seconds=seconds,
        sample_rate=rate,
        peak_dbfs=_dbfs(float(np.max(np.abs(samples)))),
        clipped_ratio=float(np.mean(np.abs(samples) >= 0.999)),
        noise_floor_dbfs=noise,
        snr_db=speech - noise,
    )
    if rate < MIN_SAMPLE_RATE:
        report.problems.append(f"örnekleme hızı {rate} Hz < {MIN_SAMPLE_RATE}")
    if report.clipped_ratio > MAX_CLIPPED_RATIO:
        report.problems.append(f"kesilme %{report.clipped_ratio * 100:.2f}: kayıt seviyesi fazla yüksek")
    if report.peak_dbfs < MIN_PEAK_DBFS:
        report.problems.append(f"ses çok kısık (tepe {report.peak_dbfs:.0f} dBFS)")
    if noise > MAX_NOISE_FLOOR_DBFS:
        report.problems.append(f"arka plan gürültüsü {noise:.0f} dBFS > {MAX_NOISE_FLOOR_DBFS:.0f}")
    if report.snr_db < MIN_SNR_DB:
        report.problems.append(f"konuşma/gürültü farkı {report.snr_db:.0f} dB < {MIN_SNR_DB:.0f}")
    return report


def audio_files(folder: Path) -> list[Path]:
    return sorted(p for p in folder.rglob("*") if p.suffix.lower() in AUDIO_SUFFIXES and p.is_file())


def summary(reports: list[Report]) -> tuple[str, bool]:
    usable = [r for r in reports if not r.problems]
    usable_minutes = sum(r.seconds for r in usable) / 60
    lines = []
    for r in reports:
        status = "uygun" if not r.problems else "TEKRAR KAYDET: " + "; ".join(r.problems)
        lines.append(
            f"{r.name}: {r.seconds / 60:.1f} dk, {r.sample_rate} Hz, tepe {r.peak_dbfs:.0f} dBFS, "
            f"gürültü {r.noise_floor_dbfs:.0f} dBFS, fark {r.snr_db:.0f} dB -> {status}"
        )
    enough = usable_minutes >= TARGET_TOTAL_MINUTES
    lines.append(
        f"Kullanılabilir toplam: {usable_minutes:.1f} dk / hedef {TARGET_TOTAL_MINUTES:.0f} dk"
        + ("" if enough else f" ({TARGET_TOTAL_MINUTES - usable_minutes:.1f} dk eksik)")
    )
    return "\n".join(lines), enough


def segment(words: list[tuple[float, float, str]]) -> list[tuple[float, float, str]]:
    """Group timed words into clips that end at sentence ends and last 2-12 seconds."""
    clips: list[tuple[float, float, str]] = []
    current: list[tuple[float, float, str]] = []
    for word in words:
        if current and word[1] - current[0][0] > MAX_CLIP_SECONDS:
            clips.append(_join(current))
            current = []
        current.append(word)
        if word[2].rstrip().endswith((".", "?", "!", "…")) and word[1] - current[0][0] >= MIN_CLIP_SECONDS:
            clips.append(_join(current))
            current = []
    if current and current[-1][1] - current[0][0] >= MIN_CLIP_SECONDS:
        clips.append(_join(current))
    return clips


def _join(words: list[tuple[float, float, str]]) -> tuple[float, float, str]:
    return words[0][0], words[-1][1], " ".join(w[2].strip() for w in words).strip()


def resample(samples: np.ndarray, rate: int, target: int = TARGET_RATE) -> np.ndarray:
    if rate == target or not len(samples):
        return samples
    positions = np.arange(0, len(samples), rate / target)
    return np.interp(positions, np.arange(len(samples)), samples).astype(np.float32)


def write_wav(path: Path, samples: np.ndarray, rate: int = TARGET_RATE) -> None:
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm.tobytes())


def transcribe_words(path: Path, model_size: str) -> list[tuple[float, float, str]]:
    from faster_whisper import WhisperModel  # optional voice dependency

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(str(path), language="tr", word_timestamps=True, vad_filter=True)
    return [(w.start, w.end, w.word) for s in segments for w in (s.words or [])]


def build(files: list[Path], out: Path, transcribe=transcribe_words, model_size="small") -> int:
    clips_dir = out / "wavs"
    clips_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for path in files:
        samples, rate = decode(path)
        if measure(path.name, samples, rate).problems:
            continue  # only recordings that pass the check go into the set
        mono = resample(samples, rate)
        for n, (start, end, text) in enumerate(segment(transcribe(path, model_size)), start=1):
            # A little air on both sides so no syllable is cut.
            a = max(0, int((start - 0.1) * TARGET_RATE))
            b = min(len(mono), int((end + 0.15) * TARGET_RATE))
            name = f"{path.stem}_{n:04d}"
            write_wav(clips_dir / f"{name}.wav", mono[a:b])
            rows.append((name, text))
    with (out / "metadata.csv").open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle, delimiter="|").writerows(rows)
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("check", "build"))
    parser.add_argument("recordings", type=Path)
    parser.add_argument("out", type=Path, nargs="?")
    parser.add_argument("--whisper-model", default="small")
    args = parser.parse_args()
    files = audio_files(args.recordings)
    if not files:
        print(f"{args.recordings} içinde ses dosyası yok.", file=sys.stderr)
        return 2
    reports = [measure(p.name, *decode(p)) for p in files]
    text, enough = summary(reports)
    print(text)
    if args.command == "build":
        if args.out is None:
            parser.error("build needs an output folder")
        count = build(files, args.out, model_size=args.whisper_model)
        print(f"{count} parça yazıldı: {args.out / 'wavs'}, {args.out / 'metadata.csv'}")
        print("metadata.csv'deki metinleri elle kontrol edin: Whisper terimleri yanlış yazabilir.")
    return 0 if enough else 1


if __name__ == "__main__":
    raise SystemExit(main())
