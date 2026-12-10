# Prompt Log

## P-001
- **Date/Time (IST):** 2026-12-10 16:31 IST
- **Phase / Type:** Initialization & Phase 1 / Project Setup + Planning + Sequential Execution
- **Prompt:**
> We are building "Director Sahab Studio" — a modular, containerized web application and short-form video production harness designed to run locally on macOS M4 (OrbStack) via Docker Compose and deploy cleanly across Vercel, Render, GCP, AWS, or Cloudflare.
>
> Read docs/PRD.md, docs/SPEC.md, and docs/ARCHITECTURE.md completely before initializing `.planning/SPEC.md`, `.planning/ROADMAP.md`, and `.planning/STATE.md`.
> 1. Install GSD in current directory (where README.md, PRD.md, SPEC.md, ARCHITECTURE.md, INIT_PROMPT.md, and AGENTS.md sit).
> 2. Run /new-project and feed INIT_PROMPT.md so GSD locks SPEC.md and generates docs/plan/PHASE1.md through PHASE5.md.
> 3. Execute Phase 1 sequentially (/plan 1 to answer Stage 3 questions to /execute 1). Do notparallelize P hase 1 because Docker Compose, Postgres schemas, and Auth middleware form the shared foundation every later worker depends on.
> 4. Once Phase 1 is committed, ask me instructions for the next phase.
> 5. Keep AGENTS.md and all other docs updated with the instructional prompts.

- **Outputs:**
  - Initialized `.planning/` (`SPEC.md`, `PROJECT.md`, `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md`, `config.json`) with sequential Phase 1 config.
  - Generated `docs/plan/PHASE1.md`..`PHASE5.md`, `docs/research/FRAMEWORKS.md`, `docs/logs/DECISIONS.md`, `docs/logs/PROGRESS.md`.
  - Implemented Phase 1: `docker-compose.yml`, `docker-compose.dev.yml`, `docker-compose.prod.yml`, `.env.example`, `api/` (13 SQLAlchemy models, Alembic migration + RLS, JWT auth, `llm_client.py`, `/creators`, `/ledger`, 5 pytest tests @ 93% coverage), `worker/` (ARQ skeleton, 1 pytest test), `web/` (Next.js 15, Auth.js v5, `/login`, `/creators`, `/ledger`, Topbar `₹` pill, 4 vitest tests + production build).
- **Decisions Triggered:** `DEC-001` (`gemini-2.5-flash` + `USD_TO_INR_RATE=85.0`), `DEC-002` (admin + starter creators seeded), `DEC-003` (`1..N` HeyGen looks with "4 looks recommended" badge).

## P-002
- **Date/Time (IST):** 2026-12-10 17:07 IST
- **Phase / Type:** Phase 1 Refinement & Live Bring-Up / Cost Calculation + Local Runtime Verification
- **Prompt:**
> USD to INR rate is 92.69. Make sure it uses current rate instead of arbitary number OR just keep it in USD. The calculation needs to take care of the hheygen costs as well. Run the project and provide me the demo test links. I've setup the .env variables for all the values I had available. No anthropic key, won't be using that, might use openrouter later if gemini expires.

- **Outputs:**
  - Added `api/app/services/cost_ledger.py` with live USD->INR FX rate (6h cache via `open.er-api.com`, fallback `USD_TO_INR_RATE=92.69`) and HeyGen render cost logging (`log_heygen_cost`).
  - Updated `/api/v1/ledger/summary` and `/ledger` UI to show `total_cost_inr`, `total_cost_usd`, `llm_cost_inr`, `heygen_cost_inr`, and `fx_rate_used`.
  - Replaced `ANTHROPIC_API_KEY` with optional `OPENROUTER_API_KEY` in `config.py`, `docker-compose.yml`, `.env.example`.
  - Fixed `docker-compose.dev.yml` for M4 OrbStack (`pgsty/minio`, `pgsty/mc`, `platform: linux/amd64` for `voicestudio`, non-conflicting Postgres port `5433`, configurable `WEB_PORT`), and started the live stack (`web` on `:3001`, `api` on `:8000`, `minio` on `:9000/:9001`).
- **Decisions Triggered:** Live FX rate with `92.69` fallback + USD dual display + HeyGen cost tracking in `token_usage_logs`.
