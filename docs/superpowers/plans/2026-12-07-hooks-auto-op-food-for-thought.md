# Hook Enforcement Inventory + Task Discipline, Ordering, and TDD Mandate — Food for Thought

**Date:** 2026-12-07
**Author:** Intake Dispatcher (`vlv-code/meta-project::zcode::zc-main::agent-intake-dispatcher`), consultant mode
**Status:** FOOD FOR THOUGHT ONLY — not a plan, no implementation authorized. Owner decision 2026-12-07: hold off folding any of this into the Wave S/U plans; this file is the accumulation place for consultation results until a wave is agreed (same convention as `2026-11-30-hooks-discussion.md`). Owner answers to all open questions recorded in §8 (2026-12-07); decisions are not build authorizations.
**Evidence base:** live reads of `hooks/hooks.json`, `hooks/dispatch.py`, `hooks/README.md`, `docs/superpowers/plans/2026-11-30-hooks-discussion.md` (sections 1-11), the Wave S plan, the Wave U plan (DRAFT v4), and `skills/relay-handoff/SKILL.md`. No repository changes beyond this file.

---

## 1. Liveness baseline — what actually fires in ZCode (evidence 2026-11-30)

| Event | Shipped guard | Status in ZCode |
|---|---|---|
| `SessionStart` | context banner, epistemic check | **live** (context resolved, x11 on 30.11) |
| `PreToolUse` on `Edit\|Write\|MultiEdit` | zone gate (red/black deny or ask, yellow allow) | **live** (x79 `hook.run.allowed`) |
| `PreToolUse` on `Bash` | deny `git commit --no-verify\|-n`, `git push --force\|-f\|--force-with-lease` | 0 log records in 2 days — HYPOTHESIS: not fired or not logged |
| `PostToolUseFailure` | circuit-breaker hint | no live records observed |
| `PostToolUse` | read journal (opt-in) | not observed |
| `PreCompact` | advisory | **unsupported in ZCode** (official guide) |

Official ZCode model (hooks-discussion section 2.3, from `zcode-guide:diagnosing-hooks` 0.3.0):

- Exactly seven events: `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PermissionRequest`, `PostToolUse`, `PostToolUseFailure`, `Stop`. `PreCompact`, `SubagentStop`, `Notification` are not supported.
- `SessionStart` match values include `compact` — a post-compact advisory can ride on `SessionStart` + matcher `compact`.
- Config-file hooks live in `~/.zcode/cli/config.json` or `<repo>/.zcode/config.json` / `zcode.json`, shaped `hooks.events.<Event>`, and are **disabled by default** (`hooks.enabled: true`). Plugin `hooks/hooks.json` hooks are enabled automatically.
- Matcher = case-sensitive regex against the tool name (`Bash`, `Read`, `Write`, `Edit`, `Agent`; aliases `Task` <-> `Agent`, `ApplyPatch` -> `Write`/`Edit`).
- `PreToolUse` may return `allow`/`ask`/`deny`; `Stop` may request continuation (up to three times); hooks run inline (`async` has no effect); extra response keys fail strict JSON validation.
- Known gaps in our layer: `hooks/README.md` lists `PreCompact` for zcode; `hooks/install.py` writes the zcode target to `.claude/settings.json` (same as claude-code) including `PreCompact` — HYPOTHESIS: that config is not read by ZCode; `_emit_response` has no `stop` branch and no advisory channel for an allowed `PreToolUse`.
- Latency: the edit hook costs ~1.6 s median per Edit/Write (section 2.4) — every new check must be in-process and path/regex-only.

Two consequences: (1) the Bash guard is currently a paper tiger in ZCode — firing is unconfirmed; (2) ZCode natively supports `Stop` and `PermissionRequest`, events we do not use at all, and automatic mode needs exactly those.

---

## 2. What hooks can enforce in upcoming changes

### 2.1 Prerequisites — without these, new guards are fiction

