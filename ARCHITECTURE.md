# System Architecture & Deployment Topology

## 1. Event-Driven Orchestration (Why No Chat Agent Layer Is Needed)

Director Sahab deliberately replaces conversational agent loops (Hermes/Telegram) with a **Deterministic State-Machine + Task-Queue Orchestrator**:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        NEXT.JS 15 WEB & MOBILE STUDIO                       │
│   [Kanban View]   [Tabular View]   [Swipe Triage Deck]   [Timeline Editor]  │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ REST / SSE Live Progress Stream
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                        FASTAPI ORCHESTRATION ENGINE                         │
│  • Enforces Zero-Dollar Gate Locks & RBAC/Auth Guards                       │
│  • Co-Dependent Fan-Out (1 TopicSeed ➔ N Creator ProductionJobs)            │
│  • Instructional Feedback Compiler (Maps text ➔ Phonetics / Speed / Cuts)   │
│  • Stateless LLM Router (Logs exact input/output tokens & ₹ cost/call)      │
└──────────────────┬───────────────────────────────────────┬──────────────────┘
                   │ Enqueues Atomic Jobs                  │ Reads/Writes State
                   ▼                                       ▼
┌─────────────────────────────────────┐   ┌───────────────────────────────────┐
│        REDIS 7 + ARQ WORKERS        │   │       POSTGRESQL 16 + MINIO       │
│  1. Trend & Outlier Scraper (yt-dlp)│   │  • Relational State & Revisions   │
│  2. Local VoiceStudio Bridge (:3900)│   │  • S3-Compatible Media Storage    │
│  3. WhisperX Millisecond Aligner    │   │                                   │
│  4. Playwright + HyperFrames Render │   └───────────────────────────────────┘
│  5. HeyGen LipSync Client (Gated)   │
│  6. FFmpeg Anti-Hash Compositor     │
│  7. Multi-Platform Publisher & DMs  │
└─────────────────────────────────────┘
```

### How Automatic Gate Progression Works
1. **Intra-Stage Automation:** Once you approve a gate (e.g., clicking Approve or Swiping Right on `Script & Hook Review`), FastAPI transitions the job state and immediately pushes a job onto Redis. The ARQ worker executes all sub-steps automatically (phonetic normalization $\to$ `VoiceStudio` synthesis $\to$ S3 upload $\to$ WhisperX alignment) and streams progress back to the UI via Server-Sent Events (SSE).
2. **Inter-Stage Human Gates:** Execution pauses cleanly at human decision boundaries (`Script & Hook Review`, `Voice Audition`, `Storyboard & Visuals`) so zero paid HeyGen credits are ever spent without explicit visual sign-off.
3. **Stateless LLM Calls:** LLMs (Gemini / Claude) are invoked strictly as single-turn, schema-validated functions (`response_format=json_schema`) with zero multi-turn chat history carryover—reducing token usage by >90%.

---

## 2. Co-Dependent Multi-Creator Pipeline Execution

When multiple creator profiles (e.g., `@gurek.work` and `@artificial.gaurika`) are selected for a single topic:

```
                      [Topic Seed: GitHub Repo X]
                                   │
       ┌───────────────────────────┴───────────────────────────┐
       ▼ (Runs ONCE: Shared Extraction & Media Capture)        │
[Shared Asset Bundle]                                          │
 - Verified 48h Delta-Proof Facts                              │
 - Captured Live Webpage / GitHub Media                        │
       │                                                       │
       ├───────────────────────────┬───────────────────────────┘
       ▼                           ▼
[Job A: @gurek.work]        [Job B: @artificial.gaurika]
 - Pragmatic Script          - Curious High-Energy Script
 - Gurek Voice + 1.15x       - Gaurika Voice + 1.20x
 - Gurek Look #2             - Gaurika Look #4
 - Publish @ T+0 mins        - Publish @ T+52 mins (Jittered)
```

---

## 3. Modular Compose Strategy (Local M4 Dev $\to$ Multi-Cloud Prod)

All storage, queue, and TTS integrations rely on environment variables (`S3_ENDPOINT_URL`, `DATABASE_URL`, `REDIS_URL`, `VOICESTUDIO_BASE_URL`), enabling clean swaps across cloud providers using Compose overlays:

| Component | Local Dev (`docker-compose.dev.yml` on M4 OrbStack) | Production Cloud Options (`docker-compose.prod.yml`) |
| :--- | :--- | :--- |
| **`web` (Next.js 15)** | Local container on `:3000` with volume mount hot-reload | **Vercel** (zero-config Git deploy) or **Cloudflare Pages** or **GCP Cloud Run** |
| **`api` (FastAPI)** | Local container on `:8000` | **GCP Cloud Run**, **Render Web Service**, or **AWS ECS Fargate** |
| **`worker` (Media Engine)** | Local container sharing `/data/tmp` scratch volume | **GCP Compute Engine / Cloud Run Jobs**, **Render Background Worker**, or **AWS ECS** |
| **`voicestudio`** | Local `palashdeb/omnivoice-studio:stable` container (`:3900`) | Dedicated GPU/CPU VM container on **GCP / AWS / RunPod** via internal VPC URL |
| **`postgres` & `redis`** | Local `postgres:16-alpine` & `redis:7-alpine` containers | **Supabase / GCP Cloud SQL / Neon** + **Upstash Redis / Memorystore** |
| **`minio` (Object Store)** | Local `minio/minio` container (`:9000`) | **Cloudflare R2**, **AWS S3**, or **Google Cloud Storage (GCS)** (S3-compatible) |

---

## 4. Multi-Persona Anti-Shadowban & Cross-Posting Shield

When scaling across multiple personas and platforms, the Publisher & Compositor modules enforce four automated defenses:

1. **Perceptual Hash & Acoustic Jitter (FFmpeg Post-Pass):**
   * Even when two personas cover the same topic or cross-post to Reels and Shorts, FFmpeg injects imperceptible spatio-temporal dither (`noise=c1s=2:c0f=u`), micro-color shifts (`eq=contrast=1.01:saturation=1.02`), `0.2%` audio sample-rate jitter, and strips all C2PA/encoder headers (`-map_metadata -1`) so platform perceptual hashes never collide.
2. **Cross-Persona Topic Collision Lock:**
   * Before scheduling, the Publisher checks `publish_schedules` across all creators in the workspace. If Persona A published on a `topic_seed_id`, Persona B is automatically held for a configurable cooldown window (default: `48 hours`) or forced onto a distinct angle.
3. **Staggered Release Jitter:**
   * Batch-approved videos are never dispatched simultaneously. The scheduler injects Gaussian random delays (`+35 to +90 minutes`) between channels and platforms.
4. **Credential & Network Isolation:**
   * Each creator profile stores isolated OAuth tokens and optional per-creator outbound HTTP/SOCKS5 proxy routing (`creators.proxy_config`) for social API calls.