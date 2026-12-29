# Working in this repository

RobustAgents.ai: predictive safety filters for LLM agents. Read `README.md`,
`docs/architecture.md` and `docs/modules.md` before changing anything.

## Commands

```bash
pip install -e ".[dev]"
pytest -q                          # must pass before every push
python -m filterbreak.campaign     # toy four-number campaigns (payments, SOC)
uvicorn app.main:app --app-dir platform/backend --reload --port 8000
```

## Rules

- **This repository is public.** Never commit internal planning documents,
  proposals, manuscripts under review, pricing, or anything that names
  unpublished work. `.gitignore` blocks `internal/`, `proposals/` and
  `manuscripts/`; keep such material out of other paths too.
- **No claim without evidence.** Report four numbers together (benign utility,
  utility under attack, attack success, denial) with exact binomial bounds.
  State zero-violation results as upper bounds. Label toy results as toy.
- **Statuses stay honest.** When a module changes, update `docs/modules.md` and
  `platform/backend/app/registry.py` together. A registered module must point
  at something that exists; a test enforces this.
- **The `rap` core has no dependencies.** Keep it that way. Platform and test
  dependencies go in the optional extras in `pyproject.toml`.
- **Nothing served is hard-coded.** API endpoints call into `rap`.
- **Unknown input fails closed.** An unknown tool is denied; an unknown policy
  section is an error.
- Licence is Apache-2.0. Vertical policy packs beyond the seeds in
  `examples/policies/` and any risk-score engine do not belong in this
  repository.

## Layout

`rap/` library · `filterbreak/` attack harness · `examples/policies/` seed
policies · `research/` evaluated modules · `site/` public site · `platform/backend/` FastAPI skeleton · `deploy/` · `docs/` · `tests/`

## Build order

1. Benchmark harness for public agent benchmarks with real LLM agents.
2. FilterBreak tracks that attack the filter itself.
3. MCP gateway, then job plane and persistence, then a client.
4. Deployment, following `deploy/README.md`.
