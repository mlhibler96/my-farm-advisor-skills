#!/usr/bin/env python3
"""Compute mean in-field NDVI per Sentinel scene for fields with imagery.

Writes data/ndvi_timeseries.csv and data/ndvi_field_summary.csv.
"""
import json
from pathlib import Path
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.mask import mask

RUNTIME = Path("/home/coder/my-farm-advisor-runtime/data-pipeline")
FARM = RUNTIME / "growers/mo-grower/farms/hibler-farms"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data"


def scene_mean(tif_path, geom):
    with rasterio.open(tif_path) as src:
        arr, _ = mask(src, [geom], crop=True, all_touched=True, filled=False)
        data = arr[0]
        if np.ma.isMaskedArray(data):
            vals = data.compressed()
        else:
            vals = data.ravel()
        vals = vals[np.isfinite(vals)]
        # drop common nodata / invalid NDVI
        vals = vals[(vals >= -1) & (vals <= 1)]
        return float(vals.mean()) if vals.size else None


def main():
    boundaries = gpd.read_file(FARM / "boundary/field_boundaries.geojson").to_crs(4326)
    geom_by_field = {r.field_id: r.geometry for r in boundaries.itertuples()}
    rows = []
    for manifest_path in sorted((FARM / "fields").glob("*/satellite/sentinel/manifest.json")):
        fid = manifest_path.parents[2].name
        manifest = json.loads(manifest_path.read_text())
        for year_block in manifest.get("years", []):
            year = year_block.get("year")
            for scene in year_block.get("scenes", []):
                ndvi_rel = scene.get("ndvi_tif")
                if not ndvi_rel:
                    continue
                tif = RUNTIME / ndvi_rel
                if not tif.exists():
                    continue
                try:
                    val = scene_mean(tif, geom_by_field[fid])
                except Exception as exc:
                    print(f"warn {fid} {scene.get('scene_date')}: {exc}")
                    continue
                if val is not None:
                    rows.append({
                        "field_id": fid,
                        "year": int(year),
                        "date": scene.get("scene_date"),
                        "ndvi_mean": round(val, 4),
                        "cloud_cover": scene.get("cloud_cover"),
                        "coverage_pct": (scene.get("coverage") or {}).get("coverage_pct"),
                    })
    df = pd.DataFrame(rows).sort_values(["field_id", "date"])
    df.to_csv(OUT / "ndvi_timeseries.csv", index=False)
    summary = (
        df.groupby("field_id")
        .agg(scene_count=("ndvi_mean", "size"), mean_ndvi=("ndvi_mean", "mean"),
             peak_ndvi=("ndvi_mean", "max"), min_ndvi=("ndvi_mean", "min"),
             years=("year", "nunique"))
        .reset_index()
    )
    summary["mean_ndvi"] = summary["mean_ndvi"].round(4)
    summary["peak_ndvi"] = summary["peak_ndvi"].round(4)
    summary["min_ndvi"] = summary["min_ndvi"].round(4)
    summary.to_csv(OUT / "ndvi_field_summary.csv", index=False)
    print(f"NDVI rows={len(df)} fields={summary.field_id.nunique()}")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
