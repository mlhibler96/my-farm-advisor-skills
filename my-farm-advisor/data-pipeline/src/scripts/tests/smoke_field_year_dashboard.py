#!/usr/bin/env python3
"""Offline smoke checks for the field-year dashboard generator.

Builds a throwaway runtime layout (boundary, weather, two NDVI scenes, CDL
table), stubs the basemap fetch so nothing touches the network, renders the
prototype PNG, and asserts the pieces that are easy to get silently wrong:
crop selection, GDD base, NDVI masking, and the scene-count wording.
"""

from __future__ import annotations

import csv
import sys
import tempfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

REPORTING = Path(__file__).resolve().parents[1] / "reporting"
sys.path.insert(0, str(REPORTING))

import generate_field_year_dashboard as mod  # noqa: E402

FAILURES: list[str] = []


def check(name: str, ok: bool) -> None:
    print(f"{'ok' if ok else 'FAIL'}  {name}")
    if not ok:
        FAILURES.append(name)


def build_fixture(root: Path) -> Path:
    field = root / "growers" / "g" / "farms" / "f" / "fields" / "fld1"
    (field / "boundary").mkdir(parents=True)
    (field / "weather").mkdir(parents=True)
    (field / "satellite" / "sentinel" / "2021").mkdir(parents=True)
    (root / "growers" / "g" / "farms" / "f" / "derived" / "tables").mkdir(parents=True)

    geom = box(0.0, 0.0, 0.001, 0.001)
    gpd.GeoDataFrame({"id": ["fld1"]}, geometry=[geom], crs=4326).to_file(
        field / "boundary" / "field_boundary.geojson", driver="GeoJSON")

    dates = pd.date_range("2021-01-01", "2021-12-31", freq="D")
    with (field / "weather" / "daily_weather.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["field_id", "lat", "lon", "date", "T2M", "T2M_MAX", "T2M_MIN",
                    "PRECTOTCORR", "ALLSKY_SFC_SW_DWN", "RH2M", "WS10M"])
        for d in dates:
            w.writerow(["fld1", 39.0, -94.0, d.date(), 15, 20, 10, 1.0, 200, 60, 3])

    scenes = []
    for i, (day, value) in enumerate([("2021-06-01", 0.4), ("2021-08-01", 0.8)]):
        scene_dir = field / "satellite" / "sentinel" / "2021" / f"scene{i}"
        scene_dir.mkdir()
        tif = scene_dir / "ndvi.tif"
        data = np.full((4, 4), value, dtype="float32")
        with rasterio.open(tif, "w", driver="GTiff", height=4, width=4, count=1,
                           dtype="float32", crs="EPSG:4326",
                           transform=from_origin(0.0, 0.001, 0.00025, 0.00025),
                           nodata=-9999.0) as ds:
            ds.write(data, 1)
        scenes.append({
            "scene_id": f"s{i}", "scene_date": day, "cloud_cover": 1.0,
            "status": "complete",
            "ndvi_tif": str(tif.relative_to(root)),
        })
    (field / "satellite" / "sentinel" / "manifest.json").write_text(
        '{"years":[{"year":2021,"status":"complete","scene_count":2,'
        '"coverage_status":"full","missing_months":[],"scenes":'
        + __import__("json").dumps(scenes) + "}]}")

    with (root / "growers" / "g" / "farms" / "f" / "derived" / "tables" / "f_2021_cdl.csv").open(
            "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["field_id", "year", "crop_code", "crop_name", "pixel_count", "pct", "crop_source"])
        w.writerow(["fld1", 2021, 1, "Corn", 10, 25.0, "cdl"])
        w.writerow(["fld1", 2021, 5, "Soybeans", 30, 75.0, "cdl"])
    return field


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="fyd-smoke-") as tmp:
        dp = Path(tmp) / "rt" / "data-pipeline"
        field = build_fixture(dp)
        import os
        os.environ["DATA_PIPELINE_DATA_ROOT"] = str(Path(tmp) / "rt")

        check("CDL picks the dominant crop",
              mod.cdl_crop(dp / "growers" / "g" / "farms" / "f", "f", "fld1", 2021)
              == ("Soybeans", 75.0))

        weather = mod.load_weather(field, 2021)
        check("weather covers 365 days", len(weather) == 365)
        check("precipitation sums the year", abs(weather["cum_precip"].iloc[-1] - 365.0) < 0.01)
        check("GDD uses base 10 C from TMAX/TMIN mean",
              abs(weather["cum_gdd"].iloc[0] - 5.0) < 0.01)

        curve, meta = mod.scene_curve(field, dp, 2021)
        check("both scenes kept", len(curve) == 2 and meta["scene_count"] == 2)
        check("NDVI values survive the mask",
              np.allclose(sorted(curve["ndvi"]), [0.4, 0.8], atol=1e-3))

        events = mod.field_events.build_events(weather, curve)
        check("events detected for the fixture", len(events) == 1
              and events[0].kind == "ndvi-rise")
        check("every event maps to a numbered panel",
              all(e.kind in mod._PANEL_FOR_KIND for e in events))
        notes = mod._alignment_notes(curve, weather)
        check("cross-panel notes are generated",
              bool(notes) and notes[0][0] == "01↔02")
        check("all five panel renderers are wired",
              all(callable(getattr(mod, name, None)) for name in
                  ("_panel_ndvi", "_panel_precip", "_panel_temperature", "_panel_gdd",
                   "_panel_spi")))

        # No tiles in a smoke test.
        mod._bm.draw = lambda *a, **k: False  # type: ignore[assignment]
        out = Path(tmp) / "out"
        rc = mod.main(["--grower-slug", "g", "--farm-slug", "f", "--field-slug", "fld1",
                       "--year", "2021", "--out-dir", str(out), "--no-all-years"])
        png = out / "fld1_2021_dashboard.png"
        check("dashboard PNG written", rc == 0 and png.exists() and png.stat().st_size > 20_000)

        # bbox_inches="tight" grows the canvas to fit any artist that overflows the
        # figure. A single long footer line did exactly that and left a blank band on
        # the right, so pin the canvas to the figure width (13.6 in at 150 dpi).
        from PIL import Image
        with Image.open(png) as im:
            width, height = im.size
        check("canvas stays at the figure width (no overflowing text)",
              width <= 2100 and height <= 2000 and width / height > 1.0)

        summary_path = out / "fld1_2021_summary.json"
        check("summary JSON written next to the PNG",
              summary_path.exists() and summary_path.parent == png.parent)
        summary = __import__("json").loads(summary_path.read_text())
        check("summary names the field-year and crop",
              summary["field"]["slug"] == "fld1" and summary["year"] == 2021
              and summary["crop"]["name"] == "Soybeans")
        check("summary repeats the headline metrics",
              abs(summary["metrics"]["precip_total_mm"] - 365.0) < 0.05
              and summary["metrics"]["days_ge_10mm"] == 0
              and abs(summary["metrics"]["gdd_total_base10c"] - 1825.0) < 0.1)
        check("summary events match the timeline",
              [e["kind"] for e in summary["events"]] == [e.kind for e in events]
              and all(e["start"] and e["panel"] for e in summary["events"]))
        check("short record degrades drought context instead of inventing it",
              summary["drought"]["monthly"] == []
              and summary["drought"]["reference_years"] < 3)

    if FAILURES:
        print(f"\n{len(FAILURES)} check(s) failed")
        return 1
    print("\nall field-year-dashboard smoke checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
