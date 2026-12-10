# Framework & Library Alternatives Evaluation

Every library or architectural choice evaluated during Stage 1 Research is scored on:
- **Fit** (1–5): How precisely it solves the stated technical requirement
- **Perf** (1–5): Runtime performance (latency, throughput, CPU/GPU overhead)
- **DX** (1–5): API ergonomics, documentation quality, community size
- **Phase Fit** (1–5): Suitability across all 5 phases without requiring a rewrite

---

## Phase 1: Auth Session Bridge (Next.js 15 Auth.js v5 <-> FastAPI)

| Alternative | Fit | Perf | DX | Phase Fit | Total | Notes |
|---|---|---|---|---|---|---|
| Shared HS256 JWT + Auth.js v5 Credentials ✅ | 5 | 5 | 5 | 5 | 20 | Auth.js v5 verifies credentials via FastAPI `/api/v1/auth/login`, stores FastAPI-signed JWT in encrypted cookie, forwards Bearer JWT to FastAPI. Zero DB coupling in Next.js Edge middleware. |
| Next.js direct Postgres query + separate FastAPI auth | 3 | 4 | 3 | 3 | 13 | Duplicates user/password logic across TS and Python; Edge middleware cannot use Node `pg`/`bcrypt`. |
| OAuth2 Proxy sidecar | 3 | 4 | 2 | 3 | 12 | Adds extra container and complicates Vercel/Cloudflare Pages deployment. |

---

## Phase 1: Python ORM & Schema Migrations (FastAPI + PostgreSQL 16)

| Alternative | Fit | Perf | DX | Phase Fit | Total | Notes |
|---|---|---|---|---|---|---|
| SQLAlchemy 2.0 (asyncpg) + Alembic ✅ | 5 | 5 | 5 | 5 | 20 | Native `UUID`, `JSONB`, `ARRAY(UUID)`, async connection pooling, and deterministic Alembic migrations. |
| Tortoise ORM + Aerich | 3 | 4 | 3 | 3 | 13 | Less mature migration tooling for complex PostgreSQL `UUID[]`, `JSONB`, and RLS policies. |
| Raw `asyncpg` + custom SQL files | 4 | 5 | 2 | 3 | 14 | High boilerplate across 13 tables and 5 phases of schema queries. |

---

## Phase 1: Background Task Queue

| Alternative | Fit | Perf | DX | Phase Fit | Total | Notes |
|---|---|---|---|---|---|---|
| ARQ + Redis 7 ✅ | 5 | 5 | 5 | 5 | 20 | Specced in `ARCHITECTURE.md`; native `asyncio`, lightweight, ideal for long-running VoiceStudio/WhisperX/FFmpeg jobs. |
| Celery + Redis | 3 | 4 | 3 | 4 | 14 | Heavier footprint, sync-first worker model requires extra async bridging. |
| FastAPI `BackgroundTasks` | 1 | 2 | 5 | 1 | 9 | In-process only; lost on container restart and cannot scale to separate `worker` container. |
