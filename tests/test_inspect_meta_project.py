#!/usr/bin/env python3
"""Canonical domain test suite for inspect_meta_project (scripts/inspect_meta_project.py).

Consolidated in Wave T (Lane T2) from:
- tests/test_inspect_meta_project.py
- tests/test_gwave_i.py
- tests/test_jwave_q.py
- tests/test_lwave_topology.py

Zero-dependency: Python 3.10+ stdlib only.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import inspect_meta_project
from scripts._adapters.harness import detect_host_harness
from scripts.inspect_meta_project import (
    FACTS_DIGEST_VERSION,
    compute_facts_digest,
    detect_cross_harness_divergence,
    format_human_report,
    inspect_repository,
)
from scripts.verify_identity import (
    validate_identity_registry,
)

SCRIPT_PATH = REPO_ROOT / "scripts" / "inspect_meta_project.py"
SLICE_PATHS = (
    ".agents/project_knowledge/architecture.md",
    ".agents/project_knowledge/boundaries.md",
    ".agents/project_knowledge/weak_spots.md",
    ".agents/project_knowledge/observations.md",
    ".agents/project_knowledge/tasks.md",
    ".agents/meta-project.json",
)

PROJECT_ID = "acme/app"
HARNESS = "zcode"
INSTALLATION = "t9"
ACTOR_ID = f"{PROJECT_ID}::{HARNESS}::{INSTALLATION}::agent-dev-lead"
_ABSENT = object()


def _write_minimal_metaproject(
    root: Path, active_harness: str = "antigravity", active_installation: str = "ag-main"
) -> None:
    agents_md = root / "AGENTS.md"
    agents_md.write_text(
        "# Project Passport: Test\n## 1. Concept, Principles, and North Stars\n"
        "## 3. Directive Meta-Knowledge Protocol\n## 6. Project Agent Team & Multi-Harness Identity\n",
        encoding="utf-8",
    )
    pk = root / ".agents" / "project_knowledge"
    pk.mkdir(parents=True)
    (pk / "boundaries.md").write_text("# Responsibility Zones\n## Green Zone\n- src/**\n", encoding="utf-8")
    (pk / "tasks.md").write_text("# Tasks\n- [x] Step 1\n", encoding="utf-8")
    (pk / "observations.md").write_text("# Obs\n| Date | Cat | Comp | Obs | Sol |\n", encoding="utf-8")
    (pk / "architecture.md").write_text("# Architecture\n", encoding="utf-8")
    (pk / "weak_spots.md").write_text("# Weak spots\n", encoding="utf-8")

    scripts_dir = root / "scripts"
    scripts_dir.mkdir(parents=True)
    (scripts_dir / "check_boundaries.py").write_text("#!/usr/bin/env python3\n", encoding="utf-8")
    (scripts_dir / "verify_identity.py").write_text("#!/usr/bin/env python3\n", encoding="utf-8")

    skills_dir = root / ".agents" / "skills" / "record-observation"
    skills_dir.mkdir(parents=True)
    (skills_dir / "SKILL.md").write_text("---\nname: record-observation\n---\n# Skill\n", encoding="utf-8")

    team_dir = root / ".agents" / "team" / "agent-dev-lead"
    team_dir.mkdir(parents=True)
    (team_dir / "profile.md").write_text(
        f"---\nrole_id: agent-dev-lead\nharness_id: {active_harness}\n"
        f"installation_id: {active_installation}\nactor_id: vlv-code/test-project::{active_harness}::{active_installation}::agent-dev-lead\n---\n",
        encoding="utf-8",
    )

    registry = {
        "schema_version": "1.0.0",
        "project_id": "vlv-code/test-project",
        "installations": {
            active_installation: {
                "harness_id": active_harness,
                "status": "active",
                "description": "Active installation",
            },
            "zc-main": {
                "harness_id": "zcode",
                "status": "planned",
                "description": "Planned target",
            },
        },
        "roles": {
            "agent-dev-lead": {
                "description": "Dev Lead",
                "bindings": {
                    active_installation: {
                        "actor_id": f"vlv-code/test-project::{active_harness}::{active_installation}::agent-dev-lead",
                        "status": "active",
                        "profile_path": ".agents/team/agent-dev-lead/profile.md",
                    },
                    "zc-main": {
                        "actor_id": "vlv-code/test-project::zcode::zc-main::agent-dev-lead",
                        "status": "planned",
                        "profile_path": None,
                    },
                },
            }
        },
    }
    (root / ".agents" / "meta-project.json").write_text(json.dumps(registry, indent=2), encoding="utf-8")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_snapshot(root: Path) -> dict:
    snap = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            snap[str(p.relative_to(root))] = _sha256_file(p)
    return snap


def _make_fixture(root: Path, orchestration) -> None:
    agents_md = root / "AGENTS.md"
    agents_md.write_text(
        "# Project Passport: Test\n## 1. Concept, Principles, and North Stars\n"
        "## 3. Directive Meta-Knowledge Protocol\n## 6. Project Agent Team & Multi-Harness Identity\n",
        encoding="utf-8",
    )
    pk = root / ".agents" / "project_knowledge"
    pk.mkdir(parents=True)
    (pk / "boundaries.md").write_text(
        "# Responsibility Zones\n## Green Zone\n- src/**\n", encoding="utf-8"
    )
    (pk / "tasks.md").write_text("# Tasks\n- [x] Step 1\n", encoding="utf-8")
    (pk / "observations.md").write_text(
        "# Obs\n| Date | Cat | Comp | Obs | Sol |\n", encoding="utf-8"
    )
    (pk / "architecture.md").write_text("# Architecture\n", encoding="utf-8")
    (pk / "weak_spots.md").write_text("# Weak spots\n", encoding="utf-8")

    scripts_dir = root / "scripts"
    scripts_dir.mkdir(parents=True)
    (scripts_dir / "check_boundaries.py").write_text(
        "#!/usr/bin/env python3\n", encoding="utf-8"
    )
    (scripts_dir / "verify_identity.py").write_text(
        "#!/usr/bin/env python3\n", encoding="utf-8"
    )

    skills_dir = root / ".agents" / "skills" / "record-observation"
    skills_dir.mkdir(parents=True)
    (skills_dir / "SKILL.md").write_text(
        "---\nname: record-observation\n---\n# Skill\n", encoding="utf-8"
    )

    team_dir = root / ".agents" / "team" / "agent-dev-lead"
    team_dir.mkdir(parents=True)
    (team_dir / "profile.md").write_text(
        f"---\nrole_id: agent-dev-lead\nharness_id: {HARNESS}\n"
        f"installation_id: {INSTALLATION}\nactor_id: {ACTOR_ID}\n---\n",
        encoding="utf-8",
    )

    installation = {
        "harness_id": HARNESS,
        "status": "active",
        "description": "Active installation",
    }
    if orchestration is not _ABSENT:
        installation["orchestration"] = orchestration
    registry = {
        "schema_version": "1.1.0",
        "project_id": PROJECT_ID,
        "installations": {
            INSTALLATION: installation,
            "zc-main": {
                "harness_id": "zcode",
                "status": "planned",
                "description": "Planned target",
            },
        },
        "roles": {
            "agent-dev-lead": {
                "description": "Dev Lead",
                "bindings": {
                    INSTALLATION: {
                        "actor_id": ACTOR_ID,
                        "status": "active",
                        "profile_path": ".agents/team/agent-dev-lead/profile.md",
                    },
                    "zc-main": {
                        "actor_id": f"{PROJECT_ID}::zcode::zc-main::agent-dev-lead",
                        "status": "planned",
                        "profile_path": None,
                    },
                },
            }
        },
    }
    (root / ".agents" / "meta-project.json").write_text(
        json.dumps(registry, indent=2), encoding="utf-8"
    )


# ---------------------------------------------------------------------------
# TestInspectMetaProject (from tests/test_inspect_meta_project.py)
# ---------------------------------------------------------------------------
class TestInspectMetaProject(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="test_inspect_")
        self.root = Path(self.test_dir)
        self.script_path = (
            Path(__file__).resolve().parent.parent / "scripts" / "inspect_meta_project.py"
        )

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def run_inspect(self, args=None, cwd=None, env=None):
        cmd = [sys.executable, str(self.script_path)]
        if args:
            cmd.extend(args)
        proc = subprocess.run(
            cmd,
            cwd=cwd or str(self.root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
        )
        return proc

    # -------------------------------------------------------------------------
    # State 1: NONE
    # -------------------------------------------------------------------------
    def test_state_none_on_empty_repo(self):
        proc = self.run_inspect(["--repo-root", str(self.root), "--json"])
        self.assertEqual(proc.returncode, 0, f"Stderr: {proc.stderr}")
        data = json.loads(proc.stdout)
        self.assertEqual(data["state"], "NONE")
        self.assertEqual(data["recommended_action"], "scaffold_clean")
        self.assertEqual(data["capabilities"]["read_instructions"]["status"], "unavailable")

    # -------------------------------------------------------------------------
    # State 2: FOREIGN_RULES
    # -------------------------------------------------------------------------
    def test_state_foreign_rules_with_claude_or_cursor(self):
        (self.root / "CLAUDE.md").write_text("# Project rules\nDo this and that.", encoding="utf-8")
        proc = self.run_inspect(["--repo-root", str(self.root), "--json"])
        self.assertEqual(proc.returncode, 0)
        data = json.loads(proc.stdout)
        self.assertEqual(data["state"], "FOREIGN_RULES")
        self.assertEqual(data["recommended_action"], "preserve_and_merge")
        self.assertIn("CLAUDE.md", data["foreign_instructions"])

    def test_state_foreign_rules_with_non_metaproject_agents_md(self):
        (self.root / "AGENTS.md").write_text("# Generic Agent Instructions\nSome instructions.", encoding="utf-8")
        proc = self.run_inspect(["--repo-root", str(self.root), "--json"])
        self.assertEqual(proc.returncode, 0)
        data = json.loads(proc.stdout)
        self.assertEqual(data["state"], "FOREIGN_RULES")
        self.assertEqual(data["recommended_action"], "preserve_and_merge")

    # -------------------------------------------------------------------------
    # Helper to scaffold minimal Meta-Project structure
    # -------------------------------------------------------------------------
    def _create_minimal_metaproject(self, active_harness="antigravity", active_installation="ag-main"):
        _write_minimal_metaproject(self.root, active_harness, active_installation)
    # -------------------------------------------------------------------------
    # State 3: HEALTHY_REGISTERED
    # -------------------------------------------------------------------------
    def test_state_healthy_registered(self):
        self._create_minimal_metaproject()
        proc = self.run_inspect(
            ["--repo-root", str(self.root), "--harness", "antigravity", "--installation", "ag-main", "--json"]
        )
        self.assertEqual(proc.returncode, 0, f"Stderr: {proc.stderr}")
        data = json.loads(proc.stdout)
        self.assertEqual(data["state"], "HEALTHY_REGISTERED")
        self.assertEqual(data["recommended_action"], "pass_through")
        self.assertEqual(data["capabilities"]["read_instructions"]["status"], "available")
        self.assertEqual(data["capabilities"]["local_checks"]["status"], "available")
        self.assertEqual(data["capabilities"]["roles"]["status"], "available")
        self.assertEqual(data["capabilities"]["skills"]["status"], "available")

    # -------------------------------------------------------------------------
    # State 4: HEALTHY_NEW_HARNESS
    # -------------------------------------------------------------------------
    def test_state_healthy_new_harness_planned_or_unregistered(self):
        self._create_minimal_metaproject()
        # Query for zcode (which is planned)
        proc = self.run_inspect(
            ["--repo-root", str(self.root), "--harness", "zcode", "--installation", "zc-main", "--json"]
        )
        self.assertEqual(proc.returncode, 0)
        data = json.loads(proc.stdout)
        self.assertEqual(data["state"], "HEALTHY_NEW_HARNESS")
        self.assertEqual(data["recommended_action"], "bind_harness")

        # Query for completely unmentioned harness
        proc2 = self.run_inspect(
            ["--repo-root", str(self.root), "--harness", "custom-harness", "--installation", "cust-1", "--json"]
        )
        self.assertEqual(proc2.returncode, 0)
        data2 = json.loads(proc2.stdout)
        self.assertEqual(data2["state"], "HEALTHY_NEW_HARNESS")
        self.assertEqual(data2["recommended_action"], "bind_harness")

    # -------------------------------------------------------------------------
    # State 5: LEGACY_UNREGISTERED
    # -------------------------------------------------------------------------
    def test_state_legacy_unregistered_missing_meta_project_json(self):
        self._create_minimal_metaproject()
        # Remove registry file
        (self.root / ".agents" / "meta-project.json").unlink()
        proc = self.run_inspect(["--repo-root", str(self.root), "--json"])
        self.assertEqual(proc.returncode, 0)
        data = json.loads(proc.stdout)
        self.assertEqual(data["state"], "LEGACY_UNREGISTERED")
        self.assertEqual(data["recommended_action"], "adopt_legacy")

    # -------------------------------------------------------------------------
    # State 6: PARTIAL_CORRUPTED
    # -------------------------------------------------------------------------
    def test_state_partial_corrupted_missing_boundaries(self):
        self._create_minimal_metaproject()
        (self.root / ".agents" / "project_knowledge" / "boundaries.md").unlink()
        proc = self.run_inspect(["--repo-root", str(self.root), "--json"])
        self.assertEqual(proc.returncode, 0)
        data = json.loads(proc.stdout)
        self.assertEqual(data["state"], "PARTIAL_CORRUPTED")
        self.assertEqual(data["recommended_action"], "diagnose_and_repair")
        self.assertIn(".agents/project_knowledge/boundaries.md", data["missing_components"])

    # -------------------------------------------------------------------------
    # Lane D (defect 08): a missing canonical knowledge slice is never HEALTHY_*
    # — PARTIAL_CORRUPTED with the absent file named in missing_components and
    # a restore-from-Git-first recommendation. The adversarial lock (all five
    # present keeps today's verdict) is test_state_healthy_registered above;
    # the scenario tables know no scenario that legitimately lacks a slice
    # (init materializes all five in every scenario — verified against
    # skills/init-meta-project/references/scenarios.md and the scenario
    # validation tables), so nothing is exempt.
    # -------------------------------------------------------------------------
    def _assert_missing_slice_is_visible(self, name):
        (self.root / ".agents" / "project_knowledge" / name).unlink()
        proc = self.run_inspect(["--repo-root", str(self.root), "--json"])
        self.assertEqual(proc.returncode, 0, f"stderr: {proc.stderr}")
        data = json.loads(proc.stdout)
        self.assertNotIn("HEALTHY", data["state"])
        self.assertEqual(data["state"], "PARTIAL_CORRUPTED")
        self.assertEqual(data["recommended_action"], "diagnose_and_repair")
        rel = f".agents/project_knowledge/{name}"
        self.assertIn(rel, data["missing_components"])
        rec = (data.get("recommendation") or "").lower()
        self.assertIn("git", rec, "the recommendation must offer Git restore first")
        self.assertIn("restore", rec)

    def test_state_partial_corrupted_missing_architecture(self):
        self._create_minimal_metaproject()
        self._assert_missing_slice_is_visible("architecture.md")

    def test_state_partial_corrupted_missing_weak_spots(self):
        self._create_minimal_metaproject()
        self._assert_missing_slice_is_visible("weak_spots.md")

    def test_state_partial_corrupted_missing_observations(self):
        self._create_minimal_metaproject()
        self._assert_missing_slice_is_visible("observations.md")

    def test_state_partial_corrupted_missing_tasks(self):
        self._create_minimal_metaproject()
        (self.root / ".agents" / "project_knowledge" / "tasks.md").unlink()
        proc = self.run_inspect(["--repo-root", str(self.root), "--json"])
        self.assertEqual(proc.returncode, 0, f"stderr: {proc.stderr}")
        data = json.loads(proc.stdout)
        self.assertEqual(data["state"], "PARTIAL_CORRUPTED")
        self.assertIn(".agents/project_knowledge/tasks.md", data["missing_components"])
        # --facts-digest keeps its nulls: the absent slice hashes as null and
        # the state change never leaks into the locked digest key set.
        proc_d = self.run_inspect(["--repo-root", str(self.root), "--facts-digest"])
        self.assertEqual(proc_d.returncode, 0, f"stderr: {proc_d.stderr}")
        digest = json.loads(proc_d.stdout)
        self.assertIsNone(digest["slices"][".agents/project_knowledge/tasks.md"])
        self.assertEqual(
            sorted(digest.keys()),
            ["capabilities", "facts_digest_version", "harness", "installation", "slices", "state"],
        )

    # -------------------------------------------------------------------------
    # Lane D (defect 12): the first run inside the distribution — plugin.json
    # present, no registry — the report carries a distribution_notice; a
    # genuine legacy installation (no plugin.json) is unchanged.
    # -------------------------------------------------------------------------
    def test_state_legacy_carries_distribution_notice_with_plugin_json(self):
        self._create_minimal_metaproject()
        (self.root / ".agents" / "meta-project.json").unlink()
        (self.root / "plugin.json").write_text(
            json.dumps({"name": "meta-project"}), encoding="utf-8"
        )
        proc = self.run_inspect(["--repo-root", str(self.root), "--json"])
        self.assertEqual(proc.returncode, 0, f"stderr: {proc.stderr}")
        data = json.loads(proc.stdout)
        self.assertEqual(data["state"], "LEGACY_UNREGISTERED")
        self.assertEqual(data["recommended_action"], "adopt_legacy")
        notice = data.get("distribution_notice")
        self.assertTrue(notice, "the distribution checkout must carry the notice")
        self.assertIn("target repository", notice)

    def test_state_legacy_without_plugin_json_has_no_distribution_notice(self):
        self._create_minimal_metaproject()
        (self.root / ".agents" / "meta-project.json").unlink()
        proc = self.run_inspect(["--repo-root", str(self.root), "--json"])
        self.assertEqual(proc.returncode, 0, f"stderr: {proc.stderr}")
        data = json.loads(proc.stdout)
        self.assertEqual(data["state"], "LEGACY_UNREGISTERED")
        self.assertEqual(data["recommended_action"], "adopt_legacy")
        self.assertFalse(data.get("distribution_notice"))

    def test_state_partial_corrupted_malformed_json_registry(self):
        self._create_minimal_metaproject()
        (self.root / ".agents" / "meta-project.json").write_text("{ malformed json", encoding="utf-8")
        proc = self.run_inspect(["--repo-root", str(self.root), "--json"])
        self.assertEqual(proc.returncode, 0)
        data = json.loads(proc.stdout)
        self.assertEqual(data["state"], "PARTIAL_CORRUPTED")
        self.assertEqual(data["recommended_action"], "diagnose_and_repair")

    # -------------------------------------------------------------------------
    # State 7: INCOMPATIBLE_SCHEMA
    # -------------------------------------------------------------------------
    def test_state_incompatible_schema(self):
        self._create_minimal_metaproject()
        registry = json.loads((self.root / ".agents" / "meta-project.json").read_text(encoding="utf-8"))
        registry["schema_version"] = "99.0.0"
        (self.root / ".agents" / "meta-project.json").write_text(json.dumps(registry), encoding="utf-8")

        proc = self.run_inspect(["--repo-root", str(self.root), "--json"])
        self.assertEqual(proc.returncode, 0)
        data = json.loads(proc.stdout)
        self.assertEqual(data["state"], "INCOMPATIBLE_SCHEMA")
        self.assertEqual(data["recommended_action"], "read_only_fallback")

    # -------------------------------------------------------------------------
    # Git Worktree Support
    # -------------------------------------------------------------------------
    def test_git_worktree_detection(self):
        # Emulate git worktree by creating a .git file pointing to a gitdir
        main_git = self.root / ".main_repo" / ".git"
        main_git.mkdir(parents=True)
        worktree_dir = self.root / "worktree1"
        worktree_dir.mkdir(parents=True)
        (worktree_dir / ".git").write_text(f"gitdir: {main_git}/worktrees/worktree1\n", encoding="utf-8")

        proc = self.run_inspect(["--repo-root", str(worktree_dir), "--json"])
        self.assertEqual(proc.returncode, 0)
        data = json.loads(proc.stdout)
        self.assertTrue(data["is_git_worktree"])

    # -------------------------------------------------------------------------
    # Zero-Write Invariant (Survey-First)
    # -------------------------------------------------------------------------
    def test_zero_write_side_effect_invariant(self):
        self._create_minimal_metaproject()

        def snapshot_dir(path: Path):
            files = {}
            for p in path.rglob("*"):
                if p.is_file():
                    files[str(p.relative_to(path))] = (p.stat().st_size, p.stat().st_mtime_ns)
            return files

        initial_snapshot = snapshot_dir(self.root)

        # Run inspect in read-only and standard mode
        proc = self.run_inspect(["--repo-root", str(self.root), "--read-only", "--json"])
        self.assertEqual(proc.returncode, 0)

        proc2 = self.run_inspect(["--repo-root", str(self.root)])
        self.assertEqual(proc2.returncode, 0)

        post_snapshot = snapshot_dir(self.root)
        self.assertEqual(initial_snapshot, post_snapshot, "Survey phase must produce 0 file modifications or locks.")

    # -------------------------------------------------------------------------
    # Scenario and Latest Init Report Inspection
    # -------------------------------------------------------------------------
    def test_inspector_surfaces_agreed_scenario_and_latest_init_report(self):
        self._create_minimal_metaproject()

        # Update meta-project.json with schema 1.1.0 and scenario block
        registry_path = self.root / ".agents" / "meta-project.json"
        with open(registry_path, "r", encoding="utf-8") as f:
            registry = json.load(f)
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
        with open(registry_path, "w", encoding="utf-8") as f:
            json.dump(registry, f, indent=2)

        # Create latest init report
        reports_dir = self.root / ".agents" / "reports" / "ag-main" / "init"
        reports_dir.mkdir(parents=True, exist_ok=True)
        report_data = {
            "schema_version": "1.0.0",
            "report_type": "init",
            "project_id": "vlv-code/meta-project",
            "installation_id": "ag-main",
            "harness_id": "antigravity",
            "actor_id": "vlv-code/meta-project::antigravity::ag-main::agent-dev-lead",
            "run_id": "20261115T005300Z-a1b2c3d4",
            "created_at": "2026-11-15T00:53:00Z",
            "status": "completed",
            "git_state": {"commit_sha": "abc", "branch": "main", "is_clean": True, "modified_files": []},
            "scenario": registry["scenario"],
            "next_step_readiness": {"ready_for_manage": True},
        }
        report_file = reports_dir / "20261115T005300Z-a1b2c3d4.json"
        with open(report_file, "w", encoding="utf-8") as f:
            json.dump(report_data, f, indent=2)

        latest_pointer = reports_dir / "latest.json"
        with open(latest_pointer, "w", encoding="utf-8") as f:
            json.dump({
                "run_id": "20261115T005300Z-a1b2c3d4",
                "status": "completed",
                "created_at": "2026-11-15T00:53:00Z",
                "path": str(report_file.resolve()).replace("\\", "/"),
            }, f, indent=2)

        proc = self.run_inspect(["--repo-root", str(self.root), "--installation", "ag-main", "--json"])
        self.assertEqual(proc.returncode, 0)
        data = json.loads(proc.stdout)

        self.assertIn("scenario", data)
        self.assertEqual(data["scenario"]["profile"], "active_development")
        self.assertIn("latest_init_report", data)
        self.assertIsNotNone(data["latest_init_report"])
        self.assertEqual(data["latest_init_report"]["run_id"], "20261115T005300Z-a1b2c3d4")
        self.assertEqual(data["latest_init_report"]["status"], "completed")

    # -------------------------------------------------------------------------
    # Human-Readable CLI Output
    # -------------------------------------------------------------------------
    def test_human_readable_cli_output(self):
        self._create_minimal_metaproject()
        proc = self.run_inspect(["--repo-root", str(self.root)])
        self.assertEqual(proc.returncode, 0)
        self.assertIn("[Meta-Project Inspection Report]", proc.stdout)
        self.assertIn("State:", proc.stdout)
        self.assertIn("Capability Matrix:", proc.stdout)


    # -------------------------------------------------------------------------
    # Host Harness Detection & Runtime Safeguards
    # -------------------------------------------------------------------------
    def test_detect_host_harness_antigravity(self):
        for var in ("ANTIGRAVITY_AGENT", "ANTIGRAVITY_APP_DATA_DIR", "AGY_BROWSER_WS_URL"):
            with mock.patch.dict("os.environ", {var: "val"}, clear=True):
                self.assertEqual(detect_host_harness(), "antigravity", f"Failed for {var}")

    def test_detect_host_harness_zcode(self):
        for var in ("ZCODE_AGENT", "ZCODE_WORKSPACE"):
            with mock.patch.dict("os.environ", {var: "val"}, clear=True):
                self.assertEqual(detect_host_harness(), "zcode", f"Failed for {var}")

    def test_detect_host_harness_cursor(self):
        for var in ("CURSOR_AGENT", "CURSOR_TRACE", "CURSOR_VERSION"):
            with mock.patch.dict("os.environ", {var: "val"}, clear=True):
                self.assertEqual(detect_host_harness(), "cursor", f"Failed for {var}")

    def test_detect_host_harness_claude_code(self):
        for var in ("CLAUDE_CODE", "CLAUDE_PROJECT_DIR"):
            with mock.patch.dict("os.environ", {var: "val"}, clear=True):
                self.assertEqual(detect_host_harness(), "claude-code", f"Failed for {var}")

    def test_detect_host_harness_codex(self):
        # Mini-tail 2026-11-22: CODEX_HOME dropped — machine-scoped (user
        # installation leaks into any harness), attests nothing. The stricter
        # form lives in TestDetectHostHarness
        # (test_codex_home_alone_is_machine_noise_not_codex).
        for var in ("CODEX_AGENT",):
            with mock.patch.dict("os.environ", {var: "val"}, clear=True):
                self.assertEqual(detect_host_harness(), "codex", f"Failed for {var}")

    def test_detect_host_harness_none_when_empty(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertIsNone(detect_host_harness())

    def test_runtime_mismatch_warning(self):
        self._create_minimal_metaproject()
        with mock.patch.dict("os.environ", {"META_PROJECT_HOST_HARNESS": "antigravity"}, clear=True):
            # 1. Direct inspect_repository call — the detection result
            # arrives by injection (W12/Q-B): the explicit parameter wins
            # the resolution chain.
            report = inspect_repository(
                self.root,
                target_harness="zcode",
                target_installation="zc-main",
                detected_harness="antigravity",
            )
            self.assertIn("host_mismatch_warning", report["runtime_context"])
            expected_msg = "CLI flag --harness 'zcode' contradicts detected host environment 'antigravity'"
            self.assertEqual(report["runtime_context"]["host_mismatch_warning"], expected_msg)

            # 2. Reflected in format_human_report
            human_text = format_human_report(report)
            self.assertIn(expected_msg, human_text)
            self.assertIn("[WARNING]", human_text)

        # 3. Reflected on stderr via CLI run — the cross-process carrier of
        # the detection result is the environment seam (W12/Q-B).
        base_env = dict(os.environ)
        for k in list(base_env.keys()):
            if k.startswith(("ZCODE_", "CURSOR_", "CLAUDE_", "CODEX_")):
                del base_env[k]
        base_env["META_PROJECT_HOST_HARNESS"] = "antigravity"
        proc = self.run_inspect(
            ["--repo-root", str(self.root), "--harness", "zcode", "--installation", "zc-main"],
            env=base_env,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn(
            "CLI flag --harness 'zcode' contradicts detected host environment 'antigravity'",
            proc.stderr,
        )
        self.assertIn("[WARNING]", proc.stderr)

    def test_runtime_no_mismatch_warning_when_matching(self):
        self._create_minimal_metaproject()
        # The environment tier of the injection chain (W12/Q-B) carries the
        # detection across when no parameter is passed.
        with mock.patch.dict("os.environ", {"META_PROJECT_HOST_HARNESS": "antigravity"}, clear=True):
            report = inspect_repository(
                self.root,
                target_harness="antigravity",
                target_installation="ag-main",
            )
            self.assertNotIn("host_mismatch_warning", report["runtime_context"])

    def test_context_unresolved_safe_envelope_notice(self):
        self._create_minimal_metaproject()
        proc = self.run_inspect(["--repo-root", str(self.root), "--json"])
        self.assertEqual(proc.returncode, 0)
        data = json.loads(proc.stdout)
        self.assertEqual(data["state"], "CONTEXT_UNRESOLVED")

        # Must have canonical leading line
        self.assertIn("[CONTEXT_UNRESOLVED] .agents/meta-project.json:", proc.stderr)
        self.assertIn("expected:", proc.stderr)
        self.assertIn("actual:", proc.stderr)
        self.assertIn("next:", proc.stderr)

        # Safe text verification: MUST NOT say 'see .agents/meta-project.json'
        self.assertNotIn("see .agents/meta-project.json", proc.stderr)

        # Must contain anti-anchoring instructions
        safe_phrase = (
            "specify --harness <id> matching your ACTUAL agent host runtime "
            "(e.g. antigravity, zcode, cursor, claude-code). DO NOT copy an active "
            "harness from .agents/meta-project.json! If your harness is not yet "
            "registered, this will correctly trigger HEALTHY_NEW_HARNESS."
        )
        self.assertIn(safe_phrase, proc.stderr)

    def test_harness_auto_resolution(self):
        self._create_minimal_metaproject()

        # Case A: Antigravity injected -> resolves to registered ag-main
        # (HEALTHY_REGISTERED). W12/Q-B: the environment seam carries the
        # detection result into the CLI; the session markers no longer do.
        base_env = dict(os.environ)
        for k in list(base_env.keys()):
            if k.startswith(("ANTIGRAVITY_", "AGY_", "ZCODE_", "CURSOR_", "CLAUDE_", "CODEX_")):
                del base_env[k]
        base_env.pop("META_PROJECT_HOST_HARNESS", None)
        base_env["META_PROJECT_HOST_HARNESS"] = "antigravity"

        proc = self.run_inspect(
            ["--repo-root", str(self.root), "--harness", "auto", "--json"],
            env=base_env,
        )
        self.assertEqual(proc.returncode, 0, f"Stderr: {proc.stderr}")
        data = json.loads(proc.stdout)
        self.assertEqual(data["state"], "HEALTHY_REGISTERED")
        self.assertEqual(data["runtime_context"]["target_harness"], "antigravity")
        self.assertNotIn("host_mismatch_warning", data["runtime_context"])

        # Case B: ZCode injected -> resolves to planned zc-main (HEALTHY_NEW_HARNESS)
        base_env_zc = dict(os.environ)
        for k in list(base_env_zc.keys()):
            if k.startswith(("ANTIGRAVITY_", "AGY_", "ZCODE_", "CURSOR_", "CLAUDE_", "CODEX_")):
                del base_env_zc[k]
        base_env_zc.pop("META_PROJECT_HOST_HARNESS", None)
        base_env_zc["META_PROJECT_HOST_HARNESS"] = "zcode"

        proc_zc = self.run_inspect(
            ["--repo-root", str(self.root), "--harness", "auto", "--json"],
            env=base_env_zc,
        )
        self.assertEqual(proc_zc.returncode, 0, f"Stderr: {proc_zc.stderr}")
        data_zc = json.loads(proc_zc.stdout)
        self.assertEqual(data_zc["state"], "HEALTHY_NEW_HARNESS")
        self.assertEqual(data_zc["runtime_context"]["target_harness"], "zcode")
        self.assertNotIn("host_mismatch_warning", data_zc["runtime_context"])

        # Case C: Nothing injected -> resolves to None -> CONTEXT_UNRESOLVED
        base_env_none = dict(os.environ)
        for k in list(base_env_none.keys()):
            if k.startswith(("ANTIGRAVITY_", "AGY_", "ZCODE_", "CURSOR_", "CLAUDE_", "CODEX_")):
                del base_env_none[k]
        base_env_none.pop("META_PROJECT_HOST_HARNESS", None)

        proc_none = self.run_inspect(
            ["--repo-root", str(self.root), "--harness", "auto", "--json"],
            env=base_env_none,
        )
        self.assertEqual(proc_none.returncode, 0, f"Stderr: {proc_none.stderr}")
        data_none = json.loads(proc_none.stdout)
        self.assertEqual(data_none["state"], "CONTEXT_UNRESOLVED")
        self.assertIsNone(data_none["runtime_context"]["target_harness"])

        # Direct function call with target_harness="auto" — the library
        # resolves the environment tier of the chain (W12/Q-B).
        with mock.patch.dict("os.environ", {"META_PROJECT_HOST_HARNESS": "antigravity"}, clear=True):
            direct_rep = inspect_repository(self.root, target_harness="auto")
            self.assertEqual(direct_rep["state"], "HEALTHY_REGISTERED")
            self.assertEqual(direct_rep["runtime_context"]["target_harness"], "antigravity")
            self.assertNotIn("host_mismatch_warning", direct_rep["runtime_context"])


# ---------------------------------------------------------------------------
# TestDetectHostHarness (from tests/test_inspect_meta_project.py)
# ---------------------------------------------------------------------------
class TestDetectHostHarness(unittest.TestCase):
    """Mini-tail (2026-11-22, weak_spots OPEN entry): host-detect false
    positive on a REAL ZCode desktop session. Adversarial env-fixture tests
    per the approved design:

    1. zcode signature refreshed to real session markers (ZCODE_PROJECT_DIR,
       ZCODE_SESSION_ID); ZCODE_AGENT/ZCODE_WORKSPACE kept as legacy
       fallback.
    2. zcode ordered BEFORE claude-code: ZCode desktop bridges
       CLAUDE_PROJECT_DIR/CLAUDE_SESSION_ID into its own sessions, so a
       bridge-equipped zcode session must still resolve "zcode"; a genuine
       claude-code session has claude vars WITHOUT ZCODE_*.
    3. CODEX_HOME removed from the codex signature: machine-scoped
       (user-level Codex installation leaks into any harness), not session
       evidence. CODEX_AGENT stays.
    4. Lane D (defect 11, plan 2026-12-16): CODEX_SESSION_ID and
       CODEX_THREAD_ID — the session-scoped variables codex-rs injects in
       every session (inject_session_env / shell_environment.rs) — lead the
       codex signature; CODEX_AGENT stays as the fallback, the way the ZCode
       legacy markers do.
    """

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="test_inspect_")
        self.root = Path(self.test_dir)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_genuine_zcode_session(self):
        env = {"ZCODE_PROJECT_DIR": "p", "ZCODE_SESSION_ID": "sess_x"}
        self.assertEqual(detect_host_harness(env=env), "zcode")

    def test_zcode_session_with_claude_bridge_stays_zcode(self):
        env = {
            "ZCODE_PROJECT_DIR": "p",
            "ZCODE_SESSION_ID": "sess_x",
            "CLAUDE_PROJECT_DIR": "p",
            "CLAUDE_SESSION_ID": "sess_x",
        }
        self.assertEqual(
            detect_host_harness(env=env), "zcode",
            "bridged claude vars inside a zcode session must not flip the "
            "detection to claude-code",
        )

    def test_genuine_claude_code_session(self):
        env = {"CLAUDE_PROJECT_DIR": "p", "CLAUDE_SESSION_ID": "sess_x"}
        self.assertEqual(detect_host_harness(env=env), "claude-code")

    def test_codex_home_alone_is_machine_noise_not_codex(self):
        env = {"CODEX_HOME": "C:/Users/x/.codex"}  # PRIVACY-WAIVE: LOCAL_USER_PATH
        self.assertIsNone(
            detect_host_harness(env=env),
            "CODEX_HOME is machine-scoped (user installation) and must not "
            "attest a codex session",
        )

    def test_codex_agent_attests_codex(self):
        self.assertEqual(detect_host_harness(env={"CODEX_AGENT": "1"}), "codex")

    def test_codex_session_vars_attest_codex(self):
        """Lane D (defect 11): the codex-rs session variables lead the signature."""
        self.assertEqual(detect_host_harness(env={"CODEX_SESSION_ID": "sess_x"}), "codex")
        self.assertEqual(detect_host_harness(env={"CODEX_THREAD_ID": "thr_x"}), "codex")

    def test_codex_session_vars_empty_values_attest_nothing(self):
        self.assertIsNone(
            detect_host_harness(env={"CODEX_SESSION_ID": "", "CODEX_THREAD_ID": ""})
        )

    def test_codex_vars_never_steal_an_earlier_harness(self):
        """Adversarial: codex vars must not flip a harness checked earlier."""
        self.assertEqual(
            detect_host_harness(env={"CODEX_SESSION_ID": "s", "CLAUDE_CODE": "1"}),
            "claude-code",
        )
        self.assertEqual(
            detect_host_harness(env={"CODEX_THREAD_ID": "t", "CURSOR_AGENT": "1"}),
            "cursor",
        )
        self.assertEqual(
            detect_host_harness(env={"CODEX_SESSION_ID": "s", "ZCODE_SESSION_ID": "z"}),
            "zcode",
        )
        self.assertEqual(
            detect_host_harness(env={"CODEX_AGENT": "a", "ANTIGRAVITY_AGENT": "1"}),
            "antigravity",
        )

    def test_antigravity_env_still_detected(self):
        self.assertEqual(
            detect_host_harness(env={"ANTIGRAVITY_AGENT": "1"}), "antigravity"
        )

    def test_empty_env_is_none(self):
        self.assertIsNone(detect_host_harness(env={}))

    def test_cli_auto_resolves_zcode_without_warning(self):
        """Integration (design requirement 8, W12/Q-B form): --harness auto
        with the injected host-harness value 'zcode' resolves HEALTHY_REGISTERED
        with NO host-mismatch WARNING on stderr. Self-contained fixture: the
        audited repo carries its own registry with an active zcode
        installation, so the contract holds on any branch (dist included)."""
        import json
        import os
        import subprocess

        _write_minimal_metaproject(self.root, active_harness="zcode", active_installation="zc-test")
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(
                ("ANTIGRAVITY_", "AGY_", "CURSOR_", "CLAUDE_", "CODEX_", "ZCODE_")
            )
            and key != "META_PROJECT_HOST_HARNESS"
        }
        env["META_PROJECT_HOST_HARNESS"] = "zcode"
        proc = subprocess.run(
            [
                sys.executable, "-B",
                str(REPO_ROOT / "scripts" / "inspect_meta_project.py"),
                "--json", "--harness", "auto", "--repo-root", str(self.root),
            ],
            capture_output=True, text=True, cwd=str(self.root), env=env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report.get("state"), "HEALTHY_REGISTERED", proc.stderr)
        self.assertNotIn("WARNING", proc.stderr, proc.stderr)
        self.assertNotIn("contradicts", proc.stderr, proc.stderr)


# ---------------------------------------------------------------------------
# TestDetectionInjectionChain (W12, Assignment 60 — the Q4 resolution):
# detection reaches the runtime layer by injection ONLY — the runtime never
# imports the detection adapter (scripts/_adapters/harness.py), and the
# direction lock keeps that honest. The approved chain (Q-B option 2):
# explicit parameter > module seam > environment META_PROJECT_HOST_HARNESS
# > None with the loud note at the call site. TDD: written RED before the
# chain exists.
# ---------------------------------------------------------------------------
class TestDetectionInjectionChain(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="test_inject_chain_")
        self.root = Path(self.test_dir)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_parameter_wins_over_seam_and_env(self):
        with mock.patch.object(
            inspect_meta_project, "DETECTED_HARNESS_SEAM", "cursor", create=True
        ), mock.patch.dict(
            os.environ, {"META_PROJECT_HOST_HARNESS": "codex"}, clear=True
        ):
            self.assertEqual(
                inspect_meta_project._resolve_detected_harness("zcode"), "zcode"
            )

    def test_seam_wins_over_env(self):
        with mock.patch.object(
            inspect_meta_project, "DETECTED_HARNESS_SEAM", "cursor", create=True
        ), mock.patch.dict(
            os.environ, {"META_PROJECT_HOST_HARNESS": "codex"}, clear=True
        ):
            self.assertEqual(
                inspect_meta_project._resolve_detected_harness(), "cursor"
            )

    def test_env_is_used_without_param_and_seam(self):
        with mock.patch.object(
            inspect_meta_project, "DETECTED_HARNESS_SEAM", None, create=True
        ), mock.patch.dict(
            os.environ, {"META_PROJECT_HOST_HARNESS": "codex"}, clear=True
        ):
            self.assertEqual(
                inspect_meta_project._resolve_detected_harness(), "codex"
            )

    def test_nothing_injected_resolves_none(self):
        with mock.patch.object(
            inspect_meta_project, "DETECTED_HARNESS_SEAM", None, create=True
        ), mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(
                inspect_meta_project._resolve_detected_harness()
            )

    def test_empty_env_value_resolves_none(self):
        with mock.patch.object(
            inspect_meta_project, "DETECTED_HARNESS_SEAM", None, create=True
        ), mock.patch.dict(
            os.environ, {"META_PROJECT_HOST_HARNESS": ""}, clear=True
        ):
            self.assertIsNone(
                inspect_meta_project._resolve_detected_harness()
            )

    def test_auto_resolution_consumes_the_injected_value(self):
        _write_minimal_metaproject(
            self.root, active_harness="antigravity", active_installation="ag-main"
        )
        with mock.patch.object(
            inspect_meta_project, "DETECTED_HARNESS_SEAM", None, create=True
        ), mock.patch.dict(
            os.environ, {"META_PROJECT_HOST_HARNESS": "antigravity"}, clear=True
        ):
            report = inspect_repository(self.root, target_harness="auto")
        self.assertEqual(
            report["runtime_context"]["target_harness"], "antigravity"
        )

    def test_loud_note_when_auto_and_nothing_injected(self):
        _write_minimal_metaproject(
            self.root, active_harness="antigravity", active_installation="ag-main"
        )
        with mock.patch.object(
            inspect_meta_project, "DETECTED_HARNESS_SEAM", None, create=True
        ), mock.patch.dict(os.environ, {}, clear=True):
            report = inspect_repository(self.root, target_harness="auto")
        self.assertIsNone(report["runtime_context"]["target_harness"])
        self.assertIn(
            "META_PROJECT_HOST_HARNESS",
            report["runtime_context"]["host_harness_note"],
        )


# ---------------------------------------------------------------------------
# TestFactsDigest (from tests/test_gwave_i.py)
# ---------------------------------------------------------------------------
class TestFactsDigest(unittest.TestCase):
    """--facts-digest: deterministic, sensitive, zero-write, composable."""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="test_gwave_i_")
        self.root = Path(self.test_dir)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _create_minimal_metaproject(
        self, active_harness: str = "antigravity", active_installation: str = "ag-main"
    ) -> None:
        """Fixture reused from tests/test_inspect_meta_project.py (same
        structure; its registry passes the canonical identity validator)."""
        agents_md = self.root / "AGENTS.md"
        agents_md.write_text(
            "# Project Passport: Test\n## 1. Concept, Principles, and North Stars\n"
            "## 3. Directive Meta-Knowledge Protocol\n## 6. Project Agent Team & Multi-Harness Identity\n",
            encoding="utf-8",
        )
        pk = self.root / ".agents" / "project_knowledge"
        pk.mkdir(parents=True)
        (pk / "boundaries.md").write_text(
            "# Responsibility Zones\n## Green Zone\n- src/**\n", encoding="utf-8"
        )
        (pk / "tasks.md").write_text("# Tasks\n- [x] Step 1\n", encoding="utf-8")
        (pk / "observations.md").write_text(
            "# Obs\n| Date | Cat | Comp | Obs | Sol |\n", encoding="utf-8"
        )
        (pk / "architecture.md").write_text("# Architecture\n", encoding="utf-8")
        (pk / "weak_spots.md").write_text("# Weak spots\n", encoding="utf-8")

        scripts_dir = self.root / "scripts"
        scripts_dir.mkdir(parents=True)
        (scripts_dir / "check_boundaries.py").write_text(
            "#!/usr/bin/env python3\n", encoding="utf-8"
        )
        (scripts_dir / "verify_identity.py").write_text(
            "#!/usr/bin/env python3\n", encoding="utf-8"
        )

        skills_dir = self.root / ".agents" / "skills" / "record-observation"
        skills_dir.mkdir(parents=True)
        (skills_dir / "SKILL.md").write_text(
            "---\nname: record-observation\n---\n# Skill\n", encoding="utf-8"
        )

        team_dir = self.root / ".agents" / "team" / "agent-dev-lead"
        team_dir.mkdir(parents=True)
        (team_dir / "profile.md").write_text(
            f"---\nrole_id: agent-dev-lead\nharness_id: {active_harness}\n"
            f"installation_id: {active_installation}\n"
            f"actor_id: vlv-code/test-project::{active_harness}::{active_installation}::agent-dev-lead\n---\n",
            encoding="utf-8",
        )

        registry = {
            "schema_version": "1.0.0",
            "project_id": "vlv-code/test-project",
            "installations": {
                active_installation: {
                    "harness_id": active_harness,
                    "status": "active",
                    "description": "Active installation",
                },
                "zc-main": {
                    "harness_id": "zcode",
                    "status": "planned",
                    "description": "Planned target",
                },
            },
            "roles": {
                "agent-dev-lead": {
                    "description": "Dev Lead",
                    "bindings": {
                        active_installation: {
                            "actor_id": (
                                f"vlv-code/test-project::{active_harness}"
                                f"::{active_installation}::agent-dev-lead"
                            ),
                            "status": "active",
                            "profile_path": ".agents/team/agent-dev-lead/profile.md",
                        },
                        "zc-main": {
                            "actor_id": "vlv-code/test-project::zcode::zc-main::agent-dev-lead",
                            "status": "planned",
                            "profile_path": None,
                        },
                    },
                }
            },
        }
        (self.root / ".agents" / "meta-project.json").write_text(
            json.dumps(registry, indent=2), encoding="utf-8"
        )

    def _run_digest(self, extra_args=None, cwd=None) -> subprocess.CompletedProcess:
        cmd = [sys.executable, "-B", str(SCRIPT_PATH), "--repo-root", str(self.root), "--facts-digest"]
        if extra_args:
            cmd.extend(extra_args)
        return subprocess.run(
            cmd,
            cwd=str(cwd or REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    def _digest_payload(self, extra_args=None) -> dict:
        proc = self._run_digest(extra_args)
        self.assertEqual(
            proc.returncode, 0, f"rc={proc.returncode}, stderr={proc.stderr}"
        )
        return json.loads(proc.stdout)

    # ------------------------------------------------------------------
    # Determinism (RED-first: two consecutive runs byte-identical)
    # ------------------------------------------------------------------
    def test_digest_two_consecutive_runs_byte_identical(self):
        self._create_minimal_metaproject()
        first = self._run_digest()
        second = self._run_digest()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(
            first.stdout,
            second.stdout,
            "facts digest must be byte-stable for identical inputs",
        )

    def test_digest_shape_and_version_constant(self):
        self._create_minimal_metaproject()
        data = self._digest_payload()
        self.assertEqual(data["facts_digest_version"], "1")
        self.assertEqual(data["facts_digest_version"], FACTS_DIGEST_VERSION)
        # Exact top-level key set — the digest is a stable contract, no
        # opportunistic extra keys (byte-stability depends on it).
        self.assertEqual(
            sorted(data.keys()),
            ["capabilities", "facts_digest_version", "harness", "installation", "slices", "state"],
        )
        self.assertEqual(sorted(data["slices"].keys()), sorted(SLICE_PATHS))
        self.assertEqual(
            sorted(data["capabilities"].keys()),
            ["hooks", "local_checks", "read_instructions", "roles", "skills"],
        )
        for cap in data["capabilities"].values():
            self.assertIsInstance(cap, str)
        for rel in SLICE_PATHS:
            digest_value = data["slices"][rel]
            self.assertIsInstance(digest_value, str)
            self.assertEqual(digest_value, _sha256_file(self.root / rel))

    # ------------------------------------------------------------------
    # Absent slices -> null
    # ------------------------------------------------------------------
    def test_digest_absent_slices_null_on_empty_repo(self):
        data = self._digest_payload()
        self.assertEqual(data["state"], "NONE")
        self.assertEqual(data["facts_digest_version"], "1")
        for rel in SLICE_PATHS:
            self.assertIsNone(data["slices"][rel], f"{rel} must be null when absent")

    # ------------------------------------------------------------------
    # Sensitivity: one modified slice -> exactly that hash flips
    # ------------------------------------------------------------------
    def test_digest_single_slice_flip_sensitivity(self):
        self._create_minimal_metaproject()
        before = self._digest_payload()
        # Modify exactly one knowledge slice (classification-safe append).
        tasks_path = self.root / ".agents" / "project_knowledge" / "tasks.md"
        tasks_path.write_text(
            tasks_path.read_text(encoding="utf-8") + "- [ ] new step\n",
            encoding="utf-8",
        )
        after = self._digest_payload()
        changed = {
            rel for rel in SLICE_PATHS if before["slices"][rel] != after["slices"][rel]
        }
        self.assertEqual(
            changed,
            {".agents/project_knowledge/tasks.md"},
            "exactly the modified slice's hash must flip",
        )
        self.assertEqual(
            after["slices"][".agents/project_knowledge/tasks.md"],
            _sha256_file(tasks_path),
        )
        # The rest of the digest is unchanged (state classification included).
        self.assertEqual(before["state"], after["state"])
        self.assertEqual(before["capabilities"], after["capabilities"])

    # ------------------------------------------------------------------
    # Zero-write invariant (survey-first, no disk cache)
    # ------------------------------------------------------------------
    def test_digest_zero_write_invariant(self):
        self._create_minimal_metaproject()
        before = _tree_snapshot(self.root)
        proc = self._run_digest(["--read-only"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        after = _tree_snapshot(self.root)
        self.assertEqual(
            before,
            after,
            "--facts-digest must produce zero disk modifications "
            "(no lock files, no disk cache, no telemetry)",
        )

    # ------------------------------------------------------------------
    # Context-unresolved behavior (digest describes the REPOSITORY)
    # ------------------------------------------------------------------
    def test_digest_context_unresolved_without_flags(self):
        self._create_minimal_metaproject()
        data = self._digest_payload()
        self.assertEqual(data["state"], "CONTEXT_UNRESOLVED")
        self.assertIsNone(data["harness"])
        self.assertIsNone(data["installation"])
        self.assertEqual(data["capabilities"]["roles"], "untested")

    # ------------------------------------------------------------------
    # Compositability with --harness/--installation
    # ------------------------------------------------------------------
    def test_digest_composable_with_context_flags(self):
        self._create_minimal_metaproject()
        args = ["--harness", "antigravity", "--installation", "ag-main"]
        first = self._run_digest(args)
        second = self._run_digest(args)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(
            first.stdout,
            second.stdout,
            "digest with context flags must also be byte-stable",
        )
        data = json.loads(first.stdout)
        self.assertEqual(data["state"], "HEALTHY_REGISTERED")
        self.assertEqual(data["harness"], "antigravity")
        self.assertEqual(data["installation"], "ag-main")
        self.assertEqual(data["capabilities"]["roles"], "available")

    def test_digest_function_is_pure_and_ordered(self):
        """compute_facts_digest returns the payload without touching disk
        beyond reading slices, and the CLI serializes it deterministically
        (sort_keys + fixed separators)."""
        self._create_minimal_metaproject()
        from scripts.inspect_meta_project import inspect_repository

        report = inspect_repository(self.root)
        digest = compute_facts_digest(self.root, report)
        canonical = json.dumps(
            digest, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        )
        # Same serialization the CLI emits (module-level contract, not a
        # call-site choice).
        proc = self._run_digest()
        self.assertEqual(proc.stdout.strip(), canonical)


# ---------------------------------------------------------------------------
# TestInspectDocstringCanon (from tests/test_gwave_i.py)
# ---------------------------------------------------------------------------
class TestInspectDocstringCanon(unittest.TestCase):
    """Auditor doc-contradiction #3: the module docstring said 7 canonical
    states while the code implements 8 (CONTEXT_UNRESOLVED included)."""

    def test_docstring_lists_eight_canonical_states(self):
        doc = (REPO_ROOT / "scripts" / "inspect_meta_project.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("8 canonical states", doc)
        self.assertIn("CONTEXT_UNRESOLVED", doc)
        self.assertNotIn("7 canonical states", doc)


# ---------------------------------------------------------------------------
# TestOrchestrationReporting (from tests/test_jwave_q.py)
# ---------------------------------------------------------------------------
class TestOrchestrationReporting(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="jwave_q_")
        self.root = Path(self.temp_dir).resolve()
        # Accessed via the module object so a RED-state AttributeError lands
        # on the individual tests instead of failing module import.
        self.resolve_orchestration = inspect_meta_project.resolve_orchestration

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    # -- helper outcomes (tests 14-17) --------------------------------------

    def test_resolve_orchestration_none_without_context(self):
        """Falsy installation id or unknown/non-object entry -> None."""
        self.assertIsNone(self.resolve_orchestration({}, "t9"))
        self.assertIsNone(self.resolve_orchestration({INSTALLATION: {}}, None))
        self.assertIsNone(self.resolve_orchestration({INSTALLATION: {}}, ""))
        self.assertIsNone(self.resolve_orchestration({INSTALLATION: {}}, "ghost"))
        # A non-object installation entry is not a declared context either.
        self.assertIsNone(self.resolve_orchestration({INSTALLATION: "x"}, INSTALLATION))
        self.assertIsNone(self.resolve_orchestration(None, INSTALLATION))

    def test_resolve_orchestration_default_when_not_declared(self):
        installations = {
            INSTALLATION: {"harness_id": HARNESS, "status": "active"},
        }
        self.assertEqual(
            self.resolve_orchestration(installations, INSTALLATION),
            {
                "installation": INSTALLATION,
                "native_orchestrator": None,
                "dispatcher_binding": "standalone",
                "dispatcher_binding_source": "default",
            },
        )
        # Explicit null block means "not declared" as well.
        installations[INSTALLATION]["orchestration"] = None
        self.assertEqual(
            self.resolve_orchestration(installations, INSTALLATION),
            {
                "installation": INSTALLATION,
                "native_orchestrator": None,
                "dispatcher_binding": "standalone",
                "dispatcher_binding_source": "default",
            },
        )

    def test_resolve_orchestration_invalid_block(self):
        for malformed in ("hosted", ["x"]):
            with self.subTest(block=malformed):
                installations = {
                    INSTALLATION: {
                        "harness_id": HARNESS,
                        "status": "active",
                        "orchestration": malformed,
                    },
                }
                self.assertEqual(
                    self.resolve_orchestration(installations, INSTALLATION),
                    {
                        "installation": INSTALLATION,
                        "native_orchestrator": None,
                        "dispatcher_binding": None,
                        "dispatcher_binding_source": "invalid",
                    },
                )

    def test_resolve_orchestration_registry_declared_variants(self):
        base = {"harness_id": HARNESS, "status": "active"}
        # native True + orchestrator-hosted
        declared = dict(base)
        declared["orchestration"] = {
            "native_orchestrator": True,
            "dispatcher_binding": "orchestrator-hosted",
        }
        self.assertEqual(
            self.resolve_orchestration({INSTALLATION: declared}, INSTALLATION),
            {
                "installation": INSTALLATION,
                "native_orchestrator": True,
                "dispatcher_binding": "orchestrator-hosted",
                "dispatcher_binding_source": "registry",
            },
        )
        # native False declared
        declared = dict(base)
        declared["orchestration"] = {
            "native_orchestrator": False,
            "dispatcher_binding": "standalone",
        }
        self.assertEqual(
            self.resolve_orchestration({INSTALLATION: declared}, INSTALLATION),
            {
                "installation": INSTALLATION,
                "native_orchestrator": False,
                "dispatcher_binding": "standalone",
                "dispatcher_binding_source": "registry",
            },
        )
        # binding declared alone (native absent -> None)
        declared = dict(base)
        declared["orchestration"] = {"dispatcher_binding": "standalone"}
        self.assertEqual(
            self.resolve_orchestration({INSTALLATION: declared}, INSTALLATION),
            {
                "installation": INSTALLATION,
                "native_orchestrator": None,
                "dispatcher_binding": "standalone",
                "dispatcher_binding_source": "registry",
            },
        )
        # Malformed binding value inside an otherwise valid registry falls
        # back to standalone/default without raising.
        declared = dict(base)
        declared["orchestration"] = {
            "native_orchestrator": True,
            "dispatcher_binding": "HOSTED",
        }
        self.assertEqual(
            self.resolve_orchestration({INSTALLATION: declared}, INSTALLATION),
            {
                "installation": INSTALLATION,
                "native_orchestrator": True,
                "dispatcher_binding": "standalone",
                "dispatcher_binding_source": "default",
            },
        )

    # -- inspect_repository report key (tests 18-20) ------------------------

    def test_inspect_report_declared_orchestrator_hosted(self):
        _make_fixture(
            self.root,
            {
                "native_orchestrator": True,
                "dispatcher_binding": "orchestrator-hosted",
            },
        )
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertEqual(report["state"], "HEALTHY_REGISTERED", report["conflicts"])
        self.assertEqual(
            report["orchestration"]["dispatcher_binding"],
            "orchestrator-hosted",
        )
        self.assertEqual(
            report["orchestration"]["dispatcher_binding_source"], "registry"
        )
        self.assertTrue(report["orchestration"]["native_orchestrator"] is True)

    def test_inspect_report_default_when_not_declared(self):
        _make_fixture(self.root, _ABSENT)
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertEqual(report["state"], "HEALTHY_REGISTERED")
        self.assertEqual(
            report["orchestration"]["dispatcher_binding"], "standalone"
        )
        self.assertEqual(
            report["orchestration"]["dispatcher_binding_source"], "default"
        )

    def test_inspect_report_orchestration_none_without_context(self):
        _make_fixture(self.root, _ABSENT)
        report = inspect_repository(self.root)
        self.assertIn("orchestration", report)
        self.assertIsNone(report["orchestration"])

    # -- human-readable report (test 21) ------------------------------------

    def test_human_report_carries_dispatcher_binding_line(self):
        _make_fixture(
            self.root,
            {
                "native_orchestrator": True,
                "dispatcher_binding": "orchestrator-hosted",
            },
        )
        declared_report = inspect_repository(self.root, HARNESS, INSTALLATION)
        declared_lines = format_human_report(declared_report).splitlines()
        self.assertTrue(
            any(line.startswith("Dispatcher Binding:") for line in declared_lines),
            "human report must contain a 'Dispatcher Binding:' line "
            "(declared case); got:\n" + "\n".join(declared_lines),
        )
        self.assertTrue(
            any(
                "orchestrator-hosted" in line and "declared in the registry" in line
                for line in declared_lines
            ),
            "declared case must name the binding and its registry source",
        )

        default_root = self.root.parent / (
            self.root.name + "_default"
        )
        default_root.mkdir(parents=True, exist_ok=True)
        _make_fixture(default_root, _ABSENT)
        default_report = inspect_repository(default_root, HARNESS, INSTALLATION)
        default_lines = format_human_report(default_report).splitlines()
        self.assertTrue(
            any(line.startswith("Dispatcher Binding:") for line in default_lines),
            "human report must contain a 'Dispatcher Binding:' line "
            "(default case); got:\n" + "\n".join(default_lines),
        )
        self.assertTrue(
            any("standalone" in line and "default" in line for line in default_lines),
            "default case must describe the standalone fallback",
        )


# ---------------------------------------------------------------------------
# TestCrossHarnessTopologyDivergence (from tests/test_lwave_topology.py)
# ---------------------------------------------------------------------------
class TestCrossHarnessTopologyDivergence(unittest.TestCase):
    """Test detect_cross_harness_divergence and inspector reporting."""

    def test_detect_cross_harness_divergence_symmetric_or_single(self):
        self.assertIsNotNone(
            detect_cross_harness_divergence, "detect_cross_harness_divergence not defined"
        )
        # Single installation -> no divergence possible
        installations_single = {"inst-a": {"harness_id": "h-a", "status": "active"}}
        roles_single = {
            "role-1": {
                "bindings": {
                    "inst-a": {"status": "active", "actor_id": "p::h-a::inst-a::r1"}
                }
            }
        }
        res = detect_cross_harness_divergence(installations_single, roles_single)
        self.assertFalse(res["divergence_detected"])
        self.assertEqual(res["asymmetric_roles"], [])

        # Multiple installations, all roles symmetric
        installations_multi = {
            "inst-a": {"harness_id": "h-a", "status": "active"},
            "inst-b": {"harness_id": "h-b", "status": "active"},
        }
        roles_symmetric = {
            "role-1": {
                "bindings": {
                    "inst-a": {"status": "active", "actor_id": "p::h-a::inst-a::r1"},
                    "inst-b": {"status": "active", "actor_id": "p::h-b::inst-b::r1"},
                }
            }
        }
        res = detect_cross_harness_divergence(installations_multi, roles_symmetric)
        self.assertFalse(res["divergence_detected"])
        self.assertEqual(res["asymmetric_roles"], [])

    def test_detect_cross_harness_divergence_asymmetric(self):
        self.assertIsNotNone(
            detect_cross_harness_divergence, "detect_cross_harness_divergence not defined"
        )
        installations = {
            "ag-main": {"harness_id": "antigravity", "status": "active"},
            "zc-main": {"harness_id": "zcode", "status": "active"},
        }
        roles = {
            "agent-dev-lead": {
                "bindings": {
                    "ag-main": {"status": "active", "actor_id": "p::ag::ag-main::dev"},
                    "zc-main": {"status": "active", "actor_id": "p::zc::zc-main::dev"},
                }
            },
            "agent-intake-dispatcher": {
                "bindings": {
                    "ag-main": {"status": "active", "actor_id": "p::ag::ag-main::dispatcher"}
                }
            },
        }
        res = detect_cross_harness_divergence(installations, roles)
        self.assertTrue(res["divergence_detected"])
        self.assertEqual(len(res["asymmetric_roles"]), 1)
        asym = res["asymmetric_roles"][0]
        self.assertEqual(asym["role_id"], "agent-intake-dispatcher")
        self.assertEqual(asym["present_in"], ["ag-main"])
        self.assertEqual(asym["missing_in"], ["zc-main"])

    def test_inspect_repository_includes_cross_harness_keys(self):
        registry_path = REPO_ROOT / ".agents" / "meta-project.json"
        if not registry_path.is_file():
            self.skipTest("dogfood-branch contract: requires live .agents/meta-project.json")
        self.assertIsNotNone(inspect_repository, "inspect_repository not defined")
        # Derive the expectation from the live registry instead of pinning a
        # topology snapshot: compute the expected divergence from the active
        # installations and role bindings, then require the report to match.
        # (Step 144, 2026-12-07, made the Intake Dispatcher binding symmetric.)
        registry_data = json.loads(registry_path.read_text(encoding="utf-8"))
        expected = detect_cross_harness_divergence(
            registry_data.get("installations", {}),
            registry_data.get("roles", {}),
        )
        rep = inspect_repository(REPO_ROOT)
        self.assertIn("cross_harness_divergence", rep)
        self.assertIn("asymmetric_roles", rep)
        self.assertEqual(rep["cross_harness_divergence"], expected["divergence_detected"])
        self.assertEqual(rep["asymmetric_roles"], expected["asymmetric_roles"])

    def test_format_human_report_cross_harness_output(self):
        registry_path = REPO_ROOT / ".agents" / "meta-project.json"
        if not registry_path.is_file():
            self.skipTest("dogfood-branch contract: requires live .agents/meta-project.json")
        self.assertIsNotNone(format_human_report, "format_human_report not defined")
        rep = inspect_repository(REPO_ROOT)
        output = format_human_report(rep)
        # Derive the expected rendering from the live registry (same derivation
        # as test_inspect_repository_includes_cross_harness_keys) so both tests
        # stay consistent across future topology changes.
        registry_data = json.loads(registry_path.read_text(encoding="utf-8"))
        expected = detect_cross_harness_divergence(
            registry_data.get("installations", {}),
            registry_data.get("roles", {}),
        )
        if expected["divergence_detected"]:
            asym_str = ", ".join(
                f"{r['role_id']}: {r['present_in']}" for r in expected["asymmetric_roles"]
            )
            self.assertIn(f"Cross-Harness Roles: asymmetric ({asym_str})", output)
        else:
            self.assertIn("Cross-Harness Roles: symmetric", output)

    def test_facts_digest_invariance(self):
        if not (REPO_ROOT / ".agents" / "meta-project.json").is_file():
            self.skipTest("dogfood-branch contract: requires live .agents/meta-project.json")
        self.assertIsNotNone(compute_facts_digest, "compute_facts_digest not defined")
        rep = inspect_repository(REPO_ROOT)
        digest = compute_facts_digest(REPO_ROOT, rep)
        expected_keys = {
            "capabilities",
            "facts_digest_version",
            "harness",
            "installation",
            "slices",
            "state",
        }
        self.assertEqual(
            set(digest.keys()),
            expected_keys,
            "compute_facts_digest top-level keys must remain strictly invariant",
        )


# ---------------------------------------------------------------------------
# TestCrossHarnessTopologyRendering (Step 146): the 'Cross-Harness Roles:'
# line pinned on a synthetic topology.
# ---------------------------------------------------------------------------
class TestCrossHarnessTopologyRendering(unittest.TestCase):
    """End-to-end rendering (registry -> inspector -> human report) on a fixture.

    The live-registry tests in TestCrossHarnessTopologyDivergence derive their
    expectation from the live registry, so on a symmetric dogfood topology
    (Step 144, 2026-12-07) their asymmetric branch never runs. A fixture keeps
    both renderings exercised whatever the live topology is.
    """

    SECOND = "zc-main"

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="cross_harness_topology_")
        self.root = Path(self.temp_dir).resolve()

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _registry_path(self):
        return self.root / ".agents" / "meta-project.json"

    def _load_registry(self):
        return json.loads(self._registry_path().read_text(encoding="utf-8"))

    def _save_registry(self, registry):
        self._registry_path().write_text(json.dumps(registry, indent=2), encoding="utf-8")

    def _symmetric_fixture(self):
        """Base fixture with the second installation active and the dev lead
        bound to both installations: no role is asymmetric yet."""
        _make_fixture(self.root, _ABSENT)
        registry = self._load_registry()
        registry["installations"][self.SECOND]["status"] = "active"
        registry["roles"]["agent-dev-lead"]["bindings"][self.SECOND]["status"] = "active"
        self._save_registry(registry)

    def _add_role(self, registry, role_id, bound_to):
        """Append a role with an active binding in every installation of
        `bound_to`, each binding backed by a profile file."""
        bindings = {}
        for installation_id in bound_to:
            harness_id = registry["installations"][installation_id]["harness_id"]
            actor_id = f"{PROJECT_ID}::{harness_id}::{installation_id}::{role_id}"
            bindings[installation_id] = {
                "actor_id": actor_id,
                "status": "active",
                "profile_path": f".agents/team/{role_id}/profile.md",
            }
            profile_dir = self.root / ".agents" / "team" / role_id
            profile_dir.mkdir(parents=True, exist_ok=True)
            (profile_dir / "profile.md").write_text(
                f"---\nrole_id: {role_id}\nharness_id: {harness_id}\n"
                f"installation_id: {installation_id}\nactor_id: {actor_id}\n---\n",
                encoding="utf-8",
            )
        registry["roles"][role_id] = {"description": role_id, "bindings": bindings}
        self._save_registry(registry)

    def _cross_harness_lines(self, report):
        return [
            line
            for line in format_human_report(report).splitlines()
            if line.startswith("Cross-Harness Roles:")
        ]

    def test_asymmetric_role_is_named_with_its_present_installations(self):
        self._symmetric_fixture()
        self._add_role(self._load_registry(), "agent-intake-dispatcher", [INSTALLATION])
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertTrue(report["cross_harness_divergence"])
        self.assertEqual(
            report["asymmetric_roles"],
            [
                {
                    "role_id": "agent-intake-dispatcher",
                    "present_in": [INSTALLATION],
                    "missing_in": [self.SECOND],
                }
            ],
        )
        self.assertEqual(
            self._cross_harness_lines(report),
            [
                "Cross-Harness Roles: asymmetric "
                f"(agent-intake-dispatcher: ['{INSTALLATION}'])"
            ],
        )

    def test_asymmetric_line_lists_every_role_in_role_id_order(self):
        # Insertion order is the reverse of role_id order: the line must not
        # depend on it.
        self._symmetric_fixture()
        registry = self._load_registry()
        self._add_role(registry, "agent-intake-dispatcher", [INSTALLATION])
        self._add_role(registry, "agent-archivist", [self.SECOND])
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertEqual(
            [role["role_id"] for role in report["asymmetric_roles"]],
            ["agent-archivist", "agent-intake-dispatcher"],
        )
        self.assertEqual(
            self._cross_harness_lines(report),
            [
                "Cross-Harness Roles: asymmetric "
                f"(agent-archivist: ['{self.SECOND}'], "
                f"agent-intake-dispatcher: ['{INSTALLATION}'])"
            ],
        )

    def test_symmetric_topology_renders_a_single_symmetric_line(self):
        self._symmetric_fixture()
        self._add_role(
            self._load_registry(), "agent-intake-dispatcher", [INSTALLATION, self.SECOND]
        )
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertFalse(report["cross_harness_divergence"])
        self.assertEqual(report["asymmetric_roles"], [])
        self.assertEqual(
            self._cross_harness_lines(report), ["Cross-Harness Roles: symmetric"]
        )
        self.assertNotIn("asymmetric (", format_human_report(report))

    def test_role_bound_nowhere_is_not_reported_asymmetric(self):
        # Boundary: a role absent from every active installation has
        # len(present_in) == 0 and must not be listed.
        self._symmetric_fixture()
        registry = self._load_registry()
        registry["roles"]["agent-ghost"] = {"description": "ghost", "bindings": {}}
        self._save_registry(registry)
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertEqual(report["asymmetric_roles"], [])
        self.assertEqual(
            self._cross_harness_lines(report), ["Cross-Harness Roles: symmetric"]
        )

    def test_single_installation_renders_no_cross_harness_line(self):
        # Boundary: the line is gated on two installations in the report.
        _make_fixture(self.root, _ABSENT)
        registry = self._load_registry()
        del registry["installations"][self.SECOND]
        del registry["roles"]["agent-dev-lead"]["bindings"][self.SECOND]
        self._save_registry(registry)
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertEqual(len(report["installations"]), 1)
        self.assertFalse(report["cross_harness_divergence"])
        self.assertEqual(self._cross_harness_lines(report), [])

    def test_planned_binding_does_not_count_as_presence(self):
        # Boundary: the second installation is active, but the dev lead's
        # binding there is only planned -> the role is asymmetric.
        _make_fixture(self.root, _ABSENT)
        registry = self._load_registry()
        registry["installations"][self.SECOND]["status"] = "active"
        self._save_registry(registry)
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertTrue(report["cross_harness_divergence"])
        self.assertEqual(
            report["asymmetric_roles"],
            [
                {
                    "role_id": "agent-dev-lead",
                    "present_in": [INSTALLATION],
                    "missing_in": [self.SECOND],
                }
            ],
        )
        self.assertEqual(
            self._cross_harness_lines(report),
            [f"Cross-Harness Roles: asymmetric (agent-dev-lead: ['{INSTALLATION}'])"],
        )

    def test_planned_installation_is_not_counted(self):
        # Boundary: with the second installation still planned, a role bound
        # only to the target installation is not asymmetric.
        _make_fixture(self.root, _ABSENT)
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertEqual(len(report["installations"]), 2)
        self.assertFalse(report["cross_harness_divergence"])
        self.assertEqual(report["asymmetric_roles"], [])


# ---------------------------------------------------------------------------
# TestPerInstallationCollaborationModel (from tests/test_lwave_topology.py)
# ---------------------------------------------------------------------------
class TestPerInstallationCollaborationModel(unittest.TestCase):
    """Test validation of optional installations.<id>.collaboration_model."""

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp(prefix="test_collab_"))
        self.agents_dir = self.temp_dir / ".agents"
        self.agents_dir.mkdir(parents=True, exist_ok=True)
        self.team_dir = self.agents_dir / "team"
        self.team_dir.mkdir(parents=True, exist_ok=True)

        # Basic role profile
        rdir = self.team_dir / "agent-worker"
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / "profile.md").write_text(
            "---\nrole_id: agent-worker\ninvocation_triggers:\n  - work\n---\n# Worker\n",
            encoding="utf-8",
        )

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_valid_collaboration_model_passes(self):
        self.assertIsNotNone(validate_identity_registry, "validate_identity_registry not defined")
        reg = {
            "schema_version": "1.1.0",
            "project_id": "test-repo",
            "installations": {
                "ag-main": {
                    "harness_id": "antigravity",
                    "status": "active",
                    "collaboration_model": "quad",
                },
                "zc-main": {
                    "harness_id": "zcode",
                    "status": "active",
                    "collaboration_model": "triad",
                },
            },
            "roles": {
                "agent-worker": {
                    "description": "Worker",
                    "bindings": {
                        "ag-main": {
                            "actor_id": "test-repo::antigravity::ag-main::agent-worker",
                            "status": "active",
                            "profile_path": ".agents/team/agent-worker/profile.md",
                        }
                    },
                }
            },
        }
        reg_file = self.agents_dir / "meta-project.json"
        reg_file.write_text(json.dumps(reg, indent=2), encoding="utf-8")

        is_valid, errors = validate_identity_registry(self.temp_dir)
        self.assertTrue(is_valid)
        self.assertEqual(errors, [], f"Unexpected validation errors: {errors}")

    def test_resolve_team_topology_supports_quad(self):
        from manage_reports import resolve_team_topology
        res = resolve_team_topology({"profile": "active_development", "collaboration_model": "quad"})
        self.assertEqual(res["target_topology"], "quad")
        self.assertTrue(res["supported"])
        self.assertEqual(
            res["suggested_roles"],
            [
                "agent-intake-dispatcher",
                "agent-dev-lead",
                "agent-quality-guardian",
                "agent-github-steward",
            ],
        )

    def test_invalid_collaboration_model_fails(self):
        self.assertIsNotNone(validate_identity_registry, "validate_identity_registry not defined")
        reg = {
            "schema_version": "1.1.0",
            "project_id": "test-repo",
            "installations": {
                "ag-main": {
                    "harness_id": "antigravity",
                    "status": "active",
                    "collaboration_model": "invalid_model_abc",
                }
            },
            "roles": {
                "agent-worker": {
                    "description": "Worker",
                    "bindings": {
                        "ag-main": {
                            "actor_id": "test-repo::antigravity::ag-main::agent-worker",
                            "status": "active",
                            "profile_path": ".agents/team/agent-worker/profile.md",
                        }
                    },
                }
            },
        }
        reg_file = self.agents_dir / "meta-project.json"
        reg_file.write_text(json.dumps(reg, indent=2), encoding="utf-8")

        is_valid, errors = validate_identity_registry(self.temp_dir)
        self.assertFalse(is_valid)
        self.assertTrue(
            any("unsupported collaboration_model 'invalid_model_abc'" in e for e in errors),
            f"Expected error about invalid collaboration_model, got: {errors}",
        )


# ---------------------------------------------------------------------------
# TestManageSkillWaveLContracts (from tests/test_lwave_topology.py)
# ---------------------------------------------------------------------------
class TestManageSkillWaveLContracts(unittest.TestCase):
    """Verify manage-meta-project/SKILL.md line budget and Wave L protocol."""

    def test_manage_skill_under_240_lines(self):
        skill_path = REPO_ROOT / "skills/manage-meta-project/SKILL.md"
        text = skill_path.read_text(encoding="utf-8")
        lines = text.splitlines()
        self.assertLessEqual(
            len(lines),
            240,
            f"skills/manage-meta-project/SKILL.md exceeded 240 lines ({len(lines)})",
        )

    def test_manage_skill_contains_duty_deconfliction_and_asymmetry(self):
        skill_path = REPO_ROOT / "skills/manage-meta-project/SKILL.md"
        text = skill_path.read_text(encoding="utf-8")
        for token in (
            "detect_role_duty_conflicts",
            "deconflict",
            "keep-as-is",
            "mirror-to-harness",
        ):
            self.assertIn(token, text, f"Missing {token!r} in manage-meta-project/SKILL.md")


# ---------------------------------------------------------------------------
# TestAgentsMdSection7Annotations (from tests/test_lwave_topology.py)
# ---------------------------------------------------------------------------
class TestAgentsMdSection7Annotations(unittest.TestCase):
    """Verify Section 7 in AGENTS.md annotates role bindings to installations."""

    def test_section_7_role_annotations(self):
        # Changed assertion, named with its reason (Assignment 12, lane F,
        # plan 2026-12-16): the four Section 7 profile links are absolute
        # dev-branch URLs — the distribution branch carries no .agents/team/,
        # and the DIST_PATHS link-integrity lock of the same lane requires
        # every relative link of a packaged passport to resolve there. The
        # installation annotations stay locked exactly as before.
        agents_md = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        base = "https://github.com/vlv-code/meta-project/blob/dev/.agents/team/"
        self.assertIn(
            f"[Intake Dispatcher]({base}agent-intake-dispatcher/profile.md) [ag-main: orchestrator-hosted, zc-main: orchestrator-hosted]",
            agents_md,
        )
        self.assertIn(
            f"[Lead Developer]({base}agent-dev-lead/profile.md) [ag-main, zc-main]",
            agents_md,
        )
        self.assertIn(
            f"[Quality & Meta-Architecture Guardian]({base}agent-quality-guardian/profile.md) [ag-main, zc-main]",
            agents_md,
        )
        self.assertIn(
            f"[GitHub Steward & Release Captain]({base}agent-github-steward/profile.md) [ag-main, zc-main]",
            agents_md,
        )


# ---------------------------------------------------------------------------
# TestAutoResolveActiveInstallation (Lane Z1-D)
# ---------------------------------------------------------------------------
class TestAutoResolveActiveInstallation(unittest.TestCase):
    """Lane Z1-D: Auto-resolve single active installation when --installation is None."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        _write_minimal_metaproject(self.root, active_harness="antigravity", active_installation="ag-main")

    def tearDown(self):
        self.tmp.cleanup()

    def _set_orchestration(self, installation_id: str, orch: dict):
        reg_file = self.root / ".agents" / "meta-project.json"
        reg = json.loads(reg_file.read_text(encoding="utf-8"))
        reg["installations"][installation_id]["orchestration"] = orch
        reg_file.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    def _add_init_report(self, installation_id: str, run_id: str = "init-test-01"):
        rep_dir = self.root / ".agents" / "reports" / installation_id / "init"
        rep_dir.mkdir(parents=True, exist_ok=True)
        rep_file = rep_dir / f"{run_id}.json"
        rep_file.write_text(json.dumps({
            "run_id": run_id,
            "status": "completed",
            "created_at": "2026-11-25T00:00:00Z",
            "installation_id": installation_id,
        }), encoding="utf-8")
        ptr_file = rep_dir / "latest.json"
        ptr_file.write_text(json.dumps({
            "run_id": run_id,
            "status": "completed",
            "created_at": "2026-11-25T00:00:00Z",
            "path": f"{run_id}.json",
        }), encoding="utf-8")

    def test_case_1_single_active_installation_auto_resolves(self):
        """Case 1: exactly 1 active installation for target harness -> auto-resolve."""
        self._set_orchestration("ag-main", {
            "dispatcher_binding": "standalone",
            "native_orchestrator": True,
        })
        self._add_init_report("ag-main", "init-ag-01")

        report = inspect_repository(self.root, target_harness="antigravity", target_installation=None)

        self.assertEqual(report["state"], "HEALTHY_REGISTERED")
        self.assertEqual(report["runtime_context"]["target_installation"], "ag-main")
        self.assertEqual(report["capabilities"]["roles"]["status"], "available")
        self.assertIsNotNone(report["orchestration"])
        self.assertEqual(report["orchestration"]["installation"], "ag-main")
        self.assertEqual(report["orchestration"]["dispatcher_binding"], "standalone")
        self.assertIsNotNone(report["latest_init_report"])
        self.assertEqual(report["latest_init_report"]["installation_id"], "ag-main")
        self.assertEqual(report["latest_init_report"]["run_id"], "init-ag-01")

    def test_case_2_multiple_active_installations_fail_closed(self):
        """Case 2: 2+ active installations for target harness -> fail-closed (target_installation=None)."""
        reg_file = self.root / ".agents" / "meta-project.json"
        reg = json.loads(reg_file.read_text(encoding="utf-8"))
        reg["installations"]["ag-secondary"] = {
            "harness_id": "antigravity",
            "status": "active",
            "description": "Secondary Antigravity installation",
        }
        reg_file.write_text(json.dumps(reg, indent=2), encoding="utf-8")

        self._add_init_report("ag-main", "init-ag-01")
        self._add_init_report("ag-secondary", "init-ag-02")

        report = inspect_repository(self.root, target_harness="antigravity", target_installation=None)

        self.assertEqual(report["state"], "HEALTHY_REGISTERED")
        self.assertIsNone(report["runtime_context"]["target_installation"])
        self.assertEqual(report["capabilities"]["roles"]["status"], "untested")
        self.assertIsNone(report["orchestration"])
        self.assertIsNone(report["latest_init_report"])

    def test_case_3_zero_active_installations_healthy_new_harness(self):
        """Case 3: 0 active installations for target harness -> HEALTHY_NEW_HARNESS, target_installation=None."""
        report = inspect_repository(self.root, target_harness="cursor", target_installation=None)

        self.assertEqual(report["state"], "HEALTHY_NEW_HARNESS")
        self.assertIsNone(report["runtime_context"]["target_installation"])
        self.assertEqual(report["capabilities"]["roles"]["status"], "untested")
        self.assertIsNone(report["orchestration"])
        self.assertIsNone(report["latest_init_report"])

    def test_case_4_facts_digest_invariance_with_auto_resolved_installation(self):
        """Case 4: top-level keys of --facts-digest remain invariant and reflect auto-resolved installation."""
        report = inspect_repository(self.root, target_harness="antigravity", target_installation=None)
        digest = compute_facts_digest(self.root, report)

        expected_keys = [
            "capabilities",
            "facts_digest_version",
            "harness",
            "installation",
            "slices",
            "state",
        ]
        self.assertEqual(sorted(digest.keys()), expected_keys)
        self.assertEqual(digest["harness"], "antigravity")
        self.assertEqual(digest["installation"], "ag-main")
        self.assertEqual(digest["capabilities"]["roles"], "available")


