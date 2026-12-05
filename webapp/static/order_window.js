/* The order window: starting an order fills the screen so a person can focus on it (the way the leading services do it). The form is on one side and
   a picture of what they are doing is on the other; closing it (the cross, Esc, a click outside, or the browser's Back button) takes them
   back to where they were. The order form itself is the page's own (client_wizard.js drives it); this file only opens, closes and
   frames it:
   - which of the four ways in is shown (upload, YouTube, record, cloud link) comes from ?source= or from the link that was clicked
   - from step 2 on the picture goes away and the form gets the whole width, because choosing a service and reviewing need the room
   - while a recording is running the window steps aside (the small recorder bar is in front) and comes back when it stops
   - closing asks first when there is something to lose, and not at all while a file is uploading or a recording is running
   Without scripts the form stays on the page as an ordinary card. */
(function () {
  "use strict";
  var kT = window.kauliT || function (s, v) { return s; };
  var card = document.getElementById("new-project") || document.getElementById("new-meeting");     // the order form, or the meeting form
  if (!card || !card.querySelector(".ow-panel")) return;
  var isMeeting = card.id === "new-meeting";
  var WINDOW_HASHES = ["#order-form", "#new-project", "#new-meeting"];
  var root = document.documentElement;
  var steps = document.getElementById("wizard-steps");
  var main = card.querySelector(".ow-main");
  var SOURCES = ["upload", "youtube", "record", "cloud"];
  var recording = false;
  var linkFirst = false;          // came for a cloud link: the same window (a device upload works too), with the cursor in the link box
  var openedOnArrival = card.classList.contains("ow-open");       // the page was reached with the window already open (from another page)
  var cameFrom = (function () {
    try {
      var r = new URL(document.referrer);
      return r.origin === location.origin && r.pathname.indexOf("/account") === 0 && r.pathname !== location.pathname ? r.href : "";
    } catch (e) { return ""; }
  })();

  function isOpen() { return card.classList.contains("ow-open"); }
  function sourceFromUrl() {
    var s = new URLSearchParams(location.search).get("source");
    return SOURCES.indexOf(s) >= 0 ? s : null;
  }
  function shown(source) {                                        // a cloud link is pasted in the upload view's link box
    if (source === "cloud") { linkFirst = true; return "upload"; }
    return source;
  }
  function startingSource() {
    if (isMeeting) return "meeting";
    var link = document.getElementById("youtube-url-input");
    return sourceFromUrl() || (link && link.value.trim() ? "youtube" : "upload");   // a re-shown form keeps the way in it was using
  }
  function updateStep() {
    // The order window is one screen (files, delivery, service, review, price), so it is always the wide form without the picture;
    // only the meeting window, which is a short form, keeps the picture beside it.
    var wide = !isMeeting;
    if (card.classList.contains("ow-wide") !== wide && main) main.scrollTop = 0;
    card.classList.toggle("ow-wide", wide);
  }
  function focusFirst() {
    var s = card.getAttribute("data-source");
    if (linkFirst && s === "upload") { linkFirst = false; s = "cloud"; }
    var target = s === "meeting" ? document.getElementById("meeting-url")
      : s === "youtube" ? document.getElementById("youtube-url-input")
      : s === "cloud" ? document.getElementById("youtube-url-input")
      : s === "record" ? document.getElementById("rec-toggle")
      : document.getElementById("dropzone");
    if (target && target.focus) target.focus({ preventScroll: true });
  }
  function open(source) {
    card.setAttribute("data-source", shown(source) || "upload");
    card.classList.add("ow-open");
    root.classList.add("ow-lock");
    updateStep();
    if (main) main.scrollTop = 0;
    setTimeout(focusFirst, 30);
  }
  function hide() {
    card.classList.remove("ow-open", "ow-away", "ow-wide");
    root.classList.remove("ow-lock");
  }
  function busy() {
    var progress = document.getElementById("wizard-upload-progress");
    return recording || !!(progress && !progress.hidden);
  }
  function hasWork() {
    var link = document.getElementById(isMeeting ? "meeting-url" : "youtube-url-input");
    return document.querySelectorAll("#file-queue li").length > 0 || !!(link && link.value.trim());
  }
  function leave() {
    if (history.state && history.state.ow) { history.back(); return; }          // opened from this page: Close and Back are the same thing
    if (openedOnArrival && cameFrom) { location.assign(cameFrom); return; }       // opened by a link from another page: go back to it
    hide();
    try { history.replaceState(null, "", location.pathname); } catch (e) { /* an address we may not change */ }
  }
  function close() {
    if (!isOpen() || busy()) return;
    if (hasWork() && window.kauliConfirm) {
      window.kauliConfirm(kT("Close this window? The files and choices you added here will be lost."), false, leave);
    } else {
      leave();
    }
  }

  // the cross, a click on the dimmed area, and Esc
  document.getElementById("ow-close").addEventListener("click", close);
  card.addEventListener("mousedown", function (e) { if (e.target === card) close(); });
  document.addEventListener("keydown", function (e) {
    if (!isOpen() || card.classList.contains("ow-away")) return;
    if (e.key === "Escape" && !document.querySelector("dialog[open]")) { e.preventDefault(); close(); return; }
    if (e.key !== "Tab") return;                                                // keep Tab inside the window while it is open
    var found = [].slice.call(card.querySelectorAll("a[href], button, input, select, textarea, [tabindex]"))
      .filter(function (el) { return !el.disabled && el.tabIndex >= 0 && el.offsetParent !== null; });
    if (!found.length) return;
    var first = found[0], last = found[found.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    else if (!card.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
  });

  // links to "#order-form" on this very page (the + New project button, the cards when they point here) open the window instead of scrolling
  document.addEventListener("click", function (e) {
    var a = e.target.closest ? e.target.closest("a[href]") : null;
    if (!a || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || a.hasAttribute("data-full-load")) return;
    var url;
    try { url = new URL(a.getAttribute("href"), location.href); } catch (err) { return; }
    if (url.pathname !== location.pathname || WINDOW_HASHES.indexOf(url.hash) < 0) return;
    e.preventDefault();
    var wanted = url.searchParams.get("source");
    try { history.pushState({ ow: 1 }, "", url.pathname + url.search + url.hash); } catch (err) { /* not allowed here */ }
    open(isMeeting ? "meeting" : (SOURCES.indexOf(wanted) >= 0 ? wanted : "upload"));
  });
  window.addEventListener("popstate", function () {
    if (history.state && history.state.ow) { if (!isOpen()) open(isMeeting ? "meeting" : (sourceFromUrl() || "upload")); }
    else if (isOpen() && !busy()) hide();
  });

  // from step 2 on, the form gets the whole width
  if (steps && window.MutationObserver) {
    new MutationObserver(updateStep).observe(steps, { attributes: true, attributeFilter: ["class"], subtree: true });
  }
  // the recorder (recorder.js) tells the window when to step aside
  document.addEventListener("kauli-rec-leave", function () {       // the recorder is done (a take was made, or it was closed): the form
    if (card.getAttribute("data-source") !== "record") return;
    card.setAttribute("data-source", "upload");
  });
  document.addEventListener("kauli-rec", function (e) {
    recording = !!(e.detail && e.detail.state === "recording");
    card.classList.toggle("ow-away", recording);
    if (!recording && isOpen()) setTimeout(focusFirst, 30);
  });

  // The address ends in #order-form, so the browser scrolls that part of the page into view: inside the window that would push the title
  // out of sight. Put the window back at its top once the page has settled (and after the load, which is when the browser does it).
  function toTop() { if (main) main.scrollTop = 0; }
  if (openedOnArrival) {
    card.setAttribute("data-source", shown(startingSource()));
    updateStep();
    toTop(); window.addEventListener("load", toTop); setTimeout(toTop, 150);
    setTimeout(focusFirst, 120);
  } else {
    card.setAttribute("data-source", shown(startingSource()));
  }
})();
