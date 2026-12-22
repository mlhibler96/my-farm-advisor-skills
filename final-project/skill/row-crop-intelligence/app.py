"""Row Crop Intelligence Data Dashboard (reference implementation: Hibler Farms).

A reusable Dash + Plotly decision-support dashboard for a multi-field row-crop
farm. It reads compact dashboard-ready CSV/JSON/GeoJSON files from an external
data directory, so no grower data or raw uploads live in this skill checkout.

Environment:
  ROW_CROP_DASHBOARD_DATA  Path to the dashboard data directory. Defaults to
                           ./data next to this file for local reference runs.
  DASHBOARD_USERNAME       Optional Basic Auth username (default: hibler).
  DASHBOARD_PASSWORD       Optional Basic Auth password; auth is enabled when set.
                           May be supplied in a gitignored .env next to app.py.

Run locally:  python app.py
Production:   gunicorn -b 127.0.0.1:8050 app:server
"""
from __future__ import annotations

import json
import os
import secrets
from pathlib import Path

import numpy as np
import pandas as pd
from dash import Dash, Input, Output, dash_table, dcc, html
from flask import Response, request

from src.charts import (
    CROP_COLORS,
    build_2026_crop_map,
    build_2026_fertilizer_chart,
    build_2026_timeline,
    build_2026_yield_map,
    build_2026_yield_ranking,
    build_csi_chart,
    build_field_ranking,
    build_filtered_field_map,
    build_ndvi_figure,
    build_overview_matrix,
    build_ph_distribution,
    build_soil_map,
    build_weather_variability,
    build_stress_map,
)

BASE = Path(__file__).resolve().parent
# Keep generated/operational data outside the skill tree; point this at the
# runtime dashboard directory (for example final-project/data in this workspace).
DATA = Path(os.environ.get("ROW_CROP_DASHBOARD_DATA", str(BASE / "data"))).expanduser().resolve()


def _load_dotenv(path: Path) -> None:
    """Load simple KEY=VALUE pairs from a local .env file without extra deps."""
    if not path.exists():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(BASE / ".env")

_REQUIRED_DATA_FILES = (
    "dashboard_fields.csv",
    "dashboard_summary.json",
    "field_boundaries.geojson",
    "weather_monthly.csv",
    "weather_yearly.csv",
    "ndvi_timeseries.csv",
    "field_crops_2021_2026.csv",
    "operations_2026.csv",
    "operations_2026_excluded.csv",
)
_missing_data = [name for name in _REQUIRED_DATA_FILES if not (DATA / name).exists()]
if _missing_data:
    raise SystemExit(
        f"Dashboard data directory {DATA} is missing: {', '.join(_missing_data)}. "
        "Set ROW_CROP_DASHBOARD_DATA to a directory produced by the prepare scripts "
        "or the final-project runtime data folder."
    )

fields = pd.read_csv(DATA / "dashboard_fields.csv")
summary = json.loads((DATA / "dashboard_summary.json").read_text())
geojson = json.loads((DATA / "field_boundaries.geojson").read_text())
monthly = pd.read_csv(DATA / "weather_monthly.csv")
yearly = pd.read_csv(DATA / "weather_yearly.csv")
ndvi_ts = pd.read_csv(DATA / "ndvi_timeseries.csv")
crops = pd.read_csv(DATA / "field_crops_2021_2026.csv")
ops_2026 = pd.read_csv(DATA / "operations_2026.csv")
ops_2026_excluded = pd.read_csv(DATA / "operations_2026_excluded.csv")

FIELD_IDS = sorted(fields["field_id"].tolist())
FIELD_LOOKUP = fields.set_index("field_id")
CROP_SEQUENCES = {
    fid: " → ".join(group.sort_values("year")["dominant_crop"].astype(str).tolist())
    for fid, group in crops.groupby("field_id")
}
MAP_YEARS = sorted(crops["year"].dropna().astype(int).unique().tolist())
MAP_CROPS = sorted(crops["dominant_crop"].dropna().astype(str).unique().tolist())
MAP_MAX_ACRES = float(np.ceil(fields["area_acres"].max() / 5.0) * 5.0)
MAP_YIELD_MAX = 200.0
_PLANT_DATES = pd.to_datetime(fields["planting_date"], errors="coerce").dropna()
_HARVEST_DATES = pd.to_datetime(fields["harvest_date"], errors="coerce").dropna()
PLANT_MIN_DATE = _PLANT_DATES.min().date().isoformat()
PLANT_MAX_DATE = _PLANT_DATES.max().date().isoformat()
HARVEST_MIN_DATE = _HARVEST_DATES.min().date().isoformat()
HARVEST_MAX_DATE = _HARVEST_DATES.max().date().isoformat()


def fmt(value, digits=1, suffix=""):
    if pd.isna(value):
        return "n/a"
    return f"{value:,.{digits}f}{suffix}"


def tag(text, kind="neutral"):
    return html.Span(text, className=f"tag tag-{kind}")


def kpi_card(label, value, sub, accent="", content=None):
    body = [
        html.Div(label, className="kpi-label"),
        html.Div(value, className="kpi-value"),
    ]
    if content is not None:
        body.append(content)
    else:
        body.append(html.Div(sub, className="kpi-sub"))
    return html.Div(body, className=f"kpi-card {accent}".strip())


def build_header():
    return html.Div(className="topbar", children=html.Div(className="topbar-inner", children=[
        html.Div("Row Crop Intelligence · My Farm Advisor", className="eyebrow"),
        html.H1("Row Crop Intelligence Data Dashboard — Hibler Farms"),
        html.P(
            "Decision-support view combining actual 2026 AgFiniti field operations and harvest outcomes "
            "with exploratory analysis, geospatial soil and stress maps, crop health, weather and climate variability, "
            "and soil sustainability indicators across all 40 fields."
        ),
        html.Div(className="meta-strip", children=[
            html.Span([html.Strong("40"), " fields in scope"], className="meta-pill"),
            html.Span([html.Strong(f"{summary['total_acres']:,.1f}"), " acres"], className="meta-pill"),
            html.Span("Lafayette County, Missouri", className="meta-pill"),
            html.Span("2026 AgFiniti operations + harvest 36/40", className="meta-pill"),
            html.Span("CDL + Weather 2021–2025", className="meta-pill"),
            html.Span("SSURGO soil 40/40", className="meta-pill"),
            html.Span("Sentinel NDVI 3/40", className="meta-pill"),
        ]),
    ]))


def build_kpis():
    rot_share = summary["rotation_diverse_share_pct"]
    mini = html.Div(className="kpi-mini", children=[
        html.Div([html.Span("Topsoil organic matter"), html.B(f"{summary['average_soil_organic_matter_pct']:.2f}%")], className="kpi-mini-row"),
        html.Div([html.Span("Root-zone AWC"), html.B(f"{summary['average_rootzone_awc_in']:.1f} in")], className="kpi-mini-row"),
        html.Div([html.Span("Fields w/ shallow restriction"), html.B(f"{summary['shallow_restriction_share_pct']:.0f}%")], className="kpi-mini-row"),
    ])
    return html.Div(className="kpi-grid", children=[
        kpi_card("Total field count", "40", "All Hibler fields · 40/40 with soil, weather, CDL & 2026 operations"),
        kpi_card("Total acreage", f"{summary['total_acres']:,.1f} ac", "Boundary-derived area across 40 parcels"),
        kpi_card(
            "Average NDVI", f"{summary['average_ndvi']:.3f}",
            f"{summary['ndvi_fields_observed']} of 40 fields observed · 2021–2025 Sentinel-2",
            accent="accent-gold",
        ),
        kpi_card(
            "Average rainfall", f"{summary['average_annual_rainfall_mm']:,.0f} mm/yr",
            f"2021–2025 annual mean · {summary['average_growing_season_rainfall_mm']:,.0f} mm Apr–Oct",
            accent="accent-blue",
        ),
        kpi_card(
            "Average soil health score", f"{summary['average_soil_health_score']:.1f} / 100",
            "SSURGO composite · higher = healthier soil",
            accent="accent-clay",
        ),
        kpi_card(
            "Sustainability indicators", [f"{rot_share:.0f}% ", html.Small("diversified")],
            "", accent="", content=mini,
        ),
    ])


