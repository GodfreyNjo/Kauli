/* After an order is submitted, the progress window stays open and follows the order until it is finished, so the person can watch it.
 *
 *   kauliFollowOrder({ url, wrap, label, fill, stop })   returns true when it took over (false: go to `url` the ordinary way)
 *
 * The order is read every couple of seconds from /account/orders/<id>/progress. While it waits for payment, the payment page opens
 * in this same window, by itself (a pop-up would be blocked, because it would not come from a click); Paystack brings the person back to
 * the order page when they have paid. Nothing here moves money: the payment page does.
 */
(function () {
  "use strict";
  var kT = window.kauliT || function (s, v) { return s; };
  var READY = ["ready", "delivered", "completed"];                // finished, not sent for review or stopped

  window.kauliFollowOrder = function (opts) {
    var match = /^\/account\/orders\/([0-9a-f]+)(?:\/pay)?\/?$/.exec(String(opts.url || "").split("?")[0]);
    if (!match || !window.fetch) return false;
    var id = match[1], orderUrl = "/account/orders/" + id, payUrl = orderUrl + "/pay";
    var wrap = opts.wrap, label = opts.label, fill = opts.fill;
    var win = wrap.querySelector(".wup-window") || wrap;
    var title = wrap.querySelector("#wup-title"), sub = wrap.querySelector(".wup-sub");
    var askedToPay = false, failures = 0, timer = null, list = null, payBox = null;
    if (opts.stop) opts.stop();                                   // the "setting up" steps that were counting on a timer are done

    function finish() { clearTimeout(timer); window.location.replace(orderUrl); }
    function chime() {                                            // Kauli's sound when the result is ready; they clicked Submit, so it may play
      try {
        if (localStorage.getItem("kauli-sound") === "off") return false;
        var a = new Audio("/static/brand/kauli-chime.mp3"); a.volume = 0.6;
        var p = a.play(); if (p && p.catch) p.catch(function () {});
        return true;
      } catch (e) { return false; }
    }
    function setText(el, text) { if (el && el.textContent !== text) el.textContent = text; }

    function paint(steps, pct, heading, line) {
      if (!list) {
        list = document.createElement("ol"); list.id = "wizard-finalize-steps"; list.className = "wizard-steps";
        win.appendChild(list);
      }
      list.textContent = "";
      steps.forEach(function (s) {
        var li = document.createElement("li");
        li.className = s.state === "done" ? "is-done" : (s.state === "current" ? "is-current" : "");
        li.textContent = s.label;
        list.appendChild(li);
      });
      wrap.setAttribute("data-phase", "follow");                 // the circle turns from the green upload to the order's own blue one
      fill.classList.remove("indeterminate");
      fill.style.width = pct + "%";
      setText(label, "");
      setText(title, heading); setText(sub, line);
    }

    function goToPayment() {                                      // the payment page replaces this window: no pop-up for a browser to block
      window.location.assign(payUrl);
    }
    function showPayButton() {                                    // only if the jump is slow: the same page, one tap away
      if (payBox) return;
      payBox = document.createElement("div"); payBox.className = "wup-pay";
      var b = document.createElement("button", { type: "button" }); b.type = "button"; b.textContent = kT("Continue to payment");
      b.addEventListener("click", goToPayment);
      payBox.appendChild(b); win.appendChild(payBox);
    }

    function render(state) {
      var priceStep = window.kauliPriceStepLabel ? window.kauliPriceStepLabel() : kT("Calculating cost");   // null: a plan covers it
      if (state.status === "pending_payment" && priceStep === null) priceStep = kT("Calculating cost");      // it is being paid for after all
      var base = [kT("Upload complete"), kT("Checking your audio"), priceStep].filter(function (t) { return t !== null; })
        .map(function (t) { return { label: t, state: "done" }; });
      if (state.status === "pending_payment") {
        paint(base.concat([{ label: kT("Waiting for your payment"), state: "current" }, { label: kT("Starting your order"), state: "" }]), 75,
              kT("One payment, then we start"), kT("Taking you to the payment page now."));
        if (!askedToPay) { askedToPay = true; setTimeout(showPayButton, 4000); goToPayment(); }
        return;
      }
      paint(base.concat(state.steps || []), state.pct || 5, kT("Your file is being set up"), "");     // the same words all the way, with no explanation
    }

    function tick() {
      if (wrap.hidden) return;                                    // they closed the window: the order carries on in the background
      fetch(orderUrl + "/progress", { credentials: "same-origin", cache: "no-store" })
        .then(function (r) { if (!r.ok) throw new Error("status " + r.status); return r.json(); })
        .then(function (state) {
          failures = 0;
          if (state.status !== "pending_payment" && state.status !== "queued" && state.status !== "processing") {
            paint([{ label: kT("Your order is ready"), state: "done" }], 100, kT("Done"), kT("Opening your order."));
            setTimeout(finish, READY.indexOf(state.status) >= 0 && chime() ? 1900 : 600);   // let the chime finish first
            return;
          }
          render(state);
          timer = setTimeout(tick, state.status === "pending_payment" ? 2500 : 2000);
        })
        .catch(function () {
          failures += 1;
          if (failures >= 4) { finish(); return; }                // cannot read it: the order page itself shows where it is
          timer = setTimeout(tick, 3000);
        });
    }

    tick();
    return true;
  };
})();
