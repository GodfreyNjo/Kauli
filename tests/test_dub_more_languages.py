"""Ordering one dub into several languages: one order per language, from one upload."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import _set_lara, env, wav_bytes  # noqa: E402,F401

DUB = {"source_lang": "en", "target_lang": "sw", "service_level": "dub", "review_tier": "human"}


def _orders(env, client_id):
    conn = env.db.get_conn()
    rows = conn.execute("SELECT * FROM orders WHERE client_id = ? ORDER BY created_at", (client_id,)).fetchall()
    conn.close()
    return rows


def _place(env, wav, **more):
    data = {**DUB, "instr_verbatim_level": "clean_read", "idempotency_key": "k1", **more}
    return env.client.post("/account/orders", data=data, files={"audio": ("clip.wav", wav, "audio/wav")})



def test_a_second_language_is_its_own_order_with_the_same_file_and_listed_on_the_pay_page(env, wav_bytes):
    _set_lara(env)
    env.monkeypatch.setattr(env.app.provider_health, "usable", lambda name: True)      # a Swahili voice is connected
    resp = _place(env, wav_bytes, source_lang="ki", target_lang="en", more_target_langs=["sw", "en"])
    first = env.order_from(resp)
    rows = _orders(env, first["client_id"])
    assert [r["target_lang"] for r in rows] == ["en", "sw"], resp.headers["location"]       # "en" twice: once
    sw = rows[1]
    assert sw["idempotency_key"] == "k1+sw" and sw["original_filename"] == first["original_filename"]
    assert sw["source_lang"] == "ki" and sw["service_level"] == "dub" and sw["review_tier"] == "human"
    assert Path(sw["audio_path"]).stat().st_ino == Path(first["audio_path"]).stat().st_ino     # linked, not copied
    assert [r["id"] for r in env.db.get_language_siblings(first)] == [sw["id"]]
    assert [r["id"] for r in env.db.get_language_siblings(sw)] == [first["id"]]
    page = env.client.get(f"/account/orders/{first['id']}/pay").text
    assert "Also from this file" in page and f"/account/orders/{sw['id']}" in page
    again = _place(env, wav_bytes, source_lang="ki", target_lang="en", more_target_langs=["sw"])   # pressed twice
    assert env.order_from(again)["id"] == first["id"] and len(_orders(env, first["client_id"])) == 2


def test_a_language_that_cannot_be_dubbed_is_named_with_why_and_the_rest_still_ordered(env, wav_bytes):
    env.monkeypatch.setattr(env.app, "_review_extra_languages", lambda: {"es"})
    resp = _place(env, wav_bytes, source_lang="sw", target_lang="en", more_target_langs=["es"])
    first = env.order_from(resp)
    from urllib.parse import unquote
    note = unquote(resp.headers["location"])
    assert "Not ordered: Spanish (Dubbing into Spanish needs a premium voice" in note
    assert [r["target_lang"] for r in _orders(env, first["client_id"])] == ["en"]


def test_extra_languages_are_ignored_unless_the_order_is_a_dub(env, wav_bytes):
    first = env.order_from(_place(env, wav_bytes, source_lang="sw", target_lang="en", service_level="translate",
                                  review_tier="ai", more_target_langs=["es"]))
    assert len(_orders(env, first["client_id"])) == 1


def test_the_order_window_offers_the_choice_and_prices_each_language():
    root = Path(__file__).parent.parent / "webapp"
    page = (root / "templates/client_dashboard.html").read_text(encoding="utf-8")
    js = (root / "static/client_wizard.js").read_text(encoding="utf-8")
    assert 'name="more_target_langs"' in page and "Also dub into" in page and 'id="price-langs-row"' in page
    assert "function syncMoreLanguages" in js and "moreLangs * perLanguage" in js
