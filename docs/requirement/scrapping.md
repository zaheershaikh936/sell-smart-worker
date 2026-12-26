# Scrapping — Requirement

## Amazon ratings and reviews (amazon.ae)
`GET /api/v1/scrapping/amazon/reviews/{asin}[?refresh=true]`.
Errors: 400, 401, 404, 502.

## Decisions
- Public product page only (chosen 2026-12-26): no Amazon account.
- Playwright loads the page, BeautifulSoup reads it.
- Up to 3 loads for a failed or review-less page; a refusal is not retried.
  No CAPTCHA solving or proxy rotation.
- Cached in memory for 1 hour.

## Open items
- Noon.
- Review photos are not returned.

## Change log
- 2026-12-26: Amazon ratings and reviews added.

## Amazon competitors
`POST /api/v1/scrapping/amazon/competitors` — `{ asins[1..20], limit? }`, streamed:
`product` or `failed` per ASIN, then `done`.

- A competitor is a similar rival product, not another seller of the same ASIN
  (assumed; not yet confirmed).
- The LLM writes generic search words. The same brand, sponsored results, the
  requested ASINs and prices outside 0.4x–2.5x are dropped, then the LLM picks. All values come from Amazon.
- A refusal from Amazon stops the remaining loads.
- Amazon only: Noon blocks automated access.

Change log: 2026-12-26 added.
