"""Intraday price charts and day change for the Android app.

The trading "day" starts at midnight US/Eastern: the day change compares the live price with the last
price before midnight ET (the previous close for stocks, the 12:00 AM ET price for crypto).
Data is fetched from yfinance in the background and cached, so serving /state never waits on the network.
"""
import logging
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

log = logging.getLogger("charts")

ET = ZoneInfo("America/New_York")
MAX_POINTS = 60
TTL_SECONDS = 120
RETRY_SECONDS = 60


@dataclass
class DayData:
    prices: list[float] = field(default_factory=list)
    reference: float | None = None  # last price before midnight ET


def _valid(v) -> bool:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return False
    return math.isfinite(f) and f > 0


def downsample(values: list[float], max_points: int = MAX_POINTS) -> list[float]:
    """Drops invalid values and evenly thins the series, always keeping the first and latest points."""
    clean = [float(v) for v in values if _valid(v)]
    if max_points < 2:
        return clean[-1:] if clean and max_points == 1 else []
    if len(clean) <= max_points:
        return clean
    step = (len(clean) - 1) / (max_points - 1)
    return [clean[round(i * step)] for i in range(max_points)]


def et_midnight(now: datetime | None = None) -> datetime:
    now = (now or datetime.now(ET)).astimezone(ET)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def summarize(closes: pd.Series, now: datetime | None = None) -> DayData:
    """Splits timestamped closes at midnight ET into the reference price and today's chart."""
    closes = closes[[_valid(v) for v in closes]]
    if closes.empty:
        return DayData()
    index = pd.DatetimeIndex(closes.index)
    index = index.tz_localize("UTC") if index.tz is None else index
    closes = pd.Series(closes.to_numpy(dtype=float), index=index.tz_convert(ET)).sort_index()
    midnight = pd.Timestamp(et_midnight(now))
    before, today = closes[closes.index < midnight], closes[closes.index >= midnight]
    reference = float(before.iloc[-1]) if not before.empty else None
    if len(today) >= 2:
        prices = today.tolist()
    elif not before.empty:
        # No trading yet today (e.g. stocks before the open or on weekends): show the last session.
        last_day = before.index[-1].date()
        prices = before[[ts.date() == last_day for ts in before.index]].tolist() + today.tolist()
    else:
        prices = today.tolist()
    return DayData(downsample(prices), reference)


def fetch_day(symbol: str) -> DayData:
    # 5 days covers weekends/holidays so stocks still find the previous close.
    df = yf.Ticker(symbol).history(period="5d", interval="5m", auto_adjust=False)
    if df is None or df.empty or "Close" not in df:
        return DayData()
    return summarize(df["Close"])


def day_change(reference: float | None, price: float | None) -> float | None:
    if not _valid(reference) or not _valid(price):
        return None
    return (float(price) - float(reference)) / float(reference)


class PriceCharts:
    def __init__(self, fetch=fetch_day, ttl: float = TTL_SECONDS, workers: int = 4):
        self._fetch = fetch
        self._ttl = ttl
        self._lock = threading.Lock()
        # symbol -> (fetched_at, ET date the data belongs to, data)
        self._cache: dict[str, tuple[float, date, DayData]] = {}
        self._pending: set[str] = set()
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="charts")

    def get(self, symbol: str, live_price: float | None = None) -> tuple[list[float], float | None]:
        """(chart prices, day change fraction); empty/None until first loaded, refreshed in the background."""
        prices, _, change = self.day(symbol, live_price)
        return prices, change

    def day(self, symbol: str, live_price: float | None = None) -> tuple[list[float], float | None, float | None]:
        """(chart prices, last price before midnight ET, day change fraction)."""
        now = time.time()
        today = et_midnight().date()
        with self._lock:
            fetched_at, day, data = self._cache.get(symbol, (0.0, today, DayData()))
            stale = now - fetched_at >= self._ttl or day != today
            if stale and symbol not in self._pending:
                self._pending.add(symbol)
                self._pool.submit(self._load, symbol)
        if day != today:
            data = DayData()  # yesterday's numbers must not be shown as today's change
        prices = data.prices
        if prices and _valid(live_price):
            prices = prices + [float(live_price)]
        current = live_price if _valid(live_price) else (prices[-1] if prices else None)
        return prices, data.reference, day_change(data.reference, current)

    def _load(self, symbol: str):
        today = et_midnight().date()
        try:
            data = self._fetch(symbol)
            fetched_at = time.time()
        except Exception as e:
            log.debug("Price history for %s failed: %s", symbol, e)
            data = None
            fetched_at = time.time() - self._ttl + RETRY_SECONDS
        with self._lock:
            if data is None:
                previous = self._cache.get(symbol)
                data = previous[2] if previous and previous[1] == today else DayData()
            self._cache[symbol] = (fetched_at, today, data)
            self._pending.discard(symbol)
