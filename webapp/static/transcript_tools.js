/* Transcript toolbar: share, download, find and replace, display toggles, shortcuts. Server rules (what can be downloaded or
   shared) are enforced by the routes; this only drives the dialogs. */
(function () {
  "use strict";
  var bar = document.getElementById("tx-tools");
  if (!bar) return;
  var orderId = bar.dataset.orderId;
  var table = document.getElementById("order-transcript-table");
  var $ = function (id) { return document.getElementById(id); };
  var store = {
    get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private window */ } }
  };

  // ---- dialogs
  [].forEach.call(document.querySelectorAll("[data-open]"), function (btn) {
    btn.addEventListener("click", function () {
      var target = $(btn.dataset.open);
      if (!target) return;
      var more = btn.closest("details"); if (more) more.open = false;
      if (target.tagName === "DIALOG") {
        if (!target.open) target.showModal();
        if (target.id === "tx-share-dialog") startShare();
        if (target.id === "tx-download-dialog") renderPreview();
      } else { openFind(); }
    });
  });
  [].forEach.call(document.querySelectorAll("dialog.tx-dialog"), function (d) {
    d.addEventListener("click", function (e) { if (e.target === d) d.close(); });     // click on the backdrop
  });

  // ---- display toggles
  function applyDisplay() {
    if (!table) return;
    table.classList.toggle("tx-hide-time", $("tx-hide-time").checked);
    table.classList.toggle("tx-hide-speaker", $("tx-hide-speaker").checked);
  }
  ["tx-hide-time", "tx-hide-speaker"].forEach(function (id) {
    var el = $(id);
    el.checked = store.get(id) === "1";
    el.addEventListener("change", function () { store.set(id, el.checked ? "1" : "0"); applyDisplay(); });
  });
  applyDisplay();
  var auto = $("tx-autoscroll");
  if (store.get("tx-autoscroll") === "0") auto.checked = false;
  auto.addEventListener("change", function () {
    store.set("tx-autoscroll", auto.checked ? "1" : "0");
    window.txAutoScroll = auto.checked;
  });
  window.txAutoScroll = auto.checked;

  // ---- undo / redo (only present on editable transcripts)
  var undo = $("tx-undo"), redo = $("tx-redo");
  function whenEditing(fn) { return function () { if (window.txStartEditing) window.txStartEditing(); fn(); }; }
  if (undo) undo.addEventListener("click", whenEditing(function () { document.execCommand("undo"); }));
  if (redo) redo.addEventListener("click", whenEditing(function () { document.execCommand("redo"); }));

  // ---- download
  function radio(name) { var r = document.querySelector('input[name="' + name + '"]:checked'); return r ? r.value : ""; }
  function syncDownloadOptions() {
    var fmt = radio("tx-fmt");
    var bare = fmt === "srt" || fmt === "vtt";      // subtitle files have their own layout
    $("tx-split-set").hidden = bare || fmt === "csv" || fmt === "video";
    if ($("tx-cap-set")) $("tx-cap-set").hidden = !bare;
    $("tx-opt-time").disabled = $("tx-opt-speaker").disabled = bare;
    if ($("tx-extra-set")) $("tx-extra-set").hidden = bare;            // captions carry neither
  }
  [].forEach.call(document.querySelectorAll('input[name="tx-fmt"]'), function (r) { r.addEventListener("change", syncDownloadOptions); });

  // ---- the person's own download choices, kept in this browser until they clear its data: the format, how the text
  // is split, timestamps, speaker labels and which language. Restored on every order, where that order offers them.
  // The "original file" switch is deliberately not kept: it can be a very large download on a phone.
  var CHOICES_KEY = "kauli_download_choices";
  function pick(name, value) {
    var r = value ? document.querySelector('input[name="' + name + '"][value="' + value + '"]') : null;
    if (r && !r.disabled) r.checked = true;
    return r;
  }
  function restoreChoices() {
    var c = null;
    try { c = JSON.parse(localStorage.getItem(CHOICES_KEY) || "null"); } catch (e) { c = null; }
    if (!c || typeof c !== "object") return;
    var f = pick("tx-fmt", c.fmt), extra = $("dl-more-formats");
    if (f && f.checked && extra && extra.contains(f)) {             // a format under "More": show it open
      extra.hidden = false;
      if ($("dl-more")) $("dl-more").setAttribute("aria-expanded", "true");
    }
    pick("tx-split", c.split);
    pick("tx-side", c.side);
    pick("tx-lines", c.lines);
    pick("tx-chars", c.chars);
    if (typeof c.time === "boolean" && $("tx-opt-time")) $("tx-opt-time").checked = c.time;
    if (typeof c.speaker === "boolean" && $("tx-opt-speaker")) $("tx-opt-speaker").checked = c.speaker;
  }
  function saveChoices() {
    var c = {fmt: radio("tx-fmt"), split: radio("tx-split"), side: radio("tx-side"), lines: radio("tx-lines"), chars: radio("tx-chars"),
             time: $("tx-opt-time") ? $("tx-opt-time").checked : true,
             speaker: $("tx-opt-speaker") ? $("tx-opt-speaker").checked : true};
    try { localStorage.setItem(CHOICES_KEY, JSON.stringify(c)); } catch (e) { /* private window: just not remembered */ }
  }
  if ($("tx-download-dialog")) restoreChoices();
  syncDownloadOptions();

  // ---- the preview beside the download options: the first lines of this transcript, laid out the way the options say
  var preview = $("dl-preview");
  function clock(ms, sep) {
    var s = Math.floor(ms / 1000), p = function (n, w) { return String(n).padStart(w || 2, "0"); };
    return p(Math.floor(s / 3600)) + ":" + p(Math.floor(s / 60) % 60) + ":" + p(s % 60) + (sep ? sep + p(ms % 1000, 3) : "");
  }
  function previewLines() {
    var side = radio("tx-side") === "target" ? "target" : "source";
    return [].slice.call(document.querySelectorAll("#order-transcript-table tr[data-start-ms]:not(.tx-blurred)"), 0, 5).map(function (tr) {
      var cell = tr.querySelector('td[data-edit="' + side + '"]') || tr.querySelector("td[data-edit]");
      var who = tr.querySelector(".meta-pill");
      return { start: Number(tr.dataset.startMs), end: Number(tr.dataset.endMs), who: who ? who.textContent.trim() : "",
               text: cell ? cell.textContent.replace(/\s+/g, " ").trim() : "" };
    }).filter(function (l) { return l.text; });
  }
  function renderPreview() {
    if (!preview) return;
    var fmt = radio("tx-fmt"), split = radio("tx-split") || "line", lines = previewLines();
    var time = $("tx-opt-time").checked, who = $("tx-opt-speaker").checked;
    preview.textContent = "";
    preview.classList.toggle("is-single", split === "single");
    var brand = document.createElement("p"); brand.className = "dl-brand"; brand.textContent = "Kauli"; preview.appendChild(brand);
    if (!lines.length) {                                              // nothing to show yet: the shape of the page
      for (var n = 0; n < 3; n++) {
        var ph = document.createElement("div"); ph.className = "dl-line"; ph.innerHTML = "<time>00:00:0" + (n * 3) + "</time>";
        var bars = document.createElement("div"); bars.className = "dl-bars";
        [70, 120, 90, 150, 80, 110].forEach(function (w) { var b = document.createElement("i"); b.style.width = w + "px"; bars.appendChild(b); });
        ph.appendChild(bars); preview.appendChild(ph);
      }
      return;
    }
    function line(head, label, text, mono) {
      var d = document.createElement("div"); d.className = "dl-line";
      if (mono) d.style.fontFamily = "ui-monospace, Menlo, Consolas, monospace";
      if (head) { var t = document.createElement("time"); t.textContent = head; d.appendChild(t); }
      if (label) { var b = document.createElement("b"); b.textContent = label; d.appendChild(b); }
      d.appendChild(document.createTextNode(text)); preview.appendChild(d);
    }
    if (fmt === "srt" || fmt === "vtt") { captionPreview(fmt, lines, line); return; }
    if (fmt === "csv") { lines.forEach(function (l) { line("", "", [clock(l.start), clock(l.end), l.who, '"' + l.text.replace(/"/g, '""') + '"'].join(","), true); }); return; }
    if (fmt === "video") { lines.slice(0, 3).forEach(function (l) { line("", "", l.text); }); return; }
    if (split === "single") { line(time ? clock(lines[0].start) : "", "", lines.map(function (l) { return l.text; }).join(" ")); return; }
    var last = null;
    lines.forEach(function (l) {
      var same = split === "speaker" && l.who && l.who === last;
      last = l.who;
      line(time && !same ? clock(l.start) : "", who && l.who && !same ? l.who + ":" : "", l.text);
    });
  }
  // the first captions as the file will have them: one or two lines of the chosen length per caption
  function captionPreview(fmt, lines, line) {
    var rows = Number(radio("tx-lines") || 2), width = Number(radio("tx-chars") || 42), sep = fmt === "vtt" ? "." : ",", n = 0;
    if (fmt === "vtt") line("", "", "WEBVTT", true);
    lines.forEach(function (l) {
      var wrapped = [], cur = "";
      l.text.split(" ").forEach(function (w) {
        if (cur && (cur + " " + w).length > width) { wrapped.push(cur); cur = w; } else { cur = cur ? cur + " " + w : w; }
      });
      if (cur) wrapped.push(cur);
      var span = Math.max(l.end - l.start, 0), total = l.text.length || 1, at = 0;
      for (var i = 0; i < wrapped.length && n < 5; i += rows) {                 // each caption gets its share of the line's time
        var part = wrapped.slice(i, i + rows), from = l.start + Math.round(span * at / total);
        at += part.join(" ").length + 1;
        n += 1;
        line(clock(from, sep) + " --> " + clock(l.start + Math.round(span * Math.min(at, total) / total), sep), "",
             (fmt === "srt" ? n + "  " : "") + part.join("\n"));
      }
    });
  }
  var more = $("dl-more");
  if (more) more.addEventListener("click", function () {
    var open = more.getAttribute("aria-expanded") !== "true";
    more.setAttribute("aria-expanded", open ? "true" : "false"); $("dl-more-formats").hidden = !open;
  });
  var dlDialog = $("tx-download-dialog");
  if (dlDialog) dlDialog.addEventListener("change", function (e) {
    syncDownloadOptions(); renderPreview();
    if (e.target && e.target.id !== "tx-opt-media") saveChoices();
  });
  renderPreview();

  function exportUrl(fmt) {
    var q = ["format=" + encodeURIComponent(fmt === "clip" ? "txt" : fmt),
             "side=" + encodeURIComponent(radio("tx-side") || "source"),
             "split=" + encodeURIComponent(radio("tx-split") || "line"),
             "timestamps=" + ($("tx-opt-time").checked ? "1" : "0"),
             "speakers=" + ($("tx-opt-speaker").checked ? "1" : "0"),
             "lines=" + encodeURIComponent(radio("tx-lines") || "2"),
             "chars=" + encodeURIComponent(radio("tx-chars") || "42")];
    return "/account/orders/" + orderId + "/export?" + q.join("&");
  }
  function say(el, text, kind) {
    el.textContent = text || "";
    el.classList.toggle("is-success", !!text && kind === "success");                 // green when it worked, red when it did not
    el.classList.toggle("is-error", !!text && kind === "error");
    el.classList.toggle("is-busy", !!text && kind === "busy");                       // a throbber beside the words while it works
    if (text && window.kpToast && kind && kind !== "busy") window.kpToast(text, kind);   // the result of an action is also shown as a clear, coloured message
  }
  $("tx-dl-go").addEventListener("click", function () {
    var fmt = radio("tx-fmt"), msg = $("tx-dl-msg"), go = $("tx-dl-go");
    go.disabled = true; say(msg, "Preparing...", "busy");
    fetch(exportUrl(fmt), { credentials: "same-origin" }).then(function (r) {
      if (!r.ok) return r.json().then(function (d) { throw new Error(d.error || "Could not prepare that file."); });
      if (fmt === "clip") {
        return r.text().then(function (text) {
          return navigator.clipboard.writeText(text).then(function () { say(msg, "Copied to the clipboard.", "success"); });
        });
      }
      var name = ((r.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/) || [])[1] || "transcript";
      return r.blob().then(function (blob) {
        var a = document.createElement("a");
        a.href = URL.createObjectURL(blob); a.download = name;
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000);
        if ($("tx-opt-media") && $("tx-opt-media").checked) {
          var m = document.createElement("a");
          m.href = "/account/orders/" + orderId + "/download/source"; m.download = "";
          document.body.appendChild(m); m.click(); m.remove();
        }
        say(msg, "Downloaded " + name, "success");
      });
    }).catch(function (e) { say(msg, e.message || "Could not download. Check your connection.", "error"); })
      .then(function () { go.disabled = false; });
  });

  // ---- share
  function post(action, extra) {
    var body = { action: action }; for (var k in (extra || {})) body[k] = extra[k];
    return fetch("/account/orders/" + orderId + "/share", { method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.error || "Something went wrong."); return d; }); });
  }
  function startShare() {
    var msg = $("tx-share-msg"); say(msg, "");
    post("create").then(function (d) {
      $("tx-share-url").value = d.url; $("tx-share-wa").href = d.whatsapp;
    }).catch(function (e) { $("tx-share-url").value = ""; say(msg, e.message, "error"); });
  }
  $("tx-share-copy").addEventListener("click", function () {
    var u = $("tx-share-url").value; if (!u) return;
    (navigator.clipboard ? navigator.clipboard.writeText(u) : Promise.reject()).then(function () { say($("tx-share-msg"), "Link copied.", "success"); })
      .catch(function () { $("tx-share-url").select(); say($("tx-share-msg"), "Press Ctrl+C to copy.", "warning"); });
  });
  $("tx-share-send").addEventListener("click", function () {
    var to = $("tx-share-email").value.trim(), msg = $("tx-share-msg");
    if (!to) { say(msg, "Enter an email address.", "warning"); return; }
    say(msg, "Sending...", "busy");
    post("email", { to: to }).then(function () { say(msg, "Sent to " + to + ".", "success"); $("tx-share-email").value = ""; })
      .catch(function (e) { say(msg, e.message, "error"); });
  });
  $("tx-share-stop").addEventListener("click", function () {
    post("revoke").then(function () { $("tx-share-url").value = "Sharing is off."; $("tx-share-wa").removeAttribute("href"); say($("tx-share-msg"), "The link no longer works.", "info"); })
      .catch(function (e) { say($("tx-share-msg"), e.message, "error"); });
  });

  // ---- find and replace
  var panel = $("tx-find-panel"), q = $("tx-find-q"), rep = $("tx-find-r"), count = $("tx-find-count");
  var hits = [], cur = -1;
  function cells() { return [].slice.call(document.querySelectorAll("#order-transcript-table td[lang]")); }
  function clearMarks() { if (window.CSS && CSS.highlights) { CSS.highlights.delete("tx-hit"); CSS.highlights.delete("tx-hit-current"); } }
  function scan() {
    clearMarks(); hits = []; cur = -1;
    var needle = q.value;
    if (needle) {
      var lower = needle.toLowerCase();
      cells().forEach(function (c) {
        var node = c.firstChild; if (!node || node.nodeType !== 3) return;
        var text = node.data.toLowerCase(), i = 0;
        while ((i = text.indexOf(lower, i)) !== -1) {
          var r = document.createRange(); r.setStart(node, i); r.setEnd(node, i + needle.length);
          hits.push({ range: r, cell: c }); i += needle.length;
        }
      });
    }
    if (window.CSS && CSS.highlights && window.Highlight) CSS.highlights.set("tx-hit", new Highlight(hits.map(function (h) { return h.range; })));
    count.textContent = needle ? (hits.length ? hits.length + " found" : "No matches") : "";
    if (hits.length) go(0);
  }
  function go(i) {
    if (!hits.length) return;
    cur = (i + hits.length) % hits.length;
    var h = hits[cur];
    if (window.CSS && CSS.highlights && window.Highlight) CSS.highlights.set("tx-hit-current", new Highlight(h.range));
    h.cell.scrollIntoView({ block: "center", behavior: "smooth" });
    count.textContent = (cur + 1) + " of " + hits.length;
  }
  function openFind() { panel.hidden = false; q.focus(); q.select(); scan(); }
  function closeFind() { panel.hidden = true; clearMarks(); hits = []; }
  function replaceHits(list) {
    if (!rep || rep.disabled || !list.length) return;
    if (window.txStartEditing) window.txStartEditing();
    var by = new Map();
    list.forEach(function (h) { if (!by.has(h.cell)) by.set(h.cell, 0); by.set(h.cell, by.get(h.cell) + 1); });
    var needle = new RegExp(q.value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi");
    by.forEach(function (n, c) {
      c.textContent = c.textContent.replace(needle, function () { return rep.value; });
      c.dispatchEvent(new Event("input", { bubbles: true }));
    });
    scan();
    count.textContent = list.length + " replaced";
  }
  q.addEventListener("input", scan);
  q.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); go(cur + (e.shiftKey ? -1 : 1)); } });
  $("tx-find-next").addEventListener("click", function () { go(cur + 1); });
  $("tx-find-prev").addEventListener("click", function () { go(cur - 1); });
  $("tx-find-close").addEventListener("click", closeFind);
  var one = $("tx-replace-one"), all = $("tx-replace-all");
  if (one) one.addEventListener("click", function () { if (hits.length) replaceHits([hits[Math.max(cur, 0)]]); });
  if (all) all.addEventListener("click", function () { replaceHits(hits.slice()); });

  // ---- keyboard
  function stepLine(dir) {
    var rows = [].slice.call(document.querySelectorAll("#order-transcript-table tr[data-segment-id]"));
    var active = document.activeElement && document.activeElement.closest ? document.activeElement.closest("tr[data-segment-id]") : null;
    var i = rows.indexOf(active); var next = rows[Math.max(0, Math.min(rows.length - 1, (i < 0 ? 0 : i + dir)))];
    if (!next) return;
    var cell = next.querySelector("td[data-edit]"); if (cell) { cell.focus(); }
    next.scrollIntoView({ block: "center", behavior: "smooth" });
  }
  document.addEventListener("keydown", function (e) {
    var mod = e.ctrlKey || e.metaKey, key = e.key.toLowerCase();
    if (mod && key === "f" && document.body.contains(table)) { e.preventDefault(); openFind(); return; }
    if (mod && key === "s") {
      var save = $("tx-save");
      if (save && !save.disabled) { e.preventDefault(); save.click(); }
      return;
    }
    if (e.altKey && (e.key === "ArrowUp" || e.key === "ArrowDown") && window.txEditing) { e.preventDefault(); stepLine(e.key === "ArrowUp" ? -1 : 1); return; }
    if (e.key === "Escape" && !panel.hidden) closeFind();
  });
})();
