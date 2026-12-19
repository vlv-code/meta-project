# Plan: Consumer v1.0.2 Bugfixes, Migration UX & Antigravity `chain` Mode (Assignment 26)

**Date:** 2026-12-19
**Status:** Drafted by `vlv-code/meta-project::antigravity::ag-main::agent-intake-dispatcher` on owner request; awaits owner sign-off (especially Red Zone confirmation for Lane W4) before Dev execution.
**Scope:** Fix all verified bugs from the live downstream consumer `v1.0.2` migration report (items 1, 2a, 2b, 2c, 3, 4, 5, 6, 7), add verified migration UX improvements (items 8, 9, 15), and enable native `chain` mode on Antigravity using the empirically verified built-in `send_message` peer wakeup.

---

## 1. Live Empirical Evidence (Verified 2026-12-19 on `HEAD 09da094`)

1. **Peer-to-peer `send_message` works between independent Antigravity root chats (FACT):**
   - `agent-dev-lead` (`41073f8f-8db7-4d01-920f-dba9a9c6e4b2`) sent built-in `send_message` directly to idle sibling `agent-quality-guardian` (`4c4d2181-c9e9-4279-948f-979af4e05704`, idle since 2026-12-16) at `05:44:00Z` -> `Message sent to "4c4d2181-c9e9-4279-948f-979af4e05704".`.
   - `agent-quality-guardian` woke autonomously and replied to dispatcher `e15b87d5` at `05:45:15Z`: `PEER_RECEIVED | from=41073f8f-8db7-4d01-920f-dba9a9c6e4b2 | via=send_message`.
   - Conclusion: Antigravity `chain` does NOT require `agentapi` in role chats, does NOT require `OpenSession`/`WaitSessions`/`ReadSession`, and preserves the dispatcher's `agentapi`/`ConversationService` monopoly in BOTH `route` and `chain`.
2. **Empty `conv-create-idle` chats cannot be woken by agent `send-message` or `send_message` (FACT):**
   - Confirmed on both Assignment 10 probe `df8288bd` (`messages/undelivered/`, no `transcript.jsonl`) and fresh probe `a4b8b8ea` (`flash_lite`, 2026-12-19, archived after test):
     * Built-in `send_message` placed the message in `.system_generated/messages/undelivered/` while conversation stayed `RUN_STATE_IDLE` (`update_time: ""`).
     * `agentapi send-message --as-user` was refused by the server (`RC=1`: `"--as-user can only be used by a sidecar, such as a scheduled automation"`).
   - Conclusion: `agentapi new-conversation` (two-phase launch: Phase A spawn + record UUIDs -> Phase B confirm) is the only working startup mechanism on Antigravity; `session-launch.md` must stop prescribing `conv-create-idle -> push --conversation` for initial role startup.
3. **All 6 non-Red-Zone bugs + 1 Red-Zone portability bug from the downstream consumer report verified still present on `HEAD 09da094`:**
   - `hooks/dispatch.py:2357-2359` (`.*` crosses `;`/`&&`/`|`/`\n` in `git commit -n` / `git push -f` guard);
   - `hooks/dispatch.py:2017-2111` (nameless dump guard false positives on multi-line scripts/here-strings);
   - `scripts/update_meta_project.py:401-425` (`check` returns `status: "up_to_date"` & `rc=0` when `lock_present: false`);
   - `scripts/update_meta_project.py:434, 1447-1469` (`plan` CLI missing `--adopt-existing` while `plan_updates` already supports it);
   - `scripts/sync_templates.py:314, 1112-1115` (`--prompts` hardcodes `templates/team/system_prompt.md`, absent in consumer repos);
   - `scripts/verify_identity.py:821-834` & `hooks/dispatch.py:498-520` (Antigravity `ANTIGRAVITY_CONVERSATION_ID` check triggers in `standalone` installations where no `launch` section exists);
   - `scripts/check_boundaries.py:45, 927` (`SANCTION_AUTHORIZED_ACTORS = frozenset({"vlv-code"})` hardcoded — Red Zone).

