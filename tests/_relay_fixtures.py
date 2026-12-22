#!/usr/bin/env python3
"""Shared relay fixtures for the handoff test suites (W13c split,
Assignment 62 — adjudication h-5e3b45304b2d).

Extracted verbatim from tests/test_handoff_channel.py (the former mixed
module): the repo builders, the CLI runner — now parameterized by ``script``
(engine default, carrier override) — the packet constants, the Antigravity
carrier builders, and the two TestCase bases. The tests/_layer_graph.py
precedent: a shared helper module with no tests of its own.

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
from typing import Any, Dict, List, Optional



REPO_ROOT = Path(__file__).resolve().parent.parent
ENGINE_SCRIPT_PATH = REPO_ROOT / "scripts" / "handoff_channel.py"
RELAY_SCRIPT_PATH = REPO_ROOT / "scripts" / "_adapters" / "relay.py"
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
    script: Path = ENGINE_SCRIPT_PATH,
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
        [sys.executable, "-X", "utf8", str(script), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
        env=proc_env,
    )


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


AG_PROJECT = "acme/app"
AG_INSTALL = "ag-main"
AG_ACTOR_ALPHA = f"{AG_PROJECT}::antigravity::ag-main::agent-alpha"
AG_ACTOR_BETA = f"{AG_PROJECT}::antigravity::ag-main::agent-beta"
AG_ACTOR_DISPATCHER = f"{AG_PROJECT}::antigravity::ag-main::agent-intake-dispatcher"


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