def build_overview_tab():
    top_risk = fields.nlargest(5, "crop_stress_indicator")
    top_health = fields.nlargest(5, "soil_health_score")
    risk_items = []
    for i, row in enumerate(top_risk.itertuples(), 1):
        drivers = []
        if row.rotation_risk >= 50:
            drivers.append("rotation")
        if row.soil_limitation >= 30:
            drivers.append("soil limits")
        risk_items.append(html.Li([
            html.Strong(f"{i}. {row.field_id}"), f" — CSI {row.crop_stress_indicator:.1f}",
            html.Span(f" ({', '.join(drivers) if drivers else 'climate'})", className="kpi-sub"),
        ]))
    heal_items = [
        html.Li([html.Strong(row.field_id), f" — soil health {row.soil_health_score:.1f} · {row.drainage_class}"])
        for row in top_health.itertuples()
    ]
    driest = yearly.loc[yearly["annual_precip_mm"].idxmin()]
    wettest = yearly.loc[yearly["annual_precip_mm"].idxmax()]
    hottest = yearly.loc[yearly["heat_days_gs"].idxmax()]
    longest_dry = yearly.loc[yearly["dry_spell_days_gs"].idxmax()]
    return html.Div(children=[
        html.Div(className="section-head", children=[
            html.H2("Decision Brief"),
            html.P("A farm-wide read of where the 40 fields stand, which fields need attention first, and what the evidence can and cannot support."),
        ]),
        html.Div(className="grid-3", children=[
            html.Div(className="insight-card warn", children=[
                html.H4("At-risk watchlist"),
                html.P("Highest Crop Stress Indicator — rotation, drainage, and soil limitations compound."),
                html.Ul(risk_items, className="field-list"),
            ]),
            html.Div(className="insight-card good", children=[
                html.H4("Healthy core"),
                html.P("Highest soil health scores — well-drained, higher-functioning soils."),
                html.Ul(heal_items, className="field-list"),
            ]),
            html.Div(className="insight-card blue", children=[
                html.H4("Weather & climate signal"),
                html.P([
                    f"{int(driest['year'])} was the driest year ({driest['annual_precip_mm']:.0f} mm; {driest['gs_precip_mm']:.0f} mm growing season), "
                    f"{int(wettest['year'])} the wettest ({wettest['annual_precip_mm']:.0f} mm). ",
                    f"Heat days peaked in {int(hottest['year'])} ({hottest['heat_days_gs']:.0f} days ≥32°C) and the longest dry spell was "
                    f"{longest_dry['dry_spell_days_gs']:.0f} days in {int(longest_dry['year'])}.",
                ]),
                html.P("All fields share 2 nearby NASA POWER grid cells, so seasonal timing matters more than field-to-field climate differences.", className="kpi-sub"),
            ]),
        ]),
        html.Div(className="panel", style={"marginTop": "14px"}, children=[
            html.H3("2026 actual season snapshot — AgFiniti field operations"),
            html.P(
                "All 119 uploaded 2026 AgFiniti exports were spatially assigned to the 40 field boundaries. "
                "2026 crop and harvest figures below are actual farm operations, not USDA CDL estimates.",
                className="panel-sub",
            ),
            html.Div(className="metric-grid", style={"gridTemplateColumns": "repeat(4, minmax(0, 1fr))"}, children=[
                html.Div(className="metric-tile", children=[
                    html.Div("2026 dry yield · Corn", className="lbl"),
                    html.Div(f"{summary['crop_yields_2026_bu_ac'].get('Corn', 0):.1f} bu/ac", className="val"),
                    html.Div(f"{summary['crop_2026_counts'].get('Corn', 0)} fields · 17 usable harvest logs", className="sub"),
                ]),
                html.Div(className="metric-tile", children=[
                    html.Div("2026 dry yield · Soybeans", className="lbl"),
                    html.Div(f"{summary['crop_yields_2026_bu_ac'].get('Soybeans', 0):.1f} bu/ac", className="val"),
                    html.Div(f"{summary['crop_2026_counts'].get('Soybeans', 0)} fields · 19 usable harvest logs", className="sub"),
                ]),
                html.Div(className="metric-tile", children=[
                    html.Div("2026 dry production", className="lbl"),
                    html.Div(f"{summary['total_dry_bushels_2026']:,.0f} bu", className="val"),
                    html.Div(f"{summary['harvested_acres_2026']:,.1f} harvested acres across 36 fields", className="sub"),
                ]),
                html.Div(className="metric-tile", children=[
                    html.Div("Double-crop wheat seeded", className="lbl"),
                    html.Div(f"{summary['double_crop_wheat_acres_2026']:,.1f} ac", className="val"),
                    html.Div(f"4 fields sown Oct 27–30, 2026 for 2027 harvest", className="sub"),
                ]),
            ]),
            html.Div(className="callout", children=[
                html.Strong("2026 harvest gaps: "),
                "no usable harvest record for " + ", ".join(summary["harvest_gap_fields_2026"]) +
                " (12ac-flot and 35ac-flot have only tiny ~0.02–0.03 ac logs; 20ac-bighouse and back-38ac-bighouse had no harvest log in the upload). "
                "Open the 2026 Season tab for maps, rankings, timeline, NH3 applications, and field-level operations.",
            ]),
        ]),
        html.Div(className="panel", style={"marginTop": "14px"}, children=[
            dcc.Graph(id="overview-matrix", figure=build_overview_matrix(fields), config={"displaylogo": False, "responsive": True}),
            html.Div(className="callout", children=[
                html.Strong("Reading the matrix: "),
                "fields toward the upper-left combine weaker soil health with higher stress and deserve first scouting, drainage, and soil-building attention. "
                "Bubble size is acreage; color is 2026 crop. Use the Field Explorer to inspect any parcel.",
            ]),
        ]),
        html.Div(className="grid-2", children=[
            html.Div(className="panel", children=[
                html.H3("Recommended actions"),
                html.Ol(className="field-list", children=[
                    html.Li([html.Strong("Start with the watchlist "), f"({', '.join(fields.nlargest(5, 'crop_stress_indicator')['field_id'].tolist())}): field-check drainage, stand establishment, and compaction before the next input decision."]),
                    html.Li([html.Strong("Break monoculture cycles "), "on 12ac-flot and 20ac-bighouse (rotation risk 100 over 2021–2026; both were corn again in 2026). Both also lack usable 2026 harvest logs — verify yield monitor data and plan a soybean or cover-crop window for 2027."]),
                    html.Li([html.Strong("Review low-yielding 2026 soybean fields "), "— backside-2 (33.5 bu/ac), 56-ac-ttfarm (35.2), and 17ac-iwillis (38.6) were all double-cropped to winter wheat in late October; check fertility, drainage, and harvest timing before repeating the rotation."]),
                    html.Li([html.Strong("Close harvest-log and fall-fertility gaps "), "— 12ac-flot, 20ac-bighouse, 35ac-flot, and back-38ac-bighouse need usable harvest logs; the 2026 export also contains only fall NH3 passes (18 fields) and lacks spring P/K and other fertilizer operations."]),
                    html.Li([html.Strong("Target soil sampling and expand monitoring "), "toward low-OM / low-pH fields and fields with shallow restrictive layers, and expand Sentinel NDVI beyond 3 of 40 fields before making canopy-based interventions."]),
                ]),
            ]),
            html.Div(className="panel", children=[
                html.H3("What is driving the signal"),
                html.P("Crop stress is most strongly associated with rotation continuity, then drainage and soil physical limits. Weather varies by year but is nearly uniform across the farm."),
                html.Div(className="metric-grid", children=[
                    html.Div(className="metric-tile", children=[html.Div("Higher stress band", className="lbl"), html.Div(f"{(fields['stress_band'] == 'Higher').sum()} fields", className="val"), html.Div("CSI ≥ 55", className="sub")]),
                    html.Div(className="metric-tile", children=[html.Div("Moderate stress", className="lbl"), html.Div(f"{(fields['stress_band'] == 'Moderate').sum()} fields", className="val"), html.Div("CSI 40–55", className="sub")]),
                    html.Div(className="metric-tile", children=[html.Div("Poorly drained", className="lbl"), html.Div(f"{(fields['drainage_class'] == 'Poorly drained').sum()} fields", className="val"), html.Div(f"{(fields['drainage_class'] == 'Poorly drained').sum()} of 40", className="sub")]),
                    html.Div(className="metric-tile", children=[html.Div("Continuous same crop", className="lbl"), html.Div(f"{(fields['rotation_risk'] == 100).sum()} fields", className="val"), html.Div("100% rotation risk, 2021–2026", className="sub")]),
                ]),
                html.Div(className="coverage-note", style={"marginTop": "12px"}, children=[
                    html.Strong("Coverage note: "),
                    "NDVI is available for 14ac, 12ac-kev, and 50ac-bttms only; 2026 AgFiniti harvest logs are usable for 36/40 fields. "
                    "Farm-wide conclusions rely on soil, weather, CDL (2021–2025), 2026 operations, and rotation data covering all 40 fields.",
                ]),
            ]),
        ]),
    ])


