/* A circle that shows progress, instead of a percentage and a filling line.
 *
 *   kpRing.mount(container)  puts a ring in the container and returns {spin(), fill(percent), done(), el}
 *     spin()      the checks are running: an arc in Kauli's blue and orange turns round and round
 *     fill(p)     real progress: the circle fills with green as the upload goes (p is 0 to 100); smooth, never backwards
 *     done()      the circle is full and ticked
 *   kpRing.bindUploadWindow()  connects the order window's upload box to a ring (it watches the bar the wizard already moves).
 *   A ring that fills in blue instead (an order being made) has the class kp-ring--blue.
 */
(function () {
  var MARKUP = '<span class="kr-rot"><svg class="kr-svg" viewBox="0 0 100 100" aria-hidden="true" focusable="false">' +
    '<defs><linearGradient id="kr-spin-grad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0878c8"/><stop offset="1" stop-color="#f47a0a"/></linearGradient>' +
    '<linearGradient id="kr-fill-grad" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#35c27a"/><stop offset="1" stop-color="#15935a"/></linearGradient></defs>' +
    '<circle class="kr-track" cx="50" cy="50" r="44"/><circle class="kr-arc" cx="50" cy="50" r="44" pathLength="100"/></svg></span>' +
    '<span class="kr-mid"><svg class="kr-check" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="m6 12.5 4 4 8-9"/></svg></span>';

  function controller(el) {
    var arc = el.querySelector(".kr-arc"), shown = 0;
    function mode(m) { if (el.getAttribute("data-mode") !== m) el.setAttribute("data-mode", m); }
    return {
      el: el,
      spin: function () { mode("spin"); arc.style.strokeDashoffset = ""; },
      fill: function (p) {
        p = Math.max(0, Math.min(100, Number(p) || 0));
        if (p < shown) p = shown;                                   // never backwards
        shown = p; mode("fill"); arc.style.strokeDashoffset = String(100 - p);
        if (p >= 100) mode("done");
      },
      done: function () { shown = 100; mode("done"); arc.style.strokeDashoffset = "0"; },
      reset: function () { shown = 0; mode("spin"); arc.style.strokeDashoffset = ""; }
    };
  }

  function mount(container, extraClass) {
    if (!container) return null;
    var el = document.createElement("div");
    el.className = "kp-ring" + (extraClass ? " " + extraClass : "");
    el.setAttribute("role", "img");
    el.innerHTML = MARKUP;
    container.textContent = "";
    container.appendChild(el);
    var c = controller(el);
    c.spin();
    return c;
  }

  // The order window: the wizard moves #wizard-upload-progress-fill (its width is the upload, "indeterminate" means it is checking or
  // setting up) and the window says data-phase="follow" once the order exists and is being made.
  function bindUploadWindow() {
    var fill = document.getElementById("wizard-upload-progress-fill"), host = document.getElementById("wup-ring"),
        wrap = document.getElementById("wizard-upload-progress");
    if (!fill || !host || !wrap || host.firstChild) return;
    var ring = mount(host), wasFollow = false;
    function sync() {
      var follow = wrap.getAttribute("data-phase") === "follow", width = parseFloat(fill.style.width) || 0;
      if (follow !== wasFollow) { ring.reset(); wasFollow = follow; }        // the green upload circle is done: the order's own circle starts empty
      ring.el.classList.toggle("kp-ring--blue", follow);
      ring.el.setAttribute("aria-label", follow ? "Your order is being made" : (width > 0 ? "Uploading" : "Checking your file"));
      if (follow) ring.fill(width);
      else if (fill.classList.contains("indeterminate") || width <= 0) ring.reset();
      else if (width >= 100) ring.done();
      else ring.fill(width);
    }
    var obs = new MutationObserver(sync);
    obs.observe(fill, { attributes: true, attributeFilter: ["style", "class"] });
    obs.observe(wrap, { attributes: true, attributeFilter: ["data-phase", "hidden"] });
    sync();
  }

  window.kpRing = { mount: mount, bindUploadWindow: bindUploadWindow };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bindUploadWindow);
  else bindUploadWindow();
})();
