import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  CheckCircle2,
  CopyCheck,
  Download,
  Fingerprint,
  Gauge,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api';
import type { RoutePath } from '../components/Sidebar';
import { EmptyState, ErrorBanner, LoadingCard, StatusPill } from '../components/UiStates';
import type { DashboardResponse } from '../types';

export function OverviewPage({
  onNavigate,
  onRefreshGlobal,
}: {
  onNavigate: (r: RoutePath) => void;
  onRefreshGlobal: () => void;
}) {
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sendingTest, setSendingTest] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.dashboard();
      setData(res);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load dashboard');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleSendTestPair = async () => {
    setSendingTest(true);
    setNotice(null);
    try {
      const res = await api.sendTestEvent({
        event_name: 'Purchase',
        simulate_duplicate: true,
        value: 128.0,
      });
      setNotice(
        `Sent Purchase (${res.primary.event_id}) + server duplicate copy — counted once (Est. EMQ ${res.primary.emq_score.toFixed(1)}/10).`
      );
      await load();
      onRefreshGlobal();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to send test event');
    } finally {
      setSendingTest(false);
    }
  };

  if (loading && !data) return <LoadingCard label="Loading tracking overview..." />;
  if (error && !data) return <ErrorBanner message={error} onRetry={() => void load()} />;
  if (!data) {
    return (
      <EmptyState
        title="No tracking data yet"
        description="Install the Shopify Customer Events pixel or send a test event to populate your dashboard."
      />
    );
  }

  const { kpis } = data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">
            Server-Side Tracking Overview
          </h1>
          <p className="text-sm text-obsidian-muted mt-1">
            First-party event collection, deterministic identity stitching, deduplication, and CAPI delivery health.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void handleSendTestPair()}
            disabled={sendingTest}
            className="btn-primary text-xs sm:text-sm"
          >
            <Sparkles className="w-4 h-4" />
            {sendingTest ? 'Sending...' : 'Send Test Purchase + Dedup'}
          </button>
          <a href="/api/export/events?format=csv" className="btn-secondary text-xs sm:text-sm">
            <Download className="w-4 h-4" />
            Export CSV
          </a>
          <button type="button" onClick={() => void load()} className="btn-secondary p-2" aria-label="Refresh">
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void load()} />}
      {notice && (
        <div className="card px-4 py-3 border-emerald-500/35 bg-emerald-500/10 text-xs text-emerald-700 dark:text-emerald-300 flex items-center justify-between gap-2">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        <div className="card p-4">
          <div className="flex items-center justify-between text-xs text-obsidian-muted">
            <span>Events Today (Unique)</span>
            <Activity className="w-4 h-4 text-indigo-500" />
          </div>
          <div className="mt-2 text-2xl font-semibold font-mono text-obsidian-text">
            {kpis.events_today.toLocaleString()}
          </div>
          <div className="mt-1 text-xs text-obsidian-muted">
            {kpis.unique_events.toLocaleString()} total unique · {kpis.purchases} purchases
          </div>
        </div>

        <div className="card p-4">
          <div className="flex items-center justify-between text-xs text-obsidian-muted">
            <span>Identity Match Rate</span>
            <Fingerprint className="w-4 h-4 text-indigo-500" />
          </div>
          <div className="mt-2 text-2xl font-semibold font-mono text-obsidian-text">
            {kpis.match_rate_pct.toFixed(1)}%
          </div>
          <div className="mt-1 text-xs text-obsidian-muted">
            {kpis.identified_profiles}/{kpis.total_profiles} profiles identified
          </div>
        </div>

        {/* Dedup Stats Card */}
        <div className="card p-4">
          <div className="flex items-center justify-between text-xs text-obsidian-muted">
            <span>Event Deduplication</span>
            <CopyCheck className="w-4 h-4 text-indigo-500" />
          </div>
          <div className="mt-2 text-2xl font-semibold font-mono text-obsidian-text">
            {kpis.dedup_rate_pct.toFixed(1)}%
          </div>
          <div className="mt-1 text-xs text-obsidian-muted">
            {kpis.duplicate_events} browser+server copies suppressed
          </div>
        </div>

        <button
          type="button"
          onClick={() => onNavigate('/emq')}
          className="card p-4 text-left hover:border-indigo-500/40 transition-colors"
        >
          <div className="flex items-center justify-between text-xs text-obsidian-muted">
            <span>Est. EMQ Score</span>
            <Gauge className="w-4 h-4 text-indigo-500" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-semibold font-mono text-obsidian-text">
              {kpis.overall_emq_estimate.toFixed(1)}
            </span>
            <span className="text-xs text-obsidian-muted">/ 10 · {kpis.overall_emq_band}</span>
          </div>
          <div className="mt-1 text-[11px] text-obsidian-muted">
            Estimate (not Meta&apos;s official score)
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigate('/deliveries')}
          className="card p-4 text-left hover:border-indigo-500/40 transition-colors"
        >
          <div className="flex items-center justify-between text-xs text-obsidian-muted">
            <span>Delivery Success</span>
            <CheckCircle2 className="w-4 h-4 text-indigo-500" />
          </div>
          <div className="mt-2 text-2xl font-semibold font-mono text-obsidian-text">
            {kpis.delivery_success_rate_pct.toFixed(1)}%
          </div>
          <div className="mt-1 text-xs text-obsidian-muted">
            Across 4 server-side destinations
          </div>
        </button>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className="card p-5 xl:col-span-2 min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
            <div>
              <h2 className="text-sm font-semibold text-obsidian-text">
                24-Hour Event Volume &amp; Deduplication
              </h2>
              <p className="text-xs text-obsidian-muted">
                Unique canonical events vs. deduplicated browser/server copies suppressed by event_id
              </p>
            </div>
            <div className="flex items-center gap-4 text-xs text-obsidian-muted">
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-sm bg-indigo-500" /> Unique
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-sm bg-amber-500" /> Suppressed Duplicates
              </span>
            </div>
          </div>
          <div className="h-64 w-full min-w-0">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.timeline} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                <XAxis
                  dataKey="hour"
                  stroke="var(--chart-axis)"
                  fontSize={11}
                  tickLine={false}
                  interval={3}
                />
                <YAxis stroke="var(--chart-axis)" fontSize={11} tickLine={false} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: 'var(--tooltip-bg)',
                    borderColor: 'var(--tooltip-border)',
                    borderRadius: '8px',
                    fontSize: '12px',
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="unique"
                  name="Unique Events"
                  stroke="#6366f1"
                  fill="#6366f1"
                  fillOpacity={0.22}
                  strokeWidth={2}
                />
                <Area
                  type="monotone"
                  dataKey="deduplicated"
                  name="Deduplicated"
                  stroke="#f59e0b"
                  fill="#f59e0b"
                  fillOpacity={0.18}
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5 min-w-0">
          <div className="mb-4">
            <h2 className="text-sm font-semibold text-obsidian-text">E-Commerce Event Funnel</h2>
            <p className="text-xs text-obsidian-muted">Unique events counted once per event_id</p>
          </div>
          <div className="h-64 w-full min-w-0">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={data.funnel}
                layout="vertical"
                margin={{ top: 4, right: 16, left: 10, bottom: 0 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" horizontal={false} />
                <XAxis type="number" stroke="var(--chart-axis)" fontSize={11} allowDecimals={false} />
                <YAxis
                  type="category"
                  dataKey="event_name"
                  stroke="var(--chart-axis)"
                  fontSize={11}
                  width={106}
                  tickLine={false}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: 'var(--tooltip-bg)',
                    borderColor: 'var(--tooltip-border)',
                    borderRadius: '8px',
                    fontSize: '12px',
                  }}
                />
                <Bar dataKey="count" name="Events" fill="#6366f1" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Destination Health Cards */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-obsidian-text">
            Delivery Health by Destination
          </h2>
          <button
            type="button"
            onClick={() => onNavigate('/deliveries')}
            className="text-xs text-indigo-600 dark:text-indigo-400 hover:underline font-medium"
          >
            Open Forwarders &amp; DLQ →
          </button>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          {data.destinations.map((dest) => (
            <div key={dest.destination} className="card p-4 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div className="font-medium text-sm text-obsidian-text">{dest.name}</div>
                <StatusPill status={dest.mode} />
              </div>
              <div className="flex items-baseline justify-between">
                <span className="text-2xl font-semibold font-mono text-obsidian-text">
                  {dest.success_rate_pct.toFixed(1)}%
                </span>
                <span className="text-xs text-obsidian-muted">{dest.total} total</span>
              </div>
              <div className="w-full h-1.5 rounded-full bg-obsidian-elevated overflow-hidden">
                <div
                  className="h-full bg-indigo-500 rounded-full"
                  style={{ width: `${Math.min(100, Math.max(0, dest.success_rate_pct))}%` }}
                />
              </div>
              <div className="grid grid-cols-3 gap-1.5 text-[11px] text-obsidian-muted pt-1">
                <div>
                  OK/Dry:{' '}
                  <span className="font-mono text-obsidian-text">
                    {dest.delivered + dest.dry_run}
                  </span>
                </div>
                <div>
                  Retry: <span className="font-mono text-amber-500">{dest.retrying}</span>
                </div>
                <div>
                  DLQ: <span className="font-mono text-rose-500">{dest.dead_letter}</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
