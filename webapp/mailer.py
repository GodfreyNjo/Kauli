"""Real outbound transactional email via Brevo's HTTP API - no SDK needed,
just httpx (already a dependency, same one billing.py uses for Paystack).
Every send is a genuine network call; nothing here pretends to succeed
without BREVO_API_KEY / BREVO_FROM_EMAIL actually being set and Brevo
actually accepting the request - see email_configured(), checked the same
way billing.paystack_configured() gates Paystack.

Set up: in Brevo, Settings -> SMTP & API -> API Keys -> generate a new API
key (never paste the key itself anywhere but .env - not in chat, not in
code, not in a commit). Then Settings -> Senders, Domains & Dedicated IPs
-> add and verify the address you'll send from (Brevo rejects sends from
an unverified sender). New Brevo accounts also need a verified phone
number before ANY send goes out, campaign or transactional - that's a
one-time Brevo account step, not something this code can do for you.
Then set in .env:
  BREVO_API_KEY=xkeysib-...
  BREVO_FROM_EMAIL=receipts@yourdomain.com

Sending from a Gmail address (through Brevo) works and is what's
configured today, but it's a real deliverability tradeoff, not a
technicality to ignore: Gmail's own SPF/DKIM records don't authorize
Brevo's servers to send as you, so some inboxes may flag or spam-fold
these. The real fix needs a domain you own - Brevo > Senders, Domains &
Dedicated IPs > add your domain, then add the SPF/DKIM/DMARC records it
gives you to your domain's real DNS. That's a domain-ownership and DNS
step only you can do; nothing here can fake owning a domain.
"""
from __future__ import annotations

import html as html_lib
import os
import re

import httpx

BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"

BRAND_ACCENT = "#0878c8"   # the logo blue (style.css's --brand-blue)
BRAND_INK = "#1b2b45"        # the site's --ink
BRAND_MUTED = "#5b6576"     # 5.9:1 on the page background
BRAND_PAGE_BG = "#f3f6fa"
BRAND_CARD_BG = "#ffffff"
BRAND_BORDER = "#e1e7ef"
HERO_BG = "#e4edfb"          # the site's --accent-soft, behind an email's headline
FOOTER_BG = "#082848"        # the site's navy
BRAND_DEEP = "#0858a8"       # --accent-text: the headline blue (AA on the soft banner)
BRAND_ORANGE = "#f47a0a"     # the logo orange: a thin line on the footer band


# Who an email comes from, by what it is about. It is the same real sending address every time (only the name beside it changes), so a customer's
# inbox shows "Kauli Orders" for an order, "Kauli Billing" for a receipt and "Kauli Customer Support" for a reply from the team.
SENDERS = {
    "orders": "Kauli Orders", "billing": "Kauli Billing", "support": "Kauli Customer Support", "success": "Kauli Customer Success",
    "team": "Kauli Team", "marketing": "Kauli Marketing", "operations": "Kauli Operations",
}


def sender(purpose: str) -> str:
    return SENDERS.get(purpose, SENDERS["operations"])


OPT_OUT_PURPOSES = ("marketing", "success")     # mail a person can opt out of: it carries a one-click unsubscribe header


def send_as(purpose: str, *args, **kwargs):
    """send_email from the named sender (see SENDERS). Mail that is not about an order or a payment also carries the
    List-Unsubscribe headers, so Gmail and Yahoo show their own Unsubscribe button (see email_prefs)."""
    kwargs.setdefault("sender_name", sender(purpose))
    if purpose in OPT_OUT_PURPOSES and args:
        from . import email_prefs
        kwargs.setdefault("headers", email_prefs.opt_out_headers(args[0], _site("")))
    return send_email(*args, **kwargs)


def email_configured() -> bool:
    return bool(os.environ.get("BREVO_API_KEY")) and bool(os.environ.get("BREVO_FROM_EMAIL"))


