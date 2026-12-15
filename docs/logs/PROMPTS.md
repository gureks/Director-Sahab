# Prompt Log

## P-001
- **Date/Time (IST):** 2026-12-10 16:31 IST
- **Phase / Type:** Initialization & Phase 1 / Project Setup + Planning + Sequential Execution
- **Prompt:**
> We are building "Director Sahab Studio" — a modular, containerized web application and short-form video production harness designed to run locally on macOS M4 (OrbStack) via Docker Compose and deploy cleanly across Vercel, Render, GCP, AWS, or Cloudflare.
>
> Read docs/PRD.md, docs/SPEC.md, and docs/ARCHITECTURE.md completely before initializing `.planning/SPEC.md`, `.planning/ROADMAP.md`, and `.planning/STATE.md`.
> 1. Install GSD in current directory (where README.md, PRD.md, SPEC.md, ARCHITECTURE.md, INIT_PROMPT.md, and AGENTS.md sit).
> 2. Run /new-project and feed INIT_PROMPT.md so GSD locks SPEC.md and generates docs/plan/PHASE1.md through PHASE5.md.
> 3. Execute Phase 1 sequentially (/plan 1 to answer Stage 3 questions to /execute 1). Do notparallelize P hase 1 because Docker Compose, Postgres schemas, and Auth middleware form the shared foundation every later worker depends on.
> 4. Once Phase 1 is committed, ask me instructions for the next phase.
> 5. Keep AGENTS.md and all other docs updated with the instructional prompts.

- **Outputs:**
  - Initialized `.planning/` (`SPEC.md`, `PROJECT.md`, `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md`, `config.json`) with sequential Phase 1 config.
  - Generated `docs/plan/PHASE1.md`..`PHASE5.md`, `docs/research/FRAMEWORKS.md`, `docs/logs/DECISIONS.md`, `docs/logs/PROGRESS.md`.
  - Implemented Phase 1: `docker-compose.yml`, `docker-compose.dev.yml`, `docker-compose.prod.yml`, `.env.example`, `api/` (13 SQLAlchemy models, Alembic migration + RLS, JWT auth, `llm_client.py`, `/creators`, `/ledger`, 5 pytest tests @ 93% coverage), `worker/` (ARQ skeleton, 1 pytest test), `web/` (Next.js 15, Auth.js v5, `/login`, `/creators`, `/ledger`, Topbar `₹` pill, 4 vitest tests + production build).
- **Decisions Triggered:** `DEC-001` (`gemini-2.5-flash` + `USD_TO_INR_RATE=85.0`), `DEC-002` (admin + starter creators seeded), `DEC-003` (`1..N` HeyGen looks with "4 looks recommended" badge).

## P-002
- **Date/Time (IST):** 2026-12-10 17:07 IST
- **Phase / Type:** Phase 1 Refinement & Live Bring-Up / Cost Calculation + Local Runtime Verification
- **Prompt:**
> USD to INR rate is 92.69. Make sure it uses current rate instead of arbitary number OR just keep it in USD. The calculation needs to take care of the hheygen costs as well. Run the project and provide me the demo test links. I've setup the .env variables for all the values I had available. No anthropic key, won't be using that, might use openrouter later if gemini expires.

- **Outputs:**
  - Added `api/app/services/cost_ledger.py` with live USD->INR FX rate (6h cache via `open.er-api.com`, fallback `USD_TO_INR_RATE=92.69`) and HeyGen render cost logging (`log_heygen_cost`).
  - Updated `/api/v1/ledger/summary` and `/ledger` UI to show `total_cost_inr`, `total_cost_usd`, `llm_cost_inr`, `heygen_cost_inr`, and `fx_rate_used`.
  - Replaced `ANTHROPIC_API_KEY` with optional `OPENROUTER_API_KEY` in `config.py`, `docker-compose.yml`, `.env.example`.
  - Fixed `docker-compose.dev.yml` for M4 OrbStack (`pgsty/minio`, `pgsty/mc`, `platform: linux/amd64` for `voicestudio`, non-conflicting Postgres port `5433`, configurable `WEB_PORT`), and started the live stack (`web` on `:3001`, `api` on `:8000`, `minio` on `:9000/:9001`).
- **Decisions Triggered:** Live FX rate with `92.69` fallback + USD dual display + HeyGen cost tracking in `token_usage_logs`.

## P-003
- **Date/Time (IST):** 2026-12-10 17:31 IST
- **Phase / Type:** Phase 1 Bugfix & UX Upgrade + Phase 2 Initiation
- **Prompt:**
> 1. Debug - saving a persona gives CORS and 400 error.
> 2. The voicestudio app is running locally already, if needed use that instead of dockerized one. If docker is required then run and test it again.
> 3. Use system ui theme as default theme either light/dark.
> 4. Use sidebar navigation drawer instead of top header nav with proper categorized pages, even show internal subpages submenu on hover.
>
> For phase 2 - follow the instructions in AGENTS.md and frameworks established by GSD. Setup and Use Context7 MCP to get latest documentation wherever needed. Strictly follow the instructions and do modular commits instead of whole phase.

- **Outputs:**
  - Fixed CORS `400 Bad Request` on `OPTIONS` preflight for `:3001` (`api/app/core/config.py`, `api/app/main.py`, regression test in `test_creators.py`).
  - Configured `VOICESTUDIO_BASE_URL` to `http://host.docker.internal:3900` by default (using the native macOS VoiceStudio app) and gated Dockerized VoiceStudio behind `--profile docker-voicestudio`.
  - Replaced hardcoded dark mode with system `prefers-color-scheme` light/dark theme (`globals.css`, `layout.tsx`).
  - Replaced top header nav with responsive categorized `SidebarNav` + `AppShell` featuring hover subpage submenus.
  - Completed Phase 2 Stage 1 Research (Context7 + `FRAMEWORKS.md`) and Stage 2 modular plan (`02-PLAN.md`), and surfaced Phase 2 Stage 3 questions.
- **Decisions Triggered:** Pending Phase 2 Stage 3 answers.

