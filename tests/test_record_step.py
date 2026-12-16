#!/usr/bin/env python3
"""Domain tests for scripts/record_step.py (record-a-step ledger + telemetry).

Every CLI test builds an isolated temp repository (registry with two roles,
one of them bound to two installations with different profile_path values,
profiles carrying the telemetry table, and a template-shaped tasks.md) and
drives the real CLI via ``python -X utf8 scripts/record_step.py``. Pure
functions (next_step_number, locate_binding, find_insert_index,
build_task_row, build_telemetry_row) are exercised by direct import.

Zero-dependency: Python 3.10+ stdlib only.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "record_step.py"
TASKS_REL = ".agents/project_knowledge/tasks.md"
ARCHIVE_REL = ".agents/project_knowledge/archive/tasks_archive.md"
REGISTRY_REL = ".agents/meta-project.json"

ACTOR_A = "acme/app::antigravity::ag-main::agent-alpha"
ACTOR_B1 = "acme/app::antigravity::ag-main::agent-beta"
ACTOR_B2 = "acme/app::zcode::zc-main::agent-beta"
UNKNOWN_ACTOR = "acme/app::antigravity::ag-main::agent-ghost"

PROFILE_RELS = {
    ACTOR_A: ".agents/team/agent-alpha/profile.md",
    ACTOR_B1: ".agents/team/agent-beta/profile.md",
    ACTOR_B2: ".agents/team/agent-beta-zc/profile.md",
}

REGISTRY = {
    "schema_version": "1.1.0",
    "project_id": "acme/app",
    "installations": {
        "ag-main": {"harness_id": "antigravity", "status": "active"},
        "zc-main": {"harness_id": "zcode", "status": "active"},
    },
    "roles": {
        "agent-alpha": {
            "bindings": {
                "ag-main": {
                    "actor_id": ACTOR_A,
                    "status": "active",
                    "profile_path": PROFILE_RELS[ACTOR_A],
                }
            }
        },
        "agent-beta": {
            "bindings": {
                "ag-main": {
                    "actor_id": ACTOR_B1,
                    "status": "active",
                    "profile_path": PROFILE_RELS[ACTOR_B1],
                },
                "zc-main": {
                    "actor_id": ACTOR_B2,
                    "status": "active",
                    "profile_path": PROFILE_RELS[ACTOR_B2],
                },
            }
        },
    },
}

TASKS_NORMAL = (
    "# Current and Active Project Tasks\n"
    "\n"
    "Coordination registry for tasks and progress between agents.\n"
    "\n"
    "---\n"
    "\n"
    "## Team Task Management Rules\n"
    "1. Every task and subtask is logged with qualified actor attribution.\n"
    "2. Agents never edit entries written by other agents.\n"
    "\n"
    "---\n"
    "\n"
    "## Active Objective\n"
    "- **Task:** Ship the loader refactor\n"
    "\n"
    "---\n"
    "\n"
    "## Execution Plan and Checklist\n"
    f"- [ ] [{ACTOR_B1} @ 2026-11-28 09:00] Prepare the workspace\n"
    f"- [>] [{ACTOR_A} @ 2026-11-29 10:00] Step 3: Refactor the loader\n"
    "  - goal: make the loader deterministic\n"
    "  - decided: design approved by user\n"
    "  - done: RED test captured\n"
    "  - open: second acceptance case\n"
    "  - next: implement the loader fix\n"
    "\n"
    "---\n"
    "\n"
    "## Delegated Subtasks and Blockers\n"
    "- *(Example)* handoff row placeholder\n"
)

TASKS_EMPTY_PLAN = (
    "# Current and Active Project Tasks\n"
    "\n"
    "---\n"
    "\n"
    "## Execution Plan and Checklist\n"
    "\n"
    "---\n"
    "\n"
    "## Delegated Subtasks and Blockers\n"
    f"- [x] [{ACTOR_B1} @ 2026-11-20 09:00] Other-section row\n"
)


def _write_text(path: Path, text: str) -> None:
    """LF-only text write (never let Windows translate \\n to \\r\\n)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _profile_text(role_id: str, harness_id: str, inst_id: str, actor: str) -> str:
    return (
        "---\n"
        f'name: "{role_id}"\n'
        f'role_id: "{role_id}"\n'
        f'harness_id: "{harness_id}"\n'
        f'installation_id: "{inst_id}"\n'
        f'actor_id: "{actor}"\n'
        "---\n"
        f"# Agent Role Passport: {role_id}\n"
        "\n"
        "## 4. Systemic Behavioral Invariants\n"
        "1. Be excellent to other roles.\n"
        "\n"
        "## 5. Role Invocation Log (Telemetry)\n"
        "| Date | Initiator | Actor ID | Task / Invocation | Status / Result |\n"
        "| :--- | :--- | :--- | :--- | :--- |\n"
        f"| 2026-11-01 | System / User | {actor} | Role initialization | Role activated |\n"
    )


