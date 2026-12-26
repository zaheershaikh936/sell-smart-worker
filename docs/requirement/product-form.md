# Product form — Requirement

`POST /api/v1/product-form/questions` — `{ productName }` (2–200 characters).
Returns `{ category, productType, fields[] }`: the questions a seller answers so
the exact product can be found on Amazon.ae and Noon.

## Decisions
- Web search first, then a strict-schema answer. Search is cut off after 10 s and
  each model attempt after 6 s.
- 3–8 fields, at most 4 required, always a brand field. Price, stock and
  condition are never asked.
- Code drops options not written in the search notes, and values not in the name.
  A `select` with fewer than 2 options becomes `text`.
- If the search fails, all fields are `text`, and the form is not cached.
- Cached in memory for 7 days by normalised name; lost on restart.

## Change log
- 2026-12-26: added.
