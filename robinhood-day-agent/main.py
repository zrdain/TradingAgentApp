import argparse
import logging

from agent.broker import PaperBroker, make_live_broker
from agent.config import Config
from agent.screener import screen, fetch_daily, is_crypto
from agent.sentiment_cache import SentimentCache, get_sentiment_cached
from agent.predictor import predict_range
from agent.trader import run as run_traders

log = logging.getLogger("main")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["screen", "run", "mcp-login", "mcp-tools"])
    ap.add_argument("--paper", action="store_true", help="simulate trades instead of placing REAL orders")
    args = ap.parse_args()
    args.live = not args.paper
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    if args.command == "mcp-login":
        from agent.mcp_client import login
        login()
        print("Logged in; token cached.")
        return
    if args.command == "mcp-tools":
        import json
        from agent.mcp_client import McpClient
        print(json.dumps(McpClient().list_tools(), indent=2))
        return

    cfg = Config(live=args.live, state_file="state_live.json" if args.live else "state_paper.json")
    if args.command == "screen":
        sentiment_cache = SentimentCache("sentiment_cache.json")
        candidates = list(screen(cfg, None, sentiment_cache))
        log.info("Screening complete: %d total candidates passed filters", len(candidates))
        
        stocks_analyzed = []
        crypto_analyzed = []
        rejected_gain = []
        
        for sym, stats in candidates:
            df = fetch_daily(sym, cfg.lookback_days)
            p = predict_range(df, float(__import__("yfinance").Ticker(sym).fast_info.get("last_price", 0)), 
                            cfg.prediction_quantile)
            if p.gain_pct >= cfg.min_expected_gain_pct:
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
                rejected_gain.append(f"{sym}({p.gain_pct*100:.1f}%<{cfg.min_expected_gain_pct*100:.1f}%)")
        
        if rejected_gain:
            log.info("  ❌ Rejected (insufficient gain): %s", ", ".join(rejected_gain))
        
        if stocks_analyzed:
            log.info("📈 Stocks ready to trade: %s", ", ".join(stocks_analyzed))
        if crypto_analyzed:
            log.info("₿ Crypto ready to trade: %s", ", ".join(crypto_analyzed))
        
        log.info("Analysis complete: %d total candidates ready to trade", 
                 len(stocks_analyzed) + len(crypto_analyzed))
        return

    if cfg.live:
        if input("LIVE trading with real money. Type 'I ACCEPT THE RISK': ") != "I ACCEPT THE RISK":
            return
        broker = make_live_broker(cfg)
    else:
        import yfinance as yf
        broker = PaperBroker(lambda s: float(yf.Ticker(s).fast_info["last_price"]))
    run_traders(cfg, broker)


if __name__ == "__main__":
    main()
