# Technical Specification: Director Sahab Studio

## 1. Deterministic State Machine & Gate Locks

Every `ProductionJob` progresses through an explicit finite state machine. Transitions are enforced at the FastAPI service layer; paid external rendering APIs are structurally unreachable prior to `AVATAR_RENDERING`.

| Internal Enum | Human-Readable Kanban Label | Trigger / Unlock Condition | Paid API Allowed? |
| :--- | :--- | :--- | :--- |
| `IDEA_INBOX` | **Idea Inbox** | Ingested via Trend Radar, Creator Audit, or Direct Link | No (`₹0`) |
| `SCRIPT_REVIEW` | **Script & Hook Review** | Human approves idea (or auto-advances on Direct Remix) | No (`₹0`) |
| `VOICE_AUDITION` | **Voice Audition** | Human approves script; local `VoiceStudio` renders 3 hooks + body | No (`₹0`) |
| `STORYBOARD_VISUALS` | **Storyboard & Visuals** | Human selects winning hook (`1`, `2`, or `3`); WhisperX aligns timestamps | No (`₹0`) |
| `AVATAR_RENDERING` | **Avatar Rendering** | **Hard Gate:** Human explicitly approves top-half storyboard video | **Yes (HeyGen)** |
| `READY_TO_PUBLISH` | **Ready to Publish** | HeyGen render completes & FFmpeg composites platform variants | No (`₹0`) |
| `PUBLISHED_LIVE` | **Published & Live** | Dispatched via Publisher Scheduler or manual publish trigger | No (`₹0`) |
| `ARCHIVED_REJECTED` | **Archived** | Rejected via Swipe Left or Kanban archive action | No (`₹0`) |

---

## 2. PostgreSQL Database Schema (Multi-Tenant & RLS Ready)

