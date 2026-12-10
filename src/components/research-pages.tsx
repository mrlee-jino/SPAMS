import Link from "next/link";
import {
  Activity,
  AudioLines,
  BookOpen,
  BrainCircuit,
  ChartNoAxesCombined,
  ClipboardList,
  LayoutDashboard,
  Radio,
  Waves,
  type LucideIcon,
} from "lucide-react";
import {
  ageLabel, freshness, responseClasses, responseLabels,
  type DashboardSnapshot, type DeviceNode, type Observation, type FeedingPrediction,
} from "@/lib/dashboard";
import { Badge, Panel } from "./ui";
import { NodeHistory } from "./node-history";

export const researchNavigation = [
  { id: "overview", label: "Overview", href: "/", icon: LayoutDashboard },
  { id: "nodes", label: "Monitoring nodes", href: "/nodes", icon: Radio },
  { id: "water-quality", label: "Water quality", href: "/water-quality", icon: Activity },
  { id: "acoustic", label: "Acoustic monitoring", href: "/acoustic", icon: AudioLines },
  { id: "feeding-events", label: "Feeding events", href: "/feeding-events", icon: ClipboardList },
  { id: "classification", label: "Feeding classification", href: "/classification", icon: BrainCircuit },
  { id: "model-performance", label: "Model performance", href: "/model-performance", icon: ChartNoAxesCombined },
  { id: "field-results", label: "Field results", href: "/field-results", icon: Activity },
  { id: "about", label: "About the study", href: "/about", icon: BookOpen },
] as const satisfies readonly {
  id: string;
  label: string;
  href: string;
  icon: LucideIcon;
}[];

export type ResearchSection = (typeof researchNavigation)[number]["id"];

export function isResearchSection(value: string): value is ResearchSection {
  return researchNavigation.some((section) => section.id === value);
}

function formatValue(value: unknown, digits = 2): string {
  if (value === null || value === undefined) return "Unavailable";
  const parsed = typeof value === "number" ? value : Number(value);
  return Number.isFinite(parsed) ? parsed.toFixed(digits) : "Invalid reading";
}

function formatTimestamp(value: string | null | undefined): string {
  if (!value) return "No timestamp recorded";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Invalid timestamp"
    : date.toLocaleString("en-PH", { timeZone: "Asia/Manila", dateStyle: "medium", timeStyle: "short" });
}

function roleFor(node: DeviceNode): string {
  if (node.slot === 1) return "Node 1 · Feeding Zone";
  if (node.slot === 2) return "Node 2 · Reference Zone";
  return `Unassigned monitoring slot ${node.slot}`;
}

function orderedNodes(snapshot: DashboardSnapshot | null): DeviceNode[] {
  return (snapshot?.nodes ?? [])
    .filter((node) => node.slot === 1 || node.slot === 2)
    .slice()
    .sort((a, b) => a.slot - b.slot);
}

function latestFor(
  snapshot: DashboardSnapshot | null,
  nodeId: string,
): Observation | undefined {
  return snapshot?.latest.find((reading) => reading.node_id === nodeId);
}

function StatusBadge({ status }: { status: string }) {
  const tone =
    status === "online" || status === "healthy"
      ? "teal"
      : status === "stale" || status === "degraded"
        ? "amber"
        : "gray";
  return <Badge tone={tone}>{status}</Badge>;
}

function SourceLabel({ source }: { source?: string | null }) {
  if (!source) return <Badge tone="gray">Source unavailable</Badge>;
  return (
    <Badge tone={source === "hardware" ? "teal" : "blue"}>
      {source === "hardware" ? "Hardware" : "Simulated"}
    </Badge>
  );
}

function MissingData({ children }: { children: React.ReactNode }) {
  return <p className="research-empty">{children}</p>;
}

