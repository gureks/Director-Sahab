"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  Check,
  CheckCircle2,
  Edit3,
  Lock,
  MessageSquarePlus,
  PlayCircle,
  Sparkles,
  Volume2,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useNotifications } from "@/components/NotificationsProvider";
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
      hooks_audio?: string[];
      body_audio_key?: string;
    };
  };
  topic_seed: {
    id: string;
    source_type: string;
    source_url: string | null;
    title: string;
    extracted_facts: { facts?: string[]; raw_excerpt?: string };
    delta_proof: { delta_48h_metric?: string; fact_check_verdict?: string; verification_notes?: string };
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

function getNextUserAction(stage: string, hasRevisions: boolean, audioStatus?: string): string {
  if (!hasRevisions || stage === "IDEA_INBOX") return "Next: Auto-advance to Script & Voice Audition";
  if (stage === "SCRIPT_REVIEW" && audioStatus !== "ready") return "Next: Synthesize Voice Audition Audio";
  if (stage === "VOICE_AUDITION") return "Next (HITL Gate): Listen & Approve Winning Hook (1, 2, or 3)";
  if (stage === "STORYBOARD_VISUALS") return "Next (Zero-Dollar Gate): Approve Storyboard to unlock HeyGen";
  if (stage === "AVATAR_RENDERING") return "Next: Awaiting HeyGen Avatar Render";
  if (stage === "READY_TO_PUBLISH") return "Next: Schedule or Publish Video";
  return "Completed";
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
  const [editTitle, setEditTitle] = useState(initialDetail.job.topic_title);
  const [editRate, setEditRate] = useState(String(initialDetail.job.speech_rate_override ?? "1.15"));
  const [savingEdit, setSavingEdit] = useState(false);
  const [feedbackText, setFeedbackText] = useState("");
  const [submittingFb, setSubmittingFb] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const currentIdx = PIPELINE_STAGES.findIndex((s) => s.key === detail.job.stage);
  const audioStatus = detail.job.artifacts?.audio_status;
  const audioError = detail.job.artifacts?.audio_error;
  const hooksCount = detail.job.artifacts?.hooks_audio?.length || 0;
  const totalAssets = hooksCount + (detail.job.artifacts?.body_audio_key ? 1 : 0);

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
        message: "Generating 3 hooks and synthesizing VoiceStudio audio...",
        job_id: detail.job.id,
      });
      setTimeout(() => {
        refreshDetail().catch(() => {});
      }, 2500);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Auto-advance failed");
    } finally {
      setRunningAuto(false);
    }
  };

  const handleApproveHook = async (hookIndex: number) => {
    setApprovingHook(hookIndex);
    setError(null);
    try {
      const res = await apiFetch<{ next_job_id?: string | null }>(
        `/api/v1/seeds/jobs/${detail.job.id}/approve-hook`,
        accessToken,
        {
          method: "POST",
          body: JSON.stringify({ hook_index: hookIndex }),
        }
      );
      await refreshDetail();
      notifs?.pushNotification({
        level: "success",
        title: `Hook ${hookIndex} Approved`,
        message: "Approved across revisions. Moving to next job in queue...",
        job_id: detail.job.id,
        stage: "STORYBOARD_VISUALS",
      });
      if (res.next_job_id) {
        router.push(`/jobs/${res.next_job_id}`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Hook approval failed");
    } finally {
      setApprovingHook(null);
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
      notifs?.pushNotification({
        level: "success",
        title: "Job Updated",
        message: "Topic title and speech rate saved.",
        job_id: detail.job.id,
      });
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
          {runningAuto ? "Running to Voice Audition..." : "Auto-Advance to Voice Audition"}
        </Button>
      );
    }
    if (detail.job.stage === "VOICE_AUDITION") {
      return (
        <Button
          onClick={() => document.getElementById("hooks-section")?.scrollIntoView({ behavior: "smooth" })}
        >
          <PlayCircle className="mr-2 h-4 w-4" />
          Audition & Approve Hook Below
        </Button>
      );
    }
    return (
      <Button variant="secondary" onClick={handleAutoAdvance} disabled={runningAuto}>
        <Sparkles className="mr-2 h-4 w-4" />
        Re-Run Script & Voice Audition
      </Button>
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <Link href="/pipeline" className="inline-flex items-center text-xs text-muted-foreground hover:text-foreground">
            <ArrowLeft className="mr-1 h-3.5 w-3.5" /> Back to Gate Dashboard
          </Link>
          <h1 className="text-2xl font-bold tracking-tight">{detail.job.topic_title}</h1>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="secondary">{detail.job.creator_handle}</Badge>
            <Badge variant="default">{detail.job.stage}</Badge>
            <Badge variant="outline">Rev {detail.job.active_revision}</Badge>
            <Badge variant="outline">{totalAssets} audio assets</Badge>
            {detail.job.selected_hook_index && (
              <Badge variant="outline">Selected Hook #{detail.job.selected_hook_index}</Badge>
            )}
          </div>
          <p className="text-xs font-medium text-primary pt-1">
            {getNextUserAction(detail.job.stage, detail.revisions.length > 0, audioStatus)}
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => setEditing((v) => !v)}>
            <Edit3 className="mr-2 h-4 w-4" />
            Edit Job Details
          </Button>
          {renderPrimaryCta()}
        </div>
      </div>

      {/* Audio Synthesis Status Banner */}
      <Card className={audioStatus === "error" ? "border-red-500/50 bg-red-500/5" : "bg-muted/30"}>
        <CardContent className="flex flex-wrap items-center justify-between gap-3 py-4 text-sm">
          <div className="flex items-center gap-2.5">
            {audioStatus === "error" ? (
              <AlertCircle className="h-5 w-5 text-red-500 shrink-0" />
            ) : (
              <Volume2 className="h-5 w-5 text-primary shrink-0" />
            )}
            <div>
              <p className="font-semibold">
                VoiceStudio Audio Status:{" "}
                <span className="uppercase">{audioStatus || "pending"}</span> ({totalAssets} files)
              </p>
              {audioError && <p className="text-xs text-red-500">{audioError}</p>}
            </div>
          </div>
          {detail.job.artifacts?.body_audio_key && (
            <audio
              controls
              className="h-8 max-w-xs"
              src={`/api/assets/${detail.job.artifacts.body_audio_key}`}
            />
          )}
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

      {error && <p className="text-sm text-red-500">{error}</p>}

      {/* 48h Delta-Proof & Extracted Facts */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">
            48h Delta-Proof Fact Check ({detail.topic_seed.delta_proof?.fact_check_verdict || "pending"})
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          <p className="font-medium text-emerald-600">
            Delta Metric: {detail.topic_seed.delta_proof?.delta_48h_metric || "N/A"}
          </p>
          {detail.topic_seed.delta_proof?.verification_notes && (
            <p className="text-xs text-muted-foreground">{detail.topic_seed.delta_proof.verification_notes}</p>
          )}
          <ul className="list-disc pl-5 space-y-1 text-xs text-muted-foreground">
            {(detail.topic_seed.extracted_facts?.facts || []).map((f, i) => (
              <li key={i}>{f}</li>
            ))}
          </ul>
        </CardContent>
      </Card>

      {/* Script Revisions + Voice Audition + Approve Hook */}
      <Card id="hooks-section">
        <CardHeader>
          <CardTitle className="text-base">
            Script & 3-Second Hooks ({detail.revisions.length} revisions)
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {detail.revisions.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No script generated yet. Click &quot;Auto-Advance to Voice Audition&quot; above.
            </p>
          ) : (
            detail.revisions.map((rev) => (
              <div key={rev.id} className="space-y-3 rounded-lg border border-border p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="outline">Revision {rev.revision_number}</Badge>
                  {rev.hooks?.[0]?.hook_framework && (
                    <Badge variant="secondary">Primary Framework: {rev.hooks[0].hook_framework}</Badge>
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
                              <Badge variant="outline">Attn: {h.attention_score}/100</Badge>
                            )}
                          </div>
                          {h.hook_framework && (
                            <Badge variant="secondary" className="text-[10px]">
                              {h.hook_framework}
                            </Badge>
                          )}
                          <p>{h.display_text}</p>
                          <p className="text-muted-foreground italic">Phonetic: {h.phonetic_text}</p>
                          {h.audio_key && (
                            <audio
                              controls
                              className="mt-2 h-8 w-full"
                              src={`/api/assets/${h.audio_key}`}
                            />
                          )}
                        </div>
                        <Button
                          size="sm"
                          variant={isSelected ? "secondary" : "default"}
                          disabled={approvingHook === hookNum}
                          onClick={() => handleApproveHook(hookNum)}
                        >
                          <Check className="mr-1.5 h-3.5 w-3.5" />
                          {approvingHook === hookNum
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
                  <p className="text-muted-foreground italic">Phonetic: {rev.body_phonetic_text}</p>
                </div>
              </div>
            ))
          )}
        </CardContent>
      </Card>

      {/* Instructional Feedback Compiler */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Instructional Feedback Compiler</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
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
        </CardContent>
      </Card>
    </div>
  );
}
