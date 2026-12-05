"""A narrated walk-through video made from screenshots of the real app.

    python scripts/make_tour_video.py <name> [voice|music|video|all] [--dry]

marketing/tour-<name>/ holds screens/*.png and screens/shots.json (from the screenshot script: per step its name,
title, narration and the highlight box in pixels). Each step shows its screen with the rest dimmed, an orange ring
round the part being talked about and a slow push in, a title, captions, the narrator and a quiet music bed.
Output: marketing/tour-<name>/<stem>.mp4, .srt and -thumbnail.jpg.

The ElevenLabs key is read from .env (ELEVENLABS_PODCAST_API_KEY, else ELEVENLABS_API_KEY) and never printed.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys
import time

import httpx
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from make_promo_video import smooth_zoom  # noqa: E402  (the shake-free push-in, shared with the promos)

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOGO = ROOT / "webapp" / "static" / "kauli-logo-nav-light.png"
W, H, FPS = 1920, 1080, 30
NAVY, BLUE, ORANGE = (8, 40, 72), (8, 120, 200), (244, 122, 10)
VOICE = "iP95p4xoKVk53GoZ742B"                       # the narrator
MODEL = "eleven_multilingual_v2"
LEAD, TAIL = 0.8, 0.9                                # seconds of screen before and after each line of narration

TOURS = {
    "getting-started": {"stem": "kauli-getting-started", "title": "Getting started with Kauli",
                        "sub": "Orders, transcripts, downloads, dubbing and your account",
                        "end": ("Welcome to Kauli.", "Questions? Use Get Help in your account."),
                        "thumb": ("GETTING", "STARTED")},
    "studios": {"stem": "kauli-for-studios", "title": "Kauli for studios and production houses",
                "sub": "Dubbing levels, quotes, projects and delivery",
                "end": ("Ask for a quote.", "kauli-forgemedia.com/dubbing"),
                "thumb": ("FOR", "STUDIOS")},
}


def run(cmd: list) -> None:
    subprocess.run([str(c) for c in cmd], check=True)


def duration(path: pathlib.Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1",
                          str(path)], capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    for name in (("segoeuib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "arial.ttf")):
        path = pathlib.Path("/mnt/c/Windows/Fonts") / name
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("-Bold" if bold else "") + ".ttf", size)


def set_key() -> str:
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env.get("ELEVENLABS_PODCAST_API_KEY") or env.get("ELEVENLABS_API_KEY") or ""


# ------------------------------------------------------------------------------------------------ audio
def render_voice(folder: pathlib.Path, steps: list[dict], dry: bool) -> None:
    audio = folder / "audio"
    audio.mkdir(exist_ok=True)
    todo = [s for s in steps if not (audio / f"vo-{s['name']}.mp3").exists()]
    print(f"voice: {len(todo)} lines, {sum(len(s['vo']) for s in todo)} characters")
    if dry or not todo:
        return
    key = set_key()
    for s in todo:
        r = httpx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE}",
                       params={"output_format": "mp3_44100_128"}, headers={"xi-api-key": key}, timeout=180,
                       json={"text": s["vo"], "model_id": MODEL,
                             "voice_settings": {"stability": 0.6, "similarity_boost": 0.75, "style": 0.15}})
        if r.status_code != 200:
            raise SystemExit(f"ElevenLabs refused the voice for {s['name']} ({r.status_code}): {r.text[:300]}")
        (audio / f"vo-{s['name']}.mp3").write_bytes(r.content)
        print("voice", s["name"], f"{duration(audio / ('vo-' + s['name'] + '.mp3')):.1f}s")


def render_music(folder: pathlib.Path, total: float, dry: bool) -> None:
    bed = folder / "audio" / "music-bed.mp3"
    if bed.exists():
        return
    print(f"music: {total:.1f} seconds")
    if dry:
        return
    parts, left = [], total
    while left > 0.5:
        parts.append(min(60.0, left))
        left -= parts[-1]
    moods = ["gentle and welcoming", "light and steady", "warm, quietly confident", "soft and reassuring"]
    sections = [{"section_name": f"part {i + 1}", "positive_local_styles": [moods[i % len(moods)]],
                 "negative_local_styles": ["vocals", "drums build"], "duration_ms": max(3000, int(sec * 1000)),
                 "lines": []} for i, sec in enumerate(parts)]
    plan = {"positive_global_styles": ["calm corporate background", "instrumental", "soft piano and pads",
                                       "light pulse", "tutorial underscore"],
            "negative_global_styles": ["vocals", "lyrics", "loud drums", "distorted", "dark"], "sections": sections}
    for attempt in range(6):                          # the music service is sometimes busy (429): wait and try again
        r = httpx.post("https://api.elevenlabs.io/v1/music", params={"output_format": "mp3_44100_192"},
                       headers={"xi-api-key": set_key()}, timeout=600,
                       json={"composition_plan": plan, "model_id": "music_v1"})
        if r.status_code != 429:
            break
        print("music service busy, trying again in", 30 * (attempt + 1), "seconds")
        time.sleep(30 * (attempt + 1))
    if r.status_code != 200:
        raise SystemExit(f"music refused ({r.status_code}): {r.text[:300]}")
    bed.write_bytes(r.content)
    print("music bed", f"{duration(bed):.1f}s")


# ------------------------------------------------------------------------------------------------ pictures
def wrap(draw: ImageDraw.ImageDraw, text: str, fnt, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=fnt) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + ([cur] if cur else [])


def spotlight(shot: pathlib.Path, rect, out: pathlib.Path) -> None:
    """The screen with everything but the highlighted part dimmed, and an orange ring round that part."""
    img = Image.open(shot).convert("RGBA").resize((W, H), Image.LANCZOS)
    if rect and rect[2] > 0 and rect[3] > 0:
        x, y, w, h = rect
        x0, y0 = max(8, x - 14), max(8, y - 14)
        x1, y1 = min(W - 8, x + w + 14), min(H - 8, y + h + 14)
        dim = Image.new("RGBA", (W, H), NAVY + (150,))
        hole = Image.new("L", (W, H), 255)
        ImageDraw.Draw(hole).rounded_rectangle((x0, y0, x1, y1), radius=18, fill=0)
        dim.putalpha(hole.point(lambda v: v * 150 // 255).filter(ImageFilter.GaussianBlur(2)))
        img.alpha_composite(dim)
        ring = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(ring).rounded_rectangle((x0, y0, x1, y1), radius=18, outline=ORANGE + (255,), width=6)
        img.alpha_composite(ring)
    img.convert("RGB").save(out, quality=95)


def chips(title: str, out: pathlib.Path) -> None:
    """The step title, top left, on a navy chip with an orange edge (laid over the moving picture)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = font(46)
    tw = int(d.textlength(title, font=f))
    x = W // 2 - (tw + 64) // 2                       # top centre: the app's own logo and menu stay visible
    d.rounded_rectangle((x, 20, x + tw + 64, 20 + 80), radius=16, fill=NAVY + (238,))
    d.rectangle((x, 28, x + 7, 92), fill=ORANGE + (255,))
    d.text((x + 34, 20 + 40), title, font=f, fill=(255, 255, 255), anchor="lm")
    img.save(out)


