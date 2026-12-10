"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  AlertCircle,
  ArrowLeft,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Edit3,
  ExternalLink,
  Film,
  Lock,
  MessageSquarePlus,
  PlayCircle,
  RefreshCw,
  Sparkles,
  Trash2,
  Volume2,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useNotifications } from "@/components/NotificationsProvider";
import { AssetActions } from "@/components/pipeline/AssetActions";
import { TimelineEditor } from "@/components/timeline/TimelineEditor";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

const PIPELINE_STAGES = [
  { key: "IDEA_INBOX", label: "Idea Inbox" },
  { key: "SCRIPT_REVIEW", label: "Script & Hook Review" },
  { key: "VOICE_AUDITION", label: "Voice Audition (HITL)" },
  { key: "STORYBOARD_VISUALS", label: "Storyboard & Visuals" },
  { key: "AVATAR_RENDERING", label: "Avatar Rendering (Paid Gate)" },
  { key: "READY_TO_PUBLISH", label: "Ready to Publish" },
  { key: "PUBLISHED_LIVE", label: "Published & Live" },
];

export interface JobDetailData {
  job: {
    id: string;
    creator_handle: string;
    topic_title: string;
    stage: string;
    active_revision: number;
    selected_hook_index?: number | null;
    speech_rate_override?: number | null;
    artifacts?: {
      audio_status?: string;
      audio_error?: string | null;
      current_substep?: string | null;
      task_logs?: Array<{ step: string; status: string; detail: string; timestamp: string }>;
      hooks_audio?: string[];
      body_audio_key?: string;
      master_audio_key?: string;
      compiled_preview_key?: string;
      final_video_key?: string;
      avatar_video_key?: string;
      top_preview_key?: string;
    };
    ordered_style_skill_ids?: string[];
  };
  topic_seed: {
    id: string;
    source_type: string;
    source_url: string | null;
    title: string;
    extracted_facts: { facts?: string[]; raw_excerpt?: string };
    delta_proof: {
      delta_48h_metric?: string;
      fact_check_verdict?: string;
      verification_notes?: string;
      grounding_queries?: string[];
      grounding_sources?: Array<{ title: string; uri: string }>;
    };
  };
  revisions: Array<{
    id: string;
    revision_number: number;
    hooks: Array<{
      display_text: string;
      phonetic_text: string;
      hook_framework?: string;
      attention_score?: number;
      audio_key?: string | null;
      approved?: boolean;
    }>;
    body_display_text: string;
    body_phonetic_text: string;
  }>;
  feedback_events: Array<{
    id: string;
    stage: string;
    raw_feedback: string;
    parsed_directives: { directives?: Array<Record<string, unknown>>; rerun_from_stage?: string };
    created_at: string;
  }>;
}

