# Architecture Decision Records and Lessons Learned (Canonical English Reference)

This document provides the canonical English summary of core architectural decisions (ADRs) and key lessons learned from production incidents across the Meta-Project ecosystem.

For the full chronological history, historical proposals, Russian notes, and detailed audit trails, refer to the provenance document: [`docs/decisions_and_roadmap.md`](decisions_and_roadmap.md).

---

## 1. Core Architectural Decisions (ADR #14–#23, ADR #25, ADR #26, ADR #27, ADR #28)

> Numbering note: **ADR #24 does not exist** — the number was skipped and never used; the numbering jumps from #23 straight to #25. ADR #25–#28 live in this canonical English document; their Russian narrative context stays in the provenance document.
### ADR #14: Unified Stdlib Core and Thin Harness Adapters
- **Context:** Maintaining separate repositories or writing disparate boundary checks for each agent harness (Claude Code, Cursor, Codex, Gemini CLI) leads to policy drift and security loopholes.
- **Decision:** All core policy enforcement, boundary gate classification (`classify_path`), repository inspection, and template validation are implemented in a single Zero-Dependency Python 3.10+ standard library core (`scripts/check_boundaries.py`, `scripts/inspect_meta_project.py`). External harnesses interact through thin, non-intrusive adapters (`hooks/` and plugin manifests) that translate harness events to the core.

### ADR #15: Read Permissions vs Write Restrictions (Red Zone Asymmetry)
- **Context:** Treating Red Zone paths as blanket-denied for all operations blinds models from reading essential schemas, policies (`boundaries.md`), licenses, and tests (`test_integrity.py`), provoking hallucinations and circular deadlocks under read gates.
- **Decision:** Boundary Gate restricts **mutating operations** (`Write`, `Edit`, delete, git commit) on Red Zone files without explicit maintainer approval. Read-only operations (`read_file`, `view`, `grep`, `glob`, `search`) bypass the boundary gate immediately, ensuring models possess accurate context while keeping mutation strictly protected.

### ADR #16: Decision Rationale & Tracing Link (Decision-RTL)
- **Context:** Micro-edits across sessions can subtly erode fundamental architectural invariants (North Stars) without triggering boundary alerts. Requiring bureaucratic ADRs for routine bugfixes creates excessive friction.
- **Decision:** The Decision-RTL protocol applies **strictly to architecturally significant changes**: modifications to project scope, North Stars, external dependencies, or component contracts. It mandates a concise 5-field record:
  - `Goal:` Technical or architectural problem addressed.
  - `Affected North Stars:` Project invariants impacted.
  - `Rationale:` Why this solution was chosen over alternatives.
  - `Risks & Trade-offs:` Compromises or constraints introduced.
  - `Verification Result & Impact:` Verified empirical outcome and test evidence.

### ADR #17: Safe Git Pre-Commit Hook Chain Execution
- **Context:** Naive installation of pre-commit hooks (`--install-hook`) completely overwrote existing developer hooks (linters, formatters, test triggers).
- **Decision:** The installer never overwrites `.git/hooks/pre-commit`. It appends the boundary gate check using chained execution (`|| exit 1`), preserving pre-existing developer workflows with safe idempotency guards.

### ADR #18: Default Closed Tooling and Explicit Opt-In
- **Context:** Relying on external third-party tools by default compromises the Zero-Dependency Core invariant, while a dogmatic ban prevents legitimate use of battle-tested utilities (Gitleaks, specialized linters).
- **Decision:** The ecosystem operates in a **Default Closed** posture: core tools run strictly on Python 3.10+ stdlib and Git. Third-party tools are permitted only when explicitly declared (opt-in) in repository specification (`AGENTS.md`) or directly requested by the operator. Liability for external tool failures rests with the target project/operator.

