import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel, ValidationError

from app.common.tracing import traced
from app.integrations.llm.client import LlmClient, LlmError
from app.modules.listing.dto import (
    SUGGESTIONS,
    ListingItem,
    ListingSuggestions,
    StatusEvent,
    SuggestListingRequest,
    TagsEvent,
    TextEvent,
)
from app.modules.listing.prompts import research_prompt, write_prompt
from app.modules.listing.scoring import description_score, evaluate, tags_score, title_score

# An event name and its data.
ListingEvent = tuple[str, BaseModel]

NOTES_CHARS = 7000
REFERENCE_CHARS = 200
# Models often write look-alike hyphens and spaces that search does not match.
PLAIN_CHARACTERS = str.maketrans({"\u2010": "-", "\u2011": "-", "\u00a0": " ", "\u202f": " "})


@dataclass
class Draft:
    """The suggestions received so far."""

    titles: list[str] = field(default_factory=list)
    descriptions: list[str] = field(default_factory=list)
    tag_sets: list[list[str]] = field(default_factory=list)

    def add(self, line: str) -> ListingEvent | None:
        """Keeps one LLM line and returns its event. Unusable lines are skipped."""
        try:
            item = ListingItem.model_validate_json(line.strip())
        except ValidationError:
            return None
        if item.type == "tags":
            tags = _clean_tags(item.tags)
            if not tags or len(self.tag_sets) >= SUGGESTIONS:
                return None
            self.tag_sets.append(tags)
            return "tags", TagsEvent(index=len(self.tag_sets) - 1, tags=tags)
        texts = self.titles if item.type == "title" else self.descriptions
        text = _plain(item.text)
        if not text or len(texts) >= SUGGESTIONS:
            return None
        texts.append(text)
        return item.type, TextEvent(index=len(texts) - 1, text=text)


class ListingService:
    def __init__(self, llm: LlmClient) -> None:
        self._llm = llm

    async def suggest(self, request: SuggestListingRequest) -> AsyncIterator[ListingEvent]:
        """Yields progress, then each suggestion as it is written, then `done`."""
        today = date.today()
        yield "status", StatusEvent(message="Researching the product")
        notes = await self._research(request, today)
        yield "status", StatusEvent(message="Writing the listing")
        draft = Draft()
        pieces = self._llm.stream(
            system=write_prompt(today),
            user=json.dumps({"product": request.product_name, "notes": notes[:NOTES_CHARS]}),
        )
        async for line in _lines(pieces):
            if event := draft.add(line):
                yield event
        yield "done", _ranked(draft, request)

    @traced("worker.listing_research")
    async def _research(self, request: SuggestListingRequest, today: date) -> str:
        # No fallback: without research the specifications would be guesses.
        references = [title[:REFERENCE_CHARS] for title in request.reference_titles]
        return await self._llm.search_web(
            system=research_prompt(today),
            user=json.dumps({"product": request.product_name, "seen_online": references}),
        )


async def _lines(pieces: AsyncIterator[str]) -> AsyncIterator[str]:
    buffer = ""
    async for piece in pieces:
        *complete, buffer = (buffer + piece).split("\n")
        for line in complete:
            yield line
    if buffer:
        yield buffer


def _ranked(draft: Draft, request: SuggestListingRequest) -> ListingSuggestions:
    """Puts the highest scoring suggestion of each kind first."""
    name = request.product_name
    titles = _top(draft.titles, lambda t: title_score(t, name))
    descriptions = _top(draft.descriptions, lambda d: description_score(d, name))
    tags = _top(draft.tag_sets, lambda t: tags_score(t, name))
    score, checks = evaluate(name, titles[0], descriptions[0], tags[0], request.image_count)
    return ListingSuggestions(
        score=score, checks=checks, titles=titles, descriptions=descriptions, tags=tags
    )


def _plain(text: str) -> str:
    return text.translate(PLAIN_CHARACTERS).strip()


def _top[T](items: list[T], score: Callable[[T], float]) -> list[T]:
    if len(items) < SUGGESTIONS:
        raise LlmError("The LLM returned too few suggestions")
    return sorted(items, key=score, reverse=True)[:SUGGESTIONS]


def _clean_tags(tags: list[str]) -> list[str]:
    plain = (_plain(tag).lstrip("#") for tag in tags)
    cleaned = (tag.replace(",", " ").lower() for tag in plain)
    return list(dict.fromkeys(tag for tag in cleaned if tag))
