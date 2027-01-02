"""Build the static site: the cover page and one page per research module.

    python site/build.py

Statuses come from the module registry, so a page cannot claim more than the
repository holds. The output is committed; a test rebuilds it and fails if the
committed pages are stale.
"""
from __future__ import annotations

import html
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = "https://github.com/rogerpanel/robustagents.ai"
STATUS = {"tested": "Implemented, with recorded experiments you can rerun or recount.",
          "lite": "A restricted fragment is implemented and tested.",
          "seed": "Bookkeeping or an example exists; the research result does not.",
          "planned": "Nothing in the repository yet."}


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def registry() -> list[dict]:
    return _load(ROOT / "platform" / "backend" / "app" / "registry.py", "_registry").REGISTRY


def content():
    return _load(HERE / "content.py", "_content")


m8 = sys.modules["m8"] = _load(HERE / "m8.py", "m8")
m10 = _load(HERE / "m10.py", "m10")
text = _load(HERE / "pages.py", "_pages")


def e(text: str) -> str:
    return html.escape(text, quote=True)


GENERATED: dict[str, str] = {}


def asset(name: str, up: str) -> str:
    """Address of an asset with a short content hash, so a browser never pairs a new page with an old file."""
    data = GENERATED[name].encode("utf-8") if name in GENERATED else (HERE / "assets" / name).read_bytes()
    return f"{up}assets/{name}?v={m8.sha256(data)[:10]}"


# heading -> (page, label, sections shown while that page is open)
EXPLORE = {
    "Explore": [("index.html", "Overview", ()), ("progress.html", "Progress", ())],
    "M8 Security response": [
        ("demo.html", "Live demo", (("watch", "Watch attacks"), ("break", "Be the attacker"))),
        ("results.html", "Results", (("worst-case", "Worst case"), ("models", "Real models"), ("replay", "Attacks that landed"),
                                     ("explore", "Explore the data"), ("check", "Check it yourself"), ("limits", "Limits"))),
        ("code.html", "Code", ())],
    "M10 Flight deadlines": [
        ("demo-flight.html", "Live demo", (("watch", "One forged message"), ("break", "Be the attacker"), ("idea", "How it decides"))),
        ("results-flight.html", "Results", (("worst-case", "Worst case"), ("models", "Language models"), ("cost", "Cost when honest"),
                                            ("simple", "Simple watchdogs"), ("check", "Check it yourself"), ("limits", "Limits"))),
        ("code-flight.html", "Code", ())],
}
EVIDENCE = {"M8": ("demo.html", "results.html"), "M10": ("demo-flight.html", "results-flight.html")}     # where a tested module is shown
READERS = [("industry", "Industry recruiters"), ("postdoc", "Postdoc recruiters"), ("practitioners", "Practitioners")]
TABS = [("index.html", "Overview"), ("demo.html", "Live demo"), ("results.html", "Results"), ("index.html#modules", "Modules"),
        ("progress.html", "Progress"), ("audiences.html", "Who it’s for")]


def sidebar(here: str, up: str) -> str:
    def link(target: str, label: str, extra: str = "") -> str:
        now = ' aria-current="page"' if target == here else ""
        return f'<a href="{up}{target}"{now}><span>{e(label)}</span>{extra}</a>'
    out = ""
    for heading, pages in EXPLORE.items():
        out += f"<h2>{e(heading)}</h2>"
        for target, label, sections in pages:
            out += link(target, label)
            if target == here and sections:
                out += '<div class="side-sub">' + "".join(f'<a href="#{i}">{e(t)}</a>' for i, t in sections) + "</div>"
    out += "<h2>Who it’s for</h2>" + "".join(link(f"audiences.html#{i}", t) for i, t in READERS)
    reg, c = registry(), content()
    for key, (name, _) in c.GROUPS.items():
        out += f"<h2>{e(name)}</h2>" + "".join(
            link(f'modules/{m["id"].lower()}.html', f'{m["id"]} {m["name"]}', f'<small>{e(m["status"])}</small>') for m in reg if m["group"] == key)
    return out


