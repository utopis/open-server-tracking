"""Identity normalization, SHA-256 hashing, and deterministic identity stitching."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from app import db

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_NON_DIGIT_RE = re.compile(r"\D+")
_PUNCT_WS_RE = re.compile(r"[^a-z0-9]+")


def is_sha256_hex(value: str) -> bool:
    return bool(value and _SHA256_RE.match(value.strip().lower()))


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def normalize_and_hash_email(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    val = raw.strip().lower()
    if not val:
        return None
    if is_sha256_hex(val):
        return val
    return sha256_hex(val)


def normalize_and_hash_phone(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    val = raw.strip().lower()
    if not val:
        return None
    if is_sha256_hex(val):
        return val
    digits = _NON_DIGIT_RE.sub("", val).lstrip("0")
    if len(digits) < 7:
        return None
    return sha256_hex(digits)


def normalize_and_hash_text(raw: str | None, *, strip_all_non_alnum: bool = False) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    val = raw.strip().lower()
    if not val:
        return None
    if is_sha256_hex(val):
        return val
    if strip_all_non_alnum:
        val = _PUNCT_WS_RE.sub("", val)
    if not val:
        return None
    return sha256_hex(val)


def normalize_user_data(
    raw_user: dict[str, Any] | None,
    *,
    client_ip: str | None = None,
    user_agent: str | None = None,
    event_time_ms: int | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return (normalized_user_data, non_pii_traits) with SHA-256 hashed PII."""
    src = dict(raw_user or {})
    out: dict[str, Any] = {}
    traits: dict[str, Any] = {}

    em = normalize_and_hash_email(src.get("em") or src.get("email"))
    if em:
        out["em"] = em

    ph = normalize_and_hash_phone(src.get("ph") or src.get("phone"))
    if ph:
        out["ph"] = ph

    fn_raw = src.get("fn") or src.get("first_name")
    fn = normalize_and_hash_text(fn_raw, strip_all_non_alnum=True)
    if fn:
        out["fn"] = fn
        traits["has_name"] = True

    ln_raw = src.get("ln") or src.get("last_name")
    ln = normalize_and_hash_text(ln_raw, strip_all_non_alnum=True)
    if ln:
        out["ln"] = ln
        traits["has_name"] = True

    ct_raw = src.get("ct") or src.get("city")
    ct = normalize_and_hash_text(ct_raw, strip_all_non_alnum=True)
    if ct:
        out["ct"] = ct
        if isinstance(ct_raw, str) and not is_sha256_hex(ct_raw):
            traits["city"] = ct_raw.strip()[:40]

    st_raw = src.get("st") or src.get("state")
    st = normalize_and_hash_text(st_raw, strip_all_non_alnum=True)
    if st:
        out["st"] = st
        if isinstance(st_raw, str) and not is_sha256_hex(st_raw):
            traits["state"] = st_raw.strip().upper()[:16]

    zp_raw = src.get("zp") or src.get("zip") or src.get("postal_code")
    zp = normalize_and_hash_text(zp_raw, strip_all_non_alnum=True)
    if zp:
        out["zp"] = zp

    country_raw = src.get("country")
    country = normalize_and_hash_text(country_raw, strip_all_non_alnum=True)
    if country:
        out["country"] = country
        if isinstance(country_raw, str) and not is_sha256_hex(country_raw):
            traits["country"] = country_raw.strip().upper()[:4]

    ext_raw = src.get("external_id") or src.get("customer_id")
    if isinstance(ext_raw, (int, float)):
        ext_raw = str(int(ext_raw))
    ext = normalize_and_hash_text(ext_raw)
    if ext:
        out["external_id"] = ext
        if isinstance(ext_raw, str) and not is_sha256_hex(ext_raw):
            out["external_id_raw"] = ext_raw.strip()[:64]

    ip_val = (src.get("client_ip_address") or src.get("client_ip") or client_ip or "").strip()
    if ip_val:
        out["client_ip_address"] = ip_val[:64]

    ua_val = (src.get("client_user_agent") or src.get("user_agent") or user_agent or "").strip()
    if ua_val:
        out["client_user_agent"] = ua_val[:512]

    fbclid = (src.get("fbclid") or "").strip()
    fbc = (src.get("fbc") or "").strip()
    if fbclid and not fbc:
        ts_ms = event_time_ms or int(datetime.now(timezone.utc).timestamp() * 1000)
        fbc = f"fb.1.{ts_ms}.{fbclid}"
    if fbc:
        out["fbc"] = fbc[:256]
    if fbclid:
        out["fbclid"] = fbclid[:200]
    elif fbc and fbc.startswith("fb.") and len(fbc.split(".")) >= 4:
        out["fbclid"] = ".".join(fbc.split(".")[3:])[:200]

    fbp = (src.get("fbp") or "").strip()
    if fbp:
        out["fbp"] = fbp[:128]

    gclid = (src.get("gclid") or "").strip()
    if gclid:
        out["gclid"] = gclid[:200]

    ttclid = (src.get("ttclid") or "").strip()
    if ttclid:
        out["ttclid"] = ttclid[:200]

    return out, traits