def _build_repo(
    root: Path,
    *,
    with_registry: bool = True,
    archive: bool = True,
    tasks_text: str = TASKS_NORMAL,
) -> None:
    if with_registry:
        _write_text(root / REGISTRY_REL, json.dumps(REGISTRY, indent=2) + "\n")
    profiles = {
        PROFILE_RELS[ACTOR_A]: ("agent-alpha", "antigravity", "ag-main", ACTOR_A),
        PROFILE_RELS[ACTOR_B1]: ("agent-beta", "antigravity", "ag-main", ACTOR_B1),
        PROFILE_RELS[ACTOR_B2]: ("agent-beta", "zcode", "zc-main", ACTOR_B2),
    }
    for rel, (role_id, harness, inst, actor) in profiles.items():
        _write_text(root / rel, _profile_text(role_id, harness, inst, actor))
    _write_text(root / TASKS_REL, tasks_text)
    if archive:
        _write_text(
            root / ARCHIVE_REL,
            "# Tasks Archive\n\n"
            f"- [x] [{ACTOR_A} @ 2026-11-01 08:00] Step 7: Older archived step\n",
        )


def _run_cli(args: list) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(SCRIPT_PATH), *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


class RecordStepFixtureTest(unittest.TestCase):
    """Base: temp repository fixture + byte snapshots + lock hygiene."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="record_step_")
        self.root = Path(self.temp_dir).resolve()
        self.tasks_path = self.root / TASKS_REL
        self.archive_path = self.root / ARCHIVE_REL

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _build(self, **kwargs) -> None:
        _build_repo(self.root, **kwargs)

    def _snapshot(self) -> dict:
        files = {
            TASKS_REL: self.tasks_path,
            ARCHIVE_REL: self.archive_path,
            PROFILE_RELS[ACTOR_A]: self.root / PROFILE_RELS[ACTOR_A],
            PROFILE_RELS[ACTOR_B1]: self.root / PROFILE_RELS[ACTOR_B1],
            PROFILE_RELS[ACTOR_B2]: self.root / PROFILE_RELS[ACTOR_B2],
        }
        return {
            rel: path.read_bytes() for rel, path in files.items() if path.is_file()
        }

    def _assert_unchanged(self, before: dict) -> None:
        self.assertEqual(self._snapshot(), before, "files must stay byte-identical")

    def _assert_only_ledger_locks(self) -> None:
        # Lane A (defect 02): the lock file is never removed after release —
        # the ledger lock itself (a <file>.lock whose <file> exists) may
        # survive the run; no other *.lock may.
        unexpected = []
        for lock in self.root.rglob("*.lock"):
            base = lock.with_name(lock.name[: -len(".lock")])
            if not base.exists():
                unexpected.append(str(lock.relative_to(self.root)))
        self.assertEqual(
            sorted(unexpected), [], "only the ledger locks may survive the run"
        )

    @staticmethod
    def _cli_args(
        actor: str,
        mode: list,
        title: str,
        *,
        at: str = "2026-12-01 10:30",
        summary: str = None,
        result: str = None,
        goal: str = None,
        decided: str = None,
        done_list: str = None,
        open_list: str = None,
        next_text: str = None,
        step: int = None,
        extra: list = None,
    ) -> list:
        args = ["--actor-id", actor, *mode, "--title", title, "--at", at]
        if summary is not None:
            args += ["--summary", summary]
        if result is not None:
            args += ["--result", result]
        if goal is not None:
            args += ["--goal", goal]
        if decided is not None:
            args += ["--decided", decided]
        if done_list is not None:
            args += ["--done-list", done_list]
        if open_list is not None:
            args += ["--open-list", open_list]
        if next_text is not None:
            args += ["--next", next_text]
        if step is not None:
            args += ["--step", str(step)]
        if extra:
            args += extra
        return args


class TestIdentityRefusals(RecordStepFixtureTest):
    """Refusals 1-3: unknown actor, inactive binding/installation, registry."""

    def test_1_unknown_actor_refused_zero_writes_no_locks(self):
        self._build()
        before = self._snapshot()
        res = _run_cli(
            self._cli_args(UNKNOWN_ACTOR, ["--done"], "Any title", summary="Any summary")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        first = res.stderr.splitlines()[0]
        self.assertTrue(first.startswith("[RECORD_STEP_REFUSED]"), first)
        self.assertIn("unknown actor_id", first)
        self._assert_unchanged(before)
        self._assert_only_ledger_locks()

    def _disable(self, json_path_mutator) -> None:
        self._build()
        reg_path = self.root / REGISTRY_REL
        registry = json.loads(reg_path.read_text(encoding="utf-8"))
        json_path_mutator(registry)
        _write_text(reg_path, json.dumps(registry, indent=2) + "\n")

    def test_2a_inactive_binding_refused(self):
        def mutate(registry):
            registry["roles"]["agent-alpha"]["bindings"]["ag-main"]["status"] = "disabled"

        self._disable(mutate)
        before = self._snapshot()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--done"], "T", summary="S")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        self.assertIn("[RECORD_STEP_REFUSED]", res.stderr)
        self.assertIn("not admitted", res.stderr)
        self._assert_unchanged(before)
        self._assert_only_ledger_locks()

    def test_2b_inactive_installation_refused(self):
        def mutate(registry):
            registry["installations"]["ag-main"]["status"] = "disabled"

        self._disable(mutate)
        before = self._snapshot()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--done"], "T", summary="S")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        self.assertIn("[RECORD_STEP_REFUSED]", res.stderr)
        self.assertIn("not admitted", res.stderr)
        self._assert_unchanged(before)
        self._assert_only_ledger_locks()

    def test_3a_missing_registry_refused(self):
        self._build(with_registry=False)
        before = self._snapshot()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--done"], "T", summary="S")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        self.assertIn("[RECORD_STEP_REFUSED]", res.stderr)
        self._assert_unchanged(before)
        self._assert_only_ledger_locks()

    def test_3b_invalid_registry_refused_with_details(self):
        self._build()
        reg_path = self.root / REGISTRY_REL
        registry = json.loads(reg_path.read_text(encoding="utf-8"))
        registry["schema_version"] = "9.9.0"
        _write_text(reg_path, json.dumps(registry, indent=2) + "\n")
        before = self._snapshot()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--done"], "T", summary="S")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        self.assertIn("[RECORD_STEP_REFUSED]", res.stderr)
        self.assertIn("schema_version", res.stderr, "validation errors must be printed as detail lines")
        self._assert_unchanged(before)
        self._assert_only_ledger_locks()


class TestDoneMode(RecordStepFixtureTest):
    """--done: ledger row + exactly one telemetry row in the actor's profile."""

    def test_4_done_auto_step_row_and_own_telemetry_only(self):
        self._build()
        before = self._snapshot()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--done"], "Ship the loader", summary="Shipped the loader")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn("[OK] Step 8 recorded (done)", res.stdout)

        tasks_after = self.tasks_path.read_text(encoding="utf-8")
        expected_row = f"- [x] [{ACTOR_A} @ 2026-12-01 10:30] Step 8: Ship the loader"
        self.assertIn(expected_row, tasks_after)
        lines = tasks_after.splitlines()
        row_idx = lines.index(expected_row)
        plan_idx = lines.index("## Execution Plan and Checklist")
        del_idx = lines.index("## Delegated Subtasks and Blockers")
        self.assertGreater(row_idx, plan_idx, "row must be inside the Execution Plan section")
        self.assertLess(row_idx, del_idx, "row must stay before the next section")
        self.assertEqual(lines[row_idx - 1], "  - next: implement the loader fix")
        stamp = re.search(r"(\[[^\]]+ @ \d{4}-\d{2}-\d{2} \d{2}:\d{2}\])", expected_row).group(1)
        self.assertRegex(stamp, r"^\[.+ @ \d{4}-\d{2}-\d{2} \d{2}:\d{2}\]$")

        expected_telemetry = f"| 2026-12-01 | User | {ACTOR_A} | Shipped the loader | DONE |"
        alpha_after = (self.root / PROFILE_RELS[ACTOR_A]).read_text(encoding="utf-8")
        self.assertIn(expected_telemetry, alpha_after)
        tel_lines = [l for l in alpha_after.splitlines() if l.startswith("| 2026-12-01 | User |")]
        self.assertEqual(len(tel_lines), 1, "exactly one telemetry row per completed task")
        self.assertEqual(tel_lines[0].count("|"), 6, "five-column table row has exactly six pipes")
        alpha_lines = alpha_after.splitlines()
        self.assertEqual(
            alpha_lines.index(tel_lines[0]),
            max(i for i, l in enumerate(alpha_lines) if l.startswith("|")),
            "telemetry row must be appended after the last '|' line",
        )

        # the other role's profile and the other installation's profile untouched
        self.assertEqual(
            (self.root / PROFILE_RELS[ACTOR_B1]).read_bytes(),
            before[PROFILE_RELS[ACTOR_B1]],
        )
        self.assertEqual(
            (self.root / PROFILE_RELS[ACTOR_B2]).read_bytes(),
            before[PROFILE_RELS[ACTOR_B2]],
        )
        self.assertEqual(self.archive_path.read_bytes(), before[ARCHIVE_REL])
        # LF only
        for rel in (TASKS_REL, PROFILE_RELS[ACTOR_A]):
            self.assertNotIn(b"\r", (self.root / rel).read_bytes(), f"{rel} must be LF-only")
        self._assert_only_ledger_locks()

    def test_5_second_installation_actor_writes_zc_profile(self):
        self._build()
        before = self._snapshot()
        res = _run_cli(
            self._cli_args(ACTOR_B2, ["--done"], "Beta work", summary="Did the beta work")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        zc_after = (self.root / PROFILE_RELS[ACTOR_B2]).read_text(encoding="utf-8")
        self.assertIn(
            f"| 2026-12-01 | User | {ACTOR_B2} | Did the beta work | DONE |", zc_after
        )
        self.assertEqual(
            (self.root / PROFILE_RELS[ACTOR_B1]).read_bytes(),
            before[PROFILE_RELS[ACTOR_B1]],
            "shared ag-main profile must stay byte-identical",
        )
        self.assertEqual(
            (self.root / PROFILE_RELS[ACTOR_A]).read_bytes(),
            before[PROFILE_RELS[ACTOR_A]],
        )


class TestOpenMode(RecordStepFixtureTest):
    """--open: checkpoint block, no telemetry."""

    def test_6a_open_requires_goal(self):
        self._build()
        before = self._snapshot()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--open"], "Start migration", next_text="N")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        self.assertIn("[RECORD_STEP_REFUSED]", res.stderr)
        self.assertIn("--goal", res.stderr)
        self._assert_unchanged(before)
        self._assert_only_ledger_locks()

    def test_6b_open_requires_next(self):
        self._build()
        before = self._snapshot()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--open"], "Start migration", goal="G")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        self.assertIn("[RECORD_STEP_REFUSED]", res.stderr)
        self.assertIn("--next", res.stderr)
        self._assert_unchanged(before)
        self._assert_only_ledger_locks()

    def test_6c_open_writes_row_and_five_checkpoint_lines_no_telemetry(self):
        self._build()
        before = self._snapshot()
        res = _run_cli(
            self._cli_args(
                ACTOR_A, ["--open"], "Start the migration",
                goal="Migrate the store", decided="Approach approved", next_text="Write schema",
            )
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn("[OK] Step 8 recorded (open)", res.stdout)
        tasks_after = self.tasks_path.read_text(encoding="utf-8")
        expected_row = f"- [>] [{ACTOR_A} @ 2026-12-01 10:30] Step 8: Start the migration"
        self.assertIn(expected_row, tasks_after)
        lines = tasks_after.splitlines()
        row_idx = lines.index(expected_row)
        checkpoint = lines[row_idx + 1 : row_idx + 6]
        self.assertEqual(
            checkpoint,
            [
                "  - goal: Migrate the store",
                "  - decided: Approach approved",
                "  - done: n/a",
                "  - open: n/a",
                "  - next: Write schema",
            ],
        )
        self.assertEqual(
            (self.root / PROFILE_RELS[ACTOR_A]).read_bytes(),
            before[PROFILE_RELS[ACTOR_A]],
            "--open must not write a telemetry row",
        )


class TestCloseMode(RecordStepFixtureTest):
    """--close N: flip own in-flight row + one telemetry row."""

    def test_7_close_flips_row_writes_telemetry_and_refuses_replays(self):
        self._build()
        # open an in-flight Step 8 row owned by ACTOR_A
        res_open = _run_cli(
            self._cli_args(
                ACTOR_A, ["--open"], "Fix the loader", goal="g", next_text="n",
                at="2026-12-01 09:00",
            )
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res_open.returncode, 0, res_open.stderr)
        open_row = f"- [>] [{ACTOR_A} @ 2026-12-01 09:00] Step 8: Fix the loader"
        tasks_mid = self.tasks_path.read_text(encoding="utf-8")
        self.assertIn(open_row, tasks_mid)

        res_close = _run_cli(
            self._cli_args(
                ACTOR_A, ["--close", "8"], "Fix the loader",
                summary="Closed the loader fix", open_list="nothing left",
                next_text="follow-up task", at="2026-12-01 11:00",
            )
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res_close.returncode, 0, res_close.stderr)
        self.assertIn("[OK] Step 8 recorded (close)", res_close.stdout)
        tasks_after = self.tasks_path.read_text(encoding="utf-8")
        closed_row = f"- [x] [{ACTOR_A} @ 2026-12-01 09:00] Step 8: Fix the loader"
        self.assertIn(closed_row, tasks_after, "flip must keep the original stamp")
        self.assertNotIn(open_row, tasks_after)
        self.assertIn("  - open: nothing left", tasks_after)
        self.assertIn("  - next: follow-up task", tasks_after)
        alpha_after = (self.root / PROFILE_RELS[ACTOR_A]).read_text(encoding="utf-8")
        self.assertIn(
            f"| 2026-12-01 | User | {ACTOR_A} | Closed the loader fix | DONE |",
            alpha_after,
        )

        # second --close 8: refusal (row no longer in-flight / telemetry replay)
        res_again = _run_cli(
            self._cli_args(ACTOR_A, ["--close", "8"], "Fix the loader", summary="S2")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res_again.returncode, 2, f"stderr={res_again.stderr}")
        self.assertIn("[RECORD_STEP_REFUSED]", res_again.stderr)

        # closing another actor's row: refusal
        res_b_open = _run_cli(
            self._cli_args(ACTOR_B1, ["--open"], "Beta task", goal="gb", next_text="nb")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res_b_open.returncode, 0, res_b_open.stderr)
        res_foreign = _run_cli(
            self._cli_args(ACTOR_A, ["--close", "9"], "Beta task", summary="S3")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res_foreign.returncode, 2, f"stderr={res_foreign.stderr}")
        self.assertIn("another actor", res_foreign.stderr)

        # closing an [x] row: refusal
        res_closed = _run_cli(
            self._cli_args(ACTOR_A, ["--close", "8"], "Fix the loader", summary="S4")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res_closed.returncode, 2, f"stderr={res_closed.stderr}")
        self.assertIn("[RECORD_STEP_REFUSED]", res_closed.stderr)

    def test_7b_close_refuses_when_telemetry_already_mentions_step(self):
        self._build()
        res_open = _run_cli(
            self._cli_args(ACTOR_A, ["--open"], "Hand-typed replay", goal="g", next_text="n")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res_open.returncode, 0, res_open.stderr)
        # hand-typed telemetry row simulating the false-double-log defect
        profile_path = self.root / PROFILE_RELS[ACTOR_A]
        profile = profile_path.read_text(encoding="utf-8")
        profile = profile.replace(
            f"| 2026-11-01 | System / User | {ACTOR_A} | Role initialization | Role activated |",
            f"| 2026-11-01 | System / User | {ACTOR_A} | Role initialization | Role activated |\n"
            f"| 2026-12-01 | User | {ACTOR_A} | Closed Step 8: by hand | DONE |",
        )
        _write_text(profile_path, profile)
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--close", "8"], "Hand-typed replay", summary="S")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        self.assertIn("already mentions Step 8", res.stderr)


class TestDryRun(RecordStepFixtureTest):
    def test_8_dry_run_prints_rows_and_writes_nothing(self):
        self._build()
        before = self._snapshot()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--done"], "Ship the loader", summary="Shipped")
            + ["--repo-root", str(self.root), "--dry-run"]
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn(
            f"- [x] [{ACTOR_A} @ 2026-12-01 10:30] Step 8: Ship the loader", res.stdout
        )
        self.assertIn(
            f"| 2026-12-01 | User | {ACTOR_A} | Shipped | DONE |", res.stdout
        )
        self.assertIn(str(self.tasks_path), res.stdout)
        self.assertIn(str(self.root / PROFILE_RELS[ACTOR_A]), res.stdout)
        self._assert_unchanged(before)
        self._assert_only_ledger_locks()


class TestEmptyPlanSection(RecordStepFixtureTest):
    def test_9_empty_section_row_lands_after_heading_not_at_eof(self):
        self._build(archive=False, tasks_text=TASKS_EMPTY_PLAN)
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--open"], "First step ever", goal="G", next_text="N")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        lines = self.tasks_path.read_text(encoding="utf-8").splitlines()
        plan_idx = lines.index("## Execution Plan and Checklist")
        del_idx = lines.index("## Delegated Subtasks and Blockers")
        self.assertLess(plan_idx + 2, del_idx, "row must not land past its section")
        self.assertTrue(lines[plan_idx + 1].strip() == "", "one blank line after the heading")
        row_line = lines[plan_idx + 2]
        self.assertTrue(row_line.startswith("- [>]"), f"unexpected line: {row_line!r}")
        self.assertIn(f"[{ACTOR_A} @ ", row_line)
        self.assertIn("Step 1:", row_line, "empty tasks + no archive -> step 1")
        # not at end of file, not in another section
        self.assertLess(plan_idx + 2, len(lines) - 1)
        foreign_idx = next(
            i for i, l in enumerate(lines) if "Other-section row" in l
        )
        self.assertGreater(foreign_idx, plan_idx + 2)


class TestInputValidation(RecordStepFixtureTest):
    def test_10a_pipe_in_summary_refused(self):
        self._build()
        before = self._snapshot()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--done"], "T", summary="bad | cell")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        self.assertIn("[RECORD_STEP_REFUSED]", res.stderr)
        self._assert_unchanged(before)
        self._assert_only_ledger_locks()

    def test_10b_newline_in_summary_refused(self):
        self._build()
        before = self._snapshot()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--done"], "T", summary="line one\nline two")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        self.assertIn("[RECORD_STEP_REFUSED]", res.stderr)
        self._assert_unchanged(before)
        self._assert_only_ledger_locks()

    def test_10c_empty_title_refused(self):
        self._build()
        before = self._snapshot()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--done"], "", summary="S")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        self.assertIn("[RECORD_STEP_REFUSED]", res.stderr)
        self._assert_unchanged(before)
        self._assert_only_ledger_locks()

    def test_13a_conflicting_title_step_refused(self):
        self._build()
        before = self._snapshot()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--done"], "Step 5: Wrong number", summary="S")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        self.assertIn("[RECORD_STEP_REFUSED]", res.stderr)
        self._assert_unchanged(before)
        self._assert_only_ledger_locks()

    def test_13b_matching_title_step_accepted_without_double_prefix(self):
        self._build()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--done"], "Step 8: Right number", summary="S")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        tasks_after = self.tasks_path.read_text(encoding="utf-8")
        self.assertIn(
            f"- [x] [{ACTOR_A} @ 2026-12-01 10:30] Step 8: Right number", tasks_after
        )
        self.assertEqual(tasks_after.count("Step 8:"), 1, "no double prefix")


class TestCompatibilityAndJson(RecordStepFixtureTest):
    def test_11_at_controls_both_stamps_and_silence_detector_is_quiet(self):
        from scripts import triage_incident

        self._build()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--done"], "Backdated step", summary="Finished earlier", at="2026-05-05 08:15")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        tasks_after = self.tasks_path.read_text(encoding="utf-8")
        expected_row = f"- [x] [{ACTOR_A} @ 2026-05-05 08:15] Step 8: Backdated step"
        self.assertIn(expected_row, tasks_after)
        row_line = [l for l in tasks_after.splitlines() if l == expected_row][0]
        self.assertTrue(triage_incident._TOP_TASK_RE.match(row_line), "row must parse with _TOP_TASK_RE")
        rest = triage_incident._TOP_TASK_RE.match(row_line).group(2)
        self.assertTrue(triage_incident._STEP_STAMP_RE.match(rest), "stamp must parse with _STEP_STAMP_RE")
        alpha_after = (self.root / PROFILE_RELS[ACTOR_A]).read_text(encoding="utf-8")
        self.assertIn(
            f"| 2026-05-05 | User | {ACTOR_A} | Finished earlier | DONE |", alpha_after,
            "telemetry date must be the same day as --at",
        )
        self.assertEqual(
            triage_incident.detect_telemetry_silence(self.tasks_path, self.root),
            [],
            "a recorded completed step must not be reported telemetry-silent",
        )

    def test_12a_json_shape_done(self):
        self._build()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--done"], "Ship it", summary="Shipped")
            + ["--repo-root", str(self.root), "--json"]
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        payload = json.loads(res.stdout)
        self.assertEqual(
            set(payload),
            {
                "ok", "mode", "step", "actor_id", "tasks_file", "profile_file",
                "task_row", "checkpoint", "telemetry_row",
            },
        )
        self.assertIs(payload["ok"], True)
        self.assertEqual(payload["mode"], "done")
        self.assertEqual(payload["step"], 8)
        self.assertEqual(payload["actor_id"], ACTOR_A)
        self.assertEqual(payload["tasks_file"], str(self.tasks_path))
        self.assertEqual(payload["profile_file"], str(self.root / PROFILE_RELS[ACTOR_A]))
        self.assertEqual(payload["task_row"], f"- [x] [{ACTOR_A} @ 2026-12-01 10:30] Step 8: Ship it")
        self.assertIsNone(payload["checkpoint"])
        self.assertEqual(payload["telemetry_row"], f"| 2026-12-01 | User | {ACTOR_A} | Shipped | DONE |")

    def test_12b_json_shape_open(self):
        self._build()
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--open"], "Open work", goal="G", next_text="N")
            + ["--repo-root", str(self.root), "--json"]
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        payload = json.loads(res.stdout)
        self.assertIs(payload["ok"], True)
        self.assertEqual(payload["mode"], "open")
        self.assertIsNone(payload["telemetry_row"])
        self.assertIsNone(payload["profile_file"])
        self.assertEqual(len(payload["checkpoint"]), 5)
        self.assertEqual(payload["checkpoint"][0], "  - goal: G")
        self.assertEqual(payload["checkpoint"][-1], "  - next: N")


class TestDurabilityHardening(RecordStepFixtureTest):
    """Dispatcher hardening (2026-12-01), found on review of the first version:
    --close needs no title and reports the real flipped row; a concurrent
    writer between read and lock is never overwritten; a profile_path that
    escapes the repository is refused; the status flip tolerates wide row
    spacing; rare line separators survive a write."""

    def _open_step(self, title: str = "Fix the loader") -> None:
        res = _run_cli(
            self._cli_args(
                ACTOR_A, ["--open"], title, goal="g", next_text="n",
                at="2026-12-01 09:00",
            )
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_14_close_needs_no_title_and_reports_the_real_row(self):
        self._build()
        self._open_step()
        res = _run_cli(
            ["--actor-id", ACTOR_A, "--close", "8", "--summary", "S",
             "--at", "2026-12-01 11:00", "--json", "--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        real_rows = [
            line for line in self.tasks_path.read_text(encoding="utf-8").split("\n")
            if "Step 8: Fix the loader" in line
        ]
        self.assertEqual(real_rows, [payload["task_row"]])

    def test_15_refuses_when_the_ledger_changed_before_the_lock(self):
        self._build()
        self._open_step()
        from scripts import record_step

        real_lock = record_step.file_lock
        raced = {"done": False}

        def racing_lock(path, *lock_args, **lock_kwargs):
            if not raced["done"]:
                raced["done"] = True
                with open(self.tasks_path, "a", encoding="utf-8", newline="\n") as fh:
                    fh.write("- [x] [other @ 2026-12-01 10:00] Step 20: concurrent row\n")
            return real_lock(path, *lock_args, **lock_kwargs)

        profile_path = self.root / PROFILE_RELS[ACTOR_A]
        profile_before = profile_path.read_bytes()
        with mock.patch.object(record_step, "file_lock", racing_lock):
            with contextlib.redirect_stderr(io.StringIO()):
                rc = record_step.main(
                    self._cli_args(ACTOR_A, ["--close", "8"], "Fix the loader", summary="S")
                    + ["--repo-root", str(self.root)]
                )
        self.assertEqual(rc, 2)
        tasks_after = self.tasks_path.read_text(encoding="utf-8")
        self.assertIn("Step 20: concurrent row", tasks_after)
        self.assertNotIn(f"- [x] [{ACTOR_A} @ 2026-12-01 09:00] Step 8", tasks_after)
        self.assertEqual(profile_path.read_bytes(), profile_before)
        self._assert_only_ledger_locks()

    def test_16_profile_path_must_stay_inside_the_repository(self):
        from scripts import record_step

        self._build()
        for escaping in ("../outside/profile.md", str(self.root.parent / "abs-profile.md")):
            with self.assertRaises(record_step.RecordStepRefusal):
                record_step.resolve_profile_path(self.root, escaping)
        self.assertEqual(
            record_step.resolve_profile_path(self.root, PROFILE_RELS[ACTOR_A]),
            (self.root / PROFILE_RELS[ACTOR_A]).resolve(),
        )

    def test_17_status_flip_survives_wide_row_spacing(self):
        self._build(tasks_text=TASKS_NORMAL.replace("- [>] [", "-  [>] [", 1))
        res = _run_cli(
            ["--actor-id", ACTOR_A, "--close", "3", "--summary", "S",
             "--at", "2026-12-01 11:00", "--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        text = self.tasks_path.read_text(encoding="utf-8")
        self.assertIn(f"-  [x] [{ACTOR_A} @ 2026-11-29 10:00] Step 3: Refactor the loader", text)
        self.assertNotIn("[>]", text)

    def test_18_rare_line_separators_are_preserved(self):
        self._build(
            tasks_text=TASKS_NORMAL.replace(
                "Coordination registry for tasks", "Coordination\x0cregistry for tasks"
            )
        )
        profile_path = self.root / PROFILE_RELS[ACTOR_A]
        _write_text(
            profile_path,
            profile_path.read_text(encoding="utf-8").replace(
                "Be excellent", "Be\u2028excellent"
            ),
        )
        res = _run_cli(
            self._cli_args(ACTOR_A, ["--done"], "Ship it", summary="S")
            + ["--repo-root", str(self.root)]
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("Coordination\x0cregistry", self.tasks_path.read_text(encoding="utf-8"))
        self.assertIn("Be\u2028excellent", profile_path.read_text(encoding="utf-8"))


class TestPureFunctions(unittest.TestCase):
    """Direct-import unit tests for the importable helpers."""

    def setUp(self):
        from scripts import record_step

        self.rs = record_step

    def test_next_step_number_variants(self):
        # A step row leads with its number; a bare line that mentions one is
        # no row and reserves nothing (the second unit remainders, Step 211).
        self.assertEqual(self.rs.next_step_number("", None), 1)
        self.assertEqual(self.rs.next_step_number("no steps here", None), 1)
        self.assertEqual(self.rs.next_step_number("Step 3: a\nStep 4: b", None), 1)
        self.assertEqual(
            self.rs.next_step_number("- [x] [a @ t] Step 3: x\n- [x] [b @ t] Step 4: y", None), 5
        )
        self.assertEqual(
            self.rs.next_step_number("- [x] [a @ t] Step 3: x", "- [x] [b @ t] Step 7: archived"), 8
        )
        self.assertEqual(self.rs.next_step_number("", "Step 2: archived only"), 1)

    def test_locate_binding_found_and_missing(self):
        found = self.rs.locate_binding(REGISTRY, ACTOR_B2)
        self.assertIsNotNone(found)
        binding, role_id, inst_id = found
        self.assertEqual(role_id, "agent-beta")
        self.assertEqual(inst_id, "zc-main")
        self.assertEqual(binding["profile_path"], PROFILE_RELS[ACTOR_B2])
        self.assertIsNone(self.rs.locate_binding(REGISTRY, UNKNOWN_ACTOR))

    def test_build_task_row_and_telemetry_row_exact(self):
        self.assertEqual(
            self.rs.build_task_row("x", ACTOR_A, "2026-12-01 10:30", 8, "Ship it"),
            f"- [x] [{ACTOR_A} @ 2026-12-01 10:30] Step 8: Ship it",
        )
        self.assertEqual(
            self.rs.build_telemetry_row("2026-12-01", ACTOR_A, "Shipped", "DONE"),
            f"| 2026-12-01 | User | {ACTOR_A} | Shipped | DONE |",
        )

    def _normal_lines(self) -> list:
        return TASKS_NORMAL.splitlines()

    def test_find_insert_index_after_last_row_with_sublines(self):
        lines = self._normal_lines()
        idx = self.rs.find_insert_index(lines)
        self.assertEqual(lines[idx - 1], "  - next: implement the loader fix")
        self.assertEqual(lines[idx], "", "insertion must happen before the blank separator")
        self.assertEqual(lines[idx + 1], "---")

    def test_find_insert_index_empty_section_after_heading_and_blank(self):
        lines = TASKS_EMPTY_PLAN.splitlines()
        idx = self.rs.find_insert_index(lines)
        plan_idx = lines.index("## Execution Plan and Checklist")
        self.assertEqual(idx, plan_idx + 2)
        self.assertEqual(lines[plan_idx + 1], "")

    def test_find_insert_index_missing_section_raises_refusal(self):
        with self.assertRaises(self.rs.RecordStepRefusal):
            self.rs.find_insert_index(["# Tasks", "no sections here"])

    def test_resolve_repo_root_explicit_and_default(self):
        root = Path(tempfile.mkdtemp(prefix="record_step_root_")).resolve()
        bare = Path(tempfile.mkdtemp(prefix="record_step_bare_")).resolve()
        try:
            _build_repo(root)
            self.assertEqual(self.rs.resolve_repo_root(str(root)), root)
            prev = os.getcwd()
            try:
                os.chdir(str(root / ".agents" / "project_knowledge"))
                self.assertEqual(self.rs.resolve_repo_root(None), root)
                os.chdir(str(bare))
                self.assertIsNone(self.rs.resolve_repo_root(None))
            finally:
                os.chdir(prev)
        finally:
            shutil.rmtree(str(root), ignore_errors=True)
            shutil.rmtree(str(bare), ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
