"""Two more YouTube promos built with the same machinery as scripts/make_promo_video.py: one for dubbing, one for
translation. Each lives in its own folder (marketing/promo-dubbing, marketing/promo-translation) with its own voice,
music, captions and thumbnail; the photos and sound effects are copied from marketing/promo the first time.

    python scripts/make_service_promos.py dubbing audio [--dry-run]     voiceover (ElevenLabs v3), cached per scene
    python scripts/make_service_promos.py dubbing music [--dry-run]     an instrumental bed that follows the scenes
    python scripts/make_service_promos.py dubbing video                 picture, mix, captions (.srt) and thumbnail

The ElevenLabs key is read from .env (ELEVENLABS_PODCAST_API_KEY, else ELEVENLABS_API_KEY) and never printed. The
dubbing promo plays the real demo dubs with their own sound (English original, then the Spanish dub).
"""
from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import sys

import httpx
from PIL import Image, ImageDraw

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import make_promo_video as mp  # noqa: E402

ROOT = mp.ROOT
SOURCE = ROOT / "marketing" / "promo"
PHOTOS = {"01-hook": "01-hook.png", "02-turn": "02-turn.png", "03-meet": "03-meet.png",
          "04-translate": "04-translate.png",
          "05-trust": "05-trust.png", "06-tools": "06-tools.png", "07-cta": "07-cta.png"}

DUBBING = [
    dict(id="01-hook", photo="01-hook", voice="creator", min=6.5, vo_at=0.7,
         vo="[sighs] My videos do great at home. [short pause] But most of the world can't understand a word I say.",
         cap="My videos do great at home. But most of the world can't understand a word I say.",
         text="Most of the world can't understand you.", sfx=[("clock", 0.0, 0.4)]),
    dict(id="02-turn", photo="02-turn", voice="creator", min=6.0, vo_at=1.0,
         vo="[curious] Wait... what if my video spoke their language?",
         cap="Wait... what if my video spoke their language?",
         text="What if your video spoke their language?", sfx=[("record_stop", 0.0, 0.6), ("whoosh", 3.0, 0.6)]),
    dict(id="03-meet", photo="03-meet", voice="narrator", min=12.0, vo_at=0.6,
         vo="[excited] Meet Kauli dubbing. [short pause] Upload your video or paste a link, choose a language, and "
            "Kauli gives it a "
            "natural new voice, timed to the original.",
         cap="Meet Kauli dubbing. Upload your video or paste a link, choose a language, and Kauli gives it a "
             "natural new voice, "
             "timed to the original.",
         text="Dub any video into new languages.", inset=[("screens/dub-window.png", 6.0),
                                                          ("screens/dubbing-page.png", 6.0)],
         sfx=[("click", 4.2, 0.5), ("ding", 7.0, 0.5)]),
    dict(id="04-original", photo="04-translate", voice="narrator", min=12.2, vo_at=0.4,
         vo="Here's a product video in English.", cap="Here's a product video in English.",
         text="The original, in English.", inset=[("vid-video-en.mp4", 8.5)], inset_at=2.9, inset_audio=True, sfx=[]),
    dict(id="05-spanish", photo="06-tools", voice="narrator", min=13.4, vo_at=0.4,
         vo="[excited] And here it is, dubbed in Spanish.", cap="And here it is, dubbed in Spanish.",
         text="The same video, dubbed in Spanish.", inset=[("vid-video-es.mp4", 9.5)], inset_at=3.0, inset_audio=True,
         sfx=[("pop", 2.6, 0.5)]),
    dict(id="06-trust", photo="05-trust", voice="narrator", min=11.0, vo_at=0.5,
         vo="[calmly] Making a film or a series? [short pause] Our team checks every line, and you can add human "
            "voice actors "
            "and separate tracks for your final mix.",
         cap="Making a film or a series? Our team checks every line, and you can add human voice actors and "
             "separate tracks "
             "for your final mix.",
         text="Films and series: checked by people.", sfx=[("chime", 7.5, 0.5)]),
    dict(id="07-languages", photo="04-translate", voice="narrator", min=11.0, vo_at=0.5,
         vo="[upbeat] German. [short pause] Chinese. [short pause] Swahili. [short pause] And many more. Get the "
            "dubbed video "
            "and subtitles, ready to publish.",
         cap="German. Chinese. Swahili. And many more. Get the dubbed video and subtitles, ready to publish.",
         text="Many languages. Ready to publish.", inset=[("vid-video-de.mp4", 3.2), ("vid-video-zh.mp4", 3.2),
                                                          ("vid-video-sw.mp4", 3.2)],
         sfx=[("flip", 1.0, 0.45), ("flip", 4.2, 0.45), ("flip", 7.4, 0.45)]),
    dict(id="08-cta", photo="07-cta", voice="narrator", min=10.5, vo_at=0.6,
         vo="[confident] Dub your first video today, or ask us for a quote for your film or series. [warmly] Kauli "
            "dash forge "
            "media dot com. [short pause] Kauli. Your voice, in every language.",
         cap="Dub your first video today, or ask us for a quote for your film or series. kauli-forgemedia.com. "
             "Kauli. Your "
             "voice, in every language.",
         text="Your voice, in every language.", cta=True, cta_button="Dub a video  →", sfx=[("sting", ("end", -1.1),
                                                                                             0.7)]),
]