---

## 2. Implementation Lanes (`Dev ➔ Guardian ➔ Steward`, mode `route`)

### Lane W1 — `agent-dev-lead` (Yellow/Green, 0 Red Zone): Guards, Identity & Consumer Prompt Sync
1. **Item 6 (`scripts/verify_identity.py` + `hooks/dispatch.py` `SessionStart`):**
   - Resolve `ANTIGRAVITY_CONVERSATION_ID` via `resolve_conversation_identity` ONLY when at least one active antigravity installation declares `orchestration.dispatcher_binding == "orchestrator-hosted"`.
   - In `standalone` antigravity installations, `--check` validates the registry/profiles without failing `IDENTITY_UNRESOLVED`, and `SessionStart` does not emit the false `Meta-Project Identity: UNRESOLVED` warning.
2. **Item 2a (`hooks/dispatch.py:2357-2359`):**
   - Scope `git commit --no-verify/-n` and `git push --force/-f/--force-with-lease` detection to a SINGLE command segment (split on `;`, `&&`, `||`, `|`, `\n` outside quotes using the existing lexer), so `git commit -m "msg" ; git log -n 2` and `git push origin dev && rm -f tmp` pass while genuine `git commit -n` / `git commit -m x --no-verify` still deny.
3. **Item 2b (`hooks/dispatch.py` token guard):**
   - Reproduce and eliminate false positives where a multi-line script/here-string (e.g. PowerShell `@' ... '@ | python -` containing `os.environ.get("META_PROJECT_SANCTION_ACTORS", ...)` or Python `set(...)` / `env = ...`) triggers the nameless `antigravity` dump guard without referencing `ANTIGRAVITY_CSRF_TOKEN` or dumping `os.environ`. Preserve 100% of existing R1–R23 security tests and honest boundary invariants.
4. **Item 2c (`hooks/dispatch.py` + `CHANGELOG.md`):**
   - Clarify the unrecorded-chat refusal message in `_agentapi_guard_denies` (explicitly state that direct `agentapi` CLI calls are denied for unrecorded chats while initial bootstrap uses `python scripts/handoff_channel.py push`) and clarify `CHANGELOG.md:48` wording accordingly.
5. **Item 5 (`scripts/sync_templates.py`):**
   - Add template resolution fallback for `--prompts`: explicit `--template <path>` > `templates/team/system_prompt.md` > `.agents/skills/manage-meta-project/resources/system_prompt.md` > `skills/manage-meta-project/resources/system_prompt.md`.
   - Ensure consumer repos without `templates/` can run `python scripts/sync_templates.py --check --prompts` and `--write --prompts` cleanly.
- **TDD:** RED-first + adversarial tests in `tests/test_hooks.py`, `tests/test_verify_identity.py`, `tests/test_wave_u_prompt_sync.py`.

### Lane W2 — `agent-dev-lead` (Yellow/Green, 0 Red Zone): Update Engine & Pre-Commit Freshness (Items 3, 4, 8, 9, 15)
1. **Item 3 (`scripts/update_meta_project.py check`):**
   - When `lock_present` is `False`, never report `"status": "up_to_date"` / `rc=0`. Report `"status": "no_lock"` (with diagnostics listing on-disk components that match or differ from the pinned bundle) and return `rc=1` while preserving `check_status: "ok"`.
2. **Item 4 (`scripts/update_meta_project.py plan`):**
   - Add `--adopt-existing` flag to `p_plan` CLI subparser and pass it to `plan_updates(..., adopt_existing=args.adopt_existing)`, so `plan --full --adopt-existing` produces an `apply --plan-file`-compatible plan with `adopt` actions instead of `conflicts`.
3. **Item 9 (`scripts/update_meta_project.py`):**
   - Add `--with-requires` (auto-expands `--components` with transitive `requires` closure from `release_manifest.json`) and `--installed-only` (restricts scope to components already present on disk plus their transitive `requires`, avoiding 48 unwanted files in consumer repos).