class TestCapabilitiesHooksOption2B(unittest.TestCase):
    """Option 2B test suite for capabilities.hooks in evaluate_capability_matrix."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = Path(self.tmp)
        self.agents_dir = self.root / ".agents"
        self.pk_dir = self.agents_dir / "project_knowledge"
        self.pk_dir.mkdir(parents=True, exist_ok=True)
        (self.root / "AGENTS.md").write_text("# Passport\n", encoding="utf-8")
        self.check_boundaries = self.root / "scripts" / "check_boundaries.py"
        self.verify_identity = self.root / "scripts" / "verify_identity.py"
        self.check_boundaries.parent.mkdir(parents=True, exist_ok=True)
        self.check_boundaries.write_text("# check_boundaries\n", encoding="utf-8")
        self.verify_identity.write_text("# verify_identity\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _eval(self, common_hooks_dir=None):
        from scripts._inspect_classifier import evaluate_capability_matrix
        return evaluate_capability_matrix(
            repo_root=self.root,
            is_meta_agents=True,
            pk_dir=self.pk_dir,
            check_boundaries_script=self.check_boundaries,
            verify_identity_script=self.verify_identity,
            agents_dir=self.agents_dir,
            roles={},
            target_installation=None,
            common_hooks_dir=common_hooks_dir,
        )

    def test_hooks_unavailable_when_neither_git_nor_harness_installed(self):
        caps = self._eval(common_hooks_dir=None)
        self.assertEqual(caps["hooks"]["status"], "unavailable")
        self.assertIn("not installed", caps["hooks"]["detail"])

    def test_hooks_available_with_git_precommit_only(self):
        git_hooks = self.root / ".git" / "hooks"
        git_hooks.mkdir(parents=True, exist_ok=True)
        (git_hooks / "pre-commit").write_text("#!/bin/sh\npython scripts/check_boundaries.py\n", encoding="utf-8")

        caps = self._eval(common_hooks_dir=git_hooks)
        self.assertEqual(caps["hooks"]["status"], "available")
        self.assertEqual(caps["hooks"]["detail"], "Git pre-commit hook incorporates check_boundaries")

    def test_hooks_available_with_harness_adapter_only(self):
        claude_dir = self.root / ".claude"
        claude_dir.mkdir(parents=True, exist_ok=True)
        (claude_dir / "settings.json").write_text(
            json.dumps({"hooks": {"PreToolUse": [{"command": "python hooks/dispatch.py --harness claude-code"}]}}),
            encoding="utf-8",
        )

        caps = self._eval(common_hooks_dir=None)
        self.assertEqual(caps["hooks"]["status"], "available")
        self.assertIn("Harness hooks active (claude-code, zcode)", caps["hooks"]["detail"])
        self.assertIn("git pre-commit not installed", caps["hooks"]["detail"])

    def test_zcode_reported_in_addition_to_claude_code(self):
        """A67 Item B (Q2, the owner's in-addition ruling): a zcode install
        shares .claude/settings.json with claude-code — the report lists
        zcode IN ADDITION to claude-code (the deliberate over-report: the
        file cannot distinguish which harness wrote it), exactly once."""
        claude_dir = self.root / ".claude"
        claude_dir.mkdir(parents=True, exist_ok=True)
        (claude_dir / "settings.json").write_text(
            json.dumps({"hooks": {"PreToolUse": [{"command": "python hooks/dispatch.py --harness zcode"}]}}),
            encoding="utf-8",
        )

        caps = self._eval(common_hooks_dir=None)
        self.assertEqual(caps["hooks"]["status"], "available")
        self.assertIn(
            "Harness hooks active (claude-code, zcode)",
            caps["hooks"]["detail"],
            "the in-addition naming: both harnesses listed, sorted",
        )
        self.assertEqual(
            caps["hooks"]["detail"].count("zcode"), 1,
            "no double-counting — one zcode entry per marker-bearing file",
        )

    def test_no_phantom_harness_without_the_dispatch_marker(self):
        """A67 Item B adversarial (the injection-awareness guard): the
        .claude/settings.json file's PRESENCE alone must not report
        claude-code or zcode — the marker guard (DISPATCH_MARKER in the
        file content) is what activates the pair; a foreign config or an
        env injection cannot spoof the additive zcode entry."""
        claude_dir = self.root / ".claude"
        claude_dir.mkdir(parents=True, exist_ok=True)
        (claude_dir / "settings.json").write_text(
            json.dumps({"theme": "dark"}), encoding="utf-8"
        )

        caps = self._eval(common_hooks_dir=None)
        self.assertEqual(caps["hooks"]["status"], "unavailable")
        self.assertNotIn("zcode", caps["hooks"]["detail"])
        self.assertNotIn("claude-code", caps["hooks"]["detail"])

    def test_hooks_available_with_both_git_and_multiple_harness_adapters(self):
        git_hooks = self.root / ".git" / "hooks"
        git_hooks.mkdir(parents=True, exist_ok=True)
        (git_hooks / "pre-commit").write_text("#!/bin/sh\ncheck_boundaries\n", encoding="utf-8")

        cursor_dir = self.root / ".cursor"
        cursor_dir.mkdir(parents=True, exist_ok=True)
        (cursor_dir / "hooks.json").write_text(
            json.dumps({"hooks": {"preToolUse": [{"command": "python hooks/dispatch.py --harness cursor"}]}}),
            encoding="utf-8",
        )

        claude_dir = self.root / ".claude"
        claude_dir.mkdir(parents=True, exist_ok=True)
        (claude_dir / "settings.json").write_text(
            json.dumps({"hooks": {"PreToolUse": [{"command": "python hooks/dispatch.py --harness claude-code"}]}}),
            encoding="utf-8",
        )

        caps = self._eval(common_hooks_dir=git_hooks)
        self.assertEqual(caps["hooks"]["status"], "available")
        self.assertEqual(caps["hooks"]["detail"], "Git pre-commit + harness hooks active (claude-code, cursor, zcode)")

    def test_hooks_available_with_antigravity_adapter_only(self):
        from scripts.inspect_meta_project import inspect_repository

        (self.agents_dir / "hooks.json").write_text(
            json.dumps({
                "meta-project-guard": {
                    "PreToolUse": [
                        {
                            "matcher": "edit_file|write_file",
                            "hooks": [
                                {
                                    "type": "command",
                                    "command": "python ../hooks/dispatch.py --harness antigravity --event pre-tool-use",
                                }
                            ],
                        }
                    ]
                }
            }),
            encoding="utf-8",
        )

        report = inspect_repository(self.root)
        hooks_cap = report["capabilities"]["hooks"]
        self.assertEqual(hooks_cap["status"], "available")
        self.assertIn("antigravity", hooks_cap["detail"])

    def test_stale_pre_commit_without_check_privacy_surfaces_advisory(self):
        git_hooks = self.root / ".git" / "hooks"
        git_hooks.mkdir(parents=True, exist_ok=True)
        (git_hooks / "pre-commit").write_text(
            "#!/bin/sh\npython scripts/check_boundaries.py\n", encoding="utf-8"
        )
        (self.root / "scripts" / "check_privacy.py").write_text("#!/usr/bin/env python3\n", encoding="utf-8")

        caps = self._eval(common_hooks_dir=git_hooks)
        self.assertEqual(caps["hooks"]["status"], "available")
        detail = caps["hooks"]["detail"]
        self.assertIn("check_privacy", detail)
        self.assertIn("--install-hook", detail)

        # Once hook incorporates check_privacy, no stale advisory is emitted
        (git_hooks / "pre-commit").write_text(
            "#!/bin/sh\npython scripts/check_boundaries.py\npython scripts/check_privacy.py\n",
            encoding="utf-8",
        )
        caps_fresh = self._eval(common_hooks_dir=git_hooks)
        self.assertEqual(caps_fresh["hooks"]["status"], "available")
        self.assertEqual(caps_fresh["hooks"]["detail"], "Git pre-commit hook incorporates check_boundaries")


# ---------------------------------------------------------------------------
# TestSubagentReporting (owner decision 2026-11-30, issue #3): the inspector
# resolves the transient-subagent policy through resolve_subagent_policy.
# ---------------------------------------------------------------------------
class TestSubagentReporting(unittest.TestCase):
    """Part F: report key "subagents" and the human 'Transient Subagents:' line."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="subagent_reporting_")
        self.root = Path(self.temp_dir).resolve()

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _fixture(self, scenario=_ABSENT):
        _make_fixture(self.root, _ABSENT)
        registry_path = self.root / ".agents" / "meta-project.json"
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        if scenario is not _ABSENT:
            registry["scenario"] = scenario
        registry_path.write_text(json.dumps(registry, indent=2), encoding="utf-8")

    def _fixture_without_registry(self):
        _make_fixture(self.root, _ABSENT)
        (self.root / ".agents" / "meta-project.json").unlink()

    def _subagents_line(self, report):
        lines = format_human_report(report).splitlines()
        matches = [line for line in lines if line.startswith("Transient Subagents:")]
        self.assertTrue(
            matches,
            "human report must contain a 'Transient Subagents:' line; got:\n"
            + "\n".join(lines),
        )
        return matches[0]

    def _binding_line_index(self, report):
        lines = format_human_report(report).splitlines()
        for idx, line in enumerate(lines):
            if line.startswith("Dispatcher Binding:"):
                return idx
        self.fail("Dispatcher Binding line missing from human report")

    def test_enabled_declared(self):
        self._fixture({
            "profile": "active_development",
            "collaboration_model": "solo",
            "verification_policy": "self_check",
            "subagents": "enabled",
        })
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertIn("subagents", report)
        self.assertEqual(report["subagents"], {"policy": "enabled", "source": "registry"})
        sub_line = self._subagents_line(report)
        self.assertIn("enabled (declared in the scenario)", sub_line)
        lines = format_human_report(report).splitlines()
        self.assertEqual(
            lines.index(sub_line), self._binding_line_index(report) + 1,
            "Transient Subagents line must sit directly after Dispatcher Binding",
        )

    def test_disabled_declared_in_registry(self):
        self._fixture({
            "profile": "active_development",
            "collaboration_model": "solo",
            "verification_policy": "self_check",
            "subagents": "disabled",
        })
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertEqual(report["subagents"], {"policy": "disabled", "source": "registry"})
        self.assertIn("disabled (declared in the scenario)", self._subagents_line(report))

    def test_not_declared_defaults_to_disabled(self):
        self._fixture(_ABSENT)
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertEqual(report["subagents"], {"policy": "disabled", "source": "default"})
        self.assertIn(
            "disabled (not declared in the scenario; default)",
            self._subagents_line(report),
        )

    def test_explicit_null_scenario_means_not_declared(self):
        self._fixture({"profile": "active_development", "subagents": None})
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertEqual(report["subagents"], {"policy": "disabled", "source": "default"})
        self.assertIn(
            "disabled (not declared in the scenario; default)",
            self._subagents_line(report),
        )

    def test_none_without_registry(self):
        self._fixture_without_registry()
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertIn("subagents", report)
        self.assertIsNone(report["subagents"])
        self.assertIn("unresolved (no registry context)", self._subagents_line(report))

    def test_none_when_registry_corrupted(self):
        self._fixture(_ABSENT)
        registry_path = self.root / ".agents" / "meta-project.json"
        registry_path.write_text("{not json at all", encoding="utf-8")
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertIsNone(report["subagents"])
        self.assertIn("unresolved (no registry context)", self._subagents_line(report))


# ---------------------------------------------------------------------------
# TestInteractionModeReporting (Wave U lane U3): the inspector resolves the
# effective interaction mode through resolve_interaction_mode (rule T3), so a
# launch never acts on the raw registry key.
# ---------------------------------------------------------------------------
class TestInteractionModeReporting(unittest.TestCase):
    """Report key "interaction_mode" and the human 'Interaction Mode:' line."""

    HOSTED = {
        "native_orchestrator": True,
        "dispatcher_binding": "orchestrator-hosted",
    }
    RELAY_ON = {
        "profile": "active_development",
        "collaboration_model": "triad",
        "verification_policy": "strict_independent",
        "handoff_relay": "enabled",
    }

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="interaction_mode_reporting_")
        self.addCleanup(shutil.rmtree, self.temp_dir, ignore_errors=True)
        self.root = Path(self.temp_dir).resolve()
        _make_fixture(self.root, _ABSENT)

    def _fixture(self, orchestration=_ABSENT, scenario=_ABSENT):
        """Rewrite the registry of the fixture: the orchestration block of the
        target installation and the scenario (_ABSENT = removed)."""
        registry_path = self.root / ".agents" / "meta-project.json"
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        installation = registry["installations"][INSTALLATION]
        installation.pop("orchestration", None)
        registry.pop("scenario", None)
        if orchestration is not _ABSENT:
            installation["orchestration"] = orchestration
        if scenario is not _ABSENT:
            registry["scenario"] = scenario
        registry_path.write_text(json.dumps(registry, indent=2), encoding="utf-8")

    def _lines(self, report):
        return format_human_report(report).splitlines()

    def _mode_line(self, report):
        lines = self._lines(report)
        matches = [line for line in lines if line.startswith("Interaction Mode:")]
        self.assertEqual(len(matches), 1, "\n".join(lines))
        return matches[0]

    def test_chain_that_can_run(self):
        self._fixture({**self.HOSTED, "interaction_mode": "chain"}, self.RELAY_ON)
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertEqual(
            report["interaction_mode"], {"mode": "chain", "source": "registry", "note": ""}
        )
        self.assertIn("chain (declared in the registry)", self._mode_line(report))

    def test_route_declared(self):
        self._fixture({**self.HOSTED, "interaction_mode": "route"}, self.RELAY_ON)
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertEqual(
            report["interaction_mode"], {"mode": "route", "source": "registry", "note": ""}
        )
        self.assertIn("route (declared in the registry)", self._mode_line(report))

    def test_nothing_declared_defaults_to_route(self):
        self._fixture()
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertEqual(
            report["interaction_mode"], {"mode": "route", "source": "default", "note": ""}
        )
        self.assertIn(
            "route (default: not declared in the registry)", self._mode_line(report)
        )

    def test_a_chain_that_cannot_run_resolves_to_route_with_the_reason(self):
        # Rule T3: chain needs orchestrator-hosted and an enabled relay. The
        # raw key says chain; the effective mode is route, and the line says why.
        cases = (
            ({**self.HOSTED, "interaction_mode": "chain"}, _ABSENT, "handoff_relay"),
            ({"dispatcher_binding": "standalone", "interaction_mode": "chain"}, self.RELAY_ON, "dispatcher_binding"),
        )
        for orchestration, scenario, reason in cases:
            with self.subTest(reason=reason):
                self._fixture(orchestration, scenario)
                report = inspect_repository(self.root, HARNESS, INSTALLATION)
                resolved = report["interaction_mode"]
                self.assertEqual((resolved["mode"], resolved["source"]), ("route", "fallback"))
                self.assertIn(reason, resolved["note"])
                self.assertIn(f"route (fallback: {resolved['note']})", self._mode_line(report))

    def test_none_without_registry(self):
        self._fixture({**self.HOSTED, "interaction_mode": "chain"}, self.RELAY_ON)
        (self.root / ".agents" / "meta-project.json").unlink()
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertIn("interaction_mode", report)
        self.assertIsNone(report["interaction_mode"])
        self.assertIn("unresolved (no registry context)", self._mode_line(report))

    def test_none_when_registry_corrupted(self):
        self._fixture({**self.HOSTED, "interaction_mode": "chain"}, self.RELAY_ON)
        (self.root / ".agents" / "meta-project.json").write_text(
            "{not json at all", encoding="utf-8"
        )
        report = inspect_repository(self.root, HARNESS, INSTALLATION)
        self.assertIsNone(report["interaction_mode"])
        self.assertIn("unresolved (no registry context)", self._mode_line(report))

    def test_the_line_sits_after_transient_subagents(self):
        self._fixture()
        lines = self._lines(inspect_repository(self.root, HARNESS, INSTALLATION))
        order = [
            next(index for index, line in enumerate(lines) if line.startswith(prefix))
            for prefix in ("Dispatcher Binding:", "Transient Subagents:", "Interaction Mode:")
        ]
        self.assertEqual(order, sorted(order))


