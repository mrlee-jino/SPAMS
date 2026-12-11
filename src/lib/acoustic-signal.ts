export const acousticNodes = {
  1: { label: "Node 1 — Feeding Zone", color: "#39d3b5" },
  2: { label: "Node 2 — Reference Zone", color: "#73b8fa" },
} as const;

export const acousticPhases = {
  baseline: "Baseline",
  feeding: "Feeding Introduction",
  observation: "Post-Introduction Observation",
} as const;

export type AcousticNode = keyof typeof acousticNodes;
export type AcousticPhase = keyof typeof acousticPhases;
export const acousticWindowSeconds = 5;
export const acousticSummaryVersion = 1;

const acquisitionTimeFormat = new Intl.DateTimeFormat("en-PH", {
  timeZone: "Asia/Manila", dateStyle: "medium", timeStyle: "short",
});

const acquisitionTickFormat = new Intl.DateTimeFormat("en-PH", {
  timeZone: "Asia/Manila", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});

export function acquisitionTimestamp(value?: string | number | null, compact = false) {
  const time = typeof value === "string" ? Date.parse(value) : value;
  return time != null && Number.isFinite(time)
    ? (compact ? acquisitionTickFormat : acquisitionTimeFormat).format(time)
    : "Unavailable";
}

export function formatAcousticNumber(value: number | null | undefined, digits = 3) {
  return value == null || !Number.isFinite(value) ? "Unavailable" : value.toFixed(digits);
}

export interface RecordingWindow {
  window_index: number;
  phase: AcousticPhase;
  sampled_at: string;
}

export interface AcousticWindowSummary {
  phase: AcousticPhase;
  window_index: number;
  node_number: AcousticNode;
  sample_rate_hz: number;
  raw_envelope: [number, number][];
  filtered_envelope: [number, number][];
  spectrum: {
    points: [number, number][];
    peaks: [number, number][];
    resolution_hz: number;
    bucket_hz: number;
    nyquist_hz: number;
    bandpass_hz: [number, number];
  };
  metrics: {
    sampled_at: string;
    adc_resolution_bits: number;
    sample_count: number;
    duration_seconds: number;
    raw_rms: number;
    filtered_rms: number;
    dominant_hz: number | null;
    centroid_hz: number | null;
    bandwidth_hz: number | null;
    spectral_entropy: number | null;
    clipped_sample_fraction: number;
  };
  processed_at: string;
  schema_version: number;
}

export function parseAcousticSelection(params: URLSearchParams) {
  const event = params.get("event");
  const node = params.get("node");
  const phase = params.get("phase");
  const window = params.get("window");
  if (!event || !/^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(event)
      || (node !== "1" && node !== "2")) return null;
  const selection = { event, node: node === "1" ? 1 as const : 2 as const };
  if (phase === null && window === null) return { ...selection, window: null, phase: null };
  if (phase !== "baseline" && phase !== "feeding" && phase !== "observation") return null;
  if (window === null || !/^(?:0|[1-9]\d{0,3})$/.test(window)) return null;
  return { ...selection, phase, window: Number(window) };
}

export function recordingPhase(
  windowIndex: number,
  baselineSeconds: number,
  feedingSeconds: number,
  observationSeconds: number,
): AcousticPhase | null {
  const durations = [baselineSeconds, feedingSeconds, observationSeconds];
  if (!Number.isInteger(windowIndex) || windowIndex < 0 || durations.some(
    (seconds) => !Number.isInteger(seconds) || seconds <= 0 || seconds % acousticWindowSeconds !== 0,
  )) return null;
  const start = windowIndex * acousticWindowSeconds;
  if (start < baselineSeconds) return "baseline";
  if (start < baselineSeconds + feedingSeconds) return "feeding";
  if (start < baselineSeconds + feedingSeconds + observationSeconds) return "observation";
  return null;
}
