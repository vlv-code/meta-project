# Plan: Antigravity `ag-main` Launch Friction Fixes

**Date:** 2026-12-16
**Status:** Drafted by `vlv-code/meta-project::antigravity::ag-main::agent-intake-dispatcher` on owner confirmation ("1 и 2 делаем"); awaits owner sign-off on lanes before Dev execution.
**Scope:** Close the empirical frictions discovered during the first live `ag-main` (`orchestrator-hosted`, `route`) deployment on `1.0.0-beta.8` (2026-12-16).

---

## 1. Evidence Base (Verified 2026-12-16)

All items below were verified directly against the launcher transcript (`1973b63c-75aa-44b8-b1a0-e0f6852cdeb6`), the 4 spawned role transcripts (`41073f8f`, `4c4d2181`, `3ea1cb25`, `e15b87d5`), `.agents/reports/ag-main/*`, and repository source files:

1. **Chicken-and-egg identity at first launch (`session-launch.md` vs `verify_identity.py` / `SessionStart`):**
   - `handoff_channel.py push` spawns a new conversation with an unknown UUID; `SessionStart` and `verify_identity.py --check` immediately fail closed (`IDENTITY_UNRESOLVED`) because the UUID is not yet in `ag-main/manage/latest.json`.
   - The single-phase sequence in `skills/manage-meta-project/references/session-launch.md` (`start -> confirm -> record`) is unexecutable on Antigravity and forced an ad-hoc two-phase workaround with two manage reports (`manage-20261216T070818Z-0a7b249a.json` + `manage-20261216T071033Z-cb4b6f7c.json`).
2. **`--check --actor` early-return bug (`scripts/verify_identity.py:693-733`):**
   - `if args.actor:` returns at line 731 before reaching `if args.check:`. Passing `--check --actor <ACTOR_ID>` (as written in `session-launch.md:37`) silently skips full registry validation AND Antigravity conversation-id resolution (`resolve_conversation_identity`), returning `rc=0` while `--check` alone returns `rc=1`.
3. **Silent loss & truncation of `system_prompt.md` during launch:**
   - `agent-quality-guardian` (`4c4d2181`) strictly obeyed fail-closed in Phase 1 and never read its initial packet (`h-59c36e21fa7f`); the Phase 2 confirmation packet (`h-4b493cde053d`) did not instruct reading `system_prompt.md` or knowledge slices, so Guardian reached `verified` without loading its prompt or slices.
   - In the other 3 chats (`41073f8f`, `3ea1cb25`, `e15b87d5`), embedding a 10.6–11.1 KB `system_prompt.md` inside a JSON handoff packet caused Antigravity's `run_command` output truncation (~12 KB) to drop 2.4–8.3 KB from the middle (systemic rules 5–9).
4. **Windows PowerShell 5.1 UTF-8 BOM crash (`scripts/manage_reports.py:510`):**
   - `Set-Content -Encoding UTF8` writes UTF-8 BOM; `manage_reports.py` opens `--scenario-file` and `--data-file` with `encoding="utf-8"` and crashes with raw `JSONDecodeError: Unexpected UTF-8 BOM` traceback in `init create`.
5. **CLI inconsistency (`verify_identity.py` lacks `--json`):**
   - `python scripts/verify_identity.py --actor ... --json` exits `2`/`1` with `unrecognized arguments: --json`, unlike `inspect_meta_project.py`, `manage_reports.py`, and `handoff_channel.py`.
6. **Return channel & `session_tools=` ambiguity (`session-launch.md:45-81`):**
   - `session-launch.md` does not name Antigravity's built-in `send_message` tool as the return channel to the launcher conversation or state why `send_message` is excluded from `session_tools=none`.
7. **`handoff_channel.py push` monopoly gap (`scripts/handoff_channel.py:1438-1450`):**
   - `_cmd_push` checks `_require_admitted_actor` only; it does not check `_require_provider_allowed(..., "antigravity-agentapi")` or verify that an active recorded non-dispatcher conversation in `route` mode cannot invoke `push` to bypass the `PreToolUse` `agentapi` CLI guard.
8. **Upstream Antigravity carrier limits (tracked, not fixable in stdlib):**
   - No `ListModels` / `WaitSessions` / `ReadSession` / `RenameSession`; `get-conversation-metadata` returns `"modelName": ""`; `run_command` truncates long stdout; no automatic archiving of a retired dispatcher conversation.

---

## 2. Prerequisites (Phase 0 — Live State Cleanup)

Completed 2026-12-16:
1. **Re-grounded all 4 `ag-main` chats** with direct `read_file` of their full `.agents/team/<role>/system_prompt.md` and all 5 `.agents/project_knowledge/*` slices (`4/4 GROUNDED`, `identity=0 errors`).
2. **Recorded live findings** in `.agents/project_knowledge/observations.md` (via `record_obs.py`) and `.agents/project_knowledge/weak_spots.md`.
3. **Baseline Commit Service (`agent-github-steward`, Step 350):** ran all fast gates (`6/6` exit 0) and full parallel battery (`1513` tests, `315` classes) live inside Antigravity — stopped `BLOCKED` (no commits created, Step 350 open `[>]`) on **3 real Antigravity host-environment & lock failures**, which are now **Lane F0** below.

