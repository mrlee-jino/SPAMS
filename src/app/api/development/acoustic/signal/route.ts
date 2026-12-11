import { acousticSummaryVersion, parseAcousticSelection, recordingPhase } from "@/lib/acoustic-signal";
import { bearerToken, validDemoToken } from "@/lib/server/demo-auth";
import { json } from "@/lib/server/http";
import { deviceSupabase } from "@/lib/supabase/admin";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  if (!validDemoToken(bearerToken(request.headers.get("authorization")), process.env.SPAMS_DEMO_TOKEN)) {
    return json({ error: "Acoustic monitoring authorization required." }, 401);
  }
  const selection = parseAcousticSelection(new URL(request.url).searchParams);
  if (!selection) return json({ error: "Invalid acquisition recording selection." }, 400);

  try {
    const client = deviceSupabase();
    const acquisition = await client.from("acquisition_events")
      .select("baseline_seconds,feeding_seconds,observation_seconds")
      .eq("id", selection.event).eq("source", "generated_demo")
      .eq("processing_status", "completed").eq("upload_status", "complete").maybeSingle();
    if (acquisition.error) throw acquisition.error;
    if (!acquisition.data) return json({ error: "Completed acoustic recording not found." }, 404);

    const { baseline_seconds, feeding_seconds, observation_seconds } = acquisition.data;
    const phaseFor = (index: number) => recordingPhase(index, baseline_seconds, feeding_seconds, observation_seconds);

    if (selection.window === null) {
      const windows = await client.from("adc_waveform_windows")
        .select("window_index,phase,sampled_at").eq("event_id", selection.event)
        .eq("node_number", selection.node).order("window_index");
      if (windows.error) throw windows.error;
      return json({ windows: windows.data.filter((row) => row.phase === phaseFor(row.window_index)) });
    }

    if (phaseFor(selection.window) !== selection.phase) {
      return json({ error: "The window is outside the selected recording phase." }, 400);
    }
    const target = { event_id: selection.event, node_number: selection.node, window_index: selection.window, phase: selection.phase };
    const summary = await client.from("acoustic_window_visualizations")
      .select("node_number,window_index,phase,sample_rate_hz,raw_envelope,filtered_envelope,spectrum,metrics,processed_at,schema_version")
      .match(target).eq("schema_version", acousticSummaryVersion).maybeSingle();
    if (summary.error) throw summary.error;
    if (summary.data) return json({ summary: summary.data });

    const recording = await client.from("adc_waveform_windows").select("window_index").match(target).maybeSingle();
    if (recording.error) throw recording.error;
    return recording.data
      ? json({ summary: null })
      : json({ error: "The selected acoustic recording window is missing." }, 404);
  } catch {
    return json({ error: "Acoustic recording data could not be loaded." }, 503);
  }
}
