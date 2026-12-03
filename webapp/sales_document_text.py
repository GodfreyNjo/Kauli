"""The wording of each sales document, as plain blocks that can be shown on a page or written to a Word file.

A block is (kind, content): "title", "facts" [(label, value)], "h", "p", "ul" [text], "table" [header, *rows],
"sign" [party name]. These are working templates: a lawyer should check the agreement, the confidentiality agreement
and the consent form before they are first used.
"""
from __future__ import annotations

from . import dubbing_services, locations

SELLER = "Forge Media Services (Kauli)"
SELLER_EMAIL = "hello@kauli-forgemedia.com"


def addresses() -> str:
    return "; ".join(office["address_line"] for office in locations.OFFICES.values())


def money(value: float) -> str:
    return f"US${value:,.2f}"


def _parties(ctx: dict) -> tuple:
    client = ctx["company"] + (f", {ctx['client_address']}" if ctx["client_address"] else "")
    return ("facts", [("Supplier", f"{SELLER}, {addresses()}"), ("Client", client),
                      ("Contact", f"{ctx['client_name']} ({ctx['client_email']})")])


def _head(ctx: dict, title: str, number: str) -> list:
    facts = [("Number", number), ("Date", ctx["today"]), ("Project", ctx["title"])]
    if ctx["reference"]:
        facts.append(("Client reference", ctx["reference"]))
    return [("title", title), ("facts", facts), _parties(ctx)]


def _work_table(ctx: dict) -> tuple:
    rows = [["Work", "Languages / details", "Minutes", "Videos", "Per minute", "Amount"]]
    for line in ctx["lines"]:
        rows.append([dubbing_services.QUOTE_ITEMS[line["item"]], line["description"], f"{line['minutes']:g}",
                     str(line["episodes"]), money(line["rate"]), money(line["total"])])
    return ("table", rows)


def _total_rows(ctx: dict) -> list:
    sums = ctx["sums"]
    rows = [("Work", money(sums["work"]))]
    if sums["rush_fee"]:
        rows.append(("Rush delivery", money(sums["rush_fee"])))
    if sums["setup_fee"]:
        rows.append(("Set-up: casting, voices, glossary", money(sums["setup_fee"])))
    rows.append(("Subtotal", money(sums["total"])))
    if ctx["tax_percent"]:
        rows.append((f"Tax at {ctx['tax_percent']:g}%", money(ctx["tax"])))
    rows.append(("Total", money(ctx["grand_total"])))
    return rows


def quotation(ctx: dict) -> list:
    return [*_head(ctx, "Quotation", ctx["number"]), _work_table(ctx), ("facts", _total_rows(ctx)),
            ("p", f"Each video on a quoted level is billed at 5 minutes or more. Valid for {ctx['valid_days']} days."),
            ("h", "Notes"), ("p", ctx["notes"] or "None."), ("h", "Terms"), ("p", ctx["terms"]),
            ("sign", ["For the Client (to accept this quotation)", f"For {SELLER}"])]


def included(item: str) -> list[str]:
    """Everything a line of work includes, written out: a contract cannot say "everything in the level below"."""
    key = "studio" if item == "studio_actors" else item
    keys = [level.key for level in dubbing_services.LEVELS]
    out = [text for level in dubbing_services.LEVELS[:keys.index(key) + 1] for text in level.includes
           if not text.startswith("Everything in") and text not in ("No human check", "Human voice actors on request")]
    if item == "studio_actors":
        out.append("Voices performed by human voice actors, with a director")
    return out


def _scope(ctx: dict) -> list:
    out = []
    for item in dict.fromkeys(line["item"] for line in ctx["lines"]):
        out += [("h", dubbing_services.QUOTE_ITEMS[item]), ("ul", included(item))]
    return out


