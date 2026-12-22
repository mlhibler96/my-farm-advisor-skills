#!/usr/bin/env python3
"""Fetch SSURGO horizon records for all 40 Hibler field boundaries.

Queries the USDA NRCS Soil Data Access REST API (keyless) for every map unit
intersecting each field polygon, returning horizon properties to 150 cm.
Writes data/ssurgo_full_40.csv for the dashboard build step.
"""
import time
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

RUNTIME = Path("/home/coder/my-farm-advisor-runtime/data-pipeline/growers/mo-grower/farms/hibler-farms")
OUT = Path(__file__).resolve().parent.parent / "data" / "ssurgo_full_40.csv"
SDA_URL = "https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest"
COLS = [
    "mukey", "muname", "compname", "comppct_r", "drainagecl",
    "hzdept_r", "hzdepb_r", "om_r", "ph1to1h2o_r", "awc_r",
    "claytotal_r", "sandtotal_r", "silttotal_r", "dbthirdbar_r", "cec7_r",
]


def main():
    fields = gpd.read_file(RUNTIME / "boundary" / "field_boundaries.geojson").to_crs(4326)
    rows_out = []
    session = requests.Session()
    for i, (_, field) in enumerate(fields.iterrows(), 1):
        fid = str(field["field_id"])
        wkt = field.geometry.wkt
        sql = f"""
        SELECT DISTINCT
            mu.mukey, mu.muname, c.compname, c.comppct_r, c.drainagecl,
            ch.hzdept_r, ch.hzdepb_r, ch.om_r, ch.ph1to1h2o_r, ch.awc_r,
            ch.claytotal_r, ch.sandtotal_r, ch.silttotal_r, ch.dbthirdbar_r, ch.cec7_r
        FROM mapunit mu
        INNER JOIN component c ON mu.mukey = c.mukey
        LEFT JOIN chorizon ch ON c.cokey = ch.cokey
        WHERE mu.mukey IN (
            SELECT * FROM SDA_Get_Mukey_from_intersection_with_WktWgs84('{wkt}')
        )
        AND (ch.hzdept_r < 150 OR ch.hzdept_r IS NULL)
        ORDER BY c.comppct_r DESC, ch.hzdept_r ASC
        """
        try:
            r = session.post(SDA_URL, data={"query": sql, "format": "JSON"}, timeout=120)
            r.raise_for_status()
            table = r.json().get("Table", [])
        except Exception as exc:
            print(f"  error {fid}: {exc}")
            table = []
        for row in table:
            rec = dict(zip(COLS, row))
            rec["field_id"] = fid
            rows_out.append(rec)
        if i % 5 == 0 or i == len(fields):
            print(f"{i}/{len(fields)} fields, {len(rows_out)} rows", flush=True)
        time.sleep(0.08)

    df = pd.DataFrame(rows_out)
    for col in ["comppct_r", "hzdept_r", "hzdepb_r", "om_r", "ph1to1h2o_r", "awc_r",
                "claytotal_r", "sandtotal_r", "silttotal_r", "dbthirdbar_r", "cec7_r"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    print(f"rows={len(df)} fields={df['field_id'].nunique()} missing={sorted(set(fields.field_id)-set(df.field_id))}")


if __name__ == "__main__":
    main()
