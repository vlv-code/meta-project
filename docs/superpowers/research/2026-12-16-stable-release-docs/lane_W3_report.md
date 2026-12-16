# Lane W3 Report — Landing, Manifests, Landing Lock

Date: 2026-12-16. Worktree `meta-project-release-docs`, branch `docs/stable-release-1.0.0` (base dev `541ba05`).
Scope files touched: `docs/index.html`, `plugin.json`, `.claude-plugin/marketplace.json`, `.cursor-plugin/marketplace.json`, `.agents/plugins/marketplace.json`, `tests/test_landing_invariants.py` (new), this report.

## 1. The landing lock (TDD)

`tests/test_landing_invariants.py` (363 lines, stdlib only, style of `tests/test_docs_invariants.py`: `REPO_ROOT = Path(__file__).resolve().parents[1]`, assertion messages, `unittest.main()`).

- RED run (before any landing edit): `Ran 9 tests ... FAILED (failures=7)` — contracts (a) version, (b) skill count, (c) harness count and their consistency checks failed; (d) resources and (e) relative links passed, as expected at `541ba05`. One earlier RED attempt showed 1 ERROR from two test-side extraction bugs (capturing version regex returned tuples; `hooks:` collided with the I18N nav key) — fixed before the landing was touched; the recorded RED after the fix is 7 failures / 2 ok.
- GREEN run: `Ran 9 tests ... OK` (9/9).
- Contracts: (a) version token inside `hero.eyebrow` (en+ru) == `templates/release_manifest.json.framework_version`, plus static hero text == en dict value; (b) hero digits + `.skill-row` count == skills/ filesystem == `EXPECTED_SKILL_COUNT` imported from `tests.test_manifests_and_packaging`; (c) every `n harnesses` / `n харнесов` claim (digits or number words, EN+RU) == `ALL_HARNESSES` of `hooks/install.py` (read via `ast`, the argparse single source), and the Hooks Installer snippet must use the `install --harness` form and name all 7 ids; (d) fetchable resources (`script`/`img` src, `link` rel stylesheet/icon/preload/…) ⊆ {logo.svg} — metadata rels (canonical) do not count as fetches; (e) relative links resolve on the distribution branch, `docs/superpowers/**`/`docs/archive/**` rejected as relative (dev-only); plus file ends with newline / LF only.

## 2. What changed on the page (line ranges in the new 2260-line file)

