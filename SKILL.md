---
name: open-server-tracking
description: Operate, configure, and test Open Server Tracking (self-hosted FastAPI + DuckDB first-party event collector, identity stitcher, EMQ estimator, Shopify Web Pixel generator, and CAPI forwarder on port 8109).
---

# Open Server Tracking — Agent Skill

Use this skill to boot, configure, send test/live events to, diagnose EMQ on, and manage delivery queues for **Open Server Tracking** locally on `http://localhost:8109`.

---

## 1. Boot & Health Check

Start the server with one command (creates `.env` from `.env.example`, checks port `8109`, syncs `uv`, builds `web/dist` if missing, seeds demo data on first run):

```bash
./start.sh
```

Override the port if `8109` is busy:

```bash
PORT=8119 ./start.sh
```

Verify health:

```bash
curl -s http://localhost:8109/api/health
```

Expected response includes `"status": "ok"`, `"service": "open-server-tracking"`, `"is_demo_mode"`, `"destinations"`, and `"counts"` (`events`, `identities`, `deliveries`).

---

## 2. Live REST API Reference

Base URL: `http://localhost:8109`

### Health, Dashboard & Tracker Snippet
- `GET /api/health` — Service status, collector URL, demo/live destination status, and table counts.
- `GET /api/dashboard` — KPIs (events today/24h, dedup rate, match rate, EMQ estimate, delivery success rate, purchases, revenue), destination breakdown, funnel, and 24h hourly timeline.
- `GET /t.js` — First-party JavaScript tracker snippet for non-Shopify / headless landing pages.

### Event Collection & Inspection
- `POST /api/collect` — Ingest a first-party event (`PageView`, `ViewContent`, `AddToCart`, `InitiateCheckout`, `Purchase`), hash PII (SHA-256), stitch identity, deduplicate by `(event_id, event_name)`, set `HttpOnly` `ost_id` cookie, and dispatch to destinations:
  ```bash
  curl -s -X POST http://localhost:8109/api/collect \
    -H "Content-Type: application/json" \
    -d '{
      "event_id": "order_10482",
      "event_name": "Purchase",
      "source": "server",
      "event_source_url": "https://yourbrand.com/thank-you",
      "value": 128.0,
      "currency": "USD",
      "order_id": "10482",
      "content_ids": ["SKU-001"],
      "user_data": {"email": "buyer@example.com", "phone": "+14155550199", "fbclid": "IwAR_abc123"}
    }'
  ```
- `POST /api/events/test` — Send a synthetic test event (supports `simulate_duplicate: true` and `simulate_failure_destination: "meta"|"tiktok"|"google_ads"|"klaviyo"`):
  ```bash
  curl -s -X POST http://localhost:8109/api/events/test \
    -H "Content-Type: application/json" \
    -d '{"event_name":"Purchase","value":119.0,"currency":"USD","simulate_duplicate":true}'
  ```
- `GET /api/events?event_name=Purchase&destination=meta&status=delivered&include_duplicates=true&limit=50&offset=0`
- `GET /api/events/{event_row_id}` — Full event detail including hashed `user_data`, `raw_payload`, `emq_checklist`, and `deliveries`.
- `DELETE /api/events/{event_row_id}` — Delete an event and its deliveries.

### Identity Graph & EMQ Diagnostics
- `GET /api/identities?search=...&identified_only=true&limit=50&offset=0`
- `GET /api/identities/{person_id}` — Stitched profile with visitor IDs, hashed emails/phones, click IDs, edges, and recent events.
- `DELETE /api/identities/{person_id}` — Delete an identity profile and its edges.
- `GET /api/emq` — Real-time Event Match Quality (0–10 estimate) overall, per event type, and per Meta CAPI parameter with fix recommendations.

### Delivery Queue & Dead-Letter Queue (DLQ)
- `GET /api/deliveries?destination=meta&status=dead_letter&mode=live&limit=50&offset=0`
- `POST /api/deliveries/{delivery_id}/retry` — Retry a single delivery immediately.
- `POST /api/deliveries/{delivery_id}/discard` — Mark a delivery as discarded.
- `DELETE /api/deliveries/{delivery_id}` — Delete a delivery record.
- `POST /api/deliveries/dlq/retry-all` — Retry up to 100 `dead_letter` deliveries.
- `POST /api/deliveries/process-queue` — Process all due exponential-backoff retries.

### Shopify Web Pixel, Exports, Settings & Demo Reset
- `GET /api/pixel/shopify?collector_url=https://t.yourbrand.com` — Generate copy-paste Shopify Customer Events custom pixel + `/t.js` embed tag.
- `GET /api/export/events?format=csv&event_name=Purchase&include_duplicates=false` (`format`: `csv` | `json`)
- `GET /api/export/identities?format=csv` (`format`: `csv` | `json`)
- `GET /api/export/deliveries?format=csv` (`format`: `csv` | `json`)
- `GET /api/settings` — Masked `.env` fields and live/dry-run destination statuses.
- `PUT /api/settings` — Persist managed `.env` settings (`{"settings": {...}}`):
  ```bash
  curl -s -X PUT http://localhost:8109/api/settings \
    -H "Content-Type: application/json" \
    -d '{"settings":{"BRAND_NAME":"Acme Goods","COLLECTOR_PUBLIC_URL":"https://t.acmegoods.com","META_DATASET_ID":"123456789012345","META_ACCESS_TOKEN":"EAAG..."}}'
  ```
