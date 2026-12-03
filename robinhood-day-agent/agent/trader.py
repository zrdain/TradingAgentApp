import json
import logging
import os
import time
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, time as dtime
from zoneinfo import ZoneInfo

import yfinance as yf

from .broker import Broker
from .config import Config
from .events import StopRequested, bus
from .predictor import Prediction, predict_range
from .screener import fetch_daily, screen
from .sentiment_cache import SentimentCache
from .universe import update_universe

log = logging.getLogger("trader")
ET = ZoneInfo("America/New_York")
CRYPTO_CLOSE = dtime(23, 59)
ERROR_BACKOFF_SECONDS = 300


@dataclass
class Position:
    symbol: str
    shares: float
    entry: float
    target: float
    stop: float


def market_open(now: datetime) -> bool:
    return now.weekday() < 5 and dtime(9, 30) <= now.time() < dtime(15, 55)


class TradeBudget:
    """Daily buy count for one trader."""

    def __init__(self):
        self.day = None
        self.trades = 0

    def roll(self, today: date):
        if today != self.day:
            self.day, self.trades = today, 0


class DayTrader:
    def to_dict(self) -> dict:
        return {
            "session": [self.session[0], self.session[1].isoformat()] if self.session else None,
            "pnl": self.pnl,
            "trades": self.budget.trades,
            "trade_day": self.budget.day.isoformat() if self.budget.day else None,
            "cooldown_until": self.cooldown_until,
            "day_trade_dates": self.day_trade_dates,
            "last_bought_symbol": self.last_bought_symbol,
            "positions": {k: asdict(v) for k, v in self.positions.items()},
            "preds": {k: {"low": v.low, "high": v.high} for k, v in self.preds.items()},
        }

    def load_dict(self, d: dict):
        if d.get("session"):
            self.session = (d["session"][0], date.fromisoformat(d["session"][1]))
        self.pnl = d.get("pnl", 0.0)
        self.budget.trades = d.get("trades", 0)
        if d.get("trade_day"):
            self.budget.day = date.fromisoformat(d["trade_day"])
        self.cooldown_until = d.get("cooldown_until", {})
        self.day_trade_dates = d.get("day_trade_dates", [])
        self.last_bought_symbol = d.get("last_bought_symbol")
        self.positions = {k: Position(**v) for k, v in d.get("positions", {}).items()}
        self.preds = {k: Prediction(**v) for k, v in d.get("preds", {}).items()}

    def __init__(self, cfg: Config, broker: Broker, kind: str, budget: "TradeBudget", 
                 sentiment_cache: SentimentCache | None = None):
        self.cfg, self.broker, self.kind, self.budget = cfg, broker, kind, budget
        self.sentiment_cache = sentiment_cache or SentimentCache("sentiment_cache.json")
        self.positions: dict[str, Position] = {}
        self.pnl = 0.0
        self.preds: dict[str, Prediction] = {}
        self.session = None
        self.day_trade_dates: list[str] = []  # ET dates of stock day trades (PDT window)
        self.cooldown_until: dict[str, float] = {}
        self.last_bought_symbol: str | None = None  # prevent consecutive buys of same symbol
        self.preds_refreshed_at = 0.0  # 0 = never (e.g. restored from disk): refresh on next active tick

    def prepare(self, kind: str | None = None):
        self.preds.clear()
        self.preds_refreshed_at = time.time()
        candidates = list(screen(self.cfg, kind, self.sentiment_cache))
        log.info("Screening complete: %d %s candidates passed filters", 
                 len(candidates), kind or "total")
        
        stocks_analyzed = []
        crypto_analyzed = []
        rejected_gain = []
        
        for sym, stats in candidates:
            bus.check_stop()
            bus.set_current(self.kind, sym, "Predicting today's low/high")
            bus.emit("analyzing", self.kind, sym, "Predicting today's low/high",
                     frequency=stats["frequency"], price=stats["price"], stage="predict")
            df = fetch_daily(sym, self.cfg.lookback_days)
            p = predict_range(df, self.broker.price(sym), self.cfg.prediction_quantile)
            metrics = {"frequency": stats["frequency"], "avg_swing": stats["avg_swing"],
                       "avg_volume": stats.get("avg_volume"),
                       "price": stats["price"], "low": p.low, "high": p.high,
                       "gain_pct": p.gain_pct, "stage": "predict"}
            if "sentiment_score" in stats:
                metrics.update(sentiment_score=stats["sentiment_score"],
                               sentiment_label=stats["sentiment_label"])
            if p.gain_pct >= self.cfg.min_expected_gain_pct:
                self.preds[sym] = p
                bus.emit("approved", self.kind, sym,
                         f"Expected gain {p.gain_pct * 100:.1f}% (buy ≤ ${p.low:.2f}, sell ≥ ${p.high:.2f})",
                         **metrics)
                
                # Track for logging
                if sym.endswith("-USD"):
                    crypto_analyzed.append(sym)
                else:
                    stocks_analyzed.append(f"{sym}({stats['sentiment_label']})")
                
                if "sentiment_score" in stats:
                    log.info("  %s: freq=%.0f%% sentiment=%s(%.2f) low=%.2f high=%.2f gain=%.2f%%",
                             sym, stats["frequency"] * 100, stats['sentiment_label'], 
                             stats['sentiment_score'], p.low, p.high, p.gain_pct * 100)
                else:
                    log.info("  %s: freq=%.0f%% low=%.2f high=%.2f gain=%.2f%%",
                             sym, stats["frequency"] * 100, p.low, p.high, p.gain_pct * 100)
            else:
                bus.emit("denied", self.kind, sym,
                         f"Expected gain {p.gain_pct * 100:.1f}% below "
                         f"{self.cfg.min_expected_gain_pct * 100:.1f}% minimum", **metrics)
                rejected_gain.append(f"{sym}({p.gain_pct*100:.1f}%<{self.cfg.min_expected_gain_pct*100:.1f}%)")
        
        bus.set_current(self.kind, None)
        if rejected_gain:
            log.info("  ❌ Rejected (insufficient gain): %s", ", ".join(rejected_gain))
        
        if stocks_analyzed:
            log.info("📈 Stocks ready to trade: %s", ", ".join(stocks_analyzed))
        if crypto_analyzed:
            log.info("₿ Crypto ready to trade: %s", ", ".join(crypto_analyzed))
        
        log.info("Analysis complete: %d %s candidates ready to trade", 
                 len(self.preds), kind or "total")

    def _refresh_due(self) -> bool:
        interval = self.cfg.prediction_refresh_minutes * 60
        return bool(self.preds) and interval > 0 and time.time() - self.preds_refreshed_at >= interval

    def refresh_predictions(self):
        """Re-predicts buy/sell levels of approved symbols from the latest data.

        Symbols whose expected gain falls below the minimum are dropped unless a position is open
        (its exit target was fixed at entry). If a symbol can't be refreshed, its previous levels are kept.
        """
        updated, dropped, failed = 0, [], 0
        for sym, old in list(self.preds.items()):
            bus.check_stop()
            bus.set_current(self.kind, sym, "Refreshing expected gain")
            try:
                df = fetch_daily(sym, self.cfg.lookback_days)
                if df.empty:
                    raise ValueError("no price history")
                p = predict_range(df, self.broker.price(sym), self.cfg.prediction_quantile)
                if not (p.low > 0 and p.high > 0):
                    raise ValueError("invalid prediction")
            except StopRequested:
                raise
            except Exception as e:
                failed += 1
                log.warning("Refresh %s failed, keeping previous prediction: %s", sym, e)
                continue
            if p.gain_pct < self.cfg.min_expected_gain_pct and sym not in self.positions:
                del self.preds[sym]
                dropped.append(sym)
                bus.emit("denied", self.kind, sym,
                         f"Refresh: expected gain {p.gain_pct * 100:.1f}% below "
                         f"{self.cfg.min_expected_gain_pct * 100:.1f}% minimum (was {old.gain_pct * 100:.1f}%)",
                         low=p.low, high=p.high, gain_pct=p.gain_pct, stage="refresh")
                continue
            self.preds[sym] = p
            updated += 1
            log.info("  refreshed %s: low=%.4f high=%.4f gain=%.2f%% (was %.2f%%)",
                     sym, p.low, p.high, p.gain_pct * 100, old.gain_pct * 100)
        bus.set_current(self.kind, None)
        self.preds_refreshed_at = time.time()
        summary = f"Refreshed expected gains: {updated} updated, {len(dropped)} dropped"
        if failed:
            summary += f", {failed} unchanged (data unavailable)"
        log.info("%s %s", self.kind, summary)
        bus.emit("info", self.kind, None, summary)

    def day_trades_used(self, today: date) -> int:
        """Day trades in the rolling 5-trading-day window ending today (holidays ignored)."""
        start, left = today, 4
        while left:
            start -= timedelta(days=1)
            if start.weekday() < 5:
                left -= 1
        self.day_trade_dates = [d for d in self.day_trade_dates if date.fromisoformat(d) >= start]
        return len(self.day_trade_dates)

    def _pdt_blocked(self) -> bool:
        if self.kind != "stock" or not self.cfg.pdt_limit_enabled:
            return False
        return self.day_trades_used(datetime.now(ET).date()) >= self.cfg.pdt_max_day_trades

    def _sp500_down(self) -> bool:
        """Check if S&P 500 (SPY) is down on the current trading day."""
        try:
            df = yf.Ticker("SPY").history(period="2d", interval="1d", auto_adjust=False)
            if len(df) < 1:
                return False
            today = df.iloc[-1]
            return today["Close"] < today["Open"]
        except Exception:
            return False

    def _can_buy_stock(self) -> bool:
        """Stocks cannot be bought if S&P 500 is down."""
        if self.kind != "stock":
            return True
        is_down = self._sp500_down()
        if is_down:
            log.info("S&P 500 is down - skipping stock buys")
        return not is_down

    def _under_trade_cap(self) -> bool:
        cap = (self.cfg.max_crypto_trades_per_day if self.kind == "crypto"
               else self.cfg.max_stock_trades_per_day)
        if self._pdt_blocked():
            return False
        return cap is None or self.budget.trades < cap

    def _not_last_bought(self, symbol: str) -> bool:
        """Prevent buying the same symbol twice in a row."""
        return symbol != self.last_bought_symbol

    def _entries_allowed(self) -> bool:
        if self.kind != "stock":
            return True
        return datetime.now(ET).time() < self.cfg.stock_buy_cutoff

    def can_trade(self) -> bool:
        return self._entries_allowed() and self.pnl > -self.cfg.max_daily_loss and self._under_trade_cap() and self._can_buy_stock()

    def step(self, now: datetime):
        if not self.preds:
            log.info("No candidates available for %s trading", self.kind)
            return
        log.info("Checking %d %s candidates for entry signals", len(self.preds), self.kind)
        for sym, p in list(self.preds.items()):
            bus.check_stop()
            try:
                self._step_symbol(sym, p)
            except StopRequested:
                raise
            except Exception as e:
                log.error("%s: %s", sym, e)
                bus.emit("error", self.kind, sym, str(e)[:200], dedupe_ttl=300)
                if sym not in self.positions:
                    self.cooldown_until[sym] = time.time() + ERROR_BACKOFF_SECONDS

    def _step_symbol(self, sym: str, p: Prediction):
        bus.set_current(self.kind, sym, "Watching price")
        px = self.broker.price(sym)
        bus.prices[sym] = px
        pos = self.positions.get(sym)
        if pos:
            if px >= pos.target or px <= pos.stop:
                if px <= pos.stop:
                    self.cooldown_until[sym] = (
                        time.time() + self.cfg.cooldown_minutes_after_stop * 60)
                self._close(pos, px, "Target reached" if px >= pos.target else "Stop-loss hit")
        elif px > p.low * 1.002:
            pass  # waiting for price to fall to the predicted low
        elif (self.can_trade() and time.time() >= self.cooldown_until.get(sym, 0)
              and self._not_last_bought(sym)):
            bus.set_current(self.kind, sym, "Placing buy order")
            shares = self.broker.buy(sym, self.cfg.capital_per_trade)
            self.budget.trades += 1
            self.last_bought_symbol = sym
            if self.kind == "stock":
                day_trades_count = self.day_trades_used(datetime.now(ET).date())
                self.day_trade_dates.append(datetime.now(ET).date().isoformat())
                log.info("BUY %s %.4f @ %.2f target %.2f (day trades: %d/%d)", 
                         sym, shares, px, p.high, day_trades_count + 1, self.cfg.pdt_max_day_trades)
            else:
                log.info("BUY %s %.4f @ %.2f target %.2f", sym, shares, px, p.high)
            self.positions[sym] = Position(
                sym, shares, px, p.high, px * (1 - self.cfg.stop_loss_pct))
            bus.emit("buy", self.kind, sym, f"Bought {shares:.4f} @ ${px:.2f}", price=px,
                     shares=shares, dollars=shares * px, target=p.high,
                     stop=self.positions[sym].stop)
        else:
            self._deny_entry(sym, px, p)

    def _deny_entry(self, sym: str, px: float, p: Prediction):
        """Price hit the buy zone but a guard blocked the entry; publish why."""
        if self.pnl <= -self.cfg.max_daily_loss:
            reason = f"Daily loss limit reached (${self.pnl:.2f})"
            log.info("Daily loss limit reached (%.2f) - no more buys today", self.pnl)
        elif not self._under_trade_cap():
            reason = "Trade cap or day-trade limit reached"
            log.info("Trade cap reached - no more buys today")
        elif not self._entries_allowed():
            reason = f"No new stock buys after {self.cfg.stock_buy_cutoff:%H:%M} ET"
        elif not self._can_buy_stock():
            reason = "S&P 500 is down - stock buys paused"
        elif time.time() < self.cooldown_until.get(sym, 0):
            reason = "Cooling down after a recent stop-out or error"
        elif not self._not_last_bought(sym):
            reason = "Same symbol was just bought"
        else:
            return
        bus.emit("denied", self.kind, sym, f"Buy blocked: {reason}", dedupe_ttl=600,
                 price=px, low=p.low, high=p.high, stage="entry")

    def _close(self, pos: Position, px: float, reason: str = "Closed"):
        fill = self.broker.sell(pos.symbol, pos.shares)
        profit = (fill - pos.entry) * pos.shares
        self.pnl += profit
        del self.positions[pos.symbol]
        log.info("SELL %s @ %.2f | day PnL %.2f", pos.symbol, fill, self.pnl)
        bus.emit("sell", self.kind, pos.symbol, f"{reason}: sold @ ${fill:.2f}", price=fill,
                 entry=pos.entry, shares=pos.shares, dollars=fill * pos.shares, pnl=profit,
                 pnl_pct=(fill - pos.entry) / pos.entry, day_pnl=self.pnl, reason=reason)

    def flatten(self, reason: str = "Flattened"):
        for pos in list(self.positions.values()):
            self._close(pos, self.broker.price(pos.symbol), reason)

    def _active(self, now: datetime) -> bool:
        if self.kind == "crypto":
            return self.cfg.crypto_start <= now.time() < CRYPTO_CLOSE
        return market_open(now)

    def _take_profits(self):
        for pos in list(self.positions.values()):
            px = self.broker.price(pos.symbol)
            if px > pos.entry:
                self._close(pos, px, "Pre-close profit exit")

    def _session(self, now: datetime):
        return (self.kind, now.date())

    def tick(self, now: datetime):
        is_active = self._active(now)
        session = self._session(now)
        
        # On first run or new session, always do analysis
        if self.session is None or session != self.session:
            self.session = session
            if self.positions:
                log.info("New %s session starting - flattening %d positions", 
                        self.kind, len(self.positions))
                self.flatten("New session")
            self.pnl = 0.0
            self.last_bought_symbol = None  # reset for new session
            bus.set_phase(self.kind, "screening", "Screening the universe")
            log.info("🔍 Starting %s analysis (%s)", self.kind.upper(), now.strftime("%Y-%m-%d %H:%M:%S"))
            # Update universe with top sentiment stocks/crypto
            if self.kind == "stock":
                update_universe(self.cfg, self.sentiment_cache)
            try:
                self.prepare(self.kind)
            except StopRequested:
                self.session = None  # incomplete analysis: redo on next start
                raise
        
        # During market hours, check for trades
        if is_active:
            if self._refresh_due():
                bus.set_phase(self.kind, "trading", "Refreshing expected gains")
                self.refresh_predictions()
            if self.preds:
                bus.set_phase(self.kind, "trading",
                              f"Watching {len(self.preds)} approved symbols")
            else:
                bus.set_phase(self.kind, "idle", "No approved candidates today")
            if self.kind == "stock" and now.time() >= self.cfg.stock_profit_exit:
                self._take_profits()
            self.step(now)
            bus.set_current(self.kind, None)
        # Outside market hours, flatten positions
        elif self.positions:
            log.info("Market closed - flattening %d %s positions", 
                    len(self.positions), self.kind)
            self.flatten("Market close")
        else:
            bus.set_phase(self.kind, "closed", "Market closed - waiting for next session")


