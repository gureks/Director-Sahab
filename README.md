# Director Sahab Studio

**Director Sahab Studio** is a containerized, human-gated short-form video production harness and multi-channel publishing platform. Built to run locally on macOS Apple Silicon (OrbStack) and deploy modularly across Vercel, Render, GCP, AWS, or Cloudflare, it turns trending tech signals and viral creator formats into finished 9:16 vertical videos across multiple creator personas—without conversational token bloat.

---

## Core Capabilities

1. **Co-Dependent Multi-Creator Fan-Out:** Select multiple creator profiles (e.g., `@gurek.work` and `@artificial.gaurika`) for a single topic seed. Shared upstream steps (trend ingestion, fact verification, primary source media capture) execute **once** and fan out into persona-specific scripts, voice clones, and avatar renders—cutting compute and API costs by ~40%.
2. **Zero-Dollar HITL Gates:** Paid external APIs (HeyGen) are strictly locked behind human approval gates via Kanban, Tabular, or mobile-first Swipeable Card triage views.
3. **Instructional Feedback Compiler:** Natural-language feedback (e.g., *"change speed to 1.2x"*, *"pronounce NVIDIA as en·vi·dee·aa"*, *"swap clip 3"*) compiles deterministically into audio DSP parameters, phonetic dictionary patches, or single-line timeline re-renders—and updates the creator's persistent style memory.
4. **Line-by-Line Timestamped Timeline:** Every spoken sentence is bound to exact millisecond timestamps via WhisperX, allowing per-row custom clip uploads or visual overrides on both web and mobile.
5. **Native Asset Portability & Sharing:** One-click direct file download (`.mp4`, `.wav`, `.json`, `.srt`) and OS-native Web Share API (`navigator.share`) support on every intermediate and final media asset.
6. **Built-In Publisher & Anti-Shadowban Shield:** Replaces external scheduling and DM tools (Postiz, ManyChat) with multi-platform outro packaging, Comment-to-DM webhooks, staggered release jitter, perceptual hash/acoustic dither, and post-publish webhook connectors (such as `outside.news`).

---

## Directory Structure

```text
director-sahab/
├── README.md                    # Project overview, local quickstart & human pre-flight checklist
├── PRD.md                       # Product vision, user journeys, functional requirements & UX flows
├── SPEC.md                      # Database schemas, state machine rules, API contracts & feedback compiler
├── ARCHITECTURE.md              # Container topology, orchestration engine, cloud portability & anti-shadowban design
├── INIT_PROMPT.md               # Copy-paste initiating prompt & GSD phase handoff guide for Antigravity
├── docker-compose.yml           # Base container definitions
├── docker-compose.dev.yml       # Local macOS M4 OrbStack overrides (hot-reload, local MinIO, VoiceStudio)
├── docker-compose.prod.yml      # Cloud production overrides (external managed DB/S3/Redis, worker scaling)
├── .env.example                 # Environment variable contract
├── web/                         # Next.js 15 App Router (Tailwind CSS + shadcn/ui + Auth.js)
├── api/                         # FastAPI backend, state machine, feedback compiler & webhooks
└── worker/                      # ARQ async workers (yt-dlp, WhisperX, Playwright, HyperFrames, FFmpeg)
```

---

## Quickstart (Local OrbStack on macOS M4)

1. **Clone & Configure Environment:**
```bash
cp .env.example .env
# Populate ADMIN_EMAIL, ADMIN_PASSWORD, GEMINI_API_KEY, and HEYGEN_API_KEY
```
2. **Launch Development Stack:**
```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```
3. **Access Local Services:**
* **Director Studio UI:** `http://localhost:3000`
* **FastAPI OpenAPI Docs:** `http://localhost:8000/docs`
* **Local VoiceStudio UI:** `http://localhost:3900`
* **MinIO Object Storage Console:** `http://localhost:9001`

---

## Human Pre-Flight Checklist (Non-Code Prerequisites)

Complete the following external setups outside of Antigravity development:

### 1. VoiceStudio Voice Cloning (Local Container)
- [ ] Start the `voicestudio` container (`http://localhost:3900`).
- [ ] Upload a clean 15–30 second studio microphone recording for each creator persona (e.g., Gurek male voice, Gaurika female voice).
- [ ] Copy the generated `voice_id` strings into the **Creator Persona Studio** UI inside Director Sahab.

### 2. HeyGen Avatar Look Pools
- [ ] Record or upload **4 distinct studio looks** per creator persona (e.g., different outfits/lighting behind a podcast mic) inside your HeyGen account.
- [ ] Record the exact `avatar_id` strings for all looks and register them under each Creator Profile in the dashboard.
- [ ] Confirm your HeyGen API key or OAuth MCP connection is funded and active.

### 3. LLM API Credentials
- [ ] Generate a Google AI Studio API key (`GEMINI_API_KEY`) or Anthropic key (`ANTHROPIC_API_KEY`) for stateless JSON tasks (scriptwriting, Delta-Proof research, instructional feedback parsing, and style extraction).

### 4. Social Publishing & Webhook Credentials (Phase 5)
- [ ] **Instagram / Meta:** Convert target accounts to Professional/Creator, link to Facebook Pages, register a Meta Business App with `instagram_basic`, `instagram_content_publish`, and `instagram_manage_messages` permissions, and generate System User Access Tokens.
- [ ] **YouTube:** Create a Google Cloud Console project, enable **YouTube Data API v3**, configure OAuth 2.0 credentials, and authorize target channels.
- [ ] **External Post-Publish Endpoints:** Prepare target webhook URLs and bearer secrets (e.g., `outside.news` ingestion endpoint) for automated post-publish syndication.