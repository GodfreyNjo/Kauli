/* The look of the captions: chosen under the order's player, drawn live over the video, and the look the "Video with captions" download
 * is made in. The look, its highlight colour and the size it is made for (the place it will be posted) are remembered in this browser.
 * The video itself is made on the server (burned-in with ffmpeg), in the background: this script asks for it, follows its percentage,
 * downloads it when it is ready, and then offers to share it.
 */
(function () {
  "use strict";
  var kT = window.kauliT || function (s, v) { return s; };
  var select = document.getElementById("cc-style"), box = document.getElementById("cc-style-box");
  if (!select || !box) return;
  var overlay = document.getElementById("order-caption-overlay"), desc = document.getElementById("cc-style-desc");
  var dialog = document.getElementById("tx-download-dialog"), orderId = select.dataset.order;
  var KEY = "kauliCaptionStyle", KEY_COLOR = "kauliCaptionColor", KEY_FORMAT = "kauliCaptionFormat";
  var DEFAULT_COLOR = "FFE500", COLOR_LOOKS = ["social", "oneword"];
  var colorRow = document.getElementById("cc-color-row"), custom = document.getElementById("cc-color-custom");
  var swatches = colorRow ? [].slice.call(colorRow.querySelectorAll(".cc-swatch[data-color]")) : [];
  var formatSel = document.getElementById("cc-format");
  var videoOption = dialog ? dialog.querySelector('input[name="tx-fmt"][value="video"]') : null;
  var msg = document.getElementById("tx-dl-msg"), go = document.getElementById("tx-dl-go"), label = document.getElementById("tx-dl-label");
  var shareRow = document.getElementById("tx-share-row"), nativeBtn = document.getElementById("tx-share-native");
  var busy = false, color = DEFAULT_COLOR, ready = null;

  // The words of a caption and when each is spoken, timed the way the burned-in video times them (by the real word times,
  // else by word length), so the preview and the downloaded video agree.
  function wordTimes(cue) {
    var lines = String(cue.t).split("\n").map(function (l) { return l.split(/\s+/).filter(Boolean); });
    var flat = [].concat.apply([], lines), starts = [], ends = [], at = 0;
    if (cue.w && cue.w.length === flat.length) {                     // the real time each word is spoken, from the recogniser
      cue.w.forEach(function (w) { starts.push(w[0] - cue.s); ends.push(w[1] - cue.s); });
    } else if (flat.length) {
      var weights = flat.map(function (w) { return w.length + 1; });
      var sum = weights.reduce(function (a, b) { return a + b; }, 0);
      var totalCs = Math.max(Math.floor((cue.e - cue.s) * 0.85 / 10), flat.length);
      flat.forEach(function (w, i) {
        var ms = Math.max(1, Math.round(totalCs * weights[i] / sum)) * 10;
        starts.push(at); at += ms; ends.push(at);
      });
    }
    return { lines: lines, flat: flat, starts: starts, ends: ends };
  }

  // The Social look: the words are white and only the one being spoken is lit.
  window.kauliWords = function (el, cue, nowMs) {
    var tm = wordTimes(cue), flat = tm.flat;
    if (!flat.length) { el.textContent = cue.t; return; }
    var t = nowMs - cue.s, on = -1;
    for (var i = 0; i < flat.length; i++) { if (t >= tm.starts[i] && t < tm.ends[i]) { on = i; break; } }
    var key = cue.s + ":" + on + ":" + cue.t;
    if (el.dataset.key === key) return;                              // nothing changed since the last look
    el.dataset.key = key;
    el.textContent = "";
    var n = 0;
    tm.lines.forEach(function (words, li) {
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

  // The One word look: a single word on the screen, from when it is spoken until the next one (a little over a second at most).
  // Anything in [square brackets] is one unit and is never split, so [SPEAKING IN TONGUES] shows whole.
  function wordUnits(flat) {
    var units = [], i = 0;
    while (i < flat.length) {
      var j = i;
      if (flat[i].charAt(0) === "[" && flat[i].indexOf("]") < 0) {
        for (var k = i + 1; k < flat.length; k++) { if (flat[k].indexOf("]") >= 0) { j = k; break; } }
      }
      units.push({ first: i, text: flat.slice(i, j + 1).join(" ") });
      i = j + 1;
    }
    return units;
  }

  window.kauliOneWord = function (el, cue, nowMs) {
    var tm = wordTimes(cue), t = nowMs - cue.s, shown = "", units = wordUnits(tm.flat);
    for (var u = 0; u < units.length; u++) {
      var start = tm.starts[units[u].first], next = u + 1 < units.length ? tm.starts[units[u + 1].first] : cue.e - cue.s;
      var sound = units[u].text.charAt(0) === "[";
      if (t >= start && t < Math.min(next, start + (sound ? 3000 : 1200))) {
        shown = sound ? units[u].text.replace(/[.,;:!?…"“”]+$/g, "") : units[u].text.replace(/^[.,;:!?…"“”\-–—]+|[.,;:!?…"“”\-–—]+$/g, "");
        break;
      }
    }
    var key = cue.s + ":" + shown;
    if (el.dataset.key === key) return;
    el.dataset.key = key;
    el.textContent = shown;
  };

  function read(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function remember(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* the choice is only not remembered */ } }
  function chosen() { var o = select.options[select.selectedIndex]; return o ? o.textContent : ""; }
  function usesColor() { return COLOR_LOOKS.indexOf(select.value) >= 0; }
  function format() { return formatSel ? formatSel.value : "original"; }
  // The one name for the look with its size and colour, as the server reads it ("oneword-vertical-FF2D95").
  function variant() {
    var c = usesColor() ? color : DEFAULT_COLOR, f = format();
    return f === "original" && c === DEFAULT_COLOR ? select.value : select.value + "-" + f + "-" + c;
  }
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
  function hideShare() { ready = null; if (shareRow) shareRow.hidden = true; if (nativeBtn) nativeBtn.hidden = true; }

  function syncDialog() {
    if (!dialog) return;
    var video = videoSelected();
    ["tx-side-set", "tx-split-set", "tx-extra-set", "tx-media-set"].forEach(function (id) { var el = document.getElementById(id); if (el) el.hidden = video; });
    if (label) label.textContent = video ? kT("Download video") : kT("Download");
    if (busy) return;
    var f = formatSel && format() !== "original" ? formatSel.options[formatSel.selectedIndex].textContent : "";
    say(video ? kT("Captions in the {style} style, burned into the video.", { style: chosen() }) + (f ? " " + f + "." : "") : "", "");
  }

  function paintColor() {
    swatches.forEach(function (b) { b.setAttribute("aria-checked", String(b.dataset.color === color)); });
    if (custom) custom.value = "#" + color.toLowerCase();
    if (overlay) overlay.style.setProperty("--cc-color", "#" + color);
  }

  function apply() {
    var v = select.value, o = select.options[select.selectedIndex];
    if (overlay) overlay.className = overlay.className.replace(/\s*\bcc-[a-z]+\b/g, "") + " cc-" + v;      // the captions over the player take the look at once
    if (overlay) overlay.dataset.key = "";
    if (desc && o) desc.textContent = o.dataset.desc || "";
    if (colorRow) colorRow.hidden = !usesColor();
    remember(KEY, v);
    paintColor();
    hideShare();
    syncDialog();
  }

  var was = read(KEY);
  if (was && [].some.call(select.options, function (o) { return o.value === was; })) select.value = was;
  var wasColor = read(KEY_COLOR);
  if (wasColor && /^[0-9A-F]{6}$/.test(wasColor)) color = wasColor;
  var wasFormat = read(KEY_FORMAT);
  if (formatSel && wasFormat && [].some.call(formatSel.options, function (o) { return o.value === wasFormat; })) formatSel.value = wasFormat;
  box.hidden = box.hasAttribute("data-audio-only") || !(overlay || videoOption);   // caption looks and video sizes are for video, not audio
  select.addEventListener("change", apply);
  if (formatSel) formatSel.addEventListener("change", function () { remember(KEY_FORMAT, formatSel.value); hideShare(); syncDialog(); });
  swatches.forEach(function (b) {
    b.addEventListener("click", function () { color = b.dataset.color; remember(KEY_COLOR, color); paintColor(); hideShare(); });
  });
  if (custom) custom.addEventListener("input", function () {
    color = custom.value.replace("#", "").toUpperCase(); remember(KEY_COLOR, color); paintColor(); hideShare();
  });
  apply();

  // ---- the video, made in the chosen look and downloaded when it is ready
  function fileUrl(style) { return "/account/orders/" + orderId + "/download/captioned_" + style; }
  function finish(text, kind) {
    busy = false;
    if (go) go.disabled = false;
    say(text, kind);
    if (text && window.kpToast && kind) window.kpToast(text, kind);
  }
  function download(style) {
    var a = document.createElement("a");
    a.href = fileUrl(style); a.download = "";
    document.body.appendChild(a); a.click(); a.remove();
    finish(kT("Your captioned video is downloading."), "success");
    offerShare(style);
  }

  // ---- once it is ready: share it from the phone's own share sheet, or open the site to post it
  function offerShare(style) {
    ready = { style: style, file: null };
    if (shareRow) shareRow.hidden = false;
    if (nativeBtn && navigator.share && navigator.canShare && window.File) {      // the phone's share sheet takes the file itself
      fetch(fileUrl(style), { credentials: "same-origin" }).then(function (r) { return r.blob(); }).then(function (blob) {
        var file = new File([blob], "kauli-captioned-video.mp4", { type: "video/mp4" });
        if (ready && ready.style === style && navigator.canShare({ files: [file] })) { ready.file = file; nativeBtn.hidden = false; }
      }).catch(function () { /* no share sheet: the site buttons still work */ });
    }
  }
  if (nativeBtn) nativeBtn.addEventListener("click", function () {
    if (!ready || !ready.file) return;
    navigator.share({ files: [ready.file], title: kT("My captioned video") }).catch(function () { /* closed without sharing */ });
  });
  if (shareRow) shareRow.addEventListener("click", function (e) {
    var b = e.target.closest ? e.target.closest(".dl-site") : null;
    if (!b || !ready) return;
    window.open(b.dataset.url, "_blank", "noopener");
    say(kT("Your video is saved on this device. Upload it on {site}.", { site: b.dataset.site }), "success");
  });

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
    var style = variant();
    busy = true;
    hideShare();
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
    [].forEach.call(dialog.querySelectorAll('input[name="tx-fmt"]'), function (r) { r.addEventListener("change", function () { hideShare(); syncDialog(); }); });
    dialog.addEventListener("click", function (e) {                                  // before the transcript download sees the click
      var button = e.target.closest ? e.target.closest("#tx-dl-go") : null;
      if (!button || !videoSelected()) return;
      e.stopPropagation(); e.preventDefault();
      if (!busy) make();
    }, true);
  }
})();
