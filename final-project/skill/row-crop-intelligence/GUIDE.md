---
name: row-crop-intelligence
description: Build and run a multi-tab Dash/Plotly row-crop intelligence dashboard from farm boundaries, soil, weather, rotation, imagery, and field-operation data
version: 1.0.0
tags: [dashboard, dash, plotly, decision-support, soil, weather, rotation, field-map]
---

# Workflow: row-crop-intelligence

## Description

Turn a farm's runtime tables and compact dashboard extracts into an interactive
decision-support dashboard. The reference implementation covers **all 40 Hibler
Farms fields** and has nine tabs:

1. **Overview** — decision brief, watchlist, healthy core, 2026 snapshot,
   health–stress matrix, recommended actions.
2. **2026 Season** — actual AgFiniti planting/seeding/harvest/NH3 operations,
   crop and yield maps, yield ranking, operation timeline, and field table.
3. **Exploratory Visualizations** — **Field Ranking Comparisons** (soil health
   ranked bars coloured by 2026 crop with Crop Stress Indicator diamonds) and
   **Soil pH Distribution** (histogram with a 6.0–6.8 target band and hover
   field lists).
4. **Geospatial Maps** — soil-health and environmental-stress maps over all 40
   field polygons.
5. **Field Map** — filter all 40 fields by year (2021–2026) and crop, plus
   acreage and (2026 only) planting date, harvest date, and dry yield; rainfall
   is shown in hover and the side panel, with a live crop legend and
   fields-in-view list.
6. **Weather & Climate** — 2×5 per-year 2021–2025 small multiples (monthly
   rainfall with 5-year median, cumulative growing-season GDD), mean metrics,
   year summary cards, and annual farm-average table.
7. **Soil & Sustainability** — Crop Stress Indicator formula, weights, component
   ranking, and sustainability indicators.
8. **Field Explorer** — per-field profile, 2021–2026 rotation chips, observed
   NDVI where available, **Field Suggestions** rule-based cards with their own
   field filter, and the sortable/filterable portfolio table.
9. **Methods & Notes** — data sources, operation-allocation rules, formulas,
   and limitations.

The dashboard is deliberately transparent: every score is a documented rule,
every map uses the same field boundaries, and missing data (for example NDVI on
37 of 40 fields or 2026 harvest logs on 4 of 40) is shown as missing rather than
imputed.

## When to use this workflow

- A grower has a canonical My Farm Advisor farm tree (boundaries, soil, weather,
  crop history, optional NDVI) and wants a browser dashboard rather than static
  figures.
- Field operations exports (for example AgFiniti planting, seeding, harvest,
  and dry-fertilizer shapefiles) need to be spatially assigned to field
  boundaries and combined with 2026 harvest outcomes.
- A reviewer wants one page that connects exploratory comparisons, geospatial
  maps, year-by-year weather, and per-field scouting suggestions.
- You need a reusable starting point for another multi-field row-crop farm.

Do not use this workflow to commit grower data. It is a presentation/decision
layer over compact runtime extracts; raw zips, imagery, and generated outputs
stay in the external data directory.

## Structure

```text
final-project/skill/row-crop-intelligence/
├── GUIDE.md                 # this workflow guide
├── README.md                # compact overview and quick start
├── AGENTS.md                # local guardrails and validation notes
├── requirements.txt         # dashboard runtime pins
├── requirements-prep.txt    # geospatial deps for data-refresh scripts
├── app.py                   # Dash layout, tabs, callbacks, field map, suggestions
├── assets/
│   └── style.css            # visual system and responsive layout
└── src/
    ├── paths.py             # environment-driven runtime/data path resolution
    ├── charts.py            # Plotly figure builders
    ├── prepare_data.py      # scores + compact dashboard extracts
    ├── prepare_2026_ops.py  # spatial allocation of 2026 AgFiniti zips
    ├── fetch_soil.py        # SSURGO horizons via Soil Data Access
    ├── fetch_restrictions.py# SSURGO corestrictions
    └── build_ndvi_series.py # mean in-field NDVI for observed fields
```

No `data/`, `raw_data/`, or `.venv/` directory belongs in the skill checkout.

