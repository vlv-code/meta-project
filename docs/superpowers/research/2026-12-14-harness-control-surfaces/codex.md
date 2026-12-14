# OpenAI Codex: agent-driven control surfaces — research report

**Date:** 2026-12-14
**Status:** research assistant report — a LEAD until `verification.md` checks it; labels as the assistant set them
**Applies to:** Codex CLI v0.177.4 stable / repository main, as the assistant read them on 2026-12-14
**Labels:** D = DOCUMENTED (official page or the official repository says it), I = INFERRED, U = UNVERIFIED.

## A. Summary table

| Surface | What it does | Caller | Maturity | Source |
|---|---|---|---|---|
| Subagents / custom agents (`spawn_agent`, `followup_task`, `send_message`, `spawn_agents_on_csv`, `/agent`) | In-session spawning, steering, stopping of child agent threads; custom TOML agents | Agent in session | Enabled by default; "experimental and may change" (D) | developers.openai.com/codex/subagents |
| `codex exec` | Headless one-shot runs, JSONL events, schema output, resume | External program | Stable (D) | developers.openai.com/codex/noninteractive |
| Codex SDK (TS `@openai/codex-sdk`, Python `openai-codex`) | Start/run/resume/fork threads, steer/interrupt turns, stream events | External program | TS GA; Python beta (D) | developers.openai.com/codex/sdk; openai/codex `/sdk` |
| `codex app-server` (JSON-RPC 2.0) | Full thread/turn lifecycle, approvals relay, process control, events out | External program | Experimental; "isn't supported for production workloads" (D) | developers.openai.com/codex/app-server; /codex/mcp-server |
| MCP client (`[mcp_servers]`) | Codex calls external tools/servers | Both (server owner = external; calls = agent) | Stable (D) | developers.openai.com/codex/mcp |
| Codex-as-MCP-server (`codex mcp-server`) | Let other agents drive Codex via MCP | External program | REMOVED; migrate to app-server (D) | developers.openai.com/codex/mcp-server |
| Hooks (12 lifecycle events) | External scripts get events, decide allow/deny/block | Both | Shipped; managed-hooks controls in `requirements.toml` (D) | repo `codex-rs/hooks/`; docs/codex config.md |
| `notify` | External program invoked on `agent-turn-complete` | External | Stable config key (D) | repo `codex-rs/core/src/config/mod.rs` |
| `codex app-server daemon` + remote control | Long-lived server for remote clients (desktop/mobile, SSH) | External program | Experimental (D) | repo `codex-rs/app-server-daemon/README.md` |
| Codex Cloud tasks | Cloud-hosted agent runs | Human UI / app | No public create-task REST API found (D-absence) | learn.chatgpt.com/docs/cloud; openai/codex discussion #6194 |

## B. Details per surface

**1. Subagents (D, /codex/subagents).** Codex "handles orchestration… spawning, routing follow-up instructions, waiting for results, and closing agent threads." Built-ins: `default`, `worker`, `explorer`; custom agents = TOML in `~/.codex/agents/` or `.codex/agents/` (`name`, `description`, `developer_instructions`, optional `model`, `sandbox_mode`, `mcp_servers`). Limits: `[agents] max_threads` default 6, `max_depth` default 1; only spawns when explicitly asked. `spawn_agents_on_csv` fans one worker per CSV row; each must call `report_agent_job_result` (per-worker default timeout 1800 s). Subagents inherit parent sandbox; in non-interactive flows an action needing a fresh approval "fails and Codex surfaces the error back to the parent workflow." Repo corroborates tool names (`spawn_agent`, `followup_task`, `send_message`, `fork_turns` param) in `codex-rs/prompts/src/model_messages/multi_agent.rs`; feature flags `multi_agent` (deprecated, on), `multi_agent_v2` (stable, off by default) in `codex-rs/features/src/lib.rs`. App-server item type `collabToolCall` and `sourceKinds` `subAgent*` (D, /codex/app-server).

**2. `codex exec` (D, /codex/noninteractive).** Streams progress to stderr, final message to stdout; `--json` emits JSONL events (`thread.started`, `turn.started/completed/failed`, `item.*`, `error`); `--output-schema` + `-o` enforce a JSON Schema final response; `codex exec resume --last | <SESSION_ID>` continues runs; default sandbox read-only, `--sandbox workspace-write|danger-full-access`; `--full-auto` is a deprecated compat flag; `--ephemeral`, `--skip-git-repo-check`, `CODEX_API_KEY` (exec-only).

**3. SDK (D, /codex/sdk + repo).** Python SDK "controls the local Codex app-server over JSON-RPC"; `thread_start/resume/fork/archive/list`, `turn()` returns `TurnHandle` with `steer()`, `interrupt()`, `stream()`; multiple concurrent turns per client; `ExternalMessage` injects cross-agent content with tool-level (not user) authority — requires CLI ≥ 0.151.0 (repo sdk/python/docs). Default `ApprovalMode.auto_review`. TS SDK wraps the CLI as JSONL child process, `runStreamed()`, `outputSchema`, `resumeThread()` (repo sdk/typescript/README.md).

