import logging
import os
import pandas as pd
import yfinance as yf

from .config import Config
from .events import bus
from .sentiment_cache import SentimentCache, get_sentiment_cached

log = logging.getLogger("screener")


def fetch_daily(symbol: str, days: int) -> pd.DataFrame:
    df = yf.Ticker(symbol).history(period=f"{days + 10}d", interval="1d", auto_adjust=False)
    return df.tail(days)


def swing_stats(df: pd.DataFrame, threshold: float) -> dict:
    swing = (df["High"] - df["Low"]) / df["Open"]
    return {
        "frequency": float((swing >= threshold).mean()),
        "avg_swing": float(swing.mean()),
        "price": float(df["Close"].iloc[-1]),
        "avg_volume": float(df["Volume"].mean()),
    }


def is_crypto(symbol: str) -> bool:
    return symbol.endswith("-USD")


def screen(cfg: Config, kind: str | None = None, sentiment_cache: SentimentCache | None = None) -> list[tuple[str, dict]]:
    """Return symbols that swing >= threshold often, best first (stocks and/or crypto)."""
    if sentiment_cache is None:
        sentiment_cache = SentimentCache("sentiment_cache.json")
    
    symbols = (cfg.universe if cfg.trade_stocks and kind in (None, "stock") else []) + (
        cfg.crypto_universe if cfg.trade_crypto and kind in (None, "crypto") else [])
    
    log.info("Screening %d symbols", len(symbols))
    
    out = []
    for sym in symbols:
        bus.check_stop()
        asset = "crypto" if is_crypto(sym) else "stock"
        bus.set_current(asset, sym, "Fetching price history")
        try:
            df = fetch_daily(sym, cfg.lookback_days)
            if len(df) < 20:
                bus.emit("denied", asset, sym, "Not enough price history", stage="screen")
                continue
            s = swing_stats(df, cfg.swing_threshold)
        except Exception as e:
            bus.emit("denied", asset, sym, f"Data unavailable: {e}"[:120], stage="screen")
            continue

        metrics = {"frequency": s["frequency"], "avg_swing": s["avg_swing"], "price": s["price"],
                   "avg_volume": s["avg_volume"], "stage": "screen"}
        bus.emit("analyzing", asset, sym, "Checking swing frequency and liquidity", **metrics)
        bus.set_current(asset, sym, "Checking swing frequency and liquidity")

        reason = None
        if s["frequency"] < cfg.min_swing_frequency:
            reason = (f"Swings ≥{cfg.swing_threshold * 100:.0f}% on only "
                      f"{s['frequency'] * 100:.0f}% of days (need {cfg.min_swing_frequency * 100:.0f}%)")
        elif is_crypto(sym):
            if s["avg_volume"] * s["price"] < cfg.min_crypto_volume_usd:
                reason = f"Volume ${s['avg_volume'] * s['price'] / 1e6:.0f}M below ${cfg.min_crypto_volume_usd / 1e6:.0f}M minimum"
        elif s["price"] < cfg.min_price:
            reason = f"Price ${s['price']:.2f} below ${cfg.min_price:.2f} minimum"
        elif s["avg_volume"] < cfg.min_avg_volume:
            reason = f"Avg volume {s['avg_volume'] / 1e6:.1f}M below {cfg.min_avg_volume / 1e6:.1f}M minimum"
        else:
            # For stocks, also check sentiment (cached)
            bus.set_current(asset, sym, "Scoring news sentiment")
            sentiment_data = get_sentiment_cached(sym, sentiment_cache)
            s["sentiment_score"] = sentiment_data["score"]
            s["sentiment_label"] = sentiment_data["label"]
            metrics.update(sentiment_score=s["sentiment_score"], sentiment_label=s["sentiment_label"])
            if sentiment_data["score"] < cfg.min_sentiment_score:
                reason = (f"Sentiment {s['sentiment_label']} ({s['sentiment_score']:.2f}) "
                          f"below {cfg.min_sentiment_score:.2f}")

        if reason:
            bus.emit("denied", asset, sym, reason, **metrics)
        else:
            out.append((sym, s))

    out.sort(key=lambda x: (x[1]["frequency"], x[1]["avg_swing"]), reverse=True)
    stocks = [x for x in out if not is_crypto(x[0])][: cfg.max_candidates]
    crypto = [x for x in out if is_crypto(x[0])][: cfg.max_crypto_candidates]
    
    kept = {sym for sym, _ in stocks + crypto}
    for sym, s in out:
        if sym not in kept:
            bus.emit("denied", "crypto" if is_crypto(sym) else "stock", sym,
                     "Passed screen but outside top candidates", frequency=s["frequency"],
                     price=s["price"], stage="screen")
    bus.set_current("crypto", None)
    bus.set_current("stock", None)

    for sym, s in stocks + crypto:
        if is_crypto(sym):
            log.info("  %s: freq=%.0f%% vol=$%.0f", sym, s['frequency'] * 100, 
                    s['avg_volume'] * s['price'])
        else:
            log.info("  %s: freq=%.0f%% sentiment=%s(%.2f)", sym, s['frequency'] * 100,
                    s['sentiment_label'], s['sentiment_score'])
    
    return stocks + crypto
