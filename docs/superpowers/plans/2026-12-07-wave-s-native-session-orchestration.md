# Wave S — native-session orchestration

**Date:** 2026-12-07
**Author:** agent-dev-lead (zc-main)
**Base:** dev @ 363c113 — lanes S1–S3 and S5 Tier 1 in `a0d0d03`, `4f368b8`, `54b2267`; lanes S4 and S6 with D10 in `96a8af7`, `6e6f424`, `ca1f9aa`; all pushed, with the release commit of 1.0.0-beta.5 (`9302d4d`)
**Status:** DRAFT, revision 5. **Decisions D1–D11: owner, 2026-12-07 — per the recommendations; D10 applied the same evening.** Probe S0 and S0b ran on 2026-12-07: P1–P4 and P6–P8 closed with live evidence (§1.3), including file edits by a launched chat (DIAG-1). DIAG-2 is half closed (§3.7). **Lanes S1–S7 and S5 Tier 1 are implemented and green (§11); S1–S6 passed the Guardian and are pushed. S7 and D11 are committed by the Steward and pushed (`dbbfed7` on origin/dev, CI green). The live end-to-end run passed on 2026-12-08 (§11): one packet relayed and answered in a scratch project; the first-deployment intake defect it exposed is fixed (Step 165: committed in `134802f`, released in 1.0.0-beta.6); its Guardian acceptance is not on record; the stored role prompts are synced with the template (Step 175). What remains: the opt-in of this repository and S5 Tier 2 behind the `PreToolUse` observation.**
**Owner decisions (discussion 2026-12-07):**
- Standard behaviour stays as it is. If at init the current harness can create and drive chats, the user is asked once: **manual** (the user relays between role chats, as today) or **automatic** (the user gives requests to the dispatcher, the dispatcher works with the team).
- Automatic → the choice is left for `manage-meta-project`, which then proposes the **quad** (dispatcher + triad) instead of the triad.
- The agent running manage deploys every role itself: creates a chat, sends the system prompt, waits for the activation result, reports to the user. Afterwards the user sends tasks to the dispatcher.
- Role chats are persistent; the user may replace them. Plus a small skill that recreates the role chats from the stored prompts without touching meta-project telemetry.
- At manage, agree once which model each role runs on by default, out of the models actually available. Afterwards the user decides. A soft default, not a framework rule. The user is told that model ids land in the report.

**Related:** Wave J — Dispatcher Runtime Binding (manage skill Phase 2); Wave R — `relay-handoff` (packet, provider interface); hooks discussion `2026-11-30-hooks-discussion.md` §4.5, §10, §11 and item 1.7.

---

## 0. Summary

Today a meta-project team is a set of passports that the user brings to life: one chat per role, the system prompt pasted in by hand, handoff packets carried between chats by the user. Wave S adds an opt-in second mode for harnesses whose agent can create and drive other chats. At init the user chooses manual (unchanged) or automatic. In automatic mode manage defaults to the quad, agrees once which model each role runs on, then launches every role itself and reports. Afterwards the user talks to the dispatcher only; the dispatcher delivers handoff packets into the role chats and collects the results. A small relaunch skill recreates the chats when their context goes stale, without touching passports or telemetry.

---

## 1. Evidence base

### 1.1 Verified facts (2026-12-07, real ZCode session on the dev machine)

Tool contracts, read from the tool schemas of the session itself:

- **Seven tools are required, not six.** `CreateSession.project` must replay a project object "exactly as that result returned it" from `ListProjects`. So the set is `ListProjects`, `ListModels`, `CreateSession`, `SendToSession`, `WaitSessions`, `ReadSession`, `InterruptSession`.
- `CreateSession(project, prompt, model?)` creates a **root session** (a normal chat, not a subagent) and submits the first prompt. It "does not steal focus". `model` is an id from `ListModels` (`providerId/modelId`, optional `$<level>` reasoning level); omitted → the configured default.
- `ListModels` returns the models configured on the host — eight rows here (GLM-5.4, GLM-5.3, GLM-5.3-Flash on three plans, and `qwen3.8_BF16`). A row marked `disabled` "cannot be used … resolve that with the user rather than picking around it silently". **No tool changes the model of an existing chat.**
- `SendToSession(sessionId, prompt)` submits input to an existing chat; a busy target queues it; the target keeps its model, mode and permissions.
- `WaitSessions(operations, mode, timeoutMs ≤ 300000)` waits for the exact create/send operations. "Accepted or queued means admitted, not completed." A `needs_attention` outcome is surfaced to the caller.
- `ReadSession(sessionId, view = summary | messages, cursor, limit ≤ 200)` reads without executing.
- Also present: `InterruptSession`, `ListSessions` (title substring only), `RenameSession`, `ForkSession`, `SetSessionArchived`, `OpenSession`, `CronCreate` (scheduling only on an explicit user request).
- Rules written into every one of these tools: "create or send work only when authorized by the user or an existing delegation"; "**keep the target session's permissions; this tool never approves its later permission requests**"; "never infer identity from a title or a path".
- **There is no delete.** A chat can only be archived.
- `python scripts/verify_identity.py --check --actor <ACTOR_ID>` answers "Identity resolved and admitted: … -> role=…, installation=…, status=active" — the natural activation check for a role chat.

What the framework already has:

- `quad` is a valid `collaboration_model` and `resolve_team_topology("quad")` returns the four roles (`scripts/_report_intake.py`). The word `quad` appears in **no** skill text: the option is dead.
- Dispatcher binding `standalone | orchestrator-hosted`: registry block `installations.<id>.orchestration` (`native_orchestrator`, `dispatcher_binding`), the validator `validate_orchestration_block`, the change kind `set_orchestration` in the manage report, the Section 7 roster annotation, one extra line in generated system prompts (manage skill Phase 2, 4, 5).
- Role deployment as a machine flow: init report → manage report with `changes[]` → role folder (`profile.md`, `notes.md`, a ready `system_prompt.md`), registry bindings with `actor_id`, AGENTS.md Section 7, the Quick-Launch table.
- The manage skill names the gap itself (Phase 6): "Profile Created ≠ Loaded by Harness … list that load as a manual step".
- The profile template pre-writes the telemetry row `Role initialization | Role activated` at materialization time. It is paperwork, not a live fact.
- `relay-handoff`: the packet format, the inbox store (`send`, `list`, `read`, `ack`, `serve`, `doctor`), the provider interface, authority derived from `delegation_level`.
- Report fields that can carry the new facts. Init report: `environment.capabilities` (five capabilities today), `recommendations_for_manage` (`target_topology`, …), `next_step_readiness`. Manage report: `roles`, `bindings`, `effective_capabilities`, `remaining_manual_actions`.
- `hooks/dispatch.py` already reads `session_id` / `conversationId` from the hook payload.
- Budgets: the manage skill is 230 lines of a test-enforced 240; the init skill is 153 lines.
- The relay is fail-closed off by default: in this repository `scenario.handoff_relay` is not declared, `handoff_channel.py doctor` reports "Handoff relay is disabled", and `send` refuses. Automatic mode needs it enabled (D10).
- The init skill's prose lists `.agents/handoffs/` among its ignored paths, but the canonical block in `references/scenarios.md` does not carry it (corrected 2026-12-08): a new repository does not keep it out of Git by itself. **No boundaries file mapped `.agents/handoffs/**`** — neither the template nor this repository's; under Default Deny the engine answered `black` until D11 mapped it (Step 162).

