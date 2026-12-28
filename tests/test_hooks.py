#!/usr/bin/env python3
"""Canonical domain test suite for Meta-Project thin hooks ecosystem.

Covers:
- hooks/dispatch.py: unified stdlib event dispatcher for all 6 harnesses
- hooks/install.py: idempotent installer, dry-run live verifier, clean uninstaller
- hooks/hooks.json: native Claude Code plugin manifest
- hooks/README.md: protocol documentation

Zero-dependency: Python 3.10+ stdlib only.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class HooksTestBase(unittest.TestCase):
    """Base setup creating a temporary meta-project repository with boundaries."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = Path(self.tmp)
        self.agents_dir = self.root / ".agents"
        self.pk_dir = self.agents_dir / "project_knowledge"
        self.pk_dir.mkdir(parents=True, exist_ok=True)

        # Baseline boundaries.md
        boundaries_content = """# Boundaries

## Green Zone (Unrestricted)
- `tests/**`
- `docs/**`
- `README.md`
- `hooks/**`

## Yellow Zone (Governed)
- `scripts/**`
- `skills/**`
- `.agents/**`

## Red Zone (Protected / Sanitized)
- `scripts/check_boundaries.py`
- `tests/test_integrity.py`
- `.agents/project_knowledge/boundaries.md`
- `LICENSE`
"""
        (self.pk_dir / "boundaries.md").write_text(boundaries_content, encoding="utf-8")
        (self.root / "AGENTS.md").write_text("# Passport\n", encoding="utf-8")

        # Create dummy script files for boundaries and helpers
        (self.root / "scripts").mkdir(parents=True, exist_ok=True)
        (self.root / "scripts" / "check_boundaries.py").write_text("# check_boundaries\n", encoding="utf-8")
        (self.root / "scripts" / "verify_identity.py").write_text("# verify_identity\n", encoding="utf-8")
        (self.root / "README.md").write_text("# Readme\n", encoding="utf-8")
        (self.root / "LICENSE").write_text("MIT\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run_dispatch(self, args: list[str], payload: dict | str, cwd: Path | None = None, env: dict | None = None) -> tuple[int, str, str]:
        run_env = os.environ.copy()
        if env:
            run_env.update(env)
        cmd = [sys.executable, str(REPO_ROOT / "hooks" / "dispatch.py"), *args]
        input_data = json.dumps(payload) if isinstance(payload, dict) else payload
        proc = subprocess.run(
            cmd,
            input=input_data,
            capture_output=True,
            text=True,
            # The utf-8 contract's consumer end (hooks/dispatch.py reconfigures
            # both streams — CI windows-3.12 red run 52110318542).
            encoding="utf-8",
            cwd=str(cwd or self.root),
            env=run_env,
        )
        return proc.returncode, proc.stdout, proc.stderr


class TestHooksDispatchPreToolUse(HooksTestBase):
    """Verification of hooks/dispatch.py pre-tool-use across all 6 harnesses."""

    def test_silent_noop_outside_meta_project_repo(self):
        empty_dir = Path(tempfile.mkdtemp())
        try:
            payload = {"tool_name": "write_file", "tool_input": {"path": "anything.py"}}
            for harness in ["claude-code", "zcode", "cursor", "gemini", "copilot", "codex"]:
                rc, out, err = self._run_dispatch(["--harness", harness, "--event", "pre-tool-use"], payload, cwd=empty_dir)
                self.assertEqual(rc, 0, f"Expected rc=0 for {harness} outside repo")
                # Must be valid json or empty
                if out.strip():
                    data = json.loads(out)
                    if harness in ("claude-code", "zcode"):
                        self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "allow")
                    elif harness == "cursor":
                        self.assertEqual(data["permission"], "allow")
                    elif harness == "gemini":
                        self.assertEqual(data["decision"], "allow")
                    elif harness == "copilot":
                        self.assertEqual(data["permissionDecision"], "allow")
                    elif harness == "codex":
                        self.assertEqual(data["decision"], "allow")
        finally:
            shutil.rmtree(empty_dir, ignore_errors=True)

    def test_green_path_allowed_across_all_harnesses(self):
        payload = {"tool_name": "write_file", "tool_input": {"path": "README.md"}}
        for harness in ["claude-code", "zcode", "cursor", "gemini", "copilot", "codex"]:
            rc, out, err = self._run_dispatch(["--harness", harness, "--event", "pre-tool-use"], payload)
            self.assertEqual(rc, 0, f"Failed for {harness}: err={err}")
            data = json.loads(out)
            if harness in ("claude-code", "zcode"):
                self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "allow")
            elif harness == "cursor":
                self.assertEqual(data["permission"], "allow")
            elif harness == "gemini":
                self.assertEqual(data["decision"], "allow")
            elif harness == "copilot":
                self.assertEqual(data["permissionDecision"], "allow")
            elif harness == "codex":
                self.assertEqual(data["decision"], "allow")

    def test_read_only_tools_always_allowed_even_in_red_zone_adr_15(self):
        """ADR #15: Read-only operations must never be blocked, even in Red Zone."""
        red_targets = [
            ".agents/project_knowledge/boundaries.md",
            "scripts/check_boundaries.py",
            "tests/test_integrity.py",
            "LICENSE",
        ]
        read_tools = [
            "read",
            "read_file",
            "view_file",
            "getfile",
            "view",
            "grep",
            "grep_search",
            "glob",
            "find_by_name",
            "list_dir",
            "ls",
            "search",
        ]
        for target in red_targets:
            for rtool in ["Read", "read_file"]:
                payload = {"tool_name": rtool, "tool_input": {"path": target}}
                for harness in ["claude-code", "zcode", "cursor", "gemini", "copilot", "codex"]:
                    rc, out, err = self._run_dispatch(["--harness", harness, "--event", "pre-tool-use"], payload)
                    self.assertEqual(rc, 0, f"Read tool '{rtool}' on '{target}' failed for {harness}: {err}")
                    data = json.loads(out)
                    if harness in ("claude-code", "zcode"):
                        self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "allow")
                    elif harness == "cursor":
                        self.assertEqual(data["permission"], "allow")
                    elif harness == "gemini":
                        self.assertEqual(data["decision"], "allow")
                    elif harness == "copilot":
                        self.assertEqual(data["permissionDecision"], "allow")
                    elif harness == "codex":
                        self.assertEqual(data["decision"], "allow")

        # Test full spectrum of read tools on a Red Zone file
        for rtool in read_tools:
            payload = {"tool_name": rtool, "tool_input": {"path": "scripts/check_boundaries.py"}}
            rc, out, err = self._run_dispatch(["--harness", "claude-code", "--event", "pre-tool-use"], payload)
            self.assertEqual(rc, 0, f"Tool '{rtool}' failed on Red Zone: {err}")
            data = json.loads(out)
            self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_yellow_path_allowed_default(self):
        payload = {"tool_name": "Edit", "tool_input": {"file_path": "scripts/inspect_meta_project.py"}}
        for harness in ["claude-code", "zcode", "cursor", "gemini", "copilot", "codex"]:
            rc, out, err = self._run_dispatch(["--harness", harness, "--event", "pre-tool-use"], payload)
            self.assertEqual(rc, 0)
            data = json.loads(out)
            if harness in ("claude-code", "zcode"):
                self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "allow")
            elif harness == "cursor":
                self.assertEqual(data["permission"], "allow")
            elif harness == "gemini":
                self.assertEqual(data["decision"], "allow")

    def test_red_path_default_ask_and_explicit_deny_fail_closed(self):
        payload = {"tool_name": "write_file", "tool_input": {"path": "scripts/check_boundaries.py"}}

        # 1. Default (without --red-policy flag) -> ask on interactive harnesses, fail-closed deny/block on others
        for harness in ["claude-code", "zcode", "gemini"]:
            rc, out, err = self._run_dispatch(["--harness", harness, "--event", "pre-tool-use"], payload)
            self.assertEqual(rc, 0, f"Expected default ask rc=0 for {harness}: {err}")
            data = json.loads(out)
            if harness in ("claude-code", "zcode"):
                self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "ask")
            else:
                self.assertEqual(data["decision"], "ask")

        for harness in ["cursor", "copilot", "codex"]:
            rc, out, err = self._run_dispatch(["--harness", harness, "--event", "pre-tool-use"], payload)
            self.assertEqual(rc, 2, f"Expected fail-closed rc=2 for {harness}: {err}")
            data = json.loads(out)
            if harness == "cursor":
                self.assertEqual(data["permission"], "deny")
            elif harness == "copilot":
                self.assertEqual(data["permissionDecision"], "deny")
            elif harness == "codex":
                self.assertEqual(data["decision"], "block")

        # 2. Explicit --red-policy deny -> hard deny on ALL harnesses
        for harness in ["claude-code", "zcode", "cursor", "copilot", "codex"]:
            rc, out, err = self._run_dispatch(
                ["--harness", harness, "--event", "pre-tool-use", "--red-policy", "deny"],
                payload,
            )
            self.assertEqual(rc, 2, f"Expected rc=2 for {harness} with explicit deny")
            data = json.loads(out)
            if harness in ("claude-code", "zcode"):
                self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "deny")
                self.assertIn("Red Zone", data["hookSpecificOutput"]["permissionDecisionReason"])
            elif harness == "cursor":
                self.assertEqual(data["permission"], "deny")
            elif harness == "copilot":
                self.assertEqual(data["permissionDecision"], "deny")
            elif harness == "codex":
                self.assertEqual(data["decision"], "block")

        # Gemini returns rc=0 with decision="deny"
        rc, out, err = self._run_dispatch(
            ["--harness", "gemini", "--event", "pre-tool-use", "--red-policy", "deny"],
            payload,
        )
        self.assertEqual(rc, 0)
        data = json.loads(out)
        self.assertEqual(data["decision"], "deny")
        self.assertIn("Red Zone", data["reason"])

    def test_red_policy_force_ask_across_harnesses(self):
        payload = {"tool_name": "write_file", "tool_input": {"path": "LICENSE"}}

        # Claude Code, ZCode, Gemini -> ask (rc=0)
        for harness in ["claude-code", "zcode"]:
            rc, out, _ = self._run_dispatch(
                ["--harness", harness, "--event", "pre-tool-use", "--red-policy", "force_ask"],
                payload,
            )
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "ask")

        rc_g, out_g, _ = self._run_dispatch(
            ["--harness", "gemini", "--event", "pre-tool-use", "--red-policy", "force_ask"],
            payload,
        )
        self.assertEqual(rc_g, 0)
        self.assertEqual(json.loads(out_g)["decision"], "ask")

        # Antigravity -> exact decision="force_ask" with rc=0
        ag_payload = {
            "conversationId": "conv-force",
            "toolCall": {"id": "tc-f", "name": "edit_file", "args": {"Path": "LICENSE"}},
        }
        rc_ag, out_ag, _ = self._run_dispatch(
            ["--harness", "antigravity", "--event", "pre-tool-use", "--red-policy", "force_ask"],
            ag_payload,
        )
        self.assertEqual(rc_ag, 0)
        self.assertEqual(json.loads(out_ag)["decision"], "force_ask")

        # Cursor, Copilot, Codex -> fail-closed deny/block (rc=2)
        for harness in ["cursor", "copilot", "codex"]:
            rc, out, _ = self._run_dispatch(
                ["--harness", harness, "--event", "pre-tool-use", "--red-policy", "force_ask"],
                payload,
            )
            self.assertEqual(rc, 2)
            data = json.loads(out)
            if harness == "codex":
                self.assertEqual(data["decision"], "block")
            elif harness == "cursor":
                self.assertEqual(data["permission"], "deny")
            else:
                self.assertEqual(data["permissionDecision"], "deny")

    def test_boundaries_directive_overrides_cli_and_ignores_meta_project_json(self):
        base_boundaries = (self.pk_dir / "boundaries.md").read_text(encoding="utf-8")
        ag_payload = {
            "conversationId": "conv-prio",
            "toolCall": {"id": "tc-p", "name": "edit_file", "args": {"Path": "LICENSE"}},
        }
        cc_payload = {"tool_name": "write_file", "tool_input": {"path": "LICENSE"}}

        # 1. boundaries.md "Red-Zone Policy: deny" overrides CLI "--red-policy ask"
        (self.pk_dir / "boundaries.md").write_text(
            "Red-Zone Policy: deny\n\n" + base_boundaries, encoding="utf-8"
        )
        rc_ag, out_ag, _ = self._run_dispatch(
            ["--harness", "antigravity", "--event", "pre-tool-use", "--red-policy", "ask"],
            ag_payload,
        )
        self.assertEqual(rc_ag, 0)
        self.assertEqual(json.loads(out_ag)["decision"], "deny")

        rc_cc, out_cc, _ = self._run_dispatch(
            ["--harness", "claude-code", "--event", "pre-tool-use", "--red-policy", "ask"],
            cc_payload,
        )
        self.assertEqual(rc_cc, 2)
        self.assertEqual(json.loads(out_cc)["hookSpecificOutput"]["permissionDecision"], "deny")

        # 2. Adversarial: meta-project.json in Yellow Zone MUST NOT override Red-Zone Policy: deny
        (self.agents_dir / "meta-project.json").write_text(
            json.dumps({
                "schema_version": "1.1.0",
                "project_id": "test",
                "red_policy": "ask",
                "scenario": {"red_policy": "ask"},
            }),
            encoding="utf-8",
        )
        rc_adv, out_adv, _ = self._run_dispatch(
            ["--harness", "antigravity", "--event", "pre-tool-use", "--red-policy", "ask"],
            ag_payload,
        )
        self.assertEqual(rc_adv, 0)
        self.assertEqual(json.loads(out_adv)["decision"], "deny")

        # 3. META_PROJECT_ALLOW_RED_ZONE=1 still overrides Red-Zone Policy: deny
        rc_ovr, out_ovr, _ = self._run_dispatch(
            ["--harness", "antigravity", "--event", "pre-tool-use", "--red-policy", "ask"],
            ag_payload,
            env={"META_PROJECT_ALLOW_RED_ZONE": "1"},
        )
        self.assertEqual(rc_ovr, 0)
        self.assertEqual(json.loads(out_ovr)["decision"], "allow")

        # 4. boundaries.md "Red-Zone Policy: force_ask" overrides CLI "--red-policy ask"
        (self.pk_dir / "boundaries.md").write_text(
            "Red-Zone Policy: force_ask\n\n" + base_boundaries, encoding="utf-8"
        )
        rc_fa, out_fa, _ = self._run_dispatch(
            ["--harness", "antigravity", "--event", "pre-tool-use", "--red-policy", "ask"],
            ag_payload,
        )
        self.assertEqual(rc_fa, 0)
        self.assertEqual(json.loads(out_fa)["decision"], "force_ask")

        # 5. Invalid directive in boundaries.md ("allow") fails closed to deny even with --red-policy ask
        (self.pk_dir / "boundaries.md").write_text(
            "Red-Zone Policy: allow\n\n" + base_boundaries, encoding="utf-8"
        )
        rc_bad, out_bad, _ = self._run_dispatch(
            ["--harness", "antigravity", "--event", "pre-tool-use", "--red-policy", "ask"],
            ag_payload,
        )
        self.assertEqual(rc_bad, 0)
        self.assertEqual(json.loads(out_bad)["decision"], "deny")

    def test_red_policy_ask_interactive_on_supported_and_fail_closed_on_others(self):
        payload = {"tool_name": "write_file", "tool_input": {"path": "LICENSE"}}

        # Supported: claude-code, zcode, gemini -> ask
        for harness in ["claude-code", "zcode"]:
            rc, out, err = self._run_dispatch(
                ["--harness", harness, "--event", "pre-tool-use", "--red-policy", "ask"],
                payload,
            )
            self.assertEqual(rc, 0)
            data = json.loads(out)
            self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "ask")

        rc, out, err = self._run_dispatch(
            ["--harness", "gemini", "--event", "pre-tool-use", "--red-policy", "ask"],
            payload,
        )
        self.assertEqual(rc, 0)
        data = json.loads(out)
        self.assertEqual(data["decision"], "ask")

        # Fail-closed degradation to deny on cursor, copilot, codex even with --red-policy ask
        for harness in ["cursor", "copilot", "codex"]:
            rc, out, err = self._run_dispatch(
                ["--harness", harness, "--event", "pre-tool-use", "--red-policy", "ask"],
                payload,
            )
            self.assertEqual(rc, 2, f"Expected fail-closed rc=2 on {harness} with --red-policy ask")
            data = json.loads(out)
            if harness == "cursor":
                self.assertEqual(data["permission"], "deny")
            elif harness == "copilot":
                self.assertEqual(data["permissionDecision"], "deny")
            elif harness == "codex":
                self.assertEqual(data["decision"], "block")

    def test_red_zone_environment_override(self):
        payload = {"tool_name": "write_file", "tool_input": {"path": "LICENSE"}}
        env = {"META_PROJECT_ALLOW_RED_ZONE": "1"}
        for harness in ["claude-code", "zcode", "cursor", "gemini", "copilot", "codex"]:
            rc, out, err = self._run_dispatch(
                ["--harness", harness, "--event", "pre-tool-use"],
                payload,
                env=env,
            )
            self.assertEqual(rc, 0, f"Expected rc=0 with env override on {harness}")
            data = json.loads(out)
            if harness in ("claude-code", "zcode"):
                self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "allow")
            elif harness == "cursor":
                self.assertEqual(data["permission"], "allow")
            elif harness == "gemini":
                self.assertEqual(data["decision"], "allow")

    def test_path_key_normalization_candidates(self):
        candidates = [
            {"file_path": "README.md"},
            {"path": "README.md"},
            {"TargetFile": "README.md"},
            {"target_file": "README.md"},
            {"AbsolutePath": str(self.root / "README.md")},
            {"Path": "README.md"},
            {"file": "README.md"},
        ]
        for c in candidates:
            payload = {"tool_name": "edit", "tool_input": c}
            rc, out, err = self._run_dispatch(["--harness", "claude-code", "--event", "pre-tool-use"], payload)
            self.assertEqual(rc, 0, f"Candidate key {c} failed: {err}")
            data = json.loads(out)
            self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_codex_apply_patch_multi_file_most_restrictive_wins(self):
        # 1 Green (README.md) + 1 Red (LICENSE) -> must be blocked
        patch_text = """*** Update File: README.md
--- README.md
+++ README.md
@@ -1 +1 @@
-# Readme
+# Readme Updated
*** Update File: LICENSE
--- LICENSE
+++ LICENSE
@@ -1 +1 @@
-MIT
+Apache
"""
        payload = {"tool_name": "apply_patch", "tool_input": {"patch": patch_text}}
        rc, out, err = self._run_dispatch(["--harness", "codex", "--event", "pre-tool-use"], payload)
        self.assertEqual(rc, 2)
        data = json.loads(out)
        self.assertEqual(data["decision"], "block")

        # Only Green files -> allowed
        green_patch = """*** Update File: README.md
--- README.md
+++ README.md
@@ -1 +1 @@
-# Readme
+# Readme Green
"""
        payload_green = {"tool_name": "apply_patch", "tool_input": {"patch": green_patch}}
        rc, out, err = self._run_dispatch(["--harness", "codex", "--event", "pre-tool-use"], payload_green)
        self.assertEqual(rc, 0)
        data = json.loads(out)
        self.assertEqual(data["decision"], "allow")

    # -- Lane R FIX 1 (packet h-123da623e6a3): the apply_patch command
    # format and the fail-closed discriminator. The DOCUMENTED Codex
    # apply_patch is a freeform grammar tool (lark "start: begin_patch
    # hunk+ end_patch", "do not wrap the patch in JSON" -
    # codex-rs/core/src/tools/handlers/apply_patch_spec.rs) whose body
    # rides tool_input.command. Pre-fix the parser read only patch/input,
    # so a command-format mutation extracted ZERO paths and fell into the
    # non-file allow branch - fail-OPEN.

    def test_codex_apply_patch_command_format_blocks_like_standard(self):
        # The auditor's exact discriminator: the SAME two-file zone change
        # (README.md Green + LICENSE Red) in the documented command format
        # must block exactly like the standard patch format above.
        command_text = (
            "*** Begin Patch\n"
            "*** Update File: README.md\n"
            "@@\n"
            "-# Readme\n"
            "+# Readme Updated\n"
            "*** Update File: LICENSE\n"
            "@@\n"
            "-MIT\n"
            "+Apache\n"
            "*** End Patch\n"
        )
        payload = {"tool_name": "apply_patch", "tool_input": {"command": command_text}}
        rc, out, err = self._run_dispatch(["--harness", "codex", "--event", "pre-tool-use"], payload)
        self.assertEqual(
            rc, 2,
            f"the command format must block like the standard one: {err}",
        )
        data = json.loads(out)
        self.assertEqual(data["decision"], "block")

    def test_codex_apply_patch_command_format_green_only_allowed(self):
        # The parsing leg, not a blanket block: a green-only command-format
        # patch still passes.
        command_text = (
            "*** Begin Patch\n"
            "*** Update File: README.md\n"
            "@@\n"
            "-# Readme\n"
            "+# Readme Green\n"
            "*** End Patch\n"
        )
        payload = {"tool_name": "apply_patch", "tool_input": {"command": command_text}}
        rc, out, err = self._run_dispatch(["--harness", "codex", "--event", "pre-tool-use"], payload)
        self.assertEqual(rc, 0, f"a green-only command patch must pass: {err}")
        data = json.loads(out)
        self.assertEqual(data["decision"], "allow")

    def test_add_delete_and_update_forms_all_land_in_command_format(self):
        # A multi-file patch crossing zones in the command format: Add
        # (docs/, Green) + Delete (README.md, Green) + Update (LICENSE, Red)
        # - all three file forms must land and the most restrictive wins.
        command_text = (
            "*** Begin Patch\n"
            "*** Add File: docs/added.md\n"
            "+content\n"
            "*** Delete File: README.md\n"
            "*** Update File: LICENSE\n"
            "@@\n"
            "-MIT\n"
            "+Apache\n"
            "*** End Patch\n"
        )
        payload = {"tool_name": "apply_patch", "tool_input": {"command": command_text}}
        rc, out, err = self._run_dispatch(["--harness", "codex", "--event", "pre-tool-use"], payload)
        self.assertEqual(rc, 2, f"the red Update File must govern: {err}")
        data = json.loads(out)
        self.assertEqual(data["decision"], "block")

    def test_unparseable_file_request_fails_closed(self):
        # apply_patch naming a file mutation with an empty or missing patch
        # body: zero parsed paths must BLOCK (fail-closed), never fall into
        # the non-file allow branch.
        for tool_input in (
            {"patch": ""},
            {"patch": "   \n  \n"},
            {"command": ""},
            {},
        ):
            payload = {"tool_name": "apply_patch", "tool_input": tool_input}
            rc, out, err = self._run_dispatch(
                ["--harness", "codex", "--event", "pre-tool-use"], payload
            )
            self.assertEqual(
                rc, 2,
                f"an unparseable apply_patch request must fail closed "
                f"({tool_input!r}): {err}",
            )
            data = json.loads(out)
            self.assertEqual(data["decision"], "block")

    def test_malformed_patch_body_fails_closed(self):
        # Patch markers present but no parsable File: line - a file request
        # we could not parse must BLOCK, never allow.
        payload = {
            "tool_name": "apply_patch",
            "tool_input": {"patch": "*** Begin Patch\n*** End Patch\n"},
        }
        rc, out, err = self._run_dispatch(["--harness", "codex", "--event", "pre-tool-use"], payload)
        self.assertEqual(rc, 2, f"a marker-only patch body must fail closed: {err}")
        data = json.loads(out)
        self.assertEqual(data["decision"], "block")

    def test_non_file_tools_still_allowed(self):
        # The discriminator's other side: tools with no mutation name and no
        # patch shape keep the allow branch.
        for payload in (
            {"tool_name": "bash", "tool_input": {"command": "ls -la && git status"}},
            {"tool_name": "search", "tool_input": {"query": "boundary"}},
            {"tool_name": "read_file", "tool_input": {"path": "README.md"}},
        ):
            rc, out, err = self._run_dispatch(["--harness", "codex", "--event", "pre-tool-use"], payload)
            self.assertEqual(
                rc, 0,
                f"non-file tool {payload['tool_name']!r} must stay allowed: {err}",
            )
            data = json.loads(out)
            self.assertEqual(data["decision"], "allow")

    def test_gemini_strict_stdout_purity(self):
        payload = {"tool_name": "write_file", "tool_input": {"path": "scripts/check_boundaries.py"}}
        rc, out, err = self._run_dispatch(["--harness", "gemini", "--event", "pre-tool-use"], payload)
        self.assertEqual(rc, 0)
        out_stripped = out.strip()
        self.assertTrue(out_stripped.startswith("{"), "Gemini stdout must start with {")
        self.assertTrue(out_stripped.endswith("}"), "Gemini stdout must end with }")
        # Ensure it is exactly one JSON object
        data = json.loads(out_stripped)
        self.assertIn("decision", data)

    def test_fail_closed_on_corrupted_boundaries_or_malformed_json(self):
        # Malformed JSON payload
        rc, out, err = self._run_dispatch(["--harness", "claude-code", "--event", "pre-tool-use"], "NOT_JSON")
        self.assertEqual(rc, 2)
        data = json.loads(out)
        self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "deny")

        # Corrupted boundaries.md inside repo
        (self.pk_dir / "boundaries.md").write_text("", encoding="utf-8")  # empty or invalid
        payload = {"tool_name": "write_file", "tool_input": {"path": "README.md"}}
        rc, out, err = self._run_dispatch(["--harness", "claude-code", "--event", "pre-tool-use"], payload)
        self.assertEqual(rc, 2)
        data = json.loads(out)
        self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "deny")


