"""Dubbing levels, the quote request, staff quotes and their documents, company accounts and the delivery pack."""
import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_kedapp import dub, env, wav_bytes, _staff  # noqa: E402,F401
from webapp import dubbing_services, sales_db, sales_documents  # noqa: E402

REQUEST = {"name": "Amina Otieno", "email": "amina@studio.example", "company": "Studio Example",
           "content_type": "film_tv", "source_lang": "Swahili", "target_langs": "English", "minutes": "24",
           "episodes": "2", "level": "studio", "voices": "ai", "deliverables": "stems", "message": "<b>Hi</b>"}


def _ask(env):
    reply = env.client.post("/dubbing/quote", data=REQUEST, follow_redirects=False)
    assert reply.status_code == 303 and reply.headers["location"] == "/dubbing/quote?sent=1"
    return env.db.list_leads(source="dubbing")[0]


def _quote(env, lead):
    _staff(env)
    data = {"client_name": "Amina Otieno", "client_email": "amina@studio.example", "company": "Studio Example",
            "title": "Series 1", "item": ["studio", "studio"], "description": ["Swahili to English", ""],
            "minutes": ["24", ""], "episodes": ["2", "1"], "rate": ["30", "30"], "setup_fee": "150",
            "valid_days": "30", "terms": "Half to start.", "lead_id": lead["id"]}
    reply = env.client.post("/staff/quotes", data=data, follow_redirects=False)
    assert reply.status_code == 303, reply.text
    return sales_db.get_quote(reply.headers["location"].rsplit("/", 1)[1])


def test_the_public_page_prices_what_is_ordered_online_and_quotes_the_rest(env):
    page = env.client.get("/dubbing")
    assert page.status_code == 200
    for words in ("Instant AI", "Reviewed", "Professional", "Studio", 'href="/dubbing/quote?level=studio"'):
        assert words in page.text
    assert "$30" not in page.text and "$20" not in page.text            # quoted levels show no price
    assert env.client.get("/dubbing/quote?level=studio").status_code == 200


def test_a_request_becomes_a_lead_and_bad_ones_are_refused(env):
    assert env.client.post("/dubbing/quote", data={**REQUEST, "email": "no"}).status_code == 400
    lead = _ask(env)
    assert lead["company"] == "Studio Example" and "Swahili to English" in lead["message"]
    assert sales_db.inquiry_for(lead["id"])["deliverables"] == ["stems"]


def test_the_quote_is_worked_out_here_and_the_client_can_accept_it_once(env):
    lead = _ask(env)
    quote = _quote(env, lead)
    assert len(quote["lines"]) == 1                                      # the empty line is dropped
    staff_page = env.client.get(f"/staff/quotes/{quote['id']}")
    assert "US$" not in staff_page.text and "1,590.00" in staff_page.text and "Estimated margin" in staff_page.text
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    assert env.client.get(f"/q/{quote['token']}").status_code == 404     # a draft is not shown to the client
    _staff(env)
    env.client.post(f"/staff/quotes/{quote['id']}/send")
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    seen = env.client.get(f"/q/{quote['token']}")
    assert seen.status_code == 200 and "1,590.00" in seen.text and "margin" not in seen.text.lower()
    assert seen.headers["x-robots-tag"].startswith("noindex")
    env.client.post(f"/q/{quote['token']}", data={"answer": "accepted", "full_name": "Amina Otieno"})
    assert sales_db.get_quote(quote["id"])["status"] == "accepted"
    assert env.db.get_lead(lead["id"])["status"] == "won"
    assert env.client.post(f"/q/{quote['token']}", data={"answer": "declined", "full_name": "X"}).status_code == 400
    assert env.client.get("/staff/quotes", follow_redirects=False).status_code == 303     # staff only


def test_the_cost_estimate_leaves_a_margin_on_the_quoted_rates():
    for item, price in dubbing_services.QUOTE_RATES.items():
        assert 0.3 < 1 - dubbing_services.cost_per_minute(item) / price < 0.8, item
    short = dubbing_services.totals([{"item": "studio", "minutes": 2, "episodes": 1, "rate": 30.0}], rush=True)
    assert short["work"] == 150.0 and short["rush_fee"] == 75.0 and short["total"] == 225.0   # 5-minute minimum


def test_every_project_document_can_be_opened_and_downloaded_with_its_details(env):
    quote = _quote(env, _ask(env))
    env.client.post(f"/staff/quotes/{quote['id']}/documents",
                    data={"tax_percent": "16", "deposit_percent": "50", "payment_details": "By transfer.",
                          "governing_law": "Kenya", "speaker_name": "A. Speaker"})
    assert env.client.get(f"/staff/quotes/{quote['id']}/documents").status_code == 200
    for kind in sales_documents.DOCUMENTS:
        page = env.client.get(f"/staff/quotes/{quote['id']}/documents/{kind}")
        assert page.status_code == 200 and "Studio Example" in page.text, kind
        word = env.client.get(f"/staff/quotes/{quote['id']}/documents/{kind}.docx")
        assert word.status_code == 200, kind
        with zipfile.ZipFile(io.BytesIO(word.content)) as pack:
            from xml.dom.minidom import parseString
            parseString(pack.read("word/document.xml"))                  # well formed
    invoice = env.client.get(f"/staff/quotes/{quote['id']}/documents/deposit_invoice").text
    assert "US$1,844.40" in invoice and "US$922.20" in invoice and "By transfer." in invoice   # 1590 + 16%, half
    assert env.client.get(f"/staff/quotes/{quote['id']}/documents/other").status_code == 404


def test_a_company_keeps_its_agreed_rates_and_new_quotes_start_with_them(env):
    lead = _ask(env)
    _staff(env)
    assert "Studio Example" in env.client.get(f"/staff/companies/new?lead={lead['id']}").text
    made = env.client.post("/staff/companies", follow_redirects=False,
                           data={"name": "Studio Example", "contact_email": "amina@studio.example",
                                 "rate_studio": "27.5", "status": "active"})
    company_id = made.headers["location"].split("/")[-1].split("?")[0]
    assert sales_db.get_company(company_id)["rates"] == {"studio": 27.5}
    assert env.client.get(f"/staff/companies/{company_id}").status_code == 200
    assert env.client.get("/staff/companies").status_code == 200
    assert 'data-price="27.5"' in env.client.get(f"/staff/quotes/new?company={company_id}").text


def test_the_delivery_pack_holds_the_dub_files_and_the_script(env, dub):
    _staff(env)
    reply = env.client.get(f"/staff/orders/{dub['id']}/delivery-pack.zip")
    assert reply.status_code == 200
    with zipfile.ZipFile(io.BytesIO(reply.content)) as pack:
        names = pack.namelist()
        script = pack.read("dubbing_script.csv").decode("utf-8")
    assert "dubbing_script.csv" in names and any(n.startswith("subtitles_") for n in names)
    assert script.splitlines()[0] == "start,end,speaker,original,dubbed"


def test_a_contract_writes_out_everything_a_level_includes():
    from webapp.sales_document_text import included
    studio = included("studio")
    assert "A person checks the timing of the dub" in studio and "Line-by-line performance direction" in studio
    assert not [t for t in studio if t.startswith("Everything in") or "on request" in t]
    assert "Voices performed by human voice actors, with a director" in included("studio_actors")
