# Development Agent Rules (AGENTS.md)

> These rules govern every development prompt in this project.  
> The agent (Antigravity) MUST follow this workflow for every user prompt, without exception.

---

## Mandatory Workflow: Every Prompt

```
LOG → RESEARCH → PLAN → ASK → CODE → VERIFY → COMMIT → PUSH
```

The agent must complete all 8 stages in order. No stage may be skipped.

---

## Stage 0: LOG

At the **very start** of processing any prompt, before any other action:

1. Open `docs/logs/PROMPTS.md` and append a new `P-NNN` entry with:
   - Date + time (IST)
   - Phase and type
   - The verbatim prompt text
   - *(Outputs and Decisions Triggered filled in at end of work)*
2. The entry is created **now** even if incomplete — it will be filled as work progresses.

> This log is the project's memory. Missing entries are a hard violation.

---

## Stage 1: RESEARCH

Before writing a single line of code, the agent MUST:

### 1.1 — Read Existing Context
1. **Check SPEC.md** — Review the relevant section(s) for the task (framework refs, module contracts, perf targets).
2. **Check the PLAN file** for the current phase (`docs/plan/PHASE1.md`, `docs/plan/PHASE2.md`, `docs/plan/PHASE3.md`) — find the exact prompt and read its Research checklist.
3. **Read existing source files** before modifying them — never assume file contents.

### 1.2 — Fetch Latest API Docs
4. **Use Context7 MCP** (`resolve-library-id` → `query-docs`) to fetch current API docs for every library involved.  
   Do NOT rely on training data alone — library APIs change between versions.
5. **Search the web** (`search_web`) if ANY of the following are true:
   - The task involves hardware interaction (UVC, WebRTC, audio devices)
   - The library is not found in Context7
   - The task involves a "best practice" that may have changed since training
   - The library version in SPEC.md differs from the latest stable release

### 1.3 — Alternatives Evaluation (MANDATORY when a framework/tool choice exists)

When a prompt introduces a new library, framework, API, or methodology for which alternatives exist, the agent MUST:

**a) Identify at least 3 alternatives** (including the currently specced choice in SPEC.md)

**b) Score each on the standard 4-dimension rubric:**

| Dimension | What it measures |
|---|---|
| **Fit** | How precisely it solves the stated technical requirement |
| **Perf** | Runtime performance: latency, throughput, CPU/GPU overhead |
| **DX** | API ergonomics, documentation quality, community size |
| **Phase Fit** | Suitability across all 3 phases without requiring a rewrite |

**c) Fill out an Alternatives Scoring Table:**

```
| Alternative | Fit | Perf | DX | Phase Fit | Total | Notes |
|---|---|---|---|---|---|---|
| Option A ✅ | 5 | 4 | 5 | 5 | 19 | [key reason] |
| Option B    | 3 | 5 | 3 | 2 | 13 | [key trade-off] |
| Option C    | 2 | 4 | 4 | 3 | 13 | [why rejected] |
```

**d) Append the table to `docs/research/FRAMEWORKS.md`** with a section heading for the decision.

**e) If the research reveals a better alternative than what SPEC.md specifies:**
- Surface it in Stage 3 (ASK) — do NOT silently switch
- Present the scoring table as evidence
- Wait for user decision before writing any code

### 1.4 — Research Output
After research, briefly summarize findings in the Stage 2 PLAN output:
- What was confirmed from documentation
- What changed vs training data / SPEC.md
- Which alternatives were evaluated and why the winner was chosen

> Failure to research before coding is a hard violation of these rules.

---

## Stage 2: PLAN

After research, the agent MUST produce a written plan as a short artifact or inline response:

- List every **file that will be created or modified**
- List every **function / class that will be added or changed**
- Note any **side effects** (server restarts required, new dependencies, env vars needed)
- Flag any **risk areas** (browser API compatibility, timing, race conditions)

The plan must be concise but complete — enough for the user to understand what is about to happen without reading the code.

---

## Stage 3: ASK

Before writing code, the agent MUST surface any unresolved decisions:

- Any design choice that cannot be uniquely determined from PRD.md, SPEC.md, or PLAN files
- Any tradeoff where there are two reasonable options with different implications
- Any assumption about user preferences (naming, layout, behavior, config)

