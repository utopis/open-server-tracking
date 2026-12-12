import type { ReactNode } from 'react';
import { AlertCircle, Inbox, Loader2, RefreshCw, X } from 'lucide-react';

export function LoadingCard({ label = 'Loading data...' }: { label?: string }) {
  return (
    <div className="card p-10 flex flex-col items-center justify-center gap-2.5 text-obsidian-muted">
      <Loader2 className="w-5 h-5 animate-spin text-indigo-500" />
      <span className="text-sm">{label}</span>
    </div>
  );
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="card p-4 border-rose-500/40 bg-rose-500/10 flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-2.5 text-sm text-rose-700 dark:text-rose-300">
        <AlertCircle className="w-4 h-4 shrink-0" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn-secondary py-1.5 px-3 text-xs">
          <RefreshCw className="w-3.5 h-3.5" />
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="card p-10 text-center flex flex-col items-center justify-center gap-2">
      <div className="w-10 h-10 rounded-full bg-obsidian-elevated border border-obsidian-border flex items-center justify-center text-obsidian-muted mb-1">
        <Inbox className="w-5 h-5" />
      </div>
      <h3 className="text-sm font-semibold text-obsidian-text">{title}</h3>
      <p className="text-xs text-obsidian-muted max-w-md">{description}</p>
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}

export function StatusPill({ status }: { status: string }) {
  const styles: Record<string, string> = {
    delivered: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30',
    live: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30',
    dry_run: 'bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border-indigo-500/30',
    retrying: 'bg-amber-500/15 text-amber-700 dark:text-amber-400 border-amber-500/30',
    dead_letter: 'bg-rose-500/15 text-rose-700 dark:text-rose-400 border-rose-500/30',
    discarded: 'bg-zinc-500/15 text-zinc-600 dark:text-zinc-400 border-zinc-500/30',
    skipped: 'bg-zinc-500/15 text-zinc-600 dark:text-zinc-400 border-zinc-500/30',
  };
  const labels: Record<string, string> = {
    delivered: 'Delivered',
    live: 'Live',
    dry_run: 'Dry-Run',
    retrying: 'Retrying',
    dead_letter: 'Dead Letter',
    discarded: 'Discarded',
    skipped: 'Skipped',
  };
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium border ${
        styles[status] || 'bg-obsidian-elevated text-obsidian-muted border-obsidian-border'
      }`}
    >
      {labels[status] || status}
    </span>
  );
}

export function EmqPill({ score }: { score: number }) {
  const cls =
    score >= 8
      ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30'
      : score >= 6
        ? 'bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border-indigo-500/30'
        : score >= 4
          ? 'bg-amber-500/15 text-amber-700 dark:text-amber-400 border-amber-500/30'
          : 'bg-rose-500/15 text-rose-700 dark:text-rose-400 border-rose-500/30';
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-md text-xs font-mono font-semibold border ${cls}`}>
      {score.toFixed(1)}/10
    </span>
  );
}

export function Drawer({
  open,
  title,
  subtitle,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: ReactNode;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="fixed inset-0 bg-black/60 backdrop-blur-[1px]" onClick={onClose} aria-hidden="true" />
      <div className="relative z-10 w-full max-w-2xl bg-obsidian-surface border-l border-obsidian-border h-full flex flex-col shadow-2xl">
        <div className="px-5 py-4 border-b border-obsidian-border flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-obsidian-text truncate">{title}</h2>
            {subtitle && <p className="text-xs font-mono text-obsidian-muted truncate mt-0.5">{subtitle}</p>}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close drawer"
            className="p-1.5 rounded-md border border-obsidian-border bg-obsidian-elevated text-obsidian-muted hover:text-obsidian-text shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-5 space-y-5">{children}</div>
      </div>
    </div>
  );
}

export function formatTimeShort(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

export function shortHash(val: string): string {
  if (val.length <= 16) return val;
  return `${val.slice(0, 8)}…${val.slice(-6)}`;
}
