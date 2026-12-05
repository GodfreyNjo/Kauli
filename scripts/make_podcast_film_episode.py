"""Kauli Guides episode 3, "Dubbing a Film": the two hosts, plus short film scenes written and produced for the episode
("Rain", a family drama, and "Third Floor", a night stakeout) played in English and then dubbed, the way a dubbing demo
page plays a clip before and after.

    python scripts/make_podcast_film_episode.py --dry-run     # characters and credits it will use, nothing is spent
    python scripts/make_podcast_film_episode.py --scenes      # only the scenes and their dubs (to listen to them first)
    python scripts/make_podcast_film_episode.py               # the whole episode

How a scene is made, like a real dub:
    1. the English lines are voiced one by one and laid out on a timeline, with the pauses written below
    2. the M&E (music and effects: the room, the weather, the score) is built for that timeline, with no voices
    3. each dub voices the same characters with the same voices, each line starting where the English line started
       (sped up a little, never more than 15%, if a translation runs long), on top of the very same M&E

Everything is kept in marketing/podcast/build/ep03/ and a step that already has its file is skipped, so a stopped run
carries on. Uses the podcast's own ElevenLabs key (see make_podcast_episode.api_key); the key is never printed.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import make_podcast_episode as pod  # noqa: E402

EPISODE = 3
SCENE_MODEL = "eleven_v3"
CAST = {
    "GRACE": "pFZP5JQG7iQjIQuC4Bku",      # the mother: warm, tired
    "DAVID": "bIHbv24MWmeRgasZH58o",      # her son, early twenties
    "COLE": "N2lVS1w4EtoT3dr4eOWO",       # detective, husky
    "REYES": "EXAVITQu4vr4xnSDxMaL",      # detective in charge, calm
    "DISPATCH": "onwK4e9ZLuTAKqWW03F9",   # the voice on the police radio
    "FRIEND": "FGY2WhTYpPnrIDTdsKH5",     # the idiom example
}
LANGS = {"en": "English", "es": "Spanish", "sw": "Swahili", "de": "German", "zh": "Mandarin"}

# (character, pause before the line in seconds, {language: line}); v3 tags in [brackets] set the delivery
RAIN = [
    ("GRACE", 2.6, {"en": "[quietly] You were going to leave without telling me.",
                    "es": "[quietly] Ibas a irte sin decírmelo.",
                    "sw": "[quietly] Ulikuwa unataka kuondoka bila kuniambia."}),
    ("DAVID", 0.9, {"en": "Mum... it's one year. One year, and I'm back.",
                    "es": "Mamá... es un año. Un año, y vuelvo.",
                    "sw": "Mama... ni mwaka mmoja tu. Mwaka mmoja, nitarudi."}),
    ("GRACE", 1.2, {"en": "[sadly] That's what your father said.",
                    "es": "[sadly] Eso mismo dijo tu padre.",
                    "sw": "[sadly] Ndivyo baba yako alivyosema."}),
    ("DAVID", 1.8, {"en": "I'm not him.", "es": "No soy él.", "sw": "Mimi si yeye."}),
    ("GRACE", 1.6, {"en": "[softly] I know. That's what scares me.",
                    "es": "[softly] Lo sé. Eso es lo que me asusta.",
                    "sw": "[softly] Najua. Hilo ndilo linaloniogopesha."}),
]
THIRD_FLOOR = [
    ("COLE", 2.4, {"en": "[whispers] Lights just went off. Third floor.",
                   "de": "[whispers] Das Licht ist gerade aus. Dritter Stock.",
                   "zh": "[whispers] 灯刚灭了。三楼。"}),
    ("REYES", 0.8, {"en": "Could be nothing.", "de": "Kann nichts bedeuten.", "zh": "也许没什么。"}),
    ("COLE", 0.7, {"en": "It's never nothing at two in the morning.",
                   "de": "Um zwei Uhr morgens bedeutet es immer was.",
                   "zh": "凌晨两点，从来不会没什么。"}),
    ("REYES", 1.0, {"en": "[tense] If he comes out that door, we follow. We don't stop him. Understood?",
                    "de": "[tense] Wenn er rauskommt, folgen wir ihm. Wir halten ihn nicht auf. Verstanden?",
                    "zh": "[tense] 他要是出来，我们就跟着。不要拦他。明白吗？"}),
    ("COLE", 0.6, {"en": "Understood.", "de": "Verstanden.", "zh": "明白。"}),
    ("DISPATCH", 1.4, {"en": "Unit nine, report your position.", "de": "Einheit neun, melden Sie Ihre Position.",
                       "zh": "九号单位，报告你的位置。"}),
]
IDIOM = {"idiom-literal": [("FRIEND", "en", "[laughs] Oh, come on. You're pulling my leg!"),
                           ("FRIEND", "es", "[laughs] Venga ya. ¡Me estás tirando de la pierna!")],
         "idiom-adapted": [("FRIEND", "es", "[laughs] Venga ya. ¡Me estás tomando el pelo!")]}

# sound for each scene: (name, prompt, seconds, level in dB under the voices)
RAIN_SOUND = [("rain", "steady heavy rain on a kitchen window at night, heard from inside, muffled, "
                       "no thunder", 22, -17),
              ("kettle", "an electric kettle slowly coming to the boil on a kitchen counter, "
                         "then clicking off", 12, -22),
              ("score-rain", "sad cinematic film underscore, sparse solo piano with a soft sustained cello, slow, "
                             "intimate, no drums", 22, -21)]
FLOOR_SOUND = [("car", "inside a parked car at night, light rain on the roof, a distant city, "
                       "quiet engine off", 22, -18),
               ("score-floor", "tense cinematic thriller underscore, low sustained strings and a slow heartbeat pulse, "
                               "suspense, no melody", 22, -21),
               ("radio", "short burst of police radio static and squelch", 3, -14)]
SCENES = {"rain": (RAIN, RAIN_SOUND), "third-floor": (THIRD_FLOOR, FLOOR_SOUND)}


def configure(mock: bool) -> pathlib.Path:
    pod.configure(EPISODE, mock)
    for sub in ("scenes", "sound"):
        (pod.BUILD / sub).mkdir(parents=True, exist_ok=True)
    return pod.BUILD


def seconds(path: pathlib.Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


# ------------------------------------------------------------------------------------------------------ voicing lines
def say(path: pathlib.Path, who: str, lang: str, text: str, key: str, mock: bool) -> pathlib.Path:
    """One line of a scene, in one character's voice (the same voice in every language)."""
    if path.exists():
        return path
    if mock:
        pod.tone(path, max(1.0, len(text) / 14), 300)
        return path
    body = {"text": text, "model_id": SCENE_MODEL, "language_code": lang}
    path.write_bytes(pod.call(f"/v1/text-to-speech/{CAST[who]}?output_format=mp3_44100_128", body, key))
    return path


