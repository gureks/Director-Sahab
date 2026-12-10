import { notFound } from "next/navigation";
import { auth } from "@/auth";
import { AppShell } from "@/components/AppShell";
import { JobDetailClient, type JobDetailData } from "@/components/JobDetailClient";
import { apiFetch } from "@/lib/api";

export default async function JobDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const session = await auth();
  const accessToken = (session as { accessToken?: string } | null)?.accessToken || "";
  const { id } = await params;

  let detail: JobDetailData | null = null;
  let totalCostInr = "0";

  if (accessToken) {
    try {
      const [d, summary] = await Promise.all([
        apiFetch<JobDetailData>(`/api/v1/seeds/jobs/${id}`, accessToken),
        apiFetch<{ total_cost_inr: string }>("/api/v1/ledger/summary", accessToken),
      ]);
      detail = d;
      totalCostInr = summary.total_cost_inr;
    } catch {
      detail = null;
    }
  }

  if (!detail) {
    notFound();
  }

  return (
    <AppShell totalCostInr={totalCostInr} userEmail={session?.user?.email}>
      <JobDetailClient initialDetail={detail} accessToken={accessToken} />
    </AppShell>
  );
}
