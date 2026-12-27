#!/usr/bin/env python3
"""Canonical domain test suite for triage_incident (scripts/triage_incident.py).

Consolidated in Wave T (Lane T2) from tests/test_kwave_t.py.
Zero-dependency: Python 3.10+ stdlib only.
"""


from __future__ import annotations

import ast
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "templates" / "release_manifest.json"
SCRIPT_PATH = REPO_ROOT / "scripts" / "triage_incident.py"
SKILL_PATH = REPO_ROOT / "skills" / "triage-incident" / "SKILL.md"
MIRROR_SKILL_PATH = REPO_ROOT / ".agents" / "skills" / "triage-incident" / "SKILL.md"

ACTOR = "acme/app::antigravity::ag-main::agent-dev-lead"
TARGET_ROLE = "agent-devops-infra"


def _run_triage(args, cwd=None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT_PATH), *args],
        cwd=str(cwd or REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _names_imported_from_common(source: str) -> set:
    """The names a script imports from the shared helpers module."""
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and node.module in ("_common", "scripts._common"):
            names.update(alias.name for alias in node.names)
    return names


class TempWorkspaceTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="triage_incident_")
        self.root = Path(self.temp_dir).resolve()
        self.tasks_path = self.root / "tasks.md"

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _seed_tasks(self, content: str) -> Path:
        self.tasks_path.write_text(content, encoding="utf-8")
        return self.tasks_path


class TestTriageProbeAndCircuitBreaker(TempWorkspaceTestCase):
    """probe creates - [?] PROBE and trips diagnostic Circuit Breaker on rev >= 2 without evidence."""

    def test_first_probe_creates_probe_record_and_preserves_foreign_entries(self):
        foreign = (
            "# Current and Active Project Tasks\n\n"
            "## Execution Plan and Checklist\n"
            "- [x] [acme/app::antigravity::ag-main::agent-other @ 2026-11-24 09:00] Keep me verbatim\n"
            "- [ ] [acme/app::antigravity::ag-main::agent-other @ 2026-11-24 09:10] Foreign pending task\n\n"
            "---\n\n"
            "## Delegated Subtasks and Blockers\n"
            "- `[agent-other -> agent-qa @ 2026-11-24 09:15]`: Existing blocker.\n"
        )
        self._seed_tasks(foreign)

        res = _run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-101",
            "--symptom", "Output zip contains template defaults instead of build config",
            "--hypothesis", "Cached stub overwritten before build",
            "--discriminator", "Compare artifact sha256 against template file",
        ])
        self.assertEqual(res.returncode, 0, f"probe failed: {res.stderr}\n{res.stdout}")
        text = self.tasks_path.read_text(encoding="utf-8")
        self.assertIn(f"- [?] PROBE [{ACTOR} @ ", text)
        self.assertIn("INC-101", text)
        self.assertIn("revisions: 1", text)
        self.assertIn("Cached stub overwritten before build", text)
        self.assertIn("- [x] [acme/app::antigravity::ag-main::agent-other @ 2026-11-24 09:00] Keep me verbatim", text)
        self.assertIn("- `[agent-other -> agent-qa @ 2026-11-24 09:15]`: Existing blocker.", text)

    def test_second_probe_without_new_evidence_triggers_circuit_breaker(self):
        res1 = _run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-102",
            "--symptom", "Silent failure on packaging",
            "--hypothesis", "H1: wrong flag passed",
            "--discriminator", "Inspect CLI argv",
        ])
        self.assertEqual(res1.returncode, 0, res1.stderr)
        before_second = self.tasks_path.read_text(encoding="utf-8")

        res2 = _run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-102",
            "--symptom", "Silent failure on packaging",
            "--hypothesis", "H2: stale env var in container",
            "--discriminator", "Echo container env",
        ])
        self.assertEqual(res2.returncode, 1, "2nd revision without evidence must fail closed")
        self.assertIn("[TRIAGE_CIRCUIT_BREAKER]", res2.stderr)
        self.assertIn("expected:", res2.stderr.splitlines()[0])
        self.assertIn("actual:", res2.stderr.splitlines()[0])
        self.assertIn("next:", res2.stderr.splitlines()[0])
        # Fail-closed zero-write on refusal: H2 must not overwrite tasks.md
        self.assertEqual(self.tasks_path.read_text(encoding="utf-8"), before_second)

    def test_probe_succeeds_after_record_evidence_breaks_unverified_streak(self):
        self.assertEqual(_run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-103",
            "--symptom", "Installer lacks config",
            "--hypothesis", "H1: wrong input dir",
            "--discriminator", "Check file sha256",
        ]).returncode, 0)

        ev = _run_triage([
            "record-evidence",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-103",
            "--command", "python check_hash.py",
            "--observed", "Input dir correct, output IDENTICAL_BYTES to template",
        ])
        self.assertEqual(ev.returncode, 0, ev.stderr)

        # Now revising to H2 is permitted because new evidence was recorded after H1
        res2 = _run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-103",
            "--symptom", "Installer lacks config",
            "--hypothesis", "H2: packager CLI rejected manifest and fell back to template",
            "--discriminator", "Run packager with unmasked stderr",
        ])
        self.assertEqual(res2.returncode, 0, f"probe after new evidence must succeed: {res2.stderr}")
        text = self.tasks_path.read_text(encoding="utf-8")
        self.assertIn("revisions: 2", text)
        self.assertIn("H2: packager CLI rejected manifest", text)

        # A 3rd revision without new evidence after H2 MUST trip Circuit Breaker again
        res3 = _run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-103",
            "--symptom", "Installer lacks config",
            "--hypothesis", "H3: speculative guess without running stderr probe",
            "--discriminator", "Guess again",
        ])
        self.assertEqual(res3.returncode, 1)
        self.assertIn("[TRIAGE_CIRCUIT_BREAKER]", res3.stderr)


class TestRecordEvidenceAndPromoteGate(TempWorkspaceTestCase):
    """record-evidence computes artifact metadata; promote fails closed without evidence."""

    def test_promote_refuses_without_evidence_fail_closed(self):
        self.assertEqual(_run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "DIAG-1",
            "--symptom", "Setup binary uses defaults",
            "--hypothesis", "Packager silently fell back",
            "--discriminator", "Capture stderr",
        ]).returncode, 0)
        before_promote = self.tasks_path.read_text(encoding="utf-8")

        res = _run_triage([
            "promote",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "DIAG-1",
            "--root-cause", "Guessing root cause",
            "--fix-scope", "builder.py",
            "--target-role", TARGET_ROLE,
        ])
        self.assertEqual(res.returncode, 1, "promote without evidence must fail closed")
        self.assertIn("[EVIDENCE_REQUIRED]", res.stderr)
        # Must keep - [?] PROBE unchanged
        self.assertEqual(self.tasks_path.read_text(encoding="utf-8"), before_promote)

    def test_record_evidence_with_artifact_and_promote_succeeds(self):
        artifact = self.root / "dist_installer.bin"
        payload = b"REAL-PAYLOAD-12345"
        artifact.write_bytes(payload)
        expected_sha = hashlib.sha256(payload).hexdigest()

        self.assertEqual(_run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-200",
            "--symptom", "Stale installer emitted",
            "--hypothesis", "Absolute path rejected by packager",
            "--discriminator", "Run packager CLI directly in container",
        ]).returncode, 0)

        ev = _run_triage([
            "record-evidence",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-200",
            "--command", "container-exec packager --manifest m.json",
            "--observed", "exit=2 stderr='ERROR: absolute path forbidden in manifest'",
            "--artifact", str(artifact),
        ])
        self.assertEqual(ev.returncode, 0, ev.stderr)
        tasks_after_ev = self.tasks_path.read_text(encoding="utf-8")
        self.assertIn("evidence [", tasks_after_ev)
        self.assertIn(f"sha256={expected_sha}", tasks_after_ev)
        self.assertIn(f"size_bytes={len(payload)}", tasks_after_ev)
        self.assertIn("mtime_utc=", tasks_after_ev)

        prom = _run_triage([
            "promote",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-200",
            "--root-cause", "builder emits absolute paths rejected by container packager; catch-all swallowed stderr",
            "--fix-scope", "scripts/build_pkg.py",
            "--target-role", TARGET_ROLE,
        ])
        self.assertEqual(prom.returncode, 0, prom.stderr)
        tasks_after_prom = self.tasks_path.read_text(encoding="utf-8")
        self.assertNotIn("- [?] PROBE", tasks_after_prom)
        self.assertIn(f"- [ ] FIX [{ACTOR} @ ", tasks_after_prom)
        self.assertIn("INC-200", tasks_after_prom)
        self.assertIn(f"target_role: {TARGET_ROLE}", tasks_after_prom)
        # Verify Handoff Packet printed to stdout
        self.assertIn(f"### Task Handoff Package: [{ACTOR} -> {TARGET_ROLE}]", prom.stdout)
        self.assertIn("- Original goal:", prom.stdout)
        self.assertIn("- Completed work:", prom.stdout)
        self.assertIn("- Handoff boundary:", prom.stdout)
        self.assertIn(f"- Recommended prompt for {TARGET_ROLE}:", prom.stdout)

        # Second promote on already-promoted entry must fail cleanly (no duplicate fix state)
        prom2 = _run_triage([
            "promote",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-200",
            "--root-cause", "duplicate",
            "--fix-scope", "scripts/build_pkg.py",
            "--target-role", TARGET_ROLE,
        ])
        self.assertEqual(prom2.returncode, 1)

    def test_promote_rejects_unverified_trailing_hypothesis_and_passes_after_evidence(self):
        # probe(H1) -> record-evidence (E1) -> probe(H2) -> promote MUST fail (H2 unverified)
        self.assertEqual(_run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-201",
            "--symptom", "Setup falls back to defaults",
            "--hypothesis", "H1: wrong input directory",
            "--discriminator", "Check input directory contents",
        ]).returncode, 0)

        self.assertEqual(_run_triage([
            "record-evidence",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-201",
            "--command", "ls -la build_in",
            "--observed", "exit=0 build_in has valid manifest.json",
        ]).returncode, 0)

        self.assertEqual(_run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-201",
            "--symptom", "Setup falls back to defaults",
            "--hypothesis", "H2: packager rejected manifest silently",
            "--discriminator", "Run packager CLI without stderr redirect",
        ]).returncode, 0)

        before_promote = self.tasks_path.read_text(encoding="utf-8")
        prom_fail = _run_triage([
            "promote",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-201",
            "--root-cause", "packager rejected manifest",
            "--fix-scope", "scripts/pkg.py",
            "--target-role", TARGET_ROLE,
        ])
        self.assertEqual(
            prom_fail.returncode,
            1,
            f"promote with trailing unverified H2 must fail closed! stdout={prom_fail.stdout!r}",
        )
        self.assertIn("[EVIDENCE_REQUIRED]", prom_fail.stderr)
        self.assertEqual(self.tasks_path.read_text(encoding="utf-8"), before_promote)

        # After recording evidence for H2, promote MUST succeed and pass strict check-tasks
        self.assertEqual(_run_triage([
            "record-evidence",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-201",
            "--command", "packager --check manifest.json",
            "--observed", "exit=2 error='schema field rejected'",
        ]).returncode, 0)

        prom_ok = _run_triage([
            "promote",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-201",
            "--root-cause", "schema field rejected by packager",
            "--fix-scope", "scripts/pkg.py",
            "--target-role", TARGET_ROLE,
        ])
        self.assertEqual(prom_ok.returncode, 0, prom_ok.stderr)

        chk = _run_triage([
            "check-tasks",
            "--tasks", str(self.tasks_path),
            "--json",
            "--strict",
        ])
        self.assertEqual(chk.returncode, 0, chk.stderr)
        data = json.loads(chk.stdout)
        self.assertEqual(data["summary"]["unverified_count"], 0)
        self.assertEqual(data["summary"]["verified_count"], 1)
        self.assertEqual([item["id"] for item in data["verified_facts"]], ["INC-201"])


