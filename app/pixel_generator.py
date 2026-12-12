"""Shopify Customer Events Custom Web Pixel and /t.js 1st-party snippet generators."""

from __future__ import annotations

import json
from urllib.parse import urlparse


def sanitize_collector_url(url: str) -> str:
    cleaned = (url or "").strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("collector_url must be a valid http:// or https:// URL")
    return cleaned


def generate_shopify_web_pixel(collector_url: str, brand_name: str = "Your Brand") -> str:
    """Generate copy-paste Shopify Customer Events custom pixel code."""
    safe_url = json.dumps(sanitize_collector_url(collector_url))
    safe_brand = brand_name.replace("*/", "").replace("\n", " ").strip() or "Your Brand"

    return f"""/*
 * Open Server Tracking — Shopify Customer Events Custom Web Pixel
 * Brand: {safe_brand}
 * Install: Shopify Admin -> Settings -> Customer events -> Add custom pixel
 */
const COLLECTOR_URL = {safe_url};
const ENDPOINT = COLLECTOR_URL + "/api/collect";

function getParam(urlStr, key) {{
  try {{
    return new URL(urlStr).searchParams.get(key) || undefined;
  }} catch (e) {{
    return undefined;
  }}
}}

async function readCookie(name) {{
  try {{
    if (typeof browser !== "undefined" && browser.cookie && browser.cookie.get) {{
      return (await browser.cookie.get(name)) || undefined;
    }}
  }} catch (e) {{
    // Sandboxed environments may restrict cookie reads
  }}
  return undefined;
}}

async function sendToCollector(eventName, event, extra) {{
  const pageUrl = event?.context?.document?.location?.href || "";
  const fbclid = getParam(pageUrl, "fbclid");
  const gclid = getParam(pageUrl, "gclid");
  const ttclid = getParam(pageUrl, "ttclid");
  const fbp = await readCookie("_fbp");
  const fbc = (await readCookie("_fbc")) || (fbclid ? "fb.1." + Date.now() + "." + fbclid : undefined);
  const customer = init?.data?.customer || {{}};

  const userData = {{
    email: extra?.email || customer.email || undefined,
    phone: extra?.phone || customer.phone || undefined,
    first_name: extra?.first_name || customer.firstName || undefined,
    last_name: extra?.last_name || customer.lastName || undefined,
    city: extra?.city || undefined,
    state: extra?.state || undefined,
    postal_code: extra?.postal_code || undefined,
    country: extra?.country || undefined,
    external_id: customer.id ? String(customer.id) : undefined,
    fbp,
    fbc,
    fbclid,
    gclid,
    ttclid,
  }};

  const payload = {{
    event_id: extra?.event_id || event.id || ("shp_" + Date.now() + "_" + Math.random().toString(36).slice(2, 10)),
    event_name: eventName,
    source: "shopify_pixel",
    visitor_id: event.clientId || undefined,
    event_time: event.timestamp || new Date().toISOString(),
    event_source_url: pageUrl,
    action_source: "website",
    value: extra?.value,
    currency: extra?.currency,
    order_id: extra?.order_id,
    content_ids: extra?.content_ids || [],
    contents: extra?.contents || [],
    user_data: userData,
    custom_data: extra?.custom_data || {{}},
  }};

  try {{
    await fetch(ENDPOINT, {{
      method: "POST",
      headers: {{ "Content-Type": "application/json" }},
      body: JSON.stringify(payload),
      keepalive: true,
      credentials: "include",
    }});
  }} catch (err) {{
    // Fail silently in storefront sandbox
  }}
}}

// 1. PageView
analytics.subscribe("page_viewed", async (event) => {{
  await sendToCollector("PageView", event, {{}});
}});

// 2. ViewContent
analytics.subscribe("product_viewed", async (event) => {{
  const variant = event?.data?.productVariant || {{}};
  const price = variant?.price?.amount ? Number(variant.price.amount) : undefined;
  const currency = variant?.price?.currencyCode || undefined;
  const sku = variant.sku || variant.id || variant?.product?.id;
  await sendToCollector("ViewContent", event, {{
    value: price,
    currency,
    content_ids: sku ? [String(sku)] : [],
    contents: sku ? [{{ id: String(sku), quantity: 1, item_price: price || 0 }}] : [],
    custom_data: {{
      content_name: variant?.product?.title || undefined,
    }},
  }});
}});

// 3. AddToCart
analytics.subscribe("product_added_to_cart", async (event) => {{
  const line = event?.data?.cartLine || {{}};
  const merch = line?.merchandise || {{}};
  const price = merch?.price?.amount ? Number(merch.price.amount) : undefined;
  const currency = merch?.price?.currencyCode || undefined;
  const qty = Number(line?.quantity || 1);
  const sku = merch.sku || merch.id || merch?.product?.id;
  await sendToCollector("AddToCart", event, {{
    value: price !== undefined ? Number((price * qty).toFixed(2)) : undefined,
    currency,
    content_ids: sku ? [String(sku)] : [],
    contents: sku ? [{{ id: String(sku), quantity: qty, item_price: price || 0 }}] : [],
  }});
}});

// 4. InitiateCheckout
analytics.subscribe("checkout_started", async (event) => {{
  const checkout = event?.data?.checkout || {{}};
  const addr = checkout.shippingAddress || checkout.billingAddress || {{}};
  const items = (checkout.lineItems || []).map((li) => ({{
    id: String(li?.variant?.sku || li?.variant?.id || li?.id || ""),
    quantity: Number(li?.quantity || 1),
    item_price: Number(li?.variant?.price?.amount || 0),
  }})).filter((i) => i.id);

  await sendToCollector("InitiateCheckout", event, {{
    value: checkout?.totalPrice?.amount ? Number(checkout.totalPrice.amount) : undefined,
    currency: checkout?.currencyCode || checkout?.totalPrice?.currencyCode || undefined,
    content_ids: items.map((i) => i.id),
    contents: items,
    email: checkout.email || undefined,
    phone: checkout.phone || addr.phone || undefined,
    first_name: addr.firstName || undefined,
    last_name: addr.lastName || undefined,
    city: addr.city || undefined,
    state: addr.provinceCode || addr.province || undefined,
    postal_code: addr.zip || undefined,
    country: addr.countryCode || undefined,
  }});
}});

// 5. Purchase (shared event_id = "order_<id>" for browser + server deduplication)
analytics.subscribe("checkout_completed", async (event) => {{
  const checkout = event?.data?.checkout || {{}};
  const orderId = checkout?.order?.id ? String(checkout.order.id) : undefined;
  const addr = checkout.shippingAddress || checkout.billingAddress || {{}};
  const items = (checkout.lineItems || []).map((li) => ({{
    id: String(li?.variant?.sku || li?.variant?.id || li?.id || ""),
    quantity: Number(li?.quantity || 1),
    item_price: Number(li?.variant?.price?.amount || 0),
  }})).filter((i) => i.id);

  await sendToCollector("Purchase", event, {{
    event_id: orderId ? "order_" + orderId : event.id,
    order_id: orderId,
    value: checkout?.totalPrice?.amount ? Number(checkout.totalPrice.amount) : undefined,
    currency: checkout?.currencyCode || checkout?.totalPrice?.currencyCode || undefined,
    content_ids: items.map((i) => i.id),
    contents: items,
    email: checkout.email || undefined,
    phone: checkout.phone || addr.phone || undefined,
    first_name: addr.firstName || undefined,
    last_name: addr.lastName || undefined,
    city: addr.city || undefined,
    state: addr.provinceCode || addr.province || undefined,
    postal_code: addr.zip || undefined,
    country: addr.countryCode || undefined,
  }});
}});
"""