```sql
-- 1. Workspaces & RBAC
CREATE TABLE workspaces (
id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
name TEXT NOT NULL,
created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE users (
id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
email TEXT UNIQUE NOT NULL,
password_hash TEXT NOT NULL,
full_name TEXT NOT NULL,
created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE workspace_members (
workspace_id UUID REFERENCES workspaces(id) ON DELETE CASCADE,
user_id UUID REFERENCES users(id) ON DELETE CASCADE,
role TEXT NOT NULL CHECK (role IN ('owner', 'director', 'editor', 'viewer')),
PRIMARY KEY (workspace_id, user_id)
);

-- 2. Creator Personas (@gurek.work, @artificial.gaurika, etc.)
CREATE TABLE creators (
id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
workspace_id UUID REFERENCES workspaces(id) ON DELETE CASCADE,
handle TEXT NOT NULL,
display_name TEXT NOT NULL,
brand_voice_prompt TEXT NOT NULL,
phonetic_dictionary JSONB NOT NULL DEFAULT '{}'::jsonb,
default_speech_rate NUMERIC(3,2) NOT NULL DEFAULT 1.15,
voicestudio_voice_id TEXT NOT NULL,
heygen_look_pool JSONB NOT NULL DEFAULT '[]'::jsonb,
last_used_look TEXT,
platform_cta_configs JSONB NOT NULL DEFAULT '{}'::jsonb,
proxy_config JSONB DEFAULT NULL,
created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 3. Extensible Feed & Trend Connectors
CREATE TABLE feed_connectors (
id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
workspace_id UUID REFERENCES workspaces(id) ON DELETE CASCADE,
name TEXT NOT NULL,
connector_type TEXT NOT NULL CHECK (connector_type IN ('rss', 'google_trends', 'github_trending', 'hacker_news', 'reddit', 'webhook')),
endpoint_url TEXT NOT NULL,
config JSONB NOT NULL DEFAULT '{}'::jsonb,
is_active BOOLEAN NOT NULL DEFAULT true,
poll_interval_mins INT NOT NULL DEFAULT 60,
last_polled_at TIMESTAMPTZ
);

-- 4. Design Style Skills Library
CREATE TABLE style_skills (
id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
workspace_id UUID REFERENCES workspaces(id) ON DELETE CASCADE,
name TEXT NOT NULL,
origin_type TEXT NOT NULL CHECK (origin_type IN ('imported_skill', 'extracted_video', 'builtin')),
source_url TEXT,
style_spec JSONB NOT NULL,
created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 5. Shared Upstream Topic Seeds (Enables Co-Dependent Multi-Creator Fan-Out)
CREATE TABLE topic_seeds (
id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
workspace_id UUID REFERENCES workspaces(id) ON DELETE CASCADE,
source_type TEXT NOT NULL CHECK (source_type IN ('trend_radar', 'creator_audit', 'direct_remix')),
source_url TEXT,
title TEXT NOT NULL,
extracted_facts JSONB NOT NULL DEFAULT '{}'::jsonb,
delta_proof JSONB NOT NULL DEFAULT '{}'::jsonb,
shared_media_assets JSONB NOT NULL DEFAULT '[]'::jsonb,
created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 6. Per-Creator Production Jobs
CREATE TABLE production_jobs (
id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
workspace_id UUID REFERENCES workspaces(id) ON DELETE CASCADE,
topic_seed_id UUID REFERENCES topic_seeds(id) ON DELETE CASCADE,
creator_id UUID REFERENCES creators(id) ON DELETE CASCADE,
stage TEXT NOT NULL DEFAULT 'IDEA_INBOX',
active_revision INT NOT NULL DEFAULT 1,
selected_hook_index INT CHECK (selected_hook_index IN (1, 2, 3)),
ordered_style_skill_ids UUID[] NOT NULL DEFAULT '{}',
speech_rate_override NUMERIC(3,2),
chosen_avatar_look TEXT,
artifacts JSONB NOT NULL DEFAULT '{}'::jsonb,
created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 7. Versioned Script & Hook Revisions
CREATE TABLE script_revisions (
id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
job_id UUID REFERENCES production_jobs(id) ON DELETE CASCADE,
revision_number INT NOT NULL,
hooks JSONB NOT NULL,          -- Array of 3 hook objects {display_text, phonetic_text, audio_key}
body_display_text TEXT NOT NULL,
body_phonetic_text TEXT NOT NULL,
master_audio_key TEXT,
created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
UNIQUE (job_id, revision_number)
);

-- 8. Line-by-Line Timestamped Timeline Segments
CREATE TABLE timeline_segments (
id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
job_id UUID REFERENCES production_jobs(id) ON DELETE CASCADE,
revision_number INT NOT NULL,
line_index INT NOT NULL,
spoken_text TEXT NOT NULL,
start_ms INT NOT NULL,
end_ms INT NOT NULL,
asset_type TEXT NOT NULL CHECK (asset_type IN ('source_media', 'playwright_live', 'stock_openverse', 'hyperframes', 'user_upload')),
asset_storage_key TEXT NOT NULL,
applied_style_id UUID REFERENCES style_skills(id),
motion_preset TEXT NOT NULL DEFAULT 'ken_burns_subtle'
);

-- 9. Instructional Feedback & Self-Learning Memory
CREATE TABLE feedback_events (
id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
job_id UUID REFERENCES production_jobs(id) ON DELETE CASCADE,
creator_id UUID REFERENCES creators(id) ON DELETE CASCADE,
stage TEXT NOT NULL,
swipe_direction TEXT CHECK (swipe_direction IN ('right', 'left', 'up', 'down')),
raw_feedback TEXT NOT NULL,
parsed_directives JSONB NOT NULL DEFAULT '{}'::jsonb,
applied_to_memory BOOLEAN NOT NULL DEFAULT true,
created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 10. Granular LLM Token & Cost Observability Ledger
CREATE TABLE token_usage_logs (
id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
workspace_id UUID REFERENCES workspaces(id) ON DELETE CASCADE,
job_id UUID REFERENCES production_jobs(id) ON DELETE SET NULL,
step_name TEXT NOT NULL,
model_name TEXT NOT NULL,
input_tokens INT NOT NULL,
output_tokens INT NOT NULL,
cost_inr NUMERIC(10, 4) NOT NULL,
created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 11. Publisher Schedules, Comment-to-DM Rules & External Webhooks
CREATE TABLE publish_schedules (
id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
job_id UUID REFERENCES production_jobs(id) ON DELETE CASCADE,
creator_id UUID REFERENCES creators(id) ON DELETE CASCADE,
platform TEXT NOT NULL CHECK (platform IN ('instagram', 'youtube_shorts', 'x', 'linkedin', 'external_webhook')),
variant_storage_key TEXT NOT NULL,
caption TEXT NOT NULL,
dm_trigger_keyword TEXT,
dm_reply_payload JSONB,
scheduled_for TIMESTAMPTZ NOT NULL,
published_url TEXT,
metrics JSONB DEFAULT '{}'::jsonb,
status TEXT NOT NULL DEFAULT 'scheduled'
);
```

