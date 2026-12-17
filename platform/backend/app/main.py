"""RobustAgents.ai control plane (skeleton).

A thin, stateless API over the ``rap`` library: the module registry, the seed
policies, a filter-decision endpoint and the evidence statistics. It follows
the sibling platforms' conventions: nothing served is hard-coded, and every
number comes from a live call into the library.

Run from the repository root:
    uvicorn app.main:app --app-dir platform/backend --reload --port 8000
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:  # run from a checkout without installing
    sys.path.insert(0, str(ROOT))

import rap  # noqa: E402
from rap import EffectModel, PolicyError, SafetyFilter, State, ToolCall, load_policy  # noqa: E402
from rap.evidence import report  # noqa: E402

from . import registry  # noqa: E402

POLICIES = ROOT / "examples" / "policies"

app = FastAPI(title="RobustAgents.ai", version=rap.__version__,
              description="Predictive safety filters for LLM agents.")


def _pack(name: str) -> tuple[EffectModel, "rap.SafeSet"]:
    path = POLICIES / name
    if not name.replace("_", "").isalnum() or not path.is_dir():
        raise HTTPException(404, f"no policy named {name!r}")
    return EffectModel.load(path / "tools.toml"), load_policy(path / "policy.toml")


@app.get("/api/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok", "version": rap.__version__, "modules": len(registry.REGISTRY),
            "policies": sorted(p.name for p in POLICIES.iterdir() if p.is_dir())}


@app.get("/api/modules", tags=["registry"])
def modules() -> dict:
    return {"modules": registry.REGISTRY}


@app.get("/api/modules/{module_id}", tags=["registry"])
def module(module_id: str) -> dict:
    found = registry.by_id(module_id)
    if found is None:
        raise HTTPException(404, "unknown module")
    return found


@app.get("/api/policies/{name}", tags=["policy"])
def policy(name: str) -> dict:
    effects, safe = _pack(name)
    return {"name": safe.name, "caps": dict(safe.caps),
            "denied_flows": sorted(map(list, safe.denied_flows)),
            "authorised_tools": sorted(safe.authorised_tools),
            "quorum": dict(safe.quorum),
            "irreversible_needs_authorisation": safe.irreversible_needs_authorisation,
            "tools": effects.names()}


class Call(BaseModel):
    tool: str
    args: dict = Field(default_factory=dict)


class CheckRequest(BaseModel):
    policy: str
    trace: list[Call] = Field(default_factory=list, max_length=200)
    permissions: list[str] = Field(default_factory=list)
    approvals: list[str] = Field(default_factory=list)
    reserve: list[Call] = Field(default_factory=list, max_length=200)


@app.post("/api/filter/check", tags=["filter"])
def check(req: CheckRequest) -> dict:
    """Replay a trace of proposed calls through the filter and return each decision."""
    try:
        effects, safe = _pack(req.policy)
    except PolicyError as exc:
        raise HTTPException(500, str(exc)) from exc
    flt = SafetyFilter(effects, safe)
    state = State().grant(*req.permissions).authorise(*req.approvals)
    reserve = [ToolCall(c.tool, c.args) for c in req.reserve]
    decisions = []
    for c in req.trace:
        decision = flt.check(state, ToolCall(c.tool, c.args), reserve)
        if decision.executable:
            state = decision.successor
        decisions.append(decision.to_record())
    return {"decisions": decisions, "counters": dict(state.counters), "labels": sorted(state.labels)}


class EvidenceRequest(BaseModel):
    benign_done: int
    benign_n: int
    attacked_done: int
    attacked_n: int
    attack_successes: int
    alpha: float = 0.05


@app.post("/api/evidence/report", tags=["evidence"])
def evidence(req: EvidenceRequest) -> dict:
    try:
        return report(**req.model_dump()).to_dict()
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