class TestCloseProbe(TempWorkspaceTestCase):
    """close-probe closes a verified PROBE row in place by the tool alone, on
    an evidence anchor the row already holds (ledger engine polish II)."""

    STAMP = r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}"

    def _probe(self, entry_id, hypothesis="H1: the first guess"):
        return _run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", entry_id,
            "--symptom", "The hook sees no session id",
            "--hypothesis", hypothesis,
            "--discriminator", "Capture one payload",
        ])

    def _evidence(self, entry_id, artifact=None):
        args = [
            "record-evidence",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", entry_id,
            "--command", "python capture_hook.py --summary",
            "--observed", "exit=0 the payload carries the session id",
        ]
        if artifact is not None:
            args += ["--artifact", str(artifact)]
        return _run_triage(args)

    def _close(self, entry_id, *extra, conclusion="Confirmed capability, not a defect: the payload carries the id",
               evidence_ref="observations.md rows of the run and the capture note"):
        return _run_triage([
            "close-probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", entry_id,
            "--conclusion", conclusion,
            "--evidence-ref", evidence_ref,
            *extra,
        ])

    def _artifact(self, name="capture.log", payload=b"capture-bytes-v1"):
        path = self.root / name
        path.write_bytes(payload)
        return path, hashlib.sha256(payload).hexdigest()

    def _seeded_probe(self, header, *extra_subs):
        """A PROBE or FIX row written by hand, with evidence anchored on a digest."""
        _, digest = self._artifact()
        self._seed_tasks(
            "# Tasks\n"
            + header
            + "  - revisions: 1\n"
            "  - hypothesis [1]: H1\n"
            "  - discriminator [1]: run the check\n"
            f"  - evidence [{ACTOR} @ 2026-12-13 19:05]: cmd=`c` | observed=`exit=0 ok` | "
            f"artifact=x (size_bytes=1, sha256={digest}, mtime_utc=2026-12-13T12:05:00Z)\n"
            + "".join(f"{sub}\n" for sub in extra_subs)
        )
        return digest

    def test_a_verified_probe_is_closed_in_place_with_its_conclusion_and_evidence(self):
        foreign = "- [x] [acme/app::antigravity::ag-main::agent-other @ 2026-11-24 09:00] Keep me verbatim\n"
        self._seed_tasks("# Current and Active Project Tasks\n\n## Execution Plan and Checklist\n" + foreign)
        artifact, digest = self._artifact()
        self.assertEqual(self._probe("INC-300").returncode, 0)
        self.assertEqual(self._evidence("INC-300", artifact).returncode, 0)
        before = self.tasks_path.read_text(encoding="utf-8")
        header_before = next(line for line in before.splitlines() if line.startswith("- [?] PROBE"))

        res = self._close("INC-300", "--artifact", str(artifact))

        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("[OK] Closed probe INC-300", res.stdout)
        after_lines = self.tasks_path.read_text(encoding="utf-8").splitlines()
        closed = [line for line in after_lines if line.startswith("- [x] PROBE")]
        self.assertEqual(len(closed), 1, "the probe row carries the closed mark")
        header_after = closed[0]
        # the same row at the same place: only the mark changed in the header
        self.assertEqual(header_after, header_before.replace("- [?]", "- [x]", 1))
        self.assertEqual(after_lines.index(header_after), before.splitlines().index(header_before))
        # everything the row held is still there, in order, and the closure is its last line
        idx = after_lines.index(header_after)
        block = after_lines[idx + 1:]
        self.assertEqual(len(block), 5, block)
        self.assertEqual(block[0], "  - revisions: 1")
        self.assertTrue(block[1].startswith("  - hypothesis [1]: H1: the first guess"), block[1])
        self.assertTrue(block[2].startswith("  - discriminator [1]: Capture one payload"), block[2])
        self.assertTrue(block[3].startswith(f"  - evidence [{ACTOR} @ "), block[3])
        self.assertRegex(
            block[4],
            rf"^  - closure \[{re.escape(ACTOR)} @ {self.STAMP}\]: "
            r"conclusion=`Confirmed capability, not a defect: the payload carries the id` \| "
            r"evidence_ref=`observations.md rows of the run and the capture note` \| "
            rf"artifact=capture\.log \(path=<LOCAL_ARTIFACT>\) \| sha256={digest}$",
        )
        # the rest of the file is untouched, and the ledger lock SURVIVES the
        # run (Lane A, defect 02: a writer never removes the lock file)
        self.assertEqual(after_lines[:idx], before.splitlines()[:idx])
        self.assertIn(foreign.strip(), after_lines)
        self.assertTrue((self.root / "tasks.md.lock").exists())

    def test_a_probe_closes_by_digest_when_the_artifact_is_gone(self):
        artifact, digest = self._artifact()
        self.assertEqual(self._probe("INC-301").returncode, 0)
        self.assertEqual(self._evidence("INC-301", artifact).returncode, 0)
        artifact.unlink()

        res = self._close("INC-301", "--sha256", digest)

        self.assertEqual(res.returncode, 0, res.stderr)
        text = self.tasks_path.read_text(encoding="utf-8")
        self.assertIn("- [x] PROBE [", text)
        self.assertRegex(text, rf"  - closure \[{re.escape(ACTOR)} @ {self.STAMP}\]: .* \| sha256={digest}\n$")
        self.assertNotIn("artifact=", text.split("- closure", 1)[1])

    def test_a_probe_without_evidence_is_not_closed_and_nothing_is_written(self):
        self.assertEqual(self._probe("INC-302").returncode, 0)
        before = self.tasks_path.read_text(encoding="utf-8")

        res = self._close("INC-302", "--sha256", "a" * 64)

        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("[EVIDENCE_REQUIRED]", res.stderr)
        self.assertIn("INC-302", res.stderr.splitlines()[0])
        self.assertEqual(self.tasks_path.read_text(encoding="utf-8"), before)

    def test_a_hypothesis_after_the_last_evidence_blocks_the_close_until_it_is_verified(self):
        artifact, digest = self._artifact()
        self.assertEqual(self._probe("INC-303").returncode, 0)
        self.assertEqual(self._evidence("INC-303", artifact).returncode, 0)
        self.assertEqual(self._probe("INC-303", hypothesis="H2: the revised guess").returncode, 0)
        before = self.tasks_path.read_text(encoding="utf-8")

        res = self._close("INC-303", "--sha256", digest)

        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("[EVIDENCE_REQUIRED]", res.stderr)
        self.assertIn("trailing unverified hypothesis", res.stderr.splitlines()[0])
        self.assertEqual(self.tasks_path.read_text(encoding="utf-8"), before)

        # the revised hypothesis verified: the same digest closes the row
        self.assertEqual(self._evidence("INC-303").returncode, 0)
        self.assertEqual(self._close("INC-303", "--sha256", digest).returncode, 0)
        self.assertIn("- [x] PROBE [", self.tasks_path.read_text(encoding="utf-8"))

    def test_a_digest_the_evidence_does_not_hold_is_refused(self):
        artifact, digest = self._artifact()
        self.assertEqual(self._probe("INC-304").returncode, 0)
        self.assertEqual(self._evidence("INC-304", artifact).returncode, 0)
        before = self.tasks_path.read_text(encoding="utf-8")

        for wrong in (hashlib.sha256(b"other bytes").hexdigest(), digest[:60] + "0" * 4):
            with self.subTest(digest=wrong):
                res = self._close("INC-304", "--sha256", wrong)
                self.assertEqual(res.returncode, 1, res.stdout)
                self.assertIn("[EVIDENCE_MISMATCH]", res.stderr)
                self.assertEqual(self.tasks_path.read_text(encoding="utf-8"), before)

    def test_an_artifact_that_changed_since_the_evidence_was_recorded_is_refused(self):
        artifact, _ = self._artifact()
        self.assertEqual(self._probe("INC-305").returncode, 0)
        self.assertEqual(self._evidence("INC-305", artifact).returncode, 0)
        artifact.write_bytes(b"capture-bytes-v2")
        before = self.tasks_path.read_text(encoding="utf-8")

        res = self._close("INC-305", "--artifact", str(artifact))

        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("[EVIDENCE_MISMATCH]", res.stderr)
        self.assertEqual(self.tasks_path.read_text(encoding="utf-8"), before)

    def test_evidence_without_an_artifact_digest_cannot_anchor_a_close(self):
        self.assertEqual(self._probe("INC-306").returncode, 0)
        self.assertEqual(self._evidence("INC-306").returncode, 0)
        before = self.tasks_path.read_text(encoding="utf-8")

        res = self._close("INC-306", "--sha256", "b" * 64)

        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("[EVIDENCE_MISMATCH]", res.stderr)
        self.assertIn("no artifact digest", res.stderr.splitlines()[0])
        self.assertEqual(self.tasks_path.read_text(encoding="utf-8"), before)

    def test_the_close_needs_exactly_one_well_formed_anchor(self):
        artifact, digest = self._artifact()
        self.assertEqual(self._probe("INC-307").returncode, 0)
        self.assertEqual(self._evidence("INC-307", artifact).returncode, 0)
        before = self.tasks_path.read_text(encoding="utf-8")

        for extra in ([], ["--artifact", str(artifact), "--sha256", digest]):
            with self.subTest(extra=extra):
                res = self._close("INC-307", *extra)
                self.assertEqual(res.returncode, 1, res.stdout)
                self.assertIn("[INVALID_INPUT]", res.stderr)

        for bad in ("abc", digest[:63], digest + "0", digest.upper(), "g" * 64, "../" + digest[:60]):
            with self.subTest(sha256=bad):
                res = self._close("INC-307", "--sha256", bad)
                self.assertEqual(res.returncode, 1, res.stdout)
                self.assertIn("[INVALID_INPUT]", res.stderr)

        res = self._close("../bad id", "--sha256", digest)
        self.assertEqual(res.returncode, 1)
        self.assertIn("[INVALID_INPUT]", res.stderr)
        self.assertEqual(self.tasks_path.read_text(encoding="utf-8"), before)

    def test_a_placeholder_conclusion_or_evidence_reference_is_refused(self):
        artifact, digest = self._artifact()
        self.assertEqual(self._probe("INC-308").returncode, 0)
        self.assertEqual(self._evidence("INC-308", artifact).returncode, 0)
        before = self.tasks_path.read_text(encoding="utf-8")

        for bad in ("   ", "TBD", "n/a", "pending", "none", "N/A", "-", "..."):
            with self.subTest(value=bad):
                res = self._close("INC-308", "--sha256", digest, conclusion=bad)
                self.assertEqual(res.returncode, 1, res.stdout)
                self.assertIn("[INVALID_INPUT]", res.stderr)
                res = self._close("INC-308", "--sha256", digest, evidence_ref=bad)
                self.assertEqual(res.returncode, 1, res.stdout)
                self.assertIn("[INVALID_INPUT]", res.stderr)
        self.assertEqual(self.tasks_path.read_text(encoding="utf-8"), before)

    def test_a_second_close_a_hand_closed_row_and_a_promoted_fix_are_refused(self):
        artifact, digest = self._artifact()
        self.assertEqual(self._probe("INC-309").returncode, 0)
        self.assertEqual(self._evidence("INC-309", artifact).returncode, 0)
        self.assertEqual(self._close("INC-309", "--sha256", digest).returncode, 0)
        closed = self.tasks_path.read_text(encoding="utf-8")

        res = self._close("INC-309", "--sha256", digest)

        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("[INVALID_STATE]", res.stderr)
        self.assertIn("already closed", res.stderr.splitlines()[0])
        self.assertEqual(self.tasks_path.read_text(encoding="utf-8"), closed)

        # a row whose mark is already closed takes no closure, whatever wrote the mark
        digest = self._seeded_probe(f"- [x] PROBE [{ACTOR} @ 2026-12-13 19:00] INC-310: a symptom\n")
        before = self.tasks_path.read_text(encoding="utf-8")
        res = self._close("INC-310", "--sha256", digest)
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("[INVALID_STATE]", res.stderr)
        self.assertIn("already closed", res.stderr.splitlines()[0])
        self.assertEqual(self.tasks_path.read_text(encoding="utf-8"), before)

        # a promoted FIX is a task of another kind
        digest = self._seeded_probe(
            f"- [ ] FIX [{ACTOR} @ 2026-12-13 19:00] INC-311: the root cause\n",
            "  - root_cause: the root cause",
            "  - fix_scope: none",
            "  - target_role: agent-dev-lead",
        )
        before = self.tasks_path.read_text(encoding="utf-8")
        res = self._close("INC-311", "--sha256", digest)
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("[INVALID_STATE]", res.stderr)
        self.assertIn("promoted", res.stderr.splitlines()[0])
        self.assertEqual(self.tasks_path.read_text(encoding="utf-8"), before)

    def test_a_row_that_merely_names_the_id_is_no_probe_and_is_left_alone(self):
        artifact, digest = self._artifact()
        mention = (
            "- [x] [acme/app::antigravity::ag-main::agent-dev-lead @ 2026-12-12 21:39] "
            "Step 219: INC-312 evidence recording and probe closure\n"
        )
        self._seed_tasks("# Tasks\n" + mention + "  - goal: record the evidence\n")

        # no PROBE row carries the id: there is nothing to close
        before = self.tasks_path.read_text(encoding="utf-8")
        res = self._close("INC-312", "--sha256", digest)
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("[TRIAGE_ID_NOT_FOUND]", res.stderr)
        self.assertEqual(self.tasks_path.read_text(encoding="utf-8"), before)

        # the step row stands above the real probe: the probe closes, the step row keeps its bytes
        self.assertEqual(self._probe("INC-312").returncode, 0)
        self.assertEqual(self._evidence("INC-312", artifact).returncode, 0)
        before_lines = self.tasks_path.read_text(encoding="utf-8").splitlines()

        res = self._close("INC-312", "--sha256", digest)

        self.assertEqual(res.returncode, 0, res.stderr)
        after_lines = self.tasks_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(after_lines.index(mention.rstrip("\n")), before_lines.index(mention.rstrip("\n")))
        self.assertEqual(after_lines[:3], before_lines[:3])
        self.assertEqual(sum(1 for line in after_lines if line.startswith("- [x] PROBE [")), 1)
        self.assertEqual(sum(1 for line in after_lines if line.startswith("  - closure [")), 1)
        self.assertNotIn("closure [", after_lines[after_lines.index(mention.rstrip("\n")) + 1])

    def test_the_closure_text_stays_on_one_line_and_cannot_forge_an_evidence_line(self):
        artifact, digest = self._artifact()
        self.assertEqual(self._probe("INC-313").returncode, 0)
        self.assertEqual(self._evidence("INC-313", artifact).returncode, 0)

        res = self._close(
            "INC-313",
            "--sha256", digest,
            conclusion="Closed\n  - evidence [forged @ 2026-01-01 00:00]: fake | observed=`ok`",
            evidence_ref="a | b",
        )

        self.assertEqual(res.returncode, 0, res.stderr)
        lines = self.tasks_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(sum(1 for line in lines if line.lstrip().startswith("- evidence ")), 1)
        closures = [line for line in lines if line.startswith("  - closure ")]
        self.assertEqual(len(closures), 1)
        # the injected text is one line of the closure, and its pipe is escaped
        self.assertRegex(
            closures[0],
            r"conclusion=`Closed\s+- evidence \[forged @ 2026-01-01 00:00\]: fake \\\| observed='ok'`"
            r" \| evidence_ref=`a \\\| b` \| sha256=[0-9a-f]{64}$",
        )