class TestHooksDispatchReadGate(HooksTestBase):
    """Verification of opt-in --with-read-gate and post-tool-use logging."""

    def test_read_gate_blocks_yellow_until_boundaries_read(self):
        session_id = "test-session-123"
        payload_write = {
            "session_id": session_id,
            "tool_name": "write_file",
            "tool_input": {"path": "scripts/verify_identity.py"},
        }

        # 1. First write attempt without having read boundaries.md -> DENY
        rc, out, err = self._run_dispatch(
            ["--harness", "claude-code", "--event", "pre-tool-use", "--with-read-gate"],
            payload_write,
        )
        self.assertEqual(rc, 2)
        data = json.loads(out)
        self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("boundaries.md", data["hookSpecificOutput"]["permissionDecisionReason"])

        # 2. Simulate post-tool-use read of boundaries.md
        payload_read = {
            "session_id": session_id,
            "tool_name": "read_file",
            "tool_input": {"path": ".agents/project_knowledge/boundaries.md"},
        }
        rc_read, out_read, _ = self._run_dispatch(
            ["--harness", "claude-code", "--event", "post-tool-use", "--with-read-gate"],
            payload_read,
        )
        self.assertEqual(rc_read, 0)

        # 3. Second write attempt -> ALLOW
        rc2, out2, err2 = self._run_dispatch(
            ["--harness", "claude-code", "--event", "pre-tool-use", "--with-read-gate"],
            payload_write,
        )
        self.assertEqual(rc2, 0, f"Expected allow after read: {err2}")
        data2 = json.loads(out2)
        self.assertEqual(data2["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_e2e_read_gate_lifecycle_no_deadlock(self):
        """ADR #15: PreToolUse on boundaries.md must succeed so agent can read boundaries.md to unblock yellow writes."""
        session_id = "e2e-no-deadlock-session"

        # 1. PreToolUse on boundaries.md (Red Zone) with tool_name="Read" -> MUST BE ALLOWED (no deadlock)
        payload_read_pre = {
            "session_id": session_id,
            "tool_name": "Read",
            "tool_input": {"path": ".agents/project_knowledge/boundaries.md"},
        }
        rc_pre, out_pre, err_pre = self._run_dispatch(
            ["--harness", "claude-code", "--event", "pre-tool-use", "--with-read-gate"],
            payload_read_pre,
        )
        self.assertEqual(rc_pre, 0, f"PreToolUse on boundaries.md failed: {err_pre}")
        d_pre = json.loads(out_pre)
        self.assertEqual(d_pre["hookSpecificOutput"]["permissionDecision"], "allow")

        # 2. PostToolUse on boundaries.md with tool_name="Read" -> records in journal
        rc_post, out_post, _ = self._run_dispatch(
            ["--harness", "claude-code", "--event", "post-tool-use", "--with-read-gate"],
            payload_read_pre,
        )
        self.assertEqual(rc_post, 0)

        # 3. PreToolUse on Yellow file with tool_name="Edit" -> ALLOWED because boundaries.md is in journal
        payload_write = {
            "session_id": session_id,
            "tool_name": "Edit",
            "tool_input": {"path": "scripts/inspect_meta_project.py"},
        }
        rc_w, out_w, err_w = self._run_dispatch(
            ["--harness", "claude-code", "--event", "pre-tool-use", "--with-read-gate"],
            payload_write,
        )
        self.assertEqual(rc_w, 0, f"Yellow write failed after reading boundaries: {err_w}")
        d_w = json.loads(out_w)
        self.assertEqual(d_w["hookSpecificOutput"]["permissionDecision"], "allow")


class TestHooksDispatchSessionStart(HooksTestBase):
    """Verification of hooks/dispatch.py session-start event."""

    def test_session_start_read_only_and_budget_le_4000(self):
        # Create minimal meta-project.json and tasks.md
        meta_json = {
            "schema_version": "1.0",
            "project_id": "test-proj",
            "installations": {"ag-main": {"harness": "antigravity", "status": "active"}},
        }
        (self.agents_dir / "meta-project.json").write_text(json.dumps(meta_json), encoding="utf-8")
        (self.pk_dir / "tasks.md").write_text("# Active Tasks\n- [ ] Unverified hypothesis: bug X\n", encoding="utf-8")

        for harness in ["claude-code", "zcode", "cursor", "gemini", "copilot", "codex"]:
            rc, out, err = self._run_dispatch(["--harness", harness, "--event", "session-start"], {})
            self.assertEqual(rc, 0, f"Failed for {harness}: {err}")
            data = json.loads(out)
            context = ""
            if harness in ("claude-code", "zcode", "codex"):
                # Lane R FIX 2 (packet h-123da623e6a3): codex joins the
                # hookSpecificOutput shape per its generated output schema
                # (session-start.command.output.schema.json: top-level
                # additionalProperties false; hookSpecificOutput.hookEventName
                # is a REQUIRED const "SessionStart" - the top-level
                # additionalContext the code used is not in the schema).
                context = data["hookSpecificOutput"]["additionalContext"]
                if harness == "codex":
                    self.assertEqual(
                        data["hookSpecificOutput"]["hookEventName"], "SessionStart",
                        "the codex schema requires the hookEventName const",
                    )
            elif harness == "gemini":
                # Gemini doc (geminicli.com/docs/hooks/reference/,
                # #sessionstart): hookSpecificOutput.additionalContext is the
                # injection channel ("Injected as the first turn in history");
                # systemMessage is a SEPARATE user-visible field and no
                # longer carries the context.
                context = data["hookSpecificOutput"]["additionalContext"]
            else:
                context = data["additionalContext"]

            self.assertTrue(len(context) > 0, f"Context empty for {harness}")
            self.assertLessEqual(len(context), 4000, f"Context exceeded 4000 chars for {harness}")


class TestHooksInstallLifecycle(HooksTestBase):
    """Verification of hooks/install.py install, verify, and uninstall."""

    def _run_install(self, args: list[str]) -> tuple[int, str, str]:
        cmd = [sys.executable, str(REPO_ROOT / "hooks" / "install.py"), *args, "--repo-root", str(self.root)]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        return proc.returncode, proc.stdout, proc.stderr

    def test_save_json_atomic_emits_lf_bytes(self):
        """A67 Leg-A (OBS-0185, the adjudicated one-liner): the installer's
        ONLY writer normalizes to LF - the byte-level pin (the
        test_handoff_channel test_4a precedent), platform-INDEPENDENT: it
        asserts the output FORM, not platform behavior, so the contract
        holds on every host (RED deterministic on Win32 against the
        pre-fix writer, which emitted the platform-default CRLF)."""
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "hooks_install_under_test", REPO_ROOT / "hooks" / "install.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        target = self.root / "cfg" / "settings.json"
        payload = {"hooks": {"SessionStart": [{"type": "command"}]},
                   "nested": {"k": "v"}}
        module._save_json_atomic(target, payload)

        raw = target.read_bytes()
        self.assertNotIn(
            b"\r", raw,
            "the installer writer must emit LF bytes on every platform "
            "(OBS-0185 - the repo tree is LF-normalized)",
        )
        self.assertEqual(
            json.loads(raw.decode("utf-8")), payload,
            "the LF bytes must round-trip the payload",
        )
        self.assertTrue(raw.endswith(b"\n"), "the trailing newline stands")

    def _load_install_module(self):
        """Load hooks/install.py by path (the Leg-A pin's idiom)."""
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "hooks_install_under_test", REPO_ROOT / "hooks" / "install.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_get_config_path_degrades_to_the_builtin_table(self):
        """A67 Item B (Q1=A): with the leaf loader degraded (None), the
        config-path mapping falls back to install.py's built-in table —
        the SAME mapping for all 7 harnesses, the loader consulted on
        every call (the consumption edge the optional_requires bucket
        declares)."""
        module = self._load_install_module()
        calls: list[str] = []

        def _degraded_loader(name, repo_root=None):
            calls.append(name)
            return None

        module._load_shared = _degraded_loader
        expected = {
            "claude-code": self.root / ".claude" / "settings.json",
            "zcode": self.root / ".claude" / "settings.json",
            "cursor": self.root / ".cursor" / "hooks.json",
            "gemini": self.root / ".gemini" / "settings.json",
            "copilot": self.root / ".github" / "hooks" / "meta-project.json",
            "codex": self.root / ".codex" / "hooks.json",
            "antigravity": self.root / ".agents" / "hooks.json",
        }
        for harness, want in expected.items():
            self.assertEqual(
                module._get_config_path(self.root, harness), want,
                f"the degraded mapping drifted for {harness}")
        self.assertIsNone(module._get_config_path(self.root, "no-such-harness"))
        self.assertEqual(
            calls, ["_harness_configs"] * (len(expected) + 1),
            "the loader must be consulted on every _get_config_path call "
            "(the consumption edge; degradation is its None return)")

    def test_get_config_path_consumes_the_leaf_with_equivalent_mapping(self):
        """A67 Item B (Q1=A): the REAL loader resolves
        scripts/_harness_configs.py — the consumed mapping equals the
        built-in fallback for all 7 harnesses (no drift between the two
        sources: the leaf is the unified source, the fallback its mirror)."""
        module = self._load_install_module()
        loader = getattr(module, "_load_shared", None)
        self.assertIsNotNone(
            loader, "install.py must expose the _load_shared loader (Q1=A)")
        leaf = loader("_harness_configs")
        self.assertIsNotNone(leaf, "the framework leaf must resolve from hooks/")
        self.assertTrue(hasattr(leaf, "HARNESS_CONFIG_PATHS"))

        degraded = self._load_install_module()
        degraded._load_shared = lambda name, repo_root=None: None
        for harness in ["claude-code", "zcode", "cursor", "gemini",
                        "copilot", "codex", "antigravity"]:
            self.assertEqual(
                module._get_config_path(self.root, harness),
                degraded._get_config_path(self.root, harness),
                f"the leaf-consumed and fallback mappings must agree "
                f"for {harness}")

    def test_leaf_mapping_builder_rejects_malformed_shapes(self):
        """A67 Item B adversarial: the mapping builder degrades (None) on
        every malformed leaf shape — absent module, missing attribute,
        non-list table, malformed pair, non-str pair, empty table — so
        _get_config_path falls back instead of crashing."""
        module = self._load_install_module()
        builder = getattr(module, "_mapping_from_leaf", None)
        self.assertIsNotNone(
            builder, "install.py must expose _mapping_from_leaf (Q1=A)")

        class _NoAttr:
            pass

        class _BadTable:
            HARNESS_CONFIG_PATHS = "not-a-list"

        class _ShortPair:
            HARNESS_CONFIG_PATHS = [("claude-code",)]

        class _NonStrPair:
            HARNESS_CONFIG_PATHS = [(1, 2)]

        class _Empty:
            HARNESS_CONFIG_PATHS = []

        self.assertIsNone(builder(None), "an absent module degrades")
        self.assertIsNone(builder(_NoAttr()), "a missing attribute degrades")
        self.assertIsNone(builder(_BadTable()), "a non-list table degrades")
        self.assertIsNone(builder(_ShortPair()), "a malformed pair degrades")
        self.assertIsNone(builder(_NonStrPair()), "a non-str pair degrades")
        self.assertIsNone(builder(_Empty()), "an empty table degrades")

        real_leaf = module._load_shared("_harness_configs")
        self.assertIsNotNone(real_leaf)
        mapping = builder(real_leaf)
        self.assertEqual(mapping.get("zcode"), ".claude/settings.json")
        self.assertEqual(len(mapping), 7, "the real leaf maps all 7 names")

    def test_manifest_declares_the_leaf_as_optional_companion(self):
        """A67 Item B: the declaration lock's vocabulary — install.py's
        dynamic _load_shared edge to scripts/_harness_configs.py is
        declared in optional_requires (the degrading-companion bucket:
        the built-in table is the graceful degradation)."""
        manifest = json.loads(
            (REPO_ROOT / "templates" / "release_manifest.json").read_text(
                encoding="utf-8"))
        entry = next(c for c in manifest["components"]
                     if c["path"] == "hooks/install.py")
        self.assertIn(
            "scripts/_harness_configs.py",
            entry.get("optional_requires") or [],
            "the dynamic leaf edge must be declared in optional_requires")

    def test_install_verify_uninstall_across_harnesses(self):
        for harness in ["claude-code", "cursor", "gemini", "copilot", "codex"]:
            # 1. Install
            rc, out, err = self._run_install(["install", "--harness", harness, "--no-git-hook"])
            self.assertEqual(rc, 0, f"Install failed for {harness}: {err}")

            # 2. Verify
            rc_v, out_v, err_v = self._run_install(["verify", "--harness", harness])
            self.assertEqual(rc_v, 0, f"Verify failed for {harness}: {err_v}")

            # 3. Uninstall
            rc_u, out_u, err_u = self._run_install(["uninstall", "--harness", harness])
            self.assertEqual(rc_u, 0, f"Uninstall failed for {harness}: {err_u}")

    def test_install_preserves_pre_existing_user_hooks(self):
        claude_dir = self.root / ".claude"
        claude_dir.mkdir(parents=True, exist_ok=True)
        user_config = {
            "my_custom_key": 123,
            "hooks": {
                "PreToolUse": [{"command": "echo user_pre"}],
                "PostToolUse": [{"command": "echo user_post"}],
            },
        }
        (claude_dir / "settings.json").write_text(json.dumps(user_config), encoding="utf-8")

        # Install claude-code
        rc, out, err = self._run_install(["install", "--harness", "claude-code", "--no-git-hook"])
        self.assertEqual(rc, 0)

        # Check that user hooks and custom keys are preserved
        updated = json.loads((claude_dir / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(updated["my_custom_key"], 123)
        flat_commands = [h.get("command") for h in updated["hooks"]["PreToolUse"] if "command" in h]
        nested_commands = [
            sh.get("command")
            for h in updated["hooks"]["PreToolUse"]
            if "hooks" in h
            for sh in h["hooks"]
        ]
        self.assertIn("echo user_pre", flat_commands)
        self.assertTrue(any("hooks/dispatch.py" in cmd for cmd in nested_commands if cmd))

        # Uninstall claude-code
        rc_u, _, _ = self._run_install(["uninstall", "--harness", "claude-code"])
        self.assertEqual(rc_u, 0)

        restored = json.loads((claude_dir / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(restored["my_custom_key"], 123)
        restored_flat = [h.get("command") for h in restored.get("hooks", {}).get("PreToolUse", []) if "command" in h]
        restored_nested = [
            sh.get("command")
            for h in restored.get("hooks", {}).get("PreToolUse", [])
            if "hooks" in h
            for sh in h["hooks"]
        ]
        self.assertIn("echo user_pre", restored_flat)
        self.assertFalse(any("hooks/dispatch.py" in cmd for cmd in restored_nested if cmd))

    def test_install_fails_closed_on_corrupted_json(self):
        cursor_dir = self.root / ".cursor"
        cursor_dir.mkdir(parents=True, exist_ok=True)
        (cursor_dir / "hooks.json").write_text("CORRUPTED_NOT_JSON{", encoding="utf-8")

        rc, out, err = self._run_install(["install", "--harness", "cursor", "--no-git-hook"])
        self.assertNotEqual(rc, 0, "Install must fail closed on corrupted JSON")
        # Content must not be overwritten
        self.assertEqual((cursor_dir / "hooks.json").read_text(encoding="utf-8"), "CORRUPTED_NOT_JSON{")

    def test_hooks_manifest_nested_schema(self):
        manifest_path = REPO_ROOT / "hooks" / "hooks.json"
        self.assertTrue(manifest_path.is_file())
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        hooks = data.get("hooks", {})

        # SessionStart
        start_entries = hooks.get("SessionStart", [])
        self.assertEqual(len(start_entries), 1)
        self.assertIn("hooks", start_entries[0])
        self.assertEqual(start_entries[0]["hooks"][0]["type"], "command")
        self.assertIn("dispatch.py", start_entries[0]["hooks"][0]["command"])

        # PreToolUse
        pre_entries = hooks.get("PreToolUse", [])
        self.assertGreaterEqual(len(pre_entries), 1)
        edit_entries = [e for e in pre_entries if e.get("matcher") == "Edit|Write|MultiEdit"]
        self.assertEqual(len(edit_entries), 1)
        self.assertIn("hooks", edit_entries[0])
        self.assertEqual(edit_entries[0]["hooks"][0]["type"], "command")
        self.assertIn("dispatch.py", edit_entries[0]["hooks"][0]["command"])

    def test_install_nested_schemas_and_attributes(self):
        # 1. Claude Code
        rc, _, err = self._run_install(["install", "--harness", "claude-code", "--no-git-hook"])
        self.assertEqual(rc, 0, f"Claude install failed: {err}")
        claude_cfg = json.loads((self.root / ".claude" / "settings.json").read_text(encoding="utf-8"))
        pre_claude = claude_cfg["hooks"]["PreToolUse"]
        self.assertEqual(pre_claude[0]["matcher"], "Edit|Write|MultiEdit")
        self.assertEqual(pre_claude[0]["hooks"][0]["type"], "command")
        self.assertIn("hooks/dispatch.py", pre_claude[0]["hooks"][0]["command"])
        start_claude = claude_cfg["hooks"]["SessionStart"]
        self.assertEqual(start_claude[0]["hooks"][0]["type"], "command")
        self.assertNotIn("PostToolUse", claude_cfg["hooks"], "PostToolUse must NOT be created when with_read_gate=False")

        # 2. Gemini
        rc, _, err = self._run_install(["install", "--harness", "gemini", "--no-git-hook"])
        self.assertEqual(rc, 0, f"Gemini install failed: {err}")
        gemini_cfg = json.loads((self.root / ".gemini" / "settings.json").read_text(encoding="utf-8"))
        before_gemini = gemini_cfg["hooks"]["BeforeTool"]
        self.assertEqual(before_gemini[0]["matcher"], "write_file|replace|replace_string|edit_file")
        self.assertEqual(before_gemini[0]["hooks"][0]["type"], "command")
        self.assertEqual(before_gemini[0]["hooks"][0]["name"], "meta-project-boundary-gate")
        start_gemini = gemini_cfg["hooks"]["SessionStart"]
        self.assertEqual(start_gemini[0]["matcher"], "startup")
        self.assertEqual(start_gemini[0]["hooks"][0]["name"], "meta-project-session-start")
        self.assertNotIn("AfterTool", gemini_cfg["hooks"], "AfterTool must NOT be created when with_read_gate=False")

        # 3. Codex
        rc, _, err = self._run_install(["install", "--harness", "codex", "--no-git-hook"])
        self.assertEqual(rc, 0, f"Codex install failed: {err}")
        codex_cfg = json.loads((self.root / ".codex" / "hooks.json").read_text(encoding="utf-8"))
        pre_codex = codex_cfg["hooks"]["PreToolUse"]
        self.assertEqual(pre_codex[0]["matcher"], "apply_patch|Write|Edit")
        self.assertEqual(pre_codex[0]["hooks"][0]["type"], "command")
        start_codex = codex_cfg["hooks"]["SessionStart"]
        self.assertEqual(start_codex[0]["hooks"][0]["type"], "command")

        # 4. Copilot
        rc, _, err = self._run_install(["install", "--harness", "copilot", "--no-git-hook"])
        self.assertEqual(rc, 0, f"Copilot install failed: {err}")
        copilot_cfg = json.loads((self.root / ".github" / "hooks" / "meta-project.json").read_text(encoding="utf-8"))
        for ev in ["preToolUse", "sessionStart"]:
            for entry in copilot_cfg["hooks"][ev]:
                self.assertEqual(entry.get("type"), "command", f"Copilot entry missing type='command' in {ev}")
                self.assertIn("bash", entry)
                self.assertIn("powershell", entry)

        # 5. Cursor
        rc, _, err = self._run_install(["install", "--harness", "cursor", "--no-git-hook"])
        self.assertEqual(rc, 0, f"Cursor install failed: {err}")
        cursor_cfg = json.loads((self.root / ".cursor" / "hooks.json").read_text(encoding="utf-8"))
        pre_cursor = cursor_cfg["hooks"]["preToolUse"]
        self.assertEqual(pre_cursor[0]["matcher"], "Write|Edit|StrReplace")
        self.assertTrue(pre_cursor[0].get("failClosed"))
        self.assertNotIn("postToolUse", cursor_cfg["hooks"], "postToolUse must NOT be created when with_read_gate=False")

    def test_install_with_read_gate_adds_post_tool_use(self):
        rc, _, err = self._run_install(["install", "--harness", "claude-code", "--with-read-gate", "--no-git-hook"])
        self.assertEqual(rc, 0)
        claude_cfg = json.loads((self.root / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertIn("PostToolUse", claude_cfg["hooks"])
        post_entry = claude_cfg["hooks"]["PostToolUse"][0]
        self.assertEqual(post_entry["matcher"], "Read")
        self.assertEqual(post_entry["hooks"][0]["type"], "command")
        self.assertIn("--with-read-gate", post_entry["hooks"][0]["command"])

    def test_preserve_neighbor_user_hook_inside_same_matcher(self):
        claude_dir = self.root / ".claude"
        claude_dir.mkdir(parents=True, exist_ok=True)
        user_cfg = {
            "hooks": {
                "PreToolUse": [
                    {
                        "matcher": "Edit|Write|MultiEdit",
                        "hooks": [
                            {"type": "command", "command": "echo neighbor_user_hook"}
                        ],
                    }
                ]
            }
        }
        (claude_dir / "settings.json").write_text(json.dumps(user_cfg), encoding="utf-8")

        # Install claude-code
        rc, _, err = self._run_install(["install", "--harness", "claude-code", "--no-git-hook"])
        self.assertEqual(rc, 0)

        cfg_after_install = json.loads((claude_dir / "settings.json").read_text(encoding="utf-8"))
        pre_hooks = cfg_after_install["hooks"]["PreToolUse"][0]["hooks"]
        commands = [h.get("command") for h in pre_hooks]
        self.assertIn("echo neighbor_user_hook", commands)
        self.assertTrue(any("hooks/dispatch.py" in cmd for cmd in commands if cmd))

        # Uninstall claude-code
        rc_u, _, _ = self._run_install(["uninstall", "--harness", "claude-code"])
        self.assertEqual(rc_u, 0)

        cfg_after_uninstall = json.loads((claude_dir / "settings.json").read_text(encoding="utf-8"))
        pre_hooks_restored = cfg_after_uninstall["hooks"]["PreToolUse"][0]["hooks"]
        restored_commands = [h.get("command") for h in pre_hooks_restored]
        self.assertIn("echo neighbor_user_hook", restored_commands)
        self.assertFalse(any("hooks/dispatch.py" in cmd for cmd in restored_commands if cmd))

    def test_install_all_no_collision_on_claude_settings(self):
        rc, _, err = self._run_install(["install", "--harness", "all", "--no-git-hook"])
        self.assertEqual(rc, 0, f"install all failed: {err}")

        claude_cfg = json.loads((self.root / ".claude" / "settings.json").read_text(encoding="utf-8"))
        pre_list = claude_cfg["hooks"]["PreToolUse"]
        # Exactly 1 matcher block for Edit|Write|MultiEdit and 1 for Bash without duplication
        edit_matchers = [b for b in pre_list if b.get("matcher") == "Edit|Write|MultiEdit"]
        self.assertEqual(len(edit_matchers), 1)
        meta_hooks = [h for h in edit_matchers[0]["hooks"] if "hooks/dispatch.py" in str(h.get("command", ""))]
        self.assertEqual(len(meta_hooks), 1, "Expected exactly 1 meta-project hook entry without duplicate/collision")

        bash_matchers = [b for b in pre_list if b.get("matcher") == "Bash"]
        self.assertEqual(len(bash_matchers), 1)

    def test_verify_includes_probe_4_adr_15(self):
        rc_i, _, _ = self._run_install(["install", "--harness", "claude-code", "--no-git-hook"])
        self.assertEqual(rc_i, 0)

        rc_v, out_v, err_v = self._run_install(["verify", "--harness", "claude-code"])
        self.assertEqual(rc_v, 0, f"Verify failed: {err_v}")

        rc_z, out_z, _ = self._run_install(["verify", "--harness", "zcode"])
        self.assertEqual(rc_z, 0)
        self.assertIn("Confirm live hook execution inside an actual ZCode Desktop session", out_z)


class TestWaveZ32SessionStart(HooksTestBase):
    """Wave Z3.2: SessionStart target_harness detection, runtime installation resolution, triage, compact, grounding."""

    def test_session_start_detects_zcode_host_and_active_installation(self):
        (self.root / "AGENTS.md").write_text("# Project Passport: Test\n## 1. Concept\nNorth Stars\n", encoding="utf-8")
        meta_json = {
            "schema_version": "1.1.0",
            "project_id": "test-zcode-project",
            "installations": {
                "zc-main": {"harness_id": "zcode", "status": "active"}
            },
        }
        (self.agents_dir / "meta-project.json").write_text(json.dumps(meta_json), encoding="utf-8")
        # Lane D (defect 08): fixture completeness — all five canonical slices
        # (boundaries.md comes from the base setUp) for the HEALTHY verdict;
        # the assertions themselves are unchanged.
        for _slice in (
            ("architecture.md", "# Architecture\n"),
            ("weak_spots.md", "# Weak spots\n"),
            ("observations.md", "# Obs\n| Date | Cat | Comp | Obs | Sol |\n"),
            ("tasks.md", "# Tasks\n"),
        ):
            (self.pk_dir / _slice[0]).write_text(_slice[1], encoding="utf-8")

        # Simulate real ZCode desktop environment markers
        env = {
            "ZCODE_PROJECT_DIR": str(self.root),
            "ZCODE_SESSION_ID": "zcode-session-999",
        }
        rc, out, err = self._run_dispatch(["--harness", "zcode", "--event", "session-start"], {}, env=env)
        self.assertEqual(rc, 0, f"SessionStart failed: {err}")
        data = json.loads(out)
        ctx = data["hookSpecificOutput"]["additionalContext"]
        self.assertIn("State=HEALTHY_REGISTERED", ctx)
        self.assertIn("Installation=zc-main", ctx)
        self.assertNotIn("unbound", ctx)

    def test_session_start_triage_incident_parsing_and_compact_memory(self):
        (self.root / "AGENTS.md").write_text("# Project Passport: Test\n## 1. Concept\nNorth Stars\n", encoding="utf-8")
        meta_json = {
            "schema_version": "1.1.0",
            "project_id": "test-project",
            "installations": {"ag-main": {"harness_id": "antigravity", "status": "active"}},
        }
        (self.agents_dir / "meta-project.json").write_text(json.dumps(meta_json), encoding="utf-8")

        # Tasks with structured PROBE
        tasks_content = """# Current and Active Project Tasks
- [?] PROBE: DIAG-042 investigate silent failure in build container
  - hypothesis: path issue in container
"""
        (self.pk_dir / "tasks.md").write_text(tasks_content, encoding="utf-8")

        # Observations with >20 rows to trigger compact_observations
        obs_rows = ["# Observations", "", "| Date | Category | Path | Issue | Solution |", "| :--- | :--- | :--- | :--- | :--- |"]
        for i in range(25):
            obs_rows.append(f"| 2026-11-25 | [test] | path{i}.py | issue {i} | solution {i} |")
        (self.pk_dir / "observations.md").write_text("\n".join(obs_rows) + "\n", encoding="utf-8")

        rc, out, err = self._run_dispatch(["--harness", "claude-code", "--event", "session-start"], {})
        self.assertEqual(rc, 0, f"SessionStart failed: {err}")
        data = json.loads(out)
        ctx = data["hookSpecificOutput"]["additionalContext"]
        self.assertIn("DIAG-042", ctx)
        self.assertIn("compact_memory.py", ctx)

    def test_session_start_post_compaction_grounding(self):
        meta_json = {
            "schema_version": "1.1.0",
            "project_id": "test-project",
            "installations": {"ag-main": {"harness": "antigravity", "status": "active"}},
        }
        (self.agents_dir / "meta-project.json").write_text(json.dumps(meta_json), encoding="utf-8")
        tasks_content = """# Tasks
- [?] PROBE: DIAG-099 open probe without evidence
"""
        (self.pk_dir / "tasks.md").write_text(tasks_content, encoding="utf-8")

        payload = {"source": "compact"}
        rc, out, err = self._run_dispatch(["--harness", "claude-code", "--event", "session-start"], payload)
        self.assertEqual(rc, 0)
        data = json.loads(out)
        ctx = data["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Post-Compaction Grounding", ctx)
        self.assertIn("FACTS vs HYPOTHESES", ctx)

    def test_session_start_relay_banner_carries_the_watch_hint(self):
        # Lane W (packet h-9e4356c41ae9): the pending-count banner gains the
        # actionable receiver-side wake hint - the session-start counterpart
        # of the dispatcher-loop watch discipline.
        meta_json = {
            "schema_version": "1.1.0",
            "project_id": "test-project",
            "installations": {"zc-main": {"harness_id": "zcode", "status": "active"}},
            "scenario": {"profile": "active_development", "handoff_relay": "enabled"},
        }
        (self.agents_dir / "meta-project.json").write_text(json.dumps(meta_json), encoding="utf-8")
        inbox = self.agents_dir / "handoffs" / "agent-intake-dispatcher" / "inbox"
        inbox.mkdir(parents=True)
        (inbox / "20261218T100000Z-h-aa1234567890.json").write_text(
            json.dumps({"packet_id": "h-aa1234567890", "kind": "handoff"}), encoding="utf-8"
        )

        rc, out, err = self._run_dispatch(["--harness", "claude-code", "--event", "session-start"], {})
        self.assertEqual(rc, 0, f"SessionStart failed: {err}")
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Handoff relay: 1 packet(s) pending", ctx)
        self.assertIn(
            "wake the receiver: python scripts/handoff_channel.py watch --role <receiver> --json",
            ctx,
        )


class TestWaveZ32BashGuard(HooksTestBase):
    """Wave Z3.2: PreToolUse narrow anti-bypass Bash guard."""

    def test_bash_git_commit_no_verify_denied(self):
        bypass_cmds = [
            "git commit --no-verify -m 'skip checks'",
            "git commit -n -m 'skip'",
            "git commit -m 'msg' --no-verify",
        ]
        for cmd in bypass_cmds:
            payload = {"tool_name": "bash", "tool_input": {"command": cmd}}
            rc, out, _ = self._run_dispatch(["--harness", "claude-code", "--event", "pre-tool-use"], payload)
            self.assertEqual(rc, 2, f"Expected deny on {cmd}")
            d = json.loads(out)
            self.assertEqual(d["hookSpecificOutput"]["permissionDecision"], "deny")

            # Gemini harness returns rc=0 with decision="deny"
            rc_g, out_g, _ = self._run_dispatch(["--harness", "gemini", "--event", "pre-tool-use"], payload)
            self.assertEqual(rc_g, 0)
            d_g = json.loads(out_g)
            self.assertEqual(d_g["decision"], "deny")

    def test_bash_git_push_force_denied(self):
        force_cmds = [
            "git push --force origin main",
            "git push -f",
            "git push --force-with-lease origin dev",
        ]
        for cmd in force_cmds:
            payload = {"tool_name": "bash", "tool_input": {"command": cmd}}
            rc, out, _ = self._run_dispatch(["--harness", "claude-code", "--event", "pre-tool-use"], payload)
            self.assertEqual(rc, 2, f"Expected deny on {cmd}")
            d = json.loads(out)
            self.assertEqual(d["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_bash_safe_commands_allowed(self):
        safe_cmds = [
            "git status",
            "git diff LICENSE",
            "python -m unittest discover",
            "pytest tests/",
            "cat README.md",
            "echo hello",
        ]
        for cmd in safe_cmds:
            payload = {"tool_name": "bash", "tool_input": {"command": cmd}}
            rc, out, err = self._run_dispatch(["--harness", "claude-code", "--event", "pre-tool-use"], payload)
            self.assertEqual(rc, 0, f"Expected allow on safe command '{cmd}': {err}")
            d = json.loads(out)
            self.assertEqual(d["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_bash_override_allows_bypass(self):
        payload = {"tool_name": "bash", "tool_input": {"command": "git commit --no-verify -m 'override'"}}
        env = {"META_PROJECT_ALLOW_RED_ZONE": "1"}
        rc, out, err = self._run_dispatch(["--harness", "claude-code", "--event", "pre-tool-use"], payload, env=env)
        self.assertEqual(rc, 0, f"Expected allow with override: {err}")
        d = json.loads(out)
        self.assertEqual(d["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_bash_multi_segment_safe_commands_allowed(self):
        safe_cmds = [
            'git commit -m "msg" ; git log -n 2',
            'git commit -m "msg" && git log -n 5',
            'git push origin dev ; rm -f tmp',
            'git commit -m "--no-verify"',
            'echo "git commit -n"',
            "@'\ngit commit -n\n'@ | python -",
        ]
        for cmd in safe_cmds:
            with self.subTest(cmd=cmd):
                payload = {"tool_name": "bash", "tool_input": {"command": cmd}}
                rc, out, err = self._run_dispatch(["--harness", "claude-code", "--event", "pre-tool-use"], payload)
                self.assertEqual(rc, 0, f"Expected allow on '{cmd}': {err} / {out}")
                d = json.loads(out)
                self.assertEqual(d["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_bash_bypass_in_second_segment_or_wrapper_still_denied(self):
        deny_cmds = [
            'cd repo && git commit -n -m "hi"',
            'git -C repo commit -n -m "x"',
            'git push --force-with-lease=refs/heads/dev origin dev',
            'bash -c "git commit -n"',
        ]
        for cmd in deny_cmds:
            with self.subTest(cmd=cmd):
                payload = {"tool_name": "bash", "tool_input": {"command": cmd}}
                rc, out, _ = self._run_dispatch(["--harness", "claude-code", "--event", "pre-tool-use"], payload)
                self.assertEqual(rc, 2, f"Expected deny on '{cmd}': {out}")
                d = json.loads(out)
                self.assertEqual(d["hookSpecificOutput"]["permissionDecision"], "deny")


class TestWaveZ32PostToolUseFailureAndPreCompact(HooksTestBase):
    """Wave Z3.2: PostToolUseFailure sliding window and PreCompact read-only advisory."""

    def test_post_tool_use_failure_circuit_breaker(self):
        session_id = "test-failure-session-1"
        payload = {"session_id": session_id, "tool_name": "edit_file"}

        # First failure: silent no-op (rc=0, {})
        rc1, out1, _ = self._run_dispatch(["--harness", "claude-code", "--event", "post-tool-use-failure"], payload)
        self.assertEqual(rc1, 0)
        d1 = json.loads(out1)
        self.assertEqual(d1, {})

        # Second failure of same tool within 5 minutes: returns hint
        rc2, out2, _ = self._run_dispatch(["--harness", "claude-code", "--event", "post-tool-use-failure"], payload)
        self.assertEqual(rc2, 0)
        d2 = json.loads(out2)
        hint = d2["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Circuit Breaker Hint", hint)
        self.assertIn("edit_file", hint)

        # Zero repository files created (all in tempfile)
        repo_files = list(self.root.rglob("meta-project-failures*"))
        self.assertEqual(len(repo_files), 0, "No failure files should be created in repository")

    def test_pre_compact_read_only_advisory(self):
        # With open PROBE in tasks.md
        tasks_content = """# Tasks
- [?] PROBE: DIAG-005 investigate memory leak
"""
        (self.pk_dir / "tasks.md").write_text(tasks_content, encoding="utf-8")

        rc, out, err = self._run_dispatch(["--harness", "claude-code", "--event", "pre-compact"], {})
        self.assertEqual(rc, 0)
        d = json.loads(out)
        ctx = d.get("hookSpecificOutput", {}).get("additionalContext") or d.get("systemMessage") or d.get("additionalContext") or ""
        self.assertIn("Pre-Compact", ctx)
        self.assertIn("DIAG-005", ctx)

        # When tasks clean
        (self.pk_dir / "tasks.md").write_text("# Tasks\n- [ ] Clean task\n", encoding="utf-8")
        rc2, out2, _ = self._run_dispatch(["--harness", "claude-code", "--event", "pre-compact"], {})
        self.assertEqual(rc2, 0)
        d2 = json.loads(out2)
        self.assertEqual(d2, {})


class TestEpistemicAuditByForm(HooksTestBase):
    """The SessionStart banner and the pre-compact advisory count an open
    unverified item by form only, on the classification of the triage tool: a
    closed step row that names a diagnostic id keeps no alert alive."""

    OPEN_PROBE = (
        "- [?] PROBE [actor-b @ 2026-12-07 15:08] DIAG-2: the session id in the PreToolUse payload\n"
        "  - revisions: 2\n"
        "  - hypothesis [1]: H1\n"
        "  - discriminator [1]: the failure journal\n"
        "  - evidence [actor-b @ 2026-12-07 15:08]: cmd=`c1` | observed=`PARTIAL`\n"
        "  - hypothesis [2]: H2\n"
        "  - discriminator [2]: a workspace hook\n"
        "  - evidence [actor-b @ 2026-12-12 17:49]: cmd=`c2` | observed=`VERIFIED LIVE`\n"
    )
    CLOSED_PROBE = (
        OPEN_PROBE.replace("- [?] PROBE", "- [x] PROBE", 1)
        + "  - closure [actor-b @ 2026-12-13 20:15]: conclusion=`c` | evidence_ref=`r` | sha256="
        + "c" * 64
        + "\n"
    )
    MENTIONS = (
        "- [x] [actor-a @ 2026-12-12 20:49] Step 217: DIAG-2 scratch project, PreToolUse hook, owner instruction\n"
        "  - goal: g\n"
        "- [x] [actor-a @ 2026-12-12 21:29] Step 218: Routing after the DIAG-2 observation: record the evidence\n"
        "- [x] [actor-a @ 2026-12-12 21:39] Step 219: DIAG-2 evidence recording and probe closure\n"
    )
    NOISE = (
        "- [ ] [actor-d @ 2026-12-13 09:00] probe the flaky test in the runner\n"
        "- [ ] [actor-d @ 2026-12-13 09:05] DIAG-3: an ordinary open task that names an id\n"
        "- [ ] [actor-d @ 2026-12-13 09:10] hypothesis review before the release\n"
        "- [ ] [actor-d @ 2026-12-13 09:15] unverified assumption check\n"
    )
    UNVERIFIED_PROBE = (
        "- [?] PROBE [actor-b @ 2026-12-13 09:00] DIAG-4: a guess that was never run\n"
        "  - revisions: 1\n"
        "  - hypothesis [1]: H1\n"
        "  - discriminator [1]: d\n"
    )

    def setUp(self):
        super().setUp()
        (self.root / "AGENTS.md").write_text("# Project Passport: Test\n## 1. Concept\n", encoding="utf-8")
        (self.agents_dir / "meta-project.json").write_text(
            json.dumps({
                "schema_version": "1.1.0",
                "project_id": "test-project",
                "installations": {"ag-main": {"harness_id": "antigravity", "status": "active"}},
            }),
            encoding="utf-8",
        )

    def _ledger(self, content):
        (self.pk_dir / "tasks.md").write_text("# Tasks\n" + content, encoding="utf-8")

    def _context(self, event):
        rc, out, err = self._run_dispatch(["--harness", "claude-code", "--event", event], {})
        self.assertEqual(rc, 0, err)
        return json.loads(out).get("hookSpecificOutput", {}).get("additionalContext") or ""

    @staticmethod
    def _count(context, pattern):
        found = re.search(pattern, context or "")
        return int(found.group(1)) if found else 0

    def _tool_count(self):
        res = subprocess.run(
            [
                sys.executable, str(REPO_ROOT / "scripts" / "triage_incident.py"), "check-tasks",
                "--tasks", str(self.pk_dir / "tasks.md"), "--json",
            ],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        return json.loads(res.stdout)["summary"]["unverified_count"]

    def test_the_banner_names_the_open_probe_and_no_row_that_merely_names_it(self):
        self._ledger(self.MENTIONS + self.NOISE + self.OPEN_PROBE)

        ctx = self._context("session-start")

        self.assertIn("Epistemic Alert: 1 open unverified item(s) in tasks.md: DIAG-2", ctx)
        self.assertNotIn("Step 217", ctx)
        self.assertNotIn("probe the flaky test", ctx)

    def test_the_banner_is_silent_once_the_probe_is_closed_by_the_tool(self):
        self._ledger(self.MENTIONS + self.NOISE + self.CLOSED_PROBE)

        ctx = self._context("session-start")

        self.assertNotIn("Epistemic Alert", ctx)

    def test_the_pre_compact_advisory_names_the_same_single_item_and_falls_silent_after_the_close(self):
        self._ledger(self.MENTIONS + self.NOISE + self.OPEN_PROBE)
        ctx = self._context("pre-compact")
        self.assertIn("Pre-Compact Epistemic Advisory: 1 unverified diagnostic item(s) pending: DIAG-2", ctx)
        self.assertNotIn("Step 219", ctx)

        self._ledger(self.MENTIONS + self.NOISE + self.CLOSED_PROBE)
        self.assertEqual(self._context("pre-compact"), "")

    def test_the_banner_the_advisory_and_check_tasks_count_the_same_items(self):
        for label, content, expected in (
            ("open probe with evidence", self.MENTIONS + self.OPEN_PROBE, 1),
            ("closed by the tool", self.MENTIONS + self.CLOSED_PROBE, 0),
            ("probe without evidence", self.MENTIONS + self.UNVERIFIED_PROBE, 1),
            ("mentions only", self.MENTIONS, 0),
            ("keyword titles only", self.NOISE, 0),
        ):
            with self.subTest(ledger=label):
                self._ledger(content)
                tool = self._tool_count()
                banner = self._count(self._context("session-start"), r"Epistemic Alert: (\d+) open unverified")
                advisory = self._count(self._context("pre-compact"), r"(\d+) unverified diagnostic item")
                self.assertEqual((tool, banner, advisory), (expected, expected, expected))


class TestWaveZ32ManifestAndInstaller(HooksTestBase):
    """Wave Z3.2: hooks.json quotes, 4 events, install.py lifecycle and Probe 5."""

    def _run_install(self, args: list[str]) -> tuple[int, str, str]:
        cmd = [sys.executable, str(REPO_ROOT / "hooks" / "install.py"), *args, "--repo-root", str(self.root)]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        return proc.returncode, proc.stdout, proc.stderr

    def test_hooks_json_has_quotes_and_all_4_events(self):
        hooks_json_path = REPO_ROOT / "hooks" / "hooks.json"
        self.assertTrue(hooks_json_path.is_file(), f"Missing {hooks_json_path}")
        content = hooks_json_path.read_text(encoding="utf-8")
        data = json.loads(content)
        hooks = data.get("hooks", {})

        # All 4 events
        self.assertIn("SessionStart", hooks)
        self.assertIn("PreToolUse", hooks)
        self.assertIn("PostToolUseFailure", hooks)
        self.assertIn("PreCompact", hooks)

        # PreToolUse has both Edit/Write and Bash
        matchers = [entry.get("matcher") for entry in hooks["PreToolUse"] if isinstance(entry, dict)]
        self.assertIn("Edit|Write|MultiEdit", matchers)
        self.assertIn("Bash", matchers)

        # Quotes around dispatch command and default --red-policy ask
        self.assertIn('\\"${CLAUDE_PLUGIN_ROOT}/hooks/dispatch.py\\"', content)
        edit_block = next(e for e in hooks["PreToolUse"] if e.get("matcher") == "Edit|Write|MultiEdit")
        self.assertIn("--red-policy ask", edit_block["hooks"][0]["command"])

    def test_install_claude_includes_bash_failure_and_compact(self):
        rc, _, err = self._run_install(["install", "--harness", "claude-code", "--no-git-hook"])
        self.assertEqual(rc, 0, f"Install failed: {err}")

        settings_path = self.root / ".claude" / "settings.json"
        data = json.loads(settings_path.read_text(encoding="utf-8"))
        hooks = data["hooks"]

        self.assertIn("SessionStart", hooks)
        self.assertIn("PreToolUse", hooks)
        self.assertIn("PostToolUseFailure", hooks)
        self.assertIn("PreCompact", hooks)

        pre_matchers = [e.get("matcher") for e in hooks["PreToolUse"] if isinstance(e, dict)]
        self.assertIn("Edit|Write|MultiEdit", pre_matchers)
        self.assertIn("Bash", pre_matchers)

    def test_verify_includes_probe_5_bash(self):
        self._run_install(["install", "--harness", "claude-code", "--no-git-hook"])
        rc, out, err = self._run_install(["verify", "--harness", "claude-code"])
        self.assertEqual(rc, 0, f"Verify failed: {err}")
        self.assertIn("5 live dry-run probes", out)

    def test_uninstall_cleans_all_events(self):
        self._run_install(["install", "--harness", "claude-code", "--no-git-hook"])
        rc, _, _ = self._run_install(["uninstall", "--harness", "claude-code"])
        self.assertEqual(rc, 0)

        settings_path = self.root / ".claude" / "settings.json"
        data = json.loads(settings_path.read_text(encoding="utf-8"))
        self.assertNotIn("hooks", data)


# ---------------------------------------------------------------------------
# TestSessionStartSubagentBanner (owner decision 2026-11-30, issue #3):
# the session-start banner reports the resolved transient-subagent policy.
# ---------------------------------------------------------------------------
_ABSENT = object()


class TestSessionStartSubagentBanner(HooksTestBase):
    """Part G: 'Transient Subagents:' line in the session-start context."""

    def _write_registry(self, subagents=_ABSENT):
        (self.root / "AGENTS.md").write_text(
            "# Project Passport: Test\n## 1. Concept\nNorth Stars\n", encoding="utf-8"
        )
        scenario = {
            "profile": "active_development",
            "deployment_mode": "shared_repo",
            "collaboration_model": "solo",
            "verification_policy": "self_check",
            "delegation_level": "controlled",
        }
        if subagents is not _ABSENT:
            scenario["subagents"] = subagents
        meta_json = {
            "schema_version": "1.1.0",
            "project_id": "test-subagent-policy",
            "scenario": scenario,
            "installations": {
                "ag-main": {"harness_id": "antigravity", "status": "active"}
            },
        }
        (self.agents_dir / "meta-project.json").write_text(
            json.dumps(meta_json), encoding="utf-8"
        )

    def _context(self, out: str) -> str:
        data = json.loads(out)
        return data["hookSpecificOutput"]["additionalContext"]

    def test_enabled_fixture_shows_enabled_line(self):
        self._write_registry("enabled")
        rc, out, err = self._run_dispatch(
            ["--harness", "claude-code", "--event", "session-start"], {}
        )
        self.assertEqual(rc, 0, f"SessionStart failed: {err}")
        ctx = self._context(out)
        self.assertIn("Transient Subagents: enabled (declared in the scenario)", ctx)
        self.assertLessEqual(len(ctx), 4000)

    def test_not_declared_fixture_shows_default_disabled_line(self):
        self._write_registry(_ABSENT)
        rc, out, err = self._run_dispatch(
            ["--harness", "claude-code", "--event", "session-start"], {}
        )
        self.assertEqual(rc, 0, f"SessionStart failed: {err}")
        ctx = self._context(out)
        self.assertIn(
            "Transient Subagents: disabled (not declared in the scenario; default)",
            ctx,
        )
        self.assertLessEqual(len(ctx), 4000)


# ---------------------------------------------------------------------------
# TestSessionStartHandoffRelayBanner (owner decision 2026-12-01, Wave R):
# the session-start banner reports pending handoff-relay packets when (and
# only when) the scenario declares handoff_relay: enabled. Zero writes.
# ---------------------------------------------------------------------------
class TestSessionStartHandoffRelayBanner(HooksTestBase):
    """Wave R: pending handoff-relay packets line in the session-start context."""

    def _write_registry(self, handoff_relay=_ABSENT):
        (self.root / "AGENTS.md").write_text(
            "# Project Passport: Test\n## 1. Concept\nNorth Stars\n", encoding="utf-8"
        )
        scenario = {
            "profile": "active_development",
            "deployment_mode": "shared_repo",
            "collaboration_model": "solo",
            "verification_policy": "self_check",
            "delegation_level": "controlled",
        }
        if handoff_relay is not _ABSENT:
            scenario["handoff_relay"] = handoff_relay
        meta_json = {
            "schema_version": "1.1.0",
            "project_id": "test-handoff-relay",
            "scenario": scenario,
            "installations": {
                "ag-main": {"harness_id": "antigravity", "status": "active"}
            },
        }
        (self.agents_dir / "meta-project.json").write_text(
            json.dumps(meta_json), encoding="utf-8"
        )

    def _write_packets(self):
        inbox_lead = self.root / ".agents" / "handoffs" / "agent-dev-lead" / "inbox"
        inbox_intake = (
            self.root / ".agents" / "handoffs" / "agent-intake-dispatcher" / "inbox"
        )
        inbox_guardian = (
            self.root / ".agents" / "handoffs" / "agent-quality-guardian" / "inbox"
        )
        inbox_lead.mkdir(parents=True)
        inbox_intake.mkdir(parents=True)
        inbox_guardian.mkdir(parents=True)
        # Minimal hand-written packet files: their content does not matter
        # for the hook, only their presence as *.json in inbox/.
        (inbox_lead / "20261201T090000Z-h-aaaaaaaaaaaa.json").write_text(
            '{"packet_id": "h-aaaaaaaaaaaa"}', encoding="utf-8"
        )
        (inbox_lead / "20261201T090100Z-h-bbbbbbbbbbbb.json").write_text(
            '{"packet_id": "h-bbbbbbbbbbbb"}', encoding="utf-8"
        )
        (inbox_intake / "20261201T090200Z-h-cccccccccccc.json").write_text(
            '{"packet_id": "h-cccccccccccc"}', encoding="utf-8"
        )
        # Adversarial: a non-JSON file in an inbox must NOT be counted.
        (inbox_lead / "notes.txt").write_text("not a packet", encoding="utf-8")
        # agent-quality-guardian keeps an EMPTY inbox: it must not be listed.

    def _context(self, out: str) -> str:
        data = json.loads(out)
        return data["hookSpecificOutput"]["additionalContext"]

    def _handoffs_tree(self) -> list[str]:
        handoffs = self.root / ".agents" / "handoffs"
        return sorted(
            p.relative_to(self.root).as_posix() for p in handoffs.rglob("*")
        )

    def test_relay_absent_no_line_despite_packets(self):
        self._write_registry(_ABSENT)
        self._write_packets()
        rc, out, err = self._run_dispatch(
            ["--harness", "claude-code", "--event", "session-start"], {}
        )
        self.assertEqual(rc, 0, f"SessionStart failed: {err}")
        ctx = self._context(out)
        self.assertNotIn("Handoff relay", ctx)

    def test_relay_disabled_no_line_despite_packets(self):
        self._write_registry("disabled")
        self._write_packets()
        rc, out, err = self._run_dispatch(
            ["--harness", "claude-code", "--event", "session-start"], {}
        )
        self.assertEqual(rc, 0, f"SessionStart failed: {err}")
        ctx = self._context(out)
        self.assertNotIn("Handoff relay", ctx)

    def test_relay_enabled_exact_line(self):
        self._write_registry("enabled")
        self._write_packets()
        tree_before = self._handoffs_tree()
        rc, out, err = self._run_dispatch(
            ["--harness", "claude-code", "--event", "session-start"], {}
        )
        self.assertEqual(rc, 0, f"SessionStart failed: {err}")
        ctx = self._context(out)
        expected = (
            "Handoff relay: 3 packet(s) pending — agent-dev-lead (2), "
            "agent-intake-dispatcher (1); read with: python scripts/handoff_channel.py "
            "list --role <your role>"
        )
        self.assertIn(expected, ctx)
        # Roles with empty inboxes and non-JSON files must not surface.
        self.assertNotIn("agent-quality-guardian", ctx)
        self.assertNotIn("notes.txt", ctx)
        # Budget and zero-write invariants.
        self.assertLessEqual(len(ctx), 4000)
        self.assertEqual(self._handoffs_tree(), tree_before, "Hook must not write into .agents/handoffs/")

    def test_relay_enabled_no_handoffs_dir_no_line(self):
        self._write_registry("enabled")
        rc, out, err = self._run_dispatch(
            ["--harness", "claude-code", "--event", "session-start"], {}
        )
        self.assertEqual(rc, 0, f"SessionStart failed: {err}")
        ctx = self._context(out)
        self.assertNotIn("Handoff relay", ctx)
        self.assertFalse((self.root / ".agents" / "handoffs").exists())

    def test_relay_enabled_empty_inboxes_no_line(self):
        self._write_registry("enabled")
        inbox = self.root / ".agents" / "handoffs" / "agent-dev-lead" / "inbox"
        inbox.mkdir(parents=True)
        rc, out, err = self._run_dispatch(
            ["--harness", "claude-code", "--event", "session-start"], {}
        )
        self.assertEqual(rc, 0, f"SessionStart failed: {err}")
        ctx = self._context(out)
        self.assertNotIn("Handoff relay", ctx)

    def test_registry_unreadable_no_line_rc0(self):
        self._write_registry("enabled")
        self._write_packets()
        (self.agents_dir / "meta-project.json").write_text(
            "CORRUPTED_NOT_JSON{", encoding="utf-8"
        )
        rc, out, err = self._run_dispatch(
            ["--harness", "claude-code", "--event", "session-start"], {}
        )
        self.assertEqual(rc, 0, f"SessionStart failed: {err}")
        ctx = self._context(out)
        self.assertNotIn("Handoff relay", ctx)


# ---------------------------------------------------------------------------
# TestSessionStartScriptModeHostDetection (Wave R, verified defect): when the
# dispatcher is executed AS A SCRIPT (how the plugin runs it), the module-level
# `from scripts._adapters.harness import detect_host_harness` fails silently
# and host detection is lost; a ZCode session driven through the plugin's
# --harness claude-code then reports Installation=unbound. (W12: the import
# target moved from scripts._common to the adapter; the script-mode resolver
# path under test is unchanged.)
# ---------------------------------------------------------------------------
class TestSessionStartScriptModeHostDetection(HooksTestBase):
    """Part 2: script-mode dispatch must still detect the zcode host."""

    HARNESS_MARKERS = (
        "ANTIGRAVITY_AGENT",
        "ANTIGRAVITY_APP_DATA_DIR",
        "AGY_BROWSER_WS_URL",
        "ZCODE_PROJECT_DIR",
        "ZCODE_SESSION_ID",
        "ZCODE_AGENT",
        "ZCODE_WORKSPACE",
        "CURSOR_AGENT",
        "CURSOR_TRACE",
        "CURSOR_VERSION",
        "CLAUDE_CODE",
        "CLAUDE_PROJECT_DIR",
        "CODEX_AGENT",
    )

    def _register_zcode_repo(self):
        (self.root / "AGENTS.md").write_text(
            "# Project Passport: Test\n## 1. Concept\nNorth Stars\n", encoding="utf-8"
        )
        meta_json = {
            "schema_version": "1.1.0",
            "project_id": "test-script-mode",
            "installations": {
                "zc-main": {"harness_id": "zcode", "status": "active"}
            },
            "roles": {
                "agent-dev-lead": {
                    "description": "Lead Developer",
                    "bindings": {
                        "zc-main": {
                            "actor_id": "test-script-mode::zcode::zc-main::agent-dev-lead",
                            "status": "active",
                            "profile_path": ".agents/team/agent-dev-lead-zc/profile.md",
                        }
                    },
                }
            },
        }
        # Lane D (defect 08): fixture completeness — all five canonical slices
        # (boundaries.md comes from the base setUp); the script-mode session
        # start only resolves the installation over a HEALTHY state.
        for _slice in (
            ("architecture.md", "# Architecture\n"),
            ("weak_spots.md", "# Weak spots\n"),
            ("observations.md", "# Obs\n| Date | Cat | Comp | Obs | Sol |\n"),
            ("tasks.md", "# Tasks\n"),
        ):
            (self.pk_dir / _slice[0]).write_text(_slice[1], encoding="utf-8")
        (self.agents_dir / "meta-project.json").write_text(
            json.dumps(meta_json), encoding="utf-8"
        )
        profile_dir = self.agents_dir / "team" / "agent-dev-lead-zc"
        profile_dir.mkdir(parents=True)
        (profile_dir / "profile.md").write_text(
            "---\nrole: agent-dev-lead\n---\n# Lead Developer\n", encoding="utf-8"
        )

    def _run_script_mode(self):
        env = {k: v for k, v in os.environ.items() if k not in self.HARNESS_MARKERS}
        env.pop("PYTHONPATH", None)
        env["ZCODE_PROJECT_DIR"] = str(self.root)
        env["ZCODE_SESSION_ID"] = "zcode-session-script-mode"
        cmd = [
            sys.executable,
            "-X",
            "utf8",
            str(REPO_ROOT / "hooks" / "dispatch.py"),
            "--harness",
            "claude-code",
            "--event",
            "session-start",
        ]
        proc = subprocess.run(
            cmd,
            input="{}",
            capture_output=True,
            text=True, encoding="utf-8",
            cwd=str(self.root),
            env=env,
        )
        return proc

    def test_script_mode_claude_flag_with_zcode_env_resolves_installation(self):
        self._register_zcode_repo()
        proc = self._run_script_mode()
        self.assertEqual(proc.returncode, 0, f"SessionStart failed: {proc.stderr}")
        data = json.loads(proc.stdout)
        ctx = data["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Installation=zc-main", ctx)


# ---------------------------------------------------------------------------
# Antigravity Harness Support (hooks/dispatch.py, hooks/install.py, root hooks.json)
# ---------------------------------------------------------------------------
class TestAntigravityHooksDispatch(HooksTestBase):
    """TDD suite for --harness antigravity camelCase payloads, rc=0, injectSteps, and circuit breaker."""

    HARNESS_MARKERS = TestSessionStartScriptModeHostDetection.HARNESS_MARKERS

    def _register_ag_repo(self):
        (self.root / "AGENTS.md").write_text(
            "# Project Passport: Test\n## 1. Concept\nNorth Stars\n", encoding="utf-8"
        )
        # Lane D (defect 08): a HEALTHY verdict requires all five canonical
        # knowledge slices; the base setUp carries boundaries.md, so the
        # fixture adds the other four. Fixture completeness fix — the
        # assertions themselves are unchanged.
        for _slice in (
            ("architecture.md", "# Architecture\n"),
            ("weak_spots.md", "# Weak spots\n"),
            ("observations.md", "# Obs\n| Date | Cat | Comp | Obs | Sol |\n"),
            ("tasks.md", "# Tasks\n"),
        ):
            (self.pk_dir / _slice[0]).write_text(_slice[1], encoding="utf-8")
        meta_json = {
            "schema_version": "1.1.0",
            "project_id": "test-ag-project",
            "installations": {
                "ag-main": {"harness_id": "antigravity", "status": "active"}
            },
        }
        (self.agents_dir / "meta-project.json").write_text(
            json.dumps(meta_json), encoding="utf-8"
        )

    def test_antigravity_session_start_inject_steps_and_host_detection(self):
        self._register_ag_repo()
        clean_env = {k: v for k, v in os.environ.items() if k not in self.HARNESS_MARKERS}
        clean_env.pop("PYTHONPATH", None)
        clean_env["ANTIGRAVITY_AGENT"] = "1"

        # Test direct script execution (plugin mode) with --harness antigravity
        cmd = [
            sys.executable,
            "-X",
            "utf8",
            str(REPO_ROOT / "hooks" / "dispatch.py"),
            "--harness",
            "antigravity",
            "--event",
            "session-start",
        ]
        proc = subprocess.run(
            cmd,
            input=json.dumps({"conversationId": "conv-ag-1", "cwd": str(self.root)}),
            capture_output=True,
            text=True, encoding="utf-8",
            cwd=str(self.root),
            env=clean_env,
        )
        self.assertEqual(proc.returncode, 0, f"SessionStart failed: {proc.stderr}")
        data = json.loads(proc.stdout)
        self.assertIn("injectSteps", data)
        ctx = data["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("State=HEALTHY_REGISTERED", ctx)
        self.assertIn("Installation=ag-main", ctx)
        self.assertLessEqual(len(ctx), 4000)

        # Also when detected == antigravity even without explicit antigravity flag (legacy/bridge --harness claude-code)
        cmd_bridge = [
            sys.executable,
            "-X",
            "utf8",
            str(REPO_ROOT / "hooks" / "dispatch.py"),
            "--harness",
            "claude-code",
            "--event",
            "session-start",
        ]
        proc_b = subprocess.run(
            cmd_bridge,
            input=json.dumps({"conversationId": "conv-ag-2", "cwd": str(self.root)}),
            capture_output=True,
            text=True, encoding="utf-8",
            cwd=str(self.root),
            env=clean_env,
        )
        self.assertEqual(proc_b.returncode, 0, f"Bridge SessionStart failed: {proc_b.stderr}")
        data_b = json.loads(proc_b.stdout)
        ctx_b = data_b["hookSpecificOutput"]["additionalContext"]
        self.assertIn("State=HEALTHY_REGISTERED", ctx_b)
        self.assertIn("Installation=ag-main", ctx_b)

    def test_antigravity_session_start_outside_repo_returns_empty_json(self):
        empty_dir = Path(tempfile.mkdtemp())
        try:
            rc, out, err = self._run_dispatch(
                ["--harness", "antigravity", "--event", "session-start"],
                {"conversationId": "conv-empty"},
                cwd=empty_dir,
            )
            self.assertEqual(rc, 0, f"Expected rc=0 outside repo: {err}")
            data = json.loads(out)
            self.assertTrue(data == {} or data == {"injectSteps": []})
        finally:
            shutil.rmtree(empty_dir, ignore_errors=True)

    def test_antigravity_pre_tool_use_camelcase_allow_deny_ask_rc0(self):
        # 1. Green path allow via Path, TargetFile, AbsolutePath
        for args_payload in [
            {"Path": "README.md"},
            {"TargetFile": "README.md"},
            {"AbsolutePath": str(self.root / "README.md")},
        ]:
            payload = {
                "conversationId": "conv-green",
                "toolCall": {"id": "tc-1", "name": "write_file", "args": args_payload},
            }
            rc, out, err = self._run_dispatch(
                ["--harness", "antigravity", "--event", "pre-tool-use"], payload
            )
            self.assertEqual(rc, 0, f"Expected rc=0 allow for {args_payload}: {err}")
            data = json.loads(out)
            self.assertEqual(data["decision"], "allow")

        # 2. Default (no --red-policy flag) -> ask on antigravity (rc=0)
        for tool_name, args_payload in [
            ("edit_file", {"Path": "scripts/check_boundaries.py"}),
            ("replace_file_content", {"TargetFile": ".agents/project_knowledge/boundaries.md"}),
            ("write_to_file", {"TargetFile": "LICENSE"}),
        ]:
            payload = {
                "conversationId": "conv-red-default",
                "toolCall": {"id": "tc-2", "name": tool_name, "args": args_payload},
            }
            rc, out, err = self._run_dispatch(
                ["--harness", "antigravity", "--event", "pre-tool-use"], payload
            )
            self.assertEqual(rc, 0, f"Antigravity MUST exit 0 on default ask ({tool_name}): {err}")
            data = json.loads(out)
            self.assertEqual(data["decision"], "ask")
            self.assertIn("Red Zone", data.get("reason", ""))

        # Explicit --red-policy deny returns rc=0 with decision="deny"
        payload_deny = {
            "conversationId": "conv-red-deny",
            "toolCall": {"id": "tc-2d", "name": "edit_file", "args": {"Path": "LICENSE"}},
        }
        rc_d, out_d, err_d = self._run_dispatch(
            ["--harness", "antigravity", "--event", "pre-tool-use", "--red-policy", "deny"],
            payload_deny,
        )
        self.assertEqual(rc_d, 0, f"Deny failed: {err_d}")
        data_d = json.loads(out_d)
        self.assertEqual(data_d["decision"], "deny")
        self.assertIn("Red Zone", data_d.get("reason", ""))

        # 3. --red-policy ask and force_ask return rc=0 with matching decisions
        payload_ask = {
            "conversationId": "conv-ask",
            "toolCall": {"id": "tc-3", "name": "edit_file", "args": {"Path": "LICENSE"}},
        }
        rc_a, out_a, err_a = self._run_dispatch(
            ["--harness", "antigravity", "--event", "pre-tool-use", "--red-policy", "ask"],
            payload_ask,
        )
        self.assertEqual(rc_a, 0, f"Ask failed: {err_a}")
        data_a = json.loads(out_a)
        self.assertEqual(data_a["decision"], "ask")
        self.assertIn("Red Zone", data_a.get("reason", ""))

        rc_fa, out_fa, err_fa = self._run_dispatch(
            ["--harness", "antigravity", "--event", "pre-tool-use", "--red-policy", "force_ask"],
            payload_ask,
        )
        self.assertEqual(rc_fa, 0, f"force_ask failed: {err_fa}")
        data_fa = json.loads(out_fa)
        self.assertEqual(data_fa["decision"], "force_ask")
        self.assertIn("Red Zone", data_fa.get("reason", ""))

    def test_antigravity_pre_tool_use_adr_15_read_tools(self):
        for rtool in ("read_file", "view_file", "grep_search", "find_by_name", "list_dir"):
            payload = {
                "conversationId": "conv-read",
                "toolCall": {
                    "id": "tc-r",
                    "name": rtool,
                    "args": {"AbsolutePath": str(self.root / "scripts" / "check_boundaries.py")},
                },
            }
            rc, out, err = self._run_dispatch(
                ["--harness", "antigravity", "--event", "pre-tool-use"], payload
            )
            self.assertEqual(rc, 0, f"Read tool {rtool} failed: {err}")
            data = json.loads(out)
            self.assertEqual(data["decision"], "allow")

    def test_antigravity_run_command_anti_bypass_guard(self):
        # Deny git commit --no-verify and git push --force with rc=0
        for cmd_str in (
            "git commit --no-verify -m 'bypass'",
            "git commit -n -m 'bypass'",
            "git push --force origin main",
            "git push -f",
        ):
            payload = {
                "conversationId": "conv-bash",
                "toolCall": {"id": "tc-b1", "name": "run_command", "args": {"CommandLine": cmd_str}},
            }
            rc, out, err = self._run_dispatch(
                ["--harness", "antigravity", "--event", "pre-tool-use"], payload
            )
            self.assertEqual(rc, 0, f"Antigravity run_command must exit 0 on deny ({cmd_str}): {err}")
            data = json.loads(out)
            self.assertEqual(data["decision"], "deny")
            self.assertTrue(data.get("reason"))

        # Allow safe commands
        for safe_cmd in ("git status", "git diff", "python -m unittest tests/test_hooks.py"):
            payload = {
                "conversationId": "conv-bash",
                "toolCall": {"id": "tc-b2", "name": "run_command", "args": {"CommandLine": safe_cmd}},
            }
            rc, out, err = self._run_dispatch(
                ["--harness", "antigravity", "--event", "pre-tool-use"], payload
            )
            self.assertEqual(rc, 0, f"Safe run_command failed ({safe_cmd}): {err}")
            data = json.loads(out)
            self.assertEqual(data["decision"], "allow")

    def test_antigravity_post_tool_use_failure_and_pre_invocation_circuit_breaker(self):
        conv_id = "conv-ag-cb-1"
        fail_payload = {
            "conversationId": conv_id,
            "cwd": str(self.root),
            "toolCall": {"id": "tc-f1", "name": "edit_file", "args": {"Path": "README.md"}},
            "error": "Target not found in file",
        }

        # 1st failure -> post-tool-use returns {}, no hint on pre-invocation
        rc1, out1, err1 = self._run_dispatch(
            ["--harness", "antigravity", "--event", "post-tool-use"], fail_payload
        )
        self.assertEqual(rc1, 0, err1)
        self.assertEqual(json.loads(out1), {})

        rc_pi1, out_pi1, err_pi1 = self._run_dispatch(
            ["--harness", "antigravity", "--event", "pre-invocation"],
            {"conversationId": conv_id, "cwd": str(self.root)},
        )
        self.assertEqual(rc_pi1, 0, err_pi1)
        self.assertEqual(json.loads(out_pi1), {})

        # 2nd failure -> post-tool-use still returns {} strictly, pre-invocation injects Circuit Breaker Hint once
        rc2, out2, err2 = self._run_dispatch(
            ["--harness", "antigravity", "--event", "post-tool-use"], fail_payload
        )
        self.assertEqual(rc2, 0, err2)
        self.assertEqual(json.loads(out2), {})

        rc_pi2, out_pi2, err_pi2 = self._run_dispatch(
            ["--harness", "antigravity", "--event", "pre-invocation"],
            {"conversationId": conv_id, "cwd": str(self.root)},
        )
        self.assertEqual(rc_pi2, 0, err_pi2)
        d_pi2 = json.loads(out_pi2)
        self.assertIn("injectSteps", d_pi2)
        msg = d_pi2["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("Circuit Breaker Hint", msg)
        self.assertIn("edit_file", msg)

        # 3rd pre-invocation without new failures -> deduplicated/cleared -> {}
        rc_pi3, out_pi3, _ = self._run_dispatch(
            ["--harness", "antigravity", "--event", "pre-invocation"],
            {"conversationId": conv_id, "cwd": str(self.root)},
        )
        self.assertEqual(rc_pi3, 0)
        self.assertEqual(json.loads(out_pi3), {})

        # Zero failure files inside repo
        self.assertEqual(list(self.root.rglob("meta-project-failure*")), [])

    def test_antigravity_read_gate_with_camelcase_conversation_id(self):
        conv_id = "conv-ag-read-gate"
        payload_write = {
            "conversationId": conv_id,
            "toolCall": {"id": "tc-w1", "name": "edit_file", "args": {"Path": "scripts/verify_identity.py"}},
        }
        # 1. Blocked before reading boundaries.md (rc=0, decision=deny)
        rc1, out1, _ = self._run_dispatch(
            ["--harness", "antigravity", "--event", "pre-tool-use", "--with-read-gate"],
            payload_write,
        )
        self.assertEqual(rc1, 0)
        d1 = json.loads(out1)
        self.assertEqual(d1["decision"], "deny")
        self.assertIn("boundaries.md", d1.get("reason", ""))

        # 2. Simulate PostToolUse read_file on boundaries.md (no error)
        payload_read = {
            "conversationId": conv_id,
            "toolCall": {
                "id": "tc-r1",
                "name": "read_file",
                "args": {"AbsolutePath": str(self.root / ".agents" / "project_knowledge" / "boundaries.md")},
            },
        }
        rc_r, out_r, _ = self._run_dispatch(
            ["--harness", "antigravity", "--event", "post-tool-use", "--with-read-gate"],
            payload_read,
        )
        self.assertEqual(rc_r, 0)
        self.assertEqual(json.loads(out_r), {})

        # 3. Write now allowed
        rc2, out2, _ = self._run_dispatch(
            ["--harness", "antigravity", "--event", "pre-tool-use", "--with-read-gate"],
            payload_write,
        )
        self.assertEqual(rc2, 0)
        self.assertEqual(json.loads(out2)["decision"], "allow")


class TestAntigravityInstallLifecycle(HooksTestBase):
    """TDD suite for hooks/install.py --harness antigravity (.agents/hooks.json)."""

    def _run_install(self, args: list[str]) -> tuple[int, str, str]:
        cmd = [sys.executable, str(REPO_ROOT / "hooks" / "install.py"), *args, "--repo-root", str(self.root)]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        return proc.returncode, proc.stdout, proc.stderr

    def test_install_verify_uninstall_antigravity(self):
        rc, out, err = self._run_install(["install", "--harness", "antigravity", "--no-git-hook"])
        self.assertEqual(rc, 0, f"Install antigravity failed: {err}")

        cfg_path = self.root / ".agents" / "hooks.json"
        self.assertTrue(cfg_path.is_file(), f"Missing {cfg_path}")
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        self.assertIn("meta-project-guard", data)
        guard = data["meta-project-guard"]

        # SessionStart and PreInvocation must be flat arrays without matcher/hooks wrapper
        for flat_ev in ("SessionStart", "PreInvocation"):
            self.assertIn(flat_ev, guard)
            self.assertIsInstance(guard[flat_ev], list)
            self.assertEqual(len(guard[flat_ev]), 1)
            handler = guard[flat_ev][0]
            self.assertEqual(handler.get("type"), "command")
            self.assertNotIn("hooks", handler)
            self.assertIn("../hooks/dispatch.py", handler.get("command", ""))
            self.assertIn("--harness antigravity", handler.get("command", ""))

        # PreToolUse and PostToolUse must be grouped (matcher + hooks)
        self.assertIn("PreToolUse", guard)
        matchers = [g.get("matcher") for g in guard["PreToolUse"]]
        self.assertIn("edit_file|write_file|write_to_file|replace_file_content|multi_replace_file_content", matchers)
        self.assertIn("run_command", matchers)
        self.assertIn("send_message", matchers)
        for grp in guard["PreToolUse"]:
            self.assertIn("../hooks/dispatch.py", grp["hooks"][0]["command"])

        self.assertIn("PostToolUse", guard)
        self.assertEqual(guard["PostToolUse"][0]["matcher"], "*")
        self.assertIn("../hooks/dispatch.py", guard["PostToolUse"][0]["hooks"][0]["command"])

        # Idempotent reinstall must not duplicate entries
        rc2, _, err2 = self._run_install(["install", "--harness", "antigravity", "--no-git-hook"])
        self.assertEqual(rc2, 0, err2)
        data2 = json.loads(cfg_path.read_text(encoding="utf-8"))
        self.assertEqual(len(data2["meta-project-guard"]["PreToolUse"]), 3)
        self.assertEqual(len(data2["meta-project-guard"]["SessionStart"]), 1)

        # Verify 5 live dry-run probes pass
        rc_v, out_v, err_v = self._run_install(["verify", "--harness", "antigravity"])
        self.assertEqual(rc_v, 0, f"Verify antigravity failed: {out_v}\n{err_v}")
        self.assertIn("5 live dry-run probes", out_v)

        # Uninstall removes meta-project-guard cleanly
        rc_u, _, err_u = self._run_install(["uninstall", "--harness", "antigravity"])
        self.assertEqual(rc_u, 0, err_u)
        restored = json.loads(cfg_path.read_text(encoding="utf-8"))
        self.assertNotIn("meta-project-guard", restored)

    def test_install_antigravity_preserves_neighbor_groups(self):
        hooks_path = self.root / ".agents" / "hooks.json"
        existing = {
            "user-lint": {
                "PostToolUse": [
                    {"matcher": "run_command", "hooks": [{"type": "command", "command": "./lint.sh"}]}
                ]
            }
        }
        hooks_path.write_text(json.dumps(existing), encoding="utf-8")

        rc, _, err = self._run_install(["install", "--harness", "antigravity", "--no-git-hook"])
        self.assertEqual(rc, 0, err)
        installed = json.loads(hooks_path.read_text(encoding="utf-8"))
        self.assertIn("user-lint", installed)
        self.assertEqual(installed["user-lint"], existing["user-lint"])
        self.assertIn("meta-project-guard", installed)

        rc_u, _, err_u = self._run_install(["uninstall", "--harness", "antigravity"])
        self.assertEqual(rc_u, 0, err_u)
        restored = json.loads(hooks_path.read_text(encoding="utf-8"))
        self.assertIn("user-lint", restored)
        self.assertEqual(restored["user-lint"], existing["user-lint"])
        self.assertNotIn("meta-project-guard", restored)

    def test_install_all_includes_antigravity(self):
        rc, _, err = self._run_install(["install", "--harness", "all", "--no-git-hook"])
        self.assertEqual(rc, 0, f"install all failed: {err}")
        self.assertTrue((self.root / ".agents" / "hooks.json").is_file())
        rc_v, out_v, err_v = self._run_install(["verify", "--harness", "all"])
        self.assertEqual(rc_v, 0, f"verify all failed: {out_v}\n{err_v}")
        self.assertIn("Harness antigravity passed", out_v)


class TestAntigravityRootHooksJson(unittest.TestCase):
    """Contract test for plugin-root hooks.json (Antigravity native plugin schema)."""

    def test_root_hooks_json_antigravity_schema(self):
        root_hooks = REPO_ROOT / "hooks.json"
        self.assertTrue(root_hooks.is_file(), f"Missing plugin-root {root_hooks}")
        data = json.loads(root_hooks.read_text(encoding="utf-8"))
        self.assertIsInstance(data, dict)
        self.assertIn("meta-project-guard", data)
        guard = data["meta-project-guard"]

        # SessionStart: flat list without matcher or nested hooks
        self.assertIn("SessionStart", guard)
        self.assertIsInstance(guard["SessionStart"], list)
        self.assertEqual(len(guard["SessionStart"]), 1)
        ss = guard["SessionStart"][0]
        self.assertEqual(ss.get("type"), "command")
        self.assertNotIn("hooks", ss)
        self.assertEqual(
            ss.get("command"),
            "python ./hooks/dispatch.py --harness antigravity --event session-start",
        )

        # PreToolUse: grouped list (Edit/Write + run_command)
        self.assertIn("PreToolUse", guard)
        pre = {g["matcher"]: g["hooks"][0]["command"] for g in guard["PreToolUse"]}
        self.assertEqual(
            pre.get("edit_file|write_file|write_to_file|replace_file_content|multi_replace_file_content"),
            "python ./hooks/dispatch.py --harness antigravity --event pre-tool-use --red-policy ask",
        )
        self.assertEqual(
            pre.get("run_command"),
            "python ./hooks/dispatch.py --harness antigravity --event pre-tool-use",
        )
        self.assertEqual(
            pre.get("send_message"),
            "python ./hooks/dispatch.py --harness antigravity --event pre-tool-use",
        )

        # PostToolUse + PreInvocation Circuit Breaker
        self.assertIn("PostToolUse", guard)
        self.assertEqual(guard["PostToolUse"][0]["matcher"], "*")
        self.assertEqual(
            guard["PostToolUse"][0]["hooks"][0]["command"],
            "python ./hooks/dispatch.py --harness antigravity --event post-tool-use",
        )
        self.assertIn("PreInvocation", guard)
        self.assertEqual(len(guard["PreInvocation"]), 1)
        self.assertNotIn("hooks", guard["PreInvocation"][0])
        self.assertEqual(
            guard["PreInvocation"][0]["command"],
            "python ./hooks/dispatch.py --harness antigravity --event pre-invocation",
        )


class TestInstallRedPolicyDefaultAndVerifyOverride(HooksTestBase):
    """TDD tests for install.py --red-policy ask default, force_ask, and boundaries.md override in verify."""

    def _run_install(self, args: list[str]) -> tuple[int, str, str]:
        cmd = [sys.executable, str(REPO_ROOT / "hooks" / "install.py"), *args, "--repo-root", str(self.root)]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        return proc.returncode, proc.stdout, proc.stderr

    def test_install_default_writes_explicit_red_policy_ask(self):
        rc, _, err = self._run_install(["install", "--harness", "claude-code", "--no-git-hook"])
        self.assertEqual(rc, 0, err)
        cc_text = (self.root / ".claude" / "settings.json").read_text(encoding="utf-8")
        self.assertIn("--red-policy ask", cc_text)

        rc_ag, _, err_ag = self._run_install(["install", "--harness", "antigravity", "--no-git-hook"])
        self.assertEqual(rc_ag, 0, err_ag)
        ag_text = (self.root / ".agents" / "hooks.json").read_text(encoding="utf-8")
        self.assertIn("--red-policy ask", ag_text)

    def test_install_and_verify_force_ask_across_harnesses(self):
        rc, _, err = self._run_install(["install", "--harness", "all", "--red-policy", "force_ask", "--no-git-hook"])
        self.assertEqual(rc, 0, err)
        ag_text = (self.root / ".agents" / "hooks.json").read_text(encoding="utf-8")
        self.assertIn("--red-policy force_ask", ag_text)

        rc_v, out_v, err_v = self._run_install(["verify", "--harness", "all"])
        self.assertEqual(rc_v, 0, f"verify force_ask failed:\n{out_v}\n{err_v}")

    def test_verify_honors_boundaries_directive_over_cli_flag(self):
        # Install with default --red-policy ask
        rc, _, err = self._run_install(["install", "--harness", "all", "--no-git-hook"])
        self.assertEqual(rc, 0, err)

        # Override in repo boundaries.md with deny
        base = (self.pk_dir / "boundaries.md").read_text(encoding="utf-8")
        (self.pk_dir / "boundaries.md").write_text("Red-Zone Policy: deny\n\n" + base, encoding="utf-8")

        rc_v, out_v, err_v = self._run_install(["verify", "--harness", "all"])
        self.assertEqual(rc_v, 0, f"verify with boundaries override failed:\n{out_v}\n{err_v}")


# ---------------------------------------------------------------------------
# Wave U lane U5 Tier 2 (plan section 3.7): the mode-aware session-tool guard
# in hooks/dispatch.py. The payload shapes are the ones observed live on
# 2026-12-12 (ZCode Desktop 4.2.0; evidence capture.log, sha256 c9adda70...):
# every PreToolUse field in snake_case and camelCase, the session id in
# session_id and sessionId, the tool under its own name.
# ---------------------------------------------------------------------------

_TIER2_SESSION_ENV = ("ZCODE_SESSION_ID", "CLAUDE_SESSION_ID", "CLAUDE_CODE_SESSION_ID")
_TIER2_ABSENT = object()
_TIER2_OWNER = "sess_00000000-0000-4000-8000-0000000000ff"
_TIER2_GAMMA = "sess_00000000-0000-4000-8000-000000000009"
# Wave U (d) (owner word «делаем тоже», 2026-12-27): the Workflow family —
# every PascalCase tool name CONTAINING "Workflow": the legacy `Workflow` +
# the dynamic-workflows surface (the skill docs' enumeration: Create, Amend,
# Fill, Save, Eval + the run facades Get/Resume/List/Resolve +
# ListSavedWorkflows). Mode-gated RIDE-like: route-deny, chain-admit without
# a target check (weak_spots:21(d) closure).
WORKFLOW_FAMILY_NAMES = (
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
)


class _Tier2GuardCase(HooksTestBase):
    """Fixtures of the Tier 2 guard tests: the relay repo, packets in the
    store, the observed payload shape, and a runner that keeps the session
    ids of the process running the tests away from the dispatcher."""

    def setUp(self):
        super().setUp()
        import tests.test_wave_u_relay as relay  # fixture helpers only

        self.relay = relay
        self.alpha = relay.SESSION["agent-alpha"]
        self.beta = relay.SESSION["agent-beta"]
        self.dispatcher_chat = relay.SESSION[relay.DISPATCHER_ROLE]
        self.peers = list(relay.PEER_ROSTER)

    # -- fixtures -----------------------------------------------------------

    def _repo(self, *, block=_TIER2_ABSENT, launch="chain", relay_policy="enabled"):
        """The relay fixture (registry, profiles, launch record) in the temp repo."""
        relay = self.relay
        shutil.rmtree(self.root / ".agents" / "handoffs", ignore_errors=True)
        relay._build_repo(
            self.root,
            relay=relay_policy,
            block=relay.CHAIN if block is _TIER2_ABSENT else block,
            launch=launch,
        )

    def _add_gamma(self):
        """A third launched role chat in the launch record."""
        relay = self.relay
        role = "agent-gamma"
        actor = f"{relay.PROJECT_ID}::claude-code::{relay.INSTALLATION}::{role}"
        path = self.root / ".agents" / "reports" / relay.INSTALLATION / "manage" / "manage-1.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["launch"]["roles"][role] = {
            "session_id": _TIER2_GAMMA,
            "model": relay.MODEL,
            "activation": "verified",
            "attempts": 1,
            "detail": f"ACTIVATED | {actor}",
        }
        report["launch"]["models"][role] = relay.MODEL
        report["bindings"][role] = {
            relay.INSTALLATION: {"status": "active", "actor_id": actor, "profile_path": f".agents/team/{role}/profile.md"}
        }
        report["roles"]["created"] = list(report["roles"]["created"]) + [role]
        path.write_text(json.dumps(report), encoding="utf-8")

    def _packet(
        self,
        role,
        *,
        sender="dispatcher",
        kind="handoff",
        roster=None,
        mode=_TIER2_ABSENT,
        created="2026-12-13T01:00:00Z",
        folder="inbox",
        to=None,
        installation=None,
    ):
        """A packet file in ``role``'s store, in the shape the relay engine writes."""
        relay = self.relay
        senders = {
            "dispatcher": (relay.DISPATCHER_ROLE, relay.DISPATCHER),
            "alpha": ("agent-alpha", relay.ALPHA),
            "beta": ("agent-beta", relay.BETA),
            # another actor behind the dispatcher role: not the recorded one
            "outsider": (relay.DISPATCHER_ROLE, f"{relay.PROJECT_ID}::claude-code::{relay.INSTALLATION}::someone-else"),
            # the recorded actor of the dispatcher under the label of another role
            "mislabelled": ("agent-alpha", relay.DISPATCHER),
        }
        from_role, actor = senders[sender]
        self._seq = getattr(self, "_seq", 0) + 1
        packet_id = f"h-{self._seq:012x}"
        packet = {
            "schema_version": "1.0.0",
            "kind": kind,
            "packet_id": packet_id,
            "in_reply_to": None,
            "from": {
                "role": from_role,
                "actor_id": actor,
                "installation": relay.INSTALLATION if installation is None else installation,
            },
            "to": {"role": role if to is None else to},
            "skill": None,
            "authority": "notify_only",
            "plan_ref": None,
            "subject": "Wave U packet",
            "body": "body",
            "facts": {},
            "created_at": created,
        }
        if mode is not _TIER2_ABSENT:
            packet["mode"] = mode
        if roster is not None:
            packet["roster"] = roster
        directory = self.root / ".agents" / "handoffs" / role / folder
        directory.mkdir(parents=True, exist_ok=True)
        stamp = created.replace("-", "").replace(":", "")
        (directory / f"{stamp}-{packet_id}.json").write_text(json.dumps(packet, indent=2), encoding="utf-8")
        return packet

    def _call(self, tool, tool_input=None, session_id=_TIER2_ABSENT, **extra):
        """A PreToolUse payload in the observed shape: 20 keys, no session id
        unless one is given."""
        tool_input = {} if tool_input is None else tool_input
        payload = {
            "cwd": str(self.root),
            "hookEventName": "PreToolUse",
            "hook_event_name": "PreToolUse",
            "mode": "yolo",
            "permission_mode": "yolo",
            "riskLevel": "low",
            "sessionId": session_id,
            "session_id": session_id,
            "sideEffectScope": "none",
            "timestamp": "2026-12-12T14:14:51.198Z",
            "toolCallId": "call_tier2",
            "toolInput": tool_input,
            "toolName": tool,
            "tool_input": tool_input,
            "tool_name": tool,
            "tool_use_id": "call_tier2",
            "traceId": "trace_tier2",
            "transcriptPath": "N/A",
            "transcript_path": "N/A",
            "turnId": "turn_tier2",
        }
        if session_id is _TIER2_ABSENT:
            del payload["sessionId"]
            del payload["session_id"]
        payload.update(extra)
        return payload

    def _guard(self, payload, *, harness="claude-code", env=None):
        """Run the dispatcher on the payload; the session ids of the process
        that runs the tests never reach it."""
        run_env = {key: value for key, value in os.environ.items() if key not in _TIER2_SESSION_ENV}
        run_env.update(env or {})
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "hooks" / "dispatch.py"), "--harness", harness, "--event", "pre-tool-use"],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            # The producer end of the utf-8 contract (hooks/dispatch.py
            # reconfigures both streams; CI windows-3.12 red run 52110318542):
            # decode utf-8, never the locale, so the deny reason on stderr
            # equals the decoded JSON reason on every host.
            encoding="utf-8",
            cwd=str(self.root),
            env=run_env,
        )
        return proc.returncode, proc.stdout, proc.stderr

    @staticmethod
    def _decision(stdout):
        """The decision of a dispatcher answer, whichever harness shape it has."""
        data = json.loads(stdout)
        for keys in (("hookSpecificOutput", "permissionDecision"), ("permissionDecision",), ("permission",), ("decision",)):
            node = data
            for key in keys:
                node = node.get(key) if isinstance(node, dict) else None
            if isinstance(node, str) and node:
                return {"block": "deny"}.get(node, node)
        return "allow"

    # The two guards of Wave U Tier 2 - the only deny paths whose reason
    # rides stderr since A21 G1. A denial of any other guard (the Bash
    # anti-bypass, the boundary gate, the token and carrier guards) keeps
    # the empty-stderr shape: the scope guard of packet h-53c2bd29016c
    # touches the deny emit path of the Tier 2 pair only.
    _TIER2_DENY_PREFIXES = ("Meta-Project session-tool guard: ", "Meta-Project ledger guard: ")

    def _verdict(self, payload, **kwargs):
        rc, out, err = self._guard(payload, **kwargs)
        decision = self._decision(out)
        # A21 G1 moved this lock, never weakened it: a TIER 2 deny on the two
        # harnesses that read only the stderr of an exit-2 run carries the
        # permissionDecisionReason there verbatim; every other response -
        # allow, a denial of another guard, any other harness - keeps the
        # empty-stderr lock.
        reason = None
        if decision == "deny" and kwargs.get("harness", "claude-code").strip().lower() in ("claude-code", "zcode"):
            reason = json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]
        if reason is not None and reason.startswith(self._TIER2_DENY_PREFIXES):
            self.assertEqual(err.strip(), reason, out)
        else:
            self.assertEqual(err, "", out)
        return decision

    def _reason(self, payload, **kwargs):
        """The deny reason of a claude-code answer - and since A21 G1 the same
        text verbatim on stderr for the two harnesses that read only it on an
        exit-2 run; rc and the stdout JSON keep their locked shape."""
        rc, out, err = self._guard(payload, **kwargs)
        self.assertEqual(rc, 2, out)
        reason = json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]
        if kwargs.get("harness", "claude-code").strip().lower() in ("claude-code", "zcode"):
            self.assertEqual(err.strip(), reason, out)
        else:
            self.assertEqual(err, "", out)
        return reason

    def _set_orchestration(self, block):
        """Change the orchestration block of the fixture installation in place."""
        path = self.root / ".agents" / "meta-project.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        registry["installations"][self.relay.INSTALLATION]["orchestration"] = block
        path.write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8")

    def _tree(self):
        return sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))

    def _ledger(self, *assignments):
        """A ledger in the shape scripts/record_step.py writes. Each argument
        is (number, in flight, mode or None): one Assignment row with its
        plan, mode and status lines, and one task row under it."""
        lines = ["# Current and Active Project Tasks", "", "## Execution Plan and Checklist"]
        for number, in_flight, mode in assignments:
            lines += [
                "",
                f"- [{'>' if in_flight else 'x'}] [{self.relay.DISPATCHER} @ 2026-12-13 17:56] "
                f"**Assignment {number}:** a fixture Assignment",
                "  - plan: n/a",
            ]
            if mode is not None:
                lines.append(f"  - mode: {mode}")
            lines += [
                "  - status: open - 0 of 1 tasks closed",
                "",
                f"- [>] [{self.relay.ALPHA} @ 2026-12-13 18:00] Step {number}01: a task of the fixture",
                "  - goal: a fixture goal",
            ]
        path = self.root / ".agents" / "project_knowledge" / "tasks.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def _green_agents(self):
        """Zone .agents/** and templates/** of the fixture as Green, so that a
        write no guard denies reaches the verdict allow."""
        (self.pk_dir / "boundaries.md").write_text(
            "# Boundaries\n\n## Green Zone\n- `scripts/**`\n- `.agents/**`\n- `templates/**`\n", encoding="utf-8"
        )

    @staticmethod
    def _clear_path(path):
        """Remove whatever sits at a path (a directory, or the file a former
        iteration left) and wait until it is gone: on Windows a removed
        directory can linger for a moment."""
        for _ in range(50):
            try:
                if path.is_dir():
                    shutil.rmtree(path)
                elif path.exists() or path.is_symlink():
                    path.unlink()
                if not (path.exists() or path.is_symlink()):
                    return
            except OSError:
                pass
            time.sleep(0.1)
        raise AssertionError(f"the path could not be cleared: {path}")

    @property
    def _reports(self):
        """The reports directory of the fixture installation."""
        return self.root / ".agents" / "reports" / self.relay.INSTALLATION / "manage"

    def _break_reports_dir(self, state):
        """Leave the reports directory of the fixture installation in a state
        where the launch-record helper answers that there is no report."""
        reports = self._reports
        self._clear_path(reports)
        if state == "file":
            reports.parent.mkdir(parents=True, exist_ok=True)
            reports.write_text("a file where the reports directory would be needed", encoding="utf-8")
        else:
            reports.mkdir(parents=True)
        return reports

    # -- the subject: which chat the guard governs ---------------------------


class TestWaveUTier2GuardSubject(_Tier2GuardCase):
    """Which chat the guard governs: a recorded role chat, nobody else."""

    def test_route_mode_denies_every_session_tool_to_a_recorded_role_chat(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        tools = [
            "SendToSession",
            "OpenSession",
            "WaitSessions",
            "ReadSession",
            "ListSessions",
            "CreateSession",
            "ForkSession",
            "InterruptSession",
            "CronCreate",
        ]
        for caller in (self.alpha, self.beta):
            for tool in tools:
                with self.subTest(caller=caller, tool=tool):
                    self.assertEqual(self._verdict(self._call(tool, {"sessionId": self.beta}, caller)), "deny")

    def test_the_recorded_dispatcher_chat_is_exempt_and_an_unrecorded_chat_is_no_role_chat(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        for caller, expected in ((self.dispatcher_chat, "allow"), (_TIER2_OWNER, "allow"), (self.alpha, "deny")):
            with self.subTest(caller=caller):
                self.assertEqual(self._verdict(self._call("CreateSession", {"prompt": "x"}, caller)), expected)
        self.assertIn("in every mode", self._reason(self._call("CreateSession", {"prompt": "x"}, self.alpha)))

    def test_an_installation_without_a_launch_record_has_no_subject(self):
        # zc-main today: binding standalone, no chat ever recorded
        self._repo(block=self.relay._NO_BLOCK, launch=None)
        self.assertEqual(self._verdict(self._call("CreateSession", {"prompt": "x"}, _TIER2_OWNER)), "allow")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "allow")
        # ... but a call that names no chat anywhere is still denied
        self.assertEqual(self._verdict(self._call("CreateSession", {"prompt": "x"})), "deny")
        self.assertIn("no session id", self._reason(self._call("CreateSession", {"prompt": "x"})))

        # a hosted installation where manage never ran: the deployment chat
        # that will launch the team is no role chat either
        self._repo(launch=None)
        self.assertEqual(self._verdict(self._call("CreateSession", {"prompt": "x"}, _TIER2_OWNER)), "allow")
        self.assertFalse((self.root / ".agents" / "reports" / self.relay.INSTALLATION / "manage").exists())

    # -- the fallback, without an open Assignment: the first packet, then the registry


class TestWaveUTier2GuardMode(_Tier2GuardCase):
    """The mode of a task without an open Assignment: the installation's
    effective mode — the confirmed basis (rule T3). Since W8.3 no packet is
    a mode source: the dispatcher's first packet — and every packet — is
    recorded metadata, and the forge path of the weak-spots entry (a governed
    chat writing a dispatcher-identity packet into its own store) no longer
    elevates. The Assignment mode line is the primary source since task T7b
    (TestWaveUTier2GuardModeLine); these fixtures carry no ledger."""

    def test_the_installation_gives_the_mode_when_no_assignment_is_open(self):
        # W8.3: no packet is a mode source. The installation's effective mode
        # is the confirmed basis, and a mid-flight switch REACHES a task
        # without an Assignment row (the scoped guarantee of
        # session-launch.md); a packet can neither elevate nor demote it.
        self._repo()
        self.assertFalse((self.root / ".agents" / "project_knowledge" / "tasks.md").exists())  # no Assignment row
        self._packet("agent-alpha", roster=self.peers, mode="route")  # a packet claiming route under a chain installation
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "allow")
        self._set_orchestration(self.relay.ROUTE)  # the installation switches mid-flight
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "deny")
        self.assertEqual(self._verdict(self._call("CreateSession", {"prompt": "x"}, self.alpha)), "deny")

        self._repo(block=self.relay.ROUTE, launch="route")
        self._packet("agent-alpha", roster=self.peers, mode="chain")
        self._set_orchestration(self.relay.CHAIN)  # the mirror switch
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "allow")
        # a role that got no packet follows the installation (the launch fallback)
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.alpha}, self.beta)), "allow")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": _TIER2_OWNER}, self.beta)), "deny")

    def test_no_packet_sets_the_mode_of_a_task_without_an_assignment(self):
        # W8.3: the records are equally inert — under a route installation no
        # packet elevates, whatever it carries and however new it is.
        self._repo(block=self.relay.ROUTE, launch="route")
        self._packet("agent-alpha", roster=self.peers, mode="chain", created="2026-12-13T01:00:00Z")
        self._packet("agent-alpha", roster=self.peers, mode="chain", created="2026-12-13T02:00:00Z")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "deny")

    def test_a_delivered_first_packet_gives_neither_the_roster_nor_the_mode(self):
        # W8.3 + Direction A: BOTH halves are dead — the mode half since W8.3
        # (the installation governs: a delivered chain packet under a route
        # installation elevates nothing, and a delivered route packet under a
        # chain installation demotes nothing); the roster half since Direction
        # A (the peers are the launch record's — the anchor feeds nothing).
        self._repo(block=self.relay.ROUTE, launch="route")
        self._packet("agent-alpha", roster=self.peers, mode="chain", folder="delivered")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "deny")
        self._repo(block=self.relay.CHAIN, launch="chain")
        self._packet("agent-alpha", roster=self.peers, mode="route", folder="delivered")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "allow")

    def test_no_sender_s_packet_elevates_a_task_without_an_assignment(self):
        # W8.3, the strengthened rule: the sender checks of T2 are moot for
        # the mode — a chain packet from the recorded dispatcher AND from
        # every other shape is inert under a route installation (the forge
        # path closed at the source).
        shapes = (
            {"sender": "dispatcher"},
            {"sender": "beta"},
            {"sender": "outsider"},
            {"sender": "mislabelled"},
            {"kind": "rework"},
            {"installation": "ag-main"},
        )
        for shape in shapes:
            with self.subTest(shape=shape):
                self._repo(block=self.relay.ROUTE, launch="route")
                self._packet("agent-alpha", roster=self.peers, mode="chain", **shape)
                self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "deny")

    def test_a_packet_addressed_to_another_role_is_no_chain_record(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        self._packet("agent-alpha", to="agent-beta", roster=self.peers, mode="chain")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "deny")

    def test_chain_runs_only_where_the_installation_declares_it_and_can_host_it(self):
        # rule T3, unchanged by W8.3 and no longer carried by any packet:
        # the standalone binding and the disabled relay each resolve to
        # route on their own — the chain packet beside them stays metadata.
        for label, block, relay_policy in (
            ("standalone binding", self.relay.STANDALONE_CHAIN, "enabled"),
            ("relay disabled", self.relay.CHAIN, "disabled"),
        ):
            with self.subTest(case=label):
                self._repo(block=block, launch="chain", relay_policy=relay_policy)
                self._packet("agent-alpha", roster=self.peers, mode="chain")
                self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "deny")

    def test_the_payload_mode_fields_are_never_read_as_the_interaction_mode(self):
        # `mode` and `permission_mode` in the payload are the chat's permission mode
        self._repo(block=self.relay.ROUTE, launch="route")
        payload = self._call("SendToSession", {"sessionId": self.beta}, self.alpha, mode="chain", permission_mode="chain")
        self.assertEqual(self._verdict(payload), "deny")

        self._repo()
        self._packet("agent-alpha", roster=self.peers, mode="chain")
        payload = self._call("SendToSession", {"sessionId": self.beta}, self.alpha, mode="route", permission_mode="route")
        self.assertEqual(self._verdict(payload), "allow")

    def test_the_forge_path_a_dispatcher_identity_packet_in_the_chat_s_own_store_does_not_elevate(self):
        # The weak-spots forge path, verbatim: a route installation, no open
        # Assignment, and the role chat's OWN store holding a first packet
        # from the dispatcher identity with mode: chain and the roster — a
        # governed chat can write that file itself. W8.3: the guard reads no
        # mode from any packet; the installation's route governs and the
        # peer send is denied (the doorbell exception stands).
        self._repo(block=self.relay.ROUTE, launch="route")
        self.assertFalse((self.root / ".agents" / "project_knowledge" / "tasks.md").exists())
        self._packet("agent-alpha", roster=self.peers, mode="chain")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "deny")
        self.assertEqual(
            self._verdict(self._call("SendToSession", {"sessionId": self.dispatcher_chat}, self.alpha)),
            "allow",
        )

    def test_the_confirmed_basis_stands_alone_a_chain_installation_needs_no_packet(self):
        # Rule T3 unchanged: the installation's effective mode is the
        # confirmed basis — a chain installation that can run admits the
        # launch-fallback peers with NO packet in the store at all.
        self._repo(block=self.relay.CHAIN, launch="chain")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "allow")
        self.assertEqual(self._verdict(self._call("CreateSession", {"prompt": "x"}, self.alpha)), "deny")

    # -- the targets in chain mode ------------------------------------------


