export interface Pond {
  id: string;
  name: string;
}
export type DataSource = "hardware" | "simulation";
export interface Gateway {
  data_source: DataSource;
  id: string;
  pond_id: string;
  name: string;
  control_enabled: boolean;
  last_seen_at: string | null;
  last_sample_at: string | null;
  battery_percent: number | null;
  voltage: number | null;
  charging: boolean | null;
  solar_watts: number | null;
  solar_voltage: number | null;
  pump_state: "on" | "off" | "unknown";
  min_water_level_m: number;
  min_battery_percent: number;
}
export interface DeviceNode {
  id: string;
  gateway_id: string;
  label: string;
  position: string;
  slot: number;
  ultrasonic_enabled: boolean;
}
export interface Observation {
  source: DataSource;
  id: string;
  node_id: string;
  sampled_at: string;
  received_at: string;
  temperature_c: number | null;
  water_level_m: number | null;
  battery_percent: number | null;
  ph_value?: number | null;
  tds_ppm?: number | null;
  turbidity_voltage?: number | null;
  turbidity_ntu?: number | null;
  water_level_raw?: number | null;
  piezo_raw?: number | null;
  piezo_detected?: boolean | null;
  sensor_health: "healthy" | "degraded" | "failed";
}
export interface AcousticSample {
  id: string;
  telemetry_id: string;
  echo_us: number;
  amplitude: number;
  valid_returns: number;
  quality: "usable" | "noisy" | "invalid";
}
export type CommandStatus =
  | "pending"
  | "delivered"
  | "acknowledged"
  | "completed"
  | "rejected"
  | "expired";
