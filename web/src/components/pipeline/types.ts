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
  [key: string]: unknown;
}

export interface PipelineJob {
  id: string;
  creator_id?: string;
  creator_handle: string;
  topic_title: string;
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
    artifacts.audio_key;
  return typeof candidate === "string" && candidate.trim().length > 0 ? candidate : null;
}
