#!/usr/bin/env python3
"""Canonical domain test suite for verify_identity (scripts/verify_identity.py).

Consolidated in Wave T (Lane T2) from:
- tests/test_verify_identity.py
- tests/test_jwave_v.py

Zero-dependency: Python 3.10+ stdlib only.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import verify_identity

SCRIPT_PATH = REPO_ROOT / "scripts" / "verify_identity.py"
PROJECT_ID = "vlv-code/test-project"
_ABSENT = object()

SAMPLE_VALID_REGISTRY = {
    "schema_version": "1.0.0",
    "project_id": "vlv-code/meta-project",
    "installations": {
        "ag-main": {
            "harness_id": "antigravity",
            "status": "active",
            "description": "Primary development installation",
        },
        "zc-main": {
            "harness_id": "zcode",
            "status": "planned",
            "description": "Planned target installation",
        },
    },
    "roles": {
        "agent-dev-lead": {
            "description": "Lead developer role",
            "bindings": {
                "ag-main": {
                    "actor_id": "vlv-code/meta-project::antigravity::ag-main::agent-dev-lead",
                    "status": "active",
                    "profile_path": ".agents/team/agent-dev-lead/profile.md",
                },
                "zc-main": {
                    "actor_id": "vlv-code/meta-project::zcode::zc-main::agent-dev-lead",
                    "status": "planned",
                    "profile_path": ".agents/team/agent-dev-lead-zc/profile.md",
                },
            },
        }
    },
}

SAMPLE_ACTIVE_PROFILE = """---
name: "Dev Lead"
role_id: "agent-dev-lead"
harness_id: "antigravity"
installation_id: "ag-main"
actor_id: "vlv-code/meta-project::antigravity::ag-main::agent-dev-lead"
---
# Role Passport: Dev Lead
"""


# ---------------------------------------------------------------------------
# TestVerifyIdentity (from tests/test_verify_identity.py)
# ---------------------------------------------------------------------------
class TestVerifyIdentity(unittest.TestCase):
    """Adversarial and structural unit tests for identity validation."""

    def setUp(self):
        if verify_identity is None:
            self.skipTest("scripts/verify_identity.py is not yet implemented")

    def test_valid_registry_passes(self):
        """Verify that a syntactically valid registry with matching active profiles passes validation."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            agents_dir = root / ".agents"
            agents_dir.mkdir(parents=True)
            (agents_dir / "meta-project.json").write_text(
                json.dumps(SAMPLE_VALID_REGISTRY, indent=2), encoding="utf-8"
            )

            profile_dir = agents_dir / "team" / "agent-dev-lead"
            profile_dir.mkdir(parents=True)
            (profile_dir / "profile.md").write_text(SAMPLE_ACTIVE_PROFILE, encoding="utf-8")

            valid, errors = verify_identity.validate_identity_registry(root)
            self.assertTrue(valid, f"Validation unexpectedly failed: {errors}")
            self.assertEqual(len(errors), 0)

    def test_conflicting_actor_ids_fails(self):
        """Adversarial check: duplicate actor_ids across different roles or installations must be rejected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            agents_dir = root / ".agents"
            agents_dir.mkdir(parents=True)

            corrupted_registry = {
                "schema_version": "1.0.0",
                "project_id": "vlv-code/meta-project",
                "installations": {
                    "ag-main": {"harness_id": "antigravity", "status": "active"},
                    "zc-main": {"harness_id": "zcode", "status": "planned"},
                },
                "roles": {
                    "role-one": {
                        "bindings": {
                            "ag-main": {
                                "actor_id": "vlv-code/meta-project::antigravity::ag-main::duplicate-actor",
                                "status": "active",
                                "profile_path": ".agents/team/role-one/profile.md",
                            }
                        }
                    },
                    "role-two": {
                        "bindings": {
                            "ag-main": {
                                "actor_id": "vlv-code/meta-project::antigravity::ag-main::duplicate-actor",
                                "status": "active",
                                "profile_path": ".agents/team/role-two/profile.md",
                            }
                        }
                    },
                },
            }
            (agents_dir / "meta-project.json").write_text(
                json.dumps(corrupted_registry), encoding="utf-8"
            )

            valid, errors = verify_identity.validate_identity_registry(root)
            self.assertFalse(valid)
            self.assertTrue(any("Duplicate actor_id" in err for err in errors))

    def test_mismatched_profile_actor_id_fails(self):
        """Adversarial check: discrepancy between profile.md actor_id and registry must fail closed."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            agents_dir = root / ".agents"
            agents_dir.mkdir(parents=True)
            (agents_dir / "meta-project.json").write_text(
                json.dumps(SAMPLE_VALID_REGISTRY), encoding="utf-8"
            )

            profile_dir = agents_dir / "team" / "agent-dev-lead"
            profile_dir.mkdir(parents=True)
            mismatched_profile = SAMPLE_ACTIVE_PROFILE.replace(
                "vlv-code/meta-project::antigravity::ag-main::agent-dev-lead",
                "vlv-code/meta-project::antigravity::ag-main::tampered-actor",
            )
            (profile_dir / "profile.md").write_text(mismatched_profile, encoding="utf-8")

            valid, errors = verify_identity.validate_identity_registry(root)
            self.assertFalse(valid)
            self.assertTrue(any("Mismatch" in err for err in errors))

    def test_planned_installation_marked_active_in_profile_fails(self):
        """Adversarial check: planned installation cannot be marked active in profile without official registry status change."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            agents_dir = root / ".agents"
            agents_dir.mkdir(parents=True)
            (agents_dir / "meta-project.json").write_text(
                json.dumps(SAMPLE_VALID_REGISTRY), encoding="utf-8"
            )

            # Create profile claiming zc-main is active while registry says it's planned
            profile_dir = agents_dir / "team" / "agent-dev-lead"
            profile_dir.mkdir(parents=True)
            premature_profile = """---
