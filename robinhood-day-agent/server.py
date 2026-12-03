"""HTTP control/monitoring server for the Android app (stdlib only).

    python server.py                 # LIVE trading: REAL orders (logs a warning at startup, no confirmation)
    python server.py --paper         # simulated trading

Every request needs `Authorization: Bearer <token>`. Set AGENT_TOKEN, or a random one is
printed at startup.

    GET  /state                      live status, positions, candidates (each with an intraday `chart`
                                     price list and `day_change_pct` since midnight ET), recent activity
    GET  /history?kind=&limit=&before=   persisted approved/denied/buy/sell/error events
    GET  /symbol?symbol=AAPL         details screen: quote, chart, day change, position, prediction, events
    POST /start
    POST /stop   {"flatten": bool}   flatten=true sells open positions before stopping
"""
import argparse
import hashlib
import hmac
import json
import logging
import os
import secrets
import ssl
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from agent.charts import PriceCharts, day_change
from agent.config import Config
from agent.events import bus
from agent.quotes import Quotes, normalize_symbol
from agent.trader import run as run_traders

log = logging.getLogger("server")


class Runner:
    def __init__(self, live: bool):
        self.live = live
        self.cfg = Config(live=live, state_file="state_live.json" if live else "state_paper.json")
        self.thread: threading.Thread | None = None
        self.started_at: float | None = None
        self.error: str | None = None
        self.charts = PriceCharts()
        self.quotes = Quotes()
        self._lock = threading.Lock()

    @property
    def running(self) -> bool:
        return bool(self.thread and self.thread.is_alive())

    def start(self) -> bool:
        with self._lock:
            if self.running:
                return False
            bus.reset_run()
            self.error = None
            self.started_at = time.time()
            self.thread = threading.Thread(target=self._main, daemon=True, name="agent")
            self.thread.start()
            return True

    def stop(self, flatten: bool) -> bool:
        with self._lock:
            if not self.running:
                return False
            bus.flatten_on_stop = flatten
            bus.stop_event.set()
            return True

    def _broker(self):
        if self.live:
            from agent.broker import make_live_broker
            return make_live_broker(self.cfg)
        import yfinance as yf
        from agent.broker import PaperBroker
        return PaperBroker(lambda s: float(yf.Ticker(s).fast_info["last_price"]))

    def _main(self):
        try:
            bus.emit("info", "system", None, "Agent started")
            if self.cfg.trade_stocks:
                bus.set_phase("stock", "starting", "Starting up")
            if self.cfg.trade_crypto:
                bus.set_phase("crypto", "starting", "Starting up")
            run_traders(self.cfg, self._broker())
            bus.emit("info", "system", None, "Agent stopped")
        except Exception as e:
            log.exception("Agent crashed")
            self.error = str(e)[:300]
            bus.emit("error", "system", None, f"Agent crashed: {self.error}")
        finally:
            for asset in list(bus.phases):
                bus.set_phase(asset, "stopped", "Stopped")
            bus.current.clear()

    def symbol_detail(self, sym: str) -> dict:
        """Everything the app's details screen shows for one symbol."""
        snap = self.snapshot()
        position = next((p for p in snap["positions"] if p["symbol"] == sym), None)
        candidate = next((c for c in snap["candidates"] if c["symbol"] == sym), None)
        quote = self.quotes.get(sym)
        live = bus.prices.get(sym) or quote.get("last_price")
        chart, reference, change = self.charts.day(sym, live)
        if change is None:
            # Chart data still loading: fall back to the quote's previous close.
            reference = reference or quote.get("previous_close")
            change = day_change(reference, live)
        events = [e for e in reversed(list(bus.history)) if e.get("symbol") == sym][:30]
        return {
            "symbol": sym,
            "asset": "crypto" if sym.endswith("-USD") else "stock",
            "price": live,
            "day_change_pct": change,
            "day_reference": reference,
            "chart": chart,
            "quote": quote,
            "position": position,
            "candidate": candidate,
            "events": events,
            "server_time": time.time(),
        }

    def snapshot(self) -> dict:
        traders = list(bus.traders)
        positions, pnl, trades, candidates = [], {}, {}, []
        if traders:
            sources = [(t.kind, t.to_dict()) for t in traders]
        else:
            try:
                with open(self.cfg.state_file) as f:
                    sources = list(json.load(f).items())
            except (OSError, ValueError):
                sources = []
        for kind, d in sources:
            pnl[kind] = d.get("pnl", 0.0)
            trades[kind] = d.get("trades", 0)
            for sym, p in d.get("positions", {}).items():
                px = bus.prices.get(sym, p["entry"])
                chart, change = self.charts.get(sym, bus.prices.get(sym))
                positions.append({
                    "symbol": sym, "asset": kind, "shares": p["shares"], "entry": p["entry"],
                    "target": p["target"], "stop": p["stop"], "price": px,
                    "unrealized": (px - p["entry"]) * p["shares"],
                    "unrealized_pct": (px - p["entry"]) / p["entry"],
                    "chart": chart, "day_change_pct": change})
            for sym, p in d.get("preds", {}).items():
                chart, change = self.charts.get(sym, bus.prices.get(sym))
                candidates.append({
                    "symbol": sym, "asset": kind, "low": p["low"], "high": p["high"],
                    "gain_pct": (p["high"] - p["low"]) / p["low"],
                    "price": bus.prices.get(sym), "held": sym in d.get("positions", {}),
                    "chart": chart, "day_change_pct": change})
        running = self.running
        return {
            "running": running,
            "stopping": running and bus.stop_event.is_set(),
            "mode": "live" if self.live else "paper",
            "started_at": self.started_at if running else None,
            "server_time": time.time(),
            "error": self.error,
            "phases": dict(bus.phases),
            "current": dict(bus.current),
            "pnl": pnl,
            "trades": trades,
            "positions": positions,
            "candidates": candidates,
            "feed": list(bus.feed)[-80:][::-1],
        }


