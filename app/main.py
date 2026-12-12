"""FastAPI application for Open Server Tracking — Free Server-Side Tracking."""

from __future__ import annotations

import csv
import io
import json
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from app import __version__, db
from app.config import (
    ALLOWED_EVENT_NAMES,
    DESTINATIONS,
    PROJECT_ROOT,
    destination_status,
    get_masked_settings,
    get_setting,
    is_demo_mode,
    update_env_settings,
)
from app.emq import compute_emq_diagnostics, score_single_event
from app.forwarders import (
    discard_delivery,
    dispatch_event_to_destinations,
    process_due_retries,
    retry_delivery,
)
from app.identity import normalize_user_data, resolve_and_stitch_identity
from app.pixel_generator import (
    generate_shopify_web_pixel,
    generate_tjs_script,
    sanitize_collector_url,
)
from app.seed import seed_demo_data

WEB_DIST_DIR = PROJECT_ROOT / "web" / "dist"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    if db.count_events() == 0:
        seed_demo_data(reset=False)
    yield
    db.close_db()


app = FastAPI(
    title="Open Server Tracking",
    description="Free Self-Hosted Server-Side Tracking for E-Commerce",
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://.*",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    safe_errors = [
        {
            "loc": list(err.get("loc", ())),
            "msg": str(err.get("msg", "Invalid value")),
            "type": str(err.get("type", "value_error")),
        }
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={"detail": "Invalid request payload", "errors": safe_errors},
    )