> Note: Added in P-004 — `trend_items` (scraped signal scores, shortlist/drop status, drop_reason, engagement metrics) and `outlier_analyses` (20-upload creator median baseline, 3x threshold, per-video summary/hook/drop_reason) in `0002_trend_and_outlier_tables.py` to power the Phase 2 Trend & Outlier Analytics dashboards.

---

## 3. Instructional Feedback Compiler Specification

When a user submits natural-language feedback (e.g., *"change the speed to 1.2x and pronounce NVIDIA as en·vi·dee·aa"*), `POST /api/v1/jobs/{job_id}/feedback` routes the text through a stateless structured LLM classifier (`FeedbackDirectiveSchema`) before executing deterministic mutations:

```json
{
"directives": [
{
"type": "SET_SPEECH_RATE",
"value": 1.2,
"scope": "job_and_creator_default"
},
{
"type": "UPSERT_PHONETIC_RULE",
"token": "NVIDIA",
"phonetic": "en·vi·dee·aa",
"scope": "creator_dictionary"
},
{
"type": "REPLACE_SEGMENT_VISUAL",
"line_index": 2,
"instruction": "Show terminal benchmark output instead of portrait"
}
],
"rerun_from_stage": "VOICE_AUDITION"
}
```

* **Partial Re-Render Guarantee:** If `rerun_from_stage` is `STORYBOARD_VISUALS` (or a single `timeline_segments` row is replaced via user file upload), the worker **never** re-runs `VoiceStudio` or `WhisperX`—only the modified segment and FFmpeg concatenation execute.

---

## 4. Core REST API Endpoints

* `POST /api/v1/seeds/ingest` — Accepts `{ source_type, url, raw_text, creator_ids[] }`; executes shared upstream extraction once and spawns co-dependent `production_jobs`.
* `POST /api/v1/jobs/{id}/transition` — Validates gate rules and advances/rolls back `stage`.
* `POST /api/v1/jobs/{id}/feedback` — Compiles instructional feedback, updates `creators.phonetic_dictionary`, increments `active_revision`, and enqueues targeted worker tasks.
* `POST /api/v1/jobs/{id}/segments/{line_index}/upload` — Accepts multipart video/image file, auto-crops to `1080x960`, time-matches to `end_ms - start_ms`, and triggers fast top-half re-stitch.
* `GET /api/v1/assets/{storage_key}/download` — Streams presigned file download with `Content-Disposition: attachment` for browser download and Web Share API compatibility.
* `POST /api/v1/styles/extract-from-video` — Analyzes a reference video URL and persists a reusable `style_skills` record.
* `POST /api/v1/webhooks/meta` — Handles Meta Graph API verification (`GET`) and incoming comment events (`POST`) to trigger automated Comment-to-DM replies.