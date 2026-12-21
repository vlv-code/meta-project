# Layering — the W11 classification reference and transfer register

Durable register of Assignment 55 (W11 «слои без физического разделения»), branch `w11-layers`, 2026-12-21. Ruling sources: the implementation routing packet `h-63bd1cc17747` (the Q1–Q15 adjudications + the F1 extension rejected engine-only) and the follow-up packet `h-e3816aa23f1f` (the three confirmations). Assembled from the scoping report `h-c29c9b946130` (§1–§2, §5–§6), the addendum report `h-54274b3dbd18` (§2–§4) and the implementation report `h-30ca0ace9f46`. **The layer column of the classification table below is drift-pinned to `templates/release_manifest.json` by `tests/test_layer_boundaries.py::TestRegisterDocDrift` — this doc and the manifest can never disagree.**

## 1. The auditor's tree (the owner's reference, 2026-12-21)

```
meta-project/
├── Core
│   ├── Knowledge
│   ├── Boundaries
│   ├── Ledger
│   └── Privacy
├── Runtime
│   ├── Roles
│   ├── Dispatcher
│   ├── Handoff
│   └── Matrix
└── Adapters
    ├── Antigravity
    ├── ZCode
    ├── Codex
    └── ...
```

The owner's word (2026-12-21, verbatim): «С твоим отказом от физического разделения согласен. Пока достаточно такой архитектуры:» + the tree above + «Даже физически перемещать все файлы сразу необязательно. Начал бы с классификации компонентов и автоматического контроля зависимостей.» The wave proceeded on the owner's go word of the same date («даелй, только го в отдельную ветку пока») — classification and automatic dependency control first, physical transfer not mandatory, the register prepared for the later path replacement.

The direction the tree locks: **adapter ➔ runtime ➔ core** (every reverse forbidden).

## 2. Classification — all 69 components

Axes: **layer** = the directionality axis — the manifest's `layer` field, the one machine-readable source (additive, absent passes for old manifests, no schema_version bump); **sub-area** = the tree's domain map — logical only, no physical moves required, living in this doc (Q10: the manifest carries `layer` ONLY; an `area` field stays a later additive option if the owner wants it).

