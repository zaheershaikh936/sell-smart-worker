# Competitor count — Requirement

`POST /api/v1/competitor-count` returns how many competing listings a product has
on Amazon.ae and Noon. Counts only: no titles, prices, links or images.

## Decisions
- Amazon: up to 3 search pages, sponsored skipped, one per ASIN.
- Noon: only the `noonListings` sent by the backend are judged. Nothing is fetched.
- With a model, only that model family counts (a differently named model such as
  Pro does not). With only a brand, the brand decides. This reading of "same brand
  or model family" is not yet confirmed.
- Code rejects clear cases; the LLM judges the rest in batches of 40.
- A platform that could not be checked is `unavailable`, never 0.
- Only complete answers are cached, for 24 hours, in memory.

## Change log
- 2026-12-26: added.
