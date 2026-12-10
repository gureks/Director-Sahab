import { auth } from "@/auth";
import { AppShell } from "@/components/AppShell";
import { PipelineClient } from "@/components/pipeline/PipelineClient";
import type { PipelineJob, PipelineView } from "@/components/pipeline/types";
import { apiFetch } from "@/lib/api";

function parseView(raw?: string): PipelineView {
  if (raw === "table" || raw === "swipe" || raw === "kanban") {
    return raw;
  }
  return "kanban";
}

export default async function PipelinePage({
  searchParams,
}: {
  searchParams: Promise<{ view?: string }>;
}) {
  const session = await auth();
  const accessToken = (session as { accessToken?: string } | null)?.accessToken || "";
  const params = await searchParams;
  const initialView = parseView(params.view);

  let jobs: PipelineJob[] = [];
  let totalCostInr = "0";

  if (accessToken) {
    try {
      const [fetchedJobs, summary] = await Promise.all([
        apiFetch<PipelineJob[]>("/api/v1/pipeline/jobs", accessToken),
        apiFetch<{ total_cost_inr: string }>("/api/v1/ledger/summary", accessToken),
      ]);
      jobs = fetchedJobs;
      totalCostInr = summary.total_cost_inr;
    } catch {
      // Graceful fallback when API is unreachable during SSR/build
    }
  }

  return (
    <AppShell totalCostInr={totalCostInr} userEmail={session?.user?.email}>
      <PipelineClient
        initialJobs={jobs}
        initialView={initialView}
        accessToken={accessToken}
      />
    </AppShell>
  );
}