1. **Event-matrix probe (DIAG-2 extension).** DIAG-2 asks whether the hook process sees session identity. The earlier question: does `PreToolUse` fire at all for `CreateSession`/`SendToSession`/`InterruptSession`/`ForkSession`/`Cron*` in ZCode, and does the payload carry `session_id`? Same for `Stop`/`UserPromptSubmit`/`PermissionRequest` liveness. Cheap probe: wire matchers, exercise the tools from a created chat, read the log. All Wave S/U Tier 2 guards stand on this.
2. **`install.py` zcode target fix.** Write `.zcode/config.json` (not `.claude/settings.json`), `hooks.enabled: true`, no `PreCompact`, post-compact advisory via `SessionStart` + matcher `compact`. One live discriminator to confirm the hypothesis first.
3. **Bash guard tokenisation (catalogue item 0.1).** Today: two single-line regexes, bypassed by four realistic forms (line break, `-nm` combined short flags, quoting) plus everything outside the patterns: `git push --mirror`, `+dev:main`, `git push --delete`, `reset --hard`, `rebase -i`, `filter-branch`/`filter-repo`, `branch -f`, `update-ref`, `commit --amend`, `-c core.hooksPath=/dev/null`, `rm -rf .agents/team/<role>`, `echo x > scripts/check_boundaries.py`, `sed -i`, `tee`, `mv`, `pip install`, `git tag`, subagent launches (hooks-discussion section 2.1). Fix: `shlex` tokenisation, inspect argv; in-process only (latency rule).
4. **`stop` branch in `_emit_response`.** Currently missing — without it the closeout idea (section 2.3, item 4.2) cannot work even where `Stop` fires. Also: advisory channel for allowed `PreToolUse` decisions (the `context` argument is ignored there).
5. **Latency profile (catalogue 0.3).** Measure before adding checks: `pre-tool-use` 0.70-0.90 s vs bare Python 0.35-0.42 s on the dev host.

### 2.2 Wave-native guards (already in the Wave S/U plans, hook-implementable)

- **Mode-aware session-tool deny (Wave S S5 / Wave U U5, Tier 2):** in role chats, deny `CreateSession`/`SendToSession`/`InterruptSession`/`ForkSession`/`Cron*` except the dispatcher chat; in `chain` mode, `SendToSession` only to roster peers. Conditional on probe item 2.1.1.
- **Subagent deny (catalogue 1.7):** same `PreToolUse` lane, same probe — matcher `Agent`/`Task` while the scenario has `subagents: disabled`.
- **Tier 3 item 3.2 (foreign `notes.md` protection)** shares the same identity dependency: three roles share `zc-main`, so the harness cannot distinguish role sessions without session identity in the payload. One probe closes both.
- **Recovery-ladder rules** (never auto-approve permissions, never auto-interrupt outside the dispatcher) are textual today; mechanically enforceable only via `PermissionRequest`/`Stop` wiring after the probe.

### 2.3 Backlog items the waves make urgent

| Item | Why now | Mechanism |
|---|---|---|
| **1.4** shell writes into Red Zone | D11 itself edits `boundaries.md`; automatic roles write more via Bash | Bash guard + `classify_path` on redirects/`tee`/`mv`/`sed -i` |
| **1.1** history rewrites | Steward and role chats commit/push more in automatic mode | tokenised Bash guard (2.1 item 3) |
| **4.2** Stop closeout | automatic work happens without user oversight; ledger-drift risk rises | `Stop` (ZCode supports up to 3 continuations): dirty tree + `tasks.md` older than last touched file -> "record your step" |
| **1.3** engine-owned files | manage writes reports mechanically | `PreToolUse` deny on hand-editing reports/lock/journal |
| **2.4** branch model | sync-dist bot + role commits | deny commit on `main` via Bash guard |
| **1.6** Default Closed Tooling | a role might `pip install` mid-task | Bash guard -> ask |
| **4.5** post-commit nudge | cross-role channel that works without `SendToSession`: a hook **cannot** call session tools (no CLI entry point), but it can nudge its own agent | `PostToolUse`/`Stop` + `additionalContext`: "you committed — send a handoff packet to session X" |
| **UserPromptSubmit** | pending-packet delivery (the `hook-inbox` provider of relay-handoff) + "chain in flight" warning | new event; liveness into the probe |
| **4.4** drift grounding | automatic ledger is busier; signal is more valuable and noisier | `PostToolUse` on `tasks.md` writes; threshold N similar entries -> ground digest |