### 1.2 Hypotheses — closed only by the probe (lane S0)

| # | Hypothesis | Decides |
| :-- | :-- | :-- |
| P1 | A created chat can run tools without the user approving prompts. | Whether "automatic" is automatic at all. Gate for S1–S6. |
| P2 | A created chat gets the project passport, the plugin skills and the SessionStart banner. | Gate for S2, S3. |
| P3 | Create → Wait → Read round-trips; the result shapes (`completed`, `needs_attention`, …). | The `launch` contract (S1). |
| P4 | A created chat can itself call session tools without a prompt. | The guard tier (S5). |
| P5 | A real ZCode hook payload carries `session_id`. | The hook-level guard (S5). |
| P6 | `SendToSession` resumes an idle chat and queues on a busy one. | The dispatcher loop (S4). |
| P7 | Activation latency and cost on a cheap model. | The wait budget (D5). |
| P8 | `ReadSession` summary versus messages: which one carries a role's result. | Result extraction (S4). |

### 1.3 Probe results (S0, 2026-12-07)

Two scratch chats in the meta-project project on `GLM-5.3-Flash` at reasoning level `low`, read-only prompts by the owner's authorization, both archived afterwards. Sessions `sess_d54f8ff9` (A) and `sess_7b611263` (B). The working tree was byte-identical before and after, and chat A obeyed the read-only constraints exactly.

| # | Result | Evidence |
| :-- | :-- | :-- |
| P1 | **Closed.** A created chat ran three shell commands and a tool search (chat A). A second chat created a file and edited it twice with `Write` and `Edit` in a scratch repository inside the workspace (S0b, DIAG-1). No permission prompt in either case; `WaitSessions` returned `completed`, no `needs_attention`. Green path only: Red-Zone edits stay gated by the hook. | Chat A report; chat `sess_306bcccd`: `write=ok edit=ok content=line one edited / line two`, confirmed on disk. |
| P2 | Confirmed: banner, passport and plugin skills are all there. | `Meta-Project Environment: State=HEALTHY_REGISTERED \| Project=vlv-code/meta-project \| Installation=zc-main`; `# Project Passport: Meta-Project`; 18 `meta-project` skills listed. |
| P3 | Confirmed; result shapes recorded. | `CreateSession` → `creation: created`, `firstInput: accepted`, `delivery: start_now`. `WaitSessions` → `status: completed` per operation. `ReadSession` summary → title, status, availableActions. |
| P4 | Confirmed: a created chat can load the session tools itself. | Chat A line 7: schemas for `CreateSession`, `SendToSession`, `WaitSessions`, `ReadSession` came back. |
| P5 | Partly open (DIAG-2). | `ZCODE_SESSION_ID` in the session environment equals the session id, in two sessions. The hook process itself was not observed. |
| P6 | Confirmed. | Idle chat → `delivery: start_now`, reply `PROBE_A_RESUMED`. Busy chat → `delivery: queued`, processed after the task (`PROBE_B_QUEUED_OK`). |
| P7 | Measured. | About 25 s for the 7-step probe, 61 s for 18 file reads. |
| P8 | Answered: only `messages` carries text, and only user and assistant text. Tool turns are empty-text messages; no command output is visible to the launcher. | Chat A history: three empty assistant messages before the final text. |

Two more facts from the run: a launched chat can read its own session id from the environment, and the automatic chat title is derived from the first line of the prompt ("Read-Only Probe of Meta-Project").

S0b (DIAG-1) used a scratch git repository created inside the workspace for the probe and removed afterwards; the outer tree's tracked diff was identical before and after.

---

## 2. Target behaviour

### 2.1 Manual mode — unchanged

Default on every harness. Zero diff for every existing repository until the owner opts in. No new question when the capability is absent.

### 2.2 Init (new)

1. In the init session the agent checks whether **its own session** exposes host tools for creating and driving other chats (in ZCode: the seven tools of §1.1). This is an observation, never an inference from the harness name or environment — the rule Wave J set for the binding.
2. If yes, the agent shows what it observed and offers two modes:
   - **Manual** (`standalone`): the user carries packets between role chats, as today.
   - **Automatic** (`orchestrator-hosted`): the user gives requests to the dispatcher; it works with the team itself.
3. Automatic chosen → init records the choice and hands it to manage. It deploys no roles (unchanged). The default proposal for `collaboration_model` becomes `quad`; the user may still pick another.
4. Manual chosen, or no capability → nothing changes, except that `quad` becomes a listed option in the scenario menu (it is already legal in the engine).
5. Existing repositories are not re-interviewed (Repeat Run Invariant). They opt in through manage.

### 2.3 Manage (changed, automatic mode only)

- **Phase 4 — alignment.** The binding defaults to `orchestrator-hosted` when init recorded that choice. The topology defaults to `quad`. **One-time model agreement:** a "role → model" table built from the host's live model list with a proposal, which the user edits and confirms. One notice line: the report will contain the model ids (provider and plan names). Disabled models are named, never substituted silently.
- **Phase 5 — materialization, then launch.** Materialization as today. Then, for every role (dispatcher included), the managing agent creates a chat on the agreed model, sends the role's stored `system_prompt.md` plus an activation block, waits, reads the verdict. All chats are created by the agent running manage.
- **Phase 6 — report.** The manage report gains a `launch` section. The user gets a table (role, model, chat, status) and the dispatcher chat as the entry point. Chats that need the user are listed as manual actions.
- **Manual mode.** Manage behaves exactly as today: the Quick-Launch table, the user opens the chats.

### 2.4 Steady state (automatic mode)

