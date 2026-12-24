#!/usr/bin/env python3
"""Domain and protocol tests for scripts/handoff_channel.py — the relay ENGINE.

Every test builds an isolated temp repository (never mutating the real repo)
and drives CLI subcommands via ``python -X utf8 scripts/handoff_channel.py``.

W13c (Assignment 62, adjudication h-5e3b45304b2d): the carrier surface
(push / conv-* / serve + the protocol self-test) moved to
scripts/_adapters/relay.py (the W15 P2-1 promotion: adapters/relay.py) —
its tests live in tests/test_relay_adapter.py and the shared fixtures in
tests/_relay_fixtures.py. This module keeps the
engine suite: send / list / watch / read / ack / delivered / doctor, the
gates, the registry and the packet store.

Zero-dependency: Python 3.10+ stdlib only.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests._relay_fixtures import (  # noqa: E402  (W13c shared fixtures)
    _ABSENT, _ag_actor, _build_ag_repo, _build_registry, _build_repo,
    _profile_text, _run_cli, _write_text, ACTOR_ALPHA, ACTOR_BETA,
    AG_ACTOR_ALPHA, AG_ACTOR_BETA, AG_ACTOR_DISPATCHER, AG_INSTALL,
    AG_PROJECT, AntigravityFixture, BOUNDARIES_REL, CREATED_AT_RE,
    ENGINE_SCRIPT_PATH, EXPECTED_PACKET_KEYS, HandoffFixtureTest,
    PACKET_FILE_RE, PACKET_ID_RE, PROFILE_ALPHA, PROFILE_BETA,
    PROFILE_DISPATCHER, PROJECT_ID, REGISTRY_REL, RELAY_SCRIPT_PATH,
    UNKNOWN_ACTOR,
)

# The wave-lock consumers (tests/test_wave_s_relay.py,
# tests/test_wave_u_relay.py) reach the fixture names through this
# module (``import ... as base``) — the re-export surface is the
# contract; __all__ keeps it linter-honest.
__all__ = (
    "_ABSENT", "_ag_actor", "_build_ag_repo", "_build_registry",
    "_build_repo", "_profile_text", "_run_cli", "_write_text",
    "ACTOR_ALPHA", "ACTOR_BETA", "AG_ACTOR_ALPHA", "AG_ACTOR_BETA",
    "AG_ACTOR_DISPATCHER", "AG_INSTALL", "AG_PROJECT",
    "AntigravityFixture", "BOUNDARIES_REL", "CREATED_AT_RE",
    "ENGINE_SCRIPT_PATH", "EXPECTED_PACKET_KEYS", "HandoffFixtureTest",
    "PACKET_FILE_RE", "PACKET_ID_RE", "PROFILE_ALPHA", "PROFILE_BETA",
    "PROFILE_DISPATCHER", "PROJECT_ID", "REGISTRY_REL",
    "RELAY_SCRIPT_PATH", "UNKNOWN_ACTOR",
)

SCRIPT_PATH = ENGINE_SCRIPT_PATH  # the engine CLI (direct subprocess uses below)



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
        self.assertIn("adapters/relay.py", res.stdout)
        self.assertNotIn(
            "_adapters", res.stdout,
            "the doctor snippet must name the ROOT carrier path — the bare "
            "assertIn passes vacuously on the old scripts/_adapters form",
        )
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
