"""Configuration, validation, and secure .env management for Open Server Tracking."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from dotenv import dotenv_values, load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
ENV_PATH = PROJECT_ROOT / ".env"
ENV_EXAMPLE_PATH = PROJECT_ROOT / ".env.example"

load_dotenv(ENV_PATH, override=False)

ALLOWED_EVENT_NAMES: tuple[str, ...] = (
    "PageView",
    "ViewContent",
    "AddToCart",
    "InitiateCheckout",
    "Purchase",
)

DESTINATIONS: tuple[str, ...] = (
    "meta",
    "tiktok",
    "google_ads",
    "klaviyo",
)

MANAGED_ENV_KEYS: list[dict[str, Any]] = [
    {
        "key": "BRAND_NAME",
        "group": "general",
        "label": "Brand Name",
        "secret": False,
        "default": "Velora Goods",
        "placeholder": "Your Store Brand",
        "help": "Displayed in dashboard headers and generated pixel comments.",
    },
    {
        "key": "COLLECTOR_PUBLIC_URL",
        "group": "general",
        "label": "Public Collector URL",
        "secret": False,
        "default": "http://localhost:8109",
        "placeholder": "https://t.yourbrand.com",
        "help": "Public HTTPS origin of this server used in Shopify Web Pixel & /t.js snippets.",
    },
    {
        "key": "COOKIE_DOMAIN",
        "group": "general",
        "label": "First-Party Cookie Domain",
        "secret": False,
        "default": "",
        "placeholder": ".yourbrand.com (leave blank for current host)",
        "help": "Optional Domain attribute for the HttpOnly ost_id cookie.",
    },
    {
        "key": "COOKIE_MAX_AGE_DAYS",
        "group": "general",
        "label": "Cookie Max-Age (Days)",
        "secret": False,
        "default": "400",
        "placeholder": "400",
        "help": "Lifetime of the HttpOnly ost_id first-party cookie (1 to 400 days).",
    },
    {
        "key": "CONSENT_DEFAULT_GRANTED",
        "group": "general",
        "label": "Default Consent Granted",
        "secret": False,
        "default": "true",
        "placeholder": "true or false",
        "help": "Whether events without an explicit consent payload are forwarded by default.",
    },
    {
        "key": "META_DATASET_ID",
        "group": "meta",
        "label": "Meta Dataset / Pixel ID",
        "secret": False,
        "default": "",
        "placeholder": "123456789012345",
        "help": "Meta Events Manager -> Data Sources -> Settings -> Dataset ID.",
    },
    {
        "key": "META_ACCESS_TOKEN",
        "group": "meta",
        "label": "Meta Conversions API Access Token",
        "secret": True,
        "default": "",
        "placeholder": "EAAG...",
        "help": "Events Manager -> Settings -> Conversions API -> Generate access token.",
    },
    {
        "key": "META_TEST_EVENT_CODE",
        "group": "meta",
        "label": "Meta Test Event Code (Optional)",
        "secret": False,
        "default": "",
        "placeholder": "TEST12345",
        "help": "Paste from Events Manager -> Test Events to verify payloads without polluting live data.",
    },
    {
        "key": "META_API_VERSION",
        "group": "meta",
        "label": "Meta Graph API Version",
        "secret": False,
        "default": "v21.0",
        "placeholder": "v21.0",
        "help": "Meta Graph API version (e.g. v21.0).",
    },
    {
        "key": "TIKTOK_PIXEL_CODE",
        "group": "tiktok",
        "label": "TikTok Pixel Code / Event Source ID",
        "secret": False,
        "default": "",
        "placeholder": "C1234567890ABCDEF",
        "help": "TikTok Ads Manager -> Assets -> Events -> Web Events -> Pixel ID.",
    },
    {
        "key": "TIKTOK_ACCESS_TOKEN",
        "group": "tiktok",
        "label": "TikTok Events API Access Token",
        "secret": True,
        "default": "",
        "placeholder": "tt_access_token...",
        "help": "TikTok Events Manager -> Settings -> Generate Access Token.",
    },
    {
        "key": "TIKTOK_TEST_EVENT_CODE",
        "group": "tiktok",
        "label": "TikTok Test Event Code (Optional)",
        "secret": False,
        "default": "",
        "placeholder": "TEST98765",
        "help": "Optional test event code from TikTok Events Manager -> Test Events.",
    },
    {
        "key": "GOOGLE_ADS_CUSTOMER_ID",
        "group": "google_ads",
        "label": "Google Ads Customer ID",
        "secret": False,
        "default": "",
        "placeholder": "123-456-7890",
        "help": "10-digit Google Ads account ID (hyphens optional).",
    },
    {
        "key": "GOOGLE_ADS_CONVERSION_ACTION_ID",
        "group": "google_ads",
        "label": "Google Ads Conversion Action ID",
        "secret": False,
        "default": "",
        "placeholder": "987654321",
        "help": "Numeric Conversion Action ID for Purchase / Enhanced Conversions.",
    },
    {
        "key": "GOOGLE_ADS_DEVELOPER_TOKEN",
        "group": "google_ads",
        "label": "Google Ads Developer Token",
        "secret": True,
        "default": "",
        "placeholder": "dev-token...",
        "help": "Google Ads -> Tools & Settings -> API Center.",
    },
    {
        "key": "GOOGLE_ADS_ACCESS_TOKEN",
        "group": "google_ads",
        "label": "Google Ads OAuth Access Token",
        "secret": True,
        "default": "",
        "placeholder": "ya29...",
        "help": "OAuth2 Bearer token with https://www.googleapis.com/auth/adwords scope.",
    },
    {
        "key": "KLAVIYO_PRIVATE_API_KEY",
        "group": "klaviyo",
        "label": "Klaviyo Private API Key",
        "secret": True,
        "default": "",
        "placeholder": "pk_...",
        "help": "Klaviyo -> Settings -> API Keys -> Private API Key with Events: Write scope.",
    },
    {
        "key": "KLAVIYO_API_REVISION",
        "group": "klaviyo",
        "label": "Klaviyo API Revision",
        "secret": False,
        "default": "2024-10-15",
        "placeholder": "2024-10-15",
        "help": "Klaviyo API revision header date (YYYY-MM-DD).",
    },
]

MANAGED_KEY_MAP: dict[str, dict[str, Any]] = {item["key"]: item for item in MANAGED_ENV_KEYS}

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
_META_VER_RE = re.compile(r"^v\d{2}\.\d$")
_DATE_REV_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_COOKIE_DOMAIN_RE = re.compile(r"^\.?[a-zA-Z0-9.-]{1,253}$")


def get_env_path() -> Path:
    override = os.environ.get("OST_ENV_PATH")
    if override:
        return Path(override)
    return ENV_PATH


def get_duckdb_path() -> Path:
    raw = os.environ.get("DUCKDB_PATH", "").strip()
    if not raw:
        env_vals = _read_env_file()
        raw = (env_vals.get("DUCKDB_PATH") or "").strip()
    if not raw:
        raw = str(DATA_DIR / "tracking.duckdb")
    p = Path(raw)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    return p


def _read_env_file() -> dict[str, str]:
    path = get_env_path()
    if not path.exists():
        return {}
    raw = dotenv_values(path)
    return {k: (v or "") for k, v in raw.items() if k}


def get_setting(key: str, default: str = "") -> str:
    env_vals = _read_env_file()
    if key in env_vals:
        return env_vals[key].strip()
    val = os.environ.get(key)
    if val is not None:
        return val.strip()
    meta = MANAGED_KEY_MAP.get(key)
    if meta and meta.get("default") is not None:
        return str(meta["default"])
    return default


def mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 6:
        return "••••"
    return f"••••{value[-4:]}"


def validate_setting_value(key: str, value: str) -> str:
    if key not in MANAGED_KEY_MAP:
        raise ValueError(f"Unsupported configuration key: {key}")
    if not isinstance(value, str):
        raise ValueError(f"Value for {key} must be a string")
    if "\n" in value or "\r" in value or "\x00" in value or _CONTROL_CHAR_RE.search(value):
        raise ValueError(f"Invalid control characters or newline in {key}")
    cleaned = value.strip()
    if len(cleaned) > 1024:
        raise ValueError(f"Value for {key} exceeds maximum length (1024)")

    if key == "BRAND_NAME":
        if not cleaned:
            raise ValueError("BRAND_NAME cannot be empty")
    elif key == "COLLECTOR_PUBLIC_URL":
        if not cleaned:
            raise ValueError("COLLECTOR_PUBLIC_URL cannot be empty")
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("COLLECTOR_PUBLIC_URL must be a valid http:// or https:// URL")
        cleaned = cleaned.rstrip("/")
    elif key == "COOKIE_DOMAIN" and cleaned:
        if ".." in cleaned or not _COOKIE_DOMAIN_RE.match(cleaned):
            raise ValueError("COOKIE_DOMAIN must be a valid hostname (e.g. .yourbrand.com)")
    elif key == "COOKIE_MAX_AGE_DAYS":
        try:
            days = int(cleaned)
        except ValueError as exc:
            raise ValueError("COOKIE_MAX_AGE_DAYS must be an integer") from exc
        if days < 1 or days > 400:
            raise ValueError("COOKIE_MAX_AGE_DAYS must be between 1 and 400")
        cleaned = str(days)
    elif key == "CONSENT_DEFAULT_GRANTED":
        low = cleaned.lower()
        if low not in ("true", "false"):
            raise ValueError("CONSENT_DEFAULT_GRANTED must be 'true' or 'false'")
        cleaned = low
    elif key == "META_API_VERSION" and cleaned:
        if not _META_VER_RE.match(cleaned):
            raise ValueError("META_API_VERSION must look like v21.0")
    elif key == "KLAVIYO_API_REVISION" and cleaned:
        if not _DATE_REV_RE.match(cleaned):
            raise ValueError("KLAVIYO_API_REVISION must be YYYY-MM-DD (e.g. 2024-10-15)")
    elif key == "GOOGLE_ADS_CUSTOMER_ID" and cleaned:
        digits = cleaned.replace("-", "")
        if not digits.isdigit() or len(digits) != 10:
            raise ValueError("GOOGLE_ADS_CUSTOMER_ID must be a 10-digit ID (e.g. 123-456-7890)")
    elif key == "GOOGLE_ADS_CONVERSION_ACTION_ID" and cleaned:
        if not cleaned.isdigit():
            raise ValueError("GOOGLE_ADS_CONVERSION_ACTION_ID must be numeric")
    return cleaned


def _format_env_line(key: str, value: str) -> str:
    # Safe serialization: reject any stray newline defensively
    if "\n" in value or "\r" in value or "\x00" in value:
        raise ValueError(f"Refusing to write unsafe value for {key}")
    if any(ch in value for ch in (" ", "#", "'", '"', "$", "`", ";")):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'{key}="{escaped}"'
    return f"{key}={value}"


def update_env_settings(updates: dict[str, Any]) -> dict[str, Any]:
    """Validate and atomically update managed keys in .env, never echoing secrets."""
    if not isinstance(updates, dict) or not updates:
        raise ValueError("Settings payload must be a non-empty object")

    unknown = [k for k in updates if k not in MANAGED_KEY_MAP]
    if unknown:
        raise ValueError(f"Unknown setting key(s): {', '.join(sorted(unknown))}")

    current = _read_env_file()
    validated: dict[str, str] = {}

    for key, raw_val in updates.items():
        if raw_val is None:
            continue
        meta = MANAGED_KEY_MAP[key]
        if not isinstance(raw_val, str):
            raise ValueError(f"Setting {key} must be a string")
        # If UI submits masked placeholder unchanged for a secret, skip overwriting
        if meta["secret"] and raw_val.startswith("••••"):
            continue
        validated[key] = validate_setting_value(key, raw_val)

    env_path = get_env_path()
    existing_lines: list[str] = []
    if env_path.exists():
        existing_lines = env_path.read_text(encoding="utf-8").splitlines()
    elif ENV_EXAMPLE_PATH.exists():
        existing_lines = ENV_EXAMPLE_PATH.read_text(encoding="utf-8").splitlines()

    remaining = dict(validated)
    new_lines: list[str] = []
    key_pattern = re.compile(r"^([A-Z0-9_]+)\s*=")

    for line in existing_lines:
        m = key_pattern.match(line.strip())
        if m and m.group(1) in remaining:
            k = m.group(1)
            new_lines.append(_format_env_line(k, remaining.pop(k)))
        else:
            new_lines.append(line)

    for k, v in remaining.items():
        new_lines.append(_format_env_line(k, v))

    env_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = env_path.with_suffix(".env.tmp")
    tmp_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    tmp_path.replace(env_path)

    # Sync process environment for updated keys
    for k, v in validated.items():
        os.environ[k] = v
        current[k] = v

    return get_masked_settings()


def destination_status() -> dict[str, dict[str, Any]]:
    meta_live = bool(get_setting("META_DATASET_ID") and get_setting("META_ACCESS_TOKEN"))
    tiktok_live = bool(get_setting("TIKTOK_PIXEL_CODE") and get_setting("TIKTOK_ACCESS_TOKEN"))
    google_live = bool(
        get_setting("GOOGLE_ADS_CUSTOMER_ID")
        and get_setting("GOOGLE_ADS_CONVERSION_ACTION_ID")
        and get_setting("GOOGLE_ADS_DEVELOPER_TOKEN")
        and get_setting("GOOGLE_ADS_ACCESS_TOKEN")
    )
    klaviyo_live = bool(get_setting("KLAVIYO_PRIVATE_API_KEY"))

    return {
        "meta": {
            "key": "meta",
            "name": "Meta Conversions API",
            "mode": "live" if meta_live else "dry_run",
            "configured": meta_live,
            "missing": [
                k
                for k in ("META_DATASET_ID", "META_ACCESS_TOKEN")
                if not get_setting(k)
            ],
        },
        "tiktok": {
            "key": "tiktok",
            "name": "TikTok Events API",
            "mode": "live" if tiktok_live else "dry_run",
            "configured": tiktok_live,
            "missing": [
                k
                for k in ("TIKTOK_PIXEL_CODE", "TIKTOK_ACCESS_TOKEN")
                if not get_setting(k)
            ],
        },
        "google_ads": {
            "key": "google_ads",
            "name": "Google Ads Enhanced Conversions",
            "mode": "live" if google_live else "dry_run",
            "configured": google_live,
            "missing": [
                k
                for k in (
                    "GOOGLE_ADS_CUSTOMER_ID",
                    "GOOGLE_ADS_CONVERSION_ACTION_ID",
                    "GOOGLE_ADS_DEVELOPER_TOKEN",
                    "GOOGLE_ADS_ACCESS_TOKEN",
                )
                if not get_setting(k)
            ],
        },
        "klaviyo": {
            "key": "klaviyo",
            "name": "Klaviyo Server Events",
            "mode": "live" if klaviyo_live else "dry_run",
            "configured": klaviyo_live,
            "missing": [k for k in ("KLAVIYO_PRIVATE_API_KEY",) if not get_setting(k)],
        },
    }


def is_demo_mode() -> bool:
    """True whenever zero live destination API keys are configured."""
    statuses = destination_status()
    return not any(item["configured"] for item in statuses.values())


def get_masked_settings() -> dict[str, Any]:
    fields: list[dict[str, Any]] = []
    for meta in MANAGED_ENV_KEYS:
        key = meta["key"]
        raw = get_setting(key, str(meta.get("default", "")))
        is_secret = bool(meta["secret"])
        fields.append(
            {
                "key": key,
                "group": meta["group"],
                "label": meta["label"],
                "secret": is_secret,
                "configured": bool(raw),
                "value": "" if is_secret else raw,
                "masked": mask_secret(raw) if is_secret else None,
                "placeholder": meta["placeholder"],
                "help": meta["help"],
            }
        )
    return {
        "is_demo_mode": is_demo_mode(),
        "destinations": destination_status(),
        "fields": fields,
    }
