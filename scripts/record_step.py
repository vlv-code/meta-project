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

Exit codes: 0 ok; 2 refusal; 1 unexpected error.
"""

from __future__ import annotations

import argparse
import datetime
import json
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

try:  # shared helpers (ADR #22): package-style import (tests: from
    # scripts.record_step import ...)
    from scripts._common import _error_envelope
    from scripts.record_obs import _atomic_write_text, file_lock
    from scripts.triage_incident import _STEP_STAMP_RE, _TOP_TASK_RE
    from scripts.verify_identity import (
        evaluate_actor_admission,
        load_registry,
        validate_identity_registry,
    )
except ImportError:  # direct script execution: python scripts/record_step.py
    from _common import _error_envelope
    from record_obs import _atomic_write_text, file_lock
    from triage_incident import _STEP_STAMP_RE, _TOP_TASK_RE
    from verify_identity import (
        evaluate_actor_admission,
        load_registry,
        validate_identity_registry,
    )

DEFAULT_TASKS_REL = Path(".agents/project_knowledge/tasks.md")
DEFAULT_ARCHIVE_REL = Path(".agents/project_knowledge/archive/tasks_archive.md")
DEFAULT_REGISTRY_REL = Path(".agents/meta-project.json")

# Canonical forward-slash refs used in refusal envelopes.
TASKS_REF = str(DEFAULT_TASKS_REL)
ARCHIVE_REF = str(DEFAULT_ARCHIVE_REL)
REGISTRY_REF = str(DEFAULT_REGISTRY_REL)

TASKS_SECTION_HEADING = "## Execution Plan and Checklist"
TELEMETRY_HEADING_RE = re.compile(r"^#{1,6}\s+.*Telemetry")
HEADING_RE = re.compile(r"^#{1,6}\s")
STEP_NUM_RE = re.compile(r"Step (\d+)")
TITLE_STEP_PREFIX_RE = re.compile(r"^Step\s+(\d+)\s*:?\s*(.*)$")
AT_STAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")

CHECKPOINT_KEYS = ("goal", "decided", "done", "open", "next")
REFUSED_CODE = "RECORD_STEP_REFUSED"
# In-flight -> closed, whatever the spacing between '-', '[' and the status.
STATUS_FLIP_RE = re.compile(r"^(-\s*\[)>(\])")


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


def next_step_number(tasks_text: str, archive_text: Optional[str]) -> int:
    """1 + the maximum `Step <number>` found in the live tasks text AND the
    archive text (when present); 1 when no numbered step exists."""
    numbers = [int(m.group(1)) for m in STEP_NUM_RE.finditer(tasks_text or "")]
    if archive_text:
        numbers.extend(int(m.group(1)) for m in STEP_NUM_RE.finditer(archive_text))
    return (max(numbers) + 1) if numbers else 1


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
    """Local `YYYY-MM-DD HH:MM` stamp; --at overrides (deterministic tests)."""
    if at is None:
        return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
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


def _run_command(args: argparse.Namespace) -> int:
    mode = "open" if args.open else "done" if args.done else "close"
    actor_id = args.actor_id.strip()

    # -- 1. Pure input validation (no filesystem access yet). ---------------
    # The title names a NEW row, so --close (an existing row) does not need it.
    title = _validate_text(args.title, "title", TASKS_REF, required=(mode != "close"), forbid_pipes=False)
    summary = None
    result = None
    if mode in ("done", "close"):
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
    _, binding, _, _ = _resolve_identity(repo_root, actor_id)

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
    if mode == "close":
        step = args.close
    elif args.step is not None:
        step = args.step
    else:
        step = next_step_number(tasks_text, archive_text)
    if mode in ("open", "done"):
        title = reconcile_title_step(title, step)
    status = ">" if mode == "open" else "x"
    task_row = build_task_row(status, actor_id, stamp, step, title)

    checkpoint_lines: Optional[List[str]] = None
    telemetry_row: Optional[str] = None
    new_profile_text: Optional[str] = None

    if mode in ("open", "done"):
        # New row: inside the Execution Plan section only.
        # split("\n"), not splitlines(): \x0c, \u2028 and the like inside a
        # line must survive the round trip as they are.
        insert_idx = find_insert_index(tasks_text.split("\n"))
        if mode == "open":
            checkpoint_lines = build_checkpoint_lines(
                goal, decided, done_list, open_list, next_text
            )
            inserted = [task_row, *checkpoint_lines]
        else:
            inserted = [task_row]
        new_tasks_text = _insert_lines(tasks_text, insert_idx, inserted)
        if mode == "done":
            profile_lines = profile_text.split("\n")
            _, _, append_idx = find_telemetry_append_index(profile_lines, profile_ref)
            telemetry_row = build_telemetry_row(stamp[:10], actor_id, summary, result)
            new_profile_text = _insert_lines(profile_text, append_idx, [telemetry_row])
    else:  # close: flip the own in-flight row, never insert a new one.
        lines = tasks_text.split("\n")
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
        joined = "\n".join(flipped)
        if tasks_text.endswith("\n") and not joined.endswith("\n"):
            joined += "\n"
        new_tasks_text = joined
        telemetry_row = build_telemetry_row(stamp[:10], actor_id, summary, result)
        new_profile_text = _insert_lines(profile_text, append_idx, [telemetry_row])

    payload = {
        "ok": True,
        "mode": mode,
        "step": step,
        "actor_id": actor_id,
        "tasks_file": str(tasks_path),
        "profile_file": str(profile_path) if telemetry_row is not None else None,
        "task_row": task_row,
        "checkpoint": checkpoint_lines,
        "telemetry_row": telemetry_row,
    }

    # -- 4. Dry run: print rows and target paths, zero writes, no locks. ----
    if args.dry_run:
        if args.json:
            print(json.dumps(payload, ensure_ascii=False))
        else:
            print("[DRY-RUN] no files written")
            print(f"tasks_file: {tasks_path}")
            print(f"task_row: {task_row}")
            for line in checkpoint_lines or []:
                print(f"checkpoint_line: {line}")
            if telemetry_row is not None:
                print(f"profile_file: {profile_path}")
                print(f"telemetry_row: {telemetry_row}")
        return 0

    # -- 5. Atomic writes under the file lock: tasks.md first, then profile.
    original_tasks_text = tasks_text
    lock_path = tasks_path.with_name(f"{tasks_path.name}.lock")
    with file_lock(lock_path, blocking=True, cleanup=True):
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
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        line = f"[OK] Step {step} recorded ({mode}) in {tasks_path}"
        if telemetry_row is not None:
            line += f"; telemetry row in {profile_path}"
        print(line)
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
    parser.add_argument(
        "--title",
        default=None,
        help=(
            "Step title, required for --open/--done (a leading 'Step <M>:' must "
            "match the resolved step); optional and unused for --close"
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
        "--summary", default=None, help="Telemetry summary cell (required for --done/--close)"
    )
    parser.add_argument(
        "--result", default=None, help="Telemetry result cell (default: DONE)"
    )
    parser.add_argument(
        "--step",
        type=int,
        default=None,
        help="Explicit step number (default: 1 + max step in tasks.md and the archive)",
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
    except Exception as exc:
        print(f"[ERROR] Unexpected record_step failure: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