## P-004
- **Date/Time (IST):** 2026-12-10 17:43 IST
- **Phase / Type:** Phase 2 Execution (Modular Commits 2.0–2.4)
- **Prompt:**
> 1. Add CORS_ORIGINS, Allowed hosts, web port, and domain name setups in env variables. Strictly use them from there, don't hardcode anything which might give issue during prod deployment.
> 2. Going forward always provide me a list of UAT check at the end of every response. UAT pass gate will setup the ground for next phases development.
> 3. Decisions required -
> 3.1. Creator Outlier - Last 20 uploads
> 3.2. Default seeded connectors - yes pre-seed few connectors.
> 3.3. 48-hour delta-proof - yes. everything goes through a fact checking layer.
> 4. The trend connectors should also have a dashboard screen that shows what all has been scrapped or read and show scoring of each, which was shortlist for video, which was dropped and why, some other metriccs for better understanding of the scrapped data.
> 5. Just like trends, creator outlier should also have a dashboard screen - grouped view, individual creator view, individual video analyzed view, and so on about what was shortlisted, summaries for each video which was dropped and why, some other relevant metrics calculated for better understanding of the analyzed data.

- **Outputs:**
  - Commit 2.0 (`f9bf0f0`): Strictly env-driven `CORS_ORIGINS`, `ALLOWED_HOSTS`, `WEB_PORT`, `API_PORT`, `DOMAIN_NAME` + `TrustedHostMiddleware`.
  - Commit 2.1 (`184847b`): `0002_trend_and_outlier_tables.py`, pre-seeded connectors, `/api/v1/connectors` + `/connectors` Trend Scraping & Scoring Dashboard.
  - Commit 2.2 (`e3c9795`): `/api/v1/seeds/ingest` (48h Delta-Proof + multi-creator fan-out), `/api/v1/outliers/analyze` (20-upload `yt-dlp`), `/intake` UI, and `/outliers` Grouped/Creator/Video Analytics Dashboard.
  - Commit 2.3 (`dcc7ad0`): `POST /api/v1/jobs/{id}/generate-script` (3 hooks + phonetic normalizer).
  - Commit 2.4: `POST /api/v1/jobs/{id}/feedback` Instructional Feedback Compiler + UAT checklist.
- **Decisions Triggered:** `DEC-004`, `DEC-005`, `DEC-006`, `DEC-007`.

## P-005
- **Date/Time (IST):** 2026-12-10 18:11 IST
- **Phase / Type:** Phase 2 UAT Fixes & UX Upgrades
- **Prompt:**
> 1. Analyze gives 400 on instagram URL provided. No visibility of what youtube shorts are being processes, it instantly showed 3 uploads analyzed with 0 scores for each and dropped for everything. No proper tracking or visibility. Every score calculation just says 0.
> 2. The creator outlier dashboard is just one page scroll view, it should have proper progressive disclosure implemented based on grouped view, individual view, individual video naalysis etc. Decide the proper UX for approaching this - Maybe using right side overlay drawer for individual video clicked, or something else around it.
> 3. Idea intake does start out a new active job when remixed from trend connector, stuck at script review mode; i think that was expected behaviour.
> 4. On direct link remix, it showed ingesting but then showed 0 verified updates or changes. I think that was expected behaviour. Please check if web_search is available with gemini API. Also show live status of each stage of the job.
> 5. No view currently available for individual jobs to be seen after idea intake fans out a new job.
> 6. After the above changes are verified and implemented, pass the UAT.

- **Outputs:**
  - Fixed `yt-dlp` YouTube channel/Shorts tab resolution & per-video view_count enrichment + informative Instagram error + `processing_steps` trace (`api/app/services/outliers.py`).
  - Enabled Gemini `google_search` grounding in `invoke_stateless_llm` + `run_delta_proof_fact_check` (`api/app/services/llm_client.py`, `api/app/services/ingestion.py`).
  - Added `GET /api/v1/seeds/jobs/{job_id}` and `/jobs/[id]` Individual Job Detail View with live 7-stage pipeline stepper, 48h Delta-Proof card, 3-hook script generator, and feedback compiler.
  - Refactored `/outliers` into 3-level Progressive Disclosure UX (Grouped View -> Individual Creator View -> Right-Side Overlay Drawer for Individual Video).
- **Decisions Triggered:** Progressive disclosure with right-side slide-over drawer for individual video analysis; `/jobs/[id]` detail page for fanned-out jobs.

## P-006
- **Date/Time (IST):** 2026-12-10 18:28 IST
- **Phase / Type:** Phase 3 Initiation (`/swarm`) + LLM Model Env Config
- **Prompt:**
> UAT passed. Use gemini-3.5-flash instead of gemini-2.5-flash. Use 2.5 as a fallback. This should be configured via env file itself.
> /swarm Execute Phase 3 per docs/plan/PHASE3.md and AGENTS.md.
> Follow Stage 0 LOG → Stage 1 RESEARCH → Stage 2 PLAN → Stage 3 ASK first.
> After Stage 3 approval, spawn 3 workers + 1 verifier with strict file boundaries...

- **Outputs:**
  - Configured `DEFAULT_LLM_MODEL=gemini-3.5-flash` + `FALLBACK_LLM_MODEL=gemini-2.5-flash` via env.
  - `@audio-worker` (`de66bdc`): `VoiceStudioClient`, speed/phonetic overrides, `POST /transcribe` (`mode="accurate"`) + lazy `whisperx` aligner, 7/7 worker pytest passed.
  - `@api-pipeline` (`661c990`): `pipeline.py` (transitions, Zero-Dollar Gate, `v1`/`v2` rollback, bulk transitions, asset download, SSE) + `memory_service.py`, 18/18 api pytest passed.
  - `@ui-views` (`175ebaf`): `/pipeline` Kanban, Tabular, 4-way Framer Motion Swipe Deck, and `AssetActions`, 12/12 vitest passed + `next build` clean.
  - `@verifier`: Playwright desktop (`1280x800`) + mobile (`390x844`) verified with 0 console/page/5xx errors.
- **Decisions Triggered:** `DEC-008`, `DEC-009`, `DEC-010`.

