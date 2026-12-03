"""Sentiment cache management."""

import json
import logging
from datetime import datetime, date
from zoneinfo import ZoneInfo

from .sentiment import analyze_sentiment

log = logging.getLogger("sentiment_cache")
ET = ZoneInfo("America/New_York")


class SentimentCache:
    """Cache sentiment scores by day to avoid recalculation within a session."""
    
    def __init__(self, cache_file: str = "sentiment_cache.json"):
        self.cache_file = cache_file
        self.cache = {}
        self.load()
    
    def load(self):
        """Load cache from disk."""
        try:
            with open(self.cache_file) as f:
                self.cache = json.load(f)
        except FileNotFoundError:
            self.cache = {}
    
    def save(self):
        """Save cache to disk."""
        with open(self.cache_file, "w") as f:
            json.dump(self.cache, f)
    
    def get(self, symbol: str) -> dict | None:
        """Get cached sentiment if it's from today, otherwise None."""
        if symbol not in self.cache:
            return None
        
        cached = self.cache[symbol]
        cached_date = cached.get("date")
        today = datetime.now(ET).date().isoformat()
        
        if cached_date != today:
            return None
        
        return {
            "score": cached["score"],
            "label": cached["label"],
        }
    
    def set(self, symbol: str, score: float, label: str):
        """Cache sentiment for today."""
        self.cache[symbol] = {
            "score": score,
            "label": label,
            "date": datetime.now(ET).date().isoformat(),
            "updated_at": datetime.now(ET).isoformat(),
        }
        self.save()


def get_sentiment_cached(symbol: str, cache: SentimentCache) -> dict:
    """Get sentiment from cache or calculate and cache it."""
    cached = cache.get(symbol)
    if cached:
        log.debug("%s: sentiment from cache (%s)", symbol, cached["label"])
        return cached
    
    sentiment = analyze_sentiment(symbol, days=20)
    cache.set(symbol, sentiment.score, sentiment.label)
    log.debug("%s: sentiment calculated and cached (%s)", symbol, sentiment.label)
    return {
        "score": sentiment.score,
        "label": sentiment.label,
    }
