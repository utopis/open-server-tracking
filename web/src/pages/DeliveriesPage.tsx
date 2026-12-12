import { useCallback, useEffect, useState } from 'react';
import {
  Check,
  Copy,
  Download,
  PlayCircle,
  RefreshCw,
  RotateCcw,
  Trash2,
  XCircle,
} from 'lucide-react';
import { api } from '../api';
import {
  Drawer,
  EmptyState,
  ErrorBanner,
  LoadingCard,
  StatusPill,
  formatTimeShort,
} from '../components/UiStates';
import type { DeliveriesListResponse, DeliveryRecord } from '../types';

type TabKey = 'all' | 'retrying' | 'dead_letter';

export function DeliveriesPage({ onRefreshGlobal }: { onRefreshGlobal: () => void }) {
  const [tab, setTab] = useState<TabKey>('all');
  const [destination, setDestination] = useState('');
  const [data, setData] = useState<DeliveriesListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionBusy, setActionBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [selected, setSelected] = useState<DeliveryRecord | null>(null);
  const [copied, setCopied] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.deliveries({
        destination: destination || undefined,
        status: tab === 'all' ? undefined : tab,
        limit: 100,
      });
      setData(res);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load deliveries');
    } finally {
      setLoading(false);
    }
  }, [tab, destination]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleRetry = async (id: string) => {
    setActionBusy(id);
    setNotice(null);
    try {
      const updated = await api.retryDelivery(id);
      setNotice(`Retried delivery ${id} -> status: ${updated.status} (attempt ${updated.attempts}).`);
      if (selected?.id === id) setSelected(updated);
      await load();
      onRefreshGlobal();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Retry failed');
    } finally {
      setActionBusy(null);
    }
  };

  const handleDiscard = async (id: string) => {
    setActionBusy(id);
    setNotice(null);
    try {
      const updated = await api.discardDelivery(id);
      setNotice(`Discarded delivery ${id}.`);
      if (selected?.id === id) setSelected(updated);
      await load();
      onRefreshGlobal();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Discard failed');
    } finally {
      setActionBusy(null);
    }
  };

  const handleDelete = async (id: string) => {
    setActionBusy(id);
    try {
      await api.deleteDelivery(id);
      if (selected?.id === id) setSelected(null);
      await load();
      onRefreshGlobal();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Delete failed');
    } finally {
      setActionBusy(null);
    }
  };

  const handleRetryAllDlq = async () => {
    setActionBusy('dlq-all');
    try {
      const res = await api.retryAllDlq();
      setNotice(`Retried ${res.retried} dead-letter queue item(s).`);
      await load();
      onRefreshGlobal();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to retry DLQ');
    } finally {
      setActionBusy(null);
    }
  };

  const handleProcessQueue = async () => {
    setActionBusy('process-queue');
    try {
      const res = await api.processQueue();
      setNotice(`Processed ${res.processed} due retry item(s) (${res.succeeded} succeeded).`);
      await load();
      onRefreshGlobal();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to process retry queue');
    } finally {
      setActionBusy(null);
    }
  };

  const copyPayload = async (obj: unknown) => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(obj, null, 2));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore
    }
  };

  const summary = data?.summary || {};
  const items = data?.items || [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">
            Server-Side Forwarders, Retry Queue &amp; DLQ
          </h1>
          <p className="text-sm text-obsidian-muted mt-1">
            Inspect exact Meta CAPI, TikTok Events API, Google Ads Enhanced Conversions, and Klaviyo payloads.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void handleProcessQueue()}
            disabled={actionBusy === 'process-queue'}
            className="btn-secondary text-xs"
          >
            <PlayCircle className="w-3.5 h-3.5" />
            Run Due Retries
          </button>
          <button
            type="button"
            onClick={() => void handleRetryAllDlq()}
            disabled={actionBusy === 'dlq-all' || (summary.dead_letter || 0) === 0}
            className="btn-primary text-xs"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Retry All DLQ ({summary.dead_letter || 0})
          </button>
          <a href="/api/export/deliveries?format=csv" className="btn-secondary text-xs">
            <Download className="w-3.5 h-3.5" />
            CSV
          </a>
          <button type="button" onClick={() => void load()} className="btn-secondary p-2" aria-label="Refresh deliveries">
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Destination Mode Cards */}
      {data && (
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
          {Object.values(data.destinations).map((dest) => (
            <div key={dest.key} className="card p-3.5 flex items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="text-xs font-semibold text-obsidian-text truncate">{dest.name}</div>
                <div className="text-[11px] text-obsidian-muted truncate">
                  {dest.configured ? 'Live HTTP forwarding active' : 'Dry-run payload preview'}
                </div>
              </div>
              <StatusPill status={dest.mode} />
            </div>
          ))}
        </div>
      )}

      {error && <ErrorBanner message={error} onRetry={() => void load()} />}
      {notice && (
        <div className="card px-4 py-3 border-emerald-500/35 bg-emerald-500/10 text-xs text-emerald-700 dark:text-emerald-300 flex items-center justify-between">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Tabs + Destination Filter */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-lg bg-obsidian-elevated border border-obsidian-border p-1 gap-1">
          {(
            [
              { key: 'all', label: 'All Deliveries', count: Object.values(summary).reduce((a, b) => a + b, 0) },
              { key: 'retrying', label: 'Retry Queue', count: summary.retrying || 0 },
              { key: 'dead_letter', label: 'Dead-Letter Queue', count: summary.dead_letter || 0 },
            ] as Array<{ key: TabKey; label: string; count: number }>
          ).map((t) => (
            <button
              key={t.key}
              type="button"
              onClick={() => setTab(t.key)}
              className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
                tab === t.key
                  ? 'bg-indigo-500 text-white'
                  : 'text-obsidian-muted hover:text-obsidian-text'
              }`}
            >
              {t.label} ({t.count})
            </button>
          ))}
        </div>

        <select
          value={destination}
          onChange={(e) => setDestination(e.target.value)}
          className="input-field text-xs"
          aria-label="Filter deliveries by destination"
        >
          <option value="">All Destinations</option>
          <option value="meta">Meta Conversions API</option>
          <option value="tiktok">TikTok Events API</option>
          <option value="google_ads">Google Ads Enhanced Conversions</option>
          <option value="klaviyo">Klaviyo Server Events</option>
        </select>
      </div>

      {loading && !data ? (
        <LoadingCard label="Loading delivery queue..." />
      ) : items.length === 0 ? (
        <EmptyState
          title={
            tab === 'dead_letter'
              ? 'Dead-letter queue is empty'
              : tab === 'retrying'
                ? 'No deliveries waiting for retry'
                : 'No outbound deliveries recorded'
          }
          description="Deliveries appear here automatically whenever unique events arrive at /api/collect."
        />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs sm:text-sm">
              <thead>
                <tr className="border-b border-obsidian-border bg-obsidian-elevated/60 text-[11px] uppercase tracking-wider text-obsidian-muted">
                  <th className="py-2.5 px-3.5 font-medium">Destination</th>
                  <th className="py-2.5 px-3.5 font-medium">Event</th>
                  <th className="py-2.5 px-3.5 font-medium">Status</th>
                  <th className="py-2.5 px-3.5 font-medium">Attempts</th>
                  <th className="py-2.5 px-3.5 font-medium">Error / Next Retry</th>
                  <th className="py-2.5 px-3.5 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-obsidian-border">
                {items.map((dlv) => (
                  <tr
                    key={dlv.id}
                    onClick={() => setSelected(dlv)}
                    className="hover:bg-obsidian-elevated/70 cursor-pointer transition-colors"
                  >
                    <td className="py-3 px-3.5 whitespace-nowrap">
                      <div className="font-mono font-semibold text-obsidian-text">{dlv.destination}</div>
                      <div className="text-[11px] text-obsidian-muted">{dlv.mode}</div>
                    </td>
                    <td className="py-3 px-3.5 whitespace-nowrap">
                      <div className="font-medium text-obsidian-text">{dlv.event_name}</div>
                      <div className="text-[11px] font-mono text-obsidian-muted">{dlv.event_id}</div>
                    </td>
                    <td className="py-3 px-3.5 whitespace-nowrap">
                      <StatusPill status={dlv.status} />
                    </td>
                    <td className="py-3 px-3.5 font-mono text-xs whitespace-nowrap">
                      {dlv.attempts}/{dlv.max_attempts}
                    </td>
                    <td className="py-3 px-3.5 text-xs text-obsidian-muted max-w-xs truncate">
                      {dlv.error_message || (dlv.next_retry_at ? `Retry at ${formatTimeShort(dlv.next_retry_at)}` : '—')}
                    </td>
                    <td
                      className="py-3 px-3.5 text-right whitespace-nowrap"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <div className="inline-flex items-center gap-1.5">
                        {(dlv.status === 'retrying' || dlv.status === 'dead_letter') && (
                          <>
                            <button
                              type="button"
                              onClick={() => void handleRetry(dlv.id)}
                              disabled={actionBusy === dlv.id}
                              className="btn-secondary py-1 px-2 text-[11px]"
                              title="Retry delivery now"
                            >
                              <RotateCcw className="w-3 h-3" />
                              Retry
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleDiscard(dlv.id)}
                              disabled={actionBusy === dlv.id}
                              className="btn-secondary py-1 px-2 text-[11px] text-rose-600 dark:text-rose-400"
                              title="Discard delivery"
                            >
                              <XCircle className="w-3 h-3" />
                              Discard
                            </button>
                          </>
                        )}
                        <button
                          type="button"
                          onClick={() => setSelected(dlv)}
                          className="btn-secondary py-1 px-2 text-[11px]"
                        >
                          Payload
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Payload Inspector Drawer */}
      <Drawer
        open={Boolean(selected)}
        title={selected ? `${selected.destination.toUpperCase()} Delivery Payload` : ''}
        subtitle={selected ? `${selected.id} · ${selected.event_name} (${selected.event_id})` : undefined}
        onClose={() => setSelected(null)}
      >
        {selected && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <StatusPill status={selected.status} />
                <StatusPill status={selected.mode} />
                <span className="text-xs font-mono text-obsidian-muted">
                  Attempt {selected.attempts}/{selected.max_attempts}
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                {(selected.status === 'retrying' || selected.status === 'dead_letter') && (
                  <>
                    <button
                      type="button"
                      onClick={() => void handleRetry(selected.id)}
                      className="btn-primary py-1.5 px-2.5 text-xs"
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                      Retry Now
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDiscard(selected.id)}
                      className="btn-secondary py-1.5 px-2.5 text-xs"
                    >
                      Discard
                    </button>
                  </>
                )}
                <button
                  type="button"
                  onClick={() => void handleDelete(selected.id)}
                  className="btn-secondary py-1.5 px-2 text-xs text-rose-600 dark:text-rose-400"
                  aria-label="Delete delivery"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            <div className="card p-3 space-y-1 text-xs">
              <div className="text-obsidian-muted">Endpoint</div>
              <div className="font-mono text-obsidian-text break-all">POST {selected.endpoint_url}</div>
              {selected.next_retry_at && (
                <div className="text-amber-600 dark:text-amber-400 pt-1">
                  Next backoff retry: {formatTimeShort(selected.next_retry_at)}
                </div>
              )}
              {selected.error_message && (
                <div className="text-rose-600 dark:text-rose-400 pt-1">{selected.error_message}</div>
              )}
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-obsidian-muted">
                  {selected.mode === 'dry_run'
                    ? 'Exact Payload That Would Be Sent (Dry-Run)'
                    : 'HTTP Request Payload'}
                </h3>
                <button
                  type="button"
                  onClick={() => void copyPayload(selected.request_payload)}
                  className="text-xs text-indigo-500 inline-flex items-center gap-1 hover:underline"
                >
                  {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                  {copied ? 'Copied' : 'Copy JSON'}
                </button>
              </div>
              <pre className="code-block p-3 overflow-x-auto text-obsidian-text">
                {JSON.stringify(selected.request_payload, null, 2)}
              </pre>
            </div>

            {selected.response_body && (
              <div className="space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-obsidian-muted">
                  Response / Dry-Run Output
                </h3>
                <pre className="code-block p-3 overflow-x-auto text-obsidian-muted">
                  {selected.response_body}
                </pre>
              </div>
            )}
          </div>
        )}
      </Drawer>
    </div>
  );
}
