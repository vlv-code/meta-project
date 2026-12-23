"""Ledger stage 2 (Step 192): the Assignment format of tasks.md.

Owner model (2026-12-10): an Assignment is a large change and its tasks are
the small changes that complete it. The dispatcher writes the Assignment
into ``tasks.md`` — one row marked ``**Assignment N:**`` with its plan link,
its mode and a status line — and every task row of it stands at column 0
under that row, where every reader of the ledger (``record_step``,
``compact_memory``, ``triage_incident``, the SessionStart hook) already
looks. A heading would end the section those tools read and a nested row
would be invisible to them, so nothing is a heading and nothing is nested.

Three groups: the commands of ``scripts/record_step.py`` (open and close an
Assignment, place a task row under it), the agreement of the other ledger
readers with the format, and the texts that tell agents about it.
"""

from __future__ import annotations

import ast
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import _ledger_file, compact_memory, record_step, triage_incident  # noqa: E402
from tests import _dogfood  # noqa: E402

TASKS = ".agents/project_knowledge/tasks.md"
ARCHIVE = ".agents/project_knowledge/archive/tasks_archive.md"
REGISTRY = ".agents/meta-project.json"

PROJECT = "acme/app"
DISPATCHER_AG = f"{PROJECT}::antigravity::ag-main::agent-intake-dispatcher"
DISPATCHER_ZC = f"{PROJECT}::zcode::zc-main::agent-intake-dispatcher"
DEV = f"{PROJECT}::zcode::zc-main::agent-dev-lead"
# actor -> (role, harness, installation)
ACTORS = {
    DISPATCHER_AG: ("agent-intake-dispatcher", "antigravity", "ag-main"),
    DISPATCHER_ZC: ("agent-intake-dispatcher", "zcode", "zc-main"),
    DEV: ("agent-dev-lead", "zcode", "zc-main"),
}

OPEN_AT = "2026-12-10 15:00"
CLOSE_AT = "2026-12-10 18:00"


def _profile_rel(actor: str) -> str:
    role, _, inst = ACTORS[actor]
    return f".agents/team/{role}-{inst}/profile.md" if inst != "ag-main" else f".agents/team/{role}/profile.md"


def _profile_text(actor: str) -> str:
    role, harness, inst = ACTORS[actor]
    return (
        "---\n"
        f'name: "{role}"\n'
        f'role_id: "{role}"\n'
        f'harness_id: "{harness}"\n'
        f'installation_id: "{inst}"\n'
        f'actor_id: "{actor}"\n'
        "---\n"
        f"# Agent Role Passport: {role}\n\n"
        "## 5. Role Invocation Log (Telemetry)\n"
        "| Date | Initiator | Actor ID | Task / Invocation | Status / Result |\n"
        "| :--- | :--- | :--- | :--- | :--- |\n"
        f"| 2026-11-01 | System / User | {actor} | Role initialization | Role activated |\n"
    )


def _registry(*, chain: bool = False) -> dict:
    roles: dict = {}
    for actor, (role, _, inst) in ACTORS.items():
        roles.setdefault(role, {"bindings": {}})
        roles[role]["bindings"][inst] = {
            "actor_id": actor,
            "status": "active",
            "profile_path": _profile_rel(actor),
        }
    registry = {
        "schema_version": "1.1.0",
        "project_id": PROJECT,
        "installations": {
            "ag-main": {"harness_id": "antigravity", "status": "active"},
            "zc-main": {"harness_id": "zcode", "status": "active"},
        },
        "roles": roles,
        "scenario": {"profile": "active_development"},
    }
    if chain:
        registry["installations"]["zc-main"]["orchestration"] = {
            "native_orchestrator": True,
            "dispatcher_binding": "orchestrator-hosted",
            "interaction_mode": "chain",
        }
        registry["scenario"]["handoff_relay"] = "enabled"
    return registry


def _ledger(*blocks: str) -> str:
    """A template-shaped ledger whose Execution Plan holds ``blocks``, one
    after the other, the way ``record_step`` appends them."""
    return (
        "# Current and Active Project Tasks\n\n"
        "## Team Task Management Rules\n1. Rule one.\n\n---\n\n"
        "## Active Objective\n- **Task:** Ship the loader refactor\n\n---\n\n"
        "## Execution Plan and Checklist\n"
        + "".join(f"{block.rstrip()}\n" for block in blocks)
        + "\n---\n\n## Delegated Subtasks and Blockers\n"
    )


LEGACY_CLOSED = f"- [x] [{DEV} @ 2026-12-08 09:00] Step 40: Older work"
LEGACY_OPEN = (
    f"- [>] [{DEV} @ 2026-12-08 10:00] Step 41: Work in flight\n"
    "  - goal: g\n"
    "  - decided: n/a\n"
    "  - done: n/a\n"
    "  - open: n/a\n"
    "  - next: n\n"
)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


class AssignmentFixtureTest(unittest.TestCase):
    """Temp repository: three roles (the dispatcher on two installations),
    profiles with a telemetry table, a ledger, an archive."""

    def setUp(self) -> None:
        self.temp = tempfile.mkdtemp(prefix="ledger_assignment_")
        self.addCleanup(shutil.rmtree, self.temp, ignore_errors=True)
        self.root = Path(self.temp).resolve()
        self.tasks_path = self.root / TASKS

    def _build(self, *blocks: str, archive: str = "", chain: bool = False) -> None:
        _write(self.root / REGISTRY, json.dumps(_registry(chain=chain), indent=2) + "\n")
        for actor in ACTORS:
            _write(self.root / _profile_rel(actor), _profile_text(actor))
        _write(self.tasks_path, _ledger(*blocks) if blocks else _ledger())
        _write(
            self.root / ARCHIVE,
            "# Archived Completed Tasks\n\n---\n\n" + archive,
        )

    def _run(self, actor: str, *argv: str) -> tuple:
        """The real CLI in-process: (exit code, stdout, stderr)."""
        out, err = io.StringIO(), io.StringIO()
        args = ["--actor-id", actor, *argv, "--repo-root", str(self.root)]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = record_step.main(args)
        return code, out.getvalue(), err.getvalue()

    def _open_assignment(self, title: str = "Ledger stage 2", actor: str = DISPATCHER_ZC, **kw) -> tuple:
        return self._run(actor, "--assignment-open", "--title", title, "--at", OPEN_AT, *kw.get("extra", ()))

    def _lines(self) -> list:
        return self.tasks_path.read_text(encoding="utf-8").split("\n")

    def _index(self, fragment: str) -> int:
        for position, line in enumerate(self._lines()):
            if fragment in line:
                return position
        self.fail(f"no ledger line holds {fragment!r}")

    def _snapshot(self) -> dict:
        return {
            path.relative_to(self.root).as_posix(): path.read_bytes()
            for path in sorted(self.root.rglob("*.md"))
        }

    def _assert_refused(self, outcome: tuple, before: dict, reason: str) -> str:
        code, out, err = outcome
        self.assertEqual(code, 2, f"stderr={err}")
        self.assertIn("[RECORD_STEP_REFUSED]", err)
        self.assertIn(reason, err)
        self.assertEqual(self._snapshot(), before, "a refusal writes nothing")
        # Lane A (defect 02): a refused run may still have taken the ledger
        # lock, and a writer never removes the lock file after release —
        # only a lock whose base file exists may survive a refusal.
        unexpected = [
            str(p.relative_to(self.root))
            for p in self.root.rglob("*.lock")
            if not p.with_name(p.name[: -len(".lock")]).exists()
        ]
        self.assertEqual(sorted(unexpected), [], "only the ledger locks may survive")
        return err