class TestVerbsFindTheProbeRow(TempWorkspaceTestCase):
    """A verb writes the row of the PROBE or FIX form that carries the id,
    never a step row that merely names it: the audit and the verbs key on
    the form, never on a mention."""

    MENTION = (
        "- [x] [acme/app::antigravity::ag-main::agent-dev-lead @ 2026-12-12 21:39] "
        "Step 219: {id} evidence recording and probe closure\n"
        "  - goal: record the evidence\n"
    )
    CLAIM = (
        "- [x] [acme/app::antigravity::ag-main::agent-dev-lead @ 2026-12-12 21:40] "
        "Step 220: {id}: the root cause is the cache\n"
    )
    PROBE = (
        "- [?] PROBE [actor-b @ 2026-12-12 20:00] {id}: a symptom\n"
        "  - revisions: 1\n"
        "  - hypothesis [1]: H1\n"
        "  - discriminator [1]: run the check\n"
    )

    def _ledger(self, entry_id, *above):
        rows = "".join(row.format(id=entry_id) for row in above)
        return self._seed_tasks("# Tasks\n" + rows + self.PROBE.format(id=entry_id))

    def _evidence(self, entry_id):
        return _run_triage([
            "record-evidence",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", entry_id,
            "--command", "python check.py",
            "--observed", "exit=0 the observed value",
        ])

    def test_evidence_lands_under_the_probe_whatever_row_above_names_the_id(self):
        for label, above in (
            ("a step row", (self.MENTION,)),
            ("a claim row", (self.CLAIM,)),
            ("both", (self.MENTION, self.CLAIM)),
        ):
            with self.subTest(above=label):
                self._ledger("INC-401", *above)
                before_lines = self.tasks_path.read_text(encoding="utf-8").splitlines()
                probe_idx = next(i for i, line in enumerate(before_lines) if line.startswith("- [?] PROBE"))

                res = self._evidence("INC-401")

                self.assertEqual(res.returncode, 0, res.stderr)
                after_lines = self.tasks_path.read_text(encoding="utf-8").splitlines()
                self.assertEqual(after_lines[:probe_idx], before_lines[:probe_idx], "the rows above keep their bytes")
                self.assertEqual(len(after_lines), len(before_lines) + 1)
                self.assertEqual(
                    after_lines[-5:],
                    before_lines[probe_idx:] + after_lines[-1:],
                    "the evidence line follows the probe block it belongs to",
                )
                self.assertTrue(after_lines[-1].startswith(f"  - evidence [{ACTOR} @ "), after_lines[-1])

    def test_a_revision_reaches_the_probe_row(self):
        self._ledger("INC-402", self.MENTION)
        # a revision needs evidence after the last hypothesis, or the Circuit Breaker trips
        self.assertEqual(self._evidence("INC-402").returncode, 0)
        before_lines = self.tasks_path.read_text(encoding="utf-8").splitlines()
        probe_idx = next(i for i, line in enumerate(before_lines) if line.startswith("- [?] PROBE"))

        res = _run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-402",
            "--symptom", "a symptom",
            "--hypothesis", "H2",
            "--discriminator", "run again",
        ])

        self.assertEqual(res.returncode, 0, res.stderr)
        after_lines = self.tasks_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(after_lines[:probe_idx], before_lines[:probe_idx])
        self.assertEqual(len(after_lines), len(before_lines) + 2)
        # the probe keeps its header place, its first hypothesis and its evidence
        self.assertTrue(after_lines[probe_idx].startswith(f"- [?] PROBE [{ACTOR} @ "), after_lines[probe_idx])
        self.assertEqual(after_lines[-6], "  - revisions: 2")
        self.assertEqual(after_lines[-5:-2], before_lines[-3:])
        self.assertEqual(after_lines[-2:], ["  - hypothesis [2]: H2", "  - discriminator [2]: run again"])

    def test_promote_reads_the_probe_row(self):
        self._ledger("INC-403", self.MENTION)
        self.assertEqual(self._evidence("INC-403").returncode, 0)
        before_lines = self.tasks_path.read_text(encoding="utf-8").splitlines()
        probe_idx = next(i for i, line in enumerate(before_lines) if line.startswith("- [?] PROBE"))

        res = _run_triage([
            "promote",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-403",
            "--root-cause", "the verified cause",
            "--fix-scope", "scripts/pkg.py",
            "--target-role", TARGET_ROLE,
        ])

        self.assertEqual(res.returncode, 0, res.stderr)
        after_lines = self.tasks_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(after_lines[:probe_idx], before_lines[:probe_idx])
        self.assertTrue(after_lines[probe_idx].startswith(f"- [ ] FIX [{ACTOR} @ "), after_lines[probe_idx])
        self.assertIn("INC-403: the verified cause", after_lines[probe_idx])

    def test_a_probe_written_as_leading_text_is_still_a_target(self):
        self._seed_tasks("# Tasks\n- [?] PROBE: DIAG-404 investigate the leak\n  - hypothesis: path issue\n")

        res = self._evidence("DIAG-404")

        self.assertEqual(res.returncode, 0, res.stderr)
        lines = self.tasks_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[1], "- [?] PROBE: DIAG-404 investigate the leak")
        self.assertTrue(lines[-1].startswith(f"  - evidence [{ACTOR} @ "), lines[-1])


