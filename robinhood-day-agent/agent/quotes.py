"""Quote details (day range, volume, 52-week range, ...) for the app's symbol details screen."""
import logging
import math
import re
import threading
import time

import yfinance as yf

log = logging.getLogger("quotes")

TTL_SECONDS = 60
SYMBOL_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,14}$")

# response key -> yfinance fast_info attribute
FIELDS = {
    "last_price": "last_price",
    "open": "open",
    "day_high": "day_high",
    "day_low": "day_low",
    "previous_close": "previous_close",
    "volume": "last_volume",
    "avg_volume_10d": "ten_day_average_volume",
    "avg_volume_3m": "three_month_average_volume",
    "year_high": "year_high",
    "year_low": "year_low",
    "year_change_pct": "year_change",
    "market_cap": "market_cap",
    "avg_50d": "fifty_day_average",
    "avg_200d": "two_hundred_day_average",
}


def normalize_symbol(raw: str | None) -> str | None:
    """Upper-cased symbol if it looks like a ticker (e.g. AAPL, BRK.B, BTC-USD), else None."""
    sym = (raw or "").strip().upper()
    return sym if SYMBOL_RE.match(sym) else None


def _number(value) -> float | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def fetch_quote(symbol: str) -> dict:
    info = yf.Ticker(symbol).fast_info
    out = {}
    for key, attr in FIELDS.items():
        try:
            out[key] = _number(getattr(info, attr))
        except Exception:  # yfinance raises for fields a ticker doesn't have
            out[key] = None
    return out


class Quotes:
    def __init__(self, fetch=fetch_quote, ttl: float = TTL_SECONDS):
        self._fetch = fetch
        self._ttl = ttl
        self._lock = threading.Lock()
        self._cache: dict[str, tuple[float, dict]] = {}

    def get(self, symbol: str) -> dict:
        """Cached quote; fetched on demand (outside the lock). On failure returns the last known quote or {}."""
        with self._lock:
            fetched_at, quote = self._cache.get(symbol, (0.0, {}))
        if time.time() - fetched_at < self._ttl:
            return quote
        try:
            quote = self._fetch(symbol)
        except Exception as e:
            log.debug("Quote for %s failed: %s", symbol, e)
            return quote
        with self._lock:
            self._cache[symbol] = (time.time(), quote)
        return quote
