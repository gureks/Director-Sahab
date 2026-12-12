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
  Layers,
  Lightbulb,
  Lock,
  MessageSquarePlus,
  Palette,
  PlayCircle,
  RefreshCw,
  Sliders,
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
  { key: "SCRIPT_REVIEW", label: "Script & Hooks" },
  { key: "VOICE_AUDITION", label: "Voice Audition" },
  { key: "STORYBOARD_VISUALS", label: "Storyboard & Visuals" },
  { key: "AVATAR_RENDERING", label: "Avatar Render" },
  { key: "READY_TO_PUBLISH", label: "Ready to Publish" },
  { key: "PUBLISHED_LIVE", label: "Published" },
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

function resolveMediaSrc(storageKey: string): string {
  if (!storageKey) return "";
  if (storageKey.startsWith("http://") || storageKey.startsWith("https://")) {
    return storageKey;
  }
  return `/api/assets/${storageKey.replace(/^\/+/, "")}`;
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

  const [editTitle, setEditTitle] = useState(initialDetail.job.topic_title);
  const [editRate, setEditRate] = useState(String(initialDetail.job.speech_rate_override ?? "1.15"));
  const [savingEdit, setSavingEdit] = useState(false);
  const [feedbackText, setFeedbackText] = useState("");
  const [submittingFb, setSubmittingFb] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [creatorAvatarUrl, setCreatorAvatarUrl] = useState<string | null>(null);
  const [creatorDisplayName, setCreatorDisplayName] = useState<string | null>(null);

  const currentIdx = PIPELINE_STAGES.findIndex((s) => s.key === detail.job.stage);
  const audioStatus = detail.job.artifacts?.audio_status;
  const audioError = detail.job.artifacts?.audio_error;
  const currentSubstep = detail.job.artifacts?.current_substep;
  const taskLogs = detail.job.artifacts?.task_logs || [];
  const hooksAudio = detail.job.artifacts?.hooks_audio || [];
  const masterOrBodyKey = detail.job.artifacts?.master_audio_key || detail.job.artifacts?.body_audio_key;
  const hooksCount = hooksAudio.length;
  const totalAssets = hooksCount + (masterOrBodyKey ? 1 : 0);
  const hasAnyAudio = Boolean(masterOrBodyKey || hooksCount > 0);
  const audioReady = (audioStatus === "ready" || hasAnyAudio) && totalAssets > 0;

  const primaryVideoKey =
    detail.job.artifacts?.final_video_key ||
    detail.job.artifacts?.compiled_preview_key ||
    detail.job.artifacts?.top_preview_key ||
    null;

  const defaultExpandedKey = (() => {
    const st = detail.job.stage;
    if (st === "AVATAR_RENDERING" || st === "READY_TO_PUBLISH" || st === "PUBLISHED_LIVE") return "render";
    if (st === "STORYBOARD_VISUALS") return "timeline";
    return "hooks";
  })();

  const [openSections, setOpenSections] = useState<Record<string, boolean>>({
    render: true,
    timeline: defaultExpandedKey === "timeline",
    assets: false,
    hooks: defaultExpandedKey === "hooks" || detail.revisions.length > 0,
    facts: false,
    feedback: true,
  });

  const [jobStyles, setJobStyles] = useState<
    Array<{ id: string; name: string; style_spec?: { renderer?: string; motion_preset?: string } }>
  >([]);
  const [selectedStyleIds, setSelectedStyleIds] = useState<string[]>(
    initialDetail.job.ordered_style_skill_ids || []
  );
  const [jobAssets, setJobAssets] = useState<
    Array<{
      storage_key: string;
      source: string;
      search_keyword: string;
      metadata: Record<string, unknown>;
      in_use: boolean;
      used_at_timestamps: string[];
    }>
  >([]);

  useEffect(() => {
    if (!accessToken) return;
    apiFetch<
      Array<{ id: string; name: string; style_spec?: { renderer?: string; motion_preset?: string } }>
    >("/api/v1/styles", accessToken)
      .then(setJobStyles)
      .catch(() => {});
    apiFetch<
      Array<{
        storage_key: string;
        source: string;
        search_keyword: string;
        metadata: Record<string, unknown>;
        in_use: boolean;
        used_at_timestamps: string[];
      }>
    >(`/api/v1/jobs/${detail.job.id}/assets`, accessToken)
      .then(setJobAssets)
      .catch(() => {});
    apiFetch<Array<{ handle: string; display_name?: string; avatar_url?: string | null }>>(
      "/api/v1/creators",
      accessToken
    )
      .then((creators) => {
        const match = creators.find((c) => c.handle === detail.job.creator_handle);
        if (match) {
          setCreatorAvatarUrl(match.avatar_url || null);
          setCreatorDisplayName(match.display_name || null);
        }
      })
      .catch(() => {});
  }, [accessToken, detail.job.id, detail.job.creator_handle]);

  const toggleSection = (key: string) =>
    setOpenSections((prev) => ({ ...prev, [key]: !prev[key] }));

  const refreshDetail = async () => {
    const fresh = await apiFetch<JobDetailData>(`/api/v1/seeds/jobs/${detail.job.id}`, accessToken);
    setDetail(fresh);
  };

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
        <Button size="sm" onClick={handleAutoAdvance} disabled={runningAuto}>
          <Sparkles className="mr-1.5 h-4 w-4" />
          {runningAuto ? "Generating Audio..." : "Run Auto-Pipeline to Voice Audition"}
        </Button>
      );
    }
    if (detail.job.stage === "VOICE_AUDITION" && audioReady) {
      return (
        <Button
          size="sm"
          onClick={() => document.getElementById("hooks-section")?.scrollIntoView({ behavior: "smooth" })}
        >
          <PlayCircle className="mr-1.5 h-4 w-4" />
          Audition &amp; Approve Hook
        </Button>
      );
    }
    return (
      <Button size="sm" variant="secondary" onClick={handleAutoAdvance} disabled={runningAuto}>
        <Sparkles className="mr-1.5 h-4 w-4" />
        {audioStatus === "generating" ? "Generating Audio..." : "Re-Run Script & Audio"}
      </Button>
    );
  };

  const initials = detail.job.creator_handle.replace(/^@/, "").slice(0, 2).toUpperCase() || "AV";

  return (
    <div className="space-y-5">
      {/* Top Header: Avatar + Handle, Title, Stage Progress Bar, Actions */}
      <div className="space-y-4 rounded-xl border border-border bg-card p-4 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3 min-w-0">
            <div className="h-11 w-11 shrink-0 overflow-hidden rounded-full border border-border bg-primary/10 flex items-center justify-center text-xs font-bold text-primary">
              {creatorAvatarUrl ? (
                <img
                  src={creatorAvatarUrl}
                  alt={detail.job.creator_handle}
                  className="h-full w-full object-cover"
                />
              ) : (
                <span>{initials}</span>
              )}
            </div>
            <div className="space-y-1 min-w-0">
              <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <Link href="/pipeline" className="inline-flex items-center hover:text-foreground">
                  <ArrowLeft className="mr-1 h-3.5 w-3.5" /> Gate Dashboard
                </Link>
                <span>/</span>
                <span className="font-medium text-foreground">{detail.job.creator_handle}</span>
                {creatorDisplayName && <span>({creatorDisplayName})</span>}
              </div>
              <h1 className="text-xl font-bold tracking-tight sm:text-2xl">{detail.job.topic_title}</h1>
              <div className="flex flex-wrap items-center gap-1.5">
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
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" size="sm" onClick={handleManualRefresh} disabled={refreshing} aria-label="Refresh job">
              <RefreshCw className={`mr-1.5 h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
              Refresh
            </Button>
            <Button variant="outline" size="sm" onClick={() => setTaskDrawerOpen(true)}>
              <Activity className="mr-1.5 h-3.5 w-3.5" />
              Task Details ({taskLogs.length})
            </Button>
            <Button variant="outline" size="sm" onClick={() => setEditing((v) => !v)}>
              <Edit3 className="mr-1.5 h-3.5 w-3.5" />
              Edit
            </Button>
            <Button variant="outline" size="sm" onClick={handleDeleteJob} className="text-rose-500">
              <Trash2 className="mr-1.5 h-3.5 w-3.5" />
              Delete
            </Button>
            <Link href={`/jobs/${detail.job.id}/timeline`}>
              <Button size="sm" variant="outline">
                <Layers className="mr-1.5 h-3.5 w-3.5" />
                Open Full Timeline Editor
              </Button>
            </Link>
            {renderPrimaryCta()}
          </div>
        </div>

        {/* Compact Stage Progress Bar */}
        <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4 lg:grid-cols-7" aria-label="Stage progress bar">
          {PIPELINE_STAGES.map((stage, idx) => {
            const done = idx < currentIdx;
            const active = idx === currentIdx;
            const isPaidGate = stage.key === "AVATAR_RENDERING" && idx > currentIdx;
            return (
              <div
                key={stage.key}
                className={`flex items-center justify-between rounded-md border px-2.5 py-1.5 text-[11px] ${
                  active
                    ? "border-primary bg-primary/10 font-semibold text-foreground"
                    : done
                      ? "border-emerald-500/40 bg-emerald-500/5 text-emerald-700 dark:text-emerald-300"
                      : "border-border text-muted-foreground"
                }`}
              >
                <span className="truncate">
                  {idx + 1}. {stage.label}
                </span>
                {done && <CheckCircle2 className="h-3 w-3 text-emerald-500 shrink-0 ml-1" />}
                {isPaidGate && <Lock className="h-3 w-3 text-amber-500 shrink-0 ml-1" />}
              </div>
            );
          })}
        </div>
      </div>

      {editing && (
        <Card className="border-primary/50">
          <CardHeader className="py-3">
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

      {error && <p className="text-sm text-rose-500">{error}</p>}

      {/* 3-Column Desktop Layout */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12 items-start">
        {/* LEFT COLUMN: Idea & Research Hub, Avatar & Script Settings, Multi-Style Stacker */}
        <div className="space-y-4 lg:col-span-3">
          {/* Idea & Research Hub */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center justify-between gap-2 text-sm">
                <span className="flex items-center gap-1.5">
                  <Lightbulb className="h-4 w-4 text-primary" />
                  Idea &amp; Research Hub
                </span>
                <Badge variant="outline" className="text-[10px]">
                  {detail.topic_seed.delta_proof?.fact_check_verdict || "pending"}
                </Badge>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <div className="rounded-md border border-emerald-500/30 bg-emerald-500/5 p-2.5 space-y-1">
                <p className="font-semibold text-emerald-700 dark:text-emerald-300">48h Delta-Proof</p>
                <p className="font-medium text-foreground">
                  {detail.topic_seed.delta_proof?.delta_48h_metric || "N/A"}
                </p>
                {detail.topic_seed.delta_proof?.verification_notes && (
                  <p className="text-[11px] text-muted-foreground">
                    {detail.topic_seed.delta_proof.verification_notes}
                  </p>
                )}
              </div>

              <div className="space-y-1 rounded-md border border-border/70 bg-muted/30 p-2.5">
                <div className="flex items-center justify-between gap-1">
                  <span className="font-semibold">Root Origin</span>
                  <Badge variant="outline" className="text-[10px]">
                    {detail.topic_seed.source_type}
                  </Badge>
                </div>
                {detail.topic_seed.source_url ? (
                  <a
                    href={detail.topic_seed.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 text-primary hover:underline break-all text-[11px]"
                  >
                    {detail.topic_seed.source_url}
                    <ExternalLink className="h-3 w-3 shrink-0" />
                  </a>
                ) : (
                  <p className="text-[11px] text-muted-foreground">Manual text / seeded topic</p>
                )}
              </div>

              {Array.isArray(detail.topic_seed.delta_proof?.grounding_sources) &&
                detail.topic_seed.delta_proof.grounding_sources.length > 0 && (
                  <div className="space-y-1.5">
                    <p className="font-semibold text-foreground">Verification Sources</p>
                    <div className="flex flex-col gap-1">
                      {detail.topic_seed.delta_proof.grounding_sources.map((src, idx) => (
                        <a
                          key={idx}
                          href={src.uri}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center justify-between gap-1 rounded border border-border bg-card px-2 py-1 text-[11px] text-primary hover:bg-muted"
                        >
                          <span className="truncate">{src.title || src.uri}</span>
                          <ExternalLink className="h-3 w-3 shrink-0" />
                        </a>
                      ))}
                    </div>
                  </div>
                )}

              {Array.isArray(detail.topic_seed.delta_proof?.grounding_queries) &&
                detail.topic_seed.delta_proof.grounding_queries.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {detail.topic_seed.delta_proof.grounding_queries.map((q, idx) => (
                      <Badge key={idx} variant="secondary" className="text-[10px]">
                        {q}
                      </Badge>
                    ))}
                  </div>
                )}

              {(detail.topic_seed.extracted_facts?.facts || []).length > 0 && (
                <div>
                  <button
                    type="button"
                    onClick={() => toggleSection("facts")}
                    className="flex items-center gap-1 font-semibold text-muted-foreground hover:text-foreground"
                  >
                    {openSections.facts ? (
                      <ChevronDown className="h-3.5 w-3.5" />
                    ) : (
                      <ChevronRight className="h-3.5 w-3.5" />
                    )}
                    Extracted Facts ({detail.topic_seed.extracted_facts.facts?.length})
                  </button>
                  {openSections.facts && (
                    <ul className="mt-1.5 list-disc pl-4 space-y-1 text-[11px] text-muted-foreground">
                      {detail.topic_seed.extracted_facts.facts?.map((f, i) => (
                        <li key={i}>{f}</li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Avatar & Script Settings */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-1.5 text-sm">
                <Sliders className="h-4 w-4 text-primary" />
                Avatar &amp; Script Settings
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Avatar</span>
                <span className="font-medium">{detail.job.creator_handle}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Speech Rate</span>
                <Badge variant="outline" className="font-mono text-[11px]">
                  {detail.job.speech_rate_override ?? 1.15}x
                </Badge>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Selected Hook</span>
                <Badge variant={detail.job.selected_hook_index ? "success" : "secondary"} className="text-[11px]">
                  {detail.job.selected_hook_index ? `Hook #${detail.job.selected_hook_index}` : "Pending"}
                </Badge>
              </div>
              <Button variant="outline" size="sm" className="w-full h-7 text-xs" onClick={() => setEditing(true)}>
                <Edit3 className="mr-1.5 h-3 w-3" />
                Adjust Settings
              </Button>
            </CardContent>
          </Card>

          {/* Per-Job Multi-Style Stacker */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center justify-between gap-1.5 text-sm">
                <span className="flex items-center gap-1.5">
                  <Palette className="h-4 w-4 text-primary" />
                  Per-Job Multi-Style Stacker
                </span>
                <Badge variant="secondary" className="text-[10px]">
                  {selectedStyleIds.length}
                </Badge>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {jobStyles.length === 0 ? (
                <p className="text-muted-foreground">No style skills available.</p>
              ) : (
                <div className="flex flex-wrap gap-1.5">
                  {jobStyles.map((st) => {
                    const active = selectedStyleIds.includes(st.id);
                    return (
                      <button
                        key={st.id}
                        type="button"
                        onClick={() => {
                          const next = active
                            ? selectedStyleIds.filter((id) => id !== st.id)
                            : [...selectedStyleIds, st.id];
                          void handleSaveJobStyleStack(next);
                        }}
                        className={`rounded-full border px-2.5 py-1 text-[11px] transition ${
                          active
                            ? "border-emerald-500 bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 font-medium"
                            : "border-border bg-background text-muted-foreground hover:text-foreground"
                        }`}
                      >
                        {active ? `${selectedStyleIds.indexOf(st.id) + 1}. ` : "+ "}
                        {st.name}
                      </button>
                    );
                  })}
                </div>
              )}
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="w-full h-7 text-xs"
                onClick={() => void handleRegenerateJobVisuals()}
              >
                <RefreshCw className="mr-1.5 h-3 w-3" />
                Regenerate Visuals
              </Button>
            </CardContent>
          </Card>
        </div>

        {/* CENTER COLUMN: Compiled Video & Avatar Render, Voice Audition Audio, Script & Hooks, Extracted Assets */}
        <div className="space-y-4 lg:col-span-6">
          {/* Compiled Video & Avatar Render */}
          <Card id="render-section">
            <CardHeader className="py-3">
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Film className="h-4 w-4 text-primary" />
                  Compiled Video &amp; Avatar Render
                </CardTitle>
                <Badge variant={primaryVideoKey ? "success" : "outline"}>
                  {detail.job.artifacts?.final_video_key
                    ? "Final Rendered"
                    : detail.job.artifacts?.compiled_preview_key
                      ? "Compiled Preview"
                      : "Gate Locked"}
                </Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              {primaryVideoKey ? (
                <div className="space-y-2.5">
                  <div className="overflow-hidden rounded-lg border border-border bg-black">
                    <video
                      controls
                      className="mx-auto aspect-[9/16] max-h-[460px] w-full object-contain"
                      src={resolveMediaSrc(primaryVideoKey)}
                    />
                  </div>
                  <AssetActions
                    assetKey={primaryVideoKey}
                    title={`${detail.job.topic_title} - Compiled Video`}
                    accessToken={accessToken}
                    onNotify={(msg) =>
                      notifs?.pushNotification({ level: "info", title: "Asset", message: msg, job_id: detail.job.id })
                    }
                  />
                </div>
              ) : (
                <div className="rounded-lg border border-dashed border-border bg-muted/20 p-6 text-center text-xs text-muted-foreground">
                  Compiled preview &amp; HeyGen Avatar III 1080x1920 render will appear here once storyboard visuals complete or Stage 5 Gate is approved.
                </div>
              )}

              {detail.job.artifacts?.top_preview_key && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border p-2 text-xs">
                  <span>Top B-Roll Preview MP4</span>
                  <AssetActions
                    assetKey={detail.job.artifacts.top_preview_key}
                    title={`${detail.job.topic_title} - Top B-Roll`}
                    accessToken={accessToken}
                    onNotify={(msg) =>
                      notifs?.pushNotification({ level: "info", title: "Asset", message: msg, job_id: detail.job.id })
                    }
                  />
                </div>
              )}
              {detail.job.artifacts?.avatar_video_key && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border p-2 text-xs">
                  <span>Bottom Avatar MP4</span>
                  <AssetActions
                    assetKey={detail.job.artifacts.avatar_video_key}
                    title={`${detail.job.topic_title} - Avatar`}
                    accessToken={accessToken}
                    onNotify={(msg) =>
                      notifs?.pushNotification({ level: "info", title: "Asset", message: msg, job_id: detail.job.id })
                    }
                  />
                </div>
              )}
            </CardContent>
          </Card>

          {/* Voice Audition Audio (ALWAYS visible when any audio files exist) */}
          {(hasAnyAudio || audioStatus) && (
            <Card
              id="voice-audition-section"
              className={
                audioStatus === "error"
                  ? "border-rose-500/40 bg-rose-500/5"
                  : audioReady
                    ? "border-emerald-500/40 bg-emerald-500/5"
                    : "border-sky-500/30 bg-sky-500/5"
              }
            >
              <CardHeader className="py-3">
                <div className="flex items-center justify-between gap-2">
                  <CardTitle className="flex items-center gap-2 text-base">
                    {audioStatus === "error" ? (
                      <AlertCircle className="h-4 w-4 text-rose-500" />
                    ) : (
                      <Volume2 className="h-4 w-4 text-primary" />
                    )}
                    Voice Audition Audio
                  </CardTitle>
                  <Badge variant={audioReady ? "success" : "secondary"} className="text-[11px]">
                    {audioStatus === "generating" ? "generating" : audioStatus || (hasAnyAudio ? "ready" : "pending")} ({totalAssets} files)
                  </Badge>
                </div>
                {audioError && <p className="text-xs text-rose-500">{audioError}</p>}
              </CardHeader>
              {hasAnyAudio && (
                <CardContent className="space-y-3">
                  {masterOrBodyKey && (
                    <div className="space-y-1.5 rounded-md border border-border bg-card p-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold">Master / Body Audio</span>
                        <AssetActions
                          assetKey={masterOrBodyKey}
                          title={`${detail.job.topic_title} - Master Audio`}
                          accessToken={accessToken}
                          onNotify={(msg) =>
                            notifs?.pushNotification({
                              level: "info",
                              title: "Asset",
                              message: msg,
                              job_id: detail.job.id,
                            })
                          }
                        />
                      </div>
                      <audio controls className="h-8 w-full" src={resolveMediaSrc(masterOrBodyKey)} />
                    </div>
                  )}

                  {hooksAudio.length > 0 && (
                    <div className="grid gap-2 sm:grid-cols-3">
                      {hooksAudio.map((hk, hIdx) => (
                        <div key={hk} className="space-y-1.5 rounded-md border border-border bg-card p-2 text-[11px]">
                          <div className="flex items-center justify-between gap-1">
                            <span className="font-semibold">Hook {hIdx + 1}</span>
                          </div>
                          <audio controls className="h-7 w-full" src={resolveMediaSrc(hk)} />
                          <AssetActions
                            assetKey={hk}
                            title={`${detail.job.topic_title} - Hook ${hIdx + 1}`}
                            accessToken={accessToken}
                            onNotify={(msg) =>
                              notifs?.pushNotification({
                                level: "info",
                                title: "Asset",
                                message: msg,
                                job_id: detail.job.id,
                              })
                            }
                          />
                        </div>
                      ))}
                    </div>
                  )}
                </CardContent>
              )}
            </Card>
          )}

          {/* Timestamped Timeline & Storyboard (Progressive Disclosure + Full Link) */}
          <Card id="timeline-section">
            <CardHeader className="cursor-pointer select-none py-3" onClick={() => toggleSection("timeline")}>
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  {openSections.timeline ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                  Timestamped Timeline &amp; Storyboard
                </CardTitle>
                <div onClick={(e) => e.stopPropagation()}>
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
                  compiledPreviewKey={
                    detail.job.artifacts?.compiled_preview_key ||
                    detail.job.artifacts?.final_video_key ||
                    detail.job.artifacts?.top_preview_key
                  }
                  finalVideoKey={detail.job.artifacts?.final_video_key}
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

          {/* Script & 3-Second Hooks (phonetic text hidden) */}
          <Card id="hooks-section">
            <CardHeader className="cursor-pointer select-none py-3" onClick={() => toggleSection("hooks")}>
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  {openSections.hooks ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                  Script &amp; 3-Second Hooks ({detail.revisions.length} revisions)
                  {defaultExpandedKey === "hooks" && <Badge variant="warning">Action Needed</Badge>}
                </CardTitle>
              </div>
            </CardHeader>
            {openSections.hooks && (
              <CardContent className="space-y-4">
                {detail.revisions.length === 0 ? (
                  <p className="text-sm text-muted-foreground">
                    No script generated yet. Click &quot;Run Auto-Pipeline to Voice Audition&quot; above.
                  </p>
                ) : (
                  detail.revisions.map((rev) => (
                    <div key={rev.id} className="space-y-3 rounded-lg border border-border p-3.5">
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
                                    <audio controls className="h-8 w-full" src={resolveMediaSrc(h.audio_key)} />
                                    <AssetActions
                                      assetKey={h.audio_key}
                                      title={`${detail.job.topic_title} - Hook ${hookNum}`}
                                      accessToken={accessToken}
                                      onNotify={(msg) =>
                                        notifs?.pushNotification({
                                          level: "info",
                                          title: "Asset",
                                          message: msg,
                                          job_id: detail.job.id,
                                        })
                                      }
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
                        <p className="text-muted-foreground">{rev.body_display_text}</p>
                      </div>
                    </div>
                  ))
                )}
              </CardContent>
            )}
          </Card>

          {/* Extracted & Visual Assets */}
          <Card id="assets-section">
            <CardHeader className="cursor-pointer select-none py-3" onClick={() => toggleSection("assets")}>
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  {openSections.assets ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                  Extracted &amp; Visual Assets ({jobAssets.length})
                </CardTitle>
                <Badge variant="outline">{jobAssets.filter((a) => a.in_use).length} In Use</Badge>
              </div>
            </CardHeader>
            {openSections.assets && (
              <CardContent>
                {jobAssets.length === 0 ? (
                  <p className="text-xs text-muted-foreground">No extracted or rendered assets yet.</p>
                ) : (
                  <div className="grid gap-3 sm:grid-cols-2">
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
        </div>

        {/* RIGHT COLUMN: Activity & Task Substeps + Instructional Feedback Compiler */}
        <div className="space-y-4 lg:col-span-3">
          {/* Activity & Task Substeps */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center justify-between gap-2 text-sm">
                <span className="flex items-center gap-1.5">
                  <Activity className="h-4 w-4 text-primary" />
                  Activity &amp; Task Substeps
                </span>
                <Badge variant="outline" className="text-[10px]">
                  {taskLogs.length}
                </Badge>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {currentSubstep && (
                <div className="rounded-md border border-sky-500/30 bg-sky-500/10 px-2.5 py-1.5 text-[11px] font-medium text-sky-700 dark:text-sky-300">
                  Active: {currentSubstep}
                </div>
              )}
              {taskLogs.length === 0 ? (
                <p className="text-muted-foreground">No background sub-steps logged yet.</p>
              ) : (
                <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                  {taskLogs.slice(0, 6).map((log, idx) => (
                    <div key={idx} className="rounded-md border border-border p-2 space-y-1">
                      <div className="flex items-center justify-between gap-1">
                        <span className="font-semibold truncate">{log.step}</span>
                        <Badge
                          variant={
                            log.status === "error" ? "destructive" : log.status === "done" ? "success" : "info"
                          }
                          className="text-[10px]"
                        >
                          {log.status}
                        </Badge>
                      </div>
                      <p className="text-[11px] text-muted-foreground">{log.detail}</p>
                      <p className="text-[10px] text-muted-foreground">
                        {new Date(log.timestamp).toLocaleTimeString()}
                      </p>
                    </div>
                  ))}
                </div>
              )}
              <Button
                variant="outline"
                size="sm"
                className="w-full h-7 text-xs"
                onClick={() => setTaskDrawerOpen(true)}
              >
                View All Task Logs
              </Button>
            </CardContent>
          </Card>

          {/* Instructional Feedback Compiler */}
          <Card>
            <CardHeader className="cursor-pointer select-none py-3" onClick={() => toggleSection("feedback")}>
              <CardTitle className="flex items-center justify-between gap-2 text-sm">
                <span className="flex items-center gap-1.5">
                  {openSections.feedback ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                  Instructional Feedback Compiler
                </span>
                <Badge variant="secondary" className="text-[10px]">
                  {detail.feedback_events.length}
                </Badge>
              </CardTitle>
            </CardHeader>
            {openSections.feedback && (
              <CardContent className="space-y-3 text-xs">
                <form onSubmit={handleFeedback} className="space-y-2.5">
                  <Textarea
                    value={feedbackText}
                    onChange={(e) => setFeedbackText(e.target.value)}
                    placeholder='e.g. "Change the speed to 1.25x and pronounce CUDA as koo·daa"'
                    className="min-h-[84px] text-xs"
                    required
                  />
                  <Button type="submit" size="sm" className="w-full" disabled={submittingFb}>
                    <MessageSquarePlus className="mr-1.5 h-3.5 w-3.5" />
                    {submittingFb ? "Compiling Directives..." : "Compile & Apply Feedback"}
                  </Button>
                </form>

                {detail.feedback_events.length > 0 && (
                  <div className="space-y-2 pt-1 max-h-60 overflow-y-auto">
                    {detail.feedback_events.map((fb) => (
                      <div key={fb.id} className="rounded-md border border-border p-2.5 space-y-1">
                        <p className="font-medium">&ldquo;{fb.raw_feedback}&rdquo;</p>
                        <p className="text-[11px] text-muted-foreground">
                          Rerun: {fb.parsed_directives?.rerun_from_stage || "N/A"} · Directives:{" "}
                          {JSON.stringify(fb.parsed_directives?.directives || [])}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            )}
          </Card>
        </div>
      </div>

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
