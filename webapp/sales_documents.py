"""Staff: the documents a client project needs, built from its quote. Shown as a page (print or save as PDF) or
downloaded as a Word file to edit."""
from __future__ import annotations

import io
import time
import zipfile
from xml.sax.saxutils import escape

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from . import dubbing_services, sales_db
from .sales_document_text import DOCUMENTS

router = APIRouter()
A = None
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
# what staff may fill in for a project's documents: field -> (label, usual value, longest)
DETAILS = {
    "reference": ("Client's reference or purchase order", "", 80), "client_address": ("Client's address", "", 200),
    "client_tax_id": ("Client's tax ID", "", 60), "our_tax_id": ("Our tax ID", "", 60),
    "tax_percent": ("Tax to add (%)", "0", 5), "deposit_percent": ("Share payable to start (%)", "50", 5),
    "start_date": ("Start date", "", 40), "delivery_date": ("Delivery date", "", 40),
    "due_note": ("When invoices are due", "", 80), "payment_details": ("How to pay (shown on invoices)", "", 600),
    "governing_law": ("Law that governs the agreements", "Kenya", 60),
    "speaker_name": ("Name on the voice consent form", "", 120),
}


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def _quote_for_staff(request: Request, quote_id: str):
    """(quote, None) for signed-in staff, or (None, the response to give instead)."""
    user = A.current_user(request)
    if not user or user["role"] != "staff":
        return None, RedirectResponse("/login", status_code=303)
    quote = sales_db.get_quote(quote_id)
    return (quote, None) if quote else (None, HTMLResponse("Quote not found.", status_code=404))


def _percent(value, usual: float) -> float:
    try:
        return min(100.0, max(0.0, float(value)))
    except (TypeError, ValueError):
        return usual


def context(quote: dict) -> dict:
    """Everything the wording needs, with the amounts worked out from the quote's lines."""
    saved = quote.get("doc_details") or {}
    ctx = {name: saved.get(name) or usual for name, (_label, usual, _most) in DETAILS.items()}
    lines = [dict(line) for line in quote["lines"]]
    sums = dubbing_services.totals(lines, quote["setup_fee"], bool(quote["rush"]))
    ctx["tax_percent"] = _percent(ctx["tax_percent"], 0)
    ctx["deposit_percent"] = _percent(ctx["deposit_percent"], 50)
    tax = round(sums["total"] * ctx["tax_percent"] / 100, 2)
    ctx.update(number=quote["number"], title=quote["title"] or "Dubbing", client_name=quote["client_name"],
               client_email=quote["client_email"], company=quote["company"] or quote["client_name"],
               notes=quote["notes"], terms=quote["terms"], valid_days=quote["valid_days"], lines=lines, sums=sums,
               tax=tax, grand_total=round(sums["total"] + tax, 2), today=time.strftime("%d %B %Y"))
    return ctx


def blocks(kind: str, quote: dict) -> list:
    return DOCUMENTS[kind][2](context(quote))


# ------------------------------------------------------------------------------------------------ Word
def _run(text: str, bold: bool = False, size: int = 20) -> str:
    props = f'<w:rPr>{"<w:b/>" if bold else ""}<w:sz w:val="{size}"/></w:rPr>'
    parts = '</w:t><w:br/><w:t xml:space="preserve">'.join(escape(line) for line in str(text).split("\n"))
    return f'<w:r>{props}<w:t xml:space="preserve">{parts}</w:t></w:r>'


def _para(text: str, bold: bool = False, size: int = 20, before: int = 0) -> str:
    return f'<w:p><w:pPr><w:spacing w:before="{before}" w:after="100"/></w:pPr>{_run(text, bold, size)}</w:p>'


def _table(rows: list, bold_first: bool) -> str:
    edge = '<w:{0} w:val="single" w:sz="4" w:color="BFC9DA"/>'
    borders = "".join(edge.format(side) for side in ("top", "left", "bottom", "right", "insideH", "insideV"))
    body = ""
    for i, row in enumerate(rows):
        cells = "".join(f"<w:tc><w:tcPr><w:tcW w:w=\"0\" w:type=\"auto\"/></w:tcPr>"
                        f"<w:p>{_run(cell, bold_first and i == 0, 18)}</w:p></w:tc>" for cell in row)
        body += f"<w:tr>{cells}</w:tr>"
    props = f'<w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>{borders}</w:tblBorders></w:tblPr>'
    return f"<w:tbl>{props}{body}</w:tbl>{_para('')}"


def _block(kind: str, content) -> str:
    if kind == "title":
        return _para(content, True, 36)
    if kind == "h":
        return _para(content, True, 24, 200)
    if kind == "p":
        return _para(content)
    if kind == "ul":
        return "".join(_para(f"•  {item}") for item in content)
    if kind == "facts":
        return _table([[label, value] for label, value in content], False)
    if kind == "table":
        return _table(content, True)
    return "".join(_para(f"{party}\n\nName: ______________________   Signature: ______________________   "
                         "Date: ____________", before=360) for party in content)


def to_docx(parts: list) -> bytes:
    """A Word file of the blocks."""
    body = "".join(_block(kind, content) for kind, content in parts)
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                f'<w:body>{body}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134"/></w:sectPr></w:body></w:document>')
    types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             f'<Override PartName="/word/document.xml" ContentType="{DOCX_TYPE}.main+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="word/document.xml" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"/>'
            '</Relationships>')
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as pack:
        pack.writestr("[Content_Types].xml", types)
        pack.writestr("_rels/.rels", rels)
        pack.writestr("word/document.xml", document)
    return out.getvalue()


# ------------------------------------------------------------------------------------------------ pages
@router.get("/staff/quotes/{quote_id}/documents", response_class=HTMLResponse)
def documents(request: Request, quote_id: str, saved: str = ""):
    quote, instead = _quote_for_staff(request, quote_id)
    if instead:
        return instead
    return A.templates.TemplateResponse(request, "staff_documents.html", {
        "user": A.current_user(request), "q": quote, "documents": DOCUMENTS, "fields": DETAILS,
        "details": quote.get("doc_details") or {}, "saved": saved == "1"})


@router.post("/staff/quotes/{quote_id}/documents")
async def save_details(request: Request, quote_id: str):
    quote, instead = _quote_for_staff(request, quote_id)
    if instead:
        return instead
    data = await request.form()
    details = {name: str(data.get(name) or "").strip()[:most] for name, (_label, _usual, most) in DETAILS.items()}
    sales_db.update_quote(quote["id"], {"doc_details": details})
    return RedirectResponse(f"/staff/quotes/{quote['id']}/documents?saved=1", status_code=303)


@router.get("/staff/quotes/{quote_id}/documents/{kind}.docx")
def word_file(request: Request, quote_id: str, kind: str):
    quote, instead = _quote_for_staff(request, quote_id)
    if instead or kind not in DOCUMENTS:
        return instead or HTMLResponse("No such document.", status_code=404)
    name = f"{quote['number']}_{kind}.docx"
    return Response(to_docx(blocks(kind, quote)), media_type=DOCX_TYPE,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/staff/quotes/{quote_id}/documents/{kind}", response_class=HTMLResponse)
def page(request: Request, quote_id: str, kind: str):
    quote, instead = _quote_for_staff(request, quote_id)
    if instead or kind not in DOCUMENTS:
        return instead or HTMLResponse("No such document.", status_code=404)
    return A.templates.TemplateResponse(request, "sales_document.html", {
        "name": DOCUMENTS[kind][0], "number": quote["number"], "blocks": blocks(kind, quote),
        "word_url": f"/staff/quotes/{quote['id']}/documents/{kind}.docx"})
