#!/usr/bin/env python3
"""
scripts/_harness_configs.py

Core data leaf (W13a transfer, Assignment 62, 2026-12-22): the six
harness hook-config locations + the dispatch marker — P5 of the transfer
register (docs/layering.md §5), moved verbatim out of the function-local
block in scripts/_inspect_classifier.evaluate_capability_matrix.

Destination ruling (packet h-0496d0e7d229, Position B): the DATA is inert
client reference data ➔ core leaf, consistent with P4 (the D5
data-vs-mechanics principle). The repo-scan loop is inspection BEHAVIOR
and stays in the runtime inspector, consuming this leaf — runtime ➔ core
legal, zero degradation: a bare CLI measures active_harnesses with no
injection chain (the scoping's adapter+injection recommendation was
overridden on those grounds; an adapter must not do repo inspection).

DEFERRED to a later behavior wave (the ruling): the zcode naming gap (a
zcode install shares .claude/settings.json and reports as claude-code)
and the hooks/install.py consolidation (it would change a report value).

Pure Python 3.10+ standard library, zero external dependencies.
"""

from __future__ import annotations

from typing import List, Tuple

DISPATCH_MARKER = "hooks/dispatch.py"

HARNESS_CONFIG_PATHS: List[Tuple[str, str]] = [
    ("antigravity", ".agents/hooks.json"),
    ("claude-code", ".claude/settings.json"),
    ("cursor", ".cursor/hooks.json"),
    ("gemini", ".gemini/settings.json"),
    ("codex", ".codex/hooks.json"),
    ("copilot", ".github/hooks/meta-project.json"),
]