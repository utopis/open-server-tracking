export interface DestinationInfo {
  key: string;
  name: string;
  mode: 'dry_run' | 'live';
  configured: boolean;
  missing: string[];
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  brand_name: string;
  collector_url: string;
  is_demo_mode: boolean;
  is_demo_data: boolean;
  destinations: Record<string, DestinationInfo>;
  counts: {
    events: number;
    identities: number;
    deliveries: number;
  };
}

export interface DashboardDestination {
  destination: string;
  name: string;
  mode: 'dry_run' | 'live';
  delivered: number;
  dry_run: number;
  retrying: number;
  dead_letter: number;
  discarded: number;
  skipped: number;
  total: number;
  success_rate_pct: number;
}

export interface DashboardResponse {
  is_demo_mode: boolean;
  is_demo_data: boolean;
  kpis: {
    events_today: number;
    events_24h: number;
    total_received: number;
    unique_events: number;
    duplicate_events: number;
    dedup_rate_pct: number;
    match_rate_pct: number;
    overall_emq_estimate: number;
    overall_emq_band: string;
    delivery_success_rate_pct: number;
    purchases: number;
    revenue: number;
    total_profiles: number;
    identified_profiles: number;
  };
  emq_disclaimer: string;
  destinations: DashboardDestination[];
  funnel: Array<{ event_name: string; count: number; avg_emq: number }>;
  timeline: Array<{ hour: string; bucket: string; unique: number; deduplicated: number }>;
}

export interface DeliveryRecord {
  id: string;
  event_row_id: string;
  event_id: string;
  event_name: string;
  destination: string;
  mode: 'dry_run' | 'live';
  status: 'delivered' | 'dry_run' | 'retrying' | 'dead_letter' | 'discarded' | 'skipped';
  attempts: number;
  max_attempts: number;
  next_retry_at: string | null;
  http_status: number | null;
  endpoint_url: string;
  request_payload: Record<string, unknown>;
  response_body: string;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  is_demo: boolean;
}

export interface EmqChecklistItem {
  key: string;
  label: string;
  priority: string;
  present: boolean;
  score: number;
  weight: number;
  fix_tip: string;
}

export interface EventRecord {
  id: string;
  event_id: string;
  event_name: string;
  source: string;
  is_duplicate: boolean;
  is_demo: boolean;
  visitor_id: string;
  person_id: string;
  event_time: string;
  received_at: string;
  event_source_url: string | null;
  action_source: string;
  value: number | null;
  currency: string | null;
  order_id: string | null;
  content_ids: string[];
  contents: Array<{ id: string; quantity: number; item_price: number }>;
  user_data: Record<string, string>;
  custom_data: Record<string, unknown>;
  consent: Record<string, boolean>;
  emq_score: number;
  deliveries: DeliveryRecord[];
  raw_payload?: Record<string, unknown>;
  emq_checklist?: EmqChecklistItem[];
}

export interface EventsListResponse {
  total: number;
  limit: number;
  offset: number;
  items: EventRecord[];
}

export interface IdentityProfile {
  person_id: string;
  primary_visitor_id: string | null;
  visitor_ids: string[];
  em_hashes: string[];
  ph_hashes: string[];
  external_ids: string[];
  click_ids: {
    fbclid: string[];
    gclid: string[];
    ttclid: string[];
    fbc: string[];
    fbp: string[];
  };
  traits: Record<string, unknown>;
  identified: boolean;
  first_seen: string;
  last_seen: string;
  event_count: number;
  purchase_count: number;
  total_value: number;
  is_demo: boolean;
  edges?: Array<{
    id: string;
    id_type: string;
    id_value: string;
    first_seen: string;
    last_seen: string;
  }>;
  events?: EventRecord[];
}

export interface IdentitiesListResponse {
  total: number;
  limit: number;
  offset: number;
  items: IdentityProfile[];
}

export interface EmqParameterReport {
  key: string;
  label: string;
  priority: string;
  weight: number;
  present_count: number;
  total_events: number;
  coverage_pct: number;
  score: number;
  band: string;
  fix_tip: string;
}

export interface EmqEventTypeReport {
  event_name: string;
  event_count: number;
  score: number;
  band: string;
  parameter_coverage: Record<string, number>;
  top_opportunities: Array<{ key: string; coverage_pct: number; fix_tip: string }>;
}

export interface EmqResponse {
  is_estimate: boolean;
  disclaimer: string;
  overall_score: number;
  overall_band: string;
  total_events_scored: number;
  parameters: EmqParameterReport[];
  by_event_type: EmqEventTypeReport[];
}

export interface DeliveriesListResponse {
  total: number;
  limit: number;
  offset: number;
  summary: Record<string, number>;
  destinations: Record<string, DestinationInfo>;
  items: DeliveryRecord[];
}

export interface ShopifyPixelResponse {
  collector_url: string;
  brand_name: string;
  subscribed_events: string[];
  shopify_pixel_code: string;
  tjs_embed_tag: string;
  tjs_track_example: string;
}

export interface SettingField {
  key: string;
  group: string;
  label: string;
  secret: boolean;
  configured: boolean;
  value: string;
  masked: string | null;
  placeholder: string;
  help: string;
}

export interface SettingsResponse {
  is_demo_mode: boolean;
  destinations: Record<string, DestinationInfo>;
  fields: SettingField[];
}
