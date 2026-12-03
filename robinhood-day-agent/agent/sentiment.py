"""Sentiment analysis for stocks based on recent price action and market data."""

from dataclasses import dataclass
import pandas as pd
import yfinance as yf


@dataclass
class Sentiment:
    score: float  # -1.0 (very bearish) to 1.0 (very bullish)
    label: str    # "very_bearish", "bearish", "neutral", "bullish", "very_bullish"
    factors: dict  # breakdown of factors contributing to sentiment

    @staticmethod
    def from_score(score: float, factors: dict) -> "Sentiment":
        if score <= -0.6:
            label = "very_bearish"
        elif score <= -0.2:
            label = "bearish"
        elif score < 0.2:
            label = "neutral"
        elif score < 0.6:
            label = "bullish"
        else:
            label = "very_bullish"
        return Sentiment(score=score, label=label, factors=factors)


def analyze_sentiment(symbol: str, days: int = 20) -> Sentiment:
    """Analyze sentiment for a stock based on recent price action.
    
    Factors considered:
    - Price trend over recent days (RSI-like momentum)
    - Recent volatility vs historical
    - Volume trend
    - Price vs key moving averages
    """
    try:
        df = yf.Ticker(symbol).history(period=f"{days + 50}d", interval="1d", auto_adjust=False)
        if len(df) < 20:
            return Sentiment.from_score(0.0, {"reason": "insufficient_data"})
        
        df = df.tail(days)
        factors = {}
        
        # 1. Price momentum: how many days closed higher than previous
        price_changes = df["Close"].diff()
        up_days = (price_changes > 0).sum()
        down_days = (price_changes < 0).sum()
        momentum = (up_days - down_days) / (up_days + down_days + 1) if (up_days + down_days) > 0 else 0
        factors["momentum"] = momentum
        
        # 2. Volume trend: recent volume vs average
        recent_vol = df["Volume"].iloc[-5:].mean()
        avg_vol = df["Volume"].mean()
        vol_ratio = recent_vol / avg_vol if avg_vol > 0 else 1.0
        volume_sentiment = 0.3 * (vol_ratio - 1.0) if vol_ratio < 2.0 else 0.3
        factors["volume_ratio"] = vol_ratio
        factors["volume_sentiment"] = volume_sentiment
        
        # 3. Recent close position (RSI-like): where is the recent close relative to recent range
        recent_high = df["High"].iloc[-10:].max()
        recent_low = df["Low"].iloc[-10:].min()
        recent_close = df["Close"].iloc[-1]
        rsi_like = (recent_close - recent_low) / (recent_high - recent_low) if recent_high > recent_low else 0.5
        rsi_sentiment = (rsi_like - 0.5) * 2  # normalize to [-1, 1]
        factors["rsi_like"] = rsi_like
        factors["rsi_sentiment"] = rsi_sentiment
        
        # 4. Volatility: higher volatility = higher risk but potentially higher opportunity
        returns = df["Close"].pct_change()
        volatility = returns.std()
        # Modest positive sentiment for elevated volatility (more opportunity)
        vol_opp = min(volatility * 2, 0.3) if volatility > 0 else 0
        factors["volatility"] = volatility
        factors["volatility_opportunity"] = vol_opp
        
        # 5. Recent close above key moving averages
        ma20 = df["Close"].rolling(20).mean().iloc[-1]
        ma50 = df["Close"].rolling(50).mean().iloc[-1]
        above_ma20 = 1.0 if recent_close > ma20 else -0.3
        above_ma50 = 0.5 if recent_close > ma50 else -0.2
        factors["above_ma20"] = above_ma20
        factors["above_ma50"] = above_ma50
        
        # Combine factors with weights
        combined_score = (
            momentum * 0.35 +
            rsi_sentiment * 0.25 +
            volume_sentiment * 0.15 +
            vol_opp * 0.15 +
            above_ma20 * 0.05 +
            above_ma50 * 0.05
        )
        
        # Clamp to [-1, 1]
        final_score = max(-1.0, min(1.0, combined_score))
        
        return Sentiment.from_score(final_score, factors)
    
    except Exception as e:
        return Sentiment.from_score(0.0, {"error": str(e)})
