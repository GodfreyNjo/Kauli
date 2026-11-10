/* The monthly-volume slider on the home page pricing: how much a month of audio costs as pay as you go, on Pro and on Premium.
   The numbers come from the page itself (data attributes written from the real prices): the pay-as-you-go rate, the free minutes,
   each plan's price and the Instant AI minutes it includes. Beyond a plan's minutes the same standard per-minute price applies. */
(function () {
  "use strict";
  var box = document.getElementById("pv"), slider = document.getElementById("pv-hours");
  if (!box || !slider) return;
  var d = box.dataset, rate = Number(d.payg), free = Number(d.free);
  var plans = { pro: { price: Number(d.proPrice), min: Number(d.proMin) }, prem: { price: Number(d.premPrice), min: Number(d.premMin) } };
  function money(n) { return "$" + (n >= 100 ? Math.round(n).toLocaleString("en-US") : n.toFixed(2)); }
  function draw() {
    var hours = Number(slider.value), minutes = hours * 60;
    document.getElementById("pv-hours-out").textContent = hours + (hours === 1 ? " hour" : " hours");
    var cost = {
      payg: Math.max(0, minutes - free) * rate,
      pro: plans.pro.price + Math.max(0, minutes - plans.pro.min) * rate,
      prem: plans.prem.price + Math.max(0, minutes - plans.prem.min) * rate
    };
    // a plan is only "lowest" when it really is cheaper than paying per minute; at 0 hours nothing is
    var best = minutes > 0 ? Object.keys(cost).reduce(function (a, b) { return cost[b] < cost[a] ? b : a; }) : "";
    [].forEach.call(box.querySelectorAll(".pv-card"), function (card) {
      var k = card.getAttribute("data-k");
      card.querySelector(".pv-cost").textContent = money(cost[k]) + (k === "payg" ? "" : " / mo");
      card.querySelector(".pv-per").textContent = minutes > 0 ? "about $" + (cost[k] / minutes).toFixed(3) + " a minute" : " ";
      card.classList.toggle("is-best", k === best);
    });
  }
  slider.addEventListener("input", draw);
  draw();
})();
