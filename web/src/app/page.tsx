import Link from "next/link";
import { Coins, ShieldCheck, Users } from "lucide-react";
import { auth } from "@/auth";
import { AppShell } from "@/components/AppShell";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch } from "@/lib/api";

interface LedgerSummary {
  total_cost_inr: string;
  total_cost_usd: string;
  total_calls: number;
}

export default async function HomePage() {
  const session = await auth();
  const accessToken = (session as { accessToken?: string } | null)?.accessToken || "";

  let summary: LedgerSummary = {
    total_cost_inr: "0",
    total_cost_usd: "0",
    total_calls: 0,
  };

  if (accessToken) {
    try {
      summary = await apiFetch<LedgerSummary>("/api/v1/ledger/summary", accessToken);
    } catch {
      // Fallback if API is temporarily unreachable
    }
  }

  return (
    <AppShell totalCostInr={summary.total_cost_inr} userEmail={session?.user?.email}>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Studio Control</h1>
          <p className="text-sm text-muted-foreground">
            Phase 1 Foundation active — Auth, PostgreSQL RLS-ready schemas, Token & HeyGen Ledger, and Creator Personas.
          </p>
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          <Link href="/creators">
            <Card className="h-full transition-colors hover:border-primary/60">
              <CardHeader className="flex flex-row items-center justify-between pb-2">
                <CardTitle className="text-base">Creator Persona Studio</CardTitle>
                <Users className="h-4 w-4 text-primary" />
              </CardHeader>
              <CardContent>
                <p className="text-sm text-muted-foreground">
                  Configure brand voice prompts, phonetic dictionaries, VoiceStudio voice IDs, and HeyGen look pools.
                </p>
              </CardContent>
            </Card>
          </Link>

          <Link href="/ledger">
            <Card className="h-full transition-colors hover:border-primary/60">
              <CardHeader className="flex flex-row items-center justify-between pb-2">
                <CardTitle className="text-base">Cost Ledger</CardTitle>
                <Coins className="h-4 w-4 text-primary" />
              </CardHeader>
              <CardContent>
                <p className="font-mono text-2xl font-bold">₹{Number(summary.total_cost_inr).toFixed(4)}</p>
                <p className="text-xs text-muted-foreground">
                  ${Number(summary.total_cost_usd).toFixed(4)} USD · {summary.total_calls} calls logged
                </p>
              </CardContent>
            </Card>
          </Link>

          <Card className="h-full">
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="text-base">Zero-Dollar Gate Lock</CardTitle>
              <ShieldCheck className="h-4 w-4 text-emerald-500" />
            </CardHeader>
            <CardContent>
              <p className="text-sm text-muted-foreground">
                HeyGen rendering remains structurally locked until Phase 4 storyboard approval.
              </p>
            </CardContent>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
