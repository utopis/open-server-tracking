"""Deterministic synthetic demo dataset generator for Open Server Tracking.

Clearly tagged is_demo = True everywhere. Re-run via:
    uv run python -m app.seed
"""

from __future__ import annotations

import json
import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app import db
from app.emq import score_single_event
from app.forwarders import (
    BUILDERS,
    MAX_DELIVERY_ATTEMPTS,
    compute_backoff_seconds,
)
from app.identity import normalize_user_data, resolve_and_stitch_identity

SEED = 20260412

DEMO_PRODUCTS = [
    {"id": "VEL-SERUM-01", "name": "Hydra-Glow Vitamin C Serum", "price": 68.0},
    {"id": "VEL-CREAM-02", "name": "Barrier Repair Ceramide Cream", "price": 54.0},
    {"id": "VEL-CLEAN-03", "name": "Cloud Amino Cleanser", "price": 34.0},
    {"id": "VEL-BUNDLE-04", "name": "Complete Morning Ritual Bundle", "price": 138.0},
    {"id": "VEL-SPF-05", "name": "Sheer Mineral SPF 45 Fluid", "price": 42.0},
    {"id": "VEL-MASK-06", "name": "Overnight Peptide Recovery Mask", "price": 62.0},
]

DEMO_PROFILES = [
    ("maya.patel@example.com", "+14155550101", "Maya", "Patel", "San Francisco", "CA", "94107", "US", "cust_1001"),
    ("liam.oconnor@example.com", "+12125550102", "Liam", "OConnor", "New York", "NY", "10013", "US", "cust_1002"),
    ("sofia.martinez@example.com", "+13055550103", "Sofia", "Martinez", "Miami", "FL", "33131", "US", "cust_1003"),
    ("noah.brooks@example.com", "+15125550104", "Noah", "Brooks", "Austin", "TX", "78701", "US", "cust_1004"),
    ("chloe.bennett@example.com", "+13105550105", "Chloe", "Bennett", "Los Angeles", "CA", "90024", "US", "cust_1005"),
    ("ethan.turner@example.com", "+13125550106", "Ethan", "Turner", "Chicago", "IL", "60611", "US", "cust_1006"),
    ("hannah.kim@example.com", "+12065550107", "Hannah", "Kim", "Seattle", "WA", "98101", "US", "cust_1007"),
    ("oliver.grant@example.com", "+16175550108", "Oliver", "Grant", "Boston", "MA", "02116", "US", "cust_1008"),
    ("amelia.foster@example.com", "+13035550109", "Amelia", "Foster", "Denver", "CO", "80202", "US", "cust_1009"),
    ("lucas.hayes@example.com", "+14045550110", "Lucas", "Hayes", "Atlanta", "GA", "30309", "US", "cust_1010"),
    ("ava.morgan@example.com", "+16155550111", "Ava", "Morgan", "Nashville", "TN", "37203", "US", "cust_1011"),
    ("jack.reynolds@example.com", "+15035550112", "Jack", "Reynolds", "Portland", "OR", "97205", "US", "cust_1012"),
    ("zoe.coleman@example.com", "+16025550113", "Zoe", "Coleman", "Phoenix", "AZ", "85004", "US", "cust_1013"),
    ("henry.ward@example.com", "+17045550114", "Henry", "Ward", "Charlotte", "NC", "28202", "US", "cust_1014"),
    ("elena.rossi@example.com", "+14165550115", "Elena", "Rossi", "Toronto", "ON", "M5V2T6", "CA", "cust_1015"),
    ("daniel.wright@example.com", "+442079460116", "Daniel", "Wright", "London", "LN", "SW1A1AA", "GB", "cust_1016"),
    ("grace.hughes@example.com", "+19195550117", "Grace", "Hughes", "Raleigh", "NC", "27601", "US", "cust_1017"),
    ("samuel.price@example.com", "+18585550118", "Samuel", "Price", "San Diego", "CA", "92101", "US", "cust_1018"),
]

USER_AGENTS = [
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/22A3354 [FBAN/FBIOS;FBAV/485.0]",
]