class TestWaveUTier2GuardTargets(_Tier2GuardCase):
    """What a role chat may address in chain mode."""

    def test_chain_mode_admits_a_roster_peer_and_denies_every_other_target(self):
        self._repo()
        self._packet("agent-alpha", roster=self.peers, mode="chain")
        for tool in ("SendToSession", "OpenSession"):
            with self.subTest(tool=tool):
                self.assertEqual(self._verdict(self._call(tool, {"sessionId": self.beta}, self.alpha)), "allow")
                for stranger in ("sess_unknown", _TIER2_OWNER):
                    self.assertEqual(self._verdict(self._call(tool, {"sessionId": stranger}, self.alpha)), "deny")
        reason = self._reason(self._call("SendToSession", {"sessionId": _TIER2_OWNER}, self.alpha))
        self.assertIn("not a roster peer", reason)

    def test_dispatcher_chat_admission_in_chain_and_the_route_doorbell(self):
        # Chain: the escalation leg — the chain branch admits the dispatcher
        # chat beside the roster peers.
        self._repo()
        self._packet("agent-alpha", roster=self.peers, mode="chain")
        for tool in ("SendToSession", "OpenSession"):
            self.assertEqual(self._verdict(self._call(tool, {"sessionId": self.dispatcher_chat}, self.alpha)), "allow")

        # Route: this lock asserted the pre-Lane-D denial of the dispatcher
        # chat. The report doorbell (packet h-9e4356c41ae9, Lane D) is the
        # owner-approved exception: under route the two target tools toward
        # the dispatcher's recorded chat are the ONE admission; the lock
        # keeps its meaning on every other route call.
        self._repo(block=self.relay.ROUTE, launch="route")
        for tool in ("SendToSession", "OpenSession"):
            self.assertEqual(self._verdict(self._call(tool, {"sessionId": self.dispatcher_chat}, self.alpha)), "allow")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "deny")
        self.assertEqual(self._verdict(self._call("CreateSession", {"prompt": "x"}, self.alpha)), "deny")

    def test_wait_and_read_ride_a_chain_without_a_target_check_and_stay_denied_in_route(self):
        # W8.3: the chain rides on the installation's mode now — no packet
        # establishes a task-scoped chain; the ride needs the installation.
        self._repo()  # an installation where chain can run
        wait = {"operations": [{"sessionId": _TIER2_OWNER, "commandId": "cmd-1"}]}
        self.assertEqual(self._verdict(self._call("WaitSessions", wait, self.alpha)), "allow")
        self.assertEqual(self._verdict(self._call("ReadSession", {"sessionId": _TIER2_OWNER, "view": "summary"}, self.alpha)), "allow")
        # the same two tools from a route installation stay route
        self._repo(block=self.relay.ROUTE, launch="route")
        self.assertEqual(self._verdict(self._call("WaitSessions", wait, self.alpha)), "deny")
        self.assertEqual(self._verdict(self._call("ReadSession", {"sessionId": self.alpha, "view": "summary"}, self.alpha)), "deny")

    def test_a_packet_roster_neither_restricts_nor_widens_the_launch_peers(self):
        # Direction A (the weak_spots:93 roster vector closed): the roster
        # field is inert metadata — the launch record names the peers. The
        # pre-fix lock asserted the anchor roster RESTRICTED the peers to its
        # entries; the steering that enabled is the retired vector.
        self._repo()
        self._add_gamma()
        self._packet("agent-alpha", roster=self.peers, mode="chain")  # alpha and beta only
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "allow")
        # recorded on the installation: admitted beside the (inert) roster
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": _TIER2_GAMMA}, self.alpha)), "allow")

        # the no-roster shape is unchanged: the launch record names the peers
        self._repo()
        self._add_gamma()
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": _TIER2_GAMMA}, self.alpha)), "allow")

    def test_a_stale_roster_entry_is_inert(self):
        # Direction A: the roster field names nothing — the stale id is not a
        # launch peer (still denied, never re-pointed); the recorded peer beta
        # is admitted regardless of the stale entry beside it.
        self._repo()
        stale = [{"role": "agent-beta", "session_id": "sess_stale_beta"}]
        self._packet("agent-alpha", roster=stale, mode="chain")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": "sess_stale_beta"}, self.alpha)), "deny")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "allow")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.dispatcher_chat}, self.alpha)), "allow")

    def test_a_misattributed_roster_entry_is_inert(self):
        # Direction A: the role/session pairing of a roster entry never binds
        # the guard again — the launch set is admitted as-is.
        self._repo()
        swapped = [{"role": "agent-beta", "session_id": self.alpha}]
        self._packet("agent-alpha", roster=swapped, mode="chain")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "allow")

        # a mixed roster (valid + misattributed) steers nothing either
        self._repo()
        self._add_gamma()
        mixed = self.peers + [{"role": "agent-gamma", "session_id": self.alpha}]
        self._packet("agent-alpha", roster=mixed, mode="chain")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "allow")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": _TIER2_GAMMA}, self.alpha)), "allow")

    def test_a_peer_packet_roster_steers_nothing(self):
        # Direction A: the step-2 vector is closed — a peer packet's roster is
        # inert; the role's peers are the launch record's (gamma admitted).
        self._repo()
        self._add_gamma()
        narrow = [{"role": "agent-alpha", "session_id": self.alpha}]
        self._packet("agent-beta", sender="alpha", roster=narrow)
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.alpha}, self.beta)), "allow")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": _TIER2_GAMMA}, self.beta)), "allow")

    def test_no_packet_roster_widens_or_narrows_the_launch_peers(self):
        # Direction A: the anchor roster and the peer roster are both inert —
        # alpha's peers are the launch record's (gamma included).
        self._repo()
        self._add_gamma()
        wide = self.peers + [{"role": "agent-gamma", "session_id": _TIER2_GAMMA}]
        self._packet("agent-alpha", roster=self.peers, mode="chain", created="2026-12-13T01:00:00Z")
        self._packet("agent-alpha", sender="beta", roster=wide, created="2026-12-13T02:00:00Z")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": _TIER2_GAMMA}, self.alpha)), "allow")

    def test_every_session_id_of_an_input_must_be_admitted(self):
        self._repo()
        self._packet("agent-alpha", roster=self.peers, mode="chain")
        call = self._call("OpenSession", {"sessionId": self.beta, "cc_session_id": _TIER2_OWNER}, self.alpha)
        self.assertEqual(self._verdict(call), "deny")


