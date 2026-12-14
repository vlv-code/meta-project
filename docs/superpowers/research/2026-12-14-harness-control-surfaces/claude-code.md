# Claude Code: agent-driven control surfaces — research report

**Date:** 2026-12-14
**Status:** research assistant report — a LEAD until `verification.md` checks it; labels as the assistant set them
**Sources:** code.claude.com docs, the anthropics/claude-code changelog, npm, PyPI, all accessed 2026-12-14 (section E).

## A. Summary

| Surface | What it does | Caller | Maturity | Source |
|---|---|---|---|---|
| Subagents (Agent tool; Task renamed Agent v2.1.63) | Spawn scoped child agents in-session, background default, resumable | Agent in session | Stable, documented | /docs/en/sub-agents |
| Conversation fork (`/subtask`, `/fork`) | Parallel copy of current conversation | Agent in session | Stable | /docs/en/sub-agents |
| Agent teams | Lead spawns named teammate sessions; shared task list; SendMessage | Agent in session (interactive only) | Experimental (opt-in env) | /docs/en/agent-teams |
| Cross-session messaging | Plain-text messages between sessions; injectable via local socket | Both | Shipped, evolving | /docs/en/cross-session-messaging |
| Agent view / background sessions (`claude agents`, `--bg`, `attach`) | Daemon-hosted sessions, monitor, attach, JSON state | External program + agent | Research preview | /docs/en/agent-view |
| Headless print mode (`claude -p`) | Start/send/wait/cancel sessions from a program | External program | Stable | /docs/en/headless |
| Agent SDK (TS/Py) | Programmatic `query()`, streaming input, interrupt, sessions | External program | 0.x releases, evolving | /docs/en/agent-sdk/overview, npm, PyPI |
| Scheduled tasks (`/loop`, CronCreate) | Timed prompts while session is open/idle | Agent in session | Documented, session-scoped | /docs/en/scheduled-tasks |
| Channels (`claude/channel`) | Outside server pushes events into running session; reply tool | External program | Research preview | /docs/en/channels |
| Hooks | External commands/HTTP on lifecycle events; can block | External program | Stable | /docs/en/hooks-guide |
| App-server / IPC protocol | Documented versioned protocol | External program | Not found (feature request open) | GitHub issue #108005 |

## B. Details

**Subagents / Agent tool.** In-session spawns of built-in (Explore, Plan, general-purpose) and custom agents (`.claude/agents/`, `--agents` JSON); own context, tools, `permissionMode`, hooks. Background by default (fork mode on since v2.1.302); `SendMessage` resumes/mid-task-steers by agent ID/name; depth limit 3, concurrent ~20 (`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`); `SubagentStart`/`SubagentStop` hooks expose lifecycle to outside scripts. Subagent reports are scanned for instruction-shaped text.

