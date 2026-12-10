"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Search, TrendingUp } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export interface OutlierVideo {
  video_id: string;
  title: string;
  url: string;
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
  created_at: string;
}

interface OutliersClientProps {
  initialAnalyses: OutlierAnalysisRecord[];
  accessToken: string;
}

export function OutliersClient({ initialAnalyses, accessToken }: OutliersClientProps) {
  const [analyses, setAnalyses] = useState<OutlierAnalysisRecord[]>(initialAnalyses);
  const [selectedRun, setSelectedRun] = useState<OutlierAnalysisRecord | null>(initialAnalyses[0] || null);
  const [selectedVideo, setSelectedVideo] = useState<OutlierVideo | null>(null);
  const [profileUrl, setProfileUrl] = useState("");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    setRunning(true);
    setError(null);
    try {
      const created = await apiFetch<OutlierAnalysisRecord>("/api/v1/outliers/analyze", accessToken, {
        method: "POST",
        body: JSON.stringify({ creator_profile_url: profileUrl.trim(), sample_size: 20 }),
      });
      setAnalyses((prev) => [created, ...prev]);
      setSelectedRun(created);
      setSelectedVideo(created.videos[0] || null);
      setProfileUrl("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Outlier analysis failed");
    } finally {
      setRunning(false);
    }
  };

  const totalAnalyzedVideos = analyses.reduce((acc, a) => acc + a.sample_size, 0);
  const totalShortlisted = analyses.reduce((acc, a) => acc + a.shortlisted_count, 0);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Creator Outlier Analytics Dashboard</h1>
        <p className="text-sm text-muted-foreground">
          Inspects the last 20 uploads per creator, computes median views, and surfaces &gt;= 3x statistical outliers.
        </p>
      </div>

      {/* Analyze Form */}
      <Card>
        <CardContent className="pt-6">
          <form onSubmit={handleAnalyze} className="flex flex-wrap items-end gap-3">
            <div className="min-w-[260px] flex-1 space-y-1.5">
              <Label htmlFor="profile_url">External Creator Profile / Channel URL</Label>
              <Input
                id="profile_url"
                value={profileUrl}
                onChange={(e) => setProfileUrl(e.target.value)}
                placeholder="https://www.youtube.com/@handle/shorts"
                required
              />
            </div>
            <Button type="submit" disabled={running}>
              <Search className="mr-2 h-4 w-4" />
              {running ? "Analyzing 20 uploads..." : "Analyze Last 20 Uploads"}
            </Button>
          </form>
          {error && <p className="mt-2 text-sm text-red-500">{error}</p>}
        </CardContent>
      </Card>

      {/* Grouped View */}
      <div id="grouped" className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">Grouped Creator Runs ({analyses.length})</h2>
          <span className="text-xs text-muted-foreground">
            {totalAnalyzedVideos} videos analyzed · {totalShortlisted} outliers shortlisted
          </span>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          {analyses.map((run) => (
            <Card
              key={run.id}
              onClick={() => {
                setSelectedRun(run);
                setSelectedVideo(run.videos[0] || null);
              }}
              className={`cursor-pointer transition-colors ${
                selectedRun?.id === run.id ? "border-primary" : "hover:border-primary/50"
              }`}
            >
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center justify-between text-base">
                  <span>{run.creator_handle}</span>
                  <TrendingUp className="h-4 w-4 text-primary" />
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-1 text-xs text-muted-foreground">
                <div>Median: {run.median_views.toLocaleString()} views</div>
                <div>3x Threshold: {run.threshold_views.toLocaleString()} views</div>
                <div className="flex gap-2 pt-1">
                  <Badge variant="default">{run.shortlisted_count} shortlisted</Badge>
                  <Badge variant="warning">{run.dropped_count} dropped</Badge>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      </div>

      {/* Individual Creator View + Individual Video View */}
      {selectedRun && (
        <div id="creator" className="grid gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle className="text-base">
                {selectedRun.creator_handle} — {selectedRun.sample_size} Uploads Analyzed
              </CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-border text-xs text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-3">Video Title</th>
                    <th className="py-2 pr-3">Views</th>
                    <th className="py-2 pr-3">Multiplier</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {selectedRun.videos.map((v, i) => (
                    <tr
                      key={`${v.video_id}-${i}`}
                      onClick={() => setSelectedVideo(v)}
                      className={`cursor-pointer border-b border-border/50 hover:bg-muted/50 ${
                        selectedVideo?.title === v.title ? "bg-muted/60" : ""
                      }`}
                    >
                      <td className="py-2 pr-3 font-medium">{v.title}</td>
                      <td className="py-2 pr-3 font-mono">{v.views.toLocaleString()}</td>
                      <td className="py-2 pr-3 font-mono">{v.multiplier}x</td>
                      <td className="py-2">
                        <Badge variant={v.status === "shortlisted" ? "default" : "warning"}>
                          {v.status}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>

          <Card id="video">
            <CardHeader>
              <CardTitle className="text-base">Individual Video Analysis</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              {selectedVideo ? (
                <>
                  <p className="font-semibold">{selectedVideo.title}</p>
                  <div className="flex flex-wrap gap-2">
                    <Badge variant="outline">{selectedVideo.views.toLocaleString()} views</Badge>
                    <Badge variant="secondary">{selectedVideo.multiplier}x median</Badge>
                  </div>
                  <p className="text-xs text-muted-foreground">{selectedVideo.hook_formula}</p>
                  <p className="text-xs">{selectedVideo.summary}</p>
                  {selectedVideo.drop_reason && (
                    <p className="rounded-md bg-amber-500/10 p-2 text-xs text-amber-600">
                      Drop Reason: {selectedVideo.drop_reason}
                    </p>
                  )}
                  <Link
                    href={`/intake?url=${encodeURIComponent(selectedVideo.url)}&title=${encodeURIComponent(selectedVideo.title)}`}
                  >
                    <Button size="sm" className="mt-2 w-full">
                      Remix in Intake <ArrowUpRight className="ml-1.5 h-3.5 w-3.5" />
                    </Button>
                  </Link>
                </>
              ) : (
                <p className="text-xs text-muted-foreground">Select a video row to inspect details.</p>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
