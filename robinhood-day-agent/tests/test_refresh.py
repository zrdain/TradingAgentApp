import time

import pandas as pd
import pytest

import agent.trader as trader_mod
from agent.config import Config
from agent.events import bus
from agent.predictor import Prediction
from agent.trader import DayTrader, Position, TradeBudget


class FakeBroker:
    def __init__(self, prices):
        self.prices = prices

    def price(self, sym):
        if isinstance(self.prices[sym], Exception):
            raise self.prices[sym]
        return self.prices[sym]


def _df(swing):
    """Daily bars whose open->low and open->high moves are both `swing`."""
    return pd.DataFrame({"Open": [100.0] * 20, "Low": [100.0 * (1 - swing)] * 20,
                         "High": [100.0 * (1 + swing)] * 20, "Close": [100.0] * 20,
                         "Volume": [1_000_000] * 20})


@pytest.fixture
def make_trader(monkeypatch, tmp_path):
    def make(swings, prices, **cfg):
        monkeypatch.setattr(trader_mod, "fetch_daily", lambda sym, days: _df(swings[sym]))
        t = DayTrader(Config(**cfg), FakeBroker(prices), "stock", TradeBudget(),
                      sentiment_cache=object())
        return t
    bus.reset_run()
    return make


def test_default_minimum_is_3_5_percent():
    assert Config().min_expected_gain_pct == pytest.approx(0.035)


def test_refresh_updates_and_drops_below_minimum(make_trader):
    t = make_trader({"UP": 0.05, "DOWN": 0.005}, {"UP": 50.0, "DOWN": 20.0})
    t.preds = {"UP": Prediction(1.0, 1.1), "DOWN": Prediction(1.0, 1.1)}
    t.refresh_predictions()
    assert set(t.preds) == {"UP"}
    assert t.preds["UP"].low == pytest.approx(50.0 * 0.95)
    assert t.preds["UP"].high == pytest.approx(50.0 * 1.05)
    denied = [e for e in bus.feed if e["kind"] == "denied"]
    assert denied[-1]["symbol"] == "DOWN" and denied[-1]["stage"] == "refresh"


def test_refresh_keeps_held_symbol_even_below_minimum(make_trader):
    t = make_trader({"HELD": 0.005}, {"HELD": 20.0})
    t.preds = {"HELD": Prediction(1.0, 1.1)}
    t.positions = {"HELD": Position("HELD", 1.0, 20.0, 21.0, 19.0)}
    t.refresh_predictions()
    assert "HELD" in t.preds
    assert t.positions["HELD"].target == 21.0  # exit target fixed at entry


def test_refresh_keeps_previous_prediction_on_error(make_trader):
    t = make_trader({"ERR": 0.05}, {"ERR": RuntimeError("quote unavailable")})
    old = Prediction(1.0, 1.1)
    t.preds = {"ERR": old}
    t.refresh_predictions()
    assert t.preds["ERR"] is old


def test_refresh_due_every_interval(make_trader):
    t = make_trader({}, {}, prediction_refresh_minutes=10)
    t.preds = {"X": Prediction(1.0, 1.1)}
    t.preds_refreshed_at = time.time()
    assert not t._refresh_due()
    t.preds_refreshed_at = time.time() - 601
    assert t._refresh_due()
    t.preds = {}
    assert not t._refresh_due()
