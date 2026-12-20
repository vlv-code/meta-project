#!/usr/bin/env python3
"""Domain and protocol tests for scripts/handoff_channel.py.

Every test builds an isolated temp repository (never mutating the real repo),
drives CLI subcommands via ``python -X utf8 scripts/handoff_channel.py``, and
drives the ``serve`` MCP channel provider over real subprocess stdin/stdout
pipes.

Zero-dependency: Python 3.10+ stdlib only.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "handoff_channel.py"
REGISTRY_REL = ".agents/meta-project.json"
BOUNDARIES_REL = ".agents/project_knowledge/boundaries.md"

PROJECT_ID = "acme/app"
ACTOR_ALPHA = f"{PROJECT_ID}::claude-code::cc-main::agent-alpha"
ACTOR_BETA = f"{PROJECT_ID}::claude-code::cc-main::agent-beta"
UNKNOWN_ACTOR = f"{PROJECT_ID}::claude-code::cc-main::agent-ghost"

PROFILE_ALPHA = ".agents/team/agent-alpha/profile.md"
PROFILE_BETA = ".agents/team/agent-beta/profile.md"
PROFILE_DISPATCHER = ".agents/team/agent-intake-dispatcher/profile.md"

PACKET_ID_RE = re.compile(r"^h-[0-9a-f]{12}$")
PACKET_FILE_RE = re.compile(r"^\d{8}T\d{6}Z-h-[0-9a-f]{12}\.json$")
CREATED_AT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

EXPECTED_PACKET_KEYS = {
    "schema_version",
    "kind",
    "packet_id",
    "in_reply_to",
    "from",
    "to",
    "skill",
    "authority",
    "plan_ref",
    "subject",
    "body",
    "facts",
    "created_at",
}

_ABSENT = object()


def _write_text(path: Path, text: str) -> None:
    """Write UTF-8 text with strict LF line endings."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _profile_text(role_id: str, actor_id: str) -> str:
    return (
        "---\n"
        f'name: "{role_id}"\n'
        f'role_id: "{role_id}"\n'
        'harness_id: "claude-code"\n'
        'installation_id: "cc-main"\n'
        f'actor_id: "{actor_id}"\n'
        "---\n"
        f"# Agent Role Passport: {role_id}\n"
    )


def _build_registry(
    *,
    handoff_relay: Any = "enabled",
    delegation_level: Any = "controlled",
    alpha_status: str = "active",
    beta_status: str = "active",
    inst_status: str = "active",
    include_scenario: bool = True,
) -> Dict[str, Any]:
    reg: Dict[str, Any] = {
        "schema_version": "1.1.0",
        "project_id": PROJECT_ID,
        "installations": {
            "cc-main": {"harness_id": "claude-code", "status": inst_status},
        },
        "roles": {
            "agent-alpha": {
                "bindings": {
                    "cc-main": {
                        "actor_id": ACTOR_ALPHA,
                        "status": alpha_status,
                        "profile_path": PROFILE_ALPHA,
                    }
                }
            },
            "agent-beta": {
                "bindings": {
                    "cc-main": {
                        "actor_id": ACTOR_BETA,
                        "status": beta_status,
                        "profile_path": PROFILE_BETA,
                    }
                }
            },
        },
    }
    if include_scenario:
        scenario: Dict[str, Any] = {"profile": "active_development"}
        if delegation_level is not _ABSENT:
            scenario["delegation_level"] = delegation_level
        if handoff_relay is not _ABSENT:
            scenario["handoff_relay"] = handoff_relay
        reg["scenario"] = scenario
    return reg


def _build_repo(
    root: Path,
    *,
    handoff_relay: Any = "enabled",
    delegation_level: Any = "controlled",
    alpha_status: str = "active",
    beta_status: str = "active",
    inst_status: str = "active",
    include_scenario: bool = True,
    with_registry: bool = True,
    skills: Optional[List[str]] = None,
    agent_skills: Optional[List[str]] = None,
) -> None:
    if with_registry:
        reg = _build_registry(
            handoff_relay=handoff_relay,
            delegation_level=delegation_level,
            alpha_status=alpha_status,
            beta_status=beta_status,
            inst_status=inst_status,
            include_scenario=include_scenario,
        )
        _write_text(root / REGISTRY_REL, json.dumps(reg, indent=2) + "\n")
    _write_text(root / PROFILE_ALPHA, _profile_text("agent-alpha", ACTOR_ALPHA))
    _write_text(root / PROFILE_BETA, _profile_text("agent-beta", ACTOR_BETA))
    _write_text(
        root / BOUNDARIES_REL,
        "# Boundaries\n\n## Green Zone\n- `scripts/**`\n",
    )
    for name in skills or []:
        _write_text(root / "skills" / name / "SKILL.md", f"# {name}\n")
    for name in agent_skills or []:
        _write_text(root / ".agents" / "skills" / name / "SKILL.md", f"# {name}\n")


def _run_cli(
    args: List[str],
    *,
    cwd: Path,
    timeout: float = 15.0,
    env: Optional[Dict[str, str]] = None,
) -> subprocess.CompletedProcess:
    proc_env = dict(os.environ)
    for key in (
        "ANTIGRAVITY_CONVERSATION_ID",
        "ANTIGRAVITY_LS_ADDRESS",
        "ANTIGRAVITY_CSRF_TOKEN",
        "ANTIGRAVITY_PROJECT_ID",
    ):
        proc_env.pop(key, None)
    if env is not None:
        proc_env.update(env)
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(SCRIPT_PATH), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
        env=proc_env,
    )


