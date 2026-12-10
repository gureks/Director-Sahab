import { auth } from "@/auth";
import { AppShell } from "@/components/AppShell";
import { IntakeClient, type JobRecord } from "@/components/IntakeClient";
import { apiFetch } from "@/lib/api";

export default async function IntakePage({
  searchParams,
}: {
  searchParams: Promise<{ url?: string; title?: string }>;
}) {
  const session = await auth();
  const accessToken = (session as { accessToken?: string } | null)?.accessToken || "";
  const params = await searchParams;

  let creators: Array<{ id: string; handle: string; display_name: string }> = [];
  let jobs: JobRecord[] = [];
  let totalCostInr = "0";

  if (accessToken) {
    try {
      const [c, j, summary] = await Promise.all([
        apiFetch<Array<{ id: string; handle: string; display_name: string }>>("/api/v1/creators", accessToken),
        apiFetch<JobRecord[]>("/api/v1/seeds/jobs", accessToken),
        apiFetch<{ total_cost_inr: string }>("/api/v1/ledger/summary", accessToken),
      ]);
      creators = c;
      jobs = j;
      totalCostInr = summary.total_cost_inr;
    } catch {
      // Fallback
    }
  }

  return (
    <AppShell totalCostInr={totalCostInr} userEmail={session?.user?.email}>
      <IntakeClient
        creators={creators}
        initialJobs={jobs}
        accessToken={accessToken}
        defaultUrl={params.url || ""}
        defaultTitle={params.title || ""}
      />
    </AppShell>
  );
}
