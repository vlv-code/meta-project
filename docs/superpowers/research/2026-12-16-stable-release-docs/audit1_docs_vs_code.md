# Audit 1: user-facing documents vs the code (meta-project, branch dev, HEAD 541ba05)

Auditor: read-only documentation audit. All claims verified against the working tree at HEAD `541ba05` (scripts `--help`, source greps, manifests, hooks manifests, workflows, `.agents/meta-project.json`, `git ls-tree main`, `git log v1.0.0-beta.8..HEAD`). Nothing in the repository was created, modified, or deleted; no state-changing git command was run; the test battery was not run.

Legend: severity HIGH = a user of the stable release is misled or blocked; MEDIUM = factually wrong but recoverable from context; LOW = cosmetic/editorial.

---

## 1. Summary table

| Area | WRONG | STALE | MISSING | INCONSISTENT |
|---|---|---|---|---|
| README.md + README.ru.md | 0 | 2 | 3 | 1 |
| CONTRIBUTING.md + CONTRIBUTING.ru.md | 1 | 2 | 2 | 1 |
| CHANGELOG.md | 1 | 0 | 2 | 1 |
| AGENTS.md (root, as reference doc) | 0 | 3 | 0 | 4 |
| docs/decisions_and_roadmap.md (RU canon) | 0 | 0 | 0 | 1 |
| docs/decisions_and_roadmap.en.md (EN canon) | 0 | 0 | 0 | 1 |
| docs/framework_philosophy_and_vision.md | 0 | 1 | 0 | 1 |
| docs/primitives.md | 0 | 2 | 0 | 0 |
| docs/temporary_overrides.md | 0 | 0 | 0 | 1 |
| docs/release_notes_v1.0.0-alpha.1.md | 0 | 0 | 0 | 0 |
| docs/release_notes_v1.0.0-alpha.8.md | 1 | 1 | 0 | 0 |
| docs/test_report_alpha_skill.md | 0 | 0 | 0 | 0 |
| docs/test_report_orchestration_team.md | 0 | 0 | 0 | 1 |
| docs/audit_38deed9_regressions_baseline.md | 0 | 0 | 0 | 0 |
| docs/backlog-astra-dispositions.md | 0 | 0 | 0 | 0 |
| Distribution parity (dev vs main, cross-cutting) | 0 | 0 | 0 | 1 |
| **Total** | **3** | **11** | **7** | **13** |

34 findings. Not counted above (adjacent scope, listed in Coverage gaps): hooks/README.md lacks entries for the two beta.8 guards; release-time badge/warning updates for 1.0.0.

---

## 2. Per-document findings

### 2.1 README.md / README.ru.md (treated as one; both verified)

| file:line | sev | what it says | evidence | proposed fix |
|---|---|---|---|---|
| README.md:48 (RU:48) | MEDIUM | "Install Meta-Project as a plugin or package across Claude Code, Cursor, Codex, Gemini CLI, or Agent Plugins" — no ZCode, no Antigravity installation path, although both are first-class harnesses (registry has `ag-main`/`antigravity` and `zc-main`/`zcode`; hooks support all 7 harnesses; a ZCode plugin cache `~/.zcode/cli/plugins/cache/meta-project/meta-project/1.0.0-beta.7` exists on this machine) | `.agents/meta-project.json` installations; hooks/README.md §2 matrix; hooks.json vs hooks/hooks.json | Add two Installation subsections "ZCode" and "Google Antigravity" — wording drafted in §4 Coverage gaps |
| README.md:243–245 (RU:243–245) | MEDIUM | Quickstart §2: "Copy the meta-project skills (`init-meta-project`, `manage-meta-project`, `decommission-meta-project`, `ground-meta-project`) to your agent environment's skill directory" — a manual 4-skill copy path that predates the plugin channels and the 12-skill catalog (triage-incident, scan, tune, update, record-observation, sync-architecture, relay-handoff, relaunch-team absent) | `ls skills/` = 12 skills; Installation section already covers plugin channels | Rewrite to point at the plugin install, or list all 12 with the same standalone-skill caveat as line 73; EN+RU |
| README.md:207–217 (RU:207–217) | MEDIUM | `scripts/` component list has 9 entries; `record_step.py`, `handoff_channel.py`, `dist_battery.py`, `sync_dist_branch.py` are absent (record_step is the ledger tool every orchestrator-hosted user needs; dist battery is the acceptance battery) | `ls scripts/`; `python scripts/record_step.py --help`; `python scripts/dist_battery.py --help` | Add bullets for `record_step.py` and `dist_battery.py` (wording in §4); `handoff_channel.py`/`sync_dist_branch.py` may stay internal, but say so |
| README.md:7 + 21–25 (RU:7 + 21–25) | LOW (release-time) | Badge "Status: Alpha ... 1.0.0--beta.8" and warning "Active Development & Work in Progress (Alpha)" — correct today (release_manifest.json `framework_version: 1.0.0-beta.8`), must change for 1.0.0 | templates/release_manifest.json; tests/test_integrity.py::test_readme_status_badges_match_manifest_version locks badge == manifest version | At release: badge → `Status-1.0.0-blue`, warning block → stable wording (draft in §4). Note the lock test: badge and manifest must move together |
| README.md:158 (RU:158) | LOW | Glossary: "North Stars — canonical source: Framework Philosophy and Vision (RU)" — but the word-locked North Stars list lives in §1 of every passport copy (root AGENTS.md, templates/AGENTS.md); the philosophy doc carries a different 7-item "fundamental invariants" list (its §1.2), not the passport canon | AGENTS.md §1 (9 bullets); docs/framework_philosophy_and_vision.md §1.2 (7 items); ADR #28 word-lock | Point the glossary row to `templates/AGENTS.md` (§1) and keep the philosophy doc as the rationale source. EN+RU |
| README.md:169 (RU:169) | LOW | Glossary: "Harness — (Claude Code, Cursor, Windsurf, ZCode, ...)" — Antigravity, the primary harness of the project, is not named | `--help` of inspect_meta_project: "antigravity, zcode, or auto"; registry harness ids | Add Antigravity to the examples. EN+RU |

