import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import quote_plus, urlparse

import httpx

from security.untrusted import wrap_untrusted
from tools.registry import Permission, ResultStatus, Tool, ToolResult

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
TIMEOUT = 20.0
SKIP_TAGS = {"script", "style", "noscript", "svg", "template"}


class _PageText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self._parts: list[str] = []
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in SKIP_TAGS:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        if tag in {
            "p",
            "div",
            "br",
            "li",
            "h1",
            "h2",
            "h3",
            "h4",
            "tr",
            "article",
            "section",
        }:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP_TAGS and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
            return
        if self._skip:
            return
        text = data.strip()
        if text:
            self._parts.append(text)

    def text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self._parts)).strip()


def _validate_url(url: str) -> str:
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must start with http:// or https://")
    return cleaned


def _fetch(url: str) -> httpx.Response:
    try:
        response = httpx.get(
            url,
            follow_redirects=True,
            timeout=TIMEOUT,
            headers={"User-Agent": USER_AGENT},
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Could not fetch {url}: {exc}") from exc
    return response


def read_web_page(url: str, max_chars: int = 8000) -> ToolResult:
    cleaned = _validate_url(url)
    response = _fetch(cleaned)
    content_type = response.headers.get("content-type", "").lower()

    if "text/plain" in content_type:
        title = ""
        text = response.text
    elif "html" in content_type or "text" in content_type:
        parser = _PageText()
        parser.feed(response.text)
        title = re.sub(r"\s+", " ", parser.title).strip()
        text = parser.text()
    else:
        raise RuntimeError(f"Unsupported content type: {content_type or 'unknown'}")

    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        raise RuntimeError("The page had no readable text.")

    limit = max(500, min(int(max_chars), 20000))
    truncated = len(text) > limit
    body = text[:limit] + ("\n...[truncated]" if truncated else "")
    page = f"Title: {title or '(untitled)'}\nURL: {response.url}\n\n{body}"
    return ToolResult(
        ResultStatus.DONE,
        wrap_untrusted(f"web page {response.url}", page),
    )


def web_search(query: str, limit: int = 5) -> ToolResult:
    cleaned = query.strip()
    if not cleaned:
        raise ValueError("Query must not be empty.")

    count = max(1, min(int(limit), 10))
    url = f"https://www.bing.com/search?q={quote_plus(cleaned)}&format=rss"
    response = _fetch(url)

    try:
        root = ET.fromstring(response.text)
    except ET.ParseError as exc:
        raise RuntimeError("Search returned unreadable results.") from exc

    items = root.findall("./channel/item")[:count]
    if not items:
        return ToolResult(ResultStatus.DONE, f"No results for: {cleaned}")

    lines = [f"Search results for: {cleaned}"]
    for index, item in enumerate(items, 1):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        description = re.sub(r"<[^>]+>", "", item.findtext("description") or "")
        description = re.sub(r"\s+", " ", description).strip()
        lines.append(f"{index}. {title}\n   {link}\n   {description}")

    return ToolResult(
        ResultStatus.DONE,
        wrap_untrusted(f"web search: {cleaned}", "\n".join(lines)),
    )


def web_tools() -> list[Tool]:
    return [
        Tool(
            name="read_web_page",
            description=(
                "Fetch a web page and return its readable text. Use for articles, "
                "documentation, and references the user asks about."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "Full http:// or https:// URL.",
                    },
                    "max_chars": {
                        "type": "integer",
                        "description": "Maximum characters to return (500-20000).",
                    },
                },
                "required": ["url"],
            },
            permission=Permission.SAFE,
            func=read_web_page,
        ),
        Tool(
            name="web_search",
            description="Search the web and return titles, links, and snippets.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query."},
                    "limit": {
                        "type": "integer",
                        "description": "Number of results (1-10).",
                    },
                },
                "required": ["query"],
            },
            permission=Permission.SAFE,
            func=web_search,
        ),
    ]
