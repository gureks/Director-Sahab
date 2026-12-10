# Phase 3: Multi-View Gate Dashboard (Kanban, Table, Swipe Cards) & Local Voice Audition

## Goal
Deliver the complete mobile + desktop triage experience, local `VoiceStudio` audio synthesis, WhisperX millisecond alignment, and native asset download/share controls.

## Key Deliverables
- [ ] **Multi-View Gate Dashboard:** Synchronized Kanban Board (`Idea Inbox` -> `Published & Live`), Filterable Tabular View with bulk transitions, and 4-Directional Swipeable Card Deck (Framer Motion + Pointer Events: Right = Approve, Left = Reject + Reason Drawer, Up = Revise + Feedback Input Box, Down = Defer).
- [ ] **Deterministic State Machine & SSE Stream:** `POST /api/v1/jobs/{id}/transition` enforcing Zero-Dollar Gate locks + Server-Sent Events (`/api/v1/events`) for live worker progress.
- [ ] **Local VoiceStudio & WhisperX Worker:** ARQ worker calling `VOICESTUDIO_BASE_URL` (`:3900`) to synthesize 3 hook `.wav` files + body audio, uploading to MinIO/S3, and running `WhisperX` for millisecond `timeline_segments`.
- [ ] **Universal Download & Web Share API:** `GET /api/v1/assets/{storage_key}/download` with `Content-Disposition: attachment` and frontend `navigator.share({ files })` buttons on all audio/video/caption assets.
