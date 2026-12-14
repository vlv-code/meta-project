# Post-wave cleanup and release `1.0.0-beta.7`

**Date:** 2026-12-14
**Author:** agent-intake-dispatcher (zc-main), drafted on the owner's request
**Status:** v1.1 (2026-12-14) — approved by the owner on the dispatcher's presentation; gates G1–G6 answered as recommended (§3); Assignment 5 carries the lanes
**Base:** dev @ `0c74c69`, 73 commits ahead of `origin/dev` (`a4495b9`, remote head confirmed by `git ls-remote`); battery 1413 tests / 299 classes / 0 failures / 0 errors / 2 skipped; the tree carries the uncommitted records of the E2 opt-in (6 paths), the records of the drafting (the Step 254 row with its telemetry, one observation row in `observations.md`) and this plan.

**Goal:** ship the Wave S tail and Wave U as release `1.0.0-beta.7`, bring the installed ZCode plugin to it, and close the hygiene backlog the waves left in the ledger, the knowledge slices and the stored prompts.

**Architecture:** two stages behind one rule that fixes the order — the installed plugin is a copy of `main`, and `main` is rewritten by `sync-dist` after every push to `dev`; so the version bump and the release notes land on `dev` before the push, the push is one, and the plugin is updated once. Stage 1 ships (C1–C9), stage 2 cleans (C10–C14).

**Tech Stack:** Python 3.10+ standard library only, Markdown, GitHub Actions (`ci.yml`, `sync-dist.yml`, `release.yml`), ZCode plugin management.

**Spec:** `.agents/project_knowledge/tasks.md` — Assignment 4 and the open points of Steps 234, 251 and 252; the telemetry row of Step 253 in `.agents/team/agent-intake-dispatcher-zc/profile.md`; the OPEN entries of `.agents/project_knowledge/weak_spots.md`; the Wave U plan `docs/superpowers/plans/2026-12-07-wave-u-interaction-topologies.md` (§0.2 Tail 1, §6 E4).

**Execution:** role team under `route`, one task in flight, work moves by Handoff Packet; each lane names its executor and its gate; every executor opens and closes its own row with `scripts/record_step.py`.

## Global Constraints

- Zero-dependency core: Python standard library only, in code, tests and tooling.
- TDD-First and the Adversarial Testing Invariant for every lane that changes code or a template; docs-only lanes are exempt where no testable contract exists; a lock that pins the old state moves in the same RED→GREEN step, never weakened.
- Zones per `.agents/project_knowledge/boundaries.md`; a Red Zone path only with the owner's direct confirmation.
- Nothing is pushed without the owner's word; a commit service commits only its own hunks and runs the battery on the staged tree (the rule of 2026-12-08 for two roles in one working tree).
- Canonical docs are English; `CHANGELOG.md` keeps its bilingual headings (`Added / Добавлено`).
- No foreign-script fragments in user-facing text (owner correction of 2026-12-07).

## 0. Summary

| Stage | Lanes | Result |
| :--- | :--- | :--- |
| 1 — ship | C1–C9 | records committed, `1.0.0-beta.7` released, plugin updated and verified live |
| 2 — clean | C10–C14 | knowledge slices true again, the stored prompts name the right profile, the registry label matches the team, the CRLF writer fixed |

## 1. Evidence base (verified 2026-12-14, read-only)

