#!/usr/bin/env python3
"""Host-harness detection — the adapter-layer single source of truth.

W12 transfer (2026-12-22): the detection pair (the signature table + the
detector) moved here from ``scripts/_common.py`` (where it lived under the
ADR #22 shared-helpers contract) into the adapter layer it always
belonged to. The direction rule (adapter ➔ runtime ➔ core) forbids the
runtime layer from importing this module — the detection RESULT reaches
the runtime consumers (``inspect_meta_project``, ``verify_identity``) by
injection: an explicit parameter, the module seam, or the environment
variable ``META_PROJECT_HOST_HARNESS``. The adapter-side consumers
(``hooks/dispatch.py``) import this module directly.

Zero-dependency: Python 3.10+ standard library only.
"""

from __future__ import annotations

import os
from typing import Dict, Optional


# ---------------------------------------------------------------------------
# Host-harness detection — SINGLE SOURCE OF TRUTH (adapter layer; moved out
# of scripts/_common.py by the W12 transfer, 2026-12-22 — the runtime
# consumers receive the detection result by injection, see the module
# docstring; the stale per-script copies, incl. the Wave J HARNESS_ENV_MAP
# duplicate in verify_identity, are gone).
#
# Mini-tail 2026-11-22 (host-detect false positive, found live on a REAL
# ZCode desktop session):
# 1. The zcode signature now leads with the REAL session markers
#    (ZCODE_PROJECT_DIR, ZCODE_SESSION_ID — set by every real ZCode session);
#    ZCODE_AGENT/ZCODE_WORKSPACE stay as legacy fallback (real sessions never
#    set them, so the old signature never matched).
# 2. zcode is ordered BEFORE claude-code: the ZCode desktop bridges
#    Claude-compatible variables (CLAUDE_PROJECT_DIR, CLAUDE_SESSION_ID) INTO
#    its own sessions, so a bridge-equipped zcode session previously matched
#    the claude-code signature first. A genuine claude-code session has
#    claude vars WITHOUT ZCODE_* — zcode-first resolves the overlap correctly
#    in both worlds.
# 3. CODEX_HOME is removed from the codex signature: it is machine-scoped
#    (set by a user-level Codex installation and leaking into ANY harness),
#    not session evidence. Lane D (defect 11, plan 2026-12-16): codex-rs
#    injects CODEX_SESSION_ID and CODEX_THREAD_ID into every session
#    (inject_session_env, shell_environment.rs) — session-scoped evidence,
#    so they lead the signature; CODEX_AGENT stays as the fallback, the way
#    the ZCode legacy markers do.
# 4. antigravity/cursor table audited for the same machine-scoped defect:
#    ANTIGRAVITY_APP_DATA_DIR is machine-scoped by nature but no live
#    evidence of foreign-session leakage exists; flagged in the lane report,
#    left unchanged pending evidence. Cursor variables are session/agent
#    scoped — clean.
HOST_HARNESS_SIGNATURES: list[tuple[str, tuple[str, ...]]] = [
    ("antigravity", ("ANTIGRAVITY_AGENT", "ANTIGRAVITY_APP_DATA_DIR", "AGY_BROWSER_WS_URL")),
    ("zcode", ("ZCODE_PROJECT_DIR", "ZCODE_SESSION_ID", "ZCODE_AGENT", "ZCODE_WORKSPACE")),
    ("cursor", ("CURSOR_AGENT", "CURSOR_TRACE", "CURSOR_VERSION")),
    ("claude-code", ("CLAUDE_CODE", "CLAUDE_PROJECT_DIR")),
    ("codex", ("CODEX_SESSION_ID", "CODEX_THREAD_ID", "CODEX_AGENT")),
]


def detect_host_harness(env: Optional[Dict[str, str]] = None) -> Optional[str]:
    """Deterministically detect host execution harness from environment variables.

    Signatures use SESSION-scoped variables only (machine-scoped variables
    leak across harnesses and cannot attest a session — see the
    HOST_HARNESS_SIGNATURES comment for the 2026-11-22 mini-tail).

    Checked signatures:
    - Antigravity: ANTIGRAVITY_AGENT, ANTIGRAVITY_APP_DATA_DIR, AGY_BROWSER_WS_URL
    - ZCode: ZCODE_PROJECT_DIR, ZCODE_SESSION_ID (+ legacy ZCODE_AGENT, ZCODE_WORKSPACE)
    - Cursor: CURSOR_AGENT, CURSOR_TRACE, CURSOR_VERSION
    - Claude Code: CLAUDE_CODE, CLAUDE_PROJECT_DIR
    - Codex: CODEX_SESSION_ID, CODEX_THREAD_ID (session-scoped, codex-rs
      inject_session_env); CODEX_AGENT fallback (CODEX_HOME removed —
      machine-scoped)

    Returns canonical harness id (e.g. 'antigravity', 'zcode') or None.
    """
    target_env = os.environ if env is None else env
    for harness, env_vars in HOST_HARNESS_SIGNATURES:
        if any(target_env.get(var) for var in env_vars):
            return harness
    return None