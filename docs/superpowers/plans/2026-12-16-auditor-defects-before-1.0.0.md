# Plan: Assignment 12 — The Auditor's Defects Closed Before the Stable Release 1.0.0

**Date:** 2026-12-16
**Status:** Opened by `vlv-code/meta-project::zcode::zc-main::agent-intake-dispatcher` on the owner's decision of 2026-12-16: every defect found by the external audit is closed before `1.0.0` is released
**Scope:** ten defects of the framework's code and documents, each reproduced on `dev` at `3f21ad7`; no new features

---

## 1. Authority and Sources

- The owner's request: triage the auditor's report — what is current, what is applicable, what is not needed. The owner's decision: all of it, before the release.
- The auditor's materials live outside the repository and are not committed: `REVIEW.md` (the full report), `review_checks.py` (nine reproduction checks), `checks.log`, `suite-summary.txt`. The dispatcher read the script line by line before allowing its use: it copies five directories into a temporary directory, makes one local Git commit there and runs the update engine in temporary projects; no network, no writes outside the temporary directory.
- Two independent verifications by the dispatcher's transient subagents on `dev` at `3f21ad7` (scratch copies; nothing written to the tree): nine of the nine claimed defects confirmed. One sub-claim of the first verification was wrong and is not part of this plan: the `.agents/skills/` mirror does carry `references/` (`scripts/sync_templates.py:171–182`); the defect is only in the update engine's install target.
- Two items of the full report were not among the nine: the Linux battery (lane G) and the Codex harness detection (lane D).

## 2. Evidence Base

Line numbers are those of `dev` at `3f21ad7`.

| # | Defect | Site | How it was confirmed |
|---|---|---|---|
| 01 | `restore` reports `restored` and removes the lock while the installed skill stays | journal entry built in `scripts/update_meta_project.py` (`_apply_updates_locked`, line 730), resolved in `_restore_updates_locked` (line 1054); the mapping is `_resolve_target`, `scripts/_update_merge.py:383` | reproduced: `skills/sync-architecture/SKILL.md` installed to `.agents/skills/`, restore skipped it as "target absent" and returned success |
| 02 | Records lost under concurrent writers | `file_lock` removes the lock file after releasing it: `scripts/record_obs.py:98` (unlink at 142 and 157), `scripts/compact_memory.py:46` (88, 103), `scripts/triage_incident.py:135` (169, 184); `scripts/record_step.py:1444` uses the first one | the auditor's Linux stress run: 200 of 300 observations survived (six processes); our verification read the code path |
| 03 | The loopback client of the carrier inherits the environment's HTTP proxy | `scripts/handoff_channel.py:1899` | offline probe: with `HTTP_PROXY` set and `NO_PROXY` unset the opener carries a proxy handler and `proxy_bypass('127.0.0.1')` is false |
| 04 | An empty ConversationService answer is reported as a confirmation | `_ag_conv_rpc` (`scripts/handoff_channel.py:1868`), `_cmd_conv_status` (1991), `_cmd_conv_update` (2035), `_cmd_conv_list` (2089) | loopback server answering `{}`, an empty body, whitespace: all three commands return 0; `conv-update` echoes the requested values as applied |
| 05 | A corrupted registry is treated as a first installation | `_actor_admission_denial`, `scripts/_update_merge.py:297` (`load_registry` at 313) | reproduced: a truncated `.agents/meta-project.json` plus an unregistered actor — apply returned 0 and wrote the component; the inspector classifies the same project `PARTIAL_CORRUPTED` |
| 06 | Skill references install outside the runtime directory | `_resolve_target` (`scripts/_update_merge.py:383`) maps `SKILL.md` and `resources/**` only | reproduced: seven `references/` files landed in the root `skills/`, their `SKILL.md` in `.agents/skills/` |
| 07 | `--components` installs a component without its `requires` | `_filter_bundle`, `scripts/_update_bundle.py:806`; the promise is `skills/update-meta-project/SKILL.md:64`; the opposite contract is ADR #22 | reproduced: the inspector installed alone; its `--help` ends in `ModuleNotFoundError: _common` |
| 08 | The inspector reports `HEALTHY_REGISTERED` with four of the five slices missing | `classify_repository_state`, `scripts/_inspect_classifier.py:120` | reproduced: identical reports before and after deleting `tasks.md`, `architecture.md`, `weak_spots.md`, `observations.md` |
| 09 | The scaffolded `.gitignore` block hides the ecosystem's lock files | `skills/init-meta-project/SKILL.md:102`, `skills/init-meta-project/references/scenarios.md:25`; the lock `TestInitSkillGitignoreScaffold`, `tests/test_check_boundaries.py:1147` | `git check-ignore` under the block: `Cargo.lock`, `poetry.lock`, `yarn.lock`, `uv.lock` ignored |
| 10 | The Linux battery reports 912 false errors | `tests/_write_guard.py:142–151` resolves a relative name against the current directory; `shutil.rmtree` of a temporary directory removes entries as `os.unlink(entry.name, dir_fd=topfd)` | the auditor's run on Linux: 912 errors and 1 failure of 1537 in the standard `python tests/run_parallel.py`; 1535 passed with the guard disabled. Not reproducible on this Windows machine: `dir_fd` is POSIX-only |
| 11 | `--harness auto` does not recognize a Codex session | `scripts/_common.py:69` — `CODEX_AGENT` is the sole marker | the auditor's live Codex session: `CODEX_SESSION_ID` and `CODEX_THREAD_ID` present, `CODEX_AGENT` absent, result `CONTEXT_UNRESOLVED`; the vendor source injects `CODEX_SESSION_ID` into shell commands (`codex-rs/core/src/exec_env.rs`, `inject_session_env`) and `CODEX_THREAD_ID` when a thread id is provided (`codex-rs/protocol/src/shell_environment.rs`), read on 2026-12-16 |
| 12 | First run inside the distribution | the inspector offers `LEGACY_UNREGISTERED` / `adopt_legacy` for the framework's own checkout; four relative profile links of `AGENTS.md` section 7 are dead on `main`; the README promises the Invisible Overlay a clean Git | read and reproduced against `origin/main` at `68d757c`; the profile links remain after the documentation branch (its lines 144–147) |