## P-007
- **Date/Time (IST):** 2026-12-10 19:04 IST
- **Phase / Type:** Phase 3 UAT Feedback & Workflow Automation Upgrade
- **Prompt:**
> 1. Analyze currently returns 400 on instagram channel links. How to resolve that?
> 2. Analyze is able to extract youtube channels, but is showing 0 shorts found, and starts extracting full length videos instead? Our focus is completely on shorts. Also, how are we analyzing the short, just by view metrics or by semantic analysis? If by semantic analysis, are we downloading the video? if yes why not just embe it in the sidebar and make it playable there. For future plans, can we assess the top comments as well? If we are not currently doing this, then add it to backlogs for later phase developments.
> 3. Seed jobs API sems to be working as expected. The individual job detail view also seems accurate. 3 hook script generation also works as expected. Hope that it takes account for the user persona and tone defined.
> 4. Individual jobs page doesn't have any approve hook scripts button, or edit job details button.
> 5. Once idea generation starts, it should directly across all steps one by one in the background to voice audition. Where the user can listen to all generated hooks and approve any particular one, along with the complete script. When any one hook is approved, it automatically marks the status in every step, and moves to next step. HITL Gate should only be there for after Voice step, where hooks are approved.
> 6. The factchecking and fanning out in idea intake should run automatically in the background. Irrespective of where the idea remix was triggered from. It'd be better if instead of redirecting to idea intake page from creator or trend boards, the remix could be fanned directly from there itself with user inputs in form of cursor modal popping out right over the button.
> 7. There should be a notifications drawer or realtime toast updates with success or error messages for any of the background tasks when a status is updated for any of the jobs.
> 8. Kanban and tabular view work as expected, apart from the feedbacks shared above. Swipe deck will be tested once above feedbacks are incorporated. Swipe deck should show what the user is to approve or reject within the card itself, in a collapsible or embed manner.

- **Outputs:**
  - Fixed YouTube Shorts-only extraction (`_type == "playlist"` tab check + `duration <= 90`/`/shorts/` filter, `embed_url` returned) & added `YTDLP_COOKIES_FILE` support for Instagram (`outliers.py`, `config.py`).
  - Added `auto_pipeline.py` background runner (`IDEA_INBOX` -> `SCRIPT_REVIEW` -> VoiceStudio 3-hook `.wav` synthesis -> `VOICE_AUDITION`) + `/api/v1/pipeline/notifications/stream` SSE + `PATCH /jobs/{id}` & `POST /jobs/{id}/approve-hook`.
  - Added `/api/events` SSE proxy, `NotificationsProvider` (realtime toasts + Bell drawer), `InlineRemixModal` on `/connectors` & `/outliers`, playable Shorts `<iframe>` in Outliers drawer, Edit/Approve Hook buttons on `/jobs/[id]`, and collapsible in-card Hook/Script preview in `SwipeDeck`.
  - Added `docs/plan/BACKLOG.md` (`BL-001` Top Comments Mining, `BL-002` IG Cookie Vault).
- **Decisions Triggered:** HITL gate positioned at Voice Audition (`approve-hook`); inline background remix modals without page redirects.

## P-008
- **Date/Time (IST):** 2026-12-10 19:42 IST
- **Phase / Type:** Phase 3 Deep Polish, Reliability, Auto-Pipeline & UX Fixes
- **Prompt:**
> 1. On clicking approved hook, it approves hook for all the other revisions as well. When done, it should move to next job in queue.
> 2. Currently I can't view the generated audio files anywhere. Their current status should be published in the individual job page. The jobs move through the steps, but generated audio files are not visible. Also for gaurika it should essentially throw an error cause of bad configuration voice id. Even when the player is visible, the audio is not loaded.
> 3. Job cards in all the views should tell the current action expected of the job queue, and show the media assets with count if generated.
> 4. The sidebar core navigation should be collapsible.
> 5. Currently all existing jobs seem to be stuck in script & hook review; even when script has not been generated at all. As per the previous instruction of moving all jobs automatically across all steps till voice hook approval should proceed automatically, but it's not.
> 6. Creator Analyze should have a "reanlyze" or "poll again" button in creator tab, which analyzes non-overlapping new videos and appends them. Again, all this should happen in the background. It should have a similar behaviour to what trend currently has. Also for future phases, we should do a semantic script analysis as well to extract the hook framework and attention scoring and average viewer attention time , along with comments analysis in side drawer itself.
> 7. Trend connectors should have a filter by source button and sorting enabled for all table columns. In later phase, we should also add automatic connectors for certain keywords for X trends, Google Search trends, Youtube trends, Linkedin as well. The drop reason currently shows just the score, it should show the reason for low score as well.
> 8. In individual job page, the top CTA seems to be stuck at "Generate 3-hook script". The next action should ideally be in the CTA. The next action in process, and next user action should be visible across all job views in tables kanban cards and individually.
> 9. The background notification drawer works as expected, but it clears once viewed. It should have notifications there unless a manual clear is pressesd. Also it can differentiate between viewed and unread notification via colored highlight or categorization.
> 10. Idea remix, in hook analysis page currently doesn't factor in the hook framework and other parameters from the already selected hook from the job for remixing, it just proceeds with the base idea in some generic way. This needs to be fixed. Also each revision should be clearly distinguishable in the UI, not just in the revision count, but by the parameters as well, such as hook framework, attention scoring, etc.
> 11. The background parallel workers should have a max limit allowed for number of workers, configured via env. It should also have a exponential fallback retry, and timeout declared as well.
> 12. Check the logs and figure out why it crashed. Swipe card to be checked.

- **Outputs:**
  - Fixed QueuePool crash (`QueuePool limit of size 5 overflow 10 reached`) by decoding JWT in SSE endpoints without pinning DB connections + 15s keepalive heartbeats.
  - Added `MAX_PARALLEL_WORKERS`, `WORKER_RETRY_ATTEMPTS`, `WORKER_TIMEOUT_SECS` semaphore/backoff/timeout in `auto_pipeline.py`, VoiceStudio error surfacing (`audio_status`/`audio_error`), `POST /jobs/{id}/auto-advance`, `next_job_id` + revision-wide approval on `approve-hook`, `hook_framework` + `attention_score` in `scriptwriter.py`, detailed low-score `drop_reason` in `connectors.py`, and `POST /outliers/{id}/reanalyze`.
  - Added `/api/assets/[...key]` audio proxy, collapsible `SidebarNav`, persistent `NotificationsProvider` (unread/read highlight + manual Clear), dynamic CTAs + next-action + asset counts across Kanban/Table/Swipe/`/jobs/[id]`, `ConnectorsClient` source filter + sorting, and `OutliersClient` Poll Again button.
  - Added `BL-003` & `BL-004` to `docs/plan/BACKLOG.md`.
- **Decisions Triggered:** Stateless JWT auth on SSE streams; localStorage-persisted notifications with manual clear.

