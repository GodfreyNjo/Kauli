/* Kauli's animated logo (_logo_motion.html): plays once when it comes into view; the sound button plays it again with the
 * sonic logo, both starting together so the disc lands on the first note and the bars rise with the five ticks.
 * People who ask for less motion see the still logo; the sound button then plays the sound alone.
 */
(function () {
  "use strict";
  if (window.kauliLogoMotion) return;
  window.kauliLogoMotion = true;
  var still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function play(box) {
    if (still) return;
    box.classList.remove("is-playing");
    void box.offsetWidth;                                         // restart the animation from the top
    box.classList.add("is-playing");
  }

  function setUp(box) {
    if (box.hasAttribute("data-lm-on")) return;
    box.setAttribute("data-lm-on", "");
    if (!still) box.classList.add("is-waiting");                  // hidden until it plays, so it does not flash in whole first
    var seen = function () { box.classList.remove("is-waiting"); play(box); };
    if ("IntersectionObserver" in window && !still) {
      var io = new IntersectionObserver(function (entries) {
        if (entries.some(function (e) { return e.isIntersecting; })) { io.disconnect(); seen(); }
      }, { threshold: 0.4 });
      io.observe(box);
    } else {
      seen();
    }
    var btn = box.querySelector("[data-lm-sound]");
    if (btn) btn.addEventListener("click", function () {
      var a = new Audio("/static/brand/kauli-sonic-logo.mp3");
      var p = a.play();
      if (p && p.catch) p.catch(function () {});
      play(box);
    });
  }

  function all() { [].forEach.call(document.querySelectorAll("[data-lm]"), setUp); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", all); else all();
})();
