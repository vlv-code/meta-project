# Plan: Antigravity Hybrid Carrier (`agentapi` + `ConversationService`, Assignment 10)

**Date:** 2026-12-16
**Status:** Opened by `vlv-code/meta-project::antigravity::ag-main::agent-intake-dispatcher` on owner confirmation ("закрывай Assignment 9 / открывай Assignment 10"); awaits Phase 0 live probe & owner `go` before Dev execution.
**Scope:** Hybrid native Antigravity carrier keeping message delivery on `agentapi` CLI while adding a strictly bounded loopback `ConversationService` client for lifecycle operations absent from `agentapi`, plus non-truncated large packet reads.

---

## 1. Architecture Split (Hybrid Design)

### Kept on `agentapi` CLI (zero token access in Python)
- **Message delivery (`push --conversation <uuid>`):** `agentapi send-message [--title=...] <uuid> <doorbell>`.
- **Direct spawn (`push` without `--conversation`):** `agentapi new-conversation [--model=<flash_lite|flash|pro|model_id>] [--title=...] <doorbell>`.
- **Basic metadata:** `agentapi get-conversation-metadata <uuid>`.

### Added via `ConversationService` (`http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/<Method>`)
Only operations absent from `agentapi` CLI (documented in Antigravity built-in skill `conversations`):
1. **`CreateConversation` (without `prompt`) — `conv-create-idle`:** creates an empty `RUN_STATE_IDLE` conversation with `projectId`, `title`, `model`, `tags` and returns its UUID **before** any prompt is submitted. The launcher writes all UUIDs into the `manage` report first, then sends the initial activation packet via `agentapi send-message` — eliminating the Assignment 9 chicken-and-egg and two-phase manage report workaround.
2. **`GetConversation` — `conv-status`:** returns `state.runState` (`RUN_STATE_IDLE` | `RUN_STATE_RUNNING` | `RUN_STATE_CANCELLING`), `state.updateTime`, `annotations.title`, `annotations.archived`, `annotations.tags` (Antigravity equivalent of ZCode `ReadSession(view="summary")`).
3. **`UpdateConversation` — `conv-update`:** updates `annotations.title` (`RenameSession` parity), `annotations.archived` (`SetSessionArchived` parity for `relaunch-team` and `decommission-meta-project` + retiring old dispatcher chats), `annotations.tags`, `annotations.pinned`.
4. **`ListConversations` — `conv-list`:** lists/filters conversations by `projectId`, `tags`, `includeArchived` (`ListSessions` parity).

### Non-Truncated Packet Reading (local, zero carrier dependency)
- Add `--out <path>` and/or `--path-only` to `scripts/handoff_channel.py read` (and note the packet file path in the doorbell / docs) so large handoff packets (>10 KB) are read directly via `read_file` instead of being truncated mid-output by Antigravity `run_command`.

---

## 2. Decision-RTL (Security Boundary Refinement for `ANTIGRAVITY_CSRF_TOKEN`)

- **Goal:** Enable `CreateConversation` (idle), `GetConversation`, `UpdateConversation` (rename/archive/tags), and `ListConversations` on Antigravity without weakening the shell secret-leak guard or allowing role chats to bypass the dispatcher monopoly.
- **Affected North Stars:**
  - *Default Closed Tooling:* Pure Python 3.10+ stdlib (`urllib.request`, `ipaddress`, `urllib.parse`), zero external dependencies.
  - *Default Deny Boundaries:* Fail-closed on non-loopback address, HTTP redirects, missing token/address, non-dispatcher caller, or non-`orchestrator-hosted` / non-`antigravity` installation.
  - *Evidence-First Triage:* Live `ConversationService` reachability, `ANTIGRAVITY_PROJECT_ID`, and `CreateConversation` -> `agentapi send-message` interoperability are verified by Phase 0 probe before implementation lands.
