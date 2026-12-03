"""The studio pack: a dub laid out the way a film or broadcast post-production team takes it.

48 kHz 24-bit Broadcast WAV files, all the length of the picture and stamped with its start timecode, so they snap
into place: the full mix, the dialogue on its own and per character (dry, never baked into the music), and the music
and effects. With them a timeline file that Premiere Pro and DaVinci Resolve import, subtitles (SRT, VTT, TTML), the
script, and a manifest with a checksum for every file.

The audio is converted to 48 kHz for compatibility; the voices themselves are generated at a lower rate, and the
music and effects are separated from the finished recording, not the client's own M&E track.
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
import tempfile
import time
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np

from kauli import dub_mix
from kauli.subtitles import to_srt, to_vtt

from . import delivery_pack, kedapp_render

RATE = 48000
# name -> (frames per second, the whole number timecode counts in, NTSC timing)
FRAME_RATES = {"23.976": (24000 / 1001, 24, True), "24": (24.0, 24, False), "25": (25.0, 25, False),
               "29.97": (30000 / 1001, 30, True), "30": (30.0, 30, False)}
_TIMECODE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d):([0-5]\d):(\d{2})$")


def check_timing(frame_rate: str, start: str) -> tuple[str, str]:
    """A known frame rate and a valid start timecode, falling back to 24 and zero."""
    rate = frame_rate if frame_rate in FRAME_RATES else "24"
    found = _TIMECODE.match(start or "")
    ok = found and int(found.group(4)) < FRAME_RATES[rate][1]
    return rate, start if ok else "00:00:00:00"


def start_frame(frame_rate: str, start: str) -> int:
    base = FRAME_RATES[frame_rate][1]
    hours, minutes, seconds, frames = (int(part) for part in start.split(":"))
    return (hours * 3600 + minutes * 60 + seconds) * base + frames


def write_bwf(path: Path, audio: np.ndarray, time_reference: int, description: str) -> None:
    """A mono 48 kHz 24-bit Broadcast WAV; time_reference is the start, in samples since midnight."""
    def text(value: str, size: int) -> bytes:
        return value.encode("ascii", "replace")[:size].ljust(size, b"\0")
    now = time.gmtime()
    bext = (text(description, 256) + text("Kauli", 32) + text(path.stem, 32)
            + text(time.strftime("%Y-%m-%d", now), 10) + text(time.strftime("%H:%M:%S", now), 8)
            + struct.pack("<IIH", time_reference & 0xFFFFFFFF, time_reference >> 32, 1) + b"\0" * 64 + b"\0" * 190)
    data_size = len(audio) * 3
    header = b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, RATE, RATE * 3, 3, 24)
    header += b"bext" + struct.pack("<I", len(bext)) + bext
    with open(path, "wb") as out:
        out.write(b"RIFF" + struct.pack("<I", 4 + len(header) + 8 + data_size + data_size % 2) + b"WAVE" + header)
        out.write(b"data" + struct.pack("<I", data_size))
        for begin in range(0, len(audio), 1 << 20):                # a slice at a time: a film is long
            whole = (np.clip(audio[begin:begin + (1 << 20)], -1.0, 1.0) * 8388607).astype("<i4")
            out.write(whole.view(np.uint8).reshape(-1, 4)[:, :3].tobytes())
        out.write(b"\0" * (data_size % 2))


def characters(order, job) -> dict[str, np.ndarray]:
    """Each speaker's dubbed lines alone, at unity, laid on a silent track the length of the picture."""
    total = int(RATE * (job.source_duration_ms or max(s.end_ms for s in job.segments)) / 1000)
    lanes: dict[str, list] = {}
    for placed in sorted(kedapp_render.placements(order, job, RATE), key=lambda p: p.start_ms):
        if not placed.bed:
            lanes.setdefault(placed.speaker or "SPEAKER", []).append(placed)
    names: dict[str, np.ndarray] = {}
    for speaker, lane in lanes.items():
        label = job.speaker_display_names.get(speaker, speaker)
        track = names.setdefault(label, np.zeros(total, dtype=np.float32))
        for i, placed in enumerate(lane):
            begin = int(RATE * placed.start_ms / 1000)
            stop = min(total, int(RATE * lane[i + 1].start_ms / 1000)) if i + 1 < len(lane) else total
            clip = dub_mix.load(placed.path, RATE) * dub_mix.db_to_gain(placed.gain_db)
            end = min(begin + len(clip), stop)
            if end > begin:
                track[begin:end] += clip[:end - begin]
    return names


