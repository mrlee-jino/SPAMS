import { deviceSupabase } from "@/lib/supabase/admin";
import { json } from "@/lib/server/http";
import { bearerToken, validDemoToken } from "@/lib/server/demo-auth";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  if (
    !validDemoToken(
      bearerToken(request.headers.get("authorization")),
      process.env.SPAMS_DEMO_TOKEN,
    )
  ) {
    return json({ error: "Development demo authorization required." }, 401);
  }
  try {
    const client = deviceSupabase();
    const result = await client
      .from("acquisition_events")
      .select(
        "id,event_id,started_at,processing_status,upload_status,upload_error,processing_error,source,acoustic_processing_results(predicted_response,class_scores,model_version,processing_timestamp,signal_quality_status,signal_quality,node_features,features,model_provenance,deployment_status,score_kind,feature_mapping_status)",
      )
      .eq("source", "generated_demo")
      .order("started_at", { ascending: false })
      .limit(100);
    if (result.error) {
      return json({ error: "Generated acquisition results could not be loaded." }, 503);
    }
    return json({
      events: result.data.map((event) => ({
        ...event,
        event_id: event.event_id ?? event.id,
        data_provenance: event.source,
      })),
    });
  } catch {
    return json({ error: "Development demo storage is not configured." }, 503);
  }
}
