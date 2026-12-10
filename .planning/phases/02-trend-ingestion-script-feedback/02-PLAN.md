# Phase 2 Execution Plan (Modular Commits)

> **Rule:** Execute sequentially across 4 modular commits (`LOG -> RESEARCH -> PLAN -> ASK -> CODE -> VERIFY -> COMMIT -> PUSH` per `AGENTS.md`).

## Commit 2.1 — Feed & Connector Manager
- **Backend (`api/`):**
  - `app/schemas/connector.py`: Pydantic schemas for `FeedConnector` (`rss`, `google_trends`, `github_trending`, `hacker_news`, `reddit`, `webhook`).
  - `app/services/connectors.py`: Extensible adapter registry (`fetch_connector_items`) using `feedparser` + `httpx`.
  - `app/api/v1/connectors.py`: `GET`, `POST`, `PATCH`, `DELETE`, `POST /{id}/poll` endpoints scoped by `workspace_id`.
- **Frontend (`web/`):**
  - `src/app/connectors/page.tsx` + `src/components/ConnectorsClient.tsx`: Add/toggle/poll connectors UI; enable `Trend Connectors` in `SidebarNav.tsx`.
- **Tests:** `api/tests/test_connectors.py` (mocked HTTP/RSS responses), `web/` vitest.

## Commit 2.2 — 3-Mode Idea Intake & Co-Dependent Multi-Creator Fan-Out
- **Backend (`api/` & `worker/`):**
  - `app/schemas/seed.py`: `SeedIngestRequest` (`source_type`, `url`, `raw_text`, `creator_ids[]`), `OutlierAnalyzeRequest`.
  - `app/services/ingestion.py`: Shared upstream extraction (`trafilatura` / `yt-dlp` metadata + 48h Delta-Proof fact-check via `invoke_stateless_llm`) running **once** per `TopicSeed`, then fanning out into N `ProductionJob` rows (1 per selected creator).
  - `app/api/v1/seeds.py`: `POST /api/v1/seeds/ingest`, `POST /api/v1/seeds/outliers`, `GET /api/v1/jobs`.
- **Frontend (`web/`):**
  - `src/app/intake/page.tsx` + `src/components/IntakeClient.tsx`: 3-mode intake tabs (`Direct Link Remix`, `Creator Outlier Analyzer`, `Trend Radar`) with multi-creator checkbox selector; enable `Idea Intake` in `SidebarNav.tsx`.
- **Tests:** `api/tests/test_ingestion.py` (verifies 1 `TopicSeed` -> N `ProductionJob`s and 1 upstream LLM call).

## Commit 2.3 — Delta-Proof Scriptwriter & Phonetic Normalizer
- **Backend (`api/`):**
  - `app/services/scriptwriter.py`: Stateless LLM script generator producing 3 distinct 3-second hook variants + body text, plus deterministic phonetic normalizer applying `creator.phonetic_dictionary` (`NVIDIA` -> `en·vi·dee·aa`).
  - `app/api/v1/scripts.py`: `POST /api/v1/jobs/{id}/generate-script`, `GET /api/v1/jobs/{id}/revisions`.
- **Tests:** `api/tests/test_scriptwriter.py`.

## Commit 2.4 — Instructional Feedback Compiler
- **Backend (`api/`):**
  - `app/schemas/feedback.py`: `FeedbackDirectiveSchema` (`SET_SPEECH_RATE`, `UPSERT_PHONETIC_RULE`, `REPLACE_SEGMENT_VISUAL`, `REWRITE_LINE`).
  - `app/services/feedback_compiler.py`: Stateless LLM classifier mapping natural language into deterministic mutations (`creators.phonetic_dictionary`, `creators.default_speech_rate`, `production_jobs.speech_rate_override`, `active_revision` increment, `feedback_events` log) and returning `rerun_from_stage`.
  - `app/api/v1/feedback.py`: `POST /api/v1/jobs/{id}/feedback`, `GET /api/v1/jobs/{id}/feedback`.
- **Tests:** `api/tests/test_feedback_compiler.py`.