name: "Lead Developer"
role_id: "agent-dev-lead"
harness_id: "zcode"
installation_id: "zc-main"
actor_id: "vlv-code/meta-project::zcode::zc-main::agent-dev-lead"
---
# Role Passport
"""
            (profile_dir / "profile.md").write_text(premature_profile, encoding="utf-8")

            valid, errors = verify_identity.validate_identity_registry(root)
            self.assertFalse(valid)
            self.assertTrue(any("planned" in err.lower() or "status" in err.lower() for err in errors))

    def test_unknown_binding_raises_unresolved_identity_error(self):
        """Adversarial check: querying an unknown actor_id fails closed without directory guessing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            agents_dir = root / ".agents"
            agents_dir.mkdir(parents=True)
            (agents_dir / "meta-project.json").write_text(
                json.dumps(SAMPLE_VALID_REGISTRY), encoding="utf-8"
            )

            profile_dir = agents_dir / "team" / "agent-dev-lead"
            profile_dir.mkdir(parents=True)
            (profile_dir / "profile.md").write_text(SAMPLE_ACTIVE_PROFILE, encoding="utf-8")

            valid, binding = verify_identity.resolve_actor_binding(
                root, "vlv-code/meta-project::antigravity::ag-main::unknown-role"
            )
            self.assertFalse(valid)
            self.assertIsNone(binding)

    def test_registry_with_valid_scenario_passes_verification(self):
        """Verifies that registry with schema 1.1.0 and valid scenario passes verification."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            agents_dir = root / ".agents"
            agents_dir.mkdir(parents=True)

            registry = dict(SAMPLE_VALID_REGISTRY)
            registry["schema_version"] = "1.1.0"
            registry["scenario"] = {
                "profile": "active_development",
                "deployment_mode": "shared_repo",
                "collaboration_model": "triad",
                "verification_policy": "strict_independent",
                "delegation_level": "controlled",
                "constraints": ["zero_dependency_core", "fail_closed_boundaries"],
                "unresolved_questions": [],
            }
            (agents_dir / "meta-project.json").write_text(json.dumps(registry, indent=2), encoding="utf-8")

            profile_dir = agents_dir / "team" / "agent-dev-lead"
            profile_dir.mkdir(parents=True)
            (profile_dir / "profile.md").write_text(SAMPLE_ACTIVE_PROFILE, encoding="utf-8")

            valid, errors = verify_identity.validate_identity_registry(root)
            self.assertTrue(valid, f"Validation failed: {errors}")
            self.assertEqual(len(errors), 0)

    def test_registry_invalid_scenario_profile_fails(self):
        """Adversarial test: invalid scenario profile or malformed scenario section fails validation."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            agents_dir = root / ".agents"
            agents_dir.mkdir(parents=True)

            registry = dict(SAMPLE_VALID_REGISTRY)
            registry["schema_version"] = "1.1.0"
            registry["scenario"] = {
                "profile": "invalid_unknown_profile",
                "deployment_mode": "shared_repo",
                "collaboration_model": "triad",
                "verification_policy": "strict_independent",
            }
            (agents_dir / "meta-project.json").write_text(json.dumps(registry, indent=2), encoding="utf-8")

            profile_dir = agents_dir / "team" / "agent-dev-lead"
            profile_dir.mkdir(parents=True)
            (profile_dir / "profile.md").write_text(SAMPLE_ACTIVE_PROFILE, encoding="utf-8")

            valid, errors = verify_identity.validate_identity_registry(root)
            self.assertFalse(valid, "Expected validation failure for invalid scenario profile")
            self.assertTrue(any("scenario" in e.lower() for e in errors), f"Errors: {errors}")

    def test_detect_host_harness(self):
        """Verify host harness detection for supported environment variables.
        (W12: the detection function lives in the adapter module — the
        runtime module no longer exposes it.)"""
        from adapters.harness import detect_host_harness

        cases = [
            ("ANTIGRAVITY_AGENT", "antigravity"),
            ("ZCODE_AGENT", "zcode"),
            ("CURSOR_AGENT", "cursor"),
            ("CLAUDE_CODE", "claude-code"),
            ("CODEX_AGENT", "codex"),
        ]
        for env_var, expected_harness in cases:
            with self.subTest(env_var=env_var):
                with mock.patch.dict(os.environ, {env_var: "1"}, clear=True):
                    self.assertEqual(detect_host_harness(), expected_harness)

        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(detect_host_harness())


