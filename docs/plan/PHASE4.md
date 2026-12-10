# Phase 4: Design Style Lab, Line-by-Line Timeline Editor & Gated HeyGen Compositor

## Goal
Build the Design Style Learning module, interactive timestamped timeline with per-row custom clip uploads, and the Gate-locked HeyGen + FFmpeg compositor.

## Key Deliverables
- [x] **Design Style Learning Lab:** Import external `SKILL.md`/CSS/HyperFrames specs or extract reusable `style_skills` from reference video URLs (`POST /api/v1/styles/extract-from-video`), with ordered multi-style stacks per video and 6 seeded `claude-animate-skills`.
- [x] **Line-by-Line Timestamped Timeline Editor:** Responsive desktop split-view & mobile vertical stack displaying `start_ms - end_ms`, editable dialogue, visual preview, source badge, alternatives picker, and `POST /api/v1/jobs/{id}/segments/{line_index}/upload` (auto-crop `1080x960`, duration match, single-segment re-render).
- [x] **Gate-Locked HeyGen Client & FFmpeg Compositor:** HeyGen API structurally blocked until `stage == 'AVATAR_RENDERING'` + `explicit_approval`, non-repeating look shuffler across `heygen_look_pool`, and FFmpeg `1080x1920` split-screen compositor with center-seam kinetic subtitles, perceptual dither, and metadata stripping.