class _ServeClient:
    """Line-oriented JSON-RPC client driving `handoff_channel.py serve` over pipes."""

    def __init__(
        self,
        cwd: Path,
        role: str,
        actor: str,
        *,
        poll_ms: int = 50,
        repo_root: Optional[Path] = None,
    ) -> None:
        cmd = [
            sys.executable,
            "-X",
            "utf8",
            str(SCRIPT_PATH),
            "serve",
            "--role",
            role,
            "--from-actor",
            actor,
            "--poll-ms",
            str(poll_ms),
        ]
        if repo_root is not None:
            cmd += ["--repo-root", str(repo_root)]
        self.proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        self._out_q: queue.Queue[Optional[str]] = queue.Queue()
        self._err_lines: List[str] = []
        self.raw_stdout_lines: List[str] = []
        self._out_thread = threading.Thread(target=self._pump_stdout, daemon=True)
        self._err_thread = threading.Thread(target=self._pump_stderr, daemon=True)
        self._out_thread.start()
        self._err_thread.start()

    def _pump_stdout(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            self.raw_stdout_lines.append(line)
            self._out_q.put(line)
        self._out_q.put(None)

    def _pump_stderr(self) -> None:
        assert self.proc.stderr is not None
        for line in self.proc.stderr:
            self._err_lines.append(line)

    @property
    def stderr_text(self) -> str:
        return "".join(self._err_lines)

    def send_raw(self, raw_line: str) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(raw_line)
        if not raw_line.endswith("\n"):
            self.proc.stdin.write("\n")
        self.proc.stdin.flush()

    def send_json(self, payload: Dict[str, Any]) -> None:
        self.send_raw(json.dumps(payload, ensure_ascii=False))

    def recv_json(self, timeout: float = 5.0) -> Dict[str, Any]:
        try:
            line = self._out_q.get(timeout=timeout)
        except queue.Empty as exc:
            raise AssertionError(
                f"Timed out waiting for JSON-RPC line; stderr={self.stderr_text!r}"
            ) from exc
        if line is None:
            raise AssertionError(
                f"Unexpected EOF on server stdout; rc={self.proc.poll()}, "
                f"stderr={self.stderr_text!r}"
            )
        return json.loads(line)

    def expect_quiet(self, duration: float = 0.25) -> None:
        try:
            line = self._out_q.get(timeout=duration)
        except queue.Empty:
            return
        raise AssertionError(f"Expected no stdout message, got: {line!r}")

    def close(self, timeout: float = 5.0) -> int:
        if self.proc.stdin and not self.proc.stdin.closed:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        try:
            rc = self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            rc = self.proc.wait(timeout=timeout)
        self._out_thread.join(timeout=2.0)
        self._err_thread.join(timeout=2.0)
        for stream in (self.proc.stdout, self.proc.stderr):
            if stream and not stream.closed:
                try:
                    stream.close()
                except OSError:
                    pass
        return rc


class HandoffFixtureTest(unittest.TestCase):
    """Base fixture with an isolated temporary repository."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="handoff_channel_")
        self.root = Path(self.temp_dir).resolve()

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _handoff_files(self) -> List[str]:
        handoffs_dir = self.root / ".agents" / "handoffs"
        if not handoffs_dir.exists():
            return []
        return sorted(
            str(p.relative_to(self.root)).replace("\\", "/")
            for p in handoffs_dir.rglob("*")
            if p.is_file()
        )

    def _assert_no_handoffs(self) -> None:
        self.assertEqual(
            self._handoff_files(),
            [],
            "no files may be created under .agents/handoffs/ on refusal or read-only ops",
        )

    def _assert_delivered_soon(self, packet_json_path: str, timeout: float = 3.0) -> None:
        """At-least-once order: the notification goes out first, the move from
        inbox/ to delivered/ follows right behind it."""
        src = Path(packet_json_path)
        dest = src.parent.parent / "delivered" / src.name
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and not dest.is_file():
            time.sleep(0.02)
        self.assertFalse(src.exists(), f"{src.name} must leave the inbox")
        self.assertTrue(dest.is_file(), f"{dest} must appear in delivered/")


# ---------------------------------------------------------------------------
# 1. Gate: relay absent / disabled / enabled + invalid registry
# ---------------------------------------------------------------------------
class TestRelayGate(HandoffFixtureTest):
    def test_1a_relay_absent_refuses_every_command_zero_files(self) -> None:
        _build_repo(self.root, handoff_relay=_ABSENT)
        commands = [
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "Hello",
                "--body", "Body text",
            ],
            ["list", "--role", "agent-beta"],
            ["read", "--role", "agent-beta", "--packet", "h-0123456789ab"],
            ["ack", "--role", "agent-beta", "--packet", "h-0123456789ab"],
            ["serve", "--role", "agent-beta", "--from-actor", ACTOR_BETA],
            ["watch", "--role", "agent-beta"],
        ]
        for cmd in commands:
            res = _run_cli(cmd, cwd=self.root)
            self.assertEqual(
                res.returncode, 2, f"cmd={cmd} stdout={res.stdout!r} stderr={res.stderr!r}"
            )
            self.assertTrue(
                res.stderr.startswith("[HANDOFF_RELAY_REFUSED]"),
                f"cmd={cmd} stderr={res.stderr!r}",
            )
            self.assertIn("handoff relay is not enabled in the scenario", res.stderr)
            self.assertEqual(res.stdout, "", f"cmd={cmd} must emit nothing on stdout")
        self._assert_no_handoffs()

    def test_1b_relay_disabled_refuses_every_command_zero_files(self) -> None:
        _build_repo(self.root, handoff_relay="disabled")
        commands = [
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "Hello",
                "--body", "Body text",
            ],
            ["list", "--role", "agent-beta"],
            ["read", "--role", "agent-beta", "--packet", "h-0123456789ab"],
            ["ack", "--role", "agent-beta", "--packet", "h-0123456789ab"],
            ["serve", "--role", "agent-beta", "--from-actor", ACTOR_BETA],
            ["watch", "--role", "agent-beta"],
        ]
        for cmd in commands:
            res = _run_cli(cmd, cwd=self.root)
            self.assertEqual(res.returncode, 2, f"cmd={cmd} stderr={res.stderr!r}")
            self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
            self.assertIn("handoff relay is not enabled in the scenario", res.stderr)
        self._assert_no_handoffs()

    def test_1c_relay_enabled_send_works(self) -> None:
        _build_repo(self.root, handoff_relay="enabled")
        res = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "Run checks",
                "--body", "Please run the test battery.",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn("[OK] Packet h-", res.stdout)
        self.assertEqual(len(self._handoff_files()), 1)

    def test_1d_missing_or_invalid_registry_refused(self) -> None:
        _build_repo(self.root, with_registry=False)
        res = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "S",
                "--body", "B",
                "--repo-root", str(self.root),
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
        self._assert_no_handoffs()

        _build_repo(self.root, handoff_relay="enabled")
        reg_path = self.root / REGISTRY_REL
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        reg["schema_version"] = "9.9.0"
        _write_text(reg_path, json.dumps(reg, indent=2) + "\n")
        res2 = _run_cli(["list", "--role", "agent-beta"], cwd=self.root)
        self.assertEqual(res2.returncode, 2, f"stderr={res2.stderr}")
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res2.stderr)
        self._assert_no_handoffs()


# ---------------------------------------------------------------------------
# 2. Identity, Role, and Skill Refusals
# ---------------------------------------------------------------------------
class TestIdentityRoleSkillRefusals(HandoffFixtureTest):
    def test_2a_unknown_actor_refused(self) -> None:
        _build_repo(self.root)
        res = _run_cli(
            [
                "send",
                "--from-actor", UNKNOWN_ACTOR,
                "--to-role", "agent-beta",
                "--subject", "S",
                "--body", "B",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
        self._assert_no_handoffs()

    def test_2b_inactive_binding_and_installation_refused(self) -> None:
        _build_repo(self.root, alpha_status="disabled")
        res = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "S",
                "--body", "B",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
        self._assert_no_handoffs()

        _build_repo(self.root, inst_status="disabled")
        res2 = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "S",
                "--body", "B",
            ],
            cwd=self.root,
        )
        self.assertEqual(res2.returncode, 2, f"stderr={res2.stderr}")
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res2.stderr)
        self._assert_no_handoffs()

    def test_2c_unknown_and_traversal_to_role_refused(self) -> None:
        _build_repo(self.root)
        for bad_role in ("agent-unknown", "../x", "agent/beta", "AgentUpper", "-bad"):
            res = _run_cli(
                [
                    "send",
                    "--from-actor", ACTOR_ALPHA,
                    f"--to-role={bad_role}",
                    "--subject", "S",
                    "--body", "B",
                ],
                cwd=self.root,
            )
            self.assertEqual(res.returncode, 2, f"bad_role={bad_role} stderr={res.stderr}")
            self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
        # Also test traversal on list
        res_list = _run_cli(["list", "--role", "../x"], cwd=self.root)
        self.assertEqual(res_list.returncode, 2, f"stderr={res_list.stderr}")
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res_list.stderr)
        self._assert_no_handoffs()

    def test_2d_unknown_and_traversal_skill_refused_valid_skills_accepted(self) -> None:
        _build_repo(self.root, skills=["scan-meta-project"], agent_skills=["custom-skill"])
        for bad_skill in ("nonexistent-skill", "../skills", "a/b", ""):
            res = _run_cli(
                [
                    "send",
                    "--from-actor", ACTOR_ALPHA,
                    "--to-role", "agent-beta",
                    "--skill", bad_skill,
                    "--subject", "S",
                    "--body", "B",
                ],
                cwd=self.root,
            )
            self.assertEqual(res.returncode, 2, f"bad_skill={bad_skill!r} stderr={res.stderr}")
            self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
        self._assert_no_handoffs()

        # Both <repo>/skills/<name> and <repo>/.agents/skills/<name> are accepted
        for ok_skill in ("scan-meta-project", "custom-skill"):
            res = _run_cli(
                [
                    "send",
                    "--from-actor", ACTOR_ALPHA,
                    "--to-role", "agent-beta",
                    "--skill", ok_skill,
                    "--subject", f"Run {ok_skill}",
                    "--body", "Body",
                    "--json",
                ],
                cwd=self.root,
            )
            self.assertEqual(res.returncode, 0, f"ok_skill={ok_skill} stderr={res.stderr}")
            payload = json.loads(res.stdout)
            packet = json.loads(Path(payload["path"]).read_text(encoding="utf-8"))
            self.assertEqual(packet["skill"], ok_skill)


# ---------------------------------------------------------------------------
# 3. send: schema, path, LF, --json, --dry-run, authority mapping
# ---------------------------------------------------------------------------
class TestSendContract(HandoffFixtureTest):
    def test_3a_send_path_schema_lf_no_leftovers_and_json_output(self) -> None:
        _build_repo(self.root, delegation_level="controlled", skills=["relay-handoff"])
        res = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--skill", "relay-handoff",
                "--subject", "Verify build",
                "--body", "Run the full test suite.",
                "--plan-ref", "docs/plan.md#step-3",
                "--json",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        out = json.loads(res.stdout)
        self.assertEqual(
            set(out.keys()),
            {"ok", "packet_id", "path", "authority", "to_role", "kind"},
        )
        self.assertIs(out["ok"], True)
        self.assertRegex(out["packet_id"], PACKET_ID_RE)
        self.assertEqual(out["authority"], "approved_plan")
        self.assertEqual(out["to_role"], "agent-beta")
        self.assertEqual(out["kind"], "handoff")

        pkt_path = Path(out["path"])
        self.assertTrue(pkt_path.is_file())
        self.assertEqual(
            pkt_path.parent,
            self.root / ".agents" / "handoffs" / "agent-beta" / "inbox",
        )
        self.assertRegex(pkt_path.name, PACKET_FILE_RE)
        self.assertTrue(pkt_path.name.endswith(f"-{out['packet_id']}.json"))

        raw = pkt_path.read_bytes()
        self.assertNotIn(b"\r", raw, "packet file must use LF line endings only")

        packet = json.loads(raw.decode("utf-8"))
        self.assertEqual(set(packet.keys()), EXPECTED_PACKET_KEYS)
        self.assertEqual(packet["schema_version"], "1.0.0")
        self.assertEqual(packet["kind"], "handoff")
        self.assertEqual(packet["packet_id"], out["packet_id"])
        self.assertIsNone(packet["in_reply_to"])
        self.assertEqual(
            packet["from"],
            {
                "role": "agent-alpha",
                "actor_id": ACTOR_ALPHA,
                "installation": "cc-main",
            },
        )
        self.assertEqual(packet["to"], {"role": "agent-beta"})
        self.assertEqual(packet["skill"], "relay-handoff")
        self.assertEqual(packet["authority"], "approved_plan")
        self.assertEqual(packet["plan_ref"], "docs/plan.md#step-3")
        self.assertEqual(packet["subject"], "Verify build")
        self.assertEqual(packet["body"], "Run the full test suite.")
        self.assertEqual(packet["facts"], {})
        self.assertRegex(packet["created_at"], CREATED_AT_RE)

        # No temp leftovers or lock files anywhere
        inbox_entries = list(pkt_path.parent.iterdir())
        self.assertEqual([p.name for p in inbox_entries], [pkt_path.name])
        self.assertEqual(list(self.root.rglob("*.lock")), [])

    def test_3b_authority_mapping_for_all_delegation_levels(self) -> None:
        cases = [
            ("autonomous", None, "autonomous"),
            ("autonomous", "plan.md", "autonomous"),
            ("controlled", None, "notify_only"),
            ("controlled", "plan.md#1", "approved_plan"),
            ("strictly_manual", None, "notify_only"),
            ("strictly_manual", "plan.md#1", "notify_only"),
            (_ABSENT, "plan.md#1", "notify_only"),
        ]
        for deleg, plan_ref, expected_auth in cases:
            sub_root = Path(tempfile.mkdtemp(prefix="handoff_auth_")).resolve()
            try:
                _build_repo(sub_root, delegation_level=deleg)
                cmd = [
                    "send",
                    "--from-actor", ACTOR_ALPHA,
                    "--to-role", "agent-beta",
                    "--subject", "Auth test",
                    "--body", "Body",
                    "--json",
                ]
                if plan_ref is not None:
                    cmd += ["--plan-ref", plan_ref]
                res = _run_cli(cmd, cwd=sub_root)
                self.assertEqual(res.returncode, 0, f"deleg={deleg} stderr={res.stderr}")
                out = json.loads(res.stdout)
                self.assertEqual(
                    out["authority"],
                    expected_auth,
                    f"deleg={deleg} plan_ref={plan_ref}",
                )
                pkt = json.loads(Path(out["path"]).read_text(encoding="utf-8"))
                self.assertEqual(pkt["authority"], expected_auth)
                self.assertEqual(pkt["plan_ref"], plan_ref)
            finally:
                shutil.rmtree(sub_root, ignore_errors=True)

    def test_3c_dry_run_prints_packet_and_path_without_writing(self) -> None:
        _build_repo(self.root)
        res = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "Dry run check",
                "--body", "Do not write this",
                "--dry-run",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn("Dry run check", res.stdout)
        self.assertIn("agent-beta", res.stdout)
        self.assertIn('"schema_version": "1.0.0"', res.stdout)
        self._assert_no_handoffs()
        self.assertFalse((self.root / ".agents" / "handoffs").exists())

    def test_3d_auto_detect_repo_root_from_subdirectory(self) -> None:
        _build_repo(self.root)
        nested = self.root / "subdir" / "deep"
        nested.mkdir(parents=True)
        res = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "From subdir",
                "--body", "Auto-detected root",
                "--json",
            ],
            cwd=nested,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        out = json.loads(res.stdout)
        self.assertTrue(Path(out["path"]).is_file())


# ---------------------------------------------------------------------------
# 4. Input validation: body-file CRLF, body cap, subject breaks, facts
# ---------------------------------------------------------------------------
class TestSendInputValidation(HandoffFixtureTest):
    def test_4a_body_file_crlf_normalized_to_lf(self) -> None:
        _build_repo(self.root)
        body_file = Path(self.temp_dir) / "body_crlf.md"
        body_file.write_bytes(b"Line one\r\nLine two\r\nLine three\r\n")
        res = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "CRLF body",
                "--body-file", str(body_file),
                "--json",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        pkt_path = Path(json.loads(res.stdout)["path"])
        raw = pkt_path.read_bytes()
        self.assertNotIn(b"\r", raw)
        pkt = json.loads(raw.decode("utf-8"))
        self.assertEqual(pkt["body"], "Line one\nLine two\nLine three\n")

    def test_4b_body_over_cap_refused_and_at_cap_accepted(self) -> None:
        _build_repo(self.root)
        over_file = Path(self.temp_dir) / "over.txt"
        over_file.write_text("a" * 16385, encoding="utf-8", newline="\n")
        res = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "Too big",
                "--body-file", str(over_file),
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 2, f"stderr={res.stderr}")
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
        self._assert_no_handoffs()

        exact_file = Path(self.temp_dir) / "exact.txt"
        exact_file.write_text("a" * 16384, encoding="utf-8", newline="\n")
        res_ok = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "Exact cap",
                "--body-file", str(exact_file),
            ],
            cwd=self.root,
        )
        self.assertEqual(res_ok.returncode, 0, f"stderr={res_ok.stderr}")

    def test_4c_subject_line_break_and_length_refused(self) -> None:
        _build_repo(self.root)
        for bad_subject in ("Line1\nLine2", "Line1\rLine2", "", "x" * 201):
            res = _run_cli(
                [
                    "send",
                    "--from-actor", ACTOR_ALPHA,
                    "--to-role", "agent-beta",
                    "--subject", bad_subject,
                    "--body", "Valid body",
                ],
                cwd=self.root,
            )
            self.assertEqual(res.returncode, 2, f"subject={bad_subject!r} stderr={res.stderr}")
            self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
        self._assert_no_handoffs()

    def test_4d_facts_validation_and_scalar_coercion(self) -> None:
        _build_repo(self.root)
        for bad_facts in (
            '{"nested": {"a": 1}}',
            '{"arr": [1, 2]}',
            '{"bad key": "val"}',
            '["not-an-object"]',
            "{not valid json",
        ):
            res = _run_cli(
                [
                    "send",
                    "--from-actor", ACTOR_ALPHA,
                    "--to-role", "agent-beta",
                    "--subject", "Facts refusal",
                    "--body", "Body",
                    "--facts-json", bad_facts,
                ],
                cwd=self.root,
            )
            self.assertEqual(res.returncode, 2, f"facts={bad_facts!r} stderr={res.stderr}")
            self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
        self._assert_no_handoffs()

        # Numeric and boolean scalars stored as strings
        res_ok = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "Facts scalars",
                "--body", "Body",
                "--facts-json", '{"count": 42, "ratio": 3.5, "ok": true, "sha": "6e28243"}',
                "--json",
            ],
            cwd=self.root,
        )
        self.assertEqual(res_ok.returncode, 0, f"stderr={res_ok.stderr}")
        pkt = json.loads(Path(json.loads(res_ok.stdout)["path"]).read_text(encoding="utf-8"))
        self.assertEqual(
            pkt["facts"],
            {"count": "42", "ratio": "3.5", "ok": "true", "sha": "6e28243"},
        )
        for val in pkt["facts"].values():
            self.assertIsInstance(val, str)

        # Facts loaded from file path
        facts_file = Path(self.temp_dir) / "facts.json"
        _write_text(facts_file, '{"step.num": 7, "status": "green"}\n')
        res_file = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "Facts from file",
                "--body", "Body",
                "--facts-json", str(facts_file),
                "--json",
            ],
            cwd=self.root,
        )
        self.assertEqual(res_file.returncode, 0, f"stderr={res_file.stderr}")
        pkt2 = json.loads(Path(json.loads(res_file.stdout)["path"]).read_text(encoding="utf-8"))
        self.assertEqual(pkt2["facts"], {"step.num": "7", "status": "green"})

    def test_4e_body_and_body_file_mutually_exclusive(self) -> None:
        _build_repo(self.root)
        body_file = Path(self.temp_dir) / "b.txt"
        _write_text(body_file, "from file\n")
        res_both = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "Both",
                "--body", "inline",
                "--body-file", str(body_file),
            ],
            cwd=self.root,
        )
        self.assertEqual(res_both.returncode, 2, f"stderr={res_both.stderr}")
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res_both.stderr)

        res_none = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "Neither",
            ],
            cwd=self.root,
        )
        self.assertEqual(res_none.returncode, 2, f"stderr={res_none.stderr}")
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res_none.stderr)
        self._assert_no_handoffs()


# ---------------------------------------------------------------------------
# 5. list / read / ack lifecycle
# ---------------------------------------------------------------------------
class TestListReadAckLifecycle(HandoffFixtureTest):
    def test_5_list_read_ack_full_lifecycle(self) -> None:
        _build_repo(self.root, skills=["scan-meta-project"])

        # Empty inbox -> list returns 0, creates nothing
        res_empty = _run_cli(["list", "--role", "agent-beta", "--json"], cwd=self.root)
        self.assertEqual(res_empty.returncode, 0, res_empty.stderr)
        self.assertEqual(json.loads(res_empty.stdout), [])
        self._assert_no_handoffs()

        # Send two packets
        r1 = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--skill", "scan-meta-project",
                "--subject", "First packet",
                "--body", "First body content",
                "--json",
            ],
            cwd=self.root,
        )
        self.assertEqual(r1.returncode, 0, r1.stderr)
        p1 = json.loads(r1.stdout)

        r2 = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", "Second packet",
                "--body", "Second body content",
                "--json",
            ],
            cwd=self.root,
        )
        self.assertEqual(r2.returncode, 0, r2.stderr)
        p2 = json.loads(r2.stdout)

        # Human list format
        res_list = _run_cli(["list", "--role", "agent-beta"], cwd=self.root)
        self.assertEqual(res_list.returncode, 0, res_list.stderr)
        lines = [ln for ln in res_list.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 2)
        self.assertIn(
            f"{p1['packet_id']}  handoff  agent-alpha  scan-meta-project  notify_only  First packet",
            lines,
        )
        self.assertIn(
            f"{p2['packet_id']}  handoff  agent-alpha  -  notify_only  Second packet",
            lines,
        )

        # JSON list
        res_list_json = _run_cli(["list", "--role", "agent-beta", "--json"], cwd=self.root)
        self.assertEqual(res_list_json.returncode, 0)
        items = json.loads(res_list_json.stdout)
        self.assertEqual(len(items), 2)
        self.assertEqual({it["packet_id"] for it in items}, {p1["packet_id"], p2["packet_id"]})

        # Read pending packet
        res_read = _run_cli(
            ["read", "--role", "agent-beta", "--packet", p1["packet_id"]],
            cwd=self.root,
        )
        self.assertEqual(res_read.returncode, 0, res_read.stderr)
        self.assertEqual(res_read.stdout.strip(), "First body content")

        # Ack first packet -> moves from inbox/ to delivered/
        res_ack = _run_cli(
            ["ack", "--role", "agent-beta", "--packet", p1["packet_id"]],
            cwd=self.root,
        )
        self.assertEqual(res_ack.returncode, 0, res_ack.stderr)
        self.assertFalse(Path(p1["path"]).exists())
        delivered_p1 = (
            self.root / ".agents" / "handoffs" / "agent-beta" / "delivered" / Path(p1["path"]).name
        )
        self.assertTrue(delivered_p1.is_file())

        # Ack twice -> rc 2
        res_ack_twice = _run_cli(
            ["ack", "--role", "agent-beta", "--packet", p1["packet_id"]],
            cwd=self.root,
        )
        self.assertEqual(res_ack_twice.returncode, 2, res_ack_twice.stderr)
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res_ack_twice.stderr)

        # List without --include-delivered shows only p2; with --include-delivered shows p2 then p1 [delivered]
        res_pending = _run_cli(["list", "--role", "agent-beta"], cwd=self.root)
        self.assertEqual(len(res_pending.stdout.splitlines()), 1)
        self.assertIn(p2["packet_id"], res_pending.stdout)

        res_all = _run_cli(
            ["list", "--role", "agent-beta", "--include-delivered"],
            cwd=self.root,
        )
        all_lines = res_all.stdout.splitlines()
        self.assertEqual(len(all_lines), 2)
        self.assertIn(p2["packet_id"], all_lines[0])
        self.assertNotIn("[delivered]", all_lines[0])
        self.assertIn(p1["packet_id"], all_lines[1])
        self.assertTrue(all_lines[1].endswith("  [delivered]"), all_lines[1])

        # Read unknown packet -> rc 2
        res_unknown = _run_cli(
            ["read", "--role", "agent-beta", "--packet", "h-deadbeef0000"],
            cwd=self.root,
        )
        self.assertEqual(res_unknown.returncode, 2, res_unknown.stderr)
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res_unknown.stderr)


# ---------------------------------------------------------------------------
# 6, 7, 8. serve MCP channel provider through real pipes
# ---------------------------------------------------------------------------
class TestServeChannelProvider(HandoffFixtureTest):
    def _send_packet(
        self,
        subject: str,
        body: str,
        *,
        skill: Optional[str] = None,
        plan_ref: Optional[str] = None,
    ) -> Dict[str, Any]:
        cmd = [
            "send",
            "--from-actor", ACTOR_ALPHA,
            "--to-role", "agent-beta",
            "--subject", subject,
            "--body", body,
            "--json",
        ]
        if skill is not None:
            cmd += ["--skill", skill]
        if plan_ref is not None:
            cmd += ["--plan-ref", plan_ref]
        res = _run_cli(cmd, cwd=self.root)
        self.assertEqual(res.returncode, 0, res.stderr)
        return json.loads(res.stdout)

    def test_6_serve_initialize_polling_order_and_truncation(self) -> None:
        _build_repo(self.root, delegation_level="controlled", skills=["relay-handoff"])
        # Write a packet BEFORE serve starts -> must NOT be pushed before initialized
        p1 = self._send_packet(
            "Pre-existing handoff",
            "Body one",
            skill="relay-handoff",
            plan_ref="plan.md#1",
        )

        client = _ServeClient(self.root, "agent-beta", ACTOR_BETA, poll_ms=40)
        try:
            # 1. initialize
            client.send_json(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-11-25"},
                }
            )
            init_resp = client.recv_json()
            self.assertEqual(init_resp["jsonrpc"], "2.0")
            self.assertEqual(init_resp["id"], 1)
            result = init_resp["result"]
            self.assertEqual(result["protocolVersion"], "2025-11-25")
            self.assertEqual(result["capabilities"]["experimental"]["claude/channel"], {})
            self.assertNotIn(
                "claude/channel/permission",
                result["capabilities"]["experimental"],
            )
            self.assertIn("tools", result["capabilities"])
            self.assertEqual(
                result["serverInfo"],
                {"name": "meta-project-handoff", "version": "1.0.0"},
            )
            instructions = result["instructions"]
            self.assertIsInstance(instructions, str)
            self.assertLessEqual(len(instructions), 800)
            for token in (
                "notifications/claude/channel",
                "notify_only",
                "approved_plan",
                "autonomous",
                "handoff_reply",
            ):
                self.assertIn(token, instructions)

            # Packet present before notifications/initialized MUST NOT be pushed early
            client.expect_quiet(duration=0.25)
            self.assertTrue(Path(p1["path"]).is_file(), "packet must remain in inbox before initialized")

            # 2. notifications/initialized -> triggers polling and delivers p1
            client.send_json({"jsonrpc": "2.0", "method": "notifications/initialized"})
            notif1 = client.recv_json(timeout=3.0)
            self.assertEqual(notif1["jsonrpc"], "2.0")
            self.assertEqual(notif1["method"], "notifications/claude/channel")
            params1 = notif1["params"]
            self.assertTrue(params1["content"].startswith("Pre-existing handoff\n\nBody one"))
            meta1 = params1["meta"]
            self.assertEqual(meta1["packet_id"], p1["packet_id"])
            self.assertEqual(meta1["kind"], "handoff")
            self.assertEqual(meta1["from_role"], "agent-alpha")
            self.assertEqual(meta1["from_actor"], ACTOR_ALPHA)
            self.assertEqual(meta1["skill"], "relay-handoff")
            self.assertEqual(meta1["authority"], "approved_plan")
            self.assertEqual(meta1["to_role"], "agent-beta")
            self.assertEqual(meta1["plan_ref"], "plan.md#1")
            for k, v in meta1.items():
                self.assertIsInstance(v, str, f"meta[{k}] must be a string")

            self._assert_delivered_soon(p1["path"])

            # 3. Second packet written later (no skill, long body > 12000 chars -> truncated)
            time.sleep(0.05)
            p2 = self._send_packet("Second handoff", "Z" * 13000)
            notif2 = client.recv_json(timeout=3.0)
            self.assertEqual(notif2["method"], "notifications/claude/channel")
            self.assertEqual(notif2["params"]["meta"]["packet_id"], p2["packet_id"])
            self.assertNotIn("skill", notif2["params"]["meta"])
            self.assertNotIn("plan_ref", notif2["params"]["meta"])
            content2 = notif2["params"]["content"]
            self.assertTrue(content2.startswith("Second handoff\n\n"))
            self.assertLessEqual(len(content2), 12000)
            self.assertTrue(content2.endswith("... [truncated]"))
            self._assert_delivered_soon(p2["path"])

            rc = client.close()
            self.assertEqual(rc, 0, f"stderr={client.stderr_text}")
            for raw in client.raw_stdout_lines:
                json.loads(raw)
        finally:
            if client.proc.poll() is None:
                client.close()

    def test_7_tools_list_and_tools_call_reply_and_errors(self) -> None:
        _build_repo(self.root)
        p1 = self._send_packet("Audit changes", "Check module X.")

        client = _ServeClient(self.root, "agent-beta", ACTOR_BETA, poll_ms=40)
        try:
            client.send_json({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
            init_resp = client.recv_json()
            self.assertEqual(init_resp["result"]["protocolVersion"], "2025-06-18")

            client.send_json({"jsonrpc": "2.0", "method": "notifications/initialized"})
            notif = client.recv_json(timeout=3.0)
            self.assertEqual(notif["params"]["meta"]["packet_id"], p1["packet_id"])

            # tools/list
            client.send_json({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            tools_resp = client.recv_json()
            tools = tools_resp["result"]["tools"]
            self.assertEqual(len(tools), 1)
            tool = tools[0]
            self.assertEqual(tool["name"], "handoff_reply")
            self.assertLessEqual(len(tool["description"]), 200)
            schema = tool["inputSchema"]
            self.assertEqual(schema["type"], "object")
            self.assertEqual(schema["required"], ["packet_id", "text"])
            self.assertIs(schema["additionalProperties"], False)
            self.assertEqual(
                set(schema["properties"].keys()),
                {"packet_id", "text", "verdict"},
            )
            self.assertEqual(
                schema["properties"]["verdict"]["enum"],
                ["pass", "fail", "info"],
            )

            # tools/call: valid reply
            client.send_json(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "handoff_reply",
                        "arguments": {
                            "packet_id": p1["packet_id"],
                            "text": "All tests green.",
                            "verdict": "pass",
                        },
                    },
                }
            )
            call_resp = client.recv_json()
            call_res = call_resp["result"]
            self.assertIs(call_res["isError"], False)
            self.assertIn("queued for agent-alpha:", call_res["content"][0]["text"])

            alpha_inbox = self.root / ".agents" / "handoffs" / "agent-alpha" / "inbox"
            reply_files = list(alpha_inbox.glob("*.json"))
            self.assertEqual(len(reply_files), 1)
            reply_raw = reply_files[0].read_bytes()
            self.assertNotIn(b"\r", reply_raw)
            reply = json.loads(reply_raw.decode("utf-8"))
            self.assertEqual(reply["kind"], "reply")
            self.assertEqual(reply["in_reply_to"], p1["packet_id"])
            self.assertEqual(
                reply["from"],
                {
                    "role": "agent-beta",
                    "actor_id": ACTOR_BETA,
                    "installation": "cc-main",
                },
            )
            self.assertEqual(reply["to"], {"role": "agent-alpha"})
            self.assertIsNone(reply["skill"])
            self.assertEqual(reply["authority"], "notify_only")
            self.assertEqual(reply["subject"], "Re: Audit changes")
            self.assertEqual(reply["body"], "All tests green.")
            self.assertEqual(reply["facts"], {"verdict": "pass"})

            # tools/call: unknown packet_id -> isError: true
            client.send_json(
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "handoff_reply",
                        "arguments": {
                            "packet_id": "h-000000000000",
                            "text": "No such packet",
                        },
                    },
                }
            )
            err_call = client.recv_json()
            self.assertIs(err_call["result"]["isError"], True)
            self.assertIn("h-000000000000", err_call["result"]["content"][0]["text"])

            # tools/call: unknown tool name -> JSON-RPC error -32602
            client.send_json(
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {"name": "other_tool", "arguments": {}},
                }
            )
            bad_tool = client.recv_json()
            self.assertEqual(bad_tool["error"]["code"], -32602)

            rc = client.close()
            self.assertEqual(rc, 0)
            for raw in client.raw_stdout_lines:
                json.loads(raw)
        finally:
            if client.proc.poll() is None:
                client.close()

    def test_8_unknown_method_malformed_line_ping_and_valid_json_stdout(self) -> None:
        _build_repo(self.root)
        client = _ServeClient(self.root, "agent-beta", ACTOR_BETA, poll_ms=50)
        try:
            # Unknown method with id -> -32601
            client.send_json({"jsonrpc": "2.0", "id": 10, "method": "no/such/method"})
            resp_unknown = client.recv_json()
            self.assertEqual(resp_unknown["id"], 10)
            self.assertEqual(resp_unknown["error"]["code"], -32601)

            # Other notification -> ignored
            client.send_json({"jsonrpc": "2.0", "method": "notifications/cancelled"})

            # Malformed line -> logged to stderr, server continues
            client.send_raw("{this is not valid json")

            # Ping after malformed line -> {}
            client.send_json({"jsonrpc": "2.0", "id": 11, "method": "ping"})
            resp_ping = client.recv_json()
            self.assertEqual(resp_ping, {"jsonrpc": "2.0", "id": 11, "result": {}})

            rc = client.close()
            self.assertEqual(rc, 0)
            self.assertTrue(len(client.raw_stdout_lines) >= 2)
            for raw in client.raw_stdout_lines:
                parsed = json.loads(raw)
                self.assertEqual(parsed.get("jsonrpc"), "2.0")
            self.assertTrue(
                len(client.stderr_text.strip()) > 0,
                "malformed line should be logged to stderr",
            )
        finally:
            if client.proc.poll() is None:
                client.close()


# ---------------------------------------------------------------------------
# 9. doctor
# ---------------------------------------------------------------------------
class TestDoctor(HandoffFixtureTest):
    def test_9a_doctor_enabled_runs_self_test_and_creates_no_repo_files(self) -> None:
        _build_repo(self.root, handoff_relay="enabled")
        res = _run_cli(
            ["doctor", "--from-actor", ACTOR_ALPHA],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn("enabled", res.stdout)
        self.assertIn("registry", res.stdout)
        self.assertIn("agent-alpha", res.stdout)
        self.assertIn("scripts/handoff_channel.py", res.stdout)
        self.assertIn("--channels", res.stdout)
        self.assertIn("--dangerously-load-development-channels", res.stdout)
        self.assertIn("research preview", res.stdout.lower())
        self.assertIn("[OK] protocol self-test passed", res.stdout)
        self._assert_no_handoffs()
        self.assertFalse((self.root / ".agents" / "handoffs").exists())

    def test_9b_doctor_disabled_and_absent_exits_0_and_creates_no_files(self) -> None:
        for relay_val, expected_src in (("disabled", "registry"), (_ABSENT, "default")):
            sub_root = Path(tempfile.mkdtemp(prefix="handoff_doc_")).resolve()
            try:
                _build_repo(sub_root, handoff_relay=relay_val)
                res = _run_cli(
                    ["doctor", "--from-actor", ACTOR_ALPHA],
                    cwd=sub_root,
                )
                self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
                self.assertIn("disabled", res.stdout)
                self.assertIn(expected_src, res.stdout)
                self.assertFalse((sub_root / ".agents" / "handoffs").exists())
            finally:
                shutil.rmtree(sub_root, ignore_errors=True)


# ---------------------------------------------------------------------------
# 10. Delivery order (dispatcher hardening, 2026-12-01): at-least-once
# ---------------------------------------------------------------------------
class TestDeliveryOrderHardening(HandoffFixtureTest):
    """A packet is sent before it is marked delivered. A crash in between
    re-sends it on the next start (the receiver de-duplicates by packet_id);
    the reverse order could lose a packet silently."""

    def _pending_packet_for_beta(self) -> Path:
        _build_repo(self.root, handoff_relay="enabled")
        res = _run_cli(
            [
                "send", "--from-actor", ACTOR_ALPHA, "--to-role", "agent-beta",
                "--subject", "Review step 7", "--body", "Facts attached.",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        inbox = self.root / ".agents" / "handoffs" / "agent-beta" / "inbox"
        files = sorted(inbox.glob("*.json"))
        self.assertEqual(len(files), 1)
        return files[0]

    def _server(self, out_stream: Any) -> Any:
        from scripts import handoff_channel

        registry = json.loads((self.root / REGISTRY_REL).read_text(encoding="utf-8"))
        return handoff_channel.ChannelServer(
            self.root, "agent-beta", ACTOR_BETA, "cc-main", registry,
            io.StringIO(), out_stream, io.StringIO(), poll_ms=50,
        )

    def test_packet_is_still_pending_at_the_moment_it_is_sent(self) -> None:
        packet_path = self._pending_packet_for_beta()
        seen: List[bool] = []

        class RecordingOut:
            def write(self, data: str) -> int:
                seen.append(packet_path.exists())
                return len(data)

            def flush(self) -> None:
                pass

        self._server(RecordingOut())._deliver_pending()
        self.assertEqual(seen, [True], "the notification must be written while the packet is still pending")
        self.assertFalse(packet_path.exists())
        self.assertEqual(len(list((packet_path.parent.parent / "delivered").glob("*.json"))), 1)

    def test_send_failure_leaves_the_packet_pending(self) -> None:
        packet_path = self._pending_packet_for_beta()

        class BrokenOut:
            def write(self, data: str) -> int:
                raise OSError("broken pipe")

            def flush(self) -> None:
                pass

        server = self._server(BrokenOut())
        server._deliver_pending()
        self.assertTrue(packet_path.exists(), "a packet that was never sent must stay pending")
        self.assertEqual(
            list((packet_path.parent.parent / "delivered").glob("*.json")),
            [],
            "nothing may be marked delivered when the send failed",
        )
        self.assertTrue(server._stop_event.is_set(), "the poller must stop instead of spinning")


# ---------------------------------------------------------------------------
# 11. Antigravity native carrier (lane N1, Assignment 8): the antigravity-agentapi
#     sender provider and the push helper. No live Antigravity call, no network:
#     the carrier is a fake agentapi the test writes onto PATH — agentapi.bat
#     (CRLF batch) on Windows, a file named exactly agentapi (LF only,
#     #!/bin/sh first line, mode 0755) on POSIX, one neutral spec behind both.
#     The CSRF token is a sentinel the helper must never read, print or log.
# ---------------------------------------------------------------------------
AG_PROJECT = "acme/app"
AG_INSTALL = "ag-main"
AG_ACTOR_ALPHA = f"{AG_PROJECT}::antigravity::ag-main::agent-alpha"
AG_ACTOR_BETA = f"{AG_PROJECT}::antigravity::ag-main::agent-beta"
AG_ACTOR_DISPATCHER = f"{AG_PROJECT}::antigravity::ag-main::agent-intake-dispatcher"
AG_TOKEN_SENTINEL = "SENTINEL-CSRF-DO-NOT-LEAK-9f3a"
AG_CONV_NEW = "conv-new-42"
AG_CONV_EXISTING = "conv-existing-7"
AG_LS_ADDRESS = "127.0.0.1:9"

AG_NEW_ANSWER = json.dumps(
    {"response": {"newConversation": {"prompt": "x", "conversationId": AG_CONV_NEW}}}
)
AG_SEND_ANSWER = json.dumps(
    {"response": {"sendMessage": {"recipientId": AG_CONV_EXISTING, "content": "x"}}}
)
# The characters cmd.exe interprets through the batch wrapper (design 10.3).
AG_REFUSED_CHARS = ["&", "|", "<", ">", "^", "%", "!", '"', "(", ")"]


def _ag_actor(role_id: str, harness: str = "antigravity") -> str:
    return f"{AG_PROJECT}::{harness}::{AG_INSTALL}::{role_id}"


def _ag_profile_text(role_id: str, actor_id: str, harness: str = "antigravity") -> str:
    return (
        "---\n"
        f'name: "{role_id}"\n'
        f'role_id: "{role_id}"\n'
        f'harness_id: "{harness}"\n'
        f'installation_id: "{AG_INSTALL}"\n'
        f'actor_id: "{actor_id}"\n'
        "---\n"
        f"# Agent Role Passport: {role_id}\n"
    )


def _ag_registry(*, harness: str = "antigravity", binding: str = "orchestrator-hosted") -> Dict[str, Any]:
    inst: Dict[str, Any] = {"harness_id": harness, "status": "active"}
    if binding is not None:
        inst["orchestration"] = {
            "native_orchestrator": binding == "orchestrator-hosted",
            "dispatcher_binding": binding,
            "interaction_mode": "route",
        }
    return {
        "schema_version": "1.1.0",
        "project_id": AG_PROJECT,
        "installations": {AG_INSTALL: inst},
        "roles": {
            "agent-alpha": {
                "bindings": {
                    AG_INSTALL: {
                        "actor_id": _ag_actor("agent-alpha", harness),
                        "status": "active",
                        "profile_path": PROFILE_ALPHA,
                    }
                }
            },
            "agent-beta": {
                "bindings": {
                    AG_INSTALL: {
                        "actor_id": _ag_actor("agent-beta", harness),
                        "status": "active",
                        "profile_path": PROFILE_BETA,
                    }
                }
            },
            "agent-intake-dispatcher": {
                "bindings": {
                    AG_INSTALL: {
                        "actor_id": _ag_actor("agent-intake-dispatcher", harness),
                        "status": "active",
                        "profile_path": PROFILE_DISPATCHER,
                    }
                }
            },
        },
        "scenario": {
            "profile": "active_development",
            "delegation_level": "controlled",
            "handoff_relay": "enabled",
        },
    }


def _build_ag_repo(root: Path, *, harness: str = "antigravity", binding: str = "orchestrator-hosted") -> None:
    _write_text(root / REGISTRY_REL, json.dumps(_ag_registry(harness=harness, binding=binding), indent=2) + "\n")
    _write_text(root / PROFILE_ALPHA, _ag_profile_text("agent-alpha", _ag_actor("agent-alpha", harness), harness))
    _write_text(root / PROFILE_BETA, _ag_profile_text("agent-beta", _ag_actor("agent-beta", harness), harness))
    _write_text(root / PROFILE_DISPATCHER, _ag_profile_text("agent-intake-dispatcher", _ag_actor("agent-intake-dispatcher", harness), harness))
    _write_text(root / BOUNDARIES_REL, "# Boundaries\n\n## Green Zone\n- `scripts/**`\n")


def _ag_spec(
    stdout: Optional[List[str]] = None,
    stderr: Optional[List[str]] = None,
    exit_code: int = 0,
    sleep: int = 0,
    args_log: Optional[Path] = None,
) -> Dict[str, Any]:
    """The platform-neutral description of the fake agentapi: what to print
    on stdout, what on stderr, the exit code, a sleep. The two translators
    below render it in each script language; no test passes script syntax of
    its own to the fixture."""
    return {
        "stdout": list(stdout or ()),
        "stderr": list(stderr or ()),
        "exit_code": exit_code,
        "sleep": sleep,
        "args_log": str(args_log) if args_log is not None else None,
    }


def _ag_batch_body(spec: Dict[str, Any]) -> str:
    """The cmd.exe batch body (Windows) of one spec: CRLF, @echo off first,
    the sleep as a ping, the stdout lines as echo, the stderr lines through
    1>&2, the exit code through exit /b — the bytes the fixture wrote before
    the N1 follow-up lane, shape for shape."""
    lines = ["@echo off"]
    if spec.get("args_log"):
        lines.append(f'echo %*>>"{spec["args_log"]}"')
    if spec.get("sleep"):
        lines.append(f"ping -n {int(spec['sleep'])} 127.0.0.1 > nul")
    for line in spec.get("stdout", ()):
        lines.append("echo " + line)
    for line in spec.get("stderr", ()):
        lines.append("echo " + line + " 1>&2")
    if spec.get("exit_code"):
        lines.append(f"exit /b {int(spec['exit_code'])}")
    return "".join(line + "\r\n" for line in lines)


def _ag_sh_body(spec: Dict[str, Any]) -> str:
    """The /bin/sh body (POSIX) of one spec: LF only, the shebang first,
    printf '%s\\n' as the printer (the /bin/sh may interpret echo escapes),
    single quotes escaped, no cmd syntax anywhere. The sleep is terminal:
    `exec sleep` replaces the script process, so the carrier's timeout kill
    reaches the sleeper itself and no orphan child is left behind (the
    design note of the packet) — the lines after it are unreachable by
    design: the only sleeping spec is the hanging CLI, whose answer must
    never arrive."""
    lines = ["#!/bin/sh"]
    if spec.get("args_log"):
        quoted_log = str(spec["args_log"]).replace("'", "'\\''")
        lines.append(f"printf '%s ' \"$@\" >> '{quoted_log}'; printf '\\n' >> '{quoted_log}'")
    if spec.get("sleep"):
        lines.append(f"exec sleep {int(spec['sleep'])}")
        return "\n".join(lines) + "\n"
    for line in spec.get("stdout", ()):
        lines.append("printf '%s\\n' '" + line.replace("'", "'\\''") + "'")
    for line in spec.get("stderr", ()):
        lines.append("printf '%s\\n' '" + line.replace("'", "'\\''") + "' >&2")
    if spec.get("exit_code"):
        lines.append(f"exit {int(spec['exit_code'])}")
    return "\n".join(lines) + "\n"


def _fake_ag_dir(base: Path, spec: Dict[str, Any], *, platform_name: Optional[str] = None) -> Path:
    """Write the purpose-built fake agentapi for one neutral spec under
    base/fakebin and return that directory; the carrier resolves it through
    shutil.which("agentapi"). The target platform is an explicit argument
    (the default the real one): Windows gets agentapi.bat (CRLF batch, as
    before); POSIX gets a file named exactly agentapi — LF only, #!/bin/sh
    first line, mode 0o755 — because which() on POSIX needs an executable
    of exactly that name; PATHEXT is a Windows habit."""
    d = base / "fakebin"
    d.mkdir(parents=True, exist_ok=True)
    if platform_name is None:
        platform_name = "windows" if sys.platform == "win32" else "posix"
    if platform_name == "windows":
        (d / "agentapi.bat").write_bytes(_ag_batch_body(spec).encode("utf-8"))
    elif platform_name == "posix":
        script = d / "agentapi"
        script.write_bytes(_ag_sh_body(spec).encode("utf-8"))
        os.chmod(script, 0o755)
    else:
        raise ValueError(f"unknown fake-agentapi platform: {platform_name}")
    return d


def _ag_env(
    fake_dir: Optional[Path] = None,
    *,
    ls: bool = True,
    ls_address: Optional[str] = None,
    token: Optional[str] = AG_TOKEN_SENTINEL,
    path_override: Optional[str] = None,
    conversation_id: Optional[str] = None,
    project_id: Optional[str] = None,
) -> Dict[str, str]:
    env: Dict[str, str] = {}
    if ls_address is not None:
        env["ANTIGRAVITY_LS_ADDRESS"] = ls_address
    elif ls:
        env["ANTIGRAVITY_LS_ADDRESS"] = AG_LS_ADDRESS
    if token is not None:
        env["ANTIGRAVITY_CSRF_TOKEN"] = token
    if conversation_id is not None:
        env["ANTIGRAVITY_CONVERSATION_ID"] = conversation_id
    if project_id is not None:
        env["ANTIGRAVITY_PROJECT_ID"] = project_id
    if path_override is not None:
        env["PATH"] = path_override
    elif fake_dir is not None:
        env["PATH"] = str(fake_dir) + os.pathsep + os.environ["PATH"]
    return env


class TestAntigravityFakeFixture(unittest.TestCase):
    """The fixture contract (lane N1 follow-up, packet h-a1b885709fdb): the
    fake agentapi is platform-aware from one neutral spec. The POSIX artifact
    can be requested and asserted on any host — the name, the shebang, the
    LF-only bytes and the exec-bit call — and the two translators are pure
    functions of the spec with their own tests. These run on Windows too:
    the artifact is asked for explicitly, never assumed from the host."""

    def test_the_posix_artifact_is_named_agentapi_with_a_shebang_and_lf_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _fake_ag_dir(Path(tmp), _ag_spec(stdout=["x"]), platform_name="posix")
            script = d / "agentapi"
            self.assertTrue(script.exists(), "POSIX: a file named exactly agentapi")
            self.assertFalse((d / "agentapi.bat").exists(), "POSIX: no batch file beside it")
            raw = script.read_bytes()
            self.assertNotIn(b"\r", raw, "POSIX: LF-only bytes, no carriage return anywhere")
            self.assertTrue(raw.startswith(b"#!/bin/sh\n"), "POSIX: the shebang is the first line")

    def test_the_posix_artifact_carries_the_exec_bit_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            from unittest import mock

            with mock.patch("os.chmod") as chmod:
                _fake_ag_dir(Path(tmp), _ag_spec(stdout=["x"]), platform_name="posix")
            calls = [c for c in chmod.call_args_list if c.args]
            self.assertTrue(calls, "the exec bit is set through an os.chmod call")
            self.assertIn(0o755, [c.args[1] for c in calls], "the mode is 0o755")
            self.assertTrue(
                all(str(c.args[0]).replace("\\", "/").endswith("/agentapi") for c in calls),
                "the chmod targets the agentapi file, not a batch",
            )

    def test_the_translators_render_one_plain_spec_in_both_script_languages(self):
        spec = _ag_spec(stdout=['say "hi"'], stderr=["warn"], exit_code=1)
        batch = _ag_batch_body(spec)
        sh = _ag_sh_body(spec)
        # Windows: the CRLF batch as today — @echo off first, the lines in
        # order, the stderr through 1>&2, the exit through exit /b.
        self.assertTrue(batch.startswith("@echo off\r\n"))
        self.assertNotIn("\n", batch.replace("\r\n", ""), "every LF belongs to a CRLF")
        self.assertIn('echo say "hi"\r\n', batch)
        self.assertIn("echo warn 1>&2\r\n", batch)
        self.assertIn("exit /b 1\r\n", batch)
        self.assertNotIn("ping -n", batch, "no sleep in the spec, no ping")
        # POSIX: the shebang, LF only, printf as the printer, no cmd syntax.
        self.assertTrue(sh.startswith("#!/bin/sh\n"))
        self.assertNotIn("\r", sh, "the POSIX body is LF-only")
        for cmd_syntax in ("@echo off", "exit /b", "ping -n", "> nul", "1>&2"):
            self.assertNotIn(cmd_syntax, sh, f"the POSIX branch carries no {cmd_syntax}")
        self.assertIn("printf '%s\\n' 'say \"hi\"'\n", sh)
        self.assertIn("printf '%s\\n' 'warn' >&2\n", sh)
        self.assertIn("exit 1\n", sh)

    def test_the_sleep_spec_shapes_the_posix_kill_to_reach_the_sleeper(self):
        spec = _ag_spec(stdout=[AG_NEW_ANSWER], sleep=6)
        batch = _ag_batch_body(spec)
        sh = _ag_sh_body(spec)
        # Windows: the ping first, the answer after — as today.
        body_lines = batch.split("\r\n")
        self.assertEqual(body_lines[0], "@echo off")
        self.assertEqual(body_lines[1], "ping -n 6 127.0.0.1 > nul")
        self.assertTrue(body_lines[2].startswith("echo "), "the answer follows the sleep")
        # POSIX: exec sleep is terminal — the script process IS the sleeper,
        # so the carrier's timeout kill reaches it and no orphan child is
        # left behind (the design note of the packet). The answer lines are
        # unreachable by design: the only sleeping spec is the hanging CLI,
        # whose answer must never arrive.
        self.assertEqual(sh, "#!/bin/sh\nexec sleep 6\n")

    def test_the_default_platform_is_the_real_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _fake_ag_dir(Path(tmp), _ag_spec(stdout=["x"]))
            expected = "agentapi.bat" if sys.platform == "win32" else "agentapi"
            self.assertTrue((d / expected).exists(), f"the default writes {expected} on this host")
            self.assertFalse((d / ("agentapi" if expected == "agentapi.bat" else "agentapi.bat")).exists())


class AntigravityFixture(HandoffFixtureTest):
    """Shared setup for the antigravity-agentapi tests."""

    def setUp(self) -> None:
        super().setUp()
        _build_ag_repo(self.root)

    def send_packet(
        self,
        subject: str = "Review the seam",
        body: str = "Facts attached.",
        actor: Optional[str] = None,
    ) -> str:
        res = _run_cli(
            [
                "send", "--from-actor", actor or AG_ACTOR_ALPHA, "--to-role", "agent-beta",
                "--subject", subject, "--body", body, "--json",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 0, f"send failed: {res.stderr}")
        inbox = self.root / ".agents" / "handoffs" / "agent-beta" / "inbox"
        files = sorted(inbox.glob("*.json"))
        self.assertEqual(len(files), 1)
        return json.loads(files[0].read_text(encoding="utf-8"))["packet_id"]

    def inbox_count(self) -> int:
        inbox = self.root / ".agents" / "handoffs" / "agent-beta" / "inbox"
        return len(list(inbox.glob("*.json"))) if inbox.is_dir() else 0


class TestAntigravityProviderPrecondition(AntigravityFixture):
    def test_delivered_via_antigravity_agentapi_accepted_on_a_hosted_ag_installation(self) -> None:
        packet_id = self.send_packet()
        res = _run_cli(
            [
                "delivered", "--from-actor", AG_ACTOR_ALPHA, "--role", "agent-beta",
                "--packet", packet_id, "--via", "antigravity-agentapi",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn("antigravity-agentapi", res.stdout)
        delivered = self.root / ".agents" / "handoffs" / "agent-beta" / "delivered"
        self.assertEqual(len(list(delivered.glob("*.json"))), 1)
        self.assertEqual(self.inbox_count(), 0)

    def test_delivered_via_antigravity_agentapi_refused_on_a_standalone_binding(self) -> None:
        _build_ag_repo(self.root, binding="standalone")
        packet_id = self.send_packet()
        res = _run_cli(
            [
                "delivered", "--from-actor", AG_ACTOR_ALPHA, "--role", "agent-beta",
                "--packet", packet_id, "--via", "antigravity-agentapi",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("orchestrator-hosted", res.stderr)
        self.assertEqual(self.inbox_count(), 1, "a refused delivery moves nothing")

    def test_delivered_via_antigravity_agentapi_refused_off_the_antigravity_harness(self) -> None:
        _build_ag_repo(self.root, harness="zcode")
        zcode_alpha = _ag_actor("agent-alpha", "zcode")
        packet_id = self.send_packet(actor=zcode_alpha)
        res = _run_cli(
            [
                "delivered", "--from-actor", zcode_alpha, "--role", "agent-beta",
                "--packet", packet_id, "--via", "antigravity-agentapi",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("harness", res.stderr, "the refusal names the harness precondition")
        self.assertIn("antigravity", res.stderr)
        self.assertEqual(self.inbox_count(), 1, "a refused delivery moves nothing")

    def test_delivered_via_an_unknown_provider_is_still_refused(self) -> None:
        packet_id = self.send_packet()
        res = _run_cli(
            [
                "delivered", "--from-actor", AG_ACTOR_ALPHA, "--role", "agent-beta",
                "--packet", packet_id, "--via", "not-a-provider",
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("unsupported delivery provider", res.stderr)


class TestAntigravityPushContract(AntigravityFixture):
    def test_new_conversation_path_prints_the_id_and_leaves_the_packet_pending(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn(AG_CONV_NEW, res.stdout)
        self.assertEqual(self.inbox_count(), 1, "push does not move the packet")

    def test_send_message_path_prints_the_target_id(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_SEND_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--conversation", AG_CONV_EXISTING,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn(AG_CONV_EXISTING, res.stdout)

    def test_json_output_carries_the_conversation_id_and_response(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--json",
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        payload = json.loads(res.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["conversation_id"], AG_CONV_NEW)
        self.assertIn("newConversation", json.dumps(payload["response"]))

    def test_doorbell_text_is_the_pointer_plus_subject_and_names_the_role(self) -> None:
        from scripts import handoff_channel

        packet = {
            "packet_id": "h-abc123def456",
            "subject": "Review the seam",
            "body": "A long body that must not travel by default.",
            "from": {"role": "agent-intake-dispatcher", "actor_id": "x::antigravity::ag-main::agent-intake-dispatcher"},
            "to": {"role": "agent-beta"},
            "authority": "approved_plan",
        }
        first = handoff_channel._ag_message_text(packet, first=True, full_body=False)
        self.assertIn("h-abc123def456", first)
        self.assertIn("agent-beta", first)
        self.assertIn("Review the seam", first)
        self.assertIn("AGENTS.md", first, "the first message names the files the role activates from")
        self.assertIn(".agents/project_knowledge", first)
        self.assertIn("handoff_channel.py read", first, "the pointer names the read command")
        self.assertNotIn("A long body", first, "the doorbell never carries the body")

        resumed = handoff_channel._ag_message_text(packet, first=False, full_body=False)
        self.assertIn("Review the seam", resumed)
        self.assertNotIn("AGENTS.md", resumed, "a resumed conversation is not re-activated")

        whole = handoff_channel._ag_message_text(packet, first=False, full_body=True)
        self.assertIn("A long body", whole)


class TestAntigravityPushFailClosed(AntigravityFixture):
    def test_missing_cli_is_refused(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        bare = Path(self.temp_dir) / "barebin"
        bare.mkdir(parents=True, exist_ok=True)
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(path_override=str(bare)),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("agentapi", res.stderr)
        self.assertEqual(self.inbox_count(), 1)

    def test_absent_ls_address_is_refused_before_any_call(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake, ls=False),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("ANTIGRAVITY_LS_ADDRESS", res.stderr)

    def test_nonzero_exit_relays_the_raw_error_without_the_token(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(
            Path(self.temp_dir),
            _ag_spec(stderr=['{"error": "fake agentapi failure"}'], exit_code=1),
        )
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("fake agentapi failure", res.stderr)
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr)
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stdout)

    def test_garbage_answer_is_refused(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=["this is not json"]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("JSON", res.stderr, "the refusal names the unparseable answer")
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr + res.stdout)

    def test_empty_conversation_id_is_refused(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(
            Path(self.temp_dir),
            _ag_spec(stdout=['{"response":{"newConversation":{"conversationId":""}}}']),
        )
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("conversationId", res.stderr, "the refusal names the empty id")
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr + res.stdout)

    def test_over_limit_full_body_is_refused_never_truncated(self) -> None:
        packet_id = self.send_packet(body="a" * 8001, actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--full-body",
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("8000", res.stderr, "the refusal names the limit")
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr + res.stdout)

    def test_a_hanging_cli_is_bounded_by_the_timeout(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(
            Path(self.temp_dir),
            _ag_spec(stdout=[AG_NEW_ANSWER], sleep=6),
        )
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--timeout-seconds", "1",
            ],
            cwd=self.root,
            env=_ag_env(fake),
            timeout=30.0,
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("timeout", res.stderr.lower(), "the refusal names the timeout")
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr + res.stdout)


class TestAntigravityPushAdversarial(AntigravityFixture):
    def test_each_cmd_metacharacter_in_the_subject_is_refused(self) -> None:
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        inbox = self.root / ".agents" / "handoffs" / "agent-beta" / "inbox"
        for char in AG_REFUSED_CHARS:
            with self.subTest(char=char):
                for stale in inbox.glob("*.json"):
                    stale.unlink()
                packet_id = self.send_packet(subject=f"Review the {char} seam", actor=AG_ACTOR_DISPATCHER)
                res = _run_cli(
                    [
                        "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                        "--packet", packet_id,
                    ],
                    cwd=self.root,
                    env=_ag_env(fake),
                )
                self.assertEqual(res.returncode, 2, f"char {char!r} must be refused")
                self.assertIn(char, res.stderr, f"the refusal names {char!r}")
                self.assertEqual(self.inbox_count(), 1, "a refusal moves nothing")

    def test_a_newline_in_the_full_body_is_refused(self) -> None:
        packet_id = self.send_packet(body="line one\nline two", actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--full-body",
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("newline", res.stderr, "the refusal names the line break")

    def test_a_cyrillic_subject_is_not_refused(self) -> None:
        packet_id = self.send_packet(subject="Проверить шов C11", actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 0, f"a Cyrillic subject is not a metacharacter: {res.stderr}")
        self.assertIn(AG_CONV_NEW, res.stdout)

    def test_the_token_never_appears_in_any_output_on_the_success_path(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stdout)
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr)
        for path in self.root.rglob("*"):
            if path.is_file():
                try:
                    self.assertNotIn(AG_TOKEN_SENTINEL, path.read_text(encoding="utf-8", errors="replace"))
                except (OSError, UnicodeDecodeError):
                    pass


class TestDoctorAntigravityProvider(AntigravityFixture):
    def test_doctor_names_the_antigravity_provider_with_its_preconditions(self) -> None:
        res = _run_cli(["doctor", "--from-actor", AG_ACTOR_ALPHA], cwd=self.root)
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn("antigravity-agentapi", res.stdout)
        self.assertIn("ANTIGRAVITY_LS_ADDRESS", res.stdout)

    def test_doctor_keeps_the_zcode_line_on_a_hosted_zcode_installation(self) -> None:
        _build_ag_repo(self.root, harness="zcode")
        res = _run_cli(["doctor", "--from-actor", _ag_actor("agent-alpha", "zcode")], cwd=self.root)
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn("zcode-session", res.stdout)
        self.assertNotIn("antigravity-agentapi", res.stdout)


class TestAntigravityPushMonopolyGate(AntigravityFixture):
    """Assignment 9, Lane F2: push enforces antigravity-agentapi provider
    preconditions and dispatcher monopoly (both --from-actor and recorded
    ANTIGRAVITY_CONVERSATION_ID impersonation in route mode)."""

    DISP_CONV = "11111111-1111-4111-8111-111111111111"
    ALPHA_CONV = "22222222-2222-4222-8222-222222222222"
    BOOTSTRAP_CONV = "33333333-3333-4333-8333-333333333333"

    def _write_manage_launch(self) -> None:
        report_dir = self.root / ".agents" / "reports" / AG_INSTALL / "manage"
        report_dir.mkdir(parents=True, exist_ok=True)
        report = {
            "schema_version": "1.0.0",
            "report_type": "manage",
            "project_id": AG_PROJECT,
            "installation_id": AG_INSTALL,
            "harness_id": "antigravity",
            "actor_id": AG_ACTOR_DISPATCHER,
            "run_id": "manage-f2-1",
            "init_run_id": "init-f2-1",
            "created_at": "2026-12-16T07:08:18Z",
            "status": "completed",
            "git_state": {"is_clean": True, "commit_sha": "unknown", "branch": "dev"},
            "scenario": {},
            "roles": {
                "preserved": ["agent-intake-dispatcher", "agent-alpha", "agent-beta"],
                "created": [],
                "adapted": [],
                "archived": [],
            },
            "bindings": {
                "agent-intake-dispatcher": {AG_INSTALL: {"status": "active"}},
                "agent-alpha": {AG_INSTALL: {"status": "active"}},
                "agent-beta": {AG_INSTALL: {"status": "active"}},
            },
            "launch": {
                "binding": "orchestrator-hosted",
                "interaction_mode": "route",
                "models": {
                    "agent-intake-dispatcher": "antigravity/default",
                    "agent-alpha": "antigravity/default",
                },
                "roles": {
                    "agent-intake-dispatcher": {
                        "session_id": self.DISP_CONV,
                        "model": "antigravity/default",
                        "activation": "verified",
                        "attempts": 1,
                        "detail": f"ACTIVATED | {AG_ACTOR_DISPATCHER}",
                    },
                    "agent-alpha": {
                        "session_id": self.ALPHA_CONV,
                        "model": "antigravity/default",
                        "activation": "verified",
                        "attempts": 1,
                        "detail": f"ACTIVATED | {AG_ACTOR_ALPHA}",
                    },
                },
            },
        }
        _write_text(report_dir / "manage-f2-1.json", json.dumps(report, indent=2) + "\n")

    def test_non_dispatcher_actor_is_refused(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_ALPHA)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_ALPHA, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 2, f"non-dispatcher push must fail closed: {res.stdout}")
        self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)
        self.assertIn("agent-intake-dispatcher", res.stderr)

    def test_non_hosted_and_non_antigravity_installations_are_refused(self) -> None:
        _build_ag_repo(self.root, binding="standalone")
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("orchestrator-hosted", res.stderr)

        _build_ag_repo(self.root, harness="zcode", binding="orchestrator-hosted")
        zcode_disp = _ag_actor("agent-intake-dispatcher", "zcode")
        inbox = self.root / ".agents" / "handoffs" / "agent-beta" / "inbox"
        for stale in inbox.glob("*.json"):
            stale.unlink()
        packet_id2 = self.send_packet(actor=zcode_disp)
        res2 = _run_cli(
            [
                "push", "--from-actor", zcode_disp, "--role", "agent-beta",
                "--packet", packet_id2,
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res2.returncode, 2)
        self.assertIn("antigravity", res2.stderr)

    def test_recorded_non_dispatcher_chat_impersonating_dispatcher_is_refused(self) -> None:
        self._write_manage_launch()
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id,
            ],
            cwd=self.root,
            env=_ag_env(fake, conversation_id=self.ALPHA_CONV),
        )
        self.assertEqual(res.returncode, 2, f"recorded role chat impersonation must fail closed: {res.stdout}")
        self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)

    def test_recorded_dispatcher_and_unrecorded_bootstrap_chat_are_admitted(self) -> None:
        self._write_manage_launch()
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        for conv_id in (self.DISP_CONV, self.BOOTSTRAP_CONV):
            with self.subTest(conv_id=conv_id):
                inbox = self.root / ".agents" / "handoffs" / "agent-beta" / "inbox"
                for stale in inbox.glob("*.json"):
                    stale.unlink()
                packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
                res = _run_cli(
                    [
                        "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                        "--packet", packet_id,
                    ],
                    cwd=self.root,
                    env=_ag_env(fake, conversation_id=conv_id),
                )
                self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
                self.assertIn(AG_CONV_NEW, res.stdout)


class TestAntigravityPushTitleModelAndReadOut(AntigravityFixture):
    """Assignment 10, Lane H1: push --title/--model and read --path-only/--out."""

    def test_push_new_conversation_passes_title_and_model_before_prompt(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        args_log = Path(self.temp_dir) / "args_new.log"
        fake = _fake_ag_dir(
            Path(self.temp_dir),
            _ag_spec(stdout=[AG_NEW_ANSWER], args_log=args_log),
        )
        res = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--title", "Agent Beta", "--model", "flash",
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        recorded = args_log.read_text(encoding="utf-8")
        self.assertIn("new-conversation", recorded)
        self.assertIn("--model=flash", recorded)
        self.assertIn("--title=Agent Beta", recorded)
        self.assertLess(recorded.index("--model=flash"), recorded.index("[meta-project handoff]"))
        self.assertLess(recorded.index("--title=Agent Beta"), recorded.index("[meta-project handoff]"))

    def test_push_send_message_passes_title_and_refuses_model(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        args_log = Path(self.temp_dir) / "args_send.log"
        fake = _fake_ag_dir(
            Path(self.temp_dir),
            _ag_spec(stdout=[AG_SEND_ANSWER], args_log=args_log),
        )
        res_ok = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--conversation", AG_CONV_EXISTING,
                "--title", "Agent Beta",
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res_ok.returncode, 0, f"stderr={res_ok.stderr}")
        recorded = args_log.read_text(encoding="utf-8")
        self.assertIn("send-message", recorded)
        self.assertIn("--title=Agent Beta", recorded)
        self.assertLess(recorded.index("--title=Agent Beta"), recorded.index(AG_CONV_EXISTING))

        res_bad = _run_cli(
            [
                "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                "--packet", packet_id, "--conversation", AG_CONV_EXISTING,
                "--model", "flash",
            ],
            cwd=self.root,
            env=_ag_env(fake),
        )
        self.assertEqual(res_bad.returncode, 2)
        self.assertIn("HANDOFF_RELAY_REFUSED", res_bad.stderr)
        self.assertIn("--model", res_bad.stderr)

    def test_push_refuses_metacharacters_and_empty_in_title_and_model(self) -> None:
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER)
        fake = _fake_ag_dir(Path(self.temp_dir), _ag_spec(stdout=[AG_NEW_ANSWER]))
        for flag, bad_val in [
            ("--title", "bad&title"),
            ("--title", "line1\nline2"),
            ("--title", "   "),
            ("--model", "bad|model"),
            ("--model", "   "),
        ]:
            with self.subTest(flag=flag, val=bad_val):
                res = _run_cli(
                    [
                        "push", "--from-actor", AG_ACTOR_DISPATCHER, "--role", "agent-beta",
                        "--packet", packet_id, flag, bad_val,
                    ],
                    cwd=self.root,
                    env=_ag_env(fake),
                )
                self.assertEqual(res.returncode, 2, f"{flag}={bad_val!r} must fail closed")
                self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)

    def test_read_path_only_and_out_atomic_lf(self) -> None:
        long_body = "Header\n" + ("Line of large packet content.\n" * 400)
        packet_id = self.send_packet(actor=AG_ACTOR_DISPATCHER, body=long_body)

        res_path = _run_cli(
            ["read", "--role", "agent-beta", "--packet", packet_id, "--path-only"],
            cwd=self.root,
        )
        self.assertEqual(res_path.returncode, 0, f"stderr={res_path.stderr}")
        printed = Path(res_path.stdout.strip())
        self.assertTrue(printed.is_absolute())
        self.assertTrue(printed.is_file())
        self.assertEqual(json.loads(printed.read_text(encoding="utf-8"))["packet_id"], packet_id)

        out_body = self.root / ".agents" / "handoffs" / "agent-beta" / "read_body.md"
        res_out = _run_cli(
            ["read", "--role", "agent-beta", "--packet", packet_id, "--out", str(out_body)],
            cwd=self.root,
        )
        self.assertEqual(res_out.returncode, 0, f"stderr={res_out.stderr}")
        raw_bytes = out_body.read_bytes()
        self.assertNotIn(b"\r\n", raw_bytes)
        self.assertEqual(raw_bytes.decode("utf-8"), long_body)

        out_json = Path(self.temp_dir) / "packet.json"
        res_out_json = _run_cli(
            ["read", "--role", "agent-beta", "--packet", packet_id, "--json", "--out", str(out_json)],
            cwd=self.root,
        )
        self.assertEqual(res_out_json.returncode, 0, f"stderr={res_out_json.stderr}")
        self.assertNotIn(b"\r\n", out_json.read_bytes())
        self.assertEqual(json.loads(out_json.read_text(encoding="utf-8"))["body"], long_body)

        res_conflict = _run_cli(
            [
                "read", "--role", "agent-beta", "--packet", packet_id,
                "--path-only", "--out", str(out_body),
            ],
            cwd=self.root,
        )
        self.assertEqual(res_conflict.returncode, 2)
        self.assertIn("HANDOFF_RELAY_REFUSED", res_conflict.stderr)


class _LoopbackRecorder:
    """In-process stdlib HTTP server mocking Connect ConversationService on 127.0.0.1:0."""

    def __init__(self, handler_fn):
        self.calls: List[Dict[str, Any]] = []
        recorder = self

        class _Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or "0")
                raw = self.rfile.read(length).decode("utf-8") if length else "{}"
                recorder.calls.append({
                    "path": self.path,
                    "headers": {k.lower(): v for k, v in self.headers.items()},
                    "body": json.loads(raw) if raw else {},
                })
                status, resp_headers, resp_body = handler_fn(self.path, recorder.calls[-1])
                self.send_response(status)
                for hk, hv in resp_headers.items():
                    self.send_header(hk, hv)
                self.end_headers()
                if isinstance(resp_body, str):
                    self.wfile.write(resp_body.encode("utf-8"))
                else:
                    self.wfile.write(json.dumps(resp_body).encode("utf-8"))

            def log_message(self, format, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.address = f"127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2.0)


class TestAntigravityConversationService(AntigravityFixture):
    """Assignment 10, Lane H2: hardened loopback ConversationService client."""

    DISP_CONV = "11111111-1111-4111-8111-111111111111"
    ALPHA_CONV = "22222222-2222-4222-8222-222222222222"

    def _write_manage_launch(self) -> None:
        report_dir = self.root / ".agents" / "reports" / AG_INSTALL / "manage"
        report_dir.mkdir(parents=True, exist_ok=True)
        report = {
            "schema_version": "1.0.0",
            "report_type": "manage",
            "project_id": AG_PROJECT,
            "installation_id": AG_INSTALL,
            "harness_id": "antigravity",
            "actor_id": AG_ACTOR_DISPATCHER,
            "run_id": "manage-h2-1",
            "init_run_id": "init-h2-1",
            "created_at": "2026-12-16T10:00:00Z",
            "status": "completed",
            "git_state": {"is_clean": True, "commit_sha": "unknown", "branch": "dev"},
            "scenario": {},
            "roles": {
                "preserved": ["agent-intake-dispatcher", "agent-alpha"],
                "created": [],
                "adapted": [],
                "archived": [],
            },
            "bindings": {
                "agent-intake-dispatcher": {AG_INSTALL: {"status": "active"}},
                "agent-alpha": {AG_INSTALL: {"status": "active"}},
            },
            "launch": {
                "binding": "orchestrator-hosted",
                "interaction_mode": "route",
                "models": {
                    "agent-intake-dispatcher": "antigravity/default",
                    "agent-alpha": "antigravity/default",
                },
                "roles": {
                    "agent-intake-dispatcher": {
                        "session_id": self.DISP_CONV,
                        "model": "antigravity/default",
                        "activation": "verified",
                        "attempts": 1,
                        "detail": f"ACTIVATED | {AG_ACTOR_DISPATCHER}",
                    },
                    "agent-alpha": {
                        "session_id": self.ALPHA_CONV,
                        "model": "antigravity/default",
                        "activation": "verified",
                        "attempts": 1,
                        "detail": f"ACTIVATED | {AG_ACTOR_ALPHA}",
                    },
                },
            },
        }
        _write_text(report_dir / "manage-h2-1.json", json.dumps(report, indent=2) + "\n")

    def test_conv_create_idle_status_update_list_roundtrip_and_token_silence(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/CreateConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "conversation": {
                        "id": "conv-idle-99",
                        "metadata": {"projectId": call["body"].get("projectId", "")},
                        "annotations": {"title": call["body"].get("title", "")},
                        "state": {"runState": "RUN_STATE_IDLE"},
                    }
                }
            if path == "/product.v1.ConversationService/GetConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "id": call["body"]["conversationId"],
                    "annotations": {"title": "Dev Lead", "archived": False, "tags": ["mp"]},
                    "state": {"runState": "RUN_STATE_IDLE", "updateTime": "2026-12-16T10:00:00Z"},
                }
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "id": call["body"]["conversationId"],
                    "annotations": call["body"]["annotations"],
                }
            if path == "/product.v1.ConversationService/ListConversations":
                return 200, {"Content-Type": "application/json"}, {
                    "conversations": [{"id": "conv-idle-99", "annotations": {"title": "Dev Lead"}}],
                    "nextPageToken": "",
                }
            return 404, {"Content-Type": "application/json"}, {"error": "unknown"}

        srv = _LoopbackRecorder(handler)
        try:
            env = _ag_env(ls_address=srv.address, project_id="proj-123")
            res_create = _run_cli(
                [
                    "conv-create-idle", "--from-actor", AG_ACTOR_DISPATCHER,
                    "--title", "Dev Lead", "--model", "flash", "--tag", "mp", "--json",
                ],
                cwd=self.root,
                env=env,
            )
            self.assertEqual(res_create.returncode, 0, f"stderr={res_create.stderr}")
            out_create = json.loads(res_create.stdout)
            self.assertEqual(out_create["conversation_id"], "conv-idle-99")
            c0 = srv.calls[0]
            self.assertNotIn("prompt", c0["body"])
            self.assertEqual(c0["body"]["projectId"], "proj-123")
            self.assertEqual(c0["body"]["title"], "Dev Lead")
            self.assertEqual(c0["body"]["model"], "flash")
            self.assertEqual(c0["body"]["tags"], ["mp"])
            self.assertEqual(c0["headers"]["x-antigravity-csrf-token"], AG_TOKEN_SENTINEL)
            self.assertEqual(c0["headers"]["connect-protocol-version"], "1")

            res_status = _run_cli(
                [
                    "conv-status", "--from-actor", AG_ACTOR_DISPATCHER,
                    "--conversation", "conv-idle-99", "--json",
                ],
                cwd=self.root,
                env=env,
            )
            self.assertEqual(res_status.returncode, 0, f"stderr={res_status.stderr}")
            self.assertEqual(json.loads(res_status.stdout)["run_state"], "RUN_STATE_IDLE")

            res_update = _run_cli(
                [
                    "conv-update", "--from-actor", AG_ACTOR_DISPATCHER,
                    "--conversation", "conv-idle-99", "--title", "Renamed", "--archive", "--pin",
                    "--tag", "done", "--json",
                ],
                cwd=self.root,
                env=env,
            )
            self.assertEqual(res_update.returncode, 0, f"stderr={res_update.stderr}")
            ann = srv.calls[2]["body"]["annotations"]
            self.assertEqual(ann, {"title": "Renamed", "archived": True, "pinned": True, "tags": ["done"]})

            res_empty_update = _run_cli(
                [
                    "conv-update", "--from-actor", AG_ACTOR_DISPATCHER,
                    "--conversation", "conv-idle-99",
                ],
                cwd=self.root,
                env=env,
            )
            self.assertEqual(res_empty_update.returncode, 2)
            self.assertIn("HANDOFF_RELAY_REFUSED", res_empty_update.stderr)

            res_list = _run_cli(
                [
                    "conv-list", "--from-actor", AG_ACTOR_DISPATCHER,
                    "--include-archived", "--page-size", "10", "--json",
                ],
                cwd=self.root,
                env=env,
            )
            self.assertEqual(res_list.returncode, 0, f"stderr={res_list.stderr}")
            self.assertEqual(srv.calls[3]["body"]["projectId"], "proj-123")
            self.assertTrue(srv.calls[3]["body"]["includeArchived"])

            res_all = _run_cli(
                [
                    "conv-list", "--from-actor", AG_ACTOR_DISPATCHER,
                    "--all-projects", "--json",
                ],
                cwd=self.root,
                env=env,
            )
            self.assertEqual(res_all.returncode, 0, f"stderr={res_all.stderr}")
            self.assertNotIn("projectId", srv.calls[4]["body"])

            for proc in (res_create, res_status, res_update, res_empty_update, res_list, res_all):
                self.assertNotIn(AG_TOKEN_SENTINEL, proc.stdout)
                self.assertNotIn(AG_TOKEN_SENTINEL, proc.stderr)
        finally:
            srv.close()

    def test_loopback_validation_refuses_non_loopback_and_malformed_addresses(self) -> None:
        bad_addrs = [
            "",
            "example.com:80",
            "8.8.8.8:8080",
            "http://127.0.0.1:80",
            "127.0.0.1@evil.com:80",  # PRIVACY-WAIVE: EMAIL
            "127.0.0.1:80/foo",
            "127.0.0.1:80?x=1",
            "127.0.0.1:99999",
            "127.0.0.1",
        ]
        for bad in bad_addrs:
            with self.subTest(addr=bad):
                res = _run_cli(
                    ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER],
                    cwd=self.root,
                    env=_ag_env(ls_address=bad),
                )
                self.assertEqual(res.returncode, 2, f"addr={bad!r} must be refused")
                self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)
                self.assertNotIn(AG_TOKEN_SENTINEL, res.stdout + res.stderr)

        res_missing_ls = _run_cli(
            ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER],
            cwd=self.root,
            env=_ag_env(ls=False),
        )
        self.assertEqual(res_missing_ls.returncode, 2)
        self.assertIn("ANTIGRAVITY_LS_ADDRESS", res_missing_ls.stderr)
        self.assertNotIn(AG_TOKEN_SENTINEL, res_missing_ls.stdout + res_missing_ls.stderr)

    def test_http_redirect_is_refused_fail_closed(self) -> None:
        target = _LoopbackRecorder(lambda _p, _c: (200, {}, {"conversations": []}))
        redir = _LoopbackRecorder(
            lambda _p, _c: (
                302,
                {"Location": f"http://{target.address}/steal"},
                {},
            )
        )
        try:
            res = _run_cli(
                ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER],
                cwd=self.root,
                env=_ag_env(ls_address=redir.address),
            )
            self.assertEqual(res.returncode, 2)
            self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)
            self.assertEqual(len(target.calls), 0, "redirect target must never be contacted")
            self.assertNotIn(AG_TOKEN_SENTINEL, res.stdout + res.stderr)
        finally:
            redir.close()
            target.close()

    def test_missing_token_and_http_error_scrub_secret(self) -> None:
        srv = _LoopbackRecorder(
            lambda _p, _c: (500, {"Content-Type": "text/plain"}, f"boom token={AG_TOKEN_SENTINEL}")
        )
        try:
            res_no_tok = _run_cli(
                ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER],
                cwd=self.root,
                env=_ag_env(ls_address=srv.address, token=None),
            )
            self.assertEqual(res_no_tok.returncode, 2)
            self.assertIn("ANTIGRAVITY_CSRF_TOKEN", res_no_tok.stderr)

            res_err = _run_cli(
                ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER],
                cwd=self.root,
                env=_ag_env(ls_address=srv.address),
            )
            self.assertEqual(res_err.returncode, 2)
            self.assertIn("HANDOFF_RELAY_REFUSED", res_err.stderr)
            self.assertNotIn(AG_TOKEN_SENTINEL, res_err.stdout + res_err.stderr)
        finally:
            srv.close()

    def test_monopoly_gate_enforced_across_all_conv_commands(self) -> None:
        self._write_manage_launch()
        srv = _LoopbackRecorder(lambda _p, _c: (200, {}, {"conversations": []}))
        try:
            commands = [
                ["conv-create-idle", "--from-actor", AG_ACTOR_ALPHA],
                ["conv-status", "--from-actor", AG_ACTOR_ALPHA, "--conversation", self.DISP_CONV],
                ["conv-update", "--from-actor", AG_ACTOR_ALPHA, "--conversation", self.DISP_CONV, "--archive"],
                ["conv-list", "--from-actor", AG_ACTOR_ALPHA],
            ]
            for cmd in commands:
                with self.subTest(cmd=cmd[0], case="non_dispatcher"):
                    res = _run_cli(cmd, cwd=self.root, env=_ag_env(ls_address=srv.address))
                    self.assertEqual(res.returncode, 2)
                    self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)

            impersonate_cmds = [
                ["conv-create-idle", "--from-actor", AG_ACTOR_DISPATCHER],
                ["conv-status", "--from-actor", AG_ACTOR_DISPATCHER, "--conversation", self.DISP_CONV],
                ["conv-update", "--from-actor", AG_ACTOR_DISPATCHER, "--conversation", self.DISP_CONV, "--archive"],
                ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER],
            ]
            for cmd in impersonate_cmds:
                with self.subTest(cmd=cmd[0], case="impersonation"):
                    res = _run_cli(
                        cmd,
                        cwd=self.root,
                        env=_ag_env(ls_address=srv.address, conversation_id=self.ALPHA_CONV),
                    )
                    self.assertEqual(res.returncode, 2)
                    self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)

            self.assertEqual(len(srv.calls), 0, "refused calls must never contact ConversationService")
        finally:
            srv.close()


class TestAntigravityCarrierFailsClosed(AntigravityFixture):
    """Assignment 12, lane C (defects 03 and 04): the loopback carrier fails closed.

    C1 (03): the client builds its opener with an explicit empty proxy handler,
    so an HTTP_PROXY in the environment can never divert a loopback
    ConversationService call — the refusal of redirects stays.
    C2 (04): conv-update, conv-status and conv-list refuse an empty answer
    ({}, an empty body, whitespace) and an answer about another conversation
    id. conv-update reports success only on the response's own confirmation,
    or on a read-back that shows the requested annotations applied —
    otherwise ok is false, the exit code is non-zero, the refusal reason is
    HANDOFF_RELAY_REFUSED, and the requested values are never echoed as
    applied. The CSRF token value is never read, printed or logged here.
    """

    CONV = "33333333-3333-4333-8333-333333333333"
    OTHER = "44444444-4444-4444-8444-444444444444"

    def _echo_handler(self, path, call):
        """Healthy round-trip answers; per-test handlers override single methods."""
        if path == "/product.v1.ConversationService/GetConversation":
            return 200, {"Content-Type": "application/json"}, {
                "id": call["body"]["conversationId"],
                "annotations": {"title": "Dev Lead"},
                "state": {"runState": "RUN_STATE_IDLE"},
            }
        if path == "/product.v1.ConversationService/UpdateConversation":
            return 200, {"Content-Type": "application/json"}, {
                "id": call["body"]["conversationId"],
                "annotations": call["body"]["annotations"],
            }
        if path == "/product.v1.ConversationService/ListConversations":
            return 200, {"Content-Type": "application/json"}, {
                "conversations": [],
                "nextPageToken": "",
            }
        return 404, {"Content-Type": "application/json"}, {"error": "unknown"}

    def _run_status(self, srv, env):
        return _run_cli(
            ["conv-status", "--from-actor", AG_ACTOR_DISPATCHER,
             "--conversation", self.CONV, "--json"],
            cwd=self.root,
            env=env,
        )

    # -- C1 (defect 03): the environment proxy must never take the call --------

    def test_c1_the_loopback_rpc_ignores_http_proxy_env(self) -> None:
        srv = _LoopbackRecorder(self._echo_handler)
        try:
            env = _ag_env(ls_address=srv.address, project_id="proj-123")
            env["HTTP_PROXY"] = "http://127.0.0.1:1"  # unreachable on purpose
            env["http_proxy"] = "http://127.0.0.1:1"
            env["NO_PROXY"] = ""
            env["no_proxy"] = ""
            res = self._run_status(srv, env)
            self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
            self.assertEqual(json.loads(res.stdout)["run_state"], "RUN_STATE_IDLE")
            self.assertEqual(len(srv.calls), 1, "the call must reach the loopback server")
            self.assertNotIn(AG_TOKEN_SENTINEL, res.stdout)
            self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr)
        finally:
            srv.close()

    # -- C2 (defect 04): empty answers are refusals, never successes -----------

    def _assert_refused_with_empty_json(self, res) -> None:
        self.assertNotEqual(res.returncode, 0, f"must refuse, stdout={res.stdout!r}")
        self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)
        out = json.loads(res.stdout)
        self.assertIs(out["ok"], False)
        self.assertNotIn("annotations", out, "requested values must not be echoed as applied")
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stdout)
        self.assertNotIn(AG_TOKEN_SENTINEL, res.stderr)

    def _update(self, srv, env, *extra):
        return _run_cli(
            ["conv-update", "--from-actor", AG_ACTOR_DISPATCHER,
             "--conversation", self.CONV, "--title", "Renamed", "--archive",
             "--pin", "--tag", "done", *extra, "--json"],
            cwd=self.root,
            env=env,
        )

    def test_c2_conv_update_refuses_an_empty_answer_object(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, {}
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._update(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self._assert_refused_with_empty_json(res)
        finally:
            srv.close()

    def test_c2_conv_update_refuses_an_empty_body(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, ""
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._update(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self._assert_refused_with_empty_json(res)
        finally:
            srv.close()

    def test_c2_conv_update_refuses_a_whitespace_body(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, "   "
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._update(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self._assert_refused_with_empty_json(res)
        finally:
            srv.close()

    def test_c2_conv_update_refuses_an_answer_about_another_conversation(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "id": self.OTHER,
                    "annotations": call["body"]["annotations"],
                }
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._update(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self._assert_refused_with_empty_json(res)
        finally:
            srv.close()

    def test_c2_conv_update_refuses_an_unconfirmed_change(self) -> None:
        """The answer carries no annotations and the read-back shows an unchanged value."""
        def handler(path, call):
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, {"id": self.CONV}
            if path == "/product.v1.ConversationService/GetConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "id": self.CONV,
                    "annotations": {"title": "Old Title", "archived": False},
                    "state": {"runState": "RUN_STATE_IDLE"},
                }
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._update(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self._assert_refused_with_empty_json(res)
            self.assertNotIn("Renamed", res.stdout, "the requested title must not be echoed")
        finally:
            srv.close()

    def test_c2_conv_update_confirms_on_readback_and_reports_the_confirmed_annotations(self) -> None:
        requested = {"title": "Renamed", "archived": True, "pinned": True, "tags": ["done"]}
        confirmed = dict(requested, server_note="applied")

        def handler(path, call):
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, {"id": self.CONV}
            if path == "/product.v1.ConversationService/GetConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "id": self.CONV,
                    "annotations": confirmed,
                    "state": {"runState": "RUN_STATE_IDLE"},
                }
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._update(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
            out = json.loads(res.stdout)
            self.assertIs(out["ok"], True)
            self.assertEqual(out["confirmation"], "readback")
            self.assertEqual(out["annotations"], confirmed,
                             "the reported annotations are the read-back's, not an echo")
        finally:
            srv.close()

    def test_c2_conv_update_confirms_on_the_response_and_skips_the_readback(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/UpdateConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "id": self.CONV,
                    "annotations": call["body"]["annotations"],
                }
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._update(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
            out = json.loads(res.stdout)
            self.assertIs(out["ok"], True)
            self.assertEqual(out["confirmation"], "response")
            self.assertFalse(
                any(c["path"].endswith("GetConversation") for c in srv.calls),
                "a self-confirming answer must not trigger a read-back",
            )
        finally:
            srv.close()

    def test_c2_conv_status_refuses_an_empty_answer(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/GetConversation":
                return 200, {"Content-Type": "application/json"}, {}
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._run_status(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)
        finally:
            srv.close()

    def test_c2_conv_status_refuses_an_answer_about_another_conversation(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/GetConversation":
                return 200, {"Content-Type": "application/json"}, {
                    "id": self.OTHER,
                    "state": {"runState": "RUN_STATE_IDLE"},
                }
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = self._run_status(srv, _ag_env(ls_address=srv.address, project_id="proj-123"))
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)
        finally:
            srv.close()

    def test_c2_conv_list_refuses_an_empty_answer(self) -> None:
        def handler(path, call):
            if path == "/product.v1.ConversationService/ListConversations":
                return 200, {"Content-Type": "application/json"}, {}
            return self._echo_handler(path, call)

        srv = _LoopbackRecorder(handler)
        try:
            res = _run_cli(
                ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER, "--json"],
                cwd=self.root,
                env=_ag_env(ls_address=srv.address, project_id="proj-123"),
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("HANDOFF_RELAY_REFUSED", res.stderr)
        finally:
            srv.close()

    def test_c2_conv_list_accepts_a_valid_empty_selection(self) -> None:
        """An empty selection is a valid answer — it must stay distinguishable."""
        srv = _LoopbackRecorder(self._echo_handler)
        try:
            res = _run_cli(
                ["conv-list", "--from-actor", AG_ACTOR_DISPATCHER, "--json"],
                cwd=self.root,
                env=_ag_env(ls_address=srv.address, project_id="proj-123"),
            )
            self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
            out = json.loads(res.stdout)
            self.assertIs(out["ok"], True)
            self.assertEqual(out["conversations"], [])
        finally:
            srv.close()


# ---------------------------------------------------------------------------
# N. watch — the receiving-side wake primitive (packet h-9e4356c41ae9, Lane W)
# ---------------------------------------------------------------------------
class TestWatchSubcommand(HandoffFixtureTest):
    """watch polls one role's inbox and exits on the first new packet (or
    --expect N): the receiving-side wake the delivery matrix lacked.
    READ-ONLY: the tree digest is identical around a run."""

    def setUp(self) -> None:
        super().setUp()
        _build_repo(self.root, handoff_relay="enabled")

    def _send(self, subject: str, body: str = "Body text") -> str:
        res = _run_cli(
            [
                "send",
                "--from-actor", ACTOR_ALPHA,
                "--to-role", "agent-beta",
                "--subject", subject,
                "--body", body,
            ],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        match = re.search(r"h-[0-9a-f]+", res.stdout)
        self.assertIsNotNone(match, f"no packet id in {res.stdout!r}")
        return match.group(0)

    def _tree_digest(self) -> str:
        digest = hashlib.sha256()
        for path in sorted(self.root.rglob("*")):
            if path.is_file():
                digest.update(str(path.relative_to(self.root)).encode("utf-8"))
                digest.update(path.read_bytes())
        return digest.hexdigest()

    def test_watch_exits_on_first_new_packet_with_the_compact_line(self):
        body = "Please run the test battery."
        pid = self._send("Run the battery", body)
        res = _run_cli(
            ["watch", "--role", "agent-beta", "--interval-seconds", "1",
             "--timeout-minutes", "1"],
            cwd=self.root, timeout=60,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        compact = f"{pid} | handoff | Run the battery | {len(body)}"
        self.assertIn(compact, res.stdout, f"stdout={res.stdout!r}")
        self.assertIn("[WATCH]", res.stdout)

    def test_watch_wakes_on_a_packet_sent_mid_poll(self):
        proc = subprocess.Popen(
            [sys.executable, "-X", "utf8", str(SCRIPT_PATH),
             "watch", "--role", "agent-beta",
             "--interval-seconds", "1", "--timeout-minutes", "3"],
            cwd=str(self.root),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        try:
            time.sleep(2.0)  # the first polls must find the inbox empty
            pid = self._send("Late packet", "arrived mid-poll")
            out, err = proc.communicate(timeout=60)
        finally:
            if proc.poll() is None:
                proc.kill()
        self.assertEqual(proc.returncode, 0, f"stderr={err}")
        self.assertIn(pid, out)
        self.assertIn("Late packet", out)

    def test_watch_known_ids_filter_suppresses_already_read_packets(self):
        pid_a = self._send("Already read", "first")
        # The known id alone must not trigger: watch runs to the timeout.
        res = _run_cli(
            ["watch", "--role", "agent-beta", "--known-ids", pid_a,
             "--interval-seconds", "1", "--timeout-minutes", "0.05"],
            cwd=self.root, timeout=60,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertNotIn(pid_a, res.stdout)
        self.assertIn("[WATCH]", res.stdout)
        # A second packet arrives and triggers; the known one stays filtered.
        pid_b = self._send("New packet", "second")
        res2 = _run_cli(
            ["watch", "--role", "agent-beta", "--known-ids", pid_a,
             "--interval-seconds", "1", "--timeout-minutes", "1"],
            cwd=self.root, timeout=60,
        )
        self.assertEqual(res2.returncode, 0, f"stderr={res2.stderr}")
        self.assertIn(pid_b, res2.stdout)
        self.assertNotIn(pid_a, res2.stdout)

    def test_watch_expect_two_waits_for_both(self):
        pid_a = self._send("First", "a")
        pid_b = self._send("Second", "b")
        res = _run_cli(
            ["watch", "--role", "agent-beta", "--expect", "2",
             "--interval-seconds", "1", "--timeout-minutes", "1"],
            cwd=self.root, timeout=60,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn(pid_a, res.stdout)
        self.assertIn(pid_b, res.stdout)

    def test_watch_timeout_path_reports_and_exits_clean(self):
        res = _run_cli(
            ["watch", "--role", "agent-beta",
             "--interval-seconds", "1", "--timeout-minutes", "0.05"],
            cwd=self.root, timeout=60,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn("[WATCH]", res.stdout)
        self.assertIn("timed out", res.stdout)
        res_json = _run_cli(
            ["watch", "--role", "agent-beta", "--json",
             "--interval-seconds", "1", "--timeout-minutes", "0.05"],
            cwd=self.root, timeout=60,
        )
        self.assertEqual(res_json.returncode, 0, f"stderr={res_json.stderr}")
        payload = json.loads(res_json.stdout)
        self.assertTrue(payload["timed_out"])
        self.assertEqual(payload["new"], [])
        self.assertEqual(payload["pending_total"], 0)

    def test_watch_json_shape_on_new_packets(self):
        pid = self._send("JSON wake", "body")
        res = _run_cli(
            ["watch", "--role", "agent-beta", "--json",
             "--interval-seconds", "1", "--timeout-minutes", "1"],
            cwd=self.root, timeout=60,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        payload = json.loads(res.stdout)
        self.assertFalse(payload["timed_out"])
        self.assertEqual(len(payload["new"]), 1)
        self.assertEqual(payload["new"][0]["packet_id"], pid)
        self.assertEqual(payload["pending_total"], 1)

    def test_watch_is_read_only(self):
        self._send("Read-only probe", "x")
        before = self._tree_digest()
        _run_cli(
            ["watch", "--role", "agent-beta", "--known-ids", "h-000000000000",
             "--interval-seconds", "1", "--timeout-minutes", "0.05"],
            cwd=self.root, timeout=60,
        )
        self.assertEqual(
            self._tree_digest(), before, "watch must not touch the tree"
        )

    def test_watch_refuses_without_relay_and_on_unknown_role(self):
        # Relay gate: the same refusal envelope as every other command.
        _build_repo(self.root, handoff_relay=_ABSENT)
        res = _run_cli(["watch", "--role", "agent-beta"], cwd=self.root, timeout=30)
        self.assertEqual(res.returncode, 2, f"stdout={res.stdout!r}")
        self.assertTrue(res.stderr.startswith("[HANDOFF_RELAY_REFUSED]"))
        self.assertEqual(res.stdout, "")
        self._assert_no_handoffs()
        # Unknown role.
        _build_repo(self.root, handoff_relay="enabled")
        res2 = _run_cli(["watch", "--role", "agent-nobody"], cwd=self.root, timeout=30)
        self.assertEqual(res2.returncode, 2)
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res2.stderr)
        self._assert_no_handoffs()

    # -- A22: controlled clock + sleep simulation for the watch timing fixes --
    # (packet h-8248176279d2: the bounded sleep, the deadline check before
    # the re-poll, the partial-issuance summary and the zero-budget pin; the
    # one real-process test stays a real process.)

    class _FakeClock:
        """A monotonic clock the test drives: sleep() advances it and may run
        a callback - how a late packet or a concurrent ack is simulated at an
        exact point of the run."""

        def __init__(self) -> None:
            self.now = 0.0
            self.sleeps: List[float] = []
            self.on_sleep = None

        def monotonic(self) -> float:
            return self.now

        def sleep(self, seconds: float) -> None:
            self.sleeps.append(seconds)
            self.now += seconds
            if self.on_sleep is not None:
                self.on_sleep(self.now)

    def _watch_in_process(self, clock, *, expect=1, interval_seconds=20.0,
                          timeout_minutes=0.01, known_ids=None, as_json=False):
        """Run _cmd_watch in-process on a controlled clock; (rc, stdout)."""
        import argparse
        import contextlib
        from unittest import mock

        if str(REPO_ROOT) not in sys.path:
            sys.path.insert(0, str(REPO_ROOT))
        import scripts.handoff_channel as hc

        args = argparse.Namespace(
            repo_root=str(self.root),
            role="agent-beta",
            known_ids=known_ids,
            expect=expect,
            interval_seconds=interval_seconds,
            timeout_minutes=timeout_minutes,
            json=as_json,
        )
        buf = io.StringIO()
        with mock.patch.object(hc, "time", clock):
            with contextlib.redirect_stdout(buf):
                rc = hc._cmd_watch(args)
        return rc, buf.getvalue()

    def _write_inbox_packet(self, packet_id="h-aaaaaaaaaaaa", subject="Late packet"):
        """A packet file in the watched inbox; the tolerant reader of _poll
        needs packet_id and nothing else from the JSON dict."""
        inbox = self.root / ".agents" / "handoffs" / "agent-beta" / "inbox"
        inbox.mkdir(parents=True, exist_ok=True)
        path = inbox / f"20261218T140000Z-{packet_id}.json"
        path.write_text(json.dumps({
            "schema_version": "1.0.0",
            "kind": "handoff",
            "packet_id": packet_id,
            "in_reply_to": None,
            "from": {"role": "agent-alpha", "actor_id": ACTOR_ALPHA, "installation": "cc-main"},
            "to": {"role": "agent-beta"},
            "skill": None,
            "authority": "notify_only",
            "plan_ref": None,
            "subject": subject,
            "body": "arrived mid-run",
            "facts": {},
            "created_at": "2026-12-18T14:00:00Z",
        }), encoding="utf-8")
        return path

    def test_watch_sleep_never_overshoots_the_remaining_budget(self):
        # A22 defect 1: empty queue, 0.6 s budget (0.01 min), 2 s interval.
        # The old code slept the whole interval and returned at ~2.09 s.
        clock = self._FakeClock()
        rc, out = self._watch_in_process(clock, interval_seconds=2.0, timeout_minutes=0.01)
        self.assertEqual(rc, 0)
        self.assertTrue(clock.sleeps, "a bounded run polls, then sleeps within the budget")
        self.assertLessEqual(sum(clock.sleeps), 0.6 + 1e-6)
        self.assertLessEqual(clock.now, 0.6 + 1e-6)
        self.assertIn("[WATCH]", out)
        self.assertIn("timed out", out)

    def test_watch_checks_the_deadline_before_re_poll_and_leaves_a_late_packet(self):
        # A22 defect 2: the packet arrives during the bounded sleep, after
        # the budget is spent. The deadline is checked BEFORE the re-poll:
        # the run times out with nothing collected and the late packet stays
        # in the inbox for the next invocation.
        clock = self._FakeClock()
        written = {}

        def arrive(_now):
            if "pid" not in written:
                written["pid"] = self._write_inbox_packet()

        clock.on_sleep = arrive
        rc, out = self._watch_in_process(
            clock, expect=1, interval_seconds=20.0, timeout_minutes=0.01,
        )
        self.assertEqual(rc, 0)
        self.assertIn("no new packet(s)", out, "the late packet must not be collected")
        self.assertNotIn("h-aaaaaaaaaaaa", out)
        self.assertEqual(len(clock.sleeps), 1)
        self.assertLessEqual(clock.now, 0.6 + 1e-6)
        self.assertIn("pid", written)
        self.assertTrue(written["pid"].exists(), "the late packet stays for the next invocation")

    def test_watch_partial_issuance_is_reported_not_as_no_new_packets(self):
        # A22 defect 3: --expect 2, one packet present, zero budget. The run
        # prints the packet AND "received 1 of 2", never "no new packet(s)".
        pid = self._send("Partial issuance", "one of two")
        clock = self._FakeClock()
        before = self._tree_digest()
        rc, out = self._watch_in_process(
            clock, expect=2, interval_seconds=1.0, timeout_minutes=0.0,
        )
        self.assertEqual(rc, 0)
        self.assertIn(pid, out)
        self.assertIn("received 1 of 2", out)
        self.assertIn("timed out", out)
        self.assertNotIn("no new packet(s)", out)
        self.assertEqual(clock.sleeps, [], "zero budget = one immediate poll, no sleep")
        self.assertEqual(self._tree_digest(), before, "watch stays read-only")

    def test_watch_zero_budget_is_one_immediate_poll(self):
        # The pinned semantics: --timeout-minutes 0 polls what is already
        # there once and never sleeps.
        clock = self._FakeClock()
        rc, out = self._watch_in_process(
            clock, expect=1, interval_seconds=5.0, timeout_minutes=0.0,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(clock.sleeps, [])
        self.assertIn("no new packet(s)", out)
        self.assertIn("[WATCH]", out)

    def test_watch_partial_issuance_json_keeps_the_locked_shape(self):
        # Backward compatibility: the JSON mode carries the same keys and the
        # partial state stays derivable from them (timed_out + new + expect).
        pid = self._send("Partial json", "one of two")
        clock = self._FakeClock()
        rc, out = self._watch_in_process(
            clock, expect=2, interval_seconds=1.0, timeout_minutes=0.0, as_json=True,
        )
        self.assertEqual(rc, 0)
        payload = json.loads(out)
        self.assertEqual(
            set(payload),
            {"role", "new", "pending_total", "timed_out", "expect", "known_ids_filtered"},
        )
        self.assertTrue(payload["timed_out"])
        self.assertEqual(len(payload["new"]), 1)
        self.assertEqual(payload["new"][0]["packet_id"], pid)
        self.assertEqual(payload["expect"], 2)
        self.assertEqual(payload["pending_total"], 1)

    def test_watch_tolerates_a_concurrent_ack_mid_run(self):
        # Another process acks while the watch sleeps (the packet is written
        # and moved away inside one simulated sleep): the run completes
        # cleanly at the budget, never trips on the vanished file, and the
        # acked packet is intact in delivered/.
        clock = self._FakeClock()
        state = {}

        def ack(_now):
            if state.get("done"):
                return
            state["done"] = True
            src = self._write_inbox_packet("h-bbbbbbbbbb")
            delivered = self.root / ".agents" / "handoffs" / "agent-beta" / "delivered"
            delivered.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(delivered / src.name))

        clock.on_sleep = ack
        rc, out = self._watch_in_process(
            clock, expect=1, interval_seconds=1.0, timeout_minutes=0.05,
        )
        self.assertEqual(rc, 0)
        self.assertIn("timed out", out)
        self.assertNotIn("h-bbbbbbbbbb", out)
        acked = (self.root / ".agents" / "handoffs" / "agent-beta" / "delivered"
                 / "20261218T140000Z-h-bbbbbbbbbb.json")
        self.assertTrue(acked.exists(), "the acked packet is intact in delivered/")

    def test_watch_partial_issuance_real_process(self):
        # The one real-process test: the same partial issuance through the
        # CLI, and the packet stays readable afterwards.
        pid = self._send("Real process partial", "one of two")
        res = _run_cli(
            ["watch", "--role", "agent-beta", "--expect", "2",
             "--interval-seconds", "1", "--timeout-minutes", "0"],
            cwd=self.root, timeout=60,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn(pid, res.stdout)
        self.assertIn("received 1 of 2", res.stdout)
        self.assertIn("timed out", res.stdout)
        self.assertNotIn("no new packet(s)", res.stdout)
        res2 = _run_cli(["read", "--role", "agent-beta", "--packet", pid], cwd=self.root, timeout=30)
        self.assertEqual(res2.returncode, 0, f"stderr={res2.stderr}")
        self.assertIn("one of two", res2.stdout)

    # -- A24: --summary-only, the compact metadata notification mode
    # (packet h-61282833e503): each new[] entry carries ONLY the agreed
    # metadata set - packet_id, kind, from.role, authority, subject,
    # in_reply_to, created_at, body_chars, attempt when present - and
    # NEVER body, facts or roster. The default --json envelope, the text
    # mode, the exit codes and the A22 timing contract stay untouched.

    def _write_rich_inbox_packet(self, packet_id, *, subject="Rich packet",
                                 body="SECRET-BODY-TOKEN", facts=None,
                                 roster=None, attempt=None):
        """An A24 fixture: a full packet carrying the extras the summary
        entry must drop (facts, roster, attempt) and the body it must
        never leak."""
        pkt = {
            "schema_version": "1.0.0",
            "kind": "handoff",
            "packet_id": packet_id,
            "in_reply_to": None,
            "from": {"role": "agent-alpha", "actor_id": ACTOR_ALPHA,
                     "installation": "cc-main"},
            "to": {"role": "agent-beta"},
            "skill": None,
            "authority": "notify_only",
            "plan_ref": None,
            "subject": subject,
            "body": body,
            "facts": {} if facts is None else facts,
            "created_at": "2026-12-18T14:00:00Z",
        }
        if roster is not None:
            pkt["roster"] = roster
        if attempt is not None:
            pkt["attempt"] = attempt
        inbox = self.root / ".agents" / "handoffs" / "agent-beta" / "inbox"
        inbox.mkdir(parents=True, exist_ok=True)
        path = inbox / f"20261218T140000Z-{packet_id}.json"
        path.write_text(json.dumps(pkt), encoding="utf-8")
        return path

    def test_watch_summary_only_json_emits_exactly_the_agreed_metadata_set(self):
        body = "SECRET-BODY-TOKEN"
        self._write_rich_inbox_packet(
            "h-ccccccccccc1", body=body,
            facts={"secret_fact": "SECRET-FACT-TOKEN"},
            roster=[{"role": "agent-beta", "session_id": "sess_secret_token"}],
            attempt=2,
        )
        res = _run_cli(
            ["watch", "--role", "agent-beta", "--json", "--summary-only",
             "--interval-seconds", "1", "--timeout-minutes", "0"],
            cwd=self.root, timeout=60,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        payload = json.loads(res.stdout)
        # the envelope is the locked one - only the new[] entries shrink
        self.assertEqual(
            set(payload),
            {"role", "new", "pending_total", "timed_out", "expect", "known_ids_filtered"},
        )
        self.assertEqual(len(payload["new"]), 1)
        entry = payload["new"][0]
        self.assertEqual(
            set(entry),
            {"packet_id", "kind", "from", "authority", "subject",
             "in_reply_to", "created_at", "body_chars", "attempt"},
        )
        self.assertEqual(entry["packet_id"], "h-ccccccccccc1")
        self.assertEqual(entry["kind"], "handoff")
        self.assertEqual(entry["authority"], "notify_only")
        self.assertEqual(entry["subject"], "Rich packet")
        self.assertIsNone(entry["in_reply_to"])
        self.assertEqual(entry["created_at"], "2026-12-18T14:00:00Z")
        self.assertEqual(entry["body_chars"], len(body))
        self.assertEqual(entry["attempt"], 2)
        self.assertEqual(entry["from"], {"role": "agent-alpha"})
        # no leakage: the body, the facts, the roster and the dropped
        # packet keys never reach stdout
        for token in (body, "SECRET-FACT-TOKEN", "sess_secret_token",
                      "facts", "roster", "actor_id", "installation",
                      "schema_version", "secret_fact"):
            self.assertNotIn(token, res.stdout, f"leaked {token!r}")

    def test_watch_summary_only_attempt_appears_only_when_the_packet_has_one(self):
        self._write_rich_inbox_packet("h-ccccccccccc2", attempt=3)
        self._write_rich_inbox_packet("h-ccccccccccc3")
        res = _run_cli(
            ["watch", "--role", "agent-beta", "--json", "--summary-only",
             "--interval-seconds", "1", "--timeout-minutes", "0"],
            cwd=self.root, timeout=60,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        payload = json.loads(res.stdout)
        entries = {e["packet_id"]: e for e in payload["new"]}
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries["h-ccccccccccc2"]["attempt"], 3)
        self.assertNotIn("attempt", entries["h-ccccccccccc3"])
        self.assertEqual(
            set(entries["h-ccccccccccc3"]),
            {"packet_id", "kind", "from", "authority", "subject",
             "in_reply_to", "created_at", "body_chars"},
        )

    def test_watch_default_json_mode_still_carries_the_full_packet(self):
        # The default --json stays byte-compatible: the full packet, body
        # and all, still rides new[] when --summary-only is absent.
        body = "Full body token"
        pid = self._send("Full packet", body)
        res = _run_cli(
            ["watch", "--role", "agent-beta", "--json",
             "--interval-seconds", "1", "--timeout-minutes", "0"],
            cwd=self.root, timeout=60,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        payload = json.loads(res.stdout)
        self.assertEqual(len(payload["new"]), 1)
        entry = payload["new"][0]
        self.assertEqual(entry["packet_id"], pid)
        self.assertEqual(entry["body"], body)
        self.assertIn("facts", entry)
        self.assertIn("schema_version", entry)

    def test_watch_summary_only_does_not_touch_the_text_mode(self):
        # Text mode is already the compact notification: the compact line
        # still prints and the partial-issuance summary carries over
        # byte-identically with or without the flag.
        body = "Text mode body"
        pid = self._send("Text wake", body)
        args = ["watch", "--role", "agent-beta", "--expect", "2",
                "--interval-seconds", "1", "--timeout-minutes", "0"]
        plain = _run_cli(args, cwd=self.root, timeout=60)
        flagged = _run_cli(args + ["--summary-only"], cwd=self.root, timeout=60)
        self.assertEqual(plain.returncode, 0, f"stderr={plain.stderr}")
        self.assertEqual(flagged.returncode, 0, f"stderr={flagged.stderr}")
        self.assertIn(f"{pid} | handoff | Text wake | {len(body)}", plain.stdout)
        self.assertIn("received 1 of 2", plain.stdout)
        self.assertIn("[WATCH]", plain.stdout)
        self.assertEqual(flagged.stdout, plain.stdout,
                         "the text mode must be byte-identical under --summary-only")

    def test_watch_summary_only_json_partial_issuance_keeps_the_locked_envelope(self):
        # Partial issuance under --summary-only: the compact entries still
        # come and the partial state stays derivable from the locked
        # envelope (timed_out + new + expect), never as "no new packet(s)".
        self._write_rich_inbox_packet("h-ccccccccccc4")
        res = _run_cli(
            ["watch", "--role", "agent-beta", "--json", "--summary-only",
             "--expect", "2", "--interval-seconds", "1", "--timeout-minutes", "0"],
            cwd=self.root, timeout=60,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        payload = json.loads(res.stdout)
        self.assertEqual(
            set(payload),
            {"role", "new", "pending_total", "timed_out", "expect", "known_ids_filtered"},
        )
        self.assertTrue(payload["timed_out"])
        self.assertEqual(payload["expect"], 2)
        self.assertEqual(payload["pending_total"], 1)
        self.assertEqual(len(payload["new"]), 1)
        entry = payload["new"][0]
        self.assertEqual(entry["packet_id"], "h-ccccccccccc4")
        self.assertEqual(
            set(entry),
            {"packet_id", "kind", "from", "authority", "subject",
             "in_reply_to", "created_at", "body_chars"},
        )
        self.assertNotIn("SECRET-BODY-TOKEN", res.stdout)

    def test_watch_summary_only_json_known_ids_filter_applies(self):
        # The known-ids filtering is untouched by the flag: the known id
        # stays suppressed and the count rides the envelope.
        self._write_rich_inbox_packet("h-ccccccccccc5")
        self._write_rich_inbox_packet("h-ccccccccccc6")
        res = _run_cli(
            ["watch", "--role", "agent-beta", "--json", "--summary-only",
             "--known-ids", "h-ccccccccccc5",
             "--interval-seconds", "1", "--timeout-minutes", "0"],
            cwd=self.root, timeout=60,
        )
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        payload = json.loads(res.stdout)
        self.assertEqual(payload["known_ids_filtered"], 1)
        self.assertEqual(len(payload["new"]), 1)
        entry = payload["new"][0]
        self.assertEqual(entry["packet_id"], "h-ccccccccccc6")
        self.assertEqual(
            set(entry),
            {"packet_id", "kind", "from", "authority", "subject",
             "in_reply_to", "created_at", "body_chars"},
        )

    def test_conv_create_idle_help_documents_idle_wake_limitation(self):
        res = _run_cli(["conv-create-idle", "--help"], cwd=self.root, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr)
        combined = (res.stdout + res.stderr).lower()
        self.assertIn("--as-user", combined)
        self.assertIn("new-conversation", combined)


# ---------------------------------------------------------------------------
# W8.2 (Assignment 46): the handoff queue addressed to the INSTALLATION,
# not to the role (the Assignment 12 triage entry, weak_spots :61)
# ---------------------------------------------------------------------------
ACTOR_DISPATCHER_AG = f"{PROJECT_ID}::antigravity::ag-main::agent-intake-dispatcher"
ACTOR_DISPATCHER_ZC = f"{PROJECT_ID}::zcode::zc-main::agent-intake-dispatcher"
ACTOR_ALPHA_ZC = f"{PROJECT_ID}::zcode::zc-main::agent-alpha"
ACTOR_GHOST_ZC = f"{PROJECT_ID}::zcode::zc-main::agent-ghost"

PROFILE_ALPHA_ZC = ".agents/team/agent-alpha-zc/profile.md"
PROFILE_DISPATCHER_AG = ".agents/team/agent-intake-dispatcher/profile.md"
PROFILE_DISPATCHER_ZC = ".agents/team/agent-intake-dispatcher-zc/profile.md"

ORCHESTRATION_HOSTED = {
    "native_orchestrator": True,
    "dispatcher_binding": "orchestrator-hosted",
    "interaction_mode": "route",
}


def _profile_text_for(
    role_id: str, actor_id: str, harness_id: str, installation_id: str
) -> str:
    return (
        "---\n"
        f'name: "{role_id}"\n'
        f'role_id: "{role_id}"\n'
        f'harness_id: "{harness_id}"\n'
        f'installation_id: "{installation_id}"\n'
        f'actor_id: "{actor_id}"\n'
        "---\n"
        f"# Agent Role Passport: {role_id}\n"
    )


def _build_two_install_repo(root: Path) -> None:
    """The W8.2 fixture — the live registry's shape in a temp directory: two
    ACTIVE installations (ag-main on antigravity, zc-main on zcode) with the
    dispatcher role bound on BOTH (two active recipients of one role sharing
    one inbox view — the defect), plus the alpha sender on zc-main. The
    orchestration blocks mirror the live declaration so the zcode-session
    provider precondition holds on zc-main."""
    reg: Dict[str, Any] = {
        "schema_version": "1.1.0",
        "project_id": PROJECT_ID,
        "installations": {
            "ag-main": {
                "harness_id": "antigravity",
                "status": "active",
                "orchestration": dict(ORCHESTRATION_HOSTED),
            },
            "zc-main": {
                "harness_id": "zcode",
                "status": "active",
                "orchestration": dict(ORCHESTRATION_HOSTED),
            },
        },
        "roles": {
            "agent-alpha": {
                "bindings": {
                    "zc-main": {
                        "actor_id": ACTOR_ALPHA_ZC,
                        "status": "active",
                        "profile_path": PROFILE_ALPHA_ZC,
                    },
                }
            },
            "agent-intake-dispatcher": {
                "bindings": {
                    "ag-main": {
                        "actor_id": ACTOR_DISPATCHER_AG,
                        "status": "active",
                        "profile_path": PROFILE_DISPATCHER_AG,
                    },
                    "zc-main": {
                        "actor_id": ACTOR_DISPATCHER_ZC,
                        "status": "active",
                        "profile_path": PROFILE_DISPATCHER_ZC,
                    },
                }
            },
        },
        "scenario": {
            "profile": "active_development",
            "delegation_level": "controlled",
            "handoff_relay": "enabled",
        },
    }
    _write_text(root / REGISTRY_REL, json.dumps(reg, indent=2) + "\n")
    _write_text(
        root / PROFILE_ALPHA_ZC,
        _profile_text_for("agent-alpha", ACTOR_ALPHA_ZC, "zcode", "zc-main"),
    )
    _write_text(
        root / PROFILE_DISPATCHER_AG,
        _profile_text_for(
            "agent-intake-dispatcher", ACTOR_DISPATCHER_AG, "antigravity", "ag-main"
        ),
    )
    _write_text(
        root / PROFILE_DISPATCHER_ZC,
        _profile_text_for(
            "agent-intake-dispatcher", ACTOR_DISPATCHER_ZC, "zcode", "zc-main"
        ),
    )
    _write_text(
        root / BOUNDARIES_REL,
        "# Boundaries\n\n## Green Zone\n- `scripts/**`\n",
    )


class TestInstallationAddressing(HandoffFixtureTest):
    """W8.2: the handoff queue is addressed to a ROLE, not to an
    installation — two installations of one role share one inbox view, and
    the delivery protocol, not the store, is all that stands between a
    restart and a double take. The fix: the send addresses with --to-actor
    and RECORDS the full recipient actor_id in the packet; the receiver
    commands declare their identity with --actor and the store then enforces
    the addressing. Everything unaddressed — the single-installation case,
    the live relay's shared view, the legacy packets — keeps today's
    behavior byte for byte."""

    def setUp(self) -> None:
        super().setUp()
        _build_two_install_repo(self.root)

    def _send(self, *flags: str, subject: str = "Addressed packet",
              body: str = "Body text") -> tuple:
        res = _run_cli([
            "send",
            "--from-actor", ACTOR_ALPHA_ZC,
            "--to-role", "agent-intake-dispatcher",
            "--subject", subject,
            "--body", body,
            *flags,
        ], cwd=self.root)
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        match = re.search(r"h-[0-9a-f]+", res.stdout)
        self.assertIsNotNone(match, f"no packet id in {res.stdout!r}")
        return res, match.group(0)

    def _packet_file(self, role: str, pid: str) -> Path:
        for folder in ("inbox", "delivered"):
            directory = self.root / ".agents" / "handoffs" / role / folder
            for path in sorted(directory.glob("*.json")) if directory.is_dir() else []:
                doc = json.loads(path.read_text(encoding="utf-8"))
                if doc.get("packet_id") == pid:
                    return path
        raise AssertionError(f"packet {pid} not found under {role}/")

    # -- clause 2: the send records the full recipient actor_id -----------

    def test_addressed_send_records_the_full_recipient_actor_id(self):
        res, pid = self._send("--to-actor", ACTOR_DISPATCHER_ZC, "--json")
        out = json.loads(res.stdout)
        self.assertEqual(out["packet_id"], pid)
        self.assertEqual(out["to_actor"], ACTOR_DISPATCHER_ZC)
        self.assertEqual(out["to_installation"], "zc-main")
        pkt = json.loads(
            self._packet_file("agent-intake-dispatcher", pid)
            .read_text(encoding="utf-8")
        )
        self.assertEqual(pkt["to"], {
            "role": "agent-intake-dispatcher",
            "actor_id": ACTOR_DISPATCHER_ZC,
            "installation": "zc-main",
        })
        # The addressing is additive INSIDE `to`: the top-level key set, the
        # schema version and every other field stay exactly as today.
        self.assertEqual(set(pkt), EXPECTED_PACKET_KEYS)
        self.assertEqual(pkt["schema_version"], "1.0.0")

    def test_addressed_dry_run_shows_the_recording_without_writing(self):
        res = _run_cli([
            "send",
            "--from-actor", ACTOR_ALPHA_ZC,
            "--to-role", "agent-intake-dispatcher",
            "--subject", "Dry run",
            "--body", "Dry body",
            "--to-actor", ACTOR_DISPATCHER_ZC,
            "--dry-run", "--json",
        ], cwd=self.root)
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertTrue(out["dry_run"])
        self.assertEqual(out["packet"]["to"]["actor_id"], ACTOR_DISPATCHER_ZC)
        self.assertEqual(out["to_actor"], ACTOR_DISPATCHER_ZC)
        self._assert_no_handoffs()

    # -- clause 1: one installation / no addressing -> today's bytes ------

    def test_unaddressed_send_keeps_the_wave_s_packet_shape(self):
        # The single-installation regression, on the shared fixture: the
        # unaddressed packet stays key for key the Wave S shape (the pin at
        # TestSendContract is the contract; this documents the clause).
        single = self.root / "single"
        _build_repo(single, handoff_relay="enabled")
        res = _run_cli([
            "send",
            "--from-actor", ACTOR_ALPHA,
            "--to-role", "agent-beta",
            "--subject", "Plain",
            "--body", "Plain body",
            "--json",
        ], cwd=single)
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertNotIn("to_actor", out)
        self.assertNotIn("to_installation", out)
        pkt = json.loads(Path(out["path"]).read_text(encoding="utf-8"))
        self.assertEqual(set(pkt), EXPECTED_PACKET_KEYS)
        self.assertEqual(pkt["to"], {"role": "agent-beta"})
        self.assertEqual(pkt["schema_version"], "1.0.0")

    def test_two_active_recipients_without_addressing_keep_today_behavior(self):
        # The live relay's path: two active recipients, no --to-actor — the
        # packet queues as today, role-addressed (the shared view stays).
        res, pid = self._send("--json")
        out = json.loads(res.stdout)
        self.assertNotIn("to_actor", out)
        pkt = json.loads(
            self._packet_file("agent-intake-dispatcher", pid)
            .read_text(encoding="utf-8")
        )
        self.assertEqual(pkt["to"], {"role": "agent-intake-dispatcher"})

    # -- adversarial: --to-actor validation --------------------------------

    def test_to_actor_unknown_refuses(self):
        res = _run_cli([
            "send",
            "--from-actor", ACTOR_ALPHA_ZC,
            "--to-role", "agent-intake-dispatcher",
            "--subject", "Ghost",
            "--body", "x",
            "--to-actor", ACTOR_GHOST_ZC,
        ], cwd=self.root)
        self.assertEqual(res.returncode, 2)
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
        self._assert_no_handoffs()

    def test_to_actor_of_another_role_refuses(self):
        res = _run_cli([
            "send",
            "--from-actor", ACTOR_ALPHA_ZC,
            "--to-role", "agent-intake-dispatcher",
            "--subject", "Wrong role",
            "--body", "x",
            "--to-actor", ACTOR_ALPHA_ZC,
        ], cwd=self.root)
        self.assertEqual(res.returncode, 2)
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
        self._assert_no_handoffs()

    def test_to_actor_on_an_inactive_binding_refuses(self):
        reg_path = self.root / REGISTRY_REL
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        reg["roles"]["agent-intake-dispatcher"]["bindings"]["zc-main"]["status"] = "planned"
        _write_text(reg_path, json.dumps(reg, indent=2) + "\n")
        res = _run_cli([
            "send",
            "--from-actor", ACTOR_ALPHA_ZC,
            "--to-role", "agent-intake-dispatcher",
            "--subject", "Inactive",
            "--body", "x",
            "--to-actor", ACTOR_DISPATCHER_ZC,
        ], cwd=self.root)
        self.assertEqual(res.returncode, 2)
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
        self._assert_no_handoffs()

    # -- the named test (mandatory) ----------------------------------------

    def test_named_two_installations_wait_and_the_recipient_restarts_between_read_and_ack(self):
        # Phase 1: the send addresses the zc-main dispatcher and records it.
        _res, pid = self._send("--to-actor", ACTOR_DISPATCHER_ZC, "--json")
        pkt = json.loads(
            self._packet_file("agent-intake-dispatcher", pid)
            .read_text(encoding="utf-8")
        )
        self.assertEqual(pkt["to"]["actor_id"], ACTOR_DISPATCHER_ZC)

        # Phase 2: BOTH dispatchers wait simultaneously (the mid-poll Popen
        # idiom). The packet is already in the inbox: the zc-main watch
        # surfaces it on the first poll; the ag-main watch never sees it —
        # the store's addressing, not the protocol, keeps the other chat out.
        ag_proc = subprocess.Popen(
            [sys.executable, "-X", "utf8", str(SCRIPT_PATH),
             "watch", "--role", "agent-intake-dispatcher",
             "--actor", ACTOR_DISPATCHER_AG,
             "--interval-seconds", "1", "--timeout-minutes", "0.05"],
            cwd=str(self.root),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        try:
            zc = _run_cli([
                "watch", "--role", "agent-intake-dispatcher",
                "--actor", ACTOR_DISPATCHER_ZC,
                "--interval-seconds", "1", "--timeout-minutes", "1",
            ], cwd=self.root, timeout=60)
            ag_out, ag_err = ag_proc.communicate(timeout=60)
        finally:
            if ag_proc.poll() is None:
                ag_proc.kill()
        self.assertEqual(zc.returncode, 0, zc.stderr)
        self.assertIn(pid, zc.stdout)
        self.assertEqual(ag_proc.returncode, 0, ag_err)
        self.assertNotIn(pid, ag_out)
        self.assertIn("no new packet(s)", ag_out)
        # The watcher's own view: the packet addressed elsewhere is not
        # its pending (the filtered count; the keys stay the locked ones).
        self.assertIn("(inbox pending: 0)", ag_out)

        # Phase 3: the recipient reads; the other installation is turned
        # away by the STORE — and the packet stays pending (no partial move).
        read_zc = _run_cli(
            ["read", "--role", "agent-intake-dispatcher",
             "--packet", pid, "--actor", ACTOR_DISPATCHER_ZC],
            cwd=self.root,
        )
        self.assertEqual(read_zc.returncode, 0, read_zc.stderr)
        self.assertEqual(read_zc.stdout.strip(), "Body text")
        read_ag = _run_cli(
            ["read", "--role", "agent-intake-dispatcher",
             "--packet", pid, "--actor", ACTOR_DISPATCHER_AG],
            cwd=self.root,
        )
        self.assertEqual(read_ag.returncode, 2)
        self.assertIn("[HANDOFF_RELAY_REFUSED]", read_ag.stderr)
        self.assertIn(ACTOR_DISPATCHER_ZC, read_ag.stderr)
        ack_ag = _run_cli(
            ["ack", "--role", "agent-intake-dispatcher",
             "--packet", pid, "--actor", ACTOR_DISPATCHER_AG],
            cwd=self.root,
        )
        self.assertEqual(ack_ag.returncode, 2)
        self.assertIn("[HANDOFF_RELAY_REFUSED]", ack_ag.stderr)
        self.assertEqual(
            self._packet_file("agent-intake-dispatcher", pid).parent.name,
            "inbox",
            "a refused take must not move the packet",
        )

        # Phase 4: THE RESTART — between the read and the ack. Every CLI
        # call is a fresh process (the store is the only memory), and the
        # ack-hygiene restart rule holds: the known id never re-triggers.
        watch_restart = _run_cli([
            "watch", "--role", "agent-intake-dispatcher",
            "--actor", ACTOR_DISPATCHER_ZC, "--known-ids", pid,
            "--interval-seconds", "1", "--timeout-minutes", "0.05",
        ], cwd=self.root, timeout=60)
        self.assertEqual(watch_restart.returncode, 0, watch_restart.stderr)
        self.assertNotIn(pid, watch_restart.stdout)

        # Phase 5: the ack lands after the restart — no loss, no double take.
        ack = _run_cli(
            ["ack", "--role", "agent-intake-dispatcher",
             "--packet", pid, "--actor", ACTOR_DISPATCHER_ZC],
            cwd=self.root,
        )
        self.assertEqual(ack.returncode, 0, ack.stderr)
        delivered = (
            self.root / ".agents" / "handoffs" / "agent-intake-dispatcher"
            / "delivered" / self._packet_file("agent-intake-dispatcher", pid).name
        )
        self.assertTrue(delivered.is_file())
        pkt = json.loads(delivered.read_text(encoding="utf-8"))
        self.assertEqual(pkt["to"]["actor_id"], ACTOR_DISPATCHER_ZC)

        # Phase 6: after the ack the intake state is verified (clause 3):
        # the other installation's ack refuses (not pending), its read
        # refuses (the addressing follows the packet), and the recipient
        # still reads its own packet from delivered/ — nothing was lost.
        ack_ag2 = _run_cli(
            ["ack", "--role", "agent-intake-dispatcher",
             "--packet", pid, "--actor", ACTOR_DISPATCHER_AG],
            cwd=self.root,
        )
        self.assertEqual(ack_ag2.returncode, 2)
        self.assertIn("not pending", ack_ag2.stderr)
        read_ag2 = _run_cli(
            ["read", "--role", "agent-intake-dispatcher",
             "--packet", pid, "--actor", ACTOR_DISPATCHER_AG],
            cwd=self.root,
        )
        self.assertEqual(read_ag2.returncode, 2)
        read_zc2 = _run_cli(
            ["read", "--role", "agent-intake-dispatcher",
             "--packet", pid, "--actor", ACTOR_DISPATCHER_ZC],
            cwd=self.root,
        )
        self.assertEqual(read_zc2.returncode, 0, read_zc2.stderr)
        self.assertEqual(read_zc2.stdout.strip(), "Body text")

    # -- the store enforces the addressing for declared identities ---------

    def test_watch_with_identity_skips_a_packet_addressed_to_another(self):
        _res, pid = self._send("--to-actor", ACTOR_DISPATCHER_ZC)
        res = _run_cli([
            "watch", "--role", "agent-intake-dispatcher",
            "--actor", ACTOR_DISPATCHER_AG,
            "--interval-seconds", "1", "--timeout-minutes", "0.05", "--json",
        ], cwd=self.root, timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["new"], [])
        self.assertEqual(payload["pending_total"], 0)
        self.assertTrue(payload["timed_out"])
        self.assertEqual(payload["expect"], 1)
        self.assertEqual(payload["known_ids_filtered"], 0)
        self.assertEqual(payload["role"], "agent-intake-dispatcher")
        # The addressed packet is still pending for its own watcher.
        res_zc = _run_cli([
            "watch", "--role", "agent-intake-dispatcher",
            "--actor", ACTOR_DISPATCHER_ZC,
            "--interval-seconds", "1", "--timeout-minutes", "1", "--json",
        ], cwd=self.root, timeout=60)
        self.assertEqual(res_zc.returncode, 0, res_zc.stderr)
        payload_zc = json.loads(res_zc.stdout)
        self.assertEqual([e["packet_id"] for e in payload_zc["new"]], [pid])
        self.assertEqual(payload_zc["pending_total"], 1)

    def test_a_legacy_unaddressed_packet_stays_readable_by_any_identity(self):
        _res, pid = self._send()  # unaddressed: the legacy shape
        for actor in (ACTOR_DISPATCHER_AG, ACTOR_DISPATCHER_ZC):
            res = _run_cli(
                ["read", "--role", "agent-intake-dispatcher",
                 "--packet", pid, "--actor", actor],
                cwd=self.root,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(res.stdout.strip(), "Body text")
        # And either identity may ack it — there is no addressing to enforce.
        res_ack = _run_cli(
            ["ack", "--role", "agent-intake-dispatcher",
             "--packet", pid, "--actor", ACTOR_DISPATCHER_AG],
            cwd=self.root,
        )
        self.assertEqual(res_ack.returncode, 0, res_ack.stderr)

    def test_an_unknown_receiver_identity_refuses(self):
        _res, pid = self._send()
        for cmd in (
            ["read", "--role", "agent-intake-dispatcher", "--packet", pid,
             "--actor", ACTOR_GHOST_ZC],
            ["ack", "--role", "agent-intake-dispatcher", "--packet", pid,
             "--actor", ACTOR_GHOST_ZC],
            ["watch", "--role", "agent-intake-dispatcher",
             "--actor", ACTOR_GHOST_ZC, "--interval-seconds", "1",
             "--timeout-minutes", "0.05"],
        ):
            res = _run_cli(cmd, cwd=self.root, timeout=60)
            self.assertEqual(res.returncode, 2, f"{cmd[0]}: {res.stderr}")
            self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
        # The refused attempts left the packet untouched.
        self.assertEqual(
            self._packet_file("agent-intake-dispatcher", pid).parent.name,
            "inbox",
        )

    def test_a_receiver_identity_of_another_role_refuses(self):
        _res, pid = self._send()
        res = _run_cli(
            ["read", "--role", "agent-intake-dispatcher",
             "--packet", pid, "--actor", ACTOR_ALPHA_ZC],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)

    def test_an_addressed_packet_keeps_its_addressing_after_the_ack(self):
        _res, pid = self._send("--to-actor", ACTOR_DISPATCHER_ZC)
        ack = _run_cli(
            ["ack", "--role", "agent-intake-dispatcher",
             "--packet", pid, "--actor", ACTOR_DISPATCHER_ZC],
            cwd=self.root,
        )
        self.assertEqual(ack.returncode, 0, ack.stderr)
        # The recipient reads its own packet from delivered/...
        read_zc = _run_cli(
            ["read", "--role", "agent-intake-dispatcher",
             "--packet", pid, "--actor", ACTOR_DISPATCHER_ZC],
            cwd=self.root,
        )
        self.assertEqual(read_zc.returncode, 0, read_zc.stderr)
        # ...the other installation cannot — the addressing follows the packet.
        read_ag = _run_cli(
            ["read", "--role", "agent-intake-dispatcher",
             "--packet", pid, "--actor", ACTOR_DISPATCHER_AG],
            cwd=self.root,
        )
        self.assertEqual(read_ag.returncode, 2)
        self.assertIn("[HANDOFF_RELAY_REFUSED]", read_ag.stderr)
        # And a reader with NO declared identity still sees it: today's
        # surface (the live role chats read without --actor) is unchanged.
        read_plain = _run_cli(
            ["read", "--role", "agent-intake-dispatcher", "--packet", pid],
            cwd=self.root,
        )
        self.assertEqual(read_plain.returncode, 0, read_plain.stderr)

    # -- clause 3: the redelivery verification documents the current refusals

    def test_ack_on_an_unknown_packet_id_refuses_loudly(self):
        # Clause 3 documents the CURRENT behavior: an unknown id refuses
        # loudly (rc 2 + envelope), never silently — with or without an
        # identity; the store verifies the packet id on every redelivery.
        res = _run_cli(
            ["ack", "--role", "agent-intake-dispatcher",
             "--packet", "h-deadbeef0000"],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
        self._assert_no_handoffs()

    def test_delivered_on_an_unknown_packet_id_refuses_loudly(self):
        # The sender-side half of clause 3: the same loud refusal behind the
        # provider gate (zcode-session on the orchestrator-hosted zc-main),
        # and the refused call leaves the real pending packet untouched.
        _res, pid = self._send()
        res = _run_cli(
            ["delivered", "--from-actor", ACTOR_ALPHA_ZC,
             "--role", "agent-intake-dispatcher",
             "--packet", "h-deadbeef0000", "--via", "zcode-session"],
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
        self.assertIn("unknown packet", res.stderr)
        self.assertEqual(
            self._packet_file("agent-intake-dispatcher", pid).parent.name,
            "inbox",
        )


# ---------------------------------------------------------------------------
# W8 lane B (Assignment 49, W8.4): the one-task-in-flight send advisory —
# best-effort, fail-open, present-only-when-it-fires, rc-neutral
# ---------------------------------------------------------------------------
class TestSendOpenRowsAdvisory(HandoffFixtureTest):
    """The send advisory of the one-task-in-flight discipline: after the
    packet is written, `send` best-effort reads the ledger for the TARGET
    role's open rows — [>] in-flight, [?] probe and [ ] planned fire (the
    grammar's open glyphs; the Q8 intent clause maps the third), a closed
    [x] never fires, and an Assignment row belongs to the dispatcher and
    never fires. Under --json the additive `target_open_rows` key is
    present ONLY when it fires (the W8.2 precedent — a clean send stays
    byte-identical); in human mode the advisory is one stderr line and the
    stdout [OK] shape is untouched. The rc never changes; an absent or
    unreadable ledger yields no advisory (a check must never break the send
    it annotates); the reads stay untouched; a dry run never advises."""

    LEDGER_REL = ".agents/project_knowledge/tasks.md"
    TS = "2026-12-21 03:00"
    BETA_ACTOR = f"{PROJECT_ID}::claude-code::cc-main::agent-beta"
    GAMMA_ACTOR = f"{PROJECT_ID}::claude-code::cc-main::agent-gamma"

    def setUp(self) -> None:
        super().setUp()
        _build_repo(self.root, handoff_relay="enabled")

    def _ledger(self, rows: List[str]) -> None:
        _write_text(
            self.root / self.LEDGER_REL,
            "# Tasks\n\n" + "\n".join(rows) + "\n",
        )

    def _send(self, *flags: str, subject: str = "Advisory packet"):
        return _run_cli([
            "send",
            "--from-actor", ACTOR_ALPHA,
            "--to-role", "agent-beta",
            "--subject", subject,
            "--body", "Body text",
            *flags,
        ], cwd=self.root)

    # -- the advisory fires on the target's open rows ----------------------

    def test_open_rows_of_the_target_fire_the_advisory(self):
        self._ledger([
            f"- [>] [{self.BETA_ACTOR} @ {self.TS}] Step 700: in-flight work",
            f"- [?] PROBE: [{self.BETA_ACTOR} @ {self.TS}] Hypothesis statement",
            f"- [ ] FIX: [{self.BETA_ACTOR} @ {self.TS}] Verified fix target",
            f"- [x] [{self.BETA_ACTOR} @ {self.TS}] Step 699: closed, never fires",
            f"- [>] [{self.GAMMA_ACTOR} @ {self.TS}] Step 701: another role",
            f"- [>] [{self.BETA_ACTOR} @ {self.TS}] **Assignment 7:** an Assignment row",
        ])
        res = self._send("--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertIn(
            "target_open_rows", out,
            "the advisory key must be present when the target holds open rows",
        )
        self.assertEqual(
            out["target_open_rows"],
            [
                f"- [>] [{self.BETA_ACTOR} @ {self.TS}] Step 700: in-flight work",
                f"- [?] PROBE: [{self.BETA_ACTOR} @ {self.TS}] Hypothesis statement",
                f"- [ ] FIX: [{self.BETA_ACTOR} @ {self.TS}] Verified fix target",
            ],
            "the open glyphs fire in ledger order; [x], another role's rows "
            "and Assignment rows never fire",
        )

    # -- a clean send stays byte-identical (the additive contract) ---------

    def test_a_send_without_open_target_rows_keeps_the_today_envelope(self):
        res = self._send("--json")  # no ledger at all: the fixture default
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertEqual(
            set(out.keys()),
            {"ok", "packet_id", "path", "authority", "to_role", "kind"},
        )
        self.assertNotIn("[ADVISORY]", res.stderr)
        # A ledger the target holds nothing open in: the same envelope.
        self._ledger([
            f"- [x] [{self.BETA_ACTOR} @ {self.TS}] Step 698: closed",
            f"- [>] [{self.GAMMA_ACTOR} @ {self.TS}] Step 701: another role",
        ])
        res2 = self._send("--json")
        self.assertEqual(res2.returncode, 0, res2.stderr)
        out2 = json.loads(res2.stdout)
        self.assertEqual(
            set(out2.keys()),
            {"ok", "packet_id", "path", "authority", "to_role", "kind"},
        )
        self.assertNotIn("[ADVISORY]", res2.stderr)

    def test_human_mode_adds_exactly_one_stderr_line(self):
        self._ledger([
            f"- [>] [{self.BETA_ACTOR} @ {self.TS}] Step 700: in-flight work",
            f"- [>] [{self.BETA_ACTOR} @ {self.TS}] Step 701: another row",
        ])
        res = self._send()
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(res.stdout.startswith("[OK] Packet "), res.stdout)
        self.assertNotIn("[ADVISORY]", res.stdout)
        lines = [ln for ln in res.stderr.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, res.stderr)
        self.assertEqual(
            lines[0],
            "[ADVISORY] target agent-beta holds 2 open ledger row(s) in "
            ".agents/project_knowledge/tasks.md - the one-task-in-flight "
            "check; resolve before the push",
        )

    # -- fail-open, refusals, reads, dry run --------------------------------

    def test_an_unreadable_ledger_yields_no_advisory(self):
        ledger = self.root / self.LEDGER_REL
        ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger.write_bytes(
            f"- [>] [{self.BETA_ACTOR} @ {self.TS}] Step 700\n".encode("utf-8")
            + b"\xff\xfe not decodable\n"
        )
        res = self._send("--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertNotIn("target_open_rows", out)
        self.assertEqual(
            set(out.keys()),
            {"ok", "packet_id", "path", "authority", "to_role", "kind"},
        )
        self.assertTrue(Path(out["path"]).is_file(), "the packet still lands")

    def test_a_refused_send_keeps_its_rc_and_shape(self):
        self._ledger([
            f"- [>] [{self.BETA_ACTOR} @ {self.TS}] Step 700: open row",
        ])
        res = self._send("--json", subject="x" * 201)
        self.assertEqual(res.returncode, 2, res.stderr)
        self.assertIn("[HANDOFF_RELAY_REFUSED]", res.stderr)
        self.assertNotIn("[ADVISORY]", res.stderr)

    def test_the_reads_do_not_carry_the_advisory(self):
        self._ledger([
            f"- [>] [{self.BETA_ACTOR} @ {self.TS}] Step 700: open row",
        ])
        res = self._send("--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        pid = json.loads(res.stdout)["packet_id"]
        rd = _run_cli(
            ["read", "--role", "agent-beta", "--packet", pid, "--json"],
            cwd=self.root,
        )
        self.assertEqual(rd.returncode, 0, rd.stderr)
        self.assertNotIn("target_open_rows", rd.stdout)
        ls = _run_cli(["list", "--role", "agent-beta", "--json"], cwd=self.root)
        self.assertEqual(ls.returncode, 0, ls.stderr)
        self.assertNotIn("target_open_rows", ls.stdout)

    def test_a_dry_run_never_advises(self):
        self._ledger([
            f"- [>] [{self.BETA_ACTOR} @ {self.TS}] Step 700: open row",
        ])
        res = self._send("--dry-run", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertTrue(out["dry_run"])
        self.assertNotIn("target_open_rows", out)
        self._assert_no_handoffs()


if __name__ == "__main__":
    unittest.main()
