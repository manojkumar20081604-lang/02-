import webbrowser
from urllib.parse import urlparse

from browser.controller import BrowserController
from browser.service import BrowserService
from config import settings
from tools.registry import Permission, ResultStatus, Tool, ToolResult


def open_website(url: str) -> ToolResult:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Only full http or https URLs are allowed")
    opened = webbrowser.open(url)
    if not opened:
        return ToolResult(ResultStatus.FAILED, f"Could not open {url}.")
    return ToolResult(ResultStatus.UNVERIFIED, f"Asked the browser to open {url}.")


def browser_tools(service: BrowserService | None = None) -> list[Tool]:
    service = service or BrowserService(
        BrowserController(
            browser_path=settings.browser_path,
            headless=settings.browser_headless,
        ),
        settings.browser_allowed_sites,
    )

    def browse_website(url: str) -> ToolResult:
        page = service.browse(url)
        return ToolResult(
            ResultStatus.DONE,
            f"Browser is on {page.title or page.url}\nURL: {page.url}",
        )

    def read_browser_page(max_chars: int = 8000) -> ToolResult:
        return service.read(max_chars)

    def fill_browser_form(fields: list) -> ToolResult:
        filled = service.fill(fields)
        return ToolResult(
            ResultStatus.DONE,
            f"Filled {len(filled)} field(s): "
            + ", ".join(filled)
            + ". Submit the form yourself after checking the page.",
        )

    return [
        Tool(
            name="open_website",
            description="Open a full http or https URL in the user's default browser.",
            parameters={
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "The full URL to open, for example https://youtube.com.",
                    }
                },
                "required": ["url"],
            },
            permission=Permission.SAFE,
            func=open_website,
        ),
        Tool(
            name="browse_website",
            description=(
                "Open an approved site in 02's isolated browser and navigate it. "
                "Only domains listed in BROWSER_ALLOWED_SITES are allowed."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "Full http or https URL on an approved site.",
                    }
                },
                "required": ["url"],
            },
            permission=Permission.SAFE,
            func=browse_website,
            timeout=60.0,
        ),
        Tool(
            name="read_browser_page",
            description=(
                "Read the text of the current approved browser page. Use after "
                "browse_website when the page needs JavaScript or a login-free view."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "max_chars": {
                        "type": "integer",
                        "description": "Maximum characters to return (500-100000).",
                    }
                },
            },
            permission=Permission.SAFE,
            func=read_browser_page,
            timeout=30.0,
        ),
        Tool(
            name="fill_browser_form",
            description=(
                "Fill visible fields on the current approved page after explicit "
                "approval. Values are hidden from logs. Never use for passwords or "
                "credentials; submit the form manually."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "fields": {
                        "type": "array",
                        "description": (
                            "Fields to fill. Each item has a CSS selector and a value. "
                            "Never include passwords, tokens, card numbers, or secrets."
                        ),
                        "items": {
                            "type": "object",
                            "properties": {
                                "selector": {
                                    "type": "string",
                                    "description": "CSS selector for one visible field.",
                                },
                                "value": {
                                    "type": "string",
                                    "description": "Text to type into the field.",
                                },
                            },
                            "required": ["selector", "value"],
                        },
                    }
                },
                "required": ["fields"],
            },
            permission=Permission.CONFIRM,
            func=fill_browser_form,
            timeout=30.0,
            confirmation=lambda arguments: service.form_confirmation(
                arguments.get("fields", [])
            ),
            redact_arguments=("fields",),
        ),
    ]
