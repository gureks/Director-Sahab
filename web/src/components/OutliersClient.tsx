"use client";

import { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowUpDown,
  CheckCircle2,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  TrendingUp,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { InlineRemixModal } from "@/components/InlineRemixModal";
import { useNotifications } from "@/components/NotificationsProvider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export interface OutlierVideo {
  video_id: string;
  title: string;
  url: string;
  embed_url?: string | null;
  views: number;
  multiplier: number;
  duration_sec: number;
  published_at: string | null;
  status: string;
  drop_reason: string | null;
  hook_formula: string;
  summary: string;
}

export interface OutlierAnalysisRecord {
  id: string;
  creator_profile_url: string;
  creator_handle: string;
  sample_size: number;
  median_views: number;
  threshold_views: number;
  videos: OutlierVideo[];
  shortlisted_count: number;
  dropped_count: number;
  status?: string;
  error_message?: string | null;
  processing_steps?: string[];
  created_at: string;
}

function parseSafeDateMs(raw: string | null | undefined): number {
  if (!raw) return 0;
  const s = raw.trim();
  const iso = /^\d{8}$/.test(s) ? `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)}` : s;
  const ts = new Date(iso).getTime();
  return Number.isNaN(ts) ? 0 : ts;
}

function formatSafeDate(raw: string | null | undefined): string {
  const ms = parseSafeDateMs(raw);
  return ms > 0 ? new Date(ms).toLocaleDateString() : "—";
}

interface OutliersClientProps {
  initialAnalyses: OutlierAnalysisRecord[];
  accessToken: string;
}

