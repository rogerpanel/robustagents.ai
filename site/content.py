"""Public descriptions of the twelve research modules.

Problem-level only: the question each module asks, why it matters, the design
direction, and what the open repository holds today. No results, no method
names from unpublished work, no venues. Statuses are not written here; the
build reads them from ``platform/backend/app/registry.py``.
"""

GROUPS = {
    "core": ("Core theory", "What a filter can promise, and on what it depends."),
    "assurance": ("Assurance", "Writing the rules, testing them hard, and reporting honestly."),
    "vertical": ("Verticals", "The same filter, placed where agents act on money, networks, tools and machines."),
    "composition": ("Composition", "From one agent to many."),
}

MODULES = {
    "M1": {
        "tagline": "A filter must know what a tool can do. How wrong may that knowledge be?",
        "question": "Every system-level defence for agents rests on a model of its tools. This module asks how "
                    "coarse that model may be before a safety guarantee is lost, and what happens when it is wrong.",
        "why": "Software has no physics. A tool's effect is whatever its code does, so a filter reasons over a "
               "written description of the tool. If the description promises less than the tool can do, every "
               "guarantee built on it is void.",
        "design": ["Describe each tool by its worst-case effect on a small set of tracked quantities.",
                   "Treat over-approximation as the safe direction: a coarse model costs usefulness, never safety.",
                   "Measure the price of coarseness as lost task completion, so it can be traded knowingly.",
                   "Ask how a guarantee degrades when the model is wrong by a bounded amount."],
        "now": "A specification format for tool effects: counter bounds, output labels, sinks, reversibility and "
               "permissions; worst-case successor computation; bounds that depend on whether an argument is in a "
               "trusted set, with unknown values counted against the cap.",
        "next": "Checking a specification against the real tool; argument-level flow tracking; a study of how "
                "coarseness costs utility.",
    },
    "M2": {
        "tagline": "Before each action, check that a safe way to continue still exists.",
        "question": "Can the predictive safety filter of control engineering be carried over to tool-using "
                    "language-model agents, so that safety no longer depends on the model behaving?",
        "why": "Defences that live inside the model can be talked around. A filter that sits between the model "
               "and its tools does not need the model to be right; it needs only a sound description of the tools.",
        "design": ["Sit between the agent and its tools as the only path to them.",
                   "Admit a call only if the state after it is still safe and a backup move remains.",
                   "When a call is not admissible, prefer the nearest safe version over a flat refusal.",
                   "Escalate the gravest steps to people, with approval bound to the exact call."],
        "now": "Admit, modify, escalate and deny for state that only grows; a halting backup; a reserve check; "
               "approvals bound to an exact call; a property test of invariance.",
        "next": "Multi-step reachability; obligations and compensation; state that can shrink as well as grow; "
                "substituting an alternative call.",
    },
    "M3": {
        "tagline": "A safe agent that does nothing useful has still been defeated.",
        "question": "A filter that guarantees only safety can be beaten without ever firing: persuade the agent to "
                    "stall. Can the delay an attacker causes be bounded, and can denial be told apart from caution?",
        "why": "Denial is an attack in its own right. Operators need to know whether a task failed because the "
               "filter was strict, or because something inside the safe envelope was steering the agent nowhere.",
        "design": ["Attach a notion of progress to the task, alongside the notion of safety.",
                   "Split denial into the part the filter causes and the part that happens inside the safe envelope.",
                   "Keep a reserve so that honest work is not starved by what came before it.",
                   "Raise an alarm when progress stalls beyond what honest operation explains."],
        "now": "The decomposition of denial into a filter part and an envelope part, with exact bounds on the "
               "measured rates; the reserve mechanism in the filter.",
        "next": "Any bound on denial that holds before the run, not only after it.",
    },
    "M4": {
        "tagline": "Detectors are useful and unreliable. What may a filter safely do with one?",
        "question": "Injection detectors miss adaptive attacks and drift when the environment changes. This module "
                    "does not build a better detector; it asks how much trust a filter can place in an imperfect one.",
        "why": "Turning a detector's verdict straight into permission makes the detector the weakest link. "
               "Ignoring detectors entirely throws away usefulness.",
        "design": ["Treat a detector's clearance as spending from a small, capped budget rather than as proof.",
                   "Tighten the safe set where the detector is weak and relax it where it is strong.",
                   "Account for the budget across steps, so many small clearances cannot add up unseen."],
        "now": "Clearing a label spends a capped residual budget, with a simple union-bound account.",
        "next": "Miss-rate bounds that stay valid against an adaptive attacker; control of drift.",
    },
    "M5": {
        "tagline": "A filter is only as good as its rules, and rules are written by people.",
        "question": "Policies start as prose. How can they become formal safe sets without silent translation "
                    "errors, and stay traceable to the requirement each clause serves?",
        "why": "When a rule is mistranslated, nothing fails loudly; the filter simply enforces the wrong thing. "
               "Auditors also need to see which requirement each enforced clause comes from.",
        "design": ["Compile a small, decidable policy language into the filter's safe set.",
                   "Reject what is not understood: an unknown section is an error, never a default.",
                   "Check every compiled policy for emptiness and internal consistency.",
                   "Name each clause, so a refusal can say which rule it enforced."],
        "now": "Caps, denied flows, approvals and approval quorums; clause names on violations; a non-emptiness "
               "check; unknown sections rejected.",
        "next": "Natural-language policy input; a trace from clauses to regulatory requirements; solver-backed "
                "clauses.",
    },
    "M6": {
        "tagline": "A defence tested only on static suites has proved very little.",
        "question": "How should a filter be attacked, by someone who knows it is there, so that defences which "
                    "look alike on today's benchmarks can be told apart?",
        "why": "Existing suites mostly test whether a model follows an injected instruction. System-level "
               "defences fail differently: through sequences of individually harmless calls, through a wrong "
               "model of the tools, or by being pushed into uselessness.",
        "design": ["Report four numbers together: benign utility, utility under attack, attack success, denial.",
                   "Attack the filter itself, not only the model behind it.",
                   "Include attacks that stay inside the rules and attacks on usefulness.",
                   "State exact statistical bounds, and report zero counts as upper bounds."],
        "now": "Two toy environments, a scripted agent, nine scripted attacks in three families, and a "
               "four-number campaign with attack success by family. All results from it are labelled toy.",
        "next": "Public agent benchmarks, language-model agents, attackers that adapt to the filter, and "
                "held-out attack families.",
    },
    "M7": {
        "tagline": "Agents are starting to pay. Payment protocols secure the transfer, not the decision.",
        "question": "Can a filter hold cumulative limits over everything a payment agent does, and keep "
                    "irreversible transfers behind fresh authorisation, while legitimate payments still go through?",
        "why": "Money moved is often money gone. Per-transaction checks miss harm that is spread across many "
               "small transactions, each of which looks acceptable alone.",
        "design": ["Track cumulative quantities across a whole session, not one call at a time.",
                   "Treat irreversibility as a property of the action that changes what approval it needs.",
                   "Keep the agent useful: measure completed legitimate payments beside prevented harm."],
        "now": "An illustrative policy and tool set.",
        "next": "Irreversibility specific to each payment rail; consistency with payment mandates; a real "
                "policy pack.",
    },
    "M8": {
        "tagline": "Response actions change the organisation. They deserve the care given to any actuator.",
        "question": "Security teams are beginning to let agents act on alerts: isolate a machine, block an "
                    "address, disable an account. How should automated response be limited so that a mistaken or "
                    "misled agent cannot do disproportionate harm to the organisation it protects?",
        "why": "The information that drives a response is partly produced by the adversary, and some responses "
               "are hard to undo. A defence that can be turned against its owner is a liability.",
        "design": ["Declare, in advance, how much of an estate automated response may touch at once.",
                   "Take the importance of each asset from the defender's own inventory.",
                   "Keep people in the loop for the gravest and least reversible steps."],
        "now": "A filter for response actions, a simulated company of 300 machines with a separate checker, five "
               "other defences to compare with, scripted attacks that rerun exactly, and the outcome of every "
               "episode with three commercial language models.",
        "next": "A real estate, analysts who make mistakes, isolations that expire, and a defence for the agent's "
                "verdict itself, which the filter does not protect.",
    },
    "M9": {
        "tagline": "Agents reach tools and each other through protocols. That is where a filter can stand.",
        "question": "Can a gateway enforce limits over sequences of calls that span several tool servers, where "
                    "no single server can see the whole picture?",
        "why": "Today's gateways allow or deny one call at a time. Harm that is assembled across servers, or "
               "carried in what a tool says about itself, passes straight through such checks.",
        "design": ["Place the sequence-level filter at the protocol gateway.",
                   "Keep state across servers, so cross-server flows can be limited.",
                   "Treat what a tool declares about itself as untrusted, and notice when a tool changes."],
        "now": "Nothing in the repository yet.",
        "next": "Gateway middleware.",
    },
    "M10": {
        "tagline": "When a language model plans for machines, staying safe is not enough. The mission must also finish.",
        "question": "Can a filter between a language-model planner and a fleet of aircraft keep them inside their corridors "
                    "and still finish the mission on time, whatever the planner has been told?",
        "why": "A safety filter stops unsafe commands. It does not stop a forged message that tells every aircraft to wait. "
               "The fleet stays perfectly safe and the mission fails. Civil applications only.",
        "design": ["Check each command against a physical model, not against the planner's own account.",
                   "Treat the deadline as a limit like a wall: keep a trusted controller able to finish after every command.",
                   "Change a command only as far as needed, so an honest planner keeps its freedom.",
                   "State the wind and navigation errors the guarantee allows for, and show what happens beyond them."],
        "now": "A corridor filter and a deadline rule, a simulator of a fleet in wind with wrong position estimates, simpler defences "
               "and ten watchdogs to compare with, a campaign that reruns exactly, and the outcome of every recorded "
               "mission with scripted attackers and three open-weight language models. All of it is simulation.",
        "next": "Shared airspace, obstacles, a richer aircraft model, real flights, and the bridge to the flight filter of "
                "RobustUAVs.ai.",
    },
    "M11": {
        "tagline": "Buyers, auditors and insurers need a number with a meaning.",
        "question": "Can the evidence a filter produces be turned into a stated upper bound on the chance of a "
                    "prohibited action, or of failure under attack, with the assumptions written beside it?",
        "why": "A claim of safety that cannot be audited is marketing. A bound that is valid, with a list of "
               "what it assumes, is something a third party can check and price.",
        "design": ["Report utility, attack success and denial together, with exact intervals.",
                   "State zero-violation results as upper bounds, never as proof of impossibility.",
                   "Attach to every figure the threat model and assumptions it rests on."],
        "now": "The four-number evidence report with exact binomial intervals.",
        "next": "A risk score. The scoring engine itself is not part of the open repository.",
    },
    "M12": {
        "tagline": "Safety does not compose for free.",
        "question": "When agents delegate to one another, each may stay within its own limits while the team as a "
                    "whole does not. What must each agent promise so that the system stays safe?",
        "why": "Deployments are moving from single agents to teams. One agent's permitted output can become "
               "another's harmful input, and a compromised agent should be able to do only bounded damage.",
        "design": ["Give each agent a contract: if its inputs stay within an assumption, its effects stay within "
                   "a guarantee.",
                   "Split shared budgets between agents and check the split against the system-wide cap.",
                   "Limit what a compromised agent can spend on behalf of the others."],
        "now": "An additive budget split, checked against the system cap.",
        "next": "Flows and approvals across agents; delegation tokens.",
    },
}