- Head (10–19): `link rel="canonical"`, `og:type/site_name/title/description/url/locale(+alternate)`, `twitter:card summary/title/description`. Stale favicon comment deleted. No `og:image` — needs a raster asset (see §5).
- Hero eyebrow (1151): `v1.0.0-beta.8 · 12 skills · 7 harnesses · stdlib Python` (EN static; RU in dict).
- Cap c4 (1223): "across 7 harnesses" / «для 7 харнесов».
- Install (1240–1274): desc names all seven harnesses; two new tabs `Antigravity` (1254) and `ZCode` (1255); note says "the other 11" / «остальным 11»; `INSTALL_SNIPPETS` (2002–2012) gains `antigravity` and `zcode` snippets (facts per task F only: native root `hooks.json`, agentapi relay on orchestrator-hosted; same plugin package as Claude Code, marketplace `meta-project`, source repo URL, plugin `meta-project`), and the hooks snippet is corrected to the real CLI form `python hooks/install.py install --harness claude-code` with `# also supports: cursor | gemini | copilot | codex | zcode | antigravity`.
- Quickstart `#quickstart` (1275–1316): new section, `section-header` + `cap-grid` + `install-note`. Steps: install → init-meta-project prompt (`Prepare the repository for agent workflows using the init-meta-project skill`) → optional team (`Assemble agent team using manage-meta-project skill`, `Decommission team`); note carries solo mode + `ground-meta-project` recovery. Trigger phrases verified against the SKILL.md files.
- Zones (1317–1385): GREEN copy "Docs, new test files, …" / «Документация, новые тесты, …»; YELLOW now names the AGENTS.md passport; RED copy drops "Passports", now "Secrets, migrations, CI policy, auth" / «Секреты, миграции, CI-политики, аутентификация». Static verdict bar now initial YELLOW/`allow_with_verify`. Classifier `classifyPath` (2037–2090) agrees with `.agents/project_knowledge/boundaries.md` for every mapped row: `AGENTS.md` → yellow; nested `*/AGENTS.md` → green (`*.md` except root); new red rows `scripts/check_boundaries.py`, `*boundaries.md`, `tests/test_integrity.py`, `.github/CODEOWNERS`; `tests/**` → yellow (existing suite; green is reserved for new test files in the copy); `.agents/**` → yellow with `.agents/handoffs/**` green; root `hooks.json` → yellow.
- Hook Matrix `#hooks` (1386–1455): desc "Seven harnesses…" / «Семь харнесов…»; gates corrected to `allow / ask / deny (rc=2)` (claude-code/zcode) and `(rc=0)` (gemini) per hooks/README.md §2; new Antigravity row (1444–1448): `.agents/hooks.json (or plugin-root hooks.json)`, `SessionStart, PreToolUse, PostToolUse, PreInvocation`, `allow / ask / force_ask / deny (rc=0)`; honest-boundary note (1452–1454) — the exact paragraph of `skills/relay-handoff/references/dispatcher-loop.md`, verified verbatim (modulo the markdown backtick rendered as inline code) with a scripted diff; faithful RU translation, not strengthened.
- Skills `#skills` (1456–1579): "All (12)" / «Все (12)»; new `Orchestration` / «Оркестрация» filter tab; two new rows (1556–1568) `relay-handoff` and `relaunch-team` with copy taken from the SKILL.md descriptions.
- Agent Team & Handoffs `#team` (1580–1617): new section after skills — Dynamic roles (four roles: intake dispatcher, dev lead, quality guardian, GitHub steward), Relay handoffs (packet = JSON file under `.agents/handoffs/`, `route`/`chain`, under `route` only the intake dispatcher chat keeps session tools), Safe resizing (decommission + relaunch).
- Docs `#docs` (1661–1675): rows Framework Philosophy & Vision, ADRs & Lessons Learned (EN), Contributing — absolute `blob/main` URLs, all present in `DIST_PATHS`.
- Footer (1696–1705): Contributing link + Boosty (`https://boosty.to/oovlvoo`, mirrors README/FUNDING.yml).
- Section comments renumbered (5→10). File now ends with a newline (it did not at baseline); LF only. No `push` flags, no `conv-*` anywhere (grep clean).

## 3. New dictionary keys (both `I18N.en` and `I18N.ru`, parity verified)

`quickstart.{label,title,desc,c1Title,c1Desc,c2Title,c2Desc,c3Title,c3Desc,note}`, `team.{label,title,desc,t1Title,t1Desc,t2Title,t2Desc,t3Title,t3Desc}`, `hooks.boundary`, `skills.{filterOrchestration,catOrchestration,relay,relaunch}`, `docs.{philosophy,adrs,contributing}`, `footer.contributing`. Updated: `hero.eyebrow`, `caps.c4Desc`, `install.{desc,note}`, `zones.{green,yellow,red}`, `hooks.desc`, `skills.filterAll`.

## 4. Manifest edits and the locks they respect

