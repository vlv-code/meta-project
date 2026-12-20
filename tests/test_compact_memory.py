"""
Unit tests for scripts/compact_memory.py (Context Rot Shield & Memory Compactor).
Verifies observation table rotation, task completion archiving, dry-run mode, and archive file creation.
"""

import ast
import contextlib
from datetime import datetime
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from typing import List

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

try:
    import compact_memory
except ImportError:
    compact_memory = None

try:  # the ledger's other reader: compaction must agree with it on what a task is
    import triage_incident
except ImportError:
    triage_incident = None


SAMPLE_OBSERVATIONS = """# Agent Observations Base

Cumulative registry of findings.

---

| Date | Category | Component / Path | Observation / Issue | Solution / Workaround |
| :--- | :--- | :--- | :--- | :--- |
| 2026-11-01 | [init] | comp1 | issue 1 | fix 1 |
| 2026-11-02 | [env] | comp2 | issue 2 | fix 2 |
| 2026-11-03 | [ci] | comp3 | issue 3 | fix 3 |
| 2026-11-04 | [code] | comp4 | issue 4 | fix 4 |
| 2026-11-05 | [theme] | comp5 | issue 5 | fix 5 |
| 2026-11-06 | [boundaries] | comp6 | issue 6 | fix 6 |
"""

SAMPLE_TASKS = """# Current and Active Project Tasks

## Active Objective
- Task: Test task objective

## Execution Plan and Checklist
- [x] [agent-meta @ 2026-11-01 10:00] Step 1: Alpha completed
- [x] [agent-meta @ 2026-11-02 10:00] Step 2: Beta completed
- [x] [agent-meta @ 2026-11-03 10:00] Step 3: Gamma completed
- [x] [agent-meta @ 2026-11-04 10:00] Step 4: Delta completed
- [ ] [agent-meta @ 2026-11-05 10:00] Step 5: Epsilon in progress
- [ ] [agent-meta @ 2026-11-06 10:00] Step 6: Zeta pending

## Delegated Subtasks
- None
"""


class TestCompactObservations(unittest.TestCase):
    """Test observation table compaction logic."""

    def setUp(self):
        if compact_memory is None:
            self.skipTest("compact_memory module not implemented yet")

    def test_no_compaction_below_threshold(self):
        compacted, primary, archive = compact_memory.compact_observations(
            SAMPLE_OBSERVATIONS, max_rows=10, keep_rows=5
        )
        self.assertFalse(compacted)
        self.assertEqual(primary, SAMPLE_OBSERVATIONS)
        self.assertEqual(archive, "")

    def test_compaction_above_threshold(self):
        compacted, primary, archive = compact_memory.compact_observations(
            SAMPLE_OBSERVATIONS, max_rows=4, keep_rows=2
        )
        self.assertTrue(compacted)
        # Should keep table header + 2 newest rows (rows 5 and 6)
        self.assertIn("comp5", primary)
        self.assertIn("comp6", primary)
        self.assertNotIn("comp1", primary)
        self.assertNotIn("comp2", primary)

        # Archive chunk should contain older rows
        self.assertIn("comp1", archive)
        self.assertIn("comp2", archive)
        self.assertIn("comp3", archive)
        self.assertIn("comp4", archive)

    def test_pinned_observations_never_archived(self):
        sample_pinned = """# Agent Observations Base

| Date | Category | Component / Path | Observation / Issue | Solution / Workaround |
| :--- | :--- | :--- | :--- | :--- |
| 2026-11-01 | [env][pin] | comp1 | permanent invariant 1 | fix 1 |
| 2026-11-02 | [pin] | comp2 | permanent invariant 2 | fix 2 |
| 2026-11-03 | [ci] | comp3 | issue 3 | fix 3 |
| 2026-11-04 | [code] | comp4 | issue 4 | fix 4 |
| 2026-11-05 | [theme] | comp5 | issue 5 | fix 5 |
| 2026-11-06 | [boundaries] | comp6 | issue 6 | fix 6 |
"""
        compacted, primary, archive = compact_memory.compact_observations(
            sample_pinned, max_rows=4, keep_rows=2
        )
        self.assertTrue(compacted)
        # Pinned rows (comp1, comp2) MUST remain in primary
        self.assertIn("comp1", primary)
        self.assertIn("comp2", primary)
        self.assertIn("permanent invariant 1", primary)
        self.assertIn("permanent invariant 2", primary)

        # Newest rows (comp5, comp6) must also remain in primary
        self.assertIn("comp5", primary)
        self.assertIn("comp6", primary)

        # Older unpinned rows (comp3, comp4) must be moved to archive
        self.assertNotIn("comp3", primary)
        self.assertNotIn("comp4", primary)
        self.assertIn("comp3", archive)
        self.assertIn("comp4", archive)

        # Pinned rows MUST NOT be in archive
        self.assertNotIn("permanent invariant 1", archive)
        self.assertNotIn("permanent invariant 2", archive)

    def test_compaction_with_duplicate_rows(self):
        """Verify that duplicate rows are handled predictably without id()-based identity corruption."""
        sample_dups = """# Agent Observations Base

| Date | Category | Component / Path | Observation / Issue | Solution / Workaround |
| :--- | :--- | :--- | :--- | :--- |
| 2026-11-01 | [ci] | comp1 | identical issue | identical fix |
| 2026-11-02 | [ci] | comp1 | identical issue | identical fix |
| 2026-11-03 | [ci] | comp1 | identical issue | identical fix |
| 2026-11-04 | [ci] | comp1 | identical issue | identical fix |
| 2026-11-05 | [ci] | comp1 | identical issue | identical fix |
"""
        compacted, primary, archive = compact_memory.compact_observations(
            sample_dups, max_rows=3, keep_rows=2
        )
        self.assertTrue(compacted)
        # Should keep newest 2 rows
        primary_rows = [line for line in primary.splitlines() if line.startswith("| 2026-")]
        self.assertEqual(len(primary_rows), 2)
        archive_rows = [line for line in archive.splitlines() if line.startswith("| 2026-")]
        self.assertEqual(len(archive_rows), 3)



class TestCompactTasks(unittest.TestCase):
    """Test task checklist compaction logic."""

    def setUp(self):
        if compact_memory is None:
            self.skipTest("compact_memory module not implemented yet")

    def test_no_compaction_below_threshold(self):
        compacted, primary, archive = compact_memory.compact_tasks(
            SAMPLE_TASKS, max_completed=10, keep_completed=2
        )
        self.assertFalse(compacted)
        self.assertEqual(primary, SAMPLE_TASKS)
        self.assertEqual(archive, "")

    def test_compaction_above_threshold(self):
        compacted, primary, archive = compact_memory.compact_tasks(
            SAMPLE_TASKS, max_completed=3, keep_completed=1
        )
        self.assertTrue(compacted)
        # Pending tasks must remain intact
        self.assertIn("Step 5: Epsilon in progress", primary)
        self.assertIn("Step 6: Zeta pending", primary)

        # Only newest completed step (Step 4) should remain in primary
        self.assertIn("Step 4: Delta completed", primary)
        self.assertNotIn("Step 1: Alpha completed", primary)
        self.assertNotIn("Step 2: Beta completed", primary)

        # Archive chunk must contain older completed steps
        self.assertIn("Step 1: Alpha completed", archive)
        self.assertIn("Step 2: Beta completed", archive)
        self.assertIn("Step 3: Gamma completed", archive)

    def test_compact_tasks_note_deduplication_and_idempotence(self):
        """Existing tasks archive NOTE (or multiple duplicates) is collapsed to exactly 1 block,
        and repeated compaction is idempotent without accumulating notices."""
        # Case A: Input already has multiple duplicate NOTE blocks, below rotation threshold.
        sample_with_dups = """# Current and Active Project Tasks

## Execution Plan and Checklist
> [!NOTE]
> Earlier completed tasks archived in `.agents/project_knowledge/archive/tasks_archive.md`.

> [!NOTE]
> Earlier completed tasks archived in `.agents/project_knowledge/archive/tasks_archive.md`.

> [!NOTE]
> Earlier completed tasks archived in `.agents/project_knowledge/archive/tasks_archive.md`.

- [x] [agent-meta @ 2026-11-01 10:00] Step 1: Alpha completed
- [ ] [agent-meta @ 2026-11-02 10:00] Step 2: Beta pending
"""
        compacted, primary, archive = compact_memory.compact_tasks(
            sample_with_dups, max_completed=5, keep_completed=2
        )
        self.assertTrue(compacted, "Should return changed=True when collapsing duplicate notes")
        self.assertEqual(archive, "", "No archive rows should be generated when no tasks are rotated")
        self.assertEqual(primary.count("> [!NOTE]"), 1, "Duplicate notes must collapse to exactly 1")
        self.assertEqual(
            primary.count("Earlier completed tasks archived in `.agents/project_knowledge/archive/tasks_archive.md`."),
            1,
        )

        # Case B: Input has 1 NOTE block, rotation triggers.
        # Repeated compaction must keep exactly 1 NOTE block (no duplication).
        content_with_single_note = primary + (
            "- [x] [agent-meta @ 2026-11-03 10:00] Step 3: Gamma completed\n"
            "- [x] [agent-meta @ 2026-11-04 10:00] Step 4: Delta completed\n"
            "- [x] [agent-meta @ 2026-11-05 10:00] Step 5: Epsilon completed\n"
        )
        compacted2, primary2, archive2 = compact_memory.compact_tasks(
            content_with_single_note, max_completed=3, keep_completed=1
        )
        self.assertTrue(compacted2)
        self.assertEqual(primary2.count("> [!NOTE]"), 1, "Rotation must not duplicate existing NOTE block")
        self.assertEqual(
            primary2.count("Earlier completed tasks archived in `.agents/project_knowledge/archive/tasks_archive.md`."),
            1,
        )
        self.assertIn("Step 1: Alpha completed", archive2)

        # Idempotence: running compaction on primary2 without new tasks does not alter it
        compacted3, primary3, archive3 = compact_memory.compact_tasks(
            primary2, max_completed=3, keep_completed=1
        )
        self.assertFalse(compacted3)
        self.assertEqual(primary3, primary2)
        self.assertEqual(archive3, "")

    def test_compact_tasks_preserves_all_rotated_rows(self):
        """All rotated completed tasks must be preserved in archive_chunk without data loss."""
        tasks = ["# Current and Active Project Tasks", "", "## Execution Plan and Checklist"]
        for i in range(1, 11):
            tasks.append(f"- [x] [agent @ 2026-11-{i:02d} 10:00] Step {i}: Task {i} completed")
        tasks.append("- [ ] [agent @ 2026-11-11 10:00] Step 11: Task 11 pending")
        content = "\n".join(tasks) + "\n"

        compacted, primary, archive = compact_memory.compact_tasks(
            content, max_completed=4, keep_completed=2
        )
        self.assertTrue(compacted)
        # 10 completed, keep 2 -> 8 rotated (Steps 1..8)
        archive_lines = [ln for ln in archive.splitlines() if ln.strip()]
        self.assertEqual(len(archive_lines), 8)
        for i in range(1, 9):
            self.assertIn(f"Step {i}: Task {i} completed", archive)
            self.assertNotIn(f"Step {i}: Task {i} completed", primary)
        # Kept steps (9 and 10) in primary, not in archive
        for i in range(9, 11):
            self.assertIn(f"Step {i}: Task {i} completed", primary)
            self.assertNotIn(f"Step {i}: Task {i} completed", archive)
        self.assertIn("Step 11: Task 11 pending", primary)

    def test_compact_tasks_guards_checkpoints_and_probes(self):
        """Active checkpoints `- [>]` and probes `- [?] PROBE` (including nested rows) are guarded from rotation."""
        content = (
            "# Current and Active Project Tasks\n\n"
            "## Execution Plan and Checklist\n"
            "- [x] [agent @ 2026-11-01 10:00] Step 1: Base completed\n"
            "- [x] [agent @ 2026-11-02 10:00] Step 2: Base completed\n"
            "- [x] [agent @ 2026-11-03 10:00] Step 3: Base completed\n"
            "- [>] [agent @ 2026-11-04 10:00] Step 4: Active checkpoint\n"
            "  - goal: refactor\n"
            "  - done:\n"
            "    - [x] checkpoint sub-task 1\n"
            "    - [x] checkpoint sub-task 2\n"
            "  - next: step 5\n"
            "- [?] PROBE [agent @ 2026-11-05 10:00] Investigate cache invalidation\n"
            "  - hypothesis: TTL expired too early\n"
            "  - evidence:\n"
            "    - [x] probe verification in log.txt\n"
            "  - verdict: CONFIRMED\n"
            "- [x] [agent @ 2026-11-06 10:00] Step 6: Base completed\n"
            "- [ ] [agent @ 2026-11-07 10:00] Step 7: Pending\n"
        )
        compacted, primary, archive = compact_memory.compact_tasks(
            content, max_completed=2, keep_completed=1
        )
        self.assertTrue(compacted)
        # Checkpoint block must survive byte-identical in primary
        self.assertIn("- [>] [agent @ 2026-11-04 10:00] Step 4: Active checkpoint", primary)
        self.assertIn("- [x] checkpoint sub-task 1", primary)
        self.assertIn("- [x] checkpoint sub-task 2", primary)
        self.assertNotIn("checkpoint sub-task 1", archive)
        self.assertNotIn("checkpoint sub-task 2", archive)

        # Probe block must survive byte-identical in primary
        self.assertIn("- [?] PROBE [agent @ 2026-11-05 10:00] Investigate cache invalidation", primary)
        self.assertIn("- [x] probe verification in log.txt", primary)
        self.assertNotIn("Investigate cache invalidation", archive)
        self.assertNotIn("probe verification in log.txt", archive)

        # Plain completed tasks (Steps 1, 2, 3) rotated into archive
        self.assertIn("Step 1: Base completed", archive)
        self.assertIn("Step 2: Base completed", archive)
        self.assertIn("Step 3: Base completed", archive)
        self.assertNotIn("Step 1: Base completed", primary)
        # Newest plain completed task (Step 6) retained in primary
        self.assertIn("Step 6: Base completed", primary)
        self.assertNotIn("Step 6: Base completed", archive)


