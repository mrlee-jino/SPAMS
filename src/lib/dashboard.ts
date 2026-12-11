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
  predicted_response:
    | "No Detectable Response"
    | "Weak Response"
    | "Moderate Response"
    | "Strong Response";
  class_scores: Record<
    "No Detectable Response" | "Weak Response" | "Moderate Response" | "Strong Response",
    number
  >;
  model_version: string;
  processing_timestamp: string;
  signal_quality_status: string;
  node_features: {
    feeding: Record<string, number | null>;
    reference: Record<string, number | null>;
  };
  features: Record<string, number | null>;
  signal_quality: Record<string, Record<string, number | string | null>>;
  model_provenance: string;
  deployment_status: string;
  score_kind: string;
  feature_mapping_status: string;
}
export interface AcousticDemoEvent {
  id: string;
  event_id: string;
  started_at: string;
  processing_status: "pending" | "processing" | "completed" | "incomplete" | "failed";
  upload_status: "uploading" | "complete" | "failed";
  upload_error: string | null;
  processing_error: string | null;
  data_provenance: string;
  acoustic_processing_results: AcousticDemoResult[] | null;
}

export function completedAcousticDemoResult(
  event: AcousticDemoEvent,
): AcousticDemoResult | undefined {
  return event.processing_status === "completed" && event.upload_status === "complete"
    ? event.acoustic_processing_results?.[0]
    : undefined;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function isNullableNumberRecord(
  value: unknown,
): value is Record<string, number | null> {
  return (
    isRecord(value) &&
    Object.values(value).every(
      (item) =>
        item === null ||
        (typeof item === "number" && Number.isFinite(item)),
    )
  );
}

export function parseAcousticDemoResponse(value: unknown): AcousticDemoEvent[] {
  if (!isRecord(value) || !Array.isArray(value.events)) {
    throw new Error("Unexpected acoustic dashboard response.");
  }
  const events = value.events;
  for (const event of events) {
    if (!isRecord(event)) throw new Error("Invalid acquisition event record.");
    const row = event;
    if (
      typeof row.id !== "string" ||
      typeof row.event_id !== "string" ||
      typeof row.started_at !== "string" ||
      !Number.isFinite(Date.parse(row.started_at)) ||
      (row.upload_error !== null && typeof row.upload_error !== "string") ||
      (row.processing_error !== null && typeof row.processing_error !== "string") ||
      row.data_provenance !== "generated_demo" ||
      !["pending", "processing", "completed", "incomplete", "failed"].includes(String(row.processing_status)) ||
      !["uploading", "complete", "failed"].includes(String(row.upload_status))
    ) {
      throw new Error("Invalid acquisition event record.");
    }
    if (row.acoustic_processing_results !== null && !Array.isArray(row.acoustic_processing_results)) {
      throw new Error("Invalid acoustic result relation.");
    }
    for (const result of row.acoustic_processing_results ?? []) {
      if (!isRecord(result)) throw new Error("Invalid feeding response result.");
      const prediction = result;
      const scores = prediction.class_scores;
      const nodeFeatures = prediction.node_features;
      const quality = prediction.signal_quality;
      const features = prediction.features;
      if (
        ![
          "No Detectable Response",
          "Weak Response",
          "Moderate Response",
          "Strong Response",
        ].includes(String(prediction.predicted_response)) ||
        !isRecord(scores) ||
        !isRecord(nodeFeatures) ||
        !isNullableNumberRecord(nodeFeatures.feeding) ||
        !isNullableNumberRecord(nodeFeatures.reference) ||
        !isNullableNumberRecord(features) ||
        !isRecord(quality) ||
        !["model_version", "processing_timestamp", "signal_quality_status", "model_provenance",
          "deployment_status", "score_kind", "feature_mapping_status"].every(
          (field) => typeof prediction[field] === "string",
        ) ||
        !Number.isFinite(Date.parse(String(prediction.processing_timestamp))) ||
        prediction.model_provenance !== "synthetic-only" ||
        prediction.deployment_status !== "experimental-generated-demo"
      ) {
        throw new Error("Invalid feeding response result.");
      }
      const labels = [
        "No Detectable Response",
        "Weak Response",
        "Moderate Response",
        "Strong Response",
      ];
      if (
        Object.keys(scores).length !== labels.length ||
        labels.some(
          (label) =>
            typeof scores[label] !== "number" ||
            !Number.isFinite(scores[label]) ||
            scores[label] < 0 ||
            scores[label] > 1,
        ) ||
        !Object.values(quality).every(
          (nodeQuality) =>
            isRecord(nodeQuality) &&
            Object.values(nodeQuality).every(
              (item) =>
                item === null ||
                typeof item === "string" ||
                (typeof item === "number" && Number.isFinite(item)),
            ),
        )
      ) {
        throw new Error("Invalid Random Forest class scores.");
      }
    }
  }
  return events as AcousticDemoEvent[];
}
export interface PublicAcousticExample {
  event_id: string;
  started_at: string;
  source: "generated_demo";
  predicted_response: AcousticDemoResult["predicted_response"];
  model_version: string;
  class_scores: AcousticDemoResult["class_scores"];
  feeding_rms: number | null;
  reference_rms: number | null;
  feeding_dominant_hz: number | null;
  reference_dominant_hz: number | null;
  feeding_events_per_min: number | null;
  reference_events_per_min: number | null;
}

export function parsePublicAcousticDemoResponse(value: unknown): PublicAcousticExample[] {
  if (!isRecord(value) || !Array.isArray(value.events)) {
    throw new Error("Unexpected public acoustic demo response.");
  }
  const rows = value.events;
  const labels = [
    "No Detectable Response",
    "Weak Response",
    "Moderate Response",
    "Strong Response",
  ];
  const features = [
    "feeding_rms",
    "reference_rms",
    "feeding_dominant_hz",
    "reference_dominant_hz",
    "feeding_events_per_min",
    "reference_events_per_min",
  ];
  for (const item of rows) {
    if (!isRecord(item)) throw new Error("Invalid public acoustic demo record.");
    const scores = item.class_scores;
    if (
      typeof item.event_id !== "string" ||
      !item.event_id ||
      typeof item.started_at !== "string" ||
      !Number.isFinite(Date.parse(item.started_at)) ||
      item.source !== "generated_demo" ||
      !labels.includes(String(item.predicted_response)) ||
      typeof item.model_version !== "string" ||
      !item.model_version ||
      !isRecord(scores) ||
      Object.keys(scores).length !== labels.length ||
      labels.some(
        (label) =>
          typeof scores[label] !== "number" ||
          !Number.isFinite(scores[label]) ||
          scores[label] < 0 ||
          scores[label] > 1,
      ) ||
      features.some(
        (feature) =>
          item[feature] !== null &&
          (typeof item[feature] !== "number" || !Number.isFinite(item[feature])),
      )
    ) {
      throw new Error("Invalid public acoustic demo record.");
    }
  }
  return rows as PublicAcousticExample[];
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
  acousticExamples: PublicAcousticExample[] | null;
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
