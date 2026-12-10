import { auth } from "@/auth";
import { CreatorStudioClient, type CreatorRecord } from "@/components/CreatorStudioClient";
import { Topbar } from "@/components/Topbar";
import { apiFetch } from "@/lib/api";

export default async function CreatorsPage() {
  const session = await auth();
  const accessToken = (session as { accessToken?: string } | null)?.accessToken || "";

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
    <div className="min-h-screen bg-background">
      <Topbar totalCostInr={totalCostInr} userEmail={session?.user?.email} />
      <main className="mx-auto max-w-6xl px-4 py-8">
        <CreatorStudioClient initialCreators={creators} accessToken={accessToken} />
      </main>
    </div>
  );
}
