# Lane W2 Report — Passport and Reference Layer (stable release 1.0.0)

Worktree `meta-project-release-docs`, branch `docs/stable-release-1.0.0` (dev @ 541ba05). Date: 2026-12-16.
Scope sources: audit3_reference_layer.md, audit1_docs_vs_code.md §2.4, plan §4 lane W2.

## 1. What changed per file

### AGENTS.md (root passport)
- §2 meta-map: added `relay-handoff`, `relaunch-team` to the skills list (12 skills — matches `ls skills/`); extended the templates line with `templates/global/`, `templates/reports/`, `templates/release_manifest.json` (matches `ls templates/`); CI/CD line now names `ci.yml`, `release.yml`, `sync-dist.yml` (matches `.github/workflows/`); added `scripts/record_step.py` to Automation Scripts (13 public scripts); added the hooks line: `hooks/` (`dispatch.py`, `install.py`, `hooks/hooks.json`), root `hooks.json` (Antigravity manifest) — root `hooks.json` existence verified by `ls`.
- §4: relay-handoff registry line now carries the third carrier: "or via the app's own `agentapi` CLI (the `push` helper, Antigravity `orchestrator-hosted`)" — `push` verified in `handoff_channel.py --help` ("Sender-side: push a stored packet into an Antigravity role conversation via the agentapi CLI"); no flags, no `conv-*` named. relaunch-team line now carries both gates: "installation binding `orchestrator-hosted`, scenario `handoff_relay: enabled`" (matches `skills/relaunch-team/SKILL.md` frontmatter, read-only).
- §5: battery claim reworded to what the repository records: "more than 7x faster (the CHANGELOG records ~55–60 s where the serial run took ~12–13 min)" — CHANGELOG wave-T entry, line 158. Added the Handoff Packet Relay entry with the eight real subcommands from `--help`: `send|list|read|ack|delivered|push|serve|doctor`. Note: `record_step.py` was already documented in §5 with four command forms; every documented flag re-checked against `record_step.py --help` — all exist; the audit gap was §2, fixed there.
- §8: one sentence under the canonical block (the block itself untouched): the framework's own README links the policy by the absolute `dev`-branch URL because the distribution branch (`main`) carries no `.agents/`; downstream repositories keep the relative link.
- Passport stays names-only; no paragraphs added (No Context Bloat).

### templates/AGENTS.md (then `sync_templates.py --write`)
- Same relay-handoff and relaunch-team registry lines as root (the canonical text lives here and propagates).
- §4: added the "Delegation routing …" italic note the root carries and the template lacked (framework-generic, references manage Phase 2).
- §7: identity line now says "using `scripts/verify_identity.py --check`" (audit3 finding 14).
- Regeneration: `python scripts/sync_templates.py --write` → synchronized `skills/init-meta-project/resources/AGENTS.md` + `.agents/skills/init-meta-project/resources/AGENTS.md` (first run), then SKILL.md/reference mirrors for scan + relay-handoff (second run). Final: `--check` → "0 drift"; `--check --prompts` → "0 drift … 8 file(s)".

### hooks/README.md (§3 items 9–11)
- Item 9 — CSRF-Token Print Guard: denies any command printing/expanding `ANTIGRAVITY_CSRF_TOKEN` (`dispatch.py` constant at :688, guard `_token_guard_reason` :2025, wired :2230–2233); presence tests allowed (`dispatch.py:2018–2021`); stands before `META_PROJECT_ALLOW_RED_ZONE=1` (:2241); fail closed (:2226–2229).
- Item 10 — Agentapi Monopoly Guard: `agentapi new-conversation`/`send-message` are the intake dispatcher's monopoly (`AG_MONOPOLY_SUBCOMMANDS` :680); command-position matched incl. the `language_server(.exe) agentapi` wrapper (:669–671); unmatched caller treated as role chat, fail closed (`_agentapi_guard_reason` :2043–2166); mode read like the session guard, monopoly binds in `route`. The honest boundary is quoted VERBATIM from `skills/relay-handoff/references/dispatcher-loop.md:208`: "The honest boundary: these guards prevent casual disclosure and casual monopoly calls from a command line; they are not a sandbox — a role with a shell reaches the environment through code (python, node, a compiled program) and runs the carrier through variable indirection, a script file, an `-EncodedCommand` payload, code embedding or an unknown interpreter or launcher." (One clause added beyond the quote: the `push` helper never reads the token — `handoff_channel.py:1486–1489`.)
- Item 11 — what SessionStart injects (read-only, budget ≤ 4000 chars, `dispatch.py:289/:514–515`): state + facts digest, Epistemic Alert, Memory Advisory, Post-Compaction Grounding, the Antigravity identity block `Meta-Project Identity: actor=… | role=… | installation=…` or the UNRESOLVED fail-closed block (:410–446), and the relay banner `Handoff relay: N packet(s) pending — <role> (<count>); read with: python scripts/handoff_channel.py list --role <your role>` (:392–400, only when the scenario enables the relay, fail-closed :361–380).

