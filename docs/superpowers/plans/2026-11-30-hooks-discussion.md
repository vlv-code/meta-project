# Hooks Potential for Meta-Project — Discussion Log

**Date:** 2026-11-30
**Author:** agent-dev-lead (zc-main) + owner, working discussion
**Status:** DISCUSSION ONLY. Owner decision 2026-11-30: no implementation work in this direction for now; this file is the single place to accumulate and discuss hook ideas until a wave is agreed.
**Scope:** what else the thin hooks layer (`hooks/dispatch.py`) can enforce mechanically, beyond the shipped Wave Z3 / Z3.1 / Z3.2 guards.

---

## 1. Baseline — shipped guards and what is actually live

| Event | Shipped guard | Liveness (evidence 2026-11-30) |
|---|---|---|
| `SessionStart` | context banner (harness, state, slices), epistemic check | live in ZCode (log: `hook.session_start_context.resolved` completed, x11 on 30.11) |
| `PreToolUse` on `Edit\|Write\|MultiEdit` | zone gate: red/black → deny (or `ask`), yellow → allow (+ opt-in read gate) | live in ZCode (log: 79 x `hook.run.allowed`, 29–30.11) |
| `PreToolUse` on `Bash` | deny `git commit --no-verify\|-n`, `git push --force\|-f\|--force-with-lease` | 0 log records for the `Bash` matcher in 2 days — HYPOTHESIS: not fired for Bash in ZCode (or not logged) |
| `PostToolUseFailure` | circuit-breaker hint at >=2 same-tool failures / 5 min | no live records observed |
| `PostToolUse` | read journal (opt-in `--with-read-gate`) | not observed |
| `PreCompact` | unverified probes + memory-size advisory | unsupported event in ZCode (official guide, §2.3) |
| git pre-commit (`check_boundaries.py --staged`) | staged boundary gate | not installed in the dev clone |

## 2. Verified findings (2026-11-30)

### 2.1 The Bash guard is bypassed by four realistic forms
Probes: commands were passed to `hooks/dispatch.py` as strings (`--harness zcode --event pre-tool-use`); nothing was executed.

| Command | Result |
|---|---|
| `git commit --no-verify -m x` | deny (control) |
| `git push --force origin main` | deny (control) |
| `git commit` + line break + `--no-verify` | allow |
| `git push origin dev` + line break + `--force` | allow |
| `git commit -nm "x"` | allow |
| `git "commit" "--no-verify" -m x` | allow |

Outside the two patterns everything passes: `git push origin +dev:main`, `git push --mirror`, `git push --delete`, `git reset --hard`, `git rebase -i`, `git filter-branch`, `git filter-repo`, `git branch -f`, `git update-ref`, `git commit --amend`, `git -c core.hooksPath=/dev/null commit`, `rm -rf .agents/team/<role>`, `echo x > scripts/check_boundaries.py`, `sed -i`, `tee`, `mv`, `python scripts/update_meta_project.py apply` (no `--plan-file`), `pip install`, `git tag`, a subagent launch.

Root cause: two single-line regexes at `hooks/dispatch.py:432-435` (`.*` does not cross a line break; `\s-n\b` misses combined short flags; quoting is ignored). Agents write multi-line commands routinely.

### 2.2 In ZCode only the edit gate is live
Source: `~/.zcode/cli/log/zcode-2026-11-29.jsonl`, `zcode-2026-11-30.jsonl`, records of module `core.hooks`:
- 79 x `hook.run.allowed`, matcher `Edit|Write|MultiEdit`, source `plugin.meta-project@meta-project.PreToolUse.0.0`;
- 0 records with the `Bash` matcher over two days;
- `SessionStart` context resolved (module `core.runtime`) — x4 on 29.11, x11 on 30.11.

