#!/usr/bin/env python3
"""Core ledger-FILE mechanics (D1 physical split — A65 W15-α.1, reading (B)).

The ledger-FILE layer extracted from the record_step engine: the journal
operations (task-row insertion, the assignment status/mode machinery, the
telemetry locators), the row and checkpoint builders, RecordStepRefusal and
its five-field envelope, and the task-row / author-stamp regexes the journal
ops consume.

These are PURE file/format mechanics. The ledger-ENGINE — the CLI
(build_parser), command dispatch (_run_command), fail-closed identity
(_resolve_identity / verify_identity), path resolution and the privacy gate
— stays engine-side (record_step / triage_incident / compact_memory).

Zero-dependency (stdlib only). Core layer: imports NO runtime module and
NEVER verify_identity — the identity gate is an engine-side entry-point
concern (the :181 amendment). This module does not write (the engines own
the file I/O under file_lock), so it does not import record_obs either.
"""
from __future__ import annotations

import datetime
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:  # shared helpers (ADR #22): package-style import
    from scripts._common import _local_now_hm
except ImportError:  # direct script execution
    from _common import _local_now_hm


# ---------------------------------------------------------------------------
# Task-row / author-stamp regexes — moved here from triage_incident so the
# core ledger-file module never imports an engine module (D1, zero
# core->runtime edges). triage_incident imports them back (runtime->core).
# ---------------------------------------------------------------------------


_TOP_TASK_RE = re.compile(r"^-\s+\[([? xX>])\]\s+(.*)$")


# Author stamp of a completed step line: "[<actor_id> @ YYYY-MM-DD HH:MM]".
_STEP_STAMP_RE = re.compile(r"^\[([^@\]]+) @ (\d{4}-\d{2}-\d{2}) \d{2}:\d{2}\]")


DEFAULT_TASKS_REL = Path(".agents/project_knowledge/tasks.md")


# Canonical forward-slash refs used in refusal envelopes.
TASKS_REF = str(DEFAULT_TASKS_REL)


TASKS_SECTION_HEADING = "## Execution Plan and Checklist"


TELEMETRY_HEADING_RE = re.compile(r"^#{1,6}\s+.*Telemetry")


HEADING_RE = re.compile(r"^#{1,6}\s")


TITLE_STEP_PREFIX_RE = re.compile(r"^Step\s+(\d+)\s*:?\s*(.*)$")


AT_STAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")


CHECKPOINT_KEYS = ("goal", "decided", "done", "open", "next")


# Ledger stage 2: an Assignment is a top-level row whose text, right after
# the author stamp, is `**Assignment N:** title`.
ASSIGNMENT_MARKER_RE = re.compile(r"^\s*\*\*Assignment (\d+):\*\*\s*(.*)$")


# A step row by its leading number, with or without an author stamp.
ROW_LEADING_STEP_RE = re.compile(r"^-\s*\[[? xX>]\]\s*(?:\[[^\]]*\]\s*)?Step (\d+):")


# The same row for the numbering, its colon optional: "Step 129 (closeout):"
# carries a number like any row.
ROW_STEP_NUMBER_RE = re.compile(r"^-\s*\[[? xX>]\]\s*(?:\[[^\]]*\]\s*)?Step (\d+)(?!\d)")


# A task row that is not closed: pending, probe or in-flight.
OPEN_ROW_RE = re.compile(r"^-\s*\[([? xX>])\]")


OPEN_STATUSES = (" ", "?", ">")


# (line index, number, status char, actor id) of an Assignment row
AssignmentRow = Tuple[int, int, str, str]


class RecordStepRefusal(Exception):
    """Fail-closed refusal carrying the ADR envelope fields (exit code 2)."""

    def __init__(
        self,
        file_ref: str,
        reason: str,
        expected: str,
        actual: str,
        next_step: str,
        details: Optional[List[str]] = None,
    ) -> None:
        super().__init__(reason)
        self.file_ref = file_ref
        self.reason = reason
        self.expected = expected
        self.actual = actual
        self.next_step = next_step
        self.details = details or []


def find_step_row_numbers(lines: List[str]) -> List[int]:
    """The numbers of the step rows of a ledger, in file order: a top-level
    row whose text leads with `Step <N>`, with or without an author stamp (the
    tasks template ships example rows with a placeholder stamp) and with the
    colon the tool writes or a word of its own before it. A mention in a
    title, a checkpoint line or prose is no row and counts for nothing."""
    numbers: List[int] = []
    for line in lines:
        lead = ROW_STEP_NUMBER_RE.match(line)
        if lead:
            numbers.append(int(lead.group(1)))
    return numbers


