#!/usr/bin/env python3
"""
Record Task Step CLI Utility.
Zero-dependency utility (pure Python 3.10+ standard library).

One validated, atomic command that records a task step in the tasks.md ledger
(`.agents/project_knowledge/tasks.md`) and its telemetry row in the acting
role's profile, replacing hand-typed rows:

    python scripts/record_step.py --actor-id <qualified actor_id> \
        (--open | --done | --close <N>) --title "<text>" \
        [--goal T] [--decided T] [--done-list T] [--open-list T] [--next T] \
        [--summary T] [--result T] [--step N] [--at "YYYY-MM-DD HH:MM"] \
        [--repo-root PATH] [--dry-run] [--json]

Fail-closed identity: the actor_id must resolve against
`.agents/meta-project.json` to an active binding on an active installation,
and the telemetry target is exactly that binding's profile_path. On any
refusal nothing is written.

Ledger stage 2 (2026-12-10), Assignments: the intake dispatcher opens one
per large change and closes it when all its tasks are closed. The row is
marked inside itself (`**Assignment N:**`) and every task row of it stands
at column 0 under it, so each reader of the ledger keeps reading the same
lines; a new step row lands under the newest open Assignment.

The `status:` line of an Assignment is derived from its rows. Every write of
this tool recounts every Assignment of the live ledger, whichever unit it
writes in, so a line left stale by a hand edit or by a repair outside the
tool heals at the next write; `--assignment-recount` does it on demand, writes
nothing when every line is true, and its `--dry-run` exits 2 while a line is
stale. The next step number counts step rows, never a mention of one.

    python scripts/record_step.py --actor-id <dispatcher actor_id> \
        --assignment-open --title "<text>" [--plan <path|url>] [--mode route|chain]
    python scripts/record_step.py --actor-id <dispatcher actor_id> \
        --assignment-close <N> --summary "<text>"
    python scripts/record_step.py --actor-id <dispatcher actor_id> \
        --assignment-mode <N> --mode <route|chain> --summary "<text>"
    python scripts/record_step.py --actor-id <actor_id> --open ... [--assignment <N>]
    python scripts/record_step.py --actor-id <actor_id> --assignment-recount [--dry-run]

Exit codes: 0 ok; 2 refusal; 1 unexpected error.
"""

from __future__ import annotations

import argparse
import contextlib
import json
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

try:  # shared helpers (ADR #22): package-style import (tests: from
    # scripts.record_step import ...)
    from scripts._common import (
        DISPATCHER_ROLE_ID,
        VALID_INTERACTION_MODES,
        _error_envelope,
        _local_now_hm,
        file_lock,
    )
    from scripts.record_obs import _atomic_write_text
    from scripts._privacy import PrivacyRefusal, sanitize_group_or_refuse
    from scripts.verify_identity import (
        evaluate_actor_admission,
        load_registry,
        resolve_interaction_mode,
        validate_identity_registry,
    )
except ImportError:  # direct script execution: python scripts/record_step.py
    from _common import (
        DISPATCHER_ROLE_ID,
        VALID_INTERACTION_MODES,
        _error_envelope,
        _local_now_hm,
        file_lock,
    )
    from record_obs import _atomic_write_text
    from _privacy import PrivacyRefusal, sanitize_group_or_refuse
    from verify_identity import (
        evaluate_actor_admission,
        load_registry,
        resolve_interaction_mode,
        validate_identity_registry,
    )

try:  # D1 (A65 W15-α.1): the ledger-FILE mechanics moved to the core module
    # scripts/_ledger_file.py. This engine PHYSICALLY re-exports them so the
    # existing import surface (and the ~191 test refs) stay valid until α.3;
    # the bodies live in core (a physical split, not a label flip).
    from scripts._ledger_file import (
        RecordStepRefusal, find_insert_index, find_task_insert_index, find_telemetry_append_index,
        reconcile_title_step, build_task_row, build_assignment_row, build_telemetry_row,
        build_checkpoint_lines, find_step_row_numbers, next_step_number, next_assignment_number,
        step_number_recorded, find_step_rows, replace_checkpoint_lines, assignment_of_row,
        find_assignment_rows, assignment_unit_end, assignment_open_work, assignment_status,
        set_assignment_status, assignment_status_line, recount_assignment_status, assignment_mode,
        set_assignment_mode, telemetry_mentions_label, locate_telemetry_section, telemetry_mentions_step,
        _validate_text, resolve_stamp, _subline_block_end, _replace_lines,
        _insert_lines, _read_text_or_refuse, _recount_change_line,
        TASKS_REF, DEFAULT_TASKS_REL,
        AT_STAMP_RE, TASKS_SECTION_HEADING, CHECKPOINT_KEYS, OPEN_STATUSES,
        AssignmentRow, TELEMETRY_HEADING_RE, TITLE_STEP_PREFIX_RE, ROW_LEADING_STEP_RE,
        ROW_STEP_NUMBER_RE, OPEN_ROW_RE, ASSIGNMENT_MARKER_RE, HEADING_RE,
    )
