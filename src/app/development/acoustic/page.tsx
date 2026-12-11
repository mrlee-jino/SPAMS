"use client";

import Link from "next/link";
import { useMemo, useState, type FormEvent } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge, Panel } from "@/components/ui";
import {
  completedAcousticDemoResult, parseAcousticDemoResponse, responseClasses, responseLabels,
  type AcousticDemoEvent,
} from "@/lib/dashboard";

const acousticMetrics = [
  { label: "Acoustic RMS", key: "rms", unit: "normalized amplitude", digits: 5 },
  { label: "Dominant frequency", key: "dominant_hz", unit: "Hz", digits: 1 },
  { label: "Spectral centroid", key: "centroid_hz", unit: "Hz", digits: 1 },
  { label: "Spectral bandwidth", key: "bandwidth_hz", unit: "Hz", digits: 1 },
  { label: "Spectral entropy", key: "spectral_entropy", unit: "unitless", digits: 4 },
  { label: "Detected acoustic events", key: "detected_events_per_min", unit: "events/min", digits: 2 },
  { label: "Baseline contrast", key: "baseline_contrast_db", unit: "dB", digits: 2 },
] as const;

const fusionDifferences = [
  { label: "RMS difference", key: "delta_rms", unit: "normalized amplitude" },
  { label: "Spectral centroid difference", key: "delta_centroid_hz", unit: "Hz" },
  { label: "Spectral entropy difference", key: "delta_spectral_entropy", unit: "unitless" },
  { label: "Detected-event difference", key: "delta_detected_events_per_min", unit: "events/min" },
  { label: "Baseline contrast difference", key: "delta_baseline_contrast_db", unit: "dB" },
] as const;

const classColors = ["#8b9bad", "#73b8fa", "#e9b764", "#39d3b5"];

function timestamp(value?: string | null) {
  if (!value) return "Unavailable";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Invalid timestamp"
    : date.toLocaleString("en-PH", {
        timeZone: "Asia/Manila",
        dateStyle: "medium",
        timeStyle: "short",
      });
}

function formatNumber(value: number | null | undefined, digits = 3) {
  return value == null || !Number.isFinite(value)
    ? "Unavailable"
    : value.toFixed(digits);
}

function predictionIndex(value: string) {
  return responseClasses.findIndex(
    (category) => responseLabels[category] === value,
  );
}

