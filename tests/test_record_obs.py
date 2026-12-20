#!/usr/bin/env python3
"""Canonical domain test suite for record_obs (scripts/record_obs.py).

Consolidated in Wave T (Lane T2) from:
- tests/test_record_obs.py
- tests/test_dwave_r.py

Zero-dependency: Python 3.10+ stdlib only.
"""

from __future__ import annotations

import contextlib
import datetime
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.record_obs import (
    CANONICAL_CATEGORIES,
    file_lock,
    main,
)

UNIFIED_CATEGORIES = {
    "build", "runtime", "deps", "db", "api", "test", "env", "ci",
    "boundaries", "orchestration", "decommission", "incident",
    "init", "testing", "git", "architecture",
}

LEGACY_ENGINE_TAGS = {
    "boundaries", "ci", "decommission", "incident", "orchestration",
    "runtime", "git", "init", "testing", "architecture",
}

SKILL_DOC = REPO_ROOT / "skills" / "record-observation" / "SKILL.md"


def _seed_obs(path: Path) -> None:
    path.write_text(
        "# Agent Observations Base\n\n"
        "| Date | Category | Component / Path | Observation / Issue | Solution / Workaround |\n"
        "| :--- | :--- | :--- | :--- | :--- |\n",
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# TestRecordObs (from tests/test_record_obs.py)
# ---------------------------------------------------------------------------
class TestRecordObs(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.obs_file = Path(self.temp_dir.name) / "observations.md"
        # Seed standard header
        self.obs_file.write_text(
            "# Agent Observations Base\n\n"
            "| Date | Category | Component / Path | Observation / Issue | Solution / Workaround |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_valid_observation_appends_row(self):
        """Verify that a valid observation appends a row with current ISO date and proper columns."""
        today_str = datetime.date.today().isoformat()
        ret = main([
            "--category", "runtime",
            "--path", "scripts/runner.py",
            "--issue", "Recursion limit exceeded on deep AST traversal",
            "--solution", "Increase sys.setrecursionlimit or convert to iterative stack",
            "--obs-file", str(self.obs_file),
        ])
        self.assertEqual(ret, 0)

        content = self.obs_file.read_text(encoding="utf-8")
        lines = [line.strip() for line in content.splitlines() if line.strip()]
        last_line = lines[-1]

        expected_prefix = f"| {today_str} | [runtime] | scripts/runner.py |"
        self.assertTrue(last_line.startswith(expected_prefix), f"Expected prefix '{expected_prefix}', got '{last_line}'")
        self.assertIn("Recursion limit exceeded", last_line)
        self.assertIn("Increase sys.setrecursionlimit", last_line)

    def test_invalid_category_fails_exit_1(self):
        """Adversarial check: verify that an unapproved category is rejected with exit code 1 and file unmodified."""
        initial_content = self.obs_file.read_text(encoding="utf-8")
        ret = main([
            "--category", "unauthorized_arbitrary_category",
            "--path", "scripts/test.py",
            "--issue", "Any issue",
            "--solution", "Any solution",
            "--obs-file", str(self.obs_file),
        ])
        self.assertEqual(ret, 1)

        final_content = self.obs_file.read_text(encoding="utf-8")
        self.assertEqual(initial_content, final_content, "Observations file must not be modified on category validation failure")

    def test_pipe_escaping_in_issue_and_solution(self):
        r"""Verify that raw pipes '|' in issue and solution are properly escaped to '\|' without breaking table columns."""
        ret = main([
            "--category", "boundaries",
            "--path", "scripts/check_boundaries.py",
            "--issue", "Path contains | pipe separator | and another",
            "--solution", r"Use \| escaped pipe or regex | alternative",
            "--obs-file", str(self.obs_file),
        ])
        self.assertEqual(ret, 0)

        content = self.obs_file.read_text(encoding="utf-8")
        last_line = content.splitlines()[-1]

        # Verify raw unescaped pipes do not exist inside issue/solution
        self.assertIn(r"Path contains \| pipe separator \| and another", last_line)
        self.assertIn(r"Use \| escaped pipe or regex \| alternative", last_line)

        # Splitting by unescaped pipe should result in exactly 5 table columns (plus 2 empty outer edges)
        unescaped_pipe_parts = re.split(r"(?<!\\)\|", last_line)
        self.assertEqual(len(unescaped_pipe_parts), 7)

    def test_path_pipe_escaping(self):
        r"""Verify that raw pipes '|' in path argument are properly escaped to '\|'."""
        ret = main([
            "--category", "boundaries",
            "--path", "src/module | helper.py",
            "--issue", "Issue text",
            "--solution", "Solution text",
            "--obs-file", str(self.obs_file),
        ])
        self.assertEqual(ret, 0)

        content = self.obs_file.read_text(encoding="utf-8")
        last_line = content.splitlines()[-1]
        self.assertIn(r"src/module \| helper.py", last_line)
        unescaped_pipe_parts = re.split(r"(?<!\\)\|", last_line)
        self.assertEqual(len(unescaped_pipe_parts), 7)

    def test_invalid_date_format_fails_exit_1(self):
        """Adversarial check: verify that a malformed date string fails validation with exit code 1."""
        ret = main([
            "--category", "runtime",
            "--path", "src/app.py",
            "--issue", "Issue text",
            "--solution", "Solution text",
            "--date", "2026/11/14",  # Malformed date (slash instead of hyphen)
            "--obs-file", str(self.obs_file),
        ])
        self.assertEqual(ret, 1)

        ret_junk = main([
            "--category", "runtime",
            "--path", "src/app.py",
            "--issue", "Issue text",
            "--solution", "Solution text",
            "--date", "not-a-date",
            "--obs-file", str(self.obs_file),
        ])
        self.assertEqual(ret_junk, 1)

    def test_pinned_observation_flag(self):
        """Verify that --pin appends the [pin] invariant tag to the category tag."""
        ret = main([
            "--category", "ci",
            "--path", ".github/workflows/ci.yml",
            "--issue", "Always fetch unshallow git history for base diffs",
            "--solution", "Set fetch-depth: 0 in actions/checkout",
            "--pin",
            "--obs-file", str(self.obs_file),
        ])
        self.assertEqual(ret, 0)

        content = self.obs_file.read_text(encoding="utf-8")
        last_line = content.splitlines()[-1]
        self.assertIn("| [ci][pin] |", last_line)

    def test_observation_with_actor_id(self):
        """Verify that --actor-id inserts [actor=<actor_id>] into the issue column while preserving 5-column table structure."""
        actor = "vlv-code/meta-project::antigravity::ag-main::agent-dev-lead"
        ret = main([
            "--category", "runtime",
            "--path", "scripts/verify_identity.py",
            "--issue", "Missing schema causes unhandled exit",
            "--solution", "Enforce jsonschema structure validation",
            "--actor-id", actor,
            "--obs-file", str(self.obs_file),
        ])
        self.assertEqual(ret, 0)

        content = self.obs_file.read_text(encoding="utf-8")
        last_line = content.splitlines()[-1]

        # Verify actor tag is at start of issue field
        self.assertIn(f"| [actor={actor}] Missing schema causes unhandled exit |", last_line)

        # Splitting by unescaped pipe must still yield exactly 7 parts (5 table columns + 2 outer empty parts)
        unescaped_pipe_parts = re.split(r"(?<!\\)\|", last_line)
        self.assertEqual(len(unescaped_pipe_parts), 7)

    def test_file_lock_concurrent_access(self):
        """Verify that cross-platform file locking prevents concurrent write access."""
        lock_file_path = Path(self.temp_dir.name) / "lock_test.txt"
        lock_file_path.write_text("lock test data\n", encoding="utf-8")

        with open(lock_file_path, "r+b") as f1:
            with file_lock(f1, blocking=False):
                # Attempting a second non-blocking lock on the same file from a separate handle must fail with OSError
                with open(lock_file_path, "r+b") as f2:
                    with self.assertRaises(OSError):
                        with file_lock(f2, blocking=False):
                            pass


# ---------------------------------------------------------------------------
# TestCategoryVocabularyD8 (from tests/test_dwave_r.py)
# ---------------------------------------------------------------------------
class TestCategoryVocabularyD8(unittest.TestCase):
    """T4.1: --category must accept the unified vocabulary (D8)."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.obs_file = Path(self.temp_dir.name) / "observations.md"
        _seed_obs(self.obs_file)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _record(self, category: str) -> int:
        return main([
            "--category", category,
            "--path", "src/app.py",
            "--issue", f"Issue for {category}",
            "--solution", f"Solution for {category}",
            "--obs-file", str(self.obs_file),
        ])

    def test_category_test_accepted(self):
        """D8 headline: `--category test` (already used in the live
        observations.md) must be accepted, exit 0, and land in the table."""
        self.assertEqual(self._record("test"), 0)
        self.assertIn("[test]", self.obs_file.read_text(encoding="utf-8"))

    def test_d8_unified_vocabulary_accepted(self):
        """`--category deps|db|api|build|env|git|architecture|testing` all succeed."""
        for cat in ("deps", "db", "api", "build", "env", "git", "architecture", "testing"):
            with self.subTest(category=cat):
                self.assertEqual(self._record(cat), 0, f"category '{cat}' rejected")
                self.assertIn(f"[{cat}]", self.obs_file.read_text(encoding="utf-8"))

    def test_engine_set_equals_unified_vocabulary(self):
        """The accepted set must be exactly the unified vocabulary — the full
        union, no missing doc-listed domains."""
        self.assertEqual(CANONICAL_CATEGORIES, UNIFIED_CATEGORIES)

    def test_legacy_engine_tags_stay_accepted(self):
        """Union semantics: explicit domain tags already in the engine stay."""
        self.assertTrue(
            LEGACY_ENGINE_TAGS.issubset(CANONICAL_CATEGORIES),
            f"legacy engine tags dropped: {LEGACY_ENGINE_TAGS - CANONICAL_CATEGORIES}",
        )

    def test_skill_doc_canonical_list_matches_engine(self):
        """D8 root-cause lock-in: the skill doc's canonical category list must
        equal the engine's accepted set exactly (no doc/engine drift)."""
        line = next(
            (
                ln
                for ln in SKILL_DOC.read_text(encoding="utf-8").splitlines()
                if "One of the canonical categories" in ln
            ),
            None,
        )
        self.assertIsNotNone(line, "canonical category list line missing from SKILL.md")
        doc_set = set(re.findall(r"`([a-z_]+)`", line))
        self.assertEqual(
            doc_set,
            CANONICAL_CATEGORIES,
            f"skill doc categories {sorted(doc_set)} != engine categories "
            f"{sorted(CANONICAL_CATEGORIES)}",
        )


# ---------------------------------------------------------------------------
# TestLockCleanupT42 (from tests/test_dwave_r.py)
# ---------------------------------------------------------------------------
class TestLockCleanupT42(unittest.TestCase):
    """T4.2, flipped by Lane A (Assignment 12, defect 02): `<target>.lock`
    SURVIVES a completed record run — a writer never removes the lock file
    after release; the unlink window was the lost-record mechanism (two
    writers could hold two different lock files under one name)."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.obs_file = Path(self.temp_dir.name) / "observations.md"
        _seed_obs(self.obs_file)
        self.lock_path = Path(str(self.obs_file) + ".lock")

    def tearDown(self):
        self.temp_dir.cleanup()

    def _record(self, category: str = "runtime", extra=()) -> int:
        return main([
            "--category", category,
            "--path", "src/app.py",
            "--issue", "lock cleanup probe",
            "--solution", "released and unlinked",
            "--obs-file", str(self.obs_file),
            *extra,
        ])

    def test_the_lock_file_survives_a_successful_record(self):
        """After record_obs.py completes, <target>.lock still exists —
        Lane A: the lock file is never removed after release."""
        self.assertEqual(self._record(), 0)
        self.assertTrue(self.obs_file.exists(), "observation row not recorded")
        self.assertTrue(self.lock_path.exists(), "<target>.lock must survive the run")

    def test_the_lock_file_survives_duplicate_suppression(self):
        """The duplicate-suppression early-return exits inside the lock —
        the lock file stays on that path too (Lane A)."""
        pinned = ["--date", "2026-01-15"]
        self.assertEqual(self._record(extra=pinned), 0)
        self.assertEqual(self._record(extra=pinned), 0)
        content = self.obs_file.read_text(encoding="utf-8")
        self.assertEqual(
            content.count("| 2026-01-15 | [runtime] | src/app.py | lock cleanup probe |"),
            1,
            "exact duplicate event not suppressed",
        )
        self.assertTrue(
            self.lock_path.exists(),
            "the lock file must survive the duplicate-suppression path",
        )

    def test_no_lock_file_left_after_invalid_category(self):
        """Validation failure must never leave a lock file behind."""
        self.assertEqual(self._record(category="unauthorized_arbitrary_category"), 1)
        self.assertFalse(self.lock_path.exists())

    def test_file_lock_path_hold_preserves_exclusivity_and_keeps_the_file(self):
        """Lane A: while the path lock is held a second acquisition fails;
        after release the lock file STAYS (the cleanup unlink was defect
        02's double-lock window)."""
        probe = Path(self.temp_dir.name) / "probe.lock"
        with file_lock(probe, blocking=False):
            self.assertTrue(probe.exists(), "lock file absent while held")
            with open(probe, "r+b") as second:
                with self.assertRaises(OSError):
                    with file_lock(second, blocking=False):
                        pass
        self.assertTrue(probe.exists(), "the lock file must survive the release")


# ---------------------------------------------------------------------------
# W7.2 leg 1 (packet h-7dd04cb37ce4, items 1-2): observation IDs and the
# one-time backfill command. RED written before the implementation exists.
# ---------------------------------------------------------------------------
_DATA_ROW_RE = re.compile(r"^\|\s*\d{4}-\d{2}-\d{2}\s*\|")
_OBS_ID_RE = re.compile(r"\[OBS-(\d{4,})\]")
_TRAILING_ID_RE = re.compile(r"\s*\[OBS-\d{4,}\](?=\s*\|)")


def _data_rows(content: str) -> list:
    """The table data rows of an observations file (date-led lines)."""
    return [ln for ln in content.splitlines() if _DATA_ROW_RE.match(ln.strip())]


def _ids_in(content: str) -> list:
    return [int(m) for m in _OBS_ID_RE.findall(content)]


class TestObsIdIssuance(unittest.TestCase):
    """Item 1: a new record carries [OBS-NNNN] — four digits, zero-padded —
    issued as 1 + the maximum over the live file and ALL month archives (the
    Step-numbering idiom); the id rides INSIDE the row as the trailing token
    of the solution cell (the only cell the pre-existing exact-span
    assertions do not lock); the table stays five-column; duplicate
    suppression compares rows WITHOUT the id and burns no id; rotation moves
    rows verbatim — the id travels with the record."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.obs_file = self.root / "observations.md"
        _seed_obs(self.obs_file)
        self.archive_dir = self.root / "archive"

    def tearDown(self):
        self.temp_dir.cleanup()

    def _record(self, issue="probe event", solution="probe fix", extra=()):
        return main([
            "--category", "runtime",
            "--path", "src/app.py",
            "--issue", issue,
            "--solution", solution,
            "--obs-file", str(self.obs_file),
            *extra,
        ])

    def _write_archive(self, name: str, rows: list) -> None:
        self.archive_dir.mkdir(exist_ok=True)
        (self.archive_dir / name).write_text(
            "# Agent Observations Base\n\n"
            "| Date | Category | Component / Path | Observation / Issue | Solution / Workaround |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            + "".join(row + "\n" for row in rows),
            encoding="utf-8",
        )

    def test_a_new_record_carries_a_four_digit_zero_padded_id(self):
        self.assertEqual(self._record(), 0)
        rows = _data_rows(self.obs_file.read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertIn("[OBS-0001]", row)
        self.assertRegex(row, r"\[OBS-\d{4}\] \|$")
        # five columns: seven unescaped pipe parts
        self.assertEqual(len(re.split(r"(?<!\\)\|", row)), 7)
        # the locked spans of the pre-existing suite stay intact: the date,
        # category and path cells still lead the row
        self.assertRegex(
            row, r"^\| \d{4}-\d{2}-\d{2} \| \[runtime\] \| src/app\.py \|")

    def test_the_next_id_is_one_past_the_max_over_live_and_all_archives(self):
        self._write_archive("observations_202611.md", [
            "| 2026-11-05 | [runtime] | a.py | old event | old fix [OBS-0041] |",
        ])
        self.assertEqual(self._record(), 0)
        rows = _data_rows(self.obs_file.read_text(encoding="utf-8"))
        self.assertIn("[OBS-0042]", rows[-1])
        # the max is over ALL archives — a lower id in an older month does
        # not hide a higher one in a newer month
        self._write_archive("observations_202612.md", [
            "| 2026-12-01 | [runtime] | b.py | arch event | arch fix [OBS-0100] |",
        ])
        self.assertEqual(
            self._record(issue="distinct issue", solution="distinct fix"), 0)
        rows = _data_rows(self.obs_file.read_text(encoding="utf-8"))
        self.assertIn("[OBS-0101]", rows[-1])

    def test_duplicate_after_id_suppresses_and_burns_no_id(self):
        self.assertEqual(self._record(), 0)
        # the exact same event again: suppressed by the ID-stripped compare
        self.assertEqual(self._record(), 0)
        content = self.obs_file.read_text(encoding="utf-8")
        rows = _data_rows(content)
        self.assertEqual(len(rows), 1, "duplicate event not suppressed")
        self.assertIn("[OBS-0001]", rows[0])
        self.assertNotIn("[OBS-0002]", content,
                         "a suppressed duplicate burned an id")
        # the next DISTINCT record still takes 1 + max = OBS-0002
        self.assertEqual(self._record(issue="a different event"), 0)
        rows = _data_rows(self.obs_file.read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 2)
        self.assertIn("[OBS-0002]", rows[-1])

    def test_a_manually_inserted_id_moves_issuance(self):
        self.assertEqual(self._record(), 0)  # OBS-0001
        content = self.obs_file.read_text(encoding="utf-8")
        content += ("| 2026-01-01 | [runtime] | src/manual.py | hand edit "
                    "| hand fix [OBS-0009] |\n")
        self.obs_file.write_text(content, encoding="utf-8")
        self.assertEqual(self._record(issue="after the manual edit"), 0)
        rows = _data_rows(self.obs_file.read_text(encoding="utf-8"))
        self.assertIn("[OBS-0010]", rows[-1],
                      "a manually inserted id collides with issuance")

    def test_malformed_ids_do_not_disturb_issuance(self):
        content = self.obs_file.read_text(encoding="utf-8")
        content += (
            "| 2026-01-01 | [runtime] | a.py | bad | short [OBS-7] |\n"
            "| 2026-01-02 | [runtime] | a.py | bad | case [obs-0005] |\n"
            "| 2026-01-03 | [runtime] | a.py | bad | junk [OBS-abcd] |\n"
            "| 2026-01-04 | [runtime] | a.py | bad | bare [OBS-] |\n"
        )
        self.obs_file.write_text(content, encoding="utf-8")
        self.assertEqual(self._record(), 0)
        rows = _data_rows(self.obs_file.read_text(encoding="utf-8"))
        self.assertIn("[OBS-0001]", rows[-1],
                      "a malformed id must not move the issuance")

    def test_rotation_moves_the_id_riding_with_its_record(self):
        """The packet's rotation pin: the compactor moves rows VERBATIM —
        the id travels with the record (compact_memory.py is edited only if
        this pin forces it)."""
        from scripts.compact_memory import compact_observations

        for i in range(1, 16):
            self.assertEqual(
                self._record(issue=f"event {i}", solution=f"fix {i}"), 0)
        before = _data_rows(self.obs_file.read_text(encoding="utf-8"))
        self.assertEqual(len(before), 15)
        self.assertEqual(_ids_in("\n".join(before)), list(range(1, 16)))

        changed, primary, archived = compact_observations(
            self.obs_file.read_text(encoding="utf-8"),
            max_rows=12, keep_rows=5,
        )
        self.assertTrue(changed, "15 rows over max_rows=12 must compact")
        moved = _data_rows(primary) + _data_rows(archived)
        self.assertEqual(
            sorted(moved), sorted(before),
            "rows must move verbatim — the id included")
        self.assertEqual(
            sorted(_ids_in(primary) + _ids_in(archived)), list(range(1, 16)),
            "every record keeps exactly one id through rotation")


class TestBackfillCommand(unittest.TestCase):
    """Item 2: the one-time backfill is a command with a dry-run and an
    apply mode. The dry-run over the live files is strictly read-only (no
    lock taken, nothing written); the ordering is deterministic and
    documented in the output; the output names the per-file row counts, the
    ordering rule, the first and last id per file and the number the next
    new record will get. Apply is exercised on temp fixtures ONLY — the live
    apply waits for the owner's confirmation via a second packet."""

    HEADER = (
        "# Agent Observations Base\n\n"
        "| Date | Category | Component / Path | Observation / Issue | Solution / Workaround |\n"
        "| :--- | :--- | :--- | :--- | :--- |\n"
    )
    # the 202611 file lists the 11-19 row BEFORE the 11-03 row: the
    # within-file order is (record date, then position), not file order
    A11_LATE = "| 2026-11-19 | [init] | src/b.py | november late | fixed late |"
    A11_EARLY = "| 2026-11-03 | [init] | src/a.py | november early | fixed early |"
    A12_FIRST = "| 2026-12-01 | [runtime] | src/c.py | december first | fixed c |"
    LIVE_MOST = ("| 2026-12-20 | [env] | hooks/hooks.json | matcher semantics "
                 "| pinned by the harness |")
    LIVE_EARLY = "| 2026-12-18 | [runtime] | scripts/x.py | boom early | fixed x |"
    LIVE_LATE = "| 2026-12-19 | [runtime] | scripts/y.py | boom late | fixed y |"

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.pk = self.root / ".agents" / "project_knowledge"
        (self.pk / "archive").mkdir(parents=True)
        self.obs_file = self.pk / "observations.md"
        self._write(self.pk / "archive" / "observations_202611.md",
                    [self.A11_LATE, self.A11_EARLY])
        self._write(self.pk / "archive" / "observations_202612.md",
                    [self.A12_FIRST])
        self._write(self.obs_file,
                    [self.LIVE_MOST, self.LIVE_EARLY, self.LIVE_LATE])

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write(self, path: Path, rows: list) -> None:
        path.write_text(self.HEADER + "".join(r + "\n" for r in rows),
                        encoding="utf-8")

    def _backfill(self, *extra):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            rc = main(["--backfill", "--obs-file", str(self.obs_file), *extra])
        return rc, buf.getvalue()

    def _snapshot(self):
        return {p: p.read_bytes() for p in sorted(self.root.rglob("*"))
                if p.is_file()}

    def test_the_dry_run_is_strictly_read_only(self):
        before = self._snapshot()
        rc, out = self._backfill()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self._snapshot(), before,
                         "dry-run wrote, removed or replaced a file")
        self.assertFalse(list(self.root.rglob("*.lock")),
                         "dry-run took a lock")
        self.assertFalse(list(self.root.rglob("*.tmp")),
                         "dry-run left a temp file")

    def test_the_dry_run_reports_the_full_plan(self):
        rc, out = self._backfill()
        self.assertEqual(rc, 0, out)
        # the ordering rule, documented in the output
        self.assertIn("Ordering rule", out)
        # per-file row counts and the file names
        self.assertIn("observations_202611.md", out)
        self.assertIn("2 data row(s)", out)
        self.assertIn("observations_202612.md", out)
        self.assertIn("1 data row(s)", out)
        self.assertIn("3 data row(s)", out)
        # first and last id per file — the 202611 file lists 11-19 BEFORE
        # 11-03, and the date order decides: early takes OBS-0001. The
        # dry-run prints the first and last id per file (the packet's ask);
        # the intermediate ids surface only in the applied rows.
        for token in ("OBS-0001", "OBS-0002", "OBS-0003",
                      "OBS-0004", "OBS-0006"):
            self.assertIn(token, out)
        self.assertIn("first id OBS-0004, last id OBS-0006", out)
        # the number the next new record will get
        self.assertIn("next new record", out)
        self.assertIn("OBS-0007", out)

    def test_the_apply_assigns_ids_in_the_documented_order(self):
        rc, out = self._backfill("--apply")
        self.assertEqual(rc, 0, out)
        a11 = (self.pk / "archive" / "observations_202611.md").read_text(
            encoding="utf-8")
        a12 = (self.pk / "archive" / "observations_202612.md").read_text(
            encoding="utf-8")
        live = self.obs_file.read_text(encoding="utf-8")

        def applied(base: str, token: str) -> str:
            return base[: base.rfind("|")].rstrip() + f" {token} |"

        self.assertIn(applied(self.A11_EARLY, "[OBS-0001]"), a11)
        self.assertIn(applied(self.A11_LATE, "[OBS-0002]"), a11)
        self.assertIn(applied(self.A12_FIRST, "[OBS-0003]"), a12)
        self.assertIn(applied(self.LIVE_EARLY, "[OBS-0004]"), live)
        self.assertIn(applied(self.LIVE_LATE, "[OBS-0005]"), live)
        self.assertIn(applied(self.LIVE_MOST, "[OBS-0006]"), live)
        # five columns everywhere; every applied row is its pre-backfill
        # row plus the id token — nothing else in the files changed
        for text in (a11, a12, live):
            for ln in _data_rows(text):
                self.assertEqual(len(re.split(r"(?<!\\)\|", ln)), 7)
        stripped = {
            _TRAILING_ID_RE.sub("", ln)
            for text in (a11, a12, live)
            for ln in _data_rows(text)
        }
        self.assertEqual(
            stripped,
            {self.A11_LATE, self.A11_EARLY, self.A12_FIRST,
             self.LIVE_MOST, self.LIVE_EARLY, self.LIVE_LATE},
            "apply changed row content beyond the id token",
        )
        self.assertIn("| Date | Category |", live, "the header stays")

    def test_the_apply_is_idempotent(self):
        rc, out = self._backfill("--apply")
        self.assertEqual(rc, 0, out)
        after_first = self._snapshot()
        rc, out = self._backfill("--apply")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self._snapshot(), after_first,
                         "the second apply changed bytes")

    def test_apply_keeps_the_ids_rows_already_carry(self):
        content = self.obs_file.read_text(encoding="utf-8")
        content += ("| 2026-12-21 | [runtime] | scripts/z.py | already "
                    "| ided [OBS-0050] |\n")
        self.obs_file.write_text(content, encoding="utf-8")
        rc, out = self._backfill("--apply")
        self.assertEqual(rc, 0, out)
        live = self.obs_file.read_text(encoding="utf-8")
        z_row = next(ln for ln in live.splitlines() if "already" in ln)
        self.assertIn("[OBS-0050]", z_row)
        self.assertEqual(_ids_in(live).count(50), 1,
                         "an existing id was re-assigned or duplicated")
        # the fresh ids continue the ONE global sequence: it starts at
        # 1 + the max over every source (1 + 50 = 51), the archives are
        # planned first (202611 takes 0051-0052, 202612 takes 0053), and
        # the live rows follow in date order (0054-0056); the ided row
        # keeps 0050
        x_row = next(ln for ln in live.splitlines() if "boom early" in ln)
        y_row = next(ln for ln in live.splitlines() if "boom late" in ln)
        m_row = next(ln for ln in live.splitlines() if "matcher" in ln)
        self.assertIn("[OBS-0054]", x_row)
        self.assertIn("[OBS-0055]", y_row)
        self.assertIn("[OBS-0056]", m_row)

    def test_apply_skips_non_data_lines(self):
        content = self.obs_file.read_text(encoding="utf-8")
        content += "| a note-like line | x |\n"
        self.obs_file.write_text(content, encoding="utf-8")
        rc, out = self._backfill("--apply")
        self.assertEqual(rc, 0, out)
        self.assertIn("| a note-like line | x |",
                      self.obs_file.read_text(encoding="utf-8"),
                      "a non-data pipe line was touched")

    def test_apply_on_a_missing_live_file_fails_loud(self):
        missing = self.pk / "absent.md"
        with contextlib.redirect_stdout(io.StringIO()):
            rc = main(["--backfill", "--obs-file", str(missing), "--apply"])
        self.assertEqual(rc, 1)
        self.assertFalse(missing.exists(), "a failed apply creates nothing")

    def test_after_apply_the_next_record_takes_the_announced_number(self):
        rc, out = self._backfill("--apply")
        self.assertEqual(rc, 0, out)
        self.assertEqual(main([
            "--category", "runtime",
            "--path", "src/app.py",
            "--issue", "fresh after backfill",
            "--solution", "fresh fix",
            "--obs-file", str(self.obs_file),
        ]), 0)
        rows = _data_rows(self.obs_file.read_text(encoding="utf-8"))
        self.assertIn("[OBS-0007]", rows[-1])


if __name__ == "__main__":
    unittest.main()
