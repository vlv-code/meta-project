"""Shared import-graph resolution for the W11 locks (Assignment 57, Unit A).

One path-resolution helper for BOTH test modules that scan the component
import graph — ``tests/test_layer_boundaries.py`` (the direction lock) and
``tests/test_manifests_and_packaging.py`` (the ``TestImporterEdgeLock``
declaration lock). Zero dependencies, stdlib only, Python 3.10+.

The resolution contract (audit §1 of the W11.1 review, 2026-12-22):

- Both mirror forms resolve: ``from scripts.X import sym`` and the bare
  ``from X import sym`` both reach ``scripts/X.py`` — the ADR #22
  dual-mirror pattern (the bare leg is the direct-script fallback).
- ``from scripts import X`` resolves X as a SUB-MODULE of the scripts
  package: the bound name sits in ``node.names``, not ``node.module`` —
  reading only ``node.module`` (the audit's bypass: a function-local
  ``from scripts import manage_reports`` in a copy of ``_privacy.py``
  passed the full battery) dropped the edge.
- ``as`` aliases and multiple names ride the same candidates — the edge
  is to the imported MODULE; the alias name is irrelevant.
- Dotted names PRESERVE the nested-package path: ``_adapters.harness``,
  ``scripts._adapters.harness`` and ``scripts._adapters`` + name
  ``harness`` all reach ``scripts/_adapters/harness.py``. The W15 P2-1
  promotion LANDED the root adapters layout (docs/layering.md §6):
  ``adapters.harness`` reaches ``adapters/harness.py`` through the
  repo-relative candidate (ZERO resolver code change — the first
  candidate is the name as a path); the bare single-token leg stays
  scripts-only (no bare-side rule for the root domain — locked by
  TestRootAdaptersPromotion in test_layer_boundaries).
- A dotted FOREIGN name (``other_package.manage_reports``) resolves to
  None: the last-word match that minted phantom edges is removed. A bare
  single-token name resolves through the ``scripts/`` prefix only (the
  mirror fallback leg) — never by last-word matching.
- Relative imports (``node.level > 0``) yield no edge: the census of
  2026-12-22 found NONE in any component (scripts/ + hooks/), so the
  recorded decision is FORBID, not resolve — the direction lock pins
  their absence, and a component that grows one reddens the pin instead
  of silently skipping the edge.
- The dynamic ``_load_shared("name")`` edges (the hooks' loader, which
  imports ``scripts.<name>``, dotted names included) sit behind the
  ``include_load_shared`` flag: the direction lock scans them (its
  scope since A55, default on); the declaration lock keeps its
  static-only scope unchanged by this remediation (dynamic-declaration
  parity is a separate question, not an audit finding).
"""

from __future__ import annotations

import ast
import sys
from typing import Dict, List, Optional, Set, Tuple

__all__ = [
    "module_to_component",
    "import_edges",
    "unscoped_external_names",
]


def module_to_component(module: str, by_path: Dict[str, object]) -> Optional[str]:
    """Resolve one import name to a manifest component path, or None.

    The candidates, in order: the name as a repo-relative path
    (``scripts._common`` -> ``scripts/_common.py``); then the
    ``scripts/``-prefixed form, which carries the bare mirror leg
    (``_common`` -> ``scripts/_common.py``) AND the dotted nested leg
    (``_adapters.harness`` -> ``scripts/_adapters/harness.py``). A dotted
    foreign name matches nothing — the last-word rule is gone.
    """
    rel = module.replace(".", "/")
    for candidate in (f"{rel}.py", rel):
        if candidate in by_path:
            return candidate
    prefixed = f"scripts/{rel}.py"
    if prefixed in by_path:
        return prefixed
    return None


def _is_load_shared(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_load_shared"
        and bool(node.args)
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
    )


def _candidates(node: ast.AST) -> List[str]:
    """The import names one statement states — the module itself plus
    every ``package.name`` sub-module candidate of an ImportFrom (the
    ``from scripts import X`` / ``from scripts._adapters import harness``
    class: the bound name is the sub-module, ``node.module`` is the
    package). Relative imports state no component candidate."""
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom):
        if node.level or not node.module:
            return []
        names = [node.module]
        names.extend(f"{node.module}.{alias.name}" for alias in node.names)
        return names
    if _is_load_shared(node):
        return [node.args[0].value]
    return []


def import_edges(
    requirer: str,
    source: str,
    by_path: Dict[str, object],
    *,
    include_load_shared: bool = True,
) -> Set[Tuple[str, str]]:
    """Every import edge of one component source, at ANY ast depth.

    Function-local imports included (the TestImporterEdgeLock class);
    self-edges dropped; ``include_load_shared`` gates the dynamic
    ``_load_shared("name")`` edges (see the module docstring — the
    declaration lock passes False to keep its scope unchanged).
    """
    edges: Set[Tuple[str, str]] = set()
    for node in ast.walk(ast.parse(source)):
        if not include_load_shared and _is_load_shared(node):
            continue
        for name in _candidates(node):
            target = module_to_component(name, by_path)
            if target and target != requirer:
                edges.add((requirer, target))
    return edges


def unscoped_external_names(source: str, by_path: Dict[str, object]) -> Set[str]:
    """The import names that resolve to NO component and are NOT stdlib —
    the external surface the component-graph scan cannot see.

    A statement is internal when ANY of its candidates resolves to a
    component (membership is the edge scan's job); otherwise its first
    segment must be in ``sys.stdlib_module_names`` (``__future__``
    included — stdlib). The Privacy-leaf promise «stdlib + the two
    Privacy modules» is enforced on the real sources with this scan: an
    empty result is the leaf; anything named is a finding (audit §1 last
    bullet — the synthetic third-party import that passed because the
    profile tests looked only at known components).
    """
    external: Set[str] = set()
    stdlib = frozenset(sys.stdlib_module_names)
    for node in ast.walk(ast.parse(source)):
        candidates = _candidates(node)
        if not candidates:
            continue
        if any(module_to_component(name, by_path) for name in candidates):
            continue
        head = candidates[0].split(".")[0]
        if head not in stdlib:
            external.add(head)
    return external