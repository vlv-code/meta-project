# Antigravity Hybrid Carrier (`agentapi` + `ConversationService`) — Live Probe Record

**Date:** 2026-12-16
**Actor:** `vlv-code/meta-project::antigravity::ag-main::agent-intake-dispatcher` (`e15b87d5-25ee-45f7-97a2-0c5f30a25c1a`)
**Plan:** `docs/superpowers/plans/2026-12-16-antigravity-hybrid-carrier.md` (Assignment 10)
**Authorization:** Owner-approved live probe on `ag-main` (creating and archiving 1 temporary conversation).

## Verified Facts (FACT — direct CLI output, zero secrets logged)

1. **Environment presence (Phase 0a):**
   - `ANTIGRAVITY_LS_ADDRESS`: present (`True`)
   - `ANTIGRAVITY_CONVERSATION_ID`: present (`True`)
   - `ANTIGRAVITY_PROJECT_ID`: present (`True`)
2. **Non-truncated packet path (`read --path-only`):**
   - `python scripts/handoff_channel.py read --role agent-dev-lead --packet h-86f795f87db8 --path-only` -> `rc=0`, printed `C:\Users\adm_zhuravlev\Documents\antigravity\meta-project\.agents\handoffs\agent-dev-lead\delivered\20261216T120719Z-h-86f795f87db8.json`.
3. **Read-only `conv-status` (`ConversationService/GetConversation`):**
   - Target: dispatcher conversation `e15b87d5-25ee-45f7-97a2-0c5f30a25c1a`
   - Result: `rc=0`, `run_state: "RUN_STATE_RUNNING"`, `metadata.projectId: "074490f5-38d7-42d4-969c-6aecc47ff165"`, `annotations.title: "Agent Intake Dispatcher Activation"`.
4. **Read-only `conv-list` (`ConversationService/ListConversations`):**
   - `--page-size 3 --json` -> `rc=0`, returned 3 project conversations (`e15b87d5` `RUN_STATE_RUNNING`, `41073f8f` `RUN_STATE_IDLE`, `3ea1cb25` `RUN_STATE_IDLE`) plus `next_page_token`.
5. **Full hybrid lifecycle (`conv-create-idle` ➔ `agentapi send-message` ➔ `conv-update --archive`):**
   - `conv-create-idle --title "[mp:ag-main] Probe H4 idle" --model flash_lite --tag mp-probe --json` -> `rc=0`, created `df8288bd-38cd-4610-893e-1dbfde407d7c`, `metadata.projectId: "074490f5-38d7-42d4-969c-6aecc47ff165"`, `metadata.tags: ["mp-probe"]`, `state.runState: "RUN_STATE_IDLE"`.
   - `conv-status` right after creation -> `rc=0`, `run_state: "RUN_STATE_IDLE"`, `annotations.title: "[mp:ag-main] Probe H4 idle"`.
   - `handoff_channel.py send` (`h-4e915a082c23`, `notify_only`) -> `push --conversation df8288bd-38cd-4610-893e-1dbfde407d7c --title "Probe H4 ping"` -> `delivered --via antigravity-agentapi`: all `rc=0`, `agentapi send-message` accepted the idle conversation created by `ConversationService` (`recipientId: "df8288bd-38cd-4610-893e-1dbfde407d7c"`).
   - `conv-update --conversation df8288bd-38cd-4610-893e-1dbfde407d7c --title "[mp:ag-main] Probe H4 archived" --archive --json` -> `rc=0`, `annotations: {"title": "[mp:ag-main] Probe H4 archived", "archived": true}`.
   - `conv-status` post-archive -> `rc=0`, confirmed `annotations.archived: true` and renamed title persisted.

## Impact
- Proves the hybrid single-phase launch path works end-to-end on live Antigravity: `conv-create-idle` yields a valid `RUN_STATE_IDLE` UUID before any prompt runs, `agentapi send-message` delivers into that UUID, and `conv-update --archive` renames and archives it cleanly.
- Closes the Phase 0 live discriminator prerequisite of Assignment 10.
