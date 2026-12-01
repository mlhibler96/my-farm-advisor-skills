---
name: field-year-dashboard
description: One-field, one-year crop dashboard (boundary + NDVI + weather) with an all-years NDVI strip beside it
version: 1.0.0
tags: [dashboard, ndvi, weather, cdl, field-year, sentinel-2, prototype]
---

# Workflow: field-year-dashboard

A single field, a single year, one screen: the field boundary on imagery, the
Sentinel-2 NDVI curve for the season, and the same year's precipitation and
growing degree days — headed by the crop the USDA CDL table records for that
field-year. Once the prototype year reads correctly, the same script renders
the every-year strip for the field.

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

Two PNGs per run, written wherever `--out-dir` points:

| File | Content |
| --- | --- |
| `<field>_<year>_dashboard.png` | Prototype dashboard: field boundary on the field-local UTM frame over Esri World Imagery, NDVI scene curve, daily precipitation + cumulative GDD, and numbered notable-event callouts |
| `<field>_all_years.png` | One panel per year in the Sentinel manifest: NDVI by day-of-year with monthly precipitation bars and the CDL crop label |

The dashboard also annotates what actually happened that year — heavy rain, the
hottest day, a cool spell, rapid NDVI greening and senescence — with the
measured value in every caption. For 2021 that is six callouts, headed in the
figure: 55.6 mm rain on 05-16, 78.5 mm on 06-24, peak NDVI 0.84 on 08-09
(+0.36), hottest day 33.7 °C on 08-26, a 10-day cool spell 04-13 → 04-22, and
the 09-28 NDVI drop (−0.53). Thresholds and caps are in
[GUIDE.md](GUIDE.md#notable-events).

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
