import { auth } from "@/auth";
import { Topbar } from "@/components/Topbar";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch } from "@/lib/api";

interface LedgerSummary {
  total_cost_inr: string;
  total_cost_usd: string;
  llm_cost_inr: string;
  heygen_cost_inr: string;
  fx_rate_used: string;
  total_input_tokens: number;
  total_output_tokens: number;
  total_calls: number;
}

interface TokenLog {
  id: string;
  step_name: string;
  model_name: string;
  input_tokens: number;
  output_tokens: number;
  cost_inr: string;
  created_at: string;
}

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
        apiFetch<TokenLog[]>("/api/v1/ledger/logs?limit=50", accessToken),
      ]);
      summary = s;
      logs = l;
    } catch {
      // Fallback empty state
    }
  }

  return (
    <div className="min-h-screen bg-background">
      <Topbar totalCostInr={summary.total_cost_inr} userEmail={session?.user?.email} />
      <main className="mx-auto max-w-6xl space-y-6 px-4 py-8">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">LLM & HeyGen Cost Ledger</h1>
            <p className="text-sm text-muted-foreground">
              Every stateless LLM & HeyGen render invocation logged in INR & USD.
            </p>
          </div>
          <Badge variant="outline" className="font-mono text-xs">
            FX: 1 USD = ₹{Number(summary.fx_rate_used).toFixed(2)}
          </Badge>
        </div>

        <div className="grid gap-4 sm:grid-cols-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm text-muted-foreground">Total Spend</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="font-mono text-2xl font-bold">₹{Number(summary.total_cost_inr).toFixed(4)}</p>
              <p className="font-mono text-xs text-muted-foreground">${Number(summary.total_cost_usd).toFixed(4)} USD</p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm text-muted-foreground">LLM Spend</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="font-mono text-2xl font-bold">₹{Number(summary.llm_cost_inr).toFixed(4)}</p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm text-muted-foreground">HeyGen Spend</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="font-mono text-2xl font-bold">₹{Number(summary.heygen_cost_inr).toFixed(4)}</p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm text-muted-foreground">Calls / Tokens</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="font-mono text-xl font-bold">{summary.total_calls} calls</p>
              <p className="font-mono text-xs text-muted-foreground">
                {summary.total_input_tokens.toLocaleString()} in / {summary.total_output_tokens.toLocaleString()} out
              </p>
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Recent Invocations</CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border text-xs text-muted-foreground">
                <tr>
                  <th className="py-2 pr-4">Step</th>
                  <th className="py-2 pr-4">Model</th>
                  <th className="py-2 pr-4">Input / Secs</th>
                  <th className="py-2 pr-4">Output</th>
                  <th className="py-2 pr-4">Cost (₹)</th>
                  <th className="py-2">Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {logs.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-6 text-center text-muted-foreground">
                      No LLM or HeyGen invocations logged yet.
                    </td>
                  </tr>
                ) : (
                  logs.map((log) => (
                    <tr key={log.id} className="border-b border-border/50">
                      <td className="py-2 pr-4 font-medium">{log.step_name}</td>
                      <td className="py-2 pr-4">
                        <Badge variant="outline">{log.model_name}</Badge>
                      </td>
                      <td className="py-2 pr-4 font-mono">{log.input_tokens}</td>
                      <td className="py-2 pr-4 font-mono">{log.output_tokens}</td>
                      <td className="py-2 pr-4 font-mono">₹{Number(log.cost_inr).toFixed(4)}</td>
                      <td className="py-2 text-xs text-muted-foreground">
                        {new Date(log.created_at).toLocaleString()}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