class TestAssignmentOpen(AssignmentFixtureTest):
    def test_the_dispatcher_opens_an_assignment_with_its_plan_its_mode_and_a_status(self) -> None:
        self._build(LEGACY_CLOSED, LEGACY_OPEN)
        _write(self.root / "docs/plans/stage-2.md", "# plan\n")

        code, out, err = self._open_assignment(
            "Ledger stage 2", extra=("--plan", "docs/plans/stage-2.md")
        )

        self.assertEqual(code, 0, err)
        lines = self._lines()
        position = self._index("**Assignment 1:**")
        self.assertEqual(
            lines[position - 1 : position + 4],
            [
                "",
                f"- [>] [{DISPATCHER_ZC} @ {OPEN_AT}] **Assignment 1:** Ledger stage 2",
                "  - plan: docs/plans/stage-2.md",
                "  - mode: route",
                "  - status: open — 0 of 0 tasks closed",
            ],
        )
        self.assertEqual(lines[position - 2], "  - next: n", "after the last legacy block")
        self.assertEqual(lines[position + 4 :], ["", "---", "", "## Delegated Subtasks and Blockers", ""])
        self.assertIn("[OK] Assignment 1 recorded (assignment-open)", out)
        self.assertEqual(
            (self.root / _profile_rel(DISPATCHER_ZC)).read_text(encoding="utf-8"),
            _profile_text(DISPATCHER_ZC),
            "opening writes no telemetry row",
        )

    def test_without_a_plan_the_line_says_so(self) -> None:
        self._build()

        code, out, err = self._open_assignment()

        self.assertEqual(code, 0, err)
        self.assertIn("  - plan: n/a", self._lines())

    def test_in_an_empty_plan_the_assignment_follows_the_heading_without_a_double_blank(self) -> None:
        self._build()

        code, out, err = self._open_assignment()

        self.assertEqual(code, 0, err)
        lines = self._lines()
        heading = lines.index("## Execution Plan and Checklist")
        self.assertEqual(lines[heading + 1 : heading + 3], ["", lines[self._index("**Assignment 1:**")]])

    def test_only_the_dispatcher_opens_an_assignment(self) -> None:
        self._build(LEGACY_CLOSED)
        before = self._snapshot()

        self._assert_refused(
            self._open_assignment(actor=DEV), before, "only the dispatcher opens an Assignment"
        )
        code, out, err = self._open_assignment(actor=DISPATCHER_AG)
        self.assertEqual(code, 0, err)
        self.assertEqual(
            self._lines()[self._index("**Assignment 1:**")],
            f"- [>] [{DISPATCHER_AG} @ {OPEN_AT}] **Assignment 1:** Ledger stage 2",
        )

    def test_an_assignment_needs_a_title(self) -> None:
        self._build()
        before = self._snapshot()

        self._assert_refused(
            self._run(DISPATCHER_ZC, "--assignment-open", "--at", OPEN_AT), before, "--title must be provided"
        )

    def test_the_mode_must_be_route_or_chain(self) -> None:
        self._build()
        before = self._snapshot()

        self._assert_refused(
            self._open_assignment(extra=("--mode", "sideways")), before, "--mode must be route or chain"
        )

    def test_a_stated_mode_is_the_mode_of_this_assignment(self) -> None:
        self._build()

        code, out, err = self._open_assignment(extra=("--mode", "chain"))

        self.assertEqual(code, 0, err)
        self.assertIn("  - mode: chain", self._lines())

    def test_without_a_mode_the_effective_mode_of_the_installation_is_written(self) -> None:
        for chain, expected in ((False, "route"), (True, "chain")):
            with self.subTest(chain=chain):
                self._build(chain=chain)

                code, out, err = self._open_assignment()

                self.assertEqual(code, 0, err)
                self.assertIn(f"  - mode: {expected}", self._lines())

    def test_a_plan_path_that_names_no_file_is_refused(self) -> None:
        self._build()
        before = self._snapshot()

        self._assert_refused(
            self._open_assignment(extra=("--plan", "docs/plans/missing.md")),
            before,
            "--plan names no file of the repository",
        )
        code, out, err = self._open_assignment(extra=("--plan", "https://example.test/plan"))
        self.assertEqual(code, 0, err)
        self.assertIn("  - plan: https://example.test/plan", self._lines())

    def test_assignment_numbers_continue_over_the_live_file_and_the_archive(self) -> None:
        self._build(archive=f"- [x] [{DISPATCHER_ZC} @ 2026-11-01 09:00] **Assignment 4:** Old lane\n")

        code, out, err = self._open_assignment()

        self.assertEqual(code, 0, err)
        text = "\n".join(self._lines())
        self.assertIn("**Assignment 5:**", text)
        self.assertNotIn("**Assignment 4:**", text, "the archived Assignment stays in the archive")

    def test_dry_run_prints_the_rows_and_writes_nothing(self) -> None:
        self._build()
        before = self._snapshot()

        code, out, err = self._run(DISPATCHER_ZC, "--assignment-open", "--title", "T", "--at", OPEN_AT, "--dry-run")

        self.assertEqual(code, 0, err)
        self.assertIn("[DRY-RUN] no files written", out)
        self.assertIn("**Assignment 1:** T", out)
        self.assertIn("  - mode: route", out)
        self.assertEqual(self._snapshot(), before)

    def test_json_names_the_assignment_and_its_lines(self) -> None:
        self._build()

        code, out, err = self._run(
            DISPATCHER_ZC, "--assignment-open", "--title", "T", "--at", OPEN_AT, "--json"
        )

        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(
            payload,
            {
                "ok": True,
                "mode": "assignment-open",
                "assignment": 1,
                "actor_id": DISPATCHER_ZC,
                "tasks_file": str(self.tasks_path),
                "profile_file": None,
                "task_row": f"- [>] [{DISPATCHER_ZC} @ {OPEN_AT}] **Assignment 1:** T",
                "lines": [
                    "  - plan: n/a",
                    "  - mode: route",
                    "  - status: open — 0 of 0 tasks closed",
                ],
                "telemetry_row": None,
            },
        )


class TestTaskRowsUnderAnAssignment(AssignmentFixtureTest):
    def _open_step(
        self, title: str, actor: str = DEV, extra: tuple = (), at: str = "2026-12-10 15:10"
    ) -> tuple:
        return self._run(
            actor, "--open", "--title", title, "--goal", "g", "--next", "n", "--at", at, *extra
        )

    def test_a_new_step_lands_under_the_newest_open_assignment_and_is_counted(self) -> None:
        self._build(LEGACY_CLOSED, LEGACY_OPEN)
        self._open_assignment()

        code, out, err = self._open_step("Assignment rows in record_step")

        self.assertEqual(code, 0, err)
        lines = self._lines()
        status = self._index("**Assignment 1:**") + 3
        self.assertEqual(lines[status], "  - status: open — 0 of 1 tasks closed")
        self.assertEqual(lines[status + 1], f"- [>] [{DEV} @ 2026-12-10 15:10] Step 42: Assignment rows in record_step")
        self.assertEqual(lines[status + 2], "  - goal: g")
        self.assertIn("[OK] Step 42 recorded (open)", out)

    def test_an_older_open_assignment_is_chosen_only_by_name(self) -> None:
        self._build()
        self._open_assignment("First")
        self._run(
            DISPATCHER_ZC, "--assignment-open", "--title", "Second", "--at", "2026-12-10 15:01"
        )

        code, out, err = self._open_step("Under the second")
        self.assertEqual(code, 0, err)
        code, out, err = self._open_step("Under the first", extra=("--assignment", "1"))
        self.assertEqual(code, 0, err)

        lines = self._lines()
        first, second = self._index("**Assignment 1:**"), self._index("**Assignment 2:**")
        self.assertEqual(
            lines[first + 4], f"- [>] [{DEV} @ 2026-12-10 15:10] Step 2: Under the first"
        )
        self.assertEqual(
            lines[second + 4], f"- [>] [{DEV} @ 2026-12-10 15:10] Step 1: Under the second"
        )
        self.assertEqual(lines[first + 3], "  - status: open — 0 of 1 tasks closed")
        self.assertEqual(lines[second + 3], "  - status: open — 0 of 1 tasks closed")

    def test_a_closed_assignment_takes_no_new_task(self) -> None:
        self._build()
        self._open_assignment()
        self._run(
            DISPATCHER_ZC, "--assignment-close", "1", "--summary", "Empty lane", "--at", CLOSE_AT
        )
        self._run(DISPATCHER_ZC, "--assignment-open", "--title", "Second", "--at", "2026-12-10 18:01")
        before = self._snapshot()

        self._assert_refused(
            self._open_step("Late task", extra=("--assignment", "1")), before, "Assignment 1 is closed"
        )

    def test_when_the_newest_assignment_is_closed_a_step_needs_a_name(self) -> None:
        self._build()
        self._open_assignment()
        self._run(
            DISPATCHER_ZC, "--assignment-close", "1", "--summary", "Empty lane", "--at", CLOSE_AT
        )
        before = self._snapshot()

        self._assert_refused(
            self._open_step("Stray task"), before, "the newest Assignment 1 is closed"
        )

    def test_an_unknown_assignment_number_is_refused(self) -> None:
        self._build()
        before = self._snapshot()

        self._assert_refused(
            self._open_step("Nowhere", extra=("--assignment", "7")), before, "no row mentions 'Assignment 7:'"
        )

    def test_without_any_assignment_a_step_lands_where_it_always_did(self) -> None:
        self._build(LEGACY_CLOSED, LEGACY_OPEN)

        code, out, err = self._open_step("Plain step")

        self.assertEqual(code, 0, err)
        lines = self._lines()
        position = self._index("Step 42: Plain step")
        self.assertEqual(lines[position - 1], "  - next: n")
        self.assertNotIn("**Assignment", "\n".join(lines))

    def test_a_step_whose_title_mentions_an_assignment_is_no_assignment_row(self) -> None:
        self._build()
        self._open_assignment()

        code, out, err = self._open_step("Closes Assignment 1: the engine")

        self.assertEqual(code, 0, err)
        code, out, err = self._run(
            DISPATCHER_ZC, "--assignment-close", "1", "--summary", "S", "--at", CLOSE_AT
        )
        self.assertEqual(code, 2, err)
        self.assertIn("Assignment 1 still holds open work", err)
        self.assertNotIn("recorded twice", err, "the mention in a step title is no Assignment row")

    def test_closing_a_step_updates_the_status_of_its_assignment(self) -> None:
        self._build()
        self._open_assignment()
        self._open_step("Engine")

        code, out, err = self._run(DEV, "--close", "1", "--summary", "Engine done", "--at", CLOSE_AT)

        self.assertEqual(code, 0, err)
        self.assertIn("  - status: open — 1 of 1 tasks closed", self._lines())

    def test_a_step_done_in_one_command_counts_as_closed(self) -> None:
        self._build()
        self._open_assignment()

        code, out, err = self._run(
            DEV, "--done", "--title", "Small fix", "--summary", "Fixed", "--at", CLOSE_AT
        )

        self.assertEqual(code, 0, err)
        lines = self._lines()
        self.assertIn("  - status: open — 1 of 1 tasks closed", lines)
        self.assertIn(f"- [x] [{DEV} @ {CLOSE_AT}] Step 1: Small fix", lines)


