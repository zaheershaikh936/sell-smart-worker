# Foundation — Requirement

## Endpoints
- `GET /api/v1/health` — process is running.
- `GET /api/v1/health/ready` — MongoDB and Redis state; 503 if a configured one is down.
- `GET /api/v1/internal/ping` — needs `X-Internal-Api-Key`.

## Open items
- What jobs this worker runs, and how the API hands them over (BullMQ queue or HTTP).

## Change log
- 2026-12-25: boilerplate added.
- 2026-12-26: added Sentry (errors, traces, warning and error logs). Off without
  `SENTRY_DSN` and in tests. Bodies, headers, cookies, query strings, local
  variables and model prompts or answers are not collected.
- 2026-12-26: named spans (`worker.*`), JSON logs in production, configurable
  trace sample rate, health checks not traced, no trace headers to outside sites.
