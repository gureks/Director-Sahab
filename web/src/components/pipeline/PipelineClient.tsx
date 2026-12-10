"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Kanban, Layers, RefreshCw, Search, Table2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { KanbanBoard } from "@/components/pipeline/KanbanBoard";
import { TabularView } from "@/components/pipeline/TabularView";
import { SwipeDeck } from "@/components/pipeline/SwipeDeck";
import {
  getEffectiveStage,
  getNextActionForStage,
  type PipelineJob,
  type PipelineView,
} from "@/components/pipeline/types";

interface PipelineClientProps {
  initialJobs: PipelineJob[];
  initialView?: PipelineView;
  accessToken: string;
}

const VIEW_TABS: Array<{
  id: PipelineView;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  { id: "kanban", label: "Kanban Board", icon: Kanban },
  { id: "table", label: "Tabular View", icon: Table2 },
  { id: "swipe", label: "Swipe Triage", icon: Layers },
];

export function PipelineClient({
  initialJobs,
  initialView = "kanban",
  accessToken,
}: PipelineClientProps) {
  const [jobs, setJobs] = useState<PipelineJob[]>(initialJobs);
  const [view, setView] = useState<PipelineView>(initialView);
  const [busyJobId, setBusyJobId] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [creatorFilter, setCreatorFilter] = useState("ALL");
  const [toast, setToast] = useState<{ message: string; kind: "success" | "error" } | null>(null);

  const creatorHandles = useMemo(() => {
    return Array.from(new Set(jobs.map((j) => j.creator_handle))).sort();
  }, [jobs]);

  const filteredJobs = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return jobs.filter((job) => {
      if (creatorFilter !== "ALL" && job.creator_handle !== creatorFilter) return false;
      if (!q) return true;
      const haystack = [
        job.topic_title,
        job.creator_handle,
        job.source_url ?? "",
        job.source_type ?? "",
        job.stage,
        getEffectiveStage(job),
        getNextActionForStage(job.stage, job.artifacts),
        job.id,
        `rev ${job.active_revision}`,
        String(job.cost_inr ?? ""),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [jobs, creatorFilter, searchQuery]);

  useEffect(() => {
    setView(initialView);
  }, [initialView]);

  const notify = useCallback((message: string, kind: "success" | "error" = "success") => {
    setToast({ message, kind });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(timer);
  }, [toast]);

  const switchView = (nextView: PipelineView) => {
    setView(nextView);
    if (typeof window !== "undefined") {
      const url = new URL(window.location.href);
      url.searchParams.set("view", nextView);
      window.history.replaceState({}, "", url.toString());
    }
  };

  const refreshJobs = useCallback(async () => {
    setRefreshing(true);
    try {
      const fresh = await apiFetch<PipelineJob[]>("/api/v1/pipeline/jobs", accessToken);
      setJobs(fresh);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to refresh pipeline jobs", "error");
    } finally {
      setRefreshing(false);
    }
  }, [accessToken, notify]);

  const handleApprove = async (job: PipelineJob) => {
    setBusyJobId(job.id);
    try {
      await apiFetch(`/api/v1/pipeline/jobs/${job.id}/transition`, accessToken, {
        method: "POST",
        body: JSON.stringify({
          action: "approve",
          explicit_approval: job.stage === "STORYBOARD_VISUALS",
        }),
      });
      await refreshJobs();
      notify(`Approved "${job.topic_title}"`);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Approve transition failed", "error");
    } finally {
      setBusyJobId(null);
    }
  };

  const handleDelete = async (job: PipelineJob) => {
    setBusyJobId(job.id);
    try {
      await apiFetch(`/api/v1/pipeline/jobs/${job.id}`, accessToken, { method: "DELETE" });
      await refreshJobs();
      notify(`Deleted "${job.topic_title}"`);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Delete failed", "error");
    } finally {
      setBusyJobId(null);
    }
  };

  const handleReject = async (job: PipelineJob, reason: string) => {
    setBusyJobId(job.id);
    try {
      await apiFetch(`/api/v1/pipeline/jobs/${job.id}/transition`, accessToken, {
        method: "POST",
        body: JSON.stringify({
          action: "reject",
          reason_or_note: reason,
        }),
      });
      await refreshJobs();
      notify(`Rejected "${job.topic_title}" (${reason})`);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Reject transition failed", "error");
    } finally {
      setBusyJobId(null);
    }
  };

  const handleDefer = async (job: PipelineJob) => {
    try {
      await apiFetch(`/api/v1/pipeline/jobs/${job.id}/transition`, accessToken, {
        method: "POST",
        body: JSON.stringify({ action: "defer" }),
      });
    } catch {
      // Queue order is already updated optimistically in SwipeDeck
    }
  };

  const handleRollback = async (job: PipelineJob) => {
    const targetRev = Math.max(1, job.active_revision - 1);
    setBusyJobId(job.id);
    try {
      await apiFetch(`/api/v1/pipeline/jobs/${job.id}/rollback`, accessToken, {
        method: "POST",
        body: JSON.stringify({ revision_number: targetRev }),
      });
      await refreshJobs();
      notify(`Rolled back "${job.topic_title}" to Rev ${targetRev}`);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Rollback failed", "error");
    } finally {
      setBusyJobId(null);
    }
  };

  const handleBulkTransition = async (jobIds: string[], action: "approve" | "archive") => {
    try {
      await apiFetch("/api/v1/pipeline/jobs/bulk-transition", accessToken, {
        method: "POST",
        body: JSON.stringify({
          job_ids: jobIds,
          action: action === "archive" ? "reject" : "approve",
        }),
      });
      await refreshJobs();
      notify(
        `${action === "approve" ? "Approved" : "Archived"} ${jobIds.length} job${
          jobIds.length === 1 ? "" : "s"
        }`
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : "Bulk transition failed", "error");
    }
  };

  const handleRevise = async (job: PipelineJob, feedback: string) => {
    setBusyJobId(job.id);
    try {
      await apiFetch(`/api/v1/jobs/${job.id}/feedback`, accessToken, {
        method: "POST",
        body: JSON.stringify({
          swipe_direction: "up",
          raw_feedback: feedback,
        }),
      });
      await refreshJobs();
      notify(`Sent revision instructions for "${job.topic_title}"`);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to send feedback", "error");
    } finally {
      setBusyJobId(null);
    }
  };

  return (
    <div className="space-y-6 p-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">
            Gate Dashboard
          </h1>
          <p className="text-sm text-muted-foreground">
            Review, approve, or triage production jobs across all 7 pipeline gates.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div
            role="tablist"
            aria-label="Pipeline view switcher"
            className="inline-flex rounded-lg border border-border bg-muted/40 p-1"
          >
            {VIEW_TABS.map((tab) => {
              const Icon = tab.icon;
              const active = view === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => switchView(tab.id)}
                  className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                    active
                      ? "bg-background text-foreground shadow-sm"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </div>

          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={refreshing}
            onClick={refreshJobs}
            aria-label="Refresh jobs"
            className="gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </div>
      </header>

      {/* Universal Search & Creator Filter across all views */}
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-border bg-card p-3">
        <div className="relative min-w-[240px] flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search across all views by title, creator, YouTube/source URL, stage, or ID..."
            aria-label="Search all jobs"
            className="pl-8"
          />
        </div>
        <select
          aria-label="Filter all views by creator"
          value={creatorFilter}
          onChange={(e) => setCreatorFilter(e.target.value)}
          className="h-9 rounded-md border border-input bg-background px-3 text-sm"
        >
          <option value="ALL">All Creators</option>
          {creatorHandles.map((handle) => (
            <option key={handle} value={handle}>
              {handle}
            </option>
          ))}
        </select>
        {(searchQuery || creatorFilter !== "ALL") && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => {
              setSearchQuery("");
              setCreatorFilter("ALL");
            }}
          >
            Clear ({filteredJobs.length})
          </Button>
        )}
      </div>

      {toast && (
        <div
          role="status"
          aria-live="polite"
          className={`rounded-lg border px-4 py-2.5 text-sm font-medium ${
            toast.kind === "error"
              ? "border-rose-500/40 bg-rose-500/10 text-rose-700 dark:text-rose-300"
              : "border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
          }`}
        >
          {toast.message}
        </div>
      )}

      {view === "kanban" && (
        <KanbanBoard
          jobs={filteredJobs}
          accessToken={accessToken}
          busyJobId={busyJobId}
          onApprove={handleApprove}
          onRollback={handleRollback}
          onDelete={handleDelete}
          onNotify={(msg) => notify(msg)}
        />
      )}

      {view === "table" && (
        <TabularView
          jobs={filteredJobs}
          accessToken={accessToken}
          onBulkTransition={handleBulkTransition}
          onDelete={handleDelete}
          onNotify={(msg) => notify(msg)}
        />
      )}

      {view === "swipe" && (
        <SwipeDeck
          jobs={filteredJobs}
          accessToken={accessToken}
          onApprove={handleApprove}
          onReject={handleReject}
          onRevise={handleRevise}
          onDefer={handleDefer}
          onDelete={handleDelete}
          onNotify={(msg) => notify(msg)}
        />
      )}
    </div>
  );
}
