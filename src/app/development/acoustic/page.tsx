"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import {
  Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer,
  Scatter, ScatterChart, Tooltip, XAxis, YAxis,
} from "recharts";
import { AcousticSignalAnalysis } from "@/components/acoustic-signal-analysis";
import { PublicAcousticExamples } from "@/components/public-acoustic-examples";
import { Panel } from "@/components/ui";
import { acousticNodes, acquisitionTimestamp, formatAcousticNumber } from "@/lib/acoustic-signal";
import {
  completedAcousticDemoResult, parseAcousticDemoResponse, parsePublicAcousticDemoResponse,
  responseClasses, responseLabels, type AcousticDemoEvent, type AcousticDemoResult,
  type PublicAcousticExample,
} from "@/lib/dashboard";

const classColors: Record<AcousticDemoResult["predicted_response"], string> = {
  "No Detectable Response": "#8b9bad",
  "Weak Response": "#73b8fa",
  "Moderate Response": "#e9b764",
  "Strong Response": "#39d3b5",
};
const classes = responseClasses.map((category) => responseLabels[category]);
const shortClasses = ["No Detectable", "Weak", "Moderate", "Strong"];
const statusLabels: Record<string, string> = {
  pending: "Pending",
  processing: "Processing",
  completed: "Completed",
  failed: "Failed",
  incomplete: "Incomplete",
  complete: "Complete",
  uploading: "Uploading",
  usable_generated: "Usable Signal",
  usable_generated_demo: "Usable Signal",
};
const processingStates = ["pending", "processing", "completed", "failed", "incomplete"] as const;
const chartTick = { fill: "#aab8c7", fontSize: 10 };
const tooltipStyle = { background: "#142132", border: "1px solid #334455", color: "#e6edf5" };
const percent = new Intl.NumberFormat("en-PH", { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2 });

const acousticMetrics = [
  { label: "RMS", key: "rms", difference: "delta_rms", unit: "Normalized amplitude", digits: 5 },
  { label: "Dominant frequency", key: "dominant_hz", unit: "Hz", digits: 1 },
  { label: "Spectral centroid", key: "centroid_hz", difference: "delta_centroid_hz", unit: "Hz", digits: 1 },
  { label: "Spectral bandwidth", key: "bandwidth_hz", unit: "Hz", digits: 1 },
  { label: "Spectral entropy", key: "spectral_entropy", difference: "delta_spectral_entropy", unit: "Unitless", digits: 4 },
  { label: "Detected acoustic events per minute", key: "detected_events_per_min", difference: "delta_detected_events_per_min", unit: "Events/min", digits: 2 },
  { label: "Baseline contrast", key: "baseline_contrast_db", difference: "delta_baseline_contrast_db", unit: "dB", digits: 2 },
] as const;

function statusLabel(status?: string) {
  return statusLabels[status ?? ""] ?? "Unavailable";
}

function ModelVersion({ version }: { version: string }) {
  return <span title={version} aria-label={version}>{version.split("-").at(-1)}</span>;
}

function Classification({ value }: { value: AcousticDemoResult["predicted_response"] }) {
  return <span className="acoustic-category" style={{ color: classColors[value] }}>{value}</span>;
}

function clippingFraction(result: AcousticDemoResult, role: "feeding" | "reference") {
  const value = result.signal_quality[role]?.clipped_sample_fraction;
  return typeof value === "number" ? percent.format(value) : "Unavailable";
}