def _unique_append(items: list[str], val: str | None) -> list[str]:
    if not val:
        return items
    if val not in items:
        items.append(val)
    return items


def _merge_click_ids(existing: dict[str, list[str]], user_data: dict[str, Any]) -> dict[str, list[str]]:
    merged = {
        "fbclid": list(existing.get("fbclid", [])),
        "gclid": list(existing.get("gclid", [])),
        "ttclid": list(existing.get("ttclid", [])),
        "fbc": list(existing.get("fbc", [])),
        "fbp": list(existing.get("fbp", [])),
    }
    for key in ("fbclid", "gclid", "ttclid", "fbc", "fbp"):
        val = user_data.get(key)
        if isinstance(val, str) and val and val not in merged[key]:
            merged[key].append(val)
    return merged


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _load_identity(person_id: str) -> dict[str, Any] | None:
    row = db.fetch_one("SELECT * FROM identities WHERE person_id = ?", [person_id])
    if not row:
        return None
    return {
        "person_id": row["person_id"],
        "primary_visitor_id": row["primary_visitor_id"],
        "visitor_ids": json.loads(row["visitor_ids_json"] or "[]"),
        "em_hashes": json.loads(row["em_hashes_json"] or "[]"),
        "ph_hashes": json.loads(row["ph_hashes_json"] or "[]"),
        "external_ids": json.loads(row["external_ids_json"] or "[]"),
        "click_ids": json.loads(row["click_ids_json"] or "{}"),
        "traits": json.loads(row["traits_json"] or "{}"),
        "first_seen": _ensure_utc(row["first_seen"]),
        "last_seen": _ensure_utc(row["last_seen"]),
        "event_count": int(row["event_count"] or 0),
        "purchase_count": int(row["purchase_count"] or 0),
        "total_value": float(row["total_value"] or 0.0),
        "is_demo": bool(row["is_demo"]),
    }


def _collect_edges_from_event(visitor_id: str, user_data: dict[str, Any]) -> list[tuple[str, str]]:
    edges: list[tuple[str, str]] = []
    if visitor_id:
        edges.append(("visitor_id", visitor_id))
    for key in ("em", "ph", "external_id", "fbclid", "gclid", "ttclid"):
        val = user_data.get(key)
        if isinstance(val, str) and val:
            edges.append((key, val))
    return edges


