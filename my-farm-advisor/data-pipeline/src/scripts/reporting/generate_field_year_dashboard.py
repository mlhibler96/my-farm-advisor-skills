#!/usr/bin/env python3
# pyright: reportMissingImports=false
# ruff: noqa: I001
"""One-field, one-year crop dashboard plus an all-years strip.

Picks a single field slug and year, joins already-materialised sources for that
field-year, and renders two report-grade PNGs:

  * ``<field>_<year>_dashboard.png`` — four stacked panels on one shared date
    axis, in this order:

      01 NDVI (mean inside the field boundary)
      02 Precipitation (daily bars + cumulative line)
      03 Temperature (daily max / min / mean, with hot-day and frost guides)
      04 Cumulative GDD (base 10 °C)
      05 Drought context (SPI-3, a supplementary stretch panel)

    A numbered event timeline sits above panel 01 and every guide runs down
    through the panels, so a reader can scan one date vertically. A side
    column carries the field map, the year's headline numbers, and short
    generated notes that point at the panels they came from.

    The same run also writes ``<field>_<year>_summary.json``: the detected
    events, headline metrics, and the SPI series in machine-readable form,
    next to the PNG.

  * ``<field>_all_years.png`` — NDVI + monthly precipitation for every year in
    the Sentinel manifest, one panel per year, labelled with its CDL crop.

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
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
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
import drought  # noqa: E402
import field_events  # noqa: E402
import field_frame as ff  # noqa: E402

# Soybeans green / Corn amber; anything else stays neutral grey.
_CROP_COLORS = {"Soybeans": "#1f7a3d", "Corn": "#c98a12"}
_GREY = "#4b5563"
_MUTED = "#6b7280"
_NDVI = "#166534"
_PRECIP = "#2f6f9f"
_TMAX = "#b91c1c"
_TMIN = "#1d4ed8"
_TBAND = "#f59e0b"
_GDD = "#b45309"
_GUIDE = "#9ca3af"
_SPI_DRY = "#b45309"
_SPI_WET = "#1d4ed8"
_SPI_NEUTRAL = "#94a3b8"
_GRID = "#d1d5db"
_GDD_BASE_C = 10.0
_HOT_C = 32.0
_FROST_C = 0.0

# Which numbered panel owns each event family.
_PANEL_FOR_KIND = {
    "ndvi-rise": (1, "NDVI"),
    "ndvi-dip": (1, "NDVI"),
    "rain": (2, "Precipitation"),
    "heat": (3, "Temperature"),
    "cool": (3, "Temperature"),
    "frost": (3, "Temperature"),
}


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


def read_weather(field_dir: Path) -> pd.DataFrame:
    """The field's whole daily record, parsed and sorted (all years)."""
    path = field_dir / "weather" / "daily_weather.csv"
    if not path.exists():
        _fail(f"missing weather: {path}")
    df = pd.read_csv(path)
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values("date").reset_index(drop=True)


def derive_weather(daily: pd.DataFrame, year: int) -> pd.DataFrame:
    df = daily[daily["date"].dt.year == year].sort_values("date").reset_index(drop=True)
    if df.empty:
        _fail(f"no weather rows for {year}")
    df["doy"] = df["date"].dt.day_of_year
    df["cum_precip"] = df["PRECTOTCORR"].fillna(0.0).cumsum()
    gdd = ((df["T2M_MAX"] + df["T2M_MIN"]) / 2.0 - _GDD_BASE_C).clip(lower=0.0)
    df["cum_gdd"] = gdd.fillna(0.0).cumsum()
    return df


def load_weather(field_dir: Path, year: int) -> pd.DataFrame:
    return derive_weather(read_weather(field_dir), year)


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


def _field_acres(boundary: gpd.GeoDataFrame) -> float:
    lon, lat = boundary.to_crs(4326).geometry.union_all().centroid.coords[0]
    utm = boundary.to_crs(ff.utm_epsg(lon, lat))
    return float(utm.geometry.area.sum() / 4046.8564224)


# ----------------------------------------------------------------- map panel
def _frame_for(boundary: gpd.GeoDataFrame, panel_h_in: float, panel_w_in: float) -> ff.Frame:
    geom = boundary.to_crs(4326).geometry.union_all().buffer(0)
    import math
    iq = 4 * math.pi * geom.area / (geom.length ** 2) if geom.length else 0.0
    return ff.frame_for(boundary, panel_h_in=panel_h_in, panel_w_in=panel_w_in,
                        force_rot=0.0 if iq > 0.85 else None)


def _map_frame(boundary: gpd.GeoDataFrame) -> ff.Frame:
    return _frame_for(boundary, panel_h_in=3.4, panel_w_in=3.5)


def _map_extent(f: ff.Frame) -> tuple[float, float, float, float]:
    """Plot extent in field-local metres, including the north-arrow band."""
    x0, y0, x1, y1 = f.geometry.total_bounds
    left, right, bottom, top = ff.view_extent(x0, x1, y0, y1)
    right += 0.12 * max(x1 - x0, y1 - y0)
    return left, right, bottom, top


