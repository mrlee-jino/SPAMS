import { json, publicClient } from "@/lib/server/http";
import { isUuid } from "@/lib/telemetry";
import type {
  Pond,
  Gateway,
  DeviceNode,
  Observation,
  AcousticSample,
  PondAlert,
  StoredForecast,
  DashboardSnapshot,
  FeedingPrediction,
  PublicAcousticExample,
} from "@/lib/dashboard";
export async function GET(request: Request) {
  const auth = publicClient();
  if (auth.error) return auth.error;
  const client = auth.client;
  const query = new URL(request.url).searchParams;
  const pondId = query.get("pond");
  const gatewayId = query.get("gateway");
  if ((pondId && !isUuid(pondId)) || (gatewayId && !isUuid(gatewayId)))
    return json({ error: "Invalid workspace identifier." }, 400);
  const [pondsResult, acousticExamples] = await Promise.all([
    client.from("ponds").select("id,name").eq("is_public", true)
      .order("created_at").limit(100).returns<Pond[]>(),
    client.from("public_acoustic_examples").select(
      "event_id,started_at,source,predicted_response,model_version,class_scores,feeding_rms,reference_rms,feeding_dominant_hz,reference_dominant_hz,feeding_events_per_min,reference_events_per_min",
    ).order("started_at", { ascending: false }).order("event_id").limit(10).returns<PublicAcousticExample[]>(),
  ]);
  if (pondsResult.error)
    return json(
      {
        error: "Database unavailable. Confirm Phase 2 migrations are applied.",
      },
      503,
    );
  const ponds = pondsResult.data;
  const pond = pondId ? ponds.find((p) => p.id === pondId) : ponds[0];
  if (pondId && !pond)
    return json({ error: "Pond not available for public monitoring." }, 403);
  const base: DashboardSnapshot = {
    ponds,
    pond: pond ?? null,
    gateways: [],
    gateway: null,
    nodes: [],
    latest: [],
    history: [],
    historyTruncated: false,
    acoustics: [],
    commands: [],
    events: [],
    alerts: [],
    forecast: null,
    feedingPredictions: [],
    acousticExamples: acousticExamples.error ? null : acousticExamples.data,
    fetchedAt: new Date().toISOString(),
  };
  if (!pond) return json(base);
  const gatewaysResult = await client
    .from("gateways")
    .select("*")
    .eq("pond_id", pond.id)
    .order("name")
    .limit(100)
    .returns<Gateway[]>();
  if (gatewaysResult.error)
    return json({ error: "Gateway query failed." }, 503);
  base.gateways = gatewaysResult.data;
  base.gateway =
    (gatewayId
      ? base.gateways.find((g) => g.id === gatewayId)
      : base.gateways[0]) ?? null;
  if (gatewayId && !base.gateway)
    return json({ error: "Gateway not available in this pond." }, 403);
  const [alerts, forecast, feedingPredictions] = await Promise.all([
    client
      .from("alerts")
      .select("*")
      .eq("pond_id", pond.id)
      .eq("source", base.gateway?.data_source ?? "hardware")
      .order("opened_at", { ascending: false })
      .limit(100)
      .returns<PondAlert[]>(),
    client
      .from("forecasts")
      .select("*")
      .eq("pond_id", pond.id)
      .eq("source", base.gateway?.data_source ?? "hardware")
      .order("generated_at", { ascending: false })
      .limit(1)
      .returns<StoredForecast[]>(),
    base.gateway
      ? client
          .from("feeding_predictions")
          .select("event_id,event_at,classified_at,model_version,response_class,consensus_label,tree_votes")
          .eq("gateway_id", base.gateway.id)
          .order("event_at", { ascending: false })
          .order("classified_at", { ascending: false })
          .order("event_id")
          .order("model_version")
          .limit(100)
          .returns<FeedingPrediction[]>()
      : Promise.resolve({ data: [], error: null }),
  ]);
  if (alerts.error || forecast.error)
    return json({ error: "Pond records could not be loaded." }, 503);
  base.alerts = alerts.data;
  base.forecast = forecast.data[0] ?? null;
  base.feedingPredictions = feedingPredictions.error ? null : feedingPredictions.data;
  if (!base.gateway) return json(base);
  const nodeResult = await client
    .from("nodes")
    .select("*")
    .eq("gateway_id", base.gateway.id)
    .in("slot", [1, 2])
    .order("slot")
    .returns<DeviceNode[]>();
  if (nodeResult.error) return json({ error: "Node query failed." }, 503);
  base.nodes = nodeResult.data;
  const ids = base.nodes.map((n) => n.id);
  const [history, ...latest] = await Promise.all([
    ids.length
      ? client
          .from("node_telemetry")
          .select("*", { count: "exact" })
          .in("node_id", ids)
          .gte("sampled_at", new Date(Date.now() - 86400000).toISOString())
          .order("sampled_at", { ascending: false })
          .limit(1000)
          .returns<Observation[]>()
      : Promise.resolve({ data: [], error: null, count: 0 }),
    ...ids.map((id) =>
      client
        .from("node_telemetry")
        .select("*")
        .eq("node_id", id)
        .order("sampled_at", { ascending: false })
        .limit(1)
        .returns<Observation[]>(),
    ),
  ]);
  if (history.error || latest.some((r) => r.error))
    return json({ error: "Telemetry records could not be loaded." }, 503);
  base.history = history.data ?? [];
  base.historyTruncated = (history.count ?? 0) > base.history.length;
  base.latest = latest.flatMap((r) => r.data ?? []);
  if (base.latest.length) {
    const acoustics = await client
      .from("acoustic_samples")
      .select("*")
      .in(
        "telemetry_id",
        base.latest.map((t) => t.id),
      )
      .returns<AcousticSample[]>();
    if (acoustics.error)
      return json({ error: "Acoustic records could not be loaded." }, 503);
    base.acoustics = acoustics.data ?? [];
  }
  return json(base);
}
