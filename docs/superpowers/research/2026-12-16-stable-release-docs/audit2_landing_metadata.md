# Audit 2 — Landing Page, GitHub Metadata & Distribution Manifests

Repo: `C:/Users/adm_zhuravlev/Documents/antigravity/meta-project`, branch `dev`, HEAD `541ba05` (2026-12-16).
Audit mode: read-only. Live-site equivalence verified: the `docs/index.html` blob on `main` (`gh api .../contents/docs/index.html?ref=main`) has sha `6c35aa5eeea76200b23ef39724ac670df92b881e`, identical to the working tree — everything below applies verbatim to the deployed page at https://vlv-code.github.io/meta-project/.
Pages config re-verified: `build_type: legacy`, `source: {branch: main, path: /docs}`, https enforced.

## 0. Summary

| Area | WRONG | STALE | MISSING | INCONSISTENT |
|---|---|---|---|---|
| Landing `docs/index.html` + `docs/logo.svg` | 3 | 5 | 8 | 2 |
| GitHub metadata (About, topics, `.github/`) | 0 | 0 | 4 | 0 |
| Distribution manifests (8 files) | 0 | 0 | 3 | 2 |
| **Total** | **3** | **5** | **15** | **4** |

(WRONG = contradicts the code/canonical docs; STALE = was true at an earlier version; MISSING = absent and should exist for 1.0.0; INCONSISTENT = one surface disagrees with another.)

Bottom line for the stable release: the landing is well-built (zero external requests, working EN/RU toggle, no broken links) but is frozen at **v1.0.0-beta.1 / 10 skills / 6 harnesses**, while the product is at **1.0.0-beta.8 / 12 skills / 7 harnesses** with Antigravity and ZCode carriers and the relay-handoff/relaunch-team skills that the page never mentions.

---

## 1. Landing Page Inventory (`docs/index.html`, 2045 lines; `docs/logo.svg`, 4 lines)

### 1.1 Sections in order
1. **Sticky header** (`.navbar`, line 1083): brand (inline SVG diamond + `meta·project`), nav links `#install #zones #hooks #skills #docs`, EN/RU `lang-toggle`, GitHub button (`https://github.com/vlv-code/meta-project`), mobile hamburger + drawer (all 5 anchors + GitHub).
2. **Hero** (`section.hero`, line 1138): eyebrow `v1.0.0-beta.1 · 10 skills · 6 harnesses · stdlib Python` (line 1140); H1 "A meta-layer above your repo for AI coding agents."; lead sentence; CTAs `Install` → `#install` (btn-primary), `GitHub ↗` (btn-secondary), `Releases ↗` → github releases (text-link). Below: 3-column "architecture strip" (`.layers-strip`): `project_knowledge/`, `team/`, `hooks/dispatch.py` with one-line descriptions.
3. **Core Capabilities** (`#capabilities`, line 1173): 2x3 hairline grid (`.cap-grid`): Git-native Memory, Dynamic Role Synthesis, Machine-Enforced Boundaries, Thin Cross-Harness Hooks ("across 6 harnesses"), Deterministic Updates & Inspection, Evidence-First Triage.
4. **Install** (`#install`, line 1229): desc "Native manifests for Claude Code, Cursor, Codex, GitHub Copilot, and Gemini CLI in one repository."; 5 underline tabs (`.install-tab`): Claude Code | Cursor/Codex/Copilot | Gemini CLI | Hooks Installer | skills.sh; one code panel + Copy button (JS `INSTALL_SNIPPETS`, lines 1800-1806); note "Per-skill installers copy only skill folders. `sync-architecture` is standalone; the other 9 depend on `scripts/` and `templates/`…" (line 1254).
5. **Zone Policy & Path Check** (`#zones`, line 1262): 4 columns GREEN/YELLOW/RED/DEFAULT DENY (RED copy: "Passports, secrets, migrations, CI policy — explicit confirmation required.", line 1283); interactive path checker (`.path-checker`) with 4 sample chips and a hardcoded JS classifier `classifyPath` (lines 1833-1873).
6. **Hook Matrix** (`#hooks`, line 1331): desc "Six harnesses routed through a single `hooks/dispatch.py` script…"; table with 5 rows (claude-code/zcode, cursor, gemini, copilot, codex), columns Harness | Config | Events | PreToolUse/Gate.
7. **Skills** (`#skills`, line 1391): filter tabs `All (10) / Lifecycle / Daily / Governance`; 10 `.skill-row` entries (init, manage, update, decommission, ground, scan, record-observation, sync-architecture [daily · standalone], tune, triage).
8. **Documentation** (`#docs`, line 1497): 8 `.doc-row` links: README.md, README.ru.md, AGENTS.md, hooks/README.md, docs/primitives.md, docs/decisions_and_roadmap.md, CHANGELOG.md, Releases.
9. **Footer**: inline SVG + "MIT License · vlv-code/meta-project"; links GitHub / Issues / Releases.