class TestAssignmentClose(AssignmentFixtureTest):
    def _close_assignment(self, number: str = "1", actor: str = DISPATCHER_ZC, summary: str = "Lane done") -> tuple:
        return self._run(actor, "--assignment-close", number, "--summary", summary, "--at", CLOSE_AT)

    def test_an_assignment_closes_when_all_its_tasks_are_closed(self) -> None:
        self._build()
        self._open_assignment()
        self._run(
            DEV, "--open", "--title", "Engine", "--goal", "g", "--next", "n", "--at", "2026-12-10 15:10"
        )
        before = self._snapshot()
        err = self._assert_refused(self._close_assignment(), before, "Assignment 1 still holds open work")
        self.assertIn("Step 1: Engine", err, "the refusal names the open task")
        self._run(DEV, "--close", "1", "--summary", "Engine done", "--at", "2026-12-10 16:00")

        code, out, err = self._close_assignment()

        self.assertEqual(code, 0, err)
        lines = self._lines()
        self.assertEqual(
            lines[self._index("**Assignment 1:**") : self._index("**Assignment 1:**") + 4],
            [
                f"- [x] [{DISPATCHER_ZC} @ {OPEN_AT}] **Assignment 1:** Ledger stage 2",
                "  - plan: n/a",
                "  - mode: route",
                "  - status: closed — 1 of 1 tasks closed",
            ],
        )
        self.assertIn("[OK] Assignment 1 recorded (assignment-close)", out)
        dispatcher_profile = (self.root / _profile_rel(DISPATCHER_ZC)).read_text(encoding="utf-8")
        self.assertIn(f"| 2026-12-10 | User | {DISPATCHER_ZC} | Lane done | DONE |", dispatcher_profile)
        self.assertEqual(
            dispatcher_profile.count("Lane done"), 1, "strictly one telemetry row per closed Assignment"
        )
        self.assertEqual(
            triage_incident.detect_telemetry_silence(self.tasks_path, self.root),
            [],
            "a closed Assignment with its telemetry row is not telemetry-silent",
        )

    def test_a_probe_under_the_assignment_blocks_the_close(self) -> None:
        self._build()

        code, out, err = self._run(
            DISPATCHER_ZC, "--assignment-open", "--title", "T", "--at", OPEN_AT
        )
        self.assertEqual(code, 0, err)
        _write(
            self.tasks_path,
            self.tasks_path.read_text(encoding="utf-8").replace(
                "  - status: open — 0 of 0 tasks closed\n",
                "  - status: open — 0 of 1 tasks closed\n"
                "- [?] PROBE: [someone @ 2026-12-10] DIAG-9: a guess with a discriminator\n",
            ),
        )
        before = self._snapshot()

        self._assert_refused(self._close_assignment(), before, "Assignment 1 still holds open work")

    def test_only_the_actor_that_opened_the_assignment_closes_it(self) -> None:
        self._build()
        self._open_assignment()
        before = self._snapshot()

        self._assert_refused(self._close_assignment(actor=DISPATCHER_AG), before, "belongs to another actor")

    def test_a_second_close_is_refused(self) -> None:
        self._build()
        self._open_assignment()
        code, out, err = self._close_assignment()
        self.assertEqual(code, 0, err)
        before = self._snapshot()

        self._assert_refused(self._close_assignment(), before, "Assignment 1 row is not in-flight")

    def test_closing_needs_a_summary(self) -> None:
        self._build()
        self._open_assignment()
        before = self._snapshot()

        self._assert_refused(
            self._run(DISPATCHER_ZC, "--assignment-close", "1", "--at", CLOSE_AT),
            before,
            "--summary must be provided",
        )

    def test_an_unknown_assignment_cannot_be_closed(self) -> None:
        self._build()
        before = self._snapshot()

        self._assert_refused(self._close_assignment("3"), before, "no row mentions 'Assignment 3:'")

    def test_an_assignment_recorded_twice_cannot_be_closed(self) -> None:
        self._build()
        self._open_assignment()
        lines = self._lines()
        row = self._index("**Assignment 1:**")
        _write(self.tasks_path, "\n".join(lines[: row + 1] + [lines[row]] + lines[row + 1 :]))
        before = self._snapshot()

        self._assert_refused(self._close_assignment(), before, "Assignment 1 is recorded twice")

    def test_a_telemetry_row_that_already_names_the_assignment_blocks_the_close(self) -> None:
        self._build()
        self._open_assignment()
        profile = self.root / _profile_rel(DISPATCHER_ZC)
        _write(
            profile,
            _profile_text(DISPATCHER_ZC)
            + f"| 2026-12-10 | User | {DISPATCHER_ZC} | Assignment 1: already told | DONE |\n",
        )
        before = self._snapshot()

        self._assert_refused(self._close_assignment(), before, "telemetry row already mentions Assignment 1")


class TestFlagValidation(AssignmentFixtureTest):
    def test_assignment_needs_open_or_done_and_a_positive_number(self) -> None:
        self._build()
        before = self._snapshot()

        self._assert_refused(
            self._run(DEV, "--close", "1", "--title", "T", "--summary", "S", "--assignment", "1"),
            before,
            "--assignment N names the open Assignment",
        )
        self._assert_refused(
            self._run(DEV, "--open", "--title", "T", "--goal", "g", "--next", "n", "--assignment", "0"),
            before,
            "--assignment N names the open Assignment",
        )

    def test_assignment_close_needs_a_positive_number(self) -> None:
        self._build()
        before = self._snapshot()

        self._assert_refused(
            self._run(DISPATCHER_ZC, "--assignment-close", "0", "--summary", "S"),
            before,
            "--assignment-close N must be a positive Assignment number",
        )