def sound(name: str, prompt: str, secs: float, key: str, mock: bool) -> pathlib.Path:
    path = pod.BUILD / "sound" / f"{name}.mp3"
    if path.exists():
        return path
    if mock:
        pod.tone(path, secs, 90)
    else:
        path.write_bytes(pod.call("/v1/sound-generation?output_format=mp3_44100_128",
                                  {"text": prompt, "duration_seconds": secs, "prompt_influence": 0.5}, key, 180))
    return path


# ------------------------------------------------------------------------------------------------------ one scene
def english_timeline(scene: str, lines: list, key: str, mock: bool) -> list[tuple[float, float]]:
    """(start, length) of each English line: the timeline every dub follows."""
    t, out = 0.0, []
    for i, (who, pause, text) in enumerate(lines):
        clip = say(pod.BUILD / "scenes" / f"{scene}-en-{i}.mp3", who, "en", text["en"], key, mock)
        t += pause
        length = seconds(clip)
        out.append((t, length))
        t += length
    return out


def place(scene: str, lang: str, lines: list, timeline: list, key: str, mock: bool) -> list[tuple[pathlib.Path, float]]:
    """Each line of one language at the English line's start; a long line is sped up (at most 15%) or nudged later."""
    placed, free_at = [], 0.0
    for i, ((who, _pause, text), (start, en_len)) in enumerate(zip(lines, timeline, strict=True)):
        clip = say(pod.BUILD / "scenes" / f"{scene}-{lang}-{i}.mp3", who, lang, text[lang], key, mock)
        slot = (timeline[i + 1][0] if i + 1 < len(timeline) else start + en_len + 1.5) - start - 0.15
        speed = min(max(seconds(clip) / slot, 1.0), 1.15)
        fitted = pod.BUILD / "scenes" / f"{scene}-{lang}-{i}-fit.wav"
        radio = (",highpass=f=350,lowpass=f=3200,acompressor=threshold=-20dB:ratio=6,volume=3dB"
                 if who == "DISPATCH" else "")
        pod.ff("-i", str(clip), "-af", f"atempo={speed:.3f}{radio}", "-ar", "44100", "-ac", "2", str(fitted))
        at = max(start, free_at)
        placed.append((fitted, at))
        free_at = at + seconds(fitted) + 0.12
    return placed