def next_step_number(tasks_text: str, archive_text: Optional[str]) -> int:
    """1 + the highest number of the step rows of the live ledger and of the
    archive; 1 when there is none. A row leads with its number, so a mention
    of a numbered step eats no number."""
    numbers = [
        number
        for text in (tasks_text, archive_text)
        if text
        for number in find_step_row_numbers(text.split("\n"))
    ]
    return (max(numbers) + 1) if numbers else 1


def next_assignment_number(tasks_text: str, archive_text: Optional[str]) -> int:
    """1 + the highest number of the Assignment rows of the live ledger and of
    the archive; 1 when there is none. A row is what the open and the close
    commands read — the author stamp and the `**Assignment N:**` marker — so
    a mention in a title, a checkpoint line or the archive eats no number."""
    numbers = [
        hit[1]
        for text in (tasks_text, archive_text)
        if text
        for hit in find_assignment_rows(text.split("\n"))
    ]
    return (max(numbers) + 1) if numbers else 1


def step_number_recorded(tasks_text: str, archive_text: Optional[str], step: int) -> bool:
    """True when a row of the live ledger or of the archive leads with
    `Step <step>:` — an explicit `--step` must not produce a second row of
    the same number."""
    texts = [tasks_text] + ([archive_text] if archive_text else [])
    for text in texts:
        for line in text.split("\n"):
            lead = ROW_LEADING_STEP_RE.match(line)
            if lead and int(lead.group(1)) == step:
                return True
    return False


def find_insert_index(lines: List[str]) -> int:
    """Index in `lines` where a new top-level task row must be inserted:
    inside `## Execution Plan and Checklist`, after the last top-level row
    (`- [...]`) there including its indented sub-lines; when the section has
    no rows, right after the heading line and one blank line. Never in
    another section, never at end of file."""
    heading_idx = None
    for idx, line in enumerate(lines):
        if line.strip() == TASKS_SECTION_HEADING:
            heading_idx = idx
            break
    if heading_idx is None:
        raise RecordStepRefusal(
            TASKS_REF,
            f"'{TASKS_SECTION_HEADING}' section not found",
            f"a '{TASKS_SECTION_HEADING}' section heading in tasks.md",
            "no such section in tasks.md",
            "restore the tasks.md template section or create the heading, then re-run",
        )

    # Section bounds: until the next column-0 heading (exclusive) or EOF.
    section_end = len(lines)
    for idx in range(heading_idx + 1, len(lines)):
        if lines[idx].startswith("#"):
            section_end = idx
            break

    last_row_idx = None
    for idx in range(heading_idx + 1, section_end):
        if _TOP_TASK_RE.match(lines[idx]):
            last_row_idx = idx

    if last_row_idx is None:
        pos = heading_idx + 1
        if pos < len(lines) and lines[pos].strip() == "":
            return pos + 1
        return pos

    # Skip the last row's indented sub-lines (blank lines count as a
    # continuation only when the next non-blank line is itself indented,
    # mirroring triage_incident._parse_task_blocks).
    idx = last_row_idx + 1
    while idx < section_end:
        line = lines[idx]
        if line.strip() == "":
            look = idx
            while look < section_end and lines[look].strip() == "":
                look += 1
            if look < section_end and len(lines[look]) > len(lines[look].lstrip()):
                idx = look
                continue
            break
        if len(line) > len(line.lstrip()):
            idx += 1
            continue
        break
    return idx


def build_task_row(
    status: str, actor_id: str, timestamp: str, step: int, title: str
) -> str:
    """`- [<STATUS>] [<actor_id> @ YYYY-MM-DD HH:MM] Step <N>: <title>`"""
    return f"- [{status}] [{actor_id} @ {timestamp}] Step {step}: {title}".rstrip()


def build_assignment_row(
    status: str, actor_id: str, timestamp: str, number: int, title: str
) -> str:
    """`- [<STATUS>] [<actor_id> @ YYYY-MM-DD HH:MM] **Assignment <N>:** <title>`"""
    return f"- [{status}] [{actor_id} @ {timestamp}] **Assignment {number}:** {title}".rstrip()


def build_telemetry_row(
    date_str: str, actor_id: str, summary: str, result: str
) -> str:
    """`| YYYY-MM-DD | User | <actor_id> | <summary> | <result> |`"""
    return f"| {date_str} | User | {actor_id} | {summary} | {result} |"


