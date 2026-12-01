#!/usr/bin/env python3
# pyright: reportMissingImports=false
# ruff: noqa: I001
"""One-field, one-year crop dashboard plus an all-years strip.

Picks a single field slug and year, joins three already-materialised
sources for that field-year, and renders two report-grade PNGs:

  * ``<field>_<year>_dashboard.png`` — the prototype dashboard: field
    boundary on the field-local metre frame, the Sentinel-2 NDVI seasonal
    curve, and cumulative precipitation / growing degree days for the same
    year, headed by the CDL crop name and pixel purity;
  * ``<field>_all_years.png`` — the same NDVI + monthly precipitation view
    for every year present in the Sentinel manifest, one panel per year,
    each labelled with its CDL crop.

Inputs are read from the runtime tree, never from the checkout:

  ${DATA_PIPELINE_DATA_ROOT}/data-pipeline/growers/<grower>/farms/<farm>/
      fields/<field>/boundary/field_boundary.geojson
      fields/<field>/weather/daily_weather.csv
      fields/<field>/satellite/sentinel/manifest.json
      derived/tables/<farm>_<year>_cdl.csv          (farm-level CDL rollup)

Nothing is written back into the runtime; outputs go wherever ``--out-dir``
points (the committed gallery lives under ``examples/field-year-dashboard``).
"""

from __future__ import annotations

import argparse
import calendar
import json
import os
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import geopandas as gpd  # noqa: E402
import rasterio  # noqa: E402
from matplotlib.gridspec import GridSpec  # noqa: E402
from matplotlib.ticker import MaxNLocator  # noqa: E402
from rasterio.mask import mask  # noqa: E402

_SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_SCRIPTS))
sys.path.insert(0, str(_SCRIPTS / "lib"))

import basemap as _bm  # noqa: E402
import field_events  # noqa: E402
import field_frame as ff  # noqa: E402

# Soybeans green / Corn amber; anything else stays neutral grey.
_CROP_COLORS = {"Soybeans": "#1f7a3d", "Corn": "#c98a12"}
_GREY = "#4b5563"
_NDVI = "#166534"
_PRECIP = "#2f6f9f"
_GDD = "#b45309"
_GDD_BASE_C = 10.0


def _fail(msg: str) -> "NoReturn":  # type: ignore[name-defined]
    raise SystemExit(f"field-year-dashboard: {msg}")


def _data_root() -> Path:
    raw = os.environ.get("DATA_PIPELINE_DATA_ROOT")
    if not raw:
        _fail("set DATA_PIPELINE_DATA_ROOT to the runtime root "
              "(for example /path/to/my-farm-advisor-runtime)")
    root = Path(raw).expanduser().resolve()
    base = root / "data-pipeline"
    if not base.is_dir():
        _fail(f"no data-pipeline directory under {root}")
    return base


def _field_dir(root: Path, grower: str, farm: str, field: str) -> Path:
    d = root / "growers" / grower / "farms" / farm / "fields" / field
    if not d.is_dir():
        _fail(f"field not found: {d}")
    return d


def _farm_dir(root: Path, grower: str, farm: str) -> Path:
    return root / "growers" / grower / "farms" / farm


def load_boundary(field_dir: Path) -> gpd.GeoDataFrame:
    path = field_dir / "boundary" / "field_boundary.geojson"
    if not path.exists():
        _fail(f"missing boundary: {path}")
    gdf = gpd.read_file(path)
    if gdf.crs is None:
        gdf = gdf.set_crs(4326)
    return gdf.to_crs(4326)


def cdl_crop(farm_dir: Path, farm_slug: str, field_slug: str, year: int) -> tuple[str, float]:
    """Dominant CDL crop for one field-year and its in-field pixel share."""
    table = farm_dir / "derived" / "tables" / f"{farm_slug.replace('-', '_')}_{year}_cdl.csv"
    if not table.exists():
        _fail(f"missing CDL table for {year}: {table}")
    df = pd.read_csv(table, dtype={"field_id": str})
    rows = df[df["field_id"].astype(str).str.lower() == field_slug.lower()]
    if rows.empty:
        _fail(f"field {field_slug!r} has no CDL row in {table.name}")
    row = rows.sort_values("pct", ascending=False).iloc[0]
    return str(row["crop_name"]), float(row["pct"])


