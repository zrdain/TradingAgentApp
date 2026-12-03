from dataclasses import dataclass, field
from datetime import time as dtime


@dataclass
class Config:
    universe: list[str] = field(default_factory=lambda: [
        "TSLA", "NVDA", "AMD", "COIN", "MARA", "RIOT", "PLTR", "SOFI", "RIVN", "LCID",
        "UPST", "AFRM", "HOOD", "SMCI", "MSTR", "NIO", "GME", "AMC",
    ])
    # Crypto uses Yahoo-style "-USD" names; trades crypto_start-23:59 ET and is closed at 23:59
    crypto_universe: list[str] = field(default_factory=lambda: [
        "DOGE-USD", "SHIB-USD", "AVAX-USD", "SOL-USD", "LINK-USD", "ADA-USD",
        "XLM-USD", "LTC-USD", "ETH-USD", "BTC-USD",
    ])
    # All times are ET
    stock_buy_cutoff: dtime = dtime(14, 0)       # no new stock buys at/after this time
    stock_profit_exit: dtime = dtime(15, 45)     # sell open stock positions that are in profit
    crypto_start: dtime = dtime(14, 0)           # crypto trades only from this time until 23:59
    trade_stocks: bool = True
    trade_crypto: bool = True
    min_crypto_volume_usd: float = 50_000_000
    lookback_days: int = 45
    swing_threshold: float = 0.05      # daily (high-low)/open
    min_swing_frequency: float = 0.45  # fraction of days that hit the threshold
    max_candidates: int = 10
    max_crypto_candidates: int = 10
    min_price: float = 2.0
    min_avg_volume: int = 2_000_000

    # Risk controls
    capital_per_trade: float = 500.0   # upper bound; MCP broker also caps at account buying power
    max_daily_loss: float = 100.0
    # Pattern day trader rule: <$25k margin accounts get 3 day trades per rolling 5 trading days.
    # Disabled: set to False to enforce PDT limits on accounts under $25k.
    pdt_limit_enabled: bool = False
    pdt_max_day_trades: int = 3
    max_stock_trades_per_day: int | None = None  # None = unlimited buys per day
    max_crypto_trades_per_day: int | None = None  # None = unlimited
    cooldown_minutes_after_stop: int = 30  # no re-entry on a symbol after a stop-out
    stop_loss_pct: float = 0.03        # hard stop below entry
    min_expected_gain_pct: float = 0.035  # skip if predicted low->high is smaller
    prediction_quantile: float = 0.35  # conservative: below-median swing capture
    prediction_refresh_minutes: int = 10  # re-predict buy/sell levels of approved symbols while trading
    min_sentiment_score: float = -0.5  # min sentiment score to trade (-1.0 to 1.0)

    poll_seconds: int = 30  # a market poll starts this often (sooner if the previous one ran long)
    # Broker per asset class: "mcp" (Robinhood MCP server) or "robin_stocks" (unofficial lib)
    stock_broker: str = "mcp"
    crypto_broker: str = "mcp"
    state_file: str = "state.json"    # persisted positions, cooldowns, caps
    live: bool = True                 # Live trading by default