class TestAssignmentModeChange(AssignmentFixtureTest):
    """Owner decision of 2026-12-11 (Step 205): the dispatcher that wrote the
    task knows of a mode conflict inside an open Assignment, and when the user
    names the mode or the dispatcher judges it more optimal it changes the
    current record — the ``mode:`` line. Fail-closed like the close."""

    def _change_mode(self, *extra: str, number: str = "1", actor: str = DISPATCHER_ZC) -> tuple:
        return self._run(actor, "--assignment-mode", number, *extra, "--at", CLOSE_AT)

    def test_the_dispatcher_that_opened_the_assignment_changes_its_mode(self) -> None:
        self._build()
        self._open_assignment()
        self._run(
            DEV, "--open", "--title", "Engine", "--goal", "g", "--next", "n", "--at", "2026-12-10 15:10"
        )
        dev_profile_before = (self.root / _profile_rel(DEV)).read_bytes()

        code, out, err = self._change_mode("--mode", "chain", "--summary", "A chain of three roles")

        self.assertEqual(code, 0, err)
        row = self._index("**Assignment 1:**")
        self.assertEqual(
            self._lines()[row : row + 4],
            [
                f"- [>] [{DISPATCHER_ZC} @ {OPEN_AT}] **Assignment 1:** Ledger stage 2",
                "  - plan: n/a",
                "  - mode: chain",
                "  - status: open — 0 of 1 tasks closed",
            ],
        )
        self.assertIn("[OK] Assignment 1 recorded (assignment-mode)", out)
        dispatcher_profile = (self.root / _profile_rel(DISPATCHER_ZC)).read_text(encoding="utf-8")
        self.assertIn(
            f"| 2026-12-10 | User | {DISPATCHER_ZC} | A chain of three roles | DONE |",
            dispatcher_profile,
        )
        self.assertEqual(
            (self.root / _profile_rel(DEV)).read_bytes(), dev_profile_before,
            "the telemetry of another role is not touched",
        )
        # The Assignment takes its tasks as before, under the new mode.
        code, out, err = self._run(
            DEV, "--open", "--title", "Second", "--goal", "g", "--next", "n",
            "--assignment", "1", "--at", "2026-12-10 15:20",
        )
        self.assertEqual(code, 0, err)

    def test_only_the_dispatcher_changes_the_mode(self) -> None:
        self._build()
        self._open_assignment()
        before = self._snapshot()

        self._assert_refused(
            self._change_mode("--mode", "chain", "--summary", "S", actor=DEV),
            before,
            "only the dispatcher changes the mode of an Assignment",
        )

    def test_only_the_actor_that_opened_the_assignment_changes_its_mode(self) -> None:
        self._build()
        self._open_assignment()
        before = self._snapshot()

        self._assert_refused(
            self._change_mode("--mode", "chain", "--summary", "S", actor=DISPATCHER_AG),
            before,
            "Assignment 1 row belongs to another actor",
        )

    def test_a_closed_assignment_keeps_its_mode(self) -> None:
        self._build()
        self._open_assignment()
        self._run(DISPATCHER_ZC, "--assignment-close", "1", "--summary", "Done", "--at", CLOSE_AT)
        before = self._snapshot()

        self._assert_refused(
            self._change_mode("--mode", "chain", "--summary", "S"), before,
            "Assignment 1 row is not in-flight",
        )

    def test_an_unknown_assignment_is_refused(self) -> None:
        self._build()
        before = self._snapshot()

        self._assert_refused(
            self._change_mode("--mode", "chain", "--summary", "S", number="3"), before,
            "no row mentions 'Assignment 3:'",
        )

    def test_an_assignment_recorded_twice_keeps_its_mode(self) -> None:
        self._build()
        self._open_assignment()
        lines = self._lines()
        row = self._index("**Assignment 1:**")
        _write(self.tasks_path, "\n".join(lines[: row + 1] + [lines[row]] + lines[row + 1 :]))
        before = self._snapshot()

        self._assert_refused(
            self._change_mode("--mode", "chain", "--summary", "S"), before,
            "Assignment 1 is recorded twice",
        )

    def test_the_new_mode_must_be_route_or_chain(self) -> None:
        self._build()
        self._open_assignment()
        before = self._snapshot()

        self._assert_refused(
            self._change_mode("--mode", "hybrid", "--summary", "S"), before,
            "--mode must be route or chain",
        )

    def test_the_mode_is_required(self) -> None:
        self._build()
        self._open_assignment()
        before = self._snapshot()

        self._assert_refused(
            self._change_mode("--summary", "S"), before, "--assignment-mode requires --mode"
        )

    def test_a_mode_change_needs_a_summary(self) -> None:
        self._build()
        self._open_assignment()
        before = self._snapshot()

        self._assert_refused(
            self._change_mode("--mode", "chain"), before, "--summary must be provided"
        )

    def test_assignment_mode_needs_a_positive_number(self) -> None:
        self._build()
        before = self._snapshot()

        self._assert_refused(
            self._change_mode("--mode", "chain", "--summary", "S", number="0"), before,
            "--assignment-mode N must be a positive Assignment number",
        )

    def test_the_mode_the_assignment_already_has_changes_nothing(self) -> None:
        self._build()
        self._open_assignment()
        before = self._snapshot()

        self._assert_refused(
            self._change_mode("--mode", "route", "--summary", "S"), before,
            "Assignment 1 already runs route",
        )

    def test_a_summary_naming_a_row_label_is_refused_so_a_close_still_works(self) -> None:
        # The close commands read a telemetry row that names "Assignment N:"
        # or "Step N:" as a double close. A mode change may happen many times,
        # so its summary must not carry such a label.
        self._build()
        self._open_assignment()
        before = self._snapshot()

        self._assert_refused(
            self._change_mode("--mode", "chain", "--summary", "Assignment 1: switched"), before,
            "the summary carries the label 'Assignment 1:'",
        )
        self._assert_refused(
            self._change_mode("--mode", "chain", "--summary", "Closes Step 4: done"), before,
            "the summary carries the label 'Step 4:'",
        )
        code, out, err = self._run(
            DISPATCHER_ZC, "--assignment-close", "1", "--summary", "Done", "--at", CLOSE_AT
        )
        self.assertEqual(code, 0, err)

    def test_an_assignment_without_a_mode_line_keeps_its_bytes(self) -> None:
        self._build()
        self._open_assignment()
        _write(
            self.tasks_path,
            self.tasks_path.read_text(encoding="utf-8").replace("  - mode: route\n", ""),
        )
        before = self._snapshot()

        self._assert_refused(
            self._change_mode("--mode", "chain", "--summary", "S"), before,
            "Assignment 1 carries no mode line",
        )

    def test_the_assignment_flag_does_not_belong_to_a_mode_change(self) -> None:
        self._build()
        self._open_assignment()
        before = self._snapshot()

        self._assert_refused(
            self._change_mode("--mode", "chain", "--summary", "S", "--assignment", "1"), before,
            "--assignment N names the open Assignment",
        )

    def test_dry_run_prints_the_line_and_writes_nothing(self) -> None:
        self._build()
        self._open_assignment()
        before = self._snapshot()

        code, out, err = self._change_mode("--mode", "chain", "--summary", "S", "--dry-run")

        self.assertEqual(code, 0, err)
        self.assertIn("[DRY-RUN] no files written", out)
        self.assertIn("assignment_line:   - mode: chain", out)
        self.assertIn(f"| 2026-12-10 | User | {DISPATCHER_ZC} | S | DONE |", out)
        self.assertEqual(self._snapshot(), before)

    def test_json_names_the_assignment_its_previous_mode_and_its_lines(self) -> None:
        self._build()
        self._open_assignment()

        code, out, err = self._change_mode("--mode", "chain", "--summary", "S", "--json")

        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(payload["mode"], "assignment-mode")
        self.assertEqual((payload["assignment"], payload["previous_mode"]), (1, "route"))
        self.assertEqual(
            payload["lines"],
            ["  - plan: n/a", "  - mode: chain", "  - status: open — 0 of 0 tasks closed"],
        )
        self.assertIn("  - mode: chain", self._lines())


class TestAssignmentNumbersCountRows(AssignmentFixtureTest):
    """The mention-safe numbering (Step 205): the next Assignment number
    counts Assignment rows — the author stamp and the ``**Assignment N:**``
    marker the close command reads — never a mention of the pattern."""

    def test_a_mention_in_a_step_title_eats_no_number(self) -> None:
        self._build()
        self._open_assignment()
        self._run(
            DEV, "--open", "--title", "Prepare Assignment 9 of the roadmap", "--goal", "g",
            "--next", "n", "--at", "2026-12-10 15:10",
        )

        code, out, err = self._open_assignment("Second")

        self.assertEqual(code, 0, err)
        text = "\n".join(self._lines())
        self.assertIn("**Assignment 2:** Second", text)
        self.assertNotIn("**Assignment 10:**", text)

    def test_a_mention_in_a_checkpoint_line_eats_no_number(self) -> None:
        self._build()
        self._run(
            DEV, "--open", "--title", "T", "--goal", "g", "--decided",
            "Assignment 12 was split in two", "--next", "n", "--at", "2026-12-10 15:10",
        )

        code, out, err = self._open_assignment()

        self.assertEqual(code, 0, err)
        text = "\n".join(self._lines())
        self.assertIn("**Assignment 1:** Ledger stage 2", text)
        self.assertNotIn("**Assignment 13:**", text)

    def test_a_mention_in_the_archive_eats_no_number_and_a_row_counts(self) -> None:
        archive = (
            f"- [x] [{DEV} @ 2026-11-01 09:00] Step 30: Archive Assignment 77 of the old plan\n"
            "  - goal: Assignment 78 was mentioned here\n"
            f"- [x] [{DISPATCHER_ZC} @ 2026-11-01 10:00] **Assignment 4:** Old lane\n"
        )
        self._build(archive=archive)

        code, out, err = self._open_assignment()

        self.assertEqual(code, 0, err)
        text = "\n".join(self._lines())
        self.assertIn("**Assignment 5:**", text)
        self.assertNotIn("**Assignment 79:**", text)

    def test_the_numbering_counts_the_rows_the_close_command_finds(self) -> None:
        self._build()
        self._open_assignment()
        text = self.tasks_path.read_text(encoding="utf-8")

        self.assertEqual([row[1] for row in _ledger_file.find_assignment_rows(text.split("\n"))], [1])
        self.assertEqual(_ledger_file.next_assignment_number(text, None), 2)

    def test_a_marker_without_an_author_stamp_is_no_assignment_row(self) -> None:
        text = _ledger("- [>] **Assignment 3:** typed by hand")

        self.assertEqual(_ledger_file.find_assignment_rows(text.split("\n")), [])
        self.assertEqual(_ledger_file.next_assignment_number(text, None), 1)

    def test_an_indented_marker_is_no_assignment_row(self) -> None:
        text = _ledger(
            "- [>] [a @ 2026-12-10 10:00] Step 1: T\n  - goal: **Assignment 6:** nested\n"
        )

        self.assertEqual(_ledger_file.next_assignment_number(text, None), 1)


