# Architecture & Design Decisions Log

Decisions made during Stage 3 (Ask) or Stage 1 (Research) are recorded here.

## DEC-001: Default LLM Provider & INR Conversion
- **Date:** 2026-12-10
- **Phase:** Phase 1
- **Context:** `llm_client.py` requires a default LLM provider and USD-to-INR conversion rate for `token_usage_logs`.
- **Decision:** Use `gemini-2.5-flash` via `GEMINI_API_KEY` as the default primary model, with configurable `USD_TO_INR_RATE=85.0` env var.
- **Consequences:** All stateless LLM calls default to `gemini-2.5-flash` unless overridden per call; INR cost is deterministic and auditable.

## DEC-002: Initial Workspace, Admin & Seeded Creator Personas
- **Date:** 2026-12-10
- **Phase:** Phase 1
- **Context:** First-boot seeding behavior for single-user mode and starter creator profiles.
- **Decision:** Idempotent startup seed creates the default Workspace, Admin User (`ADMIN_EMAIL`/`ADMIN_PASSWORD`), and initial seeded creator profiles (`@gurek.work`, `@artificial.gaurika`), which can be customized via persona profile files or the `/creators` UI.
- **Consequences:** Immediate out-of-the-box studio usability after `docker compose up`.

## DEC-003: HeyGen Look Pool Validation (1..N Looks)
- **Date:** 2026-12-10
- **Phase:** Phase 1
- **Context:** Creators need `heygen_look_pool` configured before Phase 4 avatar rendering, while VoiceStudio setup happens earlier.
- **Decision:** Enforce `1..N` looks (`len(heygen_look_pool) >= 1`) on creator save (`POST`/`PATCH /api/v1/creators`) and display a "4 looks recommended" badge in `/creators` when fewer than 4 looks are configured.
- **Consequences:** Prevents empty look pools while allowing incremental creator onboarding.

## DEC-004: Creator Outlier Sample Window
- **Date:** 2026-12-10
- **Phase:** Phase 2
- **Decision:** Inspect the last `20` uploads per creator profile via `yt-dlp` to compute median views and identify `>= 3x` outliers.

## DEC-005: Pre-Seeded Trend Connectors
- **Date:** 2026-12-10
- **Phase:** Phase 2
- **Decision:** Idempotently pre-seed 3 starter connectors (Hacker News Top Stories, GitHub Trending, HuggingFace/AI Blog RSS).

## DEC-006: Mandatory 48-Hour Delta-Proof Fact-Checking Layer
- **Date:** 2026-12-10
- **Phase:** Phase 2
- **Decision:** Every ingested `TopicSeed` passes through a `gemini-2.5-flash` Delta-Proof fact-checking layer (with Google Search grounding when available, falling back to source-context verification).

## DEC-007: Env-Only Prod Host/CORS/Domain Config & Trend/Outlier Analytics Tables
- **Date:** 2026-12-10
- **Phase:** Phase 2
- **Decision:** Strictly read `CORS_ORIGINS`, `ALLOWED_HOSTS`, `WEB_PORT`, `API_PORT`, and `DOMAIN_NAME` from environment variables (no hardcoded prod hosts/ports). Add `trend_items` and `outlier_analyses` tables (`0002_trend_and_outlier_tables.py`) to persist scraped/analyzed metrics, scores, shortlist status, and drop reasons.

## DEC-008: VoiceStudio Synthesis & Audio Format
- **Date:** 2026-12-10
- **Phase:** Phase 3
- **Decision:** Use real `VOICESTUDIO_BASE_URL` HTTP client for `.wav` synthesis in `@audio-worker` with mocked HTTP in `pytest`.

## DEC-009: WhisperX / VoiceStudio Alignment Strategy
- **Date:** 2026-12-10
- **Phase:** Phase 3
- **Decision:** Check VoiceStudio's OpenAPI for bundled STT/alignment; fall back to lazy-imported `whisperx` (`compute_type="int8"`) in `worker/audio/aligner.py` with full mock coverage in `worker/tests/test_audio.py`.

## DEC-010: Multi-View Gate Dashboard Route
- **Date:** 2026-12-10
- **Phase:** Phase 3
- **Decision:** Serve the Multi-View Gate Dashboard at `/pipeline` (`web/src/app/(dashboard)/pipeline/page.tsx`) with `?view=kanban|table|swipe` and hover submenus in `SidebarNav.tsx`.


## DEC-011: BL-005 Persona Extractor & Deterministic TTS Phonetic Normalizer
- **Date:** 2026-12-10
- **Phase:** Phase 4 (Pre-Phase 4 Foundation)
- **Decision:** Add a `persona_profile` JSONB column on `creators` storing structured tone fields (`role`, `positioning`, `mission`, `target_audience`, `voice_attributes`, `tone_across_situations`, `pacing_cadence`, `visual_styling`, `catchphrases`, `frequent_vocabulary`, `taboo_words`, `hook_formula`, `engagement_question`) with a `.md` upload/paste parser in `/creators` and automatic startup/API seeding from `docs/examples/*_persona.md`. Pass `persona_profile` into LLM script generation and run a deterministic TTS phonetic normalizer on `body_phonetic_text` + hooks before VoiceStudio synthesis.

## DEC-012: Agentic HyperFrames + Remotion Renderer & Strict Visual Waterfall
- **Date:** 2026-12-10
- **Phase:** Phase 4
- **Decision:** Use the Agentic HyperFrames/Remotion renderer as primary generator when a segment carries a `StyleSkill` motion preset (including the 6 seeded `claude-animate-skills`: `zachdfilms` [local Three.js/CSS 3D + optional `HIGGSFIELD_API_KEY`], `minimal-graphics`, `stick-figure`, `breakdown`, `map-route`, `graph`), and for photographic/live-capture segments run the strict hierarchy `Unsplash -> Openverse -> Wikimedia/Archive -> Playwright live screencapture (with text-highlight) -> Blank frame fallback`, gated by FFmpeg middle-frame + Gemini `vision_analyze` QA and 1–2s micro-pacing cuts.

