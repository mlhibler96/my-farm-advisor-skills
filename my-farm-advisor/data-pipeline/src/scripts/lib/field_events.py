"""Notable-event detection for the field-year dashboard.

Two aligned series feed these rules: the daily weather frame for the year and
the NDVI scene curve (observation dates only — never interpolated). Every rule
is a plain function over data that is already in the runtime tree, and every
event carries the measured value in its caption. Nothing here hard-codes a
result for a particular field or year.

Thresholds are module defaults, documented in the workflow guide. They are
deliberately conservative so a normal year produces a handful of annotations,
not a wall of markers.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

HEAVY_RAIN_MM = 40.0
HOT_DAY_C = 32.0
COOL_SPELL_C = 10.0
COOL_SPELL_MIN_DAYS = 5
NDVI_STEP = 0.15


@dataclass(frozen=True)
class FieldEvent:
    """One annotatable event.

    ``detail`` is the sentence without the date, so the same event can be
    rendered with a caption date format and serialised with an ISO date.
    """

    kind: str          # rain | heat | cool | ndvi-rise | ndvi-dip
    start: pd.Timestamp
    end: pd.Timestamp
    panel: str         # which axes owns the marker: "weather" | "ndvi"
    detail: str
    metric: str = ""   # machine-readable name of the measured quantity
    value: float | None = None
    unit: str = ""

    @property
    def when(self) -> str:
        if self.end > self.start:
            return f"{self.start:%b %d} – {self.end:%b %d}"
        return f"{self.start:%b %d}"

    @property
    def text(self) -> str:
        return f"{self.when} — {self.detail}"


def _signed(value: float) -> str:
    """"+0.36" / "−0.53" with a real minus sign for print."""
    return f"{value:+.2f}".replace("-", "−")


def _daily_frame(daily: pd.DataFrame) -> pd.DataFrame:
    df = daily.copy()
    if not pd.api.types.is_datetime64_any_dtype(df["date"]):
        df["date"] = pd.to_datetime(df["date"])
    return df.sort_values("date").reset_index(drop=True)


def heavy_rain(daily: pd.DataFrame, threshold_mm: float = HEAVY_RAIN_MM,
               limit: int = 2) -> list[FieldEvent]:
    """Rain days at or above ``threshold_mm``, keeping the wettest ``limit``."""
    df = _daily_frame(daily)
    hits = df[df["PRECTOTCORR"].fillna(0.0) >= threshold_mm]
    if hits.empty:
        return []
    total = len(hits)
    top = hits.nlargest(limit, "PRECTOTCORR").sort_values("date")
    events = []
    for rank, row in enumerate(top.itertuples(index=False), start=1):
        note = (f"heaviest of {total} days ≥ {threshold_mm:.0f} mm" if rank == 1
                else f"{total} days ≥ {threshold_mm:.0f} mm this year")
        events.append(FieldEvent(
            kind="rain",
            start=pd.Timestamp(row.date),
            end=pd.Timestamp(row.date),
            panel="weather",
            detail=f"{row.PRECTOTCORR:.1f} mm rain ({note})",
            metric="precip_mm", value=float(row.PRECTOTCORR), unit="mm",
        ))
    return events


def hot_day(daily: pd.DataFrame, threshold_c: float = HOT_DAY_C) -> list[FieldEvent]:
    """The single hottest day, with the count of days over ``threshold_c``."""
    df = _daily_frame(daily)
    count = int((df["T2M_MAX"] >= threshold_c).sum())
    if count == 0:
        return []
    row = df.loc[df["T2M_MAX"].idxmax()]
    return [FieldEvent(
        kind="heat",
        start=pd.Timestamp(row["date"]),
        end=pd.Timestamp(row["date"]),
        panel="weather",
        detail=(f"hottest day {row['T2M_MAX']:.1f} °C "
                f"({count} days ≥ {threshold_c:.0f} °C)"),
        metric="tmax_c", value=float(row["T2M_MAX"]), unit="°C",
    )]


def cool_spells(daily: pd.DataFrame, threshold_c: float = COOL_SPELL_C,
                min_days: int = COOL_SPELL_MIN_DAYS,
                season: tuple[int, int, int, int] = (4, 1, 10, 31),
                limit: int = 1) -> list[FieldEvent]:
    """Runs of ``min_days`` or more days at/below ``threshold_c`` in season.

    ``season`` is (start_month, start_day, end_month, end_day) and defaults to
    the growing season so January is not reported as one long cool spell. The
    most recent qualifying spell is kept first (closest to harvest).
    """
    df = _daily_frame(daily)
    start_ts = pd.Timestamp(year=df["date"].dt.year.iloc[0], month=season[0], day=season[1])
    end_ts = pd.Timestamp(year=df["date"].dt.year.iloc[0], month=season[2], day=season[3])
    df = df[(df["date"] >= start_ts) & (df["date"] <= end_ts)].reset_index(drop=True)
    if df.empty:
        return []

    flag = (df["T2M"] <= threshold_c).to_numpy()
    runs: list[tuple[int, int]] = []
    start = None
    for i, cool in enumerate(flag):
        if cool and start is None:
            start = i
        elif not cool and start is not None:
            runs.append((start, i - 1))
            start = None
    if start is not None:
        runs.append((start, len(flag) - 1))

    runs = [(a, b) for a, b in runs if b - a + 1 >= min_days]
    events = []
    for a, b in runs[-limit:]:
        block = df.iloc[a:b + 1]
        events.append(FieldEvent(
            kind="cool",
            start=pd.Timestamp(block["date"].iloc[0]),
            end=pd.Timestamp(block["date"].iloc[-1]),
            panel="weather",
            detail=(f"{len(block)}-day cool spell, mean {block['T2M'].mean():.1f} °C "
                    f"(T2M ≤ {threshold_c:.0f} °C)"),
            metric="tmean_c", value=float(block["T2M"].mean()), unit="°C",
        ))
    return events


def frost_window(daily: pd.DataFrame) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    """(last spring frost, first autumn frost) from ``T2M_MIN <= 0``."""
    df = _daily_frame(daily)
    frozen = df[df["T2M_MIN"] <= 0.0]
    if frozen.empty:
        return None, None
    year = int(df["date"].dt.year.iloc[0])
    spring = frozen[frozen["date"] <= pd.Timestamp(year=year, month=6, day=30)]
    autumn = frozen[frozen["date"] > pd.Timestamp(year=year, month=6, day=30)]
    last_spring = pd.Timestamp(spring["date"].max()) if not spring.empty else None
    first_autumn = pd.Timestamp(autumn["date"].min()) if not autumn.empty else None
    return last_spring, first_autumn


def ndvi_steps(curve: pd.DataFrame, min_delta: float = NDVI_STEP,
               limit_rises: int = 1, limit_dips: int = 1) -> list[FieldEvent]:
    """Largest scene-to-scene NDVI rise and dip, if they clear ``min_delta``.

    ``curve`` needs ``date`` and ``ndvi``; scenes with no valid in-field NDVI
    are ignored rather than bridged, so a gap is never mistaken for a jump.
    """
    ok = curve.sort_values("date").reset_index(drop=True)
    if len(ok) < 2:
        return []
    events = []
    deltas = []
    for prev, cur in zip(ok.iloc[:-1].itertuples(index=False),
                         ok.iloc[1:].itertuples(index=False)):
        if pd.isna(prev.ndvi) or pd.isna(cur.ndvi):
            continue  # a scene with no valid NDVI breaks the step, never bridges it
        deltas.append((pd.Timestamp(cur.date), pd.Timestamp(prev.date), float(cur.ndvi),
                       float(cur.ndvi) - float(prev.ndvi)))
    rises = sorted([d for d in deltas if d[3] >= min_delta], key=lambda d: -d[3])[:limit_rises]
    dips = sorted([d for d in deltas if d[3] <= -min_delta], key=lambda d: d[3])[:limit_dips]
    for when, prev_date, value, delta in rises:
        events.append(FieldEvent(
            kind="ndvi-rise", start=when, end=when, panel="ndvi",
            detail=(f"NDVI {value:.2f}, {_signed(delta)} since {prev_date:%b %d} "
                    f"(rapid greening)"),
            metric="ndvi", value=value, unit="index"))
    for when, prev_date, value, delta in dips:
        events.append(FieldEvent(
            kind="ndvi-dip", start=when, end=when, panel="ndvi",
            detail=(f"NDVI {value:.2f}, {_signed(delta)} since {prev_date:%b %d} "
                    f"(rapid decline)"),
            metric="ndvi", value=value, unit="index"))
    return events


def build_events(daily: pd.DataFrame, curve: pd.DataFrame,
                 rain_limit: int = 2, cool_limit: int = 1,
                 rise_limit: int = 1, dip_limit: int = 1) -> list[FieldEvent]:
    """All annotatable events for one field-year, ordered left to right."""
    events = [
        *heavy_rain(daily, limit=rain_limit),
        *hot_day(daily),
        *cool_spells(daily, limit=cool_limit),
        *ndvi_steps(curve, limit_rises=rise_limit, limit_dips=dip_limit),
    ]
    return sorted(events, key=lambda e: (e.start, e.kind))
