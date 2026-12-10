# Product Requirements Document (PRD): Director Sahab Studio

## 1. Product Vision & Strategic Boundaries
**Director Sahab Studio** is a modular, multi-creator short-form video production and distribution engine. It eliminates manual video editing, context-heavy chat orchestration, and third-party SaaS subscriptions (ManyChat, Postiz) by uniting trend discovery, co-dependent multi-persona generation, line-by-line visual timeline editing, and automated publishing inside one web application.

* **Scope Boundary:** External publishing destinations (such as `outside.news`, Instagram, YouTube Shorts, X, and LinkedIn) are strictly treated as decoupled **post-publish connector endpoints**. Director Sahab owns content creation, approval, rendering, scheduling, and social engagement automation.

---

## 2. User Roles & Security Foundation
* **Phase 1 (Single-User Secure Mode):** Protected behind a mandatory login wall (`Auth.js` / JWT session) with Next.js middleware route protection and FastAPI endpoint guards.
* **Future Multi-Tenant & RBAC Readiness:** All data entities are scoped by `workspace_id` and `creator_id` with database-level Row-Level Security (RLS) policies supporting `owner`, `director`, `editor`, and `viewer` roles when onboarding additional creators or editors.

---

## 3. Core Functional Modules

### 3.1 Multi-Creator Persona Studio & Co-Dependent Production
* **Unlimited Creator Profiles:** Create and manage distinct creator identities (e.g., `@gurek.work`, `@artificial.gaurika`, and future sector channels). Each profile defines:
* Brand voice & editorial tone prompt.
* Persistent phonetic pronunciation dictionary.
* Default speech rate (e.g., `1.0x` to `1.3x`) and `VoiceStudio` `voice_id`.
* Pool of HeyGen `avatar_id` looks (with non-repeating random rotation).
* Platform-specific CTA & outro configurations.
* **Co-Dependent Multi-Select Generation:** When initiating a video from an idea or URL, the user can **multi-select 1 or more Creator Profiles**.
* *Shared Upstream Execution:* Source extraction, 48-hour Delta-Proof fact-checking, and primary source media scraping run **once** on a shared `TopicSeed`.
* *Persona Fan-Out:* Downstream tasks branch into independent `ProductionJobs` per selected creator, applying each creator's unique voice, tone, avatar pool, and anti-shadowban jitter while reusing verified source assets.

### 3.2 Extensible Automated Trend Tracker & Idea Intake
* **3 Idea Intake Modes:**
1. **Direct Link Remix:** Paste an Instagram Reel, YouTube Short, or article/repo URL. Extracts transcript/content and injects a mandatory 48-hour fresh technical metric or update ("Delta-Proof") to prevent late-entry viewer fatigue.
2. **Creator Outlier Analyzer:** Input any creator profile URL; fetches recent uploads, identifies statistical outliers ($\ge 3\times$ median views), extracts hook formulas, and generates fresh topic seeds.
3. **Automated Trend Radar:** Scheduled ingestion across customizable connectors.
* **Customizable Feed & Connector Manager:** Users can add, edit, or toggle connectors via the Dashboard UI or code adapters (RSS/Atom feeds, Google Trends, GitHub Trending, Hacker News, Reddit JSON, custom JSON webhooks). Every active connector simultaneously powers **topic discovery**, **fact-checking**, and **authentic media asset sourcing**.

### 3.3 Multi-View Gate Dashboard (Kanban | Tabular | Swipeable Cards)
All views synchronize in real time and enforce **Zero-Dollar Gates** (HeyGen never triggers until `Storyboard & Visuals` is approved):

