"""Reads Amazon product and search pages. Fix selectors here if Amazon changes."""

import re
from decimal import Decimal

from bs4 import BeautifulSoup, Tag

from app.integrations.amazon.client import BASE_URL, SEARCH_SELECTOR, AmazonUnavailableError
from app.modules.scrapping.amazon.competitors.dto import Listing, Price

CURRENCY = "AED"
RESULT_LIST = ".s-main-slot"
PRICE_SELECTORS = (
    "#corePriceDisplay_desktop_feature_div .priceToPay",
    "#corePrice_feature_div .a-offscreen",
)


def parse_target(html: str, asin: str) -> Listing:
    page = BeautifulSoup(html, "html.parser")
    title = _text(page, "#productTitle")
    if not title:
        raise AmazonUnavailableError("Amazon sent a page that could not be read")
    price = next(filter(None, (_text(page, item) for item in PRICE_SELECTORS)), None)
    return Listing(
        asin=asin,
        title=title,
        link=f"{BASE_URL}/dp/{asin}",
        price=_price(price),
        rating=_rating(_attr(page, "#acrPopover", "title")),
        rating_count=_count(_text(page, "#acrCustomerReviewText")),
        image_url=_attr(page, "#landingImage", "src"),
    )


def parse_search(html: str) -> list[Listing]:
    """Organic results only: sponsored ones are adverts, not the market."""
    page = BeautifulSoup(html, "html.parser")
    cards = page.select(SEARCH_SELECTOR)
    if not cards and not page.select_one(RESULT_LIST):
        raise AmazonUnavailableError("Amazon sent a page that could not be read")
    found = (_card(card) for card in cards if not card.select_one(".puis-sponsored-label-text"))
    return list({item.asin: item for item in found if item}.values())


def _card(card: Tag) -> Listing | None:
    asin = card.get("data-asin")
    # Amazon may split the title into a brand heading and a name heading.
    title = " ".join(node.get_text(" ", strip=True) for node in card.select("h2")).strip()
    if not isinstance(asin, str) or not asin or not title:
        return None
    return Listing(
        asin=asin,
        title=title,
        link=f"{BASE_URL}/dp/{asin}",
        price=_price(_text(card, ".a-price:not(.a-text-price) .a-offscreen")),
        rating=_rating(_text(card, ".a-icon-alt")),
        rating_count=_count(_attr(card, "[aria-label$='ratings']", "aria-label")),
        image_url=_attr(card, "img.s-image", "src"),
    )


def _text(node: Tag, selector: str) -> str | None:
    found = node.select_one(selector)
    return found.get_text(" ", strip=True) or None if found else None


def _attr(node: Tag, selector: str, name: str) -> str | None:
    found = node.select_one(selector)
    value = found.get(name) if found else None
    return value if isinstance(value, str) and value else None


def _price(text: str | None) -> Price | None:
    """Reads "AED 1,234.50" (Amazon may put spaces around the dot)."""
    if not text or CURRENCY not in text:
        return None
    match = re.search(r"\d+(\.\d+)?", re.sub(r"[\s,]", "", text))
    return Price(amount_minor=int(Decimal(match[0]) * 100), currency=CURRENCY) if match else None


def _rating(text: str | None) -> float | None:
    match = re.match(r"\s*(\d(\.\d)?) out of 5", text or "")
    return float(match[1]) if match else None


def _count(text: str | None) -> int | None:
    match = re.search(r"\d[\d,]*", text or "")
    return int(match[0].replace(",", "")) if match else None