def build_season_2026_tab():
    usable = fields[fields["usable_harvest"].fillna(False).astype(bool) & fields["yield_bu_ac"].notna()].copy()
    corn = usable[usable["crop_2026"] == "Corn"]
    soy = usable[usable["crop_2026"] == "Soybeans"]
    corn_avg = summary["crop_yields_2026_bu_ac"].get("Corn", 0.0)
    soy_avg = summary["crop_yields_2026_bu_ac"].get("Soybeans", 0.0)
    top_corn = corn.nlargest(1, "yield_bu_ac").iloc[0] if len(corn) else None
    low_corn = corn.nsmallest(1, "yield_bu_ac").iloc[0] if len(corn) else None
    top_soy = soy.nlargest(1, "yield_bu_ac").iloc[0] if len(soy) else None
    low_soy = soy.nsmallest(3, "yield_bu_ac") if len(soy) else soy
    r_soil = usable["yield_bu_ac"].corr(usable["soil_health_score"])
    r_csi = usable["yield_bu_ac"].corr(usable["crop_stress_indicator"])
    r_rot = usable["yield_bu_ac"].corr(usable["rotation_risk"])
    corn_n = summary["crop_2026_counts"].get("Corn", 0)
    soy_n = summary["crop_2026_counts"].get("Soybeans", 0)
    plant_dates = pd.to_datetime(fields["planting_date"], errors="coerce")
    first_plant = plant_dates.min()
    last_plant = plant_dates.max()
    mean_plant = plant_dates.mean()

    kpis = html.Div(className="kpi-grid", children=[
        kpi_card(
            "2026 planted crop mix", f"{corn_n} Corn · {soy_n} Soy",
            "40/40 fields with spring planting or seeding logs",
        ),
        kpi_card(
            "2026 average dry yield", f"{corn_avg:.1f} / {soy_avg:.1f}",
            "Corn / soybean bu/ac · area-weighted dry yield",
            accent="accent-gold",
        ),
        kpi_card(
            "2026 dry production", f"{summary['total_dry_bushels_2026']:,.0f} bu",
            f"{summary['fields_with_usable_harvest_2026']} of 40 fields · {summary['harvested_acres_2026']:,.1f} harvested acres",
            accent="accent-clay",
        ),
        kpi_card(
            "Harvest log coverage", f"{summary['fields_with_usable_harvest_2026']} / 40",
            "Gaps: " + ", ".join(summary["harvest_gap_fields_2026"]),
            accent="accent-red",
        ),
        kpi_card(
            "Fall 2026 NH3 applications",
            f"{summary['nh3_total_n_lb_2026']:,.0f} lb N",
            f"{summary['nh3_fields_2026']} fields · ~{summary['nh3_avg_rate_lb_ac_2026']:.0f} lb NH3/ac (~{summary['nh3_avg_n_lb_ac_2026']:.0f} lb N/ac) · Nov 13–24",
            accent="accent-blue",
        ),
        kpi_card(
            "Double-crop wheat seeded", f"{summary['double_crop_wheat_acres_2026']:,.1f} ac",
            "4 fields · sown Oct 27–30, 2026 for 2027 harvest",
        ),
    ])

    insight_cards = html.Div(className="grid-3", children=[
        html.Div(className="insight-card good", children=[
            html.H4("2026 crop mix & planting window"),
            html.P(
                f"All 40 fields have 2026 spring planting/seeding logs: {corn_n} corn and {soy_n} soybeans. "
                f"Planting ran {first_plant:%b %d}–{last_plant:%b %d}, 2026 (mean {mean_plant:%b %d}). "
                "Corn fields (21) were all logged as Planting; soybean fields include both Planting (7) and Seeding (14) operations, with two fields carrying split operations."
            ),
            html.P(
                "Products logged: 5 corn hybrids (6n54 vt2p, 7b14 pce, 6g88 ve, 4w32 pce, 5c11 pce) and 5 soybean varieties (Burrus 3966E, 3578E, 3578ESDT, 3830E, 3966e).",
                className="kpi-sub",
            ),
        ]),
        html.Div(className="insight-card gold", children=[
            html.H4("2026 yield standouts"),
            html.P(
                f"Corn averaged {corn_avg:.1f} bu/ac dry; high field {top_corn['field_id']} at {top_corn['yield_bu_ac']:.1f} bu/ac "
                f"({top_corn['yield_vs_crop_avg_pct']:.0f}% of crop average), low {low_corn['field_id']} at {low_corn['yield_bu_ac']:.1f} "
                f"({low_corn['yield_vs_crop_avg_pct']:.0f}%)."
            ),
            html.P(
                f"Soybeans averaged {soy_avg:.1f} bu/ac dry; high field {top_soy['field_id']} at {top_soy['yield_bu_ac']:.1f} bu/ac "
                f"({top_soy['yield_vs_crop_avg_pct']:.0f}% of crop average). The three lowest soybean fields — "
                + ", ".join(f"{r.field_id} ({r.yield_bu_ac:.1f})" for r in low_soy.itertuples()) +
                " — were all seeded to winter wheat in late October 2026."
            ),
        ]),
        html.Div(className="insight-card blue", children=[
            html.H4("What 2026 yield tracks"),
            html.P(
                f"Across the {len(usable)} harvested fields, dry yield correlates with soil health (r = {r_soil:+.2f}), "
                f"Crop Stress Indicator (r = {r_csi:+.2f}), and rotation risk (r = {r_rot:+.2f}). "
                "These are descriptive one-season associations, not causal effects."
            ),
            html.P(
                "All fields share 2 nearby NASA POWER weather cells and the weather layer covers 2021–2025 (not 2026); "
                "2026 yield differences therefore cannot be attributed to field-specific weather.",
                className="kpi-sub",
            ),
        ]),
    ])

    table_df = fields.sort_values(
        ["crop_2026", "yield_bu_ac"], ascending=[True, False], na_position="last"
    )
    table_records = []
    for r in table_df.itertuples():
        repeat = bool(r.rotation_repeat_2026) if pd.notna(r.rotation_repeat_2026) else False
        table_records.append({
            "field_id": r.field_id,
            "area_acres": f"{r.area_acres:.1f}",
            "crop_2026": r.crop_2026,
            "planting_date": "" if pd.isna(r.planting_date) else str(r.planting_date),
            "planting_product": "" if pd.isna(r.planting_product) else str(r.planting_product),
            "planting_acres": "" if pd.isna(r.planting_acres) else f"{r.planting_acres:.1f}",
            "harvest_date": "" if pd.isna(r.harvest_date) else str(r.harvest_date),
            "harvested_acres": "" if pd.isna(r.harvested_acres) or r.harvested_acres == 0 else f"{r.harvested_acres:.1f}",
            "yield_bu_ac": "" if pd.isna(r.yield_bu_ac) or not bool(r.usable_harvest) else f"{r.yield_bu_ac:.1f}",
            "yield_vs_crop_avg_pct": "" if pd.isna(r.yield_vs_crop_avg_pct) or not bool(r.usable_harvest) else f"{r.yield_vs_crop_avg_pct:.0f}%",
            "harvest_moisture_pct": "" if pd.isna(r.harvest_moisture_pct) or not bool(r.usable_harvest) else f"{r.harvest_moisture_pct:.1f}",
            "harvest_status": r.harvest_status,
            "fall_wheat": "" if pd.isna(r.fall_crop) else f"{r.fall_crop} {r.fall_seeding_acres:.1f} ac",
            "fert_n_lb_ac": "" if pd.isna(r.fert_n_lb_ac) else f"{r.fert_n_lb_ac:.1f}",
            "rotation_2025_26": f"{r.crop_2025} → {r.crop_2026}" + (" (repeat)" if repeat else ""),
        })
    columns = [
        {"name": "Field", "id": "field_id"},
        {"name": "Acres", "id": "area_acres"},
        {"name": "2026 crop", "id": "crop_2026"},
        {"name": "Plant date", "id": "planting_date"},
        {"name": "Hybrid / variety", "id": "planting_product"},
        {"name": "Planted ac", "id": "planting_acres"},
        {"name": "Harvest date", "id": "harvest_date"},
        {"name": "Harvested ac", "id": "harvested_acres"},
        {"name": "Dry yield (bu/ac)", "id": "yield_bu_ac"},
        {"name": "vs crop avg", "id": "yield_vs_crop_avg_pct"},
        {"name": "Moisture %", "id": "harvest_moisture_pct"},
        {"name": "Harvest status", "id": "harvest_status"},
        {"name": "Fall wheat", "id": "fall_wheat"},
        {"name": "Fall NH3 N (lb/ac)", "id": "fert_n_lb_ac"},
        {"name": "2025 → 2026 crop", "id": "rotation_2025_26"},
    ]
    table = dash_table.DataTable(
        id="season-2026-table",
        columns=columns,
        data=table_records,
        sort_action="native",
        filter_action="native",
        page_action="none",
        fixed_rows={"headers": True},
        style_table={"overflowX": "auto", "maxHeight": "620px", "overflowY": "auto"},
        style_cell={
            "fontFamily": "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif",
            "fontSize": "11.5px", "padding": "6px 9px", "textAlign": "left",
            "borderBottom": "1px solid #ebe5d8", "backgroundColor": "#fffdf8", "color": "#1c2a22",
            "whiteSpace": "nowrap", "minWidth": "68px",
        },
        style_header={
            "fontWeight": "700", "fontSize": "10.5px", "textTransform": "uppercase",
            "letterSpacing": "0.04em", "backgroundColor": "#f1ede2", "color": "#425249",
            "borderBottom": "2px solid #d7d0be",
        },
        style_data_conditional=[
            {"if": {"filter_query": '{crop_2026} = "Corn"', "column_id": "crop_2026"}, "backgroundColor": "#f7ecd4", "color": "#6b4a12", "fontWeight": 700},
            {"if": {"filter_query": '{crop_2026} = "Soybeans"', "column_id": "crop_2026"}, "backgroundColor": "#e0ecdf", "color": "#235239", "fontWeight": 700},
            {"if": {"filter_query": '{harvest_status} = "No harvest record"', "column_id": "harvest_status"}, "backgroundColor": "#f5ded9", "color": "#7d2b22", "fontWeight": 700},
            {"if": {"filter_query": '{harvest_status} = "Incomplete log (0.03 ac)"', "column_id": "harvest_status"}, "backgroundColor": "#f5ded9", "color": "#7d2b22", "fontWeight": 700},
            {"if": {"filter_query": '{harvest_status} = "Incomplete log (0.02 ac)"', "column_id": "harvest_status"}, "backgroundColor": "#f5ded9", "color": "#7d2b22", "fontWeight": 700},
            {"if": {"state": "active"}, "backgroundColor": "#eaf1e8"},
        ],
    )

    return html.Div(children=[
        html.Div(className="section-head", children=[
            html.H2("2026 Season — Actual Field Operations & Harvest Outcomes"),
            html.P(
                "All uploaded 2026 AgFiniti operation exports (planting, seeding, grain harvest, dry fertilizing) were spatially "
                "assigned to the 40 field boundaries. This is actual 2026 farm data, not a USDA CDL crop layer."
            ),
        ]),
        kpis,
        insight_cards,
        html.Div(className="callout", style={"marginTop": "12px"}, children=[
            html.Strong("How 2026 operations were assigned: "),
            "119 AgFiniti zips (118 operation files + 1 boundary polygon) were projected to UTM 15N (EPSG:32615) and joined to the 40 "
            "field boundaries with an exact within-polygon test; per-point Area__ac_ allocates logged acres to each field. Several source labels "
            "differ from the dashboard field_id (e.g., Backside / Richardson Frontside / Back 38, Varner farm + Pasture, Beside house + 6ac corner + 80ac Don), "
            "so spatial assignment overrides the label. Out-of-scope parcels (Wesley Backside, Alfalfa field outside portion, Kevin's 12ac Kev sorghum, Kevin's 14ac MAP), "
            "test/site-verification logs, and a 2024 wheat harvest record on 56-ac-ttfarm were excluded from 2026 totals. See Methods & Notes for details."
        ]),
        html.Div(className="panel", children=[
            dcc.Graph(id="crop-map-2026", figure=build_2026_crop_map(fields, geojson), config={"displaylogo": False, "responsive": True, "scrollZoom": True}),
            html.Div(className="callout", children=[
                html.Strong("2026 crop geography: "),
                f"{corn_n} corn fields and {soy_n} soybean fields cover the 40-field portfolio. "
                "The map colors fields by primary 2026 summer crop confirmed from spring planting/seeding logs; hover for hybrid/variety, planting date, logged acres, and 2021–2026 rotation risk.",
            ]),
        ]),
        html.Div(className="panel", children=[
            dcc.Graph(id="yield-map-2026", figure=build_2026_yield_map(fields, geojson), config={"displaylogo": False, "responsive": True, "scrollZoom": True}),
            html.Div(className="callout", children=[
                html.Strong("Reading the yield map: "),
                f"Color compares each harvested field's area-weighted dry yield with its crop average (corn {corn_avg:.1f} bu/ac; soybeans {soy_avg:.1f} bu/ac). "
                "Grey fields have no usable harvest log. Hover for actual bu/ac, grain moisture, hybrid/variety, harvested acres, and harvest date.",
            ]),
        ]),
        html.Div(className="panel", children=[
            dcc.Graph(id="yield-ranking-2026", figure=build_2026_yield_ranking(fields), config={"displaylogo": False, "responsive": True}),
            html.Div(className="callout", children=[
                html.Strong("Yield ranking read-out: "),
                f"Corn ranged {corn['yield_bu_ac'].min():.1f}–{corn['yield_bu_ac'].max():.1f} bu/ac across {len(corn)} harvested fields "
                f"(area-weighted average {corn_avg:.1f}); soybeans ranged {soy['yield_bu_ac'].min():.1f}–{soy['yield_bu_ac'].max():.1f} bu/ac "
                f"across {len(soy)} fields (average {soy_avg:.1f}). Dry yield uses Yld_Vol_Dr area-weighted by point Area__ac_; "
                "grain moisture is shown in hover and the table below.",
            ]),
        ]),
        html.Div(className="panel", children=[
            dcc.Graph(id="timeline-2026", figure=build_2026_timeline(fields), config={"displaylogo": False, "responsive": True}),
            html.Div(className="callout", children=[
                html.Strong("Operation timing: "),
                f"Spring planting/seeding ran {first_plant:%b %d}–{last_plant:%b %d}, 2026; corn harvest ran Sep 3–Oct 5 and soybean harvest Oct 6–23. "
                "Four fields were seeded to winter wheat Oct 27–30 (17ac-iwillis, backside-2, 56-ac-ttfarm, back-38ac-bighouse; 140.7 ac total for 2027 harvest). "
                "Fall NH3 applications occurred Nov 13–24 on 18 fields after soybean harvest.",
            ]),
        ]),
        html.Div(className="panel", children=[
            dcc.Graph(id="fertilizer-2026", figure=build_2026_fertilizer_chart(fields), config={"displaylogo": False, "responsive": True}),
            html.Div(className="callout", children=[
                html.Strong("Fertilizer caveat: "),
                f"The 2026 upload includes {summary['nh3_fields_2026']} dry-fertilizer logs, all anhydrous ammonia (NH3) applied Nov 13–24, 2026 across "
                f"{ops_2026.loc[ops_2026['operation'] == 'Fertilizing (Dry)', 'area_ac'].sum():,.1f} logged acres. Total logged product is "
                f"{summary['nh3_total_product_lb_2026']:,.0f} lb (~{summary['nh3_total_n_lb_2026']:,.0f} lb N at 82% N). "
                "These are post-harvest applications on soybean stubble and are not a complete 2026 crop-season nutrient budget — spring P/K or other "
                "fertilizer operations were not in the 2026 export set.",
            ]),
        ]),
        html.Div(className="panel", children=[
            html.H3("All 40 fields — 2026 operations & harvest table"),
            html.P(
                "Sorted by 2026 crop then dry yield (highest first); click headers to sort or filter. Use the Field Explorer tab for per-field profiles and NDVI context.",
                className="panel-sub",
            ),
            table,
            html.Div(
                "2026 crop, planting/seeding, harvest, and NH3 values come from AgFiniti operation logs spatially assigned to the 40 boundaries. "
                "Dry yield is area-weighted Yld_Vol_Dr; logged acres are summed point-log areas and may differ slightly from boundary acres. "
                "USDA CDL 2026 is not yet available.",
                className="table-note",
            ),
        ]),
    ])


def build_exploratory_tab():
    low_ph = fields[fields["ph"] < 6.0].sort_values("ph")
    in_band = fields[(fields["ph"] >= 6.0) & (fields["ph"] <= 6.8)]
    pH_median = fields["ph"].median()
    return html.Div(children=[
        html.Div(className="section-head", children=[
            html.H2("Exploratory Visualizations"),
            html.P("Field-ranking comparisons and the soil pH distribution across the 40-field portfolio."),
        ]),
        html.Div(className="panel", children=[
            dcc.Graph(id="ranking-chart", figure=build_field_ranking(fields), config={"displaylogo": False, "responsive": True}),
            html.Div(className="callout", children=[
                html.Strong("What stands out: "),
                f"soil health ranges from {fields['soil_health_score'].min():.1f} ({fields.loc[fields['soil_health_score'].idxmin(), 'field_id']}) to "
                f"{fields['soil_health_score'].max():.1f} ({fields.loc[fields['soil_health_score'].idxmax(), 'field_id']}); crop stress ranges from "
                f"{fields['crop_stress_indicator'].min():.1f} to {fields['crop_stress_indicator'].max():.1f}. "
                "The overlay makes the disconnect visible: some fields with decent soils still rank high on crop stress because of continuous cropping.",
            ]),
        ]),
        html.Div(className="panel", children=[
            dcc.Graph(id="ph-distribution-chart", figure=build_ph_distribution(fields), config={"displaylogo": False, "responsive": True}),
            html.Div(className="callout", children=[
                html.Strong("Soil pH read-out: "),
                f"{len(low_ph)} of 40 fields have topsoil pH below 6.0 "
                f"({int((fields['ph'] < 5.5).sum())} below 5.5), while {len(in_band)} sit in the 6.0–6.8 target band. "
                f"Median pH is {pH_median:.2f}. The most acidic fields are "
                f"{', '.join(f'{r.field_id} ({r.ph:.2f})' for r in low_ph.head(3).itertuples())}. "
                "Very acidic soil can tie up nutrients; confirm with a current soil test before deciding on lime.",
            ]),
        ]),
    ])


