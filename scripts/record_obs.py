#!/usr/bin/env python3
"""
Record Observation CLI Utility.
Zero-dependency utility (pure Python 3.10+ standard library).
Appends standardized, validated observation rows to observations.md
with cross-platform file locking (msvcrt on Windows, fcntl on Unix).

W7.2 leg 1 (packet h-7dd04cb37ce4): every new record carries its
observation id — "[OBS-NNNN]", four digits zero-padded, the trailing token
of the solution cell (the table stays five-column) — issued as 1 + the
maximum over the live file and ALL month archives; duplicate suppression
compares rows WITHOUT the id and burns no id. The one-time backfill of the
existing rows rides "--backfill" (dry-run by default — strictly read-only;
--apply only under the owner's confirmation).
"""

from __future__ import annotations

import argparse
import datetime
import os
from pathlib import Path
import re
import sys
from typing import List, Optional, Set

try:  # shared helpers (ADR #22): package-style import (tests: from
    # scripts.record_obs import ...)
    from scripts._common import _error_envelope, file_lock
    from scripts._privacy import PrivacyRefusal, sanitize_group_or_refuse
except ImportError:  # direct script execution: python scripts/record_obs.py
    from _common import _error_envelope, file_lock
    from _privacy import PrivacyRefusal, sanitize_group_or_refuse

# Unified vocabulary (D8): union of the skill-doc list and the engine list.
# Explicit domain tags already recorded in live knowledge bases stay accepted.
CANONICAL_CATEGORIES: Set[str] = {
    "build",
    "runtime",
    "deps",
    "db",
    "api",
    "test",
    "env",
    "ci",
    "boundaries",
    "orchestration",
    "decommission",
    "incident",
    "init",
    "testing",
    "git",
    "architecture",
}

DEFAULT_OBSERVATIONS_PATH = Path(".agents/project_knowledge/observations.md")


DEFAULT_HEADER = """# Agent Observations Base

Cumulative registry of findings, non-obvious environment quirks, and practical solutions.
Entries are logged strictly via the `record-observation` skill in a concise table format (1 line per fact).

---

| Date | Category | Component / Path | Observation / Issue | Solution / Workaround |
| :--- | :--- | :--- | :--- | :--- |
"""

# W7.2 leg 1 (packet h-7dd04cb37ce4, item 1): the observation id. A record
# carries its id as the TRAILING TOKEN of the solution cell — "[OBS-NNNN]",
# four digits zero-padded (wider only past 9999) — so the table stays
# five-column and every pre-existing exact-span assertion on the date,
# category, path and issue cells keeps holding. Issuance is the
# Step-numbering idiom: 1 + the maximum over the live file and ALL month
# archives of the observations family.
_OBS_ID_RE = re.compile(r"\[OBS-(\d{4,})\]")
# The id as issued: a trailing token before the closing pipe, with the
# whitespace that separates it from the solution text. Stripping exactly
# this shape compares rows WITHOUT the id (duplicate suppression) and
# leaves any id-like text elsewhere in a row alone.
_OBS_ID_TRAILING_RE = re.compile(r"\s*\[OBS-\d{4,}\](?=\s*\|)")
_OBS_ARCHIVE_GLOB = "observations_*.md"
# A data row: a line whose first cell is an ISO date (the compactor's own
# row shape — header and separator lines never match).
_DATA_ROW_RE = re.compile(r"^\|\s*\d{4}-\d{2}-\d{2}\s*\|")


def _archive_files(obs_path: Path) -> List[Path]:
    """The month archives of the observational family beside the live file,
    in name order (the family glob the compactor's own layout uses)."""
    archive_dir = obs_path.parent / "archive"
    if not archive_dir.is_dir():
        return []
    return sorted(archive_dir.glob(_OBS_ARCHIVE_GLOB))


def _next_obs_id(live_content: str, obs_path: Path) -> int:
    """1 + the maximum id over the live content and ALL month archives.
    Malformed ids (wrong width, wrong case, non-numeric) are ignored; an
    unreadable archive REFUSES the issuance instead of risking a collision.
    """
    ids = [int(match) for match in _OBS_ID_RE.findall(live_content)]
    for archive in _archive_files(obs_path):
        try:
            text = archive.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise ValueError(
                f"Cannot read the observation archive {archive}: {exc}"
            ) from exc
        ids.extend(int(match) for match in _OBS_ID_RE.findall(text))
    return max(ids) + 1 if ids else 1


