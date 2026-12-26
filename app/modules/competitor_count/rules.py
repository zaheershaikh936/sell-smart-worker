"""Rejects in code what is clearly not a competitor. The LLM judges the rest."""

from dataclasses import dataclass

from app.common.grounding import said, spaced_parts
from app.modules.competitor_count.dto import CountRequest

# Only phrases that are never part of the product itself. A word such as "case"
# alone is left to the LLM: watches and earbuds use it in their own titles.
NOT_THE_PRODUCT = (
    "refurbished",
    "renewed",
    "pre owned",
    "compatible with",
    "screen protector",
    "tempered glass",
    "case for",
    "cover for",
    "charger for",
    "strap for",
    "replacement for",
)


@dataclass(frozen=True)
class Candidate:
    title: str
    brand: str | None = None


def is_possible(candidate: Candidate, request: CountRequest) -> bool:
    title = spaced_parts(candidate.title)
    own = spaced_parts(f"{request.product_name} {request.product_type or ''}")
    phrases = [*NOT_THE_PRODUCT]
    if request.model:
        phrases.append(f"for {request.model}")
    if any(said(phrase, title) and not said(phrase, own) for phrase in phrases):
        return False
    wanted = [word for word in (request.brand, request.model) if word]
    text = spaced_parts(f"{candidate.brand or ''} {candidate.title}")
    return not wanted or any(said(word, text) for word in wanted)
