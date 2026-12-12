"use client";

import { useEffect, useRef, useState } from "react";
import {
  Check,
  Film,
  GripHorizontal,
  Image as ImageIcon,
  Layers,
  RefreshCw,
  Search,
  Upload,
  X,
} from "lucide-react";
import { apiFetch, getApiBaseUrl } from "@/lib/api";
import { AssetActions } from "@/components/pipeline/AssetActions";
import { Badge, type BadgeProps } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export interface TimelineSegment {
  id: string;
  job_id: string;
  revision_number: number;
  line_index: number;
  spoken_text: string;
  start_ms: number;
  end_ms: number;
  asset_type: string;
  asset_storage_key: string;
  applied_style_id: string | null;
  motion_preset: string;
}

export interface AlternativeCandidate {
  id: string;
  source: string;
  title: string;
  preview_url: string;
  download_url: string | null;
  asset_type: string;
}

interface StyleOption {
  id: string;
  name: string;
  style_spec?: { renderer?: string; motion_preset?: string };
}

interface TimelineEditorProps {
  jobId: string;
  accessToken: string;
  initialSegments?: TimelineSegment[];
  compiledPreviewKey?: string | null;
  finalVideoKey?: string | null;
  availableStyles?: StyleOption[];
  orderedStyleIds?: string[];
  onSaveStyleStack?: (ids: string[]) => Promise<void>;
  onRegenerateVisuals?: () => Promise<void>;
  onNotify?: (message: string) => void;
}

const SOURCE_BADGE_MAP: Record<
  string,
  { label: string; variant: NonNullable<BadgeProps["variant"]> }
> = {
  source_media: { label: "source_media", variant: "info" },
  playwright_live: { label: "playwright_live", variant: "warning" },
  stock_openverse: { label: "stock_openverse", variant: "secondary" },
  hyperframes: { label: "hyperframes", variant: "default" },
  user_upload: { label: "user_upload", variant: "success" },
};

function resolvePreviewSrc(storageKey: string): string {
  if (!storageKey) return "";
  if (storageKey.startsWith("http://") || storageKey.startsWith("https://")) {
    return storageKey;
  }
  return `/api/assets/${storageKey.replace(/^\/+/, "")}`;
}

function isVideoKey(key: string): boolean {
  const lower = key.toLowerCase().split("?")[0];
  return lower.endsWith(".mp4") || lower.endsWith(".webm") || lower.endsWith(".mov");
}

function formatMsRange(startMs: number, endMs: number): string {
  return `${startMs}ms - ${endMs}ms`;
}

const EMPTY_STYLE_IDS: string[] = [];

