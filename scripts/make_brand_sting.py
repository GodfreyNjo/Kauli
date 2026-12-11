"""Kauli's sonic logo and animated logo, made here from the real logo so there is nothing to license.

The sound is a call and an answer, like the two heads in the emblem: two notes from the blue side (on the left), two
from the orange side (on the right), then the five waveform bars as five quick bright ticks and one warm closing chord.
The picture follows the sound note for note: the arrows turn in, the disc lands on the first note, the name is written
across the call and answer, the bars rise with the ticks, and the closing line names what Kauli does today.

    python scripts/make_brand_sting.py          # writes marketing/brand/ and webapp/static/brand/

Outputs: the sonic logo (full and a short chime), the sting video in 16:9, 1:1 and 9:16, a poster, and the logo's layers
for the website's animated logo.
"""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOGO = ROOT / "webapp" / "static" / "kauli-logo-nav.png"
OUT = ROOT / "marketing" / "brand"
WEB = ROOT / "webapp" / "static" / "brand"
SR = 44100
FPS = 30
# What Kauli sells today (the old logo's "Swahili <-> English" line is out of date)
SERVICES = ["Transcription", "Translation", "Dubbing", "Subtitles"]
REACH = "76+ languages  ·  human review when it counts"
NAVY, ORANGE, BLUE, MUTED = (8, 40, 72), (244, 122, 10), (8, 120, 200), (70, 94, 122)

# the moments everything lines up on, in seconds
T_CALL = (0.40, 0.62)  # blue side
T_ANSWER = (0.84, 1.06)  # orange side
T_BARS = [1.06 + 0.055 * i for i in range(5)]
LENGTH = 4.0
DISC = (180, 193)  # the disc's middle in the logo file


# ---------------------------------------------------------------- sound


def hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def _t(dur: float) -> np.ndarray:
    return np.arange(int(dur * SR)) / SR


def mallet(m: float, dur: float = 1.6) -> np.ndarray:
    """A soft wooden mallet: the body note, a quick bright knock and a little air."""
    f, t = hz(m), _t(dur)
    s = (
        np.sin(2 * np.pi * f * t) * np.exp(-t / 0.55)
        + 0.32 * np.sin(2 * np.pi * 3.98 * f * t) * np.exp(-t / 0.07)
        + 0.10 * np.sin(2 * np.pi * 9.1 * f * t) * np.exp(-t / 0.018)
    )
    return s * np.minimum(1, t / 0.003)


def bell(m: float, dur: float = 2.4) -> np.ndarray:
    f, t = hz(m), _t(dur)
    s = sum(
        a * np.sin(2 * np.pi * f * r * t) * np.exp(-t / d)
        for a, r, d in ((1, 1, 1.1), (0.4, 2.0, 0.6), (0.18, 3.01, 0.3))
    )
    return s * np.minimum(1, t / 0.002)


def tick(m: float) -> np.ndarray:
    f, t = hz(m), _t(0.35)
    return np.sin(2 * np.pi * f * t) * np.exp(-t / 0.06) * np.minimum(1, t / 0.001)


def pad(notes: list[int], dur: float) -> np.ndarray:
    t = _t(dur)
    s = np.zeros_like(t)
    for m in notes:
        for detune in (-0.12, 0.0, 0.12):
            f = hz(m + detune / 12)
            s += np.sin(2 * np.pi * f * t) + 0.18 * np.sin(2 * np.pi * 2 * f * t)
    shape = np.minimum(1, t / 0.12) * np.exp(-np.maximum(0, t - 0.5) / 0.9)
    return s * shape / (3 * len(notes))


def whoosh(dur: float) -> np.ndarray:
    """Air turning, for the arrows: noise that brightens and swells, then stops on the first note."""
    rng = np.random.default_rng(27)
    n = int(dur * SR)
    noise = rng.standard_normal(n)
    out, low, band = np.zeros(n), 0.0, 0.0
    for i in range(n):  # a simple resonant filter whose pitch rises
        f = 300 + 3200 * (i / n) ** 2
        k = 2 * np.sin(np.pi * f / SR)
        low += k * band
        band += k * (noise[i] - low - 0.6 * band)
        out[i] = band
    return out * (np.linspace(0, 1, n) ** 2.2) * 0.35


def _put(buf: np.ndarray, sig: np.ndarray, at: float, gain: float, pan: float = 0.0) -> None:
    i = int(at * SR)
    n = min(len(sig), len(buf) - i)
    left, right = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    buf[i : i + n, 0] += sig[:n] * gain * left * 1.41
    buf[i : i + n, 1] += sig[:n] * gain * right * 1.41