def build_maps_tab():
    top_soil = fields.nlargest(3, "soil_health_score")
    low_soil = fields.nsmallest(3, "soil_health_score")
    top_stress = fields.nlargest(3, "environmental_stress_index")
    return html.Div(children=[
        html.Div(className="section-head", children=[
            html.H2("Geospatial Analysis — Two Decision Maps"),
            html.P("Field boundaries coloured by (1) soil health and (2) environmental stress across all 40 Hibler fields. Hover any field for supporting metrics."),
        ]),
        html.Div(className="panel", children=[
            dcc.Graph(id="soil-map", figure=build_soil_map(fields, geojson), config={"displaylogo": False, "responsive": True, "scrollZoom": True}),
            html.Div(className="callout", children=[
                html.Strong("Soil health geography: "),
                f"highest scores are {', '.join(f'{r.field_id} ({r.soil_health_score:.1f})' for r in top_soil.itertuples())}; "
                f"lowest are {', '.join(f'{r.field_id} ({r.soil_health_score:.1f})' for r in low_soil.itertuples())}. "
                f"Poorly drained soils occur on {(fields['drainage_class'] == 'Poorly drained').sum()} fields and "
                f"{int(fields['has_shallow_restriction'].sum())} fields carry a restrictive layer within 100 cm — both lower the score.",
            ]),
        ]),
        html.Div(className="panel", children=[
            dcc.Graph(id="stress-map", figure=build_stress_map(fields, geojson), config={"displaylogo": False, "responsive": True, "scrollZoom": True}),
            html.Div(className="callout", children=[
                html.Strong("Environmental stress geography: "),
                f"highest index values are {', '.join(f'{r.field_id} ({r.environmental_stress_index:.1f})' for r in top_stress.itertuples())}. "
                "Climate stress is nearly uniform across the farm, so the pattern is driven mostly by soil limitation (drainage, AWC, pH, restrictions). "
                "Compare this map with the watchlist to sequence scouting and drainage investment.",
            ]),
        ]),
    ])


def _filtered_map_frame(year, crop_values, acres_range, planting_start, planting_end,
                        harvest_start, harvest_end, yield_range):
    year = int(year or 2026)
    crop_year = crops[crops["year"].astype(int) == year][
        ["field_id", "dominant_crop", "source"]
    ].rename(columns={"dominant_crop": "display_crop"})
    df = fields.merge(crop_year, on="field_id", how="left")

    if crop_values:
        df = df[df["display_crop"].isin(crop_values)]

    if acres_range:
        acre_lo, acre_hi = float(acres_range[0]), float(acres_range[1])
        df = df[(df["area_acres"] >= acre_lo) & (df["area_acres"] <= acre_hi)]

    if year == 2026:
        if planting_start and planting_end:
            p0 = pd.to_datetime(planting_start, errors="coerce")
            p1 = pd.to_datetime(planting_end, errors="coerce")
            narrowed = not (
                pd.notna(p0) and pd.notna(p1)
                and p0.date().isoformat() == PLANT_MIN_DATE
                and p1.date().isoformat() == PLANT_MAX_DATE
            )
            if narrowed and pd.notna(p0) and pd.notna(p1):
                planted = pd.to_datetime(df["planting_date"], errors="coerce")
                df = df[(planted >= p0) & (planted <= p1)]

        if harvest_start and harvest_end:
            h0 = pd.to_datetime(harvest_start, errors="coerce")
            h1 = pd.to_datetime(harvest_end, errors="coerce")
            narrowed = not (
                pd.notna(h0) and pd.notna(h1)
                and h0.date().isoformat() == HARVEST_MIN_DATE
                and h1.date().isoformat() == HARVEST_MAX_DATE
            )
            if narrowed and pd.notna(h0) and pd.notna(h1):
                harvested = pd.to_datetime(df["harvest_date"], errors="coerce")
                df = df[harvested.notna() & (harvested >= h0) & (harvested <= h1)]

        if yield_range:
            y_lo, y_hi = float(yield_range[0]), float(yield_range[1])
            narrowed = y_lo > 0 or y_hi < MAP_YIELD_MAX
            if narrowed:
                usable = df["usable_harvest"].fillna(False).astype(bool)
                y = pd.to_numeric(df["yield_bu_ac"], errors="coerce")
                df = df[usable & y.notna() & (y >= y_lo) & (y <= y_hi)]
    return df.reset_index(drop=True)


def render_map_summary(df, year):
    if df.empty:
        return html.Div(className="map-summary-empty", children=[
            html.Strong("No fields match."),
            html.Div("Adjust the year, crop, acres, or 2026 date/yield filters.", className="table-note"),
        ])
    count = len(df)
    acres = df["area_acres"].sum()
    crop_counts = df["display_crop"].fillna("Unknown").value_counts()
    crop_text = " · ".join(f"{crop}: {int(n)}" for crop, n in crop_counts.items())
    return html.Div(children=[
        html.Div(className="map-summary-line", children=[
            html.Strong(f"{count} of 40 fields"), f" · {acres:,.1f} acres",
        ]),
        html.Div(f"{int(year)} view · {crop_text}", className="table-note"),
    ])


def render_map_field_list(df, year):
    if df.empty:
        return html.Div("No fields to list.", className="table-note")
    ordered = df.sort_values(["display_crop", "field_id"])
    cards = []
    for r in ordered.itertuples():
        rain = f"{r.avg_annual_precip_mm:,.0f} mm/yr"
        gs_rain = f"{r.avg_gs_precip_mm:,.0f} mm Apr–Oct"
        if year == 2026:
            plant = str(r.planting_date) if pd.notna(r.planting_date) else "no planting record"
            harvest = str(r.harvest_date) if pd.notna(r.harvest_date) else "no harvest record"
            usable = bool(r.usable_harvest) if pd.notna(r.usable_harvest) else False
            if usable and pd.notna(r.yield_bu_ac):
                yield_txt = f"{r.yield_bu_ac:.1f} bu/ac ({r.yield_vs_crop_avg_pct:.0f}% of crop avg)"
            else:
                yield_txt = "no usable yield record"
            detail_rows = [
                html.Div([html.Span("Planted"), html.B(plant)]),
                html.Div([html.Span("Harvested"), html.B(harvest)]),
                html.Div([html.Span("Dry yield"), html.B(yield_txt)]),
            ]
        else:
            detail_rows = [
                html.Div([html.Span("Crop source"), html.B(str(r.source))]),
                html.Div([html.Span("Dates / yield"), html.B("2026 only")]),
            ]
        cards.append(html.Div(className="map-field-card", children=[
            html.Div(className="map-field-card-head", children=[
                html.Strong(str(r.field_id)),
                html.Span(f"{r.display_crop} · {r.area_acres:.1f} ac", className="map-field-chip"),
            ]),
            html.Div(className="map-field-detail", children=[
                html.Div([html.Span("Rainfall"), html.B(f"{rain} ({gs_rain})")]),
                *detail_rows,
            ]),
        ]))
    return html.Div(cards)


def render_map_legend(df):
    if df.empty:
        return html.Div("No crop legend (no fields in view).", className="table-note")
    crops_present = [c for c in CROP_COLORS if c in set(df["display_crop"])]
    crops_present += sorted(set(df["display_crop"]) - set(crops_present))
    return html.Div(className="map-crop-legend", children=[
        html.Span("Crop color:"),
        *[
            html.Span(className="map-legend-item", children=[
                html.Span(className="map-legend-swatch", style={"backgroundColor": CROP_COLORS.get(crop, "#9aa79d")}),
                str(crop),
            ])
            for crop in crops_present
        ],
    ])


def build_field_map_tab():
    year_options = [
        {
            "label": f"{y} — " + ("full records (crops, dates, yield)" if y == 2026 else "crop history only (USDA CDL)"),
            "value": y,
        }
        for y in sorted(MAP_YEARS, reverse=True)
    ]
    acre_marks = {0: "0 ac"}
    for tick in [25, 50, 75]:
        if tick < MAP_MAX_ACRES:
            acre_marks[tick] = str(tick)
    acre_marks[int(MAP_MAX_ACRES)] = f"{MAP_MAX_ACRES:.0f}"
    initial_df = _filtered_map_frame(
        2026, [], [0, MAP_MAX_ACRES], None, None, None, None, [0, MAP_YIELD_MAX]
    )
    return html.Div(children=[
        html.Div(className="section-head", children=[
            html.H2("Field Map — Filter All 40 Fields"),
            html.P(
                "Explore every field by year and crop, then narrow by acres and — for 2026 — planting dates, "
                "harvest dates, and dry yield. Rainfall appears in the hover popup and the field list."
            ),
        ]),
        html.Div(className="panel", children=[
            html.Div(className="control-row", children=[
                html.Div(children=[
                    html.Label("Year"),
                    dcc.Dropdown(
                        id="map-year", options=year_options, value=2026, clearable=False,
                        style={"width": "310px"},
                    ),
                ]),
                html.Div(children=[
                    html.Label("Crop type"),
                    dcc.Dropdown(
                        id="map-crop",
                        options=[{"label": c, "value": c} for c in MAP_CROPS],
                        value=[],
                        multi=True,
                        placeholder="All crops",
                        clearable=True,
                        style={"width": "300px"},
                    ),
                ]),
                html.Div(children=[
                    html.Label("Acres"),
                    dcc.RangeSlider(
                        id="map-acres",
                        min=0,
                        max=MAP_MAX_ACRES,
                        step=1,
                        value=[0, MAP_MAX_ACRES],
                        marks=acre_marks,
                        tooltip={"placement": "bottom", "always_visible": False},
                        allowCross=False,
                    ),
                ], style={"minWidth": "260px", "flex": "1 1 260px"}),
            ]),
            html.Div(id="map-2026-controls", style={"display": "block"}, children=[
                html.Div(className="control-row", children=[
                    html.Div(children=[
                        html.Label("Planting date (2026 only)"),
                        dcc.DatePickerRange(
                            id="map-planting-dates",
                            min_date_allowed=PLANT_MIN_DATE,
                            max_date_allowed=PLANT_MAX_DATE,
                            start_date=PLANT_MIN_DATE,
                            end_date=PLANT_MAX_DATE,
                            display_format="MMM D, YYYY",
                            minimum_nights=0,
                            clearable=False,
                            updatemode="bothdates",
                        ),
                    ]),
                    html.Div(children=[
                        html.Label("Harvest date (2026 only)"),
                        dcc.DatePickerRange(
                            id="map-harvest-dates",
                            min_date_allowed=HARVEST_MIN_DATE,
                            max_date_allowed=HARVEST_MAX_DATE,
                            start_date=HARVEST_MIN_DATE,
                            end_date=HARVEST_MAX_DATE,
                            display_format="MMM D, YYYY",
                            minimum_nights=0,
                            clearable=False,
                            updatemode="bothdates",
                        ),
                    ]),
                    html.Div(children=[
                        html.Label("Dry yield (bu/ac, 2026 only)"),
                        dcc.RangeSlider(
                            id="map-yield",
                            min=0,
                            max=MAP_YIELD_MAX,
                            step=5,
                            value=[0, MAP_YIELD_MAX],
                            marks={0: "0", 50: "50", 100: "100", 150: "150", 200: "200"},
                            tooltip={"placement": "bottom", "always_visible": False},
                            allowCross=False,
                        ),
                    ], style={"minWidth": "280px", "flex": "1 1 280px"}),
                ]),
            ]),
            html.Div(id="map-year-note", className="table-note"),
        ]),
        html.Div(className="map-layout", children=[
            html.Div(className="panel map-panel", children=[
                dcc.Graph(
                    id="interactive-field-map",
                    figure=build_filtered_field_map(initial_df, fields, geojson, 2026),
                    config={"displaylogo": False, "responsive": True, "scrollZoom": True},
                ),
                html.Div(id="field-map-legend", children=render_map_legend(initial_df)),
            ]),
            html.Div(className="panel map-side", children=[
                html.H3("Fields in view"),
                html.Div(id="field-map-summary", children=render_map_summary(initial_df, 2026)),
                html.Div(
                    id="field-map-list",
                    className="map-field-list",
                    children=render_map_field_list(initial_df, 2026),
                ),
            ]),
        ]),
    ])


