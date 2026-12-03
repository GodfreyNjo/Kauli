"""The independent contractor agreement, as the same plain blocks the sales documents use.

A working template: a lawyer should check it before it is first relied on. Change AGREEMENT_VERSION whenever the
wording changes, and contractors are asked to sign the new one.
"""
from __future__ import annotations

import time

from .sales_document_text import SELLER, addresses

AGREEMENT_VERSION = "2026-12"


def agreement_blocks(actor: dict, signature: dict | None) -> list:
    signed_line = (f"Signed electronically by {signature['signed_name']} on "
                   f"{time.strftime('%d %B %Y %H:%M UTC', time.gmtime(signature['signed_at']))}.") if signature else ""
    out = [
        ("title", "Independent Contractor Agreement"),
        ("facts", [("Company", f"{SELLER}, {addresses()}"), ("Independent contractor", actor["name"]),
                   ("Email", actor.get("email") or ""), ("Version", AGREEMENT_VERSION)]),
        ("h", "1. Independent contractor"),
        ("p", "The Contractor works as an independent business, not as an employee, agent or partner of the Company. "
              "The Contractor chooses when and how to do accepted work, supplies their own equipment, and is "
              "responsible for their own taxes, insurance and statutory contributions. No work is guaranteed."),
        ("h", "2. Work and pay"),
        ("p", "Each job is offered with its role, rate per finished minute, any extra for rush or difficulty, and due "
              "date. Work approved in a month is paid by the 5th of the following month, to the method given, with a "
              "statement. Tax the law requires to be withheld is deducted and shown on the statement. Work that does "
              "not meet the brief is returned once for correction before any decision on payment."),
        ("h", "3. Confidentiality"),
        ("p", "Client material, including unreleased programmes, scripts and recordings, is confidential. The "
              "Contractor uses it only for the assigned job, does not copy, share or publish it, and deletes their "
              "copies when the job ends. This duty continues after this agreement ends."),
        ("h", "4. Ownership"),
        ("p", "The Contractor transfers to the Company all rights in the work made for a job, including translations, "
              "edits and recordings, once paid for it, so that the Company can deliver it to its client."),
        ("h", "5. Voice"),
        ("p", "A voice recording made for a job is used for that job only. The Contractor's voice is never copied or "
              "cloned without a separate written consent."),
        ("h", "6. Data and security"),
        ("p", "The Contractor keeps their account private, uses a secured device, and tells the Company at once of "
              "any loss or unauthorised access. Personal data is handled as the law requires."),
        ("h", "7. Ending"),
        ("p", "Either side may end this agreement by written notice. Approved work is still paid, and sections 3 to "
              "5 continue to apply."),
        ("h", "8. Law"),
        ("p", "This agreement is governed by the law of Kenya."),
    ]
    return out + ([("p", signed_line)] if signed_line else [("sign", ["Independent contractor", f"For {SELLER}"])])
