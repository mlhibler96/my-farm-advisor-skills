# Final Project — Row Crop Intelligence Data Dashboard for Hibler Farms

A decision-support dashboard for **all 40 Hibler Farms fields** in Lafayette County, Missouri. It integrates field boundaries, **actual 2026 AgFiniti field operations and harvest outcomes** (119 uploaded exports: planting, seeding, grain harvest, dry fertilizing), USDA CDL crop history (2021–2025), NASA POWER daily weather (2021–2025), SSURGO soil data for all 40 fields, and Sentinel-2 NDVI for the three fields where imagery exists.

See [`Supplementary Dashboard Info.md`](<Supplementary Dashboard Info.md>) for a consolidated project overview, dataset description, dashboard guide, analytical interpretation, and AI-usage documentation. The standalone AI-use record is [`AI_USAGE.md`](AI_USAGE.md).

2026 crops and yields are **actual farm operations from AgFiniti**, not USDA CDL (2026 CDL is not yet released). The crop-rotation sequence and Crop Stress Indicator now run **2021–2026**, with 2026 appended from AgFiniti planting/seeding logs.

**Stack:** Python, Dash, Plotly (no Streamlit).
**Production URL (target):** `https://hiblerfarms-dashboard.com`

### How AI tools were used

AI assistants supported debugging Python/Dash errors, improving chart and
field-map visuals, explaining geospatial workflows, refining the dashboard and
skill structure, and proposing alternative analytical ideas. Those suggestions
were tested locally and kept only after review. See [`AI_USAGE.md`](AI_USAGE.md)
for a concise table mapping each use to its outputs and verification steps.

---

## What the dashboard covers