| # | component | layer | sub-area | notes |
|---|---|---|---|---|
| 1 | `scripts/_common.py` | mixed | — | Q7 interim; content families: cross-cutting helpers (no Core sub-area home), scenario tables (Roles), host detection (adapter content — P1/P2 below); per-content labels land as the transfers move |
| 2 | `scripts/check_boundaries.py` | core | Boundaries | zone-gate mechanics |
| 3 | `scripts/verify_identity.py` | runtime | Roles | registry identity, admission, orchestration resolution; consumes the P2 detection — the Q4 edge, grandfathered |
| 4 | `scripts/_inspect_classifier.py` | mixed | — | runtime ladder (inspect domain) + the P4/P5 adapter content; interim |
| 5 | `scripts/inspect_meta_project.py` | runtime | Reports* | Q11 provisional (no home in the drawn tree); spans the Knowledge/Boundaries/Roles inspection; the facade for the detection symbols |
| 6 | `scripts/_report_models.py` | runtime | Reports* | Q11 provisional |
| 7 | `scripts/_report_intake.py` | runtime | Reports* | Q11 provisional; the mutual lazy cycle with verify_identity is same-domain |
| 8 | `scripts/manage_reports.py` | runtime | Reports* | Q11 provisional |
| 9 | `scripts/record_obs.py` | core | Ledger | the ledger-FILE writer |
| 10 | `scripts/compact_memory.py` | core | Ledger | the F1 engine flip (D1 below) |
| 11 | `scripts/sync_templates.py` | mixed | — | cross-domain template machinery; interim |
| 12 | `scripts/_update_bundle.py` | runtime | — | Q12 — the update engine has no home in the tree |
| 13 | `scripts/_update_merge.py` | runtime | — | Q12 |
| 14 | `scripts/update_meta_project.py` | runtime | — | Q12 |
| 15 | `scripts/triage_incident.py` | core | Ledger | the F1 engine flip (D1) |
| 16 | `scripts/record_step.py` | core | Ledger | the F1 engine flip (D1); its record_step ➔ verify_identity edge is grandfathered in the check |
| 17 | `scripts/handoff_channel.py` | mixed | Handoff | Q6 — stays mixed until the relay engine splits from the carriers; the carrier surface is the later Adapters extraction (D2) |
| 18 | `scripts/_privacy.py` | core | Privacy | the leaf (D3 — checked clean) |
| 19 | `scripts/check_privacy.py` | core | Privacy | the leaf |
| 20 | `hooks/dispatch.py` | adapter | Adapters/Common | Q14 — the cross-harness guards (seven payload formats) |
| 21 | `hooks/install.py` | adapter | Adapters/Common | Q14 |
| 22 | `hooks/hooks.json` | adapter | Adapters/Antigravity | the root event-config manifest |
| 23 | `hooks/README.md` | adapter | Adapters/Common | Q14 |
| 24 | `skills/init-meta-project/SKILL.md` | runtime | spans | scaffolds the Core×4 sub-areas + the Roles scenarios |
| 25 | `skills/init-meta-project/resources/observations.md` | core | Ledger | |
| 26 | `skills/init-meta-project/resources/boundaries.md` | core | Boundaries | |
| 27 | `skills/init-meta-project/resources/weak_spots.md` | core | Knowledge | |
| 28 | `skills/init-meta-project/resources/architecture.md` | core | Knowledge | |
| 29 | `skills/init-meta-project/resources/tasks.md` | core | Ledger | |
| 30 | `skills/init-meta-project/resources/AGENTS.md` | core | Knowledge | |
| 31 | `skills/init-meta-project/resources/record-observation-SKILL.md` | runtime | Ledger | the F1 extension REJECTED — procedures are runtime by nature; the D5 mismatch |
| 32 | `skills/init-meta-project/resources/sync-architecture-SKILL.md` | runtime | Knowledge | the D5 mismatch |
| 33 | `skills/init-meta-project/resources/ground-meta-project-SKILL.md` | runtime | Knowledge | the D5 mismatch |
| 34 | `skills/init-meta-project/references/scenarios.md` | runtime | Roles | |
| 35 | `skills/manage-meta-project/SKILL.md` | runtime | Roles | |
| 36 | `skills/manage-meta-project/resources/profile.md` | runtime | Roles | |
| 37 | `skills/manage-meta-project/resources/notes.md` | runtime | Roles | |
| 38 | `skills/manage-meta-project/resources/system_prompt.md` | mixed | Roles | the carrier surface inside a runtime procedure; the flagged pair with 65 |
| 39 | `skills/manage-meta-project/references/competencies.md` | runtime | Roles | |
| 40 | `skills/manage-meta-project/references/session-launch.md` | mixed | Roles | runtime procedure + carrier launch content; flagged |
| 41 | `skills/record-observation/SKILL.md` | runtime | Ledger | the F1 extension REJECTED; the D5 mismatch |
| 42 | `skills/sync-architecture/SKILL.md` | runtime | Knowledge | the D5 mismatch |
| 43 | `skills/ground-meta-project/SKILL.md` | runtime | Knowledge | the D5 mismatch |
| 44 | `skills/update-meta-project/SKILL.md` | runtime | — | Q12 |
| 45 | `skills/update-meta-project/references/troubleshooting.md` | runtime | — | Q12 |
| 46 | `skills/decommission-meta-project/SKILL.md` | runtime | Roles | |
| 47 | `skills/scan-meta-project/SKILL.md` | runtime | spans | the Boundaries+Knowledge integrity audit |
| 48 | `skills/tune-meta-project/SKILL.md` | runtime | Roles | |
| 49 | `skills/triage-incident/SKILL.md` | runtime | Ledger | the F1 extension REJECTED; the D5 mismatch |
| 50 | `skills/relay-handoff/SKILL.md` | runtime | Handoff | |
| 51 | `skills/relay-handoff/references/channel-protocol.md` | runtime | Handoff | the F2 flip (D2) — carrier-protocol content |
| 52 | `skills/relay-handoff/references/dispatcher-loop.md` | runtime | Handoff | the F2 flip; Q13 ruled Handoff — the matrix-store citation is a cross-reference, not a home |
| 53 | `skills/relay-handoff/references/chain-protocol.md` | runtime | Handoff | the F2 flip (D2) |
| 54 | `skills/relaunch-team/SKILL.md` | runtime | Roles | |
| 55 | `templates/AGENTS.md` | core | Knowledge | |
| 56 | `templates/global/AGENTS.md` | core | Knowledge | |
| 57 | `templates/project_knowledge/architecture.md` | core | Knowledge | |
| 58 | `templates/project_knowledge/boundaries.md` | core | Boundaries | |
| 59 | `templates/project_knowledge/observations.md` | core | Ledger | |
| 60 | `templates/project_knowledge/tasks.md` | core | Ledger | |
| 61 | `templates/project_knowledge/weak_spots.md` | core | Knowledge | |
| 62 | `templates/release_manifest.json` | core | — | the labeling artifact itself |
| 63 | `templates/team/notes.md` | core | Roles | inert; the D5 mismatch |
| 64 | `templates/team/profile.md` | core | Roles | inert; the D5 mismatch |
| 65 | `templates/team/system_prompt.md` | mixed | Roles | the flagged pair with 38 |
| 66 | `templates/reports/init_report.json` | core | Reports* | inert; Q11; the D5 mismatch |
| 67 | `templates/reports/manage_report.json` | core | Reports* | Q11; the D5 mismatch |
| 68 | `templates/reports/tune_report.json` | core | Reports* | Q11; the D5 mismatch |
| 69 | `templates/reports/update_report.json` | core | Reports* | Q11; the D5 mismatch |