## P-009
- **Date/Time (IST):** 2026-12-10 20:25 IST
- **Phase / Type:** Phase 3 Final UAT Polish, VoiceStudio Fix, Anomaly Recovery & UI Alignment
- **Prompt:**
> 1. There should be a delete job option as well. OR a rejected bucket. visible across all views, table, kanban, individual, and swipe cards.
> 2. Clicking on approve hook on any individual job page, it gives a toast and redirects to next job. It should stay on the same job with the status update visible.
> 3. When I said "The next action should ideally be in the CTA. The next action in process, and next user action should be visible across all job views in tables kanban cards and individually. " I meant not the phase of video generation, rather the background running task is at which sub-step.
> 4. In docs/examples, I've added to persona guidelines for both creators. I think user should be able to set features extract from these in the edit/add creators mode, so that creator voice and tone can be established in greater depth for script generation. If not now, then do this in next phase.
> 5. VoiceStudio Audio Status: error (0 files) VoiceStudio body failed after 3 attempts: for job ID - 37b79b18-db36-47af-b8eb-185763fbf173. Please debug and fix permenantly. Ideally hook shouldn't be approved before audio is generated, the script should be visible, but hook approve button should be disabled, and status should show "generating audio"
> 6. Can we have a view of background running tasks in detail in the individual jobs section? Make sure progressive disclosure is applied, using side drawer or on-click.
> 7. In Creator outlier analysis, there should be an option to delete creator. Also polling again should update the metrics of already existing videos.
> 8. Just like trend analysis - give Total Scraped, Shortlisted, Dropped, Avg Relevance Score for Creator Analysis as well.
> 9. Creator Analysis and Trend Analysis should ideally view and work exactly the same on the frontend for the user.
> 10. For old existing jobs created in previous development phases, I was able to move the job to audio generation step, even when the script was not generated. How to handle this? If this case happens, should we detect the anamoly and move it back to the step it was missing and retry in background from there?
> 11. Apart from the primary color, use surface colors, accent colors, tags, pills, and other meaningful colors to build a stronger cognitive understanding of the UI, and better UX.

- **Outputs:**
  - Fixed VoiceStudio synthesis (`POST /generate` -> `GET /audio/{audio_path}` real `.wav` download + `300s` timeout), added `artifacts.current_substep`, `artifacts.task_logs`, anomaly recovery when script is missing, and `DELETE /jobs/{id}` & `DELETE /outliers/{id}` + re-poll metric updates.
  - Updated `/jobs/[id]` to stay on the same job on hook approval, disable Approve Hook while `audio_status !== "ready"` ("Generating audio..."), and added a Right-Side Background Task Sub-Steps Drawer.
  - Added `ARCHIVED_REJECTED` Kanban bucket, Delete Job across Kanban/Tabular/Swipe/`/jobs/[id]`, rich semantic Badge colors, unified Outliers/Trends 4-card KPIs & sorting, and `BL-005` (`docs/examples/` persona extractor) in `docs/plan/BACKLOG.md`.
- **Decisions Triggered:** Stay on same job on hook approval; disable hook approval until audio is ready; anomaly auto-recovery from missing script stage.

## P-010
- **Date/Time (IST):** 2026-12-10 21:25 IST
- **Phase / Type:** Phase 3 Final UX, Pricing, Security & Effective-Stage Polish
- **Prompt:**
> 1. The side navigation should be fixed in the viewport, and the rest of the page scrollable. Currently it scrolls up as well.
> 2. In individual job page, 48h Delta-Proof Fact Check should show the sources for verification. It should also show the root source from where the idea initiated.
> 3. There's some misconfguration in token calculation, as my Google AI Studio dashboard shows Input tokens - 3.5 flash lite - 300k 3.6 flash - 14k and output tokens - 3.5 flash lite - 26.5k 3.6 flash - 2k. roughly 5Rs.
> 4. I think all sensitive config.py variables should be sourced from env file itself and strictly not hard coded
> 5. Individual job pages should also have a refresh button to update status like Kanban board view.
> 6. Kanban view should also have a filter by creator option. Also individual card should have a border color based on status - error, processing, waiting for approval, approved, etc. The job status should what user action is expected and be placed in that particular step bucket; even if the next steps are processed but previous one requires approval then place it in the prev bucket, once approved skip and move the already exceuted steps directly to the pending next step or user action.
> 7. In jobs page, add search by video title, creator, youtube url, and other parameters. Search should work on all table columns and other job parameters. Search should also work on all view formats.

- **Outputs:**
  - `api/app/core/config.py` + `api/tests/conftest.py`: removed hardcoded sensitive defaults (`DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`) so they load strictly from `.env` / environment; added test env defaults in `conftest.py`.
  - `api/app/services/cost_ledger.py` + `api/app/services/llm_client.py`: added `thoughtsTokenCount` + `toolUsePromptTokenCount` accounting and updated `MODEL_RATES_USD_PER_1M` for `gemini-3.6-flash`, `gemini-3.5-flash`, `gemini-2.5-flash`, and `-lite` models; extracted `groundingChunks` into `grounding_sources`.
  - `api/app/services/ingestion.py` + `api/app/routers/pipeline.py`: stored `grounding_sources` & `grounding_queries` in `delta_proof`, exposed `source_url` & `source_type` on `PipelineJobOut`, and added auto-skip in `_apply_transition` when subsequent artifacts/revisions already exist.
  - `web/src/components/SidebarNav.tsx`: made desktop sidebar `md:sticky md:top-0 md:h-screen md:overflow-y-auto`.
  - `web/src/components/JobDetailClient.tsx`: added Refresh button, Root Origin (`source_type` + `source_url`), and Verification Sources (`grounding_sources` + `grounding_queries`) in 48h Delta-Proof card.
  - `web/src/components/pipeline/`: added universal Search + Creator filter across Kanban, Tabular, and Swipe views; added `getEffectiveStage` bucketing and `getKanbanCardBorderClass` status borders on Kanban cards.
- **Decisions Triggered:** Strict env-only `Settings` fields for sensitive config; `getEffectiveStage` bucketing + auto-skip on approval.