- **Entry point:** the dispatcher chat. The user may still talk to a role chat directly.
- **Routing:** the dispatcher writes a handoff packet (`handoff_channel.py send`), delivers its text into the role chat (`SendToSession`), waits (`WaitSessions`, bounded), reads the result (`ReadSession`), sends "продолжай" with a reason when a role stopped early, and escalates `needs_attention` to the user. A packet one role addresses to another is relayed by the dispatcher, never sent role to role.
- **Authority:** unchanged, from `delegation_level` (`controlled` → `approved_plan`, and only for a plan the user approved).

### 2.5 Relaunch skill (new, small)

Recreates the role chats launched on this installation: archives them, re-creates each from its stored `system_prompt.md` on the recorded model defaults, waits for activation, writes a manage report with an empty `changes[]`. Touches neither registry, passports, telemetry nor tasks. Only chats recorded as launched are touched — never by title.

### 2.6 Always with the human

Red-Zone confirmations (a permission request in a role chat cannot be approved by the dispatcher), pushes and releases, acceptance decisions, changing the model defaults.

---

## 3. Design

### 3.1 Capability probe (agent-side)

The inspector script cannot see tools: the capability belongs to the session. The probe is a skill instruction — "look for these tools in your own session and report what you found, with the tool names". The result goes into the init report. The registry keeps only the operator's declaration (`native_orchestrator: true`), written by manage.

### 3.2 Init persistence

| Fact | Field | Notes |
| :-- | :-- | :-- |
| Observed capability | `environment.capabilities.native_sessions` = `{"status": "available", "detail": "<harness>: <tool names>"}` | Absent capability → the key is omitted or `unavailable`. |
| The user's choice | `recommendations_for_manage.dispatcher_binding` = `standalone` or `orchestrator-hosted` | New optional key. |
| Topology | `recommendations_for_manage.target_topology` = `quad` | Existing key. |

Validators accept the new keys; reports created before the wave stay valid.

### 3.3 Manage: binding, quad, models

- The binding is written through the existing `set_orchestration` path.
- **Model defaults live in the manage report** (`launch.models`). Reports are already per installation and machine-readable through `manage_reports.py latest --type manage --json`. No registry change, no schema change, no validator rule — a soft default, as the owner put it. Not in the registry: model ids are host- and account-specific, and the registry is committed and shared.
- If a default model is missing or disabled at launch or relaunch → ask the user. Never substitute.

### 3.4 Launch procedure — one algorithm, three callers

Resource file `skills/manage-meta-project/references/session-launch.md`. Callers: manage (first launch), the relaunch skill, and the dispatcher when a role chat was lost.

**Preconditions (refuse otherwise):** binding `orchestrator-hosted` on this installation; the role has a binding and a `system_prompt.md`; a model default exists; no live chat is recorded for the role, or this is an explicit relaunch.

**Per role:**

1. `CreateSession(project, prompt = system_prompt.md + activation block, model)`.
2. `RenameSession` to `[mp:<installation>] <Role title>` — findability only, never identity.
3. `WaitSessions` on the returned operation, bounded retries (default 3 × 5 minutes).
4. `ReadSession(view = messages)` and take the last assistant message that has text → the verdict line. The `summary` view carries no message text; tool turns are empty-text messages, so no command output is visible (§1.3, P8).
5. Verdict is not `ACTIVATED` and the chat is idle → one `SendToSession("продолжай: <reason>")`, then wait again. Once.
6. `needs_attention` → stop, record, list the chat for the user.

**Rules:** never approve a permission for another chat; never infer identity from a title; record the session id and the verdict; one launch per role at a time.

**Activation block** (appended to the prompt, stored once in the reference):

```
ACTIVATION (meta-project). Before any other work:
1. Read AGENTS.md and the knowledge slices (ground-meta-project).
2. Run: python scripts/verify_identity.py --check --actor <ACTOR_ID>
   and confirm that it resolves to your own actor_id.
3. Reply with exactly one line:
   ACTIVATED | <actor_id> | identity=<N> errors | state=<STATE>
   or ACTIVATION_FAILED | <reason>.
4. Then wait for the first task. Do not start work. Do not write telemetry.
```

The fact of activation is the role's reply, recorded by the launcher in the manage report (`launch.roles.<role>.activation`). The pre-written profile row stays the deployment paperwork it always was (D3).

The dispatcher's launch prompt additionally points to `relay-handoff` and to the loop reference of §3.6.

### 3.5 Manage report `launch` section (contract)

```json
"launch": {
  "binding": "orchestrator-hosted",
  "models": {"agent-intake-dispatcher": "<model id>", "agent-dev-lead": "<model id>"},
  "roles": {
    "agent-dev-lead": {
      "session_id": "sess_...",
      "model": "<model id>",
      "activation": "verified" | "needs_attention" | "failed" | "skipped",
      "attempts": 1,
      "detail": "<verdict line or reason>"
    }
  }
}
```

An optional top-level key: absent in reports created before the wave and in manual mode. Session ids are host-local; a consumer verifies that the chat still exists before using it.

### 3.6 `zcode-session` provider in `relay-handoff`

- **Precondition.** Automatic mode implies `scenario.handoff_relay: enabled` (Wave R: off by default, fail-closed). Init records it together with the mode choice; an existing repository enables it as a one-key scenario change on the owner's word (D10).
- **Provider table row.** `zcode-session` | ZCode with native session tools | instant, queued when busy | requires `orchestrator-hosted` on the installation and a live launched chat for the target role; the model is fixed at creation.
- **New reference** `relay-handoff/references/dispatcher-loop.md`: the loop of §2.4, the wait budget, the escalation, the one-task-in-flight rule (never two roles editing the working tree at once), and result extraction (`summary` first).
- **Delivery order stays at-least-once.** `send` stores the packet → `SendToSession` delivers its text → the sender-side verb `handoff_channel.py delivered --from-actor <sender> --role <to_role> --packet <id> --via zcode-session` moves the packet to `delivered/`. Before the wave only the receiver's `ack` or the channel server could do that. Implemented 2026-12-07, stricter than drafted: the verb takes `--from-actor` and keeps the gates of `send`; only the packet's sender, on an installation that declares `orchestrator-hosted`, may mark it; `--via` is a closed set (`SENDER_DELIVERY_PROVIDERS`); the packet file moves unchanged.
- **`doctor`** reports the binding, the provider and the recorded chats.

### 3.7 Guards