def build_checkpoint_lines(
    goal: Optional[str],
    decided: Optional[str],
    done_list: Optional[str],
    open_list: Optional[str],
    next_text: Optional[str],
) -> List[str]:
    """Five checkpoint lines in canonical order; missing keys are `n/a`."""
    values = {
        "goal": goal,
        "decided": decided,
        "done": done_list,
        "open": open_list,
        "next": next_text,
    }
    return [f"  - {key}: {values[key] or 'n/a'}" for key in CHECKPOINT_KEYS]


# ---------------------------------------------------------------------------
# Input validation helpers.
# ---------------------------------------------------------------------------
def _validate_text(
    value: Optional[str],
    flag: str,
    file_ref: str,
    *,
    required: bool,
    forbid_pipes: bool,
) -> Optional[str]:
    """Single-line free-text validation: empty refusals, line-break refusals,
    and (for table cells) pipe refusals. Returns the stripped value or None
    when the optional flag was not provided."""
    provided = value is not None
    text = value.strip() if provided else ""
    if not text:
        if required:
            raise RecordStepRefusal(
                file_ref,
                f"--{flag} cannot be empty" if provided else f"--{flag} must be provided",
                f"non-empty text for --{flag}",
                "missing value" if not provided else "empty value",
                f"re-run with a non-empty --{flag}",
            )
        if provided:
            raise RecordStepRefusal(
                file_ref,
                f"--{flag} cannot be empty",
                f"non-empty text for --{flag}",
                "empty value",
                f"re-run with a non-empty --{flag} or drop the flag",
            )
        return None
    if "\r" in value or "\n" in value or "\x00" in value:
        raise RecordStepRefusal(
            file_ref,
            f"--{flag} cannot contain line breaks or null bytes",
            "single-line plain text",
            f"--{flag} carries a line break or null byte",
            "collapse the text into one line and re-run",
        )
    if forbid_pipes and "|" in value:
        raise RecordStepRefusal(
            file_ref,
            f"--{flag} cannot contain '|' (it is a telemetry table cell)",
            "table-cell text without '|' characters",
            f"--{flag} contains '|'",
            "remove or replace the '|' character and re-run",
        )
    return text


def resolve_stamp(at: Optional[str], file_ref: str) -> str:
    """Local `YYYY-MM-DD HH:MM` stamp, on the one ledger clock of
    scripts/_common.py; --at overrides (deterministic tests)."""
    if at is None:
        return _local_now_hm()
    value = at.strip()
    if not AT_STAMP_RE.match(value):
        raise RecordStepRefusal(
            file_ref,
            "--at must match 'YYYY-MM-DD HH:MM'",
            "a timestamp like '2026-12-01 10:30'",
            f"--at value: {at!r}",
            "re-run with --at 'YYYY-MM-DD HH:MM' or drop the flag for local now",
        )
    try:
        datetime.datetime.strptime(value, "%Y-%m-%d %H:%M")
    except ValueError as exc:
        raise RecordStepRefusal(
            file_ref,
            "--at is not a valid calendar timestamp",
            "a real date and time 'YYYY-MM-DD HH:MM'",
            f"--at value: {at!r} ({exc})",
            "re-run with a valid calendar timestamp",
        ) from exc
    return value


def reconcile_title_step(title: str, step: int) -> str:
    """Refuse a title whose leading `Step <M>` conflicts with the resolved
    step; otherwise strip the matching prefix so `Step <N>: ` is never
    doubled."""
    match = TITLE_STEP_PREFIX_RE.match(title)
    if not match:
        return title
    declared = int(match.group(1))
    if declared != step:
        raise RecordStepRefusal(
            TASKS_REF,
            "title 'Step' prefix conflicts with the resolved step number",
            f"title prefix 'Step {step}:' (or no Step prefix at all)",
            f"title declares 'Step {declared}' while the resolved step is {step}",
            "align the title prefix with the resolved step or pass --step explicitly",
        )
    return match.group(2).strip()