---

## 3. Implementation Lanes (`Dev ➔ Guardian ➔ Steward`, mode `route`)

### Lane F0 — `agent-dev-lead`: Unblock `ag-main` Live Battery (3 Test Failures from Step 350)

**Root causes verified directly on disk (2026-12-16):**
1. **`tests/test_lifecycle_acceptance.py:625-630`** (`test_scenario_agreement_persisted_in_registry`): `subprocess.run([..., VERIFY_SCRIPT, "--check", "--repo-root", str(self.root)])` passes no sanitized `env`, inheriting host `ANTIGRAVITY_CONVERSATION_ID` from the live Antigravity chat and failing closed with `IDENTITY_UNRESOLVED` (`rc=1 != 0`).
   - *Fix:* pass a clean copy of `os.environ` with `ANTIGRAVITY_CONVERSATION_ID` (and `ANTIGRAVITY_LS_ADDRESS`/`ANTIGRAVITY_CSRF_TOKEN`) scrubbed, so the test verifies the fixture repo regardless of host Antigravity session.
2. **`tests/test_handoff_channel.py:166-181` & `1818-1830`** (`test_absent_ls_address_is_refused_before_any_call`): `_run_cli` builds `env={**os.environ, **env}`, so when `_ag_env(fake, ls=False)` returns a dict omitting `ANTIGRAVITY_LS_ADDRESS`, the host's live `ANTIGRAVITY_LS_ADDRESS` leaks back in (`rc=0 != 2`).
   - *Fix:* pass `env` directly when `_ag_env` already copies `os.environ` cleanly (or support explicit removal / clean `env` in `_run_cli` without overwriting deletions with `os.environ`), plus ensure `ANTIGRAVITY_CONVERSATION_ID` does not leak into non-conversation tests. Verify RED under a simulated `ANTIGRAVITY_LS_ADDRESS` + `ANTIGRAVITY_CONVERSATION_ID` host environment and GREEN after the fix.
3. **`tests/test_inspect_meta_project.py:1719-1735`** (`TestAgentsMdSection7Annotations.test_section_7_role_annotations`): hardcodes `[ag-main: standalone, zc-main: orchestrator-hosted]` against live `REPO_ROOT/AGENTS.md`, which now legitimately reads `[ag-main: orchestrator-hosted, zc-main: orchestrator-hosted]` after the owner-authorized `ag-main` opt-in.
   - *Fix:* move the lock string to `[ag-main: orchestrator-hosted, zc-main: orchestrator-hosted]` (keep full strength, never weaken).

### Lane F1 — `agent-dev-lead`: CLI & Encoding Hardening (`manage_reports.py`, `verify_identity.py`)

**Contract (RED-first + adversarial tests before implementation):**
1. **`scripts/manage_reports.py` — BOM-safe & fail-closed JSON loading:**
   - Read `--scenario-file` and `--data-file` (in both `init create` and `manage create`) using `encoding="utf-8-sig"`.
   - Wrap `--scenario-file` and `--data-file` loading in `init create` with clean error handling (exit 1, clear error on stderr, never raw traceback; refuse non-dict JSON roots just like `manage create`).
   - Tests (`tests/test_manage_reports.py`): UTF-8 BOM `--scenario-file` and `--data-file` succeed (`rc=0`); malformed JSON / missing file / non-object JSON fail closed cleanly (`rc=1`, no Python traceback).
2. **`scripts/verify_identity.py` — fix `--check --actor` + add `--json`:**
   - When BOTH `--check` and `--actor <ACTOR_ID>` are provided:
     - Run full `validate_identity_registry(root)` first (fail closed on registry/profile errors).
     - Resolve and admit `--actor` (`resolve_actor_binding` + `evaluate_actor_admission`).
     - When `ANTIGRAVITY_CONVERSATION_ID` is set and the registry has an antigravity installation, ALSO resolve the conversation id via `resolve_conversation_identity(root, conversation_id)` and fail closed with `IDENTITY_UNRESOLVED` if unresolved OR if the resolved `actor_id != args.actor` (prevents a chat from passing `--check --actor <other_role>`).
   - Keep `--actor` alone (lookup + admission) and `--check` alone (registry + conversation resolution) backwards compatible.
   - Add `--json` flag supporting `--check`, `--actor`, and `--check --actor`: emits a single JSON object on stdout (`ok`, `errors`, `actor_id`, `role_id`, `installation_id`, `status`, `conversation_resolved`) with the same exit codes (`0` / `1`).
   - Tests (existing identity test module in `tests/`): RED-first contract + adversarial tests covering `--check --actor` with unresolved conversation id, mismatched conversation id vs `--actor`, broken registry with valid `--actor`, and `--json` output on pass & fail paths.

### Lane F2 — `agent-dev-lead`: Antigravity Launch Protocol & `push` Monopoly Gate

