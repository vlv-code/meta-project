# Acceptance — Assignment 13: Data Hygiene & Privacy (P5)

**Date:** 2026-12-17
**Actor:** vlv-code/meta-project::zcode::zc-main::agent-quality-guardian
**Attribution:** authored by the Guardian; transcribed from verdict packet h-d649790bf4c6, relayed by the dispatcher per the preservation request h-8e1730ad0d26 (the Assignment 12 precedent).
**Tree:** HEAD 245dbf6 plus the uncommitted Assignment 13 work — 36 changed files and the six untracked wave files (the plan, `scripts/_privacy.py`, `scripts/check_privacy.py`, and the three privacy test modules). Authority: packet h-594f3d3bb558; plan `docs/superpowers/plans/2026-12-17-data-hygiene-privacy.md`; the owner's decisions recorded in its sections 1 and 6.
**Method:** the full battery run alone in the working tree, announced before it started; independent probes on a robocopy scratch and disposable temp repositories — the live slices were never written; my own `classify` re-run for the post-commit projection; the audit-tree, verify, pyflakes and sync gates read-only.

## Verdict

**ACCEPT WITH FINDINGS** — every lane (P1, P2, P2b, P3, P3b, P4) passes. The findings F1-F3 are waiver-marker items on non-fixture lines; none hides a real detection; all are ruled non-blocking for the Steward's Lane M commits (the dispatcher's ack of h-d649790bf4c6 records the same).

## 1. The battery

`python tests/run_parallel.py`, announced before start (packet h-fd768b7d3066), run alone:

> Total Tests Run: **1723** (the wave-2 1714 plus the 9 P3b additions — exactly the expectation) · Classes Executed: **357 / 357** · Failures: **0** · Errors: **0** · Skipped: **7** · Wall-Clock: **334.02 s** · **[OK] All tests passed.** · rc **0**

**numstat and the full status list are identical before and after** (baseline captured after my Step 414 open row): the battery wrote nothing to the tree.

The seven skips, named: the **6x50 Linux writer stress** (test_lock_protocol), the **four real dir_fd syscall probes** (test_write_guard DirFdProbeTests), and **two symlink-privilege skips on this host** (test_triage_incident `test_symlink_escape_refused_when_supported` — "host environment does not permit creating symlinks"; test_update_engine_security `test_symlinked_dest_refused_no_exfil` — the junction variant covers the escape class here, the symlink variant rides POSIX/CI).

Disclosure, refused as a finding: an early scare about a concurrent `observations.md` write during the run was **my own misreading** — the dispatcher's CORRECTED observation line (mtime 10:12) predated the baseline, and the numstat never moved. The tree was stable for the whole run.

## 2. RED/GREEN review — the ruling on every adjustment since 245dbf6

All four wave-2 test adjustments are **mandated by contract, not weakening**, and each is equal-or-stricter:

1. `tests/test_triage_incident.py:453` — the close-probe closure regex now pins `artifact=capture\.log \(path=<LOCAL_ARTIFACT>\) \| sha256=`; the old form asserted the absolute-path shape that the meta change removed. Stricter: it pins the name, the placeholder and the digest.
2. `tests/test_triage_incident.py:1337` and `tests/test_skills_and_templates_contracts.py:323-327` — the manifest pins now expect `["scripts/_common.py", "scripts/_privacy.py"]`: the packet's own requires edge; exact `assertEqual` kept.
3. `tests/test_update_engine.py:1353-1361` — `approved_plan_file` is asserted as the `{"name", sha256}` record computed from the plan bytes: stricter, it binds the content, and the absolute path must not persist.

The **five tracked fixture markers** (test_hooks.py:2786, :3383; test_lifecycle_acceptance.py:1075; test_inspect_meta_project.py:804; test_handoff_channel.py:2538) are comment-only appends on synthetic fixture lines — assertions and string contents untouched — and the audit shows exactly 5 waived INFO in the tracked tree.

The **P3b extensions** verified by diff and re-execution: the promote/close-probe/`--plan` gates read as described (gate after the path validation, before any write); the **provenance flip** — `test_framework_lock_and_report_carry_no_absolute_local_paths` now asserts `ABS_PATH_RE` over the whole lock and report with the wave-2 single-field exclusion gone (my end-to-end probe corroborates); the **pyflakes fixes** (compact_memory `os`, test_lock_protocol `rs_out` capture with `communicate()` kept and commented, test_update_engine_defects `_resolve_target` import, triage `Union`) are behavior-neutral and the tree is lint-clean.

The **test-emasculation invariant** (boundaries.md:24): no assertion weakened anywhere; markers and pin updates are data/contract changes as the invariant says — and the marker-on-non-fixture-line rule produces exactly the F1-F3 recorded in section 4, not smoothed away.