- `POST /api/demo/reset` — Reset DuckDB to the deterministic Velora Goods demo dataset.

---

## 3. Environment Variables (`.env`)

| Key | Default | Unlocks / Purpose | How to Obtain |
|---|---|---|---|
| `PORT` | `8109` | Local HTTP port | Any free local port. |
| `HOST` | `0.0.0.0` | Server bind interface | Leave as `0.0.0.0`. |
| `DUCKDB_PATH` | `./data/tracking.duckdb` | DuckDB storage path | Created automatically under `data/`. |
| `BRAND_NAME` | `Velora Goods` | Header & pixel comment label | Your brand name. |
| `COLLECTOR_PUBLIC_URL` | `http://localhost:8109` | Public HTTPS collector URL for pixels | Your first-party subdomain (e.g. `https://t.yourbrand.com`). |
| `COOKIE_DOMAIN` | *(blank)* | `ost_id` cookie Domain attribute | Optional `.yourbrand.com` when deployed on subdomain. |
| `COOKIE_MAX_AGE_DAYS` | `400` | First-party cookie lifetime (1–400) | Integer days. |
| `CONSENT_DEFAULT_GRANTED` | `true` | Default consent when omitted | `true` or `false`. |
| `META_DATASET_ID`, `META_ACCESS_TOKEN` | *(blank)* | Live Meta Conversions API | Meta Events Manager → Data Sources → Settings → CAPI. |
| `META_TEST_EVENT_CODE`, `META_API_VERSION` | *(blank)* / `v21.0` | Meta Test Events & Graph version | Events Manager → Test Events. |
| `TIKTOK_PIXEL_CODE`, `TIKTOK_ACCESS_TOKEN` | *(blank)* | Live TikTok Events API | TikTok Ads Manager → Assets → Events → Web Events. |
| `TIKTOK_TEST_EVENT_CODE` | *(blank)* | TikTok Test Events verification | TikTok Events Manager → Test Events. |
| `GOOGLE_ADS_CUSTOMER_ID`, `GOOGLE_ADS_CONVERSION_ACTION_ID`, `GOOGLE_ADS_DEVELOPER_TOKEN`, `GOOGLE_ADS_ACCESS_TOKEN` | *(blank)* | Live Google Ads Enhanced Conversions | Google Ads → API Center & Conversion Actions. |
| `KLAVIYO_PRIVATE_API_KEY`, `KLAVIYO_API_REVISION` | *(blank)* / `2024-10-15` | Live Klaviyo Server Events | Klaviyo → Settings → API Keys (`Events: Write`). |

---

## 4. Operator Workflows

1. **Connect Live Meta CAPI & Verify with Test Events**
   - Call `PUT /api/settings` with `META_DATASET_ID`, `META_ACCESS_TOKEN`, and `META_TEST_EVENT_CODE`.
   - Call `POST /api/events/test` with `{"event_name": "Purchase", "simulate_duplicate": true}`.
   - Inspect the returned `deliveries` and verify `status: "delivered"` and `deduplicated: true` on the duplicate copy.

2. **Generate a Production Shopify Customer Events Pixel**
   - Set `COLLECTOR_PUBLIC_URL` to `https://t.yourbrand.com` via `PUT /api/settings`.
   - Call `GET /api/pixel/shopify` and hand the user the exact `shopify_pixel_code` to paste into Shopify Admin → Settings → Customer events → Add custom pixel.

3. **Diagnose & Improve Event Match Quality (EMQ)**
   - Call `GET /api/emq` and inspect parameters with lowest coverage (e.g., `ph`, `zp`, `external_id`, `fbc`).
   - Recommend specific storefront/pixel changes to raise Purchase EMQ above 8.0/10.

4. **Recover Failed Deliveries from the Dead-Letter Queue**
   - Query `GET /api/deliveries?status=dead_letter` to inspect `error_message` and `http_status` (e.g., expired OAuth token).
   - After fixing credentials via `PUT /api/settings`, run `POST /api/deliveries/dlq/retry-all` and confirm recovery.

5. **Audit Stitched Identities & Export Conversion Logs**
   - Query `GET /api/identities?identified_only=true` to inspect cross-session stitching (click IDs + hashed email/phone).
   - Export clean deduplicated purchase events via `GET /api/export/events?format=csv&event_name=Purchase&include_duplicates=false`.

---

## 5. Troubleshooting

- **Port 8109 already in use:** Run `PORT=8119 ./start.sh` or stop the process using port `8109` (`lsof -iTCP:8109 -sTCP:LISTEN`).
- **Missing `uv` or Node.js:** Install `uv` with `curl -LsSf https://astral.sh/uv/install.sh | sh` and Node.js 20+.
- **Resetting the database:** Call `POST /api/demo/reset` or run `uv run python -m app.seed`, or delete `data/tracking.duckdb*` and restart `./start.sh`.
- **Destinations stuck in `dry_run`:** Check `GET /api/health` → `destinations.<name>.missing` to see which required `.env` keys are unset.