**Contract (RED-first + adversarial tests before implementation):**
1. **`scripts/handoff_channel.py` — `_cmd_push` preconditions & role-chat monopoly gate:**
   - Enforce `_require_provider_allowed(registry, located, AG_CARRIER_REF)` inside `_cmd_push` (matching `_cmd_delivered`: requires `orchestrator-hosted` binding on an `antigravity` installation).
   - Enforce dispatcher monopoly inside `_cmd_push`:
     - Sender `--from-actor` must be bound to `DISPATCHER_ROLE_ID` (`agent-intake-dispatcher`).
     - When `ANTIGRAVITY_CONVERSATION_ID` is present in the environment and resolves (via the latest manage report `launch` section) to a recorded non-dispatcher role chat in `route` mode, refuse `_cmd_push` fail-closed (`HANDOFF_RELAY_REFUSED`, exit 2) even if the caller passes the dispatcher's `--from-actor`!
     - An unrecorded bootstrap conversation (not in any `launch` section yet) calling `_cmd_push` with the admitted dispatcher `--from-actor` remains permitted so initial `manage` deployment works without chicken-and-egg deadlock.
   - Tests (`tests/test_handoff_channel.py`): non-dispatcher `--from-actor` refused; non-hosted / non-antigravity installation refused; recorded non-dispatcher `ANTIGRAVITY_CONVERSATION_ID` impersonating dispatcher `--from-actor` in `route` mode refused; recorded dispatcher id and unrecorded bootstrap dispatcher admitted.
2. **`skills/manage-meta-project/references/session-launch.md` (+ mirror sync):**
   - Document the **two-phase Antigravity launch**:
     - Phase A (Bootstrap): send a short activation packet that tells the role to read `.agents/team/<role_id>/system_prompt.md` directly via `read_file` (never stuffing the 11 KB prompt into `handoff_channel.py read` stdout, which truncates) plus `.agents/project_knowledge/*`; spawn all role chats via `handoff_channel.py push`; record all conversation UUIDs in a Phase-A manage report (`activation: "needs_attention"`).
     - Phase B (Confirm): push a confirmation packet (`--conversation <uuid>`) requiring `python scripts/verify_identity.py --check --actor <ACTOR_ID>` (which after F1 checks both registry and `ANTIGRAVITY_CONVERSATION_ID`), explicit confirmation that the full `.agents/team/<role_id>/system_prompt.md` and knowledge slices were read via `read_file` (closing the fail-closed skip gap), and returning `ACTIVATED | <actor_id> | identity=0 errors | state=<STATE> | session_tools=none` via built-in `send_message` to the launcher conversation id; then write the verified manage report.
   - Explicitly specify Antigravity's return channel (`send_message` to launcher UUID) and clarify why `session_tools=none` despite `send_message` being available.
   - Add an explicit note on Antigravity model placeholders (`antigravity/default` when `ListModels` is absent and metadata `modelName` is empty) and retiring the previous dispatcher conversation after launching a new one.
   - Run `python scripts/sync_templates.py --write` and confirm `sync_templates.py --check` (`0 drift`), `sync_templates.py --check --prompts` (`0 drift`), and `manage-meta-project/SKILL.md` <= 240 lines.
   - Contract tests (`tests/test_wave_s_contracts.py` or `tests/test_handoff_channel.py`): lock the two-phase Antigravity launch phrases, direct `read_file` of `system_prompt.md`, and `send_message` return-path wording.

### Lane F3 — `agent-quality-guardian`: Independent Acceptance

- Independent RED replay of F1 and F2 test contracts against baseline commit.
- Full parallel battery (`python tests/run_parallel.py`) + distribution mirror battery (`python scripts/dist_battery.py`).
- Gates: `sync_templates.py --check`, `sync_templates.py --check --prompts`, `check_boundaries.py --audit-tree`, `check_boundaries.py --diff HEAD`, `verify_identity.py --check --json`, `pyflakes hooks scripts tests`.
- Live CLI spot-checks (BOM JSON file in temp dir, `--check --actor --json` pass/mismatch, `_cmd_push` impersonation refusal).
- Verdict (`PASS` / `REWORK`) + commit split recommendation.

### Lane F4 — `agent-github-steward`: Commit Service

- Atomic conventional commits on `dev` with staged-tree battery per commit (no `git push` and no tag until owner confirms).

---

## 4. Constraints & Invariants

- **Zero dependencies:** Python 3.10+ stdlib only.
- **Zero Red Zone modifications:** `scripts/check_boundaries.py`, `*boundaries.md`, `tests/test_integrity.py`, `.github/**`, `LICENSE`, `.gitignore` stay untouched.
- **TDD-First & Adversarial Testing Invariant:** RED confirmed before GREEN for every behavior change.
- **One editing role in flight:** `Dev (F1 -> F2) ➔ Guardian (F3) ➔ Steward (F4)` strictly serialized under `route`.
- **No silent scope creep:** `compact_memory.py` rotation and `init-meta-project` repeat-init `capabilities` backfill stay separate owner decisions.
