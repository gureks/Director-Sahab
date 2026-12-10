# Phase 1: Modular Container Stack, Auth, Token Ledger & Multi-Creator Core

**Execution Mode:** Sequential only (shared foundation: Docker Compose, Postgres schemas, Auth middleware).

## Goal
Stand up the base + dev/prod Docker Compose stack, secure single-user authentication with RLS-ready multi-tenant schemas, token cost tracking, and Creator Persona Studio.

## Sequential Sub-Plans

### 1.1 Modular Container Stack (`docker-compose.yml`, `dev`, `prod`, `.env.example`)
- [x] Create `docker-compose.yml` (base service definitions: `web`, `api`, `worker`).
- [x] Create `docker-compose.dev.yml` (OrbStack M4 local dev: hot-reload mounts, local MinIO `:9000/:9001`, Postgres 16 `:5432`, Redis 7 `:6379`, `palashdeb/omnivoice-studio:stable` `:3900`, shared `/data/tmp` scratch volume).
- [x] Create `docker-compose.prod.yml` (cloud-ready externalized `DATABASE_URL`, `REDIS_URL`, `S3_ENDPOINT_URL`, `VOICESTUDIO_BASE_URL` overrides).
- [x] Create `.env.example` & `.gitignore` covering all required env vars.
- [x] Scaffold `api/` (FastAPI + Uvicorn + Alembic + SQLAlchemy 2.0 async + pytest) and `worker/` (ARQ worker skeleton + pytest).
- [x] Scaffold `web/` (Next.js 15 App Router + TypeScript + Tailwind CSS + shadcn/ui + Vitest).

### 1.2 PostgreSQL 16 Schema & RLS-Ready Migrations
- [x] Implement SQLAlchemy 2.0 async models for all 13 tables in `SPEC.md`.
- [x] Configure Alembic async migrations and generate initial migration `0001_initial_schema.py`.
- [x] Add `workspace_id` / `creator_id` RLS-ready helper policies and indexes.
- [x] Add startup seed script creating default workspace, admin user (`ADMIN_EMAIL` / `ADMIN_PASSWORD`), and starter creators (`@gurek.work`, `@artificial.gaurika`).

### 1.3 Authentication & Route Guards (Auth.js v5 + FastAPI JWT)
- [x] Configure Auth.js (`next-auth` v5) Credentials provider in `web/` verifying against FastAPI `/api/v1/auth/login`.
- [x] Add Next.js `middleware.ts` protecting all studio routes except `/login` and `/api/auth/*`.
- [x] Add FastAPI `get_auth_context` dependency validating Bearer JWT tokens and workspace membership.
- [x] Build `/login` UI page using shadcn/ui.

### 1.4 Token Observability Wrapper & Creator Persona Studio
- [x] Implement `api/app/services/llm_client.py` stateless LLM tracking wrapper (`gemini-2.5-flash` default, `USD_TO_INR_RATE`) logging to `token_usage_logs`.
- [x] Implement `/api/v1/ledger` endpoints and Topbar live Cost (`₹`) pill + `/ledger` UI page.
- [x] Implement `/api/v1/creators` CRUD endpoints (`1..N` `heygen_look_pool` validation) scoped by `workspace_id`.
- [x] Build Creator Persona Studio UI (`/creators`) with create/edit form, phonetic dictionary editor, Pointer Events speech rate slider, VoiceStudio voice ID, and "4 looks recommended" badge.

## Verify Checklist
- [x] `docker compose -f docker-compose.yml -f docker-compose.dev.yml config` and prod config validate cleanly.
- [x] `pytest` unit & integration tests pass (`api/`: 5 passed, 93% coverage; `worker/`: 1 passed).
- [x] `npm test` (4 passed) & `npm run build` pass in `web/`.