def load_weather(field_dir: Path, year: int) -> pd.DataFrame:
    path = field_dir / "weather" / "daily_weather.csv"
    if not path.exists():
        _fail(f"missing weather: {path}")
    df = pd.read_csv(path)
    df["date"] = pd.to_datetime(df["date"])
    df = df[df["date"].dt.year == year].sort_values("date").reset_index(drop=True)
    if df.empty:
        _fail(f"no weather rows for {year}")
    df["doy"] = df["date"].dt.day_of_year
    df["cum_precip"] = df["PRECTOTCORR"].fillna(0.0).cumsum()
    gdd = ((df["T2M_MAX"] + df["T2M_MIN"]) / 2.0 - _GDD_BASE_C).clip(lower=0.0)
    df["cum_gdd"] = gdd.fillna(0.0).cumsum()
    return df


def _ndvi_mean(path: Path, boundary: gpd.GeoDataFrame) -> float:
    with rasterio.open(path) as ds:
        arr, _ = mask(ds, boundary.geometry, crop=True, all_touched=True)
        band = arr[0].astype("float64")
        if ds.nodata is not None:
            band[band == ds.nodata] = np.nan
        band[~np.isfinite(band)] = np.nan
        return float(np.nanmean(band)) if np.isfinite(band).any() else float("nan")


def scene_curve(field_dir: Path, root: Path, year: int) -> tuple[pd.DataFrame, dict]:
    manifest = field_dir / "satellite" / "sentinel" / "manifest.json"
    if not manifest.exists():
        _fail(f"missing Sentinel manifest: {manifest}")
    data = json.loads(manifest.read_text())
    entry = next((y for y in data.get("years", []) if int(y.get("year", 0)) == year), None)
    if entry is None:
        _fail(f"{year} is not in the Sentinel manifest")
    boundary = load_boundary(field_dir)
    rows = []
    for scene in entry.get("scenes", []):
        tif = scene.get("ndvi_tif")
        if not tif:
            continue
        path = Path(tif)
        path = path if path.is_absolute() else root / path
        if not path.exists():
            continue
        rows.append({
            "date": pd.to_datetime(scene["scene_date"]),
            "ndvi": _ndvi_mean(path, boundary),
            "cloud": float(scene.get("cloud_cover") or 0.0),
        })
    frame = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
    meta = {
        "year": year,
        "coverage_status": entry.get("coverage_status"),
        "missing_months": entry.get("missing_months") or [],
        "scene_count": int(entry.get("scene_count") or len(frame)),
    }
    return frame, meta


def _frame_for(boundary: gpd.GeoDataFrame, panel_h_in: float, panel_w_in: float) -> ff.Frame:
    geom = boundary.to_crs(4326).geometry.union_all().buffer(0)
    import math
    iq = 4 * math.pi * geom.area / (geom.length ** 2) if geom.length else 0.0
    return ff.frame_for(boundary, panel_h_in=panel_h_in, panel_w_in=panel_w_in,
                        force_rot=0.0 if iq > 0.85 else None)


def _draw_map(ax, boundary: gpd.GeoDataFrame, title: str) -> None:
    f = _frame_for(boundary, panel_h_in=4.6, panel_w_in=3.6)
    x0, y0, x1, y1 = f.geometry.total_bounds
    w, h = x1 - x0, y1 - y0
    nx = 520
    ny = max(120, int(nx * h / w))
    drew = _bm.draw(ax, f, (0.0, w, 0.0, h), ny, nx)
    if not drew:
        ax.set_facecolor("#eef2f5")
    f.geometry.boundary.plot(ax=ax, color="#b91c1c", linewidth=1.6, zorder=5)
    left, right, bottom, top = ff.view_extent(x0, x1, y0, y1)
    # A narrow right-hand band keeps the elongated footprint clear of the
    # north arrow while staying inside the same metre frame.
    right += 0.12 * max(x1 - x0, y1 - y0)
    ax.set_xlim(left, right)
    ax.set_ylim(bottom, top)
    ax.xaxis.set_major_locator(MaxNLocator(4))
    ax.yaxis.set_major_locator(MaxNLocator(4))
    ax.tick_params(labelsize=6)
    ax.set_aspect("equal")
    ax.set_xlabel(f"m from SW corner (rot {f.rot:+.1f}°)", fontsize=6)
    ax.set_ylabel("field-local m", fontsize=6)
    ff.decorate(ax, f, arrow_xy=(0.80, 0.70), arrow_r=0.10, callout=False)
    ax.set_title(title, fontsize=9, loc="left")


