# Phase 2: Extensible Trend Tracker, Co-Dependent Ingestion & Script/Feedback Engine

## Goal
Build the customizable Feed/Connector manager, 3-mode Idea Intake hub with multi-creator selection, Delta-Proof scriptwriter, and Instructional Feedback Compiler.

## Key Deliverables
- [ ] **Feed & Connector Manager:** `/api/v1/connectors` CRUD + adapters for RSS/Atom, Google Trends, GitHub Trending, Hacker News, Reddit JSON, and custom webhooks, plus UI manager.
- [ ] **3-Mode Idea Intake Hub & Co-Dependent Fan-Out:** `POST /api/v1/seeds/ingest` supporting Direct Link Remix, Creator Outlier Analyzer (`>= 3x` median views), and Automated Trend Radar. Runs shared extraction, 48h Delta-Proof fact-check, and primary media capture once per `TopicSeed`, then fans out into `ProductionJobs` per selected creator.
- [ ] **Delta-Proof Scriptwriter & Phonetic Normalizer:** Stateless LLM script generator producing 3 distinct 3-second hook variants + body display/phonetic text using creator voice prompt and phonetic dictionary.
- [ ] **Instructional Feedback Compiler:** `POST /api/v1/jobs/{id}/feedback` classifying natural-language feedback into `FeedbackDirectiveSchema` (`SET_SPEECH_RATE`, `UPSERT_PHONETIC_RULE`, `REPLACE_SEGMENT_VISUAL`, etc.), updating creator settings/dictionaries, incrementing `active_revision`, and enqueuing targeted re-runs.
