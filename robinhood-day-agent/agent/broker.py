import os
import uuid
from typing import Protocol


class Broker(Protocol):
    def price(self, symbol: str) -> float: ...
    def buy(self, symbol: str, dollars: float) -> float: ...   # returns shares
    def sell(self, symbol: str, shares: float) -> float: ...   # returns fill price


class PaperBroker:
    """Simulated fills at the last quoted price."""

    def __init__(self, price_fn):
        self._price = price_fn

    def price(self, symbol):
        return self._price(symbol)

    def buy(self, symbol, dollars):
        return dollars / self._price(symbol)

    def sell(self, symbol, shares):
        return self._price(symbol)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _fmt_qty(q: float) -> str:
    return f"{q:.8f}".rstrip("0").rstrip(".")


class McpBroker:
    """Trades via Robinhood's MCP server using its native tools
    (get_equity_quotes, get_crypto_quotes, place_equity_order, place_crypto_order).
    Uses the single account the server marks agentic_allowed."""

    def __init__(self):
        from .mcp_client import McpClient

        self.client = McpClient()
        accounts = self.client.call("get_accounts", {})["data"]["accounts"]
        agentic = [a for a in accounts if a.get("agentic_allowed")]
        if not agentic:
            raise RuntimeError("No agentic_allowed account available to the MCP server")
        self.account = agentic[0]["account_number"]
        self.rhs_account = agentic[0]["rhs_account_number"]
        setting = self.client.call("get_trade_approval_setting", {"account_number": self.account})
        if setting["data"]["setting"].get("human_must_approve_trades"):
            raise RuntimeError(
                "Trade approvals are ON for this account: every order waits for manual approval "
                "in the Robinhood app, so automated trading cannot work. Turn it off in the app.")

    def price(self, symbol):
        if symbol.endswith("-USD"):
            r = self.client.call("get_crypto_quotes", {"symbols": [symbol]})["data"]["results"][0]
            px = _num(r.get("mark_price")) or _num(r.get("ask_price")) or _num(r.get("bid_price"))
        else:
            q = self.client.call("get_equity_quotes", {"symbols": [symbol]})["data"]["results"][0]["quote"]
            reg, ext = q.get("venue_last_trade_time") or "", q.get("venue_last_non_reg_trade_time") or ""
            use_ext = q.get("last_non_reg_trade_price") and ext > reg
            px = _num(q["last_non_reg_trade_price"] if use_ext else q.get("last_trade_price"))
        if px <= 0:
            raise RuntimeError(f"No usable price for {symbol}")
        return px

    def _place(self, symbol, side, **kw):
        crypto = symbol.endswith("-USD")
        base = {"symbol": symbol, "side": side, "type": "market", "ref_id": uuid.uuid4().hex}
        if crypto:
            res = self.client.call("place_crypto_order", base | {"rhs_account_number": self.rhs_account} | kw)
        else:
            res = self.client.call("place_equity_order", base | {
                "account_number": self.account, "time_in_force": "gfd",
                "market_hours": "regular_hours"} | kw)
        data = res.get("data", {})
        order = data.get("order")
        if not order:
            raise RuntimeError(f"Order not placed (approval required or rejected): {data.get('approval') or res}")
        if order.get("reject_reason"):
            raise RuntimeError(f"Order rejected: {order['reject_reason']}")
        return order

    def _held(self, symbol):
        if symbol.endswith("-USD"):
            rows = self.client.call("get_crypto_positions", {"rhs_account_number": self.rhs_account})["data"]["results"]
            code = symbol[:-4]
            return sum(_num(r["quantity"]) - _num(r.get("quantity_held_for_sell")) for r in rows
                       if r.get("currency") == code)
        rows = self.client.call("get_equity_positions", {"account_number": self.account})["data"]["positions"]
        return sum(_num(r.get("shares_available_for_sells", r["quantity"])) for r in rows
                   if r["symbol"] == symbol)

    def _buying_power(self, crypto: bool) -> float:
        d = self.client.call("get_portfolio", {"account_number": self.account})["data"]
        if crypto and d.get("crypto_buying_power"):
            return _num(d["crypto_buying_power"].get("buying_power"))
        return _num(d["buying_power"]["buying_power"])

    def buy(self, symbol, dollars):
        px = self.price(symbol)
        power = self._buying_power(symbol.endswith("-USD"))
        dollars = min(dollars, int(power * 0.99 * 100) / 100)
        if dollars < 1:
            raise RuntimeError(f"Insufficient buying power (${power:.2f}) to buy {symbol}")
        order = self._place(symbol, "buy", dollar_amount=f"{dollars:.2f}")
        return _num(order.get("cumulative_quantity")) or _num(order.get("quantity")) or dollars / px

    def sell(self, symbol, shares):
        held = self._held(symbol)
        qty = min(shares, held) if held > 0 else shares
        self._place(symbol, "sell", quantity=_fmt_qty(qty))
        return self.price(symbol)


class RobinhoodBroker:
    """Uses the unofficial robin_stocks library. Requires env vars:
    RH_USERNAME, RH_PASSWORD, and optionally RH_TOTP_SECRET."""

    def __init__(self):
        import pyotp
        import robin_stocks.robinhood as rh

        self.rh = rh
        totp = os.environ.get("RH_TOTP_SECRET")
        rh.login(
            os.environ["RH_USERNAME"],
            os.environ["RH_PASSWORD"],
            mfa_code=pyotp.TOTP(totp).now() if totp else None,
        )

    def price(self, symbol):
        if symbol.endswith("-USD"):
            return float(self.rh.crypto.get_crypto_quote(symbol[:-4])["mark_price"])
        return float(self.rh.stocks.get_latest_price(symbol)[0])

    def buy(self, symbol, dollars):
        if symbol.endswith("-USD"):
            r = self.rh.crypto.order_buy_crypto_by_price(symbol[:-4], dollars)
            return float(r.get("quantity") or dollars / self.price(symbol))
        r = self.rh.orders.order_buy_fractional_by_price(symbol, dollars, timeInForce="gfd")
        return float(r.get("quantity") or dollars / self.price(symbol))

    def sell(self, symbol, shares):
        if symbol.endswith("-USD"):
            self.rh.crypto.order_sell_crypto_by_quantity(symbol[:-4], shares)
            return self.price(symbol)
        self.rh.orders.order_sell_fractional_by_quantity(symbol, shares, timeInForce="gfd")
        return self.price(symbol)


class RoutingBroker:
    """Sends crypto symbols (-USD) to one broker and everything else to another."""

    def __init__(self, stock: "Broker", crypto: "Broker"):
        self.stock, self.crypto = stock, crypto

    def _pick(self, symbol):
        return self.crypto if symbol.endswith("-USD") else self.stock

    def price(self, symbol):
        return self._pick(symbol).price(symbol)

    def buy(self, symbol, dollars):
        return self._pick(symbol).buy(symbol, dollars)

    def sell(self, symbol, shares):
        return self._pick(symbol).sell(symbol, shares)


def make_live_broker(cfg) -> "Broker":
    makers = {"mcp": McpBroker, "robin_stocks": RobinhoodBroker}
    for name in (cfg.stock_broker, cfg.crypto_broker):
        if name not in makers:
            raise ValueError(f"Unknown broker {name!r}; choose from {sorted(makers)}")
    cache = {}

    def get(name):
        if name not in cache:
            cache[name] = makers[name]()
        return cache[name]

    return RoutingBroker(
        get(cfg.stock_broker) if cfg.trade_stocks else None,
        get(cfg.crypto_broker) if cfg.trade_crypto else None,
    )
