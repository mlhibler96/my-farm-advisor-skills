# Supplementary Dashboard Information

This document consolidates the Final Project overview, dataset description,
dashboard behavior, analytical interpretation, and AI-use documentation for the
**Row Crop Intelligence Data Dashboard — Hibler Farms**. It supplements the main
[`README.md`](README.md) and the reusable skill package under
[`skill/row-crop-intelligence/`](skill/row-crop-intelligence/GUIDE.md).

---

## 1. Project overview

- **Purpose:** Provide a decision-support dashboard for all **40 Hibler Farms
  fields** in Lafayette County, Missouri, combining field boundaries, SSURGO
  soil, NASA POWER weather, USDA CDL crop history, Sentinel-2 NDVI where
  available, and actual 2026 AgFiniti operations and harvest outcomes.
- **Scope:** **40 fields / 1,185.556 acres**.
- **Stack:** Python, Dash, Plotly, pandas, NumPy, SciPy, gunicorn.
- **Live site:** `https://hiblerfarms-dashboard.com` (public, no application
  password; `/healthz` returns `ok`).
- **Main goals:**
  1. Summarize 2026 planting, harvest, yield, wheat seeding, and fall NH3 results.
  2. Compare 40 fields on consistent soil, climate, rotation, and crop-stress metrics.
  3. Show spatial patterns through soil/stress maps and a filterable field map.
  4. Expose year-to-year weather variation through 2021–2025 small multiples.
  5. Turn analysis into transparent scouting prompts and management actions.
  6. Package the dashboard implementation as a reusable skill workflow.

---

## 2. Dataset description

| Layer | Source | Coverage and details |
| --- | --- | --- |
| Field boundaries and acreage | Hibler Farms runtime `field_boundaries.geojson` | 40/40 fields, 1,185.556 ac |
| 2026 field operations | 119 AgFiniti exports: 118 operation shapefiles (Planting, Seeding, Grain Harvest, Fertilizing — Dry) plus 1 boundary polygon | Spatial point-in-polygon allocation in EPSG:32615; 40/40 have spring planting/seeding, 36/40 have usable harvest, 18 have fall NH3 |
| Crop rotation and purity | USDA CDL 2021–2025 full composition table + 2026 AgFiniti planting/seeding crop | 40/40 fields, six years (2021–2026); 2026 is not yet in USDA CDL |
| Daily weather | NASA POWER 2021–2025 (`hibler_farms_weather_2021_2025.csv`) | 40/40 fields, 1,826 days; 40 fields fall into 2 nearby grid cells |
| Soil properties | USDA NRCS SSURGO via Soil Data Access (horizons + corestrictions) | 40/40 fields, 1,948 horizon rows; topsoil weighted over 0–30 cm, root-zone AWC over 0–100 cm |
| Crop health | Sentinel-2 NDVI rasters and scene manifests | 3/40 fields (`12ac-kev`, `14ac`, `50ac-bttms`), 127 scenes, 2021–2025 |
| Compact dashboard extracts | Runtime `data/` directory | `dashboard_fields.csv`, `dashboard_summary.json`, `field_boundaries.geojson`, `field_crops_2021_2026.csv`, `weather_monthly.csv`, `weather_yearly.csv`, `ndvi_timeseries.csv`, `operations_2026.csv`, `operations_2026_excluded.csv`, plus soil/NDVI source extracts |

**Important data boundaries and limitations**

- 2026 harvest data covers **36/40 fields**; `12ac-flot`, `20ac-bighouse`,
  `35ac-flot`, and `back-38ac-bighouse` lack usable 2026 harvest yield and are
  not imputed.
- 2026 weather is not in the climate layer; soil/weather indices and climate
  stress use 2021–2025 NASA POWER means.
- NDVI is observed for only **3/40 fields** and is excluded from the 40-field
  Crop Stress Indicator.
- All 40 fields share only **2 NASA POWER grid cells**, so field-level climate
  differences are small; interannual weather differences are much larger.
- 2026 dry-fertilizer logs contain only **18 fall NH3** operations, not a
  complete nutrient budget.
- SSURGO values are component/horizon-weighted approximations, not in-field
  sensor measurements.
- Compact runtime extracts and raw uploads stay outside Git in the workspace
  (`data/` and `raw_data/`); the repository carries the code and docs needed to
  rebuild them.

---

## 3. Dashboard explanation

The dashboard is organized into **nine tabs**:

1. **Overview** — decision brief, watchlist, healthy core, 2026 season snapshot,
   health–stress matrix, and recommended actions.
2. **2026 Season** — actual AgFiniti operations: crop map, planting/seeding
   dates, hybrid/variety, harvest dates, dry-yield map, corn/soybean yield
   ranking, operation timeline, fall NH3 chart, and 40-field table.
3. **Exploratory Visualizations** — **Field Ranking Comparisons** (40 fields
   sorted by soil health, bars colored by 2026 crop, Crop Stress Indicator
   diamonds overlaid) and **Soil pH Distribution** (histogram with the 6.0–6.8
   target band, median line, and hover field lists).
4. **Geospatial Maps** — soil-health map and environmental-stress map over all
   40 field polygons.
5. **Field Map** — interactive map of all 40 fields filterable by year
   **2021–2026**, crop, and acres; for 2026 only, also by planting date,
   harvest date, and dry yield. Crop-colored polygons, crop legend, rainfall in
   hover/side panel, and a fields-in-view list are included.
6. **Weather & Climate** — 2×5 per-year small multiples for 2021–2025 (monthly
   rainfall with 5-year median, cumulative growing-season GDD), mean metric
   tiles, year summary cards, and annual farm-average table.
7. **Soil & Sustainability** — Crop Stress Indicator definition, weights,
   field ranking with component contributions, and sustainability indicators.
8. **Field Explorer** — per-field dropdown profile with 2021–2026 rotation
   chips, 2026 planting/harvest/yield/fertility tiles, observed NDVI where
   available, **Field Suggestions** cards with their own field filter, and a
   sortable/filterable 40-field portfolio table.
9. **Methods & Notes** — data sources, 2026 AgFiniti rules and exclusions,
   formulas, and limitations.

**Core scoring logic**

- **Soil Health Score (0–100, higher = healthier):** organic matter 25%, pH
  20%, topsoil AWC 20%, CEC 10%, drainage 15%, restrictive layer ≤100 cm 10%.
- **Climate Stress:** `0.50 × heat stress + 0.50 × moisture stress`, using
  Apr–Oct days with Tmax ≥32 °C, rainfall deficit against an 800 mm baseline,
  and longest dry spell.
- **Environmental Stress Index:** `0.50 × climate stress + 0.50 × soil
  limitation`, where soil limitation is `100 − soil health`.
- **Crop Stress Indicator (CSI):** `0.40 × climate stress + 0.35 × soil
  limitation + 0.25 × rotation risk`.
- **Rotation risk:** `100 × repeated consecutive crop pairs / 5` over
  2021–2026; 100 = same crop all six years, 0 = alternated every year.
- **Field Suggestions:** deterministic, transparent rules using pH, organic
  matter, drainage, restrictive layer, root-zone AWC, rotation risk, and 2026
  yield vs. crop average. They are scouting prompts with a
  confirm-with-soil-test/agronomist disclaimer, not prescriptions.

**How to run and verify**

- Local app from the Final Project root:
  `.venv/bin/python app.py` → `http://127.0.0.1:8050`.
- Production: `.venv/bin/gunicorn --workers 2 --bind 127.0.0.1:8050 app:server`.
- Reusable skill package: `skill/row-crop-intelligence/` with `app.py`,
  `src/`, `assets/style.css`, `requirements.txt`, `requirements-prep.txt`,
  `GUIDE.md`, `README.md`, and `AGENTS.md`.
- Verification checks: app syntax/import checks, dashboard tab/filter review,
  `/healthz` and `/_dash-layout` route checks, and numeric cross-checks against
  `data/dashboard_summary.json` and `data/dashboard_fields.csv`.

---

## 4. Analytical interpretation

### Observed patterns and 2026 outcomes

- **Scale and completeness:** 40 fields / 1,185.556 acres; boundaries, CDL
  2021–2025, weather, soil, and 2026 spring operations cover 40/40 fields;
  2026 usable harvest covers 36/40 fields (1,048.1 harvested acres).
- **2026 crop mix:** 21 corn fields and 19 soybean fields. Corn planting ran
  Apr 9–May 9; soybean planting ran May 4–14. Five corn hybrids and five
  soybean varieties were logged.