def caption_png(text: str, out: pathlib.Path) -> None:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = font(40, bold=False)
    lines = wrap(d, text, f, 1500)
    lh = 54
    top = H - 70 - lh * len(lines)
    width = max(int(d.textlength(t, font=f)) for t in lines)
    d.rounded_rectangle((W // 2 - width // 2 - 30, top - 18, W // 2 + width // 2 + 30, H - 52), radius=14,
                        fill=(5, 18, 36, 215))
    for i, t in enumerate(lines):
        d.text((W // 2, top + i * lh + lh // 2), t, font=f, fill=(255, 255, 255), anchor="mm")
    img.save(out)


def caption_chunks(text: str, secs: float) -> list[tuple[str, float, float]]:
    """The narration split into short captions, timed by their share of the words."""
    parts = []
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        words, cur = sentence.split(), []
        for word in words:
            cur.append(word)
            if len(" ".join(cur)) > 62 and len(cur) > 3:
                parts.append(" ".join(cur))
                cur = []
        if cur:
            parts.append(" ".join(cur))
    total = sum(len(p) for p in parts) or 1
    out, at = [], 0.0
    for p in parts:
        span = secs * len(p) / total
        out.append((p, at, at + span))
        at += span
    return out


def card(lines: tuple[str, str], out: pathlib.Path, big: int = 84) -> None:
    """A navy title or end card with the logo."""
    img = Image.new("RGB", (W, H), NAVY)
    grad = Image.linear_gradient("L").resize((W, H)).point(lambda v: v * 70 // 255)
    img.paste(Image.new("RGB", (W, H), BLUE), mask=grad)
    d = ImageDraw.Draw(img)
    if LOGO.exists():
        logo = Image.open(LOGO).convert("RGBA")
        logo = logo.resize((int(logo.width * 120 / logo.height), 120), Image.LANCZOS)
        img.paste(logo, (W // 2 - logo.width // 2, 300), logo)
    d.text((W // 2, 560), lines[0], font=font(big), fill=(255, 255, 255), anchor="mm")
    d.text((W // 2, 660), lines[1], font=font(44, bold=False), fill=(214, 228, 248), anchor="mm")
    d.rectangle((W // 2 - 60, 720, W // 2 + 60, 726), fill=ORANGE)
    img.save(out, quality=95)


def thumbnail(folder: pathlib.Path, spec: dict, first_shot: pathlib.Path) -> None:
    img = Image.open(first_shot).convert("RGB").resize((1280, 720), Image.LANCZOS).filter(ImageFilter.GaussianBlur(3))
    img = Image.blend(img, Image.new("RGB", img.size, NAVY), 0.55)
    d = ImageDraw.Draw(img)
    for i, word in enumerate(spec["thumb"]):
        f = font(150)
        w = d.textlength(word, font=f)
        x, y = 80, 170 + i * 190
        d.rounded_rectangle((x - 24, y - 10, x + w + 24, y + 170), radius=26, fill=ORANGE if i else NAVY)
        d.text((x, y), word, font=f, fill=(255, 255, 255))
    if LOGO.exists():
        logo = Image.open(LOGO).convert("RGBA")
        logo = logo.resize((int(logo.width * 70 / logo.height), 70), Image.LANCZOS)
        img.paste(logo, (1280 - logo.width - 50, 40), logo)
    img.save(folder / f"{spec['stem']}-thumbnail.jpg", quality=92)


# ------------------------------------------------------------------------------------------------ video
def srt_time(sec: float) -> str:
    ms = int(round(sec * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def step_clip(i: int, s: dict, folder: pathlib.Path, work: pathlib.Path, secs: float, vo_secs: float) -> pathlib.Path:
    """One step: the spotlit screen pushing in slowly towards the ring, with its title and timed captions."""
    base, title = work / f"base-{i:02d}.jpg", work / f"title-{i:02d}.png"
    spotlight(folder / "screens" / f"{s['name']}.png", s.get("rect"), base)
    chips(s["title"], title)
    caps = caption_chunks(s["vo"], vo_secs)
    inputs, overlays = ["-i", work / f"bg-{i:02d}.mp4", "-i", title], []
    for k, (text, a, b) in enumerate(caps):
        png = work / f"cap-{i:02d}-{k}.png"
        caption_png(text, png)
        inputs += ["-i", png]
        overlays.append((k + 2, LEAD + a, LEAD + b))
    rect = s.get("rect") or [0, 0, 0, 0]
    cx, cy = (rect[0] + rect[2] / 2, rect[1] + rect[3] / 2) if rect[2] else (W / 2, H / 2)
    zoom = 1.0 if rect[2] > W * 0.7 or rect[3] > H * 0.7 else 1.10
    smooth_zoom(Image.open(base), secs, lambda n, total: 1 + (zoom - 1) * n / total, (cx, cy), work / f"bg-{i:02d}.mp4",
                fps=FPS)
    graph = [f"[0:v]fade=t=in:st=0:d=0.3,fade=t=out:st={secs - 0.3:.2f}:d=0.3[bg]", "[bg][1:v]overlay=0:0[v0]"]
    last = "v0"
    for k, (idx, a, b) in enumerate(overlays):
        graph.append(f"[{last}][{idx}:v]overlay=0:0:enable='between(t,{a:.2f},{b:.2f})'[v{k + 1}]")
        last = f"v{k + 1}"
    out = work / f"step-{i:02d}.mp4"
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(graph), "-map", f"[{last}]", "-t",
         f"{secs:.3f}", "-r", FPS, "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", out])
    return out


def card_clip(png: pathlib.Path, secs: float, out: pathlib.Path) -> pathlib.Path:
    run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", png, "-vf",
         f"fade=t=in:st=0:d=0.5,fade=t=out:st={secs - 0.5:.2f}:d=0.5", "-t", f"{secs:.2f}", "-r", FPS,
         "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", out])
    return out


def build(name: str, folder: pathlib.Path, spec: dict, steps: list[dict]) -> None:
    work = folder / "work"
    work.mkdir(exist_ok=True)
    intro, outro = 3.5, 5.0
    clips = [card_clip(_card(work, "intro", (spec["title"], spec["sub"]), 72), intro, work / "intro.mp4")]
    at, vo_at, srt = intro, [], []
    for i, s in enumerate(steps):
        vo = folder / "audio" / f"vo-{s['name']}.mp3"
        vo_secs = duration(vo)
        secs = LEAD + vo_secs + TAIL
        clips.append(step_clip(i, s, folder, work, secs, vo_secs))
        vo_at.append((vo, at + LEAD))
        srt += [(at + LEAD + a, at + LEAD + b, text) for text, a, b in caption_chunks(s["vo"], vo_secs)]
        at += secs
        print("step", s["name"], f"{secs:.1f}s")
    clips.append(card_clip(_card(work, "end", spec["end"], 84), outro, work / "end.mp4"))
    total = at + outro
    render_music(folder, total, dry=False)
    lst = work / "clips.txt"
    lst.write_text("".join(f"file '{c.name}'\n" for c in clips), encoding="utf-8")
    silent = work / "silent.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent])
    mix(folder, work, silent, vo_at, total, folder / f"{spec['stem']}.mp4")
    (folder / f"{spec['stem']}.srt").write_text("".join(
        f"{n}\n{srt_time(a)} --> {srt_time(b)}\n{text}\n\n" for n, (a, b, text) in enumerate(srt, 1)), encoding="utf-8")
    thumbnail(folder, spec, folder / "screens" / f"{steps[0]['name']}.png")
    print("final", folder / f"{spec['stem']}.mp4", f"{total:.1f}s")


def _card(work: pathlib.Path, name: str, lines: tuple[str, str], big: int) -> pathlib.Path:
    path = work / f"card-{name}.jpg"
    card(lines, path, big)
    return path


def mix(folder: pathlib.Path, work: pathlib.Path, silent: pathlib.Path, vo_at: list, total: float,
        out: pathlib.Path) -> None:
    """Narration over a quiet bed that ducks under the voice, levelled for online video."""
    inputs, graph = [], []
    for k, (vo, at) in enumerate(vo_at):
        ms = int(at * 1000)
        inputs += ["-i", vo]
        graph.append(f"[{k}:a]aresample=48000,adelay={ms}|{ms}[v{k}]")
    n = len(vo_at)
    graph.append("".join(f"[v{k}]" for k in range(n)) + f"amix=inputs={n}:duration=longest:dropout_transition=0,"
                 f"volume={n},asplit=2[vo][k0]")
    graph.append("[k0]apad[key]")
    graph.append(f"[{n}:a]aresample=48000,volume=0.32,afade=t=out:st={total - 2.5:.2f}:d=2.5[m]")
    graph.append("[m][key]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=500[duck]")
    graph.append(f"[duck][vo]amix=inputs=2:duration=longest:dropout_transition=0,volume=2,"
                 f"loudnorm=I=-16:TP=-1.5:LRA=11,apad=whole_dur={total:.3f},atrim=0:{total:.3f}[aout]")
    mixed = work / "mix.m4a"
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-i", folder / "audio" / "music-bed.mp3", "-filter_complex",
         ";".join(graph), "-map", "[aout]", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2", mixed])
    run(["ffmpeg", "-v", "error", "-y", "-i", silent, "-i", mixed, "-c:v", "copy", "-c:a", "copy",
         "-movflags", "+faststart", "-shortest", out])


def remix(folder: pathlib.Path, spec: dict, steps: list[dict]) -> None:
    work, at, vo_at = folder / "work", 3.5, []
    for s in steps:
        vo = folder / "audio" / f"vo-{s['name']}.mp3"
        vo_at.append((vo, at + LEAD))
        at += LEAD + duration(vo) + TAIL
    mix(folder, work, work / "silent.mp4", vo_at, at + 5.0, folder / f"{spec['stem']}.mp4")
    print("final", folder / f"{spec['stem']}.mp4", f"{at + 5.0:.1f}s")


def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else ""
    if name not in TOURS:
        raise SystemExit(f"usage: make_tour_video.py {{{'|'.join(TOURS)}}} [voice|music|video|all] [--dry]")
    what = next((a for a in sys.argv[2:] if not a.startswith("--")), "all")
    dry = "--dry" in sys.argv
    folder = ROOT / "marketing" / f"tour-{name}"
    steps = json.loads((folder / "screens" / "shots.json").read_text(encoding="utf-8"))
    if what in ("voice", "all"):
        render_voice(folder, steps, dry)
    if what == "remix":                              # new sound over the pictures already made
        remix(folder, TOURS[name], steps)
    if what in ("video", "all") and not dry:
        build(name, folder, TOURS[name], steps)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    main()
