/* Staff: loads the "did they open our emails" card for a customer, on demand. Any element with data-email-activity="<customer id>"
   is filled in; one inside a <details> loads the first time it is opened, the rest load straight away. */
(function () {
  function load(box, refresh) {
    var id = box.getAttribute('data-email-activity');
    if (!id) return;
    box.setAttribute('aria-busy', 'true');
    fetch('/staff/customers/' + encodeURIComponent(id) + '/emails' + (refresh ? '?refresh=1' : ''), { credentials: 'same-origin' })
      .then(function (r) { return r.text(); })
      .then(function (html) { box.innerHTML = html; box.setAttribute('data-loaded', '1'); })
      .catch(function () { box.textContent = 'Could not load the email activity. Check your connection and try again.'; })
      .then(function () { box.removeAttribute('aria-busy'); });
  }
  function init() {
    document.querySelectorAll('[data-email-activity]:not([data-bound])').forEach(function (box) {
      box.setAttribute('data-bound', '1');
      var holder = box.closest('details');
      if (holder && !holder.open) {
        holder.addEventListener('toggle', function () { if (holder.open && !box.getAttribute('data-loaded')) load(box, false); });
      } else {
        load(box, false);
      }
    });
  }
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('.ea-refresh');
    if (!a) return;
    e.preventDefault();
    load(a.closest('[data-email-activity]'), true);
  });
  // The sign-up analysis is loaded into the page after it opens, so look again whenever new content arrives.
  new MutationObserver(function (list) {
    list.forEach(function (m) { if (m.addedNodes.length) init(); });
  }).observe(document.body, { childList: true, subtree: true });
  init();
})();
