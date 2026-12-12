"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { ArrowUpDown, Search, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export interface LedgerSummary {
  total_cost_inr: string;
  total_cost_usd: string;
  llm_cost_inr: string;
  heygen_cost_inr: string;
  fx_rate_used: string;
  total_input_tokens: number;
  total_output_tokens: number;
  total_calls: number;
}

export interface TokenLog {
  id: string;
  job_id?: string | null;
  creator_id?: string | null;
  creator_handle?: string | null;
  step_name: string;
  model_name: string;
  input_tokens: number;
  output_tokens: number;
  cost_inr: string;
  prompt_text?: string | null;
  output_text?: string | null;
  created_at: string;
}

interface LedgerClientProps {
  summary: LedgerSummary;
  initialLogs: TokenLog[];
}

export function LedgerClient({ summary, initialLogs }: LedgerClientProps) {
  const [search, setSearch] = useState("");
  const [stepFilter, setStepFilter] = useState("all");
  const [avatarFilter, setAvatarFilter] = useState("all");
  const [sortBy, setSortBy] = useState<"created_at" | "step_name" | "input_tokens" | "output_tokens" | "cost_inr">("created_at");
  const [sortAsc, setSortAsc] = useState(false);
  const [selectedLog, setSelectedLog] = useState<TokenLog | null>(null);

  const uniqueSteps = useMemo(
    () => Array.from(new Set(initialLogs.map((l) => l.step_name))).sort(),
    [initialLogs]
  );
  const uniqueAvatars = useMemo(
    () => Array.from(new Set(initialLogs.map((l) => l.creator_handle).filter(Boolean) as string[])).sort(),
    [initialLogs]
  );

  const filteredLogs = useMemo(() => {
    const q = search.trim().toLowerCase();
    return initialLogs
      .filter((l) => {
        if (stepFilter !== "all" && l.step_name !== stepFilter) return false;
        if (avatarFilter !== "all" && (l.creator_handle || "") !== avatarFilter) return false;
        if (!q) return true;
        return (
          l.step_name.toLowerCase().includes(q) ||
          l.model_name.toLowerCase().includes(q) ||
          (l.creator_handle || "").toLowerCase().includes(q) ||
          (l.job_id || "").toLowerCase().includes(q) ||
          (l.prompt_text || "").toLowerCase().includes(q) ||
          (l.output_text || "").toLowerCase().includes(q)
        );
      })
      .sort((a, b) => {
        const dir = sortAsc ? 1 : -1;
        if (sortBy === "step_name") return a.step_name.localeCompare(b.step_name) * dir;
        if (sortBy === "input_tokens") return (a.input_tokens - b.input_tokens) * dir;
        if (sortBy === "output_tokens") return (a.output_tokens - b.output_tokens) * dir;
        if (sortBy === "cost_inr") return (Number(a.cost_inr) - Number(b.cost_inr)) * dir;
        return (new Date(a.created_at).getTime() - new Date(b.created_at).getTime()) * dir;
      });
  }, [initialLogs, search, stepFilter, avatarFilter, sortBy, sortAsc]);

  const toggleSort = (col: typeof sortBy) => {
    if (sortBy === col) {
      setSortAsc((prev) => !prev);
    } else {
      setSortBy(col);
      setSortAsc(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">LLM &amp; HeyGen Observability Ledger</h1>
          <p className="text-sm text-muted-foreground">
            Trace every LLM prompt, output, linked job, avatar, and cost in INR &amp; USD.
          </p>
        </div>
        <Badge variant="outline" className="font-mono text-xs">
          FX: 1 USD = ₹{Number(summary.fx_rate_used).toFixed(2)}
        </Badge>
      </div>

      <div id="summary" className="grid gap-4 sm:grid-cols-4">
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
            <p className="font-mono text-2xl font-bold">{summary.total_calls}</p>
            <p className="font-mono text-xs text-muted-foreground">
              {summary.total_input_tokens.toLocaleString()} in / {summary.total_output_tokens.toLocaleString()} out
            </p>
          </CardContent>
        </Card>
      </div>

      <Card id="logs">
        <CardHeader className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <CardTitle className="text-base">Invocation Traceability Log ({filteredLogs.length})</CardTitle>
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
                <Input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search prompt, output, job, avatar..."
                  className="h-8 w-64 pl-8 text-xs"
                />
              </div>
              <select
                aria-label="Filter by step"
                value={stepFilter}
                onChange={(e) => setStepFilter(e.target.value)}
                className="h-8 rounded-md border border-border bg-background px-2 text-xs"
              >
                <option value="all">All Steps</option>
                {uniqueSteps.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
              <select
                aria-label="Filter by avatar"
                value={avatarFilter}
                onChange={(e) => setAvatarFilter(e.target.value)}
                className="h-8 rounded-md border border-border bg-background px-2 text-xs"
              >
                <option value="all">All Avatars</option>
                {uniqueAvatars.map((a) => (
                  <option key={a} value={a}>
                    {a}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {filteredLogs.length === 0 ? (
            <p className="text-sm text-muted-foreground">No LLM or HeyGen invocations match your filters.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border text-muted-foreground">
                    <th className="py-2 pr-3">
                      <button type="button" onClick={() => toggleSort("step_name")} className="inline-flex items-center gap-1 font-semibold hover:text-foreground">
                        Step <ArrowUpDown className="h-3 w-3" />
                      </button>
                    </th>
                    <th className="py-2 pr-3">Model</th>
                    <th className="py-2 pr-3">Avatar</th>
                    <th className="py-2 pr-3">Job ID</th>
                    <th className="py-2 pr-3 text-right">
                      <button type="button" onClick={() => toggleSort("input_tokens")} className="inline-flex items-center gap-1 font-semibold hover:text-foreground">
                        Input <ArrowUpDown className="h-3 w-3" />
                      </button>
                    </th>
                    <th className="py-2 pr-3 text-right">
                      <button type="button" onClick={() => toggleSort("output_tokens")} className="inline-flex items-center gap-1 font-semibold hover:text-foreground">
                        Output <ArrowUpDown className="h-3 w-3" />
                      </button>
                    </th>
                    <th className="py-2 pr-3 text-right">
                      <button type="button" onClick={() => toggleSort("cost_inr")} className="inline-flex items-center gap-1 font-semibold hover:text-foreground">
                        Cost (₹) <ArrowUpDown className="h-3 w-3" />
                      </button>
                    </th>
                    <th className="py-2 text-right">
                      <button type="button" onClick={() => toggleSort("created_at")} className="inline-flex items-center gap-1 font-semibold hover:text-foreground">
                        Time <ArrowUpDown className="h-3 w-3" />
                      </button>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {filteredLogs.map((log) => (
                    <tr
                      key={log.id}
                      onClick={() => setSelectedLog(log)}
                      className="cursor-pointer border-b border-border/50 transition hover:bg-muted/40"
                    >
                      <td className="py-2 pr-3 font-medium">{log.step_name}</td>
                      <td className="py-2 pr-3 font-mono text-[11px] text-muted-foreground">{log.model_name}</td>
                      <td className="py-2 pr-3">
                        {log.creator_handle ? (
                          <Badge variant="outline" className="text-[10px]">
                            {log.creator_handle}
                          </Badge>
                        ) : (
                          <span className="text-muted-foreground">—</span>
                        )}
                      </td>
                      <td className="py-2 pr-3 font-mono text-[11px]" onClick={(e) => e.stopPropagation()}>
                        {log.job_id ? (
                          <Link href={`/jobs/${log.job_id}`} className="text-primary hover:underline">
                            {log.job_id.slice(0, 8)}…
                          </Link>
                        ) : (
                          <span className="text-muted-foreground">—</span>
                        )}
                      </td>
                      <td className="py-2 pr-3 text-right font-mono">{log.input_tokens.toLocaleString()}</td>
                      <td className="py-2 pr-3 text-right font-mono">{log.output_tokens.toLocaleString()}</td>
                      <td className="py-2 pr-3 text-right font-mono">₹{Number(log.cost_inr).toFixed(4)}</td>
                      <td className="py-2 text-right text-muted-foreground">
                        {new Date(log.created_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Side Drawer Overlay for Prompt & Output Inspection */}
      {selectedLog && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="fixed inset-0 bg-black/50" onClick={() => setSelectedLog(null)} />
          <aside
            role="dialog"
            aria-label="LLM Invocation Trace"
            className="relative z-10 flex h-full w-full max-w-2xl flex-col border-l border-border bg-card p-5 shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-border pb-3">
              <div>
                <h3 className="font-semibold">{selectedLog.step_name}</h3>
                <p className="text-xs text-muted-foreground">
                  {selectedLog.model_name} · ₹{Number(selectedLog.cost_inr).toFixed(4)}
                  {selectedLog.creator_handle ? ` · ${selectedLog.creator_handle}` : ""}
                </p>
              </div>
              <Button variant="ghost" size="sm" onClick={() => setSelectedLog(null)}>
                <X className="h-4 w-4" />
              </Button>
            </div>

            <div className="mt-4 flex-1 space-y-4 overflow-y-auto pr-1 text-xs">
              {selectedLog.job_id && (
                <div className="flex items-center gap-2">
                  <span className="font-semibold">Linked Job:</span>
                  <Link href={`/jobs/${selectedLog.job_id}`} className="font-mono text-primary hover:underline">
                    {selectedLog.job_id}
                  </Link>
                </div>
              )}

              <div className="space-y-1.5">
                <p className="font-semibold text-foreground">System Prompt Sent</p>
                <pre className="max-h-64 overflow-auto rounded-md border border-border bg-muted/40 p-3 font-mono text-[11px] whitespace-pre-wrap">
                  <code>{selectedLog.prompt_text || "(No prompt recorded for this historical/non-LLM call)"}</code>
                </pre>
              </div>

              <div className="space-y-1.5">
                <p className="font-semibold text-foreground">Output Generated</p>
                <pre className="max-h-72 overflow-auto rounded-md border border-border bg-muted/40 p-3 font-mono text-[11px] whitespace-pre-wrap">
                  <code>{selectedLog.output_text || "(No output recorded for this historical/non-LLM call)"}</code>
                </pre>
              </div>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
