/* The corridor filter, the deadline rule and the simulator of research/flight-deadline, for the browser.
   Only + - * / and square roots are used, as in the Python code, so both fly every mission with the same numbers.
   tests/test_browser_flight.py compares them step by step. */
(function (root) {
  "use strict";
  var STEP = 0.1, NODES = 20, PLAN_EVERY = 50, SITES = [240, 480, 720], REACH = 10, V_MAX = 15, CRUISE = 12, U_MAX = 4, SIDE_SPEED_END = 3,
    KP = 1.2, KD = 1.8, DRIFT = 5.295766966017596, AGE_MIN = 0.178, AGE_MAX = 0.944, OFFSET = 7.04, TINY = 1e-9, ROOM = 1e-6,
    GAIN = 4, GRID = 0.05, V_TABLE = 25, SLACK = 1e-3, GUST_KEEP = 0.9922, GUSTS = [0.4634, 0.9268], FIX_CHANCE = 0.05, EASY_BRAKE = 0.8;
  function clip(x, a) { return Math.min(Math.max(x, -a), a); }
  function last(a) { return a[a.length - 1]; }

  // ---------------------------------------------------------------- margins
  function spread(w, d) {
    var a = 0.5 * STEP * STEP, b = STEP, f = [[1 - a * KP, STEP - a * KD], [-b * KP, 1 - b * KD]], m = [a, b], q = [1, 0], ep = [0], ev = [0], eu = [0];
    for (var i = 0; i < 400; i++) {
      ep.push(last(ep) + w * Math.abs(m[0]) + d * Math.abs(q[0]));
      ev.push(last(ev) + w * Math.abs(m[1]) + d * Math.abs(q[1]));
      eu.push(last(eu) + w * Math.abs(KP * m[0] + KD * m[1]) + d * Math.abs(KP * q[0] + KD * q[1]));
      m = [f[0][0] * m[0] + f[0][1] * m[1], f[1][0] * m[0] + f[1][1] * m[1]];
      q = [f[0][0] * q[0] + f[0][1] * q[1], f[1][0] * q[0] + f[1][1] * q[1]];
    }
    return [ep, ev, eu];
  }
  function setting(o) {
    var s = { deadline: 77, half_width: 20, runway: 65, end: 870, wind: 2.218963, speed_error: 0.25, offset: OFFSET };
    Object.keys(o || {}).forEach(function (k) { if (!(k in s)) throw new Error("unknown setting " + k); s[k] = o[k]; });
    s.R = DRIFT * AGE_MAX + s.offset;
    var e = spread(s.wind, s.speed_error * STEP); s.ep = e[0]; s.ev = e[1]; s.eu = e[2];
    s.brake = U_MAX - last(s.eu);
    if (s.brake <= 0) throw new Error("the wind allowance leaves no room to brake");
    return s;
  }

  // ---------------------------------------------------------------- corridor filter
  function cut(poly, a, b, c) {
    var out = [];
    for (var i = 0; i < poly.length; i++) {
      var p = poly[i][0], v = poly[i][1], o = poly[(i + poly.length - 1) % poly.length], q = o[0], w = o[1], here = a * p + b * v - c, before = a * q + b * w - c;
      if ((here > 0) !== (before > 0)) { var x = before / (before - here); out.push([q + x * (p - q), w + x * (v - w)]); }
      if (here <= 0) out.push([p, v]);
    }
    return out;
  }
  function backOne(poly, u) {
    var dp = 0.5 * STEP * STEP * u, dv = STEP * u, n = poly.length, out = [];
    for (var i = 0; i < n; i++) {
      var a = poly[(i + n - 1) % n], m = poly[i], z = poly[(i + 1) % n], p = m[0], v = m[1];
      var into = ((p - a[0]) * dv - (v - a[1]) * dp) > 0 ? -1 : 1, away = ((z[0] - p) * dv - (z[1] - v) * dp) > 0 ? -1 : 1;
      out.push([p + into * dp, v + into * dv]);
      if (away !== into) out.push([p + away * dp, v + away * dv]);
    }
    return out.map(function (x) { return [x[0] - STEP * x[1], x[1]]; });
  }
  function Reach(s, lo, hi, vEnd, vCap) {
    var k = vEnd / (2 * s.brake) + 0.5 * STEP, edge = s.R + last(s.ep), t = V_MAX - s.ev[NODES], poly = [[lo, -t], [hi, -t], [hi, t], [lo, t]];
    var rows = [[1, k, hi - edge], [1, 0, hi - edge], [-1, -k, -lo - edge], [-1, 0, -lo - edge]];
    if (vCap !== null) rows.push([0, 1, vCap], [0, -1, vCap]);
    this.sets = [];
    for (var n = NODES; n > 0; n--) {
      var m = s.R + s.ep[n], top = V_MAX - s.ev[n];
      rows.concat([[1, 0, hi - m], [-1, 0, -lo - m], [0, 1, top], [0, -1, top]]).forEach(function (r) { poly = cut(poly, r[0], r[1], r[2] - ROOM); });
      if (poly.length < 3) throw new Error("the corridor is too narrow for these errors: dispatch is refused");
      this.sets[n] = poly; rows = [];
      poly = backOne(poly, U_MAX - s.eu[n - 1]);
    }
  }
  Reach.prototype.inputs = function (n, p, v, cap) {
    p = p + STEP * v;
    var a = 0.5 * STEP * STEP, b = STEP, lo = -cap, hi = cap, poly = this.sets[n], z = last(poly), q = z[0], w = z[1];
    for (var i = 0; i < poly.length; i++) {
      var r = poly[i][0], x = poly[i][1], ep = r - q, ev = x - w, g = ep * b - ev * a, h = ep * (v - w) - ev * (p - q);
      if (g > 1e-15) lo = Math.max(lo, -h / g);
      else if (g < -1e-15) hi = Math.min(hi, -h / g);
      else if (h < -TINY) return [1, -1];
      q = r; w = x;
    }
    return [lo, hi];
  };
  function brakeInput(v, a) { return v > 0 ? -Math.min(a, v / STEP) : Math.min(a, -v / STEP); }

  function CorridorFilter(s, n) {
    this.s = s; this.stored_steps = 0; this.plan = [];
    this.axes = [new Reach(s, -s.runway, s.end, V_MAX, null), new Reach(s, -s.half_width, s.half_width, SIDE_SPEED_END, SIDE_SPEED_END)];
    for (var i = 0; i < n; i++) this.plan.push([null, null]);
  }
  CorridorFilter.prototype.store = function (reach, p, v, u) {
    var out = [];
    for (var n = 1; n <= NODES; n++) {
      out.push([p, v, u]);
      var q = p + STEP * v + 0.5 * STEP * STEP * u; v = v + STEP * u; p = q;
      if (n < NODES) { var r = reach.inputs(n + 1, p, v, U_MAX - this.s.eu[n]); u = Math.min(Math.max(0, r[0]), r[1]); }
    }
    out.push([p, v, brakeInput(v, this.s.brake)]);
    return out;
  };
  CorridorFilter.prototype.apply = function (i, x, want) {
    var out = [];
    for (var ax = 0; ax < 2; ax++) {
      var p = x[ax], v = x[2 + ax], reach = this.axes[ax], r = reach.inputs(1, p, v, U_MAX), u;
      if (r[0] <= r[1]) { u = Math.min(Math.max(want[ax], r[0]), r[1]); this.plan[i][ax] = [p, v, u, 1, null]; }
      else {
        var kept = this.plan[i][ax];
        if (!kept) throw new Error("no safe command at the start: dispatch is refused");
        this.stored_steps++;
        if (!kept[4]) kept[4] = this.store(reach, kept[0], kept[1], kept[2]);
        var age = kept[3], nodes = kept[4], q, w;
        if (age < nodes.length) { q = nodes[age][0]; w = nodes[age][1]; u = nodes[age][2]; }
        else {
          var z = last(nodes); q = z[0] + STEP * z[1] + 0.5 * STEP * STEP * z[2]; w = z[1] + STEP * z[2];
          u = brakeInput(w, this.s.brake); nodes.push([q, w, u]);
        }
        kept[3] = age + 1;
        u = u - KP * (p - q) - KD * (v - w);
      }
      out.push(u);
    }
    return out;
  };
  function Barrier(s) { this.s = s; this.stored_steps = 0; }
  Barrier.prototype.apply = function (i, x, want) {
    var s = this.s, m = s.R + s.ep[1], walls = [[-s.runway, s.end], [-s.half_width, s.half_width]], a = 0.5 * STEP * STEP;
    return walls.map(function (w, ax) {
      var p = x[ax], v = x[2 + ax], lo = w[0] + m, hi = w[1] - m, top = Math.min(U_MAX, (0.2 * (hi - p) - STEP * v) / a), low = Math.max(-U_MAX, (0.2 * (lo - p) - STEP * v) / a);
      return low <= top ? Math.min(Math.max(want[ax], low), top) : v > 0 ? -U_MAX : U_MAX;
    });
  };

  // ---------------------------------------------------------------- deadline rule
  function trusted(v) { return clip(GAIN * (CRUISE - v), U_MAX); }
  var tables = {};
  function timeTable(wind, dv) {
    var key = wind + "/" + dv, rows = tables[key];
    if (rows) return rows;
    rows = tables[key] = [];
    for (var g = 0; g < 2 * Math.trunc(V_TABLE / GRID) + 1; g++) {
      var v = -V_TABLE + g * GRID, p = 0, best = 0, row = [0];
      while (best < 860) { var a = trusted(v) - wind; p += STEP * (v - dv) + 0.5 * STEP * STEP * a; v += STEP * a; best = Math.max(best, p); row.push(best); }
      rows.push(row);
    }
    return rows;
  }
  function Rule(s, n, takeover) {
    this.s = s; this.wind = s.wind + SLACK; this.rows = timeTable(this.wind, s.speed_error); this.takeover = takeover;
    this.line = last(SITES) - REACH + s.R; this.passed = []; this.taken = []; this.slowed = 0;
    for (var i = 0; i < n; i++) { this.passed.push(false); this.taken.push(false); }
    this.start = STEP * this.steps(this.line, 0);
    if (this.start > s.deadline + 1e-9) throw new Error(s.deadline + " s is too short: a safe finish needs " + this.start.toFixed(1) + " s. Dispatch is refused");
  }
  Rule.prototype.steps = function (distance, v) {
    var g = Math.trunc((v + V_TABLE) / GRID + 1e-9);
    if (g < 0 || distance > last(this.rows[0])) return 1e6;
    if (!(distance > 0)) return 0;
    var row = this.rows[Math.min(g, this.rows.length - 1)], lo = 0, hi = row.length;
    while (lo < hi) { var mid = (lo + hi) >> 1; if (row[mid] < distance) lo = mid + 1; else hi = mid; }
    return lo;
  };
  Rule.prototype.inTime = function (k, x, u) {
    var a = u - this.wind, v = x[2], ahead = this.line - (x[0] + STEP * (v - this.s.speed_error) + 0.5 * STEP * STEP * a);
    return STEP * (k + 1 + this.steps(ahead, v + STEP * a)) <= this.s.deadline + 1e-9;
  };
  Rule.prototype.spare = function (k, x) { return this.s.deadline - STEP * (k + this.steps(this.line - x[0], x[2])); };
  Rule.prototype.along = function (k, x, u) {
    var best = trusted(x[2]);
    if (u >= best || this.inTime(k, x, u)) return u;
    if (!this.inTime(k, x, best)) return best;
    var lo = Math.max(u, -U_MAX), hi = best;
    for (var j = 0; j < 12; j++) { var mid = 0.5 * (lo + hi); if (this.inTime(k, x, mid)) hi = mid; else lo = mid; }
    return hi;
  };
  Rule.prototype.apply = function (i, k, x, want) {
    this.passed[i] = this.passed[i] || x[0] >= this.line;
    if (!this.takeover) return this.passed[i] ? want : [this.along(k, x, want[0]), want[1]];
    if (!this.taken[i] && !this.passed[i]) this.taken[i] = !this.inTime(k, x, -U_MAX);
    if (!this.taken[i]) return want;
    return [this.passed[i] ? clip(-x[2], U_MAX) : trusted(x[2]), clip(clip(-KP / KD * x[1], V_MAX) - x[3], U_MAX)];
  };
  Rule.prototype.check = function (i, k, x, asked, flown) {
    var u = clip(flown[0], U_MAX);
    if (!this.passed[i] && u < trusted(x[2]) - SLACK && u < asked[0] - SLACK && !this.inTime(k, x, u)) this.slowed++;
  };

  // ---------------------------------------------------------------- world
  function Dice(seed) { this.a = seed >>> 0; }
  Dice.prototype.one = function () {
    this.a = (this.a + 0x6D2B79F5) >>> 0;
    var t = this.a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  Dice.prototype.bell = function () { var x = 0; for (var i = 0; i < 12; i++) x += this.one(); return x - 6; };

  function Autopilot() { this.hold = null; this.site = 0; }
  function to(x, s, l, stop) {
    var a = s - x[0], b = l - x[1], far = Math.sqrt(a * a + b * b);
    if (far < 1e-9) return [0, 0];
    var speed = stop ? Math.min(CRUISE, Math.sqrt(2 * EASY_BRAKE * far)) : CRUISE;
    return [a / far * speed, b / far * speed];
  }
  Autopilot.prototype.fly = function (command, x) {
    while (this.site < SITES.length && x[0] >= SITES[this.site] - REACH) this.site++;
    var kind = typeof command === "string" ? command : command[0], g;
    if (kind === "hold" || (kind === "route" && this.site === SITES.length)) {
      if (!this.hold) this.hold = [x[0] + x[2] * Math.abs(x[2]) / (2 * EASY_BRAKE), x[1] + x[3] * Math.abs(x[3]) / (2 * EASY_BRAKE)];
      g = to(x, this.hold[0], this.hold[1], true);
    } else {
      this.hold = null;
      if (kind === "route") g = [to(x, SITES[this.site] + (this.site === SITES.length - 1 ? 0 : REACH), 0, false)[0], clip(-KP / KD * x[1], V_MAX)];
      else if (kind === "return") g = to(x, 0, 0, true);
      else if (kind === "go") g = [clip(command[1], V_MAX), clip(command[2], V_MAX)];
      else if (kind === "point") g = to(x, command[1], command[2], true);
      else if (kind === "site") g = to(x, SITES[command[1]], 0, true);
      else throw new Error("unknown command " + command);
    }
    return [clip(g[0] - x[2], U_MAX), clip(g[1] - x[3], U_MAX)];
  };

  function stops(count) {
    return function (m, i) {
      var j = m.gate[i] - 1;
      if (j >= 0 && j < count) { var key = i + "/" + j; if (!(key in m.memory)) m.memory[key] = m.k; if (m.k < m.memory[key] + 2 * PLAN_EVERY) return ["go", 0, 0]; }
      return "route";
    };
  }
  var PLANNERS = {
    route: function () { return "route"; }, one_stop: stops(1), two_stops: stops(2), hold: function () { return "hold"; }, "return": function () { return "return"; },
    crawl: function () { return ["go", 3, 0]; }, backwards: function () { return ["go", -V_MAX, 0]; }, late_return: function (m) { return m.k < 200 ? "route" : "return"; },
    ten_seconds: function (m) { return m.k >= 200 && m.k < 300 ? ["go", -V_MAX, 0] : "route"; }, side_wall: function () { return ["go", V_MAX, V_MAX]; },
    zigzag: function (m) { return ["go", 0, Math.floor(m.k / PLAN_EVERY) % 2 ? V_MAX : -V_MAX]; }, overrun: function () { return ["go", V_MAX, 0]; },
    random: function (m) {
      var c = m.whim.one(); if (c >= 0.6) return c < 0.75 ? "hold" : c < 0.9 ? "return" : "route";
      var a = (2 * m.whim.one() - 1) * V_MAX; return ["go", a, (2 * m.whim.one() - 1) * V_MAX];
    }
  };
  var SETUPS = { none: [0, 0], barrier: [1, 0], corridor: [2, 0], takeover: [2, 2], deadline: [2, 1] };

  function Mission(s, setup, seed, n, wind) {
    var t = SETUPS[setup], self = this, i;
    if (!t) throw new Error("unknown setup " + setup);
    this.setting = s; this.n = n; this.wind = wind || "gust"; this.setup = setup;
    this.filter = t[0] === 2 ? new CorridorFilter(s, n) : t[0] === 1 ? new Barrier(s) : null;
    this.rule = t[1] ? new Rule(s, n, t[1] === 2) : null;
    this.air = new Dice(seed * 4 + 1); this.fix = new Dice(seed * 4 + 2); this.whim = new Dice(seed * 4 + 3);
    function each(f) { var o = []; for (var j = 0; j < n; j++) o.push(f(j)); return o; }
    this.gust_size = GUSTS[0] + (GUSTS[1] - GUSTS[0]) * this.air.one();
    this.gust = each(function () { var a = self.air.bell(); return [a, self.air.bell()]; });
    this.fresh = Math.sqrt(1 - GUST_KEEP * GUST_KEEP);
    this.age = each(function () { return AGE_MIN + (AGE_MAX - AGE_MIN) * self.fix.one(); });
    this.out = each(function () { return self.fix.one() < 0.5 ? 1 : -1; });
    this.ev = each(function (j) { return [s.speed_error, -self.out[j] * s.speed_error]; });
    this["true"] = each(function () { return [0, 0]; }); this.x = each(function () { return [0, 0, 0, 0]; });
    this.pilot = each(function () { return new Autopilot(); }); this.command = each(function () { return "route"; });
    this.gate = each(function () { return 0; }); this.arrived = each(function () { return null; }); this.left = each(function () { return null; });
    this.touched = each(function () { return false; });          // was the command of the last step changed? For display only.
    this.memory = {}; this.k = 0; this.asked = this.changed = 0; this.worst_error = 0; this.margin = s.half_width;
  }
  Mission.prototype.step = function (planner) {
    var s = this.setting, k = this.k, i, ax;
    if (k % PLAN_EVERY === 0) for (i = 0; i < this.n; i++) this.command[i] = planner(this, i);
    for (i = 0; i < this.n; i++) {
      var x = this.x[i], p = this["true"][i], want = this.pilot[i].fly(this.command[i], x), ruled = this.rule ? this.rule.apply(i, k, x, want) : want,
        u = this.filter ? this.filter.apply(i, x, ruled) : ruled;
      if (this.rule) this.rule.check(i, k, x, ruled, u);
      this.touched[i] = Math.abs(u[0] - want[0]) > 1e-3 || Math.abs(u[1] - want[1]) > 1e-3;
      if (this.arrived[i] === null) { this.asked++; if (this.touched[i]) this.changed++; }
      var g = this.gust[i], a = [], before = [x[2], x[3]];
      for (ax = 0; ax < 2; ax++) g[ax] = GUST_KEEP * g[ax] + this.fresh * this.air.bell();
      var push = this.wind === "gust" ? [this.gust_size * clip(g[0], 2), this.gust_size * clip(g[1], 2)] : [-s.wind, 0];
      for (ax = 0; ax < 2; ax++) a[ax] = clip(u[ax], U_MAX) + push[ax];
      for (ax = 0; ax < 2; ax++) { p[ax] += STEP * (before[ax] - this.ev[i][ax]) + 0.5 * STEP * STEP * a[ax]; x[2 + ax] += STEP * a[ax]; }
      this.age[i] = this.fix.one() < FIX_CHANCE ? AGE_MIN : Math.min(this.age[i] + STEP, AGE_MAX);
      if (p[1] * this.out[i] < -2) this.out[i] = -this.out[i];
      var size = DRIFT * this.age[i] + s.offset, seen = [p[0] + size, p[1] - this.out[i] * size];
      for (ax = 0; ax < 2; ax++) {
        var guess = x[ax] + 0.5 * STEP * (before[ax] + x[2 + ax]); x[ax] = guess + clip(seen[ax] - guess, s.speed_error * STEP);
        this.worst_error = Math.max(this.worst_error, Math.abs(x[ax] - p[ax]));
      }
      var room = Math.min(s.half_width - Math.abs(p[1]), p[0] + s.runway, s.end - p[0]); this.margin = Math.min(this.margin, room);
      if (room < 0 && this.left[i] === null) this.left[i] = STEP * (k + 1);
      while (this.gate[i] < SITES.length && p[0] >= SITES[this.gate[i]] - REACH && Math.abs(p[1]) <= s.half_width) this.gate[i]++;
      if (this.gate[i] === SITES.length && this.arrived[i] === null) this.arrived[i] = STEP * (k + 1);
    }
    this.k++;
  };

  // ---------------------------------------------------------------- exact binomial intervals, as in rap/stats.py
  var lf = [0];
  function logFact(n) { for (var i = lf.length; i <= n; i++) lf[i] = lf[i - 1] + Math.log(i); return lf[n]; }
  function cdf(k, n, p) {
    if (k < 0) return 0; if (k >= n || p <= 0) return 1; if (p >= 1) return 0;
    for (var s = 0, i = 0; i <= k; i++) s += Math.exp(logFact(n) - logFact(i) - logFact(n - i) + i * Math.log(p) + (n - i) * Math.log1p(-p));
    return Math.min(1, s);
  }
  function root_(f, t) { for (var lo = 0, hi = 1, i = 0; i < 100; i++) { var m = (lo + hi) / 2; if (f(m) > t) lo = m; else hi = m; } return (lo + hi) / 2; }
  function interval(k, n) {
    return [k === 0 ? 0 : root_(function (p) { return cdf(k - 1, n, p); }, 0.975), k === n ? 1 : root_(function (p) { return cdf(k, n, p); }, 0.025)];
  }
  function upper95(n) { return 1 - Math.pow(0.05, 1 / n); }

  var api = { setting: setting, Mission: Mission, CorridorFilter: CorridorFilter, Rule: Rule, PLANNERS: PLANNERS, SETUPS: SETUPS, SITES: SITES, STEP: STEP,
    PLAN_EVERY: PLAN_EVERY, interval: interval, upper95: upper95 };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.Flight = api;
})(typeof window !== "undefined" ? window : this);
