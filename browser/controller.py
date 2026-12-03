from __future__ import annotations

import atexit
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

BROWSER_CANDIDATES = (
    Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
    Path("C:/Program Files/Microsoft/Edge/Application/msedge.exe"),
    Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
    Path("C:/Program Files (x86)/Google/Chrome/Application/chrome.exe"),
)
STARTUP_TIMEOUT = 15.0
LOAD_TIMEOUT = 10.0


@dataclass(frozen=True)
class PageSnapshot:
    url: str
    title: str
    text: str


def find_browser(explicit: str = "") -> Path:
    if explicit:
        path = Path(explicit).expanduser()
        if path.is_file():
            return path.resolve()
        raise FileNotFoundError(f"Browser executable not found: {path}")
    for command in ("msedge.exe", "chrome.exe"):
        found = shutil.which(command)
        if found:
            return Path(found).resolve()
    for path in BROWSER_CANDIDATES:
        if path.is_file():
            return path.resolve()
    raise FileNotFoundError(
        "Could not find Microsoft Edge or Google Chrome for browser automation."
    )


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _local_json(url: str, method: str = "GET") -> Any:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(url, method=method)
    with opener.open(request, timeout=2) as response:
        return json.loads(response.read().decode("utf-8"))


class BrowserController:
    def __init__(
        self,
        browser_path: str = "",
        headless: bool = True,
        startup_timeout: float = STARTUP_TIMEOUT,
    ) -> None:
        self.browser_path = browser_path
        self.headless = headless
        self.startup_timeout = startup_timeout
        self._process: subprocess.Popen | None = None
        self._socket = None
        self._profile: Path | None = None
        self._next_id = 0
        self._page_url = ""
        atexit.register(self.close)

    def _profile_dir(self) -> Path:
        if self._profile is None:
            self._profile = Path(tempfile.mkdtemp(prefix="02-browser-"))
        return self._profile

    def _targets(self, port: int) -> list[dict[str, Any]]:
        data = _local_json(f"http://127.0.0.1:{port}/json/list")
        return [item for item in data if isinstance(item, dict)]

    def _wait_for_page(self, port: int) -> dict[str, Any]:
        deadline = time.monotonic() + self.startup_timeout
        last_error = ""
        while time.monotonic() < deadline:
            if self._process is not None and self._process.poll() is not None:
                raise RuntimeError(
                    "The browser exited before automation could connect."
                )
            try:
                targets = self._targets(port)
                for target in targets:
                    if target.get("type") == "page" and target.get(
                        "webSocketDebuggerUrl"
                    ):
                        return target
            except Exception as exc:
                last_error = str(exc)
            time.sleep(0.25)
        raise RuntimeError(
            "The browser did not expose a debugging page in time"
            + (f": {last_error}" if last_error else "")
        )

    def start(self) -> None:
        if self._socket is not None:
            return
        try:
            import websocket
        except ImportError as exc:
            raise RuntimeError(
                "websocket-client is not installed; browser automation is unavailable"
            ) from exc

        executable = find_browser(self.browser_path)
        port = _free_port()
        profile = self._profile_dir()
        args = [
            str(executable),
            f"--remote-debugging-port={port}",
            f"--user-data-dir={profile}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--disable-background-networking",
            "--disable-component-update",
            "--disable-default-apps",
            "--disable-sync",
            "--mute-audio",
            "about:blank",
        ]
        if self.headless:
            args.extend(["--headless=new", "--disable-gpu"])
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self._process = subprocess.Popen(
            args,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags if self.headless else 0,
        )
        try:
            target = self._wait_for_page(port)
            self._socket = websocket.create_connection(
                target["webSocketDebuggerUrl"],
                timeout=10,
            )
            self._call("Page.enable")
            self._call("Runtime.enable")
            self._page_url = str(target.get("url") or "")
        except Exception:
            self.close()
            raise

    def _call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if self._socket is None:
            raise RuntimeError("Browser automation is not running.")
        self._next_id += 1
        message_id = self._next_id
        payload = json.dumps(
            {"id": message_id, "method": method, "params": params or {}}
        )
        try:
            self._socket.send(payload)
            while True:
                raw = self._socket.recv()
                if not raw:
                    continue
                message = json.loads(raw)
                if message.get("id") != message_id:
                    continue
                if "error" in message:
                    error = message["error"]
                    raise RuntimeError(
                        f"Browser command failed: {error.get('message', error)}"
                    )
                return message.get("result") or {}
        except Exception as exc:
            self.close()
            raise RuntimeError(f"Browser command failed: {exc}") from exc

    def _evaluate(self, expression: str) -> Any:
        result = self._call(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": True,
            },
        )
        if result.get("exceptionDetails"):
            details = result["exceptionDetails"]
            raise RuntimeError(
                f"Browser page script failed: {details.get('text', 'unknown error')}"
            )
        return (result.get("result") or {}).get("value")

    def _wait_ready(self) -> None:
        deadline = time.monotonic() + LOAD_TIMEOUT
        while time.monotonic() < deadline:
            try:
                state = self._evaluate("document.readyState")
            except RuntimeError:
                return
            if state == "complete":
                return
            time.sleep(0.2)

    def navigate(self, url: str) -> PageSnapshot:
        self.start()
        result = self._call("Page.navigate", {"url": url})
        if result.get("errorText"):
            raise RuntimeError(f"Browser navigation failed: {result['errorText']}")
        self._wait_ready()
        self._page_url = url
        return self.snapshot()

    def snapshot(self, max_chars: int = 50_000) -> PageSnapshot:
        self.start()
        value = self._evaluate(
            "(() => ({"
            "title: document.title || '',"
            "url: location.href,"
            "text: document.body ? document.body.innerText : ''"
            "}))()"
        )
        if not isinstance(value, dict):
            raise RuntimeError("Browser page returned no readable content.")
        text = str(value.get("text") or "")
        limit = max(500, min(int(max_chars), 100_000))
        if len(text) > limit:
            text = text[:limit] + "\n...[truncated]"
        url = str(value.get("url") or self._page_url)
        self._page_url = url
        return PageSnapshot(
            url=url,
            title=str(value.get("title") or ""),
            text=text,
        )

    def fill(self, fields: list[dict[str, str]]) -> list[str]:
        self.start()
        payload = json.dumps(fields, ensure_ascii=False)
        expression = (
            "(() => {"
            f"const fields = {payload};"
            "const filled = [];"
            "for (const field of fields) {"
            "  const el = document.querySelector(field.selector);"
            "  if (!el) return {ok:false, error:'missing selector: ' + field.selector};"
            "  const type = String(el.getAttribute('type') || '').toLowerCase();"
            "  const name = [el.name, el.id, el.getAttribute('autocomplete'), field.selector]"
            "    .join(' ').toLowerCase();"
            "  if (type === 'password' || type === 'file' ||"
            "      /password|passwd|secret|token|otp|captcha|pin|mfa|2fa|cvv|cvc|card|ssn|routing|iban|api.?key/.test(name))"
            "    return {ok:false, error:'sensitive field refused: ' + field.selector};"
            "  const rect = el.getBoundingClientRect();"
            "  if (el.disabled || el.hidden || rect.width === 0 || rect.height === 0 ||"
            "      getComputedStyle(el).visibility === 'hidden')"
            "    return {ok:false, error:'field is not visible: ' + field.selector};"
            "  el.focus();"
            "  el.value = field.value;"
            "  el.dispatchEvent(new Event('input', {bubbles:true}));"
            "  el.dispatchEvent(new Event('change', {bubbles:true}));"
            "  filled.push(field.selector);"
            "}"
            "return {ok:true, filled};"
            "})()"
        )
        value = self._evaluate(expression)
        if not isinstance(value, dict) or not value.get("ok"):
            error = value.get("error") if isinstance(value, dict) else "unknown error"
            raise RuntimeError(f"Browser form fill refused: {error}")
        return [str(item) for item in value.get("filled", [])]

    def close(self) -> None:
        socket_obj, self._socket = self._socket, None
        if socket_obj is not None:
            try:
                socket_obj.close()
            except Exception:
                pass
        process, self._process = self._process, None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    pass
        profile, self._profile = self._profile, None
        if profile is not None:
            shutil.rmtree(profile, ignore_errors=True)
        self._page_url = ""
