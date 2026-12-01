# Local Instructions — field-year-dashboard

## Purpose

This folder owns the one-field, one-year dashboard workflow: the prototype
dashboard and the all-years NDVI strip generated from data the pipeline already
materialised.

## Safe edit scope

Edits stay in this folder and in the files it owns under `../src/scripts/`
(`reporting/generate_field_year_dashboard.py`, `lib/field_events.py`,
`lib/drought.py`, and their smoke tests). Do not change
sibling pipeline steps, parent `SKILL.md`, or root policy from this task unless
explicitly requested.

## Read first

1. [`README.md`](README.md) — the selected field, year, and CDL crop for this
   assignment, plus why it was chosen.
2. [`GUIDE.md`](GUIDE.md) — inputs, metric definitions, map-panel contract, and
   the review checklist.
3. `../references/field-map-frame.md` and `../references/basemap.md` before
   changing the map panel.

## Runtime contract

- Read from `${DATA_PIPELINE_DATA_ROOT}/data-pipeline`, never from the checkout.
- Never write into the runtime tree. `--out-dir` is required and explicit.
- The committed gallery lives under `../examples/field-year-dashboard/output/`;
  regenerate it with the same script, inspect it, then commit.
- Keep the field, year, and crop named in `README.md` in sync with whatever the
  examples were rendered from.

## Validation

```bash
# from the repository root
./scripts/validate.sh
```

Smoke test (needs a populated runtime):

```bash
export DATA_PIPELINE_DATA_ROOT=/absolute/path/to/my-farm-advisor-runtime
V="${DATA_PIPELINE_DATA_ROOT}/data-pipeline/.venv/bin/python"
"$V" ../src/scripts/tests/smoke_field_events.py
"$V" ../src/scripts/tests/smoke_drought.py
"$V" ../src/scripts/tests/smoke_field_year_dashboard.py
```

## Figure quality gate

Every regenerated PNG is vision-reviewed against the five-point checklist in
`../../../CONTRIBUTING.md` before commit; record the verdict in the commit
message.