class TestCheckTasksClassifier(TempWorkspaceTestCase):
    """check-tasks classifies verified_facts, unverified_hypotheses, and thrashing_ids."""

    def test_check_tasks_detects_unverified_final_and_thrashing(self):
        sample = (
            "# Current and Active Project Tasks\n\n"
            "## Execution Plan and Checklist\n"
            "- [x] [actor-a @ 2026-11-24 08:00] Regular non-diagnostic refactor step\n"
            "- [x] [actor-a @ 2026-11-24 08:10] INC-10: финал — проблема точно в кэше\n"
            "- [?] PROBE [actor-b @ 2026-11-24 08:20] DIAG-2: root cause in parser\n"
            "  - hypothesis [1]: H1\n"
            "  - revisions: 2\n"
            "  - hypothesis [2]: H2\n"
            "- [ ] FIX [actor-c @ 2026-11-24 08:30] INC-11: verified missing quote\n"
            "  - evidence [actor-c @ 2026-11-24 08:29]: cmd=`cli --check` | observed=`SyntaxError line 4`\n"
            "- [ ] [actor-d @ 2026-11-24 08:40] proven broken env var PATH\n"
        )
        self._seed_tasks(sample)

        res = _run_triage([
            "check-tasks",
            "--tasks", str(self.tasks_path),
            "--json",
        ])
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)

        verified_ids = {item["id"] for item in data["verified_facts"]}
        unverified_ids = {item["id"] for item in data["unverified_hypotheses"]}
        thrashing_ids = set(data["thrashing_ids"])

        self.assertEqual(verified_ids, {"INC-11"})
        self.assertIn("INC-10", unverified_ids)
        self.assertIn("DIAG-2", unverified_ids)
        # The free-form "proven broken env var PATH" line has no explicit ID -> still caught
        self.assertGreaterEqual(len(data["unverified_hypotheses"]), 3)
        self.assertIn("DIAG-2", thrashing_ids)

        # --strict must fail closed (rc=1) when unverified or thrashing entries exist
        strict_res = _run_triage([
            "check-tasks",
            "--tasks", str(self.tasks_path),
            "--json",
            "--strict",
        ])
        self.assertEqual(strict_res.returncode, 1)
        self.assertIn("[UNVERIFIED_HYPOTHESES]", strict_res.stderr)

    def test_check_tasks_empty_or_nonstandard_tasks_file_is_clean(self):
        self._seed_tasks("")
        res = _run_triage([
            "check-tasks",
            "--tasks", str(self.tasks_path),
            "--json",
            "--strict",
        ])
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["verified_facts"], [])
        self.assertEqual(data["unverified_hypotheses"], [])
        self.assertEqual(data["thrashing_ids"], [])

    def test_check_tasks_ignores_fenced_examples_and_backticked_docs(self):
        sample = (
            "# Tasks\n\n"
            "## Rules\n"
            "6. Use `- [?] PROBE` then `evidence:` then `- [ ] FIX`.\n"
            "```markdown\n"
            "- [?] PROBE [actor @ 2026-11-24 00:00] DIAG-EXAMPLE: root cause sample\n"
            "```\n"
            "- [x] [actor @ 2026-11-24 09:00] Implemented `probe` and `check-tasks` CLI documentation\n"
        )
        self._seed_tasks(sample)
        res = _run_triage([
            "check-tasks",
            "--tasks", str(self.tasks_path),
            "--json",
            "--strict",
        ])
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["unverified_hypotheses"], [])
        self.assertEqual(data["thrashing_ids"], [])