def sonic_logo(total: float = 3.2, chime_only: bool = False) -> np.ndarray:
    buf = np.zeros((int(total * SR), 2))
    lead = 0.0 if chime_only else T_CALL[0]
    shift = T_CALL[0] - lead
    if not chime_only:
        _put(buf, whoosh(T_CALL[0]), 0.0, 0.8)
    for at, m in zip(T_CALL, (59, 64), strict=False):  # blue: B3, E4, from the left
        _put(buf, mallet(m), at - shift, 0.55, -0.45)
    for at, m in zip(T_ANSWER, (68, 71), strict=False):  # orange answers: G#4, B4, from the right
        _put(buf, mallet(m), at - shift, 0.5, 0.45)
    for i, (at, m) in enumerate(zip(T_BARS, (88, 90, 92, 95, 100), strict=False)):  # the five bars
        _put(buf, tick(m), at - shift, 0.12, -0.4 + 0.2 * i)
    _put(buf, bell(76), T_ANSWER[1] - shift, 0.22)
    _put(buf, pad([40, 52, 59, 64, 68], total - T_ANSWER[1] + shift), T_ANSWER[1] - shift, 0.5)
    fade = int(0.25 * SR)
    buf[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return buf / np.abs(buf).max() * 0.89  # about -1 dB


def write_wav(path: pathlib.Path, buf: np.ndarray) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(buf, -1, 1) * 32767).astype("<i2").tobytes())


def encode_audio(wav: pathlib.Path, stem: pathlib.Path) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-c:a", "libmp3lame", "-b:a", "192k", f"{stem}.mp3"], check=True
    )
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-c:a", "libopus", "-b:a", "96k", f"{stem}.ogg"], check=True
    )


# ---------------------------------------------------------------- the logo's parts


def _grow(mask: np.ndarray, px: int) -> np.ndarray:
    """The mask widened by px pixels, to take in the soft edge around a shape."""
    img = Image.fromarray((mask * 255).astype("uint8")).filter(ImageFilter.MaxFilter(2 * px + 1))
    return np.asarray(img) > 0


def _smooth_navy(rgb: np.ndarray, inside: np.ndarray, skip: np.ndarray) -> np.ndarray:
    """The disc's navy as a smooth gradient, from the plain navy only (not the bars, the button or their glow)."""
    from scipy.ndimage import gaussian_filter

    keep = (inside & ~skip).astype(float)
    weight = gaussian_filter(keep, 26)
    out = rgb.astype(float).copy()
    for c in range(3):
        guess = gaussian_filter(rgb[..., c] * keep, 26) / np.maximum(weight, 1e-6)
        out[..., c] = np.where(inside, guess, out[..., c])
    return np.clip(out, 0, 255)


def _boxes(solid: np.ndarray, shape: np.ndarray, pad: int) -> list:
    """One box per bar: the columns where the solid middles stand apart, and the rows the whole bar covers."""
    cols = np.where(solid.any(0))[0]
    runs, start = [], cols[0]
    for c0, c1 in zip(cols, cols[1:], strict=False):
        if c1 != c0 + 1:
            runs.append((start, c0))
            start = c1
    runs.append((start, cols[-1]))
    boxes = []
    for x0, x1 in runs:
        rows = np.where(shape[:, x0 : x1 + 1].any(1))[0]
        boxes.append((int(x0) - pad, int(rows.min()), int(x1) + 1 + pad, int(rows.max()) + 1))
    return boxes


