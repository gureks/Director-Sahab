# Antigravity + GSD Framework Handoff Guide

## Step 1: Initialize Project & Copy-Paste Initiating Prompt

Create a clean directory (`director-sahab/`), place `README.md`, `PRD.md`, `SPEC.md`, and `ARCHITECTURE.md` inside `docs/`, initialize GSD (`npx get-shit-done-antigravity`), and paste the prompt below into Antigravity:

```text
/gsd-new-project

We are building "Director Sahab Studio" — a modular, containerized web application and short-form video production harness designed to run locally on macOS M4 (OrbStack) via Docker Compose and deploy cleanly across Vercel, Render, GCP, AWS, or Cloudflare.

Read docs/PRD.md, docs/SPEC.md, and docs/ARCHITECTURE.md completely before initializing `.planning/SPEC.md`, `.planning/ROADMAP.md`, and `.planning/STATE.md`.

NON-NEGOTIABLE ARCHITECTURAL RULES:
1. Do NOT generate application code until we execute `/gsd-plan` and `/gsd-execute` phase by phase.
2. Modular Containerization: Provide `docker-compose.yml` (base), `docker-compose.dev.yml` (OrbStack M4 local dev with MinIO, Postgres, Redis, and `palashdeb/omnivoice-studio:stable`), and `docker-compose.prod.yml` (cloud-ready externalized DB/S3/Redis). Only LLM APIs and HeyGen API calls leave the host.
3. Co-Dependent Multi-Creator Pipelines: Support selecting multiple creator profiles per topic seed so upstream ingestion/research runs once and fans out into separate persona jobs.
4. Hard Zero-Dollar Gates: HeyGen API calls must be structurally blocked in FastAPI until `stage == 'AVATAR_RENDERING'` is explicitly approved by the user.
5. Instructional Feedback Compiler: Natural-language feedback (e.g., speed changes, phonetic pronunciation rules, segment visual swaps) must parse into structured directives that update creator dictionaries/settings and re-run only the affected pipeline stage.
6. Mobile-First & Desktop-Responsive UX: Build with Next.js 15 App Router, Tailwind CSS, shadcn/ui, and Framer Motion (for 4-directional swipe triage cards with feedback input drawers), plus native download and Web Share API buttons on every asset.
7. Token Observability: Route every LLM invocation through a single tracking wrapper logging tokens and INR cost to `token_usage_logs`.

Confirm your understanding of the 5-phase roadmap below so we can begin Phase 1.
```

---

## Step 2: Phased GSD Execution Roadmap

Run `/gsd-discuss <N>` $\to$ `/gsd-plan <N>` $\to$ `/gsd-execute <N>` sequentially for each phase below:

### Phase 1: Modular Container Stack, Auth, Token Ledger & Multi-Creator Core
* **Goal:** Stand up the base + dev/prod Docker Compose stack, secure single-user authentication with RLS-ready multi-tenant schemas, token cost tracking, and Creator Persona Studio.
* **Key Deliverables:**
  * `docker-compose.yml`, `docker-compose.dev.yml`, `docker-compose.prod.yml`, and `.env.example`.
  * Next.js 15 + Tailwind + shadcn/ui shell with Auth.js login protection and FastAPI JWT guards.
  * Full PostgreSQL schema migration (`workspaces`, `users`, `creators`, `token_usage_logs`, `feedback_events`).
  * Creator Persona Studio UI supporting multi-creator creation, phonetic dictionaries, `VoiceStudio` voice IDs, and 4-look HeyGen avatar pools.
  * Live Token & Cost (`₹`) Observability bar and ledger page.

### Phase 2: Extensible Trend Tracker, Co-Dependent Ingestion & Script/Feedback Engine
* **Goal:** Build the customizable Feed/Connector manager, 3-mode Idea Intake hub with multi-creator selection, Delta-Proof scriptwriter, and Instructional Feedback Compiler.
* **Key Deliverables:**
  * Feed & Connector Manager UI (RSS, Google Trends, GitHub Trending, Hacker News, Reddit, custom webhooks) powering topic discovery, fact-checking, and media sourcing.
  * Co-dependent ingestion pipeline: runs shared source extraction + 48h Delta-Proof research once per `TopicSeed` and fans out into separate `ProductionJobs` per selected creator.
  * Persona script generator outputting 3 distinct 3-second hook variants + phonetic normalizer.
  * Instructional Feedback Compiler parsing user directives (`1.2x speed`, custom phonetic spellings, line edits) into persistent creator rules and targeted re-runs.

### Phase 3: Multi-View Gate Dashboard (Kanban, Table, Swipe Cards) & Local Voice Audition
* **Goal:** Deliver the complete mobile + desktop triage experience, local `VoiceStudio` audio synthesis, WhisperX millisecond alignment, and native asset download/share controls.
* **Key Deliverables:**
  * Human-readable Kanban Board (`Idea Inbox` through `Published & Live`) with Creator badges, token burn pills, and revision tags.
  * Filterable Tabular View with bulk actions.
  * 4-Directional Swipeable Card Deck (Right = Approve, Left = Reject + Reason Drawer, Up = Revise + Feedback Input Box, Down = Defer) updating creator self-learning memory.
  * Local `VoiceStudio` worker integration (`host.docker.internal:3900` / internal compose DNS) generating 3 hook `.wav` files + body audio, followed by `WhisperX` word/sentence timestamp extraction.
  * Universal Download & Web Share API (`navigator.share`) actions on all audio and video assets.

### Phase 4: Design Style Lab, Line-by-Line Timeline Editor & Gated HeyGen Compositor
* **Goal:** Build the Design Style Learning module, interactive timestamped timeline with per-row custom clip uploads, and the Gate-locked HeyGen + FFmpeg compositor.
* **Key Deliverables:**
  * Design Style Learning Lab: import external `SKILL.md`/CSS/HyperFrames specs or extract styles from reference video URLs; apply ordered multi-style stacks per video.
  * Line-by-Line Timestamped Timeline Editor (responsive desktop split-view & mobile vertical stack) with per-row custom video/image upload, auto-crop (`1080x960`), duration matching, and single-segment re-rendering.
  * Gate-locked HeyGen renderer (non-repeating look shuffler) + FFmpeg `1080x1920` split-screen compositor with center-seam kinetic subtitles, perceptual dither, and metadata stripping.

### Phase 5: Internal Publisher, Comment-to-DM Automations, Analytics & Anti-Shadowban Shield
* **Goal:** Absorb Postiz and ManyChat functionality natively, add external post-publish webhook connectors (`outside.news`), and enforce multi-persona anti-shadowban protections.
* **Key Deliverables:**
  * Multi-Platform Variant Packager (Instagram Comment-to-DM outro vs. YouTube Shorts link/pinned-comment outro).
  * OAuth social account linker, staggered jitter scheduler (`+35 to +90 mins`), and 48-hour cross-persona topic collision lock.
  * Native Meta Webhook listener for automated Comment-to-DM & comment replies, unified post analytics dashboard, and outbound webhook dispatcher (`outside.news` connector).