class TestLedgerDigestModes(unittest.TestCase):
    """A23 (packet h-2edb46e706fc): the addressed ledger reading -
    `--active-tasks` and `--assignment N` are read-only digest modes built
    on the record_step parsers. Drift is REPORTED, never repaired; the
    --facts-digest contract is invariant; multiple open assignments are
    presented, never silently picked."""

    ACTOR_DISPATCHER = "acme/app::zcode::t9::agent-intake-dispatcher"
    ACTOR_DEV = "acme/app::zcode::t9::agent-dev-lead"
    ACTOR_GUARDIAN = "acme/app::zcode::t9::agent-quality-guardian"

    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="a23-ledger-")
        self.root = Path(self._tmp)
        self.pk = self.root / ".agents" / "project_knowledge"
        self.pk.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self._tmp, ignore_errors=True)

    # -- fixtures ------------------------------------------------------------

    def _write_ledger(self, text):
        (self.pk / "tasks.md").write_text(text, encoding="utf-8")

    def _read_ledger(self):
        return (self.pk / "tasks.md").read_text(encoding="utf-8")

    def _tree_digest(self):
        digest = hashlib.sha256()
        for path in sorted(self.root.rglob("*")):
            if path.is_file():
                digest.update(str(path.relative_to(self.root)).encode("utf-8"))
                digest.update(path.read_bytes())
        return digest.hexdigest()

    def _two_open_ledger(self):
        """A ledger in the live shape: one closed Assignment with its step,
        two open ones, a stale status line and a stale Active Objective, a
        probe, a cross-reference and one open blocker."""
        d = self.ACTOR_DISPATCHER
        return "\n".join([
            "# Current and Active Project Tasks",
            "",
            "## Active Objective",
            "- **Task:** Assignment 21 COMPLETE - the old tail.",
            "- **Initiator:** User",
            "- **Start Date:** 2026-12-14",
            "",
            "---",
            "",
            "## Execution Plan and Checklist",
            "",
            f"- [x] [{d} @ 2026-12-17 09:00] **Assignment 21:** the closed one",
            "  - plan: n/a",
            "  - mode: route",
            "  - status: closed — 1 of 1 tasks closed",
            f"- [x] [{d} @ 2026-12-17 09:30] Step 470: the closed step of 21",
            "",
            f"- [>] [{d} @ 2026-12-18 09:00] **Assignment 22:** the first open one",
            "  - plan: docs/superpowers/plans/a22.md",
            "  - mode: route",
            "  - status: open — 0 of 1 tasks closed",
            f"- [>] [{self.ACTOR_DEV} @ 2026-12-18 09:30] Step 480: a task under 22",
            "  - goal: the goal of 480",
            "  - decided: n/a",
            "  - done: n/a",
            "  - open: n/a",
            "  - next: continue 480",
            "",
            f"- [>] [{d} @ 2026-12-18 10:00] **Assignment 23:** the second open one",
            "  - plan: n/a",
            "  - mode: route",
            "  - status: open — 1 of 1 tasks closed",
            f"- [?] [{self.ACTOR_DEV} @ 2026-12-18 10:30] PROBE: hypothesis one + a discriminator",
            f"- [>] [{self.ACTOR_GUARDIAN} @ 2026-12-18 11:00] Step 481: a task under 23 mentioning Assignment 22",
            "  - goal: the goal of 481",
            "  - decided: n/a",
            "  - done: n/a",
            "  - open: the guard review",
            "  - next: finish 481",
            "",
            "---",
            "",
            "## Delegated Subtasks and Blockers",
            f"- `[{self.ACTOR_DEV} -> {self.ACTOR_GUARDIAN} @ 2026-12-18 10:00]`: an open blocker line",
            "- `[a -> b @ 2026-12-17 10:00]`: a completed delegation [COMPLETED].",
            "",
        ]) + "\n"

    def _run(self, *extra):
        cmd = [sys.executable, "-B", str(SCRIPT_PATH), "--repo-root", str(self.root), *extra]
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=120)

    def _digest_json(self, *extra):
        res = self._run(*extra)
        self.assertEqual(res.returncode, 0, f"rc={res.returncode} stderr={res.stderr}")
        return json.loads(res.stdout), res

    # -- the two modes --------------------------------------------------------

    def test_active_tasks_presents_every_open_assignment_and_never_picks_one(self):
        self._write_ledger(self._two_open_ledger())
        payload, _ = self._digest_json("--active-tasks", "--json")
        self.assertEqual(payload["mode"], "active-tasks")
        self.assertFalse(payload["legacy"])
        self.assertIsNone(payload["requested"])
        self.assertEqual(payload["open_assignments"], [22, 23])
        self.assertEqual([a["number"] for a in payload["assignments"]], [22, 23])
        res = self._run("--active-tasks")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("Assignment 22", res.stdout)
        self.assertIn("Assignment 23", res.stdout)

    def test_assignment_digest_surfaces_every_required_field(self):
        self._write_ledger(self._two_open_ledger())
        plans = self.root / "docs" / "superpowers" / "plans"
        plans.mkdir(parents=True)
        (plans / "a22.md").write_text(
            "# Plan A22\n\n## Acceptance criteria\n\n- the battery is green\n", encoding="utf-8"
        )
        payload, _ = self._digest_json("--assignment", "23", "--json")
        self.assertEqual(payload["mode"], "assignment")
        self.assertEqual(payload["requested"], 23)
        self.assertEqual(len(payload["assignments"]), 1)
        a = payload["assignments"][0]
        self.assertEqual(a["number"], 23)
        self.assertEqual(a["title"], "the second open one")
        self.assertEqual(a["actor"], self.ACTOR_DISPATCHER)
        self.assertEqual(a["row_status"], ">")
        self.assertEqual(a["plan"], "n/a")
        self.assertIsNotNone(a["acceptance_gap"], "plan n/a marks the acceptance gap")
        self.assertIn("n/a", a["acceptance_gap"])
        self.assertEqual(a["mode"], "route")
        self.assertEqual(a["recorded_status"], "open — 1 of 1 tasks closed")
        self.assertEqual(a["computed_status"], "open — 0 of 2 tasks closed")
        self.assertIsNotNone(a["status_drift"])
        self.assertEqual(
            a["steps"],
            {"total": 2, "closed": 0, "in_flight": 1, "probes": 1, "pending": 0, "malformed": 0},
        )
        self.assertTrue(a["open_rows"], "the open rows of the unit are listed")
        cp = a["last_open_checkpoint"]
        self.assertIsNotNone(cp)
        self.assertEqual(cp["actor"], self.ACTOR_GUARDIAN)
        self.assertEqual(cp["goal"], "the goal of 481")
        self.assertEqual(cp["open"], "the guard review")
        self.assertEqual(cp["next"], "finish 481")
        self.assertEqual(a["dependencies"], [22])
        self.assertTrue(
            any("PROBE" in h and "hypothesis" in h for h in a["hypotheses"]),
            a["hypotheses"],  # the classifier names a probe by header[:80]
        )
        lines = self._read_ledger().splitlines()
        row = next(i for i, line in enumerate(lines) if "**Assignment 23:**" in line)
        self.assertEqual(a["span"]["start"], row + 1)
        self.assertEqual(lines[a["span"]["end"] - 1].strip(), "- next: finish 481")
        # the clean neighbour: recorded == computed, no drift
        payload2, _ = self._digest_json("--assignment", "22", "--json")
        b = payload2["assignments"][0]
        self.assertIsNone(b["status_drift"])
        self.assertIsNone(b["acceptance_gap"], "the plan carries the acceptance marker")
        self.assertEqual(b["dependencies"], [])
        self.assertEqual(b["steps"]["total"], 1)

    def test_drift_is_reported_and_never_repaired(self):
        self._write_ledger(self._two_open_ledger())
        before = self._read_ledger()
        payload, _ = self._digest_json("--active-tasks", "--json")
        drift = payload["drift"]
        self.assertTrue(any(d.startswith("status: Assignment 23") for d in drift), drift)
        self.assertTrue(any("active-objective" in d and "21" in d for d in drift), drift)
        self.assertEqual(len(drift), 2, drift)
        self.assertEqual(self._read_ledger(), before, "a read never repairs the ledger")

    def test_acceptance_gap_marks_and_returns_the_plan_reference(self):
        self._write_ledger(self._two_open_ledger())
        plans = self.root / "docs" / "superpowers" / "plans"
        plans.mkdir(parents=True)
        (plans / "a22.md").write_text("# Plan A22\n\nNo criteria here.\n", encoding="utf-8")
        payload, _ = self._digest_json("--assignment", "22", "--json")
        gap = payload["assignments"][0]["acceptance_gap"]
        self.assertIn("a22.md", gap, "the gap returns the plan reference")
        (plans / "a22.md").write_text(
            "# Plan A22\n\n## Acceptance criteria\n- green\n", encoding="utf-8"
        )
        payload2, _ = self._digest_json("--assignment", "22", "--json")
        self.assertIsNone(payload2["assignments"][0]["acceptance_gap"])
        (plans / "a22.md").unlink()
        payload3, _ = self._digest_json("--assignment", "22", "--json")
        self.assertIn("does not resolve", payload3["assignments"][0]["acceptance_gap"])

    def test_legacy_step_ledger_fallback_when_no_assignments_exist(self):
        self._write_ledger("\n".join([
            "# Current and Active Project Tasks",
            "",
            "## Execution Plan and Checklist",
            "",
            f"- [>] [{self.ACTOR_DEV} @ 2026-12-18 09:00] Step 401: an in-flight step",
            "  - goal: legacy goal",
            "  - next: legacy next",
            "",
            f"- [?] [{self.ACTOR_DEV} @ 2026-12-18 09:30] PROBE: legacy hypothesis + discriminator",
            "",
            f"- [x] [{self.ACTOR_DEV} @ 2026-12-17 09:00] Step 400: a closed step",
            "",
        ]) + "\n")
        payload, _ = self._digest_json("--active-tasks", "--json")
        self.assertTrue(payload["legacy"])
        self.assertEqual(payload["assignments"], [])
        steps = payload["open_steps"]
        self.assertEqual([s["status"] for s in steps], [">", "?"])
        self.assertIn("Step 401", steps[0]["title"])
        self.assertEqual(steps[0]["line"], 5)
        res = self._run("--active-tasks")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("legacy", res.stdout.lower())
        payload2, _ = self._digest_json("--assignment", "1", "--json")
        self.assertTrue(payload2["legacy"])
        self.assertEqual(payload2["assignments"], [])
        self.assertTrue(any("no Assignment" in n for n in payload2["notes"]), payload2["notes"])

    def test_unknown_and_closed_assignment_numbers_are_reported_not_fatal(self):
        self._write_ledger(self._two_open_ledger())
        payload, _ = self._digest_json("--assignment", "99", "--json")
        self.assertEqual(payload["assignments"], [])
        self.assertTrue(any("99" in n for n in payload["notes"]), payload["notes"])
        payload2, _ = self._digest_json("--assignment", "21", "--json")
        a = payload2["assignments"][0]
        self.assertEqual(a["number"], 21)
        self.assertEqual(a["row_status"], "x")
        self.assertTrue(any("closed" in n for n in a["notes"]), a["notes"])

    def test_malformed_rows_are_reported_not_fatal(self):
        self._write_ledger("\n".join([
            "# Current and Active Project Tasks",
            "",
            "## Execution Plan and Checklist",
            "",
            f"- [>] [{self.ACTOR_DISPATCHER} @ 2026-12-18 09:00] **Assignment 30:** a gap-filled unit",
            "- [>] [actor-without-stamp-format Step 491: a row without a valid stamp",
            "",
        ]) + "\n")
        res = self._run("--assignment", "30", "--json")
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertNotIn("Traceback", res.stderr)
        payload = json.loads(res.stdout)
        a = payload["assignments"][0]
        self.assertEqual(a["steps"]["malformed"], 1)
        self.assertIsNone(a["recorded_status"])
        self.assertTrue(any("status" in d for d in payload["drift"]), payload["drift"])
        self.assertTrue(any("stamp" in n for n in a["notes"]), a["notes"])

    def test_missing_ledger_refuses_cleanly(self):
        res = self._run("--active-tasks")
        self.assertNotEqual(res.returncode, 0)
        self.assertNotIn("Traceback", res.stderr)
        self.assertIn("tasks.md", res.stderr)

    def test_facts_digest_contract_is_invariant(self):
        self._write_ledger(self._two_open_ledger())
        res = self._run("--facts-digest")
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(
            sorted(data),
            ["capabilities", "facts_digest_version", "harness", "installation", "slices", "state"],
        )
        res2 = self._run("--facts-digest", "--active-tasks")
        self.assertEqual(res2.returncode, 2)
        self.assertIn("cannot combine", res2.stderr)

    def test_digest_modes_are_read_only(self):
        self._write_ledger(self._two_open_ledger())
        before = self._tree_digest()
        for extra in (
            ["--active-tasks"],
            ["--assignment", "23"],
            ["--active-tasks", "--json"],
            ["--assignment", "22", "--json"],
        ):
            res = self._run(*extra)
            self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self._tree_digest(), before, "a digest run writes nothing")

    def test_flag_combinations_and_bad_numbers_are_refused(self):
        self._write_ledger(self._two_open_ledger())
        for args in (
            ["--active-tasks", "--assignment", "22"],
            ["--active-tasks", "--facts-digest"],
            ["--assignment", "22", "--facts-digest"],
        ):
            res = self._run(*args)
            self.assertEqual(res.returncode, 2, f"{args}: stderr={res.stderr}")
            self.assertIn("cannot combine", res.stderr)
        for args in (["--assignment", "0"], ["--assignment=-3"]):
            res = self._run(*args)
            self.assertEqual(res.returncode, 2, f"{args}: stderr={res.stderr}")
            self.assertIn("positive", res.stderr)

    def test_text_mode_renders_the_digest(self):
        self._write_ledger(self._two_open_ledger())
        res = self._run("--active-tasks")
        self.assertEqual(res.returncode, 0, res.stderr)
        out = res.stdout
        self.assertIn("Assignment 22", out)
        self.assertIn("Assignment 23", out)
        self.assertIn("[DRIFT]", out)
        self.assertIn("an open blocker line", out)
        self.assertIn("lines ", out)


