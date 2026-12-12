"""Comprehensive pytest suite for Open Server Tracking API & pipelines."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.seed import seed_demo_data


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_tracking.duckdb"
    env_file = tmp_path / ".env"
    env_file.write_text(
        "BRAND_NAME=Test Brand\n"
        "COLLECTOR_PUBLIC_URL=http://localhost:8109\n"
        "COOKIE_MAX_AGE_DAYS=400\n"
        "CONSENT_DEFAULT_GRANTED=true\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DUCKDB_PATH", str(db_file))
    monkeypatch.setenv("OST_ENV_PATH", str(env_file))
    # Clear any destination secrets from ambient env
    for key in (
        "META_DATASET_ID",
        "META_ACCESS_TOKEN",
        "TIKTOK_PIXEL_CODE",
        "TIKTOK_ACCESS_TOKEN",
        "GOOGLE_ADS_CUSTOMER_ID",
        "GOOGLE_ADS_CONVERSION_ACTION_ID",
        "GOOGLE_ADS_DEVELOPER_TOKEN",
        "GOOGLE_ADS_ACCESS_TOKEN",
        "KLAVIYO_PRIVATE_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)

    db.close_db()
    with TestClient(app) as tc:
        yield tc
    db.close_db()


def test_health_and_demo_seed(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["is_demo_mode"] is True
    assert data["is_demo_data"] is True
    assert data["counts"]["events"] > 50
    assert data["counts"]["identities"] > 20
    assert data["counts"]["deliveries"] > 100


def test_tjs_snippet_and_shopify_pixel(client: TestClient):
    tjs = client.get("/t.js")
    assert tjs.status_code == 200
    assert "application/javascript" in tjs.headers["content-type"]
    assert "/api/collect" in tjs.text
    assert "window.ost" in tjs.text or "w.ost" in tjs.text

    pix = client.get("/api/pixel/shopify")
    assert pix.status_code == 200
    body = pix.json()
    code = body["shopify_pixel_code"]
    for ev in (
        "page_viewed",
        "product_viewed",
        "product_added_to_cart",
        "checkout_started",
        "checkout_completed",
    ):
        assert ev in code

    pix_custom = client.get("/api/pixel/shopify", params={"collector_url": "https://t.mybrand.com"})
    assert pix_custom.status_code == 200
    assert "https://t.mybrand.com" in pix_custom.json()["shopify_pixel_code"]

    bad_pix = client.get("/api/pixel/shopify", params={"collector_url": "javascript:alert(1)"})
    assert bad_pix.status_code == 400


def test_collect_dedup_and_identity_stitching(client: TestClient):
    email = "  Alex.Rivera@Example.com "
    expected_em_hash = hashlib.sha256("alex.rivera@example.com".encode()).hexdigest()

    # 1. Anonymous PageView with visitor cookie + fbclid
    r1 = client.post(
        "/api/collect",
        json={
            "event_id": "pv_stitch_001",
            "event_name": "PageView",
            "source": "browser",
            "visitor_id": "ost_vis_stitch_1",
            "event_source_url": "https://shop.example.com/?fbclid=IwAR_stitch_xyz",
            "user_data": {"fbclid": "IwAR_stitch_xyz", "fbp": "fb.1.1700000000.111222333"},
        },
    )
    assert r1.status_code == 200
    assert "ost_id" in r1.cookies
    d1 = r1.json()
    assert d1["status"] == "accepted"
    assert d1["deduplicated"] is False
    person_id = d1["person_id"]

    # 2. Purchase on SAME visitor with email + phone -> stitches to same person_id
    r2 = client.post(
        "/api/collect",
        json={
            "event_id": "order_99001",
            "event_name": "Purchase",
            "source": "shopify_pixel",
            "visitor_id": "ost_vis_stitch_1",
            "event_source_url": "https://shop.example.com/thank_you",
            "value": 149.5,
            "currency": "USD",
            "order_id": "99001",
            "content_ids": ["SKU-99"],
            "contents": [{"id": "SKU-99", "quantity": 1, "item_price": 149.5}],
            "user_data": {
                "email": email,
                "phone": "+1 (415) 555-0188",
                "first_name": "Alex",
                "last_name": "Rivera",
                "city": "Austin",
                "state": "TX",
                "postal_code": "78701",
                "country": "US",
                "external_id": "cust_99001",
            },
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["person_id"] == person_id
    assert d2["deduplicated"] is False
    assert d2["emq_score"] >= 8.0
    assert len(d2["deliveries"]) == 4

    # 3. Server webhook duplicate copy of SAME order_99001 -> deduplicated!
    r3 = client.post(
        "/api/collect",
        json={
            "event_id": "order_99001",
            "event_name": "Purchase",
            "source": "server",
            "visitor_id": "ost_vis_stitch_1",
            "value": 149.5,
            "currency": "USD",
            "order_id": "99001",
            "user_data": {"email": email},
        },
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["status"] == "deduplicated"
    assert d3["deduplicated"] is True
    assert d3["deliveries"] == []

    # 4. Different visitor cookie with SAME email -> stitches into SAME person_id
    r4 = client.post(
        "/api/collect",
        json={
            "event_id": "vc_second_device",
            "event_name": "ViewContent",
            "source": "browser",
            "visitor_id": "ost_vis_stitch_2",
            "user_data": {"email": email},
        },
    )
    assert r4.status_code == 200
    assert r4.json()["person_id"] == person_id

    # 5. Inspect stitched identity profile
    prof = client.get(f"/api/identities/{person_id}")
    assert prof.status_code == 200
    p = prof.json()
    assert expected_em_hash in p["em_hashes"]
    assert "ost_vis_stitch_1" in p["visitor_ids"]
    assert "ost_vis_stitch_2" in p["visitor_ids"]
    assert "IwAR_stitch_xyz" in p["click_ids"]["fbclid"]
    assert p["purchase_count"] == 1
    assert p["total_value"] == 149.5

    # 6. Conflicting email on same visitor cookie must NOT merge into first person
    r5 = client.post(
        "/api/collect",
        json={
            "event_id": "pv_other_person",
            "event_name": "PageView",
            "source": "browser",
            "visitor_id": "ost_vis_stitch_1",
            "user_data": {"email": "different.person@example.com"},
        },
    )
    assert r5.status_code == 200
    assert r5.json()["person_id"] != person_id

    # 7. Event detail & delete CRUD
    ev_detail = client.get(f"/api/events/{d2['event_row_id']}")
    assert ev_detail.status_code == 200
    ev_json = ev_detail.json()
    assert ev_json["user_data"]["em"] == expected_em_hash
    # Verify exact dry-run payloads exist for Meta, TikTok, Google Ads, Klaviyo
    dests = {dlv["destination"]: dlv for dlv in ev_json["deliveries"]}
    assert set(dests.keys()) == {"meta", "tiktok", "google_ads", "klaviyo"}
    assert dests["meta"]["request_payload"]["data"][0]["event_name"] == "Purchase"
    assert dests["tiktok"]["request_payload"]["data"][0]["event"] == "CompletePayment"
    assert dests["google_ads"]["request_payload"]["conversions"][0]["orderId"] == "99001"
    assert dests["klaviyo"]["request_payload"]["data"]["attributes"]["metric"]["data"]["attributes"]["name"] == "Placed Order"

    del_ev = client.delete(f"/api/events/{d2['event_row_id']}")
    assert del_ev.status_code == 200
    assert client.get(f"/api/events/{d2['event_row_id']}").status_code == 404

    del_id = client.delete(f"/api/identities/{person_id}")
    assert del_id.status_code == 200
    assert client.get(f"/api/identities/{person_id}").status_code == 404


def test_dashboard_emq_events_and_identities_queries(client: TestClient):
    dash = client.get("/api/dashboard")
    assert dash.status_code == 200
    dj = dash.json()
    assert dj["kpis"]["unique_events"] > 0
    assert dj["kpis"]["duplicate_events"] > 0
    assert dj["kpis"]["dedup_rate_pct"] > 0
    assert len(dj["destinations"]) == 4
    assert len(dj["funnel"]) == 5
    assert len(dj["timeline"]) == 24

    emq = client.get("/api/emq")
    assert emq.status_code == 200
    ej = emq.json()
    assert ej["is_estimate"] is True
    assert "not Meta's official" in ej["disclaimer"]
    assert 0.0 <= ej["overall_score"] <= 10.0
    param_keys = {p["key"] for p in ej["parameters"]}
    assert param_keys == {
        "em",
        "ph",
        "fn",
        "ln",
        "ct",
        "st",
        "zp",
        "country",
        "external_id",
        "client_ip",
        "user_agent",
        "fbc",
        "fbp",
    }
    assert len(ej["by_event_type"]) == 5

    ev_list = client.get("/api/events", params={"event_name": "Purchase", "destination": "meta"})
    assert ev_list.status_code == 200
    assert ev_list.json()["total"] > 0

    id_list = client.get("/api/identities", params={"identified_only": "true"})
    assert id_list.status_code == 200
    assert id_list.json()["total"] > 0


def test_deliveries_retry_queue_and_dlq_lifecycle(client: TestClient):
    # Send test event with simulated failure on meta + duplicate
    res = client.post(
        "/api/events/test",
        json={
            "event_name": "Purchase",
            "simulate_duplicate": True,
            "simulate_failure_destination": "meta",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["duplicate"]["deduplicated"] is True
    meta_dlv = next(d for d in body["primary"]["deliveries"] if d["destination"] == "meta")
    assert meta_dlv["status"] == "retrying"

    # List retrying queue
    q = client.get("/api/deliveries", params={"status": "retrying"})
    assert q.status_code == 200
    assert q.json()["total"] >= 1

    # Retry single delivery (in demo dry-run mode it resolves to dry_run)
    r_retry = client.post(f"/api/deliveries/{meta_dlv['id']}/retry")
    assert r_retry.status_code == 200
    assert r_retry.json()["status"] == "dry_run"
    assert r_retry.json()["attempts"] == 2

    # List DLQ from seed, discard one, retry remaining
    dlq = client.get("/api/deliveries", params={"status": "dead_letter"})
    assert dlq.status_code == 200
    dlq_items = dlq.json()["items"]
    assert len(dlq_items) >= 2

    disc = client.post(f"/api/deliveries/{dlq_items[0]['id']}/discard")
    assert disc.status_code == 200
    assert disc.json()["status"] == "discarded"

    retry_all = client.post("/api/deliveries/dlq/retry-all")
    assert retry_all.status_code == 200
    assert retry_all.json()["retried"] >= 1

    # Delete a delivery
    del_d = client.delete(f"/api/deliveries/{dlq_items[0]['id']}")
    assert del_d.status_code == 200
    assert client.post(f"/api/deliveries/{dlq_items[0]['id']}/retry").status_code == 404

    # Process queue endpoint works cleanly
    pq = client.post("/api/deliveries/process-queue")
    assert pq.status_code == 200
    assert "processed" in pq.json()


def test_exports_csv_and_json(client: TestClient):
    for ep in ("/api/export/events", "/api/export/identities", "/api/export/deliveries"):
        r_csv = client.get(ep, params={"format": "csv"})
        assert r_csv.status_code == 200
        assert "text/csv" in r_csv.headers["content-type"]
        assert len(r_csv.text.splitlines()) >= 2

        r_json = client.get(ep, params={"format": "json"})
        assert r_json.status_code == 200
        assert r_json.json()["count"] >= 1

        r_bad = client.get(ep, params={"format": "xml"})
        assert r_bad.status_code == 400


def test_settings_masking_and_injection_rejection(client: TestClient):
    # Read initial settings
    s0 = client.get("/api/settings")
    assert s0.status_code == 200
    assert s0.json()["is_demo_mode"] is True

    # Save a secret token + dataset id -> flips Meta to live mode, NEVER echoes raw secret back!
    secret_tok = "EAAG_super_secret_token_9876"
    upd = client.put(
        "/api/settings",
        json={
            "settings": {
                "BRAND_NAME": "Nova DTC",
                "META_DATASET_ID": "123456789012345",
                "META_ACCESS_TOKEN": secret_tok,
            }
        },
    )
    assert upd.status_code == 200
    raw_text = upd.text
    assert secret_tok not in raw_text
    body = upd.json()
    assert body["is_demo_mode"] is False
    assert body["destinations"]["meta"]["mode"] == "live"
    token_field = next(f for f in body["fields"] if f["key"] == "META_ACCESS_TOKEN")
    assert token_field["configured"] is True
    assert token_field["value"] == ""
    assert token_field["masked"] == "••••9876"

    # Reject newline / .env injection
    inj1 = client.put(
        "/api/settings",
        json={"settings": {"BRAND_NAME": "Good\nMALICIOUS_KEY=1"}},
    )
    assert inj1.status_code == 400

    inj2 = client.put(
        "/api/settings",
        json={"settings": {"META_ACCESS_TOKEN": "tok\r\nFAKE=1"}},
    )
    assert inj2.status_code == 400

    # Reject unknown key
    unk = client.put("/api/settings", json={"settings": {"ARBITRARY_KEY": "abc"}})
    assert unk.status_code == 400

    # Reject invalid URL / integer bounds
    bad_url = client.put("/api/settings", json={"settings": {"COLLECTOR_PUBLIC_URL": "ftp://bad"}})
    assert bad_url.status_code == 400

    bad_days = client.put("/api/settings", json={"settings": {"COOKIE_MAX_AGE_DAYS": "9999"}})
    assert bad_days.status_code == 400

    # Clear secret back to demo mode
    clr = client.put(
        "/api/settings",
        json={"settings": {"META_DATASET_ID": "", "META_ACCESS_TOKEN": ""}},
    )
    assert clr.status_code == 200
    assert clr.json()["is_demo_mode"] is True


def test_bad_inputs_return_4xx_never_500(client: TestClient):
    # Invalid event_name
    r1 = client.post("/api/collect", json={"event_name": "InvalidEvent"})
    assert 400 <= r1.status_code < 500

    # Negative value
    r2 = client.post("/api/collect", json={"event_name": "Purchase", "value": -10})
    assert 400 <= r2.status_code < 500

    # Invalid currency
    r3 = client.post("/api/collect", json={"event_name": "Purchase", "currency": "DOLLARS"})
    assert 400 <= r3.status_code < 500

    # Invalid event_time
    r4 = client.post("/api/collect", json={"event_name": "PageView", "event_time": "not-a-date"})
    assert 400 <= r4.status_code < 500

    # Invalid URL
    r5 = client.post("/api/collect", json={"event_name": "PageView", "event_source_url": "javascript:void(0)"})
    assert 400 <= r5.status_code < 500

    # Malformed JSON body
    r6 = client.post(
        "/api/collect",
        content=b"{not valid json",
        headers={"Content-Type": "application/json"},
    )
    assert 400 <= r6.status_code < 500

    # Bad filter params
    assert client.get("/api/events", params={"event_name": "Nope"}).status_code == 400
    assert client.get("/api/events", params={"destination": "unknown"}).status_code == 400
    assert client.get("/api/deliveries", params={"status": "bogus"}).status_code == 400
    assert client.get("/api/events/nonexistent_id").status_code == 404
    assert client.get("/api/identities/nonexistent_id").status_code == 404
    assert client.delete("/api/events/nonexistent_id").status_code == 404
    assert client.delete("/api/identities/nonexistent_id").status_code == 404
    assert client.delete("/api/deliveries/nonexistent_id").status_code == 404
    assert client.get("/api/unknown-endpoint").status_code == 404


def test_demo_reset(client: TestClient):
    res = client.post("/api/demo/reset")
    assert res.status_code == 200
    assert res.json()["reset"] is True
    assert res.json()["events"] > 50