def _draw_map(ax, f: ff.Frame, title: str) -> None:
    x0, y0, x1, y1 = f.geometry.total_bounds
    w, h = x1 - x0, y1 - y0
    nx = 520
    ny = max(120, int(nx * h / w))
    drew = _bm.draw(ax, f, (0.0, w, 0.0, h), ny, nx)
    if not drew:
        ax.set_facecolor("#eef2f5")
    f.geometry.boundary.plot(ax=ax, color="#b91c1c", linewidth=1.6, zorder=5)
    left, right, bottom, top = _map_extent(f)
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


# ------------------------------------------------------------- axis helpers
def _month_axis(ax, year: int, show_labels: bool, grid: bool = True) -> None:
    ax.set_xlim(pd.Timestamp(year=year, month=1, day=1) - pd.Timedelta(days=4),
                pd.Timestamp(year=year, month=12, day=31) + pd.Timedelta(days=4))
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.tick_params(axis="x", labelsize=7.4, length=2.5)
    if grid:
        for month in range(2, 13):
            ax.axvline(pd.Timestamp(year=year, month=month, day=1), color=_GRID,
                       linewidth=0.6, linestyle=(0, (1, 2)), zorder=0.4)
    if show_labels:
        ax.set_xlabel("date (one axis shared by all panels)", fontsize=8, color="#111827")
    else:
        ax.tick_params(axis="x", labelbottom=False)


def _panel_head(ax, number: int, name: str, detail: str) -> None:
    ax.set_title(f"{number:02d} · {name}", fontsize=9.8, loc="left",
                 fontweight="bold", color="#111827", pad=6)
    if detail:
        ax.text(1.0, 1.015, detail, transform=ax.transAxes, ha="right", va="bottom",
                fontsize=7.4, color=_MUTED)


def _panel_style(ax, ylabel: str, unit: str) -> None:
    ax.set_ylabel(f"{ylabel}\n({unit})" if unit else ylabel, fontsize=8.2)
    ax.tick_params(axis="y", labelsize=7.4)
    ax.grid(axis="y", alpha=0.25, linewidth=0.5)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


# ------------------------------------------------------------------- panels
def _panel_ndvi(ax, curve: pd.DataFrame, crop: str, year: int, meta: dict) -> None:
    color = _CROP_COLORS.get(crop, _GREY)
    ok = curve.dropna(subset=["ndvi"]).sort_values("date").reset_index(drop=True)
    _panel_style(ax, "NDVI", "index 0–1")
    ax.set_ylim(0.0, 1.0)
    if ok.empty:
        ax.text(0.5, 0.5, "no scene in this year had valid in-field NDVI",
                transform=ax.transAxes, ha="center", va="center", fontsize=8,
                color=_MUTED)
        _panel_head(ax, 1, "NDVI", "0 of "
                    f"{meta.get('scene_count', len(curve))} scenes")
        return

    ax.fill_between(ok["date"], 0.0, ok["ndvi"], color=color, alpha=0.10, zorder=2)
    ax.plot(ok["date"], ok["ndvi"], color=color, linewidth=1.9, marker="o",
            markersize=5, zorder=3, label=f"mean NDVI ({crop})")
    ax.legend(loc="upper left", fontsize=7.2, frameon=False, handlelength=1.8)

    peak = ok.loc[ok["ndvi"].idxmax()]
    ax.annotate(f"{peak['ndvi']:.2f}", xy=(peak["date"], peak["ndvi"]),
                xytext=(7, 4), textcoords="offset points", ha="left", fontsize=7,
                color="#111827",
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.75))

    dips = field_events.ndvi_steps(curve, limit_rises=0, limit_dips=1)
    if dips:
        dip = dips[0]
        value = float(ok.loc[ok["date"] == dip.start, "ndvi"].iloc[0])
        ax.annotate(f"{value:.2f}", xy=(dip.start, value), xytext=(7, -10),
                    textcoords="offset points", ha="left", fontsize=7, color="#111827",
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none",
                              alpha=0.75))
    _panel_head(ax, 1, "NDVI — mean inside the field boundary",
                f"{len(ok)} of {meta.get('scene_count', len(curve))} scenes · "
                f"peak {peak['ndvi']:.2f} on {peak['date']:%b %d}")


def _panel_precip(ax, weather: pd.DataFrame, year: int) -> None:
    _panel_style(ax, "precipitation", "mm/day")
    cols = weather["PRECTOTCORR"].fillna(0.0)
    ax.bar(weather["date"], cols, width=1.0, color=_PRECIP, alpha=0.55,
           label="daily precipitation", zorder=2)
    top = max(35.0, float(cols.max()) * 1.22)
    ax.set_ylim(0.0, top)
    ax.tick_params(axis="y", labelsize=7.4, colors=_PRECIP)
    ax.spines["left"].set_color(_PRECIP)

    twin = ax.twinx()
    twin.plot(weather["date"], weather["cum_precip"], color="#0f4c75", linewidth=1.4,
              linestyle="-", label="cumulative precipitation", zorder=3)
    twin.set_ylabel("cumulative (mm)", fontsize=8, color="#0f4c75")
    twin.tick_params(axis="y", labelsize=7.2, colors="#0f4c75")
    twin.spines["top"].set_visible(False)
    twin.spines["right"].set_color("#0f4c75")

    lines, labels = ax.get_legend_handles_labels()
    lines2, labels2 = twin.get_legend_handles_labels()
    ax.legend(lines + lines2, labels + labels2, loc="upper left", fontsize=7,
              frameon=False, handlelength=1.8)

    wettest = weather.loc[cols.idxmax()]
    ax.annotate(f"{cols.max():.0f} mm", xy=(wettest["date"], cols.max()),
                xytext=(5, 2), textcoords="offset points", fontsize=7,
                color="#1e3a5f", fontweight="bold")
    total = float(cols.sum())
    soak = int((cols >= 10).sum())
    _panel_head(ax, 2, "Precipitation — daily bars and cumulative total",
                f"{total:,.0f} mm · {soak} days ≥ 10 mm")


