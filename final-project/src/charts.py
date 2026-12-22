"""Plotly figure builders for the Row Crop Intelligence dashboard."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

INK = "#1c2a22"
MUTED = "#5d6b62"
GREEN_DEEP = "#173526"
GREEN = "#2f6b4a"
GOLD = "#c18a37"
CLAY = "#8b5e3c"
RED = "#a84235"
BLUE = "#3e6f86"
PAPER = "rgba(0,0,0,0)"

CROP_COLORS = {
    "Corn": "#d6a23d",
    "Soybeans": "#4f8b5d",
    "Grass/Pasture": "#8b9d77",
    "Winter Wheat": "#b77e55",
    "Alfalfa": "#6d8f9b",
    "Forest": "#4d6554",
}
DRAINAGE_COLORS = {
    "Well drained": "#2f6b4a",
    "Moderately well drained": "#6a9b77",
    "Somewhat poorly drained": "#c18a37",
    "Poorly drained": "#a84235",
    "Somewhat excessively drained": "#6d8f9b",
}
FONT_FAMILY = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"


def _base(fig, height=520, margin=None):
    fig.update_layout(
        height=height,
        paper_bgcolor=PAPER,
        plot_bgcolor=PAPER,
        font=dict(family=FONT_FAMILY, color=INK, size=12),
        margin=margin or dict(l=58, r=28, t=78, b=54),
        hoverlabel=dict(bgcolor="#fffdf8", bordercolor="#cfc9ba", font=dict(family=FONT_FAMILY, size=12, color=INK)),
        legend=dict(bgcolor="rgba(255,253,248,0.9)", bordercolor="#ddd8cb", borderwidth=1),
    )
    return fig


def _title(fig, title, subtitle=None):
    text = f"<b>{title}</b>"
    if subtitle:
        text += f"<br><span style='font-size:12px;color:{MUTED}'>{subtitle}</span>"
    fig.update_layout(title=dict(text=text, x=0.01, xanchor="left", y=0.97, yanchor="top",
                                 font=dict(size=17, color=GREEN_DEEP)))
    return fig


def _grid(fig, x=True, y=True, row=None, col=None):
    kw = dict(gridcolor="#e6e0d3", zerolinecolor="#d2ccbd", linecolor="#d2ccbd")
    if row is None:
        fig.update_xaxes(showgrid=x, **kw)
        fig.update_yaxes(showgrid=y, **kw)
    else:
        fig.update_xaxes(showgrid=x, row=row, col=col, **kw)
        fig.update_yaxes(showgrid=y, row=row, col=col, **kw)
    return fig


def build_field_ranking(fields: pd.DataFrame) -> go.Figure:
    df = fields.sort_values("soil_health_score", ascending=True).copy()
    colors = [CROP_COLORS.get(c, "#9aa79d") for c in df["crop_2026"]]
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=df["soil_health_score"],
        y=df["field_id"],
        orientation="h",
        marker=dict(color=colors, line=dict(color="rgba(23,53,38,0.18)", width=0.6)),
        text=[f"{v:.0f}" for v in df["soil_health_score"]],
        textposition="outside",
        textfont=dict(size=10, color="#33443a"),
        cliponaxis=False,
        showlegend=False,
        customdata=np.stack([
            df["crop_2026"], df["drainage_class"], df["area_acres"],
            df["soil_health_score"], df["crop_stress_indicator"],
            df["environmental_stress_index"], df["om_pct"], df["ph"],
        ], axis=-1),
        hovertemplate=(
            "<b>%{y}</b><br>"
            "Soil health score: %{customdata[3]:.1f}/100<br>"
            "Crop stress indicator: %{customdata[4]:.1f}/100<br>"
            "Environmental stress: %{customdata[5]:.1f}/100<br>"
            "2026 crop: %{customdata[0]} · %{customdata[2]:.1f} ac<br>"
            "Drainage: %{customdata[1]}<br>"
            "Topsoil OM: %{customdata[6]:.2f}% · pH %{customdata[7]:.2f}<extra></extra>"
        ),
    ))
    fig.add_trace(go.Scatter(
        x=df["crop_stress_indicator"],
        y=df["field_id"],
        mode="markers",
        name="Crop Stress Indicator (higher = worse)",
        marker=dict(symbol="diamond", size=9, color="#6f2a24",
                    line=dict(color="#fffdf8", width=1.1)),
        hovertemplate="<b>%{y}</b><br>Crop stress: %{x:.1f}/100<extra></extra>",
    ))
    # Categorical legend dummies for crops present.
    for crop in [c for c in CROP_COLORS if c in set(df["crop_2026"])]:
        fig.add_trace(go.Scatter(
            x=[None], y=[None], mode="markers",
            marker=dict(symbol="square", size=11, color=CROP_COLORS[crop]),
            name=f"2026 {crop}", showlegend=True, hoverinfo="skip",
        ))
    avg = float(fields["soil_health_score"].mean())
    fig.add_vline(x=avg, line=dict(color=GREEN_DEEP, width=1.3, dash="dot"))
    fig.add_annotation(x=avg, y=len(df) - 0.5, text=f"Farm avg {avg:.1f}",
                       showarrow=False, xanchor="left", yanchor="bottom",
                       font=dict(size=10.5, color=GREEN_DEEP),
                       bgcolor="rgba(255,253,248,0.8)")
    _title(fig, "Field Ranking Comparisons — Soil Health Score with Crop Stress Overlay",
           "All 40 fields sorted best→worst by soil health · bars = soil health score (0–100, higher better) · diamonds = crop stress (0–100, higher worse)")
    fig.update_xaxes(title="Score (0–100)", range=[0, 104], showgrid=True, gridcolor="#e6e0d3")
    fig.update_yaxes(title="", tickfont=dict(size=10.5), showgrid=False)
    _base(fig, height=980, margin=dict(l=132, r=34, t=92, b=52))
    fig.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.005, xanchor="left", x=0,
                                  bgcolor=rgba_legend(), font=dict(size=10.5)))
    return fig


def rgba_legend():
    return "rgba(255,253,248,0.92)"


def build_ph_distribution(fields: pd.DataFrame) -> go.Figure:
    """Topsoil pH distribution across all fields, with the 6.0–6.8 target band."""
    df = fields[["field_id", "ph", "crop_2026", "area_acres"]].dropna(subset=["ph"]).copy()
    edges = np.round(np.arange(5.0, 6.81, 0.2), 2)
    counts, _ = np.histogram(df["ph"], bins=edges)
    labels = pd.cut(df["ph"], bins=edges, right=False)
    centers = (edges[:-1] + edges[1:]) / 2
    grouped = (
        df.assign(_bin=labels)
        .groupby("_bin", observed=False)["field_id"]
        .apply(lambda s: ", ".join(sorted(s.dropna().astype(str))))
    )
    bar_colors = []
    custom = []
    text = []
    for low, high, count in zip(edges[:-1], edges[1:], counts):
        mid = (low + high) / 2
        if mid < 5.5:
            color = RED
        elif mid < 6.0:
            color = GOLD
        elif mid <= 6.8:
            color = GREEN
        else:
            color = BLUE
        bar_colors.append(color)
        interval = pd.Interval(low, high, closed="left")
        ids = grouped.get(interval, "")
        if not isinstance(ids, str) or not ids:
            ids = "No fields in this bin"
        custom.append([f"{low:.1f}–{high:.1f}", f"{int(count)} field{'s' if int(count) != 1 else ''}", ids])
        text.append(str(int(count)) if int(count) else "")

    fig = go.Figure(go.Bar(
        x=centers,
        y=counts,
        width=0.18,
        marker=dict(color=bar_colors, line=dict(color="rgba(23,53,38,0.18)", width=0.7)),
        text=text,
        textposition="outside",
        cliponaxis=False,
        customdata=np.array(custom, dtype=object),
        hovertemplate="<b>pH %{customdata[0]}</b><br>%{customdata[1]}<br>%{customdata[2]}<extra></extra>",
        showlegend=False,
    ))
    fig.add_vrect(x0=6.0, x1=6.8, fillcolor=GREEN, opacity=0.08, line_width=0, layer="below")
    median = float(df["ph"].median())
    fig.add_vline(x=median, line=dict(color=GREEN_DEEP, width=1.6, dash="dot"))
    ymax = max(int(counts.max()) + 2, 4)
    fig.add_annotation(
        x=6.0, y=ymax * 0.96, text=f"Target pH band 6.0–6.8 · median {median:.2f}",
        showarrow=False, xanchor="left", yanchor="top",
        font=dict(size=10.5, color=GREEN_DEEP), bgcolor="rgba(255,253,248,0.85)",
    )
    _title(
        fig,
        "Soil pH Distribution — 40 Fields",
        "Topsoil pH (SSURGO, 0–30 cm) · shaded band = 6.0–6.8 target range for most row crops · hover a bar to see the fields in that range",
    )
    fig.update_xaxes(title="Topsoil pH", range=[4.9, 6.9], tickvals=[5.0, 5.5, 6.0, 6.5, 6.8], gridcolor="#e6e0d3")
    fig.update_yaxes(title="Number of fields", range=[0, ymax], dtick=1, gridcolor="#e6e0d3", zerolinecolor="#d2ccbd")
    _base(fig, height=470, margin=dict(l=58, r=24, t=88, b=54))
    return fig


def build_overview_matrix(fields: pd.DataFrame) -> go.Figure:
    df = fields.copy()
    fig = go.Figure()
    for crop, group in df.groupby("crop_2026"):
        fig.add_trace(go.Scatter(
            x=group["soil_health_score"],
            y=group["crop_stress_indicator"],
            mode="markers",
            name=f"2026 {crop}",
            marker=dict(
                size=np.sqrt(group["area_acres"].clip(lower=1)) * 2.3 + 5,
                color=CROP_COLORS.get(crop, "#9aa79d"),
                opacity=0.86,
                line=dict(color="#fffdf8", width=1.4),
            ),
            customdata=np.stack([
                group["field_id"], group["area_acres"], group["environmental_stress_index"],
                group["rotation_risk"], group["drainage_class"], group["crop_stress_indicator"],
                group["soil_health_score"],
            ], axis=-1),
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>"
                "Soil health: %{customdata[6]:.1f}/100<br>"
                "Crop stress: %{customdata[5]:.1f}/100<br>"
                "Environmental stress: %{customdata[2]:.1f}/100<br>"
                "Rotation risk: %{customdata[3]:.0f}/100<br>"
                "%{customdata[1]:.1f} ac · %{customdata[4]}<extra></extra>"
            ),
        ))
    # Label the highest-stress and highest-health fields.
    labelled = pd.concat([
        df.nlargest(8, "crop_stress_indicator"),
        df.nlargest(4, "soil_health_score"),
    ]).drop_duplicates("field_id")
    fig.add_trace(go.Scatter(
        x=labelled["soil_health_score"],
        y=labelled["crop_stress_indicator"],
        mode="text",
        text=labelled["field_id"],
        textposition="top center",
        textfont=dict(size=9.5, color=GREEN_DEEP),
        showlegend=False,
        hoverinfo="skip",
    ))
    xavg = float(df["soil_health_score"].mean())
    yavg = float(df["crop_stress_indicator"].mean())
    fig.add_vline(x=xavg, line=dict(color="#9a978c", width=1, dash="dash"))
    fig.add_hline(y=yavg, line=dict(color="#9a978c", width=1, dash="dash"))
    fig.add_annotation(x=df["soil_health_score"].min(), y=df["crop_stress_indicator"].max(),
                       text="Lower soil health · higher stress — priority", showarrow=False,
                       xanchor="left", yanchor="top", font=dict(size=10, color=RED))
    fig.add_annotation(x=df["soil_health_score"].max(), y=df["crop_stress_indicator"].min(),
                       text="Higher soil health · lower stress — healthy core", showarrow=False,
                       xanchor="right", yanchor="bottom", font=dict(size=10, color=GREEN))
    _title(fig, "Health–Stress Matrix: Where to Act First",
           "Bubble size = acres · dashed lines = farm averages · top-right-ish priority fields have weaker soils and higher crop stress")
    fig.update_xaxes(title="Soil Health Score (0–100, higher better)", showgrid=True, gridcolor="#e6e0d3",
                     zeroline=False, range=[45, 90])
    fig.update_yaxes(title="Crop Stress Indicator (0–100, higher worse)", showgrid=True, gridcolor="#e6e0d3",
                     zeroline=False, range=[24, 70])
    _base(fig, height=560, margin=dict(l=64, r=26, t=82, b=54))
    fig.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.005, xanchor="left", x=0,
                                  bgcolor=rgba_legend(), font=dict(size=10.5)))
    return fig


def _geojson_outline_traces(geojson: dict) -> list[go.Scattermap]:
    lons, lats = [], []

    def add_ring(ring):
        for lon, lat in ring:
            lons.append(lon)
            lats.append(lat)
        lons.append(None)
        lats.append(None)

    for feat in geojson.get("features", []):
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates") or []
        if gtype == "Polygon":
            for ring in coords:
                add_ring(ring)
        elif gtype == "MultiPolygon":
            for poly in coords:
                for ring in poly:
                    add_ring(ring)
    traces = [go.Scattermap(
        lon=lons, lat=lats, mode="lines",
        line=dict(width=1.15, color="#1d3326"),
        opacity=0.72, hoverinfo="skip", showlegend=False,
    )]
    return traces


def build_choropleth_map(
    fields: pd.DataFrame,
    geojson: dict,
    value_col: str,
    title: str,
    subtitle: str,
    colorscale,
    zmin: float,
    zmax: float,
    colorbar_title: str,
    extra_cols: list[tuple[str, str]],
    hover_fields: dict[str, str],
) -> go.Figure:
    df = fields.copy()
    custom = []
    for _, row in df.iterrows():
        vals = []
        for col, _ in extra_cols:
            val = row[col]
            if pd.isna(val):
                vals.append("n/a")
            elif isinstance(val, (float, np.floating)):
                vals.append(f"{val:.1f}")
            elif isinstance(val, (int, np.integer)):
                vals.append(str(val))
            else:
                vals.append(str(val))
        custom.append(vals)
    custom = np.array(custom, dtype=object)
    hover_lines = "<b>%{location}</b><br>" + hover_fields["value"].replace("{z}", "%{z:.1f}")
    for i, (_, lbl) in enumerate(extra_cols):
        hover_lines += f"<br>{lbl}: %{{customdata[{i}]}}"
    hover_lines += "<extra></extra>"
    fig = go.Figure()
    fig.add_trace(go.Choroplethmap(
        geojson=geojson,
        featureidkey="properties.field_id",
        locations=df["field_id"],
        z=df[value_col],
        colorscale=colorscale,
        zmin=zmin,
        zmax=zmax,
        marker=dict(opacity=0.88, line=dict(width=0)),
        colorbar=dict(title=dict(text=colorbar_title, side="right"), thickness=15, len=0.72,
                      tickfont=dict(size=11), title_font=dict(size=12)),
        customdata=custom,
        hovertemplate=hover_lines,
        showlegend=False,
    ))
    for trace in _geojson_outline_traces(geojson):
        fig.add_trace(trace)
    # Fit the 40-field footprints from geometry bounds.
    all_lon, all_lat = [], []
    for feat in geojson["features"]:
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") or []
        rings = []
        if geom.get("type") == "Polygon":
            rings = coords
        elif geom.get("type") == "MultiPolygon":
            rings = [r for poly in coords for r in poly]
        for ring in rings:
            for lon, lat in ring:
                all_lon.append(lon)
                all_lat.append(lat)
    center = dict(lat=float(np.mean([min(all_lat), max(all_lat)])),
                  lon=float(np.mean([min(all_lon), max(all_lon)])))
    _title(fig, title, subtitle)
    fig.update_layout(
        map=dict(
            style="carto-positron",
            center=center,
            zoom=10.1,
        ),
    )
    _base(fig, height=580, margin=dict(l=16, r=16, t=74, b=16))
    fig.update_layout(legend=dict(orientation="h", y=1.01, x=0))
    return fig


def build_filtered_field_map(
    df: pd.DataFrame,
    all_fields: pd.DataFrame,
    geojson: dict,
    year: int,
) -> go.Figure:
    """Interactive all-fields map filtered by crop, year, acres, dates, and yield."""
    fig = go.Figure()
    # Context outlines and a faint base layer keep filtered-out fields visible as empty parcels.
    fig.add_trace(go.Choroplethmap(
        geojson=geojson,
        featureidkey="properties.field_id",
        locations=all_fields["field_id"],
        z=[1] * len(all_fields),
        zmin=0, zmax=1,
        colorscale=[[0.0, "#e9e4d8"], [1.0, "#e9e4d8"]],
        showscale=False,
        marker=dict(opacity=0.45, line=dict(width=0)),
        hoverinfo="skip",
        name="Filtered out",
        showlegend=False,
    ))
    if not df.empty:
        crop_order = [c for c in CROP_COLORS if c in set(df["display_crop"])]
        crop_order += sorted(set(df["display_crop"]) - set(crop_order))
        for crop in crop_order:
            g = df[df["display_crop"] == crop]
            if g.empty:
                continue
            color = CROP_COLORS.get(crop, "#9aa79d")
            rows = []
            for row in g.itertuples():
                area = f"{row.area_acres:,.1f}"
                rain = f"{row.avg_annual_precip_mm:,.0f}"
                gs_rain = f"{row.avg_gs_precip_mm:,.0f}"
                if year == 2026:
                    plant = str(row.planting_date) if pd.notna(row.planting_date) else "no planting record"
                    harvest = str(row.harvest_date) if pd.notna(row.harvest_date) else "no harvest record"
                    usable = bool(row.usable_harvest) if pd.notna(row.usable_harvest) else False
                    if usable and pd.notna(row.yield_bu_ac):
                        yield_txt = (
                            f"{row.yield_bu_ac:.1f} bu/ac dry "
                            f"({row.yield_vs_crop_avg_pct:.0f}% of {crop} average)"
                        )
                    else:
                        yield_txt = "no usable yield record"
                    rows.append([
                        crop, area, rain, gs_rain, plant, harvest, yield_txt,
                        str(row.drainage_class), f"{row.ph:.2f}", f"{row.om_pct:.2f}",
                    ])
                else:
                    rows.append([crop, area, rain, gs_rain, str(row.source)])
            custom = np.array(rows, dtype=object)
            if year == 2026:
                hover = (
                    "<b>%{location}</b><br>"
                    "2026 crop: %{customdata[0]} · %{customdata[1]} ac<br>"
                    "Rainfall: %{customdata[2]} mm/yr · growing season %{customdata[3]} mm<br>"
                    "Planted: %{customdata[4]} · Harvested: %{customdata[5]}<br>"
                    "Dry yield: %{customdata[6]}<br>"
                    "Drainage: %{customdata[7]} · pH %{customdata[8]} · OM %{customdata[9]}%<extra></extra>"
                )
            else:
                hover = (
                    "<b>%{location}</b><br>"
                    f"{int(year)} crop: %{{customdata[0]}} · %{{customdata[1]}} ac<br>"
                    "Rainfall: %{customdata[2]} mm/yr · growing season %{customdata[3]} mm<br>"
                    "Crop source: %{customdata[4]}<br>"
                    "Planting/harvest dates and yield are only available for 2026.<extra></extra>"
                )
            fig.add_trace(go.Choroplethmap(
                geojson=geojson,
                featureidkey="properties.field_id",
                locations=g["field_id"],
                z=[1] * len(g),
                zmin=0, zmax=1,
                colorscale=[[0.0, color], [1.0, color]],
                showscale=False,
                marker=dict(opacity=0.92, line=dict(width=0)),
                name=crop,
                customdata=custom,
                hovertemplate=hover,
            ))
    for trace in _geojson_outline_traces(geojson):
        fig.add_trace(trace)
    _fit_map_frame(fig, geojson, zoom=10.8)
    if year == 2026:
        subtitle = (
            "Filtered view · color = 2026 crop · hover for planting and harvest dates, dry yield, rainfall, and soil notes"
        )
    else:
        subtitle = (
            f"Filtered view · color = {int(year)} crop (USDA CDL) · hover for acres, rainfall, and crop source · "
            "dates and yield are 2026-only"
        )
    _title(
        fig,
        f"All-Fields Map — {int(year)}" + (" (AgFiniti operations)" if year == 2026 else " crop history"),
        subtitle,
    )
    if df.empty:
        fig.add_annotation(
            x=0.5, y=0.5, xref="paper", yref="paper",
            text="No fields match these filters — broaden the year, crop, acres, or 2026 date/yield range.",
            showarrow=False,
            font=dict(size=13, color=RED),
            bgcolor="rgba(255,253,248,0.92)",
            bordercolor="#d7d0be", borderwidth=1, borderpad=8,
        )
    _base(fig, height=610, margin=dict(l=16, r=16, t=78, b=16))
    fig.update_layout(legend=dict(orientation="h", y=1.015, x=0, font=dict(size=11)))
    return fig


def build_soil_map(fields, geojson):
    return build_choropleth_map(
        fields, geojson, "soil_health_score",
        "Soil Health Map — All 40 Fields",
        "Composite score from topsoil organic matter, pH suitability, AWC, CEC, drainage, and restrictive layers (0–100, higher = healthier soil)",
        [[0.0, "#a84235"], [0.35, "#d7a15a"], [0.65, "#a9c08a"], [1.0, "#2f6b4a"]],
        45.0, 85.0, "Soil Health Score",
        extra_cols=[("crop_2026", "2026 crop"), ("drainage_class", "Drainage"), ("area_acres", "Acres")],
        hover_fields={"value": "Soil health score: {z}/100"},
    )


def build_stress_map(fields, geojson):
    return build_choropleth_map(
        fields, geojson, "environmental_stress_index",
        "Environmental Stress Map — All 40 Fields",
        "Equal blend of climate stress (heat + moisture) and soil limitation (100 − soil health); 0–100, higher = more stress",
        [[0.0, "#2f6b4a"], [0.35, "#c9c58e"], [0.65, "#d99a4e"], [1.0, "#a84235"]],
        36.0, 56.0, "Environmental Stress Index",
        extra_cols=[("soil_health_score", "Soil health"), ("climate_stress", "Climate stress"), ("crop_2026", "2026 crop")],
        hover_fields={"value": "Environmental stress: {z}/100"},
    )


def build_weather_variability(monthly: pd.DataFrame) -> go.Figure:
    """Small-multiple per-year weather charts: monthly rain and cumulative growing-season GDD."""
    month_labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    years = sorted(monthly["year"].unique())
    palette = ["#2f6b4a", "#c18a37", "#a84235", "#3e6f86", "#6f5b8e", "#7a6a4f"]
    precip = monthly.pivot(index="month", columns="year", values="precip_mm").reindex(range(1, 13))
    median_precip = precip.median(axis=1)
    n_years = len(years)
    fig = make_subplots(
        rows=2, cols=n_years,
        shared_yaxes=True,
        horizontal_spacing=0.035,
        vertical_spacing=0.16,
        subplot_titles=[f"<b>{int(y)}</b>" for y in years] + [""] * n_years,
    )

    for i, year in enumerate(years):
        col = i + 1
        color = palette[i % len(palette)]
        y_df = monthly[monthly["year"] == year].sort_values("month")
        y_precip = y_df.set_index("month")["precip_mm"].reindex(range(1, 13))
        gs = y_df[y_df["month"].between(4, 10)].copy()
        gs_months = [month_labels[int(m) - 1] for m in gs["month"]]
        gs_cum = gs["gdd"].cumsum()

        fig.add_trace(go.Bar(
            x=month_labels,
            y=y_precip.values,
            name="Monthly rainfall" if i == 0 else str(int(year)),
            showlegend=(i == 0),
            marker=dict(color=color, opacity=0.9, line=dict(width=0)),
            hovertemplate=f"<b>{int(year)} rainfall</b><br>%{{x}}: %{{y:.1f}} mm<extra></extra>",
        ), row=1, col=col)
        fig.add_trace(go.Scatter(
            x=month_labels,
            y=median_precip.values,
            mode="lines",
            name="5-year median rainfall" if i == 0 else "5-year median rainfall",
            showlegend=(i == 0),
            line=dict(color=GREEN_DEEP, width=1.4, dash="dot"),
            hoverinfo="skip",
        ), row=1, col=col)
        fig.add_trace(go.Scatter(
            x=gs_months,
            y=gs_cum,
            mode="lines+markers",
            name="Cumulative GDD" if i == 0 else str(int(year)),
            showlegend=(i == 0),
            line=dict(color=color, width=2.5),
            marker=dict(size=4.5, color=color),
            hovertemplate=f"<b>{int(year)} growing season</b><br>%{{x}}: %{{y:,.0f}} °C·day<extra></extra>",
        ), row=2, col=col)

    for col in range(1, n_years + 1):
        fig.update_xaxes(
            tickvals=["Jan", "Apr", "Jul", "Oct"], tickfont=dict(size=9.5), showgrid=False,
            row=1, col=col,
        )
        fig.update_xaxes(
            tickvals=["Apr", "Jun", "Aug", "Oct"], tickfont=dict(size=9.5), showgrid=False,
            row=2, col=col,
        )
    fig.update_yaxes(
        title_text="Monthly rainfall (mm)", rangemode="tozero",
        showgrid=True, gridcolor="#e6e0d3", col=1, row=1,
    )
    fig.update_yaxes(
        title_text="Cumulative GDD (°C·day)", rangemode="tozero",
        showgrid=True, gridcolor="#e6e0d3", col=1, row=2,
    )
    fig.update_xaxes(title_text="Month", row=1, col=1)
    fig.update_xaxes(title_text="Growing-season month (Apr–Oct)", row=2, col=1)
    _title(
        fig,
        "Weather by Year — Rainfall and Growing-Season Heat",
        "One small chart per year, 2021–2025 · top = monthly rainfall with the 5-year median dashed line · bottom = cumulative growing-season GDD (base 10°C) · shared y-axes make years directly comparable",
    )
    _base(fig, height=680, margin=dict(l=60, r=22, t=100, b=58))
    fig.update_layout(
        legend=dict(orientation="h", yanchor="bottom", y=1.015, xanchor="left", x=0,
                    bgcolor=rgba_legend(), font=dict(size=10.5)),
        bargap=0.18,
    )
    for i, ann in enumerate(fig.layout.annotations):
        if i < n_years:
            ann.font = dict(size=14, color=GREEN_DEEP)
        else:
            ann.text = ""
    return fig


def build_csi_chart(fields: pd.DataFrame) -> go.Figure:
    df = fields.sort_values("crop_stress_indicator", ascending=True).copy()
    y = df["field_id"]
    components = [
        ("csi_climate_contribution", "Climate stress contribution (40% weight)", "#3e6f86"),
        ("csi_soil_contribution", "Soil limitation contribution (35% weight)", "#8b5e3c"),
        ("csi_rotation_contribution", "Rotation risk contribution (25% weight)", "#c18a37"),
    ]
    fig = go.Figure()
    for col, name, color in components:
        fig.add_trace(go.Bar(
            y=y, x=df[col], orientation="h", name=name,
            marker=dict(color=color, line=dict(color="rgba(255,253,248,0.65)", width=0.6)),
            customdata=np.stack([
                df["crop_stress_indicator"], df["climate_stress"], df["soil_limitation"],
                df["rotation_risk"], df["field_id"],
            ], axis=-1),
            hovertemplate=(
                "<b>%{customdata[4]}</b><br>"
                "Total Crop Stress: %{customdata[0]:.1f}/100<br>"
                "Climate stress raw: %{customdata[1]:.1f} · Soil limitation: %{customdata[2]:.1f} · Rotation risk: %{customdata[3]:.0f}<br>"
                "Contribution: %{x:.1f} pts<extra></extra>"
            ),
        ))
    fig.add_trace(go.Scatter(
        y=y, x=df["crop_stress_indicator"], mode="text",
        text=[f"{v:.0f}" for v in df["crop_stress_indicator"]],
        textposition="middle right", textfont=dict(size=9.5, color=GREEN_DEEP),
        showlegend=False, hoverinfo="skip",
    ))
    avg = float(fields["crop_stress_indicator"].mean())
    fig.add_vline(x=avg, line=dict(color=GREEN_DEEP, width=1.2, dash="dot"))
    fig.add_annotation(x=avg, y=len(df) - 0.5, text=f"Farm avg {avg:.1f}",
                       showarrow=False, xanchor="left", yanchor="bottom",
                       font=dict(size=10.5, color=GREEN_DEEP), bgcolor="rgba(255,253,248,0.8)")
    _title(fig, "Crop Stress Indicator — Field Ranking and Component Breakdown",
           "Stacked bars sum to the 0–100 indicator · climate 40% + soil limitation 35% + rotation risk 25% · higher = greater stress")
    fig.update_xaxes(title="Crop Stress Indicator (weighted points, 0–100)", range=[0, 72],
                     showgrid=True, gridcolor="#e6e0d3")
    fig.update_yaxes(title="", tickfont=dict(size=10.5), showgrid=False)
    _base(fig, height=980, margin=dict(l=132, r=38, t=92, b=52))
    fig.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.005, xanchor="left", x=0,
                                  bgcolor=rgba_legend(), font=dict(size=10.5)))
    return fig


def build_ndvi_figure(ndvi: pd.DataFrame, field_id: str) -> go.Figure:
    df = ndvi[ndvi["field_id"] == field_id].copy()
    df["date"] = pd.to_datetime(df["date"])
    fig = go.Figure()
    palette = ["#2f6b4a", "#c18a37", "#a84235", "#3e6f86", "#6f5b8e"]
    for i, year in enumerate(sorted(df["year"].unique())):
        g = df[df["year"] == year].sort_values("date")
        color = palette[i % len(palette)]
        fig.add_trace(go.Scatter(
            x=g["date"], y=g["ndvi_mean"], mode="lines+markers", name=str(year),
            line=dict(color=color, width=1.8), marker=dict(size=5.5, color=color),
            customdata=np.stack([g["cloud_cover"], g["coverage_pct"]], axis=-1),
            hovertemplate=(
                "<b>%{x|%b %d, %Y}</b><br>NDVI: %{y:.3f}<br>"
                "Cloud cover: %{customdata[0]}% · coverage: %{customdata[1]:.0f}%<extra></extra>"
            ),
        ))
    _title(fig, f"Sentinel-2 NDVI Time Series — {field_id}",
           "Mean in-field NDVI per scene, 2021–2025 · observed field (3 of 40 fields carry Sentinel series)")
    fig.update_xaxes(title="Scene date", showgrid=True, gridcolor="#e6e0d3")
    fig.update_yaxes(title="Mean NDVI (0–1)", range=[0, 1], showgrid=True, gridcolor="#e6e0d3")
    _base(fig, height=410, margin=dict(l=58, r=24, t=82, b=48))
    fig.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.005, xanchor="left", x=0,
                                  bgcolor=rgba_legend(), font=dict(size=10.5)))
    return fig


# ---------------------------------------------------------------------------
# 2026 AgFiniti season figures
# ---------------------------------------------------------------------------

def _fit_map_frame(fig: go.Figure, geojson: dict, zoom: float = 10.1) -> None:
    all_lon, all_lat = [], []
    for feat in geojson["features"]:
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") or []
        rings = []
        if geom.get("type") == "Polygon":
            rings = coords
        elif geom.get("type") == "MultiPolygon":
            rings = [r for poly in coords for r in poly]
        for ring in rings:
            for lon, lat in ring:
                all_lon.append(lon)
                all_lat.append(lat)
    center = dict(
        lat=float(np.mean([min(all_lat), max(all_lat)])),
        lon=float(np.mean([min(all_lon), max(all_lon)])),
    )
    fig.update_layout(map=dict(style="carto-positron", center=center, zoom=zoom))


def build_2026_crop_map(fields: pd.DataFrame, geojson: dict) -> go.Figure:
    df = fields.copy()
    fig = go.Figure()
    for crop in ["Corn", "Soybeans"]:
        g = df[df["crop_2026"] == crop]
        if g.empty:
            continue
        color = CROP_COLORS.get(crop, "#9aa79d")
        custom = np.array([
            [
                str(row.planting_date) if pd.notna(row.planting_date) else "n/a",
                str(row.planting_product) if pd.notna(row.planting_product) else "n/a",
                float(row.planting_acres) if pd.notna(row.planting_acres) else 0.0,
                float(row.area_acres),
                str(row.planting_method) if pd.notna(row.planting_method) else "n/a",
                float(row.rotation_risk) if pd.notna(row.rotation_risk) else 0.0,
            ]
            for row in g.itertuples()
        ], dtype=object)
        fig.add_trace(go.Choroplethmap(
            geojson=geojson,
            featureidkey="properties.field_id",
            locations=g["field_id"],
            z=[1] * len(g),
            zmin=0, zmax=1,
            colorscale=[[0.0, color], [1.0, color]],
            showscale=False,
            marker=dict(opacity=0.9, line=dict(width=0)),
            name=crop,
            customdata=custom,
            hovertemplate=(
                "<b>%{location}</b><br>"
                f"2026 crop: {crop}<br>"
                "Planted: %{customdata[0]} · %{customdata[1]}<br>"
                "Planting logged: %{customdata[2]:.1f} ac of %{customdata[3]:.1f} ac boundary<br>"
                "Method: %{customdata[4]}<br>"
                "Rotation risk 2021–2026: %{customdata[5]:.0f}/100<extra></extra>"
            ),
        ))
    for trace in _geojson_outline_traces(geojson):
        fig.add_trace(trace)
    _fit_map_frame(fig, geojson)
    _title(
        fig,
        "2026 Crop Map — All 40 Fields (AgFiniti Operations)",
        "Primary 2026 summer crop confirmed from spring planting/seeding logs · color = crop · hover for planting date, hybrid/variety, logged acres and rotation risk",
    )
    _base(fig, height=560, margin=dict(l=16, r=16, t=74, b=16))
    fig.update_layout(legend=dict(orientation="h", y=1.01, x=0, font=dict(size=11)))
    return fig


def build_2026_yield_map(fields: pd.DataFrame, geojson: dict) -> go.Figure:
    df = fields.copy()
    usable_mask = df["usable_harvest"].fillna(False).astype(bool) & df["yield_bu_ac"].notna()
    usable = df[usable_mask]
    missing = df[~usable_mask]
    fig = go.Figure()
    if len(usable):
        custom = np.array([
            [
                str(row.crop_2026),
                float(row.yield_bu_ac),
                float(row.harvest_moisture_pct) if pd.notna(row.harvest_moisture_pct) else np.nan,
                str(row.planting_product) if pd.notna(row.planting_product) else "n/a",
                float(row.harvested_acres) if pd.notna(row.harvested_acres) else 0.0,
                str(row.harvest_date) if pd.notna(row.harvest_date) else "n/a",
            ]
            for row in usable.itertuples()
        ], dtype=object)
        fig.add_trace(go.Choroplethmap(
            geojson=geojson,
            featureidkey="properties.field_id",
            locations=usable["field_id"],
            z=usable["yield_vs_crop_avg_pct"],
            zmin=60, zmax=140,
            colorscale=[
                [0.0, "#a84235"], [0.25, "#d99a4e"],
                [0.50, "#e7dfc8"], [0.75, "#8fb57a"], [1.0, "#2f6b4a"],
            ],
            marker=dict(opacity=0.9, line=dict(width=0)),
            colorbar=dict(
                title=dict(text="% of crop avg", side="right"),
                thickness=15, len=0.72, tickfont=dict(size=11),
                tickvals=[60, 80, 100, 120, 140],
                ticktext=["60%", "80%", "100%", "120%", "140%"],
            ),
            customdata=custom,
            hovertemplate=(
                "<b>%{location}</b><br>"
                "2026 %{customdata[0]} · dry yield %{customdata[1]:.1f} bu/ac<br>"
                "Relative to crop average: %{z:.1f}%<br>"
                "Moisture: %{customdata[2]:.1f}% · harvested %{customdata[4]:.1f} ac<br>"
                "Hybrid/variety: %{customdata[3]}<br>"
                "Harvest date: %{customdata[5]}<extra></extra>"
            ),
            showlegend=False,
        ))
    if len(missing):
        custom_missing = np.array([
            [
                str(row.crop_2026),
                str(row.harvest_status) if pd.notna(row.harvest_status) else "No harvest record",
            ]
            for row in missing.itertuples()
        ], dtype=object)
        fig.add_trace(go.Choroplethmap(
            geojson=geojson,
            featureidkey="properties.field_id",
            locations=missing["field_id"],
            z=[1] * len(missing),
            zmin=0, zmax=1,
            colorscale=[[0.0, "#d8d2c4"], [1.0, "#d8d2c4"]],
            showscale=False,
            marker=dict(opacity=0.75, line=dict(width=0)),
            customdata=custom_missing,
            hovertemplate=(
                "<b>%{location}</b><br>"
                "2026 %{customdata[0]}<br>"
                "No usable harvest log (%{customdata[1]})<extra></extra>"
            ),
            showlegend=False,
        ))
    for trace in _geojson_outline_traces(geojson):
        fig.add_trace(trace)
    _fit_map_frame(fig, geojson)
    _title(
        fig,
        "2026 Dry Yield vs Crop Average — 36 of 40 Fields",
        "Color = area-weighted dry bu/ac as % of crop average (100 = average) · grey = no usable harvest log · hover for actual yield, moisture, hybrid/variety and harvest date",
    )
    _base(fig, height=580, margin=dict(l=16, r=16, t=74, b=16))
    return fig


def build_2026_yield_ranking(fields: pd.DataFrame) -> go.Figure:
    usable = fields[fields["usable_harvest"].fillna(False).astype(bool) & fields["yield_bu_ac"].notna()].copy()
    crops = [c for c in ["Corn", "Soybeans"] if c in set(usable["crop_2026"])]
    if not crops:
        crops = sorted(usable["crop_2026"].dropna().unique())
    fig = make_subplots(
        rows=1, cols=max(len(crops), 1), horizontal_spacing=0.16,
        subplot_titles=tuple(
            f"{crop} — {len(usable[usable['crop_2026'] == crop])} fields · "
            f"avg {np.average(usable.loc[usable['crop_2026'] == crop, 'yield_bu_ac'], weights=usable.loc[usable['crop_2026'] == crop, 'harvested_acres']):.1f} bu/ac"
            for crop in crops
        ),
    )
    for i, crop in enumerate(crops, start=1):
        g = usable[usable["crop_2026"] == crop].sort_values("yield_bu_ac", ascending=True)
        avg = float(np.average(g["yield_bu_ac"], weights=g["harvested_acres"]))
        color = CROP_COLORS.get(crop, "#9aa79d")
        custom = np.array([
            [
                str(row.field_id),
                float(row.yield_bu_ac),
                float(row.harvested_acres),
                float(row.harvest_moisture_pct) if pd.notna(row.harvest_moisture_pct) else np.nan,
                float(row.yield_vs_crop_avg_pct) if pd.notna(row.yield_vs_crop_avg_pct) else np.nan,
                str(row.planting_product) if pd.notna(row.planting_product) else "n/a",
            ]
            for row in g.itertuples()
        ], dtype=object)
        fig.add_trace(
            go.Bar(
                x=g["yield_bu_ac"],
                y=g["field_id"],
                orientation="h",
                marker=dict(color=color, line=dict(color="rgba(23,53,38,0.16)", width=0.6)),
                text=[f"{v:.1f}" for v in g["yield_bu_ac"]],
                textposition="outside",
                textfont=dict(size=9.5, color="#33443a"),
                cliponaxis=False,
                showlegend=False,
                customdata=custom,
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    f"2026 {crop} · dry yield %{{customdata[1]:.1f}} bu/ac<br>"
                    "Relative to crop avg: %{customdata[4]:.1f}%<br>"
                    "Harvested: %{customdata[2]:.1f} ac · moisture %{customdata[3]:.1f}%<br>"
                    "Hybrid/variety: %{customdata[5]}<extra></extra>"
                ),
            ),
            row=1, col=i,
        )
        fig.add_vline(
            x=avg, line=dict(color=GREEN_DEEP, width=1.15, dash="dot"), row=1, col=i,
        )
        fig.update_xaxes(
            title_text="Dry yield (bu/ac)", showgrid=True, gridcolor="#e6e0d3",
            range=[0, float(g["yield_bu_ac"].max()) * 1.16], row=1, col=i,
        )
        fig.update_yaxes(title="", tickfont=dict(size=9.5), showgrid=False, row=1, col=i)
    _title(
        fig,
        "2026 Dry Yield by Field — Corn and Soybeans",
        "Area-weighted dry bu/ac from AgFiniti grain-harvest logs · dotted line = crop average · 36 fields with usable harvest records",
    )
    _base(fig, height=640, margin=dict(l=122, r=32, t=98, b=56))
    for ann in fig.layout.annotations:
        ann.font = dict(size=12.5, color=GREEN_DEEP)
    return fig


def build_2026_timeline(fields: pd.DataFrame) -> go.Figure:
    df = fields.copy()
    df["plant_dt"] = pd.to_datetime(df["planting_date"], errors="coerce")
    df["harvest_dt"] = pd.to_datetime(df["harvest_date"], errors="coerce")
    df["fall_dt"] = pd.to_datetime(df["fall_seeding_date"], errors="coerce")
    df["fert_dt"] = pd.to_datetime(df["fert_date"], errors="coerce")
    ordered = df.sort_values(["plant_dt", "field_id"])
    usable_mask = ordered["usable_harvest"].fillna(False).astype(bool)
    y_order = ordered["field_id"].tolist()
    fig = go.Figure()

    # Season spans, one trace per crop for a readable legend.
    for crop in ["Corn", "Soybeans"]:
        g = ordered[(ordered["crop_2026"] == crop) & usable_mask & ordered["harvest_dt"].notna()]
        if g.empty:
            continue
        xs, ys = [], []
        for row in g.itertuples():
            xs.extend([row.plant_dt, row.harvest_dt, None])
            ys.extend([row.field_id, row.field_id, None])
        fig.add_trace(go.Scatter(
            x=xs, y=ys, mode="lines",
            line=dict(color=CROP_COLORS.get(crop, "#9aa79d"), width=4),
            opacity=0.42, name=f"{crop}: planting→harvest", hoverinfo="skip",
        ))

    plant = ordered[ordered["plant_dt"].notna()]
    custom_plant = np.array([
        [
            str(r.field_id), str(r.crop_2026), str(r.planting_product) if pd.notna(r.planting_product) else "n/a",
            float(r.planting_acres) if pd.notna(r.planting_acres) else 0.0,
            str(r.planting_method) if pd.notna(r.planting_method) else "n/a",
        ]
        for r in plant.itertuples()
    ], dtype=object)
    fig.add_trace(go.Scatter(
        x=plant["plant_dt"], y=plant["field_id"], mode="markers",
        marker=dict(
            size=8.5,
            color=[CROP_COLORS.get(c, "#9aa79d") for c in plant["crop_2026"]],
            line=dict(color="#fffdf8", width=1.1),
        ),
        showlegend=False,
        customdata=custom_plant,
        hovertemplate=(
            "<b>%{customdata[0]}</b><br>"
            "Planted %{x|%b %d, %Y} · %{customdata[1]}<br>"
            "Hybrid/variety: %{customdata[2]}<br>"
            "Planting logged: %{customdata[3]:.1f} ac · method %{customdata[4]}<extra></extra>"
        ),
    ))

    harvest = ordered[usable_mask & ordered["harvest_dt"].notna()]
    custom_harv = np.array([
        [
            str(r.field_id), str(r.crop_2026),
            float(r.yield_bu_ac) if pd.notna(r.yield_bu_ac) else np.nan,
            float(r.harvested_acres) if pd.notna(r.harvested_acres) else 0.0,
            float(r.harvest_moisture_pct) if pd.notna(r.harvest_moisture_pct) else np.nan,
        ]
        for r in harvest.itertuples()
    ], dtype=object)
    fig.add_trace(go.Scatter(
        x=harvest["harvest_dt"], y=harvest["field_id"], mode="markers",
        marker=dict(
            symbol="square", size=8.5,
            color=[CROP_COLORS.get(c, "#9aa79d") for c in harvest["crop_2026"]],
            line=dict(color="#fffdf8", width=1.1),
        ),
        showlegend=False,
        customdata=custom_harv,
        hovertemplate=(
            "<b>%{customdata[0]}</b><br>"
            "Harvested %{x|%b %d, %Y} · %{customdata[1]}<br>"
            "Dry yield: %{customdata[2]:.1f} bu/ac · %{customdata[3]:.1f} ac<br>"
            "Moisture: %{customdata[4]:.1f}%<extra></extra>"
        ),
    ))

    fall = ordered[ordered["fall_dt"].notna()]
    if len(fall):
        custom_fall = np.array([
            [
                str(r.field_id), str(r.fall_crop) if pd.notna(r.fall_crop) else "n/a",
                float(r.fall_seeding_acres) if pd.notna(r.fall_seeding_acres) else 0.0,
                str(r.fall_product) if pd.notna(r.fall_product) else "n/a",
            ]
            for r in fall.itertuples()
        ], dtype=object)
        fig.add_trace(go.Scatter(
            x=fall["fall_dt"], y=fall["field_id"], mode="markers",
            name="Fall 2026 wheat seeding",
            marker=dict(symbol="diamond", size=11, color="#b77e55", line=dict(color="#fffdf8", width=1.1)),
            customdata=custom_fall,
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>"
                "Fall seeding %{x|%b %d, %Y} · %{customdata[1]}<br>"
                "%{customdata[2]:.1f} ac · product %{customdata[3]}<extra></extra>"
            ),
        ))

    fert = ordered[ordered["fert_dt"].notna()]
    if len(fert):
        custom_fert = np.array([
            [
                str(r.field_id), str(r.fert_product) if pd.notna(r.fert_product) else "n/a",
                float(r.fert_rate_lb_ac) if pd.notna(r.fert_rate_lb_ac) else np.nan,
                float(r.fert_n_lb_ac) if pd.notna(r.fert_n_lb_ac) else np.nan,
                float(r.fert_acres) if pd.notna(r.fert_acres) else 0.0,
            ]
            for r in fert.itertuples()
        ], dtype=object)
        fig.add_trace(go.Scatter(
            x=fert["fert_dt"], y=fert["field_id"], mode="markers",
            name="Fall 2026 NH3 applied",
            marker=dict(symbol="x-thin-open", size=11, color=BLUE, line=dict(width=2.4, color=BLUE)),
            customdata=custom_fert,
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>"
                "Applied %{x|%b %d, %Y} · %{customdata[1]}<br>"
                "Logged product rate: %{customdata[2]:.1f} lb/ac (~%{customdata[3]:.1f} lb N/ac)<br>"
                "Treated area: %{customdata[4]:.1f} ac<extra></extra>"
            ),
        ))

    # Symbol legend entries for planting and harvest markers.
    fig.add_trace(go.Scatter(
        x=[None], y=[None], mode="markers",
        marker=dict(symbol="circle", size=8.5, color="#66756b", line=dict(color="#fffdf8", width=1.1)),
        name="Planting date", showlegend=True, hoverinfo="skip",
    ))
    fig.add_trace(go.Scatter(
        x=[None], y=[None], mode="markers",
        marker=dict(symbol="square", size=8.5, color="#66756b", line=dict(color="#fffdf8", width=1.1)),
        name="Harvest date", showlegend=True, hoverinfo="skip",
    ))
    _title(
        fig,
        "2026 Field Operation Timeline — Planting, Harvest, Fall Wheat and NH3",
        "Markers show logged dates (fields sorted by planting date) · circles = planting, squares = harvest, diamonds = fall wheat seeding, × = fall NH3 · hover for details",
    )
    fig.update_xaxes(
        title="2026 operation date", showgrid=True, gridcolor="#e6e0d3",
        tickformat="%b", dtick="M1",
    )
    fig.update_yaxes(
        title="", showgrid=False, tickfont=dict(size=9.5),
        categoryorder="array", categoryarray=list(reversed(y_order)),
    )
    _base(fig, height=980, margin=dict(l=130, r=30, t=100, b=54))
    fig.update_layout(legend=dict(
        orientation="h", yanchor="bottom", y=1.005, xanchor="left", x=0,
        bgcolor=rgba_legend(), font=dict(size=10.5),
    ))
    return fig


def build_2026_fertilizer_chart(fields: pd.DataFrame) -> go.Figure:
    df = fields[fields["fert_product"].notna()].copy()
    df = df.sort_values("fert_rate_lb_ac", ascending=True)
    custom = np.array([
        [
            str(r.field_id), str(r.crop_2026),
            str(r.fert_product) if pd.notna(r.fert_product) else "n/a",
            float(r.fert_n_lb_ac) if pd.notna(r.fert_n_lb_ac) else np.nan,
            float(r.fert_tgt_rate_lb_ac) if pd.notna(r.fert_tgt_rate_lb_ac) else np.nan,
            str(r.fert_date) if pd.notna(r.fert_date) else "n/a",
            float(r.fert_acres) if pd.notna(r.fert_acres) else 0.0,
        ]
        for r in df.itertuples()
    ], dtype=object)
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=df["fert_rate_lb_ac"], y=df["field_id"], orientation="h",
        marker=dict(color=BLUE, line=dict(color="rgba(23,53,38,0.14)", width=0.6)),
        text=[f"{v:.0f}" for v in df["fert_rate_lb_ac"]],
        textposition="outside",
        textfont=dict(size=9.5, color="#33443a"),
        cliponaxis=False,
        name="Logged NH3 product rate",
        customdata=custom,
        hovertemplate=(
            "<b>%{customdata[0]}</b> · 2026 %{customdata[1]}<br>"
            "Product: %{customdata[2]}<br>"
            "Logged product rate: %{x:.1f} lb/ac (~%{customdata[3]:.1f} lb N/ac)<br>"
            "Target rate: %{customdata[4]:.1f} lb/ac<br>"
            "Applied: %{customdata[5]} · %{customdata[6]:.1f} ac<extra></extra>"
        ),
    ))
    fig.add_trace(go.Scatter(
        x=df["fert_tgt_rate_lb_ac"], y=df["field_id"], mode="markers",
        name="Target rate (Tgt_Rate__)",
        marker=dict(symbol="diamond", size=9, color="#fffdf8", line=dict(color=GOLD, width=2)),
        hovertemplate="<b>%{y}</b><br>Target rate: %{x:.1f} lb/ac<extra></extra>",
    ))
    _title(
        fig,
        "Fall 2026 Dry Fertilizer — NH3 Rate by Field",
        "18 fields · 531.1 treated acres · applied Nov 13–24, 2026 after soybean harvest · bar = logged product rate, diamond = target rate · NH3 ≈ 82% N",
    )
    fig.update_xaxes(title="NH3 product rate (lb/ac)", showgrid=True, gridcolor="#e6e0d3")
    fig.update_yaxes(title="", tickfont=dict(size=10), showgrid=False)
    _base(fig, height=620, margin=dict(l=150, r=36, t=94, b=52))
    fig.update_layout(legend=dict(
        orientation="h", yanchor="bottom", y=1.005, xanchor="left", x=0,
        bgcolor=rgba_legend(), font=dict(size=10.5),
    ))
    return fig
