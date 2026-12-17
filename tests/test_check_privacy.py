#!/usr/bin/env python3
"""Lane P2 (Assignment 13, plan 2026-12-17 section 4): the checker CLI —
``scripts/check_privacy.py``.

RED first, per the wave-1 packet: temp git repos for both modes, the format
contract, the no-value-echo contract (a fixture secret must not appear in
stdout), the rc codes, the binary skip. The locked CLI: ``--audit-tree``
(scans the tracked files of the working tree via ``git ls-files``) and
``--staged`` (scans exactly the content about to be committed via
``git show :<path>``), each with ``--json``; rc 0 clean / 1 any BLOCK;
output blocks ``[PRIVACY_BLOCK]`` / ``[PRIVACY_REVIEW]`` / ``[PRIVACY_INFO]``
with File / Line / Category / Action (+digest8) — never the matched value;
the checker never modifies files. Zero-dependency: stdlib only.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "tests"))

from tests._git_fixtures import _git_ok  # noqa: E402

CHECKER = REPO_ROOT / "scripts" / "check_privacy.py"
CLEAN_MD = "# Clean note\n\nNo identifiers ride here. Step 1: verify rc=0.\n"
SECRET_MD = "config note: password=hunter2xyz for the demo host\n"  # PRIVACY-WAIVE: CREDENTIAL
EMAIL_MD = "contact ivan.petrov@pec-corp.ru for details\n"  # PRIVACY-WAIVE: EMAIL
FIXTURE_SECRET = "S3CRET-VALUE-9f8e7d6c5b4a"  # PRIVACY-WAIVE: CREDENTIAL


def _run(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", str(CHECKER), *args],
        capture_output=True, text=True, encoding="utf-8",
        cwd=str(root), timeout=120,
    )


def _tree_hashes(root: Path) -> dict:
    out = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and ".git" not in path.relative_to(root).parts:
            out[path.relative_to(root).as_posix()] = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
    return out


class PrivacyCliFixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="privacy_cli_")
        self.root = Path(self._tmp.name).resolve()
        _git_ok(self.root, "init", "-q", "-b", "main")
        _git_ok(self.root, "config", "core.autocrlf", "false")
        _git_ok(self.root, "config", "core.safecrlf", "false")

    def tearDown(self):
        self._tmp.cleanup()

    def _write(self, rel: str, content) -> None:
        target = self.root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content, encoding="utf-8")

    def _commit(self) -> None:
        _git_ok(self.root, "add", "-A")
        _git_ok(self.root, "commit", "-qm", "fixture")


class TestAuditTreeMode(PrivacyCliFixture):
    def test_clean_repo_is_rc0_and_no_blocks(self):
        self._write("docs/note.md", CLEAN_MD)
        self._commit()
        res = _run(self.root, "--audit-tree")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertNotIn("[PRIVACY_BLOCK]", res.stdout)
        data = json.loads(_run(self.root, "--audit-tree", "--json").stdout)
        self.assertEqual(data["verdict"], "CLEAN")
        self.assertEqual(data["files_scanned"], 1)
        self.assertEqual(data["rc"], 0)

    def test_secret_blocks_rc1_with_the_format_contract(self):
        self._write("docs/leak.md", SECRET_MD)
        self._commit()
        res = _run(self.root, "--audit-tree")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        blocks = [ln for ln in res.stdout.splitlines()
                  if ln.startswith("[PRIVACY_BLOCK]")]
        self.assertTrue(blocks, "a BLOCK block must be printed")
        line = blocks[0]
        for field in ("File:", "Line: 1", "Category: CREDENTIAL",
                      "Action:", "digest8:"):
            self.assertIn(field, line)
        self.assertNotIn("hunter2xyz", res.stdout + res.stderr,
                         "the checker never echoes the matched value")
        data = json.loads(_run(self.root, "--audit-tree", "--json").stdout)
        self.assertEqual(data["verdict"], "BLOCK")
        self.assertEqual(data["rc"], 1)
        finding = data["findings"][0]
        self.assertEqual(
            sorted(finding), ["action", "category", "digest8", "file",
                              "line", "severity"],
        )
        self.assertEqual(finding["category"], "CREDENTIAL")
        self.assertEqual(finding["severity"], "BLOCK")
        self.assertRegex(finding["digest8"], r"^[0-9a-f]{8}$")
        self.assertNotIn("hunter2xyz", json.dumps(data))

    def test_email_is_review_and_does_not_block(self):
        self._write("docs/mail.md", EMAIL_MD)
        self._commit()
        res = _run(self.root, "--audit-tree")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("[PRIVACY_REVIEW]", res.stdout)
        self.assertNotIn("ivan.petrov", res.stdout)
        data = json.loads(_run(self.root, "--audit-tree", "--json").stdout)
        self.assertEqual(data["verdict"], "REVIEW")

    def test_counts_and_verdict_mix(self):
        self._write("docs/leak.md", SECRET_MD)
        self._write("docs/mail.md", EMAIL_MD)
        self._commit()
        data = json.loads(_run(self.root, "--audit-tree", "--json").stdout)
        self.assertEqual(data["counts"], {"BLOCK": 1, "REVIEW": 1})
        self.assertEqual(data["verdict"], "BLOCK")

    def test_unicode_and_space_filename_resolves(self):
        self._write("docs/отчёт notes.md", SECRET_MD)
        self._commit()
        res = _run(self.root, "--audit-tree")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("отчёт notes.md", res.stdout,
                      "the git plumbing must carry unicode and space paths")

    def test_binary_file_is_skipped_with_an_info_note(self):
        self._write("docs/note.md", CLEAN_MD)
        self._write("docs/blob.bin", b"MZ\x90\x00\x01binary-ish\x00tail")
        self._commit()
        res = _run(self.root, "--audit-tree")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("[PRIVACY_INFO]", res.stdout)
        self.assertIn("blob.bin", res.stdout)
        data = json.loads(_run(self.root, "--audit-tree", "--json").stdout)
        self.assertEqual(data["files_scanned"], 1)
        self.assertEqual(
            [s["file"] for s in data["skipped"]], ["docs/blob.bin"],
        )
        self.assertEqual(data["skipped"][0]["reason"], "BINARY")

    def test_missing_tracked_file_is_noted_not_fatal(self):
        self._write("docs/gone.md", CLEAN_MD)
        self._commit()
        os.remove(self.root / "docs" / "gone.md")
        res = _run(self.root, "--audit-tree")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("[PRIVACY_INFO]", res.stdout)
        self.assertIn("MISSING", res.stdout)


class TestStagedMode(PrivacyCliFixture):
    def test_nothing_staged_is_clean(self):
        self._write("docs/note.md", CLEAN_MD)
        self._commit()
        res = _run(self.root, "--staged")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = json.loads(_run(self.root, "--staged", "--json").stdout)
        self.assertEqual(data["files_scanned"], 0)
        self.assertEqual(data["verdict"], "CLEAN")

    def test_staged_scans_the_index_not_the_worktree(self):
        self._write("docs/note.md", CLEAN_MD)
        self._commit()
        # The worktree now carries a secret; the index does not.
        with open(self.root / "docs" / "note.md", "a", encoding="utf-8") as fh:
            fh.write(SECRET_MD)
        staged = _run(self.root, "--staged")
        self.assertEqual(staged.returncode, 0, staged.stdout + staged.stderr)
        tree = _run(self.root, "--audit-tree")
        self.assertEqual(tree.returncode, 1, "the worktree secret is visible")
        _git_ok(self.root, "add", "-A")
        staged2 = _run(self.root, "--staged")
        self.assertEqual(staged2.returncode, 1,
                         "the staged secret blocks exactly like the tree")
        self.assertIn("[PRIVACY_BLOCK]", staged2.stdout)

    def test_staged_json_mode(self):
        self._write("docs/note.md", CLEAN_MD)
        self._commit()
        # The index now differs from HEAD: the staged bytes carry the secret.
        self._write("docs/note.md", SECRET_MD)
        _git_ok(self.root, "add", "docs/note.md")
        data = json.loads(_run(self.root, "--staged", "--json").stdout)
        self.assertEqual(data["mode"], "staged")
        self.assertEqual(data["verdict"], "BLOCK")
        self.assertEqual(data["files_scanned"], 1)


class TestCheckerInvariants(PrivacyCliFixture):
    def test_the_checker_never_modifies_anything(self):
        self._write("docs/leak.md", SECRET_MD)
        self._commit()
        before = _tree_hashes(self.root)
        status_before = _git_ok(self.root, "status", "--porcelain").stdout
        _run(self.root, "--audit-tree")
        _run(self.root, "--audit-tree", "--json")
        _run(self.root, "--staged")
        self.assertEqual(_tree_hashes(self.root), before)
        self.assertEqual(
            _git_ok(self.root, "status", "--porcelain").stdout, status_before
        )

    def test_no_value_echo_in_any_mode(self):
        self._write("docs/note.md", CLEAN_MD)
        self._commit()
        # The secret rides the worktree AND the index, so every mode sees it.
        self._write("docs/note.md", f"password={FIXTURE_SECRET} for the demo\n")
        _git_ok(self.root, "add", "docs/note.md")
        for args in (("--audit-tree",), ("--audit-tree", "--json"),
                     ("--staged", "--json")):
            with self.subTest(args=args):
                res = _run(self.root, *args)
                self.assertNotIn(FIXTURE_SECRET, res.stdout + res.stderr)

    def test_usage_errors_and_non_repo(self):
        res = _run(self.root)
        self.assertEqual(res.returncode, 2)
        res = _run(self.root, "--audit-tree", "--staged")
        self.assertEqual(res.returncode, 2)
        # The plain directory must sit OUTSIDE the fixture repo: setUp runs
        # git init at the temp root, so a child of it is inside a repository
        # and rev-parse resolves it legitimately (the first RED-GREEN run of
        # this test proved exactly that).
        with tempfile.TemporaryDirectory(prefix="privacy_plain_") as plain_dir:
            res = _run(Path(plain_dir), "--audit-tree")
        self.assertEqual(res.returncode, 2,
                         "outside a git repository the checker fails closed")


class TestWaiverMarker(PrivacyCliFixture):
    """Lane P2b (packet h-49de78a7a3db): the inline 'PRIVACY-WAIVE: <CATEGORY>'
    marker. A finding whose line carries the marker for its own category
    downgrades to INFO with the waiver noted; a wrong-category marker still
    BLOCKs; a marker without a finding is inert. These are fixture-data
    markers — no assertion in any test file changes (the test-emasculation
    invariant stays untouched).
    """

    def _scan_json(self):
        res = _run(self.root, "--audit-tree", "--json")
        return res, json.loads(res.stdout)

    def test_marker_downgrades_block_to_info_with_waiver_noted(self):
        # Fixture path aligned to the waiver predicate (packet h-f33867db1673,
        # WS1b): markers count only under tests/ — the fixture models a
        # fixture-synthetic file; every assertion below is unchanged.
        self._write(
            "tests/note.md",
            f'secret = "{FIXTURE_SECRET}"  # PRIVACY-WAIVE: CREDENTIAL\n',
        )
        self._commit()
        res, data = self._scan_json()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(data["counts"]["BLOCK"], 0)
        findings = [f for f in data["findings"] if f["category"] == "CREDENTIAL"]
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["severity"], "INFO")
        self.assertTrue(findings[0]["waived"])
        text_res = _run(self.root, "--audit-tree")
        self.assertIn("[PRIVACY_INFO]", text_res.stdout)
        self.assertIn("WAIVED", text_res.stdout)
        self.assertNotIn(FIXTURE_SECRET, text_res.stdout + text_res.stderr)

    def test_wrong_category_marker_still_blocks(self):
        self._write(
            "docs/note.md",
            f'secret = "{FIXTURE_SECRET}"  # PRIVACY-WAIVE: EMAIL\n',
        )
        self._commit()
        res, data = self._scan_json()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertEqual(data["counts"]["BLOCK"], 1)

    def test_marker_without_a_finding_is_inert(self):
        self._write("docs/note.md", "# PRIVACY-WAIVE: CREDENTIAL\n\nNothing here.\n")
        self._commit()
        res, data = self._scan_json()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(data["findings"], [])

    def test_unmarked_secret_still_blocks(self):
        self._write("docs/note.md", f'secret = "{FIXTURE_SECRET}"\n')
        self._commit()
        res, data = self._scan_json()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertEqual(data["counts"]["BLOCK"], 1)

    def test_partial_waiver_on_a_multi_category_line(self):
        self._write(
            "tests/note.md",  # predicate-aligned fixture path (WS1b)
            f"note: password={FIXTURE_SECRET} at C:\\Users\\fixture\\x"
            "  # PRIVACY-WAIVE: CREDENTIAL\n",
        )
        self._commit()
        res, data = self._scan_json()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        blocks = [f["category"] for f in data["findings"] if f["severity"] == "BLOCK"]
        self.assertEqual(blocks, ["LOCAL_USER_PATH"])
        waived = [f for f in data["findings"] if f.get("waived")]
        self.assertEqual([f["category"] for f in waived], ["CREDENTIAL"])

    def test_unknown_category_marker_is_inert(self):
        self._write(
            "docs/note.md",
            f'secret = "{FIXTURE_SECRET}"  # PRIVACY-WAIVE: NOT_A_CATEGORY\n',
        )
        self._commit()
        res, data = self._scan_json()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertEqual(data["counts"]["BLOCK"], 1)

    def test_marker_downgrades_a_review_finding_too(self):
        self._write(
            "tests/note.md",  # predicate-aligned fixture path (WS1b)
            "contact ivan.petrov@pec-corp.ru  # PRIVACY-WAIVE: EMAIL\n",  # PRIVACY-WAIVE: EMAIL
        )
        self._commit()
        res, data = self._scan_json()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(data["counts"]["REVIEW"], 0)
        emails = [f for f in data["findings"] if f["category"] == "EMAIL"]
        self.assertEqual(len(emails), 1)
        self.assertEqual(emails[0]["severity"], "INFO")
        self.assertTrue(emails[0]["waived"])


class TestWaiverPredicateAndModes(PrivacyCliFixture):
    """Packet h-f33867db1673 (WS1): waiver discipline. The inline marker
    counts ONLY in fixture-synthetic files (paths under tests/ — validated
    against the real fixture inventory); a waiver outside the predicate is a
    hard finding (rc 1, never INFO); the waived count is its own summary
    line, never folded into a clean result; --no-waive documents a pass
    without waivers; and a staged READ ERROR is a distinct failing outcome
    (rc 1, the file named) — MISSING and BINARY stay legitimate skips."""

    def _scan_json(self, *extra: str):
        res = _run(self.root, "--audit-tree", "--json", *extra)
        return res, json.loads(res.stdout)

    def test_waiver_outside_the_predicate_is_a_hard_finding(self):
        self._write(
            "docs/note.md",
            f'secret = "{FIXTURE_SECRET}"  # PRIVACY-WAIVE: CREDENTIAL\n',
        )
        self._commit()
        res, data = self._scan_json()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        credential = [f for f in data["findings"] if f["category"] == "CREDENTIAL"]
        self.assertEqual(len(credential), 1)
        self.assertEqual(credential[0]["severity"], "BLOCK")
        self.assertNotIn("waived", credential[0])
        self.assertEqual(data["counts"]["BLOCK"], 1)

    def test_waiver_inside_the_predicate_still_downgrades(self):
        self._write(
            "tests/note.md",
            f'secret = "{FIXTURE_SECRET}"  # PRIVACY-WAIVE: CREDENTIAL\n',
        )
        self._commit()
        res, data = self._scan_json()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        credential = [f for f in data["findings"] if f["category"] == "CREDENTIAL"]
        self.assertEqual(len(credential), 1)
        self.assertEqual(credential[0]["severity"], "INFO")
        self.assertTrue(credential[0]["waived"])

    def test_no_waive_flags_a_marked_fixture_finding(self):
        self._write(
            "tests/note.md",
            f'secret = "{FIXTURE_SECRET}"  # PRIVACY-WAIVE: CREDENTIAL\n',
        )
        self._commit()
        res, data = self._scan_json("--no-waive")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertEqual(data["counts"]["BLOCK"], 1)
        self.assertEqual(data["waived_count"], 0)

    def test_waived_count_is_its_own_summary_line(self):
        self._write(
            "tests/note.md",
            f'secret = "{FIXTURE_SECRET}"  # PRIVACY-WAIVE: CREDENTIAL\n',
        )
        self._commit()
        _, data = self._scan_json()
        self.assertEqual(data["waived_count"], 1)
        self.assertEqual(data["waived_files"], ["tests/note.md"])
        text = _run(self.root, "--audit-tree")
        self.assertEqual(text.returncode, 0, text.stdout + text.stderr)
        self.assertIn("Waived", text.stdout)
        self.assertIn("tests/note.md", text.stdout)
        self.assertNotIn(FIXTURE_SECRET, text.stdout + text.stderr)

    def test_staged_read_error_fails_closed(self):
        self._write("docs/note.md", CLEAN_MD)
        _git_ok(self.root, "add", "-A")
        listed = _git_ok(self.root, "ls-files", "--stage", "--", "docs/note.md").stdout
        if isinstance(listed, bytes):
            listed = listed.decode("utf-8")
        oid = listed.split()[1]
        obj = self.root / ".git" / "objects" / oid[:2] / oid[2:]
        obj.chmod(stat.S_IWRITE)
        obj.unlink()
        res = _run(self.root, "--staged")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("PRIVACY_READ_ERROR", res.stdout)
        self.assertIn("docs/note.md", res.stdout)
        data = json.loads(_run(self.root, "--staged", "--json").stdout)
        self.assertEqual(data["read_errors"], [{"file": "docs/note.md"}])
        self.assertEqual(data["verdict"], "READ-ERROR")
        self.assertEqual(data["rc"], 1)


if __name__ == "__main__":
    unittest.main()