import { auth } from "@/auth";
import { AppShell } from "@/components/AppShell";
import {
  ConnectorsClient,
  type ConnectorRecord,
  type TrendDashboardData,
} from "@/components/ConnectorsClient";
import { apiFetch } from "@/lib/api";

export default async function ConnectorsPage() {
  const session = await auth();
  const accessToken = (session as { accessToken?: string } | null)?.accessToken || "";

  let connectors: ConnectorRecord[] = [];
  let dashboard: TrendDashboardData = {
    total_scraped: 0,
    shortlisted_count: 0,
    dropped_count: 0,
    promoted_count: 0,
    avg_score: 0,
    items: [],
  };
  let totalCostInr = "0";

  if (accessToken) {
    try {
      const [c, d, summary] = await Promise.all([
        apiFetch<ConnectorRecord[]>("/api/v1/connectors", accessToken),
        apiFetch<TrendDashboardData>("/api/v1/connectors/items", accessToken),
        apiFetch<{ total_cost_inr: string }>("/api/v1/ledger/summary", accessToken),
      ]);
      connectors = c;
      dashboard = d;
      totalCostInr = summary.total_cost_inr;
    } catch {
      // Fallback empty state
    }
  }

  return (
    <AppShell totalCostInr={totalCostInr} userEmail={session?.user?.email}>
      <ConnectorsClient
        initialConnectors={connectors}
        initialDashboard={dashboard}
        accessToken={accessToken}
      />
    </AppShell>
  );
}
