"""Gathers every video and audio piece Kauli has made into one folder for the staff media library, with each piece's
separate audio: the voice on its own, the music, the sound effects, and music and effects together (the M&E, for a
new voice), each laid out on the same timeline as the finished video, plus the captions, the thumbnail and a zip of
every source file it was made from.

    python scripts/export_media_library.py          # writes marketing/media-library/ and its library.json

Then copy marketing/media-library/ to the server's webapp/data/media_library/ (Staff > Resources > Media library).
Nothing here calls a paid service: it only re-mixes files that already exist.
"""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import make_promo_video as mp  # noqa: E402
import make_service_promos as msp  # noqa: E402
import make_tour_video as mt  # noqa: E402

MK = ROOT / "marketing"
OUT = MK / "media-library"
DEFAULTS = {k: getattr(mp, k) for k in ("PROMO", "IMAGES", "AUDIO", "BUILD", "MUSIC_BED", "SCENES")}
LANG = {"en": "English", "es": "Spanish", "sw": "Swahili", "de": "German", "zh": "Mandarin"}


def ff(*args) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def to_mp3(src: pathlib.Path, out: pathlib.Path) -> None:
    if not out.exists():
        ff("-i", src, "-vn", "-c:a", "libmp3lame", "-b:a", "256k", "-ar", "48000", "-ac", "2", out)


def lay(parts: list[tuple[pathlib.Path, int, float]], total: float, out: pathlib.Path, fade_end: float = 0.0) -> None:
    """Pieces placed at their times (ms) and gains on one silent timeline of `total` seconds."""
    if out.exists():
        return
    args, legs = [], []
    for k, (path, ms, gain) in enumerate(parts):
        args += ["-i", path]
        legs.append(f"[{k}:a]aresample=48000,adelay={ms}|{ms},volume={gain}[a{k}]")
    fade = f",afade=t=out:st={total - fade_end:.2f}:d={fade_end}" if fade_end else ""
    graph = ";".join(legs) + ";" + "".join(f"[a{k}]" for k in range(len(parts))) + \
        f"amix=inputs={len(parts)}:duration=longest:normalize=0,apad=whole_dur={total:.3f}," \
        f"atrim=0:{total:.3f}{fade}[o]"
    ff(*args, "-filter_complex", graph, "-map", "[o]", "-c:a", "libmp3lame", "-b:a", "256k", out)


def zip_sources(folders: list[pathlib.Path], out: pathlib.Path, pattern: str = "*.mp3") -> None:
    if out.exists():
        return
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for folder in folders:
            for f in sorted(folder.glob(pattern)):
                z.write(f, f"{folder.name}/{f.name}")


def entry(path: pathlib.Path, label: str, role: str) -> dict:
    return {"file": path.name, "label": label, "role": role}


# -------------------------------------------------------------------------------------------- promos
def use_promo(name: str | None) -> None:
    for k, v in DEFAULTS.items():
        setattr(mp, k, v)
    if name:
        msp.configure(name)


def promo_parts(tl: list[dict]) -> tuple[list, list]:
    inputs, labels = mp.voice_inputs(tl)
    voice = [(inputs[2 * idx + 1], ms, 1.0) for idx, ms in labels]
    fx = []
    for s in tl:
        for name, at, gain in s["sfx"]:
            f = mp.AUDIO / f"sfx-{name}.mp3"
            if f.exists():
                when = s["vo_end"] + at[1] if isinstance(at, tuple) else s["start"] + at
                fx.append((f, int(max(0, when) * 1000), gain))
    return voice, fx


def music_stem(tl: list[dict], total: float, out: pathlib.Path) -> None:
    if not out.exists():
        ff("-i", mp.MUSIC_BED, "-af", f"aresample=48000,volume=0.7,volume=eval=frame:volume='{mp.music_gaps(tl)}',"
           f"apad=whole_dur={total:.3f},atrim=0:{total:.3f}", "-c:a", "libmp3lame", "-b:a", "256k", out)


def promo_item(slug: str, name: str | None, video: pathlib.Path, title: str, about: str) -> dict:
    use_promo(name)
    tl = mp.timeline()
    total = min(tl[-1]["start"] + tl[-1]["dur"], mp.duration(video))      # the picture sets the length
    d = OUT / slug
    d.mkdir(parents=True, exist_ok=True)
    voice, fx = promo_parts(tl)
    files = [copy(video, d / video.name, "Video", "video")]
    to_mp3(video, d / "full-mix.mp3")
    lay(voice, total, d / "voice.mp3")
    lay(fx, total, d / "effects.mp3")
    music_stem(tl, total, d / "music.mp3")
    lay([(d / "music.mp3", 0, 1.0), (d / "effects.mp3", 0, 1.0)], total, d / "music-and-effects.mp3")
    files += [entry(d / "full-mix.mp3", "Full mix", "mix"), entry(d / "voice.mp3", "Voice only", "voice"),
              entry(d / "music.mp3", "Music only", "music"), entry(d / "effects.mp3", "Effects only", "effects"),
              entry(d / "music-and-effects.mp3", "Music and effects (no voice)", "me")]
    files += extras(video, d, [mp.AUDIO])
    return {"slug": slug, "title": title, "group": "Promos", "kind": "video", "about": about, "files": files}


def copy(src: pathlib.Path, dst: pathlib.Path, label: str, role: str) -> dict:
    if not dst.exists() or dst.stat().st_size != src.stat().st_size:
        shutil.copyfile(src, dst)
    return entry(dst, label, role)


