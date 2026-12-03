from __future__ import annotations

import re
from urllib.parse import urlparse

from browser.controller import BrowserController, PageSnapshot
from security.untrusted import wrap_untrusted
from tools.registry import ResultStatus, ToolResult
from tools.web import validate_public_url

SENSITIVE_FIELD = re.compile(
    r"password|passwd|secret|token|otp|one.?time|captcha|pin|mfa|2fa|cvv|cvc|"
    r"card|ssn|social.?security|routing|iban|account.?number|api.?key",
    re.IGNORECASE,
)


def _clean_site(value: str) -> str:
    raw = value.strip().lower()
    if "://" in raw:
        raw = urlparse(raw).hostname or ""
    else:
        raw = raw.split("/", 1)[0].split(":", 1)[0]
    return raw.lstrip(".").rstrip(".")


class BrowserService:
    def __init__(
        self,
        controller: BrowserController | None = None,
        allowed_sites: tuple[str, ...] = (),
    ) -> None:
        self.controller = controller or BrowserController()
        self.allowed_sites = tuple(
            site
            for site in (_clean_site(item) for item in allowed_sites)
            if site
        )
        self.current_url = ""

    def _check_site(self, url: str) -> str:
        cleaned = validate_public_url(url)
        if not self.allowed_sites:
            raise ValueError(
                "No approved browser sites are configured. Add domains to "
                "BROWSER_ALLOWED_SITES."
            )
        host = (urlparse(cleaned).hostname or "").lower().rstrip(".")
        if not host or not any(
            host == site or host.endswith(f".{site}") for site in self.allowed_sites
        ):
            raise ValueError(
                f"{host or 'That URL'} is not in BROWSER_ALLOWED_SITES."
            )
        return cleaned

    def _check_current(self, snapshot: PageSnapshot) -> None:
        self._check_site(snapshot.url)
        self.current_url = snapshot.url

    def browse(self, url: str) -> PageSnapshot:
        cleaned = self._check_site(url)
        snapshot = self.controller.navigate(cleaned)
        self._check_current(snapshot)
        return snapshot

    def read(self, max_chars: int = 8000) -> ToolResult:
        snapshot = self.controller.snapshot(max_chars)
        self._check_current(snapshot)
        if not snapshot.text.strip():
            raise RuntimeError("The browser page has no readable text.")
        body = (
            f"Title: {snapshot.title or '(untitled)'}\n"
            f"URL: {snapshot.url}\n\n{snapshot.text}"
        )
        return ToolResult(
            ResultStatus.DONE,
            wrap_untrusted(f"browser page {snapshot.url}", body),
        )

    def _validate_fields(self, fields: object) -> list[dict[str, str]]:
        if not isinstance(fields, list) or not fields:
            raise ValueError("fields must be a non-empty list")
        if len(fields) > 10:
            raise ValueError("at most 10 fields can be filled at once")
        cleaned: list[dict[str, str]] = []
        seen: set[str] = set()
        for item in fields:
            if not isinstance(item, dict):
                raise ValueError("each field must be an object")
            selector = str(item.get("selector") or "").strip()
            value = item.get("value")
            if not selector or not isinstance(value, str):
                raise ValueError("each field needs a selector and string value")
            if len(selector) > 500 or len(value) > 2000:
                raise ValueError("field selector or value is too long")
            if selector in seen:
                raise ValueError(f"duplicate field: {selector}")
            if SENSITIVE_FIELD.search(selector):
                raise ValueError(
                    f"Refusing to fill a sensitive field: {selector}. "
                    "Enter credentials yourself."
                )
            seen.add(selector)
            cleaned.append({"selector": selector, "value": value})
        return cleaned

    def fill(self, fields: object) -> list[str]:
        cleaned = self._validate_fields(fields)
        snapshot = self.controller.snapshot()
        self._check_current(snapshot)
        return self.controller.fill(cleaned)

    def form_confirmation(self, fields: object) -> str:
        cleaned = self._validate_fields(fields)
        if not self.current_url:
            raise ValueError("Open an approved page before filling a form.")
        lines = [
            f"Fill {len(cleaned)} field(s) on {self.current_url}?",
            "Values are hidden from logs and the confirmation prompt.",
        ]
        lines.extend(f"- {field['selector']}" for field in cleaned)
        lines.append("Submit the form yourself after checking the page.")
        return "\n".join(lines)