export function TimelineEditor({
  jobId,
  accessToken,
  initialSegments,
  compiledPreviewKey,
  finalVideoKey,
  availableStyles = [],
  orderedStyleIds = EMPTY_STYLE_IDS,
  onSaveStyleStack,
  onRegenerateVisuals,
  onNotify,
}: TimelineEditorProps) {
  const [segments, setSegments] = useState<TimelineSegment[]>(initialSegments ?? []);
  const [loading, setLoading] = useState(!initialSegments);
  const [error, setError] = useState<string | null>(null);
  const [activeLineIndex, setActiveLineIndex] = useState<number | null>(
    initialSegments?.[0]?.line_index ?? null
  );
  const [transcriptQuery, setTranscriptQuery] = useState("");
  const [regenLoading, setRegenLoading] = useState(false);
  const [localStackIds, setLocalStackIds] = useState<string[]>(orderedStyleIds);
  const [fetchedCompiledKey, setFetchedCompiledKey] = useState<string | null>(null);
  const compiledVideoRef = useRef<HTMLVideoElement | null>(null);
  const orderedStyleKey = orderedStyleIds.join(",");
  const effectiveCompiledKey = compiledPreviewKey || finalVideoKey || fetchedCompiledKey;

  useEffect(() => {
    setLocalStackIds(orderedStyleIds);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [orderedStyleKey]);

  useEffect(() => {
    if (compiledPreviewKey || finalVideoKey || !accessToken) return;
    let cancelled = false;
    apiFetch<{
      job?: {
        artifacts?: {
          compiled_preview_key?: string;
          final_video_key?: string;
          top_preview_key?: string;
        };
      };
    }>(`/api/v1/seeds/jobs/${jobId}`, accessToken)
      .then((data) => {
        if (cancelled) return;
        const key =
          data?.job?.artifacts?.compiled_preview_key ||
          data?.job?.artifacts?.final_video_key ||
          data?.job?.artifacts?.top_preview_key ||
          null;
        if (key) setFetchedCompiledKey(key);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [jobId, accessToken, compiledPreviewKey, finalVideoKey]);

  const handleSelectSegment = (seg: TimelineSegment) => {
    setActiveLineIndex(seg.line_index);
    if (compiledVideoRef.current) {
      compiledVideoRef.current.currentTime = Math.max(0, seg.start_ms / 1000);
    }
  };

  // Resizable timeline container height (px) via Pointer Events
  const [panelHeight, setPanelHeight] = useState<number>(380);
  const dragStateRef = useRef<{ startY: number; startHeight: number } | null>(null);

  // Inline dialogue editing state
  const [draftTexts, setDraftTexts] = useState<Record<number, string>>({});
  const [savingLine, setSavingLine] = useState<number | null>(null);

  // Drag-and-drop upload state
  const [dragOverLine, setDragOverLine] = useState<number | null>(null);
  const [uploadingLine, setUploadingLine] = useState<number | null>(null);

  // Alternatives drawer/popover state
  const [altOpenLine, setAltOpenLine] = useState<number | null>(null);
  const [altLoading, setAltLoading] = useState(false);
  const [altCandidates, setAltCandidates] = useState<AlternativeCandidate[]>([]);
  const [swappingId, setSwappingId] = useState<string | null>(null);

  const loadSegments = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<TimelineSegment[]>(
        `/api/v1/jobs/${jobId}/segments`,
        accessToken
      );
      setSegments(data);
      if (data.length > 0) {
        setActiveLineIndex((prev) =>
          prev != null && data.some((s) => s.line_index === prev) ? prev : data[0].line_index
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load timeline segments");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!initialSegments && accessToken) {
      void loadSegments();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId, accessToken]);

  const activeSegment =
    segments.find((s) => s.line_index === activeLineIndex) ?? segments[0] ?? null;

  // Pointer-event resize handlers for the timeline container
  useEffect(() => {
    const onMove = (e: PointerEvent) => {
      if (!dragStateRef.current || !Number.isFinite(e.clientY)) return;
      const delta = e.clientY - dragStateRef.current.startY;
      const nextHeight = Math.min(760, Math.max(220, dragStateRef.current.startHeight + delta));
      setPanelHeight(nextHeight);
    };
    const onUp = () => {
      dragStateRef.current = null;
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    return () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
  }, []);

  const handleResizePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    const startY = Number.isFinite(e.clientY) ? e.clientY : 0;
    dragStateRef.current = { startY, startHeight: panelHeight };
    if (typeof e.currentTarget.setPointerCapture === "function") {
      try {
        e.currentTarget.setPointerCapture(e.pointerId);
      } catch {
        // Ignore in environments without pointer capture support
      }
    }
  };

  const handleResizePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragStateRef.current || !Number.isFinite(e.clientY)) return;
    const delta = e.clientY - dragStateRef.current.startY;
    const nextHeight = Math.min(760, Math.max(220, dragStateRef.current.startHeight + delta));
    setPanelHeight(nextHeight);
  };

  const handleResizePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    dragStateRef.current = null;
    if (typeof e.currentTarget.releasePointerCapture === "function") {
      try {
        e.currentTarget.releasePointerCapture(e.pointerId);
      } catch {
        // Ignore if pointer capture was not active
      }
    }
  };

  const handleSaveDialogue = async (seg: TimelineSegment) => {
    const nextText = (draftTexts[seg.line_index] ?? seg.spoken_text).trim();
    if (!nextText || nextText === seg.spoken_text) return;
    setSavingLine(seg.line_index);
    setError(null);
    try {
      const updated = await apiFetch<TimelineSegment>(
        `/api/v1/jobs/${jobId}/segments/${seg.line_index}`,
        accessToken,
        {
          method: "PATCH",
          body: JSON.stringify({ spoken_text: nextText }),
        }
      );
      setSegments((prev) =>
        prev.map((item) => (item.line_index === seg.line_index ? updated : item))
      );
      onNotify?.(`Updated dialogue for segment #${seg.line_index + 1}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save segment dialogue");
    } finally {
      setSavingLine(null);
    }
  };

  const handleUploadFile = async (seg: TimelineSegment, file: File) => {
    setUploadingLine(seg.line_index);
    setError(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await fetch(
        `${getApiBaseUrl()}/api/v1/jobs/${jobId}/segments/${seg.line_index}/upload`,
        {
          method: "POST",
          headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
          body: formData,
        }
      );
      if (!res.ok) {
        throw new Error(`Upload failed (${res.status}): ${await res.text()}`);
      }
      const updated = (await res.json()) as TimelineSegment;
      setSegments((prev) =>
        prev.map((item) => (item.line_index === seg.line_index ? updated : item))
      );
      setActiveLineIndex(seg.line_index);
      onNotify?.(`Uploaded custom media for segment #${seg.line_index + 1}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to upload segment media");
    } finally {
      setUploadingLine(null);
    }
  };

  const handleOpenAlternatives = async (seg: TimelineSegment) => {
    if (altOpenLine === seg.line_index) {
      setAltOpenLine(null);
      return;
    }
    setAltOpenLine(seg.line_index);
    setAltLoading(true);
    setAltCandidates([]);
    setError(null);
    try {
      const candidates = await apiFetch<AlternativeCandidate[]>(
        `/api/v1/jobs/${jobId}/segments/${seg.line_index}/alternatives`,
        accessToken
      );
      setAltCandidates(candidates);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load alternatives");
    } finally {
      setAltLoading(false);
    }
  };

  const handleSwapAlternative = async (
    seg: TimelineSegment,
    candidate: AlternativeCandidate
  ) => {
    setSwappingId(candidate.id);
    setError(null);
    try {
      const updated = await apiFetch<TimelineSegment>(
        `/api/v1/jobs/${jobId}/segments/${seg.line_index}`,
        accessToken,
        {
          method: "PATCH",
          body: JSON.stringify({
            asset_type: candidate.asset_type,
            asset_storage_key: candidate.download_url || candidate.preview_url,
          }),
        }
      );
      setSegments((prev) =>
        prev.map((item) => (item.line_index === seg.line_index ? updated : item))
      );
      setActiveLineIndex(seg.line_index);
      setAltOpenLine(null);
      onNotify?.(`Swapped segment #${seg.line_index + 1} with ${candidate.source} asset`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to swap alternative scene");
    } finally {
      setSwappingId(null);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center gap-2 py-4 text-xs text-muted-foreground">
        <RefreshCw className="h-3.5 w-3.5 animate-spin" />
        Loading timestamped timeline segments...
      </div>
    );
  }

  if (segments.length === 0) {
    return (
      <div className="space-y-2 py-2">
        {error && <p className="text-xs text-rose-500">{error}</p>}
        <p className="text-xs text-muted-foreground">
          Timeline segments load here once audio alignment &amp; visual waterfall complete.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-3" data-testid="timeline-editor">
      {error && (
        <p className="rounded-md border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-500">
          {error}
        </p>
      )}

      {/* Responsive desktop split-view (lg:grid-cols-12) & mobile vertical stack (grid-cols-1) */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left/Top: Single Active Segment Preview Pane */}
        <div
          className="space-y-3 rounded-lg border border-border bg-muted/20 p-3 lg:col-span-5"
          data-testid="timeline-preview-pane"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              {effectiveCompiledKey ? "Compiled Video Preview" : "Active Segment Preview"}
            </span>
            {activeSegment && (
              <Badge variant="outline" className="font-mono text-[11px]">
                {formatMsRange(activeSegment.start_ms, activeSegment.end_ms)}
              </Badge>
            )}
          </div>

          {effectiveCompiledKey ? (
            <div className="space-y-3">
              <div className="overflow-hidden rounded-md border border-border bg-black/90">
                <video
                  ref={compiledVideoRef}
                  data-testid="timeline-compiled-video"
                  controls
                  className="aspect-[9/16] max-h-[520px] w-full object-contain"
                  src={resolvePreviewSrc(effectiveCompiledKey)}
                />
              </div>
              {activeSegment && (
                <div className="space-y-1.5 text-xs">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge variant={SOURCE_BADGE_MAP[activeSegment.asset_type]?.variant ?? "outline"}>
                      {SOURCE_BADGE_MAP[activeSegment.asset_type]?.label ?? activeSegment.asset_type}
                    </Badge>
                    <Badge variant="outline" className="font-mono text-[10px]">
                      {activeSegment.motion_preset}
                    </Badge>
                  </div>
                  <p className="font-medium text-foreground">{activeSegment.spoken_text}</p>
                </div>
              )}
              <AssetActions
                assetKey={effectiveCompiledKey}
                title={`Compiled Timeline (${segments.length} cuts)`}
                accessToken={accessToken}
                onNotify={onNotify}
              />
            </div>
          ) : activeSegment ? (
            <div className="space-y-3">
              <div className="overflow-hidden rounded-md border border-border bg-black/90">
                {activeSegment.asset_storage_key ? (
                  isVideoKey(activeSegment.asset_storage_key) ? (
                    <video
                      key={activeSegment.asset_storage_key}
                      controls
                      className="aspect-[9/8] w-full object-contain"
                      src={resolvePreviewSrc(activeSegment.asset_storage_key)}
                    />
                  ) : (
                    <img
                      key={activeSegment.asset_storage_key}
                      src={resolvePreviewSrc(activeSegment.asset_storage_key)}
                      alt={activeSegment.spoken_text}
                      className="aspect-[9/8] w-full object-contain"
                    />
                  )
                ) : (
                  <div className="flex aspect-[9/8] items-center justify-center text-xs text-muted-foreground">
                    <Film className="mr-1.5 h-4 w-4" /> No visual assigned yet
                  </div>
                )}
              </div>

              <div className="space-y-1.5 text-xs">
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge
                    variant={
                      SOURCE_BADGE_MAP[activeSegment.asset_type]?.variant ?? "outline"
                    }
                  >
                    {SOURCE_BADGE_MAP[activeSegment.asset_type]?.label ??
                      activeSegment.asset_type}
                  </Badge>
                  <Badge variant="outline" className="font-mono text-[10px]">
                    {activeSegment.motion_preset}
                  </Badge>
                </div>
                <p className="font-medium text-foreground">{activeSegment.spoken_text}</p>
              </div>

              {activeSegment.asset_storage_key && (
                <AssetActions
                  assetKey={activeSegment.asset_storage_key}
                  title={`Segment ${activeSegment.line_index + 1} (${formatMsRange(
                    activeSegment.start_ms,
                    activeSegment.end_ms
                  )})`}
                  accessToken={accessToken}
                  onNotify={onNotify}
                />
              )}
            </div>
          ) : null}
        </div>

        {/* Right/Bottom: Draggable & Resizable Scrollable Segment List */}
        <div className="flex flex-col rounded-lg border border-border bg-card lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-3 py-2 text-xs">
            <span className="flex items-center gap-1.5 font-semibold">
              <Layers className="h-3.5 w-3.5 text-primary" />
              Line-by-Line Timeline ({segments.length} cuts · {((segments[segments.length - 1]?.end_ms || 0) / 1000).toFixed(1)}s)
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2 top-1/2 h-3 w-3 -translate-y-1/2 text-muted-foreground" />
                <Input
                  value={transcriptQuery}
                  onChange={(e) => setTranscriptQuery(e.target.value)}
                  placeholder="Search transcript..."
                  className="h-7 w-40 pl-7 text-[11px]"
                />
              </div>
              {onRegenerateVisuals && (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-7 gap-1 text-[11px]"
                  disabled={regenLoading}
                  onClick={async () => {
                    setRegenLoading(true);
                    try {
                      await onRegenerateVisuals();
                    } finally {
                      setRegenLoading(false);
                    }
                  }}
                >
                  <RefreshCw className={`h-3 w-3 ${regenLoading ? "animate-spin" : ""}`} />
                  {regenLoading ? "Rendering..." : "Regen Visuals"}
                </Button>
              )}
            </div>
          </div>

          {availableStyles.length > 0 && onSaveStyleStack && (
            <div className="flex flex-wrap items-center gap-1.5 border-b border-border bg-muted/20 px-3 py-2 text-[11px]">
              <span className="font-semibold text-muted-foreground">Style Stack:</span>
              {availableStyles.map((st) => {
                const active = localStackIds.includes(st.id);
                return (
                  <button
                    key={st.id}
                    type="button"
                    onClick={async () => {
                      const next = active
                        ? localStackIds.filter((id) => id !== st.id)
                        : [...localStackIds, st.id];
                      setLocalStackIds(next);
                      await onSaveStyleStack(next);
                    }}
                    className={`rounded-full border px-2 py-0.5 transition ${
                      active
                        ? "border-emerald-500 bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 font-medium"
                        : "border-border bg-background text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    {active ? `${localStackIds.indexOf(st.id) + 1}. ` : "+ "}
                    {st.name}
                  </button>
                );
              })}
            </div>
          )}

          <div
            data-testid="timeline-scroll-container"
            className="space-y-2 overflow-y-auto p-3"
            style={{ height: `${panelHeight}px` }}
          >
            {segments
              .filter(
                (seg) =>
                  !transcriptQuery.trim() ||
                  seg.spoken_text.toLowerCase().includes(transcriptQuery.trim().toLowerCase()) ||
                  seg.asset_type.toLowerCase().includes(transcriptQuery.trim().toLowerCase())
              )
              .map((seg) => {
              const isFocused = activeSegment?.line_index === seg.line_index;
              const badgeInfo = SOURCE_BADGE_MAP[seg.asset_type] ?? {
                label: seg.asset_type,
                variant: "outline" as const,
              };
              const draftText = draftTexts[seg.line_index] ?? seg.spoken_text;
              const isDirty = draftText.trim() !== seg.spoken_text;
              const isAltOpen = altOpenLine === seg.line_index;

              return (
                <div
                  key={seg.id}
                  data-testid={`timeline-segment-row-${seg.line_index}`}
                  onClick={() => handleSelectSegment(seg)}
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDragOverLine(seg.line_index);
                  }}
                  onDragLeave={() => setDragOverLine(null)}
                  onDrop={(e) => {
                    e.preventDefault();
                    setDragOverLine(null);
                    const file = e.dataTransfer?.files?.[0];
                    if (file) {
                      void handleUploadFile(seg, file);
                    }
                  }}
                  className={`space-y-2 rounded-md border p-2.5 text-xs transition-colors ${
                    dragOverLine === seg.line_index
                      ? "border-primary bg-primary/10"
                      : isFocused
                      ? "border-primary/60 bg-primary/5"
                      : "border-border bg-background hover:bg-muted/30"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant="outline" className="font-mono text-[11px]">
                        {formatMsRange(seg.start_ms, seg.end_ms)}
                      </Badge>
                      <Badge variant={badgeInfo.variant}>{badgeInfo.label}</Badge>
                      <span className="font-mono text-[10px] text-muted-foreground">
                        {seg.motion_preset}
                      </span>
                    </div>

                    <div
                      className="flex flex-wrap items-center gap-1.5"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <label className="inline-flex h-7 cursor-pointer items-center gap-1 rounded-md border border-border bg-background px-2 text-xs font-medium hover:bg-muted">
                        <Upload className="h-3.5 w-3.5" />
                        <span>{uploadingLine === seg.line_index ? "Uploading..." : "Upload"}</span>
                        <input
                          type="file"
                          accept="video/*,image/*"
                          aria-label={`Upload custom clip for segment ${seg.line_index + 1}`}
                          className="sr-only"
                          onChange={(e) => {
                            const file = e.target.files?.[0];
                            if (file) {
                              void handleUploadFile(seg, file);
                            }
                          }}
                        />
                      </label>

                      <Button
                        type="button"
                        variant={isAltOpen ? "default" : "outline"}
                        size="sm"
                        className="h-7 gap-1 px-2 text-xs"
                        onClick={() => void handleOpenAlternatives(seg)}
                      >
                        <Search className="h-3.5 w-3.5" />
                        Alternatives
                      </Button>

                      <AssetActions
                        assetKey={seg.asset_storage_key || `segment-${seg.line_index}.mp4`}
                        title={`Segment ${seg.line_index + 1}`}
                        accessToken={accessToken}
                        onNotify={onNotify}
                        compact
                      />
                    </div>
                  </div>

                  {/* Editable Dialogue */}
                  <div
                    className="flex items-center gap-2"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <Input
                      aria-label={`Dialogue for segment ${seg.line_index + 1}`}
                      value={draftText}
                      onFocus={() => setActiveLineIndex(seg.line_index)}
                      onChange={(e) =>
                        setDraftTexts((prev) => ({
                          ...prev,
                          [seg.line_index]: e.target.value,
                        }))
                      }
                      className="h-8 text-xs"
                    />
                    {isDirty && (
                      <Button
                        type="button"
                        size="sm"
                        className="h-8 shrink-0 px-2.5 text-xs"
                        disabled={savingLine === seg.line_index}
                        onClick={() => void handleSaveDialogue(seg)}
                      >
                        <Check className="mr-1 h-3.5 w-3.5" />
                        {savingLine === seg.line_index ? "Saving..." : "Save"}
                      </Button>
                    )}
                  </div>

                  {/* Alternatives Drawer / Popover */}
                  {isAltOpen && (
                    <div
                      data-testid={`alternatives-drawer-${seg.line_index}`}
                      onClick={(e) => e.stopPropagation()}
                      className="space-y-2 rounded-md border border-border bg-muted/40 p-2.5"
                    >
                      <div className="flex items-center justify-between">
                        <span className="flex items-center gap-1.5 font-semibold">
                          <ImageIcon className="h-3.5 w-3.5 text-primary" />
                          Alternative Scenes &amp; Stock Images
                        </span>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          className="h-6 w-6 p-0"
                          aria-label="Close alternatives"
                          onClick={() => setAltOpenLine(null)}
                        >
                          <X className="h-3.5 w-3.5" />
                        </Button>
                      </div>

                      {altLoading ? (
                        <p className="text-[11px] text-muted-foreground">
                          Fetching alternatives from source_media, Unsplash &amp; Openverse...
                        </p>
                      ) : altCandidates.length === 0 ? (
                        <p className="text-[11px] text-muted-foreground">
                          No alternative scenes found for this segment.
                        </p>
                      ) : (
                        <div className="grid gap-2 sm:grid-cols-2">
                          {altCandidates.map((cand) => (
                            <div
                              key={cand.id}
                              className="flex items-center justify-between gap-2 rounded border border-border bg-background p-1.5"
                            >
                              <div className="flex min-w-0 items-center gap-2">
                                <img
                                  src={cand.preview_url}
                                  alt={cand.title}
                                  className="h-10 w-10 shrink-0 rounded object-cover"
                                />
                                <div className="min-w-0">
                                  <p className="truncate font-medium">{cand.title}</p>
                                  <Badge variant="outline" className="text-[10px]">
                                    {cand.source}
                                  </Badge>
                                </div>
                              </div>
                              <Button
                                type="button"
                                size="sm"
                                className="h-7 shrink-0 px-2 text-[11px]"
                                disabled={swappingId === cand.id}
                                onClick={() => void handleSwapAlternative(seg, cand)}
                              >
                                {swappingId === cand.id ? "Swapping..." : "Swap"}
                              </Button>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* Pointer-Event Resize Handle */}
          <div
            role="separator"
            aria-orientation="horizontal"
            aria-label="Resize timeline panel"
            data-testid="timeline-resize-handle"
            onPointerDown={handleResizePointerDown}
            onPointerMove={handleResizePointerMove}
            onPointerUp={handleResizePointerUp}
            className="flex cursor-ns-resize touch-none items-center justify-center border-t border-border bg-muted/40 py-1.5 text-muted-foreground hover:bg-muted"
          >
            <GripHorizontal className="h-4 w-4" />
          </div>
        </div>
      </div>
    </div>
  );
}
