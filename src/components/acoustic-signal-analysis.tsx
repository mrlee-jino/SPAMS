"use client";

import { useEffect, useState } from "react";
import {
  Area, AreaChart, CartesianGrid, Line, LineChart, ReferenceArea, ReferenceDot, ReferenceLine,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { Panel } from "@/components/ui";
import {
  acousticNodes, acousticPhases, acousticWindowSeconds, acquisitionTimestamp, formatAcousticNumber,
  type AcousticNode, type AcousticPhase, type AcousticWindowSummary, type RecordingWindow,
} from "@/lib/acoustic-signal";
import type { AcousticDemoEvent } from "@/lib/dashboard";

const endpoint = "/api/development/acoustic/signal";
const tick = { fill: "#aab8c7", fontSize: 10 };
const grid = "#253342";

function useAcousticRequest<T>(url: string | null, token: string) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<{ key: string; data?: T; error?: string }>();
  const key = url ? `${attempt} ${url}` : null;

  useEffect(() => {
    if (!url || !key) return;
    const controller = new AbortController();
    const load = async () => {
      try {
        const response = await fetch(url, {
          headers: { Authorization: `Bearer ${token}` },
          cache: "no-store",
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(20000)]),
        });
        const body = await response.json();
        if (!response.ok) throw new Error(body.error ?? "Acoustic recording data could not be loaded.");
        if (!controller.signal.aborted) setResult({ key, data: body });
      } catch (reason) {
        if (!controller.signal.aborted) {
          setResult({
            key,
            error: reason instanceof Error ? reason.message : "Acoustic recording data could not be loaded.",
          });
        }
      }
    };
    void load();
    return () => controller.abort();
  }, [key, token, url]);

  return {
    data: result?.key === key ? result?.data : undefined,
    error: result?.key === key ? result?.error : undefined,
    loading: key !== null && result?.key !== key,
    retry: () => setAttempt((current) => current + 1),
  };
}

function RecordingError({ error, retry }: { error: string; retry: () => void }) {
  return (
    <div className="research-error" role="alert">
      <span>{error}</span>
      <button type="button" className="development-demo-select-button" onClick={retry}>Retry</button>
    </div>
  );
}