@app.exception_handler(ValueError)
async def value_error_handler(_request: Request, exc: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


# ---------- Pydantic Schemas ----------


class ContentItem(BaseModel):
    id: str = Field(..., min_length=1, max_length=128)
    quantity: int = Field(default=1, ge=1, le=10000)
    item_price: float = Field(default=0.0, ge=0.0, le=1_000_000.0)


class CollectEventPayload(BaseModel):
    event_id: str | None = Field(default=None, max_length=160)
    event_name: str = Field(..., min_length=1, max_length=64)
    source: str = Field(default="browser", max_length=32)
    visitor_id: str | None = Field(default=None, max_length=128)
    event_time: str | int | float | None = None
    event_source_url: str | None = Field(default=None, max_length=2048)
    action_source: str = Field(default="website", max_length=32)
    value: float | None = Field(default=None, ge=0.0, le=10_000_000.0)
    currency: str | None = Field(default=None, max_length=8)
    order_id: str | None = Field(default=None, max_length=128)
    content_ids: list[str] = Field(default_factory=list, max_length=100)
    contents: list[ContentItem] = Field(default_factory=list, max_length=100)
    user_data: dict[str, Any] = Field(default_factory=dict)
    custom_data: dict[str, Any] = Field(default_factory=dict)
    consent: dict[str, bool] | None = None

    @field_validator("event_name")
    @classmethod
    def check_event_name(cls, v: str) -> str:
        if v not in ALLOWED_EVENT_NAMES:
            raise ValueError(
                f"Unsupported event_name '{v}'. Allowed: {', '.join(ALLOWED_EVENT_NAMES)}"
            )
        return v

    @field_validator("source")
    @classmethod
    def check_source(cls, v: str) -> str:
        allowed = {"browser", "server", "shopify_pixel", "test"}
        if v not in allowed:
            raise ValueError(f"Unsupported source '{v}'. Allowed: {', '.join(sorted(allowed))}")
        return v

    @field_validator("action_source")
    @classmethod
    def check_action_source(cls, v: str) -> str:
        allowed = {"website", "app", "email", "phone_call", "chat", "physical_store", "system_generated", "other"}
        if v not in allowed:
            raise ValueError(f"Unsupported action_source '{v}'")
        return v

    @field_validator("currency")
    @classmethod
    def check_currency(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        cleaned = v.strip().upper()
        if len(cleaned) != 3 or not cleaned.isalpha():
            raise ValueError("currency must be a 3-letter ISO code (e.g. USD)")
        return cleaned

    @field_validator("event_source_url")
    @classmethod
    def check_url(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        cleaned = v.strip()
        if not (cleaned.startswith("http://") or cleaned.startswith("https://")):
            raise ValueError("event_source_url must start with http:// or https://")
        return cleaned


class TestEventRequest(BaseModel):
    event_name: str = Field(default="Purchase")
    email: str | None = Field(default="test.buyer@example.com", max_length=254)
    phone: str | None = Field(default="+14155550199", max_length=32)
    first_name: str | None = Field(default="Jordan", max_length=64)
    last_name: str | None = Field(default="Blake", max_length=64)
    city: str | None = Field(default="Austin", max_length=64)
    state: str | None = Field(default="TX", max_length=16)
    postal_code: str | None = Field(default="78701", max_length=20)
    country: str | None = Field(default="US", max_length=4)
    value: float | None = Field(default=119.0, ge=0.0, le=10_000_000.0)
    currency: str = Field(default="USD", max_length=8)
    simulate_duplicate: bool = False
    simulate_failure_destination: str | None = None

    @field_validator("event_name")
    @classmethod
    def check_event_name(cls, v: str) -> str:
        if v not in ALLOWED_EVENT_NAMES:
            raise ValueError(f"Unsupported event_name '{v}'")
        return v

    @field_validator("simulate_failure_destination")
    @classmethod
    def check_sim_dest(cls, v: str | None) -> str | None:
        if v is not None and v != "" and v not in DESTINATIONS:
            raise ValueError(f"Unknown destination '{v}'")
        return v or None


class SettingsUpdateRequest(BaseModel):
    settings: dict[str, Any]


# ---------- Helpers ----------


def _parse_event_time(raw: str | int | float | None) -> datetime:
    now = datetime.now(timezone.utc)
    if raw is None or raw == "":
        return now
    if isinstance(raw, (int, float)):
        ts = float(raw)
        if ts > 1e12:  # milliseconds
            ts /= 1000.0
        if ts < 946684800 or ts > 4102444800:  # 2000..2100
            raise ValueError("event_time unix timestamp out of valid range")
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    if isinstance(raw, str):
        try:
            dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise ValueError("event_time must be ISO-8601 string or unix timestamp") from exc
    raise ValueError("Invalid event_time format")


def _extract_client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        first = xff.split(",")[0].strip()
        if first:
            return first[:64]
    if request.client and request.client.host:
        return request.client.host[:64]
    return ""


def _csv_safe(value: Any) -> str:
    if value is None:
        return ""
    s = str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _iso(dt: Any) -> str | None:
    if dt is None:
        return None
    if isinstance(dt, datetime):
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc).isoformat()
        return dt.isoformat()
    return str(dt)


def _format_delivery_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "event_row_id": row["event_row_id"],
        "event_id": row["event_id"],
        "event_name": row["event_name"],
        "destination": row["destination"],
        "mode": row["mode"],
        "status": row["status"],
        "attempts": int(row["attempts"] or 0),
        "max_attempts": int(row["max_attempts"] or 5),
        "next_retry_at": _iso(row["next_retry_at"]),
        "http_status": row["http_status"],
        "endpoint_url": row["endpoint_url"],
        "request_payload": json.loads(row["request_payload_json"] or "{}"),
        "response_body": row["response_body"] or "",
        "error_message": row["error_message"],
        "created_at": _iso(row["created_at"]),
        "updated_at": _iso(row["updated_at"]),
        "is_demo": bool(row["is_demo"]),
    }


def _format_event_row(row: dict[str, Any], deliveries: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    user_data = json.loads(row["user_data_json"] or "{}")
    # Strip internal raw external id helper before exposing
    clean_user = {k: v for k, v in user_data.items() if k != "external_id_raw"}
    return {
        "id": row["id"],
        "event_id": row["event_id"],
        "event_name": row["event_name"],
        "source": row["source"],
        "is_duplicate": bool(row["is_duplicate"]),
        "is_demo": bool(row["is_demo"]),
        "visitor_id": row["visitor_id"],
        "person_id": row["person_id"],
        "event_time": _iso(row["event_time"]),
        "received_at": _iso(row["received_at"]),
        "event_source_url": row["event_source_url"],
        "action_source": row["action_source"],
        "value": row["value"],
        "currency": row["currency"],
        "order_id": row["order_id"],
        "content_ids": json.loads(row["content_ids_json"] or "[]"),
        "contents": json.loads(row["contents_json"] or "[]"),
        "user_data": clean_user,
        "custom_data": json.loads(row["custom_data_json"] or "{}"),
        "consent": json.loads(row["consent_json"] or "{}"),
        "emq_score": round(float(row["emq_score"] or 0.0), 2),
        "deliveries": deliveries if deliveries is not None else [],
    }


def _format_identity_row(row: dict[str, Any]) -> dict[str, Any]:
    visitor_ids = json.loads(row["visitor_ids_json"] or "[]")
    em_hashes = json.loads(row["em_hashes_json"] or "[]")
    ph_hashes = json.loads(row["ph_hashes_json"] or "[]")
    external_ids = json.loads(row["external_ids_json"] or "[]")
    click_ids = json.loads(row["click_ids_json"] or "{}")
    traits = json.loads(row["traits_json"] or "{}")
    return {
        "person_id": row["person_id"],
        "primary_visitor_id": row["primary_visitor_id"],
        "visitor_ids": visitor_ids,
        "em_hashes": em_hashes,
        "ph_hashes": ph_hashes,
        "external_ids": external_ids,
        "click_ids": {
            "fbclid": click_ids.get("fbclid", []),
            "gclid": click_ids.get("gclid", []),
            "ttclid": click_ids.get("ttclid", []),
            "fbc": click_ids.get("fbc", []),
            "fbp": click_ids.get("fbp", []),
        },
        "traits": traits,
        "identified": bool(em_hashes or ph_hashes or external_ids),
        "first_seen": _iso(row["first_seen"]),
        "last_seen": _iso(row["last_seen"]),
        "event_count": int(row["event_count"] or 0),
        "purchase_count": int(row["purchase_count"] or 0),
        "total_value": round(float(row["total_value"] or 0.0), 2),
        "is_demo": bool(row["is_demo"]),
    }


async def _ingest_event(
    payload: CollectEventPayload,
    *,
    request: Request | None = None,
    response: Response | None = None,
    is_demo: bool = False,
    simulate_failure_destination: str | None = None,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    event_time = _parse_event_time(payload.event_time)

    # Durable 1st-party cookie/visitor ID
    cookie_vid = request.cookies.get("ost_id") if request else None
    visitor_id = (payload.visitor_id or cookie_vid or f"ost_{uuid.uuid4().hex[:16]}").strip()[:128]
    event_id = (payload.event_id or f"ev_{uuid.uuid4().hex[:16]}").strip()[:160]

    # Dedup check: same (event_id, event_name) already stored as canonical event
    existing = db.fetch_one(
        "SELECT id FROM events WHERE event_id = ? AND event_name = ? AND is_duplicate = FALSE",
        [event_id, payload.event_name],
    )
    is_duplicate = existing is not None

    client_ip = _extract_client_ip(request) if request else None
    user_agent = request.headers.get("user-agent") if request else None

    norm_user, traits = normalize_user_data(
        payload.user_data,
        client_ip=client_ip,
        user_agent=user_agent,
        event_time_ms=int(event_time.timestamp() * 1000),
    )

    person_id, enriched_user = resolve_and_stitch_identity(
        visitor_id=visitor_id,
        user_data=norm_user,
        traits=traits,
        event_time=event_time,
        event_name=payload.event_name,
        value=payload.value,
        is_duplicate=is_duplicate,
        is_demo=is_demo,
    )

    emq_score, emq_checklist = score_single_event(enriched_user)
    row_id = f"evt_{uuid.uuid4().hex[:14]}"
    contents_dicts = [c.model_dump() for c in payload.contents]
    content_ids = list(payload.content_ids) or [c["id"] for c in contents_dicts]

    default_consent = get_setting("CONSENT_DEFAULT_GRANTED", "true").lower() == "true"
    consent = payload.consent if payload.consent is not None else {
        "analytics": default_consent,
        "marketing": default_consent,
    }

    raw_payload = payload.model_dump()
    raw_payload["event_id"] = event_id
    raw_payload["visitor_id"] = visitor_id
    # Store hashed user_data in raw_payload_json so raw PII is never stored on disk
    raw_payload["user_data"] = {k: v for k, v in norm_user.items() if k != "external_id_raw"}

    db.execute(
        """
        INSERT INTO events (
            id, event_id, event_name, source, is_duplicate, is_demo,
            visitor_id, person_id, event_time, received_at, event_source_url,
            action_source, value, currency, order_id, content_ids_json,
            contents_json, user_data_json, custom_data_json, consent_json,
            emq_score, raw_payload_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            row_id,
            event_id,
            payload.event_name,
            payload.source,
            is_duplicate,
            is_demo,
            visitor_id,
            person_id,
            event_time,
            now,
            payload.event_source_url,
            payload.action_source,
            payload.value,
            payload.currency,
            payload.order_id,
            json.dumps(content_ids),
            json.dumps(contents_dicts),
            json.dumps(enriched_user),
            json.dumps(payload.custom_data),
            json.dumps(consent),
            emq_score,
            json.dumps(raw_payload),
        ],
    )

    # Set durable HttpOnly first-party cookie
    if response is not None:
        max_age_days = int(get_setting("COOKIE_MAX_AGE_DAYS", "400") or "400")
        cookie_domain = get_setting("COOKIE_DOMAIN") or None
        is_https = bool(request and request.url.scheme == "https")
        response.set_cookie(
            key="ost_id",
            value=visitor_id,
            max_age=max_age_days * 86400,
            httponly=True,
            samesite="lax",
            secure=is_https,
            domain=cookie_domain,
            path="/",
        )

    deliveries: list[dict[str, Any]] = []
    marketing_allowed = consent.get("marketing", True)
    if not is_duplicate and marketing_allowed:
        event_obj = {
            "id": row_id,
            "event_id": event_id,
            "event_name": payload.event_name,
            "source": payload.source,
            "visitor_id": visitor_id,
            "person_id": person_id,
            "event_time": event_time,
            "event_source_url": payload.event_source_url,
            "action_source": payload.action_source,
            "value": payload.value,
            "currency": payload.currency,
            "order_id": payload.order_id,
            "content_ids": content_ids,
            "contents": contents_dicts,
            "user_data": enriched_user,
            "custom_data": payload.custom_data,
        }
        deliveries = await dispatch_event_to_destinations(
            event_obj,
            is_demo=is_demo,
            simulate_failure_destination=simulate_failure_destination,
        )

    return {
        "status": "deduplicated" if is_duplicate else "accepted",
        "event_row_id": row_id,
        "event_id": event_id,
        "event_name": payload.event_name,
        "visitor_id": visitor_id,
        "person_id": person_id,
        "deduplicated": is_duplicate,
        "marketing_consent": marketing_allowed,
        "emq_score": emq_score,
        "emq_checklist": emq_checklist,
        "deliveries": deliveries,
    }


# ---------- API Routes ----------


@app.get("/api/health")
def health():
    ev_row = db.fetch_one("SELECT COUNT(*) AS cnt FROM events")
    id_row = db.fetch_one("SELECT COUNT(*) AS cnt FROM identities")
    dlv_row = db.fetch_one("SELECT COUNT(*) AS cnt FROM deliveries")
    demo_mode = is_demo_mode()
    return {
        "status": "ok",
        "service": "open-server-tracking",
        "version": __version__,
        "brand_name": get_setting("BRAND_NAME", "Velora Goods"),
        "collector_url": get_setting("COLLECTOR_PUBLIC_URL", "http://localhost:8109"),
        "is_demo_mode": demo_mode,
        "is_demo_data": demo_mode or db.has_only_demo_data(),
        "destinations": destination_status(),
        "counts": {
            "events": int(ev_row["cnt"]) if ev_row else 0,
            "identities": int(id_row["cnt"]) if id_row else 0,
            "deliveries": int(dlv_row["cnt"]) if dlv_row else 0,
        },
    }


@app.get("/t.js")
def tracker_snippet(request: Request):
    configured = get_setting("COLLECTOR_PUBLIC_URL", "")
    base_url = configured or str(request.base_url).rstrip("/")
    js = generate_tjs_script(base_url)
    return PlainTextResponse(
        content=js,
        media_type="application/javascript; charset=utf-8",
        headers={"Cache-Control": "public, max-age=300"},
    )


@app.post("/api/collect")
async def collect_event(payload: CollectEventPayload, request: Request, response: Response):
    return await _ingest_event(payload, request=request, response=response, is_demo=False)


@app.post("/api/events/test")
async def send_test_event(body: TestEventRequest, request: Request, response: Response):
    order_id = f"TEST-{uuid.uuid4().hex[:6].upper()}" if body.event_name == "Purchase" else None
    event_id = f"order_{order_id}" if order_id else f"test_{uuid.uuid4().hex[:10]}"
    user_data = {
        "email": body.email,
        "phone": body.phone,
        "first_name": body.first_name,
        "last_name": body.last_name,
        "city": body.city,
        "state": body.state,
        "postal_code": body.postal_code,
        "country": body.country,
        "external_id": f"test_cust_{uuid.uuid4().hex[:6]}",
        "fbclid": f"IwAR_test_{uuid.uuid4().hex[:8]}",
        "fbp": f"fb.1.{int(datetime.now(timezone.utc).timestamp() * 1000)}.9876543210",
    }
    base_payload = CollectEventPayload(
        event_id=event_id,
        event_name=body.event_name,
        source="shopify_pixel",
        event_source_url="https://veloragoods.example.com/checkouts/test",
        value=body.value,
        currency=body.currency,
        order_id=order_id,
        content_ids=["VEL-SERUM-01"],
        contents=[ContentItem(id="VEL-SERUM-01", quantity=1, item_price=body.value or 0.0)],
        user_data=user_data,
    )
    first = await _ingest_event(
        base_payload,
        request=request,
        response=response,
        is_demo=False,
        simulate_failure_destination=body.simulate_failure_destination,
    )
    duplicate_res = None
    if body.simulate_duplicate:
        dup_payload = base_payload.model_copy(update={"source": "server", "visitor_id": first["visitor_id"]})
        duplicate_res = await _ingest_event(dup_payload, request=request, response=None, is_demo=False)

    return {
        "primary": first,
        "duplicate": duplicate_res,
    }


@app.get("/api/dashboard")
def get_dashboard():
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    since_24h = now - timedelta(hours=24)

    summary_row = db.fetch_one(
        """
        SELECT
            COUNT(*) AS total_received,
            SUM(CASE WHEN is_duplicate = FALSE THEN 1 ELSE 0 END) AS unique_events,
            SUM(CASE WHEN is_duplicate = TRUE THEN 1 ELSE 0 END) AS duplicate_events,
            SUM(CASE WHEN event_time >= ? AND is_duplicate = FALSE THEN 1 ELSE 0 END) AS events_today,
            SUM(CASE WHEN event_time >= ? AND is_duplicate = FALSE THEN 1 ELSE 0 END) AS events_24h,
            SUM(CASE WHEN event_name = 'Purchase' AND is_duplicate = FALSE THEN 1 ELSE 0 END) AS purchases,
            COALESCE(SUM(CASE WHEN event_name = 'Purchase' AND is_duplicate = FALSE THEN value ELSE 0 END), 0.0) AS revenue
        FROM events
        """,
        [today_start, since_24h],
    )

    total_received = int(summary_row["total_received"] or 0) if summary_row else 0
    unique_events = int(summary_row["unique_events"] or 0) if summary_row else 0
    duplicate_events = int(summary_row["duplicate_events"] or 0) if summary_row else 0
    events_today = int(summary_row["events_today"] or 0) if summary_row else 0
    events_24h = int(summary_row["events_24h"] or 0) if summary_row else 0
    purchases = int(summary_row["purchases"] or 0) if summary_row else 0
    revenue = round(float(summary_row["revenue"] or 0.0), 2) if summary_row else 0.0
    dedup_rate_pct = round((duplicate_events / total_received) * 100.0, 1) if total_received > 0 else 0.0

    # Match rate: % of unique events with at least one strong identity key (em, ph, external_id, fbc, gclid, ttclid)
    ev_users = db.fetch_all("SELECT user_data_json FROM events WHERE is_duplicate = FALSE")
    matched = 0
    for r in ev_users:
        try:
            u = json.loads(r["user_data_json"] or "{}")
        except json.JSONDecodeError:
            u = {}
        if any(u.get(k) for k in ("em", "ph", "external_id", "fbc", "gclid", "ttclid")):
            matched += 1
    match_rate_pct = round((matched / unique_events) * 100.0, 1) if unique_events > 0 else 0.0

    # Identity summary
    id_stats = db.fetch_one(
        """
        SELECT
            COUNT(*) AS total_profiles,
            SUM(CASE WHEN em_hashes_json != '[]' OR ph_hashes_json != '[]' OR external_ids_json != '[]' THEN 1 ELSE 0 END) AS identified_profiles
        FROM identities
        """
    )
    total_profiles = int(id_stats["total_profiles"] or 0) if id_stats else 0
    identified_profiles = int(id_stats["identified_profiles"] or 0) if id_stats else 0

    # EMQ summary
    emq = compute_emq_diagnostics()

    # Delivery breakdown by destination
    dlv_rows = db.fetch_all(
        """
        SELECT destination, status, COUNT(*) AS cnt
        FROM deliveries
        GROUP BY destination, status
        """
    )
    dest_statuses = destination_status()
    dest_map: dict[str, dict[str, Any]] = {}
    for dest in DESTINATIONS:
        dest_map[dest] = {
            "destination": dest,
            "name": dest_statuses[dest]["name"],
            "mode": dest_statuses[dest]["mode"],
            "delivered": 0,
            "dry_run": 0,
            "retrying": 0,
            "dead_letter": 0,
            "discarded": 0,
            "skipped": 0,
            "total": 0,
            "success_rate_pct": 0.0,
        }
    for r in dlv_rows:
        d = r["destination"]
        st = r["status"]
        cnt = int(r["cnt"] or 0)
        if d in dest_map:
            if st in dest_map[d]:
                dest_map[d][st] += cnt
            dest_map[d]["total"] += cnt

    total_attempted = 0
    total_ok = 0
    for d, info in dest_map.items():
        ok_cnt = info["delivered"] + info["dry_run"]
        attempted = ok_cnt + info["retrying"] + info["dead_letter"] + info["discarded"]
        info["success_rate_pct"] = round((ok_cnt / attempted) * 100.0, 1) if attempted > 0 else 100.0
        total_attempted += attempted
        total_ok += ok_cnt
    overall_delivery_rate = round((total_ok / total_attempted) * 100.0, 1) if total_attempted > 0 else 100.0

    # Funnel breakdown
    funnel_rows = db.fetch_all(
        """
        SELECT event_name, COUNT(*) AS unique_cnt,
               COALESCE(AVG(emq_score), 0.0) AS avg_emq
        FROM events
        WHERE is_duplicate = FALSE
        GROUP BY event_name
        """
    )
    funnel_lookup = {r["event_name"]: r for r in funnel_rows}
    funnel = [
        {
            "event_name": ev,
            "count": int(funnel_lookup[ev]["unique_cnt"]) if ev in funnel_lookup else 0,
            "avg_emq": round(float(funnel_lookup[ev]["avg_emq"]), 2) if ev in funnel_lookup else 0.0,
        }
        for ev in ALLOWED_EVENT_NAMES
    ]

    # Hourly chart (last 24 hours)
    hourly_rows = db.fetch_all(
        """
        SELECT
            strftime(event_time, '%Y-%m-%d %H:00') AS bucket,
            SUM(CASE WHEN is_duplicate = FALSE THEN 1 ELSE 0 END) AS unique_cnt,
            SUM(CASE WHEN is_duplicate = TRUE THEN 1 ELSE 0 END) AS dup_cnt
        FROM events
        WHERE event_time >= ?
        GROUP BY bucket
        ORDER BY bucket ASC
        """,
        [now - timedelta(hours=24)],
    )
    bucket_map = {r["bucket"]: r for r in hourly_rows}
    timeline: list[dict[str, Any]] = []
    for h in range(23, -1, -1):
        slot = (now - timedelta(hours=h)).replace(minute=0, second=0, microsecond=0)
        key = slot.strftime("%Y-%m-%d %H:00")
        rec = bucket_map.get(key)
        timeline.append(
            {
                "hour": slot.strftime("%H:%M"),
                "bucket": key,
                "unique": int(rec["unique_cnt"] or 0) if rec else 0,
                "deduplicated": int(rec["dup_cnt"] or 0) if rec else 0,
            }
        )

    return {
        "is_demo_mode": is_demo_mode(),
        "is_demo_data": is_demo_mode() or db.has_only_demo_data(),
        "kpis": {
            "events_today": events_today,
            "events_24h": events_24h,
            "total_received": total_received,
            "unique_events": unique_events,
            "duplicate_events": duplicate_events,
            "dedup_rate_pct": dedup_rate_pct,
            "match_rate_pct": match_rate_pct,
            "overall_emq_estimate": emq["overall_score"],
            "overall_emq_band": emq["overall_band"],
            "delivery_success_rate_pct": overall_delivery_rate,
            "purchases": purchases,
            "revenue": revenue,
            "total_profiles": total_profiles,
            "identified_profiles": identified_profiles,
        },
        "emq_disclaimer": emq["disclaimer"],
        "destinations": list(dest_map.values()),
        "funnel": funnel,
        "timeline": timeline,
    }


@app.get("/api/events")
def list_events(
    event_name: str | None = Query(default=None),
    source: str | None = Query(default=None),
    destination: str | None = Query(default=None),
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    include_duplicates: bool = Query(default=True),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    if event_name and event_name not in ALLOWED_EVENT_NAMES:
        raise HTTPException(status_code=400, detail=f"Invalid event_name filter: {event_name}")
    if destination and destination not in DESTINATIONS:
        raise HTTPException(status_code=400, detail=f"Invalid destination filter: {destination}")
    valid_statuses = {"delivered", "dry_run", "retrying", "dead_letter", "discarded", "skipped"}
    if status and status not in valid_statuses:
        raise HTTPException(status_code=400, detail=f"Invalid status filter: {status}")

    where = ["1 = 1"]
    params: list[Any] = []
    if event_name:
        where.append("e.event_name = ?")
        params.append(event_name)
    if source:
        where.append("e.source = ?")
        params.append(source)
    if not include_duplicates:
        where.append("e.is_duplicate = FALSE")
    if search and search.strip():
        like = f"%{search.strip()}%"
        where.append(
            "(e.event_id ILIKE ? OR e.visitor_id ILIKE ? OR e.person_id ILIKE ? OR COALESCE(e.order_id, '') ILIKE ? OR COALESCE(e.event_source_url, '') ILIKE ?)"
        )
        params.extend([like, like, like, like, like])
    if destination or status:
        sub = ["d.event_row_id = e.id"]
        if destination:
            sub.append("d.destination = ?")
            params.append(destination)
        if status:
            sub.append("d.status = ?")
            params.append(status)
        where.append(f"EXISTS (SELECT 1 FROM deliveries d WHERE {' AND '.join(sub)})")

    where_sql = " AND ".join(where)
    count_row = db.fetch_one(f"SELECT COUNT(*) AS cnt FROM events e WHERE {where_sql}", params)
    total = int(count_row["cnt"] or 0) if count_row else 0

    rows = db.fetch_all(
        f"""
        SELECT e.* FROM events e
        WHERE {where_sql}
        ORDER BY e.event_time DESC, e.received_at DESC
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    )

    event_ids = [r["id"] for r in rows]
    dlv_by_event: dict[str, list[dict[str, Any]]] = {eid: [] for eid in event_ids}
    if event_ids:
        placeholders = ",".join(["?"] * len(event_ids))
        dlv_rows = db.fetch_all(
            f"SELECT * FROM deliveries WHERE event_row_id IN ({placeholders}) ORDER BY destination ASC",
            event_ids,
        )
        for dr in dlv_rows:
            dlv_by_event.setdefault(dr["event_row_id"], []).append(_format_delivery_row(dr))

    items = [_format_event_row(r, dlv_by_event.get(r["id"], [])) for r in rows]
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@app.get("/api/events/{event_row_id}")
def get_event_detail(event_row_id: str):
    row = db.fetch_one("SELECT * FROM events WHERE id = ?", [event_row_id])
    if not row:
        raise HTTPException(status_code=404, detail="Event not found")
    dlv_rows = db.fetch_all(
        "SELECT * FROM deliveries WHERE event_row_id = ? ORDER BY destination ASC",
        [event_row_id],
    )
    user_data = json.loads(row["user_data_json"] or "{}")
    _, checklist = score_single_event(user_data)
    formatted = _format_event_row(row, [_format_delivery_row(d) for d in dlv_rows])
    formatted["raw_payload"] = json.loads(row["raw_payload_json"] or "{}")
    formatted["emq_checklist"] = checklist
    return formatted


@app.delete("/api/events/{event_row_id}")
def delete_event(event_row_id: str):
    row = db.fetch_one("SELECT id FROM events WHERE id = ?", [event_row_id])
    if not row:
        raise HTTPException(status_code=404, detail="Event not found")
    db.execute("DELETE FROM deliveries WHERE event_row_id = ?", [event_row_id])
    db.execute("DELETE FROM events WHERE id = ?", [event_row_id])
    return {"deleted": True, "id": event_row_id}


@app.get("/api/identities")
def list_identities(
    search: str | None = Query(default=None),
    identified_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    where = ["1 = 1"]
    params: list[Any] = []
    if identified_only:
        where.append("(em_hashes_json != '[]' OR ph_hashes_json != '[]' OR external_ids_json != '[]')")
    if search and search.strip():
        like = f"%{search.strip()}%"
        where.append(
            "(person_id ILIKE ? OR visitor_ids_json ILIKE ? OR em_hashes_json ILIKE ? OR ph_hashes_json ILIKE ? OR click_ids_json ILIKE ?)"
        )
        params.extend([like, like, like, like, like])

    where_sql = " AND ".join(where)
    count_row = db.fetch_one(f"SELECT COUNT(*) AS cnt FROM identities WHERE {where_sql}", params)
    total = int(count_row["cnt"] or 0) if count_row else 0

    rows = db.fetch_all(
        f"""
        SELECT * FROM identities
        WHERE {where_sql}
        ORDER BY last_seen DESC
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_format_identity_row(r) for r in rows],
    }


@app.get("/api/identities/{person_id}")
def get_identity_detail(person_id: str):
    row = db.fetch_one("SELECT * FROM identities WHERE person_id = ?", [person_id])
    if not row:
        raise HTTPException(status_code=404, detail="Identity profile not found")
    edges = db.fetch_all(
        "SELECT id, id_type, id_value, first_seen, last_seen FROM identity_edges WHERE person_id = ? ORDER BY first_seen ASC",
        [person_id],
    )
    events = db.fetch_all(
        "SELECT * FROM events WHERE person_id = ? ORDER BY event_time DESC LIMIT 100",
        [person_id],
    )
    profile = _format_identity_row(row)
    profile["edges"] = [
        {
            "id": e["id"],
            "id_type": e["id_type"],
            "id_value": e["id_value"],
            "first_seen": _iso(e["first_seen"]),
            "last_seen": _iso(e["last_seen"]),
        }
        for e in edges
    ]
    profile["events"] = [_format_event_row(ev) for ev in events]
    return profile


@app.delete("/api/identities/{person_id}")
def delete_identity(person_id: str):
    row = db.fetch_one("SELECT person_id FROM identities WHERE person_id = ?", [person_id])
    if not row:
        raise HTTPException(status_code=404, detail="Identity profile not found")
    db.execute("DELETE FROM identity_edges WHERE person_id = ?", [person_id])
    db.execute("DELETE FROM identities WHERE person_id = ?", [person_id])
    return {"deleted": True, "person_id": person_id}


@app.get("/api/emq")
def get_emq():
    return compute_emq_diagnostics()


@app.get("/api/deliveries")
def list_deliveries(
    destination: str | None = Query(default=None),
    status: str | None = Query(default=None),
    mode: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    if destination and destination not in DESTINATIONS:
        raise HTTPException(status_code=400, detail=f"Invalid destination: {destination}")
    valid_statuses = {"delivered", "dry_run", "retrying", "dead_letter", "discarded", "skipped"}
    if status and status not in valid_statuses:
        raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
    if mode and mode not in {"dry_run", "live"}:
        raise HTTPException(status_code=400, detail=f"Invalid mode: {mode}")

    where = ["1 = 1"]
    params: list[Any] = []
    if destination:
        where.append("destination = ?")
        params.append(destination)
    if status:
        where.append("status = ?")
        params.append(status)
    if mode:
        where.append("mode = ?")
        params.append(mode)

    where_sql = " AND ".join(where)
    count_row = db.fetch_one(f"SELECT COUNT(*) AS cnt FROM deliveries WHERE {where_sql}", params)
    total = int(count_row["cnt"] or 0) if count_row else 0

    rows = db.fetch_all(
        f"""
        SELECT * FROM deliveries
        WHERE {where_sql}
        ORDER BY updated_at DESC, created_at DESC
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    )

    summary_rows = db.fetch_all("SELECT status, COUNT(*) AS cnt FROM deliveries GROUP BY status")
    counts = {s: 0 for s in valid_statuses}
    for sr in summary_rows:
        if sr["status"] in counts:
            counts[sr["status"]] = int(sr["cnt"] or 0)

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "summary": counts,
        "destinations": destination_status(),
        "items": [_format_delivery_row(r) for r in rows],
    }


@app.post("/api/deliveries/{delivery_id}/retry")
async def retry_single_delivery(delivery_id: str):
    updated = await retry_delivery(delivery_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Delivery not found")
    return _format_delivery_row(updated)


@app.post("/api/deliveries/{delivery_id}/discard")
def discard_single_delivery(delivery_id: str):
    updated = discard_delivery(delivery_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Delivery not found")
    return _format_delivery_row(updated)


@app.delete("/api/deliveries/{delivery_id}")
def delete_delivery(delivery_id: str):
    row = db.fetch_one("SELECT id FROM deliveries WHERE id = ?", [delivery_id])
    if not row:
        raise HTTPException(status_code=404, detail="Delivery not found")
    db.execute("DELETE FROM deliveries WHERE id = ?", [delivery_id])
    return {"deleted": True, "id": delivery_id}


@app.post("/api/deliveries/dlq/retry-all")
async def retry_all_dlq():
    rows = db.fetch_all("SELECT id FROM deliveries WHERE status = 'dead_letter' ORDER BY created_at ASC LIMIT 100")
    retried = 0
    for r in rows:
        res = await retry_delivery(r["id"])
        if res:
            retried += 1
    return {"retried": retried}


@app.post("/api/deliveries/process-queue")
async def trigger_retry_queue():
    return await process_due_retries()


@app.get("/api/pixel/shopify")
def get_shopify_pixel(collector_url: str | None = Query(default=None)):
    raw_url = collector_url or get_setting("COLLECTOR_PUBLIC_URL", "http://localhost:8109")
    clean_url = sanitize_collector_url(raw_url)
    brand = get_setting("BRAND_NAME", "Velora Goods")
    pixel_code = generate_shopify_web_pixel(clean_url, brand_name=brand)
    tjs_embed = f'<script defer src="{clean_url}/t.js"></script>'
    return {
        "collector_url": clean_url,
        "brand_name": brand,
        "subscribed_events": [
            "page_viewed",
            "product_viewed",
            "product_added_to_cart",
            "checkout_started",
            "checkout_completed",
        ],
        "shopify_pixel_code": pixel_code,
        "tjs_embed_tag": tjs_embed,
        "tjs_track_example": (
            'window.ost.track("Purchase", {\n'
            '  event_id: "order_10482",\n'
            '  order_id: "10482",\n'
            '  value: 128.0,\n'
            '  currency: "USD",\n'
            '  content_ids: ["VEL-SERUM-01"],\n'
            '  user_data: { email: "buyer@example.com", phone: "+14155550199" }\n'
            "});"
        ),
    }


@app.post("/api/demo/reset")
def reset_demo():
    summary = seed_demo_data(reset=True)
    return {"reset": True, **summary}


@app.get("/api/export/events")
def export_events(
    format: str = Query(default="csv"),
    event_name: str | None = Query(default=None),
    include_duplicates: bool = Query(default=True),
):
    fmt = format.lower().strip()
    if fmt not in ("csv", "json"):
        raise HTTPException(status_code=400, detail="format must be 'csv' or 'json'")
    if event_name and event_name not in ALLOWED_EVENT_NAMES:
        raise HTTPException(status_code=400, detail=f"Invalid event_name: {event_name}")

    where = ["1 = 1"]
    params: list[Any] = []
    if event_name:
        where.append("event_name = ?")
        params.append(event_name)
    if not include_duplicates:
        where.append("is_duplicate = FALSE")

    rows = db.fetch_all(
        f"SELECT * FROM events WHERE {' AND '.join(where)} ORDER BY event_time DESC LIMIT 5000",
        params,
    )
    items = [_format_event_row(r) for r in rows]

    if fmt == "json":
        return JSONResponse(
            content={"exported_at": datetime.now(timezone.utc).isoformat(), "count": len(items), "events": items},
            headers={"Content-Disposition": 'attachment; filename="open-server-tracking-events.json"'},
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "event_id",
            "event_name",
            "source",
            "is_duplicate",
            "is_demo",
            "visitor_id",
            "person_id",
            "event_time",
            "value",
            "currency",
            "order_id",
            "emq_score",
            "event_source_url",
        ]
    )
    for it in items:
        writer.writerow(
            [
                _csv_safe(it["id"]),
                _csv_safe(it["event_id"]),
                _csv_safe(it["event_name"]),
                _csv_safe(it["source"]),
                it["is_duplicate"],
                it["is_demo"],
                _csv_safe(it["visitor_id"]),
                _csv_safe(it["person_id"]),
                _csv_safe(it["event_time"]),
                it["value"] if it["value"] is not None else "",
                _csv_safe(it["currency"]),
                _csv_safe(it["order_id"]),
                it["emq_score"],
                _csv_safe(it["event_source_url"]),
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="open-server-tracking-events.csv"'},
    )


@app.get("/api/export/identities")
def export_identities(format: str = Query(default="csv")):
    fmt = format.lower().strip()
    if fmt not in ("csv", "json"):
        raise HTTPException(status_code=400, detail="format must be 'csv' or 'json'")
    rows = db.fetch_all("SELECT * FROM identities ORDER BY last_seen DESC LIMIT 5000")
    items = [_format_identity_row(r) for r in rows]

    if fmt == "json":
        return JSONResponse(
            content={"exported_at": datetime.now(timezone.utc).isoformat(), "count": len(items), "identities": items},
            headers={"Content-Disposition": 'attachment; filename="open-server-tracking-identities.json"'},
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "person_id",
            "identified",
            "visitor_count",
            "em_hash_count",
            "ph_hash_count",
            "fbclid_count",
            "gclid_count",
            "ttclid_count",
            "event_count",
            "purchase_count",
            "total_value",
            "first_seen",
            "last_seen",
        ]
    )
    for it in items:
        writer.writerow(
            [
                _csv_safe(it["person_id"]),
                it["identified"],
                len(it["visitor_ids"]),
                len(it["em_hashes"]),
                len(it["ph_hashes"]),
                len(it["click_ids"]["fbclid"]),
                len(it["click_ids"]["gclid"]),
                len(it["click_ids"]["ttclid"]),
                it["event_count"],
                it["purchase_count"],
                it["total_value"],
                _csv_safe(it["first_seen"]),
                _csv_safe(it["last_seen"]),
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="open-server-tracking-identities.csv"'},
    )


@app.get("/api/export/deliveries")
def export_deliveries(format: str = Query(default="csv")):
    fmt = format.lower().strip()
    if fmt not in ("csv", "json"):
        raise HTTPException(status_code=400, detail="format must be 'csv' or 'json'")
    rows = db.fetch_all("SELECT * FROM deliveries ORDER BY updated_at DESC LIMIT 5000")
    items = [_format_delivery_row(r) for r in rows]

    if fmt == "json":
        return JSONResponse(
            content={"exported_at": datetime.now(timezone.utc).isoformat(), "count": len(items), "deliveries": items},
            headers={"Content-Disposition": 'attachment; filename="open-server-tracking-deliveries.json"'},
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "event_id",
            "event_name",
            "destination",
            "mode",
            "status",
            "attempts",
            "http_status",
            "endpoint_url",
            "error_message",
            "updated_at",
        ]
    )
    for it in items:
        writer.writerow(
            [
                _csv_safe(it["id"]),
                _csv_safe(it["event_id"]),
                _csv_safe(it["event_name"]),
                _csv_safe(it["destination"]),
                _csv_safe(it["mode"]),
                _csv_safe(it["status"]),
                it["attempts"],
                it["http_status"] or "",
                _csv_safe(it["endpoint_url"]),
                _csv_safe(it["error_message"]),
                _csv_safe(it["updated_at"]),
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="open-server-tracking-deliveries.csv"'},
    )


@app.get("/api/settings")
def read_settings():
    return get_masked_settings()


@app.put("/api/settings")
def write_settings(body: SettingsUpdateRequest):
    try:
        return update_env_settings(body.settings)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------- SPA Static Assets & Fallback ----------

if (WEB_DIST_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(WEB_DIST_DIR / "assets")), name="assets")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/") or full_path == "api":
        raise HTTPException(status_code=404, detail="API endpoint not found")
    index_file = WEB_DIST_DIR / "index.html"
    if not index_file.exists():
        return JSONResponse(
            status_code=503,
            content={
                "detail": "Frontend build missing (web/dist/index.html). Run ./start.sh or 'cd web && npm install && npm run build'."
            },
        )
    candidate = (WEB_DIST_DIR / full_path).resolve()
    try:
        candidate.relative_to(WEB_DIST_DIR.resolve())
        if full_path and candidate.is_file():
            return FileResponse(candidate)
    except ValueError:
        pass
    return FileResponse(index_file)