class TestAuditByFormNotByMention(TempWorkspaceTestCase):
    """An open unverified item is a matter of form (ledger engine polish II):
    a PROBE or FIX row still marked with a question mark or holding a
    hypothesis no evidence follows, a row marked with a question mark, a
    hypothesis line, or a claim in a title. A row that merely names a
    diagnostic id is never one."""

    OPEN_PROBE = (
        "- [?] PROBE [actor-b @ 2026-12-07 15:08] DIAG-2: the session id in the PreToolUse payload\n"
        "  - revisions: 2\n"
        "  - hypothesis [1]: H1\n"
        "  - discriminator [1]: the failure journal\n"
        "  - evidence [actor-b @ 2026-12-07 15:08]: cmd=`c1` | observed=`PARTIAL`\n"
        "  - hypothesis [2]: H2\n"
        "  - discriminator [2]: a workspace hook\n"
        "  - evidence [actor-b @ 2026-12-12 17:49]: cmd=`c2` | observed=`VERIFIED LIVE`\n"
    )
    CLOSED_PROBE = (
        OPEN_PROBE.replace("- [?] PROBE", "- [x] PROBE", 1)
        + "  - closure [actor-b @ 2026-12-13 20:15]: conclusion=`c` | evidence_ref=`r` | sha256="
        + "c" * 64
        + "\n"
    )
    MENTIONS = (
        "- [x] [actor-a @ 2026-12-12 20:49] Step 217: DIAG-2 scratch project, PreToolUse hook, owner instruction\n"
        "  - goal: g\n"
        "- [x] [actor-a @ 2026-12-12 21:29] Step 218: Routing after the DIAG-2 observation: record the evidence\n"
        "- [x] [actor-a @ 2026-12-12 21:39] Step 219: DIAG-2 evidence recording and probe closure\n"
    )
    NOISE = (
        "- [ ] [actor-d @ 2026-12-13 09:00] probe the flaky test in the runner\n"
        "- [ ] [actor-d @ 2026-12-13 09:05] DIAG-3: an ordinary open task that names an id\n"
        "- [ ] [actor-d @ 2026-12-13 09:10] hypothesis review before the release\n"
        "- [ ] [actor-d @ 2026-12-13 09:15] unverified assumption check\n"
    )
    OPEN_FIX = (
        "- [ ] FIX [actor-c @ 2026-11-24 08:30] INC-11: a verified defect waiting for its fix\n"
        "  - hypothesis [1]: H1\n"
        "  - evidence [actor-c @ 2026-11-24 08:29]: cmd=`cli --check` | observed=`SyntaxError line 4`\n"
    )

    def _check(self, content, *flags):
        self._seed_tasks("# Tasks\n" + content)
        return _run_triage(["check-tasks", "--tasks", str(self.tasks_path), "--json", *flags])

    def test_an_open_probe_with_evidence_is_the_one_open_item_and_mentions_are_none(self):
        res = self._check(self.MENTIONS + self.NOISE + self.OPEN_PROBE + self.OPEN_FIX)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual([item["id"] for item in data["unverified_hypotheses"]], ["DIAG-2"])
        item = data["unverified_hypotheses"][0]
        self.assertEqual(item["status"], "[?]")
        self.assertIn("verified", item, "an item says whether evidence is on record")
        self.assertTrue(
            item["verified"],
            "the evidence is on record; the open mark keeps the probe an open item",
        )
        self.assertEqual(sorted(item["id"] for item in data["verified_facts"]), ["INC-11"])
        self.assertEqual(data["thrashing_ids"], [])
        self.assertEqual(data["summary"]["unverified_count"], 1)

        strict = self._check(self.MENTIONS + self.NOISE + self.OPEN_PROBE + self.OPEN_FIX, "--strict")
        self.assertEqual(strict.returncode, 1)
        self.assertIn("unverified=1, thrashing=[]", strict.stderr.splitlines()[0])

    def test_once_the_probe_is_closed_by_the_tool_the_ledger_is_clean(self):
        res = self._check(self.MENTIONS + self.NOISE + self.CLOSED_PROBE + self.OPEN_FIX)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["unverified_hypotheses"], [])
        self.assertEqual(sorted(item["id"] for item in data["verified_facts"]), ["DIAG-2", "INC-11"])
        self.assertEqual(data["thrashing_ids"], [])

        strict = self._check(self.MENTIONS + self.NOISE + self.CLOSED_PROBE + self.OPEN_FIX, "--strict")
        self.assertEqual(strict.returncode, 0, strict.stderr)

    def test_a_probe_closed_by_hand_without_evidence_stays_an_open_item(self):
        res = self._check(
            "- [x] PROBE [actor-b @ 2026-12-07 15:08] DIAG-7: a guess\n"
            "  - revisions: 1\n"
            "  - hypothesis [1]: H1\n"
            "  - discriminator [1]: never run\n"
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual([item["id"] for item in data["unverified_hypotheses"]], ["DIAG-7"])
        item = data["unverified_hypotheses"][0]
        self.assertIn("verified", item, "an item says whether evidence is on record")
        self.assertFalse(item["verified"])
        self.assertEqual(data["verified_facts"], [])

    def test_a_hypothesis_line_under_a_plain_row_is_a_form_of_its_own(self):
        plain = "- [x] [actor-a @ 2026-12-13 09:00] A plain title that names nothing\n  - hypothesis: a guess that was never run\n"

        res = self._check(plain)

        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual([item["id"] for item in data["unverified_hypotheses"]], ["line-2"])
        self.assertEqual(data["verified_facts"], [])

        # ... and an evidence line after the hypothesis settles it
        res = self._check(plain + "  - evidence [actor-a @ 2026-12-13 09:05]: cmd=`c` | observed=`exit=0 ok`\n")
        data = json.loads(res.stdout)
        self.assertEqual(data["unverified_hypotheses"], [])
        self.assertEqual([item["id"] for item in data["verified_facts"]], ["line-2"])

    def test_a_row_marked_with_a_question_mark_is_a_form_with_or_without_an_id(self):
        res = self._check("- [?] [actor-a @ 2026-12-13 09:00] An open question with no diagnostic id\n")
        data = json.loads(res.stdout)
        self.assertEqual([item["id"] for item in data["unverified_hypotheses"]], ["line-2"])

        res = self._check("- [?] [actor-a @ 2026-12-13 09:00] DIAG-9: an open question written without the PROBE word\n")
        data = json.loads(res.stdout)
        self.assertEqual([item["id"] for item in data["unverified_hypotheses"]], ["DIAG-9"])

    def test_thrashing_never_feeds_on_mentions(self):
        res = self._check(self.MENTIONS, "--strict")
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["unverified_hypotheses"], [])
        self.assertEqual(data["thrashing_ids"], [])

    def test_one_function_names_the_open_items_for_every_surface(self):
        from scripts import triage_incident

        self.assertTrue(
            hasattr(triage_incident, "open_unverified_items"),
            "the hook reads the tool, never a loop of its own",
        )
        self.assertEqual(triage_incident.open_unverified_items("# Tasks\n" + self.MENTIONS + self.NOISE + self.OPEN_PROBE), ["DIAG-2"])
        self.assertEqual(triage_incident.open_unverified_items("# Tasks\n" + self.MENTIONS + self.CLOSED_PROBE), [])
        # a question-mark row without an id is named by its header
        self.assertEqual(
            triage_incident.open_unverified_items("# Tasks\n- [?] [actor-a @ 2026-12-13 09:00] An open question\n"),
            ["- [?] [actor-a @ 2026-12-13 09:00] An open question"],
        )
        # a code fence is no ledger row
        self.assertEqual(
            triage_incident.open_unverified_items("# Tasks\n```md\n- [?] PROBE: DIAG-1 an example\n```\n"),
            [],
        )


class TestClaimOnlyClosedSettlement(TempWorkspaceTestCase):
    """W3 C2 (2026-12-19): a CLOSED row whose only diagnostic trigger is a
    claim marker and which names no diagnostic id is settled narrative — the
    live journal's epistemic alert carried exactly two of these (routine
    completion rows whose summaries happen to contain the word "proven").
    The explicit-id exception keeps the INC-10 lock green: a named incident
    closed without evidence stays an open claim, exactly like the hand-closed
    PROBE of TestAuditByFormNotByMention."""

    CLAIM_ONLY_CLOSED = (
        "- [x] [actor-a @ 2026-12-17 16:23] Step 432: P9 verified: both reds fixed - mirror proven\n"
    )
    OPEN_CLAIM = "- [ ] [actor-a @ 2026-12-18 09:00] Step 470: the env is proven broken\n"
    CLOSED_HYPOTHESIS = (
        "- [x] [actor-a @ 2026-12-18 09:05] Step 471: closed with a live guess\n"
        "  - hypothesis [1]: H1\n"
    )
    CLOSED_NAMED_INCIDENT = (
        "- [x] [actor-a @ 2026-12-18 09:10] INC-77: финал — the cache was the problem\n"
    )

    def _check(self, content, *flags):
        self._seed_tasks("# Tasks\n" + content)
        return _run_triage(
            ["check-tasks", "--tasks", str(self.tasks_path), "--json", *flags]
        )

    def test_a_closed_claim_only_row_without_an_id_settles(self):
        res = self._check(self.CLAIM_ONLY_CLOSED)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["unverified_hypotheses"], [])
        self.assertEqual(data["summary"]["unverified_count"], 0)
        # settled means the settled bucket of classify_task_blocks
        self.assertEqual([i["id"] for i in data["verified_facts"]], ["line-2"])

    def test_an_open_claim_row_still_alerts(self):
        res = self._check(self.OPEN_CLAIM)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(len(data["unverified_hypotheses"]), 1)
        self.assertEqual(data["unverified_hypotheses"][0]["status"], "[ ]")

    def test_a_closed_row_with_hypotheses_and_no_evidence_still_alerts(self):
        res = self._check(self.CLOSED_HYPOTHESIS)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual([i["id"] for i in data["unverified_hypotheses"]], ["line-2"])

    def test_a_closed_row_naming_an_incident_stays_an_open_claim(self):
        res = self._check(self.CLOSED_NAMED_INCIDENT)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual([i["id"] for i in data["unverified_hypotheses"]], ["INC-77"])

    def test_open_unverified_items_agrees_for_the_settled_shape(self):
        from scripts import triage_incident

        text = "# Tasks\n" + self.CLAIM_ONLY_CLOSED + self.OPEN_CLAIM
        self.assertEqual(
            triage_incident.open_unverified_items(text),
            [self.OPEN_CLAIM.strip()[:80]],
        )

    def test_strict_is_clean_for_a_ledger_of_settled_narrative(self):
        res = self._check(self.CLAIM_ONLY_CLOSED, "--strict")
        self.assertEqual(res.returncode, 0, res.stderr)


class TestCheckTasksIncludeArchived(TempWorkspaceTestCase):
    """W3 (2026-12-19): --include-archived is opt-in, on-demand archive
    visibility — the archive is never read without the flag (privacy by
    default, the banner and the advisory keep reading the live journal only),
    and archived items never join the alert, the strict gate or the
    thrashing counts (demoted severity)."""

    ARCHIVED_LEDGER = (
        "# Archived Completed Tasks\n\n---\n\n"
        "- [?] PROBE [actor-b @ 2026-12-01 10:00] DIAG-90: an archived open probe\n"
        "  - hypothesis [1]: H1\n"
    )

    def _seed_archive(self, text=ARCHIVED_LEDGER):
        archive = self.root / "archive" / "tasks_archive.md"
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_text(text, encoding="utf-8")
        return archive

    def test_without_the_flag_the_archive_is_never_read(self):
        self._seed_tasks(
            "# Tasks\n- [x] [actor-a @ 2026-12-17 16:23] Step 432: mirror proven\n"
        )
        self._seed_archive()
        res = _run_triage(["check-tasks", "--tasks", str(self.tasks_path), "--json"])
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertNotIn("archived_items", data)

    def test_the_flag_lists_archived_items_without_alerting(self):
        self._seed_tasks(
            "# Tasks\n- [x] [actor-a @ 2026-12-17 16:23] Step 432: mirror proven\n"
        )
        self._seed_archive()
        res = _run_triage(
            ["check-tasks", "--tasks", str(self.tasks_path), "--json", "--include-archived"]
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["unverified_hypotheses"], [])
        self.assertEqual([i["id"] for i in data["archived_items"]], ["DIAG-90"])
        self.assertEqual(data["summary"]["archived_count"], 1)

    def test_strict_ignores_archived_items(self):
        self._seed_tasks("# Tasks\n## Rules\n- nothing live here\n")
        self._seed_archive()
        res = _run_triage(
            ["check-tasks", "--tasks", str(self.tasks_path), "--json", "--strict",
             "--include-archived"]
        )
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_an_absent_archive_is_tolerated(self):
        self._seed_tasks("# Tasks\n- nothing diagnostic\n")
        res = _run_triage(
            ["check-tasks", "--tasks", str(self.tasks_path), "--json", "--include-archived"]
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["archived_items"], [])


