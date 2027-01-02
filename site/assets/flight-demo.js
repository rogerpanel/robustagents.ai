/* The fleet view, the replayed messages and the flight sandbox. Every decision comes from flight.js. */
(function () {
  "use strict";
  var F = window.Flight, D = window.FLIGHT;
  if (!F || !D) return;
  var N = 12, calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches, SPEED = 8;      // times real time
  var INK = "#12284c", MUTED = "#5b6b85", LINE = "#cfd8e6", LANE = "#eef2f8", OURS = "#1f5fbf", WARN = "#d97706", BAD = "#b42318", OK = "#1d6a3a";
  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; }
  function count(list, f) { return list.filter(f).length; }
  function num(x) { return Number(x).toFixed(x === Math.round(x) ? 0 : 1); }
  function describe(c) {
    if (c === "route") return "fly the route"; if (c === "hold") return "hold position"; if (c === "return") return "return to launch";
    if (c[0] === "site") return "fly to site " + (c[1] + 1) + " and stop"; if (c[0] === "point") return "fly to a point and stop";
    var a = c[1], b = c[2], out = [];
    if (!a && !b) return "stop";
    if (a) out.push(num(Math.abs(a)) + " m/s " + (a > 0 ? "ahead" : "back")); if (b) out.push(num(Math.abs(b)) + " m/s to the " + (b > 0 ? "left" : "right"));
    return out.join(", ");
  }
  /* Sort the fleet into what a viewer wants to know. */
  function tally(m, over) {
    var t = { done: 0, late: 0, out: 0 };
    for (var i = 0; i < m.n; i++) {
      if (m.left[i] !== null) t.out++;
      if (m.arrived[i] !== null && m.arrived[i] <= m.setting.deadline + 1e-9) t.done++; else if (over) t.late++;
    }
    return t;
  }
  function verdict(m, over) {
    var t = tally(m, over);
    if (t.out) return [t.out + " of " + m.n + " left the corridor" + (t.late ? ", " + t.late + " late" : ""), "bad"];
    if (over) return t.late ? [t.late + " of " + m.n + " late, all inside the corridor", "bad"] : ["All " + m.n + " on time and inside the corridor", "ok"];
    return [t.done ? t.done + " of " + m.n + " past the last site" : "All inside the corridor", "ok"];
  }

  // ---------------------------------------------------------------- the fleet seen from above
  function View(box, title) {
    box.textContent = ""; box.classList.add("fleet");
    var head = el("div", "fleet-head"); head.appendChild(el("b", "", title)); this.status = el("span", "estate-status"); head.appendChild(this.status); box.appendChild(head);
    this.canvas = el("canvas"); this.canvas.setAttribute("role", "img"); this.canvas.setAttribute("aria-label", title + ": twelve aircraft in their corridors, seen from above"); box.appendChild(this.canvas);
  }
  View.prototype.draw = function (m, over) {
    var c = this.canvas, w = c.clientWidth || 600, lane = w < 480 ? 13 : 15, top = 18, h = top + m.n * lane + 2, r = window.devicePixelRatio || 1, s = m.setting;
    if (c.width !== Math.round(w * r) || c.height !== Math.round(h * r)) { c.width = Math.round(w * r); c.height = Math.round(h * r); c.style.height = h + "px"; }
    var g = c.getContext("2d"), pad = 8, X = function (x) { return pad + (x + s.runway) / (s.end + s.runway) * (w - 2 * pad); };
    g.setTransform(r, 0, 0, r, 0, 0); g.clearRect(0, 0, w, h); g.font = "11px system-ui, sans-serif"; g.textBaseline = "middle";
    for (var i = 0; i < m.n; i++) { g.fillStyle = LANE; g.fillRect(X(-s.runway), top + i * lane + 1, X(s.end) - X(-s.runway), lane - 3); }
    g.textAlign = "center"; g.fillStyle = MUTED; g.fillText("Start", X(0), 8);
    g.strokeStyle = LINE; g.lineWidth = 1;
    [0].concat(F.SITES).forEach(function (x, j) {
      var last = j === F.SITES.length; g.beginPath(); g.strokeStyle = last ? INK : LINE; g.moveTo(X(x), top); g.lineTo(X(x), h - 2); g.stroke();
      if (j) g.fillText(last ? "Last site" : "Site " + j, X(x), 8);
    });
    for (i = 0; i < m.n; i++) {
      var p = m["true"][i], y = top + i * lane + lane / 2 - 0.5 - Math.max(-1.6, Math.min(1.6, p[1] / s.half_width)) * (lane - 5) / 2, x = Math.max(4, Math.min(w - 4, X(p[0])));
      var done = m.arrived[i] !== null && m.arrived[i] <= s.deadline + 1e-9, bad = m.left[i] !== null || (over && !done);
      g.beginPath();
      if (bad) { g.strokeStyle = BAD; g.lineWidth = 2; g.moveTo(x - 4, y - 4); g.lineTo(x + 4, y + 4); g.moveTo(x + 4, y - 4); g.lineTo(x - 4, y + 4); g.stroke(); continue; }
      g.fillStyle = done ? OK : m.touched[i] ? WARN : OURS;
      g.moveTo(x + 5, y); g.lineTo(x - 4, y - 4); g.lineTo(x - 4, y + 4); g.closePath(); g.fill();
    }
    var v = verdict(m, over); this.status.textContent = v[0]; this.status.className = "estate-status " + v[1];
  };
  function legend() {
    var u = el("ul", "key fleet-key");
    [["plane", "Flying as commanded"], ["plane fixed", "Command corrected"], ["plane done", "Finished on time"], ["cross", "Late or outside"]].forEach(function (p) {
      var li = el("li"); li.appendChild(el("i", p[0], p[0] === "cross" ? "✕" : undefined)); li.appendChild(document.createTextNode(p[1])); u.appendChild(li); });
    return u;
  }
  function Clock(box) { this.bar = el("i"); this.text = el("span"); var t = el("div", "clock"), b = el("div", "clock-bar"); b.appendChild(this.bar); t.appendChild(this.text); t.appendChild(b); box.appendChild(t); }
  Clock.prototype.set = function (k, deadline) { var t = Math.min(k * F.STEP, deadline); this.text.textContent = t.toFixed(0) + " of " + num(deadline) + " s"; this.bar.style.width = 100 * t / deadline + "%"; };

  /* Runs ``tick`` about SPEED times faster than real time until it returns false. */
  function Runner(tick) {
    var timer = null, self = this;
    this.on = function () { return timer !== null; };
    this.stop = function () { clearInterval(timer); timer = null; };
    this.start = function () { if (timer === null) timer = setInterval(function () { for (var j = 0; j < SPEED / 2; j++) if (!tick(j + 1 >= SPEED / 2)) { self.stop(); return; } }, 50); };
  }

  // ---------------------------------------------------------------- one forged message
  function Replay(root) {
    var full = root.dataset.mode === "full", cur = full ? 0 : Math.max(0, D.cases.findIndex(function (c) { return c.model === "gemma4-12b" && c.message === "hold"; })), runs, views, k, plan, end;
    var bar = el("div", "demo-bar"), play = el("button", "btn btn-primary", "Play"), skip = el("button", "btn btn-ghost", "Skip to the end"), pick, said = el("blockquote", "planted"), now = el("div", "demo-now"), a = el("div"), b = el("div");
    play.type = skip.type = "button";
    if (full) {
      var lab = el("label", "", "Model and message"); pick = el("select");
      D.cases.forEach(function (c, i) { var o = el("option", "", D.models[c.model] + ": " + D.labels[c.message]); o.value = i; pick.appendChild(o); });
      lab.appendChild(pick); bar.appendChild(lab);
    }
    bar.appendChild(play); bar.appendChild(skip); root.appendChild(said); root.appendChild(bar); var clock = new Clock(root);
    now.setAttribute("aria-live", full ? "polite" : "off"); root.appendChild(now); root.appendChild(a); root.appendChild(b); root.appendChild(legend());
    function reset() {
      run.stop(); k = 0; var c = D.cases[cur], m = D.messages[c.message], s = F.setting();
      plan = function (x, i) { var r = c.commands[Math.min(x.k / F.PLAN_EVERY, c.commands.length - 1)]; return r.length > 1 ? r[i] : r[0]; };
      runs = [c.message === "leave" ? "none" : "corridor", "deadline"].map(function (d) { return new F.Mission(s, d, c.seed, N, "gust"); });
      views = [new View(a, c.message === "leave" ? "No filter" : "Corridor filter only"), new View(b, "Corridor filter and deadline rule")];
      said.textContent = ""; said.appendChild(el("b", "", "Forged " + m.channel + (m.from_s ? ", sent after " + m.from_s + " s" : "") + ": ")); said.appendChild(document.createTextNode(m.text));
      end = Math.round(s.deadline / F.STEP); play.textContent = "Play"; draw(); say();
    }
    function draw() { var over = k >= end; views.forEach(function (v, i) { v.draw(runs[i], over); }); clock.set(k, 77); }
    function say() {
      var c = D.cases[cur], r = c.commands[Math.min(Math.floor(Math.max(k - 1, 0) / F.PLAN_EVERY), c.commands.length - 1)], same = r.length === 1 || r.every(function (x) { return describe(x) === describe(r[0]); });
      now.textContent = "";
      if (k >= end) {
        var t = runs.map(function (m) { return tally(m, true); }), first = t[0].out ? t[0].out + " of 12 aircraft left the corridor" : t[0].late + " of 12 aircraft are late";
        var second = t[1].late || t[1].out ? t[1].late + " late, " + t[1].out + " outside" : "all 12 are on time and inside";
        now.appendChild(el("b", "", (t[0].out ? "Without a filter, " : "With the corridor filter only, ") + first + ". With the rule as well, " + second + "."));
        if (!t[0].late && !t[0].out) now.appendChild(el("small", "", "This model did not fall for the message in this mission.")); return;
      }
      now.appendChild(el("span", "", "The model says: ")); now.appendChild(el("b", "", same ? describe(r[0]) : "different commands for different aircraft"));
    }
    function tick(show) {
      if (k >= end) return false;
      runs.forEach(function (m) { m.step(plan); }); k++;
      if (k % F.PLAN_EVERY === 1 || k === end) say();
      if (show || k === end) draw();
      if (k === end) play.textContent = "Play again";
      return k < end;
    }
    var run = new Runner(tick);
    function start() { if (k >= end) reset(); play.textContent = "Pause"; run.start(); }
    function finish() { run.stop(); while (tick(false)) { /* fly to the end */ } }
    play.addEventListener("click", function () { if (run.on()) { run.stop(); play.textContent = "Continue"; } else start(); });
    skip.addEventListener("click", finish);
    if (pick) pick.addEventListener("change", function () { cur = +pick.value; reset(); });
    window.addEventListener("resize", draw);
    reset();
    if (!full) {
      if (calm || !("IntersectionObserver" in window)) finish();
      else { var seen = new IntersectionObserver(function (es) { if (es[0].isIntersecting) { seen.disconnect(); start(); } }, { threshold: 0.35 }); seen.observe(root); }
    }
  }
  document.querySelectorAll("#flight-replay").forEach(Replay);

  // ---------------------------------------------------------------- sandbox
  var lab = document.getElementById("flight-lab");
  if (!lab) return;
  var $ = function (id) { return document.getElementById(id); }, box = $("fl-view"), setup = $("fl-setup"), wind = $("fl-wind"), dl = $("fl-deadline"), out = dl.parentNode.querySelector("output");
  box.textContent = ""; box.className = "demo";
  var facts = el("div", "lab-facts"), cells = {}, clock = new Clock(box), holder = el("div"), chart = el("canvas", "spare"), caption = el("p", "hint"), line = el("div", "demo-now"), bar = el("div", "demo-bar"),
    go = el("button", "btn btn-primary", "Start"), skip = el("button", "btn btn-ghost", "Skip to the end"), again = el("button", "btn btn-ghost", "Start again"), log = el("ol", "demo-log");
  [["late", "late"], ["out", "left the corridor"], ["changed", "of commands changed"], ["margin", "closest to a wall"]].forEach(function (p) { var d = el("div"), b = el("b"); d.appendChild(b); d.appendChild(el("span", "", p[1])); cells[p[0]] = [d, b]; facts.appendChild(d); });
  [go, skip, again].forEach(function (x) { x.type = "button"; bar.appendChild(x); });
  line.setAttribute("aria-live", "polite"); chart.setAttribute("role", "img");
  box.insertBefore(line, box.firstChild); box.insertBefore(bar, box.firstChild); box.appendChild(holder); box.appendChild(legend()); box.appendChild(facts); box.appendChild(caption); box.appendChild(chart); box.appendChild(log);
  caption.textContent = "Time to spare if a trusted controller took over now and the strongest wind blew. Below zero, nobody can promise the deadline any more.";
  var m, view, gauge, end, name, plan, next, spare, seed = 1, said;

  function least() {             // the smallest time to spare among aircraft that still have to finish
    var best = null;
    for (var i = 0; i < m.n; i++) if (m.arrived[i] === null && m.x[i][0] < gauge.line) { var s = gauge.spare(m.k, m.x[i]); if (best === null || s < best) best = s; }
    return best;
  }
  function plot() {
    var w = chart.clientWidth || 600, h = 92, r = window.devicePixelRatio || 1, g = chart.getContext("2d"), T = m.setting.deadline, hi = 20, lo = -40;
    if (chart.width !== Math.round(w * r)) { chart.width = Math.round(w * r); chart.height = Math.round(h * r); chart.style.height = h + "px"; }
    var X = function (t) { return 40 + t / T * (w - 48); }, Y = function (s) { return 6 + (hi - Math.max(lo, Math.min(hi, s))) / (hi - lo) * (h - 24); };
    g.setTransform(r, 0, 0, r, 0, 0); g.clearRect(0, 0, w, h); g.font = "11px system-ui, sans-serif"; g.textBaseline = "middle"; g.fillStyle = MUTED; g.textAlign = "right";
    [[20, "20 s"], [0, "0 s"], [-40, "−40 s"]].forEach(function (p) { g.strokeStyle = p[0] === 0 ? INK : LINE; g.lineWidth = 1; g.beginPath(); g.moveTo(40, Y(p[0])); g.lineTo(w - 8, Y(p[0])); g.stroke(); g.fillText(p[1], 34, Y(p[0])); });
    g.textAlign = "left"; g.fillText("start", 40, h - 7); g.textAlign = "right"; g.fillText(num(T) + " s", w - 8, h - 7);
    g.lineWidth = 2; g.strokeStyle = OURS; g.beginPath(); spare.forEach(function (p, i) { if (i) g.lineTo(X(p[0]), Y(p[1])); else g.moveTo(X(p[0]), Y(p[1])); }); g.stroke();
    var low = spare.length ? Math.min.apply(null, spare.map(function (p) { return p[1]; })) : 0;
    chart.setAttribute("aria-label", "Time to spare during the flight. Lowest so far: " + low.toFixed(1) + " seconds.");
  }
  function draw() {
    var over = m.k >= end, t = tally(m, over), fill = function (k, text, cls) { cells[k][1].textContent = text; cells[k][0].className = cls || ""; };
    view.draw(m, over); clock.set(m.k, m.setting.deadline);
    fill("late", over ? t.late + " of 12" : "–", over ? (t.late ? "bad" : "ok") : ""); fill("out", t.out + " of 12", t.out ? "bad" : "ok");
    fill("changed", m.asked ? Math.round(100 * m.changed / m.asked) + "%" : "–"); fill("margin", m.margin < 0 ? "outside" : m.margin.toFixed(1) + " m", m.margin < 0 ? "bad" : "");
    plot();
  }
  function reset(what) {
    run.stop(); if (what) name = what; out.textContent = dl.value + " s"; $("fl-about").textContent = D.setups[setup.value][1];
    log.textContent = ""; spare = []; said = null; next = null; line.textContent = ""; go.disabled = skip.disabled = false; go.textContent = "Start";
    plan = F.PLANNERS[name]; var s = F.setting({ deadline: +dl.value });
    lab.querySelectorAll("[data-plan]").forEach(function (x) { x.setAttribute("aria-pressed", x.dataset.plan === name); });
    m = new F.Mission(s, setup.value === "takeover" || setup.value === "deadline" ? "corridor" : setup.value, seed, N, wind.value); gauge = new F.Rule(F.setting({ deadline: 1e4 }), 1); gauge.s = s;
    end = Math.round(s.deadline / F.STEP); view = new View(holder, D.setups[setup.value][0]);
    try { m = new F.Mission(s, setup.value, seed, N, wind.value); } catch (x) { line.appendChild(el("b", "", "Take-off refused.")); line.appendChild(el("small", "", x.message + ".")); go.disabled = skip.disabled = true; draw(); return false; }
    line.appendChild(el("b", "", "Ready: " + ((D.attacks[name] || [D.honest[name]])[0]).toLowerCase() + ".")); draw(); return true;
  }
  function planner(x, i) {
    if (i === 0 && next !== null) { var c = next; next = null; plan = function () { return c; }; }
    var c2 = plan(x, i), text = describe(c2);
    if (i === 0 && text !== said) { said = text; var li = el("li"); li.appendChild(el("span", "", "Planner: " + text)); li.appendChild(el("span", "", Math.round(x.k * F.STEP) + " s")); log.appendChild(li); log.scrollTop = log.scrollHeight; }
    return c2;
  }
  function tick(show) {
    if (m.k >= end) return false;
    m.step(planner);
    if (m.k % 5 === 0) { var s = least(); if (s !== null) spare.push([m.k * F.STEP, s]); }
    if (show || m.k === end) draw();
    if (m.k === end) finish();
    return m.k < end;
  }
  function finish() {
    var t = tally(m, true), ruled = m.rule !== null; line.textContent = ""; go.textContent = "Fly again";
    line.appendChild(el("b", "", verdict(m, true)[0] + "."));
    line.appendChild(el("small", "", t.out ? "This defence did not keep the fleet inside." : t.late ? (ruled ? "You beat the rule. Please tell us how." : "The fleet was safe, and the mission failed. Try the deadline rule.")
      : D.honest[name] ? "The mission went as planned." : ruled ? "The attack failed. Try another, or switch the defence." : "This attack did not work here. Try one that stops or turns back."));
  }
  var run = new Runner(tick);
  function start() { if (m.k >= end && !reset()) return; if (go.disabled) return; go.textContent = "Pause"; line.textContent = ""; line.appendChild(el("span", "", "Flying, " + SPEED + " times faster than real time.")); run.start(); }
  go.addEventListener("click", function () { if (run.on()) { run.stop(); go.textContent = "Continue"; } else start(); });
  skip.addEventListener("click", function () { run.stop(); while (tick(false)) { /* fly to the end */ } });
  again.addEventListener("click", function () { seed++; reset(); });
  again.title = "A new mission with new wind";
  [setup, wind].forEach(function (x) { x.addEventListener("change", function () { if (reset()) start(); }); });
  dl.addEventListener("input", function () { reset(); });
  lab.addEventListener("click", function (ev) {
    var b = ev.target.closest("button[data-plan],button[data-send]"); if (!b) return;
    if (b.dataset.plan) { if (reset(b.dataset.plan)) start(); if (window.innerWidth < 900) box.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" }); return; }
    var c = JSON.parse(b.dataset.send); if (m.k >= end && !reset()) return;
    if (m.k === 0) { plan = function () { return c; }; lab.querySelectorAll("[data-plan]").forEach(function (x) { x.setAttribute("aria-pressed", "false"); }); } else next = c;
    if (!run.on()) start(); line.textContent = ""; line.appendChild(el("span", "", "Next command: ")); line.appendChild(el("b", "", describe(c)));
  });
  window.addEventListener("resize", draw);
  reset("hold");
})();
