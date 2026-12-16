# Review: branch `docs/stable-release-1.0.0` (stable release 1.0.0 documentation)

Reviewer: independent, read-only. Base `3f21ad7` + commits `1f6dea7`, `a4a60cc` (the reviewed scope) + untracked `.github/ISSUE_TEMPLATE/config.yml`.
**Branch moved during the review**: commit `28ea0a8` (SECURITY.md, config.yml, one Yellow line in `boundaries.md`) landed mid-review; it is the owner's serialized-phase work, not the four editors'. It resolves the one allowed test failure (boundary gate: config.yml was the only unmapped file — 1 of 298 at review start; after 28ea0a8 the audit covers 299 files at 100%, and `python -m unittest tests.test_docs_invariants tests.test_landing_invariants tests.test_integrity tests.test_manage_reports` = **124 tests, OK**).

## Summary

| Severity | Count |
|---|---|
| WRONG | 1 (3 sub-items in one function) |
| OVERCLAIM | 1 |
| UNVERIFIED | 1 |
| PARITY | 1 |
| LINK | 2 (one from the concurrent owner commit) |
| DROPPED | 4 |
| STYLE | 2 |
| **Total** | **12** |

The editors' work is good: no factual claim I tested against the code failed; the twins are line-locked and mirrored; the honest-boundary quotes are verbatim where they say verbatim; the new tests read what they claim to read and nothing in the diff weakens an existing assertion.

---

## Findings

