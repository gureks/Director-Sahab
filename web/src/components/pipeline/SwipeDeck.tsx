"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AnimatePresence,
  motion,
  useMotionValue,
  useTransform,
  type PanInfo,
} from "framer-motion";
import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Check,
  Clock,
  Lock,
  MessageSquarePlus,
  Trash2,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { AssetActions } from "@/components/pipeline/AssetActions";
import {
  countJobAssets,
  extractPrimaryAssetKey,
  formatInr,
  getNextActionForStage,
  STAGE_LABELS,
  type PipelineJob,
} from "@/components/pipeline/types";

const REJECT_CHIPS = ["Weak hook", "Outdated stat", "Off-brand tone"] as const;
const SWIPE_THRESHOLD = 110;

interface SwipeDeckProps {
  jobs: PipelineJob[];
  accessToken: string;
  onApprove: (job: PipelineJob) => Promise<void>;
  onReject: (job: PipelineJob, reason: string) => Promise<void>;
  onRevise: (job: PipelineJob, feedback: string) => Promise<void>;
  onDefer?: (job: PipelineJob) => Promise<void> | void;
  onDelete?: (job: PipelineJob) => Promise<void>;
  onNotify?: (message: string) => void;
}

export function SwipeDeck({
  jobs,
  accessToken,
  onApprove,
  onReject,
  onRevise,
  onDefer,
  onDelete,
  onNotify,
}: SwipeDeckProps) {
  const actionableSignature = jobs
    .filter((j) => j.stage !== "PUBLISHED_LIVE" && j.stage !== "ARCHIVED_REJECTED")
    .map((j) => `${j.id}:${j.stage}:${j.active_revision}`)
    .join("|");

  const [queue, setQueue] = useState<PipelineJob[]>(() =>
    jobs.filter((j) => j.stage !== "PUBLISHED_LIVE" && j.stage !== "ARCHIVED_REJECTED")
  );

  useEffect(() => {
    setQueue(
      jobs.filter((j) => j.stage !== "PUBLISHED_LIVE" && j.stage !== "ARCHIVED_REJECTED")
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [actionableSignature]);

  const [rejectDrawerOpen, setRejectDrawerOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [reviseBoxOpen, setReviseBoxOpen] = useState(false);
  const [reviseFeedback, setReviseFeedback] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const rotate = useTransform(x, [-220, 220], [-10, 10]);

  const topJob = queue[0] ?? null;

  const resetCardPosition = () => {
    x.set(0);
    y.set(0);
  };

  const handleApproveClick = async () => {
    if (!topJob || submitting) return;
    setSubmitting(true);
    try {
      await onApprove(topJob);
      setQueue((prev) => prev.slice(1));
      resetCardPosition();
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeferClick = async () => {
    if (!topJob || submitting) return;
    const deferred = topJob;
    setQueue((prev) => (prev.length > 1 ? [...prev.slice(1), deferred] : prev));
    resetCardPosition();
    await onDefer?.(deferred);
    onNotify?.(`Deferred "${deferred.topic_title}" to end of queue`);
  };

  const handleRejectSubmit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!topJob || submitting) return;
    const reason = rejectReason.trim() || "Rejected in swipe triage";
    setSubmitting(true);
    try {
      await onReject(topJob, reason);
      setQueue((prev) => prev.slice(1));
      setRejectDrawerOpen(false);
      setRejectReason("");
      resetCardPosition();
    } finally {
      setSubmitting(false);
    }
  };

  const handleReviseSubmit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!topJob || submitting || !reviseFeedback.trim()) return;
    setSubmitting(true);
    try {
      await onRevise(topJob, reviseFeedback.trim());
      setReviseBoxOpen(false);
      setReviseFeedback("");
      resetCardPosition();
    } finally {
      setSubmitting(false);
    }
  };

  const handleDragEnd = (_event: MouseEvent | TouchEvent | PointerEvent, info: PanInfo) => {
    if (rejectDrawerOpen || reviseBoxOpen || submitting) return;

    if (info.offset.x > SWIPE_THRESHOLD) {
      void handleApproveClick();
    } else if (info.offset.x < -SWIPE_THRESHOLD) {
      setRejectDrawerOpen(true);
      resetCardPosition();
    } else if (info.offset.y < -SWIPE_THRESHOLD) {
      setReviseBoxOpen(true);
      resetCardPosition();
    } else if (info.offset.y > SWIPE_THRESHOLD) {
      void handleDeferClick();
    } else {
      resetCardPosition();
    }
  };

  if (!topJob) {
    return (
      <div
        data-testid="swipe-deck-empty"
        className="mx-auto max-w-md rounded-2xl border border-dashed border-border bg-card p-10 text-center"
      >
        <Check className="mx-auto mb-3 h-8 w-8 text-emerald-500" />
        <h2 className="text-base font-semibold text-foreground">Triage Queue Clear</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          All active pipeline jobs have been reviewed.
        </p>
      </div>
    );
  }

  const assetKey = extractPrimaryAssetKey(topJob.artifacts);
  const firstRevision = topJob.script_revisions?.[0];
  const previewHook = firstRevision?.hooks?.[0]?.display_text;

  return (
    <div className="mx-auto flex max-w-lg flex-col items-center gap-5" data-testid="swipe-deck">
      {/* Direction Legend */}
      <div className="grid w-full grid-cols-4 gap-2 text-center text-[11px] text-muted-foreground">
        <span className="flex items-center justify-center gap-1 rounded-md bg-muted/50 py-1">
          <ArrowLeft className="h-3 w-3 text-rose-500" /> Reject
        </span>
        <span className="flex items-center justify-center gap-1 rounded-md bg-muted/50 py-1">
          <ArrowRight className="h-3 w-3 text-emerald-500" /> Approve
        </span>
        <span className="flex items-center justify-center gap-1 rounded-md bg-muted/50 py-1">
          <ArrowUp className="h-3 w-3 text-amber-500" /> Revise
        </span>
        <span className="flex items-center justify-center gap-1 rounded-md bg-muted/50 py-1">
          <ArrowDown className="h-3 w-3 text-sky-500" /> Defer
        </span>
      </div>

      {/* Card Stack */}
      <div className="relative min-h-[360px] w-full">
        <AnimatePresence mode="popLayout">
          <motion.div
            key={topJob.id}
            style={{ x, y, rotate }}
            drag={!rejectDrawerOpen && !reviseBoxOpen}
            dragConstraints={{ left: 0, right: 0, top: 0, bottom: 0 }}
            dragElastic={0.65}
            onDragEnd={handleDragEnd}
            initial={{ scale: 0.96, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            exit={{ scale: 0.92, opacity: 0 }}
            transition={{ type: "spring", stiffness: 280, damping: 24 }}
            className="flex h-full w-full cursor-grab flex-col justify-between rounded-2xl border border-border bg-card p-6 shadow-lg active:cursor-grabbing"
          >
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <Badge variant="outline">{topJob.creator_handle}</Badge>
                <div className="flex items-center gap-1.5">
                  <Badge variant="secondary">
                    {STAGE_LABELS[topJob.stage] || topJob.stage}
                  </Badge>
                  <Badge variant="secondary">Rev {topJob.active_revision}</Badge>
                  <span className="rounded-full bg-emerald-500/10 px-2.5 py-0.5 text-xs font-medium text-emerald-700 dark:text-emerald-300">
                    {formatInr(topJob.cost_inr)}
                  </span>
                </div>
              </div>

              <Link
                href={`/jobs/${topJob.id}`}
                className="block text-xl font-semibold leading-snug text-foreground hover:text-primary hover:underline"
              >
                {topJob.topic_title}
              </Link>
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-medium text-primary">
                  {getNextActionForStage(topJob.stage, topJob.artifacts)}
                </span>
                <Badge variant="outline">{countJobAssets(topJob.artifacts)} assets</Badge>
              </div>

              {topJob.stage === "STORYBOARD_VISUALS" && (
                <div className="flex items-center gap-1.5 rounded-md border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs font-medium text-amber-700 dark:text-amber-300">
                  <Lock className="h-3.5 w-3.5" />
                  Zero-Dollar Gate: Approving unlocks paid Avatar Rendering
                </div>
              )}

              {firstRevision && (
                <details className="rounded-lg border border-border bg-muted/50 p-3 text-xs">
                  <summary className="cursor-pointer font-semibold text-foreground">
                    Inspect {firstRevision.hooks?.length || 0} Hooks & Script (Rev {firstRevision.revision_number})
                  </summary>
                  <div className="mt-2 max-h-36 space-y-1.5 overflow-y-auto text-muted-foreground">
                    {(firstRevision.hooks || []).slice(0, 3).map((h, i) => (
                      <p key={i} className="rounded bg-background/70 p-1.5">
                        <strong className="text-foreground">Hook {i + 1}:</strong> {h.display_text}
                      </p>
                    ))}
                  </div>
                </details>
              )}
            </div>

            <div className="flex items-center justify-between border-t border-border/60 pt-3 text-xs text-muted-foreground">
              <span>{queue.length} in queue</span>
              <div className="flex items-center gap-2">
                {assetKey && (
                  <AssetActions
                    assetKey={assetKey}
                    title={topJob.topic_title}
                    accessToken={accessToken}
                    onNotify={onNotify}
                  />
                )}
                {onDelete && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => onDelete(topJob)}
                    aria-label={`Delete ${topJob.topic_title}`}
                    className="h-7 px-2 text-rose-400 hover:text-rose-500"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                )}
              </div>
            </div>
          </motion.div>
        </AnimatePresence>
      </div>

      {/* Accessible Desktop / Keyboard Action Buttons */}
      <div className="grid w-full grid-cols-4 gap-2">
        <Button
          type="button"
          variant="outline"
          disabled={submitting}
          onClick={() => setRejectDrawerOpen(true)}
          aria-label="Reject (Swipe Left)"
          className="gap-1.5 border-rose-500/30 text-rose-600 hover:bg-rose-500/10 dark:text-rose-400"
        >
          <X className="h-4 w-4" />
          Reject
        </Button>

        <Button
          type="button"
          variant="outline"
          disabled={submitting}
          onClick={handleDeferClick}
          aria-label="Defer (Swipe Down)"
          className="gap-1.5"
        >
          <Clock className="h-4 w-4" />
          Defer
        </Button>

        <Button
          type="button"
          variant="outline"
          disabled={submitting}
          onClick={() => setReviseBoxOpen(true)}
          aria-label="Revise (Swipe Up)"
          className="gap-1.5 border-amber-500/30 text-amber-600 hover:bg-amber-500/10 dark:text-amber-400"
        >
          <MessageSquarePlus className="h-4 w-4" />
          Revise
        </Button>

        <Button
          type="button"
          disabled={submitting}
          onClick={handleApproveClick}
          aria-label="Approve (Swipe Right)"
          className="gap-1.5 bg-emerald-600 text-white hover:bg-emerald-700"
        >
          <Check className="h-4 w-4" />
          Approve
        </Button>
      </div>

      {/* Reject Reason Drawer (Swipe Left) */}
      {rejectDrawerOpen && (
        <form
          onSubmit={handleRejectSubmit}
          role="dialog"
          aria-label="Reject Reason Drawer"
          className="w-full space-y-3 rounded-xl border border-rose-500/40 bg-card p-4 shadow-md"
        >
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-foreground">
              Why are you rejecting &ldquo;{topJob.topic_title}&rdquo;?
            </h3>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setRejectDrawerOpen(false)}
              aria-label="Close reject drawer"
            >
              <X className="h-4 w-4" />
            </Button>
          </div>

          <div className="flex flex-wrap gap-2">
            {REJECT_CHIPS.map((chip) => {
              const selected = rejectReason === chip;
              return (
                <button
                  key={chip}
                  type="button"
                  onClick={() => setRejectReason(chip)}
                  className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                    selected
                      ? "border-rose-500 bg-rose-500/15 text-rose-700 dark:text-rose-300"
                      : "border-border bg-muted/50 text-muted-foreground hover:bg-muted"
                  }`}
                >
                  {chip}
                </button>
              );
            })}
          </div>

          <Input
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
            placeholder="Or enter a custom rejection reason..."
            aria-label="Rejection reason"
          />

          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setRejectDrawerOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" variant="destructive" size="sm" disabled={submitting}>
              Confirm Reject
            </Button>
          </div>
        </form>
      )}

      {/* Instructional Feedback Box (Swipe Up) */}
      {reviseBoxOpen && (
        <form
          onSubmit={handleReviseSubmit}
          role="dialog"
          aria-label="Instructional Feedback Box"
          className="w-full space-y-3 rounded-xl border border-amber-500/40 bg-card p-4 shadow-md"
        >
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-foreground">
              Send Revision Instructions
            </h3>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setReviseBoxOpen(false)}
              aria-label="Close revision box"
            >
              <X className="h-4 w-4" />
            </Button>
          </div>

          <Textarea
            value={reviseFeedback}
            onChange={(e) => setReviseFeedback(e.target.value)}
            placeholder="e.g., Make hook 1 punchier, slow down pacing on slide 3..."
            aria-label="Instructional feedback"
            rows={3}
          />

          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setReviseBoxOpen(false)}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              size="sm"
              disabled={submitting || !reviseFeedback.trim()}
            >
              Send Feedback
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}
