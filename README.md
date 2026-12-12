# Open Server Tracking — Free Self-Hosted Server-Side Tracking for E-Commerce

Stop paying **$150–$500+/mo** for third-party server-side tracking proxies just to keep your ad pixels fed, deduplicated, and stitched to first-party customer identities.

**Open Server Tracking** is a free, open-source, obsidian dark-mode (with light-mode toggle) self-hosted server-side tracking collector, identity stitcher, EMQ estimator, and Conversions API forwarder built for the **[AI Commerce Community](https://ai-commerce-community.up.railway.app)**. Run it locally or on your own server for **$0/mo** — no per-event overages, no lock-in, and your customer data stays on infrastructure you control.

---

## What It Does

- **First-Party Event Collector (`POST /api/collect` + `/t.js`):** Captures `PageView`, `ViewContent`, `AddToCart`, `InitiateCheckout`, and `Purchase` with strict schema validation, sets a durable `HttpOnly` first-party `ost_id` cookie (up to 400 days), and ships a lightweight `/t.js` snippet for any landing page or headless storefront.
- **Deterministic Identity Stitching & SHA-256 Hashing:** Normalizes and SHA-256 hashes emails, phones, names, addresses, and external IDs on ingest, stitches multi-session visitors via click IDs (`fbclid`, `gclid`, `ttclid`, `fbc`, `fbp`) and hashed identifiers (without merging conflicting known emails), and lets you inspect every stitched profile in the **Identities** view.
- **`event_id` Deduplication:** Counts browser pixel and server copies of the same `(event_id, event_name)` once, suppresses duplicate outbound deliveries so ad platforms do not double-count purchases, and reports real-time dedup stats on the dashboard.
- **Real-Time Event Match Quality (EMQ) Estimator:** Scores all 13 Meta CAPI customer parameters (`em`, `ph`, `fn`, `ln`, `ct`, `st`, `zp`, `country`, `external_id`, `client_ip`, `user_agent`, `fbc`, `fbp`) on a `0–10` scale overall and per event type, paired with concrete fix tips. *(Clearly labeled as an estimate modeled on Meta's public guidance — not Meta's official EMQ score.)*
- **Copy-Paste Shopify Customer Events Web Pixel Generator:** Generates a ready-to-paste Shopify custom pixel (`Settings -> Customer events`) subscribing via `analytics.subscribe` to `page_viewed`, `product_viewed`, `product_added_to_cart`, `checkout_started`, and `checkout_completed` with one-click copy.
- **Server-Side Forwarders + Retry Queue & Dead-Letter Queue:** Maps payloads directly to the public HTTP APIs for **Meta Conversions API**, **TikTok Events API**, **Google Ads Enhanced Conversions**, and **Klaviyo Server Events**. Runs safely in **DEMO / DRY-RUN** mode when no keys are configured (showing the exact JSON payload that would be sent), with persistent exponential-backoff retries and a Dead-Letter Queue (inspect, retry, retry-all, or discard).
- **Live Event Inspector & Exports:** Auto-refreshing event stream with event type, destination, and status filters, a slide-over payload inspector drawer, dashboard KPIs, and one-click CSV/JSON exports.

---

## Option 1 · 1-Prompt Setup (Claude Code / Antigravity / Cursor) — Fastest

> **Built-in AI Agent Support:** This repo ships with [`SKILL.md`](SKILL.md) and [`CLAUDE.md`](CLAUDE.md) so Claude Code, Antigravity, and Cursor automatically know how to boot the collector, wire up Meta/TikTok/Google/Klaviyo keys, test deduplication & EMQ, and generate your Shopify Web Pixel via the local REST API.

Paste this single sentence into Claude Code, Antigravity, or Cursor:

> *"Clone `https://github.com/utopis/open-server-tracking`, run `./start.sh`, and give me the local URL so I can open Open Server Tracking, inspect the live events and EMQ diagnostics, and copy my Shopify Customer Events pixel."*

---

## Option 2 · 1-Command Terminal Setup (Mac / Linux)

Requires Python 3.13+, [`uv`](https://docs.astral.sh/uv/), and Node.js 20+:

```bash
git clone https://github.com/utopis/open-server-tracking.git && cd open-server-tracking && ./start.sh
```

Then open **`http://localhost:8109`** in your browser.

`./start.sh` automatically copies `.env.example` to `.env` on first run, checks that port `8109` is free, syncs Python dependencies with `uv`, builds `web/dist` if missing, seeds deterministic demo data on an empty database, and starts the server.

Reset the deterministic synthetic demo dataset at any time:

```bash
uv run python -m app.seed
```

---

## Option 3 · Docker

Prefer running in a container?

```bash
git clone https://github.com/utopis/open-server-tracking.git
cd open-server-tracking
docker compose up --build
```

Then open **`http://localhost:8109`**. Your DuckDB database persists in `./data`.

*(You can also run `USE_DOCKER=1 ./start.sh` to verify port availability and start via Docker Compose in detached mode.)*

---

## Configuration Reference (`.env`)

Out of the box, Open Server Tracking boots in **DEMO / DRY-RUN** mode with zero external API calls. Configure credentials in the **Settings** UI (`/settings`) or directly in `.env`. Secrets are stored locally in `.env`, masked in the UI, and never returned in API responses.

| Env Variable | Default | Required For | Notes |
|---|---|---|---|
| `PORT` | `8109` | HTTP server port | Change if `8109` is already in use. |
| `HOST` | `0.0.0.0` | Bind interface | Local server bind host. |
| `DUCKDB_PATH` | `./data/tracking.duckdb` | Local DuckDB storage | Single-file analytical database for events, identities, and deliveries. |
| `BRAND_NAME` | `Velora Goods` | Dashboard header & pixel comments | Demo placeholder store name; replace with your brand. |
| `COLLECTOR_PUBLIC_URL` | `http://localhost:8109` | Shopify Web Pixel & `/t.js` | Set to your public HTTPS endpoint (e.g. `https://t.yourbrand.com`) in production. |
| `COOKIE_DOMAIN` | *(blank)* | `ost_id` first-party cookie | Optional `.yourbrand.com` domain attribute when deployed on a brand subdomain. |
| `COOKIE_MAX_AGE_DAYS` | `400` | `ost_id` cookie lifetime | Integer between `1` and `400`. |
| `CONSENT_DEFAULT_GRANTED` | `true` | Default consent handling | `true` or `false` when an event omits explicit consent flags. |
| `META_DATASET_ID` | *(blank)* | Meta Conversions API (live) | Dataset / Pixel ID from Meta Events Manager. |
| `META_ACCESS_TOKEN` | *(blank)* | Meta Conversions API (live) | Conversions API access token (secret). |
| `META_TEST_EVENT_CODE` | *(blank)* | Meta Test Events verification | Optional code from Events Manager -> Test Events. |
| `META_API_VERSION` | `v21.0` | Meta Graph API version | Format `vXX.X`. |
| `TIKTOK_PIXEL_CODE` | *(blank)* | TikTok Events API (live) | Web Pixel / Event Source ID from TikTok Ads Manager. |
| `TIKTOK_ACCESS_TOKEN` | *(blank)* | TikTok Events API (live) | Events API access token (secret). |
| `TIKTOK_TEST_EVENT_CODE` | *(blank)* | TikTok Test Events verification | Optional code from TikTok Events Manager -> Test Events. |
| `GOOGLE_ADS_CUSTOMER_ID` | *(blank)* | Google Ads Enhanced Conversions | 10-digit Customer ID (`123-456-7890`). |
| `GOOGLE_ADS_CONVERSION_ACTION_ID` | *(blank)* | Google Ads Enhanced Conversions | Numeric conversion action ID. |
| `GOOGLE_ADS_DEVELOPER_TOKEN` | *(blank)* | Google Ads Enhanced Conversions | Developer token from Google Ads API Center (secret). |
| `GOOGLE_ADS_ACCESS_TOKEN` | *(blank)* | Google Ads Enhanced Conversions | OAuth2 Bearer token with `adwords` scope (secret). |
| `KLAVIYO_PRIVATE_API_KEY` | *(blank)* | Klaviyo Server Events (live) | Private API key with `Events: Write` scope (secret). |
| `KLAVIYO_API_REVISION` | `2024-10-15` | Klaviyo API revision header | Format `YYYY-MM-DD`. |

---

## Live-Mode Setup Steps

1. **Deploy on a first-party HTTPS subdomain** (recommended: `https://t.yourbrand.com` pointing to this container/server) and set `COLLECTOR_PUBLIC_URL` in **Settings**.
2. **Shopify Customer Events Custom Pixel:**
   - Open **Shopify Pixel** (`/pixel`) in Open Server Tracking and copy the generated pixel code.
   - In Shopify Admin, go to **Settings -> Customer events -> Add custom pixel**, paste the code, save, and click **Connect**.
   - Optional (non-Shopify landing pages): include `<script defer src="https://t.yourbrand.com/t.js"></script>` in `<head>`.
3. **Meta Conversions API:**
   - In Meta Events Manager -> Data Sources -> Settings, copy your **Dataset ID** and generate a **Conversions API Access Token**.
   - Paste both in **Settings** (optionally add a `META_TEST_EVENT_CODE` first to verify events inside Meta's Test Events tab).
4. **TikTok Events API:**
   - In TikTok Ads Manager -> Assets -> Events -> Web Events -> Settings, copy your **Pixel ID** and generate an **Access Token**.
   - Paste both in **Settings** and send a test event to confirm `200 OK` delivery.
5. **Google Ads Enhanced Conversions:**
   - Enable Enhanced Conversions for Web on your conversion action in Google Ads.
   - Add your **Customer ID**, **Conversion Action ID**, **Developer Token**, and **OAuth2 Access Token** in **Settings**.
6. **Klaviyo Server Events:**
   - In Klaviyo -> Settings -> API Keys, create a **Private API Key** with `Events: Write` scope and paste it into **Settings**.
   - Events for stitched visitors with a known email, phone, or external ID are forwarded (`Viewed Product`, `Added to Cart`, `Started Checkout`, `Placed Order`); anonymous visitors are cleanly skipped until identified.

---

## Honest Limitations

- **Safari ITP still applies on Shopify storefronts:** Since Safari 16.4, server-set cookies from an IP range that differs from the main storefront's IP are capped at 7 days — and a Shopify-hosted storefront's IP will not match your self-hosted collector. Paid server-side tracking tools face the exact same browser rule. Real long-term durability comes from **identity stitching** (email, phone, customer ID, and click IDs captured at checkout or login), not the cookie alone. Headless sites served from your own infrastructure can maintain full-length first-party cookies.
- **Shopify Web Pixels run in a strict sandbox:** Direct DOM access is restricted inside Customer Events custom pixels. Standard checkout contact fields, customer data, and URL click parameters work inside the pixel; for landing pages outside Shopify, pair with `/t.js`.
- **EMQ score is an estimate, not Meta's official number:** Our 0–10 Event Match Quality diagnostic is modeled transparently on Meta's public Conversions API parameter priority guidance so you can spot coverage gaps immediately. Check Meta Events Manager for Meta's official EMQ score after live events flow.
- **Abandon recovery requires an identifiable visitor:** Neither free nor paid tools can trigger Klaviyo browse/cart flows for a completely anonymous browser that has never provided an email, phone number, or customer ID.
- **Single-node DuckDB storage:** DuckDB handles high-volume local and mid-market DTC stores comfortably on a single host. For multi-million-events-per-day clusters or multi-region high availability, front the collector with a queue and an external warehouse (such as ClickHouse or Postgres).
- **Privacy & consent responsibility:** You are the data controller for your storefront. Configure consent forwarding in your CMP / Shopify Customer Privacy API and honor opt-outs (`consent.marketing = false`).
- **Demo data is synthetic:** The bundled dataset for *Velora Goods* is deterministically generated solely to demonstrate live inspection, deduplication, identity stitching, EMQ scoring, and retry/DLQ handling out of the box.

---

## Built for the AI Commerce Community

Owning your first-party tracking pipeline should be free. Scaling the creative, attribution, and AI commerce workflows behind it is what we work on inside the **[AI Commerce Community](https://ai-commerce-community.up.railway.app)**:

- **Open-source DTC tools** built for self-hosted e-commerce operators and media buyers
- **Agentic ad & creative workflows** for Claude Code, Antigravity, and Cursor
- **Operator playbooks** shared directly by active DTC brand owners and media buyers

👉 **[Join the AI Commerce Community →](https://ai-commerce-community.up.railway.app)**

---

---

## Unlock All 13+ Free E-Commerce Repos & Private AI Agent Skills

This tool is just **1 of 13+ open-source e-commerce SaaS replacements** built by the **[AI Commerce Community](https://ai-commerce-community.up.railway.app)** — covering Creative Analytics, 1st-Party Attribution, Store & Meta Ad Spy, GEO/SEO AI Search, AI Ad Ripper, Creator CRM, Landing Page Builder, MMM Budget Planner, Server-Side Tracking, AI Helpdesk, LTV Cohorts, AI Shopping Agent, and SMS Commerce.

Inside the **[AI Commerce Community](https://ai-commerce-community.up.railway.app)** you get:
- **Every free & member-only e-commerce repo** in one place (with `SKILL.md` agent setups for Claude Code, Antigravity & Cursor)
- **Private agentic ad-creation, AI B-roll, and one-shot creative workflows**
- **50%+ off frontier AI models** and 40+ 8- and 9-figure operators sharing what is working right now

👉 **[Join the AI Commerce Community for all our other repos →](https://ai-commerce-community.up.railway.app)**


## License & Attribution

MIT License — see [LICENSE](LICENSE). Built for the [AI Commerce Community](https://ai-commerce-community.up.railway.app).

Open-source projects used directly or referenced for payload mapping and architecture patterns:
- [`duckdb/duckdb`](https://github.com/duckdb/duckdb) (MIT) — embedded analytical database for events, identity graph, and delivery queue
- [`fastapi/fastapi`](https://github.com/fastapi/fastapi) (MIT) — Python 3.13 collector and API server
- [`elbwalker/walkerOS`](https://github.com/elbwalker/walkerOS) (MIT) — open event-pipeline collector & destination pattern inspiration
- [`Shopify/shopify-app-template-react-router`](https://github.com/Shopify/shopify-app-template-react-router) (MIT) — Shopify Customer Events Web Pixel subscription patterns
- [`facebookincubator/ConversionsAPI-Tag-for-GoogleTagManager`](https://github.com/facebookincubator/ConversionsAPI-Tag-for-GoogleTagManager) (Apache-2.0) — Meta Conversions API parameter mapping reference
- [`stape-io/tiktok-tag`](https://github.com/stape-io/tiktok-tag) (Apache-2.0) & [`stape-io/klaviyo-tag`](https://github.com/stape-io/klaviyo-tag) (Apache-2.0) — TikTok Events API and Klaviyo server event field-mapping references
