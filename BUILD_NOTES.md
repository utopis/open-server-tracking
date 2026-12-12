# Open Server Tracking — Build Notes

## What Was Built

**Open Server Tracking** ("Free Server-Side Tracking") is a standalone self-hosted e-commerce server-side tracking platform built inside `/workspace/standalone-repos-wave2/open-server-tracking` using Python 3.13 + FastAPI + DuckDB (`app/`, managed with `uv`) and Vite + React + TypeScript + Tailwind CSS + Recharts (`web/`, compiled to `web/dist` and served by FastAPI as an SPA on port `8109`).

### Backend (`app/`)
- **`app/config.py`**: `.env` loader/writer with strict validation (rejects `\n`, `\r`, `\x00`, control characters, unknown keys, malformed URLs/IDs/bounds), secret masking (`••••xxxx` — secrets are never returned in API responses), and per-destination `live` vs `dry_run` detection.
- **`app/db.py`**: Thread-safe (`RLock`) DuckDB storage layer (`data/tracking.duckdb`, UTC session timezone) with schema for `events`, `identities`, `identity_edges`, and `deliveries`.
- **`app/identity.py`**: Normalizes and SHA-256 hashes PII (`em`, `ph`, `fn`, `ln`, `ct`, `st`, `zp`, `country`, `external_id`), extracts/synthesizes click IDs (`fbclid` -> `fbc`, `fbp`, `gclid`, `ttclid`), and runs deterministic union-find identity stitching across `identity_edges` with collision protection (refuses to merge profiles with conflicting known email hashes) plus outgoing user-data enrichment.
- **`app/emq.py`**: Real-time 0–10 Event Match Quality (EMQ) diagnostic scorer covering all 13 customer parameters (`em`, `ph`, `fn`, `ln`, `ct`, `st`, `zp`, `country`, `external_id`, `client_ip`, `user_agent`, `fbc`, `fbp`) overall and per event type with concrete fix tips, explicitly tagged `is_estimate: true` with a Meta public-guidance disclaimer.
- **`app/forwarders.py`**: Server-side payload mappers and HTTP forwarders for:
  - **Meta Conversions API** (`POST https://graph.facebook.com/{api_version}/{dataset_id}/events`)
  - **TikTok Events API v1.3** (`POST https://business-api.tiktok.com/open_api/v1.3/event/track/`)
  - **Google Ads Enhanced Conversions** (`POST https://googleads.googleapis.com/v18/customers/{customer_id}:uploadClickConversions`)
  - **Klaviyo Server Events** (`POST https://a.klaviyo.com/api/events/`)
  - Runs in safe `dry_run` mode when keys are blank (recording the exact endpoint and JSON payload that would be sent), with a persistent exponential-backoff retry queue (`30s`, `60s`, `120s`, `240s`, `480s`) and Dead-Letter Queue (`dead_letter` -> inspect, retry, retry-all, discard, delete).
- **`app/pixel_generator.py`**: Generates the copy-paste Shopify Customer Events custom pixel (`analytics.subscribe` for `page_viewed`, `product_viewed`, `product_added_to_cart`, `checkout_started`, `checkout_completed`) and the lightweight 1st-party browser snippet served at `GET /t.js`.
- **`app/seed.py`**: Deterministic synthetic demo dataset (`SEED = 20260412`) for demo store *Velora Goods* (`is_demo = True`), including multi-session stitched journeys, browser+server deduplicated orders, anonymous browsing sessions, and sample `retrying`/`dead_letter` deliveries.
- **`app/main.py`**: FastAPI server with CORS, custom `RequestValidationError` & `ValueError` handlers (4xx on all bad inputs, never 500), HttpOnly `ost_id` first-party cookie setting, CSV/JSON exports with CSV formula-injection escaping, and SPA static serving.

### Frontend (`web/`)
- Obsidian dark-mode AI Commerce UI with persisted `localStorage` (`ost_theme`) light-mode toggle and anti-flash inline `<script>` in `web/index.html`.
- Desktop persistent sidebar (`lg:flex`) and mobile sticky header + slide-over drawer (`lg:hidden`) responsive across `1440px` and `390px`.
- Clear `DEMO DATA` badge and banner whenever no live API keys are configured.
- Footer CTA linking `https://ai-commerce-community.up.railway.app` ("Built for the AI Commerce Community").
- Pages:
  - **Overview (`/`)**: KPI cards (Events Today, Identity Match Rate, Event Deduplication stats card, Est. EMQ Score, Delivery Success), 24h volume & dedup Recharts AreaChart, funnel BarChart, destination delivery health cards, one-click test purchase + dedup trigger.
  - **Live Events (`/events`)**: Auto-refreshing (5s toggleable) live inspector with event type, destination, status, search, and duplicate filters, plus slide-over payload drawer showing EMQ checklist, hashed user data, and exact outbound payloads per destination.
  - **EMQ Scorer (`/emq`)**: Estimate disclaimer banner, overall & per-event-type scores + chart, and full 13-parameter coverage & fix-tip table.
  - **Identities (`/identities`)**: Searchable/filterable stitched profile list and slide-over detail drawer showing identity graph edges, click IDs, event timeline, and profile deletion.
  - **Forwarders & DLQ (`/deliveries`)**: Destination mode cards, All Deliveries / Retry Queue / Dead-Letter Queue tabs, Run Due Retries, Retry All DLQ, per-row Retry/Discard, and payload inspector drawer.
  - **Shopify Pixel (`/pixel`)**: Collector URL customizer, copy-paste Shopify Customer Events pixel code, universal `/t.js` embed & usage example, and live browser `POST /api/collect` tester.
  - **Settings (`/settings`)**: Grouped `.env` configuration with masked secret indicators, clear secret button, and deterministic demo reset.