def statement_of_work(ctx: dict) -> list:
    return [
        *_head(ctx, "Statement of Work", f"SOW-{ctx['number']}"),
        ("p", f"This describes the work under quotation {ctx['number']}."),
        ("h", "Work to be done"), _work_table(ctx), *_scope(ctx),
        ("h", "How the work is done"),
        ("p", "We use software, including AI, to transcribe, translate and voice, and people to check and direct the "
              "work as described above for each level."),
        ("h", "Schedule"),
        ("facts", [("Start", ctx["start_date"] or "On receipt of the first payment and all materials"),
                   ("Delivery", ctx["delivery_date"] or "To be agreed")]),
        ("h", "What the Client provides"),
        ("ul", ["The final picture and audio, with separate music and effects tracks where they exist",
                "The script, names, spellings and any style notes", "One person who can answer questions and approve",
                "Written consent from each person whose voice is to be cloned"]),
        ("h", "What is delivered"),
        ("ul", ["Final mixed audio in the dubbed language", "Dubbed voices and background as separate tracks",
                "Subtitles and a dubbing script"]),
        ("h", "Review and acceptance"),
        ("p", "The Client has 5 business days from delivery to accept or to list what needs changing. Two rounds of "
              "revisions are included. Work not answered in that time is taken as accepted."),
        ("h", "Not included"),
        ("p", "Lip-sync, surround (5.1) mixing, picture editing, and any language or episode not listed above."),
        ("sign", ["For the Client", f"For {SELLER}"]),
    ]


def _invoice(ctx: dict, title: str, number: str, share: float, what: str) -> list:
    due = round(ctx["grand_total"] * share / 100, 2)
    return [*_head(ctx, title, number), _work_table(ctx), ("facts", _total_rows(ctx)),
            ("h", "Amount now due"),
            ("facts", [(what, money(due)), ("Due", ctx["due_note"] or "Within 14 days of the date above")]),
            ("h", "How to pay"),
            ("p", ctx["payment_details"] or f"Ask us for payment instructions at {SELLER_EMAIL}."),
            ("facts", [("Our tax ID", ctx["our_tax_id"] or "-"), ("Client tax ID", ctx["client_tax_id"] or "-")])]


def deposit_invoice(ctx: dict) -> list:
    return _invoice(ctx, "Pro forma invoice", f"PF-{ctx['number']}", ctx["deposit_percent"],
                    f"Payment to start ({ctx['deposit_percent']:g}%)")


def final_invoice(ctx: dict) -> list:
    rest = 100 - ctx["deposit_percent"]
    return _invoice(ctx, "Invoice", f"INV-{ctx['number']}", rest, f"Balance on delivery ({rest:g}%)")


def service_agreement(ctx: dict) -> list:
    return [
        *_head(ctx, "Services Agreement", f"SA-{ctx['number']}"),
        ("h", "1. The services"),
        ("p", "The Supplier provides the services described in the Statement of Work. Changes to the work are agreed "
              "in writing, with any change in price or date, before they are done."),
        ("h", "2. Fees and payment"),
        ("p", f"The Client pays the fees in quotation {ctx['number']}: {ctx['deposit_percent']:g}% to start and the "
              "balance on delivery, within 14 days of each invoice. Final files may be held until paid."),
        ("h", "3. Rights in the material"),
        ("p", "The Client confirms it owns, or has permission to use, everything it sends, including the right to "
              "translate and dub it, and the consent of any person whose voice is to be copied. The Client covers the "
              "Supplier against claims that arise because this was not so."),
        ("h", "4. Ownership of the work"),
        ("p", "On full payment the Client owns the delivered dub made for it. The Supplier keeps its software, methods "
              "and general know-how. Voices from a provider's library are licensed for this work, not sold."),
        ("h", "5. Cloned voices"),
        ("p", "A person's voice is copied only with that person's written consent, used only for this work, and the "
              "copy is deleted after delivery."),
        ("h", "6. Confidentiality and data"),
        ("p", "Each side keeps the other's information private and uses it only for this work. The Supplier may use "
              "service providers to process the material under duties of confidence, and deletes working copies on "
              "request after delivery."),
        ("h", "7. Quality and remedy"),
        ("p", "The Supplier works with reasonable skill and care. If the delivered work does not match the Statement "
              "of Work and the Client says so within the review period, the Supplier corrects it at no extra charge."),
        ("h", "8. Limit of liability"),
        ("p", "Neither side is liable for indirect or consequential loss. The Supplier's total liability is limited "
              "to the fees paid for the work concerned. Nothing limits liability that the law does not allow to be "
              "limited."),
        ("h", "9. Ending the agreement"),
        ("p", "Either side may end it by written notice if the other seriously breaks it and does not put it right "
              "within 14 days. The Client pays for work done up to that date."),
        ("h", "10. Law"),
        ("p", f"This agreement is governed by the law of {ctx['governing_law']}."),
        ("sign", ["For the Client", f"For {SELLER}"]),
    ]


