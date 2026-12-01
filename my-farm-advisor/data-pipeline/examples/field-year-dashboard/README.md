# Examples — field-year-dashboard

Committed gallery renders for the
[field-year dashboard](../../field-year-dashboard/README.md) workflow.
All three are produced by one run of
`src/scripts/reporting/generate_field_year_dashboard.py` against the
`mo-grower / hibler-farms` runtime tree; the runtime itself is never committed.

| Figure | Shows |
| --- | --- |
| `output/50ac-bttms_2021_dashboard.png` | Prototype: `50ac-bttms`, 2021, CDL **Soybeans 100.0 %**. Four core panels plus an SPI stretch panel on one shared date axis — 01 NDVI (9 scenes, peak 0.84 on 2021-08-09), 02 precipitation (daily bars + cumulative 1,125 mm), 03 temperature (33.7 °C max / −21.7 °C min, 17 days ≥ 32 °C, frost Apr 22 – Nov 02), 04 cumulative GDD (2,266 °C·day base 10 °C), 05 SPI-3 (+1.02 at the NDVI peak, −1.01 in September) — plus the field boundary on Esri World Imagery in the field-local metre frame, a numbered event timeline, and a side column of headline numbers and cross-panel notes |
| `output/50ac-bttms_2021_summary.json` | The same run, machine-readable: coverage, headline metrics, NDVI peak, the 2021 SPI-3 series with classes, and all six detected events with ISO dates, values, units, and owning panels |
| `output/50ac-bttms_all_years.png` | The every-year strip for the same field, 2021–2025: Soybeans, Corn, Soybeans, Corn, Soybeans by CDL, with monthly precipitation bars and the one honest gap (2024 has no August scene) labelled in the panel title |

Regenerate:

```bash
export DATA_PIPELINE_DATA_ROOT=/absolute/path/to/my-farm-advisor-runtime
cd my-farm-advisor/data-pipeline
"${DATA_PIPELINE_DATA_ROOT}/data-pipeline/.venv/bin/python" \
  src/scripts/reporting/generate_field_year_dashboard.py \
  --field-slug 50ac-bttms --year 2021 \
  --out-dir examples/field-year-dashboard/output
```

Regenerated PNGs are vision-reviewed against the five-point gate in
`CONTRIBUTING.md` before they are committed.
