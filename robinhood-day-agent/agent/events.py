"""Process-wide event bus: live activity feed, persisted history, phase and stop signalling.

The agent publishes what it is doing here; server.py exposes it to the Android app.
"""
import json
import threading
import time
from collections import deque

PERSISTED_KINDS = {"approved", "denied", "buy", "sell", "error"}
FEED_SIZE = 300
HISTORY_LIMIT = 5000


class StopRequested(Exception):
    """Raised inside long-running work when the user asked the agent to stop."""


class EventBus:
    def __init__(self):
        self._lock = threading.RLock()
        self._next_id = 1
        self.feed: deque = deque(maxlen=FEED_SIZE)
        self.history: deque = deque(maxlen=HISTORY_LIMIT)
        self._history_path: str | None = None
        self._dedupe: dict[tuple, float] = {}
        self.stop_event = threading.Event()
        self.phases: dict[str, dict] = {}
        self.current: dict[str, dict] = {}  # kind -> symbol currently being analyzed
        self.prices: dict[str, float] = {}
        self.traders: list = []
        self.flatten_on_stop = False

    def configure_history(self, path: str):
        with self._lock:
            self._history_path = path
            try:
                with open(path) as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            self.history.append(json.loads(line))
            except FileNotFoundError:
                pass
            if self.history:
                self._next_id = max(e["id"] for e in self.history) + 1

    def emit(self, kind: str, asset: str, symbol: str | None = None, message: str = "",
             dedupe_ttl: float = 0, **data) -> dict | None:
        key = (kind, asset, symbol, message)
        now = time.time()
        with self._lock:
            if dedupe_ttl:
                if now - self._dedupe.get(key, 0) < dedupe_ttl:
                    return None
                self._dedupe[key] = now
            event = {"id": self._next_id, "ts": now, "kind": kind, "asset": asset,
                     "symbol": symbol, "message": message, **data}
            self._next_id += 1
            self.feed.append(event)
            if kind in PERSISTED_KINDS:
                self.history.append(event)
                if self._history_path:
                    with open(self._history_path, "a") as f:
                        f.write(json.dumps(event) + "\n")
            return event

    def set_phase(self, asset: str, phase: str, message: str = ""):
        with self._lock:
            self.phases[asset] = {"phase": phase, "message": message, "since": time.time()}

    def set_current(self, asset: str, symbol: str | None, step: str = ""):
        with self._lock:
            if symbol:
                self.current[asset] = {"symbol": symbol, "step": step}
            else:
                self.current.pop(asset, None)

    def check_stop(self):
        if self.stop_event.is_set():
            raise StopRequested()

    def reset_run(self):
        with self._lock:
            self.stop_event.clear()
            self.phases.clear()
            self.current.clear()
            self.prices.clear()
            self.traders = []
            self.flatten_on_stop = False


bus = EventBus()
