"use client";

import { useState } from "react";
import { Plus, RefreshCw, Trash2, Sparkles, ArrowUpDown } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { InlineRemixModal } from "@/components/InlineRemixModal";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export interface ConnectorRecord {
  id: string;
  name: string;
  connector_type: string;
  endpoint_url: string;
  is_active: boolean;
  poll_interval_mins: number;
  last_polled_at: string | null;
}

export interface TrendItemRecord {
  id: string;
  connector_id: string;
  connector_name: string | null;
  title: string;
  url: string;
  published_at: string | null;
  summary: string;
  score: number;
  status: string;
  drop_reason: string | null;
  metrics: {
    engagement?: number;
    age_hours?: number | null;
    keyword_hits?: string[];
  };
  created_at: string;
}

export interface TrendDashboardData {
  total_scraped: number;
  shortlisted_count: number;
  dropped_count: number;
  promoted_count: number;
  avg_score: number;
  items: TrendItemRecord[];
}

interface ConnectorsClientProps {
  initialConnectors: ConnectorRecord[];
  initialDashboard: TrendDashboardData;
  accessToken: string;
}

export function ConnectorsClient({
  initialConnectors,
  initialDashboard,
  accessToken,
}: ConnectorsClientProps) {
  const [connectors, setConnectors] = useState<ConnectorRecord[]>(initialConnectors);
  const [dashboard, setDashboard] = useState<TrendDashboardData>(initialDashboard);
  const [filter, setFilter] = useState<"all" | "shortlisted" | "dropped">("all");
  const [sourceFilter, setSourceFilter] = useState<string>("all");
  const [sortKey, setSortKey] = useState<
    "score" | "title" | "source" | "status" | "engagement" | "published_at" | "created_at"
  >("score");
  const [sortAsc, setSortAsc] = useState(false);
  const [pollingId, setPollingId] = useState<string | null>(null);
  const [showNew, setShowNew] = useState(false);
  const [name, setName] = useState("");
  const [type, setType] = useState("rss");
  const [url, setUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [remixTarget, setRemixTarget] = useState<{ url: string; title: string } | null>(null);

  const refreshDashboard = async () => {
    const dash = await apiFetch<TrendDashboardData>("/api/v1/connectors/items", accessToken);
    setDashboard(dash);
  };

  const handlePoll = async (id: string) => {
    setPollingId(id);
    setError(null);
    try {
      await apiFetch<TrendItemRecord[]>(`/api/v1/connectors/${id}/poll`, accessToken, {
        method: "POST",
      });
      await refreshDashboard();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Poll failed");
    } finally {
      setPollingId(null);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const created = await apiFetch<ConnectorRecord>("/api/v1/connectors", accessToken, {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          connector_type: type,
          endpoint_url: url.trim(),
          is_active: true,
          poll_interval_mins: 60,
        }),
      });
      setConnectors((prev) => [...prev, created]);
      setName("");
      setUrl("");
      setShowNew(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create connector");
    }
  };

  const handleDelete = async (id: string) => {
    await apiFetch<void>(`/api/v1/connectors/${id}`, accessToken, { method: "DELETE" });
    setConnectors((prev) => prev.filter((c) => c.id !== id));
    await refreshDashboard();
  };

  const visibleItems = dashboard.items
    .filter((i) => (filter === "all" || i.status === filter) && (sourceFilter === "all" || i.connector_name === sourceFilter))
    .sort((a, b) => {
      let cmp = 0;
      if (sortKey === "score") cmp = a.score - b.score;
      else if (sortKey === "title") cmp = a.title.localeCompare(b.title);
      else if (sortKey === "source") cmp = (a.connector_name || "").localeCompare(b.connector_name || "");
      else if (sortKey === "status") cmp = a.status.localeCompare(b.status);
      else if (sortKey === "engagement") cmp = (a.metrics?.engagement ?? 0) - (b.metrics?.engagement ?? 0);
      else if (sortKey === "published_at") {
        cmp = new Date(a.published_at || 0).getTime() - new Date(b.published_at || 0).getTime();
      } else if (sortKey === "created_at") {
        cmp = new Date(a.created_at || 0).getTime() - new Date(b.created_at || 0).getTime();
      }
      return sortAsc ? cmp : -cmp;
    });

  const toggleSort = (key: typeof sortKey) => {
    if (sortKey === key) setSortAsc((v) => !v);
    else {
      setSortKey(key);
      setSortAsc(false);
    }
  };

  const sourceNames = Array.from(new Set(dashboard.items.map((i) => i.connector_name).filter(Boolean))) as string[];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Trend Connectors & Scraping Analytics</h1>
          <p className="text-sm text-muted-foreground">
            Manage feed sources and audit every scraped signal, score, shortlist, and drop reason.
          </p>
        </div>
        <Button onClick={() => setShowNew((v) => !v)}>
          <Plus className="mr-2 h-4 w-4" />
          Add Connector
        </Button>
      </div>

      {/* Metrics Overview */}
      <div className="grid gap-4 sm:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Total Scraped</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="font-mono text-2xl font-bold">{dashboard.total_scraped}</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Shortlisted</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="font-mono text-2xl font-bold text-emerald-500">{dashboard.shortlisted_count}</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Dropped</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="font-mono text-2xl font-bold text-amber-500">{dashboard.dropped_count}</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Avg Relevance Score</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="font-mono text-2xl font-bold">{dashboard.avg_score}/100</p>
          </CardContent>
        </Card>
      </div>

      {showNew && (
        <Card className="border-primary/50">
          <CardHeader>
            <CardTitle className="text-base">New Trend Connector</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreate} className="grid gap-4 sm:grid-cols-3">
              <div className="space-y-1.5">
                <Label htmlFor="conn_name">Name</Label>
                <Input id="conn_name" value={name} onChange={(e) => setName(e.target.value)} required />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="conn_type">Type</Label>
                <select
                  id="conn_type"
                  value={type}
                  onChange={(e) => setType(e.target.value)}
                  className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                >
                  <option value="rss">RSS / Atom</option>
                  <option value="hacker_news">Hacker News</option>
                  <option value="github_trending">GitHub Trending</option>
                  <option value="reddit">Reddit JSON</option>
                  <option value="google_trends">Google Trends</option>
                  <option value="webhook">Webhook JSON</option>
                </select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="conn_url">Endpoint URL</Label>
                <Input id="conn_url" value={url} onChange={(e) => setUrl(e.target.value)} required />
              </div>
              <div className="sm:col-span-3 flex justify-end gap-2">
                <Button type="button" variant="ghost" onClick={() => setShowNew(false)}>
                  Cancel
                </Button>
                <Button type="submit">Save Connector</Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {error && <p className="text-sm text-red-500">{error}</p>}

      {/* Active Connectors */}
      <div id="sources" className="grid gap-4 md:grid-cols-3">
        {connectors.map((c) => (
          <Card key={c.id}>
            <CardHeader className="flex flex-row items-start justify-between pb-2">
              <div>
                <CardTitle className="text-base">{c.name}</CardTitle>
                <Badge variant="outline" className="mt-1">
                  {c.connector_type}
                </Badge>
              </div>
              <Button variant="ghost" size="sm" onClick={() => handleDelete(c.id)} title="Delete">
                <Trash2 className="h-4 w-4 text-red-400" />
              </Button>
            </CardHeader>
            <CardContent className="space-y-3">
              <p className="truncate text-xs text-muted-foreground">{c.endpoint_url}</p>
              <div className="flex items-center justify-between">
                <span className="text-xs text-muted-foreground">
                  {c.last_polled_at ? `Polled ${new Date(c.last_polled_at).toLocaleTimeString()}` : "Never polled"}
                </span>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={pollingId === c.id}
                  onClick={() => handlePoll(c.id)}
                >
                  <RefreshCw className={`mr-1.5 h-3.5 w-3.5 ${pollingId === c.id ? "animate-spin" : ""}`} />
                  {pollingId === c.id ? "Polling..." : "Poll Now"}
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Scraped & Scored Items Table */}
      <Card id="scraped">
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle className="text-base">Scraped Signals & Scoring Audit</CardTitle>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter by source"
              value={sourceFilter}
              onChange={(e) => setSourceFilter(e.target.value)}
              className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
            >
              <option value="all">All Sources</option>
              {sourceNames.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
            {(["all", "shortlisted", "dropped"] as const).map((tab) => (
              <Button
                key={tab}
                size="sm"
                variant={filter === tab ? "default" : "outline"}
                onClick={() => setFilter(tab)}
              >
                {tab.charAt(0).toUpperCase() + tab.slice(1)}
              </Button>
            ))}
          </div>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-border text-xs text-muted-foreground">
              <tr>
                <th className="py-2 pr-4 cursor-pointer" onClick={() => toggleSort("title")}>
                  <span className="inline-flex items-center gap-1">Signal Title <ArrowUpDown className="h-3 w-3" /></span>
                </th>
                <th className="py-2 pr-4 cursor-pointer" onClick={() => toggleSort("source")}>
                  <span className="inline-flex items-center gap-1">Source <ArrowUpDown className="h-3 w-3" /></span>
                </th>
                <th className="py-2 pr-4 cursor-pointer" onClick={() => toggleSort("score")}>
                  <span className="inline-flex items-center gap-1">Score <ArrowUpDown className="h-3 w-3" /></span>
                </th>
                <th className="py-2 pr-4 cursor-pointer" onClick={() => toggleSort("status")}>
                  <span className="inline-flex items-center gap-1">Status / Drop Reason <ArrowUpDown className="h-3 w-3" /></span>
                </th>
                <th className="py-2 pr-4 cursor-pointer" onClick={() => toggleSort("engagement")}>
                  <span className="inline-flex items-center gap-1">Metrics <ArrowUpDown className="h-3 w-3" /></span>
                </th>
                <th className="py-2 pr-4 cursor-pointer" onClick={() => toggleSort("published_at")}>
                  <span className="inline-flex items-center gap-1">Published <ArrowUpDown className="h-3 w-3" /></span>
                </th>
                <th className="py-2 pr-4 cursor-pointer" onClick={() => toggleSort("created_at")}>
                  <span className="inline-flex items-center gap-1">Created <ArrowUpDown className="h-3 w-3" /></span>
                </th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody>
              {visibleItems.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-6 text-center text-muted-foreground">
                    No scraped items yet. Click &quot;Poll Now&quot; on any connector above.
                  </td>
                </tr>
              ) : (
                visibleItems.map((item) => (
                  <tr key={item.id} className="border-b border-border/50 align-top">
                    <td className="py-2.5 pr-4 max-w-xs">
                      <a
                        href={item.url}
                        target="_blank"
                        rel="noreferrer"
                        className="font-medium hover:underline"
                      >
                        {item.title}
                      </a>
                    </td>
                    <td className="py-2.5 pr-4 text-xs text-muted-foreground">{item.connector_name}</td>
                    <td className="py-2.5 pr-4 font-mono font-semibold">{item.score}/100</td>
                    <td className="py-2.5 pr-4">
                      <Badge variant={item.status === "shortlisted" ? "default" : "warning"}>
                        {item.status}
                      </Badge>
                      {item.drop_reason && (
                        <p className="mt-1 text-xs text-muted-foreground">{item.drop_reason}</p>
                      )}
                    </td>
                    <td className="py-2.5 pr-4 text-xs text-muted-foreground">
                      <div>Eng: {item.metrics?.engagement ?? 0}</div>
                      {item.metrics?.age_hours != null && <div>Age: {item.metrics.age_hours}h</div>}
                    </td>
                    <td className="py-2.5 pr-4 text-xs text-muted-foreground whitespace-nowrap">
                      {item.published_at ? new Date(item.published_at).toLocaleDateString() : "—"}
                    </td>
                    <td className="py-2.5 pr-4 text-xs text-muted-foreground whitespace-nowrap">
                      {item.created_at ? new Date(item.created_at).toLocaleDateString() : "—"}
                    </td>
                    <td className="py-2.5">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => setRemixTarget({ url: item.url, title: item.title })}
                      >
                        Remix <Sparkles className="ml-1 h-3 w-3" />
                      </Button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <InlineRemixModal
        open={!!remixTarget}
        onClose={() => setRemixTarget(null)}
        accessToken={accessToken}
        sourceType="trend_radar"
        defaultUrl={remixTarget?.url || ""}
        defaultTitle={remixTarget?.title || ""}
      />
    </div>
  );
}