except ImportError:  # direct script execution: python scripts/record_step.py
    from _ledger_file import (
        RecordStepRefusal, find_insert_index, find_task_insert_index, find_telemetry_append_index,
        reconcile_title_step, build_task_row, build_assignment_row, build_telemetry_row,
        build_checkpoint_lines, find_step_row_numbers, next_step_number, next_assignment_number,
        step_number_recorded, find_step_rows, replace_checkpoint_lines, assignment_of_row,
        find_assignment_rows, assignment_unit_end, assignment_open_work, assignment_status,
        set_assignment_status, assignment_status_line, recount_assignment_status, assignment_mode,
        set_assignment_mode, telemetry_mentions_label, locate_telemetry_section, telemetry_mentions_step,
        _validate_text, resolve_stamp, _subline_block_end, _replace_lines,
        _insert_lines, _read_text_or_refuse, _recount_change_line,
        TASKS_REF, DEFAULT_TASKS_REL,
        AT_STAMP_RE, TASKS_SECTION_HEADING, CHECKPOINT_KEYS, OPEN_STATUSES,
        AssignmentRow, TELEMETRY_HEADING_RE, TITLE_STEP_PREFIX_RE, ROW_LEADING_STEP_RE,
        ROW_STEP_NUMBER_RE, OPEN_ROW_RE, ASSIGNMENT_MARKER_RE, HEADING_RE,
    )

# The D1 re-export surface (A65 W15-α.1): __all__ covers the shim above +
# _local_now_hm (contract-pinned: test_triage_incident.py:1244/:1261) —
# the house-style mechanism (_privacy.py:488 et al.) that reads the
# re-exports as USED. Until the α.3 re-point the engine remains the
# canonical import path for the ~191 existing refs.
__all__ = [
    "_local_now_hm",
    "RecordStepRefusal",
    "find_insert_index",
    "find_task_insert_index",
    "find_telemetry_append_index",
    "reconcile_title_step",
    "build_task_row",
    "build_assignment_row",
    "build_telemetry_row",
    "build_checkpoint_lines",
    "find_step_row_numbers",
    "next_step_number",
    "next_assignment_number",
    "step_number_recorded",
    "find_step_rows",
    "replace_checkpoint_lines",
    "assignment_of_row",
    "find_assignment_rows",
    "assignment_unit_end",
    "assignment_open_work",
    "assignment_status",
    "set_assignment_status",
    "assignment_status_line",
    "recount_assignment_status",
    "assignment_mode",
    "set_assignment_mode",
    "telemetry_mentions_label",
    "locate_telemetry_section",
    "telemetry_mentions_step",
    "_validate_text",
    "resolve_stamp",
    "_subline_block_end",
    "_replace_lines",
    "_insert_lines",
    "_read_text_or_refuse",
    "_recount_change_line",
    "TASKS_REF",
    "DEFAULT_TASKS_REL",
    "AT_STAMP_RE",
    "TASKS_SECTION_HEADING",
    "CHECKPOINT_KEYS",
    "OPEN_STATUSES",
    "AssignmentRow",
    "TELEMETRY_HEADING_RE",
    "TITLE_STEP_PREFIX_RE",
    "ROW_LEADING_STEP_RE",
    "ROW_STEP_NUMBER_RE",
    "OPEN_ROW_RE",
    "ASSIGNMENT_MARKER_RE",
    "HEADING_RE",
]

DEFAULT_ARCHIVE_REL = Path(".agents/project_knowledge/archive/tasks_archive.md")
DEFAULT_REGISTRY_REL = Path(".agents/meta-project.json")

ARCHIVE_REF = str(DEFAULT_ARCHIVE_REL)
REGISTRY_REF = str(DEFAULT_REGISTRY_REL)


REFUSED_CODE = "RECORD_STEP_REFUSED"
# In-flight -> closed, whatever the spacing between '-', '[' and the status.
STATUS_FLIP_RE = re.compile(r"^(-\s*\[)>(\])")
# A telemetry row that names a ledger row this way reads as its double close.
ROW_LABEL_RE = re.compile(r"\b(?:Step|Assignment) \d+:")




# ---------------------------------------------------------------------------
# Pure helpers (importable for unit tests).
# ---------------------------------------------------------------------------
def resolve_repo_root(explicit: Optional[str]) -> Optional[Path]:
    """Repo root from --repo-root, or auto-detected upward from the current
    directory for `.agents/meta-project.json` (None when not found)."""
    if explicit:
        return Path(explicit).resolve()
    current = Path.cwd().resolve()
    while True:
        if (current / DEFAULT_REGISTRY_REL).is_file():
            return current
        if current.parent == current:
            return None
        current = current.parent


def resolve_profile_path(repo_root: Path, profile_rel: str) -> Path:
    """Absolute profile path for a binding's `profile_path`, refused when it
    resolves outside the repository (the registry is data, not a path oracle)."""
    root = repo_root.resolve()
    candidate = Path(profile_rel)
    resolved = (candidate if candidate.is_absolute() else root / candidate).resolve()
    if resolved != root and root not in resolved.parents:
        raise RecordStepRefusal(
            profile_rel,
            "profile_path escapes the repository",
            "a profile_path inside the repository",
            f"{profile_rel} resolves outside {root}",
            "fix the binding's profile_path via manage-meta-project, then re-run",
        )
    return resolved










def locate_binding(
    registry: Dict[str, Any], actor_id: str
) -> Optional[Tuple[Dict[str, Any], str, str]]:
    """Locate the binding whose actor_id equals `actor_id` across
    `roles.<role>.bindings.<installation>`.
    Returns (binding, role_id, installation_id) or None when absent."""
    roles = registry.get("roles") or {}
    if not isinstance(roles, dict):
        return None
    for role_id, role_data in roles.items():
        if not isinstance(role_data, dict):
            continue
        bindings = role_data.get("bindings") or {}
        if not isinstance(bindings, dict):
            continue
        for inst_id, binding in bindings.items():
            if isinstance(binding, dict) and binding.get("actor_id") == actor_id:
                return binding, str(role_id), str(inst_id)
    return None


























