# ---------------------------------------------------------------------------
# tasks.md / profile content helpers.
# ---------------------------------------------------------------------------
def find_step_rows(
    lines: List[str], step: int
) -> List[Tuple[int, str, str]]:
    """Top-level rows `-[S] [actor @ ts] Step <step>: ...` parsed with the
    triage_incident regexes (compatibility by construction).
    Returns (line_index, status_char, actor_id) tuples."""
    hits: List[Tuple[int, str, str]] = []
    step_prefix = re.compile(r"\s*Step (\d+):")
    for idx, line in enumerate(lines):
        top = _TOP_TASK_RE.match(line)
        if not top:
            continue
        stamp = _STEP_STAMP_RE.match(top.group(2))
        if not stamp:
            continue
        remainder = top.group(2)[stamp.end():]
        step_match = step_prefix.match(remainder)
        if step_match and int(step_match.group(1)) == step:
            hits.append((idx, top.group(1), stamp.group(1).strip()))
    return hits


def _subline_block_end(lines: List[str], row_idx: int, limit: int) -> int:
    """End index (exclusive) of the row's indented checkpoint block."""
    end = row_idx + 1
    while end < limit:
        line = lines[end]
        if line.strip() == "":
            look = end
            while look < limit and lines[look].strip() == "":
                look += 1
            if look < limit and len(lines[look]) > len(lines[look].lstrip()):
                end = look
                continue
            break
        if len(line) > len(line.lstrip()):
            end += 1
            continue
        break
    return end


def replace_checkpoint_lines(
    lines: List[str], row_idx: int, updates: Dict[str, str]
) -> List[str]:
    """Replace `  - <key>:` sub-lines of the row at row_idx for each
    updates entry (in-place when present, canonical position when not)."""
    limit = len(lines)
    block_end = _subline_block_end(lines, row_idx, limit)
    block = lines[row_idx + 1 : block_end]
    key_order = {key: pos for pos, key in enumerate(CHECKPOINT_KEYS)}
    for key, value in updates.items():
        marker = f"- {key}:"
        replaced = False
        for b_idx, b_line in enumerate(block):
            if b_line.strip().startswith(marker):
                block[b_idx] = f"  - {key}: {value}"
                replaced = True
                break
        if not replaced:
            insert_at = len(block)
            for b_idx, b_line in enumerate(block):
                m = re.match(r"\s*- (\w+):", b_line)
                if m and m.group(1) in key_order and key_order[m.group(1)] > key_order[key]:
                    insert_at = b_idx
                    break
            block.insert(insert_at, f"  - {key}: {value}")
    return lines[: row_idx + 1] + block + lines[block_end:]


# ---------------------------------------------------------------------------
# Assignment helpers (ledger stage 2). An Assignment owns a unit of the
# ledger: its row with the indented lines under it, and every top-level task
# block after it up to the next Assignment row.
# ---------------------------------------------------------------------------
def assignment_of_row(rest: str) -> Optional[re.Match]:
    """The `**Assignment N:**` marker of a top-level row (the text after the
    status box) when the row is an Assignment, else None."""
    stamp = _STEP_STAMP_RE.match(rest)
    if not stamp:
        return None
    return ASSIGNMENT_MARKER_RE.match(rest[stamp.end():])


def find_assignment_rows(
    lines: List[str], number: Optional[int] = None
) -> List[AssignmentRow]:
    """Top-level rows `- [S] [actor @ ts] **Assignment N:** ...`, every one
    or only Assignment `number`: (line index, number, status char, actor id)."""
    hits: List[AssignmentRow] = []
    for idx, line in enumerate(lines):
        top = _TOP_TASK_RE.match(line)
        if not top:
            continue
        marker = assignment_of_row(top.group(2))
        if not marker or (number is not None and int(marker.group(1)) != number):
            continue
        stamp = _STEP_STAMP_RE.match(top.group(2))
        hits.append((idx, int(marker.group(1)), top.group(1), stamp.group(1).strip()))
    return hits


def assignment_unit_end(lines: List[str], row_idx: int) -> int:
    """End index (exclusive) of the Assignment's unit (see the section
    comment): a blank line that follows the last block is not part of it."""
    end = _subline_block_end(lines, row_idx, len(lines))
    while end < len(lines):
        top = _TOP_TASK_RE.match(lines[end])
        if not top or assignment_of_row(top.group(2)):
            break
        end = _subline_block_end(lines, end, len(lines))
    return end


def assignment_open_work(lines: List[str], row_idx: int) -> List[str]:
    """Rows of the Assignment's unit that are not closed — pending, probe
    or in-flight, at any depth."""
    open_rows = []
    for line in lines[row_idx + 1 : assignment_unit_end(lines, row_idx)]:
        row = OPEN_ROW_RE.match(line.strip())
        if row and row.group(1) in OPEN_STATUSES:
            open_rows.append(line.strip())
    return open_rows


