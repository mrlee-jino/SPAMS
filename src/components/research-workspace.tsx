"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  AudioLines,
  ChevronRight,
  Menu,
  RefreshCw,
  Waves,
  X,
} from "lucide-react";
import { ageLabel, type DashboardSnapshot } from "@/lib/dashboard";
import { browserSupabase } from "@/lib/supabase/browser";
import { researchNavigation, type ResearchSection, ResearchPage } from "./research-pages";

export function ResearchWorkspace({
  section,
  configured,
  selectedNodeId,
}: {
  section: ResearchSection;
  configured: boolean;
  selectedNodeId?: string;
}) {
  const [snapshot, setSnapshot] = useState<DashboardSnapshot | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(configured);
  const [connection, setConnection] = useState(
    configured ? "Connecting" : "Not configured",
  );
  const [now, setNow] = useState(0);
  const [mobileNavigationOpen, setMobileNavigationOpen] = useState(false);
  const [selection, setSelection] = useState({ pond: "", gateway: "" });
  const generation = useRef(0);

  const refresh = useCallback(async () => {
    if (!configured) {
      setBusy(false);
      setConnection("Not configured");
      return;
    }
    const requestId = ++generation.current;
    setBusy(true);
    try {
      const params = new URLSearchParams();
      if (selection.pond) params.set("pond", selection.pond);
      if (selection.gateway) params.set("gateway", selection.gateway);
      const response = await fetch(`/api/dashboard?${params}`, {
        cache: "no-store",
        signal: AbortSignal.timeout(15000),
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.error ?? "Unable to load monitoring records.");
      }
      if (requestId === generation.current) {
        setSnapshot(result as DashboardSnapshot);
        setError("");
        setNow(Date.now());
      }
    } catch (reason) {
      if (requestId === generation.current) {
        setError(
          reason instanceof Error
            ? reason.message
            : "The monitoring database is unavailable.",
        );
      }
    } finally {
      if (requestId === generation.current) setBusy(false);
    }
  }, [configured, selection]);

  useEffect(() => {
    if (!configured) return;
    const initialRequest = window.setTimeout(() => void refresh(), 0);
    const refreshTimer = window.setInterval(() => void refresh(), 30000);
    const clockTimer = window.setInterval(() => setNow(Date.now()), 5000);
    const reconnect = () => void refresh();
    window.addEventListener("online", reconnect);
    return () => {
      window.clearTimeout(initialRequest);
      window.clearInterval(refreshTimer);
      window.clearInterval(clockTimer);
      window.removeEventListener("online", reconnect);
    };
  }, [configured, refresh]);

  useEffect(() => {
    if (!configured) return;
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
      "feeding_predictions",
    ];
    let channel = supabase.channel("public-research-dashboard");
    for (const table of tables) {
      channel = channel.on(
        "postgres_changes",
        { event: "*", schema: "public", table },
        () => {
          clearTimeout(debounce);
          debounce = setTimeout(() => void refresh(), 500);
        },
      );
    }
    channel.subscribe((status) => {
      setConnection(
        status === "SUBSCRIBED"
          ? "Connected"
          : status === "CHANNEL_ERROR" || status === "TIMED_OUT"
            ? "Disconnected · polling every 30s"
            : status === "CLOSED"
              ? "Disconnected"
              : "Connecting",
      );
    });
    return () => {
      clearTimeout(debounce);
      void supabase.removeChannel(channel);
    };
  }, [configured, refresh]);

  const activeSection = researchNavigation.find((item) => item.id === section);
  const pageTitle =
    selectedNodeId && section === "nodes"
      ? "Monitoring node details"
      : (activeSection?.label ?? "Overview");
  const source = snapshot?.gateway?.data_source;

  return (
    <div className="research-shell">
      <aside
        className={`research-sidebar${mobileNavigationOpen ? " is-open" : ""}`}
        aria-label="Research dashboard navigation"
      >
        <Link
          href="/"
          className="research-brand"
          onClick={() => setMobileNavigationOpen(false)}
        >
          <span className="research-brand-icon">
            <Waves size={23} />
          </span>
          <span>
            SPAMS<small>RESEARCH DASHBOARD</small>
          </span>
        </Link>
        <button
          className="research-mobile-close"
          onClick={() => setMobileNavigationOpen(false)}
          aria-label="Close navigation"
        >
          <X size={19} />
        </button>
        {[
          { label: "Monitor", pages: researchNavigation.slice(0, 6) },
          { label: "Study results", pages: researchNavigation.slice(6) },
        ].map(({ label, pages }) => (
          <div key={label}>
            <p className="research-nav-label">{label}</p>
            <nav className="research-nav" aria-label={label}>
              {pages.map(({ id, label, href, icon: Icon }) => (
                <Link
                  key={id}
                  href={href}
                  aria-current={section === id ? "page" : undefined}
                  className={section === id ? "is-active" : ""}
                  onClick={() => setMobileNavigationOpen(false)}
                >
                  <Icon size={17} />
                  <span>{label}</span>
                </Link>
              ))}
            </nav>
          </div>
        ))}
        <div>
          <p className="research-nav-label">Development</p>
          <nav className="research-nav" aria-label="Development">
            <Link
              href="/development/acoustic"
              onClick={() => setMobileNavigationOpen(false)}
            >
              <AudioLines size={17} />
              <span>Generated acoustic demo</span>
            </Link>
          </nav>
        </div>
        <div className="research-sidebar-foot">
          <strong>Two monitoring nodes</strong>
          <p>Feeding Zone · Reference Zone</p>
          <small>ESP32 gateway is separate infrastructure</small>
        </div>
      </aside>
      {mobileNavigationOpen && (
        <button
          className="research-backdrop"
          aria-label="Close navigation"
          onClick={() => setMobileNavigationOpen(false)}
        />
      )}

      <div className="research-main">
        <header className="research-topbar">
          <div className="research-breadcrumb">
            <button
              className="research-mobile-menu"
              aria-label="Open navigation"
              onClick={() => setMobileNavigationOpen(true)}
            >
              <Menu size={19} />
            </button>
            <span>SPAMS</span>
            <ChevronRight size={14} />
            <strong>{pageTitle}</strong>
          </div>
          <div className="research-topbar-status">
            <span className={`connection-indicator ${configured ? "configured" : ""}`} />
            {configured ? connection : "Database not configured"}
            {source && (
              <span className={`source-pill ${source}`}>
                {source === "hardware" ? "Hardware data" : "Simulated data"}
              </span>
            )}
          </div>
        </header>

        <main className="research-content">
          <div className="research-page-heading">
            <div>
              <span className="eyebrow">SMART POND AQUA-QUALITY MONITORING SYSTEM</span>
              <h1>{pageTitle}</h1>
              <p>
                {snapshot?.pond?.name ??
                  "Two-zone monitoring of water quality and tilapia feeding response"}
              </p>
            </div>
            {configured && (
              <button
                onClick={() => void refresh()}
                disabled={busy}
                aria-label="Refresh dashboard data"
              >
                <RefreshCw size={14} className={busy ? "is-spinning" : ""} />
                {busy ? "Refreshing" : "Refresh"}
              </button>
            )}
          </div>

          {source === "simulation" && (
            <div className="simulation-banner" role="status">
              <strong>Simulated database records</strong>
              <span>
                These readings were generated by software and are not physical
                hardware measurements.
              </span>
            </div>
          )}

          {snapshot?.ponds.length ? (
            <div className="research-workspace-controls">
              <label>
                Pond
                <select
                  value={snapshot.pond?.id ?? ""}
                  onChange={(event) => {
                    setSnapshot(null);
                    setSelection({ pond: event.target.value, gateway: "" });
                  }}
                >
                  {snapshot.ponds.map((pond) => (
                    <option key={pond.id} value={pond.id}>
                      {pond.name}
                    </option>
                  ))}
                </select>
              </label>
              {snapshot.gateways.length > 0 && (
                <label>
                  ESP32 gateway
                  <select
                    value={snapshot.gateway?.id ?? ""}
                    onChange={(event) => {
                      setSnapshot(null);
                      setSelection({
                        pond: snapshot.pond?.id ?? "",
                        gateway: event.target.value,
                      });
                    }}
                  >
                    {snapshot.gateways.map((gateway) => (
                      <option key={gateway.id} value={gateway.id}>
                        {gateway.name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </div>
          ) : null}

          {error && (
            <div className="research-error" role="alert">
              <div>
                <strong>
                  {snapshot
                    ? "Refresh failed; displayed readings may be outdated"
                    : "Monitoring data could not be loaded"}
                </strong>
                <p>{error}</p>
              </div>
              <button onClick={() => void refresh()} disabled={busy}>
                Retry
              </button>
            </div>
          )}

          {!configured && (
            <div className="research-notice" role="status">
              Supabase public connection is not configured. Live readings and
              node status are unavailable; manuscript results and study
              information below are clearly identified as research-reported.
            </div>
          )}

          {configured && busy && !snapshot && !error && (
            <p className="research-loading" role="status">
              Loading database records…
            </p>
          )}

          {snapshot?.pond && !snapshot.gateway && (
            <div className="research-notice" role="status">
              No ESP32 gateway is registered for this pond. No gateway or node
              records are created automatically.
            </div>
          )}

          <ResearchPage
            section={section}
            snapshot={snapshot}
            now={now}
            configured={configured}
            selectedNodeId={selectedNodeId}
          />

          {snapshot && (
            <footer className="research-footer">
              <span>
                {source === "simulation"
                  ? "Simulated database data"
                  : source === "hardware"
                    ? "Public read-only hardware telemetry"
                    : "No data source selected"}
              </span>
              <span>
                Last dashboard refresh:{" "}
                {snapshot.fetchedAt ? ageLabel(snapshot.fetchedAt, now) : "Unavailable"}
              </span>
            </footer>
          )}
        </main>
      </div>
    </div>
  );
}