### WRONG-1. Landing zone checker `classifyPath` deviates from the live `boundaries.md` (3 rows of data)
- **Where:** `docs/index.html` `classifyPath` (~lines 2119–2160) vs `.agents/project_knowledge/boundaries.md`.
- **Quote/data:** the green set is hardcoded to `docs/`, `README.md`, `README.ru.md`, `CHANGELOG.md`, `CONTRIBUTING*`, `*/AGENTS.md`; red set includes `p.indexOf("secrets") !== -1`, `migrations/`, `.env`; there is no `.github/` rule beyond `workflows/` and `CODEOWNERS`.
- **Evidence:**
  - Green row of the live policy `*.md` (except root `AGENTS.md`) — `SECURITY.md` (mapped Green by `28ea0a8`'s boundaries line; any other root `.md`) is painted **DEFAULT DENY** by the checker.
  - Yellow rows `.github/*.yml` / `.github/*.yaml` and `.github/ISSUE_TEMPLATE/config.yml` (boundaries.md:34) — `FUNDING.yml`, `config.yml` painted **deny**.
  - The `secrets` substring rule exists in no boundaries row: `docs/secrets.md` is Green live, painted **red**.
- **Note:** two other deviations are deliberate and declared in lane W3 §5 (LICENSE/.gitignore → deny pending owner decision; `tests/**` → yellow, "new test files" kept only in the copy). The checker's conservatism (deny) is safe, but the section copy promises "Every repository path maps to an explicit zone in boundaries.md", and these rows do not.
- **Correction:** extend the classifier (root `.md` catch-all except `AGENTS.md`; `.github/` suffix rules for `*.yml`/`*.yaml`/`ISSUE_TEMPLATE/config.yml`), drop or scope the `secrets` substring, or state the approximation in the section copy.

### OVERCLAIM-1. "works identically on seven harnesses"
- **Where:** `docs/release_notes_v1.0.0.md:7` — «…без внешних зависимостей и работает одинаково на семи харнесах…».
- **Evidence:** the hook contract differs per harness by `hooks/README.md` §2: deny is `rc=2` (claude-code/zcode/cursor/copilot/codex) vs `rc=0` (gemini/antigravity); cursor/copilot/codex are fail-closed deny with no `ask`; `PostToolUseFailure` does not exist on Antigravity (a `PostToolUse`-error + `PreInvocation` queue replaces it). "Identically" is not supported anywhere.
- **Correction:** «…работает на всех семи харнесах» / "supports all seven harnesses" (drop «одинаково»).

### UNVERIFIED-1. Codex marketplace `description` acceptance
- **Where:** `.agents/plugins/marketplace.json` — `plugins[0].description` added by W3.
- **Evidence:** audit2 §4 marked Codex-schema acceptance of a `description` key UNVERIFIED; `test_codex_marketplace_manifest_contract` asserts required keys and does not forbid extras, so no test can catch a schema rejection by the Codex CLI. The same residual applies to the deliberate omissions (`.cursor-plugin/marketplace.json` `homepage`, `gemini-extension.json` keywords) — see DROPPED-3.
- **Correction:** verify against a real Codex listing/sample before the release, or accept the risk explicitly in a lane note.

### PARITY-1. Versioning-policy line formatting differs between the README twins
- **Where:** `README.md:365` vs `README.ru.md:365`.
- **Quote:** EN `Versioning policy: \`1.0.0-alpha.*\` …` (no bold); RU `**Политика версионирования:** …` (bold, copied from `CHANGELOG.md:7`). The EN source (`CONTRIBUTING.md:110`) itself is bold, so the EN twin lost the bold in transit.
- **Evidence:** line-locked counts still hold (382/382; test-locked), the sentence is otherwise the exact same policy.
- **Correction:** bold the EN lead-in (`**Versioning policy:**`) to match its source and the RU twin.

### LINK-1. Hero "Release notes ↗" is dead on `main` until the next sync
- **Where:** `docs/index.html:1226` → `https://github.com/vlv-code/meta-project/blob/main/docs/release_notes_v1.0.0.md`.
- **Evidence:** `git ls-tree -r --name-only origin/main` has no `docs/release_notes_v1.0.0.md` (144 files; `docs/**` mirror arrives with the next `sync-dist` pass — the same pass that ships this landing, so the link self-heals at sync time; documented in lane W4 §5.2). Between merge-to-dev and that sync, the front-page hero link 404s.
- **Correction:** run the `main` sync in the same release step, or point the link at `blob/dev` until then.
- All other absolute `blob/main` URLs in the landing, `config.yml`, README and CHANGELOG tag links (17/17 vs `git tag -l`) resolve. The two flagged `docs/test_report_orchestration_team.md` links are inline code spans, not links (lane W1's false-positive claim reproduced and confirmed).

### LINK-2. `SECURITY.md` never reaches `main` (from the concurrent owner commit — flagged for the maintainer)
- **Where:** `scripts/sync_dist_branch.py:32–55` `DIST_PATHS` — closed list; `SECURITY.md` is absent, while `boundaries.md` maps it Green and GitHub reads the security policy from the default branch (`main`). Private reporting is enabled per the commit message, but the policy file itself stays dev-only.
- **Correction:** owner decision — add `SECURITY.md` to `DIST_PATHS` or accept dev-only.

### DROPPED (audit findings silently dropped — not fixed and not declared left)
1. **Audit2, landing Claude tab terminal form** (`docs/index.html:1248` vs `README.md:53`): W3 §5 deferred it "to wave 2's final README pass"; wave 2 (W4) never touched it; `INSTALL_SNIPPETS.claude` (:2085) still shows only the in-app `/plugin marketplace add` form. Explicitly deferred, then silently forgotten.
2. **Audit2 §4 INCONSISTENT #2 (unify manifest descriptions "for 1.0.0")**: only the three `marketplace.json` files got the unified long description; root `plugin.json`, `.claude-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `gemini-extension.json` keep three different short variants. Not declared as left in any lane report.
3. **Audit2 §4 MISSING #2/#3** (`.cursor-plugin/marketplace.json` `homepage`; `gemini-extension.json` keywords): not acted on and not declared; the audits' own UNVERIFIED-schema caveat was neither resolved nor carried forward.
4. **Audit3 §4** (`record_obs.py --date` undocumented in `skills/record-observation/SKILL.md`): cosmetic; not fixed, not mentioned by any lane.

### STYLE
1. `README.ru.md:293` — «каноническая команда — квадро: `agent-intake-dispatcher` (интейк, …)»: «квадро» vs «квад» used by `AGENTS.md`/CHANGELOG; «интейк» vs «intake dispatcher» used later in the same sentence — mixed transliterations in one paragraph.
2. `docs/index.html:1950` (RU dict `hero.new1`) — «Реле хендоффов»; the rest of the corpus says «Handoff Packet»/«Handoff-пакетов» (the page's own team section also uses «хендоффов», so the page is internally consistent but diverges from the repo vocabulary).

---

## Verified as correct (short list)

- **CLI surfaces:** `handoff_channel.py` = exactly 12 subcommands `send|list|read|ack|delivered|push|conv-create-idle|conv-status|conv-update|conv-list|serve|doctor` (AGENTS.md §5 list is exact); `push --title/--model`, `read --path-only/--out`; loopback host validated (handoff_channel.py:1836–1838) **before** the token is read (:1876), token used only for the `x-antigravity-csrf-token` header (:1896) — SECURITY.md/CHANGELOG wording is exact. `hooks/install.py install --harness` = 7 harnesses + `all` (argparse choices fed by `ALL_HARNESSES`, install.py:29/:823). `check_boundaries.py` sanction flags exist and CI wires them (ci.yml:116–126); `SANCTION_AUTHORIZED_ACTORS = {"vlv-code"}` (:45). `deconflict` requires `--installation/--new-role` — the manage-skill fix is correct. `record_step.py`, `dist_battery.py`, `sync_dist_branch.py` bullets match their `--help`.
- **Counts:** 12 skills (`ls skills/`), 13 public scripts + 6 `_*.py`, 7 harnesses — README/AGENTS/CONTRIBUTING/landing all agree.
- **Hooks:** root `hooks.json` = `meta-project-guard` with the four events and `--red-policy ask` on the edit matcher (README claim exact); hooks/README items 9–11 match dispatch.py (token guard :2025+/2230–2233, monopoly guard :680/:2043+/2235–2238, override ordering :2241, fail-closed wrappers, SessionStart identity/UNRESOLVED block and relay banner :392–446, budget ≤4000). Landing Hook Matrix rows == hooks/README §2 for all 7 rows.
- **Honest boundary:** verbatim quote confirmed byte-exact (whitespace-normalized) in `hooks/README.md` and in the landing static + dict values (modulo the `<code>` markup, as declared); both README twins carry a same-strength paraphrase (not stronger than the reference), and the release-notes/SECURITY.md versions are weaker, never stronger.
- **Twins:** README 382/382, CONTRIBUTING 142/142; every changed hunk pairs EN↔RU with the same meaning (sole exception PARITY-1); CONTRIBUTING.ru duplicate policy line removed (the old double line is visible in the diff and confirmed reproduced); RU skill headings now EN-canonical.
- **CHANGELOG:** `[Unreleased]` at top with the four dev commits' changes (8020a79, a5ea3b6, 283587c, 541ba05 — verified in `git log`) + carrier commits (6fc51ff, 5cbc5c4, 3f21ad7); 17 tag link refs == `git tag -l` exactly; the duplicate `### Planned` inside alpha.9 removed; `[1.0.0-alpha]` heading left linkless deliberately (no such tag) and declared.
- **Templates/reference layer:** `sync_templates.py --check` and `--check --prompts` = 0 drift; template §4 relay carrier line, delegation note, §7 `--check` fix, scan SKILL fix, manage SKILL deconflict fix, channel-protocol provider row — all in place.
- **manage_report.json + test:** the new `test_manage_template_carries_schema_keys` reads the real template via the class's setUp (`templates/reports/manage_report.json`), checks `changes[]` through the engine's own `_normalize_declared_changes` and full strict `validate_report`; RED-first claim is credible (the template diff adds exactly the asserted keys).
- **test_landing_invariants.py:** the version check really `json.loads` the manifest's `framework_version`; the harness count really comes from `ALL_HARNESSES` via `ast` (the argparse single source); skill count cross-checks filesystem == `EXPECTED_SKILL_COUNT` == `.skill-row` DOM count; no-new-resource allow-list {logo.svg} with fetchable-rel filtering; relative links rejected into `docs/superpowers|archive`. Brittle spots noted but acceptable: `class="skill-row"` substring counting, `{filter_all[0], filter_all[1]}` (IndexError = loud failure), and the relative-link test only rejects the two dev-only doc dirs (a relative link to `.agents/**` or `tests/**` would pass while being dead on main — none exists today).
- **No existing test line changed in the diff** — the only test changes are the new landing file and the one added manage_reports test. Targeted suite: 124 tests OK (after 28ea0a8).
- **Landing:** HTML tag-balanced (parser walk, empty stack, no mismatches); EN/RU dictionaries 95/95 keys, no orphans either way; new/updated values semantically mirrored; install tabs and snippets match the installer and the plugin facts; "New in 1.0.0" bullets trace to CHANGELOG anchors as claimed; page loads no new external resource.

## Audit findings sampled (status)

81 findings total (audit1: 34, audit2: 27, audit3: 20). ~50 sampled; every high/medium-impact one checked against the tree.

| Status | Findings |
|---|---|
| FIXED and verified (49) | a1: README install sections, quickstart §2, scripts list, North Stars row, Harness row, entry-block dev URL; CONTRIBUTING tree (13 scripts/12 skills/hooks/manifests), EN headings, parallel runner, RU duplicate policy; CHANGELOG [Unreleased] top, link refs, Planned dupes; AGENTS.md §2 (12 skills, templates, CI, record_step, hooks line), §4 carriers/gates, §5 battery wording; roadmap banner + ADR#24 notes (RU+EN), EN Roadmap Pointer, philosophy §3.3 + §1.2 note, primitives both pointers (test files exist), temporary_overrides banner+headings, alpha.8 banner+`../CHANGELOG.md`, orchestration banner+dev-only marker. a2: hero/eyebrow counts, 12 skill rows, 7 harnesses, Antigravity matrix row, ask gates, red/yellow copy + AGENTS.md classifier, tests yellow, "other 11", install desc+tabs, hooks comment +antigravity, OG/canonical/twitter metas, footer Boosty+Contributing, docs rows, favicon comment, quickstart/team/boundary/whats-new sections, plugin.json keyword, codex description. a3: manage_report schema keys (RED→GREEN), hooks/README 9–11, channel-protocol row + closing, AGENTS §2, relay frontmatter (root+template), honest boundary in hooks/README, scan SKILL, README scripts, deconflict, sanction flags, template §7. |
| LEFT deliberately, declared (9) | a1: badge/warning bump + `[1.0.0]` heading + release_manifest bump (release-day, plan §6); a2: About/topics (owner decision, plan §1.3), og:image (needs raster asset, W3 §5), hero v1.0.0 bump (release-day); a3: init outline numbering (W2 §4), zcode `.zcode/config.json` caveat (UNVERIFIED live, W2 §4), release_manifest version (release-day), hooks/README zcode row (same UNVERIFIED). |
| DROPPED silently (4) | see DROPPED-1..4 above. |
| Produced new residuals (2) | WRONG-1 (checker rows vs live policy — partly created by 28ea0a8's new mapping), UNVERIFIED-1 (Codex description acceptance). |

## Bottom line for the merge

No blocking defect in the editors' four lanes. Before the release lane runs: fix WRONG-1 (checker rows), soften OVERCLAIM-1, bold PARITY-1, decide LINK-2 (SECURITY.md on main), and either execute or close DROPPED-1..4 explicitly. The landing's release-notes link (LINK-1) self-heals only if the `main` sync lands in the same release step — sequence it that way.

---

## Resolution (lane W5, corrective pass, 2026-12-16 — commit-less; details in `lane_W5_report.md`)

| # | Finding | Resolution |
|---|---|---|
| 1 | WRONG-1 (landing `classifyPath` vs live policy) | **Fixed** — `docs/index.html`: classifier rewritten as a pattern-driven port of `scripts/check_boundaries.py` over a locked JSON island (`#zone-policy-data`, patterns == `parse_boundaries()` of the live boundaries.md, 27 worked examples locked to the real classifier in `tests/test_landing_invariants.py:274`, RED 4 → GREEN); invented `secrets`/`migrations`/`.env` rules removed; EN/RU disclaimer states it illustrates THIS repository's policy. |
| 2 | OVERCLAIM-1 («работает одинаково на семи харнесах») | **Fixed** — `docs/release_notes_v1.0.0.md:7`: «подключены для всех семи харнесов» with the named per-harness differences (ask availability, fail-closed deny on cursor/copilot/codex, rc=2 vs rc=0), citing `hooks/README.md` §2. |
| 3 | UNVERIFIED-1 (Codex marketplace `description`) | **Resolved — key kept.** Verified against the vendor's parser source `github.com/openai/codex`: `codex-rs/core-plugins/src/marketplace.rs` recognizes `.agents/plugins/marketplace.json` and `#[serde(flatten)]`s every extra `plugins[]` key into the listing metadata (no `deny_unknown_fields`); `codex-rs/plugin/src/manifest.rs` `PluginManifest` has `description: Option<String>`. Official doc pages return HTTP 403 to non-browser fetches; the shipped parser is the decisive vendor evidence. `metadata.description` does not exist in the Codex schema. |
| 4 | PARITY-1 (versioning-line bold) | **Fixed** — `README.md:365` lead-in bolded to `**Versioning policy:**` (matches `CONTRIBUTING.md:110` and the RU twin); twins stay 382/382. |
| 5 | LINK-1 (release-notes hero link dead on `main` until sync) | **Left (sequencing)** — the URL is correct once `main` is synced; the sync of `main` is a release-step action (branch operations are out of scope for this worktree). Executed by the release lane in the same step as the merge, per this review's own correction. |
| 6 | LINK-2 (`SECURITY.md` never reaches `main`) | **Fixed** — `scripts/sync_dist_branch.py:51`: `"SECURITY.md"` added to `DIST_PATHS` (alphabetical position); locked RED-first in `tests/test_manifests_and_packaging.py:651` (RED 1 → GREEN; also asserts `.github/ISSUE_TEMPLATE/config.yml` and the edited templates ride the existing `.github`/`templates` entries). |
| 7 | DROPPED-1 (landing Claude tab terminal form) | **Left, closed explicitly** — outside lane W5's assigned tasks A–G; deferred to the release lane rather than silently (the review's demand was "execute or close explicitly"). |
| 8 | DROPPED-2 (four plugin-manifest descriptions not unified) | **Fixed** — `plugin.json:5`, `.claude-plugin/plugin.json:4`, `.cursor-plugin/plugin.json:4`, `gemini-extension.json:4` now carry the byte-identical marketplace wording; no test pins any of these texts (locks are key-set/presence/truthiness only — `tests/test_manifests_and_packaging.py:66/:602/:639`); packaging module 38/38. |
| 9 | DROPPED-3 (cursor `homepage`, gemini `keywords`) | **Closed as will-not-do** — vendor schemas unverified; adding them risks an install-breaking manifest (owner instruction of 2026-12-16). |
| 10 | DROPPED-4 (`record_obs.py --date` undocumented) | **Fixed** — `skills/record-observation/SKILL.md:48` one truthful bullet (verified against `--help`); mirrors resynchronized with one `sync_templates.py --write`; `--check` and `--check --prompts` = 0 drift. |
| 11 | STYLE-1 (RU «квадро»/«интейк») | **Fixed** — `README.ru.md:293`: «квад» (corpus term) and «intake dispatcher» (the paragraph's own Latin term); meaning unchanged, twins line-locked. |
| 12 | STYLE-2 (`hero.new1` «Реле хендоффов») | **Left (owner's call)** — not assigned to lane W5; the page is internally consistent («хендоффов» also in its team section), and a single-value change would break that consistency without a corpus-wide vocabulary decision. |

Additional lane-W5 work beyond the twelve findings: the owner's decision of 2026-12-16 — `templates/project_knowledge/boundaries.md` moves `.gitignore` and `LICENSE` to the template Red Zone (`.gitattributes` stays Green), locked RED-first by `tests/test_check_boundaries.py:1626 TestCanonicalTemplateZones` (RED 2 → GREEN 3); the obsolete old-policy lock `tests/test_docs_invariants.py:165` updated to the new contract (declared, stronger, not weakened); `docs/decisions_and_roadmap.md:559` amended in the document's dated-amendment style; synced resource copies refreshed via `sync_templates.py --write`. Verification: 184 tests OK across the five named modules, 113 OK across sync/skills modules, boundary audit 100% (300 files), diff gate conform (21 files), twins 382/382, dictionaries 131/131 both languages.
