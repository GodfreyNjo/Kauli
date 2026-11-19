"""Which video links we will fetch, and what to say when one cannot be fetched.

A person can paste a link instead of uploading a file. Only the addresses of known video sites are accepted:
the downloader behind this (yt-dlp) would otherwise try to open *any* address it is given, and an address on
our own network is not something a customer may point a server at. So a link is checked here first, by its
real host (not by a word somewhere in it), and anything else is refused with a plain message.

  site_for(url)        "YouTube", "Vimeo", ... or None when the address is not one we fetch
  explain(exc, url)    what to tell the person when the fetch failed
  UNSUPPORTED          what to tell the person when the address is not one of ours
  BLOCKED              the start of the message when YouTube refuses our servers (the page offers recording instead)
  youtube_mode()       "browser" or "server": where a YouTube video is captured (see below)
  needs_browser(url)   True for a YouTube link that is to be captured in the person's own browser

YouTube refuses requests from data-centre addresses (ours is one), but not from a person's own connection. Its media
servers also refuse a page on another site that tries to read them, so a browser cannot simply download the file for us.
What a browser can do is record the sound of a tab playing the video (the recorder in the order window), and that file
goes from the browser to our storage like any other upload. So unless this server can fetch YouTube itself (a
residential proxy or a cookies file is set up, or KAULI_YOUTUBE_FETCH=server), a pasted YouTube link is sent to the
recorder straight away, instead of failing on the server first.
"""
from __future__ import annotations

import ipaddress
import os
import socket
from urllib.parse import urlsplit

# site name -> the domains it lives on (a subdomain such as player.vimeo.com or m.youtube.com counts; a
# lookalike such as notvimeo.com or vimeo.com.example.org does not). Sites that need a sign-in to watch
# (Instagram, Facebook, X) are left out on purpose: a link to them would fail for a reason nobody can fix.
SITES = {
    "YouTube": ("youtube.com", "youtu.be", "youtube-nocookie.com"),
    "Vimeo": ("vimeo.com",),
    "TikTok": ("tiktok.com",),
    "Twitch": ("twitch.tv",),
    "Dailymotion": ("dailymotion.com", "dai.ly"),
    "SoundCloud": ("soundcloud.com",),
    "Loom": ("loom.com",),
    "Rumble": ("rumble.com",),
}
NAMES = ", ".join(list(SITES)[:-1]) + " or " + list(SITES)[-1]
UNSUPPORTED = (f"That address is not one we can fetch. Paste the link of a single video from {NAMES}, "
               "or download the video and upload the file instead.")
UPLOAD = "You can always download the video yourself and upload the file here instead, which is never blocked."
BLOCKED = "YouTube is blocking automatic downloads from our servers right now"
BROWSER_ONLY = BLOCKED + ", so YouTube videos are recorded from your own browser instead."
_PORTS = (None, 80, 443)


def site_for(url: str | None) -> str | None:
    """The site a link belongs to, or None. https and http only, no sign-in details in the address, no odd
    port, and the host itself (not any other part of the address) must be the site's own domain or a subdomain."""
    try:
        parts = urlsplit((url or "").strip())
        host = (parts.hostname or "").lower().rstrip(".")
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not host or "@" in parts.netloc or port not in _PORTS:
        return None
    for site, domains in SITES.items():
        if any(host == d or host.endswith("." + d) for d in domains):
            return site
    return None


def public_host(url: str) -> bool:
    """True when every address the link's host resolves to is a public one. Checked just before a fetch, so a name
    on an allowed site that points inside our network (127.0.0.1, 10.x, 169.254.169.254 and the like) is refused."""
    try:
        host = urlsplit(url).hostname or ""
        addresses = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except (OSError, ValueError, UnicodeError):
        return False
    try:
        ips = [ipaddress.ip_address(a.split("%", 1)[0]) for a in addresses]
    except ValueError:
        return False
    return bool(ips) and all(ip.is_global and not ip.is_multicast for ip in ips)


def youtube_mode() -> str:
    """"server" when this server can fetch YouTube itself, "browser" when the person's own browser has to capture it.
    KAULI_YOUTUBE_FETCH=server or =browser decides it outright; otherwise a proxy or a cookies file means "server"."""
    forced = os.environ.get("KAULI_YOUTUBE_FETCH", "").strip().lower()
    if forced in ("server", "browser"):
        return forced
    proxy = os.environ.get("KAULI_YOUTUBE_PROXY", "").strip()
    cookies = os.environ.get("KAULI_YOUTUBE_COOKIES_FILE", "").strip()
    return "server" if proxy or cookies else "browser"


def needs_browser(url: str | None) -> bool:
    return site_for(url) == "YouTube" and youtube_mode() == "browser"


def _or(text: str) -> str:
    """The text with a lower-case first letter, so it can follow "..., or"."""
    return text[0].lower() + text[1:]


def explain_youtube(exc: Exception) -> str:
    """What to tell a client when a YouTube link could not be fetched: the cause in plain words and what to
    do next, never the downloader's raw error (a wall of text about cookies that a client cannot act on)."""
    text = str(exc).lower()
    if "confirm you" in text and "bot" in text or "sign in" in text and "cookies" in text:
        return (BLOCKED + ", so we could not fetch this link. Please try again in a little while, or "
                + _or(UPLOAD))
    if "private video" in text or "members-only" in text or "join this channel" in text:
        return ("That video is private or for members only, so we cannot fetch it. Make it public or "
                "unlisted, or " + _or(UPLOAD))
    if "not available" in text or "unavailable" in text or "removed" in text or "no longer available" in text:
        return ("That video is unavailable (removed, region-locked or blocked). Check the link, or "
                + _or(UPLOAD))
    if "age" in text and ("restrict" in text or "confirm your age" in text):
        return "That video is age-restricted, so we cannot fetch it automatically. " + UPLOAD
    if "live event" in text or "is live" in text or "premiere" in text:
        return "That video is a live stream or a premiere that has not finished. Try again once it has ended."
    if "unsupported url" in text or "is not a valid url" in text:
        return UNSUPPORTED
    return "Couldn't fetch that YouTube link. Please check it and try again, or " + _or(UPLOAD)


def explain(exc: Exception, url: str) -> str:
    """The message for a failed fetch, by the site the link is on, in plain words and never the downloader's text."""
    site = site_for(url)
    if site in (None, "YouTube"):
        return explain_youtube(exc)
    text = str(exc).lower()
    if any(word in text for word in ("private", "password", "login", "sign in", "members")):
        return (f"That {site} video is private or needs a sign-in, so we cannot fetch it. "
                f"Make it public, or {_or(UPLOAD)}")
    if any(word in text for word in ("not available", "unavailable", "removed", "404", "not found")):
        return (f"That {site} video is unavailable (removed, region-locked or blocked). "
                f"Check the link, or {_or(UPLOAD)}")
    if "live" in text and any(word in text for word in ("stream", "event", "is live")):
        return f"That {site} video is a live stream that has not finished. Try again once it has ended."
    return f"We could not fetch that {site} link. Please check it and try again. {UPLOAD}"


def register(app_module) -> None:
    app_module.templates.env.globals["video_site"] = site_for     # the page asks before it links to a pasted address
    app_module.templates.env.globals["youtube_mode"] = youtube_mode
