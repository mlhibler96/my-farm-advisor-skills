#!/usr/bin/env python3
"""Fetch SSURGO corestrictions for the map units used by the 40 Hibler fields."""
from pathlib import Path
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
SOIL = ROOT / "data" / "ssurgo_full_40.csv"
OUT = ROOT / "data" / "ssurgo_restrictions_40.csv"
SDA_URL = "https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest"
COLS = ["mukey", "compname", "reskind", "resdept_r", "resdepb_r", "reshard"]

soil = pd.read_csv(SOIL, dtype={"mukey": str})
mukeys = sorted(soil["mukey"].dropna().astype(str).unique())
rows = []
for i in range(0, len(mukeys), 100):
    chunk = mukeys[i:i+100]
    sql = (
        "SELECT c.mukey, c.compname, s.reskind, s.resdept_r, s.resdepb_r, s.reshard "
        "FROM component c JOIN corestrictions s ON c.cokey = s.cokey "
        f"WHERE c.mukey IN ({', '.join(repr(m) for m in chunk)}) "
        "ORDER BY c.mukey, s.resdept_r"
    )
    r = requests.post(SDA_URL, data={"query": sql, "format": "JSON"}, timeout=120)
    r.raise_for_status()
    for row in r.json().get("Table", []):
        rows.append(dict(zip(COLS, row)))
df = pd.DataFrame(rows, columns=COLS)
df.to_csv(OUT, index=False)
print(f"restrictions rows={len(df)} mukeys={df.mukey.nunique() if len(df) else 0}")
