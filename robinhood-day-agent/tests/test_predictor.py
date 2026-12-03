import pandas as pd

from agent.predictor import predict_range
from agent.screener import swing_stats


def _df():
    return pd.DataFrame({
        "Open": [100.0] * 10, "High": [106.0] * 10, "Low": [99.0] * 10,
        "Close": [103.0] * 10, "Volume": [5_000_000] * 10,
    })


def test_predict_range_brackets_open():
    p = predict_range(_df(), 100.0)
    assert p.low < 100 < p.high
    assert p.gain_pct > 0.05


def test_swing_frequency():
    assert swing_stats(_df(), 0.05)["frequency"] == 1.0
