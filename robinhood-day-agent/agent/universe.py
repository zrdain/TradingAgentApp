"""Dynamic universe management - fetch and update top sentiment stocks daily."""

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from .config import Config
from .sentiment_cache import SentimentCache, get_sentiment_cached
from .screener import fetch_daily, swing_stats, is_crypto

log = logging.getLogger("universe")
ET = ZoneInfo("America/New_York")

# Base universe of popular stocks to consider
POPULAR_STOCKS = [
    # Tech
    "TSLA", "NVDA", "AMD", "COIN", "MARA", "RIOT", "PLTR", "SOFI", "RIVN", "LCID",
    "UPST", "AFRM", "HOOD", "SMCI", "MSTR", "NIO", "GME", "AMC",
    # Popular growth/volatile
    "ARKK", "SOXL", "QQQ", "XLF", "XLK", "LABU", "TQQQ",
    # Crypto adjacent
    "GEVO", "CLSK", "CORZ", "RIOT", "MARA", "COIN",
    # Speculative/high beta
    "SPCE", "RIDE", "WISH", "CLOV", "PLUG", "CBAK",
]

POPULAR_CRYPTO = [
    "BTC-USD", "ETH-USD", "SOL-USD", "DOGE-USD", "ADA-USD",
    "AVAX-USD", "LINK-USD", "SHIB-USD", "XLM-USD", "LTC-USD",
    "PEPE-USD", "BONK-USD", "POL-USD", "ARB-USD", "OP-USD",
]


def analyze_universe_sentiment(sentiment_cache: SentimentCache, 
                               candidates: list[str], 
                               kind: str) -> list[tuple[str, float]]:
    """Analyze sentiment for a list of symbols and return sorted by sentiment score."""
    results = []
    
    for sym in candidates:
        try:
            df = fetch_daily(sym, 45)  # 45-day lookback
            if len(df) < 20:
                continue
            stats = swing_stats(df, 0.05)  # 5% swing threshold
            
            # Get sentiment (cached if available)
            sentiment_data = get_sentiment_cached(sym, sentiment_cache)
            score = sentiment_data["score"]
            
            results.append((sym, score))
        except Exception as e:
            log.debug("%s: failed to analyze (%s)", sym, e)
            continue
    
    # Sort by sentiment score descending
    results.sort(key=lambda x: x[1], reverse=True)
    return results


def update_universe(cfg: Config, sentiment_cache: SentimentCache):
    """Update config universe with top sentiment stocks/crypto for the day."""
    today = datetime.now(ET).date().isoformat()
    
    if cfg.trade_stocks:
        log.info("🔄 Updating stock universe for %s", today)
        stock_results = analyze_universe_sentiment(sentiment_cache, POPULAR_STOCKS, "stock")
        
        if stock_results:
            # Keep top 10 by sentiment, minimum sentiment score of -0.5
            top_stocks = [sym for sym, score in stock_results 
                         if score >= -0.5][:10]
            
            if top_stocks:
                old_universe = cfg.universe
                cfg.universe = top_stocks
                log.info("📈 Updated universe: %s", ", ".join(top_stocks))
                if old_universe != top_stocks:
                    added = set(top_stocks) - set(old_universe)
                    removed = set(old_universe) - set(top_stocks)
                    if added:
                        log.info("   Added: %s", ", ".join(added))
                    if removed:
                        log.info("   Removed: %s", ", ".join(removed))
    
    if cfg.trade_crypto:
        log.info("🔄 Updating crypto universe for %s", today)
        crypto_results = analyze_universe_sentiment(sentiment_cache, POPULAR_CRYPTO, "crypto")
        
        if crypto_results:
            # Keep top 10 by sentiment (crypto doesn't have sentiment threshold, but trending helps)
            top_crypto = [sym for sym, score in crypto_results][:10]
            
            if top_crypto:
                old_crypto = cfg.crypto_universe
                cfg.crypto_universe = top_crypto
                log.info("₿ Updated crypto universe: %s", ", ".join(top_crypto))
                if old_crypto != top_crypto:
                    added = set(top_crypto) - set(old_crypto)
                    removed = set(old_crypto) - set(top_crypto)
                    if added:
                        log.info("   Added: %s", ", ".join(added))
                    if removed:
                        log.info("   Removed: %s", ", ".join(removed))
