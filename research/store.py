import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from tools.web import FetchedPage


@dataclass
class PageStore:
    root: Path
    pages: dict[str, str] = field(default_factory=dict)

    def save(self, page: FetchedPage) -> Path:
        self.root.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(page.url.encode("utf-8")).hexdigest()[:20]
        path = self.root / f"{digest}.txt"
        payload = (
            f"URL: {page.url}\n"
            f"TITLE: {page.title}\n"
            f"CONTENT-TYPE: {page.content_type}\n\n"
            f"{page.text}"
        )
        path.write_text(payload, encoding="utf-8")
        self.pages[page.url] = page.text
        return path

    def text(self, url: str) -> str | None:
        return self.pages.get(url)
