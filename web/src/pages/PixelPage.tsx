import { useCallback, useEffect, useState } from 'react';
import { Check, Code2, Copy, Play, RefreshCw } from 'lucide-react';
import { api } from '../api';
import { ErrorBanner, LoadingCard } from '../components/UiStates';
import type { ShopifyPixelResponse } from '../types';

export function PixelPage({
  defaultCollectorUrl,
  onRefreshGlobal,
}: {
  defaultCollectorUrl: string;
  onRefreshGlobal: () => void;
}) {
  const [collectorUrl, setCollectorUrl] = useState(defaultCollectorUrl || window.location.origin);
  const [data, setData] = useState<ShopifyPixelResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<'shopify' | 'tjs'>('shopify');
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [liveTestResult, setLiveTestResult] = useState<string | null>(null);
  const [testing, setTesting] = useState(false);

  const load = useCallback(async (urlOverride?: string) => {
    setLoading(true);
    try {
      const res = await api.shopifyPixel(urlOverride);
      setData(res);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to generate pixel code');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load(collectorUrl);
  }, [load]); // eslint-disable-line react-hooks/exhaustive-deps

  const copyText = async (id: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      window.setTimeout(() => setCopiedId(null), 1800);
    } catch {
      // ignore clipboard errors
    }
  };

  const handleBrowserCollectTest = async () => {
    setTesting(true);
    setLiveTestResult(null);
    try {
      const res = await api.collectEvent({
        event_name: 'ViewContent',
        source: 'browser',
        event_source_url: window.location.href,
        value: 68.0,
        currency: 'USD',
        content_ids: ['VEL-SERUM-01'],
        contents: [{ id: 'VEL-SERUM-01', quantity: 1, item_price: 68.0 }],
        user_data: {
          country: 'US',
          fbp: `fb.1.${Date.now()}.1234567890`,
        },
      });
      setLiveTestResult(
        `Collector accepted ViewContent (${res.event_id}) · ost_id cookie set (${res.visitor_id}) · Est. EMQ ${res.emq_score.toFixed(1)}/10.`
      );
      onRefreshGlobal();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Live collector test failed');
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">
            Shopify Customer Events Pixel &amp; 1st-Party Snippet
          </h1>
          <p className="text-sm text-obsidian-muted mt-1">
            Copy-paste custom pixel for Shopify Admin → Settings → Customer events, plus /t.js for any storefront.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void handleBrowserCollectTest()}
          disabled={testing}
          className="btn-primary text-xs sm:text-sm"
        >
          <Play className="w-4 h-4" />
          {testing ? 'Testing /api/collect...' : 'Test /api/collect Now'}
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void load(collectorUrl)} />}
      {liveTestResult && (
        <div className="card px-4 py-3 border-emerald-500/35 bg-emerald-500/10 text-xs text-emerald-700 dark:text-emerald-300">
          {liveTestResult}
        </div>
      )}

      {/* Collector Endpoint Bar */}
      <div className="card p-4 flex flex-wrap items-end gap-3">
        <div className="flex-1 min-w-[240px]">
          <label htmlFor="collector-url-input" className="block text-xs font-medium text-obsidian-muted mb-1.5">
            Collector Public URL (baked into generated code)
          </label>
          <input
            id="collector-url-input"
            type="url"
            value={collectorUrl}
            onChange={(e) => setCollectorUrl(e.target.value)}
            placeholder="https://t.yourbrand.com"
            className="input-field w-full font-mono text-xs sm:text-sm"
          />
        </div>
        <button type="button" onClick={() => void load(collectorUrl)} className="btn-secondary text-xs sm:text-sm">
          <RefreshCw className="w-4 h-4" />
          Regenerate Code
        </button>
      </div>

      {/* Mode Tabs */}
      <div className="inline-flex rounded-lg bg-obsidian-elevated border border-obsidian-border p-1 gap-1">
        <button
          type="button"
          onClick={() => setTab('shopify')}
          className={`px-3.5 py-1.5 rounded-md text-xs font-medium transition-colors ${
            tab === 'shopify' ? 'bg-indigo-500 text-white' : 'text-obsidian-muted hover:text-obsidian-text'
          }`}
        >
          Shopify Customer Events Pixel
        </button>
        <button
          type="button"
          onClick={() => setTab('tjs')}
          className={`px-3.5 py-1.5 rounded-md text-xs font-medium transition-colors ${
            tab === 'tjs' ? 'bg-indigo-500 text-white' : 'text-obsidian-muted hover:text-obsidian-text'
          }`}
        >
          Universal 1st-Party Snippet (/t.js)
        </button>
      </div>

      {loading && !data ? (
        <LoadingCard label="Generating Shopify Web Pixel code..." />
      ) : data && tab === 'shopify' ? (
        <div className="space-y-4">
          <div className="card p-4 space-y-2 text-xs text-obsidian-muted">
            <div className="font-semibold text-obsidian-text text-sm flex items-center gap-2">
              <Code2 className="w-4 h-4 text-indigo-500" />
              3-Step Shopify Installation
            </div>
            <ol className="list-decimal list-inside space-y-1 leading-relaxed">
              <li>
                In Shopify Admin, open <span className="font-semibold text-obsidian-text">Settings → Customer events</span> and click <span className="font-semibold text-obsidian-text">Add custom pixel</span>.
              </li>
              <li>
                Name it <span className="font-mono text-obsidian-text">Open Server Tracking</span>, paste the code below into the Code editor, and click <span className="font-semibold text-obsidian-text">Save</span>.
              </li>
              <li>
                Click <span className="font-semibold text-obsidian-text">Connect</span>. Subscribes automatically to{' '}
                <span className="font-mono text-obsidian-text">{data.subscribed_events.join(', ')}</span>.
              </li>
            </ol>
          </div>

          <div className="card overflow-hidden">
            <div className="px-4 py-3 border-b border-obsidian-border bg-obsidian-elevated/60 flex items-center justify-between gap-2">
              <span className="text-xs font-mono text-obsidian-muted">
                shopify-customer-events-pixel.js
              </span>
              <button
                type="button"
                onClick={() => void copyText('shopify-pixel', data.shopify_pixel_code)}
                className="btn-primary py-1.5 px-3 text-xs"
              >
                {copiedId === 'shopify-pixel' ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                {copiedId === 'shopify-pixel' ? 'Copied Pixel Code!' : 'Copy Pixel Code'}
              </button>
            </div>
            <pre className="p-4 overflow-x-auto text-xs font-mono leading-relaxed text-obsidian-text max-h-[540px]">
              {data.shopify_pixel_code}
            </pre>
          </div>
        </div>
      ) : data ? (
        <div className="space-y-4">
          <div className="card p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-obsidian-text">1. Embed Tag (Any Site / Headless)</h2>
                <p className="text-xs text-obsidian-muted">
                  Loads directly from this server at <span className="font-mono">/t.js</span>, auto-fires PageView, captures click IDs, and sets the durable 1st-party cookie.
                </p>
              </div>
              <button
                type="button"
                onClick={() => void copyText('tjs-embed', data.tjs_embed_tag)}
                className="btn-primary py-1.5 px-3 text-xs shrink-0"
              >
                {copiedId === 'tjs-embed' ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                {copiedId === 'tjs-embed' ? 'Copied' : 'Copy Tag'}
              </button>
            </div>
            <pre className="code-block p-3 overflow-x-auto text-obsidian-text">{data.tjs_embed_tag}</pre>
          </div>

          <div className="card p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-obsidian-text">2. Track Custom E-Commerce Events</h2>
                <p className="text-xs text-obsidian-muted">
                  Call <span className="font-mono">window.ost.track()</span> for ViewContent, AddToCart, InitiateCheckout, or Purchase.
                </p>
              </div>
              <button
                type="button"
                onClick={() => void copyText('tjs-example', data.tjs_track_example)}
                className="btn-secondary py-1.5 px-3 text-xs shrink-0"
              >
                {copiedId === 'tjs-example' ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                {copiedId === 'tjs-example' ? 'Copied' : 'Copy Example'}
              </button>
            </div>
            <pre className="code-block p-3 overflow-x-auto text-obsidian-text">{data.tjs_track_example}</pre>
          </div>
        </div>
      ) : null}
    </div>
  );
}