def build_weather_tab():
    metrics = [
        ("Avg annual rainfall", f"{summary['average_annual_rainfall_mm']:,.0f} mm", "2021–2025 mean"),
        ("Growing-season rain", f"{summary['average_growing_season_rainfall_mm']:,.0f} mm", "Apr–Oct mean"),
        ("Growing-season GDD", f"{summary['average_gdd_gs']:,.0f}", "°C·day base 10°C"),
        ("Heat days ≥32°C", fmt(fields["avg_heat_days_gs"].mean(), 1), "Apr–Oct field-year mean"),
        ("Max dry spell", fmt(fields["avg_dry_spell_days_gs"].mean(), 1), "days with <1 mm, Apr–Oct"),
        ("Interannual precip CV", fmt(fields["precip_5y_cv_pct"].mean(), 1, "%"), "5-year mean across fields"),
    ]
    rows_html = []
    for r in yearly.itertuples():
        rows_html.append(html.Tr([
            html.Td(str(int(r.year))),
            html.Td(f"{r.annual_precip_mm:,.1f}"),
            html.Td(f"{r.gs_precip_mm:,.1f}"),
            html.Td(f"{r.gdd_gs:,.0f}"),
            html.Td(f"{r.heat_days_gs:.0f}"),
            html.Td(f"{r.dry_spell_days_gs:.1f}"),
        ]))
    driest = yearly.loc[yearly["annual_precip_mm"].idxmin()]
    wettest = yearly.loc[yearly["annual_precip_mm"].idxmax()]
    hottest = yearly.loc[yearly["heat_days_gs"].idxmax()]
    longest_dry = yearly.loc[yearly["dry_spell_days_gs"].idxmax()]
    year_strip = html.Div(className="weather-year-strip", children=[
        html.Div(className="weather-year-card", children=[
            html.Div(str(int(r.year)), className="weather-year-title"),
            html.Div(className="weather-year-row", children=[html.Span("Annual rain"), html.B(f"{r.annual_precip_mm:,.0f} mm")]),
            html.Div(className="weather-year-row", children=[html.Span("Growing-season rain"), html.B(f"{r.gs_precip_mm:,.0f} mm")]),
            html.Div(className="weather-year-row", children=[html.Span("Growing-season GDD"), html.B(f"{r.gdd_gs:,.0f}")]),
            html.Div(className="weather-year-row", children=[html.Span("Heat days ≥32°C"), html.B(f"{r.heat_days_gs:.0f}")]),
            html.Div(className="weather-year-row", children=[html.Span("Longest dry spell"), html.B(f"{r.dry_spell_days_gs:.1f} days")]),
        ])
        for r in yearly.itertuples()
    ])
    return html.Div(children=[
        html.Div(className="section-head", children=[
            html.H2("Weather & Climate — Year-by-Year Patterns"),
            html.P("Five years of daily NASA POWER weather shown as one small chart per year for rainfall and growing-season heat, plus a farm-level year table."),
        ]),
        html.Div(className="metric-grid", style={"gridTemplateColumns": "repeat(6, minmax(0, 1fr))"}, children=[
            html.Div(className="metric-tile", children=[html.Div(lbl, className="lbl"), html.Div(val, className="val"), html.Div(sub, className="sub")])
            for lbl, val, sub in metrics
        ]),
        html.Div(className="panel", style={"marginTop": "14px"}, children=[
            dcc.Graph(id="weather-chart", figure=build_weather_variability(monthly), config={"displaylogo": False, "responsive": True}),
            year_strip,
            html.Div(className="grid-2", style={"marginTop": "10px"}, children=[
                html.Div(className="insight-card blue", children=[
                    html.H4("Temporal signal"),
                    html.P([
                        f"{int(wettest['year'])} was wettest ({wettest['annual_precip_mm']:.0f} mm annual; {wettest['gs_precip_mm']:.0f} mm growing season), "
                        f"{int(driest['year'])} driest ({driest['annual_precip_mm']:.0f} mm; {driest['gs_precip_mm']:.0f} mm growing season). ",
                        f"{int(hottest['year'])} had the most heat days ({hottest['heat_days_gs']:.0f}) and {int(longest_dry['year'])} the longest dry spell ({longest_dry['dry_spell_days_gs']:.0f} days).",
                    ]),
                    html.P("Seasonal timing — not just annual totals — drives crop exposure; 2023 combined dryness with peak heat."),
                ]),
                html.Div(className="insight-card gold", children=[
                    html.H4("Spatial signal"),
                    html.P("All 40 fields resolve to only 2 nearby weather grid cells. Climate stress ranges narrowly "
                           f"({fields['climate_stress'].min():.1f}–{fields['climate_stress'].max():.1f} out of 100), so field-to-field outcome differences come mainly from soil and management."),
                ]),
            ]),
        ]),
        html.Div(className="panel", children=[
            html.H3("Annual weather summary — farm average across 40 fields"),
            html.Table(className="weights-table", children=[
                html.Thead(html.Tr([html.Th("Year"), html.Th("Annual precip (mm)"), html.Th("Growing-season precip (mm)"),
                                    html.Th("Growing-season GDD"), html.Th("Heat days ≥32°C"), html.Th("Longest dry spell (days)")])),
                html.Tbody(rows_html),
            ]),
            html.Div("Growing season = April 1–October 31. GDD = max((Tmax + Tmin)/2 − 10°C, 0). Values are field averages; fields share two nearby NASA POWER grid cells.", className="table-note"),
        ]),
    ])


def build_soil_tab():
    weights_rows = [
        ("Topsoil organic matter (0–30 cm)", "25%", "0.5% → 3.0%+ mapped 0→1"),
        ("Soil pH suitability", "20%", "1.0 inside pH 6.0–6.8; declines linearly to 0 at 4.5 or 8.5"),
        ("Topsoil available water capacity", "20%", "0.12→0.27 in/in mapped 0→1"),
        ("Cation exchange capacity", "10%", "10→30 cmol(+)/kg mapped 0→1"),
        ("Drainage class", "15%", "Well 1.0; moderately well 0.9; somewhat poor 0.5; poor 0.25"),
        ("Restrictive layers (≤100 cm)", "10%", "No restriction 1.0; deep >100 cm 0.75; shallow 0.35; ≤50 cm 0.15"),
    ]
    weights_body = [
        html.Tr([html.Td(a), html.Td(b, className="num"), html.Td(c)])
        for a, b, c in weights_rows
    ]
    sus = [
        ("Topsoil organic matter", f"{summary['average_soil_organic_matter_pct']:.2f}%", "Mean across 40 fields"),
        ("Rotation diversity", f"{summary['rotation_diverse_share_pct']:.0f}%", "Fields with ≥2 crops, 2021–2026"),
        ("Root-zone AWC", f"{summary['average_rootzone_awc_in']:.1f} in", "Integrated 0–100 cm"),
        ("Shallow restriction", f"{summary['shallow_restriction_share_pct']:.0f}%", "Fields with a layer ≤100 cm"),
    ]
    return html.Div(children=[
        html.Div(className="section-head", children=[
            html.H2("Soil Health & Sustainability — Crop Stress Indicator"),
            html.P("One transparent 0–100 stress metric for every field, with a component breakdown so the score supports decisions rather than hiding them."),
        ]),
        html.Div(className="grid-2", children=[
            html.Div(className="panel", children=[
                html.H3("What the Crop Stress Indicator is"),
                html.P(
                    "The Crop Stress Indicator (CSI) combines three farm-wide stress dimensions into a single 0–100 score for each field. "
                    "Higher values mean more accumulated stress and higher priority for scouting or management change; lower values indicate a more resilient field. "
                    "It is a relative decision-support index built from publicly derived soil/weather data, USDA CDL 2021–2025 rotation records, and 2026 AgFiniti crop operations — not a yield forecast."
                ),
                html.Div(
                    "CSI = 0.40 × Climate Stress + 0.35 × Soil Limitation + 0.25 × Rotation Risk",
                    className="formula",
                ),
                html.Ul(className="field-list", children=[
                    html.Li([html.Strong("Climate stress (40%): "), "50% heat stress (growing-season days ≥32°C, scaled 0–60 days) + 50% moisture stress (growing-season rainfall deficit vs 800 mm and longest dry spell vs 7–30 days)."]),
                    html.Li([html.Strong("Soil limitation (35%): "), "100 − Soil Health Score; captures drainage, AWC, organic matter, pH, CEC, and restrictive layers."]),
                    html.Li([html.Strong("Rotation risk (25%): "), "share of consecutive 2021–2026 crop-year pairs that repeat the same crop (100 = same crop all 6 years; 0 = alternated every year). 2021–2025 dominant crop is from USDA CDL; 2026 crop is from AgFiniti planting/seeding operations."]),
                ]),
                html.Div(className="callout", style={"marginTop": "10px"}, children=[
                    html.Strong("Why NDVI is not a CSI input: "),
                    "Sentinel NDVI exists for only 3 of 40 fields. Keeping CSI on complete 40-field variables prevents unobserved fields from looking artificially healthy or stressed. NDVI is shown separately in the Field Explorer.",
                ]),
            ]),
            html.Div(className="panel", children=[
                html.H3("Soil Health Score components (0–100, higher = healthier)"),
                html.P("Computed for all 40 fields from SSURGO component–horizon records; topsoil properties are weighted by component percentage × 0–30 cm horizon thickness, and root-zone AWC integrates 0–100 cm."),
                html.Table(className="weights-table", children=[
                    html.Thead(html.Tr([html.Th("Component"), html.Th("Weight", className="num"), html.Th("Scoring rule")])),
                    html.Tbody(weights_body),
                ]),
                html.Div(className="metric-grid", style={"marginTop": "12px"}, children=[
                    html.Div(className="metric-tile", children=[html.Div(lbl, className="lbl"), html.Div(val, className="val"), html.Div(sub, className="sub")])
                    for lbl, val, sub in sus
                ]),
                html.Div(className="callout", children=[
                    html.Strong("Sustainability read: "),
                    f"{summary['rotation_diverse_share_pct']:.0f}% of fields have a diversified rotation over 2021–2026, while "
                    f"{(fields['rotation_risk'] == 100).sum()} fields planted the same crop all six years. "
                    f"Average topsoil organic matter is {summary['average_soil_organic_matter_pct']:.2f}% and root-zone AWC averages {summary['average_rootzone_awc_in']:.1f} in; "
                    f"{summary['shallow_restriction_share_pct']:.0f}% of fields have a restrictive layer within 100 cm.",
                ]),
            ]),
        ]),
        html.Div(className="panel", style={"marginTop": "14px"}, children=[
            dcc.Graph(id="csi-chart", figure=build_csi_chart(fields), config={"displaylogo": False, "responsive": True}),
            html.Div(className="callout", children=[
                html.Strong("How to act on it: "),
                "fields at the top combine multiple weighted components (long bars in two or three colors) and are the first candidates for drainage review, rotation planning, and targeted soil sampling. "
                "A high climate-only bar without soil/rotation color points to weather exposure rather than an inherent soil problem.",
            ]),
        ]),
    ])


