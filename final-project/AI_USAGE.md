# How AI Tools Were Used

AI assistants were used as a drafting, debugging, and review aid during this
project. Their output was treated as a proposal: code was run locally, figures
and map interactions were reviewed in the dashboard, and every published metric
was traced back to a script or generated data file before it was kept.

| Area | How AI tools were used | Where to verify |
| --- | --- | --- |
| Debugging Python and Dash issues | Diagnosing import/runtime errors, callback/component issues, and filter edge cases; proposing fixes that were applied and retested | `app.py`, `src/charts.py`, `src/prepare_data.py`; live app and `/healthz` route checks |
| Improving visuals | Iterating on chart readability, labels, color semantics, responsive layout, and field-map controls | `assets/style.css`, `src/charts.py`; dashboard tabs **Exploratory Visualizations**, **Weather & Climate**, and **Field Map** |
| Explaining geospatial workflows | Clarifying AgFiniti point-in-polygon allocation in EPSG:32615, field boundary joins, GeoJSON hover fields, and soil/weather spatial joins | `src/prepare_2026_ops.py`, `src/prepare_data.py`, `README.md` methodology, and `data/field_boundaries.geojson` |
| Improving structure and layout | Organizing the dashboard into tabs, separating chart builders from preparation scripts, and keeping reusable skill packaging and runtime data separate | `app.py`, `src/`, `assets/`, `README.md`, and the skill package at `skill/row-crop-intelligence/` |
| Generating alternative analytical ideas | Proposing candidate indicators and comparisons — Crop Stress Indicator, rotation risk, soil pH target band, yield-vs-crop-average, and rule-based field suggestions — which were kept only after formulas, thresholds, and missing-data handling were made explicit | `README.md` methodology, `src/prepare_data.py`, `src/charts.py`, and `app.py` (`_suggestion_findings`) |
| Documentation and decision-support copy | Drafting README sections, workflow guides, and field-suggestion explanations; all numbers were cross-checked against generated outputs and source data | `README.md`, `AI_USAGE.md`, and the generated `data/dashboard_summary.json` / `data/dashboard_fields.csv` |

## How to verify

- Numerical claims in the README come from the generated extracts in `data/`
  and can be rebuilt with the scripts in `src/`.
- Dashboard behavior — tab loading, filters, Field Map year switching,
  hover/side panel, and Field Suggestions — was reviewed in a browser and
  against the checklist in the reusable skill guide.
- Python syntax checks pass for the app, preparation scripts, and reusable
  skill package; the dashboard and `/healthz` route were checked locally and
  live.
- Scores and suggestions are deterministic formulas/rules, not AI predictions;
  thresholds are documented as expert decision-support choices and are not
  fitted parameters.

## Limitations

AI tools can produce plausible but incorrect code or interpretations. Human
review, local execution, and sample outputs were required; Field Suggestions
are scouting prompts, not agronomic prescriptions.