def _draw_ndvi(ax, curve: pd.DataFrame, crop: str, year: int, meta: dict) -> None:
    color = _CROP_COLORS.get(crop, _GREY)
    ok = curve.dropna(subset=["ndvi"])
    ax.plot(ok["date"], ok["ndvi"], color=color, linewidth=1.8, marker="o",
            markersize=4.5, zorder=3)
    ax.set_ylabel("mean NDVI (field)", fontsize=8)
    ax.set_ylim(0.0, 1.0)
    ax.grid(alpha=0.25, linewidth=0.5)
    ax.tick_params(labelsize=7)
    ax.set_title(f"NDVI — {year} {crop} ({len(ok)} of {meta.get('scene_count', len(curve))} scenes)",
                 fontsize=9, loc="left")


def _draw_weather(ax, weather: pd.DataFrame, year: int) -> None:
    ax.bar(weather["date"], weather["PRECTOTCORR"].fillna(0.0), width=1.0,
           color=_PRECIP, alpha=0.55, label="daily precipitation")
    ax.set_ylabel("precipitation (mm/day)", fontsize=8, color=_PRECIP)
    ax.tick_params(axis="y", labelsize=7, colors=_PRECIP)
    ax.set_xlabel("date", fontsize=8)
    ax.tick_params(axis="x", labelsize=7)
    ax.grid(alpha=0.25, linewidth=0.5)

    twin = ax.twinx()
    twin.plot(weather["date"], weather["cum_gdd"], color=_GDD, linewidth=1.8,
              label=f"cumulative GDD (base {_GDD_BASE_C:.0f} °C)")
    twin.set_ylabel("cumulative GDD (°C·day)", fontsize=8, color=_GDD)
    twin.tick_params(axis="y", labelsize=7, colors=_GDD)

    total_precip = float(weather["PRECTOTCORR"].fillna(0.0).sum())
    total_gdd = float(weather["cum_gdd"].iloc[-1])
    ax.set_title(
        f"Weather — {year}: {total_precip:.0f} mm total, {total_gdd:.0f} GDD",
        fontsize=9, loc="left")
    ax.set_xlim(weather["date"].min() - pd.Timedelta(days=8),
                weather["date"].max() + pd.Timedelta(days=8))


def _field_acres(boundary: gpd.GeoDataFrame) -> float:
    lon, lat = boundary.to_crs(4326).geometry.union_all().centroid.coords[0]
    utm = boundary.to_crs(ff.utm_epsg(lon, lat))
    return float(utm.geometry.area.sum() / 4046.8564224)


def stitch_order(events: list) -> list:
    """Left-to-right ordering used for both markers and caption numbers."""
    return sorted(events, key=lambda e: (e.start, e.kind))


_EVENT_COLORS = {
    "rain": "#2f6f9f",
    "heat": "#b91c1c",
    "cool": "#6b7280",
    "ndvi-rise": "#15803d",
    "ndvi-dip": "#7c3aed",
}


def _annotate_events(ax_ndvi, ax_wx, events: list) -> None:
    """Numbered markers on the panel that owns each event's metric."""
    for number, event in enumerate(events, start=1):
        ax = ax_wx if event.panel == "weather" else ax_ndvi
        color = _EVENT_COLORS.get(event.kind, "#374151")
        if event.end > event.start:
            ax.axvspan(event.start, event.end, color=color, alpha=0.10, zorder=0)
        ax.axvline(event.start, color=color, linestyle=":", linewidth=0.9,
                   alpha=0.85, zorder=1)
        ax.annotate(str(number), xy=(event.start, 0.975),
                    xycoords=("data", "axes fraction"),
                    ha="center", va="top", fontsize=7.2, fontweight="bold",
                    color="white", zorder=12,
                    bbox=dict(boxstyle="circle,pad=0.24", fc=color, ec="white", lw=0.6))


