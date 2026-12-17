# Plan — Assignment 13: Data Hygiene & Privacy (pre-1.0 minimum)

Status: OPEN | Mode: route | Opened 2026-12-17 by the Intake Dispatcher
Plan file: `docs/superpowers/plans/2026-12-17-data-hygiene-privacy.md`

## 1. Owner authority

- 2026-12-17: the owner forwarded an external auditor's "Data Hygiene & Privacy"
  proposal and instructed to apply it ("надо применить подходы отсюда"); in the
  follow-up he confirmed the motivation: the PEC incident leaked a password into
  shared memory (a local-network credential, but a leak nonetheless); every repo
  the owner runs through meta-project carries his real PC account name and folder
  paths in commits; he does not want downstream users to face worse consequences.
- The release decision (tag now vs. after this Assignment) stays with the owner.
  Wave 1 of this Assignment is valid under either branch.

## 2. Evidence baseline (dispatcher's own read-only scan, 2026-12-17)

Leak surface confirmed in the PUBLIC repo (vlv-code/meta-project):

| File | What rides in git |
|---|---|
| `.agents/project_knowledge/archive/tasks_archive.md:159-160` | absolute artifact path `C:/Users/adm_zhuravlev/.../capture.log` + sha256 (the triage `artifact=` mechanism) | <!-- PRIVACY-WAIVE: LOCAL_USER_PATH -->
| `.agents/project_knowledge/archive/observations_202612.md:13,65,77,78` | temp-dir paths (`C:/Users/ADM_ZH~1/AppData/...`), a scratch-project path, session id `sess_55af...` | <!-- PRIVACY-WAIVE: LOCAL_USER_PATH -->
| `docs/superpowers/research/2026-12-16-stable-release-docs/audit2_landing_metadata.md:3` | `Repo: C:/Users/adm_zhuravlev/...` | <!-- PRIVACY-WAIVE: LOCAL_USER_PATH -->
| `docs/superpowers/research/2026-12-16-stable-release-docs/audit3_reference_layer.md:3` | same |

Clean: the live slices (observations/tasks/weak_spots/architecture/boundaries)
carry no local user paths; no private keys; no internal IPs (192.168.*) under
`.agents/`, `docs/`, `scripts/`, `tests/`; `.agents/handoffs/` is ignored and
untracked. One REVIEW-class email hit in
`docs/superpowers/plans/2026-11-30-hooks-discussion.md`.

Auditor's code claims — verification results:

| Claim | Verdict |
|---|---|
| `update_meta_project.py:931` — local source path in framework-lock | NOT reproduced: line 931 is the journal (relative POSIX paths); lock `source` = repository/ref/commit_sha/origin/channel, all logical (`update_meta_project.py:1026-1034`); `origin` is a kind (`_update_bundle.py:802`) |
| `_update_merge.py:693` — approved-plan path in the report | CONFIRMED in substance, stale line: `_update_merge.py:723` `"approved_plan_file": plan_file` passes the CLI value through verbatim, absolute path included |
| `triage_incident.py:404` — real artifact path stored | CONFIRMED in substance, stale line: `_extract_artifact_meta` (`triage_incident.py:329-336`) records `str(artifact_path)` absolute; it lands in tracked evidence lines (section 2, row 1) |
| `triage_incident.py:763` — command+result in the journal | line stale (now a `TriageError` raise); `cmd=`/`observed=` do ride evidence lines by evidence-first design — a content check before write is the ask |
| record_obs / record_step / manage_reports — unsanitized free text | CONFIRMED by absence: no `scripts/_privacy.py`, no `scripts/check_privacy.py` |
| remove the global `*.lock` rule | PARTLY DONE: the scaffold carries the narrow pattern since e1df141 (`skills/init-meta-project/SKILL.md:102`); the framework's own `.gitignore:25` still has global `*.lock` (Red Zone, parked) |
| full local-artifact ignores in init | DONE for `handoffs/`, `update-journal.json`, `update-plan.json`, `update-engine.lock` (same SKILL.md line); the single `.agents/local/` contract is post-1.0 |

## 3. Design decisions locked by the dispatcher

- **Two action spaces, never conflated:**
  - WRITER policy (record_obs, record_step, triage, reports): SECRETS (private
    key, credential) → **refuse the write**, non-zero exit, "prepare a safe
    version" message; IDENTIFIERS/PATHS (user home, temp dir, UNC, session id,
    internal IP/DNS, domain account, hostname, email) → **redact to placeholders**,
    the write proceeds.
  - CHECKER verdicts (`check_privacy.py`): BLOCK / REVIEW / INFO on content, per
    the auditor's table; BLOCK = do not commit.
- **No finding ever carries the matched raw value:** category + severity + line +
  column + `digest8` (first 8 hex of the sha256 of the match). Checker output and
  refusal messages must not echo values — the checker must not become a leak vector.
- **Strict-by-default:** privacy profiles are post-1.0; until then every writer
  runs the strict rule set, and credentials are refused in ALL profiles.