- `plugin.json`: keyword `claude-code` → `agent-plugins` (the manifest targets the Agent Plugins CLI; `claude-code` already lives in `.claude-plugin/plugin.json`, so the keyword now sits only where it belongs). `TestAgentPluginsContract` respected: closed top-level key set unchanged (`keywords` kept, members are not pinned by any test); `TestFrameworkVersionLock` respected: version untouched.
- `.claude-plugin/marketplace.json`, `.cursor-plugin/marketplace.json`: `plugins[0].description` → unified wording ("…install, inspect, and adapt your agent environment with one command. An AGENTS.md project passport, dynamic knowledge slices, procedural skills, hooks with an honest boundary, an optional agent team, and manifests for Claude Code, ZCode, Antigravity, Cursor, Codex, Copilot, and Gemini CLI." — every clause verified against the code). `TestMarketplaceContract`, the claude `plugins[0].homepage` lock, and the cursor marketplace contract untouched.
- `.agents/plugins/marketplace.json`: added `plugins[0].description` (the Codex listing was mute). Inside the locked shape: `name`, `source`, `policy`, `category` untouched; `test_codex_marketplace_manifest_contract` asserts required keys and does not forbid extras.
- Version parity untouched in all four versioned manifests (= `1.0.0-beta.8` = `framework_version`).
- `tests.test_manifests_and_packaging` re-run green after the edits.

## 5. Left for wave 2 / not done here

- Block E "New in 1.0.0": intentionally absent (carrier not committed); no placeholder left on the page.
- `og:image` / `twitter:image`: needs a raster 1200x630 asset (SVG unsupported by crawlers); `twitter:card summary` used meanwhile.
- Hero version bump to `v1.0.0` at release: one token in `hero.eyebrow` (both languages, test-locked to the manifest) — the release lane changes it there.
- Claude-tab terminal-form comment (audit INCONSISTENT-low, README:53): not in this lane's task list; left to wave 2's final README pass.
- `LICENSE`/`.gitignore` zone rows: live `.agents/project_knowledge/boundaries.md` maps them Red, the template maps them Green — the checker paints neither (deny fallback) until an owner decision resolves the disagreement.
- Audit's proposed checker split "tests/test_*.py (new) → green": a static path checker cannot know whether a test file is new; `tests/**` → yellow is the only policy-true verdict (green stays in the copy as "new test files"); the default chip `tests/test_hooks.py` now shows the truthful YELLOW.

## 6. Audit findings judged wrong or adjusted

- Audit §3F command form `python3 hooks/install.py --harness antigravity` is wrong — `install` is a required subcommand (`subparsers ... required=True`); the page uses `python hooks/install.py install --harness <name>` as directed.
- Audit §3B relay-handoff copy names "the agentapi `push` helper" — `push` flags are forbidden on this page by the task; the row uses the SKILL.md's own provider wording (channel provider / native session tools / session-start banner), agentapi named without `push`.
- Audit §2 row for line 1248 (terminal `claude plugin marketplace add …`) — not reproducible in-lane against the in-flux README (parallel editor); deferred to wave 2 rather than risk a stale fact.

## 7. Verification evidence

- `python -m unittest tests.test_landing_invariants` → 9/9 OK (RED 7F/2ok seen first).
- `python -m unittest tests.test_integrity tests.test_docs_invariants tests.test_landing_invariants tests.test_manifests_and_packaging` → `Ran 88 tests ... OK`. Full battery not run (dispatcher's job).
- `git grep -n "6 harnesses\|Six harnesses\|beta\.1\b" docs/index.html` → empty (also `the other 9`, `остальным 9`, `All (10)`, `Все (10)`, `10 skills`, `10 скиллов`, `conv-`, `push` all empty).
- `html.parser` walks the file with no error; tag stack balances; inline JS bracket-balanced and `node --check` clean (tooling check only — the page itself stays zero-dependency).
- EN/RU dictionaries carry every new key (parity check clean).
- `git status --short` for this lane: exactly `docs/index.html`, `plugin.json`, `.claude-plugin/marketplace.json`, `.cursor-plugin/marketplace.json`, `.agents/plugins/marketplace.json`, `tests/test_landing_invariants.py` (+ this report under `docs/superpowers/research/…`). All other modified files in `git status` belong to lanes W1/W2 in progress.