- **2026 dry yields:** corn averaged **165.4 bu/ac** across 17 harvested fields
  (range 124.8–195.7; 75,383 bu); soybeans averaged **50.6 bu/ac** across 19
  fields (range 33.5–65.0; 29,946 bu). Total dry production was **105,329 bu**.
  Corn leaders were `19ac-bttms` (195.7) and `10ac-bryclem` (191.9); soybean
  leaders were `33ac-south` (65.0) and `23ac-north-brady` (64.8). Lowest
  harvested crops included `80ac-don` (corn 124.8), `backside-2` (soy 33.5),
  `56-ac-ttfarm` (soy 35.2), and `17ac-iwillis` (soy 38.6).
- **Double-crop wheat and fall NH3:** 140.7 ac were seeded to winter wheat
  Oct 27–30, 2026 on `17ac-iwillis`, `backside-2`, `56-ac-ttfarm`, and
  `back-38ac-bighouse`. Fall NH3 applications covered 18 fields Nov 13–24
  (531.1 logged acres; about 70,003 lb N at 82% N), post-harvest and not a
  complete nutrient budget.
- **Rotation:** 95% of fields grew at least 2 crops over 2021–2026; 28 alternated
  every consecutive year. `12ac-flot` and `20ac-bighouse` planted corn all six
  years (rotation risk 100), and five fields have rotation risk ≥60.

### Weather variation

All 40 fields resolve to two NASA POWER cells, so spatial climate variation is
small. Interannual variation is substantial:

| Year | Annual precip (mm) | Apr–Oct precip (mm) | Apr–Oct GDD (°C·day) | Heat days ≥32 °C | Longest dry spell (days) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 2021 | 1,122.1 | 838.6 | 2,204 | 18 | 12.4 |
| 2022 | 901.0 | 579.4 | 2,390 | 67 | 17.0 |
| 2023 | 803.4 | 495.2 | 2,520 | 70 | 15.4 |
| 2024 | 1,019.6 | 746.5 | 2,464 | 46 | 30.0 |
| 2025 | 939.5 | 713.1 | 2,412 | 39 | 18.6 |

2021 was wettest; 2023 was driest with the most heat days; 2024 had the longest
dry spell (30 days). Mean annual rainfall is about 957 mm across fields.

### Soil variation

- Soil health scores range **52.1–83.5** (average **71.5/100**).
- Topsoil organic matter ranges **1.91–3.35%** (mean 2.70%); pH ranges
  **5.01–6.64** (mean 6.11, median 6.13).
- **14 of 40 fields have pH below 6.0**; **2 are below 5.5** (`hay-fields` 5.02,
  `bottoms` 5.31); **26 fall in the 6.0–6.8 target band**; none exceed 6.8.
- Drainage classes: 16 poorly drained, 16 somewhat poorly drained, 2 moderately
  well drained, 6 well drained.
- **23 fields (57.5%)** have a restrictive layer within 100 cm (median depth
  89 cm).

### Healthier vs. at-risk fields

- **Healthier core:** `16ac-kev` (soil health 83.5 / CSI 30.1), `14ac-lclark`
  (82.6 / 30.4), `46ac-m-d` (82.2 / 30.6), `23ac-bttms` (81.7 / 30.8),
  `25ac-osb` (80.7 / 31.1), `12ac-kev` (80.6 / 31.1), and `50ac-north-brady`
  (80.6 / 31.1). These are largely well-drained soils with higher organic matter
  and pH near the target range.
- **At-risk watchlist (highest CSI):** `12ac-flot` (63.7; poorly drained,
  continuous corn, shallow restriction, low root-zone AWC), `20ac-bighouse`
  (59.2; continuous corn, no usable 2026 harvest), `35ac-flot` (54.5; poorly
  drained, rotation risk 80, tiny harvest log), `hill-top-farm` (51.1; lowest
  soil health 52.1, poorly drained), `17ac-iwillis` (50.9; poorly drained,
  rotation risk 60), followed by `backside-2` (50.6), `56-ac-ttfarm` (47.2),
  and `hay-fields` (44.7).
- **Field Suggestions summary:** 12 fields "Check now", 27 "Watch", and 1
  "Looks good", driven by transparent pH, organic matter, drainage,
  restrictive-layer, AWC, rotation, and yield rules.

### Most important variables

- Rotation risk vs. Crop Stress Indicator: **r = +0.94** (structural because
  rotation risk is a CSI input).
- Soil health vs. Crop Stress Indicator: **r = −0.61**.
- Soil-health drivers: drainage score (+0.72), CEC (+0.64), topsoil AWC (+0.61),
  organic matter (+0.59), clay content (+0.57), pH (+0.54), root-zone AWC (+0.39).
  Poorly drained fields average 65.1 soil health / 41.6 CSI; well-drained fields
  average 81.7 / 30.7.
