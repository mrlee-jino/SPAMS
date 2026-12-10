import { notFound } from "next/navigation";
import {
  isResearchSection,
  researchNavigation,
} from "@/components/research-pages";
import { ResearchWorkspace } from "@/components/research-workspace";
import { publicSupabaseConfig } from "@/lib/supabase/config";

export const dynamic = "force-dynamic";

export function generateStaticParams() {
  return researchNavigation
    .filter(({ id }) => id !== "overview")
    .map(({ id }) => ({ section: id }));
}

export default async function Page({
  params,
}: {
  params: Promise<{ section: string }>;
}) {
  const { section } = await params;
  if (!isResearchSection(section)) notFound();
  return (
    <ResearchWorkspace
      section={section}
      configured={Boolean(publicSupabaseConfig())}
    />
  );
}
