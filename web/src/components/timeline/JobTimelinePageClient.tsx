"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowLeft, CheckCircle2, Layers } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useNotifications } from "@/components/NotificationsProvider";
import { TimelineEditor, type TimelineSegment } from "@/components/timeline/TimelineEditor";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export interface JobAssetItem {
  storage_key: string;
  source: string;
  search_keyword: string;
  metadata: Record<string, unknown>;
  in_use: boolean;
  used_at_timestamps: string[];
}

interface StyleItem {
  id: string;
  name: string;
  style_spec?: { renderer?: string; motion_preset?: string };
}

interface JobTimelinePageClientProps {
  jobId: string;
  topicTitle: string;
  creatorHandle: string;
  stage: string;
  compiledPreviewKey?: string | null;
  orderedStyleIds: string[];
  initialSegments: TimelineSegment[];
  initialStyles: StyleItem[];
  initialAssets: JobAssetItem[];
  accessToken: string;
}

export function JobTimelinePageClient({
  jobId,
  topicTitle,
  creatorHandle,
  stage,
  compiledPreviewKey,
  orderedStyleIds,
  initialSegments,
  initialStyles,
  initialAssets,
  accessToken,
}: JobTimelinePageClientProps) {
  const notifs = useNotifications();
  const [assets, setAssets] = useState<JobAssetItem[]>(initialAssets);
  const [styleIds, setStyleIds] = useState<string[]>(orderedStyleIds);

  const handleSaveStack = async (ids: string[]) => {
    setStyleIds(ids);
    await apiFetch(`/api/v1/styles/jobs/${jobId}/stack`, accessToken, {
      method: "PATCH",
      body: JSON.stringify({ ordered_style_skill_ids: ids }),
    });
    notifs?.pushNotification({
      level: "success",
      title: "Style Stack Updated",
      message: `${ids.length} style(s) attached to this job.`,
      job_id: jobId,
    });
  };

  const handleRegen = async () => {
    await apiFetch(`/api/v1/jobs/${jobId}/regenerate-visuals`, accessToken, { method: "POST" });
    const freshAssets = await apiFetch<JobAssetItem[]>(`/api/v1/jobs/${jobId}/assets`, accessToken).catch(
      () => assets
    );
    setAssets(freshAssets);
    notifs?.pushNotification({
      level: "info",
      title: "Visual Regeneration Scheduled",
      message: "Re-running micro-paced visual waterfall & storyboard preview.",
      job_id: jobId,
    });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <Link href={`/jobs/${jobId}`} className="inline-flex items-center gap-1 hover:text-foreground">
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Job Overview
            </Link>
            <span>/</span>
            <Badge variant="outline">{creatorHandle}</Badge>
            <Badge variant="secondary">{stage}</Badge>
          </div>
          <h1 className="text-xl font-bold tracking-tight">{topicTitle} — Timeline Editor</h1>
        </div>
        <Link href={`/jobs/${jobId}`}>
          <Button variant="outline" size="sm">
            Job Overview
          </Button>
        </Link>
      </div>

      <TimelineEditor
        jobId={jobId}
        accessToken={accessToken}
        initialSegments={initialSegments}
        compiledPreviewKey={compiledPreviewKey}
        availableStyles={initialStyles}
        orderedStyleIds={styleIds}
        onSaveStyleStack={handleSaveStack}
        onRegenerateVisuals={handleRegen}
        onNotify={(msg) =>
          notifs?.pushNotification({ level: "info", title: "Timeline", message: msg, job_id: jobId })
        }
      />

      <Card>
        <CardHeader className="py-3">
          <CardTitle className="flex items-center gap-2 text-base">
            <Layers className="h-4 w-4 text-primary" />
            Extracted &amp; Visual Assets ({assets.length})
          </CardTitle>
        </CardHeader>
        <CardContent>
          {assets.length === 0 ? (
            <p className="text-xs text-muted-foreground">No extracted or rendered assets yet.</p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {assets.map((asset) => (
                <div
                  key={asset.storage_key}
                  className={`rounded-lg border p-2.5 text-xs space-y-2 ${
                    asset.in_use
                      ? "border-2 border-emerald-500 bg-emerald-500/5"
                      : "border-border bg-muted/20"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1">
                    <Badge variant={asset.in_use ? "success" : "outline"} className="text-[10px]">
                      {asset.source}
                    </Badge>
                    {asset.in_use && (
                      <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-emerald-600 dark:text-emerald-400">
                        <CheckCircle2 className="h-3 w-3" /> In Use
                      </span>
                    )}
                  </div>
                  <p className="truncate font-mono text-[10px] text-muted-foreground" title={asset.storage_key}>
                    {asset.storage_key}
                  </p>
                  <div className="space-y-0.5 text-[11px]">
                    <p>
                      <span className="font-semibold">Keyword:</span> {asset.search_keyword || "—"}
                    </p>
                    <p>
                      <span className="font-semibold">Timestamps:</span>{" "}
                      {asset.used_at_timestamps.length > 0 ? asset.used_at_timestamps.join(", ") : "Unused"}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
