# Antigravity: agent-driven control surfaces — research report

**Date:** 2026-12-14
**Status:** research assistant report — a LEAD until `verification.md` checks it; labels as the assistant set them
**Sources:** every claim is DOCUMENTED unless marked INFERRED or UNVERIFIED; every source is an official antigravity.google docs page accessed 2026-12-14 (section E).

## A. Summary table

| Surface | What it does | Caller | Maturity | Source |
|---|---|---|---|---|
| Subagents (`invoke_subagent`, `define_subagent`, `@mention`, `send_message`, `manage_subagents`) | Agent spawns/concurrent subagents, messages them, reads their transcripts; depth limit 10 | Agent in session | No label; one "Known issue" noted | /docs/subagents |
| `/boost`, `/swarm`, `/teamwork` | Named multi-agent orchestrators (pipeline, message board, teams) | Agent in session | /boost, /teamwork paid plans only | /docs/subagents |
| Browser subagent (`/browser`) | Browser control by agent | Agent in session | Parallel browser subagents App v2.30.0+, personal accounts only | /docs/subagents |
| Headless CLI `agy -p` + `stream-json` | External program starts session, sends turns, reads NDJSON events, times out, exits | External program | No label; fields version-gated (v1.5.7+) | /docs/cli/headless |
| ACP server `agy acp` | JSON-RPC over stdio; editors embed the agent | External program | No label; in ACP Registry | /docs/cli/acp |
| Python SDK `google-antigravity` | In-process agent sessions, subagents, triggers, policies | External program | **Alpha (0.1.x)**; workflows module beta | /docs/sdk/overview |
| Hooks (`.agents/hooks.json`) | Outside script injects steps (`injectSteps`), reads `toolCall.args`, denies/rewrites tools, keeps loop alive | Both | No label; fields gated App v2.38.0+/CLI v1.5.21–22+ | /docs/hooks |
| MCP (client only) | External MCP servers expose tools via `call_mcp_tool` | Both (servers are external) | No label; stdio + Streamable HTTP | /docs/mcp |
| Remote Control (`agy remote-control`) | Browser dashboard drives local App/CLI sessions bidirectionally | Human via browser (surface) | Feature-flagged per account | /docs/remote-control |
| `/automation` sidecars + Remote Agents | Recurring unattended agent runs (cron, scoped `agent_permissions`), cloud or local | Scheduler (built-in) | App/Web only; new jobs start Paused | /docs/commands/automation, /docs/remote-agents |
| Artifacts + transcript | Agent-written deliverables; JSONL transcript + `artifactDirectoryPath` in hook payload | Both (read) | No label | /docs/artifacts, /docs/hooks |

## B. Details per surface

**1. Native multi-agent (Manager/subagents)** — Parent agent spawns subagents with a dedicated role and initial prompt via `invoke_subagent`; transient agents via `define_subagent`; workspace modes `inherit`/`branch` (git worktree)/`share`; clean context per subagent; agents can read each other's transcripts by conversation ID; `@name:` messaging wakes idle agents; CLI `/agents` panel shows state (running/done/killed/error), `k` kills, `Alt+J` jumps to the next approval, permission requests bubble up to the parent UI. Built-ins: `research`, `browser`, `image-generator`, `self` (self-clone).

**2. Headless CLI** — `agy -p "prompt"` one-shot; `--output-format json|stream-json`, `--input-format stream-json` for a persistent multi-turn session driven over stdin (`{"event":"user","message":{"content":"..."}}`), NDJSON out (`init`, `step_update` with `subagent_info`, `result` envelope with `conversation_id`, `status`, `usage`); `--continue`/`--conversation <id>` resume; `--print-timeout` cap; `--dangerously-skip-permissions` for full autonomy; statuses SUCCESS/ERROR/CANCELED/INTERRUPTED/WAITING/RUNNING; CI recipe documented.

**3. ACP server** — `agy acp` exposes the same agent over Agent Client Protocol (JSON-RPC stdin/stdout) so an external program (not only editors) can embed it; method list not enumerated in docs (see D).

**4. Python SDK** — `google-antigravity` v0.1.24 (Apache-2.0), Python 3.10+, wheels for macOS/Linux/Windows, Go "localharness" over a local WebSocket; `Agent`, `LocalAgentConfig`, sessions persist/resume, `SubagentConfig`, lifecycle hooks and triggers (proactive background messages), policies `allow|deny|ask_user|workspace_only|auto`, streaming with cancel; `beta.workflows` for deterministic fan-out.