# ---------------------------------------------------------------------------
# TestVerifyIdentityCLI (from tests/test_verify_identity.py)
# ---------------------------------------------------------------------------
class TestVerifyIdentityCLI(unittest.TestCase):
    """Test CLI exit codes and output formatting."""

    def setUp(self):
        self.script_path = SCRIPTS_DIR / "verify_identity.py"
        if not self.script_path.is_file():
            self.skipTest("scripts/verify_identity.py does not exist yet")

    def test_cli_help(self):
        res = subprocess.run(
            [sys.executable, str(self.script_path), "--help"],
            capture_output=True,
            text=True, encoding="utf-8",
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("usage:", res.stdout.lower())

    def test_cli_check_fails_on_missing_registry(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            res = subprocess.run(
                [sys.executable, str(self.script_path), "--check", "--repo-root", tmpdir],
                capture_output=True,
                text=True, encoding="utf-8",
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("missing", res.stderr.lower() + res.stdout.lower())

    def test_conversation_resolution_failure_emits_json_refusal(self):
        """WS3 (packet h-f33867db1673): an incomplete installation — the
        conversation resolver's lazy companion scripts/_report_intake.py
        absent — must fail closed with a valid JSON refusal on stdout,
        never a bare ModuleNotFoundError crash with empty stdout (the
        auditor's repro). The temp tree carries exactly the two modules
        verify_identity imports at module level plus a minimal VALID
        registry with one antigravity installation, so --check reaches the
        conversation path and the deferred import dies there."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            scripts_dir = root / "scripts"
            scripts_dir.mkdir()
            for name in ("verify_identity.py", "_common.py"):
                (scripts_dir / name).write_bytes((SCRIPTS_DIR / name).read_bytes())
            agents_dir = root / ".agents"
            agents_dir.mkdir()
            registry = {
                "schema_version": "1.1.0",
                "project_id": "test/project",
                "installations": {
                    "ag-test": {
                        "harness_id": "antigravity",
                        "status": "active",
                        "orchestration": {
                            "native_orchestrator": True,
                            "dispatcher_binding": "orchestrator-hosted",
                        },
                    },
                },
                "roles": {},
            }
            (agents_dir / "meta-project.json").write_text(
                json.dumps(registry, indent=2), encoding="utf-8"
            )
            env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
            env["ANTIGRAVITY_CONVERSATION_ID"] = "conv-ws3-repro"
            res = subprocess.run(
                [sys.executable, str(scripts_dir / "verify_identity.py"),
                 "--check", "--repo-root", str(root), "--json"],
                capture_output=True, text=True, encoding="utf-8", env=env, timeout=120,
            )
            self.assertEqual(res.returncode, 1, f"stderr: {res.stderr}")
            self.assertTrue(
                res.stdout.strip(),
                "stdout must carry the JSON refusal, never be empty "
                f"(stderr: {res.stderr})",
            )
            payload = json.loads(res.stdout)
            self.assertFalse(payload["ok"])
            self.assertFalse(payload["conversation_resolved"])
            self.assertTrue(payload["errors"])

    def test_actor_host_harness_mismatch_warning_emitted(self):
        """CLI emits warning on stderr when detected host harness does not match actor_id harness."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            agents_dir = root / ".agents"
            agents_dir.mkdir(parents=True)
            registry = {
                "schema_version": "1.0.0",
                "project_id": "vlv-code/meta-project",
                "installations": {
                    "zc-main": {
                        "harness_id": "zcode",
                        "status": "active",
                    },
                },
                "roles": {
                    "agent-dev-lead": {
                        "bindings": {
                            "zc-main": {
                                "actor_id": "vlv-code/meta-project::zcode::zc-main::agent-dev-lead",
                                "status": "active",
                            },
                        },
                    },
                },
            }
            (agents_dir / "meta-project.json").write_text(
                json.dumps(registry, indent=2), encoding="utf-8"
            )

            actor_id = "vlv-code/meta-project::zcode::zc-main::agent-dev-lead"
            test_env = os.environ.copy()
            for var in (
                "ANTIGRAVITY_AGENT",
                "ZCODE_AGENT",
                "CURSOR_AGENT",
                "CLAUDE_CODE",
                "CODEX_AGENT",
            ):
                test_env.pop(var, None)
            # W12/Q-B: the injected environment value carries the foreign
            # host across the process boundary.
            test_env["META_PROJECT_HOST_HARNESS"] = "antigravity"

            with mock.patch.dict(os.environ, test_env, clear=True):
                res = subprocess.run(
                    [
                        sys.executable,
                        str(self.script_path),
                        "--repo-root",
                        str(root),
                        "--actor",
                        actor_id,
                    ],
                    capture_output=True,
                    text=True, encoding="utf-8",
                    env=os.environ,
                )
                self.assertEqual(res.returncode, 0)
                expected_warning = (
                    "[WARNING] Host harness mismatch: Current process environment appears to be 'antigravity', "
                    "but checked actor_id specifies harness 'zcode'. "
                    "Verify that you are not running in a foreign harness session."
                )
                self.assertIn(expected_warning, res.stderr)

    def test_actor_host_harness_matching_no_warning(self):
        """CLI does not emit warning when detected host harness matches actor_id harness."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            agents_dir = root / ".agents"
            agents_dir.mkdir(parents=True)
            registry = {
                "schema_version": "1.0.0",
                "project_id": "vlv-code/meta-project",
                "installations": {
                    "ag-main": {
                        "harness_id": "antigravity",
                        "status": "active",
                    },
                },
                "roles": {
                    "agent-dev-lead": {
                        "bindings": {
                            "ag-main": {
                                "actor_id": "vlv-code/meta-project::antigravity::ag-main::agent-dev-lead",
                                "status": "active",
                            },
                        },
                    },
                },
            }
            (agents_dir / "meta-project.json").write_text(
                json.dumps(registry, indent=2), encoding="utf-8"
            )

            actor_id = "vlv-code/meta-project::antigravity::ag-main::agent-dev-lead"
            test_env = os.environ.copy()
            for var in (
                "ANTIGRAVITY_AGENT",
                "ZCODE_AGENT",
                "CURSOR_AGENT",
                "CLAUDE_CODE",
                "CODEX_AGENT",
            ):
                test_env.pop(var, None)
            # W12/Q-B: the detection result reaches verify_identity by
            # injection — the environment seam carries the host harness
            # across the process boundary.
            test_env["META_PROJECT_HOST_HARNESS"] = "antigravity"

            with mock.patch.dict(os.environ, test_env, clear=True):
                res = subprocess.run(
                    [
                        sys.executable,
                        str(self.script_path),
                        "--repo-root",
                        str(root),
                        "--actor",
                        actor_id,
                    ],
                    capture_output=True,
                    text=True, encoding="utf-8",
                    env=os.environ,
                )
                self.assertEqual(res.returncode, 0)
                self.assertNotIn("Host harness mismatch", res.stderr)


# ---------------------------------------------------------------------------
# TestSingleHostDetectionSource (from tests/test_jwave_v.py)
# ---------------------------------------------------------------------------
class TestSingleHostDetectionSource(unittest.TestCase):
    """Part A: one host-harness detector, no stale duplicates. Since the
    W12 transfer the single source is the adapter module
    adapters/harness.py (the W15 P2-1 promotion moved it to the root) —
    the runtime consumers receive the
    detection result by injection and import nothing from the adapter."""

    def test_the_single_source_is_the_adapter_module(self):
        """adapters/harness.py carries the definitions of both
        detection names (the moved P1+P2 block)."""
        adapter = REPO_ROOT / "adapters" / "harness.py"
        self.assertTrue(adapter.is_file(), "the detection adapter is missing")
        text = adapter.read_text(encoding="utf-8")
        self.assertIn("def detect_host_harness", text)
        self.assertIn("HOST_HARNESS_SIGNATURES", text)

    def test_no_second_signature_table_outside_the_adapter(self):
        """No script other than the adapter may carry a private copy of the
        signature table or a second detector (the stale HARNESS_ENV_MAP copy
        must stay deleted — Wave J history). The scan is recursive, so a
        nested copy cannot hide."""
        scripts_dir = REPO_ROOT / "scripts"
        adapter_rel = "adapters/harness.py"
        offenders: list = []
        # W15 P2-1: the scan covers the root adapters/ too — the single
        # source moved there; a missing directory scans as empty.
        for scan_dir in (scripts_dir, REPO_ROOT / "adapters"):
            if not scan_dir.is_dir():
                continue
            for py_file in sorted(scan_dir.rglob("*.py")):
                if "__pycache__" in py_file.parts:
                    continue
                if py_file.relative_to(REPO_ROOT).as_posix() == adapter_rel:
                    continue  # the single source itself
                text = py_file.read_text(encoding="utf-8")
                if "HARNESS_ENV_MAP" in text:
                    offenders.append(f"{py_file.name}: contains HARNESS_ENV_MAP")
                for line in text.splitlines():
                    stripped = line.lstrip()
                    if stripped.startswith(("HOST_HARNESS_SIGNATURES", "def detect_host_harness")):
                        offenders.append(
                            f"{py_file.name}: redefines a detection symbol"
                        )
        self.assertEqual(
            offenders,
            [],
            "host-harness detection duplicated outside "
            "adapters/harness.py",
        )

    def test_detects_a_real_zcode_session(self):
        """A real ZCode desktop session exposes ZCODE_PROJECT_DIR /
        ZCODE_SESSION_ID (plus bridged CLAUDE_* variables) and NO
        ZCODE_AGENT. The corrected signatures must resolve 'zcode' (the
        stale HARNESS_ENV_MAP copy returned None here). The detection
        function itself lives in the adapter since the W12 transfer."""
        from adapters.harness import detect_host_harness

        env = {
            "ZCODE_PROJECT_DIR": "p",
            "ZCODE_SESSION_ID": "s",
            "CLAUDE_PROJECT_DIR": "p",
        }
        self.assertEqual(detect_host_harness(env=env), "zcode")

    def test_actor_check_host_mismatch_warning_works_with_injected_harness(self):
        """End-to-end: `verify_identity --actor` with the injected
        host-harness value "zcode" (W12/Q-B — the environment seam that
        replaced session-marker auto-detection) must warn when the actor's
        harness is foreign, and stay silent when it matches."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            agents_dir = root / ".agents"
            agents_dir.mkdir(parents=True)
            registry = {
                "schema_version": "1.1.0",
                "project_id": PROJECT_ID,
                "installations": {
                    "zc-main": {"harness_id": "zcode", "status": "active"},
                    "ag-main": {
                        "harness_id": "antigravity",
                        "status": "active",
                    },
                },
                "roles": {
                    "agent-dev-lead": {
                        "bindings": {
                            "zc-main": {
                                "actor_id": (
                                    f"{PROJECT_ID}::zcode::zc-main::"
                                    "agent-dev-lead"
                                ),
                                "status": "active",
                                "profile_path": (
                                    ".agents/team/agent-dev-lead/"
                                    "profile.zc-main.md"
                                ),
                            },
                            "ag-main": {
                                "actor_id": (
                                    f"{PROJECT_ID}::antigravity::ag-main::"
                                    "agent-dev-lead"
                                ),
                                "status": "active",
                                "profile_path": (
                                    ".agents/team/agent-dev-lead/"
                                    "profile.ag-main.md"
                                ),
                            },
                        },
                    },
                },
            }
            (agents_dir / "meta-project.json").write_text(
                json.dumps(registry, indent=2), encoding="utf-8"
            )
            profile_dir = agents_dir / "team" / "agent-dev-lead"
            profile_dir.mkdir(parents=True)
            (profile_dir / "profile.zc-main.md").write_text(
                '---\nrole_id: "agent-dev-lead"\nharness_id: "zcode"\n'
                'installation_id: "zc-main"\n'
                f'actor_id: "{PROJECT_ID}::zcode::zc-main::agent-dev-lead"\n'
                "---\n# Role Passport\n",
                encoding="utf-8",
            )
            (profile_dir / "profile.ag-main.md").write_text(
                '---\nrole_id: "agent-dev-lead"\nharness_id: "antigravity"\n'
                'installation_id: "ag-main"\n'
                f'actor_id: "{PROJECT_ID}::antigravity::ag-main'
                '::agent-dev-lead"\n'
                "---\n# Role Passport\n",
                encoding="utf-8",
            )

            zcode_actor = f"{PROJECT_ID}::zcode::zc-main::agent-dev-lead"
            antigravity_actor = (
                f"{PROJECT_ID}::antigravity::ag-main::agent-dev-lead"
            )

            # The injected host-harness value (W12/Q-B): the environment
            # seam carries "zcode" across the process boundary — the
            # replacement for the session-marker auto-detection.
            with mock.patch.dict(
                os.environ,
                {"META_PROJECT_HOST_HARNESS": "zcode"},
                clear=True,
            ):
                res_zc = subprocess.run(
                    [
                        sys.executable,
                        str(SCRIPT_PATH),
                        "--repo-root",
                        str(root),
                        "--actor",
                        zcode_actor,
                    ],
                    capture_output=True,
                    text=True, encoding="utf-8",
                    env=os.environ,
                )
                res_ag = subprocess.run(
                    [
                        sys.executable,
                        str(SCRIPT_PATH),
                        "--repo-root",
                        str(root),
                        "--actor",
                        antigravity_actor,
                    ],
                    capture_output=True,
                    text=True, encoding="utf-8",
                    env=os.environ,
                )

            self.assertEqual(
                res_zc.returncode,
                0,
                f"zcode actor not resolved: {res_zc.stderr!r}",
            )
            self.assertNotIn(
                "Host harness mismatch",
                res_zc.stderr,
                "matching harness must not warn",
            )
            self.assertEqual(
                res_ag.returncode,
                0,
                f"antigravity actor not resolved: {res_ag.stderr!r}",
            )
            self.assertIn(
                "Host harness mismatch",
                res_ag.stderr,
                "a zcode session checking an antigravity actor must emit the "
                "host harness mismatch warning (the stale HARNESS_ENV_MAP "
                "copy never detected the zcode session)",
            )


# ---------------------------------------------------------------------------
# TestOrchestrationBlockValidation (from tests/test_jwave_v.py)
# ---------------------------------------------------------------------------
class TestOrchestrationBlockValidation(unittest.TestCase):
    """Part B: optional installation `orchestration` block validation."""

    def _validate(self, orchestration, status="active", inst_id="t9"):
        """Write a minimal registry with a single installation carrying the
        given orchestration value (or none when _ABSENT) and validate it."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            agents_dir = root / ".agents"
            agents_dir.mkdir(parents=True)
            installation = {
                "harness_id": "zcode",
                "status": status,
            }
            if orchestration is not _ABSENT:
                installation["orchestration"] = orchestration
            registry = {
                "schema_version": "1.1.0",
                "project_id": PROJECT_ID,
                "installations": {inst_id: installation},
                "roles": {},
            }
            (agents_dir / "meta-project.json").write_text(
                json.dumps(registry, indent=2), encoding="utf-8"
            )
            return verify_identity.validate_identity_registry(root)

    def assertValid(self, orchestration, status="active", inst_id="t9"):
        valid, errors = self._validate(orchestration, status=status, inst_id=inst_id)
        self.assertTrue(
            valid,
            f"expected valid registry, got errors: {errors}",
        )
        self.assertEqual(errors, [])

    def assertInvalid(self, orchestration, *must_contain, status="active", inst_id="t9"):
        valid, errors = self._validate(orchestration, status=status, inst_id=inst_id)
        self.assertFalse(
            valid,
            f"expected invalid registry for orchestration={orchestration!r}",
        )
        for fragment in must_contain:
            self.assertTrue(
                any(fragment in err for err in errors),
                f"no error mentions {fragment!r}; errors: {errors}",
            )

    # -- lock-in: absence and null stay valid ------------------------------

    def test_registry_without_orchestration_block_stays_valid(self):
        self.assertValid(_ABSENT)

    def test_explicit_null_block_is_valid_not_declared(self):
        self.assertValid(None)

    def test_partial_blocks_are_valid(self):
        self.assertValid({"native_orchestrator": False})
        self.assertValid({"dispatcher_binding": "standalone"})

    def test_full_valid_block(self):
        self.assertValid(
            {
                "native_orchestrator": True,
                "dispatcher_binding": "orchestrator-hosted",
            }
        )

    def test_valid_block_on_planned_installation(self):
        self.assertValid(
            {
                "native_orchestrator": True,
                "dispatcher_binding": "orchestrator-hosted",
            },
            status="planned",
        )

    # -- adversarial: malformed blocks must fail ---------------------------

    def test_non_object_block_invalid(self):
        self.assertInvalid(
            "hosted", "t9", "must be an object", "orchestration"
        )
        self.assertInvalid(
            ["x"], "t9", "must be an object", "orchestration"
        )

    def test_unknown_key_inside_block_invalid(self):
        self.assertInvalid(
            {"native_orchestrator": True, "bogus": 1},
            "t9",
            "unsupported fields",
            "bogus",
            "orchestration",
        )

    def test_non_boolean_native_orchestrator_invalid(self):
        # 1 and 0 must be rejected too: JSON booleans are not integers here.
        for bad_value in ("yes", 1, 0, None):
            with self.subTest(value=bad_value):
                self.assertInvalid(
                    {"native_orchestrator": bad_value},
                    "t9",
                    "orchestration.native_orchestrator",
                    "boolean",
                )

    def test_invalid_dispatcher_binding_invalid(self):
        for bad_value in ("hosted", "ORCHESTRATOR-HOSTED", ""):
            with self.subTest(value=bad_value):
                self.assertInvalid(
                    {"dispatcher_binding": bad_value},
                    "t9",
                    "orchestration.dispatcher_binding",
                    "unsupported",
                )

    def test_orchestrator_hosted_requires_native_orchestrator_true(self):
        self.assertInvalid(
            {"dispatcher_binding": "orchestrator-hosted"},
            "t9",
            "orchestration.dispatcher_binding",
            "requires native_orchestrator = true",
        )
        self.assertInvalid(
            {
                "native_orchestrator": False,
                "dispatcher_binding": "orchestrator-hosted",
            },
            "t9",
            "orchestration.dispatcher_binding",
            "requires native_orchestrator = true",
        )


# ---------------------------------------------------------------------------
# TestSubagentPolicy (owner decision 2026-11-30, GitHub issue #3):
# `subagents` is a project-level opt-in declared in the scenario block;
# fail-closed — anything not declared "enabled" resolves to disabled.
# ---------------------------------------------------------------------------
class TestSubagentPolicy(unittest.TestCase):
    """Part A: scenario `subagents` policy validation and resolver."""

    # -- scenario section validation ----------------------------------------

    def test_scenario_without_subagents_key_stays_valid(self):
        errors = verify_identity.validate_scenario_section(
            {"profile": "active_development", "delegation_level": "controlled"}
        )
        self.assertEqual(errors, [])

    def test_enabled_disabled_and_null_are_valid(self):
        for value in ("enabled", "disabled", None):
            with self.subTest(value=value):
                errors = verify_identity.validate_scenario_section(
                    {"profile": "active_development", "subagents": value}
                )
                self.assertEqual(
                    errors, [], f"subagents={value!r} must be valid"
                )

    def test_invalid_subagents_values_refused_and_message_names_field(self):
        for value in ("yes", "ENABLED", "", 1, True, ["enabled"]):
            with self.subTest(value=value):
                errors = verify_identity.validate_scenario_section(
                    {"profile": "active_development", "subagents": value}
                )
                self.assertTrue(
                    errors, f"subagents={value!r} must be refused"
                )
                self.assertTrue(
                    any("subagents" in err for err in errors),
                    f"error message must name the field; got: {errors}",
                )

    # -- resolver outcomes ---------------------------------------------------

    def test_resolver_enabled_when_declared_enabled(self):
        self.assertEqual(
            verify_identity.resolve_subagent_policy(
                {"scenario": {"subagents": "enabled"}}
            ),
            {"policy": "enabled", "source": "registry"},
        )

    def test_resolver_disabled_when_declared_disabled(self):
        self.assertEqual(
            verify_identity.resolve_subagent_policy(
                {"scenario": {"subagents": "disabled"}}
            ),
            {"policy": "disabled", "source": "registry"},
        )

    def test_resolver_fail_closed_to_default_when_not_declared(self):
        cases = (
            {},
            {"scenario": {}},
            {"scenario": {"subagents": None}},
            {"scenario": {"profile": "active_development"}},
            {"scenario": "not-a-dict"},
            None,
        )
        for registry in cases:
            with self.subTest(registry=registry):
                self.assertEqual(
                    verify_identity.resolve_subagent_policy(registry),
                    {"policy": "disabled", "source": "default"},
                    f"registry={registry!r} must resolve disabled/default",
                )


class TestHandoffRelayPolicy(unittest.TestCase):
    """Scenario `handoff_relay` policy (owner decision 2026-12-01): the relay
    skill is opt-in per project — absent means disabled, fail-closed."""

    def test_scenario_without_handoff_relay_key_stays_valid(self):
        errors = verify_identity.validate_scenario_section(
            {"profile": "active_development", "delegation_level": "controlled"}
        )
        self.assertEqual(errors, [])

    def test_enabled_disabled_and_null_are_valid(self):
        for value in ("enabled", "disabled", None):
            with self.subTest(value=value):
                errors = verify_identity.validate_scenario_section(
                    {"profile": "active_development", "handoff_relay": value}
                )
                self.assertEqual(errors, [], f"handoff_relay={value!r} must be valid")

    def test_invalid_handoff_relay_values_refused_and_message_names_field(self):
        for value in ("yes", "ENABLED", "", 1, True, ["enabled"]):
            with self.subTest(value=value):
                errors = verify_identity.validate_scenario_section(
                    {"profile": "active_development", "handoff_relay": value}
                )
                self.assertTrue(errors, f"handoff_relay={value!r} must be refused")
                self.assertTrue(
                    any("handoff_relay" in err for err in errors),
                    f"error message must name the field; got: {errors}",
                )

    def test_resolver_enabled_when_declared_enabled(self):
        self.assertEqual(
            verify_identity.resolve_handoff_relay_policy(
                {"scenario": {"handoff_relay": "enabled"}}
            ),
            {"policy": "enabled", "source": "registry"},
        )

    def test_resolver_disabled_when_declared_disabled(self):
        self.assertEqual(
            verify_identity.resolve_handoff_relay_policy(
                {"scenario": {"handoff_relay": "disabled"}}
            ),
            {"policy": "disabled", "source": "registry"},
        )

    def test_resolver_fail_closed_to_default_when_not_declared(self):
        cases = (
            {},
            {"scenario": {}},
            {"scenario": {"handoff_relay": None}},
            {"scenario": {"profile": "active_development"}},
            {"scenario": "not-a-dict"},
            None,
        )
        for registry in cases:
            with self.subTest(registry=registry):
                self.assertEqual(
                    verify_identity.resolve_handoff_relay_policy(registry),
                    {"policy": "disabled", "source": "default"},
                    f"registry={registry!r} must resolve disabled/default",
                )


class TestAntigravityConversationCheck(unittest.TestCase):
    """Lane N3 item 1: --check inside an Antigravity conversation of an
    antigravity installation resolves the conversation id and reports the actor;
    for every other harness, and when ANTIGRAVITY_CONVERSATION_ID is absent,
    --check is unchanged. No live Antigravity call."""

    CONV_ID = "891c42af-9268-4ddd-a8ad-0d37c6dcb8d8"
    AG_ACTOR = "vlv-code/meta-project::antigravity::ag-main::agent-dev-lead"

    def _build_repo(self, root: Path, conv_id: str, *, orchestration: dict | None = None) -> None:
        agents = root / ".agents"
        agents.mkdir(parents=True, exist_ok=True)
        reg = json.loads(json.dumps(SAMPLE_VALID_REGISTRY))
        if orchestration is None:
            reg["installations"]["ag-main"]["orchestration"] = {
                "native_orchestrator": True,
                "dispatcher_binding": "orchestrator-hosted",
            }
        elif orchestration:
            reg["installations"]["ag-main"]["orchestration"] = orchestration
        (agents / "meta-project.json").write_text(
            json.dumps(reg, indent=2), encoding="utf-8"
        )
        profile_dir = agents / "team" / "agent-dev-lead"
        profile_dir.mkdir(parents=True, exist_ok=True)
        (profile_dir / "profile.md").write_text(SAMPLE_ACTIVE_PROFILE, encoding="utf-8")
        report_dir = agents / "reports" / "ag-main" / "manage"
        report_dir.mkdir(parents=True, exist_ok=True)
        report = {
            "schema_version": "1.1.0",
            "report_type": "manage",
            "project_id": "vlv-code/meta-project",
            "installation_id": "ag-main",
            "harness_id": "antigravity",
            "actor_id": self.AG_ACTOR,
            "run_id": "manage-n3-ag-1",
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
        (report_dir / "manage-n3-ag-1.json").write_text(
            json.dumps(report, ensure_ascii=False), encoding="utf-8"
        )

    def _run_check(self, root: Path, conv_id_env):
        env = os.environ.copy()
        for var in ("ANTIGRAVITY_AGENT", "ZCODE_AGENT", "CURSOR_AGENT", "CLAUDE_CODE", "CODEX_AGENT"):
            env.pop(var, None)
        if conv_id_env is None:
            env.pop("ANTIGRAVITY_CONVERSATION_ID", None)
        else:
            env["ANTIGRAVITY_CONVERSATION_ID"] = conv_id_env
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), "--check", "--repo-root", str(root)],
            capture_output=True,
            text=True, encoding="utf-8",
            env=env,
        )

    def test_check_resolves_a_recorded_conversation_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build_repo(root, self.CONV_ID)
            res = self._run_check(root, self.CONV_ID)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn(self.AG_ACTOR, res.stdout)

    def test_check_fails_closed_on_an_unrecorded_conversation_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build_repo(root, self.CONV_ID)
            res = self._run_check(root, "00000000-0000-0000-0000-000000000000")
            self.assertEqual(res.returncode, 1)
            self.assertIn("conversation", (res.stderr + res.stdout).lower())

    def test_check_is_unchanged_without_the_conversation_variable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build_repo(root, self.CONV_ID)
            res = self._run_check(root, None)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("Identity verification passed", res.stdout)

    def test_check_skips_conversation_resolution_on_standalone_antigravity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build_repo(
                root,
                self.CONV_ID,
                orchestration={"native_orchestrator": False, "dispatcher_binding": "standalone"},
            )
            res = self._run_check(root, "00000000-0000-0000-0000-000000000000")
            self.assertEqual(res.returncode, 0, f"stderr={res.stderr}\nstdout={res.stdout}")
            self.assertIn("Identity verification passed", res.stdout)
            self.assertNotIn("IDENTITY_UNRESOLVED", res.stderr)

    def test_check_skips_conversation_resolution_when_orchestration_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build_repo(root, self.CONV_ID, orchestration={})
            res = self._run_check(root, "00000000-0000-0000-0000-000000000000")
            self.assertEqual(res.returncode, 0, f"stderr={res.stderr}\nstdout={res.stdout}")
            self.assertIn("Identity verification passed", res.stdout)
            self.assertNotIn("IDENTITY_UNRESOLVED", res.stderr)
            self.assertNotIn(self.AG_ACTOR, res.stdout)


class TestCheckActorAndJsonOutput(unittest.TestCase):
    """Assignment 9, Lane F1: --check --actor runs full registry validation,
    actor admission, AND Antigravity conversation resolution/matching; --json
    emits a single JSON object across --check, --actor, and --check --actor."""

    CONV_LEAD = "891c42af-9268-4ddd-a8ad-0d37c6dcb8d8"
    CONV_GUARD = "991c42af-9268-4ddd-a8ad-0d37c6dcb8d9"
    AG_LEAD = "vlv-code/meta-project::antigravity::ag-main::agent-dev-lead"
    AG_GUARD = "vlv-code/meta-project::antigravity::ag-main::agent-quality-guardian"

    def _build_repo(self, root: Path, *, break_profile: bool = False) -> None:
        agents = root / ".agents"
        agents.mkdir(parents=True, exist_ok=True)
        reg = json.loads(json.dumps(SAMPLE_VALID_REGISTRY))
        reg["installations"]["ag-main"]["orchestration"] = {
            "native_orchestrator": True,
            "dispatcher_binding": "orchestrator-hosted",
        }
        reg["roles"]["agent-quality-guardian"] = {
            "description": "Quality Guardian",
            "bindings": {
                "ag-main": {
                    "actor_id": self.AG_GUARD,
                    "status": "active",
                    "profile_path": ".agents/team/agent-quality-guardian/profile.md",
                }
            },
        }
        (agents / "meta-project.json").write_text(json.dumps(reg, indent=2), encoding="utf-8")

        lead_dir = agents / "team" / "agent-dev-lead"
        lead_dir.mkdir(parents=True, exist_ok=True)
        (lead_dir / "profile.md").write_text(SAMPLE_ACTIVE_PROFILE, encoding="utf-8")

        guard_dir = agents / "team" / "agent-quality-guardian"
        guard_dir.mkdir(parents=True, exist_ok=True)
        if not break_profile:
            (guard_dir / "profile.md").write_text(
                f"---\nrole_id: agent-quality-guardian\nactor_id: {self.AG_GUARD}\n---\n# Guardian\n",
                encoding="utf-8",
            )

        report_dir = agents / "reports" / "ag-main" / "manage"
        report_dir.mkdir(parents=True, exist_ok=True)
        report = {
            "schema_version": "1.1.0",
            "report_type": "manage",
            "project_id": "vlv-code/meta-project",
            "installation_id": "ag-main",
            "harness_id": "antigravity",
            "actor_id": self.AG_LEAD,
            "run_id": "manage-f1-1",
            "init_run_id": "init-f1-1",
            "status": "completed",
            "git_state": {"is_clean": True, "commit_sha": "unknown", "branch": "dev"},
            "scenario": {"profile": "active_development"},
            "roles": {
                "preserved": [],
                "created": ["agent-dev-lead", "agent-quality-guardian"],
                "adapted": [],
                "archived": [],
            },
            "bindings": {
                "agent-dev-lead": {
                    "ag-main": {
                        "actor_id": self.AG_LEAD,
                        "status": "active",
                        "profile_path": ".agents/team/agent-dev-lead/profile.md",
                    }
                },
                "agent-quality-guardian": {
                    "ag-main": {
                        "actor_id": self.AG_GUARD,
                        "status": "active",
                        "profile_path": ".agents/team/agent-quality-guardian/profile.md",
                    }
                },
            },
            "launch": {
                "binding": "orchestrator-hosted",
                "models": {"agent-dev-lead": "m", "agent-quality-guardian": "m"},
                "roles": {
                    "agent-dev-lead": {
                        "session_id": self.CONV_LEAD,
                        "model": "m",
                        "activation": "verified",
                        "attempts": 1,
                        "detail": f"ACTIVATED | {self.AG_LEAD}",
                    },
                    "agent-quality-guardian": {
                        "session_id": self.CONV_GUARD,
                        "model": "m",
                        "activation": "verified",
                        "attempts": 1,
                        "detail": f"ACTIVATED | {self.AG_GUARD}",
                    },
                },
            },
        }
        (report_dir / "manage-f1-1.json").write_text(
            json.dumps(report, ensure_ascii=False), encoding="utf-8"
        )

    def _run(self, root: Path, args: list[str], conv_id_env: str | None) -> subprocess.CompletedProcess:
        env = os.environ.copy()
        for var in ("ANTIGRAVITY_AGENT", "ZCODE_AGENT", "CURSOR_AGENT", "CLAUDE_CODE", "CODEX_AGENT"):
            env.pop(var, None)
        if conv_id_env is None:
            env.pop("ANTIGRAVITY_CONVERSATION_ID", None)
        else:
            env["ANTIGRAVITY_CONVERSATION_ID"] = conv_id_env
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *args, "--repo-root", str(root)],
            capture_output=True,
            text=True, encoding="utf-8",
            env=env,
        )

    def test_check_actor_fails_on_broken_registry_even_when_actor_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build_repo(root, break_profile=True)
            res = self._run(root, ["--check", "--actor", self.AG_LEAD], None)
            self.assertEqual(res.returncode, 1, f"expected rc=1 on broken registry: {res.stdout}")
            self.assertIn("IDENTITY_UNRESOLVED", res.stderr)

    def test_check_actor_fails_on_unresolved_conversation_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build_repo(root)
            res = self._run(
                root,
                ["--check", "--actor", self.AG_LEAD],
                "00000000-0000-0000-0000-000000000000",
            )
            self.assertEqual(res.returncode, 1, f"expected rc=1 on unresolved conv id: {res.stdout}")
            self.assertIn("IDENTITY_UNRESOLVED", res.stderr)

    def test_check_actor_fails_on_mismatched_conversation_actor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build_repo(root)
            res = self._run(root, ["--check", "--actor", self.AG_LEAD], self.CONV_GUARD)
            self.assertEqual(res.returncode, 1, f"expected rc=1 on mismatched actor: {res.stdout}")
            self.assertIn("IDENTITY_UNRESOLVED", res.stderr)

    def test_check_actor_passes_when_registry_and_conversation_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build_repo(root)
            res = self._run(root, ["--check", "--actor", self.AG_LEAD], self.CONV_LEAD)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn(self.AG_LEAD, res.stdout)
            self.assertIn("Identity verification passed", res.stdout)

    def test_json_output_for_check_actor_and_combined_pass_and_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build_repo(root)

            for args, conv, expected_rc, expected_conv_resolved in [
                (["--check", "--json"], None, 0, False),
                (["--check", "--json"], self.CONV_LEAD, 0, True),
                (["--actor", self.AG_LEAD, "--json"], None, 0, False),
                (["--check", "--actor", self.AG_LEAD, "--json"], self.CONV_LEAD, 0, True),
                (["--check", "--actor", self.AG_LEAD, "--json"], self.CONV_GUARD, 1, False),
                (["--actor", "bad::actor", "--json"], None, 1, False),
            ]:
                with self.subTest(args=args, conv=conv):
                    res = self._run(root, args, conv)
                    self.assertEqual(res.returncode, expected_rc, f"stderr={res.stderr}\nstdout={res.stdout}")
                    payload = json.loads(res.stdout)
                    for key in ("ok", "errors", "actor_id", "role_id", "installation_id", "status", "conversation_resolved"):
                        self.assertIn(key, payload)
                    self.assertEqual(payload["ok"], expected_rc == 0)
                    self.assertEqual(payload["conversation_resolved"], expected_conv_resolved)
                    if expected_rc == 0:
                        self.assertEqual(payload["errors"], [])
                    else:
                        self.assertTrue(payload["errors"])


class TestAdmissionRoutingSource(unittest.TestCase):
    """W10 (Assignment 53, ruling 3): evaluate_actor_admission IS the one
    admission decision — every CLI consumer routes through it. The
    characterization pin: green on HEAD by design where the routing holds
    (the A48 additive-guard precedent, disclosed not hidden)."""

    CONSUMERS = (
        "record_step.py",
        "handoff_channel.py",
        "manage_reports.py",
        "update_meta_project.py",
        "_update_merge.py",
        "_report_intake.py",
    )

    def test_every_consumer_routes_through_the_shared_admission(self):
        offenders = []
        for name in self.CONSUMERS:
            text = (REPO_ROOT / "scripts" / name).read_text(encoding="utf-8")
            if "evaluate_actor_admission" not in text:
                offenders.append(f"{name}: no evaluate_actor_admission reference")
        self.assertEqual(
            offenders,
            [],
            "admission consumers not routing through "
            "verify_identity.evaluate_actor_admission",
        )

    def test_no_private_copy_of_the_admission_decision(self):
        offenders = []
        for py_file in sorted((REPO_ROOT / "scripts").glob("*.py")):
            if py_file.name == "verify_identity.py":
                continue
            for line in py_file.read_text(encoding="utf-8").splitlines():
                if line.lstrip().startswith("def evaluate_actor_admission"):
                    offenders.append(f"{py_file.name}: defines its own admission")
        self.assertEqual(
            offenders,
            [],
            "a private copy of the admission decision outside verify_identity",
        )


if __name__ == "__main__":
    unittest.main()
