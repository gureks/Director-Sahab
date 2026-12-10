"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Sparkles, CheckCircle2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

interface CreatorOption {
  id: string;
  handle: string;
  display_name: string;
}

export interface JobRecord {
  id: string;
  creator_handle: string | null;
  topic_title: string | null;
  stage: string;
  active_revision: number;
  created_at: string;
}

interface IntakeClientProps {
  creators: CreatorOption[];
  initialJobs: JobRecord[];
  accessToken: string;
  defaultUrl?: string;
  defaultTitle?: string;
}

export function IntakeClient({
  creators,
  initialJobs,
  accessToken,
  defaultUrl = "",
  defaultTitle = "",
}: IntakeClientProps) {
  const [sourceType, setSourceType] = useState<"direct_remix" | "trend_radar" | "creator_audit">("direct_remix");
  const [url, setUrl] = useState(defaultUrl);
  const [title, setTitle] = useState(defaultTitle);
  const [rawText, setRawText] = useState("");
  const [selectedCreators, setSelectedCreators] = useState<string[]>(() => creators.map((c) => c.id));
  const [jobs, setJobs] = useState<JobRecord[]>(initialJobs);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastSeedFacts, setLastSeedFacts] = useState<{ title: string; delta: string; verdict: string } | null>(null);

  const toggleCreator = (id: string) => {
    setSelectedCreators((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (selectedCreators.length === 0) {
      setError("Select at least 1 creator persona.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const res = await apiFetch<{
        topic_seed: { title: string; delta_proof: { delta_48h_metric?: string; fact_check_verdict?: string } };
        jobs: JobRecord[];
      }>("/api/v1/seeds/ingest", accessToken, {
        method: "POST",
        body: JSON.stringify({
          source_type: sourceType,
          url: url.trim() || null,
          title: title.trim() || null,
          raw_text: rawText.trim() || null,
          creator_ids: selectedCreators,
          run_in_background: true,
        }),
      });
      setJobs((prev) => [...res.jobs, ...prev]);
      setLastSeedFacts({
        title: res.topic_seed.title,
        delta: res.topic_seed.delta_proof?.delta_48h_metric || "",
        verdict: res.topic_seed.delta_proof?.fact_check_verdict || "verified",
      });
      setUrl("");
      setTitle("");
      setRawText("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ingestion failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Idea Intake & Multi-Creator Fan-Out</h1>
        <p className="text-sm text-muted-foreground">
          Source extraction and 48h Delta-Proof fact-checking run once per TopicSeed, then fan out per selected creator.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Ingest New TopicSeed</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleIngest} className="space-y-4">
            <div className="flex flex-wrap gap-2">
              {(
                [
                  ["direct_remix", "Direct Link Remix"],
                  ["trend_radar", "Trend Radar"],
                  ["creator_audit", "Creator Outlier"],
                ] as const
              ).map(([key, label]) => (
                <Button
                  key={key}
                  type="button"
                  size="sm"
                  variant={sourceType === key ? "default" : "outline"}
                  onClick={() => setSourceType(key)}
                >
                  {label}
                </Button>
              ))}
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="seed_url">Source URL</Label>
                <Input
                  id="seed_url"
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  placeholder="https://github.com/... or Reel/Short URL"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="seed_title">Title Override (Optional)</Label>
                <Input
                  id="seed_title"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Auto-extracted if blank"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="seed_notes">Raw Context / Notes (Optional)</Label>
              <Textarea
                id="seed_notes"
                value={rawText}
                onChange={(e) => setRawText(e.target.value)}
                placeholder="Paste transcript, key numbers, or angle..."
              />
            </div>

            <div className="space-y-2">
              <Label>Target Creator Personas ({selectedCreators.length} selected)</Label>
              <div className="flex flex-wrap gap-2">
                {creators.map((c) => {
                  const active = selectedCreators.includes(c.id);
                  return (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => toggleCreator(c.id)}
                      className={`rounded-lg border px-3 py-1.5 text-sm font-medium transition-colors ${
                        active
                          ? "border-primary bg-primary/15 text-primary"
                          : "border-border text-muted-foreground hover:bg-muted"
                      }`}
                    >
                      {c.display_name} ({c.handle})
                    </button>
                  );
                })}
              </div>
            </div>

            {error && <p className="text-sm text-red-500">{error}</p>}

            <Button type="submit" disabled={submitting}>
              <Sparkles className="mr-2 h-4 w-4" />
              {submitting ? "Fact-Checking & Fanning Out..." : "Run Delta-Proof & Fan Out Jobs"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {lastSeedFacts && (
        <Card className="border-emerald-500/40">
          <CardContent className="flex items-start gap-3 pt-6">
            <CheckCircle2 className="mt-0.5 h-5 w-5 text-emerald-500" />
            <div className="space-y-1">
              <p className="font-semibold">{lastSeedFacts.title}</p>
              <p className="text-xs text-muted-foreground">
                48h Delta-Proof ({lastSeedFacts.verdict}): {lastSeedFacts.delta}
              </p>
            </div>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Active Fanned-Out Production Jobs</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-border text-xs text-muted-foreground">
              <tr>
                <th className="py-2 pr-4">Topic</th>
                <th className="py-2 pr-4">Creator</th>
                <th className="py-2 pr-4">Stage</th>
                <th className="py-2 pr-4">Rev</th>
                <th className="py-2">Inspect</th>
              </tr>
            </thead>
            <tbody>
              {jobs.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-muted-foreground">
                    No jobs ingested yet.
                  </td>
                </tr>
              ) : (
                jobs.map((j) => (
                  <tr key={j.id} className="border-b border-border/50">
                    <td className="py-2 pr-4 font-medium">
                      <Link href={`/jobs/${j.id}`} className="hover:underline">
                        {j.topic_title}
                      </Link>
                    </td>
                    <td className="py-2 pr-4">
                      <Badge variant="secondary">{j.creator_handle}</Badge>
                    </td>
                    <td className="py-2 pr-4">
                      <Badge variant="outline">{j.stage}</Badge>
                    </td>
                    <td className="py-2 pr-4 font-mono text-xs">v{j.active_revision}</td>
                    <td className="py-2">
                      <Link href={`/jobs/${j.id}`}>
                        <Button size="sm" variant="outline">
                          Open <ArrowUpRight className="ml-1 h-3 w-3" />
                        </Button>
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