function EnvelopeChart({ envelope, duration, color, filtered }: {
  envelope: AcousticWindowSummary["raw_envelope"];
  duration: number;
  color: string;
  filtered: boolean;
}) {
  const bucketSeconds = duration / envelope.length;
  const points = envelope.map((amplitude, index) => ({
    time: index * bucketSeconds, start: index * bucketSeconds,
    end: (index + 1) * bucketSeconds, amplitude,
  }));
  const last = points.at(-1);
  if (last) points.push({ ...last, time: duration });

  return (
    <div className="development-demo-chart acoustic-signal-chart">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={points} margin={{ left: 12, right: 15, top: 12, bottom: 24 }}>
          <CartesianGrid stroke={grid} strokeDasharray="3 5" vertical={false} />
          <XAxis dataKey="time" type="number" domain={[0, duration]} tick={tick}
            ticks={[0, 1, 2, 3, 4, 5]} label={{ value: "Time (s)", position: "bottom", fill: tick.fill, fontSize: 11 }} />
          <YAxis tick={tick} width={54} tickFormatter={(value: number) => value.toFixed(3)}
            label={{ value: filtered ? "Filtered amplitude" : "Normalized amplitude", angle: -90, position: "insideLeft", fill: tick.fill, fontSize: 11 }} />
          <Tooltip content={({ active, payload }) => {
            const point = payload?.[0]?.payload as (typeof points)[number] | undefined;
            return active && point ? (
              <div className="acoustic-tooltip">
                <strong>{point.start.toFixed(2)}–{point.end.toFixed(2)} s</strong>
                <span>Min {point.amplitude[0].toFixed(5)} · Max {point.amplitude[1].toFixed(5)}</span>
              </div>
            ) : null;
          }} />
          <Area type="stepAfter" dataKey="amplitude" stroke={color} fill={color} fillOpacity={0.36}
            isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

function SpectrumChart({ spectrum, dominant, color }: {
  spectrum: AcousticWindowSummary["spectrum"];
  dominant: number | null;
  color: string;
}) {
  const points = spectrum.points.map(([frequency, magnitude]) => ({ frequency, magnitude }));
  const [low, high] = spectrum.bandpass_hz;
  return (
    <>
      <div className="development-demo-chart acoustic-signal-chart">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={points} margin={{ left: 12, right: 22, top: 12, bottom: 24 }}>
            <CartesianGrid stroke={grid} strokeDasharray="3 5" vertical={false} />
            <XAxis type="number" dataKey="frequency" domain={[0, spectrum.nyquist_hz]} tick={tick}
              tickFormatter={(value: number) => value.toLocaleString("en-PH")}
              label={{ value: "Frequency (Hz)", position: "bottom", fill: tick.fill, fontSize: 11 }} />
            <YAxis tick={tick} width={56} tickFormatter={(value: number) => value.toExponential(1)}
              label={{ value: "Spectral magnitude", angle: -90, position: "insideLeft", fill: tick.fill, fontSize: 11 }} />
            <ReferenceArea x1={low} x2={high} fill="#73b8fa" fillOpacity={0.12} />
            {dominant !== null && <ReferenceLine x={dominant} stroke="#e9b764" strokeDasharray="4 3" />}
            {spectrum.peaks.map(([frequency, magnitude]) => (
              <ReferenceDot key={frequency} x={frequency} y={magnitude} r={3} fill="#e9b764" stroke="#142132" />
            ))}
            <Tooltip content={({ active, payload }) => {
              const point = payload?.[0]?.payload as (typeof points)[number] | undefined;
              return active && point ? (
                <div className="acoustic-tooltip">
                  <strong>{point.frequency.toFixed(1)} Hz</strong>
                  <span>Magnitude {point.magnitude.toExponential(3)}</span>
                </div>
              ) : null;
            }} />
            <Line dataKey="magnitude" stroke={color} strokeWidth={1.5} dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <ul className="acoustic-chart-legend" aria-label="Spectrum markers">
        <li><i style={{ background: "#73b8fa" }} />Passband {low.toLocaleString("en-PH")}–{high.toLocaleString("en-PH")} Hz</li>
        {dominant !== null && <li><i style={{ background: "#e9b764" }} />Dominant {dominant.toFixed(1)} Hz</li>}
        <li>Nyquist {spectrum.nyquist_hz.toLocaleString("en-PH")} Hz</li>
      </ul>
      {spectrum.peaks.length > 0 && (
        <p className="research-prose">
          Strongest peaks · {spectrum.peaks.map(([hz, magnitude]) => `${hz.toFixed(1)} Hz (${magnitude.toExponential(2)})`).join(", ")}
        </p>
      )}
      <p className="research-prose">
        Hann-windowed, single-sided peak amplitude. FFT resolution {spectrum.resolution_hz.toFixed(1)} Hz. The chart retains the strongest bin in each {spectrum.bucket_hz} Hz interval.
      </p>
    </>
  );
}

function SignalCharts({ summary, event }: { summary: AcousticWindowSummary; event: AcousticDemoEvent }) {
  const metrics = summary.metrics;
  const node = acousticNodes[summary.node_number];
  const recording = `${event.event_id} · ${node.label} · Window ${summary.window_index}`;
  const [low, high] = summary.spectrum.bandpass_hz;

  const metricRows = [
    ["Sampling Rate", `${summary.sample_rate_hz.toLocaleString("en-PH")} Hz`],
    ["ADC Resolution", `${metrics.adc_resolution_bits}-bit`],
    ["Sample Count", metrics.sample_count.toLocaleString("en-PH")],
    ["Recording Duration", `${metrics.duration_seconds.toFixed(1)} s`],
    ["Normalized Raw RMS", formatAcousticNumber(metrics.raw_rms, 5)],
    ["Filtered RMS", formatAcousticNumber(metrics.filtered_rms, 5)],
    ["Dominant Frequency", metrics.dominant_hz === null ? "Unavailable" : `${metrics.dominant_hz.toFixed(1)} Hz`],
    ["Spectral Centroid", metrics.centroid_hz === null ? "Unavailable" : `${metrics.centroid_hz.toFixed(1)} Hz`],
    ["Spectral Bandwidth", metrics.bandwidth_hz === null ? "Unavailable" : `${metrics.bandwidth_hz.toFixed(1)} Hz`],
    ["Spectral Entropy", formatAcousticNumber(metrics.spectral_entropy, 4)],
    ["Clipped Sample Fraction", `${(metrics.clipped_sample_fraction * 100).toFixed(3)}%`],
  ];

  return (
    <>
      <div className="development-demo-chart-grid">
        <Panel title="Normalized Raw Waveform" subtitle={recording}>
          <EnvelopeChart envelope={summary.raw_envelope} duration={metrics.duration_seconds} color={node.color} filtered={false} />
        </Panel>
        <Panel title="Filtered Waveform" subtitle={`${recording} · ${low.toLocaleString("en-PH")}–${high.toLocaleString("en-PH")} Hz`}>
          <EnvelopeChart envelope={summary.filtered_envelope} duration={metrics.duration_seconds} color={node.color} filtered />
        </Panel>
      </div>
      <Panel title="FFT Magnitude Spectrum" subtitle={`${recording} · Filtered waveform`}>
        <SpectrumChart spectrum={summary.spectrum} dominant={metrics.dominant_hz} color={node.color} />
      </Panel>
      <Panel title="Recording Window Metrics" subtitle={`${acousticPhases[summary.phase]} · ${acquisitionTimestamp(metrics.sampled_at)} PHT`}>
        <dl className="research-definition-list">
          {metricRows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
        </dl>
      </Panel>
    </>
  );
}

export function AcousticSignalAnalysis({ token, events, event, onSelectEvent }: {
  token: string;
  events: AcousticDemoEvent[];
  event?: AcousticDemoEvent;
  onSelectEvent: (id: string) => void;
}) {
  const [node, setNode] = useState<AcousticNode>(1);
  const [phase, setPhase] = useState<AcousticPhase>("baseline");
  const [windowIndex, setWindowIndex] = useState<number>();
  const selection = event ? new URLSearchParams({ event: event.id, node: String(node) }) : null;
  const list = useAcousticRequest<{ windows: RecordingWindow[] }>(selection ? `${endpoint}?${selection}` : null, token);
  const options = list.data?.windows.filter((window) => window.phase === phase) ?? [];
  const activeWindow = options.find((window) => window.window_index === windowIndex) ?? options[0];

  if (activeWindow && selection) {
    selection.set("phase", activeWindow.phase);
    selection.set("window", String(activeWindow.window_index));
  }
  const signal = useAcousticRequest<{ summary: AcousticWindowSummary | null }>(
    selection && activeWindow ? `${endpoint}?${selection}` : null, token,
  );

  return (
    <section aria-labelledby="acoustic-signal-heading">
      <h2 className="development-demo-section-title" id="acoustic-signal-heading">Acoustic Signal Analysis</h2>
      <Panel title="Acoustic Recording" subtitle="Select a five-second window from a completed acquisition event.">
        {event ? (
          <div className="acoustic-signal-controls">
            <label className="development-demo-event-select">
              Feeding Event
              <select value={event.id} onChange={(change) => onSelectEvent(change.target.value)}>
                {events.map((item) => (
                  <option key={item.id} value={item.id}>{item.event_id} · {acquisitionTimestamp(item.started_at)}</option>
                ))}
              </select>
            </label>
            <label className="development-demo-event-select">
              Monitoring Node
              <select value={node} onChange={(change) => setNode(change.target.value === "2" ? 2 : 1)}>
                <option value={1}>{acousticNodes[1].label}</option>
                <option value={2}>{acousticNodes[2].label}</option>
              </select>
            </label>
            <label className="development-demo-event-select">
              Recording Phase
              <select value={phase} onChange={(change) => {
                setPhase(change.target.value as AcousticPhase);
                setWindowIndex(undefined);
              }}>
                {Object.entries(acousticPhases).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            </label>
            <label className="development-demo-event-select">
              Recording Window
              <select value={activeWindow?.window_index ?? ""} disabled={!activeWindow}
                onChange={(change) => setWindowIndex(Number(change.target.value))}>
                {!activeWindow && <option value="">{list.loading ? "Loading…" : "No windows available"}</option>}
                {options.map((window) => {
                  const start = window.window_index * acousticWindowSeconds;
                  return <option key={window.window_index} value={window.window_index}>Window {window.window_index} · {start}–{start + acousticWindowSeconds} s</option>;
                })}
              </select>
            </label>
          </div>
        ) : <p className="research-empty">No completed acoustic recordings are available.</p>}
        {list.loading && <p className="research-loading" role="status">Loading recording windows…</p>}
        {list.error && <RecordingError error={list.error} retry={list.retry} />}
        {list.data && !options.length && <p className="research-empty" role="status">No recordings are available for this node and phase.</p>}
        {signal.loading && <p className="research-loading" role="status">Loading waveform and spectrum…</p>}
        {signal.error && <RecordingError error={signal.error} retry={signal.retry} />}
        {signal.data?.summary === null && <p className="research-empty" role="status">The visualization summary for this recording window is not available yet.</p>}
      </Panel>
      {event && signal.data?.summary && <SignalCharts summary={signal.data.summary} event={event} />}
    </section>
  );
}
