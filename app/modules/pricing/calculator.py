"""The price maths, kept out of the LLM so it is repeatable."""

import re
from statistics import median

# Anything this far under the median is treated as a wrong item or a scam.
MIN_SHARE_OF_MEDIAN = 0.6


def quoted_prices(prices: list[float], notes: str) -> list[float]:
    """Keeps only web prices that really appear in the search notes."""
    found = {float(number.replace(",", "")) for number in re.findall(r"\d[\d,]*(?:\.\d+)?", notes)}
    return [price for price in prices if price > 0 and price in found]


def suggest_price(prices: list[float], undercut_percent: float) -> float | None:
    """A little under the lowest believable price."""
    if not prices:
        return None
    floor = median(prices) * MIN_SHARE_OF_MEDIAN
    lowest = min(price for price in prices if price >= floor)
    return round(lowest * (1 - undercut_percent / 100), 2)