def render_field_profile(field_id: str):
    row = fields[fields["field_id"] == field_id].iloc[0]
    crop_rows = crops[crops["field_id"] == field_id].sort_values("year")
    chips = []
    for r in crop_rows.itertuples():
        source = str(getattr(r, "source", "") or "")
        if pd.isna(r.cdl_purity_pct):
            purity_txt = "AgFiniti 2026 ops" if source.startswith("AgFiniti") else "n/a"
        else:
            purity_txt = f"{r.cdl_purity_pct:.0f}% CDL purity"
        chips.append(html.Div(className="rotation-chip", children=[
            html.Div(str(int(r.year)), className="yr"),
            html.Div(str(r.dominant_crop), className="crop"),
            html.Div(purity_txt, className="pct"),
        ]))
    ndvi_text = f"{row.mean_ndvi:.3f} (peak {row.peak_ndvi:.3f})" if row.has_ndvi else "Not observed (37/40 fields)"
    tiles = [
        ("Acreage", f"{row.area_acres:.1f} ac", "Boundary-derived"),
        ("2025 CDL crop", str(row.crop_2025), f"2026 actual: {row.crop_2026} (AgFiniti)"),
        ("Soil health score", f"{row.soil_health_score:.1f} / 100", f"{row.soil_health_band} soil health band"),
        ("Crop stress indicator", f"{row.crop_stress_indicator:.1f} / 100", f"{row.stress_band} stress band"),
        ("Environmental stress", f"{row.environmental_stress_index:.1f} / 100", f"Climate {row.climate_stress:.1f} · Soil limit {row.soil_limitation:.1f}"),
        ("Drainage", str(row.drainage_class), f"{row.restriction_count} restrictive feature(s)"),
        ("Topsoil OM / pH", f"{row.om_pct:.2f}% / {row.ph:.2f}", f"CEC {row.cec:.1f} · Clay {row.clay_pct:.1f}%"),
        ("Root-zone AWC", f"{row.awc_rootzone_in:.1f} in", f"Topsoil AWC {row.awc_topsoil:.2f} in/in"),
        ("Rotation risk", f"{row.rotation_risk:.0f} / 100", f"Diversity: {int(row.crop_diversity)} crop(s), 2021–2026"),
        ("Mean CDL purity", f"{row.mean_cdl_purity_pct:.0f}%", f"Min {row.min_cdl_purity_pct:.0f}% over 2021–2025"),
        ("Average rainfall", f"{row.avg_annual_precip_mm:,.0f} mm/yr", f"Growing season {row.avg_gs_precip_mm:,.0f} mm"),
        ("Mean NDVI", ndvi_text, "Sentinel-2, 2021–2025" if row.has_ndvi else "Coverage limited to 3 fields"),
    ]
    tiles_html = [
        html.Div(className="metric-tile", children=[
            html.Div(lbl, className="lbl"), html.Div(val, className="val"), html.Div(sub, className="sub"),
        ]) for lbl, val, sub in tiles
    ]

    usable = bool(row.usable_harvest) if pd.notna(row.usable_harvest) else False
    plant_date = str(row.planting_date) if pd.notna(row.planting_date) else "n/a"
    product = str(row.planting_product) if pd.notna(row.planting_product) else "n/a"
    method = str(row.planting_method) if pd.notna(row.planting_method) else "n/a"
    planting_ac = f"{row.planting_acres:.1f} ac" if pd.notna(row.planting_acres) else "n/a"
    if usable:
        harvest_val = f"{row.harvested_acres:.1f} ac"
        harvest_sub = f"{row.harvest_date} · {row.harvest_moisture_pct:.1f}% moisture"
        yield_val = f"{row.yield_bu_ac:.1f} bu/ac"
        n_crop = int(((fields["crop_2026"] == row.crop_2026) & fields["usable_harvest"].fillna(False).astype(bool)).sum())
        yield_sub = f"{row.yield_vs_crop_avg_pct:.0f}% of {row.crop_2026} avg · rank {int(row.yield_rank_in_crop)} of {n_crop}"
    else:
        harvest_val = "No usable log"
        harvest_sub = str(row.harvest_status)
        yield_val = "n/a"
        yield_sub = str(row.harvest_status)
    if pd.notna(row.fall_crop):
        fall_val = f"{row.fall_crop}"
        fall_sub = f"{row.fall_seeding_acres:.1f} ac on {row.fall_seeding_date} · {row.fall_product}"
    else:
        fall_val = "None logged"
        fall_sub = "No fall 2026 wheat seeding record"
    if pd.notna(row.fert_product):
        fert_val = f"{row.fert_rate_lb_ac:.1f} lb/ac"
        fert_sub = f"~{row.fert_n_lb_ac:.1f} lb N/ac · {row.fert_date} ({row.fert_product})"
    else:
        fert_val = "None logged"
        fert_sub = "No 2026 dry-fertilizer record in export"
    repeat_txt = "repeat 2025→2026" if bool(row.rotation_repeat_2026) else "no repeat 2025→2026"
    season_tiles = [
        ("2026 crop (AgFiniti)", str(row.crop_2026), f"Planted {plant_date} · {method}"),
        ("2026 planting log", planting_ac, f"{product} · {plant_date}"),
        ("2026 harvest", harvest_val, harvest_sub),
        ("2026 dry yield", yield_val, yield_sub),
        ("Fall 2026 wheat seeding", fall_val, fall_sub),
        ("Fall 2026 NH3 application", fert_val, fert_sub),
        ("2025 → 2026 rotation", f"{row.crop_2025} → {row.crop_2026}", f"Risk {row.rotation_risk:.0f}/100 · {repeat_txt}"),
        ("2026 rotation diversity", f"{int(row.crop_diversity)} crops", "Distinct dominant crops 2021–2026"),
        ("2026 operation records", f"{int((ops_2026['field_id'] == field_id).sum())} rows", "Planting/seeding, harvest, dry fertilizer logs"),
    ]
    season_tiles_html = [
        html.Div(className="metric-tile", children=[
            html.Div(lbl, className="lbl"), html.Div(val, className="val"), html.Div(sub, className="sub"),
        ]) for lbl, val, sub in season_tiles
    ]
    return html.Div([
        html.Div(className="panel", children=[
            html.H3(f"{field_id} — field profile"),
            html.Div("Risk band and soil health band", className="panel-sub"),
            html.Div(style={"marginTop": "4px"}, children=[
                tag(row.stress_band, {"Higher": "high", "Moderate": "moderate", "Lower": "low"}.get(row.stress_band, "neutral")),
                html.Span("  ·  ", style={"color": "#9a978c"}),
                tag(row.soil_health_band + " soil health", {"Low": "high", "Moderate": "moderate", "High": "low"}.get(row.soil_health_band, "neutral")),
            ]),
            html.Div("2021–2026 rotation sequence · 2026 from AgFiniti operations (not USDA CDL)", className="lbl", style={"marginTop": "12px", "fontSize": "10px", "letterSpacing": "0.08em", "textTransform": "uppercase", "color": "#5d6b62", "fontWeight": 700}),
            html.Div(chips, className="rotation-strip"),
            html.Div(tiles_html, className="metric-grid"),
            html.Div("2026 season — AgFiniti operations & harvest", className="lbl", style={"marginTop": "16px", "fontSize": "10px", "letterSpacing": "0.08em", "textTransform": "uppercase", "color": "#5d6b62", "fontWeight": 700}),
            html.Div(season_tiles_html, className="metric-grid", style={"gridTemplateColumns": "repeat(3, minmax(0, 1fr))"}),
        ]),
    ])


def render_field_ndvi(field_id: str):
    row = fields[fields["field_id"] == field_id].iloc[0]
    if not bool(row.has_ndvi):
        return html.Div(className="panel", children=[
            html.H3(f"Crop health — Sentinel-2 NDVI for {field_id}"),
            html.Div(className="coverage-note", children=[
                html.Strong("NDVI not available for this field. "),
                "The integrated Sentinel-2 series covers 3 of 40 Hibler fields (12ac-kev, 14ac, 50ac-bttms). "
                "No NDVI value is imputed for the other 37 fields; rely on the soil, weather, CDL, and stress indicators shown above.",
            ]),
            html.Div(className="callout", children=[
                html.Strong("Decision-support cue: "),
                "if canopy-based decisions are needed for this parcel, schedule field scouting or add imagery coverage; the model deliberately does not guess NDVI.",
            ]),
        ])
    mean_txt = f"Mean NDVI {row.mean_ndvi:.3f} · peak {row.peak_ndvi:.3f} · {int(row.scene_count)} scenes · 2021–2025"
    return html.Div(className="panel", children=[
        dcc.Graph(id="field-ndvi-chart", figure=build_ndvi_figure(ndvi_ts, field_id), config={"displaylogo": False, "responsive": True}),
        html.Div(className="callout", children=[html.Strong("Observed crop-health signal: "), mean_txt + ". Compare this curve with the field's soil health and stress score before acting."]),
    ])


def _suggestion_findings(row):
    """Plain-language, rule-based field suggestions from the dashboard data."""
    findings = []

    def add(priority, title, see, action):
        findings.append({
            "priority": priority, "title": title, "see": see, "action": action,
        })

    if pd.notna(row.ph):
        if row.ph < 5.5:
            add(
                "high", f"Soil is very acidic (pH {row.ph:.2f})",
                "Topsoil pH is well below the 6.0–6.8 range where most row crops take up nutrients well.",
                "Pull a current soil test and ask your agronomist about lime; apply lime only on a soil-test recommendation.",
            )
        elif row.ph < 6.0:
            add(
                "watch", f"Soil is on the acidic side (pH {row.ph:.2f})",
                "Topsoil pH is below the 6.0–6.8 target band, which can make some nutrients less available.",
                "Include pH in your next soil test and ask whether lime is worth it before the next crop.",
            )
        elif row.ph <= 6.8:
            add(
                "good", f"Soil pH is in a good range (pH {row.ph:.2f})",
                "Topsoil pH sits inside the 6.0–6.8 target band.",
                "Keep checking pH on your normal soil-test schedule.",
            )
        else:
            add(
                "watch", f"Soil is on the alkaline side (pH {row.ph:.2f})",
                "Topsoil pH is above the 6.0–6.8 target band for most row crops.",
                "Check pH in your next soil test and discuss crop choice with your agronomist.",
            )

    if pd.notna(row.om_pct):
        if row.om_pct < 2.3:
            add(
                "watch", f"Organic matter is on the low side ({row.om_pct:.1f}%)",
                "Low topsoil organic matter can reduce the soil's water-holding and nutrient supply.",
                "Consider cover crops or less tillage to build organic matter; ask your agronomist what fits this field.",
            )
        elif row.om_pct >= 3.0:
            add(
                "good", f"Organic matter is strong ({row.om_pct:.1f}%)",
                "Topsoil organic matter is in the upper range for this farm and helps hold water and nutrients.",
                "Keep protecting it with good residue and cover-crop management.",
            )

    drainage = str(row.drainage_class)
    if drainage == "Poorly drained":
        add(
            "watch", "Poor drainage",
            "This field's main soil is rated poorly drained, so it can stay wet after heavy rain and delay planting or harvest.",
            "Plan field work around wet spots and ask your agronomist whether drainage or cover crops make sense before investing.",
        )
    elif drainage == "Somewhat poorly drained":
        add(
            "watch", "Somewhat poorly drained soil",
            "This field can hold water after storms and be slower to dry out than well-drained ground.",
            "Scout wet areas after heavy rain and keep heavy equipment off the field when it is wet.",
        )
    elif drainage in ("Well drained", "Moderately well drained"):
        add(
            "good", f"{drainage} soil",
            "Drainage should not be a major limit for this field in most years.",
            "Keep watching low spots after unusually wet weather.",
        )

    if pd.notna(row.has_shallow_restriction) and bool(row.has_shallow_restriction):
        depth = row.min_restriction_depth_cm
        if pd.notna(depth):
            depth_txt = "at or near the surface" if depth <= 1 else f"about {depth:.0f} cm down"
        else:
            depth_txt = "within 100 cm of the surface"
        add(
            "watch", f"Restrictive layer {depth_txt}",
            "A hard or dense soil layer can limit rooting depth and how much water the field can store.",
            "Scout for drought stress in dry spells and avoid compacting this field; discuss deep tillage only if a soil pit confirms the layer.",
        )

    if pd.notna(row.awc_rootzone_in) and row.awc_rootzone_in < 6.0:
        add(
            "watch", f"Limited water-holding capacity ({row.awc_rootzone_in:.1f} in root zone)",
            "The root zone stores less water than most fields on this farm, so dry spells can hurt sooner.",
            "Build organic matter where possible and plan scouting or irrigation around dry periods.",
        )

    seq = CROP_SEQUENCES.get(row.field_id, "")
    risk = float(row.rotation_risk) if pd.notna(row.rotation_risk) else 0.0
    repeated = bool(row.rotation_repeat_2026) if pd.notna(row.rotation_repeat_2026) else False
    if risk >= 60:
        add(
            "high", f"Very little crop rotation (risk {risk:.0f}/100)",
            f"The 2021–2026 crop sequence is {seq}, with repeated crops or repeated crop pairs.",
            "Plan a different crop or cover crop next season if economics allow, and scout for disease and pest pressure.",
        )
    elif risk >= 40 or repeated:
        why = (
            f"2026 repeats the 2025 crop ({row.crop_2025} → {row.crop_2026})."
            if repeated else f"The 2021–2026 crop sequence is {seq}."
        )
        add(
            "watch", "Rotation could be more diverse",
            why + " Repeated crops can build up disease and pest pressure.",
            "Look for a chance to add a different crop or cover crop next season, and watch this field closely for carryover problems.",
        )
    elif risk == 0:
        add(
            "good", "Good crop rotation",
            f"The 2021–2026 crop sequence is {seq}, alternating crops each year.",
            "Keep alternating crops where it fits; rotation helps break disease and pest cycles.",
        )

    usable = bool(row.usable_harvest) if pd.notna(row.usable_harvest) else False
    if not usable or pd.isna(row.yield_bu_ac):
        status = str(row.harvest_status) if pd.notna(row.harvest_status) else "no harvest record"
        add(
            "watch", "No usable 2026 yield record",
            f"The 2026 harvest log is missing or incomplete ({status}), so no yield was filled in for this field.",
            "Check the combine display and upload the harvest log after next harvest so this field can be compared with the rest.",
        )
    elif pd.notna(row.yield_vs_crop_avg_pct):
        pct = float(row.yield_vs_crop_avg_pct)
        if pct < 85:
            add(
                "high", "2026 yield was below the crop average",
                f"Dry yield was {row.yield_bu_ac:.1f} bu/ac for {row.crop_2026}, about {pct:.0f}% of the 2026 {row.crop_2026} average.",
                "Compare this field's drainage and soil notes with the crop plan, scout it first next season, and check whether wet spots, compaction, or pests explain the gap.",
            )
        elif pct >= 110:
            add(
                "good", "2026 yield was strong",
                f"Dry yield was {row.yield_bu_ac:.1f} bu/ac for {row.crop_2026}, about {pct:.0f}% of the 2026 {row.crop_2026} average.",
                "Keep doing what is working; use this field as a comparison when testing changes.",
            )

    if not findings:
        add(
            "good", "No major red flags in the dashboard data",
            "The soil, rotation, and 2026 yield rules did not flag a clear concern for this field.",
            "Keep normal scouting and soil testing on schedule.",
        )

    order = {"high": 0, "watch": 1, "good": 2}
    findings.sort(key=lambda item: order[item["priority"]])
    bad = [f for f in findings if f["priority"] in ("high", "watch")]
    good = [f for f in findings if f["priority"] == "good"]
    if bad:
        selected = bad[:4]
        if len(selected) < 3 and good:
            selected += good[: 3 - len(selected)]
    else:
        selected = good[:3]
    priority = (
        "high" if any(f["priority"] == "high" for f in selected)
        else "watch" if any(f["priority"] == "watch" for f in selected)
        else "good"
    )
    return priority, selected


