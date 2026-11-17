"""The "your order is ready" email, written the way the leading services write it.

The subject says what is ready and names the file, so it can be found later. The body says what was made (service,
languages, length, Instant AI or human-reviewed), what the person can do next, and has one button. Instant AI is always
labelled as machine-made and not reviewed by a person. Names and file names are escaped: they come from the customer.
"""
from __future__ import annotations

import html
import sys

TEAM = "Kauli Team"
WHAT = {"transcribe": ("transcript", "Transcription"), "translate": ("translation", "Transcription and translation"),
        "dub": ("dubbed version", "Dubbing")}


def _get(order, key, default=None):
    try:
        value = order[key]
    except (KeyError, IndexError):
        return default
    return default if value is None else value


def _language(code) -> str:
    names = getattr(sys.modules.get("webapp.app"), "LANGUAGE_NAMES", None) or {}
    return str(names.get(code) or code or "")


def _short(name: str, limit: int = 60) -> str:
    name = (name or "your recording").strip()
    return name if len(name) <= limit else name[: limit - 3] + "..."


def facts(order) -> list[tuple[str, str]]:
    """The few lines that say exactly what this order was."""
    rows = []
    service = _get(order, "service_level")
    if service in WHAT:
        rows.append(("Service", WHAT[service][1]))
    src, tgt = _language(_get(order, "source_lang")), _language(_get(order, "target_lang"))
    if src:
        rows.append(("Language", src if not tgt or tgt == src else f"{src} to {tgt}"))
    minutes = _get(order, "duration_minutes")
    if minutes:
        rows.append(("Length", f"{float(minutes):.0f} min" if float(minutes) >= 1 else "under a minute"))
    tier = _get(order, "review_tier")
    if tier:
        rows.append(("Made with", "Human review" if tier in ("human", "studio") else "Instant AI"))
    return rows


def ready(order, name: str, link: str | None) -> tuple[str, str, str]:
    """(subject, plain text, inner HTML) for the ready email."""
    noun = WHAT.get(_get(order, "service_level"), ("order",))[0]
    file = _short(_get(order, "original_filename", ""))
    subject = f"Your {noun} is ready: {file}"
    lines = [f"Your {noun} of \"{file}\" is ready."]
    if _get(order, "is_free_preview"):
        lines.append("Open it to read it beside your recording. To download it or edit it, you pay for this order "
                     "on the order page, and you see the price first.")
    else:
        lines.append("Open it to read it beside your recording, fix any word, and download it as Word, PDF, SRT, VTT "
                     "and more.")
    if _get(order, "review_tier") == "ai":
        lines.append("Made with Instant AI: machine transcription that is not reviewed by a person, so check names "
                     "and numbers before you publish.")
    rows = facts(order)
    text = (f"Hi {name},\n\n" + "\n\n".join(lines) + "\n\n"
            + "".join(f"{k}: {v}\n" for k, v in rows)
            + (f"\n{link}\n" if link else "\nSign in to your Kauli account to open it.\n")
            + f"\nTalk soon,\n{TEAM}")
    table = "".join(
        f'<tr><td style="padding:6px 14px 6px 0; color:#5b6576; white-space:nowrap;">{html.escape(k)}</td>'
        f'<td style="padding:6px 0; font-weight:600;">{html.escape(v)}</td></tr>' for k, v in rows)
    inner = (f'<p style="margin:0 0 14px;">Hi {html.escape(name)},</p>'
             f'<p style="margin:0 0 14px; font-size:17px; font-weight:700;">{html.escape(lines[0])}</p>'
             + (f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:0 0 16px; font-size:14px;">'
                f'{table}</table>'
                if table else "")
             + "".join(f'<p style="margin:0 0 14px;">{html.escape(x)}</p>' for x in lines[1:])
             + ("" if link else '<p style="margin:0 0 14px;">Sign in to your Kauli account to open it.</p>')
             )
    return subject, text, inner


ART = ("/static/email/ready.png", "A recording turned into a finished transcript")


SIGNOFF = f"Talk soon,<br>{TEAM}"          # under the button, the way the leading services lay it out


def title(order) -> str:
    noun = WHAT.get(_get(order, "service_level"), ("order",))[0]
    return f"Your {noun} is ready!"


def button(order) -> str:
    noun = WHAT.get(_get(order, "service_level"), ("order",))[0]
    return f"Open your {noun}"
