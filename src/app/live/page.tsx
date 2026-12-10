import { publicSupabaseConfig } from "@/lib/supabase/config";
import { ResearchWorkspace } from "@/components/research-workspace";
export const dynamic = "force-dynamic";
export default function LivePage() {
  return (
    <ResearchWorkspace
      section="overview"
      configured={Boolean(publicSupabaseConfig())}
    />
  );
}
