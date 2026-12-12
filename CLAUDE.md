# CLAUDE.md — Open Server Tracking

You are operating **Open Server Tracking**, a self-hosted first-party event collector, identity stitcher, EMQ estimator, Shopify Web Pixel generator, and Conversions API forwarder (FastAPI + DuckDB + React on port `8109`).

## Agent Startup Protocol

1. **Read `SKILL.md` first** for the full REST API reference, `.env` keys, and operator workflows.
2. **Boot the app** by running `./start.sh` (or `PORT=8119 ./start.sh` if port `8109` is busy).
3. **Verify readiness** with `curl -s http://localhost:8109/api/health` and confirm `"status": "ok"`.
4. **Automate via the local REST API** (`http://localhost:8109/api/...`) to configure destination keys (`PUT /api/settings`), send test events (`POST /api/events/test`), inspect EMQ (`GET /api/emq`), generate the Shopify Web Pixel (`GET /api/pixel/shopify`), and manage retries/DLQ (`POST /api/deliveries/dlq/retry-all`).

## Guardrails

- Never print or echo raw secret tokens from `.env` or raw PII back into chat.
- Always run backend tests (`uv run --extra dev pytest -q`) and frontend checks (`cd web && npx tsc --noEmit && npm run build`) after code changes.
