"use client";

import { useState } from "react";
import { Plus, Trash2, Edit3, AlertTriangle } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

export interface CreatorRecord {
  id: string;
  handle: string;
  display_name: string;
  brand_voice_prompt: string;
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
  brand_voice_prompt: string;
  voicestudio_voice_id: string;
  speech_rate: number;
  looksText: string;
  phoneticPairs: Array<{ key: string; value: string }>;
}

const emptyForm = (): FormState => ({
  id: null,
  handle: "@",
  display_name: "",
  brand_voice_prompt: "",
  voicestudio_voice_id: "",
  speech_rate: 1.15,
  looksText: "",
  phoneticPairs: [{ key: "NVIDIA", value: "en·vi·dee·aa" }],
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

  const openEdit = (c: CreatorRecord) => {
    const pairs = Object.entries(c.phonetic_dictionary || {}).map(([key, value]) => ({ key, value }));
    setForm({
      id: c.id,
      handle: c.handle,
      display_name: c.display_name,
      brand_voice_prompt: c.brand_voice_prompt,
      voicestudio_voice_id: c.voicestudio_voice_id,
      speech_rate: Number(c.default_speech_rate) || 1.15,
      looksText: (c.heygen_look_pool || []).join("\n"),
      phoneticPairs: pairs.length > 0 ? pairs : [{ key: "", value: "" }],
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

    const payload = {
      handle: form.handle.trim(),
      display_name: form.display_name.trim(),
      brand_voice_prompt: form.brand_voice_prompt.trim(),
      voicestudio_voice_id: form.voicestudio_voice_id.trim(),
      default_speech_rate: form.speech_rate.toFixed(2),
      heygen_look_pool: looks,
      phonetic_dictionary: phoneticDict,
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

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Creator Persona Studio</h1>
          <p className="text-sm text-muted-foreground">
            Manage unlimited creator identities, phonetic dictionaries, VoiceStudio IDs, and HeyGen look pools.
          </p>
        </div>
        <Button
          onClick={() => {
            setForm(emptyForm());
            setError(null);
          }}
        >
          <Plus className="mr-2 h-4 w-4" />
          New Creator
        </Button>
      </div>

      {form && (
        <Card className="border-primary/50">
          <CardHeader>
            <CardTitle>{form.id ? `Edit ${form.handle}` : "Create Creator Persona"}</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSave} className="space-y-4">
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
                <div>
                  <CardTitle className="flex items-center gap-2">
                    <span>{creator.display_name}</span>
                    <Badge variant="secondary">{creator.handle}</Badge>
                  </CardTitle>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Rate: {creator.default_speech_rate}x · Voice ID: {creator.voicestudio_voice_id}
                  </p>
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