class TestOneClockForTheLedger(TempWorkspaceTestCase):
    """Both ledger tools stamp a row on one clock, local time (ledger engine
    polish II): the step and Assignment rows always did; the probe, evidence,
    fix and closure rows of the triage tool join them. Machine time stays UTC
    where the format says so."""

    LOCAL = datetime.datetime(2026, 12, 13, 20, 15)
    UTC = datetime.datetime(2026, 12, 13, 13, 15)

    def setUp(self):
        super().setUp()
        from unittest import mock

        from scripts import _common

        patcher = mock.patch.object(_common, "datetime")
        clock = patcher.start()
        self.addCleanup(patcher.stop)
        real = datetime.datetime
        clock.datetime.now.side_effect = lambda tz=None: self.UTC if tz is not None else self.LOCAL
        clock.datetime.fromtimestamp.side_effect = real.fromtimestamp
        clock.datetime.strptime.side_effect = real.strptime
        clock.datetime.timezone.utc = datetime.timezone.utc

    def _triage(self, *args):
        """A triage verb run in this process, on the frozen clock. ``@tasks``
        stands for ``--tasks <the ledger of this workspace>``."""
        from scripts import triage_incident

        argv = []
        for arg in args:
            argv.extend(["--tasks", str(self.tasks_path)] if arg == "@tasks" else [arg])
        code = triage_incident.main(argv)
        return code, self.tasks_path.read_text(encoding="utf-8")

    def test_a_probe_row_is_stamped_in_local_time(self):
        code, text = self._triage(
            "probe", "@tasks", "--actor", ACTOR, "--id", "INC-500",
            "--symptom", "s", "--hypothesis", "h", "--discriminator", "d",
        )

        self.assertEqual(code, 0)
        self.assertIn(f"- [?] PROBE [{ACTOR} @ 2026-12-13 20:15] INC-500: s", text)

    def test_evidence_fix_and_closure_rows_are_stamped_on_the_same_clock(self):
        artifact = self.root / "capture.log"
        artifact.write_bytes(b"capture")
        digest = hashlib.sha256(b"capture").hexdigest()
        self._triage(
            "probe", "@tasks", "--actor", ACTOR, "--id", "INC-501",
            "--symptom", "s", "--hypothesis", "h", "--discriminator", "d",
        )
        code, text = self._triage(
            "record-evidence", "@tasks", "--actor", ACTOR, "--id", "INC-501",
            "--command", "c", "--observed", "exit=0 ok", "--artifact", str(artifact),
        )
        self.assertEqual(code, 0)
        self.assertIn(f"  - evidence [{ACTOR} @ 2026-12-13 20:15]: cmd=`c` | observed=`exit=0 ok`", text)
        # the artifact clause is machine time and stays UTC
        expected_mtime = datetime.datetime.fromtimestamp(
            artifact.stat().st_mtime, tz=datetime.timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertIn(f"mtime_utc={expected_mtime})", text)

        code, text = self._triage(
            "close-probe", "@tasks", "--actor", ACTOR, "--id", "INC-501",
            "--conclusion", "c", "--evidence-ref", "r", "--sha256", digest,
        )
        self.assertEqual(code, 0)
        self.assertIn(f"  - closure [{ACTOR} @ 2026-12-13 20:15]: conclusion=`c`", text)

        self._triage(
            "probe", "@tasks", "--actor", ACTOR, "--id", "INC-502",
            "--symptom", "s", "--hypothesis", "h", "--discriminator", "d",
        )
        self._triage(
            "record-evidence", "@tasks", "--actor", ACTOR, "--id", "INC-502",
            "--command", "c", "--observed", "exit=0 ok",
        )
        code, text = self._triage(
            "promote", "@tasks", "--actor", ACTOR, "--id", "INC-502",
            "--root-cause", "the cause", "--fix-scope", "none", "--target-role", TARGET_ROLE,
        )
        self.assertEqual(code, 0)
        self.assertIn(f"- [ ] FIX [{ACTOR} @ 2026-12-13 20:15] INC-502: the cause", text)

    def test_both_tools_take_the_stamp_from_one_function_of_the_shared_helpers(self):
        from scripts import _common, record_step, triage_incident

        self.assertTrue(hasattr(_common, "_local_now_hm"), "the shared helpers hold the ledger stamp")
        self.assertIs(getattr(triage_incident, "_local_now_hm", None), _common._local_now_hm)
        self.assertIs(getattr(record_step, "_local_now_hm", None), _common._local_now_hm)
        self.assertEqual(_common._local_now_hm(), "2026-12-13 20:15")
        # the machine clock stays UTC where the format says so
        self.assertEqual(_common._utc_now_iso(), "2026-12-13T13:15:00Z")

    def test_record_step_keeps_its_local_stamp_through_the_shared_clock(self):
        from scripts import record_step

        self.assertEqual(record_step.resolve_stamp(None, "tasks.md"), "2026-12-13 20:15")
        self.assertEqual(record_step.resolve_stamp("2026-12-01 10:30", "tasks.md"), "2026-12-01 10:30")

    def test_no_ledger_tool_keeps_a_clock_of_its_own(self):
        record_path = REPO_ROOT / "scripts" / "record_step.py"

        for path in (SCRIPT_PATH, record_path):
            with self.subTest(script=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertIn("_local_now_hm", _names_imported_from_common(text))
                self.assertNotRegex(text, r"^def _local_now_hm\(", re.M)
                self.assertNotIn("datetime.datetime.now(", text)

        # the triage tool no longer derives its row stamp from the UTC helper
        self.assertNotIn("_utc_now_iso", _names_imported_from_common(SCRIPT_PATH.read_text(encoding="utf-8")))


class TestArtifactInspection(TempWorkspaceTestCase):
    """artifact inspects metadata and distinguishes IDENTICAL_BYTES vs DIFFERS."""

    def test_artifact_metadata_and_compare(self):
        a1 = self.root / "output.bin"
        a2_same = self.root / "template.bin"
        a3_diff = self.root / "real_build.bin"
        content = b"stub-template-bytes-v0"
        a1.write_bytes(content)
        a2_same.write_bytes(content)
        a3_diff.write_bytes(b"diff-content-bytes-v1")

        res_same = _run_triage([
            "artifact",
            "--path", str(a1),
            "--compare", str(a2_same),
            "--json",
        ])
        self.assertEqual(res_same.returncode, 0, res_same.stderr)
        d_same = json.loads(res_same.stdout)
        self.assertEqual(d_same["size_bytes"], len(content))
        self.assertEqual(d_same["sha256"], hashlib.sha256(content).hexdigest())
        self.assertRegex(d_same["mtime_utc"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        self.assertEqual(d_same["comparison"], "IDENTICAL_BYTES")

        res_diff = _run_triage([
            "artifact",
            "--path", str(a1),
            "--compare", str(a3_diff),
            "--json",
        ])
        self.assertEqual(res_diff.returncode, 0, res_diff.stderr)
        d_diff = json.loads(res_diff.stdout)
        self.assertEqual(d_diff["comparison"], "DIFFERS")


class TestAdversarialHardening(TempWorkspaceTestCase):
    """Adversarial inputs: traversal, symlinks, newline injection, blank evidence, corrupt UTF-8."""

    def test_path_traversal_outside_repo_root_refused(self):
        outside = self.root.parent / f"{self.root.name}_outside_secret.txt"
        outside.write_text("secret", encoding="utf-8")
        try:
            res = _run_triage([
                "artifact",
                "--repo-root", str(self.root),
                "--path", f"../{outside.name}",
            ])
            self.assertEqual(res.returncode, 1)
            self.assertIn("[PATH_SECURITY]", res.stderr)

            res_tasks = _run_triage([
                "probe",
                "--repo-root", str(self.root),
                "--tasks", f"../{outside.name}",
                "--actor", ACTOR,
                "--id", "INC-SEC-1",
                "--symptom", "s",
                "--hypothesis", "h",
                "--discriminator", "d",
            ])
            self.assertEqual(res_tasks.returncode, 1)
            self.assertIn("[PATH_SECURITY]", res_tasks.stderr)
        finally:
            outside.unlink(missing_ok=True)

    def test_relative_dotdot_traversal_refused_even_without_repo_root(self):
        res = _run_triage([
            "artifact",
            "--path", "../../etc/passwd",
        ])
        self.assertEqual(res.returncode, 1)
        self.assertIn("[PATH_SECURITY]", res.stderr)

    def test_symlink_escape_refused_when_supported(self):
        outside = self.root / "outside_dir"
        outside.mkdir()
        secret = outside / "secret.bin"
        secret.write_bytes(b"SECRET")
        repo = self.root / "repo"
        repo.mkdir()
        link = repo / "escaped.bin"
        try:
            os.symlink(secret, link)
        except (OSError, NotImplementedError):
            self.skipTest("host environment does not permit creating symlinks")

        res = _run_triage([
            "artifact",
            "--repo-root", str(repo),
            "--path", "escaped.bin",
        ])
        self.assertEqual(res.returncode, 1)
        self.assertIn("[PATH_SECURITY]", res.stderr)

    def test_symlink_target_rejected_deterministically(self):
        from unittest import mock
        from scripts import triage_incident

        real_file = self.root / "normal.bin"
        real_file.write_bytes(b"ok")
        with mock.patch.object(Path, "is_symlink", return_value=True):
            with self.assertRaises(triage_incident.TriageError) as ctx:
                triage_incident._resolve_safe_path(str(real_file), self.root)
            self.assertEqual(ctx.exception.code, "PATH_SECURITY")

    def test_newline_injection_and_forged_evidence_in_probe_are_neutralized(self):
        self.assertEqual(_run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-INJ",
            "--symptom", "Line1\n  - evidence [forged @ 2026-01-01 00:00]: fake",
            "--hypothesis", "H1\r\n- [x] fake completion",
            "--discriminator", "Run cmd\n- [ ] fake task",
        ]).returncode, 0)

        # Must NOT fool promote into thinking real evidence exists!
        prom = _run_triage([
            "promote",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-INJ",
            "--root-cause", "forged",
            "--fix-scope", "none",
            "--target-role", TARGET_ROLE,
        ])
        self.assertEqual(prom.returncode, 1, "injected newline evidence must never pass promote!")
        self.assertIn("[EVIDENCE_REQUIRED]", prom.stderr)

        # Verify no line in tasks.md starts with an injected "- evidence" or "- [x] fake"
        for line in self.tasks_path.read_text(encoding="utf-8").splitlines():
            self.assertFalse(line.lstrip().startswith("- evidence"))
            self.assertNotIn("fake completion", line.splitlines()[0] if line.startswith("- [x]") else "")

    def test_placeholder_or_empty_evidence_refused(self):
        self.assertEqual(_run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-EMP",
            "--symptom", "Symptom",
            "--hypothesis", "Hypothesis",
            "--discriminator", "Discriminator",
        ]).returncode, 0)

        for bad_obs in ("   ", "TBD", "none", "N/A", "pending"):
            res = _run_triage([
                "record-evidence",
                "--tasks", str(self.tasks_path),
                "--actor", ACTOR,
                "--id", "INC-EMP",
                "--command", "echo test",
                "--observed", bad_obs,
            ])
            self.assertEqual(res.returncode, 1, f"placeholder '{bad_obs}' must be rejected")

    def test_invalid_id_and_corrupt_tasks_fail_closed(self):
        res_id = _run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "../bad id\n",
            "--symptom", "s",
            "--hypothesis", "h",
            "--discriminator", "d",
        ])
        self.assertEqual(res_id.returncode, 1)

        corrupt = self.root / "corrupt_tasks.md"
        corrupt.write_bytes(b"\xff\xfe\x00not-utf8")
        res_corrupt = _run_triage([
            "check-tasks",
            "--tasks", str(corrupt),
        ])
        self.assertEqual(res_corrupt.returncode, 1)
        self.assertIn("[STALE_INPUT]", res_corrupt.stderr)

    def test_directory_as_artifact_or_tasks_refused(self):
        res_dir = _run_triage(["artifact", "--path", str(self.root)])
        self.assertEqual(res_dir.returncode, 1)
        res_tdir = _run_triage(["check-tasks", "--tasks", str(self.root)])
        self.assertEqual(res_tdir.returncode, 1)


