import time
from datetime import datetime

import pandas as pd
import pytest

from agent.charts import ET, DayData, PriceCharts, day_change, downsample, summarize


def _series(points):
    """points: list of ("YYYY-MM-DD HH:MM" in ET, price)."""
    index = pd.DatetimeIndex([pd.Timestamp(t, tz=ET) for t, _ in points])
    return pd.Series([p for _, p in points], index=index)


NOW = datetime(2026, 12, 2, 10, 30, tzinfo=ET)


def test_downsample_keeps_ends_and_drops_invalid():
    values = list(range(1, 201))
    out = downsample(values, 60)
    assert len(out) == 60 and out[0] == 1 and out[-1] == 200
    assert downsample([1.0, None, float("nan"), -2, 3.0]) == [1.0, 3.0]


def test_reference_is_last_price_before_midnight_et():
    s = _series([("2026-12-01 15:55", 10.0), ("2026-12-01 23:55", 11.0),
                 ("2026-12-02 00:00", 12.0), ("2026-12-02 09:30", 13.0)])
    data = summarize(s, NOW)
    assert data.reference == 11.0
    assert data.prices == [12.0, 13.0]


def test_utc_timestamps_are_converted_to_et():
    # 04:30 UTC on Dec 2 is 23:30 ET on Dec 1, so it is still "yesterday".
    index = pd.DatetimeIndex(["2026-12-02 04:30", "2026-12-02 05:30", "2026-12-02 06:00"], tz="UTC")
    data = summarize(pd.Series([100.0, 101.0, 102.0], index=index), NOW)
    assert data.reference == 100.0
    assert data.prices == [101.0, 102.0]


def test_shows_last_session_before_todays_open():
    s = _series([("2026-11-30 15:55", 9.0), ("2026-12-01 09:30", 10.0), ("2026-12-01 15:55", 11.0)])
    data = summarize(s, NOW)
    assert data.reference == 11.0
    assert data.prices == [10.0, 11.0]


def test_day_change():
    assert day_change(100.0, 103.0) == pytest.approx(0.03)
    assert day_change(100.0, 97.0) == pytest.approx(-0.03)
    assert day_change(None, 97.0) is None
    assert day_change(100.0, None) is None


def test_price_charts_loads_in_background_and_uses_live_price():
    charts = PriceCharts(fetch=lambda s: DayData([10.0, 11.0], 10.0))
    assert charts.get("X", 12.0) == ([], None)
    for _ in range(100):
        if charts.get("X")[0]:
            break
        time.sleep(0.01)
    prices, change = charts.get("X", 12.0)
    assert prices == [10.0, 11.0, 12.0]
    assert change == pytest.approx(0.2)


def test_price_charts_survives_fetch_errors():
    def boom(_):
        raise RuntimeError("network down")

    charts = PriceCharts(fetch=boom)
    charts.get("X")
    time.sleep(0.1)
    assert charts.get("X") == ([], None)
