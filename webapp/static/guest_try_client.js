/* The free try for pages that are not the home page (the solution pages): a visitor checks a file or a video link, gets a one-time
 * pass, and only then sends it. This is the same sequence the home page's try box follows (see home_try.js and guest_try.py):
 *
 *   kauliGuest.checkFile(file, choice)   looks at the file's name, size and first bytes with the server: resolves {ok, status, d}
 *   kauliGuest.checkLink(url, choice)    the same for a video link
 *   kauliGuest.send(kind, token, body, hooks)
 *        kind "file" or "link"; body is a FormData (the file and the choice, or just the choice for a link); hooks: start(), progress(percent), sent(), done(data), fail(status, data)
 *   kauliGuest.cancel(token)             quietly: the server removes whatever it received
 *   choice is {source_lang, service, target_lang}; for a plain transcript service is "transcribe" and target_lang is "".
 */
(function () {
  "use strict";
  var MAX_BYTES = 95 * 1024 * 1024;
  var TYPES = /\.(mp3|wav|m4a|flac|mp4|mov|mkv|opus|ogg|oga|aac|amr|3gp|webm)$/i;

  function toBase64(buffer) {
    var bytes = new Uint8Array(buffer), s = "";
    for (var i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
    return btoa(s);
  }
  function post(url, body, token) {
    var headers = { "Content-Type": "application/json" };
    if (token) headers["X-Try-Token"] = token;
    return fetch(url, { method: "POST", credentials: "same-origin", headers: headers, body: JSON.stringify(body) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (d) { return { ok: r.ok, status: r.status, d: d }; }); });
  }

  function problem(f) {
    if (!f) return "";
    if (!TYPES.test(f.name)) return "That file type is not supported. Try an MP3, WAV, M4A, MP4 or MOV file.";
    if (f.size === 0) return "That file is empty. Choose another one.";
    if (f.size > MAX_BYTES) return "That file is over 95 MB. Create a free account to upload larger files.";
    return "";
  }
  function checkFile(f, choice) {
    return f.slice(0, 4096).arrayBuffer().then(function (buf) {
      return post("/try/precheck", Object.assign({ kind: "file", name: f.name, size: f.size, head: toBase64(buf) }, choice));
    });
  }
  function checkLink(url, choice) { return post("/try/precheck", Object.assign({ kind: "link", url: url }, choice)); }

  function send(kind, token, body, hooks) {
    var xhr = new XMLHttpRequest();
    xhr.open("POST", kind === "file" ? "/try/start" : "/try/link");
    xhr.setRequestHeader("X-Try-Token", token);
    if (kind === "file" && xhr.upload) {
      xhr.upload.onloadstart = function () { if (hooks.start) hooks.start(); };
      xhr.upload.onprogress = function (e) { if (e.lengthComputable && hooks.progress) hooks.progress(Math.round(100 * e.loaded / e.total)); };
      xhr.upload.onload = function () { if (hooks.sent) hooks.sent(); };
    }
    xhr.onload = function () {
      var d = {}; try { d = JSON.parse(xhr.responseText); } catch (e) {}
      if (d.cancelled) return;
      if (xhr.status === 200 && d.redirect) { if (hooks.done) hooks.done(d); return; }
      if (hooks.fail) hooks.fail(xhr.status, d);
    };
    xhr.onerror = xhr.ontimeout = function () { if (hooks.fail) hooks.fail(0, { error: "The upload was interrupted. Check your connection and try again." }); };
    xhr.send(body);
    return xhr;
  }
  function cancel(token) {
    if (!token) return;
    try { fetch("/try/cancel", { method: "POST", credentials: "same-origin", keepalive: true, headers: { "Content-Type": "application/json", "X-Try-Token": token }, body: "{}" }); } catch (e) {}
  }

  window.kauliGuest = { MAX_BYTES: MAX_BYTES, problem: problem, checkFile: checkFile, checkLink: checkLink, send: send, cancel: cancel };
})();
