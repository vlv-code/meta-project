#!/usr/bin/env python3
"""A25 (packet h-325fca616bd6): the read-only matrix assembler - the pilot's
selection engine for the R-block store (skills/relay-handoff/references/matrix/).

It selects blocks by role / situation / phase, resolves ``requires``
transitively (an unknown id or a cycle is refused fail-closed, never
partially assembled), and PRINTS the assembled text plus a provenance list
(block id -> source lines). It never writes: no prompt, guide, template or
store file is touched - stdout carries the assembly, stderr the refusal, the
repo's CLI idiom. Zero dependencies (stdlib only); Python 3.10+.

The blocks hold references, not copies: every block carries its owner, its
revision and its sources, and exceptions and prohibitions travel with their
conditions inside the block text (roadmap 12.2). The assembly is additive -
the full-reading path and the canonical sources are untouched, so rollback
is free by construction.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_STORE_REL = (
    "skills/relay-handoff/references/matrix/dispatcher-loop.blocks.json"
)
REQUIRED_STR_KEYS = ("id", "phase", "text", "owner")


class MatrixUnreadable(RuntimeError):
    """The store is missing, malformed or carries an invalid block."""


class MatrixRefused(RuntimeError):
    """The selection cannot be resolved: an unknown requires id or a cycle."""


def _refuse(kind: str, message: str) -> int:
    print(f"[{kind}] {message}", file=sys.stderr)
    return 1 if kind == "MATRIX_UNREADABLE" else 2


def _as_source(raw: Any, where: str) -> Dict[str, Any]:
    """One provenance entry: a bare repo-relative path, or a
    {"path": ..., "lines": ...} object. Lines stay None when the source is
    cited as a whole."""
    if isinstance(raw, str):
        return {"path": raw, "lines": None}
    if isinstance(raw, dict) and isinstance(raw.get("path"), str):
        lines = raw.get("lines")
        if lines is not None and not isinstance(lines, str):
            raise MatrixUnreadable(f"{where}: sources lines must be a string")
        return {"path": raw["path"], "lines": lines}
    raise MatrixUnreadable(f"{where}: a source must be a path string or a path object")


def _validate_block(raw: Any, index: int) -> Dict[str, Any]:
    where = f"block {index}"
    if not isinstance(raw, dict):
        raise MatrixUnreadable(f"{where}: not an object")
    for key in REQUIRED_STR_KEYS:
        value = raw.get(key)
        if not isinstance(value, str) or not value:
            raise MatrixUnreadable(f"{where}: missing or empty '{key}'")
    where = f"block {raw['id']}"
    revision = raw.get("revision", 1)
    if not isinstance(revision, int) or isinstance(revision, bool) or revision < 1:
        raise MatrixUnreadable(f"{where}: revision must be a positive integer")
    applies = raw.get("applies_to") or {}
    if not isinstance(applies, dict):
        raise MatrixUnreadable(f"{where}: applies_to must be an object")
    applies_to: Dict[str, List[str]] = {}
    for dimension in ("roles", "situations"):
        values = applies.get(dimension) or []
        if not isinstance(values, list) or any(
            not isinstance(v, str) for v in values
        ):
            raise MatrixUnreadable(
                f"{where}: applies_to.{dimension} must be a list of strings"
            )
        applies_to[dimension] = list(values)
    requires = raw.get("requires") or []
    if not isinstance(requires, list) or any(
        not isinstance(v, str) for v in requires
    ):
        raise MatrixUnreadable(f"{where}: requires must be a list of strings")
    raw_sources = raw.get("sources")
    if not isinstance(raw_sources, list):
        raise MatrixUnreadable(f"{where}: sources must be a list")
    sources = [_as_source(s, where) for s in raw_sources]
    return {
        "id": raw["id"],
        "revision": revision,
        "phase": raw["phase"],
        "applies_to": applies_to,
        "requires": list(requires),
        "text": raw["text"],
        "sources": sources,
        "owner": raw["owner"],
    }


def _load_store(store_path: Path) -> Dict[str, Any]:
    try:
        raw_text = store_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise MatrixUnreadable(f"cannot read the store {store_path}: {exc}") from exc
    try:
        raw = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise MatrixUnreadable(f"the store is not valid JSON: {exc}") from exc
    if not isinstance(raw, dict) or not isinstance(raw.get("blocks"), list):
        raise MatrixUnreadable("the store must be an object with a 'blocks' list")
    blocks: List[Dict[str, Any]] = []
    seen: Dict[str, int] = {}
    for index, item in enumerate(raw["blocks"]):
        block = _validate_block(item, index)
        if block["id"] in seen:
            raise MatrixUnreadable(
                f"duplicate block id {block['id']} (blocks {seen[block['id']]} and {index})"
            )
        seen[block["id"]] = index
        blocks.append(block)
    return {
        "store": raw.get("store") if isinstance(raw.get("store"), str) else store_path.stem,
        "blocks": blocks,
    }


def _select(blocks: List[Dict[str, Any]], role: Optional[str],
            situation: Optional[str], phase: Optional[str]) -> List[str]:
    """The filter: a block rides in when every declared dimension either is
    empty (universal) or names what was asked. No filter = every block."""
    selected: List[str] = []
    for block in blocks:
        if role is not None:
            roles = block["applies_to"]["roles"]
            if roles and role not in roles:
                continue
        if situation is not None:
            situations = block["applies_to"]["situations"]
            if situations and situation not in situations:
                continue
        if phase is not None and block["phase"] != phase:
            continue
        selected.append(block["id"])
    return selected


def _closure(selected: List[str],
             by_id: Dict[str, Dict[str, Any]]) -> List[str]:
    """The requires closure: every block a selected one needs rides in even
    when no filter names it. An unknown id or a cycle refuses the whole
    assembly - a partial matrix silently missing a required rule is exactly
    the failure the pilot must never produce. The result is in id order
    (the document order the ids encode)."""
    order: List[str] = []
    done: set = set()
    visiting: List[str] = []

    def visit(block_id: str, requirer: Optional[str]) -> None:
        if block_id in done:
            return
        if block_id in visiting:
            cycle = visiting[visiting.index(block_id):] + [block_id]
            raise MatrixRefused(
                f"requires cycle: {' -> '.join(cycle)}"
            )
        block = by_id.get(block_id)
        if block is None:
            raise MatrixRefused(
                f"requires an unknown id: {block_id}"
                + (f" (required by {requirer}; the store has no such block)"
                   if requirer else " (the store has no such block)")
            )
        visiting.append(block_id)
        for required in block["requires"]:
            if required not in by_id:
                raise MatrixRefused(
                    f"requires an unknown id: {required} "
                    f"(required by {block_id}; the store has no such block)"
                )
            visit(required, block_id)
        visiting.pop()
        done.add(block_id)
        order.append(block_id)

    for block_id in selected:
        visit(block_id, None)
    return sorted(order)


def _render(blocks: List[Dict[str, Any]]) -> str:
    parts = []
    for block in blocks:
        parts.append(
            f"[{block['id']}] phase={block['phase']} | owner={block['owner']} "
            f"| rev={block['revision']}\n{block['text']}"
        )
    return "\n\n".join(parts) + "\n"


def _provenance(blocks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [
        {
            "id": block["id"],
            "phase": block["phase"],
            "owner": block["owner"],
            "revision": block["revision"],
            "sources": block["sources"],
        }
        for block in blocks
    ]


def _resolve_store_path(store_arg: Optional[str],
                        repo_root_arg: Optional[str]) -> Path:
    """The store path from the raw --store/--repo-root values (absolute, or
    repo-relative; default DEFAULT_STORE_REL under the repo root)."""
    repo_root = Path(repo_root_arg) if repo_root_arg else Path.cwd()
    if store_arg:
        store_path = Path(store_arg)
        if not store_path.is_absolute():
            store_path = repo_root / store_path
        return store_path
    return repo_root / DEFAULT_STORE_REL


def _preparse_store_locator(argv: List[str]) -> Tuple[Optional[str], Optional[str]]:
    """The raw --store/--repo-root values as given, scanned before argparse
    runs: --help lists the phases the store carries, and the store path is
    what it reads them from. Any accepted spelling; absence is None."""
    store: Optional[str] = None
    repo: Optional[str] = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg.startswith("--store="):
            store = arg.split("=", 1)[1]
        elif arg == "--store" and i + 1 < len(argv):
            store = argv[i + 1]
            i += 1
        elif arg.startswith("--repo-root="):
            repo = arg.split("=", 1)[1]
        elif arg == "--repo-root" and i + 1 < len(argv):
            repo = argv[i + 1]
            i += 1
        i += 1
    return store, repo


def _store_phase_names(store_path: Path) -> List[str]:
    """The phases the store carries, read for the --help discoverability of
    the --phase flag (W2, packet h-bd9bf4300c5e). Tolerant of every failure:
    an unreadable store simply lists nothing, and the flag stays free-form."""
    try:
        raw = json.loads(store_path.read_text(encoding="utf-8"))
        return sorted({
            block["phase"] for block in (raw.get("blocks") or [])
            if isinstance(block, dict) and isinstance(block.get("phase"), str)
        })
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return []


def _utf8_pipes() -> None:
    """Speak UTF-8 on pipes regardless of the locale.

    The store carries Cyrillic and arrow characters, and the test harness
    decodes child output as UTF-8 (tests/test_matrix_assemble._run); a bare
    runner whose pipe locale is cp1252 turned every print of a selection
    into a UnicodeEncodeError (the CI windows leg of 2026-12-19). An
    interactive console keeps its own Unicode path (PEP 528); a stream
    without reconfigure keeps its encoding.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def main(argv: Optional[List[str]] = None) -> int:
    _utf8_pipes()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    pre_store, pre_repo = _preparse_store_locator(raw_argv)
    phases = _store_phase_names(_resolve_store_path(pre_store, pre_repo))
    parser = argparse.ArgumentParser(
        prog="matrix_assemble.py",
        description="Read-only matrix assembler: select R-blocks by role/"
                    "situation/phase, resolve requires, print the assembly "
                    "and its provenance. Never writes.",
    )
    parser.add_argument("--store", default=None,
                        help="Block store JSON (absolute, or relative to the "
                             f"repo root; default {DEFAULT_STORE_REL})")
    parser.add_argument("--repo-root", default=None,
                        help="Repository root path (default: the cwd)")
    parser.add_argument("--role", default=None,
                        help="Select the blocks that apply to this role id")
    parser.add_argument("--situation", default=None,
                        help="Select the blocks that apply to this situation "
                             "(e.g. route, chain, antigravity-carrier)")
    parser.add_argument("--phase", default=None,
                        help="Select the blocks of this phase only"
                        + (f" (store phases: {', '.join(phases)})"
                           if phases else ""))
    parser.add_argument("--json", action="store_true",
                        help="Emit the assembly, selection and provenance as "
                             "one JSON object")
    args = parser.parse_args(argv)

    store_path = _resolve_store_path(args.store, args.repo_root)

    try:
        store = _load_store(store_path)
        by_id = {block["id"]: block for block in store["blocks"]}
        selected = _select(store["blocks"], args.role, args.situation, args.phase)
        order = _closure(selected, by_id)
        blocks = [by_id[block_id] for block_id in order]
    except MatrixUnreadable as exc:
        return _refuse("MATRIX_UNREADABLE", str(exc))
    except MatrixRefused as exc:
        return _refuse("MATRIX_REFUSED", str(exc))

    if args.json:
        print(json.dumps({
            "store": store["store"],
            "selected": order,
            "text": _render(blocks),
            "provenance": _provenance(blocks),
        }, ensure_ascii=False, indent=2))
        return 0

    print(_render(blocks), end="")
    print("--- PROVENANCE ---")
    for entry in _provenance(blocks):
        for source in entry["sources"]:
            span = f":{source['lines']}" if source["lines"] else ""
            print(f"[{entry['id']}] <- {source['path']}{span}")
    return 0


if __name__ == "__main__":
    sys.exit(main())