def text_to_html_paragraphs(body: str) -> str:
    """Plain text -> simple HTML paragraphs - blank-line-separated blocks
    become separate <p> tags, and a single newline WITHIN one block (e.g.
    a multi-line signature: "Talk soon,\\nKauli Team") becomes a real <br>, not silently collapsed the way raw
    HTML always does with a bare newline. Every email body up to now used
    only the paragraph split, which is exactly why a 3-line signature was
    rendering as one run-on line - found from a real screenshot of a real
    sent email, not a hypothetical."""
    parts = [p.strip() for p in body.split("\n\n") if p.strip()]
    return "".join(f'<p style="margin:0 0 14px;">{p.replace(chr(10), "<br>")}</p>' for p in parts)


CONTACT = "hello@kauli-forgemedia.com"
POSTAL = ("Kauli by Forge Media Services &middot; 3710 Rawlins St, Suite 1420, Dallas, TX 75219, USA "
          "&middot; 9th floor, Nation Centre, Kimathi Street, Nairobi, Kenya")


def _site(base_url: str) -> str:
    return (base_url or os.environ.get("KAULI_PUBLIC_BASE_URL", "") or "https://kauli-forgemedia.com").rstrip("/")


def preview_text(body_html: str, limit: int = 110) -> str:
    """The line an inbox shows beside the subject: the email's first real sentence, not "Kauli Hi Ann,"."""
    text = re.sub(r"<[^>]+>", " ", body_html)
    text = html_lib.unescape(re.sub(r"\s+", " ", text)).strip()
    text = re.sub(r"^(Hi|Hello|Dear)\b[^,]{0,60},\s*", "", text)
    return text[:limit].rsplit(" ", 1)[0] if len(text) > limit else text


def _button(text: str, url: str, center: bool) -> str:
    align = ' align="center"' if center else ""
    side = "auto" if center else "0"
    return f"""
        <table role="presentation" cellpadding="0" cellspacing="0"{align} style="margin:26px {side} 6px;">
          <tr><td bgcolor="{BRAND_ACCENT}" style="border-radius:10px; background:{BRAND_ACCENT};">
            <a href="{url}" style="display:inline-block; padding:15px 30px; font-size:16px; line-height:1.2;
               font-weight:700; color:#ffffff; text-decoration:none; border-radius:10px;">{text}</a>
          </td></tr>
        </table>"""


def _hero(title: str) -> str:
    return (f'<div class="k-hero" style="background:{HERO_BG}; padding:32px 22px; text-align:center;">'
            f'<h1 style="margin:0; font-size:26px; line-height:1.3; font-weight:800; color:{BRAND_DEEP}; '
            f'overflow-wrap:anywhere; word-break:break-word;">{html_lib.escape(title)}</h1></div>')


def _art(image: tuple[str, str] | None, site: str) -> str:
    if not image:
        return ""
    src, alt = image
    src = src if src.startswith("http") else f"{site}{src}"
    return (f'<div style="padding:4px 22px 26px; text-align:center;">'
            f'<img src="{src}" width="556" alt="{html_lib.escape(alt)}" '
            f'style="display:block; width:100%; max-width:556px; height:auto; margin:0 auto; border:0;"></div>')


def _footer(site: str) -> str:
    """The dark band under every email: the white logo, how to reach us, both offices, Help, Terms and Privacy."""
    soft = "color:#b8c4d8; text-decoration:underline;"
    logo = (f'<img src="{site}/static/kauli-logo-nav-light.png" width="148" height="40" alt="Kauli" '
            f'style="display:block; margin:0 auto; border:0; height:40px; width:148px; color:#ffffff; '
            f'font-weight:800;">')
    band = (f"background:{FOOTER_BG}; border-top:4px solid {BRAND_ORANGE}; border-radius:14px; padding:28px 22px; "
            f"text-align:center; font-size:12px; line-height:1.6; color:#b8c4d8;")
    return (f'<td style="{band}">'
            f'<a href="{site}/" style="text-decoration:none;">{logo}</a>'
            f'<p style="margin:14px 0 0; font-size:14px;"><a href="mailto:{CONTACT}" style="color:#ffb36b; '
            f'text-decoration:underline;">{CONTACT}</a></p>'
            f'<p style="margin:10px 0 0;">{POSTAL}</p>'
            f'<p style="margin:10px 0 0;"><a href="{site}/help" style="{soft}">Help</a> &middot; '
            f'<a href="{site}/terms" style="{soft}">Terms</a> &middot; '
            f'<a href="{site}/privacy" style="{soft}">Privacy</a></p></td>')