def extras(video: pathlib.Path, d: pathlib.Path, sources: list[pathlib.Path]) -> list[dict]:
    """Captions and thumbnail when they exist, and every source file in one zip."""
    out = []
    srt, thumb = video.with_suffix(".srt"), video.with_name(video.stem + "-thumbnail.jpg")
    if srt.exists():
        out.append(copy(srt, d / srt.name, "Captions", "captions"))
    if thumb.exists():
        out.append(copy(thumb, d / thumb.name, "Thumbnail", "thumbnail"))
    zip_sources(sources, d / "sources.zip")
    out.append(entry(d / "sources.zip", "Every source file (voice lines, music, effects)", "sources"))
    return out


# -------------------------------------------------------------------------------------------- walkthroughs
def tour_item(name: str, about: str) -> dict:
    spec, folder = mt.TOURS[name], MK / f"tour-{name}"
    steps = json.loads((folder / "screens" / "shots.json").read_text(encoding="utf-8"))
    at, voice = 3.5, []
    for s in steps:
        vo = folder / "audio" / f"vo-{s['name']}.mp3"
        voice.append((vo, int((at + mt.LEAD) * 1000), 1.0))
        at += mt.LEAD + mt.duration(vo) + mt.TAIL
    total, d = at + 5.0, OUT / name
    d.mkdir(parents=True, exist_ok=True)
    video = folder / f"{spec['stem']}.mp4"
    files = [copy(video, d / video.name, "Video", "video")]
    to_mp3(video, d / "full-mix.mp3")
    lay(voice, total, d / "voice.mp3")
    lay([(folder / "audio" / "music-bed.mp3", 0, 0.32)], total, d / "music.mp3", fade_end=2.5)
    files += [entry(d / "full-mix.mp3", "Full mix", "mix"), entry(d / "voice.mp3", "Voice only", "voice"),
              entry(d / "music.mp3", "Music only (no voice)", "me")]
    files += extras(video, d, [folder / "audio"])
    return {"slug": name, "title": spec["title"], "group": "Walkthroughs", "kind": "video", "about": about,
            "files": files}


# -------------------------------------------------------------------------------------------- podcast
def podcast_items() -> list[dict]:
    pod, b = MK / "podcast", MK / "podcast" / "build"
    d1, d3 = OUT / "podcast-ep01", OUT / "podcast-ep03"
    for d in (d1, d3):
        d.mkdir(parents=True, exist_ok=True)
    ep1 = [copy(pod / "kauli-guides-ep01.mp3", d1 / "kauli-guides-ep01.mp3", "Episode", "mix")]
    yt = pod / "youtube" / "kauli-guides-ep01-youtube.mp4"
    if yt.exists():
        ep1.insert(0, copy(yt, d1 / yt.name, "YouTube video", "video"))
    zip_sources([b], d1 / "sources.zip")
    ep1.append(entry(d1 / "sources.zip", "Every source file (host voices, theme, bed, effects)", "sources"))
    ep3 = [copy(pod / "kauli-guides-ep03.mp3", d3 / "kauli-guides-ep03.mp3", "Episode", "mix")]
    zip_sources([b / "ep03", b / "ep03" / "sound", b / "ep03" / "scenes"], d3 / "sources.zip")
    ep3.append(entry(d3 / "sources.zip", "Every source file (host voices, scene lines, sound, music)", "sources"))
    return [{"slug": "podcast-ep01", "title": "Kauli Guides 1: Why transcripts go wrong", "group": "Podcast",
             "kind": "video" if yt.exists() else "audio", "about": "About 23 minutes, two AI hosts.", "files": ep1},
            {"slug": "podcast-ep03", "title": "Kauli Guides 3: Dubbing a Film", "group": "Podcast", "kind": "audio",
             "about": "About 12 minutes, with the Rain and Third Floor scenes.", "files": ep3}]


def scene_item(slug: str, title: str, langs: list[str], about: str) -> dict:
    src, d = MK / "podcast" / "build" / "ep03" / "scenes", OUT / slug
    d.mkdir(parents=True, exist_ok=True)
    files = []
    for lang in langs + ["me"]:
        out = d / f"{slug}-{lang}.mp3"
        to_mp3(src / f"clip-{slug}-{lang}.wav", out)
        files.append(entry(out, "Music and effects (no voice)" if lang == "me" else f"{LANG[lang]} version",
                           "me" if lang == "me" else f"version-{lang}"))
    return {"slug": slug, "title": title, "group": "Demo scenes", "kind": "audio", "about": about, "files": files}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    items = [
        promo_item("promo-dubbing", "dubbing", MK / "promo-dubbing" / "kauli-dubbing-promo.mp4",
                   "Dubbing promo", "On YouTube and the dubbing page."),
        promo_item("promo-translation", "translation", MK / "promo-translation" / "kauli-translation-promo.mp4",
                   "Translation promo", "On YouTube and the home page."),
        promo_item("promo-original", None, MK / "promo" / "kauli-promo.mp4", "Kauli in 78 seconds",
                   "The first promo. No longer shown in the account."),
        tour_item("getting-started", "The 2-minute walkthrough new accounts are offered."),
        tour_item("studios", "Dubbing levels, quotes, projects and delivery."),
        *podcast_items(),
        scene_item("rain", "Rain (drama scene)", ["en", "es", "sw"], "A mother and son in a kitchen at night."),
        scene_item("third-floor", "Third Floor (stakeout scene)", ["en", "de", "zh"],
                   "Two detectives in a car and a police radio."),
    ]
    use_promo(None)
    (OUT / "library.json").write_text(json.dumps({"items": items}, indent=1, ensure_ascii=False), encoding="utf-8")
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()) / 1_048_576
    print(f"{len(items)} items, {sum(len(i['files']) for i in items)} files, {size:.0f} MB in {OUT}")


if __name__ == "__main__":
    sys.exit(main())
