# Offers — Requirement

`POST /api/v1/offers/suggest`, called by the backend (contract in
`backend/src/modules/products/offers/`).

## Decisions
- No web search: the backend sends the holidays and the allowed offer types.
- Unknown types are dropped and discounts are kept inside the allowed range.
- One retry if a festival has too few usable offers, then 502.

## Change log
- 2026-12-25: offers suggestion added.