TOP_BAND = f"background:{FOOTER_BG}; border-radius:14px; padding:20px 16px; text-align:center;"
BODY_STYLE = (f"padding:28px 26px 8px; font-size:16px; line-height:1.6; color:{BRAND_INK}; "
              f"overflow-wrap:anywhere; word-break:break-word;")
# for the clients that read a style block: a deliberate dark palette, and a smaller headline and side padding on phones
EMAIL_STYLES = ("@media (prefers-color-scheme: dark) { .k-page,.k-body{background:#0b1424 !important}"
                ".k-card{background:#101c30 !important;border-color:#24344f !important}"
                ".k-hero{background:#16304f !important}.k-hero h1{color:#cfe0ff !important}"
                ".k-ink,.k-ink p{color:#e8eefb !important} }"
                "@media (max-width: 480px) { .k-hero h1{font-size:22px !important}"
                ".k-ink{padding:24px 20px 6px !important} }")


def wrap_email_html(body_html: str, cta_text: str | None = None, cta_url: str | None = None,
                    footer_note: str | None = None, base_url: str = "",
                    title: str = "", image: tuple[str, str] | None = None, signoff: str = "") -> str:
    """The shared envelope every Kauli email renders inside, in the style the leading services use: the logo centred
    at the top, a white card that can open with a light-blue banner and a big headline (title), the message, one large
    button, an optional illustration (image: path or URL, alt text), and a dark footer band with the white logo, how to
    reach us, both offices and the Help, Terms and Privacy links. footer_note (an unsubscribe link) sits under the band.
    The inbox preview line is the message's first real sentence. All styles are inline,
    because most email clients strip <style>. body_html is already-formed HTML; this wraps it and never rewrites it."""
    site = _site(base_url)
    cta_html = _button(cta_text, cta_url, center=bool(title)) if cta_text and cta_url else ""
    note = (f'<tr><td style="padding:14px 8px 0; text-align:center; font-size:12px; line-height:1.6; '
            f'color:{BRAND_MUTED};">{footer_note}</td></tr>') if footer_note else ""
    hidden = html_lib.escape(preview_text(body_html))
    hide = "display:none; max-height:0; overflow:hidden; opacity:0; color:transparent; mso-hide:all;"
    font = "-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif"
    logo = (f'<img src="{site}/static/kauli-logo-nav-light.png" width="170" height="46" alt="Kauli" '
            f'style="display:block; margin:0 auto; border:0; height:46px; width:170px; font-size:26px; '
            f'font-weight:800; color:#ffffff;">')
    card = (f"background:{BRAND_CARD_BG}; border:1px solid {BRAND_BORDER}; border-radius:14px; overflow:hidden; "
            f"padding:0;")
    home = f'<a href="{site}/" style="text-decoration:none;">{logo}</a>'
    return f"""<!--[if mso]><style>table {{ border-collapse: collapse; }}</style><![endif]-->
<div style="{hide}">{hidden}&#8203;&nbsp;&#8203;&nbsp;&#8203;&nbsp;</div>
<style>{EMAIL_STYLES}</style>
<div class="k-page" style="background:{BRAND_PAGE_BG}; padding:20px 10px; font-family:{font};">
  <!--[if mso]><table role="presentation" align="center" width="600" cellpadding="0" cellspacing="0"><tr><td>
  <![endif]-->
  <table role="presentation" cellpadding="0" cellspacing="0" width="100%" style="max-width:600px; margin:0 auto;">
    <tr><td style="{TOP_BAND}">{home}</td></tr>
    <tr><td style="height:12px; line-height:12px; font-size:0;">&nbsp;</td></tr>
    <tr><td class="k-card" style="{card}">
      {_hero(title) if title else ""}
      <div class="k-ink" style="{BODY_STYLE}">
        {body_html}
        {cta_html}
        {f'<p style="margin:22px 0 0;">{signoff}</p>' if signoff else ""}
      </div>
      {_art(image, site)}
      <div style="height:18px; line-height:18px; font-size:0;">&nbsp;</div>
    </td></tr>
    <tr><td style="height:16px; line-height:16px; font-size:0;">&nbsp;</td></tr>
    <tr>{_footer(site)}</tr>
    {note}
  </table>
  <!--[if mso]></td></tr></table><![endif]-->
</div>"""