TRANSLATION = [
    dict(id="01-hook", photo="01-hook", voice="creator", min=6.5, vo_at=0.7,
         vo="[sighs] I made a great video. [short pause] But only people who speak English can follow it.",
         cap="I made a great video. But only people who speak English can follow it.",
         text="Only English speakers can follow it.", sfx=[("clock", 0.0, 0.4)]),
    dict(id="02-turn", photo="02-turn", voice="creator", min=6.0, vo_at=1.0,
         vo="[curious] What if everyone could follow along... in their own language?",
         cap="What if everyone could follow along... in their own language?",
         text="Everyone, in their own language.", sfx=[("record_stop", 0.0, 0.6), ("whoosh", 3.2, 0.6)]),
    dict(id="03-meet", photo="03-meet", voice="narrator", min=13.0, vo_at=0.6,
         vo="[excited] Meet Kauli translation. [short pause] Drop in any audio or video. Kauli writes down every "
            "word, then "
            "translates it into more than seventy languages, in minutes.",
         cap="Meet Kauli translation. Drop in any audio or video. Kauli writes down every word, then translates it "
             "into more "
             "than seventy languages, in minutes.",
         text="Translate into 70+ languages.", inset=[("screens/translate-window.png", 6.5),
                                                      ("screens/transcript.png", 6.5)],
         sfx=[("click", 4.4, 0.5), ("ding", 7.6, 0.5)]),
    dict(id="04-languages", photo="04-translate", voice="narrator", min=15.0, vo_at=0.5,
         vo="Spanish. [short pause] German. [short pause] Chinese. [short pause] Swahili. [excited] Every speaker "
            "labeled, and "
            "every line timed to the video.",
         cap="Spanish. German. Chinese. Swahili. Every speaker labeled, and every line timed to the video.",
         text="Every speaker. Every line. Timed.",
         inset=[("vid-interview-es.mp4", 3.6), ("vid-call-de.mp4", 3.6), ("vid-podcast-zh.mp4", 3.6),
                ("vid-meeting-sw.mp4", 3.6)],
         sfx=[("flip", 1.0, 0.45), ("flip", 4.6, 0.45), ("flip", 8.2, 0.45), ("pop", 11.6, 0.5)]),
    dict(id="05-trust", photo="05-trust", voice="narrator", min=9.5, vo_at=0.5,
         vo="[calmly] And when it has to be exact, a person can review it before it reaches you.",
         cap="And when it has to be exact, a person can review it before it reaches you.",
         text="Human review when it matters.", sfx=[("chime", 5.6, 0.5)]),
    dict(id="06-tools", photo="06-tools", voice="narrator", min=11.0, vo_at=0.5,
         vo="[upbeat] Download subtitles for YouTube, a Word document, or plain text. [short pause] Or share one "
            "link with your "
            "whole team.",
         cap="Download subtitles for YouTube, a Word document, or plain text. Or share one link with your whole team.",
         text="Subtitles. Documents. One link.", inset=[("screens/download.png", 5.0), ("screens/notes.png", 5.0)],
         sfx=[("click", 1.2, 0.5), ("click", 5.2, 0.5)]),
    dict(id="07-cta", photo="07-cta", voice="narrator", min=10.5, vo_at=0.6,
         vo="[confident] Your first thirty minutes, every month, are free. [warmly] Start at kauli dash forge media "
            "dot com. "
            "[short pause] Kauli. Be understood everywhere.",
         cap="Your first thirty minutes, every month, are free. Start at kauli-forgemedia.com. Kauli. Be understood "
             "everywhere.",
         text="Your first 30 minutes every month are free.", cta=True, sfx=[("sting", ("end", -1.1), 0.7)]),
]

