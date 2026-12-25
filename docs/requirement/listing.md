# Listing — Requirement

`POST /api/v1/listing/suggest` — `{ productName, referenceTitles?, imageCount? }`.
Streams Server-Sent Events: `status`, `title`, `description`, `tags`, then
`done` (or `error`). `done.data` is the frontend's `ListingSuggestions`: `{ score, checks, titles[3],
descriptions[3], tags[3] }`, best first.

## Decisions
- Web research then writing; no listing is returned if research fails.
- Score and checks are rules in `scoring.py`, not the model's opinion.
- "Images Good" only appears when `imageCount` is sent (3 or more passes).

## Change log
- 2026-12-25: listing suggestions added.
- 2026-12-25: response changed to a stream.
