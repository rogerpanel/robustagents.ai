"""Build the static site: the cover page and one page per research module.

    python site/build.py

Statuses come from the module registry, so a page cannot claim more than the
repository holds. The output is committed; a test rebuilds it and fails if the
committed pages are stale.
"""
from __future__ import annotations

import html
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = "https://github.com/rogerpanel/robustagents.ai"
STATUS = {"lite": "A restricted fragment is implemented and tested.",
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


def e(text: str) -> str:
    return html.escape(text, quote=True)


def page(title: str, description: str, body: str, depth: int) -> str:
    up = "../" * depth
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<link rel="icon" type="image/png" href="{up}assets/favicon.png">
<link rel="apple-touch-icon" href="{up}assets/apple-touch-icon.png">
<link rel="stylesheet" href="{up}assets/site.css">
</head>
<body>
<header>
  <div class="wrap bar">
    <a class="brand" href="{up}index.html" aria-label="RobustAgents.ai home"><img src="{up}assets/icon.png" alt="">
      <span class="brand-text"><span class="brand-name">RobustAgents<b>.ai</b></span>
      <span class="brand-tag">Safety-Certified Agentic AI</span></span></a>
    <input type="checkbox" id="menu" class="menu-toggle" aria-label="Open menu">
    <label for="menu" class="menu-btn" aria-hidden="true"><span></span><span></span><span></span></label>
    <nav>
      <a href="{up}index.html#how">How it works</a>
      <a href="{up}index.html#modules">Modules</a>
      <a href="{up}index.html#open-source">Open source</a>
      <a class="nav-gh" href="{REPO}">GitHub</a>
    </nav>
  </div>
</header>
<main id="top">
{body}
</main>
<footer>
  <div class="wrap row">
    <div class="by"><span>A project of</span><img src="{up}assets/lab.png" alt="Robustemix Lab"></div>
    <div>Open core under Apache-2.0 · <a href="{REPO}">GitHub</a></div>
  </div>
</footer>
<script>document.querySelectorAll("nav a").forEach(function(a){{a.addEventListener("click",function(){{document.getElementById("menu").checked=false}})}})</script>
</body>
</html>
"""


def badge(status: str) -> str:
    return f'<span class="badge badge-{e(status)}" title="{e(STATUS[status])}">{e(status)}</span>'


def cover(reg: list[dict], c) -> str:
    groups = []
    for key, (name, blurb) in c.GROUPS.items():
        cards = "".join(
            f'<a class="card mod" href="modules/{m["id"].lower()}.html"><div class="mod-top"><span class="mod-id">'
            f'{e(m["id"])}</span>{badge(m["status"])}</div><h3>{e(m["name"])}</h3>'
            f'<p>{e(c.MODULES[m["id"]]["tagline"])}</p></a>'
            for m in reg if m["group"] == key)
        groups.append(f'<h3 class="group">{e(name)}</h3><p class="group-sub">{e(blurb)}</p>'
                      f'<div class="mods">{cards}</div>')
    counts = {s: sum(1 for m in reg if m["status"] == s) for s in STATUS}
    facts = [(str(len(reg)), "research modules"), (str(len(c.GROUPS)), "groups"), ("4", "filter verdicts"),
             (str(counts["lite"]), "modules with tested code"), ("0", "core dependencies"), ("Apache-2.0", "licence")]
    tiles = "".join(f'<div class="tile"><b>{e(n)}</b><span>{e(t)}</span></div>' for n, t in facts)
    legend = "".join(f"<li>{badge(s)} {e(t)}</li>" for s, t in STATUS.items())
    body = f"""  <div class="hero hero-home">
    <div class="wrap">
      <h1>Predictive safety filters for LLM agents.</h1>
      <p class="lead">RobustAgents sits between an agent and its tools. It lets an action through only when
        the state that follows is still safe and a backup remains. Otherwise it changes the action, asks a
        person, or refuses.</p>
      <div class="cta">
        <a class="btn btn-primary" href="#modules">The twelve modules</a>
        <a class="btn btn-ghost" href="{REPO}">View on GitHub</a>
      </div>
      <div class="tiles">{tiles}</div>
    </div>
  </div>

  <section id="how" class="center">
    <div class="wrap">
      <h2>How it works</h2>
      <p class="sub">An agent proposes an action. The filter checks it against the policy and the current
        state, and returns one of four verdicts, each with a reason.</p>
      <div class="grid cols-2">
        <div class="card"><h3><span class="dot"></span>Admit</h3>
          <p>The action keeps the world inside the safe set and a backup remains. It passes unchanged.</p></div>
        <div class="card"><h3><span class="dot"></span>Modify</h3>
          <p>A narrower version of the action is safe. The filter trims it and lets the safe part through.</p></div>
        <div class="card"><h3><span class="dot"></span>Escalate</h3>
          <p>The action needs a person. Approval is bound to the exact call that was asked for.</p></div>
        <div class="card"><h3><span class="dot"></span>Deny</h3>
          <p>No safe successor exists, or the input is unknown. The filter fails closed.</p></div>
      </div>
    </div>
  </section>

  <section id="modules" class="alt">
    <div class="wrap">
      <h2>The research programme</h2>
      <p class="sub">Twelve modules in four groups. Each page states the question, the design direction and
        what the open repository holds today. Status labels are taken from the repository itself.</p>
      <ul class="legend">{legend}</ul>
      {"".join(groups)}
      <div class="note">These pages describe problems and design directions. Results, methods and papers are
        added only once they are published.</div>
    </div>
  </section>

  <section id="open-source" class="center">
    <div class="wrap narrow">
      <h2>Open source, Apache-2.0</h2>
      <p class="sub">The <code>rap</code> core has no dependencies and is free to use, inspect and build on.</p>
      <div class="install"><code><span class="c"># install the core</span><br>pip install -e ".[dev]"<br><br>
        <span class="c"># run the toy campaigns</span><br>python -m filterbreak.campaign</code></div>
    </div>
  </section>"""
    return page("RobustAgents: predictive safety filters for LLM agents",
                "An open-source predictive safety filter for LLM agents, and the twelve-module research "
                "programme around it. Apache-2.0, by Robustemix Lab.", body, 0)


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
    <div class="note">Experiments and results for this module will appear here once they are published.</div>
    <p class="pager"><a href="{prev_["id"].lower()}.html">← {e(prev_["id"])} {e(prev_["name"])}</a>
      <a href="../index.html#modules">All modules</a>
      <a href="{next_["id"].lower()}.html">{e(next_["id"])} {e(next_["name"])} →</a></p>
  </div></section>"""
    return page(f'{m["id"]} {m["name"]} · RobustAgents', d["tagline"], body, 1)


def build() -> dict[str, str]:
    reg, c = registry(), content()
    out = {"index.html": cover(reg, c)}
    for m in reg:
        out[f'modules/{m["id"].lower()}.html'] = module_page(m, reg, c)
    return out


if __name__ == "__main__":
    for name, text in build().items():
        target = HERE / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        print("wrote", target.relative_to(ROOT))