def _insert_seeded_event(
    *,
    rng: random.Random,
    event_id: str,
    event_name: str,
    source: str,
    visitor_id: str,
    event_time: datetime,
    url: str,
    user_raw: dict[str, Any],
    value: float | None = None,
    currency: str | None = None,
    order_id: str | None = None,
    contents: list[dict[str, Any]] | None = None,
    custom_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    existing = db.fetch_one(
        "SELECT id FROM events WHERE event_id = ? AND event_name = ? AND is_duplicate = FALSE",
        [event_id, event_name],
    )
    is_duplicate = existing is not None

    norm_user, traits = normalize_user_data(
        user_raw,
        event_time_ms=int(event_time.timestamp() * 1000),
    )
    person_id, enriched_user = resolve_and_stitch_identity(
        visitor_id=visitor_id,
        user_data=norm_user,
        traits=traits,
        event_time=event_time,
        event_name=event_name,
        value=value,
        is_duplicate=is_duplicate,
        is_demo=True,
    )
    emq_score, _ = score_single_event(enriched_user)
    row_id = f"evt_{uuid.UUID(int=rng.getrandbits(128)).hex[:14]}"
    content_ids = [c["id"] for c in (contents or [])]

    raw_payload = {
        "event_id": event_id,
        "event_name": event_name,
        "source": source,
        "visitor_id": visitor_id,
        "event_time": event_time.isoformat(),
        "event_source_url": url,
        "value": value,
        "currency": currency,
        "order_id": order_id,
        "content_ids": content_ids,
        "contents": contents or [],
        "user_data": {k: v for k, v in norm_user.items() if k != "external_id_raw"},
    }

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
            event_name,
            source,
            is_duplicate,
            True,
            visitor_id,
            person_id,
            event_time,
            event_time + timedelta(milliseconds=rng.randint(35, 240)),
            url,
            "website",
            value,
            currency,
            order_id,
            json.dumps(content_ids),
            json.dumps(contents or []),
            json.dumps(enriched_user),
            json.dumps(custom_data or {}),
            json.dumps({"analytics": True, "marketing": True}),
            emq_score,
            json.dumps(raw_payload),
        ],
    )

    event_obj = {
        "id": row_id,
        "event_id": event_id,
        "event_name": event_name,
        "source": source,
        "is_duplicate": is_duplicate,
        "visitor_id": visitor_id,
        "person_id": person_id,
        "event_time": event_time,
        "event_source_url": url,
        "action_source": "website",
        "value": value,
        "currency": currency,
        "order_id": order_id,
        "content_ids": content_ids,
        "contents": contents or [],
        "user_data": enriched_user,
        "custom_data": custom_data or {},
    }

    if not is_duplicate:
        for dest, builder in BUILDERS.items():
            endpoint_url, _, payload, skip_reason = builder(event_obj)
            dlv_id = f"dlv_{uuid.UUID(int=rng.getrandbits(128)).hex[:14]}"
            if skip_reason:
                status = "skipped"
                attempts = 0
                resp_body = ""
                err_msg = skip_reason
            else:
                status = "dry_run"
                attempts = 1
                resp_body = json.dumps(
                    {"dry_run": True, "demo": True, "destination": dest, "would_post_to": endpoint_url}
                )
                err_msg = None
            db.execute(
                """
                INSERT INTO deliveries (
                    id, event_row_id, event_id, event_name, destination, mode, status,
                    attempts, max_attempts, next_retry_at, http_status, endpoint_url,
                    request_payload_json, response_body, error_message, created_at, updated_at, is_demo
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    dlv_id,
                    row_id,
                    event_id,
                    event_name,
                    dest,
                    "dry_run",
                    status,
                    attempts,
                    MAX_DELIVERY_ATTEMPTS,
                    None,
                    None,
                    endpoint_url,
                    json.dumps(payload),
                    resp_body,
                    err_msg,
                    event_time,
                    event_time,
                    True,
                ],
            )
    return event_obj


def seed_demo_data(*, reset: bool = True) -> dict[str, int]:
    """Populate deterministic synthetic DTC tracking data (clearly labeled demo)."""
    db.init_db()
    if reset:
        db.clear_all_tables()
    elif db.count_events() > 0:
        return {"events": db.count_events(), "seeded": 0}

    rng = random.Random(SEED)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    order_seq = 48201

    # 1. Identified multi-touch journeys (18 customers across Meta / Google / TikTok)
    for idx, prof in enumerate(DEMO_PROFILES):
        email, phone, fn, ln, city, state, zp, country, ext_id = prof
        vis_primary = f"ost_demo_{idx + 1:03d}a"
        vis_second = f"ost_demo_{idx + 1:03d}b"
        ip = f"198.51.100.{10 + idx}"
        ua = USER_AGENTS[idx % len(USER_AGENTS)]
        channel = ["meta", "tiktok", "google", "meta"][idx % 4]

        # Spread timestamps mostly in the last 24h (so "Events Today" is rich), some 24-48h ago
        hours_ago = rng.uniform(0.5, 19.0) if idx < 13 else rng.uniform(22.0, 44.0)
        t0 = now - timedelta(hours=hours_ago)

        click_ctx: dict[str, Any] = {
            "client_ip_address": ip,
            "client_user_agent": ua,
            "country": country,
        }
        fbp = f"fb.1.{int(t0.timestamp() * 1000)}.{rng.randint(1000000000, 9999999999)}"
        click_ctx["fbp"] = fbp
        if channel == "meta":
            click_ctx["fbclid"] = f"IwAR_demo_{idx + 1:03d}_{rng.randint(10000, 99999)}"
        elif channel == "google":
            click_ctx["gclid"] = f"Cj0KCQ_demo_{idx + 1:03d}_{rng.randint(10000, 99999)}"
        elif channel == "tiktok":
            click_ctx["ttclid"] = f"E.C.P.demo_{idx + 1:03d}_{rng.randint(10000, 99999)}"

        prod = DEMO_PRODUCTS[idx % len(DEMO_PRODUCTS)]

        # Step 1: Landing PageView (anonymous initially)
        _insert_seeded_event(
            rng=rng,
            event_id=f"pv_demo_{idx + 1:03d}",
            event_name="PageView",
            source="browser",
            visitor_id=vis_primary,
            event_time=t0,
            url=f"https://veloragoods.example.com/?utm_source={channel}&utm_campaign=q4_prospecting",
            user_raw=dict(click_ctx),
        )

        # Step 2: ViewContent
        t1 = t0 + timedelta(minutes=rng.randint(1, 5))
        _insert_seeded_event(
            rng=rng,
            event_id=f"vc_demo_{idx + 1:03d}",
            event_name="ViewContent",
            source="shopify_pixel",
            visitor_id=vis_primary,
            event_time=t1,
            url=f"https://veloragoods.example.com/products/{prod['id'].lower()}",
            user_raw=dict(click_ctx),
            value=prod["price"],
            currency="USD",
            contents=[{"id": prod["id"], "quantity": 1, "item_price": prod["price"]}],
            custom_data={"content_name": prod["name"]},
        )

        # Step 3: AddToCart (most journeys)
        if idx < 16:
            t2 = t1 + timedelta(minutes=rng.randint(2, 8))
            qty = 2 if idx % 5 == 0 else 1
            cart_val = round(prod["price"] * qty, 2)
            _insert_seeded_event(
                rng=rng,
                event_id=f"atc_demo_{idx + 1:03d}",
                event_name="AddToCart",
                source="shopify_pixel",
                visitor_id=vis_primary,
                event_time=t2,
                url=f"https://veloragoods.example.com/products/{prod['id'].lower()}",
                user_raw=dict(click_ctx),
                value=cart_val,
                currency="USD",
                contents=[{"id": prod["id"], "quantity": qty, "item_price": prod["price"]}],
            )

        # Step 4: InitiateCheckout (identifies email & partial address)
        if idx < 14:
            t3 = t1 + timedelta(minutes=rng.randint(10, 22))
            ic_user = {
                **click_ctx,
                "email": email,
                "first_name": fn,
                "last_name": ln,
                "city": city,
                "state": state,
                "postal_code": zp,
                "external_id": ext_id,
            }
            if idx % 3 != 0:
                ic_user["phone"] = phone
            _insert_seeded_event(
                rng=rng,
                event_id=f"ic_demo_{idx + 1:03d}",
                event_name="InitiateCheckout",
                source="shopify_pixel",
                visitor_id=vis_primary,
                event_time=t3,
                url="https://veloragoods.example.com/checkouts/cn/demo",
                user_raw=ic_user,
                value=cart_val,
                currency="USD",
                contents=[{"id": prod["id"], "quantity": qty, "item_price": prod["price"]}],
            )

        # Step 5: Purchase (11 completed orders — 9 arrive from BOTH browser pixel AND server webhook for dedup!)
        if idx < 11:
            t4 = t1 + timedelta(minutes=rng.randint(24, 40))
            order_id = str(order_seq + idx)
            shared_event_id = f"order_{order_id}"
            full_user = {
                **click_ctx,
                "email": email,
                "phone": phone,
                "first_name": fn,
                "last_name": ln,
                "city": city,
                "state": state,
                "postal_code": zp,
                "external_id": ext_id,
            }
            # Browser pixel copy (sometimes on second device stitched via email!)
            purchase_vid = vis_second if idx % 4 == 0 else vis_primary
            _insert_seeded_event(
                rng=rng,
                event_id=shared_event_id,
                event_name="Purchase",
                source="shopify_pixel",
                visitor_id=purchase_vid,
                event_time=t4,
                url="https://veloragoods.example.com/checkouts/cn/demo/thank_you",
                user_raw=full_user,
                value=cart_val,
                currency="USD",
                order_id=order_id,
                contents=[{"id": prod["id"], "quantity": qty, "item_price": prod["price"]}],
            )
            # Server webhook copy with SAME event_id -> deduplicated!
            if idx < 9:
                _insert_seeded_event(
                    rng=rng,
                    event_id=shared_event_id,
                    event_name="Purchase",
                    source="server",
                    visitor_id=vis_primary,
                    event_time=t4 + timedelta(seconds=3),
                    url="https://veloragoods.example.com/checkouts/cn/demo/thank_you",
                    user_raw=full_user,
                    value=cart_val,
                    currency="USD",
                    order_id=order_id,
                    contents=[{"id": prod["id"], "quantity": qty, "item_price": prod["price"]}],
                )

    # 2. Anonymous browsing sessions (14 visitors without checkout yet — realistic lower EMQ & Klaviyo skips)
    for j in range(14):
        vis = f"ost_anon_{j + 1:03d}"
        t_anon = now - timedelta(hours=rng.uniform(0.2, 16.0))
        ua = USER_AGENTS[j % len(USER_AGENTS)]
        ip = f"203.0.113.{20 + j}"
        anon_user: dict[str, Any] = {
            "client_ip_address": ip,
            "client_user_agent": ua,
        }
        if j % 2 == 0:
            anon_user["fbp"] = f"fb.1.{int(t_anon.timestamp() * 1000)}.{rng.randint(1000000000, 9999999999)}"
        if j % 3 == 0:
            anon_user["fbclid"] = f"IwAR_anon_{j + 1:03d}_{rng.randint(10000, 99999)}"
        if j % 4 == 0:
            anon_user["country"] = "US"

        _insert_seeded_event(
            rng=rng,
            event_id=f"pv_anon_{j + 1:03d}",
            event_name="PageView",
            source="browser",
            visitor_id=vis,
            event_time=t_anon,
            url="https://veloragoods.example.com/collections/bestsellers",
            user_raw=anon_user,
        )
        if j < 9:
            prod = DEMO_PRODUCTS[j % len(DEMO_PRODUCTS)]
            _insert_seeded_event(
                rng=rng,
                event_id=f"vc_anon_{j + 1:03d}",
                event_name="ViewContent",
                source="shopify_pixel",
                visitor_id=vis,
                event_time=t_anon + timedelta(minutes=2),
                url=f"https://veloragoods.example.com/products/{prod['id'].lower()}",
                user_raw=anon_user,
                value=prod["price"],
                currency="USD",
                contents=[{"id": prod["id"], "quantity": 1, "item_price": prod["price"]}],
            )

    # 3. Seed realistic demo retrying (3) and dead_letter (3) queue entries so Retry & DLQ UI is interactive out of the box
    sample_deliveries = db.fetch_all(
        """
        SELECT id, destination FROM deliveries
        WHERE status = 'dry_run' AND event_name IN ('Purchase', 'InitiateCheckout')
        ORDER BY created_at DESC
        LIMIT 6
        """
    )
    retry_errors = [
        (429, "Demo simulated rate limit (HTTP 429) — scheduled with exponential backoff"),
        (503, "Demo simulated upstream 503 Service Unavailable — awaiting backoff window"),
        (502, "Demo simulated gateway timeout (HTTP 502) — queued for retry"),
    ]
    dlq_errors = [
        (401, "Demo simulated expired access token (HTTP 401) — exhausted 5/5 attempts (moved to DLQ)"),
        (500, "Demo simulated platform 500 error — exhausted 5/5 attempts (moved to DLQ)"),
        (400, "Demo simulated invalid pixel parameter (HTTP 400) — exhausted 5/5 attempts (moved to DLQ)"),
    ]
    for i, row in enumerate(sample_deliveries[:3]):
        code, msg = retry_errors[i]
        attempts = i + 1
        db.execute(
            """
            UPDATE deliveries
            SET status = 'retrying', attempts = ?, http_status = ?,
                next_retry_at = ?, error_message = ?,
                response_body = ?
            WHERE id = ?
            """,
            [
                attempts,
                code,
                now + timedelta(seconds=compute_backoff_seconds(attempts)),
                msg,
                json.dumps({"demo_simulated": True, "http_status": code, "message": msg}),
                row["id"],
            ],
        )
    for i, row in enumerate(sample_deliveries[3:6]):
        code, msg = dlq_errors[i]
        db.execute(
            """
            UPDATE deliveries
            SET status = 'dead_letter', attempts = ?, http_status = ?,
                next_retry_at = NULL, error_message = ?,
                response_body = ?
            WHERE id = ?
            """,
            [
                MAX_DELIVERY_ATTEMPTS,
                code,
                msg,
                json.dumps({"demo_simulated": True, "http_status": code, "message": msg}),
                row["id"],
            ],
        )

    total_events = db.count_events()
    ident_row = db.fetch_one("SELECT COUNT(*) AS cnt FROM identities")
    dlv_row = db.fetch_one("SELECT COUNT(*) AS cnt FROM deliveries")
    return {
        "events": total_events,
        "identities": int(ident_row["cnt"]) if ident_row else 0,
        "deliveries": int(dlv_row["cnt"]) if dlv_row else 0,
        "seeded": total_events,
    }


if __name__ == "__main__":
    summary = seed_demo_data(reset=True)
    print(f"Seeded deterministic demo data: {summary}")
