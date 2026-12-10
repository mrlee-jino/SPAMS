import { notFound } from "next/navigation";
import { ResearchWorkspace } from "@/components/research-workspace";
import { publicSupabaseConfig } from "@/lib/supabase/config";
import { isUuid } from "@/lib/telemetry";

export const dynamic = "force-dynamic";

export default async function Page({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  if (!isUuid(id)) notFound();
  return (
    <ResearchWorkspace
      section="nodes"
      selectedNodeId={id}
      configured={Boolean(publicSupabaseConfig())}
    />
  );
}
