"""A long-lived SadTalker process: load the models and the portrait once, then render on request.

Run by SadTalker's own interpreter (Python 3.10, its old torch/numpy pins) with the SadTalker
checkout as the working directory, never imported by the portal: it uses only the standard
library and SadTalker's modules. Started by ``SadTalkerEngine`` when TWIN_SADTALKER_WORKER=true.

Starting SadTalker takes ~18 s on an RTX 4060 (imports, models, portrait); a fresh process per
video pays that every time. Measured: 7.5 s of speech renders in ~33 s here instead of ~56 s.

Protocol, one JSON object per line:
    stdout  {"ready": true}                      once the models and the portrait are loaded
    stdin   {"audio": "<wav>", "out": "<mp4>"}   one request at a time
    stdout  {"ok": true} | {"ok": false, "error": "<short reason>"}
The process exits when stdin closes, so it never outlives the portal that started it.
"""

import argparse
import json
import os
import shutil
import sys
import tempfile
import traceback


def _protocol_stream():
    """Keep the real stdout for the protocol; SadTalker's prints go to stderr instead."""
    stream = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8", buffering=1)
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    return stream


def _reply(stream, message):
    stream.write(json.dumps(message) + "\n")
    stream.flush()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source_image", required=True)
    parser.add_argument("--size", type=int, default=256)
    parser.add_argument("--preprocess", default="crop")
    parser.add_argument("--still", action="store_true")
    parser.add_argument("--enhancer", default=None)
    args = parser.parse_args()
    protocol = _protocol_stream()

    sys.path.insert(0, os.getcwd())  # the SadTalker checkout
    from src.facerender.animate import AnimateFromCoeff
    from src.generate_batch import get_data
    from src.generate_facerender_batch import get_facerender_data
    from src.test_audio2coeff import Audio2Coeff
    from src.utils.init_path import init_path
    from src.utils.preprocess import CropAndExtract
    import torch

    device = "cuda" if torch.cuda.is_available() else "cpu"
    paths = init_path(
        "./checkpoints", os.path.join(os.getcwd(), "src/config"), args.size, False, args.preprocess
    )
    preprocess_model = CropAndExtract(paths, device)
    audio_to_coeff = Audio2Coeff(paths, device)
    animate = AnimateFromCoeff(paths, device)

    # The portrait is the same for every video: detect the face and fit the 3D model once.
    portrait_dir = tempfile.mkdtemp(prefix="twin-portrait-")
    try:
        first_coeff, crop_pic, crop_info = preprocess_model.generate(
            args.source_image, portrait_dir, args.preprocess, source_image_flag=True, pic_size=args.size
        )
        if first_coeff is None:
            raise RuntimeError("no face found in the portrait")
        _reply(protocol, {"ready": True})

        for line in sys.stdin:
            if not line.strip():
                continue
            work = tempfile.mkdtemp(prefix="twin-job-")
            try:
                request = json.loads(line)
                audio = request["audio"]
                batch = get_data(first_coeff, audio, device, None, still=args.still)
                coeff = audio_to_coeff.generate(batch, work, 0, None)
                data = get_facerender_data(
                    coeff, crop_pic, first_coeff, audio, 2, None, None, None,
                    expression_scale=1.0, still_mode=args.still, preprocess=args.preprocess,
                    size=args.size,
                )  # fmt: skip
                result = animate.generate(
                    data, work, args.source_image, crop_info, enhancer=args.enhancer,
                    background_enhancer=None, preprocess=args.preprocess, img_size=args.size,
                )  # fmt: skip
                shutil.move(result, request["out"])
                _reply(protocol, {"ok": True})
            except Exception as exc:  # one bad request must not end the worker
                traceback.print_exc()
                _reply(protocol, {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]})
            finally:
                shutil.rmtree(work, ignore_errors=True)
    finally:
        shutil.rmtree(portrait_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