export default function GeneratedAcousticDemoPage() {
  const [token, setToken] = useState("");
  const [events, setEvents] = useState<AcousticDemoEvent[]>([]);
  const [selectedEventId, setSelectedEventId] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function loadResults(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    setLoading(true);
    setError("");
    try {
      const response = await fetch("/api/development/acoustic", {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
        signal: AbortSignal.timeout(20000),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.error ?? "Demo records could not be loaded.");
      const parsedEvents = parseAcousticDemoResponse(body);
      setEvents(parsedEvents);
      setSelectedEventId((current) =>
        parsedEvents.some((item) => item.id === current)
          ? current
          : parsedEvents[0]?.id ?? "",
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Demo records could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  const selectedEvent =
    events.find((item) => item.id === selectedEventId) ?? events[0];
  const selectedResult = selectedEvent
    ? completedAcousticDemoResult(selectedEvent)
    : undefined;
  const completedEvents = useMemo(
    () =>
      events
        .filter(
          (item) =>
            item.processing_status === "completed" &&
            item.acoustic_processing_results?.length,
        )
        .slice()
        .sort(
          (a, b) => Date.parse(a.started_at) - Date.parse(b.started_at),
        ),
    [events],
  );
  const latestCompleted = completedEvents[completedEvents.length - 1];
  const latestResult = latestCompleted?.acoustic_processing_results?.[0];
  const processingCounts = useMemo(
    () => ({
      pending: events.filter((item) => item.processing_status === "pending").length,
      processing: events.filter((item) => item.processing_status === "processing").length,
      completed: events.filter((item) => item.processing_status === "completed").length,
      failed: events.filter((item) => item.processing_status === "failed").length,
      incomplete: events.filter((item) => item.processing_status === "incomplete").length,
    }),
    [events],
  );
  const lastProcessed = useMemo(
    () =>
      events
        .flatMap((item) =>
          (item.acoustic_processing_results ?? []).map((result) => ({
            event: item,
            result,
          })),
        )
        .filter(({ event, result }) =>
          event.processing_status === "completed" &&
          Number.isFinite(Date.parse(result.processing_timestamp)),
        )
        .sort(
          (a, b) =>
            Date.parse(b.result.processing_timestamp) -
            Date.parse(a.result.processing_timestamp),
        )[0],
    [events],
  );
  const chartRows = useMemo(
    () =>
      completedEvents.map((item) => {
        const result = item.acoustic_processing_results?.[0];
        const feeding = result?.node_features.feeding;
        const reference = result?.node_features.reference;
        return {
          eventId: item.event_id,
          startedAt: item.started_at,
          time: new Date(item.started_at).toLocaleDateString("en-PH", {
            timeZone: "Asia/Manila",
            month: "short",
            day: "numeric",
          }),
          responseIndex: predictionIndex(result?.predicted_response ?? ""),
          feedingRms: feeding?.rms ?? null,
          referenceRms: reference?.rms ?? null,
          feedingActivity: feeding?.detected_events_per_min ?? null,
          referenceActivity: reference?.detected_events_per_min ?? null,
        };
      }),
    [completedEvents],
  );
  const classificationCounts = useMemo(
    () =>
      responseClasses.map((category, index) => ({
        category: responseLabels[category],
        count: completedEvents.filter(
          (item) =>
            item.acoustic_processing_results?.[0]?.predicted_response ===
            responseLabels[category],
        ).length,
        fill: classColors[index],
      })),
    [completedEvents],
  );

  return (
    <main className="development-demo">
      <header className="development-demo-heading">
        <div>
          <span className="eyebrow">PRIVATE DEVELOPMENT VIEW · GENERATED ADC ONLY</span>
          <h1>Generated waveform processing</h1>
          <p>Generated inputs and synthetic-only model outputs; actual measurements and validated field predictions are not shown here.</p>
        </div>
        <div className="development-demo-heading-actions">
          <Badge tone="amber">Experimental demo</Badge>
          <Link className="research-inline-link" href="/">Back to research dashboard</Link>
        </div>
      </header>
      <form className="development-demo-auth" onSubmit={(event) => void loadResults(event)}>
        <label>
          Development access token
          <input
            type="password"
            autoComplete="off"
            value={token}
            onChange={(event) => setToken(event.target.value)}
            required
          />
        </label>
        <button type="submit" disabled={loading}>
          {loading ? "Loading" : events.length ? "Refresh generated results" : "Load generated results"}
        </button>
      </form>
      {error && (
        <div className="research-error" role="alert">
          <div>
            <strong>Generated results could not be refreshed</strong>
            <p>{error}</p>
          </div>
          {events.length > 0 && <span>Previously loaded records remain visible.</span>}
        </div>
      )}
      {loading && !events.length && (
        <p className="research-loading" role="status">Authenticating and loading generated records from Supabase…</p>
      )}
      {!loading && !events.length && !error && (
        <Panel title="Private generated-record access">
          <p className="research-empty">
            Enter the development access token to load generated acquisition records and processed results from Supabase.
          </p>
        </Panel>
      )}
      {events.length > 0 && (
        <>
          <p className="development-demo-provenance" role="note">
            This isolated view contains generated waveform measurements only; actual water-quality telemetry remains on the research dashboard. Missing results are unavailable, and no validated field prediction is published here. Model scores are uncalibrated experimental outputs—not validated confidence or field classifications.
          </p>
          <section aria-label="Processing status summary">
            <h2 className="development-demo-section-title">Processing status</h2>
            <div className="development-demo-status-grid">
              {([
                ["Pending", processingCounts.pending],
                ["Processing", processingCounts.processing],
                ["Completed", processingCounts.completed],
                ["Failed", processingCounts.failed],
                ["Incomplete", processingCounts.incomplete],
              ] as const).map(([label, count]) => (
                <article className="development-demo-status-card" key={label}>
                  <span>{label}</span>
                  <strong>{count}</strong>
                  <small>of {events.length} recent generated events</small>
                </article>
              ))}
            </div>
          </section>

          <div className="development-demo-grid">
            <Panel
              title="Latest experimental classification"
              subtitle={
                latestCompleted
                  ? `${latestCompleted.event_id} · ${timestamp(latestCompleted.started_at)}`
                  : "No completed generated prediction is available"
              }
            >
              {latestResult && latestCompleted ? (
                <>
              <div className="research-status-row">
                <strong>{latestResult.predicted_response}</strong>
                <Badge tone="amber">Synthetic-only model</Badge>
              </div>
                  <dl className="research-definition-list">
                    <div><dt>Event</dt><dd>{latestCompleted.event_id}</dd></div>
                    <div><dt>Processing status</dt><dd>{latestCompleted.processing_status}</dd></div>
                    <div><dt>Signal quality</dt><dd>{latestResult.signal_quality_status}</dd></div>
                    <div><dt>Model version</dt><dd>{latestResult.model_version}</dd></div>
                    <div><dt>Processing timestamp</dt><dd>{timestamp(latestResult.processing_timestamp)}</dd></div>
                  </dl>
                </>
              ) : (
                <p className="research-empty">
                  Predictions are unavailable until a complete event has been successfully processed.
                </p>
              )}
            </Panel>
            <Panel
              title="Latest Random Forest class scores"
              subtitle={
                latestResult
                  ? `${latestResult.score_kind} · not calibrated confidence`
                  : "Unavailable until a completed prediction exists"
              }
            >
              {latestResult ? (
                <div className="development-demo-score-list">
                  {responseClasses.map((category, index) => {
                    const score = latestResult.class_scores[responseLabels[category]];
                    return (
                      <div className="development-demo-score-row" key={category}>
                        <span>{responseLabels[category]}</span>
                        <div
                          className="development-demo-score-track"
                          aria-hidden="true"
                        >
                          <i style={{ width: `${score * 100}%`, background: classColors[index] }} />
                        </div>
                        <strong>{score.toFixed(3)}</strong>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="research-empty">No class scores are available.</p>
              )}
            </Panel>
          </div>

          <Panel
            title="Generated event detail"
            subtitle="Select an event to inspect its paired node features and stored fusion differences."
            action={(
              <label className="development-demo-event-select">
                Event
                <select
                  aria-label="Select generated event"
                  value={selectedEvent?.id ?? ""}
                  onChange={(event) => setSelectedEventId(event.target.value)}
                >
                  {events.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.event_id} · {item.processing_status}
                    </option>
                  ))}
                </select>
              </label>
            )}
          >
            {selectedEvent ? (
              <>
                <div className="development-demo-event-meta">
                  <span><strong>Event:</strong> {selectedEvent.event_id}</span>
                  <span><strong>Started:</strong> {timestamp(selectedEvent.started_at)}</span>
                  <span><strong>Upload:</strong> {selectedEvent.upload_status}</span>
                  <span><strong>Processing:</strong> {selectedEvent.processing_status}</span>
                  {selectedResult && (
                    <>
                      <span><strong>Signal quality:</strong> {selectedResult.signal_quality_status}</span>
                      <span><strong>Prediction:</strong> {selectedResult.predicted_response} · experimental</span>
                    </>
                  )}
                </div>
                {selectedEvent.processing_error && (
                  <p className="development-demo-error" role="status">
                    Processing detail: {selectedEvent.processing_error}
                  </p>
                )}
                {selectedEvent.upload_error && (
                  <p className="development-demo-error" role="status">
                    Upload detail: {selectedEvent.upload_error}
                  </p>
                )}
                {selectedResult ? (
                  <>
                    <div className="development-demo-grid">
                      {([
                        ["Feeding zone · Node 1", selectedResult.node_features.feeding, "feeding"],
                        ["Reference zone · Node 2", selectedResult.node_features.reference, "reference"],
                      ] as const).map(([title, features, role]) => (
                        <Panel
                          key={role}
                          title={title}
                          subtitle={`Signal quality: ${selectedResult.signal_quality_status}`}
                        >
                          <dl className="research-definition-list">
                            {acousticMetrics.map((metric) => (
                              <div key={metric.key}>
                                <dt>{metric.label} · {metric.unit}</dt>
                                <dd>{formatNumber(features[metric.key], metric.digits)}</dd>
                              </div>
                            ))}
                            <div>
                              <dt>Clipped sample fraction</dt>
                              <dd>
                                {formatNumber(
                                  typeof selectedResult.signal_quality[role]?.clipped_sample_fraction === "number"
                                    ? selectedResult.signal_quality[role].clipped_sample_fraction
                                    : null,
                                  5,
                                )}
                              </dd>
                            </div>
                          </dl>
                        </Panel>
                      ))}
                    </div>
                    <Panel
                      title="Two-node comparison and sensor fusion"
                      subtitle="Node values are separately extracted; stored deltas are feeding zone minus reference zone."
                    >
                      <div className="research-table-wrap">
                        <table className="research-table">
                          <thead>
                            <tr>
                              <th scope="col">Feature</th>
                              <th scope="col">Feeding zone</th>
                              <th scope="col">Reference zone</th>
                            </tr>
                          </thead>
                          <tbody>
                            {acousticMetrics.map((metric) => (
                              <tr key={metric.key}>
                                <th scope="row">{metric.label} ({metric.unit})</th>
                                <td>{formatNumber(selectedResult.node_features.feeding[metric.key], metric.digits)}</td>
                                <td>{formatNumber(selectedResult.node_features.reference[metric.key], metric.digits)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      <h3 className="development-demo-subheading">Available fused differences</h3>
                      <div className="research-table-wrap">
                        <table className="research-table">
                          <thead><tr><th scope="col">Difference</th><th scope="col">Feeding − reference</th></tr></thead>
                          <tbody>
                            {fusionDifferences.map((metric) => (
                              <tr key={metric.key}>
                                <th scope="row">{metric.label} ({metric.unit})</th>
                                <td>{formatNumber(selectedResult.features[metric.key])}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      <p className="research-prose">{selectedResult.feature_mapping_status}</p>
                    </Panel>
                  </>
                ) : (
                  <p className="research-empty">
                    Acoustic features and predictions are unavailable for this event because it has no processed result.
                  </p>
                )}
              </>
            ) : (
              <p className="research-empty">Select a generated acquisition event.</p>
            )}
          </Panel>

          <h2 className="development-demo-section-title">Historical analysis · Supabase results</h2>
          {completedEvents.length ? (
            <div className="development-demo-chart-grid">
              <Panel title="Feeding-response history" subtitle="Experimental categories by event timestamp; ordinal positions are for display only.">
                <div className="development-demo-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartRows}>
                      <CartesianGrid stroke="#253342" strokeDasharray="3 5" vertical={false} />
                      <XAxis dataKey="time" tick={{ fill: "#8191a6", fontSize: 9 }} minTickGap={25} />
                      <YAxis
                        domain={[0, 3]}
                        ticks={[0, 1, 2, 3]}
                        tickFormatter={(value: number) => {
                          const category = responseClasses[value];
                          return category ? responseLabels[category].replace(" Response", "") : "";
                        }}
                        tick={{ fill: "#8191a6", fontSize: 8 }}
                        width={92}
                      />
                      <Tooltip
                        labelFormatter={(_, payload) => payload?.[0]?.payload?.eventId ?? ""}
                        formatter={(value) => {
                          const category = responseClasses[Number(value)];
                          return [category ? responseLabels[category] : "Unavailable", "Experimental class"];
                        }}
                        contentStyle={{ background: "#142132", border: "1px solid #334455" }}
                      />
                      <Line
                        type="stepAfter"
                        dataKey="responseIndex"
                        stroke="#e9b764"
                        strokeWidth={2}
                        dot={{ r: 3 }}
                        isAnimationActive={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Panel>
              <Panel title="Classification distribution" subtitle="Counts among completed generated events returned by the API.">
                <div className="development-demo-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={classificationCounts} margin={{ left: 0, right: 12, bottom: 24 }}>
                      <CartesianGrid stroke="#253342" strokeDasharray="3 5" vertical={false} />
                      <XAxis dataKey="category" angle={-15} textAnchor="end" interval={0} tick={{ fill: "#8191a6", fontSize: 8 }} />
                      <YAxis allowDecimals={false} tick={{ fill: "#8191a6", fontSize: 9 }} />
                      <Tooltip contentStyle={{ background: "#142132", border: "1px solid #334455" }} />
                      <Bar dataKey="count" name="Generated events" radius={[4, 4, 0, 0]}>
                        {classificationCounts.map((entry) => <Cell key={entry.category} fill={entry.fill} />)}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Panel>
              <Panel title="Paired-node RMS trend" subtitle="Normalized full-scale amplitude · data from completed generated events.">
                <div className="development-demo-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartRows}>
                      <CartesianGrid stroke="#253342" strokeDasharray="3 5" vertical={false} />
                      <XAxis dataKey="time" tick={{ fill: "#8191a6", fontSize: 9 }} minTickGap={25} />
                      <YAxis domain={["auto", "auto"]} tick={{ fill: "#8191a6", fontSize: 9 }} />
                      <Tooltip labelFormatter={(_, payload) => payload?.[0]?.payload?.eventId ?? ""} contentStyle={{ background: "#142132", border: "1px solid #334455" }} />
                      <Line dataKey="feedingRms" name="Feeding zone" stroke="#39d3b5" dot={false} connectNulls={false} isAnimationActive={false} />
                      <Line dataKey="referenceRms" name="Reference zone" stroke="#73b8fa" dot={false} connectNulls={false} isAnimationActive={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Panel>
              <Panel title="Paired-node acoustic activity trend" subtitle="Detected acoustic events per minute · generated measurements only.">
                <div className="development-demo-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartRows}>
                      <CartesianGrid stroke="#253342" strokeDasharray="3 5" vertical={false} />
                      <XAxis dataKey="time" tick={{ fill: "#8191a6", fontSize: 9 }} minTickGap={25} />
                      <YAxis domain={["auto", "auto"]} tick={{ fill: "#8191a6", fontSize: 9 }} />
                      <Tooltip labelFormatter={(_, payload) => payload?.[0]?.payload?.eventId ?? ""} contentStyle={{ background: "#142132", border: "1px solid #334455" }} />
                      <Line dataKey="feedingActivity" name="Feeding zone" stroke="#39d3b5" dot={false} connectNulls={false} isAnimationActive={false} />
                      <Line dataKey="referenceActivity" name="Reference zone" stroke="#73b8fa" dot={false} connectNulls={false} isAnimationActive={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Panel>
            </div>
          ) : (
            <Panel title="Historical analysis">
              <p className="research-empty">No completed generated predictions are available for historical charts.</p>
            </Panel>
          )}

          <Panel
            title="Generated event history"
            subtitle={`Most recent ${events.length} generated events returned from Supabase; predictions remain experimental.`}
          >
            <p className="research-prose">
              Last successful processing: {lastProcessed ? `${timestamp(lastProcessed.result.processing_timestamp)} · ${lastProcessed.event.event_id}` : "Unavailable"}
            </p>
            <div className="research-table-wrap">
              <table className="research-table">
                <thead>
                  <tr>
                    <th scope="col">Event</th>
                    <th scope="col">Started</th>
                    <th scope="col">Origin</th>
                    <th scope="col">Processing</th>
                    <th scope="col">Prediction</th>
                    <th scope="col">Model version</th>
                    <th scope="col">Processing timestamp</th>
                    <th scope="col">Details</th>
                  </tr>
                </thead>
                <tbody>
                  {events.map((item) => {
                    const prediction = completedAcousticDemoResult(item);
                    return (
                      <tr key={item.id}>
                        <th scope="row">{item.event_id}</th>
                        <td>{timestamp(item.started_at)}</td>
                        <td><Badge tone="blue">Generated ADC</Badge></td>
                        <td>{item.processing_status}</td>
                        <td>{prediction?.predicted_response ?? "Unavailable"}</td>
                        <td>{prediction?.model_version ?? "Unavailable"}</td>
                        <td>{timestamp(prediction?.processing_timestamp)}</td>
                        <td>
                          <button
                            type="button"
                            className="development-demo-select-button"
                            aria-label={`Inspect ${item.event_id}`}
                            onClick={() => setSelectedEventId(item.id)}
                          >
                            Inspect
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Panel>
        </>
      )}
    </main>
  );
}