def _masks(a: np.ndarray) -> dict:
    """Which pixels belong to which part."""
    r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    yy, xx = np.mgrid[0 : al.shape[0], 0 : al.shape[1]]
    cx, cy = DISC
    disc = (xx - cx) ** 2 + (yy - cy) ** 2 <= 110**2
    inner = (xx - cx) ** 2 + (yy - cy) ** 2 <= 98**2
    emblem = xx < 370
    orange = (r > 170) & (r > b + 60)
    bars = orange & (xx > 1040) & (yy < 150)
    triangle = orange & (xx > 560) & (xx < 720) & (yy > 150)
    # inside the disc: anything bright on the navy is the play button (white) or a wave bar (blue left, orange right)
    bright = inner & ((r + g + b) > 230) & (al > 128)
    white = bright & (r > 170) & (g > 170) & (b > 170)
    wave_b = bright & ~white & (b > r) & (xx < 155)
    wave_o = bright & ~white & (r >= b) & (xx > 212)
    return {
        "disc": emblem & disc,
        "play": _grow(white, 4) & inner & (xx > 156) & (xx < 217),
        "wave-blue": _grow(wave_b, 4) & inner & (xx < 156),
        "wave-orange": _grow(wave_o, 4) & inner & (xx > 211),
        "blue": emblem & ~disc & (b >= r),
        "orange": emblem & ~disc & (r > b),
        "letters": ~emblem & ~bars & ~triangle,
        "triangle": triangle,
        "bars": bars,
        # helpers, not layers
        "_bright": bright,
        "_wave_b": wave_b,
        "_wave_o": wave_o,
        "_middle": (xx - cx) ** 2 + (yy - cy) ** 2 <= 95**2,
        "_bars_solid": bars & (al > 128) & (r > 200) & (yy < 135),
    }


def layers() -> dict:
    """Cuts the real logo into its parts: the blue side, the orange side, the disc and what is in it (the play button,
    the blue and orange waves), the letters, the triangle in the A, and the five bars over the I."""
    a = np.asarray(Image.open(LOGO).convert("RGBA")).astype(int)
    m = _masks(a)
    out = {}
    for name, mask in m.items():
        if name.startswith("_"):
            continue
        px = a.copy()
        px[..., 3] = np.where(mask, a[..., 3], 0)
        if name == "disc":  # the disc without its contents: the navy carries on underneath
            px[..., :3] = _smooth_navy(a[..., :3], m["_middle"], _grow(m["_bright"], 9))
        out[name] = Image.fromarray(px.astype("uint8"), "RGBA")
    out["bar_boxes"] = _boxes(m["_bars_solid"], m["bars"], 3)  # the solid middles stand apart; the soft edges touch
    out["wave_blue_boxes"] = _boxes(m["_wave_b"], m["wave-blue"], 3)
    out["wave_orange_boxes"] = _boxes(m["_wave_o"], m["wave-orange"], 3)
    out["play_box"] = Image.fromarray((m["play"] * 255).astype("uint8")).getbbox()
    out["disc_center"] = DISC
    out["size"] = (a.shape[1], a.shape[0])
    return out


def export_web_layers(parts: dict) -> None:
    WEB.mkdir(parents=True, exist_ok=True)
    for name in ("disc", "play", "wave-blue", "wave-orange", "blue", "orange", "letters", "triangle", "bars"):
        img = _scaled(parts[name], 0.5)  # 602 x 162: sharp up to 81px tall on a high-density screen
        img.save(WEB / f"logo-{name}.webp", "WEBP", quality=88, method=6)


# ---------------------------------------------------------------- the picture


def ease_out(p: float) -> float:
    p = min(max(p, 0.0), 1.0)
    return 1 - (1 - p) ** 3


def ease_back(p: float) -> float:
    p = min(max(p, 0.0), 1.0)
    c = 1.70158
    return 1 + (c + 1) * (p - 1) ** 3 + c * (p - 1) ** 2


def pulse(t: float, hits, width: float = 0.16, amount: float = 0.045) -> float:
    return 1 + sum(amount * np.exp(-(((t - h) / width) ** 2) * 6) * (t >= h - 0.02) for h in hits)


def _alive(t: float) -> float:
    """How much the bars move while the logo holds: none during the build, gently after, and still again at the end."""
    return float(np.clip((t - 1.45) / 0.35, 0, 1) * np.clip((LENGTH - 0.45 - t) / 0.35, 0, 1))


def _rise(canvas: Image.Image, layer: Image.Image, boxes: list, starts: list, bounce, t: float, grow: float) -> None:
    """Bars that grow from their middle at their start times, bounce on a later note, then move like a live meter."""
    for i, (x0, y0, x1, y1) in enumerate(boxes):
        k = ease_back((t - starts[i]) / grow)
        if k <= 0.01:
            continue
        if bounce is not None:
            k *= pulse(t, [bounce + 0.035 * i], width=0.14, amount=0.26)
        k *= 1 + 0.11 * np.sin(2 * np.pi * (1.6 + 0.43 * i) * t + 1.7 * i) * _alive(t)
        bar = layer.crop((x0, y0, x1, y1))
        bh = max(1, int((y1 - y0) * k))
        bar = bar.resize((x1 - x0, bh), Image.LANCZOS)
        canvas.alpha_composite(bar, (x0, max(0, int((y0 + y1) / 2 - bh / 2))))