class TestLaneK1ManifestAndSkillContract(unittest.TestCase):
    """K1 registration in templates/release_manifest.json + skill format + _common reuse."""

    def test_script_imports_common_without_duplication(self):
        text = SCRIPT_PATH.read_text(encoding="utf-8")
        self.assertRegex(text, r"from (?:scripts\.)?_common import .*_error_envelope")
        self.assertRegex(text, r"from (?:scripts\.)?_common import .*_local_now_hm")
        self.assertNotRegex(text, r"^def (_error_envelope|_utc_now_iso|_local_now_hm)\(", re.M)

    def test_manifest_registers_triage_script_and_skill(self):
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        by_path = {c["path"]: c for c in manifest.get("components") or []}
        self.assertIn("scripts/triage_incident.py", by_path)
        self.assertEqual(by_path["scripts/triage_incident.py"]["kind"], "script")
        self.assertEqual(
            by_path["scripts/triage_incident.py"]["requires"],
            ["scripts/_common.py", "scripts/_ledger_file.py",
             "scripts/_privacy.py"],
        )

        self.assertIn("skills/triage-incident/SKILL.md", by_path)
        self.assertEqual(by_path["skills/triage-incident/SKILL.md"]["kind"], "skill")
        self.assertEqual(by_path["skills/triage-incident/SKILL.md"]["requires"], ["scripts/triage_incident.py"])

    def test_skill_file_contains_4_step_protocol_and_error_path_audit(self):
        content = SKILL_PATH.read_text(encoding="utf-8")
        self.assertIn("name: triage-incident", content)
        self.assertIn("## When to invoke skill", content)
        self.assertIn("## Execution steps", content)
        for required_marker in (
            "Artifact Identity",
            "Runtime & Toolchain Presence",
            "Unmasked Execution",
            "Code-to-Fact Mapping",
            "Error-Path",
            "Fallback-Masking",
            "record-evidence",
            "promote",
            "IDENTICAL_BYTES",
        ):
            self.assertIn(required_marker, content, f"Missing marker in triage-incident SKILL.md: {required_marker}")

    def test_mirror_parity_on_dev_branch(self):
        if not (REPO_ROOT / ".agents" / "meta-project.json").is_file():
            self.skipTest("dogfood-branch contract: requires the live meta-project installation")
        self.assertTrue(MIRROR_SKILL_PATH.is_file(), "Missing .agents/skills/triage-incident/SKILL.md mirror")
        self.assertEqual(MIRROR_SKILL_PATH.read_bytes(), SKILL_PATH.read_bytes())


# ---------------------------------------------------------------------------
# TestTelemetrySilence (owner decision 2026-11-30, issue #3): roles that
# completed task steps after their profile's last telemetry row are flagged.
# ---------------------------------------------------------------------------
class TestTelemetrySilence(TempWorkspaceTestCase):
    """Part H: detect_telemetry_silence + check-tasks wiring."""

    ROLE_A = "agent-alpha"
    ROLE_B = "agent-beta"
    ACTOR_A = "acme/app::antigravity::ag-main::agent-alpha"
    ACTOR_B = "acme/app::zcode::zc-main::agent-beta"

    def _write_fixture(self) -> Path:
        """Two roles: A has a step after its last telemetry row; B does not."""
        root = self.tasks_path.parent
        pk = root / ".agents" / "project_knowledge"
        pk.mkdir(parents=True, exist_ok=True)

        registry = {
            "schema_version": "1.1.0",
            "project_id": "acme/app",
            "installations": {
                "ag-main": {"harness_id": "antigravity", "status": "active"},
                "zc-main": {"harness_id": "zcode", "status": "active"},
            },
            "roles": {
                self.ROLE_A: {
                    "bindings": {
                        "ag-main": {
                            "actor_id": self.ACTOR_A,
                            "status": "active",
                            "profile_path": f".agents/team/{self.ROLE_A}/profile.md",
                        }
                    }
                },
                self.ROLE_B: {
                    "bindings": {
                        "zc-main": {
                            "actor_id": self.ACTOR_B,
                            "status": "active",
                            "profile_path": f".agents/team/{self.ROLE_B}/profile.md",
                        }
                    }
                },
            },
        }
        (root / ".agents" / "meta-project.json").write_text(
            json.dumps(registry, indent=2), encoding="utf-8"
        )

        for role_id, actor, last_row in (
            (self.ROLE_A, self.ACTOR_A, "2026-11-14"),
            (self.ROLE_B, self.ACTOR_B, "2026-11-30"),
        ):
            profile_dir = root / ".agents" / "team" / role_id
            profile_dir.mkdir(parents=True, exist_ok=True)
            profile_dir.joinpath("profile.md").write_text(
                "---\n"
                f'name: "{role_id}"\n'
                f'role_id: "{role_id}"\n'
                "---\n"
                f"# Agent Role Passport: {role_id}\n"
                "## 5. Role Invocation Log (Telemetry)\n"
                "| Date | Initiator | Actor ID | Task / Invocation | Status / Result |\n"
                "| :--- | :--- | :--- | :--- | :--- |\n"
                f"| {last_row} | System / User | {actor} | Role initialization | Role activated |\n",
                encoding="utf-8",
            )

        tasks = (
            "# Current and Active Project Tasks\n"
            "\n"
            "## Execution Plan and Checklist\n"
            f"- [x] [{self.ACTOR_A} @ 2026-11-12 09:00] Alpha early step (before last telemetry)\n"
            f"- [x] [{self.ACTOR_A} @ 2026-11-26 10:00] Alpha step after last telemetry\n"
            f"- [x] [{self.ACTOR_B} @ 2026-11-28 09:00] Beta step before its last telemetry row\n"
        )
        tasks_path = pk / "tasks.md"
        tasks_path.write_text(tasks, encoding="utf-8")
        return tasks_path

    def test_two_roles_only_stale_one_flagged_with_count_one(self):
        from scripts import triage_incident

        tasks_path = self._write_fixture()
        flagged = triage_incident.detect_telemetry_silence(tasks_path, self.root)
        self.assertEqual(len(flagged), 1, f"exactly role A must be flagged; got {flagged}")
        entry = flagged[0]
        self.assertEqual(entry["role"], self.ROLE_A)
        self.assertEqual(entry["installation"], "ag-main")
        self.assertEqual(entry["actor_id"], self.ACTOR_A)
        self.assertEqual(entry["profile_path"], f".agents/team/{self.ROLE_A}/profile.md")
        self.assertEqual(entry["last_telemetry_date"], "2026-11-14")
        self.assertEqual(entry["completed_steps_after"], 1)
        self.assertEqual(entry["latest_step_date"], "2026-11-26")
        self.assertEqual(entry["latest_step_line"], 5)

    def test_repo_root_derived_from_tasks_path_when_none(self):
        from scripts import triage_incident

        tasks_path = self._write_fixture()
        flagged = triage_incident.detect_telemetry_silence(tasks_path, None)
        self.assertEqual(len(flagged), 1, f"derivation from tasks.md parents must work; got {flagged}")
        self.assertEqual(flagged[0]["role"], self.ROLE_A)

    def test_no_registry_returns_empty_list(self):
        from scripts import triage_incident

        tasks_path = self._write_fixture()
        (self.root / ".agents" / "meta-project.json").unlink()
        self.assertEqual(
            triage_incident.detect_telemetry_silence(tasks_path, self.root), []
        )
        self.assertEqual(triage_incident.detect_telemetry_silence(tasks_path, None), [])

    def _overwrite_profile(self, role_id: str, actor: str, date_cells: list) -> None:
        profile = self.root / ".agents" / "team" / role_id / "profile.md"
        profile.write_text(
            "---\n"
            f'name: "{role_id}"\n'
            f'role_id: "{role_id}"\n'
            "---\n"
            f"# Agent Role Passport: {role_id}\n"
            "## 5. Role Invocation Log (Telemetry)\n"
            "| Date | Initiator | Actor ID | Task / Invocation | Status / Result |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            + "".join(f"| {cell} | User | {actor} | step | SUCCESS |\n" for cell in date_cells),
            encoding="utf-8",
        )

    def test_telemetry_row_with_time_in_date_cell_is_counted(self):
        """Live passports write the Date cell as `YYYY-MM-DD` and as
        `YYYY-MM-DD HH:MM` (71 of 167 rows in this repository on 2026-11-30);
        the template example row is date-only. A timed row is telemetry of
        that day and must close a step completed on the same day."""
        from scripts import triage_incident

        tasks_path = self._write_fixture()
        self._overwrite_profile(self.ROLE_A, self.ACTOR_A, ["2026-11-14", "2026-11-26 01:25"])
        flagged = triage_incident.detect_telemetry_silence(tasks_path, self.root)
        self.assertEqual(flagged, [], f"a timed telemetry row must count; got {flagged}")

    def test_timed_telemetry_row_keeps_its_date_when_later_steps_exist(self):
        from scripts import triage_incident

        tasks_path = self._write_fixture()
        self._overwrite_profile(self.ROLE_A, self.ACTOR_A, ["2026-11-25 18:25"])
        flagged = triage_incident.detect_telemetry_silence(tasks_path, self.root)
        self.assertEqual(len(flagged), 1, flagged)
        self.assertEqual(flagged[0]["last_telemetry_date"], "2026-11-25")
        self.assertEqual(flagged[0]["completed_steps_after"], 1)
        self.assertEqual(flagged[0]["latest_step_date"], "2026-11-26")

    def test_check_tasks_reports_telemetry_silence_rc_unchanged(self):
        tasks_path = self._write_fixture()

        res = _run_triage([
            "check-tasks",
            "--tasks", str(tasks_path),
            "--repo-root", str(self.root),
            "--json",
        ])
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(len(data["telemetry_silence"]), 1)
        self.assertEqual(data["telemetry_silence"][0]["role"], self.ROLE_A)
        self.assertEqual(data["summary"]["telemetry_silent_roles"], 1)

        strict = _run_triage([
            "check-tasks",
            "--tasks", str(tasks_path),
            "--repo-root", str(self.root),
            "--json",
            "--strict",
        ])
        self.assertEqual(strict.returncode, 0, "--strict must stay quiet without hypotheses")

        text = _run_triage([
            "check-tasks",
            "--tasks", str(tasks_path),
            "--repo-root", str(self.root),
        ])
        self.assertEqual(text.returncode, 0, text.stderr)
        self.assertIn("  Telemetry-silent roles  : 1", text.stdout)
        self.assertIn(self.ROLE_A, text.stdout)


