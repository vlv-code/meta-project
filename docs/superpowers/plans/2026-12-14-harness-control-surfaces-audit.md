# Harness control surfaces audit: ZCode, Antigravity, Codex, Claude Code

**Date:** 2026-12-14
**Author:** agent-intake-dispatcher (zc-main), opened on the owner's direct instruction of the evening; the owner set the task for now and named it the real task on which `tune-meta-project` will later read how the work went
**Status:** v1.0 (2026-12-14) — opened by the owner's instruction; lanes under Assignment 6; the decisions come with lane H4
**Base:** dev @ `15860ae` (stage 2 of the post-wave cleanup committed by lane C14, its push pending the owner's word); plugin on zc-main 1.0.0-beta.7; ZCode Desktop 4.2.0 build `f472766a`

**Owner's task (2026-12-14, verbatim):**

> Посмотреть, какие теперь еще методы обращения к харнессу через агентов поддерживает zcode, antigravity, codex, claude code. и где мы можем так же реализовать автоматический режим. У нас же мульти харнессный воркфлоу. И хотелось бы не отсавать от актуального и поддерживать другие харнессы

**Goal:** an evidence-backed capability matrix of agent-driven harness control for the four harnesses, and a gap analysis with a phased proposal: where the framework can carry the automatic mode on each of them, at what cost and risk.

**Definitions:**
- *Agent-driven harness control* — a running agent, or a program acting for it, creating, steering, reading or interrupting other agent sessions, or injecting work into a running session. Carriers: native session tools, subagents, a headless CLI or SDK, an app-server or IPC protocol, channels or messaging sockets, hooks, MCP.
- *Automatic mode* — the framework's `orchestrator-hosted` binding: the intake dispatcher launches and drives role chats without a human relaying messages (ADR #26, ADR #27).
- *A lead* — a research claim that no role has verified against its source yet.

**Tech Stack:** Python 3.10+ standard library only; vendor documentation read on the web on 2026-12-14.

**Execution:** role team under `route`; the dispatcher's transient read-only assistants do the external research; work moves between roles by Handoff Packet; every executor opens and closes its own row with `scripts/record_step.py`. The lanes H2 and H3 are analysis without a framework change: they run no battery, their gates are the evidence rules below.

## Global Constraints

- Zero-dependency core: a proposal may add an external tool or SDK only as an explicit opt-in, never as a runtime dependency of the framework.
- Default Closed Tooling: the owner's task is the opt-in for reading vendor documentation in this Assignment; nothing is installed, no harness is started or driven.
- Evidence: every claim carries a source (vendor URL with access date and version, or a repository path) and one of three labels — DOCUMENTED, INFERRED, UNVERIFIED. A research report is a lead until lane H2 verifies it.
- Nothing is changed in the framework in this Assignment; no commit service before the owner has seen the result; pushes, tags and releases stay with the owner.
- No foreign-script fragments in user-facing text.

## 0. Summary

| Lane | Executor | Result |
| :--- | :--- | :--- |
| H1 | dispatcher, four transient read-only assistants in parallel | four sourced research reports, assembled under `docs/superpowers/research/2026-12-14-harness-control-surfaces/` |
| H2 | Guardian | the in-repo baseline per harness and the verification list of the four reports |
| H3 | dev lead | the gap analysis and the phased proposal per carrier, a decision table for the owner |
| H4 | dispatcher | the decision table to the owner; the follow-up Assignment(s) |

## 1. Lanes

| # | Lane | Executor | Deliverable | Gate |
| :--- | :--- | :--- | :--- | :--- |
| H1 | External research | dispatcher (transient assistants, read-only) | one report per harness: surfaces, caller, maturity, source; unattended feasibility; smallest integration | every claim labelled and sourced; the reports are leads |
| H2 | Baseline and verification | Guardian | `docs/superpowers/research/2026-12-14-harness-control-surfaces/verification.md`: (a) what each harness gets from the framework today — hooks, native session control, delivery timing, limits recorded in `weak_spots.md` — from code and docs; (b) for each report, the key claims checked against their source: VERIFIED, CONTRADICTED or UNVERIFIED, with what was seen | every cell of (a) names its evidence path; every CONTRADICTED claim names the source that contradicts it |
| H3 | Gap analysis and proposal | dev lead | `docs/superpowers/plans/2026-12-14-harness-automatic-mode-proposal.md`: per harness the carrier that can carry the automatic mode, what the framework needs (provider interface, guard, prompts, manifests, installer), risks, cost, a phase order, and a decision table for the owner | every row names its evidence (H1 report or H2 baseline); one Decision-RTL per proposed carrier (Goal, Affected North Stars, Rationale, Risks and Trade-offs, Verification Result and Impact) |
| H4 | Owner decision | dispatcher | the decision table presented to the owner; the follow-up Assignment(s) opened on the owner's word | the owner's word per carrier |

## 2. Verification plan

- H1: the four reports exist, each with a sources section; the README of the dossier records the observed cost.
- H2 and H3: the evidence rules above; the dispatcher checks that every CONTRADICTED claim is reflected in H3 (a proposal may not rest on a contradicted claim).
- Close-out: the owner decides per carrier; the decisions are recorded in the ledger.

## 3. Evidence for the tune session

- The dispatcher's routing rows of this Assignment record friction as FACT or HYPOTHESIS while it happens.
- The first inventory — the friction of Assignment 5 (Steps 255 to 281) — travels to the Guardian with the first packet and is held for the tune session; nothing in it is a verdict.
- Cost block of H1 as observed: four assistants, 174 tool uses, about 7.25 million subagent tokens, about 10 minutes of wall time in parallel.

## 4. Out of scope

- Any implementation of a carrier; any framework change; a release.
- The cost measurement of `chain` against `route` (Wave U plan, section 6) — a separate task of the owner's schedule.

## Appendix A. Dispatcher findings for the tune session — primary diagnostics, leads and not verdicts

The friction of Assignment 5 (Steps 255 to 281) and of the intake of this task, as the dispatcher saw it on 2026-12-14. Lane H2 marks each item FACT or HYPOTHESIS and adds what is missing. `tune-meta-project` is the owner's session: this appendix holds material and proposes nothing.

- **F1. Plan against guard.** Plan C10 of the cleanup named the Guardian for the ledger header; the installed guard admits a write tool on `tasks.md` to the dispatcher only (direct runs, Step 271), so the dispatcher wrote it (Step 272). Lead: a plan was drafted without the guard matrix of the released plugin.
- **F2. Packet scope against the closing steps of a role.** The C11 packet excluded the knowledge slices, so the dev lead could not close its own rule-6 steps A and B; they were re-routed inside the C13 and C12 packet (Steps 277, 279). Lead: a packet scope must never cut off the closing steps of its executor.
- **F3. Lane order.** C12 before C13 would have written CRLF pointers again; the dispatcher reordered them (Step 277). Lead: the lane table missed a dependency between two lanes of one executor.
- **F4. An advisory turned real inside the Assignment.** The Memory Advisory was empty at drafting and real once Assignment 4 closed; the owner added the lane ad hoc (Step 276). Lead: plan evidence carries a time stamp; closing an Assignment changes the ledger shape.
- **F5. Zone wording against boundaries.** The dispatcher probed `scripts/record_step.py` as a Red Zone path; `boundaries.md` maps `scripts/**` Yellow (Step 271, re-probe). Lead (HYPOTHESIS): the zone summary of a role prompt is not derived from `boundaries.md`.
- **F6. Shell quoting.** Three heredoc commands ended with a bash quote error after the work had run (the Step 259 era, Steps 272, 277), and one long command was cut in the middle at Step 283 (the packets were not stored, nothing else was lost); harmless, but an exit code 2 on a successful command can hide a real failure. Lead: no single-command store-and-route helper; the dispatcher composes send and record by hand.
- **F7. Live guard on synthetic text.** A probe batch carrying the no-verify literal and an inert echo carrying the force-push literal were denied (`observations.md`, runtime row of 2026-12-14); the model received no reason. Lead: the deny reason should reach the model.
- **F8. Parallel writers in one tree.** The compaction and the record rows of the dispatcher landed inside two battery windows of the dev lead, rc=3 twice (Step 275; the two-roles entry of `weak_spots.md`). Lead: no rule protects a battery window; the write guard cannot tell writers apart.
- **F9. Batteries duplicated.** The dispatcher ran the full battery twice per acceptance gate (six runs between Step 274 and Step 280) to get the exit code and the summary lines; the dev lead three runs in C11. Lead: one run with captured output suffices — a cost the tune session can count.
- **F10. Row time is open time.** A closed row keeps the timestamp of its opening (Step 273 shows 20:05, closed 20:13), so the dispatcher verified durations through file mtimes. Lead: the closure time lives outside the row.
- **F11. Two sources of truth in the dogfood repository.** Hooks come from the released plugin while skills come from the working tree; the false `PARTIAL_CORRUPTED` banner lived from commit `0c74c69` to the plugin update (`observations.md`; the Step 162 entry of `weak_spots.md`). Lead: structural, to be decided on purpose.
- **F12. Knowledge slices lag by hours.** `weak_spots.md` line 56 still names `scripts/_report_intake.py` as a CRLF writer after lane C13 fixed it, and its CRLF hook hypothesis is answered by Step 276 (30 CRLF lines in the installed hook, and it runs). Lead: closing a lane triggers no slice refresh.
- **F13. Context noise per turn.** A failing MCP server (telegram) and repeated notices about deferred tools reappear in the dispatcher session. Lead (HYPOTHESIS): host-level noise costs context in every role chat.
- **F14. A decision held open for hours.** The relaunch question stayed open although one resumed chat had already shown the answer; the Guardian banner closed it (Steps 273, 274). Lead: pose an owner decision together with the observation that decides it.
- **F15. What held.** Eleven packets through the route loop, the guard live under 1.0.0-beta.7, RED replays confirm TDD-First (C11, C13), the release chain green the first time, seven commits through the new pre-commit hook without a bypass.
- **F16. The intake of this task.** The dispatcher read the owner instruction twice wrongly (as later, after the tune session; as wait for the commit service) and the owner corrected it twice. Lead: on an owner message that names a task and says now, confirm the reading of *when* in one line before sequencing.
- **F17. Delegation cost of H1.** Four assistants, 174 tool uses, about 7.25 million subagent tokens, about 10 minutes; the Codex and ZCode assistants spent 3.6 and 2.4 million tokens on 74 and 68 tool uses. Lead: the token cost of an open-ended web research prompt is not bounded by the dispatcher — a narrower question list per harness is the lever to test.