Verified-correct README claims (no action): 8 canonical states and their strategy names (`scripts/_inspect_classifier.py:20–47`); 5 capability dimensions; `--harness/--installation/--json/--read-only/--facts-digest` flags; `--audit-tree`/`--install-hook`/`META_PROJECT_ALLOW_RED_ZONE=1`; compact_memory `>20 rows`, `[pin]`, `msvcrt/fcntl` (`scripts/compact_memory.py:228,342–343,73–93`); record_obs `--actor-id` and the 16-category vocabulary (`scripts/record_obs.py:29`, 16 categories counted); triage_incident's six subcommands; manage_reports `latest`/`verify --type {init,manage,update,tune}`; update engine `check/plan/apply/restore` + `--adopt-existing`; hooks/install.py harness set (7 + git pre-commit, matches hooks/README.md §2); `sync-architecture` as the single standalone skill ("the other eleven" — 12 skills, sync-architecture SKILL.md references no script); relay-handoff and relaunch-team descriptions match SKILL.md gates; glossary anchors and TOC anchors resolve (test-locked, re-checked manually); the Entry block matches AGENTS.md §8.

### 2.2 CONTRIBUTING.md / CONTRIBUTING.ru.md

| file:line | sev | what it says | evidence | proposed fix |
|---|---|---|---|---|
| CONTRIBUTING.ru.md:88 | HIGH | The versioning policy appears TWICE in one line: the current text, then a second "**Политика версионирования:** ... ломающие изменения вносятся только в следующий минорный релиз с заметкой о миграции" — an outdated variant contradicting the first | line 88 contains two consecutive `**Политика версионирования:**` paragraphs; EN twin CONTRIBUTING.md:89 has one | Delete the second (older) copy, keep the one identical to CONTRIBUTING.md:89 and CHANGELOG.md:7. The doc-lock test `test_versioning_policy_declared` keeps passing |
| CONTRIBUTING.ru.md:81–82 | HIGH | Mandatory skill body sections are given in Russian: "`## Когда вызывать навык`", "`## Порядок выполнения`" | all 12 `skills/*/SKILL.md` carry English `## When to invoke skill` / `## Execution steps` (grep: 12 EN, 0 RU); the format canon is English since alpha.1 ("Полный перевод ... на английский язык как канонический", CHANGELOG alpha.1) | Replace with the English headings (same as CONTRIBUTING.md:81–82), e.g. "`## When to invoke skill`", "`## Execution steps`". This is also a parity divergence between the twins |
| CONTRIBUTING.md:31–38 (RU:31–38) | MEDIUM | Repository tree lists 8 scripts: check_boundaries, compact_memory, inspect_meta_project, manage_reports, record_obs, sync_templates, update_meta_project, verify_identity | `ls scripts/` shows 13 public scripts; missing: triage_incident.py, record_step.py, handoff_channel.py, dist_battery.py, sync_dist_branch.py | Add the five scripts to the tree in both twins (at minimum `triage_incident.py` and `record_step.py`, which contributors will meet in CI and reviews) |
| CONTRIBUTING.md:40–48 (RU:40–48) | MEDIUM | Skills tree lists 9 skills | `ls skills/` = 12; missing: triage-incident, relay-handoff, relaunch-team | Add the three directories to the tree in both twins |
| CONTRIBUTING.md:23–64 (RU:23–64) | MEDIUM | The tree has no `hooks/` entry (dispatch.py, install.py, hooks.json) and no plugin manifests row | `ls hooks/`; plugin.json, hooks.json, .claude-plugin/, .cursor-plugin/, .agents/plugins/, gemini-extension.json at root | Add `hooks/` (3 files) and a "plugin manifests" line to the tree in both twins |
| CONTRIBUTING.md:97 (RU:97) | LOW | Only the serial runner is given: `python -m unittest discover ...` | README:305 and AGENTS.md:91 document `python tests/run_parallel.py` (~2 min vs ~12) | Add the parallel one-liner: "Fast parallel run: `python tests/run_parallel.py`" |

