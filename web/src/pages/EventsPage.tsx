import { useCallback, useEffect, useState } from 'react';
import {
  Check,
  Copy,
  Download,
  Pause,
  Play,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { api } from '../api';
import {
  Drawer,
  EmptyState,
  EmqPill,
  ErrorBanner,
  LoadingCard,
  StatusPill,
  formatTimeShort,
} from '../components/UiStates';
import type { EventRecord } from '../types';

const EVENT_NAMES = ['PageView', 'ViewContent', 'AddToCart', 'InitiateCheckout', 'Purchase'];
const DESTINATIONS = ['meta', 'tiktok', 'google_ads', 'klaviyo'];
const STATUSES = ['delivered', 'dry_run', 'retrying', 'dead_letter', 'discarded', 'skipped'];

export function EventsPage({ onRefreshGlobal }: { onRefreshGlobal: () => void }) {
  const [events, setEvents] = useState<EventRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [eventName, setEventName] = useState('');
  const [destination, setDestination] = useState('');
  const [status, setStatus] = useState('');
  const [search, setSearch] = useState('');
  const [includeDuplicates, setIncludeDuplicates] = useState(true);
  const [autoRefresh, setAutoRefresh] = useState(true);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<EventRecord | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const res = await api.events({
        event_name: eventName || undefined,
        destination: destination || undefined,
        status: status || undefined,
        search: search.trim() || undefined,
        include_duplicates: includeDuplicates,
        limit: 80,
      });
      setEvents(res.items);
      setTotal(res.total);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load events');
    } finally {
      if (!silent) setLoading(false);
    }
  }, [eventName, destination, status, search, includeDuplicates]);

  useEffect(() => {
    void load(false);
  }, [load]);

  useEffect(() => {
    if (!autoRefresh) return;
    const timer = window.setInterval(() => {
      void load(true);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [autoRefresh, load]);

  const openDetail = async (id: string) => {
    setSelectedId(id);
    setDetailLoading(true);
    try {
      const d = await api.eventDetail(id);
      setDetail(d);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load event detail');
    } finally {
      setDetailLoading(false);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await api.deleteEvent(id);
      setSelectedId(null);
      setDetail(null);
      await load(false);
      onRefreshGlobal();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to delete event');
    }
  };

  const handleQuickTest = async () => {
    setSending(true);
    try {
      await api.sendTestEvent({ event_name: 'Purchase', simulate_duplicate: true, value: 94.0 });
      await load(false);
      onRefreshGlobal();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to send test event');
    } finally {
      setSending(false);
    }
  };

  const copyJson = async (key: string, obj: unknown) => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(obj, null, 2));
      setCopiedKey(key);
      window.setTimeout(() => setCopiedKey(null), 1800);
    } catch {
      // clipboard unavailable
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">
            Live Event Inspector
          </h1>
          <p className="text-sm text-obsidian-muted mt-1">
            Inspect incoming events, deduplication status, SHA-256 user data, and exact destination payloads.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setAutoRefresh((v) => !v)}
            className="btn-secondary text-xs"
          >
            {autoRefresh ? <Pause className="w-3.5 h-3.5 text-emerald-500" /> : <Play className="w-3.5 h-3.5" />}
            {autoRefresh ? 'Live (5s)' : 'Paused'}
          </button>
          <button
            type="button"
            onClick={() => void handleQuickTest()}
            disabled={sending}
            className="btn-primary text-xs"
          >
            <Sparkles className="w-3.5 h-3.5" />
            {sending ? 'Sending...' : 'Send Test Event'}
          </button>
          <a href="/api/export/events?format=csv" className="btn-secondary text-xs">
            <Download className="w-3.5 h-3.5" />
            CSV
          </a>
          <a href="/api/export/events?format=json" className="btn-secondary text-xs">
            <Download className="w-3.5 h-3.5" />
            JSON
          </a>
          <button type="button" onClick={() => void load(false)} className="btn-secondary p-2" aria-label="Refresh events">
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="card p-3.5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5">
        <div className="relative lg:col-span-2">
          <Search className="w-4 h-4 text-obsidian-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search event_id, person_id, order_id, URL..."
            className="input-field w-full pl-9 text-xs sm:text-sm"
          />
        </div>
        <select
          value={eventName}
          onChange={(e) => setEventName(e.target.value)}
          className="input-field text-xs sm:text-sm"
          aria-label="Filter by event type"
        >
          <option value="">All Event Types</option>
          {EVENT_NAMES.map((ev) => (
            <option key={ev} value={ev}>
              {ev}
            </option>
          ))}
        </select>
        <select
          value={destination}
          onChange={(e) => setDestination(e.target.value)}
          className="input-field text-xs sm:text-sm"
          aria-label="Filter by destination"
        >
          <option value="">All Destinations</option>
          {DESTINATIONS.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </select>
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="input-field text-xs sm:text-sm"
          aria-label="Filter by delivery status"
        >
          <option value="">All Statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-obsidian-muted">
        <span>Showing {events.length} of {total} matching events</span>
        <label className="inline-flex items-center gap-2 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={includeDuplicates}
            onChange={(e) => setIncludeDuplicates(e.target.checked)}
            className="rounded border-obsidian-border accent-indigo-500"
          />
          Show deduplicated browser/server copies
        </label>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void load(false)} />}

      {loading && events.length === 0 ? (
        <LoadingCard label="Loading live event stream..." />
      ) : events.length === 0 ? (
        <EmptyState
          title="No events match your filters"
          description="Try clearing filters or click Send Test Event to push a sample Purchase through the collector."
          action={
            <button
              type="button"
              onClick={() => {
                setEventName('');
                setDestination('');
                setStatus('');
                setSearch('');
              }}
              className="btn-secondary text-xs"
            >
              Reset Filters
            </button>
          }
        />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs sm:text-sm">
              <thead>
                <tr className="border-b border-obsidian-border bg-obsidian-elevated/60 text-[11px] uppercase tracking-wider text-obsidian-muted">
                  <th className="py-2.5 px-3.5 font-medium">Event</th>
                  <th className="py-2.5 px-3.5 font-medium">Event ID</th>
                  <th className="py-2.5 px-3.5 font-medium">Person</th>
                  <th className="py-2.5 px-3.5 font-medium">Value</th>
                  <th className="py-2.5 px-3.5 font-medium">Est. EMQ</th>
                  <th className="py-2.5 px-3.5 font-medium">Destinations</th>
                  <th className="py-2.5 px-3.5 font-medium text-right">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-obsidian-border">
                {events.map((ev) => (
                  <tr
                    key={ev.id}
                    onClick={() => void openDetail(ev.id)}
                    className="hover:bg-obsidian-elevated/70 cursor-pointer transition-colors"
                  >
                    <td className="py-3 px-3.5 whitespace-nowrap">
                      <div className="flex items-center gap-1.5">
                        <span className="font-semibold text-obsidian-text">{ev.event_name}</span>
                        {ev.is_duplicate && (
                          <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-amber-500/15 text-amber-600 dark:text-amber-400 border border-amber-500/30">
                            DEDUPED
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-obsidian-muted font-mono">{ev.source}</div>
                    </td>
                    <td className="py-3 px-3.5 font-mono text-xs text-obsidian-text max-w-[160px] truncate">
                      {ev.event_id}
                    </td>
                    <td className="py-3 px-3.5 font-mono text-xs text-indigo-600 dark:text-indigo-400 whitespace-nowrap">
                      {ev.person_id}
                    </td>
                    <td className="py-3 px-3.5 font-mono text-xs text-obsidian-text whitespace-nowrap">
                      {ev.value !== null ? `${ev.currency || 'USD'} ${ev.value.toFixed(2)}` : '—'}
                    </td>
                    <td className="py-3 px-3.5 whitespace-nowrap">
                      <EmqPill score={ev.emq_score} />
                    </td>
                    <td className="py-3 px-3.5">
                      {ev.is_duplicate ? (
                        <span className="text-[11px] text-obsidian-muted">Suppressed (duplicate)</span>
                      ) : (
                        <div className="flex flex-wrap gap-1">
                          {ev.deliveries.map((d) => (
                            <span
                              key={d.id}
                              className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-mono bg-obsidian-elevated border border-obsidian-border"
                              title={`${d.destination}: ${d.status}`}
                            >
                              <span>{d.destination}</span>
                              <span
                                className={`w-1.5 h-1.5 rounded-full ${
                                  d.status === 'delivered'
                                    ? 'bg-emerald-500'
                                    : d.status === 'dry_run'
                                      ? 'bg-indigo-500'
                                      : d.status === 'retrying'
                                        ? 'bg-amber-500'
                                        : d.status === 'dead_letter'
                                          ? 'bg-rose-500'
                                          : 'bg-zinc-500'
                                }`}
                              />
                            </span>
                          ))}
                        </div>
                      )}
                    </td>
                    <td className="py-3 px-3.5 text-right text-xs text-obsidian-muted whitespace-nowrap">
                      {formatTimeShort(ev.event_time)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Event Payload Drawer */}
      <Drawer
        open={Boolean(selectedId)}
        title={detail ? `${detail.event_name} Payload Inspector` : 'Loading Event...'}
        subtitle={detail ? `${detail.event_id} · ${detail.person_id}` : selectedId || undefined}
        onClose={() => {
          setSelectedId(null);
          setDetail(null);
        }}
      >
        {detailLoading || !detail ? (
          <LoadingCard label="Loading event payload & deliveries..." />
        ) : (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <EmqPill score={detail.emq_score} />
                <span className="text-xs font-mono px-2 py-0.5 rounded bg-obsidian-elevated border border-obsidian-border">
                  source: {detail.source}
                </span>
                {detail.is_duplicate && (
                  <span className="text-xs font-semibold px-2 py-0.5 rounded bg-amber-500/15 text-amber-500 border border-amber-500/30">
                    Duplicate Suppressed
                  </span>
                )}
              </div>
              <button
                type="button"
                onClick={() => void handleDelete(detail.id)}
                className="btn-secondary text-xs text-rose-600 dark:text-rose-400 border-rose-500/30"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Delete Event
              </button>
            </div>

            {/* EMQ Checklist */}
            {detail.emq_checklist && (
              <div className="space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-obsidian-muted">
                  Event Match Quality Parameters (Estimate)
                </h3>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-1.5">
                  {detail.emq_checklist.map((item) => (
                    <div
                      key={item.key}
                      className={`px-2.5 py-1.5 rounded-md border text-xs flex items-center justify-between ${
                        item.present
                          ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-700 dark:text-emerald-300'
                          : 'bg-obsidian-elevated border-obsidian-border text-obsidian-muted'
                      }`}
                    >
                      <span className="font-mono">{item.key}</span>
                      <span>{item.present ? '✓' : '—'}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Enriched User Data */}
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-obsidian-muted">
                  Stitched &amp; SHA-256 Normalized User Data
                </h3>
                <button
                  type="button"
                  onClick={() => void copyJson('user_data', detail.user_data)}
                  className="text-xs text-indigo-500 inline-flex items-center gap-1 hover:underline"
                >
                  {copiedKey === 'user_data' ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                  {copiedKey === 'user_data' ? 'Copied' : 'Copy JSON'}
                </button>
              </div>
              <pre className="code-block p-3 overflow-x-auto text-obsidian-text">
                {JSON.stringify(detail.user_data, null, 2)}
              </pre>
            </div>

            {/* Destination Payloads */}
            <div className="space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-obsidian-muted">
                Outbound Forwarder Payloads ({detail.deliveries.length})
              </h3>
              {detail.deliveries.length === 0 ? (
                <div className="text-xs text-obsidian-muted bg-obsidian-elevated rounded-lg p-3 border border-obsidian-border">
                  No outbound deliveries recorded (event was deduplicated or blocked by consent).
                </div>
              ) : (
                detail.deliveries.map((dlv) => (
                  <div key={dlv.id} className="card p-3.5 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-semibold uppercase tracking-wide text-obsidian-text">
                          {dlv.destination}
                        </span>
                        <StatusPill status={dlv.status} />
                      </div>
                      <button
                        type="button"
                        onClick={() => void copyJson(dlv.id, dlv.request_payload)}
                        className="text-xs text-indigo-500 inline-flex items-center gap-1 hover:underline"
                      >
                        {copiedKey === dlv.id ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                        {copiedKey === dlv.id ? 'Copied' : 'Copy Payload'}
                      </button>
                    </div>
                    <div className="text-[11px] font-mono text-obsidian-muted break-all">
                      POST {dlv.endpoint_url}
                    </div>
                    {dlv.error_message && (
                      <div className="text-xs text-amber-600 dark:text-amber-400">{dlv.error_message}</div>
                    )}
                    <pre className="code-block p-2.5 overflow-x-auto max-h-60 text-obsidian-text">
                      {JSON.stringify(dlv.request_payload, null, 2)}
                    </pre>
                  </div>
                ))
              )}
            </div>
          </div>
        )}
      </Drawer>
    </div>
  );
}