class TestWaveUTier2GuardRosterSteering(_Tier2GuardCase):
    """W8.3 Direction A (the weak_spots:93 residual — the roster vector): the
    launch record is the SOLE roster source. A governed role chat can write a
    packet file into its own store (Bash level — invisible to the hooks), and
    the anchor check matches the registry, which is public in-repo — so a
    packet from the recorded dispatcher identity is forgeable. Pre-Direction-A
    a forged packet's roster steered WHICH launch-recorded chats the role may
    message (steering WITHIN the recorded set — no privileges, the monopoly
    unconditional, no unrecorded targets). Direction A retires the
    packet-sourced branches: the anchor roster and the newest-since-anchor
    roster become inert metadata. Probe 2026-12-25: ZERO live packets in
    .agents/handoffs/ carry a roster — the effective peer set was already the
    launch fallback."""

    def test_a_forged_anchor_roster_steers_nothing(self):
        # (a) the anchor vector: a dispatcher-identity packet written into the
        # role's OWN store, carrying a launch-matching roster SUBSET — the
        # entries pass the launch validation, so pre-fix they narrow the peers
        # below the launch record (gamma steer-denied pre-fix).
        self._repo()
        self._add_gamma()
        forged = [
            {"role": "agent-alpha", "session_id": self.alpha},
            {"role": "agent-beta", "session_id": self.beta},
        ]
        self._packet("agent-alpha", roster=forged, mode="chain")
        self.assertEqual(
            self._verdict(self._call("SendToSession", {"sessionId": _TIER2_GAMMA}, self.alpha)),
            "allow",
        )
        self.assertEqual(
            self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)),
            "allow",
        )
        self.assertEqual(
            self._verdict(self._call("SendToSession", {"sessionId": "sess_unknown"}, self.alpha)),
            "deny",
        )

    def test_a_forged_non_anchor_packet_with_a_roster_steers_nothing(self):
        # (b) the step-2 vector: no dispatcher anchor at all — the role's own
        # packet (its own identity, forgeable by the chat that owns the store)
        # carries a launch-matching roster; pre-fix the newest-rostered-packet
        # branch takes it.
        self._repo()
        self._add_gamma()
        self._packet("agent-alpha", sender="alpha", roster=self.peers, mode="chain")
        self.assertEqual(
            self._verdict(self._call("SendToSession", {"sessionId": _TIER2_GAMMA}, self.alpha)),
            "allow",
        )

    def test_a_foreign_installation_packet_with_a_roster_steers_nothing(self):
        # (c) the B-domain vector: a packet bearing the dispatcher identity of
        # ANOTHER installation — the to.actor_id admission filter of the
        # rejected Direction B would pass it; Direction A ignores it the same
        # way (the roster field is inert from every packet).
        self._repo()
        self._add_gamma()
        self._packet(
            "agent-alpha",
            sender="dispatcher",
            installation="ag-main",
            roster=self.peers,
            mode="chain",
        )
        self.assertEqual(
            self._verdict(self._call("SendToSession", {"sessionId": _TIER2_GAMMA}, self.alpha)),
            "allow",
        )

    def test_a_legitimate_no_roster_packet_keeps_the_launch_fallback(self):
        # (d) the regression: the legitimate shape — a dispatcher packet with
        # NO roster field — keeps the launch fallback exactly as before
        # (Direction A changed nothing on this path; the probe: it was the
        # effective path for every live packet).
        self._repo()
        self._add_gamma()
        self._packet("agent-alpha", mode="chain")
        self.assertEqual(
            self._verdict(self._call("SendToSession", {"sessionId": _TIER2_GAMMA}, self.alpha)),
            "allow",
        )
        self.assertEqual(
            self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)),
            "allow",
        )
        self.assertEqual(
            self._verdict(self._call("SendToSession", {"sessionId": "sess_unknown"}, self.alpha)),
            "deny",
        )

    # -- unknown shapes and tools the guard does not govern ------------------


