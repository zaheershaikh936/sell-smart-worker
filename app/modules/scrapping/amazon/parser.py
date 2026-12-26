"""Reads a product page. If Amazon changes its HTML, fix the selectors here.
A value that is not on the page is None: nothing is guessed."""

import re
from datetime import UTC, date, datetime

from bs4 import BeautifulSoup, Tag

from app.integrations.amazon.client import BASE_URL, REVIEW_SELECTOR, AmazonUnavailableError
from app.modules.scrapping.amazon.dto import ProductReviews, Review, StarShare

SOURCE = "Amazon.ae"
# Amazon has used both sets of names.
TITLE_SELECTOR = '[data-hook="reviewTitle"], [data-hook="review-title"]'
BODY_SELECTOR = '[data-hook="reviewRichContentContainer"], [data-hook="review-body"]'


def parse_reviews(html: str, asin: str) -> ProductReviews:
    page = BeautifulSoup(html, "html.parser")
    title = _text(page, "#productTitle")
    if not title:
        raise AmazonUnavailableError("Amazon sent a page that could not be read")
    for hidden in page(["script", "style"]):
        hidden.decompose()
    reviews = [review for card in page.select(REVIEW_SELECTOR) if (review := _review(card))]
    return ProductReviews(
        asin=asin,
        source=SOURCE,
        link=f"{BASE_URL}/dp/{asin}",
        title=title,
        rating=_stars(_attr(page, "#acrPopover", "title")),
        rating_count=_number(_text(page, "#acrCustomerReviewText")),
        rating_breakdown=_breakdown(page),
        reviews=list({review.id: review for review in reviews}.values()),
        fetched_at=datetime.now(UTC),
    )


def _review(card: Tag) -> Review | None:
    review_id = card.get("id")
    if not isinstance(review_id, str) or not review_id:
        return None
    country, written_on = _origin(_text(card, '[data-hook="review-date"]'))
    return Review(
        id=review_id,
        author=_text(card, ".a-profile-name"),
        rating=_stars(
            _text(card, '[data-hook="review-star-rating"], [data-hook="cmps-review-star-rating"]')
        ),
        title=_title(card),
        body=_body(card),
        date=written_on,
        country=country,
        verified_purchase=card.select_one('[data-hook="avp-badge"]') is not None,
        variant=_text(card, '[data-hook="format-strip"]'),
        helpful_votes=_helpful(_text(card, '[data-hook="helpful-vote-statement"]')),
    )


def _title(card: Tag) -> str | None:
    node = card.select_one(TITLE_SELECTOR)
    if not node:
        return None
    # The older layout puts the star rating inside the title element.
    for stars in node.select("i, .a-letter-space"):
        stars.decompose()
    return node.get_text(" ", strip=True) or None


def _body(card: Tag) -> str | None:
    node = card.select_one(BODY_SELECTOR)
    if not node:
        return None
    for line_break in node.select("br"):
        line_break.replace_with("\n")
    lines = (line.strip() for line in node.get_text().splitlines())
    return "\n".join(line for line in lines if line) or None


def _origin(text: str | None) -> tuple[str | None, date | None]:
    """Reads "Reviewed in the United Arab Emirates on 30 September 2026"."""
    match = re.match(r"Reviewed in (?:the )?(.+) on (\d{1,2} \w+ \d{4})", text or "")
    if not match:
        return None, None
    try:
        return match[1], datetime.strptime(match[2], "%d %B %Y").date()
    except ValueError:
        return match[1], None


def _breakdown(page: Tag) -> list[StarShare]:
    """Reads labels such as "5 stars represent 77% of ratings"."""
    shares: dict[int, int] = {}
    for node in page.select('[aria-label*="of ratings"]'):
        match = re.match(r"(\d) stars? represents? (\d+)%", str(node.get("aria-label")))
        if match:
            shares[int(match[1])] = int(match[2])
    return [StarShare(stars=stars, percent=shares[stars]) for stars in sorted(shares, reverse=True)]


def _text(node: Tag, selector: str) -> str | None:
    found = node.select_one(selector)
    return found.get_text(" ", strip=True) or None if found else None


def _attr(node: Tag, selector: str, name: str) -> str | None:
    found = node.select_one(selector)
    value = found.get(name) if found else None
    return value if isinstance(value, str) else None


def _stars(text: str | None) -> float | None:
    match = re.match(r"\s*(\d(\.\d)?) out of 5", text or "")
    return float(match[1]) if match else None


def _number(text: str | None) -> int | None:
    match = re.search(r"\d[\d,]*", text or "")
    return int(match[0].replace(",", "")) if match else None


def _helpful(text: str | None) -> int:
    """Reads "3 people found this helpful" or "One person found this helpful"."""
    if not text:
        return 0
    return 1 if text.startswith("One ") else _number(text) or 0
