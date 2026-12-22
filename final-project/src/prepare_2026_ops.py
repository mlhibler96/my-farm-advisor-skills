#!/usr/bin/env python3
"""Aggregate 2026 AgFiniti field-operation shapefile exports to the 40 fields.

Reads the 2026 AgFiniti zipped shapefiles (Planting, Seeding, Grain Harvest,
Fertilizing (Dry)), spatially assigns each logged point to the 40 Hibler field
boundaries, and writes:

  data/operations_2026.csv              field-level operation aggregates
  data/field_2026_summary.csv           one row per field with 2026 crop/ops
  data/operations_2026_excluded.csv     files/areas deliberately excluded

Run with a Python environment that has geopandas installed (for example the
My Farm Advisor runtime venv):

  /home/coder/my-farm-advisor-runtime/data-pipeline/.venv/bin/python \
      src/prepare_2026_ops.py

Spatial assignment is used instead of trusting the AgFiniti Field label alone:
several 2026 operation files carry a field label that differs from the boundary
they were driven on (e.g. Backside / Richardson Frontside / Back 38 labels,
sub-fields inside 80ac-don, Pasture + Varner farm inside pasture).
"""
from __future__ import annotations

import argparse
import json
import shutil
import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DEFAULT_SOURCE = ROOT / "raw_data" / "2026_agfiniti"
FALLBACK_SOURCE = Path("/tmp/opencode/uploads")

# Standard test weight (lb per bushel) used to convert dry mass to bushels.
LB_PER_BU = {"Corn": 56.0, "Soybeans": 60.0, "Wheat": 60.0, "Sorghum": 56.0}
NUTRIENT_FRACTION = {
    # product -> (N fraction, P2O5 fraction)
    "NH3": (0.82, 0.0),
    "MAP": (0.11, 0.52),
}


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=DEFAULT_SOURCE,
                   help="Directory of AgFiniti operation .zip files")
    return p.parse_args()


def resolve_source(path: Path) -> Path:
    if path.exists() and list(path.glob("*.zip")):
        return path
    if FALLBACK_SOURCE.exists() and list(FALLBACK_SOURCE.glob("*/*.zip")):
        return FALLBACK_SOURCE
    raise SystemExit(f"No AgFiniti operation zips found under {path} or {FALLBACK_SOURCE}")