## P-011
- **Date/Time (IST):** 2026-12-10 22:14 IST
- **Phase / Type:** Phase 3 Final Tweaks + Phase 4 Planning & Swarm Execution (Design Style Lab, Line-by-Line Timeline Editor & Gated HeyGen Compositor)
- **Prompt:**
> 1. Universal Download & Web Share API (navigator.share) actions on all audio and video assets.
> 2. Sidebar navigation overflow is hiding the submenu on hover. 
> 
> UAT passed for phase 3. 
> 
> /swarm Execute Phase 4 per docs/plan/PHASE4.md and AGENTS.md.
> Follow Stage 0 LOG → Stage 1 RESEARCH → Stage 2 PLAN → Stage 3 ASK first.
> ...

- **Outputs:**
  - `api/`: `styles.py` (6 seeded `claude-animate-skills`, `SKILL.md`/CSS import, URL-to-Style extractor, ordered style stack), `segments.py` (timeline CRUD, alternative scenes/images, multipart upload), `heygen.py` (Hard Zero-Dollar Gate `403`/`409` + Avatar III + `$0.01/sec`), `example_personas` seeding (`22 passed`).
  - `worker/`: `visuals/` (`waterfall.py` with 1–2s micro-pacing & `Unsplash -> Openverse -> Wikimedia -> Playwright highlight -> Blank`, `agentic_renderer.py` with HyperFrames/Remotion/`zachdfilms` local+Higgsfield, `vision_qa.py` midpoint FFmpeg + Gemini Vision QA, `segment_processor.py` `1080x960` crop/duration match), `compositor/` (`look_shuffler.py`, `heygen_client.py`, `ffmpeg_stitcher.py` `1080x1920` split-screen + kinetic `.ass` + dither + `-map_metadata -1`), Option B `worker/Dockerfile` (`18 passed`).
  - `web/`: `/styles` Design Style Lab, draggable/resizable `TimelineEditor` with alternatives & drag-and-drop upload, `<AssetActions>` across all audio/video assets, `SidebarNav` overflow fix, latest-first collapsible `JobDetailClient` (`17 passed`, `next build` 12/12 routes).
  - Live samples: Populated 3 existing jobs with 5 micro-paced 1.5s `TimelineSegment`s and rendered `1080x960` + `1080x1920` sample MP4s without calling live HeyGen APIs.
- **Decisions Triggered:** DEC-011 (BL-005 Persona Extractor & TTS Normalizer), DEC-012 (Agentic HyperFrames+Remotion & Strict Visual Waterfall), DEC-013 (Worker Option B Dockerfile), DEC-014 (Configurable HeyGen Avatar III & Zero-Dollar Overnight Gate).


## P-012
- **Date/Time (IST):** 2026-12-11 00:04 IST
- **Phase / Type:** Phase 4 UAT Feedback & Deep UX/Pipeline Refinement
- **Prompt:**
> 1. The audio files are no more visible in the individual job page.
> 2. The timeline editor is supposed to show the entire compiled video, and when a timestamp card is clicked, it automatically moves to that particular timestamp. 
> 3. All job pages are showing the same active segment video preview. 
> 4. There seem to be internal codenames visible on the frontend like Phase 4, BL-005, viewport height display etc. 
> 5. Design style learning lab seems to be working, but where did the md files go? Shouldn't they be visible and editable. I think design style tab should work exactly like trends / creator analysis / creator persona tabs, where you can see, edit, mechanism for each should be visible. 
> 6. The multi-style stacker should be accessible from individual job pages for each job respectively, not like current implementation. Each job video generation should be handle independently, using the skills attached.
> 7. Phonetic scripts are just for voicestudio processing, shouldn't be visible to the user. 
> 8. The jobs are not moving to storyboard rendering process once hook is approved, a background process should start instantly once hook approves for video render. 
> 9. The Background task substeps keep showing 'runnin' even when they are complete and approved as well. The background task substeps don't currently show intermediate steps for storyboard and visual step. 
> 10. All the assets extracted should also be visibile in the collapsible section in respective individual jobs page. The visual assets in timeline editor are not in sync with the extracted assets. The ones under used marked in green outline, each asset should have source, metadata, search keyword used, and what timestamp they're being used at below them. 
> 11. I imagined a better interface for the timeline editor, figure out a more intuitive UX for the same. I've added the layouts I imagined in [docs/ui_ideas](docs/ui_ideas)
> 12. Heygen would also require a voice id parameter, or needs to be passed with the complete generated script along with hook & complete script. Figure out most optimal way to execute this in terms of both time and cost.   
> 13. How is hyperframes/remotion currently working, is it some sort of agentic renderer, because as per my understanding hyperframes requires code rendering which an LLM produces? 
> 14. For creator stduio, each creator should have an avatar image upload as well, which can be used wherever creator name is being used. Also let's call this "Avatar" or "Persona" instead of Creator as it is the same for the one's we are extracting from. 
> 15. Have we understood how skills work for video generation using agents, APIs, or hypeframes? Or do you require documentation on this?

- **Outputs:**
  - `api/`: `0004_avatar_and_skill_markdown.py` (`avatar_url`, `raw_markdown`), `creators.py` (`POST /{id}/avatar`), `styles.py` (editable `SKILL.md` for all 6 `claude-animate-skills`, `PATCH`/`DELETE`), `auto_pipeline.py` & `seeds.py` (`_append_task_log` marks prior `"running"` substeps `"done"`, `approve-hook` triggers `schedule_storyboard_visuals`, FFmpeg `master_audio.wav` + `compiled_preview.mp4`), `segments.py` (`GET /{id}/assets` with `in_use` + keywords + timestamps, `POST /{id}/regenerate-visuals`, auto-recompile on clip upload).
  - `worker/visuals/agentic_renderer.py`: LLM code-generation loop (`generate_agentic_code_with_llm`) driven by `SKILL.md` + approved real media assets.
  - `web/`: Dedicated `/jobs/[id]/timeline` page (`JobTimelinePageClient.tsx` + `TimelineEditor.tsx` with compiled video seeking, per-job style stacker, transcript search), `JobDetailClient.tsx` (always-visible audio players + `<AssetActions>`, hidden phonetic text, extracted assets gallery with green `In Use` outline, no codenames), `StyleLabClient.tsx` (View/Edit `SKILL.md`), `CreatorStudioClient.tsx` & `SidebarNav.tsx` (`Persona` naming + avatar upload).
  - Live verification: `22` API pytest, `18` worker pytest, `17` web Vitest, `next build` (15 routes), and 3 sample jobs compiled with unique `compiled_preview.mp4`s.
- **Decisions Triggered:** `DEC-015` (HeyGen Avatar III master `audio_url` default), `DEC-016` (LLM-driven agentic renderer & dedicated `/jobs/[id]/timeline` page).