class TestW13aCoreLeafContracts(unittest.TestCase):
    """The W13a transfer contracts (packet h-0496d0e7d229, the Position B
    ruling of 2026-12-22).

    RED-first: the two core data leaves do not exist yet, the classifier
    still defines the P4 constant, and the manifest pins carry the
    pre-transfer state. The zero-degradation test is the discriminator
    between the ruled Position B (inert data in core leaves, the scan loop
    stays runtime) and the scoping's Position A (adapter + injection, the
    hooks capability degrading to UNTESTED on a bare CLI): through
    inspect_repository with NO detection injection anywhere, a repo with an
    installed harness adapter must yield a MEASURED hooks capability.
    """

    def test_foreign_rules_leaf_holds_the_table_verbatim(self):
        from scripts import _foreign_rules

        self.assertEqual(
            _foreign_rules.FOREIGN_RULE_FILES,
            [
                "CLAUDE.md",
                ".cursorrules",
                ".cursor/rules",
                ".windsurfrules",
                ".copilot-instructions.md",
            ],
            "the P4 table moved verbatim — names AND order",
        )

    def test_harness_configs_leaf_holds_the_pairs_and_marker(self):
        from scripts import _harness_configs

        self.assertEqual(_harness_configs.DISPATCH_MARKER, "hooks/dispatch.py")
        self.assertEqual(
            _harness_configs.HARNESS_CONFIG_PATHS,
            [
                ("antigravity", ".agents/hooks.json"),
                ("claude-code", ".claude/settings.json"),
                ("zcode", ".claude/settings.json"),
                ("cursor", ".cursor/hooks.json"),
                ("gemini", ".gemini/settings.json"),
                ("codex", ".codex/hooks.json"),
                ("copilot", ".github/hooks/meta-project.json"),
            ],
            "the seven pairs — the six P5 verbatim + the zcode in-addition "
            "(A67 Item B) — repo-root-relative",
        )

    def test_readme_documents_the_zcode_over_report_caveat(self):
        """A67 Item B (Q2): the over-report caveat is owner-visible — the
        README note states that a zcode install shares .claude/settings.json
        and is reported in addition to claude-code."""
        readme = (REPO_ROOT / "hooks" / "README.md").read_text(encoding="utf-8")
        self.assertIn("over-report", readme)

    def test_the_classifier_no_longer_defines_the_p4_constant(self):
        from scripts import _inspect_classifier

        self.assertFalse(
            hasattr(_inspect_classifier, "FOREIGN_RULE_FILES"),
            "the P4 constant lives in scripts/_foreign_rules.py (register "
            "row 71) — the classifier must not keep a second source",
        )

    def test_the_inspector_re_exports_the_leaf_table(self):
        from scripts import _foreign_rules, inspect_meta_project

        self.assertIs(
            inspect_meta_project.FOREIGN_RULE_FILES,
            _foreign_rules.FOREIGN_RULE_FILES,
            "the re-export must be the leaf object (zero regression for "
            "the __all__ consumers)",
        )
        self.assertIn("FOREIGN_RULE_FILES", inspect_meta_project.__all__)

    def test_the_capability_matrix_consumes_the_core_leaf(self):
        source = (REPO_ROOT / "scripts" / "_inspect_classifier.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("HARNESS_CONFIG_PATHS", source)
        self.assertIn("DISPATCH_MARKER", source)
        self.assertNotIn(
            "hooks/dispatch.py",
            source,
            "the marker literal moved to the leaf — the runtime loop "
            "consumes DISPATCH_MARKER, it does not carry its own copy "
            "(the comment text must name the marker, not spell it)",
        )

    def test_no_runtime_to_adapter_edge_introduced(self):
        """The P4 adversarial leg, named locally: neither rewired runtime
        module may grow an adapter import. The direction lock
        (test_layer_boundaries.TestDirectionLock) owns the graph-level
        contract; this guard points a regression at the two files."""
        import ast

        for path in (
            "scripts/inspect_meta_project.py",
            "scripts/_inspect_classifier.py",
        ):
            tree = ast.parse((REPO_ROOT / path).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    self.assertFalse(
                        node.module.startswith(
                            ("scripts._adapters", "_adapters")
                        ),
                        f"{path} imports the adapter layer: {node.module}",
                    )
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertFalse(
                            alias.name.startswith(
                                ("scripts._adapters", "_adapters")
                            ),
                            f"{path} imports the adapter layer: {alias.name}",
                        )

    def test_bare_cli_measures_active_harnesses_no_injection(self):
        """THE zero-degradation discriminator (Position B vs Position A):
        through the full inspect path with no detection injection — no
        parameter, no seam, no environment — an installed harness adapter
        yields a MEASURED hooks capability. Position A's injection chain
        would answer None here and degrade the capability to untested."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cursor_dir = root / ".cursor"
            cursor_dir.mkdir()
            (cursor_dir / "hooks.json").write_text(
                json.dumps(
                    {
                        "hooks": {
                            "preToolUse": [
                                {
                                    "command": "python hooks/dispatch.py --harness cursor"
                                }
                            ]
                        }
                    }
                ),
                encoding="utf-8",
            )
            report = inspect_repository(root)
            hooks_cap = report["capabilities"]["hooks"]
            self.assertNotEqual(
                hooks_cap["status"],
                "untested",
                "a bare CLI must never degrade the measured hooks "
                "capability (the Position A failure mode)",
            )
            self.assertEqual(hooks_cap["status"], "available")
            self.assertIn("cursor", hooks_cap["detail"])


if __name__ == "__main__":
    unittest.main()
