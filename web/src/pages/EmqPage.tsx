import { useCallback, useEffect, useState } from 'react';
import { Info, Lightbulb, RefreshCw } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api';
import { EmptyState, EmqPill, ErrorBanner, LoadingCard } from '../components/UiStates';
import type { EmqResponse } from '../types';

export function EmqPage() {
  const [data, setData] = useState<EmqResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.emq();
      setData(res);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load EMQ diagnostics');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading && !data) return <LoadingCard label="Computing Event Match Quality diagnostics..." />;
  if (error && !data) return <ErrorBanner message={error} onRetry={() => void load()} />;
  if (!data || data.total_events_scored === 0) {
    return (
      <EmptyState
        title="No events to score yet"
        description="Send events to /api/collect to calculate real-time parameter coverage and estimated EMQ scores."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">
            Event Match Quality (EMQ) Diagnostic Scorer
          </h1>
          <p className="text-sm text-obsidian-muted mt-1">
            0–10 parameter coverage and concrete fix tips across {data.total_events_scored} unique events.
          </p>
        </div>
        <button type="button" onClick={() => void load()} className="btn-secondary text-xs">
          <RefreshCw className="w-3.5 h-3.5" />
          Recalculate
        </button>
      </div>

      {/* Mandatory Estimate Disclaimer */}
      <div className="card p-4 border-indigo-500/35 bg-indigo-500/10 flex items-start gap-3">
        <Info className="w-4 h-4 text-indigo-600 dark:text-indigo-400 shrink-0 mt-0.5" />
        <div className="text-xs sm:text-sm text-obsidian-text leading-relaxed">
          <span className="font-semibold">Local Diagnostic Estimate: </span>
          {data.disclaimer}
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void load()} />}

      {/* Overall + Per Event Type Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="card p-5 flex flex-col justify-between">
          <div>
            <div className="text-xs uppercase tracking-wider text-obsidian-muted font-medium">
              Overall Estimated EMQ
            </div>
            <div className="mt-3 flex items-baseline gap-2.5">
              <span className="text-4xl font-bold font-mono text-obsidian-text">
                {data.overall_score.toFixed(1)}
              </span>
              <span className="text-sm text-obsidian-muted">/ 10.0</span>
            </div>
            <div className="mt-2">
              <EmqPill score={data.overall_score} />
              <span className="ml-2 text-xs text-obsidian-muted">{data.overall_band}</span>
            </div>
          </div>
          <div className="mt-5 pt-4 border-t border-obsidian-border space-y-2 text-xs text-obsidian-muted">
            <div className="flex justify-between">
              <span>Unique events scored</span>
              <span className="font-mono text-obsidian-text">{data.total_events_scored}</span>
            </div>
            <div className="flex justify-between">
              <span>Parameters tracked</span>
              <span className="font-mono text-obsidian-text">{data.parameters.length}</span>
            </div>
          </div>
        </div>

        <div className="card p-5 lg:col-span-2 min-w-0">
          <div className="mb-3">
            <h2 className="text-sm font-semibold text-obsidian-text">
              Estimated EMQ by Event Type
            </h2>
            <p className="text-xs text-obsidian-muted">
              Upper-funnel events naturally have fewer PII keys than Checkout &amp; Purchase until visitors are stitched.
            </p>
          </div>
          <div className="h-52 w-full min-w-0">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.by_event_type} margin={{ top: 8, right: 16, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                <XAxis dataKey="event_name" stroke="var(--chart-axis)" fontSize={11} tickLine={false} />
                <YAxis domain={[0, 10]} stroke="var(--chart-axis)" fontSize={11} tickLine={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: 'var(--tooltip-bg)',
                    borderColor: 'var(--tooltip-border)',
                    borderRadius: '8px',
                    fontSize: '12px',
                  }}
                />
                <Bar dataKey="score" name="Estimated EMQ (0-10)" fill="#6366f1" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Per-Event Type Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-3">
        {data.by_event_type.map((ev) => (
          <div key={ev.event_name} className="card p-4 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-semibold text-obsidian-text">{ev.event_name}</span>
              <EmqPill score={ev.score} />
            </div>
            <div className="text-xs text-obsidian-muted">
              {ev.event_count} unique events · {ev.band}
            </div>
            {ev.top_opportunities.length > 0 ? (
              <div className="pt-2 border-t border-obsidian-border space-y-1">
                <div className="text-[11px] font-medium text-amber-600 dark:text-amber-400">
                  Top gaps:
                </div>
                {ev.top_opportunities.map((op) => (
                  <div key={op.key} className="text-[11px] text-obsidian-muted flex justify-between font-mono">
                    <span>{op.key}</span>
                    <span>{op.coverage_pct}%</span>
                  </div>
                ))}
              </div>
            ) : (
              <div className="pt-2 border-t border-obsidian-border text-[11px] text-emerald-600 dark:text-emerald-400">
                High-priority keys covered
              </div>
            )}
          </div>
        ))}
      </div>

      {/* 13-Parameter Breakdown Table */}
      <div className="card overflow-hidden">
        <div className="px-4 py-3.5 border-b border-obsidian-border flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-obsidian-text">
              Per-Parameter Match Coverage &amp; Fix Tips (All 13 Keys)
            </h2>
            <p className="text-xs text-obsidian-muted">
              Coverage score (0–10) and concrete steps to improve match rates on each customer parameter.
            </p>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs sm:text-sm">
            <thead>
              <tr className="border-b border-obsidian-border bg-obsidian-elevated/60 text-[11px] uppercase tracking-wider text-obsidian-muted">
                <th className="py-2.5 px-4 font-medium">Parameter</th>
                <th className="py-2.5 px-4 font-medium">Priority</th>
                <th className="py-2.5 px-4 font-medium">Coverage</th>
                <th className="py-2.5 px-4 font-medium">Score</th>
                <th className="py-2.5 px-4 font-medium">Actionable Fix Tip</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-obsidian-border">
              {data.parameters.map((p) => (
                <tr key={p.key} className="hover:bg-obsidian-elevated/50">
                  <td className="py-3 px-4 whitespace-nowrap">
                    <div className="font-mono font-semibold text-obsidian-text">{p.key}</div>
                    <div className="text-[11px] text-obsidian-muted">{p.label}</div>
                  </td>
                  <td className="py-3 px-4 whitespace-nowrap">
                    <span className="px-2 py-0.5 rounded text-[11px] bg-obsidian-elevated border border-obsidian-border text-obsidian-muted">
                      {p.priority}
                    </span>
                  </td>
                  <td className="py-3 px-4 min-w-[140px]">
                    <div className="flex items-center justify-between text-xs font-mono mb-1">
                      <span>{p.coverage_pct.toFixed(1)}%</span>
                      <span className="text-obsidian-muted">
                        {p.present_count}/{p.total_events}
                      </span>
                    </div>
                    <div className="w-full h-1.5 rounded-full bg-obsidian-elevated overflow-hidden">
                      <div
                        className="h-full bg-indigo-500 rounded-full"
                        style={{ width: `${Math.min(100, p.coverage_pct)}%` }}
                      />
                    </div>
                  </td>
                  <td className="py-3 px-4 whitespace-nowrap">
                    <EmqPill score={p.score} />
                  </td>
                  <td className="py-3 px-4 text-xs text-obsidian-muted max-w-md leading-relaxed">
                    <span className="inline-flex items-start gap-1.5">
                      <Lightbulb className="w-3.5 h-3.5 text-indigo-500 shrink-0 mt-0.5" />
                      <span>{p.fix_tip}</span>
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
