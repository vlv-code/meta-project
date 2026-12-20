#!/usr/bin/env python3
"""
Context Rot Shield & Memory Compactor.
Zero-dependency utility (pure Python 3.10+ standard library).
Rotates oversized observation tables and archived tasks into .agents/project_knowledge/archive/.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
import re
import sys
import tempfile
from typing import Dict, List, Optional, Tuple

try:  # shared helpers (ADR #22): package-style import (tests: from
    # scripts.compact_memory import ...)
    from scripts._common import _error_envelope, file_lock
except ImportError:  # direct script execution: python scripts/compact_memory.py
    from _common import _error_envelope, file_lock


ARCHIVE_NOTICE_LINE = (
    "> Historical observations compacted into `.agents/project_knowledge/archive/`."
)
TASKS_ARCHIVE_NOTICE_LINE = (
    "> Earlier completed tasks archived in `.agents/project_knowledge/archive/tasks_archive.md`."
)
TASKS_ARCHIVE_NOTICE = (
    "> [!NOTE]\n" + TASKS_ARCHIVE_NOTICE_LINE + "\n"
)
_DATE_ROW_RE = re.compile(r"^\|\s*\d{4}-\d{2}-\d{2}\s*\|")
# The row and fence patterns of triage_incident, the ledger's other reader:
# a task row starts at column 0 with a status box.
_TOP_TASK_ROW_RE = re.compile(r"^-\s+\[([? xX>])\]")
_FENCE_RE = re.compile(r"^\s*(?:```|~~~)")
# An in-flight row (`- [>]`) or a probe row (`- [?]`) at any depth.
_ACTIVE_ROW_RE = re.compile(r"^-\s*\[[>?]\]", re.IGNORECASE)
# Ledger stage 2: an Assignment row carries its marker right after the author
# stamp — the row `record_step --assignment-open` writes. The stamp is the
# `_STEP_STAMP_RE` of triage_incident, mirrored like the row pattern above.
_STEP_STAMP_ROW_RE = re.compile(r"^\[[^@\]]+ @ \d{4}-\d{2}-\d{2} \d{2}:\d{2}\]")
_ASSIGNMENT_MARKER_RE = re.compile(r"^\s*\*\*Assignment (\d+):\*\*")
# The unanchored twins of the plan enumeration (W3 phase 2): the marker and
# the step number sit mid-line, after the status box and the author stamp.
_ASSIGNMENT_NUMBER_RE = re.compile(r"\*\*Assignment (\d+):\*\*")
_STEP_NUMBER_RE = re.compile(r"\bStep (\d+)")


def _task_block_spans(lines: List[str]) -> List[Tuple[int, int, str]]:
    """Spans of the top-level task blocks outside code fences, as
    ``(start, end_exclusive, status_char)``.

    A task is a row that starts at column 0 with ``- [<status>]`` TOGETHER
    with every indented line under it: a blank line continues the block only
    when the next non-blank line is indented, and trailing blank lines are
    not part of it. This is the block rule of
    ``triage_incident._parse_task_blocks`` (the reader behind the SessionStart
    hook), so every tool that reads the ledger agrees on what a task is —
    pinned by ``tests/test_compact_memory.py::TestCompactTasksByBlock``.

    An indented line is never a task of its own: a closed sub-item travels
    with its row, whether that row is closed or an open checkpoint. A row
    quoted inside a code fence (the template's PROBE/FIX example) is no task
    either.
    """
    spans: List[Tuple[int, int, str]] = []
    in_fence = False
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            idx += 1
            continue
        if in_fence:
            idx += 1
            continue
        top = _TOP_TASK_ROW_RE.match(line)
        if not top:
            idx += 1
            continue
        end = idx + 1
        while end < len(lines):
            nxt = lines[end]
            if _FENCE_RE.match(nxt):
                break
            if nxt.strip() == "":
                # Peek ahead: keep scanning if the next non-blank line is an
                # indented sub-item.
                look = end + 1
                while look < len(lines) and lines[look].strip() == "":
                    look += 1
                if look < len(lines) and len(lines[look]) > len(lines[look].lstrip()):
                    end = look
                    continue
                break
            if len(nxt) == len(nxt.lstrip()):
                break
            end += 1
        # A blank line never lands inside the span: the scan stops on it
        # unless an indented line follows, and jumps over it when one does.
        spans.append((idx, end, top.group(1)))
        idx = end
    return spans


def _is_assignment_row(line: str) -> bool:
    """True for a top-level row whose text right after the author stamp is
    `**Assignment N:**`. A task whose title merely mentions an Assignment is
    no Assignment."""
    top = _TOP_TASK_ROW_RE.match(line)
    if not top:
        return False
    rest = line[top.end():].lstrip()
    stamp = _STEP_STAMP_ROW_RE.match(rest)
    return bool(stamp and _ASSIGNMENT_MARKER_RE.match(rest[stamp.end():]))


def _rotation_units(
    lines: List[str], spans: List[Tuple[int, int, str]]
) -> List[Tuple[int, int, bool]]:
    """Units of rotation as ``(start, end_exclusive, is_assignment)``: an
    Assignment together with every block after it up to the next Assignment,
    or, before the first Assignment, a single block."""
    units: List[Tuple[int, int, bool]] = []
    for start, end, _status in spans:
        if _is_assignment_row(lines[start]):
            units.append((start, end, True))
        elif units and units[-1][2]:
            previous_start, _, _ = units[-1]
            units[-1] = (previous_start, end, True)
        else:
            units.append((start, end, False))
    return units


def _unit_is_closed(lines: List[str], unit: Tuple[int, int, bool]) -> bool:
    """A unit leaves only when its leading row is closed and no in-flight or
    probe row sits anywhere under it."""
    start, end, _ = unit
    top = _TOP_TASK_ROW_RE.match(lines[start])
    return bool(top and top.group(1) in ("x", "X")) and not any(
        _ACTIVE_ROW_RE.match(line.strip()) for line in lines[start + 1 : end]
    )


def _rotation_selection(
    content: str,
    max_completed: int,
    keep_completed: int,
    keep_assignments: int,
) -> dict:
    """The shared rotation engine (W3 phase 2): the archive-NOTE dedup
    bookkeeping, the block spans, the rotation units and the selection of the
    closed units — with every cleaned line mapped back to its ORIGINAL file
    line (``orig_index``), so the plan can name the ledger lines the operator
    sees. ``compact_tasks`` and ``plan_task_rotation`` read this one
    selection: one engine, one behaviour."""
    lines = content.splitlines()

    # 1. Filter out existing archive NOTE blocks and record position/count.
    notice_count = 0
    first_notice_idx: Optional[int] = None
    cleaned_lines: List[str] = []
    orig_index: List[int] = []
    idx = 0

    while idx < len(lines):
        line = lines[idx]
        if (
            re.match(r"^>\s*\[!NOTE\]", line.strip(), re.IGNORECASE)
            and idx + 1 < len(lines)
            and re.match(
                r"^>\s*Earlier completed tasks archived",
                lines[idx + 1].strip(),
                re.IGNORECASE,
            )
        ):
            notice_count += 1
            if first_notice_idx is None:
                first_notice_idx = len(cleaned_lines)
            idx += 2
            while idx < len(lines) and not lines[idx].strip():
                idx += 1
            continue
        cleaned_lines.append(line)
        orig_index.append(idx)
        idx += 1

    # 2. Units of rotation; the closed ones leave. In-flight and probe rows
    # are active work, and so is a closed row that still holds one.
    spans = _task_block_spans(cleaned_lines)
    units = _rotation_units(cleaned_lines, spans)
    closed_units = [unit for unit in units if _unit_is_closed(cleaned_lines, unit)]
    has_assignments = any(unit[2] for unit in units)
    if has_assignments:
        closed_assignments = [unit for unit in closed_units if unit[2]]
        rotating: List[Tuple[int, int]] = [unit[:2] for unit in closed_units if not unit[2]]
        rotating += [
            unit[:2] for unit in (
                closed_assignments[:-keep_assignments] if keep_assignments > 0 else closed_assignments
            )
        ]
        needs_rotation = bool(rotating)
    else:
        closed_assignments = []
        rotating = (
            [unit[:2] for unit in closed_units[:-keep_completed]]
            if keep_completed > 0
            else [unit[:2] for unit in closed_units]
        )
        # A count above the maximum with nothing to move — keep holds every
        # closed block — is no rotation (W6 fix round, the verifier's F10):
        # it used to report a rotation of zero blocks and to append a blank
        # line to the archive on every run.
        needs_rotation = len(closed_units) > max_completed and bool(rotating)

    # The note stands where the first one stood, or right before the first
    # task row.
    target_notice_idx: Optional[int]
    if first_notice_idx is not None:
        target_notice_idx = first_notice_idx
    else:
        target_notice_idx = spans[0][0] if spans else 0

    # 3. The open Assignments — open by their row or holding any open task —
    # named for the plan's preservation statement.
    open_assignment_ids: List[str] = []
    for unit in units:
        if unit[2] and not _unit_is_closed(cleaned_lines, unit):
            marker = _ASSIGNMENT_NUMBER_RE.search(cleaned_lines[unit[0]])
            if marker:
                open_assignment_ids.append(marker.group(1))

    return {
        "cleaned_lines": cleaned_lines,
        "orig_index": orig_index,
        "spans": spans,
        "units": units,
        "closed_assignments": closed_assignments,
        "rotating": rotating,
        "needs_rotation": needs_rotation,
        "has_assignments": has_assignments,
        "notice_count": notice_count,
        "target_notice_idx": target_notice_idx,
        "open_assignment_ids": open_assignment_ids,
    }


def compact_observations(
    content: str, max_rows: int = 20, keep_rows: int = 10
) -> Tuple[bool, str, str]:
    """
    Compacts observations.md if data rows exceed max_rows.
    Retains header + newest keep_rows in the primary file.

    Audit §9 corrections applied:
    - Orphaned data rows recorded past the table (after the archive NOTE or
      trailing text) are re-homed INTO the table so they remain visible to
      future compactions and are preserved in primary/archive.
    - The archive NOTE block is never duplicated: repeated compactions
      collapse to a single notice.
    Returns (changed, new_primary_content, archive_chunk). `changed` is True
    when the content needs persisting (compaction and/or re-homing).
    """
    lines = content.splitlines()
    header_idx = -1
    sep_idx = -1

    for idx, line in enumerate(lines):
        line_str = line.strip()
        if line_str.startswith("|") and ("Date" in line_str or "Дата" in line_str):
            header_idx = idx
            if idx + 1 < len(lines) and re.match(r"^\|\s*:?---+", lines[idx + 1].strip()):
                sep_idx = idx + 1
            break

    if header_idx == -1 or sep_idx == -1:
        return False, content, ""

    data_rows: List[str] = []
    end_table_idx = len(lines)

    for idx in range(sep_idx + 1, len(lines)):
        line = lines[idx]
        if line.strip().startswith("|"):
            data_rows.append(line)
        elif line.strip() == "":
            if idx + 1 < len(lines) and lines[idx + 1].strip().startswith("|"):
                continue
            else:
                end_table_idx = idx
                break
        else:
            end_table_idx = idx
            break

    pre_table = lines[:sep_idx + 1]
    post_table = lines[end_table_idx:]

    # Re-home orphaned data rows found beyond the table region (audit §9).
    orphan_rows = [ln for ln in post_table if _DATE_ROW_RE.match(ln.strip())]
    post_table = [ln for ln in post_table if not _DATE_ROW_RE.match(ln.strip())]
    data_rows.extend(orphan_rows)

    # Collapse duplicated archive NOTE blocks to at most zero here; a single
    # fresh notice is re-added below when compaction has (or had) occurred.
    had_notice = False
    cleaned_post: List[str] = []
    idx = 0
    while idx < len(post_table):
        if (
            post_table[idx].strip() == "> [!NOTE]"
            and idx + 1 < len(post_table)
            and ARCHIVE_NOTICE_LINE in post_table[idx + 1]
        ):
            had_notice = True
            idx += 2
            continue
        cleaned_post.append(post_table[idx])
        idx += 1
    post_table = cleaned_post

    content_changed = bool(orphan_rows)

    if len(data_rows) <= max_rows:
        if not content_changed:
            return False, content, ""
        new_primary_lines = pre_table + data_rows + [""] + post_table
        if had_notice:
            new_primary_lines += ["", "> [!NOTE]\n" + ARCHIVE_NOTICE_LINE + "\n"]
        new_primary = "\n".join(new_primary_lines).rstrip() + "\n"
        return True, new_primary, ""

    def is_pinned(r: str) -> bool:
        return "[pin]" in r.lower()

    unpinned_indices = [i for i, r in enumerate(data_rows) if not is_pinned(r)]
    if len(unpinned_indices) <= keep_rows:
        if not content_changed:
            return False, content, ""
        new_primary_lines = pre_table + data_rows + [""] + post_table
        if had_notice:
            new_primary_lines += ["", "> [!NOTE]\n" + ARCHIVE_NOTICE_LINE + "\n"]
        new_primary = "\n".join(new_primary_lines).rstrip() + "\n"
        return True, new_primary, ""

    older_slice = unpinned_indices[:-keep_rows] if keep_rows > 0 else unpinned_indices
    older_indices = set(older_slice)
    retained_rows = [r for i, r in enumerate(data_rows) if i not in older_indices]
    older_rows = [data_rows[i] for i in older_slice]

    archive_notice = "> [!NOTE]\n" + ARCHIVE_NOTICE_LINE + "\n"
    new_primary_lines = pre_table + retained_rows + [""] + [archive_notice] + post_table
    new_primary = "\n".join(new_primary_lines).rstrip() + "\n"

    table_header = [lines[header_idx], lines[sep_idx]]
    archive_chunk = "\n".join(table_header + older_rows) + "\n"

    return True, new_primary, archive_chunk


def compact_tasks(
    content: str,
    max_completed: int = 10,
    keep_completed: int = 5,
    keep_assignments: int = 3,
) -> Tuple[bool, str, str]:
    """
    Compacts completed tasks in tasks.md.

    A task is a block — the row together with its indented sub-lines (see
    `_task_block_spans`) — and the block is the unit of both the count and
    the rotation: a closed row leaves together with its checkpoint, nothing
    is split, and an indented `- [x]` sub-item is never counted or moved on
    its own.

    Ledger stage 2 (2026-12-10), Assignments: in a ledger that holds at
    least one Assignment the unit of rotation is the Assignment — its row,
    its lines and every task under it — and the ledger keeps the newest
    `keep_assignments` closed Assignments plus everything open; the closed
    rows from before the first Assignment are older than every Assignment
    and leave. A ledger without any Assignment keeps the count rule: nothing
    rotates until more than `max_completed` blocks are closed, and then the
    newest `keep_completed` closed ones stay.

    Wave E checkpoint invariant & Wave Z2 probe invariant: `- [>]` checkpoint
    rows and `- [?]` probe rows, along with their indented blocks, are ACTIVE
    WORK — never re-homed/archived/compacted — and so is a closed row that
    still holds an in-flight or probe row under it (the `- [x]` sub-items of
    an active block stay with their block). The same holds for an Assignment:
    open by its row, or holding any open task, it stays with everything
    under it.

    Archive NOTE blocks (> [!NOTE] Earlier completed tasks archived...) are
    idempotently deduplicated so repeated compactions collapse to a single
    notice block.

    Returns (compacted, new_primary_content, archive_chunk).

    W3 phase 2 (2026-12-19): the selection engine lives in
    `_rotation_selection`, shared with `plan_task_rotation` — one engine, one
    behaviour, and the returned bytes are unchanged; the plan API and the
    fingerprint gate sit beside it.
    """
    sel = _rotation_selection(
        content, max_completed, keep_completed, keep_assignments
    )
    cleaned_lines = sel["cleaned_lines"]
    notice_count = sel["notice_count"]
    target_notice_idx = sel["target_notice_idx"]
    needs_rotation = sel["needs_rotation"]
    rotating = sel["rotating"]

    if not needs_rotation:
        if notice_count > 1:
            new_lines: List[str] = []
            inserted = False
            for i, line in enumerate(cleaned_lines):
                if not inserted and i == target_notice_idx:
                    new_lines.append(TASKS_ARCHIVE_NOTICE)
                    inserted = True
                new_lines.append(line)
            if not inserted:
                new_lines.append(TASKS_ARCHIVE_NOTICE)
            new_primary = "\n".join(new_lines).rstrip() + "\n"
            return True, new_primary, ""
        return False, content, ""

    # A unit that sat between two blank lines takes one of them along.
    dropped: set = set()
    for start, end in rotating:
        dropped.update(range(start, end))
        blank_before = start == 0 or cleaned_lines[start - 1].strip() == ""
        blank_after = end < len(cleaned_lines) and cleaned_lines[end].strip() == ""
        if blank_before and blank_after:
            dropped.add(end)

    archive_lines: List[str] = []
    new_lines: List[str] = []
    inserted_notice = False

    for position, (start, end) in enumerate(rotating):
        if position:
            archive_lines.append("")
        archive_lines.extend(cleaned_lines[start:end])

    for i, line in enumerate(cleaned_lines):
        if not inserted_notice and i == target_notice_idx:
            new_lines.append(TASKS_ARCHIVE_NOTICE)
            inserted_notice = True
        if i not in dropped:
            new_lines.append(line)

    if not inserted_notice:
        new_lines.append(TASKS_ARCHIVE_NOTICE)

    new_primary = "\n".join(new_lines).rstrip() + "\n"
    archive_chunk = "\n".join(archive_lines) + "\n"

    return True, new_primary, archive_chunk


def plan_task_rotation(
    content: str,
    max_completed: int = 10,
    keep_completed: int = 5,
    keep_assignments: int = 3,
) -> dict:
    """The rotation plan (W3 phase 2): what ``compact_tasks`` would do, plus
    everything the operator confirms BEFORE the destructive step — the
    rotating blocks with their ORIGINAL ledger line numbers, the step and
    Assignment ranges, the retention accounting, the open Assignments that
    stay in full, and the per-half fingerprint: the first 16 hex of the
    sha256 over the exact bytes apply writes to the primary concatenated
    with the exact chunk it appends to the archive — a component, kept for
    callers of this pure function. What ``--expect`` judges is the
    whole-operation fingerprint of ``plan_full_rotation`` (W6), which
    dry-run and apply compute over identical normalized text (requirement
    b), so the confirmed plan is byte-provable at execution. Pure: no file
    is read or written here, and the triage scan stays out of it — the
    announcement computes it lazily at the CLI layer (requirement a)."""
    compacted, new_primary, archive_chunk = compact_tasks(
        content,
        max_completed=max_completed,
        keep_completed=keep_completed,
        keep_assignments=keep_assignments,
    )
    sel = _rotation_selection(
        content, max_completed, keep_completed, keep_assignments
    )
    cleaned_lines = sel["cleaned_lines"]
    orig_index = sel["orig_index"]

    blocks: List[dict] = []
    if compacted and sel["needs_rotation"]:
        for start, end in sel["rotating"]:
            first = cleaned_lines[start]
            step_match = _STEP_NUMBER_RE.search(first)
            assignment_match = _ASSIGNMENT_NUMBER_RE.search(first)
            blocks.append({
                "line": orig_index[start] + 1,
                "text": "\n".join(cleaned_lines[start:end]) + "\n",
                "step": int(step_match.group(1)) if step_match else None,
                "assignment": (
                    int(assignment_match.group(1)) if assignment_match else None
                ),
            })

    steps = [b["step"] for b in blocks if b["step"] is not None]
    assignments = [b["assignment"] for b in blocks if b["assignment"] is not None]
    fingerprint: Optional[str] = None
    if compacted:
        fingerprint = hashlib.sha256(
            new_primary.encode("utf-8") + archive_chunk.encode("utf-8")
        ).hexdigest()[:16]

    return {
        "compacted": compacted,
        "new_primary": new_primary,
        "archive_chunk": archive_chunk,
        "fingerprint": fingerprint,
        "blocks": blocks,
        "has_assignments": sel["has_assignments"],
        "kept_assignments": min(
            len(sel["closed_assignments"]), max(keep_assignments, 0)
        ),
        "open_assignment_ids": sel["open_assignment_ids"],
        "total_units": len(sel["units"]),
        "rotating_units": len(sel["rotating"]),
        "step_range": (min(steps), max(steps)) if steps else None,
        "assignment_range": (min(assignments), max(assignments)) if assignments else None,
    }


def _chunk_already_archived(existing: str, chunk: str) -> bool:
    """The interruption-convergence check (W3 phase 2): the archive already
    holds the chunk when a killed run got as far as the archive append but
    not the primary write — the re-run must skip the append instead of
    duplicating the rows. Normalized comparison: both texts on LF, the chunk
    verbatim (it ends with a newline, and the archive carries it verbatim)."""
    if not chunk.strip():
        return False
    return chunk.replace("\r\n", "\n") in existing.replace("\r\n", "\n")


def _load_triage_classifier():
    """The lazy, guarded triage import (W3 phase 2 requirement a): the
    SessionStart advisory imports this module in memory, so a triage failure
    must never hard-fail the import chain here. Returns the classifier, or
    None when triage cannot be loaded — the announcement then reports the
    scan as unavailable instead of guessing."""
    try:
        try:  # package-style (tests, hooks): from scripts import compact_memory
            from scripts.triage_incident import classify_task_blocks
        except ImportError:  # direct script execution: python scripts/compact_memory.py
            from triage_incident import classify_task_blocks
        return classify_task_blocks
    except Exception:
        return None


def _triage_signal_lines(blocks: List[dict]) -> Optional[List[str]]:
    """The announcement lines for the open unverified items inside the
    rotating blocks — the triage signals rotation moves to the archive, where
    no reader ever scans them again (the Step 432 case). ``None`` means the
    scan is unavailable (the guarded import or the classifier failed); an
    empty list means there are no signals. Both are safe: the announcement
    never hard-fails the compaction."""
    try:
        classifier = _load_triage_classifier()
    except Exception:
        classifier = None
    if classifier is None:
        return None
    try:
        lines: List[str] = []
        for block in blocks:
            open_items, _settled = classifier(block["text"])
            for item in open_items:
                line_no = block["line"] + item["line"] - 1
                trigger = ", ".join(item["markers"]) or "diagnostic form"
                lines.append(
                    f'line {line_no}: "{item["header"][:70]}" '
                    f"(trigger: {trigger}; evidence on record: "
                    f"{item['evidence_count']}) "
                    f"-> moves to archive, CEASES TO BE ALERTED"
                )
        return lines
    except Exception:
        return None


def _print_task_rotation_plan(
    plan: dict,
    archive_tasks_file: Path,
    keep_assignments: int,
    keep_completed: int,
    dry_run: bool,
) -> None:
    """The exact pre-close enumeration (W3 phase 2, section 7): what goes to
    the archive, the triage signals that would disappear, the retention
    accounting and the active-Assignment preservation statement. Apply
    prints the same enumeration before writing — the announcement is not
    dry-run-only. The fingerprint of the WHOLE operation is printed by
    ``_announce`` (W6), after this enumeration."""
    tag = "[dry-run] " if dry_run else ""
    if plan["has_assignments"]:
        head = (
            f"Tasks: {tag}rotation plan (keep the {keep_assignments} most "
            "recent closed Assignments; active Assignments preserved in full)"
        )
        retained = (
            f"  retained after rotation: {plan['kept_assignments']} closed "
            "Assignments + every open/active row + the file header"
        )
    else:
        head = (
            f"Tasks: {tag}count-rule rotation plan (keep the {keep_completed} "
            "most recent closed blocks; the ledger holds no Assignment)"
        )
        retained = (
            f"  retained after rotation: the newest {keep_completed} closed "
            "blocks + every open/active row + the file header"
        )
    lines = [head, f"  archive target: {archive_tasks_file}"]

    scope = f"blocks to rotate: {len(plan['blocks'])}"
    if plan["step_range"] or plan["rotating_units"]:
        scope += f" in {plan['rotating_units']} unit(s)"
    if plan["step_range"]:
        lo, hi = plan["step_range"]
        scope += f" (steps {lo}-{hi}"
        if plan["assignment_range"]:
            alo, ahi = plan["assignment_range"]
            scope += f"; Assignments {alo}-{ahi}"
        scope += ")"
    lines.append("  " + scope)
    lines.append(retained)

    open_ids = plan["open_assignment_ids"]
    if open_ids:
        lines.append(
            f"  active-Assignment check: {len(open_ids)} open Assignment(s) "
            f"({', '.join(open_ids)}) — preserved in full, never rotated"
        )
    else:
        lines.append(
            "  active-Assignment check: none open — nothing active to preserve"
        )

    signals = _triage_signal_lines(plan["blocks"]) if plan["blocks"] else []
    if signals is None:
        lines.append(
            "  triage signals leaving the live ledger: scan unavailable "
            "(guarded triage import)"
        )
    else:
        lines.append(
            f"  triage signals leaving the live ledger: {len(signals)}"
        )
        lines.extend(f"    - {signal}" for signal in signals)

    for line in lines:
        sys.stdout.write(line + "\n")


_UNREADABLE = object()
"""What ``_read_input`` returns after its STALE_INPUT envelope."""


def _read_input(path: Path, label: str) -> Optional[str]:
    """The text of one input file: ``None`` when the file is absent, the
    ``_UNREADABLE`` sentinel when it is not readable UTF-8. Reading never
    writes, so a dry-run stays read-only; and because both inputs are read
    before the first write, an unreadable tasks file refuses before the
    observations half could touch anything (W6)."""
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        sys.stderr.write(_error_envelope(
            "STALE_INPUT",
            str(path),
            f"{label} input is not readable UTF-8 text",
            f"a readable UTF-8 {label}.md intake file",
            f"read/decode error: {exc}",
            f"repair or restore the corrupt {label} file, then "
            "re-run compaction",
        ) + "\n")
        return _UNREADABLE


def _current_month() -> str:
    """The month stamp of the observations archive (``YYYYMM``)."""
    return datetime.now().strftime("%Y%m")


def plan_full_rotation(
    observations: Optional[str],
    tasks: Optional[str],
    max_observations: int = 20,
    keep_observations: int = 10,
    max_completed: int = 10,
    keep_completed: int = 5,
    keep_assignments: int = 3,
    locations: Optional[dict] = None,
) -> dict:
    """The plan of the WHOLE operation (W6): both halves computed before the
    first write, and one fingerprint over everything the operator confirms —
    the new text of both primary files, both archive additions, the archive
    file names (the observations archive carries the month), the retention
    parameters, and — with ``locations`` — the three places the plan writes
    to: both input files and the archive directory, resolved. A plan
    confirmed for one location never executes into another. ``--expect``
    judges this value: a wrong, stale or half-vanished plan refuses before
    any write.

    The earlier CONTENT of an archive stays outside the coverage on
    purpose. The dry-run never shows it, so the operator confirms what
    rotates and where, never the archive's prior bytes; and the
    interrupted-run convergence needs the plan of a half-written run to
    stay the confirmed plan.

    Pure: no file is read or written here. An input that needs no rotation
    (or is absent) yields ``None`` for its half; ``fingerprint`` is ``None``
    when nothing rotates at all."""
    observations_plan: Optional[dict] = None
    if observations is not None:
        compacted, new_primary, archive_chunk = compact_observations(
            observations,
            max_rows=max_observations,
            keep_rows=keep_observations,
        )
        if compacted:
            month = _current_month()
            observations_plan = {
                "month": month,
                "archive_file": f"observations_{month}.md",
                "new_primary": new_primary,
                "archive_chunk": archive_chunk,
                "archive_rows": len(_chunk_rows(archive_chunk)),
            }

    tasks_plan: Optional[dict] = None
    if tasks is not None:
        candidate = plan_task_rotation(
            tasks,
            max_completed=max_completed,
            keep_completed=keep_completed,
            keep_assignments=keep_assignments,
        )
        if candidate["compacted"]:
            tasks_plan = {**candidate, "archive_file": "tasks_archive.md"}

    fingerprint: Optional[str] = None
    if observations_plan is not None or tasks_plan is not None:
        payload = {
            "version": 2,
            "retention": [
                max_observations, keep_observations,
                max_completed, keep_completed, keep_assignments,
            ],
            "locations": locations,
            "observations": observations_plan,
            "tasks": None if tasks_plan is None else {
                "archive_file": "tasks_archive.md",
                "new_primary": tasks_plan["new_primary"],
                "archive_chunk": tasks_plan["archive_chunk"],
            },
        }
        fingerprint = hashlib.sha256(
            json.dumps(
                payload,
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()[:16]

    return {
        "observations": observations_plan,
        "tasks": tasks_plan,
        "fingerprint": fingerprint,
        "observations_present": observations is not None,
        "tasks_present": tasks is not None,
    }


def _chunk_rows(archive_chunk: str) -> List[str]:
    """The data rows an observations archive chunk carries — everything
    after its header and separator lines."""
    chunk_lines = [line for line in archive_chunk.splitlines() if line.strip()]
    return chunk_lines[2:] if len(chunk_lines) >= 2 else []


def _observation_archive_text(
    existing: Optional[str], archive_chunk: str, month: str
) -> Tuple[Optional[str], List[str]]:
    """The exact text of the observations archive after the append, and the
    data rows the chunk carries: the rows alone join an existing archive
    (the deterministic header slice of the 2026-11-12 fix), the header plus
    the chunk founds a new one. ``None`` leaves the archive as it is — a
    chunk without rows (the orphan re-homing case) archives nothing and
    founds nothing (before the fix round it founded a header-only
    archive)."""
    rows = _chunk_rows(archive_chunk)
    if not rows:
        return None, rows
    if existing is not None:
        return existing.rstrip() + "\n" + "\n".join(rows) + "\n", rows
    header = f"# Archived Observations ({month})\n\n---\n\n"
    return header + archive_chunk, rows


def _rows_already_archived(existing: str, rows: List[str]) -> bool:
    """The observations twin of ``_chunk_already_archived``: true when every
    row of the chunk already stands in the archive as a whole line (both
    sides CRLF-normalized)."""
    archived = set(existing.replace("\r\n", "\n").split("\n"))
    return bool(rows) and all(
        row.replace("\r\n", "\n") in archived for row in rows
    )


def _announce(
    plan: dict,
    obs_path: Path,
    tasks_path: Path,
    archive_dir: Path,
    keep_assignments: int,
    keep_completed: int,
    dry_run: bool,
) -> None:
    """What the operator reads before confirming: the observation line, the
    task plan enumeration, and — the W6 addition — what the confirmation
    covers and the one fingerprint of the whole operation. Apply prints the
    same announcement before the first write; the ``compacted`` lines follow
    the writes."""
    observations = plan["observations"]
    tasks = plan["tasks"]
    archive_obs = (
        archive_dir / observations["archive_file"]
        if observations is not None else None
    )
    archive_tasks = (
        archive_dir / tasks["archive_file"] if tasks is not None else None
    )

    if observations is not None:
        if dry_run:
            if observations["archive_rows"]:
                sys.stdout.write(
                    f"Observations: [dry-run] would compact older rows into {archive_obs}\n"
                )
            else:
                sys.stdout.write(
                    "Observations: [dry-run] would re-home orphan rows into "
                    "the table; no archive addition\n"
                )
    elif not plan["observations_present"]:
        sys.stdout.write(f"Observations: file '{obs_path}' not found, skipping.\n")
    else:
        sys.stdout.write("Observations: table within limits, no compaction needed.\n")

    if tasks is not None:
        _print_task_rotation_plan(
            tasks, archive_tasks,
            keep_assignments, keep_completed,
            dry_run=dry_run,
        )
    elif not plan["tasks_present"]:
        sys.stdout.write(f"Tasks: file '{tasks_path}' not found, skipping.\n")
    else:
        sys.stdout.write("Tasks: completed tasks within limits, no compaction needed.\n")

    if plan["fingerprint"]:
        covered: List[str] = []
        if observations is not None:
            if observations["archive_rows"]:
                covered += [str(obs_path), f"{archive_obs} (appended rows)"]
            else:
                covered += [f"{obs_path} (orphan rows re-homed; no archive addition)"]
        if tasks is not None:
            if tasks["archive_chunk"].strip():
                covered += [str(tasks_path), f"{archive_tasks} (appended chunk)"]
            else:
                covered += [
                    f"{tasks_path} (duplicate archive notices collapsed; "
                    "no archive addition)"
                ]
        sys.stdout.write(
            "  confirmation covers: " + "; ".join(covered)
            + " (the new text of each primary file, the archive additions, "
            "the archive names and locations, the retention parameters)\n"
        )
        sys.stdout.write(
            f"  plan fingerprint: sha256:{plan['fingerprint']} "
            "(apply --expect refuses on mismatch, STALE_INPUT rc 1)\n"
        )


class _Refused(Exception):
    """The preflight of ``_apply`` refuses a target the plan would write:
    an archive that is not readable UTF-8, a file or directory that is not
    writable. The STALE_INPUT envelope is already printed; nothing was
    written."""


def _read_archive(path: Path) -> Optional[str]:
    """The text of an archive the plan appends to (``None`` when there is
    none yet), read and decoded BEFORE anything is written."""
    try:
        return path.read_text(encoding="utf-8") if path.is_file() else None
    except (OSError, UnicodeDecodeError) as exc:
        sys.stderr.write(_error_envelope(
            "STALE_INPUT",
            str(path),
            "the archive is not readable UTF-8 text",
            "a readable UTF-8 archive, or no archive yet",
            f"read/decode error: {exc}",
            "repair or restore the archive, then re-run --dry-run and "
            "confirm the plan again",
        ) + "\n")
        raise _Refused(str(path)) from exc


def _stage_write(target: Path, text: str) -> Path:
    """The first half of a crash-safe write: the text goes to a temp file
    beside its target (same volume, UTF-8, LF) and the target is untouched
    until ``_commit_staged``."""
    handle, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent)
    )
    staged = Path(tmp_name)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
    except BaseException:
        try:
            staged.unlink()
        except OSError:
            pass
        raise
    return staged


def _commit_staged(staged: Path, target: Path) -> None:
    """The second half: one ``os.replace``. A kill before it leaves the old
    file whole (the ``record_obs`` idiom); a failed replace leaves no temp
    file."""
    try:
        os.replace(staged, target)
    except BaseException:
        try:
            staged.unlink()
        except OSError:
            pass
        raise


def _preflight(writes: List[Tuple[Path, str]], archive_dir: Path) -> bool:
    """Everything that can make a write fail, asked before the first byte
    is staged: every existing target writable, the archive directory
    created when an archive is written and writable too. Returns whether
    the archive directory was created here; raises ``_Refused`` (envelope
    printed) otherwise, leaving no directory behind."""
    created_dir = False
    offending = ""
    try:
        for target, _text in writes:
            if target.is_file() and not os.access(target, os.W_OK):
                offending = f"{target} is not writable"
                raise _Refused(str(target))
        if any(target.parent == archive_dir for target, _text in writes):
            if not archive_dir.is_dir():
                archive_dir.mkdir(parents=True, exist_ok=True)
                created_dir = True
            if not os.access(archive_dir, os.W_OK):
                offending = f"{archive_dir} is not writable"
                raise _Refused(str(archive_dir))
    except _Refused as exc:
        if created_dir:
            try:
                archive_dir.rmdir()
            except OSError:
                pass
        sys.stderr.write(_error_envelope(
            "STALE_INPUT",
            str(exc),
            offending or str(exc),
            "writable targets for every file of the confirmed plan",
            "a target of the plan is read-only or not writable",
            "restore write permission, then re-run --dry-run and confirm "
            "the plan again",
        ) + "\n")
        raise
    return created_dir


def _discard(staged: List[Tuple[Path, Path]]) -> None:
    for staged_path, _target in staged:
        try:
            staged_path.unlink()
        except OSError:
            pass


def _sweep_stale_temporaries(writes: List[Tuple[Path, str]]) -> None:
    """Remove the temp files a hard kill left beside the targets of this
    plan (``.<name>.<rand>.tmp``, the ``_stage_write`` naming). Staging
    runs under both locks, so such a file can only be ours and is never a
    live one; a temp file of any other name stays (the second verifier's
    N1 — nothing swept them and git does not ignore them)."""
    for target, _text in writes:
        prefix, suffix = f".{target.name}.", ".tmp"
        try:
            names = os.listdir(target.parent)
        except OSError:
            continue
        for name in names:
            if name.startswith(prefix) and name.endswith(suffix):
                try:
                    (target.parent / name).unlink()
                except OSError:
                    pass


def _plan_writes(
    plan: dict, archive_dir: Path, obs_path: Path, tasks_path: Path
) -> Tuple[List[Tuple[Path, str]], List[str]]:
    """The files a confirmed plan writes, in the fixed order — the
    observations archive, the observations primary, the tasks archive, the
    tasks primary — with the lines to print afterwards. The archives are
    read here, before anything is written.

    Every archive append is skipped when the archive already holds the chunk
    — the interrupted-run convergence: a kill between the writes of a half
    is finished by the next run without a duplicate."""
    writes: List[Tuple[Path, str]] = []
    after: List[str] = []

    observations = plan["observations"]
    if observations is not None:
        archive_obs_file = archive_dir / observations["archive_file"]
        existing = _read_archive(archive_obs_file)
        text, rows = _observation_archive_text(
            existing, observations["archive_chunk"], observations["month"]
        )
        if existing is not None and _rows_already_archived(existing, rows):
            after.append(
                "Observations: the archive already holds these rows "
                "(interrupted-run convergence); the append was skipped."
            )
        elif text is not None:
            writes.append((archive_obs_file, text))
        writes.append((obs_path, observations["new_primary"]))
        if rows:
            after.append(f"Observations: compacted older rows into {archive_obs_file}")
        else:
            after.append(
                "Observations: orphan rows re-homed into the table; "
                "no archive addition."
            )

    tasks = plan["tasks"]
    if tasks is not None:
        archive_tasks_file = archive_dir / tasks["archive_file"]
        tasks_existing = _read_archive(archive_tasks_file)
        chunk = tasks["archive_chunk"]
        # An empty chunk archives nothing: duplicate notices were collapsed.
        if chunk.strip() and tasks_existing is not None and _chunk_already_archived(
            tasks_existing, chunk
        ):
            after.append(
                "Tasks: the archive already holds this chunk "
                "(interrupted-run convergence); the append was skipped."
            )
        elif chunk.strip() and tasks_existing is not None:
            writes.append((archive_tasks_file, tasks_existing.rstrip() + "\n" + chunk))
        elif chunk.strip():
            writes.append((
                archive_tasks_file,
                "# Archived Completed Tasks\n\n---\n\n" + chunk,
            ))
        writes.append((tasks_path, tasks["new_primary"]))
        after.append(f"Tasks: compacted completed tasks into {archive_tasks_file}")

    return writes, after


def _write_targets(
    plan: dict, archive_dir: Path, obs_path: Path, tasks_path: Path
) -> List[Tuple[str, Path, bool]]:
    """The (label, resolved target, is-archive-target) of every file the
    plan writes — the same target set ``_plan_writes`` produces, minus the
    interrupted-run convergence skips (they only ever REMOVE a write; a
    plan is validated on its shape, not on one run's luck). Pure — no
    reads, no writes — so the dry-run stays strictly read-only and a
    refusal leaves no trace.
    """
    targets: List[Tuple[str, Path, bool]] = []
    observations = plan["observations"]
    if observations is not None:
        targets.append((
            "the observations archive",
            (archive_dir / observations["archive_file"]).resolve(),
            True,
        ))
        targets.append(("the observations primary", obs_path.resolve(), False))
    tasks = plan["tasks"]
    if tasks is not None:
        targets.append((
            "the tasks archive",
            (archive_dir / tasks["archive_file"]).resolve(),
            True,
        ))
        targets.append(("the tasks primary", tasks_path.resolve(), False))
    return targets


def _check_write_targets(
    plan: dict, archive_dir: Path, obs_path: Path, tasks_path: Path
) -> bool:
    """The plan's write targets are pairwise distinct AND disjoint from the
    inputs (Assignment 45, the weak_spots should-fix). Channel 1 — the
    double write: an input named exactly like an archive target of its own
    plan puts the SAME path twice in ``_plan_writes``' list, the archive
    append and the primary replace land on one path, the fixed-order
    replaces let the primary's replace win, and the chunk is lost under
    rc 0 (the worst failure mode of the tool). Channel 2 — the input
    write: an archive target that IS an input file is written by the plan
    even when that input's own half does not rotate (the write list then
    holds only the archive target — pairwise-distinct, yet the input file
    is replaced by the append). Refuse BEFORE any write; identity is the
    RESOLVED path (rework 1's discipline — a relative and an absolute
    spelling of one path are one path). Hard-link identity between an
    input and an archive target is NOT probed: it is rework 2's family
    (which owns the two inputs), and under the fixed write order the first
    ``os.replace`` breaks the link before the second write lands —
    verified lossless. Returns False (envelope printed, nothing written)
    on a collision.
    """
    targets = _write_targets(plan, archive_dir, obs_path, tasks_path)
    # Channel 1: pairwise distinct — the same path twice is the loss.
    seen: Dict[Path, str] = {}
    for label, target, _is_archive in targets:
        if target in seen:
            sys.stderr.write(_error_envelope(
                "STALE_INPUT",
                str(target),
                "the plan's write targets are not pairwise distinct: "
                f"{seen[target]} and {label} are one path",
                "write targets that are pairwise distinct — an input is "
                "never also an archive target of its own plan",
                f"{target} would be written twice: the archive append and "
                "the primary replace land on one path and the primary's "
                "replace wins, losing the archived chunk",
                "name the input away from the archive targets (or move "
                "--archive-dir), then re-run --dry-run and confirm the plan",
            ) + "\n")
            return False
        seen[target] = label
    # Channel 2: disjoint from the inputs — an archive target that is an
    # input file would be written while its input half never rotates.
    inputs = {obs_path.resolve(), tasks_path.resolve()}
    for label, target, is_archive in targets:
        if is_archive and target in inputs:
            sys.stderr.write(_error_envelope(
                "STALE_INPUT",
                str(target),
                f"{label} is one of the input files",
                "write targets that are pairwise distinct and disjoint "
                "from the inputs — an input is never also an archive "
                "target of the plan",
                f"{target} is both an input and a write target: the "
                "archive append would land on the input file itself",
                "name the input away from the archive targets (or move "
                "--archive-dir), then re-run --dry-run and confirm the plan",
            ) + "\n")
            return False
    return True


def _apply(
    plan: dict, archive_dir: Path, obs_path: Path, tasks_path: Path
) -> bool:
    """The writes of a confirmed plan (``_plan_writes`` gives their order).

    Nothing is replaced before every file of the plan is staged (the
    verifier's F3/F4): the archives are read and every target is checked
    first, then each text goes to a temp file beside its target, and only
    then the replaces run one by one. A write error therefore refuses with
    nothing replaced; a kill between two replaces lands in a state the
    convergence finishes. Returns ``False`` when the preflight refused
    (envelope printed, rc 1)."""
    try:
        writes, after = _plan_writes(plan, archive_dir, obs_path, tasks_path)
        created_dir = _preflight(writes, archive_dir)
    except _Refused:
        return False
    _sweep_stale_temporaries(writes)

    staged: List[Tuple[Path, Path]] = []
    try:
        for target, text in writes:
            staged.append((_stage_write(target, text), target))
        for staged_path, target in staged:
            _commit_staged(staged_path, target)
    except BaseException:
        _discard(staged)
        if created_dir:
            try:
                archive_dir.rmdir()
            except OSError:
                pass
        raise

    for line in after:
        sys.stdout.write(line + "\n")
    return True



def _utf8_pipes() -> None:
    """Speak UTF-8 on pipes regardless of the locale.

    The plan announcement echoes ledger text, and the dry-run is the
    confirmation surface of a destructive operation; on a runner whose pipe
    locale is cp1252 (a bare Windows Python before UTF-8 mode) a block row
    outside that code page turned every such dry-run into a
    UnicodeEncodeError (found in the W6 round of 2026-12-20 — the same
    class as the matrix assembler fix 856470c, the same remedy). An
    interactive console keeps its own Unicode path (PEP 528); a stream
    without reconfigure (a test's StringIO) keeps its encoding."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def main(argv: Optional[List[str]] = None) -> int:
    _utf8_pipes()
    parser = argparse.ArgumentParser(
        description="Context Rot Shield: Compact observations and tasks into archive."
    )
    parser.add_argument(
        "--observations",
        type=str,
        default=".agents/project_knowledge/observations.md",
        help="Path to observations.md",
    )
    parser.add_argument(
        "--tasks",
        type=str,
        default=".agents/project_knowledge/tasks.md",
        help="Path to tasks.md",
    )
    parser.add_argument(
        "--archive-dir",
        type=str,
        default=".agents/project_knowledge/archive",
        help="Directory where archive files are stored",
    )
    parser.add_argument(
        "--max-observations",
        type=int,
        default=20,
        help="Maximum number of observation rows before compaction triggers",
    )
    parser.add_argument(
        "--keep-observations",
        type=int,
        default=10,
        help="Number of newest observation rows to keep in primary file",
    )
    parser.add_argument(
        "--max-completed-tasks",
        type=int,
        default=10,
        help="Maximum completed tasks before compaction triggers",
    )
    parser.add_argument(
        "--keep-completed-tasks",
        type=int,
        default=5,
        help="Number of newest completed tasks to retain in primary file (ledger without Assignments)",
    )
    parser.add_argument(
        "--keep-assignments",
        type=int,
        default=3,
        help="Number of newest closed Assignments to retain in primary file (default: 3)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate compaction without modifying files on disk",
    )
    parser.add_argument(
        "--expect",
        type=str,
        default=None,
        metavar="FINGERPRINT",
        help="Refuse with STALE_INPUT (rc 1) when the recomputed rotation "
             "plan's fingerprint differs from this confirmed value (the "
             "sha256 hex --dry-run prints): the confirmed plan is the plan "
             "that executes. The fingerprint covers both primary files, "
             "both archive additions, the archive names, the three "
             "locations (both input files and the archive directory) and "
             "the retention parameters",
    )

    args = parser.parse_args(argv)

    archive_dir = Path(args.archive_dir)
    obs_path = Path(args.observations)
    tasks_path = Path(args.tasks)
    # The three places the plan writes to, bound into the confirmation: a
    # plan confirmed for one location never executes into another.
    locations = {
        "observations": str(obs_path.resolve()),
        "tasks": str(tasks_path.resolve()),
        "archive_dir": str(archive_dir.resolve()),
    }

    # W6 rework 1 (Guardian finding 1): one file named for both inputs is a
    # degenerate invocation, not an operation — both halves would plan from
    # the SAME original content and the write phase would replace the same
    # target twice, leaving the observation rows archived AND kept in the
    # primary. Fail closed BEFORE anything else: before any read plan, lock
    # or write — the file stays byte-identical, no archive directory and no
    # lock file is founded. Identity is RESOLVED, not spelled, so a relative
    # and an absolute spelling of one file refuse too, and the dry-run
    # refuses the same way (an invalid invocation is invalid in both modes).
    if locations["observations"] == locations["tasks"]:
        sys.stderr.write(_error_envelope(
            "STALE_INPUT",
            locations["observations"],
            "the same file is named for both --observations and --tasks",
            "two distinct input files (the defaults are observations.md and "
            "tasks.md)",
            "the rotation gate would plan both halves from the same original "
            "content and the write phase would replace the same target twice, "
            "duplicating the observation rows in the archive and the primary",
            "name two different files (or drop the flags to the defaults), "
            "then re-run --dry-run and confirm the new plan",
        ) + "\n")
        return 1

    # Rework 2 (the hard-link edge, finding 1's family one layer deeper):
    # two directory entries of ONE file resolve to two distinct paths, so
    # the comparison above does not fire — yet the write phase would replace
    # the same file twice under two names (the first os.replace breaks the
    # link) and the observation rows would end up archived AND in both. The
    # identity is the FILE: when the two inputs are one file by identity
    # (os.path.samefile — the file-index pair on Windows, the inode pair on
    # POSIX), refuse exactly like above, before any read, lock or write. An
    # OSError out of the probe (a missing input) is NOT a refusal: the run
    # goes on exactly as before and _read_input owns missing inputs. Two
    # different files pay two stat calls and are otherwise unaffected.
    try:
        one_file_under_two_names = os.path.samefile(obs_path, tasks_path)
    except OSError:
        one_file_under_two_names = False
    if one_file_under_two_names:
        sys.stderr.write(_error_envelope(
            "STALE_INPUT",
            locations["observations"],
            "the two inputs are one file under two names",
            "two distinct files — hard links to one file are one file",
            "the rotation gate would replace the same file twice under two "
            "names, leaving the observation rows archived AND in both inputs",
            "name two different files (or drop the flags to the defaults), "
            "then re-run --dry-run and confirm the new plan",
        ) + "\n")
        return 1

    # W6: the WHOLE operation is planned before the first write, and every
    # refusal precedes every write.
    obs_content = _read_input(obs_path, "observations")
    if obs_content is _UNREADABLE:
        return 1
    tasks_content = _read_input(tasks_path, "tasks")
    if tasks_content is _UNREADABLE:
        return 1
    plan = plan_full_rotation(
        obs_content, tasks_content,
        max_observations=args.max_observations,
        keep_observations=args.keep_observations,
        max_completed=args.max_completed_tasks,
        keep_completed=args.keep_completed_tasks,
        keep_assignments=args.keep_assignments,
        locations=locations,
    )

    # Assignment 45 (the weak_spots should-fix): the write targets must be
    # pairwise distinct BEFORE anything is written — here, before the
    # dry-run branch and before any lock or write. The dry-run is the
    # confirmation surface: a plan apply would refuse must not be blessed
    # here (an invalid plan is invalid in both modes — rework 1's
    # discipline), and the check is pure, so the read-only guarantee
    # holds. Validity precedes the --expect gate: a colliding plan is
    # invalid no matter what the confirmation says.
    if not _check_write_targets(plan, archive_dir, obs_path, tasks_path):
        return 1

    if args.dry_run:
        # Audit §9: --dry-run is strictly read-only — not even a .lock file
        # is created; every lock and every write lives in write mode only.
        _announce(plan, obs_path, tasks_path, archive_dir,
                  args.keep_assignments, args.keep_completed_tasks,
                  dry_run=True)
        sys.stdout.write("[Dry-run complete: no changes were written to disk]\n")
        return 0

    if plan["fingerprint"] is None:
        # Nothing rotates: no lock is taken, nothing is written, and there
        # is no plan for --expect to judge.
        _announce(plan, obs_path, tasks_path, archive_dir,
                  args.keep_assignments, args.keep_completed_tasks,
                  dry_run=False)
        if args.expect is not None:
            sys.stdout.write(
                "Nothing to rotate: the confirmation was not evaluated "
                "(the plan already ran, or its inputs changed).\n"
            )
        return 0

    # The gated write. Both primary files are held for the whole of it —
    # the observation lock first, the task lock second, the fixed order —
    # so the plan --expect judges is the plan that executes: both inputs
    # are re-read under the locks and the plan is recomputed on the fresh
    # content (the record_step compare-refuse idiom).
    with contextlib.ExitStack() as stack:
        # Both locks are entered whatever the first read saw (the verifier's
        # F2): an input absent then may exist by the locked re-read, and it
        # must be written under its own lock. The one-lock dedup below is
        # defense in depth — rework 1 refuses the same-file invocation
        # before any lock is taken (F5, Guardian finding 1). An input whose
        # directory does not exist cannot appear and is not locked —
        # file_lock would create the directory.
        lock_paths: List[Path] = []
        for path in (obs_path, tasks_path):
            lock_path = path.with_name(f"{path.name}.lock")
            if path.parent.is_dir() and lock_path not in lock_paths:
                lock_paths.append(lock_path)
        for lock_path in lock_paths:
            stack.enter_context(file_lock(lock_path, blocking=True))
        fresh_obs = _read_input(obs_path, "observations")
        if fresh_obs is _UNREADABLE:
            return 1
        fresh_tasks = _read_input(tasks_path, "tasks")
        if fresh_tasks is _UNREADABLE:
            return 1
        plan = plan_full_rotation(
            fresh_obs, fresh_tasks,
            max_observations=args.max_observations,
            keep_observations=args.keep_observations,
            max_completed=args.max_completed_tasks,
            keep_completed=args.keep_completed_tasks,
            keep_assignments=args.keep_assignments,
            locations=locations,
        )
        if plan["fingerprint"] is None:
            # The plan vanished between the first read and the locks —
            # another run finished it: nothing is left to execute, and the
            # run says so (rc 0 alone would read as an executed plan).
            _announce(plan, obs_path, tasks_path, archive_dir,
                      args.keep_assignments, args.keep_completed_tasks,
                      dry_run=False)
            if args.expect is not None:
                sys.stdout.write(
                    "Nothing to rotate: the confirmation was not evaluated "
                    "(the plan already ran, or its inputs changed).\n"
                )
            return 0
        # The same validation on the plan that EXECUTES: the under-locks
        # re-read can turn a benign first plan into a colliding one (a half
        # that did not rotate then now does), and without --expect no
        # fingerprint gate would notice. Nothing has been written yet; the
        # locks release (never unlinked — the Lane A protocol) and the
        # refusal stands before the confirmation gate.
        if not _check_write_targets(plan, archive_dir, obs_path, tasks_path):
            return 1
        if args.expect is not None and plan["fingerprint"] != args.expect:
            sys.stderr.write(_error_envelope(
                "STALE_INPUT",
                f"{tasks_path}, {obs_path}",
                f"the recomputed plan fingerprint is {plan['fingerprint']}",
                f"the confirmed plan fingerprint {args.expect}",
                "the ledger, the observations, an archive name or a location "
                "changed between the dry-run that printed the confirmed "
                "plan and this apply",
                "re-run --dry-run, review the new plan and confirm it again; "
                "after an interrupted run the finished half is no longer "
                "part of the plan, so a fresh confirmation is expected",
            ) + "\n")
            return 1
        _announce(plan, obs_path, tasks_path, archive_dir,
                  args.keep_assignments, args.keep_completed_tasks,
                  dry_run=False)
        try:
            applied = _apply(plan, archive_dir, obs_path, tasks_path)
        except OSError as exc:
            # A write-phase error (the second verifier's N2): nothing was
            # replaced beyond what the order of the plan already committed,
            # and the interrupted-run convergence finishes the rest — the
            # operator gets the envelope, not a traceback.
            sys.stderr.write(_error_envelope(
                "APPLY_FAILED",
                str(archive_dir),
                f"a write of the plan failed: {exc}",
                "writable targets and a writable archive directory",
                "the write phase failed; the replaces that already ran "
                "stand and the interrupted-run convergence finishes them",
                "fix the cause, then re-run --dry-run and confirm the plan "
                "again",
            ) + "\n")
            return 1
        if not applied:
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
