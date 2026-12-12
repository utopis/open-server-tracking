"""Thread-safe DuckDB database layer for Open Server Tracking."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import duckdb

from app.config import get_duckdb_path

_DB_LOCK = threading.RLock()
_CONN: duckdb.DuckDBPyConnection | None = None
_ACTIVE_PATH: Path | None = None


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS events (
    id VARCHAR PRIMARY KEY,
    event_id VARCHAR NOT NULL,
    event_name VARCHAR NOT NULL,
    source VARCHAR NOT NULL,
    is_duplicate BOOLEAN NOT NULL DEFAULT FALSE,
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    visitor_id VARCHAR NOT NULL,
    person_id VARCHAR NOT NULL,
    event_time TIMESTAMP NOT NULL,
    received_at TIMESTAMP NOT NULL,
    event_source_url VARCHAR,
    action_source VARCHAR NOT NULL DEFAULT 'website',
    value DOUBLE,
    currency VARCHAR,
    order_id VARCHAR,
    content_ids_json VARCHAR,
    contents_json VARCHAR,
    user_data_json VARCHAR NOT NULL,
    custom_data_json VARCHAR,
    consent_json VARCHAR,
    emq_score DOUBLE NOT NULL DEFAULT 0.0,
    raw_payload_json VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS identities (
    person_id VARCHAR PRIMARY KEY,
    primary_visitor_id VARCHAR,
    visitor_ids_json VARCHAR NOT NULL DEFAULT '[]',
    em_hashes_json VARCHAR NOT NULL DEFAULT '[]',
    ph_hashes_json VARCHAR NOT NULL DEFAULT '[]',
    external_ids_json VARCHAR NOT NULL DEFAULT '[]',
    click_ids_json VARCHAR NOT NULL DEFAULT '{}',
    traits_json VARCHAR NOT NULL DEFAULT '{}',
    first_seen TIMESTAMP NOT NULL,
    last_seen TIMESTAMP NOT NULL,
    event_count INTEGER NOT NULL DEFAULT 0,
    purchase_count INTEGER NOT NULL DEFAULT 0,
    total_value DOUBLE NOT NULL DEFAULT 0.0,
    is_demo BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS identity_edges (
    id VARCHAR PRIMARY KEY,
    id_type VARCHAR NOT NULL,
    id_value VARCHAR NOT NULL,
    person_id VARCHAR NOT NULL,
    first_seen TIMESTAMP NOT NULL,
    last_seen TIMESTAMP NOT NULL,
    UNIQUE(id_type, id_value)
);

CREATE TABLE IF NOT EXISTS deliveries (
    id VARCHAR PRIMARY KEY,
    event_row_id VARCHAR NOT NULL,
    event_id VARCHAR NOT NULL,
    event_name VARCHAR NOT NULL,
    destination VARCHAR NOT NULL,
    mode VARCHAR NOT NULL,
    status VARCHAR NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 1,
    max_attempts INTEGER NOT NULL DEFAULT 5,
    next_retry_at TIMESTAMP,
    http_status INTEGER,
    endpoint_url VARCHAR NOT NULL,
    request_payload_json VARCHAR NOT NULL,
    response_body VARCHAR,
    error_message VARCHAR,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL,
    is_demo BOOLEAN NOT NULL DEFAULT FALSE
);
"""


def _ensure_conn() -> duckdb.DuckDBPyConnection:
    global _CONN, _ACTIVE_PATH
    desired_path = get_duckdb_path()
    if _CONN is not None and _ACTIVE_PATH == desired_path:
        return _CONN
    if _CONN is not None:
        try:
            _CONN.close()
        except Exception:
            pass
        _CONN = None
    desired_path.parent.mkdir(parents=True, exist_ok=True)
    _CONN = duckdb.connect(str(desired_path))
    _CONN.execute("SET TimeZone = 'UTC'")
    _ACTIVE_PATH = desired_path
    for stmt in [s.strip() for s in SCHEMA_SQL.split(";") if s.strip()]:
        _CONN.execute(stmt)
    return _CONN


def init_db() -> None:
    with _DB_LOCK:
        _ensure_conn()


def close_db() -> None:
    global _CONN, _ACTIVE_PATH
    with _DB_LOCK:
        if _CONN is not None:
            try:
                _CONN.close()
            except Exception:
                pass
            _CONN = None
            _ACTIVE_PATH = None


def execute(sql: str, params: list[Any] | tuple[Any, ...] | None = None) -> None:
    with _DB_LOCK:
        conn = _ensure_conn()
        if params is None:
            conn.execute(sql)
        else:
            conn.execute(sql, list(params))


def fetch_one(sql: str, params: list[Any] | tuple[Any, ...] | None = None) -> dict[str, Any] | None:
    with _DB_LOCK:
        conn = _ensure_conn()
        cur = conn.execute(sql, list(params) if params is not None else [])
        row = cur.fetchone()
        if row is None:
            return None
        cols = [d[0] for d in cur.description]
        return dict(zip(cols, row))


def fetch_all(sql: str, params: list[Any] | tuple[Any, ...] | None = None) -> list[dict[str, Any]]:
    with _DB_LOCK:
        conn = _ensure_conn()
        cur = conn.execute(sql, list(params) if params is not None else [])
        rows = cur.fetchall()
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in rows]


def clear_all_tables() -> None:
    with _DB_LOCK:
        conn = _ensure_conn()
        conn.execute("DELETE FROM deliveries")
        conn.execute("DELETE FROM events")
        conn.execute("DELETE FROM identity_edges")
        conn.execute("DELETE FROM identities")


def count_events() -> int:
    row = fetch_one("SELECT COUNT(*) AS cnt FROM events")
    return int(row["cnt"]) if row else 0


def has_only_demo_data() -> bool:
    row = fetch_one(
        "SELECT COUNT(*) AS total, SUM(CASE WHEN is_demo THEN 1 ELSE 0 END) AS demo_cnt FROM events"
    )
    if not row or not row["total"]:
        return False
    return int(row["total"]) == int(row["demo_cnt"] or 0)