## DEC-013: Worker Containerization (Option B)
- **Date:** 2026-12-10
- **Phase:** Phase 4
- **Decision:** Upgrade `worker/Dockerfile` with Node.js 22, Chromium/Playwright, Remotion, HyperFrames CLI, Pillow, and FFmpeg so deterministic HTML/React motion rendering and live DOM screencapture run inside the worker container.

## DEC-014: Configurable HeyGen Avatar III & Zero-Dollar Overnight Gate
- **Date:** 2026-12-10
- **Phase:** Phase 4
- **Decision:** Configure HeyGen endpoint (`HEYGEN_API_URL`, default `https://api.heygen.com/v3/videos`, Avatar III `engine: {"type": "avatar_iii"}`) and cost (`HEYGEN_COST_PER_SEC_USD=0.01`) via `.env`. Enforce the hard Zero-Dollar Gate (`stage == 'AVATAR_RENDERING'`) in `api/app/routers/heygen.py` and keep live HeyGen calls disabled until explicit user approval.


## DEC-015: HeyGen Avatar III Master Audio Strategy
- **Date:** 2026-12-11
- **Phase:** Phase 4
- **Decision:** Concatenate the approved VoiceStudio `hook_i.wav` + `body.wav` into `master_audio.wav` and pass its `audio_url` to HeyGen Avatar III (`POST /v3/videos`, `$0.01/sec`), eliminating duplicate TTS cost and preserving exact VoiceStudio voice cloning. Support optional `heygen_voice_id` fallback if text-to-avatar is ever requested.

## DEC-016: LLM-Driven Agentic Renderer & Dedicated Timeline Page
- **Date:** 2026-12-11
- **Phase:** Phase 4
- **Decision:** Upgrade `agentic_renderer.py` to an LLM code-generation loop (`GEMINI_MODEL`) driven by each `StyleSkill`'s `SKILL.md` (`raw_markdown`) and approved real media assets from the visual waterfall, with a 1-retry Vision QA self-heal loop. Serve the full Timeline Editor at `/jobs/[id]/timeline` (linked from `/jobs/[id]`), matching `docs/ui_ideas/`.


## DEC-017: Media-First Waterfall -> Semantic Skill Fallback & LLM Traceability
- **Date:** 2026-12-13
- **Phase:** Phase 4
- **Decision:**
  1. `POST /api/v1/outliers/analyze` runs in the background with DB status persistence (`status="running"` -> `"done"`/`"error"`), SSE notifications, and 3s UI auto-polling on `/outliers`.
  2. In `waterfall.py`, always run the real media waterfall (`source_media -> Unsplash -> Openverse -> Wikimedia/Archive -> Playwright amber-highlight`) + Vision QA first, and pass the resolved `media_asset_path` into `render_agentic_segment()` (copied as `./asset.png` or `./asset.mp4` into the HyperFrames/Remotion build dir). If no media asset is found/passes QA, fall back semantically to one of the available `StyleSkill`s matching the dialogue (instead of plain text or blank boxes).
  3. Store `prompt_text`, `output_text` (up to 50,000 chars), and `creator_id` on `token_usage_logs` for full `/ledger` observability.


## DEC-018: Duration Clamp, 3-Stage Asset Harvester & Software Repo Stock Suppression
- **Date:** 2026-12-13
- **Phase:** Phase 4
- **Decision:**
  1. Probe `master_audio.wav` exact duration via `ffprobe` and clamp total top-visual `compiled_preview.mp4` duration to `approved_audio_duration_ms + 300ms`, with all GSAP/CSS segment animations completing inside `[start_ms, end_ms]`.
  2. Implement 3-stage `worker/research/harvester.py` (`trafilatura` + `BeautifulSoup4` + GitHub API; `>=400px` media filter excluding shields/avatars tagged with nearest heading; 3 targeted Playwright DOM crops: Hero, Architecture/Code, Benchmarks/Tables) and `video_replicator.py` (Beat-by-Beat Blueprint JSON).
  3. Skip Unsplash/Openverse stock photos for `github.com`/software repository URLs and explicitly ban fake mock whitepaper cards in `prompts/agentic_video_renderer.md`.

## DEC-019: Dual-Mode Video Ingestion ASR Fallback & Centralized Worker LLM Telemetry (P-016)
- **Date:** 2026-12-13
- **Context:** Video URLs (`youtube.com/shorts/`, `youtube.com/watch`, `youtu.be/`, `instagram.com/reel/`) must bypass `trafilatura` HTML scraping and run `yt-dlp` + WhisperX + FFmpeg keyframes + Gemini multimodal vision. Additionally, worker-side LLM calls (`agentic_video_renderer`, `vision_qa`, `video_replicator`) were missing from `token_usage_logs`.
- **Decision:**
  1. **1A — ASR Fallback:** When local WhisperX / VoiceStudio `/v1/audio/transcriptions` is unreachable during video ingestion, fall back to Gemini multimodal video/audio transcription (`fileData` YouTube URI or inline audio/video bytes) so video URLs always produce an accurate transcript.
  2. **2A — Worker-to-API Telemetry Endpoint:** Worker LLM calls post telemetry (`workspace_id`, `job_id`, `creator_id`, `step_name`, `model_name`, `input_tokens`, `output_tokens`, `prompt_text`, `output_text`) to `POST /api/v1/ledger/worker-log`, keeping USD/INR cost calculation centralized in `api/app/services/cost_ledger.py`.