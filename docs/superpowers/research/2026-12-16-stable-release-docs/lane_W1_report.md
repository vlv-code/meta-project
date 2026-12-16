# Lane W1 Report — user-facing documents (README, CONTRIBUTING, CHANGELOG, docs/*.md)

Lane W1 of plan `docs/superpowers/plans/2026-12-16-stable-release-docs.md`. Worktree `meta-project-release-docs`, branch `docs/stable-release-1.0.0` (base dev `541ba05`). Only the files listed in the lane scope were edited; no commits, no branch ops. Files edited by other lanes in the same worktree (AGENTS.md, docs/index.html, hooks/README.md, skills/**, templates/**, manifests, tests/**, .agents/**) were not touched by this lane.

## 1. Files changed (all edits EN/RU mirrored)

### README.md / README.ru.md (line-locked parity held: 350/350 → **382/382**)
- **:15** Entry block: Policy link now the absolute dev-branch URL `https://github.com/vlv-code/meta-project/blob/dev/.agents/project_knowledge/boundaries.md`. Everything else in the block byte-identical (trailing double-space preserved). The template copies of the block were NOT touched (W2 owns them; for downstream repos the relative link is right).
- **:48** Installation intro now names Claude Code, ZCode, Google Antigravity, Cursor, Codex, Gemini CLI, Agent Plugins.
- **:58–64** New `### ZCode`: same plugin package as Claude Code — marketplace named `meta-project`, source `https://github.com/vlv-code/meta-project.git`, plugin `meta-project`; local hooks via `python hooks/install.py install --harness zcode`. No plugin-manager command invented (none exists in the repo). RU twin :58–64.
- **:66–77** New `### Google Antigravity (native plugin manifest)`: repository-root `hooks.json` is the native Antigravity plugin manifest (`meta-project-guard`: SessionStart, PreToolUse with `--red-policy ask`, PostToolUse, PreInvocation — verified against the file); local hooks via `python hooks/install.py install --harness antigravity`; on `orchestrator-hosted` the `relay-handoff` skill delivers Handoff Packets via the app's own `agentapi` CLI (`push` helper of `scripts/handoff_channel.py`). No `push` flags, no `conv-*` commands documented. RU twin :66–77.
- **:229** `check_boundaries.py` gains the CI maintainer-sanction sentence (`--sanction-file` + `--sanction-base-sha` + `--sanction-actor`, verified against the pre-push base SHA and the authorized maintainer — the `CODEOWNERS` owner). Verified: the three flags exist in `--help`; `SANCTION_AUTHORIZED_ACTORS = frozenset({"vlv-code"})` with the in-code comment "the CODEOWNERS owner".
- **:237–240** Scripts list: added `record_step.py`, `dist_battery.py`, `handoff_channel.py`, `sync_dist_branch.py` (one truthful line each, verified against each script's `--help`); handoff_channel/sync_dist_branch are marked internal (relay support / sync-dist workflow backing).
- **:247** Honest-boundary paragraph after the hooks bullets, quoting the dispatcher-loop wording verbatim ("prevent casual disclosure and casual monopoly calls from a command line; they are not a sandbox — …"), plus the verbatim pointer to `skills/relay-handoff/references/dispatcher-loop.md` (exists at HEAD; skills/** is mirrored to `main`, so the link survives distribution). RU twin :247 is a faithful translation, not a stronger claim.
- **:268–269** Quickstart §2 rewritten: the stale manual 4-skill copy path is replaced by "install the full plugin or package — it ships all twelve skills", with the standalone-skill caveat (sync-architecture only; the other eleven need `scripts/` + `templates/`).
- **:293** Quickstart §4 gains the agent-team paragraph: canonical quad (intake dispatcher / dev-lead / quality-guardian / github-steward — verified against `skills/manage-meta-project/SKILL.md:94` "Canonical Quad"), dispatcher-only session tools under `route`, direct roster exchange under `chain` (ADR #27), `relay-handoff` gating (`handoff_relay: enabled`), `relaunch-team` recreating recorded chats.
- **:332–335** Testing section gains the `python scripts/dist_battery.py` acceptance-battery block.
- **:365** Versioning policy line added to Contributing: EN copy is the exact CONTRIBUTING.md:89 wording; RU copy is the exact CHANGELOG.md:7 wording (policy not restated differently).
- **:176, :187** Glossary fixes: North Stars canonical source → `templates/AGENTS.md (§1)` with the philosophy doc kept as rationale; Harness examples now include Google Antigravity.

### CONTRIBUTING.md / CONTRIBUTING.ru.md (parity held: 118/118 → **142/142**)
- **:23–90** Repository tree rebuilt from the actual tree: 13 public scripts (+ one `_*.py` private-helpers line), 12 skills, new `hooks/` entry (dispatch.py, hooks.json, install.py, README.md), `templates/reports/` + `templates/release_manifest.json`, and the root plugin manifests (plugin.json, hooks.json, .claude-plugin/, .cursor-plugin/, gemini-extension.json).
- **:101–103** Skill-body headings: both twins now name the English canonical headings `## When to invoke skill` / `## Execution steps` and say they are what all twelve skills use (verified 12/12 on disk). The EN "(or `## When to Invoke`)" variant parentheticals were dropped so both twins say the same thing.
- **:121** Parallel runner one-liner `python tests/run_parallel.py` added to §4 in both twins.
- **RU :88** The versioning-policy duplicate **was reproduced and fixed**: line 88 carried the current policy followed on the same line by an older variant ("…только в следующий минорный релиз…"); the outdated second copy is deleted, the remaining copy is identical to CONTRIBUTING.md:93 and CHANGELOG.md:7. (The dispatcher could not reproduce this finding; this lane reproduced it verbatim.)

### CHANGELOG.md (448 → **478 lines**)
- **:11–31** `## [Unreleased]` moved to the top (right after the policy block) and filled with the changes of the four dev commits since v1.0.0-beta.8 (dev-side range `d4b3d8b..HEAD`, see §4 below): Added (ag-main orchestrator-hosted binding + launch reports + F0 env isolation, 8020a79; `verify_identity.py --json`, a5ea3b6), Changed (`--check --actor` runs full registry+conversation verification, a5ea3b6), Fixed (manage_reports utf-8-sig BOM inputs fail-closed rc=1, a5ea3b6; push dispatcher monopoly, 283587c; two-phase Antigravity launch — Phase A `read_file` / Phase B `send_message`, `antigravity/default` placeholder, stdout truncation, carrier limits kept, 283587c), Internal (Assignment 9 knowledge records, Step 348 tail + Steps 349–355, 541ba05). No `[1.0.0]` heading; no hybrid-carrier text. Every bullet checked against `git show` of the commit (commit bodies and diffs); file style kept (no commit hashes in bullets, RU prose, EN headings).
- **Planned bullets decision:** the two «В планах» bullets stay under `[Unreleased]` (Keep a Changelog convention), and the verbatim duplicate `### Planned` subsection inside `[1.0.0-alpha.9]` is deleted.
- **:461–478** Link-reference block appended: `[unreleased]` compare link (`v1.0.0-beta.8...HEAD`) plus `releases/tag/` links for all 17 tags verified by `git tag -l` (alpha.1–alpha.9, beta.1–beta.8), newest first. `[1.0.0-alpha]` got no link: the CHANGELOG lists a `[1.0.0-alpha]` heading but `git tag -l` shows **no `v1.0.0-alpha` tag exists** — fabricating a link was not allowed.

### docs/*.md (top-level records)
- **decisions_and_roadmap.md :300** §7 banner now reads "Snapshot as of v1.0.0-alpha.1, amended through 2026-11-23 (закрытия ADR #21–#23 внесены в текст после alpha.1)…"; **:306** ADR-numbering note added under §7.1: ADR #24 does not exist, the number was skipped and never used (verified: `git log --all -S "ADR #24"` empty; no mention in either doc), numbering continues at #25 in the EN canon. Minimal truthful note instead of renumbering.
- **decisions_and_roadmap.en.md :11** same ADR-#24 numbering note (EN); **:119–121** new `## 3. Roadmap Pointer` — the EN doc stays the canonical ADR/lessons summary and points to the RU provenance document §11 for the roadmap, noting that `docs/superpowers/**` plan links are dev-only (verified against `DIST_PATHS`/`DIST_EXCLUDE_PATHSPECS` in `scripts/sync_dist_branch.py`: `docs` is mirrored minus superpowers/archive, so §11 itself does travel to `main`). Test-locked ADR set (#14–#23, #25–#28) untouched; `tests.test_docs_invariants` green.
- **framework_philosophy_and_vision.md :104–109** §3.3 hook paths corrected to the installed matrix (hooks/README.md §2 + `hooks/install.py install --help`): claude-code/zcode → `.claude/settings.json`; cursor → `.cursor/hooks.json`; codex → `.codex/hooks.json`; gemini → `.gemini/settings.json`; copilot → `.github/hooks/meta-project.json`; antigravity → `.agents/hooks.json` or plugin-root `hooks.json`. **:19** §1.2 gains the one-line note that the canonical word-locked North Stars list lives in §1 of the passport (`templates/AGENTS.md`) and the list below is a conceptual projection.
- **primitives.md :9–13** the dead `tests/test_gwave_d.py` lock pointer replaced: symbols are import-level (verified: `inspect_repository` inspect_meta_project.py:449, `evaluate_actor_admission` verify_identity.py:155, `record_observation` record_obs.py:243, `evaluate_manage_intake` defined in `_report_intake.py` and re-exported by manage_reports.py:41,168,190); regression coverage now lives in the domain test modules (naming only files verified to reference the symbols: test_inspect_meta_project, test_manage_reports, test_audit_regressions and others). **:45–47** Implementation pointer re-pointed to `scripts/_report_intake.py::evaluate_manage_intake` (re-exported by `manage_reports.py`).
- **temporary_overrides.md :3, :9, :33** snapshot banner added ("живых временных переопределений нет"), both headings renamed to «Оверрайд (закрыт)».
- **release_notes_v1.0.0-alpha.8.md :1–4** draft banner replaced by a published/snapshot stamp (tag `v1.0.0-alpha.8` exists; CHANGELOG date 2026-11-19); **:37** broken link fixed `CHANGELOG.md` → `../CHANGELOG.md`.
- **release_notes_v1.0.0-alpha.1.md :3** one-line snapshot banner added (2026-11-10).
- **test_report_orchestration_team.md :3** snapshot banner added (created in the initial v1.0.0-alpha.1 commit `4bfa91c`); **:31** the `.agents/team/archive/...` link is now marked «(доступно только в ветке `dev`)».
- **NOT created:** `docs/release_notes_v1.0.0.md` (written after the carrier lands, per instructions).

## 2. Test change — none needed (explicit statement)

Before touching the entry block, both locking tests were read. `tests/test_docs_invariants.py` (`TestReadmeParityAndIntegrity`) demands only the `META-PROJECT:ENTRY:BEGIN/END` markers, section presence, line parity and anchor validity; `tests/test_lifecycle_acceptance.py::test_scenario_9_readme_entry_without_skills` demands the markers, "AGENTS.md" and the inspect command in README.md. **No test demands byte-equality between the framework README block and the template block, so the audit's conditional ("change the test first") did not trigger: RED count 0, GREEN count 0 — no test was edited, weakened, or re-contracted.** `templates/AGENTS.md` keeps the relative Policy link (another lane owns it); the two blocks are intentionally no longer identical, and no test objected.

## 3. Verification results

- `wc -l README.md README.ru.md` → **382 / 382** (equal). `CONTRIBUTING.md CONTRIBUTING.ru.md` → **142 / 142**.
- `python -m unittest tests.test_docs_invariants tests.test_integrity` → **42 tests OK** (5.1 s).
- `python -m unittest tests.test_lifecycle_acceptance` → **17 tests OK** (20.3 s).
- Link sweep over every edited document (script over `\[\]\(\)` targets): all relative links resolve on the worktree tree; the only flagged candidates in `test_report_orchestration_team.md` (:60, :78) are inline code spans, not links — false positives. New README links avoid `main`-dead targets: `skills/**`, `docs/**`, `templates/**` are all mirrored (`DIST_PATHS` verified); the `.agents/**` Policy link is the absolute dev URL.
- Files end with a newline, no CR introduced (checked programmatically), UTF-8.
- Full battery NOT run (dispatcher's job).

## 4. Facts verified with

`python scripts/record_step.py --help`; `python scripts/dist_battery.py --help`; `python scripts/handoff_channel.py --help`; `python scripts/sync_dist_branch.py --help`; `python scripts/check_boundaries.py --help`; `python hooks/install.py --help` / `install --help`; `git tag -l`; `git log --oneline d4b3d8b..HEAD`; `git show` of 8020a79, a5ea3b6, 283587c, 541ba05; `grep -n SANCTION_AUTHORIZED_ACTORS scripts/check_boundaries.py`; `DIST_PATHS` in `scripts/sync_dist_branch.py`; `cat .claude-plugin/marketplace.json plugin.json hooks/hooks.json hooks.json`; skill-heading grep (12/12 `## When to invoke skill`, 12/12 `## Execution steps`); `git log --all -S "ADR #24"` (empty); `git log --follow --diff-filter=A -- docs/test_report_orchestration_team.md` (4bfa91c, initial alpha.1).

**Tag-range note:** the tags are cut on the `main` mirror by the sync bot, so the literal `git log v1.0.0-beta.8..HEAD` walks the whole dev lineage; the tag message records "Source: origin/dev @ d4b3d8b", making `d4b3d8b..HEAD` the correct dev-side range — it yields exactly the audit's four commits (8020a79, a5ea3b6, 283587c, 541ba05).

## 5. Left for wave 2 / release day

- Status badge + Alpha warning flip in both READMEs **together with** `templates/release_manifest.json` (test-locked badge==manifest parity) — release-day step.
- `## [1.0.0]` CHANGELOG heading (converted from the current `[Unreleased]`) and `docs/release_notes_v1.0.0.md` — after the carrier lands.
- Everything touching the hybrid carrier (channel-protocol provider table, README final pass on the relay/install sections).
- hooks/README.md guard entries (§3.9/§3.10) — another lane's file; the README now carries the honest boundary and links to dispatcher-loop.md, which stays the verbatim source.

## 6. Audit findings not reproduced / judged wrong

1. **CONTRIBUTING.ru.md:88 duplicate versioning policy** — dispatcher could not reproduce; **this lane reproduced it** (two concatenated policies on one line) and fixed it.
2. **Audit §6 draft link list includes `[1.0.0-alpha]`** — judged wrong: no such tag exists (`git tag -l`); the link reference was omitted, the heading stays.
3. **Audit 2.1 "README 351/351 lines"** — actual 350/350 at HEAD (cosmetic; parity invariant unaffected).
4. **Audit 2.13 flagged only the `.agents` link in the orchestration report** — my sweep confirms no *other* real broken links in that file (the README mentions there are inline code, not links).
5. **Audit §4 draft for record_step mentions "fail-closed actor check"** — confirmed true (help text and AGENTS.md §5 wording); the README bullet keeps it.

## 7. Final counts

- README.md **382** / README.ru.md **382** (was 350/350, +32 each, parity locked).
- CONTRIBUTING.md **142** / CONTRIBUTING.ru.md **142** (was 118/118).
- CHANGELOG.md **478** (was 448); docs/decisions_and_roadmap.md **667→669**; docs/decisions_and_roadmap.en.md **114→121**; docs/primitives.md **68→72**; philosophy **167→169**; the four record docs grew by their one/two-line banners and the alpha.8 title swap.
