// The free try-it box on the home page (marketing.html, #try-card).
// A visitor picks what they need (transcribe, translate, subtitles, dub), then drops a file or pastes a video link.
// Nothing is sent until it has been checked: the browser looks at the type, size and the first bytes of the file, and
// the server checks the same (plus whether today's free tries are left) and hands back a one-time pass. Only a request
// that carries that pass is accepted. The visitor can cancel at any moment; the box goes quietly back to the start and
// the server removes everything it received. When something goes wrong the box says what happened in one plain
// sentence, so pressing the button again is all it takes.
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var file = $("try-file"); if (!file) return;
  var go = $("try-go"), msg = $("try-msg"), label = $("try-label"), title = $("try-title"), drop = $("try-drop"),
      ringBox = $("try-ring"), prog = $("try-progress"), lang = $("try-lang"), to = $("try-to"),
      toWrap = $("try-to-wrap"), toLabel = $("try-to-label"), form = $("try-form"), dub = $("try-dub"),
      closed = $("try-closed"), stop = $("try-cancel"), stay = $("try-stay"), tabs = document.querySelectorAll(".hz-tabs button"),
      yt = $("yt-go"), ytInput = $("yt-link"), ytMsg = $("yt-msg");
  var MAX_BYTES = 95 * 1024 * 1024;          // a little under what the network in front of the site allows
  var TYPES = /\.(mp3|wav|m4a|flac|mp4|mov|mkv|opus|ogg|oga|aac|amr|3gp|webm)$/i;
  var svc = "transcribe", working = false, pass = null, xhr = null, passFor = "", refused = "";
  function keyOf(f) { return f.name + ":" + f.size + ":" + f.lastModified; }
  var IDLE = label.innerHTML, CHOOSE = title.textContent;

  function track(name, data) { if (window.kauliTrack) kauliTrack(name, data); }
  function el(node, text, kind) { node.className = "hz-msg" + (kind ? " is-" + kind : ""); node.textContent = text || ""; }
  function say(node, text, link) {
    el(node, text + " ", "error");
    if (link) { var a = document.createElement("a"); a.href = link; a.textContent = "Create a free account"; node.appendChild(a); }
  }

  // ------------------------------------------------------------------------------------------- what is chosen
  function size(bytes) { return bytes >= 1048576 ? (bytes / 1048576).toFixed(1).replace(/\.0$/, "") + " MB" : Math.max(1, Math.round(bytes / 1024)) + " KB"; }

  function problem(f) {
    if (!f) return "";
    if (!TYPES.test(f.name)) return "That file type is not supported. Try an MP3, WAV, M4A, MP4 or MOV file.";
    if (f.size === 0) return "That file is empty. Choose another one.";
    if (f.size > MAX_BYTES) return "That file is over 95 MB. Create a free account to upload larger files.";
    return "";
  }
  function ready() {
    var f = file.files[0];
    if (!f || problem(f) || working || refused === keyOf(f)) return false;
    return !(svc === "translate" && (!to.value || to.value === lang.value));
  }
  function refresh() { go.disabled = !ready(); if (yt) yt.disabled = working; }

  function pickTarget() {
    if (svc === "subtitles" || (to.value && to.value !== lang.value)) return;
    to.value = lang.value === "en" ? "sw" : "en";
  }
  function setService(next, byUser) {
    svc = next; el(msg, ""); el(ytMsg, "");
    tabs.forEach(function (b) { var on = b.dataset.svc === next; b.classList.toggle("is-on", on); b.setAttribute("aria-pressed", on); });
    var isDub = next === "dub";
    form.hidden = isDub || !closed.hidden; dub.hidden = !isDub || !closed.hidden;
    toWrap.hidden = !(next === "translate" || next === "subtitles");
    toLabel.textContent = next === "subtitles" ? "Subtitle language" : "Translate to";
    var same = to.querySelector('option[value=""]');
    if (next === "subtitles" && !same) { to.insertBefore(new Option("Same as spoken", ""), to.firstChild); to.value = ""; }
    if (next !== "subtitles" && same) { to.removeChild(same); }
    pass = null; passFor = ""; refused = ""; pickTarget(); refresh();
    if (byUser) track("try_service", { service: next });
  }
  tabs.forEach(function (b) { b.addEventListener("click", function () { setService(b.dataset.svc, true); }); });
  function changed() { pass = null; passFor = ""; refused = ""; el(msg, ""); pickTarget(); refresh(); }
  lang.addEventListener("change", changed);
  to.addEventListener("change", changed);

  // --------------------------------------------------------------------- the checks before anything is sent
  function toBase64(buffer) {
    var bytes = new Uint8Array(buffer), s = "";
    for (var i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
    return btoa(s);
  }
  function post(url, body, token) {
    var headers = { "Content-Type": "application/json" }; if (token) headers["X-Try-Token"] = token;
    return fetch(url, { method: "POST", credentials: "same-origin", headers: headers, body: JSON.stringify(body) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (d) { return { ok: r.ok, status: r.status, d: d }; }); });
  }
  function choice() { return { source_lang: lang.value, service: svc, target_lang: svc === "transcribe" ? "" : to.value }; }
  // Asks the server to check the file (name, size and its first bytes) or the link. Resolves to a pass, or says why not.
  function checkFile(f) {
    return f.slice(0, 4096).arrayBuffer().then(function (buf) {
      return post("/try/precheck", Object.assign({ kind: "file", name: f.name, size: f.size, head: toBase64(buf) }, choice()));
    });
  }
  function ensurePass(node) {
    var f = file.files[0], key = keyOf(f);
    if (pass && passFor === key) return Promise.resolve(true);
    pass = null;
    return checkFile(f).then(function (r) {
      if (r.ok && r.d.token) { pass = r.d.token; passFor = key; refused = ""; return true; }
      if (r.status >= 400 && r.status < 500 && r.status !== 429) refused = key;          // the server said this file cannot be used
      say(node, (r.d && r.d.error) || "We could not check that file. Please try again.", r.d && r.d.signup);
      return false;
    }).catch(function () { say(node, "We could not reach Kauli. Check your connection and try again."); return false; });
  }

  // ----------------------------------------------------------------------------------------------- choosing a file
  ["dragover", "dragenter"].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add("is-over"); }); });
  ["dragleave", "drop"].forEach(function (ev) { drop.addEventListener(ev, function () { drop.classList.remove("is-over"); }); });
  drop.addEventListener("drop", function (e) {
    e.preventDefault();
    if (e.dataTransfer && e.dataTransfer.files.length) { try { file.files = e.dataTransfer.files; } catch (x) {} file.dispatchEvent(new Event("change")); }
  });
  drop.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); file.click(); } });

  function resetFile() {
    try { file.value = ""; } catch (e) {}
    pass = null; passFor = ""; refused = ""; drop.classList.remove("has-file"); title.textContent = CHOOSE; label.innerHTML = IDLE;
  }
  file.addEventListener("change", function () {
    var f = file.files[0]; el(msg, "");
    drop.classList.toggle("has-file", !!f);
    if (!f) { resetFile(); refresh(); return; }
    var why = problem(f);
    title.textContent = f.name; label.textContent = size(f.size);
    if (why) { say(msg, why, f.size > MAX_BYTES ? "/login?mode=signup" : ""); refresh(); return; }
    label.textContent = size(f.size) + " · checking...";
    refresh();
    ensurePass(msg).then(function (ok) {
      if (file.files[0] !== f) return;
      label.textContent = size(f.size) + (ok ? " · ready" : "");
      if (ok) { track("upload_start", { source: "file", where: "home", service: svc }); go.focus(); }
      refresh();
    });
  });

  // ----------------------------------------------------------------------------------------------------- sending
  var ring = null;
  function R() { return ring || (ring = window.kpRing.mount(ringBox)); }
  function busy(on, text) {
    working = on; stay.hidden = !on; prog.hidden = !on;
    if (on) { R().spin(); el(msg, ""); msg.innerHTML = text; }         // the checks run: the circle turns in our colours
    refresh();
  }
  // While a try is running, leaving the page loses it: the browser asks first.
  window.addEventListener("beforeunload", function (e) { if (working) { e.preventDefault(); e.returnValue = ""; } });
  function fields() {
    var fd = new FormData();
    fd.append("source_lang", lang.value); fd.append("service", svc); fd.append("target_lang", svc === "transcribe" ? "" : to.value);
    return fd;
  }
  function fail(status, d, node) {
    busy(false); pass = null; passFor = "";
    track("upload_error", { source: "file", where: "home", status: status });
    if (status === 413) return say(node, "That file is too large to send here. Create a free account to upload larger files.", "/login?mode=signup");
    if (d && d.error) return say(node, d.error, d.signup);
    if (status >= 500) return say(node, "We could not finish that just now, and nothing was charged. Please try again in a minute.", "/login?mode=signup");
    say(node, "Something interrupted the upload. Your file is still chosen: press Start free to try again.");
  }
  function done(d) {
    if (d && d.redirect) { working = false; track("upload_complete", { source: "file", where: "home", service: svc }); el(msg, ""); msg.innerHTML = '<span class="kp-throb" aria-hidden="true"></span> Starting...'; window.location.href = d.redirect; return true; }
    return false;
  }
  function send(url, token, fd, node, uploading) {
    xhr = new XMLHttpRequest(); xhr.open("POST", url); xhr.setRequestHeader("X-Try-Token", token);
    busy(true, uploading ? "Uploading..." : "Fetching your video...");
    if (uploading) {
      xhr.upload.onprogress = function (e) { if (e.lengthComputable) { var p = Math.round(100 * e.loaded / e.total); R().fill(p); if (p >= 100) msg.innerHTML = '<span class="kp-throb" aria-hidden="true"></span> Processing your file...'; } };
      xhr.upload.onloadstart = function () { prog.hidden = false; R().fill(0); };      // the checks passed: the circle fills with green as it goes up
    }
    xhr.onload = function () {
      var d = {}; try { d = JSON.parse(xhr.responseText); } catch (e) {}
      if (d.cancelled) return;
      if (xhr.status === 200 && done(d)) return;
      fail(xhr.status, d, node);
    };
    xhr.onerror = xhr.ontimeout = function () { if (!working) return; fail(0, { error: "The upload was interrupted. Check your connection, then press Start free to try again." }, node); };
    xhr.send(fd);
  }

  go.addEventListener("click", function () {
    var f = file.files[0]; if (!f || !ready()) return;
    busy(true, "Checking your file...");
    ensurePass(msg).then(function (ok) {
      if (!ok) { busy(false); return; }
      var fd = fields(); fd.append("audio", f);
      send("/try/start", pass, fd, msg, true);
    });
  });

  // ---------------------------------------------------------------------- cancelling: quietly, and everything goes
  stop.addEventListener("click", function () {
    var token = pass;
    working = false; if (xhr) { try { xhr.abort(); } catch (e) {} xhr = null; }
    if (token) { try { fetch("/try/cancel", { method: "POST", credentials: "same-origin", keepalive: true, headers: { "Content-Type": "application/json", "X-Try-Token": token }, body: "{}" }); } catch (e) {} }
    busy(false); prog.hidden = true; el(msg, ""); el(ytMsg, ""); resetFile(); refresh();
  });

  // ------------------------------------------------------------------------------------ a video link, no account
  function link() {
    var v = (ytInput.value || "").trim(); el(ytMsg, "");
    if (!/^https?:\/\//i.test(v)) { say(ytMsg, "Paste the link of a video, for example https://www.youtube.com/watch?v=..."); return; }
    if (svc === "translate" && (!to.value || to.value === lang.value)) { say(ytMsg, "Choose a different language to translate into."); return; }
    busy(true, "Checking your link...");
    post("/try/precheck", Object.assign({ kind: "link", url: v }, choice())).then(function (r) {
      if (!(r.ok && r.d.token)) { busy(false); say(ytMsg, (r.d && r.d.error) || "We could not check that link.", r.d && r.d.signup); return; }
      pass = r.d.token; track("upload_start", { source: "link", where: "home", service: svc });
      send("/try/link", pass, fields(), ytMsg, false);
    }).catch(function () { busy(false); say(ytMsg, "We could not reach Kauli. Check your connection and try again."); });
  }
  if (yt) { yt.addEventListener("click", link); ytInput.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); link(); } }); }

  // ---------------------------------------------- is today's free allowance left? asked before anyone uploads
  if (window.fetch) {
    fetch("/try/availability", { cache: "no-store", credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (d) {
      if (d && d.open === false) {
        $("try-closed-msg").textContent = d.message || "Create a free account to carry on.";
        closed.hidden = false; form.hidden = true;
      }
    }).catch(function () {});             // if this cannot be asked, assume it is open: the server decides anyway
  }
  setService("transcribe");
})();
