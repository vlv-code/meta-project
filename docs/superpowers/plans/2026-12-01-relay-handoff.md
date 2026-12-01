# Wave R — `relay-handoff`: optional skill for meta-project -> harness delivery

**Date:** 2026-12-01
**Author:** agent-dev-lead (zc-main), dispatcher
**Base:** dev @ 6e28243
**Status:** integrated 2026-12-01, awaiting independent acceptance (Step 132 in tasks.md, `- [>]`); discussion and research in `2026-11-30-hooks-discussion.md` §4.5, §10, §11
**Owner decision:** "make it an optional meta-project feature as a new skill; Claude Code are the trendsetters, others copy, so build one universal algorithm on the Claude channel model with a slot for other harnesses".

## Decision-RTL
- `Goal:` deliver a structured Handoff Packet from one role's session into another role's session without the user copy-pasting it; today the only path is the user relaying prompts (manage rule 2).
- `Affected North Stars:` No Context Bloat (one passport line, one optional tool in the session only when enabled); Default Deny Boundaries (relay off until the scenario declares `handoff_relay: enabled`; packets never leave `.agents/handoffs/`); Default Closed Tooling (pure stdlib MCP channel server, opt-in registration); Evidence-First (packets carry facts gathered by commands).
- `Rationale:` the transport is a local inbox (works on every harness); delivery is a provider. The Claude Code channel (`notifications/claude/channel`, capability `experimental['claude/channel']`) is the reference provider because it pushes into an open session; the hook banner is the universal fallback at the next session start; other harnesses become new providers through the same interface.
- `Risks & Trade-offs:` the channel is a Claude Code research preview (protocol may change; needs `--channels`/dev flag at session start; interactive only); no live Claude Code on the dev machine, so the server is verified against a fake client built from the reference page; authority is textual (the packet carries `authority` derived from `delegation_level`), not enforced by a hook; packets are machine-local working state (never committed).
- `Verification Result & Impact:` integrated tree, 2026-12-01 — parallel battery 805 tests / 209 classes / 0 failures / 2 env skips / no `[TREE-MUTATION]` (765 before the wave, +40); pyflakes clean; 0 template drift; boundary gate 26 files conform; identity 0 errors; live: the plugin command line now resolves `Installation=zc-main` (was `HEALTHY_NEW_HARNESS | unbound`), `hooks/install.py verify` passes for claude-code and zcode in a temp repository, `handoff_channel.py send` refuses with exit 2 and zero writes on this repository because the relay is not declared here. Dispatcher hardening on review: skill flags corrected to the real CLI; channel delivery flipped to at-least-once (send, then mark) with two tests; inventory locks updated (11 skills, 18 resource components). Not verified live: the Claude Code channel itself (no Claude Code on the dev machine) — only the bundled fake client and the `doctor` self-test.

## Super sessions during integration (for the Guardian)
- `tests/test_manifests_and_packaging.py`: `EXPECTED_SKILL_COUNT` 10 -> 11; `test_skill_glob_is_exactly_nine` renamed to `..._is_exactly_eleven` (the old name already asserted 10).
- `tests/test_sync_and_resources.py`: resource component count 17 -> 18, test renamed to `test_resource_component_count_is_eighteen`; the new reference added to `test_references_resource_components_declared`.
- `tests/test_handoff_channel.py` (worker's fresh file, adjusted by the dispatcher): two delivery-order assertions now wait for the move to `delivered/` (bounded, 3 s) instead of demanding it at the instant of the notification; two new tests lock the order.

## Shared contract

### Scenario key (done by the dispatcher, TDD)
`scenario.handoff_relay`: `enabled` | `disabled`; absent/null = not declared = disabled. `scripts/_common.py::VALID_HANDOFF_RELAY_POLICIES`, `scripts/verify_identity.py::resolve_handoff_relay_policy(registry)` (same shape as `resolve_subagent_policy`), validation in the registry and in the init report.

### Packet
`<repo>/.agents/handoffs/<to_role_id>/inbox/<created_utc YYYYMMDDTHHMMSSZ>-<packet_id>.json`; after delivery/ack the file moves to the sibling `delivered/` directory. `packet_id` = `h-` + 12 hex.
```json
{
  "schema_version": "1.0.0",
  "kind": "handoff" | "reply",
  "packet_id": "h-0123456789ab",
  "in_reply_to": "h-..." | null,
  "from": {"role": "<role_id>", "actor_id": "<qualified>", "installation": "<installation_id>"},
  "to": {"role": "<role_id>"},
  "skill": "<skill directory name>" | null,
  "authority": "notify_only" | "approved_plan" | "autonomous",
  "plan_ref": "<text>" | null,
  "subject": "<single line>",
  "body": "<markdown, LF>",
  "facts": {"<key>": "<string>"},
  "created_at": "<YYYY-MM-DDTHH:MM:SSZ>"
}
```
Authority: `delegation_level` = `autonomous` -> `autonomous`; `controlled` -> `approved_plan` only with a plan reference, else `notify_only`; `strictly_manual` -> `notify_only`; anything else -> `notify_only`.

### Lanes
- R1 (flash worker): `scripts/handoff_channel.py`, `tests/test_handoff_channel.py` — send / list / read / ack / serve / doctor.
- R2 (flash worker): `skills/relay-handoff/SKILL.md`, `skills/relay-handoff/references/channel-protocol.md`, `hooks/dispatch.py` (inbox line + script-mode host-detection fix), `tests/test_hooks.py`, `templates/release_manifest.json`, `AGENTS.md` §4, `templates/AGENTS.md` §4, `README.md`, `README.ru.md`, `skills/init-meta-project/SKILL.md` (hygiene ignore entry), mirror sync.
- Dispatcher: integration, knowledge refresh, Step 132 via `record_step`, gates, handoff.