def run(cfg: Config, broker: Broker, stop=None):
    sentiment_cache = SentimentCache("sentiment_cache.json")
    
    traders = []
    if cfg.trade_stocks:
        traders.append(DayTrader(cfg, broker, "stock", TradeBudget(), sentiment_cache))
    if cfg.trade_crypto:
        traders.append(DayTrader(cfg, broker, "crypto", TradeBudget(), sentiment_cache))
    
    stop = stop or bus.stop_event
    bus.traders = traders
    log.info("Starting trader with %s trading (%s positions saved)", 
             "stock+crypto" if cfg.trade_stocks and cfg.trade_crypto else 
             ("stocks" if cfg.trade_stocks else "crypto"),
             cfg.state_file)
    
    state = {}
    if os.path.exists(cfg.state_file):
        with open(cfg.state_file) as f:
            state = json.load(f)
        for t in traders:
            t.load_dict(state.get(t.kind, {}))
        total_positions = sum(len(t.positions) for t in traders)
        if total_positions:
            log.info("Restored %d open positions from previous session", total_positions)
    
    log.info("Market poll interval: %d seconds", cfg.poll_seconds)
    
    def save():
        tmp = cfg.state_file + ".tmp"
        with open(tmp, "w") as f:
            json.dump({t.kind: t.to_dict() for t in traders}, f)
        os.replace(tmp, cfg.state_file)

    while not stop.is_set():
        started = time.monotonic()
        now = datetime.now(ET)
        try:
            for t in traders:
                t.budget.roll(now.date())
            for t in traders:
                t.tick(now)
        except StopRequested:
            save()
            break
        save()
        # Fixed cadence: time spent polling counts toward the interval.
        stop.wait(max(0.0, cfg.poll_seconds - (time.monotonic() - started)))

    if bus.flatten_on_stop:
        for t in traders:
            t.flatten("Stopped by user")
    save()
    log.info("Trader stopped")
