# Phase 3: Multi-View Gate Dashboard (Kanban, Table, Swipe Cards) & Local Voice Audition

## Goal
Deliver the complete mobile + desktop triage experience, local `VoiceStudio` audio synthesis, WhisperX millisecond alignment, and native asset download/share controls.

## Key Deliverables
- [x] **Multi-View Gate Dashboard (`/pipeline`):** Synchronized Kanban Board (`Idea Inbox` -> `Published & Live`), Filterable Tabular View with bulk transitions, and 4-Directional Swipeable Card Deck (`framer-motion`: Right = Approve, Left = Reject + Reason Drawer, Up = Revise + Feedback Input Box, Down = Defer).
- [x] **Deterministic State Machine, Rollback & Memory (`api/app/routers/pipeline.py`, `memory_service.py`):** `POST /api/v1/pipeline/jobs/{id}/transition` enforcing Zero-Dollar Gate locks, `v1`/`v2` rollback, bulk transitions, creator preference memory, and SSE progress stream (`/api/v1/pipeline/events`).
- [x] **Local VoiceStudio & WhisperX/ASR Worker (`worker/audio/`):** `VoiceStudioClient` (`VOICESTUDIO_BASE_URL`) generating 3 hook `.wav` files + body audio with speed & phonetic overrides, plus `POST /transcribe` (`mode="accurate"`) / lazy `whisperx` millisecond alignment.
- [x] **Universal Download & Web Share API (`AssetActions.tsx`):** `GET /api/v1/pipeline/assets/{storage_key}/download` with `Content-Disposition: attachment` and frontend `navigator.share({ files })` controls.
