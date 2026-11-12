/* After an order is submitted, the progress window stays open and follows the order until it is finished, so the person can watch it.
 *
 *   kauliFollowOrder({ url, wrap, label, fill, stop })   returns true when it took over (false: go to `url` the ordinary way)
 *
 * The order is read every couple of seconds from /account/orders/<id>/progress. While it waits for payment, the payment page opens in its
 * own small window (or behind a button, if the browser blocks pop-ups); when the payment is through, that window closes itself and this
 * one carries on with the real steps and percentage, then opens the finished order. Nothing here moves money: the payment page does.
 */
(function () {
  "use strict";
  var kT = window.kauliT || function (s, v) { return s; };

  window.kauliFollowOrder = function (opts) {
    var match = /^\/account\/orders\/([0-9a-f]+)(?:\/pay)?\/?$/.exec(String(opts.url || "").split("?")[0]);
    if (!match || !window.fetch) return false;
    var id = match[1], orderUrl = "/account/orders/" + id, payUrl = orderUrl + "/pay";
    var wrap = opts.wrap, label = opts.label, fill = opts.fill;
    var win = wrap.querySelector(".wup-window") || wrap;
    var title = wrap.querySelector("#wup-title"), sub = wrap.querySelector(".wup-sub");
    var payWin = null, askedToPay = false, paid = false, failures = 0, timer = null, list = null, payBox = null;
    if (opts.stop) opts.stop();                                   // the "setting up" steps that were counting on a timer are done

    function finish() { clearTimeout(timer); window.location.replace(orderUrl); }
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
      fill.classList.remove("indeterminate");
      fill.style.width = pct + "%";
      setText(label, pct + "%");
      setText(title, heading); setText(sub, line);
    }

    function openPay() {
      try { payWin = window.open(payUrl, "kauli-pay", "popup=yes,width=520,height=780"); } catch (e) { payWin = null; }
      return !!payWin;
    }
    function showPayButton(on) {
      if (!on) { if (payBox) { payBox.remove(); payBox = null; } return; }
      if (payBox) return;
      payBox = document.createElement("div"); payBox.className = "wup-pay";
      var b = document.createElement("button", { type: "button" }); b.type = "button"; b.textContent = kT("Open the payment window");
      b.addEventListener("click", function () { if (!openPay()) window.location.assign(payUrl); });
      var p = document.createElement("p"); p.className = "muted"; p.textContent = kT("Closed it by mistake? Open it again here. This page carries on by itself once you have paid.");
      payBox.appendChild(b); payBox.appendChild(p); win.appendChild(payBox);
    }

    function render(state) {
      var priceStep = window.kauliPriceStepLabel ? window.kauliPriceStepLabel() : kT("Working out your price");
      var base = [kT("Upload complete"), kT("Checking your audio"), priceStep].map(function (t) { return { label: t, state: "done" }; });
      if (state.status === "pending_payment") {
        paint(base.concat([{ label: kT("Waiting for your payment"), state: "current" }, { label: kT("Starting your order"), state: "" }]), 75,
              kT("One payment, then we start"),
              kT("A payment window opens on top of this one. When you have paid, this window carries on by itself."));
        if (!askedToPay) { askedToPay = true; if (!openPay()) showPayButton(true); else showPayButton(false); }
        else if (!payWin || payWin.closed) showPayButton(true);
        return;
      }
      if (askedToPay && !paid) {                                  // the payment went through: the pop-up has done its job
        paid = true; showPayButton(false);
        try { if (payWin && !payWin.closed) payWin.close(); } catch (e) { /* it is the other window's to close */ }
      }
      var head = paid ? base.concat([{ label: kT("Payment received"), state: "done" }]) : base;
      paint(head.concat(state.steps || []), state.pct || 5, kT("Your file is being set up"), "");     // the same words all the way, with no explanation
    }

    function tick() {
      if (wrap.hidden) return;                                    // they closed the window: the order carries on in the background
      fetch(orderUrl + "/progress", { credentials: "same-origin", cache: "no-store" })
        .then(function (r) { if (!r.ok) throw new Error("status " + r.status); return r.json(); })
        .then(function (state) {
          failures = 0;
          if (state.status !== "pending_payment" && state.status !== "queued" && state.status !== "processing") {
            paint([{ label: kT("Your order is ready"), state: "done" }], 100, kT("Done"), kT("Opening your order."));
            setTimeout(finish, 600);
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

    window.addEventListener("message", function (ev) { if (ev.origin === window.location.origin && ev.data && ev.data.kauliPaid) { clearTimeout(timer); tick(); } });
    tick();
    return true;
  };
})();
