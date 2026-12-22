#!/usr/bin/env python3
"""
scripts/_foreign_rules.py

Core data leaf (W13a transfer, Assignment 62, 2026-12-22): the vendor
foreign-rule filenames the inspection ladder probes for — P4 of the
transfer register (docs/layering.md §5), moved verbatim out of
scripts/_inspect_classifier.py.

Destination ruling (packet h-0496d0e7d229, Position B): the core leaf,
not the adapter — the table is inert client reference data and the D5
mismatch principle keeps inert data in its layer (the report-schema and
team-template precedent). The scoping's adapter+injection recommendation
was overridden: a static table has no detection event to inject, and the
bare CLI would silently lose the ladder's first rung. The runtime
inspector imports it (runtime ➔ core legal) and keeps the re-export
through its namespace and `__all__`.

Pure Python 3.10+ standard library, zero external dependencies.
"""

from __future__ import annotations

from typing import List

FOREIGN_RULE_FILES: List[str] = [
    "CLAUDE.md",
    ".cursorrules",
    ".cursor/rules",
    ".windsurfrules",
    ".copilot-instructions.md",
]