def _panel_temperature(ax, weather: pd.DataFrame, year: int) -> None:
    _panel_style(ax, "temperature", "°C")
    dates = weather["date"]
    ax.fill_between(dates, weather["T2M_MIN"], weather["T2M_MAX"], color=_TBAND,
                    alpha=0.13, linewidth=0, zorder=1)
    ax.plot(dates, weather["T2M"], color=_GREY, linewidth=0.9, linestyle="--",
            zorder=3, label="mean (T2M)")
    ax.plot(dates, weather["T2M_MAX"], color=_TMAX, linewidth=1.1, zorder=4,
            label="max (T2M_MAX)")
    ax.plot(dates, weather["T2M_MIN"], color=_TMIN, linewidth=1.1, zorder=4,
            label="min (T2M_MIN)")

    ax.axhline(_HOT_C, color=_TMAX, linewidth=0.9, linestyle=":", alpha=0.8, zorder=2)
    ax.axhline(_FROST_C, color=_TMIN, linewidth=0.9, linestyle=":", alpha=0.8, zorder=2)
    ax.text(0.995, _HOT_C, f"hot ≥ {_HOT_C:.0f} °C", transform=ax.get_yaxis_transform(),
            fontsize=6.4, color=_TMAX, va="bottom", ha="right",
            bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.8))
    ax.text(0.995, _FROST_C, "frost 0 °C", transform=ax.get_yaxis_transform(),
            fontsize=6.4, color=_TMIN, va="bottom", ha="right",
            bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.8))

    lo = float(weather["T2M_MIN"].min())
    hi = float(weather["T2M_MAX"].max())
    pad = (hi - lo) * 0.10
    ax.set_ylim(lo - pad, hi + pad)
    ax.legend(loc="lower right", fontsize=6.9, frameon=False, ncol=3,
              handlelength=1.6, columnspacing=1.1)

    bbox = dict(boxstyle="round,pad=0.16", fc="white", ec="none", alpha=0.82)
    hottest = weather.loc[weather["T2M_MAX"].idxmax()]
    ax.annotate(f"{hottest['T2M_MAX']:.1f} °C · {hottest['date']:%b %d}",
                xy=(hottest["date"], hottest["T2M_MAX"]), xytext=(-8, 10),
                textcoords="offset points", ha="right", fontsize=6.9, color=_TMAX,
                bbox=bbox, arrowprops=dict(arrowstyle="-", color=_TMAX, lw=0.7))
    coldest = weather.loc[weather["T2M_MIN"].idxmin()]
    ax.annotate(f"{coldest['T2M_MIN']:.1f} °C · {coldest['date']:%b %d}",
                xy=(coldest["date"], coldest["T2M_MIN"]), xytext=(10, -3),
                textcoords="offset points", ha="left", fontsize=6.9, color=_TMIN,
                bbox=bbox, arrowprops=dict(arrowstyle="-", color=_TMIN, lw=0.7))

    last_frost, first_frost = field_events.frost_window(weather)
    for when, tag in ((last_frost, "last frost"), (first_frost, "first frost")):
        if when is None:
            continue
        ax.axvline(when, color=_TMIN, linewidth=0.8, linestyle=(0, (2, 2)), alpha=0.65)
        ax.text(when, 0.985, tag, transform=ax.get_xaxis_transform(), rotation=90,
                fontsize=6.1, color=_TMIN, va="top", ha="right", alpha=0.95)

    hot_days = int((weather["T2M_MAX"] >= _HOT_C).sum())
    _panel_head(ax, 3, "Temperature — daily extremes and mean",
                (f"{hi:.1f} °C max / {lo:.1f} °C min · {hot_days} days ≥ {_HOT_C:.0f} °C")
        .replace("-", "\u2212"))


