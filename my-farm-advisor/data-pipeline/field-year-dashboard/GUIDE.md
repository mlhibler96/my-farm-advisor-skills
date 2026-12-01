---
name: field-year-dashboard
description: Workflow guide for the one-field, one-year dashboard and the all-years NDVI strip
version: 1.0.0
tags: [dashboard, ndvi, weather, cdl, field-year]
---

# Guide: field-year-dashboard

## What it is for

Prove out one field-year end to end — boundary, crop label, vegetation curve,
weather — before spending time on every year. When the prototype reads
correctly, the same run emits the every-year strip so the season can be compared
against its neighbours.

## Inputs (read-only, from the runtime tree)

| Input | Path under `${DATA_PIPELINE_DATA_ROOT}/data-pipeline` | Used for |
| --- | --- | --- |
| Field boundary | `growers/<grower>/farms/<farm>/fields/<field>/boundary/field_boundary.geojson` | map panel, NDVI masking, field acres |
| Sentinel manifest | `…/fields/<field>/satellite/sentinel/manifest.json` | scene dates, cloud cover, per-scene `ndvi_tif`, coverage status |
| Daily weather | `…/fields/<field>/weather/daily_weather.csv` | precipitation and GDD |
| CDL rollup | `growers/<grower>/farms/<farm>/derived/tables/<farm>_<year>_cdl.csv` | crop name and in-field pixel share |

No network fetch happens for the data; the only network use is the Esri World
Imagery basemap under the map panel, which degrades to a flat grey panel if the
tile fetch fails (the run still completes).

Nothing is written into the runtime tree. Outputs go to `--out-dir`.

## How the numbers are computed

- **NDVI** — each scene's `ndvi_tif` is masked to the boundary with
  `rasterio.mask.mask(..., all_touched=True)`, nodata is dropped, and the mean
  of the remaining pixels is plotted at the scene date. A scene whose raster has
  no valid in-field pixels is dropped from the line, never interpolated, and the
  panel title reports "N of M scenes".
- **Precipitation** — `PRECTOTCORR`. Panel 02 plots daily bars and their running
  total on a right-hand axis; the every-year strip plots monthly totals.
- **GDD** — `max(((T2M_MAX + T2M_MIN) / 2) − 10, 0)` accumulated across the year,
  base 10 °C.
- **Crop** — the CDL row for the field-year with the largest pixel share; the
  share is shown as a percentage so a mixed field is visible at a glance.

## Dashboard layout

The prototype PNG is one figure with a fixed reading order:

| Panel | Content | Units |
| --- | --- | --- |
| **01 NDVI** | mean NDVI inside the boundary at each scene date, shaded to zero; peak and senescence values labelled | index 0–1 |
| **02 Precipitation** | daily `PRECTOTCORR` bars (left axis) with the cumulative total (right axis); heaviest day labelled | mm/day, mm |
| **03 Temperature** | `T2M_MAX` and `T2M_MIN` with the diurnal band, `T2M` dashed, dotted hot-day (32 °C) and frost (0 °C) guides, last-spring / first-autumn frost marked, extremes labelled | °C |
| **04 Cumulative GDD** | accumulated GDD to date, the half-season crossing marked, and a dotted level at the GDD reached on the NDVI peak | °C·day |

The four panels share one x-axis (Jan 1 – Dec 31) and one month grid; only panel
04 prints tick labels, so the stack reads as a single ruler. Every detected event
gets a numbered badge in a timeline strip above panel 01 and a dashed guide in
the event's colour drawn through all four panels — that is what makes vertical
comparison possible. The caption band repeats each number as one sentence and
names the panel that supports it (`panel 02 · Precipitation`).

A side column carries the year's headline numbers (crop and CDL purity, area,
coverage, rain, temperature, GDD) and up to three generated "reading across
panels" sentences built from the plotted values, e.g. "NDVI went 0.48→0.84
between Jul 05 and Aug 09, while 72 mm of rain fell in the same 35 days."

## Notable events

`src/scripts/lib/field_events.py` turns the aligned series into numbered
callouts. Every caption repeats the measured date and value; nothing is
hand-written per field or year. Thresholds are module constants:

| Rule | Threshold | Cap shown | 2021 fires |
| --- | --- | --- | --- |
| Heavy rain | daily `PRECTOTCORR ≥ 40 mm` | 2 wettest | 3 days; 78.5 mm (06-24) and 55.6 mm (05-16) shown |
| Hot day | `T2M_MAX ≥ 32 °C` | hottest only | 17 days; 33.7 °C on 08-26 |
| Cool spell | `T2M ≤ 10 °C` for ≥ 5 consecutive days, Apr 1–Oct 31 | most recent | 10-day spell 04-13 → 04-22 (the late-October cold starts on 10-28 and is cut by the season end, so it is not reported as a spell) |
| Frost window | first/last `T2M_MIN ≤ 0 °C` | header only | last spring 04-22, first autumn 11-02 |
| Rapid NDVI rise | consecutive scenes `Δ ≥ +0.15` | largest | 08-09, +0.36 since 07-05 |
| NDVI dip | consecutive scenes `Δ ≤ −0.15` | largest | 09-28, −0.53 since 08-09 |

Rules that would mislead are deliberately silent:

- a scene with no valid in-field NDVI breaks the step — the two scenes either
  side are **not** bridged into a fake jump;
- cool spells are restricted to the growing season so winter does not produce a
  six-week "cool spell";
- the cap is stated in the caption ("3 days ≥ 40 mm this year") so a truncated
  list is never mistaken for the whole year.

Event numbers run left to right in a timeline strip above panel 01. Each number
also draws a dashed guide, in its event colour, down through all four panels, and
the caption band repeats it as one generated sentence tagged with the panel that
owns the metric (`panel 01 · NDVI`, `panel 02 · Precipitation`,
`panel 03 · Temperature`). Frost has no badge: it is a window, printed in the
header and marked on panel 03.

## Map panel contract

The boundary is drawn in the shared field-local frame (`src/scripts/lib/field_frame.py`),
not in degrees:

- UTM metres, origin at the rotated SW corner, auto-rotation to fit the panel;
  the applied tilt is printed on the x-axis label;
- tick axes carry distance — no scale bar;
- boxed true-north arrow, counter-rotated, placed in a small right-hand band so
  it never sits on the boundary;
- Esri World Imagery under the polygon, with attribution;
- a 4 % viewport margin so the footprint never touches a panel edge.

## Review checklist before committing a figure

1. No empty or half-covered panel; every panel carries a title, a unit, and, if
   it has one, a legend. A real gap must be labelled with its month and count
   (2024 shows "no Aug scene", 2022 shows "8 of 9 scenes").
2. Shared axis: the four panels start and end on the same dates, month ticks
   line up, and every numbered badge has a guide that reaches all four panels.
3. Map panel: metre axes, rotation note, north arrow clear of the boundary and
   titles, basemap present.
4. Crop label and percentage match the CDL table for that exact year.
5. Legends/labels legible at README size; NDVI stays 0–1, precipitation in mm,
   temperature in °C, GDD in °C·day.
6. Numbers recomputable from the CSV/manifest — no hard-coded totals.

## Extending

- Another field: pass `--field-slug` and `--year`; the script fails loudly if the
  year has no Sentinel entry or no CDL row.
- Another grower/farm: `--grower-slug` / `--farm-slug` (defaults read
  `AG_GROWER_SLUG` / `AG_FARM_SLUG`).