def generate_tjs_script(collector_url: str) -> str:
    """Generate the tiny first-party browser snippet served at GET /t.js."""
    safe_url = json.dumps(sanitize_collector_url(collector_url))
    return f"""/* Open Server Tracking 1st-party collector snippet (/t.js) */
(function (w, d) {{
  var COLLECTOR = {safe_url};
  var KEY = "ost_vid";
  function getCookie(n) {{
    var m = d.cookie.match(new RegExp("(?:^|; )" + n + "=([^;]*)"));
    return m ? decodeURIComponent(m[1]) : undefined;
  }}
  function getVid() {{
    var v = null;
    try {{ v = w.localStorage.getItem(KEY); }} catch (e) {{}}
    if (!v) v = getCookie("ost_id");
    if (!v) {{
      v = "ost_" + Math.random().toString(36).slice(2) + Date.now().toString(36);
      try {{ w.localStorage.setItem(KEY, v); }} catch (e) {{}}
    }}
    return v;
  }}
  function getParam(k) {{
    try {{ return new URL(w.location.href).searchParams.get(k) || undefined; }} catch (e) {{ return undefined; }}
  }}
  function track(eventName, opts) {{
    opts = opts || {{}};
    var fbclid = getParam("fbclid");
    var fbc = getCookie("_fbc") || (fbclid ? "fb.1." + Date.now() + "." + fbclid : undefined);
    var payload = {{
      event_id: opts.event_id || ("ev_" + Date.now() + "_" + Math.random().toString(36).slice(2, 10)),
      event_name: eventName,
      source: "browser",
      visitor_id: getVid(),
      event_time: new Date().toISOString(),
      event_source_url: w.location.href,
      action_source: "website",
      value: opts.value,
      currency: opts.currency,
      order_id: opts.order_id,
      content_ids: opts.content_ids || [],
      contents: opts.contents || [],
      user_data: Object.assign({{
        fbp: getCookie("_fbp"),
        fbc: fbc,
        fbclid: fbclid,
        gclid: getParam("gclid"),
        ttclid: getParam("ttclid"),
      }}, opts.user_data || {{}}),
      custom_data: opts.custom_data || {{}},
    }};
    return fetch(COLLECTOR + "/api/collect", {{
      method: "POST",
      headers: {{ "Content-Type": "application/json" }},
      body: JSON.stringify(payload),
      keepalive: true,
      credentials: "include",
    }}).catch(function () {{}});
  }}
  w.ost = {{ track: track, visitorId: getVid }};
  if (!w.__ostAutoPageViewSent) {{
    w.__ostAutoPageViewSent = true;
    track("PageView");
  }}
}})(window, document);
"""