| # | Fact | Evidence |
| :--- | :--- | :--- |
| 1 | Repository tooling is green | battery 1413/299/0/0/2 in 148 s; `verify_identity.py --check` 0 errors; boundary audit 100% (267 files: 87 Green, 167 Yellow, 13 Red); `sync_templates.py --check` 0 drift and `--check --prompts` 0 drift over 8 prompts; `compact_memory.py --dry-run` nothing to compact; `triage_incident.py check-tasks` 0 unverified; `record_step.py --assignment-recount --dry-run` 4 of 4 status lines true |
| 2 | Uncommitted at drafting: 6 paths, all E2 opt-in records; the drafting added `.agents/project_knowledge/observations.md` (one row) and this plan — 8 paths for C1 | modified `.agents/project_knowledge/tasks.md`, `.agents/team/agent-intake-dispatcher-zc/profile.md`, `.agents/reports/zc-main/init/latest.json`, `.agents/reports/zc-main/manage/latest.json`; untracked `.agents/reports/zc-main/init/init-20261214T042133Z-338853e4.json`, `.agents/reports/zc-main/manage/manage-20261214T043335Z-ce74e4b4.json` |
| 3 | Unpushed: 73 commits, 0 behind, six days (2026-12-09 … 2026-12-14) | `git rev-list --left-right --count origin/dev...HEAD` = `0 73`; `git ls-remote origin refs/heads/dev` = `a4495b9` = the local tracking ref; no Red Zone path in the range; `check_boundaries.py --diff origin/dev --allow-red-zone`: 98 files, all conform |
| 4 | Release state | `templates/release_manifest.json` `framework_version` and the newest tag are `1.0.0-beta.6`; the tag is contained in `origin/main`; `origin/main` lacks 178 commits of `origin/dev`; `CHANGELOG.md` `[Unreleased]` lists Steps 188, 189, 192 and 194 and nothing for Steps 200–253 |
| 5 | Version carriers | `templates/release_manifest.json` (the single source), `.claude-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `gemini-extension.json`, `plugin.json`; the two READMEs carry no literal version |
| 6 | Release mechanics | `sync-dist.yml`: a push to `dev` (paths-ignore `.agents/**`, `docs/superpowers/**`, `docs/archive/**`, `.agents/project_knowledge/**`) mirrors the dist cut into `main`, runs the battery on the mirrored tree and pushes `main`. `release.yml`: a pushed `v*` tag must equal the manifest version and the newest `CHANGELOG.md` section; publishes the source and dist zips as a GitHub prerelease; the tag push is the manual gate |
| 7 | The plugin chain | ZCode marketplace `meta-project` is `{"source": "git", "url": "https://github.com/vlv-code/meta-project.git"}`, default branch `main`; installed `meta-project@meta-project` 1.0.0-beta.5 (`source: "./"`), the marketplace copy refreshed 2026-12-08T04:10Z and holding 1.0.0-beta.5. `interaction_mode` in `scripts/verify_identity.py`: marketplace copy 0, `origin/main` 0, HEAD 14. The installed plugin's inspector answers `PARTIAL_CORRUPTED` with `registry invalid: Installation 'zc-main' orchestration carries unsupported fields: interaction_mode`; its banner reads `PARTIAL_CORRUPTED | Installation=unbound` with 4 false unverified items; the repository hook reads `HEALTHY_REGISTERED | Installation=zc-main` |
| 8 | Ledger | Step 253 closed at 11:35; Assignment 4 is open at 8 of 8 (closable); the Active Objective still names the E4 confirmation as remaining, E4 landed at Step 251 (`fa13821`) |
| 9 | Reports of zc-main | init `init-20261214T042133Z-338853e4` and manage `manage-20261214T043335Z-ce74e4b4` completed, not stale, their three input fingerprints equal the current registry, boundaries and passport; launch section: 4 roles verified, `interaction_mode: route` |
| 10 | Knowledge slices lag | `weak_spots.md` lines 17 (Step 192, points b and c), 21 (lane U4) and 29 (stored prompts predate rule 5) read OPEN after the work that closed them (Steps 248, 243, 175 and lane U3); `observations.md` carries no row on the plugin validator and `interaction_mode` |
| 11 | Step D path of the stored prompts | `templates/team/system_prompt.md:38` renders the telemetry path as `.agents/team/{{ROLE_ID}}/profile.md`; `.agents/team/agent-intake-dispatcher-zc/system_prompt.md` carries the ag-main path while the binding names the zc profile; the three other zc prompts carry their `-zc` path; no test pins the line |
| 12 | Registry label of zc-main | `.agents/meta-project.json` lines 28–29: `collaboration_model: triad`, description "Primary ZCode environment (3 roles: canonical triad)", while four roles are bound on zc-main; no test pins either value |

## 2. The order that cannot move

1. The version bump and the release notes land on `dev` **before** the push. Otherwise `main` carries Wave U under the label `1.0.0-beta.6`, and a plugin update in that window installs a mislabelled copy.
2. One push: `dev` → `sync-dist` → `main` → the tag on the synced commit → the Release workflow.
3. The plugin is updated only after `main` carries the new version. An update today installs `1.0.0-beta.6`, whose validator lacks `interaction_mode` as well, so the false banner would stay.
4. Hooks and skills load at session start: the verification of the update runs in a fresh session.

## 3. Owner gates

| Gate | Question | Recommendation |
| :--- | :--- | :--- |
| G1 | Push timing: one push after C5, or push right after C1 | One push after C5: `main` never carries a mislabelled build and the plugin is updated once. Until then a bundle outside the repository is the backup: `git bundle create ../meta-project-dev-2026-12-14.bundle dev`. The alternative (push after C1) gives the backup and the CI feedback today at the price named in §2.1 |
| G2 | Label of zc-main in the registry | `collaboration_model: quad` and the description "Primary ZCode environment (4 roles: triad + agent-intake-dispatcher, orchestrator-hosted)", the ag-main wording; the init report goes stale by fingerprint and is re-run after the edit |
| G3 | An ADR for the TDD-First North Star | Yes: ADR #28 in `docs/decisions_and_roadmap.en.md`, in stage 1 so it ships in `1.0.0-beta.7`, with a heading lock of its own (the Decision-RTL is on record in Step 251; `required_adrs` is a presence check, Step 234) |
| G4 | The CRLF writer fix | Stage 2: real (the two `latest.json` files show CRLF again today) but no reason to hold the release |
| G5 | Hygiene paths missing from the template `boundaries.md` (`weak_spots.md`, the 2026-12-08 entry, point a) | Out of this cleanup: the file is Red Zone and the choice between wording and mapping is a separate decision |
| G6 | Wording of the Active Objective | "Post-wave cleanup and release — stage 1 ships `1.0.0-beta.7`, stage 2 closes the hygiene backlog (plan: `docs/superpowers/plans/2026-12-14-post-wave-hygiene-and-release.md`)"; start date 2026-12-14, initiator User |

**Owner decisions (2026-12-14, on the dispatcher's presentation of this plan):** every gate as recommended — G1 one push after C5; G2 `quad` with the ag-main wording; G3 ADR #28 in stage 1; G4 the CRLF fix in stage 2; G5 out of this cleanup; G6 the Active Objective as proposed. The push itself (C6) stays behind the owner's word at that step, as the plan's lane says.

## 4. Lanes

### Stage 1 — ship `1.0.0-beta.7`

| # | Lane | Executor | Deliverable | Gate |
| :--- | :--- | :--- | :--- | :--- |
| C1 | Records commit service | Steward | 8 paths: the 6 E2 record paths (§1.2; the two untracked reports staged by name; `tasks.md` and the dispatcher profile also carry the Step 254 row and its telemetry), `.agents/project_knowledge/observations.md` and this plan | battery on the tree as it is staged; `record_step.py --assignment-recount --dry-run` exit 0; `check_boundaries.py --diff HEAD` |
| C2 | Release notes and version | Steward | `CHANGELOG.md`: `[Unreleased]` becomes `## [1.0.0-beta.7] - YYYY-MM-DD` (the release date) holding the four standing entries plus entries for Steps 175–253 (the Wave S tail, ledger stage 2 and its two polish units, lanes U1–U7, tasks T4–T13, the E4 North Star), then a fresh empty `[Unreleased]`; `framework_version` and the four plugin manifests (§1.5) to `1.0.0-beta.7`; `README.md` and `README.ru.md` truth parity for the new commands (`--assignment-open`, `--assignment-close`, `--assignment-mode`, `--assignment-recount`, `close-probe`) and the two guards of `hooks/dispatch.py` | `tests/test_docs_invariants.py`, `tests/test_manifests_and_packaging.py`, `tests/test_integrity.py`, then the full battery |
| C3 | E4 docs tail | dev lead | `docs/framework_philosophy_and_vision.md` §1.2: TDD-First beside the Adversarial Testing Invariant; `docs/decisions_and_roadmap.en.md`: ADR #28 with the TDD lesson (G3); the E4 line of the Wave U plan resolved (confirmed 2026-12-14, landed Step 251, `fa13821`) | the ADR #28 heading lock RED before the entry, beside the #27 lock of `tests/test_wave_u_contracts.py`; the number locks of `tests/test_docs_invariants.py` (`test_highest_adr_matches_roadmap_contents`, `test_english_decisions_contains_key_adrs`, `test_weak_spots_reflects_english_adr_canon`) move in the same step; battery |
| C4 | Acceptance of C2 and C3 | Guardian | Verdict row: the parity locks, the RED replay of the heading lock, the dist battery | PASS; `python scripts/dist_battery.py` exit 0 |
| C5 | Commit service | Steward | The content and the records of C2–C4 | as C1 |
| C6 | Push | Steward, on the owner's word (G1) | `git push origin dev`; CI on `dev`; `sync-dist` on `main` | CI green; the `sync-dist` run green; `git ls-remote origin refs/heads/main` equals the SHA recorded in the row |
| C7 | Tag and release | Steward | `v1.0.0-beta.7` on the synced `main` commit, tag pushed | the Release workflow green; the release page shows `v1.0.0-beta.7` as a prerelease with both zips |
| C8 | Plugin update | owner | Settings → Plugin Management → Discover: the `meta-project` marketplace refreshes from `main`, the plugin card updates to 1.0.0-beta.7; a fresh session afterwards. If the refresh fails to clone (`RPC failed`, `timed out`): ZCode reads the proxy from `ZCODE_HTTP_PROXY` only | `~/.zcode/cli/plugins/installed_plugins.json`: version `1.0.0-beta.7`, `installPath` under `...\meta-project\meta-project\1.0.0-beta.7` |
| C9 | Verification after the update | dispatcher, then Guardian | (a) the new copy's inspector, run directly: `python <installPath>/scripts/inspect_meta_project.py --harness auto --read-only --json`; (b) one direct hook run: `python <installPath>/hooks/dispatch.py --harness claude-code --event pre-tool-use --red-policy ask` on a Red Zone path; (c) the banner of a fresh session; (d) the live plugin acceptance the Wave U plan deferred to after the release (§0.2 Tail 1); (e) the plugin-lag entry of `weak_spots.md` closed with the evidence | (a) `HEALTHY_REGISTERED`, zc-main, `orchestrator-hosted`, `route`; (b) `ask`; (c) `State=HEALTHY_REGISTERED | Installation=zc-main`, no Epistemic Alert; (d) and (e) recorded |

### Stage 2 — hygiene

| # | Lane | Executor | Deliverable | Gate |
| :--- | :--- | :--- | :--- | :--- |
| C10 | Knowledge recalibration | Guardian; the owner's word for the ledger header (G6) | `weak_spots.md`: line 17 to RESOLVED (point b closed by Step 248, point c done by Step 243); line 21 to RESOLVED; line 29 to RESOLVED (Step 175 and lane U3; 0 drift measured on 2026-12-14); line 20 refreshed with the plugin lag and closed by C9; line 23 refreshed with the facts of the launch of 2026-12-14; line 26 point c closed by the release. `observations.md`: the first-message deviation at launch and the archive-and-relaunch remedy; the Step D path mismatch. `tasks.md`: the Active Objective (G6) | the risk part of `scan-meta-project --deep` read before the write; battery (the weak_spots ↔ ADR canon lock among them) |
| C11 | Step D path of the stored prompts | dev lead | `templates/team/system_prompt.md:38` names the profile through the binding (`profile_path` of the actor in `.agents/meta-project.json`) instead of `{{ROLE_ID}}/profile.md`; `python scripts/sync_templates.py --write --prompts` while the template edit is still uncommitted, so the stored lines are replaced as renders of the previous template; a lock that reads Step D of each of the 8 stored prompts against the `profile_path` of its own binding | the lock RED on the dispatcher-zc prompt before the edit, GREEN after; `--check --prompts` 0 drift; battery |
| C12 | Registry label of zc-main | dev lead (G2) | The zc-main block of `.agents/meta-project.json`; an init re-run afterwards | `verify_identity.py --check` 0 errors; the inspector `HEALTHY_REGISTERED`; the latest init report not stale; battery |
| C13 | CRLF writer | dev lead (G4) | `scripts/_report_intake.py`: `save_report` and the `deconflict --apply` passport writes with `newline="\n"`; a byte-level test on Windows | RED first on Windows; battery; `git diff` stops warning about the two `latest.json` files |
| C14 | Commit service and push | Steward; the second push on the owner's word | The content and the records of C10–C13 | as C1 and C6 |

**Owner additions (2026-12-14, evening, after lane C9), outside the lane table:** on the dispatcher's report the owner added two items, both executed by the dispatcher (Step 276) and carried to `dev` by the commit service of C14 with the records of stage 2 — the ledger compaction the Memory Advisory asked for (one run of `scripts/compact_memory.py` with the default flags; Assignment 1 moved to `archive/tasks_archive.md`) and the git pre-commit hook of the clone (`python scripts/check_boundaries.py --install-hook`; the session hooks keep reaching the chats through the installed plugin alone, so no harness configuration was written).

## 5. Verification plan

- Before every commit service: the battery; `sync_templates.py --check` 0 and `--check --prompts` 0; `verify_identity.py --check` 0 errors; `check_boundaries.py --diff HEAD`; `record_step.py --assignment-recount --dry-run` exit 0; `triage_incident.py check-tasks` names no silent role.
- Before the push (C5 to C6): `python scripts/dist_battery.py` on the tree as it is committed.
- After the push: CI green on `dev`; the `sync-dist` run green; the remote head of `main` equals the recorded SHA.
- After the tag: the Release workflow green; the release page shows `v1.0.0-beta.7`.
- After the plugin update: C9 (a)–(e), each one recorded with its output.

## 6. Close-out Assignment (ledger)

- Assignment 4 ("Wave U tail: backfill records, push and release services") closes at the owner's go: its 8 rows are done (backfill records, E4, the E2 opt-in); its push and release move to Assignment 5.
- Assignment 5 opens as "Post-wave cleanup and release 1.0.0-beta.7" with `plan:` this file and `mode: route`.
- One row per lane by its executor; the dispatcher rows record the routings and the owner's answers at the gates.

## 7. Out of scope (left as it is, with the reason)

- The zcode-guide upstream fix — the owner's own tail item, recorded in the telemetry row of Step 253.
- The hygiene paths missing from the template `boundaries.md` — gate G5.
- The hand-typed rows of "Delegated Subtasks and Blockers" (November) — history.
- The ADR-range mentions of CHANGELOG entries and the Russian roadmap that belong to their own time — history, not corrected.
- The `claude/channel` preview; the classification of OffPeak, SendMessage and the Workflow tools; the Q6 follow-up (the init question and the `tdd` scenario key) — recorded as later decisions.
- The four role chats launched on 2026-12-14 keep running on the old plugin code until they are started again; whether to relaunch them after C8 is the owner's call at C9.
