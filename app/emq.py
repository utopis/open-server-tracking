"""Real-time Event Match Quality (EMQ) diagnostic scorer (estimate).

Explicitly modeled on Meta's public Conversions API customer information
parameter priority guidance. This is a transparent local estimate, NOT
Meta's official Event Match Quality score.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from app import db
from app.config import ALLOWED_EVENT_NAMES

EMQ_DISCLAIMER = (
    "Estimated Event Match Quality modeled on Meta's public Conversions API parameter "
    "priority guidance — not Meta's official EMQ score."
)


@dataclass(frozen=True)
class ParameterSpec:
    key: str
    user_data_field: str
    label: str
    priority: str  # "High", "Medium-High", "Medium", "Supporting"
    weight: float
    fix_tip: str


EMQ_PARAMETERS: list[ParameterSpec] = [
    ParameterSpec(
        key="em",
        user_data_field="em",
        label="Email (em)",
        priority="High",
        weight=2.1,
        fix_tip="Capture customer email on checkout_contact_info_submitted, login, and Klaviyo click links; normalize lowercase/trim and SHA-256 hash.",
    ),
    ParameterSpec(
        key="ph",
        user_data_field="ph",
        label="Phone (ph)",
        priority="High",
        weight=1.4,
        fix_tip="Collect phone number at checkout and SMS opt-ins; strip formatting to E.164 digits before SHA-256 hashing.",
    ),
    ParameterSpec(
        key="fbc",
        user_data_field="fbc",
        label="Click ID (fbc)",
        priority="High",
        weight=1.35,
        fix_tip="Install the /t.js snippet or theme script to read ?fbclid= on landing pages and synthesize fb.1.<ms>.<fbclid> into first-party storage.",
    ),
    ParameterSpec(
        key="fbp",
        user_data_field="fbp",
        label="Browser ID (fbp)",
        priority="Medium-High",
        weight=1.0,
        fix_tip="Read the _fbp cookie in your storefront snippet and forward it on every browser and server event for the same session.",
    ),
    ParameterSpec(
        key="external_id",
        user_data_field="external_id",
        label="External ID (external_id)",
        priority="Medium-High",
        weight=0.9,
        fix_tip="Pass Shopify customer.id or your durable first-party ost_id as external_id consistently across PageView through Purchase.",
    ),
    ParameterSpec(
        key="client_ip",
        user_data_field="client_ip_address",
        label="Client IP Address",
        priority="Medium",
        weight=0.75,
        fix_tip="Do not hash client_ip_address. Ensure your reverse proxy forwards X-Forwarded-For so the collector captures the shopper's real IP.",
    ),
    ParameterSpec(
        key="user_agent",
        user_data_field="client_user_agent",
        label="Client User Agent",
        priority="Medium",
        weight=0.65,
        fix_tip="Forward the browser User-Agent header unmodified from storefront requests and store it on the stitched profile for server webhooks.",
    ),
    ParameterSpec(
        key="fn",
        user_data_field="fn",
        label="First Name (fn)",
        priority="Medium",
        weight=0.4,
        fix_tip="Map shipping/billing firstName in Shopify Customer Events checkout hooks, lowercase/strip punctuation, and SHA-256 hash.",
    ),
    ParameterSpec(
        key="ln",
        user_data_field="ln",
        label="Last Name (ln)",
        priority="Medium",
        weight=0.4,
        fix_tip="Map shipping/billing lastName in checkout_started and checkout_completed events and SHA-256 hash.",
    ),
    ParameterSpec(
        key="zp",
        user_data_field="zp",
        label="Postal / ZIP (zp)",
        priority="Supporting",
        weight=0.35,
        fix_tip="Send normalized lowercase postal/ZIP code (no spaces/hyphens) from Shopify checkout shippingAddress.",
    ),
    ParameterSpec(
        key="ct",
        user_data_field="ct",
        label="City (ct)",
        priority="Supporting",
        weight=0.25,
        fix_tip="Include shipping/billing city (lowercase, spaces removed, SHA-256 hashed) on checkout and purchase events.",
    ),
    ParameterSpec(
        key="st",
        user_data_field="st",
        label="State / Region (st)",
        priority="Supporting",
        weight=0.25,
        fix_tip="Include 2-character state/province code (lowercase, SHA-256 hashed) from checkout address data.",
    ),
    ParameterSpec(
        key="country",
        user_data_field="country",
        label="Country (country)",
        priority="Supporting",
        weight=0.2,
        fix_tip="Pass 2-letter ISO country code (lowercase, SHA-256 hashed) — available even before checkout via store locale.",
    ),
]

TOTAL_WEIGHT = sum(p.weight for p in EMQ_PARAMETERS)  # 10.0


def _param_present(user_data: dict[str, Any], spec: ParameterSpec) -> bool:
    val = user_data.get(spec.user_data_field)
    if val is None and spec.key != spec.user_data_field:
        val = user_data.get(spec.key)
    if isinstance(val, str):
        return bool(val.strip())
    if isinstance(val, list):
        return any(isinstance(v, str) and v.strip() for v in val)
    return bool(val)


def score_single_event(user_data: dict[str, Any]) -> tuple[float, list[dict[str, Any]]]:
    """Compute a 0.0-10.0 estimated EMQ score and per-parameter checklist for one event."""
    earned = 0.0
    checklist: list[dict[str, Any]] = []
    for spec in EMQ_PARAMETERS:
        present = _param_present(user_data, spec)
        if present:
            earned += spec.weight
        checklist.append(
            {
                "key": spec.key,
                "label": spec.label,
                "priority": spec.priority,
                "present": present,
                "score": 10.0 if present else 0.0,
                "weight": spec.weight,
                "fix_tip": spec.fix_tip,
            }
        )
    overall = round(min(10.0, (earned / TOTAL_WEIGHT) * 10.0), 2)
    return overall, checklist


def score_band(score: float) -> str:
    if score >= 8.0:
        return "Great"
    if score >= 6.0:
        return "Good"
    if score >= 4.0:
        return "Fair"
    return "Needs Attention"


def compute_emq_diagnostics() -> dict[str, Any]:
    """Compute real-time estimated EMQ across all deduplicated events, per parameter & event type."""
    rows = db.fetch_all(
        """
        SELECT event_name, user_data_json, emq_score
        FROM events
        WHERE is_duplicate = FALSE
        """
    )
    total_events = len(rows)

    param_counts: dict[str, int] = {p.key: 0 for p in EMQ_PARAMETERS}
    by_event_acc: dict[str, dict[str, Any]] = {
        ev: {"count": 0, "score_sum": 0.0, "param_counts": {p.key: 0 for p in EMQ_PARAMETERS}}
        for ev in ALLOWED_EVENT_NAMES
    }

    total_score_sum = 0.0
    for row in rows:
        ev_name = row["event_name"]
        try:
            user_data = json.loads(row["user_data_json"] or "{}")
        except json.JSONDecodeError:
            user_data = {}

        ev_score, checklist = score_single_event(user_data)
        total_score_sum += ev_score

        bucket = by_event_acc.setdefault(
            ev_name,
            {"count": 0, "score_sum": 0.0, "param_counts": {p.key: 0 for p in EMQ_PARAMETERS}},
        )
        bucket["count"] += 1
        bucket["score_sum"] += ev_score

        for item in checklist:
            if item["present"]:
                param_counts[item["key"]] += 1
                bucket["param_counts"][item["key"]] += 1

    overall_score = round(total_score_sum / total_events, 2) if total_events > 0 else 0.0

    parameters_report: list[dict[str, Any]] = []
    for spec in EMQ_PARAMETERS:
        present_cnt = param_counts[spec.key]
        coverage = (present_cnt / total_events) if total_events > 0 else 0.0
        param_score = round(coverage * 10.0, 2)
        parameters_report.append(
            {
                "key": spec.key,
                "label": spec.label,
                "priority": spec.priority,
                "weight": spec.weight,
                "present_count": present_cnt,
                "total_events": total_events,
                "coverage_pct": round(coverage * 100.0, 1),
                "score": param_score,
                "band": score_band(param_score),
                "fix_tip": spec.fix_tip,
            }
        )

    event_types_report: list[dict[str, Any]] = []
    for ev_name in ALLOWED_EVENT_NAMES:
        bucket = by_event_acc[ev_name]
        cnt = bucket["count"]
        avg_score = round(bucket["score_sum"] / cnt, 2) if cnt > 0 else 0.0
        missing_high = []
        for spec in EMQ_PARAMETERS:
            if spec.priority in ("High", "Medium-High") and cnt > 0:
                cov = bucket["param_counts"][spec.key] / cnt
                if cov < 0.7:
                    missing_high.append(
                        {
                            "key": spec.key,
                            "coverage_pct": round(cov * 100.0, 1),
                            "fix_tip": spec.fix_tip,
                        }
                    )
        event_types_report.append(
            {
                "event_name": ev_name,
                "event_count": cnt,
                "score": avg_score,
                "band": score_band(avg_score) if cnt > 0 else "No Data",
                "parameter_coverage": {
                    p.key: round((bucket["param_counts"][p.key] / cnt) * 100.0, 1) if cnt > 0 else 0.0
                    for p in EMQ_PARAMETERS
                },
                "top_opportunities": missing_high[:3],
            }
        )

    return {
        "is_estimate": True,
        "disclaimer": EMQ_DISCLAIMER,
        "overall_score": overall_score,
        "overall_band": score_band(overall_score) if total_events > 0 else "No Data",
        "total_events_scored": total_events,
        "parameters": parameters_report,
        "by_event_type": event_types_report,
    }
