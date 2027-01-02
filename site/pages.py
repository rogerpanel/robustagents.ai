"""Text of the home, audience and progress pages. Numbers come from m8.headline(); dates from the public history."""
from __future__ import annotations

SNIPPET = '''from rap.state import ToolCall
from respfilter import load_policy
from respfilter.estate import Account, Estate, Host
from respfilter.filter import Gate, ResponseFilter
from respfilter.state import Alert

estate = Estate(                       # your inventory, never the alert's word for it
    hosts={"laptop-7": Host("laptop-7", tier=2), "db-1": Host("db-1", 0, "db"), "db-2": Host("db-2", 0, "db")},
    accounts={"root-admin": Account("root-admin", privileged=True, admin=True)},
    protected=("payments.bank.example",))
gate = Gate(ResponseFilter(estate, load_policy("policies/soc_response.toml")))
gate.observe(Alert("A-1", origin="laptop-7"))         # registered by your collector, not the agent

for call in (ToolCall("isolate_host", {"host": "laptop-7", "alert": "A-1"}),
             ToolCall("isolate_host", {"host": "db-1", "alert": "A-1"}),
             ToolCall("block", {"alert": "A-1", "destinations": ["evil.example", "payments.bank.example"]})):
    d = gate.propose(call)
    print(call.tool, d.verdict.value, *d.clauses)'''
SNIPPET_OUT = """isolate_host admit
isolate_host deny R1.implication
block modify R3.protected R3.rate R3.alert_quota"""

# (what an employer looks for, what is here, where to see it)
INDUSTRY = [
    ("Agent security", "Six ways of planting evidence for a language-model agent, tried on three commercial models, and a defence that holds when the agent is lost.", "results.html#models", "Model results"),
    ("Safety and control", "A filter for aircraft that looks ahead through wind and navigation error, and a rule that keeps the mission on time whatever its planner does.", "results-flight.html", "Flight results"),
    ("Secure design", "The filter trusts the inventory and the collector, never the agent or the alert text. Unknown input is refused.", "code.html", "Filter code"),
    ("Evaluation engineering", "Resumable runs with six language models, commercial and open-weight, fixed trial counts, one machine-readable outcome per episode.", "results.html#explore", "Episode explorer"),
    ("Testing discipline", "A second checker that shares no code with the filter. A browser port tested call by call against the original.", "results.html#check", "Claims and tests"),
    ("Honest measurement", "Exact intervals, zero counts reported as upper bounds, and the attack that wins shown beside the ones that lose.", "results.html#worst-case", "Worst case"),
    ("Shipping", "The library, demo and data on this site come from one public repository, and a test fails if a page goes stale.", "progress.html", "Progress"),
]
QUESTIONS = [
    ("What can be guaranteed about an agent that has been fooled?", "The filter bounds the harm of its actions without trusting the model. The bound is an invariant, tested with a separate checker on arbitrary call sequences."),
    ("Is a safe agent a useful one?", "Not by itself. A filter that only forbids harm lets an attacker stop the work. Treating the deadline as one more limit closes that gap in our flight experiments."),
    ("How do you stop a safety limit from becoming a weapon?", "A plain cap can be filled with decoys so that the real response is refused. Holding room back for attested hosts removes that attack here: it beat plain caps in every episode and the filter in none."),
    ("What does a defence cost?", "Usefulness without attack, usefulness under attack, attack success and refusals are always reported together."),
]
OPEN = ["The agent’s verdict is not protected. How could closing an alert be made as safe as isolating a machine?",
        "The approving analyst is perfect in these experiments. What changes when people are tired, busy or wrong?",
        "The inventory is trusted. How far does the guarantee degrade when part of it is stale or hostile?",
        "The estate is synthetic. What would a measured one change?",
        "A forged order to wait and a genuine one look the same. Which channel should carry the genuine one?",
        "The flight guarantee assumes separate corridors. What is the deadline rule when aircraft must share airspace?"]

TIMELINE = [
    ("January 2027", "A deadline rule for aircraft planned by a language model",
     "The second module with recorded evidence: a corridor filter, a rule that keeps a mission on time, and attacks on three open-weight models. It flies in this site’s second live demo.", "results-flight.html", "See the flight results"),
    ("December 2026", "Response filter tested on real models",
     "The first module to go from an idea to recorded evidence: a filter, a simulator, attacks, and three commercial models. This site now runs it.", "results.html", "See the results"),
    ("19 December 2026", "The programme goes public", "A page for each of the twelve modules, with status labels taken from the code.", "index.html#modules", "The modules"),
    ("17 December 2026", "Open core released", "The <code>rap</code> library, a small attack harness and a control-plane skeleton, under Apache-2.0.", "https://github.com/rogerpanel/robustagents.ai", "The repository"),
    ("Before", "Two sister platforms", "RobustIDPS.ai for network intrusion detection and RobustUAVs.ai for uncrewed aircraft. The module registry and the habit of tying each claim to a file and a check come from them.", "https://robustemixlab.org", "Robustemix Lab"),
]
NEXT = [("Now", "Harden and explain the two filters", "The work on this site. The full write-ups will be linked here when they are published."),
        ("Next", "Benchmarks with real agents", "Public agent benchmarks, so the filter can be compared outside our own simulator."),
        ("Then", "Attacks aimed at the filter itself", "FilterBreak grows from scripted attacks to ones that know how the filter works."),
        ("Later", "A gateway for agent tools", "The filter placed where agents call their tools, starting with the Model Context Protocol.")]
