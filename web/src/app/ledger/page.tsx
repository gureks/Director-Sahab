import { auth } from "@/auth";
import { AppShell } from "@/components/AppShell";
import { LedgerClient, type LedgerSummary, type TokenLog } from "@/components/LedgerClient";
import { apiFetch } from "@/lib/api";

export default async function LedgerPage() {
  const session = await auth();
  const accessToken = (session as { accessToken?: string } | null)?.accessToken || "";

  let summary: LedgerSummary = {
    total_cost_inr: "0",
    total_cost_usd: "0",
    llm_cost_inr: "0",
    heygen_cost_inr: "0",
    fx_rate_used: "92.69",
    total_input_tokens: 0,
    total_output_tokens: 0,
    total_calls: 0,
  };
  let logs: TokenLog[] = [];

  if (accessToken) {
    try {
      const [s, l] = await Promise.all([
        apiFetch<LedgerSummary>("/api/v1/ledger/summary", accessToken),
        apiFetch<TokenLog[]>("/api/v1/ledger/logs?limit=100", accessToken),
      ]);
      summary = s;
      logs = l;
    } catch {
      // Fallback empty state
    }
  }

  return (
    <AppShell totalCostInr={summary.total_cost_inr} userEmail={session?.user?.email}>
      <LedgerClient summary={summary} initialLogs={logs} />
    </AppShell>
  );
}