def draw_dashboard(field_slug: str, year: int, crop: str, purity: float,
                   meta: dict, curve: pd.DataFrame, weather: pd.DataFrame,
                   boundary: gpd.GeoDataFrame, out_png: Path) -> None:
    events = stitch_order(field_events.build_events(weather, curve))
    caption_rows = max(1, len(events))
    fig_h_in = 8.4 + 0.22 * caption_rows
    caption_h = (0.35 + 0.24 * caption_rows) / fig_h_in
    fig = plt.figure(figsize=(12.4, fig_h_in), dpi=170)
    grid = GridSpec(2, 3, figure=fig, width_ratios=[1.0, 1.15, 1.15],
                    height_ratios=[1.0, 1.0], wspace=0.30, hspace=0.42,
                    left=0.06, right=0.96, top=0.84,
                    bottom=caption_h + 0.065)

    ax_map = fig.add_subplot(grid[:, 0])
    ax_ndvi = fig.add_subplot(grid[0, 1:])
    ax_wx = fig.add_subplot(grid[1, 1:])

    missing = ", ".join(str(m) for m in meta["missing_months"]) or "none"
    area_acres = _field_acres(boundary)
    last_frost, first_frost = field_events.frost_window(weather)
    frost_note = ""
    if last_frost is not None and first_frost is not None:
        frost_note = (f"   ·   frost window: {last_frost:%b %d} – {first_frost:%b %d}"
                      f" (T$_{{min}}$ ≤ 0 °C)")
    fig.suptitle(f"{field_slug} — {year} {crop}",
                 fontsize=16, fontweight="bold", x=0.06, ha="left", y=0.965)
    fig.text(0.06, 0.905,
             f"CDL crop: {crop} ({purity:.1f}% of field pixels)"
             f"   ·   field area: {area_acres:.1f} ac"
             f"   ·   Sentinel-2 scenes: {meta['scene_count']}"
             f"   ·   coverage: {meta['coverage_status']} (missing months: {missing})"
             f"   ·   weather: {len(weather)} daily NASA POWER records{frost_note}",
             fontsize=8.6, color="#374151")

    _draw_map(ax_map, boundary, f"Field boundary — {field_slug}")
    _draw_ndvi(ax_ndvi, curve, crop, year, meta)
    _draw_weather(ax_wx, weather, year)
    _annotate_events(ax_ndvi, ax_wx, events)

    ax_cap = fig.add_axes([0.06, 0.022, 0.88, caption_h])
    ax_cap.set_axis_off()
    ax_cap.text(0.0, 1.0, "Notable events", transform=ax_cap.transAxes,
                fontsize=9.2, fontweight="bold", color="#111827", va="top")
    if not events:
        ax_cap.text(0.0, 0.72, "No event cleared the documented thresholds this year.",
                    transform=ax_cap.transAxes, fontsize=7.8, color="#6b7280", va="top")
    step = 0.86 / max(1, len(events))
    for number, event in enumerate(events, start=1):
        color = _EVENT_COLORS.get(event.kind, "#374151")
        y = 0.80 - (number - 1) * step
        ax_cap.text(0.0, y, f"{number}", transform=ax_cap.transAxes,
                    fontsize=7.8, fontweight="bold", color=color, va="top")
        ax_cap.text(0.024, y, event.text, transform=ax_cap.transAxes,
                    fontsize=7.8, color="#111827", va="top")

    fig.text(0.06, 0.005,
             "Sources: field boundary (pipeline runtime) · Sentinel-2 L2A NDVI masked to boundary "
             "· NASA POWER daily weather · USDA CDL crop table. Event rules and thresholds are "
             "documented in field-year-dashboard/GUIDE.md.",
             fontsize=6.6, color="#6b7280")
    fig.savefig(out_png, bbox_inches="tight")
    plt.close(fig)