class TestWaveUTier2GuardShapes(_Tier2GuardCase):
    """Unknown session-tool shapes, and tools that are no session tools."""

    def test_unknown_session_tool_shapes_are_denied_to_a_recorded_role_chat(self):
        self._repo()
        self._packet("agent-alpha", roster=self.peers, mode="chain")
        calls = [
            ("DeleteSession", {"sessionId": self.beta}),
            ("PinSession", {"sessionId": self.beta}),
            ("RenameSession", {"sessionId": self.beta, "title": "x"}),
            ("CronList", {}),
            ("CronCreate", {"prompt": "x"}),
            ("DeferredToolCall", {"name": "CreateSession", "input": {"prompt": "x"}}),
            ("DeferredToolCall", {"name": "InterruptSession", "input": {"sessionId": self.beta}}),
            ("DeferredToolCall", {"input": {"sessionId": self.beta}}),
            ("SendToSession", "not a dict"),
            ("SendToSession", {"prompt": "x"}),
            ("OpenSession", {}),
        ]
        for tool, tool_input in calls:
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assertEqual(self._verdict(self._call(tool, tool_input, self.alpha)), "deny")
        self.assertIn("names no target session id", self._reason(self._call("SendToSession", {"prompt": "x"}, self.alpha)))
        self.assertIn("unknown shape", self._reason(self._call("DeferredToolCall", {"input": {}}, self.alpha)))

        # a wrapper around an admitted peer send is admitted
        wrapped = self._call("DeferredToolCall", {"name": "SendToSession", "input": {"sessionId": self.beta}}, self.alpha)
        self.assertEqual(self._verdict(wrapped), "allow")

    def test_a_payload_without_a_tool_name_is_judged_by_its_input(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        # acts on a chat: an unknown session-tool shape
        call = self._call("SendToSession", {"sessionId": self.beta}, self.alpha)
        del call["tool_name"]
        del call["toolName"]
        self.assertEqual(self._verdict(call), "deny")
        self.assertIn("unknown shape", self._reason(call))
        # names no chat: not a session call, the file gate decides (scripts/** is Green here)
        call = self._call("Edit", {"file_path": "scripts/check_boundaries.py", "old_string": "# check", "new_string": "# check!"}, self.alpha)
        del call["tool_name"]
        del call["toolName"]
        self.assertEqual(self._verdict(call), "allow")

    def test_tools_that_are_not_session_tools_keep_their_verdict(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        calls = [
            ("ListModels", {}),
            ("ToolSearch", {"query": "select:ListModels", "max_results": 1}),
            ("ListProjects", {}),
            ("TaskStop", {"task_id": "task-1"}),
            ("DeferredToolCall", {"name": "TodoRead", "input": {}}),
            ("mcp__db__CreateSession", {"user": "u"}),
            ("Bash", {"command": "git status"}),
        ]
        for tool, tool_input in calls:
            with self.subTest(tool=tool):
                self.assertEqual(self._verdict(self._call(tool, tool_input, self.alpha)), "allow")
        # ... from a chat the guard does govern
        self.assertEqual(self._verdict(self._call("CreateSession", {"prompt": "x"}, self.alpha)), "deny")

    def test_a_session_tool_with_the_word_in_the_middle_of_its_name_is_a_session_tool(self):
        # the manifest matcher routes every name that contains Session to the guard
        for launch in ("chain", "route"):
            with self.subTest(launch=launch):
                self._repo(launch=launch)
                self._packet("agent-alpha", roster=self.peers, mode="chain")
                for tool in ("SetSessionArchived", "SetSessionPinned"):
                    self.assertEqual(self._verdict(self._call(tool, {"sessionId": self.beta}, self.alpha)), "deny")
                reason = self._reason(self._call("SetSessionArchived", {"sessionId": self.beta}, self.alpha))
                self.assertIn("in every mode", reason)
        # a wrapper around one is governed by its inner name as well
        wrapped = self._call("DeferredToolCall", {"name": "SetSessionArchived", "input": {"sessionId": self.beta}}, self.alpha)
        self.assertEqual(self._verdict(wrapped), "deny")
        # ... and a chat the launch record does not name keeps it
        self.assertEqual(self._verdict(self._call("SetSessionArchived", {"sessionId": self.beta}, _TIER2_OWNER)), "allow")

    # -- where the identity comes from --------------------------------------


class TestWaveUTier2GuardIdentity(_Tier2GuardCase):
    """The id of the calling chat: the payload first, then the environment."""

    def test_the_hook_environment_supplies_the_identity_when_the_payload_has_none(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        call = self._call("CreateSession", {"prompt": "x"})
        for name in _TIER2_SESSION_ENV:
            with self.subTest(name=name):
                self.assertEqual(self._verdict(call, env={name: self.alpha}), "deny")
                self.assertEqual(self._verdict(call, env={name: _TIER2_OWNER}), "allow")
        self.assertEqual(self._verdict(call), "deny")
        # an empty value falls through to the next name
        empty = {"ZCODE_SESSION_ID": "", "CLAUDE_SESSION_ID": self.alpha}
        self.assertEqual(self._verdict(call, env=empty), "deny")
        self.assertEqual(self._verdict(call, env={**empty, "CLAUDE_SESSION_ID": _TIER2_OWNER}), "allow")

    def test_each_payload_key_alone_identifies_the_calling_chat(self):
        # a deny alone would not tell a governed chat from a chat without identity
        self._repo(block=self.relay.ROUTE, launch="route")
        for key in ("sessionId", "conversationId"):
            with self.subTest(key=key):
                role = self._call("CreateSession", {"prompt": "x"}, self.alpha)
                owner = self._call("CreateSession", {"prompt": "x"}, _TIER2_OWNER)
                for payload in (role, owner):
                    del payload["session_id"]
                    del payload["sessionId"]
                role[key] = self.alpha
                owner[key] = _TIER2_OWNER
                self.assertIn("in every mode", self._reason(role))
                self.assertEqual(self._verdict(owner), "allow")

    def test_the_payload_identity_wins_over_a_different_environment_value(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        owner = self._call("CreateSession", {"prompt": "x"}, _TIER2_OWNER)
        self.assertEqual(self._verdict(owner, env={"ZCODE_SESSION_ID": self.alpha}), "allow")
        role = self._call("CreateSession", {"prompt": "x"}, self.alpha)
        self.assertEqual(self._verdict(role, env={"ZCODE_SESSION_ID": _TIER2_OWNER}), "deny")

    # -- fail-closed states and the standing properties ----------------------


class TestWaveUTier2GuardFailClosed(_Tier2GuardCase):
    """Unreadable records, an internal error, zero writes, every harness."""

    def test_an_unreadable_registry_or_launch_record_fails_closed(self):
        self._repo()
        registry = self.root / ".agents" / "meta-project.json"
        good = registry.read_text(encoding="utf-8")
        for broken in ("{not json", None):
            with self.subTest(registry=broken):
                if broken is None:
                    registry.unlink()
                else:
                    registry.write_text(broken, encoding="utf-8")
                for caller in (self.alpha, self.dispatcher_chat, _TIER2_OWNER):
                    self.assertEqual(self._verdict(self._call("CreateSession", {"prompt": "x"}, caller)), "deny")
        self.assertIn("unreadable", self._reason(self._call("CreateSession", {"prompt": "x"}, self.alpha)).lower())
        registry.write_text(good, encoding="utf-8")

        report = self.root / ".agents" / "reports" / self.relay.INSTALLATION / "manage" / "manage-1.json"
        report.write_text("{not json", encoding="utf-8")
        for caller in (self.alpha, _TIER2_OWNER):
            with self.subTest(report="unreadable", caller=caller):
                self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, caller)), "deny")
        reason = self._reason(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)).lower()
        self.assertIn("unreadable", reason)

        # ... but a broken report costs nothing where no chat is ever launched
        self._set_orchestration(self.relay.STANDALONE_CHAIN)
        self.assertEqual(self._verdict(self._call("CreateSession", {"prompt": "x"}, _TIER2_OWNER)), "allow")

    def test_a_reports_directory_without_a_readable_report_fails_closed_on_a_hosted_installation(self):
        # a file where the directory should be, or an empty directory, is no absence:
        # chats were launched there, and no record says which
        for state in ("file", "empty"):
            with self.subTest(state=state):
                self._clear_path(self._reports)  # a former iteration may have left a file
                self._repo()
                reports = self._break_reports_dir(state)
                for caller in (self.alpha, self.dispatcher_chat, _TIER2_OWNER):
                    self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, caller)), "deny")
                reason = self._reason(self._call("SendToSession", {"sessionId": self.beta}, self.alpha))
                self.assertIn("no readable latest manage report", reason.lower())
                self.assertIn(reports.relative_to(self.root).as_posix().lower(), reason.lower())
                self._clear_path(reports)
        # ... but it costs nothing where no chat is ever launched
        self._set_orchestration(self.relay.STANDALONE_CHAIN)
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, _TIER2_OWNER)), "allow")

    def test_a_broken_record_of_one_installation_does_not_govern_the_chats_of_another(self):
        # the subject is settled where the records are readable; a broken record
        # denies only a chat that no readable record identifies
        broken = self.root / ".agents" / "reports" / "dd-main" / "manage"
        for state in ("file", "corrupt"):
            with self.subTest(state=state):
                self._repo()
                self._packet("agent-alpha", roster=self.peers, mode="chain")
                registry_path = self.root / ".agents" / "meta-project.json"
                registry = json.loads(registry_path.read_text(encoding="utf-8"))
                registry["installations"]["dd-main"] = {
                    "harness_id": "claude-code",
                    "status": "active",
                    "orchestration": dict(self.relay.CHAIN),
                }
                registry_path.write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8")
                if broken.exists() or broken.is_symlink():
                    self._clear_path(broken)
                broken.parent.mkdir(parents=True, exist_ok=True)
                if state == "file":
                    broken.write_text("a file where the reports directory would be needed", encoding="utf-8")
                else:
                    broken.mkdir()
                    (broken / "latest.json").write_text(json.dumps({"path": "manage-1.json"}), encoding="utf-8")
                    (broken / "manage-1.json").write_text("{not json", encoding="utf-8")

                # the chats the readable record of cc-main names are judged by it alone
                self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "allow")
                self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": _TIER2_OWNER}, self.alpha)), "deny")
                self.assertEqual(self._verdict(self._call("CreateSession", {"prompt": "x"}, self.alpha)), "deny")
                self.assertEqual(self._verdict(self._call("CreateSession", {"prompt": "x"}, self.dispatcher_chat)), "allow")
                # a chat no readable record names may be a role chat of the broken installation
                call = self._call("CreateSession", {"prompt": "x"}, _TIER2_OWNER)
                self.assertEqual(self._verdict(call), "deny")
                self.assertIn("dd-main", self._reason(call))

    def test_a_launch_record_lookup_that_raises_fails_closed_like_an_unreadable_record(self):
        # a directory the helper cannot list raises instead of answering
        import hooks.dispatch as dispatch
        from unittest import mock

        self._repo()
        store = dispatch._load_shared("handoff_channel", self.root)
        call = ("sendtosession", {"sessionId": self.beta})
        send = self._call("SendToSession", call[1], self.alpha)
        owner = self._call("SendToSession", call[1], _TIER2_OWNER)
        # hermetic: the guard runs in this process, so its session names are blanked here
        with mock.patch.dict(os.environ, dict.fromkeys(_TIER2_SESSION_ENV, "")):
            with mock.patch.object(store, "_launch_record", side_effect=PermissionError("supersecret-value-123")):
                for payload in (send, owner):
                    reason = dispatch._session_guard_reason(self.root, payload, *call)
                    self.assertIsInstance(reason, str)  # a deny reason, never None
                    self.assertIn("no readable latest manage report", reason)
                    self.assertNotIn("internal error", reason)
                    self.assertNotIn("supersecret-value-123", reason)  # the text of the error is never echoed
            # ... an installation that cannot host a dispatcher launches no chat
            self._set_orchestration(self.relay.STANDALONE_CHAIN)
            self.assertIsNone(dispatch._session_guard_reason(self.root, owner, *call))

    def test_an_internal_error_of_the_guard_denies_instead_of_letting_the_call_through(self):
        import hooks.dispatch as dispatch
        from unittest import mock

        self._repo()
        self._packet("agent-alpha", roster=self.peers, mode="chain")
        call = ("sendtosession", {"sessionId": self.beta})
        send = self._call("SendToSession", call[1], self.alpha)
        owner = self._call("SendToSession", call[1], _TIER2_OWNER)
        # hermetic: the guard runs in this process, so its session names are blanked here
        with mock.patch.dict(os.environ, dict.fromkeys(_TIER2_SESSION_ENV, "")):
            # healthy: an admitted peer send
            self.assertIsNone(dispatch._session_guard_reason(self.root, send, *call))

            def _broken(*args, **kwargs):
                raise RuntimeError("supersecret-value-123")

            original = dispatch._chain_packets
            dispatch._chain_packets = _broken
            try:
                reason = dispatch._session_guard_reason(self.root, send, *call)
                # a chat the launch record does not name is checked against nothing: no error, no deny
                self.assertIsNone(dispatch._session_guard_reason(self.root, owner, *call))
            finally:
                dispatch._chain_packets = original
        self.assertIsInstance(reason, str)  # a deny reason, never None: an unchecked call is not admitted
        self.assertIn("internal error (RuntimeError)", reason)
        self.assertNotIn("supersecret-value-123", reason)  # the text of the error is never echoed

    def test_the_guard_writes_nothing_and_never_echoes_the_environment(self):
        self._repo()
        self._packet("agent-alpha", roster=self.peers, mode="chain")
        before = self._tree()
        secret = "supersecret-value-123"  # PRIVACY-WAIVE: CREDENTIAL

        rc, out, err = self._guard(self._call("SendToSession", {"sessionId": _TIER2_OWNER}, self.alpha), env={"DIAG_FAKE_SECRET": secret})
        self.assertEqual((rc, self._decision(out)), (2, "deny"))
        # A21 G1 moved this lock: the reason rides stderr verbatim beside the
        # unchanged stdout JSON; the privacy locks below cover that text too.
        self.assertEqual(err.strip(), json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"])
        rc, out_env, err_env = self._guard(
            self._call("SendToSession", {"sessionId": _TIER2_OWNER}),  # identity from the environment
            env={"ZCODE_SESSION_ID": self.alpha, "DIAG_FAKE_SECRET": secret},
        )
        self.assertEqual((rc, self._decision(out_env)), (2, "deny"))
        self.assertEqual(err_env.strip(), json.loads(out_env)["hookSpecificOutput"]["permissionDecisionReason"])

        self.assertEqual(self._tree(), before)
        for stream in (out, err, out_env, err_env):
            self.assertNotIn(secret, stream)
            self.assertNotIn(self.alpha, stream)  # the caller's id is never echoed

    def test_the_deny_reaches_every_harness_in_its_own_shape(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        payload = self._call("CreateSession", {"prompt": "x"}, self.alpha)
        for harness, rc in (
            ("claude-code", 2),
            ("zcode", 2),
            ("codex", 2),
            ("cursor", 2),
            ("copilot", 2),
            ("gemini", 0),
            ("antigravity", 0),
        ):
            with self.subTest(harness=harness):
                got_rc, out, err = self._guard(payload, harness=harness)
                self.assertEqual(got_rc, rc, out)
                self.assertEqual(self._decision(out), "deny", out)
                # A21 G1 split this lock by harness: the two that read only the
                # stderr of an exit-2 run carry the reason there verbatim; the
                # other five keep the empty-stderr shape.
                if harness in ("claude-code", "zcode"):
                    reason = json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]
                    self.assertEqual(err.strip(), reason, out)
                else:
                    self.assertEqual(err, "", out)
        rc, out, err = self._guard(self._call("CreateSession", {"prompt": "x"}, _TIER2_OWNER), harness="zcode")
        self.assertEqual((rc, self._decision(out)), (0, "allow"))


# ---------------------------------------------------------------------------
# Wave U task T7b: the mode source of the guard (owner decision 2026-12-13).
# ---------------------------------------------------------------------------


class TestWaveUTier2GuardModeLine(_Tier2GuardCase):
    """The mode line of the open Assignment is the primary source of the task
    mode; without an open Assignment the installation's effective mode is the
    fallback — since W8.3 no packet is a source."""

    def _send(self, target=None):
        return self._call("SendToSession", {"sessionId": self.beta if target is None else target}, self.alpha)

    def test_the_assignment_mode_line_governs_over_the_first_packet(self):
        self._repo()  # an installation where chain can run
        self._packet("agent-alpha", roster=self.peers, mode="chain")
        self._ledger((3, True, "route"))  # the line says route: the packet's chain does not count
        self.assertEqual(self._verdict(self._send()), "deny")

        self._repo(block=self.relay.ROUTE, launch="route")
        self._packet("agent-alpha", roster=self.peers, mode="route")
        self._ledger((3, True, "chain"))  # the line says chain: the packet's route does not count
        self.assertEqual(self._verdict(self._send()), "allow")
        self.assertEqual(self._verdict(self._send(target=_TIER2_OWNER)), "deny")  # the launch record still binds
        self.assertEqual(self._verdict(self._call("CreateSession", {"prompt": "x"}, self.alpha)), "deny")

    def test_the_line_is_read_on_every_call(self):
        self._repo(block=self.relay.ROUTE, launch="route")  # no packet: the installation says route
        for mode, expected in (("route", "deny"), ("chain", "allow"), ("route", "deny")):
            with self.subTest(mode=mode):
                self._ledger((3, True, mode))  # the dispatcher changes the line between two calls
                self.assertEqual(self._verdict(self._send()), expected)

    def test_a_missing_or_malformed_mode_line_fails_closed_to_route(self):
        # the first packet and the installation both say chain: the line still decides
        self._repo()
        self._packet("agent-alpha", roster=self.peers, mode="chain")
        for mode in (None, "", "chain-ish", "Chain", "chain route", "route chain"):
            with self.subTest(mode=mode):
                self._ledger((3, True, mode))
                self.assertEqual(self._verdict(self._send()), "deny")
        self._ledger((3, True, "chain"))
        self.assertEqual(self._verdict(self._send()), "allow")

    def test_a_closed_assignment_confers_nothing(self):
        # a chat that still acts after its Assignment closed is a task without an
        # Assignment row: the installation's effective mode (W8.3 — no packet
        # is a source, so the dispatcher-identity packet elevates nothing)
        self._repo()
        self._ledger((2, False, "chain"))
        self.assertEqual(self._verdict(self._send()), "allow")  # the installation says chain
        self._set_orchestration(self.relay.ROUTE)
        self.assertEqual(self._verdict(self._send()), "deny")
        self._packet("agent-alpha", roster=self.peers, mode="chain")
        self.assertEqual(self._verdict(self._send()), "deny")  # W8.3: the packet does not elevate
        # ... and an open Assignment still governs over a closed one
        self._ledger((2, False, "chain"), (3, True, "route"))
        self.assertEqual(self._verdict(self._send()), "deny")

    def test_with_two_open_assignments_the_newest_governs(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        self._ledger((3, True, "route"), (4, True, "chain"))
        self.assertEqual(self._verdict(self._send()), "allow")
        self._ledger((4, True, "chain"), (3, True, "route"))  # the higher number governs, not the lower line
        self.assertEqual(self._verdict(self._send()), "allow")
        self._ledger((4, True, "route"), (3, True, "chain"))
        self.assertEqual(self._verdict(self._send()), "deny")

    def test_an_unreadable_ledger_fails_closed_to_route(self):
        self._repo()
        self._packet("agent-alpha", roster=self.peers, mode="chain")
        ledger = self._ledger((3, True, "route"))
        ledger.write_bytes(b"\xff\xfe\x00 not utf-8")
        self.assertEqual(self._verdict(self._send()), "deny")
        ledger.unlink()
        ledger.mkdir()  # a directory where the ledger should be
        self.assertEqual(self._verdict(self._send()), "deny")
        ledger.rmdir()
        # a ledger that is not there is no Assignment: the fallback decides
        self.assertEqual(self._verdict(self._send()), "allow")

    def test_an_installation_switch_leaves_the_task_under_its_line(self):
        self._repo()  # chain
        self._ledger((3, True, "chain"))
        self._set_orchestration(self.relay.ROUTE)  # the installation switches mid-flight (U8)
        self.assertEqual(self._verdict(self._send()), "allow")

        self._repo(block=self.relay.ROUTE, launch="route")
        self._ledger((3, True, "route"))
        self._set_orchestration(self.relay.CHAIN)
        self.assertEqual(self._verdict(self._send()), "deny")

    def test_a_chain_line_counts_only_where_chain_can_run(self):
        for label, block, relay_policy in (
            ("standalone binding", self.relay.STANDALONE_CHAIN, "enabled"),
            ("relay disabled", self.relay.CHAIN, "disabled"),
        ):
            with self.subTest(case=label):
                self._repo(block=block, launch="chain", relay_policy=relay_policy)
                self._ledger((3, True, "chain"))
                self.assertEqual(self._verdict(self._send()), "deny")

    def test_without_an_open_assignment_the_installation_gives_the_mode_whatever_the_packets_say(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        self._ledger((2, False, "chain"))  # nothing open: no Assignment row for the task
        self._packet("agent-alpha", roster=self.peers)  # a first packet that states no mode
        self.assertEqual(self._verdict(self._send()), "deny")  # the installation says route
        self._packet("agent-alpha", roster=self.peers, mode="chain", created="2026-12-13T02:00:00Z")  # and one that claims chain
        self.assertEqual(self._verdict(self._send()), "deny")  # W8.3: still the installation
        self._repo()  # ... and here it says chain
        self._ledger((2, False, "chain"))
        self._packet("agent-alpha", roster=self.peers, mode="route", created="2026-12-13T03:00:00Z")  # a packet claiming route
        self.assertEqual(self._verdict(self._send()), "allow")  # the installation governs


class TestWaveUTier2GuardLedger(_Tier2GuardCase):
    """The ledger is written by scripts/record_step.py alone: a governed role
    chat does not write it by hand (the second rule of the mode-source change)."""

    LEDGER = ".agents/project_knowledge/tasks.md"

    def setUp(self):
        super().setUp()
        self._repo(block=self.relay.ROUTE, launch="route")
        self._green_agents()
        self._ledger((3, True, "route"))

    def test_a_governed_role_chat_cannot_write_the_ledger_by_hand(self):
        before = self._tree()
        calls = [
            ("Edit", {"file_path": self.LEDGER, "old_string": "  - mode: route", "new_string": "  - mode: chain"}, {}),
            ("Edit", {"file_path": self.LEDGER, "old_string": "Step 301:", "new_string": "Step 302:"}, {}),
            ("Write", {"file_path": self.LEDGER, "content": "# rewritten"}, {}),
            ("MultiEdit", {"file_path": self.LEDGER, "edits": [{"old_string": "route", "new_string": "chain"}]}, {}),
            ("Edit", {"file_path": str(self.root / self.LEDGER), "old_string": "a", "new_string": "b"}, {}),
            ("Edit", {"file_path": "./" + self.LEDGER, "old_string": "a", "new_string": "b"}, {}),
            ("Edit", {"file_path": "../.agents/project_knowledge/tasks.md", "old_string": "a", "new_string": "b"}, {"cwd": str(self.root / "scripts")}),
        ]
        for tool, tool_input, extra in calls:
            with self.subTest(tool=tool, path=tool_input["file_path"]):
                self.assertEqual(self._verdict(self._call(tool, tool_input, self.alpha, **extra)), "deny")
        reason = self._reason(self._call("Edit", {"file_path": self.LEDGER, "old_string": "a", "new_string": "b"}, self.alpha))
        self.assertIn("record_step.py", reason)
        self.assertNotIn(self.alpha, reason)  # the caller's id is never echoed
        self.assertEqual(self._tree(), before)

    def test_the_ledger_stays_open_to_the_tool_path_the_read_tools_and_the_ungoverned_chats(self):
        ledger_edit = {"file_path": self.LEDGER, "old_string": "a", "new_string": "b"}
        # the tool path
        command = "python scripts/record_step.py --actor-id x --close 301 --summary done"
        self.assertEqual(self._verdict(self._call("Bash", {"command": command}, self.alpha)), "allow")
        # reading is never restricted (ADR #15)
        self.assertEqual(self._verdict(self._call("Read", {"file_path": self.LEDGER}, self.alpha)), "allow")
        # a chat the guard does not govern
        for caller in (self.dispatcher_chat, _TIER2_OWNER):
            with self.subTest(caller=caller):
                self.assertEqual(self._verdict(self._call("Edit", ledger_edit, caller)), "allow")
        # another file, even one called tasks.md
        for path in (".agents/project_knowledge/observations.md", "templates/project_knowledge/tasks.md"):
            with self.subTest(path=path):
                self.assertEqual(self._verdict(self._call("Edit", {"file_path": path, "old_string": "a", "new_string": "b"}, self.alpha)), "allow")
        # ... and the same governed chat is denied the ledger
        self.assertEqual(self._verdict(self._call("Edit", ledger_edit, self.alpha)), "deny")

    def test_a_call_without_identity_or_a_broken_record_cannot_write_the_ledger(self):
        edit = {"file_path": self.LEDGER, "old_string": "a", "new_string": "b"}
        self.assertEqual(self._verdict(self._call("Edit", edit)), "deny")  # no session id anywhere
        self.assertIn("no session id", self._reason(self._call("Edit", edit)))
        # a launch record that cannot be read on a hosted installation
        self._break_reports_dir("file")
        self.assertEqual(self._verdict(self._call("Edit", edit, _TIER2_OWNER)), "deny")
        # ... an installation that cannot host a dispatcher launches no chat
        self._set_orchestration(self.relay.STANDALONE_CHAIN)
        self.assertEqual(self._verdict(self._call("Edit", edit, _TIER2_OWNER)), "allow")

    def test_an_internal_error_of_the_ledger_check_denies_instead_of_letting_the_call_through(self):
        import hooks.dispatch as dispatch
        from unittest import mock

        payload = self._call("Edit", {"file_path": self.LEDGER, "old_string": "a", "new_string": "b"}, self.alpha)
        # hermetic: the guard runs in this process, so its session names are blanked here
        with mock.patch.dict(os.environ, dict.fromkeys(_TIER2_SESSION_ENV, "")):
            with mock.patch.object(dispatch, "_targets_ledger", side_effect=RuntimeError("supersecret-value-123")):
                reason = dispatch._ledger_guard_reason(self.root, payload)
        self.assertIsInstance(reason, str)  # a deny reason, never None: an unchecked write is not admitted
        self.assertIn("internal error (RuntimeError)", reason)
        self.assertNotIn("supersecret-value-123", reason)  # the text of the error is never echoed


class TestWaveUTier2GuardOverride(_Tier2GuardCase):
    """META_PROJECT_ALLOW_RED_ZONE=1 relaxes the boundary gate for a chat the
    guard does not govern and reaches neither Tier 2 guard: the pin of the
    scratch probe of Step 227, brought into the tree by the ledger engine
    polish II."""

    OVERRIDE = {"META_PROJECT_ALLOW_RED_ZONE": "1"}
    LEDGER = ".agents/project_knowledge/tasks.md"
    RED = ".github/workflows/ci.yml"

    def setUp(self):
        super().setUp()
        self._repo(block=self.relay.ROUTE, launch="route")
        self._ledger((3, True, "route"))
        (self.pk_dir / "boundaries.md").write_text(
            "# Boundaries\n\n## Green Zone\n- `scripts/**`\n- `.agents/**`\n- `templates/**`\n\n"
            "## Red Zone\n- `.github/**`\n",
            encoding="utf-8",
        )

    def test_the_override_reaches_neither_the_session_guard_nor_the_ledger_guard(self):
        red_edit = {"file_path": self.RED, "old_string": "a", "new_string": "b"}
        # control: the override is active in the hook on this fixture (a Red
        # zone path is stopped without it and admitted with it)
        without = self._verdict(self._call("Edit", red_edit, _TIER2_OWNER))
        self.assertNotEqual(without, "allow")
        self.assertEqual(self._verdict(self._call("Edit", red_edit, _TIER2_OWNER), env=self.OVERRIDE), "allow")

        # ... and reaches neither guard: a recorded role chat is still denied
        send = self._call("SendToSession", {"sessionId": self.beta}, self.alpha)
        edit = self._call("Edit", {"file_path": self.LEDGER, "old_string": "a", "new_string": "b"}, self.alpha)
        self.assertEqual(self._verdict(send, env=self.OVERRIDE), "deny")
        self.assertEqual(self._verdict(edit, env=self.OVERRIDE), "deny")
        self.assertIn("session-tool guard", self._reason(send, env=self.OVERRIDE))
        self.assertIn("ledger guard", self._reason(edit, env=self.OVERRIDE))

    def test_only_the_exact_value_is_an_override(self):
        red_edit = {"file_path": self.RED, "old_string": "a", "new_string": "b"}
        without = self._verdict(self._call("Edit", red_edit, _TIER2_OWNER))
        commit = {"command": "git commit --no-verify -m 'skip checks'"}
        self.assertEqual(self._verdict(self._call("Bash", commit, _TIER2_OWNER)), "deny")

        for value in ("true", "yes", "0", ""):
            with self.subTest(value=value):
                call = self._call("Edit", red_edit, _TIER2_OWNER)
                self.assertEqual(self._verdict(call, env={"META_PROJECT_ALLOW_RED_ZONE": value}), without)
                # the Bash guard takes the exact value too
                call = self._call("Bash", commit, _TIER2_OWNER)
                self.assertEqual(self._verdict(call, env={"META_PROJECT_ALLOW_RED_ZONE": value}), "deny")


class TestWaveUTier2GuardDeferredParity(_Tier2GuardCase):
    """A deferred tool arrives wrapped; no guard of the pre-tool-use path may
    change its verdict because of the wrapper.

    The session guard unwraps on its own path (`_session_tool_call`); the
    rest of the flow keys on the raw tool name and on the top-level payload
    paths, so a wrapped Edit/Write/Bash fell past the ledger guard, the
    boundary gate and the Bash anti-bypass guard alike (2026-12-19 probe: a
    wrapped ledger edit from a governed role chat was ADMITTED where the
    direct edit is denied, and a wrapped `git commit --no-verify` line was
    ADMITTED where the direct line is denied). The wrapper must be invisible
    to every guard: a wrapped call takes the verdict of its direct form.
    """

    LEDGER = ".agents/project_knowledge/tasks.md"
    RED = ".github/workflows/ci.yml"

    def setUp(self):
        super().setUp()
        self._repo(block=self.relay.ROUTE, launch="route")
        self._ledger((3, True, "route"))
        (self.pk_dir / "boundaries.md").write_text(
            "# Boundaries\n\n## Green Zone\n- `scripts/**`\n- `.agents/**`\n- `templates/**`\n\n"
            "## Red Zone\n- `.github/**`\n",
            encoding="utf-8",
        )

    def _wrapped(self, tool, tool_input, session_id=_TIER2_ABSENT, **extra):
        """The same call as the deferred-call mechanism delivers it: the
        wrapper name carrying the inner name and the inner input."""
        return self._call(
            "DeferredToolCall", {"name": tool, "input": tool_input}, session_id, **extra
        )

    def test_a_wrapped_ledger_write_is_denied_like_the_direct_write(self):
        calls = [
            ("Edit", {"file_path": self.LEDGER, "old_string": "a", "new_string": "b"}),
            ("Write", {"file_path": self.LEDGER, "content": "# rewritten"}),
            ("MultiEdit", {"file_path": self.LEDGER, "edits": [{"old_string": "route", "new_string": "chain"}]}),
            ("Edit", {"file_path": str(self.root / self.LEDGER), "old_string": "a", "new_string": "b"}),
            ("Edit", {"file_path": "./" + self.LEDGER, "old_string": "a", "new_string": "b"}),
        ]
        for tool, tool_input in calls:
            with self.subTest(tool=tool, path=tool_input["file_path"]):
                direct = self._verdict(self._call(tool, tool_input, self.alpha))
                self.assertEqual(direct, "deny")  # control: the ledger guard stops the direct write
                self.assertEqual(self._verdict(self._wrapped(tool, tool_input, self.alpha)), direct)
        reason = self._reason(
            self._wrapped("Edit", {"file_path": self.LEDGER, "old_string": "a", "new_string": "b"}, self.alpha)
        )
        self.assertIn("ledger guard", reason)

    def test_a_wrapped_red_zone_edit_keeps_the_boundary_verdict(self):
        edit = {"file_path": self.RED, "old_string": "a", "new_string": "b"}
        for caller in (self.alpha, self.dispatcher_chat, _TIER2_OWNER):
            with self.subTest(caller=caller):
                direct = self._verdict(self._call("Edit", edit, caller))
                self.assertNotEqual(direct, "allow")  # control: the fixture Red Zone stops a direct edit
                self.assertEqual(self._verdict(self._wrapped("Edit", edit, caller)), direct)

    def test_a_wrapped_bash_line_keeps_its_verdict(self):
        bypass = {"command": "git commit --no-verify -m 'skip checks'"}
        safe = {"command": "git status"}
        # the control denies: a parity of two allows would prove nothing
        self.assertEqual(self._verdict(self._call("Bash", bypass, _TIER2_OWNER)), "deny")
        for tool_input in (bypass, safe):
            with self.subTest(command=tool_input["command"]):
                direct = self._verdict(self._call("Bash", tool_input, _TIER2_OWNER))
                self.assertEqual(self._verdict(self._wrapped("Bash", tool_input, _TIER2_OWNER)), direct)

    def test_a_wrapped_call_is_never_over_denied(self):
        # reads are never restricted (ADR #15), non-file tools pass, and a
        # chat the guard does not govern keeps its allow
        calls = [
            ("TodoRead", {}, self.alpha),
            ("Read", {"file_path": self.LEDGER}, self.alpha),
            ("Read", {"file_path": self.RED}, self.alpha),
            ("Bash", {"command": "git status"}, self.alpha),
            ("Edit", {"file_path": self.LEDGER, "old_string": "a", "new_string": "b"}, self.dispatcher_chat),
            ("Edit", {"file_path": self.LEDGER, "old_string": "a", "new_string": "b"}, _TIER2_OWNER),
        ]
        for tool, tool_input, caller in calls:
            with self.subTest(tool=tool, caller=caller):
                direct = self._verdict(self._call(tool, tool_input, caller))
                self.assertEqual(direct, "allow")
                self.assertEqual(self._verdict(self._wrapped(tool, tool_input, caller)), direct)

    def test_the_wrapper_spellings_and_unknown_shapes_keep_their_semantics(self):
        # the snake_case spelling is the same mechanism, governed by its inner name
        snake = self._call(
            "deferred_tool_call", {"name": "SendToSession", "input": {"sessionId": self.beta}}, self.alpha
        )
        self.assertEqual(self._verdict(snake), "deny")
        self.assertIn("session-tool guard", self._reason(snake))
        # a wrapper without an inner name stays the unknown shape
        self.assertIn(
            "unknown shape",
            self._reason(self._call("DeferredToolCall", {"input": {"sessionId": self.beta}}, self.alpha)),
        )

    def test_a_wrapped_session_tool_call_keeps_the_forge_verdict(self):
        # W8.3: the wrapper is invisible to the mode as well — a wrapped send
        # from a chat whose own store holds a forged dispatcher-identity
        # first packet takes the same verdict as the direct one: under a
        # route installation with no open Assignment, both deny.
        ledger = self.root / ".agents" / "project_knowledge" / "tasks.md"
        ledger.unlink(missing_ok=True)  # the forge path is the task WITHOUT an Assignment
        self._packet("agent-alpha", roster=self.peers, mode="chain")
        tool_input = {"sessionId": self.beta}
        direct = self._verdict(self._call("SendToSession", tool_input, self.alpha))
        wrapped = self._verdict(self._wrapped("SendToSession", tool_input, self.alpha))
        self.assertEqual(direct, "deny")
        self.assertEqual(wrapped, direct)


class TestWaveUTier2GuardWorkflowFamily(_Tier2GuardCase):
    """Wave U (d) (owner word «делаем тоже», 2026-12-27): the Workflow family —
    every PascalCase name containing `Workflow` — joins the session-guard
    vocabulary and is mode-gated RIDE-like: route-deny with the owner-word
    reason, chain-admit without a target check. The D-residuals (SendMessage,
    OffPeak*) stay unclassified — decisions pinned as negative locks."""

    # (a) the enumeration: every name of the family is classified — under a
    # route installation each is denied to a governed role chat (an
    # unclassified name would stay free).
    def test_route_classifies_every_name_of_the_workflow_family(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        for tool in WORKFLOW_FAMILY_NAMES:
            with self.subTest(tool=tool):
                self.assertEqual(self._verdict(self._call(tool, {}, self.alpha)), "deny")

    # (b) the route-deny reason names the family, the mode and the owner word.
    def test_route_denies_the_family_with_the_owner_word_reason(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        for tool in ("CreateWorkflow", "Workflow"):
            with self.subTest(tool=tool):
                reason = self._reason(self._call(tool, {}, self.alpha))
                self.assertIn("Workflow family", reason)
                self.assertIn("route mode", reason)
                self.assertIn("делаем тоже", reason)

    # (c) chain-admission is RIDE-like: no target check — an empty input and
    # a stranger target are both admitted (a TARGET-like tool would fail
    # closed on the empty one).
    def test_chain_admits_the_family_without_a_target_check(self):
        self._repo()  # the chain installation
        for tool in WORKFLOW_FAMILY_NAMES:
            with self.subTest(tool=tool):
                self.assertEqual(self._verdict(self._call(tool, {}, self.alpha)), "allow")
                self.assertEqual(
                    self._verdict(self._call(tool, {"sessionId": _TIER2_OWNER}, self.alpha)), "allow"
                )

    # (d) the guard binds governed role chats only: the dispatcher's own chat
    # and an unrecorded chat keep the family free; the governed chat does not.
    def test_the_dispatcher_and_unrecorded_chats_keep_the_family_free(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        self._packet("agent-alpha", roster=self.peers, mode="route")
        for caller, expected in (
            (self.dispatcher_chat, "allow"),
            (_TIER2_OWNER, "allow"),
            (self.alpha, "deny"),
        ):
            with self.subTest(caller=caller):
                self.assertEqual(
                    self._verdict(self._call("CreateWorkflow", {"script": "x"}, caller)), expected
                )

    # (e) the deferred-wrapper parity: the guard judges a wrapped family call
    # by its inner name, both spellings, exactly like the direct form.
    def test_the_deferred_wrapper_parity_judges_a_family_call_by_its_inner_name(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        wrapped = self._call(
            "DeferredToolCall", {"name": "CreateWorkflow", "input": {"script": "x"}}, self.alpha
        )
        self.assertEqual(self._verdict(wrapped), "deny")
        self.assertIn("Workflow family", self._reason(wrapped))
        snake = self._call("deferred_tool_call", {"name": "AmendWorkflow", "input": {}}, self.alpha)
        self.assertEqual(self._verdict(snake), "deny")
        self._repo()  # the chain installation: the wrapped form rides too
        wrapped_chain = self._call(
            "DeferredToolCall", {"name": "CreateWorkflow", "input": {}}, self.alpha
        )
        self.assertEqual(self._verdict(wrapped_chain), "allow")

    # (f) the D-residuals pinned: SendMessage (agent-id addressing sits
    # outside the chat-peer model by construction) and the OffPeak* family
    # (zero in-repo documentation — classifying a guessed surface = guessing)
    # stay UNCLASSIFIED — free in every mode, the guard's behavior unchanged.
    # The MCP exclusion rides the same lock: a third-party name is no family
    # member however it is spelled.
    def test_send_message_and_offpeak_names_stay_unclassified(self):
        residuals = (
            "SendMessage",
            "OffPeakCreate",
            "OffPeakList",
            "OffPeakStop",
            "mcp__workflows__CreateWorkflow",
        )
        for launch, block in (("route", self.relay.ROUTE), ("chain", self.relay.CHAIN)):
            self._repo(block=block, launch=launch)
            for tool in residuals:
                with self.subTest(launch=launch, tool=tool):
                    self.assertEqual(self._verdict(self._call(tool, {"query": "x"}, self.alpha)), "allow")

    # (g) the Cron precedent untouched: CRON_TOOL_RE's class stays the
    # deny-every-mode class — the new predicate must not move a Cron name
    # into the RIDE-like admission.
    def test_the_cron_precedent_is_untouched(self):
        for launch, block in (("route", self.relay.ROUTE), ("chain", self.relay.CHAIN)):
            self._repo(block=block, launch=launch)
            for tool in ("CronCreate", "CronDelete", "CronList"):
                with self.subTest(launch=launch, tool=tool):
                    self.assertEqual(self._verdict(self._call(tool, {}, self.alpha)), "deny")
                    self.assertIn("in every mode", self._reason(self._call(tool, {}, self.alpha)))

    # The CI windows-3.12 red (run 52110318542), pinned: under a forced
    # non-utf8 host locale (PYTHONIOENCODING cp1252+backslashreplace) the
    # owner word used to arrive on the deny path as \u0434... escapes — and
    # the em dash as a raw cp1252 byte a utf-8 consumer could not even
    # decode. The dispatch.py reconfigure is the producer end of the utf-8
    # contract; this lock is its tested edge: the reason must arrive
    # verbatim, «делаем тоже» and all, whatever the host locale.
    def test_the_owner_word_reason_survives_a_non_utf8_host_locale(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        reason = self._reason(
            self._call("CreateWorkflow", {}, self.alpha),
            env={"PYTHONIOENCODING": "cp1252:backslashreplace"},
        )
        self.assertIn("делаем тоже", reason)


class TestWaveUTier2SessionGuardManifest(unittest.TestCase):
    """The plugin manifest routes the session tools to the dispatcher."""

    # Moved 2026-12-19 with the wiring: the deferred alternatives now cover
    # every case arrangement of both wrapper spellings the guard accepts
    # (SESSION_WRAPPER_NAMES in hooks/dispatch.py), not the bare literal —
    # locked spelling-by-spelling in tests/test_hook_matchers.py.
    MATCHER = ".*Session.*|.*Cron.*|.*Workflow.*|[Dd]eferred[Tt]ool[Cc]all|[Dd]eferred_[Tt]ool_[Cc]all"

    def test_the_plugin_manifest_routes_session_tools_to_the_guard(self):
        data = json.loads((REPO_ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        entries = [entry for entry in data["hooks"]["PreToolUse"] if isinstance(entry, dict)]
        guards = [entry for entry in entries if entry.get("matcher") == self.MATCHER]
        self.assertEqual(len(guards), 1)
        self.assertEqual(guards[0]["hooks"][0]["type"], "command")
        command = guards[0]["hooks"][0]["command"]
        self.assertIn("hooks/dispatch.py", command)
        self.assertIn("--event pre-tool-use", command)

    def test_the_matcher_covers_the_session_tools_and_no_other_tool(self):
        pattern = re.compile(self.MATCHER)
        for name in (
            "SendToSession",
            "OpenSession",
            "WaitSessions",
            "ReadSession",
            "ListSessions",
            "CreateSession",
            "ForkSession",
            "InterruptSession",
            "RenameSession",
            "SetSessionArchived",
            "SetSessionPinned",
            "CronCreate",
            "CronDelete",
            # Wave U (d): the Workflow family joins the guard vocabulary
            # (mode-gated: route-deny, chain-admit without a target check).
            *WORKFLOW_FAMILY_NAMES,
            "DeferredToolCall",
            # The guard governs the deferred wrapper by its lowercased name
            # (SESSION_WRAPPER_NAMES); the wiring must route every spelling
            # a harness may deliver, not the bare PascalCase literal alone.
            "deferredtoolcall",
            "Deferredtoolcall",
            "deferred_tool_call",
            "Deferred_tool_call",
        ):
            with self.subTest(name=name):
                # The host (ZCode) tests the matcher anchored: fullmatch, not
                # search. The old substring lock passed under search while the
                # guard stayed unreachable in production (2026-12-18 evidence:
                # four days of zcode logs, zero Session-matcher records).
                self.assertTrue(pattern.fullmatch(name))
        for name in ("Read", "Edit", "Write", "MultiEdit", "Bash", "ListModels", "ToolSearch", "ListProjects", "TaskStop", "TodoRead"):
            with self.subTest(name=name):
                self.assertFalse(pattern.fullmatch(name))


class TestAntigravitySessionStartIdentity(HooksTestBase):
    """Lane N3 item 1b: SessionStart injects the identity block of the recorded
    role for an Antigravity conversation, or an explicit unresolved-identity
    block. Only the conversation id is read; the CSRF token is never read."""

    CONV_ID = "891c42af-9268-4ddd-a8ad-0d37c6dcb8d8"
    AG_ACTOR = "test-project::antigravity::ag-main::agent-dev-lead"

    def _repo_with_report(self, conv_id, *, orchestration: dict | None = None):
        (self.root / "AGENTS.md").write_text(
            "# Project Passport: Test\n## 1. Concept\nNorth Stars\n", encoding="utf-8"
        )
        ag_inst = {"harness_id": "antigravity", "status": "active"}
        if orchestration is None:
            ag_inst["orchestration"] = {
                "native_orchestrator": True,
                "dispatcher_binding": "orchestrator-hosted",
            }
        elif orchestration:
            ag_inst["orchestration"] = orchestration
        meta_json = {
            "schema_version": "1.1.0",
            "project_id": "test-project",
            "installations": {
                "ag-main": ag_inst
            },
            "roles": {
                "agent-dev-lead": {
                    "bindings": {
                        "ag-main": {
                            "actor_id": self.AG_ACTOR,
                            "status": "active",
                            "profile_path": ".agents/team/agent-dev-lead/profile.md",
                        }
                    }
                }
            },
        }
        (self.agents_dir / "meta-project.json").write_text(
            json.dumps(meta_json), encoding="utf-8"
        )
        report_dir = self.agents_dir / "reports" / "ag-main" / "manage"
        report_dir.mkdir(parents=True, exist_ok=True)
        report = {
            "schema_version": "1.1.0",
            "report_type": "manage",
            "project_id": "test-project",
            "installation_id": "ag-main",
            "harness_id": "antigravity",
            "actor_id": self.AG_ACTOR,
            "run_id": "manage-n3-1",
            "init_run_id": "init-n3-1",
            "status": "completed",
            "git_state": {"is_clean": True, "commit_sha": "unknown", "branch": "dev"},
            "scenario": {"profile": "active_development"},
            "roles": {
                "preserved": [],
                "created": ["agent-dev-lead"],
                "adapted": [],
                "archived": [],
            },
            "bindings": {
                "agent-dev-lead": {
                    "ag-main": {
                        "actor_id": self.AG_ACTOR,
                        "status": "active",
                        "profile_path": ".agents/team/agent-dev-lead/profile.md",
                    }
                }
            },
            "launch": {
                "binding": "orchestrator-hosted",
                "models": {"agent-dev-lead": "m"},
                "roles": {
                    "agent-dev-lead": {
                        "session_id": conv_id,
                        "model": "m",
                        "activation": "verified",
                        "attempts": 1,
                        "detail": f"ACTIVATED | {self.AG_ACTOR}",
                    }
                },
            },
        }
        (report_dir / "manage-n3-1.json").write_text(
            json.dumps(report, ensure_ascii=False), encoding="utf-8"
        )

    def test_recorded_conversation_injects_the_identity_block(self):
        self._repo_with_report(self.CONV_ID)
        env = {"ANTIGRAVITY_CONVERSATION_ID": self.CONV_ID}
        rc, out, err = self._run_dispatch(
            ["--harness", "antigravity", "--event", "session-start"], {}, env=env
        )
        self.assertEqual(rc, 0, f"SessionStart failed: {err}")
        self.assertIn("Meta-Project Identity:", out)
        self.assertIn(self.AG_ACTOR, out)
        self.assertNotIn("UNRESOLVED", out)

    def test_unrecorded_conversation_injects_the_unresolved_block(self):
        self._repo_with_report(self.CONV_ID)
        env = {"ANTIGRAVITY_CONVERSATION_ID": "00000000-0000-0000-0000-000000000000"}
        rc, out, err = self._run_dispatch(
            ["--harness", "antigravity", "--event", "session-start"], {}, env=env
        )
        self.assertEqual(rc, 0, f"SessionStart failed: {err}")
        self.assertIn("Meta-Project Identity: UNRESOLVED", out)

    def test_standalone_antigravity_skips_unresolved_identity_banner(self):
        self._repo_with_report(
            self.CONV_ID,
            orchestration={"native_orchestrator": False, "dispatcher_binding": "standalone"},
        )
        env = {"ANTIGRAVITY_CONVERSATION_ID": "00000000-0000-0000-0000-000000000000"}
        rc, out, err = self._run_dispatch(
            ["--harness", "antigravity", "--event", "session-start"], {}, env=env
        )
        self.assertEqual(rc, 0, f"SessionStart failed: {err}")
        self.assertNotIn("Meta-Project Identity: UNRESOLVED", out)

    def test_absent_orchestration_antigravity_skips_unresolved_identity_banner(self):
        self._repo_with_report(self.CONV_ID, orchestration={})
        env = {"ANTIGRAVITY_CONVERSATION_ID": "00000000-0000-0000-0000-000000000000"}
        rc, out, err = self._run_dispatch(
            ["--harness", "antigravity", "--event", "session-start"], {}, env=env
        )
        self.assertEqual(rc, 0, f"SessionStart failed: {err}")
        self.assertNotIn("Meta-Project Identity: UNRESOLVED", out)


class TestAntigravityCarrierGuards(HooksTestBase):
    """Lane N3 item 3 (D5, G3): the PreToolUse guards of the Antigravity
    carrier. The agentapi monopoly (new-conversation, send-message start and
    address conversations) binds every conversation that is not the recorded
    intake dispatcher in route mode; a conversation that does not resolve at
    all gets the role treatment, never the dispatcher's. A command that would
    print the value of ANTIGRAVITY_CSRF_TOKEN is denied in every conversation,
    the dispatcher included; a presence test stays allowed. The guards read
    only, and neither ever reads the token value."""

    ROLE_CONV = "891c42af-9268-4ddd-a8ad-0d37c6dcb8d8"
    DISPATCHER_CONV = "11111111-2222-3333-4444-555555555555"
    UNKNOWN_CONV = "00000000-0000-0000-0000-000000000001"
    AG_ACTOR = "test-project::antigravity::ag-main::agent-dev-lead"
    DISPATCHER_ACTOR = "test-project::antigravity::ag-main::agent-intake-dispatcher"

    def _repo_with_chats(self, chain: bool = False):
        """A registry and a manage report recording two conversations: the
        role and the dispatcher (the field session_id carries the
        conversation id on an antigravity installation). ``chain`` declares a
        chain the installation can run: a hosted binding, the chain mode and
        the relay scenario (R7's admitting fixture)."""
        installation = {"harness_id": "antigravity", "status": "active"}
        if chain:
            installation["orchestration"] = {
                "dispatcher_binding": "orchestrator-hosted",
                "interaction_mode": "chain",
            }
        meta_json = {
            "schema_version": "1.1.0",
            "project_id": "test-project",
            "installations": {"ag-main": installation},
            "roles": {
                "agent-dev-lead": {
                    "bindings": {
                        "ag-main": {
                            "actor_id": self.AG_ACTOR,
                            "status": "active",
                            "profile_path": ".agents/team/agent-dev-lead/profile.md",
                        }
                    }
                },
                "agent-intake-dispatcher": {
                    "bindings": {
                        "ag-main": {
                            "actor_id": self.DISPATCHER_ACTOR,
                            "status": "active",
                            "profile_path": ".agents/team/agent-intake-dispatcher/profile.md",
                        }
                    }
                },
            },
        }
        if chain:
            meta_json["scenario"] = {"handoff_relay": "enabled"}
        (self.agents_dir / "meta-project.json").write_text(
            json.dumps(meta_json), encoding="utf-8"
        )
        report_dir = self.agents_dir / "reports" / "ag-main" / "manage"
        report_dir.mkdir(parents=True, exist_ok=True)
        report = {
            "schema_version": "1.1.0",
            "report_type": "manage",
            "project_id": "test-project",
            "installation_id": "ag-main",
            "harness_id": "antigravity",
            "actor_id": self.AG_ACTOR,
            "run_id": "manage-n3-3",
            "init_run_id": "init-n3-3",
            "status": "completed",
            "git_state": {"is_clean": True, "commit_sha": "unknown", "branch": "dev"},
            "scenario": {"profile": "active_development"},
            "roles": {
                "preserved": [],
                "created": ["agent-dev-lead", "agent-intake-dispatcher"],
                "adapted": [],
                "archived": [],
            },
            "bindings": {
                "agent-dev-lead": {
                    "ag-main": {
                        "actor_id": self.AG_ACTOR,
                        "status": "active",
                        "profile_path": ".agents/team/agent-dev-lead/profile.md",
                    }
                },
                "agent-intake-dispatcher": {
                    "ag-main": {
                        "actor_id": self.DISPATCHER_ACTOR,
                        "status": "active",
                        "profile_path": ".agents/team/agent-intake-dispatcher/profile.md",
                    }
                },
            },
            "launch": {
                "binding": "orchestrator-hosted",
                "models": {"agent-dev-lead": "m", "agent-intake-dispatcher": "m"},
                "roles": {
                    "agent-dev-lead": {
                        "session_id": self.ROLE_CONV,
                        "model": "m",
                        "activation": "verified",
                        "attempts": 1,
                        "detail": f"ACTIVATED | {self.AG_ACTOR}",
                    },
                    "agent-intake-dispatcher": {
                        "session_id": self.DISPATCHER_CONV,
                        "model": "m",
                        "activation": "verified",
                        "attempts": 1,
                        "detail": f"ACTIVATED | {self.DISPATCHER_ACTOR}",
                    },
                },
            },
        }
        (report_dir / "manage-n3-3.json").write_text(
            json.dumps(report, ensure_ascii=False), encoding="utf-8"
        )

    def _pre(self, cmd, conv_id, env=None):
        payload = {
            "toolCall": {"id": "tc-g", "name": "run_command", "args": {"CommandLine": cmd}}
        }
        if conv_id is not None:
            payload["conversationId"] = conv_id
        return self._run_dispatch(
            ["--harness", "antigravity", "--event", "pre-tool-use"], payload, env=env
        )

    def _deny(self, cmd, conv_id, env=None):
        rc, out, err = self._pre(cmd, conv_id, env=env)
        self.assertEqual(
            rc, 0, f"run_command deny must exit 0 on antigravity ({cmd}): {err}"
        )
        data = json.loads(out)
        self.assertEqual(data["decision"], "deny", f"expected deny for {cmd}")
        self.assertTrue(data.get("reason"))
        return data

    def _allow(self, cmd, conv_id, env=None):
        rc, out, err = self._pre(cmd, conv_id, env=env)
        self.assertEqual(rc, 0, f"run_command allow failed ({cmd}): {err}")
        data = json.loads(out)
        self.assertEqual(data["decision"], "allow", f"expected allow for {cmd}: {out}")
        return data

    def test_role_conversation_is_denied_the_monopoly_commands(self):
        self._repo_with_chats()
        for cmd in (
            "agentapi new-conversation start the work",
            f"agentapi send-message {self.DISPATCHER_CONV} the report",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.ROLE_CONV)
                self.assertIn("agentapi guard", data["reason"])

    def test_dispatcher_conversation_is_admitted_the_monopoly_commands(self):
        self._repo_with_chats()
        for cmd in (
            "agentapi new-conversation start the work",
            f"agentapi send-message {self.ROLE_CONV} the report",
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.DISPATCHER_CONV)

    def test_an_unrecorded_conversation_gets_the_role_treatment(self):
        self._repo_with_chats()
        data = self._deny("agentapi new-conversation x", self.UNKNOWN_CONV)
        self.assertIn("agentapi guard", data["reason"])

    def test_a_call_with_no_conversation_id_is_denied(self):
        self._repo_with_chats()
        env = {
            "ZCODE_SESSION_ID": "",
            "CLAUDE_SESSION_ID": "",
            "CLAUDE_CODE_SESSION_ID": "",
            "ANTIGRAVITY_CONVERSATION_ID": "",
        }
        data = self._deny("agentapi send-message x y", None, env=env)
        self.assertIn("agentapi guard", data["reason"])

    def test_monopoly_detection_survives_the_wrapper_forms(self):
        self._repo_with_chats()
        for cmd in (
            r"C:\Users\ag\.gemini\antigravity\bin\agentapi.bat new-conversation p",  # PRIVACY-WAIVE: LOCAL_USER_PATH
            # the language_server.exe argument-position line: round 3 named it
            # in the residual, round 4 (R16) closed it — see the two-word test
            '"agentapi" new-conversation p',
            "'agentapi' send-message p",
            "AGENTAPI New-Conversation p",
            "cd docs && agentapi send-message x y",
            "cmd /c agentapi new-conversation p",
            # the quoted wrapper class: the call hides inside a shell -c string
            'bash -c "agentapi new-conversation p"',
            'cmd /c "agentapi send-message x y"',
            'powershell -Command "agentapi new-conversation p"',
        ):
            with self.subTest(cmd=cmd):
                self._deny(cmd, self.ROLE_CONV)

    def test_non_monopoly_agentapi_calls_stay_allowed(self):
        self._repo_with_chats()
        for cmd in (
            f"agentapi get-conversation-metadata {self.ROLE_CONV}",
            "agentapi --help",
            "type agentapi",
            "grep -rn agentapi hooks/",
            'bash -c "grep agentapi file"',
            # the R9 controls that must stay on the right side of the line
            "echo agentapi",
            "agentapi list-conversations",
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)

    def test_a_token_print_is_denied_in_every_conversation(self):
        self._repo_with_chats()
        env = {
            "ZCODE_SESSION_ID": "",
            "CLAUDE_SESSION_ID": "",
            "CLAUDE_CODE_SESSION_ID": "",
            "ANTIGRAVITY_CONVERSATION_ID": "",
        }
        for cmd, conv in (
            ("echo %ANTIGRAVITY_CSRF_TOKEN%", self.DISPATCHER_CONV),
            ("printenv ANTIGRAVITY_CSRF_TOKEN", self.ROLE_CONV),
            ("env", self.ROLE_CONV),
            ("echo $ANTIGRAVITY_CSRF_TOKEN", self.DISPATCHER_CONV),
            (
                "python -c \"import os; print(os.environ['ANTIGRAVITY_CSRF_TOKEN'])\"",
                self.ROLE_CONV,
            ),
            ("$env:ANTIGRAVITY_CSRF_TOKEN", self.ROLE_CONV),
            ("echo %ANTIGRAVITY_CSRF_TOKEN%", None),
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, conv, env=env)
                self.assertIn("token guard", data["reason"])

    def test_a_token_presence_test_stays_allowed(self):
        self._repo_with_chats()
        for cmd in (
            '[ -n "$ANTIGRAVITY_CSRF_TOKEN" ] && echo set',
            "if defined ANTIGRAVITY_CSRF_TOKEN (echo set)",
            "Test-Path env:ANTIGRAVITY_CSRF_TOKEN",
            "set -e",
            "grep -rn ANTIGRAVITY_CSRF_TOKEN tests/",
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)

    def test_unrelated_shell_commands_are_unaffected(self):
        self._repo_with_chats()
        for cmd in (
            "git status",
            "python -m unittest tests.test_hooks",
            "python scripts/handoff_channel.py doctor --from-actor x",
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)

    # --- Rework round 1 (R1-R7 of verification.md): the Guardian's failing
    # lines ARE the tests. Every line below was observed `allow` through the
    # hook; every one must deny after the fix, and every control must stay
    # on its side of the line.

    def _write_anchor_packet(self, mode: str):
        """A dispatcher first packet in the role's inbox — the mode source
        the session guard reads between the Assignment line and the
        resolver (rule T2)."""
        inbox = self.agents_dir / "handoffs" / "agent-dev-lead" / "inbox"
        inbox.mkdir(parents=True, exist_ok=True)
        packet = {
            "schema_version": "1.0.0",
            "kind": "handoff",
            "packet_id": "h-anchor00000001",
            "from": {
                "role": "agent-intake-dispatcher",
                "actor_id": self.DISPATCHER_ACTOR,
                "installation": "ag-main",
            },
            "to": {"role": "agent-dev-lead"},
            "subject": "anchor",
            "body": "anchor",
            "mode": mode,
            "authority": "approved_plan",
            "created_at": "2026-12-15T00:00:00Z",
        }
        (inbox / "20261215T000000Z-h-anchor00000001.json").write_text(
            json.dumps(packet), encoding="utf-8"
        )

    def test_r1_the_powershell_value_cmdlets_are_denied(self):
        self._repo_with_chats()
        for cmd in (
            "(Get-Item env:ANTIGRAVITY_CSRF_TOKEN).Value",
            "(gi env:ANTIGRAVITY_CSRF_TOKEN).Value",
            'powershell -Command "(Get-Item env:ANTIGRAVITY_CSRF_TOKEN).Value"',
            "cat env:ANTIGRAVITY_CSRF_TOKEN",
            "type env:ANTIGRAVITY_CSRF_TOKEN",
            "Get-ItemProperty env:ANTIGRAVITY_CSRF_TOKEN",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.ROLE_CONV)
                self.assertIn("token guard", data["reason"])

    def test_r2_the_singular_net_lookup_is_denied(self):
        self._repo_with_chats()
        for cmd in (
            "[Environment]::GetEnvironmentVariable('ANTIGRAVITY_CSRF_TOKEN')",
            "[System.Environment]::GetEnvironmentVariable('ANTIGRAVITY_CSRF_TOKEN')",
            'powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable(\'ANTIGRAVITY_CSRF_TOKEN\')"',
        ):
            with self.subTest(cmd=cmd):
                self._deny(cmd, self.ROLE_CONV)

    def test_r3_the_cmd_delayed_expansion_is_denied(self):
        self._repo_with_chats()
        for cmd in (
            'cmd /v:on /c "echo !ANTIGRAVITY_CSRF_TOKEN!"',
            'cmd /s /c /v:on "echo !ANTIGRAVITY_CSRF_TOKEN!"',
            "echo !ANTIGRAVITY_CSRF_TOKEN!",
        ):
            with self.subTest(cmd=cmd):
                self._deny(cmd, self.ROLE_CONV)

    def test_r4_the_three_cmd_set_and_expansion_forms_are_denied(self):
        self._repo_with_chats()
        for cmd in (
            "cmd /c set ANTIGRAVITY_CSRF_TOKEN",
            "set ANTIGRAVITY_CSRF*",
            "echo %ANTIGRAVITY_CSRF_TOKEN:~0,4%",
            # the class-char form stays denied (R4's control)
            "echo x & set ANTIGRAVITY_CSRF_TOKEN",
        ):
            with self.subTest(cmd=cmd):
                self._deny(cmd, self.ROLE_CONV)

    def test_r5_the_stdout_write_and_the_node_env_dump_are_denied(self):
        self._repo_with_chats()
        for cmd in (
            'python -c "import os,sys; sys.stdout.write(os.environ.get(\'ANTIGRAVITY_CSRF_TOKEN\'))"',
            "node -pe process.env",
        ):
            with self.subTest(cmd=cmd):
                self._deny(cmd, self.ROLE_CONV)

    def test_the_whole_environment_dump_forms_stay_denied(self):
        # C3, C4, C7, C8, C10 and the two already-correct bypass lines N12,
        # N13: the inversion must not loosen anything that held.
        self._repo_with_chats()
        for cmd in (
            "[Environment]::GetEnvironmentVariables()",
            "set",
            "export -p",
            "Get-Content env:ANTIGRAVITY_CSRF_TOKEN",
            "dir env:ANTIGRAVITY_CSRF_TOKEN",
            'for /f "tokens=*" %i in (\'set ANTIGRAVITY_CSRF_TOKEN\') do @echo %i',
            'python -c "import os; open(\'envdump.txt\',\'w\').write(os.environ[\'ANTIGRAVITY_CSRF_TOKEN\'])"',
        ):
            with self.subTest(cmd=cmd):
                self._deny(cmd, self.ROLE_CONV)

    def test_the_presence_forms_stay_allowed_after_the_inversion(self):
        # P1-P4 and the option-flag forms of R4's control: the small allowlist
        # of pure presence forms survives the inversion.
        self._repo_with_chats()
        for cmd in (
            '[ -n "$ANTIGRAVITY_CSRF_TOKEN" ] && echo set',
            "[ -z \"$ANTIGRAVITY_CSRF_TOKEN\" ] && echo empty",
            "echo x && [ -n \"$ANTIGRAVITY_CSRF_TOKEN\" ] && echo present",
            "if defined ANTIGRAVITY_CSRF_TOKEN (echo set)",
            "Test-Path env:ANTIGRAVITY_CSRF_TOKEN",
            'python -c "... \'ANTIGRAVITY_CSRF_TOKEN\' in os.environ ..."',
            "set -e",
            "set -x",
            "grep -rn ANTIGRAVITY_CSRF_TOKEN tests/",
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)

    def test_r6_the_monopoly_wrapper_scan_is_structural(self):
        self._repo_with_chats()
        for cmd in (
            # X1-X9: option flags, compound flags, Start-Process
            'bash -lc "agentapi new-conversation x"',
            'sh -lc "agentapi new-conversation x"',
            'powershell -NoProfile -Command "agentapi new-conversation x"',
            'pwsh -NoProfile -c "agentapi send-message 123 hi"',
            'cmd /q /c "agentapi new-conversation x"',
            'cmd /s /c "agentapi new-conversation x"',
            'cmd /e:on /v:on /c "agentapi new-conversation x"',
            "Start-Process cmd -ArgumentList '/c','agentapi new-conversation x'",
            # B4a, B4b, B5 and M10: the dispatcher's reproductions
            'cmd /v:on /c "agentapi send-message 123 hi"',
            'cmd /d /c "agentapi new-conversation x"',
            'cmd /r "agentapi new-conversation x"',
            'powershell -c "agentapi send-message 123 hi"',
            # the unquoted forms need no scan gymnastics
            "cmd /v:on /c agentapi send-message 123 hi",
        ):
            with self.subTest(cmd=cmd):
                self._deny(cmd, self.UNKNOWN_CONV)

    def test_r7_a_chain_mode_installation_keeps_agentapi_monopoly_denied(self):
        # Antigravity chain runs over built-in send_message (guarded per
        # Recipient), never agentapi CLI — new-conversation and send-message
        # stay the dispatcher's monopoly in BOTH route and chain.
        self._repo_with_chats(chain=True)
        self._deny("agentapi new-conversation x", self.ROLE_CONV)
        self._deny("agentapi send-message 123 hi", self.ROLE_CONV)

    def test_r7_a_declared_chain_the_installation_cannot_run_falls_back_to_deny(self):
        # The mode line says chain, but the installation cannot run it (no
        # hosted binding): _chain_can_run falls the mode back to route and
        # the monopoly binds again.
        self._repo_with_chats()
        self._write_anchor_packet("chain")
        self._deny("agentapi new-conversation x", self.ROLE_CONV)

    def test_the_guards_reach_every_harness(self):
        # D5, D6, D7: the guards are harness-independent — the zcode Bash
        # tool and the claude-code Bash tool meet the same denials.
        for harness, cmd in (
            ("zcode", "echo %ANTIGRAVITY_CSRF_TOKEN%"),
            ("zcode", "agentapi new-conversation x"),
            ("claude-code", "echo !ANTIGRAVITY_CSRF_TOKEN!"),
        ):
            payload = {
                "tool_name": "Bash",
                "tool_input": {"command": cmd},
                "session_id": "sess_unrecorded_n5probe",
            }
            with self.subTest(harness=harness, cmd=cmd):
                rc, out, err = self._run_dispatch(
                    ["--harness", harness, "--event", "pre-tool-use"], payload
                )
                self.assertEqual(rc, 2, f"deny must exit 2 on {harness} ({cmd}): {err}")
                data = json.loads(out)
                self.assertEqual(
                    data["hookSpecificOutput"]["permissionDecision"], "deny", f"{cmd}"
                )

    # --- Rework round 2 (R8-R11 of the dispatcher's fresh adversarial pass):
    # the 21 lines below were observed `allow` through the reworked hook; each
    # is its own subTest, RED first. Classes A and B are the token guard's;
    # class C is the monopoly guard's.

    def test_r8_class_a_the_prefix_listings_deny(self):
        # cmd lists by ANY prefix: the set-NAME rule needs the exact name or
        # the stem plus a wildcard, so truncated prefixes leak.
        self._repo_with_chats()
        for cmd in (
            'cmd /c "set ANTIGRAVITY_CSRF_TOKE"',
            "set ANTIGRAVITY_CSRF_",
            "cmd /c set A",
            "cmd /c set ANTI",
            'cmd /c "set ANTI"',
            'for /f "delims==" %a in (\'set ANTIGRAVITY_CSRF_TOKE\') do @echo %a',
            'for /f "delims==" %a in ("set ANTIGRAVITY_CSRF_TOKE") do @echo %a',
            'cmd /c "for /f "delims==" %a in (\'set ANTIGRAVITY_CSRF_TOKE\') do @echo %a"',
        ):
            with self.subTest(cmd=cmd):
                self._deny(cmd, self.ROLE_CONV)

    def test_r8_class_b_the_dump_names_by_basename_deny(self):
        # The dump names match as bare words with a class-char precondition;
        # a path prefix or another position hides them.
        self._repo_with_chats()
        for cmd in (
            "cmd /c set",
            "/usr/bin/env",
            "./env",
            "/usr/bin/printenv",
        ):
            with self.subTest(cmd=cmd):
                self._deny(cmd, self.ROLE_CONV)

    def test_r8_the_assignments_and_option_forms_stay_allowed(self):
        self._repo_with_chats()
        for cmd in (
            "set X=1",
            'cmd /c "set X=1"',
            "set -e",
            "set -x",
            "set -o pipefail",
            "set /a Y=1+1",
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)

    def test_r9_class_c_the_carrier_calls_deny(self):
        # The quoted-segment scan waits for a gated interpreter, is not
        # recursive, and edge-punctuated tokens are not the CLI name.
        self._repo_with_chats()
        for cmd in (
            '%ComSpec% /c "agentapi new-conversation x"',
            'Invoke-Expression "agentapi new-conversation x"',
            "iex 'agentapi new-conversation x'",
            'eval "agentapi new-conversation x"',
            "eval `agentapi new-conversation x`",
            "`agentapi new-conversation x`",
            "(agentapi new-conversation x)",
            "$(agentapi new-conversation x)",
            "pwsh -c \"iex 'agentapi new-conversation x'\"",
            "cmd /c \"iex 'agentapi new-conversation x'\"",
            'wmic process call create "agentapi new-conversation x"',
        ):
            with self.subTest(cmd=cmd):
                self._deny(cmd, self.UNKNOWN_CONV)

    # --- Rework round 3 (R12-R15 of the dispatcher's precision pass): the
    # round-2 contract over-denied — "wherever they sit" and "every quoted
    # segment" made a role unable to run `cd env`, `ls env`, `cat set` or
    # grep the phrase as data. One principle governs both guards now:
    # command position. Every MUST line below is a subTest in both
    # directions; the allow-lines are RED under the round-2 guard.

    def test_r12_the_dump_family_binds_the_antigravity_harness_only(self):
        # R12: the nameless dump family — bare set, env, printenv, export -p,
        # the whole-environment cmdlets, /proc/<pid>/environ, the python and
        # node whole-dump forms — applies on the antigravity harness only: it
        # is the only environment that carries the token. On zcode and
        # claude-code `cd env` and `env | grep X` are no denials; the name
        # rules keep binding every harness (test_the_guards_reach_every_harness
        # keeps proving it). On antigravity the two lines follow R13.
        for harness in ("zcode", "claude-code"):
            for cmd in ("cd env", "env | grep X"):
                payload = {
                    "tool_name": "Bash",
                    "tool_input": {"command": cmd},
                    "session_id": "sess_unrecorded_n5probe",
                }
                with self.subTest(harness=harness, cmd=cmd):
                    rc, out, err = self._run_dispatch(
                        ["--harness", harness, "--event", "pre-tool-use"], payload
                    )
                    self.assertEqual(
                        rc, 0, f"allow must exit 0 on {harness} ({cmd}): {err}"
                    )
                    data = json.loads(out)
                    self.assertEqual(
                        data["hookSpecificOutput"]["permissionDecision"],
                        "allow",
                        f"{cmd} on {harness}",
                    )
        self._repo_with_chats()
        self._allow("cd env", self.ROLE_CONV)
        data = self._deny("env | grep X", self.ROLE_CONV)
        self.assertIn("token guard", data["reason"])

    def test_r13_the_benign_argument_positions_stay_allowed(self):
        # R13 MUST ALLOW: a dump name as the argument of another command is no
        # dump — 14 of the 15 benign lines the dispatcher probed denied under
        # the round-2 any-position rule.
        self._repo_with_chats()
        for cmd in (
            "cd env",
            "ls env",
            "mkdir env",
            "touch env",
            "python -m venv env",
            "conda env list",
            "npm run env",
            "make env",
            "where.exe printenv",
            "git add env",
            "Test-Path env",
            "echo env",
            "cat set",
            "cd env; ls",
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)

    def test_r13_the_command_position_dump_lines_still_deny(self):
        # R13 MUST STAY DENY: the dump in a command position — the line start,
        # after a separator (; | & && ||), after a launcher prefix (xargs,
        # cmd /c and the like) — and anywhere on the line when a shell-like
        # executor token (sh, bash, iex, ...) is on it.
        self._repo_with_chats()
        for cmd in (
            "env",
            "env | grep X",
            "/usr/bin/env",
            "./env",
            "/usr/bin/printenv",
            "cmd /c set",
            "cmd /c set ANTI",
            "bash -c env",
            "echo env | sh",
            "echo env | bash",
            "iex 'env'",
            "echo hi; env",
            "cd x && env",
            "xargs env",
            "set",
            "export -p",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.ROLE_CONV)
                self.assertIn("token guard", data["reason"])

    def test_r14_the_data_quotes_stay_allowed(self):
        # R14 MUST ALLOW: the phrase as data — a grep pattern, a commit
        # message. Q1 flips back to allow: the round-2 accepted cost retires
        # with the command-position principle.
        self._repo_with_chats()
        for cmd in (
            'grep "agentapi new-conversation" file.txt',
            'grep "agentapi new-conversation" tests/test_hooks.py',
            'git commit -m "docs: the agentapi send-message flow"',
            'grep -rn "agentapi send-message" hooks',
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)

    def test_r14_the_new_wrapper_lines_deny(self):
        # R14 MUST STAY DENY: the three wrapper forms the round-2 class did
        # not carry — the launcher inside the segment, the flag between the
        # CLI and the subcommand, and the executor after the data-looking
        # segment.
        self._repo_with_chats()
        for cmd in (
            'cmd /c "call agentapi new-conversation x"',
            'cmd /c "agentapi  --title=x new-conversation y"',
            'echo "agentapi new-conversation x" | sh',
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.UNKNOWN_CONV)
                self.assertIn("agentapi guard", data["reason"])

    # --- Rework round 4 (R16-R19 of the dispatcher's audit, Step 310): the
    # three leak lines of the audit. The round-3 principle, the scope and the
    # tests stay as they are; the round-3 residual line (the carrier call in
    # the argument position of an unknown program) is closed by R16's
    # two-word carrier name. Every MUST line is a subTest in both directions,
    # RED first.

    def test_r16_the_two_word_carrier_name_denies(self):
        # R16: `language_server.exe agentapi` followed by a subcommand IS the
        # carrier call — it is how agentapi.bat reaches the backend. A token
        # that basenames to language_server (with or without .exe) in a
        # command position, followed by the agentapi token, is the CLI name.
        self._repo_with_chats()
        for cmd in (
            "language_server.exe agentapi send-message 123 hi",
            "language_server agentapi new-conversation p",
            r'"C:\Program Files\Antigravity\bin\language_server.exe" agentapi send-message 123 hi',
            'cmd /c "language_server.exe agentapi send-message 123 hi"',
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.ROLE_CONV)
                self.assertIn("agentapi guard", data["reason"])

    def test_r16_the_two_word_name_controls_stay_allowed(self):
        # R16 MUST ALLOW: the binary's own version flag, the name without a
        # subcommand after it, and the name as echo's argument.
        self._repo_with_chats()
        for cmd in (
            "language_server.exe --version",
            "language_server.exe agentapi",
            "echo language_server.exe agentapi",
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)

    def test_r17_the_block_openers_count_as_command_positions(self):
        # R17: in PowerShell a script block { ... } and the call operator
        # & { ... } run the first word inside as a command — { counts like
        # (, $( and @, in the flat scan and inside quoted segments.
        self._repo_with_chats()
        for cmd in (
            "Invoke-Command { agentapi new-conversation x }",
            "& { agentapi new-conversation x }",
            "Start-Job { agentapi new-conversation x }",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.UNKNOWN_CONV)
                self.assertIn("agentapi guard", data["reason"])
        data = self._deny("{ env }", self.ROLE_CONV)
        self.assertIn("token guard", data["reason"])

    def test_r17_the_data_braces_stay_allowed(self):
        # R17 MUST ALLOW: a hashtable literal and a control-flow block with
        # no dump name and no carrier call inside.
        self._repo_with_chats()
        for cmd in (
            "$h = @{a=1}",
            "if ($x) { Write-Host ok }",
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)

    def test_r18_a_launcher_triggers_the_dump_names_after_it(self):
        # R18: when a launcher token of the principle is on the line (xargs,
        # nohup, time, sudo, exec, command, timeout, watch, parallel, call,
        # start, the -exec and -ok of find), a bare dump name anywhere after
        # it denies — exactly as with the executor trigger: a launcher's own
        # flags and arguments cannot be enumerated. The accepted cost, stated
        # in the texts: `timeout 30 ls env` denies too.
        self._repo_with_chats()
        for cmd in (
            "timeout 30 env",
            "sudo -u nobody env",
            "xargs -0 env",
            "nohup env",
            "find . -exec env",
            "env FOO=bar cmd",
            "timeout 30 ls env",  # the accepted cost
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.ROLE_CONV)
                self.assertIn("token guard", data["reason"])

    def test_r18_the_launcher_controls_stay_allowed(self):
        # R18 MUST ALLOW: no bare dump name after the launcher.
        self._repo_with_chats()
        for cmd in (
            "timeout 30 python x.py",
            "xargs -0 echo hi",
            "sudo -u nobody python x.py",
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)

    # --- Rework round 5 (R20, the tokenizer at the root — the owner-authorized
    # round beyond the budget): _split_cmd_tokens cut on whitespace only, so a
    # separator glued to a word kept the name inside a longer word (x|env,
    # hi;env, status&&env) and a line break was an ordinary space — the 24
    # lines below allow today through both guards. The lexer becomes
    # quote-aware at the separator characters (; | & — and && || —) and at the
    # line breaks (LF, CRLF), outside quotes; the dump family tokenizes the
    # raw line, the name-access regexes keep the stripped text. Every MUST
    # line is a subTest in both directions, RED first.

    def test_r20_the_glued_separators_and_line_breaks_deny(self):
        # The 24 leak lines of the dispatcher's drivers 6 and 7: glued
        # separators (S1-S7, the carrier forms S8-S10), the line break (S11)
        # and the everyday pipeline forms (N1-N13).
        self._repo_with_chats()
        for cmd in (
            "cd x|env",
            "echo hi;env",
            "true&&env",
            ":||env",
            "echo hi&env",
            "cd x|/usr/bin/env",
            "echo hi;set",
            "echo hi\nenv",
            "env|grep X",
            "env|grep -i csrf",
            "env|sort",
            "set|findstr X",
            "git status;set",
            "git status&&env",
            "python x.py;env",
            "python x.py\nenv",
            "git status\nset",
            "git status\r\nenv",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.ROLE_CONV)
                self.assertIn("token guard", data["reason"])
        for cmd in (
            "echo x|agentapi new-conversation y",
            "echo hi;agentapi new-conversation y",
            "true&&agentapi send-message 123 hi",
            "cd ..\nagentapi new-conversation x",
            "cd ..&&agentapi send-message 123 hi",
            "echo x|agentapi new-conversation x",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.UNKNOWN_CONV)
                self.assertIn("agentapi guard", data["reason"])

    def test_r20_the_controls_do_not_move(self):
        # The 7 controls of the round: the spaced forms keep denying, the
        # quoted data keeps allowing — a quoted segment stays one token, so a
        # separator or a line break INSIDE quotes is data, not a boundary.
        self._repo_with_chats()
        for cmd, guard in (
            ("echo hi; env", "token guard"),
            ("env | grep X", "token guard"),
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.ROLE_CONV)
                self.assertIn(guard, data["reason"])
        for cmd in (
            'grep "a|env" file.txt',
            'grep "x;env" file.txt',
            'git commit -m "docs: env handling"',
            'curl "http://x/y;a=env"',
            'git commit -m "line one \n set two"',
            # The close-out lock (dispatcher driver 7, N19): the line break
            # inside the quotes with no spaces around it — the same data, the
            # same allow (a green-before-and-after regression guard).
            'git commit -m "line one\nset two"',
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)

    # --- Rework round 6 (R21, the keyword and prefix family — the last
    # command positions in plain spelling, the second round beyond the budget,
    # ledger Step 317): a keyword, a cmd condition pattern, an assignment or
    # comparison word, a redirection word or a closing paren opens a command
    # position ONLY when it sits in a command position itself. Every MUST
    # line is a subTest in both directions, RED first. One note for the
    # record: the glued N19 control (an LF between the two quoted commit-
    # message parts, no spaces around it) DENIED on the round-5 tree — the
    # probe verdict differs from the packet's "verified" column for this one
    # line; the command-word segment semantics (a quoted standalone word is
    # a single command name: `"set two"` is not `set`) is what closes it, and
    # the discrepancy is named in the lane report.

    def test_r21_the_keyword_and_prefix_family_denies(self):
        # The 30 MUST lines: the bash keywords and prefixes (drivers 9 and
        # 11), the cmd forms (drivers 9 and 11) and the carrier behind the
        # same prefixes (drivers 9, 10, 11).
        self._repo_with_chats()
        for cmd in (
            # the bash keywords
            "for f in *; do env; done",
            "if true; then set; fi",
            "if env; then echo yes; fi",
            "while env; do :; done",
            "until printenv; do :; done",
            "if false; then :; elif env; then :; fi",
            "if false; then :; else env; fi",
            "! env",
            "case x in x) env;; esac",
            "select x in a b; do env; done",
            # the bash prefixes
            "2>/dev/null env",
            "> out.txt env",
            "FOO=bar env",
            "A=1 B=2 set",
            "echo hi; 2>/dev/null env",
            "! set | findstr X",
            # the cmd forms
            "if defined PATH set",
            "for %a in (1) do set",
            "if exist x.txt env",
            "if not defined HOME set",
            "if errorlevel 1 env",
            "if defined X (echo a) else env",
            'if "%X%"=="1" env',
            "if not exist x.txt set",
            "for /r %a in (*) do set",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.ROLE_CONV)
                self.assertIn("token guard", data["reason"])
        for cmd in (
            "for f in *; do agentapi new-conversation x; done",
            "if true; then agentapi send-message 123 hi; fi",
            "if defined PATH agentapi new-conversation x",
            "X=1 agentapi new-conversation x",
            "for f in *; do agentapi send-message 123 hi; done",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.UNKNOWN_CONV)
                self.assertIn("agentapi guard", data["reason"])

    def test_r21_the_locks_stay_denied(self):
        # The 10 locks: deny today, must stay deny — the line break already
        # separates (K2, V4, V5), the glued &1 fd form under the cmd executor
        # (V1), the block openers (V11, V12, K19, K20, P12) and the
        # subshell separator (P13).
        self._repo_with_chats()
        for cmd in (
            "for f in *\nenv\ndone",
            "if true\nthen\nenv\nfi",
            "if false; then :\nelse\nenv\nfi",
            "cmd 2>&1 env",
            "if ($x) { env }",
            "if ($x) { } else { env }",
            "foreach ($x in 1) { gci env: }",
            "if (Test-Path x) { cmd /c set }",
            "f() { env; }",
            "(cd x; env)",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.ROLE_CONV)
                self.assertIn("token guard", data["reason"])

    def test_r21_the_controls_do_not_move(self):
        # The 20 controls: a keyword, an assignment or a redirection inside
        # the arguments of another command is a word, not a command — and
        # the glued N19 (the round's finding: it denied on the round-5 tree).
        self._repo_with_chats()
        for cmd in (
            "echo if env is set the build works",
            "grep then env file.txt",
            'echo "what then env"',
            "git log --oneline | findstr env",
            "X=1 echo env",
            "> out.txt echo env",
            "2>/dev/null cat env.txt",
            'echo "do env"',
            "echo wait while env loads",
            "echo what else env can do",
            "2>&1 cat env",
            "X=1 python x.py",
            "> log.txt python x.py",
            "ls *.py 2>/dev/null env",
            "echo $((1 + 2)) env",
            "echo then env works",
            'git commit -m "check if env is set"',
            "then cat env.txt",
            "f() { echo env; }",
            'git commit -m "line one"\n"set two"',
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)

    # --- Rework round 7 (R22, the last open lines of the guards — the
    # freeze round, the owner-authorized second round beyond the budget,
    # ledger Step 328): a backtick pair outside single quotes is a command
    # substitution for both guards wherever it sits; `<(` and `>(` open a
    # command exactly like `$(`; `coproc` joins the keywords; inside a cmd
    # condition the spaced comparison is consumed as a unit; and in the
    # monopoly scan a flag with a separated value consumes that value.
    # K14 (`echo "done)" env`) is NOT a control: it denies today through
    # the ungated closing-paren rule (the quoted `done)` ends with `)`),
    # per the packet's own caveat it is reported, left as it is, and not
    # claimed — no subTest asserts it.

    def test_r22_the_must_lines_deny(self):
        # The 32 MUST lines: the backtick family (A), the process
        # substitution (B), coproc (D), the spaced cmd comparison (C) and
        # the flag-with-separated-value carrier calls (E).
        self._repo_with_chats()
        for cmd in (
            "echo `env`",
            "echo `set`",
            "x=`env`",
            "echo `printenv`",
            "for l in `env`; do echo $l; done",
            'echo "`env`"',
            'git commit -m "fix `env` handling"',
            'grep "`env`" file.txt',
            "cat <(env)",
            "diff <(env) x.txt",
            "mapfile -t a < <(env)",
            "cat <(printenv)",
            "coproc env",
            "coproc set",
            "if %X% == 1 env",
            "if %X% == 1 set",
            "if not %X% == 1 env",
            'if "%X%" == "1" env',
            "if 1 == 1 env",
            "if 1 EQU 1 env",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.ROLE_CONV)
                self.assertIn("token guard", data["reason"])
        for cmd in (
            "echo `agentapi new-conversation x`",
            "grep `agentapi send-message 123 hi` f",
            'echo "`agentapi new-conversation x`"',
            "cat <(agentapi new-conversation x)",
            "coproc agentapi new-conversation x",
            "agentapi --model x new-conversation y",
            "agentapi --title t new-conversation y",
            "agentapi --profile p new-conversation y",
            "agentapi --model x send-message 123 hi",
            "agentapi --model x --title t new-conversation y",
            "language_server.exe agentapi --model x new-conversation y",
            "agentapi -m x new-conversation y",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.UNKNOWN_CONV)
                self.assertIn("agentapi guard", data["reason"])

    def test_r22_the_locks_stay_denied(self):
        # The 12 locks: the backtick and process-substitution forms that
        # already denied through the regex family and the flat scan, the
        # dollar-paren forms, the glued comparison and the cmd loop.
        self._repo_with_chats()
        for cmd in (
            "echo `cmd /c set`",
            "echo `gci env:`",
            "echo $(env)",
            "echo $(cmd /c set)",
            'echo "$(env)"',
            "env > >(grep x)",
            'if "%X%"=="1" env',
            "for /r %a in (*) do set",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.ROLE_CONV)
                self.assertIn("token guard", data["reason"])
        for cmd in (
            "agentapi new-conversation y",
            "agentapi new-conversation --model=x y",
            "agentapi --model=x new-conversation y",
            "agentapi --as-user send-message 123 hi",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.UNKNOWN_CONV)
                self.assertIn("agentapi guard", data["reason"])

    def test_r22_the_controls_do_not_move(self):
        # The 15 controls (K14 excluded, see the block comment): a
        # single-quoted backtick is a literal, the characters inside double
        # quotes are literal, coproc and a comparison in prose are words,
        # and the flag shapes without a subcommand or with a documented
        # one are no call.
        self._repo_with_chats()
        for cmd in (
            "grep '`env`' file.txt",
            'grep "<(env)" file.txt',
            "echo coproc env",
            "echo if a == b env",
            "agentapi --model x",
            "agentapi --title t get-conversation-metadata 123",
            'git commit -m "agentapi --model x new-conversation y"',
            "agentapi --help",
            "agentapi --version",
            "agentapi get-conversation-metadata 123",
            'grep "`git rev-parse HEAD`" file.txt',
            "echo $((1 + 2)) env",
            "x=$(cat y) cat env.txt",
            'grep "a|env" file.txt',
            "echo if env is set the build works",
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)

    # --- Round 7, the completion of rule A (the micro-fix inside the
    # round, ledger Step 330; the freeze still follows): inside a
    # double-quoted segment a single quote is a literal in bash — nothing
    # there is single-quoted — so the sub-scan pairs the backticks directly
    # instead of letting the segment regex's single-quote alternative pair
    # apostrophes and swallow the pairs between them (the residual-3 edge
    # the dispatcher's Ruling 2 reproduced: a commit message with two
    # contractions around a backticked word executes the word in bash).
    # Q8 — the malformed `echo 'it's `env`'` — denies today through the
    # top-level pairing (the safe side); the packet invites locking it as
    # deny, and it is locked here.

    def test_r22_the_completion_of_rule_a(self):
        # The 3 MUST lines (Q1, Q10, Q11 — driver 16) and the nine lines
        # that must not move: the five denials, the four allows, plus the
        # malformed-line lock Q8.
        self._repo_with_chats()
        for cmd in (
            'echo "a\'b`env`c\'d"',
            'git commit -m "don\'t run `env` here, it\'s noisy"',
            'echo "it\'s `agentapi new-conversation x`, isn\'t it"',
        ):
            guard = (
                "agentapi guard" if "agentapi" in cmd else "token guard"
            )
            conv = self.UNKNOWN_CONV if "agentapi" in cmd else self.ROLE_CONV
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, conv)
                self.assertIn(guard, data["reason"])
        for cmd in (
            'echo "x `env` y"',
            'echo "it\'s `env`"',
            'git commit -m "don\'t `env` now"',
            'echo "`env` it\'s"',
            "echo 'it's `env`'",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.ROLE_CONV)
                self.assertIn("token guard", data["reason"])
        with self.subTest(cmd='echo "it\'s `agentapi new-conversation x`"'):
            data = self._deny('echo "it\'s `agentapi new-conversation x`"', self.UNKNOWN_CONV)
            self.assertIn("agentapi guard", data["reason"])
        for cmd in (
            'echo "it\'s fine"',
            'echo "it\'s `git rev-parse HEAD`"',
            'echo "don\'t run `git status` here, it\'s noisy"',
            "grep '`env`' file.txt",
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)

    # --- R23 (the Guardian verdict of Step 333, inside the round, ledger
    # Step 335): the crash and the fail-open. `_command_positions` received
    # zero tokens — an empty command (the hook's `.strip()` makes "" and a
    # lone newline empty) or the content of an empty backtick pair, reached
    # through the rule A gate lift and the completion sub-scan — and
    # executed `expect[0] = True`: IndexError, exit 1, EMPTY stdout, which
    # the harness reads as allow. The token guard was called bare, so the
    # crash also skipped the agentapi guard, the git-deny checks and
    # everything downstream: the crash MASKED the six driver-17 denials.
    # The fd-duplication branch of the position pass carried a second
    # off-by-one (`2>&1` alone wrote expect[index+3] under an index+2
    # guard). The fix: the empty-token guard, the off-by-one, and the token
    # guard wrapped fail closed like the agentapi, session and ledger
    # guards — an internal error of a guard denies, the hook never passes a
    # line because a guard crashed.
    #
    # Driver 17's X7 (`echo `echo `env``) is the contract's one line the
    # root fix does not flip to deny, and the evidence says the line is
    # harmless: bash's own parse is the parity pairing the guard uses — the
    # captured bytes of `bash -c 'echo `echo `env``'` are "env\n": the
    # first pair's substitution runs `echo `, whose trailing newline the
    # substitution strips, so the outer word is the literal "env" and env
    # never executes. Forcing X7 to deny needs a mechanism beyond the
    # packet's three parts: the flat token "`env``" is indistinguishable
    # from a quoted literal without provenance, and the quoted literal
    # (`grep '` + backtick + `env` + backtick + `' file.txt` — K1, driver
    # 15's G4) must stay allowed. The test locks the no-crash property,
    # verdict-agnostic; the mismatch against driver 17's expectation is
    # named in the lane report for the dispatcher's ruling.

    def _no_crash(self, cmd, conv_id):
        """R23: the hook answers a decision object — never an empty stdout
        with a non-zero exit. allow or deny are both acceptable."""
        rc, out, err = self._pre(cmd, conv_id)
        self.assertEqual(
            rc, 0, f"the hook crashed (rc={rc}) on {cmd!r}: {err[-400:]}"
        )
        if out.strip():
            data = json.loads(out)
            self.assertIn(
                data.get("decision"),
                ("allow", "deny"),
                f"no decision object for {cmd!r}: {out}",
            )

    def test_r23_the_driver_17_lines(self):
        self._repo_with_chats()
        # The six token-guard denials: the four maskers that crash today
        # and the two that deny today (the launcher and the executor
        # short-circuit, the line whose flat denial precedes the pair).
        for cmd in (
            'echo `` "x" `env`',
            "echo `` `printenv`",
            'git commit -m "`` `env`"',
            'xargs "" env',
            'cmd /c "" & env',
            "``\nenv",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.ROLE_CONV)
                self.assertIn("token guard", data["reason"])
        # The two carrier denials behind empty pairs (the maskers X6/X13).
        for cmd in (
            "echo `` `agentapi new-conversation x`",
            "echo `` `agentapi send-message 123 hi`",
        ):
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.UNKNOWN_CONV)
                self.assertIn("agentapi guard", data["reason"])
        # The five allow lines: an empty substitution runs nothing.
        for cmd in (
            "echo ``",
            "echo ` `",
            'echo "a `` b"',
            "x=``",
            'echo "" ``',
        ):
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)
        # X7: the no-crash property, verdict-agnostic (block comment above).
        with self.subTest(cmd="echo `echo `env``"):
            self._no_crash("echo `echo `env``", self.ROLE_CONV)

    def test_r23_the_sweep_never_crashes(self):
        # The driver-18 sweep, shape for shape: an empty command, a space,
        # the quote pairs alone, the backticks alone, the lone separators,
        # the lone keywords, the empty substitutions, the empty quotes
        # after the wrappers, the unterminated forms, the unicode line,
        # the 5000-character line and the 50 empty pairs. No line may
        # crash; no line may print unparsable output; allow or deny are
        # both acceptable.
        self._repo_with_chats()
        sweep = (
            "",
            " ",
            '""',
            "''",
            "``",
            "` `",
            ";",
            "&&",
            "|",
            "\n",
            "(",
            ")",
            "()",
            "$()",
            "<()",
            ">()",
            "{",
            "coproc",
            "if",
            "do",
            ">",
            "2>&1",
            'cmd /c ""',
            'xargs ""',
            'iex ""',
            'echo ""',
            "cmd /c ''",
            'echo "" `` \'\' ""',
            'echo "it\'s"',
            'echo "x',
            "echo 'x",
            "echo `x",
            "echo `a``",
            'echo `""`',
            'echo "``"',
            "echo привет `` мир",
            "echo " + "a" * 5000,
            "echo " + "`` " * 50,
            "agentapi",
            "agentapi --model '' new-conversation x",
        )
        for cmd in sweep:
            with self.subTest(cmd=cmd[:60]):
                self._no_crash(cmd, self.ROLE_CONV)

    def test_r23b_a_value_flag_never_consumes_a_subcommand(self):
        # R23b: the lexer drops an empty quoted segment, so in
        # `agentapi --model '' new-conversation x` the token after the
        # value flag is the subcommand itself — the flag consumes nothing,
        # because no CLI call passes a subcommand as the value of --model,
        # --title or --profile. R1-R5 deny after the fix. The locks stay
        # denied (a real value before a subcommand, the glued spelling,
        # the unknown boolean) and the controls stay allowed (a real value,
        # a non-subcommand token, --help, the quoted commit message).
        # The addendum (packet h-f2889bc79a18) generalizes the rule: a
        # value flag consumes the next token only when it is a plain word —
        # neither a dash token nor a monopoly subcommand. K7/K10 are the
        # derivative lines (once an empty value vanished the value flag
        # took the NEXT FLAG as its value); the four addendum locks were
        # already denied on the narrow tree and the addendum control
        # allowed, and the generalized condition must keep all five.
        self._repo_with_chats()
        contract = (
            "agentapi --model '' new-conversation x",
            'agentapi --model "" new-conversation x',
            "agentapi --title '' send-message 123 hi",
            'agentapi --profile "" new-conversation --title t y',
            "agentapi --model new-conversation x",
            # K7 and K10 (the addendum): the value flag takes the next
            # flag as its value once an empty value vanished, or in plain
            # nonsense input — the real subcommand after it is missed.
            "agentapi --model '' --title t new-conversation y",
            "agentapi --model --title t new-conversation y",
        )
        for cmd in contract:
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.UNKNOWN_CONV)
                self.assertIn("agentapi guard", data["reason"])
        locks = (
            "agentapi --model x new-conversation y",
            "agentapi --model x send-message 123 hi",
            "agentapi --model=x new-conversation y",
            "agentapi new-conversation --model=x y",
            "agentapi --as-user send-message 123 hi",
            # The addendum's "already right" locks — the generalized
            # condition must keep denying them.
            "agentapi --model= new-conversation x",
            "agentapi --title '' --title '' new-conversation x",
            "agentapi --model x --title '' new-conversation y",
            "agentapi --model '' --as-user send-message 123 hi",
        )
        for cmd in locks:
            with self.subTest(cmd=cmd):
                data = self._deny(cmd, self.UNKNOWN_CONV)
                self.assertIn("agentapi guard", data["reason"])
        controls = (
            "agentapi --model x",
            "agentapi --title t get-conversation-metadata 123",
            "agentapi --profile '' get-conversation-metadata 123",
            "agentapi --help",
            'git commit -m "agentapi --model x new-conversation y"',
            # The addendum's control: no monopoly subcommand in the line.
            "agentapi --model '' --title t get-conversation-metadata 123",
        )
        for cmd in controls:
            with self.subTest(cmd=cmd):
                self._allow(cmd, self.ROLE_CONV)

    def test_powershell_here_string_and_heredoc_non_dump_code_allowed(self):
        self._repo_with_chats()
        allowed = (
            "@'\nimport os\nactors = set(os.environ.get(\"META_PROJECT_SANCTION_ACTORS\", \"\").split(\",\"))\nenv = {}\n# don't match\n'@ | python -",
            "@\"\nimport os\nactors = set(os.environ.get('X', ''))\nenv = {}\n\"@ | python -",
            "python - <<'EOF'\nimport os\nactors = set(os.environ.get('META_PROJECT_SANCTION_ACTORS', ''))\nenv = {}\nEOF",
        )
        for cmd in allowed:
            with self.subTest(cmd=cmd[:60]):
                self._allow(cmd, self.ROLE_CONV)
        denied = (
            "iex @'\nenv\n'@",
            "@\"\n$(env)\n\"@ | python -",
            "bash <<EOF\nenv\nEOF",
            "@'\nimport os\nos.environ.get('ANTIGRAVITY_CSRF_TOKEN')\n'@ | python -",
        )
        for cmd in denied:
            with self.subTest(cmd=cmd[:60]):
                data = self._deny(cmd, self.ROLE_CONV)
                self.assertIn("token guard", data["reason"])

    def test_unrecorded_conversation_refusal_clarifies_direct_agentapi_vs_push(self):
        self._repo_with_chats()
        data = self._deny("agentapi new-conversation x", self.UNKNOWN_CONV)
        reason = data["reason"]
        self.assertIn("direct agentapi CLI", reason)
        self.assertIn("relay.py push", reason)


# ---------------------------------------------------------------------------
# The route doorbell (packet h-9e4356c41ae9, Lane D): under route a launched
# role chat may SendToSession/OpenSession toward the intake dispatcher's
# recorded chat ONLY — the report doorbell. The dispatcher-chat resolution is
# the chain branch's own: launch.roles[dispatcher_role].session_id of the
# caller's launch record, read by _session_guard_decision.
# ---------------------------------------------------------------------------
class TestWaveURouteDoorbell(_Tier2GuardCase):
    """RED pre-Lane-D: the route branch denied every session tool of a
    recorded role chat, so the doorbell calls below were denied."""

    def test_route_doorbell_admits_the_two_target_tools_toward_the_dispatcher_only(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        self._packet("agent-alpha", roster=self.peers, mode="route")
        for tool in ("SendToSession", "OpenSession"):
            self.assertEqual(
                self._verdict(self._call(tool, {"sessionId": self.dispatcher_chat}, self.alpha)),
                "allow",
                f"{tool} toward the dispatcher chat is the doorbell",
            )
        # every other target stays denied under route
        for target in (self.beta, _TIER2_OWNER, _TIER2_GAMMA):
            self.assertEqual(
                self._verdict(self._call("SendToSession", {"sessionId": target}, self.alpha)),
                "deny",
            )
        # mixed targets: the sole-target rule fails closed
        self.assertEqual(
            self._verdict(
                self._call(
                    "SendToSession",
                    {"sessionId": self.dispatcher_chat, "cc_session_id": self.beta},
                    self.alpha,
                )
            ),
            "deny",
        )

    def test_route_doorbell_admits_no_other_session_tool(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        self._packet("agent-alpha", roster=self.peers, mode="route")
        for tool in (
            "WaitSessions", "ReadSession", "CreateSession", "ForkSession",
            "InterruptSession", "CronCreate", "DeleteSession", "ListSessions",
        ):
            with self.subTest(tool=tool):
                self.assertEqual(
                    self._verdict(self._call(tool, {"sessionId": self.dispatcher_chat}, self.alpha)),
                    "deny",
                )
        # no target at all: fail closed as before
        self.assertEqual(self._verdict(self._call("SendToSession", {"prompt": "x"}, self.alpha)), "deny")

    def test_route_doorbell_fails_closed_without_a_recorded_dispatcher_chat(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        self._packet("agent-alpha", roster=self.peers, mode="route")
        path = self.root / ".agents" / "reports" / self.relay.INSTALLATION / "manage" / "manage-1.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        del report["launch"]["roles"][self.relay.DISPATCHER_ROLE]
        path.write_text(json.dumps(report), encoding="utf-8")
        # The caller is still a recorded role chat; the dispatcher chat is not
        # recorded, so no doorbell exists and the route denial stands.
        self.assertEqual(
            self._verdict(self._call("SendToSession", {"sessionId": self.dispatcher_chat}, self.alpha)),
            "deny",
        )

    def test_chain_mode_behavior_is_unchanged_by_the_doorbell(self):
        self._repo()
        self._packet("agent-alpha", roster=self.peers, mode="chain")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, self.alpha)), "allow")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.dispatcher_chat}, self.alpha)), "allow")
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": _TIER2_OWNER}, self.alpha)), "deny")

    def test_the_dispatcher_s_own_chat_and_unrecorded_chats_keep_their_verdicts(self):
        self._repo(block=self.relay.ROUTE, launch="route")
        # the dispatcher's own chat is no role chat under the guard
        self.assertEqual(self._verdict(self._call("CreateSession", {"prompt": "x"}, self.dispatcher_chat)), "allow")
        # an unrecorded chat is ungoverned (the existing subject lock's shape)
        self.assertEqual(self._verdict(self._call("SendToSession", {"sessionId": self.beta}, _TIER2_OWNER)), "allow")


class TestWaveUTier2GuardDenyVisibility(_Tier2GuardCase):
    """A21 G1 (packet h-53c2bd29016c): a blocked model must SEE the Tier 2
    refusal. ZCode and Claude Code surface only the stderr of an exit-2 hook
    run, so the deny path echoes the permissionDecisionReason there beside
    the unchanged stdout JSON. The allow path, every other harness and every
    other guard keep the old shape - stderr stays empty."""

    LEDGER = ".agents/project_knowledge/tasks.md"

    def _route_fixture(self):
        """A route installation, a route packet and the governed role chat."""
        self._repo(block=self.relay.ROUTE, launch="route")
        self._packet("agent-alpha", roster=self.peers, mode="route")

    def test_the_session_guard_deny_echoes_its_reason_to_stderr(self):
        self._route_fixture()
        payload = self._call("SendToSession", {"sessionId": self.beta}, self.alpha)
        for harness in ("zcode", "claude-code"):
            with self.subTest(harness=harness):
                rc, out, err = self._guard(payload, harness=harness)
                self.assertEqual(rc, 2, out)
                data = json.loads(out)
                self.assertEqual(data["hookSpecificOutput"]["hookEventName"], "PreToolUse")
                self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "deny")
                reason = data["hookSpecificOutput"]["permissionDecisionReason"]
                self.assertTrue(reason.startswith("Meta-Project session-tool guard: "), reason)
                self.assertEqual(err.strip(), reason)  # the refusal, verbatim, on stderr

    def test_the_ledger_guard_deny_echoes_its_reason_to_stderr(self):
        self._route_fixture()
        payload = self._call("Edit", {"file_path": self.LEDGER, "old_string": "a", "new_string": "b"}, self.alpha)
        for harness in ("zcode", "claude-code"):
            with self.subTest(harness=harness):
                rc, out, err = self._guard(payload, harness=harness)
                self.assertEqual(rc, 2, out)
                reason = json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]
                self.assertTrue(reason.startswith("Meta-Project ledger guard: "), reason)
                self.assertEqual(err.strip(), reason)

    def test_the_allow_path_and_every_other_harness_keep_the_empty_stderr(self):
        self._route_fixture()
        # the doorbell allow on zcode: stdout JSON allow, stderr stays empty
        rc, out, err = self._guard(
            self._call("SendToSession", {"sessionId": self.dispatcher_chat}, self.alpha), harness="zcode"
        )
        self.assertEqual((rc, self._decision(out), err), (0, "allow", ""))
        # a session-guard deny on a harness outside the fix keeps the old shape
        deny = self._call("SendToSession", {"sessionId": self.beta}, self.alpha)
        for harness in ("codex", "cursor", "copilot", "gemini", "antigravity"):
            with self.subTest(harness=harness):
                rc, out, err = self._guard(deny, harness=harness)
                self.assertEqual(self._decision(out), "deny")
                self.assertEqual(err, "", out)


