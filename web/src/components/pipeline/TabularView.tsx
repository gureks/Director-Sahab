"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { Archive, CheckSquare, Search, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { AssetActions } from "@/components/pipeline/AssetActions";
import {
  countJobAssets,
  extractPrimaryAssetKey,
  formatInr,
  getNextActionForStage,
  KANBAN_COLUMNS,
  STAGE_LABELS,
  type PipelineJob,
} from "@/components/pipeline/types";

interface TabularViewProps {
  jobs: PipelineJob[];
  accessToken: string;
  onBulkTransition: (jobIds: string[], action: "approve" | "archive") => Promise<void>;
  onDelete?: (job: PipelineJob) => Promise<void>;
  onNotify?: (message: string) => void;
}

export function TabularView({
  jobs,
  accessToken,
  onBulkTransition,
  onDelete,
  onNotify,
}: TabularViewProps) {
  const [search, setSearch] = useState("");
  const [creatorFilter, setCreatorFilter] = useState("ALL");
  const [stageFilter, setStageFilter] = useState("ALL");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [submitting, setSubmitting] = useState(false);

  const creators = useMemo(() => {
    const unique = new Set(jobs.map((j) => j.creator_handle));
    return Array.from(unique).sort();
  }, [jobs]);

  const filteredJobs = useMemo(() => {
    const q = search.trim().toLowerCase();
    return jobs.filter((job) => {
      if (creatorFilter !== "ALL" && job.creator_handle !== creatorFilter) return false;
      if (stageFilter !== "ALL" && job.stage !== stageFilter) return false;
      if (
        q &&
        !job.topic_title.toLowerCase().includes(q) &&
        !job.creator_handle.toLowerCase().includes(q) &&
        !(job.source_url ?? "").toLowerCase().includes(q) &&
        !(job.source_type ?? "").toLowerCase().includes(q) &&
        !job.stage.toLowerCase().includes(q) &&
        !job.id.toLowerCase().includes(q) &&
        !getNextActionForStage(job.stage, job.artifacts).toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [jobs, creatorFilter, stageFilter, search]);

  const allFilteredSelected =
    filteredJobs.length > 0 && filteredJobs.every((j) => selectedIds.includes(j.id));

  const toggleAll = () => {
    if (allFilteredSelected) {
      const filteredSet = new Set(filteredJobs.map((j) => j.id));
      setSelectedIds((prev) => prev.filter((id) => !filteredSet.has(id)));
    } else {
      const merged = new Set([...selectedIds, ...filteredJobs.map((j) => j.id)]);
      setSelectedIds(Array.from(merged));
    }
  };

  const toggleRow = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleBulk = async (action: "approve" | "archive") => {
    if (selectedIds.length === 0) return;
    setSubmitting(true);
    try {
      await onBulkTransition(selectedIds, action);
      setSelectedIds([]);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-4" data-testid="tabular-view">
      {/* Filter Controls */}
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-border bg-card p-3">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by topic, creator, or job ID..."
            aria-label="Search jobs"
            className="pl-8"
          />
        </div>

        <select
          aria-label="Filter by creator"
          value={creatorFilter}
          onChange={(e) => setCreatorFilter(e.target.value)}
          className="h-9 rounded-md border border-input bg-background px-3 text-sm text-foreground"
        >
          <option value="ALL">All Creators</option>
          {creators.map((handle) => (
            <option key={handle} value={handle}>
              {handle}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by stage"
          value={stageFilter}
          onChange={(e) => setStageFilter(e.target.value)}
          className="h-9 rounded-md border border-input bg-background px-3 text-sm text-foreground"
        >
          <option value="ALL">All Stages</option>
          {KANBAN_COLUMNS.map((col) => (
            <option key={col.key} value={col.key}>
              {col.label}
            </option>
          ))}
          <option value="ARCHIVED_REJECTED">Archived / Rejected</option>
        </select>
      </div>

      {/* Bulk Transition Bar */}
      {selectedIds.length > 0 && (
        <div
          role="region"
          aria-label="Bulk transition actions"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-primary/30 bg-primary/5 px-4 py-2.5"
        >
          <span className="text-sm font-medium text-foreground">
            {selectedIds.length} job{selectedIds.length === 1 ? "" : "s"} selected
          </span>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              size="sm"
              disabled={submitting}
              onClick={() => handleBulk("approve")}
              className="gap-1.5"
            >
              <CheckSquare className="h-4 w-4" />
              Approve Selected
            </Button>
            <Button
              type="button"
              variant="destructive"
              size="sm"
              disabled={submitting}
              onClick={() => handleBulk("archive")}
              className="gap-1.5"
            >
              <Archive className="h-4 w-4" />
              Archive Selected
            </Button>
          </div>
        </div>
      )}

      {/* High-density Table */}
      <div className="overflow-x-auto rounded-xl border border-border bg-card">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-border bg-muted/40 text-xs uppercase tracking-wider text-muted-foreground">
            <tr>
              <th className="w-10 px-3 py-2.5">
                <input
                  type="checkbox"
                  aria-label="Select all visible jobs"
                  checked={allFilteredSelected}
                  onChange={toggleAll}
                  className="h-4 w-4 rounded border-border"
                />
              </th>
              <th className="px-3 py-2.5">Topic</th>
              <th className="px-3 py-2.5">Creator</th>
              <th className="px-3 py-2.5">Stage</th>
              <th className="px-3 py-2.5">Rev</th>
              <th className="px-3 py-2.5">Burn</th>
              <th className="px-3 py-2.5 text-right">Assets</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/70">
            {filteredJobs.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-sm text-muted-foreground">
                  No jobs match the current filters.
                </td>
              </tr>
            ) : (
              filteredJobs.map((job) => {
                const checked = selectedIds.includes(job.id);
                const assetKey = extractPrimaryAssetKey(job.artifacts);

                return (
                  <tr
                    key={job.id}
                    className={checked ? "bg-primary/5" : "hover:bg-muted/30"}
                  >
                    <td className="px-3 py-2.5">
                      <input
                        type="checkbox"
                        aria-label={`Select ${job.topic_title}`}
                        checked={checked}
                        onChange={() => toggleRow(job.id)}
                        className="h-4 w-4 rounded border-border"
                      />
                    </td>
                    <td className="px-3 py-2.5 font-medium">
                      <Link
                        href={`/jobs/${job.id}`}
                        className="text-foreground hover:text-primary hover:underline"
                      >
                        {job.topic_title}
                      </Link>
                      <div className="text-[11px] font-normal text-primary">
                        {getNextActionForStage(job.stage, job.artifacts)} · {countJobAssets(job.artifacts)} assets
                      </div>
                    </td>
                    <td className="px-3 py-2.5">
                      <Badge variant="outline">{job.creator_handle}</Badge>
                    </td>
                    <td className="px-3 py-2.5">
                      <Badge variant="secondary">
                        {STAGE_LABELS[job.stage] || job.stage}
                      </Badge>
                    </td>
                    <td className="px-3 py-2.5 text-xs text-muted-foreground">
                      Rev {job.active_revision}
                    </td>
                    <td className="px-3 py-2.5 font-mono text-xs">
                      {formatInr(job.cost_inr)}
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="flex items-center justify-end gap-1.5">
                        {assetKey ? (
                          <AssetActions
                            assetKey={assetKey}
                            title={job.topic_title}
                            accessToken={accessToken}
                            onNotify={onNotify}
                            compact
                          />
                        ) : (
                          <span className="text-xs text-muted-foreground">—</span>
                        )}
                        {onDelete && (
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            onClick={() => onDelete(job)}
                            aria-label={`Delete ${job.topic_title}`}
                            className="h-7 px-1.5 text-rose-400 hover:text-rose-500"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
