"""Checks that a value really comes from the product name, so nothing is guessed."""

import re

# Keeps decimals such as "6.1" together.
WORD = re.compile(r"\w+(?:\.\w+)*")
# How many words may be written as one, or one as many: "1 tb" and "1tb".
MAX_JOINED = 3


class NameWords:
    def __init__(self, product_name: str) -> None:
        self._name = product_name
        words = list(WORD.finditer(product_name))
        self._spans: dict[str, tuple[int, int]] = {}
        for first in range(len(words)):
            for last in range(first, len(words)):
                joined = "".join(word[0] for word in words[first : last + 1]).casefold()
                self._spans.setdefault(joined, (words[first].start(), words[last].end()))

    def find(self, value: str | None) -> str | None:
        """The matching text exactly as the name writes it, or None."""
        span = self._spans.get("".join(WORD.findall(value or "")).casefold())
        return self._name[span[0] : span[1]] if span else None

    def keep_words(self, text: str) -> list[str]:
        """The words of `text` that appear in the name, in their own order."""
        words = WORD.findall(text)
        kept: list[str] = []
        start = 0
        while start < len(words):
            for size in range(min(MAX_JOINED, len(words) - start), 0, -1):
                chunk = words[start : start + size]
                if "".join(chunk).casefold() in self._spans:
                    kept += chunk
                    start += size
                    break
            else:
                start += 1
        return kept


# Splits "256GB" and "256 GB" into the same two parts.
PART = re.compile(r"\d+(?:\.\d+)?|[^\W\d_]+")


def spaced_parts(text: str) -> str:
    """Padded with spaces, so that only whole words and numbers match."""
    return f" {' '.join(PART.findall(text.casefold()))} "


def said(phrase: str, text: str) -> bool:
    """Whether `text`, already passed through `spaced_parts`, holds the phrase."""
    part = spaced_parts(phrase)
    return bool(part.strip()) and part in text