4. **Item 8 (`scripts/update_meta_project.py`):**
   - Add opt-in `--baseline-ref <ref>` for lockless migrations: loads the baseline revision from `--source`/cache and supplies it as the merge base for 3-way merge of existing files when no framework lock exists (preserving `local_repo_data` and non-destructive conflict refusal for real local edits).
5. **Item 15 (`scripts/inspect_meta_project.py` + `skills/update-meta-project/SKILL.md`):**
   - In `inspect_meta_project.py` (`capabilities.hooks`) and `update-meta-project/SKILL.md` Phase 4: detect when `scripts/check_privacy.py` exists in the repo while `.git/hooks/pre-commit` lacks a `check_privacy.py` invocation, surfacing a clear warning/action to re-run `python scripts/check_boundaries.py --install-hook`.
- **TDD:** RED-first + adversarial tests in `tests/test_update_meta_project.py` and `tests/test_inspect_meta_project.py`.

### Lane W3 — `agent-dev-lead` (Yellow/Green, 0 Red Zone): Fix P.1 Launch Protocol & Enable Antigravity `chain` Mode
1. **Item 1 (`skills/manage-meta-project/references/session-launch.md` + `scripts/handoff_channel.py` help):**
   - Make **two-phase launch via `agentapi new-conversation` (with `--title` and `--model`)** the canonical Antigravity startup path (Phase A: spawn + record UUIDs with `needs_attention` -> Phase B: confirm via `push --conversation` or `send_message`, direct `read_file` of `system_prompt.md` + slices -> verified manage report).
   - Remove the broken recommendation to wake `conv-create-idle` chats via `push --conversation`; document in `handoff_channel.py` `--help` and `session-launch.md` that `conv-create-idle` creates an idle container that cannot be started by agent `send-message` (retained for lifecycle tooling / external UI starts), while `conv-status`, `conv-update`, `conv-list` remain the lifecycle tools.
2. **Antigravity `chain` support (Decision-RTL below):**
   - `skills/manage-meta-project/references/session-launch.md`: update `Interaction mode at launch` so Antigravity chats reporting `session_tools=send_message` satisfy the `chain` capability check (do not force fallback to `route`).
   - `skills/relay-handoff/references/chain-protocol.md`: add `## The chain on the Antigravity carrier` — peer-to-peer delivery via `handoff_channel.py send --roster ...` + built-in `send_message(Recipient=<peer_uuid>, Message=<doorbell>)`, receiver reads via `read --path-only`/`read` and marks `ack`; escalation/egress goes to dispatcher UUID; dispatcher retains `agentapi`/`ConversationService` monopoly in BOTH `route` and `chain`.
   - `templates/team/system_prompt.md` (Rule 5): reflect Antigravity `chain` peer `send_message` within `roster` + `agentapi` monopoly in both modes; run `python scripts/sync_templates.py --write` and `python scripts/sync_templates.py --write --prompts` (0 drift across all 8 prompts, `manage-meta-project/SKILL.md` <= 240 lines).
   - `hooks.json` + `hooks/install.py` + `hooks/dispatch.py`:
     * Add `PreToolUse` matcher `send_message` for Antigravity, routing to `_send_message_guard_denies`: for a recorded non-dispatcher role chat, check `Recipient` ONLY against recorded role conversation UUIDs in `launch.roles` (so transient subagents spawned via `invoke_subagent` are NEVER broken!). In `route` mode, deny `send_message` targeting another recorded role chat (allow dispatcher UUID); in `chain` mode, allow `send_message` to recorded `roster` peers + dispatcher UUID and deny unrostered recorded role chats.
     * Keep `_agentapi_guard_denies` enforcing the dispatcher's `agentapi` monopoly in BOTH `route` and `chain` on Antigravity (since roles use built-in `send_message`, never `agentapi`).
   - Update `.agents/project_knowledge/architecture.md` and `.agents/project_knowledge/weak_spots.md`.
