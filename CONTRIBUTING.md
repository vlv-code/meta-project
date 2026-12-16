# Contributing Guide

[English](CONTRIBUTING.md) | [Русский](CONTRIBUTING.ru.md)

We welcome contributions to the agent environment framework for repositories (**Meta-Project**)!

This document outlines repository structure, rules for adding and modifying skills and templates, and the Pull Request submission process.

---

## 1. Architectural Principles

All changes and new skills must align with core architectural principles:
1. **No Context Bloat:** `AGENTS.md` contains only essential invariants, guiding principles (North Stars), stack declarations, and navigation maps. Dynamic logs and details are delegated to `.agents/project_knowledge/`.
2. **Read + Opportunistic Refresh:** When reading meta-knowledge slices, agents must verify them and update discovered gaps.
3. **Non-Destructive Update:** Initialization and synchronization scripts must preserve existing user data (`observations.md`, custom invariants) on repeated runs.
4. **Machine-Readable Glob Boundaries:** Responsibility zones in `boundaries.md` are defined via strict glob patterns.

---

## 2. Repository Structure

```text
meta-project/
├── .github/                       # Issue & PR templates, CI workflows
│   ├── ISSUE_TEMPLATE/
│   ├── pull_request_template.md
│   └── workflows/ci.yml
├── docs/                          # Architecture decisions, test reports, and roadmap
├── hooks/                         # Thin harness hook adapters (see hooks/README.md)
│   ├── dispatch.py
│   ├── hooks.json
│   ├── install.py
│   └── README.md
├── scripts/                       # Automation and boundary enforcement scripts
│   ├── check_boundaries.py
│   ├── compact_memory.py
│   ├── dist_battery.py
│   ├── handoff_channel.py
│   ├── inspect_meta_project.py
│   ├── manage_reports.py
│   ├── record_obs.py
│   ├── record_step.py
│   ├── sync_dist_branch.py
│   ├── sync_templates.py
│   ├── triage_incident.py
│   ├── update_meta_project.py
│   ├── verify_identity.py
│   └── _*.py                      # private stdlib helpers imported by the scripts above
├── skills/                        # Autonomous skills catalog (12 skills)
│   ├── decommission-meta-project/
│   ├── ground-meta-project/
│   ├── init-meta-project/
│   ├── manage-meta-project/
│   ├── record-observation/
│   ├── relaunch-team/
│   ├── relay-handoff/
│   ├── scan-meta-project/
│   ├── sync-architecture/
│   ├── triage-incident/
│   ├── tune-meta-project/
│   └── update-meta-project/
├── templates/                     # Canonical deployment templates
│   ├── AGENTS.md
│   ├── global/
│   │   └── AGENTS.md
│   ├── project_knowledge/
│   │   ├── architecture.md
│   │   ├── boundaries.md
│   │   ├── observations.md
│   │   ├── tasks.md
│   │   └── weak_spots.md
│   ├── team/
│   │   ├── profile.md
│   │   ├── notes.md
│   │   └── system_prompt.md
│   ├── reports/                   # Canonical init/manage/update/tune report schemas
│   └── release_manifest.json
├── plugin.json                    # Agent Plugins manifest
├── hooks.json                     # Native Antigravity plugin-root hooks manifest
├── .claude-plugin/                # Claude Code plugin & marketplace manifests
├── .cursor-plugin/                # Cursor plugin manifest
├── gemini-extension.json          # Gemini CLI extension manifest
└── tests/                         # Automated structural and metadata integrity tests
```

---

## 3. Development and Standards

### Adding or Modifying Skills (`skills/`)
- Each skill is placed in a separate directory: `skills/<skill-name>/SKILL.md`.
- `SKILL.md` must include valid YAML frontmatter with `name` and `description` fields:
  ```markdown
  ---
  name: <skill-name>
  description: >-
    Clear description of when and why the skill is invoked.
  ---
  ```
- Mandatory sections in the skill body (all twelve skills use exactly these English headings):
  - `## When to invoke skill`
  - `## Execution steps` (step-by-step algorithm with checkpoints).

### Modifying Templates (`templates/`)
- `templates/AGENTS.md` and `templates/project_knowledge/*.md` must remain concise and language/framework-agnostic.
- Placeholders follow the `{{VARIABLE_NAME}}` format.

### Versioning and Release Policy
**Versioning policy:** `1.0.0-alpha.*` — breaking changes are allowed at any time (pre-contract phase). `1.0.0-beta.*` — backward compatibility within the beta line is a stated goal; breaking changes land only when the minor series is bumped (`1.0.0-beta.N` → `1.1.0-alpha.1`, never as a patch/pre-release bump inside `1.0.0-beta.*`), each with a migration note. `>=1.0.0` — strict SemVer.
---

## 4. Local Verification (Testing)

Run local repository integrity tests before committing (zero external dependencies required):

```bash
python -m unittest discover -s tests -p "test_*.py"

# Fast parallel run across all available CPU cores (same tests, shorter wall time):
python tests/run_parallel.py
```

All tests must pass with an `OK` status.

---

## 5. Pull Request Workflow

1. Create a topic branch from `dev` (ADR #23: `dev` is the integration branch; `main` is the derived distribution branch kept in sync automatically — do not target it with PRs):
   - `feat/<feature-name>` for new features and skills.
   - `fix/<fix-description>` for bug fixes in templates or skills.
   - `docs/<topic>` for documentation and reports.
2. Make atomic Conventional Commits:
   - `feat: add in-memory synthesis flush to init-meta-project`
   - `fix: correct glob pattern in boundaries template`
   - `docs: update empirical test report`
3. Ensure local tests pass.
4. Open a Pull Request targeting `dev`, filling out the standard PR template; maintainers merge it there and the sync workflow mirrors the distribution content into `main`.
5. Wait for GitHub Actions CI checks to pass.

> **Note for contributors:** the development branch (`dev`) carries the maintainers' live agent installation — `.agents/team/*/notes.md` and `.agents/project_knowledge/observations.md` intentionally contain the maintainers' internal agent-workflow history (dogfooding by design; visible on fork). The `main` branch ships without `.agents/`.