class TestAntigravitySendMessageGuard(_Tier2GuardCase):
    """Assignment 26 Lane W3: Antigravity PreToolUse guard for built-in send_message."""

    SUBAGENT_UUID = "99999999-aaaa-bbbb-cccc-dddddddddddd"

    def _ag_repo(self, *, mode: str = "chain", roster: list[dict] | None = None, launch_mode: str = "chain"):
        self._repo(block={**self.relay.CHAIN, "interaction_mode": mode}, launch=launch_mode)
        if roster is not None:
            self._packet("agent-alpha", roster=roster, mode=mode)

    def _ag_call(self, recipient: str | None, caller: str | None):
        tool_input = {"Message": "doorbell"}
        if recipient is not None:
            tool_input["Recipient"] = recipient
        return self._call("send_message", tool_input, caller)

    def _ag_verdict(self, payload):
        rc, out, err = self._guard(payload, harness="antigravity")
        self.assertEqual(rc, 0, f"antigravity PreToolUse must exit 0: {err}\n{out}")
        data = json.loads(out)
        return data.get("decision"), data.get("reason", "")

    def test_dispatcher_and_unrecorded_callers_allowed(self):
        self._ag_repo(mode="route", launch_mode="route")
        for caller in (self.dispatcher_chat, _TIER2_OWNER):
            for target in (self.alpha, self.beta, self.SUBAGENT_UUID):
                with self.subTest(caller=caller, target=target):
                    dec, reason = self._ag_verdict(self._ag_call(target, caller))
                    self.assertEqual(dec, "allow", reason)

    def test_subagent_and_dispatcher_targets_allowed_from_role_in_both_modes(self):
        for mode in ("route", "chain"):
            self._ag_repo(mode=mode, roster=self.peers if mode == "chain" else None, launch_mode=mode)
            for target in (self.SUBAGENT_UUID, self.dispatcher_chat):
                with self.subTest(mode=mode, target=target):
                    dec, reason = self._ag_verdict(self._ag_call(target, self.alpha))
                    self.assertEqual(dec, "allow", reason)

    def test_route_mode_denies_role_to_role_send_message(self):
        self._ag_repo(mode="route", launch_mode="route")
        self._packet("agent-alpha", roster=self.peers, mode="route")
        dec, reason = self._ag_verdict(self._ag_call(self.beta, self.alpha))
        self.assertEqual(dec, "deny", reason)
        self.assertIn("route", reason)

    def test_chain_mode_admits_launch_peers_and_the_packet_roster_is_inert(self):
        # Direction A: the peers are the launch record's — gamma (added to the
        # launch record) is admitted though the anchor packet's roster names
        # only alpha and beta; the pre-fix lock asserted the roster RESTRICTED
        # the admitted set (the steering this retires). The "not in the active
        # chain roster" deny branch survives only for a chat another
        # installation's launch record names (recorded_role_ids is the
        # cross-installation union; peers are this installation's) — the
        # single-installation fixture cannot reach it; a follow-up lock for
        # that branch is a candidate (the A68 report FLAGS it).
        self._ag_repo(mode="chain", roster=self.peers, launch_mode="chain")
        self._add_gamma()
        dec_ok, reason_ok = self._ag_verdict(self._ag_call(self.beta, self.alpha))
        self.assertEqual(dec_ok, "allow", reason_ok)
        dec_gamma, reason_gamma = self._ag_verdict(self._ag_call(_TIER2_GAMMA, self.alpha))
        self.assertEqual(dec_gamma, "allow", reason_gamma)

    def test_assignment_mode_override_to_route_denies_peer_send_message(self):
        self._ag_repo(mode="chain", roster=self.peers, launch_mode="chain")
        self._ledger((1, True, "route"))
        dec, reason = self._ag_verdict(self._ag_call(self.beta, self.alpha))
        self.assertEqual(dec, "deny", reason)

    def test_missing_recipient_from_role_chat_fails_closed(self):
        self._ag_repo(mode="chain", roster=self.peers, launch_mode="chain")
        for rec in (None, ""):
            with self.subTest(recipient=rec):
                dec, reason = self._ag_verdict(self._ag_call(rec, self.alpha))
                self.assertEqual(dec, "deny", reason)


if __name__ == "__main__":
    unittest.main()
