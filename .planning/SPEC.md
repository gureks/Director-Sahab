# Locked Technical Specification: Director Sahab Studio

> **Status:** LOCKED (2026-12-10) from `PRD.md`, `SPEC.md`, `ARCHITECTURE.md`, and `INIT_PROMPT.md`.
> Any implementation divergence requires updating root `SPEC.md` with a `> Note: Changed in P-NNN` callout and logging to `docs/logs/DECISIONS.md`.

## 1. Non-Negotiable Architectural Rules

1. **Phased Sequential Execution:** No application code is written until `/plan` and Stage 3 decisions are resolved. Phase 1 executes strictly sequentially.
2. **Modular Containerization:**
   - `docker-compose.yml` (base)
   - `docker-compose.dev.yml` (OrbStack M4 local dev: MinIO, Postgres 16, Redis 7, `palashdeb/omnivoice-studio:stable`)
   - `docker-compose.prod.yml` (cloud-ready externalized DB/S3/Redis via env vars)
   - Only LLM APIs and HeyGen API calls leave the host.
3. **Co-Dependent Multi-Creator Pipelines:** Multiple creator profiles selectable per `TopicSeed`; upstream extraction/fact-checking/media capture runs once, then fans out into independent `ProductionJobs`.
4. **Hard Zero-Dollar Gates:** HeyGen API calls structurally blocked in FastAPI until `stage == 'AVATAR_RENDERING'` is explicitly approved by the user.
5. **Instructional Feedback Compiler:** Natural-language feedback parses into structured `FeedbackDirectiveSchema` directives (`SET_SPEECH_RATE`, `UPSERT_PHONETIC_RULE`, `REPLACE_SEGMENT_VISUAL`, etc.) updating creator dictionaries/settings and re-running only the affected stage.
6. **Mobile-First & Desktop-Responsive UX:** Next.js 15 App Router, Tailwind CSS, shadcn/ui, Framer Motion (4-directional swipe triage cards), Pointer Events, native download & Web Share API (`navigator.share`).
7. **Token Observability:** Every LLM invocation routes through a single tracking wrapper logging `input_tokens`, `output_tokens`, and `cost_inr` to `token_usage_logs`.

## 2. Deterministic State Machine

`IDEA_INBOX` -> `SCRIPT_REVIEW` -> `VOICE_AUDITION` -> `STORYBOARD_VISUALS` -> `AVATAR_RENDERING` (Hard Gate: HeyGen allowed) -> `READY_TO_PUBLISH` -> `PUBLISHED_LIVE` | `ARCHIVED_REJECTED`.

## 3. PostgreSQL Schema Contract (11 Core Tables, RLS-Ready)

1. `workspaces`
2. `users`
3. `workspace_members` (`owner`, `director`, `editor`, `viewer`)
4. `creators` (`phonetic_dictionary`, `default_speech_rate`, `voicestudio_voice_id`, `heygen_look_pool`, `last_used_look`, `platform_cta_configs`, `proxy_config`)
5. `feed_connectors` (`rss`, `google_trends`, `github_trending`, `hacker_news`, `reddit`, `webhook`)
6. `style_skills` (`imported_skill`, `extracted_video`, `builtin`)
7. `topic_seeds` (`trend_radar`, `creator_audit`, `direct_remix`, `extracted_facts`, `delta_proof`, `shared_media_assets`)
8. `production_jobs` (`stage`, `active_revision`, `selected_hook_index`, `ordered_style_skill_ids`, `speech_rate_override`, `chosen_avatar_look`, `artifacts`)
9. `script_revisions` (`hooks`, `body_display_text`, `body_phonetic_text`, `master_audio_key`)
10. `timeline_segments` (`line_index`, `spoken_text`, `start_ms`, `end_ms`, `asset_type`, `asset_storage_key`, `applied_style_id`, `motion_preset`)
11. `feedback_events` (`stage`, `swipe_direction`, `raw_feedback`, `parsed_directives`, `applied_to_memory`)
12. `token_usage_logs` (`step_name`, `model_name`, `input_tokens`, `output_tokens`, `cost_inr`)
13. `publish_schedules` (`platform`, `variant_storage_key`, `caption`, `dm_trigger_keyword`, `dm_reply_payload`, `scheduled_for`, `published_url`, `metrics`, `status`)

*(Note: 13 tables total in `SPEC.md` §2 across 11 numbered groups.)*

## 4. Environment Variable Contract

`DATABASE_URL`, `REDIS_URL`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET`, `VOICESTUDIO_BASE_URL`, `NEXTAUTH_SECRET`, `NEXTAUTH_URL`, `JWT_SECRET`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `HEYGEN_API_KEY`.