def _panel_gdd(ax, weather: pd.DataFrame, curve: pd.DataFrame, year: int) -> None:
    _panel_style(ax, "cumulative GDD", "°C·day, base 10 °C")
    ax.fill_between(weather["date"], 0.0, weather["cum_gdd"], color=_GDD, alpha=0.10)
    ax.plot(weather["date"], weather["cum_gdd"], color=_GDD, linewidth=2.0, zorder=3,
            label=f"cumulative GDD (base {_GDD_BASE_C:.0f} °C)")
    total = float(weather["cum_gdd"].iloc[-1])
    ax.set_ylim(0.0, total * 1.12)
    ax.legend(loc="upper left", fontsize=7.2, frameon=False, handlelength=1.8)

    ok = curve.dropna(subset=["ndvi"]).sort_values("date")
    peak = ok.loc[ok["ndvi"].idxmax()] if not ok.empty else None
    if peak is not None and total > 0:
        at_peak = float(weather.loc[weather["date"] <= peak["date"], "cum_gdd"].iloc[-1])
        ax.axhline(at_peak, color=_NDVI, linewidth=0.9, linestyle=":", alpha=0.85,
                   zorder=2)
        ax.text(0.992, at_peak, f"{at_peak:,.0f} °C·day at the NDVI peak "
                               f"({peak['date']:%b %d}) — panels 01↔04",
                transform=ax.get_yaxis_transform(), ha="right", va="bottom",
                fontsize=6.7, color=_NDVI,
                bbox=dict(boxstyle="round,pad=0.16", fc="white", ec="none", alpha=0.85))
        half = total * 0.5
        reached = weather.loc[weather["cum_gdd"] >= half, "date"]
        if not reached.empty:
            ax.plot([reached.iloc[0]], [half], marker="o", markersize=4.5,
                    color="#111827", zorder=5)
            top = float(ax.get_ylim()[1])
            ax.annotate(f"half the season's GDD by {reached.iloc[0]:%b %d}",
                        xy=(reached.iloc[0], half), xycoords="data",
                        xytext=(0.02, (half + 0.13 * top) / top),
                        textcoords="axes fraction", ha="left", va="bottom",
                        fontsize=6.7, color="#111827",
                        bbox=dict(boxstyle="round,pad=0.16", fc="white", ec="none",
                                  alpha=0.82),
                        arrowprops=dict(arrowstyle="-", color="#111827", lw=0.7))

    _panel_head(ax, 4, "Cumulative GDD — growing degree days, base 10 °C",
                f"{total:,.0f} °C·day by Dec 31")


# ------------------------------------------------------------ drought panel
def _panel_spi(ax, spi_year: pd.DataFrame, peak: pd.Series | None,
               reference_span: str = "") -> None:
    """Drought context: SPI-3 bars against the short-record reference."""
    _panel_style(ax, "SPI-3", "σ")
    ok = spi_year.dropna(subset=["spi"]) if not spi_year.empty else spi_year
    if ok.empty:
        ax.set_ylim(-2.5, 2.5)
        ax.axhline(0.0, color="#374151", linewidth=0.9)
        ax.text(0.5, 0.5, "needs a multi-year weather record for the reference period",
                transform=ax.transAxes, ha="center", va="center", fontsize=7.4,
                color=_MUTED)
        _panel_head(ax, 5, "Drought context — SPI-3 (3-month standardized index)",
                    "needs at least 3 years of weather for a reference period")
        return

    bound = max(2.5, float(ok["spi"].abs().max()) * 1.15)
    ax.set_ylim(-bound, bound)
    ax.axhline(0.0, color="#374151", linewidth=0.9, zorder=3)
    for level in (-2.0, -1.0, 1.0, 2.0):
        if abs(level) < bound:
            ax.axhline(level, color=_GRID, linewidth=0.8, linestyle=":", zorder=1)

    for row in ok.itertuples(index=False):
        if row.spi <= -1.0:
            color = _SPI_DRY
        elif row.spi >= 1.0:
            color = _SPI_WET
        else:
            color = _SPI_NEUTRAL
        ax.bar(row.date, row.spi, width=24, color=color, alpha=0.85, zorder=2)

    # Fixed legend: a year with no dry month must still show what orange means.
    classes = [
        (_SPI_DRY, "dry (≤ −1)"),
        (_SPI_NEUTRAL, "near normal (−1 to +1)"),
        (_SPI_WET, "wet (≥ +1)"),
    ]
    ax.legend([plt.Rectangle((0, 0), 1, 1, color=c) for c, _ in classes],
              [label for _, label in classes], loc="lower left", ncol=3,
              fontsize=6.9, frameon=False, handlelength=1.0, columnspacing=1.0,
              handletextpad=0.4, borderaxespad=0.15)

    driest = ok.loc[ok["spi"].idxmin()]
    span = f" ({reference_span})" if reference_span else ""
    signed = f"{driest['spi']:+.2f}".replace("-", "\u2212")
    detail = (f"{int(ok['reference_n'].max())}-yr reference{span} · "
              f"driest {driest['date']:%b} {signed}")
    if peak is not None:
        at_peak = ok[ok["date"].dt.month == peak["date"].month]
        if not at_peak.empty:
            detail += f" · {float(at_peak['spi'].iloc[0]):+.2f} at NDVI peak"
    _panel_head(ax, 5, "Drought context — SPI-3 (3-month index)", detail)


