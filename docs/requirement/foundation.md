# Foundation — Requirement

## Endpoints
- `GET /api/v1/health` — process is running.
- `GET /api/v1/health/ready` — MongoDB and Redis state; 503 if a configured one is down.
- `GET /api/v1/internal/ping` — needs `X-Internal-Api-Key`.

## Open items
- What jobs this worker runs, and how the API hands them over (BullMQ queue or HTTP).

## Change log
- 2026-12-25: boilerplate added.