## Data contract

The app reads compact dashboard-ready files from `ROW_CROP_DASHBOARD_DATA`
(default: `./data` next to `app.py` for local reference runs):

| File | Purpose |
| --- | --- |
| `dashboard_fields.csv` | one row per field with soil, weather, rotation, stress, 2026 ops, and NDVI summary columns |
| `dashboard_summary.json` | KPI totals and 2026 season summary |
| `field_boundaries.geojson` | field polygons enriched with hover properties |
| `field_crops_2021_2026.csv` | per-field-year dominant crop, source, and CDL purity |
| `weather_monthly.csv`, `weather_yearly.csv` | farm-average monthly and yearly weather |
| `ndvi_timeseries.csv` | scene-level mean NDVI for observed fields (may be empty for none) |
| `operations_2026.csv`, `operations_2026_excluded.csv` | allocated 2026 operation rows and exclusions |
| `field_2026_summary.csv` | intermediate 2026 quick-check / provenance table (input to `prepare_data.py`) |

The preparation scripts also expect the following inputs:

- Farm runtime tree at `ROW_CROP_DASHBOARD_FARM_DIR` (default:
  `${DATA_PIPELINE_DATA_ROOT}/data-pipeline/growers/<grower>/farms/<farm>`,
  with `ROW_CROP_GROWER_SLUG=mo-grower` and `ROW_CROP_FARM_SLUG=hibler-farms`):
  - `boundary/field_boundaries.geojson`
  - `derived/tables/<weather table>` (default `hibler_farms_weather_2021_2025.csv`)
  - `derived/tables/<CDL table>` (default `hibler_farms_cdl_2021_2025_full_composition.csv`)
  - `fields/*/satellite/sentinel/manifest.json` for NDVI, where present.
- SSURGO extracts in the dashboard data directory:
  `ssurgo_full_40.csv` and `ssurgo_restrictions_40.csv`.
- AgFiniti operation `.zip` exports under `ROW_CROP_DASHBOARD_OPS_SOURCE` (default
  `<skill>/raw_data/2026_agfiniti`, or passed with `--source`).

Path overrides are documented in `src/paths.py`. For another farm, also override
`ROW_CROP_WEATHER_TABLE`, `ROW_CROP_CDL_TABLE`, and `ROW_CROP_DASHBOARD_LABEL`,
then update Hibler-specific labels and the 2026 table-year assumptions in
`app.py` / `prepare_*.py`.

## Dependencies

Dashboard runtime (`requirements.txt`):

- `dash==4.5.2`, `plotly==7.2.0`, `pandas==3.1.2`, `gunicorn==27.0.1`
- `numpy>=2.0`, `scipy>=1.14`, `requests>=2.31`

Data-refresh scripts (`requirements-prep.txt`):

- `geopandas`, `fiona`, `pyproj`, `shapely`, `rasterio` plus pandas/numpy/requests
- Alternatively run the refresh scripts with the My Farm Advisor data-pipeline
  runtime venv, which already provides this stack and the optional geospatial
  providers. `src/prepare_data.py` needs only pandas and numpy.

## Run the dashboard

Use an external virtual environment so no `.venv/` lands in the skill checkout:

```bash
SKILL_DIR=/home/coder/workspace/final-project/skill/row-crop-intelligence
VENV=/home/coder/workspace/final-project/.venv
DATA=/home/coder/workspace/final-project/data

# first time only (or reuse the final-project venv)
python3 -m venv "$VENV"
"$VENV/bin/pip" install -r "$SKILL_DIR/requirements.txt"

cd "$SKILL_DIR"
ROW_CROP_DASHBOARD_DATA="$DATA" "$VENV/bin/python" app.py
# open http://127.0.0.1:8050
```

Production WSGI server:

```bash
cd "$SKILL_DIR"
ROW_CROP_DASHBOARD_DATA="$DATA" \
  "$VENV/bin/gunicorn" --workers 2 --bind 127.0.0.1:8050 app:server
```