def me_track(scene: str, sounds: list, length: float, key: str, mock: bool) -> pathlib.Path:
    """Music and effects for the whole scene, no voices: each sound looped to the length and set to its level."""
    out = pod.BUILD / "scenes" / f"{scene}-me.wav"
    if out.exists():
        return out
    args, mix = [], []
    for i, (name, prompt, secs, level) in enumerate(sounds):
        path = sound(name, prompt, secs, key, mock)
        loop = name != "radio"
        args += (["-stream_loop", "-1"] if loop else []) + ["-i", str(path)]
        delay = "" if loop else f",adelay={int((length - 4.2) * 1000)}|{int((length - 4.2) * 1000)}"
        mix.append(f"[{i}:a]volume={level}dB{delay},apad[s{i}]")
    graph = (";".join(mix) + ";" + "".join(f"[s{i}]" for i in range(len(sounds)))
             + f"amix=inputs={len(sounds)}:normalize=0,atrim=0:{length:.2f},afade=t=in:d=1.2,"
             + f"afade=t=out:st={length - 2:.2f}:d=2[m]")
    pod.ff(*args, "-filter_complex", graph, "-map", "[m]", "-ar", "44100", "-ac", "2", str(out))
    return out


def loudness(path: pathlib.Path) -> float:
    err = subprocess.run(["ffmpeg", "-nostats", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    return float(found[-1]) if found else -18.0


def mix_scene(me: pathlib.Path, placed: list, out: pathlib.Path, voices: bool = True, gain: float = 0.0) -> None:
    """The M&E with the voices on top. Every version of a scene gets the same gain, so the rain is as loud in every
    language and in the M&E on its own."""
    args, legs = ["-i", str(me)], ["[0:a]"]
    for i, (clip, _at) in enumerate(placed if voices else []):
        args += ["-i", str(clip)]
        legs.append(f"[v{i}]")
    delays = ";".join(f"[{i + 1}:a]adelay={int(at * 1000)}|{int(at * 1000)}[v{i}]"
                      for i, (_c, at) in enumerate(placed if voices else []))
    graph = (delays + ";" if delays else "") + "".join(legs) + \
        f"amix=inputs={len(legs)}:duration=first:normalize=0,volume={gain:.2f}dB,alimiter=limit=0.89:level=false[m]"
    pod.ff(*args, "-filter_complex", graph, "-map", "[m]", "-ar", "44100", "-ac", "2", str(out))


def make_scene(scene: str, key: str, mock: bool) -> dict[str, pathlib.Path]:
    lines, sounds = SCENES[scene]
    timeline = english_timeline(scene, lines, key, mock)
    langs = [lang for lang in lines[0][2]]
    placed = {lang: place(scene, lang, lines, timeline, key, mock) for lang in langs}
    end = max(at + seconds(c) for p in placed.values() for c, at in p) + 2.5
    me = me_track(scene, sounds, end, key, mock)
    probe = pod.BUILD / "scenes" / f"{scene}-level.wav"
    mix_scene(me, placed["en"], probe)
    gain = -18.0 - loudness(probe)                       # the English version sets the level for all of them
    out = {f"{scene}-{lang}": pod.BUILD / "scenes" / f"clip-{scene}-{lang}.wav" for lang in langs + ["me"]}
    for lang in langs + ["me"]:
        if not out[f"{scene}-{lang}"].exists():
            mix_scene(me, placed.get(lang, []), out[f"{scene}-{lang}"], voices=lang != "me",
                      gain=gain + (10 if lang == "me" else 0))      # the M&E alone is lifted to be heard
    return out


def make_idioms(key: str, mock: bool) -> dict[str, pathlib.Path]:
    out = {}
    for name, lines in IDIOM.items():
        parts = [say(pod.BUILD / "scenes" / f"{name}-{i}.mp3", who, lang, text, key, mock)
                 for i, (who, lang, text) in enumerate(lines)]
        out[name] = pod.BUILD / "scenes" / f"clip-{name}.wav"
        if not out[name].exists():
            pod.join(parts, out[name], gap=0.8)
    return out


def all_clips(key: str, mock: bool) -> dict[str, pathlib.Path]:
    clips = make_idioms(key, mock)
    for scene in SCENES:
        clips.update(make_scene(scene, key, mock))
    return clips


# ------------------------------------------------------------------------------------------------------ the episode
def script_sections() -> list[tuple[str, list]]:
    """[(heading, [("AMARA"|"DAN", text) or ("CLIP", name), ...]), ...] in the order of the script."""
    out, current = [], None
    for line in pod.SCRIPT.read_text(encoding="utf-8").splitlines():
        if line.startswith("## ") and not line.startswith("## How to read"):
            current = (line[3:].strip().upper(), [])
            out.append(current)
        elif current and (m := re.match(r"^(AMARA|DAN): (.+)$", line)):
            current[1].append((m.group(1), m.group(2).strip()))
        elif current and (m := re.match(r"^\[CLIP: ([\w-]+)\]$", line.strip())):
            current[1].append(("CLIP", m.group(1)))
    return out


def voice_section(index: int, items: list, clips: dict, key: str, mock: bool) -> pathlib.Path:
    """Host lines in runs (one dialogue request per run), with each clip between them and a breath of silence
    around it."""
    pieces, run, n = [], [], 0
    for item in items + [("CLIP", None)]:
        if item[0] != "CLIP":
            run.append(item)
            continue
        for grp in pod.chunks(run):
            p = pod.BUILD / f"voice-{index:02d}-{n}.mp3"
            pod.dialogue(p, grp, key, mock)
            pieces.append(as_wav(p))           # one format for every piece: the joiner cannot mix MP3 and WAV
            n += 1
        run = []
        if item[1]:
            pieces.append(pad(clips[item[1]]))
    out = pod.BUILD / f"section-{index:02d}.wav"
    if not out.exists():
        pod.join(pieces, out, gap=0.35)
    return out


def as_wav(path: pathlib.Path) -> pathlib.Path:
    out = path.with_suffix(".wav")
    if not out.exists():
        pod.ff("-i", str(path), "-c:a", "pcm_s16le", "-ar", "44100", "-ac", "2", str(out))
    return out


def pad(clip: pathlib.Path) -> pathlib.Path:
    out = clip.with_name(clip.stem + "-pad.wav")
    if not out.exists():
        pod.ff("-i", str(clip), "-af", "adelay=500|500,apad=pad_dur=0.6", "-ar", "44100", "-ac", "2", str(out))
    return out


def assemble(sections: list[pathlib.Path], titles: list[str], key: str, mock: bool) -> None:
    theme, bed, outro = (pod.music(n, key, mock) for n in ("theme", "bed", "outro"))
    sting, stinger = pod.BUILD / "sting.wav", pod.BUILD / "stinger.wav"
    pod.slice_audio(theme, 0, 4, sting, 0.1, -3)
    pod.slice_audio(theme, 4, 3, stinger, 0.5, -8)
    finals = [sections[0], sting]
    for title, sec in zip(titles[1:], sections[1:], strict=True):
        if title.startswith(("INTRO", "THE CHEAT SHEET", "OUTRO")):
            bedded = sec.with_name(sec.stem + "-bed.wav")
            pod.under(sec, bed, bedded, -21)
            sec = bedded
        if title.startswith("INTRO"):
            sec = crossfade(theme, sec, 9, 1.5, "intro")
        elif title.startswith("OUTRO"):
            sec = crossfade(sec, outro, 14, 2.0, "outro", tail=True)
        else:
            finals.append(stinger)
        finals.append(sec)
    full = pod.BUILD / "episode-full.wav"
    pod.join(finals, full)
    gain = -16.0 - loudness(full)                      # measured first, so the episode lands on -16 LUFS
    pod.ff("-i", str(full), "-af", f"volume={gain:.2f}dB,alimiter=limit=0.84:level=false", "-ar", "44100", "-ac", "2",
           "-b:a", "128k",
           "-metadata", f"title={pod.episode_title()}", "-metadata", "artist=Kauli", "-metadata", "album=Kauli Guides",
           "-metadata", f"track={EPISODE}", "-metadata", "comment=Voiced with AI voices", str(pod.FINAL))
    length = seconds(pod.FINAL)
    print(f"Done: {pod.FINAL}  ({int(length // 60)}:{int(length % 60):02d})")


def crossfade(first: pathlib.Path, second: pathlib.Path, cut: float, fade: float, name: str, tail: bool = False):
    piece = pod.BUILD / f"{name}-music.wav"
    pod.slice_audio(second if tail else first, 0, cut, piece, 0.05 if not tail else 0.1, 0)
    out = pod.BUILD / f"mix-{name}.wav"
    a, b = (first, piece) if tail else (piece, second)
    pod.ff("-i", str(a), "-i", str(b), "-filter_complex", f"[0:a][1:a]acrossfade=d={fade}:c1=tri:c2=tri[m]",
           "-map", "[m]", str(out))
    return out


# ------------------------------------------------------------------------------------------------------ main
def characters() -> dict[str, int]:
    hosts = sum(len(t) for _h, items in script_sections() for who, t in items if who != "CLIP")
    scenes = sum(len(text) for lines, _s in SCENES.values() for _w, _p, by in lines for text in by.values())
    scenes += sum(len(t) for lines in IDIOM.values() for _w, _l, t in lines)
    effects = sum(s for _l, snd in SCENES.values() for _n, _p, s, _v in snd)
    return {"hosts": hosts, "scenes": scenes, "sound_seconds": effects}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--scenes", action="store_true")
    ap.add_argument("--mock", action="store_true")
    args = ap.parse_args()
    configure(args.mock)
    need = characters()
    key = "" if args.mock else pod.api_key()
    if args.dry_run:
        used, limit = pod.quota(key)
        print(json.dumps(need), f"credits left: {limit - used:,}")
        return
    clips = all_clips(key, args.mock)
    if args.scenes:
        print("Scenes:", ", ".join(sorted(clips)))
        return
    secs = script_sections()
    missing = [name for _t, items in secs for who, name in items if who == "CLIP" and name not in clips]
    if missing:
        raise SystemExit("The script plays clips that are not made: " + ", ".join(missing))
    sections = [voice_section(i, items, clips, key, args.mock) for i, (_t, items) in enumerate(secs)]
    assemble(sections, [t for t, _i in secs], key, args.mock)


if __name__ == "__main__":
    sys.exit(main())