def normalize_category(category: str) -> str:
    """Strip whitespace and brackets to extract inner category name."""
    cleaned = category.strip()
    if cleaned.startswith("[") and cleaned.endswith("]"):
        cleaned = cleaned[1:-1].strip()
    return cleaned.lower()


def escape_pipes(text: str) -> str:
    r"""Escapes raw unescaped pipes ('|' -> '\|') and replaces newlines with spaces."""
    cleaned = text.replace("\r", " ").replace("\n", " ").strip()
    # Replace unescaped pipe | preceded by anything other than backslash
    return re.sub(r"(?<!\\)\|", r"\|", cleaned)


def format_row(
    date_str: str,
    category: str,
    path: str,
    issue: str,
    solution: str,
    pin: bool = False,
    actor_id: Optional[str] = None,
    obs_id: Optional[int] = None,
) -> str:
    """Formats a single Markdown table row for observations.md. When obs_id
    is given, the record's [OBS-NNNN] id (four digits, zero-padded) rides as
    the trailing token of the solution cell — the table stays five-column."""
    norm_cat = normalize_category(category)
    if norm_cat not in CANONICAL_CATEGORIES:
        allowed = ", ".join(f"[{c}]" for c in sorted(CANONICAL_CATEGORIES))
        raise ValueError(
            f"Invalid category '{category}'. Must be one of canonical categories: {allowed}"
        )

    cat_tag = f"[{norm_cat}][pin]" if pin else f"[{norm_cat}]"
    clean_path = escape_pipes(path)
    clean_issue = escape_pipes(issue)
    clean_solution = escape_pipes(solution)

    if actor_id:
        clean_issue = f"[actor={actor_id.strip()}] {clean_issue}"

    solution_cell = clean_solution
    if obs_id is not None:
        solution_cell = f"{solution_cell} [OBS-{obs_id:04d}]".strip()

    return f"| {date_str} | {cat_tag} | {clean_path} | {clean_issue} | {solution_cell} |"


def _insert_row_into_table(content: str, row: str) -> str:
    """
    Insert a data row INSIDE the observations table — directly after its last
    data row and strictly before any subsequent text (audit §9: rows appended
    past trailing sections/NOTEs fall outside the table and become invisible
    to the compactor). When no canonical table exists, the header is created.
    """
    lines = content.splitlines()
    sep_idx = None
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("|") and re.match(r"^\|\s*:?-+", stripped):
            sep_idx = idx
            break

    if sep_idx is None:
        return DEFAULT_HEADER + row + "\n"

    # Find the end of the contiguous table region (blank line followed by a
    # table row is treated as part of the table, mirroring the compactor).
    end = sep_idx + 1
    idx = sep_idx + 1
    while idx < len(lines):
        stripped = lines[idx].strip()
        if stripped.startswith("|"):
            end = idx + 1
            idx += 1
        elif stripped == "" and idx + 1 < len(lines) and lines[idx + 1].strip().startswith("|"):
            idx += 1
        else:
            break

    new_lines = lines[:end] + [row] + lines[end:]
    return "\n".join(new_lines).rstrip() + "\n"


