# Workspace and Private Notes: Intake Dispatcher (`vlv-code/meta-project::zcode::zc-main::agent-intake-dispatcher`)

This document is dedicated exclusively to the in-depth working context, drafts, and role-specific specifications of `agent-intake-dispatcher` (Actor: `vlv-code/meta-project::zcode::zc-main::agent-intake-dispatcher`).
No other agent is permitted to modify the contents of this file.

---

## 1. Role-Specific Invariants and Standards
- (Local standards, code/artifact formatting rules specific to this role)
- **Output hygiene (owner correction, 2026-12-07, recurring):** no stray non-target-language insertions in RU/EN text (a Chinese fragment `避免了` leaked into a review message; owner flagged it a second time). Scan every user-facing message for foreign-script fragments before sending.
- **Verification discipline (owner correction, 2026-12-07):** never label a claim "verified against live repo" unless each factual sub-claim got its own check — a review confirmed a stale "uncommitted tree" base line from the ledger without `git log`, mis-scoped a grep (missed the init SKILL.md body where the `.agents/handoffs/` ignore entry lives), mislabeled `docs/**` as Yellow (it is Green), and repeated a wrong `.github/**` non-dist claim that contradicted DIST_PATHS visible in my own earlier output. When a grep returns the list, read the list.

---

## 2. Working Drafts and Unfinished Research
- (Intermediate notes that do not bloat the global project context)

---

## 3. Registry of External Links and Documentation
- (Links to domain specifications, API documentation, and standards)
