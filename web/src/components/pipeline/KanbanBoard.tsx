"use client";

import Link from "next/link";
import { ArrowRight, Lock, RotateCcw, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { AssetActions } from "@/components/pipeline/AssetActions";
import {
  countJobAssets,
  extractPrimaryAssetKey,
  formatInr,
  getEffectiveStage,
  getKanbanCardBorderClass,
  getNextActionForStage,
  KANBAN_COLUMNS,
  type PipelineJob,
} from "@/components/pipeline/types";

interface KanbanBoardProps {
  jobs: PipelineJob[];
  accessToken: string;
  busyJobId: string | null;
  onApprove: (job: PipelineJob) => Promise<void>;
  onRollback: (job: PipelineJob) => Promise<void>;
  onDelete?: (job: PipelineJob) => Promise<void>;
  onNotify?: (message: string) => void;
}

export function KanbanBoard({
  jobs,
  accessToken,
  busyJobId,
  onApprove,
  onRollback,
  onDelete,
  onNotify,
}: KanbanBoardProps) {
  return (
    <div className="flex gap-4 overflow-x-auto pb-4" data-testid="kanban-board">
      {KANBAN_COLUMNS.map((col) => {
        const columnJobs = jobs.filter((job) => getEffectiveStage(job) === col.key);

        return (
          <section
            key={col.key}
            aria-label={col.label}
            className="flex w-72 shrink-0 flex-col rounded-xl border border-border bg-muted/30 p-3"
          >
            <header className="mb-3 flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-foreground">
                {col.label}
              </h2>
              <Badge variant="secondary" className="text-[11px]">
                {columnJobs.length}
              </Badge>
            </header>

            <div className="flex flex-1 flex-col gap-2.5">
              {columnJobs.length === 0 ? (
                <div className="rounded-lg border border-dashed border-border/80 p-4 text-center text-xs text-muted-foreground">
                  No jobs in {col.label}
                </div>
              ) : (
                columnJobs.map((job) => {
                  const assetKey = extractPrimaryAssetKey(job.artifacts);
                  const isBusy = busyJobId === job.id;
                  const isPaidGate = job.stage === "STORYBOARD_VISUALS";
                  const canApprove = job.stage !== "PUBLISHED_LIVE" && job.stage !== "ARCHIVED_REJECTED";
                  const canRollback = job.active_revision > 1;

                  return (
                    <article
                      key={job.id}
                      data-testid={`kanban-card-${job.id}`}
                      className={`rounded-lg border bg-card p-3 shadow-sm transition-shadow hover:shadow-md ${getKanbanCardBorderClass(job)}`}
                    >
                      <div className="mb-2 flex items-center justify-between gap-2">
                        <Badge variant="outline" className="max-w-[140px] truncate text-[11px]">
                          {job.creator_handle}
                        </Badge>
                        <div className="flex items-center gap-1">
                          <Badge variant="secondary" className="px-1.5 py-0 text-[10px]">
                            Rev {job.active_revision}
                          </Badge>
                          <span className="rounded-full bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-700 dark:text-emerald-300">
                            {formatInr(job.cost_inr)}
                          </span>
                        </div>
                      </div>

                      <Link
                        href={`/jobs/${job.id}`}
                        className="block text-sm font-medium leading-snug text-foreground hover:text-primary hover:underline"
                      >
                        {job.topic_title}
                      </Link>
                      <div className="mt-1.5 flex flex-wrap items-center justify-between gap-1 text-[11px]">
                        <span className="font-medium text-primary">
                          {getNextActionForStage(job.stage, job.artifacts)}
                        </span>
                        <Badge variant="outline" className="px-1.5 py-0 text-[10px]">
                          {countJobAssets(job.artifacts)} assets
                        </Badge>
                      </div>

                      {isPaidGate && (
                        <p className="mt-1.5 flex items-center gap-1 text-[11px] font-medium text-amber-600 dark:text-amber-400">
                          <Lock className="h-3 w-3" />
                          Zero-Dollar Paid Gate
                        </p>
                      )}

                      {assetKey && (
                        <div className="mt-2.5">
                          <AssetActions
                            assetKey={assetKey}
                            title={job.topic_title}
                            accessToken={accessToken}
                            onNotify={onNotify}
                            compact
                          />
                        </div>
                      )}

                      <div className="mt-3 flex items-center justify-between gap-1.5 border-t border-border/60 pt-2">
                        <div className="flex items-center gap-1">
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            disabled={isBusy || !canRollback}
                            onClick={() => onRollback(job)}
                            aria-label={`Rollback ${job.topic_title}`}
                            className="h-7 gap-1 px-2 text-xs text-muted-foreground"
                          >
                            <RotateCcw className="h-3 w-3" />
                            Rollback
                          </Button>
                          {onDelete && (
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              disabled={isBusy}
                              onClick={() => onDelete(job)}
                              aria-label={`Delete ${job.topic_title}`}
                              className="h-7 px-1.5 text-rose-400 hover:text-rose-500"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </Button>
                          )}
                        </div>

                        {canApprove && (
                          <Button
                            type="button"
                            size="sm"
                            disabled={isBusy}
                            onClick={() => onApprove(job)}
                            aria-label={`Approve ${job.topic_title}`}
                            className="h-7 gap-1 px-2.5 text-xs"
                          >
                            {isPaidGate ? "Unlock Render" : "Approve"}
                            <ArrowRight className="h-3 w-3" />
                          </Button>
                        )}
                      </div>
                    </article>
                  );
                })
              )}
            </div>
          </section>
        );
      })}
    </div>
  );
}
