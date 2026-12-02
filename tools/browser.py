import webbrowser
from urllib.parse import urlparse

from tools.registry import Permission, ResultStatus, Tool, ToolResult


def open_website(url: str) -> ToolResult:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Only full http or https URLs are allowed")
    opened = webbrowser.open(url)
    if not opened:
        return ToolResult(ResultStatus.FAILED, f"Could not open {url}.")
    return ToolResult(ResultStatus.UNVERIFIED, f"Asked the browser to open {url}.")


def browser_tools() -> list[Tool]:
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
        )
    ]