def assignment_status(lines: List[str], row_idx: int) -> str:
    """`open` or `closed` by the row's own box, and how many of the task
    rows of the unit are closed."""
    closed = total = 0
    for line in lines[row_idx + 1 : assignment_unit_end(lines, row_idx)]:
        top = _TOP_TASK_RE.match(line)
        if top:
            total += 1
            closed += top.group(1) in ("x", "X")
    state = "closed" if _TOP_TASK_RE.match(lines[row_idx]).group(1) in ("x", "X") else "open"
    return f"{state} — {closed} of {total} tasks closed"


def set_assignment_status(lines: List[str], row_idx: int, text: str) -> List[str]:
    """Replace the `  - status:` line under the Assignment at row_idx (it is
    appended under the row when absent)."""
    end = _subline_block_end(lines, row_idx, len(lines))
    block = lines[row_idx + 1 : end]
    for position, line in enumerate(block):
        if line.strip().startswith("- status:"):
            block[position] = f"  - status: {text}"
            break
    else:
        block.append(f"  - status: {text}")
    return lines[: row_idx + 1] + block + lines[end:]


def assignment_status_line(lines: List[str], row_idx: int) -> Optional[str]:
    """The `status:` text written under the Assignment at row_idx, None when
    the row carries no status line."""
    for line in lines[row_idx + 1 : _subline_block_end(lines, row_idx, len(lines))]:
        if line.strip().startswith("- status:"):
            return line.strip()[len("- status:") :].strip()
    return None


def recount_assignment_status(lines: List[str]) -> Tuple[List[str], List[Dict[str, Any]]]:
    """Every Assignment of the ledger with the status line its rows give
    today: (lines, changes). Only a line that differs is rewritten, and a
    change names the Assignment, the text as it was written (None when
    absent) and the text the rows give. Bottom-up: a missing line is added
    under its row and moves what follows it."""
    recounted, changes = lines, []
    for row_idx, number, _status_char, _actor in reversed(find_assignment_rows(lines)):
        written = assignment_status_line(lines, row_idx)
        true = assignment_status(lines, row_idx)
        if written == true:
            continue
        recounted = set_assignment_status(recounted, row_idx, true)
        changes.append({"assignment": number, "written": written, "status": true})
    changes.reverse()
    return recounted, changes


def assignment_mode(lines: List[str], row_idx: int) -> Optional[str]:
    """The mode written under the Assignment at row_idx, or None when the row
    carries no mode line."""
    for line in lines[row_idx + 1 : _subline_block_end(lines, row_idx, len(lines))]:
        if line.strip().startswith("- mode:"):
            return line.strip()[len("- mode:") :].strip()
    return None


def set_assignment_mode(lines: List[str], row_idx: int, mode: str) -> List[str]:
    """Replace the `  - mode:` line under the Assignment at row_idx."""
    end = _subline_block_end(lines, row_idx, len(lines))
    block = lines[row_idx + 1 : end]
    for position, line in enumerate(block):
        if line.strip().startswith("- mode:"):
            block[position] = f"  - mode: {mode}"
            break
    return lines[: row_idx + 1] + block + lines[end:]


def find_task_insert_index(
    lines: List[str], assignment: Optional[int]
) -> Tuple[int, Optional[int]]:
    """(insert index, Assignment row index or None) for a new step row:
    under the named open Assignment, else under the newest open one; in a
    ledger without any Assignment, where a row always went."""
    default_idx = find_insert_index(lines)
    if assignment is None:
        rows = find_assignment_rows(lines)
        if not rows:
            return default_idx, None
        newest = rows[-1]
        if newest[2] != ">":
            raise RecordStepRefusal(
                TASKS_REF,
                f"the newest Assignment {newest[1]} is closed",
                "a new step row under an open Assignment",
                f"Assignment {newest[1]} is the newest one and it is closed",
                "open a new Assignment (--assignment-open), or name an open one with --assignment N",
            )
        owner = newest[0]
    else:
        hits = find_assignment_rows(lines, assignment)
        if not hits:
            raise RecordStepRefusal(
                TASKS_REF,
                f"no row mentions 'Assignment {assignment}:'",
                f"an open '- [>] ... **Assignment {assignment}:**' row in tasks.md",
                "no such row",
                "check the Assignment number or open it first",
            )
        owner = hits[0][0]
        if hits[0][2] != ">":
            raise RecordStepRefusal(
                TASKS_REF,
                f"Assignment {assignment} is closed",
                "an open Assignment",
                f"row status '- [{hits[0][2]}]'",
                "a closed Assignment takes no new task; open a new one",
            )
    return assignment_unit_end(lines, owner), owner