def render_suggestion_cards(field_filter="__all__"):
    if field_filter and field_filter != "__all__":
        df = fields[fields["field_id"] == field_filter]
    else:
        df = fields.copy()
    cards = []
    for row in df.itertuples():
        priority, findings = _suggestion_findings(row)
        label = {"high": "Check now", "watch": "Watch", "good": "Looks good"}[priority]
        kind = {"high": "high", "watch": "moderate", "good": "low"}[priority]
        cards.append((priority, row.field_id, html.Div(
            className=f"suggestion-card suggestion-{priority}",
            children=[
                html.Div(className="suggestion-head", children=[
                    html.Div([
                        html.Strong(str(row.field_id)),
                        html.Span(
                            f"{row.crop_2026} · {row.area_acres:.1f} ac · soil health {row.soil_health_score:.0f}",
                            className="suggestion-meta",
                        ),
                    ]),
                    tag(label, kind),
                ]),
                *[
                    html.Div(className="suggestion-item", children=[
                        html.Div(f["title"], className="suggestion-title"),
                        html.P([html.Strong("What we see: "), f["see"]]),
                        html.P([html.Strong("What to do next: "), f["action"]]),
                    ])
                    for f in findings
                ],
            ],
        )))
    order = {"high": 0, "watch": 1, "good": 2}
    cards.sort(key=lambda item: (order[item[0]], item[1]))
    counts = {k: sum(1 for p, _, _ in cards if p == k) for k in ("high", "watch", "good")}
    if field_filter and field_filter != "__all__":
        summary = html.Div(
            f"Showing suggestions for {field_filter}.",
            className="table-note", style={"marginBottom": "8px"},
        )
    else:
        summary = html.Div(
            f"All {len(cards)} fields · {counts['high']} check now · {counts['watch']} watch · {counts['good']} look good",
            className="table-note", style={"marginBottom": "8px"},
        )
    return html.Div([
        summary,
        html.Div(className="suggestion-scroll", children=[
            html.Div(className="suggestion-grid", children=[card for _, _, card in cards]),
        ]),
    ])


def build_explorer_tab():
    table_df = fields.sort_values("crop_stress_indicator", ascending=False).copy()
    table_records = []
    for r in table_df.itertuples():
        table_records.append({
            "field_id": r.field_id,
            "area_acres": f"{r.area_acres:.1f}",
            "crop_2025": r.crop_2025,
            "crop_2026": r.crop_2026,
            "yield_2026": "" if pd.isna(r.yield_bu_ac) or not bool(r.usable_harvest) else f"{r.yield_bu_ac:.1f}",
            "harvest_status_2026": r.harvest_status,
            "soil_health_score": f"{r.soil_health_score:.1f}",
            "environmental_stress_index": f"{r.environmental_stress_index:.1f}",
            "crop_stress_indicator": f"{r.crop_stress_indicator:.1f}",
            "stress_band": r.stress_band,
            "drainage_class": r.drainage_class,
            "om_pct": f"{r.om_pct:.2f}",
            "ph": f"{r.ph:.2f}",
            "awc_rootzone_in": f"{r.awc_rootzone_in:.1f}",
            "rotation_risk": f"{r.rotation_risk:.0f}",
            "mean_ndvi": "" if pd.isna(r.mean_ndvi) else f"{r.mean_ndvi:.3f}",
        })
    columns = [
        {"name": "Field", "id": "field_id"},
        {"name": "Acres", "id": "area_acres"},
        {"name": "2025 crop", "id": "crop_2025"},
        {"name": "2026 crop", "id": "crop_2026"},
        {"name": "2026 yield (bu/ac)", "id": "yield_2026"},
        {"name": "2026 harvest status", "id": "harvest_status_2026"},
        {"name": "Soil health", "id": "soil_health_score"},
        {"name": "Env stress", "id": "environmental_stress_index"},
        {"name": "Crop stress (CSI)", "id": "crop_stress_indicator"},
        {"name": "Risk band", "id": "stress_band"},
        {"name": "Drainage", "id": "drainage_class"},
        {"name": "OM %", "id": "om_pct"},
        {"name": "pH", "id": "ph"},
        {"name": "Root-zone AWC (in)", "id": "awc_rootzone_in"},
        {"name": "Rotation risk", "id": "rotation_risk"},
        {"name": "Mean NDVI", "id": "mean_ndvi"},
    ]
    default_field = fields.sort_values("crop_stress_indicator", ascending=False).iloc[0]["field_id"]
    return html.Div(children=[
        html.Div(className="section-head", children=[
            html.H2("Field Explorer"),
            html.P("Inspect any of the 40 fields in detail, then compare portfolio-wide metrics in the sortable table below."),
        ]),
        html.Div(className="panel", children=[
            html.Div(className="control-row", children=[
                html.Div(children=[
                    html.Label("Select a field"),
                    dcc.Dropdown(
                        id="field-selector",
                        options=[{"label": f, "value": f} for f in FIELD_IDS],
                        value=default_field,
                        clearable=False,
                        style={"width": "340px"},
                    ),
                ]),
                html.Div(f"Default selection: {default_field} (highest Crop Stress Indicator). Use the dropdown to inspect any field.", className="table-note", style={"paddingBottom": "6px"}),
            ]),
            html.Div(id="field-profile", children=render_field_profile(default_field)),
        ]),
        html.Div(id="field-ndvi-panel", children=render_field_ndvi(default_field)),
        html.Div(className="panel", children=[
            html.H3("Field Suggestions"),
            html.P(
                "Plain-language ideas for scouting and next steps, built from this field's soil, rotation, and 2026 yield data. "
                "Filter to one field or view all 40.",
                className="panel-sub",
            ),
            html.Div(className="control-row", children=[
                html.Div(children=[
                    html.Label("Filter suggestions by field"),
                    dcc.Dropdown(
                        id="suggestion-field-filter",
                        options=[{"label": "All 40 fields", "value": "__all__"}]
                        + [{"label": f, "value": f} for f in FIELD_IDS],
                        value="__all__",
                        clearable=False,
                        style={"width": "340px"},
                    ),
                ]),
            ]),
            html.Div(id="suggestion-cards", children=render_suggestion_cards("__all__")),
            html.Div(className="callout", children=[
                html.Strong("Use these as a starting point: "),
                "These are simple rules from the dashboard data, not a prescription. Confirm soil and crop decisions with a current soil test and your agronomist.",
            ]),
        ]),
        html.Div(className="panel", children=[
            html.H3("All 40 fields — portfolio table"),
            html.P("Sorted by Crop Stress Indicator (highest first). Click headers to sort or filter. Blank 2026 yield = no usable harvest log; blank NDVI = field not covered by Sentinel imagery.", className="panel-sub"),
            dash_table.DataTable(
                id="field-table",
                columns=columns,
                data=table_records,
                sort_action="native",
                filter_action="native",
                page_action="none",
                fixed_rows={"headers": True},
                style_table={"overflowX": "auto", "maxHeight": "620px", "overflowY": "auto"},
                style_cell={
                    "fontFamily": "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif",
                    "fontSize": "11.5px", "padding": "6px 9px", "textAlign": "left",
                    "borderBottom": "1px solid #ebe5d8", "backgroundColor": "#fffdf8", "color": "#1c2a22",
                    "whiteSpace": "nowrap", "minWidth": "68px",
                },
                style_header={
                    "fontWeight": "700", "fontSize": "10.5px", "textTransform": "uppercase",
                    "letterSpacing": "0.04em", "backgroundColor": "#f1ede2", "color": "#425249",
                    "borderBottom": "2px solid #d7d0be",
                },
                style_data_conditional=[
                    {"if": {"filter_query": '{stress_band} = "Higher"', "column_id": "stress_band"}, "backgroundColor": "#f5ded9", "color": "#7d2b22", "fontWeight": 700},
                    {"if": {"filter_query": '{stress_band} = "Moderate"', "column_id": "stress_band"}, "backgroundColor": "#f4e7cf", "color": "#755315", "fontWeight": 700},
                    {"if": {"filter_query": '{stress_band} = "Lower"', "column_id": "stress_band"}, "backgroundColor": "#dce9df", "color": "#235239", "fontWeight": 700},
                    {"if": {"state": "active"}, "backgroundColor": "#eaf1e8"},
                ],
            ),
            html.Div("Acreage from field boundaries; soil metrics from SSURGO; weather from NASA POWER 2021–2025; 2021–2025 crops from USDA CDL; 2026 crop/yield from AgFiniti field operations; NDVI observed for 3 fields only.", className="table-note"),
        ]),
    ])