- **Portable placeholders:** `<LOCAL_USER_HOME>`, `<LOCAL_TEMP>`, `<UNC_SHARE>`,
  `<SERVER_NN>` / `<USER_NN>` stable aliases within one record; `AppData`-style
  segments map to portable forms (`%LOCALAPPDATA%`). Technical value (cause,
  diagnostic steps, solution, verification, sha256, sizes) is always preserved.
- **Zero-dependency:** stdlib only (re, hashlib, dataclasses, pathlib, json,
  subprocess for git). No third-party imports, ever.
- **Primary evidence is never auto-rewritten:** the checker only reports; a writer
  redacts only what it is about to write; historical files are cleaned only by the
  owner-sanctioned step in section 6.

## 4. Lanes

### Lane P1 — `scripts/_privacy.py` (NEW, wave 1, dev lead)

Public API (locked):

- `classify(text, *, categories=None) -> list[Finding]`
- `redact(text) -> tuple[str, list[Finding]]` (stable aliases per call)
- `sanitize_or_refuse(text, *, context) -> str` (raises `PrivacyRefusal` with a
  safe message on BLOCK-severity secrets; echoes no value)
- `Finding`: category, severity, line, column, digest8 — dataclass, no raw value

Categories and severity (strict default):

- BLOCK (refuse at writers / BLOCK at checker): `PRIVATE_KEY`, `CREDENTIAL`
  (password=/token=/secret= patterns, PEM headers, .env values, credential URLs). <!-- PRIVACY-WAIVE: CREDENTIAL -->
- REDACT at writers / BLOCK at checker for committed content: `LOCAL_USER_PATH`,
  `LOCAL_TEMP_PATH`, `UNC_PATH`, `INTERNAL_IP` (RFC1918),
  `INTERNAL_DNS` (.local/.lan/.internal/.corp), `DOMAIN_ACCOUNT` (DOMAIN\user),
  `HOSTNAME` (best-effort); `EMAIL` and `SESSION_ID` → REVIEW at the checker.
  (AMENDED 2026-12-17, wave-1 amendment: SESSION_ID demoted from BLOCK — the
  manage reports and the launch verdicts exist to record session ids, the
  auditor's table says REVIEW, and synthetic fixtures must not block forever.)
- Context allowlist (never findings): example.com/org/net, RFC5737 documentation
  IPs (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24), localhost/127.0.0.1,
  RFC 2606 reserved TLDs (.invalid/.test/.example — AMENDED 2026-12-17),
  already-redacted placeholders.

RED tests first: `tests/test_privacy_module.py` — adversarial (realistic key
header, password in URL, both Windows path styles with spaces/unicode, UNC with
IP, `sess_*` ids, `DOMAIN\user`, RFC1918 ranges, emails, internal DNS suffixes) +
false-positive control (ordinary ledger prose, identifiers like `user_path`) +
the no-raw-value contract + alias stability + refuse-on-secret.

### Lane P2 — `scripts/check_privacy.py` (NEW, wave 1, dev lead)

CLI (locked): `--audit-tree [--json]`, `--staged [--json]`; rc 0 clean / 1 any
BLOCK; output blocks `[PRIVACY_BLOCK]` / `[PRIVACY_REVIEW]` / `[PRIVACY_INFO]`
with File / Line / Category / Action (+digest8), never the matched value; the
checker never modifies files; `--audit-tree` scans tracked files (`git ls-files`),
`--staged` scans exactly the content about to be committed (`git show :<path>`);
binary files skipped with an INFO note.

RED tests first: `tests/test_check_privacy.py` — temp git repos for both modes,
the format contract, the no-value-echo contract (a fixture secret must not appear
in stdout), rc codes, binary skip.

### Lane P2b — inline waiver marker (wave 2, dev lead)

- The `PRIVACY-WAIVE: <CATEGORY>` inline marker recognized by check_privacy: a
  finding on a line carrying the marker for its category downgrades to INFO with
  the waiver noted; without the marker the patterns are never weakened. Purpose:
  the synthetic fixture hits (tests/test_hooks.py:2786 and :3383,
  tests/test_lifecycle_acceptance.py:1075, tests/test_inspect_meta_project.py:804)
  stay legal without allowlisting the patterns themselves.
- RED first: tests/test_check_privacy.py gains the marker contract (waived line →
  INFO; wrong category → still BLOCK; marker without a finding → inert).

### Lane P3b — adjudication lane (added 2026-12-17 after the wave-2 report)

- The provenance form for framework-lock `source.repository`: URL-like values
  verbatim, any other value `<LOCAL_SOURCE>#` + sha256[:12]; the consumer audit
  ran first (no functional dependency on the raw local path); the regression
  exclusion flipped into the full assertion. This confirms the auditor's
  original framework-lock claim was right for local-path mode.
- PRIVACY-WAIVE markers extended to every BLOCK/REVIEW-class hit of the six
  untracked wave files (76 waived findings, 0 unmarked); the post-commit
  projection stays 22 BLOCK + 44 REVIEW.
- The writer gate extended to the triage promote/close-probe fields and
  record_step --plan (gate after the path validation, before any write).
- The five pre-existing pyflakes warnings fixed (a release prerequisite: the CI
  lint step is whole-tree and the tree was lint-red at HEAD, era 798ccaf).

### Lane P3 — sanitization on write (wave 2, dev lead, after the P1 API is stable)

- `record_obs.py`: issue/solution/path fields through `sanitize_or_refuse` before write.
- `record_step.py`: title/goal/next/summary + telemetry through the same gate.
- `triage_incident.py`: record-evidence/probe text through the gate; artifact meta
  becomes `{"name": <basename>, "sha256": ..., "size_bytes": ..., "mtime_utc": ...,
  "path": "<LOCAL_ARTIFACT>"}` — the absolute path never persists.
- update engine: report `approved_plan_file` → `{"name": <basename>, "sha256": ...}`
  (or an equivalent portable identifier); regression test asserting framework-lock
  and reports carry no absolute local paths.
- `manage_reports.py verify`: exported report fields through `classify`; BLOCK fails verify.

RED tests first: `tests/test_privacy_integration.py` (adjustments inside existing
tool tests only where a fixture legitimately trips the gate — each listed in the report).

### Lane P4 — passport invariant + prompts (RED ZONE — SANCTIONED by the owner 2026-12-17; routed inside wave 2)

- North Star "Privacy by Default & Portable Knowledge" (the owner's EN/RU wording)
  + the "permission to USE ≠ permission to PUBLISH" invariant in root `AGENTS.md` §1
  and `templates/AGENTS.md` (Decision-RTL required), one line in the four role
  system prompts. Sanctioned by the owner's "да" of 2026-12-17. The optional CI
  leg for `check_privacy` was NOT part of that yes — workflows stay Red Zone, a
  separate decision.

### Lane P5 — Guardian acceptance (after wave 2)

- Full battery including the new tests; probes: an observation carrying a fake
  secret is refused and the ledger is unchanged; a redacted observation keeps
  cause/steps/solution/verification and loses every identifier; checker output
  contains no fixture secret; `--staged` and `--audit-tree` agree on a fixture tree.
- Baseline assertion: `check_privacy.py --audit-tree` on the tree of today reports
  BLOCK only in the four files of section 2 (plus the REVIEW email hit) and nothing
  else — those four files are cleaned only under the owner's separate word (section 6).

### Lane M — Steward commit service (after P5)

Conventional commits by explicit path; no push, no tag, no release.

## 5. Waves and isolation

- Wave 1 = P1 + P2 (new files only — zero risk to the existing tools while any
  release work may be in flight). The dispatcher verifies (tests + battery sanity)
  before wave 2 is routed.
- Wave 2 = P3 (touches the core ledger writers — isolated behind the wave-1 gate)
  + P4 (sanctioned by the owner; passport/templates/prompts; zero file overlap
  with P3) + P2b (the waiver marker). The wave-1 gate: the amendment's
  module-level verification green (test_manifests_and_packaging + the two privacy
  modules); the full battery rides at the wave-2 gate.
- P4 starts only on the owner's direct confirmation (Red Zone: passport, templates,
  prompts; a CI leg for check_privacy is a workflow — Red Zone, separate decision).
- No dispatcher tree writes while a role's battery runs (battery returns rc=3 on
  tree mutation).

