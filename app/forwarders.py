"""Server-side destination forwarders, dry-run mapper, retry queue, and DLQ."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app import db
from app.config import DESTINATIONS, destination_status, get_setting

BASE_BACKOFF_SECONDS = 30
MAX_DELIVERY_ATTEMPTS = 5

TIKTOK_EVENT_MAP: dict[str, str] = {
    "PageView": "Pageview",
    "ViewContent": "ViewContent",
    "AddToCart": "AddToCart",
    "InitiateCheckout": "InitiateCheckout",
    "Purchase": "CompletePayment",
}

KLAVIYO_EVENT_MAP: dict[str, str] = {
    "PageView": "Active on Site",
    "ViewContent": "Viewed Product",
    "AddToCart": "Added to Cart",
    "InitiateCheckout": "Started Checkout",
    "Purchase": "Placed Order",
}

GOOGLE_ADS_CONVERSION_EVENTS = {"AddToCart", "InitiateCheckout", "Purchase"}


def _to_utc_datetime(value: datetime | str) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def compute_backoff_seconds(attempt: int) -> int:
    """Exponential backoff: 30s, 60s, 120s, 240s, 480s."""
    return int(BASE_BACKOFF_SECONDS * (2 ** max(0, attempt - 1)))


def build_meta_payload(event: dict[str, Any]) -> tuple[str, dict[str, str], dict[str, Any], str | None]:
    api_version = get_setting("META_API_VERSION", "v21.0") or "v21.0"
    dataset_id = get_setting("META_DATASET_ID") or "<META_DATASET_ID>"
    test_code = get_setting("META_TEST_EVENT_CODE")
    url = f"https://graph.facebook.com/{api_version}/{dataset_id}/events"

    u = event["user_data"]
    meta_user: dict[str, Any] = {}
    for hashed_key in ("em", "ph", "fn", "ln", "ct", "st", "zp", "country", "external_id"):
        val = u.get(hashed_key)
        if val:
            meta_user[hashed_key] = [val]
    for plain_key in ("client_ip_address", "client_user_agent", "fbc", "fbp"):
        val = u.get(plain_key)
        if val:
            meta_user[plain_key] = val

    custom_data: dict[str, Any] = {}
    if event.get("currency"):
        custom_data["currency"] = event["currency"]
    if event.get("value") is not None:
        custom_data["value"] = round(float(event["value"]), 2)
    if event.get("content_ids"):
        custom_data["content_ids"] = event["content_ids"]
        custom_data["content_type"] = "product"
    if event.get("contents"):
        custom_data["contents"] = event["contents"]
    if event.get("order_id"):
        custom_data["order_id"] = event["order_id"]
    if event.get("custom_data"):
        for k, v in event["custom_data"].items():
            if k not in custom_data and v is not None:
                custom_data[k] = v

    event_ts = int(_to_utc_datetime(event["event_time"]).timestamp())
    entry: dict[str, Any] = {
        "event_name": event["event_name"],
        "event_time": event_ts,
        "event_id": event["event_id"],
        "action_source": event.get("action_source") or "website",
        "user_data": meta_user,
    }
    if event.get("event_source_url"):
        entry["event_source_url"] = event["event_source_url"]
    if custom_data:
        entry["custom_data"] = custom_data

    payload: dict[str, Any] = {"data": [entry]}
    if test_code:
        payload["test_event_code"] = test_code

    headers = {"Content-Type": "application/json"}
    return url, headers, payload, None


def build_tiktok_payload(event: dict[str, Any]) -> tuple[str, dict[str, str], dict[str, Any], str | None]:
    pixel_code = get_setting("TIKTOK_PIXEL_CODE") or "<TIKTOK_PIXEL_CODE>"
    test_code = get_setting("TIKTOK_TEST_EVENT_CODE")
    url = "https://business-api.tiktok.com/open_api/v1.3/event/track/"

    u = event["user_data"]
    tt_user: dict[str, Any] = {}
    if u.get("em"):
        tt_user["email"] = u["em"]
    if u.get("ph"):
        tt_user["phone"] = u["ph"]
    if u.get("external_id"):
        tt_user["external_id"] = u["external_id"]
    if u.get("ttclid"):
        tt_user["ttclid"] = u["ttclid"]
    if u.get("client_ip_address"):
        tt_user["ip"] = u["client_ip_address"]
    if u.get("client_user_agent"):
        tt_user["user_agent"] = u["client_user_agent"]

    props: dict[str, Any] = {}
    if event.get("currency"):
        props["currency"] = event["currency"]
    if event.get("value") is not None:
        props["value"] = round(float(event["value"]), 2)
    if event.get("order_id"):
        props["order_id"] = event["order_id"]
    if event.get("contents"):
        props["contents"] = [
            {
                "content_id": str(c.get("id") or c.get("content_id") or ""),
                "content_type": "product",
                "quantity": int(c.get("quantity", 1)),
                "price": float(c.get("item_price", c.get("price", 0.0))),
            }
            for c in event["contents"]
        ]
    elif event.get("content_ids"):
        props["contents"] = [
            {"content_id": str(cid), "content_type": "product"}
            for cid in event["content_ids"]
        ]

    event_ts = int(_to_utc_datetime(event["event_time"]).timestamp())
    data_item: dict[str, Any] = {
        "event": TIKTOK_EVENT_MAP.get(event["event_name"], event["event_name"]),
        "event_time": event_ts,
        "event_id": event["event_id"],
        "user": tt_user,
    }
    if event.get("event_source_url"):
        data_item["page"] = {"url": event["event_source_url"]}
    if props:
        data_item["properties"] = props

    payload: dict[str, Any] = {
        "event_source": "web",
        "event_source_id": pixel_code,
        "data": [data_item],
    }
    if test_code:
        payload["test_event_code"] = test_code

    headers = {"Content-Type": "application/json"}
    return url, headers, payload, None


def build_google_ads_payload(event: dict[str, Any]) -> tuple[str, dict[str, str], dict[str, Any], str | None]:
    raw_cid = get_setting("GOOGLE_ADS_CUSTOMER_ID")
    customer_id = raw_cid.replace("-", "") if raw_cid else "<GOOGLE_ADS_CUSTOMER_ID>"
    action_id = get_setting("GOOGLE_ADS_CONVERSION_ACTION_ID") or "<CONVERSION_ACTION_ID>"
    url = f"https://googleads.googleapis.com/v18/customers/{customer_id}:uploadClickConversions"

    if event["event_name"] not in GOOGLE_ADS_CONVERSION_EVENTS:
        return (
            url,
            {"Content-Type": "application/json"},
            {"skipped_event": event["event_name"]},
            f"Google Ads Enhanced Conversions applies to conversion events ({', '.join(sorted(GOOGLE_ADS_CONVERSION_EVENTS))}).",
        )

    u = event["user_data"]
    user_identifiers: list[dict[str, Any]] = []
    if u.get("em"):
        user_identifiers.append({"hashedEmail": u["em"]})
    if u.get("ph"):
        user_identifiers.append({"hashedPhoneNumber": u["ph"]})

    address_info: dict[str, Any] = {}
    if u.get("fn"):
        address_info["hashedFirstName"] = u["fn"]
    if u.get("ln"):
        address_info["hashedLastName"] = u["ln"]
    if u.get("ct"):
        address_info["city"] = u["ct"]
    if u.get("st"):
        address_info["state"] = u["st"]
    if u.get("country"):
        address_info["countryCode"] = u["country"]
    if u.get("zp"):
        address_info["postalCode"] = u["zp"]
    if address_info:
        user_identifiers.append({"addressInfo": address_info})

    if not u.get("gclid") and not user_identifiers:
        return (
            url,
            {"Content-Type": "application/json"},
            {"skipped_event": event["event_name"]},
            "Missing both gclid and hashed user identifiers required for Google Ads Enhanced Conversions.",
        )

    dt = _to_utc_datetime(event["event_time"])
    conv: dict[str, Any] = {
        "conversionAction": f"customers/{customer_id}/conversionActions/{action_id}",
        "conversionDateTime": dt.strftime("%Y-%m-%d %H:%M:%S+00:00"),
        "currencyCode": event.get("currency") or "USD",
    }
    if event.get("value") is not None:
        conv["conversionValue"] = round(float(event["value"]), 2)
    if event.get("order_id"):
        conv["orderId"] = event["order_id"]
    elif event.get("event_id"):
        conv["orderId"] = event["event_id"]
    if u.get("gclid"):
        conv["gclid"] = u["gclid"]
    if user_identifiers:
        conv["userIdentifiers"] = user_identifiers

    payload = {
        "conversions": [conv],
        "partialFailure": True,
    }
    headers = {"Content-Type": "application/json"}
    return url, headers, payload, None


def build_klaviyo_payload(event: dict[str, Any]) -> tuple[str, dict[str, str], dict[str, Any], str | None]:
    revision = get_setting("KLAVIYO_API_REVISION", "2024-10-15") or "2024-10-15"
    url = "https://a.klaviyo.com/api/events/"

    u = event["user_data"]
    # Klaviyo requires a profile identifier (external_id, email, or phone)
    profile_attrs: dict[str, Any] = {}
    if u.get("external_id_raw"):
        profile_attrs["external_id"] = u["external_id_raw"]
    elif u.get("external_id"):
        profile_attrs["external_id"] = u["external_id"]

    # Store SHA-256 hashes cleanly as profile properties when plaintext is not retained
    profile_props: dict[str, Any] = {}
    if u.get("em"):
        profile_props["email_sha256"] = u["em"]
    if u.get("ph"):
        profile_props["phone_sha256"] = u["ph"]
    if profile_props:
        profile_attrs["properties"] = profile_props

    if not profile_attrs.get("external_id") and not u.get("em") and not u.get("ph"):
        return (
            url,
            {"Content-Type": "application/json", "revision": revision},
            {"skipped_event": event["event_name"]},
            "Anonymous visitor — awaiting stitched email, phone, or external_id before Klaviyo recovery event.",
        )

    if not profile_attrs.get("external_id"):
        profile_attrs["external_id"] = event.get("person_id") or u.get("em") or u.get("ph")

    dt = _to_utc_datetime(event["event_time"])
    props: dict[str, Any] = {
        "source": event.get("source", "server"),
        "person_id": event.get("person_id"),
        "visitor_id": event.get("visitor_id"),
    }
    if event.get("event_source_url"):
        props["url"] = event["event_source_url"]
    if event.get("order_id"):
        props["order_id"] = event["order_id"]
    if event.get("content_ids"):
        props["content_ids"] = event["content_ids"]
    if event.get("contents"):
        props["items"] = event["contents"]

    attrs: dict[str, Any] = {
        "metric": {
            "data": {
                "type": "metric",
                "attributes": {
                    "name": KLAVIYO_EVENT_MAP.get(event["event_name"], event["event_name"]),
                },
            }
        },
        "profile": {
            "data": {
                "type": "profile",
                "attributes": profile_attrs,
            }
        },
        "unique_id": event["event_id"],
        "time": dt.isoformat(),
        "properties": props,
    }
    if event.get("value") is not None:
        attrs["value"] = round(float(event["value"]), 2)
        if event.get("currency"):
            attrs["value_currency"] = event["currency"]

    payload = {"data": {"type": "event", "attributes": attrs}}
    headers = {"Content-Type": "application/json", "revision": revision}
    return url, headers, payload, None


BUILDERS = {
    "meta": build_meta_payload,
    "tiktok": build_tiktok_payload,
    "google_ads": build_google_ads_payload,
    "klaviyo": build_klaviyo_payload,
}


def _live_auth_headers_and_params(destination: str) -> tuple[dict[str, str], dict[str, str]]:
    if destination == "meta":
        return {}, {"access_token": get_setting("META_ACCESS_TOKEN")}
    if destination == "tiktok":
        return {"Access-Token": get_setting("TIKTOK_ACCESS_TOKEN")}, {}
    if destination == "google_ads":
        return {
            "Authorization": f"Bearer {get_setting('GOOGLE_ADS_ACCESS_TOKEN')}",
            "developer-token": get_setting("GOOGLE_ADS_DEVELOPER_TOKEN"),
        }, {}
    if destination == "klaviyo":
        return {
            "Authorization": f"Klaviyo-API-Key {get_setting('KLAVIYO_PRIVATE_API_KEY')}",
            "revision": get_setting("KLAVIYO_API_REVISION", "2024-10-15") or "2024-10-15",
        }, {}
    return {}, {}


async def _send_live_http(
    destination: str,
    url: str,
    base_headers: dict[str, str],
    payload: dict[str, Any],
) -> tuple[bool, int | None, str, str | None]:
    auth_headers, params = _live_auth_headers_and_params(destination)
    headers = {**base_headers, **auth_headers}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json=payload, headers=headers, params=params)
        body_snippet = (resp.text or "")[:800]
        if 200 <= resp.status_code < 300:
            return True, resp.status_code, body_snippet, None
        return False, resp.status_code, body_snippet, f"HTTP {resp.status_code}: {body_snippet[:200]}"
    except httpx.HTTPError as exc:
        return False, None, "", f"Network error: {exc}"


async def dispatch_event_to_destinations(
    event: dict[str, Any],
    *,
    is_demo: bool = False,
    simulate_failure_destination: str | None = None,
) -> list[dict[str, Any]]:
    """Fan out a deduplicated event to all 4 server-side destinations."""
    statuses = destination_status()
    now = datetime.now(timezone.utc)
    results: list[dict[str, Any]] = []

    for dest in DESTINATIONS:
        builder = BUILDERS[dest]
        url, base_headers, payload, skip_reason = builder(event)
        mode = statuses[dest]["mode"]
        delivery_id = f"dlv_{uuid.uuid4().hex[:14]}"

        if skip_reason:
            status = "skipped"
            http_status = None
            resp_body = ""
            err_msg = skip_reason
            next_retry_at = None
            attempts = 0
        elif simulate_failure_destination and simulate_failure_destination == dest:
            attempts = 1
            status = "retrying"
            http_status = 503
            resp_body = '{"error":"simulated_upstream_503"}'
            err_msg = "Simulated upstream 503 Service Unavailable for retry queue test"
            next_retry_at = now + timedelta(seconds=compute_backoff_seconds(attempts))
        elif mode == "dry_run":
            attempts = 1
            status = "dry_run"
            http_status = None
            resp_body = json.dumps({"dry_run": True, "destination": dest, "would_post_to": url})
            err_msg = None
            next_retry_at = None
        else:
            attempts = 1
            ok, http_status, resp_body, err_msg = await _send_live_http(dest, url, base_headers, payload)
            if ok:
                status = "delivered"
                next_retry_at = None
            else:
                status = "retrying" if attempts < MAX_DELIVERY_ATTEMPTS else "dead_letter"
                next_retry_at = (
                    now + timedelta(seconds=compute_backoff_seconds(attempts))
                    if status == "retrying"
                    else None
                )

        db.execute(
            """
            INSERT INTO deliveries (
                id, event_row_id, event_id, event_name, destination, mode, status,
                attempts, max_attempts, next_retry_at, http_status, endpoint_url,
                request_payload_json, response_body, error_message, created_at, updated_at, is_demo
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                delivery_id,
                event["id"],
                event["event_id"],
                event["event_name"],
                dest,
                mode,
                status,
                attempts,
                MAX_DELIVERY_ATTEMPTS,
                next_retry_at,
                http_status,
                url,
                json.dumps(payload),
                resp_body,
                err_msg,
                now,
                now,
                is_demo,
            ],
        )

        results.append(
            {
                "id": delivery_id,
                "destination": dest,
                "mode": mode,
                "status": status,
                "attempts": attempts,
                "http_status": http_status,
                "endpoint_url": url,
                "error_message": err_msg,
            }
        )

    return results


