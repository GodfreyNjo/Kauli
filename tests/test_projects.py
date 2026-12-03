"""From an accepted quote to a happy customer: agreement, payment, files, delivery, changes, sign-off, feedback."""
import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_dubbing_sales import _ask, _quote  # noqa: E402
from test_kedapp import dub, env, wav_bytes, _staff  # noqa: E402,F401
from webapp import billing, project_flow, projects, projects_db, sales_db  # noqa: E402


def _accepted(env):
    quote = _quote(env, _ask(env))
    env.client.post(f"/staff/quotes/{quote['id']}/send")
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    reply = env.client.post(f"/q/{quote['token']}", data={"answer": "accepted", "full_name": "Amina"},
                            follow_redirects=False)
    project = projects_db.by_quote(quote["id"])
    assert reply.headers["location"] == f"/p/{project['token']}"
    return sales_db.get_quote(quote["id"]), project


def _anyone(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)


def test_the_whole_journey_to_feedback(env, dub):
    quote, project = _accepted(env)
    page = f"/p/{project['token']}"
    assert "Sign the services agreement" in env.client.get(page).text
    env.client.post(f"{page}/agreement", data={"full_name": "Amina Otieno", "agree": "1"})
    owed = project_flow.money(quote)
    assert owed["deposit"] + owed["balance"] == owed["total"]
    assert "Pay to start" in env.client.get(page).text
    _staff(env)
    for data in ({"action": "deposit", "value": "BANK-1"}, {"action": "materials"},
                 {"action": "link", "value": dub["id"]}, {"action": "deliver"}):
        env.client.post(f"/staff/projects/{project['id']}", data=data)
    assert env.client.get("/staff/projects").status_code == 200
    assert env.client.get(f"/staff/projects/{project['id']}").status_code == 200
    _anyone(env)
    pack = env.client.get(f"{page}/files/{dub['id']}.zip")
    assert pack.status_code == 200 and "dubbing_script.csv" in zipfile.ZipFile(io.BytesIO(pack.content)).namelist()
    env.client.post(f"{page}/review", data={"answer": "changes", "changes": "Line three is too fast."})
    assert projects_db.get(project["id"])["delivered_at"] is None
    assert env.client.get(f"{page}/files/{dub['id']}.zip").status_code == 404        # not delivered again yet
    _staff(env)
    env.client.post(f"/staff/projects/{project['id']}", data={"action": "deliver"})
    _anyone(env)
    env.client.post(f"{page}/review", data={"answer": "accept", "full_name": "Amina Otieno"})
    assert "Pay the balance" in env.client.get(page).text
    _staff(env)
    env.client.post(f"/staff/projects/{project['id']}", data={"action": "balance", "value": "BANK-2"})
    _anyone(env)
    env.client.post(f"{page}/feedback", data={"rating": "5", "comment": "Lovely work.", "may_quote": "1"})
    done = projects_db.get(project["id"])
    assert project_flow.current(done) == "done" and done["rating"] == 5 and done["may_quote"] == 1
    assert "All done" in env.client.get(page).text


def test_only_the_right_amount_from_the_provider_marks_a_card_payment(env):
    quote, project = _accepted(env)
    due = project_flow.money(quote)["deposit"]
    reference = f"PRJ-{project['id']}-deposit-abc123"
    assert projects.record_charge({"reference": "something-else"}) is False
    projects.record_charge({"reference": reference, "currency": "USD", "amount": int(due * 100) - 1})
    assert projects_db.get(project["id"])["deposit_at"] is None
    projects.record_charge({"reference": reference, "currency": "KES", "amount": int(due * 100)})
    assert projects_db.get(project["id"])["deposit_at"] is None
    env.monkeypatch.setattr(billing, "paystack_verify", lambda ref: {
        "status": "success", "reference": ref, "currency": "USD", "amount": int(round(due * 100))})
    env.client.get(f"/p/{project['token']}/paid", params={"reference": reference})
    assert projects_db.get(project["id"])["deposit_ref"] == reference


def test_a_project_page_is_private_and_shows_only_its_own_documents(env, dub):
    _quote_row, project = _accepted(env)
    page = f"/p/{project['token']}"
    assert env.client.get("/p/not-a-token").status_code == 404
    seen = env.client.get(page)
    assert seen.headers["x-robots-tag"].startswith("noindex") and "estimated margin" not in seen.text.lower()
    assert env.client.get(f"{page}/documents/service_agreement").status_code == 200
    assert env.client.get(f"{page}/documents/voice_consent").status_code == 404
    assert env.client.get(f"{page}/files/{dub['id']}.zip").status_code == 404
    assert env.client.get("/staff/projects", follow_redirects=False).status_code == 303


def test_the_dubbing_page_explains_the_journey_and_the_landing_page_leads_to_it(env):
    _anyone(env)
    page = env.client.get("/dubbing").text
    assert "From your first message to the finished dub" in page and "FAQPage" in page
    assert "Questions you probably have" in page
    moved = env.client.get("/solutions/video-dubbing?use=video")
    assert moved.status_code == 301 and moved.headers["location"] == "/dubbing?use=video"
    assert "/dubbing/quote" in env.client.get("/llms.txt").text