### 2.3 ZCode event and config model differs from `hooks/README.md` and `hooks/install.py`
Source: official `zcode-guide` skill `diagnosing-hooks` (0.3.0, on disk).
- Exactly seven events: `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PermissionRequest`, `PostToolUse`, `PostToolUseFailure`, `Stop`. `PreCompact`, `SubagentStop`, `Notification` are **not** supported.
- `SessionStart` match values: `startup`, `resume`, `clear`, `compact` — a post-compact advisory can ride on `SessionStart` + matcher `compact`.
- Configuration-file hooks live in `~/.zcode/cli/config.json` or `<repo>/.zcode/config.json` / `zcode.json`, shaped `hooks.events.<Event>`, and are **disabled by default** (`hooks.enabled: true`). Plugin `hooks/hooks.json` hooks are enabled automatically.
- Matcher = case-sensitive regex against the tool name (`Bash`, `Read`, `Write`, `Edit`, `Agent`; aliases `Task` <-> `Agent`, `ApplyPatch` -> `Write`/`Edit`).
- Output: strict JSON schema (extra keys fail validation); exit `2` blocks; `additionalContext` is injected into the conversation; `PreToolUse` may return `allow`/`ask`/`deny`; `Stop` may request continuation (up to three times); `async` has no effect — hooks run inline.

Gaps in our layer: `hooks/README.md` lists `PreCompact` for zcode; `hooks/install.py` writes the zcode target to `.claude/settings.json` (same as claude-code) including `PreCompact`. HYPOTHESIS: `install --harness zcode` produces a config ZCode does not read — needs one live discriminator. `_emit_response` has no `stop` branch and no advisory channel for an allowed `PreToolUse` (the `context` argument is ignored there).

### 2.4 The edit hook costs ~1.6 s per Edit/Write on the dev host
- ZCode `durationMs` for the edit hook: n=79, min 643 / median 1605 / max 2244 ms.
- Local measurement of `hooks/dispatch.py` (3 runs, Windows): `pre-tool-use` 0.70–0.90 s vs bare Python 0.35–0.42 s.
- Consequence: every new check must be in-process and path/regex-only; profile the dispatcher before adding checks.

### 2.5 No git pre-commit in the dev clone
`.git/hooks` holds no non-sample hooks; `core.hooksPath` is unset. Shell writes into Red Zone are caught locally only by CI.

## 3. Idea catalogue

### Tier 0 — fix what is already "enforced"
| # | Item | Action |
|---|---|---|
| 0.1 | Bash guard | tokenise the command (split on `;`, `&&`, `\|`, line breaks; strip quotes) instead of single-line regexes |
| 0.2 | ZCode | live test of the `Bash` matcher, `PostToolUse`, `PostToolUseFailure`, `Stop`; own install target under `.zcode/config.json`; move the pre-compact advisory to `SessionStart` + `compact` |
| 0.3 | Latency | profile the dispatcher, lazy imports |

