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

---

## Phase 2: RSS/Atom & Web Article Content Extraction

| Alternative | Fit | Perf | DX | Phase Fit | Total | Notes |
|---|---|---|---|---|---|---|
| `feedparser` + `httpx` + `trafilatura` ✅ | 5 | 5 | 5 | 5 | 20 | `feedparser` handles RSS/Atom/RDF; `httpx` handles JSON APIs (HN, Reddit, GitHub, webhooks); `trafilatura` extracts clean main article text & metadata from URLs without browser overhead. |
| `playwright` for all web extraction | 3 | 2 | 3 | 4 | 12 | Too heavy for routine RSS/article text; reserved for Phase 4 live DOM visual captures. |
| `beautifulsoup4` + custom regex | 3 | 5 | 3 | 3 | 11 | Requires per-site boilerplate stripping; lower extraction accuracy than `trafilatura`. |

---

## Phase 2: Social Video / Creator Outlier Extraction

| Alternative | Fit | Perf | DX | Phase Fit | Total | Notes |
|---|---|---|---|---|---|---|
| `yt-dlp` (Python API `YoutubeDL`) ✅ | 5 | 4 | 5 | 5 | 19 | Specced in `ARCHITECTURE.md`; supports YouTube Shorts, Instagram Reels, X, and flat-playlist view-count extraction for `>= 3x` median outlier detection. |
| Official YouTube Data API + Meta Graph API only | 2 | 5 | 3 | 2 | 12 | Cannot analyze arbitrary third-party creator profiles on Instagram/X without OAuth/review; fails Direct Link Remix for external URLs. |
| Apify / Paid Scraper SaaS | 3 | 4 | 4 | 2 | 13 | Adds recurring external SaaS cost, violating Zero-Dollar local-first design. |

---

## Phase 3: 4-Directional Swipe Triage Deck (Web & Mobile)

| Alternative | Fit | Perf | DX | Phase Fit | Total | Notes |
|---|---|---|---|---|---|---|
| `framer-motion` (`drag`, `useMotionValue`, `AnimatePresence`) ✅ | 5 | 5 | 5 | 5 | 20 | Specced in `INIT_PROMPT.md`; GPU-accelerated Pointer Events drag, velocity thresholds, spring snap-back, and clean directional exit animations. |
| Raw Pointer Events + CSS transforms | 4 | 5 | 2 | 4 | 15 | High boilerplate for spring physics, multi-card stacking, and exit animations. |
| `react-tinder-card` | 2 | 4 | 4 | 2 | 12 | Opinionated wrapper, poor React 19 / Next.js 15 maintenance, lacks Up/Down drawer hooks. |

---

## Phase 3: Millisecond Word/Sentence Alignment

| Alternative | Fit | Perf | DX | Phase Fit | Total | Notes |
|---|---|---|---|---|---|---|
| `whisperx` (wav2vec2 forced alignment) ✅ | 5 | 4 | 5 | 5 | 19 | Specced in `SPEC.md`/`ARCHITECTURE.md`; phoneme-level forced alignment yields exact `start_ms` / `end_ms` per spoken sentence for Phase 4 timeline sync. |
| `faster-whisper` word timestamps alone | 3 | 5 | 4 | 3 | 15 | Cross-attention timestamps drift by 150-400ms compared to wav2vec2 forced alignment. |
| External cloud STT (Deepgram/AssemblyAI) | 3 | 4 | 4 | 2 | 13 | Adds per-minute external API cost, violating Zero-Dollar local-first design. |


---

## Phase 4: Motion Graphics & Visual Waterfall Fallback Engine

| Alternative | Fit | Perf | DX | Phase Fit | Total | Notes |
|---|---|---|---|---|---|---|
| HyperFrames CLI (`npx hyperframes render`) + HTML/CSS fallback ✅ | 5 | 4 | 5 | 5 | 19 | Specced in `SPEC.md`/`PHASE4.md`; deterministic HTML/CSS/GSAP compositions, native `SKILL.md` alignment, zero licensing cost. |
| Remotion | 4 | 4 | 4 | 3 | 15 | Requires React bundler/Chromium setup and commercial license above free tier. |
| FFmpeg-only `drawtext` / `filter_complex` | 2 | 5 | 2 | 2 | 11 | Poor typography, no CSS grid/flexbox/modern design tokens, cannot import `SKILL.md` CSS specs. |

---

## Phase 4: Stock & Live Visual Waterfall Sources

| Alternative | Fit | Perf | DX | Phase Fit | Total | Notes |
|---|---|---|---|---|---|---|
| Unsplash + Openverse + Playwright Live + HyperFrames ✅ | 5 | 4 | 5 | 5 | 19 | Zero-cost open-license waterfall with source attribution, live URL capture, and guaranteed non-blank synthetic fallback. |
| Pexels + Pixabay only | 3 | 4 | 4 | 3 | 14 | Misses live article/repo screenshots and custom typography motion graphics. |
| AI Image Generation per segment | 2 | 2 | 4 | 2 | 10 | High latency and per-image API cost before the Zero-Dollar Gate. |