# ---------------------------------------------------------------------------
# Identity resolution (fail closed, zero writes on refusal).
# ---------------------------------------------------------------------------
def _resolve_identity(
    repo_root: Path, actor_id: str
) -> Tuple[Dict[str, Any], Dict[str, Any], str, str]:
    registry, load_error = load_registry(repo_root)
    if load_error or registry is None:
        raise RecordStepRefusal(
            REGISTRY_REF,
            "identity registry is missing or unreadable",
            f"readable JSON registry at {REGISTRY_REF}",
            load_error or "registry is None",
            "initialize or repair the registry via init-meta-project, then re-run",
        )
    valid, errors = validate_identity_registry(repo_root)
    if not valid:
        raise RecordStepRefusal(
            REGISTRY_REF,
            "identity registry validation failed",
            "a schema-valid registry in sync with role profiles",
            f"{len(errors)} validation issue(s) detected",
            "repair the registry/profiles per the issues listed below, then re-run",
            details=[f"  * {error}" for error in errors],
        )
    located = locate_binding(registry, actor_id)
    if located is None:
        raise RecordStepRefusal(
            REGISTRY_REF,
            "unknown actor_id",
            f"'{actor_id}' present as a binding in {REGISTRY_REF}",
            f"no roles.<role>.bindings.<installation> entry matches '{actor_id}'",
            "fix --actor-id or register the binding via manage-meta-project, then re-run",
        )
    binding, role_id, inst_id = located
    denial = evaluate_actor_admission(registry, dict(binding, installation_id=inst_id))
    if denial:
        raise RecordStepRefusal(
            REGISTRY_REF,
            denial,
            "an 'active' binding on an 'active' installation",
            f"admission denied for '{actor_id}'",
            "activate the binding/installation via manage-meta-project, then re-run",
        )
    return registry, binding, role_id, inst_id






def _privacy_group_gate(
    fields: List[Tuple[str, Optional[str]]],
) -> List[Optional[str]]:
    """The record-wide writer gate (packet h-f33867db1673, WS2): every
    present field of one record sanitizes against ONE shared alias table —
    the same object keeps one designation across the record's fields and
    distinct objects keep distinct designations. None fields pass through;
    refusal keeps the per-field context contract (the first offending field
    names its own context)."""
    names = [name for name, value in fields if value is not None]
    values = [value for _, value in fields if value is not None]
    redacted = sanitize_group_or_refuse(
        values, contexts=[f"record_step --{name}" for name in names]
    )
    mapped = dict(zip(names, redacted))
    return [mapped.get(name, value) for name, value in fields]


def _mode_of(args: argparse.Namespace) -> str:
    """The command mode: open | done | close | assignment-open |
    assignment-close | assignment-mode | assignment-recount."""
    if args.open:
        return "open"
    if args.done:
        return "done"
    if args.close is not None:
        return "close"
    if args.assignment_open:
        return "assignment-open"
    if args.assignment_mode is not None:
        return "assignment-mode"
    if args.assignment_recount:
        return "assignment-recount"
    return "assignment-close"


