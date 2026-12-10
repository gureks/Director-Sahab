"use client";

import { useState } from "react";
import { Plus, Trash2, Edit3, AlertTriangle, Upload, Sparkles } from "lucide-react";
import { apiFetch, getApiBaseUrl } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

export interface PersonaProfile {
  role?: string;
  positioning?: string;
  mission?: string;
  target_audience?: string;
  content_role?: string;
  voice_attributes?: string[];
  tone_across_situations?: string;
  pacing_cadence?: string;
  visual_styling?: string;
  catchphrases?: string[];
  frequent_vocabulary?: string[];
  taboo_words?: string[];
  hook_formula?: string;
  engagement_question?: string;
}

export interface CreatorRecord {
  id: string;
  handle: string;
  display_name: string;
  avatar_url?: string | null;
  brand_voice_prompt: string;
  persona_profile?: PersonaProfile;
  phonetic_dictionary: Record<string, string>;
  default_speech_rate: string;
  voicestudio_voice_id: string;
  heygen_look_pool: string[];
  platform_cta_configs: Record<string, unknown>;
}

interface CreatorStudioClientProps {
  initialCreators: CreatorRecord[];
  accessToken: string;
  openNewByDefault?: boolean;
}

interface FormState {
  id: string | null;
  handle: string;
  display_name: string;
  avatar_url: string;
  brand_voice_prompt: string;
  voicestudio_voice_id: string;
  speech_rate: number;
  looksText: string;
  phoneticPairs: Array<{ key: string; value: string }>;
  role: string;
  positioning: string;
  mission: string;
  target_audience: string;
  voice_attributes_text: string;
  tone_across_situations: string;
  pacing_cadence: string;
  visual_styling: string;
  catchphrases_text: string;
  frequent_vocabulary_text: string;
  taboo_words_text: string;
  hook_formula: string;
  engagement_question: string;
}

const emptyForm = (): FormState => ({
  id: null,
  handle: "@",
  display_name: "",
  avatar_url: "",
  brand_voice_prompt: "",
  voicestudio_voice_id: "",
  speech_rate: 1.15,
  looksText: "",
  phoneticPairs: [{ key: "NVIDIA", value: "en·vi·dee·aa" }],
  role: "",
  positioning: "",
  mission: "",
  target_audience: "",
  voice_attributes_text: "",
  tone_across_situations: "",
  pacing_cadence: "",
  visual_styling: "",
  catchphrases_text: "",
  frequent_vocabulary_text: "",
  taboo_words_text: "",
  hook_formula: "",
  engagement_question: "",
});

