"""
Unit tests for scripts/compact_memory.py (Context Rot Shield & Memory Compactor).
Verifies observation table rotation, task completion archiving, dry-run mode, and archive file creation.
"""

import ast
import contextlib
from datetime import datetime
import io
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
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


if __name__ == "__main__":
    unittest.main()