def _closed_block(number: int, day: int) -> List[str]:
    """A closed step row with the checkpoint block `record_step --close`
    leaves under it; every line names its step, so a line is never shared
    by two blocks."""
    return [
        f"- [x] [agent-a @ 2026-11-{day:02d} 10:00] Step {number}: closed step {number}",
        f"  - goal: deliver step {number}",
        f"  - decided: approach of step {number} approved",
        f"  - done: RED and GREEN of step {number}",
        f"    - [x] RED test of step {number} confirmed",
        f"    - [x] GREEN battery for step {number}",
        f"  - open: nothing left in step {number}",
        f"  - next: hand over step {number} — executor: agent-b",
    ]


class TestCompactTasksByBlock(unittest.TestCase):
    """A task is a row TOGETHER with its indented sub-lines. Rotation moves
    whole blocks: a row never leaves its checkpoint behind, a block is never
    split, and a sub-line is never counted as a task of its own (found
    2026-12-10: a real run on the live ledger would have rotated 60 rows and
    left 157 of their checkpoint lines orphaned)."""

    HEADER = [
        "# Current and Active Project Tasks",
        "",
        "## Team Task Management Rules",
        "1. **Epistemic Triage:** record probes and fixes like this:",
        "   ```markdown",
        "   - [?] PROBE: [agent-a @ 2026-11-01 09:00] Hypothesis + discriminator",
        "   - [x] PROBE: [agent-a @ 2026-11-01 09:30] evidence: log.txt",
        "   - [ ] FIX: [agent-a @ 2026-11-01 10:00] Verified fix target",
        "   ```",
        "",
        "## Execution Plan and Checklist",
    ]
    FOOTER = [
        "",
        "## Delegated Subtasks and Blockers",
        "- `[agent-a -> agent-b @ 2026-11-01 11:00]`: a delegated item",
        "  continued on a second line",
        "- None else",
    ]
    NOTICE = compact_memory.TASKS_ARCHIVE_NOTICE.splitlines() if compact_memory else []

    def setUp(self):
        if compact_memory is None:
            self.skipTest("compact_memory module not implemented yet")

    def _file(self, *blocks: List[str]) -> str:
        return "\n".join(self.HEADER + [line for b in blocks for line in b] + self.FOOTER) + "\n"

    def _assert_moved(self, block: List[str], archive: str, primary: str) -> None:
        for line in block:
            if not line:
                continue  # the empty string is "in" every text
            self.assertIn(line, archive, f"block line must travel to the archive: {line!r}")
            self.assertNotIn(line, primary, f"block line must not stay behind: {line!r}")

    def _assert_kept(self, block: List[str], archive: str, primary: str) -> None:
        for line in block:
            if not line:
                continue
            self.assertIn(line, primary, f"block line must stay in the ledger: {line!r}")
            self.assertNotIn(line, archive, f"block line must not be archived: {line!r}")

    def test_a_closed_row_leaves_together_with_its_block(self) -> None:
        old, kept = _closed_block(1, 1), _closed_block(2, 2)

        compacted, primary, archive = compact_memory.compact_tasks(
            self._file(old, kept), max_completed=1, keep_completed=1
        )

        self.assertTrue(compacted)
        self._assert_moved(old, archive, primary)
        self._assert_kept(kept, archive, primary)

    def test_sub_lines_are_never_counted_as_tasks(self) -> None:
        # Two closed rows carry four closed sub-items between them: six lines
        # read `- [x]`, but the ledger holds two tasks.
        content = self._file(_closed_block(1, 1), _closed_block(2, 2))

        result = compact_memory.compact_tasks(content, max_completed=4, keep_completed=1)

        self.assertEqual(result, (False, content, ""))

    def test_the_fenced_example_in_the_rules_is_not_a_task(self) -> None:
        block = _closed_block(1, 1)

        compacted, primary, archive = compact_memory.compact_tasks(
            self._file(block), max_completed=0, keep_completed=0
        )

        self.assertTrue(compacted)
        self._assert_moved(block, archive, primary)
        for line in self.HEADER:
            self.assertIn(line, primary, f"the rules section must stay: {line!r}")

    def test_an_indented_row_under_a_plain_bullet_is_not_a_task(self) -> None:
        # Sub-items of a bullet that is no task row (a delegated item) are no
        # tasks: a row starts at column 0.
        delegated = [
            "## Delegated Subtasks and Blockers",
            "- `[agent-a -> agent-b @ 2026-11-01 11:00]`: a delegated item",
            "  - [x] closed sub-item of the delegated item",
            "  - [ ] open sub-item of the delegated item",
        ]
        block = _closed_block(1, 1)
        content = "\n".join(self.HEADER + block + [""] + delegated) + "\n"

        compacted, primary, archive = compact_memory.compact_tasks(
            content, max_completed=0, keep_completed=0
        )

        self.assertTrue(compacted)
        self._assert_moved(block, archive, primary)
        for line in delegated:
            self.assertIn(line, primary, f"the delegated section must stay: {line!r}")

    def test_a_row_quoted_in_a_column_zero_fence_is_not_a_task(self) -> None:
        # A ledger may quote a row inside a code block that starts at column 0.
        quoted = [
            "## Execution Plan and Checklist",
            "",
            "```markdown",
            "- [x] [agent-a @ 2026-11-01 09:00] Step 9: a quoted row, not a task",
            "  - goal: quoted checkpoint of the example",
            "```",
            "",
        ]
        block = _closed_block(1, 1)
        content = "\n".join(self.HEADER[:2] + quoted + block + self.FOOTER) + "\n"

        compacted, primary, archive = compact_memory.compact_tasks(
            content, max_completed=0, keep_completed=0
        )

        self.assertTrue(compacted)
        self._assert_moved(block, archive, primary)
        for line in quoted:
            self.assertIn(line, primary, f"the quoted example must stay: {line!r}")

    def test_the_archive_notice_goes_before_the_first_real_row(self) -> None:
        compacted, primary, _ = compact_memory.compact_tasks(
            self._file(_closed_block(1, 1), _closed_block(2, 2)),
            max_completed=1,
            keep_completed=1,
        )

        self.assertTrue(compacted)
        lines = primary.splitlines()
        notice = lines.index("> [!NOTE]")
        fence_open = lines.index("   ```markdown")
        fence_close = lines.index("   ```", fence_open + 1)
        self.assertLess(fence_close, notice, "the notice must not land inside the rules fence")
        after_notice = [line for line in lines[notice + len(self.NOTICE) :] if line.strip()]
        self.assertTrue(
            after_notice[0].startswith("- [x]"),
            "the notice must stand right before the first task row",
        )

    def test_rotation_keeps_file_order_and_the_rest_of_the_file(self) -> None:
        first, second, third, fourth = (_closed_block(n, n) for n in (1, 2, 3, 4))

        compacted, primary, archive = compact_memory.compact_tasks(
            self._file(first, second, third, fourth), max_completed=3, keep_completed=2
        )

        self.assertTrue(compacted)
        self.assertEqual(archive, "\n".join(first + [""] + second) + "\n")
        # The notice is the two-line block plus the blank line after it.
        expected = self.HEADER + self.NOTICE + [""] + third + fourth + self.FOOTER
        self.assertEqual(primary, "\n".join(expected) + "\n")

    def test_a_blank_line_inside_a_block_does_not_end_it(self) -> None:
        split_block = [
            "- [x] [agent-a @ 2026-11-01 10:00] Step 1: closed step 1",
            "",
            "  - goal: deliver step 1",
            "  - next: hand over step 1 — executor: agent-b",
        ]

        compacted, primary, archive = compact_memory.compact_tasks(
            self._file(split_block, _closed_block(2, 2)), max_completed=1, keep_completed=1
        )

        self.assertTrue(compacted)
        self._assert_moved(split_block, archive, primary)

    def test_removing_a_block_between_blank_lines_leaves_one_blank_line(self) -> None:
        first, second, third = (_closed_block(n, n) for n in (1, 2, 3))
        spaced = [""] + first + [""] + second + [""] + third
        content = "\n".join(self.HEADER + spaced + self.FOOTER) + "\n"

        # Three closed blocks, two may stay: the oldest one rotates.
        compacted, primary, _ = compact_memory.compact_tasks(
            content, max_completed=2, keep_completed=2
        )

        self.assertTrue(compacted)
        self.assertNotIn("step 1", primary)
        kept_from_heading = primary.split("## Execution Plan and Checklist\n", 1)[1]
        self.assertEqual(
            kept_from_heading,
            "\n".join([""] + self.NOTICE + [""] + second + [""] + third + self.FOOTER) + "\n",
        )
        again = compact_memory.compact_tasks(primary, max_completed=2, keep_completed=2)
        self.assertEqual(again, (False, primary, ""))

    def test_an_open_checkpoint_stays_with_its_closed_sub_items(self) -> None:
        # The guard of the in-flight rows, read through the block model: an
        # open row is never a unit, whatever its sub-items say.
        active = [
            "- [>] [agent-a @ 2026-11-03 10:00] Step 3: active checkpoint",
            "  - done: sub-item of the active step 3",
            "    - [x] closed sub-item of the active step 3",
            "  - next: finish — executor: agent-a",
        ]

        compacted, primary, archive = compact_memory.compact_tasks(
            self._file(_closed_block(1, 1), active, _closed_block(2, 2)),
            max_completed=1,
            keep_completed=0,
        )

        self.assertTrue(compacted)
        self._assert_kept(active, archive, primary)

    def test_a_closed_row_holding_an_active_nested_row_is_never_rotated(self) -> None:
        # Active work under a closed row: the block stays, and it is no
        # completed task, so it cannot keep the ledger above the threshold.
        holding = [
            "- [x] [agent-a @ 2026-11-03 10:00] Step 3: closed row, active work under it",
            "  - next: finish — executor: agent-a",
            "  - [>] [agent-a @ 2026-11-03 11:00] nested checkpoint of step 3",
            "    - goal: deliver the rest of step 3",
        ]
        first = _closed_block(1, 1)

        compacted, primary, archive = compact_memory.compact_tasks(
            self._file(holding, first, _closed_block(2, 2)), max_completed=1, keep_completed=0
        )

        self.assertTrue(compacted)
        self._assert_kept(holding, archive, primary)
        self.assertIn(first[0], archive)
        alone = self._file(holding)
        self.assertEqual(
            compact_memory.compact_tasks(alone, max_completed=0, keep_completed=0),
            (False, alone, ""),
        )

    def test_block_spans_agree_with_the_triage_parser(self) -> None:
        # One definition of a task for every tool that reads the ledger.
        if triage_incident is None:
            self.skipTest("triage_incident module not available")
        guarded = [
            "- [>] [agent-a @ 2026-11-04 10:00] Step 4: Active checkpoint",
            "  - goal: refactor",
            "  - done:",
            "    - [x] checkpoint sub-task 1",
            "",
            "  - open: after a blank line, still the same block",
            "- [?] PROBE [agent-a @ 2026-11-05 10:00] Investigate cache invalidation",
            "  - hypothesis: TTL expired too early",
            "  - evidence:",
            "    - [x] probe verification in log.txt",
        ]
        content = self._file(_closed_block(1, 1), guarded, _closed_block(2, 2))

        mine = [
            (start, end, status)
            for start, end, status in compact_memory._task_block_spans(content.splitlines())
        ]
        theirs = [
            (block["start"], block["end"], block["status_char"])
            for block in triage_incident._parse_task_blocks(content)
        ]

        self.assertEqual([status for _, _, status in mine], ["x", ">", "?", "x"])
        self.assertEqual(mine, theirs)

    def test_cli_apply_moves_whole_blocks_into_the_archive(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            tasks_file = root / "tasks.md"
            tasks_file.write_text(
                self._file(_closed_block(1, 1), _closed_block(2, 2)), encoding="utf-8"
            )
            archive_dir = root / "archive"
            out = io.StringIO()

            with contextlib.redirect_stdout(out):
                code = compact_memory.main(
                    [
                        "--tasks", str(tasks_file),
                        "--observations", str(root / "absent.md"),
                        "--archive-dir", str(archive_dir),
                        "--max-completed-tasks", "1",
                        "--keep-completed-tasks", "1",
                    ]
                )

            self.assertEqual(code, 0, out.getvalue())
            archived = (archive_dir / "tasks_archive.md").read_text(encoding="utf-8")
            live = tasks_file.read_text(encoding="utf-8")
            self._assert_moved(_closed_block(1, 1), archived, live)
            self._assert_kept(_closed_block(2, 2), archived, live)


DISPATCHER = "acme/app::zcode::zc-main::agent-intake-dispatcher"


def _inflight_block(number: int, day: int) -> List[str]:
    """An in-flight step row with the checkpoint `record_step --open` leaves
    under it."""
    return [
        f"- [>] [agent-a @ 2026-11-{day:02d} 10:00] Step {number}: in-flight step {number}",
        f"  - goal: deliver step {number}",
        "  - decided: n/a",
        f"  - done: RED of step {number}",
        f"  - open: the rest of step {number}",
        f"  - next: finish step {number} — executor: agent-b",
    ]


def _assignment(
    number: int, day: int, *, status: str = "x", tasks: tuple = ()
) -> List[str]:
    """An Assignment unit as `record_step` writes it: the marked row, its
    three lines and the task blocks standing under it."""
    closed = sum(1 for task_status, _ in tasks if task_status == "x")
    state = "closed" if status == "x" else "open"
    return [
        f"- [{status}] [{DISPATCHER} @ 2026-12-{day:02d} 09:00] "
        f"**Assignment {number}:** lane {number}",
        f"  - plan: docs/plans/lane-{number}.md",
        "  - mode: route",
        f"  - status: {state} — {closed} of {len(tasks)} tasks closed",
        *[
            line
            for task_status, task_number in tasks
            for line in (
                _closed_block(task_number, day)
                if task_status == "x"
                else _inflight_block(task_number, day)
            )
        ],
    ]


class TestCompactTasksByAssignment(unittest.TestCase):
    """Ledger stage 2 (2026-12-10): the unit of rotation is the Assignment —
    its row, its lines and every task under it — and the ledger keeps the
    newest three closed Assignments plus everything open. A row that predates
    the first Assignment stays what it was: in a ledger without any
    Assignment the count rule (10 / 5) is unchanged; once one exists the
    closed rows before it are older than every Assignment and leave."""

    HEADER = TestCompactTasksByBlock.HEADER
    FOOTER = TestCompactTasksByBlock.FOOTER
    NOTICE = TestCompactTasksByBlock.NOTICE
    _file = TestCompactTasksByBlock._file

    def setUp(self):
        if compact_memory is None:
            self.skipTest("compact_memory module not implemented yet")

    def _assert_moved(self, unit: List[str], archive: str, primary: str) -> None:
        # Unit level, not line level: `  - mode: route` is a line of every
        # Assignment, so lines alone cannot tell one unit from another.
        self.assertIn("\n".join(unit), archive, "the unit must reach the archive whole and in order")
        self.assertNotIn("\n".join(unit), primary, "the unit must not stay behind")

    def _assert_kept(self, unit: List[str], archive: str, primary: str) -> None:
        self.assertIn("\n".join(unit), primary, "the unit must stay in the ledger, whole and in order")
        self.assertNotIn("\n".join(unit), archive, "the unit must not be archived")

    def test_a_closed_assignment_leaves_as_one_unit_with_its_tasks(self) -> None:
        units = [
            _assignment(number, number, tasks=(("x", 10 + 2 * number), ("x", 11 + 2 * number)))
            for number in (1, 2, 3, 4)
        ]

        compacted, primary, archive = compact_memory.compact_tasks(self._file(*units))

        self.assertTrue(compacted)
        self._assert_moved(units[0], archive, primary)
        for kept in units[1:]:
            self._assert_kept(kept, archive, primary)

    def test_the_newest_three_closed_assignments_stay(self) -> None:
        units = [_assignment(number, number, tasks=(("x", 10 + number),)) for number in (1, 2, 3, 4, 5)]
        spaced = [line for unit in units[:-1] for line in unit + [""]] + units[-1]

        compacted, primary, archive = compact_memory.compact_tasks(self._file(spaced))

        self.assertTrue(compacted)
        for moved in units[:2]:
            self._assert_moved(moved, archive, primary)
        for kept in units[2:]:
            self._assert_kept(kept, archive, primary)

    def test_nothing_rotates_while_three_or_fewer_assignments_are_closed(self) -> None:
        content = self._file(*[_assignment(n, n, tasks=(("x", 10 + n),)) for n in (1, 2, 3)])

        self.assertEqual(compact_memory.compact_tasks(content), (False, content, ""))

    def test_an_open_assignment_stays_with_all_of_its_tasks(self) -> None:
        units = [
            _assignment(1, 1, tasks=(("x", 21),)),
            _assignment(2, 2, status=">", tasks=(("x", 22), (">", 23))),
            _assignment(3, 3, tasks=(("x", 24),)),
            _assignment(4, 4, tasks=(("x", 25),)),
            _assignment(5, 5, tasks=(("x", 26),)),
        ]

        compacted, primary, archive = compact_memory.compact_tasks(self._file(*units))

        self.assertTrue(compacted)
        self._assert_moved(units[0], archive, primary)
        for kept in units[1:]:
            self._assert_kept(kept, archive, primary)

    def test_a_closed_row_over_open_work_is_active_and_never_rotates(self) -> None:
        # A hand edit closed the Assignment row while a task under it is
        # still in flight: the unit is active work, whatever its row says.
        stale = _assignment(1, 1, tasks=((">", 31),))
        later = [_assignment(n, n, tasks=(("x", 30 + n),)) for n in (2, 3, 4)]
        content = self._file(stale, *later)

        self.assertEqual(compact_memory.compact_tasks(content), (False, content, ""))

        fifth = _assignment(5, 5, tasks=(("x", 36),))
        compacted, primary, archive = compact_memory.compact_tasks(self._file(stale, *later, fifth))

        self.assertTrue(compacted)
        self._assert_kept(stale, archive, primary)
        self._assert_moved(later[0], archive, primary)
        for kept in later[1:] + [fifth]:
            self._assert_kept(kept, archive, primary)

    def test_a_probe_under_a_closed_assignment_row_keeps_it(self) -> None:
        probing = _assignment(1, 1, tasks=(("x", 41),)) + [
            "- [?] PROBE: [agent-a @ 2026-12-01 11:00] DIAG-1: a hypothesis of lane 1"
        ]
        later = [_assignment(n, n, tasks=(("x", 40 + n),)) for n in (2, 3, 4, 5)]

        compacted, primary, archive = compact_memory.compact_tasks(self._file(probing, *later))

        self.assertTrue(compacted)
        self._assert_kept(probing, archive, primary)
        self._assert_moved(later[0], archive, primary)

    def test_an_open_assignment_with_only_closed_tasks_stays(self) -> None:
        # Nothing under it is in flight, but the dispatcher has not closed
        # the Assignment: its unit is open work.
        working = _assignment(1, 1, status=">", tasks=(("x", 91),))
        later = [_assignment(n, n + 1, tasks=(("x", 90 + n),)) for n in (2, 3, 4, 5)]

        compacted, primary, archive = compact_memory.compact_tasks(self._file(working, *later))

        self.assertTrue(compacted)
        self._assert_kept(working, archive, primary)
        self._assert_moved(later[0], archive, primary)  # the oldest closed one
        for kept in later[1:]:
            self._assert_kept(kept, archive, primary)

    def test_keep_assignments_zero_rotates_every_closed_assignment(self) -> None:
        units = [_assignment(n, n, tasks=(("x", 10 + n),)) for n in (1, 2)]

        compacted, primary, archive = compact_memory.compact_tasks(
            self._file(*units), keep_assignments=0
        )

        self.assertTrue(compacted)
        for moved in units:
            self._assert_moved(moved, archive, primary)

    def test_rows_before_the_first_assignment_leave_once_one_exists(self) -> None:
        older, latest = _closed_block(51, 1), _closed_block(52, 2)
        assignment = _assignment(1, 3, tasks=(("x", 53),))

        compacted, primary, archive = compact_memory.compact_tasks(
            self._file(older, latest, assignment)
        )

        self.assertTrue(compacted)
        self._assert_moved(older, archive, primary)
        self._assert_moved(latest, archive, primary)
        self._assert_kept(assignment, archive, primary)

    def test_open_rows_before_the_first_assignment_stay(self) -> None:
        older = _closed_block(61, 1)
        inflight = _inflight_block(62, 2)
        probe = [
            "- [?] PROBE: [agent-a @ 2026-11-03 11:00] DIAG-2: a guess from before Assignments",
            "  - hypothesis[1]: the guess",
            "  - evidence: none yet",
        ]
        assignment = _assignment(1, 4, tasks=(("x", 63),))

        compacted, primary, archive = compact_memory.compact_tasks(
            self._file(older, inflight, probe, assignment)
        )

        self.assertTrue(compacted)
        self._assert_moved(older, archive, primary)
        for kept in (inflight, probe, assignment):
            self._assert_kept(kept, archive, primary)

    def test_without_any_assignment_the_count_rule_is_unchanged(self) -> None:
        # Numbers that are no prefixes of each other: no line of one block
        # is a substring of another block's line.
        blocks = [_closed_block(number, number - 100) for number in range(101, 112)]

        compacted, primary, archive = compact_memory.compact_tasks(self._file(*blocks))

        self.assertTrue(compacted)
        for moved in blocks[:6]:
            self._assert_moved(moved, archive, primary)
        for kept in blocks[6:]:
            self._assert_kept(kept, archive, primary)

    def test_a_step_whose_title_merely_mentions_an_assignment_is_no_assignment(self) -> None:
        mention = _closed_block(71, 1)
        # A colon included: the marker is the bold `**Assignment N:**` right
        # after the stamp, not any "Assignment N:" inside a title.
        mention[0] = "- [x] [agent-a @ 2026-11-01 10:00] Step 71: part of Assignment 3: the engine"
        assignment = _assignment(1, 2, tasks=(("x", 72),))

        compacted, primary, archive = compact_memory.compact_tasks(self._file(mention, assignment))

        self.assertTrue(compacted, "the mention is a closed row from before the Assignment")
        self._assert_moved(mention, archive, primary)
        self._assert_kept(assignment, archive, primary)

    def test_the_marker_compaction_reads_is_the_one_record_step_writes(self) -> None:
        import record_step

        written = [
            record_step.build_assignment_row("x", DISPATCHER, "2026-12-09 09:00", 9, "lane nine"),
            "  - plan: n/a",
            "  - mode: route",
            "  - status: closed — 0 of 0 tasks closed",
        ]
        units = [_assignment(n, n) for n in (1, 2, 3)]

        compacted, primary, archive = compact_memory.compact_tasks(self._file(*units, written))

        self.assertTrue(compacted)
        self._assert_moved(units[0], archive, primary)
        self._assert_kept(written, archive, primary)

    def test_a_second_run_finds_nothing_to_rotate(self) -> None:
        units = [_assignment(n, n, tasks=(("x", 10 + n),)) for n in (1, 2, 3, 4)]

        compacted, primary, archive = compact_memory.compact_tasks(self._file(*units))

        self.assertTrue(compacted)
        self.assertEqual(compact_memory.compact_tasks(primary), (False, primary, ""))

    def test_rotated_units_reach_the_archive_whole_and_apart(self) -> None:
        units = [_assignment(n, n, tasks=(("x", 10 + n),)) for n in (1, 2, 3)]

        compacted, primary, archive = compact_memory.compact_tasks(
            self._file(*units), keep_assignments=1
        )

        self.assertTrue(compacted)
        self.assertEqual(archive, "\n".join(units[0] + [""] + units[1]) + "\n")
        self._assert_kept(units[2], archive, primary)

    def test_the_notice_stands_right_before_the_first_unit_that_stays(self) -> None:
        legacy_open = _inflight_block(81, 1)
        units = [_assignment(n, n + 1, tasks=(("x", 10 + n),)) for n in (1, 2, 3, 4)]

        compacted, primary, archive = compact_memory.compact_tasks(self._file(legacy_open, *units))

        self.assertTrue(compacted)
        self._assert_kept(legacy_open, archive, primary)
        # The notice keeps its trailing blank line; the first row after it
        # is the first unit that stays.
        lines = primary.splitlines()
        notice = lines.index(self.NOTICE[0])
        after_notice = [line for line in lines[notice + len(self.NOTICE) :] if line.strip()]
        self.assertEqual(after_notice[0], legacy_open[0])

    def test_cli_keep_assignments_reaches_the_engine(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            tasks_file = root / "tasks.md"
            units = [_assignment(n, n, tasks=(("x", 10 + n),)) for n in (1, 2, 3)]
            tasks_file.write_text(self._file(*units), encoding="utf-8")
            archive_dir = root / "archive"
            out = io.StringIO()

            with contextlib.redirect_stdout(out):
                code = compact_memory.main(
                    [
                        "--tasks", str(tasks_file),
                        "--observations", str(root / "absent.md"),
                        "--archive-dir", str(archive_dir),
                        "--keep-assignments", "1",
                    ]
                )

            self.assertEqual(code, 0, out.getvalue())
            archived = (archive_dir / "tasks_archive.md").read_text(encoding="utf-8")
            live = tasks_file.read_text(encoding="utf-8")
            self._assert_moved(units[0], archived, live)
            self._assert_moved(units[1], archived, live)
            self._assert_kept(units[2], archived, live)


class TestCompactMemoryCLI(unittest.TestCase):
    """Test compact_memory CLI interface and file handling."""

    def setUp(self):
        if compact_memory is None:
            self.skipTest("compact_memory module not implemented yet")
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        self.obs_file = self.root / "observations.md"
        self.obs_file.write_text(SAMPLE_OBSERVATIONS, encoding="utf-8")

        self.tasks_file = self.root / "tasks.md"
        self.tasks_file.write_text(SAMPLE_TASKS, encoding="utf-8")

        self.archive_dir = self.root / "archive"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_cli_dry_run_does_not_modify_files(self):
        code = compact_memory.main([
            "--observations", str(self.obs_file),
            "--tasks", str(self.tasks_file),
            "--archive-dir", str(self.archive_dir),
            "--max-observations", "4",
            "--keep-observations", "2",
            "--dry-run"
        ])
        self.assertEqual(code, 0)
        self.assertEqual(self.obs_file.read_text(encoding="utf-8"), SAMPLE_OBSERVATIONS)
        self.assertFalse(self.archive_dir.exists())

    def test_cli_live_run_modifies_files_and_creates_archive(self):
        code = compact_memory.main([
            "--observations", str(self.obs_file),
            "--tasks", str(self.tasks_file),
            "--archive-dir", str(self.archive_dir),
            "--max-observations", "4",
            "--keep-observations", "2",
            "--max-completed-tasks", "3",
            "--keep-completed-tasks", "1"
        ])
        self.assertEqual(code, 0)
        self.assertTrue(self.archive_dir.is_dir())

        # Check archive files exist
        archive_files = list(self.archive_dir.glob("*.md"))
        self.assertGreaterEqual(len(archive_files), 1)

        # Primary observations file must be updated
        new_obs = self.obs_file.read_text(encoding="utf-8")
        self.assertIn("comp6", new_obs)
        self.assertNotIn("comp1", new_obs)

    @unittest.skipUnless(os.linesep == "\r\n", "text-mode CRLF translation exists only on Windows")
    def test_apply_run_keeps_lf_line_endings(self):
        """Knowledge slices are LF by contract (`.gitattributes`, eol=lf). An
        apply-mode run on Windows used to rewrite the live files with CRLF
        (observed 2026-11-30 on tasks.md after an out-of-band compaction)."""
        code = compact_memory.main([
            "--observations", str(self.obs_file),
            "--tasks", str(self.tasks_file),
            "--archive-dir", str(self.archive_dir),
            "--max-observations", "4",
            "--keep-observations", "2",
            "--max-completed-tasks", "3",
            "--keep-completed-tasks", "1"
        ])
        self.assertEqual(code, 0)
        written = [self.obs_file, self.tasks_file, *sorted(self.archive_dir.glob("*.md"))]
        self.assertEqual(len(written), 4, "both primary files and both archives must be rewritten")
        for path in written:
            self.assertNotIn(b"\r\n", path.read_bytes(), f"{path.name} must keep LF line endings")

    def test_compaction_preserves_rows_with_date_and_dash_substrings(self):
        """Verify that rows containing 'Date' or '---' in text are not discarded when appending to existing archive."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            obs_file = tmp_path / "observations.md"
            archive_dir = tmp_path / "archive"
            archive_dir.mkdir(parents=True, exist_ok=True)

            current_month = datetime.now().strftime("%Y%m")
            archive_file = archive_dir / f"observations_{current_month}.md"
            archive_file.write_text(
                f"# Archived Observations ({current_month})\n\n---\n\n"
                "| Date | Category | Component | Issue | Solution |\n"
                "|---|---|---|---|---|\n"
                "| 2026-11-01 | [ci] | ci.yml | Existing item | Old fix |\n",
                encoding="utf-8",
            )

            rows = [
                "| Date | Category | Component | Issue | Solution |",
                "|---|---|---|---|---|",
                "| 2026-11-02 | [runtime] | date_parser.py | Invalid Date format returned | Use ISO Date format |",
                "| 2026-11-03 | [git] | deploy.sh | Missing --- separator in header | Added --- separator |",
            ]
            for i in range(4, 26):
                rows.append(f"| 2026-11-{i:02d} | [general] | module_{i}.py | Issue {i} | Fix {i} |")

            obs_file.write_text("\n".join(rows) + "\n", encoding="utf-8")

            ret = compact_memory.main([
                "--observations", str(obs_file),
                # Pinned on purpose: the default --tasks is the live
                # .agents/project_knowledge/tasks.md relative to the CWD.
                "--tasks", str(tmp_path / "tasks.md"),
                "--archive-dir", str(archive_dir),
                "--max-observations", "20",
                "--keep-observations", "10",
            ])
            self.assertEqual(ret, 0)

            archive_content = archive_file.read_text(encoding="utf-8")
            self.assertIn("Invalid Date format returned", archive_content, "Row with 'Date' in text was lost!")
            self.assertIn("Missing --- separator in header", archive_content, "Row with '---' in text was lost!")

    def test_file_lock_lifecycle(self):
        """Verify cross-platform file_lock acquires and releases lock file cleanly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = Path(tmpdir) / "test.lock"
            with compact_memory.file_lock(lock_path):
                self.assertTrue(lock_path.exists())
            # Lock released; file can be reopened/locked again
            with compact_memory.file_lock(lock_path):
                self.assertTrue(lock_path.exists())

    def test_file_lock_keeps_the_lock_file(self):
        """Lane A (defect 02): file_lock never removes the .lock file after
        release — the unlink window let two writers hold two different lock
        files under one name. The cleanup parameter is gone: passing it is a
        TypeError, not a silent no-op."""
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = Path(tmpdir) / "test.lock"

            with compact_memory.file_lock(lock_path):
                self.assertTrue(lock_path.exists())
            self.assertTrue(lock_path.exists(), "the lock file must survive the release")

            # Repeated acquisition on the surviving file
            with compact_memory.file_lock(lock_path):
                self.assertTrue(lock_path.exists())
            self.assertTrue(lock_path.exists())

            with self.assertRaises(TypeError):
                with compact_memory.file_lock(lock_path, cleanup=True):
                    pass


class TestWriteTargetValidation(unittest.TestCase):
    """Assignment 45 (the weak_spots should-fix): an input named exactly
    like an archive target of its own plan puts the SAME path twice in the
    plan's write list — the archive append and the primary replace land on
    one path, the fixed-order replaces let the primary's replace win, and
    the chunk is lost under rc 0 (the worst failure mode of the tool). The
    plan's write targets must be pairwise distinct AND disjoint from the
    inputs, validated BEFORE any write: collision = STALE_INPUT refusal,
    nothing replaced, in both modes (rework 1's discipline: an invalid plan
    is invalid in both modes).
    Identity is the RESOLVED path. Hard-link identity between an input and
    an archive target is NOT the same family (rework 2 owns the two
    inputs) and does not lose data under the fixed write order: the first
    os.replace breaks the link before the second write lands (verified)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.month = datetime.now().strftime("%Y%m")
        self.obs_file = self.root / "observations.md"
        self.obs_file.write_text(SAMPLE_OBSERVATIONS, encoding="utf-8")
        self.tasks_file = self.root / "tasks.md"
        self.tasks_file.write_text(SAMPLE_TASKS, encoding="utf-8")
        self.archive_dir = self.root / "archive"
        self.archive_dir.mkdir()

    def _run(self, obs=None, tasks=None, extra=()):
        argv = [
            "--observations",
            str(obs) if obs is not None else str(self.obs_file),
            "--tasks",
            str(tasks) if tasks is not None else str(self.tasks_file),
            "--archive-dir", str(self.archive_dir),
            "--max-observations", "4", "--keep-observations", "2",
            "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
        ]
        # Extra flags only (--dry-run, --expect): both input paths stay
        # pinned above, so the call-site hygiene scanner (which resolves
        # the argv assignment statically) sees a safe apply-mode call.
        argv.extend(extra)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = compact_memory.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def _tree_state(self):
        return {
            str(p.relative_to(self.root)):
                hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(self.root.rglob("*")) if p.is_file()
        }

    def _lock_files(self):
        return sorted(
            str(p.relative_to(self.root)) for p in self.root.rglob("*.lock")
        )

    def _assert_refusal(self, rc, err, target_name, before, after):
        self.assertEqual(rc, 1, "a colliding plan must refuse with rc 1")
        self.assertIn("STALE_INPUT", err)
        self.assertIn(target_name, err, "the refusal must name the target")
        self.assertEqual(before, after, "the refusal must leave every file byte-identical")

    def test_tasks_input_named_like_its_archive_target_is_refused(self):
        """Alias form 1: --tasks IS the plan's tasks-archive target — the
        completed-task chunk used to be archived and then overwritten by
        the primary's replace on the same path, rc 0."""
        alias = self.archive_dir / "tasks_archive.md"
        alias.write_text(SAMPLE_TASKS, encoding="utf-8")
        before = self._tree_state()
        rc, _out, err = self._run(tasks=alias)
        self._assert_refusal(rc, err, "tasks_archive.md", before, self._tree_state())
        self.assertEqual(self._lock_files(), [], "the refusal precedes any lock")

    def test_observations_input_named_like_its_month_archive_target_is_refused(self):
        """Alias form 2: --observations IS its month-archive target — the
        compacted rows used to be archived and then overwritten by the
        primary's replace on the same path, rc 0."""
        alias = self.archive_dir / f"observations_{self.month}.md"
        alias.write_text(SAMPLE_OBSERVATIONS, encoding="utf-8")
        before = self._tree_state()
        rc, _out, err = self._run(obs=alias)
        self._assert_refusal(
            rc, err, f"observations_{self.month}.md", before, self._tree_state()
        )
        self.assertEqual(self._lock_files(), [], "the refusal precedes any lock")

    def test_an_archive_target_named_like_an_input_is_refused(self):
        """The disjointness clause, not just pairwise distinctness: --tasks
        named like the OBSERVATIONS archive target. The tasks input holds no
        completed block, so the tasks half does not rotate and the write
        list holds only the archive target — pairwise distinct, yet the
        input file itself would be written by the archive append."""
        alias = self.archive_dir / f"observations_{self.month}.md"
        alias.write_text(SAMPLE_OBSERVATIONS, encoding="utf-8")
        before = self._tree_state()
        rc, _out, err = self._run(tasks=alias)
        self._assert_refusal(
            rc, err, f"observations_{self.month}.md", before, self._tree_state()
        )
        self.assertEqual(self._lock_files(), [], "the refusal precedes any lock")

    def test_an_input_named_like_the_other_halves_archive_target_is_refused(self):
        """The pairwise rule across halves: --tasks named like the
        OBSERVATIONS archive target with BOTH halves rotating — the obs
        append and the tasks primary replace land on one path and the
        observation chunk is lost (the form-1 mechanism, cross-half)."""
        alias = self.archive_dir / f"observations_{self.month}.md"
        alias.write_text(SAMPLE_TASKS, encoding="utf-8")
        before = self._tree_state()
        rc, _out, err = self._run(tasks=alias)
        self._assert_refusal(
            rc, err, f"observations_{self.month}.md", before, self._tree_state()
        )
        self.assertEqual(self._lock_files(), [], "the refusal precedes any lock")

    def test_a_colliding_plan_is_refused_in_dry_run_too(self):
        """The dry-run is the confirmation surface: a plan apply would
        refuse must not be blessed here. The validation is pure, so the
        strictly-read-only dry-run guarantee holds (no write, no lock)."""
        alias = self.archive_dir / "tasks_archive.md"
        alias.write_text(SAMPLE_TASKS, encoding="utf-8")
        before = self._tree_state()
        rc, _out, err = self._run(tasks=alias, extra=["--dry-run"])
        self._assert_refusal(rc, err, "tasks_archive.md", before, self._tree_state())
        self.assertEqual(self._lock_files(), [], "dry-run is read-only: no lock either")

    def test_a_colliding_plan_is_refused_before_the_fingerprint_gate(self):
        """Validity precedes confirmation: a colliding plan carrying a
        WRONG --expect refuses naming the TARGET, not the fingerprint —
        the plan is invalid no matter what the confirmation says."""
        alias = self.archive_dir / "tasks_archive.md"
        alias.write_text(SAMPLE_TASKS, encoding="utf-8")
        before = self._tree_state()
        rc, _out, err = self._run(tasks=alias, extra=["--expect", "0" * 16])
        self._assert_refusal(rc, err, "tasks_archive.md", before, self._tree_state())
        self.assertNotIn(
            "plan fingerprint", err,
            "the target refusal must precede the fingerprint gate",
        )

    def test_a_plan_that_turns_colliding_under_the_locks_is_refused(self):
        """The second validation site: the under-locks re-read can turn a
        benign first plan into a colliding one (a half that did not rotate
        then now does), and without --expect no fingerprint gate would
        notice. The plan that EXECUTES is the plan that was validated;
        nothing is replaced (the locks release — never unlinked, Lane A —
        and no archive is founded)."""
        short_tasks = """# Current and Active Project Tasks

## Active Objective
- Task: Drift objective

## Execution Plan and Checklist
- [x] [agent-meta @ 2026-11-01 10:00] Step 1: Alpha completed
- [x] [agent-meta @ 2026-11-02 10:00] Step 2: Beta completed
- [ ] [agent-meta @ 2026-11-05 10:00] Step 5: Epsilon in progress

## Delegated Subtasks
- None
"""
        alias = self.archive_dir / "tasks_archive.md"
        alias.write_text(SAMPLE_TASKS, encoding="utf-8")
        real_read = compact_memory._read_input
        tasks_reads = []

        def fake_read(path, label):
            if label == "tasks":
                tasks_reads.append(str(path))
                # First read: 2 completed rows, no tasks rotation. The
                # under-locks re-read: 4 completed rows, rotation on — the
                # archive target and the primary are now the same path.
                return short_tasks if len(tasks_reads) == 1 else SAMPLE_TASKS
            return real_read(path, label)

        with mock.patch.object(compact_memory, "_read_input", fake_read):
            rc, _out, err = self._run(tasks=alias)
        self.assertEqual(rc, 1, "the colliding EXECUTED plan must refuse")
        self.assertIn("STALE_INPUT", err)
        self.assertIn("tasks_archive.md", err)
        self.assertEqual(
            alias.read_text(encoding="utf-8"), SAMPLE_TASKS,
            "the archive target must not be replaced",
        )
        self.assertEqual(
            self.obs_file.read_text(encoding="utf-8"), SAMPLE_OBSERVATIONS,
            "the observations primary must not be replaced either",
        )
        self.assertFalse(
            (self.archive_dir / f"observations_{self.month}.md").exists(),
            "no archive may be founded by a refused plan",
        )

    def test_a_legitimate_plan_with_distinct_targets_is_unaffected(self):
        """The no-false-positive pin: the standard layout rotates exactly
        as before — the validation refuses collisions and nothing else."""
        rc, _out, err = self._run()
        self.assertEqual(rc, 0)
        self.assertNotIn("STALE_INPUT", err)
        obs_text = self.obs_file.read_text(encoding="utf-8")
        self.assertIn("comp6", obs_text)
        self.assertNotIn("comp1", obs_text)
        obs_archive = self.archive_dir / f"observations_{self.month}.md"
        self.assertTrue(obs_archive.is_file())
        self.assertIn("comp1", obs_archive.read_text(encoding="utf-8"))
        tasks_archive = self.archive_dir / "tasks_archive.md"
        self.assertTrue(tasks_archive.is_file())
        self.assertIn("Alpha completed", tasks_archive.read_text(encoding="utf-8"))
        tasks_text = self.tasks_file.read_text(encoding="utf-8")
        self.assertNotIn("Alpha completed", tasks_text)
        self.assertIn("Epsilon in progress", tasks_text)


class TestCheckpointNeverCompacted(unittest.TestCase):
    """`- [>]` checkpoint rows are active work: the row AND its indented
    checkpoint block are NEVER re-homed/archived/compacted. Only `- [x]`
    compaction semantics apply (plain completed tasks still rotate)."""

    CHECKPOINT_BLOCK = [
        "- [>] [agent-a @ 2026-11-02 10:00] Step 4: In-flight refactor",
        "  - goal: land the Wave E envelope work",
        "  - decided: envelope format approved by dispatcher",
        "  - done:",
        "    - [x] RED test confirmed (tests/test_ewave_e.py)",
        "    - [x] envelope spec captured",
        "  - open: second acceptance case",
        "  - next: implement remaining case — executor: agent-a",
    ]

    def setUp(self):
        if compact_memory is None:
            self.skipTest("compact_memory module not implemented yet")
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _fixture(self) -> str:
        lines = ["# Current and Active Project Tasks", ""]
        lines += [
            f"- [x] [agent-a @ 2026-11-01 10:00] Old completed step {i} done"
            for i in (1, 2, 3)
        ]
        lines += self.CHECKPOINT_BLOCK
        lines.append("- [ ] [agent-a @ 2026-11-03 10:00] Pending step")
        return "\n".join(lines) + "\n"

    def test_checkpoint_block_survives_compaction_untouched(self):
        content = self._fixture()

        compacted, primary, archive = compact_memory.compact_tasks(
            content, max_completed=2, keep_completed=1
        )

        # Plain `- [x]` rotation semantics unchanged: compaction still runs
        # and still archives genuinely completed (non-checkpoint) tasks.
        self.assertTrue(compacted, "`- [x]` compaction must keep working")
        self.assertIn("Old completed step 1", archive)
        self.assertNotIn("Old completed step 1", primary)

        # The checkpoint row and EVERY line of its block stay in the primary
        # file byte-identical and never leak into the archive.
        for block_line in self.CHECKPOINT_BLOCK:
            self.assertIn(
                block_line,
                primary,
                f"checkpoint block line must never be compacted away: {block_line!r}",
            )
            self.assertNotIn(
                block_line,
                archive,
                f"checkpoint block line must never be archived: {block_line!r}",
            )

    def test_checkpoint_survives_dry_run_byte_identical(self):
        tasks_file = self.root / "tasks.md"
        original = self._fixture()
        tasks_file.write_text(original, encoding="utf-8")
        absent_obs = self.root / "absent_observations.md"
        archive_dir = self.root / "archive"

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = compact_memory.main(
                [
                    "--tasks", str(tasks_file),
                    "--observations", str(absent_obs),
                    "--archive-dir", str(archive_dir),
                    "--dry-run",
                ]
            )

        self.assertEqual(rc, 0)
        self.assertEqual(
            tasks_file.read_text(encoding="utf-8"),
            original,
            "a `- [>]` checkpoint must survive --dry-run untouched",
        )
        self.assertFalse(archive_dir.exists())


class TestCompactMemoryCallSiteHygiene(unittest.TestCase):
    """Regression (2026-11-30): ``main()`` defaults ``--tasks`` and ``--observations``
    to the live ``.agents/project_knowledge/*.md`` paths relative to the CWD. An
    apply-mode test call that omits one of them compacts the real repository file
    while archiving the rotated rows into a temp dir that is deleted afterwards —
    7 closed steps (115-121) were silently rotated out of tasks.md this way. Every
    test call site must either pass ``--dry-run`` or pin both input paths."""

    TESTS_DIR = Path(__file__).resolve().parent
    INPUT_FLAGS = frozenset({"--tasks", "--observations"})

    @staticmethod
    def _tokens(node):
        """String-literal tokens of an argument list; ``None`` when it cannot be
        resolved statically (a spread, a bare name or a non-list expression)."""
        if not isinstance(node, ast.List):
            return None
        tokens = set()
        for elt in node.elts:
            if isinstance(elt, (ast.Starred, ast.Name)):
                return None
            if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                tokens.add(elt.value)
        return tokens

    @staticmethod
    def _is_compact_main(func_node):
        """`compact_memory.main(...)` / `compact_main(...)`; a bare `compact_main`
        alias must carry both markers, since there is no attribute to check."""
        if isinstance(func_node, ast.Attribute) and func_node.attr == "main" and isinstance(func_node.value, ast.Name):
            name = func_node.value.id.lower()
            return "compact" in name
        if isinstance(func_node, ast.Name):
            lowered = func_node.id.lower()
            return "compact" in lowered and "main" in lowered
        return False

    def _is_safe(self, tokens):
        return "--dry-run" in tokens or not (self.INPUT_FLAGS - tokens)

    def _offenders(self, sources=None):
        """`(filename, source)` pairs; defaults to every module of the test suite."""
        offenders = []
        pairs = sources if sources is not None else (
            (p.name, p.read_text(encoding="utf-8")) for p in sorted(self.TESTS_DIR.glob("test_*.py"))
        )
        for name, source in pairs:
            tree = ast.parse(source, filename=name)
            parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Call) and node.args and self._is_compact_main(node.func)):
                    continue
                candidates = [self._tokens(node.args[0])]
                if candidates == [None] and isinstance(node.args[0], ast.Name):
                    # `compact_main(argv)`: resolve every assignment to that name
                    # inside the enclosing scope; all of them must be safe.
                    scope = parents.get(node)
                    while scope is not None and not isinstance(scope, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef)):
                        scope = parents.get(scope)
                    if scope is not None:
                        candidates = [
                            self._tokens(assign.value)
                            for assign in ast.walk(scope)
                            if isinstance(assign, ast.Assign)
                            and len(assign.targets) == 1
                            and isinstance(assign.targets[0], ast.Name)
                            and assign.targets[0].id == node.args[0].id
                        ] or [None]
                if not candidates or any(c is None for c in candidates):
                    offenders.append(f"{name}:{node.lineno} unresolved argv")
                elif not all(self._is_safe(c) for c in candidates):
                    missing = sorted(set().union(*(self.INPUT_FLAGS - c for c in candidates)))
                    offenders.append(f"{name}:{node.lineno} apply-mode call missing {missing}")
        return offenders

    def test_no_apply_mode_call_falls_back_to_cli_default_paths(self):
        self.assertEqual(self._offenders(), [])

    def _scan(self, body):
        return self._offenders([("sample.py", "def t(self):\n" + body)])

    def test_detector_flags_an_unpinned_apply_mode_call(self):
        self.assertEqual(
            self._scan("    compact_memory.main(['--observations', str(o), '--archive-dir', str(a)])\n"),
            ["sample.py:2 apply-mode call missing ['--tasks']"],
        )

    def test_detector_flags_a_call_that_only_pins_tasks(self):
        self.assertEqual(
            self._scan("    compact_main(['--tasks', str(t)])\n"),
            ["sample.py:2 apply-mode call missing ['--observations']"],
        )

    def test_detector_accepts_a_pinned_apply_mode_call_via_variable(self):
        body = (
            "    argv = ['--observations', str(o), '--tasks', str(t), '--archive-dir', str(a)]\n"
            "    compact_main(argv)\n"
        )
        self.assertEqual(self._scan(body), [])

    def test_detector_flags_an_argv_it_cannot_resolve(self):
        self.assertEqual(
            self._scan("    compact_main(build_args())\n"),
            ["sample.py:2 unresolved argv"],
        )

    def test_detector_accepts_a_dry_run_on_default_paths(self):
        self.assertEqual(self._scan("    compact_memory.main(['--dry-run'])\n"), [])

    def test_detector_ignores_unrelated_main_calls(self):
        body = (
            "    other.main(['--observations', str(o)])\n"
            "    compact_tasks(content)\n"
        )
        self.assertEqual(self._scan(body), [])