**4. App-server (D, /codex/app-server).** JSON-RPC 2.0 over stdio (default), Unix socket, or WebSocket (experimental, token auth flags); `initialize` handshake; `experimentalApi` capability gates experimental methods. Methods include `thread/start|resume|fork|read|list|archive|delete|compact/start|rollback|inject_items`, `turn/start|steer|interrupt`, `review/start`, `command/exec`, `process/spawn` (experimental), plus approval requests pushed to the client (`item/commandExecution/requestApproval`, decisions `accept|acceptForSession|decline|cancel`) — i.e., a program can answer approvals. `thread/status/changed` exposes `waitingOnApproval`. Versioned schemas via `codex app-server generate-ts|generate-json-schema`.

**5. Hooks (D, repo `codex-rs/hooks/schema/generated/`).** Events: `session-start`, `session-end`, `user-prompt-submit`, `pre-tool-use`, `post-tool-use`, `permission-request` (decisions `allow`/`deny`), `stop` (`block`/continue), `subagent-start`, `subagent-stop`, `pre-compact`, `post-compact`, `interrupt`, `model-request`. Docs: inline `[hooks]` in `config.toml` or `hooks.json` (search summary of developers.openai.com/codex/hooks — U for full page text). `notify = ["notify-send","Codex"]` invokes an external program with `{"type":"agent-turn-complete",...}` (D, repo config source).

**6. Removed/other.** `codex mcp-server` and `codex-mcp-server` binary removed; app-server is the replacement and "isn't an MCP server" (D). GitHub Action `openai/codex-action@v1` runs Codex in CI (D, exec page).

## C. Unattended "automatic mode" feasibility

- **Works today (D):** unattended runs are a first-class case — `codex exec` with `approval_policy` `never` (+ chosen sandbox) is the documented automation path; app-server lets a program start, steer, interrupt, inject (`thread/inject_items`, `ExternalMessage`), and answer approvals itself, so a Codex-orchestrator driving N Codex sessions with no human relay is technically possible now. A Codex agent can also run `codex exec`/SDK calls as an ordinary tool from inside its own session (I — nothing forbids it; it's just a CLI).
- **Blocks/caveats (D):** app-server is explicitly experimental/"not supported for production workloads"; Python SDK is beta; subagent approvals fail closed in non-interactive flows; managed `requirements.toml` `decision = "prompt-user"` checkpoints force a human even with automatic review (D, repo app-server README); WebSocket transport unauthenticated by default; no public REST API to create Codex Cloud tasks.
- **Smallest integration (I):** spawn `codex app-server` over stdio from the orchestrator, use `thread/start` (`approvalPolicy`, `sandboxPolicy` per thread) + `turn/start`, read notifications, answer approval requests programmatically, `turn/interrupt` to cancel; or the Python SDK (`pip install openai-codex`) which wraps exactly that protocol.

## D. Not found / open questions

- Public cloud-task REST API: not found (community request open, GitHub discussion #6194).
- Official full Hooks page and Permissions page text: fetch blocked (bot protection); event lists verified from repo schemas instead.
- "Agent message board" cross-agent channel: repo-only (`agent_message_board` feature, Stage::UnderDevelopment, off by default) — no user docs found.
- IDE-extension subagent visibility: "coming soon" (D, subagents page).
- Pricing/plan gating for SDK/app-server: not found beyond auth modes (API key, ChatGPT OAuth, experimental `chatgptAuthTokens`, Bedrock).

## E. Sources (all accessed 2026-12-14)

- https://developers.openai.com/codex/noninteractive (exec, JSONL, resume, sandbox flags)
- https://developers.openai.com/codex/subagents (subagents, custom agents, fan-out)
- https://developers.openai.com/codex/app-server (JSON-RPC methods, approvals, transports)
- https://developers.openai.com/codex/sdk (SDK overview, Python beta)
- https://developers.openai.com/codex/mcp (MCP client config)
- https://developers.openai.com/codex/mcp-server (MCP server removal)
- https://github.com/openai/codex — raw files on `main`: `codex-rs/app-server/README.md`, `codex-rs/app-server-daemon/README.md`, `codex-rs/docs/protocol_v1.md`, `codex-rs/features/src/lib.rs`, `codex-rs/prompts/src/model_messages/multi_agent.rs`, `codex-rs/hooks/schema/generated/*`, `codex-rs/core/src/config/mod.rs` (notify), `sdk/python/docs/api-reference.md`, `sdk/typescript/README.md`, `docs/exec.md`, `docs/config.md`
- https://api.github.com/repos/openai/codex/releases (v0.177.4, 2026-12-12)
- https://learn.chatgpt.com/docs/cloud and https://github.com/openai/codex/discussions/6194 (cloud API absence)
- https://developers.openai.com/codex/hooks (via search summary only — event names verified in repo instead)