def _atomic_write_text(path: Path, text: str) -> None:
    """Write text via temp file + atomic replace (audit §9: crash-safe)."""
    import tempfile as _tempfile

    fd, tmp_name = _tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as tmp_file:
            tmp_file.write(text)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def record_observation(
    category: str,
    path: str,
    issue: str,
    solution: str,
    pin: bool = False,
    obs_file: Path = DEFAULT_OBSERVATIONS_PATH,
    date_str: Optional[str] = None,
    actor_id: Optional[str] = None,
) -> str:
    """
    Validates, formats, and atomically inserts an observation row into the
    obs_file table under a cross-platform file lock.

    Documented duplicate suppression (audit §9): recording the exact same
    event (same date, category, path, issue, solution, pin) is a no-op — the
    identical row is returned without duplicating the entry. Distinct
    incidents are never merged. W7.2 (packet h-7dd04cb37ce4): the comparison
    strips the trailing [OBS-NNNN] id from both sides, and the id is issued
    (1 + the maximum over the live file and ALL month archives) only on the
    write path — a suppressed resubmission returns the existing row, id
    included, and burns no id.
    Returns the table row (inserted, or already present with its id).

    Privacy gate (Assignment 13 P3; group form from packet h-f33867db1673,
    WS2): path/issue/solution pass through
    scripts/_privacy.sanitize_group_or_refuse BEFORE any write against ONE
    shared alias table — a BLOCK-severity secret raises PrivacyRefusal and
    the slice stays byte-identical; machine paths and identifiers redact
    with the technical content preserved, the same object keeps one
    designation across the three fields, and distinct objects keep distinct
    designations.
    """
    # One shared alias table for the whole record (packet h-f33867db1673,
    # WS2): the three fields sanitize in ONE group call — the same object
    # keeps one designation across fields, distinct objects keep distinct
    # designations, and the ledger's exact-duplicate suppression then merges
    # only true resubmissions, never two different incidents.
    path, issue, solution = sanitize_group_or_refuse(
        [path, issue, solution],
        contexts=[
            "record_obs --path", "record_obs --issue", "record_obs --solution",
        ],
    )

    target_date = date_str or datetime.date.today().isoformat()
    try:
        datetime.date.fromisoformat(target_date)
    except (ValueError, TypeError) as exc:
        raise ValueError(
            f"Invalid date format '{target_date}'. Expected ISO format 'YYYY-MM-DD'."
        ) from exc

    # The comparison row carries NO id yet: duplicate suppression compares
    # rows WITHOUT the id (W7.2), and the id is issued only when the write
    # path is reached — a suppressed resubmission burns no id.
    bare_row = format_row(
        date_str=target_date,
        category=category,
        path=path,
        issue=issue,
        solution=solution,
        pin=pin,
        actor_id=actor_id,
    )
    bare_cmp = _OBS_ID_TRAILING_RE.sub("", bare_row)

    obs_path = Path(obs_file)
    obs_path.parent.mkdir(parents=True, exist_ok=True)

    # Use a lock file adjacent to the observations file
    lock_path = obs_path.with_name(f"{obs_path.name}.lock")

    with file_lock(lock_path, blocking=True):
        if not obs_path.exists() or obs_path.stat().st_size == 0:
            row = format_row(
                date_str=target_date, category=category, path=path,
                issue=issue, solution=solution, pin=pin, actor_id=actor_id,
                obs_id=_next_obs_id("", obs_path),
            )
            _atomic_write_text(obs_path, DEFAULT_HEADER + row + "\n")
        else:
            existing_content = obs_path.read_text(encoding="utf-8")
            # Exact-duplicate suppression: the identical event already
            # recorded — compared WITHOUT the id (the trailing [OBS-NNNN]
            # token is stripped from both sides), so a resubmission returns
            # the existing row (id included) and burns no id.
            for existing_line in existing_content.splitlines():
                if _OBS_ID_TRAILING_RE.sub(
                    "", existing_line.strip()
                ) == bare_cmp:
                    return existing_line.strip()
            row = format_row(
                date_str=target_date, category=category, path=path,
                issue=issue, solution=solution, pin=pin, actor_id=actor_id,
                obs_id=_next_obs_id(existing_content, obs_path),
            )
            updated_content = _insert_row_into_table(existing_content, row)
            _atomic_write_text(obs_path, updated_content)

    return row