## 6. Owner decisions

1. Release branch — **DECIDED 2026-12-17: A** ("1.0.0 после Assignment 13 —
   именно так делаем"). The tag still waits for the owner's release word and the
   push sanction (commit `6874fd1`) at execution time.
2. P4 Red Zone sanction — **GRANTED 2026-12-17** (the owner's "да"): the
   invariant wording into AGENTS.md + templates + role prompts, routed inside
   wave 2. The optional CI leg for `check_privacy` was not part of the yes — it
   stays a separate decision (workflow = Red Zone).
3. The tracked-file cleanup — REFRAMED 2026-12-17 after the wave-1 audit-tree
   baseline (my original grep was too narrow): 69 BLOCK + 9 REVIEW over 306
   tracked files; after the SESSION_ID demotion the BLOCK count is ~26, of which
   4 are synthetic test fixtures (waived by lane P2b), leaving ~22 real
   machine-identifier hits over ~10 files (the four originals plus the
   harness-control-surfaces and agentapi-carrier research docs, the
   universal-init plan, and live observations.md:13). The owner's choice
   (redact in place / leave as is / history rewrite as a separate procedure) is
   PENDING on the reframed picture. If redact: executed with the wave-1
   `_privacy.redact()` rules (placeholders + sha256 kept), and the P5 baseline
   assertion becomes "zero BLOCK findings tree-wide except the waived fixtures".

## 7. Not in this Assignment

Privacy profiles (public/internal/private/restricted); `.agents/local/`
consolidation; `check_privacy --history`; git history rewriting; scan/tune
integrations; external scanners; handoff-packet sanitization (local state,
ignored); the framework's own `.gitignore` edits; any push/tag/release.