The rest of the catalogue (2.1-2.3, 2.5, 2.6, 3.1, 3.3, 1.2, 1.5) has no coupling to the waves — they can roll in free slots following the dependency order of hooks-discussion section 6 (0.2 -> 0.1 -> rest).

### 2.4 Hard boundaries — what hooks cannot enforce

- **Direct user messages into role chats** — a user prompt is not a tool call; no hook sees it. "One task in flight" cannot be mechanically protected (see section 3, B3).
- **Narrative quality** of packets and final reports — LLM judgment only.
- **Cursor UI commits** — bypass git hooks entirely (hooks-discussion section 9.3).
- **Session-tool invocation from a hook** — impossible in principle (agent tools, no shell entry point); a hook can only nudge its own agent.
- **Bash matcher liveness in ZCode** — unconfirmed; every Bash guard is a HYPOTHESIS until the probe.

---

## 3. Automatic-operation concept completeness — eight thin spots

The protocol layer is solid: additive schema (absent key = `route`), cost disclosure at init, the ping x3 -> forced ground -> variant C ladder, hybrid intake, budgets (3 fix rounds, `attempt` in packets), stale-session-id escalation, guard-collision resolution with Wave S, the U9 competency-matrix obligation, and the S0 evidence base (P1-P8: P6 idle->start_now / busy->queued closes the wake-up question; P4 confirms created chats can call session tools). The thin spots are in the enforcement layer and the verification layer:

- **B1. The whole mechanical layer stands on unverified liveness.** Tier 2 is conditional on DIAG-2, but before identity comes the earlier event-firing question (2.1 item 1). Until the probe: chain-mode peer-send rights are honor-system — Tier 1 text + the per-chat edit gate (which is live). The plans say "Tier 1 carries the mode even when hooks are absent" — correct, but it should be stated plainly: v1 automatic-mode security = prompt discipline plus the live edit gate, nothing more mechanical.
- **B2. Egress is narrative-only, and the dispatcher is blind to tool output (P8).** The final report is all the dispatcher sees; tool turns are empty-text messages. Cross-check "against the plan" is LLM judgment. Proposal: a **mechanical re-verification duty at egress** — before reporting to the user, the dispatcher re-runs deterministic checks on the tree (targeted battery subset or full, `verify_identity`, `check_boundaries`, `git log` against claimed commits). Hook-independent — a protocol rule; ~95 s per task. Catches narrative-vs-reality divergence; most critical in chain mode where the dispatcher sees nothing in flight.
- **B3. Direct user -> role chat during an in-flight chain is unguarded.** The user may legitimately give a task directly to a worker chat; no hook intercepts user prompts; two writers on one tree. Mitigation is textual only: role passport/activation block gains "if a chain is in flight on your tree (check roster/ledger), decline direct tasks and report to the dispatcher"; optionally a `UserPromptSubmit` hook injects a "chain in flight" warning (blocking capability of that event unverified). The concept should name this hole rather than stay silent.
- **B4. The audit trail is local-only.** Packets are never committed (`.agents/handoffs/` is ignored; relay-handoff invariant), `sessions.json` is local. The only committed trace is the ledger rows. Proposal: the ledger row for a dispatched task records the **roster** (roles + order + attempts) — the roster does not go into the registry (U-decision intact), but `tasks.md` rows are exactly its job. Otherwise "what the team actually exchanged" dies with the machine.
- **B5. Role-chat context growth has no mechanical trigger.** Role chats are persistent; compactions will happen; `PreCompact` is dead in ZCode but `SessionStart` + matcher `compact` exists. Proposal: port post-compact grounding onto `SessionStart`/`compact` (the mechanism exists and is live — this session's banner is a product of it) plus a relaunch advisory after N tasks. Relaunch is otherwise "on demand" with no one deciding demand.
- **B6. Closeout is now feasible but unwired.** ZCode `Stop` supports up to 3 continuations; `dispatch.py` has no `stop` branch. Item 4.2 (dirty tree + stale `tasks.md` -> "record your step") is the highest-value new hook for automatic mode: work happens without the user, the ledger must close itself. Cheap: one handler branch + one check.
- **B7. Permission prompts in role chats.** P1 tested a read-only cheap model; real work will hit Bash and other prompts. Wave S R1 flags "semi-autonomous"; mitigation is permission presets at the agreement step. New fact: ZCode has a `PermissionRequest` event — a hook could at least detect/log/notify (never auto-approve — red line). Its response schema belongs into the same probe. Until presets are agreed, automatic mode will stall on prompts; the ladder absorbs this (needs_attention -> "continue" -> variant C), but that is per-incident friction.
- **B8. "Facts, not memory" for packets is not fixed as a contract.** relay-handoff Phase 1 mandates gathering facts by commands. Wave U chain packets should inherit this explicitly: completion claims carry machine-gathered facts (HEAD sha, battery summary line, gate rc). The plan does not currently restate it — and in chain mode the dispatcher has no other way to check (B2).

**Closing cost:** one extended probe (event matrix + session_id + `PermissionRequest`/`Stop` liveness), one `stop` branch in `dispatch.py`, one `install.py` target fix, three plan amendments (B2 egress re-verification, B4 roster in ledger rows, B8 packet-facts rule), and two textual norms (B3, B5).

---

## 4. Thread 1 — mandatory task discipline ("no unrecorded work")

### 4.1 Principle

Every repository change made by any agent — a role chat in automatic mode, a subagent, a user-driven session — has a ledger step: opened before the work, closed after, recorded through `scripts/record_step.py` (fail-closed actor check already enforces authorship; telemetry closeout invariant already demands exactly 1 summary row per completed task). The owner's framing (2026-12-07): tasks must be mandatory for agents **so that other agents can orient on them**.

### 4.2 Why automatic mode raises the stakes

- Role chats work without user oversight; the user sees neither the steps nor the tool output (P8).
- In chain mode the dispatcher sees nothing in flight — `tasks.md` rows become the only shared truth between roles.
- Egress cross-check (B2) and drift diagnosis (owner idea 4.4 in the hooks discussion) both consume the ledger; a missing or stale ledger disables both.

### 4.3 How other agents consume the ledger

- **Intake** reads `tasks.md` before decomposition: avoids duplicating in-flight work, reuses previous step numbers in prompts and packets.
- **Chain packets** reference step numbers; completion claims cite them (ties into B8 facts rule).
- **Mechanical reconciliation:** ledger rows vs `git log` — a commit without a step is drift; a step without a commit is phantom work. The Stop-closeout hook (4.2) nudges the writer mechanically; the 4.4 drift digest surfaces divergence per actor.

### 4.4 Failure modes and mitigations

| Failure mode | Mitigation |
|---|---|
| Agent forgets to record | Stop closeout (4.2) — pending the `stop` branch and probe |
| Stale open step (chat died mid-task) | Dispatcher ping ladder (ping x3 -> forced ground -> variant C) applies to stale open steps; needs_attention surfaces them |
| Concurrent appends from parallel chats | See section 5.4 — recommend rebase-keep-both |
| Ledger bloat vs No Context Bloat | `compact_memory.py` advisory already exists; row schema is machine-written by `record_step.py`, keeping the format canonical for parsers |

### 4.5 Open questions (owner) — ANSWERED 2026-12-07, see §8 (Q1, Q2)

1. Is **open-before-work** mandatory, or is close-with-summary acceptable for short tasks? (`record_step.py` supports both.)
2. Should "do not start task X while a row for X is open" be mechanical (intake refuses) or textual?

---

## 5. Thread 2 — task ordering and parallelism

### 5.1 Current state

`tasks.md` is a linear log; rows carry no dependency fields. Plans already contain implicit parallel units — lanes (e.g., Wave U lanes U1-U7). Wave S/U invariants: **one task in flight per working tree**.

### 5.2 Proposed row fields (additive; machine-readable via `record_step.py`)

- `blocked_by: [step numbers]` — hard ordering.
- `touches: [glob paths]` — the file surface a task operates on.
- `role: <role_id>` — who owns the task.
- `parallel: auto|yes|no` — scheduler override.

Absent fields = current behavior; old rows parse unchanged (additive schema — the same discipline as the Wave U mode key).

### 5.3 Sequential vs parallel classification (heuristics)

**Strictly sequential:**

- Shared contracts: `boundaries.md`, `AGENTS.md`, North Stars, registry schema, template structure — one writer at a time.
- Red Zone changes — owner confirmation serialises them anyway.
- Tasks with `blocked_by`; anything feeding another task's egress verification.
- A TDD RED->GREEN cycle for one defect — never interleaved (Circuit Breaker).
- Migrations and plan adoption (Wave S/U acceptance gates).

**Parallel-safe:**

- **Read-only work** — audits, scans, inspections, grounding reads. Zero writes; always safe to run concurrently. The biggest parallel category.
- Lanes with disjoint `touches` and different roles (docs lane || hooks lane || skills lane inside a wave).
- Independent defect fixes in disjoint subsystems.
- Telemetry/report generation (mechanical scripts).

### 5.4 Hard constraints found while thinking

- **One task in flight per working tree** (Wave S/U): parallelism across tasks means either disjoint file surfaces inside one tree, or separate worktrees. The plan-lane model already assumes disjoint touches.
- **Ledger append race:** two chats appending to `tasks.md` simultaneously produce a textual conflict at EOF on commit. Options:
  - (a) accept rare conflicts; resolve via `pull --rebase` keeping both rows (rows are independent) — mechanisable in Steward tooling. **Recommended.**
  - (b) dispatcher serialises ledger writes — rejected: breaks fail-closed self-recording and adds a hub bottleneck.
  - (c) per-actor row files merged at sync — rejected: fragments the canonical ledger.
- **Shared ledger file discipline:** `record_step.py` critical section stays short (single append, atomic write); never edit another actor's rows (shared-annotation sanctity).

### 5.5 Scheduling flow at intake (concept)

1. Read `tasks.md` + registry; build a dependency graph from `blocked_by`/`touches`.
2. Group into waves: topological layers; inside a layer, tasks with disjoint `touches` and no role conflict may be dispatched concurrently (separate ZCode sessions; P6 queueing handles busy chats).
3. Everything else queues sequentially; a stale open step blocks its `blocked_by` dependents until the ladder resolves it.
4. Mode interaction: within one task, chain hops are strictly sequential by protocol in both modes — parallelism is **across tasks** only. In route mode the dispatcher could also run independent chains concurrently, but each chain is one in-flight task; the one-task-per-tree rule still binds.

### 5.6 Open questions (owner) — ANSWERED 2026-12-07, see §8 (Q3, Q4, Q5)

1. Worktrees for genuinely parallel tasks — v1 scope or later?
2. Should `touches` be mandatory at lane level (plans) or optional per row?
3. Who arbitrates role contention (two tasks wanting the same role chat)? Proposal: the dispatcher queue, with P6 queue semantics.

---

## 6. Thread 3 — TDD mandate across the repository

### 6.1 Current state

The North Star is conditional: "**When** applying TDD, write negative/adversarial tests and confirm failure (RED) before writing code to transition to GREEN." `tests/test_integrity.py` enforces structural canonicity; the battery is stdlib `unittest` (zero-dependency policy).

### 6.2 Proposed upgrade (owner decision — a North Star change requires Decision-RTL on adoption)

**TDD-First invariant**, scoped as:

- **Mandatory RED-first** for every change to executable artifacts: `scripts/`, `hooks/`, `tests/`, skills' behavior, template structural changes covered by integrity tests, JSON schema/manifest changes (validated by the test_inspect/test_manage_reports families).
- **Exempt:** prose docs (memos, plans, observations, release notes, README badge block) — no executable surface. But if a doc change alters behavior encoded in a test (e.g., a plan changes guard semantics), the corresponding test is extended/updated **first**.
- Negative/adversarial cases remain mandatory inside RED (the existing adversarial invariant is subsumed, not replaced).
- "Corresponding agents" = every agent that edits code: dev-lead, workers (flash/same-model), Guardian when writing tests. Dispatcher and Steward do not edit source (Red Zone), so the mandate is structurally scoped — no separate exemption needed.

### 6.3 What is mechanically enforceable vs epistemic

- **Epistemic (not hookable):** that RED truly preceded GREEN — a process fact only the author knows. Do not pretend hooks can verify it.
- **Mechanically enforceable (hook candidates, Tier 2 co-change rules):** a commit touching `scripts/` without a `tests/` change -> ask; skill format files without a `test_integrity` change -> ask; template changes without a sync check -> ask. Co-change heuristics are imperfect (legitimate script-only fixes exist), so policy is `ask`, not `deny`, with an override escape hatch in the style of `META_PROJECT_ALLOW_RED_ZONE`.
- **Battery evidence at close:** the step summary cites the test-run result (already practiced in this repo's telemetry rows).

### 6.4 Decision-RTL obligations if adopted

North Star change -> Decision-RTL recorded in task/commit context per AGENTS.md section 6 (Goal / Affected North Stars / Rationale / Risks & Trade-offs / Verification Result & Impact). Main risk: test overhead on docs-adjacent changes; mitigated by the exemption list.

### 6.5 Open questions (owner) — ANSWERED 2026-12-07, see §8 (Q6, Q7, Q8)

1. Exact exemption scope (`docs/**`, all `*.md` outside `skills/`?).
2. Co-change hooks now, or after the event-matrix probe?
3. Should Wave S/U implementation be the first formally mandated TDD wave? (It already practices adversarial TDD; formalisation costs little.)

---

## 7. Thread 4 — test-execution policy: full runs by necessity, per role (owner idea, 2026-12-07, raised outside the question list)

**Problem (owner's framing):** some checks are redundant for certain roles. Concrete scenario: dev-lead hands a task to subagents; they run the FULL battery after their work; dev-lead accepts — full battery; Guardian verifies — full battery; Steward — full battery again. Full test runs must happen **by necessity, and by the role that needs them, according to the plan** — not implicitly by everyone in the chain.

**Design sketch:**

- The plan (written by the dispatcher in TDD methodology per Q6) declares per lane its check obligation: `targeted` (the specific test classes/modules related to the change) vs `full` (complete battery via `tests/run_parallel.py`).
- Default role-to-check mapping (proposal; a plan may adjust per lane):
  - **Workers/subagents:** targeted only — the RED test classes for their lane plus adjacent modules, plus fast static checks. Never the full battery unless the lane explicitly says `checks: full`.
  - **Dev-lead acceptance:** targeted subset related to the change; full battery only when the lane touches cross-cutting surfaces (hooks, registry schema, shared scripts).
  - **Guardian:** full battery at the wave/acceptance gate — the canonical independent full run, once per wave.
  - **Steward:** does not rerun the full battery; verifies the Guardian's evidence; reruns full only when the tree changed after the Guardian's verification (HEAD moved), otherwise runs CI-relevant checks.
- **Evidence freshness rule:** a full run is valid only while HEAD is unchanged. The step summary/telemetry cites HEAD sha + timestamp of the run (the repo already practices this — e.g., "Battery 828/828 independently rerun"). Roles without a full-run obligation trust fresh evidence and run their own targeted checks only.
- **Cost math:** full battery ≈ 95 s parallel (~12 min serial); targeted checks = seconds. Four full runs per wave is exactly the waste this thread removes.
- **Hook-side support (later, not now):** "no rerun when evidence is fresh" is a textual protocol rule for v1; mechanically, run metadata (HEAD + time) lives in step summaries and intake/Guardian can compare. No new hooks required.
- **North Star relation:** this does not weaken the Adversarial Testing Invariant or verification discipline — it scopes WHEN full runs happen. Independent verification (Guardian) remains a mandatory gate; it just runs once instead of four times.

**Open questions (new, owner):**

1. Does the Guardian's full run stay mandatory at every wave acceptance? (Proposal: yes — it is the independent gate.)
2. Who declares `checks:` per lane — the dispatcher inside the plan (per Q6)? (Proposal: yes.)
3. Should workers be FORBIDDEN full-battery runs, or merely not required? (Proposal: forbidden unless the lane declares `checks: full`.)

---

## 8. Owner decisions (2026-12-07)

All eight open questions answered in chat. Decisions recorded here — they are direction, not build authorization.

| # | Question | Owner decision | Consequence for the concept |
|---|---|---|---|
| Q1 | open-before-work vs close-with-summary | Agreed with the split: repo-writing tasks -> open-before-work mandatory; read-only tasks -> one-shot `--done` is fine | The `[>]` row of a writing task is the in-flight marker other agents orient on; orphaned open rows are picked up by the ping ladder / intake |
| Q2 | Duplicate-open guard: mechanical or textual | Agreed with the middle: same actor + same title already open -> mechanical refuse in `record_step.py`; different actor with a similar open row -> warning to intake, not a hard refuse; legitimate restart -> close the old row first (summary: what broke), then open the new one | `record_step.py` gains one hard refusal; cross-actor duplication stays a coordination decision |
| Q3 | Worktrees: v1 or later | **With worktrees.** Owner clarification: for the current large task, the branch is indicated; any other task opened in parallel is recorded in its own branch, **if the user requires it** (opt-in per task) | Branch/worktree isolation becomes the parallelism mechanism: indicated branch for the main task, per-task branches on demand. The machinery (worktree creation, session cwd binding, egress merge, Steward commit routing) is a future wave with its own Decision-RTL — not a v1 scheduling field |
| Q4 | `touches` mandatory or optional | Agreed | Plans: `touches` mandatory on lanes; ledger rows: optional; unknown surface -> the scheduler serialises (fail-safe default) |
| Q5 | Who arbitrates role contention | **Explicitly declare in the task itself which parts run strictly sequentially and which run in parallel** — ordering semantics live in the task/plan declaration; the scheduler reads declarations, it does not infer them | Dispatcher queue remains as transport-level arbitration (P6 queue semantics), but the sequential/parallel declaration per role is a first-class task field |
| Q6 | TDD exemption boundaries; when to ask | Ask the user **at init**: is TDD needed in this repo at all, together with the agent's recommendation — this cuts off part of the exemption discussion. Then pre-lay the boundaries at least generally. And prescribe for the dispatcher: **if TDD is used in the repo, the plan is written immediately in this methodology** | New init question -> a scenario key (alongside `subagents`, `handoff_relay`, `orchestration`), e.g., `tdd: enabled\|disabled`. Disabled -> TDD-First moot. Enabled -> general boundaries pre-laid (exempt: `*.md` outside `skills/`+`templates/` and `docs/**`; covered: code, skill/template structure via `test_integrity`, registry/schema/manifest), and dispatcher plans are TDD artifacts (RED-first lanes with per-lane test obligations). Surfaces to change when green-lit: init question + scenario schema; dispatcher plan methodology |
| Q7 | Co-change hooks: now or after the probe | Agreed | Event-matrix probe first (closes DIAG-2 and the Bash-matcher liveness question together); co-change hooks land in the first hooks wave after it |
| Q8 | Wave S/U as the first formally mandated TDD wave | **"Let's try it"** | Adoption of the TDD-First invariant = North Star text change (Red Zone `AGENTS.md`) + Decision-RTL — still pending separate owner confirmation at Wave S implementation start; intent recorded here |

---

## 9. Suggested sequencing (not a commitment)

1. Event-matrix probe (prerequisite for everything hooks-side; cheap; closes DIAG-2 and section 2.1 item 1 together).
2. Owner decisions now recorded (§8) — threads 1-4 are ready to fold into a future hooks-wave or Wave S/U plan amendments on the owner's green light.
3. Wave S decisions D1-D11 (owner) remain prerequisites for both topologies regardless of hooks.
4. New candidate waves visible from §8, none scheduled: branch/worktree isolation machinery (Q3); TDD-at-init scenario key + dispatcher plan methodology (Q6); test-execution policy from thread 4 (§7).

---

*Food for thought. Nothing here is authorized for implementation. Owner decisions on all open questions recorded in §8 (2026-12-07) — decisions are direction, not build authorizations. Supersedes nothing; referenced by no plan yet.*