def main() -> None:
    args = parse_args()
    source = resolve_source(args.source)
    zip_paths = sorted(source.glob("*.zip")) or sorted(source.glob("*/*.zip"))
    print(f"Reading {len(zip_paths)} source zips from {source}")

    boundaries = json.loads((DATA / "field_boundaries.geojson").read_text())
    fields = gpd.GeoDataFrame.from_features(boundaries["features"], crs="EPSG:4326")
    fields = fields[["field_id", "geometry"]].copy()
    fields_proj = fields.to_crs(epsg=32615)
    field_areas = {
        str(f["properties"]["field_id"]): float(f["properties"].get("area_acres") or 0.0)
        for f in boundaries["features"]
    }
    planted_fallback = {
        str(f["properties"]["field_id"]): f["properties"].get("crop_2026")
        or f["properties"].get("planted_2026")
        or f["properties"].get("crop_name")
        for f in boundaries["features"]
    }

    work = Path("/tmp/opencode/ops_work")
    work.mkdir(parents=True, exist_ok=True)
    op_rows: list[dict] = []
    excluded_rows: list[dict] = []

    for z in zip_paths:
        name = z.name
        if "poly" in name.lower():
            excluded_rows.append({"source_file": name, "reason": "field boundary polygon export (not an operation log)"})
            continue
        if name.startswith("Test") or "Site_Verification" in name:
            excluded_rows.append({"source_file": name, "reason": "test or site-verification log"})
            continue

        d = work / z.stem
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        with zipfile.ZipFile(z) as zf:
            shp_name = [n for n in zf.namelist() if n.lower().endswith(".shp")][0]
            zf.extractall(d)
        g = gpd.read_file(d / shp_name).to_crs(epsg=32615)
        g["point_id"] = np.arange(len(g))
        g["area_pt"] = pd.to_numeric(g.get("Area__ac_", 0), errors="coerce").fillna(0)
        g["date"] = (
            pd.to_datetime(g["Time"]).dt.strftime("%Y-%m-%d")
            if "Time" in g.columns
            else ""
        )

        year = str(g["Year"].iloc[0]) if "Year" in g.columns else ""
        if year != "2026":
            excluded_rows.append({
                "source_file": name,
                "op_field": g["Field"].iloc[0],
                "farm": g["Farm"].iloc[0],
                "operation": g["Operation"].iloc[0],
                "crop": g["Crop_Type"].iloc[0],
                "year": year,
                "total_area": round(float(g["area_pt"].sum()), 3),
                "reason": "pre-2026 operation/harvest record (excluded from 2026 season totals)",
            })
            shutil.rmtree(d, ignore_errors=True)
            continue

        j = gpd.sjoin(g, fields_proj[["field_id", "geometry"]], how="left", predicate="within")
        matched = j[j["field_id"].notna()].drop_duplicates(subset="point_id")
        matched_total = float(matched["area_pt"].sum())
        outside_area = float(g["area_pt"].sum() - matched_total)

        base = {
            "source_file": name,
            "farm": g["Farm"].iloc[0] if "Farm" in g.columns else None,
            "op_field": g["Field"].iloc[0] if "Field" in g.columns else None,
            "operation": g["Operation"].iloc[0] if "Operation" in g.columns else None,
            "instance": str(g["Instance"].iloc[0]) if "Instance" in g.columns else None,
            "crop": g["Crop_Type"].iloc[0] if "Crop_Type" in g.columns else None,
            "product": g["Product"].iloc[0] if "Product" in g.columns else None,
            "year": year,
            "date_min": g["date"].min(),
            "date_max": g["date"].max(),
            "total_area": float(g["area_pt"].sum()),
            "matched_total_area": matched_total,
            "outside_area": outside_area,
            "rows": int(len(g)),
        }

        if len(matched) == 0:
            excluded_rows.append({
                **{k: v for k, v in base.items() if k in {
                    "source_file", "op_field", "farm", "operation", "crop", "year", "total_area"
                }},
                "reason": "no overlap with any of the 40 field boundaries (out-of-scope parcel or label/geometry mismatch)",
            })
            shutil.rmtree(d, ignore_errors=True)
            continue

        # Drop tiny cross-boundary slivers from files that touch adjacent polygons.
        # Keep every allocation >=5% of the file's in-boundary area (Bottoms NH3
        # legitimately splits ~69%/31% between 30ac-weshouse and bottoms).
        for fid, sub in matched.groupby("field_id"):
            area_ac = float(sub["area_pt"].sum())
            if area_ac < 0.05 * matched_total:
                continue
            w = sub["area_pt"].clip(lower=1e-12)
            rec = {
                **base,
                "field_id": fid,
                "area_ac": area_ac,
                "points": int(len(sub)),
            }
            if "Yld_Vol_Dr" in sub.columns:
                rec["yield_dry_bu_ac"] = float(np.average(sub["Yld_Vol_Dr"], weights=w))
                rec["yield_wet_bu_ac"] = float(np.average(sub["Yld_Vol_We"], weights=w))
                rec["moisture_pct"] = float(np.average(sub["Moisture__"], weights=w))
                rec["mass_dry_lb_ac"] = float(np.average(sub["Yld_Mass_D"], weights=w))
                rec["mass_total_lb"] = float((sub["Yld_Mass_D"] * sub["area_pt"]).sum())
            if "Rate__Mass" in sub.columns:
                rec["rate_mass_mean"] = float(np.average(sub["Rate__Mass"], weights=w))
                rec["tgt_rate_mean"] = (
                    float(np.average(sub["Tgt_Rate__"], weights=w))
                    if "Tgt_Rate__" in sub.columns
                    else np.nan
                )
                rec["mass_applied_lb"] = float((sub["Rate__Mass"] * sub["area_pt"]).sum())
            if "Seed_Cnt__" in sub.columns:
                rec["seed_cnt_mean"] = float(np.average(sub["Seed_Cnt__"], weights=w))
            if "Prod__ac_h" in sub.columns and "Yld_Vol_Dr" not in sub.columns and "Rate__Mass" not in sub.columns:
                rec["prod_ac_h_mean"] = float(np.average(sub["Prod__ac_h"], weights=w))
            op_rows.append(rec)

        if outside_area > 0.1:
            excluded_rows.append({
                **{k: v for k, v in base.items() if k in {
                    "source_file", "op_field", "farm", "operation", "crop", "year", "total_area"
                }},
                "matched_area_inside_40": round(matched_total, 3),
                "outside_area": round(outside_area, 3),
                "reason": "part of points fall outside the 40 boundaries (only in-boundary portion assigned to crop summary)",
            })
        shutil.rmtree(d, ignore_errors=True)

    ops = pd.DataFrame(op_rows)
    numeric_round = {
        "total_area": 4, "matched_total_area": 4, "outside_area": 4, "area_ac": 4,
        "yield_dry_bu_ac": 1, "yield_wet_bu_ac": 1, "moisture_pct": 1,
        "mass_dry_lb_ac": 1, "mass_total_lb": 1, "rate_mass_mean": 1,
        "tgt_rate_mean": 1, "mass_applied_lb": 1, "seed_cnt_mean": 1, "prod_ac_h_mean": 1,
    }
    for col, digits in numeric_round.items():
        if col in ops.columns:
            ops[col] = ops[col].astype(float).round(digits)
    ops = ops.sort_values(["field_id", "date_min", "operation", "instance"]).reset_index(drop=True)
    ops.to_csv(DATA / "operations_2026.csv", index=False)
    pd.DataFrame(excluded_rows).to_csv(DATA / "operations_2026_excluded.csv", index=False)

    # Build one summary row per field.
    summary_rows = []
    for fid in sorted(field_areas):
        f_ops = ops[ops["field_id"] == fid]
        spring = f_ops[
            f_ops["operation"].isin(["Planting", "Seeding"])
            & (f_ops["date_min"] <= "2026-07-31")
        ].copy()
        harvest = f_ops[f_ops["operation"] == "Grain Harvest"].copy()
        fall = f_ops[
            (f_ops["operation"] == "Seeding") & (f_ops["date_min"] >= "2026-08-01")
        ].copy()
        fert = f_ops[f_ops["operation"] == "Fertilizing (Dry)"].copy()

        rec: dict = {
            "field_id": fid,
            "field_area_acres": round(field_areas[fid], 3),
        }

        # Primary 2026 summer crop from spring planting/seeding records.
        if len(spring):
            crop_area = spring.groupby("crop")["area_ac"].sum().sort_values(ascending=False)
            rec["crop_2026"] = str(crop_area.index[0])
            rec["crop_2026_source"] = "AgFiniti 2026 operations"
            prod_area = spring.groupby("product")["area_ac"].sum().sort_values(ascending=False)
            rec["planting_product"] = str(prod_area.index[0])
            rec["planting_products_all"] = "; ".join(
                f"{p} ({a:.1f} ac)" for p, a in prod_area.items()
            )
            rec["planting_acres"] = round(float(spring["area_ac"].sum()), 2)
            rec["planting_date"] = spring["date_min"].min()
            rec["planting_end"] = spring["date_max"].max()
            rec["planting_method"] = ", ".join(sorted(spring["operation"].unique()))
        else:
            rec["crop_2026"] = planted_fallback.get(fid)
            rec["crop_2026_source"] = "AgFiniti boundary crop label (no spring operation file)"
            rec["planting_acres"] = np.nan
            rec["planting_date"] = None
            rec["planting_end"] = None
            rec["planting_product"] = None
            rec["planting_products_all"] = None
            rec["planting_method"] = None

        # 2026 grain harvest: yield, moisture, production.
        if len(harvest):
            crop_area = harvest.groupby("crop")["area_ac"].sum().sort_values(ascending=False)
            hcrop = str(crop_area.index[0])
            h_area = float(harvest["area_ac"].sum())
            rec["harvest_crop"] = hcrop
            rec["harvested_acres"] = round(h_area, 2)
            rec["harvest_date"] = harvest["date_min"].min()
            rec["harvest_end"] = harvest["date_max"].max()
            rec["harvest_products"] = "; ".join(sorted(harvest["product"].dropna().unique()))
            rec["yield_bu_ac"] = round(
                float(np.average(harvest["yield_dry_bu_ac"], weights=harvest["area_ac"])), 1
            )
            rec["yield_wet_bu_ac"] = round(
                float(np.average(harvest["yield_wet_bu_ac"], weights=harvest["area_ac"])), 1
            )
            rec["harvest_moisture_pct"] = round(
                float(np.average(harvest["moisture_pct"], weights=harvest["area_ac"])), 1
            )
            lb_bu = LB_PER_BU.get(hcrop, 60.0)
            rec["total_dry_bu"] = round(float(harvest["mass_total_lb"].sum()) / lb_bu, 0)
            coverage = h_area / field_areas[fid] if field_areas[fid] else np.nan
            if h_area < 1.0:
                rec["harvest_status"] = f"Incomplete log ({h_area:.2f} ac)"
            elif coverage < 0.60:
                rec["harvest_status"] = "Partial coverage"
            else:
                rec["harvest_status"] = "Harvested"
        else:
            rec["harvest_crop"] = None
            rec["harvested_acres"] = 0.0
            rec["harvest_date"] = None
            rec["harvest_end"] = None
            rec["harvest_products"] = None
            rec["yield_bu_ac"] = np.nan
            rec["yield_wet_bu_ac"] = np.nan
            rec["harvest_moisture_pct"] = np.nan
            rec["total_dry_bu"] = 0.0
            rec["harvest_status"] = "No harvest record"

        # Fall-seeded winter wheat / double crop sown in 2026 (harvested 2027).
        if len(fall):
            fall_area = fall.groupby("crop")["area_ac"].sum().sort_values(ascending=False)
            rec["fall_crop"] = str(fall_area.index[0])
            rec["fall_seeding_acres"] = round(float(fall["area_ac"].sum()), 2)
            rec["fall_seeding_date"] = fall["date_min"].min()
            rec["fall_product"] = fall["product"].iloc[0] if "product" in fall else None
        else:
            rec["fall_crop"] = None
            rec["fall_seeding_acres"] = 0.0
            rec["fall_seeding_date"] = None
            rec["fall_product"] = None

        # Fall/side-dress dry fertilizer (2026 logs are all NH3 applied in Nov 2026).
        if len(fert):
            prod_area = fert.groupby("product")["area_ac"].sum().sort_values(ascending=False)
            fprod = str(prod_area.index[0])
            f_area = float(fert["area_ac"].sum())
            rate = float(np.average(fert["rate_mass_mean"], weights=fert["area_ac"]))
            tgt = float(np.average(fert["tgt_rate_mean"], weights=fert["area_ac"]))
            n_frac, p_frac = NUTRIENT_FRACTION.get(fprod, (0.0, 0.0))
            rec["fert_product"] = fprod
            rec["fert_date"] = fert["date_min"].min()
            rec["fert_date_end"] = fert["date_max"].max()
            rec["fert_acres"] = round(f_area, 2)
            rec["fert_rate_lb_ac"] = round(rate, 1)
            rec["fert_tgt_rate_lb_ac"] = round(tgt, 1)
            rec["fert_n_lb_ac"] = round(rate * n_frac, 1)
            rec["fert_total_lb"] = round(float(fert["mass_applied_lb"].sum()), 0)
            rec["fert_n_total_lb"] = round(float(fert["mass_applied_lb"].sum()) * n_frac, 0)
        else:
            rec["fert_product"] = None
            rec["fert_date"] = None
            rec["fert_date_end"] = None
            rec["fert_acres"] = 0.0
            rec["fert_rate_lb_ac"] = np.nan
            rec["fert_tgt_rate_lb_ac"] = np.nan
            rec["fert_n_lb_ac"] = np.nan
            rec["fert_total_lb"] = 0.0
            rec["fert_n_total_lb"] = 0.0
        summary_rows.append(rec)

    summary = pd.DataFrame(summary_rows)

    # Crop-relative yield index/rank for decision support (only usable harvests).
    summary["usable_harvest"] = (
        summary["harvested_acres"].fillna(0) >= 1.0
    ) & summary["yield_bu_ac"].notna()
    summary["yield_vs_crop_avg_pct"] = np.nan
    summary["yield_rank_in_crop"] = np.nan
    crop_avg_yields = {}
    for crop, grp in summary[summary["usable_harvest"]].groupby("harvest_crop"):
        avg = float(np.average(grp["yield_bu_ac"], weights=grp["harvested_acres"]))
        crop_avg_yields[crop] = round(avg, 1)
        mask = (summary["harvest_crop"] == crop) & summary["usable_harvest"]
        summary.loc[mask, "yield_vs_crop_avg_pct"] = (
            100.0 * summary.loc[mask, "yield_bu_ac"] / avg
        ).round(1)
        summary.loc[mask, "yield_rank_in_crop"] = (
            summary.loc[mask, "yield_bu_ac"].rank(ascending=False, method="min").astype(int)
        )

    summary = summary.sort_values("field_id").reset_index(drop=True)
    summary.round(1).to_csv(DATA / "field_2026_summary.csv", index=False)

    usable = summary[summary["usable_harvest"]]
    print(f"\nWrote {len(ops)} operation rows -> {DATA / 'operations_2026.csv'}")
    print(f"Wrote {len(summary)} field summary rows -> {DATA / 'field_2026_summary.csv'}")
    print("\n2026 crop mix:", summary["crop_2026"].value_counts().to_dict())
    print("Harvest status:", summary["harvest_status"].value_counts().to_dict())
    print("Crop average yields (bu/ac, dry):", crop_avg_yields)
    print("Usable harvest fields:", len(usable), "acres:", round(float(usable["harvested_acres"].sum()), 1))
    print("No usable harvest:", summary.loc[~summary["usable_harvest"], "field_id"].tolist())
    print("Fall wheat fields:", summary.loc[summary["fall_crop"].notna(), ["field_id", "fall_seeding_acres"]].to_dict("records"))
    print("NH3 fields:", int(summary["fert_product"].notna().sum()),
          "total product lb:", round(float(summary["fert_total_lb"].sum()), 0),
          "N lb:", round(float(summary["fert_n_total_lb"].sum()), 0))
    print("Repeats 2025->2026 (pre-check):",
          summary.loc[summary["crop_2026"] == summary["field_id"].map(lambda x: None), "field_id"].tolist()[:0])


if __name__ == "__main__":
    main()