### skills/scan-meta-project/SKILL.md
- Line 24 false claim replaced (smallest edit): "* Run after `init-meta-project` when the user asks to verify the fresh scaffold (init itself ends by recommending `manage-meta-project`)." — verified `grep -i scan skills/init-meta-project/SKILL.md` finds no invocation of scan; init's finalization recommends manage.

### templates/reports/manage_report.json (TDD: RED → GREEN)
- RED first: added `TestManageReports.test_manage_template_carries_schema_keys` to `tests/test_manage_reports.py` — asserts the template carries `changes[]` (well-formed per `_normalize_declared_changes`, the engine's own model) and `launch`, and still passes strict `validate_report`. RED confirmed: 1 run, 1 failure ("'changes' not found"). After the template edit: the whole `TestManageReports` class GREEN (11 tests OK).
- Template additions, shaped from the engine: `"changes": [{"kind": "set_orchestration", "installation": "ag-main"}]` (kind vocabulary `scripts/_report_intake.py:1131–1132`; field set `scripts/_report_models.py:137–139`), placed after `bindings` like `create_manage_report` orders it (`_report_intake.py:443`); `"launch": {binding, interaction_mode, models, roles}` at the end (engine appends it last, `_report_intake.py:447–449`), validated by `validate_launch_section` (`_report_models.py:508–674`): binding `orchestrator-hosted`, `interaction_mode: route` (`VALID_INTERACTION_MODES = ("route","chain")`, `_common.py:143`), models/roles covering the same three bound roles, per-role `session_id` (Antigravity conversation UUID regex, `_report_models.py:103–106`), `model` equal to the models map (real value `antigravity/default` taken from the repository's own recorded launches in `.agents/reports/`), `activation: verified`, `attempts: 1`.
- Engine verdict on the audit claim: real. `changes` is read at create/intake (`manage_reports.py:692/:729`), `launch` is optional-but-validated (`_report_models.py:822–832`); unknown top-level keys are not rejected, so the example was silently behind the schema, not invalid. The dispatcher's doubt ("some keys do not exist in the engine") was checked and does not hold for `changes`/`launch`/models; nothing outside these was added.

### skills/relay-handoff (frontmatter + references/channel-protocol.md)
- SKILL.md frontmatter description now names the third carrier: "or the app's own agentapi CLI (the push helper, Antigravity orchestrator-hosted)" — body already documented it (SKILL lines 57–61, 133–141); no flags or `conv-*` named. 166 → 167 lines.
- channel-protocol.md: added the `antigravity-agentapi` provider row (preconditions verified against `SENDER_DELIVERY_PROVIDERS = ("zcode-session", "antigravity-agentapi")` and `PROVIDER_PRECONDITIONS` at `handoff_channel.py:112/:118–121`); closing paragraph now reads "`zcode-session` and `antigravity-agentapi` are sender-push providers". Both files in skills/ and their `.agents/skills/` mirrors re-synced (`--write`), 0 drift.

### templates/project_knowledge/* and templates/team/*
- Verified current, NO edits. `tasks.md` carries the Assignment/mode/status ledger rules and `close-probe` forms; `boundaries.md` carries `Red-Zone Policy: ask` and the `.agents/handoffs/**` Green entry; `observations.md`/`weak_spots.md`/`architecture.md` match the skills; `team/system_prompt.md` names both carriers (ZCode session tools + Antigravity `agentapi`), the chain four-tool red line and the mode-source rule 15; `profile.md`/`notes.md` placeholders current; `global/AGENTS.md` carrier-neutral. This matches audit3 §2 "Verified OK" — reproduced, nothing to fix. `--check --prompts` stays at 0 drift.

### SKILL.md frontmatter/triggers of the other in-scope skills (task 7)
- Reviewed init, scan, ground, tune, update, record-observation, sync-architecture, triage-incident (read): descriptions accurate, trigger phrase sets cover plausible wordings incl. Russian triggers. Audit3 reached the same verdict ("Minor, noted, no change required") — reproduced; only relay-handoff needed the carrier (done above). No edits beyond relay-handoff.
- Line counts (`wc -l skills/*/SKILL.md`): decommission 109, ground 97, init 157, **manage 234 (budget ≤ 240 — untouched)**, record-observation 69, relaunch-team 61, **relay-handoff 167 (was 166)**, scan 126, sync-architecture 44, triage-incident 85, tune 102, update 130. Total 1381.

## 2. Verification results

| Check | Result |
|---|---|
| `python scripts/sync_templates.py --check` | 0 drift |
| `python scripts/sync_templates.py --check --prompts` | 0 drift, 8 file(s) |
| `python -m unittest tests.test_integrity tests.test_wave_s_contracts tests.test_docs_invariants` | 83 tests, OK (green, no failures to attribute) |
| `tests.test_manage_reports.TestManageReports` | 11 tests OK; new schema-keys test RED (1 failure) before the template edit, GREEN after |
| `python scripts/check_boundaries.py --boundaries .agents/project_knowledge/boundaries.md --diff HEAD --allow-red-zone` | 18 files conform, rc=0 |
| `git status --short` | my scope + regenerated copies only (other lanes' README/CONTRIBUTING/docs/index.html/tests files belong to the other editors) |
| Line endings | all edited files LF, trailing newline, UTF-8 (checked byte-wise) |

## 3. Template divergences deliberately left

- Template §2 stays generic placeholders vs root's filled meta-map — canonical per-role (template = scaffold, root = filled instance).
- Template §3 "When to consult" wording is generic ("data schemas, module boundaries…") vs root's framework-specific wording — intentional genericity.
- Template §5 has no "Full Test Battery" entry — `tests/run_parallel.py` ships with this repository only (absent from `_update_bundle.py`, `sync_dist_branch.py`, `templates/release_manifest.json`); the entry is marked "(this repository)" in the root.
- Template §7 heading lacks the `(.agents/team/)` suffix and its roster is the `{{TEAM_ROSTER}}` placeholder — intentional (downstream repos have no `.agents/team/` at scaffold time); only the `--check` wording was aligned.
- §1 North Stars: template carries the four framework-invariant stars + placeholders; root adds its three project-specific stars — intentional.

## 4. Left for wave 2 / other lanes

- `skills/manage-meta-project/SKILL.md:176` `deconflict --apply` missing required flags — manage skill excluded from this lane (in flux); audit3 has the full corrected form.
- `check_boundaries.py` sanction flags undocumented in user-facing docs — README lane.
- hooks/README.md §2 zcode matrix row vs caveat 5 (`.zcode/config.json` workspace trust) — audit marks UNVERIFIED; needs a live ZCode Desktop check, left untouched.
- `conv-*` subcommands of `handoff_channel.py` and the hybrid carrier semantics — Assignment 10 in flight; channel-protocol.md row to re-check after it lands (per task instruction).
- `templates/release_manifest.json` version bump to `1.0.0`/`stable` — release step (owner's word), noted in audit3 as release mechanics.
- init SKILL.md:100–101 fallback outline numbering (audit3 finding 15, cosmetic) — left: init skill body is dense but the file is not in flux; judged out of minimal-diff scope for this lane, reported for the dispatcher to decide.

## 5. Audit findings judged wrong / not reproduced

- Audit3 §2 claimed sections "3, 4, 5, 6, 8 are textually identical between the two except where noted" — not exact: template §4 lacked the root's "Delegation routing" note (fixed) and template §5 lacks the battery entry (deliberate, see §3). The §7 divergence itself was reproduced correctly.
- Audit1 §2.4 proposed "about 6–12x faster" for the battery claim; the CHANGELOG's own conservative figure is "more than 7x" with the raw numbers — I used the CHANGELOG's wording and numbers verbatim (measured claims only).
- No audit finding in my scope proved unreproducible: every file:line checked matched the tree (dispatch.py:393–443/:2221–2238, handoff_channel.py:112/:118–121, _report_models.py:88/:103–106/:508, manage_reports.py:692/:729, dispatcher-loop.md:208, scan SKILL:24, channel-protocol.md:43–54).