def draw_all_years(field_slug: str, years: list[int], curves: dict[int, pd.DataFrame],
                   weather: dict[int, pd.DataFrame], crops: dict[int, tuple[str, float]],
                   metas: dict[int, dict], out_png: Path) -> None:
    n = len(years)
    fig, axes = plt.subplots(n, 1, figsize=(11.0, 2.05 * n + 0.9), dpi=170)
    axes = np.atleast_1d(axes)
    fig.suptitle(f"{field_slug} — NDVI and precipitation, {years[0]}–{years[-1]}",
                 fontsize=15, fontweight="bold", x=0.055, ha="left", y=0.985)
    for ax, year in zip(axes, years):
        crop, purity = crops[year]
        color = _CROP_COLORS.get(crop, _GREY)
        curve = curves[year].copy()
        curve["doy"] = curve["date"].dt.day_of_year
        ok = curve.dropna(subset=["ndvi"])
        ax.plot(ok["doy"], ok["ndvi"], color=color, linewidth=1.7, marker="o",
                markersize=4, zorder=3, label="NDVI")
        ax.set_ylim(0.0, 1.0)
        ax.set_xlim(1, 366)
        ax.set_ylabel("NDVI", fontsize=7.5)
        ax.tick_params(labelsize=7)
        ax.grid(alpha=0.22, linewidth=0.5)

        twin = ax.twinx()
        wx = weather[year].set_index("date")["PRECTOTCORR"].fillna(0.0).resample("MS").sum()
        mid_doy = pd.to_datetime([f"{year}-{m:02d}-15" for m in range(1, 13)]).day_of_year
        twin.bar(mid_doy, wx.reindex(pd.date_range(f"{year}-01-01", periods=12, freq="MS")).fillna(0.0),
                 width=22, color=_PRECIP, alpha=0.45, zorder=1)
        twin.set_ylim(0, max(60.0, float(wx.max()) * 1.25))
        twin.set_ylabel("precip mm/mo", fontsize=7)
        twin.tick_params(axis="y", labelsize=6.5, colors=_PRECIP)
        meta = metas[year]
        gaps = [calendar.month_abbr[m] for m in meta.get("missing_months", []) if 1 <= m <= 12]
        gap_note = f" · no {'/'.join(gaps)} scene" if gaps else ""
        ax.set_title(f"{year} — {crop} · CDL {purity:.0f}% · "
                     f"{len(ok)} of {len(curve)} scenes{gap_note}",
                     fontsize=9.5, loc="left", color=color)
        ax.set_zorder(2)
        ax.patch.set_visible(False)
    month_starts = pd.to_datetime([f"{years[0]}-{m:02d}-01" for m in range(1, 13)]).day_of_year
    month_labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    for ax, year in zip(axes, years):
        ax.set_xticks(month_starts)
        ax.set_xticklabels(month_labels if year == years[-1] else [], fontsize=7)
    axes[-1].set_xlabel("day of year", fontsize=8)
    fig.text(0.055, 0.006,
             "Bars: monthly precipitation (right axis). Lines: mean Sentinel-2 NDVI inside the "
             "field boundary. Crop labels from the USDA CDL table for that year. A year with "
             "fewer points than scenes has a scene whose NDVI raster held no valid in-field "
             "pixels; the gap is shown, never interpolated.",
             fontsize=6.8, color="#6b7280")
    fig.tight_layout(rect=(0.0, 0.02, 1.0, 0.965))
    fig.savefig(out_png, bbox_inches="tight")
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--grower-slug", default=os.environ.get("AG_GROWER_SLUG", "mo-grower"))
    ap.add_argument("--farm-slug", default=os.environ.get("AG_FARM_SLUG", "hibler-farms"))
    ap.add_argument("--field-slug", required=True)
    ap.add_argument("--year", type=int, required=True,
                    help="prototype year for the single-year dashboard")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--no-all-years", action="store_true",
                    help="skip the every-year strip")
    args = ap.parse_args(argv)

    root = _data_root()
    field_dir = _field_dir(root, args.grower_slug, args.farm_slug, args.field_slug)
    farm_dir = _farm_dir(root, args.grower_slug, args.farm_slug)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    crop, purity = cdl_crop(farm_dir, args.farm_slug, args.field_slug, args.year)
    curve, meta = scene_curve(field_dir, root, args.year)
    weather = load_weather(field_dir, args.year)
    boundary = load_boundary(field_dir)

    single = args.out_dir / f"{args.field_slug}_{args.year}_dashboard.png"
    draw_dashboard(args.field_slug, args.year, crop, purity, meta, curve,
                   weather, boundary, single)
    print(f"wrote {single}")

    if not args.no_all_years:
        manifest = json.loads((field_dir / "satellite" / "sentinel" / "manifest.json").read_text())
        years = sorted(int(y["year"]) for y in manifest.get("years", []))
        curves, metas = {}, {}
        for y in years:
            curves[y], metas[y] = scene_curve(field_dir, root, y)
        weathers = {y: load_weather(field_dir, y) for y in years}
        crops = {y: cdl_crop(farm_dir, args.farm_slug, args.field_slug, y) for y in years}
        multi = args.out_dir / f"{args.field_slug}_all_years.png"
        draw_all_years(args.field_slug, years, curves, weathers, crops, metas, multi)
        print(f"wrote {multi}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
