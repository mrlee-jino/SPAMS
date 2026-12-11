import Link from "next/link";
import { acquisitionTimestamp, acousticNodes, formatAcousticNumber } from "@/lib/acoustic-signal";
import { responseClasses, responseLabels, type PublicAcousticExample } from "@/lib/dashboard";
import { Badge, Panel } from "./ui";

const scoreFormat = new Intl.NumberFormat("en-PH", {
  style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2,
});

type ExampleView = "overview" | "acoustic" | "history" | "scores";

const titles: Record<ExampleView, string> = {
  overview: "Latest acoustic acquisition",
  acoustic: "Recorded acoustic features",
  history: "Feeding response event history",
  scores: "Random Forest class scores",
};

export function PublicAcousticExamples({ records, view }: {
  records: PublicAcousticExample[] | null | undefined;
  view: ExampleView;
}) {
  const latest = records?.[0];
  if (!latest && view !== "acoustic") return null;

  return (
    <Panel title={titles[view]} className="public-acoustic-examples"
      subtitle={view === "scores" ? "Generated recordings · Uncalibrated class scores" : "Generated acquisition recordings"}
      action={<Badge tone="blue">Simulation</Badge>}>
      {!latest ? (
        <p className="research-empty">{records === null ? "Acoustic results are temporarily unavailable." : "No processed acoustic recordings are available."}</p>
      ) : view === "overview" ? (
        <>
          <p className="research-prose"><strong>{latest.predicted_response}</strong> · {acquisitionTimestamp(latest.started_at)} PHT</p>
          <dl className="research-definition-list">
            <div><dt>Feeding Zone RMS</dt><dd>{formatAcousticNumber(latest.feeding_rms, 5)}</dd></div>
            <div><dt>Reference Zone RMS</dt><dd>{formatAcousticNumber(latest.reference_rms, 5)}</dd></div>
          </dl>
          <Link className="research-inline-link" href="/acoustic">View acoustic recordings</Link>
        </>
      ) : view === "scores" ? (
        <>
          <p className="research-prose"><strong>{latest.predicted_response}</strong> · {latest.event_id} · {acquisitionTimestamp(latest.started_at)} PHT</p>
          <dl className="research-vote-list">
            {responseClasses.map((category) => {
              const label = responseLabels[category];
              const score = latest.class_scores[label];
              return (
                <div key={category}>
                  <dt>{label}</dt>
                  <dd><meter min={0} max={1} value={score} aria-label={label} />{scoreFormat.format(score)}</dd>
                </div>
              );
            })}
          </dl>
          <p className="research-prose">Model {latest.model_version}</p>
        </>
      ) : (
        <div className="research-table-wrap" tabIndex={0} role="region" aria-label={titles[view]}>
          <table className="research-table">
            <thead>
              <tr>
                <th scope="col">Acquisition event</th>
                <th scope="col">Recorded (PHT)</th>
                {view === "acoustic" ? (
                  <>
                    <th scope="col">{acousticNodes[1].label}</th>
                    <th scope="col">{acousticNodes[2].label}</th>
                  </>
                ) : (
                  <>
                    <th scope="col">Predicted response</th>
                    <th scope="col">Class score</th>
                    <th scope="col">Model version</th>
                  </>
                )}
              </tr>
            </thead>
            <tbody>
              {records?.map((record) => (
                <tr key={record.event_id}>
                  <th scope="row">{record.event_id}</th>
                  <td>{acquisitionTimestamp(record.started_at)}</td>
                  {view === "acoustic" ? (
                    <>
                      <td><AcousticFeatures rms={record.feeding_rms} dominant={record.feeding_dominant_hz} events={record.feeding_events_per_min} /></td>
                      <td><AcousticFeatures rms={record.reference_rms} dominant={record.reference_dominant_hz} events={record.reference_events_per_min} /></td>
                    </>
                  ) : (
                    <>
                      <td>{record.predicted_response}</td>
                      <td>{scoreFormat.format(record.class_scores[record.predicted_response])}</td>
                      <td>{record.model_version}</td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

function AcousticFeatures({ rms, dominant, events }: {
  rms: number | null;
  dominant: number | null;
  events: number | null;
}) {
  return (
    <dl className="public-acoustic-values">
      <div><dt>Normalized RMS</dt><dd>{formatAcousticNumber(rms, 5)}</dd></div>
      <div><dt>Dominant frequency</dt><dd>{dominant === null ? "Unavailable" : `${formatAcousticNumber(dominant, 1)} Hz`}</dd></div>
      <div><dt>Detected events/min</dt><dd>{formatAcousticNumber(events, 2)}</dd></div>
    </dl>
  );
}
