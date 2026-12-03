import math

from agent.quotes import Quotes, normalize_symbol


def test_normalize_symbol():
    assert normalize_symbol(" aapl ") == "AAPL"
    assert normalize_symbol("BTC-USD") == "BTC-USD"
    assert normalize_symbol("brk.b") == "BRK.B"
    for bad in (None, "", "../etc", "A B", "X" * 20, "-USD"):
        assert normalize_symbol(bad) is None


def test_quotes_cached_and_fall_back_on_error():
    calls = []

    def fetch(sym):
        calls.append(sym)
        if len(calls) > 1:
            raise RuntimeError("down")
        return {"open": 1.0}

    q = Quotes(fetch=fetch, ttl=60)
    assert q.get("X") == {"open": 1.0}
    assert q.get("X") == {"open": 1.0}
    assert calls == ["X"]

    q = Quotes(fetch=fetch, ttl=0)
    assert q.get("Y") == {}  # fetch fails (calls already > 1) and nothing cached


def test_server_symbol_detail(monkeypatch):
    import server
    from agent.events import bus

    runner = server.Runner(live=False)
    monkeypatch.setattr(runner.quotes, "get", lambda sym: {"last_price": 110.0, "previous_close": 100.0})
    monkeypatch.setattr(runner.charts, "day", lambda sym, live: ([], None, None))
    monkeypatch.setattr(runner, "snapshot", lambda: {"positions": [], "candidates": [
        {"symbol": "ZZZ", "low": 1.0, "high": 2.0}]})
    bus.prices.pop("ZZZ", None)
    d = runner.symbol_detail("ZZZ")
    assert d["asset"] == "stock" and d["price"] == 110.0
    assert math.isclose(d["day_change_pct"], 0.10)
    assert d["candidate"]["low"] == 1.0 and d["position"] is None