function EventDetails({ event, events, onSelect }: {
  event: AcousticDemoEvent;
  events: AcousticDemoEvent[];
  onSelect: (id: string) => void;
}) {
  const result = completedAcousticDemoResult(event);
  return (
    <Panel title="Acquisition Event Details" action={(
      <label className="development-demo-event-select">
        Acquisition Event
        <select value={event.id} onChange={(change) => onSelect(change.target.value)}>
          {events.map((item) => (
            <option key={item.id} value={item.id}>{item.event_id} · {acquisitionTimestamp(item.started_at)}</option>
          ))}
        </select>
      </label>
    )}>
      <dl className="research-definition-list">
        <div><dt>Started (PHT)</dt><dd>{acquisitionTimestamp(event.started_at)}</dd></div>
        <div><dt>Upload Status</dt><dd>{statusLabel(event.upload_status)}</dd></div>
        <div><dt>Processing Status</dt><dd>{statusLabel(event.processing_status)}</dd></div>
        <div><dt>Signal Quality</dt><dd>{statusLabel(result?.signal_quality_status)}</dd></div>
        <div><dt>Feeding Response</dt><dd>{result ? <Classification value={result.predicted_response} /> : "Unavailable"}</dd></div>
      </dl>
      {(event.processing_error || event.upload_error) && (
        <p className="development-demo-error" role="status">{event.processing_error ?? event.upload_error}</p>
      )}
      {result ? (
        <>
          <h3 className="development-demo-subheading">Two-Node Sensor Fusion</h3>
          <div className="research-table-wrap" tabIndex={0} role="region" aria-label="Two-node acoustic feature comparison">
            <table className="research-table">
              <thead><tr>
                <th scope="col">Acoustic Feature</th>
                <th scope="col">{acousticNodes[1].label}</th>
                <th scope="col">{acousticNodes[2].label}</th>
                <th scope="col">Difference (Node 1 − Node 2)</th>
                <th scope="col">Unit</th>
              </tr></thead>
              <tbody>
                {acousticMetrics.map((metric) => (
                  <tr key={metric.key}>
                    <th scope="row">{metric.label}</th>
                    <td>{formatAcousticNumber(result.node_features.feeding[metric.key], metric.digits)}</td>
                    <td>{formatAcousticNumber(result.node_features.reference[metric.key], metric.digits)}</td>
                    <td>{"difference" in metric ? formatAcousticNumber(result.features[metric.difference], metric.digits) : "—"}</td>
                    <td>{metric.unit}</td>
                  </tr>
                ))}
                <tr>
                  <th scope="row">Clipped sample fraction</th>
                  <td>{clippingFraction(result, "feeding")}</td>
                  <td>{clippingFraction(result, "reference")}</td>
                  <td>—</td>
                  <td>%</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="research-prose">The difference column shows stored Random Forest input features.</p>
        </>
      ) : <p className="research-empty">Processed results are unavailable for this acquisition event.</p>}
    </Panel>
  );
}

