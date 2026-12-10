# Phase 1 Execution Plan (Sequential)

## Scope
Sequential implementation of:
1. **Modular Container Stack**: `docker-compose.yml`, `docker-compose.dev.yml`, `docker-compose.prod.yml`, `.env.example`, `api/` (FastAPI), `worker/` (ARQ), `web/` (Next.js 15 + Tailwind + shadcn/ui).
2. **PostgreSQL 16 Schema & RLS-Ready Migrations**: All 13 tables from `SPEC.md` via SQLAlchemy 2.0 async + Alembic + idempotent admin/workspace seed.
3. **Auth & Route Guards**: Auth.js v5 (`auth.config.ts`, `auth.ts`, `middleware.ts`, `/login`) + FastAPI JWT Bearer guard (`/api/v1/auth/login`, `/api/v1/auth/me`, `get_current_user`, `get_workspace_context`).
4. **Token Observability & Creator Persona Studio**: `llm_client.py` wrapper logging to `token_usage_logs`, `/api/v1/ledger` + Topbar `₹` pill + `/ledger` page, `/api/v1/creators` CRUD + `/creators` UI.

## Files to Create
- Root: `docker-compose.yml`, `docker-compose.dev.yml`, `docker-compose.prod.yml`, `.env.example`, `.gitignore`
- `api/`: `Dockerfile`, `pyproject.toml`, `alembic.ini`, `alembic/env.py`, `alembic/versions/0001_initial_schema.py`, `app/main.py`, `app/core/config.py`, `app/core/db.py`, `app/core/security.py`, `app/core/seed.py`, `app/models/__init__.py` (+ domain models), `app/schemas/...`, `app/api/v1/auth.py`, `app/api/v1/creators.py`, `app/api/v1/ledger.py`, `app/services/llm_client.py`, `tests/...`
- `worker/`: `Dockerfile`, `pyproject.toml`, `app/worker.py`, `tests/...`
- `web/`: `Dockerfile`, `package.json`, `tsconfig.json`, `next.config.ts`, `src/auth.config.ts`, `src/auth.ts`, `src/middleware.ts`, `src/app/layout.tsx`, `src/app/login/page.tsx`, `src/app/page.tsx`, `src/app/creators/page.tsx`, `src/app/ledger/page.tsx`, `src/components/Topbar.tsx`, `src/components/CreatorDrawer.tsx`, `tests/...`

## Side Effects & Risk Areas
- `palashdeb/omnivoice-studio:stable` requires `OMNIVOICE_API_KEY` and `OMNIVOICE_DATA_DIR=/app/omnivoice_data` on port `3900`.
- Next.js 15 Edge middleware must only import `auth.config.ts` (no Node-only modules).
- Phase 1 executes strictly sequentially; no parallel subagent code generation.