# ------------------------------------------------------- alignment + events
def _alignment_notes(curve: pd.DataFrame, weather: pd.DataFrame) -> list[tuple[str, str]]:
    """Short cross-panel sentences, each built from the plotted numbers only."""
    ok = curve.dropna(subset=["ndvi"]).sort_values("date").reset_index(drop=True)
    if len(ok) < 2 or weather.empty:
        return []
    steps = ok["ndvi"].diff()
    i = int(steps.idxmax())
    prev, cur = ok.iloc[i - 1], ok.iloc[i]
    between = weather[(weather["date"] > prev["date"]) & (weather["date"] <= cur["date"])]
    rain = float(between["PRECTOTCORR"].fillna(0.0).sum())
    days = max(1, (cur["date"] - prev["date"]).days)
    total_gdd = float(weather["cum_gdd"].iloc[-1])
    at_peak = float(weather.loc[weather["date"] <= cur["date"], "cum_gdd"].iloc[-1])

    notes = [
        ("01↔02",
         f"NDVI went {prev['ndvi']:.2f}→{cur['ndvi']:.2f} between {prev['date']:%b %d} and "
         f"{cur['date']:%b %d}, while {rain:,.0f} mm of rain fell in the same {days} days."),
    ]
    if total_gdd > 0:
        notes.append(
            ("01↔04",
             f"The NDVI peak of {cur['ndvi']:.2f} landed at {at_peak:,.0f} °C·day, "
             f"{at_peak / total_gdd * 100:.0f}% of the season's {total_gdd:,.0f} °C·day."))

    # Prefer the rapid-decline scene (the event the caption band reports) over the
    # seasonal minimum, so the note and panel 03 describe the same window.
    steps_after = field_events.ndvi_steps(curve, limit_rises=0, limit_dips=1)
    dip_date = steps_after[0].start if steps_after else None
    after = ok[ok["date"] > cur["date"]]
    if dip_date is None and not after.empty:
        dip_date = after["date"].iloc[-1]
    if dip_date is not None:
        dip_value = float(ok.loc[ok["date"] == dip_date, "ndvi"].iloc[0])
        window = weather[(weather["date"] > cur["date"]) & (weather["date"] <= dip_date)]
        hot = int((window["T2M_MAX"] >= _HOT_C).sum())
        wet = float(window["PRECTOTCORR"].fillna(0.0).sum())
        notes.append(
            ("01↔03",
             f"NDVI fell to {dip_value:.2f} by {dip_date:%b %d}; that window held "
             f"{hot} days ≥ {_HOT_C:.0f} °C and {wet:,.0f} mm of rain."))
    return notes


def _draw_timeline(ax, events: list, year: int) -> None:
    """Numbered event badges on the same date axis, above panel 01."""
    _month_axis(ax, year, show_labels=False, grid=False)
    ax.set_ylim(0.0, 1.0)
    ax.set_yticks([])
    ax.tick_params(axis="x", bottom=False)
    for side in ("top", "left", "right", "bottom"):
        ax.spines[side].set_visible(False)
    lanes: list[pd.Timestamp | None] = [None, None]
    for number, event in enumerate(events, start=1):
        lane = 1 if (lanes[0] is not None
                     and (event.start - lanes[0]).days < 16) else 0
        lanes[lane] = event.start
        y = 0.70 if lane == 0 else 0.24
        color = _EVENT_COLORS.get(event.kind, _GREY)
        ax.plot([event.start], [y], marker="o", markersize=13, color=color,
                markeredgecolor="white", markeredgewidth=1.0, zorder=5, clip_on=False)
        ax.text(event.start, y, str(number), ha="center", va="center",
                fontsize=6.4, fontweight="bold", color="white", zorder=6)
    ax.set_title("Event timeline — each numbered guide runs down through every panel",
                 fontsize=8.2, loc="left", color="#111827", pad=3)


_EVENT_COLORS = {
    "rain": _PRECIP,
    "heat": _TMAX,
    "cool": _MUTED,
    "ndvi-rise": "#15803d",
    "ndvi-dip": "#7c3aed",
}


def _shared_guides(panels: list, events: list) -> None:
    """One dashed guide per event through every panel, coloured by event kind."""
    for event in events:
        color = _EVENT_COLORS.get(event.kind, _GREY)
        for ax in panels:
            ax.axvline(event.start, color=color, linestyle="--", linewidth=0.8,
                       alpha=0.55, zorder=1.5)
    for event in events:
        if event.end > event.start:
            panels[2].axvspan(event.start, event.end, color=_EVENT_COLORS.get(event.kind, _GREY),
                              alpha=0.10, zorder=0.6)