### 1.2 Language & meta
- Bilingual EN/RU via an inline JS dictionary (`I18N`, lines 1577-1795), `data-i18n` / `data-i18n-html` attributes, `<html lang="en">` default, `document.title` switched per language, choice persisted in `localStorage("meta_project_lang")`. RU is **JS-only** — not present in static HTML, so crawlers index only EN.
- Head (lines 3-12): `charset`, `viewport`, `title`, `meta description`, `theme-color #0b0e14`, `icon logo.svg`. **No Open Graph tags, no Twitter card, no canonical URL, no hreflang.**

### 1.3 Assets & external requests
- **Zero external requests.** All CSS inline (lines 14-1076), all JS inline (lines 1570-2043), fonts are system stacks (`--font-sans`, `--font-mono`), favicon is same-origin `docs/logo.svg` (4-line SVG, dark tile #0B0E14 + two diamonds), brand/footer icons are 3 inline SVGs, no analytics, no CDN. The page itself practices the framework's zero-dependency claim — worth stating on the page.
- Clipboard uses `document.execCommand("copy")` fallback (line 1923) — works in sandboxed frames.

### 1.4 Links & anchors
- All in-page anchors resolve: `#install` (1229), `#zones` (1262), `#hooks` (1331), `#skills` (1391), `#docs` (1497); `#capabilities` (1173) exists but is not in nav (fine). Brand `href="#"` = top.
- All 8 external doc links verified to exist on `main` via `gh api repos/vlv-code/meta-project/contents/<path>?ref=main`: README.md, README.ru.md (42,968 B), AGENTS.md, hooks/README.md, docs/primitives.md, docs/decisions_and_roadmap.md, CHANGELOG.md, /releases. **No broken links.**
- Docs gap: README also links `docs/decisions_and_roadmap.en.md`, `docs/framework_philosophy_and_vision.md`, `docs/test_report_alpha_skill.md`, `docs/test_report_orchestration_team.md`, `CONTRIBUTING.md` — none are on the landing.

### 1.5 Responsive behaviour
- `@media (max-width: 820px)` (line 980): nav links hidden, hamburger shown, hero/section padding reduced, layers-strip → 1 col, cap-grid → 1 col, zones-row → 2 cols, skills/docs lists → 1 col.
- `@media (max-width: 540px)` (line 1045): tighter container padding, zones → 1 col, code panel stacks (copy button aligns end), GitHub nav button hidden (still in mobile drawer).

### 1.6 Design system (for future editors)
- **Tokens** (`:root`, lines 18-42): bg `#0b0e14`, surface `#111621`, surface-hover `#161c2a`; borders `rgba(255,255,255,.08)` / strong `.16`; text `#f1f5f9` primary / `#94a3b8` secondary / `#64748b` muted; zone colors green `#22c55e`, yellow `#f59e0b`, red `#ef4444`, deny `#94a3b8` (reserved for zone UI only); sans + mono system font stacks; `--max-w: 960px`, `--nav-h: 60px`, `--radius: 6px`, `--transition: 150ms ease`. Matte, hairline-divided, no grids/glows/blur.
- **Reusable components**: `section` + `section-header/section-label/section-title/section-desc` for any new section; `cap-grid/cap-item` for 2-col feature blocks; `skills-list/skill-row/skill-name/skill-tag/skill-desc` + `filter-tabs/filter-tab` for lists; `doc-row/doc-title/doc-meta` for link rows; `install-note` (`.emphasized` variant) for callouts; `code-panel` + `copy-btn` for commands; `btn/btn-primary/btn-secondary/text-link` for CTAs; `zone-dot dot-*` for status dots. i18n: add keys to both `I18N.en` and `I18N.ru` and use `data-i18n` (text) or `data-i18n-html` (markup).

---

## 2. Landing findings table

| file:line | Sev | What it says | Evidence | Proposed fix |
|---|---|---|---|---|
| docs/index.html:1140, 1588, 1697 | STALE-high | `v1.0.0-beta.1 · 10 skills · 6 harnesses · stdlib Python` (EN static + EN dict + RU dict) | `templates/release_manifest.json` `framework_version` = `1.0.0-beta.8`; CHANGELOG.md head `## [1.0.0-beta.8] - 2026-12-16`; `gh release list` latest `v1.0.0-beta.8` | "v1.0.0 · 12 skills · 7 harnesses · stdlib Python" at release (or `v1.0.0-beta.8 · 12 skills · 7 harnesses · stdlib Python` until then) in all 3 places |
| docs/index.html:1400, 1758 (tabs "All (10)"); 1407-1490 (10 rows) | STALE-high | Skills list has 10 entries; missing `relay-handoff`, `relaunch-team` | `ls skills/` = 12 dirs; tests/test_manifests_and_packaging.py:31 `EXPECTED_SKILL_COUNT = 12  # + relay-handoff (Wave R) and relaunch-team (Wave S S6)` | Add 2 rows (copy in §3-B); change "All (10)" → "All (12)" in EN + RU dicts |
| docs/index.html:1140, 1205, 1337, 1588, 1607, 1640, 1697, 1716, 1749 | STALE-high | "6 harnesses" (hero eyebrow, caps c4, hooks desc; EN+RU) | `python -I hooks/install.py install --help` → `--harness {claude-code,zcode,cursor,gemini,copilot,codex,antigravity,all}` = 7; hooks/README.md §2 matrix has 7 rows | Replace "six"/"6" with "seven"/"7" in all 9 places |
| docs/index.html:1351-1381 (table) | WRONG-med | Hook Matrix has 5 rows — **Antigravity absent** | hooks/README.md §2 row `antigravity`: config `.agents/hooks.json` (or plugin-root `hooks.json`), events `SessionStart, PreToolUse (edit/write/run_command), PostToolUse, PreInvocation`, gate `allow/ask/force_ask/deny (rc=0)`; hooks.json:1-47; tests/test_hooks.py `TestAntigravityRootHooksJson` | Add row: `antigravity \| hooks.json (plugin root) / .agents/hooks.json \| SessionStart, PreToolUse, PostToolUse, PreInvocation \| allow / ask / deny (rc=0)` |
| docs/index.html:1356, 1367 ("allow / deny (rc=2)", "allow / deny (rc=0)") | WRONG-med | Gate column omits the `ask` decision | hooks/README.md §2: claude-code/zcode & gemini = `allow / ask / deny`; README.md:183 "Hook enforcement defaults to interactive `ask` for Red Zone writes" | "allow / ask / deny (rc=2)" (claude-code/zcode), "allow / ask / deny (rc=0)" (gemini); cursor/copilot/codex stay fail-closed |
| docs/index.html:1283, 1737 (RED copy); 1838-1845 (checker) | WRONG-med | RED: "Passports, secrets, migrations, CI policy…"; checker classifies `AGENTS.md` → red | templates/project_knowledge/boundaries.md:23 "Yellow Zone … `AGENTS.md` — root project passport"; README.md:179 "Yellow: AGENTS.md, pyproject.toml" | RED copy → "Secrets, migrations, CI policy, auth — explicit confirmation required."; YELLOW copy → "The AGENTS.md passport, skills, templates, core logic — edits require verification."; checker: `AGENTS.md` → `yellow` |
| docs/index.html:1861-1870 (checker) | WRONG-low | checker: everything under `tests/` → GREEN (default chip `tests/test_hooks.py` shows GREEN "Autonomous edits allowed") | templates/project_knowledge/boundaries.md:24 "Yellow Zone … `tests/**` (existing regression test suite)" (Green is *creating new* `tests/test_*.py`, line 12) | Split: `tests/test_*.py` (new) → green, other `tests/**` → yellow; or at minimum re-point the default chip to `docs/` so the first verdict the visitor sees is uncontroversial |
| docs/index.html:1254, 1620, 1729 | STALE-med | install note: "the other 9 depend on `scripts/` and `templates/`" | README.md:73 "the other eleven require the repository's `scripts/` and `templates/`"; 12 skills − 1 standalone = 11 | "…the other eleven depend on…" (EN+RU) |
| docs/index.html:1235, 1616, 1725 | MISSING-high | Install desc lists only "Claude Code, Cursor, Codex, GitHub Copilot, and Gemini CLI" — no Antigravity, no ZCode | Carriers exist: root `hooks.json` (Antigravity plugin manifest), installer `--harness antigravity`, ZCode verified in hooks/README.md §3.5; ZCode plugin cache ships `meta-project 1.0.0-beta.7` | "Native manifests and hook installers for Claude Code, Cursor, Codex, GitHub Copilot, Gemini CLI, Antigravity, and ZCode in one repository." Add two tabs or extend Hooks Installer comment |
| docs/index.html:1804 | INCONSISTENT-med | Hooks tab: `# also supports: cursor | gemini | copilot | codex | zcode` | installer help shows `antigravity` too | `# also supports: cursor | gemini | copilot | codex | zcode | antigravity` |
| docs/index.html:1248-1249 vs README.md:53-56 | INCONSISTENT-low | Claude tab shows only in-app `/plugin marketplace add …` | README.md:53 gives terminal form `claude plugin marketplace add vlv-code/meta-project` | Keep in-app form, add comment line `# terminal: claude plugin marketplace add vlv-code/meta-project` |
| docs/index.html:3-12 | MISSING-med | No OG/Twitter/canonical meta | head has only charset/viewport/title/description/theme-color/icon | Add `og:title`, `og:description`, `og:url` = `https://vlv-code.github.io/meta-project/`, `og:image` (needs a raster 1200x630, e.g. `docs/og.png` — SVG is not supported by most crawlers), `og:image:alt`, `twitter:card summary_large_image`, `link rel="canonical"` |
| docs/index.html:1549-1565 | MISSING-low | No support/donate, no CONTRIBUTING | README.md:9-10 donate badges (Boosty, USDT TON); `.github/FUNDING.yml` → `https://boosty.to/oovlvoo`; README.md:331 CONTRIBUTING.md | Footer links: add `Boosty ↗` and `Contributing`; or a small "Support" doc-row |
| docs/index.html:1504-1544 | MISSING-low | Docs grid lacks research dossier & contributing | README.md:312-319 links `docs/decisions_and_roadmap.en.md`, `docs/framework_philosophy_and_vision.md`, `docs/test_report_alpha_skill.md`, `docs/test_report_orchestration_team.md` | Add doc-rows: "Framework Philosophy & Vision" (`docs/framework_philosophy_and_vision.md`), "ADRs (EN)" (`docs/decisions_and_roadmap.en.md`), "Contributing" (`CONTRIBUTING.md`) — reuses `.doc-row` |
| docs/index.html:12 | STALE-low | `<!-- Or switch to external file on GitHub Pages: <link rel="icon" … href="logo.svg"> -->` while line 11 already does exactly that | trivial | Delete the comment |
| docs/index.html (whole) | MISSING-med | No quickstart, no agent-team/relay section, no honest hooks boundary, no "what's new", no release-status wording | README has all of these (Quickstart §, Components relay-handoff/relaunch-team, README:210 "local pre-commit hook is a convenience layer") | See §3 drafted sections |
| docs/logo.svg | OK | Dark tile + two diamonds, matches inline brand SVG and `--bg` | favicon + header reuse the same paths | none |

Landing positives to keep: zero external requests; working EN/RU toggle with persistence; all anchors and outbound links resolve; interactive path checker and hook matrix are strong differentiators; responsive behaviour coherent at 820/540 px.

---

## 3. Sections to ADD to the landing (drafted copy, placement, CSS reuse)

Page is bilingual — every addition ships EN + RU keys in `I18N`. Placement follows the existing section rhythm (`section` + hairline border).

### A. "Quickstart" — new section directly after `#install` (`id="quickstart"`)
Reuse: `section-header` + `cap-grid` (3 items) + `install-note`.
- label EN `Start` / RU `Начало`
- title EN `Quickstart` / RU `Быстрый старт`
- desc EN `Three commands from plugin to a governed repository.` / RU `Три шага от установки плагина до управляемого репозитория.`
- c1 EN: **1. Install** — "Pick a tab above — the plugin ships manifests for seven harnesses." / RU: **1. Установите** — «Выберите вкладку выше — плагин несёт манифесты для семи харнесов.»
- c2 EN: **2. Initialize a repo** — "In any target repository, tell the agent: `Prepare the repository for agent workflows using the init-meta-project skill`. It generates `AGENTS.md` and `.agents/project_knowledge/` without touching your code." / RU: **2. Инициализируйте репозиторий** — «В любом целевом репозитории скажите агенту: `Prepare the repository…` (см. EN). Агент создаст `AGENTS.md` и `.agents/project_knowledge/`, не трогая ваш код.»
- c3 EN: **3. Optional: assemble a team** — "`Assemble agent team using manage-meta-project skill` composes repo-specific roles; `Decommission agent team…` archives them safely." / RU: **3. Опционально: соберите команду** — «…manage-meta-project соберёт роли под репозиторий; decommission безопасно их заархивирует.»
- Note (install-note): EN "Solo mode works too — one agent under machine-enforced boundaries, no team required." / RU «Работает и одиночный режим — один агент под машинным контролем границ, без команды.»

### B. Two new skill rows in `#skills` (+ "Orchestration" filter or fold into Governance)
Reuse: `skill-row` + `skill-name`/`skill-tag`/`skill-desc`; update `filterAll` to "All (12)" / «Все (12)». Recommended new filter tab `Orchestration` / «Оркестрация» (reuse `.filter-tab`).
- `relay-handoff` — tag `orchestration · optional`; desc EN: "Delivers a structured Handoff Packet into another role's session — via a channel provider (Claude Code), native session tools (ZCode), the agentapi `push` helper (Antigravity), or the session-start banner." / RU: «Доставляет структурированный Handoff Packet в сессию другой роли — через канал (Claude Code), нативные сессионные инструменты (ZCode), helper `push` agentapi (Antigravity) или баннер session-start.»
- `relaunch-team` — tag `orchestration · optional`; desc EN: "Recreates launched role chats on an orchestrator-hosted installation from their stored system prompts." / RU: «Пересоздаёт запущенные чаты ролей на orchestrator-hosted-установке из сохранённых системных промптов.»

### C. "Agent Team & Handoffs" — new section after `#skills` (`id="team"`)
Reuse: `section-header` + `cap-grid` (3-4 items) or extend the hero strip's `team/` column with a link here.
- label EN `Orchestration` / RU `Оркестрация`; title EN `One Passport, a Whole Team` / RU «Один паспорт — целая команда»
- item 1 EN: **Dynamic roles** — "manage-meta-project composes roles (intake dispatcher, developer, quality guardian, GitHub steward) from repo analysis — passports, system prompts, and private notes under `.agents/team/`." / RU перевод по образцу hero.layer2.
- item 2 EN: **Relay handoffs** — "relay-handoff passes a structured Handoff Packet between role chats; the interaction topology (`route` / `chain`) decides whether every hop is mediated by the intake dispatcher or recorded peers talk directly." / RU аналог.
- item 3 EN: **Safe resizing** — "decommission-meta-project archives roles with telemetry closeout and task reassignment; nothing is deleted destructively." / RU аналог.

### D. Honest boundary note in `#hooks` (directly under the table)
Reuse: `install-note` (default, not emphasized).
- EN: "What hooks are — and are not. They are policy gates over agent tool calls and git commits, not a sandbox: a role with a shell can reach the environment through code. Self-certification is countered in CI by the trusted boundary gate; the local hook is a convenience layer, and a user-sanctioned Red Zone commit needs the explicit `META_PROJECT_ALLOW_RED_ZONE=1` environment." 
- RU: «Что хуки делают — и чего не делают. Это политические гейты над tool-вызовами агента и git-коммитами, а не песочница: роль с оболочкой может добраться до окружения через код. От самоаттестации защищает CI (доверенный boundary gate); локальный хук — удобство-слой, а санкционированный пользователем коммит в Red Zone требует явной переменной `META_PROJECT_ALLOW_RED_ZONE=1`.»
- Evidence: README.md:209-210; hooks/README.md §3; CHANGELOG beta.8 "honest boundary" declaration.

### E. "New in 1.0.0" — small block inside the hero, under `.hero-actions` (or as the first `#docs` row)
Reuse: `install-note.emphasized` (yellow left rule, surface background) so it reads as a highlight.
- EN: "New in 1.0.0: native Antigravity carrier (agentapi `push`), ZCode session-tool carrier, `relay-handoff` & `relaunch-team`, `route`/`chain` interaction topology, and ledger Assignments." 
- RU: «Новое в 1.0.0: нативный перевозчик Antigravity (agentapi `push`), сессионные инструменты ZCode, `relay-handoff` и `relaunch-team`, топологии `route`/`chain` и Assignments в реестре задач.»
- Evidence: CHANGELOG.md beta.7-beta.8 entries.
- Status wording until the stable tag ships: eyebrow keeps `v1.0.0-beta.8` and the note says "preparing the stable 1.0.0"; `release.yml` computes pre-release automatically from the tag suffix (alpha/beta/rc ⇒ prerelease), so the first stable tag will surface GitHub's "Latest release" chip with no workflow change (`.github/workflows/release.yml:13 PRERELEASE - computed from the tag suffix`).

### F. Install: Antigravity & ZCode tab (or extend the Hooks tab)
Reuse: existing `install-tab` + `INSTALL_SNIPPETS` JS object (lines 1800-1806).
- Add snippet key `antigravity`: `python3 hooks/install.py --harness antigravity` (+ comment `# or install the plugin — native root hooks.json is included`); 
- Add snippet key `zcode`: `python3 hooks/install.py --harness zcode` (+ comment `# plugin path: the same .claude-plugin package is consumed by ZCode`).
- Reword section desc per §2 row above.

### G. Docs rows to append (`.doc-row` reuse)
- "Contributing" → `CONTRIBUTING.md`; "Framework Philosophy & Vision" → `docs/framework_philosophy_and_vision.md`; "ADRs (EN)" → `docs/decisions_and_roadmap.en.md`; optionally "Team Test Report" → `docs/test_report_orchestration_team.md`.
- Footer: add `Boosty ↗` (https://boosty.to/oovlvoo — mirrors FUNDING.yml) and `Contributing`.

---

## 4. Manifest matrix

| Manifest | name | version | description (core sentence) | author/owner | homepage/repo | keywords | Extra keys | Consumed by |
|---|---|---|---|---|---|---|---|---|
| `plugin.json` (root) | meta-project | 1.0.0-beta.8 | "Agentic environment and context organization framework: project passport (AGENTS.md), dynamic knowledge slices, and procedural skills for any repository." | vlv-code | github.com/vlv-code/meta-project (both) | agents, context, skills, **claude-code**, python, meta-project | `$schema` pinned to agent-plugins.org 1.0.0 | Agent Plugins CLI (`npx plugins add`) → VS Code, Cursor, Copilot, Codex per README |
| `.claude-plugin/plugin.json` | meta-project | 1.0.0-beta.8 | same + "**Install, inspect, and adapt your agent environment with one command.**" (longest, most compelling) | vlv-code | both URLs | agents, context, skills, claude-code, python, meta-project | — | Claude Code plugin install; **ZCode consumes the same package** (cache `…zcode/cli/plugins/cache/meta-project/meta-project/1.0.0-beta.7`) |
| `.claude-plugin/marketplace.json` | meta-project (marketplace) | none (correct) | "…project passport, dynamic knowledge slices, and procedural skills…" (short form) | owner vlv-code | homepage on plugins[0] (test-locked) | — | plugins[0].source "./" | `claude plugin marketplace add vlv-code/meta-project` |
| `.cursor-plugin/plugin.json` | meta-project | 1.0.0-beta.8 | short+parens form (same as root) | vlv-code | both URLs | agents, context, skills, **cursor**, python, meta-project | — | Cursor |
| `.cursor-plugin/marketplace.json` | meta-project | none (correct) | short form | owner vlv-code | **no homepage on entry** (Claude marketplace has one) | — | plugins[0].source "./" | Cursor marketplace flow |
| `.agents/plugins/marketplace.json` (Codex) | meta-project | none | **NO description field at all** | — (owner implicit via interface) | **no homepage** | — | `interface.displayName "Meta-Project"`, plugins[0]: source{local, ./}, policy{AVAILABLE, ON_INSTALL}, category "Developer Tools" | Codex `.agents/plugins` |
| `gemini-extension.json` | meta-project | 1.0.0-beta.8 | short+parens form | vlv-code | both URLs | **no keywords** | — | Gemini CLI (`gemini extensions install <repo url>` — command syntax UNVERIFIED against Gemini docs; consistent with README "Installs via … Gemini CLI (`gemini-extension.json`)") |
| `hooks.json` (root) | key `meta-project-guard` | n/a | n/a (schema: events→commands) | n/a | n/a | n/a | SessionStart; PreToolUse matchers `edit_file|…|multi_replace_file_content` (`--red-policy ask`) + `run_command`; PostToolUse `*`; PreInvocation | Antigravity plugin root |

Accuracy verdicts:
- All descriptions say what the plugin does today (passport + knowledge slices + skills) and are truthful ("for any repository" holds). None misrepresents.
- Under-told everywhere: no manifest mentions the boundary gates/hooks, the multi-harness span (Claude Code, Cursor, Codex, Gemini CLI, Copilot, Antigravity, ZCode), or the agent team — the single strongest differentiators. Proposed unified long description (fits everywhere; only `.claude-plugin/plugin.json` carries it today, plus first sentence): "Agentic environment and context organization framework: an AGENTS.md project passport, dynamic knowledge slices, machine-enforced boundary zones with hooks for Claude Code, ZCode, Antigravity, Cursor, Codex, Copilot, and Gemini CLI, an optional agent team with relay handoffs, and twelve procedural skills — zero dependencies, Python 3.10+ stdlib." (Keep each vendor's required keys unchanged; see §5 constraints.)
- INCONSISTENT #1: root `plugin.json` keyword `claude-code` — this manifest targets the Agent Plugins CLI (VS Code/Cursor/Copilot/Codex). Swap to `agent-plugins` (and/or `vscode`, `codex`); `keywords` is a free array, no test pins its members.
- INCONSISTENT #2: description length variants (root/short, claude-plugin/long, marketplaces/short) — acceptable, but converge on one short + one long form for 1.0.0.
- MISSING #1: `.agents/plugins/marketplace.json` has no description → the Codex listing shows a nameless blurb-less entry. The test (§5) asserts required keys but does not forbid a `description` on plugins[0]; whether Codex's schema accepts it is UNVERIFIED — verify against a Codex marketplace sample before adding.
- MISSING #2: `.cursor-plugin/marketplace.json` plugins[0] has no `homepage` (Claude marketplace has one, test-locked). Adding it is not forbidden by any test; Cursor schema acceptance UNVERIFIED.
- MISSING #3: `gemini-extension.json` has no keywords (test requires only name/version/description; if Gemini schema lacks keywords, leave as is — UNVERIFIED).
- Version parity: all four versioned manifests = `1.0.0-beta.8` = `templates/release_manifest.json.framework_version` (verified by reading each file). No drift.

## 5. What the tests lock (so a later edit doesn't break CI)

All in `tests/test_manifests_and_packaging.py` unless noted:
- **Version locks** (`TestFrameworkVersionLock`, lines 281-305): `.claude-plugin/plugin.json.version` == `templates/release_manifest.json.framework_version`; root `plugin.json.version` == same. (`TestVendorMarketplaceManifests`, 593-639): `.cursor-plugin/plugin.json.version` == framework_version; `gemini-extension.json.version` == framework_version; gemini `description` truthy. ⇒ A version bump must change `templates/release_manifest.json` first; `.github/workflows/release.yml:51-77` additionally fails the release unless tag == manifest == CHANGELOG section == "both README badges".
- **Root plugin.json closed key set** (`TestAgentPluginsContract`, 308-334): `$schema` pinned to `https://agent-plugins.org/schemas/1.0.0/plugin.schema.json`; `name` must match `^[a-z0-9][a-z0-9.-]{0,63}$`; top-level keys closed to `{$schema, name, version, description, author, homepage, repository, license, keywords, extensions}` — **adding any new key fails CI**.
- **Claude plugin manifest** (`TestClaudePluginContract`, 337-364): `name` kebab-case `^[a-z0-9]+(-[a-z0-9]+)*$`; `author` object with non-empty `author.name`; `version/homepage/repository/license` required.
- **Claude marketplace** (`TestMarketplaceContract` 368-403 + `test_claude_marketplace_manifest_has_homepage` 606-613): `name`, `owner.name` non-empty; each `plugins[]` entry has string `name` and non-empty string `source`; `plugins[0].homepage` must equal exactly `https://github.com/vlv-code/meta-project`.
- **Codex marketplace** (`test_codex_marketplace_manifest_contract`, 569-591): `name == "meta-project"`; `interface` dict with truthy `displayName`; `plugins[0]`: `name`, `source == {source: "local", path: "./"}`, `policy == {installation: "AVAILABLE", authentication: "ON_INSTALL"}`, `category == "Developer Tools"`. (Extra keys not asserted either way.)
- **Cursor manifests** (`test_cursor_plugin_manifest_contract` 593-604, `test_cursor_marketplace_manifest_contract` 615-628): plugin: name, version==framework_version, presence of `description, author, homepage, repository, license, keywords`, `license == "MIT"`; marketplace: name, `owner.name` truthy, `plugins[0].name`, `plugins[0].source == "./"`.
- **Skill packaging** (`TestSkillInventory` 483-492: exactly 12 `skills/*/SKILL.md`; `TestPackagingFrontmatter` 495-561: every SKILL.md frontmatter has `license: MIT`, `compatibility` containing "Python 3.10+", and **no** `version` under a `metadata:` block — version is single-sourced; the 9 `WAVE_P_SKILLS` descriptions must stay byte-identical to git HEAD).
- **Hooks manifests** (`TestWaveZ3HooksManifestAndPackaging` 686-757): `templates/release_manifest.json` must register `hooks/dispatch.py` (kind script) with `requires` exactly `[scripts/check_boundaries.py, scripts/inspect_meta_project.py, scripts/compact_memory.py, scripts/triage_incident.py, scripts/_common.py, scripts/verify_identity.py, scripts/handoff_channel.py, scripts/_report_intake.py, scripts/record_step.py]`; `hooks/install.py` requires `[hooks/dispatch.py, scripts/check_boundaries.py, scripts/_common.py]`; `hooks/hooks.json` and `hooks/README.md` are resources with specific requires; **root `hooks.json` must NOT appear in the release manifest** (plugin-dist only). `tests/test_hooks.py`: `test_hooks_json_has_quotes_and_all_4_events` (1148-1169) locks `hooks/hooks.json` to 4 events, matchers `Edit|Write|MultiEdit` + `Bash`, `${CLAUDE_PLUGIN_ROOT}` quoting and `--red-policy ask`; `TestAntigravityRootHooksJson` (1910-1963) locks every command string of root `hooks.json` exactly (including `--red-policy ask` on the edit matcher).
- **Dist sync** (`TestSyncDistBranchFiltering` 642-683): `.agents/plugins`, `.cursor-plugin`, `gemini-extension.json`, `hooks`, `hooks.json` must stay in `scripts/sync_dist_branch.py` `DIST_PATHS`.
- **Landing**: `grep -rn "index.html" tests/` → nothing. **No test locks docs/index.html** — the stale counts/versions on the page are invisible to CI; only manual review catches them. (`tests/test_docs_invariants.py` locks README.md/README.ru.md parity, anchors, core sections, versioning policy, and `test_codeowners_file_present_and_valid` — relevant if README wording changes.)

---

## 6. GitHub-facing metadata proposals

- **About description** (current: "Agentic context organization framework: project passports (AGENTS.md), dynamic knowledge slices, zero-dependency boundary enforcement, and procedural skills for AI agents."): accurate. Proposal (stays within truth, adds carriers + team): "Agentic context framework for AI coding agents: AGENTS.md project passport, dynamic knowledge slices, machine-enforced boundary zones (hooks, not a sandbox), an optional agent team with relay handoffs, and 12 procedural skills — zero dependencies, Python 3.10+ stdlib, portable across Claude Code, ZCode, Antigravity, Cursor, Codex, Copilot, and Gemini CLI." If too long, drop the parenthetical.
- **Homepage** `https://vlv-code.github.io/meta-project/` — correct; keep.
- **Topics** (14 used; GitHub cap 20; each proposal is factual):
  - `claude-code` — largest search surface; marketplace + hooks first-class.
  - `cursor` — `.cursor-plugin` manifests.
  - `gemini-cli` — `gemini-extension.json` + hooks.
  - `zcode` — native carrier (session tools) — unique differentiator, near-zero competition.
  - `claude-plugin` — the ecosystem term used by the Claude marketplace directory.
  - `multi-agent` — the agent team / relay-handoff orchestration (more searched than "agent-team").
  - Consider dropping none; `antigravity` already present. (GitHub requires lowercase-hyphen; all fine.)
- **Issue templates** (`.github/ISSUE_TEMPLATE/`):
  - MISSING `config.yml` — add `blank_issues_enabled: false` + contact links (Boosty from FUNDING, Discussions if enabled). 
  - `bug_report.md` — add an environment field "Meta-Project version / manifest version (e.g. 1.0.0-beta.8)" and extend the harness examples to "…, Codex, Gemini CLI, ZCode" (currently only "Google Antigravity, Claude Code, Cursor", line 27). No stale versions or role names found.
  - `feature_request.md` — fine as is.
- **`pull_request_template.md`** — no stale references, but under-locks the project's own rules: add to the checklist "- [ ] Boundary check clean: `python scripts/check_boundaries.py --boundaries .agents/project_knowledge/boundaries.md --diff HEAD --allow-red-zone`" (mandated by AGENTS.md §5), extend Type of Change with "Hooks / manifests" and "Tests", and add a conventional-commit hint (`feat|fix|docs|chore(scope): …` — the repo's actual log convention). 
- **`FUNDING.yml`** — VALID: `custom: ["https://boosty.to/oovlvoo"]` matches the supported `custom` array format and the README badge. Optional: add a second `custom` entry pointing at a support page that carries the USDT TON address (crypto addresses have no dedicated FUNDING key).
- **`CODEOWNERS`** — valid; 3 rules, all `@vlv-code`, with an honest comment that branch protection is configured separately. No change needed for 1.0.0.

---

## 7. Fifteen findings ordered by visitor impact

1. **Hero eyebrow stale**: `v1.0.0-beta.1 · 10 skills · 6 harnesses` (docs/index.html:1140; dicts 1588, 1697) vs reality 1.0.0-beta.8 / 12 / 7 — the first claim every visitor reads is three versions out of date. No CI test guards the page.
2. **Install section hides Antigravity and ZCode** (1235, 1616, 1725; tabs 1240-1244): the two newest native carriers are absent from the install path — the exact "what to supplement" the owner asked for.
3. **"All (10)" + 10 skill rows** (1400/1758; 1407-1490): `relay-handoff` and `relaunch-team` missing; `EXPECTED_SKILL_COUNT = 12` in tests confirms.
4. **Hook Matrix missing the Antigravity row and the `ask` decision** (1351-1381): the table under-sells both the 7th harness and the interactive Red-Zone `ask` policy that README calls the default.
5. **RED zone copy says "Passports"** (1283/1737) and the checker sends `AGENTS.md` → RED (1838-1845), contradicting the canonical template (`templates/project_knowledge/boundaries.md:23` — Yellow) and README's own glossary example — on the page's most interactive feature.
6. **"the other 9 depend on scripts/ and templates/"** (1254/1620/1729) vs README's "the other eleven" — stale count from the 10-skill era.
7. **No Open Graph/canonical meta** (head 3-12): link-shares render bare; no og:image (SVG unsupported — needs a raster asset).
8. **No quickstart** — the visitor gets install commands but never the one prompt that starts the product (`Prepare the repository… using the init-meta-project skill`, README:249-251).
9. **No agent-team/relay-handoff section** — the orchestration story (roles, route/chain topology, Handoff Packets, Antigravity agentapi push, ZCode session tools) exists only in README.
10. **No honest boundary statement** — "hooks, not a sandbox" (README:209-210, CHANGELOG beta.8 honest-boundary declaration) should be on the page next to the hook matrix; also missing `META_PROJECT_ALLOW_RED_ZONE=1` escape hatch.
11. **Codex marketplace entry has no description** (.agents/plugins/marketplace.json) — the listing ships mute; add if the Codex schema allows (test shape won't block; schema acceptance UNVERIFIED).
12. **Root plugin.json keyword `claude-code`** on the Agent Plugins manifest (plugin.json:16) — wrong vendor signal for the VS Code/Copilot/Codex channel; swap to `agent-plugins` (free-form array, no test pin).
13. **Docs grid missing research dossier & contributing** (1504-1544): framework_philosophy_and_vision.md, decisions_and_roadmap.en.md, CONTRIBUTING.md not linked from the landing; footer has no Boosty link despite FUNDING.yml.
14. **No "What's new in 1.0.0" / status block** — pre-release status is invisible on the page; `release.yml` auto-computes prerelease from the tag suffix, so the first stable tag fixes GitHub's missing "Latest release" chip with no workflow change — the page should say it once.
15. **Issue/PR templates under-guard the project's own invariants** — no issue `config.yml`, no framework-version field in the bug report, PR checklist lacks the boundary-diff gate and conventional-commit convention.

*UNVERIFIED items marked inline: exact `gemini extensions install` CLI syntax; Codex/Cursor schema acceptance of extra keys (`description`, `homepage`); whether the repo's own in-flux `.agents/project_knowledge/boundaries.md` differs from the canonical template (excluded per task constraints).*
