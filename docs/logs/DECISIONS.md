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
