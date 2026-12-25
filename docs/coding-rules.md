# Project Rules — Python Worker (SellSmart)

Adapted from `backend/docs/coding-rules.md`. Follow them on every change.

## Code
1. Functions are at most 50–60 lines and do one thing. Files are at most ~300 lines.
2. Full type hints; `mypy --strict` passes. Avoid `Any` where a real type exists.
3. No magic numbers or strings: use `common/constants.py` or settings.
4. Search for existing code before adding new code. No unused code.

## Architecture
5. Controller = HTTP only. Service = business logic, no `Request`/`Response`.
6. A repository is the only place that touches a database collection.
7. One owner per collection. The NestJS API owns its collections: do not write them from here.
8. One folder per feature under `app/modules/`. Split separate jobs into sub-feature folders.
9. Outside services sit behind an adapter in `app/integrations/`.
10. Shared code goes in `app/common/`.

```
app/modules/<feature>/
├─ controller.py    # HTTP only
├─ service.py       # business logic
├─ repository.py    # only if it owns a collection
└─ dto.py           # request and response models
```

Register each new router in `app/app_setup.py`.

## API
11. `/api/v1/...`, plural nouns.
12. Request models set `model_config = ConfigDict(extra="forbid")`.
13. Success: `{ status, success: true, message, data }`. Failure: `{ status, success: false, message }`.
14. List endpoints are paginated with a maximum limit.

## Security and config
15. Read environment variables only in `app/config/settings.py`. Never commit `.env`.
16. Every non-health route requires authentication.
17. Never log secrets, tokens or personal data. Use `logging`, never `print`.

## Quality
18. Unit test every service method; test each endpoint's happy path and one failure.
19. `make check` passes before a task is finished.
20. Record requirements in `docs/requirement/<module>.md` with a change log. Never invent data.