def _draw_side(ax, crop: str, purity: float, meta: dict, weather: pd.DataFrame,
               curve: pd.DataFrame, area_acres: float) -> None:
    """Headline numbers, a panel key, and cross-panel notes beside the map."""
    ax.set_axis_off()
    ax.text(0.0, 1.0, "YEAR AT A GLANCE", transform=ax.transAxes, va="top",
            fontsize=9.0, fontweight="bold", color="#111827")

    cols = weather["PRECTOTCORR"].fillna(0.0)
    last_frost, first_frost = field_events.frost_window(weather)
    frost = ("—" if last_frost is None or first_frost is None
             else f"{last_frost:%b %d} – {first_frost:%b %d}")
    rows = [
        ("Crop", f"{crop} · CDL {purity:.1f}% of field pixels"),
        ("Field", f"{area_acres:.1f} ac · {meta['scene_count']} Sentinel-2 scenes"),
        ("Coverage", f"{meta['coverage_status']} · missing months: "
                     f"{', '.join(calendar.month_abbr[int(m)] for m in meta['missing_months']) or 'none'}"),
        ("Rain", f"{cols.sum():,.0f} mm · max {cols.max():.0f} mm/day "
                 f"· {int((cols >= 10).sum())} days ≥ 10 mm"),
        ("Temp", f"{weather['T2M_MAX'].max():.1f} °C max / {weather['T2M_MIN'].min():.1f} °C min "
                 f"· frost {frost}"),
        ("GDD", f"{weather['cum_gdd'].iloc[-1]:,.0f} °C·day base {_GDD_BASE_C:.0f} °C"),
    ]
    y = 0.945
    for label, value in rows:
        ax.text(0.0, y, label, transform=ax.transAxes, va="top", fontsize=7.4,
                color=_MUTED, fontweight="bold")
        ax.text(0.155, y, textwrap.fill(value, 46), transform=ax.transAxes, va="top",
                fontsize=7.6, color="#111827", linespacing=1.35)
        y -= 0.046 + 0.030 * textwrap.fill(value, 46).count("\n")

    y -= 0.040
    ax.text(0.0, y, "PANEL KEY", transform=ax.transAxes, va="top",
            fontsize=9.0, fontweight="bold", color="#111827")
    y -= 0.046
    key = [
        ("01 NDVI", "canopy greenness inside the boundary, 0–1", _NDVI),
        ("02 Precipitation", "daily bars, cumulative total line", _PRECIP),
        ("03 Temperature", "max/min band, hot and frost guides", _TMAX),
        ("04 Cumulative GDD", "heat above the 10 °C base", _GDD),
        ("05 Drought context", "SPI-3 vs the 2021–2025 reference", _SPI_DRY),
    ]
    for label, what, color in key:
        line = f"{label} — {what}"
        wrapped = textwrap.fill(line, 52)
        ax.text(0.0, y, wrapped, transform=ax.transAxes, va="top", fontsize=7.4,
                color=color, linespacing=1.35)
        y -= 0.030 + 0.028 * wrapped.count("\n")

    y -= 0.040
    ax.text(0.0, y, "READING ACROSS PANELS", transform=ax.transAxes, va="top",
            fontsize=9.0, fontweight="bold", color="#111827")
    y -= 0.050
    for tag, note in _alignment_notes(curve, weather):
        wrapped = textwrap.fill(note, 52)
        ax.text(0.0, y, tag, transform=ax.transAxes, va="top", fontsize=7.4,
                fontweight="bold", color="#111827")
        ax.text(0.115, y, wrapped, transform=ax.transAxes, va="top",
                fontsize=7.5, color="#111827", linespacing=1.4)
        y -= 0.034 + 0.031 * wrapped.count("\n")