## P-013
- **Date/Time (IST):** 2026-12-12 19:45 IST
- **Phase / Type:** Phase 4 Deep Root-Cause Fixes, Prompts Registry, Full GitHub Skill Preservation, & UI Overhaul (`docs/ui_ideas`)
- **Prompt:**
> 1. Free up extra space from docker.
> 2. Storyboard Visuals Error on Regen Visuals- [Errno 2] No such file or directory: 'ffmpeg' . Same with generating audio. VoiceStudio Audio: error (0 files) VoiceStudio hook 1 failed after 3 attempts
> 3. Make the system prompts accessible and editable in a different dir / file where I can edit them. For every step of the LLM call - video generation, analysis, scripts, style system; each of them requires prompt engineering and fine-tuning. Make sure that they include all the parts where realtime variables or other context is inserted as well. In the next phase, we can even introduce a new section on the frontend with all system prompts and variables, where we can tweak them and see the output in real time.
> 4. The individual job page video generated is showing the same "sample" dir 4 video for all jobs. Fix this. All job pages are showing the same active segment video preview.
> 5. The existing audio files are still no more visible in individual job page. For every job we should have a proper dir structure that is accessible via admin terminal as well, this will allow us to see all the files generated step by step at different stages. Use semantic or ID based nomenclature.
> 6. The timeline editor is supposed to show the entire compiled video, and when a timestamp card is clicked, it automatically moves to that particular timestamp. Currently it shows just the 1-3s clip of that section.
> 7. The trend connectors and creator connectors polls should have a sort by published date field, or created date as well.
> 8. The creator analysis sections stays as "creator analysis". The creator / persona that we're creating in Studio gets renamed to Avatar.
> 9. Design style learning lab seems to be compressing the actual complete style from the internet sourced skills to a custom smaller version; that reduces the quality of generation and removes the details. We need to preserve every detail from the Github sourced skill, and use it exactly how it's documentation proposes. Create a more agentic way to handle this, deterministic way seems to be failing us in terms of quality loss.
> 10. Frontend UX Overhaul wasn't executed. Refer docs/ui_ideas. don't remove anything from current individual job page. But align it with ui_ideas. Ensure that you go through the entire page and make it more intuitive, progressive disclosed, and user friendly. Don't remove any of the layout elements, just structure it better aligned with the UX inspiration shared.
> 11. Once agentic renderer is implemented, then restart the visual generation step for at least 3 jobs for which hook has been approved.
> Run /swarm to trigger parallel coding and verifier agents for remaining tasks.

- **Outputs:**
  - `docker-compose.yml`, `api/Dockerfile`, `.gitignore`, `prompts/`: pruned 7GB+ unused Docker containers/build cache, added `ffmpeg` to `api/Dockerfile`, mounted `./data/assets:/data/tmp` & `./prompts:/app/prompts` for host inspection & live prompt editing, created 7 editable `prompts/*.md` templates.
  - `api/`: `prompt_loader.py` wired into `scriptwriter.py`, `ingestion.py`, `feedback_compiler.py`, `outliers.py`, `styles.py`; bundled full uncompressed `SKILL.md` (4.6k–11k chars) + `template.html` (17.7k–55.2k chars) from `maverickmaltin/claude-animate-skills` into `api/app/core/skills_repo/`; removed `samples_p4` cross-job reuse in `auto_pipeline.py`; added `published_at`/`created_at` sorting in `connectors.py` & `outliers.py` (`22 passed`).
  - `worker/`: `agentic_renderer.py` & `vision_qa.py` dynamically load `prompts/*.md` and full `SKILL.md` + `template.html` + `media_asset_url` with 1-retry Vision QA self-heal loop (`20 passed`).
  - `web/`: 3-column `JobDetailClient.tsx` aligned with `docs/ui_ideas/individual job page.png`, `TimelineEditor.tsx` full compiled video playback & click-to-seek, `Avatar Studio` vs `Creator Analysis` naming, and date sorting (`21 passed`, `next build` 12/12 pages).
  - Regenerated unique `compiled_preview.mp4`s under `data/assets/jobs/<job_id>/rev_1/` for 3 hook-approved jobs (`df6cc93c...`, `3a87696f...`, `c9679fc5...`).
- **Decisions Triggered:** Host-mounted `./data/assets` & `./prompts` volumes; full GitHub `claude-animate-skills` preservation in `skills_repo/`.


## P-014
- **Date/Time (IST):** 2026-12-13 02:50 IST
- **Phase / Type:** Phase 4 Visual Pipeline Root-Cause Fix, LLM Observability Traceability, & Background Creator Analysis
- **Prompt:**
> 1. Fix Pipeline Order in `waterfall.py`: Do NOT return early before media sourcing when a `StyleSkill` is active; run real media waterfall first + Vision QA, pass `media_asset_path` into `render_agentic_segment`.
> 2. Copy Media into HyperFrames Build Dir & Verify CLI (`agentic_renderer.py`): copy `media_asset_path` to `./asset.png`/`./asset.mp4`, verify `hyperframes` & `remotion` & `GEMINI_API_KEY` in `worker`, replace silent `_render_pillow_ffmpeg_fallback` with explicit error logging + dark-grid Ken Burns `zoompan` fallback on `./asset.png`.
> 3. Update `prompts/agentic_video_renderer.md` and `prompts/style_extractor.md` for floating rounded media cards (`border-radius: 18px`), dark tech grids, yellow highlight sweeps, and 2-4 word stat callouts.
> 4. Single-Job Test Verification: re-run visual storyboard stage on latest test job and extract 3 frames (1s, 3s, 5s).
> + Observability LLM prompt/output side drawer linked to job_id & avatar; strict media waterfall -> HyperFrames agentic render; fix missing audio/hooks/scripts visibility; background Creator Analysis + fix invalid published_at date.

