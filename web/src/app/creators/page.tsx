import { auth } from "@/auth";
import { AppShell } from "@/components/AppShell";
import { CreatorStudioClient, type CreatorRecord } from "@/components/CreatorStudioClient";
import { apiFetch } from "@/lib/api";

export default async function CreatorsPage({
  searchParams,
}: {
  searchParams: Promise<{ new?: string }>;
}) {
  const session = await auth();
  const accessToken = (session as { accessToken?: string } | null)?.accessToken || "";
  const params = await searchParams;

  let creators: CreatorRecord[] = [];
  let totalCostInr = "0";

  if (accessToken) {
    try {
      const [c, summary] = await Promise.all([
        apiFetch<CreatorRecord[]>("/api/v1/creators", accessToken),
        apiFetch<{ total_cost_inr: string }>("/api/v1/ledger/summary", accessToken),
      ]);
      creators = c;
      totalCostInr = summary.total_cost_inr;
    } catch {
      // Fallback empty state if API is unreachable
    }
  }

  return (
    <AppShell totalCostInr={totalCostInr} userEmail={session?.user?.email}>
      <CreatorStudioClient
        initialCreators={creators}
        accessToken={accessToken}
        openNewByDefault={params.new === "1"}
      />
    </AppShell>
  );
}
