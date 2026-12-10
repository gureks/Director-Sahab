# Director Sahab Studio

## What This Is

Director Sahab Studio is a modular, containerized, human-gated short-form video production harness and multi-channel publishing platform. Built to run locally on macOS Apple Silicon (OrbStack) via Docker Compose and deploy cleanly across Vercel, Render, GCP, AWS, or Cloudflare, it turns trending tech signals and viral creator formats into finished 9:16 vertical videos across multiple creator personas without conversational token bloat.

## Core Value

Deterministic, Zero-Dollar-Gated multi-creator video production: upstream research and media capture run once per topic seed and fan out into persona-specific jobs, while paid external APIs (HeyGen) remain structurally unreachable until explicit human visual sign-off.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] Modular Docker Compose stack (`docker-compose.yml`, `docker-compose.dev.yml`, `docker-compose.prod.yml`) with Next.js 15, FastAPI, ARQ/Redis, PostgreSQL 16 (RLS-ready), MinIO, and local VoiceStudio.
- [ ] Single-user Auth.js + FastAPI JWT protection with multi-tenant `workspace_id`/`creator_id` schemas and RBAC/RLS readiness.
- [ ] Granular LLM Token & Cost (`₹`) Observability wrapper and ledger UI.
- [ ] Multi-Creator Persona Studio (phonetic dictionaries, speech rate, VoiceStudio voice IDs, 4-look HeyGen avatar pools).
- [ ] Extensible Trend Tracker, 3-mode Idea Intake, Co-Dependent Multi-Creator Fan-Out, and Instructional Feedback Compiler (Phases 2–5).

### Out of Scope

- Conversational chat-agent orchestration loops (Hermes/Telegram) — replaced by deterministic state machine + task queue to cut token usage >90%.
- Hosting external publishing destinations like `outside.news` — strictly decoupled post-publish webhook connectors.
- Paid HeyGen API calls prior to `AVATAR_RENDERING` stage — structurally blocked by Zero-Dollar Gate locks.

## Context

- Local development runs on macOS M4 (Apple Silicon) via OrbStack (`host.docker.internal:3900` / internal compose DNS for `palashdeb/omnivoice-studio:stable`).
- Production deployment targets modular cloud portability (Vercel/Cloudflare Pages for web, Cloud Run/Render/ECS for API & workers, Supabase/Neon/Cloud SQL for Postgres, R2/S3/GCS for object storage).
- Governed by `AGENTS.md` 8-stage workflow (`LOG -> RESEARCH -> PLAN -> ASK -> CODE -> VERIFY -> COMMIT -> PUSH`).

## Constraints

- **Sequential Phase 1**: Do not parallelize Phase 1; Docker Compose, Postgres schemas, and Auth middleware form the shared foundation.
- **Zero-Dollar Gates**: HeyGen API calls structurally unreachable until `stage == 'AVATAR_RENDERING'`.
- **Token Observability**: Every LLM call must route through a single tracking wrapper logging tokens and INR cost to `token_usage_logs`.
- **Mobile-First & Desktop-Responsive**: Next.js 15 App Router, Tailwind CSS, shadcn/ui, Framer Motion, Pointer Events, native download & Web Share API.

## Key Decisions

| Decision | Rationale | Outcome |
|---|---|---|
| Deterministic State Machine + ARQ/Redis over chat loops | Eliminates conversational token bloat (>90% reduction) and enforces hard Zero-Dollar Gates | — Pending |
| Modular Compose Overlays (base + dev + prod) | Local M4 OrbStack dev parity with clean cloud env-var swaps | — Pending |
| Auth.js + FastAPI JWT shared/verified session | Single-user secure wall in Phase 1 with RLS-ready multi-tenant schema | — Pending |

---
*Last updated: 2026-12-10 after /new-project initialization*