- **Outputs:**
  - `worker/visuals/`: Fixed `waterfall.py` (`resolve_segment_visual` runs real media waterfall + Vision QA FIRST before `render_agentic_segment`, with semantic skill fallback), updated `agentic_renderer.py` (copies `media_asset_path` to `./asset.png` & `public/asset.png`, uses `DEFAULT_LLM_MODEL`, explicit CLI error logging, Ken Burns `zoompan` media fallback, `str(build_dir)` for HyperFrames & `--public-dir` for Remotion), added parallel `render_storyboard_visuals_task` (`pipeline_task.py`) with 30fps normalization (`21 passed`).
  - `api/`: `0005_llm_trace_outlier_status` migration (`token_usage_logs.creator_id`, `prompt_text`, `output_text`; `outlier_analyses.status`, `error_message`), `llm_client.py` + `ledger.py` searchable/filterable/sortable traceability, `outliers.py` background analysis + `YYYYMMDD` -> `YYYY-MM-DD` date normalization, `auto_pipeline.py` ARQ dispatch to `worker` (`22 passed`).
  - `web/`: `LedgerClient.tsx` searchable/filterable/sortable LLM traceability table + scrollable `<pre><code>` Side Drawer; `OutliersClient.tsx` background `background: true` + 3s auto-polling + safe date formatting (`21 passed`, `next build` 12/12 pages).
  - Single-job verification on `df6cc93c-1a33-414e-aed9-d7598072cb61`: migrated `.wav` files from `scratch_tmp`, ran 21-segment worker storyboard render (`playwright_live`, `stock_openverse`, `compiled_preview.mp4` 31.50s @ 30fps), and inspected 1s/3s/5s extracted frames.
- **Decisions Triggered:** `DEC-017` (Media-first waterfall -> semantic skill fallback, background Creator Analysis polling, 50k char LLM traceability).


## P-015
- **Date/Time (IST):** 2026-12-13 04:04 IST
- **Phase / Type:** Phase 4 Duration Sync Fix, 3-Stage Source Asset Harvester (`worker/research/`), Video-to-Video Beat Blueprint, & Ban Mock Whitepaper Cards
- **Prompt:**
> 1. Fix Audio-Video Duration Desync & Late GSAP Delays (`worker/visuals/` & `compositor`): hard duration clamp (`approved_audio_duration_ms + 300ms`), animations complete within `[start_ms, end_ms]`.
> 2. Full Webpage / GitHub Asset Extraction (`worker/research/`): 3-Stage Harvester (`trafilatura` + `BeautifulSoup4` + GitHub API `README.md`/`docs/*.md`/images; Media Asset Downloader & Filter `>=400px` excluding shields/avatars tagged with nearest heading; Targeted Playwright DOM Screenshotter 3 crops: Hero, Architecture/Code, Benchmarks/Tables). Never fall back to unrelated Unsplash photos for software/repo hooks—use Playwright DOM crops. Video-to-video replication: yt-dlp + WhisperX + FFmpeg scene detection + batched Gemini Vision Beat-by-Beat Blueprint JSON passed to scriptwriter & storyboarder.
> 3. Ban Generic Mock Whitepaper Cards (`prompts/agentic_video_renderer.md`).
> 4. Re-run pipeline on `c3675e42-5615-4b3b-9748-6d5afdba8f46` and verify MP4 duration matches audio within 0.5s with zero placeholder cards.

- **Outputs:**
  - `worker/research/`: Created 3-Stage Source Ingestion & Asset Harvester (`harvester.py`: `trafilatura`, `BeautifulSoup4`, GitHub API `README.md`/`docs/*.md`/stars/release, `<400px`/shields/avatar filter + heading tags, 3 Playwright DOM crops) and Video-to-Video Replicator (`video_replicator.py`: FFmpeg `select='gt(scene,0.35)',showinfo` cut detection, keyframe extraction, batched Gemini Vision Beat-by-Beat Blueprint JSON, WPM/sentence length metrics).
  - `worker/visuals/` & `worker/compositor/`: Added `probe_audio_duration_ms`, `clamp_segments_to_duration`, and hard `-t` duration clamping (`approved_audio_duration_ms + 300ms`) in `pipeline_task.py` and `ffmpeg_stitcher.py`; suppressed Unsplash/Openverse stock photos for software/GitHub repo URLs in `waterfall.py`; tightened animation timing (`delay: 0s`, complete inside `[start_ms, end_ms]`) in `agentic_renderer.py`. Worker pytest: `26 passed`.
  - `prompts/agentic_video_renderer.md`: Added Rules 5 (`NO MOCK WHITEPAPER CARDS`) & 6 (`ANIMATION TIMING`).
  - `api/`: Updated `auto_pipeline.py` (`source_url`, `beat_blueprint` dispatch) and `scriptwriter.py` (`beat_blueprint`, `reference_transcript` context). API pytest: `22 passed`.
  - Single-job verification on `c3675e42-5615-4b3b-9748-6d5afdba8f46` (`https://github.com/tiann/iDroid`): rebuilt `worker` & `api` containers, re-ran `run_storyboard_visuals_for_job`, confirmed `master_audio.wav` (`4.160000s`) == `compiled_preview.mp4` (`4.160000s`), harvested repo images + 3 Playwright DOM crops, and visually verified extracted frames (`1s`, `2s`, `3.5s`) contain real iDroid/GitHub assets and zero mock whitepaper cards.
- **Decisions Triggered:** `DEC-018` (Ban mock whitepaper cards in `prompts/agentic_video_renderer.md`; suppress Unsplash/Openverse stock photos for software/repo URLs in favor of harvested repo assets + Playwright DOM crops + semantic `StyleSkill`s).