export function CreatorStudioClient({
  initialCreators,
  accessToken,
  openNewByDefault = false,
}: CreatorStudioClientProps) {
  const [creators, setCreators] = useState<CreatorRecord[]>(initialCreators);
  const [form, setForm] = useState<FormState | null>(() => (openNewByDefault ? emptyForm() : null));
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [extractingMd, setExtractingMd] = useState(false);
  const [mdInput, setMdInput] = useState("");

  const applyParsedPersona = (parsed: {
    persona_profile: PersonaProfile;
    suggested_brand_voice_prompt: string;
  }) => {
    if (!form) return;
    const p = parsed.persona_profile || {};
    setForm({
      ...form,
      brand_voice_prompt: form.brand_voice_prompt || parsed.suggested_brand_voice_prompt || "",
      role: p.role || form.role,
      positioning: p.positioning || form.positioning,
      mission: p.mission || form.mission,
      target_audience: p.target_audience || form.target_audience,
      voice_attributes_text: (p.voice_attributes || []).join("\n") || form.voice_attributes_text,
      tone_across_situations: p.tone_across_situations || form.tone_across_situations,
      pacing_cadence: p.pacing_cadence || form.pacing_cadence,
      visual_styling: p.visual_styling || form.visual_styling,
      catchphrases_text: (p.catchphrases || []).join("\n") || form.catchphrases_text,
      frequent_vocabulary_text: (p.frequent_vocabulary || []).join(", ") || form.frequent_vocabulary_text,
      taboo_words_text: (p.taboo_words || []).join(", ") || form.taboo_words_text,
      hook_formula: p.hook_formula || form.hook_formula,
      engagement_question: p.engagement_question || form.engagement_question,
    });
  };

  const handleExtractMarkdownText = async () => {
    if (!mdInput.trim()) return;
    setExtractingMd(true);
    setError(null);
    try {
      const res = await apiFetch<{ persona_profile: PersonaProfile; suggested_brand_voice_prompt: string }>(
        "/api/v1/creators/parse-persona-md",
        accessToken,
        { method: "POST", body: JSON.stringify({ markdown: mdInput }) }
      );
      applyParsedPersona(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to extract persona markdown");
    } finally {
      setExtractingMd(false);
    }
  };

  const handleUploadMarkdownFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setExtractingMd(true);
    setError(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await fetch(`${getApiBaseUrl()}/api/v1/creators/parse-persona-file`, {
        method: "POST",
        headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
        body: formData,
      });
      if (!res.ok) throw new Error(`Upload failed (${res.status})`);
      const data = (await res.json()) as {
        persona_profile: PersonaProfile;
        suggested_brand_voice_prompt: string;
      };
      applyParsedPersona(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to upload persona file");
    } finally {
      setExtractingMd(false);
      e.target.value = "";
    }
  };

  const openEdit = (c: CreatorRecord) => {
    const pairs = Object.entries(c.phonetic_dictionary || {}).map(([key, value]) => ({ key, value }));
    const p = c.persona_profile || {};
    setForm({
      id: c.id,
      handle: c.handle,
      display_name: c.display_name,
      avatar_url: c.avatar_url || "",
      brand_voice_prompt: c.brand_voice_prompt,
      voicestudio_voice_id: c.voicestudio_voice_id,
      speech_rate: Number(c.default_speech_rate) || 1.15,
      looksText: (c.heygen_look_pool || []).join("\n"),
      phoneticPairs: pairs.length > 0 ? pairs : [{ key: "", value: "" }],
      role: p.role || "",
      positioning: p.positioning || "",
      mission: p.mission || "",
      target_audience: p.target_audience || "",
      voice_attributes_text: (p.voice_attributes || []).join("\n"),
      tone_across_situations: p.tone_across_situations || "",
      pacing_cadence: p.pacing_cadence || "",
      visual_styling: p.visual_styling || "",
      catchphrases_text: (p.catchphrases || []).join("\n"),
      frequent_vocabulary_text: (p.frequent_vocabulary || []).join(", "),
      taboo_words_text: (p.taboo_words || []).join(", "),
      hook_formula: p.hook_formula || "",
      engagement_question: p.engagement_question || "",
    });
    setError(null);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form) return;
    setError(null);

    const looks = form.looksText
      .split(/\r?\n|,/)
      .map((s) => s.trim())
      .filter(Boolean);

    if (looks.length < 1) {
      setError("Please provide at least 1 HeyGen avatar look ID (4 recommended).");
      return;
    }

    const phoneticDict: Record<string, string> = {};
    for (const pair of form.phoneticPairs) {
      if (pair.key.trim() && pair.value.trim()) {
        phoneticDict[pair.key.trim()] = pair.value.trim();
      }
    }

    const splitLines = (raw: string) =>
      raw
        .split(/\r?\n/)
        .map((s) => s.trim())
        .filter(Boolean);
    const splitCsv = (raw: string) =>
      raw
        .split(/,|\r?\n/)
        .map((s) => s.trim())
        .filter(Boolean);

    const payload = {
      handle: form.handle.trim(),
      display_name: form.display_name.trim(),
      avatar_url: form.avatar_url.trim() || null,
      brand_voice_prompt: form.brand_voice_prompt.trim(),
      voicestudio_voice_id: form.voicestudio_voice_id.trim(),
      default_speech_rate: form.speech_rate.toFixed(2),
      heygen_look_pool: looks,
      phonetic_dictionary: phoneticDict,
      persona_profile: {
        role: form.role.trim(),
        positioning: form.positioning.trim(),
        mission: form.mission.trim(),
        target_audience: form.target_audience.trim(),
        voice_attributes: splitLines(form.voice_attributes_text),
        tone_across_situations: form.tone_across_situations.trim(),
        pacing_cadence: form.pacing_cadence.trim(),
        visual_styling: form.visual_styling.trim(),
        catchphrases: splitLines(form.catchphrases_text),
        frequent_vocabulary: splitCsv(form.frequent_vocabulary_text),
        taboo_words: splitCsv(form.taboo_words_text),
        hook_formula: form.hook_formula.trim(),
        engagement_question: form.engagement_question.trim(),
      },
    };

    setSaving(true);
    try {
      if (form.id) {
        const updated = await apiFetch<CreatorRecord>(
          `/api/v1/creators/${form.id}`,
          accessToken,
          { method: "PATCH", body: JSON.stringify(payload) }
        );
        setCreators((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
      } else {
        const created = await apiFetch<CreatorRecord>("/api/v1/creators", accessToken, {
          method: "POST",
          body: JSON.stringify(payload),
        });
        setCreators((prev) => [...prev, created]);
      }
      setForm(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save creator");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await apiFetch<void>(`/api/v1/creators/${id}`, accessToken, { method: "DELETE" });
      setCreators((prev) => prev.filter((c) => c.id !== id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete creator");
    }
  };

  const handleSliderPointer = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.buttons !== 1 && e.type === "pointermove") return;
    if (!form) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
    const rate = Number((0.8 + ratio * 0.7).toFixed(2));
    setForm({ ...form, speech_rate: rate });
  };

  const handleUploadAvatar = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !form?.id) return;
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch(`${getApiBaseUrl()}/api/v1/creators/${form.id}/avatar`, {
        method: "POST",
        headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
        body: fd,
      });
      if (!res.ok) throw new Error(`Avatar upload failed (${res.status})`);
      const updated = (await res.json()) as CreatorRecord;
      setForm({ ...form, avatar_url: updated.avatar_url || "" });
      setCreators((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to upload avatar");
    } finally {
      e.target.value = "";
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Persona &amp; Avatar Studio</h1>
          <p className="text-sm text-muted-foreground">
            Manage persona identities, avatars, VoiceStudio IDs, and HeyGen look pools.
          </p>
        </div>
        <Button
          onClick={() => {
            setForm(emptyForm());
            setError(null);
          }}
        >
          <Plus className="mr-2 h-4 w-4" />
          New Persona
        </Button>
      </div>

      {form && (
        <Card className="border-primary/50">
          <CardHeader>
            <CardTitle>{form.id ? `Edit ${form.handle}` : "Create Persona"}</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSave} className="space-y-4">
              {form.id && (
                <div className="flex flex-wrap items-center gap-4 rounded-lg border border-border bg-muted/30 p-3">
                  {form.avatar_url ? (
                    <img
                      src={form.avatar_url}
                      alt={form.display_name}
                      className="h-14 w-14 rounded-full object-cover border border-border"
                    />
                  ) : (
                    <div className="flex h-14 w-14 items-center justify-center rounded-full bg-primary/10 text-lg font-bold text-primary">
                      {(form.display_name || "P").slice(0, 1).toUpperCase()}
                    </div>
                  )}
                  <div className="space-y-1">
                    <Label className="text-xs font-semibold">Persona Avatar Image</Label>
                    <div>
                      <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-border bg-background px-3 py-1.5 text-xs font-medium hover:bg-accent">
                        <Upload className="h-3.5 w-3.5" />
                        <span>Upload Avatar</span>
                        <input
                          type="file"
                          accept="image/*"
                          className="hidden"
                          onChange={handleUploadAvatar}
                        />
                      </label>
                    </div>
                  </div>
                </div>
              )}
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="handle">Handle</Label>
                  <Input
                    id="handle"
                    value={form.handle}
                    onChange={(e) => setForm({ ...form, handle: e.target.value })}
                    placeholder="@gurek.work"
                    required
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="display_name">Display Name</Label>
                  <Input
                    id="display_name"
                    value={form.display_name}
                    onChange={(e) => setForm({ ...form, display_name: e.target.value })}
                    placeholder="Gurek"
                    required
                  />
                </div>
              </div>

              <div className="space-y-2">
                <Label htmlFor="brand_voice_prompt">Brand Voice & Editorial Tone Prompt</Label>
                <Textarea
                  id="brand_voice_prompt"
                  value={form.brand_voice_prompt}
                  onChange={(e) => setForm({ ...form, brand_voice_prompt: e.target.value })}
                  required
                />
              </div>

              <div className="space-y-3 rounded-lg border border-border bg-secondary/20 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <Label className="text-sm font-semibold">Persona Guideline Extractor</Label>
                    <p className="text-xs text-muted-foreground">
                      Upload a <code>.md</code> persona file or paste guidelines to auto-fill tone, lexicon, and taboo rules.
                    </p>
                  </div>
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-border bg-background px-3 py-1.5 text-xs font-medium hover:bg-accent">
                    <Upload className="h-3.5 w-3.5" />
                    <span>{extractingMd ? "Parsing..." : "Upload .md"}</span>
                    <input
                      type="file"
                      accept=".md,.txt,text/markdown,text/plain"
                      className="hidden"
                      onChange={handleUploadMarkdownFile}
                      disabled={extractingMd}
                    />
                  </label>
                </div>
                <div className="flex gap-2">
                  <Textarea
                    rows={2}
                    placeholder="Or paste persona Markdown here and click Extract..."
                    value={mdInput}
                    onChange={(e) => setMdInput(e.target.value)}
                  />
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={extractingMd || !mdInput.trim()}
                    onClick={handleExtractMarkdownText}
                  >
                    <Sparkles className="mr-1 h-3.5 w-3.5" />
                    Extract
                  </Button>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <Label htmlFor="persona_role">Role</Label>
                    <Input
                      id="persona_role"
                      value={form.role}
                      onChange={(e) => setForm({ ...form, role: e.target.value })}
                      placeholder="The Pragmatic Realist / Chief Architect"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="persona_positioning">Positioning</Label>
                    <Input
                      id="persona_positioning"
                      value={form.positioning}
                      onChange={(e) => setForm({ ...form, positioning: e.target.value })}
                      placeholder="High authority, zero-hype, unit economics..."
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="persona_pacing">Pacing & Cadence</Label>
                    <Input
                      id="persona_pacing"
                      value={form.pacing_cadence}
                      onChange={(e) => setForm({ ...form, pacing_cadence: e.target.value })}
                      placeholder="Short declarative sentences, steady cadence"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="persona_visual">Visual Styling (optional)</Label>
                    <Input
                      id="persona_visual"
                      value={form.visual_styling}
                      onChange={(e) => setForm({ ...form, visual_styling: e.target.value })}
                      placeholder="Terminal screens, dark-mode diagrams"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="persona_catchphrases">Catchphrases (one per line)</Label>
                    <Textarea
                      id="persona_catchphrases"
                      rows={2}
                      value={form.catchphrases_text}
                      onChange={(e) => setForm({ ...form, catchphrases_text: e.target.value })}
                      placeholder="Strip away the demo...&#10;Here's the unit cost."
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="persona_taboo">Taboo Words (comma-separated, strictly banned)</Label>
                    <Textarea
                      id="persona_taboo"
                      rows={2}
                      value={form.taboo_words_text}
                      onChange={(e) => setForm({ ...form, taboo_words_text: e.target.value })}
                      placeholder="Game-changer, Insane, Revolutionary, Magic"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="persona_vocab">Frequent Vocabulary (optional, comma-separated)</Label>
                    <Input
                      id="persona_vocab"
                      value={form.frequent_vocabulary_text}
                      onChange={(e) => setForm({ ...form, frequent_vocabulary_text: e.target.value })}
                      placeholder="Latency, overhead, deterministic, throughput"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="persona_hook_formula">Hook Formula (optional)</Label>
                    <Input
                      id="persona_hook_formula"
                      value={form.hook_formula}
                      onChange={(e) => setForm({ ...form, hook_formula: e.target.value })}
                    />
                  </div>
                  <div className="space-y-1 sm:col-span-2">
                    <Label htmlFor="persona_voice_attrs">Voice Attributes (optional, one per line)</Label>
                    <Textarea
                      id="persona_voice_attrs"
                      rows={2}
                      value={form.voice_attributes_text}
                      onChange={(e) => setForm({ ...form, voice_attributes_text: e.target.value })}
                    />
                  </div>
                  <div className="space-y-1 sm:col-span-2">
                    <Label htmlFor="persona_tone_situations">Tone Across Situations (optional)</Label>
                    <Input
                      id="persona_tone_situations"
                      value={form.tone_across_situations}
                      onChange={(e) => setForm({ ...form, tone_across_situations: e.target.value })}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="persona_mission">Mission (optional)</Label>
                    <Input
                      id="persona_mission"
                      value={form.mission}
                      onChange={(e) => setForm({ ...form, mission: e.target.value })}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="persona_audience">Target Audience (optional)</Label>
                    <Input
                      id="persona_audience"
                      value={form.target_audience}
                      onChange={(e) => setForm({ ...form, target_audience: e.target.value })}
                    />
                  </div>
                  <div className="space-y-1 sm:col-span-2">
                    <Label htmlFor="persona_engagement">Engagement Question (optional)</Label>
                    <Input
                      id="persona_engagement"
                      value={form.engagement_question}
                      onChange={(e) => setForm({ ...form, engagement_question: e.target.value })}
                    />
                  </div>
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="voicestudio_voice_id">VoiceStudio Voice ID</Label>
                  <Input
                    id="voicestudio_voice_id"
                    value={form.voicestudio_voice_id}
                    onChange={(e) => setForm({ ...form, voicestudio_voice_id: e.target.value })}
                    required
                  />
                </div>

                <div className="space-y-2">
                  <Label>Default Speech Rate: {form.speech_rate.toFixed(2)}x</Label>
                  <div
                    role="slider"
                    aria-label="Default speech rate"
                    aria-valuemin={0.8}
                    aria-valuemax={1.5}
                    aria-valuenow={form.speech_rate}
                    tabIndex={0}
                    onPointerDown={handleSliderPointer}
                    onPointerMove={handleSliderPointer}
                    className="relative mt-2 flex h-8 cursor-pointer touch-none items-center rounded-md border border-border bg-secondary px-2"
                  >
                    <div
                      className="h-2 rounded-full bg-primary"
                      style={{ width: `${((form.speech_rate - 0.8) / 0.7) * 100}%` }}
                    />
                  </div>
                </div>
              </div>

              <div className="space-y-2">
                <Label htmlFor="heygen_looks">HeyGen Look Pool (one avatar_id per line, 1..N required)</Label>
                <Textarea
                  id="heygen_looks"
                  value={form.looksText}
                  onChange={(e) => setForm({ ...form, looksText: e.target.value })}
                  placeholder="avatar_look_1&#10;avatar_look_2&#10;avatar_look_3&#10;avatar_look_4"
                  required
                />
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <Label>Phonetic Pronunciation Dictionary</Label>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() =>
                      setForm({ ...form, phoneticPairs: [...form.phoneticPairs, { key: "", value: "" }] })
                    }
                  >
                    Add Rule
                  </Button>
                </div>
                <div className="space-y-2">
                  {form.phoneticPairs.map((pair, idx) => (
                    <div key={idx} className="flex gap-2">
                      <Input
                        placeholder="Token (e.g. NVIDIA)"
                        value={pair.key}
                        onChange={(e) => {
                          const next = [...form.phoneticPairs];
                          next[idx] = { ...next[idx], key: e.target.value };
                          setForm({ ...form, phoneticPairs: next });
                        }}
                      />
                      <Input
                        placeholder="Phonetic (e.g. en·vi·dee·aa)"
                        value={pair.value}
                        onChange={(e) => {
                          const next = [...form.phoneticPairs];
                          next[idx] = { ...next[idx], value: e.target.value };
                          setForm({ ...form, phoneticPairs: next });
                        }}
                      />
                    </div>
                  ))}
                </div>
              </div>

              {error && <p className="text-sm text-red-400">{error}</p>}

              <div className="flex justify-end gap-2">
                <Button type="button" variant="ghost" onClick={() => setForm(null)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={saving}>
                  {saving ? "Saving..." : "Save Persona"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        {creators.map((creator) => {
          const lookCount = creator.heygen_look_pool?.length || 0;
          return (
            <Card key={creator.id}>
              <CardHeader className="flex flex-row items-start justify-between gap-2">
                <div className="flex items-center gap-3">
                  {creator.avatar_url ? (
                    <img
                      src={creator.avatar_url}
                      alt={creator.display_name}
                      className="h-10 w-10 rounded-full object-cover border border-border shrink-0"
                    />
                  ) : (
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-primary/10 text-sm font-bold text-primary">
                      {creator.display_name.slice(0, 1).toUpperCase()}
                    </div>
                  )}
                  <div>
                    <CardTitle className="flex items-center gap-2">
                      <span>{creator.display_name}</span>
                      <Badge variant="secondary">{creator.handle}</Badge>
                    </CardTitle>
                    <p className="mt-1 text-xs text-muted-foreground">
                      Rate: {creator.default_speech_rate}x · Voice ID: {creator.voicestudio_voice_id}
                    </p>
                  </div>
                </div>
                <div className="flex gap-1">
                  <Button variant="ghost" size="sm" onClick={() => openEdit(creator)} title="Edit">
                    <Edit3 className="h-4 w-4" />
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => handleDelete(creator.id)}
                    title="Delete"
                  >
                    <Trash2 className="h-4 w-4 text-red-400" />
                  </Button>
                </div>
              </CardHeader>
              <CardContent className="space-y-3">
                <p className="text-sm text-muted-foreground">{creator.brand_voice_prompt}</p>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="outline">
                    {lookCount} HeyGen {lookCount === 1 ? "look" : "looks"}
                  </Badge>
                  {lookCount < 4 && (
                    <Badge variant="warning" className="gap-1">
                      <AlertTriangle className="h-3 w-3" />4 looks recommended
                    </Badge>
                  )}
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