1. **Human-Readable Kanban Board:**
* Columns use plain, human-readable labels: `Idea Inbox` $\to$ `Script & Hook Review` $\to$ `Voice Audition` $\to$ `Storyboard & Visuals` $\to$ `Avatar Rendering` $\to$ `Ready to Publish` $\to$ `Published & Live`.
* Every card displays the **Creator Badge**, readable title, source workflow pill, cumulative token cost (`₹`), and active revision label (`Revision 2`).
2. **Tabular View:** High-density filterable grid for bulk status transitions, creator filtering, cost auditing, and sorting.
3. **Swipeable Card View (Web & Mobile Triage):**
* Full-screen touch/keyboard card deck for rapid review of ideas, 3-second hook audio auditions, and storyboard previews.
* **Directional Swipe Actions + Feedback Input Mechanism:**
* **Swipe Right (`Approve`):** Advances stage; displays an optional quick-note toast.
* **Swipe Left (`Reject`):** Opens a 1-tap reason chip + text input drawer (*"Weak hook"*, *"Outdated stat"*, *"Off-brand tone"*, or freeform text) logged to the creator's preference memory.
* **Swipe Up (`Revise / Instruct`):** Opens an **Instructional Feedback Input Box** to modify pacing, pronunciation, script phrasing, or visuals and trigger a versioned re-render.
* **Swipe Down (`Defer`):** Moves card to the end of the active queue.

### 3.4 Instructional Feedback Engine & Self-Learning Memory
* **Actionable Instruction Parsing:** Feedback entered in Swipe View, Kanban, or Timeline is not merely stored as passive text—it is parsed into structured execution directives:
* *Audio/Prosody Directives:* `"change the speed to 1.2x"` updates `speech_rate = 1.2` and re-renders audio immediately.
* *Phonetic Directives:* `"change the dialogue pronunciation as en·vi·dee·aa"` updates the line's phonetic text **and** upserts `"NVIDIA": "en·vi·dee·aa"` into that creator's persistent phonetic dictionary.
* *Editorial/Visual Directives:* Rewrites specific lines or swaps targeted visual segments without regenerating untouched assets.
* **Persistent Style Evolution:** Approved hooks and rejection reasons append to the creator's style memory, conditioning future LLM script generation automatically.

### 3.5 Line-by-Line Timestamped Timeline Editor & Design Style Lab
* **Timestamped Sentence Timeline (Web & Mobile Responsive):**
* Displays every spoken sentence with exact `start_ms – end_ms` duration, editable dialogue, active visual preview, and source badge (`Source Media`, `Playwright Live Capture`, `Unsplash/Openverse`, `HyperFrames`, or `Custom Upload`).
* **Per-Row Custom Clip Override:** Users can upload any video/image file directly onto a specific timestamped row. The system auto-crops to `1080x960`, time-matches the clip to the exact millisecond length of that spoken line, and re-renders only that slice.
* **Design Style Learning Lab:**
* Import external `SKILL.md` / CSS / HyperFrames motion templates or reverse-engineer a reusable style profile from any reference video URL.
* Attach **ordered multi-style stacks** per video (e.g., `1. Live DOM Highlight` $\to$ `2. Dark Benchmark Counter` $\to$ `3. Center-Seam Captions`).

### 3.6 Native Asset Download & Platform Sharing
* Every intermediate and final artifact (hook `.wav` files, top-half preview `.mp4`, bottom avatar `.mp4`, final `1080x1920` master `.mp4`, and `.srt` captions) provides:
* **Direct Download** button (presigned S3/MinIO download with clean filename).
* **Native Share** button invoking the Web Share API (`navigator.share({ files })`) on mobile/macOS Safari/Chrome for instant AirDrop, WhatsApp, or native app sharing.

### 3.7 Publisher Phase, Comment-to-DM & Anti-Shadowban Shield
* **Multi-Platform Variant Packager:** Generates platform-specific final cuts from one master video (e.g., Instagram Reels *"Comment `[KEYWORD]`"* outro vs. YouTube Shorts link/pinned-comment outro).
* **Built-In Social Automation:** Replaces Postiz and ManyChat with native OAuth account linking, scheduled publishing, automated Comment-to-DM & comment-reply rules via Meta webhooks, and unified post metrics (views, retention, comments, DM conversions).
* **Post-Publish External Connectors:** Configurable webhook dispatcher (`POST`) to syndicate finished story assets to external platforms like `outside.news`.
* **Anti-Shadowban & Cross-Persona Overlap Shield:** Enforces perceptual hash & acoustic jitter on every render, randomized release jitter (`+35 to +90 mins`), isolated credentials/proxy routing per persona, and a 48-hour cross-persona topic collision lock.