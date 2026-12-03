"""Minimal MCP (streamable HTTP) client for Robinhood's trading MCP server.

Auth: the server uses OAuth 2.0 (PKCE). Obtain an access token with `python main.py mcp-login`
and it is cached in ~/.robinhood_mcp_token.json (or set RH_MCP_TOKEN).
"""
import base64
import hashlib
import json
import os
import secrets
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx

MCP_URL = "https://agent.robinhood.com/mcp/trading"
REGISTER_URL = "https://agent.robinhood.com/oauth/trading/register"
AUTH_URL = "https://robinhood.com/oauth"
TOKEN_URL = "https://api.robinhood.com/oauth2/token/"
TOKEN_FILE = Path.home() / ".robinhood_mcp_token.json"
REDIRECT_PORT = 8765
REDIRECT_URI = f"http://127.0.0.1:{REDIRECT_PORT}/callback"


def login() -> dict:
    """Interactive OAuth: register client, open browser, capture code, exchange for token."""
    reg = httpx.post(REGISTER_URL, json={
        "client_name": "robinhood-day-agent",
        "redirect_uris": [REDIRECT_URI],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    }, timeout=30)
    reg.raise_for_status()
    client_id = reg.json()["client_id"]

    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT_URI,
        "code_challenge": challenge, "code_challenge_method": "S256",
        "scope": "internal", "state": state, "resource": MCP_URL,
    })

    result: dict = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Login complete. You can close this tab.")

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", REDIRECT_PORT), Handler)
    t = threading.Thread(target=server.handle_request)
    t.start()
    print("Opening browser to authorize:\n", url)
    webbrowser.open(url)
    t.join(timeout=300)
    server.server_close()
    if result.get("state") != state or "code" not in result:
        raise RuntimeError(f"OAuth failed: {result}")

    tok = httpx.post(TOKEN_URL, data={
        "grant_type": "authorization_code", "code": result["code"], "client_id": client_id,
        "redirect_uri": REDIRECT_URI, "code_verifier": verifier,
    }, timeout=30)
    tok.raise_for_status()
    data = tok.json() | {"client_id": client_id, "obtained_at": time.time()}
    TOKEN_FILE.write_text(json.dumps(data))
    TOKEN_FILE.chmod(0o600)
    return data


def _access_token() -> str:
    if os.environ.get("RH_MCP_TOKEN"):
        return os.environ["RH_MCP_TOKEN"]
    if not TOKEN_FILE.exists():
        raise RuntimeError("Not logged in. Run: python main.py mcp-login")
    data = json.loads(TOKEN_FILE.read_text())
    expires = data.get("obtained_at", 0) + data.get("expires_in", 0) - 60
    if data.get("expires_in") and time.time() > expires and data.get("refresh_token"):
        r = httpx.post(TOKEN_URL, data={
            "grant_type": "refresh_token", "refresh_token": data["refresh_token"],
            "client_id": data["client_id"],
        }, timeout=30)
        r.raise_for_status()
        data = data | r.json() | {"obtained_at": time.time()}
        TOKEN_FILE.write_text(json.dumps(data))
    return data["access_token"]


class McpClient:
    def __init__(self):
        self.http = httpx.Client(timeout=30)
        self.session_id: str | None = None
        self._id = 0
        self._rpc("initialize", {
            "protocolVersion": "2025-03-26", "capabilities": {},
            "clientInfo": {"name": "robinhood-day-agent", "version": "0.1"},
        })
        self._notify("notifications/initialized")

    def _headers(self):
        h = {
            "Authorization": f"Bearer {_access_token()}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            h["Mcp-Session-Id"] = self.session_id
        return h

    def _post(self, payload):
        r = self.http.post(MCP_URL, headers=self._headers(), json=payload)
        r.raise_for_status()
        self.session_id = r.headers.get("Mcp-Session-Id", self.session_id)
        return r

    def _notify(self, method):
        self._post({"jsonrpc": "2.0", "method": method})

    def _rpc(self, method, params=None):
        self._id += 1
        r = self._post({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}})
        body = r.text
        if "text/event-stream" in r.headers.get("content-type", ""):
            msgs = [json.loads(line[5:]) for line in body.splitlines() if line.startswith("data:")]
            msg = next(m for m in msgs if m.get("id") == self._id)
        else:
            msg = r.json()
        if "error" in msg:
            raise RuntimeError(msg["error"])
        return msg["result"]

    def list_tools(self) -> list[dict]:
        return self._rpc("tools/list")["tools"]

    def call(self, name: str, args: dict):
        res = self._rpc("tools/call", {"name": name, "arguments": args})
        if res.get("isError"):
            raise RuntimeError(res)
        if res.get("structuredContent") is not None:
            return res["structuredContent"]
        text = "".join(c.get("text", "") for c in res.get("content", []))
        try:
            return json.loads(text)
        except ValueError:
            return text
