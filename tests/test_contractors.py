"""Independent contractors: agreement, assigned work only, the editor for their own jobs, and the monthly pay run."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_kedapp import dub, env, wav_bytes, _staff  # noqa: E402,F401
from webapp import contractor_pay, contractors, contractors_db  # noqa: E402


def _admin(env):
    user = {**_staff(env), "is_admin": 1}
    env.monkeypatch.setattr(env.app, "current_user", lambda request: user)
    return user


def _contractor(env):
    """A roster entry with its signed-in account."""
    _admin(env)
    reply = env.client.post("/staff/contractors", follow_redirects=False, data={
        "name": "Wanjiru K", "email": "wanjiru@example.com", "languages": "sw, en", "services": "dubbing_editor"})
    actor_id = reply.headers["location"].rsplit("/", 1)[1]
    env.db.get_or_create_user("c1", "wanjiru@example.com", "voice_actor")
    env.db.link_voice_actor_user("wanjiru@example.com", "c1")
    me = {**dict(env.db.get_user("c1")), "client_scope_id": "c1"}
    return actor_id, me


def _as(env, user):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: user)


def _assign(env, actor_id, order_id, **extra):
    _admin(env)
    env.client.post(f"/staff/contractors/{actor_id}/assign",
                    data={"order_id": order_id, "role": "dubbing_editor", "minutes": "10", **extra})
    return contractors_db.assignments(actor_id)[0]


def test_the_editor_opens_only_for_a_signed_contractor_on_their_own_job(env, dub):
    actor_id, me = _contractor(env)
    editor, api = f"/staff/kedapp/{dub['id']}/editor", f"/staff/kedapp/{dub['id']}/api"
    _as(env, me)
    assert env.client.get(editor, follow_redirects=False).status_code in (303, 307)       # nothing assigned
    assert env.client.get(f"{api}/state").status_code == 404
    _assign(env, actor_id, dub["id"])
    _as(env, me)
    assert env.client.get(f"{api}/state").status_code == 404                              # not signed yet
    env.client.post("/actor/agreement", data={"full_name": "Wanjiru K", "agree": "1"})
    assert env.client.get(editor).status_code == 200
    state = env.client.get(f"{api}/state")
    assert state.status_code == 200 and not any(s["can_clone"] or s["ask_consent"] for s in state.json()["speakers"])
    page = env.client.get(editor).text
    assert "delivery-pack" not in page and "kd-dlg-finish\"" not in page.split("kd-dlg-return")[0]
    for path in ("speaker/A/clone", "ask-clone-consent", "level"):
        assert env.client.post(f"{api}/{path}", json={}).status_code == 403, path
    assert env.client.get(f"/staff/orders/{dub['id']}/delivery-pack.zip", follow_redirects=False).status_code == 303
    assert env.client.get("/staff/contractors", follow_redirects=False).status_code == 303
    work = contractors_db.assignments(actor_id)[0]
    env.client.post(f"/actor/assignments/{work['id']}/submit")
    assert env.client.get(f"{api}/state").status_code == 404                              # handed in: closed again


def test_the_contractor_sees_their_work_and_agreement_and_nobody_elses(env, dub):
    actor_id, me = _contractor(env)
    _assign(env, actor_id, dub["id"])
    _as(env, me)
    page = env.client.get("/actor")
    assert page.status_code == 200 and "Assigned work" in page.text and "How you are paid" in page.text
    assert "Before you start" in page.text                                              # the steps left to set up
    agreement = env.client.get(f"/contractor-agreement/{actor_id}")
    assert agreement.status_code == 200 and "not as an employee" in agreement.text
    assert env.client.get("/contractor-agreement/someone-else", follow_redirects=False).status_code == 303
    assert env.client.get(f"/contractor-agreement/{actor_id}.docx").status_code == 200


def test_approved_work_is_paid_in_the_monthly_run_with_tax_and_a_statement(env, dub):
    actor_id, me = _contractor(env)
    work = _assign(env, actor_id, dub["id"], rate="2.5", bonus="0.5")
    assert contractor_pay.amount(work) == 30.0
    _as(env, me)
    env.client.post("/actor/agreement", data={"full_name": "Wanjiru K", "agree": "1"})
    env.client.post("/actor/payout", data={"method": "mpesa", "handle": "+254700000000", "residency": "ke"})
    env.client.post(f"/actor/assignments/{work['id']}/submit")
    _admin(env)
    env.client.post(f"/staff/contractors/{actor_id}/assignments/{work['id']}", data={"status": "approved"})
    line = contractor_pay.run_lines(contractors_db.payable(), withhold=True)[0]
    assert (line["gross"], line["tax"], line["net"]) == (30.0, 1.5, 28.5)
    assert env.client.get("/staff/payouts?tax=1").status_code == 200
    file = env.client.get("/staff/payouts/file.csv?tax=1").text
    assert "'+254700000000" in file and "28.50" in file                    # a phone number is never read as a formula
    env.client.post("/staff/payouts/pay", data={"actor_id": actor_id, "reference": "", "tax": "1"})
    assert contractors_db.payable()                                         # no reference, not paid
    env.client.post("/staff/payouts/pay", data={"actor_id": actor_id, "reference": "ABC123", "tax": "1"})
    assert not contractors_db.payable()
    run = contractors_db.pay_runs()[0]["run"]
    paper = env.client.get(f"/staff/payouts/statement/{run}/{actor_id}")
    assert paper.status_code == 200 and "US$28.50" in paper.text and "ABC123" in paper.text
    _as(env, me)
    assert env.client.get(f"/staff/payouts/statement/{run}/{actor_id}").status_code == 200
    assert env.client.get(f"/staff/payouts/statement/{run}/other", follow_redirects=False).status_code == 303
    assert contractors.portal_context(env.db.get_voice_actor(actor_id))["paid"] == 30.0