## 3. The probes — nine groups, 34 independent checks, all green

1. **Fake-secret refusal (5/5):** an observation carrying the fixture secret through `record_obs.py` on the scratch copy — rc 1, `[PRIVACY-REFUSAL]`, the value echoed nowhere, the observations file byte-identical, no row appended.
2. **Identifier redaction (5/5):** the same CLI with a user path + AppData, a `sess_` id, an RFC1918 IP, a DOMAIN-account-shaped identifier and an email — rc 0, the row appended, **every machine identifier gone**, cause/steps/solution/verification (including the sha256) preserved, placeholders present.
3. **No-value-echo end to end (7/7):** the checker output (both modes), the refusal message and the `manage_reports verify` error carry category + line + digest8 and never the value — verified on a fixture repo and on a real update-report variant whose origin carried the secret (verify rc 1, `privacy BLOCK: CREDENTIAL at line N (digest8=...)`, payload invalid).
4. **--staged == --audit-tree (2/2):** identical (line, category, severity, waived) sets on the fixture tree, both rc 1.
5. **P4 (all verified):** the two bullets byte-identical (sha256 of lines 14+18 equal) across root `AGENTS.md` == `templates/AGENTS.md` == the init skill resource == the `.agents` mirror; rule 16 present exactly once, one single wording, in all eight `.agents/team/*/system_prompt.md` files and `templates/team/system_prompt.md` (9 files); sync gates 0 drift (plain and `--prompts`, "8 file(s) carry every template rule"); the Decision-RTL reviewable in the wave-2 report body section 3 — all five fields.
6. **Baseline (exact):** `--audit-tree` on the live tree — 306 scanned, 0 skipped, rc 1, **22 BLOCK + 44 REVIEW**; the four files line-precise (observations_202612.md:13,65,77,78; tasks_archive.md:159x2,160; audit2_landing_metadata.md:3; audit3_reference_layer.md:3) plus the plan-section-6 reframed set (live observations.md:13, universal-init plan:75,77, harness-control-surfaces verification:44x3 + zcode:23,25,49,50,51, agentapi-carrier:82, hybrid-carrier:15); REVIEW = 43 SESSION_ID + 1 EMAIL; exactly the 5 tracked fixture markers waived. **Post-commit projection** by my own `classify` re-run over the six untracked files: per-file findings 1/0/4/55/12/4, BLOCK=58 REVIEW=18, **waived=76, unmarked=0** → +0 BLOCK, +0 REVIEW.
7. **Provenance (7/7):** unit — URL verbatim, local path → `<LOCAL_SOURCE>#<12 hex>` with no "Users", idempotent, sentinels pass — plus end-to-end: a real apply from a local-path source records the converted form, the origin path appears nowhere in the lock, no "Users" or drive substring in the whole lock text.
8. **pyflakes (rc 0):** the CI command verbatim (`ci.yml:138-141`): `python -m pyflakes scripts/ tests/` — zero warnings tree-wide. Local pyflakes 4.1.0 (Python 3.14.4); the CI pin is 4.0.3 — this run is the authoritative confirmation before the release push, with the version delta stated plainly: the CI leg re-confirms at the push.
9. **Waiver contract (9/9):** wrong-category marker still BLOCKs; partial waiver on a multi-category line (CREDENTIAL → INFO/WAIVED-INLINE while LOCAL_USER_PATH still BLOCKs); inert marker produces no finding; the unmarked line keeps both BLOCKs; EMAIL stays REVIEW and never fails the run alone.

## 4. F-findings and my rulings

