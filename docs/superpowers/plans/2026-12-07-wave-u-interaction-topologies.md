# Wave U — interaction topologies: route vs chain

**Date:** 2026-12-07, finalized 2026-12-08
**Author:** agent-intake-dispatcher (zc-main), drafted on the owner's request
**Base:** dev @ `8ee0d16` (= `origin/dev`, pushed 2026-12-08 16:55, owner-confirmed); tag `v1.0.0-beta.6` placed (`5bbb778`); Step 167 **open in that commit** (`8ee0d16` — the steward's closeout recorded only his telemetry row; the ledger row stays `- [>]`), closed by the owner via `record_step --close 167` — uncommitted (v8 correction); E1's remaining open item: the Guardian acceptance record for Step 165 (asserted by the owner in the commit instruction, not on the ledger); Wave S plan at revision 5 — lanes S1–S7 and S5 Tier 1 implemented and green, live end-to-end run passed 2026-12-08 (Step 164)
**Status:** FINAL v9 (2026-12-08) — all owner decisions recorded (U1–U8, §8) + owner instruction U9 (competency matrix); reconciled against the shipped Wave S reality (D10/D11 applied, relay enabled, battery 940/236, OpenSession observation), against the auditor report of the same day (8 factual corrections + 7 design holes, §0.1), against the dev-lead review of v6 relayed by the owner (six tails + base, §0.2), against the owner's v8 notes (two factual corrections + attribution + re-sync placement + drift-lock timing, §0.3), and against the v9 order fix (§0.4: the drift-lock contract is born with the pre-E2 one-shot sync, not at U3). Sequenced AFTER Wave S (owner: «он пойдёт после текущего»); entry conditions E1–E4 in §6. Implementation awaits the owner's word; nothing implemented.
**Letter note:** `Wave T` is taken historically (roadmap §11.0, test consolidation, already executed); this wave takes `U`. ADR #26 shipped with Wave S; #27 is free for this wave (lock: `tests/test_docs_invariants.py` `required_adrs`, bumped in lane U7).
**Naming note (owner decision U2, 2026-12-07):** mode 1 = **`route`** (every hop dispatcher-mediated), mode 2 = **`chain`** (agents exchange packets directly). This supersedes the draft's `hub`/`relay` names. The packet routing-table field is renamed `chain` → **`roster`** to avoid overloading the mode name `chain` (derived dispatcher decision — owner may veto). The reference file `chain-relay.md` is renamed **`chain-protocol.md`**. Names of existing artifacts are NOT changed: the `relay-handoff` skill, the `handoff_relay` scenario gate, and the "relay gate" wording stay as they are.

---

## 0. Summary

Wave S gives automatic mode one dispatcher loop — every inter-role hop is mediated by the dispatcher (§2.4: «a packet one role addresses to another is relayed by the dispatcher, never sent role to role»). The owner asked for a second interaction variant and a choice at init. Wave U formalizes two topologies for automatic mode:

1. **route** (star) — everything through the dispatcher: each hop is dispatcher-mediated (prompt/packet → target → verdict back → next hop or rework loop). This is Wave S's loop, formalized as mode 1.
2. **chain** — the dispatcher only at the edges: intake (clarify → plan → chain proposal → user confirmation) and egress (final report cross-checked against the plan → user, or rework routed to the right agent). Chain agents exchange Handoff Packets directly: worker → checker → worker (fix loop) → … → last agent → dispatcher.

Intake and egress are IDENTICAL in both modes; the modes differ only in intra-chain routing. The default is asked once at init (automatic branch only), recorded per installation, changeable later through manage, and — under the owner's hybrid decision (U4) — the dispatcher may propose a task-scoped switch at intake when the task shape obviously mismatches the default. Chain mode requires the P4 capability (a created chat can call session tools) — confirmed for ZCode by the Wave S S0 probe (2026-12-07); route requires nothing beyond Wave S and is now the shipped, live-proven loop (Step 164: one packet relayed and answered in a scratch repository).

### 0.1 Audit reconciliation (v5 → v6, 2026-12-08)

An auditor report on FINAL v5 claimed design holes and factual inaccuracies. Every claim was re-verified against the live repo before adoption; all were confirmed (two nuances noted below). Folded in:

- **Facts:** packet fields are `from {role, actor_id, installation}` / `to {role}` (`scripts/handoff_channel.py:600-615`), not `from_role` (a display label); `validate_orchestration_block` lives in `scripts/verify_identity.py` (`ORCHESTRATION_FIELDS`, strict against unknown keys), not `_report_models.py`; root `AGENTS.md` is **Yellow** in `boundaries.md` — a North Star change needs owner sanction + Decision-RTL, not a Red-Zone gate; the Step 165 fix is **committed** (`134802f`), not working tree; this repo's opt-in is **not** blocked by beta.6 (the fix is committed repo skill text; beta.6 gates plugin-driven flows — beta.5 has zero matches for it); `sessions.json` **does not exist in code** (design-only, Wave S §3.7 Tier 2) — the real record is `launch.roles.<role>.session_id` in the latest manage report; `TestSessionToolsRedLine` (3 tests) joins the U3/U5 lane scope. Nuances: the beta.6 item stays in E1 but re-motivated (acceptance runs run through plugin skills) — **superseded by v7 (review tail 1): beta.6 dropped from E1 entirely; acceptance runs from the source tree pre-release, the plugin rerun post-release**; "3 red-line tests go red" is really 2-on-wording-change + 1-on-mirror-desync (review-confirmed in v7; v8 attribution — dev-lead review relayed by the owner).
- **Design:** chain stalls are no longer invisible — sender-side `WaitSessions` on the sender's OWN send (§3.3 step 3); `needs_attention` bypasses the ladder (reported at once — the shipped loop's rule; a permission request queues behind a prompt, ground cannot help) and takes the direct path to the human; §3.5 states the protocol delta to the shipped loop instead of claiming "no protocol change"; the mode line rides the prompt template for BOTH modes and reads the mode from registry/first packet (launches send `system_prompt.md` verbatim — session-launch step 1 — and manage does not regenerate, so U8 could never reach a chat otherwise); role-chat tool capability is verified at LAUNCH (ping-pong recorded in the manage report), not at init where no chats exist; the chain red line enumerates all four role-allowed tools (`SendToSession`, `OpenSession`, `WaitSessions`, `ReadSession`); trust rules T1–T3 added (inbox cross-check, dispatcher-only mode override, chain preconditions); acceptance adds the two-mode cost measurement with a defer-chain gate.
- **Escalated outside this plan:** all 8 stored `.agents/team/*/system_prompt.md` lack rule 5 (Session Tools Monopoly) — regeneration is a prerequisite of E2 (recorded in `weak_spots.md`; Wave S fix work, dev-lead/Steward; the durable mechanism — the prompt re-sync + a template → stored drift-lock contract — is named in v7–v9, §0.2–§0.4/§4 item 10); the Wave S plan §11 carried the same "opt-in refused until release" misstatement — corrected by the owner in that plan's working tree the same evening (uncommitted, verified 2026-12-08).

### 0.2 Owner reconciliation (v6 → v7, 2026-12-08)

A **dev-lead review of FINAL v6, relayed by the owner**: the 8 factual and 7 design corrections confirmed folded in correctly; six tails and a stale base remained. All verified against the live repo and folded in. **Attribution (owner note, v8):** the six tails and the count clarifications are technical facts measured in code, relayed by the owner — not owner decisions; they are labeled "review tails" throughout, and "owner" appears only where the owner stated or decided something themselves.

