# Pricing — Requirement

`POST /api/v1/pricing/suggest-price` — product name plus Google Shopping, Amazon
and Noon listings. Returns one number in AED in `data`.

## Decisions
- "Best minimum price" = slightly under the lowest matching new item
  (`PRICE_UNDERCUT_PERCENT`, default 1: assumed, not yet confirmed).
- Groq browser search, then a strict JSON match. The maths is done in code.
- Prices under 60% of the median are ignored. Non-AED prices are ignored.
- At most 40 priced listings per source are sent to the model.
- If web search fails, only the supplied listings are used.

## Open items
- No cost price is known, so a suggestion can be below the seller's cost.

## Change log
- 2026-12-25: price suggestion added.
- Confirmed products send `exactListingsOnly: true`. The worker uses the priced
  matches supplied by the API and returns 404 when there are none. Web search
  and model matching still apply to unconfirmed searches.
