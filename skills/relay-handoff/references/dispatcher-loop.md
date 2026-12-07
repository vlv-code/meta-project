# Dispatcher Loop — Reference (Wave S, `relay-handoff`)

One algorithm for the intake dispatcher on an installation whose roles run as
launched chats (ZCode native session tools). The user talks to the dispatcher;
the dispatcher is the only role that writes to role chats.

## Preconditions — refuse otherwise

1. The installation declares the `orchestrator-hosted` dispatcher binding.
2. The scenario declares `handoff_relay` as `enabled`.
3. The target role has a live chat recorded in the latest manage report
   (`launch.roles.<role>.session_id`). A recorded id is host-local: verify the
   chat still exists before use.
4. `python scripts/handoff_channel.py doctor --from-actor <ACTOR_ID>` states
   the binding and lists the recorded chats.

## The loop — one task in flight

1. Decompose the request; build the Handoff Packet from facts, not memory.
2. Store the packet:
   ```bash
   python scripts/handoff_channel.py send --from-actor <dispatcher actor_id> --to-role <role_id> \
     --subject "<single line>" --body-file <body.md> [--facts-json <facts>] [--plan-ref <ref>]
   ```
3. Push its text into the role chat: `read --role <role_id> --packet <id>` for
   the text, then `SendToSession` (`start_now` when the chat is idle, queued
   when it is busy).
4. Mark it delivered — the sender-side counterpart of the receiver's `ack`:
   ```bash
   python scripts/handoff_channel.py delivered --from-actor <dispatcher actor_id> --role <role_id> \
     --packet <packet_id> --via zcode-session
   ```
5. Wait: `WaitSessions` on the chat, within the wait budget below.
6. Read the result: `ReadSession` — the `summary` view first (status,
   `availableActions`), then `messages` for the last assistant text.
7. Report to the user: the result, the packet id, and anything left open.

Steps 2 to 4 keep the delivery order at-least-once: a packet is sent before
it is delivered. A stop between them re-ships the packet at the role's next
session start; the receiver de-duplicates by packet id.

## Wait budget

- 5 waits × 5 minutes (`WaitSessions` accepts up to 300000 ms per call), then
  stop and report to the user. The user says "проверь" to continue waiting.
- `needs_attention` in the chat state is reported at once, with the chat id.
- Scheduling (`CronCreate`) only on an explicit user request.

## Stopped early

The chat is idle and the result is missing: one
`SendToSession("<session_id>", "продолжай: <reason>")`, then wait again. Once
per packet. A second stop is reported as `needs_attention`.

## One task in flight

Never two roles editing one working tree at once: the next packet goes out
after the previous role reported. Read-only packets (reviews, audits) may
overlap only when the user asks for it.

## Result extraction

- Tool turns are empty-text messages: command output is not visible to the
  dispatcher. Ask the role to put the numbers and test ids in its reply.
- A missing or truncated result is reported as missing, never reconstructed.

## Rules

- Packets are role ← dispatcher only and are never sent role to role: a packet
  one role addresses to another is relayed by the dispatcher.
- Red-Zone confirmations, pushes and releases stay with the user. The
  dispatcher must never approve a permission for another chat, and never infer
  identity from a title. Identity is the `ACTIVATED | <actor_id> | ...` verdict
  line recorded at launch, re-checked with
  `python scripts/verify_identity.py --check --actor <ACTOR_ID>` when in doubt.