def _backfill_plan(obs_path: Path):
    """The deterministic backfill plan (W7.2 leg 1, packet h-7dd04cb37ce4,
    item 2).

    Ordering rule: files in order [archive observations_*.md by name, then
    the live file]; within a file, the data rows (lines matching
    "| YYYY-MM-DD |") by (record date, then position in file); rows already
    carrying a trailing [OBS-NNNN] id keep it and are never re-assigned.

    Returns (per_file, current_next, next_after): per_file is a list of
    (path, data_rows, ided_rows, assigned) where assigned lists
    (line_index, id_number) in assignment order; current_next is the id a
    new record would take right now (1 + the max over every source);
    next_after is that number once the plan is applied."""
    live_text = obs_path.read_text(encoding="utf-8")
    current_next = _next_obs_id(live_text, obs_path)
    files = _archive_files(obs_path) + [obs_path]
    per_file = []
    next_id = current_next
    for path in files:
        text = live_text if path == obs_path else path.read_text(
            encoding="utf-8")
        data: List[tuple] = []
        assignable: List[tuple] = []
        for index, line in enumerate(text.splitlines()):
            if not _DATA_ROW_RE.match(line.strip()):
                continue
            date = line.strip().split("|")[1].strip()
            data.append((index, date))
            if not _OBS_ID_TRAILING_RE.search(line):
                assignable.append((index, date))
        assignable.sort(key=lambda item: (item[1], item[0]))
        assigned = []
        for index, _date in assignable:
            assigned.append((index, next_id))
            next_id += 1
        per_file.append((path, len(data), len(data) - len(assigned), assigned))
    return per_file, current_next, next_id


def _run_backfill(obs_path: Path, apply: bool) -> int:
    """Plan, report and (under --apply) write the backfill. The dry-run is
    strictly read-only — no lock is taken and nothing is written. The apply
    mode writes ONLY under the live file's lock (the same lock the record
    path takes, which also excludes the compactor's rotation) — and the
    caller holds that lock: this function never acquires it a second time
    (the W6 double-acquisition lesson — a self-deadlock waits out the
    deadline and refuses)."""
    try:
        per_file, current_next, next_after = _backfill_plan(obs_path)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        print(f"[ERROR] Backfill: cannot plan — {exc}; nothing was written",
              file=sys.stderr)
        return 1

    total_rows = sum(rows for _p, rows, _i, _a in per_file)
    total_assigned = sum(len(a) for _p, _r, _i, a in per_file)
    files_touched = sum(1 for _p, _r, _i, a in per_file if a)
    if apply:
        print("[OK] Backfill apply — assigning the observation ids")
    else:
        print("[OK] Backfill dry-run — read-only (no lock taken, "
              "nothing written)")
    print(f"Ordering rule: files [archive {_OBS_ARCHIVE_GLOB} by name, then "
          "the live file]; within a file, data rows by (record date, then "
          "position); a data row is a line matching '| YYYY-MM-DD |'; rows "
          "already carrying an [OBS-NNNN] id keep it")
    for path, rows, ided, assigned in per_file:
        if assigned:
            print(f"{path}: {rows} data row(s), {ided} already ided, "
                  f"{len(assigned)} without id -> first id "
                  f"OBS-{assigned[0][1]:04d}, last id "
                  f"OBS-{assigned[-1][1]:04d}")
        else:
            print(f"{path}: {rows} data row(s), {ided} already ided, "
                  "0 without id -> nothing to assign")
    print(f"total: {total_rows} data row(s) in {len(per_file)} file(s), "
          f"{total_assigned} without id")
    print(f"next new record: OBS-{current_next:04d} now, "
          f"OBS-{next_after:04d} after apply")

    if not apply:
        return 0
    if total_assigned:
        # the caller (_cmd_backfill's apply path) holds the live file's
        # lock; every write happens under it — one acquisition, never two
        for path, _rows, _ided, assigned in per_file:
            if not assigned:
                continue
            lines = path.read_text(encoding="utf-8").splitlines()
            for index, id_number in assigned:
                line = lines[index].rstrip()
                cut = line.rfind("|")
                lines[index] = (
                    line[:cut].rstrip() + f" [OBS-{id_number:04d}] |"
                )
            _atomic_write_text(path, "\n".join(lines) + "\n")
        print(f"[OK] Backfill applied: {total_assigned} id(s) assigned "
              f"across {files_touched} file(s)")
    else:
        print("[OK] Backfill applied: nothing to assign — every row "
              "already carries an id")
    return 0