def telemetry_mentions_label(
    lines: List[str], heading_idx: int, section_end: int, label: str
) -> bool:
    """True when a telemetry table row of the profile already carries
    `label` (double-close protection of an Assignment)."""
    return any(
        line.startswith("|") and label in line
        for line in lines[heading_idx + 1 : section_end]
    )


def _replace_lines(text: str, lines: List[str]) -> str:
    """The ledger text rebuilt from `lines`, keeping the original
    trailing-newline convention."""
    joined = "\n".join(lines)
    if text.endswith("\n") and not joined.endswith("\n"):
        joined += "\n"
    return joined


def locate_telemetry_section(lines: List[str], profile_ref: str) -> Tuple[int, int]:
    """(heading_idx, section_end_idx) of the profile section whose heading
    contains 'Telemetry'; the section ends at the next heading of the same
    or higher level."""
    heading_idx = None
    heading_level = 7
    for idx, line in enumerate(lines):
        if TELEMETRY_HEADING_RE.match(line):
            heading_idx = idx
            heading_level = len(line) - len(line.lstrip("#"))
            break
    if heading_idx is None:
        raise RecordStepRefusal(
            profile_ref,
            "telemetry section not found",
            "a profile heading containing 'Telemetry'",
            "no telemetry heading in the profile",
            "restore the profile's telemetry section (templates/team/profile.md), then re-run",
        )
    section_end = len(lines)
    for idx in range(heading_idx + 1, len(lines)):
        heading_match = HEADING_RE.match(lines[idx])
        if heading_match:
            level = len(lines[idx]) - len(lines[idx].lstrip("#"))
            if level <= heading_level:
                section_end = idx
                break
    return heading_idx, section_end


def find_telemetry_append_index(
    lines: List[str], profile_ref: str
) -> Tuple[int, int, int]:
    """(heading_idx, section_end_idx, append_idx): append_idx is right after
    the last line starting with '|' inside the telemetry section."""
    heading_idx, section_end = locate_telemetry_section(lines, profile_ref)
    last_pipe_idx = None
    for idx in range(heading_idx + 1, section_end):
        if lines[idx].startswith("|"):
            last_pipe_idx = idx
    if last_pipe_idx is None:
        raise RecordStepRefusal(
            profile_ref,
            "telemetry table not found",
            "a '|'-delimited table under the telemetry heading",
            "no table rows in the telemetry section",
            "restore the telemetry table header (templates/team/profile.md), then re-run",
        )
    return heading_idx, section_end, last_pipe_idx + 1


def telemetry_mentions_step(
    lines: List[str], heading_idx: int, section_end: int, step: int
) -> bool:
    """True when a telemetry table row of the profile already mentions
    `Step <step>:` (double-close protection)."""
    needle = f"Step {step}:"
    for line in lines[heading_idx + 1 : section_end]:
        if line.startswith("|") and needle in line:
            return True
    return False


def _insert_lines(text: str, index: int, inserted: List[str]) -> str:
    """Insert `inserted` at `index` in the LF text, keeping the original
    trailing-newline convention."""
    lines = text.split("\n")
    new_lines = lines[:index] + inserted + lines[index:]
    result = "\n".join(new_lines)
    if text.endswith("\n") and not result.endswith("\n"):
        result += "\n"
    return result


# ---------------------------------------------------------------------------
# Command body.
# ---------------------------------------------------------------------------
def _read_text_or_refuse(path: Path, file_ref: str, must_exist: bool) -> Optional[str]:
    if not path.is_file():
        if must_exist:
            raise RecordStepRefusal(
                file_ref,
                "required file not found",
                f"existing file at {file_ref}",
                "file is missing",
                "create or restore the file, then re-run",
            )
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise RecordStepRefusal(
            file_ref,
            "file is not readable UTF-8 text",
            "valid UTF-8 Markdown file",
            f"read/decode error: {exc}",
            "fix the file encoding/permissions, then re-run",
        ) from exc


def _recount_change_line(change: Dict[str, Any]) -> str:
    """One recounted status line for the report: as it was written and as the
    rows give it."""
    written = change["written"] if change["written"] is not None else "no status line"
    return f"Assignment {change['assignment']}: '{written}' -> '{change['status']}'"
