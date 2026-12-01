"""Standardized Precipitation Index (SPI) for the field-year dashboard.

SPI is the standard drought index: fit a gamma distribution to the precipitation
totals of a reference period for one calendar window, then map the target total
through that distribution onto a standard normal score. Values below -1 are
dry, above +1 wet, and 0 is the middle of the reference period.

The honest caveat for this repository: a publishable SPI needs a ~30-year
climatology, and the runtime weather record currently covers 2021-2025. The
index here is therefore computed against whatever reference years the field's
own `daily_weather.csv` holds and is reported as a short-record estimate
(``reference_years`` and ``reference_n`` travel with every value). It is useful
for context inside the record — was this season wetter or drier than its
neighbours — not as an official drought statistic.

Method: monthly sums of ``PRECTOTCORR``, a rolling ``window``-month total
(default 3), a gamma fit per calendar month by maximum likelihood with a
method-of-moments fallback, a mixed distribution for zero-rain windows (the
standard Guttman adjustment), and ``Phi^-1`` for the score. All of it is
inspectable and reproducible from the CSV.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

SPI_WINDOW_MONTHS = 3
SPI_MIN_YEARS = 3
SPI_CLIP = (1e-4, 1 - 1e-4)

# SPI classes, in the order the panel legend lists them.
SPI_CLASSES = (
    ("extremely dry", -9.99, -2.0),
    ("severely dry", -2.0, -1.5),
    ("moderately dry", -1.5, -1.0),
    ("near normal", -1.0, 1.0),
    ("moderately wet", 1.0, 1.5),
    ("severely wet", 1.5, 2.0),
    ("extremely wet", 2.0, 9.99),
)


@dataclass(frozen=True)
class SpiValue:
    """One monthly SPI reading with the context needed to read it."""

    date: pd.Timestamp
    spi: float
    total_mm: float
    reference_n: int

    @property
    def label(self) -> str:
        return classify(self.spi)


def classify(value: float | None) -> str:
    if value is None or not np.isfinite(value):
        return "no data"
    for name, low, high in SPI_CLASSES:
        if low <= value < high:
            return name
    return "extremely wet" if value >= 2 else "extremely dry"


def monthly_totals(daily: pd.DataFrame) -> pd.Series:
    """Monthly precipitation sums, dropping a partial leading month.

    A month that starts mid-way through the record would sum fewer days than
    the reference months and bias every later SPI value, so it is removed
    rather than silently treated as complete.
    """
    df = daily.copy()
    if not pd.api.types.is_datetime64_any_dtype(df["date"]):
        df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date")
    series = df.set_index("date")["PRECTOTCORR"].fillna(0.0).resample("MS").sum()
    first = df["date"].min()
    if first.day > 1:
        series = series[series.index > first.to_period("M").to_timestamp()]
    return series


def _fit_gamma(values: np.ndarray) -> tuple[float, float]:
    """(shape, scale) by MLE, falling back to moments on small samples."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            shape, _loc, scale = stats.gamma.fit(values, floc=0)
            if np.isfinite(shape) and np.isfinite(scale) and shape > 0 and scale > 0:
                return float(shape), float(scale)
        except Exception:  # noqa: BLE001 - fall through to moments
            pass
    mean = float(np.mean(values))
    sd = float(np.std(values, ddof=1)) if len(values) > 1 else 0.0
    if mean <= 0 or sd <= 0:
        raise ValueError("gamma fit needs positive, varying values")
    return (mean / sd) ** 2, sd * sd / mean


def spi(monthly: pd.Series, window: int = SPI_WINDOW_MONTHS,
        min_reference: int = SPI_MIN_YEARS) -> pd.DataFrame:
    """SPI for every month whose ``window``-month total is complete.

    Columns: ``date`` (month start), ``total_mm``, ``spi`` (NaN where the
    reference period is too short or degenerate), ``reference_n``.
    """
    totals = monthly.rolling(window=window, min_periods=window).sum().dropna()
    rows = []
    for end, total in totals.items():
        reference = totals[totals.index.month == end.month]
        positive = reference[reference > 0].to_numpy()
        n_ref = int(len(reference))
        score = float("nan")
        if n_ref >= min_reference and len(positive) >= 2 and np.ptp(positive) > 0:
            try:
                shape, scale = _fit_gamma(positive)
                zero_share = float((reference <= 0).mean())
                if total > 0:
                    p = zero_share + (1.0 - zero_share) * float(
                        stats.gamma.cdf(total, shape, loc=0, scale=scale))
                else:
                    p = zero_share / 2.0
                score = float(stats.norm.ppf(np.clip(p, *SPI_CLIP)))
            except Exception:  # noqa: BLE001 - a degenerate fit is "no data"
                score = float("nan")
        rows.append({
            "date": pd.Timestamp(end),
            "total_mm": float(total),
            "spi": score,
            "reference_n": n_ref,
        })
    return pd.DataFrame(rows, columns=["date", "total_mm", "spi", "reference_n"])


def spi_for_year(frame: pd.DataFrame, year: int) -> pd.DataFrame:
    if frame.empty:
        return frame
    return frame[frame["date"].dt.year == year].reset_index(drop=True)


def spi_at(frame: pd.DataFrame, when: pd.Timestamp) -> SpiValue | None:
    """The reading whose window ends in the same calendar month as ``when``."""
    if frame.empty:
        return None
    match = frame[frame["date"].dt.month == pd.Timestamp(when).month]
    if match.empty:
        return None
    row = match.iloc[0]
    value = float(row["spi"])
    return SpiValue(date=pd.Timestamp(row["date"]), spi=value,
                    total_mm=float(row["total_mm"]), reference_n=int(row["reference_n"]))
