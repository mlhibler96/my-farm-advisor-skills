---
name: field-year-dashboard
description: One-field, one-year dashboard on a shared date axis (NDVI, precipitation, temperature, cumulative GDD, plus an SPI drought-context panel), a machine-readable event summary, and an all-years NDVI strip
version: 1.0.0
tags: [dashboard, ndvi, weather, cdl, field-year, sentinel-2, prototype, spi, drought]
---

# Workflow: field-year-dashboard

A single field, a single year, one screen. Four panels sit on one shared date
axis, in this order:

01. **NDVI** — mean canopy greenness inside the field boundary, one point per
    Sentinel-2 scene.
02. **Precipitation** — daily bars with the cumulative total on the right axis.
03. **Temperature** — daily maximum and minimum with the diurnal band, the
    mean dashed, and hot-day / frost guides.
04. **Cumulative GDD** — heat accumulation above the 10 °C base.
05. **Drought context** — stretch panel: SPI-3, the 3-month Standardized
    Precipitation Index, against the field's own 2021–2025 weather record.

The panels are readable on their own, but the value is vertical alignment: pick
any date, follow the dashed guide down, and compare canopy, rainfall,
temperature, and accumulated heat on that same day. Panel 05 adds the drought
question — was that stretch wetter or drier than the field's other years? — and
is additive; panels 01–04 are unchanged. The crop the USDA CDL table
records for the field-year heads the figure. Once the prototype year reads
correctly, the same script renders the every-year strip for the field.

## This assignment's prototype

| | |
| --- | --- |
| **Field** | `50ac-bttms` — 50.6 ac, grower `mo-grower`, farm `hibler-farms` (Missouri) |
| **Year** | **2021** |
| **CDL crop** | **Soybeans** — 100.0 % of in-field CDL pixels (227 px, `hibler_farms_2021_cdl.csv`) |
| **Sentinel-2 coverage** | 9 of 9 scenes, March–November 2021, no missing months, cloud max 3.3 %, mean 0.9 % |
| **Weather** | 365 daily NASA POWER records; 1,125 mm precipitation, 2,266 GDD (base 10 °C) |
| **NDVI peak** | 0.84 on 2021-08-09 |

### Why this field-year

Only three fields in this farm carry a Sentinel series: `12ac-kev`, `14ac`, and
`50ac-bttms`. Weather is complete (1,826 days, 2021–2025) for all 40 fields, so
the pick turns on imagery coverage and CDL purity:

| Candidate | Scene coverage | CDL purity | Verdict |
| --- | --- | --- | --- |
| `50ac-bttms` 2021 | full, 9/9, no missing month, cloud ≤ 3.3 % | Soybeans 100.0 % | **chosen — cleanest** |
| `50ac-bttms` 2023 | full, 9/9, cloud ≤ 16.6 % | Soybeans 100.0 % | clean, but cloudier |
| `14ac` 2023 | full, 9/9 | Soybeans 93.9 % | 6 % mixed pixels |
| `14ac` 2024 | partial, no August scene | Corn 100.0 % | seasonal gap |
| `12ac-kev` 2023 | partial, no March/April scenes | Soybeans 57.7 % | gap **and** mixed pixels |
| `12ac-kev` 2021 | full, 9/9 | Soybeans 96.2 % | 4 % mixed pixels |

The rule was cleaner coverage over a more dramatic-looking curve; 2021 wins on
both counts, so the dashboard has no gap to explain away.

## Outputs

Two PNGs and one JSON per run, written wherever `--out-dir` points:

| File | Content |
| --- | --- |
| `<field>_<year>_dashboard.png` | Prototype dashboard: four core panels (NDVI, precipitation, temperature, cumulative GDD) plus the SPI-3 drought-context panel on one shared date axis, a numbered event timeline above panel 01, the field boundary on Esri World Imagery in the field-local metre frame, and a side column with the year's headline numbers and cross-panel notes |
| `<field>_<year>_summary.json` | Machine-readable summary of the same run: field/year/crop, coverage, headline metrics, NDVI peak, the full SPI-3 series with classes, and every detected event with its ISO dates, measured value, unit, and owning panel |
| `<field>_all_years.png` | One panel per year in the Sentinel manifest: NDVI by day-of-year with monthly precipitation bars and the CDL crop label |

The dashboard also annotates what actually happened that year — heavy rain, the
hottest day, a cool spell, rapid NDVI greening and senescence — with the
measured value in every callout, and each callout names the panel that supports
it. For 2021 that is six numbered events in the timeline above panel 01:
55.6 mm rain on 05-16, 78.5 mm on 06-24, peak NDVI 0.84 on 08-09 (+0.36),
hottest day 33.7 °C on 08-26, a 10-day cool spell 04-13 → 04-22, and the 09-28
NDVI drop (−0.53). Three short "reading across panels" sentences beside the map
tie the panels together (greening window vs rainfall, NDVI peak vs GDD,
senescence vs heat). Thresholds and caps are in
[GUIDE.md](GUIDE.md#notable-events), and the JSON schema is in
[GUIDE.md](GUIDE.md#machine-readable-summary).

For 2021 the SPI panel is mostly wet — +1.61 in March, +1.02 through August —
then dry at −1.01 for the September window, which is the same month panel 01
marks the rapid NDVI decline. That three-year window is short, so the panel and
the JSON both say so.

The committed examples are in
[`../examples/field-year-dashboard/output/`](../examples/field-year-dashboard/output/).

## Run it

```bash
export DATA_PIPELINE_DATA_ROOT=/absolute/path/to/my-farm-advisor-runtime
cd my-farm-advisor/data-pipeline
"${DATA_PIPELINE_DATA_ROOT}/data-pipeline/.venv/bin/python" \
  src/scripts/reporting/generate_field_year_dashboard.py \
  --grower-slug mo-grower --farm-slug hibler-farms \
  --field-slug 50ac-bttms --year 2021 \
  --out-dir /tmp/field-year-dashboard
```

`--no-all-years` renders only the prototype dashboard. See
[GUIDE.md](GUIDE.md) for inputs, the frame contract, and the review checklist.
