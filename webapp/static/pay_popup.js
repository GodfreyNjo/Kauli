/* The payment window of the order progress (order_follow.js) is named "kauli-pay". When the payment is through, the order page is what it
   lands on: tell the window that opened it, and close. The progress window also finds out by itself, so this only tidies up. */
(function () {
  "use strict";
  if (window.name !== "kauli-pay" || !/^\/account\/orders\/[0-9a-f]+\/?$/.test(window.location.pathname)) return;
  try { if (window.opener) window.opener.postMessage({ kauliPaid: true }, window.location.origin); } catch (e) { /* nothing to tell */ }
  setTimeout(function () { try { window.close(); } catch (e) { /* the person closes it */ } }, 400);
})();
