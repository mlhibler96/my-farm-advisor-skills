# Local Instructions

## Purpose

This folder owns the row-crop-intelligence dashboard workflow: the Dash
application, Plotly figure builders, and data-preparation scripts that turn
canonical farm runtime data into compact dashboard extracts.

## Safe edit scope

Edits should stay in this folder and its children unless the user explicitly
asks for a broader Final Project change. Do not change the parent dashboard app,
README, or runtime data from a skill task unless explicitly requested.

## Read nearby docs first

Read `GUIDE.md` first for the data contract, environment variables, run
commands, and review checklist. Read `README.md` for the compact overview and
`src/paths.py` before changing path defaults. For project context, read
`../../README.md` and `../../AI_USAGE.md`.

## Runtime contract

- Dashboard data and prepared extracts live outside the skill checkout under
  `ROW_CROP_DASHBOARD_DATA` (recommended runtime location:
  `${DATA_PIPELINE_DATA_ROOT}/data-pipeline/growers/<grower>/farms/<farm>/derived/dashboards/row-crop-intelligence/`).
  Never commit `data/`, `raw_data/`, `.env`, logs, or generated outputs.
- Raw AgFiniti operation `.zip` exports are runtime uploads under
  `ROW_CROP_DASHBOARD_OPS_SOURCE`; they are never copied into the skill tree.
- Preparation scripts resolve paths through `src/paths.py` and accept overrides
  via environment variables. Keep defaults documented in `GUIDE.md` in sync.
- `app.py` reads `ROW_CROP_DASHBOARD_DATA` and refuses to start with a short,
  explicit missing-file message instead of failing deep in a callback.
- `DASHBOARD_PASSWORD` enables Basic Auth; credentials belong in the shell
  environment or a gitignored local file, never in Git.

## Local validation

```bash
# from the final-project root: syntax check without writing bytecode
python3 - <<'PY'
from pathlib import Path
for p in Path('skill/row-crop-intelligence').rglob('*.py'):
    compile(p.read_text(), str(p), 'exec')
print('python syntax ok')
PY

# live app check against existing compact data
cd skill/row-crop-intelligence
ROW_CROP_DASHBOARD_DATA=/home/coder/workspace/final-project/data \
  /home/coder/workspace/final-project/.venv/bin/python app.py
```

Then open the app and run the review checklist in `GUIDE.md`.

## Operational gotchas

- **Do not commit grower data.** `final-project/data/` is a workspace runtime
  directory; the skill reference must stay data-free.
- **Keep the app-year logic explicit.** The Field Map allows historical years
  2021–2025 for crop history only; planting/harvest dates and dry yield apply
  to 2026 only. Rainfall is shown in hover/side panel, not as a filter.
- **Field Suggestions are rules, not prescriptions.** Keep the
  confirm-with-soil-test/agronomist disclaimer and the transparent thresholds
  in `_suggestion_findings`.
- **Weather small multiples use shared y-axes.** Keep one small chart per year
  for 2021–2025 so year-to-year rainfall and GDD are directly comparable.
- **Gunicorn/Flask auth.** `/healthz` must remain unauthenticated; everything
  else is protected when `DASHBOARD_PASSWORD` is set.

## Local-delta-only reminder

Keep this file focused on the skill package's own runtime contract and checks.
Repository/workspace-wide policies live in the parent Final Project docs.