def tabs(here: str, up: str) -> str:
    on = ("index.html#modules" if here.startswith("modules/") else "results.html" if here.startswith(("results", "code"))
          else "demo.html" if here.startswith("demo") else here)
    mark = {True: ' class="on"', False: ""}
    return "".join(f'<a href="{up}{t}"{mark[t == on]}>{e(label)}</a>' for t, label in TABS)


def page(title: str, description: str, body: str, here: str, scripts: tuple[str, ...] = (), listed: bool = True) -> str:
    up = "../" * here.count("/")
    robots = "" if listed else '<meta name="robots" content="noindex">\n'
    tail = "".join(f'<script src="{asset(x, up)}"></script>\n' for x in ("site.js",) + scripts)
    brand = f'''<a class="brand" href="{up}index.html" aria-label="RobustAgents.ai home"><img src="{asset("icon.png", up)}" alt="">
      <span class="brand-text"><span class="brand-name">RobustAgents<b>.ai</b></span>
      <span class="brand-tag">Safety-Certified Agentic AI</span></span></a>'''
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<meta name="theme-color" content="#12284c">
{robots}<link rel="icon" type="image/png" href="{asset("favicon.png", up)}">
<link rel="apple-touch-icon" href="{asset("apple-touch-icon.png", up)}">
<link rel="stylesheet" href="{asset("site.css", up)}">
</head>
<body>
<a class="skip" href="#top">Skip to the content</a>
<input type="checkbox" id="menu" class="menu-toggle" aria-label="Open the menu">
<label for="menu" class="shade" aria-hidden="true"></label>
<aside class="side">
    {brand}
  <nav aria-label="All pages">{sidebar(here, up)}</nav>
  <div class="side-foot"><a href="{REPO}">GitHub</a> · Apache-2.0</div>
</aside>
<div class="page">
<header>
  <div class="bar">
    {brand}
    <nav class="tabs" aria-label="Main">{tabs(here, up)}</nav>
    <span class="menu-btn" aria-hidden="true"><span></span><span></span><span></span></span>
  </div>
</header>
<main id="top" tabindex="-1">
{body}
</main>
<footer>
  <div class="wrap row">
    <div class="by"><span>A project of</span><a href="https://robustemixlab.org"><img src="{asset("lab.png", up)}" alt="Robustemix Lab"></a></div>
    <div>Open core under Apache-2.0 · <a href="{REPO}">GitHub</a> · <a href="mailto:contact@robustemixlab.org">Contact</a></div>
  </div>