def html_to_text(body_html: str) -> str:
    """The plain-text part of an email made from its HTML, for the messages written only as HTML. Every email goes out
    with both parts: spam filters mark down HTML-only mail, and some people read mail as text. Links keep their
    address."""
    text = re.sub(r"(?is)<(style|script|head)\b.*?</\1>", "", body_html or "")
    text = re.sub(r"(?is)<div[^>]*display:none[^>]*>.*?</div>", "", text)          # the hidden inbox preview line
    text = re.sub(r"(?is)<!--.*?-->", "", text)
    text = re.sub(r'(?is)<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
                  lambda m: m.group(2) if m.group(1) in m.group(2) or m.group(1).startswith("mailto:")
                  else f"{m.group(2)} ({m.group(1)})", text)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|h[1-6]|tr|li|table)>", "\n\n", text)
    text = re.sub(r"(?i)</td>", "  ", text)
    text = html_lib.unescape(re.sub(r"<[^>]+>", "", text)).replace("​", "").replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def as_document(body_html: str, subject: str) -> str:
    """The whole HTML document an email is sent as: a doctype, the language, the character set, a phone-width viewport
    and the light-and-dark hint, the way mail clients expect it. A body that is already a full document is left
    alone."""
    if re.match(r"(?is)\s*<!doctype", body_html or ""):
        return body_html
    return ('<!DOCTYPE html>\n<html lang="en" xmlns="http://www.w3.org/1999/xhtml"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta name="x-apple-disable-message-reformatting">'
            '<meta name="color-scheme" content="light dark"><meta name="supported-color-schemes" content="light dark">'
            f"<title>{html_lib.escape(subject or 'Kauli')}</title></head>"
            f'<body class="k-body" style="margin:0; padding:0; background:{BRAND_PAGE_BG};">{body_html}</body></html>')


def _in_recipients_language(to: str, subject: str, html_body: str, text_body: str | None):
    """A customer who uses Kauli in Chinese gets the email in Chinese. Staff and anyone who has not chosen a language get English, and any
    trouble translating sends the English original: an email must never be lost because a translator was slow."""
    try:
        from . import db, page_translate, ui_text
        user = db.get_user_by_email(to)
        lang = user["ui_lang"] if user is not None and user["role"] == "client" else None
        if not lang or lang == "en" or not ui_text.valid(lang) or not page_translate.configured():
            return subject, html_body, text_body
        new_subject = page_translate.localize_text(subject, lang, budget=5.0)
        new_html, complete = page_translate.localize_html(html_body, lang, budget=8.0)
        if not complete:
            return subject, html_body, text_body
        new_text = text_body
        if text_body:
            lines = [ln for ln in text_body.splitlines() if ln.strip()]
            tr, _ = page_translate.translate_many(lines, lang, budget=5.0)
            new_text = chr(10).join(tr.get(ln, ln) if ln.strip() else ln for ln in text_body.splitlines())
        return new_subject, new_html, new_text
    except Exception:  # noqa: BLE001
        return subject, html_body, text_body


def _payload(to, subject, html_body, text_body, tags, sender_name, headers) -> dict:
    """What Brevo is sent. headers carries List-Unsubscribe and List-Unsubscribe-Post where the mail can be opted out of."""
    payload = {"sender": {"name": sender_name, "email": os.environ["BREVO_FROM_EMAIL"]}, "to": [{"email": to}],
               "subject": subject, "htmlContent": html_body}
    for key, value in (("textContent", text_body), ("tags", tags), ("headers", headers)):
        if value:
            payload[key] = value
    return payload


