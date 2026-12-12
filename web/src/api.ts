import type {
  DashboardResponse,
  DeliveriesListResponse,
  DeliveryRecord,
  EmqResponse,
  EventRecord,
  EventsListResponse,
  HealthResponse,
  IdentitiesListResponse,
  IdentityProfile,
  SettingsResponse,
  ShopifyPixelResponse,
} from './types';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data?.detail === 'string') {
        msg = data.detail;
      } else if (Array.isArray(data?.errors) && data.errors[0]?.msg) {
        msg = data.errors[0].msg;
      }
    } catch {
      // ignore non-json error body
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') {
      sp.set(k, String(v));
    }
  }
  const s = sp.toString();
  return s ? `?${s}` : '';
}

export const api = {
  health: () => request<HealthResponse>('/api/health'),
  dashboard: () => request<DashboardResponse>('/api/dashboard'),
  events: (params: {
    event_name?: string;
    source?: string;
    destination?: string;
    status?: string;
    search?: string;
    include_duplicates?: boolean;
    limit?: number;
    offset?: number;
  }) => request<EventsListResponse>(`/api/events${qs(params)}`),
  eventDetail: (id: string) => request<EventRecord>(`/api/events/${encodeURIComponent(id)}`),
  deleteEvent: (id: string) =>
    request<{ deleted: boolean; id: string }>(`/api/events/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    }),
  sendTestEvent: (payload: {
    event_name: string;
    simulate_duplicate?: boolean;
    simulate_failure_destination?: string | null;
    email?: string;
    value?: number;
  }) =>
    request<{ primary: { event_id: string; emq_score: number }; duplicate: unknown }>(
      '/api/events/test',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    ),
  collectEvent: (payload: Record<string, unknown>) =>
    request<{ status: string; event_id: string; visitor_id: string; person_id: string; emq_score: number }>(
      '/api/collect',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    ),
  identities: (params: { search?: string; identified_only?: boolean; limit?: number; offset?: number }) =>
    request<IdentitiesListResponse>(`/api/identities${qs(params)}`),
  identityDetail: (personId: string) =>
    request<IdentityProfile>(`/api/identities/${encodeURIComponent(personId)}`),
  deleteIdentity: (personId: string) =>
    request<{ deleted: boolean; person_id: string }>(`/api/identities/${encodeURIComponent(personId)}`, {
      method: 'DELETE',
    }),
  emq: () => request<EmqResponse>('/api/emq'),
  deliveries: (params: {
    destination?: string;
    status?: string;
    mode?: string;
    limit?: number;
    offset?: number;
  }) => request<DeliveriesListResponse>(`/api/deliveries${qs(params)}`),
  retryDelivery: (id: string) =>
    request<DeliveryRecord>(`/api/deliveries/${encodeURIComponent(id)}/retry`, { method: 'POST' }),
  discardDelivery: (id: string) =>
    request<DeliveryRecord>(`/api/deliveries/${encodeURIComponent(id)}/discard`, { method: 'POST' }),
  deleteDelivery: (id: string) =>
    request<{ deleted: boolean; id: string }>(`/api/deliveries/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    }),
  retryAllDlq: () => request<{ retried: number }>('/api/deliveries/dlq/retry-all', { method: 'POST' }),
  processQueue: () =>
    request<{ processed: number; succeeded: number; dead_lettered: number }>(
      '/api/deliveries/process-queue',
      { method: 'POST' }
    ),
  shopifyPixel: (collectorUrl?: string) =>
    request<ShopifyPixelResponse>(`/api/pixel/shopify${qs({ collector_url: collectorUrl })}`),
  settings: () => request<SettingsResponse>('/api/settings'),
  updateSettings: (settings: Record<string, string>) =>
    request<SettingsResponse>('/api/settings', {
      method: 'PUT',
      body: JSON.stringify({ settings }),
    }),
  resetDemo: () => request<{ reset: boolean; events: number }>('/api/demo/reset', { method: 'POST' }),
};