PROMOS = {
    "dubbing": dict(scenes=DUBBING, thumb=("DUB IT.", "ANY LANGUAGE."), screens=("dub-window.png", "dubbing-page.png"),
                    music=("A creator's frustration, quiet and wistful", "the idea lands, bright and curious",
                           "upbeat modern build",
                           "pulls right back, soft pads only, very quiet under a demo", "very quiet, soft pads only",
                           "warm, confident and reassuring", "bright, worldly, rising", "anthemic finish on one "
                                                                                        "clean chord")),
    "translation": dict(scenes=TRANSLATION, thumb=("70+", "LANGUAGES."), screens=("translate-window.png",),
                        music=("quiet room, sparse piano", "the idea lands, bright and curious", "upbeat modern build",
                               "full joyful energy, playful plucks, worldly percussion", "pulls back, warm piano "
                                                                                         "and pads",
                               "energy returns, light and productive", "anthemic finish on one clean chord")),
}


def set_key() -> None:
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    key = env.get("ELEVENLABS_PODCAST_API_KEY") or env.get("ELEVENLABS_API_KEY")
    if key:
        os.environ["ELEVENLABS_API_KEY"] = key


def configure(name: str) -> dict:
    """Points the promo machinery at this promo's folder and scenes, copying photos and sound effects the first time."""
    spec = PROMOS[name]
    home = ROOT / "marketing" / f"promo-{name}"
    mp.PROMO, mp.IMAGES, mp.AUDIO, mp.BUILD = home, home / "images", home / "audio", home / "build"
    mp.MUSIC_BED = mp.AUDIO / "music-bed.mp3"
    for d in (mp.IMAGES, mp.AUDIO, mp.BUILD, home / "screens"):
        d.mkdir(parents=True, exist_ok=True)
    for s in spec["scenes"]:
        target = mp.IMAGES / f"{s['id']}.png"
        if not target.exists():
            shutil.copyfile(SOURCE / "images" / PHOTOS[s["photo"]], target)
    if not (mp.IMAGES / "thumbnail-face.png").exists():
        shutil.copyfile(SOURCE / "images" / "thumbnail-face.png", mp.IMAGES / "thumbnail-face.png")
    for f in (SOURCE / "audio").glob("sfx-*.mp3"):
        if not (mp.AUDIO / f.name).exists():
            shutil.copyfile(f, mp.AUDIO / f.name)
    for f in (SOURCE / "screens").glob("*.png"):
        if not (home / "screens" / f.name).exists():
            shutil.copyfile(f, home / "screens" / f.name)
    missing = [n for n in spec["screens"] if not (home / "screens" / n).exists()]
    if missing:
        raise SystemExit(f"put these screenshots in {home / 'screens'} first: {', '.join(missing)}")
    mp.SCENES = [{k: v for k, v in s.items() if k != "photo"} | {"desc": s["text"]} for s in spec["scenes"]]
    mp.make_thumbnail = lambda path: thumbnail(path, spec["thumb"])
    return spec