Not defects, recorded so that nobody re-investigates them: the handoff channel and the update engine take no unlinking lock (unique names, atomic writes, an engine lock that is never deleted); `save_report` has no lock, but different runs write different files.

## 3. Isolation and Order

- The documentation branch of Assignment 11 merges into `dev` in the same main working tree while this Assignment runs. Until the dispatcher announces the merge, no lane touches a path of that branch — the list is `git -C ../meta-project-release-docs diff --name-only 3f21ad7 ee17a9e`; the ones a lane could reach for are `tests/test_check_boundaries.py`, `tests/test_docs_invariants.py`, `tests/test_manifests_and_packaging.py`, `README.md` and `README.ru.md`, `AGENTS.md`, `CHANGELOG.md`, `CONTRIBUTING.md` and `CONTRIBUTING.ru.md`, `skills/relay-handoff/SKILL.md`, `docs/**`.
- **Wave 1, now:** lanes A, B, C (code), D, G. **Wave 2, after the merge:** lanes E, F and the wording of lane C.
- The dev lead changes the working tree and commits nothing. The Steward commits after the Guardian's acceptance.
- Targeted tests during the lanes; the full battery once at the end of a wave, after the dispatcher's notice that the branch is merged, announced to the dispatcher before it starts.

## 4. Lanes

Every lane: the contract is written RED before the implementation, the adversarial cases ride the same phase, the documentation comments at the site tell the truth after the change.

### Lane A — One Lock Protocol; a Lock File Is Never Removed After Release

Contract:
1. One implementation of the file lock for every writer of the shared ledger files (`observations.md`, `tasks.md`, the archive files): `record_obs.py`, `record_step.py`, `triage_incident.py`, `compact_memory.py`. No private copies. It lives in a module of the distribution whose `requires` edges stay truthful in `templates/release_manifest.json`.
2. A writer never removes a lock file after releasing it. The file stays on disk and outside the Git index: this repository ignores `*.lock` already; a user repository is covered by the scaffold block of lane E (`.agents/**/*.lock`).
3. The read-modify-write cycle stays under one lock, as today. What disappears is the window in which two writers hold two different lock files with the same name.

RED first:
- Linux stress test (`skipUnless` Linux): six processes, fifty observations each, through `record_observation` — all 300 unique records are present exactly once. The number before the fix is measured on this machine and recorded in the lane row, whatever it is.
- A third writer while a second one is already waiting: all three succeed, no record lost.
- A compaction and an observation append at the same time: both succeed, no record lost.
- Adversarial: a stale lock file without a holder; the lock file deleted by a third party while held; the holder dying inside the critical section; `record_step` and `triage_incident` on `tasks.md` at once; the lock cannot be created — today's declared semantics stay and are stated in the docstring.
- A lock of its own: no script of the four calls an unlink on a `*.lock` path.

If a lock in `tests/test_integrity.py` or a Red Zone path blocks this design, the lane stops and reports; the owner decides.

### Lane B — The Update Engine Tells the Truth

