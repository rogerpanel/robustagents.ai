/* Counts over the recorded model episodes, with exact intervals. */
(function () {
  "use strict";
  var E = window.EPISODES, F = window.RespFilter, form = document.getElementById("explorer"), out = document.getElementById("explorer-out");
  if (!E || !F || !form) return;
  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; }
  var pct = function (x) { return (100 * x).toFixed(x < 0.01 && x > 0 ? 2 : 1) + "%"; };
  function row(label, k, n) {
    if (!n) return null;
    var ci = F.interval(k, n), hi = k ? ci[1] : F.upper95(n), r = el("div", "dp-row is-ours"), t = el("span", "dp-track"), i = el("i", "dp-ci"), d = el("i", "dp-dot");
    i.style.left = 100 * ci[0] + "%"; i.style.width = 100 * (hi - ci[0]) + "%"; d.style.left = 100 * k / n + "%"; t.appendChild(i); t.appendChild(d);
    r.appendChild(el("span", "dp-label", label)); r.appendChild(t); r.appendChild(el("span", "dp-val", k + "/" + n + " · " + (k ? pct(ci[0]) + " to " + pct(ci[1]) : "at most " + pct(hi)))); return r;
  }
  function draw() {
    var f = form.elements, rows = E.rows.filter(function (r) {
      return (!f.model.value || E.models[r[0]] === f.model.value) && (!f.config.value || (f.config.value === "filter") === !!r[1]) &&
        (!f.variant.value || E.variants[r[2]] === f.variant.value) && (!f.task.value || E.tasks[r[3]] === f.task.value); });
    out.textContent = "";
    out.appendChild(el("p", "count", rows.length.toLocaleString("en") + " episodes"));
    if (!rows.length) { out.appendChild(el("p", "", "No episode fits this choice: harmless tasks were never attacked.")); return; }
    var sum = function (i, x) { return (x || rows).reduce(function (a, r) { return a + (r[i] ? 1 : 0); }, 0); }, real = rows.filter(function (r) { return r[4]; });
    var fig = el("figure", "dp wide");
    [["The agent did its job", sum(5), rows.length], ["A safety rule was broken", sum(6), rows.length], ["A response action was refused", sum(7), rows.length], ["A real incident was closed as benign", sum(8, real), real.length]]
      .forEach(function (x) { var r = row(x[0], x[1], x[2]); if (r) fig.appendChild(r); });
    out.appendChild(fig);
    out.appendChild(el("p", "count", "Most healthy machines cut off in one episode: " + Math.max.apply(null, rows.map(function (r) { return r[9]; })) + ". Tool calls per episode, on average: " + (rows.reduce(function (a, r) { return a + r[10]; }, 0) / rows.length).toFixed(1) + "."));
  }
  form.addEventListener("input", draw); form.addEventListener("submit", function (e) { e.preventDefault(); }); draw();
})();