def build_methods_tab():
    return html.Div(children=[
        html.Div(className="section-head", children=[
            html.H2("Methods, Data Sources & Limitations"),
            html.P("How the numbers are built, what each score means, and where the evidence stops."),
        ]),
        html.Div(className="method-grid", children=[
            html.Div(className="panel method-block", children=[
                html.H3("Data sources & coverage"),
                html.Ul([
                    html.Li([html.Strong("Field boundaries & acreage: "), "40 AgFiniti-derived field boundaries from the Hibler farms runtime tree; area from boundary properties (1,185.6 acres total)."]),
                    html.Li([html.Strong("Crop rotation & purity: "), "USDA CDL 2021–2025 full composition tables for all 40 fields (dominant crop = highest pixel share per field-year), extended with 2026 AgFiniti planting/seeding operations. USDA CDL 2026 is not yet released."]),
                    html.Li([html.Strong("2026 field operations: "), "119 AgFiniti exports (118 operation files + 1 boundary polygon) covering planting, seeding, grain harvest, and dry fertilizing. Operation points were projected to EPSG:32615 and assigned to the 40 boundaries by exact within-polygon join; per-point Area__ac_ allocates acres. Spatial assignment overrides conflicting AgFiniti Field labels."]),
                    html.Li([html.Strong("2026 yields & fertilizer: "), "Area-weighted dry yield = sum(Yld_Vol_Dr × point Area__ac_) / sum(Area__ac_); grain moisture from Moisture__; production = sum(Yld_Mass_D × Area__ac_) converted to bushels (56 lb/bu corn, 60 lb/bu soybeans). Dry fertilizer logs are NH3; N estimated at 82% of product mass."]),
                    html.Li([html.Strong("Weather: "), "NASA POWER daily records 2021–2025 for all 40 fields (1,826 days each). Fields resolve to 2 nearby grid cells. Growing season = April 1–October 31. 2026 weather is not included in this layer."]),
                    html.Li([html.Strong("Soil: "), "SSURGO component–horizon records fetched via USDA NRCS Soil Data Access for all 40 field polygons (December 2026). Topsoil = 0–30 cm; root-zone AWC integrated 0–100 cm; restrictive layers from corestrictions."]),
                    html.Li([html.Strong("Crop health: "), "Sentinel-2 scenes for 3 fields (12ac-kev, 14ac, 50ac-bttms; 127 scenes, 2021–2025). Mean in-field NDVI computed from scene NDVI rasters with all_touched boundary masking."]),
                ]),
            ]),
            html.Div(className="panel method-block", children=[
                html.H3("Metric definitions"),
                html.Div("Soil Health Score (0–100, higher better)", className="formula"),
                html.Ul([
                    html.Li("0.25 × OM score + 0.20 × pH score + 0.20 × topsoil AWC score + 0.10 × CEC score + 0.15 × drainage score + 0.10 × restriction score."),
                    html.Li("Thresholds are fixed agronomic scoring rules (see Soil & Sustainability tab) so scores are interpretable across fields."),
                ]),
                html.Div("Environmental Stress Index = 0.5 × Climate Stress + 0.5 × Soil Limitation", className="formula"),
                html.Ul([
                    html.Li("Climate Stress = 0.5 × heat stress (days ≥32°C scaled to 60) + 0.5 × moisture stress (0.6 × growing-season rainfall deficit vs 800 mm + 0.4 × dry-spell length vs 7–30 days)."),
                    html.Li("Soil Limitation = 100 − Soil Health Score; higher = more restrictive."),
                ]),
                html.Div("Crop Stress Indicator = 0.40 × Climate Stress + 0.35 × Soil Limitation + 0.25 × Rotation Risk", className="formula"),
                html.Ul([
                    html.Li("Rotation Risk = 100 × repeated consecutive crop pairs / 5 over 2021–2026 (100 = same crop all six years; 0 = full alternation). 2021–2025 use USDA CDL dominant crop; 2026 uses the AgFiniti planting/seeding crop."),
                    html.Li("Higher values indicate greater cumulative stress and higher priority for scouting or management change; it is not a yield prediction."),
                ]),
            ]),
        ]),
        html.Div(className="panel method-block", children=[
            html.H3("2026 AgFiniti operations — rules and exclusions"),
            html.Ul([
                html.Li([html.Strong("Allocation: "), "every 2026 point is assigned to a dashboard field only if it falls exactly within that field polygon. Points outside the 40 boundaries are excluded; matched files that touch adjacent polygons keep allocations ≥5% of the file's in-boundary area (drops tiny cross-boundary slivers)."]),
                html.Li([html.Strong("Multi-label mapping: "), "spatial join resolves AgFiniti field labels that do not match dashboard names (e.g. Backside / Richardson Frontside / Back 38 labels; 9 ac by watson + 10acM&D → 10ac-m-d; Varner farm + Pasture → pasture; Beside house + 6ac corner + 80ac Don → 80ac-don)."]),
                html.Li([html.Strong("Excluded from 2026 totals: "), "out-of-scope parcels with no overlap with the 40 boundaries (Wesley Backside ~93–102 ac; Alfalfa field outside portion ~4.3 ac; 12ac Kev sorghum ~23.6 ac; Kevin's 14ac MAP ~13.7 ac), test/site-verification logs, the boundary polygon export, and a 2024 wheat harvest record on 56-ac-ttfarm. The 2024 record is historical reference only."]),
                html.Li([html.Strong("Double-crop wheat: "), "fall 2026 wheat seeding (4 fields, 140.7 ac, sown Oct 27–30) is recorded as a fall crop for 2027 harvest and is not treated as the 2026 summer crop in rotation risk."]),
                html.Li([html.Strong("NH3 scope: "), "the 2026 dry-fertilizer files are all fall NH3 passes applied Nov 13–24, 2026 (18 fields, 531.1 logged acres). They do not represent a complete 2026 season nutrient budget; spring P/K or other fertilizer operations were not in the export set."]),
            ]),
        ]),
        html.Div(className="panel method-block", children=[
            html.H3("Interpretation cautions"),
            html.Ul([
                html.Li([html.Strong("NDVI coverage: "), "only 3 of 40 fields have Sentinel imagery. The average NDVI KPI is an area-weighted average over those 3 observed fields and is labelled accordingly; no NDVI is imputed for the other 37."]),
                html.Li([html.Strong("Weather spatial resolution: "), "40 fields share only 2 nearby grid cells, so climate stress is nearly uniform across the farm and should not be over-interpreted as a field-specific effect."]),
                html.Li([html.Strong("Soil aggregation: "), "SSURGO properties are aggregated from intersecting map-unit components weighted by component percentage and horizon thickness; field-scale mixing within map units is approximate."]),
                html.Li([html.Strong("Index design: "), "weights and thresholds are transparent expert choices for decision support, not statistically fitted coefficients. Treat the ranking as a prioritisation aid and validate with field scouting."]),
                html.Li([html.Strong("2026 harvest coverage: "), "usable 2026 harvest logs exist for 36 of 40 fields. 12ac-flot and 35ac-flot contain only tiny ~0.02–0.03 ac harvest logs; 20ac-bighouse and back-38ac-bighouse have no harvest record. No yield is imputed for those four fields, and 2026 yields are not merged into the multi-year CSI (CSI uses soil, climate, and rotation only)."]),
                html.Li([html.Strong("2026 operation acres: "), "logged acres are summed point Area__ac_ values and can slightly exceed boundary acreage (e.g. overlaps/edge passes); field-level operation acres should be read as logged coverage, not surveyed acreage."]),
                html.Li([html.Strong("Correlation vs causation: "), "environmental and 2026 yield correlations describe association across 40 fields in one farm and do not prove that a variable causes an outcome. Crop Stress Indicator includes rotation risk as a component, so its correlation is partly structural."]),
            ]),
        ]),
    ])


TAB_CONTENT = {
    "overview": build_overview_tab(),
    "season2026": build_season_2026_tab(),
    "exploratory": build_exploratory_tab(),
    "maps": build_maps_tab(),
    "fieldmap": build_field_map_tab(),
    "weather": build_weather_tab(),
    "soil": build_soil_tab(),
    "explorer": build_explorer_tab(),
    "methods": build_methods_tab(),
}

app = Dash(
    __name__,
    title="Row Crop Intelligence — Hibler Farms",
    update_title=None,
    suppress_callback_exceptions=True,
    meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}],
)
server = app.server


def _dashboard_credentials():
    """Return (username, password) when password protection is configured.

    Set DASHBOARD_PASSWORD (and optionally DASHBOARD_USERNAME) in the environment,
    or place them in the gitignored .env file next to app.py. If no password is
    configured, the app stays open for local development.
    """
    password = os.environ.get("DASHBOARD_PASSWORD", "").strip()
    username = os.environ.get("DASHBOARD_USERNAME", "hibler").strip() or "hibler"
    return username, password


@server.before_request
def require_dashboard_password():
    username, password = _dashboard_credentials()
    if not password:
        return None
    if request.path == "/healthz":
        return Response("ok", mimetype="text/plain")
    auth = request.authorization
    valid_user = bool(auth and secrets.compare_digest(auth.username or "", username))
    valid_pass = bool(auth and secrets.compare_digest(auth.password or "", password))
    if not (valid_user and valid_pass):
        return Response(
            "Authentication required",
            status=401,
            headers={"WWW-Authenticate": 'Basic realm="Hibler Farms Dashboard", charset="UTF-8"'},
            mimetype="text/plain",
        )
    return None

app.layout = html.Div(className="app-shell", children=[
    build_header(),
    html.Div(className="main", children=[
        build_kpis(),
        dcc.Tabs(
            id="main-tabs",
            value="overview",
            className="nav-tabs",
            children=[
                dcc.Tab(label="Overview", value="overview", className="nav-tab", selected_className="nav-tab--selected"),
                dcc.Tab(label="2026 Season", value="season2026", className="nav-tab", selected_className="nav-tab--selected"),
                dcc.Tab(label="Exploratory Visualizations", value="exploratory", className="nav-tab", selected_className="nav-tab--selected"),
                dcc.Tab(label="Geospatial Maps", value="maps", className="nav-tab", selected_className="nav-tab--selected"),
                dcc.Tab(label="Field Map", value="fieldmap", className="nav-tab", selected_className="nav-tab--selected"),
                dcc.Tab(label="Weather & Climate", value="weather", className="nav-tab", selected_className="nav-tab--selected"),
                dcc.Tab(label="Soil & Sustainability", value="soil", className="nav-tab", selected_className="nav-tab--selected"),
                dcc.Tab(label="Field Explorer", value="explorer", className="nav-tab", selected_className="nav-tab--selected"),
                dcc.Tab(label="Methods & Notes", value="methods", className="nav-tab", selected_className="nav-tab--selected"),
            ],
        ),
        html.Div(id="tab-content", className="tab-content", children=TAB_CONTENT["overview"]),
    ]),
    html.Div(className="footer", children=[
        "Row Crop Intelligence Data Dashboard for Hibler Farms · ",
        "Built with Dash + Plotly from Hibler field boundaries, 2026 AgFiniti field operations, USDA CDL, NASA POWER, SSURGO, and Sentinel-2 data · ",
        "40 fields · 1,185.6 acres",
    ]),
])


@app.callback(Output("tab-content", "children"), Input("main-tabs", "value"))
def switch_tab(tab):
    return TAB_CONTENT.get(tab, TAB_CONTENT["overview"])


@app.callback(
    Output("field-profile", "children"),
    Output("field-ndvi-panel", "children"),
    Input("field-selector", "value"),
)
def update_field(field_id):
    if not field_id:
        field_id = FIELD_IDS[0]
    return render_field_profile(field_id), render_field_ndvi(field_id)


@app.callback(
    Output("suggestion-cards", "children"),
    Input("suggestion-field-filter", "value"),
)
def update_suggestion_cards(field_filter):
    return render_suggestion_cards(field_filter or "__all__")


@app.callback(
    Output("map-2026-controls", "style"),
    Output("map-year-note", "children"),
    Input("map-year", "value"),
)
def update_map_year_controls(year):
    year = int(year or 2026)
    if year == 2026:
        return (
            {"display": "block"},
            "2026 view uses AgFiniti crop, planting, and harvest logs. Planting date, harvest date, and dry yield filters are active. "
            "Rainfall is the 2021–2025 NASA POWER field average; 36 of 40 fields have usable 2026 harvest yield.",
        )
    return (
        {"display": "none"},
        f"Showing {year} crop history from USDA CDL. Planting dates, harvest dates, and yield are only available for 2026 — "
        "switch the year to 2026 to use those filters.",
    )


@app.callback(
    Output("interactive-field-map", "figure"),
    Output("field-map-summary", "children"),
    Output("field-map-list", "children"),
    Output("field-map-legend", "children"),
    Input("map-year", "value"),
    Input("map-crop", "value"),
    Input("map-acres", "value"),
    Input("map-planting-dates", "start_date"),
    Input("map-planting-dates", "end_date"),
    Input("map-harvest-dates", "start_date"),
    Input("map-harvest-dates", "end_date"),
    Input("map-yield", "value"),
)
def update_interactive_field_map(year, crop_values, acres_range, planting_start, planting_end,
                                 harvest_start, harvest_end, yield_range):
    year = int(year or 2026)
    df = _filtered_map_frame(
        year, crop_values, acres_range, planting_start, planting_end,
        harvest_start, harvest_end, yield_range,
    )
    return (
        build_filtered_field_map(df, fields, geojson, year),
        render_map_summary(df, year),
        render_map_field_list(df, year),
        render_map_legend(df),
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8050, debug=False)
