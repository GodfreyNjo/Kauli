"""Starting an order fills the screen (the order window): one title and one way in at a time, a picture beside the form,
a recorder with a microphone choice and a small bar, and a way out that never loses a running upload or recording."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401
from webapp import js_strings  # noqa: E402

STATIC = Path(__file__).parent.parent / "webapp" / "static"
WINDOW = (STATIC / "order_window.js").read_text(encoding="utf-8")
RECORDER = (STATIC / "recorder.js").read_text(encoding="utf-8")
CSS = (STATIC / "style.css").read_text(encoding="utf-8")
EARLY = r"<script>\(function \(\) \{\s*var d = document.documentElement.*?\}\)\(\);</script>"


def test_each_way_in_has_a_title_a_picture_and_the_window_has_a_way_out(env):
    page = env.client.get("/account").text
    assert 'class="ow-panel"' in page and 'id="ow-close"' in page and 'aria-modal="true"' in page
    titles = (("upload", "Upload &amp; Process"), ("youtube", "Process from a Video Link"),
              ("record", "Record &amp; Process"), ("cloud", "Process from Cloud"))
    for source, title in titles:
        assert f'data-for="{source}"' in page and title in page, source
    assert page.count('class="ow-side-v"') == 4 and "/static/order_window.js" in page


def test_the_window_is_open_from_the_first_frame_for_a_link_a_source_or_an_error(env):
    page = env.client.get("/account").text
    early = re.search(EARLY, page, re.S).group(0)
    assert '"#order-form"' in early and 'q.get("source")' in early and "data-ow-error" in early
    card_tag = page.split('id="new-project"', 1)[1].split(">", 1)[0]
    assert "data-ow-error" not in card_tag                                   # nothing went wrong: not forced open


def test_the_spotlight_tour_does_not_run_on_top_of_the_window(env):
    page = env.client.get("/account").text
    if "KauliTour.start" in page:
        assert 'classList.contains("ow-js")' in page


def test_closing_goes_back_where_the_person_was_and_never_while_something_runs():
    assert "history.back()" in WINDOW and "location.assign(cameFrom)" in WINDOW
    assert "function busy()" in WINDOW and "recording ||" in WINDOW and "wizard-upload-progress" in WINDOW
    assert WINDOW.index("if (!isOpen() || busy()) return;") < WINDOW.index("kauliConfirm")
    assert '"Escape"' in WINDOW and "e.target === card" in WINDOW             # Esc and a click outside close it too


def test_the_order_window_is_always_the_wide_form_and_only_the_meeting_window_keeps_its_picture():
    assert 'toggle("ow-wide", wide)' in WINDOW and "var wide = !isMeeting;" in WINDOW
    assert ":is(#new-project, #new-meeting).ow-open.ow-wide .ow-side { display: none; }" in CSS


def test_only_the_chosen_way_in_is_shown_and_without_scripts_the_page_still_works():
    hidden_rule = "html.ow-js :is(#new-project, #new-meeting):not(.ow-open) { display: none; }"
    assert hidden_rule in CSS                                                  # only if scripts can open it
    for source in ("upload", "youtube", "record", "cloud"):
        assert f'[data-source="{source}"] .ow-title[data-for="{source}"]' in CSS


def test_the_recorder_has_two_switches_a_microphone_choice_and_a_floating_bar(env):
    page = env.client.get("/account").text
    ids = ("opt-mic", "opt-system", "rec-device", "rec-pill", "pill-stop", "pill-pause", "pill-discard", "pill-time")
    for ident in ids:
        assert f'id="{ident}"' in page, ident
    assert "Start recording" in page and "Personalize Settings" in page
    assert "getDisplayMedia" in RECORDER and "createMediaStreamDestination" in RECORDER   # system sound + mic mixed
    assert "enumerateDevices" in RECORDER and 'tellWindow("recording")' in RECORDER
    assert "kauli-rec" in WINDOW and "ow-away" in WINDOW                       # the window steps aside while it runs


def test_system_sound_is_asked_first_while_the_click_counts_and_only_sound_is_kept():
    start = RECORDER[RECORDER.index("function start()"):]
    assert start.index("captureSystem()") < start.index("captureMic()")
    assert "getAudioTracks()" in RECORDER and "video: true, audio: true" in RECORDER
    assert "video/" not in RECORDER                                            # nothing is recorded as video


def test_the_words_the_new_scripts_show_are_translated_with_the_rest():
    found = js_strings.english_strings()
    words = ("Start recording", "Default microphone", "Recording discarded.",
             "Turn on the microphone or system audio first.",
             "Close this window? The files and choices you added here will be lost.")
    for text in words:
        assert text in found, text


# ---------------------------------------------------------------- the meeting window
def _meet_env(env):
    env.monkeypatch.setenv("RECALL_API_KEY", "test-key")
    return env.client.get("/account/meetings").text


def test_the_meeting_form_lives_in_a_window_and_nowhere_else_on_the_page(env):
    page = _meet_env(env)
    assert 'id="new-meeting"' in page and 'data-for="meeting"' in page and "Process Meeting" in page
    assert page.count('name="meeting_url"') == 1                           # one form to send Kauli, not two
    assert "Let Kauli join for you" not in page and "Send Kauli to a meeting" not in page
    assert 'id="new-meeting-btn"' in page and "/static/order_window.js" in page


def test_the_calendar_is_offered_once_and_only_inside_the_window(env):
    env.monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", "id")
    env.monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "secret")
    page = _meet_env(env)
    assert page.count("Connect my calendar") == 1
    assert page.index("Connect my calendar") > page.index('id="new-meeting"')


def test_a_failed_send_comes_back_with_the_window_open_and_the_reason_in_it(env):
    page = _meet_env(env)
    assert "data-ow-error" not in page.split('id="new-meeting"', 1)[1].split(">", 1)[0]
    page = env.client.get("/account/meetings?error=Pick+a+language").text
    assert 'data-ow-error="1"' in page and page.count("Pick a language") == 1


def test_the_home_card_and_the_integrations_open_the_meeting_window(env):
    env.monkeypatch.setenv("RECALL_API_KEY", "test-key")
    assert 'href="/account/meetings?new=1"' in env.client.get("/account/home").text
    assert "/account/meetings?new=1" in env.client.get("/account/integrations").text


def test_the_window_script_serves_both_windows():
    assert 'document.getElementById("new-meeting")' in WINDOW and '"#new-meeting"' in WINDOW
    assert 'document.getElementById("meeting-url")' in WINDOW


def test_the_windows_are_sized_like_transkriptors_not_the_whole_screen():
    tail = CSS[CSS.rindex("the windows at Transkriptor's size"):]
    assert "width: min(880px, 100%)" in tail and "max-height: calc(100vh - 40px)" in tail
    assert "font-size: 0.875rem" in tail                                  # 14 px type at a browser zoom of 100%
    assert "#new-project.ow-open .lang-learned { display: block; }" in CSS   # the "reset" note stays reachable
    assert "main.scrollTop = 0" in WINDOW                                 # #order-form must not scroll the title away
    assert 'window.addEventListener("load", toTop)' in WINDOW


def test_the_browser_is_allowed_to_give_our_own_pages_the_microphone_and_a_tabs_sound(env):
    policy = env.client.get("/account").headers["permissions-policy"]
    assert "microphone=(self)" in policy and "display-capture=(self)" in policy    # microphone=() blocks the recorder
    assert "camera=()" in policy and "geolocation=()" in policy                     # nothing else was opened up
    assert "microphone=()" not in policy


def test_the_upload_window_matches_its_design(env):
    page = env.client.get("/account").text
    assert 'id="ow-restored"' in page and "Your entered data is still here." in page and 'id="ow-start-over"' in page
    assert 'class="ow-checks"' in page
    assert all(f"<li>{w}</li>" in page for w in ("Transcription", "Translation", "Dubbing"))
    assert "ow-light-art" in page and "<li>AVI</li>" in page and "Up to <b>10</b> files" in page
    wizard = (STATIC / "client_wizard.js").read_text(encoding="utf-8")
    assert 'kT("Your entered data is still here.")' in wizard and "fileQueue.length = 0;" in wizard
    assert "clearStaged();" in wizard[wizard.index("function bindStartOver"):]    # it also forgets the kept files


# ---------------------------------------------------------------- one window for the whole order
def test_the_order_is_one_screen_not_three_windows(env):
    page = env.client.get("/account").text
    assert "Audio or video &middot; AI or human review" in page                    # the subtitle under the title
    assert re.findall(r'<span class="wizard-step-label">([^<]+)</span>', page) == ["Upload", "Options", "Review"]
    for heading in (">Files</h2>", ">Review</h2>", "Delivery speed", "Service</legend>", "Order summary"):
        assert heading in page, heading
    assert 'id="rv-delivery"' in page                                       # the review table says the delivery
    assert 'class="ow-more" id="hr-options"' in page and "Human review options" in page  # opens for Human review
    assert page.index('id="review-tier-fieldset"') < page.index('id="hr-options"') < page.index('id="tier-fieldset"')


def test_the_script_shows_every_part_at_once_and_follows_every_change():
    wizard = (STATIC / "client_wizard.js").read_text(encoding="utf-8")
    assert 'const SINGLE = document.documentElement.classList.contains("ow-js");' in wizard
    assert "if (SINGLE) { currentStep = TOTAL_STEPS;" in wizard                    # a step change is only a refresh now
    setup = wizard[wizard.index("function setupSingle"):wizard.index("// The delivery switch")]
    assert "step.hidden = false" in setup and '$("#wizard-next").hidden = true' in setup
    assert '$("#wizard-submit").hidden = false' in setup and "MutationObserver" in setup
    assert '["input", "change"]' in setup                                   # review and price follow each choice
    assert "if (SINGLE) setupSingle();" in wizard
    assert 'states = hasInput ? ["done", "done", "active"] : ["active", "", ""]' in wizard    # the progress strip


def test_submit_checks_that_a_file_or_link_is_chosen_since_there_is_no_next_button():
    wizard = (STATIC / "client_wizard.js").read_text(encoding="utf-8")
    submit = wizard[wizard.index('form.addEventListener("submit"'):]
    assert submit.index("if (!step1Valid()) return;") < submit.index("rememberChoices(form);")
    assert "if (SINGLE) { step1Valid(); return; }" in wizard                 # the YouTube arrow: checks, then Submit


def test_the_layout_puts_files_beside_the_options_and_the_review_beside_the_price():
    one = '#new-project.ow-open .wizard-pane[data-pane="1"] { display: block !important; grid-column: 1; grid-row: 1;'
    assert one in CSS
    assert 'data-pane="2"] .wizard-grid > div:first-child { grid-column: 2; grid-row: 1;' in CSS
    assert 'data-pane="2"] .pricing-summary { grid-column: 2; grid-row: 2;' in CSS
    three = '#new-project.ow-open .wizard-pane[data-pane="3"] { display: block !important; grid-column: 1; grid-row: 2;'
    assert three in CSS
    assert "#new-project.ow-open #wizard-next, #new-project.ow-open #wizard-back" in CSS   # Submit is the way on


def test_the_service_cards_carry_no_prices_and_the_progress_has_its_own_window(env):
    page = env.client.get("/account").text
    cards = page.split('id="tier-fieldset"')[1].split("</fieldset>")[0]
    assert "tier-price" not in cards and "/min" not in cards and "Transcription + Translation" in cards
    window = page.split('id="wizard-upload-progress"')[1][:300]
    assert 'class="wizard-upload-progress wup"' in page and 'role="dialog"' in window
    assert "Your file is being set up" in page and 'id="wup-close"' in page
    assert "We are getting your file ready" not in page                          # no explanation under it
    js = (Path(__file__).parent.parent / "webapp" / "static" / "client_wizard.js").read_text(encoding="utf-8")
    assert '.wup-window' in js and 'progressWrap.hidden = true' in js


def test_the_progress_window_follows_the_order_and_takes_the_person_to_payment_by_itself(env):
    follow = (STATIC / "order_follow.js").read_text(encoding="utf-8")
    assert "/progress" in follow and "pending_payment" in follow
    assert 'kT("Waiting for your payment")' in follow
    assert "window.location.assign(payUrl)" in follow                   # it goes to the payment page itself
    assert "window.open" not in follow and "Open the payment window" not in follow    # no pop-up for a browser to block
    assert 'kT("Continue to payment")' in follow                        # one tap, only if the jump is slow
    assert "window.location.replace(orderUrl)" in follow
    assert "wrap.hidden" in follow                                      # closing it stops the watching, not the order
    wizard = (STATIC / "client_wizard.js").read_text(encoding="utf-8")
    assert "window.kauliFollowOrder(" in wizard
    assert wizard.index("kauliFollowOrder") < wizard.index("window.location.replace(landedUrl)")
    page = env.client.get("/account").text
    assert "/static/order_follow.js" in page and "pay_popup.js" not in page
    assert not (STATIC / "pay_popup.js").exists()
    assert "order_follow.js" in js_strings._FILES                       # its words are translated like the rest


def test_the_transcript_play_button_shows_pause_while_its_line_plays():
    html = (Path(__file__).parent.parent / "webapp" / "templates" / "order_detail.html").read_text(encoding="utf-8")
    assert "function syncPlaying()" in html and 'txTable.classList.toggle("is-playing", on)' in html
    assert '["play", "pause", "ended"].forEach' in html and "media.pause(); syncPlaying();" in html
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert "#order-transcript-table.is-playing tr.order-transcript-active .tx-time::before" in css


def test_the_order_window_is_three_columns_on_one_screen_with_the_extras_in_dropdowns(env):
    page = env.client.get("/account").text
    pane2 = page.split('data-pane="2"', 1)[1].split('data-pane="3"', 1)[0]
    assert pane2.index(">Options</h2>") < pane2.index('id="review-tier-fieldset"') < pane2.index('id="tier-fieldset"')
    assert pane2.index('id="tier-fieldset"') < pane2.index("mk-lang") < pane2.index('id="extras"')
    pane1 = page.split('data-pane="1"', 1)[1].split('data-pane="2"', 1)[0]
    assert "mk-lang" not in pane1 and "source-lang-select" not in pane1
    assert 'class="hr-body"' in page and "Secure payment after submission." not in page   # the review column is gone
    assert 'class="od-more ow-notes"' in page
    for rule in ("grid-template-columns: minmax(0, 1fr) minmax(0, 1.12fr) minmax(0, 1fr)",
                 '#new-project.ow-open .wizard-pane[data-pane="3"] { grid-column: 3; grid-row: 1; }',
                 "#new-project.ow-open #hr-options[open] > .hr-body", "@media (max-height: 700px)",
                 "#new-project.ow-open.ow-wide .ow-panel { width: min(1380px, 100%);"):
        assert rule in CSS, rule


def test_the_recorder_opens_as_a_window_with_language_service_and_a_help_window_for_the_microphone(env):
    page = env.client.get("/account").text
    for text in ("Recorder", "Personalize Settings", "Recorder Preview", 'id="rec-lang"', 'id="rec-service"',
                 "Advanced settings", 'id="adv-noise"', 'id="adv-echo"', 'id="adv-gain"', 'id="rec-x"'):
        assert text in page, text
    perm = page.split('id="rec-perm"')[1].split("</dialog>")[0]
    assert "Microphone Access Restricted" in perm
    assert "To use your microphone, please enable microphone permission." in perm
    assert perm.count("<li>") == 3 and "data-perm-close" in perm and "Continue" in perm
    saving = page.split('id="rec-saving"')[1].split("</dialog>")[0]
    assert "Your recording is being saved. Please wait" in saving
    assert '#new-project.ow-open[data-source="record"] #mk-rec { position: fixed;' in CSS


def test_a_refused_microphone_shows_the_help_a_stopped_take_shows_saving_and_then_goes_on_to_processing():
    assert 'error.name === "NotAllowedError"' in RECORDER and "showPermission();" in RECORDER
    assert "error.kauliSystem = true" in RECORDER
    assert "if (!discarding) showSaving();" in RECORDER
    assert "Math.max(0, 800 -" in RECORDER                             # shown long enough to be read
    assert "submitTake();" in RECORDER and "form.requestSubmit()" in RECORDER and "leaving" in RECORDER
    assert '"kauli-rec-leave"' in RECORDER and '"kauli-rec-leave"' in WINDOW
    assert "echoCancellation: on(" in RECORDER and "noiseSuppression: on(" in RECORDER
    assert "autoGainControl: on(" in RECORDER


def test_the_review_column_is_gone_from_the_order_form_and_the_window_is_two_columns(env):
    page = env.client.get("/account").text
    assert "Project / folder" not in page and "Optional details" not in page          # nothing of it is asked
    hidden = ("#new-project.ow-open .wizard-pane[data-pane=\"3\"], "
              "#new-project.ow-open .wizard-pane[data-pane=\"2\"] .pricing-summary")
    for rule in (hidden,
                 "{ display: none !important; }",
                 "#new-project.ow-open .order-form { grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr); }",
                 "#new-project.ow-open.ow-wide .ow-panel { width: min(1120px, 100%);"):
        assert rule in CSS, rule


def test_the_options_are_rows_that_open_one_at_a_time_as_dropdowns_and_the_drop_zone_is_like_a_two_panel_window(env):
    page = env.client.get("/account").text
    for sec, title in (("sec-delivery", "Delivery speed"), ("sec-service", "Service"), ("sec-lang", "Languages")):
        assert f'<details class="ow-sec" name="ow-acc" id="{sec}">' in page, sec
        assert f'<span class="ow-sec-t">{title}</span><span class="ow-sec-v" id="{sec}-v">' in page, sec
    assert page.index('id="sec-delivery"') < page.index('id="review-tier-fieldset"') < page.index('id="sec-service"')
    assert page.index('id="sec-lang"') < page.index("source-lang-select") < page.index('id="extras"')
    assert 'class="up-title">Transcribe<' in page and "Drag and drop files here" in page
    assert "Browse files" in page and "or</span>" in page
    chips = page.split('aria-label="Accepted formats">')[1].split("</ul>")[0]
    for kind in ("MP3", "WAV", "M4A", "MP4", "MOV", "MKV", "FLAC", "OGG", "OPUS", "WEBM", "AAC", "WMA", "AVI"):
        assert f"<li>{kind}</li>" in chips, kind
    assert "/static/order_sections.js" in page
    script = (STATIC / "order_sections.js").read_text(encoding="utf-8")
    assert "other.open = false" in script and "sec-delivery-v" in script and "\u2192" in script
    assert "#new-project.ow-open .ow-sec[open] > :not(summary) {" in CSS and "position: absolute; z-index: 6;" in CSS


def test_the_window_is_a_centred_fixed_size_with_the_restored_note_on_its_own_row():
    panel = "#new-project.ow-open.ow-wide .ow-panel { width: min(900px, 100%); height: min(620px, calc(100vh - 28px));"
    for rule in (panel,
                 "#new-project.ow-open #kp-restore { grid-row: 1; grid-column: 1 / -1;",
                 "grid-template-rows: auto minmax(0, 1fr) auto;",
                 "justify-content: center; min-height: 0; overflow-y: auto; padding: 30px 32px 16px; }"):
        assert rule in CSS, rule
