import { notFound } from "next/navigation";
import { auth } from "@/auth";
import { AppShell } from "@/components/AppShell";
import { type JobDetailData } from "@/components/JobDetailClient";
import {
  JobTimelinePageClient,
  type JobAssetItem,
} from "@/components/timeline/JobTimelinePageClient";
import { type TimelineSegment } from "@/components/timeline/TimelineEditor";
import { apiFetch } from "@/lib/api";

interface StyleOption {
  id: string;
  name: string;
  style_spec?: { renderer?: string; motion_preset?: string };
}

export default async function JobTimelinePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const session = await auth();
  const accessToken = (session as { accessToken?: string } | null)?.accessToken || "";
  const { id } = await params;

  let detail: JobDetailData | null = null;
  let totalCostInr = "0";
  let segments: TimelineSegment[] = [];
  let styles: StyleOption[] = [];
  let assets: JobAssetItem[] = [];

  if (accessToken) {
    try {
      const [d, summary, segs, stList, astList] = await Promise.all([
        apiFetch<JobDetailData>(`/api/v1/seeds/jobs/${id}`, accessToken),
        apiFetch<{ total_cost_inr: string }>("/api/v1/ledger/summary", accessToken),
        apiFetch<TimelineSegment[]>(`/api/v1/jobs/${id}/segments`, accessToken).catch(() => []),
        apiFetch<StyleOption[]>("/api/v1/styles", accessToken).catch(() => []),
        apiFetch<JobAssetItem[]>(`/api/v1/jobs/${id}/assets`, accessToken).catch(() => []),
      ]);
      detail = d;
      totalCostInr = summary.total_cost_inr;
      segments = segs;
      styles = stList;
      assets = astList;
    } catch {
      detail = null;
    }
  }

  if (!detail) {
    notFound();
  }

  return (
    <AppShell totalCostInr={totalCostInr} userEmail={session?.user?.email}>
      <JobTimelinePageClient
        jobId={detail.job.id}
        topicTitle={detail.job.topic_title}
        creatorHandle={detail.job.creator_handle}
        stage={detail.job.stage}
        compiledPreviewKey={detail.job.artifacts?.compiled_preview_key || detail.job.artifacts?.top_preview_key}
        orderedStyleIds={detail.job.ordered_style_skill_ids || []}
        initialSegments={segments}
        initialStyles={styles}
        initialAssets={assets}
        accessToken={accessToken}
      />
    </AppShell>
  );
}
