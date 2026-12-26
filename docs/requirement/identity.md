# Identity — Requirement

`POST /api/v1/identity/extract` — `{ productName }` (2–500 characters). Returns
`{ brand, productLine, model, productType, specs, keywords, searchQuery }`.

## Decisions
- No web search.
- Every value except `productType` must come from words in `productName`; code
  drops the rest and returns values as the name writes them.
- `keywords` holds at most 6; `searchQuery` at most 100 characters.

## Change log
- 2026-12-25: identity extraction added.
