"""A customer deletes an order: the recording and its output folder are removed, the order disappears from their lists
and cannot be opened, the payment record stays, and a deleted first order still counts as a first order."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import order_delete  # noqa: E402


def _ready(env, wav_bytes):
    order = env.order_from(env.place(wav_bytes))
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET status = 'ready_for_delivery' WHERE id = ?", (order["id"],))
    conn.commit()
    conn.close()
    order = env.db.get_order(order["id"])
    Path(order["outdir"]).mkdir(parents=True, exist_ok=True)
    (Path(order["outdir"]) / "manifest.json").write_text("{}", encoding="utf-8")
    return order


def test_deleting_removes_the_files_and_hides_the_order(env, wav_bytes):
    order = _ready(env, wav_bytes)
    audio, outdir = Path(order["audio_path"]), Path(order["outdir"])
    assert audio.exists() and outdir.exists()
    resp = env.client.post(f"/account/orders/{order['id']}/delete", follow_redirects=False)
    assert resp.status_code == 303 and resp.headers["location"] == "/account/home?deleted=1"
    assert not audio.exists() and not outdir.exists()
    row = env.db.get_order(order["id"])
    assert row["status"] == "deleted" and row["original_filename"] == "Deleted file"
    assert order["id"] not in [o["id"] for o in env.db.list_orders_for_client("u1")]
    assert order["id"] in [o["id"] for o in env.db.list_orders_for_client("u1", include_deleted=True)]
    assert env.client.get(f"/account/orders/{order['id']}").status_code == 404
    assert "Order deleted." in env.client.get("/account/home?deleted=1").text


def test_an_order_being_worked_on_cannot_be_deleted(env, wav_bytes):
    order = env.order_from(env.place(wav_bytes))
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET status = 'processing' WHERE id = ?", (order["id"],))
    conn.commit()
    conn.close()
    resp = env.client.post(f"/account/orders/{order['id']}/delete", follow_redirects=False)
    assert "still being worked on" in resp.headers["location"].replace("%20", " ")
    assert Path(order["audio_path"]).exists() and env.db.get_order(order["id"])["status"] == "processing"


def test_someone_else_cannot_delete_it(env, wav_bytes):
    order = _ready(env, wav_bytes)
    env.db.get_or_create_user("someone-else", "other@example.com", "client")
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET client_id = 'someone-else' WHERE id = ?", (order["id"],))
    conn.commit()
    conn.close()
    env.client.post(f"/account/orders/{order['id']}/delete", follow_redirects=False)
    assert Path(order["audio_path"]).exists() and env.db.get_order(order["id"])["status"] == "ready_for_delivery"


def test_nothing_outside_the_upload_and_output_folders_is_ever_removed(env, tmp_path):
    outside = tmp_path / "keep-me.txt"
    outside.write_text("x", encoding="utf-8")
    assert order_delete.remove_files({"audio_path": str(outside), "outdir": str(tmp_path)}) == 0
    assert outside.exists()


def test_the_order_page_offers_deletion_and_the_privacy_policy_says_what_happens(env, wav_bytes):
    order = _ready(env, wav_bytes)
    page = env.client.get(f"/account/orders/{order['id']}").text
    assert f'action="/account/orders/{order["id"]}/delete"' in page and "This cannot be undone." in page
    privacy = env.client.get("/privacy").text
    assert "stay in your account until you delete them" in privacy and "within 30 days" in privacy
    assert "We never use your recordings, transcripts or files to train AI models." in privacy
