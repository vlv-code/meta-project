# ZCode: agent-driven session control — research report

**Date:** 2026-12-14
**Status:** research assistant report — a LEAD until `verification.md` checks it; labels as the assistant set them
**Applies to:** ZCode Desktop 4.2.0 build `f472766a`; all sources accessed 2026-12-14

## A. Summary

| Surface | What it does | Caller | Maturity | Source |
|---|---|---|---|---|
| Session-control tools (CreateSession, SendToSession, WaitSessions, ReadSession, OpenSession, ForkSession, InterruptSession, RenameSession, ListSessions; app-only ListProjects, SetSessionArchived/Pinned) | Create/steer/read/interrupt other chats of the same app instance | Agent in session | Shipped in binary; **observed only** (undocumented) | zcode.cjs (local) |
| Agent tool + SendMessage (TaskStop/TaskOutput) | Spawn subagents (general-purpose, Explore built-in; user types from `~/.zcode/agents/*.md`), continue them by ID | Agent in session | Stable, documented | docs/subagents; zcode.cjs |
| Cron tools (CronCreate/Update/Delete/List), OffPeak tools | Schedule prompts into future sessions | Agent in session | Documented feature; tool names observed only | docs/automations; zcode.cjs |
| Hooks (7 events) | External scripts observe/inject; PermissionRequest hook auto-approves; Stop hook forces continuation (max 3) | External program | Documented, executes | docs/hooks; diagnosing-hooks SKILL.md |
| CLI headless: `zcode -p`, `--target`, `--output-format stream-json`, `--mode yolo` | One-shot session from a program | External program | In binary; **observed only** officially, third-party confirmed | zcode.cjs; multica issue #5361 |
| `zcode app-server` / `agent-server --stdio` | Long-lived JSON-RPC-style protocol server over stdio; desktop UI is its client | External program | Undocumented, in active use | zcode.cjs; pi.dev zcode-provider |
| Bot Channel (Telegram/WeChat/Feishu), Remote Control (mobile web) | Human-injected work; bots run tasks in **yolo mode** | Human relay | Documented | docs/bot-channel, docs/remote-control |
| Plugins / MCP | Plugin hooks, commands, MCP servers auto-connect | Both | Documented | config-guide SKILL.md; docs/mcp |
| "Channels" (`claude/channel` protocol, `--channels`) | None | — | **Not supported**: manifest `channels` field "recorded but not executed"; no `claude/channel` or `--channels` string in runtime | diagnosing-plugins SKILL.md; zcode.cjs |

## B. Details

**1. Session-control tools** (`C:\Users\adm_zhuravlev\AppData\Local\Programs\ZCode\resources\glm\zcode.cjs`, offsets ~7.95M): full input/output schemas plus policy text. Notably: "Create or send work only when authorized by the user or an existing delegation. Keep the target session's permissions; this tool never approves its later permission requests." CreateSession "creates a root session and submits its first prompt", SendToSession "busy targets queue it", WaitSessions "cancelling this wait does not stop target execution", InterruptSession "interrupt only expectedExecutionId". Idempotency via `retryOf`/requestId. Two binding scopes exist: `cli` (bound workspace) and `app` (across projects) — the desktop exposes the `app` set. Guard code throws "Session control is unavailable in this execution context" for subagents (`runtimeScope==="subagent"`); only the root session may call them. Non-read-only calls carry `needsApproval: true` under permission `session_control.<method>` — the user (or a permission hook) approves each. This matches live findings (OpenSession required before SendToSession to an unopened chat).