## P-016
- **Date/Time (IST):** 2026-12-13 04:42 IST
- **Phase / Type:** Phase 4 Dual-Mode Video URL Ingestion (`yt-dlp` + WhisperX + Gemini Multimodal Video), Multimodal Style Extractor, Scriptwriter Guards & CTA, Floating Card CSS / Leaked Metrics Fix, & Full LLM Observability
- **Prompt:**
> 1. Fix Video URL Ingestion & Style Extraction (`worker/research/video_replicator.py` & `api/app/services/style_extractor.py`):
>    - Route all `youtube.com/*`, `youtu.be/*`, and `instagram.com/*` URLs strictly through `yt-dlp` media download + `WhisperX` transcription + FFmpeg scene keyframe extraction—NEVER `trafilatura` HTML scraping.
>    - In `style_extractor`, attach the extracted video keyframes (or pass the public YouTube URI via `google-genai` multimodal video input) to Gemini Vision so it inspects actual visual frames rather than guessing from the URL text. Remove hardcoded example hex codes (`#F59E0B`, `#090C12`) from the output schema defaults so Gemini extracts real colors from the video.
>    - Add a hard guard in `scriptwriter.py`: if the extracted transcript/facts are empty or placeholder text, raise a clear ingestion error instead of generating generic filler, and ensure `{{platform_cta_rule}}` is always populated from the creator's channel config.
> 2. Fix Floating Card Cropping, Highlight Blowout & Leaked Metrics (`worker/visuals/agentic_renderer.py` & `prompts/agentic_video_renderer.md`):
>    - Search the entire repo (`worker/`, `prompts/`, `web/`) for hardcoded `"119.6"` or `"3.32 GB"` strings and remove them so example metrics never appear on unrelated videos.
>    - Fix floating media card CSS so harvested/Playwright images use `object-fit: contain` (preventing left-edge text cropping like `n/iDroid`) and cap highlight bounding-box overlays to `background: rgba(245, 158, 11, 0.18); border: 2px solid #F59E0B;` so screenshots never wash out to white.
> 3. Verify on `https://www.youtube.com/shorts/xxbEhOfhGg4`:
>    - Run the fixed ingestion + style extractor + scriptwriter on `https://www.youtube.com/shorts/xxbEhOfhGg4` and print the real extracted transcript (about Dreamina / Seedance 2.5 UNO car trend), the extracted style JSON, and the resulting Gurek script without calling HeyGen.
> 4. In observability, only script generation and proof-check prompts are getting logged, feedback, outlier, scriptwriter, style_extractor, and agentic_renderer are not getting logged.
> 5. Dual-Mode YouTube Shorts Ingestion (yt-dlp + Gemini Multimodal Video API): When an input URL matches youtube.com/shorts/, youtube.com/watch, or instagram.com/reel/, never pass it to trafilatura HTML scraping. Download the .mp4 locally via yt-dlp (-f "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]"), transcribe the exact audio track with WhisperX, extract scene keyframes via FFmpeg, and pass the actual video file (or YouTube URI via Gemini's Part.from_uri) to style_extractor.py and video_replicator.py so Gemini actually watches the frames and hears the audio.
> 6. Enforce Video-Presence Validation Before Scriptwriting: If transcript is empty or extracted_facts contains "No specific factual claim", fail the ingestion task immediately with an error message in the UI rather than letting the scriptwriter hallucinate generic filler. Resolve {{platform_cta_rule}} from the creator's platform_configs in Postgres before calling the scriptwriter.

- **Outputs:**
  - `api/`: Created `video_ingestion.py` (dual-mode `yt-dlp` + WhisperX/VoiceStudio ASR + Gemini multimodal fallback + FFmpeg scene keyframes) and `style_extractor.py` (multimodal Gemini Vision with YouTube `fileData` + JPEG `inlineData` keyframes, zero hardcoded hex defaults); updated `ingestion.py` (never scrape video URLs with `trafilatura`, fail fast on empty/placeholder facts), `scriptwriter.py` (hard empty/placeholder guard + `platform_cta_rule` from `creator.platform_cta_configs`), `llm_client.py` (`extra_parts`), `outliers.py` (`outlier_analysis` LLM logging), and `api/v1/ledger.py` (`POST /api/v1/ledger/worker-log`). API pytest: `27 passed`.
  - `worker/`: Created `worker/app/telemetry.py` and wired `agentic_video_renderer`, `vision_qa`, and `video_replicator_blueprint` telemetry to `/api/v1/ledger/worker-log`; removed all `"119.6"` / `"3.32 GB"` leaked metrics; enforced `object-fit: contain` and translucent highlight overlays (`background: rgba(245, 158, 11, 0.18); border: 2px solid #F59E0B;`) in `agentic_renderer.py`, `waterfall.py`, `harvester.py`, and `prompts/agentic_video_renderer.md`. Worker pytest: `26 passed`.
  - Live end-to-end verification on `https://www.youtube.com/shorts/xxbEhOfhGg4`: extracted verbatim Dreamina / Seedance 2.5 UNO car trend transcript + 8 keyframes, extracted multimodal style (`#0D0D0D`, `#FFD200`, `Playfair Display`, `snappy_pop_split_card_zoom`), generated Gurek 3-hook + CTA script without calling HeyGen, and confirmed all calls logged in `token_usage_logs`.
- **Decisions Triggered:** `DEC-019` (1A: Gemini multimodal ASR fallback when local WhisperX is unreachable; 2A: worker-to-API telemetry sink `POST /api/v1/ledger/worker-log`).


## P-017
- **Date/Time (IST):** 2026-12-15 20:07 IST
- **Phase / Type:** Research & Architecture Evaluation (getreelsfactory.xyz, brodyautomates/hook-lab, ryanjordan11/open-avatar)
- **Prompt:**
> Evaluate https://getreelsfactory.xyz/ and https://github.com/brodyautomates/hook-lab and https://github.com/ryanjordan11/open-avatar How are these aligned with our goals? What can we refer, pick, or integrate in our system ?

- **Outputs:** Evaluated `getreelsfactory.xyz`, `brodyautomates/hook-lab`, and `ryanjordan11/open-avatar` against Director Sahab Studio's architecture and roadmap; provided alignment scoring and concrete integration recommendations.
- **Decisions Triggered:** *(None — pure evaluation)*


## P-018
- **Date/Time (IST):** 2026-12-15 20:29 IST
- **Phase / Type:** Local Docker Startup & Port Conflict Check
- **Prompt:**
> I'm buying getreelsfactory.xyz to understand the architecture better, as it is producing the type of output I wanted. Meanwhile, run the current instance on local docker, make sure none of the ports conflict with the running deployments.

- **Outputs:**
  - Verified existing `uncode-*` ports (`3000`, `5432`, `8080`, `8082`, `9621`) and started the full Director Sahab Studio local Docker stack (`docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d`) with zero port conflicts:
    - `web` -> `http://localhost:3001` (`HTTP 307` -> `/login`)
    - `api` -> `http://localhost:8000` (`/health` `HTTP 200`)
    - `postgres` -> `localhost:5433` (healthy)
    - `redis` -> `localhost:6379` (healthy)
    - `minio` -> `localhost:9000` / `:9001` (healthy)
    - `worker` -> ARQ running (`ping_task`, `run_voice_audition_task`, `render_storyboard_visuals_task`)
  - Removed `--watch /app` from `worker` in `docker-compose.dev.yml` (`watchfiles` not installed in worker image) and recreated `web` with `-V` so `dev` target `node_modules` is mounted cleanly.
- **Decisions Triggered:** *(None)*