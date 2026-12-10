# Requirements: Director Sahab Studio

**Defined:** 2026-12-10
**Core Value:** Deterministic, Zero-Dollar-Gated multi-creator video production with modular containerization and full token observability.

## v1 Requirements

### Phase 1: Container Stack, Auth, Token Ledger & Multi-Creator Core
- [ ] **INFRA-01**: Modular Docker Compose (`docker-compose.yml`, `docker-compose.dev.yml`, `docker-compose.prod.yml`, `.env.example`) running `web`, `api`, `worker`, `postgres`, `redis`, `minio`, and `voicestudio` (`palashdeb/omnivoice-studio:stable`) cleanly on macOS M4 OrbStack.
- [ ] **AUTH-01**: Next.js 15 App Router + Tailwind CSS + shadcn/ui shell protected by Auth.js login wall and middleware.
- [ ] **AUTH-02**: FastAPI JWT verification guard + bootstrap single-user admin seeding from `ADMIN_EMAIL` / `ADMIN_PASSWORD`.
- [ ] **DB-01**: PostgreSQL 16 schema migration (all 13 tables from `SPEC.md`) with `workspace_id` / `creator_id` scoping and RLS-ready policies.
- [ ] **OBS-01**: Single stateless LLM tracking wrapper logging `input_tokens`, `output_tokens`, and `cost_inr` to `token_usage_logs`, plus live Topbar Cost (`₹`) pill and `/ledger` page.
- [ ] **CREATOR-01**: Creator Persona Studio UI & FastAPI CRUD supporting unlimited creators, phonetic dictionaries, `default_speech_rate`, `voicestudio_voice_id`, and 4-look `heygen_look_pool`.

### Phase 2: Trend Tracker, Co-Dependent Ingestion & Script/Feedback Engine
- [ ] **TREND-01**: Feed & Connector Manager UI & adapters (RSS, Google Trends, GitHub Trending, Hacker News, Reddit, webhooks).
- [ ] **INGEST-01**: 3-mode Idea Intake Hub (Direct Link Remix, Creator Outlier Analyzer, Automated Trend Radar) with multi-creator selection and shared `TopicSeed` -> `ProductionJob` fan-out.
- [ ] **SCRIPT-01**: Delta-Proof 48h scriptwriter generating 3 hook variants + phonetic normalizer.
- [ ] **FEEDBACK-01**: Instructional Feedback Compiler (`POST /api/v1/jobs/{id}/feedback`) updating creator dictionaries/settings and triggering targeted stage re-runs.

### Phase 3: Multi-View Gate Dashboard & Local Voice Audition
- [ ] **DASH-01**: Synchronized Kanban Board, Filterable Tabular View, and 4-Directional Swipeable Card Deck (Framer Motion + Pointer Events + Feedback Drawer).
- [ ] **VOICE-01**: ARQ worker integration with local `VoiceStudio` (`:3900`) generating 3 hook `.wav` + body audio + `WhisperX` millisecond alignment.
- [ ] **ASSET-01**: Universal Direct Download (`GET /api/v1/assets/{key}/download`) and Web Share API (`navigator.share`) controls.

### Phase 4: Design Style Lab, Timeline Editor & Gated HeyGen Compositor
- [ ] **STYLE-01**: Design Style Learning Lab (`SKILL.md`/CSS/HyperFrames import & reference video extraction) with ordered multi-style stacks.
- [ ] **TIMELINE-01**: Line-by-Line Timestamped Timeline Editor with per-row custom clip upload (`1080x960` auto-crop, duration match, single-segment re-render).
- [ ] **RENDER-01**: Gate-locked HeyGen client (non-repeating look shuffler, blocked until `AVATAR_RENDERING`) + FFmpeg `1080x1920` compositor with kinetic captions & anti-hash dither.

### Phase 5: Internal Publisher, Comment-to-DM & Anti-Shadowban Shield
- [ ] **PUB-01**: Multi-Platform Variant Packager (Instagram Reels vs. YouTube Shorts outros).
- [ ] **PUB-02**: OAuth linker, staggered release jitter (`+35 to +90 mins`), and 48h cross-persona topic collision lock.
- [ ] **PUB-03**: Native Meta Webhook listener (`GET`/`POST /api/v1/webhooks/meta`) for Comment-to-DM, unified analytics, and external webhook dispatcher (`outside.news`).

## Traceability

| Requirement | Phase | Status |
|---|---|---|
| INFRA-01, AUTH-01, AUTH-02, DB-01, OBS-01, CREATOR-01 | Phase 1 | Pending |
| TREND-01, INGEST-01, SCRIPT-01, FEEDBACK-01 | Phase 2 | Pending |
| DASH-01, VOICE-01, ASSET-01 | Phase 3 | Pending |
| STYLE-01, TIMELINE-01, RENDER-01 | Phase 4 | Pending |
| PUB-01, PUB-02, PUB-03 | Phase 5 | Pending |

**Coverage:** 19 v1 requirements mapped across 5 phases (0 unmapped).
