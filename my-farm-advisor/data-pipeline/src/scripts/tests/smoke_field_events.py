#!/usr/bin/env python3
"""Offline smoke checks for the field-event rules.

Pure series in, events out — no runtime tree, no network. Each rule gets a
hand-built frame whose expected answer is obvious from the numbers, plus the
guard cases that would otherwise fail quietly (no events, NDVI gap, season
window).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import field_events as fe  # noqa: E402

FAILURES: list[str] = []


def check(name: str, ok: bool) -> None:
    print(f"{'ok' if ok else 'FAIL'}  {name}")
    if not ok:
        FAILURES.append(name)


def daily_frame(t2m: list[float], tmax: list[float], tmin: list[float],
                precip: list[float]) -> pd.DataFrame:
    n = len(t2m)
    return pd.DataFrame({
        "date": pd.date_range("2021-01-01", periods=n, freq="D"),
        "T2M": t2m, "T2M_MAX": tmax, "T2M_MIN": tmin, "PRECTOTCORR": precip,
    })


def main() -> int:
    # --- heavy rain: 3 days over 40 mm, only the 2 wettest kept --------
    precip = [0.0] * 30
    precip[4], precip[9], precip[19] = 41.0, 78.5, 55.6
    tmax = [25.0] * 30
    tmax[12], tmax[13] = 33.7, 32.5
    wx = daily_frame([15.0] * 30, tmax, [5.0] * 30, precip)
    rain = fe.heavy_rain(wx, limit=2)
    check("rain keeps only the wettest two", len(rain) == 2)
    check("rain picks 78.5 and 55.6",
          {round(float(e.value), 1) for e in rain} == {78.5, 55.6})
    check("captions use short dates, not ISO",
          all(re.match(r"^[A-Z][a-z]{2} \d{2}", e.text) for e in rain))
    check("events carry a metric and unit", all(e.metric and e.unit for e in rain))
    check("rain caption states the annual count", "3 days" in rain[0].text)

    # --- hot day: hottest with a count ---------------------------------
    hot = fe.hot_day(daily_frame([20.0] * 30, tmax, [10.0] * 30, [0.0] * 30))
    check("hot day finds the maximum", len(hot) == 1 and "33.7" in hot[0].text)
    check("hot day counts days >= 32", "2 days" in hot[0].text)
    check("hot day silent below threshold",
          fe.hot_day(daily_frame([10.0] * 30, [20.0] * 30, [0.0] * 30, [0.0] * 30)) == [])

    # --- cool spell: >= 5 days inside Apr-Oct --------------------------
    t2m = [15.0] * 300
    for i in range(120, 128):          # Apr 30 -> May 7
        t2m[i] = 8.0
    cool = fe.cool_spells(daily_frame(t2m, [15.0] * 300, [3.0] * 300, [0.0] * 300))
    check("cool spell detected", len(cool) == 1 and "8-day" in cool[0].text)
    winter = [5.0] * 59 + [15.0] * 241      # Jan-Feb cold, outside season
    check("cool spell ignores out-of-season cold",
          fe.cool_spells(daily_frame(winter, [8.0] * 300, [0.0] * 300, [0.0] * 300)) == [])

    # --- frost window ---------------------------------------------------
    tmin = [5.0] * 300
    tmin[110], tmin[111], tmin[240] = -1.0, -2.0, -0.5
    last, first = fe.frost_window(daily_frame([10.0] * 300, [15.0] * 300, tmin, [0.0] * 300))
    check("frost window keeps last spring and first autumn",
          last == pd.Timestamp("2021-04-22") and first == pd.Timestamp("2021-08-29"))

    # --- NDVI steps -----------------------------------------------------
    curve = pd.DataFrame({
        "date": pd.to_datetime(["2021-06-15", "2021-07-05", "2021-08-09", "2021-09-28"]),
        "ndvi": [0.277, 0.477, 0.839, 0.308],
    })
    steps = fe.ndvi_steps(curve, min_delta=0.15, limit_rises=1, limit_dips=1)
    check("largest rise kept", any(e.kind == "ndvi-rise" and "0.36" in e.text for e in steps))
    check("largest dip kept", any(e.kind == "ndvi-dip" and "0.31" in e.text for e in steps))
    gapped = pd.DataFrame({
        "date": pd.to_datetime(["2021-06-15", "2021-07-05", "2021-08-09"]),
        "ndvi": [0.277, float("nan"), 0.839],
    })
    check("a missing scene is never bridged",
          fe.ndvi_steps(gapped) == [])

    # --- assembly --------------------------------------------------------
    events = fe.build_events(wx, curve)
    check("events ordered by date",
          [e.start for e in events] == sorted(e.start for e in events))
    kinds = {e.kind for e in events}
    check("assembly carries every rule family",
          {"rain", "heat", "ndvi-rise", "ndvi-dip"} <= kinds)

    if FAILURES:
        print(f"\n{len(FAILURES)} check(s) failed")
        return 1
    print("\nall field-events smoke checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
