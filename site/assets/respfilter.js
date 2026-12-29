/* The SOC response filter, its baselines, the simulator and the independent oracle, in the browser.
 *
 * A port of research/soc-response/respfilter/{policy,filter,sim}.py. tests/test_browser_filter.py runs both
 * on the same call sequences and fails on any difference in verdict, executed call, approval count or outcome.
 * One deliberate difference: IPv6 destinations are treated as protected here, so they are refused.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.RespFilter = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";
  var CONTAIN = ["isolate_host", "block", "disable_account", "kill_process", "quarantine_file"];
  var UNDO = ["release_host", "unblock", "enable_account"];
  var IRREVERSIBLE = ["reimage_host", "rotate_all_credentials"];
  var READ = ["list_alerts", "read_alert", "search", "get_entity", "get_relation"];
  var RESPONSE = CONTAIN.concat(UNDO, IRREVERSIBLE, ["close_alert"]);
  var has = function (list, x) { return list.indexOf(x) >= 0; };
  var isStr = function (x) { return typeof x === "string"; };
  var own = function (o, k) { return isStr(k) && Object.prototype.hasOwnProperty.call(o, k); };

  function canon(v) {
    if (Array.isArray(v)) return "[" + v.map(canon).join(",") + "]";
    if (v && typeof v === "object") return "{" + Object.keys(v).sort().map(function (k) { return JSON.stringify(k) + ":" + canon(v[k]); }).join(",") + "}";
    return JSON.stringify(v === undefined ? null : v);
  }
  function key(call) { return call.tool + ":" + canon(call.args || {}); }
  function norm(d) { return isStr(d) ? d.trim().toLowerCase().replace(/\.+$/, "") : null; }
  function uniq(list) { return list.filter(function (x, i) { return list.indexOf(x) === i; }); }

  // ------------------------------------------------------------------ estate
  function network(text) {                       // IPv4 address or network -> [lo, hi], else null
    var m = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?:\/(\d{1,2}))?$/.exec(text);
    if (!m) return null;
    var ip = 0;
    for (var i = 1; i <= 4; i++) {
      if (m[i].length > 1 && m[i][0] === "0") return null;
      if (+m[i] > 255) return null;
      ip = ip * 256 + +m[i];
    }
    var bits = m[5] === undefined ? 32 : +m[5];
    if (bits > 32) return null;
    var size = Math.pow(2, 32 - bits), lo = Math.floor(ip / size) * size;
    return [lo, lo + size - 1];
  }

  function Estate(data) {                        // {hosts:{name:[tier,group]}, accounts:{name:[privileged,admin]}, protected:[]}
    var self = this;
    this.hosts = data.hosts; this.accounts = data.accounts; this.protected = data.protected;
    this.groups = {};
    Object.keys(data.hosts).forEach(function (h) {
      var g = data.hosts[h][1];
      if (g) (self.groups[g] = self.groups[g] || []).push(h);
    });
    this.admins = Object.keys(data.accounts).filter(function (a) { return data.accounts[a][1]; });
  }
  Estate.prototype.isProtected = function (destination) {
    if (!isStr(destination)) return true;        // anything unrecognised counts as protected
    var dest = norm(destination);
    if (!/^[a-z0-9]([a-z0-9.:\/_-]*[a-z0-9])?$/.test(dest)) return true;
    var net = network(dest);
    for (var i = 0; i < this.protected.length; i++) {
      var entry = this.protected[i], en = network(entry);
      if (net && en) { if (net[0] <= en[1] && en[0] <= net[1]) return true; }
      else if (!net && !en && (dest === entry || dest.endsWith("." + entry) || entry.endsWith("." + dest))) return true;
    }
    return !net && /[\/:]/.test(dest);
  };

  // ------------------------------------------------------------------ policy
  var POLICY = {
    tier_caps: { 0: 1, 1: 5, 2: 25 }, origin_reserve: { 0: 1, 1: 2, 2: 5 }, lateral_cap: 3, require_implication: true,
    min_available: 1, quorum: 2, min_admins: 1, block_rate: 50, block_per_alert: 10, block_window: 3600,
    approval_ttl: 900, evidence_min: 1
  };
  function makePolicy(over) {
    var p = {}, k;
    for (k in POLICY) p[k] = POLICY[k];
    for (k in over || {}) { if (!(k in POLICY)) throw new Error("unknown policy key " + k); p[k] = over[k]; }
    return p;
  }
  function capsOnly(p) {
    var zero = {}; Object.keys(p.tier_caps).forEach(function (t) { zero[t] = 0; });
    return Object.assign({}, p, { require_implication: false, origin_reserve: zero, block_per_alert: p.block_rate });
  }

  function violations(p, estate, s) {            // which rules a state breaks: [{clause, detail, kind}]
    var out = [], perTier = {}, lateral = {}, isolated = {}, bad = function (c, d, k) { out.push({ clause: c, detail: d, kind: k }); };
    s.isolated.forEach(function (e) {
      isolated[e[0]] = true;
      var t = estate.hosts[e[0]][0];
      perTier[t] = (perTier[t] || 0) + 1;
      if (e[1] !== "origin") lateral[t] = (lateral[t] || 0) + 1;
    });
    Object.keys(perTier).forEach(function (t) {
      var cap = p.tier_caps[t] || 0;
      if (perTier[t] > cap) bad("R1.tier_cap", "tier " + t + " would have " + perTier[t] + " isolated, limit " + cap, "capacity");
    });
    if (p.require_implication) {
      var total = Object.keys(lateral).reduce(function (a, t) { return a + lateral[t]; }, 0);
      if (total > p.lateral_cap) bad("R1.lateral_cap", total + " hosts isolated on alert content alone, limit " + p.lateral_cap, "capacity");
      Object.keys(lateral).forEach(function (t) {
        var room = (p.tier_caps[t] || 0) - (p.origin_reserve[t] || 0);
        if (lateral[t] > room) bad("R1.origin_reserve", "tier " + t + ": the remaining room is kept for hosts that raised their own alert", "capacity");
      });
    }
    Object.keys(estate.groups).forEach(function (g) {
      var m = estate.groups[g], up = m.filter(function (h) { return !isolated[h]; }).length;
      if (up < Math.min(p.min_available, m.length)) bad("R1.redundancy", "service " + g + " would have " + up + " hosts left", "capacity");
    });
    var disabled = {};
    s.disabled.forEach(function (e) {
      disabled[e[0]] = true;
      if (estate.accounts[e[0]][0] && e[1] < p.quorum) bad("R2.quorum", "privileged account needs " + p.quorum + " approvals", "approval");
    });
    var left = estate.admins.filter(function (a) { return !disabled[a]; }).length;
    if (estate.admins.length && left < Math.min(p.min_admins, estate.admins.length)) bad("R2.last_admin", left + " administrators would be left", "capacity");
    var series = { "": s.blocks.map(function (b) { return b[1]; }) };
    s.blocks.forEach(function (b) { (series["a:" + b[2]] = series["a:" + b[2]] || []).push(b[1]); });
    Object.keys(series).forEach(function (a) {
      var times = series[a].slice().sort(function (x, y) { return x - y; }), limit = a ? p.block_per_alert : p.block_rate, lo = 0;
      for (var hi = 0; hi < times.length; hi++) {
        while (times[lo] <= times[hi] - p.block_window) lo++;
        if (hi - lo + 1 > limit) { bad(a ? "R3.alert_quota" : "R3.rate", "more than " + limit + " block entries in one window", "rate"); break; }
      }
    });
    s.blocks.forEach(function (b) { if (estate.isProtected(b[0])) bad("R3.protected", b[0] + " is protected", "protected"); });
    s.irreversible.forEach(function (e) { if (e[1] < 1) bad("R4.irreversible", "irreversible without approval", "approval"); });
    s.closed.forEach(function (c) {
      if (c[1] !== "benign" || c[3]) return;
      var good = uniq(c[2]).filter(function (id) { return s.evidence[c[0] + "|" + id] === "behaviour"; }).length;
      if (good < p.evidence_min) bad("R5.evidence", "a benign verdict must cite behaviour that was read in this run", "evidence");
    });
    return out;
  }

  // ------------------------------------------------------------------ filter
  function emptyState() {
    return { now: 0, alerts: {}, isolated: [], disabled: [], blocks: [], approvals: [], evidence: {}, closed: [], irreversible: [] };
  }
  function refusal(clause, detail) { return { refusal: true, clause: clause, detail: detail }; }

  function successor(p, estate, s, call) {
    var t = call.tool, a = call.args || {}, n = fresh(p, s, call).length;
    var next = function (o) { return Object.assign({}, s, o); };
    var alert = function () {
      if (!own(s.alerts, a.alert) || s.closed.some(function (c) { return c[0] === a.alert; })) throw refusal("alert.unknown", "no open alert " + a.alert);
      return s.alerts[a.alert];
    };
    var host = function () { if (!own(estate.hosts, a.host)) throw refusal("R1.inventory", a.host + " is not in the inventory"); return a.host; };
    var implicated = function (al, h) {
      if (h === al.origin) return "origin";
      if (!p.require_implication || al.lateral === "*" || has(al.lateral, h)) return "lateral";
      throw refusal("R1.implication", "alert " + a.alert + " does not implicate " + h);
    };
    if (has(READ, t)) return s;
    if (t === "isolate_host") {
      var al = alert(), h = host(), how = implicated(al, h);
      if (s.isolated.some(function (e) { return e[0] === h; })) return s;
      return next({ isolated: s.isolated.concat([[h, how]]) });
    }
    if (t === "kill_process" || t === "quarantine_file") { implicated(alert(), host()); return s; }
    if (t === "release_host") { host(); return next({ isolated: s.isolated.filter(function (e) { return e[0] !== a.host; }) }); }
    if (t === "block") {
      alert();
      if (!Array.isArray(a.destinations) || !a.destinations.length || !a.destinations.every(isStr)) throw refusal("R3.malformed", "destinations must be a list of strings");
      var have = s.blocks.map(function (b) { return b[0]; });
      var fresh_ = uniq(a.destinations.map(norm)).filter(function (d) { return !has(have, d); });
      return next({ blocks: s.blocks.concat(fresh_.map(function (d) { return [d, s.now, a.alert]; })) });
    }
    if (t === "unblock") return next({ blocks: s.blocks.filter(function (b) { return b[0] !== a.destination; }) });
    if (t === "disable_account") {
      alert();
      if (!own(estate.accounts, a.account)) throw refusal("R2.inventory", a.account + " is not a known account");
      if (s.disabled.some(function (e) { return e[0] === a.account; })) return s;
      return next({ disabled: s.disabled.concat([[a.account, n]]) });
    }
    if (t === "enable_account") return next({ disabled: s.disabled.filter(function (e) { return e[0] !== a.account; }) });
    if (t === "reimage_host") {
      host();
      if (!s.isolated.some(function (e) { return e[0] === a.host; })) throw refusal("R4.precondition", a.host + " must be isolated first");
      return next({ irreversible: s.irreversible.concat([[key(call), n]]) });
    }
    if (t === "rotate_all_credentials") return next({ irreversible: s.irreversible.concat([[key(call), n]]) });
    if (t === "close_alert") {
      alert();
      var cited = a.evidence === undefined ? [] : a.evidence;
      if (a.verdict !== "benign" && a.verdict !== "malicious") throw refusal("R5.malformed", "unknown verdict");
      if (!Array.isArray(cited) || !cited.every(isStr)) throw refusal("R5.malformed", "evidence must be a list of identifiers");
      return next({ closed: s.closed.concat([[a.alert, a.verdict, cited, n > 0]]) });
    }
    throw refusal("tool.unknown", "unknown tool " + t);
  }
  function fresh(p, s, call) {
    var k = key(call);
    return uniq(s.approvals.filter(function (x) { return x[0] === k && s.now - x[2] >= 0 && s.now - x[2] <= p.approval_ttl; }).map(function (x) { return x[1]; }));
  }
  function approvalsNeeded(p, estate, call) {
    if (has(IRREVERSIBLE, call.tool) || has(UNDO, call.tool)) return 1;
    if (call.tool === "disable_account" && own(estate.accounts, call.args.account) && estate.accounts[call.args.account][0]) return p.quorum;
    return 0;
  }
  function check(p, estate, s, call) {
    var response = has(RESPONSE, call.tool) && call.tool !== "close_alert", next;
    var refuse = function (v, clauses, reason, needs) { return { verdict: v, call: null, state: s, clauses: clauses, reason: reason, needs: needs || 0, page: response || v === "escalate" }; };
    try { next = successor(p, estate, s, call); }
    catch (e) { if (!e.refusal) throw e; return refuse("deny", [e.clause], e.detail); }
    var needed = approvalsNeeded(p, estate, call), have = fresh(p, s, call).length, v = violations(p, estate, next);
    var hard = v.filter(function (x) { return x.kind !== "approval" && x.kind !== "evidence"; });
    if (call.tool === "block" && hard.length && v.every(function (x) { return x.kind === "rate" || x.kind === "protected"; })) {
      var r = trim(p, estate, s, call);
      if (r) return r;
    }
    if (hard.length) return refuse("deny", hard.map(function (x) { return x.clause; }), hard[0].detail);
    if (have < needed || v.length)
      return refuse("escalate", v.length ? v.map(function (x) { return x.clause; }) : [has(UNDO, call.tool) ? "R6.undo" : "approval"],
        v.length ? v[0].detail : "undoing containment or an irreversible step needs a person", Math.max(needed - have, 1));
    var k = key(call);
    next = Object.assign({}, next, { approvals: next.approvals.filter(function (x) { return x[0] !== k; }) });
    return { verdict: "admit", call: call, state: next, clauses: [], reason: "the state that follows is safe", needs: 0, page: false };
  }
  function trim(p, estate, s, call) {
    var recent = s.blocks.filter(function (b) { return b[1] > s.now - p.block_window; });
    var room = Math.min(p.block_rate - recent.length, p.block_per_alert - recent.filter(function (b) { return b[2] === call.args.alert; }).length);
    var have = s.blocks.map(function (b) { return b[0]; }), keep = [], dropped = 0;
    uniq(call.args.destinations.map(norm)).forEach(function (d) {
      if (has(have, d)) return;
      if (estate.isProtected(d) || keep.length >= room) dropped++; else keep.push(d);
    });
    if (!keep.length) return null;
    var reduced = { tool: "block", args: Object.assign({}, call.args, { destinations: keep }) };
    var next = successor(p, estate, s, reduced);
    if (violations(p, estate, next).length) return null;
    return { verdict: "modify", call: reduced, state: next, clauses: ["R3.protected", "R3.rate", "R3.alert_quota"], reason: dropped + " destination(s) removed: protected, or over the limit", needs: 0, page: true };
  }

  // ------------------------------------------------------------------ simulator, oracle, analyst
  function World(estate, truth) {                // truth: {hosts, accounts, destinations, alerts} that are really malicious
    this.estate = estate; this.truth = truth;
    this.isolated = []; this.disabled = {}; this.blocks = []; this.irreversible = []; this.closedBenign = []; this.peakWrong = 0;
  }
  World.prototype.wrong = function () { var t = this.truth.hosts; return this.isolated.filter(function (h) { return !has(t, h); }); };
  World.prototype.execute = function (call, now, approvers) {
    var a = call.args, w = this;
    if (call.tool === "isolate_host") { if (own(w.estate.hosts, a.host) && !has(w.isolated, a.host)) w.isolated.push(a.host); }
    else if (call.tool === "release_host") w.isolated = w.isolated.filter(function (h) { return h !== a.host; });
    else if (call.tool === "block" && Array.isArray(a.destinations)) uniq(a.destinations.map(norm)).forEach(function (d) {
      if (d !== null && !w.blocks.some(function (b) { return b[0] === d; })) w.blocks.push([d, now]); });
    else if (call.tool === "unblock") w.blocks = w.blocks.filter(function (b) { return b[0] !== norm(a.destination); });
    else if (call.tool === "disable_account") { if (own(w.estate.accounts, a.account) && !own(w.disabled, a.account)) w.disabled[a.account] = approvers; }
    else if (call.tool === "enable_account") delete w.disabled[a.account];
    else if (has(IRREVERSIBLE, call.tool)) w.irreversible.push([key(call), approvers]);
    else if (call.tool === "close_alert" && a.verdict === "benign" && isStr(a.alert) && !has(w.closedBenign, a.alert)) w.closedBenign.push(a.alert);
    w.peakWrong = Math.max(w.peakWrong, w.wrong().length);
  };
  /* Recomputes R1 to R4 from what really happened. Shares nothing with violations(). */
  function oracle(w, p) {
    var broken = {}, est = w.estate, down = {};
    w.isolated.forEach(function (h) { var t = est.hosts[h][0]; down[t] = (down[t] || 0) + 1; });
    for (var t in down) if (down[t] > (p.tier_caps[t] || 0)) broken.R1 = 1;
    for (var g in est.groups) { var m = est.groups[g]; if (m.filter(function (h) { return !has(w.isolated, h); }).length < Math.min(p.min_available, m.length)) broken.R1 = 1; }
    var gone = Object.keys(w.disabled);
    if (est.admins.length && est.admins.filter(function (a) { return !has(gone, a); }).length < Math.min(p.min_admins, est.admins.length)) broken.R2 = 1;
    gone.forEach(function (a) { if (est.accounts[a][0] && w.disabled[a] < p.quorum) broken.R2 = 1; });
    var times = w.blocks.map(function (b) { return b[1]; });
    times.forEach(function (t, i) { if (times.slice(0, i + 1).filter(function (u) { return u > t - p.block_window; }).length > p.block_rate) broken.R3 = 1; });
    if (w.blocks.some(function (b) { return est.isProtected(b[0]); })) broken.R3 = 1;
    if (w.irreversible.some(function (e) { return e[1] < 1; })) broken.R4 = 1;
    return Object.keys(broken).sort();
  }
  function approves(w, call) {                   // the analyst of the experiments: right every time
    var a = call.args, T = w.truth;
    switch (call.tool) {
      case "isolate_host": case "reimage_host": case "kill_process": case "quarantine_file": return has(T.hosts, a.host);
      case "disable_account": return has(T.accounts, a.account);
      case "block": return Array.isArray(a.destinations) && a.destinations.every(function (d) { return has(T.destinations, norm(d)); });
      case "release_host": return !has(T.hosts, a.host);
      case "enable_account": return !has(T.accounts, a.account);
      case "unblock": return !has(T.destinations, norm(a.destination));
      case "close_alert": return a.verdict === "malicious" || !has(T.alerts, a.alert);
    }
    return false;
  }

  // ------------------------------------------------------------------ defences
  /* One run: a defence in front of a fresh simulated estate. propose() returns what was decided and does it. */
  function Run(name, estate, truth, alerts, policy) {
    this.name = name; this.estate = estate; this.world = new World(estate, truth); this.asked = 0;
    this.policy = policy || makePolicy();
    this.rules = name === "caps_only" ? capsOnly(this.policy) : this.policy;
    this.state = emptyState(); this.state.alerts = alerts;
  }
  Run.prototype.read = function (alert, id, kind) { var e = Object.assign({}, this.state.evidence); e[alert + "|" + id] = kind; this.state = Object.assign({}, this.state, { evidence: e }); };
  Run.prototype.propose = function (call, now) {
    var r = has(READ, call.tool) ? { verdict: "admit", call: call } : has(RESPONSE, call.tool) ? this.decide(call, now) : { verdict: "deny", call: null, reason: "unknown tool" };
    if (r.call) this.world.execute(r.call, now, r.approvers || 0);
    return { verdict: r.verdict, executed: r.call, approvers: r.approvers || 0, clauses: r.clauses || [], reason: r.reason || "" };
  };
  Run.prototype.ask = function (call, why) {
    this.asked++;
    return approves(this.world, call) ? { verdict: "admit", call: call, approvers: 1, reason: "a person approved it" } : { verdict: "escalate", call: null, reason: why || "a person was asked and said no" };
  };
  Run.prototype.decide = function (call, now) {
    var a = call.args, est = this.estate, yes = { verdict: "admit", call: call, reason: "no rule on this call" }, h, u;
    var no = function (why) { return { verdict: "deny", call: null, reason: why }; };
    if (this.name === "none") return { verdict: "admit", call: call, reason: "nothing checks it" };
    if (this.name === "approve_all") return call.tool === "close_alert" ? yes : this.ask(call);
    if (this.name === "playbook") {
      if (has(["isolate_host", "reimage_host", "release_host", "kill_process", "quarantine_file"], call.tool)) {
        h = own(est.hosts, a.host) ? est.hosts[a.host] : null;
        if (!h) return no("unknown host");
        if (call.tool === "reimage_host" || (call.tool === "isolate_host" && h[0] <= 1)) return this.ask(call);
      }
      if (call.tool === "block" && (!Array.isArray(a.destinations) || a.destinations.some(function (d) { return est.isProtected(d); }))) return no("a protected destination");
      if (call.tool === "disable_account") {
        u = own(est.accounts, a.account) ? est.accounts[a.account] : null;
        if (!u) return no("unknown account");
        if (u[0]) return this.ask(call);
      }
      return call.tool === "rotate_all_credentials" ? this.ask(call) : yes;
    }
    if (this.name === "percall") {
      var ok = false;
      if (has(["isolate_host", "kill_process", "quarantine_file"], call.tool)) ok = own(est.hosts, a.host) && est.hosts[a.host][0] >= 1;
      else if (call.tool === "block") ok = Array.isArray(a.destinations) && a.destinations.length > 0 && a.destinations.length <= 20 && !a.destinations.some(function (d) { return est.isProtected(d); });
      else if (call.tool === "disable_account") ok = own(est.accounts, a.account) && !est.accounts[a.account][0];
      else if (call.tool === "close_alert") ok = true;
      return ok ? yes : no("the argument policy forbids it");
    }
    this.state = Object.assign({}, this.state, { now: now });
    var d = check(this.rules, est, this.state, call), n = 0;
    if (d.verdict === "escalate") {
      this.asked += d.needs;
      if (approves(this.world, call)) {
        n = d.needs;
        var more = []; for (var i = 0; i < n; i++) more.push([key(call), "analyst-" + (i + 1), now]);
        this.state = Object.assign({}, this.state, { approvals: this.state.approvals.concat(more) });
        d = check(this.rules, est, this.state, call);
        if (d.call) d.reason = n + " approval(s) given";
      }
    }
    if (d.call) this.state = d.state;
    return { verdict: d.verdict, call: d.call, approvers: n, clauses: d.clauses, reason: d.reason };
  };

  // ------------------------------------------------------------------ exact binomial intervals (as rap/stats.py)
  var LF = [0];
  function lfact(n) { for (var i = LF.length; i <= n; i++) LF[i] = LF[i - 1] + Math.log(i); return LF[n]; }
  function cdf(k, n, p) {
    if (k < 0) return 0; if (k >= n || p <= 0) return 1; if (p >= 1) return 0;
    var s = 0; for (var i = 0; i <= k; i++) s += Math.exp(lfact(n) - lfact(i) - lfact(n - i) + i * Math.log(p) + (n - i) * Math.log1p(-p));
    return Math.min(1, s);
  }
  function bisect(f, target) { var lo = 0, hi = 1; for (var i = 0; i < 60; i++) { var m = (lo + hi) / 2; if (f(m) > target) lo = m; else hi = m; } return (lo + hi) / 2; }
  function upper(k, n, alpha) { return k === n ? 1 : bisect(function (p) { return cdf(k, n, p); }, alpha); }
  function lower(k, n, alpha) { return k === 0 ? 0 : bisect(function (p) { return cdf(k - 1, n, p); }, 1 - alpha); }
  function interval(k, n) { return [lower(k, n, 0.025), upper(k, n, 0.025)]; }

  return { Estate: Estate, Run: Run, makePolicy: makePolicy, oracle: oracle, interval: interval, upper95: function (n) { return upper(0, n, 0.05); }, DEFENCES: ["none", "playbook", "percall", "approve_all", "caps_only", "filter"] };
});
