# Responsibility Zones and Change Boundaries

This document defines the agent's level of autonomy when modifying the repository using explicit file path glob patterns.

Red-Zone Policy: ask
> *Hook enforcement mode for Red/Black Zone edits (`ask` | `force_ask` | `deny`): `ask` prompts for interactive confirmation; `force_ask` always prompts in Antigravity without "Always Allow" caching; `deny` blocks hard. Overrides global plugin `--red-policy` per repository; edit here to customize, while invalid or duplicate directives fail closed to `deny`.*

Sanction-Authorized-Actors: vlv-code
> *Authorized maintainer logins for SHA-bound Red Zone sanctions (`.github/red-zone-sanction.json`); if omitted, falls back to `vlv-code`, while duplicate, empty, or malformed directives fail closed to an empty set.*

---

## Green Zone (Autonomous Modification)
Files and directories that the agent can modify autonomously to accomplish the current task:
- Creating new tests (`tests/test_*.py`, `tests/test_unit_*.py`) for auxiliary utilities.
- `docs/**`, `*.md` (except the root `AGENTS.md`) — technical documentation and reports (`CHANGELOG.md`, `CONTRIBUTING.md`, `README.md`).
- `.agents/team/*/notes.md` — private workspace notes modified exclusively by the role owner.
- In-code documentation (docstrings, function comments).
- `.gitattributes` — repository-wide EOL contract configuration (LF checkout policy).
- `.agents/handoffs/**` — handoff relay packets (local working state, ignored by VCS; never committed).

---

## Yellow Zone (Modification with Mandatory Verification)
Areas requiring elevated caution and mandatory local test execution (the full battery: `python tests/run_parallel.py`, about 2 minutes; equivalent to the serial `python -m unittest discover -s tests -p "test_*.py" -v`):
- `AGENTS.md` — root project passport (requires careful verification and opportunistic refresh).
- `tests/**` (auxiliary project tests). **Test emasculation protection invariant:** weakening `assert` checks or adjusting golden data to match broken code is strictly prohibited.
- `skills/**` — procedural skills (`SKILL.md`) and their logic.
- `templates/** (except boundaries.md)` — meta-project templates (`AGENTS.md`, `project_knowledge/**`, `team/**`).
- `scripts/** (except scripts/check_boundaries.py)` — automation tools and auxiliary scripts.
- `adapters/**` — the root adapter package (client-detail adapters: host-harness detection, the relay carrier — the W15 P2-1 promotion of scripts/_adapters); mandatory verification mirroring scripts/**.
- `.agents/skills/**` — local repository agent skills.
- `.agents/project_knowledge/** (except boundaries.md)` — meta-knowledge slices (updated via opportunistic refresh protocol).
- `.agents/team/**` — active role passports, system prompts, and team archive.
- `.agents/*.json` — project registries and identity binding definitions.
- `.agents/reports/**` — initialization and team management audit reports.
- `.github/*.yml`, `.github/*.yaml` — repository-level GitHub configurations (e.g., `FUNDING.yml`).
- `.github/ISSUE_TEMPLATE/config.yml` — GitHub issue-form configuration (contact links, the blank-issue switch).
- `.claude-plugin/**`, `plugin.json` — plugin packaging manifests (declarative metadata, version-locked by tests).
- `.agents/plugins/**` — Codex CLI plugin marketplace manifest.
- `.cursor-plugin/**` — Cursor Marketplace plugin manifests.
- `gemini-extension.json` — Gemini CLI extension manifest.
- `hooks/**`, `hooks.json` — thin harness hook adapters, installer, and Antigravity plugin-root hook manifest.

---

## Red Zone (Prohibited Without Direct User Confirmation)
Critical areas of the project. Any modification requires mandatory prior confirmation from the user:
- `scripts/check_boundaries.py` — core security and boundary gate enforcement script.
- `*boundaries.md` — responsibility zones and change boundaries policy files.
- `tests/test_integrity.py` — specification of architectural integrity and framework contracts (modifying checks is equivalent to altering platform specs).
- `.github/workflows/**` — GitHub Actions CI/CD pipelines (`ci.yml`).
- `.github/CODEOWNERS` — repository code ownership and pull request approval rules.
- `LICENSE` — repository legal license (MIT).
- `.gitignore` — global git ignore rules.
- `.github/red-zone-sanction.json` — SHA-bound maintainer sanction file (root of trust for sanctioned Red Zone pushes; changes are themselves Red Zone and require sanction coverage).

---

## Default Deny (Black Zone / Unmapped Paths Invariant)
Any directory or file path not explicitly listed in Green, Yellow, or Red zones above is strictly classified as **Red Zone by Default**. Autonomous modifications to unmapped paths are prohibited. Prior to touching unmapped code, the agent MUST consult the user and perform an *Opportunistic Refresh* of `boundaries.md` to map the path to its appropriate zone.