function HistoricalCharts({ items }: { items: { event: AcousticDemoEvent; result: AcousticDemoResult }[] }) {
  const rows = items.map(({ event, result }) => ({
    eventId: event.event_id,
    time: Date.parse(event.started_at),
    category: result.predicted_response,
    responseIndex: classes.indexOf(result.predicted_response),
    feedingRms: result.node_features.feeding.rms ?? null,
    referenceRms: result.node_features.reference.rms ?? null,
    feedingActivity: result.node_features.feeding.detected_events_per_min ?? null,
    referenceActivity: result.node_features.reference.detected_events_per_min ?? null,
  }));
  const counts = classes.map((category, index) => ({
    category: shortClasses[index],
    fullCategory: category,
    count: rows.filter((row) => row.category === category).length,
    fill: classColors[category],
  }));

  const timeAxis = () => (
    <XAxis dataKey="time" type="number" scale="time" domain={["dataMin", "dataMax"]}
      ticks={rows.map((row) => row.time)} minTickGap={20} tick={chartTick}
      tickFormatter={(value: number) => acquisitionTimestamp(value, true)} />
  );

  return rows.length ? (
    <div className="development-demo-chart-grid">
      <Panel title="Feeding Response History" subtitle="Acquisition timestamps in Philippine local time">
        <div className="development-demo-chart">
          <ResponsiveContainer width="100%" height="100%">
            <ScatterChart margin={{ top: 12, right: 20, bottom: 4, left: 4 }}>
              <CartesianGrid stroke="#253342" strokeDasharray="3 5" vertical={false} />
              {timeAxis()}
              <YAxis dataKey="responseIndex" type="number" domain={[-0.3, 3.3]} ticks={[0, 1, 2, 3]}
                tickFormatter={(index: number) => shortClasses[index] ?? ""} tick={chartTick} width={78} />
              <Tooltip content={({ active, payload }) => {
                const row = payload?.[0]?.payload as (typeof rows)[number] | undefined;
                return active && row ? (
                  <div className="acoustic-tooltip">
                    <strong>{row.eventId}</strong>
                    <span>{acquisitionTimestamp(row.time)} PHT</span>
                    <Classification value={row.category} />
                  </div>
                ) : null;
              }} />
              <Scatter data={rows} isAnimationActive={false}>
                {rows.map((row) => <Cell key={row.eventId} fill={classColors[row.category]} />)}
              </Scatter>
            </ScatterChart>
          </ResponsiveContainer>
        </div>
      </Panel>

      <Panel title="Classification Distribution" subtitle="Completed acquisition events">
        <div className="development-demo-chart">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={counts} layout="vertical" margin={{ top: 8, right: 20, bottom: 4, left: 4 }}>
              <CartesianGrid stroke="#253342" strokeDasharray="3 5" horizontal={false} />
              <XAxis type="number" allowDecimals={false} tick={chartTick} />
              <YAxis type="category" dataKey="category" tick={chartTick} width={78} />
              <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "#223244" }}
                labelFormatter={(label, payload) => payload?.[0]?.payload?.fullCategory ?? label} />
              <Bar dataKey="count" name="Events" maxBarSize={24} isAnimationActive={false}>
                {counts.map((row) => <Cell key={row.category} fill={row.fill} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Panel>

      {([
        { title: "Paired-Node RMS Trend", unit: "Normalized amplitude", feeding: "feedingRms", reference: "referenceRms" },
        { title: "Paired-Node Acoustic Activity", unit: "Detected acoustic events per minute", feeding: "feedingActivity", reference: "referenceActivity" },
      ] as const).map((chart) => (
        <Panel title={chart.title} subtitle={chart.unit} key={chart.feeding}>
          <ul className="acoustic-chart-legend" aria-label="Monitoring nodes">
            {Object.values(acousticNodes).map((node) => (
              <li key={node.label}><i style={{ background: node.color }} />{node.label}</li>
            ))}
          </ul>
          <div className="development-demo-chart">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={rows} margin={{ top: 10, right: 22, bottom: 4, left: 4 }}>
                <CartesianGrid stroke="#253342" strokeDasharray="3 5" vertical={false} />
                {timeAxis()}
                <YAxis domain={[0, "auto"]} tick={chartTick} width={54} />
                <Tooltip contentStyle={tooltipStyle} labelFormatter={(value) => acquisitionTimestamp(Number(value))}
                  formatter={(value) => typeof value === "number" ? formatAcousticNumber(value, chart.feeding === "feedingRms" ? 5 : 2) : "Unavailable"} />
                <Line dataKey={chart.feeding} name={acousticNodes[1].label} stroke={acousticNodes[1].color}
                  dot={{ r: 3 }} connectNulls={false} isAnimationActive={false} />
                <Line dataKey={chart.reference} name={acousticNodes[2].label} stroke={acousticNodes[2].color}
                  dot={{ r: 3 }} connectNulls={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Panel>
      ))}
    </div>
  ) : <p className="research-empty">Historical charts will appear after an acquisition event is processed.</p>;
}

export default function AcousticMonitoringPage() {
  const [publicExamples, setPublicExamples] = useState<PublicAcousticExample[] | null>(null);
  const [publicError, setPublicError] = useState("");
  const [publicLoading, setPublicLoading] = useState(true);
  const [publicRefresh, setPublicRefresh] = useState(0);
  const [token, setToken] = useState("");
  const [loaded, setLoaded] = useState<{ events: AcousticDemoEvent[]; token: string; revision: number }>();
  const [selectedEventId, setSelectedEventId] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    async function loadPublicResults() {
      setPublicLoading(true);
      setPublicError("");
      try {
        const response = await fetch("/api/development/acoustic/public", {
          cache: "no-store",
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(15000)]),
        });
        const body: unknown = await response.json();
        if (!response.ok) {
          throw new Error("Public acoustic demo results could not be loaded.");
        }
        const events = parsePublicAcousticDemoResponse(body);
        if (active) setPublicExamples(events);
      } catch (reason) {
        if (active) {
          setPublicError(
            reason instanceof Error ? reason.message : "Public acoustic demo results could not be loaded.",
          );
        }
      } finally {
        if (active) setPublicLoading(false);
      }
    }
    void loadPublicResults();
    return () => {
      active = false;
      controller.abort();
    };
  }, [publicRefresh]);

  async function loadResults(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      const response = await fetch("/api/development/acoustic", {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
        signal: AbortSignal.timeout(20000),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.error ?? "Acquisition results could not be loaded.");
      const events = parseAcousticDemoResponse(body).sort((a, b) => Date.parse(a.started_at) - Date.parse(b.started_at));
      setLoaded((previous) => ({ events, token, revision: (previous?.revision ?? 0) + 1 }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Acquisition results could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  const events = loaded?.events ?? [];
  const completed = events.flatMap((event) => {
    const result = completedAcousticDemoResult(event);
    return result ? [{ event, result }] : [];
  });
  const latest = completed.at(-1);
  const lastProcessed = completed.reduce<AcousticDemoResult | undefined>((last, { result }) => (
    !last || Date.parse(result.processing_timestamp) > Date.parse(last.processing_timestamp) ? result : last
  ), undefined);
  const selected = events.find((event) => event.id === selectedEventId) ?? latest?.event ?? events[0];
  const signalEvent = completed.find(({ event }) => event.id === selected?.id)?.event ?? latest?.event;

  return (
    <main className="development-demo">
      <header className="development-demo-heading">
        <h1>Acoustic Monitoring and Processing</h1>
        <Link className="research-inline-link" href="/">Back to Research Dashboard</Link>
      </header>
      <section aria-labelledby="public-demo-results-title">
        <div className="development-demo-public-header">
          <div>
            <h2 id="public-demo-results-title">Public Demo Results</h2>
            <p>Generated recordings with experimental, uncalibrated scores. These are not field-validated classifications.</p>
          </div>
          <button type="button" className="development-demo-select-button" disabled={publicLoading}
            onClick={() => setPublicRefresh((revision) => revision + 1)}>
            {publicLoading ? "Refreshing…" : "Refresh Public Results"}
          </button>
        </div>
        {publicError && <div className="research-error" role="alert"><strong>{publicError}</strong></div>}
        {publicLoading && !publicExamples && <p className="research-loading" role="status">Loading public demo results…</p>}
        {!publicLoading && !publicError && publicExamples?.length === 0 && (
          <p className="research-empty">No completed public demo recordings are available.</p>
        )}
        {publicExamples && publicExamples.length > 0 && (
          <>
            <div className="development-demo-grid">
              <PublicAcousticExamples records={publicExamples} view="overview" />
              <PublicAcousticExamples records={publicExamples} view="scores" />
            </div>
            <PublicAcousticExamples records={publicExamples} view="acoustic" />
            <PublicAcousticExamples records={publicExamples} view="history" />
          </>
        )}
      </section>

      <details className="development-demo-private">
        <summary>Private processing and waveform diagnostics (access token required)</summary>
        <form className="development-demo-auth" onSubmit={loadResults}>
          <label>
            Access Token
            <input type="password" autoComplete="off" value={token} onChange={(event) => setToken(event.target.value)} required />
          </label>
          <button type="submit" disabled={loading}>{loading ? "Loading…" : loaded ? "Refresh Diagnostics" : "Load Diagnostics"}</button>
        </form>
        {error && <div className="research-error" role="alert"><strong>{error}</strong></div>}
        {loading && !events.length && <p className="research-loading" role="status">Loading acquisition records…</p>}
        {!loading && !events.length && !error && (
          <p className="research-empty">{loaded ? "No acquisition events are available." : "Enter the access token to view private processing diagnostics."}</p>
        )}
        {loaded && selected && (
          <>
          <section aria-label="Processing Status">
            <h2 className="development-demo-section-title">Processing Status</h2>
            <div className="development-demo-status-grid">
              {processingStates.map((status) => (
                <article className="development-demo-status-card" key={status}>
                  <span>{statusLabel(status)}</span>
                  <strong>{events.filter((event) => event.processing_status === status).length}</strong>
                </article>
              ))}
            </div>
          </section>

          <div className="development-demo-grid">
            <Panel title="Latest Feeding Response Classification" subtitle={latest
              ? `${latest.event.event_id} · ${acquisitionTimestamp(latest.event.started_at)} PHT`
              : undefined}>
              {latest ? (
                <>
                  <p className="acoustic-latest-class"><Classification value={latest.result.predicted_response} /></p>
                  <dl className="research-definition-list">
                    <div><dt>Processing Status</dt><dd>{statusLabel(latest.event.processing_status)}</dd></div>
                    <div><dt>Signal Quality</dt><dd>{statusLabel(latest.result.signal_quality_status)}</dd></div>
                    <div><dt>Model Version</dt><dd><ModelVersion version={latest.result.model_version} /></dd></div>
                    <div><dt>Processed (PHT)</dt><dd>{acquisitionTimestamp(latest.result.processing_timestamp)}</dd></div>
                  </dl>
                </>
              ) : <p className="research-empty">No completed classification is available.</p>}
            </Panel>
            <Panel title="Feeding Response Class Scores" subtitle="Uncalibrated Random Forest class scores for the latest event">
              {latest ? (
                <div className="development-demo-score-list">
                  {classes.map((category) => {
                    const score = latest.result.class_scores[category];
                    return (
                      <div className="development-demo-score-row" key={category}>
                        <Classification value={category} />
                        <div className="development-demo-score-track" aria-hidden="true">
                          <i style={{ width: `${score * 100}%`, background: classColors[category] }} />
                        </div>
                        <strong>{percent.format(score)}</strong>
                      </div>
                    );
                  })}
                </div>
              ) : <p className="research-empty">Class scores are unavailable.</p>}
            </Panel>
          </div>

          <Panel title="Dataset and Model Information">
            <dl className="research-definition-list">
              <div><dt>Acquisition Provenance</dt><dd>Generated ADC recordings</dd></div>
              <div><dt>Model</dt><dd>Random Forest Classifier</dd></div>
              <div><dt>Model Provenance</dt><dd>Synthetic-only V2 training</dd></div>
              <div><dt>Validation Status</dt><dd>Synthetic holdout evaluated. Field validation pending.</dd></div>
              <div><dt>Model Configuration</dt><dd>200 decision trees · 42 input features</dd></div>
              {latest && <div><dt>Model Version</dt><dd><ModelVersion version={latest.result.model_version} /></dd></div>}
            </dl>
          </Panel>

          <EventDetails event={selected} events={events} onSelect={setSelectedEventId} />
          <AcousticSignalAnalysis key={loaded.revision} token={loaded.token} events={completed.map(({ event }) => event)}
            event={signalEvent} onSelectEvent={setSelectedEventId} />

          <section aria-labelledby="acoustic-history-title">
            <h2 className="development-demo-section-title" id="acoustic-history-title">Historical Analysis</h2>
            <HistoricalCharts items={completed} />
          </section>

          <Panel title="Feeding Event History" subtitle="Acquisition and processing timestamps in Philippine local time">
            {lastProcessed && <p className="research-prose">Last successful processing · {acquisitionTimestamp(lastProcessed.processing_timestamp)} PHT</p>}
            <div className="research-table-wrap" tabIndex={0} role="region" aria-label="Feeding Event History">
              <table className="research-table">
                <thead><tr>
                  <th scope="col">Acquisition Event</th><th scope="col">Started</th><th scope="col">Processing Status</th>
                  <th scope="col">Feeding Response</th><th scope="col">Model Version</th>
                  <th scope="col">Processed</th><th scope="col">Details</th>
                </tr></thead>
                <tbody>
                  {events.map((event) => {
                    const result = completedAcousticDemoResult(event);
                    return (
                      <tr key={event.id}>
                        <th scope="row">{event.event_id}</th><td>{acquisitionTimestamp(event.started_at)}</td>
                        <td>{statusLabel(event.processing_status)}</td>
                        <td>{result ? <Classification value={result.predicted_response} /> : "Unavailable"}</td>
                        <td>{result ? <ModelVersion version={result.model_version} /> : "Unavailable"}</td>
                        <td>{acquisitionTimestamp(result?.processing_timestamp)}</td>
                        <td><button type="button" className="development-demo-select-button"
                          aria-label={`Inspect ${event.event_id}`} onClick={() => setSelectedEventId(event.id)}>Inspect</button></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Panel>
        </>
        )}
      </details>
    </main>
  );
}
