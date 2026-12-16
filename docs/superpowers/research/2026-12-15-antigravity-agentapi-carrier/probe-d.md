# Antigravity native carrier through `agentapi` - the live validation of 1.0.0-beta.8 (lane N4)

**Date:** 2026-12-16
**Status:** evidence record written by the dispatcher of the `zc-main` installation when the owner closed Assignment 8; the facts come from the owner's live run and from the records of the Antigravity installation's own team (`ag-main`), cited line by line - none of them was re-run by this dispatcher, and the Guardian has not verified this record
**Applies to:** Antigravity App 2.38.0 on Windows; the released plugin 1.0.0-beta.8; the agent's own terminal tool (`run_command`)
**Where:** the owner's workstation; the launcher transcript and the four spawned role transcripts are named in section 1 of the Assignment 9 plan

Labels: FACT = seen in a recorded output and cited below; SECOND-HAND = recorded by another actor from its own run; OPEN = not recorded as verified.

## 1. What happened

The owner released 1.0.0-beta.8 on 2026-12-15 and ran the live validation on the next day: the first launch of the four `ag-main` role chats through the carrier. The launch itself worked - four conversations were spawned by `handoff_channel.py push` - and it hit frictions that no local test could see. The Antigravity installation's dispatcher recorded them the same day and closed them as Assignment 9 (`docs/superpowers/plans/2026-12-16-ag-main-launch-friction-fixes.md`); the owner confirmed the fixed flow as a full pass (ledger Step 351). The functional gaps that remain are Assignment 10, the hybrid carrier (`docs/superpowers/plans/2026-12-16-antigravity-hybrid-carrier.md`), in flight when this record was written.

## 2. The open questions of the plan, one by one

| Id | Question | Result | Where it is recorded |
|---|---|---|---|
| O1 | Do the framework's hooks fire in a spawned conversation? | CLOSED - SECOND-HAND: the SessionStart hook fired in newly spawned chats and failed closed with `IDENTITY_UNRESOLVED`, because the new conversation id was not yet in the launch record | Assignment 9 plan, section 1, item 1; `observations.md`, 2026-12-16 |
| O2 | What does a spawned conversation do in Request Review mode? | OPEN - no run has recorded it | - |
| O3 | Does an idle dispatcher wake without any input? | CLOSED 2026-12-15 by the owner | the plan, section 8 |
| O4 | Semantics of `--as-user`, `--model`, `--profile` | IN FLIGHT - `--model` and `--title` are being added to `push` by Assignment 10 (lane H1); their live semantics are not recorded yet, and `--as-user` and `--profile` are not recorded at all | Assignment 10 plan |
| O5 | Does a spawned conversation load project skills, agents and MCP servers? | OPEN - no run has recorded it | - |
| O6 | `new-conversation` from a conversation outside any project | OPEN - optional, not run | - |
| O7 | Quota accounting of spawned conversations | not planned | the plan, section 8 |
| O8 | Command-line length and metacharacters through the batch wrapper | MEASURED on the output side - SECOND-HAND: `run_command` truncates a long stdout at about 12 KB and dropped 2.4 to 8.3 KB from the middle of 10.6 to 11.1 KB payloads; the command-line limit of the doorbell itself was not measured (the helper refuses an over-long message by design) | Assignment 9 plan, section 1, item 3 |

## 3. The two facts the guard text named for N4

1. Which shell the Antigravity terminal runs `run_command` with: FACT - Windows PowerShell 5.1. Recorded twice: in the header of `probe-c.md` (the owner's run: `run_command`, PowerShell), and by the dispatcher's own observation of a process tree on 2026-12-16 at 19:17 - `language_server.exe` started `C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe -Command ...`, which started `python.exe tests/run_parallel.py`. One workstation, one sample; other installations may differ.
2. Whether the `agentapi` CLI's parser accepts a flag before the subcommand: OPEN - not recorded. The guard keeps matching both orders.

## 4. The rest of the live checklist

- The role activates from files, reads the packet, the reply returns: SECOND-HAND pass. The single-phase launch of `session-launch.md` was unexecutable on Antigravity (the conversation id is unknown until the conversation exists); Assignment 9 replaced it with a two-phase launch and named `send_message` as the return channel; the owner confirmed the flow as a full pass (Step 351).
- The guards in a live role conversation (a role's `agentapi` call, a token print): OPEN as a live exercise - no run has recorded a denial. They are covered by the test suite and by the Guardian's probes only. The live run found a gap next to them: `push` did not check the dispatcher monopoly (Assignment 9 plan, section 1, item 7; closed by lane F2).
- The ledger row lands from a role chat: SECOND-HAND - the Antigravity Steward and the other roles wrote their rows from inside Antigravity (Steps 350 to 357 of the ledger carry the `ag-main` actor ids).

## 5. What this record does not claim

Nothing here was re-run by the `zc-main` dispatcher, and the Guardian has not verified this record. Every line names where the fact was written, so that a later reader can check the source.
