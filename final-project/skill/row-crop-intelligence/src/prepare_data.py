#!/usr/bin/env python3
"""Build the compact dashboard dataset for all 40 Hibler Farms fields.

Reads the external Hibler runtime tree plus the derived soil/NDVI extracts in
the dashboard data directory, computes transparent soil, climate, rotation,
sustainability, and stress indicators, and writes dashboard-ready
CSV/JSON/GeoJSON into that same directory.

Path resolution is documented in ``paths.py``. Override
``ROW_CROP_DASHBOARD_DATA``, ``ROW_CROP_DASHBOARD_FARM_DIR`` (or
``DATA_PIPELINE_DATA_ROOT``), and the runtime table names below when adapting
the workflow to another farm.
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

from paths import DATA_DIR as DATA, FARM_DIR as FARM

WEATHER_YEARS = list(range(2021, 2026))
GS_MONTHS = set(range(4, 11))  # Apr-Oct growing season

# Runtime table names in the My Farm Advisor farm tree (override per farm).
WEATHER_TABLE = os.environ.get(
    "ROW_CROP_WEATHER_TABLE", "hibler_farms_weather_2021_2025.csv"
)
CDL_TABLE = os.environ.get(
    "ROW_CROP_CDL_TABLE", "hibler_farms_cdl_2021_2025_full_composition.csv"
)
FARM_LABEL = os.environ.get(
    "ROW_CROP_DASHBOARD_LABEL", "Hibler Farms (mo-grower / hibler-farms)"
)


def clip01(x):
    return np.clip(np.asarray(x, dtype=float), 0.0, 1.0)


def weighted_mean(values, weights):
    v = pd.to_numeric(values, errors="coerce")
    w = pd.to_numeric(weights, errors="coerce").fillna(0.0)
    mask = v.notna() & (w > 0)
    if not mask.any():
        return np.nan
    return float(np.average(v[mask], weights=w[mask]))


def soil_metrics(soil: pd.DataFrame, restrictions: pd.DataFrame):
    soil = soil.copy()
    soil["mukey"] = soil["mukey"].astype(str)
    for col in ["comppct_r", "hzdept_r", "hzdepb_r", "om_r", "ph1to1h2o_r", "awc_r",
                "claytotal_r", "sandtotal_r", "silttotal_r", "dbthirdbar_r", "cec7_r"]:
        soil[col] = pd.to_numeric(soil[col], errors="coerce")
    # Topsoil 0-30 cm: weighted by component % x overlap thickness.
    soil["hzdept_r"] = soil["hzdept_r"].fillna(0.0)
    soil["hzdepb_r"] = soil["hzdepb_r"].fillna(soil["hzdept_r"] + 30.0)
    soil["overlap_30"] = np.maximum(0.0, np.minimum(soil["hzdepb_r"], 30.0) - np.maximum(soil["hzdept_r"], 0.0))
    soil["w_top"] = soil["comppct_r"].fillna(0.0) * soil["overlap_30"]
    # Root-zone AWC to 100 cm: integrate AWC(in/in) * thickness(in) for each component, then weight by component %.
    soil["overlap_100"] = np.maximum(0.0, np.minimum(soil["hzdepb_r"], 100.0) - np.maximum(soil["hzdept_r"], 0.0))
    soil["awc_in_100"] = soil["awc_r"] * soil["overlap_100"] / 2.54

    restrictions = restrictions.copy()
    restrictions["mukey"] = restrictions["mukey"].astype(str)
    restrictions["resdept_r"] = pd.to_numeric(restrictions["resdept_r"], errors="coerce")
    res_by_field = restrictions.merge(
        soil[["field_id", "mukey"]].drop_duplicates(), on="mukey", how="inner"
    )
    res_by_field = res_by_field.dropna(subset=["reskind"])
    shallow = res_by_field[res_by_field["resdept_r"] <= 100.0]
    # Score helper tables
    drainage_scores = {
        "Well drained": 1.00,
        "Moderately well drained": 0.90,
        "Somewhat excessively drained": 0.75,
        "Somewhat poorly drained": 0.50,
        "Poorly drained": 0.25,
        "Very poorly drained": 0.05,
    }

    rows = []
    for field_id, group in soil.groupby("field_id", sort=True):
        om = weighted_mean(group["om_r"], group["w_top"])
        ph = weighted_mean(group["ph1to1h2o_r"], group["w_top"])
        awc = weighted_mean(group["awc_r"], group["w_top"])
        cec = weighted_mean(group["cec7_r"], group["w_top"])
        clay = weighted_mean(group["claytotal_r"], group["w_top"])
        sand = weighted_mean(group["sandtotal_r"], group["w_top"])
        bd = weighted_mean(group["dbthirdbar_r"], group["w_top"])

        # Dominant drainage class: component % summed per class.
        comp = (
            group.groupby(["compname", "drainagecl"], dropna=False)
            .agg(comppct=("comppct_r", "max"))
            .reset_index()
        )
        drain_by_class = comp.groupby("drainagecl")["comppct"].sum().sort_values(ascending=False)
        drainage_class = str(drain_by_class.index[0]) if len(drain_by_class) else "Unknown"
        drainage_score = drainage_scores.get(drainage_class, 0.50)

        # Root-zone AWC: integrate each map-unit/component profile separately
        # (not by compname alone, which would double-count repeated names across
        # map units), then weight components by their within-unit percentage.
        comp_awc = (
            group.groupby(["mukey", "compname"])
            .apply(lambda g: pd.Series({
                "awc_sum": g["awc_in_100"].sum(),
                "pct": g["comppct_r"].max(),
            }), include_groups=False)
            .reset_index()
        )
        awc_in = weighted_mean(comp_awc["awc_sum"], comp_awc["pct"])

        field_res = res_by_field[res_by_field["field_id"] == field_id]
        n_res = len(field_res)
        shallow_res = shallow[shallow["field_id"] == field_id]
        min_res_depth = field_res["resdept_r"].min() if n_res else np.nan
        if n_res == 0:
            restriction_score = 1.0
        elif len(shallow_res) == 0:
            restriction_score = 0.75
        elif min_res_depth <= 50:
            restriction_score = 0.15
        else:
            restriction_score = 0.35

        # Component scores 0-1, higher = healthier.
        om_score = float(clip01((om - 0.5) / 2.5)) if pd.notna(om) else 0.0
        if pd.isna(ph):
            ph_score = 0.0
        elif 6.0 <= ph <= 6.8:
            ph_score = 1.0
        elif ph < 6.0:
            ph_score = float(clip01((ph - 4.5) / 1.5))
        else:
            ph_score = float(clip01(1.0 - (ph - 6.8) / 1.7))
        awc_score = float(clip01((awc - 0.12) / 0.15)) if pd.notna(awc) else 0.0
        cec_score = float(clip01((cec - 10.0) / 20.0)) if pd.notna(cec) else 0.0

        soil_health = 100.0 * (
            0.25 * om_score + 0.20 * ph_score + 0.20 * awc_score
            + 0.10 * cec_score + 0.15 * drainage_score + 0.10 * restriction_score
        )
        rows.append({
            "field_id": field_id,
            "om_pct": om,
            "ph": ph,
            "awc_topsoil": awc,
            "awc_rootzone_in": awc_in,
            "cec": cec,
            "clay_pct": clay,
            "sand_pct": sand,
            "bulk_density": bd,
            "drainage_class": drainage_class,
            "drainage_score": drainage_score,
            "restriction_count": int(n_res),
            "min_restriction_depth_cm": min_res_depth,
            "has_shallow_restriction": bool(len(shallow_res) > 0),
            "restriction_score": restriction_score,
            "om_score": om_score,
            "ph_score": ph_score,
            "awc_score": awc_score,
            "cec_score": cec_score,
            "soil_health_score": round(soil_health, 1),
        })
    return pd.DataFrame(rows)


def weather_metrics(weather: pd.DataFrame):
    weather = weather.copy()
    weather["date"] = pd.to_datetime(weather["date"])
    weather["year"] = weather["date"].dt.year
    weather["month"] = weather["date"].dt.month
    weather["doy"] = weather["date"].dt.day_of_year
    weather["is_gs"] = weather["month"].isin(GS_MONTHS)
    weather["gdd"] = np.maximum((weather["T2M_MAX"] + weather["T2M_MIN"]) / 2.0 - 10.0, 0.0)
    weather["heat_day"] = (weather["T2M_MAX"] >= 32.0).astype(int)

    def max_dry_spell(df):
        d = df[df["is_gs"]].sort_values("date")
        dry = (d["PRECTOTCORR"].fillna(0.0) < 1.0).astype(int)
        cur = best = 0
        for value in dry:
            cur = cur + 1 if value else 0
            best = max(best, cur)
        return int(best)

    rows = []
    for (field_id, year), group in weather.groupby(["field_id", "year"]):
        gs = group[group["is_gs"]]
        rows.append({
            "field_id": field_id,
            "year": int(year),
            "annual_precip_mm": round(float(group["PRECTOTCORR"].sum()), 1),
            "gs_precip_mm": round(float(gs["PRECTOTCORR"].sum()), 1),
            "gdd_gs": round(float(gs["gdd"].sum()), 1),
            "heat_days_gs": int(gs["heat_day"].sum()),
            "dry_spell_days_gs": max_dry_spell(group),
            "tmax_mean_gs_c": round(float(gs["T2M_MAX"].mean()), 1),
            "tmin_mean_gs_c": round(float(gs["T2M_MIN"].mean()), 1),
        })
    yearly = pd.DataFrame(rows)
    agg = (
        yearly.groupby("field_id", as_index=False)
        .agg(
            avg_annual_precip_mm=("annual_precip_mm", "mean"),
            avg_gs_precip_mm=("gs_precip_mm", "mean"),
            avg_gdd_gs=("gdd_gs", "mean"),
            avg_heat_days_gs=("heat_days_gs", "mean"),
            avg_dry_spell_days_gs=("dry_spell_days_gs", "mean"),
            precip_5y_cv_pct=("annual_precip_mm", lambda s: 100.0 * s.std(ddof=0) / s.mean()),
            gdd_5y_cv_pct=("gdd_gs", lambda s: 100.0 * s.std(ddof=0) / s.mean()),
        )
    )
    agg["avg_annual_precip_mm"] = agg["avg_annual_precip_mm"].round(1)
    agg["avg_gs_precip_mm"] = agg["avg_gs_precip_mm"].round(1)
    agg["avg_gdd_gs"] = agg["avg_gdd_gs"].round(1)
    agg["avg_heat_days_gs"] = agg["avg_heat_days_gs"].round(1)
    agg["avg_dry_spell_days_gs"] = agg["avg_dry_spell_days_gs"].round(1)
    agg["precip_5y_cv_pct"] = agg["precip_5y_cv_pct"].round(1)
    agg["gdd_5y_cv_pct"] = agg["gdd_5y_cv_pct"].round(1)

    # Farm-average monthly series (mean across fields) for the seasonal chart.
    monthly = (
        weather.groupby(["field_id", "year", "month"], as_index=False)
        .agg(
            precip_mm=("PRECTOTCORR", "sum"),
            gdd=("gdd", "sum"),
            tmax_mean_c=("T2M_MAX", "mean"),
            heat_days=("heat_day", "sum"),
        )
    )
    monthly = (
        monthly.groupby(["year", "month"], as_index=False)
        .agg(
            precip_mm=("precip_mm", "mean"),
            gdd=("gdd", "mean"),
            tmax_mean_c=("tmax_mean_c", "mean"),
            heat_days=("heat_days", "mean"),
        )
    )
    for col in ["precip_mm", "gdd", "tmax_mean_c", "heat_days"]:
        monthly[col] = monthly[col].round(1)

    yearly_farm = (
        yearly.groupby("year", as_index=False)
        .agg(
            annual_precip_mm=("annual_precip_mm", "mean"),
            gs_precip_mm=("gs_precip_mm", "mean"),
            gdd_gs=("gdd_gs", "mean"),
            heat_days_gs=("heat_days_gs", "mean"),
            dry_spell_days_gs=("dry_spell_days_gs", "mean"),
        )
        .round(1)
    )
    return yearly, agg, monthly, yearly_farm


def crop_metrics(cdl: pd.DataFrame, crop_2026: dict | None = None):
    """Build crop sequence and rotation metrics.

    USDA CDL supplies dominant crop per field-year for 2021–2025. When 2026
    planted/confirmed crops are supplied (from AgFiniti planting/seeding and
    harvest records), 2026 is appended to the sequence, so rotation risk is
    computed over five consecutive transitions (2021→2022 … 2025→2026).
    """
    # Dominant crop per field-year by pixel share.
    idx = cdl.groupby(["field_id", "year"])["pct"].idxmax()
    dom = cdl.loc[idx, ["field_id", "year", "crop_name", "pct"]].copy()
    dom = dom.rename(columns={"crop_name": "dominant_crop", "pct": "cdl_purity_pct"})
    dom["source"] = "USDA CDL"
    dom = dom.sort_values(["field_id", "year"])
    dom["cdl_purity_pct"] = pd.to_numeric(dom["cdl_purity_pct"], errors="coerce").round(1)

    if crop_2026:
        extra = []
        for field_id, crop in crop_2026.items():
            if pd.isna(crop) or not str(crop).strip():
                continue
            extra.append({
                "field_id": field_id,
                "year": 2026,
                "dominant_crop": str(crop),
                "cdl_purity_pct": np.nan,
                "source": "AgFiniti 2026 operations",
            })
        if extra:
            dom = pd.concat([dom, pd.DataFrame(extra)], ignore_index=True)
            dom = dom.sort_values(["field_id", "year"])

    rows = []
    for field_id, group in dom.groupby("field_id"):
        group = group.sort_values("year")
        crops = list(group["dominant_crop"])
        diversity = len(set(crops))
        repeats = sum(1 for a, b in zip(crops, crops[1:]) if a == b)
        best_run = 1
        cur_run = 1
        for a, b in zip(crops, crops[1:]):
            cur_run = cur_run + 1 if a == b else 1
            best_run = max(best_run, cur_run)
        rotation_risk = 100.0 * repeats / max(len(crops) - 1, 1)
        cdl_rows = group[group["year"] <= 2025]
        crop_2025 = group.loc[group["year"] == 2025, "dominant_crop"]
        crop_2026_val = group.loc[group["year"] == 2026, "dominant_crop"]
        c2025 = str(crop_2025.iloc[0]) if len(crop_2025) else None
        c2026 = str(crop_2026_val.iloc[0]) if len(crop_2026_val) else None
        rows.append({
            "field_id": field_id,
            "crop_2025": c2025,
            "crop_2026": c2026,
            "crop_diversity": diversity,
            "rotation_repeat_pairs": repeats,
            "longest_monoculture_run": best_run,
            "rotation_risk": round(rotation_risk, 1),
            "rotation_repeat_2026": bool(c2025 and c2026 and c2025 == c2026),
            "mean_cdl_purity_pct": round(float(cdl_rows["cdl_purity_pct"].mean()), 1),
            "min_cdl_purity_pct": round(float(cdl_rows["cdl_purity_pct"].min()), 1),
            "crops_sequence": " → ".join(crops),
        })
    return dom, pd.DataFrame(rows)


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    boundaries = json.loads((FARM / "boundary" / "field_boundaries.geojson").read_text())
    area = {
        str(f["properties"]["field_id"]): float(f["properties"].get("area_acres") or 0.0)
        for f in boundaries["features"]
    }
    planted_2026 = {
        str(f["properties"]["field_id"]): f["properties"].get("crop_name")
        for f in boundaries["features"]
    }

    soil = soil_metrics(
        pd.read_csv(DATA / "ssurgo_full_40.csv"),
        pd.read_csv(DATA / "ssurgo_restrictions_40.csv"),
    )
    weather = pd.read_csv(FARM / "derived/tables" / WEATHER_TABLE)
    _, weather_agg, monthly, yearly_farm = weather_metrics(weather)
    cdl = pd.read_csv(FARM / "derived/tables" / CDL_TABLE)

    ops_2026_path = DATA / "field_2026_summary.csv"
    field_2026 = pd.read_csv(ops_2026_path) if ops_2026_path.exists() else None
    if field_2026 is not None:
        crop_2026_map = dict(zip(field_2026["field_id"], field_2026["crop_2026"]))
    else:
        crop_2026_map = planted_2026

    crop_year, crop_agg = crop_metrics(cdl, crop_2026_map)
    ndvi_summary = pd.read_csv(DATA / "ndvi_field_summary.csv")

    fields = pd.DataFrame({"field_id": sorted(area.keys())})
    fields["area_acres"] = fields["field_id"].map(area).round(3)
    fields["planted_2026"] = fields["field_id"].map(planted_2026)
    fields = fields.merge(soil, on="field_id", how="left")
    fields = fields.merge(weather_agg, on="field_id", how="left")
    fields = fields.merge(crop_agg, on="field_id", how="left")
    fields["planted_2026"] = fields["crop_2026"].fillna(fields["planted_2026"])
    if field_2026 is not None:
        summary_cols = [
            "field_id", "crop_2026_source", "planting_date", "planting_end",
            "planting_acres", "planting_product", "planting_products_all",
            "planting_method", "harvest_crop", "harvest_date", "harvest_end",
            "harvested_acres", "harvest_products", "harvest_status",
            "yield_bu_ac", "yield_wet_bu_ac", "harvest_moisture_pct", "total_dry_bu",
            "usable_harvest", "yield_vs_crop_avg_pct", "yield_rank_in_crop",
            "fall_crop", "fall_seeding_date", "fall_seeding_acres", "fall_product",
            "fert_product", "fert_date", "fert_date_end", "fert_acres",
            "fert_rate_lb_ac", "fert_tgt_rate_lb_ac", "fert_n_lb_ac",
            "fert_total_lb", "fert_n_total_lb",
        ]
        present_cols = [c for c in summary_cols if c in field_2026.columns]
        fields = fields.merge(field_2026[present_cols], on="field_id", how="left")
    fields = fields.merge(
        ndvi_summary[["field_id", "mean_ndvi", "peak_ndvi", "scene_count"]],
        on="field_id", how="left",
    )
    fields["has_ndvi"] = fields["mean_ndvi"].notna()

    # Transparent stress components (0-100, higher = more stress).
    fields["soil_limitation"] = (100.0 - fields["soil_health_score"]).clip(0, 100)
    fields["heat_stress"] = clip01(fields["avg_heat_days_gs"] / 60.0) * 100.0
    fields["precip_deficit_stress"] = clip01((800.0 - fields["avg_gs_precip_mm"]) / 350.0) * 100.0
    fields["dry_spell_stress"] = clip01((fields["avg_dry_spell_days_gs"] - 7.0) / 23.0) * 100.0
    fields["moisture_stress"] = 0.60 * fields["precip_deficit_stress"] + 0.40 * fields["dry_spell_stress"]
    fields["climate_stress"] = 0.50 * fields["heat_stress"] + 0.50 * fields["moisture_stress"]

    # Environmental Stress Index = 50% climate + 50% soil limitation.
    fields["environmental_stress_index"] = 0.50 * fields["climate_stress"] + 0.50 * fields["soil_limitation"]

    # Crop Stress Indicator = 40% climate + 35% soil limitation + 25% rotation risk.
    fields["crop_stress_indicator"] = (
        0.40 * fields["climate_stress"]
        + 0.35 * fields["soil_limitation"]
        + 0.25 * fields["rotation_risk"]
    )
    fields["csi_climate_contribution"] = 0.40 * fields["climate_stress"]
    fields["csi_soil_contribution"] = 0.35 * fields["soil_limitation"]
    fields["csi_rotation_contribution"] = 0.25 * fields["rotation_risk"]

    for col in [
        "soil_health_score", "soil_limitation", "heat_stress", "precip_deficit_stress",
        "dry_spell_stress", "moisture_stress", "climate_stress",
        "environmental_stress_index", "crop_stress_indicator",
        "csi_climate_contribution", "csi_soil_contribution", "csi_rotation_contribution",
    ]:
        fields[col] = fields[col].round(1)

    # Risk bands for readable interpretation.
    fields["stress_band"] = pd.cut(
        fields["crop_stress_indicator"],
        bins=[-0.01, 40, 55, 100],
        labels=["Lower", "Moderate", "Higher"],
    ).astype(str)
    fields["soil_health_band"] = pd.cut(
        fields["soil_health_score"],
        bins=[-0.01, 60, 75, 100],
        labels=["Low", "Moderate", "High"],
    ).astype(str)

    fields = fields.sort_values("crop_stress_indicator", ascending=False)
    fields.to_csv(DATA / "dashboard_fields.csv", index=False)
    crop_year.to_csv(DATA / "field_crops_2021_2026.csv", index=False)
    monthly.to_csv(DATA / "weather_monthly.csv", index=False)
    yearly_farm.to_csv(DATA / "weather_yearly.csv", index=False)

    # Enriched GeoJSON for the maps.
    enriched = json.loads(json.dumps(boundaries))
    field_lookup = fields.set_index("field_id").to_dict(orient="index")
    geojson_props = {
        "area_acres", "crop_2025", "crop_2026", "planted_2026", "soil_health_score",
        "environmental_stress_index", "crop_stress_indicator", "mean_ndvi",
        "planting_date", "planting_product", "harvest_date", "harvested_acres",
        "yield_bu_ac", "harvest_moisture_pct", "harvest_status",
        "yield_vs_crop_avg_pct", "fert_n_lb_ac", "fert_date", "fall_crop",
        "fall_seeding_date", "rotation_risk",
    }
    for feature in enriched["features"]:
        fid = str(feature["properties"]["field_id"])
        feature["properties"].update({
            k: (None if pd.isna(v) else v)
            for k, v in field_lookup[fid].items()
            if k in geojson_props
        })
    (DATA / "field_boundaries.geojson").write_text(json.dumps(enriched))

    # KPI summary JSON.
    observed_ndvi = fields[fields["has_ndvi"]]
    ndvi_avg = (
        float(np.average(observed_ndvi["mean_ndvi"], weights=observed_ndvi["area_acres"]))
        if len(observed_ndvi) else None
    )
    summary = {
        "generated_for": FARM_LABEL,
        "field_count": int(len(fields)),
        "total_acres": round(float(fields["area_acres"].sum()), 3),
        "average_ndvi": round(ndvi_avg, 3) if ndvi_avg is not None else None,
        "ndvi_fields_observed": int(fields["has_ndvi"].sum()),
        "average_annual_rainfall_mm": round(float(fields["avg_annual_precip_mm"].mean()), 1),
        "average_growing_season_rainfall_mm": round(float(fields["avg_gs_precip_mm"].mean()), 1),
        "average_gdd_gs": round(float(fields["avg_gdd_gs"].mean()), 0),
        "average_soil_health_score": round(float(fields["soil_health_score"].mean()), 1),
        "average_soil_organic_matter_pct": round(float(fields["om_pct"].mean()), 2),
        "average_awc_topsoil": round(float(fields["awc_topsoil"].mean()), 3),
        "average_rootzone_awc_in": round(float(fields["awc_rootzone_in"].mean()), 2),
        "rotation_diverse_share_pct": round(
            100.0 * float((fields["crop_diversity"] >= 2).mean()), 1
        ),
        "shallow_restriction_share_pct": round(
            100.0 * float(fields["has_shallow_restriction"].mean()), 1
        ),
        "average_crop_stress_indicator": round(float(fields["crop_stress_indicator"].mean()), 1),
        "average_environmental_stress_index": round(float(fields["environmental_stress_index"].mean()), 1),
        "weather_period": "2021-2025",
        "ndvi_period": "2021-2025",
        "crop_period": "2021-2026",
        "operation_period": "2026",
        "weather_grid_note": "40 fields resolve to 2 nearby NASA POWER grid cells; field-to-field climate differences are small.",
    }

    if field_2026 is not None:
        usable = fields[fields["usable_harvest"] == True]  # noqa: E712
        crop_counts = fields["crop_2026"].value_counts().to_dict()
        crop_yields = {}
        for crop, grp in usable.groupby("harvest_crop"):
            crop_yields[str(crop)] = round(
                float(np.average(grp["yield_bu_ac"], weights=grp["harvested_acres"])), 1
            )
        fert = fields[fields["fert_product"].notna()]
        fert_rate = (
            float(np.average(fert["fert_rate_lb_ac"], weights=fert["fert_acres"]))
            if len(fert) and fert["fert_acres"].sum() > 0 else None
        )
        fert_n_rate = (
            float(np.average(fert["fert_n_lb_ac"], weights=fert["fert_acres"]))
            if len(fert) and fert["fert_acres"].sum() > 0 else None
        )
        summary.update({
            "crop_2026_counts": {str(k): int(v) for k, v in crop_counts.items()},
            "fields_with_planting_2026": int(fields["planting_acres"].notna().sum()),
            "fields_with_usable_harvest_2026": int(fields["usable_harvest"].fillna(False).sum()),
            "harvested_acres_2026": round(float(usable["harvested_acres"].sum()), 1),
            "harvest_gap_fields_2026": fields.loc[
                ~fields["usable_harvest"].fillna(False), "field_id"
            ].tolist(),
            "crop_yields_2026_bu_ac": crop_yields,
            "total_dry_bushels_2026": round(float(usable["total_dry_bu"].sum()), 0),
            "nh3_fields_2026": int(len(fert)),
            "nh3_total_product_lb_2026": round(float(fields["fert_total_lb"].fillna(0).sum()), 0),
            "nh3_total_n_lb_2026": round(float(fields["fert_n_total_lb"].fillna(0).sum()), 0),
            "nh3_avg_rate_lb_ac_2026": round(fert_rate, 1) if fert_rate is not None else None,
            "nh3_avg_n_lb_ac_2026": round(fert_n_rate, 1) if fert_n_rate is not None else None,
            "double_crop_wheat_fields_2026": fields.loc[
                fields["fall_crop"].notna(), "field_id"
            ].tolist(),
            "double_crop_wheat_acres_2026": round(float(fields["fall_seeding_acres"].fillna(0).sum()), 1),
            "repeat_2025_2026_fields": fields.loc[
                fields["rotation_repeat_2026"].fillna(False).astype(bool), "field_id"
            ].tolist(),
            "continuous_same_crop_2021_2026_fields": fields.loc[
                fields["rotation_risk"] == 100, "field_id"
            ].tolist(),
        })
    (DATA / "dashboard_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    print("\nTop 8 crop stress:")
    print(fields[["field_id", "crop_stress_indicator", "soil_health_score", "environmental_stress_index", "rotation_risk", "drainage_class", "crop_2025"]].head(8).to_string(index=False))
    print("\nLowest 8 crop stress:")
    print(fields[["field_id", "crop_stress_indicator", "soil_health_score", "environmental_stress_index", "rotation_risk", "drainage_class", "crop_2025"]].tail(8).to_string(index=False))


if __name__ == "__main__":
    main()
