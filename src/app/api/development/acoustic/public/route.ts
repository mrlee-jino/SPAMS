import { json, publicClient } from "@/lib/server/http";
import type { PublicAcousticExample } from "@/lib/dashboard";

export const dynamic = "force-dynamic";

export async function GET() {
  const auth = publicClient();
  if (auth.error) return auth.error;
  const result = await auth.client
    .from("public_acoustic_examples")
    .select(
      "event_id,started_at,source,predicted_response,model_version,class_scores,feeding_rms,reference_rms,feeding_dominant_hz,reference_dominant_hz,feeding_events_per_min,reference_events_per_min",
    )
    .eq("source", "generated_demo")
    .order("started_at", { ascending: false })
    .order("event_id")
    .limit(10)
    .returns<PublicAcousticExample[]>();
  if (result.error) {
    return json({ error: "Public acoustic demo results could not be loaded." }, 503);
  }
  return json({ events: result.data });
}