- **Tier 1 (always).** A Red line in the role system-prompt template and in the dispatcher passport: session tools belong to the dispatcher, and to manage and relaunch during deployment. Locked by text-contract tests.
- **Tier 2 (only if P4 and P5 hold).** `hooks/dispatch.py` pre-tool-use denies `CreateSession`, `SendToSession`, `InterruptSession`, `ForkSession` and `CronCreate` when the payload's `session_id` belongs to a recorded role chat other than the dispatcher. The record is a local file `.agents/handoffs/sessions.json` (role chats, the orchestrator, the launchers). The init skill's prose lists `.agents/handoffs/` among its ignored paths, but its canonical ignore block in `references/scenarios.md` does not carry it yet (re-checked 2026-12-08; an open owner decision, and a precondition of this tier for new repositories). Sessions that are not recorded role chats are not restricted, so the user's own chats keep their tools. A created chat can load the session tools itself (§1.3, P4), so the restriction is needed. Session identity: `ZCODE_SESSION_ID` in the session environment equals the session id; whether the hook process sees the same value is DIAG-2 — the first step of this tier. It shares a lane with hooks-discussion item 1.7 (the subagent deny). **Status, evening of 2026-12-07: half verified without touching a hook.** The plugin hook's failure journal proved that a `PostToolUseFailure` payload carries the session id `CreateSession` returned (launched chat `sess_7523a5c8…`), and `ZCODE_SESSION_ID` / `CLAUDE_SESSION_ID` in that chat's shell equal the same id. Not observed: the `PreToolUse` payload and the hook-process environment; that needs a configuration hook in a registered scratch project or a temporary user-level hook, which an agent cannot create (owner action). Hypothesis revised to revision 2.

### 3.8 Compatibility guarantees

Manual mode is today's behaviour. The registry schema stays 1.1. The packet format is unchanged. Old reports stay valid. Every new contract is additive.

---

## 4. Decision-RTL (draft)

- `Goal:` remove the user as the courier between role chats on harnesses that let an agent create and drive sessions.
- `Affected North Stars:` Default Closed Tooling (opt-in, capability-gated, off by default); Default Deny Boundaries (the Red Zone stays human-gated; guard tiers); No Context Bloat (launch logic lives in references, the manage skill stays within 240 lines, passports gain at most a line); Structural Canonicity and Validation (templates and tests for every new contract); Evidence-First (the probe precedes the spec).
- `Rationale:` reuse three things that exist — the Wave J binding, the Wave R packets, the manage machine flow — and add one launch algorithm with three callers. Model defaults are data in a report, not rules in a validator.
- `Risks & Trade-offs:` a young harness surface whose contracts may change; permission prompts can make the mode semi-automatic (P1); quota for full sessions; concurrency in one working tree; authority is textual; committed reports carry model ids (provider and plan names).
- `Verification Result & Impact:` planned in §6; to be filled at integration.

---

## 5. Lanes

Sizes are agent time: S ≤ 2 h, M 2–4 h, L 4–6 h.

| Lane | Scope | Size | Depends on |
| :-- | :-- | :-- | :-- |
| S0 | Probe on scratch chats, plus S0b (file edits) — **both done 2026-12-07** (§1.3) | S | — |
| S1 | Report engine: new init and manage report fields | M | S0 |
| S2 | Launch procedure and the manage skill | L | S0, S1 |
| S3 | Init skill: probe, mode question, quad | S–M | S0, S1 |
| S4 | `zcode-session` provider and the dispatcher loop | M–L | S0, D10 |
| S5 | Guards, two tiers | S (Tier 1), +M (Tier 2) | S0 (P4, P5) |
| S6 | Relaunch skill | M | S2, S4 |
| S7 | Docs, knowledge, passports, manifests | S–M | all |
| — | Independent acceptance (Guardian), commit service (Steward) | M | all |

Rough total: 20–24 h of agent work; one to two calendar days with parallel lanes once the probe is done.

**D10 and D11 are hard preconditions, not recommendations that can wait.** D10 gates S4, S6 and the live acceptance; D11 gates the first packet written in the pilot repository. The probe (S0) needs neither.

### S0 — Probe (dev-lead; scratch chats only; needs the owner's go)

1. Create scratch chat A in the meta-project project on a cheap model with a read-only prompt (inspector in `--read-only` mode; report the first line of the SessionStart context it sees; say whether session tools are visible in its own session, without calling them).
2. `WaitSessions`, `ReadSession` in both views.
3. `SendToSession(A, "продолжай: reply with a second line")`, wait, read — resume after idle.
4. Create scratch chat B with a longer read-only task; send to it while busy — the queue.
5. Capture which fields a real hook payload carries.
6. Archive both chats.

Output (2026-12-07): an evidence row in `observations.md`. DIAG-1 (file edits) was registered, then closed by S0b with recorded evidence; DIAG-2 (hook-process session identity) is still open. Results in §1.3. **Go for S1–S6 and S5 Tier 1.** S5 Tier 2 waits for DIAG-2.

### S1 — Report engine (worker; dispatcher lane)

`scripts/_report_models.py`, `scripts/_report_intake.py`: the init report accepts `environment.capabilities.native_sessions` and `recommendations_for_manage.dispatcher_binding`; the manage report accepts the optional `launch` of §3.5; `manage_reports.py latest --json` returns it.

Tests, RED first: new reports valid; old reports still valid; `launch` with an unknown `activation`, a missing `session_id` or a non-object refused; `launch.binding` other than `orchestrator-hosted` refused; an empty or whitespace model id refused; `manage_reports.py latest --json` exposes the `launch` section of the newest report.

### S2 — Launch procedure and the manage skill (worker; dispatcher lane)

- New `skills/manage-meta-project/references/session-launch.md` (§3.4).
- `SKILL.md`: Phase 2 mapping lists `quad`; Phase 4 (binding default, model agreement, the notice line); Phase 5 step 8 (launch); Phase 6 (`launch`, manual actions, entry point) — all within 240 lines.
- Manifest: one new resource component; mirror sync; resource count 18 → 19.

Tests: text contracts for each new phrase; the line budget; manifest and sync counts.

### S3 — Init skill (worker)

- Phase 1 step 3: the session-tool probe. Phase 2: dimension 6, the mode question; `quad` in dimension 3. Phase 4: the report fields and the handoff line. A note in `references/scenarios.md`.

Tests: text contracts.

### S4 — `zcode-session` provider and the dispatcher loop (worker)

- `relay-handoff/SKILL.md`: the provider row and the relay precondition. New `references/dispatcher-loop.md` (§3.6).
- `scripts/handoff_channel.py`: the `delivered` verb (`--from-actor` added in implementation, §3.6); `doctor` states the dispatcher binding of the actor's installation, the provider it enables, and the chats recorded in the latest manage report.
- Manifest: one new resource component; resource count → 20.

Tests: the verb moves the packet, refuses an unknown id, refuses an already delivered one, requires `--via`; doctor states for binding present or absent. Implemented as `tests/test_wave_s_relay.py` (34 tests, 28 red on HEAD); six mutants of the new code are killed.

### S5 — Guards (worker)