class TestRotationPlanAndFingerprint(unittest.TestCase):
    """W3 phase 2 (2026-12-19, Assignment 31): the dry-run prints the exact
    rotation plan — blocks and ranges, retention accounting, the active-
    Assignment preservation statement, the triage signals leaving the live
    ledger and the plan fingerprint; apply repeats the enumeration before
    writing, honours --expect (the existing STALE_INPUT envelope, rc 1, when
    the recomputed plan differs from the confirmed fingerprint) and converges
    on an interrupted run without duplicate archive rows (the chunk-existence
    check). The triage import stays lazy and guarded (requirement a): a triage
    failure can never hard-fail this module or the SessionStart advisory
    surface that imports it in memory."""

    def setUp(self):
        if compact_memory is None:
            self.skipTest("compact_memory module not implemented yet")
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.tasks_file = self.root / "tasks.md"
        self.absent_obs = self.root / "absent_observations.md"
        self.archive_dir = self.root / "archive"

    def tearDown(self):
        self._tmp.cleanup()

    def _file(self, *blocks) -> str:
        return "\n".join(["# Current and Active Project Tasks"]
                         + [line for b in blocks for line in b]) + "\n"

    def _fingerprint(self, out: str) -> str:
        match = re.search(r"plan fingerprint: sha256:([0-9a-f]{16})", out)
        self.assertIsNotNone(match, out)
        return match.group(1)

    def test_dry_run_prints_the_plan_and_writes_nothing(self):
        self.tasks_file.write_text(
            self._file(*[_closed_block(n, n) for n in range(1, 7)]), encoding="utf-8"
        )
        before = self.tasks_file.read_text(encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = compact_memory.main([
                "--tasks", str(self.tasks_file),
                "--observations", str(self.absent_obs),
                "--archive-dir", str(self.archive_dir),
                "--dry-run", "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            ])
        self.assertEqual(rc, 0, out.getvalue())
        self._fingerprint(out.getvalue())
        self.assertIn("blocks to rotate", out.getvalue())
        self.assertIn("retained after rotation", out.getvalue())
        self.assertIn("active-Assignment check", out.getvalue())
        self.assertIn("triage signals leaving the live ledger", out.getvalue())
        self.assertEqual(self.tasks_file.read_text(encoding="utf-8"), before)
        self.assertFalse(self.archive_dir.exists())

    def test_apply_expect_accepts_the_dry_run_fingerprint(self):
        """The parity lock (requirement b): the fingerprint the dry-run prints
        is accepted by --expect on the same tree — both compute it over
        identical normalized bytes."""
        self.tasks_file.write_text(
            self._file(*[_closed_block(n, n) for n in range(1, 7)]), encoding="utf-8"
        )
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = compact_memory.main([
                "--tasks", str(self.tasks_file),
                "--observations", str(self.absent_obs),
                "--archive-dir", str(self.archive_dir),
                "--dry-run", "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            ])
        self.assertEqual(rc, 0, out.getvalue())
        fp = self._fingerprint(out.getvalue())
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = compact_memory.main([
                "--tasks", str(self.tasks_file),
                "--observations", str(self.absent_obs),
                "--archive-dir", str(self.archive_dir),
                f"--expect={fp}",
                "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            ])
        self.assertEqual(rc, 0, out.getvalue() + err.getvalue())
        self.assertIn("Tasks: compacted completed tasks into", out.getvalue())
        archived = (self.archive_dir / "tasks_archive.md").read_text(encoding="utf-8")
        primary = self.tasks_file.read_text(encoding="utf-8")
        self.assertIn("Step 1: closed step 1", archived)
        self.assertNotIn("Step 5: closed step 5", primary)
        self.assertIn("Step 6: closed step 6", primary)

    def test_a_row_landing_between_dry_run_and_apply_refuses(self):
        self.tasks_file.write_text(
            self._file(*[_closed_block(n, n) for n in range(1, 7)]), encoding="utf-8"
        )
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = compact_memory.main([
                "--tasks", str(self.tasks_file),
                "--observations", str(self.absent_obs),
                "--archive-dir", str(self.archive_dir),
                "--dry-run", "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            ])
        self.assertEqual(rc, 0, out.getvalue())
        fp = self._fingerprint(out.getvalue())
        with self.tasks_file.open("a", encoding="utf-8") as fh:
            fh.write("- [ ] [agent-a @ 2026-12-19 12:00] Step 7: a row that landed late\n")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = compact_memory.main([
                "--tasks", str(self.tasks_file),
                "--observations", str(self.absent_obs),
                "--archive-dir", str(self.archive_dir),
                f"--expect={fp}",
                "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            ])
        self.assertEqual(rc, 1, out.getvalue())
        self.assertIn("STALE_INPUT", err.getvalue())
        # nothing was written: the refusal precedes every write
        self.assertFalse(self.archive_dir.exists())
        self.assertIn("Step 1: closed step 1", self.tasks_file.read_text(encoding="utf-8"))

    def test_apply_without_expect_is_the_legacy_path(self):
        self.tasks_file.write_text(
            self._file(*[_closed_block(n, n) for n in range(1, 7)]), encoding="utf-8"
        )
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = compact_memory.main([
                "--tasks", str(self.tasks_file),
                "--observations", str(self.absent_obs),
                "--archive-dir", str(self.archive_dir),
                "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            ])
        self.assertEqual(rc, 0, out.getvalue() + err.getvalue())
        self.assertIn("Tasks: compacted completed tasks into", out.getvalue())
        self.assertIn("Step 1: closed step 1",
                      (self.archive_dir / "tasks_archive.md").read_text(encoding="utf-8"))

    def test_the_announcement_names_the_triage_signals_leaving(self):
        guess = [
            "- [x] [agent-a @ 2026-11-01 10:00] Step 0: closed with a live guess",
            "  - hypothesis [1]: a guess that was never run",
        ]
        blocks = [guess] + [_closed_block(n, n) for n in range(1, 5)]
        self.tasks_file.write_text(self._file(*blocks), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = compact_memory.main([
                "--tasks", str(self.tasks_file),
                "--observations", str(self.absent_obs),
                "--archive-dir", str(self.archive_dir),
                "--dry-run", "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            ])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn("triage signals leaving the live ledger: 1", out.getvalue())
        self.assertIn("CEASES TO BE ALERTED", out.getvalue())
        self.assertIn("hypothesis", out.getvalue())
        # apply repeats the enumeration before writing (not dry-run-only)
        self.tasks_file.write_text(self._file(*blocks), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = compact_memory.main([
                "--tasks", str(self.tasks_file),
                "--observations", str(self.absent_obs),
                "--archive-dir", str(self.archive_dir),
                "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            ])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn("triage signals leaving the live ledger: 1", out.getvalue())
        self.assertIn("CEASES TO BE ALERTED", out.getvalue())

    def test_an_interrupted_run_converges_without_duplicate_rows(self):
        blocks = [_closed_block(n, n) for n in range(1, 7)]
        self.tasks_file.write_text(self._file(*blocks), encoding="utf-8")
        plan = compact_memory.plan_task_rotation(
            self.tasks_file.read_text(encoding="utf-8"),
            max_completed=3,
            keep_completed=1,
        )
        self.assertTrue(plan["compacted"])
        # the interrupted state: the archive holds the chunk, the primary
        # was never written (the kill fell between the two writes)
        self.archive_dir.mkdir(parents=True)
        (self.archive_dir / "tasks_archive.md").write_text(
            "# Archived Completed Tasks\n\n---\n\n" + plan["archive_chunk"],
            encoding="utf-8",
            newline="\n",
        )
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = compact_memory.main([
                "--tasks", str(self.tasks_file),
                "--observations", str(self.absent_obs),
                "--archive-dir", str(self.archive_dir),
                "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            ])
        self.assertEqual(rc, 0, out.getvalue() + err.getvalue())
        archived = (self.archive_dir / "tasks_archive.md").read_text(encoding="utf-8")
        self.assertEqual(
            archived.count("Step 1: closed step 1"), 1,
            "the chunk must not be appended a second time",
        )
        primary = self.tasks_file.read_text(encoding="utf-8")
        self.assertNotIn("Step 5: closed step 5", primary)
        self.assertIn("Step 6: closed step 6", primary)
        # the re-run after convergence is a no-op
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = compact_memory.main([
                "--tasks", str(self.tasks_file),
                "--observations", str(self.absent_obs),
                "--archive-dir", str(self.archive_dir),
                "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            ])
        self.assertEqual(rc, 0, out.getvalue() + err.getvalue())
        self.assertEqual(
            (self.archive_dir / "tasks_archive.md").read_text(encoding="utf-8").count(
                "Step 1: closed step 1"
            ),
            1,
        )

    def test_the_triage_import_is_lazy_and_guarded(self):
        """Requirement (a): no module-level triage import — the SessionStart
        advisory surface imports compact_memory in memory, and a broken triage
        must never hard-fail it."""
        tree = ast.parse(Path(compact_memory.__file__).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.col_offset == 0:
                self.assertFalse(
                    (node.module or "").find("triage") >= 0,
                    "the triage import must be lazy (inside a function)",
                )
            if isinstance(node, ast.Import) and node.col_offset == 0:
                self.assertFalse(
                    any("triage" in a.name for a in node.names),
                    "the triage import must be lazy (inside a function)",
                )
        self.assertTrue(callable(compact_memory._load_triage_classifier()))
        blocks = [{
            "line": 2,
            "text": "- [x] [a @ 2026-12-19 10:00] Step 1: a live guess\n"
                    "  - hypothesis [1]: H1\n",
        }]
        lines = compact_memory._triage_signal_lines(blocks)
        self.assertIsInstance(lines, list)
        self.assertEqual(len(lines), 1)
        self.assertIn("CEASES TO BE ALERTED", lines[0])
        original = compact_memory._load_triage_classifier
        try:
            def boom():
                raise RuntimeError("triage is broken")
            compact_memory._load_triage_classifier = boom
            self.assertIsNone(compact_memory._triage_signal_lines(blocks))

            def raiser(text):
                raise ValueError("boom")
            compact_memory._load_triage_classifier = lambda: raiser
            self.assertIsNone(compact_memory._triage_signal_lines(blocks))
        finally:
            compact_memory._load_triage_classifier = original


def _obs_table(count: int) -> str:
    """An observation table with ``count`` data rows, none pinned."""
    rows = [
        f"| 2026-12-{(index % 28) + 1:02d} | [runtime] | comp{index} | "
        f"issue {index} | fix {index} |"
        for index in range(1, count + 1)
    ]
    return "\n".join([
        "# Agent Observations Base",
        "",
        "Cumulative registry of findings.",
        "",
        "---",
        "",
        "| Date | Category | Component / Path | Observation / Issue | Solution / Workaround |",
        "| :--- | :--- | :--- | :--- | :--- |",
        *rows,
    ]) + "\n"


_OBSERVATION_TABLE_HEAD = (
    "| Date | Category | Component / Path | Observation / Issue | Solution / Workaround |\n"
    "| :--- | :--- | :--- | :--- | :--- |\n"
)
_ARCHIVE_SEED = (
    "# Archived Observations\n\n---\n\n" + _OBSERVATION_TABLE_HEAD
    + "| 2026-12-01 | [old] | comp0 | earlier row | earlier fix |\n"
)


class _GateTools(unittest.TestCase):
    """The fixtures of the W6 gate tests: a temp root with both primary
    files, the dry-run and apply drivers and the byte snapshot. No tests
    live here.

    Every ``main()`` call goes through ``_dry_run`` / ``_apply`` or through
    a literal argv that pins BOTH input paths, so the call-site hygiene
    lock (``TestCompactMemoryCallSiteHygiene``) sees them."""

    def setUp(self):
        if compact_memory is None:
            self.skipTest("compact_memory module not implemented yet")
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.obs_file = self.root / "observations.md"
        self.tasks_file = self.root / "tasks.md"
        self.archive_dir = self.root / "archive"

    def tearDown(self):
        self._tmp.cleanup()

    def _tasks(self, *blocks) -> str:
        return "\n".join(["# Current and Active Project Tasks"]
                         + [line for b in blocks for line in b]) + "\n"

    def _write_both(self) -> None:
        """Both halves need a rotation under the flags the helpers pin."""
        self.obs_file.write_text(_obs_table(8), encoding="utf-8", newline="\n")
        self.tasks_file.write_text(
            self._tasks(*[_closed_block(n, n) for n in range(1, 7)]),
            encoding="utf-8", newline="\n",
        )

    @contextlib.contextmanager
    def _captured(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            yield out, err

    def _dry_run(self):
        argv = [
            "--observations", str(self.obs_file),
            "--tasks", str(self.tasks_file),
            "--archive-dir", str(self.archive_dir),
            "--max-observations", "6", "--keep-observations", "3",
            "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            "--dry-run",
        ]
        with self._captured() as (out, err):
            rc = compact_memory.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def _apply(self, expect=None):
        if expect is None:
            argv = [
                "--observations", str(self.obs_file),
                "--tasks", str(self.tasks_file),
                "--archive-dir", str(self.archive_dir),
                "--max-observations", "6", "--keep-observations", "3",
                "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            ]
        else:
            argv = [
                "--observations", str(self.obs_file),
                "--tasks", str(self.tasks_file),
                "--archive-dir", str(self.archive_dir),
                "--max-observations", "6", "--keep-observations", "3",
                "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
                f"--expect={expect}",
            ]
        with self._captured() as (out, err):
            rc = compact_memory.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def _fingerprint(self, out: str, message: str = None) -> str:
        match = re.search(r"plan fingerprint: sha256:([0-9a-f]{16})", out)
        self.assertIsNotNone(match, message or out)
        return match.group(1)

    def _coverage_line(self, out: str) -> str:
        lines = [line for line in out.splitlines() if "confirmation covers" in line]
        self.assertEqual(len(lines), 1, out)
        return lines[0]

    def _month_archive(self) -> Path:
        return self.archive_dir / f"observations_{datetime.now().strftime('%Y%m')}.md"

    def _snapshot(self) -> dict:
        """Bytes of both primary files and of every archive: the before/after
        proof of a refusal."""
        archives = (
            {path.name: path.read_bytes()
             for path in sorted(self.archive_dir.glob("*.md"))}
            if self.archive_dir.is_dir() else {}
        )
        return {
            "observations": self.obs_file.read_bytes(),
            "tasks": self.tasks_file.read_bytes(),
            "archive_dir": self.archive_dir.is_dir(),
            "archives": archives,
        }



class TestFullOperationGate(_GateTools):
    """W6 (2026-12-20, Assignment 38; the external assessment's R1): the
    confirmation gate covers the WHOLE operation.

    Before W6 ``main()`` wrote the observations half first and checked
    ``--expect`` only in the tasks half, over a fingerprint that hashed
    ``tasks.md`` and its archive chunk alone: a wrong or stale fingerprint
    returned ``STALE_INPUT`` with ``observations.md`` already rotated, and
    the observations half had no gate at all. Now both plans are computed
    before the first write, one fingerprint covers what the operator
    confirms (the new text of both primary files, both archive additions,
    the archive names and locations, the retention parameters), and every
    refusal precedes every write.
    """

    # ---- the gate precedes every write -------------------------------

    def test_a_wrong_expect_leaves_every_file_byte_identical(self):
        self._write_both()
        self.archive_dir.mkdir()
        self._month_archive().write_text(_ARCHIVE_SEED, encoding="utf-8", newline="\n")
        before = self._snapshot()
        rc, out, err = self._apply(expect="0" * 16)
        self.assertEqual(rc, 1, out)
        self.assertIn("STALE_INPUT", err)
        self.assertEqual(
            self._snapshot(), before,
            "a refused confirmation must leave both primary files and every "
            "archive byte-identical",
        )

    def test_an_unreadable_tasks_file_refuses_before_the_observation_write(self):
        self.obs_file.write_text(_obs_table(8), encoding="utf-8", newline="\n")
        self.tasks_file.write_bytes(b"\xff\xfe\x00corrupt-not-utf8")
        before = self._snapshot()
        rc, out, err = self._apply()
        self.assertEqual(rc, 1, out)
        self.assertIn("STALE_INPUT", err)
        self.assertIn("tasks.md", err)
        self.assertEqual(self._snapshot(), before)

    # ---- one fingerprint for the whole operation ---------------------

    def test_the_fingerprint_covers_the_observations_half(self):
        # Only the observations need a rotation: the tasks hold one closed
        # block. Before W6 no fingerprint was printed for such a plan at all.
        self.obs_file.write_text(_obs_table(8), encoding="utf-8", newline="\n")
        self.tasks_file.write_text(self._tasks(_closed_block(1, 1)),
                                   encoding="utf-8", newline="\n")
        before = self._snapshot()
        rc, out, err = self._dry_run()
        self.assertEqual(rc, 0, out + err)
        fp = self._fingerprint(out, "an observations-only plan must print a fingerprint")
        coverage = self._coverage_line(out)
        self.assertIn(str(self.obs_file), coverage)
        self.assertIn(self._month_archive().name, coverage)
        self.assertNotIn(str(self.tasks_file), coverage, "the tasks hold nothing to rotate")
        self.assertEqual(self._snapshot(), before)

        rc, out, err = self._apply(expect="0" * 16)
        self.assertEqual(rc, 1, out)
        self.assertIn("STALE_INPUT", err)
        self.assertEqual(self._snapshot(), before,
                         "the observations half must refuse before its first write")

        rc, out, err = self._apply(expect=fp)
        self.assertEqual(rc, 0, out + err)
        archived = self._month_archive().read_text(encoding="utf-8")
        for index in range(1, 6):
            self.assertEqual(archived.count(f"issue {index} |"), 1)
        self.assertNotIn("issue 1 |", self.obs_file.read_text(encoding="utf-8"))

    def test_an_observation_row_landing_between_dry_run_and_apply_refuses(self):
        self._write_both()
        rc, out, err = self._dry_run()
        self.assertEqual(rc, 0, out + err)
        fp = self._fingerprint(out)
        with self.obs_file.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write("| 2026-12-20 | [runtime] | late | a row that landed late | none |\n")
        before = self._snapshot()
        rc, out, err = self._apply(expect=fp)
        self.assertEqual(rc, 1, out)
        self.assertIn("STALE_INPUT", err)
        self.assertEqual(self._snapshot(), before)

    def test_a_vanishing_observation_plan_refuses_the_stale_confirmation(self):
        """Half of a confirmed plan is not the confirmed plan: the tasks half
        still matches, and still nothing may execute."""
        self._write_both()
        rc, out, err = self._dry_run()
        self.assertEqual(rc, 0, out + err)
        fp = self._fingerprint(out)
        # out of band: someone rotates the observations alone
        _compacted, new_primary, _chunk = compact_memory.compact_observations(
            self.obs_file.read_text(encoding="utf-8"), max_rows=6, keep_rows=3
        )
        self.obs_file.write_text(new_primary, encoding="utf-8", newline="\n")
        before = self._snapshot()
        rc, out, err = self._apply(expect=fp)
        self.assertEqual(rc, 1, out)
        self.assertIn("STALE_INPUT", err)
        self.assertEqual(self._snapshot(), before)

    def test_a_month_change_between_dry_run_and_apply_refuses(self):
        """The observations archive is named by the month: a plan confirmed
        in one month must not execute into the archive of another."""
        self._write_both()
        rc, out, err = self._dry_run()
        self.assertEqual(rc, 0, out + err)
        fp = self._fingerprint(out)
        before = self._snapshot()
        with mock.patch.object(compact_memory, "datetime") as clock:
            clock.now.return_value = datetime(1999, 1, 15, 12, 0)
            rc, out, err = self._apply(expect=fp)
        self.assertEqual(rc, 1, out)
        self.assertIn("STALE_INPUT", err)
        self.assertEqual(self._snapshot(), before)
        self.assertFalse((self.archive_dir / "observations_199901.md").exists())

    def test_the_confirmation_covers_the_retention_parameters(self):
        """Two parameter sets that rotate the very same bytes must not share
        a confirmation."""
        self._write_both()
        rc, out, err = self._dry_run()
        self.assertEqual(rc, 0, out + err)
        fp = self._fingerprint(out)
        before = self._snapshot()
        argv = [
            "--observations", str(self.obs_file),
            "--tasks", str(self.tasks_file),
            "--archive-dir", str(self.archive_dir),
            "--max-observations", "7", "--keep-observations", "3",
            "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            f"--expect={fp}",
        ]
        with self._captured() as (out, err):
            rc = compact_memory.main(argv)
        self.assertEqual(rc, 1, out.getvalue())
        self.assertIn("STALE_INPUT", err.getvalue())
        self.assertEqual(self._snapshot(), before)

    def test_the_dry_run_names_both_halves_of_the_confirmation(self):
        self._write_both()
        rc, out, err = self._dry_run()
        self.assertEqual(rc, 0, out + err)
        coverage = self._coverage_line(out)
        for name in (str(self.obs_file), self._month_archive().name,
                     str(self.tasks_file), "tasks_archive.md"):
            self.assertIn(name, coverage)
        # apply repeats the announcement before the first write
        rc, out, err = self._apply()
        self.assertEqual(rc, 0, out + err)
        self._coverage_line(out)

    # ---- convergence ---------------------------------------------------

    def test_an_interrupted_observation_run_converges_without_duplicate_rows(self):
        """The observations twin of the tasks convergence check: the kill fell
        between the archive write and the primary write; the same
        confirmation re-applies and appends nothing twice."""
        self._write_both()
        rc, out, err = self._dry_run()
        self.assertEqual(rc, 0, out + err)
        fp = self._fingerprint(out)
        compacted, _new_primary, chunk = compact_memory.compact_observations(
            self.obs_file.read_text(encoding="utf-8"), max_rows=6, keep_rows=3
        )
        self.assertTrue(compacted)
        self.archive_dir.mkdir()
        month = datetime.now().strftime("%Y%m")
        self._month_archive().write_text(
            f"# Archived Observations ({month})\n\n---\n\n" + chunk,
            encoding="utf-8", newline="\n",
        )
        rc, out, err = self._apply(expect=fp)
        self.assertEqual(rc, 0, out + err)
        archived = self._month_archive().read_text(encoding="utf-8")
        for index in range(1, 6):
            self.assertEqual(archived.count(f"issue {index} |"), 1,
                             "the rows must not be appended a second time")
        self.assertNotIn("issue 1 |", self.obs_file.read_text(encoding="utf-8"))
        self.assertNotIn("Step 5: closed step 5", self.tasks_file.read_text(encoding="utf-8"))
        # the re-run after convergence is a no-op under the same confirmation
        before = self._snapshot()
        rc, out, err = self._apply(expect=fp)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self._snapshot(), before)

    def test_an_archive_only_change_between_dry_run_and_apply_does_not_refuse(self):
        """The boundary of the coverage, held on purpose (it holds before W6
        too): the confirmation covers what rotates and where — never the
        earlier content of an archive, which the dry-run never shows and
        which the interrupted-run convergence must be free to change."""
        self._write_both()
        rc, out, err = self._dry_run()
        self.assertEqual(rc, 0, out + err)
        fp = self._fingerprint(out)
        self.archive_dir.mkdir()
        self._month_archive().write_text(_ARCHIVE_SEED, encoding="utf-8", newline="\n")
        (self.archive_dir / "tasks_archive.md").write_text(
            "# Archived Completed Tasks\n\n---\n\n"
            "- [x] [agent-z @ 2026-12-01 10:00] Step 0: an earlier archived step\n",
            encoding="utf-8", newline="\n",
        )
        rc, out, err = self._apply(expect=fp)
        self.assertEqual(rc, 0, out + err)
        archived_obs = self._month_archive().read_text(encoding="utf-8")
        self.assertIn("earlier row", archived_obs)
        for index in range(1, 6):
            self.assertEqual(archived_obs.count(f"issue {index} |"), 1)
        archived_tasks = (self.archive_dir / "tasks_archive.md").read_text(encoding="utf-8")
        self.assertEqual(archived_tasks.count("Step 1: closed step 1"), 1)
        self.assertNotIn("Step 5: closed step 5", self.tasks_file.read_text(encoding="utf-8"))

    def test_both_locks_are_held_while_the_plan_is_written(self):
        """Seen from inside the write: while the files are replaced, neither
        primary's lock can be taken. Before the fix round each half ran
        under its own lock only, so the observation lock was free by the
        time the tasks half was written."""
        self._write_both()
        original = compact_memory._commit_staged
        free_during_write: List[List[str]] = []

        def probing_commit(staged, target):
            free = []
            for lock_name in ("observations.md.lock", "tasks.md.lock"):
                try:
                    with compact_memory.file_lock(self.root / lock_name, blocking=False):
                        free.append(lock_name)
                except OSError:
                    pass
            free_during_write.append(free)
            return original(staged, target)

        with mock.patch.object(compact_memory, "_commit_staged", probing_commit):
            rc, out, err = self._apply()
        self.assertEqual(rc, 0, out + err)
        self.assertTrue(free_during_write, "the probe must run inside the write")
        self.assertEqual(free_during_write, [[] for _ in free_during_write],
                         "no primary lock is free while the plan is written")


class TestGateVerifierFindings(_GateTools):
    """The fix round of W6 (2026-12-20, Step 519): what the independent
    verifier found on the first cut of the gate (F1-F10 below are its
    labels). Every test here was red against that cut.

    The lock files (``*.lock``) are runtime state that ``file_lock`` keeps
    on disk by design, and a refusal creates them; the byte snapshot of
    ``_GateTools`` ignores them. "Nothing changed" below therefore means:
    no primary file, no archive, no directory."""

    def _temp_files(self) -> List[str]:
        names = [name for name in os.listdir(self.root) if name.endswith(".tmp")]
        if self.archive_dir.is_dir():
            names += [name for name in os.listdir(self.archive_dir) if name.endswith(".tmp")]
        return names

    # ---- F1: the confirmation binds the location ----------------------

    def test_the_confirmation_binds_the_archive_directory_and_the_input_paths(self):
        """F1 (should-fix): a plan confirmed for one location must not
        execute into another — neither another archive directory nor a twin
        tree with byte-identical inputs."""
        self._write_both()
        rc, out, err = self._dry_run()
        self.assertEqual(rc, 0, out + err)
        fp = self._fingerprint(out)
        elsewhere = self.root / "elsewhere"
        argv = [
            "--observations", str(self.obs_file),
            "--tasks", str(self.tasks_file),
            "--archive-dir", str(elsewhere),
            "--max-observations", "6", "--keep-observations", "3",
            "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            f"--expect={fp}",
        ]
        before = self._snapshot()
        with self._captured() as (out, err):
            rc = compact_memory.main(argv)
        self.assertEqual(rc, 1, out.getvalue())
        self.assertIn("STALE_INPUT", err.getvalue())
        self.assertEqual(self._snapshot(), before)
        self.assertFalse(elsewhere.exists(),
                         "a refused confirmation must not found another archive directory")

        twin = self.root / "twin"
        twin.mkdir()
        twin_obs, twin_tasks = twin / "observations.md", twin / "tasks.md"
        twin_obs.write_bytes(self.obs_file.read_bytes())
        twin_tasks.write_bytes(self.tasks_file.read_bytes())
        argv = [
            "--observations", str(twin_obs),
            "--tasks", str(twin_tasks),
            "--archive-dir", str(self.archive_dir),
            "--max-observations", "6", "--keep-observations", "3",
            "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            f"--expect={fp}",
        ]
        with self._captured() as (out, err):
            rc = compact_memory.main(argv)
        self.assertEqual(rc, 1, out.getvalue())
        self.assertIn("STALE_INPUT", err.getvalue())
        self.assertEqual(twin_obs.read_bytes(), self.obs_file.read_bytes())
        self.assertEqual(twin_tasks.read_bytes(), self.tasks_file.read_bytes())

    # ---- F2 / F5: the locks --------------------------------------------

    def test_an_input_appearing_before_the_lock_is_written_under_its_lock(self):
        """F2 (should-fix): the lock set may not follow the pre-lock read.
        A tasks file that appears after the first read and before the locks
        is rotated by the ungated path — and must be rotated under its own
        lock: both locks are entered, in the fixed order, before the first
        write."""
        self.obs_file.write_text(_obs_table(8), encoding="utf-8", newline="\n")
        late = self._tasks(*[_closed_block(n, n) for n in range(1, 7)])
        entered: List[str] = []
        before_first_write: List[tuple] = []
        original_lock = compact_memory.file_lock
        original_apply = compact_memory._apply
        state = {"planted": False}

        def planting_lock(path, *rest, **kwargs):
            if not state["planted"]:
                state["planted"] = True
                self.tasks_file.write_text(late, encoding="utf-8", newline="\n")
            entered.append(Path(path).name)
            return original_lock(path, *rest, **kwargs)

        def recording_apply(plan, *rest, **kwargs):
            before_first_write.append(tuple(entered))
            return original_apply(plan, *rest, **kwargs)

        with mock.patch.object(compact_memory, "file_lock", planting_lock), \
                mock.patch.object(compact_memory, "_apply", recording_apply):
            rc, out, err = self._apply()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(
            before_first_write,
            [("observations.md.lock", "tasks.md.lock")],
            "both locks, in the fixed order, before the first write",
        )
        self.assertNotIn("Step 5: closed step 5",
                         self.tasks_file.read_text(encoding="utf-8"))

    def test_one_file_named_for_both_inputs_refuses(self):
        """F5 rework 1 (Guardian finding 1, 2026-12-20): ``--observations``
        and ``--tasks`` naming one file is a degenerate invocation — the
        lock-once test that stood here pinned rc 0 for exactly it while the
        write phase replaced the same target twice and the observation rows
        ended up archived AND kept in the primary. The run now fails closed
        BEFORE anything else: rc 1, the envelope on stderr, the file
        byte-identical, no archive directory, no lock file."""
        ledger = self.root / "ledger.md"
        ledger.write_text(
            _obs_table(8) + "\n"
            + self._tasks(*[_closed_block(n, n) for n in range(1, 7)]),
            encoding="utf-8", newline="\n",
        )
        before = ledger.read_bytes()
        argv = [
            "--observations", str(ledger),
            "--tasks", str(ledger),
            "--archive-dir", str(self.archive_dir),
            "--max-observations", "6", "--keep-observations", "3",
            "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
        ]
        with self._captured() as (out, err):
            rc = compact_memory.main(argv)
        self.assertEqual(rc, 1, out.getvalue())
        self.assertIn("STALE_INPUT", err.getvalue())
        self.assertIn("same file", err.getvalue(),
                      "the reason names the cause in plain words")
        self.assertEqual(ledger.read_bytes(), before,
                         "the file stays byte-identical")
        self.assertFalse(self.archive_dir.exists(),
                         "no archive directory is founded")
        self.assertEqual(
            [name for name in os.listdir(self.root) if name.endswith(".lock")],
            [], "no lock file is created",
        )

    def test_one_file_named_for_both_inputs_refuses_in_dry_run_too(self):
        """Contract 3: an invalid invocation is invalid in both modes — the
        dry-run refuses the same way, before anything else."""
        ledger = self.root / "ledger.md"
        ledger.write_text(
            _obs_table(8) + "\n"
            + self._tasks(*[_closed_block(n, n) for n in range(1, 7)]),
            encoding="utf-8", newline="\n",
        )
        before = ledger.read_bytes()
        argv = [
            "--observations", str(ledger),
            "--tasks", str(ledger),
            "--archive-dir", str(self.archive_dir),
            "--max-observations", "6", "--keep-observations", "3",
            "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            "--dry-run",
        ]
        with self._captured() as (out, err):
            rc = compact_memory.main(argv)
        self.assertEqual(rc, 1, out.getvalue())
        self.assertIn("STALE_INPUT", err.getvalue())
        self.assertEqual(ledger.read_bytes(), before)
        self.assertFalse(self.archive_dir.exists())

    def test_a_relative_and_an_absolute_spelling_of_one_file_refuse(self):
        """Contract 2: identity is resolved, not spelled — a relative and an
        absolute spelling of one file refuse too; two different files are
        unaffected (every other gate test keeps passing)."""
        ledger = self.root / "ledger.md"
        ledger.write_text(
            _obs_table(8) + "\n"
            + self._tasks(*[_closed_block(n, n) for n in range(1, 7)]),
            encoding="utf-8", newline="\n",
        )
        before = ledger.read_bytes()
        old_cwd = os.getcwd()
        try:
            os.chdir(self.root)
            argv = [
                "--observations", str(ledger),
                "--tasks", "ledger.md",
                "--archive-dir", str(self.archive_dir),
                "--max-observations", "6", "--keep-observations", "3",
                "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
            ]
            with self._captured() as (out, err):
                rc = compact_memory.main(argv)
        finally:
            os.chdir(old_cwd)
        self.assertEqual(rc, 1, out.getvalue())
        self.assertIn("STALE_INPUT", err.getvalue())
        self.assertEqual(ledger.read_bytes(), before)
        self.assertFalse(self.archive_dir.exists())

    def test_one_file_under_two_names_refuses(self):
        """Rework 2 (hard-link edge, finding 1's family one layer deeper):
        ``a.md`` and ``b.md`` as two directory entries of ONE file resolve to
        two distinct paths, so rework 1's refusal does not fire — yet the
        write phase replaces the same file twice under two names (the first
        os.replace breaks the link) and the observation rows end up archived
        AND in both names. The identity is the FILE: the samefile probe
        refuses it exactly like the spelled-path case — rc 1, the envelope,
        both names byte-identical, no archive directory, no lock file."""
        a = self.root / "a.md"
        a.write_text(
            _obs_table(8) + "\n"
            + self._tasks(*[_closed_block(n, n) for n in range(1, 7)]),
            encoding="utf-8", newline="\n",
        )
        b = self.root / "b.md"
        try:
            os.link(a, b)
        except OSError as exc:
            self.skipTest(f"hard links unavailable on this filesystem: {exc}")
        before = a.read_bytes()
        argv = [
            "--observations", str(a),
            "--tasks", str(b),
            "--archive-dir", str(self.archive_dir),
            "--max-observations", "6", "--keep-observations", "3",
            "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
        ]
        with self._captured() as (out, err):
            rc = compact_memory.main(argv)
        self.assertEqual(rc, 1, out.getvalue())
        self.assertIn("STALE_INPUT", err.getvalue())
        self.assertIn("one file under two names", err.getvalue(),
                      "the reason names the cause in plain words")
        self.assertEqual(a.read_bytes(), before, "a.md stays byte-identical")
        self.assertEqual(b.read_bytes(), before, "b.md stays byte-identical")
        self.assertFalse(self.archive_dir.exists(),
                         "no archive directory is founded")
        self.assertEqual(
            [name for name in os.listdir(self.root) if name.endswith(".lock")],
            [], "no lock file is created",
        )

    # ---- F3 / F4: a write error refuses before anything is touched ----

    def test_an_unreadable_archive_refuses_before_any_write(self):
        """F3: the archives were read only inside the write phase; a
        non-UTF-8 tasks archive let the observations half execute and then
        escaped as a traceback."""
        self._write_both()
        rc, out, err = self._dry_run()
        self.assertEqual(rc, 0, out + err)
        fp = self._fingerprint(out)
        self.archive_dir.mkdir()
        (self.archive_dir / "tasks_archive.md").write_bytes(b"\xff\xfe\x00not-utf8")
        before = self._snapshot()
        rc, out, err = self._apply(expect=fp)
        self.assertEqual(rc, 1, out)
        self.assertIn("STALE_INPUT", err)
        self.assertEqual(self._snapshot(), before)

    def test_a_read_only_archive_refuses_before_any_write(self):
        """F3: the writability twin — a read-only tasks archive must refuse
        before the observations half is replaced."""
        self._write_both()
        rc, out, err = self._dry_run()
        self.assertEqual(rc, 0, out + err)
        fp = self._fingerprint(out)
        self.archive_dir.mkdir()
        archive = self.archive_dir / "tasks_archive.md"
        archive.write_text("# Archived Completed Tasks\n\n---\n\n",
                           encoding="utf-8", newline="\n")
        os.chmod(archive, 0o444)
        if os.access(archive, os.W_OK):
            os.chmod(archive, 0o666)
            self.skipTest("this platform does not report a read-only file through os.access")
        try:
            before = self._snapshot()
            rc, out, err = self._apply(expect=fp)
            self.assertEqual(rc, 1, out)
            self.assertIn("STALE_INPUT", err)
            self.assertEqual(self._snapshot(), before)
        finally:
            os.chmod(archive, 0o666)

    def test_a_failing_staged_write_leaves_every_file_untouched(self):
        """F3/F4: every file of a plan is staged beside its target before
        the first one is replaced, so a write error refuses with nothing
        replaced, no archive directory left behind and no temp file left."""
        self._write_both()
        original = compact_memory._stage_write
        staged: List[str] = []

        def failing_on_the_third(target, text):
            staged.append(Path(target).name)
            if len(staged) == 3:
                raise OSError("simulated: the third staged write fails")
            return original(target, text)

        argv = [
            "--observations", str(self.obs_file),
            "--tasks", str(self.tasks_file),
            "--archive-dir", str(self.archive_dir),
            "--max-observations", "6", "--keep-observations", "3",
            "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
        ]
        before = self._snapshot()
        with mock.patch.object(compact_memory, "_stage_write", failing_on_the_third):
            with self._captured() as (out, err):
                rc = compact_memory.main(argv)
        self.assertEqual(rc, 1, out.getvalue())
        self.assertIn("APPLY_FAILED", err.getvalue(),
                      "a failed write refuses with an envelope, not a traceback")
        self.assertEqual(staged[1:3], ["observations.md", "tasks_archive.md"],
                         "the fixed order: observations archive, observations primary, tasks archive, tasks primary")
        self.assertTrue(staged[0].startswith("observations_"))
        self.assertEqual(self._snapshot(), before)
        self.assertEqual(self._temp_files(), [])

    def test_an_uncreatable_archive_directory_refuses_with_an_envelope(self):
        """N2 of the second verification: a write-phase error escaped as a
        raw traceback (here: a regular file sits where the archive
        directory should be created). Nothing was written then either, but
        the operator gets the envelope now."""
        self._write_both()
        blocker = self.root / "blocker"
        blocker.write_text("a file where a directory should be\n",
                           encoding="utf-8", newline="\n")
        argv = [
            "--observations", str(self.obs_file),
            "--tasks", str(self.tasks_file),
            "--archive-dir", str(blocker / "archive"),
            "--max-observations", "6", "--keep-observations", "3",
            "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
        ]
        before = self._snapshot()
        with self._captured() as (out, err):
            rc = compact_memory.main(argv)
        self.assertEqual(rc, 1, out.getvalue())
        self.assertIn("APPLY_FAILED", err.getvalue())
        self.assertEqual(self._snapshot(), before)

    def test_a_stale_temp_file_of_a_killed_run_is_swept_by_the_next_apply(self):
        """N1 of the second verification (hygiene): a hard kill between the
        staging and the replaces leaves ``.<name>.<rand>.tmp`` files that
        nothing removed. The next apply of the same targets sweeps them —
        staging runs under both locks, so such a file can only be ours —
        and leaves every other temp file alone."""
        self._write_both()
        self.archive_dir.mkdir()
        stale = [
            self.root / ".observations.md.k1ll3d.tmp",
            self.root / ".tasks.md.k1ll3d.tmp",
            self.archive_dir / f".{self._month_archive().name}.k1ll3d.tmp",
            self.archive_dir / ".tasks_archive.md.k1ll3d.tmp",
        ]
        for path in stale:
            path.write_text("half written before the kill\n",
                            encoding="utf-8", newline="\n")
        bystander = self.root / ".notes.md.k1ll3d.tmp"
        bystander.write_text("not a file of this plan\n", encoding="utf-8", newline="\n")
        rc, out, err = self._apply()
        self.assertEqual(rc, 0, out + err)
        for path in stale:
            self.assertFalse(path.exists(), f"{path.name} must be swept")
        self.assertTrue(bystander.exists(), "only the targets of the plan are swept")

    def test_a_write_is_one_replace_and_leaves_the_old_file_whole_before_it(self):
        """F4: a write is a temp file plus one ``os.replace`` (the
        ``record_obs`` idiom). Before the fix ``Path.write_text`` truncated
        the target in place, and a kill in the middle left a truncated
        ledger that no later run could detect."""
        target = self.root / "notes.md"
        target.write_text("old content\n", encoding="utf-8", newline="\n")
        staged = compact_memory._stage_write(target, "new content\n")
        self.assertEqual(target.read_text(encoding="utf-8"), "old content\n")
        with mock.patch.object(compact_memory.os, "replace", side_effect=OSError("refused")):
            with self.assertRaises(OSError):
                compact_memory._commit_staged(staged, target)
        self.assertEqual(target.read_text(encoding="utf-8"), "old content\n")
        self.assertFalse(staged.exists(), "a failed replace leaves no temp file")
        compact_memory._commit_staged(compact_memory._stage_write(target, "new content\n"), target)
        self.assertEqual(target.read_text(encoding="utf-8"), "new content\n")
        self.assertEqual(self._temp_files(), [])

    # ---- F6 / F8 / F9 / F10: the notes ---------------------------------

    def test_a_vanished_plan_under_expect_says_so_under_the_locks_too(self):
        """F6: rc 0 means "nothing executed" only when the run says so; the
        under-lock branch printed nothing, and a caller could not tell it
        from an executed plan."""
        self._write_both()
        rc, out, err = self._dry_run()
        self.assertEqual(rc, 0, out + err)
        fp = self._fingerprint(out)
        plan = compact_memory.plan_full_rotation(
            self.obs_file.read_text(encoding="utf-8"),
            self.tasks_file.read_text(encoding="utf-8"),
            max_observations=6, keep_observations=3,
            max_completed=3, keep_completed=1,
        )
        original_lock = compact_memory.file_lock
        state = {"finished": False}

        def finishing_lock(path, *rest, **kwargs):
            if not state["finished"]:
                # another run finishes the whole plan before the locks
                state["finished"] = True
                compact_memory._apply(plan, self.archive_dir, self.obs_file, self.tasks_file)
            return original_lock(path, *rest, **kwargs)

        with mock.patch.object(compact_memory, "file_lock", finishing_lock):
            rc, out, err = self._apply(expect=fp)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("Nothing to rotate", out)

    def test_the_stale_envelope_names_the_interrupted_run(self):
        """F8: a crash across the halves leaves the finished half outside
        the recomputed plan; the refusal must tell a retrying operator to
        take a fresh dry-run instead of reading "the ledger changed"."""
        self._write_both()
        rc, out, err = self._dry_run()
        fp = self._fingerprint(out)
        plan = compact_memory.plan_full_rotation(
            self.obs_file.read_text(encoding="utf-8"),
            self.tasks_file.read_text(encoding="utf-8"),
            max_observations=6, keep_observations=3,
            max_completed=3, keep_completed=1,
        )
        # the interrupted state: the observations half is done, the tasks half never started
        compact_memory._apply(
            {"observations": plan["observations"], "tasks": None, "fingerprint": "x",
             "observations_present": True, "tasks_present": True},
            self.archive_dir, self.obs_file, self.tasks_file,
        )
        rc, out, err = self._apply(expect=fp)
        self.assertEqual(rc, 1, out)
        self.assertIn("STALE_INPUT", err)
        self.assertIn("interrupted", err.lower())

    def test_a_rehoming_plan_founds_no_header_only_archive(self):
        """F9: a plan that archives nothing (orphan rows re-homed into the
        table) founded a header-only archive and reported an archive
        addition it never made."""
        self.obs_file.write_text(
            _obs_table(4)
            + "\n> [!NOTE]\n> Historical observations compacted into "
              "`.agents/project_knowledge/archive/`.\n\n"
            + "| 2026-12-09 | [runtime] | orphan | an orphan row | none |\n",
            encoding="utf-8", newline="\n",
        )
        argv = [
            "--observations", str(self.obs_file),
            "--tasks", str(self.tasks_file),
            "--archive-dir", str(self.archive_dir),
            "--max-observations", "6", "--keep-observations", "3",
        ]
        with self._captured() as (out, err):
            rc = compact_memory.main(argv)
        self.assertEqual(rc, 0, out.getvalue() + err.getvalue())
        primary = self.obs_file.read_text(encoding="utf-8")
        self.assertIn("| 2026-12-09 | [runtime] | orphan | an orphan row | none |\n",
                      primary.split("> [!NOTE]")[0], "the orphan row is back inside the table")
        self.assertFalse(self.archive_dir.exists(),
                         "a plan that archives nothing must not found an archive")
        self.assertIn("re-homed", out.getvalue())
        self.assertNotIn("appended rows", out.getvalue())

    def test_nothing_rotates_when_keep_holds_every_closed_block(self):
        """F10: with ``keep`` not below the closed count the count rule asked
        for a rotation that had nothing to move; every ungated re-run
        appended a blank line to the archive."""
        self.tasks_file.write_text(
            self._tasks(*[_closed_block(n, n) for n in range(1, 7)]),
            encoding="utf-8", newline="\n",
        )
        argv = [
            "--observations", str(self.obs_file),
            "--tasks", str(self.tasks_file),
            "--archive-dir", str(self.archive_dir),
            "--max-completed-tasks", "3", "--keep-completed-tasks", "6",
        ]
        for _ in range(2):
            with self._captured() as (out, err):
                rc = compact_memory.main(argv)
            self.assertEqual(rc, 0, out.getvalue() + err.getvalue())
            self.assertIn("Tasks: completed tasks within limits, no compaction needed.",
                          out.getvalue())
        self.assertFalse(self.archive_dir.exists())


class TestPlanSpeaksUtf8OnPipes(unittest.TestCase):
    """The plan announcement echoes ledger text — block rows, triage
    signals. On a runner whose pipe locale is cp1252 (a bare Windows Python
    before UTF-8 mode) a row title outside that code page turned the dry-run
    into a UnicodeEncodeError: the confirmation surface of a destructive
    operation crashed on exactly the ledgers that carry non-Latin text
    (found in the W6 round of 2026-12-20; the same class as the matrix
    assembler fix of 856470c, the same remedy). The script runs as a child
    with UTF-8 mode off and a cp1252 pipe locale; both input paths are
    pinned."""

    def test_a_cyrillic_row_title_survives_a_cp1252_pipe(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tasks = root / "tasks.md"
            blocks = [
                "- [x] [agent-a @ 2026-11-01 10:00] Step 0: закрытый шаг с живой гипотезой",
                "  - hypothesis [1]: кириллическая гипотеза, которая никогда не запускалась",
                "",
            ]
            for number in range(1, 7):
                blocks += [
                    f"- [x] [agent-a @ 2026-11-0{number} 10:00] Step {number}: closed step {number}",
                    "",
                ]
            tasks.write_text("# Tasks\n\n" + "\n".join(blocks),
                             encoding="utf-8", newline="\n")
            env = dict(os.environ, PYTHONUTF8="0", PYTHONIOENCODING="cp1252")
            result = subprocess.run(
                [
                    sys.executable, "-X", "utf8=0", "-B",
                    str(SCRIPTS_DIR / "compact_memory.py"), "--dry-run",
                    "--tasks", str(tasks),
                    "--observations", str(root / "absent.md"),
                    "--archive-dir", str(root / "archive"),
                    "--max-completed-tasks", "3", "--keep-completed-tasks", "1",
                ],
                capture_output=True, env=env, timeout=120,
            )
            stderr = result.stderr.decode("utf-8", "replace")
            self.assertEqual(result.returncode, 0, stderr)
            self.assertNotIn("UnicodeEncodeError", stderr)
            self.assertIn("закрытый шаг", result.stdout.decode("utf-8", "replace"))
            self.assertFalse((root / "archive").exists(), "a dry-run writes nothing")


if __name__ == "__main__":
    unittest.main()

