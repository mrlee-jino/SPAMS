"use client";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Waves,
  RefreshCw,
  ShieldCheck,
  Radio,
  Thermometer,
} from "lucide-react";
import { browserSupabase } from "@/lib/supabase/browser";
import {
  ageLabel,
  freshness,
  type DashboardSnapshot,
} from "@/lib/dashboard";
import { Badge, Panel } from "./ui";
import { LiveChart } from "./live-chart";
import { NodeHistory } from "./node-history";
import { TelemetryExport } from "./telemetry-export";
const tabs = [
  "Overview",
  "Nodes",
  "Analytics",
  "Predictions",
  "Alerts",
  "Settings",
] as const;
type Tab = (typeof tabs)[number];
export function LiveWorkspace() {
  const [tab, setTab] = useState<Tab>("Overview");
  const [snapshot, setSnapshot] = useState<DashboardSnapshot | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const [connection, setConnection] = useState("Connecting");
  const [clock, setClock] = useState(0);
  const [selection, setSelection] = useState({ pond: "", gateway: "" });
  const [nodeId, setNodeId] = useState<string | null>(null);
  const generation = useRef(0);
  const refresh = useCallback(async () => {
    const run = ++generation.current;
    setBusy(true);
    try {
      const params = new URLSearchParams();
      if (selection.pond) params.set("pond", selection.pond);
      if (selection.gateway) params.set("gateway", selection.gateway);
      const response = await fetch("/api/dashboard?" + params, {
        cache: "no-store",
        signal: AbortSignal.timeout(15000),
      });
      const result = await response.json();
      if (!response.ok)
        throw new Error(result.error ?? "Unable to load pond records.");
      if (run === generation.current) {
        setSnapshot(result as DashboardSnapshot);
        setError("");
        setClock(Date.now());
      }
    } catch (e) {
      if (run === generation.current)
        setError(e instanceof Error ? e.message : "Connection unavailable.");
    } finally {
      if (run === generation.current) setBusy(false);
    }
  }, [selection]);
  const invalidate = useCallback(() => {
    generation.current++;
  }, []);
  useEffect(() => {
    const initial = setTimeout(() => void refresh(), 0);
    const timer = setInterval(() => void refresh(), 30000);
    const tick = setInterval(() => setClock(Date.now()), 5000);
    const reconnect = () => void refresh();
    window.addEventListener("online", reconnect);
    return () => {
      invalidate();
      clearTimeout(initial);
      clearInterval(timer);
      clearInterval(tick);
      window.removeEventListener("online", reconnect);
    };
  }, [refresh, invalidate]);
  useEffect(() => {
    const supabase = browserSupabase();
    let debounce: ReturnType<typeof setTimeout> | undefined;
    const tables = [
      "gateways",
      "nodes",
      "node_telemetry",
      "gateway_telemetry",
      "acoustic_samples",
      "alerts",
      "forecasts",
    ];
    let channel = supabase.channel("public-pond-records");
    for (const table of tables)
      channel = channel.on(
        "postgres_changes",
        { event: "*", schema: "public", table },
        () => {
          clearTimeout(debounce);
          debounce = setTimeout(() => void refresh(), 500);
        },
      );
    channel.subscribe((status) =>
      setConnection(
        status === "SUBSCRIBED"
          ? "Connected"
          : status === "CHANNEL_ERROR" || status === "TIMED_OUT"
            ? "Disconnected · polling every 30s"
            : status === "CLOSED"
              ? "Disconnected"
              : "Connecting",
      ),
    );
    return () => {
      clearTimeout(debounce);
      void supabase.removeChannel(channel);
    };
  }, [refresh]);
  const now = clock;
  const gateway = snapshot?.gateway;
  const activeNode = snapshot?.nodes.find((n) => n.id === nodeId);
  const readings = useMemo(() => snapshot?.latest ?? [], [snapshot]);
  const freshReadings = readings.filter(
    (reading) => freshness(reading.sampled_at, now) === "online",
  );
  const temperatures = freshReadings
    .map((reading) => reading.temperature_c)
    .filter((value): value is number => value !== null);
  const meanTemperature = temperatures.length
    ? (
        temperatures.reduce((sum, value) => sum + Number(value), 0) /
        temperatures.length
      ).toFixed(1)
    : "—";
  const choose = (next: Tab) => {
    setTab(next);
    setNodeId(null);
  };
  return (
    <div className="live-shell">
      <header className="live-header">
        <Link className="live-brand" href="/">
          <Waves className="teal" /> SPAMS-S <small>PUBLIC MONITORING</small>
        </Link>
        <div className="live-actions">
          <Link href="/demo" className="text-link">
            Simulated preview
          </Link>
        </div>
      </header>
      <main className="live-main">
        <div className="page-heading">
          <div>
            <div className="eyebrow">PUBLIC · READ-ONLY MONITORING</div>
            <h1>{activeNode ? activeNode.label : tab}</h1>
            <p>{snapshot?.pond?.name ?? "Your research workspace"}</p>
          </div>
          <button onClick={() => void refresh()} disabled={busy}>
            <RefreshCw size={14} />
            {busy ? "Refreshing…" : "Refresh"}
          </button>
        </div>
        <div className="live-status">
          <span>
            <ShieldCheck size={14} /> Public data · controls disabled
          </span>
          <span>Realtime: {connection}</span>
          <span>
            {snapshot
              ? `Fetched ${ageLabel(snapshot.fetchedAt, now)}`
              : "Loading database records…"}
          </span>
        </div>
        {gateway?.data_source === "simulation" && (
          <div className="simulation-banner" role="status">
            <strong>Simulated gateway telemetry</strong>
            <span>
              These database records were generated by the software simulator,
              not measured by physical sensors.
            </span>
          </div>
        )}
        <nav className="live-tabs" aria-label="Public monitoring">
          {tabs.map((t) => (
            <button
              key={t}
              className={t === tab ? "selected" : ""}
              aria-current={t === tab ? "page" : undefined}
              onClick={() => choose(t)}
            >
              {t}
            </button>
          ))}
        </nav>
        {snapshot?.ponds.length ? (
          <div className="workspace-controls">
            <label>
              Pond
              <select
                value={snapshot.pond?.id ?? ""}
                onChange={(e) => {
                  setSnapshot(null);
                  setNodeId(null);
                  setSelection({ pond: e.target.value, gateway: "" });
                }}
              >
                {snapshot.ponds.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            {snapshot.gateways.length > 0 && (
              <label>
                Gateway
                <select
                  value={gateway?.id ?? ""}
                  onChange={(e) => {
                    setSnapshot(null);
                    setNodeId(null);
                    setSelection({
                      pond: snapshot.pond!.id,
                      gateway: e.target.value,
                    });
                  }}
                >
                  {snapshot.gateways.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
        ) : null}
        {error && (
          <div className="info-box" role="alert">
            <div>
              <strong>
                {snapshot
                  ? "Refresh failed · displayed records may be outdated"
                  : "Unable to load workspace"}
              </strong>
              <p>{error}</p>
              <button onClick={() => void refresh()}>Retry</button>
            </div>
          </div>
        )}
        {busy && !snapshot && !error && (
          <p className="empty" role="status">
            Loading public pond records…
          </p>
        )}
        {snapshot && !snapshot.pond && (
          <Panel
            title="No public pond registered yet"
            subtitle="No sign-in required"
          >
            <p className="empty">
              The project owner needs to provision a public pond. No simulated
              readings are substituted.
            </p>
          </Panel>
        )}
        {snapshot?.pond && !gateway && (
          <Panel title="No gateway registered">
            <p className="empty">
              Register the central gateway and its six stationary nodes using
              the provisioning instructions. No devices are created
              automatically.
            </p>
          </Panel>
        )}
        {gateway && snapshot && (
          <>
            {(tab === "Overview" || tab === "Nodes") && (
              <>
                <div className="metrics-grid">
                  {[
                    {
                      label: "Recent mean temperature",
                      value: meanTemperature,
                      unit: "°C",
                      icon: Thermometer,
                    },
                    {
                      label: "Recently reporting nodes",
                      value: String(freshReadings.length),
                      unit: `/ ${snapshot.nodes.length}`,
                      icon: Radio,
                    },
                    {
                      label: "Gateway last seen",
                      value: ageLabel(gateway.last_seen_at, now),
                      unit: "",
                      icon: ShieldCheck,
                    },
                  ].map((m) => (
                    <article className="metric" key={m.label}>
                      <div className="metric-top">
                        <span>{m.label}</span>
                        <m.icon size={17} className="teal" />
                      </div>
                      <div className="metric-value">
                        {m.value}
                        <small>{m.unit}</small>
                      </div>
                      <p>
                        {m.label === "Gateway last seen"
                          ? "Gateway heartbeat"
                          : "Based on samples ≤90 seconds old"}
                      </p>
                    </article>
                  ))}
                </div>
                <div className="nodes-grid">
                  {snapshot.nodes.map((n) => {
                    const reading = readings.find((t) => t.node_id === n.id);
                    const status = freshness(reading?.sampled_at ?? null, now);
                    return (
                      <button
                        className="node-card live-node"
                        key={n.id}
                        onClick={() => {
                          setNodeId(n.id);
                          setTab("Nodes");
                        }}
                      >
                        <div className="node-top">
                          <Radio className="teal" size={18} />
                          <div>
                            <h3>{n.label}</h3>
                            <p>{n.position}</p>
                          </div>
                          <Badge
                            tone={
                              status === "online"
                                ? "teal"
                                : status === "stale"
                                  ? "amber"
                                  : "gray"
                            }
                          >
                            {status}
                          </Badge>
                        </div>
                        <div className="node-readings">
                          <div>
                            <span>Temperature</span>
                            <strong>
                              {reading?.temperature_c ?? "—"}
                              <small> °C</small>
                            </strong>
                          </div>
                          <div>
                            <span>pH</span>
                            <strong>
                              {reading?.ph_value ?? "—"}
                            </strong>
                          </div>
                        </div>
                        <div className="node-footer">
                          <span>Sample {ageLabel(reading?.sampled_at ?? null, now)}</span>
                        </div>
                      </button>
                    );
                  })}
                </div>
                {!snapshot.nodes.length && (
                  <p className="empty">
                    No monitoring nodes have been registered.
                  </p>
                )}
                {activeNode && (
                  <Panel
                    title={`${activeNode.label} details`}
                    subtitle={`${activeNode.position} · node ${activeNode.slot}`}
                  >
                    {(() => {
                      const reading = readings.find(
                        (r) => r.node_id === activeNode.id,
                      );
                      return (
                        <>
                          <div className="node-readings">
                            {[
                              {
                                label: "Temperature",
                                value: reading?.temperature_c,
                                unit: "°C",
                              },
                              {
                                label: "pH",
                                value: reading?.ph_value,
                                unit: "",
                              },
                              {
                                label: "TDS",
                                value: reading?.tds_ppm,
                                unit: "ppm",
                              },
                              {
                                label: "Turbidity voltage",
                                value: reading?.turbidity_voltage,
                                unit: "V",
                              },
                              {
                                label: "Water level raw",
                                value: reading?.water_level_raw,
                                unit: "ADC",
                              },
                              {
                                label: "Vibration raw",
                                value: reading?.piezo_raw,
                                unit: "ADC",
                              },
                            ].map((measurement) => (
                              <div key={measurement.label}>
                                <span>{measurement.label}</span>
                                <strong>
                                  {measurement.value ?? "—"}
                                  {measurement.unit && (
                                    <small> {measurement.unit}</small>
                                  )}
                                </strong>
                              </div>
                            ))}
                            <div>
                              <span>Vibration detected</span>
                              <strong>
                                {reading?.piezo_detected == null
                                  ? "—"
                                  : reading.piezo_detected
                                    ? "Yes"
                                    : "No"}
                              </strong>
                            </div>
                          </div>
                          <p className="node-history-note">
                            Latest sample:{" "}
                            {reading
                              ? new Date(reading.sampled_at).toLocaleString(
                                  undefined,
                                  {
                                    dateStyle: "medium",
                                    timeStyle: "medium",
                                  },
                                )
                              : "No reading available"}
                          </p>
                        </>
                      );
                    })()}
                    <NodeHistory
                      observations={snapshot.history.filter(
                        (r) => r.node_id === activeNode.id,
                      )}
                    />
                  </Panel>
                )}
              </>
            )}
            {(tab === "Overview" || tab === "Analytics") && (
              <>
                <TelemetryExport gatewayId={gateway.id} />
                {snapshot.historyTruncated && (
                  <div className="info-box">
                    Showing only the latest 1,000 observations in the last 24
                    hours. Charts represent partial coverage; export or
                    paginated research queries are required for complete
                    analysis.
                  </div>
                )}
                <div className="main-grid equal">
                  <Panel
                    title="Water temperature"
                    subtitle="Database observations · last 24 hours"
                  >
                    <LiveChart now={now} observations={snapshot.history} />
                  </Panel>
                  <Panel
                    title="Water level"
                    subtitle="Database observations · last 24 hours"
                  >
                    <LiveChart
                      now={now}
                      observations={snapshot.history}
                      level
                    />
                  </Panel>
                </div>
              </>
            )}
            {tab === "Predictions" && (
              <Panel
                title="One-hour temperature forecast"
                subtitle="Stored model output · no synthetic fallback"
              >
                {snapshot.forecast ? (
                  <div className="prose">
                    <div className="forecast-number">
                      {Number(
                        snapshot.forecast.predicted_temperature_c,
                      ).toFixed(1)}
                      <span>°C</span>
                    </div>
                    <p>
                      Target:{" "}
                      {new Date(snapshot.forecast.target_at).toLocaleString()} ·{" "}
                      {Date.parse(snapshot.forecast.target_at) < now
                        ? "Past target — do not use as a current forecast"
                        : "Upcoming target"}
                    </p>
                    <p>
                      Model: {snapshot.forecast.model_version} ·{" "}
                      {snapshot.forecast.valid_nodes} valid nodes
                    </p>
                    <p>
                      Training:{" "}
                      {new Date(
                        snapshot.forecast.training_start,
                      ).toLocaleString()}{" "}
                      –{" "}
                      {new Date(
                        snapshot.forecast.training_end,
                      ).toLocaleString()}
                    </p>
                    <p>
                      Generated:{" "}
                      {new Date(
                        snapshot.forecast.generated_at,
                      ).toLocaleString()}
                      . Forecast accuracy requires field evaluation.
                    </p>
                    {snapshot.forecast.evaluation && (
                      <p>
                        Rolling evaluation:{" "}
                        {snapshot.forecast.evaluation.samples} holdouts.{" "}
                        {snapshot.forecast.evaluation.model &&
                        snapshot.forecast.evaluation.persistence
                          ? `Model MAE ${snapshot.forecast.evaluation.model.mae.toFixed(3)} °C, RMSE ${snapshot.forecast.evaluation.model.rmse.toFixed(3)} °C; persistence MAE ${snapshot.forecast.evaluation.persistence.mae.toFixed(3)} °C.`
                          : "Not enough historical holdouts for error metrics."}{" "}
                        Not independent field validation.
                      </p>
                    )}
                  </div>
                ) : (
                  <p className="empty">
                    No eligible forecast is stored yet. The processor needs six
                    consecutive completed hours with at least two healthy
                    temperature nodes per hour.
                  </p>
                )}
                <section className="forecast-explainer">
                  <h3>How the forecast works</h3>
                  <svg
                    className="forecast-example-chart"
                    viewBox="0 0 400 180"
                    role="img"
                    aria-labelledby="forecast-example-title forecast-example-description"
                  >
                    <title id="forecast-example-title">
                      Conceptual one-hour temperature forecast
                    </title>
                    <desc id="forecast-example-description">
                      A solid line represents historical measured hourly
                      temperatures. A dashed line represents an example
                      one-hour forecast. This diagram contains no pond readings.
                    </desc>
                    <path
                      d="M36 145H374M36 145V24"
                      fill="none"
                      stroke="#405164"
                    />
                    <path
                      d="M48 124C95 116 118 105 156 104S220 74 260 82"
                      fill="none"
                      stroke="#39d3b5"
                      strokeWidth="3"
                    />
                    <path
                      d="M260 82C300 71 326 58 362 43"
                      fill="none"
                      stroke="#79a8ff"
                      strokeDasharray="7 6"
                      strokeWidth="3"
                    />
                    <circle cx="260" cy="82" r="4" fill="#39d3b5" />
                    <text x="52" y="165" fill="#91a5b7" fontSize="11">
                      measured hours
                    </text>
                    <text x="282" y="165" fill="#91a5b7" fontSize="11">
                      next hour
                    </text>
                    <text x="42" y="18" fill="#91a5b7" fontSize="10">
                      temperature trend
                    </text>
                  </svg>
                  <div className="forecast-example-legend">
                    <span>
                      <i className="measured-key" /> Measured history
                    </span>
                    <span>
                      <i className="forecast-key" /> Forecast segment
                    </span>
                  </div>
                  <p>
                    Concept only—not pond readings or an active forecast. The
                    processor averages measured temperatures by completed hour
                    and extrapolates one hour from the latest six eligible
                    hourly means.
                  </p>
                </section>
              </Panel>
            )}
            {tab === "Alerts" && (
              <>
                <Panel
                  title="Connection health"
                  subtitle="Derived from latest sample timestamps"
                >
                  <div className="prose">
                    {snapshot.nodes
                      .filter(
                        (n) =>
                          freshness(
                            readings.find((r) => r.node_id === n.id)
                              ?.sampled_at ?? null,
                            now,
                          ) !== "online",
                      )
                      .map((n) => (
                        <p key={n.id}>
                          {n.label} ·{" "}
                          {freshness(
                            readings.find((r) => r.node_id === n.id)
                              ?.sampled_at ?? null,
                            now,
                          )}
                        </p>
                      ))}
                    <p>
                      Gateway: {freshness(gateway.last_seen_at, now)} ·{" "}
                      {ageLabel(gateway.last_seen_at, now)}
                    </p>
                  </div>
                </Panel>
                <Panel
                  title="Recorded alerts"
                  subtitle="Read-only database alert history"
                >
                  {snapshot.alerts.length ? (
                    snapshot.alerts.map((a) => (
                      <div className="detail-row" key={a.id}>
                        <span>
                          {a.title}
                          <p>
                            {new Date(a.opened_at).toLocaleString()} ·{" "}
                            {a.resolved_at ? "Resolved" : "Open"}
                          </p>
                        </span>
                        <Badge
                          tone={a.severity === "critical" ? "amber" : "blue"}
                        >
                          {a.severity}
                        </Badge>
                      </div>
                    ))
                  ) : (
                    <p className="empty">
                      No stored alerts. Rules are evaluated when the research
                      processor runs.
                    </p>
                  )}
                </Panel>
              </>
            )}
            {tab === "Settings" && (
              <Panel
                title="Workspace configuration"
                subtitle="Public read-only deployment information"
              >
                <div className="prose">
                  <p>Pond ID: {snapshot.pond?.id}</p>
                  <p>Gateway ID: {gateway.id}</p>
                  <p>
                    Hardware control:{" "}
                    {gateway.control_enabled
                      ? "Enabled by project owner"
                      : "Disabled by default"}
                  </p>
                  <p>
                    Public access: read-only PostgreSQL policies. No sign-in is
                    required.
                  </p>
                  <p>
                    Realtime: {connection}; HTTP refresh every 30 seconds and on
                    reconnect.
                  </p>
                  <p>
                    No service keys or device credentials are available in
                    browser code. Device provisioning and safety limits are
                    managed through the project’s secure administration
                    workflow.
                  </p>
                </div>
              </Panel>
            )}
          </>
        )}
        <footer className="footer">
          <span>
            <Waves size={14} />
            SPAMS-S · Public monitoring ·{" "}
            {gateway?.data_source === "simulation"
              ? "simulated gateway records"
              : "hardware records only"}
          </span>
        </footer>
      </main>
    </div>
  );
}