Verified-correct: SemVer policy text (test-locked tokens present in both twins); PR workflow targeting `dev` with `main` mirrored by the sync workflow (ADR #23; `.github/workflows/sync-dist.yml` `on: push branches: [dev]` exists); the contributor dogfooding note (matches main tree: `.agents/**` excluded — see Distribution parity below); `.github/ISSUE_TEMPLATE/` and `pull_request_template.md` exist.

### 2.3 CHANGELOG.md

| file:line | sev | what it says | evidence | proposed fix |
|---|---|---|---|---|
| CHANGELOG.md:45 | HIGH | `## [Unreleased]` sits between `[1.0.0-beta.7]` (line 21) and `[1.0.0-beta.6]` (line 53) — not at the top, although the file declares "Формат основан на Keep a Changelog" (line 5) | Keep a Changelog: Unreleased is the first section; the four commits since v1.0.0-beta.8 have no home at the top | Move `[Unreleased]` to the top (directly under the policy block) and put the beta.8→1.0.0 changes there; convert to `[1.0.0]` at tag time. The doc-lock test `test_release_headings_parsable` skips the unreleased tag, so the move is test-safe |
| CHANGELOG.md | HIGH | No `[1.0.0]` entry yet | `git log v1.0.0-beta.8..HEAD` = 4 commits (8020a79, a5ea3b6, 283587c, 541ba05), none reflected | Drafted entry in §6 below |
| CHANGELOG.md (no link references at file end) | MEDIUM | No compare/tag link references (`[1.0.0-beta.8]: https://github.com/...`) — Keep a Changelog convention | file ends at the `[1.0.0-alpha]` entry, line 449 | Add a link-reference block for all tags plus the new `[unreleased]`/`[1.0.0]` compare links (see §6) |
| CHANGELOG.md:183–185 (inside `## [1.0.0-alpha.9]`) | MEDIUM | A dated release entry carries `### Planned / В планах` with two bullets, duplicated verbatim in `[Unreleased]` (lines 47–49) | Keep a Changelog: planned items belong to Unreleased, not to a dated release | Delete the `### Planned` subsection from `[1.0.0-alpha.9]` (the [Unreleased] copy already carries it) |

Verified-correct: policy line (line 7) matches CONTRIBUTING twins and the test tokens; heading dates parse and match tags ([1.0.0-beta.8] - 2026-12-16 = commit date); the beta.8 entry's carrier/guard description matches the code seam (`SENDER_DELIVERY_PROVIDERS`, guards in hooks/dispatch per hooks/README §3). Note for 1.0.0: after the release, the beta sentence of the policy line becomes historical — it may stay as-is (it is token-locked by tests); optionally append "`1.0.0` — первый стабильный релиз; далее — строгое SemVer" without removing the locked tokens.

### 2.4 AGENTS.md (root — as a reference document)

| file:line | sev | what it says | evidence | proposed fix |
|---|---|---|---|---|
| AGENTS.md:20 | MEDIUM | §2 meta-map: `skills/` enumerated as 10 skills | `ls skills/` = 12; §4 of the same file describes 12 (incl. relay-handoff, relaunch-team) | Add `relay-handoff`, `relaunch-team` to the §2 enumeration (or write "12 skills, see §4") |
| AGENTS.md:21 | MEDIUM | §2: "Canonical Templates: `templates/` (`templates/AGENTS.md`, `templates/project_knowledge/`, `templates/team/`)" | `ls templates/`: also `global/`, `reports/` (4 report schemas), `release_manifest.json` | Extend to `(templates/AGENTS.md, templates/global/, templates/project_knowledge/, templates/team/, templates/reports/, templates/release_manifest.json)` |
| AGENTS.md:22 | MEDIUM | §2: "CI/CD & Ownership: `.github/workflows/ci.yml`, `.github/CODEOWNERS`" | `.github/workflows/` also has `release.yml` (tag `v*` → publish) and `sync-dist.yml` (dev → main mirror) | Add both workflows; they are load-bearing for the release process |
| AGENTS.md:24 | MEDIUM | §2 "Automation Scripts" lists 12 scripts; `scripts/record_step.py` is absent — while §5 of the same file (lines 96–102) gives four record_step command patterns | `ls scripts/`; AGENTS.md:96–102 | Add `scripts/record_step.py` to the §2 list |
| AGENTS.md:59 | MEDIUM | §4 relay-handoff: "instantly on a harness with a channel (Claude Code) or with native session tools (ZCode, `orchestrator-hosted`)" | The Antigravity carrier exists since beta.8 (`antigravity-agentapi` provider + `push` doorbell; CHANGELOG beta.8 entry); README.md:205 names all three carriers | Extend to "... or via the app's `agentapi` CLI (`push`) on an Antigravity `orchestrator-hosted` installation, otherwise at the next session start" |
| AGENTS.md:60 | LOW | §4 relaunch-team: "OPTIONAL (installation binding `orchestrator-hosted`)" — omits the second gate | skills/relaunch-team/SKILL.md:6–7: "(installation binding `orchestrator-hosted`, scenario `handoff_relay` enabled)"; README.md:206 names both | Add "scenario `handoff_relay: enabled`" |
| AGENTS.md:91 | LOW | §5: "about 2 minutes instead of 12" for `tests/run_parallel.py` | CHANGELOG alpha.9: "более чем в 7 раз (с ~12–13 мин до ~55–60 с)"; roadmap §11.0 target "~35–55 с" | Re-word to "about 6–12x faster than the serial discover run" or re-measure and update |

Verified-correct: §4 triage subcommand list = `--help`; §5 flags exist (`--harness auto`, `--read-only`, `--json`, `--diff` alias of `--diff-target`, `--assignment-*`); §7 "four session tools" matches hooks/README §3.8 (SendToSession, OpenSession, WaitSessions, ReadSession) and ADR #27; Entry block §8 matches README. §7 role list vs the live team directory (8 profiles incl. `-zc` twins) — see §8 in-flux.

### 2.5 docs/decisions_and_roadmap.md (RU canonical)

Classification: **mixed** — §1–§6 dated record (marked "Исторический статус разделов 1–6"), §7–§9 dated records with snapshot banners, §10 dated incident record, §11 dated wave plan (lanes landed, items marked [x]). The ADR texts inside §7 are the living RU canon (test-locked via `test_highest_adr_matches_roadmap_contents` and `TestAdr23ClosureMarkers`).

| file:line | sev | what it says | evidence | proposed fix |
|---|---|---|---|---|
| docs/decisions_and_roadmap.md:300 | MEDIUM | §7 banner: "> Snapshot as of v1.0.0-alpha.1; superseded facts are kept for provenance." | §7 body contains facts dated later than alpha.1: ADR #21 "[РЕАЛИЗОВАНО И ПРИНЯТО 2026-11-15]" (=alpha.2), ADR #22 "[РЕАЛИЗОВАНО 2026-11-16]", ADR #23 with closures "[ЗАКРЫТО 2026-11-23]" and "[ЗАКРЫТО 2026-11-23, волна J]" | Update the banner to "Snapshot as of v1.0.0-alpha.1, amended through 2026-11-23 (ADR #21–#23 closures in place)" — the section is the living ADR canon, not a frozen alpha.1 snapshot |
| docs/decisions_and_roadmap.md (ADR numbering) | MEDIUM (shared with EN doc) | ADR #24 does not exist anywhere: §7 runs #14–#23, §7.3/P1.4 mentions #25, and the EN doc jumps #23 → #25 | `grep -rn "#24" docs/decisions_and_roadmap.md docs/decisions_and_roadmap.en.md` = empty | Either document the reserved/skipped number ("#24 reserved, not used") or renumber — silent gaps confuse readers who try to look ADR #24 up. UNVERIFIED why it was skipped |

Otherwise accurate; §11's plan claims are historical and the landed waves are marked. The doc honestly labels dev-only plan links ("план доступен только в ветке `dev`").

### 2.6 docs/decisions_and_roadmap.en.md (EN canonical)

Classification: **living reference** (test-locked by `TestEnglishDecisionsAndRoadmapCanon`).

| file:line | sev | what it says | evidence | proposed fix |
|---|---|---|---|---|
| docs/decisions_and_roadmap.en.md:9 (title of §1) and numbering | MEDIUM | "ADR #14–#23, ADR #25, ADR #26, ADR #27, ADR #28" — #24 skipped | same grep as above; `tests/test_docs_invariants.py:270–274` locks exactly this set (14–23, 25–28) — so the test bakes in the gap | Same fix as RU row: declare the skip or renumber (renumbering would require updating the test's `required_adrs` list) |
| docs/decisions_and_roadmap.en.md (absent sections) | LOW | The EN copy ends after the three incidents; no roadmap/backlog section exists in English (the "(Roadmap)" half of the RU document has no EN counterpart), and beta-era features (Antigravity carrier, push monopoly, launch protocol) have no ADR in either language | RU doc §11 exists; EN doc ends at §2.C; CHANGELOG beta.8 is the only carrier record outside in-flux skill references | For 1.0.0, either add a short EN "Roadmap pointer" section ("the wave roadmap lives in the RU provenance document §11") or an ADR #29 covering the Antigravity carrier decision; at minimum note the asymmetry in the EN preamble |

Verified-correct: contains all test-required ADRs (#14–#23, #25–#28), the three lessons, and the provenance link to the RU doc; ADR #27 glossary citation in README resolves here.

### 2.7 docs/framework_philosophy_and_vision.md

Classification: **living conceptual reference** (README glossary cites it for North Stars and Decision-RTL; updated for TDD-First per ADR #28) with a dated market survey (§4, "по состоянию на ноябрь 2026 года").

| file:line | sev | what it says | evidence | proposed fix |
|---|---|---|---|---|
| docs/framework_philosophy_and_vision.md:104 | MEDIUM | §3.3: "Claude Code / Cursor: `.claude/settings.json` (PreToolUse ...); Codex: `.codex/hooks.json`; Gemini CLI: `.gemini/settings.json` (`BeforeTool`); GitHub Copilot CLI: `.github/hooks/*.json`" | hooks/README.md §2 matrix: Cursor uses `.cursor/hooks.json` (`.claude/settings.json` is claude-code/zcode); Copilot uses `.github/hooks/meta-project.json`; Antigravity (`.agents/hooks.json` / plugin-root `hooks.json`) and ZCode are missing from the list entirely | Update §3.3 to the installed matrix: claude-code/zcode → `.claude/settings.json`; cursor → `.cursor/hooks.json`; codex → `.codex/hooks.json`; gemini → `.gemini/settings.json`; copilot → `.github/hooks/meta-project.json`; antigravity → `.agents/hooks.json` or plugin-root `hooks.json` |
| docs/framework_philosophy_and_vision.md:17–32 vs AGENTS.md §1 | LOW | §1.2 "Фундаментальные инварианты" is a 7-item list that does not match the passport's 9 North Star bullets (no Structural Canonicity, no Opportunistic Refresh as a separate bullet, extra File-Native/Code-over-Rituals) | AGENTS.md:7–17; templates/AGENTS.md §1; ADR #28 word-lock | Add one sentence: "Канонический список North Stars живёт в §1 паспорта (`templates/AGENTS.md`); ниже — концептуальная проекция" so the two lists cannot be read as competing canons |

### 2.8 docs/primitives.md

Classification: **living reference** (README glossary links it; the four primitives are working code).

| file:line | sev | what it says | evidence | proposed fix |
|---|---|---|---|---|
| docs/primitives.md:10 | MEDIUM | "Every referenced symbol is import-level and locked by `tests/test_gwave_d.py`" | `tests/` contains no `test_gwave_d.py` (Wave T consolidation removed it; `tests/test_docs_invariants.py:4` says it replaced the 8 historical doc-lock files incl. `gwave_d`) | Update the pointer to wherever the lock lives now. UNVERIFIED whether the symbol-level lock survived the consolidation — `tests/test_docs_invariants.py` does not check the four primitives symbols; tests/** are in flux this week, re-check after they land |
| docs/primitives.md:45 | LOW | "Implementation: `scripts/manage_reports.py::evaluate_manage_intake`" | The function is defined in `scripts/_report_intake.py:1298` since the Wave Z2 monolith split; `manage_reports.py` re-imports it (lines 41, 168, 190), so the import-level claim still holds | Re-point to `scripts/_report_intake.py::evaluate_manage_intake` (re-exported by `manage_reports.py`) |

### 2.9 docs/temporary_overrides.md

Classification: **dated record** (both overrides closed: statuses "ЗАКРЫТО (2026-11-16)" and "УТВЕРЖДЕНО (ПОСТОЯННОЕ ПРАВИЛО)").

| file:line | sev | what it says | evidence | proposed fix |
|---|---|---|---|---|
| docs/temporary_overrides.md:7, 31 | LOW | Section headings still say "Активный оверрайд" while both statuses are closed/permanent | lines 27 and 46 | Rename headings to "Оверрайд №1/№2 (закрыт)" or add a top banner "Живых оверрайдов нет"; mark the file as a snapshot |

### 2.10 docs/release_notes_v1.0.0-alpha.1.md

Classification: **dated snapshot**. No findings — claims are era-correct (47 tests, FUNDING.yml exists at `.github/FUNDING.yml`, links `../CONTRIBUTING.md`, `../README.md` resolve).

### 2.11 docs/release_notes_v1.0.0-alpha.8.md

| file:line | sev | what it says | evidence | proposed fix |
|---|---|---|---|---|
| docs/release_notes_v1.0.0-alpha.8.md:1,4 | LOW | Title says "draft notes, публикация при нарезке релиза"; warning says "публикуются при тегировании `v1.0.0-alpha.8` после Guardian приёмки" | Tag `v1.0.0-alpha.8` exists; five releases shipped since | Replace the draft banner with a published stamp ("Опубликовано: v1.0.0-alpha.8") or a "Snapshot" banner like the other historical docs |
| docs/release_notes_v1.0.0-alpha.8.md:37 | MEDIUM | "Полный список изменений: [`CHANGELOG.md`](CHANGELOG.md)" — the relative target from `docs/` resolves to `docs/CHANGELOG.md` | `docs/CHANGELOG.md` does not exist (CHANGELOG.md is at root; `git ls-tree main` confirms docs/ has no CHANGELOG) | Change to `../CHANGELOG.md` |

### 2.12 docs/test_report_alpha_skill.md

Classification: **dated snapshot** (marked "Snapshot as of v1.0.0-alpha (2026-11-06)"; references the pre-rename skill `init-project-agent`). No findings.

### 2.13 docs/test_report_orchestration_team.md

Classification: **dated record without a snapshot banner** (inconsistent with its peers: alpha-skill report, audit baseline and backlog dispositions all carry "> Snapshot as of ..." banners).

| file:line | sev | what it says | evidence | proposed fix |
|---|---|---|---|---|
| docs/test_report_orchestration_team.md:29 | LOW | Links `[.../notes.md](../.agents/team/archive/agent-intake-dispatcher/notes.md#L11)` — a `.agents/**` path | The link resolves on `dev` (file exists), but `.agents/**` is excluded from the distribution branch `main` (ADR #23), so the link 404s in the shipped tree; unlike decisions/backlog, this dev-only link is not marked | Add the marker used elsewhere: "(доступно только в ветке `dev`)", and add a "> Snapshot as of v1.0.0-alpha.x" banner for consistency |

### 2.14 docs/audit_38deed9_regressions_baseline.md, docs/backlog-astra-dispositions.md

Both are properly banner-marked dated records ("Snapshot as of v1.0.0-alpha.2" / "alpha.4"); their dev-only links (superpowers plans, docs/archive raw file) are explicitly marked "доступен только в ветке `dev`". No findings.

### 2.15 Distribution parity (cross-cutting)

| file:line | sev | what it says | evidence | proposed fix |
|---|---|---|---|---|
| README.md:15 / README.ru.md:15 (the canonical Entry block, mirrored to `main`) | MEDIUM | The Entry block links `[.agents/project_knowledge/boundaries.md](.agents/project_knowledge/boundaries.md)` | `git ls-tree -r main --name-only` contains README.md but **not** `.agents/project_knowledge/boundaries.md` (ADR #23 excludes `.agents/**` from `main`) — the badge block ships a dead link in the distribution tree | Either make the Policy link conditional-free by pointing to `templates/project_knowledge/boundaries.md` (present on `main`), or note "(present after init / on the dev branch)". AGENTS.md §8 lock would need the same edit in all four passport copies |

---

## 3. Tests that lock the documents (what each asserts)

All in `tests/test_docs_invariants.py` (unless noted):

- `TestReadmeParityAndIntegrity` — README.md and README.ru.md must have **equal line counts**; every internal `#anchor` must resolve against GitHub-style slugs of the file's own headings; the `META-PROJECT:ENTRY:BEGIN/END` block, an `## Installation`-like and a `## Glossary`-like section must exist in both; "Tier 0 (Micro)" must be documented with the Developer→Inspector/Guardian duo and a `manage-meta-project` mention in both; both must reference `docs/decisions_and_roadmap.en.md`.
- `TestContributingParityAndPolicy` — CONTRIBUTING twins: equal line counts; "SemVer" plus the exact tokens `` `1.0.0-alpha.*` ``, `` `1.0.0-beta.*` ``, `` `>=1.0.0` ``.
- `TestChangelogFormatting` — "Keep a Changelog" must appear; SemVer declared (RU or EN token); the three policy tokens present; every `## [tag] - YYYY-MM-DD` heading (except `unreleased`) must parse as `v?X.Y.Z(-pre-release)?`.
- `TestBoundariesTemplateRootPatterns` — `templates/project_knowledge/boundaries.md` maps `.gitattributes`, `.gitignore`, `LICENSE` and must not list them under Red Zone.
- `TestDynamicAdrAndSkillsCounts` — ≥10 skills on disk, mirrored 1:1 into `.agents/skills/` on dogfood; max ADR number in the RU roadmap ≥ 23.
- `TestCodeownersAndAuditTree` — live `--audit-tree` exits 0 with "100% boundary coverage"; `.github/CODEOWNERS` contains `@vlv-code`; `ci.yml` mentions pyflakes.
- `TestEnglishDecisionsAndRoadmapCanon` — EN doc exists, ≥50 lines, contains ADR #14–#23, #25, #26, #27, #28, the three incident lessons, and links to the RU provenance doc; live `weak_spots.md` must reference the EN doc.
- `TestAdr23ClosureMarkers` — the RU roadmap's ADR #23 body must keep the 2026-11-23 closure markers (scope + `v1.0.0-alpha.7` tag placement) and the owner definition.
- `tests/test_integrity.py::test_readme_status_badges_match_manifest_version` — the Status badge version in BOTH READMEs must equal `templates/release_manifest.json:framework_version` (and, per CHANGELOG alpha.8, the manifest == newest CHANGELOG heading lock exists in the release path).

Practical consequence: any README edit must keep EN/RU line counts equal and anchors valid; CONTRIBUTING edits likewise; the 1.0.0 CHANGELOG entry may freely reuse the existing heading format; the badge bump must land together with `templates/release_manifest.json`.

---

## 4. Coverage gaps for 1.0.0 (with drafted wording)

1. **Installation path per harness (README.md + README.ru.md, "Installation" section).** ZCode and Antigravity are supported harnesses and carriers but have no install instructions.
   - EN draft:
     > ### ZCode
     > ZCode consumes the same plugin layout as Claude Code: install `meta-project` from the plugin marketplace (the plugin registers `hooks/hooks.json` with `${CLAUDE_PLUGIN_ROOT}`), then optionally wire local hooks with `python hooks/install.py install --harness zcode`. *(Exact marketplace command UNVERIFIED against this repo — confirm before publishing.)*
     > ### Google Antigravity (plugin + native carrier)
     > The repository-root `hooks.json` is the native Antigravity plugin manifest (`meta-project-guard`: SessionStart, PreToolUse with `--red-policy ask`, PostToolUse, PreInvocation). Install the plugin or run `python hooks/install.py install --harness antigravity`. On an `orchestrator-hosted` installation, `relay-handoff` delivers Handoff Packets through the app's own `agentapi` CLI (`push`).
   - RU twin:
     > ### ZCode
     > ZCode использует ту же раскладку плагина, что и Claude Code: установите `meta-project` из маркетплейса плагинов (манифест хуков — `hooks/hooks.json`), при необходимости подключите хуки локально: `python hooks/install.py install --harness zcode`.
     > ### Google Antigravity (плагин + нативный перевозчик)
     > Корневой `hooks.json` — нативный манифест плагина Antigravity (`meta-project-guard`). Установите плагин или выполните `python hooks/install.py install --harness antigravity`. На установке `orchestrator-hosted` навык `relay-handoff` доставляет Handoff Packet через собственный CLI приложения `agentapi` (помощник `push`).
2. **Ledger tool for users (README scripts list, EN+RU).** Draft bullet:
   > `scripts/record_step.py` — fail-closed ledger CLI for validated task steps and dispatcher Assignments in `tasks.md` (`--open/--done/--close`, `--assignment-open/--assignment-close/--assignment-mode/--assignment-recount`; every write lands one telemetry row and requires a qualified `--actor-id`).
   RU:
   > `scripts/record_step.py` — fail-closed CLI реестра шагов: валидированные строки шагов и Assignments диспетчера в `tasks.md` (`--open/--done/--close`, `--assignment-open/--assignment-close/--assignment-mode/--assignment-recount`); каждая запись добавляет строку телеметрии и требует квалифицированный `--actor-id`.
3. **Distribution acceptance battery (README "Testing and Validation", EN+RU).** Draft:
   > ```bash
   > # Distribution acceptance battery: mirrors the tree outside the repo and runs the full suite inside the mirror
   > python scripts/dist_battery.py
   > ```
   RU:
   > ```bash
   > # Приёмочная батарея дистрибутива: зеркало рабочего дерева вне репозитория и полный прогон тестов в нём
   > python scripts/dist_battery.py
   > ```
4. **Hooks: what the guards block — the honest boundary (hooks/README.md §3; referenced from both READMEs).** Add two items after §3.8 (wording per CHANGELOG beta.8 + dispatcher-loop.md, which is in flux — re-verify verbatim after it lands):
   > 9. **CSRF-token print guard (Antigravity):** denies any `run_command` line that reads `ANTIGRAVITY_CSRF_TOKEN` in any access syntax, in every conversation including the dispatcher's; presence tests (`[ -n ... ]`-style) are allowed. Fail-closed: an internal error of the guard denies with a reason.
   > 10. **agentapi monopoly guard (Antigravity):** in a recorded role chat under `route`, `new-conversation`/`send-message` are denied unless the caller is the recorded dispatcher chat (unrecorded bootstrap chats remain admitted); commands are matched by position, both flag orders; fail-closed. These guards prevent casual disclosure and casual monopoly calls from a command line — they are **not a sandbox**: a role with a shell reaches the environment through code and variable indirection. The full honest-boundary declaration lives verbatim in `skills/relay-handoff/references/dispatcher-loop.md`.
5. **Stable status wording (README EN/RU, badge + warning block; release-time).** Draft EN:
   > [![Status: Stable](https://img.shields.io/badge/Status-1.0.0-blue.svg)](CHANGELOG.md)
   > > [!NOTE]
   > > **Stable release (1.0.0).** The public contract — CLI flags, report schemas, registry schema 1.1.0, skill format — is now covered by strict SemVer; breaking changes land only in a new minor/major version with a migration note (see the versioning policy in CHANGELOG.md).
   RU twin analogously; bump `templates/release_manifest.json:framework_version` in the same commit (badge lock).
6. **CI maintainer sanction one-liner (README check_boundaries bullet, EN+RU, optional).** Draft:
   > In CI the gate additionally accepts a SHA-bound maintainer sanction carried by an incoming push (`--sanction-file` + `--sanction-base-sha` + `--sanction-actor`, verified against the pre-push base SHA and the authorized maintainer in `CODEOWNERS`).
7. **Minor one-liners:** `manage_reports.py` gains "and `deconflict` — scans and deconflicts role duties and invocation triggers across roles on an installation" (README bullet); AGENTS.md §5 may mention `verify_identity.py --actor <actor_id> [--json]` for single-actor resolution (new since beta.8).

---

## 5. Parity findings

- **README.md vs README.ru.md:** parity is in good shape. Line counts equal (351/351, test-locked); anchors resolve in both; the same claims in the same order; EN/RU donate anchors match their own headings; the language-switch line, entry block, glossary, quickstart, testing, docs, contributing and license sections correspond one-to-one. No substantive divergence found beyond translation. Any fix above must be applied to both files with equal line deltas.
- **CONTRIBUTING.md vs CONTRIBUTING.ru.md:** line counts equal (119/119), but two substantive divergences: (1) the RU twin carries the **duplicated, self-contradicting versioning policy** on line 88 (EN has one copy); (2) the RU twin mandates **Russian skill section headings** (`## Когда вызывать навык` / `## Порядок выполнения`) while the EN twin and every actual skill use the English headings. The repository trees in both twins are equally stale (scripts 8/13, skills 9/12, no `hooks/`).
- **docs/decisions_and_roadmap.md vs docs/decisions_and_roadmap.en.md:** the EN document is an ADR-and-lessons summary by design ("canonical English summary"), not a full translation. Sections that exist **only in RU**: §1–§6 (early decisions, backlog ideas, experiments, runtime observations), §7 (full strategic overview + P0/P1/P2 backlog + Icebox), §8 (38deed9 audit), §9 (audit #4 dispositions), §10 (Split-Runtime incident), §11 (wave roadmap T/Z1/Z2/Z3). Sections that exist **only in EN**: the full texts of ADR #25, #26, #27, #28 including their Decision-RTL blocks (the RU doc mentions #25 only inside the P1.4 checklist line and contains no #26–#28 at all). The English copy stops after the three incident lessons — there is no English roadmap at all. Both twins skip ADR #24 silently.

---

## 6. CHANGELOG for 1.0.0 — proposal

Structural changes first: move `## [Unreleased]` to the top; convert its content plus the commits below into `## [1.0.0] - <release date>`; delete the `### Planned / В планах` subsection from `[1.0.0-alpha.9]`; append the link-reference block. Policy line: keep as-is (tokens are test-locked); optionally append "`1.0.0` — первый стабильный релиз, далее строгое SemVer".

Draft entry (language of the file: Russian; English kept where the file uses it; summarized from `git log v1.0.0-beta.8..HEAD` = 4 commits at HEAD 541ba05 — more commits may land before tagging, re-run the log before publishing):

```markdown
## [1.0.0] - 2026-12-16

Первый стабильный релиз. Начиная с этой версии действует строгое семантическое версионирование (см. «Политику версионирования» выше); ломающие изменения — только в новой минорной/мажорной версии и только с заметкой о миграции.

### Added / Добавлено
- **Привязка `orchestrator-hosted` на ag-main (Antigravity)**: включена нативная оркестрация на второй живой установке; записаны bootstrap init-отчёт и верифицированные manage-отчёты запуска (`launch`-секции); полоса F0 изолирует переменные окружения хостового Antigravity в приёмочных подпроцессах тестов (8020a79).
- **`verify_identity.py --json`**: единый machine-readable JSON-статус на stdout (a5ea3b6).

### Changed / Изменено
- **`verify_identity.py --check --actor`**: при одновременной передаче флагов выполняется полная верификация реестра И разговора (conversation), а не только проверка актора (a5ea3b6).

### Fixed / Исправлено
- **`manage_reports.py`**: входные JSON-файлы (`--scenario-file`, `--data-file`) читаются как UTF-8 с BOM (`utf-8-sig`); ошибки чтения — fail-closed с rc=1 и структурированной диагностикой (a5ea3b6).
- **Реле: монополия диспетчера на `push`** (283587c): записанный не-диспетчерский чат в режиме `route` больше не может вызвать `push` даже с передачей `--from-actor` диспетчера; незаписанные bootstrap-чаты остаются допущенными; устранена усечка stdout.
- **Двухфазный запуск Antigravity** (283587c): протокол запуска разделён на фазу A (прямой `read_file` сохранённого `system_prompt.md`) и фазу B (возвратный канал `send_message`), плейсхолдер `antigravity/default` — снята блокировка «курица-и-яйцо» и усечение stdout; документированные ограничения перевозчика (нет ListModels/WaitSessions/ReadSession) сохранены.

### Internal / Внутреннее
- Знания и телеметрия: план Assignment 9, строки Step 349–355, обновления срезов архитектуры/наблюдений/weak_spots и профилей ролей (541ba05).
```

Link references to append (compare-style, Keep a Changelog):

```markdown
[unreleased]: https://github.com/vlv-code/meta-project/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/vlv-code/meta-project/compare/v1.0.0-beta.8...v1.0.0
[1.0.0-beta.8]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.8
[1.0.0-beta.7]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.7
[1.0.0-beta.6]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.6
[1.0.0-beta.5]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.5
[1.0.0-beta.4]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.4
[1.0.0-beta.3]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.3
[1.0.0-beta.2]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.2
[1.0.0-beta.1]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.1
[1.0.0-alpha.9]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.9
[1.0.0-alpha.8]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.8
[1.0.0-alpha.7]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.7
[1.0.0-alpha.6]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.6
[1.0.0-alpha.5]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.5
[1.0.0-alpha.4]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.4
[1.0.0-alpha.3]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.3
[1.0.0-alpha.2]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.2
[1.0.0-alpha.1]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.1
[1.0.0-alpha]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha
```

---

## 7. Living reference vs historical record (docs/*.md classification)

| Document | Class | Notes |
|---|---|---|
| docs/decisions_and_roadmap.md | Mixed | §1–6, §8–9, §10, §11 = dated records (bannered); ADR texts in §7 = living canon (test-locked); §7 snapshot banner is stale (see finding) |
| docs/decisions_and_roadmap.en.md | Living reference | Test-locked; must gain or point to roadmap coverage for 1.0.0 |
| docs/framework_philosophy_and_vision.md | Living conceptual reference | §4 market survey dated Nov 2026 (honestly dated); §3.3 hook paths stale |
| docs/primitives.md | Living reference | Implementation pointers must track the code (one already moved) |
| docs/temporary_overrides.md | Dated record | Headings still say "Active" |
| docs/release_notes_v1.0.0-alpha.1.md | Dated snapshot | Correctly framed |
| docs/release_notes_v1.0.0-alpha.8.md | Dated snapshot | Draft banner stale; one broken link |
| docs/test_report_alpha_skill.md | Dated snapshot | Bannered; pre-rename skill name is fine for a record |
| docs/test_report_orchestration_team.md | Dated record | No snapshot banner; one dev-only link unmarked |
| docs/audit_38deed9_regressions_baseline.md | Dated snapshot | Bannered, outcome note present |
| docs/backlog-astra-dispositions.md | Dated snapshot | Bannered; dev-only links marked |
| CHANGELOG.md | Living record | Structure issues above |
| README.md/.ru, CONTRIBUTING.md/.ru, AGENTS.md, hooks/README.md | Living references | Findings above |

No line found that presents a prerelease as the *current* stable tag (the alpha.8 notes' "публикуются при тегировании v1.0.0-alpha.8" is the closest case and is banner-stale, not a false current-tag claim). The README Status badge truthfully says beta.8 today.

---

## 8. Links

Verified relative targets (all exist on `dev` unless noted): AGENTS.md, .agents/project_knowledge/boundaries.md (dev only — see Distribution parity), hooks/README.md, templates/AGENTS.md, templates/project_knowledge/ (5 slices), docs/decisions_and_roadmap.md(.en.md), docs/framework_philosophy_and_vision.md, docs/test_report_alpha_skill.md, docs/test_report_orchestration_team.md, docs/temporary_overrides.md, docs/primitives.md, CONTRIBUTING.md(.ru.md), LICENSE, CHANGELOG.md, scripts/inspect_meta_project.py, .github/FUNDING.yml, docs/archive/НЕ ОБРАБОТАННЫЙ БЭКЛОГ meta-project.md (dev only, marked), .agents/team/*/profile.md (dev), .agents/team/archive/agent-intake-dispatcher/notes.md (dev).

Broken or distribution-branch-dead:
1. docs/release_notes_v1.0.0-alpha.8.md:37 → `CHANGELOG.md` resolves to docs/CHANGELOG.md (missing) — fix to `../CHANGELOG.md`.
2. README.md:15 / README.ru.md:15 (Entry block, mirrored to main) → `.agents/project_knowledge/boundaries.md` does not exist on `main` (ls-tree verified).
3. docs/test_report_orchestration_team.md:29 → `../.agents/team/archive/...` dead on `main`, unmarked (exists on dev).

External links (listed, not deeply verified): python.org, semver.org/lang/ru, keepachangelog.com/ru/1.0.0, boosty.to/oovlvoo, img.shields.io badges, github.com/vlv-code/meta-project (badge/actions), agent-plugins.org schema, cline/cline, buildermethods.com/agent-os, obra/superpowers, bmad-code-org/BMAD-METHOD, github/spec-kit, Fission-AI/OpenSpec, dyoshikawa/rulesync, thedotmack/claude-mem, gastownhall/beads.

---

## 9. In flux — re-check after it lands

These paths are being edited by another lane right now; their current state was not judged: `scripts/handoff_channel.py`, `tests/**` (including whether the primitives symbol lock from the removed `test_gwave_d.py` survived consolidation), `skills/manage-meta-project/references/session-launch.md`, `skills/relay-handoff/references/dispatcher-loop.md`, `skills/relaunch-team/SKILL.md`, `skills/decommission-meta-project/SKILL.md`, `.agents/skills/**`, `.agents/project_knowledge/architecture.md`, `weak_spots.md`, `observations.md`, `tasks.md`, `.agents/team/**` (including whether AGENTS.md §7's four-role list will be updated for the `-zc` role chats). Re-check the drafted §4 items 4 and the AGENTS.md relay wording against the landed dispatcher-loop.md text.

---

## 10. Fifteen findings ordered by reader impact

1. **CONTRIBUTING.ru.md:88 — the versioning policy appears twice, the second copy is an outdated variant** (WRONG, HIGH). Contributors reading Russian get two different breaking-change rules.
2. **CONTRIBUTING.ru.md:81–82 — mandatory skill sections given only in Russian headings** (WRONG, HIGH). No skill in the repo has them; a Russian contributor following the guide produces a non-conforming skill (the EN twin and the actual canon say "When to invoke skill"/"Execution steps").
3. **CHANGELOG.md:45 — [Unreleased] sits in the middle of the file, below beta.7** (WRONG, HIGH). The file declares Keep a Changelog; the stable release's changes have no top-of-file home.
4. **CHANGELOG.md — no [1.0.0] entry and no link references** (MISSING, HIGH). Drafted in §6 from the four commits since v1.0.0-beta.8.
5. **README.md:48 (+RU) — installation paths for ZCode and Antigravity are absent** (MISSING, MEDIUM→HIGH for 1.0.0): the two newest native carriers are invisible where users decide how to install.
6. **README.md:15/RU:15 — the canonical Entry block links `.agents/project_knowledge/boundaries.md`, which does not exist on the distribution branch `main`** (INCONSISTENT, MEDIUM): every plugin/marketplace install lands on `main`.
7. **CONTRIBUTING twins §2 — repository tree stale**: 8 of 13 scripts, 9 of 12 skills, no `hooks/` (STALE/MISSING, MEDIUM).
8. **AGENTS.md §2 (lines 20–24) — the meta-map omits relay-handoff/relaunch-team, templates/global+reports+release_manifest, release.yml+sync-dist.yml, and record_step.py while §5 documents record_step commands** (INCONSISTENT, MEDIUM): the passport's own map fails its "actual connections" standard.
9. **AGENTS.md:59 — relay-handoff description lacks the Antigravity agentapi carrier** (STALE, MEDIUM): contradicts README.md:205 and the shipped beta.8 provider.
10. **docs/framework_philosophy_and_vision.md:104 — hook configuration paths wrong for Cursor/Copilot, no Antigravity/ZCode rows** (STALE, MEDIUM) vs hooks/README.md §2.
11. **docs/primitives.md:10 — claims a lock by `tests/test_gwave_d.py`, which no longer exists** (STALE, MEDIUM; UNVERIFIED whether the lock survived Wave T consolidation — tests in flux).
12. **docs/decisions_and_roadmap.md:300 — §7 banner says "Snapshot as of v1.0.0-alpha.1" over content amended through 2026-11-23** (INCONSISTENT, MEDIUM); same section pair silently skips ADR #24 in both languages (INCONSISTENT, MEDIUM).
13. **README.md:207–217/RU — scripts list omits record_step.py and dist_battery.py; Quickstart §2 still teaches a manual 4-skill copy** (MISSING/STALE, MEDIUM).
14. **docs/release_notes_v1.0.0-alpha.8.md:37 — broken relative link to CHANGELOG.md** (WRONG, MEDIUM; one-character-class fix `../`).
15. **README.md:7+21–25 and hooks/README.md — release-time items**: Status badge + Alpha warning must flip to Stable 1.0.0 in lockstep with `templates/release_manifest.json` (test-locked), and hooks/README §3 still lacks the two beta.8 guards (CSRF-token print guard, agentapi monopoly guard) with their honest-boundary pointer (MISSING, MEDIUM; wording drafted in §4, re-verify against the in-flux dispatcher-loop.md).