function NodeReadingTable({
  nodes,
  snapshot,
}: {
  nodes: DeviceNode[];
  snapshot: DashboardSnapshot | null;
}) {
  if (!nodes.length) {
    return (
      <MissingData>
        No monitoring nodes are registered. Node records are not created by
        this website.
      </MissingData>
    );
  }
  return (
    <div className="research-table-wrap">
      <table className="research-table">
        <thead>
          <tr>
            <th>Measurement</th>
            {nodes.map((node) => (
              <th key={node.id}>{roleFor(node)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {[
            {
              label: "Water temperature",
              unit: "°C",
              key: "temperature_c" as const,
              digits: 2,
            },
            { label: "pH", unit: "pH", key: "ph_value" as const, digits: 2 },
            {
              label: "Total dissolved solids",
              unit: "ppm",
              key: "tds_ppm" as const,
              digits: 1,
            },
            {
              label: "Turbidity sensor voltage",
              unit: "V",
              key: "turbidity_voltage" as const,
              digits: 3,
            },
            {
              label: "Database-reported turbidity",
              unit: "NTU · calibration unverified",
              key: "turbidity_ntu" as const,
              digits: 2,
            },
          ].map((measurement) => (
            <tr key={measurement.key}>
              <th scope="row">{measurement.label}</th>
              {nodes.map((node) => {
                const reading = latestFor(snapshot, node.id);
                const value = reading?.[measurement.key];
                return (
                  <td key={node.id}>
                    {formatValue(value, measurement.digits)}
                    {value !== null && value !== undefined && (
                      <small> {measurement.unit}</small>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
          <tr>
            <th scope="row">Latest sample</th>
            {nodes.map((node) => {
              const reading = latestFor(snapshot, node.id);
              return (
                <td key={node.id}>
                  {reading ? formatTimestamp(reading.sampled_at) : "Unavailable"}
                  <small className="research-source">
                    <SourceLabel source={reading?.source} />
                  </small>
                </td>
              );
            })}
          </tr>
        </tbody>
      </table>
    </div>
  );
}

function NodeCards({
  nodes,
  snapshot,
  now,
}: {
  nodes: DeviceNode[];
  snapshot: DashboardSnapshot | null;
  now: number;
}) {
  if (!nodes.length) {
    return (
      <MissingData>
        No monitoring nodes are available from the database.
      </MissingData>
    );
  }
  return (
    <div className="research-node-grid">
      {nodes.map((node) => {
        const reading = latestFor(snapshot, node.id);
        const status = freshness(reading?.sampled_at ?? null, now);
        return (
          <article className="research-node" key={node.id}>
            <div className="research-node-heading">
              <div>
                <span className="eyebrow">{roleFor(node)}</span>
                <h2>{node.label}</h2>
                <p>{node.position || "Position not recorded"}</p>
              </div>
              <StatusBadge status={status} />
            </div>
            <div className="research-node-details">
              <div>
                <span>Sensor health</span>
                {reading ? (
                  <StatusBadge status={reading.sensor_health} />
                ) : (
                  <strong>Unavailable</strong>
                )}
              </div>
              <div>
                <span>Last communication</span>
                <strong>{ageLabel(reading?.sampled_at ?? null, now)}</strong>
              </div>
              <div>
                <span>Last sample timestamp</span>
                <strong>{formatTimestamp(reading?.sampled_at)}</strong>
              </div>
              <div>
                <span>Data provenance</span>
                <SourceLabel source={reading?.source} />
              </div>
            </div>
            <div className="research-node-values">
              <div>
                <span>Temperature</span>
                <strong>{formatValue(reading?.temperature_c)} °C</strong>
              </div>
              <div>
                <span>pH</span>
                <strong>{formatValue(reading?.ph_value)}</strong>
              </div>
            </div>
            <Link className="research-inline-link" href={`/nodes/${node.id}`}>
              View node readings
            </Link>
          </article>
        );
      })}
    </div>
  );
}

function OverviewPage({
  snapshot,
  nodes,
  now,
  configured,
}: {
  snapshot: DashboardSnapshot | null;
  nodes: DeviceNode[];
  now: number;
  configured: boolean;
}) {
  const gateway = snapshot?.gateway;
  const gatewayStatus = gateway ? freshness(gateway.last_seen_at, now) : "offline";
  const collectedAt = (snapshot?.latest ?? [])
    .map((reading) => reading.sampled_at)
    .filter((time) => Number.isFinite(Date.parse(time)))
    .sort((a, b) => Date.parse(b) - Date.parse(a))[0];
  const recentActivity = (snapshot?.history ?? [])
    .filter((reading) => nodes.some((node) => node.id === reading.node_id))
    .slice()
    .sort((a, b) => Date.parse(b.sampled_at) - Date.parse(a.sampled_at))
    .slice(0, 5);

  return (
    <>
      <div className="research-summary-grid">
        <Panel title="Gateway status" subtitle="Shore-based ESP32">
          <div className="research-status-row">
            <span>ESP32 gateway</span>
            <StatusBadge status={gatewayStatus} />
          </div>
          <p>
            {gateway
              ? `Last communication: ${ageLabel(gateway.last_seen_at, now)}`
              : configured
                ? "No gateway record is available."
                : "Supabase is not configured; live status is unavailable."}
          </p>
        </Panel>
        <Panel title="Monitoring nodes">
          <div className="research-status-row">
            <span>Node 1 · Feeding Zone</span>
            <StatusBadge
              status={
                freshness(latestFor(snapshot, nodes.find((node) => node.slot === 1)?.id ?? "")?.sampled_at ?? null, now)
              }
            />
          </div>
          <div className="research-status-row">
            <span>Node 2 · Reference Zone</span>
            <StatusBadge
              status={
                freshness(latestFor(snapshot, nodes.find((node) => node.slot === 2)?.id ?? "")?.sampled_at ?? null, now)
              }
            />
          </div>
        </Panel>
        <Panel title="Latest data collection" subtitle="Timestamp from the newest node sample">
          <strong className="research-timestamp">
            {formatTimestamp(collectedAt)}
          </strong>
          <p>Database refresh: {snapshot ? ageLabel(snapshot.fetchedAt, now) : "Not available"}</p>
        </Panel>
      </div>

      <Panel title="Pond monitoring layout" subtitle="Study deployment at BFAR Kitcharao Technology Outreach Station">
        <div className="research-topology">
          <div className="research-topology-pond">
            <span><Radio size={18} aria-hidden="true" /> Node 1 · Feeding Zone</span>
            <span><Radio size={18} aria-hidden="true" /> Node 2 · Reference Zone</span>
          </div>
          <small>ESP-NOW ↓</small>
          <strong>Shore gateway</strong>
          <small>Wi-Fi ↓</small>
          <strong>Supabase · Research dashboard</strong>
        </div>
      </Panel>

      <Panel title="Latest water-quality readings" subtitle="Stored values by monitoring zone; missing measurements remain unavailable">
        <NodeReadingTable nodes={nodes} snapshot={snapshot} />
      </Panel>

      <div className="research-two-column">
        <Panel title="Latest feeding response" subtitle="Random Forest · Event-level sensor fusion">
          <LatestPrediction snapshot={snapshot} />
          <Link className="research-inline-link" href="/classification">
            Classification details
          </Link>
        </Panel>
        <Panel title="Recent monitoring activity" subtitle="Latest records returned by Supabase">
          {recentActivity.length ? (
            <ul className="research-activity">
              {recentActivity.map((reading) => {
                const node = nodes.find((item) => item.id === reading.node_id);
                return (
                  <li key={reading.id}>
                    <span className="activity-dot" />
                    <div>
                      <strong>{node ? roleFor(node) : "Monitoring node"}</strong>
                      <p>
                        Sample received · {formatTimestamp(reading.sampled_at)}
                      </p>
                    </div>
                    <SourceLabel source={reading.source} />
                  </li>
                );
              })}
            </ul>
          ) : (
            <MissingData>
              {configured
                ? "No monitoring activity has been recorded."
                : "Activity will appear when the public Supabase connection is configured."}
            </MissingData>
          )}
        </Panel>
      </div>

    </>
  );
}

function NodesPage({
  nodes,
  snapshot,
  now,
  selectedNodeId,
}: {
  nodes: DeviceNode[];
  snapshot: DashboardSnapshot | null;
  now: number;
  selectedNodeId?: string;
}) {
  const selectedNode = nodes.find((node) => node.id === selectedNodeId);
  return (
    <>
      <p className="research-intro">
        The gateway forwards measurements from two monitoring nodes. Its
        communication role is separate from the Feeding Zone and Reference
        Zone sensors.
      </p>
      <NodeCards nodes={nodes} snapshot={snapshot} now={now} />
      {selectedNode && (
        <Panel title={`${roleFor(selectedNode)} readings`} subtitle={selectedNode.position || "Position not recorded"}>
          <NodeReadingTable nodes={[selectedNode]} snapshot={snapshot} />
          <div className="research-note">
            <span>Last communication</span>
            <strong>
              {ageLabel(latestFor(snapshot, selectedNode.id)?.sampled_at ?? null, now)}
            </strong>
          </div>
        </Panel>
      )}
      {!selectedNode && selectedNodeId && (
        <Panel title="Node not found">
          <MissingData>
            This node ID is not present in the current database workspace.
          </MissingData>
        </Panel>
      )}
    </>
  );
}

function WaterQualityPage({
  nodes,
  snapshot,
}: {
  nodes: DeviceNode[];
  snapshot: DashboardSnapshot | null;
}) {
  return (
    <>
      <p className="research-intro">
        Measurements are shown exactly as stored by the telemetry schema.
        No missing values are filled with zero, and this page does not convert
        turbidity voltage into NTU.
      </p>
      <Panel title="Water-quality measurements" subtitle="Latest available sample for each node">
        <NodeReadingTable nodes={nodes} snapshot={snapshot} />
      </Panel>
      {nodes.map((node) => (
        <Panel key={node.id} title={roleFor(node)} subtitle={snapshot?.historyTruncated ? "Most recent available samples · history capped at 1,000 readings across both nodes" : "Recorded water-quality history"}>
          <NodeHistory observations={(snapshot?.history ?? []).filter((reading) => reading.node_id === node.id)} waterQualityOnly />
        </Panel>
      ))}
      <div className="research-note">
        <Waves aria-hidden="true" />
        <p>
          Turbidity is displayed as raw sensor voltage. If the database also
          contains a direct <code>turbidity_ntu</code> value, it is labeled as
          reported with calibration unverified; voltage is never treated as
          calibrated NTU.
        </p>
      </div>
    </>
  );
}

const plannedAcousticFeatures = [
  "Raw waveform acquisition and visualization",
  "RMS energy and zero-crossing rate",
  "Spectral centroid, bandwidth, roll-off, and dominant frequency",
  "Spectral entropy and MFCCs",
  "Event count and signal-to-noise ratio",
];

function AcousticPage({
  nodes,
  snapshot,
}: {
  nodes: DeviceNode[];
  snapshot: DashboardSnapshot | null;
}) {
  return (
    <>
      <div className="research-pending-banner">
        <AudioLines aria-hidden="true" />
        <div>
          <strong>Acoustic feature extraction is not implemented</strong>
          <p>
            The database can store scalar piezo ADC samples and a detection
            flag. These are not raw waveforms or extracted acoustic features.
          </p>
        </div>
        <Badge tone="amber">IN DEVELOPMENT</Badge>
      </div>
      <Panel title="Piezoelectric sensor telemetry" subtitle="Only actual scalar values already present in node telemetry are shown">
        <div className="research-table-wrap">
          <table className="research-table">
            <thead>
              <tr>
                <th>Monitoring node</th>
                <th>Raw ADC sample</th>
                <th>Detection flag</th>
                <th>Sample timestamp</th>
              </tr>
            </thead>
            <tbody>
              {nodes.map((node) => {
                const reading = latestFor(snapshot, node.id);
                return (
                  <tr key={node.id}>
                    <th scope="row">{roleFor(node)}</th>
                    <td>{formatValue(reading?.piezo_raw, 0)} ADC</td>
                    <td>
                      {reading?.piezo_detected == null
                        ? "Unavailable"
                        : reading.piezo_detected
                          ? "Detected"
                          : "Not detected"}
                    </td>
                    <td>{formatTimestamp(reading?.sampled_at)}</td>
                  </tr>
                );
              })}
              {!nodes.length && (
                <tr>
                  <td colSpan={4}>No monitoring nodes are registered.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Panel>
      <Panel title="Planned signal processing" subtitle="No measurements are generated for these features">
        <ul className="research-feature-list">
          {plannedAcousticFeatures.map((feature) => (
            <li key={feature}>
              <span className="planned-marker" />
              {feature}
            </li>
          ))}
        </ul>
      </Panel>
    </>
  );
}

function predictionStatus(snapshot: DashboardSnapshot | null) {
  if (!snapshot?.gateway) return "Select an available gateway to view saved classifications.";
  if (snapshot.feedingPredictions === null) return "Prediction storage could not be read.";
  return "No classified feeding events have been published for this gateway.";
}

function voteShare(result: FeedingPrediction, index: number) {
  const total = result.tree_votes.reduce((sum, votes) => sum + votes, 0);
  return result.tree_votes[index] / total;
}

function LatestPrediction({ snapshot }: { snapshot: DashboardSnapshot | null }) {
  const latest = snapshot?.feedingPredictions?.[0];
  if (!latest) return <MissingData>{predictionStatus(snapshot)}</MissingData>;
  return (
    <>
      <div className="research-status-row">
        <strong>{responseLabels[latest.response_class]}</strong>
        <Badge>{(100 * voteShare(latest, responseClasses.indexOf(latest.response_class))).toFixed(1)}% tree vote</Badge>
      </div>
      <p className="research-prose">Event {latest.event_id} ? {formatTimestamp(latest.event_at)}</p>
      <p className="research-prose">Model {latest.model_version} ? Published {formatTimestamp(latest.classified_at)}</p>
      <p className="research-prose">
        Observer consensus {latest.consensus_label ? responseLabels[latest.consensus_label] : "unavailable"}
      </p>
    </>
  );
}

function PredictionHistory({ snapshot }: { snapshot: DashboardSnapshot | null }) {
  const predictions = snapshot?.feedingPredictions;
  return (
    <Panel title="Feeding-event history" subtitle="Up to 100 published classifications for the selected gateway">
      {predictions?.length ? (
        <div className="research-table-wrap">
          <table className="research-table">
            <thead><tr>
              <th>Event</th><th>Event time (PHT)</th><th>Predicted response</th>
              <th>Observer consensus</th><th>Model version</th><th>Status</th>
            </tr></thead>
            <tbody>
              {predictions.map((result) => (
                <tr key={JSON.stringify([result.event_id, result.model_version])}>
                  <th scope="row">{result.event_id}</th>
                  <td>{formatTimestamp(result.event_at)}</td>
                  <td>{responseLabels[result.response_class]}</td>
                  <td>{result.consensus_label ? responseLabels[result.consensus_label] : "Unavailable"}</td>
                  <td>{result.model_version}</td>
                  <td><Badge>Classified</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <MissingData>{predictionStatus(snapshot)}</MissingData>}
    </Panel>
  );
}

function ClassificationPage({ snapshot }: { snapshot: DashboardSnapshot | null }) {
  const latest = snapshot?.feedingPredictions?.[0];
  return (
    <>
      <p className="research-intro">
        The study Random Forest combines paired acoustic features, Feeding Zone minus Reference Zone
        differences, water-quality measurements, and feeding context for each screened event.
      </p>
      <div className="research-two-column">
        <Panel title="Latest feeding response">
          <LatestPrediction snapshot={snapshot} />
        </Panel>
        <Panel title="Response classes" subtitle={latest ? "Individual tree vote shares for this event. Calibration was not evaluated." : undefined}>
          <dl className="research-vote-list">
            {responseClasses.map((responseClass, index) => (
              <div key={responseClass}>
                <dt>{responseLabels[responseClass]}</dt>
                {latest && (
                  <dd>
                    <meter min={0} max={1} value={voteShare(latest, index)} aria-label={responseLabels[responseClass]} />
                    {(100 * voteShare(latest, index)).toFixed(1)}%
                  </dd>
                )}
              </div>
            ))}
          </dl>
        </Panel>
      </div>
      <PredictionHistory snapshot={snapshot} />
    </>
  );
}

const modelSettings = [
  ["Classifier", "Random Forest Classifier"],
  ["Number of trees", "200"],
  ["Maximum depth", "Unlimited"],
  ["Minimum leaf size", "2"],
  ["Class weights", "Balanced"],
  ["Random seed", "42"],
  ["Training feeding events", "30"],
  ["Testing feeding events", "10"],
];

function ModelPerformancePage() {
  return (
    <>
      <div className="research-pending-banner">
        <ChartNoAxesCombined aria-hidden="true" />
        <div>
          <strong>Manuscript-reported evaluation</strong>
          <p>
            These are research results from the manuscript, not live dashboard
            metrics or independently verified production performance.
          </p>
        </div>
        <Badge tone="blue">RESEARCH REPORT</Badge>
      </div>
      <div className="research-metric-grid">
        <article>
          <span>Test accuracy</span>
          <strong>90.0%</strong>
          <small>9 of 10 test events · 95% Wilson interval 59.6–98.2%</small>
        </article>
        <article>
          <span>Test macro-F1</span>
          <strong>91.4%</strong>
          <small>Reported manuscript result</small>
        </article>
        <article>
          <span>Mean accuracy</span>
          <strong>66.3%</strong>
          <small>200 repeated runs · SD 13.7 percentage points</small>
        </article>
      </div>
      <Panel title="Reported model configuration" subtitle="As specified in the research manuscript">
        <dl className="research-definition-list">
          {modelSettings.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </Panel>
      <Panel title="Confusion matrix" subtitle="Manuscript Table 9 · Ten held-out feeding events">
        <div className="research-table-wrap">
          <table className="research-table">
            <thead><tr>
              <th>Actual / predicted</th>
              {["No Detectable", "Weak", "Moderate", "Strong"].map((label) => <th scope="col" key={label}>{label}</th>)}
            </tr></thead>
            <tbody>
              {[[1, 0, 0, 0], [0, 2, 0, 0], [0, 1, 3, 0], [0, 0, 0, 3]].map((row, index) => (
                <tr key={responseClasses[index]}>
                  <th scope="row">{responseLabels[responseClasses[index]]}</th>
                  {responseClasses.map((label, column) => <td key={label}>{row[column]}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
      <div className="research-caution">
        <strong>Interpret results cautiously</strong>
        <p>
          The dataset contains only 40 feeding events, and reported performance
          has limited evidence for generalization beyond the study conditions.
          These values are manuscript-reported and are not recalculated when
          the website loads.
        </p>
      </div>
    </>
  );
}

function FieldResultsPage() {
  return (
    <>
      <Panel title="Record delivery" subtitle="Manuscript Table 4 · First-pass results across ten test events">
        <dl className="research-definition-list">
          <div><dt>Acquired</dt><dd>930 / 1,000 expected (93.0%)</dd></div>
          <div><dt>Received by gateway</dt><dd>883 / 930 acquired (94.9%)</dd></div>
          <div><dt>Confirmed in cloud</dt><dd>844 / 883 received (95.6%)</dd></div>
          <div><dt>End-to-end delivery</dt><dd>844 / 1,000 expected (84.4%)</dd></div>
        </dl>
      </Panel>
      <Panel title="Sensor agreement" subtitle="Manuscript Table 6 · Mean absolute error against BFAR reference measurements">
        <div className="research-table-wrap">
          <table className="research-table">
            <thead><tr><th>Measurement</th><th>Feeding Zone</th><th>Reference Zone</th><th>Study tolerance</th></tr></thead>
            <tbody>
              {[
                ["Temperature (°C)", "0.18", "0.21", "±0.5"],
                ["pH", "0.08", "0.09", "±0.20"],
                ["Turbidity (NTU)", "0.78", "1.02", "±2"],
                ["TDS (ppm)", "4.80", "5.10", "±10"],
              ].map(([measurement, feeding, reference, tolerance]) => (
                <tr key={measurement}><th scope="row">{measurement}</th><td>{feeding}</td><td>{reference}</td><td>{tolerance}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
      <Panel title="Classification delivery" subtitle="Manuscript Table 7 · Ten eligible test events">
        <p className="research-prose">The model generated 10 classifications. Nine were stored and displayed. Mean classification time was 31.3 ms.</p>
      </Panel>
    </>
  );
}

function AboutPage() {
  return (
    <>
      <Panel title="Purpose of SPAMS" subtitle="Smart Pond Aqua-Quality Monitoring System">
        <p className="research-prose">
          SPAMS studies how water-quality context and piezoelectric recordings
          from two pond zones can be used to classify observable Nile tilapia
          feeding responses. The system is a research prototype; it does not
          diagnose fish health, disease, stress, or appetite.
        </p>
      </Panel>
      <Panel title="Two-node monitoring arrangement" subtitle="The ESP32 gateway is a separate communication component">
        <div className="research-two-column">
          <div className="research-zone">
            <Radio aria-hidden="true" />
            <div>
              <strong>Node 1 · Feeding Zone</strong>
              <p>Collects observations from the designated feeding area.</p>
            </div>
          </div>
          <div className="research-zone">
            <Radio aria-hidden="true" />
            <div>
              <strong>Node 2 · Reference Zone</strong>
              <p>Provides a separate reference recording location.</p>
            </div>
          </div>
        </div>
      </Panel>
      <Panel title="System architecture" subtitle="Current and planned processing boundary">
        <ol className="research-architecture-list">
          <li>ESP32 monitoring nodes with piezoelectric and water-quality sensors</li>
          <li>ESP32 gateway for communication; not counted as a monitoring node</li>
          <li>Supabase for storage and the Next.js website hosted on Vercel</li>
          <li>Python and scikit-learn Random Forest model developed and initially run on a laptop</li>
          <li>Future deployment target: Raspberry Pi inference</li>
        </ol>
        <p className="research-prose">
          The classification worker takes screened event-level features and
          publishes the response, tree votes, and model version to Supabase.
          The monitoring feed currently supplies scalar piezo readings.
        </p>
      </Panel>
      <Panel title="Research limitations" subtitle="Scope of interpretation">
        <ul className="research-feature-list">
          <li>Small feeding-event dataset limits generalizability.</li>
          <li>Manuscript metrics are not a live or independently verified production evaluation.</li>
          <li>Only observable feeding-response categories are classified.</li>
          <li>Acoustic signal processing and on-device deployment remain future work.</li>
        </ul>
      </Panel>
    </>
  );
}

export function ResearchPage({
  section,
  snapshot,
  now,
  configured,
  selectedNodeId,
}: {
  section: ResearchSection;
  snapshot: DashboardSnapshot | null;
  now: number;
  configured: boolean;
  selectedNodeId?: string;
}) {
  const nodes = orderedNodes(snapshot);
  switch (section) {
    case "overview":
      return (
        <OverviewPage
          snapshot={snapshot}
          nodes={nodes}
          now={now}
          configured={configured}
        />
      );
    case "nodes":
      return (
        <NodesPage
          nodes={nodes}
          snapshot={snapshot}
          now={now}
          selectedNodeId={selectedNodeId}
        />
      );
    case "water-quality":
      return <WaterQualityPage nodes={nodes} snapshot={snapshot} />;
    case "acoustic":
      return <AcousticPage nodes={nodes} snapshot={snapshot} />;
    case "feeding-events":
      return <PredictionHistory snapshot={snapshot} />;
    case "classification":
      return <ClassificationPage snapshot={snapshot} />;
    case "model-performance":
      return <ModelPerformancePage />;
    case "field-results":
      return <FieldResultsPage />;
    case "about":
      return <AboutPage />;
  }
}