- **TDD:** RED-first + adversarial tests in `tests/test_hooks.py`, `tests/test_wave_s_contracts.py`, `tests/test_wave_u_contracts.py`, `tests/test_handoff_channel.py`.

### Lane W4 — `agent-dev-lead` (**RED ZONE — REQUIRES EXPLICIT OWNER CONFIRMATION**): Item 7 (`scripts/check_boundaries.py` + `*boundaries.md`)
- Replace single hardcoded `SANCTION_AUTHORIZED_ACTORS = frozenset({"vlv-code"})` with a Red-Zone directive parser `parse_sanction_authorized_actors(boundaries_path)` reading `Sanction-Authorized-Actors: actor1, actor2` from `*boundaries.md` (same fail-closed rules as `parse_red_zone_policy`: outside code fences, duplicate/invalid directive fails closed to empty set; default fallback `SANCTION_AUTHORIZED_ACTORS` when directive is omitted so existing repos remain backwards compatible).
- Document directive in `templates/project_knowledge/boundaries.md` and `skills/init-meta-project/resources/boundaries.md` (synced via `sync_templates.py --write`).
- **Red Zone files touched:** `scripts/check_boundaries.py`, `templates/project_knowledge/boundaries.md`, `skills/init-meta-project/resources/boundaries.md`, `.agents/skills/init-meta-project/resources/boundaries.md`, `.agents/project_knowledge/boundaries.md`.
- **Gate:** Do NOT start Lane W4 until the owner explicitly confirms Red Zone edits.

### Lane W5 — `agent-quality-guardian`: Independent Acceptance
- Isolated RED replay of W1–W3 (and W4 if authorized) against `09da094`, security audit of `send_message` / `git commit` / token guards, live CLI probes, full tree battery (`python tests/run_parallel.py`) + dist battery (`python scripts/dist_battery.py`), `sync_templates --check` / `--check --prompts` (`0 drift`), `pyflakes` (`0`), `check_boundaries --audit-tree` (`100%`).

### Lane W6 — `agent-github-steward`: Atomic Commit Service
- Atomic conventional commits on `dev` (no `git push`, no tags until owner confirms; if W4 landed, prepare `.github/red-zone-sanction.json` plan for future push).

---

## 3. Decision-RTL (Antigravity `chain` Mode via Built-In `send_message`)

- **Goal:** Enable `chain` peer-to-peer handoffs on Antigravity installations without granting roles access to `agentapi` or `ConversationService` and without breaking transient subagents.
- **Affected North Stars:** Default Closed Tooling (uses Antigravity's built-in `send_message` + existing stdlib inbox); Default Deny Boundaries (Tier-2 `PreToolUse` hook restricts peer `send_message` targets to recorded `roster` + dispatcher while keeping `agentapi` monopoly in both modes); Evidence-First (backed by 2026-12-19 live peer wakeup probe `41073f8f -> 4c4d2181` and `a4b8b8ea` idle-wakeup negative probe).
- **Rationale:** Live probes proved built-in `send_message` wakes independent sibling root chats asynchronously, whereas `conv-create-idle` chats cannot be woken by agent messages. Routing peer hops over `send_message` (with `handoff_channel.py send/read/ack` as the durable packet store) gives Antigravity full `chain` parity with a smaller attack surface than exposing `agentapi` to roles.
- **Risks & Trade-offs:** Filtering `send_message` only against recorded `launch.roles` UUIDs preserves `invoke_subagent` subagent messaging, which means an unrecorded external conversation UUID is outside the guard's target blocklist (mitigated by Rule 5 text and inbox cross-check T1); `hooks.json` change only takes effect in live Antigravity sessions after the next plugin release & update.
- **Verification Result & Impact:** Verified by RED-first unit/adversarial tests in `tests/test_hooks.py` & `tests/test_wave_u_contracts.py`, Guardian independent acceptance, and optional post-release live `chain` run.