def thumbnail(path: pathlib.Path, words: tuple[str, str]) -> None:
    src = Image.open(mp.IMAGES / "thumbnail-face.png").convert("RGB")
    scale = max(1280 / src.width, 720 / src.height)
    src = src.resize((round(src.width * scale), round(src.height * scale)), Image.LANCZOS)
    left, top = (src.width - 1280) // 2, (src.height - 720) // 2
    img = src.crop((left, top, left + 1280, top + 720)).convert("RGBA")
    d = ImageDraw.Draw(img)
    for i, word in enumerate(words):
        size = 150
        big = mp.font(size)
        while d.textlength(word, font=big) > 700 and size > 80:
            size -= 8
            big = mp.font(size)
        x, y = 60, 250 + i * 190
        w = d.textlength(word, font=big)
        d.rounded_rectangle((x - 24, y - 10, x + w + 24, y + size + 12), radius=26,
                            fill=(mp.ORANGE if i else mp.NAVY) + (245,))
        d.text((x, y - 16), word, font=big, fill=(255, 255, 255))
    if mp.LOGO.exists():
        logo = Image.open(mp.LOGO).convert("RGBA")
        logo = logo.resize((int(logo.width * 70 / logo.height), 70), Image.LANCZOS)
        d.rounded_rectangle((1280 - logo.width - 60, 24, 1256, 112), radius=20, fill=mp.NAVY + (235,))
        img.alpha_composite(logo, (1280 - logo.width - 40, 34))
    img.convert("RGB").save(path, quality=92)


def render_music(spec: dict, dry: bool) -> None:
    if mp.MUSIC_BED.exists():
        print("music bed already exists")
        return
    tl = mp.timeline()
    total = tl[-1]["start"] + tl[-1]["dur"]
    sections = []
    for s, mood in zip(tl, spec["music"], strict=True):
        sections.append({"section_name": s["id"], "positive_local_styles": [mood], "negative_local_styles": ["vocals"],
                         "duration_ms": max(3000, int(round(s["dur"] * 1000))), "lines": []})
    plan = {"positive_global_styles": ["modern corporate pop", "instrumental", "optimistic", "YouTube product "
                                                                                             "promo", "clean "
                                                                                                      "polished mix"],
            "negative_global_styles": ["vocals", "lyrics", "distorted", "dark", "aggressive",
                                       "lo-fi"], "sections": sections}
    print(f"music: {total:.1f} seconds")
    if dry:
        return
    r = httpx.post("https://api.elevenlabs.io/v1/music", params={"output_format": "mp3_44100_192"},
                   headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]}, timeout=600,
                   json={"composition_plan": plan, "model_id": "music_v1"})
    if r.status_code != 200:
        raise SystemExit(f"music refused ({r.status_code}): {r.text[:300]}")
    mp.MUSIC_BED.write_bytes(r.content)
    print("music bed", f"{mp.duration(mp.MUSIC_BED):.1f}s")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("promo", choices=sorted(PROMOS))
    ap.add_argument("step", choices=["audio", "music", "video"])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    set_key()
    spec = configure(a.promo)
    if a.step == "audio":
        mp.render_audio(False, a.dry_run)
    elif a.step == "music":
        render_music(spec, a.dry_run)
    else:
        final = mp.build_video()
        named = mp.PROMO / f"kauli-{a.promo}-promo{'' if final.name == 'kauli-promo.mp4' else '-animatic'}.mp4"
        final.replace(named)
        (mp.PROMO / "kauli-promo.srt").replace(mp.PROMO / f"kauli-{a.promo}-promo.srt")
        (mp.PROMO / "kauli-promo-thumbnail.jpg").replace(mp.PROMO / f"kauli-{a.promo}-promo-thumbnail.jpg")
        print("final", named)


if __name__ == "__main__":
    main()