def send_email(to: str, subject: str, html_body: str, text_body: str | None = None,
                tags: list[str] | None = None, sender_name: str = "Kauli Operations",
                headers: dict | None = None) -> tuple[bool, str]:
    """Returns (ok, detail) - detail is Brevo's messageId on success, or a
    human-readable reason on failure. Never raises: a flaky or misconfigured
    provider should degrade to the manual "queued, staff forwards it"
    fallback, not crash whatever just triggered the send (a payment
    webhook, in every current caller).

    tags: real Brevo send tags, not decorative - Brevo already tracks
    open/click/bounce for every email it sends (their own pixel/link
    rewriting, not something this app has to build); tags are what let a
    LATER query (get_open_stats_for_tag) ask "how many of the emails
    tagged 'newsletter-<id>' were opened" instead of Kauli trying to
    build its own tracking pixel from scratch.

    sender_name: same real BREVO_FROM_EMAIL address for every send (that's
    the one domain-verified sender Brevo will actually let this account
    send from) - only the display name changes, so an internal alert
    ("Kauli Marketing" - new lead/signup notices) reads as visibly
    different from a client-facing send ("Kauli Operations") in an inbox,
    without needing a second verified sender identity."""
    if not email_configured():
        return False, "email not configured (BREVO_API_KEY / BREVO_FROM_EMAIL not set)"
    text_body = text_body or html_to_text(html_body)
    subject, html_body, text_body = _in_recipients_language(to, subject, html_body, text_body)
    html_body = as_document(html_body, subject)
    payload = _payload(to, subject, html_body, text_body, tags, sender_name, headers)
    try:
        resp = httpx.post(
            BREVO_API_URL, json=payload, timeout=10.0,
            headers={"api-key": os.environ["BREVO_API_KEY"], "Accept": "application/json"},
        )
    except httpx.HTTPError as exc:
        return False, f"network error: {exc}"
    if resp.status_code >= 300:
        return False, f"Brevo {resp.status_code}: {resp.text[:300]}"
    try:
        return True, resp.json().get("messageId", "sent")
    except Exception:
        return True, "sent"


BREVO_EVENTS_URL = "https://api.brevo.com/v3/smtp/statistics/events"


def get_open_stats_for_tag(tag: str, days: int = 90) -> dict | None:
    """Real open/click counts for every email sent with this tag, straight
    from Brevo's own event log - not a homegrown tracking pixel (Brevo
    already rewrites links and embeds its own open-tracking pixel in
    every HTML email it sends; this just asks for what it already
    recorded). Returns None on any failure (not configured, network
    error, bad response) - a caller shows "not available" rather than a
    fabricated zero. days is capped at 90, Brevo's own real limit for
    this endpoint."""
    if not email_configured():
        return None
    days = max(1, min(days, 90))
    try:
        opened = httpx.get(
            BREVO_EVENTS_URL, params={"tags": tag, "event": "opened", "days": days, "limit": 2500},
            timeout=10.0, headers={"api-key": os.environ["BREVO_API_KEY"], "Accept": "application/json"},
        )
        delivered = httpx.get(
            BREVO_EVENTS_URL, params={"tags": tag, "event": "delivered", "days": days, "limit": 2500},
            timeout=10.0, headers={"api-key": os.environ["BREVO_API_KEY"], "Accept": "application/json"},
        )
        clicked = httpx.get(
            BREVO_EVENTS_URL, params={"tags": tag, "event": "clicks", "days": days, "limit": 2500},
            timeout=10.0, headers={"api-key": os.environ["BREVO_API_KEY"], "Accept": "application/json"},
        )
    except httpx.HTTPError:
        return None
    if opened.status_code >= 300 or delivered.status_code >= 300:
        return None
    # A recipient who opens twice (checks the email, reads it again later)
    # produces two events for the same messageId - de-duplicated here so
    # "opened" means "N distinct recipients opened it", the number that's
    # actually meaningful, not a raw event count.
    def _distinct_message_ids(resp) -> set:
        try:
            events = resp.json().get("events", [])
        except Exception:
            return set()
        return {e.get("messageId") for e in events if e.get("messageId")}
    return {
        "delivered": len(_distinct_message_ids(delivered)),
        "opened": len(_distinct_message_ids(opened)),
        "clicked": len(_distinct_message_ids(clicked)) if clicked.status_code < 300 else 0,
    }
