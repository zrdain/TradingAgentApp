# Robinhood Day-Trading Agent

Screens volatile stocks (≥5% intraday range on most days), predicts today's low/high from
history, buys near the predicted low, sells at the predicted high, with a stop-loss,
daily loss cap, trade cap, and forced flat before close.

## Setup and run

Python 3.10 or newer is required. Create a separate `.venv` for each operating system;
virtual environments are not portable between Windows, macOS, Linux, or WSL.
Run the setup commands from this directory.

**macOS and Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./run.sh screen          # list candidates
./run.sh run --paper     # PAPER trading (simulated)
./run.sh mcp-login       # OAuth in browser for https://agent.robinhood.com/mcp/trading
./run.sh mcp-tools       # list the server's tools
./run.sh run             # LIVE, real orders (asks for confirmation)
.venv/bin/python -m pytest
.venv/bin/python server.py --paper
```

**Windows** (Command Prompt or PowerShell)

```bat
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\run.bat screen
.\run.bat run --paper
.\run.bat mcp-login
.\run.bat mcp-tools
.\run.bat run
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe server.py --paper
```

Use `./run.sh` on macOS/Linux and `.\run.bat` on Windows; the launchers do not
detect the operating system. Each uses its local virtual environment, forwards all
arguments, and can be started from another directory. If the Windows Python launcher
`py` is unavailable, use `python -m venv .venv` instead.

The HTTPS server for the Android app creates a self-signed certificate in `certs/`
and requires `openssl` on `PATH`. Omit `--paper` to start it in **LIVE** mode; the
server does not ask for confirmation. The command-line trader's brokers are set by
`stock_broker` / `crypto_broker` in `agent/config.py` (`mcp` by default;
`robin_stocks` needs `RH_USERNAME` / `RH_PASSWORD` and optionally `RH_TOTP_SECRET`).

## Crypto
Stocks trade 9:30am–3:55pm ET, with no new buys after 2:00pm ET (`stock_buy_cutoff`); open positions in profit are sold from 3:45pm ET (`stock_profit_exit`) and everything is closed out by 3:55pm. Crypto (`crypto_universe`,
Yahoo-style `BTC-USD` names) trades 14:00–23:59 ET every day (`crypto_start`), concurrently with stocks, and is
closed at 23:59. Stocks and crypto track their own daily loss/trade caps. Market holidays are
not detected. Toggle with `trade_stocks` / `trade_crypto`. The MCP broker uses the account the server marks
`agentic_allowed` and requires trade approvals to be OFF in the Robinhood app.

## Predictions and polling
Each session, screened symbols are approved only if the predicted low→high gain is at least 3.5%
(`min_expected_gain_pct`). While trading, every 10 minutes (`prediction_refresh_minutes`) the buy/sell levels of
approved symbols are re-predicted from the latest data; symbols that fall below the minimum are dropped unless a
position is open. Prices are polled every 30 seconds (`poll_seconds`).

## Read before going live
- No method reliably predicts daily lows/highs. This heuristic can and will lose money.
- Robinhood has no official stock-trading API; `robin_stocks` is unofficial and may
  violate Robinhood's ToS or break. Accounts under $25k are limited by the pattern day trader rule.
- Paper trade for weeks first. Tune `agent/config.py`. Never use money you can't lose.