def make_handler(runner: Runner, token: str):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            log.debug(fmt, *args)

        def _send(self, code: int, body: dict):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _authed(self) -> bool:
            given = self.headers.get("Authorization", "").removeprefix("Bearer ")
            if hmac.compare_digest(given.encode(), token.encode()):
                return True
            self._send(401, {"error": "unauthorized"})
            return False

        def do_GET(self):
            if not self._authed():
                return
            url = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            if url.path == "/state":
                self._send(200, runner.snapshot())
            elif url.path == "/history":
                kinds = set(q["kind"].split(",")) if q.get("kind") else None
                before = int(q.get("before", 0)) or None
                limit = min(int(q.get("limit", 200)), 1000)
                events = [e for e in reversed(bus.history)
                          if (not kinds or e["kind"] in kinds) and (not before or e["id"] < before)]
                self._send(200, {"events": events[:limit]})
            elif url.path == "/symbol":
                sym = normalize_symbol(q.get("symbol"))
                if not sym:
                    return self._send(400, {"error": "invalid symbol"})
                self._send(200, runner.symbol_detail(sym))
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            if not self._authed():
                return
            length = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                return self._send(400, {"error": "invalid json"})
            path = urlparse(self.path).path
            if path == "/start":
                ok = runner.start()
                self._send(200 if ok else 409, {"ok": ok, "error": None if ok else "already running"})
            elif path == "/stop":
                ok = runner.stop(bool(body.get("flatten")))
                self._send(200 if ok else 409, {"ok": ok, "error": None if ok else "not running"})
            else:
                self._send(404, {"error": "not found"})

    return Handler


def lan_ip() -> str:
    """Address other devices on the network can use to reach this machine."""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))  # no packets are sent; picks the outbound interface
            return s.getsockname()[0]
        except OSError:
            return "<this-machine-ip>"


CERT_DIR = "certs"


class TlsServer(ThreadingHTTPServer):
    def __init__(self, address, handler, context: ssl.SSLContext):
        super().__init__(address, handler)
        self.context = context

    def get_request(self):
        sock, addr = self.socket.accept()
        sock.settimeout(15)
        # The handshake runs lazily in the request thread, so a stalled client can't block accepts.
        return self.context.wrap_socket(sock, server_side=True, do_handshake_on_connect=False), addr

    def handle_error(self, request, client_address):
        err = sys.exc_info()[1]
        if isinstance(err, (ssl.SSLError, OSError)):
            log.debug("Connection from %s dropped: %s", client_address[0], err)
        else:
            super().handle_error(request, client_address)


def ensure_certificate(ip: str) -> tuple[str, str]:
    """Create (once) a self-signed cert for this server; the app pins its fingerprint."""
    cert, key = os.path.join(CERT_DIR, "server.crt"), os.path.join(CERT_DIR, "server.key")
    if not (os.path.exists(cert) and os.path.exists(key)):
        os.makedirs(CERT_DIR, exist_ok=True)
        os.chmod(CERT_DIR, 0o700)
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "825",
             "-keyout", key, "-out", cert, "-subj", "/CN=robinhood-day-agent",
             "-addext", f"subjectAltName=DNS:localhost,IP:127.0.0.1,IP:10.0.2.2,IP:{ip}"],
            check=True, capture_output=True)
        os.chmod(key, 0o600)
    return cert, key


def fingerprint(cert_path: str) -> str:
    with open(cert_path) as f:
        der = ssl.PEM_cert_to_DER_cert(f.read())
    return hashlib.sha256(der).hexdigest().upper()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper", action="store_true", help="simulate trades instead of placing REAL orders")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8787)
    args = ap.parse_args()
    args.live = not args.paper
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    if args.live:
        logging.warning("LIVE MODE: trading with REAL money; orders placed by the agent are real. Use --paper to simulate.")

    runner = Runner(args.live)
    bus.configure_history("history_live.jsonl" if args.live else "history_paper.jsonl")
    token = os.environ.get("AGENT_TOKEN") or secrets.token_urlsafe(16)
    ip = lan_ip()
    cert, key = ensure_certificate(ip)
    fp = fingerprint(cert)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    server = TlsServer((args.host, args.port), make_handler(runner, token), context)
    print(f"Mode: {'LIVE' if args.live else 'paper'} | listening on {args.host}:{args.port}")
    print(f"Token: {token}")
    print(f"Certificate SHA-256: {fp}")
    print("Android emulator URL: https://10.0.2.2:%d" % args.port)
    print("Real device URL (same Wi-Fi): https://%s:%d" % (ip, args.port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        runner.stop(False)


if __name__ == "__main__":
    main()