export function JobDetailClient({
  initialDetail,
  accessToken,
}: {
  initialDetail: JobDetailData;
  accessToken: string;
}) {
  const router = useRouter();
  const notifs = useNotifications();
  const [detail, setDetail] = useState<JobDetailData>(initialDetail);
  const [runningAuto, setRunningAuto] = useState(false);
  const [approvingHook, setApprovingHook] = useState<number | null>(null);
  const [editing, setEditing] = useState(false);
  const [taskDrawerOpen, setTaskDrawerOpen] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  const handleManualRefresh = async () => {
    setRefreshing(true);
    try {
      await refreshDetail();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to refresh job");
    } finally {
      setRefreshing(false);
    }
  };
  const [editTitle, setEditTitle] = useState(initialDetail.job.topic_title);
  const [editRate, setEditRate] = useState(String(initialDetail.job.speech_rate_override ?? "1.15"));
  const [savingEdit, setSavingEdit] = useState(false);
  const [feedbackText, setFeedbackText] = useState("");
  const [submittingFb, setSubmittingFb] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const currentIdx = PIPELINE_STAGES.findIndex((s) => s.key === detail.job.stage);
  const audioStatus = detail.job.artifacts?.audio_status;
  const audioError = detail.job.artifacts?.audio_error;
  const currentSubstep = detail.job.artifacts?.current_substep;
  const taskLogs = detail.job.artifacts?.task_logs || [];
  const hooksCount = detail.job.artifacts?.hooks_audio?.length || 0;
  const totalAssets = hooksCount + (detail.job.artifacts?.body_audio_key ? 1 : 0);
  const audioReady = audioStatus === "ready" && totalAssets > 0;

  const defaultExpandedKey = (() => {
    const st = detail.job.stage;
    if (st === "AVATAR_RENDERING" || st === "READY_TO_PUBLISH" || st === "PUBLISHED_LIVE") return "render";
    if (st === "STORYBOARD_VISUALS") return "timeline";
    return "hooks";
  })();

  const [openSections, setOpenSections] = useState<Record<string, boolean>>({
    render: defaultExpandedKey === "render",
    timeline: defaultExpandedKey === "timeline",
    assets: false,
    hooks: defaultExpandedKey === "hooks",
    feedback: false,
    delta: false,
  });

  const [jobStyles, setJobStyles] = useState<Array<{ id: string; name: string; style_spec?: { renderer?: string; motion_preset?: string } }>>([]);
  const [selectedStyleIds, setSelectedStyleIds] = useState<string[]>(initialDetail.job.ordered_style_skill_ids || []);
  const [jobAssets, setJobAssets] = useState<Array<{ storage_key: string; source: string; search_keyword: string; metadata: Record<string, unknown>; in_use: boolean; used_at_timestamps: string[] }>>([]);

  useEffect(() => {
    if (!accessToken) return;
    apiFetch<Array<{ id: string; name: string; style_spec?: { renderer?: string; motion_preset?: string } }>>(
      "/api/v1/styles",
      accessToken
    ).then(setJobStyles).catch(() => {});
    apiFetch<Array<{ storage_key: string; source: string; search_keyword: string; metadata: Record<string, unknown>; in_use: boolean; used_at_timestamps: string[] }>>(
      `/api/v1/jobs/${detail.job.id}/assets`,
      accessToken
    ).then(setJobAssets).catch(() => {});
  }, [accessToken, detail.job.id]);

  const handleSaveJobStyleStack = async (ids: string[]) => {
    setSelectedStyleIds(ids);
    await apiFetch(`/api/v1/styles/jobs/${detail.job.id}/stack`, accessToken, {
      method: "PATCH",
      body: JSON.stringify({ ordered_style_skill_ids: ids }),
    });
    notifs?.pushNotification({
      level: "success",
      title: "Style Stack Updated",
      message: `${ids.length} design skill(s) attached to this job.`,
      job_id: detail.job.id,
    });
  };

  const handleRegenerateJobVisuals = async () => {
    await apiFetch(`/api/v1/jobs/${detail.job.id}/regenerate-visuals`, accessToken, { method: "POST" });
    notifs?.pushNotification({
      level: "info",
      title: "Storyboard Rendering Started",
      message: "Re-running micro-paced visual waterfall & storyboard preview.",
      job_id: detail.job.id,
    });
    setTimeout(() => {
      refreshDetail().catch(() => {});
    }, 2500);
  };

  const toggleSection = (key: string) =>
    setOpenSections((prev) => ({ ...prev, [key]: !prev[key] }));

  const refreshDetail = async () => {
    const fresh = await apiFetch<JobDetailData>(`/api/v1/seeds/jobs/${detail.job.id}`, accessToken);
    setDetail(fresh);
  };

  const handleAutoAdvance = async () => {
    setRunningAuto(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/seeds/jobs/${detail.job.id}/auto-advance`, accessToken, { method: "POST" });
      notifs?.pushNotification({
        level: "info",
        title: "Auto-Pipeline Started",
        message: "Generating script & synthesizing VoiceStudio audio...",
        job_id: detail.job.id,
      });
      setTimeout(() => {
        refreshDetail().catch(() => {});
      }, 2000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Auto-advance failed");
    } finally {
      setRunningAuto(false);
    }
  };

  const handleApproveHook = async (hookIndex: number) => {
    if (!audioReady) return;
    setApprovingHook(hookIndex);
    setError(null);
    try {
      await apiFetch(`/api/v1/seeds/jobs/${detail.job.id}/approve-hook`, accessToken, {
        method: "POST",
        body: JSON.stringify({ hook_index: hookIndex }),
      });
      await refreshDetail();
      notifs?.pushNotification({
        level: "success",
        title: `Hook ${hookIndex} Approved`,
        message: "Approved across revisions. Job advanced to Storyboard & Visuals.",
        job_id: detail.job.id,
        stage: "STORYBOARD_VISUALS",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Hook approval failed");
    } finally {
      setApprovingHook(null);
    }
  };

  const handleDeleteJob = async () => {
    try {
      await apiFetch(`/api/v1/seeds/jobs/${detail.job.id}`, accessToken, { method: "DELETE" });
      notifs?.pushNotification({
        level: "info",
        title: "Job Deleted",
        message: `Removed ${detail.job.topic_title}`,
      });
      router.push("/pipeline");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete job");
    }
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingEdit(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/seeds/jobs/${detail.job.id}`, accessToken, {
        method: "PATCH",
        body: JSON.stringify({
          topic_title: editTitle.trim(),
          speech_rate_override: Number(editRate),
        }),
      });
      await refreshDetail();
      setEditing(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update job");
    } finally {
      setSavingEdit(false);
    }
  };

  const handleFeedback = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!feedbackText.trim()) return;
    setSubmittingFb(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/jobs/${detail.job.id}/feedback`, accessToken, {
        method: "POST",
        body: JSON.stringify({ swipe_direction: "up", raw_feedback: feedbackText.trim() }),
      });
      setFeedbackText("");
      await refreshDetail();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Feedback submission failed");
    } finally {
      setSubmittingFb(false);
    }
  };

  const renderPrimaryCta = () => {
    if (detail.revisions.length === 0 || detail.job.stage === "IDEA_INBOX" || detail.job.stage === "SCRIPT_REVIEW") {
      return (
        <Button onClick={handleAutoAdvance} disabled={runningAuto}>
          <Sparkles className="mr-2 h-4 w-4" />
          {runningAuto ? "Generating Audio..." : "Run Auto-Pipeline to Voice Audition"}
        </Button>
      );
    }
    if (detail.job.stage === "VOICE_AUDITION" && audioReady) {
      return (
        <Button onClick={() => document.getElementById("hooks-section")?.scrollIntoView({ behavior: "smooth" })}>
          <PlayCircle className="mr-2 h-4 w-4" />
          Audition & Approve Hook Below
        </Button>
      );
    }
    return (
      <Button variant="secondary" onClick={handleAutoAdvance} disabled={runningAuto}>
        <Sparkles className="mr-2 h-4 w-4" />
        {audioStatus === "generating" ? "Generating Audio..." : "Re-Run Script & Audio"}
      </Button>
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1.5">
          <Link href="/pipeline" className="inline-flex items-center text-xs text-muted-foreground hover:text-foreground">
            <ArrowLeft className="mr-1 h-3.5 w-3.5" /> Back to Gate Dashboard
          </Link>
          <h1 className="text-2xl font-bold tracking-tight">{detail.job.topic_title}</h1>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="info">{detail.job.creator_handle}</Badge>
            <Badge variant="default">{detail.job.stage}</Badge>
            <Badge variant="secondary">Rev {detail.job.active_revision}</Badge>
            <Badge variant={totalAssets > 0 ? "success" : "outline"}>{totalAssets} audio assets</Badge>
            {detail.job.selected_hook_index && (
              <Badge variant="success">Approved Hook #{detail.job.selected_hook_index}</Badge>
            )}
          </div>
          {currentSubstep && (
            <p className="text-xs font-medium text-sky-600 dark:text-sky-400">
              Sub-step: {currentSubstep}
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={handleManualRefresh} disabled={refreshing} aria-label="Refresh job">
            <RefreshCw className={`mr-1.5 h-4 w-4 ${refreshing ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Button variant="outline" size="sm" onClick={() => setTaskDrawerOpen(true)}>
            <Activity className="mr-1.5 h-4 w-4" />
            Task Details ({taskLogs.length})
          </Button>
          <Button variant="outline" size="sm" onClick={() => setEditing((v) => !v)}>
            <Edit3 className="mr-1.5 h-4 w-4" />
            Edit
          </Button>
          <Button variant="outline" size="sm" onClick={handleDeleteJob} className="text-rose-500">
            <Trash2 className="mr-1.5 h-4 w-4" />
            Delete
          </Button>
          {renderPrimaryCta()}
        </div>
      </div>

      {/* Audio Synthesis Status Banner */}
      <Card
        className={
          audioStatus === "error"
            ? "border-rose-500/40 bg-rose-500/5"
            : audioStatus === "ready"
              ? "border-emerald-500/40 bg-emerald-500/5"
              : "border-sky-500/30 bg-sky-500/5"
        }
      >
        <CardContent className="flex flex-wrap items-center justify-between gap-3 py-4 text-sm">
          <div className="flex items-center gap-2.5">
            {audioStatus === "error" ? (
              <AlertCircle className="h-5 w-5 text-rose-500 shrink-0" />
            ) : (
              <Volume2 className="h-5 w-5 text-primary shrink-0" />
            )}
            <div>
              <p className="font-semibold">
                VoiceStudio Audio:{" "}
                <span className="uppercase">
                  {audioStatus === "generating" ? "generating audio" : audioStatus || "generating audio"}
                </span>{" "}
                ({totalAssets} files)
              </p>
              {audioError && <p className="text-xs text-rose-500">{audioError}</p>}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {(detail.job.artifacts?.master_audio_key || detail.job.artifacts?.body_audio_key) && (
              <div className="flex flex-wrap items-center gap-2">
                <audio
                  controls
                  className="h-8 max-w-xs"
                  src={`/api/assets/${detail.job.artifacts.master_audio_key || detail.job.artifacts.body_audio_key}`}
                />
                <AssetActions
                  assetKey={(detail.job.artifacts.master_audio_key || detail.job.artifacts.body_audio_key)!}
                  title={`${detail.job.topic_title} - Master Audio`}
                  onNotify={(msg) => notifs?.pushNotification({ level: "info", title: "Asset", message: msg, job_id: detail.job.id })}
                />
              </div>
            )}
            {(detail.job.artifacts?.hooks_audio || []).map((hk, hIdx) => (
              <div key={hk} className="flex items-center gap-1.5 rounded border border-border bg-muted/30 px-2 py-1 text-[11px]">
                <span className="font-medium">Hook {hIdx + 1}</span>
                <audio controls className="h-7 w-36" src={`/api/assets/${hk}`} />
                <AssetActions
                  assetKey={hk}
                  title={`${detail.job.topic_title} - Hook ${hIdx + 1}`}
                  onNotify={(msg) => notifs?.pushNotification({ level: "info", title: "Asset", message: msg, job_id: detail.job.id })}
                />
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {editing && (
        <Card className="border-primary/50">
          <CardHeader>
            <CardTitle className="text-base">Edit Job Details</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSaveEdit} className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="edit_title">Topic Title</Label>
                <Input id="edit_title" value={editTitle} onChange={(e) => setEditTitle(e.target.value)} required />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="edit_rate">Speech Rate Override (0.70x - 2.00x)</Label>
                <Input
                  id="edit_rate"
                  type="number"
                  step="0.05"
                  min="0.7"
                  max="2.0"
                  value={editRate}
                  onChange={(e) => setEditRate(e.target.value)}
                />
              </div>
              <div className="sm:col-span-2 flex justify-end gap-2">
                <Button type="button" variant="ghost" onClick={() => setEditing(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={savingEdit}>
                  {savingEdit ? "Saving..." : "Save Changes"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Live Stage Pipeline */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-sm">Live Pipeline Stage Status</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid gap-2 sm:grid-cols-4 lg:grid-cols-7">
            {PIPELINE_STAGES.map((stage, idx) => {
              const done = idx < currentIdx;
              const active = idx === currentIdx;
              const isPaidGate = stage.key === "AVATAR_RENDERING" && idx > currentIdx;
              return (
                <div
                  key={stage.key}
                  className={`rounded-lg border p-2.5 text-xs ${
                    active
                      ? "border-primary bg-primary/10 font-semibold"
                      : done
                        ? "border-emerald-500/40 bg-emerald-500/5"
                        : "border-border text-muted-foreground"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span>
                      {idx + 1}. {stage.label}
                    </span>
                    {done && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500 shrink-0" />}
                    {isPaidGate && <Lock className="h-3.5 w-3.5 text-amber-500 shrink-0" />}
                  </div>
                </div>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {error && <p className="text-sm text-rose-500">{error}</p>}

      {/* 1. Latest-first: Final Render & Gate-Locked Avatar */}
      <Card id="render-section">
        <CardHeader
          className="cursor-pointer select-none py-3"
          onClick={() => toggleSection("render")}
        >
          <div className="flex items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2 text-base">
              {openSections.render ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
              <Film className="h-4 w-4 text-primary" />
              Final Composite & Avatar Render
              {defaultExpandedKey === "render" && <Badge variant="warning">Action Needed</Badge>}
            </CardTitle>
            <Badge variant="outline">
              {detail.job.artifacts?.final_video_key ? "Rendered" : "Gate Locked"}
            </Badge>
          </div>
        </CardHeader>
        {openSections.render && (
          <CardContent className="space-y-3 text-sm">
            {detail.job.artifacts?.final_video_key ? (
              <div className="space-y-2">
                <video
                  controls
                  className="max-h-96 rounded-lg border border-border bg-black"
                  src={`/api/assets/${detail.job.artifacts.final_video_key}`}
                />
                <AssetActions
                  assetKey={detail.job.artifacts.final_video_key}
                  title={`${detail.job.topic_title} - Final 1080x1920`}
                  onNotify={(msg) => notifs?.pushNotification({ level: "info", title: "Asset", message: msg, job_id: detail.job.id })}
                />
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">
                HeyGen Avatar III &amp; FFmpeg 1080x1920 split-screen render is gated until stage reaches AVATAR_RENDERING and user approves spend.
              </p>
            )}
            {detail.job.artifacts?.top_preview_key && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border p-2 text-xs">
                <span>Top B-Roll Preview MP4</span>
                <AssetActions
                  assetKey={detail.job.artifacts.top_preview_key}
                  title={`${detail.job.topic_title} - Top B-Roll`}
                  onNotify={(msg) => notifs?.pushNotification({ level: "info", title: "Asset", message: msg, job_id: detail.job.id })}
                />
              </div>
            )}
            {detail.job.artifacts?.avatar_video_key && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border p-2 text-xs">
                <span>Bottom Avatar MP4</span>
                <AssetActions
                  assetKey={detail.job.artifacts.avatar_video_key}
                  title={`${detail.job.topic_title} - Avatar`}
                  onNotify={(msg) => notifs?.pushNotification({ level: "info", title: "Asset", message: msg, job_id: detail.job.id })}
                />
              </div>
            )}
          </CardContent>
        )}
      </Card>

      {/* 2. Latest-first: Line-by-Line Timestamped Timeline Editor */}
      <Card id="timeline-section">
        <CardHeader
          className="cursor-pointer select-none py-3"
          onClick={() => toggleSection("timeline")}
        >
          <div className="flex items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2 text-base">
              {openSections.timeline ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
              Timestamped Timeline &amp; Storyboard
              {defaultExpandedKey === "timeline" && <Badge variant="warning">Action Needed</Badge>}
            </CardTitle>
            <div className="flex items-center gap-2" onClick={(e) => e.stopPropagation()}>
              <Link href={`/jobs/${detail.job.id}/timeline`}>
                <Button size="sm" variant="outline" className="h-7 text-xs">
                  Open Full Timeline Editor
                </Button>
              </Link>
            </div>
          </div>
        </CardHeader>
        {openSections.timeline && (
          <CardContent id="timeline-editor-mount">
            <TimelineEditor
              jobId={detail.job.id}
              accessToken={accessToken}
              compiledPreviewKey={detail.job.artifacts?.compiled_preview_key || detail.job.artifacts?.top_preview_key}
              availableStyles={jobStyles}
              orderedStyleIds={selectedStyleIds}
              onSaveStyleStack={handleSaveJobStyleStack}
              onRegenerateVisuals={handleRegenerateJobVisuals}
              onNotify={(msg) =>
                notifs?.pushNotification({
                  level: "info",
                  title: "Timeline",
                  message: msg,
                  job_id: detail.job.id,
                })
              }
            />
          </CardContent>
        )}
      </Card>

      {/* Extracted & Visual Assets Gallery */}
      <Card id="assets-section">
        <CardHeader
          className="cursor-pointer select-none py-3"
          onClick={() => toggleSection("assets")}
        >
          <div className="flex items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2 text-base">
              {openSections.assets ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
              Extracted &amp; Visual Assets ({jobAssets.length})
            </CardTitle>
            <Badge variant="outline">
              {jobAssets.filter((a) => a.in_use).length} In Use
            </Badge>
          </div>
        </CardHeader>
        {openSections.assets && (
          <CardContent>
            {jobAssets.length === 0 ? (
              <p className="text-xs text-muted-foreground">No extracted or rendered assets yet.</p>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {jobAssets.map((asset) => (
                  <div
                    key={asset.storage_key}
                    className={`rounded-lg border p-2.5 text-xs space-y-1.5 ${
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
                        <span className="text-[10px] font-semibold text-emerald-600 dark:text-emerald-400">
                          In Use
                        </span>
                      )}
                    </div>
                    <p className="truncate font-mono text-[10px] text-muted-foreground" title={asset.storage_key}>
                      {asset.storage_key}
                    </p>
                    <p className="text-[11px]">
                      <span className="font-semibold">Keyword:</span> {asset.search_keyword || "—"}
                    </p>
                    <p className="text-[11px]">
                      <span className="font-semibold">Timestamps:</span>{" "}
                      {asset.used_at_timestamps.length > 0 ? asset.used_at_timestamps.join(", ") : "Unused"}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        )}
      </Card>

      {/* 3. Script Revisions + Voice Audition + Approve Hook */}
      <Card id="hooks-section">
        <CardHeader
          className="cursor-pointer select-none py-3"
          onClick={() => toggleSection("hooks")}
        >
          <div className="flex items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2 text-base">
              {openSections.hooks ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
              Script &amp; 3-Second Hooks ({detail.revisions.length} revisions)
              {defaultExpandedKey === "hooks" && <Badge variant="warning">Action Needed</Badge>}
            </CardTitle>
          </div>
        </CardHeader>
        {openSections.hooks && <CardContent className="space-y-4">
          {detail.revisions.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No script generated yet. Click &quot;Run Auto-Pipeline to Voice Audition&quot; above.
            </p>
          ) : (
            detail.revisions.map((rev) => (
              <div key={rev.id} className="space-y-3 rounded-lg border border-border p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="outline">Revision {rev.revision_number}</Badge>
                  {rev.hooks?.[0]?.hook_framework && (
                    <Badge variant="info">Framework: {rev.hooks[0].hook_framework}</Badge>
                  )}
                </div>
                <div className="grid gap-3 md:grid-cols-3">
                  {rev.hooks.map((h, i) => {
                    const hookNum = i + 1;
                    const isSelected = detail.job.selected_hook_index === hookNum || h.approved;
                    return (
                      <div
                        key={i}
                        className={`flex flex-col justify-between rounded-md border p-3 text-xs space-y-2 ${
                          isSelected ? "border-emerald-500 bg-emerald-500/5" : "border-border bg-muted/40"
                        }`}
                      >
                        <div className="space-y-1.5">
                          <div className="flex items-center justify-between gap-1">
                            <span className="font-semibold">Hook {hookNum}</span>
                            {h.attention_score != null && (
                              <Badge variant="warning">Attn: {h.attention_score}/100</Badge>
                            )}
                          </div>
                          {h.hook_framework && (
                            <Badge variant="secondary" className="text-[10px]">
                              {h.hook_framework}
                            </Badge>
                          )}
                          <p>{h.display_text}</p>
                          {h.audio_key && (
                            <div className="mt-2 space-y-1.5">
                              <audio controls className="h-8 w-full" src={`/api/assets/${h.audio_key}`} />
                              <AssetActions
                                assetKey={h.audio_key}
                                title={`${detail.job.topic_title} - Hook ${hookNum}`}
                                onNotify={(msg) => notifs?.pushNotification({ level: "info", title: "Asset", message: msg, job_id: detail.job.id })}
                              />
                            </div>
                          )}
                        </div>
                        <Button
                          size="sm"
                          variant={isSelected ? "secondary" : "default"}
                          disabled={!audioReady || approvingHook === hookNum}
                          onClick={() => handleApproveHook(hookNum)}
                        >
                          <Check className="mr-1.5 h-3.5 w-3.5" />
                          {!audioReady
                            ? "Generating audio..."
                            : approvingHook === hookNum
                              ? "Approving..."
                              : isSelected
                                ? `Hook ${hookNum} Approved`
                                : `Approve Hook ${hookNum}`}
                        </Button>
                      </div>
                    );
                  })}
                </div>
                <div className="space-y-1 text-xs">
                  <p className="font-semibold">Body Script</p>
                  <p>{rev.body_display_text}</p>
                </div>
              </div>
            ))
          )}
        </CardContent>}
      </Card>

      {/* 4. Instructional Feedback Compiler */}
      <Card>
        <CardHeader
          className="cursor-pointer select-none py-3"
          onClick={() => toggleSection("feedback")}
        >
          <CardTitle className="flex items-center gap-2 text-base">
            {openSections.feedback ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
            Instructional Feedback Compiler ({detail.feedback_events.length})
          </CardTitle>
        </CardHeader>
        {openSections.feedback && <CardContent className="space-y-4">
          <form onSubmit={handleFeedback} className="space-y-3">
            <Textarea
              value={feedbackText}
              onChange={(e) => setFeedbackText(e.target.value)}
              placeholder='e.g. "Change the speed to 1.25x and pronounce CUDA as koo·daa"'
              required
            />
            <Button type="submit" disabled={submittingFb}>
              <MessageSquarePlus className="mr-2 h-4 w-4" />
              {submittingFb ? "Compiling Directives..." : "Compile & Apply Feedback"}
            </Button>
          </form>

          {detail.feedback_events.length > 0 && (
            <div className="space-y-2 pt-2">
              {detail.feedback_events.map((fb) => (
                <div key={fb.id} className="rounded-md border border-border p-3 text-xs space-y-1">
                  <p className="font-medium">&ldquo;{fb.raw_feedback}&rdquo;</p>
                  <p className="text-muted-foreground">
                    Rerun from: {fb.parsed_directives?.rerun_from_stage || "N/A"} · Directives:{" "}
                    {JSON.stringify(fb.parsed_directives?.directives || [])}
                  </p>
                </div>
              ))}
            </div>
          )}
        </CardContent>}
      </Card>

      {/* 5. Earliest: 48h Delta-Proof & Extracted Facts */}
      <Card>
        <CardHeader
          className="cursor-pointer select-none py-3"
          onClick={() => toggleSection("delta")}
        >
          <CardTitle className="flex items-center gap-2 text-base">
            {openSections.delta ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
            48h Delta-Proof Fact Check ({detail.topic_seed.delta_proof?.fact_check_verdict || "pending"})
          </CardTitle>
        </CardHeader>
        {openSections.delta && (
          <CardContent className="space-y-3 text-sm">
            <p className="font-medium text-emerald-600 dark:text-emerald-400">
              Delta Metric: {detail.topic_seed.delta_proof?.delta_48h_metric || "N/A"}
            </p>
            <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border/70 bg-muted/30 px-3 py-2 text-xs">
              <span className="font-semibold text-foreground">Root Origin:</span>
              <Badge variant="outline">{detail.topic_seed.source_type}</Badge>
              {detail.topic_seed.source_url ? (
                <a
                  href={detail.topic_seed.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-primary hover:underline break-all"
                >
                  {detail.topic_seed.source_url}
                  <ExternalLink className="h-3 w-3 shrink-0" />
                </a>
              ) : (
                <span className="text-muted-foreground">Manual text / seeded topic</span>
              )}
            </div>
            {detail.topic_seed.delta_proof?.verification_notes && (
              <p className="text-xs text-muted-foreground">{detail.topic_seed.delta_proof.verification_notes}</p>
            )}
            {Array.isArray(detail.topic_seed.delta_proof?.grounding_sources) &&
              detail.topic_seed.delta_proof.grounding_sources.length > 0 && (
                <div className="space-y-1">
                  <p className="text-xs font-semibold text-foreground">Verification Sources:</p>
                  <div className="flex flex-wrap gap-1.5">
                    {detail.topic_seed.delta_proof.grounding_sources.map((src, idx) => (
                      <a
                        key={idx}
                        href={src.uri}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 rounded-md border border-border bg-card px-2 py-1 text-[11px] text-primary hover:bg-muted"
                      >
                        <span className="max-w-[220px] truncate">{src.title || src.uri}</span>
                        <ExternalLink className="h-3 w-3 shrink-0" />
                      </a>
                    ))}
                  </div>
                </div>
              )}
            {Array.isArray(detail.topic_seed.delta_proof?.grounding_queries) &&
              detail.topic_seed.delta_proof.grounding_queries.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  <span className="font-medium text-muted-foreground">Search Queries:</span>
                  {detail.topic_seed.delta_proof.grounding_queries.map((q, idx) => (
                    <Badge key={idx} variant="secondary" className="text-[10px]">
                      {q}
                    </Badge>
                  ))}
                </div>
              )}
            <ul className="list-disc pl-5 space-y-1 text-xs text-muted-foreground">
              {(detail.topic_seed.extracted_facts?.facts || []).map((f, i) => (
                <li key={i}>{f}</li>
              ))}
            </ul>
          </CardContent>
        )}
      </Card>

      {/* Background Task Details Side Drawer (Progressive Disclosure) */}
      {taskDrawerOpen && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="fixed inset-0 bg-black/50" onClick={() => setTaskDrawerOpen(false)} />
          <aside
            role="dialog"
            aria-label="Background Task Details"
            className="relative z-10 flex h-full w-full max-w-md flex-col border-l border-border bg-card p-5 shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-border pb-3">
              <h3 className="font-semibold flex items-center gap-2">
                <Activity className="h-4 w-4 text-primary" />
                Background Task Sub-Steps
              </h3>
              <Button variant="ghost" size="sm" onClick={() => setTaskDrawerOpen(false)}>
                <X className="h-4 w-4" />
              </Button>
            </div>
            <div className="mt-4 flex-1 space-y-2.5 overflow-y-auto">
              {taskLogs.length === 0 ? (
                <p className="py-8 text-center text-xs text-muted-foreground">
                  No background sub-steps logged yet.
                </p>
              ) : (
                taskLogs.map((log, idx) => (
                  <div key={idx} className="rounded-lg border border-border p-3 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold">{log.step}</span>
                      <Badge
                        variant={
                          log.status === "error" ? "destructive" : log.status === "done" ? "success" : "info"
                        }
                      >
                        {log.status}
                      </Badge>
                    </div>
                    <p className="text-muted-foreground">{log.detail}</p>
                    <p className="text-[10px] text-muted-foreground">
                      {new Date(log.timestamp).toLocaleTimeString()}
                    </p>
                  </div>
                ))
              )}
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
