"""Whether an address someone types is one we can really reach, without making them confirm it first.

The domain is asked for its mail server (a plain DNS question, nothing else leaves). Our own lookup failing never
turns a customer away: only a clear "no such domain / nothing there to receive mail" does.
"""
from __future__ import annotations

import re
import secrets
import socket
import struct
from pathlib import Path

from .onboarding import DISPOSABLE

FORMAT = re.compile(r"^[A-Za-z0-9._%+'-]{1,64}@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}$")
_MX, _INTERNET, _NO_SUCH_DOMAIN = 15, 1, 3


def _resolver() -> str | None:
    try:
        lines = Path("/etc/resolv.conf").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    return next((line.split()[1] for line in lines if line.startswith("nameserver ")), None)


def _ask_mx(domain: str, server: str) -> tuple[int, int]:
    """(DNS response code, number of answers) to "where does mail for this domain go?"."""
    ident = secrets.randbits(16)
    labels = domain.encode("idna").split(b".")
    name = b"".join(bytes([len(label)]) + label for label in labels) + b"\x00"
    query = struct.pack(">6H", ident, 0x0100, 1, 0, 0, 0) + name + struct.pack(">2H", _MX, _INTERNET)
    family = socket.AF_INET6 if ":" in server else socket.AF_INET
    with socket.socket(family, socket.SOCK_DGRAM) as sock:
        sock.settimeout(2)
        sock.connect((server, 53))
        sock.send(query)
        reply = sock.recv(1024)
    got, flags, _questions, answers = struct.unpack(">4H", reply[:8])
    if got != ident:
        raise OSError("unexpected DNS reply")
    return flags & 0x0F, answers


def receives_mail(domain: str) -> bool:
    server = _resolver()
    if not server:
        return True
    try:
        code, answers = _ask_mx(domain, server)
        if code == _NO_SUCH_DOMAIN:
            return False
        if code == 0 and not answers:
            socket.getaddrinfo(domain, 25)           # no mail record: mail goes to the domain's own address, if any
    except socket.gaierror:
        return False
    except (OSError, struct.error, UnicodeError):
        return True
    return True


def problem(email: str) -> str | None:
    """Why we cannot use this address, in words for the person who typed it, or None."""
    if not FORMAT.match(email):
        return "Please enter a valid email address."
    domain = email.rsplit("@", 1)[1].lower()
    if domain in DISPOSABLE:
        return "Please use an address you will still be reading next week, not a temporary one."
    if not receives_mail(domain):
        return f"We could not find a mail server for {domain}. Please check the spelling."
    return None