- Tier 1: the Red line in `manage-meta-project/resources/system_prompt.md` (conditional: never for a role, per the loop reference for the dispatcher) and in the dispatcher passport; text-contract tests.
- Tier 2, conditional: the hook deny, the local record, tests for payload with and without `session_id`, recorded role chat versus dispatcher versus unknown session.
- Not part of this lane: mapping and ignoring `.agents/handoffs/**` in an existing repository are Red-Zone edits on the owner's word (S7, D11).

### S6 — Relaunch skill (worker)

- New `skills/relaunch-team/SKILL.md` (name: D7): when to invoke, confirmation of what will be archived, then the launch procedure and a manage report with an empty `changes[]`. **Found in implementation (2026-12-07):** the intake admits an empty `changes[]` only when the registry is unchanged since the referenced init report; after a deployment it has changed, so the skill re-certifies first with a repeat run of `init-meta-project`. Measured on the engine; no engine change.
- `AGENTS.md` Section 4 line (root and template), README EN and RU, manifest skill component; skill count 11 → 12.

Tests: skill format (integrity), counts, inventory locks.

### S7 — Docs, knowledge, passports

- ADR #26 in `docs/decisions_and_roadmap.en.md` (done 2026-12-07); `architecture.md`, `weak_spots.md` (one OPEN entry with six dependencies, concurrency included) and `observations.md` were updated lane by lane.
- One line each in `ground-meta-project` (ground after a relaunch) and `decommission-meta-project` (archive the role's launched chat) — done 2026-12-07, locked by text contracts in `tests/test_wave_s_contracts.py`.
- **Pilot repository (Red-Zone edits, owner's word, D11; word given 2026-12-07):** map `.agents/handoffs/**` Green in `boundaries.md` (local working state) and add `.agents/handoffs/` to `.gitignore`. The same mapping must go into `templates/project_knowledge/boundaries.md`, or every repository created by init keeps the path Red by Default Deny — a gap of revision 3, found 2026-12-07. **Blocked the same evening:** the installed ZCode plugin (1.0.0-beta.3) denies Red-Zone edits outright, so the three edits wait for the owner: a plugin update to 1.0.0-beta.4, the documented `META_PROJECT_ALLOW_RED_ZONE=1` override, or a manual edit.

### Acceptance (Guardian) and commit service (Steward)

- RED replay per lane; counts disclosed; one live end-to-end run on a scratch repository (init automatic → manage launches one role on a cheap model → the dispatcher relays one packet); raw outputs.
- Lane commits on dev; the release carries the wave to the other repositories.

---

## 6. Verification plan

- **Per lane:** RED first, adversarial cases listed in §5.
- **Global:** full parallel battery (843 today), pyflakes, 0 template drift, identity 0 errors, boundary gate conform.
- **Inventory locks to bump (for the Guardian):** skill count 11 → 12; resource components 18 → 20; `test_references_resource_components_declared`; AGENTS.md Section 4 lines (root and template); README parity EN and RU.
- **Live:** the S0 probe evidence (done, §1.3); S0b (DIAG-1) in a scratch repository before the end-to-end run.
- **Pilot preconditions:** `handoff_channel.py doctor` reports the relay enabled, and the boundary gate maps `.agents/handoffs/**`.
- **Not verifiable here:** other harnesses. Only ZCode is confirmed.

---

## 7. Risks

| # | Risk | Mitigation |
| :-- | :-- | :-- |
| R1 | A created chat stalls on its first permission prompt (P1). | The probe goes first. Fallback: a documented semi-automatic mode (the dispatcher creates, the user approves), or a permission preset required by the alignment step. |
| R2 | Quota: four or more full sessions on the owner's plan. | Cheap models for cheap roles (the model agreement exists for this); activation only reads. |
| R3 | Two roles editing one working tree at once. | One task in flight, by rule in the loop reference; ledger and knowledge writes are lock-protected already. |
| R4 | Authority confusion: a packet in a role chat looks like user input. | The packet carries `authority`; the Red Zone and pushes are never delegated. |
| R5 | Identity taken from a chat title. | Never: the verdict line plus the actor admission check; `record_step` refuses unknown actors. |
| R6 | Stale session ids in committed reports on another machine. | Verify the chat exists before use. |
| R7 | A role chat creates or writes to chats (recursion). | S5. |
| R8 | A default model disappears. | Ask; never substitute. |
| R9 | The manage skill line budget. | Launch logic in a reference file. |
| R10 | The relay is off by default: every packet refuses until the owner enables it. | D10; `doctor` states it. |

---

## 8. Open decisions for the owner

| # | Decision | Recommendation |
| :-- | :-- | :-- |
| D1 | List `quad` in manual mode too? | Yes — it is already legal in the engine; today nobody is offered it. |
| D2 | Where do the model defaults live? | The manage report (§3.3). Alternative: a local file, which adds a path to map in boundaries. |
| D3 | What is the fact of activation? | The role's reply, recorded by the launcher. The earlier wording ("the role writes its telemetry row") would add ledger rows on every relaunch for little value. |
| D4 | Guard tier. | Tier 1 now; Tier 2 only if P4 and P5 hold. |
| D5 | The dispatcher's wait budget per task. | 5 waits × 5 minutes, then report and stop; the user says "проверь" to continue. Scheduling only on an explicit request. |
| D6 | Does a push stay on the owner's word in automatic mode? | Yes. |
| D7 | Relaunch skill name; does it re-ask models? | `relaunch-team`; reuse the defaults, ask only when a default is gone. |
| D8 | Red-Zone Policy for automatic mode. | Keep `ask`; mention `deny` as the unattended alternative. |
| D9 | Existing repositories keep `collaboration_model: triad` with a dispatcher on top? | Yes. Opting in needs only `set_orchestration` and a launch; no scenario change. |
| D10 | Enable the handoff relay for an installation in automatic mode? | Yes — automatic mode implies `handoff_relay: enabled`. Init records it with the mode choice; an existing repository enables it as a one-key scenario change at opt-in. **Applied 2026-12-07 on zc-main.** |
| D11 | Map `.agents/handoffs/**` Green in the pilot repository's `boundaries.md` and ignore it in `.gitignore`? | Yes — both Red-Zone edits, needed before the first packet is written. Amended 2026-12-07: the template of `boundaries.md` needs the same line. Word given 2026-12-07; applied 2026-12-08 after the owner's plugin update to 1.0.0-beta.5 (Step 162). |

---

## 9. Intake evaluation (dispatcher, 2026-12-07) and what changed in revision 1

**Confirmed by the evaluator against the repository:** the seven tools, the dead `quad` option, the manage skill at 230 lines, 843 tests, resource 18 and skill 11 in the manifest, the wait budgets against `timeoutMs`.

**Two gaps found — both folded in:**

- The plan never said the relay must be on. `handoff_channel.py` is fail-closed and the relay is not declared here. → Precondition in §3.6, R10, **D10**.
- `.agents/handoffs/**` is mapped in no boundaries file. → **D11**, a Red-Zone item in S7.

**Answers accepted as the working order:**

- Lanes: S0 → (S1 ∥ S3) → S2 → S4 → S5 → S6 → S7 → acceptance. No lane missing.
- D2 (model defaults in the manage report) and D3 (activation is the role's reply) confirmed.
- Guards: Tier 1 now, Tier 2 only if P4 and P5 hold. Unrecorded sessions stay unrestricted.
- The verdict line is enough as the activation proof; `record_step` stays the hard identity gate.
- Sizes adequate. Rollout: the scratch-repository run first, then this repository's zc-main installation.

**Corrections to the evaluation (verified 2026-12-07):**

- "The Step 144–146 tree is uncommitted" was no longer true when the plan was checked: the Steward committed and pushed it at 15:52. The plan's Base line was stale — fixed above.
- "The scaffold does not ignore `.agents/handoffs/`" — half right, re-checked 2026-12-08: the init skill's prose lists the folder among the ignored paths, but the canonical block in `references/scenarios.md` does not carry it. The boundaries mapping was the other gap (D11, Step 162); the block line is an open owner decision.
- `docs/**` is a Green zone in `boundaries.md`, not Yellow.

---

## 10. Out of scope

- Other harnesses' equivalents (Claude Code channels and headless stay with the `claude-channel` provider).
- `specialized_swarm`.
- Scheduled (Cron) dispatch.
- Several roles editing in parallel.
- Changing the model of an existing chat.
- Deleting chats.

---

## 11. Progress (2026-12-07)

| Lane | State | What landed |
| :--- | :--- | :--- |
| S0, S0b | done | §1.3. DIAG-1 closed with recorded evidence. |
| S1 | done | `scripts/_report_models.py`: the three validators and their enums, wired into `validate_report`; `VALID_DISPATCHER_BINDINGS` single-sourced in `scripts/_common.py`; `create_manage_report(launch=...)`; the CLI passes `launch` from `--data-file`, and `latest --json` now also returns the report body under `report`. |
| S2 | done | `skills/manage-meta-project/references/session-launch.md`; Phase 2 lists the quad; Phase 4 gains the relay precondition and the one-time model agreement; Phase 5 step 8 launches; Phase 6 names `launch` and the entry point (233 of 240 lines); manifest resource component. |
| S3 | done | Init skill: Phase 1 probes the session tools; Phase 2 has six dimensions and lists `quad`; Phase 4 item 5 records the capability and the choice. |
| S5 Tier 1 | done | System prompt rule 5, "Session Tools Monopoly" (both copies, mirrors synced); the dispatcher entry of the role catalog states the monopoly. |
| S4 | done 2026-12-07 | `tests/test_wave_s_relay.py` (34 tests, 28 red on HEAD); the `delivered` verb; `doctor` states binding, provider and recorded chats; `relay-handoff` provider row and `references/dispatcher-loop.md`; resource 20. Six mutants killed. |
| S6 | done 2026-12-07 | `skills/relaunch-team/`; passport (root and template) and README (EN, RU) lines; manifest skill component; skill count 12. Fresh-init admission precondition (§5, S6). |
| D10 | applied 2026-12-07 | `scenario.handoff_relay: enabled` on zc-main; `doctor`: relay enabled, dispatcher binding standalone. |
| D11 | applied 2026-12-08 (Step 162) | Three gated edits: `.agents/handoffs/**` Green in the live and the template `boundaries.md` (two resource mirrors synced), `.agents/handoffs/` in `.gitignore`. Spec `tests/test_wave_s_d11.py` (3 tests, red first). Committed by the Steward (`5fa531e`, `aa81b0d`) with the sanction rebound (`12826d4`); pushed with S7 in `dbbfed7`, CI green. |
| DIAG-2 | half closed 2026-12-07 | §3.7: `PostToolUseFailure` payload verified against the `CreateSession` id; `PreToolUse` open, hypothesis revision 2. |
| S7 | done 2026-12-07 (documentation), committed 2026-12-08 (`a0e4510`, `77c13e3`), pushed | ADR #26; one line each in `ground-meta-project` and `decommission-meta-project`; concurrency added to the Wave S weak-spot entry. `363911b` carried the four S7 tests without the text they lock; `652548c` dropped them; the lane returned as one commit. |
| S5 Tier 2 | next | The hook-level guard waits for the `PreToolUse` observation, which needs an owner action. |
| Live end-to-end run | done 2026-12-08 (Step 164) | Scratch repository `meta-project-live-probe` (ZCode project "123", installation `zc-live-probe`): init by the installed plugin 1.0.0-beta.5, quad materialized, dispatcher and dev-lead launched on `GLM-5.3-Flash$low` and activated on attempt 1, one packet relayed and answered. The manage report took three passes (first-deployment intake defect, paragraph below). |
| zc-main opt-in (`orchestrator-hosted`) | next | After the scratch run, on the owner's word (§9 rollout, D9): `set_orchestration`, the one-time role-to-model agreement, the quad launch. |
| First-deployment intake defect | fixed 2026-12-08 (Step 165), committed `134802f`, released in 1.0.0-beta.6 | Manage Phase 6 prescribes the repeat init run after the roster edit; five CLI tests pin the order, two contract tests lock the text; the canonical ignore block of init gains `.agents/handoffs/`. Waits for a Guardian acceptance record. |
| Stored role prompts | synced 2026-12-08 (Step 175) | Found in the review of the Wave U plan: all eight stored `.agents/team/*/system_prompt.md` lacked rule 5 (Session Tools Monopoly) and carried the old numbering, and nothing compared them with the template. A drift-lock contract in `tests/test_wave_s_contracts.py` (red on all eight, six teeth tests) and a mechanical sync closed the gap; the durable re-sync step is lane U3 of Wave U. |

**Super sessions (for the Guardian):**

- `tests/test_wave_s_reports.py` (26 tests) and `tests/test_wave_s_contracts.py` (15 tests when it was written; 27 before Step 165, 29 after) are new.
- Step 165 adds `tests/test_first_deployment_intake.py` (5 tests, a new module; green on HEAD because the engine it measures is unchanged) and two tests in `tests/test_wave_s_contracts.py`. The battery before the fix: 933 tests / 235 classes.
- `tests/test_sync_and_resources.py`: resource components 18 → 19, the count test renamed to `..._nineteen`, the new reference added to the references list.
- `tests/test_skills_and_templates_contracts.py`: the Phase 2 intro lock moved from 5 to 6 dimensions. The system-prompt rule numbers did not move: the new rule sits after "Parallel Subagent Delegation" so that rule 4 keeps its number.
- Battery before the wave: 843 tests / 216 classes.

**Two spec bugs, corrected after the S1 worker's report.** The worker disclosed two deviations it had made to satisfy the RED tests: it accepted a skipped launch role that still carried a session id, and treated a status sitting directly on `environment.capabilities` as an observed capability. Both traced back to the test fixtures (the capability was built without its `native_sessions` wrapper; the skipped case kept a session id). The fixtures were fixed, two adversarial cases were added, and the validators were tightened; in-memory mutants of the old leniencies are killed.

**Verification (integrated tree, 2026-12-07):** parallel battery 884 tests / 225 classes / 0 failures / 0 errors / 2 environment skips, 87 s, no tree mutation (843 before the wave, +41); pyflakes clean; 0 template drift; identity 0 errors; boundary gate 24 files conform. Acceptance of S1–S3 and S5 Tier 1: Guardian CLEAN PASS (Step 151), committed by the Steward (Step 152). Not yet done: the live end-to-end run in a scratch repository, and every other harness.

**Evening of 2026-12-07 (lanes S4 and S6, D10, DIAG-2 — Step 154).** Three things the plan did not know, each measured before it was written down: (1) `ListModels` lists plan rows that `CreateSession` refuses — `session-launch.md` now records `failed` and never substitutes; (2) an empty `changes[]` is admitted only after a fresh init report — `relaunch-team` re-certifies first; (3) the installed ZCode plugin (1.0.0-beta.3) denies Red-Zone edits outright, so D11 waits for the owner. The `delivered` verb is stricter than drafted (§3.6). Verification (integrated tree): parallel battery 926 tests / 232 classes / 0 failures / 0 errors / 2 environment skips, no tree mutation (884 before the evening, +42); pyflakes clean; 0 template drift; identity 0 errors; boundary gate 25 files conform. Still open after the evening: D11, the `PreToolUse` half of DIAG-2, S7, S5 Tier 2, and the live end-to-end run.

**Night of 2026-12-07 (lane S7, Step 159).** The Steward pushed lanes S4 and S6 with D10 (`96a8af7`, `6e6f424`, `ca1f9aa`) and the release commit of 1.0.0-beta.5 (`9302d4d`). ADR #26, one line each in `ground-meta-project` and `decommission-meta-project`, and the concurrency dependency in the weak-spot entry close the documentation of the wave. Verification (integrated tree): parallel battery 930 tests / 233 classes / 0 failures / 0 errors / 2 environment skips, no tree mutation (926 before the lane, +4); 0 template drift. Still open: D11, the `PreToolUse` half of DIAG-2 with S5 Tier 2, and the live end-to-end run.

**Early 2026-12-08 (lane S7 re-staged, Step 160).** The Steward's dogfood-skip fix for the distribution tree (`363911b`) staged the whole working copy of `tests/test_wave_s_contracts.py`, so it carried the four uncommitted S7 tests without the text they lock; `652548c` dropped the drafts, and both commits went up in one push (CI green on `652548c`). The lane is back in the working tree as one set: the four tests (the mirror test now carries the dogfood skip), ADR #26 with its `required_adrs` lock, the two skill lines with their mirrors, and the `launch`-section lines of both lifecycle skills in `architecture.md`. Verification: the module is red on a `652548c` copy (three phrase tests) and green on the tree (27 tests); the parallel battery on the working tree ran 930 tests / 233 classes / 0 failures / 0 errors / 2 environment skips; the same battery on a simulated distribution mirror (file list equal to `origin/main`, 133 files) ran 930 / 233 / 0 / 0 / 30 skips, both mirror tests skipped. Still open: Guardian acceptance and the Steward commit for S7, D11, the `PreToolUse` half of DIAG-2 with S5 Tier 2, and the live end-to-end run.

**Morning of 2026-12-08 (D11, Step 162).** The owner updated the installed ZCode plugin to 1.0.0-beta.5, and its gate now answers `ask` for Red-Zone and unmapped paths and `allow` for Yellow ones (one direct run of `hooks/dispatch.py`, six probe paths). D11 went through it: `.agents/handoffs/**` is Green in the live and the template `boundaries.md` (two resource mirrors synced), and `.agents/handoffs/` is ignored by this repository's `.gitignore`. The spec came first — `tests/test_wave_s_d11.py` (3 tests): red on HEAD (every boundaries file answered `black` for a packet path, and there was no ignore rule), green after the edits. Measured on the way: the init skill's prose lists `.agents/handoffs/` among its ignored paths, but its canonical `.gitignore` block in `references/scenarios.md` does not carry it; that line is an open owner decision. Verification (working tree): parallel battery 933 tests / 235 classes / 0 failures / 0 errors / 2 environment skips, no tree mutation (930 before the lane, +3); 0 template drift. Still open: the Steward's push of S7, Guardian acceptance and a sanctioned commit for D11 (Red-Zone paths), the init hygiene line, the `PreToolUse` half of DIAG-2 with S5 Tier 2, and the live end-to-end run.

**Midday of 2026-12-08 (D11 committed and pushed, Step 163).** The Steward committed D11 as specified (`5fa531e`: three Red-Zone edits, two resource mirrors, the spec; `aa81b0d`: records), rebound the red-zone sanction to the new push base (`12826d4`), and pushed S7 and D11 together (`dbbfed7` on origin/dev); CI is green on both workflows and the distribution branch is synced. `handoff_channel.py doctor` on zc-main: relay enabled, inbox writable, dispatcher binding `standalone` (source: default), no native session provider, no recorded chats. What remains in the wave is on the owner's word: the live end-to-end run in a scratch repository, the opt-in of this repository, and S5 Tier 2 behind the `PreToolUse` observation.

**Afternoon of 2026-12-08 (live end-to-end run, Step 164).** Scratch repository `meta-project-live-probe` next to this one, registered by the owner as ZCode project "123", installation `zc-live-probe`; scenario by the recommendations; two role chats on `account:zai-individual-coding-plan/GLM-5.3-Flash$low`, guardian and steward skipped. An operator chat on GLM-5.4 followed the installed plugin skills (1.0.0-beta.5) as a user would. Raw results: the init report carries `native_sessions: available` with the seven tool names and `dispatcher_binding: orchestrator-hosted`; the dispatcher chat `sess_b7fe034c-509b-48a8-9a63-3c0ccbac6b26` and the dev-lead chat `sess_1c3940d7-3979-4d33-8835-72c4d69e301c` both answered `ACTIVATED | <actor_id> | identity=0 errors | state=HEALTHY_REGISTERED` on attempt 1; manage report `manage-20261208T072843Z-bc2a8a05` records both in `launch.roles`; `doctor` states binding `orchestrator-hosted`, provider `zcode-session` and the recorded chats. One request to the dispatcher (fix the failing test) became packet `h-1924cc049b8b`, delivered into the dev-lead chat; the role changed `textutils.py` in three lines, left the test file untouched and answered `Ran 2 tests in 0.001s / OK`; the dispatcher reported the packet id, the verbatim result and the open items; the supervisor re-ran the tests and saw the same. The manage report took three passes: the first two were refused by the intake — once because the scaffold was uncommitted, twice because manage's own roster edit changes `AGENTS.md` after the init report (a first-deployment defect that no test covers; a fresh init run after the roster edit is the remedy). Host observations: a send from the root chat to a chat created by another chat was refused with `proto.sessionNotFound` until `OpenSession`; `ReadSession` in the summary view failed while `messages` worked. Not exercised: the Guardian step the dev-lead asked for (its chat was skipped), the opt-in of this repository, other harnesses.

**Late afternoon of 2026-12-08 (first-deployment intake defect, Step 165).** The owner agreed with the recommendation: the order lives in the manage skill and in a test, and the engine stays strict — teaching the intake to skip `AGENTS.md` would hide unrelated passport drift. Measured on the engine before anything was written: the manage intake compares every essential input except the registry by content fingerprint, so the roster edit of Phase 5 stales the init report, committed or not (`essential input changed since report: AGENTS.md`); the declared registry delta is still verified against the registry committed at the init report's commit, and an uncommitted scaffold refuses with `not found in the git tree at report commit`; a repeat init run after the roster edit admits the manage report, a repeat run before it does not. The fix: one sentence at the head of manage Phase 6 (re-run `init-meta-project` after the last passport edit, then create the manage report against that new `init_run_id`; never assemble the report by hand; a commit is the user's word), mirrored; `.agents/handoffs/` in the canonical ignore block of init's `references/scenarios.md`, mirrored — the gap D11 measured; Data Flow 4 of `architecture.md` names the repeat init run. Tests: `tests/test_first_deployment_intake.py` — five tests through the real CLI in a temporary repository, one per measured fact; two contracts in `tests/test_wave_s_contracts.py` (the Phase 6 sentence; the canonical block must carry every path the init prose names), both red before the edits. Mutant: with `AGENTS.md` removed from the essential inputs in a scratch copy, three of the five CLI tests go red. Verification (working tree): parallel battery 940 tests / 236 classes / 0 failures / 0 errors / 2 environment skips (933 before the fix, +7); contracts module 29 tests; on a simulated distribution mirror (135 files) 940 / 236 / 0 / 0 / 32 skips — the 30 of Step 160 plus the two dogfood-branch contracts of D11 — and the three Wave S modules there run 37 tests, 33 ok, 4 skipped, all four skips older dogfood contracts; 0 template drift; identity 0 errors; boundary gate 13 files conform. The Steward committed the set the same day (`134802f` skills and tests, `5bcb33a` records) and released it in 1.0.0-beta.6 (`e32b315`; dev pushed as `8ee0d16`). Still open: a Guardian acceptance record — the Steward committed on the owner's header, with the verdict as an unfilled placeholder. Correction of the same evening: this paragraph first said the opt-in of this repository would meet the same refusal until a release. That was wrong. The fix is skill text in this repository's own tree, and this repository's agents follow the repo copy; a release matters only for a project initialized from the installed plugin (the cache on zc-main still holds 1.0.0-beta.5). What does hold the opt-in back is older — the next paragraph. Not touched on purpose: the engine, and the actor id of the initializing operator — in the scratch repository the operator chat and the launched dev-lead chat share one id (a proposal for the owner, recorded in `weak_spots.md`).

**Evening of 2026-12-08 (stored role prompts, found in the review of the Wave U plan).** Lane S5 Tier 1 put rule 5 (Session Tools Monopoly) into the template and its resource copy and locked both with contracts, but did not sync the stored role prompts, and nothing checks them. All eight `.agents/team/*/system_prompt.md` (four roles, root and zc copies) carry thirteen rules where the template has fourteen; the numbering after rule 4 is one behind, and every other difference is a placeholder substitution or a role clause (measured rule by rule). A launch sends the stored file verbatim (`session-launch.md`, step 1) and manage generates a prompt only at materialization, so a chat launched here would carry no session-tools red line; the scratch run passed because its roles were materialized after Wave S. Earlier template changes were synced by hand (`7ebda56`, `c205aea`), so the gap is procedural: no step regenerates stored prompts when the template changes, and no test compares the two. Fix, on the owner's word: a dogfood contract that ties every stored prompt to the template's rules, then the mechanical sync of the eight files.

**Night of 2026-12-08 (stored role prompts synced, Step 175).** The Steward committed the records of three roles first (`8a8d267`, `3a08820`, `5eb5a4f`, `a4495b9`; pushed), so the fix started from a clean tree. The contract came first — `tests/test_wave_s_contracts.py` gained a drift lock: every stored `.agents/team/*/system_prompt.md` must carry every rule of `templates/team/system_prompt.md` with the template's number and order and keep every template word in order (a role may insert a clause of its own; `{{ROLE_ID}}` and `{{ACTOR_ID}}` match any one stored word), plus six tests that keep the lock's teeth (a dropped rule, shifted numbering, a changed word, a dropped continuation line, a dropped neighbour of a placeholder, and the passing case). Red on the tree: all eight prompts, «rules missing, renumbered or reordered». The sync was mechanical — rule 5 inserted after rule 4, the nine following rules renumbered, nothing else touched — and the dry run ahead of it showed one more defect: a hand-sync typo in `agent-quality-guardian-zc` («authoratively»), the kind of drift the lock exists for. One older test had pinned two rules by their stale numbers; its tokens now carry titles only. Verification: contracts module 36 tests; parallel battery 947 tests / 238 classes / 0 failures / 0 errors / 2 environment skips (940 before the step, +7); simulated distribution mirror (135 files) 947 / 238 / 0 / 0 / 33 skips — the dogfood contract skips there, the six teeth tests run; 0 template drift; identity 0 errors; boundary gate 14 files conform. Left as found: no step in manage re-syncs a stored prompt after a template edit — lane U3 of Wave U builds it (Wave U plan v9, §0.4); until then a template edit must be followed by a sync that keeps this lock green.