def timeline_xml(name: str, files: list[str], frame_rate: str, start: str, seconds: float) -> str:
    """An FCP 7 XML sequence (Premiere Pro and DaVinci Resolve import it): one audio track for each file, from the
    first frame of the picture."""
    fps, base, ntsc = FRAME_RATES[frame_rate]
    frames = int(round(seconds * fps))
    rate = f"<rate><timebase>{base}</timebase><ntsc>{'TRUE' if ntsc else 'FALSE'}</ntsc></rate>"
    tracks = ""
    for i, path in enumerate(files, 1):
        label = escape(Path(path).stem)
        tracks += (f'<track><clipitem id="clip-{i}"><name>{label}</name><duration>{frames}</duration>{rate}'
                   f"<start>0</start><end>{frames}</end><in>0</in><out>{frames}</out>"
                   f'<file id="file-{i}"><name>{escape(Path(path).name)}</name><pathurl>../{escape(path)}</pathurl>'
                   f"{rate}<duration>{frames}</duration><media><audio><channelcount>1</channelcount></audio></media>"
                   "</file></clipitem></track>")
    return ('<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE xmeml><xmeml version="5">'
            f"<sequence><name>{escape(name)}</name><duration>{frames}</duration>{rate}"
            f"<timecode>{rate}<string>{start}</string><frame>{start_frame(frame_rate, start)}</frame></timecode>"
            "<media><audio><format><samplecharacteristics><depth>24</depth><samplerate>48000</samplerate>"
            f"</samplecharacteristics></format>{tracks}</audio></media></sequence></xmeml>")


def to_ttml(job, language: str) -> str:
    def clock(ms: int) -> str:
        seconds, ms = divmod(int(ms), 1000)
        return f"{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}.{ms:03d}"
    cues = "".join(f'<p begin="{clock(s.slot_start_ms)}" end="{clock(s.slot_end_ms)}">{escape(s.written_text)}</p>'
                   for s in job.segments if s.written_text.strip())
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            f'<tt xmlns="http://www.w3.org/ns/ttml" xml:lang="{escape(language)}"><body><div>{cues}</div></body></tt>')


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")[:40] or "SPEAKER"


def _audio_files(order, job, folder: Path, code: str, reference: int) -> list[str]:
    """Write the mix, the dialogue (all and per character) and the music and effects; returns their paths."""
    lang = order["target_lang"].upper()
    stems = kedapp_render.stem_paths(order)
    total = int(RATE * (job.source_duration_ms or max(s.end_ms for s in job.segments)) / 1000)
    written = []

    def put(path: str, audio: np.ndarray, what: str) -> None:
        full = np.zeros(total, dtype=np.float32)
        full[:min(total, len(audio))] = audio[:total]
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        write_bwf(target, full, reference, f"{code} {what}")
        written.append(path)

    if stems["mix"].exists():
        put(f"01_Mix/{code}_MIX_{lang}.wav", dub_mix.load(str(stems["mix"]), RATE), "full dub mix")
    voices = characters(order, job)
    if voices:
        put(f"02_Stems/{code}_DX_{lang}.wav", sum(voices.values()), "dry dialogue, all characters")
    for name, track in voices.items():
        put(f"02_Stems/characters/{code}_DX_{lang}_{_safe(name)}.wav", track, f"dry dialogue: {name}")
    music = stems["background"] if stems["background"].exists() else stems["bed"]
    if music.exists():
        put(f"02_Stems/{code}_ME.wav", dub_mix.load(str(music), RATE), "music and effects")
    return written


def build(order, job, target: str, frame_rate: str = "24", start: str = "00:00:00:00") -> list[str]:
    """Write the studio pack to `target`; returns the names put in it."""
    frame_rate, start = check_timing(frame_rate, start)
    code = f"KAULI_{order['id'][:8].upper()}"
    reference = int(round(start_frame(frame_rate, start) / FRAME_RATES[frame_rate][0] * RATE))
    seconds = (job.source_duration_ms or max(s.end_ms for s in job.segments)) / 1000
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        audio = _audio_files(order, job, folder, code, reference)
        dialogue = [p for p in audio if p.startswith("02_Stems/characters/")]
        beds = [p for p in audio if p.endswith("_ME.wav")]
        texts = {f"03_Timeline/{code}.xml": timeline_xml(code, dialogue + beds, frame_rate, start, seconds),
                 f"04_Subtitles/{code}_{order['target_lang']}.srt": to_srt(job),
                 f"04_Subtitles/{code}_{order['target_lang']}.vtt": to_vtt(job),
                 f"04_Subtitles/{code}_{order['target_lang']}.ttml": to_ttml(job, order["target_lang"]),
                 f"05_Scripts/{code}_dubbing_script.csv": delivery_pack.script_csv(job)}
        for path, text in texts.items():
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_text(text, encoding="utf-8")
        names = audio + list(texts)
        manifest = {"project": code, "frame_rate": frame_rate, "start_timecode": start, "sample_rate": RATE,
                    "bit_depth": 24, "files": [{"path": n, "bytes": (folder / n).stat().st_size,
                                                "sha256": _digest(folder / n)} for n in names]}
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED) as pack:
            for name in ["manifest.json", *names]:
                pack.write(folder / name, name)
    return ["manifest.json", *names]


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()