def resolve_and_stitch_identity(
    *,
    visitor_id: str,
    user_data: dict[str, Any],
    traits: dict[str, Any],
    event_time: datetime,
    event_name: str,
    value: float | None,
    is_duplicate: bool,
    is_demo: bool,
) -> tuple[str, dict[str, Any]]:
    """Resolve person_id via deterministic union-find stitching and enrich user_data.

    Safety rule: never merge two profiles that already hold conflicting known email hashes.
    """
    event_time = _ensure_utc(event_time)
    edges = _collect_edges_from_event(visitor_id, user_data)
    candidate_ids: list[str] = []
    edge_hits: dict[tuple[str, str], str] = {}

    for id_type, id_value in edges:
        row = db.fetch_one(
            "SELECT person_id FROM identity_edges WHERE id_type = ? AND id_value = ?",
            [id_type, id_value],
        )
        if row:
            pid = row["person_id"]
            edge_hits[(id_type, id_value)] = pid
            if pid not in candidate_ids:
                candidate_ids.append(pid)

    event_em = user_data.get("em")
    chosen_pid: str | None = None
    merge_pids: list[str] = []

    if not candidate_ids:
        chosen_pid = f"per_{uuid.uuid4().hex[:14]}"
    elif len(candidate_ids) == 1:
        single = _load_identity(candidate_ids[0])
        # If this visitor cookie belonged to another known email, split cleanly rather than merging two people
        if single and event_em and single["em_hashes"] and event_em not in single["em_hashes"]:
            chosen_pid = f"per_{uuid.uuid4().hex[:14]}"
        else:
            chosen_pid = candidate_ids[0]
    else:
        profiles = {pid: _load_identity(pid) for pid in candidate_ids}
        # Prefer profile matching event email/phone/external_id, else earliest first_seen
        em_match = next(
            (pid for pid, p in profiles.items() if p and event_em and event_em in p["em_hashes"]),
            None,
        )
        if em_match:
            chosen_pid = em_match
        else:
            valid_profiles = [p for p in profiles.values() if p is not None]
            valid_profiles.sort(key=lambda p: p["first_seen"])
            chosen_pid = valid_profiles[0]["person_id"] if valid_profiles else candidate_ids[0]

        chosen_profile = profiles.get(chosen_pid)
        chosen_emails = set(chosen_profile["em_hashes"]) if chosen_profile else set()
        if event_em:
            chosen_emails.add(event_em)

        for pid, prof in profiles.items():
            if pid == chosen_pid or prof is None:
                continue
            other_emails = set(prof["em_hashes"])
            # Only merge if there is no conflicting distinct email hash
            if chosen_emails and other_emails and chosen_emails.isdisjoint(other_emails):
                continue
            merge_pids.append(pid)
            chosen_emails.update(other_emails)

    assert chosen_pid is not None
    base = _load_identity(chosen_pid)

    if base is None:
        base = {
            "person_id": chosen_pid,
            "primary_visitor_id": visitor_id,
            "visitor_ids": [visitor_id] if visitor_id else [],
            "em_hashes": [],
            "ph_hashes": [],
            "external_ids": [],
            "click_ids": {"fbclid": [], "gclid": [], "ttclid": [], "fbc": [], "fbp": []},
            "traits": {},
            "first_seen": event_time,
            "last_seen": event_time,
            "event_count": 0,
            "purchase_count": 0,
            "total_value": 0.0,
            "is_demo": is_demo,
        }

    # Merge absorbed profiles into base
    for old_pid in merge_pids:
        old = _load_identity(old_pid)
        if not old:
            continue
        for vid in old["visitor_ids"]:
            _unique_append(base["visitor_ids"], vid)
        for h in old["em_hashes"]:
            _unique_append(base["em_hashes"], h)
        for h in old["ph_hashes"]:
            _unique_append(base["ph_hashes"], h)
        for ext in old["external_ids"]:
            _unique_append(base["external_ids"], ext)
        for k in ("fbclid", "gclid", "ttclid", "fbc", "fbp"):
            for v in old["click_ids"].get(k, []):
                if v not in base["click_ids"].setdefault(k, []):
                    base["click_ids"][k].append(v)
        base["traits"].update(old["traits"])
        if old["first_seen"] < base["first_seen"]:
            base["first_seen"] = old["first_seen"]
        if old["last_seen"] > base["last_seen"]:
            base["last_seen"] = old["last_seen"]
        base["event_count"] += old["event_count"]
        base["purchase_count"] += old["purchase_count"]
        base["total_value"] += old["total_value"]
        base["is_demo"] = base["is_demo"] and old["is_demo"]

        db.execute("UPDATE identity_edges SET person_id = ? WHERE person_id = ?", [chosen_pid, old_pid])
        db.execute("UPDATE events SET person_id = ? WHERE person_id = ?", [chosen_pid, old_pid])
        db.execute("DELETE FROM identities WHERE person_id = ?", [old_pid])

    # Apply current event signals to profile
    _unique_append(base["visitor_ids"], visitor_id)
    if not base["primary_visitor_id"] and visitor_id:
        base["primary_visitor_id"] = visitor_id
    _unique_append(base["em_hashes"], user_data.get("em"))
    _unique_append(base["ph_hashes"], user_data.get("ph"))
    _unique_append(base["external_ids"], user_data.get("external_id"))
    base["click_ids"] = _merge_click_ids(base["click_ids"], user_data)
    base["traits"].update(traits)

    if event_time < base["first_seen"]:
        base["first_seen"] = event_time
    if event_time > base["last_seen"]:
        base["last_seen"] = event_time

    if not is_duplicate:
        base["event_count"] += 1
        if event_name == "Purchase":
            base["purchase_count"] += 1
            if value is not None:
                base["total_value"] = round(base["total_value"] + float(value), 2)
    base["is_demo"] = base["is_demo"] and is_demo

    # Upsert identity row
    existing_row = db.fetch_one("SELECT person_id FROM identities WHERE person_id = ?", [chosen_pid])
    if existing_row:
        db.execute(
            """
            UPDATE identities
            SET primary_visitor_id = ?,
                visitor_ids_json = ?,
                em_hashes_json = ?,
                ph_hashes_json = ?,
                external_ids_json = ?,
                click_ids_json = ?,
                traits_json = ?,
                first_seen = ?,
                last_seen = ?,
                event_count = ?,
                purchase_count = ?,
                total_value = ?,
                is_demo = ?
            WHERE person_id = ?
            """,
            [
                base["primary_visitor_id"],
                json.dumps(base["visitor_ids"]),
                json.dumps(base["em_hashes"]),
                json.dumps(base["ph_hashes"]),
                json.dumps(base["external_ids"]),
                json.dumps(base["click_ids"]),
                json.dumps(base["traits"]),
                base["first_seen"],
                base["last_seen"],
                base["event_count"],
                base["purchase_count"],
                base["total_value"],
                base["is_demo"],
                chosen_pid,
            ],
        )
    else:
        db.execute(
            """
            INSERT INTO identities (
                person_id, primary_visitor_id, visitor_ids_json, em_hashes_json,
                ph_hashes_json, external_ids_json, click_ids_json, traits_json,
                first_seen, last_seen, event_count, purchase_count, total_value, is_demo
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                chosen_pid,
                base["primary_visitor_id"],
                json.dumps(base["visitor_ids"]),
                json.dumps(base["em_hashes"]),
                json.dumps(base["ph_hashes"]),
                json.dumps(base["external_ids"]),
                json.dumps(base["click_ids"]),
                json.dumps(base["traits"]),
                base["first_seen"],
                base["last_seen"],
                base["event_count"],
                base["purchase_count"],
                base["total_value"],
                base["is_demo"],
            ],
        )

    # Upsert edges (skip rebinding an edge that belongs to a conflicting email profile)
    for id_type, id_value in edges:
        existing_edge = db.fetch_one(
            "SELECT id, person_id FROM identity_edges WHERE id_type = ? AND id_value = ?",
            [id_type, id_value],
        )
        if existing_edge:
            if existing_edge["person_id"] == chosen_pid:
                db.execute(
                    "UPDATE identity_edges SET last_seen = ? WHERE id = ?",
                    [event_time, existing_edge["id"]],
                )
        else:
            db.execute(
                """
                INSERT INTO identity_edges (id, id_type, id_value, person_id, first_seen, last_seen)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [f"edge_{uuid.uuid4().hex[:14]}", id_type, id_value, chosen_pid, event_time, event_time],
            )

    # Enrich outgoing event user_data with stitched profile identifiers
    enriched = dict(user_data)
    if not enriched.get("em") and base["em_hashes"]:
        enriched["em"] = base["em_hashes"][0]
    if not enriched.get("ph") and base["ph_hashes"]:
        enriched["ph"] = base["ph_hashes"][0]
    if not enriched.get("external_id") and base["external_ids"]:
        enriched["external_id"] = base["external_ids"][0]
    for ck in ("fbc", "fbp", "fbclid", "gclid", "ttclid"):
        vals = base["click_ids"].get(ck) or []
        if not enriched.get(ck) and vals:
            enriched[ck] = vals[-1]

    return chosen_pid, enriched