class TestStepNumbers(AssignmentFixtureTest):
    def test_an_explicit_step_number_that_exists_is_refused(self) -> None:
        self._build(LEGACY_CLOSED, archive=f"- [x] [{DEV} @ 2026-11-01 09:00] Step 7: Archived\n")
        before = self._snapshot()

        self._assert_refused(
            self._run(DEV, "--done", "--title", "T", "--summary", "S", "--step", "40"),
            before,
            "Step 40 is already recorded",
        )
        self._assert_refused(
            self._run(DEV, "--done", "--title", "T", "--summary", "S", "--step", "7"),
            before,
            "Step 7 is already recorded",
        )

    def test_an_explicit_step_number_may_skip_ahead_and_the_next_one_follows_it(self) -> None:
        self._build(LEGACY_CLOSED)

        code, out, err = self._run(DEV, "--done", "--title", "T", "--summary", "S", "--step", "99")
        self.assertEqual(code, 0, err)
        code, out, err = self._run(DEV, "--done", "--title", "T2", "--summary", "S")

        self.assertEqual(code, 0, err)
        self.assertIn("[OK] Step 100 recorded (done)", out)


class TestStepNumbersCountRows(AssignmentFixtureTest):
    """The second unit remainders (Step 211): the next step number counts
    step rows — a top-level row whose text leads with ``Step <N>``, with or
    without an author stamp — of the live ledger and of the archive, never a
    mention of a numbered step."""

    def _step(self, number: int, title: str = "T", actor: str = DEV) -> str:
        return f"- [x] [{actor} @ 2026-12-08 09:00] Step {number}: {title}"

    def test_a_mention_in_a_checkpoint_line_eats_no_number(self) -> None:
        text = _ledger(self._step(2), "- [>] [a @ 2026-12-08 10:00] Step 3: T\n  - open: Step 900 comes later\n")

        self.assertEqual(_ledger_file.next_step_number(text, None), 4)

    def test_a_mention_in_a_step_title_eats_no_number(self) -> None:
        text = _ledger(self._step(2), self._step(3, "closes what the plan calls Step 400"))

        self.assertEqual(_ledger_file.next_step_number(text, None), 4)

    def test_a_mention_in_the_archive_eats_no_number(self) -> None:
        archive = "## Notes\nThe old log closed Step 77 of the roadmap.\n"

        self.assertEqual(_ledger_file.next_step_number(_ledger(self._step(3)), archive), 4)

    def test_a_row_of_the_archive_reserves_its_number(self) -> None:
        archive = f"- [x] [{DEV} @ 2026-11-01 09:00] Step 7: Archived\nNote on Step 800.\n"

        self.assertEqual(_ledger_file.next_step_number(_ledger(self._step(3)), archive), 8)

    def test_the_boundary_is_the_highest_row_not_a_mention_of_the_next_number(self) -> None:
        text = _ledger(self._step(2), "  - goal: Step 8 is planned") + "Step 8 is planned\n"

        self.assertEqual(_ledger_file.next_step_number(text, self._step(7)), 8)

    def test_a_row_with_a_word_before_its_colon_counts(self) -> None:
        # A row of the live ledger: "Step 129 (Steward closeout): ...".
        text = _ledger(self._step(2), f"- [x] [{DEV} @ 2026-12-08 09:00] Step 129 (Steward closeout): by lanes")

        self.assertEqual(_ledger_file.next_step_number(text, None), 130)

    def test_a_numbered_row_without_an_author_stamp_reserves_its_number(self) -> None:
        text = _ledger(self._step(3), "- [x] Step 50: typed by hand")

        self.assertEqual(_ledger_file.next_step_number(text, None), 51)

    def test_an_example_row_with_a_placeholder_stamp_counts(self) -> None:
        # The tasks template ships its example steps with a placeholder for
        # the stamp: the first step of a fresh project stays where it was.
        text = _ledger("- [ ] [{{ACTOR_ID}} @ {{CURRENT_DATE}}] Step 4: Recording observations")

        self.assertEqual(_ledger_file.next_step_number(text, None), 5)

    def test_an_indented_numbered_row_is_no_step_row(self) -> None:
        text = _ledger(
            "- [>] [a @ 2026-12-08 10:00] Step 3: T\n  - [x] [b @ 2026-12-08 11:00] Step 50: nested\n"
        )

        self.assertEqual(_ledger_file.next_step_number(text, None), 4)

    def test_a_longer_number_is_not_read_by_its_prefix(self) -> None:
        self.assertEqual(_ledger_file.next_step_number(_ledger(self._step(1290)), None), 1291)
        self.assertEqual(_ledger_file.next_step_number(_ledger(self._step(3), self._step(30)), None), 31)

    def test_a_bare_line_is_no_row(self) -> None:
        self.assertEqual(_ledger_file.next_step_number("", None), 1)
        self.assertEqual(_ledger_file.next_step_number("Step 5: a bare line\n", "Step 2: another"), 1)
        self.assertEqual(_ledger_file.next_step_number("- Step 5: a bullet without a status box", None), 1)

    def test_the_cli_numbers_the_next_step_from_the_rows(self) -> None:
        self._build(
            LEGACY_CLOSED,
            f"- [>] [{DEV} @ 2026-12-08 10:00] Step 41: In flight\n  - open: Step 900 comes later\n",
            archive="The old log closed Step 77 of the roadmap.\n",
        )

        code, out, err = self._run(DEV, "--done", "--title", "T", "--summary", "S")

        self.assertEqual(code, 0, err)
        self.assertIn("[OK] Step 42 recorded (done)", out)
        self.assertNotIn("Step 901:", "\n".join(self._lines()))

    def test_the_cli_takes_the_number_of_an_archived_row(self) -> None:
        self._build(LEGACY_CLOSED, archive=f"- [x] [{DEV} @ 2026-11-01 09:00] Step 99: Archived\n")

        code, out, err = self._run(DEV, "--done", "--title", "T", "--summary", "S")

        self.assertEqual(code, 0, err)
        self.assertIn("[OK] Step 100 recorded (done)", out)

    def test_the_explicit_step_guard_still_refuses_a_hand_row_without_a_stamp(self) -> None:
        self._build(LEGACY_CLOSED, "- [x] Step 50: typed by hand")
        before = self._snapshot()

        self._assert_refused(
            self._run(DEV, "--done", "--title", "T", "--summary", "S", "--step", "50"),
            before,
            "Step 50 is already recorded",
        )
        # The guard and the numbering read the same row: the number stays taken.
        code, out, err = self._run(DEV, "--done", "--title", "T", "--summary", "S")
        self.assertEqual(code, 0, err)
        self.assertIn("[OK] Step 51 recorded (done)", out)


def _closed(number: int, actor: str = DEV) -> str:
    return f"- [x] [{actor} @ 2026-12-10 16:00] Step {number}: Part {number}"


def _assignment(number: int, status: str | None, *rows: str, closed: bool = False) -> str:
    """An Assignment block the way a hand edit or a repair outside the tool
    can leave it: its status line says whatever ``status`` gives (None: no
    line), whatever the rows under it say."""
    lines = [
        f"- [{'x' if closed else '>'}] [{DISPATCHER_ZC} @ {OPEN_AT}] **Assignment {number}:** Lane {number}",
        "  - plan: n/a",
        "  - mode: route",
    ]
    if status is not None:
        lines.append(f"  - status: {status}")
    return "".join(line + "\n" for line in lines) + "".join(row + "\n" for row in rows)