| Requirement | Where it appears |
|---|---|
| All 40 fields | KPI band, 2026 crop/yield maps, ranking chart, soil/stress maps, portfolio tables, field explorer |
| 2026 crop operations | **2026 Season** tab: crop map, planting/seeding dates, hybrid/variety, harvest dates, operation timeline, NH3 applications, 40-field table |
| 2026 harvest outcomes | Dry yield map (% of crop average), corn/soybean yield ranking, area-weighted dry bu/ac, grain moisture, production totals, harvest status and gaps |
| KPI / summary cards | Global KPI band: total fields (40), total acreage (1,185.6 ac), average NDVI (0.329, 3/40 observed), average rainfall (~957 mm/yr), average soil health score (71.5/100), sustainability indicators. **2026 Season** adds crop mix (21 corn / 19 soybeans), average dry yields (165.4 corn / 50.6 soybean bu/ac), total dry production (105,329 bu), 36/40 harvest coverage, 18-field fall NH3, and 140.7 ac double-crop wheat |
| Exploratory visualizations | **Exploratory Visualizations** tab: **Field Ranking Comparisons** (all 40 fields sorted by soil health, bars coloured by 2026 crop, Crop Stress Indicator diamonds overlaid) and **Soil pH Distribution** (topsoil pH histogram with the 6.0–6.8 target band, median line, and field lists in each bar's hover) |
| Geospatial maps | Soil health map; environmental stress map; 2026 crop map; 2026 dry yield vs crop average map |
| Field map | **Field Map** tab: interactive all-40-field map filterable by year (2021–2026), crop type, and acres; for 2026 only, also by planting date, harvest date, and dry yield. Crop-coloured polygons, crop legend, hover/side-panel rainfall and 2026 dates/yield, and a live fields-in-view list |
| Crop health | Field Explorer Sentinel-2 NDVI time series for the 3 observed fields; explicit coverage handling for the other 37 |
| Weather / climate | **Weather & Climate** tab: 2×5 per-year small multiples for 2021–2025 (monthly rainfall with 5-year median, cumulative growing-season GDD), mean metric tiles, year-by-year summary cards, and annual farm-average table |
| Soil / sustainability | **Crop Stress Indicator** metric with formula, component breakdown, and creation explanation (rotation risk over 2021–2026); soil pH distribution and soil-health drivers |
| Decision support | Decision Brief watchlist/healthy core/actions with 2026 snapshot, CSI component bars, health–stress matrix, 2026 season drill-down, **Field Suggestions** inside Field Explorer (rule-based scouting cards with their own field filter), and field explorer |

### Dashboard tabs

1. **Overview** — decision brief, watchlist, healthy core, 2026 season snapshot, health–stress matrix, recommended actions.
2. **2026 Season** — actual AgFiniti operations: 2026 KPIs and insights, crop map, dry-yield map, corn/soybean yield ranking, operation timeline, fall NH3 chart, and sortable/filterable 40-field 2026 table.
3. **Exploratory Visualizations** — **Field Ranking Comparisons** (40-field soil-health ranking with 2026 crop-coloured bars and Crop Stress Indicator overlay) and **Soil pH Distribution** (histogram with target band and hover field lists).
4. **Geospatial Maps** — soil health map and environmental stress map, both drawn from all 40 field boundary polygons (unchanged geospatial views).
5. **Field Map** — year-selectable (2021–2026) interactive map of all 40 fields with crop, acres, and 2026-only planting/harvest date and yield filters; hover/side-panel rainfall; crop legend and fields-in-view summary.
6. **Weather & Climate** — per-year 2021–2025 rainfall and growing-season heat small multiples, mean metrics, year summary cards, and annual weather table.
7. **Soil & Sustainability** — Crop Stress Indicator definition, weights, field ranking with component contributions, and sustainability indicators.
8. **Field Explorer** — dropdown profile for any field with 2021–2026 rotation chips (2026 from AgFiniti operations), 2026 planting/harvest/yield/fertility tiles, observed NDVI chart where available, **Field Suggestions** cards with their own field filter, and sortable/filterable 40-field portfolio table.
9. **Methods & Notes** — data sources, 2026 AgFiniti rules and exclusions, formulas, and limitations.

---

## Key findings and interpretation

### Observed patterns and trends

- **Scale and data completeness.** The portfolio is **40 fields / 1,185.556 acres**. Boundaries, CDL rotation records (2021–2025), weather, SSURGO soil, and 2026 AgFiniti planting/seeding operations cover **40/40 fields**. 2026 usable harvest logs cover **36/40 fields** (1,048.1 harvested acres); harvest gaps are `12ac-flot`, `20ac-bighouse`, `35ac-flot`, and `back-38ac-bighouse`. Sentinel-2 NDVI covers only **3/40 fields** (`12ac-kev`, `14ac`, `50ac-bttms`).
- **2026 crop mix and planting.** 2026 primary summer crops were **21 corn fields and 19 soybean fields** (confirmed from AgFiniti spring operations, not CDL). Planting ran **Apr 9–May 9 for corn** and **May 4–14 for soybeans** (overall mean May 4). Corn fields were all logged as Planting; soybean fields include 7 Planting and 14 Seeding operations (two fields had split operations). Five corn hybrids and five soybean varieties were logged.
- **2026 dry yields and production.** Area-weighted dry yield averaged **165.4 bu/ac for corn** (17 harvested fields; range 124.8–195.7; 455.9 harvested acres; 75,383 bu) and **50.6 bu/ac for soybeans** (19 fields; range 33.5–65.0; 592.2 harvested acres; 29,946 bu), totaling **105,329 dry bushels** across 36 fields. Mean grain moisture was 16.7% (corn) and 9.9% (soybeans). Corn leaders were `19ac-bttms` (195.7 bu/ac, 118% of corn average) and `10ac-bryclem` (191.9; 116%); weakest harvested corn was `80ac-don` (124.8; 76%) and `5ac-bradycorner` (128.8; 78%). Soybean leaders were `33ac-south` (65.0; 129%) and `23ac-north-brady` (64.8; 128%); lowest were `backside-2` (33.5; 66%), `56-ac-ttfarm` (35.2; 70%), and `17ac-iwillis` (38.6; 76%).
- **Double-crop wheat and fall NH3.** Four fields were seeded to winter wheat **Oct 27–30, 2026** for 2027 harvest: `17ac-iwillis` (17.0 ac), `backside-2` (35.7 ac), `56-ac-ttfarm` (55.5 ac), and `back-38ac-bighouse` (32.5 ac) — **140.7 ac total**. The only 2026 dry-fertilizer logs are **fall NH3 applications Nov 13–24** on 18 fields (531.1 logged acres; 85,369 lb product ≈ 70,003 lb N at 82% N; 160.8 lb product/ac ≈ 131.8 lb N/ac, close to the logged target rate). These are post-harvest applications, not a complete 2026 nutrient budget.
- **Weather is variable by year but nearly uniform across the farm.** All 40 fields resolve to only **2 nearby NASA POWER grid cells**. Mean annual rainfall is **957 mm** (range 944–960 mm across fields), mean growing-season rainfall is **675 mm**, and mean growing-season GDD is **2,398 °C·day**. The per-year small multiples and year cards make the annual contrast explicit:

  | Year | Annual precip (mm) | Apr–Oct precip (mm) | Apr–Oct GDD (°C·day) | Heat days ≥32 °C | Longest dry spell (days) |
  | ---: | ---: | ---: | ---: | ---: | ---: |
  | 2021 | 1,122.1 | 838.6 | 2,204 | 18 | 12.4 |
  | 2022 | 901.0 | 579.4 | 2,390 | 67 | 17.0 |
  | 2023 | 803.4 | 495.2 | 2,520 | 70 | 15.4 |
  | 2024 | 1,019.6 | 746.5 | 2,464 | 46 | 30.0 |
  | 2025 | 939.5 | 713.1 | 2,412 | 39 | 18.6 |

  Across years, annual rainfall ranged from **803 mm (2023)** to **1,122 mm (2021)**; growing-season heat days (≥32 °C) ranged from **18 days (2021)** to **70 days (2023)**; the longest Apr–Oct dry spell peaked at **30 days in 2024**. Because spatial climate variation is tiny, field-to-field outcome differences are driven mainly by soil and management, while year-to-year differences are driven by seasonal timing. The weather layer remains 2021–2025; 2026 weather is not included.
- **Soils vary substantially across fields.** Soil health scores range from **52.1 to 83.5** (average **71.5/100**). Topsoil organic matter ranges **1.91–3.35%** (mean 2.70%), pH **5.01–6.64** (mean 6.11, median 6.13), root-zone AWC **3.95–9.66 in** (mean 7.35 in), and CEC **15.2–26.4 cmol(+)/kg**. **16 fields are poorly drained**, 16 somewhat poorly drained, 2 moderately well drained, and 6 well drained. **23 fields (57.5%)** carry a restrictive layer within 100 cm. The Soil pH Distribution view shows **14 of 40 fields below pH 6.0** (**2 below 5.5**: `hay-fields` 5.02 and `bottoms` 5.31), **26 fields inside the 6.0–6.8 target band**, and none above 6.8 — an acidic tail rather than a wide pH spread.
- **Field Map and Field Suggestions turn the tables into a workflow.** The Field Map shows all 40 fields for any year **2021–2026** (crop history from USDA CDL; 2026 adds planting/harvest dates and dry yield) and exposes crop, acreage, and 2026 date/yield filters; rainfall stays in hover and the side panel because the two weather grid cells make it nearly uniform. **Field Suggestions** inside Field Explorer evaluates transparent rules (pH, organic matter, drainage, restrictive layers, root-zone AWC, rotation risk, and 2026 yield vs crop average) and currently labels **12 fields "Check now"**, **27 "Watch"**, and **1 "Looks good"**; each card says what is seen and what to do next, with a confirm-with-soil-test/agronomist caveat.
- **Rotation patterns (2021–2026).** Over 2021–2026, **95% of fields grew at least 2 crops** and 28 fields alternated every consecutive year (rotation risk 0). However, **2 fields planted the same dominant crop all six years** (`12ac-flot`, `20ac-bighouse`, rotation risk 100), and 5 fields have rotation risk ≥60 (`12ac-flot`, `20ac-bighouse`, `35ac-flot`, `17ac-iwillis`, `backside-2`). In 2025 CDL dominant crops were soybeans (21 fields), corn (17), and grass/pasture (2); 2026 AgFiniti operations show **21 corn / 19 soybeans**; six fields repeated their 2025 crop in 2026 (`12ac-flot`, `20ac-bighouse`, `35ac-flot`, `17ac-iwillis`, `backside-2`, `56-ac-ttfarm`).
- **Crop health is only partially observed.** Mean in-field NDVI over 2021–2025 is **0.339 (`12ac-kev`)**, **0.345 (`14ac`)**, and **0.323 (`50ac-bttms`)**, area-weighted average **0.329**, with peak seasonal values around **0.82–0.84**. These three fields carry moving crops and show normal seasonal green-up/senescence cycles; no farm-wide NDVI statement is possible without imagery for the other 37 fields.
- **2026 yield associations (one season, descriptive).** Across the 36 usable-harvest fields, dry yield correlates with soil health (**r = +0.44**), Crop Stress Indicator (**r = −0.52**), rotation risk (**r = −0.42**), and environmental stress (**r = −0.44**). Correlation is association, not causation; 2026 weather is absent from the climate layer and all fields share 2 weather grid cells.

### Healthier vs. at-risk fields

**Healthier core (highest soil health, lowest crop stress):** `16ac-kev` (83.5 soil health, CSI 30.1), `14ac-lclark` (82.6 / 30.4), `46ac-m-d` (82.2 / 30.6), `23ac-bttms` (81.7 / 30.8), `25ac-osb` (80.7 / 31.1), `12ac-kev` (80.6 / 31.1), and `50ac-north-brady` (80.6 / 31.1). These are predominantly well-drained soils with higher organic matter and pH near the optimal range, and they alternated crops with zero rotation risk.

**At-risk watchlist (highest Crop Stress Indicator):** `12ac-flot` (CSI 63.7 — poorly drained, soil health 58.9, continuous corn 2021–2026, shallow restriction, low root-zone AWC 3.9 in; corn planted again in 2026 but no usable harvest log), `20ac-bighouse` (CSI 59.2 — continuous corn with 100 rotation risk; no usable 2026 harvest log), `35ac-flot` (CSI 54.5 — poorly drained, 80 rotation risk, corn again in 2026 with only a tiny harvest log), `hill-top-farm` (CSI 51.1 — lowest soil health 52.1, poorly drained, rotated to soybeans in 2026), and `17ac-iwillis` (CSI 50.9 — poorly drained, 60 rotation risk, soybeans again in 2026 then wheat seeded for 2027), followed by `backside-2` (50.6), `56-ac-ttfarm` (47.2), and `hay-fields` (44.7).

**Most environmentally stressed fields** (highest Environmental Stress Index): `hill-top-farm` (54.4), `bottoms` (53.8), `pasture` (53.5), `hay-fields` (52.3), and `12ac-flot` (51.0). Because climate stress is almost identical for all fields, the spatial stress pattern is essentially a mirror of soil limitation, which makes the soil-health map and stress map complementary rather than redundant.

### Most important variables

Across the 40 fields, the correlation analysis shows:

- **Rotation risk vs. Crop Stress Indicator: r = +0.94.** Rotation continuity is the strongest single associate of the 0–100 Crop Stress Indicator, although part of this correlation is structural because rotation risk is a 25%-weighted input to the index.
- **Soil health vs. Crop Stress Indicator: r = −0.61.** Weaker soils track higher stress.
- **Soil-health drivers:** drainage score (r = +0.72 with soil health), CEC (+0.64), topsoil AWC (+0.61), organic matter (+0.59), clay content (+0.57), pH (+0.54), root-zone AWC (+0.39). Poorly drained fields average **65.1 soil health / 41.6 CSI**, while well-drained fields average **81.7 / 30.7**. pH is a 20%-weighted soil-health input and the pH distribution shows the main corrective opportunity is liming/soil-test follow-up on the acidic fields rather than managing alkaline soils.
- **Weather variables show near-zero correlations (|r| ≈ 0.02)** with field outcomes because all fields share 2 grid cells. That is a spatial-resolution limitation, not evidence that weather is unimportant; the per-year small multiples show large interannual variability in rainfall timing, heat days, and dry spells.
- **2026 yield signal:** soil health (+0.44) and Crop Stress Indicator (−0.52) directionally track 2026 dry yield across crops, but crop identity dominates raw yield levels (corn ~165 vs soybean ~51 bu/ac), so the yield map uses % of crop average rather than raw bu/ac color. The Field Suggestions for yield therefore compare each field with its own crop average.

### Environmental and soil variation across fields

- **Climate variation is minimal spatially:** climate stress ranges only 60.9–61.5/100 across fields; annual rainfall range is 15.7 mm.
- **Soil variation is the main spatial signal:** soil limitation ranges **16.5–47.9/100**, drainage classes split across four categories, and 23 fields have restrictive layers (median depth 89 cm; minimum 0 cm in an outcrop component).
- **Land use is mixed:** 2025 CDL dominant crops span corn, soybeans, and grass/pasture; several small/bottom/hay fields (`hay-fields`, `bottoms`, `pasture`, `hill-top-farm`) sit on poorer, wetter soils and have low soil-health scores despite modest rotation risk.

### Decisions and actions informed

1. **Prioritise field scouting on the watchlist** (`12ac-flot`, `20ac-bighouse`, `35ac-flot`, `hill-top-farm`, `17ac-iwillis`) for drainage, stand establishment, compaction, and early-season stress.
2. **Break continuous-corn cycles** on `12ac-flot` and `20ac-bighouse` (and review `35ac-flot`) with soybean/cover-crop windows to reduce pest, disease, and nutrient pressure. Both `12ac-flot` and `20ac-bighouse` were corn again in 2026 (rotation risk 100 over 2021–2026), and both lack usable 2026 harvest logs — verify yield-monitor data and plan a soybean or cover-crop window for 2027.
3. **Review low-yielding soybean fields and their double-crop decision.** `backside-2` (33.5 bu/ac), `56-ac-ttfarm` (35.2), and `17ac-iwillis` (38.6) were the three lowest soybean yields and were all seeded to winter wheat Oct 27–30, 2026; check drainage, fertility, weed pressure, and harvest timing before repeating the same double-crop pattern.
4. **Close harvest-log and fertility-information gaps.** `12ac-flot`, `20ac-bighouse`, `35ac-flot`, and `back-38ac-bighouse` need usable 2026 harvest logs; the 2026 upload also contains only fall NH3 passes (18 fields) and no spring P/K or other fertilizer files for the 40-field set.
5. **Target soil sampling and amendments** at low-OM / low-pH fields (`hay-fields` pH 5.02, `bottoms` 5.31, plus the other 12 fields below pH 6.0; low-OM fields such as `hill-top-farm`, `pasture`, `hay-fields`, and `30ac-weshouse`) and fields with shallow restrictive layers. Use the **Soil pH Distribution** hover lists to pick the sampling list; confirm lime with a current soil test before applying.
6. **Sequence drainage assessment** where poorly drained soils coincide with high stress: `12ac-flot`, `hill-top-farm`, `35ac-flot`, `17ac-iwillis`, and `gower-bottoms`; filter the **Field Map** by crop/acres/year to see which fields share these constraints.
7. **Expand crop-health monitoring** — add Sentinel/imagery coverage or scouting records for the 37 fields without NDVI before making canopy-based interventions.
8. **Use the weather outlook to plan seasonal operations** — 2023-style dry/hot growing seasons (70 heat days) and 2024-style long dry spells (30 days) are the main climatic exposures; the per-year **Weather & Climate** small multiples show timing, and the two-grid-cell weather data is suitable for farm-level seasonal context, not field-specific microclimate decisions.
9. **Use Field Suggestions as a scouting checklist, not a prescription** — start with the 12 "Check now" cards, confirm each field's pH, drainage, compaction/restrictive layer, and rotation plan with a current soil test and agronomist, and close the 2026 harvest-log gaps so the yield rules can evaluate every field next season.

---

## Methodology

### Data sources

| Layer | Source | Coverage |
|---|---|---|
| Field boundaries & acreage | Hibler Farms runtime boundary GeoJSON (`field_boundaries.geojson`) | 40/40 fields, 1,185.556 ac |
| Crop rotation & purity | USDA CDL 2021–2025 full composition table + 2026 AgFiniti planting/seeding crop | 40/40 fields, 6 years (2026 not CDL) |
| 2026 field operations | 119 uploaded AgFiniti zips: 118 operation shapefiles (Planting, Seeding, Grain Harvest, Fertilizing (Dry)) + 1 boundary polygon, assigned by exact within-polygon join in EPSG:32615 | 40/40 fields have spring planting/seeding; 36/40 have usable harvest; 18 have fall NH3 |
| Daily weather | NASA POWER 2021–2025 (`hibler_farms_weather_2021_2025.csv`) | 40/40 fields, 1,826 days; 2 grid cells |
| Soil properties | USDA NRCS SSURGO via Soil Data Access (horizons + corestrictions) | 40/40 fields, 1,948 horizon rows |
| Crop health | Sentinel-2 NDVI rasters and scene manifests | 3/40 fields, 127 scenes, 2021–2025 |

### 2026 AgFiniti operations methodology

- **Exact spatial allocation.** 2026 shapefile points are in EPSG:4326; both points and the 40 field boundaries are projected to UTM 15N (EPSG:32615) and joined with an exact `within` predicate. Each point carries `Area__ac_`; logged acres, yields, moisture, and application rates are aggregated only over points inside the field boundary. This overrides conflicting AgFiniti `Field` labels in the source files (e.g., Backside / Richardson Frontside / Back 38 labels; Varner farm + Pasture; Beside house + 6ac corner + 80ac Don; Bottoms NH3 splitting between `30ac-weshouse` and `bottoms`).
- **Cropping/operation dates.** `Time` is converted to date; spring planting/seeding (`Planting`/`Seeding` before Aug 1) defines the 2026 summer crop; fall wheat seeding (after Aug 1) is recorded separately as a double-crop for 2027 harvest; grain harvest logs give harvest dates.
- **Dry yield & production.** Crop-specific dry yield is the area-weighted mean of `Yld_Vol_Dr` (dry bu/ac); grain moisture is the area-weighted mean of `Moisture__` (%); production is `sum(Yld_Mass_D × Area__ac_)` converted to bushels using 56 lb/bu for corn and 60 lb/bu for soybeans. Yield relative to crop average = field dry yield / crop area-weighted average.
- **Fertilizer.** 2026 dry-fertilizer exports are all NH3; rate is area-weighted `Rate__Mass` (lb product/ac) and target is area-weighted `Tgt_Rate__`; N is estimated as 82% of NH3 product mass. These are fall post-harvest applications, not a full-season nutrient budget.
- **Exclusions.** Out-of-scope parcels with no overlap with the 40 boundaries are excluded from 2026 totals: `Wesley Backside` (~93–102 ac), `Alfalfa field` outside portion (~4.3 ac), `12ac Kev` sorghum (~23.6 ac), and `Kevin's 14ac` MAP (~13.7 ac). Test/site-verification logs, the boundary polygon export, and a 2024 wheat harvest record on `56-ac-ttfarm` (historical reference) are excluded. Partially overlapping in-boundary files keep allocations ≥5% of the file's matched in-boundary area (drops tiny cross-boundary slivers). Full source-level records are in `data/operations_2026_excluded.csv` and `data/operations_2026.csv`.

### Soil health score (0–100, higher = healthier)

Topsoil properties are **0–30 cm** and weighted by SSURGO component percentage × horizon overlap thickness. Root-zone AWC integrates AWC × thickness over 0–100 cm and weights components by component percentage. Dominant drainage class is the class with the largest summed component percentage.

| Component | Weight | Scoring rule |
|---|---:|---|
| Topsoil organic matter | 25% | 0.5% → 3.0% linearly mapped 0→1 (clipped) |
| Soil pH suitability | 20% | 1.0 in pH 6.0–6.8; declines linearly to 0 at 4.5 or 8.5 |
| Topsoil AWC | 20% | 0.12 → 0.27 in/in mapped 0→1 |
| Cation exchange capacity | 10% | 10 → 30 cmol(+)/kg mapped 0→1 |
| Drainage class | 15% | Well 1.0; moderately well 0.9; somewhat excessively 0.75; somewhat poor 0.5; poor 0.25 |
| Restrictive layer ≤100 cm | 10% | None 1.0; only deep (>100 cm) 0.75; shallow 0.35; ≤50 cm 0.15 |

### Climate stress (0–100, higher = more stress)

- **Heat stress** = growing-season (Apr 1–Oct 31) days with Tmax ≥32 °C, scaled 0–60 days → 0–100.
- **Moisture stress** = 0.60 × rainfall deficit (800 mm growing-season baseline, scaled 350 mm) + 0.40 × longest dry spell (days with <1 mm, scaled 7–30 days).
- **Climate stress** = 0.50 × heat stress + 0.50 × moisture stress.

### Environmental Stress Index (0–100, higher = more stress)

`0.50 × Climate Stress + 0.50 × Soil Limitation`, where `Soil Limitation = 100 − Soil Health Score`.

### Crop Stress Indicator (CSI) (0–100, higher = more stress)

`CSI = 0.40 × Climate Stress + 0.35 × Soil Limitation + 0.25 × Rotation Risk`

- **Rotation risk** = 100 × repeated consecutive crop pairs / 5 over 2021–2026 (100 = same crop all six years; 0 = alternated every year). 2021–2025 dominant crop is from USDA CDL; 2026 crop is from AgFiniti planting/seeding operations. Fall 2026 wheat seeding is recorded separately and is not treated as the 2026 summer crop.
- **Why it exists:** the CSI is a transparent, relative prioritisation score built from variables available for **all 40 fields** (soil, weather, rotation). It is **not a yield forecast**; weights and thresholds are expert decision-support choices, not fitted coefficients. 2026 yields are reported in the 2026 Season tab but are not merged into CSI because 4 fields lack usable harvest logs.
- **Why NDVI is excluded:** Sentinel NDVI exists for only 3 of 40 fields. Including it in a farm-wide index would require imputation and make unobserved fields look artificially average. NDVI is shown as a separate observed canopy diagnostic in Field Explorer.

### Reproduction pipeline

Requires the runtime Python environment with geospatial libraries (`/home/coder/my-farm-advisor-runtime/data-pipeline/.venv/bin/python`) for the fetch/NDVI scripts. The dashboard runtime uses the project venv at `.venv/`.

```bash
cd /home/coder/workspace/final-project

# 1. Obtain SSURGO horizons and corestrictions for all 40 fields (network required)
/home/coder/my-farm-advisor-runtime/data-pipeline/.venv/bin/python src/fetch_soil.py
/home/coder/my-farm-advisor-runtime/data-pipeline/.venv/bin/python src/fetch_restrictions.py

# 2. Compute mean in-field Sentinel-2 NDVI for the 3 observed fields
/home/coder/my-farm-advisor-runtime/data-pipeline/.venv/bin/python src/build_ndvi_series.py

# 3. Aggregate 2026 AgFiniti operation zips to the 40 fields (spatial allocation)
#    Source zips live in raw_data/2026_agfiniti/ (119 zips, 56 MB, raw uploads not committed).
/home/coder/my-farm-advisor-runtime/data-pipeline/.venv/bin/python src/prepare_2026_ops.py

# 4. Build all dashboard extracts, scores, GeoJSON, and summary (reads field_2026_summary.csv)
/home/coder/my-farm-advisor-runtime/data-pipeline/.venv/bin/python src/prepare_data.py
```

`prepare_2026_ops.py` tolerates a missing `raw_data/2026_agfiniti/` directory by falling back to `/tmp/opencode/uploads/*/*.zip` (the extracted upload workspace). Compact dashboard-ready outputs stay in the workspace `data/` directory and are served from there; the 119 source zips are treated as raw runtime uploads and are not pushed to the skill repository.

The generated dashboard files are small and live in `data/` so the app starts without the external runtime tree:

- `dashboard_fields.csv`, `dashboard_summary.json`, `field_boundaries.geojson`
- `field_crops_2021_2026.csv`, `weather_monthly.csv`, `weather_yearly.csv`
- `field_2026_summary.csv`, `operations_2026.csv`, `operations_2026_excluded.csv`
- `ndvi_timeseries.csv`, `ndvi_field_summary.csv`
- raw inputs: `ssurgo_full_40.csv`, `ssurgo_restrictions_40.csv`

---

## Run instructions

### Local development

```bash
cd /home/coder/workspace/final-project
.venv/bin/python app.py
# open http://127.0.0.1:8050
```

### Public access

The dashboard is served publicly without an application password. The previous
Basic Auth `.env` credentials were removed, so the app, assets, and callbacks are
open at the tunnel hostname and `/healthz` returns `ok` for uptime checks. If
you later want to restrict access, add a **Cloudflare Access** policy (email
one-time PIN, SSO, or service token) on the tunnel hostname in Zero Trust rather
than reintroducing an application-level password.

### Production WSGI server

```bash
cd /home/coder/workspace/final-project
.venv/bin/gunicorn --workers 2 --bind 127.0.0.1:8050 --access-logfile - app:server
```

Production currently runs with `--access-logfile logs/gunicorn-access.log --error-logfile logs/gunicorn-error.log`. An unauthenticated request to the dashboard root should return `200`.

### Dependencies

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Pinned core: `dash==4.5.2`, `plotly==7.2.0`, `pandas==3.1.2`, `gunicorn==27.0.1`, plus `numpy`, `scipy`, `requests`.

### Reusable skill package

The same dashboard implementation, run instructions, and dependency split are packaged inside the Final Project at `skill/row-crop-intelligence/`:

- `app.py`, `assets/style.css`, and `src/charts.py` — Dash layout, callbacks, and Plotly builders.
- `src/prepare_data.py` and `src/prepare_2026_ops.py` — compact dashboard extracts and spatial allocation of 2026 AgFiniti operation logs.
- `src/fetch_soil.py`, `src/fetch_restrictions.py`, and `src/build_ndvi_series.py` — optional data-refresh scripts.
- `src/paths.py` — environment-driven data/runtime path resolution.
- `requirements.txt` — dashboard runtime pins (`dash`, `plotly`, `gunicorn`, `pandas`, `numpy`, `scipy`, `requests`); `requirements-prep.txt` covers geospatial packages for optional data-refresh scripts.
- `GUIDE.md` / `README.md` / `AGENTS.md` — environment variables, data contract, run/build commands, and data-hygiene rules.

The skill reads compact dashboard-ready files from an external `ROW_CROP_DASHBOARD_DATA` directory; no raw zips, imagery, or generated runtime data belong in the skill directory. In this workspace the live app keeps using `final-project/data/`, while the skill copy can be pointed at the same directory:

```bash
cd /home/coder/workspace/final-project/skill/row-crop-intelligence
ROW_CROP_DASHBOARD_DATA=/home/coder/workspace/final-project/data \
  /home/coder/workspace/final-project/.venv/bin/python app.py
```

---

## Deployment — Cloudflare Tunnel

DNS was checked before any change:

- `hiblerfarms-dashboard.com` is delegated to Cloudflare nameservers (`kobe.ns.cloudflare.com`, `thea.ns.cloudflare.com`).
- `www.hiblerfarms-dashboard.com` and `dashboard.hiblerfarms-dashboard.com` already resolve to Cloudflare-proxied IPs and currently return an origin `404 page not found`.
- No Cloudflare credentials or `cloudflared` config existed on the host, so `cloudflared` was installed under `cloudflared/` (ignored by git) as a first step. **No DNS records were changed without explicit credential/route confirmation.**

### Live tunnel configuration

The dashboard is published via a dedicated Cloudflare named tunnel (`hibler-dashboard`, tunnel ID `5e4b8685-ba6a-463d-aa71-939e8e568187`) managed from the Cloudflare Zero Trust dashboard:

- `hiblerfarms-dashboard.com` → `http://127.0.0.1:8050`
- `www.hiblerfarms-dashboard.com` → `http://127.0.0.1:8050`

The connector runs in this workspace using the tunnel token stored outside the repo at `~/.cloudflared/token` (mode `600`, never committed). Cloudflare route DNS records are proxied CNAMEs for the apex and `www` pointing at `5e4b8685-ba6a-463d-aa71-939e8e568187.cfargotunnel.com`.

### Restarting production

```bash
cd /home/coder/workspace/final-project
bash deploy/start_services.sh
```

Or manually:

```bash
cd /home/coder/workspace/final-project
mkdir -p logs
nohup .venv/bin/gunicorn --workers 2 --bind 127.0.0.1:8050 \
  --access-logfile logs/gunicorn-access.log \
  --error-logfile logs/gunicorn-error.log app:server \
  > logs/gunicorn.log 2>&1 < /dev/null &
nohup ./cloudflared/cloudflared tunnel --no-autoupdate run \
  --token "$(cat /home/coder/.cloudflared/token)" \
  > logs/cloudflared.log 2>&1 < /dev/null &
```

### Verify live service

```bash
curl -s -o /dev/null -w "%{http_code}\n" https://hiblerfarms-dashboard.com/        # 200 (public)
curl -s https://hiblerfarms-dashboard.com/healthz                                    # ok
```

### Deployment status at handoff

- **Live:** `https://hiblerfarms-dashboard.com` and `https://www.hiblerfarms-dashboard.com` both serve the dashboard over HTTPS without an application password.
- **Verified (password removed, Dec 22, 2026):** unauthenticated requests return `200` with the dashboard HTML; `/healthz` returns `200 ok`; `/_dash-layout` and the `2026 Season` tab callback return `200` with the 2026 operations, maps, charts, and table; the `Field Explorer` profile callback returns the 2021–2026 rotation chips and 2026 season tiles.
- **Running processes:** gunicorn (2 workers) on `127.0.0.1:8050` and the dedicated `cloudflared` connector. The earlier temporary trycloudflare preview tunnel was stopped.
- **Persistence:** if the workspace/container restarts, run `deploy/start_services.sh` (or wire the provided systemd unit example into a supervisor) to bring both processes back. Tunnel token and DNS configuration persist in Cloudflare and `~/.cloudflared/token`.
- **Access:** no app-level password; the former `.env` credentials were removed. Add Cloudflare Access if public access needs to be restricted later.

Template files remain in `deploy/`:

- `deploy/cloudflared-config.yml.example` — optional local ingress config for a manually-run connector.
- `deploy/hibler-dashboard.service.example` — systemd unit example for persistent run.
- `deploy/start_services.sh` — convenience restart script for gunicorn + token-based cloudflared connector.

---

## Limitations and cautions

- **2026 harvest coverage is 36/40 fields.** `12ac-flot` and `35ac-flot` have only tiny ~0.02–0.03 ac harvest logs; `20ac-bighouse` and `back-38ac-bighouse` have no harvest record. Yield is not imputed for those four fields; the 2026 Season tab marks them grey and explains the gap.
- **2026 crop identity is actual farm operations, not USDA CDL.** USDA CDL 2026 is not yet released. 2026 rotation risk uses the AgFiniti planting/seeding crop and 2021–2025 uses CDL dominant crops; the 2026 operation logs also include fall winter wheat seeding, which is shown separately for 2027 harvest and not counted as the 2026 summer crop.
- **2026 operation acres can exceed boundary acres.** Logged acres are summed point `Area__ac_` values and can include overlaps/edge passes (e.g., `gower-bottoms` seeding logged 105.7 ac on a 92.5 ac boundary). Treat operation acres as logged coverage, not surveyed acreage.
- **Fertilizer logs are incomplete.** Only 18 fall NH3 files (Nov 13–24, 2026; 531.1 ac) were supplied; spring P/K or other fertilizer operations are absent, so the dashboard does not present a total 2026 nutrient budget. N is estimated at 82% of NH3 product mass.
- **2026 weather is not in the climate layer.** Soil/weather indices and CSI climate components remain 2021–2025 NASA POWER means; 2026 yield comparisons are descriptive and cannot isolate weather effects.
- **NDVI coverage is 3/40 fields.** The average NDVI KPI is the area-weighted mean over those 3 observed fields and is explicitly labelled; no NDVI is imputed for the other 37 fields, and NDVI is excluded from the 40-field CSI.
- **Weather spatial resolution is coarse.** 40 fields share 2 nearby NASA POWER grid cells, so field-level climate stress differences are negligible and should not be interpreted as field-specific weather effects.
- **SSURGO aggregation is approximate.** Soil values are aggregated from map-unit components weighted by component percentage and horizon thickness; within-map-unit spatial variability is not resolved.
- **Index weights are expert choices.** Soil-health thresholds, baseline rainfall (800 mm), heat-day scaling (60 days), dry-spell scaling, and CSI weights are transparent decision-support conventions, not statistically fitted parameters. Treat the ranking as a prioritisation aid and validate with scouting.
- **Correlations are associations.** The 40-field cross-section cannot establish causation; rotation risk is also a component of CSI, so its high correlation is partly structural.
- **Boundary/acreage source.** Acreage comes from boundary properties (sum 1,185.556 acres) and may differ slightly from FSA/insurance measured acres.
- **Excluded out-of-scope operations.** `Wesley Backside`, the outside portion of `Alfalfa field`, `12ac Kev` sorghum, `Kevin's 14ac` MAP, test logs, and a 2024 wheat harvest record are excluded from 2026 totals; see `data/operations_2026_excluded.csv`.
- **No live sensor or yield forecast.** The dashboard integrates public/runtime datasets, USDA CDL crop composition, and actual 2026 AgFiniti field operations; it does not forecast yield or replace agronomic advice.

---

## Project structure

```
final-project/
├── app.py                 # Dash layout, 9 tabs, callbacks, field map + field suggestions logic
├── src/
│   ├── charts.py          # Plotly figures: ranking, pH histogram, maps + filtered field map,
│   │                      # per-year weather small multiples, overview matrix, CSI, NDVI, 2026 season
│   ├── fetch_soil.py      # SSURGO horizons for all 40 fields
│   ├── fetch_restrictions.py
│   ├── build_ndvi_series.py
│   ├── prepare_2026_ops.py # spatial allocation of 2026 AgFiniti zips to 40 fields
│   └── prepare_data.py    # metric computation + dashboard extracts (includes 2026 rotation)
├── assets/style.css       # visual system / responsive layout (weather strip, map side cards, suggestions)
├── skill/                # reusable row-crop-intelligence skill package
├── AI_USAGE.md            # AI-use summary and verification
├── Supplementary Dashboard Info.md # consolidated project, data, dashboard, analysis, and AI-use documentation
├── data/                  # compact dashboard-ready CSV/JSON/GeoJSON (runtime workspace; not pushed)
├── raw_data/2026_agfiniti/ # 119 raw 2026 AgFiniti zips (runtime uploads; not committed)
├── deploy/                # Cloudflare Tunnel config + systemd examples
├── cloudflared/           # local cloudflared binary (gitignored)
├── requirements.txt
└── README.md
```

Reusable skill package (inside the Final Project):

```
final-project/skill/
└── row-crop-intelligence/
    ├── GUIDE.md           # run/build instructions, env vars, data contract
    ├── README.md
    ├── AGENTS.md
    ├── requirements.txt   # dashboard runtime dependencies
    ├── requirements-prep.txt # geospatial dependencies for data-refresh scripts
    ├── app.py
    ├── assets/style.css
    └── src/               # paths.py, charts.py + prepare/fetch scripts (no runtime data)
```
