"""The sound and picture of a demo: cutting the short clip from the prospect's file, and making the watermarked sample
of each version that they watch."""
from __future__ import annotations

import subprocess
from pathlib import Path

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
MARK = "KAULI SAMPLE"


class MediaError(RuntimeError):
    """The file could not be read or made; the message can be shown as it is."""


def has_picture(path: str) -> bool:
    proc = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "stream=codec_name,disposition=attached_pic", "-of", "csv=p=0", path],
                          capture_output=True, text=True, check=False)
    codec = proc.stdout.strip()
    return bool(codec) and not codec.endswith(",1")            # cover art in an audio file is not a picture


def _run(command: list[str], target: Path, problem: str) -> None:
    proc = subprocess.run(command, capture_output=True, check=False)
    if proc.returncode != 0 or not target.exists() or not target.stat().st_size:
        target.unlink(missing_ok=True)
        raise MediaError(problem)


def cut_clip(source: str, folder: Path, start_s: float, length_s: float) -> Path:
    """The `length_s` seconds of `source` from `start_s`, as a file every browser and our pipeline read."""
    picture = has_picture(source)
    target = folder / ("clip.mp4" if picture else "clip.m4a")
    command = ["ffmpeg", "-v", "error", "-y", "-ss", f"{max(start_s, 0):.3f}", "-i", source, "-t", f"{length_s:.3f}"]
    command += (["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
                 "-vf", "scale='min(1280,iw)':-2"] if picture else ["-vn"])
    _run([*command, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(target)], target,
         "That file could not be read, or there is nothing at the start time you gave.")
    return target


def sample(clip: str, dub_wav: str, target_stem: Path) -> Path:
    """The clip with the dub in place of its sound, marked as a sample, at a size made for watching, not reuse."""
    picture = has_picture(clip)
    target = target_stem.with_suffix(".mp4" if picture else ".m4a")
    command = ["ffmpeg", "-v", "error", "-y", "-i", clip, "-i", dub_wav, "-map", "1:a:0"]
    if picture:
        font = f"fontfile={FONT}:" if Path(FONT).exists() else ""
        mark = (f"scale='min(960,iw)':-2,drawtext={font}text='{MARK}':fontcolor=white@0.6:fontsize=h/12:"
                "box=1:boxcolor=black@0.25:boxborderw=12:x=(w-text_w)/2:y=h*0.07")
        command += ["-map", "0:v:0", "-vf", mark, "-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
                    "-pix_fmt", "yuv420p"]
    _run([*command, "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(target)], target,
         "The sample could not be made from this version yet.")
    return target
