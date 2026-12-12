# Workspace and Private Notes: GitHub Steward & Release Captain (`vlv-code/meta-project::zcode::zc-main::agent-github-steward`)

This document is dedicated exclusively to the in-depth working context, drafts, and role-specific specifications of the ZCode `agent-github-steward` instance (Actor: `vlv-code/meta-project::zcode::zc-main::agent-github-steward`).
No other agent is permitted to modify the contents of this file.

---

## 1. Role-Specific Invariants and Standards
- ZCode installation operates as a parallel copy of the canonical `agent-github-steward` role; the Antigravity instance at `.agents/team/agent-github-steward/` is read-only reference for this installation.

---

## 2. Working Drafts and Unfinished Research
- (Intermediate notes that do not bloat the global project context)

---

## 3. Registry of External Links and Documentation
- (Links to domain specifications, API documentation, and standards)

---

## Resolved: jwave_p lock test (closed 2026-11-30, no action required)

The pending action recorded on 2026-11-23 is obsolete. Facts verified on
dev @ `ab0ede5`:
- The parallel live session resolved the lock test itself in `1e99870`
  ("fix(tests): resolve jwave_p lock test, clean-room harness test env,
  and zc steward profile frontmatter"); the same commit repaired this
  role's `profile.md` frontmatter after telemetry rows had been appended
  ABOVE the frontmatter block (steward closeout error, corrected
  externally — rows moved to the telemetry section at the bottom).
- `a1c523f` ("test(domains): consolidate wave test suites into domain
  modules") then removed `tests/test_jwave_p.py` entirely: the file no
  longer exists on dev, and the fix snippet stored here was a no-op
  anyway (its broken/fixed byte literals were identical).
- The ADR #23 closure content itself is intact:
  `docs/decisions_and_roadmap.md` carries the `[ЗАКРЫТО 2026-11-23]`
  markers for consequences (3)-(5) and zero `[OPEN 2026-11-23]`.
- Open flag for the Guardian (not a steward call): the closure-marker
  lock (assertNotIn `[OPEN 2026-11-23]` / assertIn
  `[ЗАКРЫТО 2026-11-23]`) did not survive the `a1c523f` consolidation —
  no module under `tests/` asserts those markers anymore. Re-adding it
  in the appropriate domain module is a Guardian decision.

## Standing rule: git identity in verification worktrees (closed 2026-12-12)

`.git/config` of the main repository is SHARED by every linked
worktree: `git config user.name ...` inside a temp worktree writes the
main repo's identity unless `extensions.worktreeConfig` is enabled.
Three sync-dist simulation rounds wrote the meta-project-sync-bot
identity there this way; 54 commits since 9302d4d carry that author
(~25 of them already pushed - rewriting is prohibited, they stay).

Closed recipe, effective immediately:
- NEVER run `git config user.*` inside a simulation worktree.
- A scratch mirror commit needs no bot identity at all: the shared
  vlv-code identity is fine for a disposable mirror commit, or scope
  it per-command: `git -c user.name=X -c user.email=Y commit ...`, or
  export GIT_AUTHOR_NAME/EMAIL and GIT_COMMITTER_NAME/EMAIL for the
  sim command only - env propagates to the script's child git commit
  without touching any config.
- After any worktree session: `git config --show-origin --get
  user.name` must resolve to `vlv-code` before the next real commit.

## Lessons: shared ledger staging and drop-and-re-insert (owner directive, 2026-12-12)

1. While another role has an open row in a shared ledger file, stage that
file BY HUNK (index-level filtered patch), never as a whole. A whole-file
`git add` sweeps in-flight rows - it happened three times (3479a00,
906b584, c4f8ef0).
2. After a drop-and-re-insert of a block, do not re-insert by hand:
compare the working file with the blob of the commit that carried the
block (`git diff <commit> -- <file>` must be empty) and restore from that
commit (`git restore --source=<commit> --worktree -- <file>`) - the
mechanism's own bytes, correct placement and true status lines included.
Hand re-insertion put the Step 214 block inside the closed Assignment 2
and left both status lines stale; the c4f8ef0 restore returned everything
(true lines verified by --assignment-recount --dry-run).
3. tasks.md stays uncommitted until the dev lead closes Step 214; the two
HEAD defects (live rule 5 backfill vs committed template rule 7; Assignment
1 count) heal when the T6b commit lands, or earlier by a forward commit
restoring the old rule 5 line and the 8-of-8 count - no rewriting.