def _run_command(args: argparse.Namespace) -> int:
    mode = _mode_of(args)
    actor_id = args.actor_id.strip()
    # A new row names itself (--open, --done, --assignment-open); a close
    # flips an existing row.
    new_row = mode in ("open", "done", "assignment-open")

    # -- 1. Pure input validation (no filesystem access yet). ---------------
    title = _validate_text(args.title, "title", TASKS_REF, required=new_row, forbid_pipes=False)
    summary = None
    result = None
    if mode in ("done", "close", "assignment-close", "assignment-mode"):
        summary = _validate_text(
            args.summary, "summary", TASKS_REF, required=True, forbid_pipes=True
        )
        result = (
            _validate_text(args.result, "result", TASKS_REF, required=False, forbid_pipes=True)
            or "DONE"
        )
    goal = _validate_text(args.goal, "goal", TASKS_REF, required=False, forbid_pipes=False)
    decided = _validate_text(args.decided, "decided", TASKS_REF, required=False, forbid_pipes=False)
    done_list = _validate_text(args.done_list, "done-list", TASKS_REF, required=False, forbid_pipes=False)
    open_list = _validate_text(args.open_list, "open-list", TASKS_REF, required=False, forbid_pipes=False)
    next_text = _validate_text(args.next, "next", TASKS_REF, required=False, forbid_pipes=False)
    # Privacy gate (Assignment 13 P3; group form from packet h-f33867db1673,
    # WS2): the ledger- and telemetry-bound free text passes the writer gate
    # before any write — BLOCK-severity secrets refuse, identifiers and
    # machine paths redact against ONE shared alias table for the whole
    # record. --plan joined the gate in P3b (adjudication 3): it feeds the
    # Assignment row, and its gate runs at its validation site below, after
    # the path check.
    title, summary, result, goal, decided, done_list, open_list, next_text = (
        _privacy_group_gate([
            ("title", title),
            ("summary", summary),
            ("result", result),
            ("goal", goal),
            ("decided", decided),
            ("done-list", done_list),
            ("open-list", open_list),
            ("next", next_text),
        ])
    )
    if mode == "open":
        if not goal:
            raise RecordStepRefusal(
                TASKS_REF,
                "--open requires --goal",
                "a non-empty --goal checkpoint key",
                "--goal is missing",
                "re-run with --goal <text>",
            )
        if not next_text:
            raise RecordStepRefusal(
                TASKS_REF,
                "--open requires --next",
                "a non-empty --next checkpoint key (single next step + executor)",
                "--next is missing",
                "re-run with --next <text>",
            )
    if mode == "close" and args.close < 1:
        raise RecordStepRefusal(
            TASKS_REF,
            "--close N must be a positive step number",
            "N >= 1",
            f"--close {args.close}",
            "re-run with the in-flight step number",
        )
    if args.step is not None and args.step < 1:
        raise RecordStepRefusal(
            TASKS_REF,
            "--step must be a positive step number",
            "N >= 1",
            f"--step {args.step}",
            "re-run with a positive --step or drop it for auto-numbering",
        )
    if mode == "assignment-close" and args.assignment_close < 1:
        raise RecordStepRefusal(
            TASKS_REF,
            "--assignment-close N must be a positive Assignment number",
            "N >= 1",
            f"--assignment-close {args.assignment_close}",
            "re-run with the in-flight Assignment number",
        )
    if mode == "assignment-mode" and args.assignment_mode < 1:
        raise RecordStepRefusal(
            TASKS_REF,
            "--assignment-mode N must be a positive Assignment number",
            "N >= 1",
            f"--assignment-mode {args.assignment_mode}",
            "re-run with the number of the open Assignment",
        )
    if args.assignment is not None and (args.assignment < 1 or mode not in ("open", "done")):
        raise RecordStepRefusal(
            TASKS_REF,
            "--assignment N names the open Assignment a new step row belongs to",
            "N >= 1, together with --open or --done",
            f"--assignment {args.assignment} with mode '{mode}'",
            "pass --assignment N together with --open or --done, or drop the flag",
        )
    plan = None
    task_mode = None
    if mode in ("assignment-open", "assignment-mode"):
        if mode == "assignment-open":
            plan = _validate_text(args.plan, "plan", TASKS_REF, required=False, forbid_pipes=False)
        task_mode = _validate_text(args.mode, "mode", TASKS_REF, required=False, forbid_pipes=False)
        if mode == "assignment-mode" and task_mode is None:
            raise RecordStepRefusal(
                TASKS_REF,
                "--assignment-mode requires --mode",
                "the new mode of the Assignment",
                "--mode is missing",
                "re-run with --mode route or --mode chain",
            )
        if task_mode is not None and task_mode not in VALID_INTERACTION_MODES:
            raise RecordStepRefusal(
                TASKS_REF,
                "--mode must be route or chain",
                " or ".join(VALID_INTERACTION_MODES),
                f"--mode {task_mode}",
                "re-run with --mode route, --mode chain, or without the flag "
                "for the effective mode of the installation",
            )
        if mode == "assignment-mode":
            # A telemetry row that names "Step N:" or "Assignment N:" makes the
            # close of that row refuse as a double close — and a mode may be
            # changed as often as the dispatcher needs to.
            label = ROW_LABEL_RE.search(summary)
            if label:
                raise RecordStepRefusal(
                    TASKS_REF,
                    f"the summary carries the label '{label.group(0)}'",
                    "a summary that names no ledger row as 'Step N:' or 'Assignment N:'",
                    f"--summary names '{label.group(0)}'",
                    "the close commands read such a label in a telemetry row as a double "
                    "close; name the row without the colon",
                )
    if mode == "assignment-recount" and args.mode is not None:
        # A mode passed here was meant for --assignment-mode: a silent no-op
        # on the mode would hide the slip.
        raise RecordStepRefusal(
            TASKS_REF,
            "--assignment-recount takes no --mode",
            "no --mode: the command rewrites status lines, no mode",
            f"--mode {args.mode}",
            "to change the mode of an Assignment pass --assignment-mode <N> --mode <mode>; "
            "for a recount drop the flag",
        )

    # -- 2. Repo root + fail-closed identity. -------------------------------
    repo_root = resolve_repo_root(args.repo_root)
    if repo_root is None:
        raise RecordStepRefusal(
            REGISTRY_REF,
            "identity registry is missing or unreadable",
            f"{REGISTRY_REF} at or above the current directory",
            "no .agents/meta-project.json found on the upward walk",
            "run inside the repository or pass --repo-root explicitly",
        )
    registry, binding, role_id, inst_id = _resolve_identity(repo_root, actor_id)
    if mode == "assignment-open" and role_id != DISPATCHER_ROLE_ID:
        raise RecordStepRefusal(
            REGISTRY_REF,
            "only the dispatcher opens an Assignment",
            f"an actor bound to the '{DISPATCHER_ROLE_ID}' role",
            f"'{actor_id}' is bound to role '{role_id}'",
            "the intake dispatcher writes the Assignment; record tasks with "
            "--open under the open Assignment",
        )
    if mode == "assignment-mode" and role_id != DISPATCHER_ROLE_ID:
        raise RecordStepRefusal(
            REGISTRY_REF,
            "only the dispatcher changes the mode of an Assignment",
            f"an actor bound to the '{DISPATCHER_ROLE_ID}' role",
            f"'{actor_id}' is bound to role '{role_id}'",
            "the intake dispatcher writes the mode line; record tasks with "
            "--open under the open Assignment",
        )
    if plan and "://" not in plan and not (repo_root / plan).is_file():
        raise RecordStepRefusal(
            TASKS_REF,
            "--plan names no file of the repository",
            "the path of an existing file, relative to the repository root, or a URL",
            f"--plan {plan}",
            "pass the plan file as it lies in the repository, a URL, or drop the flag",
        )
    # Privacy gate (P3b adjudication 3): --plan feeds the Assignment row.
    # The gate runs AFTER the path validation (the existence check must see
    # the value as typed) and BEFORE any write, so the row records the
    # redacted value and a BLOCK secret refuses with the safe message.
    plan = _privacy_group_gate([("plan", plan)])[0]

    profile_rel = binding.get("profile_path")
    if not profile_rel or not str(profile_rel).strip():
        raise RecordStepRefusal(
            REGISTRY_REF,
            "binding has no profile_path",
            "a telemetry profile_path on the binding",
            f"binding for '{actor_id}' carries no profile_path",
            "set profile_path via manage-meta-project, then re-run",
        )
    profile_ref = str(profile_rel).replace("\\", "/")
    profile_path = resolve_profile_path(repo_root, str(profile_rel))
    if not profile_path.is_file():
        raise RecordStepRefusal(
            profile_ref,
            "telemetry profile file not found",
            f"existing profile at {profile_ref}",
            "profile file is missing",
            "restore the role profile, then re-run",
        )

    tasks_path = repo_root / DEFAULT_TASKS_REL
    tasks_text = _read_text_or_refuse(tasks_path, TASKS_REF, must_exist=True) or ""
    archive_text = _read_text_or_refuse(
        repo_root / DEFAULT_ARCHIVE_REL, ARCHIVE_REF, must_exist=False
    )
    profile_text = _read_text_or_refuse(profile_path, profile_ref, must_exist=True) or ""

    # -- 3. Step number + title reconciliation + row content. ---------------
    stamp = resolve_stamp(args.at, TASKS_REF)
    step: Optional[int] = None
    number: Optional[int] = None
    previous_mode: Optional[str] = None
    if mode == "close":
        step = args.close
    elif mode == "assignment-close":
        number = args.assignment_close
    elif mode == "assignment-mode":
        number = args.assignment_mode
    elif mode == "assignment-open":
        number = next_assignment_number(tasks_text, archive_text)
    elif mode == "assignment-recount":
        pass  # no row is written
    elif args.step is not None:
        step = args.step
    else:
        step = next_step_number(tasks_text, archive_text)
    if mode in ("open", "done"):
        if args.step is not None and step_number_recorded(tasks_text, archive_text, step):
            raise RecordStepRefusal(
                TASKS_REF,
                f"Step {step} is already recorded",
                "a number no row of tasks.md or of the archive leads with",
                f"a row 'Step {step}:' exists",
                "drop --step for the next free number, or pass a free one",
            )
        title = reconcile_title_step(title, step)
    status = ">" if mode in ("open", "assignment-open") else "x"
    task_row: Optional[str]
    if number is not None:
        task_row = build_assignment_row(status, actor_id, stamp, number, title)
    elif step is not None:
        task_row = build_task_row(status, actor_id, stamp, step, title)
    else:
        task_row = None  # the recount writes no row

    checkpoint_lines: Optional[List[str]] = None
    assignment_lines: Optional[List[str]] = None
    telemetry_row: Optional[str] = None
    new_profile_text: Optional[str] = None

    # split("\n"), not splitlines(): \x0c, \u2028 and the like inside a line
    # must survive the round trip as they are.
    lines = tasks_text.split("\n")
    # A status line that is stale before this command is healed by the same
    # write and named in the report.
    stale_before = {
        change["assignment"]: change["written"]
        for change in recount_assignment_status(lines)[1]
    }
    if mode == "assignment-open":
        # The newest unit of the ledger, after the last block; one blank line
        # above it, none under a heading that already has one.
        if task_mode is None:
            task_mode = resolve_interaction_mode(registry, inst_id)["mode"]
        assignment_lines = [
            f"  - plan: {plan or 'n/a'}",
            f"  - mode: {task_mode}",
            "  - status: open — 0 of 0 tasks closed",
        ]
        insert_idx = find_insert_index(lines)
        inserted = [task_row, *assignment_lines]
        if insert_idx > 0 and lines[insert_idx - 1].strip() != "":
            inserted.insert(0, "")
        new_tasks_text = _replace_lines(
            tasks_text, lines[:insert_idx] + inserted + lines[insert_idx:]
        )
    elif mode in ("open", "done"):
        # New row: inside the Execution Plan section only, under an open
        # Assignment when the ledger has one.
        insert_idx, _owner = find_task_insert_index(lines, args.assignment)
        if mode == "open":
            checkpoint_lines = build_checkpoint_lines(
                goal, decided, done_list, open_list, next_text
            )
        new_tasks_text = _replace_lines(
            tasks_text,
            lines[:insert_idx] + [task_row, *(checkpoint_lines or [])] + lines[insert_idx:],
        )
        if mode == "done":
            profile_lines = profile_text.split("\n")
            _, _, append_idx = find_telemetry_append_index(profile_lines, profile_ref)
            telemetry_row = build_telemetry_row(stamp[:10], actor_id, summary, result)
            new_profile_text = _insert_lines(profile_text, append_idx, [telemetry_row])
    elif mode == "close":  # flip the own in-flight row, never insert a new one.
        hits = find_step_rows(lines, step)
        inflight = [h for h in hits if h[1] == ">"]
        if not hits:
            raise RecordStepRefusal(
                TASKS_REF,
                f"close: Step {step} row not found",
                f"an in-flight '- [>] ... Step {step}:' row in tasks.md",
                f"no row mentions 'Step {step}:'",
                "check the step number or open the step first",
            )
        if not inflight:
            found_statuses = ", ".join(sorted({f"- [{h[1]}]" for h in hits}))
            raise RecordStepRefusal(
                TASKS_REF,
                f"close: Step {step} row is not in-flight",
                "an in-flight '- [>]' row",
                f"row status(es): {found_statuses}",
                "only in-flight steps can be closed",
            )
        mine = [h for h in inflight if h[2] == actor_id]
        if not mine:
            owners = ", ".join(sorted({h[2] for h in inflight}))
            raise RecordStepRefusal(
                TASKS_REF,
                f"close: Step {step} row belongs to another actor",
                f"the in-flight row stamped with '{actor_id}'",
                f"row owner(s): {owners}",
                "another role's row may not be edited; present the conflict to the user",
            )
        profile_lines = profile_text.split("\n")
        heading_idx, section_end, append_idx = find_telemetry_append_index(
            profile_lines, profile_ref
        )
        if telemetry_mentions_step(profile_lines, heading_idx, section_end, step):
            raise RecordStepRefusal(
                profile_ref,
                f"telemetry row already mentions Step {step}",
                f"no telemetry row of '{actor_id}' mentioning 'Step {step}:'",
                "a telemetry row already records this step (double close)",
                "the step is already recorded; no further telemetry row is needed",
            )
        updates: Dict[str, str] = {}
        if open_list:
            updates["open"] = open_list
        if next_text:
            updates["next"] = next_text
        row_idx = mine[0][0]
        flipped = list(lines)
        flipped[row_idx] = STATUS_FLIP_RE.sub(r"\1x\2", flipped[row_idx], count=1)
        if updates:
            flipped = replace_checkpoint_lines(flipped, row_idx, updates)
        # The reported row is the real ledger line, not a reconstruction.
        task_row = flipped[row_idx]
        new_tasks_text = _replace_lines(tasks_text, flipped)
        telemetry_row = build_telemetry_row(stamp[:10], actor_id, summary, result)
        new_profile_text = _insert_lines(profile_text, append_idx, [telemetry_row])
    elif mode == "assignment-close":  # flip the own in-flight Assignment row.
        hits = find_assignment_rows(lines, number)
        if not hits:
            raise RecordStepRefusal(
                TASKS_REF,
                f"close: no row mentions 'Assignment {number}:'",
                f"an in-flight '- [>] ... **Assignment {number}:**' row in tasks.md",
                "no such row",
                "check the Assignment number or open it first",
            )
        if len(hits) > 1:
            raise RecordStepRefusal(
                TASKS_REF,
                f"close: Assignment {number} is recorded twice",
                "exactly one row per Assignment number",
                f"{len(hits)} rows",
                "present the duplicate to the user; it is not repaired here",
            )
        row_idx, _number, status_char, owner_id = hits[0]
        if status_char != ">":
            raise RecordStepRefusal(
                TASKS_REF,
                f"close: Assignment {number} row is not in-flight",
                "an in-flight '- [>]' row",
                f"row status '- [{status_char}]'",
                "only an open Assignment can be closed",
            )
        if owner_id != actor_id:
            raise RecordStepRefusal(
                TASKS_REF,
                f"close: Assignment {number} row belongs to another actor",
                f"the in-flight row stamped with '{actor_id}'",
                f"row owner: {owner_id}",
                "another role's row may not be edited; present the conflict to the user",
            )
        open_work = assignment_open_work(lines, row_idx)
        if open_work:
            raise RecordStepRefusal(
                TASKS_REF,
                f"close: Assignment {number} still holds open work",
                "every task row of the Assignment closed",
                f"{len(open_work)} row(s) not closed",
                "close or remove the rows named below, then re-run",
                details=[f"  * {row}" for row in open_work],
            )
        profile_lines = profile_text.split("\n")
        heading_idx, section_end, append_idx = find_telemetry_append_index(
            profile_lines, profile_ref
        )
        if telemetry_mentions_label(
            profile_lines, heading_idx, section_end, f"Assignment {number}:"
        ):
            raise RecordStepRefusal(
                profile_ref,
                f"telemetry row already mentions Assignment {number}",
                f"no telemetry row of '{actor_id}' mentioning 'Assignment {number}:'",
                "a telemetry row already records this Assignment (double close)",
                "it is already recorded; no further telemetry row is needed",
            )
        flipped = list(lines)
        flipped[row_idx] = STATUS_FLIP_RE.sub(r"\1x\2", flipped[row_idx], count=1)
        new_tasks_text = _replace_lines(tasks_text, flipped)
        telemetry_row = build_telemetry_row(stamp[:10], actor_id, summary, result)
        new_profile_text = _insert_lines(profile_text, append_idx, [telemetry_row])
    elif mode == "assignment-mode":  # the dispatcher rewrites the mode line of its own open Assignment.
        hits = find_assignment_rows(lines, number)
        if not hits:
            raise RecordStepRefusal(
                TASKS_REF,
                f"assignment-mode: no row mentions 'Assignment {number}:'",
                f"an open '- [>] ... **Assignment {number}:**' row in tasks.md",
                "no such row",
                "check the Assignment number or open it first",
            )
        if len(hits) > 1:
            raise RecordStepRefusal(
                TASKS_REF,
                f"assignment-mode: Assignment {number} is recorded twice",
                "exactly one row per Assignment number",
                f"{len(hits)} rows",
                "present the duplicate to the user; it is not repaired here",
            )
        row_idx, _number, status_char, owner_id = hits[0]
        if status_char != ">":
            raise RecordStepRefusal(
                TASKS_REF,
                f"assignment-mode: Assignment {number} row is not in-flight",
                "an open '- [>] ... **Assignment N:**' row",
                f"row status '- [{status_char}]'",
                "only an open Assignment takes a new mode",
            )
        if owner_id != actor_id:
            raise RecordStepRefusal(
                TASKS_REF,
                f"assignment-mode: Assignment {number} row belongs to another actor",
                f"the open row stamped with '{actor_id}'",
                f"row owner: {owner_id}",
                "another role's row may not be edited; present the conflict to the user",
            )
        previous_mode = assignment_mode(lines, row_idx)
        if previous_mode is None:
            raise RecordStepRefusal(
                TASKS_REF,
                f"assignment-mode: Assignment {number} carries no mode line",
                "a `  - mode: route` or `  - mode: chain` line under the row",
                "no mode line under the Assignment row",
                "the row is malformed; present it to the user, it is not repaired here",
            )
        if previous_mode == task_mode:
            raise RecordStepRefusal(
                TASKS_REF,
                f"assignment-mode: Assignment {number} already runs {task_mode}",
                "a mode other than the one the Assignment runs",
                f"the mode line says {previous_mode}",
                "nothing to change; drop the command",
            )
        profile_lines = profile_text.split("\n")
        _, _, append_idx = find_telemetry_append_index(profile_lines, profile_ref)
        # The line is replaced in place: the record of the change is the
        # telemetry row, not a fourth line under the Assignment.
        new_tasks_text = _replace_lines(
            tasks_text, set_assignment_mode(lines, row_idx, task_mode)
        )
        telemetry_row = build_telemetry_row(stamp[:10], actor_id, summary, result)
        new_profile_text = _insert_lines(profile_text, append_idx, [telemetry_row])
    else:  # assignment-recount: the rows stay; the recount below is the work.
        new_tasks_text = tasks_text

    # The status line of every Assignment is derived from its rows: each write
    # of the tool makes every line of the live ledger true again, whichever
    # unit it writes in. Before, a line left stale by a hand edit or by a
    # repair outside the tool healed only at a write under its own Assignment.
    recounted_lines, recount_changes = recount_assignment_status(new_tasks_text.split("\n"))
    new_tasks_text = _replace_lines(tasks_text, recounted_lines)
    if number is not None:
        # The Assignment block as the file holds it after the write.
        block_idx = find_assignment_rows(recounted_lines, number)[0][0]
        task_row = recounted_lines[block_idx]
        assignment_lines = recounted_lines[
            block_idx + 1 : _subline_block_end(recounted_lines, block_idx, len(recounted_lines))
        ]
    if mode == "assignment-recount":
        recounted = recount_changes
    else:
        # Only a line that was stale before this command is news: the count
        # of the unit the command writes in moves as a matter of course.
        recounted = [
            {
                "assignment": change["assignment"],
                "written": stale_before[change["assignment"]],
                "status": change["status"],
            }
            for change in recount_changes
            if change["assignment"] in stale_before
        ]

    payload = {
        "ok": True,
        "mode": mode,
        "actor_id": actor_id,
        "tasks_file": str(tasks_path),
        "profile_file": str(profile_path) if telemetry_row is not None else None,
        "task_row": task_row,
        "telemetry_row": telemetry_row,
    }
    if mode == "assignment-recount":
        payload.update(
            {
                "ok": not (args.dry_run and recounted),
                "checked": len(find_assignment_rows(recounted_lines)),
                "stale": len(recounted),
                "recounted": recounted,
                "written": False,
            }
        )
    else:
        if number is not None:
            payload.update({"assignment": number, "lines": assignment_lines})
            if previous_mode is not None:
                payload["previous_mode"] = previous_mode
        else:
            payload.update({"step": step, "checkpoint": checkpoint_lines})
        if recounted:
            payload["recounted"] = recounted

    # -- 4. Dry run: print rows and target paths, zero writes, no locks. ----
    if args.dry_run:
        if args.json:
            print(json.dumps(payload, ensure_ascii=False))
        else:
            print("[DRY-RUN] no files written")
            print(f"tasks_file: {tasks_path}")
            if mode == "assignment-recount":
                # A gate for a commit service: 2 while a status line is stale.
                if recounted:
                    print(f"status: {len(recounted)} of {payload['checked']} Assignment status line(s) stale")
                else:
                    print(f"status: every status line is true ({payload['checked']} checked)")
            else:
                print(f"task_row: {task_row}")
                for line in checkpoint_lines or []:
                    print(f"checkpoint_line: {line}")
                for line in assignment_lines or []:
                    print(f"assignment_line: {line}")
                if telemetry_row is not None:
                    print(f"profile_file: {profile_path}")
                    print(f"telemetry_row: {telemetry_row}")
            prefix = "  * " if mode == "assignment-recount" else "status recounted: "
            for change in recounted:
                print(f"{prefix}{_recount_change_line(change)}")
        return 2 if recounted and mode == "assignment-recount" else 0

    # -- 5. Atomic writes under the file lock: tasks.md first, then profile.
    #       A recount that finds every line true takes neither.
    original_tasks_text = tasks_text
    lock_path = tasks_path.with_name(f"{tasks_path.name}.lock")
    writes = new_tasks_text != tasks_text or new_profile_text is not None
    lock = file_lock(lock_path, blocking=True) if writes else contextlib.nullcontext()
    with lock:
        # The new content was computed before the lock: a concurrent writer
        # must never be overwritten, so refuse when either input changed.
        if tasks_path.read_text(encoding="utf-8") != tasks_text or (
            new_profile_text is not None
            and profile_path.read_text(encoding="utf-8") != profile_text
        ):
            raise RecordStepRefusal(
                TASKS_REF,
                "tasks.md or the profile changed while the row was being prepared",
                "unchanged files between the read and the write",
                "a concurrent writer modified the ledger or the profile",
                "nothing was written; re-run the command",
            )
        if writes:
            _atomic_write_text(tasks_path, new_tasks_text)
        if new_profile_text is not None:
            try:
                _atomic_write_text(profile_path, new_profile_text)
            except Exception as profile_error:
                try:
                    _atomic_write_text(tasks_path, original_tasks_text)
                except Exception as restore_error:
                    print(
                        f"[ERROR] tasks.md restore failed after profile write "
                        f"failure: {restore_error}",
                        file=sys.stderr,
                    )
                envelope = _error_envelope(
                    "RECORD_STEP_WRITE_FAILED",
                    profile_ref,
                    "telemetry profile write failed after the tasks.md update",
                    "atomic write of the telemetry row into the profile",
                    f"profile write error: {profile_error}",
                    "tasks.md was restored to its original bytes; fix the profile "
                    "location/permissions and re-run",
                )
                print(envelope, file=sys.stderr)
                return 1

    # -- 6. Report. ---------------------------------------------------------
    if mode == "assignment-recount":
        payload["written"] = writes
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
    elif mode == "assignment-recount":
        line = f"[OK] status recount in {tasks_path}: {payload['checked']} Assignment(s) checked, "
        line += f"{len(recounted)} line(s) recounted" if recounted else "every status line is true (nothing written)"
        print(line)
        for change in recounted:
            print(f"  * {_recount_change_line(change)}")
    else:
        label = f"Assignment {number}" if number is not None else f"Step {step}"
        line = f"[OK] {label} recorded ({mode}) in {tasks_path}"
        if telemetry_row is not None:
            line += f"; telemetry row in {profile_path}"
        print(line)
        for change in recounted:
            print(f"status recounted: {_recount_change_line(change)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Record one validated task step row in tasks.md and (on completion) "
            "its telemetry row in the acting role's profile."
        )
    )
    parser.add_argument(
        "--actor-id",
        required=True,
        help="Qualified actor identifier (project::harness::installation::role)",
    )
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        "--open",
        action="store_true",
        help="Open a step: writes the - [>] row plus its checkpoint block",
    )
    mode_group.add_argument(
        "--done",
        action="store_true",
        help="Complete a new step: writes the - [x] row plus one telemetry row",
    )
    mode_group.add_argument(
        "--close",
        type=int,
        metavar="N",
        help="Close in-flight Step N: flips the own - [>] row to - [x] plus one telemetry row",
    )
    mode_group.add_argument(
        "--assignment-open",
        action="store_true",
        help=(
            "Open an Assignment (dispatcher only): the marked row plus its "
            "plan, mode and status lines"
        ),
    )
    mode_group.add_argument(
        "--assignment-close",
        type=int,
        metavar="N",
        help=(
            "Close in-flight Assignment N (all its tasks closed): flips the own "
            "- [>] row to - [x] plus one telemetry row"
        ),
    )
    mode_group.add_argument(
        "--assignment-mode",
        type=int,
        metavar="N",
        help=(
            "Change the mode of open Assignment N (dispatcher only): rewrites "
            "its mode line plus one telemetry row"
        ),
    )
    mode_group.add_argument(
        "--assignment-recount",
        action="store_true",
        help=(
            "Recount the status line of every Assignment of tasks.md from its "
            "rows: rewrites a stale line, writes nothing when every line is "
            "true (--dry-run exits 2 while one is stale)"
        ),
    )
    parser.add_argument(
        "--title",
        default=None,
        help=(
            "Step title, required for --open/--done (a leading 'Step <M>:' must "
            "match the resolved step); optional and unused for --close"
        ),
    )
    parser.add_argument(
        "--assignment",
        type=int,
        metavar="N",
        default=None,
        help=(
            "The open Assignment a new step row (--open/--done) belongs to "
            "(default: the newest open one)"
        ),
    )
    parser.add_argument(
        "--plan",
        default=None,
        help=(
            "Assignment line: the plan file as it lies in the repository, or a URL "
            "(default: n/a)"
        ),
    )
    parser.add_argument(
        "--mode",
        default=None,
        help=(
            "Assignment line: route or chain (default: the effective mode of "
            "the installation; required with --assignment-mode)"
        ),
    )
    parser.add_argument("--goal", default=None, help="Checkpoint: goal (--open)")
    parser.add_argument("--decided", default=None, help="Checkpoint: decided so far")
    parser.add_argument("--done-list", default=None, help="Checkpoint: verified completed work")
    parser.add_argument("--open-list", default=None, help="Checkpoint: open questions (--close replace)")
    parser.add_argument(
        "--next", default=None, help="Checkpoint: single next step + executor (required for --open)"
    )
    parser.add_argument(
        "--summary",
        default=None,
        help=(
            "Telemetry summary cell (required for --done/--close and for closing "
            "or re-moding an Assignment)"
        ),
    )
    parser.add_argument(
        "--result", default=None, help="Telemetry result cell (default: DONE)"
    )
    parser.add_argument(
        "--step",
        type=int,
        default=None,
        help="Explicit step number (default: 1 + the highest step row in tasks.md and the archive)",
    )
    parser.add_argument(
        "--at",
        default=None,
        help="Timestamp override 'YYYY-MM-DD HH:MM' (default: current local time)",
    )
    parser.add_argument(
        "--repo-root",
        default=None,
        help="Repository root (default: auto-detect upward for .agents/meta-project.json)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the rows and target paths without writing anything",
    )
    parser.add_argument(
        "--json", action="store_true", help="Print one JSON result object"
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1

    try:
        return _run_command(args)
    except RecordStepRefusal as exc:
        envelope = _error_envelope(
            REFUSED_CODE,
            exc.file_ref,
            exc.reason,
            exc.expected,
            exc.actual,
            exc.next_step,
        )
        print(envelope, file=sys.stderr)
        for detail in exc.details:
            print(detail, file=sys.stderr)
        return 2
    except PrivacyRefusal as exc:
        # The safe message carries the context label and the category names,
        # never a matched value; nothing was written (refusal family, rc 2).
        print(str(exc), file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[ERROR] Unexpected record_step failure: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
