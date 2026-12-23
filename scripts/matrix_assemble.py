#!/usr/bin/env python3
"""A25 (packet h-325fca616bd6): the read-only matrix assembler - the pilot's
selection engine for the R-block store (skills/relay-handoff/references/matrix/).

It selects blocks by role / situation / phase, resolves ``requires``
transitively (an unknown id or a cycle is refused fail-closed, never
partially assembled), and PRINTS the assembled text plus a provenance list
(block id -> source lines). The assembly path never writes: no prompt,
guide, template or store file is touched - stdout carries the assembly,
stderr the refusal, the repo's CLI idiom. W7.1 adds the citation resolver:
``--check`` is the read-only freshness lock over every cited fragment
(FRESH / MOVED / AMBIGUOUS / GONE / UNBOUND / OUT_OF_RANGE), and
``--bind`` / ``--rebind`` are the only two writers - they touch the store
alone, atomically (a temp file beside it, then the replace), and never any
cited document. Zero dependencies (stdlib only); Python 3.10+.

W7.2 leg 1 (packet h-7dd04cb37ce4) adds the ID-citation mode: a part of
the form ``OBS-NNNN`` (bare, inside the comma-separated lines list) cites
an observation record BY ID - the check resolves it to its row (the cited
file first, then the month-archive family in name order) and classifies
the resolved row under the same fingerprint normalization; an id in no
observational source fails loud and named (``ID_UNKNOWN``), a collision
fails ``ID_AMBIGUOUS``, and relocation is inherent for ids (a row the
compaction rotated into an archive still resolves and stays ``FRESH``).

W7.3 leg 1 (packet h-0493f3caca5b) adds the anchor grammar: a part is a
line range, an id, a document section anchor ``SEC-<slug>`` (the heading
text normalized; the fingerprint covers the section), or a code/test
symbol anchor ``SYM-<dotted name>`` (stdlib ast; the span starts at the
first decorator line and runs through end_lineno) - each anchor kind
carrying the optional ``@L<n>`` navigation hint, which never classifies:
a stale hint never reddens a wave. Unknown sections and symbols fail
loud and named (``SEC_UNKNOWN`` / ``SYM_UNKNOWN``), duplicates fail
``SEC_AMBIGUOUS`` / ``SYM_AMBIGUOUS``. No schema bump: the forms live
inside the opaque part strings.

The blocks hold references, not copies: every block carries its owner, its
revision and its sources, and exceptions and prohibitions travel with their
conditions inside the block text (roadmap 12.2). The assembly is additive -
the full-reading path and the canonical sources are untouched, so rollback
is free by construction.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_STORE_REL = (
    "skills/relay-handoff/references/matrix/dispatcher-loop.blocks.json"
)
REQUIRED_STR_KEYS = ("id", "phase", "text", "owner")
# W7.1 (packet h-9b3fdc5a213c): the citation resolver. The fingerprint hex
# alphabet and the archive-family search root of the --check classifier.
_FP_HEX = frozenset("0123456789abcdefABCDEF")
ARCHIVE_ROOT_REL = ".agents/project_knowledge/"
SUMMARY_CLASSES = ("FRESH", "MOVED", "AMBIGUOUS", "GONE", "UNBOUND",
                   "OUT_OF_RANGE")
GONE_REMEDY = (
    # OBS-0187 re-point (A66 ruling, packet h-fe90f0e0ddde): the review
    # path is the sanctioned GONE writer per the class-to-writer symmetry
    # (UNBOUND->--bind, MOVED->--rebind, GONE->--re-fingerprint); the
    # Leg-2 substance rides forward - the revision STAYS 1 (the schema
    # pin untouched), no bump advice.
    "review the block, then run --re-fingerprint with its mandatory "
    "--reason (the sanctioned GONE writer re-pins the current content "
    "at the cited span), and verify with --check - the revision STAYS "
    "1: the committed schema pin locks every conventions block at "
    "revision 1, so a GONE repair re-pins content, it does not bump "
    "the revision"
)
# W7.2 leg 1 (packet h-7dd04cb37ce4, item 3): the ID-citation mode. A part
# of the form OBS-NNNN (bare, four or more digits) cites an observation
# record by id; the two id classes join the summary ONLY when non-zero, so
# a store without id citations keeps the six-key summary shape W7.1 locked.
_OBS_ID_PART_RE = re.compile(r"^OBS-(\d{4,})$")
_OBS_ARCHIVE_GLOB = "observations_*.md"
# W7.3 leg 1 (packet h-0493f3caca5b): the anchor grammar constants. A slug
# folds the heading text (lowercase; every run of non-alphanumerics to one
# hyphen, trimmed); a dotted symbol name is one level of nesting at most.
_SEC_PART_RE = re.compile(r"^SEC-([a-z0-9]+(?:-[a-z0-9]+)*)$")
_SYM_PART_RE = re.compile(
    r"^SYM-([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)$")
_HINT_RE = re.compile(r"^L(\d+)$")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(\S.*?)\s*$")
_FENCE_MARK_RE = re.compile(r"^(`{3,}|~{3,})")


def _is_full_hex(value: Any) -> bool:
    """One full sha256 hex string (64 characters, any hex case)."""
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(c in _FP_HEX for c in value)
    )


def _parts_of(lines_spec: str) -> List[Tuple[Optional[int], Optional[int]]]:
    """The comma-separated parts of a lines citation as (start, end) pairs
    — a single line n is n-n. An unparseable part is (None, None): the
    check classifies it OUT_OF_RANGE, the writers refuse it, nothing
    crashes on a malformed citation."""
    parts: List[Tuple[Optional[int], Optional[int]]] = []
    for raw in lines_spec.split(","):
        raw = raw.strip()
        try:
            if "-" in raw:
                head, tail = raw.split("-", 1)
                parts.append((int(head), int(tail)))
            else:
                number = int(raw)
                parts.append((number, number))
        except ValueError:
            parts.append((None, None))
    return parts


class MatrixUnreadable(RuntimeError):
    """The store is missing, malformed or carries an invalid block."""


class MatrixRefused(RuntimeError):
    """The selection cannot be resolved: an unknown requires id or a cycle."""


def _refuse(kind: str, message: str) -> int:
    print(f"[{kind}] {message}", file=sys.stderr)
    return 1 if kind == "MATRIX_UNREADABLE" else 2


def _as_source(raw: Any, where: str) -> Dict[str, Any]:
    """One provenance entry: a bare repo-relative path, or a
    {"path": ..., "lines": ..., "fingerprints": [...]} object. Lines stay
    None when the source is cited as a whole. Fingerprints (store schema
    1.1.0, W7.1) carry exactly one full sha256 hex per comma-separated
    part of lines, in order; the loader is fail-closed on a count mismatch,
    a non-hex entry or fingerprints without lines. A lines citation WITHOUT
    fingerprints still loads (schema 1.0.0 backward compatibility) and the
    check classifies its parts UNBOUND."""
    if isinstance(raw, str):
        return {"path": raw, "lines": None, "fingerprints": None}
    if isinstance(raw, dict) and isinstance(raw.get("path"), str):
        lines = raw.get("lines")
        if lines is not None and not isinstance(lines, str):
            raise MatrixUnreadable(f"{where}: sources lines must be a string")
        fingerprints = raw.get("fingerprints")
        if fingerprints is not None:
            if lines is None:
                raise MatrixUnreadable(
                    f"{where}: fingerprints without lines — a whole-file "
                    "citation carries none"
                )
            if not isinstance(fingerprints, list) or not all(
                _is_full_hex(f) for f in fingerprints
            ):
                raise MatrixUnreadable(
                    f"{where}: fingerprints must be a list of full sha256 "
                    "hex strings"
                )
            parts = _parts_of(lines)
            if len(fingerprints) != len(parts):
                raise MatrixUnreadable(
                    f"{where}: fingerprints count {len(fingerprints)} does "
                    f"not match the {len(parts)} part(s) of lines "
                    f"{lines!r}"
                )
        return {"path": raw["path"], "lines": lines,
                "fingerprints": fingerprints}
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


def _parse_raw(raw: Any, store_path: Path) -> Dict[str, Any]:
    """The validation half of the load: a parsed store document in, the
    normalized selection view out. Shared by the assembly reader and the
    two writers, so a store the writers accept is a store the assembly
    reads (one validation, one behaviour)."""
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


def _load_store(store_path: Path) -> Dict[str, Any]:
    try:
        raw_text = store_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise MatrixUnreadable(f"cannot read the store {store_path}: {exc}") from exc
    try:
        raw = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise MatrixUnreadable(f"the store is not valid JSON: {exc}") from exc
    return _parse_raw(raw, store_path)


def _load_raw_store(store_path: Path) -> dict:
    """The RAW store document for the two writers (W7.1): --bind and
    --rebind mutate the document the assembly would read and write it back
    atomically — the raw dict keeps every key and its order, so the store's
    format survives byte for byte apart from the additions."""
    try:
        raw_text = store_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise MatrixUnreadable(f"cannot read the store {store_path}: {exc}") from exc
    try:
        raw = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise MatrixUnreadable(f"the store is not valid JSON: {exc}") from exc
    return raw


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
    # The assembly is unchanged by the resolver (contract 6): the
    # provenance dicts stay exactly as today — path and lines, no
    # fingerprints in the text footer nor in the JSON.
    return [
        {
            "id": block["id"],
            "phase": block["phase"],
            "owner": block["owner"],
            "revision": block["revision"],
            "sources": [
                {k: v for k, v in source.items() if k != "fingerprints"}
                for source in block["sources"]
            ],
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


# ---------------------------------------------------------------------------
# W7.1 (packet h-9b3fdc5a213c): the citation resolver — --check (the
# read-only freshness lock), --bind (the backfill) and --rebind (the pure
# relocations). A citation is only a reference until its fragment is
# fingerprinted: the pending observation rotation proved a range lock keeps
# passing while the cited lines move to another row, a blank line and the
# archive notice. The fingerprint is the contract-2 fragment (LF endings,
# trailing spaces and tabs removed) hashed over its UTF-8 bytes — and a
# composite citation is NEVER compared as one glued fragment: every
# comma-separated part is its own fragment, its own fingerprint.
# ---------------------------------------------------------------------------

def _read_source_text(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _fragment(lines: List[str], start: int, end: int) -> Optional[str]:
    """The fragment of a part (1-based, inclusive): each line with its
    trailing spaces and tabs removed, joined with LF. None when the part
    is outside the text."""
    if start < 1 or end < start or end > len(lines):
        return None
    return "\n".join(line.rstrip(" \t") for line in lines[start - 1:end])


def _fingerprint(fragment: str) -> str:
    return hashlib.sha256(fragment.encode("utf-8")).hexdigest()


def _find_fingerprint(lines: List[str], fp: str, count: int) -> List[Tuple[int, int]]:
    """Every window of `count` lines whose normalized text hashes to the
    STORED fingerprint — the MOVED search inside one file. The search is
    keyed by the fingerprint, never by the text now at the cited place: the
    content moved, and the stored fragment is what must be found (the line
    count of the part is the stored fragment's line count — a relocation
    moves the lines as they are)."""
    hits: List[Tuple[int, int]] = []
    for start in range(1, len(lines) - count + 2):
        window = "\n".join(
            line.rstrip(" \t") for line in lines[start - 1:start - 1 + count]
        )
        if _fingerprint(window) == fp:
            hits.append((start, start + count - 1))
    return hits


def _parse_part(spec: str) -> Tuple[str, Any, Optional[int]]:
    """The W7.3 part grammar. Returns (kind, value, hint): kind is
    "line" (value = the (start, end) pair), "id" (value = the number,
    W7.2), "sec" (value = the slug), "sym" (value = the dotted name), or
    "bad" (value = the spec as written) for anything the grammar does not
    carry — a bad part keeps the W7.1 behaviour: (None, None) from
    _parts_of, OUT_OF_RANGE in the classification, refusal in the writers.
    The @L<n> navigation hint rides the ANCHOR kinds only: a hint on a
    line range, or a malformed @ suffix, is bad (loud)."""
    base, at_sign = spec, None
    if "@" in spec:
        base, _, tail = spec.partition("@")
        hint = _HINT_RE.match(tail)
        if not hint or not base:
            return ("bad", spec, None)
        at_sign = int(hint.group(1))
    match = _OBS_ID_PART_RE.match(base)
    if match:
        return ("id", int(match.group(1)), at_sign)
    match = _SEC_PART_RE.match(base)
    if match:
        return ("sec", match.group(1), at_sign)
    match = _SYM_PART_RE.match(base)
    if match:
        return ("sym", match.group(1), at_sign)
    try:
        if "-" in base:
            head, tail = base.split("-", 1)
            start, end = int(head), int(tail)
        else:
            start = end = int(base)
    except ValueError:
        return ("bad", spec, None)
    if at_sign is not None:
        # a hint on a line range is outside the grammar (the range IS the
        # navigation) — loud, never silently dropped
        return ("bad", spec, None)
    return ("line", (start, end), at_sign)


def _slugify(heading_text: str) -> str:
    """The section identity: the heading text lowercased, every run of
    non-alphanumerics folded to one hyphen, trimmed (an em dash and
    backticks fold like any other punctuation)."""
    return re.sub(r"[^a-z0-9]+", "-", heading_text.lower()).strip("-")


def _document_sections(lines: List[str]) -> List[dict]:
    """The heading sections of a markdown document, in order: each
    {level, lineno, slug, start, end} — the span runs from the heading
    line to the line before the next same-or-higher-level heading, or EOF
    (an H1 section therefore runs to the end of the document). Fenced
    code blocks never carry headings: a heading-like line inside a fence
    is body text."""
    headings: List[dict] = []
    in_fence = False
    fence_mark = ""
    for idx, line in enumerate(lines, 1):
        stripped = line.lstrip()
        fence = _FENCE_MARK_RE.match(stripped)
        if fence:
            mark = fence.group(1)[0]
            if not in_fence:
                in_fence, fence_mark = True, mark
            elif mark == fence_mark:
                in_fence = False
            continue  # a fence line is never a heading
        if in_fence:
            continue
        heading = _HEADING_RE.match(line)
        if heading:
            headings.append({
                "level": len(heading.group(1)), "lineno": idx,
                "slug": _slugify(heading.group(2)),
            })
    for pos, head in enumerate(headings):
        end = len(lines)
        for later in headings[pos + 1:]:
            if later["level"] <= head["level"]:
                end = later["lineno"] - 1
                break
        head["start"] = head["lineno"]
        head["end"] = end
    return headings


def _python_symbols(lines: List[str]) -> Optional[dict]:
    """{dotted name: [(start, end), ...]} for a Python source — the
    top-level defs, classes and their direct methods (one level of
    nesting; deeper nesting is outside the grammar and cites as
    SYM_UNKNOWN). The span of a decorated symbol starts at its FIRST
    DECORATOR line (ast's node.lineno skips decorators on Python 3.8+ —
    verified on 3.14) and runs through end_lineno. Several spans under one
    name are the redefinition the classifier reports ambiguous. None when
    the text does not parse."""
    try:
        tree = ast.parse("\n".join(lines))
    except (SyntaxError, ValueError):
        return None
    symbols: Dict[str, List[Tuple[int, int]]] = {}

    def span_of(node) -> Tuple[int, int]:
        start = node.lineno
        for deco in node.decorator_list:
            start = min(start, deco.lineno)
        return (start, node.end_lineno)

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef)):
            symbols.setdefault(node.name, []).append(span_of(node))
            if isinstance(node, ast.ClassDef):
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef,
                                         ast.AsyncFunctionDef)):
                        dotted = f"{node.name}.{sub.name}"
                        symbols.setdefault(dotted, []).append(span_of(sub))
    return symbols


def _find_id_places(repo_root: Path, cited_rel: str,
                    number: int) -> List[Tuple[str, int]]:
    """Every place carrying [OBS-NNNN] for the cited number: the cited file
    first, then — for a cited path under the knowledge root — the month
    archive family in name order (the W7.1 MOVED-search rule, narrowed to
    the observations glob). The cited file is never double-counted when it
    is itself an archive member. Each place is (repo-relative path, 1-based
    line number)."""
    literal = f"[OBS-{number:04d}]"
    places: List[Tuple[str, int]] = []
    cited = repo_root / cited_rel
    if cited.is_file():
        cited_text = _read_source_text(cited)
        if cited_text is not None:
            for line_no, line in enumerate(cited_text.splitlines(), 1):
                if literal in line:
                    places.append((cited_rel.replace("\\", "/"), line_no))
    cited_norm = cited_rel.replace("\\", "/")
    if cited_norm.startswith(ARCHIVE_ROOT_REL):
        archive_dir = repo_root / ".agents" / "project_knowledge" / "archive"
        if archive_dir.is_dir():
            for md_file in sorted(archive_dir.glob(_OBS_ARCHIVE_GLOB)):
                md_rel = md_file.relative_to(repo_root).as_posix()
                if md_rel == cited_norm:
                    continue  # the cited file was already searched
                md_text = _read_source_text(md_file)
                if md_text is None:
                    continue
                for line_no, line in enumerate(md_text.splitlines(), 1):
                    if literal in line:
                        places.append((md_rel, line_no))
    return places


def _classify_id_part(block_id: str, path_rel: str, spec: str,
                      number: int, fingerprint: Optional[str],
                      repo_root: Path, hint: Optional[int] = None) -> dict:
    """The classification of one ID part: resolve the id to its row(s),
    then classify the resolved row under the W7.1 vocabulary — no place at
    all: ID_UNKNOWN (the loud named failure); several places: ID_AMBIGUOUS
    (the collision); one place: UNBOUND without a fingerprint, FRESH when
    the row hashes to the stored fingerprint (the same normalization over
    the RESOLVED row content), GONE when it does not (the content drifted
    under the id). Relocation is inherent: the place may differ from the
    cited path whenever the compaction rotated the row — still FRESH, with
    the resolved place reported."""
    places = _find_id_places(repo_root, path_rel, number)
    if not places:
        return _check_entry(
            block_id, path_rel, spec, None, None, fingerprint, "ID_UNKNOWN",
            reason=(
                f"no observation source carries the id {spec} (searched the "
                "cited file and the month archive family)"
            ),
            hint=hint,
        )
    if len(places) > 1:
        return _check_entry(
            block_id, path_rel, spec, None, None, fingerprint,
            "ID_AMBIGUOUS",
            places=[{"path": p, "start": n, "end": n} for p, n in places],
            reason=f"{len(places)} places carry the id {spec}",
            hint=hint,
        )
    loc_path, line_no = places[0]
    location = {"path": loc_path, "start": line_no, "end": line_no}
    if fingerprint is None:
        return _check_entry(
            block_id, path_rel, spec, None, None, None, "UNBOUND",
            location=location, reason="no fingerprint for the part",
            hint=hint,
        )
    text = _read_source_text(repo_root / loc_path)
    lines = text.splitlines() if text is not None else []
    row = lines[line_no - 1] if 1 <= line_no <= len(lines) else None
    if row is None:  # defensive: the row vanished between search and read
        return _check_entry(
            block_id, path_rel, spec, None, None, fingerprint, "ID_UNKNOWN",
            location=location,
            reason=(
                f"the resolved row at {_format_loc(location)} vanished"
            ),
            hint=hint,
        )
    if _fingerprint(row.rstrip(" \t")) == fingerprint:
        return _check_entry(
            block_id, path_rel, spec, None, None, fingerprint, "FRESH",
            location=location, hint=hint,
        )
    return _check_entry(
        block_id, path_rel, spec, None, None, fingerprint, "GONE",
        location=location,
        reason="the resolved row no longer hashes to the stored fingerprint",
        hint=hint,
    )


def _classify_section_part(block_id: str, path_rel: str, spec: str,
                           slug: str, fingerprint: Optional[str],
                           repo_root: Path,
                           hint: Optional[int] = None) -> dict:
    """The classification of one section anchor (W7.3, proposal a): the
    heading sections of the cited document — none carries the slug:
    SEC_UNKNOWN (the loud named failure — a reworded heading is a new
    slug); several: SEC_AMBIGUOUS (the duplicate heading); one section:
    UNBOUND / FRESH / GONE under the W7.1 vocabulary over the section's
    normalized fragment (heading line through the line before the next
    same-or-higher-level heading, or EOF). A section anchor cites a
    section OF the cited document — there is no cross-file search; a
    missing cited file stays OUT_OF_RANGE."""
    text = _read_source_text(repo_root / path_rel)
    lines = text.splitlines() if text is not None else None
    if lines is None:
        return _check_entry(
            block_id, path_rel, spec, None, None, fingerprint,
            "OUT_OF_RANGE",
            reason="the source file is missing", hint=hint,
        )
    matches = [s for s in _document_sections(lines) if s["slug"] == slug]
    if not matches:
        return _check_entry(
            block_id, path_rel, spec, None, None, fingerprint,
            "SEC_UNKNOWN",
            reason=(
                f"the cited document carries no heading with the anchor "
                f"{spec} (a reworded heading is a new slug — rebind it)"
            ),
            hint=hint,
        )
    if len(matches) > 1:
        return _check_entry(
            block_id, path_rel, spec, None, None, fingerprint,
            "SEC_AMBIGUOUS",
            places=[{"path": path_rel, "start": s["lineno"],
                     "end": s["lineno"]} for s in matches],
            reason=f"{len(matches)} headings carry the slug {slug}",
            hint=hint,
        )
    head = matches[0]
    location = {"path": path_rel, "start": head["start"],
                "end": head["end"]}
    if fingerprint is None:
        return _check_entry(
            block_id, path_rel, spec, None, None, None, "UNBOUND",
            location=location, reason="no fingerprint for the part",
            hint=hint,
        )
    fragment = _fragment(lines, head["start"], head["end"])
    if fragment is not None and _fingerprint(fragment) == fingerprint:
        return _check_entry(
            block_id, path_rel, spec, None, None, fingerprint, "FRESH",
            location=location, hint=hint,
        )
    return _check_entry(
        block_id, path_rel, spec, None, None, fingerprint, "GONE",
        location=location,
        reason="the section content no longer hashes to the stored "
               "fingerprint",
        hint=hint,
    )


def _classify_symbol_part(block_id: str, path_rel: str, spec: str,
                          name: str, fingerprint: Optional[str],
                          repo_root: Path,
                          hint: Optional[int] = None) -> dict:
    """The classification of one symbol anchor (W7.3, proposal b): the
    ast-collected spans of the dotted name — none: SYM_UNKNOWN (the loud
    named failure — a rename, or a file that does not parse as Python);
    several: SYM_AMBIGUOUS (the redefinition); one span: UNBOUND / FRESH /
    GONE under the W7.1 vocabulary over the span's normalized fragment
    (the first decorator line through end_lineno)."""
    text = _read_source_text(repo_root / path_rel)
    lines = text.splitlines() if text is not None else None
    if lines is None:
        return _check_entry(
            block_id, path_rel, spec, None, None, fingerprint,
            "OUT_OF_RANGE",
            reason="the source file is missing", hint=hint,
        )
    symbols = _python_symbols(lines)
    if symbols is None:
        return _check_entry(
            block_id, path_rel, spec, None, None, fingerprint,
            "SYM_UNKNOWN",
            reason=(
                f"the cited file {path_rel} does not parse as Python — a "
                "symbol anchor needs one"
            ),
            hint=hint,
        )
    spans = symbols.get(name, [])
    if not spans:
        return _check_entry(
            block_id, path_rel, spec, None, None, fingerprint,
            "SYM_UNKNOWN",
            reason=(
                f"the cited file carries no symbol {name} (renamed, or "
                "never there)"
            ),
            hint=hint,
        )
    if len(spans) > 1:
        return _check_entry(
            block_id, path_rel, spec, None, None, fingerprint,
            "SYM_AMBIGUOUS",
            places=[{"path": path_rel, "start": s, "end": e}
                    for s, e in spans],
            reason=f"{len(spans)} places define the symbol {name}",
            hint=hint,
        )
    start, end = spans[0]
    location = {"path": path_rel, "start": start, "end": end}
    if fingerprint is None:
        return _check_entry(
            block_id, path_rel, spec, None, None, None, "UNBOUND",
            location=location, reason="no fingerprint for the part",
            hint=hint,
        )
    fragment = _fragment(lines, start, end)
    if fragment is not None and _fingerprint(fragment) == fingerprint:
        return _check_entry(
            block_id, path_rel, spec, None, None, fingerprint, "FRESH",
            location=location, hint=hint,
        )
    return _check_entry(
        block_id, path_rel, spec, None, None, fingerprint, "GONE",
        location=location,
        reason="the symbol span no longer hashes to the stored fingerprint",
        hint=hint,
    )


def _check_entry(block_id: str, path: str, part: Optional[str],
                 start: Optional[int], end: Optional[int],
                 fingerprint: Optional[str], classification: str,
                 location: Optional[dict] = None,
                 places: Optional[list] = None,
                 reason: Optional[str] = None,
                 hint: Optional[int] = None) -> dict:
    return {
        "block": block_id, "path": path, "part": part, "start": start,
        "end": end, "fingerprint": fingerprint,
        "classification": classification, "location": location,
        "places": places, "reason": reason, "hint": hint,
    }


def _classify_source(block_id: str, source: Dict[str, Any],
                     repo_root: Path) -> List[dict]:
    """The classification of one source's parts. A whole-file citation only
    needs its path (FRESH when the file exists, OUT_OF_RANGE when it does
    not); a lines citation is classified per part: OUT_OF_RANGE (missing
    file, malformed part, below 1, past the end, inverted) first, then
    UNBOUND (no fingerprint), then FRESH, then the MOVED search — the
    cited file first (every window of the same line count), then, for a
    cited path under the knowledge root, every *.md of the archive family
    in name order. One place -> MOVED with the place; two or more ->
    AMBIGUOUS; none -> GONE. An ID part (OBS-NNNN, W7.2 leg 1) is
    classified by _classify_id_part instead — its resolution is independent
    of the cited file's existence. A section anchor (SEC-<slug>, W7.3) and
    a symbol anchor (SYM-<dotted name>, W7.3) classify through their own
    classifiers; the @L<n> navigation hint never classifies."""
    path_rel = source["path"]
    entries: List[dict] = []

    if source["lines"] is None:
        exists = (repo_root / path_rel).is_file()
        entries.append(_check_entry(
            block_id, path_rel, None, None, None, None,
            "FRESH" if exists else "OUT_OF_RANGE",
            reason=None if exists else "the source file is missing",
        ))
        return entries

    part_specs = [p.strip() for p in source["lines"].split(",")]
    parts = _parts_of(source["lines"])
    fingerprints = source.get("fingerprints") or []
    text = _read_source_text(repo_root / path_rel)
    lines = text.splitlines() if text is not None else None

    for i, spec in enumerate(part_specs):
        fp = (
            fingerprints[i].lower()
            if i < len(fingerprints) and _is_full_hex(fingerprints[i])
            else None
        )
        # W7.2 leg 1: an ID part resolves on its own — a missing cited file
        # does not kill it (the archive family still carries the search),
        # the relocation-inherent design. W7.3: section and symbol anchors
        # resolve the same way — their identity IS the heading / the
        # symbol, so a missing cited file is OUT_OF_RANGE for them like
        # any other part. The @L<n> hint never classifies.
        kind, value, hint = _parse_part(spec)
        if kind == "id":
            entries.append(_classify_id_part(
                block_id, path_rel, spec, value, fp, repo_root, hint))
            continue
        if kind == "sec":
            entries.append(_classify_section_part(
                block_id, path_rel, spec, value, fp, repo_root, hint))
            continue
        if kind == "sym":
            entries.append(_classify_symbol_part(
                block_id, path_rel, spec, value, fp, repo_root, hint))
            continue
        # "line" and "bad" ride the W7.1 path below: parts[i] carries the
        # pair ((None, None) for a bad part -> OUT_OF_RANGE, unchanged)
        if lines is None:
            entries.append(_check_entry(
                block_id, path_rel, spec, None, None, fp, "OUT_OF_RANGE",
                reason="the source file is missing",
            ))
            continue
        start, end = parts[i]
        if start is None or end is None:
            entries.append(_check_entry(
                block_id, path_rel, spec, None, None, fp, "OUT_OF_RANGE",
                reason=f"the part {spec!r} is not a line range",
            ))
            continue
        if start < 1 or end < start or end > len(lines):
            entries.append(_check_entry(
                block_id, path_rel, spec, start, end, fp, "OUT_OF_RANGE",
                reason=(
                    f"the part {spec!r} is outside the file "
                    f"({len(lines)} lines)"
                ),
            ))
            continue
        if fp is None:
            entries.append(_check_entry(
                block_id, path_rel, spec, start, end, None, "UNBOUND",
                reason="no fingerprint for the part",
            ))
            continue
        fragment = _fragment(lines, start, end)
        if fragment is not None and _fingerprint(fragment) == fp:
            entries.append(_check_entry(
                block_id, path_rel, spec, start, end, fp, "FRESH",
            ))
            continue
        if fragment is None:  # unreachable after the range guards; defensive
            entries.append(_check_entry(
                block_id, path_rel, spec, start, end, fp, "OUT_OF_RANGE",
                reason=f"the part {spec!r} has no fragment",
            ))
            continue
        # the search space: the cited file first (every window of the
        # part's line count), then — for a cited path under the knowledge
        # root — every *.md of the archive family in name order. Each place
        # carries its path: the cited hits report the cited spelling, the
        # archive hits the repo-relative path.
        place_count = end - start + 1
        places: List[Tuple[str, int, int]] = [
            (path_rel, hit_start, hit_end)
            for hit_start, hit_end in _find_fingerprint(lines, fp, place_count)
        ]
        cited_rel = path_rel.replace("\\", "/")
        if cited_rel.startswith(ARCHIVE_ROOT_REL):
            archive_dir = repo_root / ".agents" / "project_knowledge" / "archive"
            if archive_dir.is_dir():
                for md_file in sorted(archive_dir.glob("*.md")):
                    md_text = _read_source_text(md_file)
                    if md_text is None:
                        continue
                    md_rel = md_file.relative_to(repo_root).as_posix()
                    for hit_start, hit_end in _find_fingerprint(
                        md_text.splitlines(), fp, place_count
                    ):
                        places.append((md_rel, hit_start, hit_end))
        if not places:
            entries.append(_check_entry(
                block_id, path_rel, spec, start, end, fp, "GONE",
                reason="not found anywhere",
            ))
        elif len(places) == 1:
            loc_path, loc_start, loc_end = places[0]
            entries.append(_check_entry(
                block_id, path_rel, spec, start, end, fp, "MOVED",
                location={"path": loc_path, "start": loc_start,
                          "end": loc_end},
            ))
        else:
            entries.append(_check_entry(
                block_id, path_rel, spec, start, end, fp, "AMBIGUOUS",
                places=[
                    {"path": p, "start": s, "end": e} for p, s, e in places
                ],
                reason=f"{len(places)} places hold the fragment",
            ))
        # the cited place never joins the search: FRESH short-circuited, so
        # the fragment differs at the cited range by construction
    return entries


def _classify_store(store: Dict[str, Any], repo_root: Path) -> List[dict]:
    parts: List[dict] = []
    for block in store["blocks"]:
        for source in block["sources"]:
            parts.extend(_classify_source(block["id"], source, repo_root))
    return parts


def _summary_counts(parts: List[dict]) -> Dict[str, int]:
    counts = {name: 0 for name in SUMMARY_CLASSES}
    for entry in parts:
        classification = entry["classification"]
        if classification in counts:
            counts[classification] += 1
        else:
            # W7.2: the id classes join the summary only when non-zero —
            # a store without id citations keeps the six-key summary shape
            # W7.1 locked.
            counts[classification] = 1
    return counts


def _format_loc(loc: dict) -> str:
    start, end = loc["start"], loc["end"]
    return f"{loc['path']}:{start}" if start == end else f"{loc['path']}:{start}-{end}"


def _print_check(parts: List[dict], as_json: bool) -> None:
    counts = _summary_counts(parts)
    if as_json:
        print(json.dumps({
            "parts": parts,
            "summary": counts,
            "all_fresh": all(
                p["classification"] == "FRESH" for p in parts
            ),
            "remedy": GONE_REMEDY if counts["GONE"] else None,
        }, ensure_ascii=False, indent=2))
        return
    for entry in parts:
        if entry["start"] is not None and entry["end"] is not None:
            label = _format_loc({
                "path": entry["path"],
                "start": entry["start"],
                "end": entry["end"],
            })
        elif entry["part"] is not None:
            label = f"{entry['path']}:{entry['part']}"
        else:
            label = entry["path"]
        cls = entry["classification"]
        if cls == "MOVED":
            print(f"[{entry['block']}] {label} MOVED -> {_format_loc(entry['location'])}")
        elif cls.endswith("AMBIGUOUS"):
            # AMBIGUOUS (line parts) and the SEC_/SYM_ collisions render
            # through one branch — the class name carries the spelling
            rendered = ", ".join(_format_loc(p) for p in entry["places"])
            print(f"[{entry['block']}] {label} {cls} "
                  f"({len(entry['places'])} places: {rendered})")
        elif cls == "GONE":
            # the reason carries the W7.1 wording ("not found anywhere")
            # for line parts and the drift wording for the anchors
            print(f"[{entry['block']}] {label} GONE ({entry['reason']})")
        elif cls == "UNBOUND":
            print(f"[{entry['block']}] {label} UNBOUND (no fingerprint)")
        elif cls.endswith("UNKNOWN"):
            # the loud named failures: ID_UNKNOWN, SEC_UNKNOWN, SYM_UNKNOWN
            print(f"[{entry['block']}] {label} {cls} ({entry['reason']})")
        elif cls == "OUT_OF_RANGE":
            print(f"[{entry['block']}] {label} OUT_OF_RANGE ({entry['reason']})")
        else:
            print(f"[{entry['block']}] {label} FRESH")
    names = list(SUMMARY_CLASSES) + [
        name for name in counts if name not in SUMMARY_CLASSES
    ]
    print("summary: " + " ".join(f"{name}={counts[name]}" for name in names))
    if counts["GONE"]:
        print(f"remedy (GONE): {GONE_REMEDY}")


def _cmd_check(store_path: Path, repo_root: Path, as_json: bool) -> int:
    """--check: the read-only freshness lock. Writes nothing — the store
    and every source stay byte-identical (locked by the tests)."""
    try:
        store = _load_store(store_path)
    except MatrixUnreadable as exc:
        return _refuse("MATRIX_UNREADABLE", str(exc))
    parts = _classify_store(store, repo_root)
    _print_check(parts, as_json)
    return 0 if all(p["classification"] == "FRESH" for p in parts) else 2


def _write_store_atomic(store_path: Path, raw: dict) -> None:
    """The atomic writer of the two resolver commands: a temp file beside
    the store, then the replace — and the store's format byte for byte
    apart from the additions (indent 2, ensure_ascii=False, LF, a trailing
    newline)."""
    text = json.dumps(raw, ensure_ascii=False, indent=2) + "\n"
    tmp_path = store_path.with_name(store_path.name + ".tmp")
    with open(tmp_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    tmp_path.replace(store_path)


def _cmd_bind(store_path: Path, repo_root: Path) -> int:
    """--bind: the backfill — the first of the two writers. Computes and
    writes the fingerprints of every UNBOUND part; never overwrites an
    existing fingerprint (a changed source takes the review path of GONE);
    refuses, writing nothing, when any part is OUT_OF_RANGE. W7.2: an ID
    part binds from its RESOLVED row (the same normalization); an
    unresolvable ID part (ID_UNKNOWN / ID_AMBIGUOUS) refuses the whole
    bind writing nothing. W7.3: a section or symbol anchor binds from its
    resolved span; an unresolvable anchor (SEC_UNKNOWN / SEC_AMBIGUOUS /
    SYM_UNKNOWN / SYM_AMBIGUOUS) refuses the whole bind writing nothing."""
    try:
        raw = _load_raw_store(store_path)
        store = _parse_raw(raw, store_path)
    except MatrixUnreadable as exc:
        return _refuse("MATRIX_UNREADABLE", str(exc))
    parts = _classify_store(store, repo_root)
    stale = [p for p in parts
             if p["classification"] in ("OUT_OF_RANGE", "ID_UNKNOWN",
                                        "ID_AMBIGUOUS", "SEC_UNKNOWN",
                                        "SEC_AMBIGUOUS", "SYM_UNKNOWN",
                                        "SYM_AMBIGUOUS")]
    if stale:
        named = ", ".join(
            f"[{p['block']}] {p['path']}:{p['part']}" for p in stale
        )
        kinds = sorted({p["classification"] for p in stale})
        # the W7.1 wording stays byte-identical for a store whose stale
        # parts are all OUT_OF_RANGE; id classes join the naming
        kinds_text = (
            "OUT_OF_RANGE" if kinds == ["OUT_OF_RANGE"]
            else ", ".join(kinds)
        )
        return _refuse(
            "MATRIX_REFUSED",
            f"cannot bind: {len(stale)} cited part(s) are {kinds_text} "
            f"({named}); resolve them first — bind writes nothing",
        )
    bound = 0
    for block_raw, block in zip(raw["blocks"], store["blocks"]):
        for source_raw, source in zip(block_raw["sources"], block["sources"]):
            if source["lines"] is None or not isinstance(source_raw, dict):
                continue
            if source_raw.get("fingerprints"):
                continue  # an existing fingerprint is never overwritten
            text = _read_source_text(repo_root / source["path"])
            lines = text.splitlines() if text is not None else []
            fingerprints: List[str] = []
            part_specs = [p.strip() for p in source["lines"].split(",")]
            for spec, (start, end) in zip(
                part_specs, _parts_of(source["lines"])
            ):
                # W7.2 leg 1: an id part binds from its RESOLVED row — the
                # same normalization over the row content. W7.3: section
                # and symbol anchors bind from their resolved spans.
                kind, value, _hint = _parse_part(spec)
                if kind == "id":
                    places = _find_id_places(repo_root, source["path"],
                                             value)
                    if len(places) != 1:
                        return _refuse(  # unreachable: refused above
                            "MATRIX_REFUSED",
                            f"cannot bind {source['path']}: the id part "
                            f"{spec} resolves to {len(places)} place(s)",
                        )
                    loc_path, line_no = places[0]
                    row_text = _read_source_text(repo_root / loc_path)
                    row_lines = (
                        row_text.splitlines() if row_text is not None else []
                    )
                    if line_no > len(row_lines):
                        return _refuse(
                            "MATRIX_REFUSED",
                            f"cannot bind {source['path']}: the id part "
                            f"{spec} has no row to hash",
                        )
                    fingerprints.append(
                        _fingerprint(row_lines[line_no - 1].rstrip(" \t"))
                    )
                    continue
                if kind == "sec":
                    matches = [s for s in _document_sections(lines)
                               if s["slug"] == value]
                    if len(matches) != 1:
                        return _refuse(  # unreachable: refused above
                            "MATRIX_REFUSED",
                            f"cannot bind {source['path']}: the section "
                            f"anchor {spec} resolves to {len(matches)} "
                            "heading(s)",
                        )
                    head = matches[0]
                    fragment = _fragment(lines, head["start"], head["end"])
                    if fragment is None:
                        return _refuse(
                            "MATRIX_REFUSED",
                            f"cannot bind {source['path']}: the section "
                            f"anchor {spec} has no span to hash",
                        )
                    fingerprints.append(_fingerprint(fragment))
                    continue
                if kind == "sym":
                    symbols = _python_symbols(lines) or {}
                    spans = symbols.get(value, [])
                    if len(spans) != 1:
                        return _refuse(  # unreachable: refused above
                            "MATRIX_REFUSED",
                            f"cannot bind {source['path']}: the symbol "
                            f"anchor {spec} resolves to {len(spans)} "
                            "span(s)",
                        )
                    span_start, span_end = spans[0]
                    fragment = _fragment(lines, span_start, span_end)
                    if fragment is None:
                        return _refuse(
                            "MATRIX_REFUSED",
                            f"cannot bind {source['path']}: the symbol "
                            f"anchor {spec} has no span to hash",
                        )
                    fingerprints.append(_fingerprint(fragment))
                    continue
                if start is None or end is None:
                    return _refuse(  # unreachable: OUT_OF_RANGE refused above
                        "MATRIX_REFUSED",
                        f"cannot bind {source['path']}: a malformed part",
                    )
                fragment = _fragment(lines, start, end)
                if fragment is None:
                    return _refuse(
                        "MATRIX_REFUSED",
                        f"cannot bind {source['path']}: the part "
                        f"{start}-{end} is outside the file",
                    )
                fingerprints.append(_fingerprint(fragment))
            source_raw["fingerprints"] = fingerprints
            bound += len(fingerprints)
            print(f"[{block['id']}] bound {len(fingerprints)} fingerprint(s) "
                  f"for {source['path']}:{source['lines']}")
    if bound == 0:
        print("nothing to bind: every cited part already carries a fingerprint")
    raw["schema_version"] = "1.1.0"
    _write_store_atomic(store_path, raw)
    return 0


def _cmd_rebind(store_path: Path, repo_root: Path) -> int:
    """--rebind: the second writer, for pure relocations. For every MOVED
    part it writes the new location — the part keeps its fingerprint (the
    fragment is identical by definition), only path and lines change. It
    refuses, writing nothing, when ANY part is GONE, AMBIGUOUS, UNBOUND or
    OUT_OF_RANGE, and when the parts of one source would end up in two
    files (split that source by hand). W7.2: ID parts pass a rebind
    untouched (relocation is inherent for them — the resolution search IS
    the relocation handling) and never join the split check. W7.3: the
    same holds for section and symbol anchors — their identity IS the
    resolution; a stale @L<n> hint never enters a rebind plan."""
    try:
        raw = _load_raw_store(store_path)
        store = _parse_raw(raw, store_path)
    except MatrixUnreadable as exc:
        return _refuse("MATRIX_UNREADABLE", str(exc))

    # Pass 1: classify every part; any red class refuses the whole rebind.
    groups: List[Tuple[str, dict, List[dict]]] = []
    red: List[dict] = []
    for block_raw, block in zip(raw["blocks"], store["blocks"]):
        for source_raw, source in zip(block_raw["sources"], block["sources"]):
            entries = _classify_source(block["id"], source, repo_root)
            groups.append((source_raw if isinstance(source_raw, dict) else None,
                           source, entries))
            red.extend(
                e for e in entries
                if e["classification"] not in ("FRESH", "MOVED")
            )
    if red:
        named = ", ".join(
            f"[{e['block']}] {e['path']}:{e['part']} {e['classification']}"
            for e in red
        )
        # the W7.1 wording stays byte-identical for a store whose red parts
        # carry no id class; the id classes join the naming
        kinds_text = "GONE, AMBIGUOUS, UNBOUND or OUT_OF_RANGE"
        # the W7.1 wording stays byte-identical for a store whose red parts
        # carry no id/anchor class; the W7.2 id classes and the W7.3 anchor
        # classes join the naming
        extra_classes = sorted(
            {e["classification"] for e in red}
            - {"GONE", "AMBIGUOUS", "UNBOUND", "OUT_OF_RANGE"}
        )
        if extra_classes:
            kinds_text = (
                "GONE, AMBIGUOUS, UNBOUND, OUT_OF_RANGE, "
                + ", ".join(extra_classes)
            )
        return _refuse(
            "MATRIX_REFUSED",
            f"cannot rebind: {len(red)} part(s) are {kinds_text} "
            f"({named}); rebind relocates pure moves only — "
            "nothing was written",
        )

    # Pass 2: the plan, with the split check per source.
    plans: List[Tuple[dict, List[Tuple[dict, dict]], List[str]]] = []
    for source_raw, source, entries in groups:
        if source["lines"] is None or source_raw is None:
            continue
        new_parts: List[str] = []
        new_paths: set = set()
        moves: List[Tuple[dict, dict]] = []
        for entry in entries:
            if entry["classification"] == "FRESH":
                new_parts.append(entry["part"])
                if entry["start"] is not None:
                    # a line part pins the source to its cited path; an ID
                    # part does not — relocation is inherent for ids, so an
                    # id part never joins the split check
                    new_paths.add(source["path"])
            else:
                loc = entry["location"]
                new_parts.append(
                    f"{loc['start']}" if loc["start"] == loc["end"]
                    else f"{loc['start']}-{loc['end']}"
                )
                new_paths.add(loc["path"])
                moves.append((entry, loc))
        if len(new_paths) > 1:
            named = ", ".join(sorted(new_paths))
            return _refuse(
                "MATRIX_REFUSED",
                f"cannot rebind {source['path']}: its parts would end up in "
                f"{len(new_paths)} files ({named}); split that source by "
                "hand — nothing was written",
            )
        if moves:
            plans.append((source_raw, moves, new_parts))

    # Pass 3: mutate the raw document, print, write atomically.
    relocated = 0
    for source_raw, moves, new_parts in plans:
        for entry, loc in moves:
            print(f"[{entry['block']}] relocated {entry['path']}:{entry['part']}"
                  f" -> {_format_loc(loc)}")
            relocated += 1
        source_raw["path"] = moves[0][1]["path"]
        source_raw["lines"] = ",".join(new_parts)
    if relocated == 0:
        print("nothing to rebind: every cited part is already in place")
    raw["schema_version"] = "1.1.0"
    _write_store_atomic(store_path, raw)
    return 0


def _cmd_re_fingerprint(store_path: Path, repo_root: Path,
                        reason: Optional[str]) -> int:
    """--re-fingerprint: the third writer, for the GONE class — the
    deliberate content change neither --bind (UNBOUND backfill, never
    overwrites) nor --rebind (MOVED relocation, refuses every red class)
    can touch. For every GONE part it recomputes the fingerprint over the
    part's CURRENT resolution — the same normalization --check hashes —
    and overwrites exactly that fingerprint, writing NOTHING else (no
    path, no lines, no text). The guard: --reason is mandatory and
    non-empty, echoed per part and in the summary, never persisted — the
    fingerprint exists to make accidental drift loud, so this writer
    never runs silently (the audit trail is the store's git history plus
    the ledger). All-or-nothing: ANY part in a non-GONE red class refuses
    the whole run writing nothing — those belong to --bind or the human.
    MOVED parts pass through untouched (--rebind relocates them); FRESH
    parts stay as they are; a clean store is a zero-write no-op."""
    if reason is None or not reason.strip():
        return _refuse(
            "MATRIX_REFUSED",
            "cannot re-fingerprint: --reason is mandatory and must be "
            "non-empty (the fingerprint exists to make accidental drift "
            "loud — this writer never runs silently); nothing was written",
        )
    try:
        raw = _load_raw_store(store_path)
        store = _parse_raw(raw, store_path)
    except MatrixUnreadable as exc:
        return _refuse("MATRIX_UNREADABLE", str(exc))

    # Pass 1: classify every part; any non-GONE red class refuses the run.
    groups: List[Tuple[dict, dict, List[dict]]] = []
    red: List[dict] = []
    for block_raw, block in zip(raw["blocks"], store["blocks"]):
        for source_raw, source in zip(block_raw["sources"], block["sources"]):
            entries = _classify_source(block["id"], source, repo_root)
            groups.append((source_raw, source, entries))
            red.extend(e for e in entries
                       if e["classification"]
                       not in ("FRESH", "MOVED", "GONE"))
    if red:
        named = ", ".join(
            f"[{e['block']}] {e['path']}:{e['part']} {e['classification']}"
            for e in red)
        kinds = sorted({e["classification"] for e in red})
        return _refuse(
            "MATRIX_REFUSED",
            f"cannot re-fingerprint: {len(red)} part(s) are in a class "
            f"this writer does not own ({', '.join(kinds)}: {named}); "
            "they belong to --bind or the human — nothing was written",
        )

    # Pass 2: the plan — every GONE part with its recomputed fingerprint
    # (the fingerprints list is parallel to the parts, count-validated by
    # the loader). No mutation happens before the LAST refusal point.
    plans: List[Tuple[List[str], int, str, str, str, str, str]] = []
    for source_raw, source, entries in groups:
        gone = [(i, e) for i, e in enumerate(entries)
                if e["classification"] == "GONE"]
        if not gone:
            continue
        fps = (source_raw.get("fingerprints")
               if isinstance(source_raw, dict) else None)
        if fps is None:  # defensive: a GONE part always carries one
            continue
        file_cache: Dict[str, Optional[List[str]]] = {}
        for i, entry in gone:
            loc = entry.get("location") or {}
            frag_path = loc.get("path") or entry["path"]
            start = loc.get("start")
            if start is None:
                start = entry["start"]
            end = loc.get("end")
            if end is None:
                end = entry["end"]
            if start is None or end is None:
                return _refuse(
                    "MATRIX_REFUSED",
                    f"cannot re-fingerprint [{entry['block']}] "
                    f"{entry['path']}:{entry['part']}: the GONE part "
                    "carries no resolvable span; nothing was written",
                )
            if frag_path not in file_cache:
                frag_text = _read_source_text(repo_root / frag_path)
                file_cache[frag_path] = (
                    frag_text.splitlines() if frag_text is not None else None
                )
            frag_lines = file_cache[frag_path]
            if frag_lines is None:
                return _refuse(
                    "MATRIX_REFUSED",
                    f"cannot re-fingerprint [{entry['block']}] "
                    f"{entry['path']}:{entry['part']}: the resolved "
                    f"source {frag_path} is missing; nothing was written",
                )
            fragment = _fragment(frag_lines, start, end)
            if fragment is None:
                return _refuse(
                    "MATRIX_REFUSED",
                    f"cannot re-fingerprint [{entry['block']}] "
                    f"{entry['path']}:{entry['part']}: no fragment for "
                    f"the span {start}-{end} of {frag_path}; nothing was "
                    "written",
                )
            plans.append((fps, i, entry["block"], entry["path"],
                          entry["part"], entry["fingerprint"] or "",
                          _fingerprint(fragment)))

    # Pass 3: mutate, print, write atomically — only when something
    # changed (the no-op leaves the store byte-identical).
    if not plans:
        print("[OK] 0 GONE parts — nothing to re-fingerprint")
        return 0
    for fps, i, block, path, part, old_fp, new_fp in plans:
        shown_old = f"{old_fp[:12]}..." if old_fp else "(none)"
        print(f"[{block}] re-fingerprinted {path}:{part} "
              f"{shown_old} -> {new_fp[:12]}...")
        fps[i] = new_fp
    print(f"re-fingerprinted {len(plans)} part(s) — "
          f"reason: {reason.strip()}")
    raw["schema_version"] = "1.1.0"
    _write_store_atomic(store_path, raw)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    _utf8_pipes()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    pre_store, pre_repo = _preparse_store_locator(raw_argv)
    phases = _store_phase_names(_resolve_store_path(pre_store, pre_repo))
    parser = argparse.ArgumentParser(
        prog="matrix_assemble.py",
        description="Matrix assembler: select R-blocks by role/situation/"
                    "phase, resolve requires, print the assembly and its "
                    "provenance. The resolver modes: --check (read-only "
                    "freshness lock), --bind / --rebind / "
                    "--re-fingerprint (the three atomic store writers).",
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
                             "one JSON object (under --check: the same "
                             "structure for the classification)")
    resolver = parser.add_mutually_exclusive_group()
    resolver.add_argument("--check", action="store_true",
                          help="Read-only freshness lock: classify every "
                               "cited part (FRESH / MOVED / AMBIGUOUS / GONE "
                               "/ UNBOUND / OUT_OF_RANGE — plus ID_UNKNOWN / "
                               "ID_AMBIGUOUS for OBS-NNNN ids and "
                               "SEC_UNKNOWN / SEC_AMBIGUOUS / SYM_UNKNOWN / "
                               "SYM_AMBIGUOUS for SEC- / SYM- anchors; "
                               "anchors carry the optional @L<n> navigation "
                               "hint, which never classifies), one line per "
                               "part plus the summary; exit 0 only when "
                               "every part is FRESH, else 2 (an unreadable "
                               "store stays 1). Writes nothing.")
    resolver.add_argument("--bind", action="store_true",
                          help="Backfill (writer 1): compute and write the "
                               "fingerprints of every UNBOUND part (an id "
                               "part binds from its resolved row; a section "
                               "or symbol anchor from its resolved span); "
                               "refuses an OUT_OF_RANGE or unresolvable id/"
                               "anchor part writing nothing; never "
                               "overwrites an existing fingerprint; sets "
                               "schema_version 1.1.0")
    resolver.add_argument("--rebind", action="store_true",
                          help="Relocate (writer 2): move the MOVED parts to "
                               "their found places (path and lines; the "
                               "fingerprint is unchanged by a relocation; "
                               "id, section and symbol anchor parts pass "
                               "through untouched — relocation is inherent "
                               "for them); refuses the red classes and "
                               "splits across two files, writing nothing")
    resolver.add_argument("--re-fingerprint", action="store_true",
                          help="Re-fingerprint (writer 3): for the GONE "
                               "class — a deliberate content change — "
                               "recompute the fingerprint of every GONE "
                               "part over its current resolution with the "
                               "same normalization --check hashes, and "
                               "overwrite exactly that fingerprint; write "
                               "NOTHING else (no path, no lines, no text); "
                               "--reason is mandatory, non-empty and "
                               "echoed (never persisted); refuses any "
                               "non-GONE red class writing nothing "
                               "(all-or-nothing); MOVED parts pass through "
                               "untouched (--rebind owns them); a clean "
                               "store is a zero-write no-op")
    parser.add_argument("--reason", default=None,
                        help="the mandatory, echoed justification of "
                             "--re-fingerprint (the audit trail is the "
                             "store's git history plus the ledger — "
                             "nothing is persisted into the store)")
    args = parser.parse_args(argv)

    store_path = _resolve_store_path(args.store, args.repo_root)

    # W7.1: the resolver modes are mutually exclusive and take precedence
    # over the assembly (contract 6: without the resolver flags the
    # assembly is exactly as today).
    if args.check:
        repo_root = Path(args.repo_root) if args.repo_root else Path.cwd()
        return _cmd_check(store_path, repo_root, as_json=args.json)
    if args.bind:
        repo_root = Path(args.repo_root) if args.repo_root else Path.cwd()
        return _cmd_bind(store_path, repo_root)
    if args.rebind:
        repo_root = Path(args.repo_root) if args.repo_root else Path.cwd()
        return _cmd_rebind(store_path, repo_root)
    if args.re_fingerprint:
        repo_root = Path(args.repo_root) if args.repo_root else Path.cwd()
        return _cmd_re_fingerprint(store_path, repo_root, args.reason)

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