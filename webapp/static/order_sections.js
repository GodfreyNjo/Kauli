/* The order window's choices (delivery speed, review options, service, languages, extras) are rows that open one at a time and show what is chosen in one line, so
 * the window stays short at any size and never needs scrolling. This script only keeps each row's one-line answer up to date, and
 * closes the others when one opens (the browser does it too where it supports the `name` on <details>; this is for the rest).
 */
(function () {
  "use strict";
  var rows = [].slice.call(document.querySelectorAll("details.ow-sec, details#extras"));
  if (!rows.length) return;

  function text(el) { return el ? el.textContent.replace(/\s+/g, " ").trim() : ""; }
  function checkedLabel(name) {
    var r = document.querySelector('input[name="' + name + '"]:checked');
    var strong = r && r.closest("label") ? r.closest("label").querySelector("strong") : null;
    if (!strong) return "";
    var first = strong.childNodes[0];
    return text(first && first.nodeType === 3 ? first : strong);         // the name, without a badge such as "Fast"
  }
  function chosen(select) {
    var o = select && select.options[select.selectedIndex];
    return o ? text(o) : "";
  }
  function languages() {
    var from = chosen(document.getElementById("source-lang-select"));
    var to = document.querySelector('select[name="target_lang"]');
    var toText = to && to.value && to.value !== "same" ? chosen(to) : "";
    return toText ? from + " → " + toText : from;
  }
  function put(id, value) {
    var el = document.getElementById(id);
    if (el && el.textContent !== value) el.textContent = value;
  }
  function sync() {
    put("sec-delivery-v", checkedLabel("review_tier"));
    put("sec-service-v", checkedLabel("service_level"));
    put("sec-lang-v", languages());
    var speakers = document.querySelector('input[name="instr_speaker_ids"]');
    put("sec-review-v", checkedLabel("instr_verbatim_level") + (speakers && speakers.checked ? " · " + (window.kauliT ? window.kauliT("Speakers") : "Speakers") : ""));
  }

  rows.forEach(function (row) {
    row.addEventListener("toggle", function () {
      if (!row.open) return;
      rows.forEach(function (other) { if (other !== row && other.open) other.open = false; });
    });
  });
  // picking a delivery speed or a service answers that row: it folds away, so the next row is in plain sight
  document.addEventListener("change", function (e) {
    var row = e.isTrusted && e.target && e.target.type === "radio" ? e.target.closest("#sec-delivery, #sec-service") : null;
    if (row) setTimeout(function () { row.open = false; }, 180);
  });
  ["change", "input", "click"].forEach(function (type) {
    document.addEventListener(type, function () { setTimeout(sync, 0); setTimeout(sync, 250); });
  });
  setInterval(sync, 600);                                                 // choices the page makes for the customer (a language that is Instant AI only)
  sync();
})();