export interface PumpCommand {
  id: string;
  gateway_id: string;
  requested_by: string;
  action: "start" | "stop";
  status: CommandStatus;
  requested_at: string;
  expires_at: string;
  updated_at: string;
}
export interface CommandEvent {
  id: string;
  command_id: string;
  event: string;
  created_at: string;
  detail: string | null;
}
export interface PondAlert {
  id: string;
  title: string;
  severity: "info" | "warning" | "critical";
  opened_at: string;
  resolved_at: string | null;
}
export interface StoredForecast {
  evaluation?: {
    samples: number;
    model: { mae: number; rmse: number } | null;
    persistence: { mae: number; rmse: number } | null;
    scope: string;
  };
  source: DataSource;
  id: string;
  target_at: string;
  generated_at: string;
  predicted_temperature_c: number;
  model_version: string;
  training_start: string;
  training_end: string;
  valid_nodes: number;
}
export const responseLabels = {
  no_detectable: "No Detectable Response",
  weak: "Weak Response",
  moderate: "Moderate Response",
  strong: "Strong Response",
} as const;
export const responseClasses = ["no_detectable", "weak", "moderate", "strong"] as const;
export type ResponseClass = (typeof responseClasses)[number];
export interface FeedingPrediction {
  event_id: string;
  event_at: string;
  classified_at: string;
  model_version: string;
  response_class: ResponseClass;
  consensus_label: ResponseClass | null;
  tree_votes: [number, number, number, number];
}
export interface AcousticDemoResult {
  predicted_response: string;
  class_scores: Record<string, number>;
  model_version: string;
  processing_timestamp: string;
  signal_quality_status: string;
  node_features: {
    feeding: Record<string, number>;
    reference: Record<string, number>;
  };
  model_provenance: string;
  deployment_status: string;
  score_kind: string;
  feature_mapping_status: string;
}
export interface AcousticDemoEvent {
  id: string;
  event_id: string;
  started_at: string;
  processing_status: string;
  upload_status: string;
  upload_error: string | null;
  processing_error: string | null;
  data_provenance: string;
  acoustic_processing_results: AcousticDemoResult[] | null;
}
export function parseAcousticDemoResponse(value: unknown): AcousticDemoEvent[] {
  if (!value || typeof value !== "object" || !Array.isArray((value as { events?: unknown }).events)) {
    throw new Error("Unexpected development dashboard response.");
  }
  const events = (value as { events: unknown[] }).events;
  for (const event of events) {
    if (!event || typeof event !== "object") throw new Error("Invalid generated event record.");
    const row = event as Record<string, unknown>;
    if (
      typeof row.id !== "string" ||
      typeof row.event_id !== "string" ||
      typeof row.started_at !== "string" ||
      row.data_provenance !== "generated_demo" ||
      !["pending", "processing", "completed", "incomplete", "failed"].includes(String(row.processing_status)) ||
      !["uploading", "complete", "failed"].includes(String(row.upload_status))
    ) {
      throw new Error("Invalid generated event record.");
    }
    if (row.acoustic_processing_results !== null && !Array.isArray(row.acoustic_processing_results)) {
      throw new Error("Invalid generated result relation.");
    }
    for (const result of (row.acoustic_processing_results ?? []) as unknown[]) {
      if (!result || typeof result !== "object") throw new Error("Invalid generated prediction result.");
      const prediction = result as Record<string, unknown>;
      const scores = prediction.class_scores;
      if (
        !["No Detectable Response", "Weak Response", "Moderate Response", "Strong Response"].includes(
          String(prediction.predicted_response),
        ) ||
        !scores ||
        typeof scores !== "object" ||
        !["model_version", "processing_timestamp", "signal_quality_status", "model_provenance",
          "deployment_status", "score_kind", "feature_mapping_status"].every(
          (field) => typeof prediction[field] === "string",
        )
      ) {
        throw new Error("Invalid generated prediction result.");
      }
      const scoreRecord = scores as Record<string, unknown>;
      const labels = ["No Detectable Response", "Weak Response", "Moderate Response", "Strong Response"];
      if (
        Object.keys(scoreRecord).length !== labels.length ||
        labels.some((label) => typeof scoreRecord[label] !== "number" ||
          !Number.isFinite(scoreRecord[label]) || scoreRecord[label] < 0 || scoreRecord[label] > 1)
      ) {
        throw new Error("Invalid generated class scores.");
      }
    }
  }
  return events as AcousticDemoEvent[];
}
export interface DashboardSnapshot {
  ponds: Pond[];
  pond: Pond | null;
  gateways: Gateway[];
  gateway: Gateway | null;
  nodes: DeviceNode[];
  latest: Observation[];
  history: Observation[];
  historyTruncated: boolean;
  acoustics: AcousticSample[];
  commands: PumpCommand[];
  events: CommandEvent[];
  alerts: PondAlert[];
  forecast: StoredForecast | null;
  feedingPredictions: FeedingPrediction[] | null;
  fetchedAt: string;
}
export function freshness(
  timestamp: string | null,
  now: number,
): "online" | "stale" | "offline" {
  if (!timestamp) return "offline";
  const age = now - Date.parse(timestamp);
  if (!Number.isFinite(age) || age > 15 * 60000) return "offline";
  return age > 90 * 1000 ? "stale" : "online";
}
export function ageLabel(timestamp: string | null, now: number) {
  if (!timestamp) return "No readings";
  const seconds = Math.max(0, Math.floor((now - Date.parse(timestamp)) / 1000));
  return seconds < 60
    ? `${seconds}s ago`
    : seconds < 3600
      ? `${Math.floor(seconds / 60)}m ago`
      : `${Math.floor(seconds / 3600)}h ago`;
}
/** Equal node weighting per hour, never sample-count weighting. No gap filling. */
export function hourlyMeans(observations: readonly Observation[]) {
  const hours = new Map<string, Map<string, { t: number[]; l: number[] }>>();
  for (const o of observations) {
    if (o.sensor_health !== "healthy") continue;
    const date = new Date(o.sampled_at);
    date.setUTCMinutes(0, 0, 0);
    const key = date.toISOString();
    if (!hours.has(key)) hours.set(key, new Map());
    const hour = hours.get(key)!;
    if (!hour.has(o.node_id)) hour.set(o.node_id, { t: [], l: [] });
    const node = hour.get(o.node_id)!;
    if (o.temperature_c !== null) node.t.push(Number(o.temperature_c));
    if (o.water_level_m !== null) node.l.push(Number(o.water_level_m));
  }
  const mean = (xs: number[]) =>
    xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null;
  return [...hours]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([at, ns]) => ({
      at,
      time: new Date(at).toLocaleTimeString("en-GB", {
        hour: "2-digit",
        minute: "2-digit",
        timeZone: "UTC",
      }),
      temperature: mean(
        [...ns.values()].filter((v) => v.t.length).map((v) => mean(v.t)!),
      ),
      level: mean(
        [...ns.values()].filter((v) => v.l.length).map((v) => mean(v.l)!),
      ),
      coverage: [...ns.values()].filter((v) => v.t.length > 0).length,
    }));
}
/** Preserve empty UTC hours as nulls so charts do not interpolate missing observations. */
export function hourlyWindow(
  observations: readonly Observation[],
  now: number,
  hours: number,
) {
  const cutoff = now - hours * 3600000;
  const points = hourlyMeans(
    observations.filter(
      (o) =>
        Date.parse(o.sampled_at) >= cutoff && Date.parse(o.sampled_at) <= now,
    ),
  );
  const byHour = new Map(points.map((p) => [p.at, p]));
  const start = Math.floor(cutoff / 3600000) * 3600000;
  const end = Math.floor(now / 3600000) * 3600000;
  return Array.from(
    { length: Math.floor((end - start) / 3600000) + 1 },
    (_, i) => {
      const at = new Date(start + i * 3600000).toISOString();
      return (
        byHour.get(at) ?? {
          at,
          time: at.slice(11, 16),
          temperature: null,
          level: null,
          coverage: 0,
        }
      );
    },
  );
}
