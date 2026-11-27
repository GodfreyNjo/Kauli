"""The order window must be drawn in its final, wide layout from the first frame. Its script (order_window.js) runs at the end of
the page, after the large scripts before it; if the card only becomes wide then, the first frames show the cramped three-panel
layout (the form squeezed on the left, options in the middle, a picture on the right) which then snaps into place."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401


def test_the_order_form_is_wide_from_the_first_frame_so_it_does_not_reflow_when_the_script_runs(env, wav_bytes):
    env.place(wav_bytes)                                          # signs the test customer in
    page = env.client.get("/account")
    assert page.status_code == 200
    assert 'class="card ds-card wizard-card ow-wide" id="new-project"' in page.text