### Packaging & Ops
- `start.sh` (executable, copies `.env.example` -> `.env`, verifies `PORT` default `8109` is free with clear error if occupied, runs `uv sync --extra dev`, builds `web/dist` if missing, boots Uvicorn).
- `Dockerfile` (multi-stage Node 22 + Python 3.13 `uv`), `docker-compose.yml`, `.env.example`, `.gitignore`, `.dockerignore`, `LICENSE` (MIT), `README.md`.

---

## API & Web Routes

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Service health, demo/live status, destination readiness, DB counts |
| `GET` | `/t.js` | Lightweight 1st-party browser tracking snippet |
| `POST` | `/api/collect` | 1st-party event collector (sets `HttpOnly` `ost_id` cookie, stitches identity, deduplicates by `event_id`, scores EMQ, dispatches forwarders) |
| `POST` | `/api/events/test` | Send synthetic test event (supports `simulate_duplicate` and `simulate_failure_destination`) |
| `GET` | `/api/dashboard` | KPIs, dedup stats, 24h timeline, funnel, and per-destination delivery health |
| `GET` | `/api/events` | Filtered event stream (`event_name`, `source`, `destination`, `status`, `search`, `include_duplicates`) |
| `GET` | `/api/events/{event_row_id}` | Full event detail, EMQ parameter checklist, and outbound delivery payloads |
| `DELETE` | `/api/events/{event_row_id}` | Delete an event and its deliveries |
| `GET` | `/api/identities` | List stitched identity profiles (`search`, `identified_only`) |
| `GET` | `/api/identities/{person_id}` | Stitched profile detail with graph edges and event timeline |
| `DELETE` | `/api/identities/{person_id}` | Forget/delete an identity profile and its edges |
| `GET` | `/api/emq` | Real-time estimated EMQ report (0–10 per parameter across all 13 keys + per event type + fix tips) |
| `GET` | `/api/deliveries` | List deliveries (`destination`, `status`, `mode`) with queue summary counts |
| `POST` | `/api/deliveries/{delivery_id}/retry` | Retry a delivery from `retrying` or `dead_letter` |
| `POST` | `/api/deliveries/{delivery_id}/discard` | Discard a delivery |
| `DELETE` | `/api/deliveries/{delivery_id}` | Delete a delivery record |
| `POST` | `/api/deliveries/dlq/retry-all` | Retry all `dead_letter` deliveries |
| `POST` | `/api/deliveries/process-queue` | Process all due `retrying` deliveries |
| `GET` | `/api/pixel/shopify` | Generate Shopify Customer Events custom pixel + `/t.js` snippet |
| `GET` | `/api/export/events` | Export events (`format=csv` or `format=json`) |
| `GET` | `/api/export/identities` | Export stitched identities (`format=csv` or `format=json`) |
| `GET` | `/api/export/deliveries` | Export delivery logs (`format=csv` or `format=json`) |
| `GET` | `/api/settings` | Read settings metadata and masked secret status (never returns raw secrets) |
| `PUT` | `/api/settings` | Validate and update `.env` settings (rejects newline/control-char injection) |
| `POST` | `/api/demo/reset` | Reset deterministic synthetic demo dataset |
| `GET` | `/{full_path:path}` | Serves compiled SPA (`web/dist/index.html`) and static assets; 404 JSON on unknown `/api/*` |

---

## Observed Test, Build & Live Verification Results

### 1. Python Backend Tests (`uv run pytest -q`)
- **Command:** `uv run pytest -q`
- **Observed Result:** `9 passed, 1 warning in 27.45s` (exit code `0`).
- **Issues found & fixed during test development:**
  1. DuckDB `TIMESTAMP` returns naive UTC `datetime` values; fixed timezone comparison in `app/identity.py` (`_ensure_utc`) and set `SET TimeZone = 'UTC'` in `app/db.py`.
  2. Pydantic v2 embeds raw `ValueError` instances in `exc.errors()[]["ctx"]["error"]`; fixed `validation_exception_handler` in `app/main.py` to serialize safe `{loc, msg, type}` error dicts so invalid payloads always return HTTP `422` JSON instead of `500`.

### 2. Frontend Install, Build & Typecheck
- **Command:** `cd web && npm install && npm run build && npx tsc --noEmit`
- **Observed Result:** Exit code `0`, `0` TypeScript errors, `0` npm audit vulnerabilities.
- **Bundle Output (`vite v6.4.6`):**
  - `dist/index.html`: `1.05 kB` (gzip `0.54 kB`)
  - `dist/assets/index-CNuEEcX-.css`: `21.20 kB` (gzip `4.76 kB`)
  - `dist/assets/index-C6DQ0Pnr.js`: `645.52 kB` (gzip `178.90 kB`)
  - Built in `2.45s` (`2003 modules transformed`).

### 3. Live Server Boot (`./start.sh`) & Full `curl` Route Verification
- Booted `./start.sh` on port `8109`: copied `.env.example` -> `.env`, synced `uv`, started Uvicorn (`http://0.0.0.0:8109`).
- Verified `./start.sh` fails cleanly with `"Port 8109 is already in use"` when invoked while port `8109` is occupied.
- Exercised **43 live `curl` checks** across SPA routes, `/t.js`, all `GET`/`POST`/`PUT`/`DELETE` endpoints, CSV/JSON exports, `event_id` deduplication, secret masking, retry/DLQ flows, demo reset, and bad inputs (`422` on invalid/negative/malformed collect payloads, `400` on `.env` newline injection / bad export format / `javascript:` collector URL, `404` on missing records & unknown `/api/*` routes): **all 43 passed, zero 500 responses**.
- Stopped the live server and confirmed port `8109` is free.
