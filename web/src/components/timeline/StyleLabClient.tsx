"use client";

import { useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  Check,
  Edit3,
  ExternalLink,
  Film,
  Layers,
  Palette,
  Plus,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

export type StyleLabTab = "library" | "import" | "extract" | "stack";

export interface StyleSkill {
  id: string;
  workspace_id: string;
  name: string;
  origin_type: string;
  source_url: string | null;
  raw_markdown?: string | null;
  style_spec: {
    slug?: string;
    renderer?: string;
    description?: string;
    motion_preset?: string;
    engine_options?: string[];
    pacing_target_ms?: number;
    palette?: {
      bg?: string;
      accent?: string;
      text?: string;
    };
    typography?: {
      font_family?: string;
      weight?: number | string;
      color?: string;
      stroke?: string;
    };
    raw_spec?: string;
    source_video_url?: string;
    [key: string]: unknown;
  };
}

export interface StyleLabJob {
  id: string;
  creator_handle: string;
  topic_title: string;
  stage: string;
  ordered_style_skill_ids?: string[] | null;
}

interface StyleLabClientProps {
  initialStyles: StyleSkill[];
  initialJobs: StyleLabJob[];
  initialTab?: StyleLabTab;
  accessToken: string;
}

export function StyleLabClient({
  initialStyles,
  initialJobs,
  initialTab = "library",
  accessToken,
}: StyleLabClientProps) {
  const [activeTab, setActiveTab] = useState<StyleLabTab>(initialTab);
  const [styles, setStyles] = useState<StyleSkill[]>(initialStyles);
  const [jobs, setJobs] = useState<StyleLabJob[]>(initialJobs);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Import SKILL.md / CSS / HyperFrames form state
  const [importName, setImportName] = useState("");
  const [importRenderer, setImportRenderer] = useState<"hyperframes" | "remotion">("hyperframes");
  const [importSourceUrl, setImportSourceUrl] = useState("");
  const [importRawSpec, setImportRawSpec] = useState("");
  const [importing, setImporting] = useState(false);

  // View / Edit SKILL.md state
  const [editingStyle, setEditingStyle] = useState<StyleSkill | null>(null);
  const [editName, setEditName] = useState("");
  const [editMarkdown, setEditMarkdown] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);

  const openEditStyle = (style: StyleSkill) => {
    setEditingStyle(style);
    setEditName(style.name);
    setEditMarkdown(style.raw_markdown || style.style_spec?.raw_spec || style.style_spec?.description || "");
    setError(null);
  };

  const handleSaveStyleEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingStyle) return;
    setSavingEdit(true);
    setError(null);
    try {
      const updated = await apiFetch<StyleSkill>(`/api/v1/styles/${editingStyle.id}`, accessToken, {
        method: "PATCH",
        body: JSON.stringify({ name: editName.trim(), raw_markdown: editMarkdown }),
      });
      setStyles((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
      setEditingStyle(null);
      setStatusMessage(`Updated "${updated.name}" SKILL.md specification.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update style skill");
    } finally {
      setSavingEdit(false);
    }
  };

  const handleDeleteStyle = async (id: string) => {
    setError(null);
    try {
      await apiFetch<void>(`/api/v1/styles/${id}`, accessToken, { method: "DELETE" });
      setStyles((prev) => prev.filter((s) => s.id !== id));
      if (editingStyle?.id === id) setEditingStyle(null);
      setStatusMessage("Style skill deleted.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete style skill");
    }
  };

  // Extract from Video URL form state
  const [extractVideoUrl, setExtractVideoUrl] = useState("");
  const [extractName, setExtractName] = useState("");
  const [extracting, setExtracting] = useState(false);

  // Multi-Style Stacker state
  const [selectedJobId, setSelectedJobId] = useState<string>(initialJobs[0]?.id ?? "");
  const [stackIds, setStackIds] = useState<string[]>(
    initialJobs[0]?.ordered_style_skill_ids ?? []
  );
  const [savingStack, setSavingStack] = useState(false);

  const handleSelectJob = (jobId: string) => {
    setSelectedJobId(jobId);
    const job = jobs.find((j) => j.id === jobId);
    setStackIds(job?.ordered_style_skill_ids ?? []);
    setStatusMessage(null);
    setError(null);
  };

  const handleImportSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!importName.trim() || !importRawSpec.trim()) return;
    setImporting(true);
    setError(null);
    setStatusMessage(null);
    try {
      const created = await apiFetch<StyleSkill>("/api/v1/styles/import", accessToken, {
        method: "POST",
        body: JSON.stringify({
          name: importName.trim(),
          raw_spec: importRawSpec.trim(),
          source_url: importSourceUrl.trim() || null,
          renderer: importRenderer,
        }),
      });
      setStyles((prev) => [...prev, created]);
      setImportName("");
      setImportSourceUrl("");
      setImportRawSpec("");
      setStatusMessage(`Imported style "${created.name}" into library.`);
      setActiveTab("library");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to import style skill");
    } finally {
      setImporting(false);
    }
  };

  const handleExtractSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!extractVideoUrl.trim()) return;
    setExtracting(true);
    setError(null);
    setStatusMessage(null);
    try {
      const created = await apiFetch<StyleSkill>("/api/v1/styles/extract-from-video", accessToken, {
        method: "POST",
        body: JSON.stringify({
          video_url: extractVideoUrl.trim(),
          name: extractName.trim() || null,
        }),
      });
      setStyles((prev) => [...prev, created]);
      setExtractVideoUrl("");
      setExtractName("");
      setStatusMessage(`Extracted style "${created.name}" from reference video.`);
      setActiveTab("library");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to extract style from video");
    } finally {
      setExtracting(false);
    }
  };

  const addStyleToStack = (styleId: string) => {
    setStackIds((prev) => (prev.includes(styleId) ? prev : [...prev, styleId]));
  };

  const removeStyleFromStack = (index: number) => {
    setStackIds((prev) => prev.filter((_, idx) => idx !== index));
  };

  const moveStackItem = (index: number, direction: -1 | 1) => {
    const target = index + direction;
    if (target < 0 || target >= stackIds.length) return;
    setStackIds((prev) => {
      const next = [...prev];
      const [item] = next.splice(index, 1);
      next.splice(target, 0, item);
      return next;
    });
  };

  const handleSaveStack = async () => {
    if (!selectedJobId) return;
    setSavingStack(true);
    setError(null);
    setStatusMessage(null);
    try {
      const res = await apiFetch<{ job_id: string; ordered_style_skill_ids: string[] }>(
        `/api/v1/styles/jobs/${selectedJobId}/stack`,
        accessToken,
        {
          method: "PATCH",
          body: JSON.stringify({ ordered_style_skill_ids: stackIds }),
        }
      );
      setJobs((prev) =>
        prev.map((j) =>
          j.id === selectedJobId
            ? { ...j, ordered_style_skill_ids: res.ordered_style_skill_ids }
            : j
        )
      );
      setStatusMessage(`Saved ${res.ordered_style_skill_ids.length}-style stack to job.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save style stack");
    } finally {
      setSavingStack(false);
    }
  };

  const tabs: Array<{ key: StyleLabTab; label: string; icon: React.ComponentType<{ className?: string }> }> = [
    { key: "library", label: "Style Library", icon: Palette },
    { key: "import", label: "Import SKILL.md", icon: Upload },
    { key: "extract", label: "Extract from Video", icon: Film },
    { key: "stack", label: "Multi-Style Stacker", icon: Layers },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Design Style Learning Lab</h1>
          <p className="text-sm text-muted-foreground">
            Manage claude-animate-skills presets, import custom SKILL.md/CSS specs, extract styles from videos, and stack ordered styles per job.
          </p>
        </div>
        <Badge variant="outline" className="font-mono text-xs">
          {styles.length} Styles Available
        </Badge>
      </div>

      {/* Tab Bar */}
      <div role="tablist" aria-label="Design Style Lab Tabs" className="flex flex-wrap gap-2 border-b border-border pb-3">
        {tabs.map((t) => {
          const Icon = t.icon;
          const isActive = activeTab === t.key;
          return (
            <Button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={isActive}
              variant={isActive ? "default" : "outline"}
              size="sm"
              onClick={() => {
                setActiveTab(t.key);
                setError(null);
              }}
              className="gap-1.5"
            >
              <Icon className="h-4 w-4" />
              {t.label}
            </Button>
          );
        })}
      </div>

      {statusMessage && (
        <div className="flex items-center gap-2 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-700 dark:text-emerald-300">
          <Check className="h-4 w-4 shrink-0" />
          <span>{statusMessage}</span>
        </div>
      )}

      {error && (
        <div className="rounded-md border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-600 dark:text-rose-300">
          {error}
        </div>
      )}

      {/* Tab 1: Style Library */}
      {activeTab === "library" && (
        <div className="space-y-4">
          {editingStyle && (
            <Card className="border-primary/50">
              <CardHeader className="pb-2">
                <CardTitle className="text-base">View &amp; Edit SKILL.md — {editingStyle.name}</CardTitle>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleSaveStyleEdit} className="space-y-3">
                  <div className="space-y-1">
                    <Label htmlFor="edit-style-name">Skill Name</Label>
                    <Input
                      id="edit-style-name"
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      required
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="edit-style-md">SKILL.md / Mechanism Specification</Label>
                    <Textarea
                      id="edit-style-md"
                      rows={8}
                      className="font-mono text-xs"
                      value={editMarkdown}
                      onChange={(e) => setEditMarkdown(e.target.value)}
                    />
                  </div>
                  <div className="flex justify-end gap-2">
                    <Button type="button" variant="ghost" size="sm" onClick={() => setEditingStyle(null)}>
                      Cancel
                    </Button>
                    <Button type="submit" size="sm" disabled={savingEdit}>
                      {savingEdit ? "Saving..." : "Save SKILL.md"}
                    </Button>
                  </div>
                </form>
              </CardContent>
            </Card>
          )}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" data-testid="style-library-grid">
          {styles.map((style) => {
            const palette = style.style_spec?.palette || {};
            const typo = style.style_spec?.typography || {};
            const bg = palette.bg || "#09090B";
            const accent = palette.accent || "#38BDF8";
            const text = palette.text || typo.color || "#FFFFFF";
            const fontFamily = typo.font_family || "Inter, sans-serif";

            return (
              <Card key={style.id} className="flex flex-col justify-between overflow-hidden">
                <CardHeader className="pb-2">
                  <div className="flex items-start justify-between gap-2">
                    <CardTitle className="text-base">{style.name}</CardTitle>
                    <div className="flex flex-wrap gap-1">
                      <Badge variant={style.origin_type === "builtin" ? "info" : "secondary"} className="text-[10px]">
                        {style.origin_type}
                      </Badge>
                      {style.style_spec?.renderer && (
                        <Badge variant="outline" className="text-[10px]">
                          {style.style_spec.renderer}
                        </Badge>
                      )}
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="space-y-3 text-xs">
                  {style.style_spec?.description && (
                    <p className="text-muted-foreground">{style.style_spec.description}</p>
                  )}

                  {/* Typography & Palette Preview Box */}
                  <div
                    className="rounded-md border border-border p-3"
                    style={{ backgroundColor: bg, color: text, fontFamily }}
                  >
                    <p className="text-[10px] uppercase tracking-wider opacity-75" style={{ color: accent }}>
                      {style.style_spec?.motion_preset || "custom_motion"}
                    </p>
                    <p
                      className="mt-1 text-sm"
                      style={{ fontWeight: (typo.weight as number | string) || 700 }}
                    >
                      Aa Bb Cc — Kinetic Preview
                    </p>
                  </div>

                  {/* Color Swatches */}
                  <div className="flex flex-wrap items-center gap-3 text-[11px] text-muted-foreground">
                    <span className="inline-flex items-center gap-1">
                      <span
                        className="inline-block h-3 w-3 rounded-full border border-border"
                        style={{ backgroundColor: bg }}
                      />
                      BG {bg}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span
                        className="inline-block h-3 w-3 rounded-full border border-border"
                        style={{ backgroundColor: accent }}
                      />
                      Accent {accent}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span
                        className="inline-block h-3 w-3 rounded-full border border-border"
                        style={{ backgroundColor: text }}
                      />
                      Text {text}
                    </span>
                  </div>

                  <div className="flex items-center justify-between pt-1 text-[11px] text-muted-foreground">
                    <span className="truncate font-mono">{fontFamily}</span>
                    {style.source_url && (
                      <a
                        href={style.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-primary hover:underline"
                      >
                        Source <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                  </div>

                  {style.raw_markdown && (
                    <pre className="max-h-24 overflow-hidden rounded border border-border/60 bg-muted/40 p-2 font-mono text-[10px] text-muted-foreground whitespace-pre-wrap">
                      {style.raw_markdown.slice(0, 180)}...
                    </pre>
                  )}

                  <div className="flex items-center justify-between pt-1">
                    <Button type="button" variant="outline" size="sm" className="h-7 gap-1 text-xs" onClick={() => openEditStyle(style)}>
                      <Edit3 className="h-3 w-3" />
                      Edit SKILL.md
                    </Button>
                    <Button type="button" variant="ghost" size="sm" className="h-7 text-rose-500" onClick={() => handleDeleteStyle(style.id)}>
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
        </div>
      )}

      {/* Tab 2: Import SKILL.md / CSS / HyperFrames */}
      {activeTab === "import" && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Import SKILL.md / CSS / HyperFrames Spec</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleImportSubmit} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="import-style-name">Style Name</Label>
                  <Input
                    id="import-style-name"
                    placeholder="e.g. neon-cyber-explainer"
                    value={importName}
                    onChange={(e) => setImportName(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="import-renderer">Target Renderer</Label>
                  <select
                    id="import-renderer"
                    value={importRenderer}
                    onChange={(e) => setImportRenderer(e.target.value as "hyperframes" | "remotion")}
                    className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                  >
                    <option value="hyperframes">HyperFrames (HTML/CSS)</option>
                    <option value="remotion">Remotion (React)</option>
                  </select>
                </div>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="import-source-url">Source URL (optional)</Label>
                <Input
                  id="import-source-url"
                  placeholder="https://github.com/..."
                  value={importSourceUrl}
                  onChange={(e) => setImportSourceUrl(e.target.value)}
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="import-raw-spec">SKILL.md / CSS / HyperFrames Spec</Label>
                <Textarea
                  id="import-raw-spec"
                  rows={8}
                  placeholder={"# Style Spec\nbackground: #0B0D14;\naccent: #F59E0B;\nfont-family: Inter, sans-serif;"}
                  value={importRawSpec}
                  onChange={(e) => setImportRawSpec(e.target.value)}
                  required
                />
              </div>

              <Button type="submit" disabled={importing}>
                <Upload className="mr-2 h-4 w-4" />
                {importing ? "Importing..." : "Import Style Skill"}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Tab 3: Extract from Reference Video URL */}
      {activeTab === "extract" && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Extract Style from Reference Video URL</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleExtractSubmit} className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="extract-video-url">Reference Video URL</Label>
                <Input
                  id="extract-video-url"
                  placeholder="https://www.youtube.com/watch?v=..."
                  value={extractVideoUrl}
                  onChange={(e) => setExtractVideoUrl(e.target.value)}
                  required
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="extract-style-name">Custom Style Name (optional)</Label>
                <Input
                  id="extract-style-name"
                  placeholder="e.g. Ali Abdaal Clean Cuts"
                  value={extractName}
                  onChange={(e) => setExtractName(e.target.value)}
                />
              </div>

              <Button type="submit" disabled={extracting}>
                <Sparkles className="mr-2 h-4 w-4" />
                {extracting ? "Extracting Style..." : "Extract Style Profile"}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Tab 4: Ordered Multi-Style Stacker */}
      {activeTab === "stack" && (
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-5">
            <CardHeader>
              <CardTitle className="text-base">1. Select Job & Add Styles</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="stack-job-select">Production Job</Label>
                <select
                  id="stack-job-select"
                  value={selectedJobId}
                  onChange={(e) => handleSelectJob(e.target.value)}
                  className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                >
                  {jobs.length === 0 ? (
                    <option value="">No jobs available</option>
                  ) : (
                    jobs.map((job) => (
                      <option key={job.id} value={job.id}>
                        {job.topic_title} ({job.creator_handle})
                      </option>
                    ))
                  )}
                </select>
              </div>

              <div className="space-y-2">
                <p className="text-xs font-medium text-muted-foreground">Available Styles</p>
                <div className="space-y-1.5">
                  {styles.map((style) => {
                    const alreadyInStack = stackIds.includes(style.id);
                    return (
                      <div
                        key={style.id}
                        className="flex items-center justify-between rounded-md border border-border px-2.5 py-1.5 text-xs"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-medium">{style.name}</p>
                          <p className="truncate text-[11px] text-muted-foreground">
                            {style.style_spec?.motion_preset || "custom"}
                          </p>
                        </div>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={alreadyInStack || !selectedJobId}
                          onClick={() => addStyleToStack(style.id)}
                          aria-label={`Add ${style.name} to stack`}
                          className="h-7 px-2 text-xs"
                        >
                          <Plus className="mr-1 h-3 w-3" />
                          {alreadyInStack ? "Added" : "Add"}
                        </Button>
                      </div>
                    );
                  })}
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="lg:col-span-7">
            <CardHeader className="flex flex-row items-center justify-between gap-2">
              <CardTitle className="text-base">2. Ordered Multi-Style Stack</CardTitle>
              <Button
                type="button"
                size="sm"
                disabled={!selectedJobId || savingStack}
                onClick={handleSaveStack}
              >
                {savingStack ? "Saving..." : "Save Style Stack"}
              </Button>
            </CardHeader>
            <CardContent className="space-y-2">
              {stackIds.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  No styles in stack yet. Add styles from the left panel to define the ordered fallback/blend sequence.
                </p>
              ) : (
                stackIds.map((sid, idx) => {
                  const style = styles.find((s) => s.id === sid);
                  return (
                    <div
                      key={sid}
                      className="flex items-center justify-between gap-2 rounded-md border border-border bg-muted/30 px-3 py-2 text-xs"
                    >
                      <div className="flex items-center gap-2.5">
                        <Badge variant="outline" className="font-mono text-[10px]">
                          #{idx + 1}
                        </Badge>
                        <div>
                          <p className="font-medium">{style?.name || sid}</p>
                          <p className="text-[11px] text-muted-foreground">
                            {style?.style_spec?.renderer || "hyperframes"} ·{" "}
                            {style?.style_spec?.motion_preset || "custom"}
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-1">
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          disabled={idx === 0}
                          onClick={() => moveStackItem(idx, -1)}
                          aria-label={`Move ${style?.name || sid} up`}
                          className="h-7 w-7 p-0"
                        >
                          <ArrowUp className="h-3.5 w-3.5" />
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          disabled={idx === stackIds.length - 1}
                          onClick={() => moveStackItem(idx, 1)}
                          aria-label={`Move ${style?.name || sid} down`}
                          className="h-7 w-7 p-0"
                        >
                          <ArrowDown className="h-3.5 w-3.5" />
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() => removeStyleFromStack(idx)}
                          aria-label={`Remove ${style?.name || sid} from stack`}
                          className="h-7 w-7 p-0 text-rose-500 hover:text-rose-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    </div>
                  );
                })
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