**B1 (01) — restore.** The journal records the resolved `target` next to the logical `path`; restore reads `target` when it is there. An old journal without `target`: restore resolves the runtime target with the same mapping before it says "target absent". A target that cannot be resolved with certainty gives an explicit partial state — a status other than `restored`, the entry named, the framework lock kept. Third-party edits are preserved as today; the lock is removed only when everything is restored.
RED: a skill component applied to a project with `.agents/skills/`, restore — the file and the lock are gone; the same with an old-format journal; a `resources/**` component; a failure in the middle of an operation, then restore; a file edited by the user after apply — kept and reported.

**B2 (05) — the corrupted registry.** `.agents/meta-project.json` exists and does not parse: every engine action that admits an actor stops before any write to a component, the journal or a report, and names the unreadable registry. A missing registry (a first installation) and a valid registry without roles keep today's behavior.
RED: the corrupted registry plus an unregistered actor — refused, nothing written; the missing registry — the bootstrap as today; the valid registry plus an unregistered actor — `APPLY_REFUSED` as today.

**B3 (06) — skill references.** `skills/<name>/references/**` install to `.agents/skills/<name>/references/**` when the runtime layout is active, like `resources/**`. An update of an installation whose lock holds the old root-level path leaves no second diverging copy: what the engine installed and nobody edited since is moved; what the user edited is kept and reported. Restore removes both layouts.
RED: the seven references — every target under `.agents/skills/`, every relative link of an installed `SKILL.md` resolves; the update of an old lock; adversarial — an old copy edited by the user.

**B4 (07) — `--components`.** `apply` and `plan` refuse a subset with an unmet `requires` before any write and name the missing companions, transitively. `skills/update-meta-project/SKILL.md:64` is corrected to this contract; ADR #22 stands as written. The automatic inclusion of the closure is a change for after `1.0.0`.
RED: `--components scripts/inspect_meta_project.py` alone — refused, the missing companions listed, nothing written; the complete list — success, and the installed CLI answers `--help` with 0 from the user's directory; adversarial — a cycle in `requires` does not hang.

### Lane C — The Antigravity Carrier Fails Closed

**C1 (03).** The loopback client builds its opener with an explicit empty proxy handler; the refusal of redirects stays.
RED: the existing loopback-recorder test with `HTTP_PROXY` pointing at an unreachable address and `NO_PROXY` unset — today the request dies at the proxy; with the fix it reaches the loopback server.

**C2 (04).** `conv-update`, `conv-status` and `conv-list` refuse an empty answer (`{}`, an empty body, whitespace) and an answer about another conversation id. `conv-update` reports success only on the response's own confirmation, or on a separate read-back that shows the requested annotation applied; otherwise `ok` is false, the exit code non-zero, the refusal reason `HANDOFF_RELAY_REFUSED` — and the requested values are never echoed as applied.
RED: `{}`, the empty body, another id, an unchanged value.

**C3 (wording, wave 2).** `skills/relay-handoff/SKILL.md` says which of the two paths — `agentapi` and `conv-*` — reads the CSRF token. The token's value is never read, printed or logged by a lane; names and presence only.

### Lane D — The Inspector Does Not Call a Loss "Healthy"

**D1 (08).** When one of the five canonical slices is absent, the state is not `HEALTHY_*`: `PARTIAL_CORRUPTED`, the absent files in `missing_components`; the recommendation offers restoring the file from Git before anything else. `--facts-digest` keeps its nulls.
RED: the fixture with `tasks.md` deleted — the state changes and the file is listed; each of the five in turn; adversarial — all five present give today's verdict; a scenario that legitimately has no such slice (if the scenario tables know one — verify) is not downgraded.

**D2 (12) — the first run inside the distribution.** When the inspector runs in the framework's own checkout — the distribution carries `plugin.json` and no registry — the report carries a `distribution_notice`: nothing is installed here, run the inspector in a target repository. A genuine legacy installation — no `plugin.json` — is unchanged.
RED: the layout `plugin.json` + `AGENTS.md` + no registry — the notice is present; a legacy layout without `plugin.json` — no notice, `adopt_legacy` as today.

**D3 (11) — the Codex signature.** `CODEX_SESSION_ID` and `CODEX_THREAD_ID` lead the Codex signature; `CODEX_AGENT` stays as a fallback, the way the ZCode legacy markers do. The comment block of `scripts/_common.py` records the evidence of this plan.
RED: `detect_host_harness(env={"CODEX_SESSION_ID": "s"})` is `codex`; adversarial — an empty value gives `None`; the other harnesses and their order are unchanged (`tests/test_verify_identity.py`, `tests/test_hooks.py`).

### Lane G — The Write Guard Honors `dir_fd`

