# Row Crop Intelligence Dashboard

A reusable Dash + Plotly decision-support dashboard for a multi-field row-crop
farm. The reference build covers all 40 Hibler Farms fields and combines field
boundaries, SSURGO soil, NASA POWER weather (2021–2025), USDA CDL rotation
history, Sentinel-2 NDVI where available, and actual 2026 AgFiniti field
operations and harvest outcomes.

## What it shows

- **Overview** — decision brief, watchlist, healthy core, 2026 season snapshot,
  health–stress matrix, and recommended actions.
- **2026 Season** — crop/yield maps, corn/soybean yield ranking, operation
  timeline, fall NH3 chart, and 40-field operations table.
- **Exploratory Visualizations** — **Field Ranking Comparisons** (soil health
  with Crop Stress Indicator overlay) and **Soil pH Distribution**.
- **Geospatial Maps** — soil-health and environmental-stress maps.
- **Field Map** — filter all 40 fields by year (2021–2026), crop, acres, and
  2026 planting/harvest dates and dry yield; rainfall in hover/side panel.
- **Weather & Climate** — per-year 2021–2025 rainfall and growing-season GDD
  small multiples, year summary cards, and annual table.
- **Soil & Sustainability** — Crop Stress Indicator components and weights.
- **Field Explorer** — per-field profile, rotation chips, observed NDVI,
  **Field Suggestions** with a field filter, and the portfolio table.
- **Methods & Notes** — data sources, 2026 AgFiniti rules, formulas, and
  limitations.

## Files

- [GUIDE.md](GUIDE.md) — workflow, data contract, run/build commands,
  dependencies, and review checklist.
- [AGENTS.md](AGENTS.md) — local edit scope, runtime data rules, and validation.
- `requirements.txt` — dashboard runtime dependencies.
- `requirements-prep.txt` — geospatial dependencies for the data-refresh scripts.
- `app.py`, `assets/style.css`, `src/` — dashboard implementation and prep
  scripts (no runtime data).

## Quick start

```bash
SKILL_DIR=/home/coder/workspace/final-project/skill/row-crop-intelligence
VENV=/home/coder/workspace/final-project/.venv
DATA=/home/coder/workspace/final-project/data

"$VENV/bin/pip" install -r "$SKILL_DIR/requirements.txt"
cd "$SKILL_DIR"
ROW_CROP_DASHBOARD_DATA="$DATA" "$VENV/bin/python" app.py
# open http://127.0.0.1:8050
```

Production:

```bash
ROW_CROP_DASHBOARD_DATA="$DATA" \
  "$VENV/bin/gunicorn" --workers 2 --bind 127.0.0.1:8050 app:server
```

All data stays outside the skill checkout under `ROW_CROP_DASHBOARD_DATA` (or
the farm runtime tree). See [GUIDE.md](GUIDE.md) for the full data contract,
the data-rebuild commands, and environment variables.