class TestStatusRecount(AssignmentFixtureTest):
    """The second unit remainders (Step 211; weak_spots Step 192 point d): the
    ``status:`` line of an Assignment is derived from its rows, and a change
    of the rows outside the tool leaves it stale. Every write of the tool
    makes every line of the live ledger true again, and ``--assignment-recount``
    does it on demand."""

    FIVE = tuple(_closed(number) for number in range(41, 46))
    STALE = "open — 6 of 6 tasks closed"
    TRUE = "open — 5 of 5 tasks closed"

    def _status(self, number: int) -> str:
        lines = self._lines()
        row = self._index(f"**Assignment {number}:**")
        block = lines[row + 1 : _ledger_file._subline_block_end(lines, row, len(lines))]
        return next(line for line in block if line.strip().startswith("- status:"))

    def _recount(self, *extra: str, actor: str = DEV) -> tuple:
        return self._run(actor, "--assignment-recount", *extra)

    def _two_units(self) -> None:
        open_step = (
            f"- [>] [{DEV} @ 2026-12-10 16:00] Step 50: In flight\n"
            "  - goal: g\n  - decided: n/a\n  - done: n/a\n  - open: n/a\n  - next: n\n"
        )
        self._build(
            _assignment(1, "open — 0 of 1 tasks closed", open_step),
            _assignment(2, self.STALE, *self.FIVE),
        )

    def test_a_line_that_overcounts_the_rows_is_recounted(self) -> None:
        self._build(_assignment(1, self.STALE, *self.FIVE))

        code, out, err = self._recount("--json")

        self.assertEqual(code, 0, err)
        self.assertEqual(self._status(1), f"  - status: {self.TRUE}")
        payload = json.loads(out)
        self.assertEqual(payload["mode"], "assignment-recount")
        self.assertEqual((payload["checked"], payload["stale"]), (1, 1))
        self.assertEqual(
            payload["recounted"],
            [{"assignment": 1, "written": self.STALE, "status": self.TRUE}],
        )
        self.assertTrue(payload["written"])

    def test_a_row_flipped_by_hand_is_counted(self) -> None:
        self._build(_assignment(1, "open — 2 of 3 tasks closed", *self.FIVE[:3]))

        code, out, err = self._recount()

        self.assertEqual(code, 0, err)
        self.assertEqual(self._status(1), "  - status: open — 3 of 3 tasks closed")

    def test_a_row_added_by_hand_is_counted(self) -> None:
        self._build(_assignment(1, "open — 0 of 0 tasks closed", LEGACY_OPEN.rstrip("\n")))

        code, out, err = self._recount()

        self.assertEqual(code, 0, err)
        self.assertEqual(self._status(1), "  - status: open — 0 of 1 tasks closed")

    def test_a_missing_status_line_is_written_under_the_row(self) -> None:
        self._build(_assignment(1, None, *self.FIVE[:2]))

        code, out, err = self._recount()

        self.assertEqual(code, 0, err)
        row = self._index("**Assignment 1:**")
        self.assertEqual(
            self._lines()[row + 1 : row + 4],
            ["  - plan: n/a", "  - mode: route", "  - status: open — 2 of 2 tasks closed"],
        )
        self.assertIn("Assignment 1: 'no status line' -> 'open — 2 of 2 tasks closed'", out)

    def test_a_missing_line_under_the_first_unit_does_not_disturb_the_second(self) -> None:
        self._build(_assignment(1, None, *self.FIVE[:2]), _assignment(2, self.STALE, *self.FIVE))
        count_before = len(self._lines())

        code, out, err = self._recount("--json")

        self.assertEqual(code, 0, err)
        self.assertEqual(self._status(1), "  - status: open — 2 of 2 tasks closed")
        row = self._index("**Assignment 2:**")
        self.assertEqual(
            self._lines()[row + 1 : row + 5],
            ["  - plan: n/a", "  - mode: route", f"  - status: {self.TRUE}", self.FIVE[0]],
            "the second unit is recounted in place, line for line",
        )
        self.assertEqual(len(self._lines()), count_before + 1, "one line added: the one that was missing")
        self.assertEqual([change["assignment"] for change in json.loads(out)["recounted"]], [1, 2])

    def test_a_true_ledger_is_left_as_it_is(self) -> None:
        self._build(_assignment(1, self.TRUE, *self.FIVE), _assignment(2, "open — 0 of 0 tasks closed"))
        before = self._snapshot()
        old = 1_000_000_000
        os.utime(self.tasks_path, (old, old))

        code, out, err = self._recount("--json")

        self.assertEqual(code, 0, err)
        self.assertEqual(self._snapshot(), before, "nothing to recount, nothing written")
        self.assertEqual(os.path.getmtime(self.tasks_path), old, "a true ledger is not rewritten")
        self.assertEqual(sorted(self.root.rglob("*.lock")), [], "no lock is taken for nothing")
        payload = json.loads(out)
        self.assertEqual((payload["checked"], payload["stale"], payload["recounted"]), (2, 0, []))
        self.assertFalse(payload["written"])
        self.assertIn("every status line is true", self._recount()[1])

    def test_a_true_line_written_with_another_indentation_is_kept_byte_for_byte(self) -> None:
        block = _assignment(1, "open — 1 of 1 tasks closed", self.FIVE[0]).replace(
            "  - status:", "      - status:"
        )
        self._build(block)
        before = self._snapshot()

        code, out, err = self._recount()

        self.assertEqual(code, 0, err)
        self.assertEqual(self._snapshot(), before)

    def test_the_dry_run_writes_nothing_and_fails_while_a_line_is_stale(self) -> None:
        self._build(_assignment(1, self.STALE, *self.FIVE))
        before = self._snapshot()

        code, out, err = self._recount("--dry-run")

        self.assertEqual(code, 2, out)
        self.assertEqual(self._snapshot(), before)
        self.assertIn("[DRY-RUN] no files written", out)
        self.assertIn("1 of 1 Assignment status line(s) stale", out)
        self.assertIn(f"Assignment 1: '{self.STALE}' -> '{self.TRUE}'", out)

        self._build(_assignment(1, self.TRUE, *self.FIVE))
        code, out, err = self._recount("--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("every status line is true", out)

    def test_the_dry_run_names_a_stale_line_in_json(self) -> None:
        self._build(_assignment(1, self.STALE, *self.FIVE))

        code, out, err = self._recount("--dry-run", "--json")

        self.assertEqual(code, 2, err)
        payload = json.loads(out)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["stale"], 1)
        self.assertEqual(payload["recounted"][0]["status"], self.TRUE)

    def test_a_close_under_one_assignment_heals_the_line_of_another(self) -> None:
        self._two_units()

        code, out, err = self._run(DEV, "--close", "50", "--summary", "S", "--at", CLOSE_AT)

        self.assertEqual(code, 0, err)
        self.assertEqual(self._status(1), "  - status: open — 1 of 1 tasks closed")
        self.assertEqual(self._status(2), f"  - status: {self.TRUE}")
        self.assertIn(f"status recounted: Assignment 2: '{self.STALE}' -> '{self.TRUE}'", out)

    def test_the_report_of_a_write_names_the_line_it_healed(self) -> None:
        self._two_units()

        code, out, err = self._run(DEV, "--close", "50", "--summary", "S", "--at", CLOSE_AT, "--json")

        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(payload["mode"], "close")
        self.assertEqual(
            payload["recounted"],
            [{"assignment": 2, "written": self.STALE, "status": self.TRUE}],
        )

    def test_an_open_under_another_assignment_heals_a_stale_line(self) -> None:
        self._two_units()

        code, out, err = self._run(
            DEV, "--open", "--assignment", "1", "--title", "T", "--goal", "g", "--next", "n",
            "--at", "2026-12-10 19:00",
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(self._status(1), "  - status: open — 0 of 2 tasks closed")
        self.assertEqual(self._status(2), f"  - status: {self.TRUE}")

    def test_a_done_row_inside_the_unit_heals_the_line_of_the_other(self) -> None:
        self._two_units()

        code, out, err = self._run(
            DEV, "--done", "--assignment", "1", "--title", "T", "--summary", "S", "--at", "2026-12-10 19:00"
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(self._status(1), "  - status: open — 1 of 2 tasks closed")
        self.assertEqual(self._status(2), f"  - status: {self.TRUE}")

    def test_a_mode_change_heals_a_stale_line(self) -> None:
        self._two_units()

        code, out, err = self._run(
            DISPATCHER_ZC, "--assignment-mode", "1", "--mode", "chain", "--summary", "S", "--at", CLOSE_AT
        )

        self.assertEqual(code, 0, err)
        self.assertEqual(self._status(1), "  - status: open — 0 of 1 tasks closed")
        self.assertEqual(self._status(2), f"  - status: {self.TRUE}")

    def test_closing_an_assignment_heals_the_line_of_another(self) -> None:
        self._build(_assignment(1, self.TRUE, *self.FIVE), _assignment(2, self.STALE, *self.FIVE))

        code, out, err = self._run(DISPATCHER_ZC, "--assignment-close", "1", "--summary", "S", "--at", CLOSE_AT)

        self.assertEqual(code, 0, err)
        self.assertEqual(self._status(1), "  - status: closed — 5 of 5 tasks closed")
        self.assertEqual(self._status(2), f"  - status: {self.TRUE}")

    def test_opening_an_assignment_heals_the_lines_of_the_others(self) -> None:
        self._build(_assignment(1, self.STALE, *self.FIVE))

        code, out, err = self._open_assignment("Second")

        self.assertEqual(code, 0, err)
        self.assertEqual(self._status(1), f"  - status: {self.TRUE}")
        self.assertEqual(self._status(2), "  - status: open — 0 of 0 tasks closed")

    def test_two_stale_lines_are_recounted_in_one_run(self) -> None:
        self._build(_assignment(1, self.STALE, *self.FIVE), _assignment(2, "open — 1 of 1 tasks closed", *self.FIVE))

        code, out, err = self._recount("--json")

        self.assertEqual(code, 0, err)
        self.assertEqual(self._status(1), f"  - status: {self.TRUE}")
        self.assertEqual(self._status(2), f"  - status: {self.TRUE}")
        self.assertEqual([change["assignment"] for change in json.loads(out)["recounted"]], [1, 2])

    def test_a_closed_assignment_is_recounted_too(self) -> None:
        self._build(_assignment(1, "closed — 4 of 4 tasks closed", *self.FIVE[:3], closed=True))

        code, out, err = self._recount()

        self.assertEqual(code, 0, err)
        self.assertEqual(self._status(1), "  - status: closed — 3 of 3 tasks closed")

    def test_the_archive_is_never_recounted(self) -> None:
        self._build(
            _assignment(1, self.TRUE, *self.FIVE),
            archive=_assignment(9, "closed — 4 of 4 tasks closed", *self.FIVE[:3], closed=True),
        )
        before = self._snapshot()

        code, out, err = self._recount()

        self.assertEqual(code, 0, err)
        self.assertEqual(self._snapshot(), before, "the archive is history; only the live ledger is recounted")

    def test_no_telemetry_row_is_written_for_a_recount(self) -> None:
        self._build(_assignment(1, self.STALE, *self.FIVE))
        profiles = {actor: (self.root / _profile_rel(actor)).read_bytes() for actor in ACTORS}

        code, out, err = self._recount(actor=DISPATCHER_ZC)

        self.assertEqual(code, 0, err)
        self.assertEqual({actor: (self.root / _profile_rel(actor)).read_bytes() for actor in ACTORS}, profiles)

    def test_a_ledger_without_assignments_has_nothing_to_recount(self) -> None:
        self._build(LEGACY_CLOSED)
        before = self._snapshot()

        code, out, err = self._recount("--json")

        self.assertEqual(code, 0, err)
        self.assertEqual(self._snapshot(), before)
        self.assertEqual(json.loads(out)["checked"], 0)

    def test_an_unknown_actor_is_refused(self) -> None:
        self._build(_assignment(1, self.STALE, *self.FIVE))
        before = self._snapshot()

        self._assert_refused(self._recount(actor="acme/app::zcode::zc-main::nobody"), before, "unknown actor_id")

    def test_the_recount_flag_takes_no_mode(self) -> None:
        self._build(_assignment(1, self.STALE, *self.FIVE))
        before = self._snapshot()

        self._assert_refused(self._recount("--mode", "chain"), before, "--assignment-recount takes no --mode")

    def test_the_recount_flag_takes_no_assignment(self) -> None:
        self._build(_assignment(1, self.STALE, *self.FIVE))
        before = self._snapshot()

        self._assert_refused(self._recount("--assignment", "1"), before, "--assignment N names the open Assignment")

    def test_a_task_row_nested_under_a_task_is_no_task_of_the_assignment(self) -> None:
        nested = (
            f"- [>] [{DEV} @ 2026-12-10 16:00] Step 50: In flight\n"
            f"  - [ ] [{DEV} @ 2026-12-10 16:30] Step 51: nested under a task\n"
        )
        self._build(_assignment(1, "open — 0 of 1 tasks closed", nested))
        before = self._snapshot()

        code, out, err = self._recount()

        self.assertEqual(code, 0, err)
        self.assertEqual(self._snapshot(), before, "only top-level rows are tasks of the Assignment")


class TestEveryLedgerReaderSeesTheFormat(unittest.TestCase):
    """The Assignment row is a row like every other: the readers that do
    not know Assignments keep working on the same lines."""

    LEDGER = _ledger(
        f"- [>] [{DISPATCHER_ZC} @ {OPEN_AT}] **Assignment 1:** Lane one\n"
        "  - plan: docs/plans/lane.md\n"
        "  - mode: route\n"
        "  - status: open — 1 of 2 tasks closed\n"
        f"- [x] [{DEV} @ 2026-12-10 16:00] Step 42: Done part\n"
        f"- [>] [{DEV} @ 2026-12-10 17:00] Step 43: Open part\n"
        "  - goal: g\n"
        "  - decided: n/a\n"
        "  - done: n/a\n"
        "  - open: n/a\n"
        "  - next: n\n",
    )

    def test_the_triage_parser_sees_three_blocks_and_no_diagnostic(self) -> None:
        blocks = triage_incident._parse_task_blocks(self.LEDGER)

        self.assertEqual([block["status_char"] for block in blocks], [">", "x", ">"])
        self.assertIn("**Assignment 1:**", blocks[0]["header"])
        self.assertEqual(blocks[0]["sublines"][1:], ["  - mode: route", "  - status: open — 1 of 2 tasks closed"])
        self.assertEqual(
            [triage_incident._analyze_diagnostic_block(block) for block in blocks],
            [None, None, None],
            "an Assignment is no probe and no fix",
        )

    def test_record_step_still_finds_and_closes_a_step_under_an_assignment(self) -> None:
        from scripts._ledger_file import find_step_rows

        lines = self.LEDGER.split("\n")

        self.assertEqual([(hit[1], hit[2]) for hit in find_step_rows(lines, 43)], [(">", DEV)])

    def test_compaction_never_touches_an_open_assignment(self) -> None:
        compacted, primary, chunk = compact_memory.compact_tasks(self.LEDGER)

        self.assertFalse(compacted)
        self.assertEqual(chunk, "")

    def test_the_insert_point_of_the_ledger_stays_inside_the_section(self) -> None:
        lines = self.LEDGER.split("\n")

        index = _ledger_file.find_insert_index(lines)

        self.assertEqual(lines[index - 1], "  - next: n")
        self.assertEqual(lines[index], "")


class TestAssignmentTexts(unittest.TestCase):
    """The texts that tell agents about Assignments: the template rule with
    its example and the init resource that ships it, the command lines of
    both passports, the rule of the live ledger, and the one source of the
    dispatcher role id."""

    TEMPLATE = REPO_ROOT / "templates" / "project_knowledge" / "tasks.md"
    RULE_TOKENS = (
        "**Assignments (large changes):**",
        "--assignment-open",
        "--assignment-close",
        "**Assignment N:**",
        "plan:",
        "mode:",
        "status:",
        "standing at column 0 under it",
        "unexpected work is one more task row",
        "newest three closed Assignments and everything open",
    )

    def test_the_template_carries_the_rule_and_an_example(self) -> None:
        text = self.TEMPLATE.read_text(encoding="utf-8")

        for token in self.RULE_TOKENS:
            self.assertIn(token, text, f"rule 7 token {token!r} missing from the tasks template")
        self.assertLess(text.index("6. **Epistemic Triage"), text.index("**Assignments (large changes):**"))

        lines = text.split("\n")
        row = lines.index(
            next(line for line in lines if line.startswith("- [>] [") and "**Assignment N:**" in line)
        )
        self.assertEqual(
            lines[row + 1 : row + 4],
            [
                "  - plan: docs/plans/loader-migration.md",
                "  - mode: route",
                "  - status: open — 1 of 2 tasks closed",
            ],
        )
        self.assertEqual(
            lines[row + 4],
            "- [x] [{{ACTOR_ID}} @ {{CURRENT_DATE}}] Step <M>: RED tests of the streaming loader",
            "a task row of the Assignment stands at column 0 right under it",
        )

    def test_a_fresh_project_numbers_its_first_assignment_one_and_keeps_its_first_step(self) -> None:
        # The example names no number: the first real Assignment is 1, and
        # the first step number of a fresh project stays where it was.
        text = self.TEMPLATE.read_text(encoding="utf-8")

        self.assertEqual(_ledger_file.next_assignment_number(text, None), 1)
        self.assertEqual(_ledger_file.next_step_number(text, None), 5)

    def test_the_init_resource_is_the_template(self) -> None:
        template = self.TEMPLATE.read_bytes()
        shipped = REPO_ROOT / "skills" / "init-meta-project" / "resources" / "tasks.md"

        self.assertEqual(shipped.read_bytes(), template)
        if _dogfood.is_dogfood():
            mirror = REPO_ROOT / ".agents" / "skills" / "init-meta-project" / "resources" / "tasks.md"
            self.assertEqual(mirror.read_bytes(), template)

    def test_both_passports_name_the_assignment_commands(self) -> None:
        bullets = []
        for path in (REPO_ROOT / "AGENTS.md", REPO_ROOT / "templates" / "AGENTS.md"):
            lines = path.read_text(encoding="utf-8").split("\n")
            self.assertTrue(
                any("[--assignment <N>] [--goal <t> --next <t>]" in line for line in lines),
                f"{path}: the step line names --assignment",
            )
            start = lines.index(next(line for line in lines if line.startswith("- **Assignment Recording")))
            self.assertIn("--assignment-open", lines[start + 1])
            self.assertIn("--assignment-close <N>", lines[start + 1])
            bullets.append(lines[start : start + 2])
        self.assertEqual(bullets[0], bullets[1], "root passport and template carry the same bullet")

    def test_the_live_ledger_carries_the_assignment_rule(self) -> None:
        if not _dogfood.is_dogfood():
            self.skipTest("the live ledger exists only on the self-installation")

        text = (REPO_ROOT / TASKS).read_text(encoding="utf-8")
        rules = text.split("## Team Task Management Rules", 1)[1].split("---", 1)[0]

        for token in ("Assignment", "--assignment-open", "**Assignment N:**", "unexpected work"):
            self.assertIn(token, rules, f"the live ledger rules miss {token!r}")

        # Verbatim the template rule, so the live header cannot drift from
        # it again. The header backfill lane (owner's word 2026-12-14) has
        # aligned the live rules 1-7 with the template word for word.
        template_rule = next(
            line for line in self.TEMPLATE.read_text(encoding="utf-8").split("\n")
            if "7. **Assignments (large changes):**" in line
        )
        live_rule = next(line for line in text.split("\n") if "7. **Assignments (large changes):**" in line)
        # Verbatim now: the clause-strip deviation left with the pre-backfill header.
        self.assertEqual(live_rule, template_rule)

    def test_the_dispatcher_role_id_has_one_source(self) -> None:
        definitions, importers = [], []
        for path in sorted((REPO_ROOT / "scripts").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign) and any(
                    isinstance(target, ast.Name) and target.id == "DISPATCHER_ROLE_ID"
                    for target in node.targets
                ):
                    definitions.append(path.name)
                if (
                    isinstance(node, ast.ImportFrom)
                    and node.module in ("_common", "scripts._common")
                    and any(alias.name == "DISPATCHER_ROLE_ID" for alias in node.names)
                ):
                    importers.append(path.name)

        self.assertEqual(definitions, ["_common.py"])
        self.assertIn("record_step.py", importers)
        self.assertIn("handoff_channel.py", importers)
        self.assertEqual(record_step.DISPATCHER_ROLE_ID, "agent-intake-dispatcher")


class TestModeLineTexts(AssignmentFixtureTest):
    """Plan row T6b of the first unit (owner routing 2026-12-11, Step 209):
    the passports and the ledger rule name the commands the second unit gave
    the ledger — ``--assignment-mode`` and ``--assignment-recount`` — and the
    live rule of the ledger says what the template rule says. The live rule
    is never hand-edited: it follows the template through the backfill of
    ``scan-meta-project``."""

    ROOT_PASSPORT = REPO_ROOT / "AGENTS.md"
    TEMPLATE_PASSPORT = REPO_ROOT / "templates" / "AGENTS.md"
    INIT_PASSPORT = REPO_ROOT / "skills" / "init-meta-project" / "resources" / "AGENTS.md"
    PASSPORTS = (ROOT_PASSPORT, TEMPLATE_PASSPORT, INIT_PASSPORT)
    MODE_COMMAND = (
        "python scripts/record_step.py --actor-id <dispatcher_id> "
        "--assignment-mode <N> --mode <route|chain> --summary <t>"
    )
    RECOUNT_COMMAND = (
        "python scripts/record_step.py --actor-id <actor_id> --assignment-recount [--dry-run]"
    )
    TEMPLATE_RULES = REPO_ROOT / "templates" / "project_knowledge" / "tasks.md"
    RULE_7_PHRASES = (
        '`--assignment-mode <N> --mode <route|chain> --summary "<text>"`',
        "the intake dispatcher alone writes the line and changes it with",
        "when the user names the mode or it judges another mode more optimal for a task "
        "inside an already open Assignment; no other role edits it",
        "every write of the tool recounts the `status:` line and `--assignment-recount` does it on demand",
    )
    LIVE_RULE_START = "7. **Assignments (large changes):**"
    TEMPLATE_RULE_START = "7. **Assignments (large changes):**"

    @staticmethod
    def _rule(text: str, start: str) -> str:
        return next(line for line in text.split("\n") if line.startswith(start))

    @staticmethod
    def _assignment_block(path: Path) -> list:
        """The Assignment bullets of a passport: from the Assignment Recording
        title down to the next bullet of the section."""
        lines = path.read_text(encoding="utf-8").split("\n")
        start = lines.index(next(line for line in lines if line.startswith("- **Assignment Recording")))
        end = start + 1
        while end < len(lines) and not lines[end].startswith("- **Initialization"):
            end += 1
        return lines[start:end]

    def _assert_block(self) -> None:
        self.assertEqual(
            self._assignment_block(self.ROOT_PASSPORT),
            self._assignment_block(self.TEMPLATE_PASSPORT),
            "the root passport and the template carry the same Assignment bullets",
        )

    def test_every_passport_names_the_mode_command_in_the_assignment_entry(self) -> None:
        for path in self.PASSPORTS:
            with self.subTest(passport=path.relative_to(REPO_ROOT).as_posix()):
                block = "\n".join(self._assignment_block(path))
                self.assertIn(self.MODE_COMMAND, block)
                self.assertIn("changes the `mode:` line of an open Assignment", block)
        self._assert_block()

    def test_the_mode_command_is_the_dispatcher_s_in_every_passport(self) -> None:
        for path in self.PASSPORTS:
            with self.subTest(passport=path.relative_to(REPO_ROOT).as_posix()):
                block = self._assignment_block(path)
                self.assertIn("dispatcher only", block[0])
                mode_lines = [line for line in block if "--assignment-mode" in line]
                self.assertEqual(len(mode_lines), 1, "the command is named once, in its own line")
                self.assertIn("<dispatcher_id>", mode_lines[0])
                self.assertIn("--mode <route|chain>", mode_lines[0])
                self.assertIn("--summary <t>", mode_lines[0])
        self._assert_block()

    def test_every_passport_names_the_recount_command_as_a_gate(self) -> None:
        for path in self.PASSPORTS:
            with self.subTest(passport=path.relative_to(REPO_ROOT).as_posix()):
                block = "\n".join(self._assignment_block(path))
                self.assertIn(self.RECOUNT_COMMAND, block)
                self.assertIn("exits 2 while a `status:` line is stale", block)
        self._assert_block()

    def test_the_init_mirror_of_the_passport_is_the_template(self) -> None:
        if not _dogfood.is_dogfood():
            self.skipTest("the mirror exists only on the self-installation")
        mirror = REPO_ROOT / ".agents" / "skills" / "init-meta-project" / "resources" / "AGENTS.md"

        self.assertEqual(mirror.read_bytes(), self.TEMPLATE_PASSPORT.read_bytes())

    def test_rule_7_names_who_changes_the_mode_line_and_how(self) -> None:
        rule = self._rule(self.TEMPLATE_RULES.read_text(encoding="utf-8"), self.TEMPLATE_RULE_START)

        for phrase in self.RULE_7_PHRASES[:3]:
            self.assertIn(phrase, rule, f"rule 7 must carry {phrase!r}")
        # The command rides the `mode:` line it changes, before the status line.
        self.assertLess(rule.index("`mode:` ("), rule.index("--assignment-mode"))
        self.assertLess(rule.index("--assignment-mode"), rule.index("`status:` ("))

    def test_rule_7_names_the_recount_of_the_status_line(self) -> None:
        rule = self._rule(self.TEMPLATE_RULES.read_text(encoding="utf-8"), self.TEMPLATE_RULE_START)

        self.assertIn(self.RULE_7_PHRASES[3], rule)
        # The count is said of the status line and of nothing else.
        self.assertLess(rule.index("`status:` ("), rule.index("every write of the tool recounts"))

    def test_the_live_rule_names_the_two_commands_as_the_template_rule_does(self) -> None:
        if not _dogfood.is_dogfood():
            self.skipTest("the live ledger exists only on the self-installation")
        live = self._rule((REPO_ROOT / TASKS).read_text(encoding="utf-8"), self.LIVE_RULE_START)

        for phrase in self.RULE_7_PHRASES:
            self.assertIn(phrase, live, f"the live rule must carry {phrase!r}")
        # The rule keeps its number until the whole header is backfilled.
        self.assertIn("7. **Assignments", live)


class TestConcurrentWriterRefusal(AssignmentFixtureTest):
    """W10 (Assignment 53, A3): the changed-refusal path of the write flow —
    a concurrent modification between the read and the lock refuses the
    write ("nothing was written; re-run"); the concurrent text survives
    untouched and nothing of the refused command lands. The pin for the
    refuse-and-rerun guard (characterization: green on HEAD by design)."""

    def test_a_concurrent_modification_refuses_the_write(self) -> None:
        self._build(LEGACY_CLOSED)
        real_lock = record_step.file_lock
        tasks_path = self.tasks_path
        concurrent_line = (
            "- [x] [acme/app::zcode::zc-main::agent-dev-lead @ 2026-12-10 16:30] "
            "Step 99: written between the read and the lock\n"
        )

        class _MutatingLock:
            """The real lock, plus a concurrent writer at acquisition."""

            def __enter__(self):
                self._cm = real_lock(
                    tasks_path.with_name(tasks_path.name + ".lock"), blocking=True
                )
                self._cm.__enter__()
                with open(tasks_path, "a", encoding="utf-8", newline="\n") as handle:
                    handle.write(concurrent_line)
                return self

            def __exit__(self, *exc):
                return self._cm.__exit__(*exc)

        record_step.file_lock = lambda path, blocking=True: _MutatingLock()
        try:
            code, out, err = self._run(
                DEV, "--open", "--title", "Concurrent check",
                "--goal", "g", "--next", "n", "--at", OPEN_AT,
            )
        finally:
            record_step.file_lock = real_lock

        self.assertEqual(code, 2, f"stdout={out} stderr={err}")
        self.assertIn("[RECORD_STEP_REFUSED]", err)
        self.assertIn("changed while the row was being prepared", err)
        after = tasks_path.read_text(encoding="utf-8")
        # The refusal wrote nothing of its own: the concurrent line survived
        # and no row of the refused command landed.
        self.assertIn(concurrent_line, after)
        self.assertNotIn("Concurrent check", after)


if __name__ == "__main__":
    unittest.main()
