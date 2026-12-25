"""SEO score from measurable rules. It rates the text, it does not predict ranking."""

import re

from app.modules.listing.dto import ListingCheck

TITLE_LENGTH = range(60, 201)
DESCRIPTION_LENGTH = range(800, 2501)
MIN_TAGS = 8
MAX_TAG_LENGTH = 40
MIN_IMAGES = 3


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def name_coverage(text: str, product_name: str) -> float:
    """Share of the product name's words that appear in the text."""
    wanted = _words(product_name)
    return len(wanted & _words(text)) / len(wanted) if wanted else 0.0


def title_score(title: str, product_name: str) -> float:
    points = [
        name_coverage(title, product_name),
        float(len(title) in TITLE_LENGTH),
        float(not title.isupper()),
    ]
    return sum(points) / len(points)


def description_score(description: str, product_name: str) -> float:
    points = [
        name_coverage(description, product_name),
        float(len(description) in DESCRIPTION_LENGTH),
        float("\n- " in description),
    ]
    return sum(points) / len(points)


def tags_score(tags: list[str], product_name: str) -> float:
    points = [
        float(len(tags) >= MIN_TAGS),
        float(all(len(tag) <= MAX_TAG_LENGTH for tag in tags)),
        name_coverage(" ".join(tags), product_name),
    ]
    return sum(points) / len(points)


def evaluate(
    product_name: str, title: str, description: str, tags: list[str], image_count: int | None
) -> tuple[int, list[ListingCheck]]:
    """Score (0 to 100) and checks for the best title, description and tags."""
    results = {
        "Title Optimized": title_score(title, product_name),
        "Description Rich": description_score(description, product_name),
        "Tags Relevant": tags_score(tags, product_name),
    }
    if image_count is not None:
        results["Images Good"] = min(image_count / MIN_IMAGES, 1.0)
    checks = [ListingCheck(label=label, ok=value >= 0.9) for label, value in results.items()]
    return round(100 * sum(results.values()) / len(results)), checks
