"""The free try-it box: translate, subtitles, nothing sent before it is checked, a silent cancel, and limits that cannot
be reset (cancelling, clearing cookies, restarting)."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from guest_flow import BROWSER, link_check, precheck, start_try, translation_on  # noqa: E402
from test_growth_flows import _real_sessions  # noqa: E402
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import guest_cleanup, guest_limits, guest_try  # noqa: E402

SIGNUP = "/login?mode=signup"


def _order(env, response):
    return env.db.get_order(response.json()["redirect"].rsplit("/", 1)[1])


def _guests(env):
    conn = env.db.get_conn()
    try:
        return conn.execute("SELECT COUNT(*) AS n FROM users WHERE is_guest = 1").fetchone()["n"]
    finally:
        conn.close()


# ------------------------------------------------------------------------------------------- what can be tried
def test_a_visitor_can_try_a_translation_and_it_is_ordered_as_one(env, wav_bytes):
    _real_sessions(env)
    translation_on(env)
    r = start_try(env, wav_bytes, service="translate", target_lang="sw")
    assert r.status_code == 200, r.text
    order = _order(env, r)
    assert order["service_level"] == "translate" and order["source_lang"] == "en" and order["target_lang"] == "sw"
    assert order["review_tier"] == "ai"


def test_subtitles_are_a_transcript_unless_another_language_is_chosen(env, wav_bytes):
    _real_sessions(env)
    translation_on(env)
    same = _order(env, start_try(env, wav_bytes, service="subtitles"))
    assert same["service_level"] == "transcribe" and same["target_lang"] == "en"
    other = _order(env, start_try(env, wav_bytes, service="subtitles", target_lang="sw"))
    assert other["service_level"] == "translate" and other["target_lang"] == "sw"


def test_mistakes_are_answered_in_plain_words_before_anything_is_ordered(env, wav_bytes):
    _real_sessions(env)
    translation_on(env)
    cases = ((dict(service="translate"), "Choose the language to translate into"),
             (dict(service="translate", target_lang="en"), "Choose the language to translate into"),
             (dict(service="translate", target_lang="ki"), "cannot translate into that language"),
             (dict(source_lang="ki"), "Choose the language spoken"))
    for data, words in cases:
        r = start_try(env, wav_bytes, **data)
        assert r.status_code == 400 and words in r.json()["error"], (data, r.text)
    assert _guests(env) == 0


# ------------------------------------------------------------------ nothing is sent before it has been checked
def test_nothing_is_accepted_without_a_pass_from_the_check(env, wav_bytes):
    _real_sessions(env)
    files = {"audio": ("talk.wav", wav_bytes, "audio/wav")}
    plain = env.client.post("/try/start", files=files, data={"source_lang": "en"}, headers=BROWSER)
    assert plain.status_code == 400 and "not checked" in plain.json()["error"]
    forged = env.client.post("/try/start", files=files, headers={**BROWSER, "X-Try-Token": "forged"})
    assert forged.status_code == 400 and _guests(env) == 0


def test_the_check_refuses_what_cannot_be_used_before_any_upload(env, wav_bytes):
    _real_sessions(env)
    disguised = b"MZ not media at all" * 20
    for name, content, words in (("notes.txt", wav_bytes, "not supported"), ("talk.wav", disguised, "real audio"),
                                 ("talk.wav", b"", "empty")):
        r = precheck(env, name, content)
        assert r.status_code == 400 and words in r.json()["error"], (name, r.text)
    big = precheck(env, "talk.wav", wav_bytes)
    assert big.status_code == 200
    oversize = {"kind": "file", "name": "a.wav", "size": 10 ** 9, "head": "UklGRg=="}
    huge = env.client.post("/try/precheck", headers=BROWSER, json=oversize)
    assert huge.status_code == 413 and huge.json()["signup"] == SIGNUP
    assert _guests(env) == 0


def test_a_pass_is_for_one_file_of_that_size_and_one_use(env, wav_bytes):
    _real_sessions(env)
    token = precheck(env, "talk.wav", wav_bytes).json()["token"]
    bigger = {"audio": ("talk.wav", wav_bytes + b"x" * 3_000_000, "audio/wav")}
    swapped = env.client.post("/try/start", files=bigger, headers={**BROWSER, "X-Try-Token": token})
    assert swapped.status_code == 413 and _guests(env) == 0
    files = {"audio": ("talk.wav", wav_bytes, "audio/wav")}
    assert env.client.post("/try/start", files=files, headers={**BROWSER, "X-Try-Token": token}).status_code == 200
    again = env.client.post("/try/start", files=files, headers={**BROWSER, "X-Try-Token": token})
    assert again.status_code == 400                                            # a pass works once


def test_scripts_and_unsupported_links_are_turned_away_at_the_check(env, wav_bytes):
    _real_sessions(env)
    script = link_check(env, "https://vimeo.com/1", {"user-agent": "python-requests/2"})
    assert script.status_code == 403
    other = link_check(env, "https://evil.example.com/x.mp4")
    assert other.status_code == 400 and "not one we can fetch" in other.json()["error"]
    local = link_check(env, "http://127.0.0.1/secret")
    assert local.status_code == 400
    vimeo = link_check(env, "https://vimeo.com/76979871")
    assert vimeo.status_code == 200 and vimeo.json()["token"]


def test_a_youtube_link_is_refused_up_front_while_this_server_cannot_fetch_it(env, monkeypatch):
    monkeypatch.setattr(env.app.video_links, "youtube_mode", lambda: "browser")
    r = link_check(env, "https://www.youtube.com/watch?v=abc")
    assert r.status_code == 400 and "blocking automatic downloads" in r.json()["error"]
    monkeypatch.setattr(env.app.video_links, "youtube_mode", lambda: "server")
    assert link_check(env, "https://www.youtube.com/watch?v=abc").status_code == 200


def test_a_video_link_becomes_an_order_like_a_file(env, wav_bytes, monkeypatch, tmp_path):
    _real_sessions(env)
    media = tmp_path / "clip.wav"
    media.write_bytes(wav_bytes)

    class FakeDownloader:
        def __init__(self, opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_info(self, url, download=False):
            return {"duration": 60}
    monkeypatch.setattr(env.app.yt_dlp, "YoutubeDL", FakeDownloader)
    monkeypatch.setattr(env.app, "_download_youtube", lambda url, dest: (media, "clip.wav", None))
    token = link_check(env, "https://vimeo.com/76979871").json()["token"]
    r = env.client.post("/try/link", data={"source_lang": "en"}, headers={**BROWSER, "X-Try-Token": token})
    assert r.status_code == 200, r.text
    assert _order(env, r)["review_tier"] == "ai"


# --------------------------------------------------------------------------------------- cancelling, silently
def test_cancelling_from_the_result_page_removes_everything_and_says_nothing(env, wav_bytes):
    _real_sessions(env)
    r = start_try(env, wav_bytes)
    order = _order(env, r)
    outdir = Path(order["outdir"])
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "manifest.json").write_text("{}", encoding="utf-8")
    audio = Path(order["audio_path"])
    cancel = env.client.post("/try/cancel", json={"order": order["id"]}, headers=BROWSER)
    assert cancel.status_code == 204 and cancel.content == b""
    assert env.db.get_order(order["id"]) is None and _guests(env) == 0
    assert not outdir.exists() and not audio.exists()


def test_cancelling_with_the_pass_before_or_after_the_order_leaves_nothing(env, wav_bytes):
    _real_sessions(env)
    token = precheck(env, "talk.wav", wav_bytes).json()["token"]
    env.client.post("/try/cancel", json={"token": token}, headers=BROWSER)
    files = {"audio": ("talk.wav", wav_bytes, "audio/wav")}
    late = env.client.post("/try/start", files=files, headers={**BROWSER, "X-Try-Token": token})
    assert late.status_code == 400 and _guests(env) == 0                       # a cancelled pass cannot be used
    made = start_try(env, wav_bytes)
    assert made.status_code == 200
    guest_id = _order(env, made)["client_id"]
    tid = next(t for t, st in guest_try._TRIES.items() if st["guest"] == guest_id)
    guest_try._cancel(tid)                                                     # cancelled while it was being processed
    assert _guests(env) == 0 and env.db.get_order(_order_id(made)) is None


def _order_id(response):
    return response.json()["redirect"].rsplit("/", 1)[1]


def test_a_real_customers_order_cannot_be_removed_this_way(env, wav_bytes):
    order = env.order_from(env.place(wav_bytes))
    assert guest_cleanup.discard(order["client_id"]) == 0
    assert env.db.get_order(order["id"]) is not None


# ------------------------------------------------------------------------------ the free minutes cannot be fished
def test_cancelling_does_not_give_the_try_back(env, wav_bytes):
    _real_sessions(env)
    for _ in range(3):
        made = start_try(env, wav_bytes)
        assert made.status_code == 200
        env.client.post("/try/cancel", json={"order": _order_id(made)}, headers=BROWSER)
    assert _guests(env) == 0                                                    # every account was removed...
    refused = start_try(env, wav_bytes)
    assert refused.status_code == 429 and "free tries" in refused.json()["error"]  # ...and the tries stayed used


def test_clearing_cookies_does_not_reset_the_limit_for_the_same_address(env, wav_bytes):
    _real_sessions(env)
    for _ in range(3):
        assert start_try(env, wav_bytes).status_code == 200
        env.client.cookies.clear()                                              # a new device each time
    assert start_try(env, wav_bytes).status_code == 429


def test_one_device_is_limited_even_from_different_addresses(env, wav_bytes, monkeypatch):
    _real_sessions(env)
    current = {"ip": ""}
    monkeypatch.setattr(env.app.rate_limit, "client_ip", lambda request: current["ip"])
    codes = []
    for ip in ("198.51.100.1", "203.0.113.9", "192.0.2.77", "100.64.5.5"):
        current["ip"] = ip
        codes.append(start_try(env, wav_bytes).status_code)
    assert codes[:3] == [200, 200, 200] and codes[3] == 429


def test_a_block_of_addresses_shares_one_limit(env, wav_bytes, monkeypatch):
    _real_sessions(env)
    monkeypatch.setattr(guest_limits, "MAX_BUSY", 100)
    for last in range(guest_limits.PER_SUBNET):
        monkeypatch.setattr(env.app.rate_limit, "client_ip", lambda request, n=last: f"198.51.100.{n}")
        env.client.cookies.clear()
        assert start_try(env, wav_bytes).status_code == 200
    monkeypatch.setattr(env.app.rate_limit, "client_ip", lambda request: "198.51.100.200")
    env.client.cookies.clear()
    assert start_try(env, wav_bytes).status_code == 429
    assert guest_limits.subnet_of("2001:db8:1:2:3:4:5:6") == "2001:db8:1:2"


def test_the_whole_site_has_a_daily_number_and_a_busy_limit(env, wav_bytes, monkeypatch):
    _real_sessions(env)
    monkeypatch.setattr(env.app, "GUEST_TRIALS_PER_DAY", 1)
    assert start_try(env, wav_bytes).status_code == 200
    assert "all used" in start_try(env, wav_bytes).json()["error"]
    monkeypatch.setattr(env.app, "GUEST_TRIALS_PER_DAY", 60)
    monkeypatch.setattr(guest_limits, "MAX_BUSY", 1)
    busy = start_try(env, wav_bytes)
    assert busy.status_code == 503 and "try again in a few minutes" in busy.json()["error"]


def test_the_page_can_ask_whether_free_tries_are_left_before_anyone_uploads(env, wav_bytes):
    _real_sessions(env)
    assert env.client.get("/try/availability").json() == {"open": True, "message": None, "signup": SIGNUP}
    for _ in range(3):
        assert start_try(env, wav_bytes).status_code == 200
    closed = env.client.get("/try/availability")
    assert closed.json()["open"] is False and "free account" in closed.json()["message"]
    assert closed.headers["cache-control"] == "no-store"


def test_a_file_that_is_refused_does_not_use_up_a_free_try(env, wav_bytes):
    _real_sessions(env)
    for _ in range(5):
        assert precheck(env, "notes.txt", b"not audio at all").status_code == 400
    assert env.client.get("/try/availability").json()["open"] is True
    for _ in range(3):
        assert start_try(env, wav_bytes).status_code == 200


# --------------------------------------------------------------------------------------------- failures and sweep
def test_an_unexpected_failure_is_a_clear_sentence_with_a_way_forward(env, wav_bytes, monkeypatch):
    _real_sessions(env)
    monkeypatch.setattr(env.app, "probe_duration_minutes", lambda p: 1 / 0)
    assert "could not read that recording" in start_try(env, wav_bytes).json()["error"]
    monkeypatch.setattr(env.app, "probe_duration_minutes", lambda p: 1.0)

    def explode(*args, **kwargs):
        raise RuntimeError("boom")
    monkeypatch.setattr(env.app, "create_order", explode)
    r = start_try(env, wav_bytes)
    assert r.status_code == 500 and "nothing was charged" in r.json()["error"] and r.json()["signup"] == SIGNUP


def test_an_unclaimed_try_is_removed_after_a_few_hours_but_one_with_an_emailed_link_is_kept(env, wav_bytes):
    _real_sessions(env)
    gone = _order(env, start_try(env, wav_bytes))
    kept = _order(env, start_try(env, wav_bytes))
    env.db.add_guest_claim("someone@example.com", kept["client_id"])
    conn = env.db.get_conn()
    conn.execute("UPDATE users SET created_at = created_at - 7 * 3600 WHERE is_guest = 1")
    conn.commit()
    conn.close()
    assert guest_cleanup.sweep() == 1
    assert env.db.get_order(gone["id"]) is None and env.db.get_order(kept["id"]) is not None


# ----------------------------------------------------------------------------------- the short result and the claim
def _segments(n):
    return [SimpleNamespace(segment_type="speech", start_ms=i * 8000, final_text=f"line {i} " + "word " * 12,
                            source_final_text=f"source {i}") for i in range(n)]


def test_the_guest_sees_only_a_short_part_of_the_result(env, wav_bytes, monkeypatch):
    _real_sessions(env)
    order = _order(env, start_try(env, wav_bytes))
    monkeypatch.setattr(env.app, "_load_job", lambda o: SimpleNamespace(segments=_segments(40)))
    lines = guest_try.preview(order)
    assert len(lines) == 12 and lines[0]["time"] == "0:00"                     # 30% of 40 lines
    env.db.update_order_status(order["id"], "ready_for_delivery")
    page = env.client.get(f"/account/orders/{order['id']}").text
    assert "The first 30% of your transcript" in page and "source 11<" in page and "source 12<" not in page
    assert "Get the full transcript" in page and f"/login?mode=signup&next=/account/orders/{order['id']}" in page


def test_a_translation_preview_shows_the_translated_words(env, wav_bytes, monkeypatch):
    _real_sessions(env)
    translation_on(env)
    order = _order(env, start_try(env, wav_bytes, service="translate", target_lang="sw"))
    monkeypatch.setattr(env.app, "_load_job", lambda o: SimpleNamespace(segments=_segments(3)))
    assert guest_try.preview(order)[0]["text"].startswith("line 0")


def test_signing_in_by_any_method_claims_the_try_made_in_this_browser(env, wav_bytes):
    _real_sessions(env)
    order = _order(env, start_try(env, wav_bytes))
    guest_id = order["client_id"]
    env.db.get_or_create_user("real-9", "fresh@example.com", "client")
    request = SimpleNamespace(session={"user_id": guest_id})
    guest_try.claim(request, "fresh@example.com", "real-9")                      # run by every sign-in and sign-up
    assert env.db.get_order(order["id"])["client_id"] == "real-9"


def test_the_share_shown_is_thirty_percent_and_never_less_than_one_line(env, wav_bytes, monkeypatch):
    _real_sessions(env)
    order = _order(env, start_try(env, wav_bytes))
    for total, shown in ((1, 1), (3, 1), (10, 3), (100, 30)):
        monkeypatch.setattr(env.app, "_load_job", lambda o, n=total: SimpleNamespace(segments=_segments(n)))
        assert len(guest_try.preview(order)) == shown, total
    monkeypatch.setattr(env.app, "_load_job", lambda o: SimpleNamespace(segments=[]))
    assert guest_try.preview(order) == []
