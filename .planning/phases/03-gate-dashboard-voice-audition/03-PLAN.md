# Phase 3 Execution Plan (`/swarm` Multi-Worker with Strict File Boundaries)

## Goal
Deliver the complete mobile + desktop triage experience, local `VoiceStudio` audio synthesis, `WhisperX` millisecond alignment, and native asset download/share controls.

## Swarm Worker Assignments & File Boundaries

1. **`@api-pipeline`** (owns `api/app/routers/pipeline.py`, `api/app/services/memory_service.py`, registered in `api/app/main.py`):
   - Deterministic state machine gate transition endpoints (`POST /api/v1/pipeline/jobs/{id}/transition`) enforcing Zero-Dollar Gate locks (HeyGen unreachable prior to `AVATAR_RENDERING`).
   - Versioned state rollback (`v1`/`v2` via `active_revision` + `script_revisions`) and bulk transitions (`POST /api/v1/pipeline/jobs/bulk-transition`).
   - Self-learning preference memory persistence (`memory_service.py`) aggregating `feedback_events` per creator.
   - Universal asset download (`GET /api/v1/pipeline/assets/{storage_key:path}/download` with `Content-Disposition: attachment`) + SSE progress stream (`GET /api/v1/pipeline/events`).

2. **`@audio-worker`** (owns `worker/audio/`, `worker/tests/test_audio.py`, wired into `worker/app/worker.py`):
   - `VoiceStudio` HTTP client (`VOICESTUDIO_BASE_URL`, `OMNIVOICE_API_KEY`) generating 3 hook `.wav` files + body audio with speed (`default_speech_rate` / `speech_rate_override`) and phonetic pronunciation overrides.
   - `WhisperX` millisecond word/sentence aligner (`align_audio_to_segments`) outputting `start_ms` / `end_ms` `timeline_segments` (with clean mockable boundary for unit tests).
   - S3/MinIO upload helper storing artifacts under deterministic keys.

3. **`@ui-views`** (owns `web/src/components/pipeline/`, `web/src/app/(dashboard)/pipeline/`):
   - Synchronized **Human-Readable Kanban Board** (`Idea Inbox` -> `Script & Hook Review` -> `Voice Audition` -> `Storyboard & Visuals` -> `Avatar Rendering` -> `Ready to Publish` -> `Published & Live`) with Creator badges, `₹` token burn pills, and `Revision N` tags.
   - **Filterable Tabular View** with creator/stage filters and bulk status transitions.
   - **4-Directional Swipeable Card Deck** (`framer-motion`: Right = Approve, Left = Reject + Reason Drawer, Up = Revise + Feedback Input Box, Down = Defer) updating creator self-learning memory.
   - **Universal Download & Web Share API (`navigator.share({ files })`)** buttons on audio/video assets.

4. **`@verifier`** (runs after workers finish):
   - Runs `api/` pytest, `worker/` pytest, `web/` vitest + `next build`, and Playwright mobile (`390x844`) + desktop Kanban/Swipe verification against live stack.
