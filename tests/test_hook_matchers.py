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

Deferred-call routing (extended 2026-12-19): the guard (hooks/dispatch.py,
`SESSION_WRAPPER_NAMES`) governs a deferred tool call by its wrapper —
the wrapper name compared lowercased, so every case arrangement of each
accepted spelling (`deferredtoolcall`, `deferred_tool_call`) is a call the
guard governs. Under anchored semantics a wrapper spelling the matcher does
not fullmatch is never routed to the guard at all: the silent-bypass defect
class of the Assignment-20 matcher fix. The wiring must therefore route
every spelling the guard accepts — and no name outside its vocabulary. The
locks below read the guard's vocabulary from its own source at runtime (AST,
read-only), so a guard that grows a spelling reddens this lock until the
matcher follows: the wiring can never be narrower than the guard silently.

The same matcher contract binds the second wiring surface: the local
harness configuration hooks/install.py writes for the session-tool family
(claude-code/zcode) — a repository that installs locally instead of
through the plugin must route the session tools identically, and the
installed pattern is locked EQUAL to the manifest pattern.

Zero external dependencies: Python 3.10+ standard library only.
"""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HOOKS_JSON = REPO_ROOT / "hooks" / "hooks.json"
DISPATCH_PY = REPO_ROOT / "hooks" / "dispatch.py"
INSTALL_PY = REPO_ROOT / "hooks" / "install.py"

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
    # Wave U (d) (owner word «делаем тоже», 2026-12-27): the Workflow family —
    # the mode-gated session-guard vocabulary (route-deny, chain-admit
    # without a target check); the matcher must route every name of it.
    "Workflow",
    "CreateWorkflow",
    "AmendWorkflow",
    "FillWorkflowHole",
    "SaveWorkflow",
    "EvalWorkflowSnippet",
    "GetWorkflowRun",
    "ResumeWorkflowRun",
    "ListWorkflowRuns",
    "ResolveWorkflowQuestion",
    "ListSavedWorkflows",
    "DeferredToolCall",
    "deferred_tool_call",
)
NON_SESSION_TOOLS = ("Bash", "Edit", "Write", "Read", "Glob", "Grep", "Agent")
# Names that must never be routed by the session matcher: the bare word,
# deferred-looking names outside the guard's vocabulary (the guard matches a
# wrapper by exact name, never by substring), and the deferred mechanism's
# own schema-fetching tools, which carry no session call.
NON_DEFERRED_TOOLS = ("deferred", "deferred_invoke", "LocalToolSearch", "ToolSearch")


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


def _guard_wrapper_names() -> tuple[str, ...]:
    """The wrapper spellings the guard accepts, read at runtime from
    `SESSION_WRAPPER_NAMES` in hooks/dispatch.py (AST, read-only).
    Fail-closed: when the constant is gone or no longer a set of strings,
    the lock refuses instead of passing silently."""
    tree = ast.parse(DISPATCH_PY.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        if not any(
            isinstance(target, ast.Name) and target.id == "SESSION_WRAPPER_NAMES"
            for target in node.targets
        ):
            continue
        value = node.value
        if isinstance(value, ast.Call) and value.args:  # frozenset({...})
            value = value.args[0]
        if isinstance(value, (ast.Set, ast.Tuple, ast.List)):
            names = tuple(
                element.value
                for element in value.elts
                if isinstance(element, ast.Constant) and isinstance(element.value, str)
            )
            if names:
                return names
    raise AssertionError(
        "SESSION_WRAPPER_NAMES (a non-empty set of strings) not found in "
        "hooks/dispatch.py — the guard's deferred-wrapper vocabulary moved; "
        "the matcher lock must be re-pinned to it, not dropped"
    )


def _accepted_spellings(lower_name: str) -> tuple[str, ...]:
    """The spellings a harness may deliver that the guard's lowercased
    comparison accepts for one vocabulary entry: the all-lowercase form as
    stored, the PascalCase form per underscore word (`deferred_tool_call` ->
    `DeferredToolCall`), and the capitalized stored form. The guard compares
    `name.lower()` for equality, so every case arrangement of the word is a
    governed call; these are the arrangements a harness vocabulary actually
    uses — the honest boundary of a case-sensitive, engine-safe pattern
    (inline case-insensitive flags are engine-dependent, and engine-dependent
    pattern syntax is exactly what the former matcher died on)."""
    words = lower_name.split("_")
    pascal = "".join(word.capitalize() for word in words)
    return (lower_name, pascal, lower_name.capitalize())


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

    def test_fullmatches_every_deferred_wrapper_spelling_the_guard_accepts(self):
        # The guard governs a deferred call by its wrapper name compared
        # lowercased (SESSION_WRAPPER_NAMES in hooks/dispatch.py); the wiring
        # must route every spelling a harness may deliver for those names —
        # under the host's anchored matcher semantics a spelling the matcher
        # does not fullmatch never reaches the guard, however governed it is.
        for name in _guard_wrapper_names():
            for spelling in _accepted_spellings(name):
                with self.subTest(tool=spelling):
                    self.assertIsNotNone(
                        self.compiled.fullmatch(spelling),
                        f"the session-tool matcher {self.pattern!r} does not "
                        f"fullmatch {spelling!r} — a deferred session call "
                        "arriving under that spelling bypasses the guard "
                        "entirely under the host's anchored matcher semantics",
                    )

    def test_fullmatches_no_deferred_name_outside_the_guard_vocabulary(self):
        # Precision in the other direction: the wiring routes the guard's
        # vocabulary and nothing beyond it. A name the guard would pass
        # through gains nothing from being routed (the session guard is
        # inert for it) and costs a hook run; the bare word and the schema
        # fetchers of the deferred mechanism are not wrapper calls.
        for name in NON_DEFERRED_TOOLS:
            with self.subTest(name=name):
                self.assertIsNone(
                    self.compiled.fullmatch(name),
                    f"the session-tool matcher {self.pattern!r} must not "
                    f"fullmatch {name!r} — it is outside the guard's "
                    "deferred-wrapper vocabulary",
                )

    def test_session_names_and_wrappers_fire_under_search_semantics_too(self):
        # Not every harness tests the matcher anchored: a harness that
        # matches by search must also route the session tools, the Cron
        # tools and every accepted wrapper spelling. One pattern, correct
        # under both matcher-semantics families.
        spellings = list(SESSION_TOOL_NAMES)
        for name in _guard_wrapper_names():
            spellings.extend(_accepted_spellings(name))
        for spelling in spellings:
            with self.subTest(tool=spelling):
                self.assertIsNotNone(
                    self.compiled.search(spelling),
                    f"the session-tool matcher {self.pattern!r} does not "
                    f"fire under search semantics for {spelling!r}",
                )


class _InstallSurfaceCase(unittest.TestCase):
    """Runs the real installer into a temp repo and reads the written config."""

    def setUp(self):
        super().setUp()
        self.root = Path(tempfile.mkdtemp(prefix="mp-matcher-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def _run_install(self, args: list[str]) -> tuple[int, str, str]:
        cmd = [sys.executable, str(INSTALL_PY), *args, "--repo-root", str(self.root)]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        return proc.returncode, proc.stdout, proc.stderr

    def _install(self, harness: str) -> None:
        rc, out, err = self._run_install(["install", "--harness", harness, "--no-git-hook"])
        self.assertEqual(rc, 0, f"install {harness} failed: {err or out}")

    def _pre_tool_use_entries(self) -> list[dict]:
        cfg = json.loads((self.root / ".claude" / "settings.json").read_text(encoding="utf-8"))
        return cfg["hooks"]["PreToolUse"]

    def _session_entry(self, harness: str) -> dict:
        """The single PreToolUse entry whose matcher names session tooling."""
        session_entries = [
            entry
            for entry in self._pre_tool_use_entries()
            if isinstance(entry, dict) and re.search(r"Session|Cron", entry.get("matcher", ""))
        ]
        self.assertEqual(
            len(session_entries),
            1,
            f"install.py must write exactly one session-tool PreToolUse matcher "
            f"for {harness}, found {len(session_entries)}: "
            f"{[e.get('matcher') for e in session_entries]} — without it the "
            "session-tool guard never fires in a locally installed repo, "
            "direct calls and deferred calls alike",
        )
        return session_entries[0]


class TestInstallWrittenSessionMatcher(_InstallSurfaceCase):
    """The local configs install.py writes carry the same matcher contract."""

    def test_install_writes_the_session_matcher_for_the_session_tool_family(self):
        for harness in ("claude-code", "zcode"):
            with self.subTest(harness=harness):
                self._install(harness)
                entry = self._session_entry(harness)
                command = entry["hooks"][0]["command"]
                self.assertIn("hooks/dispatch.py", command)
                self.assertIn("--event pre-tool-use", command)

    def test_installed_matcher_fullmatches_session_names_and_wrappers_only(self):
        self._install("zcode")
        pattern = self._session_entry("zcode")["matcher"]
        compiled = re.compile(pattern)
        for name in SESSION_TOOL_NAMES:
            with self.subTest(tool=name):
                self.assertIsNotNone(compiled.fullmatch(name))
        for name in NON_SESSION_TOOLS:
            with self.subTest(name=name):
                self.assertIsNone(compiled.fullmatch(name))

    def test_installed_matcher_equals_the_plugin_manifest_matcher(self):
        # One contract on both wiring surfaces: the shipped plugin manifest
        # and the locally installed config route the session tools (direct
        # and deferred) identically.
        self._install("claude-code")
        self.assertEqual(
            self._session_entry("claude-code")["matcher"],
            _session_matcher_pattern(),
        )

    def test_reinstall_does_not_duplicate_the_session_matcher(self):
        self._install("zcode")
        self._install("zcode")
        matchers = [
            entry.get("matcher")
            for entry in self._pre_tool_use_entries()
            if isinstance(entry, dict) and re.search(r"Session|Cron", entry.get("matcher", ""))
        ]
        self.assertEqual(len(matchers), 1, f"idempotent reinstall duplicated the session matcher: {matchers}")

    def test_uninstall_removes_the_session_matcher(self):
        self._install("zcode")
        self._session_entry("zcode")  # present after install
        rc, out, err = self._run_install(["uninstall", "--harness", "zcode"])
        self.assertEqual(rc, 0, f"uninstall failed: {err or out}")
        cfg = json.loads((self.root / ".claude" / "settings.json").read_text(encoding="utf-8"))
        entries = cfg.get("hooks", {}).get("PreToolUse", [])
        self.assertFalse(
            any(
                "hooks/dispatch.py" in json.dumps(entry)
                for entry in entries
            ),
            "uninstall must remove the session-tool matcher entry with every "
            f"other Meta-Project entry, left: {entries}",
        )


class TestSubprocessEncodingContract(unittest.TestCase):
    """F4 (the CI-fix leg's recorded follow-up; owner «делаем» 2026-12-28):
    the consumer end of the utf-8 contract across the whole suite.

    The efb25a4 fix hardened the (d)-exposed pair; F4 hardens the rest:
    every `subprocess.run(..., text=True)` under tests/ (run_parallel.py
    included) pins `encoding="utf-8"`, so a target that emits real utf-8
    decodes identically on every host locale. A site without the pin is one
    non-ASCII output away from the windows-3.12 break (run 52110318542):
    the host locale decodes the target's utf-8 bytes as cp1252 — or, on a
    utf8-mode host, a raw cp1252 byte from the target kills the reader
    thread and the capture comes back None.
    """

    def test_the_utf8_consumer_contract_holds_under_a_forced_host_locale(self):
        # The dynamic half — the mechanism the sweep installs: a producer
        # emitting real utf-8 through its own discipline even when the host
        # locale forces cp1252 on its default streams (the efb25a4 pattern),
        # read back verbatim by a consumer that pins utf-8.
        producer = "import sys; sys.stdout.buffer.write('делаем тоже — ок'.encode('utf-8'))"
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "cp1252:backslashreplace"
        proc = subprocess.run(
            [sys.executable, "-c", producer],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "делаем тоже — ок")

        # The static half — the audit invariant itself (the RED before the
        # F4 sweep: the sites it lists): no text=True subprocess call under
        # tests/ may decode with the host locale. tests/test_integrity.py is
        # RED zone (boundaries.md:51 — modifying its checks is equivalent to
        # altering platform specs): its four latent sites ride a sanctioned
        # follow-up, not this sweep — the boundary gate denied them mid-leg
        # and the leg report FLAGs them; the exclusion lifts with that sweep.
        red_zone_exclusions = {"tests/test_integrity.py"}
        lacking = []
        for path in sorted((REPO_ROOT / "tests").rglob("*.py")):
            if path.relative_to(REPO_ROOT).as_posix() in red_zone_exclusions:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                func = getattr(node, "func", None)
                if not isinstance(node, ast.Call) or not isinstance(func, ast.Attribute):
                    continue
                if not (
                    isinstance(func.value, ast.Name)
                    and func.value.id == "subprocess"
                    and func.attr in ("run", "Popen", "check_output", "check_call")
                ):
                    continue
                keywords = {item.arg: item for item in node.keywords if item.arg}
                text_kw = keywords.get("text")
                if not (
                    text_kw is not None
                    and isinstance(text_kw.value, ast.Constant)
                    and text_kw.value.value is True
                ):
                    continue
                enc = keywords.get("encoding")
                if not (
                    enc is not None
                    and isinstance(enc.value, ast.Constant)
                    and enc.value.value == "utf-8"
                ):
                    lacking.append(f"{path.relative_to(REPO_ROOT).as_posix()}:{node.lineno}")
        self.assertEqual(
            lacking,
            [],
            'text=True subprocess calls without encoding="utf-8" — one '
            "non-ASCII output away from the run-52110318542 break: "
            + ", ".join(lacking),
        )


if __name__ == "__main__":
    unittest.main()