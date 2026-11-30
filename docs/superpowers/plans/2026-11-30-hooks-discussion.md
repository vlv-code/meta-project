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