def _font(size: int, bold: bool) -> ImageFont.FreeTypeFont:
    names = ("Inter-Bold-slnt=0.ttf", "segoeuib.ttf") if bold else ("Inter-Regular-slnt=0.ttf", "segoeui.ttf")
    for n in names:
        p = pathlib.Path("/mnt/c/Windows/Fonts") / n
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("-Bold" if bold else "") + ".ttf", size)


def _with_alpha(img: Image.Image, k: float) -> Image.Image:
    if k >= 1:
        return img
    out = img.copy()
    out.putalpha(img.getchannel("A").point(lambda v: int(v * max(k, 0))))
    return out


def _scaled(img: Image.Image, s: float) -> Image.Image:
    w, h = img.size
    return img.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)


def _background(size: tuple) -> Image.Image:
    w, h = size
    y = np.linspace(0, 1, h)[:, None]
    x = np.linspace(0, 1, w)[None, :]
    glow = np.exp(-(((x - 0.5) * 1.6) ** 2 + ((y - 0.45) * 1.9) ** 2) * 2.2)
    base = np.array([243, 248, 253])[None, None, :] * (1 - 0.05 * y[..., None]) + 12 * glow[..., None]
    return Image.fromarray(np.clip(base, 0, 255).astype("uint8"), "RGB").convert("RGBA")


def _sides(big: Image.Image, parts: dict, t: float) -> None:
    """The two sides turn in towards each other around the disc, with the air sound, and glow on their own notes."""
    cx, cy = parts["disc_center"]
    p = ease_out(t / T_CALL[0])
    if p <= 0:
        return
    for name, sign in (("blue", 1), ("orange", -1)):
        glow = pulse(t, T_CALL if name == "blue" else T_ANSWER, amount=0.035)
        layer = parts[name].rotate(sign * 140 * (1 - p), resample=Image.BICUBIC, center=(cx, cy))
        if glow != 1:
            sc = _scaled(layer, glow)
            layer = Image.new("RGBA", layer.size)
            layer.alpha_composite(sc, (int(cx - cx * glow), int(cy - cy * glow)))
        big.alpha_composite(_with_alpha(layer, p))


def _pop(canvas: Image.Image, layer: Image.Image, box: tuple, k: float) -> None:
    """A part that grows out of its own middle."""
    if k <= 0.01:
        return
    piece = _scaled(layer.crop(box), k)
    mx, my = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    canvas.alpha_composite(piece, (int(mx - piece.width / 2), int(my - piece.height / 2)))


def _disc(big: Image.Image, parts: dict, t: float) -> None:
    """The disc lands empty on the first note; the blue waves rise on the call, the orange waves on the answer, and the
    play button lands on the closing chord. The disc and what is in it breathe together on every note."""
    cx, cy = parts["disc_center"]
    d = ease_back((t - (T_CALL[0] - 0.18)) / 0.3)
    if d <= 0.01:
        return
    group = parts["disc"].copy()
    _rise(
        group,
        parts["wave-blue"],
        parts["wave_blue_boxes"],
        [T_CALL[0] + 0.035 * i for i in range(4)],
        T_CALL[1],
        t,
        0.22,
    )
    _rise(
        group,
        parts["wave-orange"],
        parts["wave_orange_boxes"],
        [T_ANSWER[0] + 0.035 * i for i in range(4)],
        T_ANSWER[1],
        t,
        0.22,
    )
    _pop(group, parts["play"], parts["play_box"], ease_back((t - T_ANSWER[1]) / 0.32))
    disc = _scaled(group.crop((cx - 115, cy - 115, cx + 115, cy + 115)), d * pulse(t, T_CALL[1:] + T_ANSWER))
    big.alpha_composite(_with_alpha(disc, min(1, d * 1.5)), (int(cx - disc.width / 2), int(cy - disc.height / 2)))


def _name(big: Image.Image, parts: dict, t: float) -> None:
    """The name is written from left to right across the call and the answer."""
    q = ease_out((t - T_CALL[1]) / (T_ANSWER[1] - T_CALL[1] + 0.12))
    if q <= 0:
        return
    letters = parts["letters"]
    w, h = letters.size
    edge = 370 + (w - 370 + 60) * q
    ramp = np.tile(np.clip((edge - np.arange(w)) / 60, 0, 1), (h, 1)) * 255
    shown = letters.copy()
    shown.putalpha(Image.fromarray(np.minimum(np.asarray(letters.getchannel("A")), ramp).astype("uint8")))
    big.alpha_composite(shown, (0, int(14 * (1 - q))))