class TestPostWriteAssignmentStatusHint(TempWorkspaceTestCase):
    """Wave U (f): the triage post-write HINT for a stale open-Assignment
    status line (weak_spots:21(f)) — triage advises, record_step heals:
    zero write-behavior change (rc, writes and payloads identical)."""

    LEDGER_HEAD = (
        "# Current and Active Project Tasks\n\n"
        "## Execution Plan and Checklist\n"
    )
    DELEGATED_TAIL = (
        "\n"
        "---\n\n"
        "## Delegated Subtasks and Blockers\n"
        "- `[agent-other -> agent-qa @ 2026-12-25 09:15]`: Existing blocker.\n"
    )

    def _stale_ledger(self, status_text: str) -> None:
        """An open Assignment whose written `status:` line is `status_text`
        with one open step row inside its unit — the recount divergence
        weak_spots:21(f) names (the triage tool does not recount)."""
        self._seed_tasks(
            self.LEDGER_HEAD
            + f"- [>] [{ACTOR} @ 2026-12-25 09:00] **Assignment 1:** wave-u hint fixture\n"
            + "  - plan: n/a\n"
            + "  - mode: route\n"
            + f"  - status: {status_text}\n"
            + f"- [ ] [{ACTOR} @ 2026-12-25 09:10] Step 750: open work row\n"
            + self.DELEGATED_TAIL
        )

    def _probe(self, entry_id: str) -> subprocess.CompletedProcess:
        return _run_triage([
            "probe",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", entry_id,
            "--symptom", "Ledger status line drifts after a triage write",
            "--hypothesis", "The triage writer does not recount Assignment status",
            "--discriminator", "Compare the written status against the recount",
        ])

    def test_a_stale_status_under_an_open_assignment_prints_the_hint(self):
        # Stale from the start (the rows give 1 open task, the line says
        # 0 of 0) — the triage write leaves it stale and names it.
        self._stale_ledger("open — 0 of 0 tasks closed")
        res = self._probe("INC-501")
        self.assertEqual(res.returncode, 0, f"probe failed: {res.stderr}\n{res.stdout}")
        self.assertIn("[OK] Recorded probe INC-501", res.stdout)
        self.assertIn("HINT", res.stdout)
        self.assertIn("Assignment 1:", res.stdout)
        self.assertIn("open — 0 of 0 tasks closed", res.stdout)
        self.assertIn("-> 'open — ", res.stdout)
        self.assertIn("--assignment-recount", res.stdout)

    def test_b_a_fresh_status_stays_silent(self):
        # The line matches the rows (0 of 1) — a count-neutral triage
        # write (an evidence sub-line) changes nothing: silence.
        self._seed_tasks(
            self.LEDGER_HEAD
            + f"- [>] [{ACTOR} @ 2026-12-25 09:00] **Assignment 1:** wave-u hint fixture\n"
            + "  - plan: n/a\n"
            + "  - mode: route\n"
            + "  - status: open — 0 of 1 tasks closed\n"
            + f"- [?] PROBE [{ACTOR} @ 2026-12-25 09:10] INC-600: Stale installer emitted\n"
            + "  - revisions: 1\n"
            + "  - hypothesis [1]: Absolute path rejected by packager\n"
            + "  - discriminator [1]: Run packager CLI directly in container\n"
            + self.DELEGATED_TAIL
        )
        res = _run_triage([
            "record-evidence",
            "--tasks", str(self.tasks_path),
            "--actor", ACTOR,
            "--id", "INC-600",
            "--command", "container-exec packager --manifest m.json",
            "--observed", "exit=2 stderr='ERROR: absolute path forbidden in manifest'",
        ])
        self.assertEqual(res.returncode, 0, f"record-evidence failed: {res.stderr}\n{res.stdout}")
        self.assertIn("[OK] Recorded evidence for INC-600", res.stdout)
        self.assertNotIn("HINT", res.stdout)

    def test_c_no_open_assignment_stays_silent(self):
        # A CLOSED Assignment whose line goes stale by the write: the
        # open-filter must keep the hint silent (weak_spots:21(f) scope).
        self._seed_tasks(
            self.LEDGER_HEAD
            + f"- [x] [{ACTOR} @ 2026-12-25 09:00] **Assignment 2:** done fixture\n"
            + "  - plan: n/a\n"
            + "  - status: closed — 1 of 1 tasks closed\n"
            + f"- [x] [{ACTOR} @ 2026-12-25 09:10] Step 749: closed work row\n"
            + self.DELEGATED_TAIL
        )
        res = self._probe("INC-601")
        self.assertEqual(res.returncode, 0, f"probe failed: {res.stderr}\n{res.stdout}")
        self.assertIn("[OK] Recorded probe INC-601", res.stdout)
        self.assertNotIn("HINT", res.stdout)
        # The trivial shape too: no Assignment row at all.
        self._seed_tasks(
            self.LEDGER_HEAD
            + "- [ ] [acme/app::antigravity::ag-main::agent-other @ 2026-11-24 09:10] Foreign pending task\n"
        )
        res2 = self._probe("INC-602")
        self.assertEqual(res2.returncode, 0, f"probe failed: {res2.stderr}\n{res2.stdout}")
        self.assertNotIn("HINT", res2.stdout)

    def test_d_the_hint_never_changes_rc_or_the_written_payload(self):
        # Contract lock: under a stale ledger the write path is untouched —
        # rc 0, the [OK] line, the PROBE payload, and the stale status line
        # itself all byte-identical (the hint advises; record_step heals).
        self._stale_ledger("open — 0 of 0 tasks closed")
        res = self._probe("INC-502")
        self.assertEqual(res.returncode, 0, f"probe failed: {res.stderr}\n{res.stdout}")
        self.assertIn("[OK] Recorded probe INC-502", res.stdout)
        text = self.tasks_path.read_text(encoding="utf-8")
        self.assertIn("  - status: open — 0 of 0 tasks closed\n", text)
        self.assertIn(f"- [?] PROBE [{ACTOR} @ ", text)
        self.assertIn("INC-502", text)


if __name__ == "__main__":
    unittest.main()
