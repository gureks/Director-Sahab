export type PipelineStage =
  | "IDEA_INBOX"
  | "SCRIPT_REVIEW"
  | "VOICE_AUDITION"
  | "STORYBOARD_VISUALS"
  | "AVATAR_RENDERING"
  | "READY_TO_PUBLISH"
  | "PUBLISHED_LIVE"
  | "ARCHIVED_REJECTED";

export type PipelineView = "kanban" | "table" | "swipe";

export interface ScriptRevisionSummary {
  id?: string;
  revision_number: number;
  hooks?: Array<{ display_text: string; phonetic_text?: string }>;
  body_display_text?: string;
}

export interface PipelineArtifacts {
  final_video_key?: string;
  video_key?: string;
  audio_key?: string;
  body_audio_key?: string;
  hooks_audio?: string[];
  audio_status?: string;
  audio_error?: string | null;
  current_substep?: string | null;
  task_logs?: Array<{ step: string; status: string; detail: string; timestamp: string }>;
  [key: string]: unknown;
}

export interface PipelineJob {
  id: string;
  creator_id?: string;
  creator_handle: string;
  topic_title: string;
  source_url?: string | null;
  source_type?: string | null;
  stage: PipelineStage | string;
  active_revision: number;
  selected_hook_index?: number | null;
  artifacts?: PipelineArtifacts | null;
  cost_inr?: number | string;
  script_revisions?: ScriptRevisionSummary[];
  updated_at?: string;
  created_at?: string;
}

export const KANBAN_COLUMNS: Array<{ key: PipelineStage; label: string }> = [
  { key: "IDEA_INBOX", label: "Idea Inbox" },
  { key: "SCRIPT_REVIEW", label: "Script & Hook Review" },
  { key: "VOICE_AUDITION", label: "Voice Audition" },
  { key: "STORYBOARD_VISUALS", label: "Storyboard & Visuals" },
  { key: "AVATAR_RENDERING", label: "Avatar Rendering" },
  { key: "READY_TO_PUBLISH", label: "Ready to Publish" },
  { key: "PUBLISHED_LIVE", label: "Published & Live" },
  { key: "ARCHIVED_REJECTED", label: "Archived / Rejected" },
];

export const STAGE_LABELS: Record<string, string> = {
  IDEA_INBOX: "Idea Inbox",
  SCRIPT_REVIEW: "Script & Hook Review",
  VOICE_AUDITION: "Voice Audition",
  STORYBOARD_VISUALS: "Storyboard & Visuals",
  AVATAR_RENDERING: "Avatar Rendering",
  READY_TO_PUBLISH: "Ready to Publish",
  PUBLISHED_LIVE: "Published & Live",
  ARCHIVED_REJECTED: "Archived / Rejected",
};

export function formatInr(cost: number | string | undefined): string {
  const num = typeof cost === "string" ? parseFloat(cost) : Number(cost ?? 0);
  if (Number.isNaN(num)) return "₹0.00";
  return `₹${num.toFixed(2)}`;
}

export function extractPrimaryAssetKey(artifacts?: PipelineArtifacts | null): string | null {
  if (!artifacts) return null;
  const candidate =
    artifacts.final_video_key ||
    artifacts.video_key ||
    artifacts.body_audio_key ||
    artifacts.audio_key ||
    (Array.isArray(artifacts.hooks_audio) ? artifacts.hooks_audio[0] : undefined);
  return typeof candidate === "string" && candidate.trim().length > 0 ? candidate : null;
}

export function countJobAssets(artifacts?: PipelineArtifacts | null): number {
  if (!artifacts) return 0;
  let count = 0;
  if (Array.isArray(artifacts.hooks_audio)) count += artifacts.hooks_audio.length;
  if (typeof artifacts.body_audio_key === "string" && artifacts.body_audio_key) count += 1;
  if (typeof artifacts.final_video_key === "string" && artifacts.final_video_key) count += 1;
  if (typeof artifacts.video_key === "string" && artifacts.video_key) count += 1;
  if (typeof artifacts.audio_key === "string" && artifacts.audio_key) count += 1;
  return count;
}

export function getEffectiveStage(job: PipelineJob): string {
  if (job.stage === "IDEA_INBOX" || job.stage === "ARCHIVED_REJECTED" || job.stage === "PUBLISHED_LIVE") {
    return job.stage;
  }
  const hasRevisions = (job.script_revisions?.length ?? 0) > 0;
  if (!hasRevisions) {
    return "SCRIPT_REVIEW";
  }
  const pastVoice =
    job.stage === "STORYBOARD_VISUALS" ||
    job.stage === "AVATAR_RENDERING" ||
    job.stage === "READY_TO_PUBLISH";
  if (pastVoice && job.selected_hook_index == null) {
    return "VOICE_AUDITION";
  }
  return job.stage;
}

export function getKanbanCardBorderClass(job: PipelineJob): string {
  const status = job.artifacts?.audio_status;
  if (status === "error") {
    return "border-l-4 border-l-rose-500 border-rose-500/40";
  }
  if (status === "generating" || status === "synthesizing") {
    return "border-l-4 border-l-sky-500 border-sky-500/40";
  }
  const eff = getEffectiveStage(job);
  if (eff === "VOICE_AUDITION" || eff === "STORYBOARD_VISUALS") {
    return "border-l-4 border-l-amber-500 border-amber-500/40";
  }
  if (eff === "READY_TO_PUBLISH" || eff === "PUBLISHED_LIVE") {
    return "border-l-4 border-l-emerald-500 border-emerald-500/40";
  }
  if (eff === "ARCHIVED_REJECTED") {
    return "border-l-4 border-l-muted-foreground/50 opacity-75";
  }
  return "border-border";
}

export function getNextActionForStage(stage: string, artifacts?: PipelineArtifacts | null): string {
  if (artifacts?.audio_status === "error") return "Error: Fix VoiceStudio ID / Retry";
  if (artifacts?.audio_status === "generating" || artifacts?.audio_status === "synthesizing") {
    return artifacts?.current_substep || "Generating audio via VoiceStudio...";
  }
  if (artifacts?.current_substep && stage !== "VOICE_AUDITION" && stage !== "STORYBOARD_VISUALS") {
    return artifacts.current_substep;
  }
  switch (stage) {
    case "IDEA_INBOX":
      return "Next: Auto-advance to Script & Voice";
    case "SCRIPT_REVIEW":
      return "Next: Synthesize Voice Audition";
    case "VOICE_AUDITION":
      return "Next (HITL): Listen & Approve Hook";
    case "STORYBOARD_VISUALS":
      return "Next (Gate): Approve Storyboard";
    case "AVATAR_RENDERING":
      return "Next: Render HeyGen Avatar";
    case "READY_TO_PUBLISH":
      return "Next: Schedule / Publish";
    case "PUBLISHED_LIVE":
      return "Published & Live";
    default:
      return "Archived";
  }
}
