# Examples — field-year-dashboard

Committed gallery renders for the [field-year dashboard](../README.md) workflow.
Both are produced by one run of
`src/scripts/reporting/generate_field_year_dashboard.py` against the
`mo-grower / hibler-farms` runtime tree; the runtime itself is never committed.

| Figure | Shows |
| --- | --- |
| `output/50ac-bttms_2021_dashboard.png` | Prototype: `50ac-bttms`, 2021, CDL **Soybeans 100.0 %** — boundary on Esri World Imagery in the field-local metre frame, 9-scene NDVI curve (peak 0.84 on 2021-08-09), daily precipitation and cumulative GDD (1,125 mm / 2,266 GDD), and six numbered event callouts (78.5 mm rain 06-24, 55.6 mm 05-16, greening +0.36, hottest day 33.7 °C 08-26, cool spell 04-13 → 04-22, senescence −0.53 on 09-28) |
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