### Tier 1 — cheap and deterministic (same `PreToolUse`)
| # | Rule (source) | Trigger -> action |
|---|---|---|
| 1.1 | History rewriting (ADR #23) | `push` with `+refspec`/`--mirror` -> deny; `reset --hard`, `rebase`, `filter-*`, `branch -f`, `update-ref`, `--amend`, `clean -fd` -> ask |
| 1.2 | Zero-data-loss of roles (decommission skill) | `rm`, `rmdir`, `Remove-Item` on `.agents/team/**` -> deny, hint `decommission-meta-project` |
| 1.3 | Engine-owned files | Edit/Write on `.agents/reports/**`, `framework-lock.json`, `update-journal.json`, `update-plan.json` -> deny |
| 1.4 | Red Zone writes through the shell | classify targets of `>`, `>>`, `tee`, `sed -i`, `mv`, `cp` with the same `classify_path` |
| 1.5 | Update agreement gate (update skill) | `update_meta_project.py apply` without `--plan-file` -> ask (the engine treats a fresh plan as approved and prints `[RE-PLANNED]`) |
| 1.6 | Default Closed Tooling | `pip install <pkg>`, `npm i <pkg>`, `pnpm add`, `cargo add`, `go get` -> ask when the scenario declares `zero_dependency_core` |
| 1.7 | Subagent policy (wave in flight) | `Agent`/`Task` -> deny when the scenario is not `subagents: enabled` |

### Tier 2 — skill rules that are text-only today (`ask` or advisory)
| # | Rule (source) | Trigger -> action |
|---|---|---|
| 2.1 | Test emasculation invariant (boundaries.md) | Edit in `tests/**` removing `assert` or adding `skip` -> ask |
| 2.2 | Decision-RTL (AGENTS.md Working Protocol) | Edit in North Stars or in the registry `scenario` -> ask with the five fields |
| 2.3 | Framework-managed files (update skill) | Edit of a file whose sha256 still equals the lock value -> deny "via the update engine" |
| 2.4 | Branch model (ADR #23) | commit on `main` -> deny; tag on `dev` -> ask |
| 2.5 | Template parity (CI step) | Edit in `templates/**` or `skills/*/resources/**` -> `PostToolUse` advisory on drift |
| 2.6 | Skill format canonicity | Edit of `skills/*/SKILL.md` -> advisory when frontmatter / required sections break |

### Tier 3 — session-scoped invariants (need a session identity channel or `Stop`)
| # | Rule (source) | Trigger -> action |
|---|---|---|
| 3.1 | Read-only mode (ground, scan, tune) | session flag -> deny all writes |
| 3.2 | Foreign `notes.md` and foreign annotations (manage rules 4–5) | deny when the session role is not the owner; three roles share `zc-main`, the harness cannot tell them apart |
| 3.3 | Evidence-First (triage skill) | new `FIX` / `root cause` / `proven` line in `tasks.md` with an unverified probe -> deny |

## 4. Owner ideas (2026-11-30) — design notes

### 4.1 Ground the model when it "stumbles"
Mechanic: at a threshold the hook assembles the grounding context itself (the `session-start` builder already does it: identity, state, FACTS vs HYPOTHESES) and injects it into the conversation.
Signals: same tool fails 3x (window exists, threshold 2, advisory only); same file edited 3x; same verification command fails 3x (needs the tool output in the `PostToolUse` payload — not verified for ZCode); hypothesis revised twice without evidence (already computed by `scripts/triage_incident.py` as `thrashing_ids`; `probe` fails closed on it).
Limit: the hook delivers ground Phase 1–2 (identity + state) mechanically; the Phase 3 diagnosis stays the model's work — see 4.4 for using `tasks.md` records as the diagnosis input.
Risk: false positives on legitimate multi-edits of one file -> threshold 3, one trigger per key per session.

### 4.2 Mandatory closeout before the answer reaches the user (`Stop`)
Mechanic: on `Stop` check whether work was done without a record; if so, return "continue" with a reason. ZCode allows up to three continuations.
Check without new events: uncommitted changes exist and `tasks.md` is older than the newest changed file (mtime + `git status` only). More precise: a per-session write journal via `PostToolUse`.
Limit: `notes.md` is private and three roles share `zc-main` — only the shared `tasks.md` can be checked hard; notes and profile telemetry get a reminder when the installation has a single role.
Risk: nagging on trivial edits -> one nudge per session, not a wall.
Rule enforced: AGENTS.md §3 (`tasks.md`: register steps on completion), template DoD step D (telemetry closeout).

### 4.3 Mandatory knowledge refresh when the agent reads a slice
Existing piece: the read journal (opt-in `--with-read-gate`) records what the session read; today it is only a pre-condition for Yellow edits.
- Strict variant (owner wording): on `Stop`, slice read and not written afterwards -> "update or state explicitly that there are no gaps".
- Signal variant: block only on an objective gap —
  - `boundaries.md`: `check_boundaries.py --audit-tree` finds unmapped paths;
  - `architecture.md`: new files under `skills/`, `templates/`, `scripts/`, `hooks/` while the slice is untouched;
  - `weak_spots.md`: a probe was closed with `evidence:` in this session and no entry was added;
  - `observations.md`: the file was edited by hand instead of `record_obs.py`.
Concern: "read => must write" invites filler writes (against No Context Bloat and "without destructive overwriting"). Recommendation: signal variant.
Motivating case (2026-11-30, root cause found the same day): a full battery run rewrote the live `.agents/project_knowledge/tasks.md` (7 closed rows rotated out, CRLF) — a pre-existing unit test called the compaction CLI in apply mode without `--tasks`, so it hit the CWD-relative default, the live file. No guard saw the write; fixed in the test (plus a static call-site hygiene test and LF-preserving writes), see observations 2026-11-30.

### 4.4 Drift diagnosis from `tasks.md` records (owner proposal)
Owner's formulation: "if an entry for the same or a similar task is recorded for the third time — the hook fires and grounds the model."

Why it is a strong signal:
- `tasks.md` is the canonical ledger and every line carries `[<actor_id> @ timestamp]` -> "same task" can be counted **per actor** without the harness knowing the session identity (sidesteps 3.2).
- `scripts/triage_incident.py` already implements this pattern for probes (`--id`, `revisions:`, `trailing_unverified_hypotheses >= 2` -> `thrashing_ids`, fail-closed `probe`). The proposal generalises it from probes to tasks.
- The trigger is the write to `tasks.md` itself (`PostToolUse` on `tasks.md`) -> the grounding context arrives exactly when the third entry is written.

What must be defined deterministically:
- "Same task": (a) object-token similarity of the task text (stdlib only; stop-list of verbs and boilerplate: run, tests, record, verify, step...) with a threshold; (b) shared targets — files/components named in the task or in the checkpoint `done:` links; (c) optional explicit key `(T-17)` in the line for exact matching. Proposed: (a) + (b), key optional.
- "Third time" — three patterns:
  - P1 re-registration: >=3 OPEN entries (`[ ]` / `[>]`) by the same actor with similarity >= threshold;
  - P2 reopen churn: the same entry toggled `[x]` -> `[ ]` >=2 times (needs a within-session journal; `tasks.md` holds only the current state);
  - P3 checkpoint churn: one `- [>]` block rewritten >=3 times while `done:` gained no verified fact.
- Guards against false positives: count only open entries, only inside a recency window, ignore template boilerplate lines. Progress discriminator = new verified facts (`done:` items with links, `evidence:` lines): a normal iterative TDD loop inside one task with a growing `done:` is NOT a violation (Circuit Breaker North Star).
- Action on trigger: inject the grounding digest (identity, last real checkpoint, FACTS vs HYPOTHESES from `triage_incident.py check-tasks`) plus the three entries side by side, and a directive: run `ground-meta-project` in drift mode; register a probe instead of a new FIX task. Optional hard mode: deny new `- [ ] ... FIX` lines by that actor until a probe or evidence exists (triage core rule).
- What the hook cannot do: the Phase 3 conclusion. It supplies the drift evidence mechanically; the model diagnoses.
- Dependency: the signal exists only while `tasks.md` is current -> 4.2 is the enabler.
- ZCode feasibility: trigger needs `PostToolUse` (supported, liveness unverified). Fallback that works today: run the same scan at `SessionStart` (live) and report "possible drift" in the banner.

### 4.5 Cross-role messaging by hook (owner question 2026-12-01)
Owner's example: the Steward commits; the Guardian automatically receives a message carrying the `tune-meta-project` skill.
What a hook is: a shell command that the harness runs on an event inside ONE session. Its only native output is text returned to that same session (`additionalContext`, a permission decision, a `Stop` continuation). Reaching another agent's chat therefore needs a channel.
Detector (harness-agnostic, preferred): git `post-commit` — fires for any commit by any harness or a human; a sibling of the pre-commit dispatcher `hooks/install.py` already installs. Alternatives: `PostToolUse` on a `git commit` tool call, or `Stop` when HEAD moved (harness-dependent; liveness unverified in ZCode).
Channels:
- (A) Handoff inbox (portable): the detector writes a small packet (from, to role, skill, commit range, time, approval state) to a local queue outside the tracked tree; the receiver's hook (`SessionStart`, `UserPromptSubmit` or `Stop`) injects pending packets addressed to its role as `additionalContext` and marks them delivered. Delivery happens the next time the target session is active — an idle chat is not woken up. Needs a role -> session mapping (identity channel, cf. 3.2).
- (B) Native cross-session tools (ZCode; verified from the tool schemas 2026-12-01): `SendToSession(sessionId, prompt)` queues a prompt into an existing session, `CreateSession(project, prompt)` starts one. They are agent tools, not shell commands — no ZCode CLI entry point was found on the machine, so a hook cannot call them directly; it can only nudge its own agent ("you committed; send the handoff packet to session X"). Their contract: "Create or send work only when authorized by the user or an existing delegation." Other harnesses are unverified (Claude Code headless `claude -p` / agent teams — HYPOTHESIS from general knowledge; Antigravity — unknown).
Policy interplay: manage rules 1–2 (User-Driven Passivity, User-Mediated Handoffs) and the scenario's `delegation_level` govern role-to-role dispatch. A hook may deliver a packet; whether the receiver acts on it without the user is exactly what `delegation_level` decides (`strictly_manual` — the packet is shown to the user; `controlled` — one approved delegation plan per batch; `autonomous` — direct).
Value seen on 2026-11-30: a receiver-side hook can attach facts it gathered itself (reflog excerpt, commit SHAs) to the packet, so a handoff rests on evidence rather than on a narrative report.
Open: queue location (local overlay vs committed), role -> session mapping, whether `UserPromptSubmit`/`Stop` fire in ZCode, policy default.

## 5. North Star coverage today

| North Star | Mechanical today | Candidate |
|---|---|---|
| No Context Bloat | `PreCompact` memory-size advisory (dead in ZCode) | 0.2 (`SessionStart` + `compact`) |
| Structural Canonicity and Validation | CI only | 2.5, 2.6 |
| Opportunistic Refresh | none | 4.3 |
| Circuit Breaker & Flow Tracing | `PostToolUseFailure` hint at >=2 | 4.1, 4.4 |
| Evidence-First Triage & Probe Discipline | `PreCompact` advisory (dead in ZCode); `probe` fails closed at >=2 revisions | 4.4, 3.3 |
| Default Deny Boundaries | edit gate (live); Bash guard (bypassable, not live in ZCode); git pre-commit not installed | 0.1, 1.4 |
| Default Closed Tooling | none | 1.6 |
| Adversarial Testing Invariant | none | 2.1 |

## 6. Dependencies and order (proposal, not agreed)
1. Tier 0 — prerequisite for everything event-based in ZCode.
2. `stop` handler + closeout (4.2) — makes `tasks.md` current.
3. Refresh enforcement (4.3) and drift grounding (4.4) on top of 2.
4. Tier 1 path/token guards can run in parallel with 1.

## 7. Open decisions (owner)
- D1: 4.3 strict ("read => write or declare") vs signal variant. Recommendation: signal variant.
- D2: thresholds for 4.4 (3 entries; similarity; recency window).
- D3: does the drift trigger only inject context, or also deny new FIX lines until a probe exists.
- D4: closeout scope — `tasks.md` hard only, vs notes/profile telemetry soft given the identity ambiguity.
- D5: scheduling relative to the subagent-policy wave and its launch-gate follow-up.

## 8. Log
- 2026-11-30 — file created from the working discussion: baseline, verified findings (§2), idea catalogue (§3), owner ideas and the `tasks.md`-based drift diagnosis (§4). No implementation authorised.
- 2026-12-01 — added §4.5 (cross-role messaging by hook: git `post-commit` detector, handoff inbox, ZCode `SendToSession`/`CreateSession` verified from the tool schemas, `delegation_level` interplay). Still discussion only.
- 2026-12-01 — added §9 (automation and simplification candidates: repo measurements plus web findings). Still discussion only.
- 2026-12-01 — added §10 (MCP as a second interface: specification 2026-07-28 facts, neighbours, mapping, costs) and the plugin-mode host-detection finding. Still discussion only.
- 2026-12-01 — owner conclusion on §10: stay with plugin + hooks, no standing MCP layer. Added §11 (MCP towards the harness: Claude Code channels, headless, ZCode has no session API). Still discussion only.

## 9. Automation and simplification candidates (2026-12-01)
Measured on the repository at `ab0ede5`:
- 198 commits on dev, 33 of them (16%) with bookkeeping subjects (record Step, telemetry, docs(tasks), git hygiene).
- Step rows, checkpoints and telemetry rows are hand-typed by every role; on 2026-11-30 alone this produced a step row without a time, a missing step number and a false "telemetry silence" premise.
- Handoff prompts are hand-written for every wave; no generator exists.
- Six `VALID_*` tables are duplicated between `scripts/verify_identity.py` and `scripts/_report_models.py`.
- `tests/run_parallel.py` exists, but the operational docs (boundaries.md, update and scan skills) still prescribe the serial battery: about 12 min serial versus about 2 min parallel.
- No suite-wide guard against tests writing into the real tree (the audit-hook guard exists only in the inspector).
- CI does not run on `dev` pushes: `ci.yml` triggers on push to main and on PRs, and main is only ever updated by the sync bot with `GITHUB_TOKEN`.
- Framework tooling is 13,340 LOC; tests are 19,889 LOC.

### 9.1 Automate
| # | Candidate | Today -> proposal |
|---|---|---|
| 1 | Ledger writes | hand-typed rows -> `record_step` CLI: validated actor, automatic timestamp, one atomic write of the task row + checkpoint + own-profile telemetry row (the pattern of the `bd` CLI, stdlib only) |
| 2 | Handoff packets | hand-written prompts -> a generator that collects the facts itself (diff stat, battery result, gate outputs, raw `git log` and reflog) |
| 3 | Battery integrity | nothing -> suite-wide write guard (`sys.addaudithook`, reusing `enforce_read_only`) plus a tree hash before and after the run |
| 4 | CI on dev | no runs -> `push: branches: [dev]` (Red Zone, one line) |
| 5 | Passport rollout | ad-hoc edits -> a command that rolls changed template lines into the live passports |
| 6 | Architecture map | hand-maintained bullets -> generated skeleton from the manifest and docstrings, narrative kept in marked regions |
| 7 | Compaction safety | manual -> verification that rotated rows equal archived rows before and after apply |
| 8 | Claude Code events | 5 events wired -> `TaskCompleted`, `SubagentStop` (assistant count), `PostCompact` (grounding), `SessionEnd` / `TeammateIdle` (closeout) are native there |

### 9.2 Simplify
| # | Candidate | Note |
|---|---|---|
| 1 | Parallel battery as the default | document `tests/run_parallel.py` wherever the serial command is prescribed |
| 2 | Single source for `VALID_*` tables | move the six tables to `scripts/_common.py` (ADR #22 pattern; Wave J lesson about duplicated detectors) |
| 3 | Policy text mapping | one formatter shared by the inspector and the hook |
| 4 | Harness entry files | generate thin per-harness files (`CLAUDE.md` and the like) from `AGENTS.md` (the idea of rulesync; stdlib, opt-in) |
| 5 | ZCode install target | drop the unsupported `PreCompact`, write the real config (item 0.2) |

### 9.3 Web findings (verified against the source unless marked)
- Cursor >= 3.15.6: commits from the Source Control panel silently skip all git hooks — the bundled git extension injects `core.hooksPath` pointing at the null device; confirmed by Cursor staff, still present in 3.17.21; workaround: commit from the terminal. A git pre-commit gate therefore cannot be the only layer. In this repository today it is not installed at all, CI does not fire on dev, and ZCode runs only the Edit/Write gate.
- Claude Code hooks (official docs): 33 events; `additionalContext` is delivered on SessionStart, UserPromptSubmit, tool events and Stop; no documented cross-session injection; `onFailure: block` gives fail-closed gating.
- Claude Code agent teams (experimental, disabled by default): shared task list (pending / in progress / completed, dependencies, file-locked claiming) plus per-agent inbox JSON files and direct messages; validates the inbox design of 4.5; token cost scales linearly, 3-5 teammates recommended; no automatic worktrees.
- claude-code-action: an agent on the runner triggered by `@claude`, issue assignment or a schedule — a GitHub-level reviewer; external and it needs an API key, so opt-in only (Default Closed Tooling).
- `core.hooksPath` plus a versioned `.githooks/` directory: the standard zero-dependency practice, but it conflicts with husky/lefthook and is defeated on Cursor UI commits — not a replacement for the installer.
- Beads (`bd`): a CLI-first structured tracker that replaces markdown TODO lists; Go plus a database — adopt the pattern, not the dependency.
- rulesync: a Node CLI that generates per-agent configuration from one source — adopt the idea natively.

## 10. MCP as a second interface (owner question 2026-12-01)
Facts, specification 2026-07-28 (official architecture and tools pages):
- Server primitives: Tools, Resources, Prompts. Client primitive: Elicitation (`elicitation/create`, also inside a tool call through `InputRequiredResult`). Roots, Sampling and Logging are deprecated as of 2026-07-28.
- Stateless protocol with a mandatory `server/discover`; change notifications travel over opt-in `subscriptions/listen` streams; tools may return `structuredContent` with an `outputSchema`, `resource_link` items and embedded resources; `ttlMs` / `cacheScope` caching hints; a Tasks extension for long-running calls.
- "There SHOULD always be a human in the loop with the ability to deny tool invocations"; clients must treat tool annotations as untrusted unless the server is trusted. Transports: stdio and Streamable HTTP.
- A stdlib-only server is feasible: newline-delimited JSON-RPC 2.0 over stdio (several published no-SDK implementations).

Neighbours:
- Basic Memory: Markdown files are the source of truth, exposed through annotated MCP tools (read-only / destructive / idempotent hints), no vector database; grammar of entities, observations and relations.
- Beads: CLI-first; `bd init` writes AGENTS.md guidance ("do not use markdown TODO lists") and installs hooks for Claude Code, Codex and Cursor; `bd prime` injects context; Dolt sync; a `beads-mcp` package exists.
- Task Master: 36 MCP tools in tiers — "all" about 21,000 tokens, the 7 core tools about 5,000.
- Serena: symbol-level retrieval and editing tools plus a memory system; "cross-file operations collapse into one atomic call".
- Field consensus: static files for always-on rules, MCP for queryable knowledge and actions.

What meta-project has today: 10 skills (prose procedures), 11 user-facing CLIs, hooks on 5 events with six harness-specific schemas, knowledge slices as Markdown, JSON reports. Agents read files and run CLIs; results are human text or `--json`.

Mapping and proposals:
- P1 read-only tools — `inspect`, `check_tasks`, `classify_path`, `identity`, `sync_check` — with structured output and `readOnlyHint`.
- P2 write tools wrapping the same fail-closed code — `record_step`, `record_observation`, triage `probe` / `record-evidence` / `promote` — with destructive and idempotent hints.
- P3 knowledge slices as resources with subscriptions: the read gate becomes event-driven (the harness is told when `tasks.md` or `architecture.md` changed).
- P4 prompts: handoff packets (Guardian, Steward) and Decision-RTL generated from live facts instead of hand-written.
- P5 elicitation for the init scenario agreement (five dimensions) and update-plan approval, where the harness supports it; conversation stays the fallback.
- P6 slimmer skills: procedural steps become tool calls.

Costs and limits:
- Tool schemas are paid on every session (Task Master numbers above): keep 8–10 lean tools.
- Spec churn (deprecations in 2026-07-28); harness support for resources, prompts and elicitation varies — in ZCode tools are verified live, the rest is unverified.
- Hooks cannot be replaced: PreToolUse is a harness-level event, tools are model-invoked.
- Default Closed Tooling: an opt-in component; a stdlib implementation must be validated per harness.

Recommendation: start with a read-only stdio server dogfooded in ZCode and Claude Code, measure the size of `tools/list`, then prompts, then write tools.

Side finding (2026-12-01): in plugin mode the dispatcher never detects the host harness. `hooks/dispatch.py` imports `_common.detect_host_harness` at module level (lines 25-31), before the handler puts `framework_root/scripts` on `sys.path` (line 189); in script mode the import fails silently (`detect_host_harness = None`), so with the manifest's `--harness claude-code` every ZCode session starts with `HEALTHY_NEW_HARNESS | Installation=unbound`. The tests import the module in package mode and stay green. Fix shape: resolve the helper inside the handler after the path setup, plus a subprocess test that runs the dispatcher in script mode.

## 11. MCP towards the harness (owner question 2026-12-01)
Owner's question: instead of exposing meta-project through MCP, reach the harness itself through MCP — sessions, messages, hook setup and verification. Two directions matter: harness -> meta-project (hooks, already built) and meta-project -> harness (the open gap of 4.5).

Verified 2026-12-01:
- Claude Code "channels": "A channel is an MCP server that pushes events into your running Claude Code session." The event arrives in the open session as a `<channel source="...">` event; replies go back through the channel's own `reply` tool; an optional permission-relay capability forwards permission prompts. Constraints: research preview (flags hidden, protocol may change); the session must be started with `--channels plugin:<name>@<marketplace>`; a custom server needs `--dangerously-load-development-channels` in `server:<name>` form; events only arrive while the session is open; official channel plugins need Bun.
- Claude Code, other ways in: headless `claude -p` with `--resume` / `--session-id` / `--fork-session` / `--bg`, JSON or stream-json output; `--cloud` can queue a message into an existing cloud session with `-p`; `--permission-prompt-tool` lets an MCP tool answer permission prompts in non-interactive mode; Remote Control (`claude remote-control`) controls a session from claude.ai. The current docs do not describe Claude Code running as an MCP server.
- ZCode: the official guides on disk (0.3.0) document no CLI, headless mode, remote control or session API; the user config holds plugins only (MCP servers and hooks arrive through plugins). The only meta-project -> harness path is the agent's native session tools (`SendToSession`, `CreateSession`), which neither a hook nor a CLI can call. Cursor, Gemini CLI, Copilot and Antigravity were not checked.

What a narrow Claude Code adapter would add: instant handoff delivery into the receiving role's open session (the 4.5 inbox becomes a push), the verdict flowing back through the `reply` tool, policy answers through the permission relay, and headless role runs driven from a script (CLI, not MCP) under the scenario's `delegation_level`.

Limits: one harness out of six; a research preview; a per-session opt-in flag; token cost of every auto-triggered run. The hooks direction stays the only universal one.

Recommendation: no generic "MCP to the harness" layer. If handoff latency matters, build the channel server for Claude Code as an opt-in component and record harness capabilities (`channels`, `headless`, `session_tools`) in the inspector's capability matrix so roles know what their harness can do.
