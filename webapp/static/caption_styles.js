/* The look of the captions: chosen under the order's player, drawn live over the video, and the look the "Video with captions" download
 * is made in. The choice is remembered in this browser. The video itself is made on the server (burned-in with ffmpeg), in the background:
 * this script asks for it, follows its percentage, and downloads it when it is ready.
 */
(function () {
  "use strict";
  var kT = window.kauliT || function (s, v) { return s; };
  var select = document.getElementById("cc-style"), box = document.getElementById("cc-style-box");
  if (!select || !box) return;
  var overlay = document.getElementById("order-caption-overlay"), desc = document.getElementById("cc-style-desc");
  var dialog = document.getElementById("tx-download-dialog"), orderId = select.dataset.order, KEY = "kauliCaptionStyle";
  var videoOption = dialog ? dialog.querySelector('input[name="tx-fmt"][value="video"]') : null;
  var msg = document.getElementById("tx-dl-msg"), go = document.getElementById("tx-dl-go"), label = document.getElementById("tx-dl-label");
  var busy = false;

  // The Social look: the words are white and only the one being spoken is lit, timed the way the burned-in video times it
  // (by the real word times, else by word length), so the preview and the downloaded video agree.
  window.kauliWords = function (el, cue, nowMs) {
    var lines = String(cue.t).split("\n").map(function (l) { return l.split(/\s+/).filter(Boolean); });
    var flat = [].concat.apply([], lines);
    if (!flat.length) { el.textContent = cue.t; return; }
    var starts = [], ends = [], at = 0;
    if (cue.w && cue.w.length === flat.length) {                     // the real time each word is spoken, from the recogniser
      cue.w.forEach(function (w) { starts.push(w[0] - cue.s); ends.push(w[1] - cue.s); });
    } else {
      var weights = flat.map(function (w) { return w.length + 1; });
      var sum = weights.reduce(function (a, b) { return a + b; }, 0);
      var totalCs = Math.max(Math.floor((cue.e - cue.s) * 0.85 / 10), flat.length);
      flat.forEach(function (w, i) {
        var ms = Math.max(1, Math.round(totalCs * weights[i] / sum)) * 10;
        starts.push(at); at += ms; ends.push(at);
      });
    }
    var t = nowMs - cue.s, on = -1;
    for (var i = 0; i < flat.length; i++) { if (t >= starts[i] && t < ends[i]) { on = i; break; } }
    var key = cue.s + ":" + on + ":" + cue.t;
    if (el.dataset.key === key) return;                              // nothing changed since the last look
    el.dataset.key = key;
    el.textContent = "";
    var n = 0;
    lines.forEach(function (words, li) {
      if (li) el.appendChild(document.createElement("br"));
      words.forEach(function (w, wi) {
        if (wi) el.appendChild(document.createTextNode(" "));
        var span = document.createElement("span");
        span.textContent = w;
        if (n === on) span.className = "cc-on";
        el.appendChild(span);
        n++;
      });
    });
  };

  function stored() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function remember(v) { try { localStorage.setItem(KEY, v); } catch (e) { /* the choice is only not remembered */ } }
  function chosen() { var o = select.options[select.selectedIndex]; return o ? o.textContent : ""; }
  function say(text, kind) {
    if (!msg) return;
    msg.textContent = text || "";
    msg.classList.toggle("is-success", !!text && kind === "success");
    msg.classList.toggle("is-error", !!text && kind === "error");
    msg.classList.toggle("is-busy", !!text && kind === "busy");
  }
  function videoSelected() {
    var r = dialog ? dialog.querySelector('input[name="tx-fmt"]:checked') : null;
    return !!r && r.value === "video";
  }

  function syncDialog() {
    if (!dialog) return;
    var video = videoSelected();
    ["tx-side-set", "tx-split-set", "tx-extra-set", "tx-media-set"].forEach(function (id) { var el = document.getElementById(id); if (el) el.hidden = video; });
    if (label) label.textContent = video ? kT("Download video") : kT("Download");
    if (busy) return;
    say(video ? kT("Captions in the {style} style, burned into the video.", { style: chosen() }) : "", "");
  }

  function apply() {
    var v = select.value, o = select.options[select.selectedIndex];
    if (overlay) overlay.className = overlay.className.replace(/\s*\bcc-[a-z]+\b/g, "") + " cc-" + v;      // the captions over the player take the look at once
    if (desc && o) desc.textContent = o.dataset.desc || "";
    remember(v);
    syncDialog();
  }

  var was = stored();
  if (was && [].some.call(select.options, function (o) { return o.value === was; })) select.value = was;
  box.hidden = !(overlay || videoOption);
  select.addEventListener("change", apply);
  apply();

  // ---- the video, made in the chosen look and downloaded when it is ready
  function finish(text, kind) {
    busy = false;
    if (go) go.disabled = false;
    say(text, kind);
    if (text && window.kpToast && kind) window.kpToast(text, kind);
  }
  function download(style) {
    var a = document.createElement("a");
    a.href = "/account/orders/" + orderId + "/download/captioned_" + style; a.download = "";
    document.body.appendChild(a); a.click(); a.remove();
    finish(kT("Your captioned video is downloading."), "success");
  }
  function follow(style) {
    fetch("/account/orders/" + orderId + "/captioned-video/status?style=" + encodeURIComponent(style), { credentials: "same-origin", cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("status"); return r.json(); })
      .then(function (d) {
        if (d.state === "ready") { download(style); return; }
        if (d.state === "failed") { finish(kT("The video could not be made. Please try again."), "error"); return; }
        say(kT("Creating your captioned video…") + (d.pct ? " " + d.pct + "%" : ""), "busy");
        setTimeout(function () { follow(style); }, 2500);
      })
      .catch(function () { finish(kT("Could not check on your video. Check your connection."), "error"); });
  }
  function make() {
    var style = select.value;
    busy = true;
    if (go) go.disabled = true;
    say(kT("Starting your captioned video…"), "busy");
    fetch("/account/orders/" + orderId + "/captioned-video", { method: "POST", credentials: "same-origin",
      headers: { "Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded" }, body: "style=" + encodeURIComponent(style) })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d.outcome === "upgrade") { finish(kT("Burned-in captions come with Premium, or as an add-on."), "error"); window.location.assign("/account/billing?upgrade_for=video"); return; }
        if (d.outcome === "locked") { finish(kT("Unlock this order first."), "error"); return; }
        if (d.outcome === "error") { finish(d.message || kT("The video could not be made."), "error"); return; }
        follow(style);                                           // started, already rendering or already ready: follow it to the end
      })
      .catch(function () { finish(kT("Something went wrong. Please try again."), "error"); });
  }

  if (dialog) {
    [].forEach.call(dialog.querySelectorAll('input[name="tx-fmt"]'), function (r) { r.addEventListener("change", syncDialog); });
    dialog.addEventListener("click", function (e) {                                  // before the transcript download sees the click
      var button = e.target.closest ? e.target.closest("#tx-dl-go") : null;
      if (!button || !videoSelected()) return;
      e.stopPropagation(); e.preventDefault();
      if (!busy) make();
    }, true);
  }
})();