**5. Hooks (verifies the project's adapter)** — Events: `SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`, `Stop`; config `.agents/hooks.json` (workspace) or `~/.gemini/config/hooks.json` (global). Payload (stdin JSON, camelCase): `conversationId`, `workspacePaths`, `transcriptPath`, `artifactDirectoryPath`, `lastUserInput`, `hookEventName`, `cwd`, `rootConversationId`; tool events carry `toolCall{id,name,args}` + `stepIdx` — the documented `toolCall.args` reading matches the project's format. Responses (stdout JSON, exit 0 required): `PreToolUse` `decision` (`allow`/`auto_approve`/`deny`/`ask`/`force_ask`/`deny_unless_prior_grant`) + `overwrite` (merged into `toolCall.args`); `PostToolUse` `overwriteResult`; `SessionStart`/`PreInvocation`/`PostInvocation` `injectSteps` (`userMessage`/`systemMessage`/`errorMessage`) + `terminationBehavior` (`terminate`/`force_continue`); `Stop` `decision:"continue"` keeps the loop running. User/workspace hooks fail open; org-required hooks fail closed. So the project's injectSteps answer format is DOCUMENTED and current.

**6. MCP** — Client only; stdio + Streamable HTTP; config `.agents/mcp_config.json` or `~/.gemini/config/mcp_config.json`; tools invoked via built-in `call_mcp_tool` (lazy) or `mcp_<server>_<tool>` (eager); permissions `mcp(server/tool)`; no sampling/roots documented; Antigravity-as-MCP-server not found.

**7. Remote / unattended built-ins** — Remote Control: browser at antigravity.google.com drives local App/CLI sessions live (prompts stream in, approvals answerable from either side); daemon via `agy remote-control start` (systemd/LaunchAgent/Scheduled Task), same Google account, host must stay awake. `/automation`: cron jobs (`sidecar.json`, `CRON_TZ=...`), survive restarts, unapproved actions auto-denied, new jobs start Paused for human review; App local, Web runs on cloud Remote Agents (`agy --remote-agent`; Pro/Ultra personal accounts).

**8. Artifacts** — "created by the agent": implementation plans, code diffs, architecture diagrams, images, browser recordings; hook payloads expose `artifactDirectoryPath` and `transcriptPath` (`.../brain/<conversationId>/.../transcript.jsonl`) so an outside process can read outputs from disk.

## C. Unattended "automatic mode" feasibility

**Works today (documented):** (a) external orchestrator fully drives sessions via `agy -p` duplex stream-json (start, steer turn-by-turn, read events, timeout, resume by id); (b) hooks inject work (`injectSteps`) and read tool args of a running session; (c) autonomy levels: `auto` (personal accounts) and Turbo/`--dangerously-skip-permissions`, with pre-granted allow rules (`permissions.allow`, e.g. `command(regex:...)`) in `~/.gemini/antigravity-cli/settings.json`; (d) Antigravity itself schedules unattended runs (`/automation`, `/schedule`, SDK triggers). An in-session agent can already spawn/steer/kill other agent conversations — the orchestrator pattern exists natively inside one session.

**Blocks:** unattended runs auto-deny anything not pre-granted; sensitive browser steps still prompt; `auto` preset unavailable on work/enterprise accounts; new automations start Paused (human must enable once); hooks fail open (a crashing policy hook approves); Remote Control requires a signed-in browser (human-shaped, though scriptable — UNVERIFIED); no public API to create cloud Remote Agents.

**Smallest integration:** a Python daemon spawning `agy -p --input-format stream-json --output-format stream-json` with `--conversation` resume and `--print-timeout`, permissions pre-granted in settings.json, plus `.agents/hooks.json` hooks (`injectSteps` for mid-run steering, `Stop` `decision:"continue"` for supervision, `PreToolUse` for gating) and reading `transcript.jsonl`/`artifactDirectoryPath` for results. The Alpha SDK is the cleaner long-term path but is 0.1.x.

## D. Not found / open questions

Product-level GA/preview label (FAQ silent); ACP method names; App OS matrix (SDK/daemon imply all three OSes — INFERRED); any vendor statement of Gemini CLI lineage (shared `~/.gemini` config paths suggest it — INFERRED); MCP-server mode; API/webhook for Remote Agents; `--output-file` flag; quota numbers per plan.

## E. Sources (all accessed 2026-12-14)

- https://antigravity.google/docs/subagents/
- https://antigravity.google/docs/overview/
- https://antigravity.google/docs/hooks/
- https://antigravity.google/docs/cli/headless/
- https://antigravity.google/docs/sdk/overview/
- https://antigravity.google/docs/learn/permissions-and-unattended-runs/
- https://antigravity.google/docs/remote-control/
- https://antigravity.google/docs/commands/automation/
- https://antigravity.google/docs/mcp/
- https://antigravity.google/docs/cli/acp/
- https://antigravity.google/docs/remote-agents/
- https://antigravity.google/docs/artifacts/
- https://antigravity.google/docs/faq/
