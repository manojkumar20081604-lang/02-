import re

from research.models import Finding

MIN_QUOTE = 8


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def quote_in_page(quote: str, page_text: str) -> bool:
    cleaned = normalize(quote)
    if len(cleaned) < MIN_QUOTE:
        return False
    return cleaned.casefold() in normalize(page_text).casefold()


def verify_findings(
    findings: list[Finding],
    pages: dict[str, str],
) -> tuple[list[Finding], list[Finding]]:
    verified: list[Finding] = []
    rejected: list[Finding] = []
    seen: set[tuple[str, str, str]] = set()
    for finding in findings:
        key = (
            normalize(finding.url),
            normalize(finding.claim).casefold(),
            normalize(finding.quote).casefold(),
        )
        page_text = pages.get(finding.url)
        if (
            key in seen
            or not normalize(finding.claim)
            or page_text is None
            or not quote_in_page(finding.quote, page_text)
        ):
            rejected.append(finding)
            continue
        seen.add(key)
        verified.append(finding)
    return verified, rejected