Password protection is enabled whenever `DASHBOARD_PASSWORD` is set
(`DASHBOARD_USERNAME` defaults to `hibler`). Prefer exporting credentials in the
shell or a gitignored local env file; never commit `.env`. `/healthz` stays
unauthenticated for uptime checks.

## Build the data from a farm runtime tree

Set explicit paths first:

```bash
SKILL_DIR=/home/coder/workspace/final-project/skill/row-crop-intelligence
PREP_PY=/home/coder/my-farm-advisor-runtime/data-pipeline/.venv/bin/python
DATA=/abs/path/to/runtime/dashboard-data
export DATA_PIPELINE_DATA_ROOT=/abs/path/to/my-farm-advisor-runtime
export ROW_CROP_DASHBOARD_DATA="$DATA"
export ROW_CROP_DASHBOARD_FARM_DIR="${DATA_PIPELINE_DATA_ROOT}/data-pipeline/growers/mo-grower/farms/hibler-farms"
export ROW_CROP_DASHBOARD_OPS_SOURCE=/abs/path/to/2026_agfiniti_zips
```

1. **Seed boundaries** (needed by the operation allocator):

   ```bash
   mkdir -p "$DATA"
   cp "${ROW_CROP_DASHBOARD_FARM_DIR}/boundary/field_boundaries.geojson" \
      "$DATA/field_boundaries.geojson"
   ```

2. **Fetch soil, restrictions, and NDVI** (network required; skip if already
   present):

   ```bash
   cd "$SKILL_DIR"
   "$PREP_PY" src/fetch_soil.py
   "$PREP_PY" src/fetch_restrictions.py
   "$PREP_PY" src/build_ndvi_series.py
   ```

3. **Allocate 2026 AgFiniti operation logs** (geopandas required; raw zips stay
   in the runtime directory):

   ```bash
   "$PREP_PY" src/prepare_2026_ops.py --source "$ROW_CROP_DASHBOARD_OPS_SOURCE"
   ```

4. **Build compact extracts, scores, GeoJSON, and summary**:

   ```bash
   "$PREP_PY" src/prepare_data.py
   ```

5. **Verify and run**:

   ```bash
   ROW_CROP_DASHBOARD_DATA="$DATA" "$PREP_PY" -m py_compile app.py src/*.py
   ROW_CROP_DASHBOARD_DATA="$DATA" /home/coder/workspace/final-project/.venv/bin/python app.py
   ```

`prepare_2026_ops.py` can fall back to `/tmp/opencode/uploads/*/*.zip` when the
configured source is absent. It spatially assigns points to the field polygons
in EPSG:32615, overrides conflicting AgFiniti field labels, and records
exclusions. Treat its 2026 file names and date windows as the reference
schedule; change them explicitly when preparing a different operation year.

## Review checklist

Before sharing a dashboard build:

1. Every tab loads without callback errors; the global KPI band shows the
   correct field count, acreage, and coverage labels.
2. Exploratory Visualizations shows both **Field Ranking Comparisons** and
   **Soil pH Distribution**; hovering pH bars lists the right fields.
3. Geospatial Maps still show the soil-health and stress maps over all fields.
4. Field Map switches 2026 → 2025 (dates/yield disabled or ignored for history
   years), crop and acreage filters work, hover/side panel show rainfall, and
   the crop legend matches the fields in view.
5. Weather & Climate renders five year columns for 2021–2025 and the year cards
   match the annual table.
6. Field Explorer shows the 2021–2026 rotation sequence and 2026 tiles;
   **Field Suggestions** filters to a single field and all cards carry the
   confirm-with-soil-test/agronomist caveat.
7. No runtime data, raw zips, `.env`, logs, or generated outputs are staged in
   the skill repository.

## Limitations

- Weather spatial resolution is coarse (two grid cells for the 40-field
  reference farm), so field-level climate differences are small.
- NDVI covers 3 of 40 fields and is excluded from the farm-wide Crop Stress
  Indicator; 2026 harvest logs are usable for 36 of 40 fields.
- Soil aggregation is approximate SSURGO component/horizon weighting; index
  weights and thresholds are transparent expert choices, not fitted parameters.
- Field Suggestions are deterministic rules from dashboard data, not a
  prescription or yield forecast.
