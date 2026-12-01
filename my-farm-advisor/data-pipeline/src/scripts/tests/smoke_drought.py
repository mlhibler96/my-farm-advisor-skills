#!/usr/bin/env python3
"""Offline checks for the SPI (Standardized Precipitation Index) helper.

Builds synthetic multi-year monthly precipitation instead of touching the
runtime tree, so the checks are about the math and the honesty guards:

  * a wetter window scores higher than a drier one in the same calendar month
  * a zero-rain window scores negative, not "missing"
  * the short-record guard returns NaN rather than inventing a drought
  * class boundaries land where the legend says they do
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))

import drought  # noqa: E402

FAILURES: list[str] = []


def check(name: str, ok: bool) -> None:
    print(f"{'ok' if ok else 'FAIL'}  {name}")
    if not ok:
        FAILURES.append(name)


def monthly_frame(totals: dict[int, list[float]]) -> pd.Series:
    """Monthly-Series from {year: 12 monthly totals}."""
    idx, values = [], []
    for year, months in sorted(totals.items()):
        for month, total in enumerate(months, start=1):
            idx.append(pd.Timestamp(year=year, month=month, day=1))
            values.append(float(total))
    return pd.Series(values, index=pd.DatetimeIndex(idx))


def main() -> int:
    rng = np.random.default_rng(7)
    years = list(range(2001, 2021))
    # A realistic-ish seasonal cycle so July totals differ from January totals.
    seasonal = [40, 45, 70, 85, 110, 120, 105, 95, 80, 65, 55, 45]
    totals = {y: [max(0.0, s + rng.normal(0, 0.18 * s)) for s in seasonal] for y in years}
    monthly = monthly_frame(totals)
    frame = drought.spi(monthly, window=3)

    check("one row per complete 3-month window",
          len(frame) == len(monthly) - 2)
    check("reference count is the number of years per month",
          int(frame["reference_n"].max()) == len(years))
    check("scores are finite where the record is long enough",
          frame["spi"].notna().all())
    check("scores stay inside the normal tail used by the classes",
          frame["spi"].abs().max() < 4.0)

    # Monotonic in the same calendar month: a bigger window total scores higher.
    month = 7
    windows = frame[frame["date"].dt.month == month]
    ordered = windows.sort_values("total_mm")
    check("wetter window ranks above drier in the same month",
          ordered["spi"].is_monotonic_increasing)

    # A zero-rain 3-month window must read as strongly dry, not missing.
    zeros = {y: [0.0] * 12 for y in years}
    zero_monthly = monthly_frame(zeros)
    zero_monthly.iloc[6] = 0.0
    zero_monthly.iloc[5] = 0.0
    zero_monthly.iloc[4] = 0.0
    zero_frame = drought.spi(zero_monthly, window=3)
    # Every reference window is zero, so the gamma fit is degenerate: refuse.
    check("an all-zero reference degrades to no data",
          zero_frame["spi"].isna().all())

    # One dry window against a wet record.
    mixed_idx = monthly_frame({**totals, 2021: [max(0.0, s + rng.normal(0, 0.18 * s))
                                               for s in seasonal]})
    mixed_idx.loc[pd.Timestamp(2021, 5, 1)] = 0.0
    mixed_idx.loc[pd.Timestamp(2021, 6, 1)] = 0.0
    mixed_idx.loc[pd.Timestamp(2021, 7, 1)] = 0.0
    mixed_frame = drought.spi(mixed_idx, window=3)
    dry = mixed_frame[mixed_frame["date"] == pd.Timestamp(2021, 7, 1)]
    check("a zero-rain window scores as dry",
          len(dry) == 1 and float(dry["spi"].iloc[0]) < -1.0)

    # Short record: two years cannot support a per-month reference.
    short = monthly_frame({2020: seasonal, 2021: seasonal})
    short_frame = drought.spi(short, window=3, min_reference=3)
    check("a 2-year record is refused, not guessed",
          short_frame["spi"].isna().all())

    # Classes line up with the legend text.
    check("class boundaries match the legend",
          drought.classify(-2.2) == "extremely dry"
          and drought.classify(-1.7) == "severely dry"
          and drought.classify(-1.2) == "moderately dry"
          and drought.classify(0.0) == "near normal"
          and drought.classify(1.2) == "moderately wet"
          and drought.classify(1.7) == "severely wet"
          and drought.classify(2.2) == "extremely wet"
          and drought.classify(float("nan")) == "no data")

    # A partial leading month must not become a fake full month.
    daily = pd.DataFrame({
        "date": pd.date_range("2021-01-15", "2021-03-31", freq="D"),
        "PRECTOTCORR": 1.0,
    })
    monthly_partial = drought.monthly_totals(daily)
    check("monthly totals drop the partial first month",
          monthly_partial.index.min() == pd.Timestamp(2021, 2, 1)
          and len(monthly_partial) == 2
          and abs(float(monthly_partial.iloc[0]) - 28.0) < 1e-9)

    if FAILURES:
        print(f"\n{len(FAILURES)} check(s) failed")
        return 1
    print("\nall drought/SPI smoke checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