def nda(ctx: dict) -> list:
    return [
        *_head(ctx, "Mutual Confidentiality Agreement", f"NDA-{ctx['number']}"),
        ("p", "Each side may share information with the other to discuss and carry out the project above."),
        ("h", "1. What is confidential"),
        ("p", "Anything one side shares that is marked confidential or would reasonably be understood to be so, "
              "including unreleased film, programmes, scripts, prices and business plans."),
        ("h", "2. Duties"),
        ("p", "The receiving side uses it only for the project, shares it only with people who need it and are bound "
              "to keep it private, and protects it with at least reasonable care. No copy of unreleased material is "
              "published or shown to others."),
        ("h", "3. Exceptions"),
        ("p", "These duties do not cover information that is public through no fault of the receiver, was already "
              "known to it, was received lawfully from another, or was developed without it; or disclosure the law "
              "requires, after notice where the law allows."),
        ("h", "4. Length and return"),
        ("p", "These duties last two years from the date above, and for unreleased material until it is released. On "
              "request the receiver returns or deletes what it holds."),
        ("h", "5. Law"),
        ("p", f"This agreement is governed by the law of {ctx['governing_law']}."),
        ("sign", ["For the Client", f"For {SELLER}"]),
    ]


def voice_consent(ctx: dict) -> list:
    return [
        *_head(ctx, "Voice Consent and Release", f"VC-{ctx['number']}"),
        ("facts", [("Person whose voice this is", ctx["speaker_name"] or "")]),
        ("p", "I give my consent for a synthetic copy of my voice to be made from the recording of this project, and "
              "for that copy to speak the translated words of this project."),
        ("ul", ["It is used only for the project named above and its dubbed versions.",
                "The words it speaks are a translation of what was actually said or scripted.",
                "It is not used to advertise, to make me appear to say anything else, or for any other work.",
                "The copy of my voice is deleted after the dub is delivered.",
                "I may withdraw this consent in writing before delivery.",
                "I am 18 or older, or my parent or guardian signs for me."]),
        ("facts", [("Languages", "; ".join(filter(None, (line["description"] for line in ctx["lines"]))) or ""),
                   ("Payment for this consent, if any", "")]),
        ("sign", ["Person giving consent (or parent or guardian)", "Witness", f"For {SELLER}"]),
    ]


def delivery_note(ctx: dict) -> list:
    return [
        *_head(ctx, "Delivery and Acceptance Note", f"DN-{ctx['number']}"),
        ("h", "Delivered"), _work_table(ctx),
        ("h", "Files"),
        ("table", [["File", "Delivered (tick)", "Remarks"], ["Final mixed audio", "", ""], ["Dubbed voices", "", ""],
                   ["Background", "", ""], ["Subtitles", "", ""], ["Dubbing script", "", ""]]),
        ("p", "Please accept, or list what needs changing, within 5 business days."),
        ("facts", [("Accepted / changes needed", ""), ("Notes", "")]),
        ("sign", ["Received and accepted for the Client", f"For {SELLER}"]),
    ]


# kind -> (name, when it is needed, builder)
DOCUMENTS = {
    "quotation": ("Quotation", "To price the project", quotation),
    "nda": ("Confidentiality agreement (NDA)", "Before they share unreleased material", nda),
    "service_agreement": ("Services agreement", "When they accept, before work starts", service_agreement),
    "statement_of_work": ("Statement of work", "With the agreement: what will be done and when", statement_of_work),
    "deposit_invoice": ("Pro forma invoice (to start)", "To collect the first payment", deposit_invoice),
    "voice_consent": ("Voice consent form", "One for each person whose voice is cloned", voice_consent),
    "delivery_note": ("Delivery and acceptance note", "When the files are handed over", delivery_note),
    "final_invoice": ("Final invoice", "After delivery", final_invoice),
}
