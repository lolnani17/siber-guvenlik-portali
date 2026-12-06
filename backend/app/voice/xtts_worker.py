"""The professor's cloned voice with XTTS-v2, kept loaded between answers.

Run by the XTTS environment's own interpreter (Python 3.11, coqui-tts), never imported by the
portal. Started by ``XttsVoice`` (VOICE_TTS_PROVIDER=clone, VOICE_CLONE_ENGINE=xtts) and spoken
to as described in ``app/voice/process_worker.py``:

    stdout  {"ready": true}                       once the model and the voice are loaded
    stdin   {"text": "<answer>", "out": "<wav>"}  one request at a time
    stdout  {"ok": true} | {"ok": false, "error": "<short reason>"}

The voice is learned once, at start-up, from the professor's reference recordings (zero-shot:
no training). Nothing leaves the machine. XTTS-v2's weights are under the Coqui Public Model
Licence (non-commercial use only); see docs/voice-clone.md.
"""

import argparse
import json
import os
import sys
import wave


def _protocol_stream():
    """Keep the real stdout for the protocol; library prints go to stderr instead."""
    stream = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8", buffering=1)
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    return stream


def _reply(stream, message):
    stream.write(json.dumps(message) + "\n")
    stream.flush()


def _write_wav(path, samples, rate):
    import numpy as np

    pcm = (np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(path, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm.tobytes())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", action="append", required=True, help="WAV; repeatable")
    parser.add_argument("--language", default="tr")
    parser.add_argument("--temperature", type=float, default=0.7)
    args = parser.parse_args()
    protocol = _protocol_stream()

    import torch
    from TTS.api import TTS

    device = "cuda" if torch.cuda.is_available() else "cpu"
    tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(device)
    model = tts.synthesizer.tts_model
    rate = model.config.audio.output_sample_rate
    # The professor's voice, learned once from the reference recordings.
    latent, speaker = model.get_conditioning_latents(
        audio_path=args.reference, gpt_cond_len=30, max_ref_length=60
    )
    _reply(protocol, {"ready": True})

    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            request = json.loads(line)
            result = model.inference(
                request["text"], args.language, latent, speaker,
                temperature=args.temperature, enable_text_splitting=True,
            )  # fmt: skip
            _write_wav(request["out"], result["wav"], rate)
            _reply(protocol, {"ok": True})
        except Exception as exc:  # one bad answer must not end the worker
            import traceback

            traceback.print_exc()
            _reply(protocol, {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]})


if __name__ == "__main__":
    main()