**Agent teams.** `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`; lead names subagents via Agent tool → teammates; mailboxes are JSON files (`~/.claude/teams/...`), shared task list, idle notifications; in-process or tmux/iTerm2 panes. Limits: no `-p`/SDK support (teammates don't spawn in non-interactive runs), `/resume` broken for teammates, no nested teams.

**Cross-session messaging.** `ListAgents`/`SendMessage` between your sessions; inbox socket exported as `CLAUDE_CODE_MESSAGING_SOCKET` + `CLAUDE_CODE_MESSAGING_TOKEN` (Unix socket / named pipe) — "a script or hook to post into a session" is documented; messages are plain text, never approve permissions; inbound controlled by `crossSessionInbound` (accept/hold/refuse). Windows native since v2.1.234.

**Agent view / background sessions.** Daemon supervisor runs sessions with no terminal open; `claude --bg "prompt"`, `claude agents [--json]` (the documented external read), `claude attach/logs/stop/respawn/rm`; idle unattached sessions stopped after ~1 h; auto-isolates into git worktrees; `--dangerously-skip-permissions` accepted on dispatch.

**Headless `-p`.** `--output-format text|json|stream-json` (+`--include-partial-messages`, `--input-format stream-json`), `--continue`, `--resume <id|.jsonl>`, session id in JSON output; waits for background work up to 10 min idle; SIGTERM exits 143, SIGINT/interrupt() ends turn; `--bare` (planned `-p` default), `--max-budget-usd`, `--permission-prompts none`; since v2.1.302 unset `-p` runs default in Manual mode (prompts are denied, not queued).

**Agent SDK.** Wraps the CLI binary; TS `@anthropic-ai/claude-agent-sdk` v0.3.346 (npm, 2026-12-14), Py `claude-agent-sdk` v0.2.193 (PyPI, 2026-12-11). `query()` with streaming input (async generator of user messages), `interrupt()`, result messages with subtypes, per-message responses; other pages document sessions resume/fork, `canUseTool`, hooks. 0.x versioning = evolving.

**Channels.** MCP servers that push events into a running session; event arrives as `<channel source="plugin:fakechat:fakechat">`; Claude answers via the channel's `reply` tool. Enable: `--channels plugin:<name>@<marketplace>` (official: telegram/discord/imessage/fakechat); custom: `--dangerously-load-development-channels` accepting `plugin:<...>` or `server:<name>`. Research preview; only Anthropic-allowlisted plugins otherwise; per-session opt-in mandatory; org gate `channelsEnabled`/`allowedChannelPlugins`; "permission relay capability" lets remote allowlisted senders approve prompts; MCP "protocol revision 2026-07-28". The project's 2026-12-01 note remains accurate (research preview, dev-flag `server:<name>`, `--channels` opt-in; docs now even ship an official fake/test channel `fakechat`, plus a `channels-reference.md` build guide).

**Permissions.** Modes: `default`, `acceptEdits`, `plan`, `auto` (classifier-reviewed), `dontAsk` (auto-deny), `bypassPermissions`. Bypass via `--dangerously-skip-permissions` / `--permission-mode bypassPermissions` / `defaultMode` setting (not project settings); first interactive use requires a warning-dialog acceptance; refused as root, refused with `--restricted`; policy `disableBypassPermissionsMode: "disable"`. Even bypass still prompts/denies: explicit ask rules, `requiresUserInteraction` tools, critical-path `rm` removals, out-of-tree writes under block settings, cross-session safeguards. Fully unattended is documented for containers/VMs with bypass + non-root user.

## C. Unattended "automatic mode" feasibility

Works today (documented): an external orchestrator can (1) spawn and drive sessions via Agent SDK streaming input or `claude -p --output-format stream-json --input-format stream-json` with `--resume`; (2) run daemon sessions via `claude --bg` and read state with `claude agents --json`; (3) inject work into a live session via the messaging socket or channels (research preview); (4) run approval-free with `dontAsk`+allowlists, `auto`, or `bypassPermissions` in a sandbox; channels' permission relay even allows a remote approver.

Blocks it: agent teams don't run headless; channels are allowlisted/preview and need per-session opt-in plus auth and Bun for official plugins; a channel that negotiates protocol revision 2026-07-28 isn't registered on the v2 MCP client runtime; scheduled/cron work dies with the session; `claude -p`'s Manual default denies prompts unless modes/allowlists are configured; no documented app-server protocol.

Smallest integration: a Python orchestrator using `claude-agent-sdk` (streaming `query()`, `canUseTool` for approvals, `interrupt()`, session resume), falling back to `claude --bg` + `claude agents --json` for long-lived sessions, with the messaging socket as the inject-into-live-session path.

## D. Not found / open questions

- No documented `app-server`/IPC protocol; open feature request anthropics/claude-code #108005. INFERRED: VS Code extension uses an internal protocol, undocumented.
- Channel wire protocol details live in `channels-reference.md` (linked from channels page, not fetched).
- `/en/goal` ("Keep Claude working toward a goal") and `/en/deep-links` exist in nav but were not reviewed.
- No official stability tier stated for Agent SDK (0.x versions only). UNVERIFIED: exact GA date.

## E. Sources (all accessed 2026-12-14)

- https://code.claude.com/docs/en/sub-agents
- https://code.claude.com/docs/en/agent-teams
- https://code.claude.com/docs/en/cross-session-messaging
- https://code.claude.com/docs/en/agent-view
- https://code.claude.com/docs/en/headless
- https://code.claude.com/docs/en/channels
- https://code.claude.com/docs/en/permission-modes
- https://code.claude.com/docs/en/scheduled-tasks
- https://code.claude.com/docs/en/agent-sdk/overview
- https://code.claude.com/docs/en/agent-sdk/streaming-vs-single-mode
- https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md (versions through 2.1.346)
- https://www.npmjs.com/package/@anthropic-ai/claude-agent-sdk
- https://pypi.org/project/claude-agent-sdk/
- https://github.com/anthropics/claude-code/issues/108005 (via web search)
