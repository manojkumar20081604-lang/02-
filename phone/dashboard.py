from __future__ import annotations

import html
import json
import secrets
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse


def _make_handler(dashboard: "PhoneDashboard"):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _send_json(self, status: int, body: dict) -> None:
            data = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _read_body(self) -> dict:
            length = int(self.headers.get("Content-Length", 0) or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                return json.loads(raw)
            except Exception:
                return {}

        def _token(self) -> str | None:
            auth = self.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                return None
            return auth[len("Bearer "):].strip()

        def _require_token(self) -> str | None:
            token = self._token()
            if token is None or not dashboard.verify_token(token):
                self._send_json(401, {"error": "authentication required"})
                return None
            return token

        def _client_ip(self) -> str:
            return str(self.client_address[0])

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            if path == "/":
                key = dashboard.pairing_key
                page = f"""<!doctype html>
<html>
<head><meta charset="utf-8"><title>02 Phone Dashboard</title></head>
<body>
<h2>02 Phone Dashboard</h2>
<p>Pairing key: <code>{html.escape(key)}</code></p>
<p>Expires: {dashboard.pairing_expires_at}</p>
<h3>Login</h3>
<input id="key" placeholder="pairing key"><button onclick="login()">Login</button>
<p id="login-status"></p>
<h3>Message</h3>
<input id="message" placeholder="Type a message"><button onclick="send()">Send</button>
<pre id="response"></pre>
<script>
async function login() {{
  const key = document.getElementById('key').value;
  const res = await fetch('/login', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{pairing_key: key}})}});
  const data = await res.json();
  document.getElementById('login-status').textContent = data.error || 'Logged in. Token expires ' + data.expires_at;
  if (data.token) localStorage.setItem('token', data.token);
}}
async function send() {{
  const token = localStorage.getItem('token');
  if (!token) {{ document.getElementById('response').textContent = 'Login first'; return; }}
  const body = {{message: document.getElementById('message').value, session: 'phone'}};
  const res = await fetch('/chat/message', {{method:'POST', headers:{{'Content-Type':'application/json', 'Authorization':'Bearer '+token}}, body:JSON.stringify(body)}});
  const data = await res.json();
  document.getElementById('response').textContent = JSON.stringify(data, null, 2);
}}
</script>
</body>
</html>"""
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page.encode("utf-8"))))
                self.end_headers()
                self.wfile.write(page.encode("utf-8"))
            elif path == "/pairing-key":
                self._send_json(
                    200,
                    {
                        "pairing_key": dashboard.pairing_key,
                        "expires_at": dashboard.pairing_expires_at,
                        "ttl_seconds": 600,
                    },
                )
            elif path == "/chat/history":
                token = self._require_token()
                if token is None:
                    return
                params = parse_qs(parsed.query)
                session = params.get("session", ["phone"])[0]
                limit = int(params.get("limit", ["50"])[0])
                history = dashboard.memory.get_history(session, limit)
                self._send_json(200, {"session": session, "history": history})
            elif path == "/status":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "pairing_key_configured": bool(dashboard.pairing_key),
                        "host": dashboard.host,
                        "port": dashboard.port,
                    },
                )
            else:
                self._send_json(404, {"error": "not found"})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            body = self._read_body()
            if path == "/login":
                ip = self._client_ip()
                if dashboard.rate_limited(ip):
                    self._send_json(429, {"error": "too many login attempts"})
                    return
                key = body.get("pairing_key", "")
                token = dashboard.issue_token(key)
                if token is None:
                    self._send_json(401, {"error": "invalid or expired pairing key"})
                    return
                self._send_json(
                    200,
                    {
                        "token": token,
                        "expires_at": dashboard.tokens[token],
                        "ttl_seconds": dashboard.token_ttl_seconds,
                    },
                )
            elif path == "/chat/message":
                token = self._require_token()
                if token is None:
                    return
                message = str(body.get("message", "")).strip()
                session = str(body.get("session", "phone"))
                if not message:
                    self._send_json(400, {"error": "message is required"})
                    return
                response = dashboard.run_agent(message, session)
                self._send_json(200, {"response": response, "session": session})
            else:
                self._send_json(404, {"error": "not found"})

        def log_message(self, fmt, *args) -> None:
            return

    return Handler


class PhoneDashboard:
    def __init__(
        self,
        agent: Any,
        memory: Any,
        host: str = "127.0.0.1",
        port: int = 8765,
        token_ttl_seconds: int = 3600,
        login_rate_limit: int = 5,
        ssl_cert: str = "",
        ssl_key: str = "",
    ) -> None:
        self.agent = agent
        self.memory = memory
        self.host = host
        self.port = port
        self.token_ttl_seconds = token_ttl_seconds
        self.login_rate_limit = login_rate_limit
        self.ssl_cert = ssl_cert
        self.ssl_key = ssl_key
        self.server: Any = None
        self.thread: Any = None
        self.executor = ThreadPoolExecutor(max_workers=4)
        self._pairing_key: str | None = None
        self._pairing_expires_at: float = 0.0
        self.tokens: dict[str, float] = {}
        self.login_attempts: dict[str, list[float]] = {}
        self.lock = threading.RLock()

    @property
    def pairing_key(self) -> str:
        with self.lock:
            now = time.time()
            if self._pairing_key is None or now >= self._pairing_expires_at:
                self._pairing_key = secrets.token_urlsafe(24)
                self._pairing_expires_at = now + 600
            return self._pairing_key

    @property
    def pairing_expires_at(self) -> float:
        with self.lock:
            return self._pairing_expires_at

    def issue_token(self, pairing_key: str) -> str | None:
        with self.lock:
            now = time.time()
            if self._pairing_key is None or now >= self._pairing_expires_at:
                return None
            if pairing_key != self._pairing_key:
                return None
            token = secrets.token_urlsafe(32)
            self.tokens[token] = now + self.token_ttl_seconds
            return token

    def verify_token(self, token: str) -> bool:
        with self.lock:
            expires = self.tokens.get(token)
            if expires is None:
                return False
            if time.time() >= expires:
                self.tokens.pop(token, None)
                return False
            return True

    def rate_limited(self, ip: str) -> bool:
        with self.lock:
            now = time.time()
            window = now - 60.0
            attempts = [t for t in self.login_attempts.get(ip, []) if t > window]
            if len(attempts) >= self.login_rate_limit:
                return True
            attempts.append(now)
            self.login_attempts[ip] = attempts
            return False

    def run_agent(self, message: str, session: str) -> str:
        cancel_event = threading.Event()
        future = self.executor.submit(
            lambda: self.agent.run(
                message,
                session=session,
                event_callback=None,
                cancel_event=cancel_event,
            )
        )
        try:
            return str(future.result(timeout=30))
        except FutureTimeoutError:
            return "Request timed out."
        except Exception as exc:
            return f"Error: {exc}"

    def start(self) -> "PhoneDashboard":
        self.server = ThreadingHTTPServer((self.host, self.port), _make_handler(self))
        if self.ssl_cert and self.ssl_key:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(certfile=self.ssl_cert, keyfile=self.ssl_key)
            self.server.socket = context.wrap_socket(
                self.server.socket, server_side=True
            )
        self.port = self.server.socket.getsockname()[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def stop(self) -> None:
        if self.server is not None:
            try:
                self.server.shutdown()
            except Exception:
                pass
            try:
                self.server.server_close()
            except Exception:
                pass
        try:
            self.executor.shutdown(wait=False)
        except Exception:
            pass
