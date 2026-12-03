"""The email-first quote form, its one reminder, and the film dubbing guide."""
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_kedapp import env, _staff  # noqa: E402,F401
from webapp import blog_dubbing, blog_guides, dubbing_services, email_check, mailer, notifications  # noqa: E402
from webapp import quote_funnel, seo_pages  # noqa: E402

DETAILS = {"name": "Amina Otieno", "email": "amina@studio.example", "company": "Studio Example",
           "content_type": "film_tv", "source_lang": "Swahili", "target_langs": "English, German",
           "minutes": "24", "episodes": "10", "level": "studio", "voices": "ai"}


def _reachable(env, yes: bool = True):
    env.monkeypatch.setattr(email_check, "receives_mail", lambda domain: yes)


def _begin(env, email: str = "amina@studio.example", **more):
    return env.client.post("/dubbing/quote/start", data={"email": email, **more})


def _leads(env) -> list:
    return [dict(lead) for lead in env.db.list_leads(source="dubbing")]


def test_only_the_email_is_asked_for_first(env):
    page = env.client.get("/dubbing/quote").text
    assert 'action="/dubbing/quote/start"' in page and 'name="target_langs"' not in page
    assert "Work Email<input" in page and ">Submit</button>" in page and "Start with your email" not in page


def test_an_address_we_cannot_reach_is_not_saved(env):
    _reachable(env, False)
    for email in ("not-an-address", "x@mailinator.com", "amina@no-such-domain.example"):
        assert _begin(env, email).status_code == 400
    assert _leads(env) == []


def test_the_email_is_a_lead_at_once_and_the_details_fill_the_same_lead(env):
    _reachable(env)
    reply = _begin(env, "Amina@Studio.example", level="studio", wants_demo="1")
    assert reply.status_code == 303 and quote_funnel.COOKIE in reply.cookies
    assert [(lead["email"], lead["name"]) for lead in _leads(env)] == [("amina@studio.example", quote_funnel.NO_NAME)]
    second = env.client.get("/dubbing/quote").text
    assert 'name="target_langs"' in second and 'value="amina@studio.example"' in second
    assert 'name="wants_demo" value="1" checked' in second
    _begin(env)                                                      # coming back does not make a second lead
    assert len(_leads(env)) == 1
    assert env.client.post("/dubbing/quote", data=DETAILS).headers["location"] == "/dubbing/quote?sent=1"
    only, = _leads(env)
    assert only["name"] == "Amina Otieno" and only["company"] == "Studio Example"
    assert "English, German" in only["message"]
    assert 'action="/dubbing/quote/start"' in env.client.get("/dubbing/quote").text      # done: start afresh


def test_staff_are_told_roughly_what_a_request_is_worth(env):
    sent = []
    env.monkeypatch.setattr(notifications, "notify_staff", lambda subject, body: sent.append(body))
    env.client.post("/dubbing/quote", data=DETAILS)
    value = 24 * 10 * 2 * dubbing_services.rate("studio")
    assert f"Rough value at starting rates: ${value:,.0f}" in sent[-1]


def test_an_unfinished_request_gets_one_reminder_and_a_finished_one_none(env):
    _reachable(env)
    mails = []
    env.monkeypatch.setenv("KAULI_PUBLIC_BASE_URL", "https://kauli.example")
    env.monkeypatch.setattr(mailer, "email_configured", lambda: True)
    env.monkeypatch.setattr(mailer, "send_email",
                            lambda to, subject, body, **kw: mails.append((to, body)) or (True, ""))
    env.monkeypatch.setattr(notifications, "notify_staff", lambda subject, body: None)
    _begin(env, "stops@studio.example")
    env.client.cookies.clear()
    _begin(env)
    env.client.post("/dubbing/quote", data=DETAILS)
    mails.clear()
    assert quote_funnel.follow_up("hello@kauli.example") == 0                         # too soon
    later = time.time() + quote_funnel.REMIND_AFTER_S + 60
    assert quote_funnel.follow_up("hello@kauli.example", later) == 1
    assert quote_funnel.follow_up("hello@kauli.example", later + 3600) == 0
    assert [to for to, _ in mails] == ["stops@studio.example"]
    assert "https://kauli.example/dubbing/quote" in mails[0][1]


def test_our_own_lookup_failing_never_turns_a_customer_away(monkeypatch):
    monkeypatch.setattr(email_check, "_resolver", lambda: "127.0.0.1")

    def broken(domain, server):
        raise OSError("no network")

    monkeypatch.setattr(email_check, "_ask_mx", broken)
    assert email_check.problem("amina@studio.example") is None
    monkeypatch.setattr(email_check, "_ask_mx", lambda domain, server: (3, 0))        # no such domain
    assert "mail server" in email_check.problem("amina@studio.example")
    monkeypatch.setattr(email_check, "_ask_mx", lambda domain, server: (0, 0))
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args: [("found",)])
    assert email_check.problem("amina@studio.example") is None


def test_there_is_one_dubbing_page_with_the_levels_prices_and_structured_offers(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    page = env.client.get("/dubbing")
    assert page.status_code == 200
    for words in ("Instant AI", "Studio", "OfferCatalog", "FAQPage", "/dubbing/quote?demo=1"):
        assert words in page.text, words
    assert "Transparent per-minute pricing" not in page.text and 'class="sp-table"' not in page.text
    assert env.client.get("/solutions/video-dubbing").status_code == 301
    sitemap = env.client.get("/sitemap.xml").text
    assert "/dubbing</loc>" in sitemap and "/solutions/video-dubbing" not in sitemap
    full = env.client.get("/llms-full.txt").text
    assert "## Dubbing levels" in full and "$0.80 per audio minute" in full


def test_the_film_guide_is_published_once_and_offers_a_demo(env):
    env.db.get_or_create_user("s9", "writer@example.com", "staff")
    assert dict(blog_guides.seed_guides("s9", guides=blog_dubbing.GUIDES)) == {blog_dubbing.SLUG: "published"}
    guide = blog_dubbing.GUIDES[0]
    assert len(guide["title"]) <= 70 and 80 <= len(guide["description"]) <= 160
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    page = env.client.get(f"/blog/{blog_dubbing.SLUG}").text
    assert "FAQPage" in page and "Dubbing a film or a series?" in page and "/dubbing/quote?demo=1&" in page
    assert f"/blog/{blog_dubbing.SLUG}" in env.client.get("/dubbing").text
    assert f"/blog/{blog_dubbing.SLUG}" in env.client.get("/llms.txt").text


def test_the_guide_quotes_the_same_prices_as_the_dubbing_page():
    assert f"${dubbing_services.rate('instant'):.2f} per audio-minute" in blog_dubbing.BODY
    assert f"${dubbing_services.rate('reviewed'):.2f} per audio-minute" in blog_dubbing.BODY
    assert "Need this transcribed?" in seo_pages.add_blog_ctas("<p>x</p>", "Podcast transcripts", "x")
