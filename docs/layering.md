# Layering — the W11 classification reference and transfer register

Durable register of the W11 layering lane (layers without physical separation), branch `w11-layers`, assembled 2026-12-21, public version 2026-12-22. The ruling provenance lives in the project ledger (`.agents/project_knowledge/tasks.md`), which is not part of the distribution. **The layer column of the classification table below is drift-pinned to `templates/release_manifest.json` by `tests/test_layer_boundaries.py::TestRegisterDocDrift` — this doc and the manifest can never disagree.**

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

The owner approved this reference architecture on 2026-12-21 and directed that the physical file moves are not mandatory for the wave: the classification of the components and the automatic dependency control come first, the transfer follows later, with the register below as the path-replacement map.

The direction the tree locks: **adapter ➔ runtime ➔ core** (every reverse forbidden).

## 2. Classification — all 74 components

Axes: **layer** = the directionality axis — the manifest's `layer` field, the one machine-readable source for the DIRECTION lock (additive, absent passes for old manifests, no schema_version bump); **sub-area / area** = the tree's domain map — the §2 cell is the source and the manifest `area` field its additive consistency-checked copy (W14 Q10, the owner's «да, делаем» 2026-12-23: absent passes — the four cross-cutting rows carry none; no schema_version bump — the layer pattern; no physical moves required).

| # | component | layer | sub-area | notes |
|---|---|---|---|---|
| 1 | `scripts/_common.py` | core | — | W13b dissolution (Q7 resolved — wholesale, not split: the split had zero direction gain and churned 7 components); the cross-cutting helpers + envelope/lock family + scenario tables are core; the `VALID_*` scenario tables = inert validation data, the Roles-domain spelling = the D5 mismatch (the report-schema/team-template precedent); D1 aligns (the ledger family = Core-whole); the host-detection family (P1/P2) moved to row 70 at the W12 transfer |
| 2 | `scripts/check_boundaries.py` | core | Boundaries | zone-gate mechanics |
| 3 | `scripts/verify_identity.py` | runtime | Roles | registry identity, admission, orchestration resolution; the Q4 edge resolved at the W12 transfer — the mismatch warning consumes the injected environment value |
| 4 | `scripts/_inspect_classifier.py` | runtime | — | W13a dissolution — the P4/P5 inert data blocks moved to the core leaves 71/72 (Position B: the scan loop stays here, zero degradation); the runtime ladder + matrix evaluation remain |
| 5 | `scripts/inspect_meta_project.py` | runtime | Reports | Q11 provisional (no home in the drawn tree); spans the Knowledge/Boundaries/Roles inspection; the detection facade dropped at the W12 transfer — injection instead |
| 6 | `scripts/_report_models.py` | runtime | Reports | Q11 provisional |
| 7 | `scripts/_report_intake.py` | runtime | Reports | Q11 provisional; the mutual lazy cycle with verify_identity is same-domain |
| 8 | `scripts/manage_reports.py` | runtime | Reports | Q11 provisional |
| 9 | `scripts/record_obs.py` | core | Ledger | the ledger-FILE writer |
| 10 | `scripts/compact_memory.py` | core | Ledger | the F1 engine flip (D1 below) |
| 11 | `scripts/sync_templates.py` | runtime | — | W13b relabel — operational template/skill machinery agents and maintainers execute (actively copies/rewrites — not inert, so D5's own logic puts core out; not harness-specific — adapter out); ZERO component importers — pin-only, zero graph edges, zero grandfather impact |
| 12 | `scripts/_update_bundle.py` | runtime | Update | Q12 — the update engine had no home in the drawn tree; §7 gives it the Update sub-area (W14 carries it in the manifest area field) |
| 13 | `scripts/_update_merge.py` | runtime | Update | Q12 |
| 14 | `scripts/update_meta_project.py` | runtime | Update | Q12 |
| 15 | `scripts/triage_incident.py` | core | Ledger | the F1 engine flip (D1) |
| 16 | `scripts/record_step.py` | core | Ledger | the F1 engine flip (D1); its record_step ➔ verify_identity edge is grandfathered in the check |
| 17 | `scripts/handoff_channel.py` | runtime | Handoff | W13c RESOLVED (Q6/D2 — the owner's (a) choice): the carrier surface split to row 73; the engine keeps send/list/watch/read/ack/delivered/doctor + the policy/gates/store + the launch-record readers dispatch getattr's; the mixed set reaches 0 |
| 18 | `scripts/_privacy.py` | core | Privacy | the leaf (D3 — checked clean) |
| 19 | `scripts/check_privacy.py` | core | Privacy | the leaf |
| 20 | `hooks/dispatch.py` | adapter | Adapters/Common | Q14 — the cross-harness guards (seven payload formats) |
| 21 | `hooks/install.py` | adapter | Adapters/Common | Q14 |
| 22 | `hooks/hooks.json` | adapter | Adapters/Claude-Code | the Claude Code plugin manifest (the ROOT `hooks.json` is the Antigravity one — dist-only, not a manifest component) |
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
| 38 | `skills/manage-meta-project/resources/system_prompt.md` | runtime | Roles | W13b relabel — executable POLICY for role prompts; the Rule-5 carrier naming is the rule's teeth (illustrative detail inside policy — no executable carrier surface in a doc; D5 note); the flagged pair with 65, pair-consistent via the byte-copy sync |
| 39 | `skills/manage-meta-project/references/competencies.md` | runtime | Roles | |
| 40 | `skills/manage-meta-project/references/session-launch.md` | runtime | Roles | W13b relabel (ruling b) — the whole doc runtime; the carrier section (:55-113) is the Antigravity-carrier launch PROCEDURE — carrier-aware but procedural, not executable adapter mechanics (D5: procedural documents retain runtime); the adapter layer holds MECHANICS — W13c lands the carrier CODE there |
| 41 | `skills/record-observation/SKILL.md` | runtime | Ledger | the F1 extension REJECTED; the D5 mismatch |
| 42 | `skills/sync-architecture/SKILL.md` | runtime | Knowledge | the D5 mismatch |
| 43 | `skills/ground-meta-project/SKILL.md` | runtime | Knowledge | the D5 mismatch |
| 44 | `skills/update-meta-project/SKILL.md` | runtime | Update | Q12 |
| 45 | `skills/update-meta-project/references/troubleshooting.md` | runtime | Update | Q12 |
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
| 65 | `templates/team/system_prompt.md` | runtime | Roles | W13b relabel — the flagged pair with 38 (byte-identical; policy content, the D5 note applies uniformly) |
| 66 | `templates/reports/init_report.json` | core | Reports | inert; Q11; the D5 mismatch |
| 67 | `templates/reports/manage_report.json` | core | Reports | Q11; the D5 mismatch |
| 68 | `templates/reports/tune_report.json` | core | Reports | Q11; the D5 mismatch |
| 69 | `templates/reports/update_report.json` | core | Reports | Q11; the D5 mismatch |
| 70 | `scripts/_adapters/harness.py` | adapter | Adapters/Common | the W12 transfer — the detection pair (P1+P2) moved out of `_common` (row 1) verbatim into the adapter layer; appended last so the row numbers the register text cites stay stable |
| 71 | `scripts/_foreign_rules.py` | core | Knowledge | W13a transfer — the P4 vendor rule filenames moved from the classifier (row 4) verbatim; the D5 inert-data precedent (the report schemas 66-69, the team templates 63/64); the inspector re-exports it |
| 72 | `scripts/_harness_configs.py` | core | Adapters/Common | W13a transfer — the P5 six harness config paths + the dispatch marker moved from the classifier (row 4); the D5 mismatch — inert Adapters-domain data at the core layer; the scan loop stays runtime (Position B); the zcode gap + the install.py consolidation deferred to a later behavior wave |
| 73 | `scripts/_adapters/relay.py` | adapter | Adapters/Common | W13c transfer — the carrier surface (push/conv-create-idle/conv-status/conv-update/conv-list/serve + the doctor-delegated protocol self-test) split out of handoff_channel (row 17) per the owner's (a) CLI-surface choice; carrier➔engine is adapter➔runtime legal; the engine never imports the carrier |
| 74 | `scripts/_ledger_file.py` | core | Ledger | W15-α.1 (A65, ruling R5 cut (a)) — the ledger-FILE mechanics extracted from record_step (the journal ops, the builders, RecordStepRefusal + the 5-field envelope) and the task-row / author-stamp regexes moved from triage; pure file/format mechanics, zero runtime imports; the engines keep physical re-export shims until the α.3 re-point — the F1 engine flip (rows 15/16) stays α.2 |

Tally (the `ADJUDICATED_TALLY` pin locks it): **core 31 / runtime 37 / adapter 6 / mixed 0 = 74** (W13c carrier split — the engine dissolved mixed ➔ runtime, `scripts/_adapters/relay.py` joined as adapter, and the mixed set reaches ZERO; W15-α.1 — `scripts/_ledger_file.py` (row 74) joins core as the extracted ledger-FILE mechanics, the engine flip stays α.2). Sub-area occupancy: Knowledge 12, Ledger 12, Roles 14, Reports 8 (the Q11 provisional markers retired — §7), — 4 (rows 1/4/11/62 — genuinely cross-cutting), Update 5 (the Q12 engine rows — §7), Boundaries 3, Privacy 2, Handoff 5, spans 2, Adapters/Common 6, Adapters/Claude-Code 1. W14 (Q10, packet h-5664767b2a72 — the owner's «да, делаем» 2026-12-23): the §7 normalization landed in the cells (Reports* → Reports; the Q12 rows → Update) and the manifest carries the matching additive `area` field — 70 of 74 (W14 landed 69 of 73; W15-α.1 adds row 74 with its field), the four dash rows carrying none, no schema_version bump (the layer pattern). THE DISTINCTION (the 1a consequence): the drift pin now consistency-checks area ↔ sub-area cell in BOTH directions, WHILE the layer DIRECTION lock still consumes the layer axis only — area pins the domain-map axis to this doc, never the direction rule.

**The D5 mismatch principle (recorded once):** layer and sub-area are distinct axes. Inert templates and schemas keep the core layer regardless of the domain sub-area (no import edges exist to violate); procedural docs (skills, scaffold skill copies) keep the runtime layer — the uniform procedures-are-runtime principle of the F1 rejection, no domain-specific exception. Where a component's domain sub-area sits in a different layer than the component itself (the Ledger/Knowledge-domain docs 31/32/33/41/42/43/49 at runtime; the team templates 63/64 and the report schemas 66–69 at core; at W13b the `_common` scenario tables — Roles-domain validation data at the core layer, row 1), both values stand and the mismatch is stated in the table. The check consumes the layer axis only.

## 3. The check's semantics (`tests/test_layer_boundaries.py`)

- **Direction:** adapter ➔ runtime ➔ core allowed; every reverse forbidden. The manifest `layer` field is the check's data; the scanner is the AST walk of the 25 script-kind component sources at any depth (the TestImporterEdgeLock idiom), both mirror forms (`scripts.X` / bare `X`) normalized, relative imports skipped, stdlib excluded, the dynamic `_load_shared("name")` edges of the hooks captured. Test modules and the DIST_ONLY scripts are not components and carry no direction.
- **The mixed rank is conservative (confirmed by the follow-up ruling):** a `mixed` component ranks as adapter — it may import anything, nothing below may import it — until the transfers resolve the per-content labels. This is what puts the Q4 edge and the `_common` ambiguity into the measured set instead of hiding them. After the W13b relabels, `handoff_channel` (Q6) was the sole mixed member — RESOLVED by the W13c carrier split (2026-12-22): the mixed set is EMPTY, the dissolution goal of the lane reached.
- **The grandfather list is DATA with staleness RED (Q1 option b):** the 14 direction-breaking edges of the 2026-12-21 measurement — 54 import pairs between the 21 Python components — each entry carrying its reason. An entry whose edge no longer exists reddens the run — the list shrinks at every transfer. The W12 transfer held the count at 14 and the pair count at 54 (the `install ➔ _common` pair left with the dead import; the `dispatch ➔ adapter` pair joined) with two reason updates. The W13a transfer shrank it to **13** over **24** component sources / **56** pairs: the `runtime ➔ _inspect_classifier` entry went stale (the classifier dissolved to runtime — runtime ➔ runtime is legal) and the two new runtime ➔ core edges (inspect ➔ _foreign_rules, classifier ➔ _harness_configs) are legal on arrival. The 13, without double count: **7 runtime ➔ `_common`** (including the Q4 edge — `verify_identity ➔ _common`, resolved at the W12 transfer: the mismatch warning consumes the injected environment value; the entry stayed for the validation tables + envelope) **+ 5 core ➔ `_common`** (the ledger and boundary engines consuming the interim-mixed module's core helpers) **+ 1 core ➔ runtime** (`record_step ➔ verify_identity`). The W13b transfer shrank it to **1** — a label-only wave (the graph unchanged: 24 sources / 56 pairs): the relabel legalized all 12 `_common` entries at once (runtime ➔ core, core ➔ core), demonstrated stale in-memory BEFORE the shrink (the staleness RED fired on exactly those 12 while the list still held them). The 1 survivor: **`record_step ➔ verify_identity`** (core ➔ runtime — the F1 flip's edge, resolved at a transfer by admission injection or a label refinement). The W13c transfer held it at **1** over **25** component sources / **59** pairs: the three new relay edges (relay ➔ handoff_channel, relay ➔ verify_identity, relay ➔ _common — adapter ➔ runtime/core) are legal on arrival, and the carrier band's move out of the engine left the runtime side of the graph unchanged.
- **The `ADJUDICATED_TALLY` pin** locks core 31 / runtime 37 / adapter 6 / mixed 0 = 74 — any label move reddens until consciously re-adjudicated.
- **The Privacy-leaf pin:** components 18/19 import stdlib and each other, never runtime/adapter/mixed — the leaf stated as measured (`check_privacy` imports `_privacy`; since the A57 remediation the stated import NAMES are checked against `sys.stdlib_module_names` too, so an external import cannot pass unseen).
- **The drift pin (`TestRegisterDocDrift`):** the layer column of the §2 table equals the manifest `layer` field for all 74 components, both directions — the doc can never disagree with the manifest. A duplicate classification row is itself a finding (the parse keys by path — a second row would silently overwrite the first).
- **The detection-consumer pin (`TestDetectionConsumerPin`, A57 Unit C):** the exact code consumers of `detect_host_harness` and `HOST_HARNESS_SIGNATURES` are tabled in `tests/test_layer_boundaries.py` (7 files at the 2026-12-22 survey; the W12 transfer shrank the table 7 ➔ 4 — the runtime consumers left by injection, the dead import dropped, the adapter module joined as the single source); usage = code by AST scan (import aliases, Name/Attribute references, plus exact string constants in production sources — the hooks' getattr fallback included); a NEW consumer site reddens the pin and forces an explicit update, and the list shrinks at the transfer (staleness is symmetric). The bounded two-name scope is deliberate — a full per-symbol allowlist over the other functions is overkill.
- **TDD lineage:** the module shipped with `VIOLATIONS = []`; the clean RED was exactly one failure — the measured 14-edge inventory above; the list was filled from that capture; GREEN; both mutation classes proved on real data (a dropped entry re-surfaces its edge; a fake upward edge is flagged) and held as the permanent `TestMutationProof` class.

## 4. Divergences (noted, NOT reconciled)

- **D1 — the Ledger.** The root record's open design point (weak_spots:10) placed the ledger's Assignments, mode line and telemetry in the runtime and the ledger FILE in the core; the auditor's tree places **Ledger in Core whole**. Classified per the tree: the engines `record_step`, `triage_incident` and `compact_memory` are core (the F1 flips), their procedural docs stay runtime (the F1 extension rejected). The design point stands as recorded — if it ever wins, the engines flip back and the staleness RED of the grandfather entry names the move.
- **D2 — the relay.** The tree places Handoff in Runtime; the earlier labels had the relay references adapter (carrier-mechanics content) and `handoff_channel` ambiguous. Per the tree: 50–53 → Runtime/Handoff, 17 dissolved mixed ➔ runtime at the W13c carrier split (2026-12-22 — Q6 CLOSED): the carrier surface (the `agentapi` push, the `ConversationService` conv-* client, the `serve` provider, the delegated protocol self-test) moved to row 73 `scripts/_adapters/relay.py` (adapter) per the owner's (a) CLI-surface choice; the engine keeps the policy, gates, packet store, doctor and the launch-record readers. The carrier surface inside 50/51/53 is adapter-nature PROSE describing the split mechanics — the references stay runtime documentation.
- **D3 — Privacy (checked, clean).** The tree places Privacy in Core; the earlier label agrees; no divergence found.
- **D4 — tree gaps.** The drawn tree has no home for the Reports engine (5–8 + the schemas 66–69 — provisional Reports*, resolved by §7) or the Update engine (12–14, 44–45 — no sub-area cell, resolved by §7) or the manifest itself (62); the Dispatcher and Matrix sub-areas hold zero manifest components (the Dispatcher is a role; the matrix machinery `matrix_assemble.py` is repo tooling, not a component; the capability matrix lives inside the inspector — the tree's Matrix naming is ruled by §7). Each gap was an owner question, not a forced fit.
- **D5 — the mismatch principle**, stated in §2 above.

## 5. The transfer register — the path-replacement map

The first transfer (Q5 ruled): **P1+P2, the harness detection** — one actually-changing area (W11's rule); P4/P5 a later cut. **EXECUTED 2026-12-22 (branch `w12-detection`):** the pair moved to `scripts/_adapters/harness.py` and the runtime consumers receive the detection result by injection. **P4+P5 EXECUTED 2026-12-22 (branch `w13-dissolution`, Assignment 62):** both inert data blocks moved to core leaves (`scripts/_foreign_rules.py`, `scripts/_harness_configs.py`) under the D5 data-vs-mechanics ruling (Position B — the scan loop stays runtime, zero degradation; the scoping's adapter+injection recommendation overridden), and the classifier dissolved mixed ➔ runtime. The sections below are the map as measured (2026-12-21 at `d2864a6`), with the landed status appended.

### P1 — `HOST_HARNESS_SIGNATURES` (scripts/_common.py:71-77) + the history comment (:38-70, travels with the code)
Naming correction: the live constant is `HOST_HARNESS_SIGNATURES`; the older name `HARNESS_ENV_MAP` survives only in the comment (:43 — the stale verify_identity copy Wave J removed). The five signatures: antigravity, zcode, cursor, claude-code, codex (the env markers each walks). **TRANSFERRED (W12):** the constant + the mini-tail history live in `scripts/_adapters/harness.py`; the stale-name mention was compressed to a historical note in the moved header.
**Every dual-import site:** `scripts/inspect_meta_project.py` (:49-57, aliased `_host_harness_signatures` — TWO edit sites); `tests/test_verify_identity.py::TestSingleHostDetectionSource` (the source-scan pin names the token and excepts `_common.py` — a path-referencing pin, itself a participant).

### P2 — `detect_host_harness` (scripts/_common.py:80-102)
Self-contained: walks `os.environ`, imports nothing from `_common` — the cleanest extraction in the repo.
**Every dual-import site:** `scripts/verify_identity.py` (:31/:45 imports + the call at :766, the host-mismatch warning — the Q4 edge); `scripts/inspect_meta_project.py` (:49-57 aliased + the facade re-export, tests consume through the facade); `hooks/dispatch.py` (:26-29 module-level + the `_load_shared("_common")` getattr fallback at :386-388 — a THIRD resolution site + the harness-precedence use at :390-395); `hooks/install.py` (:21-24); `tests/test_verify_identity.py` (the identity pin + the env tests); `tests/test_inspect_meta_project.py` (~12 env tests incl. the precedence pins codex-vs-zcode / codex-vs-claude, via the facade). **TRANSFERRED (W12):** every listed site re-pointed or injected — dispatch's dual + its loader fallback target the adapter (its `_common` consumption is dynamic-only now, declared `lazy_requires`); install's dead import dropped (its `_common` companion left the manifest with it); the runtime consumers inject (the Q4 resolution: parameter > module seam > `META_PROJECT_HOST_HARNESS` > None-with-loud-note); the test modules import the adapter directly (one-line changes, same callables); the identity pin re-pointed at the adapter as the single source.

### P3 — the dual-mirror pattern
The dual mirror is consumer-side: every P1/P2 consumer carries two edit sites (dispatch carries three). A transfer edits every site or the mirrors drift.

### P4 — `FOREIGN_RULE_FILES` (scripts/_inspect_classifier.py:76-82 at the scoping measurement)
Module-level; the vendor rule filenames (CLAUDE.md, .cursorrules, .cursor/rules, .windsurfrules, .copilot-instructions.md). The classifier imports NOTHING from `_common` — its direction is already correct inside.
**Every dual-import site:** `scripts/inspect_meta_project.py` — re-verified at the transfer (the scoping citations :96/:109/:123/:507 were pre-W12): the dual import block, the `__all__`, the ladder loop.
**TRANSFERRED (W13a, Position B):** the constant moved verbatim to `scripts/_foreign_rules.py` (core leaf, row 71 — the D5 inert-data precedent; the scoping's adapter+injection destination overridden: a static table has no detection event to inject and the bare CLI would lose the ladder's first rung); the inspector imports it from the leaf (dual form) and KEEPS the `__all__` re-export — zero regression; the classifier no longer defines it.

### P5 — the harness-configs block (scripts/_inspect_classifier.py:308-326 at the scoping measurement)
The six harness config paths (antigravity/.agents/hooks.json, claude-code/.claude/settings.json, cursor/.cursor/hooks.json, gemini/.gemini/settings.json, codex/.codex/hooks.json, copilot/.github/hooks/meta-project.json) + the `hooks/dispatch.py` marker test + the active_harnesses loop. **FUNCTION-LOCAL** inside `evaluate_capability_matrix` — a different mechanic than P1–P4.
**Every dual-import site:** re-verified at the transfer — the block had NO import sites outside the classifier (the scoping's inspect citations named the classifier dual import + the `evaluate_capability_matrix` call, which stay); the test surface imports `evaluate_capability_matrix` directly (the capabilities.hooks suite, function-local; the import form unchanged).
**TRANSFERRED (W13a, Position B):** the DATA (the six pairs as `HARNESS_CONFIG_PATHS` + `DISPATCH_MARKER`) moved verbatim to `scripts/_harness_configs.py` (core leaf, row 72); the scan loop STAYS in `evaluate_capability_matrix` consuming the leaf (runtime ➔ core) — **zero degradation**: a bare CLI measures `active_harnesses` with no injection chain (locked by the Position-A-vs-B discriminator test). The scoping's adapter+injection recommendation was overridden on the data-vs-mechanics + zero-degradation grounds. The zcode naming gap + the `hooks/install.py` consolidation DEFERRED to a later behavior wave (consolidation changes a report value).

### The path-referencing pins (register participants beyond the code)
The source-scan exception list (P1's pin above — re-pointed at the adapter at the transfer); the manifest `requires` edges — as landed: dispatch gained the adapter component, install gained none (its dead import dropped instead), the runtime consumers gained none (injection creates no edge); their `_common` edges — verify/inspect stay hard (the tables/helpers remain), dispatch's moved to `lazy_requires` (dynamic-only consumption; the hard-companion subset semantics preserved); the ADR #22 contract text in `_common`'s docstring stands. The W13a transfer: the classifier gained `scripts/_harness_configs.py` and the inspector gained `scripts/_foreign_rules.py` — hard requires, the two new runtime ➔ core edges, declared and legal on arrival.

### The facades (Q9 ruled: keep — SUPERSEDED at the transfer)
The Q9 plan (re-export the detection symbols; the tests absorb the move unchanged) collided with the injection protocol: any resolution path inside a runtime file recreates the forbidden edge, and the direction check is depth-agnostic — a facade cannot survive it. Superseded with cause (the audit protocol + the owner word are newer and specific): the detection facades DROPPED; the tests absorbed the move with one-line import-path changes, same callable objects. The classifier-names facade: at the W13a transfer the P4 re-export SURVIVES (the inspector keeps importing `FOREIGN_RULE_FILES` into its namespace and `__all__` — runtime ➔ core, no direction question); P5 had no facade (function-local data).

### The first-transfer evidence (churn, dated)
afdde6a 2026-11-23 (the shared host detection introduced — Wave J) → 798ccaf 2026-12-17 (defect 11: the codex signature `CODEX_AGENT` → `CODEX_SESSION_ID`/`CODEX_THREAD_ID` leading). The strengthening fact: **798ccaf is the lock-fix commit — the signature change rode inside it**, one file one commit two concerns: the entanglement W11 ends. The inspector belt in parallel: b894643 12-02, 5bc0dbb 12-17, a067b68 12-19, d0dd851. At the transfer the Q4 edge resolves (the injection recommended: the detected harness passed into the warning assembly; the grandfather entry is the bounded stopgap) and the staleness RED shrinks the list.

### The extension candidate (flagged, outside P1–P5)
`scripts/inspect_meta_project.py`'s own surface: 40 harness mentions, `detect_cross_harness_divergence` (:207), the hook-config handling. The register extends when the inspector transfers.

## 6. The layout at transfer time (EXECUTED — W12)

**`scripts/_adapters/` (the namespace package) — recorded as the transfer layout.** The root `adapters/` was rejected (outside every mapped boundary — Default Deny; needs its own DIST_PATHS entry). The mechanism: `_load_shared` imports `scripts.<name>` — the dotted name `_adapters.harness` resolves through the package path (Python 3.10+ namespace; the `__init__.py` question resolved at the transfer: the namespace package shipped — no `__init__.py`; both resolution legs work without it, zero new files, and an `__init__.py` stays an additive fallback if a tool ever trips); the bare fallback resolves with `scripts/` on sys.path (both inserted by the loader); the dual idiom survives one level deeper. The boundary map covers it (`scripts/** (except scripts/check_boundaries.py)` — recursive); DIST_PATHS ships `scripts` wholesale, so a subdirectory ships automatically. Flat alternative (`scripts/_harness_adapters.py`): zero novelty, but W11 anticipates several client-detail areas — the package scales. At the transfer each new file is a new manifest component (kind script) with its `layer: adapter`; old manifests keep requiring `scripts/_common.py`, which REMAINS.

## 7. Structural rulings (resolved) and open items

Resolved — the structural decisions of the 2026-12-22 review, ratified by the owner, plus the W12 transfer resolutions; reference style, the discussion record lives in the ledger:

- **Three permanent layers:** core / runtime / adapter. `mixed` is a TEMPORARY marker, dissolved as the transfers reclassify components — the W13c carrier split (2026-12-22) dissolved the last member (`handoff_channel` ➔ runtime, `relay.py` ➔ adapter): the mixed set is EMPTY and the marker has no member left to carry.
- **Reports and Update become sub-areas of Runtime** — the Q11/Q12 provisional markers resolve accordingly; the report schemas may stay in Core (their layer is inert — the D5 mismatch stands).
- **Runtime/Matrix means the dispatcher's instruction assembly** (the matrix store + assembler family); the environment capability matrix stays part of the inspector (`inspect_meta_project`). dispatcher-loop.md remains Handoff (its matrix-store citation is a cross-reference, not a home).
- **Ledger:** the format and the journal operations stay in Core, and the already-verified permission decision passes there; the entry-point identity checks MUST be preserved — they are not removed to shrink the exception list.
- **Q4 direction + the P1/P2 transfer — RESOLVED (W12, 2026-12-22):** the direction verified (a direct adapter import inside either runtime file = the forbidden runtime ➔ adapter edge ×2 — never created), the transfer executed on branch `w12-detection` with the injection chain (explicit parameter > module seam > `META_PROJECT_HOST_HARNESS` > None-with-loud-note); the Q9 facade ruling superseded with cause (§5).

Still open (not blockers):

- **The matrix assembler's inclusion into updates — RESOLVED (W14, 2026-12-23, packet h-5664767b2a72):** the post-apply verification hook in `update_meta_project.py` (existence-gated, read-only, outside the engine lock, fail-open — citation drift never fails an apply) reports the citation state after every successful apply and names the sanctioned repair per class; the update flow REPORTS, never repairs — `--re-fingerprint` (writer 3, the W14 addition closing the W13c gap) is the GONE repair, `--rebind` the MOVED repair, `--bind` the UNBOUND backfill, the rest the human. The SKILL Phase 4 step + troubleshooting §6 carry the operator surface.
- **The manifest `area` field (Q10) — RESOLVED (W14, 2026-12-23, the owner's «да, делаем», packet h-5664767b2a72):** the manifest carries `area` on 70 of 74 components — the additive consistency-checked copy of the §2 sub-area cell (the drift pin compares both directions; the four cross-cutting rows carry no field; no schema_version bump; the layer direction lock still consumes the layer axis only).
- **D1's design point** — the ledger engine split (runtime vs core) stands recorded against the tree's Ledger-whole-in-Core; the record shows the tree was followed, not the design point voided.

## 8. Measurement basis

All measurements at `d2864a6` on `w11-layers`, 2026-12-21; the A57 remediation re-measured the import graph at `135ccb9` — 54 pairs / 14 violations, unchanged. Line citations into `_common.py` / `_inspect_classifier.py` / `inspect_meta_project.py` are the scoping measurements — they shift with any edit to those files and are re-verified at the transfer, not here. The W12 transfer re-measured at the transfer: 22 components / 54 pairs / 14 violations held (the `install ➔ _common` pair left with the dead import, the `dispatch ➔ adapter` pair joined); the detection-consumer table 7 ➔ 4; the tally 70 (adapter 5). The W13a transfer re-measured at the transfer: 24 components / 56 pairs / 13 violations; the tally 72 (core 29 / runtime 32 / adapter 5 / mixed 6); the detection-consumer table unchanged at 4; the declaration lock flipped to the dynamic parity (`include_load_shared=True`) with zero findings. The W13b transfer re-measured at the transfer: a label-only wave — zero import rewires (the constraint held: no consumer needed one), the graph unchanged at 24 components / 56 pairs, the violation set 13 ➔ **1** (the survivor `record_step ➔ verify_identity`); the tally 72 = core 30 / runtime 36 / adapter 5 / mixed 1 (`handoff_channel` the last mixed, W13c); the detection-consumer table unchanged at 4. The W13c transfer re-measured at the transfer: **25** script-kind sources / **59** pairs; the violation set held at **1** (the survivor, grandfathered — the three new relay edges are adapter ➔ runtime/core, legal on arrival); the tally **73** = core 30 / runtime 37 / adapter 6 / mixed 0 (`handoff_channel` dissolved to runtime, `scripts/_adapters/relay.py` joined adapter); the declaration lock unchanged (every relay edge declared, mirrors normalized); the matrix store re-fingerprinted for the carrier re-point of the cited dispatcher-loop section (the tool gate FRESH=44 MOVED=0 restored after the deliberate content change). The W15-α.1 transfer re-measured at the transfer: **26** script-kind sources / **61** pairs; the violation set held at **1** (the survivor, grandfathered — the three new edges record_step ➔ _ledger_file, triage_incident ➔ _ledger_file and _ledger_file ➔ _common are core ➔ core, legal on arrival; record_step ➔ triage_incident left the graph with the regex relocation); the tally **74** = core 31 / runtime 37 / adapter 6 / mixed 0 (`scripts/_ledger_file.py` joined core as the D1 ledger-FILE extraction, A65 ruling R5 cut (a), the engines STAY core until the α.2 flip); the declaration lock green (the three new edges declared as hard requires; record_step's stale `triage_incident` require dropped, `_ledger_file` added to both engines' requires); the matrix store DL-30 hand-split+re-pointed per ruling R6 (the extraction moved a cited fragment cross-file — the tool's own docstring prescribes the hand split for exactly this case; both stored fingerprints carried over byte-identical to the new anchors `_ledger_file.py:586-606` + `record_step.py:509-514`; the block revision STAYS 1 — the committed schema pin (test_matrix_assemble.py:686, conventions blocks pin revision==1) and a relocation is not a content change, the audit trail being the git history plus the ruling packets — the tool gate restored: --check rc 0, all_fresh, zero red).

The W15-α.1 lint remediation re-measured at the fix (A65 ruling R7 — the Guardian's acceptance FAIL was the ci.yml BLOCKING pyflakes step: 24 α.1-introduced findings the battery cannot see, OBS-0188 battery ≠ lint): `scripts/record_step.py` dropped the dead `datetime` import and gained the house-style `__all__` (50 entries — the D1 re-export shim surface + the contract-pinned `_local_now_hm`; the `_privacy.py:488`-et-al. mechanism) — 1172 → 1229 lines; `tests/test_ledger_file.py`'s ineffective `# noqa: F401` import (pyflakes IGNORES noqa) became used-name identity asserts — function/class identity is a genuine check, the OBS-0184 vacuity is re.compile-caching-specific and does not transfer. The +57-line shift relocated DL-30's record_step anchor 509-514 → 566-571 — the sanctioned `--rebind` writer moved it (same-file MOVED, fingerprint UNCHANGED, revision stays 1 per the schema pin), the tool gate restored (--check rc 0, all_fresh, zero red; `_ledger_file.py:586-606` untouched, stays FRESH); pyflakes over scripts/+tests/ → rc 0 (the declared opt-in CI dev-tool — the pinned-version confirmation rides at the PR gate).