Tally (the `ADJUDICATED_TALLY` pin locks it): **core 27 / runtime 31 / adapter 4 / mixed 7 = 69**. Sub-area occupancy: Knowledge 11, Ledger 11, Roles 14, Reports* 8 (all provisional), — 9, Boundaries 3, Privacy 2, Handoff 5, spans 2, Adapters/Common 3, Adapters/Antigravity 1. `*` = no home in the tree as drawn (Q11/Q12 — tree-revision questions for the owner, not blockers: the sub-area is documentation; the check consumes the layer axis only).

**The D5 mismatch principle (recorded once):** layer and sub-area are distinct axes. Inert templates and schemas keep the core layer regardless of the domain sub-area (no import edges exist to violate); procedural docs (skills, scaffold skill copies) keep the runtime layer — the uniform «procedures = runtime» principle of the F1 rejection, no domain-specific exception. Where a component's domain sub-area sits in a different layer than the component itself (the Ledger/Knowledge-domain docs 31/32/33/41/42/43/49 at runtime; the team templates 63/64 and the report schemas 66–69 at core), both values stand and the mismatch is stated in the table. The check consumes the layer axis only.

## 3. The check's semantics (`tests/test_layer_boundaries.py`)

- **Direction:** adapter ➔ runtime ➔ core allowed; every reverse forbidden. The manifest `layer` field is the check's data; the scanner is the AST walk of the 21 script-kind component sources at any depth (the TestImporterEdgeLock idiom), both mirror forms (`scripts.X` / bare `X`) normalized, relative imports skipped, stdlib excluded, the dynamic `_load_shared("name")` edges of the hooks captured. Test modules and the DIST_ONLY scripts are not components and carry no direction.
- **The mixed rank is conservative (confirmed by the follow-up ruling):** a `mixed` component ranks as adapter — it may import anything, nothing below may import it — until the transfers resolve the per-content labels. This is what puts the Q4 edge and the `_common` ambiguity into the measured set instead of hiding them.
- **The grandfather list is DATA with staleness RED (Q1 option b):** the 14 direction-breaking edges of the 2026-12-21 measurement (54 edges over 21 sources), each entry carrying its reason. An entry whose edge no longer exists reddens the run — the list shrinks at every transfer. The inventory: 7 runtime ➔ `_common`, 5 core ➔ `_common`, 1 runtime ➔ `_inspect_classifier`, and the two packet-named edges — `verify_identity ➔ _common` (Q4: the mismatch warning's `detect_host_harness`; the resolution deferred to the transfer, injection recommended, grandfather the bounded stopgap) and `record_step ➔ verify_identity` (the F1 flip's core ➔ runtime edge, resolved at the transfer by admission injection or a label refinement).
- **The `ADJUDICATED_TALLY` pin** locks core 27 / runtime 31 / adapter 4 / mixed 7 — any label move reddens until consciously re-adjudicated.
- **The Privacy-leaf pin:** components 18/19 import stdlib and each other, never runtime/adapter/mixed (the measured leaf — `check_privacy` imports `_privacy`; the packet's «stdlib only» shorthand stated as measured).
- **The drift pin (`TestRegisterDocDrift`):** the layer column of the §2 table equals the manifest `layer` field for all 69 components, both directions — the doc can never disagree with the manifest.
- **TDD lineage:** the module shipped with `VIOLATIONS = []`; the clean RED was exactly one failure — the measured 14-edge inventory above; the list was filled from that capture; GREEN; both mutation classes proved on real data (a dropped entry re-surfaces its edge; a fake upward edge is flagged) and held as the permanent `TestMutationProof` class.

## 4. Divergences (noted, NOT reconciled)

- **D1 — the Ledger.** The root record's open design point (weak_spots:10) placed the ledger's Assignments, mode line and telemetry in the runtime and the ledger FILE in the core; the auditor's tree places **Ledger in Core whole**. Classified per the tree: the engines `record_step`, `triage_incident` and `compact_memory` are core (the F1 flips), their procedural docs stay runtime (the F1 extension rejected). The design point stands as recorded — if it ever wins, the engines flip back and the staleness RED of the grandfather entry names the move.
- **D2 — the relay.** The tree places Handoff in Runtime; the earlier labels had the relay references adapter (carrier-mechanics content) and `handoff_channel` ambiguous. Per the tree: 50–53 → Runtime/Handoff, 17 stays mixed (Q6). The carrier surface inside 17/50/51/53 (the `agentapi` push, the `ConversationService`, the zcode-session provider, the Antigravity carrier of session-launch) is adapter-nature — the register below is where a later Adapters extraction starts.
- **D3 — Privacy (checked, clean).** The tree places Privacy in Core; the earlier label agrees; no divergence found.
- **D4 — tree gaps.** The drawn tree has no home for the Reports engine (5–8 + the schemas 66–69 — provisional Reports*, Q11), the Update engine (12–14, 44–45 — «—», Q12) or the manifest itself (62); the Dispatcher and Matrix sub-areas hold zero manifest components (the Dispatcher is a role; the matrix machinery `matrix_assemble.py` is repo tooling, not a component; the capability matrix lives inside the inspector — the tree's «Matrix» naming stays flagged for the owner, Q13). Each gap is an owner question, not a forced fit.
- **D5 — the mismatch principle**, stated in §2 above.

## 5. The transfer register — the owner's «для последующей замены путей» map

The first transfer (Q5 ruled): **P1+P2, the harness detection** — one actually-changing area (W11's rule); P4/P5 a later cut. Nothing moved in this wave; this section is the preparation, measured 2026-12-21 at `d2864a6`.

### P1 — `HOST_HARNESS_SIGNATURES` (scripts/_common.py:71-77) + the history comment (:38-70, travels with the code)
Naming correction: the live constant is `HOST_HARNESS_SIGNATURES`; «HARNESS_ENV_MAP» survives only in the comment (:43 — the stale verify_identity copy Wave J removed). The five signatures: antigravity, zcode, cursor, claude-code, codex (the env markers each walks).
**Every dual-import site:** `scripts/inspect_meta_project.py` (:49-57, aliased `_host_harness_signatures` — TWO edit sites); `tests/test_verify_identity.py::TestSingleHostDetectionSource` (the source-scan pin names the token and excepts `_common.py` — a path-referencing pin, itself a participant).

### P2 — `detect_host_harness` (scripts/_common.py:80-102)
Self-contained: walks `os.environ`, imports nothing from `_common` — the cleanest extraction in the repo.
**Every dual-import site:** `scripts/verify_identity.py` (:31/:45 imports + the call at :766, the host-mismatch warning — the Q4 edge); `scripts/inspect_meta_project.py` (:49-57 aliased + the facade re-export, tests consume through the facade); `hooks/dispatch.py` (:26-29 module-level + the `_load_shared("_common")` getattr fallback at :386-388 — a THIRD resolution site + the harness-precedence use at :390-395); `hooks/install.py` (:21-24); `tests/test_verify_identity.py` (the identity pin + the env tests); `tests/test_inspect_meta_project.py` (~12 env tests incl. the precedence pins codex-vs-zcode / codex-vs-claude, via the facade).

### P3 — the dual-mirror pattern
The dual mirror is consumer-side: every P1/P2 consumer carries two edit sites (dispatch carries three). A transfer edits every site or the mirrors drift.

### P4 — `FOREIGN_RULE_FILES` (scripts/_inspect_classifier.py:76-82)
Module-level; the vendor rule filenames (CLAUDE.md, .cursorrules, .cursor/rules, .windsurfrules, .copilot-instructions.md). The classifier imports NOTHING from `_common` — its direction is already correct inside.
**Every dual-import site:** `scripts/inspect_meta_project.py` (:96/:109 dual; the `__all__` at :123; the loop at :507).

### P5 — the harness-configs block (scripts/_inspect_classifier.py:308-326)
The six harness config paths (antigravity/.agents/hooks.json, claude-code/.claude/settings.json, cursor/.cursor/hooks.json, gemini/.gemini/settings.json, codex/.codex/hooks.json, copilot/.github/hooks/meta-project.json) + the «hooks/dispatch.py» marker test (:322) + the active_harnesses loop. **FUNCTION-LOCAL** inside `evaluate_capability_matrix` — the transfer EXTRACTS it, a different mechanic than P1–P4.
**Every dual-import site:** `scripts/inspect_meta_project.py` (:100/:113 dual; the `__all__` at :127; the call at :615); `tests/test_inspect_meta_project.py` (:1978-1997+, the capabilities.hooks suite, direct import).

### The path-referencing pins (register participants beyond the code)
The source-scan exception list (P1's pin above); the manifest `requires` edges — the four detection consumers each gain the adapter component at the transfer (their `_common` edges stay — the tables/helpers remain); the ADR #22 contract text in `_common`'s docstring.

### The facades (Q9 ruled: keep)
The inspector re-exports the detection symbols (`detect_host_harness`, `HOST_HARNESS_SIGNATURES`, the classifier names) — keeping the facade makes the transfer invisible to the test code; the tests absorb the move unchanged.

### The first-transfer evidence (churn, dated)
afdde6a 2026-11-23 (the shared host detection introduced — Wave J) → 798ccaf 2026-12-17 (defect 11: the codex signature `CODEX_AGENT` → `CODEX_SESSION_ID`/`CODEX_THREAD_ID` leading). The strengthening fact: **798ccaf is the lock-fix commit — the signature change rode inside it**, one file one commit two concerns: the entanglement W11 ends. The inspector belt in parallel: b894643 12-02, 5bc0dbb 12-17, a067b68 12-19, d0dd851. At the transfer the Q4 edge resolves (the injection recommended: the detected harness passed into the warning assembly; the grandfather entry is the bounded stopgap) and the staleness RED shrinks the list.

### The extension candidate (flagged, outside P1–P5)
`scripts/inspect_meta_project.py`'s own surface: 40 harness mentions, `detect_cross_harness_divergence` (:207), the hook-config handling. The register extends when the inspector transfers.

## 6. The layout at transfer time (conditional — Q2, NO transfer in this wave)

**`scripts/_adapters/` (the namespace package) — recorded as the transfer layout.** The root `adapters/` was rejected (outside every mapped boundary — Default Deny; needs its own DIST_PATHS entry). The mechanism: `_load_shared` imports `scripts.<name>` — the dotted name `_adapters.harness` resolves through the package path (Python 3.10+ namespace; the `__init__.py` question stays Q2's remainder for the transfer packet); the bare fallback resolves with `scripts/` on sys.path (both inserted by the loader); the dual idiom survives one level deeper. The boundary map covers it (`scripts/** (except scripts/check_boundaries.py)` — recursive); DIST_PATHS ships «scripts» wholesale, so a subdirectory ships automatically. Flat alternative (`scripts/_harness_adapters.py`): zero novelty, but W11 anticipates several client-detail areas — the package scales. At the transfer each new file is a new manifest component (kind script) with its `layer: adapter`; old manifests keep requiring `scripts/_common.py`, which REMAINS.

## 7. Open items for the owner (not blockers)

- **Q11 — Reports:** the tree has no Reports sub-area; 5–8 + 66–69 stay provisional (add one under Runtime, or keep the mapping).
- **Q12 — Update:** 12–14 + 44–45 stay «—» pending a tree revision (or an Update/Deployment sub-area).
- **Q13 — «Matrix» naming:** the repo carries two matrix artifacts (the dispatcher-loop matrix — `matrix_assemble.py` + the store, not manifest components; and the inspector's capability matrix). dispatcher-loop.md is ruled Handoff; the tree's Matrix naming stays for the owner. Runtime/Matrix holds ~zero manifest components either way.
- **D1's design point:** the ledger engine split (runtime vs core) stands recorded against the tree's Ledger-whole-in-Core; the record shows the tree was followed, not the design point voided.

## 8. Provenance

Scoping packet `h-390a5a96437d` (Step 667) → report `h-c29c9b946130`; addendum `h-e47f447dd305` → report `h-54274b3dbd18`; implementation routing `h-63bd1cc17747` (Step 670) → report `h-30ca0ace9f46`; follow-up `h-e3816aa23f1f` (Step 671 — this doc + the drift pin). All measurements at `d2864a6` on `w11-layers`, 2026-12-21, actor `vlv-code/meta-project::zcode::zc-main::agent-dev-lead`. Line citations into `_common.py` / `_inspect_classifier.py` / `inspect_meta_project.py` are the scoping leg's measurements — they shift with any edit to those files and are re-verified at the transfer packet, not here.