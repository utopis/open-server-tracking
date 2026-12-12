import { useCallback, useEffect, useState } from 'react';
import { ExternalLink } from 'lucide-react';
import { api } from './api';
import { Sidebar, type RoutePath } from './components/Sidebar';
import { DeliveriesPage } from './pages/DeliveriesPage';
import { EmqPage } from './pages/EmqPage';
import { EventsPage } from './pages/EventsPage';
import { IdentitiesPage } from './pages/IdentitiesPage';
import { OverviewPage } from './pages/OverviewPage';
import { PixelPage } from './pages/PixelPage';
import { SettingsPage } from './pages/SettingsPage';
import type { HealthResponse } from './types';

const VALID_ROUTES: RoutePath[] = [
  '/',
  '/events',
  '/emq',
  '/identities',
  '/deliveries',
  '/pixel',
  '/settings',
];

function resolveRoute(pathname: string): RoutePath {
  return VALID_ROUTES.includes(pathname as RoutePath) ? (pathname as RoutePath) : '/';
}

export function App() {
  const [route, setRoute] = useState<RoutePath>(() => resolveRoute(window.location.pathname));
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);
  const [theme, setTheme] = useState<'dark' | 'light'>(() => {
    try {
      const saved = localStorage.getItem('ost_theme');
      return saved === 'light' ? 'light' : 'dark';
    } catch {
      return 'dark';
    }
  });

  useEffect(() => {
    const html = document.documentElement;
    if (theme === 'light') {
      html.classList.remove('dark');
      html.classList.add('light');
    } else {
      html.classList.remove('light');
      html.classList.add('dark');
    }
    try {
      localStorage.setItem('ost_theme', theme);
    } catch {
      // ignore storage restrictions
    }
  }, [theme]);

  const loadHealth = useCallback(async () => {
    try {
      const h = await api.health();
      setHealth(h);
      setHealthError(null);
    } catch (e) {
      setHealthError(e instanceof Error ? e.message : 'Unable to reach API server');
    }
  }, []);

  useEffect(() => {
    void loadHealth();
  }, [loadHealth, refreshTick]);

  useEffect(() => {
    const onPop = () => setRoute(resolveRoute(window.location.pathname));
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  const navigate = (next: RoutePath) => {
    if (next !== route) {
      window.history.pushState({}, '', next);
      setRoute(next);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  const triggerRefresh = () => setRefreshTick((n) => n + 1);
  const isDemo = health ? health.is_demo_mode || health.is_demo_data : true;

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-obsidian-bg text-obsidian-text">
      <Sidebar
        route={route}
        onNavigate={navigate}
        brandName={health?.brand_name ?? 'Velora Goods'}
        isDemoData={isDemo}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
      />

      <div className="flex-1 min-w-0 flex flex-col min-h-screen">
        <main className="flex-1 min-w-0 w-full px-4 sm:px-6 py-4 sm:py-6 max-w-[1440px] mx-auto">
          {healthError && (
            <div className="mb-4 card p-3 border-rose-500/40 bg-rose-500/10 text-xs text-rose-700 dark:text-rose-300 flex flex-wrap items-center justify-between gap-2">
              <span>Backend connection warning: {healthError}</span>
              <button type="button" onClick={() => void loadHealth()} className="btn-secondary py-1 px-2.5 text-xs">
                Retry
              </button>
            </div>
          )}

          {isDemo && (
            <div className="mb-5 card px-4 py-2.5 border-amber-500/30 bg-amber-500/10 flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2 text-amber-800 dark:text-amber-300">
                <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/20 border border-amber-500/40">
                  DEMO DATA
                </span>
                <span>
                  Running in dry-run mode — no live API keys configured. Forwarders generate exact payloads without external calls.
                </span>
              </div>
              <button
                type="button"
                onClick={() => navigate('/settings')}
                className="text-indigo-600 dark:text-indigo-400 font-medium hover:underline shrink-0"
              >
                Configure live keys →
              </button>
            </div>
          )}

          {route === '/' && (
            <OverviewPage key={refreshTick} onNavigate={navigate} onRefreshGlobal={triggerRefresh} />
          )}
          {route === '/events' && <EventsPage key={refreshTick} onRefreshGlobal={triggerRefresh} />}
          {route === '/emq' && <EmqPage key={refreshTick} />}
          {route === '/identities' && <IdentitiesPage key={refreshTick} />}
          {route === '/deliveries' && (
            <DeliveriesPage key={refreshTick} onRefreshGlobal={triggerRefresh} />
          )}
          {route === '/pixel' && (
            <PixelPage
              key={refreshTick}
              defaultCollectorUrl={health?.collector_url ?? window.location.origin}
              onRefreshGlobal={triggerRefresh}
            />
          )}
          {route === '/settings' && <SettingsPage onRefreshGlobal={triggerRefresh} />}
        </main>

        <footer className="mt-auto border-t border-obsidian-border px-4 sm:px-6 py-3.5 text-xs text-obsidian-muted flex flex-wrap items-center justify-between gap-2">
          <span>Open Server Tracking · Free Self-Hosted Server-Side Tracking</span>
          <a
            href="https://ai-commerce-community.up.railway.app"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 text-indigo-600 dark:text-indigo-400 hover:underline font-medium"
          >
            Built for the AI Commerce Community
            <ExternalLink className="w-3.5 h-3.5" />
          </a>
        </footer>
      </div>
    </div>
  );
}

export default App;