**2. Agent tool / subagents**: documented stable. Subagent types come from `.zcode/agents/*.md` frontmatter (model, thoughtLevel, tools, disallowedTools, maxTurns, background, injectAgentsMd); `general-purpose` and `Explore` are built-in. Live-observed `flash-worker`/`same-model-worker` are user files in `C:\Users\adm_zhuravlev\.zcode\agents\`. SendMessage continues a spawned agent by ID ("resumed it in the background with your message" on a stopped agent). No nesting: subagents cannot spawn subagents.

**3. Cron / OffPeak**: agent-callable CronCreate takes cron or `delayMinutes` plus a full prompt; fires send that prompt into a session unattended. Documented as Scheduled Tasks: desktop-local scheduler, max 20 tasks, missed triggers "Skipped", results land in a bound or new session. OffPeak (Idle-time Tasks) uses a ticket/quota system with per-task state machine (queued/paused/running/...).

**4. Hooks** (diagnosing-hooks SKILL.md; docs/hooks): exactly seven events (SessionStart, UserPromptSubmit, PreToolUse, PermissionRequest, PostToolUse, PostToolUseFailure, Stop). A PermissionRequest hook can auto-approve or auto-deny (`decision.behavior`); PreToolUse can allow/ask/deny and rewrite input; Stop `decision: block` forces continuation up to 3 times; `additionalContext` injects content. Config-file hooks need `hooks.enabled: true`; plugin hooks auto-enable and run regardless of marketplace (matches live `${CLAUDE_PLUGIN_ROOT}` finding; `.claude/settings.json` read as legacy).

**5. Headless CLI / protocol servers** (zcode.cjs `parseGlobalArgs`): `-p/--prompt`, `--target <objective>` (Goal mode), `--resume`, `-c/--continue`, `--mode` (build, edit, plan, yolo, guarded), `--output-format text|json|stream-json`, `--agent-always-background`, `--surface terminal|desktop`, `--disallowed-tools`, `--attach`. Subcommands `app-server` and `agent-server` (`isProtocolServerInvocation`, `--stdio`); the Electron desktop app runs them internally (User-Agent source "electron"). The internal protocol exposes `appControl*` methods and `session/create|send|subscribe|events|stop|fork|setMode|setModel...`. No official doc; third parties (multica #5361, pi.dev `zcode-provider`) already drive ZCode via `app-server --stdio`. No public source repo or SDK found.

**6. Bot Channel / Remote Control**: documented, human-facing; a bot task "runs in yolo mode (full access) with questions surfaced as buttons" — proof ZCode itself runs tasks unattended when the entry channel is trusted.

## C. Unattended "automatic mode" feasibility

**Works today, same instance**: an orchestrator chat can create worker chats, inject prompts (queued when busy), wait, read results, interrupt, rename, archive — the full dispatcher loop from inside ZCode, no human per hop. Cron/off-peak add time-driven injection; hooks give an external program event-out (PreToolUse/PostToolUse/Stop carry session ids) and decision-in.

**Blocks**: (1) every non-read-only session-control call itself needs approval unless pre-allowed (permission `session_control.*` patterns or a PermissionRequest/PreToolUse hook auto-allowing); (2) created sessions keep their own permission mode and the control tool "never approves later permission requests" — workers must be pre-set to yolo/auto/dontAsk (mode enum confirmed: `default|yolo|guarded|plan|edit|acceptEdits|auto|dontAsk|bypassPermissions|autoEdit|build`, with claudeCode-mode migration aliases) or have an approving PermissionRequest hook; (3) subagents cannot use session control (root-binding); (4) the desktop must stay running (cron skips missed fires); (5) no documented external protocol.

**Smallest external integration**: spawn one headless ZCode per worker — `zcode -p "<task>" --output-format stream-json --mode yolo --cwd <repo>` — and parse stream-json for completion; or keep one long-lived `zcode app-server --stdio` and speak its (undocumented, reverse-engineered) protocol. In-app alternative that needs no external program: orchestrator chat + session-control tools + workers pre-set to a no-prompt mode + plugin hooks for event taps.

## D. Not found / open questions

No official CLI/headless/SDK documentation; no public ZCode source repository; app-server protocol spec and auth; whether CreateSession's schema can set the created session's permission mode; stream-json event schema; whether `--attach` supports programmatic steering of a running TUI session. The public docs site does exist (`zcode.z.ai`) but covers no programmatic surfaces.

## E. Sources

- `C:\Users\adm_zhuravlev\.zcode\cli\plugins\cache\zcode-plugins-official\zcode-guide\0.3.0\skills\` — all six SKILL.md + README (accessed 2026-12-14)
- `C:\Users\adm_zhuravlev\AppData\Local\Programs\ZCode\resources\glm\zcode.cjs` — tool schemas/policy strings at offsets ~0.92M, 7.95M, 8.3M, 9.2M, 13.3M, 15.5M; CLI parser at ~0.49M, 5.65M, 16.18M (ZCode Desktop 4.2.0)
- `C:\Users\adm_zhuravlev\.zcode\agents\flash-worker.md`, `same-model-worker.md`
- https://zcode.z.ai/en, /en/docs, /en/docs/subagents, /en/docs/hooks, /en/docs/bot-channel, /en/docs/remote-control, /en/docs/automations, /en/changelog (2026-12-14)
- https://github.com/multica-ai/multica/issues/5361; https://pi.dev/packages/zcode-provider (2026-12-14)
