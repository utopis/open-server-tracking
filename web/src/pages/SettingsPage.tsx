import { useCallback, useEffect, useState } from 'react';
import { Lock, RotateCcw, Save, ShieldCheck } from 'lucide-react';
import { api } from '../api';
import { ErrorBanner, LoadingCard, StatusPill } from '../components/UiStates';
import type { SettingField, SettingsResponse } from '../types';

const GROUPS: Array<{ key: string; title: string; subtitle: string }> = [
  {
    key: 'general',
    title: 'General & First-Party Cookie',
    subtitle: 'Public collector URL, storefront brand label, and HttpOnly ost_id cookie settings.',
  },
  {
    key: 'meta',
    title: 'Meta Conversions API',
    subtitle: 'Dataset ID + Access Token. Leave blank to run in dry-run preview mode.',
  },
  {
    key: 'tiktok',
    title: 'TikTok Events API',
    subtitle: 'Web Pixel Code + Events API Access Token.',
  },
  {
    key: 'google_ads',
    title: 'Google Ads Enhanced Conversions',
    subtitle: 'Customer ID, Conversion Action ID, Developer Token, and OAuth2 Access Token.',
  },
  {
    key: 'klaviyo',
    title: 'Klaviyo Server Events',
    subtitle: 'Private API key with Events: Write scope for identified visitor recovery events.',
  },
];

export function SettingsPage({ onRefreshGlobal }: { onRefreshGlobal: () => void }) {
  const [data, setData] = useState<SettingsResponse | null>(null);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.settings();
      setData(res);
      const initial: Record<string, string> = {};
      for (const f of res.fields) {
        initial[f.key] = f.secret ? '' : f.value;
      }
      setDraft(initial);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load settings');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!data) return;
    setSaving(true);
    setNotice(null);
    setError(null);

    const updates: Record<string, string> = {};
    for (const f of data.fields) {
      const val = draft[f.key] ?? '';
      if (f.secret) {
        // Only send secret if user typed a new value
        if (val.trim() !== '') {
          updates[f.key] = val;
        }
      } else {
        updates[f.key] = val;
      }
    }

    try {
      const res = await api.updateSettings(updates);
      setData(res);
      const cleared: Record<string, string> = {};
      for (const f of res.fields) {
        cleared[f.key] = f.secret ? '' : f.value;
      }
      setDraft(cleared);
      setNotice('Settings saved securely to .env. Secret keys are masked and never returned in API responses.');
      onRefreshGlobal();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save settings');
    } finally {
      setSaving(false);
    }
  };

  const handleClearSecret = async (key: string) => {
    setSaving(true);
    setNotice(null);
    setError(null);
    try {
      const res = await api.updateSettings({ [key]: '' });
      setData(res);
      setDraft((prev) => ({ ...prev, [key]: '' }));
      setNotice(`Cleared ${key} from .env.`);
      onRefreshGlobal();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to clear ${key}`);
    } finally {
      setSaving(false);
    }
  };

  const handleResetDemo = async () => {
    setResetting(true);
    setNotice(null);
    setError(null);
    try {
      const res = await api.resetDemo();
      setNotice(`Demo dataset reset cleanly (${res.events} synthetic demo events restored).`);
      onRefreshGlobal();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to reset demo data');
    } finally {
      setResetting(false);
    }
  };

  if (loading && !data) return <LoadingCard label="Loading configuration..." />;
  if (error && !data) return <ErrorBanner message={error} onRetry={() => void load()} />;
  if (!data) return null;

  const fieldsByGroup: Record<string, SettingField[]> = {};
  for (const f of data.fields) {
    fieldsByGroup[f.group] = [...(fieldsByGroup[f.group] || []), f];
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">
            Settings &amp; Destination Credentials
          </h1>
          <p className="text-sm text-obsidian-muted mt-1">
            Keys are written locally to <span className="font-mono">.env</span>, validated against injection, and never returned in API responses.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusPill status={data.is_demo_mode ? 'dry_run' : 'live'} />
        </div>
      </div>

      <div className="card p-4 border-indigo-500/30 bg-indigo-500/5 flex items-start gap-3 text-xs text-obsidian-muted">
        <ShieldCheck className="w-4 h-4 text-indigo-500 shrink-0 mt-0.5" />
        <span>
          <strong className="text-obsidian-text">Security guarantee:</strong> API secrets are stored only in your local <span className="font-mono">.env</span> file, masked in the UI, and stripped from all GET/PUT responses. Leave any platform blank to keep it in safe dry-run mode.
        </span>
      </div>

      {error && <ErrorBanner message={error} />}
      {notice && (
        <div className="card px-4 py-3 border-emerald-500/35 bg-emerald-500/10 text-xs text-emerald-700 dark:text-emerald-300">
          {notice}
        </div>
      )}

      <form onSubmit={(e) => void handleSave(e)} className="space-y-5">
        {GROUPS.map((group) => {
          const groupFields = fieldsByGroup[group.key] || [];
          const destInfo = data.destinations[group.key];
          return (
            <div key={group.key} className="card p-5 space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-2 border-b border-obsidian-border pb-3">
                <div>
                  <h2 className="text-sm font-semibold text-obsidian-text">{group.title}</h2>
                  <p className="text-xs text-obsidian-muted mt-0.5">{group.subtitle}</p>
                </div>
                {destInfo && <StatusPill status={destInfo.mode} />}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {groupFields.map((field) => (
                  <div key={field.key} className="space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <label htmlFor={field.key} className="text-xs font-medium text-obsidian-text flex items-center gap-1.5">
                        {field.secret && <Lock className="w-3 h-3 text-obsidian-muted" />}
                        {field.label}
                      </label>
                      {field.secret && field.configured && (
                        <div className="flex items-center gap-2 text-[11px]">
                          <span className="font-mono text-emerald-600 dark:text-emerald-400">
                            Saved ({field.masked})
                          </span>
                          <button
                            type="button"
                            onClick={() => void handleClearSecret(field.key)}
                            className="text-rose-500 hover:underline"
                          >
                            Clear
                          </button>
                        </div>
                      )}
                    </div>
                    <input
                      id={field.key}
                      type={field.secret ? 'password' : 'text'}
                      autoComplete="off"
                      value={draft[field.key] ?? ''}
                      onChange={(e) => setDraft((prev) => ({ ...prev, [field.key]: e.target.value }))}
                      placeholder={
                        field.secret && field.configured
                          ? 'Enter new secret to replace saved value'
                          : field.placeholder
                      }
                      className="input-field w-full font-mono text-xs sm:text-sm"
                    />
                    <p className="text-[11px] text-obsidian-muted">{field.help}</p>
                  </div>
                ))}
              </div>
            </div>
          );
        })}

        <div className="flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => void handleResetDemo()}
            disabled={resetting}
            className="btn-secondary text-xs sm:text-sm"
          >
            <RotateCcw className="w-4 h-4" />
            {resetting ? 'Resetting Demo Data...' : 'Reset Deterministic Demo Data'}
          </button>

          <button type="submit" disabled={saving} className="btn-primary text-xs sm:text-sm">
            <Save className="w-4 h-4" />
            {saving ? 'Saving to .env...' : 'Save Configuration'}
          </button>
        </div>
      </form>
    </div>
  );
}