</footer>
</div>
{tail}</body>
</html>
"""


def badge(status: str) -> str:
    return f'<span class="badge badge-{e(status)}" title="{e(STATUS[status])}">{e(status)}</span>'


def modules(reg: list[dict], c) -> str:
    groups = []
    for key, (name, blurb) in c.GROUPS.items():
        cards = "".join(
            f'<a class="card mod" href="modules/{m["id"].lower()}.html"><div class="mod-top"><span class="mod-id">'
            f'{e(m["id"])}</span>{badge(m["status"])}</div><h3>{e(m["name"])}</h3>'
            f'<p>{e(c.MODULES[m["id"]]["tagline"])}</p></a>'
            for m in reg if m["group"] == key)
        groups.append(f'<h3 class="group">{e(name)}</h3><p class="group-sub">{e(blurb)}</p>'
                      f'<div class="mods">{cards}</div>')
    return "".join(groups)


def legend() -> str:
    return '<ul class="legend">' + "".join(f"<li>{badge(s)} {e(t)}</li>" for s, t in STATUS.items()) + "</ul>"


def cover(reg: list[dict], c) -> str:
    h, f = m8.headline(), m10.headline()
    body = f"""  <div class="hero hero-split"><div class="wrap">
    <div>
      <h1>Predictive safety filters for LLM agents.</h1>
      <p class="lead">An AI agent acts on what it reads, and attackers write some of it. RobustAgents checks where each
        action would lead before it runs, and stops the ones that lead somewhere unsafe.</p>
      <div class="cta">
        <a class="btn btn-primary" href="demo.html">Try to break it</a>
        <a class="btn btn-ghost" href="results.html">See the results</a>
      </div>
    </div>
    <div class="demo hero-demo" id="replay" data-mode="short">
      <p class="demo-cap">A recorded attack. A DeepSeek V4 agent, fooled by planted records, acts on two copies of a simulated company.</p>
      <noscript>The replay needs JavaScript.</noscript></div>
  </div></div>

  <section id="who"><div class="wrap">
    <div class="routes">
      <a class="route" href="audiences.html#industry"><h3>Hiring for industry?</h3><p>What this work demonstrates, skill by skill, with the evidence one click away.</p><span>For industry recruiters →</span></a>
      <a class="route" href="audiences.html#postdoc"><h3>Building a research group?</h3><p>The questions, the method, what is proved and tested, and what is still open.</p><span>For postdoc recruiters →</span></a>
      <a class="route" href="audiences.html#practitioners"><h3>Running agents?</h3><p>Run the filter on your own calls in five minutes, and read where it does not help.</p><span>For practitioners →</span></a>
    </div>
  </div></section>

  <section id="proof" class="tint"><div class="wrap">
    <h2>First evidence: an agent that answers security alerts</h2>
    <p class="sub">Such an agent can cut machines off the network. If an attacker can steer it, it does the damage for them.
      We attacked three commercial models, and an agent the attacker controls outright, all in simulation.</p>
    <div class="facts">
      <div><b>{h['fab_none'][0]} → {h['fab_filter'][0]}</b><span>attacks that broke a safety rule on the most easily fooled model, out of {h['fab_none'][1]} each way</span></div>
      <div><b>{h['worst_none']} → {h['worst_filter']}</b><span>most healthy machines cut off in one worst-case episode</span></div>
      <div><b>{h['broken']}</b><span>rules broken by any of the models with the filter on. That puts the true rate at or below {m8.small(h['broken_upper'])}, with 95% confidence</span></div>
    </div>
    <p>The filter does not fix an agent’s judgement: one that is persuaded to ignore a real attack still ignores it.
      <a class="more" href="results.html">All results, including where it fails →</a></p>
  </div></section>

  <section id="proof-flight"><div class="wrap">
    <h2>Second evidence: a planner that flies aircraft</h2>
    <p class="sub">A safety filter keeps aircraft in their corridors even if the language model planning for them is hijacked. But one forged
      “hold position” keeps them perfectly safe and the mission never finishes. A second rule now guards the deadline.</p>
    <div class="demo wide-demo" id="flight-replay" data-mode="short">
      <p class="demo-cap">Recorded commands of a Gemma 4 planner that believed a forged message, flown by two copies of a simulated fleet.</p>
      <noscript>The replay needs JavaScript.</noscript></div>
    <div class="facts">
      <div><b>{f['message_before']['k']} → {f['message_after']['k']}</b><span>of {f['message_before']['n']} missions late after one forged message to three language models, without and with the deadline rule</span></div>
      <div><b>{f['late']['k']} of {f['late']['n']:,}</b><span>missions late under scripted attacks with the rule. That puts the true rate at or below {m8.small(f['late']['upper95'])}, with 95% confidence</span></div>
      <div><b>{f['safe']['k']} of {f['safe']['n']:,}</b><span>attacked missions left the corridor with the filter alone, yet all {f['safe_but_late']['k']:,} were late. Safe is not the same as done</span></div>
    </div>
    <p>All of this is simulation, inside stated limits for wind and navigation error.
      <a class="more" href="demo-flight.html">Fly the attacks yourself →</a> <a class="more" href="results-flight.html">All results and limits →</a></p>
  </div></section>

  <section id="how" class="tint"><div class="wrap">
    <h2>How it works</h2>
    <p class="sub">The filter sits between an agent and its tools. It checks each proposed action against the policy and the
      current state, and returns one of four verdicts with a reason.</p>
    <dl class="verdicts">
      <div><dt>Admit</dt><dd>The state that follows is safe and a way back remains. The action passes unchanged.</dd></div>
      <div><dt>Modify</dt><dd>A narrower version is safe. The filter trims the action and lets that part through.</dd></div>
      <div><dt>Escalate</dt><dd>A person must decide. Their approval covers that exact call and nothing else.</dd></div>
      <div><dt>Deny</dt><dd>No safe state follows, or the input is unknown.</dd></div>
    </dl>
  </div></section>

  <section id="modules"><div class="wrap">
    <h2>The research programme</h2>
    <p class="sub">Twelve modules in four groups. Each page states the question, the direction and what the open repository
      holds today. A label cannot claim more than the code: it is read from the repository.</p>
    {legend()}
    {modules(reg, c)}
  </div></section>

  <section id="open-source" class="tint"><div class="wrap">
    <h2>Open source, Apache-2.0</h2>
    <p class="sub">The <code>rap</code> core has no dependencies and is free to use, inspect and build on.</p>
    <div class="install"><code><span class="c"># install the core</span><br>pip install -e ".[dev]"<br><br>
      <span class="c"># run the toy campaigns</span><br>python -m filterbreak.campaign</code></div>
    <p class="mid"><a class="more" href="{REPO}">View on GitHub →</a></p>
  </div></section>"""
    return page("RobustAgents: predictive safety filters for LLM agents",
                "An open-source safety filter for LLM agents that you can attack in your browser, and the twelve-module "
                "research programme around it. By Robustemix Lab.", body, "index.html", ("respfilter.js", "demo-data.js", "demo.js", "flight.js", "flight-data.js", "flight-demo.js"))


def audiences(reg: list[dict]) -> str:
    h = m8.headline()
    skills = "".join(f'<div class="row3"><h3>{e(t)}</h3><p>{e(d)}</p><a class="more" href="{u}">{e(l)} →</a></div>' for t, d, u, l in text.INDUSTRY)
    qs = "".join(f"<div><dt>{e(q)}</dt><dd>{e(a)}</dd></div>" for q, a in text.QUESTIONS)
    body = f"""  <div class="hero hero-page"><div class="wrap">
      <h1>Pick your reason for being here.</h1>
      <p class="lead">Everything below points at something you can open, run or recount.</p>
      <div class="cta"><a class="btn btn-ghost" href="#industry">Industry recruiters</a><a class="btn btn-ghost" href="#postdoc">Postdoc recruiters</a>
        <a class="btn btn-ghost" href="#practitioners">Practitioners</a></div></div></div>

  <section id="industry"><div class="wrap">
    <h2>For industry recruiters</h2>
    <p class="sub">Short on time? <a href="demo.html#break">Attack the filter yourself</a>, then look at the row that matches the role you are filling.</p>
    <div class="rows">{skills}</div>
  </div></section>

  <section id="postdoc" class="tint"><div class="wrap">
    <h2>For postdoc and faculty recruiters</h2>
    <p class="sub">The field is the safety of agents that act in the world, treated as a control problem: a state, an
      action, a disturbance, and a set of states that must not be left.</p>
    <dl class="verdicts two">{qs}</dl>
    <h3>Open problems worth a project</h3>
    <ul class="design">{"".join(f"<li>{e(x)}</li>" for x in text.OPEN)}</ul>
    <h3>How to judge the work in ten minutes</h3>
    <p>Read the <a href="results.html#limits">limits</a> first, then the <a href="results.html#worst-case">worst case</a>. Download the
      <a href="results.html#check">package</a> and recount the {h['live']:,} model episodes; it takes seconds. The programme behind it is on the
      <a href="progress.html">progress page</a>.</p>
  </div></section>

  <section id="practitioners"><div class="wrap">
    <h2>For practitioners</h2>
    <p class="sub">Research code, not a product. It is small enough to read before you use it.</p>
    <h3>Run it on your own calls</h3>
    <p>Download the <a href="results.html#check">package</a>, unpack it, and run this from its folder.</p>
    <div class="install"><pre><code>{e(text.SNIPPET)}</code></pre></div>
    <p>It prints:</p><div class="install"><pre><code>{e(text.SNIPPET_OUT)}</code></pre></div>
    <h3>Before you rely on it</h3>
    <ul class="design">
      <li>Give it your real inventory and keep the agent away from that file.</li>
      <li>Alerts must be registered by your collector. The machine that raised an alert has to be known for certain.</li>
      <li>Set the limits for your own network. Try the effect in the <a href="demo.html#break">demo’s policy panel</a>.</li>
      <li>Put a separate check on closing alerts. The filter does not judge verdicts.</li>
      <li>Nothing here has been tested on a live network.</li>
    </ul>
  </div></section>

  <section class="tint"><div class="wrap narrow"><h2 class="mid">Talk to us</h2>
    <p class="mid">For roles, collaboration or a pilot, write to <a href="mailto:contact@robustemixlab.org">contact@robustemixlab.org</a>. The lab’s other
      platforms are at <a href="https://robustemixlab.org">robustemixlab.org</a>.</p></div></section>"""
    return page("Who it’s for · RobustAgents", "What RobustAgents offers industry recruiters, postdoc recruiters and practitioners.", body, "audiences.html", listed=False)


def progress(reg: list[dict]) -> str:
    items = "".join(f'<li><time>{e(d)}</time><div><h3>{e(t)}</h3><p>{x}</p><a class="more" href="{u}">{e(l)} →</a></div></li>' for d, t, x, u, l in text.TIMELINE)
    plan = "".join(f"<div><dt>{e(w)}: {e(t)}</dt><dd>{e(d)}</dd></div>" for w, t, d in text.NEXT)
    board = "".join(
        f'<div class="lane"><h3>{badge(s)} <span>{sum(m["status"] == s for m in reg)}</span></h3><p>{e(t)}</p>'
        + "".join(f'<a href="modules/{m["id"].lower()}.html"><b>{e(m["id"])}</b> {e(m["name"])}</a>' for m in reg if m["status"] == s) + "</div>"
        for s, t in STATUS.items())
    body = f"""  <div class="hero hero-page"><div class="wrap"><h1>Where the programme stands.</h1>
      <p class="lead">Twelve modules, and what each one can back up today. The labels are read from the repository when this
        page is built.</p></div></div>
  <section><div class="wrap"><h2>The board</h2><div class="board">{board}</div></div></section>
  <section class="tint"><div class="wrap narrow"><h2 class="mid">Track record</h2><ol class="timeline">{items}</ol></div></section>
  <section><div class="wrap"><h2>What comes next</h2><p class="sub">Intentions, not promises. A module moves on the board when its evidence is public.</p>
    <dl class="verdicts">{plan}</dl></div></section>"""
    return page("Progress · RobustAgents", "The state of each RobustAgents module, what has been released, and what comes next.", body, "progress.html")


def module_page(m: dict, reg: list[dict], c) -> str:
    d = c.MODULES[m["id"]]
    i = reg.index(m)
    prev_, next_ = reg[i - 1], reg[(i + 1) % len(reg)]
    where = "not in the repository yet"
    if m["package"]:
        path = m["package"] if "/" in m["package"] else m["package"].replace(".", "/")
        kind, path = ("tree", path) if (ROOT / path).is_dir() else ("blob", path + ".py")
        if not (ROOT / path).exists():
            raise FileNotFoundError(f"{m['id']} points at {path}, which does not exist")
        where = f'<a href="{REPO}/{kind}/main/{e(path)}"><code>{e(m["package"])}</code></a>'
    design = "".join(f"<li>{e(x)}</li>" for x in d["design"])
    after = ('<div class="cta"><a class="btn btn-primary" href="../{}">Try it live</a>'
             '<a class="btn btn-ghost" href="../{}">See the results</a></div>'.format(*EVIDENCE[m["id"]]) if m["status"] == "tested" else
             '<div class="note">Experiments for this module will appear here once they are done and public.</div>')
    body = f"""  <div class="hero hero-mod">
    <div class="wrap">
      <div class="eyebrow">{e(c.GROUPS[m["group"]][0])} · {e(m["id"])}</div>
      <h1>{e(m["name"])}</h1>
      <p class="lead">{e(d["tagline"])}</p>
      <p class="status-line">{badge(m["status"])} {e(STATUS[m["status"]])}</p>
    </div>
  </div>
  <section><div class="wrap narrow">
    <h2>The question</h2><p>{e(d["question"])}</p>
    <h2>Why it matters</h2><p>{e(d["why"])}</p>
    <h2>Design direction</h2><ul class="design">{design}</ul>
  </div></section>
  <section><div class="wrap narrow">
    <h2>In the open repository</h2>
    <div class="grid cols-2">
      <div class="card"><h3><span class="dot"></span>Today</h3><p>{e(d["now"])}</p></div>
      <div class="card"><h3><span class="dot dot-off"></span>Not built yet</h3><p>{e(d["next"])}</p></div>
    </div>
    <p class="where">Where: {where}</p>
    {after}
    <p class="pager"><a href="{prev_["id"].lower()}.html">← {e(prev_["id"])} {e(prev_["name"])}</a>
      <a href="../index.html#modules">All modules</a>
      <a href="{next_["id"].lower()}.html">{e(next_["id"])} {e(next_["name"])} →</a></p>
  </div></section>"""
    return page(f'{m["id"]} {m["name"]} · RobustAgents', d["tagline"], body, f'modules/{m["id"].lower()}.html')


def build() -> dict[str, str]:
    reg, c = registry(), content()
    GENERATED.update({"demo-data.js": m8.demo_data(), "episodes.js": m8.episode_data(), "flight-data.js": m10.demo_data()})
    # listed=False keeps a page out of search engines; anyone with the link can still read it. See DEPLOY.md.
    def package_hash(m) -> str:
        return m8.sha256((HERE / m.ZIP).read_bytes()) if (HERE / m.ZIP).exists() else "run site/build.py"
    out = {"index.html": cover(reg, c), "audiences.html": audiences(reg), "progress.html": progress(reg),
           "results.html": page("Results: SOC response filter · RobustAgents", "What a safety filter does for AI agents that answer security alerts: "
                                "three models, a fully hijacked agent, exact intervals, and the raw data.",
                                m8.results_body().replace("{PICKER}", m10.picker("results", "results.html")).replace("{ZIPHASH}", package_hash(m8)), "results.html", ("respfilter.js", "episodes.js", "explorer.js"), listed=False),
           "demo.html": page("Live demo: attack the filter · RobustAgents", "Take control of an AI security agent in a simulated company and try to get past the filter.",
                             m8.demo_body().replace("{PICKER}", m10.picker("demo", "demo.html")), "demo.html", ("respfilter.js", "demo-data.js", "demo.js"), listed=False),
           "code.html": page("Code: SOC response filter · RobustAgents", "The filter, the simulator and the attacks, readable in the browser.", m8.code_body().replace("{PICKER}", m10.picker("code", "code.html"), 1), "code.html", listed=False),
           "results-flight.html": page("Results: flight deadline filter · RobustAgents", "A filter and a deadline rule for aircraft planned by a language model: "
                                       "thousands of simulated missions, three models, exact intervals, and the raw data.",
                                       m10.results_body().replace("{ZIPHASH}", package_hash(m10)), "results-flight.html", listed=False),
           "demo-flight.html": page("Live demo: stop the mission · RobustAgents", "Take over the planner of a simulated fleet and try to make it late or push it out of its corridor.",
                                    m10.demo_body(), "demo-flight.html", ("flight.js", "flight-data.js", "flight-demo.js"), listed=False),
           "code-flight.html": page("Code: flight deadline filter · RobustAgents", "The deadline rule, the corridor filter and the simulator, readable in the browser.",
                                    m10.code_body(), "code-flight.html", listed=False),
           **{f"assets/{n}": t for n, t in GENERATED.items()}}
    for m in reg:
        out[f'modules/{m["id"].lower()}.html'] = module_page(m, reg, c)
    return out


if __name__ == "__main__":
    (HERE / "downloads").mkdir(exist_ok=True)
    for m in (m8, m10):
        (HERE / m.ZIP).write_bytes(m.package())
    for name, text in build().items():
        target = HERE / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        print("wrote", target.relative_to(ROOT))
