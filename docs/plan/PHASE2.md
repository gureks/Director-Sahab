# Phase 2: Extensible Trend Tracker, Co-Dependent Ingestion & Script/Feedback Engine

## Goal
Build the customizable Feed/Connector manager, 3-mode Idea Intake hub with multi-creator selection, Delta-Proof scriptwriter, Instructional Feedback Compiler, and Trend/Outlier Analytics dashboards.

## Key Deliverables
- [x] **Env-Driven Prod Config (Commit 2.0):** `CORS_ORIGINS`, `ALLOWED_HOSTS`, `WEB_PORT`, `API_PORT`, `DOMAIN_NAME` strictly loaded from env.
- [x] **Feed & Connector Manager + Trend Analytics Dashboard (Commit 2.1):** `/api/v1/connectors` CRUD + pre-seeded feeds + `/connectors` UI with Scraped Signals & Scoring Audit (`shortlisted` vs `dropped` + `drop_reason`).
- [x] **3-Mode Idea Intake, Co-Dependent Fan-Out & Creator Outlier Dashboard (Commit 2.2):** `POST /api/v1/seeds/ingest` with mandatory 48h Delta-Proof fact-checking, N `ProductionJob` fan-out, `/intake` UI, and `/outliers` dashboard (Grouped, Individual Creator, and Individual Video Analyzed views across last 20 uploads).
- [x] **Delta-Proof Scriptwriter & Phonetic Normalizer (Commit 2.3):** `POST /api/v1/jobs/{id}/generate-script` producing 3 hook variants + body script with creator `phonetic_dictionary` normalization.
- [x] **Instructional Feedback Compiler (Commit 2.4):** `POST /api/v1/jobs/{id}/feedback` compiling directives into persistent creator settings/dictionaries and `feedback_events`.