def frame(t: float, parts: dict, size: tuple, scale: float, origin: tuple, bg: Image.Image) -> Image.Image:
    canvas = bg.copy()
    big = Image.new("RGBA", parts["size"])
    _sides(big, parts, t)
    _disc(big, parts, t)
    _name(big, parts, t)
    _pop(big, parts["triangle"], parts["triangle"].getbbox(), ease_back((t - T_ANSWER[0]) / 0.28))  # the A's triangle
    _rise(big, parts["bars"], parts["bar_boxes"], T_BARS, None, t, 0.26)  # the five bars, with the five ticks
    logo = _scaled(big, scale)
    canvas.alpha_composite(logo, origin)
    _tagline(canvas, t, origin[1] + logo.height, scale)
    return canvas.convert("RGB")


def _tagline(canvas: Image.Image, t: float, top: int, scale: float) -> None:
    w = canvas.width
    draw = ImageDraw.Draw(canvas)
    f1, f2 = _font(int(46 * scale), True), _font(int(32 * scale), False)
    a = ease_out((t - 1.45) / 0.45)
    if a > 0:
        dot = "  ·  "
        words = []
        for i, s in enumerate(SERVICES):
            words.append((s, NAVY))
            if i < len(SERVICES) - 1:
                words.append((dot, ORANGE))
        total = sum(draw.textlength(s, font=f1) for s, _ in words)
        x, y = (w - total) / 2, top + 46 * scale + 18 * (1 - a)
        layer = Image.new("RGBA", canvas.size)
        ld = ImageDraw.Draw(layer)
        for s, col in words:
            ld.text((x, y), s, font=f1, fill=col + (int(255 * a),))
            x += draw.textlength(s, font=f1)
        canvas.alpha_composite(layer)
    b = ease_out((t - 1.8) / 0.45)
    if b > 0:
        layer = Image.new("RGBA", canvas.size)
        ld = ImageDraw.Draw(layer)
        tw = ld.textlength(REACH, font=f2)
        ld.text(((w - tw) / 2, top + 122 * scale + 14 * (1 - b)), REACH, font=f2, fill=MUTED + (int(255 * b),))
        canvas.alpha_composite(layer)


def render_video(parts: dict, size: tuple, scale: float, audio_wav: pathlib.Path, out: pathlib.Path) -> None:
    lw, lh = int(parts["size"][0] * scale), int(parts["size"][1] * scale)
    origin = ((size[0] - lw) // 2, int(size[1] * 0.5 - lh * 0.78))
    bg = _background(size)
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(int(LENGTH * FPS)):
            frame(i / FPS, parts, size, scale, origin, bg).save(f"{tmp}/f{i:04d}.png")
        video = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-preset", "slow"]
        audio = ["-c:a", "aac", "-b:a", "192k", "-af", "apad", "-t", str(LENGTH), "-movflags", "+faststart"]
        inputs = ["-framerate", str(FPS), "-i", f"{tmp}/f%04d.png", "-i", str(audio_wav)]
        subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, *video, *audio, str(out)], check=True)
        if size == (1920, 1080):
            frame(LENGTH - 0.1, parts, size, scale, origin, bg).save(OUT / "kauli-logo-poster.png", optimize=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    WEB.mkdir(parents=True, exist_ok=True)
    full, chime = OUT / "kauli-sonic-logo.wav", OUT / "kauli-chime.wav"
    write_wav(full, sonic_logo())
    write_wav(chime, sonic_logo(total=2.2, chime_only=True))
    for wav in (full, chime):
        encode_audio(wav, OUT / wav.stem)
        encode_audio(wav, WEB / wav.stem)
    parts = layers()
    export_web_layers(parts)
    for name, size, scale in (("16x9", (1920, 1080), 1.2), ("1x1", (1080, 1080), 0.78), ("9x16", (1080, 1920), 0.78)):
        render_video(parts, size, scale, full, OUT / f"kauli-logo-sting-{name}.mp4")
    for f in (
        "kauli-logo-sting-16x9.mp4",
        "kauli-logo-sting-9x16.mp4",
        "kauli-logo-sting-1x1.mp4",
        "kauli-logo-poster.png",
    ):
        shutil.copyfile(OUT / f, WEB / f)  # the staff Brand kit downloads them from the site
    print("written to", OUT, "and", WEB)


if __name__ == "__main__":
    main()