export function OutliersClient({ initialAnalyses, accessToken }: OutliersClientProps) {
  const notifs = useNotifications();
  const [analyses, setAnalyses] = useState<OutlierAnalysisRecord[]>(initialAnalyses);
  const [selectedRun, setSelectedRun] = useState<OutlierAnalysisRecord | null>(null);
  const [selectedVideo, setSelectedVideo] = useState<OutlierVideo | null>(null);
  const [videoFilter, setVideoFilter] = useState<"all" | "shortlisted" | "dropped">("all");
  const [sortKey, setSortKey] = useState<"views" | "multiplier" | "title" | "status" | "published_at">("views");
  const [sortAsc, setSortAsc] = useState(false);
  const [creatorSortAsc, setCreatorSortAsc] = useState(false);
  const [profileUrl, setProfileUrl] = useState("");
  const [running, setRunning] = useState(false);
  const [repollingId, setRepollingId] = useState<string | null>(null);
  const [liveStage, setLiveStage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [remixTarget, setRemixTarget] = useState<{ url: string; title: string } | null>(null);

  const hasRunningAnalysis = analyses.some((a) => a.status === "running");

  useEffect(() => {
    if (!accessToken || !hasRunningAnalysis) return;
    const interval = setInterval(async () => {
      try {
        const fresh = await apiFetch<OutlierAnalysisRecord[]>("/api/v1/outliers", accessToken);
        setAnalyses(fresh);
        if (selectedRun) {
          const updated = fresh.find((r) => r.id === selectedRun.id);
          if (updated) setSelectedRun(updated);
        }
      } catch {
        // Ignore transient poll errors
      }
    }, 3000);
    return () => clearInterval(interval);
  }, [accessToken, hasRunningAnalysis, selectedRun]);

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    setRunning(true);
    setError(null);
    setLiveStage("Queued for background YouTube Shorts analysis...");
    try {
      const created = await apiFetch<OutlierAnalysisRecord>("/api/v1/outliers/analyze", accessToken, {
        method: "POST",
        body: JSON.stringify({ creator_profile_url: profileUrl.trim(), sample_size: 20, background: true }),
      });
      setLiveStage(
        created.status === "running"
          ? "Running in background — results update automatically even if you refresh."
          : "Analysis complete!"
      );
      setAnalyses((prev) => [created, ...prev]);
      setSelectedRun(created);
      setSelectedVideo(null);
      setProfileUrl("");
      notifs?.pushNotification({
        level: "info",
        title: "Creator Analysis Queued",
        message: `Analyzing ${created.creator_handle} in background...`,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Outlier analysis failed");
    } finally {
      setRunning(false);
    }
  };

  const handleRepoll = async (analysisId: string) => {
    setRepollingId(analysisId);
    setError(null);
    try {
      await apiFetch(`/api/v1/outliers/${analysisId}/reanalyze`, accessToken, { method: "POST" });
      notifs?.pushNotification({
        level: "info",
        title: "Outlier Re-Poll Queued",
        message: "Updating existing Shorts metrics and appending new Shorts in background...",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Re-poll failed");
    } finally {
      setRepollingId(null);
    }
  };

  const handleDeleteCreatorRun = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await apiFetch<void>(`/api/v1/outliers/${id}`, accessToken, { method: "DELETE" });
      setAnalyses((prev) => prev.filter((a) => a.id !== id));
      if (selectedRun?.id === id) {
        setSelectedRun(null);
        setSelectedVideo(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete creator analysis");
    }
  };

  const toggleSort = (key: typeof sortKey) => {
    if (sortKey === key) setSortAsc((v) => !v);
    else {
      setSortKey(key);
      setSortAsc(false);
    }
  };

  const totalScraped = analyses.reduce((acc, a) => acc + a.sample_size, 0);
  const totalShortlisted = analyses.reduce((acc, a) => acc + a.shortlisted_count, 0);
  const totalDropped = analyses.reduce((acc, a) => acc + a.dropped_count, 0);
  const allVideos = analyses.flatMap((a) => a.videos || []);
  const avgMultiplier =
    allVideos.length > 0
      ? (allVideos.reduce((acc, v) => acc + Number(v.multiplier || 0), 0) / allVideos.length).toFixed(2)
      : "0.00";

  const sortedAnalyses = [...analyses].sort((a, b) => {
    const cmp = new Date(a.created_at || 0).getTime() - new Date(b.created_at || 0).getTime();
    return creatorSortAsc ? cmp : -cmp;
  });

  const visibleVideos = (selectedRun?.videos || [])
    .filter((v) => videoFilter === "all" || v.status === videoFilter)
    .sort((a, b) => {
      let cmp = 0;
      if (sortKey === "views") cmp = a.views - b.views;
      else if (sortKey === "multiplier") cmp = a.multiplier - b.multiplier;
      else if (sortKey === "title") cmp = a.title.localeCompare(b.title);
      else if (sortKey === "status") cmp = a.status.localeCompare(b.status);
      else if (sortKey === "published_at") {
        cmp = parseSafeDateMs(a.published_at) - parseSafeDateMs(b.published_at);
      }
      return sortAsc ? cmp : -cmp;
    });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Creator Outlier Analytics</h1>
        <p className="text-sm text-muted-foreground">
          Inspects the last 20 Shorts per creator, computes median views, and surfaces &gt;= 3x statistical outliers.
        </p>
      </div>

      {/* Unified 4 KPI Metrics Cards (Matching Trend Connectors) */}
      <div className="grid gap-4 sm:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Total Scraped</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="font-mono text-2xl font-bold">{totalScraped}</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Shortlisted (&gt;=3x)</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="font-mono text-2xl font-bold text-emerald-500">{totalShortlisted}</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Dropped</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="font-mono text-2xl font-bold text-amber-500">{totalDropped}</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Avg Multiplier Score</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="font-mono text-2xl font-bold">{avgMultiplier}x</p>
          </CardContent>
        </Card>
      </div>

      {/* Analyze Form */}
      <Card>
        <CardContent className="pt-6 space-y-3">
          <form onSubmit={handleAnalyze} className="flex flex-wrap items-end gap-3">
            <div className="min-w-[260px] flex-1 space-y-1.5">
              <Label htmlFor="profile_url">YouTube Channel / Shorts URL</Label>
              <Input
                id="profile_url"
                value={profileUrl}
                onChange={(e) => setProfileUrl(e.target.value)}
                placeholder="https://www.youtube.com/@mkbhd/shorts"
                required
              />
            </div>
            <Button type="submit" disabled={running}>
              <Search className="mr-2 h-4 w-4" />
              {running ? "Analyzing 20 Shorts..." : "Analyze Last 20 Shorts"}
            </Button>
          </form>
          {running && liveStage && (
            <p className="text-xs font-medium text-primary animate-pulse">{liveStage}</p>
          )}
          {error && <p className="text-sm text-rose-500">{error}</p>}
        </CardContent>
      </Card>

      {/* Level 1: Grouped View */}
      {!selectedRun ? (
        <div id="grouped" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold">Analyzed Creators ({analyses.length})</h2>
            <Button
              size="sm"
              variant="outline"
              onClick={() => setCreatorSortAsc((v) => !v)}
            >
              <ArrowUpDown className="mr-1.5 h-3.5 w-3.5" />
              Created Date ({creatorSortAsc ? "Oldest" : "Newest"})
            </Button>
          </div>
          {analyses.length === 0 ? (
            <Card>
              <CardContent className="py-8 text-center text-sm text-muted-foreground">
                No creator analyses yet. Enter a YouTube Shorts URL above to begin.
              </CardContent>
            </Card>
          ) : (
            <div className="grid gap-4 md:grid-cols-3">
              {sortedAnalyses.map((run) => (
                <Card
                  key={run.id}
                  onClick={() => {
                    setSelectedRun(run);
                    setVideoFilter("all");
                  }}
                  className="cursor-pointer transition-colors hover:border-primary"
                >
                  <CardHeader className="flex flex-row items-start justify-between pb-2">
                    <CardTitle className="flex items-center gap-2 text-base truncate">
                      <TrendingUp className="h-4 w-4 shrink-0 text-primary" />
                      <span className="truncate">{run.creator_handle}</span>
                    </CardTitle>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={(e) => handleDeleteCreatorRun(run.id, e)}
                      title="Delete creator analysis"
                    >
                      <Trash2 className="h-4 w-4 text-rose-400" />
                    </Button>
                  </CardHeader>
                  <CardContent className="space-y-1 text-xs text-muted-foreground">
                    <div>Sample: {run.sample_size} Shorts</div>
                    <div>Median: {run.median_views.toLocaleString()} views</div>
                    <div>3x Threshold: {run.threshold_views.toLocaleString()} views</div>
                    <div>Created: {run.created_at ? new Date(run.created_at).toLocaleDateString() : "—"}</div>
                    <div className="flex items-center justify-between pt-2">
                      <div className="flex gap-1.5">
                        <Badge variant="success">{run.shortlisted_count} shortlisted</Badge>
                        <Badge variant="warning">{run.dropped_count} dropped</Badge>
                      </div>
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={repollingId === run.id}
                        onClick={(e) => {
                          e.stopPropagation();
                          handleRepoll(run.id);
                        }}
                      >
                        <RefreshCw className={`mr-1 h-3 w-3 ${repollingId === run.id ? "animate-spin" : ""}`} />
                        Poll
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>
      ) : (
        /* Level 2: Individual Creator View */
        <div id="creator" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setSelectedRun(null);
                setSelectedVideo(null);
              }}
            >
              <ArrowLeft className="mr-1.5 h-4 w-4" />
              All Creators
            </Button>
            <div className="flex flex-wrap items-center gap-1.5">
              <Button
                size="sm"
                variant="secondary"
                disabled={repollingId === selectedRun.id}
                onClick={() => handleRepoll(selectedRun.id)}
              >
                <RefreshCw className={`mr-1.5 h-3.5 w-3.5 ${repollingId === selectedRun.id ? "animate-spin" : ""}`} />
                {repollingId === selectedRun.id ? "Polling..." : "Poll Again (Update & Append)"}
              </Button>
              {(["all", "shortlisted", "dropped"] as const).map((tab) => (
                <Button
                  key={tab}
                  size="sm"
                  variant={videoFilter === tab ? "default" : "outline"}
                  onClick={() => setVideoFilter(tab)}
                >
                  {tab.charAt(0).toUpperCase() + tab.slice(1)}
                </Button>
              ))}
            </div>
          </div>

          {selectedRun.processing_steps && selectedRun.processing_steps.length > 0 && (
            <Card className="bg-muted/40">
              <CardContent className="pt-4 space-y-1">
                <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  Processing Trace
                </p>
                {selectedRun.processing_steps.map((step, idx) => (
                  <div key={idx} className="flex items-center gap-2 text-xs">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500 shrink-0" />
                    <span>{step}</span>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader>
              <CardTitle className="text-base">
                {selectedRun.creator_handle} — {selectedRun.sample_size} Shorts (Median:{" "}
                {selectedRun.median_views.toLocaleString()} · 3x: {selectedRun.threshold_views.toLocaleString()})
              </CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-border text-xs text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-3 cursor-pointer" onClick={() => toggleSort("title")}>
                      <span className="inline-flex items-center gap-1">
                        Short Title <ArrowUpDown className="h-3 w-3" />
                      </span>
                    </th>
                    <th className="py-2 pr-3 cursor-pointer" onClick={() => toggleSort("views")}>
                      <span className="inline-flex items-center gap-1">
                        Views <ArrowUpDown className="h-3 w-3" />
                      </span>
                    </th>
                    <th className="py-2 pr-3 cursor-pointer" onClick={() => toggleSort("multiplier")}>
                      <span className="inline-flex items-center gap-1">
                        Multiplier <ArrowUpDown className="h-3 w-3" />
                      </span>
                    </th>
                    <th className="py-2 pr-3 cursor-pointer" onClick={() => toggleSort("published_at")}>
                      <span className="inline-flex items-center gap-1">
                        Published <ArrowUpDown className="h-3 w-3" />
                      </span>
                    </th>
                    <th className="py-2 cursor-pointer" onClick={() => toggleSort("status")}>
                      <span className="inline-flex items-center gap-1">
                        Status / Drop Reason <ArrowUpDown className="h-3 w-3" />
                      </span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {visibleVideos.map((v, i) => (
                    <tr
                      key={`${v.video_id}-${i}`}
                      onClick={() => setSelectedVideo(v)}
                      className="cursor-pointer border-b border-border/50 hover:bg-muted/50 align-top"
                    >
                      <td className="py-2.5 pr-3 font-medium">{v.title}</td>
                      <td className="py-2.5 pr-3 font-mono">{v.views.toLocaleString()}</td>
                      <td className="py-2.5 pr-3 font-mono">{v.multiplier}x</td>
                      <td className="py-2.5 pr-3 text-xs text-muted-foreground whitespace-nowrap">
                        {formatSafeDate(v.published_at)}
                      </td>
                      <td className="py-2.5">
                        <Badge variant={v.status === "shortlisted" ? "success" : "warning"}>
                          {v.status}
                        </Badge>
                        {v.drop_reason && (
                          <p className="mt-1 text-xs text-muted-foreground">{v.drop_reason}</p>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Level 3: Right-Side Overlay Drawer for Individual Short */}
      {selectedVideo && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="fixed inset-0 bg-black/50" onClick={() => setSelectedVideo(null)} />
          <aside
            role="dialog"
            aria-label="Individual Video Analysis"
            className="relative z-10 flex h-full w-full max-w-md flex-col justify-between border-l border-border bg-card p-6 shadow-2xl overflow-y-auto"
          >
            <div className="space-y-4">
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-lg font-semibold leading-snug">{selectedVideo.title}</h3>
                <Button variant="ghost" size="sm" onClick={() => setSelectedVideo(null)} aria-label="Close drawer">
                  <X className="h-4 w-4" />
                </Button>
              </div>

              {selectedVideo.embed_url && (
                <div className="overflow-hidden rounded-lg border border-border bg-black aspect-[9/16] max-h-[340px] mx-auto">
                  <iframe
                    src={selectedVideo.embed_url}
                    title={selectedVideo.title}
                    className="h-full w-full"
                    allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                    allowFullScreen
                  />
                </div>
              )}

              <div className="flex flex-wrap gap-2">
                <Badge variant="outline">{selectedVideo.views.toLocaleString()} views</Badge>
                <Badge variant="info">{selectedVideo.multiplier}x median</Badge>
                <Badge variant={selectedVideo.status === "shortlisted" ? "success" : "warning"}>
                  {selectedVideo.status}
                </Badge>
              </div>

              <div className="space-y-1">
                <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Hook Formula</p>
                <p className="text-sm">{selectedVideo.hook_formula}</p>
              </div>

              <div className="space-y-1">
                <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Summary</p>
                <p className="text-sm text-muted-foreground">{selectedVideo.summary}</p>
              </div>

              {selectedVideo.drop_reason && (
                <div className="rounded-md bg-amber-500/10 p-3 text-xs text-amber-600 dark:text-amber-300">
                  <strong>Drop Reason:</strong> {selectedVideo.drop_reason}
                </div>
              )}
            </div>

            <div className="pt-6 space-y-2 border-t border-border">
              <Button
                className="w-full"
                onClick={() => setRemixTarget({ url: selectedVideo.url, title: selectedVideo.title })}
              >
                Inline Background Remix <Sparkles className="ml-1.5 h-4 w-4" />
              </Button>
              <a href={selectedVideo.url} target="_blank" rel="noreferrer" className="block">
                <Button variant="outline" className="w-full">
                  Open Original Short
                </Button>
              </a>
            </div>
          </aside>
        </div>
      )}

      <InlineRemixModal
        open={!!remixTarget}
        onClose={() => setRemixTarget(null)}
        accessToken={accessToken}
        sourceType="creator_audit"
        defaultUrl={remixTarget?.url || ""}
        defaultTitle={remixTarget?.title || ""}
      />
    </div>
  );
}
