from dataclasses import dataclass

import pandas as pd


@dataclass
class Prediction:
    low: float
    high: float

    @property
    def gain_pct(self) -> float:
        return (self.high - self.low) / self.low


def predict_range(df: pd.DataFrame, open_price: float, quantile: float = 0.35) -> Prediction:
    """Statistical estimate of today's low/high from historical open-relative extremes.

    Uses a low quantile of historical drops/rallies from the open so targets are
    reached more often than a mean-based estimate. This is a heuristic, not a forecast.
    """
    down = (df["Open"] - df["Low"]) / df["Open"]   # how far below open the low goes
    up = (df["High"] - df["Open"]) / df["Open"]    # how far above open the high goes
    low = open_price * (1 - down.quantile(1 - quantile))  # likely-to-be-touched low
    high = open_price * (1 + up.quantile(quantile))       # likely-to-be-touched high
    return Prediction(low=low, high=high)
