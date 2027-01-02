"""The module registry: one uniform envelope per research module.

Same pattern as the model registries of RobustIDPS.ai and RobustUAVs.ai: the
client renders whatever is declared here and never special-cases a module.
``status`` is deliberately blunt, because a page that implies a capability the
code does not have is worse than no page:

    tested   implemented, with recorded experiments that can be rerun or recounted
    lite     a restricted fragment is implemented and tested
    seed     bookkeeping or an example exists; the research result does not
    planned  nothing in this repository yet
"""
from __future__ import annotations

REGISTRY: list[dict] = [
    {"id": "M1", "name": "Effect abstractions", "group": "core", "package": "rap.effect_model", "status": "seed"},
    {"id": "M2", "name": "Predictive safety filter", "group": "core", "package": "rap.filter", "status": "lite"},
    {"id": "M3", "name": "Liveness budget", "group": "core", "package": "rap.liveness", "status": "seed"},
    {"id": "M4", "name": "Detector-coupled filtering", "group": "assurance", "package": "rap.detector_gate", "status": "seed"},
    {"id": "M5", "name": "Policy compiler", "group": "assurance", "package": "rap.compile", "status": "lite"},
    {"id": "M6", "name": "FilterBreak", "group": "assurance", "package": "filterbreak", "status": "seed"},
    {"id": "M7", "name": "Banking and payments", "group": "vertical", "package": "examples/policies/banking_seed", "status": "seed"},
    {"id": "M8", "name": "SOC / IDPS response", "group": "vertical", "package": "research/soc-response", "status": "tested"},
    {"id": "M9", "name": "MCP / A2A gateway", "group": "vertical", "package": None, "status": "planned"},
    {"id": "M10", "name": "Physical AI (civil)", "group": "vertical", "package": "research/flight-deadline", "status": "tested"},
    {"id": "M11", "name": "Evidence report", "group": "assurance", "package": "rap.evidence", "status": "seed"},
    {"id": "M12", "name": "Multi-agent contracts", "group": "composition", "package": "rap.contracts", "status": "seed"},
]


def by_id(module_id: str) -> dict | None:
    return next((m for m in REGISTRY if m["id"].lower() == module_id.lower()), None)
