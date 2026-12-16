# Lane W5 Report — Corrective pass over the review of `docs/stable-release-1.0.0`

Date: 2026-12-16. Worktree `meta-project-release-docs`, branch `docs/stable-release-1.0.0`, no commits (as ordered).
Input: `review_branch.md` (12 findings) + the owner's template decision of 2026-12-16 (task G).
All work RED-first where a testable contract exists; no test weakened (one lock updated to the owner's new contract, declared below).

## A. Landing zone checker aligned to the live policy (WRONG-1) — FIXED

**Changed:**
- `docs/index.html:2165-2280` — `classifyPath` rewritten as a pattern-driven port of `scripts/check_boundaries.py`: it loads the zone pattern lists from the new JSON island `#zone-policy-data` (docs/index.html:1457) and evaluates them through `globToRegex` (a faithful port of `check_boundaries.glob_to_regex`: `**`, zero-depth form, single-segment `*`, basename anchoring for slash-less patterns, case-insensitive) with the exact `classify_path` precedence (red first; root `AGENTS.md` never green; specific green beats broad yellow; yellow; green; default deny). The invented rules are gone: no `indexOf("secrets")`, no `migrations/`, no `.env` (the live `boundaries.md` has no such rows — `docs/secrets.md` is Green, `.env` is unmapped → DEFAULT DENY).
- `docs/index.html:1396-1398` — new disclaimer line under the section intro (EN static + `data-i18n`), `zones.disclaimer` added to both dictionaries (docs/index.html:1898 EN, 2048 RU): an illustration of THIS repository's policy; another repository's zones are its own `boundaries.md`.
- Zone rule copy brought to the live rows: Green (docs/index.html:1404, 1899, 2049) "Docs and other *.md, new test files, handoff packets…"; Red (docs/index.html:1412, 1901, 2050) "The boundary gate, policy files, CI workflows, LICENSE and .gitignore…" (the old copy advertised "Secrets, migrations, auth" — rows that exist in no zone).
- Sample chips are now rendered from the island's `presets` (docs/index.html:2283 `renderPathChips`, init wired before the chip binding), so the checker UI and the locked data share one source.

**Lock (RED-first):** `tests/test_landing_invariants.py:274` `TestLandingZoneChecker`, 4 tests:
- island `zones` lists must equal `parse_boundaries()` of the live `.agents/project_knowledge/boundaries.md`;
- 27 worked examples (every zone, incl. the twelve review-required paths: `SECURITY.md` green, `AGENTS.md` yellow, `LICENSE` red, `.gitignore` red, `.github/FUNDING.yml` yellow, `.github/ISSUE_TEMPLATE/config.yml` yellow, `.github/workflows/ci.yml` red, `docs/secrets.md` green, `scripts/check_boundaries.py` red, `.agents/handoffs/x.json` green, `templates/AGENTS.md` yellow, `templates/project_knowledge/boundaries.md` red) must match `check_boundaries.classify_path` on the real zones;
- presets ⊆ worked examples;
- classifier body must be pattern-driven (`globToRegex`, `ZONE_DATA`) with no invented `secrets`/`migrations`/`.env` rules.

**RED:** 4 failures (no island). **GREEN:** 4/4; module 13/13. Extra cross-check (not a unittest): the JS port was executed under Node against the island data — 27/27 classifications identical to the Python classifier. While doing this, a real page-breaking bug was caught and fixed in my own new comment: a block comment contained the literal `'/**/'`, whose `*/` terminates a JS block comment early and would have killed the whole script in the browser; reworded (docs/index.html:2186).

## B. Release-notes overclaim softened (OVERCLAIM-1) — FIXED

`docs/release_notes_v1.0.0.md:7`: «работает одинаково на семи харнесах» replaced by the truthful form: hooks are wired for all seven harnesses (named), and the contract is per-harness — interactive `ask` on claude-code/zcode/gemini/antigravity; cursor/copilot/codex degrade fail-closed to `deny` without `ask`; Red-Zone refusal is `rc=2` on five harnesses and `rc=0` with `decision` on gemini/antigravity — citing `hooks/README.md` §2, whose matrix rows carry exactly these facts. Not unit-tested (prose; no testable contract).

## C. SECURITY.md reaches the distribution mirror (LINK-2) — FIXED

**Lock (RED-first):** `tests/test_manifests_and_packaging.py:651` `test_security_policy_and_github_templates_reach_dist` — asserts `"SECURITY.md" in DIST_PATHS`, `_is_dist_allowed("SECURITY.md")`, and (cheap, same test) that `.github/ISSUE_TEMPLATE/config.yml`, `templates/project_knowledge/boundaries.md`, `templates/AGENTS.md` ride the existing `.github` / `templates` entries.
**RED:** 1 failure (`'SECURITY.md' not found in [...]`). **GREEN:** 3/3 in `TestSyncDistBranchFiltering`; module 38/38.
**Change:** `scripts/sync_dist_branch.py:51` — `"SECURITY.md"` added to `DIST_PATHS` in alphabetical position (after `README.ru.md`, before `scripts`). `test_sync_dist_branch.py`-adjacent locks untouched.

## D. Manifests

**(1) Descriptions unified (DROPPED-2) — FIXED.** The four plugin manifests now carry the byte-identical marketplace wording ("Agentic environment and context organization framework: install, inspect, and adapt your agent environment with one command. …Claude Code, ZCode, Antigravity, Cursor, Codex, Copilot, and Gemini CLI."):
- `plugin.json:5`, `.claude-plugin/plugin.json:4`, `.cursor-plugin/plugin.json:4`, `gemini-extension.json:4`.
Where a lock pins the text: none — verified against the tests themselves. `tests/test_manifests_and_packaging.py:66` (root `plugin.json` closed key set: `description` is a required key, text free), `:602` (cursor: presence only), `:639` (gemini: truthy only); `TestClaudePluginContract`/`TestMarketplaceContract` pin no description text. The byte-identical lock at `:542` covers SKILL.md frontmatter, not plugin manifests. So nothing was left pinned; packaging module 38/38 after the change.

**(2) Codex `description` acceptance (UNVERIFIED-1) — RESOLVED, KEY KEPT.**
The official doc pages (`https://developers.openai.com/plugins/build/plugins`, `https://learn.chatgpt.com/docs/plugins`) reject non-browser fetches (HTTP 403), so the question was settled against the vendor's own shipped parser in `github.com/openai/codex` (the code that actually reads this file):
- `codex-rs/core-plugins/src/marketplace.rs`: `MARKETPLACE_MANIFEST_RELATIVE_PATHS` = `[".agents/plugins/marketplace.json", ".agents/plugins/api_marketplace.json", ".claude-plugin/marketplace.json", ".cursor-plugin/marketplace.json"]` — our file is an officially recognized marketplace path; `RawMarketplaceManifestPlugin { name, source, policy, category, #[serde(flatten)] manifest_fields: JsonMap<String, JsonValue> }` — every other key of a `plugins[]` entry (our `description` included) is flattened into `manifest_fields`, which feed the plugin-manifest fallback shown in listings (`has_metadata = !manifest_fields.is_empty() || category.is_some()`). No `deny_unknown_fields` anywhere — a vendor rejection is impossible.
- `codex-rs/plugin/src/manifest.rs`: `pub struct PluginManifest<Resource>` carries `pub description: Option<String>` (line 11) and `pub keywords: Vec<String>` (line 12) — `description` is a first-class field of the Codex plugin manifest schema.
Decision: the key stays exactly where W3 put it — inside `plugins[0]` (`.agents/plugins/marketplace.json`), which IS the documented extensible surface. A top-level marketplace `description` would be silently dropped (top level parses only `name`/`interface`/`plugins`), and `metadata.description` does not exist in this schema (the review's alternative key is not a Codex concept).

**(3) Left out, as ordered:** `.cursor-plugin/marketplace.json` `homepage` and `gemini-extension.json` `keywords` are NOT added — the vendor schemas for those extras remain unverified (Codex's own parser shows how the same question would have to be settled per vendor; neither Cursor's nor Gemini's schema was verified here). DROPPED-3 is closed as "will not do without schema evidence".

## E. README twins (PARITY-1 + STYLE-1) — FIXED

- `README.md:365`: lead-in bolded to `**Versioning policy:**`, matching its source `CONTRIBUTING.md:110` and the RU twin `README.ru.md:365` (also bold). Same line count, twins stay line-locked.
- `README.ru.md:293`: «квадро» → «квад» (the corpus term, e.g. `docs/release_notes_v1.0.0.md:23` «канонический квад ролей») and «интейк» → «intake dispatcher» (the term the same paragraph and the rest of the RU README use). Meaning unchanged.
**Verification:** `wc -l README.md README.ru.md` = 382/382; `tests.test_docs_invariants` parity tests pass (within the 184-test run).

## F. `--date` documented (DROPPED-4) — FIXED

Verified live: `python scripts/record_obs.py --help` lists `--date DATE  Custom ISO date (YYYY-MM-DD), default is current local date`.
`skills/record-observation/SKILL.md:48` — one parameter bullet added after `--pin`: "`--date`: Optional custom ISO date (`YYYY-MM-DD`) for the row (default: current local date)." The skill is 70 lines (peer range 44–234; no budget lock applies to this skill — the only line-budget tests target `manage-meta-project/SKILL.md` at 240).
`python scripts/sync_templates.py --write` ran once: 5 mirrors resynchronized, including `.agents/skills/record-observation/SKILL.md` and `skills/init-meta-project/resources/record-observation-SKILL.md`. `--check` and `--check --prompts` both report 0 drift afterwards.

## G. Owner decision 2026-12-16: template `.gitignore`/`LICENSE` → Red — FIXED (RED-first)

**Lock (RED-first):** `tests/test_check_boundaries.py:1626` `TestCanonicalTemplateZones` — parses `templates/project_knowledge/boundaries.md` with the real `check_boundaries.parse_boundaries` and asserts via the real `classify_path`: `LICENSE` → red, `.gitignore` → red, `.gitattributes` → green, and neither `LICENSE` nor `.gitignore` present among the template's green patterns.
**RED:** 2 of 3 fail (`'green' != 'red'` for both; `.gitattributes` green passed as it should). **GREEN:** 3/3 after the change.
**Change:** `templates/project_knowledge/boundaries.md:15` — Green line now only `- `.gitattributes` — repository-wide EOL contract configuration (LF checkout policy).` (live-policy wording); `templates/project_knowledge/boundaries.md:49-50` — Red Zone gains `- `LICENSE` — repository legal license (MIT).` and `- `.gitignore` — global git ignore rules.` (live-policy wording), placed after the CODEOWNERS row as in the live policy.

**Contract-lock update (declared, not weakened):** `tests/test_docs_invariants.py:165-181` (`TestBoundariesTemplateRootPatterns.test_template_root_files_zone_placement`) locked the OLD policy ("`.gitignore` NOT in Red Zone"). The owner's decision changes that contract; the test now locks the new one — the `.gitattributes`-not-red assertion is retained verbatim, and the `.gitignore`/`LICENSE` red assertions are strictly stronger than the old substring check. The classifier-level lock (above) is new and independent.

**Downstream sweep (grep "metadata hygiene" / "Green Zone" / "LICENSE" under skills/, templates/, docs/, tests/):**
- `skills/init-meta-project/resources/boundaries.md` and `.agents/skills/init-meta-project/resources/boundaries.md` — synced byte-copies of the template; resynchronized by the single `sync_templates.py --write` (their parity is test-locked in `tests/test_sync_and_resources.py`, 113 OK together with skills contracts).
- `docs/decisions_and_roadmap.md:559` — the Wave-T3 invariant bullet amended in the document's own dated-amendment style: notes the owner's 2026-12-16 move of `.gitignore`/`LICENSE` to the template Red Zone and names the locking test.
- Left as historical records (dated snapshots, not live statements): `docs/superpowers/plans/2026-11-18-wave-i-audit-response.md:54`, `docs/release_notes_v1.0.0-alpha.8.md:25` — they describe what alpha-era waves did, which was true then.
- `tests/test_integrity.py` (Red Zone, untouched) only asserts zone headers exist — unaffected. `skills/init-meta-project/SKILL.md:102` "hygiene paths mapped Green" refers to the paths listed *inside* the generated `.gitignore`, not to the `.gitignore` file's own zone — no change needed.
- The landing checker (task A) already classifies `LICENSE` and `.gitignore` red through the live-policy patterns — template, live policy and landing now agree.

**Downstream effect:** new repositories initialized from this version get the stricter policy — an agent can no longer autonomously rewrite the project's license or ignore rules. Existing repositories keep their own `boundaries.md` untouched until they choose to update it.

## H. Verification (all run in the worktree)

- `python -m unittest tests.test_landing_invariants tests.test_manifests_and_packaging tests.test_docs_invariants tests.test_integrity tests.test_check_boundaries` → **184 tests, OK**.
- Test modules of the other touched files: `tests.test_sync_and_resources tests.test_skills_and_templates_contracts` → **113 tests, OK**.
- `python scripts/sync_templates.py --check` → 0 drift; `--check --prompts` → 0 drift.
- `python scripts/check_boundaries.py --boundaries .agents/project_knowledge/boundaries.md --audit-tree` → **100% boundary coverage, 300 files**; `--diff HEAD --allow-red-zone` → **21 files checked, all conform** (rc=0).
- `wc -l README.md README.ru.md` → 382/382.
- Landing EN/RU dictionaries: 131/131 leaf keys, no orphans either way (`zones.disclaimer` present in both); HTML tag balance: clean walk, no mismatches, nothing unclosed; LF endings, trailing newline, UTF-8 verified on all 21 touched files; all five manifest JSONs still parse.
- `git status --short` lists only lane files (21 modified + the untracked `review_branch.md` that this lane must amend) — no stray files.

## Left undone, with reasons

1. **LINK-1 (hero release-notes link dead on `main` until the sync):** left to the release lane by sequencing — the review's own correction is "run the `main` sync in the same release step"; `sync_dist_branch.py` targets `main` and this worktree forbids branch operations. The URL itself is correct post-sync.
2. **DROPPED-1 (landing Claude tab lacks the README's terminal install form):** outside the assigned tasks A–G; closed explicitly as deferred-to-release-lane rather than silently (the review's demand was "execute or close explicitly").
3. **STYLE-2 (`hero.new1` «Реле хендоффов»):** not assigned to this lane; the page is internally consistent («хендоффов» is used by the page's own team section), so a one-value change would break internal consistency without a corpus-wide decision — owner's call.
4. **DROPPED-3 extras (cursor `homepage`, gemini `keywords`):** stay out until their vendor schemas are verified (task D(3) instruction; consistent with "choose the option that cannot break an install").