- **Tail 1 — acceptance via plugin infeasible pre-release:** no release before Wave U knows `chain` (the texts exist only in the source tree). §6 acceptance now runs **from the source tree pre-release**, the plugin rerun after the Wave U release; **beta.6 dropped from E1 entirely** (the §0.1 "re-motivated" nuance is superseded).
- **Tail 2 — §3.4 self-contradiction:** the v6 bypass paragraph coexisted with ladder step 1 still counting `needs_attention` as "unhealthy" — removed from step 1.
- **Tail 3 — §5 stale risk:** "stall detection is user-driven in v1" contradicted §3.3 step 3 — replaced: own sends are covered by the sender-side wait; foreign-role liveness and stage-boundary audit stay user-driven (U6).
- **Tail 4 — E4 stale label:** "Red Zone `AGENTS.md`" → **Yellow** (`boundaries.md:23`), owner sanction + Decision-RTL — consistent with §0.1/§2.1.
- **Tail 5 — base refreshed:** dev pushed (`8ee0d16` = `origin/dev`), tag `v1.0.0-beta.6` placed (`5bbb778`); Step 167 **open in that commit** (the steward's closeout recorded only his telemetry), closed by the owner via `record_step --close 167` — uncommitted (v8 correction); **E1's only remaining open item: the Guardian-acceptance record for Step 165** (owner's word).
- **Tail 6 — mode-line/stored-prompt root cause:** "the mode line rides the template, not the stored prompts" (v6) was misleading — a chat sees only its own stored file, so a U5 template edit reaches no chat until a re-sync, and after U5 the sync must run again. The review named the untouched root cause: **no manage step and no test bind the template to the stored prompts.** Closed (v8 refinement, §0.3): the prompt re-sync mechanism — placement is a U3 design decision, candidate a `scripts/sync_templates.py` extension (drift check + insertion of missing rules with `{{ROLE_ID}}`/`{{ACTOR_ID}}` substitution; NOT `references/session-launch.md`, read by three callers that need no re-sync) — plus the template → stored drift-lock contract written RED→GREEN with the sync; U5 only keeps it green after template edits (**v9 order fix, §0.4:** the contract is born with the **pre-E2 one-shot fix** by dev-lead — RED → sync → GREEN — not with U3, which depends on E2 and would find the contract already green; the one-shot fix IS E2's prerequisite, not an optional predecessor).
- **Count clarifications (review, relayed by the owner):** "3 red-line tests go red" = 2 on the wording change (template substring, competency phrase) + `test_system_prompt_copies_are_identical` only on mirror desync; stored prompts = **8 files** (4 roles × root + zc copies) — the plan text already carried 8, review-confirmed.

### 0.3 v8 corrections and owner notes (2026-12-08)

The owner accepted v7 as the implementation basis («план можно брать за основу для имплементации») and added two factual corrections and three notes. Each verified against the live repo before folding in:

- **Correction 1 — Step 167 attribution (fixed at five sites):** commit `8ee0d16` ("Step 167 steward closeout") left the ledger row **open** (`- [>]`, verified via `git show 8ee0d16:.agents/project_knowledge/tasks.md`) and recorded only the Steward's telemetry; the close was performed by the **owner** via `record_step --close 167` and is **uncommitted** in the working tree. v7's "closed by the steward's closeout" was wrong twice — who closed it, and what the commit carries.
- **Correction 2 — §4 item 10 test description:** `test_system_prompt_copies_are_identical` (`tests/test_wave_s_contracts.py:393-394`) asserts `SYSTEM_PROMPTS[0] == SYSTEM_PROMPTS[1]`, where `SYSTEM_PROMPTS` = (`skills/manage-meta-project/resources/system_prompt.md`, `templates/team/system_prompt.md`) — the canonical template against its resources mirror. It never sees the stored role prompts; v7's "locks root ↔ zc copies only" described a different pairing. §3.7 was correct; §4 item 10 now matches.
- **Note 1 — attribution:** the six tails and the count clarifications are technical facts measured in code, relayed by the owner from a dev-lead review — not owner decisions. Inline labels "owner tail N" → "review tail N" throughout; §0.2 carries the attribution note. "Owner" remains only where the owner stated or decided something (E1's remaining item, U1–U9, this section's notes).
- **Note 2 — re-sync placement:** v7 parked the re-sync step in `references/session-launch.md` (U3). That launch procedure is read by three callers, none of which needs a prompt re-sync — placement is a U3 design decision. Candidate named by the owner: a `scripts/sync_templates.py` extension (the script already byte-copies canonical templates into per-skill resources and mirrors skills into `.agents/skills/`): drift check + insertion of missing rules with `{{ROLE_ID}}`/`{{ACTOR_ID}}` substitution.
- **Note 3 — drift-lock timing:** the template → stored drift-lock contract is written **RED→GREEN together with the sync** (lane U3), not deferred to U5 — between a one-shot sync and U5 there was no detector. U5's job shrinks to keeping it green after the template edit. **Superseded by v9 (§0.4):** "together with the sync" means the **pre-E2 one-shot fix** (dev-lead), not U3 — U3 depends on E2, whose prerequisite is synced prompts, so a contract born at U3 would be born green.

### 0.4 v9 order fix (owner, 2026-12-08)

The owner caught a work-order contradiction in v8: U3 depends on E2 (§6 lane table), E2's prerequisite is synced stored prompts, and the plan described the same regeneration two ways — §3.7 "via the re-sync mechanism, not a hand-edit" vs. E2 "until then it is an explicit Wave S one-shot fix" — while pinning the contract to U3, where it could only be born green.

**The correct order (owner):** the Wave S one-shot fix — drift-lock contract RED, sync of the 8 stored prompts, GREEN — is done by **dev-lead before E2**; U3 builds the durable re-sync mechanism (placement = its design decision); U5 keeps the contract green after template edits. No blind zone between the one-shot sync and U3, and the contract is never born green.

Folded in: §3.7 (both bullets), §4 item 10, E2, lanes U3/U5, §8 standing prerequisites, `weak_spots.md`; §0.2 Tail 6 and §0.3 Note 3 carry the supersession markers.

---

## 1. Concept

### 1.1 Shared skeleton (both modes)

```
user ──request──▶ dispatcher: clarifies nuances, builds the implementation plan,
                   proposes the chain (which roles, in which order)
       ◀──plan + chain──  user edits / confirms
dispatcher ──first prompt/packet──▶ chain[0]
                   … intra-chain routing differs (route vs chain) …
chain[last] ──final report──▶ dispatcher: cross-checks against the confirmed plan
       ├─ result ──▶ user
       └─ rework ──▶ the corresponding chain agent (new packet), loop back
```

Invariants (both modes):

- **Dispatcher owns all user-facing I/O.** Roles never talk to the user directly in automatic mode.
- **Authority is textual**, from `delegation_level` (unchanged from Wave S / relay-handoff).
- **Red-Zone confirmations, pushes, releases stay human-gated** (Wave S §2.6).
- **One task in flight per working tree** (Wave S R3): the dispatcher does not start a second task until the first egresses.
- **Packets are the audit trail** in both modes (inbox/delivered store; `list`/`read` audit on demand).
- **Circuit Breaker North Star applies to loops**: bounded fix iterations, then escalation (§3.2, owner decision U3: 3).

### 1.2 Mode difference

| | route (star) | chain |
| :-- | :-- | :-- |
| Intra-chain routing | every hop dispatcher-mediated | peers send packets directly |
| Dispatcher cost per hop | 2× (send + read/verify) | 0 (edges only) |
| Cost profile shown at init | **slow, token-heavy** (owner wording, U1) | **fast, less controllable, cheaper** (owner wording, U1) |
| Loop state lives in | dispatcher context | packets (`attempt` counter) + chain rules |
| Role chats need session tools | **no** | **yes** (P4 — confirmed on ZCode, S0 probe) |
| Observability | maximal (dispatcher sees every verdict) | via packet store audit (full trail, not live) |
| Failure shape | dispatcher stall = whole task stalls | mid-chain stall → recovery ladder §3.4 |
| Wave S relation | = the existing dispatcher loop | new; amends Wave S §2.4 and Tier 2 guard |

### 1.3 Why chain mode is faithful to the framework

AGENTS.md systemic rule 4: «work moves between roles by the structured Handoff Packet only». Wave S route mode satisfies it (the dispatcher carries packets), but chain mode is the closest realization: role-to-role movement stays packet-only, just without the middleman. The packet format, store, authority derivation and `delivered`/`ack` verbs are reused unchanged; Wave U adds only addressing (routing table) and loop accounting.

---

## 2. Evidence base

### 2.1 Verified facts

- **Wave S S0 probe (Step 148, plan §1.3):** P1 closed (created chats run tools and edit Green-zone files without prompts; Red stays hook-gated); P2 confirmed (passport, banner, plugin skills present in a created chat); P4 confirmed (a created chat can load session tools itself); P6 confirmed (idle resume + busy queue); P8 answered (only `messages` carries text; `summary` carries none — verdict extraction reads `messages`); P7 measured (~25 s / 7-step probe); P5 partly open. **DIAG-2 since half-closed** (Wave S plan §3.7, 2026-12-07): the `PostToolUseFailure` payload was verified against the `CreateSession` id, and `ZCODE_SESSION_ID`/`CLAUDE_SESSION_ID` equal it in a launched chat; still unobserved: the `PreToolUse` payload and the hook-process environment — an **owner action** (a configuration hook in a registered scratch project; an agent cannot create one). Hypothesis revision 2. **Closed 2026-12-12** — the owner ran the observation live (21:14–21:16, ZCode Desktop 4.2.0 build `f472766a`, scratch project `meta-project-live-probe`, E3 option A): the PreToolUse payload carries the session id (`session_id` and `sessionId`, both top-level), the hook-process environment holds `ZCODE_SESSION_ID` / `CLAUDE_SESSION_ID` / `CLAUDE_CODE_SESSION_ID`, and all four sources carry one id; the evidence is anchored by SHA-256 `c9adda701290e2a6…` (full hashes in the note; hash verified by the dispatcher before routing, Step 218; the repository recording routes there too).
- **Live end-to-end run (Step 164, 2026-12-08):** scratch repository `meta-project-live-probe` (ZCode project «123», installation `zc-live-probe`): init by plugin 1.0.0-beta.5, quad materialized, dispatcher + dev-lead chats activated on attempt 1 (`ACTIVATED | actor | identity=0 errors`); packet `h-1924cc049b8b` relayed into the role chat and answered. Host rules observed: a send to a chat created by another chat is refused `proto.sessionNotFound` **until `OpenSession`**; `ReadSession` in the summary view fails while `messages` works (P8 re-confirmed); `ListModels` lists plan rows `CreateSession` refuses (recorded, never substituted).
- **A launched chat can read its own session id from the environment** (probe, §1.3 closing note) — a role chat can self-identify against the **launch record** (latest manage report, `launch.roles.<role>.session_id`) without trusting titles (probe also showed titles derive from the first prompt line → `RenameSession` stays findability-only, never identity). **`sessions.json` does not exist in code** (zero references in `scripts/`, skills, tests — audit correction v6): the name is Wave S §3.7 Tier 2 design, unbuilt; every "record" reference in this plan means the launch record until Tier 2 lands.
- **Canonical chains already exist:** Dev ➔ Guardian ➔ Steward (standard repos), Dev ➔ Inspector/Guardian (Tier 0 Micro-Mini Duo) — dev-lead passport rule 2. The dispatcher's chain proposal defaults to these and may deviate with user confirmation (owner decision U5).
- **Packet schema today (verified in code, `scripts/handoff_channel.py:600-615`):** `schema_version`, `kind`, `packet_id`, `in_reply_to`, `from {role, actor_id, installation}`, `to {role}`, `skill`, `authority`, `plan_ref`, `subject`, body/facts; store verbs `send`/`list`/`read`/`ack`/`delivered`/`serve`/`doctor` (S4 landed `delivered` and `references/dispatcher-loop.md`, 75 lines). No `roster`/`attempt` fields yet. (`from_role` is the display label in `list` output, not a JSON field — audit correction v6.)
- **Registry orchestration block (audit correction v6):** `native_orchestrator`, `dispatcher_binding`, change kind `set_orchestration` (Wave J). The registry-side validator `validate_orchestration_block` lives in **`scripts/verify_identity.py`** (`ORCHESTRATION_FIELDS`, strict against unknown keys — a new `interaction_mode` key must extend that tuple and the validator, or the block fails closed); the report-side validators are in `scripts/_report_models.py` (S1); `VALID_DISPATCHER_BINDINGS` is single-sourced in `_common.py`. `doctor` states binding, provider and recorded chats — read from the latest manage report. zc-main today: binding `standalone` (source: default), no native provider, no recorded chats. Schema stays 1.1 (additive).
- **Relay gate and boundaries (D10/D11): applied.** `scenario.handoff_relay: enabled` (zc-main, 2026-12-07); `.agents/handoffs/**` mapped Green and ignored (`5fa531e`, `aa81b0d`, pushed in `dbbfed7`). The remaining prerequisite for packet traffic in BOTH modes is the **zc-main opt-in** (`set_orchestration` → `orchestrator-hosted`, one-time model agreement, quad launch). **This repo's opt-in is not blocked by beta.6** (audit correction v6): the Step 165 fix is procedural text in the committed repo manage skill (`134802f`, Phase 6 re-run order — verified at line 195; the plugin cache beta.5 has zero matches for it), and this repo's agents follow the repo copy. **beta.6 is tagged** (`v1.0.0-beta.6`, `5bbb778`) **but gates no Wave U lane (review tail 1, v7):** acceptance runs from the source tree pre-release — no release before Wave U knows `chain` — and the plugin rerun happens after the Wave U release. Step 167 is **open in the pushed commit** (`8ee0d16` — the steward's closeout recorded only his telemetry; v8 correction) and was closed by the owner via `record_step --close 167`, uncommitted; E1's remaining open item: the Guardian-acceptance record for Step 165 (asserted by the owner in the commit instruction, not on the ledger).
- **Budgets (measured 2026-12-08):** manage skill 233/240 lines (7 spare — the mode line must be one line); init skill 155 lines; battery 940 tests / 236 classes (working tree after Step 165; 843/216 before the wave).
- **ADR numbering:** #26 (Native Session Orchestration) shipped in the roadmap (EN §1); #27 is free for Wave U. The `required_adrs` lock lives in `tests/test_docs_invariants.py` — lane U7 bumps it.

### 2.2 Hypotheses closed only by live runs (Wave U acceptance, §6)

| # | Hypothesis | Decides |
| :-- | :-- | :-- |
| Q1 | Two launched role chats can exchange one real packet each way (roster addressing works end-to-end). | The chain protocol |
| Q2 | A checker verdict packet routed directly worker←checker carries enough context for a fix round without the dispatcher. | Chain fix loop |
| Q3 | The egress cross-check (final report vs confirmed plan) catches a materially wrong result on a seeded defect. | Egress protocol value |
| Q4 | Mode-aware Tier 2 guard allows peer sends and denies everything else (unrecorded session, Create/Fork/Interrupt/Cron). | Guard lane (conditional on DIAG-2) |
| Q5 | The recovery ladder (§3.4) recovers a deliberately stalled probe chat (ping → forced ground → variant C handoff). | Recovery protocol |

Partial evidence exists for Q1's dispatcher→role direction (Step 164 relayed one packet end-to-end); the role→role leg is what the acceptance run must prove.

---

## 3. Design

### 3.1 Mode persistence

| Fact | Field | Notes |
| :-- | :-- | :-- |
| Interaction mode | `installations.<id>.orchestration.interaction_mode` = `route` \| `chain` | Optional; **absent = route** (Wave S behaviour, backward compatible). Written through the existing `set_orchestration` path; validator extended; schema stays 1.1 |
| Init recommendation | `recommendations_for_manage.interaction_mode` | New optional init-report key; old reports stay valid |
| Launch echo | manage report `launch.interaction_mode` | What was actually launched |
| Chain (task-scoped) | first packet's `roster` field | **Never** in the registry or reports — a chain belongs to one task |

Model defaults stay where Wave S put them (manage report `launch.models`); the mode is a sibling key, same rationale (host-specific, not shared truth).

### 3.2 Packet additions (additive, old packets stay valid)

- `roster`: ordered routing table for the task — `[{role, session_id}]` (plus `plan_ref` cross-link). Peers resolve each other from it; fallback: the latest manage report's launch record (`launch.roles.<role>.session_id`) — the real record; `sessions.json` is unbuilt Tier 2 design (Wave S §3.7) and this plan does not rely on it. Session ids go stale on relaunch → a stale id means stop-and-escalate, never guess. (Renamed from `chain` by the naming note — the mode is `chain`, the routing table is the `roster`.)
- `attempt`: positive integer, fix-loop accounting inside the chain. Budget (owner decision U3): **3 fix rounds per verdict**; on exceed the sender stops and escalates to the dispatcher (packet `kind: escalation`), the dispatcher consults the user. Route mode: the dispatcher enforces the same budget from outside (it sees every verdict anyway) — the break behaves identically in both modes: the budget is a property of the task, not of the routing mode.
- `mode` (optional, first packet only): task-scoped override — set by the dispatcher at intake when the owner confirms a hybrid suggestion (§3.6); absent = installation default. The guard (§3.7) reads the mode of a task from the `mode:` line of its Assignment first (owner decision of 2026-12-10, task T1) and from this field only for a task without an open Assignment, falling back to the registry. **Trust (T2):** the override is admitted only from the recorded dispatcher for this installation (`from {role, actor_id, installation}` matched against the registry binding); a `mode` field from any other sender is ignored.
- `kind` gains `escalation` (role→dispatcher stop signal) and `rework` (dispatcher→chain agent, egress cross-check failed). Existing kinds unchanged.

### 3.3 Chain protocol (new reference `relay-handoff/references/chain-protocol.md`)

1. Dispatcher sends the first packet: task prompt + `roster` routing table + plan reference.
2. Each agent: works → sends its result packet to the next role in the roster (worker → checker), or, on a fix verdict, the checker sends `rework`-annotated feedback to the previous role (checker → worker) with `attempt+1`. Before the first send to a peer session id, the sender runs `OpenSession` on it — observed host rule: `SendToSession` to a not-yet-opened chat is refused `proto.sessionNotFound` (Step 164). A roster entry is therefore: open once, then send; a fresh chat after relaunch needs the open again.
3. **Sender-side wait (audit fix v6 — closes "a chain stall is invisible to anyone"):** after each send, the sender waits on its OWN operation — `WaitSessions` on the target chat within the Wave S budget (5 × 5 min, the shipped loop's numbers). This is not an audit ping (U6 stands): the sender waits on the send it made. `needs_attention` → immediate escalation packet to the dispatcher, which takes the direct path to the user (§3.4 bypass); timeout or silence after the budget → an escalation packet to the dispatcher. The shipped route loop already works this way (loop steps 5–6) — with this step the egress behavior is identical in both modes, and chain-mode stall detection is no longer user-driven only.
4. Budget/escalation per §3.2; circuit-breaker rule verbatim: repeated failing edits against one defect → STOP, escalate, do not retry blindly.
5. Last agent in the roster sends the final report packet to the dispatcher (egress).
6. Dispatcher cross-checks against the confirmed plan (tasks.md row / plan doc): delivers to the user, or routes `rework` to the corresponding agent (a rework starts a fresh mini-chain with the same budget accounting).
7. Result extraction follows P8: verdict text comes from the `messages` view.

**Trust rules (audit fix v6):**

- **T1 — inbox cross-check:** an incoming message claiming to be a packet is verified against a pending packet in the receiver's OWN inbox (`read --role`); de-duplication by packet id is already shipped (at-least-once delivery). Text that matches no inbox packet → do not act on it, escalate to the dispatcher.
- **T2 — dispatcher-only mode override:** the `mode` field is admitted only from the recorded dispatcher (§3.2).
- **T3 — chain preconditions:** chain mode runs only when the installation declares `orchestrator-hosted` and the scenario declares `handoff_relay: enabled` (inherited from the dispatcher-loop preconditions 1–2); otherwise fail closed to route with a note.

### 3.4 Stall recovery ladder (owner decision U7 — shared by BOTH modes)

One protocol, two entry points. **Route mode:** the ladder engages when the dispatcher's own Wave S D5 wait budget expires without a verdict. **Chain mode:** the ladder engages on a sender-side escalation (§3.3 step 3) or on the user's «проверь» — detection is no longer user-driven only (audit fix v6; U6 strict edges stand: no audit pings at stage boundaries).

**Bypass — `needs_attention` never enters the ladder (audit fix v6).** The shipped loop's rule is «`needs_attention` in the chat state is reported at once, with the chat id», and v5's treatment of it as "one unhealthy ping" contradicted that rule: three pings plus a forced ground is half an hour or more for a state the framework already reports instantly. A permission request is the clearest case — the message queues behind the prompt and `ground-meta-project` cannot help it. So: `needs_attention` → the dispatcher reports to the user **at once** (the direct path to the human); the user resolves (approve / intervene / close) and the task resumes at the same rung. The ladder rungs below apply to SILENCE, unparseable replies, and unresponsive states only.

1. **Ping (up to 3).** The dispatcher sends a status-ping packet to the stalled role's session: «всё ли в порядке? report state». A healthy response is a parseable state line (stage, status, blocker if any) within a bounded wait (reuses the Wave S `WaitSessions` mechanism; per-ping budget set at implementation, default 2 × 5 min). Silence or an unparseable reply = unhealthy — `needs_attention` never reaches this rung (the bypass above; v6 left it listed here in contradiction — review tail 2, v7).
2. **Forced ground (after 3 unhealthy pings).** The dispatcher sends a ground-instruction packet: the role must run `ground-meta-project` (context recovery and drift diagnosis — the skill's canonical use: restores goal/state/identity/authority, no automatic rollback) and report the recovered state. The framework already owns this skill; the ladder reuses it instead of inventing a new recovery mechanism.
3. **Variant C (if ground does not help).** The dispatcher stops automating and reports the full audit to the user: store trail (`list`/`read`), liveness (`ReadSession`), ping and ground responses. The human decides: relaunch (relaunch-team skill), interrupt (human-gated, never automatic), or stop the task.

Rules: the ladder is dispatcher-initiated only (roles never self-trigger it); every rung is a packet to a recorded session id (allowed by the chain-mode guard §3.7); a stale session id at any rung = stop-and-escalate (variant C), never re-point silently; relaunch refreshes ids for NEW tasks only. Note: recovery pings (§3.4) are NOT stage-boundary audit pings — U6 keeps those off; §3.4 fires only on a detected stall.

### 3.5 Route loop (formalization + explicit protocol delta)

Wave S §2.4 + the shipped `dispatcher-loop.md` (75 lines) already specify it; Wave U renames it the **route** mode in prose, adds the loop budget (dispatcher-side enforcement, same 3-attempt default), the egress cross-check (shared, §3.3 step 6), the sender-side escalation wiring and the mode-qualified Rules section. **Protocol delta against the shipped loop (audit fix v6 — v5's "no protocol change" was wrong):** the shipped "Stopped early" rule — one `SendToSession «продолжай»` per packet after an idle stop, then report to the user, a second stop reported as `needs_attention` — is extended: unresponsive states now receive the §3.4 ladder (ping ×3 → forced ground → variant C), while `needs_attention` keeps the shipped at-once report path (bypass). Lane U4 lands the loop-text changes.

### 3.6 Init question (automatic branch only)

After the manual/automatic choice (Wave S §2.2), if automatic:

- Show both topologies and ask once: **route** (recommended default, U1) or **chain**.
- **Mandatory cost disclosure (owner decision U1, wording):** the question text must state that route is **slow and token-heavy** (every verdict passes through the dispatcher) and chain is **fast, less controllable, and cheaper** (dispatcher only at the edges). No neutral presentation — the trade-off is the decision criterion.
- The chain option is offered on the capability observed at init (init Phase 1 probes the OPERATOR's own session for host tools — recorded as `environment.capabilities.native_sessions`), but **role-chat tool capability cannot be evidenced at init: no role chats exist yet** (audit fix v6). The live check moves to **launch**: a dispatcher↔role ping-pong (the activation verdict extended with a session-tools self-check, or one probe-packet round trip) recorded in the manage report; a failed check falls back to **route with an explicit message** (chain unavailable on this installation until the capability is evidenced). (Declaration-based, Wave J rule: never inferred from the harness name.)
- The answer goes to `recommendations_for_manage.interaction_mode`; manage records it via `set_orchestration`.
- Manual mode: no question, unchanged (Wave S invariant).
- **Intake-time suggestion (hybrid, owner decision U4):** the installation default stays authoritative, but at intake the dispatcher compares the task shape against it and — only when the mismatch is obvious — proposes a task-scoped switch: a single-role task under `chain`, or a 3+ role chain under `route`. On owner confirmation the first packet carries `mode: <suggested>` (§3.2) for THIS task only; the installation default is unchanged. No suggestion = no extra question (the per-task friction a per-task mode would add).
- Repeat Run Invariant: existing repositories are not re-interviewed; they switch through manage (U8).

### 3.7 Guards (amends Wave S §3.7)

- **Tier 1 (text red lines, both modes, always):**
  - route: role system prompts keep the Wave S line — session tools belong to the dispatcher (and manage/relaunch during deployment); a role never calls them.
  - chain: the line becomes — a role chat may call exactly four session tools: `SendToSession` and `OpenSession` (**only to session ids present in the active roster**, packet-driven; OpenSession before the first send per §3.3 step 2), `WaitSessions` (**on its own sends only**, §3.3 step 3), `ReadSession` (read-only, verdict extraction per P8). `CreateSession`/`ForkSession`/`InterruptSession`/`Cron*` remain denied for role chats in every mode; a role never sends to the user or to unrecorded sessions; `needs_attention` escalates to the dispatcher at once (§3.4 bypass); the recovery ladder (§3.4) is dispatcher-initiated only. (v5 allowed `SendToSession` alone while the protocol requires `OpenSession` and the sender-side wait requires `WaitSessions`/`ReadSession` — audit fix v6.)
- **Mode line: the template carries it; only a re-sync reaches the stored prompts (review tail 6, v7 — v6's "rides the template, not the stored prompts" was misleading):** a launched chat sees ONLY its own stored `system_prompt.md` (session-launch step 1, verbatim), so a U5 template edit reaches no existing chat until the stored prompts are re-synced — and after U5's template change the sync must run AGAIN (the review's point). ONE template line for BOTH modes tells the role to read the active mode from the registry / the first packet's `mode` field (per-mode regeneration could never reach an existing chat — U8); the stored prompts carry no mode. **Root cause (review: untouched in v6): no manage step and no test bind the template to the stored prompts** — closed in three ordered parts (owner, v9, §0.4): (1) the **pre-E2 one-shot fix** by dev-lead — the template → stored drift-lock contract written RED, the 8 stored prompts synced, GREEN; (2) the durable **re-sync mechanism** in U3 (placement = its design decision; candidate: a `scripts/sync_templates.py` extension — drift check + insertion of missing rules with `{{ROLE_ID}}`/`{{ACTOR_ID}}` substitution; NOT `references/session-launch.md`, read by three callers — owner note v8); (3) U5 keeps the contract green after template edits.
- **Locked tests in scope (audit fix v6; test mapping review-confirmed, v8 attribution):** `TestSessionToolsRedLine` (`tests/test_wave_s_contracts.py`, 3 tests: the template red-line substring and the competency-catalog phrase «creates or writes to role chats» go red on the §3.9 wording change and the rule-5 chain amendment; `test_system_prompt_copies_are_identical` goes red only on mirror desync) — updated in the same lanes (U3 for the competency phrase + the re-sync mechanism; U5 for the template text + mirror sync, keeping the drift lock green). The drift-lock contract itself is written RED→GREEN **before E2**, with the one-shot sync (owner, v9 — §0.4): that fix lands the rule-5 line into the 8 stored files; from the moment the U3 mechanism exists, every later sync rides the mechanism, not a hand-edit.
- **Tier 2 (hook, mode-aware; landed on the development tree 2026-12-13, tasks T7 and T7b, behind the DIAG-2 `PreToolUse` observation of 2026-12-12, §2.1 — a session gets it through an installed plugin after a release):** `hooks/dispatch.py` pre-tool-use deny reads the ACTIVE mode in the order the owner decided on 2026-12-13 (task T7b, Step 227): the `mode:` line of the newest open Assignment of the ledger first — the single source of the mode of a task since the ledger stage 2 decision (§10, task T1; `weak_spots.md`, the Wave U lane U4 entry), which supersedes the first packet — then, with no open Assignment, the first packet's `mode` field for the current chain (hybrid override, §3.2), then the registry `interaction_mode`: in chain mode, `SendToSession` is denied unless the target session id is a recorded peer in the current roster; in route mode, the Wave S deny-all for role chats stands. Mid-flight mode switch (U8): the guard reads the Assignment line, which stands for the whole task whatever the installation's mode becomes, so a running chain finishes under the mode it started with; a change of the line by the dispatcher (`--assignment-mode`, Step 205) reaches the guard at its next call. Tests for payload with/without session identity, recorded peer vs unknown session vs user chat, both modes. Second rule of the same guard (T7b): a write tool called on the ledger from a governed role chat is denied — the ledger is written by `scripts/record_step.py` alone and its `mode:` line is the dispatcher's. Context: plugin 1.0.0-beta.5 answers `ask`/`allow` per zone for the Edit/Write matcher (D11 measurement, 2026-12-08) — the session-tool matchers still need the observation; the Bash matcher remains unverified.
- **`doctor`:** gains a mode line and a registry-vs-launch-record cross-check (registry `interaction_mode`/binding vs the latest manage report's `launch.roles`; drift → report, never auto-fix).

### 3.8 Skills & docs surface

- `init-meta-project`: phase 2 dimension — the topology question with the U1 cost disclosure; `references/scenarios.md` note.
- `manage-meta-project`: Phase 4 records the mode + Phase 6 echoes `launch.interaction_mode` — at most two lines in SKILL.md (audit fix v6: the skill is at 233/240, headroom 7, and U3 also asks for the U8 switch guidance; the switch mechanics and the mode-line template text go to `references/session-launch.md`, which carries no line budget — the prompt re-sync mechanism does NOT go there (three callers read that procedure, none needs a re-sync — owner note v8); its placement is a U3 design decision (§4 item 10)); **competency matrix** (`references/competencies.md`) dispatcher row updated per owner instruction U9 — see §3.9.
- **Dispatcher passport:** competencies line reflecting the new routing/recovery duties (lane U7).
- `relay-handoff`: provider table unchanged; new `references/chain-protocol.md`; `dispatcher-loop.md` gains the route label + budget + egress cross-reference + the §3.4 ladder entry point + the mode-qualified Rules section + the sender-side wait + the trust rules T1–T3 (§4 item 1).
- `scripts/handoff_channel.py`: `roster`/`attempt`/new kinds (additive validation); `delivered` verb (Wave S S4) reused; no new verbs.
- `relaunch-team` (Wave S S6): unchanged behaviour; refreshes ids for NEW chains only.
- `ground-meta-project`: one line — ground is the recovery rung §3.4 step 2 (dispatcher-forced) and the post-stall grounding before acting.
- `decommission-meta-project`: one line — archive the role's launched chat (unchanged).
- AGENTS.md §6/§7: one line each (root + template); README EN/RU parity if the dispatcher flow is described; ADR #27 (EN roadmap) with the Decision-RTL below; `architecture.md`; `weak_spots.md` one new OPEN (chain loop-spin, stall detection limited to own sends — foreign liveness stays user-driven, DIAG-2 dependency); `observations.md` per lane.
- Manifest: resource component +1 (`chain-protocol.md`; `dispatcher-loop.md` already counted since S4 — no double count) — inventory locks bumped in the same commits (Step 146/160 discipline); skill count stays 12; ADR #27 rides the `required_adrs` lock in `tests/test_docs_invariants.py`.

### 3.9 Competency matrix update (owner instruction U9, 2026-12-07)

Wave U substantially expands what the dispatcher does; the `agent-intake-dispatcher` row of `skills/manage-meta-project/references/competencies.md` (Open Competency Catalog) must be amended IN THE SAME WAVE (lane U3), with the passport competencies line following (lane U7). Concretely, the row gains:

- **New competencies (Deploy-when column):** route-loop operation (hop mediation, `WaitSessions`/`ReadSession` cycles, wait budgets, dispatcher-side loop-budget enforcement); chain composition (proposal + user confirmation flow); egress cross-check against the confirmed plan + rework routing; the recovery ladder (ping ×3 → forced ground → variant C audit); hybrid intake suggestions (U4); active-mode reading (roster `mode` field with registry fallback); escalation consolidation.
- **Stack skills:** `+relay-handoff` (packet transport becomes core); optionally `+ground-meta-project` (the ladder orchestrates it — the stalled role runs it, the dispatcher initiates and audits).
- **Red-zone defaults (additions):** never approving another session's permission requests; interrupt/relaunch only on human decision (variant C); never re-pointing a stale session id silently (stop-and-escalate).
- **Session-tools exclusivity wording (chain-mode amendment):** the current row says the dispatcher is «the only role that creates or writes to role chats (session tools)». Under chain mode this becomes: the only role that CREATES role chats and the only role writing to ARBITRARY role chats; roles may `SendToSession` **only to recorded roster peers** (Tier 1 red line + Tier 2 guard, §3.7). The exclusivity does not dissolve — it narrows to creation and arbitrary targets.
- Matrix format constraints: the catalog is OPEN (no closed enum), the row must stay within the existing 4-column table shape, and `test_integrity.py` / manage-skill contracts keep passing (the file is a manifest resource — content edit, no inventory-count change).

---

## 4. Integration points with the shipped Wave S (reconciled 2026-12-08)

1. `relay-handoff/references/dispatcher-loop.md` (shipped, S4, 75 lines) gains the **route** label, the loop budget, the egress cross-reference, the §3.4 ladder entry (lane U4), the mode-qualified Rules section (the shipped «packets are role ← dispatcher only, never sent role to role» becomes mode-qualified: route = never role-to-role; chain = roster peers only), the sender-side wait escalation (§3.3 step 3), the trust rules T1–T3 and the stopped-early protocol delta (§3.5) — edit, not creation. Its preconditions (binding, relay, recorded chats, doctor) stay.
2. The Wave S Tier 2 guard (S5, "next" behind the `PreToolUse` observation) becomes **mode-aware** (§3.7) — extended, not rewritten; its entry condition is now concrete: the owner-side configuration hook in a registered scratch project (DIAG-2 revision 2, §2.1).
3. The launch record (`launch.roles.<role>.session_id` in the manage report — the scratch run produced `manage-20261208T072843Z-bc2a8a05`) is the **source** of the roster routing table; recorded ids are host-local — verify liveness before use (dispatcher-loop precondition 3).
4. **D10 applied** (`handoff_relay: enabled` on zc-main); **D11 applied and pushed** (`.agents/handoffs/**` Green + ignored). The remaining prerequisite for BOTH modes is the **zc-main opt-in** (`set_orchestration` → `orchestrator-hosted`, model agreement, quad launch): the scratch pattern is proven (Step 164). This repo's opt-in is NOT blocked by beta.6 (audit fix v6) — the Step 165 fix is committed repo skill text (`134802f`). **beta.6 is tagged (`v1.0.0-beta.6`) but gates no Wave U lane (review tail 1, v7):** acceptance runs from the source tree pre-release; the plugin rerun happens after the release.
5. **DIAG-2 half closed** (§2.1) → Tier 2 stays conditional; Tier 1 + packet discipline carry the mode where hooks are absent (this repo has no hook installed; the plugin beta.5 gate is verified per-zone for Edit/Write).
6. Wave S P8 (messages-only extraction) is inherited by the chain protocol (§3.3 step 7) and the ladder (§3.4); re-confirmed live (summary view fails, `messages` works).
7. Wave S D5 wait budgets: the route-mode entry point of the ladder (§3.4) engages after D5 expires; the ladder reuses the `WaitSessions` mechanism.
8. **New host rule (Step 164):** `SendToSession` to a chat created by another chat is refused `proto.sessionNotFound` until `OpenSession` — the chain protocol opens peer sessions before the first send (§3.3 step 2).
9. **New open item (not a Wave U blocker):** the bootstrap actor-id proposal (A/B/C, recorded in `weak_spots.md`) — in the scratch run the operator chat and a launched chat shared one actor id. Roster addressing keys on recorded session ids, not actor ids; Wave U inherits the owner's choice unchanged.
10. **Stored-prompt gap (audit side-finding, verified 2026-12-08):** all 8 stored `.agents/team/*/system_prompt.md` (4 roles × root+zc copies) predate Wave S rule 5 (Session Tools Monopoly) — grep count 0/8, while the template resource (`skills/manage-meta-project/resources/system_prompt.md:33`) carries it. Launches send the stored prompt verbatim (session-launch step 1) and manage does not regenerate — so launching zc-main today would hand role chats a prompt WITHOUT the red line; the scratch run worked only because its roles were materialized after Wave S. Regenerating the stored prompts is a prerequisite of E2 (Wave S fix work — Yellow zone `.agents/team/**`, battery required); recorded in `weak_spots.md`. **Root cause (review tail 6, v7): nothing keeps the stored prompts in sync with the template — no manage step, no test binds them** (`test_system_prompt_copies_are_identical` compares `templates/team/system_prompt.md` with its `skills/manage-meta-project/resources/` mirror — verified in the test body, it never sees the stored role prompts; v8 correction). **Order (owner, v9 — §0.4): the one-shot fix comes FIRST, before E2, by dev-lead** — the drift-lock contract (the template's shared rule block bound to all 8 stored files; granularity at implementation — role-specific sections may differ) is written RED, the prompts are synced, GREEN. U3 then builds the durable re-sync mechanism (placement = its design decision; candidate: a `scripts/sync_templates.py` extension — drift check + insertion of missing rules with `{{ROLE_ID}}`/`{{ACTOR_ID}}` substitution — owner note v8) on top of the existing contract; U5 keeps the contract green after template edits. No blind zone between the one-shot sync and U3 — and a contract born at U3 would be born green, because U3 depends on E2, whose prerequisite is synced prompts (that contradiction is what v9 fixes). Hand-edits are forbidden once the mechanism exists.

---

## 5. Decision-RTL (draft)

- `Goal:` give automatic mode two routing topologies — dispatcher-as-router (route) and dispatcher-at-the-edges (chain) — chosen once at init with an explicit cost disclosure, so teams can trade observability for chain autonomy without new frameworks.
- `Affected North Stars:` Default Closed Tooling (opt-in, capability-gated, absent = route = today's behaviour); Default Deny Boundaries (chain peer-sends bounded to recorded roster ids; Red Zone human-gated in both modes); No Context Bloat (one reference file for the chain protocol, manage skill stays ≤ 240); Circuit Breaker (loop budget + escalation in both modes; recovery ladder grounded in the existing `ground-meta-project` skill); Structural Canonicity (additive schemas, RED-first tests, inventory locks); Evidence-First (built on the S0 probe evidence; Q1–Q5 closed by acceptance runs, not assumptions).
- `Rationale:` reuse Wave S wholesale (sessions, launch, store, guards, provider) and add addressing + loop accounting only; intake/egress shared means one dispatcher protocol, two routing modes. The recovery ladder reuses `ground-meta-project` (the framework's own drift-recovery skill) instead of inventing a new mechanism. Alternatives: per-task mode from v1 rejected (intake friction on every task); hybrid chosen (U4) — suggestion only on an obvious mismatch; a third standing "mixed" mode rejected (combinatorial explosion for no evidenced need).
- `Risks & Trade-offs:` chain mode loses live observability (packet store is the trail, audit on demand); stall detection covers own sends in v1 (sender-side waits, §3.3 step 3 — v6's "user-driven in v1" contradicted it, review tail 3); foreign-role liveness and stage-boundary audit stay user-driven (U6); Tier 2 depends on DIAG-2; more init questions (one, automatic branch only, with mandatory cost disclosure); two modes to document and test.
- `Verification Result & Impact:` planned in §6; to be filled at integration.

---

## 6. Lanes and entry conditions

Sizes are agent time: S ≤ 2 h, M 2–4 h, L 4–6 h. Hard sequencing: **Wave S lanes land first** (owner decision — S1–S7 and S5 Tier 1 are shipped; Step 167 open in the pushed `8ee0d16` — the steward's closeout recorded only his telemetry; closed by the owner, uncommitted, v8 correction); Wave U lanes reuse their files.

**Entry conditions (reconciled 2026-12-08, from the Step 167 park):**

- **E1 — Wave S park resolved (owner, v7):** push done — dev @ `8ee0d16` = `origin/dev`; tag `v1.0.0-beta.6` placed (`5bbb778`); Step 167 closed by the owner (uncommitted; open in the pushed `8ee0d16` — the steward's closeout recorded only his telemetry, v8 correction). **Open in E1: the Guardian-acceptance record for Step 165 ONLY** (asserted by the owner in the commit instruction, not on the ledger). beta.6 is NOT an entry gate for any lane (review tail 1): acceptance runs from the source tree pre-release, the plugin rerun post-release — no release before Wave U knows `chain`.
- **E2 — zc-main opt-in:** `set_orchestration` → `orchestrator-hosted`, the one-time model agreement, the quad launch (pattern proven by the Step 164 scratch run). The mode key rides the same `set_orchestration` path (§3.1). **Prerequisite (audit side-finding, §4 item 10; order fixed by the owner, v9 — §0.4): the Wave S one-shot fix BEFORE opt-in** — dev-lead writes the template → stored drift-lock contract RED, syncs the 8 stored prompts (0/8 carry rule 5, Session Tools Monopoly; launching from the stored prompts hands role chats no red line), drives it GREEN. Yellow zone (`.agents/team/**`), battery required, dev-lead/Steward work. This replaces both earlier phrasings ("rides the U3 mechanism" / "an explicit Wave S one-shot fix" — the same fix described two ways): the contract is never born green, because U3 depends on E2. From the moment the U3 mechanism exists, every later sync rides it — a hand-edit is forbidden.
- **E3 — DIAG-2 `PreToolUse` observation (gates lane U5's Tier 2 half only):** the owner-side configuration hook in a registered scratch project. E1–E2 gate lanes U1–U4 and U6–U7; Tier 1 ships without E3.
- **E4 — TDD-First adoption resolved (owner decision Q8, «попробуем»):** confirmed by the owner on 2026-12-14 (Step 250), landed at Step 251 (`fa13821`) — the North Star edit + Decision-RTL at implementation start (**Yellow** `AGENTS.md`: a North Star change needs owner sanction + Decision-RTL, `boundaries.md:23`; v6 left the stale "Red Zone" label — review tail 4). The docs tail (ADR #28 with its heading lock, the philosophy note, the ADR canon range in `weak_spots.md`) rides lane C3 of `docs/superpowers/plans/2026-12-14-post-wave-hygiene-and-release.md`. RED-first was the house invariant meanwhile; it cost nothing extra here.

| Lane | Scope | Size | Depends on |
| :-- | :-- | :-- | :-- |
| U1 | Schemas: `interaction_mode` registry key + validator; init/manage report keys; packet `roster`/`attempt`/kinds — RED first | M | E1, Wave S S1 (report engine files) |
| U2 | Init skill: topology question with the U1 cost disclosure, capability evidence gate, scenario note (Phase 2 is at six dimensions after S3 — the question becomes dimension seven or rides the capability dimension; the lane decides, the dimension-count lock test moves with it) | S–M | U1, Wave S S3 (same file) |
| U3 | Manage skill: mode recording (Phase 4/6, ≤2 lines, details to `references/session-launch.md`); **durable prompt re-sync mechanism (template → stored; the drift-lock contract ALREADY EXISTS — born green with the pre-E2 one-shot fix, owner v9 §0.4 — the mechanism's drift check builds on it; placement = lane design decision, candidate: `scripts/sync_templates.py` extension — drift check + insertion of missing rules with `{{ROLE_ID}}`/`{{ACTOR_ID}}` substitution — owner note v8)**; dispatcher + role prompt-template mode lines (the mode is READ from registry/first packet, never hardcoded — audit fix v6); **competency matrix dispatcher row (§3.9, U9)** + `TestSessionToolsRedLine` competency-phrase update | S–M | U1, E2 (mode rides `set_orchestration`), Wave S S2 (same file) |
| U4 | `chain-protocol.md` reference (new); `dispatcher-loop.md` (shipped) gains route label + budget + egress + intake suggestion (hybrid, §3.6) + the `OpenSession` peer rule; recovery ladder §3.4; `handoff_channel.py` roster/mode fields + doctor mode line | M–L | U1, Wave S S4 |
| U5 | Guards: Tier 1 red lines (both modes; ships first; four-tool enumeration §3.7); Tier 2 mode-aware deny (behind E3); `TestSessionToolsRedLine` template-text update + mirror sync; **stored-prompt re-sync after the template edit (rides the U3 mechanism) + keep the drift-lock contract green (contract written in the pre-E2 one-shot fix — owner v9 §0.4)**; tests | S + M | U1, U3 (re-sync mechanism + drift lock), Wave S S5; E3 for Tier 2 |
| U6 | Egress protocol: plan cross-check, rework routing, escalation contract | S–M | U4 |
| U7 | Docs: ADR #27 + `required_adrs` lock bump, architecture, weak_spots OPEN, AGENTS/README parity, dispatcher passport competencies line (§3.9), manifests + inventory locks | S–M | all |
| — | Independent acceptance (Guardian) incl. Q1–Q5 live runs; commit service (Steward) | M | all |

Rough total: 14–18 h of agent work (smaller than Wave S — the infrastructure exists); one calendar day with parallel lanes (U2∥U3 after U1; U5 after U4).

**Acceptance live runs (Q1–Q5):** scratch repository (the Step 164 pattern: a registered ZCode project + a fresh installation), cheap model, **from the SOURCE TREE pre-release** (no release before Wave U knows `chain` — review tail 1, v7); after the Wave U release the same runs re-execute through the plugin: init automatic + chain → manage launches a 3-role chain (worker/checker/dispatcher) → one seeded task → direct worker→checker packet (after `OpenSession`), one rework round, egress cross-check → dispatcher reports to the user; a deliberately stalled probe chat exercises the §3.4 ladder (Q5). Route e2e = the Step 164 run, re-labelled (already passed once). RED replay per lane; battery baseline 940/236 (working tree after Step 165); counts disclosed.

**Cost measurement (audit fix v6 — gates the chain release):** the same seeded task runs in BOTH modes on the scratch installation; metrics = wall time, dispatcher-mediated hops, packet count, tokens where the host surfaces them. The measurement is recorded in the acceptance report; the init disclosure (route = slow + token-heavy, chain = fast + cheaper, owner decision U1) is confirmed or corrected against it. **If chain's saving proves marginal, chain mode is deferred** — route-only ships, the mode key stays reserved additive for later. Rationale: the disclosure asks users to choose on a cost profile that must not stay unmeasured (Evidence-First North Star).

---

## 7. Verification plan

- **Per lane:** RED first (house invariant); adversarial cases: stale session id in roster → escalate not guess; `attempt` overflow → escalation packet; mode absent → route behaviour byte-identical to shipped Wave S; packet with unknown kind → refused; peer send to unrecorded session → denied (Tier 2) / refused by red line (Tier 1); peer send before `OpenSession` → the protocol opens first and the `proto.sessionNotFound` refusal is handled, not crashed on; ladder rung ordering (ping×3 before ground, ground before variant C) locked by test; `needs_attention` → at-once report, NEVER enters the ladder (§3.4 bypass); sender-side wait: silence after budget → escalation packet, not a silent stall; T1: message text with no matching inbox packet → not acted on, escalated; T2: `mode` from a non-dispatcher sender → ignored; T3: chain launch without `orchestrator-hosted`/relay → fails closed to route; intake suggestion fires only on the mismatch heuristic (no extra question for typical tasks) and a confirmed override rides on the first packet's `mode` field read back by the guard.
- **Global:** full parallel battery (940+ on the working-tree baseline after Step 165), pyflakes 0, template drift 0, identity 0, boundary gate conform, manifest inventory locks bumped in the same commits (Step 146 discipline).
- **Backward compatibility locks:** old reports valid; old packets valid; `interaction_mode` absent → route rendering identical to Wave S; registry schema stays 1.1.
- **Not verifiable here:** other harnesses (ZCode only, same caveat as Wave S).

---

## 8. Owner decisions (recorded 2026-12-07)

| # | Decision | Status | Owner answer |
| :-- | :-- | :-- | :-- |
| U1 | Default mode when automatic is chosen | **DECIDED** | Default = **route** («да, это можно на дефолт»), with mandatory init disclosure: route = slow + token-heavy; chain = fast + less controllable + cheaper (§3.6) |
| U2 | Mode key names | **DECIDED** | **`route` / `chain`** (supersedes hub/relay; packet routing field renamed `roster`, reference renamed `chain-protocol.md`) |
| U3 | Chain fix-loop budget | **DECIDED** | **3 fix rounds** per verdict, then escalation (§3.2) |
| U4 | Per-task mode override vs installation-level | **DECIDED** | **Гибрид**: the installation default stays authoritative; the dispatcher proposes a task-scoped switch at intake only on an obvious mismatch (single-role task under chain; 3+ role chain under route); owner confirmation rides on the first packet's `mode` field (§3.2/§3.6); the installation default is unchanged |
| U5 | Chain composition freedom | **DECIDED** | Agreed: dispatcher proposes freely (canonical Dev➔Guardian➔Steward as default suggestion), user edits/confirms the chain at plan time |
| U6 | Audit pings at stage boundaries | **DECIDED** | Agreed: OFF — strict edges; the packet store is the trail; audit on «проверь» |
| U7 | Watchdog stance | **DECIDED** | Recovery ladder (§3.4): status ping («всё ли в порядке у агента») up to **3** times → **forced ground by the dispatcher** (`ground-meta-project`) → **variant C** (full audit + human decision) if ground does not help. Shared by both modes (route: after D5 budget expires; chain: on user «проверь») |
| U8 | Mid-life mode switch | **DECIDED** | Agreed: via manage `set_orchestration`; in-flight tasks finish under the old mode; guard cross-checks the active chain record (§3.7) |
| U9 | Competency matrix must reflect the dispatcher's expanded duties | **RECORDED (owner instruction, 2026-12-07)** | «у диспетчера появится дохерища компетенций, в матрице это дело поправить» — the `agent-intake-dispatcher` row of `skills/manage-meta-project/references/competencies.md` is amended in the same wave (§3.9: new competencies, stack skills, red-zone defaults, chain-mode session-tools wording); lane U3, passport line lane U7 |

Standing prerequisites (reconciled 2026-12-08, v7): D10 (`handoff_relay: enabled`) and D11 (`.agents/handoffs/**` mapped Green + ignored) are **applied and pushed**; dev is pushed (`8ee0d16` = `origin/dev`) and `v1.0.0-beta.6` is tagged; what remains for packet traffic in BOTH modes is the zc-main opt-in (entry condition E2 — NOT blocked by any release: acceptance runs from the source tree, the Step 165 fix is committed repo skill text, `134802f`) and the stored-prompt regeneration (0/8 carry rule 5; the one-shot fix — contract RED → sync → GREEN — is dev-lead work BEFORE E2, the durable re-sync mechanism is lane U3, U5 keeps the contract green — owner v9, §0.4) — see §6.

---

## 9. Out of scope

- Other harnesses' session surfaces (ZCode only until another provider exists).
- Parallel multi-chain execution and several roles editing one tree concurrently (Wave S exclusion stands).
- Scheduled/cron dispatch of chains.
- Changing a chat's model; deleting chats.
- Manual-mode behaviour (unchanged by construction).
- Mode-specific models or per-role routing rules beyond the roster table.
- Watchdogs beyond sender-side waits in chain mode: own-send detection is IN scope (§3.3 step 3, audit fix v6); foreign-role liveness monitoring and stage-boundary audit pings stay out (U6 strict edges; «проверь» remains the user-driven audit path).
- The bootstrap actor-id scheme (proposal A/B/C in `weak_spots.md`, from the Step 164 scratch run) — a separate owner decision; Wave U keys on recorded session ids, not actor ids.
- Parallel multi-chain execution across worktrees/branches (owner decision Q3 of the food-for-thought memo, 2026-12-08: branch-per-task machinery is a future wave, not Wave U).

---

## 10. Close-out Assignment (2026-12-11, intake dispatcher)

**Assignment 1 — "Wave U close-out: lanes U5 and U7"** — mode `route` (this installation: binding `standalone`, no recorded chats — the chat loop of §3.3 does not apply; the dispatcher writes prompts, the user carries them). Plan = this file; opened by the dispatcher as soon as Step 192 is committed. Scope per the owner's request of 2026-12-11: the remaining lanes U5 and U7 plus the ledger-hygiene points Step 192 left open. OUT of this Assignment: the live acceptance Q1–Q5 and the cost measurement (§6), the E2 opt-in, the plugin rerun after a release — they stay on the owner's schedule.

**Task list** (order discipline: dev-lead builds → Guardian accepts → Steward commits; one role edits the tree at a time; unexpected work = one more task row under the same Assignment):

| # | Role | Task | Depends on | Waits for |
|---|---|---|---|---|
| T1 | dev-lead | Lane U5 Tier 1: the mode-qualified Rule 5 red line in `templates/team/system_prompt.md` + the resources mirror; Rule 15 teaches the role to read the task mode from the `mode:` line of its Assignment row (owner decision 2026-12-10 — neither R nor L, recorded in weak_spots `[OPEN 2026-12-09, Wave U lane U4]`); `TestSessionToolsRedLine` updates; stored-prompt re-sync through the U3 mechanism (8/8) | — | — |
| T2 | Guardian | Independent acceptance of T1 (RED replay, teeth drivers, battery on tree + distribution mirror, 8/8 stored prompts, drift lock green) | T1 | — |
| T3 | Steward | Commit service for T1–T2 (push only on the owner's word) | T2 | — |
| T4 | dev-lead | Assignment-awareness in the skills (Step 192 open point 1): `ground-meta-project`, `scan-meta-project`, `decommission-meta-project`, the dispatcher loop of `relay-handoff` + contract locks | T3 | — |
| T5 | Guardian | Acceptance of T4 | T4 | — |
| T6 | Steward | Commit service for T4–T5 | T5 | — |
| T6b | dev-lead | Mode-line texts task (owner routing, 2026-12-11): AGENTS.md §5 root + template name `--assignment-mode`; ledger rule 7 (template) + the live header rule 5 backfill as ONE coupled change (the verbatim lock goes red between them; the backfill is the Step 192 item (b) mechanism, the owner's word given by this routing); the plan §10 "written once" correction to the refined decision; the in-flight mode-change behavior text (a role reads the current line at its next grounding) — locked | T4–T6 | — |
| T7 | dev-lead | Lane U5 Tier 2: the mode-aware guard (`hooks/dispatch.py`); a role's escalation and final report go to the dispatcher's chat, which is NOT a roster peer (weak_spots `[OPEN 2026-12-09, Wave U lane U4]`) | T6; **E3** | — (satisfied 2026-12-12, Steps 216–219) |
| T8 | Guardian | Acceptance of T7 | T7 | — |
| T9 | Steward | Commit service for T7–T8 | T8 | — |
| T10 | dev-lead | Lane U7 (last): ADR #27 + the `required_adrs` lock bump, `architecture.md`, weak_spots closures (the `[OPEN 2026-12-09, Wave U]` entry closes in U5), AGENTS §6/§7 one line each (root + template), README EN/RU parity, the dispatcher passport competencies line (§3.9), manifests + inventory locks, hooks/README.md carries the project-hook trust-gate fact (zcode-guide 0.3.0 claims no trust gate; untrue for project hooks on Desktop 4.2.0 build `f472766a` — owner routing, 2026-12-13; the upstream plugin fix is the owner's word) | T1–T9 | — |
| T11 | Guardian | Acceptance of T10 | T10 | — |
| T12 | Steward | Commit service for T10–T11 | T11 | — |
| T13 | dev-lead | The one-time compaction (Step 192 open point 3): dry-run report → the owner's word → apply; runs last, after every row of this Assignment is stable (315 → 68 lines measured on the live file; whole units, nothing lost) | T12 | owner (apply word) |

**Step 192 open points, disposition:** (1) skills without Assignment-awareness → tasks T4–T6 of this Assignment. (2) The stale live header + the Active Objective (Wave Z4) → a Guardian lane on the owner's word (the recommendation recorded in `weak_spots.md`); on approval it opens as a task row under this Assignment. (3) The one-time compaction → T13. (4) The stale `status:` count / no recount command → a small engine task of **Assignment 2** (ledger-engine polish), not this one. (5) The first real Assignment → opened by the dispatcher right after Step 192 commits.

**Gates and conditions:** E3 (the owner-side DIAG-2 `PreToolUse` observation) gates T7 only — Tier 1 ships without it. 2026-12-12: the owner chose option A — the dev lead prepares the DIAG-2 scratch project, the PreToolUse capture hook and the owner instruction; the owner registers and observes (routing Step 216) — done 2026-12-12 21:14–21:16: the PreToolUse payload carries the session id, the hook environment holds three session variables, all four sources agree; E3 is satisfied, the evidence hash verified by the dispatcher, and the recording + T7 route at Step 218. T1–T6 all landed, so the former slip option (T7–T9 to the second unit) is moot; the second unit closed 12 of 12 on 2026-12-12. The R/L gate on T1 is CANCELLED (owner, 2026-12-10, recorded in weak_spots `[OPEN 2026-12-09, Wave U lane U4]`): neither R nor L — the task mode is written by the intake dispatcher in the `mode:` line of its Assignment row of `tasks.md` (template rule 7), and the dispatcher alone changes it — via `--assignment-mode`, when the user names the mode or it judges another mode more optimal for a task inside an already open Assignment (owner, 2026-12-11; landed in Step 205, its texts in T6b) — a line no other role may edit, and a role reads it there, never from a peer's packet; both halves of decision U4 are served without an installation switch. T1 implements that reading; the weak_spots entry stays open until T1 lands. E4 (TDD-First North Star) blocks nothing — RED-first is the house invariant meanwhile. The chain stays OFF live installations until T1 and T7 land (`weak_spots.md`, 2026-12-09).

**Done criteria for the Assignment:** every task row closed → the dispatcher runs `--assignment-close 1`; the weak_spots U5 entries closed; the batteries green on tree and on the distribution mirror at every handoff.