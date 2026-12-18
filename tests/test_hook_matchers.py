#!/usr/bin/env python3
"""The session-tool matcher in the plugin hooks manifest must survive the
host's anchored matcher semantics.

ZCode tests a PreToolUse matcher as an anchored (fullmatch) case-sensitive
regular expression against the exact tool name (evidence: four days of
zcode logs — the pattern `Session|Cron|DeferredToolCall` never fired while
the exact-name patterns `Bash` and `Edit|Write|MultiEdit` fired constantly;
diagnosis packet h-88c09b4e0614 and the weak_spots entry of 2026-12-18).
The session-tool guard therefore stays unreachable unless the matcher
fullmatches the real tool names. This lock pins that contract for the
manifest shipped inside the plugin (hooks/hooks.json) and for the
configuration-hook discriminator pattern wired in the operator's ZCode
config (same pattern, verified live in a fresh session).

Zero external dependencies: Python 3.10+ standard library only.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HOOKS_JSON = REPO_ROOT / "hooks" / "hooks.json"

SESSION_TOOL_NAMES = (
    "SendToSession",
    "OpenSession",
    "WaitSessions",
    "ReadSession",
    "CreateSession",
    "ForkSession",
    "InterruptSession",
    "RenameSession",
    "SetSessionPinned",
    "SetSessionArchived",
    "CronCreate",
    "CronList",
    "CronUpdate",
    "CronDelete",
    "DeferredToolCall",
)
NON_SESSION_TOOLS = ("Bash", "Edit", "Write", "Read", "Glob", "Grep", "Agent")


def _session_matcher_pattern() -> str:
    """The PreToolUse matcher entry whose command runs the session-tool guard.

    The manifest carries three PreToolUse matchers; the session one is the
    entry whose command line invokes dispatch.py without the red-policy
    flag and whose matcher names session or cron tooling. Selecting by the
    command keeps the lock honest when the matcher order changes.
    """
    data = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
    entries = data["hooks"]["PreToolUse"]
    candidates = [
        entry for entry in entries
        if "dispatch.py" in json.dumps(entry) and "red-policy" not in json.dumps(entry)
    ]
    # The Bash anti-bypass entry also lacks the red-policy flag; the session
    # entry is the one whose matcher mentions session or cron tooling.
    session_entries = [
        entry for entry in candidates
        if re.search(r"Session|Cron", entry.get("matcher", ""))
    ]
    if len(session_entries) != 1:
        raise AssertionError(
            f"expected exactly one session-tool PreToolUse matcher entry, "
            f"found {len(session_entries)}: "
            f"{[e.get('matcher') for e in session_entries]}"
        )
    return session_entries[0]["matcher"]


class TestSessionToolMatcherAnchoredSemantics(unittest.TestCase):
    """The matcher must fullmatch every real session-tool name and none else."""

    def setUp(self):
        self.pattern = _session_matcher_pattern()
        self.compiled = re.compile(self.pattern)

    def test_fullmatches_every_session_tool_name(self):
        for name in SESSION_TOOL_NAMES:
            with self.subTest(tool=name):
                self.assertIsNotNone(
                    self.compiled.fullmatch(name),
                    f"the session-tool matcher {self.pattern!r} does not "
                    f"fullmatch the real tool name {name!r} — under the "
                    "host's anchored matcher semantics the guard would "
                    "never be consulted for it",
                )

    def test_fullmatches_no_unrelated_tool_name(self):
        for name in NON_SESSION_TOOLS:
            with self.subTest(tool=name):
                self.assertIsNone(
                    self.compiled.fullmatch(name),
                    f"the session-tool matcher {self.pattern!r} must not "
                    f"fullmatch {name!r}",
                )

    def test_pattern_is_a_plain_anchored_safe_regex(self):
        # A pattern that only works under search semantics (a bare substring
        # alternative such as "Session|Cron") is exactly the defect this lock
        # pins; require the anchored-safe shape explicitly.
        self.assertTrue(
            self.pattern.startswith(".*") or re.search(r"\.\*", self.pattern),
            f"the matcher {self.pattern!r} carries no wildcard and cannot "
            "fullmatch names that wrap the session token",
        )


if __name__ == "__main__":
    unittest.main()