async def retry_delivery(delivery_id: str) -> dict[str, Any] | None:
    """Retry a single retrying or dead_letter delivery."""
    row = db.fetch_one("SELECT * FROM deliveries WHERE id = ?", [delivery_id])
    if not row:
        return None

    dest = row["destination"]
    statuses = destination_status()
    mode = statuses[dest]["mode"]
    now = datetime.now(timezone.utc)
    attempts = int(row["attempts"] or 0) + 1
    max_attempts = int(row["max_attempts"] or MAX_DELIVERY_ATTEMPTS)
    url = row["endpoint_url"]
    payload = json.loads(row["request_payload_json"] or "{}")

    if mode == "dry_run":
        status = "dry_run"
        http_status = None
        resp_body = json.dumps(
            {
                "dry_run": True,
                "retried": True,
                "destination": dest,
                "attempt": attempts,
                "would_post_to": url,
            }
        )
        err_msg = None
        next_retry_at = None
    else:
        ok, http_status, resp_body, err_msg = await _send_live_http(
            dest, url, {"Content-Type": "application/json"}, payload
        )
        if ok:
            status = "delivered"
            next_retry_at = None
        elif attempts >= max_attempts:
            status = "dead_letter"
            next_retry_at = None
        else:
            status = "retrying"
            next_retry_at = now + timedelta(seconds=compute_backoff_seconds(attempts))

    db.execute(
        """
        UPDATE deliveries
        SET mode = ?, status = ?, attempts = ?, next_retry_at = ?,
            http_status = ?, response_body = ?, error_message = ?, updated_at = ?
        WHERE id = ?
        """,
        [mode, status, attempts, next_retry_at, http_status, resp_body, err_msg, now, delivery_id],
    )
    return db.fetch_one("SELECT * FROM deliveries WHERE id = ?", [delivery_id])


