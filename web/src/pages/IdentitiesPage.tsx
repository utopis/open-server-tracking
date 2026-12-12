import { useCallback, useEffect, useState } from 'react';
import { Download, Fingerprint, RefreshCw, Search, Trash2 } from 'lucide-react';
import { api } from '../api';
import {
  Drawer,
  EmptyState,
  EmqPill,
  ErrorBanner,
  LoadingCard,
  formatTimeShort,
  shortHash,
} from '../components/UiStates';
import type { IdentityProfile } from '../types';

export function IdentitiesPage() {
  const [items, setItems] = useState<IdentityProfile[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [identifiedOnly, setIdentifiedOnly] = useState(false);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<IdentityProfile | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.identities({
        search: search.trim() || undefined,
        identified_only: identifiedOnly,
        limit: 100,
      });
      setItems(res.items);
      setTotal(res.total);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load stitched identities');
    } finally {
      setLoading(false);
    }
  }, [search, identifiedOnly]);

  useEffect(() => {
    void load();
  }, [load]);

  const openDetail = async (personId: string) => {
    setSelectedId(personId);
    setDetailLoading(true);
    try {
      const d = await api.identityDetail(personId);
      setDetail(d);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load identity detail');
    } finally {
      setDetailLoading(false);
    }
  };

  const handleDelete = async (personId: string) => {
    try {
      await api.deleteIdentity(personId);
      setSelectedId(null);
      setDetail(null);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to delete identity profile');
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">
            Stitched Identity Profiles
          </h1>
          <p className="text-sm text-obsidian-muted mt-1">
            Durable 1st-party visitor cookies merged via SHA-256 normalized email/phone hashes and click IDs.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <a href="/api/export/identities?format=csv" className="btn-secondary text-xs">
            <Download className="w-3.5 h-3.5" />
            Export CSV
          </a>
          <a href="/api/export/identities?format=json" className="btn-secondary text-xs">
            <Download className="w-3.5 h-3.5" />
            JSON
          </a>
          <button type="button" onClick={() => void load()} className="btn-secondary p-2" aria-label="Refresh identities">
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      <div className="card p-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-4 h-4 text-obsidian-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search person_id, visitor cookie, email hash, fbclid/gclid/ttclid..."
            className="input-field w-full pl-9 text-xs sm:text-sm"
          />
        </div>
        <label className="inline-flex items-center gap-2 text-xs text-obsidian-muted cursor-pointer select-none">
          <input
            type="checkbox"
            checked={identifiedOnly}
            onChange={(e) => setIdentifiedOnly(e.target.checked)}
            className="rounded border-obsidian-border accent-indigo-500"
          />
          Identified only (email/phone/external ID)
        </label>
      </div>

      <div className="text-xs text-obsidian-muted">
        Showing {items.length} of {total} stitched profiles
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void load()} />}

      {loading && items.length === 0 ? (
        <LoadingCard label="Loading stitched identity graph..." />
      ) : items.length === 0 ? (
        <EmptyState
          title="No stitched identity profiles found"
          description="Collect events with visitor cookies, email/phone hashes, or click IDs to build your first-party identity graph."
        />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs sm:text-sm">
              <thead>
                <tr className="border-b border-obsidian-border bg-obsidian-elevated/60 text-[11px] uppercase tracking-wider text-obsidian-muted">
                  <th className="py-2.5 px-3.5 font-medium">Person ID</th>
                  <th className="py-2.5 px-3.5 font-medium">Status</th>
                  <th className="py-2.5 px-3.5 font-medium">Stitched Keys</th>
                  <th className="py-2.5 px-3.5 font-medium">Click IDs</th>
                  <th className="py-2.5 px-3.5 font-medium">Events</th>
                  <th className="py-2.5 px-3.5 font-medium">Revenue</th>
                  <th className="py-2.5 px-3.5 font-medium text-right">Last Seen</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-obsidian-border">
                {items.map((prof) => (
                  <tr
                    key={prof.person_id}
                    onClick={() => void openDetail(prof.person_id)}
                    className="hover:bg-obsidian-elevated/70 cursor-pointer transition-colors"
                  >
                    <td className="py-3 px-3.5 whitespace-nowrap">
                      <div className="font-mono font-medium text-indigo-600 dark:text-indigo-400 flex items-center gap-1.5">
                        <Fingerprint className="w-3.5 h-3.5 shrink-0" />
                        {prof.person_id}
                      </div>
                      <div className="text-[11px] text-obsidian-muted font-mono">
                        {prof.visitor_ids.length} visitor cookie{prof.visitor_ids.length === 1 ? '' : 's'}
                      </div>
                    </td>
                    <td className="py-3 px-3.5 whitespace-nowrap">
                      {prof.identified ? (
                        <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border border-emerald-500/30">
                          Identified
                        </span>
                      ) : (
                        <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-zinc-500/15 text-zinc-600 dark:text-zinc-400 border border-zinc-500/30">
                          Anonymous
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-3.5">
                      <div className="flex flex-wrap gap-1 font-mono text-[11px]">
                        {prof.em_hashes.length > 0 && (
                          <span className="px-1.5 py-0.5 rounded bg-obsidian-elevated border border-obsidian-border">
                            em:{shortHash(prof.em_hashes[0])}
                          </span>
                        )}
                        {prof.ph_hashes.length > 0 && (
                          <span className="px-1.5 py-0.5 rounded bg-obsidian-elevated border border-obsidian-border">
                            ph:{shortHash(prof.ph_hashes[0])}
                          </span>
                        )}
                        {prof.em_hashes.length === 0 && prof.ph_hashes.length === 0 && (
                          <span className="text-obsidian-muted">cookie only</span>
                        )}
                      </div>
                    </td>
                    <td className="py-3 px-3.5">
                      <div className="flex flex-wrap gap-1 text-[10px] font-mono">
                        {prof.click_ids.fbclid.length > 0 && (
                          <span className="px-1.5 py-0.5 rounded bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border border-indigo-500/30">
                            fbclid ({prof.click_ids.fbclid.length})
                          </span>
                        )}
                        {prof.click_ids.gclid.length > 0 && (
                          <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30">
                            gclid ({prof.click_ids.gclid.length})
                          </span>
                        )}
                        {prof.click_ids.ttclid.length > 0 && (
                          <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30">
                            ttclid ({prof.click_ids.ttclid.length})
                          </span>
                        )}
                        {prof.click_ids.fbclid.length === 0 &&
                          prof.click_ids.gclid.length === 0 &&
                          prof.click_ids.ttclid.length === 0 && (
                            <span className="text-obsidian-muted">—</span>
                          )}
                      </div>
                    </td>
                    <td className="py-3 px-3.5 font-mono text-xs whitespace-nowrap">
                      {prof.event_count}
                    </td>
                    <td className="py-3 px-3.5 font-mono text-xs whitespace-nowrap">
                      {prof.purchase_count > 0 ? `$${prof.total_value.toFixed(2)} (${prof.purchase_count})` : '—'}
                    </td>
                    <td className="py-3 px-3.5 text-right text-xs text-obsidian-muted whitespace-nowrap">
                      {formatTimeShort(prof.last_seen)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Identity Detail Drawer */}
      <Drawer
        open={Boolean(selectedId)}
        title="Stitched Identity Profile"
        subtitle={detail?.person_id || selectedId || undefined}
        onClose={() => {
          setSelectedId(null);
          setDetail(null);
        }}
      >
        {detailLoading || !detail ? (
          <LoadingCard label="Loading identity graph & event timeline..." />
        ) : (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs text-obsidian-muted">
                <span>{detail.event_count} events</span>
                <span>·</span>
                <span>{detail.purchase_count} purchases</span>
                <span>·</span>
                <span className="font-mono text-obsidian-text">${detail.total_value.toFixed(2)}</span>
              </div>
              <button
                type="button"
                onClick={() => void handleDelete(detail.person_id)}
                className="btn-secondary text-xs text-rose-600 dark:text-rose-400 border-rose-500/30"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Forget Profile
              </button>
            </div>

            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-obsidian-muted">
                Stitched Identifiers &amp; Graph Edges ({detail.edges?.length ?? 0})
              </h3>
              <div className="card divide-y divide-obsidian-border">
                {(detail.edges || []).map((edge) => (
                  <div key={edge.id} className="p-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="px-2 py-0.5 rounded font-mono bg-obsidian-elevated border border-obsidian-border text-indigo-600 dark:text-indigo-400">
                      {edge.id_type}
                    </span>
                    <span className="font-mono text-obsidian-text break-all flex-1 text-right">
                      {edge.id_value}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-obsidian-muted">
                Event Timeline ({detail.events?.length ?? 0})
              </h3>
              <div className="space-y-2">
                {(detail.events || []).map((ev) => (
                  <div key={ev.id} className="card p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div>
                      <div className="font-semibold text-obsidian-text">
                        {ev.event_name}{' '}
                        {ev.is_duplicate && (
                          <span className="ml-1 text-[10px] text-amber-500 font-mono">[DEDUPED]</span>
                        )}
                      </div>
                      <div className="font-mono text-[11px] text-obsidian-muted">
                        {ev.event_id} · {ev.source}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      {ev.value !== null && (
                        <span className="font-mono text-obsidian-text">
                          ${ev.value.toFixed(2)}
                        </span>
                      )}
                      <EmqPill score={ev.emq_score} />
                      <span className="text-obsidian-muted">{formatTimeShort(ev.event_time)}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </Drawer>
    </div>
  );
}
