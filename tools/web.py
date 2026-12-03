import ipaddress
import re
import socket
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import quote_plus, urljoin, urlparse

import httpx

from security.untrusted import wrap_untrusted
from tools.registry import Permission, ResultStatus, Tool, ToolResult

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
TIMEOUT = 20.0
SKIP_TAGS = {"script", "style", "noscript", "svg", "template"}
MAX_REDIRECTS = 5
REDIRECT_STATUSES = {301, 302, 303, 307, 308}


@dataclass(frozen=True)
class FetchedPage:
    requested_url: str
    url: str
    title: str
    text: str
    content_type: str


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str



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
    if parsed.username or parsed.password:
        raise ValueError("URLs with credentials are not allowed")
    return cleaned


def _public_address(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global


def validate_public_url(url: str) -> str:
    cleaned = _validate_url(url)
    parsed = urlparse(cleaned)
    host = parsed.hostname
    if not host:
        raise ValueError("URL has no host")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None

    if address is not None:
        if not _public_address(str(address)):
            raise ValueError("URL points to a private or non-public address")
        return cleaned

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"Could not resolve host: {host}") from exc
    addresses = {info[4][0] for info in infos if info[4]}
    if not addresses:
        raise ValueError(f"Could not resolve host: {host}")
    if any(not _public_address(item) for item in addresses):
        raise ValueError("URL resolves to a private or non-public address")
    return cleaned


def _fetch(url: str) -> httpx.Response:
    current = _validate_url(url)
    try:
        for _ in range(MAX_REDIRECTS + 1):
            validate_public_url(current)
            response = httpx.get(
                current,
                follow_redirects=False,
                timeout=TIMEOUT,
                headers={"User-Agent": USER_AGENT},
            )
            if response.status_code in REDIRECT_STATUSES:
                location = response.headers.get("location")
                if not location:
                    raise RuntimeError("Redirect had no destination")
                current = urljoin(current, location)
                continue
            response.raise_for_status()
            return response
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Could not fetch {url}: {exc}") from exc
    raise RuntimeError(f"Could not fetch {url}: too many redirects")


def _extract_page(
    requested_url: str,
    response: httpx.Response,
    max_chars: int,
) -> FetchedPage:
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

    limit = max(500, min(int(max_chars), 100_000))
    truncated = len(text) > limit
    body = text[:limit] + ("\n...[truncated]" if truncated else "")
    return FetchedPage(
        requested_url=requested_url,
        url=str(response.url),
        title=title,
        text=body,
        content_type=content_type,
    )


def fetch_page_text(url: str, max_chars: int = 50_000) -> FetchedPage:
    cleaned = _validate_url(url)
    return _extract_page(cleaned, _fetch(cleaned), max_chars)


def read_web_page(url: str, max_chars: int = 8000) -> ToolResult:
    cleaned = _validate_url(url)
    page = _extract_page(cleaned, _fetch(cleaned), max_chars)
    body = f"Title: {page.title or '(untitled)'}\nURL: {page.url}\n\n{page.text}"
    return ToolResult(
        ResultStatus.DONE,
        wrap_untrusted(f"web page {page.url}", body),
    )


def search_results(query: str, limit: int = 5) -> list[SearchResult]:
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
    results = []
    for item in items:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        description = re.sub(r"<[^>]+>", "", item.findtext("description") or "")
        description = re.sub(r"\s+", " ", description).strip()
        results.append(SearchResult(title, link, description))
    return results


def web_search(query: str, limit: int = 5) -> ToolResult:
    cleaned = query.strip()
    results = search_results(cleaned, limit)
    if not results:
        return ToolResult(ResultStatus.DONE, f"No results for: {cleaned}")

    lines = [f"Search results for: {cleaned}"]
    for index, result in enumerate(results, 1):
        lines.append(f"{index}. {result.title}\n   {result.url}\n   {result.snippet}")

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
                        "description": "Maximum characters to return (500-100000).",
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
