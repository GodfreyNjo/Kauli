/* Transcripts on public pages (templates/_transcript.html): search, jump the player to a line, follow along, print.
   Without this script the transcript is still there to read and open. */
(function () {
  "use strict";
  document.querySelectorAll(".tx").forEach(function (box) {
    var details = box.querySelector(".tx-box");
    var items = Array.prototype.slice.call(box.querySelectorAll(".tx-lines li"));
    var media = box.dataset.media ? document.getElementById(box.dataset.media) : null;
    var search = box.querySelector(".tx-search"), found = box.querySelector(".tx-found");

    function clearMarks(li) {
      var words = li.querySelector(".tx-words");
      if (words && words.dataset.plain !== undefined) { words.textContent = words.dataset.plain; }
    }
    function mark(li, query) {
      var words = li.querySelector(".tx-words");
      if (!words) return false;
      if (words.dataset.plain === undefined) words.dataset.plain = words.textContent;
      var text = words.dataset.plain, at = text.toLowerCase().indexOf(query);
      if (at < 0) return false;
      words.textContent = "";
      var last = 0, lower = text.toLowerCase();
      while (at >= 0) {
        words.appendChild(document.createTextNode(text.slice(last, at)));
        var m = document.createElement("mark"); m.textContent = text.slice(at, at + query.length); words.appendChild(m);
        last = at + query.length; at = lower.indexOf(query, last);
      }
      words.appendChild(document.createTextNode(text.slice(last)));
      return true;
    }
    if (search) {
      search.addEventListener("input", function () {
        var q = search.value.trim().toLowerCase(), hits = 0;
        items.forEach(function (li) {
          clearMarks(li);
          var who = (li.querySelector(".tx-who") || {}).textContent || "";
          var match = !q || mark(li, q) || who.toLowerCase().indexOf(q) >= 0;
          li.hidden = !match;
          if (q && match) hits += 1;
        });
        found.textContent = q ? (hits === 1 ? "1 line" : hits + " lines") : "";
      });
    }
    var print = box.querySelector(".tx-print");
    if (print) print.addEventListener("click", function () { details.open = true; window.print(); });
    window.addEventListener("beforeprint", function () { details.open = true; });

    if (!media) return;
    box.addEventListener("click", function (e) {
      var button = e.target.closest(".tx-time");
      if (!button || button.tagName !== "BUTTON") return;
      media.currentTime = +button.closest("li").dataset.t || 0;
      var playing = media.play();
      if (playing && playing.catch) playing.catch(function () { /* the browser wants a click on the player first */ });
    });
    var timed = items.filter(function (li) { return li.dataset.t !== undefined; });
    if (!timed.length) return;
    var current = null, userScrolledAt = 0, list = box.querySelector(".tx-lines");
    list.addEventListener("wheel", function () { userScrolledAt = Date.now(); }, { passive: true });
    list.addEventListener("touchmove", function () { userScrolledAt = Date.now(); }, { passive: true });
    media.addEventListener("timeupdate", function () {
      var now = media.currentTime, next = null;
      for (var i = 0; i < timed.length; i++) { if (+timed[i].dataset.t <= now) next = timed[i]; else break; }
      if (next === current) return;
      if (current) { current.classList.remove("is-now"); current.removeAttribute("aria-current"); }
      current = next;
      if (!current) return;
      current.classList.add("is-now"); current.setAttribute("aria-current", "true");
      var calm = Date.now() - userScrolledAt > 4000;
      var still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      if (details.open && calm) list.scrollTo({ top: current.offsetTop - list.offsetTop - 40, behavior: still ? "auto" : "smooth" });
    });
  });
})();
