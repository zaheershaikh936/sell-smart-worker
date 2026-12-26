start the server: .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
# SellSmart Worker

FastAPI service (Python 3.12 or newer).
## Run
```bash
make install              # create .venv and install packages
cp -n .env.example .env   # then set INTERNAL_API_KEY
make dev                  # http://127.0.0.1:5000, docs at /docs
make check                # lint, types, tests
```

On macOS, AirPlay Receiver also uses port 5000, so `localhost:5000` returns 403.
Use `127.0.0.1:5000`, or turn it off in System Settings > General > AirDrop & Handoff.


## Layout
```
app/
├─ main.py            # ASGI entry point
├─ app_setup.py       # middleware, CORS, error handlers, routes
├─ config/            # validated settings
├─ common/            # responses, errors, logging, security, constants
├─ database/          # MongoDB and Redis connections
├─ integrations/llm/  # reusable LLM client: Gemini, with Groq as backup
└─ modules/
   ├─ health/         # liveness and readiness
   ├─ internal/       # service-to-service routes (API key)
   ├─ pricing/        # price suggestion (Groq)
   ├─ listing/        # titles, descriptions and tags
   ├─ offers/         # festival offers
   ├─ identity/       # what identifies a product
   └─ scrapping/amazon/  # ratings and reviews from amazon.ae
tests/
docs/                 # coding rules and requirements
```

See [docs/coding-rules.md](docs/coding-rules.md).

## CORS
Set `CORS_ORIGIN` to a comma-separated list of exact origins. `*` is rejected.
CORS only limits browsers; it does not replace the API key.

## Start on a virtual server (Ubuntu 24.04)

1. Install the tools and create a service user (on the server):
   ```bash
   sudo apt update && sudo apt install -y python3 python3-venv rsync
   sudo useradd --system --create-home sellsmart
   sudo mkdir -p /opt/sellsmart-worker && sudo chown $USER /opt/sellsmart-worker
   ```
2. Copy the code (from your computer, inside this folder):
   ```bash
   rsync -av --exclude .venv --exclude .env --exclude '*cache*' --exclude .browsers ./ USER@SERVER_IP:/opt/sellsmart-worker/
   ```
3. Install packages and configure (on the server):
   ```bash
   cd /opt/sellsmart-worker
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   sudo .venv/bin/playwright install-deps chromium
   PLAYWRIGHT_BROWSERS_PATH=$PWD/.browsers .venv/bin/playwright install chromium
   cp -n .env.example .env
   nano .env   # APP_ENV=production, INTERNAL_API_KEY, CORS_ORIGIN
   sudo chown sellsmart .env && sudo chmod 600 .env
   ```
4. Start it, and keep it running after reboots:
   ```bash
   sudo cp deploy/sellsmart-worker.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now sellsmart-worker
   curl http://127.0.0.1:5000/api/v1/health
   ```

Logs: `journalctl -u sellsmart-worker -f`. Restart after an update:
`sudo systemctl restart sellsmart-worker`.

The service listens on `127.0.0.1` only. To reach it from another machine, put
Nginx or Caddy with HTTPS in front of port 5000 rather than opening the port.


## Suggest a price
`POST /api/v1/pricing/suggest-price` with the `X-Internal-Api-Key` header.
```json
{
  "productName": "Apple MacBook Pro M5 Pro 24GB 1TB 14 inch",
  "googleShopping": [{ "title": "...", "price": { "amountMinor": 999900, "currency": "AED" } }],
  "amazon": [{ "title": "...", "price": 9799.0 }],
  "noon": []
}
```
Success: `{"status":200,"success":true,"message":"Price suggested","data":9701.01}`.
The price is in AED: the lowest believable matching price, less
`PRICE_UNDERCUT_PERCENT`. Errors: 400, 401, 404 (nothing comparable), 429, 502, 503.

## Calling the LLM from another module
Add `llm: LlmDep` to a route dependency and call `complete`, `search_web` or
`extract` (see `app/integrations/llm/client.py`).

## Suggest a listing (stream)
`POST /api/v1/listing/suggest` with `{ "productName", "referenceTitles"?, "imageCount"? }`
answers with Server-Sent Events (`curl -N` to watch):

| Event | Data |
| --- | --- |
| `status` | `{ message }` |
| `title`, `description` | `{ index, text }` |
| `tags` | `{ index, tags }` |
| `done` | standard success shape; `data` has `score`, `checks` and the ranked lists |
| `error` | `{ status, success: false, message }` |

## LLM providers
`client.py` tries Gemini (`GEMINI_API_KEY`, `GEMINI_MODEL`) and then Groq
(`GROQ_API_KEY`, `GROQ_MODEL`). Web search always uses Groq. To add a provider,
subclass `LlmProvider` and list it in `build_llm_client`.

Order: the Gemini model, the Gemini backup model, the Groq model, the Groq backup
model. Web search uses the two Groq models.

## Suggest festival offers
`POST /api/v1/offers/suggest` with `{ productName, priceAed, minOffersPerFestival,
festivals, offerTypes }`. Returns `data.festivals[].offers[]` with `offerType`,
`title`, `tag`, `description`, `discountPercent` and `isBest`. Offers outside
`offerTypes` or their discount ranges are never returned.

## Amazon ratings and reviews (amazon.ae)
Needs Chromium once: `.venv/bin/playwright install chromium`.

`GET /api/v1/scrapping/amazon/reviews/{asin}[?refresh=true]` with the
`X-Internal-Api-Key` header. Returns `title`, `rating`, `ratingCount`,
`ratingBreakdown` and `reviews`. Results are cached in memory for 1 hour.

Only the reviews shown on the product page are returned (about 13): Amazon
requires a sign-in for the full list. Amazon's terms do not allow scraping; it
may refuse requests (502), and a change to its HTML can break the parser.

## Amazon competitors (stream)
`POST /api/v1/scrapping/amazon/competitors` with `{ "asins": ["..."], "limit": 5 }`
(1–20 ASINs). Server-Sent Events: `product` or `failed` for each ASIN as it
finishes, then `done`.

## Product questions
`POST /api/v1/product-form/questions` with `{ "productName": "iphone 17" }` returns
the questions that pin down the exact product (see `docs/requirement/product-form.md`).

## Competitor count
`POST /api/v1/competitor-count` returns listing counts for Amazon.ae and Noon
(see `docs/requirement/competitor-count.md`).