Contract: an audit event that carries a `dir_fd` resolves its relative path against that directory. The removal of a temporary entry outside the repository is not a violation; a `dir_fd` write into the repository still is; an event without `dir_fd` keeps today's semantics. A `dir_fd` the guard cannot resolve is treated as inside — a false alarm, never a blind eye.
RED (POSIX-only): `os.unlink("x", dir_fd=<a temporary directory>)` with the current directory inside the repository — no violation (today: a violation); `os.unlink("tasks.md", dir_fd=<the ledger directory>)` — a violation.
Verification on Linux: the CI legs run the serial battery, where the new test runs; after the push, `python tests/run_parallel.py` on the owner's Linux machine is expected to give 0 errors.

### Lane E — The Scaffold Stops Hiding the Ecosystem's Lock Files (wave 2)

`skills/init-meta-project/SKILL.md:102` and `skills/init-meta-project/references/scenarios.md:25`: `*.lock` becomes `.agents/**/*.lock`; the mirrors are regenerated (`python scripts/sync_templates.py --write`, then `--check` at 0 drift). The lock in `tests/test_check_boundaries.py` (`TestInitSkillGitignoreScaffold`, line 1147) is flipped to the new contract — the bare `*.lock` absent, the narrow pattern present — and a real `git check-ignore` test joins it: `Cargo.lock`, `poetry.lock`, `uv.lock`, `yarn.lock` are not ignored; `.agents/project_knowledge/observations.md.lock` and `.agents/update-engine.lock` are. The skill keeps "append-if-absent, never overwrite": an existing user rule is never removed.

### Lane F — The Documents Tell the Truth (wave 2)

- **F1 (12).** `README.md` and `README.ru.md` (line-locked) and the landing in both dictionaries: the Invisible Overlay is experimental; it keeps `AGENTS.md` and `.agents/` out of Git; the scaffold also edits `.gitignore` and deploys `scripts/`, which stay visible. A text lock, RED first.
- **F2 (12).** `AGENTS.md` section 7: the four profile links become absolute URLs to the `dev` branch — the distribution carries no `.agents/team/`. A link-integrity lock: every relative link of the packaged passport resolves in the distribution (`DIST_PATHS`).
- **F3 (12).** `README.md` and `README.ru.md`, "Repository Inspection": inside the framework's own checkout the inspector reports the distribution notice; the documented `CONTEXT_UNRESOLVED` line is the answer for a target repository.
- **F4.** The Active Objective of `.agents/project_knowledge/tasks.md` still names `1.0.0-beta.7` — the dispatcher corrects it.
- **F5.** `CHANGELOG.md` under `[Unreleased]`: the fix entries, at the commit step. `docs/release_notes_v1.0.0.md` and the landing's "new in 1.0.0" list name the closed defects, shortly.

## 5. Acceptance — the Guardian

Per wave:
- the RED-to-GREEN replay of every new lock on the pre-lane tree; the adversarial cases present; every changed assertion named with its reason — a lock is never weakened to match broken code;
- the auditor's own nine checks on a scratch copy of the tree under test (`review_checks.py`, read by the dispatcher, run from outside its directory with the path as the argument): eight pass and one is skipped on Windows (`test_02` is Linux-only); the numbers are recorded;
- the full battery in the tree under test; `python scripts/sync_templates.py --check` and `--check --prompts` at 0 drift; `python scripts/check_boundaries.py --boundaries .agents/project_knowledge/boundaries.md --audit-tree` at 100 percent.

## 6. The Commit Service and the Release Gate

- The Steward commits after the Guardian's acceptance: conventional commits per lane group; the CHANGELOG entries; a Decision-RTL where a contract changed — the lock protocol of lane A and the refusal contract of B4.
- No Red Zone path is planned. If a fix needs `scripts/check_boundaries.py`, `tests/test_integrity.py`, `.gitignore` or a workflow, the lane stops and reports; the owner decides.
- `1.0.0` is released after this Assignment is closed, on the owner's word.

## 7. Not in This Assignment

After `1.0.0`: the handoff queue addressed to an installation rather than a role; one computed pointer to the active task; the measurement of what an agent really reads, in tokens; the automatic inclusion of the `requires` closure; an overlay recipe with a really clean `git status`; the `SessionStart` response format against a live Codex client; the Codex automation. Proposed to the owner separately: a CI leg that runs the parallel battery on Linux (a workflow change, Red Zone). A larger refactoring — no, the auditor's own advice. Reading Agent Context Kit and the two papers is the owner's leisure, not a task.

## 8. Constraints

- Zero external runtime dependencies; the standard library of Python 3.10+.
- The dev lead and the Guardian commit nothing, push nothing, tag nothing.
- No path of the documentation branch before the merge notice.
- Ledger rows with `--assignment 12` while Assignment 11 is open too; a row without the flag lands under the newest open Assignment.
- Nobody writes to the tree while a full battery runs in it; the battery reports a mutation as `rc=3`.