**Format for questions:**
```
### Decisions needed before I proceed:
1. [Question 1] — Options: A) ... B) ... (I recommend A because ...)
2. [Question 2] — Options: A) ... B) ...
```

**The agent MUST STOP and wait for answers before writing any code.**

> Exception: If the task is a trivially small follow-up (e.g., "fix this typo", "change this color") with no real decisions involved, the agent may skip the Ask stage and note "No decisions required."

---

## Stage 4: CODE

Only after receiving answers to all questions from Stage 3:

- Write complete, production-ready code — **no placeholder comments**, no TODOs in implementation code
- Every file must be fully written — no "fill in the rest" or "implement similarly"
- Code must follow the architecture in SPEC.md 
- Performance-critical paths must include comments referencing the latency budget 

---

## Stage 5: VERIFY

After writing code, the agent MUST verify correctness by:

1. **Build check:** Run + start the server — confirm no startup errors
2. **Console check:** Open browser and confirm no console errors in DevTools
3. **Functional check:** Test the specific feature just implemented against the Verify checklist in the PLAN file
4. **Performance check:** For any render-path code, confirm performance measurement is within the budget 
5. **Regression check:** Confirm previously working features still work after the change

If verification fails:
- Debug the issue without asking the user unless the root cause requires a design decision
- Fix and re-verify
- Document the fix in the commit message

---

## Stage 6: COMMIT

After passing verification:

- Write a **Conventional Commit** message following the format in PLAN files:
  - `feat(scope): description` for new features
  - `fix(scope): description` for bug fixes
  - `refactor(scope): description` for refactors
  - `docs(scope): description` for documentation
  - `chore(scope): description` for config, deps, build

- Commit message body should include:
  - What was implemented
  - Any non-obvious technical decisions made
  - Performance result if a perf target was tested

```bash
git add -A
git commit -m "feat(scope): description

- bullet point of what was done
- technical decision note if any
- perf: X ms measured, target was Y ms"
```

---

## Stage 7: PUSH

After committing:

```bash
git push origin main
```

If the push fails (e.g., remote has diverged):
- `git pull --rebase origin main` then retry
- Do NOT force push without explicit user approval

---

## Additional Standing Rules

### On Framework Choices
- Always prefer the choices documented in SPEC.md (Technology Stack Decisions)
- If a better alternative is found during research, surface it in Stage 3 (Ask) — do not silently switch
- Document any deviation from SPEC.md in a comment in the affected file

### On Automated Testing
- All logic additions and modifications must include corresponding unit/integration tests and coverage checks.
- Before committing any changes, always run tests and coverage during Stage 5: VERIFY to confirm all tests pass successfully.
- Maintain robust mocking of browser-only APIs within test suites to prevent test runtime dependencies.

### On Phase Boundaries
- Phase 2 code must NOT be implemented in Phase 1 prompts — stubs only
- Phase 3 code must NOT be implemented before Phase 2 is complete
- Stubs must exist and be wired (no-op or logged) — not absent

### On Security
- No API keys, tokens, or credentials in source code — use `.env` with `.gitignore`
- No `eval()` or dynamic code execution

### On Performance
- Never use `setInterval` for render timing
- Never block the main thread with synchronous operations > 1ms in the render loop

### On Mobile / Touch
- Use Pointer Events API — not `touchstart`/`touchend` — for slider controls
- Bottom sheet animation: `transform: translateY()` only — never `top`/`bottom` properties

### On Documentation & Logging

The agent MUST maintain the following log files throughout every session:

| File | When to update | What to add |
|---|---|---|
| `docs/logs/PROMPTS.md` | Stage 0 (start of every prompt) | New P-NNN entry with verbatim prompt; fill outputs at end |
| `docs/logs/DECISIONS.md` | After any Stage 3 answer or research-driven choice | New DEC-NNN entry using the template (context, options table, rationale, consequences) |
| `docs/logs/PROGRESS.md` | After every Stage 6 COMMIT | Mark prompt row `✅`, fill commit hash, update phase completion % |
| `docs/research/FRAMEWORKS.md` | During Stage 1 whenever a framework/tool choice is evaluated | Add scored alternatives table for the new decision |
| `docs/plan/PHASE*.md` | After the last prompt of each phase | Mark completed items `[x]` |
| `SPEC.md` | When implementation diverges from spec | Update the spec and add a `> Note: Changed in P-NNN` callout |

---