- **F1 (low) — `scripts/_privacy.py:166`:** a DOMAIN_ACCOUNT waiver on the module's own documentation comment (the illustrative DOMAIN-account-shaped example). A false positive on prose; no real detection hidden; the waiver is visible (WAIVED-INLINE). Alternative to a marker: reword the comment. **Ruling: acceptable as delivered, recorded because the invariant names the line class.**
- **F2 (low) — `docs/superpowers/plans/2026-12-17-data-hygiene-privacy.md:86`:** a CREDENTIAL waiver on the prose line enumerating the detection patterns (key=value credential forms) — the checker's own kv pattern firing on the plan's description of itself. No credential present; visible waiver. **Ruling: same as F1.**
- **F3 (medium-low) — the same plan document, lines 23-25:** LOCAL_USER_PATH waivers on the three evidence-citation table rows that quote **real** machine paths (the owner's username) from the tracked baseline. This is the one place a real identifier detection rides a marker on a non-fixture line. Mitigations, all verified: the quoted identifiers remain BLOCK in the tracked files themselves (the waiver does not extend there — the audit still reports 22 BLOCK); the packet's NOT YOURS line forbids redacting the flagged plan/baseline files; the plan's evidentiary value needs the citations; the dispatcher pre-flagged these marks in the adjudication report (nothing hidden). **Ruling: not a release blocker; when the owner's cleanup decision (plan section 6.3, PENDING) executes, revisit the plan's citations in the same pass — redact to a portable form or keep the waivers with the owner's word.**

## 5. Special attention

- **(a) The 76-marker extension: SOUND.** The 18 REVIEW-class waivers are forced by the baseline contract (unmarked fixture session ids/emails would push the post-commit REVIEW above 44), all sit on synthetic fixture lines in test modules, and every waiver is category-scoped and visible. The plan-document marks are where the overreach question bites: F1/F2 are false positives on prose/comment (transparent waivers); F3 is the real-identifier citation — recorded above, not overreach in effect, because the underlying detections stay BLOCK where they matter. No detection pattern was weakened anywhere: the tracked baseline still reports 22 BLOCK + 44 REVIEW with 0 skipped.
- **(b) The `--plan` gate-after-validation design: SOUND.** The existence check must see the typed value — gate-first broke legitimate identifier-carrying paths (the adjudication proved it RED, then fixed the placement), and the gate still runs BEFORE any write (test-locked: a secret-shaped FILENAME passes the path check and meets the writer gate — rc 2, non-echoing; a session-id-shaped DIRECTORY records the redacted alias in the Assignment row). The pre-existing path-validation envelope echoing the raw value for any invalid input is operator-local stdout, nothing persisted — noted, not changed is the right call (minimal sufficiency); it belongs to the same transient-stdout class as the apply-result payload (`update_meta_project.py:1119`), both documented, neither persisted.
- **(c) The provenance form as a schema change: SOUND.** The consumer audit ran BEFORE the change and found no functional dependency on the raw value (read_lock consumers read other fields; `_update_merge` reads only `commit_sha`; restore is journal-based; inspector/verify_identity/handoff/hooks never read the lock; no template/skill/doc reference). Idempotent by construction and test-locked (carry-forward passes through). **Residual, accepted: a `file://` URL stays verbatim by the locked contract** (`test_url_like_values_stay_verbatim` pins it) — a `file://` URL with a Windows drive path would survive; the auditor's actual claim (bare local-path mode) is fully transformed. Proposed as a weak_spots note (open item 5).
- **(d) What this Windows machine cannot verify — the seven skips, named in section 1.** The Linux 6x50 stress and the four real dir_fd probes carry the Assignment-12 defect-10 verdict to CI and the owner's Linux machine; the two symlink-privilege skips mean the symlink escape class rides POSIX/CI here (the junction variant covers it on this host). **No POSIX verdict is claimed from this run** — exactly as in Assignment 12 §11. The pyflakes version delta (4.1.0 local vs 4.0.3 CI pin) is stated for the same reason.

## 6. weak_spots proposals (the dispatcher writes the slice from the verdict)

**CLOSED:**
1. The writer-side secret surface — record_obs / record_step / triage / manage_reports-verify / the update report all gate through `sanitize_or_refuse` before any write; refusals non-echoing with the rc contracts.
2. The framework-lock local-path provenance — `<LOCAL_SOURCE>#<digest>`, idempotent, consumer-audited before the change.
3. The checker-as-leak-vector risk — digest8-only output verified on all three surfaces (checker, refusal, verify).

**OPEN:**
4. F1-F3 — waiver markers on three non-fixture lines; revisit the plan citations with the owner's section-6.3 cleanup decision.
5. The `file://` provenance residual — verbatim by the locked contract; it can embed a local path.
6. The transient-stdout residuals — the validation-envelope echo and the apply-result payload (`update_meta_project.py:1119`); operator-local, not persisted.
7. The cross-platform skip set rides CI — the Linux stress, the dir_fd probes, the symlink variants.
8. Carried from Assignment 12 §12 where not yet written: the stale-plan-file window (that assignment's F1), the per-installation handoff queue, lock-file accumulation, the blocking-wait OSError scope, the subprocess write-guard gap.

## 7. Refused / not done, and why

- **Nothing was refused except my own early suspicion** of a concurrent tree write during the battery — refused as a finding after the facts (mtime 10:12, the line already in the baseline, numstat identical across the run).
- Per the packet: **no code or slice edits** beyond this acceptance file; **no commit, no push, no tag**; the write probes ran on a robocopy scratch and disposable temp repos, the live slices untouched; the audit-tree and classify runs are read-only by the checker's own contract.
- Tree state at the end of the acceptance: the same 36 changed files + 6 untracked wave files as at the start, plus my ledger rows (Step 414 and the follow-up row) and this file.
