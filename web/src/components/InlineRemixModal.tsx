"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Sparkles, X } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useNotifications } from "@/components/NotificationsProvider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

interface CreatorOption {
  id: string;
  handle: string;
  display_name: string;
}

interface InlineRemixModalProps {
  open: boolean;
  onClose: () => void;
  accessToken: string;
  sourceType: "trend_radar" | "creator_audit" | "direct_remix";
  defaultUrl: string;
  defaultTitle: string;
}

export function InlineRemixModal({
  open,
  onClose,
  accessToken,
  sourceType,
  defaultUrl,
  defaultTitle,
}: InlineRemixModalProps) {
  const notifs = useNotifications();
  const [creators, setCreators] = useState<CreatorOption[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [title, setTitle] = useState(defaultTitle);
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [createdJobs, setCreatedJobs] = useState<Array<{ id: string; creator_handle: string }>>([]);

  useEffect(() => {
    setTitle(defaultTitle);
    setCreatedJobs([]);
    setError(null);
  }, [defaultTitle, defaultUrl, open]);

  useEffect(() => {
    if (!open || !accessToken || creators.length > 0) return;
    apiFetch<CreatorOption[]>("/api/v1/creators", accessToken)
      .then((list) => {
        setCreators(list);
        setSelectedIds(list.map((c) => c.id));
      })
      .catch(() => {});
  }, [open, accessToken, creators.length]);

  if (!open) return null;

  const toggleCreator = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleLaunch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (selectedIds.length === 0) {
      setError("Select at least 1 creator.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const res = await apiFetch<{ jobs: Array<{ id: string; creator_handle: string }> }>(
        "/api/v1/seeds/ingest",
        accessToken,
        {
          method: "POST",
          body: JSON.stringify({
            source_type: sourceType,
            url: defaultUrl,
            title: title.trim() || null,
            raw_text: notes.trim() || null,
            creator_ids: selectedIds,
            run_in_background: true,
          }),
        }
      );
      setCreatedJobs(res.jobs);
      notifs?.pushNotification({
        level: "info",
        title: "Background Remix Started",
        message: `Fanned out ${res.jobs.length} job(s). Auto-advancing to Voice Audition.`,
        job_id: res.jobs[0]?.id,
        stage: "SCRIPT_REVIEW",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Remix failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-black/50" onClick={onClose} />
      <div
        role="dialog"
        aria-label="Inline Remix Modal"
        className="relative z-10 w-full max-w-lg rounded-xl border border-border bg-card p-6 shadow-2xl space-y-4"
      >
        <div className="flex items-center justify-between">
          <h3 className="text-lg font-semibold flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-primary" />
            Inline Background Remix
          </h3>
          <Button variant="ghost" size="sm" onClick={onClose} aria-label="Close modal">
            <X className="h-4 w-4" />
          </Button>
        </div>

        {createdJobs.length > 0 ? (
          <div className="space-y-3 text-sm">
            <p className="text-emerald-600 font-medium">
              Fanned out {createdJobs.length} job(s) running in the background to Voice Audition:
            </p>
            <div className="space-y-1.5">
              {createdJobs.map((j) => (
                <Link
                  key={j.id}
                  href={`/jobs/${j.id}`}
                  className="flex items-center justify-between rounded-md border border-border p-2.5 hover:bg-muted"
                >
                  <span>{j.creator_handle}</span>
                  <span className="text-xs text-primary">Open Job →</span>
                </Link>
              ))}
            </div>
            <Button onClick={onClose} className="w-full">
              Done
            </Button>
          </div>
        ) : (
          <form onSubmit={handleLaunch} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="inline_title">Topic Title</Label>
              <Input id="inline_title" value={title} onChange={(e) => setTitle(e.target.value)} required />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="inline_notes">Angle / Director Notes (Optional)</Label>
              <Textarea
                id="inline_notes"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Focus on 48h benchmark delta..."
              />
            </div>

            <div className="space-y-1.5">
              <Label>Target Creators ({selectedIds.length} selected)</Label>
              <div className="flex flex-wrap gap-2">
                {creators.map((c) => {
                  const active = selectedIds.includes(c.id);
                  return (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => toggleCreator(c.id)}
                      className={`rounded-md border px-2.5 py-1 text-xs font-medium ${
                        active
                          ? "border-primary bg-primary/15 text-primary"
                          : "border-border text-muted-foreground"
                      }`}
                    >
                      {c.display_name} ({c.handle})
                    </button>
                  );
                })}
              </div>
            </div>

            {error && <p className="text-xs text-red-500">{error}</p>}

            <div className="flex justify-end gap-2">
              <Button type="button" variant="ghost" onClick={onClose}>
                Cancel
              </Button>
              <Button type="submit" disabled={submitting}>
                {submitting ? "Launching..." : "Launch Background Remix"}
              </Button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