- **Rationale:** Assignment 8's rule ("`handoff_channel.py` never reads `ANTIGRAVITY_CSRF_TOKEN`") was scoped to `agentapi` CLI, where the Go binary reads the token itself. `ConversationService` requires the `x-antigravity-csrf-token` HTTP header on localhost. Keeping `agentapi` for message transport and scoping in-memory token usage exclusively to one hardened loopback helper in `handoff_channel.py` minimizes surface area while closing all four lifecycle gaps.
- **Risks & Trade-offs:**
  - *Exfiltration risk if `ANTIGRAVITY_LS_ADDRESS` is tampered:* mitigated by mandatory **loopback-only host validation** (`127.0.0.1`, `localhost`, `::1`, or any `ipaddress.ip_address(host).is_loopback`) BEFORE reading the token or opening a socket, plus a custom `urllib.request` opener that **refuses all HTTP 3xx redirects** fail-closed.
  - *Secret leakage in errors/logs:* token is passed only in the in-memory request header dict, never interpolated into URLs/shell commands, never logged, and explicitly scrubbed/asserted absent from stdout, stderr, envelopes, and files in adversarial tests.
  - *Shell guard unchanged:* `hooks/dispatch.py` continues to deny all agent shell attempts to read/dump `ANTIGRAVITY_CSRF_TOKEN`; agents call the trusted `handoff_channel.py` subcommands, which themselves enforce `DISPATCHER_ROLE_ID` and recorded role-chat monopoly denial in `route` mode.
  - *Sidecar/internal RPC stability:* `ConversationService` is a documented Antigravity built-in skill (`conversations`), but response fields may evolve; every call parses defensively and fails closed with a non-secret error envelope.
- **Verification Result & Impact:** Verified by Phase 0 live probe + RED-first adversarial tests (local stdlib `http.server` fixture, non-loopback refusal, 302 redirect refusal, non-dispatcher & impersonation refusal, sentinel token silence across success and error paths) + Guardian independent acceptance.

---

## 3. Phase 0 — Live Discriminator Probe (Before Code)

1. **Read-only env presence check:** confirm `ANTIGRAVITY_PROJECT_ID` presence alongside `ANTIGRAVITY_LS_ADDRESS` and `ANTIGRAVITY_CONVERSATION_ID` (booleans only, no secrets).
2. **Read-only `GetConversation` probe (requires owner confirmation if running outside shell token guard, or tested via Lane H2 CLI):** confirm `ConversationService/GetConversation` responds HTTP 200 on loopback for the current conversation id and returns `state.runState` + `metadata.projectId` + `annotations`.
3. **Lifecycle probe (owner confirmation required — creates & archives 1 temporary conversation):** `CreateConversation` (no `prompt`) -> `agentapi send-message` -> `UpdateConversation(archived=true)` -> `GetConversation` confirming `annotations.archived == true`. Record factual results in `docs/superpowers/research/2026-12-16-antigravity-hybrid-carrier/probe.md` and `observations.md`.

---

## 4. Implementation Lanes (`Dev ➔ Guardian ➔ Steward`, mode `route`)

### Lane H1 — `agent-dev-lead`: `agentapi` `--title`/`--model` + Non-Truncated Packet Read
- `scripts/handoff_channel.py`:
  - Add optional `--title` and `--model` flags to `push` (passed as `--title=<v>` and `--model=<v>` to `agentapi new-conversation`, and `--title=<v>` to `agentapi send-message`; validated by the same transport metacharacter/length refusal `_ag_message_refusal`).
  - Add `--out <path>` and `--path-only` options to `read` (atomic LF write inside allowed workspace/temp path or print resolved packet path for direct `read_file` without stdout truncation).
- RED-first + adversarial tests in `tests/test_handoff_channel.py`.

