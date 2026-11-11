"""Downloads wait for a chosen plan: web, billing page, payments and the Free
plan's card confirmation, against a throwaway database."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from tests.test_order_flow import env, wav_bytes  # noqa: E402,F401  (fixtures)


def _unchoose(env):
    conn = env.db.get_conn()
    conn.execute("UPDATE users SET plan_chosen_at = NULL WHERE id = 'u1'")
    conn.commit()


def _ready_order(env, wav, **kw):
    order = env.order_from(env.place(wav, **kw))
    env.db.update_order_status(order["id"], "ready_for_delivery")
    outdir = Path(order["outdir"])
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "transcript_en.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHello.\n", encoding="utf-8")
    return env.db.get_order(order["id"])


def test_free_minutes_never_unlock_a_download_only_paying_for_the_order_does(env, wav_bytes):
    order = _ready_order(env, wav_bytes)
    assert order["is_free_preview"] == 1
    _unchoose(env)
    r = env.client.get(f"/account/orders/{order['id']}/download/transcript")
    assert r.status_code == 303 and r.headers["location"] == "/account/billing?choose_plan=1"
    env.db.set_plan_chosen("u1")                                                     # on the Free plan, but this order was made with free minutes
    assert env.client.get(f"/account/orders/{order['id']}/download/transcript", follow_redirects=False).status_code == 303
    env.db.set_order_free_preview(order["id"], False)                                # ... until that order is paid for
    r = env.client.get(f"/account/orders/{order['id']}/download/transcript")
    assert r.status_code == 200 and "Hello." in r.text


def test_a_paid_plan_order_covered_by_included_minutes_is_not_locked(env, wav_bytes):
    order = _ready_order(env, wav_bytes)
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET tier = 'pro' WHERE id = ?", (order["id"],))     # made under a paid plan: its minutes were paid for
    conn.commit()
    conn.close()
    assert env.client.get(f"/account/orders/{order['id']}/download/transcript").status_code == 200


def test_paid_orders_are_gated_the_same_way(env, wav_bytes):
    order = _ready_order(env, wav_bytes, review_tier="human")
    assert order["is_free_preview"] == 0
    _unchoose(env)
    assert env.client.get(f"/account/orders/{order['id']}/download/transcript").status_code == 303


def test_order_page_and_banner_tell_the_user_what_to_do(env, wav_bytes):
    order = _ready_order(env, wav_bytes)
    _unchoose(env)
    page = env.client.get(f"/account/orders/{order['id']}").text
    assert "Subscribe to the Free plan" in page and "download/docx" not in page
    assert "plan-banner" not in page                               # no notice across the top
    assert "plan-banner" not in env.client.get("/account/billing").text
    env.db.set_plan_chosen("u1")
    env.db.set_order_free_preview(order["id"], False)
    page = env.client.get(f"/account/orders/{order['id']}").text
    assert "download/docx" in page and "plan-banner" not in page


def test_files_page_lists_nothing_until_a_plan_is_chosen(env, wav_bytes):
    _ready_order(env, wav_bytes, review_tier="human")
    _unchoose(env)
    assert "download/" not in env.client.get("/account/files").text
    env.db.set_plan_chosen("u1")
    assert "download/" in env.client.get("/account/files").text


def test_billing_page_offers_the_free_plan_until_it_is_chosen(env):
    _unchoose(env)
    page = env.client.get("/account/billing?choose_plan=1").text
    assert "Subscribe to the Free plan" in page and "Subscribe to the Free plan (pay as you go) to download and edit your files" in page
    env.db.set_plan_chosen("u1")
    page = env.client.get("/account/billing").text
    assert "Choose Free plan" not in page and "Your plan" in page


def _long(env, order, minutes=10):
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET duration_minutes = ? WHERE id = ?", (minutes, order["id"]))
    conn.commit()
    conn.close()
    return env.db.get_order(order["id"])


def test_subscribing_charges_the_full_price_of_the_order_even_when_free_minutes_covered_it(env, wav_bytes):
    env.monkeypatch.setenv("KAULI_PRICE_ENGINE", "off")             # standard prices
    order = _long(env, _ready_order(env, wav_bytes))
    _unchoose(env)
    amount = env.app._unlock_price(order)
    assert amount > 0
    calls = []
    env.monkeypatch.setattr(env.app.billing, "paystack_configured", lambda: True)
    env.monkeypatch.setattr(env.app, "_checkout", lambda *a, **k: (calls.append((a, k)), env.app.RedirectResponse("/pay-here", status_code=303))[1])
    page = env.client.get(f"/account/orders/{order['id']}").text
    assert f"pay ${amount:.2f} for this order" in page and "Free minutes cover processing and reading only" in page
    r = env.client.post("/account/billing/choose-free", data={"order_id": order["id"]}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/pay-here"
    args, kwargs = calls[0]
    assert args[4] == amount and args[5] == order["id"] and kwargs["payment_kind"] == "preview_unlock"       # the order's own full price, for that order
    assert not env.db.get_user("u1")["plan_chosen_at"]                                                         # nothing opens until the payment succeeds
    assert f"pay ${amount:.2f}" in env.client.get("/account/billing?choose_plan=1").text


def test_an_account_already_on_the_free_plan_pays_per_order_to_unlock_free_minute_results(env, wav_bytes):
    order = _long(env, _ready_order(env, wav_bytes))
    env.db.set_plan_chosen("u1")
    page = env.client.get(f"/account/orders/{order['id']}").text
    assert "Unlock this order" in page and "download/docx" not in page
    assert env.app._order_upsell_prices(order)["unlock"] == env.app._unlock_price(order)


def test_an_order_with_nothing_to_pay_opens_when_the_plan_is_chosen(env, wav_bytes):
    order = _long(env, _ready_order(env, wav_bytes), minutes=0)       # nothing to pay for
    _unchoose(env)
    r = env.client.post("/account/billing/choose-free", data={"order_id": order["id"]})
    assert r.status_code == 303 and "Downloads+and+editing+are+unlocked" in r.headers["location"]
    assert env.db.get_user("u1")["plan_chosen_at"] and not env.db.get_order(order["id"])["is_free_preview"]


def test_a_successful_payment_for_the_order_puts_the_account_on_the_free_plan(env, wav_bytes):
    order = _long(env, _ready_order(env, wav_bytes))
    _unchoose(env)
    env.db.create_payment("pay-free", "u1", "free", 4.37, None, "USD", "paystack", meta='{"kind": "preview_unlock"}', order_id=order["id"])
    assert env.app._activate_payment(env.db.get_payment("pay-free"), "ref-free", base_url="http://test/")
    assert env.db.get_user("u1")["plan_chosen_at"] and not env.db.get_order(order["id"])["is_free_preview"]


def test_the_old_card_confirmation_page_is_gone_and_its_links_land_on_the_plans(env):
    _unchoose(env)
    r = env.client.get("/account/verify-trial", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/account/billing?choose_plan=1"
    assert env.client.post("/account/verify-trial/pay", follow_redirects=False).status_code in (404, 405)
    home = env.client.get("/account/home").text
    assert "$1" not in home and "card check" not in home
    assert "to download and edit your files" not in home            # no banner across the top
    for path in ("/terms", "/privacy"):
        page = env.client.get(path).text
        assert "Godfrey" not in page and "Njoroge" not in page and "Forge Media Services team" in page
        assert "card verification charge" not in page


def test_the_card_confirmation_payment_unlocks_downloads_and_credits_the_dollar(env):
    conn = env.db.get_conn()
    conn.execute("UPDATE users SET plan_chosen_at = NULL, trial_verified_at = NULL WHERE id = 'u1'")
    conn.commit()
    pid = env.app.billing.new_reference()
    env.db.create_payment(pid, "u1", "free", 1.0, None, "USD", "paystack", order_id=None,
                          meta='{"kind": "trial_verification"}')
    assert env.app._activate_payment(env.db.get_payment(pid), "ref-verify")
    user = env.db.get_user("u1")
    assert user["plan_chosen_at"] and user["trial_verified_at"]
    assert env.db.wallet_credits_remaining("u1") > 0                # the $1 is credited, not a fee


def test_any_real_payment_counts_as_choosing_a_plan(env):
    _unchoose(env)
    pid = env.app.billing.new_reference()
    env.db.create_payment(pid, "u1", "free", 5.0, None, "USD", "paystack", order_id=None,
                          meta='{"kind": "credits_topup:50"}')
    assert env.app._activate_payment(env.db.get_payment(pid), "ref-topup")
    assert env.db.get_user("u1")["plan_chosen_at"]


def test_ordering_with_free_minutes_no_longer_waits_for_a_card_check(env, wav_bytes):
    conn = env.db.get_conn()
    conn.execute("UPDATE users SET plan_chosen_at = NULL, trial_verified_at = NULL WHERE id = 'u1'")
    conn.commit()
    r = env.place(wav_bytes)
    assert r.status_code == 303 and "/account/orders/" in r.headers["location"]
    assert "verify-trial" not in r.headers["location"]
    order = env.order_from(r)
    assert order["is_free_preview"] == 1 and env.submitted == [order["id"]]


def test_the_migration_grandfathers_existing_accounts_only(env):
    # a brand-new account has not chosen; accounts present at migration time already have
    env.db.get_or_create_user("new1", "new@example.com", "client")
    assert not env.db.get_user("new1")["plan_chosen_at"]
    env.db.set_plan_chosen("new1")
    first = env.db.get_user("new1")["plan_chosen_at"]
    env.db.set_plan_chosen("new1")                                  # idempotent
    assert env.db.get_user("new1")["plan_chosen_at"] == first


# ------------------------------------------------------------ the preview of a locked transcript
from kauli.models import Job, Segment  # noqa: E402
from webapp import locked_preview  # noqa: E402

_SENTENCES = ["The harvest started early this year.", "Farmers gathered near the river at dawn.",
              "Zebra herds crossed the valley slowly.", "Nobody expected such abundant rainfall.",
              "Quetzal feathers decorated the market stalls."]


def _fake_job(sentences=_SENTENCES, minutes_apart=15):
    """One line every `minutes_apart` minutes: at 15 minutes apart the first two lines come before minute 30."""
    return Job(segments=[Segment(segment_id=f"s{i}", index=i, start_ms=i * minutes_apart * 60000,
                                 end_ms=i * minutes_apart * 60000 + 5000, source_transcript=t, spoken=t)
                         for i, t in enumerate(sentences)])


def test_the_lines_after_the_first_30_minutes_are_scrambled_and_the_rest_is_untouched():
    job = _fake_job()
    masked = locked_preview.mask(job, "abc123")
    assert [s.source_final_text for s in masked.segments[:2]] == _SENTENCES[:2]
    assert [s.final_text for s in masked.segments[:2]] == _SENTENCES[:2]
    hidden = " ".join(s.source_final_text + " " + s.final_text for s in masked.segments[2:]).lower()
    for word in ("zebra", "quetzal", "abundant", "rainfall", "market"):
        assert word not in hidden                                       # nothing real survives in what is sent
    assert [len(s.source_final_text) for s in masked.segments[2:]] == [len(t) for t in _SENTENCES[2:]]   # same shape
    again = locked_preview.mask(job, "abc123")
    assert [s.source_final_text for s in again.segments] == [s.source_final_text for s in masked.segments]
    assert masked.segments[2].source_final_text != locked_preview.mask(job, "other").segments[2].source_final_text
    assert job.segments[2].source_final_text == _SENTENCES[2]            # the stored job is not changed
    assert locked_preview.hidden_share(job) == 60


def test_a_short_recording_has_nothing_hidden():
    job = _fake_job(minutes_apart=1)
    assert [s.source_final_text for s in locked_preview.mask(job, "x").segments] == _SENTENCES
    assert locked_preview.hidden_share(job) == 0 and locked_preview.hidden_share(None) == 0


def test_the_job_is_only_masked_while_the_order_is_locked(env, wav_bytes):
    order = _ready_order(env, wav_bytes)
    job = _fake_job()
    assert locked_preview.shown(job, order, lambda o: False) is job
    assert locked_preview.shown(None, order, lambda o: True) is None
    assert locked_preview.shown(job, order, lambda o: True) is not job


def test_a_locked_order_shows_the_whole_page_with_the_tools_greyed_out_and_the_late_lines_blurred(env, wav_bytes):
    order = _ready_order(env, wav_bytes)
    env.monkeypatch.setattr(env.app, "_load_job", lambda o: _fake_job())
    _unchoose(env)
    page = env.client.get(f"/account/orders/{order['id']}").text
    assert "Your results are ready to read" not in page                      # the long warning banner is gone
    assert 'class="order-workspace-grid"' in page and 'id="order-transcript-table"' in page and "tx-unlock-row" in page
    assert "The harvest started early" in page and "Farmers gathered" in page
    assert "Quetzal" not in page and "Zebra herds" not in page and "abundant" not in page   # not in the HTML at all
    first, bar = page.index("Farmers gathered"), page.index("Unlock whole transcript")
    assert first < bar < page.index('class="teaser-hidden"')
    assert page.count("tx-blurred") >= 3 and "60% more" in page
    assert 'class="tx-tools tx-tools-locked" inert' in page                  # there, but cannot be clicked
    assert 'class="mk-quick" inert' in page
    assert 'class="order-workspace-extras" inert' in page and 'id="tx-find-panel"' not in page
    assert 'data-open="tx-share-dialog"' not in page
    assert "Unlock this transcript to share, download, search or edit it" in page
    assert "Read the first 30 minutes now." in page
    cues = page.split('id="order-cues">')[1].split("</script>")[0]
    assert "harvest" in cues and "Quetzal" not in cues and "Zebra" not in cues      # the captions stop at minute 30 too
    assert 'data-unlock-open' in page and 'id="unlock-modal"' in page and "/static/unlock_dialog.js" in page
    window = page.split('id="unlock-modal"')[1].split("</dialog>")[0]
    assert "Pay as you go" in window and "Choose a plan" in window
    assert 'action="/account/billing/choose-free"' in window         # pay as you go: the existing checkout
    assert 'href="/account/billing?choose_plan=1"' in window          # a plan: its page; paying opens every transcript
    for name, price in (("Pro", "$19"), ("Premium", "$49")):
        assert name in window and price in window


def test_a_short_locked_recording_is_fully_readable_but_still_not_clickable(env, wav_bytes):
    order = _ready_order(env, wav_bytes)
    env.monkeypatch.setattr(env.app, "_load_job", lambda o: _fake_job(minutes_apart=1))
    _unchoose(env)
    page = env.client.get(f"/account/orders/{order['id']}").text
    assert "Quetzal feathers" in page and "tx-unlock-row" not in page and 'class="teaser-hidden"' not in page
    assert 'class="tx-tools tx-tools-locked" inert' in page and "Read the first" not in page
    assert 'class="od-dl" data-unlock-open' in page                      # the Download button still opens the choice


def test_an_unlocked_order_has_working_tools_and_nothing_blurred(env, wav_bytes):
    order = _ready_order(env, wav_bytes)
    env.monkeypatch.setattr(env.app, "_load_job", lambda o: _fake_job())
    env.db.set_order_free_preview(order["id"], False)
    page = env.client.get(f"/account/orders/{order['id']}").text
    assert "Quetzal feathers" in page and "tx-unlock-row" not in page
    assert "inert" not in page.split('id="order-transcript-table"')[0]
    assert 'data-open="tx-share-dialog"' in page and 'id="tx-find-panel"' in page


def test_the_download_button_of_a_locked_order_opens_the_same_choice(env, wav_bytes):
    order = _ready_order(env, wav_bytes)
    env.monkeypatch.setattr(env.app, "_load_job", lambda o: _fake_job())
    _unchoose(env)
    page = env.client.get(f"/account/orders/{order['id']}").text
    assert 'class="od-dl" data-unlock-open' in page and 'class="od-dl" href="#order-files"' not in page


def test_the_unlock_window_script_opens_it_and_falls_back_to_the_files():
    js = (Path(__file__).parent.parent / "webapp" / "static" / "unlock_dialog.js").read_text(encoding="utf-8")
    assert "dialog.showModal()" in js and 'window.location.hash = "#order-files"' in js
    assert "data-unlock-close" in js and "e.target === dialog" in js


def test_the_ai_tools_wait_for_a_plan_too(env, wav_bytes):
    order = _ready_order(env, wav_bytes)
    _unchoose(env)
    r = env.client.post(f"/account/orders/{order['id']}/ai-summary")
    assert r.status_code == 403 and "Unlock this order" in r.json()["error"]
    r = env.client.post(f"/account/orders/{order['id']}/ai-ask", json={"question": "what happened?"})
    assert r.status_code == 403