def _cmd_backfill(argv: List[str]) -> int:
    """The one-time backfill of the observation ids (W7.2 leg 1, packet
    item 2): a command with a dry-run (the default — strictly read-only)
    and an apply mode (--apply — under the owner's confirmation only; the
    live apply waits for a second packet)."""
    parser = argparse.ArgumentParser(
        prog="record_obs.py --backfill",
        description="One-time backfill of the [OBS-NNNN] observation ids: "
                    "dry-run by default (strictly read-only), --apply to "
                    "write (owner confirmation required).",
    )
    parser.add_argument("--backfill", action="store_true",
                        help=argparse.SUPPRESS)  # mode marker
    parser.add_argument("--obs-file", default=str(DEFAULT_OBSERVATIONS_PATH),
                        help="Path to the live observations.md")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true",
                      help="Plan only, write nothing (the default)")
    mode.add_argument("--apply", action="store_true",
                      help="Assign the ids and write — under the owner's "
                           "confirmation only, never without the second "
                           "packet")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1

    obs_path = Path(args.obs_file)
    if not obs_path.is_file():
        print(f"[ERROR] Backfill: the live observations file {obs_path} "
              "does not exist — nothing was written", file=sys.stderr)
        return 1
    if args.apply:
        lock_path = obs_path.with_name(f"{obs_path.name}.lock")
        with file_lock(lock_path, blocking=True):
            return _run_backfill(obs_path, apply=True)
    return _run_backfill(obs_path, apply=False)


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint for recording observations."""
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if "--backfill" in raw_argv:
        # W7.2 leg 1 (packet h-7dd04cb37ce4, item 2): the one-time backfill
        # is its own mode with its own parser — the record path's required
        # flags do not apply to it.
        return _cmd_backfill(raw_argv)
    parser = argparse.ArgumentParser(
        description="Append a standardized observation row to observations.md with category validation and file locking."
    )
    parser.add_argument(
        "--category",
        required=True,
        help="Category of the observation (e.g. runtime, boundaries, ci, etc.)",
    )
    parser.add_argument(
        "--path",
        required=True,
        help="Component or file path where observation occurred",
    )
    parser.add_argument(
        "--issue",
        required=True,
        help="Observation or issue summary",
    )
    parser.add_argument(
        "--solution",
        required=True,
        help="Workaround or solution summary",
    )
    parser.add_argument(
        "--pin",
        action="store_true",
        help="Pin observation with [pin] tag to protect from compaction",
    )
    parser.add_argument(
        "--obs-file",
        default=str(DEFAULT_OBSERVATIONS_PATH),
        help="Path to observations.md markdown file",
    )
    parser.add_argument(
        "--date",
        default=None,
        help="Custom ISO date (YYYY-MM-DD), default is current local date",
    )
    parser.add_argument(
        "--actor-id",
        default=None,
        help="Qualified actor identifier (e.g. project::harness::installation::role) for action attribution",
    )

    try:
        args = parser.parse_args(raw_argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 1

    try:
        appended_row = record_observation(
            category=args.category,
            path=args.path,
            issue=args.issue,
            solution=args.solution,
            pin=args.pin,
            obs_file=Path(args.obs_file),
            date_str=args.date,
            actor_id=args.actor_id,
        )
        print(f"[OK] Recorded observation: {appended_row}")
        return 0
    except ValueError as e:
        message = str(e)
        if message.startswith("Invalid category"):
            envelope = _error_envelope(
                "INVALID_CATEGORY",
                str(Path(args.obs_file)),
                "observation category is not canonical",
                f"one of the canonical categories: "
                f"{sorted(CANONICAL_CATEGORIES)}",
                f"refused category: '{args.category}'",
                "re-run with a canonical --category value (see the list in "
                "the envelope; new domains must be canonized first)",
            )
        else:
            envelope = _error_envelope(
                "INTAKE_REJECTED",
                str(Path(args.obs_file)),
                "observation intake failed validation",
                "a fully valid observation row (category, date, texts)",
                message,
                "fix the flagged field per the validation message below "
                "and re-run",
            )
        print(envelope, file=sys.stderr)
        print(f"[ERROR] Validation failed: {e}", file=sys.stderr)
        return 1
    except PrivacyRefusal as e:
        # The safe message carries the context label and the category names,
        # never a matched value; the slice was never written.
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"[ERROR] Failed to record observation: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