### ADR #19: Micro-Repository Scale, Tier 0 Duo & Adversarial TDD
- **Context:** Deploying multi-role agent teams (Trio or Granular) on small repositories (<3–5k LOC) creates human-handoff fatigue and bureaucratic overhead. However, unconstrained solo agents eliminate objective quality oversight.
- **Decision:** For compact projects, Meta-Project formalizes **Tier 0 (Micro)**:
  - **Solo:** Single agent under deterministic boundary gates.
  - **Tier 0 Duo:** `Developer` (implementation) ➔ `Inspector/Guardian` (combined independent test verification and git commit).
  In addition, TDD mandates an **Adversarial Testing Invariant**: agents must write negative/boundary checks, confirm failure (RED), and verify non-trivial behavior before transition to GREEN. TDD-First has since become a North Star of its own (ADR #28, landed Step 251 `fa13821`): implementation work starts from a failing test, and the invariant above stands unchanged.

### ADR #20: Scenario Agreement and Formal Hand-off Reports
- **Context:** The handoff between initial inspection (`init-meta-project`) and team orchestration (`manage-meta-project`) previously relied on informal prompt text, risking state loss across sessions.
- **Decision:** Initialization operates in Phase 1 under **Survey-First Zero-Write**, agreeing on the adaptation scenario (`greenfield`, `brownfield_adopt`, `reinit_repair`, `multi_harness_join`) with the user before writing files. Results are recorded in standardized JSON reports (`.agents/reports/<installation_id>/init/<run_id>.json`). Orchestration (`manage-meta-project`) validates this report in Phase 0 (fail-closed if missing or stale).

### ADR #21: Managed Update & Component Contracts
- **Context:** Updating an installed agent environment required explicit release tags, lacked a formal component manifest, and risked clobbering local repo adaptations.
- **Decision:**
  - **SHA Pinning:** The update engine resolves any ref to an exact commit SHA and materializes components from upstream git or an integral offline cache. Releases are a convenience layer, not a prerequisite.
  - **Manifest vs Lock:** Canonical manifest (`templates/release_manifest.json`) defines all available components and dependencies. The local lock (`.agents/framework-lock.json`) tracks installed components and hashes.
  - **Preservation:** User adaptations marked with `local_repo_data:TAG` markers are preserved across updates.

### ADR #22: Shared Helpers Module via Manifest Requires
- **Context:** Code duplication across CLI scripts led to docstring drift, duplicated error envelope logic, and synchronized patching overhead.
- **Decision:** Common stdlib primitives (`_error_envelope`, `_utc_now_iso`, safe subprocess, file locking) are consolidated into a single component `scripts/_common.py`. Delivery is enforced through the manifest `requires: ["scripts/_common.py"]` dependency graph, eliminating drift while preserving clean standalone CLI execution.

### ADR #23: Derived Distribution Branch Model
- **Context:** Maintaining separate repositories for core framework and distribution created synchronization lag. Direct merges between development and distribution trees risked leaking development dogfooding (`.agents/`) into release branches.
- **Decision:** `dev` is the sole source of truth; `main` is a derived distribution branch mirrored automatically via `.github/workflows/sync-dist.yml` and `scripts/sync_dist_branch.py`. Distribution paths exclude `.agents/**`, internal plans, and development scratchpads. Divergent git history is intentional; metric of health is an empty content diff for distributed files.

### ADR #25: Role Duty Deconfliction & Cross-Harness Alignment
- **Context:** Multi-role deployments on complex or multi-harness repositories suffered from trigger collisions, redundant role invocations, and asymmetric role distribution across installations.
- **Decision:** `manage_reports.py` and `manage-meta-project` implement proactive duty deconfliction: detecting overlapping triggers and responsibilities between proposed and active roles. `inspect_meta_project.py` flags cross-harness installation asymmetries to ensure unified role governance.

### ADR #26: Native Session Orchestration
- **Context:** On harnesses whose agent can create and drive other chats (the ZCode native session tools), the user still carried every Handoff Packet between role chats by hand, and the intake dispatcher had no runtime to drive a team with. The surface is young: a created chat inherits the permission mode of its creator, authority is textual, and a created chat can itself create chats.
- **Decision:** Automatic mode is an opt-in recorded twice: the init report recommends `orchestrator-hosted` only after the session tools were observed in the init session, and manage writes the binding on the installation. One launch algorithm serves three callers (`manage-meta-project/references/session-launch.md`): the agent running manage creates every role chat, the role proves its identity with an `ACTIVATED | <actor_id> | ...` verdict line, and the outcome is recorded in the manage report's `launch` section; model defaults are data in that report, never rules in the registry. `relay-handoff` gains the sender-side provider `zcode-session` and one dispatcher loop (`references/dispatcher-loop.md`): a packet is sent before it is delivered, and only its sender, on an `orchestrator-hosted` installation, marks it delivered. Session tools belong to the intake dispatcher and to the deployment flows — a red line in the role system prompt (Tier 1); the hook-level guard (Tier 2) waits until the `PreToolUse` payload is observed in a hook process. `relaunch-team` recreates only the chats recorded in `launch.roles`, never by title. Manual mode is unchanged, the registry schema stays 1.1.0, and the packet format is unchanged.

### ADR #27: Interaction Topologies: `route` and `chain`
- **Context:** ADR #26 gave automatic mode one dispatcher loop: every Handoff Packet between role chats is relayed by the intake dispatcher. That loop is observable but slow and token-heavy (two dispatcher turns per hop), and a team that prefers speed had no way to trade observability for autonomy. Two prerequisites were facts before the design could be enforced: the `PreToolUse` payload of a launched chat carries the calling chat's id (DIAG-2, observed live on 2026-12-12), and the session-tools red line of the role prompt needed a hook behind it.
- **Decision:** Automatic mode has two interaction topologies for the hops between role chats, chosen once at init with a mandatory cost disclosure — `route` is slow and token-heavy, `chain` is fast, less controllable and cheaper (owner decision U1) — and recorded per installation (`orchestration.interaction_mode`; absent means `route`; `chain` runs only under `orchestrator-hosted` with `handoff_relay: enabled` and otherwise resolves to `route` with a note). Intake and egress are identical in both: the dispatcher owns all user-facing I/O and cross-checks the final report against the confirmed plan, routing `rework` to the responsible role. The mode of a task is the `mode:` line of its Assignment row in `tasks.md`, written and changed by the intake dispatcher alone (owner decision of 2026-12-10); the dispatcher's first packet repeats it, and a task without an Assignment falls back to that packet, then to the installation's mode. Under `chain`, recorded roster peers exchange packets directly (`roster` of session ids equal to the launch record, `attempt` accounting with 3 fix rounds per verdict — owner decision U3 — `OpenSession` before the first send, a sender-side `WaitSessions`), a `needs_attention` state bypasses the recovery ladder, and the ladder itself (ping ×3, forced ground, variant C — owner decision U7) is run by the dispatcher only. Guards: Tier 1 is the text of the role prompt (rule 5 mode-qualified; rule 15 reads the mode and never assumes it); Tier 2 is the hook — for a chat the latest manage report records as a launched role chat, `hooks/dispatch.py` reads the mode of the task in the order line, first packet, installation, denies every session tool under `route`, admits exactly four under `chain` to roster peers and to the dispatcher's chat, and denies a hand write of the ledger (`record_step.py` alone writes it). Manual mode is unchanged, the registry schema stays 1.1.0, and the packet format gains additive keys only.
- **Decision-RTL:**
  - `Goal:` two routing topologies for automatic mode — dispatcher-as-router and dispatcher-at-the-edges — chosen once at init with an explicit cost disclosure, so a team can trade observability for chain autonomy without a new framework.
  - `Affected North Stars:` Default Closed Tooling (opt-in, capability-gated, absent = `route` = the behaviour of ADR #26); Default Deny Boundaries (chain peer sends bounded to recorded roster ids; Red Zone human-gated in both modes); No Context Bloat (one reference file for the chain protocol); Circuit Breaker (a loop budget and escalation in both modes); Structural Canonicity (additive schemas, RED-first contracts, inventory locks); Evidence-First (built on the S0 probe and the DIAG-2 observation).
  - `Rationale:` ADR #26 is reused wholesale (sessions, launch, store, guards, provider) and gains addressing and loop accounting only; shared intake and egress mean one dispatcher protocol and two routing modes. Alternatives: a per-task mode asked at every intake (friction) — a hybrid suggestion only on an obvious mismatch was chosen instead (owner decision U4); a standing third "mixed" mode — rejected.
  - `Risks & Trade-offs:` chain mode loses live observability (the packet store is the trail); stall detection covers a role's own sends, while foreign-role liveness and stage-boundary audits stay user-driven (owner decision U6); two modes to document and test; a task without an open Assignment takes its mode from a packet file the chat itself can write (`weak_spots.md`, the Wave U tail entry).
  - `Verification Result & Impact:` lanes U1–U7 landed RED-first on the development tree; the contracts sit in `tests/test_wave_u_*`, `tests/test_ledger_assignments.py` and `tests/test_hooks.py`. The live acceptance (Q1–Q5), the two-mode cost measurement and the rerun through an installed plugin are not done: they stay on the owner's schedule, and `chain` stays off live installations until then.

### ADR #28: TDD-First North Star (RED Before GREEN)
- **Context:** Waves S and U already worked adversarial RED-first — every lane that changed code or a template wrote negative checks and confirmed failure before the implementation — but the passport carried TDD only as the conditional Adversarial Testing Invariant ("When applying TDD ..."), so implementation work could start from code and the invariant rode along only when TDD happened to be applied. Owner decision Q8 of 2026-12-07 ("let us try it") and the separate confirmation of 2026-12-14 (Wave U entry condition E4, Step 250) made the practice itself a principle; the Decision-RTL is on record in the Step 251 row of `.agents/project_knowledge/tasks.md`.
- **Decision:** TDD-First joins the North Stars of section 1 of every passport copy (root, template, the init resource and its mirror), word for word, immediately before the unchanged Adversarial Testing Invariant: implementation work starts from a failing test — the contract is written RED before implementation code exists, adversarial cases ride the same phase, and GREEN is reached only by making the test pass; no implementation lands without a test that failed first. Docs-only and records work are exempt where no testable contract exists. The four copies stay in parity through `scripts/sync_templates.py`, and the bullet is word-locked in `tests/test_wave_u_contracts.py` (RED on the pre-amendment copies, GREEN after the edit and the sync).
- **Decision-RTL:**
  - `Goal:` Make TDD-First a North Star of the framework passport — implementation work starts from a failing test (the contract RED before implementation code exists, adversarial cases in the same phase, GREEN only by making the test pass), docs-only and records work exempt where no testable contract exists; the conditional Adversarial Testing Invariant stays unchanged right after the new bullet.
  - `Affected North Stars:` the North Stars list of section 1 grows by one bullet (No Context Bloat: the root passport gains one line); Structural Canonicity and Validation — the four copies stay in parity through `scripts/sync_templates.py` and the bullet is word-locked; the Adversarial Testing Invariant keeps its wording and its place; the Decision-RTL protocol of section 6 is applied as this record.
  - `Rationale:` owner decision Q8 of 2026-12-07 ("let us try it") and the separate confirmation of 2026-12-14, entry condition E4 of the Wave U plan — Waves S and U already worked adversarial RED-first, so the North Star costs nothing extra in practice and removes the conditional reading; the template carries the bullet too, so a new project inherits it.
  - `Risks & Trade-offs:` the boundary of the exemption (where no testable contract exists) is a judgement of the agent, and that RED truly came first is a process fact no hook can verify; every new project inherits the North Star through the template while the init question and the `tdd` scenario key of owner decision Q6 are not built — a follow-up lane; the narrative docs described the list without TDD-First until this entry and the docs tail of lane C3 (the philosophy note, the ADR #19 lesson, the E4 line of the Wave U plan, the CHANGELOG entry).
  - `Verification Result & Impact:` the bullet stands word for word in the four copies, the line right before the unchanged Adversarial Testing Invariant, one added line per copy against HEAD, landed at Step 251 (`fa13821`); the word lock was RED on the pre-amendment copies on the working tree and on a git archive export of `2729c6a` and GREEN after the edit and the sync, with 10 of 10 mutants killed in scratch; sync drift 0 with and without prompts; battery 1413 tests in 299 classes, 0 failures, 0 errors, 2 skipped; pyflakes clean, identity 0 errors, boundary gate exit 0.

---

## 2. Key Lessons Learned from Real-World Incidents

### A. Polyglot Monorepo Incident (§5)
- **Problem:** Deploying 5 narrow agent roles without a dispatcher led to human-routing fatigue; developers dumped all tasks into a single chat. Concurrently, lack of UI/UX competencies caused backend workers to write C++ luminance algorithms for web themes, while speculative fix loops created cascading regressions.
- **Lessons & Safeguards:**
  1. **Mandatory Intake Dispatcher:** When deploying >2 roles, an intake dispatcher (`agent-intake-dispatcher`) is mandatory to route tasks and shield operators from routing fatigue.
  2. **Zero Unmapped Dirs Rule:** Every top-level repository directory must map to Green, Yellow, or Red zone in `boundaries.md`; unmapped directories trigger fail-closed Default Deny.
  3. **Semantic Circuit Breaker:** Repeated failed attempts to fix a defect or new regressions in adjacent code require an immediate coding halt, zoom-out, and full data-flow tracing (`UI ➔ API ➔ Storage ➔ Client`).
  4. **Opportunistic Meta-Knowledge Refresh:** Agents must actively record newly discovered risks, quirks, and architectural flows in `.agents/project_knowledge/` rather than treating sessions as ephemeral.

### B. External Audit `38deed9` (§8)
- **Problem:** External security audit revealed that PR boundary checks could be bypassed if the PR touched policy files in the same branch, `manage --action create` bypassed intake validation, and git path parsers misbehaved on non-ASCII or quoted paths.
- **Lessons & Safeguards:**
  1. **Trusted Base SHA in CI:** CI must evaluate PR diffs and policies against the trusted target base commit (`github.base_ref` / `github.event.before`), preventing PR branches from relaxing boundary rules.
  2. **Multi-Harness Identity Enums:** Strict verification of actor identity (`<project>::<harness>::<installation>::<role>`) preventing spoofed credentials.
  3. **NUL-Delimited Path Parsing:** Git commands must use `-z` flags (`git ls-files -z`, `git diff -z`) to safely handle spaces, tabs, and non-ASCII characters without fragile quote stripping.

### C. Split-Runtime Silent-Failure Incident (§10)
- **Problem:** In a split runtime (local repository + remote build container), a packaging failure was masked by three layers of error absorption (`stdout/stderr` piped, swallowed in internal catch-all, missing failure branch in caller) and pre-filled placeholder files. An agent spent 10 turns chasing false hypotheses due to Action Bias and code-first confirmation bias, and laundered speculative guesses into facts via `tasks.md` and context compaction.
- **Lessons & Safeguards:**
  1. **Evidence-First Triage:** All unverified diagnoses must be labeled `HYPOTHESIS`. Fixes require a 1-step discriminator probe before touching code, enforced via `scripts/triage_incident.py` and `skills/triage-incident/`.
  2. **Two-Phase Tasks Registry:** Tasks in `tasks.md` distinguish `- [?] PROBE` (with mandatory `evidence:`) from `- [ ] FIX`, preventing speculative hypotheses from laundering into facts.
  3. **Fallback-Masking Audits:** Flow tracing must specifically audit error paths: `exit/stderr ➔ catch ➔ fallback/pre-fill ➔ verification log`.

---

## 3. Roadmap Pointer

This document is a canonical English summary of the ADRs and incident lessons; it deliberately does not carry the full roadmap. The wave roadmap (the landed lanes and the wave plan) lives in the provenance document [`docs/decisions_and_roadmap.md`](decisions_and_roadmap.md), section 11, written in Russian; the historical narrative sections of that document (its sections 1–6 and 8–10) are dated records kept in Russian only. Some plan links inside the provenance document point to `docs/superpowers/**` working documents that exist on the `dev` branch only.
