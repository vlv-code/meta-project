#!/usr/bin/env python3
"""One answer to "is this checkout the live self-installation?" for the tests.

The self-installation is recognised by its registry file, never by a
directory. A copy of the tree made by deleting files — the acceptance copies
of the distribution — keeps its directories: empty ``.agents/skills`` and
``.agents/team`` skeletons are left behind, and a contract that asks "does
the directory exist?" runs in such a copy and fails on files the
distribution never carries (Guardian F1 of Step 186, 2026-12-09). The
distribution branch carries no registry file.

Python 3.10+ standard library only; imports nothing from ``scripts/``.
"""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DOGFOOD = REPO_ROOT / ".agents" / "meta-project.json"


def has_registry(repo_root: Path) -> bool:
    """True when ``repo_root`` carries the self-installation registry."""
    return (Path(repo_root) / ".agents" / "meta-project.json").is_file()


def is_dogfood() -> bool:
    """True when the repository under test is the live self-installation."""
    return has_registry(REPO_ROOT)