- Weather correlations with field outcomes are near zero spatially because all
  fields share 2 grid cells; the time series still shows meaningful year-to-year
  climate variation.
- 2026 dry yield associations: soil health **+0.44**, CSI **−0.52**, rotation
  risk **−0.42**, environmental stress **−0.44**. These are one-season
  associations, not causal estimates.

### Decisions and actions informed

1. Scout the watchlist fields first for drainage, stand establishment,
   compaction, and early-season stress.
2. Break continuous-corn cycles on `12ac-flot` and `20ac-bighouse`, and review
   `35ac-flot`, with soybean/cover-crop windows; verify the missing 2026 harvest
   logs.
3. Review the low-yielding soybean fields (`backside-2`, `56-ac-ttfarm`,
   `17ac-iwillis`) before repeating the same double-crop wheat pattern.
4. Close harvest-log and fertility-information gaps for the 4 missing harvest
   fields and incomplete 2026 fertilizer records.
5. Use the Soil pH Distribution hover lists and Field Suggestions to target soil
   sampling and confirm liming/acidity management with current soil tests,
   especially `hay-fields`, `bottoms`, and the other fields below pH 6.0.
6. Sequence drainage assessments where poor drainage coincides with high stress.
7. Expand Sentinel/imagery or scouting coverage for the 37 fields without NDVI
   before making canopy-based interventions.
8. Plan for 2023-style hot/dry seasons and 2024-style long dry spells using the
   Weather & Climate small multiples as farm-level seasonal context.
9. Treat Field Suggestions as a scouting checklist — confirm findings with soil
   tests and an agronomist before applying amendments or changing rotations.

---

## 5. AI usage documentation

This project used AI assistants as a drafting, debugging, and review aid. AI
output was treated as a proposal: code was executed locally, dashboard behavior
was reviewed, and published numbers were traced to generated data files or
scripts before being kept.

| Area | How AI tools were used | Where to verify |
| --- | --- | --- |
| Debugging Python and Dash issues | Diagnosing import/runtime errors, callback/component issues, and filter edge cases; proposing fixes that were retested locally | `app.py`, `src/charts.py`, `src/prepare_data.py`; local app and `/healthz` checks |
| Improving visuals | Iterating on chart readability, labels, color semantics, responsive layout, and field-map controls | `assets/style.css`, `src/charts.py`; **Exploratory Visualizations**, **Weather & Climate**, and **Field Map** tabs |
| Explaining geospatial workflows | Clarifying AgFiniti point-in-polygon allocation in EPSG:32615, field-boundary joins, GeoJSON hover fields, and soil/weather joins | `src/prepare_2026_ops.py`, `src/prepare_data.py`, `README.md` methodology, and `data/field_boundaries.geojson` |
| Improving structure and layout | Organizing tabs, separating chart builders from prep scripts and path resolution, and packaging the reusable skill under `skill/row-crop-intelligence/` | `app.py`, `src/`, `assets/`, `README.md`, and `skill/row-crop-intelligence/` |
| Generating alternative analytical ideas | Proposing Crop Stress Indicator, rotation risk, pH target band, yield-vs-crop-average, and rule-based suggestions; keeping only ideas with explicit formulas, thresholds, and missing-data handling | `README.md` methodology, `src/prepare_data.py`, `src/charts.py`, and `app.py` (`_suggestion_findings`) |
| Documentation and decision-support copy | Drafting README sections, workflow guides, and field-suggestion explanations; cross-checking numbers against generated outputs | `README.md`, `AI_USAGE.md`, and `data/dashboard_summary.json` / `data/dashboard_fields.csv` |

**Verification and safeguards**

- Numerical claims in the README and this document are reproducible from the
  runtime extracts and scripts under `src/`; compact extracts can be rebuilt
  with the preparation scripts.
- Dashboard behavior was checked against the review checklist in
  `skill/row-crop-intelligence/GUIDE.md` and with local route/layout checks.
- Scores and suggestions are deterministic formulas/rules, not AI predictions;
  thresholds are documented as expert decision-support choices, not fitted
  coefficients.
- AI can produce plausible but incorrect code or interpretations. Human review,
  local execution, sample outputs, and soil-test/agronomist confirmation remain
  required. Field Suggestions are scouting prompts, not agronomic prescriptions.
