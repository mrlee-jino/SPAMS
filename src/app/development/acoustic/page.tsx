"use client";

import { useState } from "react";
import { Badge, Panel } from "@/components/ui";
import {
  parseAcousticDemoResponse, responseClasses, responseLabels,
  type AcousticDemoEvent,
} from "@/lib/dashboard";

function timestamp(value?: string | null) {
  if (!value) return "Unavailable";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Invalid timestamp" : date.toLocaleString();
}

function number(value?: number) {
  return value == null || !Number.isFinite(value) ? "Unavailable" : value.toFixed(3);
}

export default function GeneratedAcousticDemoPage() {
  const [token, setToken] = useState("");
  const [events, setEvents] = useState<AcousticDemoEvent[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function loadResults(event?: React.FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    setLoading(true);
    setError("");
    try {
      const response = await fetch("/api/development/acoustic", {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.error ?? "Demo records could not be loaded.");
      setEvents(parseAcousticDemoResponse(body));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Demo records could not be loaded.");
      setEvents([]);
    } finally {
      setLoading(false);
    }
  }

  const latest = events.find((item) => item.acoustic_processing_results?.length);
  const result = latest?.acoustic_processing_results?.[0];
  const feeding = result?.node_features.feeding;
  const reference = result?.node_features.reference;

  return (
    <main className="development-demo">
      <header className="development-demo-heading">
        <div>
          <span className="eyebrow">PRIVATE DEVELOPMENT VIEW</span>
          <h1>Generated waveform processing</h1>
          <p>Generated ADC records and experimental synthetic-only predictions; not validated field results.</p>
        </div>
        <Badge tone="amber">Experimental demo</Badge>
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
        <button type="submit" disabled={loading}>{loading ? "Loading" : "Load generated results"}</button>
      </form>
      {error && <p className="development-demo-error" role="alert">{error}</p>}
      {result ? (
        <>
          <div className="development-demo-grid">
            <Panel title="Latest experimental classification" subtitle={`${latest.event_id} · ${timestamp(latest.started_at)}`}>
              <div className="research-status-row">
                <strong>{result.predicted_response}</strong>
                <Badge tone="amber">Synthetic-only model</Badge>
              </div>
              <p className="research-prose">Model {result.model_version} · processed {timestamp(result.processing_timestamp)}</p>
              <p className="research-prose">Signal status: {result.signal_quality_status} · event status: {latest.processing_status}</p>
            </Panel>
            <Panel title="Uncalibrated class scores" subtitle={result.score_kind}>
              <dl className="research-vote-list">
                {responseClasses.map((category) => {
                  const score = result.class_scores[responseLabels[category]];
                  return (
                    <div key={category}>
                      <dt>{responseLabels[category]}</dt>
                      <dd>
                        <meter min={0} max={1} value={Number.isFinite(score) ? score : 0} />
                        {Number.isFinite(score) ? `${(score * 100).toFixed(1)}%` : "Unavailable"}
                      </dd>
                    </div>
                  );
                })}
              </dl>
            </Panel>
          </div>
          <Panel title="Paired acoustic activity" subtitle="RMS is normalized full-scale amplitude; frequency is Hz; transient rate is detections/min.">
            <div className="research-table-wrap">
              <table className="research-table">
                <thead><tr><th>Measurement</th><th>Feeding zone</th><th>Reference zone</th></tr></thead>
                <tbody>
                  {([
                    ["Acoustic RMS", "rms"],
                    ["Dominant frequency (Hz)", "dominant_hz"],
                    ["Detected events/min", "detected_events_per_min"],
                    ["Baseline contrast (dB)", "baseline_contrast_db"],
                  ] as const).map(([label, key]) => (
                    <tr key={key}>
                      <th scope="row">{label}</th>
                      <td>{number(feeding?.[key])}</td>
                      <td>{number(reference?.[key])}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="research-prose">{result.feature_mapping_status}</p>
          </Panel>
        </>
      ) : <Panel title="Latest generated event">{events.length ? "No completed prediction is available." : "Authenticate to view generated acquisition records."}</Panel>}
      <Panel title="Generated event history" subtitle="Generated records are isolated from the public research dashboard.">
        <div className="research-table-wrap">
          <table className="research-table">
            <thead><tr><th>Event</th><th>Origin</th><th>Processing</th><th>Predicted response</th><th>Model status</th></tr></thead>
            <tbody>
              {events.map((item) => {
                const prediction = item.acoustic_processing_results?.[0];
                return (
                  <tr key={item.id}>
                    <th scope="row">{item.event_id}</th>
                    <td><Badge tone="blue">Generated ADC</Badge></td>
                    <td>{item.processing_status}</td>
                    <td>{prediction?.predicted_response ?? "Unavailable"}</td>
                    <td>{prediction?.deployment_status ?? "No result"}</td>
                  </tr>
                );
              })}
              {!events.length && <tr><td colSpan={5}>No generated events loaded.</td></tr>}
            </tbody>
          </table>
        </div>
      </Panel>
    </main>
  );
}
