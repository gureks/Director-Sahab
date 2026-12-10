import { auth } from "@/auth";
import { AppShell } from "@/components/AppShell";
import { OutliersClient, type OutlierAnalysisRecord } from "@/components/OutliersClient";
import { apiFetch } from "@/lib/api";

export default async function OutliersPage() {
  const session = await auth();
  const accessToken = (session as { accessToken?: string } | null)?.accessToken || "";

  let analyses: OutlierAnalysisRecord[] = [];
  let totalCostInr = "0";

  if (accessToken) {
    try {
      const [a, summary] = await Promise.all([
        apiFetch<OutlierAnalysisRecord[]>("/api/v1/outliers", accessToken),
        apiFetch<{ total_cost_inr: string }>("/api/v1/ledger/summary", accessToken),
      ]);
      analyses = a;
      totalCostInr = summary.total_cost_inr;
    } catch {
      // Fallback
    }
  }

  return (
    <AppShell totalCostInr={totalCostInr} userEmail={session?.user?.email}>
      <OutliersClient initialAnalyses={analyses} accessToken={accessToken} />
    </AppShell>
  );
}
