"""Try voice/background separation on one recording and report how long it takes. Not used by the app.

    python scripts/separate_probe.py recording.wav [seconds]

Needs the `demucs` package (see kauli/providers/separate.py). Writes <name>_vocals.wav and <name>_background.wav
beside the recording.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from kauli.providers import separate  # noqa: E402


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    src = Path(sys.argv[1])
    limit = float(sys.argv[2]) if len(sys.argv) > 2 else None
    out = src.with_name(src.stem + "_vocals.wav"), src.with_name(src.stem + "_background.wav")
    started = time.time()
    try:
        info = separate.split(str(src), str(out[0]), str(out[1]), max_seconds=limit)
    except separate.SeparationError as exc:
        print("unavailable:", exc)
        return 1
    took = time.time() - started
    ratio = took / max(info["seconds"], 0.1)
    print(f"{info['seconds']:.1f}s of audio separated in {took:.1f}s ({ratio:.2f}x the length)")
    print(out[0], out[1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
