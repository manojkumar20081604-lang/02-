from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    question: str
    claim: str
    quote: str
    url: str
    title: str = ""