### Lane H2 — `agent-dev-lead`: Hardened Loopback `ConversationService` Client
- `scripts/handoff_channel.py`:
  - Isolated loopback helper `_ag_conv_rpc(method, payload, *, timeout_seconds)`:
    - Validates `ANTIGRAVITY_LS_ADDRESS` parses to a strict loopback host (`localhost`, `127.0.0.1`, `::1`, or `is_loopback`) and valid port; refuses any non-loopback host, scheme smuggling, credentials (`user@host`), or path injection fail-closed BEFORE reading `ANTIGRAVITY_CSRF_TOKEN`.
    - Disables all HTTP redirects (`NoRedirectHandler` -> fail-closed refusal).
    - Reads `ANTIGRAVITY_CSRF_TOKEN` only in memory for the `x-antigravity-csrf-token` header; fails closed if absent/empty; never prints/logs/includes token value in any error envelope or output.
  - Subcommands gated by `_require_provider_allowed(..., "antigravity-agentapi")` + `DISPATCHER_ROLE_ID` + `_require_push_conversation_allowed` (refuses recorded non-dispatcher role chats in `route` mode):
    - `conv-create-idle --from-actor ... [--title ...] [--model ...] [--tag ...] [--project-id ...] [--json]`
    - `conv-status --from-actor ... --conversation <uuid> [--json]`
    - `conv-update --from-actor ... --conversation <uuid> [--title ...] [--archive | --unarchive] [--pin | --unpin] [--tag ...] [--json]`
    - `conv-list --from-actor ... [--project-id ...] [--tag ...] [--include-archived] [--page-size N] [--json]`
- RED-first + adversarial tests in `tests/test_handoff_channel.py` using a real local loopback `http.server` in tests (zero live Antigravity calls): non-loopback host refusal, redirect refusal, missing token/address refusal, non-dispatcher & recorded role-chat impersonation refusal, token sentinel silence on success & HTTP 4xx/5xx/network error paths.

### Lane H3 — `agent-dev-lead`: Skill Protocols, Mirror Sync & Architecture Update
- Update:
  - `skills/manage-meta-project/references/session-launch.md` (single-phase Antigravity launch via `conv-create-idle` -> `manage` report -> `agentapi send-message` with `--title`/`--model`; fallback to two-phase when `ConversationService` is unavailable).
  - `skills/relay-handoff/references/dispatcher-loop.md` (`conv-status` `runState` check in wait/recovery ladder; mandatory `send_message` on `BLOCKED`/`ACTIVATION_FAILED`; `read --path-only` for large packets).
  - `skills/relaunch-team/SKILL.md` and `skills/decommission-meta-project/SKILL.md` (Antigravity `conv-update --archive` + `conv-list --include-archived` parity alongside ZCode `SetSessionArchived`).
  - Run `python scripts/sync_templates.py --write` (0 drift, `manage-meta-project/SKILL.md` <= 240 lines).
  - Update `.agents/project_knowledge/architecture.md` and contract tests (`tests/test_wave_s_contracts.py` / `tests/test_handoff_channel.py`).

### Lane H4 — `agent-quality-guardian`: Independent Acceptance
- Independent RED replay of H1–H3, security audit of loopback/no-redirect/token-silence invariants, full tree & dist batteries (`python tests/run_parallel.py`, `python scripts/dist_battery.py`), live Antigravity CLI smoke checks, `0 drift`, `pyflakes 0`, `100%` boundaries, `0` Red Zone.

### Lane H5 — `agent-github-steward`: Atomic Commit Service
- Atomic conventional commits on `dev` with staged-tree verification (no `git push`, no tags without owner confirmation).

---

## 5. Constraints & Invariants

- Zero external runtime dependencies (Python 3.10+ stdlib only).
- Zero Red Zone modifications (`scripts/check_boundaries.py`, `*boundaries.md`, `tests/test_integrity.py`, `.github/**`, `LICENSE`, `.gitignore`).
- `hooks/dispatch.py` token guard stays strictly unchanged (shell access to `ANTIGRAVITY_CSRF_TOKEN` remains denied).
- TDD-First & Adversarial Testing Invariant: RED confirmed before GREEN for every contract.
- One editing role in flight under `route`.