def draw_dashboard(field_slug: str, year: int, crop: str, purity: float,
                   meta: dict, curve: pd.DataFrame, weather: pd.DataFrame,
                   boundary: gpd.GeoDataFrame, spi_frame: pd.DataFrame,
                   out_png: Path) -> None:
    events = field_events.build_events(weather, curve)
    events = sorted(events, key=lambda e: (e.start, e.kind))
    spi_year = drought.spi_for_year(spi_frame, year)

    caption_rows = max(1, len(events))
    fig_h_in = 12.7
    cap_h = (0.34 + 0.205 * caption_rows) / fig_h_in
    cap_bottom = 0.030
    main_bottom = cap_bottom + cap_h + 0.020
    main_top = 0.884

    fig = plt.figure(figsize=(13.6, fig_h_in), dpi=150)

    # Left column: the map box is sized to the footprint's aspect so the field
    # fills it instead of floating inside a square slot.
    frame = _map_frame(boundary)
    m_left, m_right, m_bottom, m_top = _map_extent(frame)
    aspect = (m_right - m_left) / max(1e-9, (m_top - m_bottom))
    col_x, col_w = 0.052, 0.286
    map_h = min(0.24, (col_w * 13.6) / aspect / fig_h_in)
    ax_map = fig.add_axes([col_x, main_top - map_h, col_w, map_h])
    side_bottom = main_bottom
    side_top = main_top - map_h - 0.052
    ax_side = fig.add_axes([col_x, side_bottom, col_w, side_top - side_bottom])

    right = GridSpec(6, 1, figure=fig, height_ratios=[0.22, 1, 1, 1, 1, 0.62],
                     hspace=0.32, left=col_x + col_w + 0.030, right=0.966,
                     top=main_top, bottom=main_bottom)
    ax_ruler = fig.add_subplot(right[0])
    ax_ndvi = fig.add_subplot(right[1])
    ax_precip = fig.add_subplot(right[2], sharex=ax_ndvi)
    ax_temp = fig.add_subplot(right[3], sharex=ax_ndvi)
    ax_gdd = fig.add_subplot(right[4], sharex=ax_ndvi)
    ax_spi = fig.add_subplot(right[5], sharex=ax_ndvi)
    panels = [ax_ndvi, ax_precip, ax_temp, ax_gdd, ax_spi]

    missing = ", ".join(calendar.month_abbr[int(m)] for m in meta["missing_months"]
                        if 1 <= int(m) <= 12) or "none"
    area_acres = _field_acres(boundary)
    last_frost, first_frost = field_events.frost_window(weather)
    frost_note = ""
    if last_frost is not None and first_frost is not None:
        frost_note = (f"   ·   frost window: {last_frost:%b %d} – {first_frost:%b %d}"
                      f" (T$_{{min}}$ ≤ 0 °C)")

    fig.suptitle(f"{field_slug} — {year} {crop}",
                 fontsize=16, fontweight="bold", x=0.052, ha="left", y=0.972)
    fig.text(0.052, 0.941,
             "Four panels share one date axis: scan any date vertically to compare canopy, "
             "rainfall, temperature, and heat accumulation. Panel 05 adds drought context.",
             fontsize=9.4, color="#374151")
    fig.text(0.052, 0.917,
             f"CDL crop: {crop} ({purity:.1f}% of field pixels)"
             f"   ·   field area: {area_acres:.1f} ac"
             f"   ·   Sentinel-2 scenes: {meta['scene_count']}"
             f"   ·   coverage: {meta['coverage_status']} (missing months: {missing})"
             f"   ·   weather: {len(weather)} daily NASA POWER records{frost_note}",
             fontsize=8.1, color=_MUTED)

    _draw_map(ax_map, frame, f"{field_slug} — field boundary")
    _draw_side(ax_side, crop, purity, meta, weather, curve, area_acres)

    _month_axis(ax_ruler, year, show_labels=False)
    _draw_timeline(ax_ruler, events, year)
    for ax in panels:
        _month_axis(ax, year, show_labels=False)

    _panel_ndvi(ax_ndvi, curve, crop, year, meta)
    _panel_precip(ax_precip, weather, year)
    _panel_temperature(ax_temp, weather, year)
    _panel_gdd(ax_gdd, weather, curve, year)
    ref_years = sorted(spi_frame["date"].dt.year.unique()) if not spi_frame.empty else []
    ref_span = f"{ref_years[0]}–{ref_years[-1]}" if len(ref_years) > 1 else ""
    _panel_spi(ax_spi, spi_year,
               curve.dropna(subset=["ndvi"]).loc[curve["ndvi"].idxmax()]
               if curve["ndvi"].notna().any() else None, ref_span)
    _shared_guides(panels, events)

    # The shared x label belongs under the last panel, and the year lives there
    # too so no panel has to repeat it.
    ax_spi.set_xlabel(f"date — {year} · one axis shared by panels 01–05",
                      fontsize=8, color="#111827")
    ax_spi.tick_params(axis="x", labelbottom=True)

    # ---- caption band (numbers match the timeline above)
    ax_cap = fig.add_axes([0.052, cap_bottom, 0.914, cap_h])
    ax_cap.set_axis_off()
    ax_cap.text(0.0, 1.0, "What changed — numbered callouts", transform=ax_cap.transAxes,
                fontsize=9.2, fontweight="bold", color="#111827", va="top")
    if not events:
        ax_cap.text(0.0, 0.68, "No event cleared the documented thresholds this year.",
                    transform=ax_cap.transAxes, fontsize=7.8, color=_MUTED, va="top")
    step = 0.86 / max(1, len(events))
    for number, event in enumerate(events, start=1):
        color = _EVENT_COLORS.get(event.kind, _GREY)
        panel_no, panel_name = _PANEL_FOR_KIND.get(event.kind, (0, "panels"))
        y = 0.82 - (number - 1) * step
        ax_cap.text(0.0, y, f"{number:02d}", transform=ax_cap.transAxes,
                    fontsize=7.9, fontweight="bold", color=color, va="top")
        ax_cap.text(0.026, y, event.text, transform=ax_cap.transAxes,
                    fontsize=7.9, color="#111827", va="top")
        ax_cap.text(0.70, y, f"panel {panel_no:02d} · {panel_name}",
                    transform=ax_cap.transAxes, fontsize=7.4, color=color, va="top")

    footer = (
        "Sources: field boundary (pipeline runtime) · Sentinel-2 L2A NDVI masked to the "
        "boundary · NASA POWER daily weather · USDA CDL crop table. GDD = "
        "max((T2M_MAX+T2M_MIN)/2 − 10, 0) accumulated. NDVI points are scene dates, never "
        "interpolated. SPI-3 is a gamma fit per calendar month on the 5-year record — the "
        "field's weather record is the reference period, so this is short-record context, "
        "not an official drought statistic. Event rules, thresholds, and the JSON schema: "
        "field-year-dashboard/GUIDE.md."
    )
    # Wrapped on purpose: a single overflowing line makes bbox_inches="tight" widen the
    # canvas past the figure and leaves a blank band on the right.
    fig.text(0.052, 0.006, textwrap.fill(footer, 168), fontsize=6.4, color=_MUTED,
             va="bottom", linespacing=1.4)
    fig.savefig(out_png, bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------- summary JSON
def _iso(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return pd.Timestamp(value).strftime("%Y-%m-%d")


def _num(value, digits: int = 1) -> float | None:
    if value is None:
        return None
    value = float(value)
    return round(value, digits) if np.isfinite(value) else None


def build_summary(field_slug: str, year: int, crop: str, purity: float,
                  meta: dict, curve: pd.DataFrame, weather: pd.DataFrame,
                  boundary: gpd.GeoDataFrame, spi_frame: pd.DataFrame,
                  grower_slug: str, farm_slug: str) -> dict:
    """Everything the figure shows, in a small machine-readable record."""
    events = sorted(field_events.build_events(weather, curve),
                    key=lambda e: (e.start, e.kind))
    precip = weather["PRECTOTCORR"].fillna(0.0)
    ndvi = curve.dropna(subset=["ndvi"]).sort_values("date")
    last_frost, first_frost = field_events.frost_window(weather)
    spi_year = drought.spi_for_year(spi_frame, year)
    spi_ok = spi_year.dropna(subset=["spi"]) if not spi_year.empty else spi_year
    ref_years = sorted(spi_frame["date"].dt.year.unique()) if not spi_frame.empty else []
    ref_span = (f"{ref_years[0]}–{ref_years[-1]}" if len(ref_years) > 1
                else (str(ref_years[0]) if ref_years else None))

    event_rows = []
    for number, event in enumerate(events, start=1):
        panel_no, panel_name = _PANEL_FOR_KIND.get(event.kind, (0, "panels"))
        event_rows.append({
            "id": number,
            "kind": event.kind,
            "start": _iso(event.start),
            "end": _iso(event.end),
            "metric": event.metric,
            "value": _num(event.value, 3),
            "unit": event.unit,
            "panel": f"{panel_no:02d} · {panel_name}" if panel_no else None,
            "text": event.text,
        })

    spi_rows = []
    for row in spi_ok.itertuples(index=False):
        spi_rows.append({
            "window_end": _iso(row.date),
            "total_mm": _num(row.total_mm, 1),
            "spi": _num(row.spi, 2),
            "class": drought.classify(row.spi),
            "reference_n": int(row.reference_n),
        })

    return {
        "schema_version": 1,
        "generated_by": "generate_field_year_dashboard.py",
        "field": {
            "slug": field_slug,
            "grower_slug": grower_slug,
            "farm_slug": farm_slug,
            "area_acres": _num(_field_acres(boundary), 1),
        },
        "year": int(year),
        "crop": {
            "name": crop,
            "cdl_pixel_share_pct": _num(purity, 1),
            "source": "USDA CDL farm-derived table",
        },
        "coverage": {
            "sentinel_scenes": int(meta.get("scene_count", len(curve))),
            "coverage_status": meta.get("coverage_status"),
            "missing_months": [calendar.month_abbr[int(m)]
                               for m in meta.get("missing_months") or []],
            "weather_days": int(len(weather)),
            "weather_source": "NASA POWER daily, sampled at the field centroid",
        },
        "metrics": {
            "precip_total_mm": _num(precip.sum(), 1),
            "precip_max_day_mm": _num(precip.max() if len(precip) else None, 1),
            "days_ge_10mm": int((precip >= 10).sum()),
            "tmax_c": _num(weather["T2M_MAX"].max(), 1),
            "tmin_c": _num(weather["T2M_MIN"].min(), 1),
            "days_ge_32c": int((weather["T2M_MAX"] >= _HOT_C).sum()),
            "gdd_total_base10c": _num(weather["cum_gdd"].iloc[-1], 1),
            "frost": {
                "last_spring": _iso(last_frost),
                "first_autumn": _iso(first_frost),
            },
        },
        "ndvi": {
            "scene_count": int(len(ndvi)),
            "peak": {
                "date": _iso(ndvi.loc[ndvi["ndvi"].idxmax(), "date"]) if not ndvi.empty else None,
                "value": _num(ndvi["ndvi"].max() if not ndvi.empty else None, 3),
            },
            "last": {
                "date": _iso(ndvi.iloc[-1]["date"]) if not ndvi.empty else None,
                "value": _num(ndvi.iloc[-1]["ndvi"] if not ndvi.empty else None, 3),
            },
        },
        "drought": {
            "index": "SPI-3",
            "window_months": int(drought.SPI_WINDOW_MONTHS),
            "reference_years": len(ref_years),
            "reference_span": ref_span,
            "reference_samples_per_month": int(spi_frame["reference_n"].max())
            if not spi_frame.empty else 0,
            "note": "Short-record SPI: gamma fit per calendar month on the field's own "
                    "weather record. Context inside the record, not an official "
                    "drought statistic.",
            "monthly": spi_rows,
        },
        "events": event_rows,
        "limitations": [
            "NDVI exists only at Sentinel-2 scene dates and is never interpolated.",
            "Weather is gridded NASA POWER at the field centroid, not an on-farm station.",
            "CDL assigns one annual class per pixel; a mixed field is reported by "
            "dominant share.",
            "SPI-3 here uses a short reference period (see drought.reference_years).",
        ],
    }


def write_summary(summary: dict, out_json: Path) -> None:
    out_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")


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
             fontsize=6.8, color=_MUTED)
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

    spi_frame = drought.spi(drought.monthly_totals(read_weather(field_dir)),
                            window=drought.SPI_WINDOW_MONTHS)

    single = args.out_dir / f"{args.field_slug}_{args.year}_dashboard.png"
    draw_dashboard(args.field_slug, args.year, crop, purity, meta, curve,
                   weather, boundary, spi_frame, single)
    print(f"wrote {single}")

    summary = build_summary(args.field_slug, args.year, crop, purity, meta, curve,
                            weather, boundary, spi_frame, args.grower_slug,
                            args.farm_slug)
    summary_path = args.out_dir / f"{args.field_slug}_{args.year}_summary.json"
    write_summary(summary, summary_path)
    print(f"wrote {summary_path}")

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
