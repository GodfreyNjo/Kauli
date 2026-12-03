"""Contractor pay: within the agreed ranges, higher for harder and bigger work, and shown with its reason."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_contractors import _admin, _contractor  # noqa: E402
from test_kedapp import dub, env, wav_bytes  # noqa: E402,F401
from webapp import contractors_db, dubbing_services, pay_model  # noqa: E402

EASY = {"speakers": 1, "words_per_minute": 110, "confidence": 0.97, "language": "en"}
HARD = {"speakers": 7, "words_per_minute": 200, "confidence": 0.55, "language": "sw"}


def test_difficulty_is_read_from_the_job():
    easy, why = pay_model.difficulty(EASY, "creator")
    hard, _ = pay_model.difficulty(HARD, "film_tv")
    assert easy < 0.1 and hard > 0.9 and "1 speaker(s)" in why


def test_the_rates_stay_in_the_agreed_ranges_and_rise_with_the_work():
    assert pay_model.suggest("transcriber", 0.0) == 0.20 and pay_model.suggest("translator", 1.0) == 0.60
    assert pay_model.suggest("transcriber", 0.5) == 0.40
    lowest = pay_model.suggest("dubbing_editor", 0.0, "instant", "creator", "individual")
    top = pay_model.suggest("dubbing_editor", 1.0, "studio", "film_tv", "studio_client")
    assert 0.30 <= lowest < 0.60 and top == 3.00
    assert pay_model.suggest("dubbing_editor", 0.5, "studio", "film_tv", "studio_client") > pay_model.suggest(
        "dubbing_editor", 0.5, "reviewed", "film_tv", "studio_client")
    assert pay_model.suggest("voice_actor", 1.0, "studio") == 2.50


def test_an_assignment_takes_the_models_rate_unless_staff_type_one(env, dub):
    actor_id, _me = _contractor(env)
    _admin(env)
    shown = env.client.get("/staff/pay-rate", params={"order_id": dub["id"], "role": "dubbing_editor",
                                                      "difficulty": "very_hard", "level": "studio",
                                                      "content": "film_tv", "client": "studio_client"}).json()
    assert shown["rate"] == 3.00 and "Studio level" in shown["why"]
    url = f"/staff/contractors/{actor_id}/assign"
    env.client.post(url, data={"order_id": dub["id"], "role": "translator", "difficulty": "easy"})
    work = contractors_db.assignments(actor_id)[0]
    assert work["rate_per_min"] == 0.25 and "set by you as easy" in work["rate_basis"]
    env.client.post(url, data={"order_id": dub["id"], "role": "transcriber", "rate": "0.5"})
    work = next(w for w in contractors_db.assignments(actor_id) if w["role"] == "transcriber")
    assert work["rate_per_min"] == 0.5 and work["rate_basis"] == "Typed by staff."
    assert env.client.get(f"/staff/contractors/{actor_id}").status_code == 200
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    assert env.client.get("/staff/pay-rate", params={"order_id": dub["id"], "role": "translator"}).status_code == 401


def test_quote_margins_use_the_contractor_rates():
    for item, price in dubbing_services.QUOTE_RATES.items():
        cost = dubbing_services.cost_per_minute(item)
        assert 5 < cost < price * 0.7, (item, cost)