async def process_due_retries() -> dict[str, Any]:
    """Process all retrying deliveries whose next_retry_at <= now."""
    now = datetime.now(timezone.utc)
    due = db.fetch_all(
        """
        SELECT id FROM deliveries
        WHERE status = 'retrying' AND (next_retry_at IS NULL OR next_retry_at <= ?)
        ORDER BY created_at ASC
        LIMIT 50
        """,
        [now],
    )
    processed = 0
    succeeded = 0
    dead_lettered = 0
    for item in due:
        updated = await retry_delivery(item["id"])
        if updated:
            processed += 1
            if updated["status"] in ("delivered", "dry_run"):
                succeeded += 1
            elif updated["status"] == "dead_letter":
                dead_lettered += 1
    return {
        "processed": processed,
        "succeeded": succeeded,
        "dead_lettered": dead_lettered,
    }


def discard_delivery(delivery_id: str) -> dict[str, Any] | None:
    row = db.fetch_one("SELECT * FROM deliveries WHERE id = ?", [delivery_id])
    if not row:
        return None
    now = datetime.now(timezone.utc)
    db.execute(
        """
        UPDATE deliveries
        SET status = 'discarded', next_retry_at = NULL, updated_at = ?
        WHERE id = ?
        """,
        [now, delivery_id],
    )
    return db.fetch_one("SELECT * FROM deliveries WHERE id = ?", [delivery_id])
