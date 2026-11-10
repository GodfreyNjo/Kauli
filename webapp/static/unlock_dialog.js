/* "Unlock whole transcript": the bar at the start of the blurred part of a transcript, and the Download button on a locked order, open
   one window to pay for this order (pay as you go) or choose a plan. Closing it: the cross, Esc, or a click outside. The window is a
   native <dialog>, so focus stays inside it while it is open and goes back to the button that opened it. */
(function () {
  "use strict";
  var dialog = document.getElementById("unlock-modal");
  var openers = [].slice.call(document.querySelectorAll("[data-unlock-open]"));
  var last = null;

  openers.forEach(function (button) {
    button.addEventListener("click", function () {
      if (!dialog || typeof dialog.showModal !== "function") { window.location.hash = "#order-files"; return; }   // no window here: go to the files
      last = button;
      dialog.showModal();
    });
  });
  if (!dialog) return;

  dialog.addEventListener("click", function (e) {
    if (e.target === dialog || (e.target.closest && e.target.closest("[data-unlock-close]"))) dialog.close();   // outside the panel, or the cross
  });
  dialog.addEventListener("close", function () { if (last && last.focus) last.focus(); });
})();
