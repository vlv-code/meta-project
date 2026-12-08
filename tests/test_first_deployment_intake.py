"""
First deployment, in the order the skills prescribe it (Wave S live run,
2026-12-08, Step 164): init report -> manage registers the roles and edits
the AGENTS.md roster -> manage report.

The intake compares every essential input except the registry by content
fingerprint, so the roster edit makes the init report stale and the manage
report is refused; a repeat init run after the roster edit admits it. These
tests pin that order against the real CLI, so that the step the manage skill
prescribes in Phase 6 stays true. The engine stays strict on purpose:
loosening the fingerprint check would hide passport drift.
"""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

import tests.test_audit_regressions as audit

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "manage_reports.py"
PROJECT_ID = "acme/app"
INSTALLATION = "zc-live"
HARNESS = "zcode"
# The convention a live operator used for the role-less initializing agent.
OPERATOR = f"{PROJECT_ID}::{HARNESS}::{INSTALLATION}::agent-dev-lead"
ROLES = ("agent-intake-dispatcher", "agent-dev-lead")
MODEL = "account:plan/Model-Flash$low"
SESSION_ID = "sess_01234567-89ab-cdef-0123-456789abcdef"
SCENARIO = {
    "profile": "active_development",
    "collaboration_model": "quad",
    "verification_policy": "strict_independent",
    "handoff_relay": "enabled",
    "unresolved_questions": [],
}
PASSPORT = (
    "# Project Passport: fixture\n\n"
    "## 7. Project Agent Team & Multi-Harness Identity (.agents/team/)\n"
    "- **Active Team Roster:**\n"
    "- *(No roles deployed yet.)*\n"
)
ROSTER_LINE = (
    "- [{title}](.agents/team/{role}/profile.md) — fixture scope "
    "(invoked by: \"fixture\")\n"
)
STALE_PASSPORT = "essential input changed since report: AGENTS.md"
NO_BASELINE = "not found in the git tree at report commit"


def _actor(role: str) -> str:
    return f"{PROJECT_ID}::{HARNESS}::{INSTALLATION}::{role}"


def _binding(role: str) -> dict:
    return {
        INSTALLATION: {
            "actor_id": _actor(role),
            "status": "active",
            "profile_path": f".agents/team/{role}/profile.md",
        }
    }


def _registry(with_roles: bool) -> dict:
    data = {
        "schema_version": "1.1.0",
        "project_id": PROJECT_ID,
        "installations": {
            INSTALLATION: {"harness_id": HARNESS, "status": "active"}
        },
        "roles": {},
    }
    if with_roles:
        for role in ROLES:
            data["roles"][role] = {
                "description": "fixture role",
                "bindings": _binding(role),
            }
        data["installations"][INSTALLATION]["orchestration"] = {
            "native_orchestrator": True,
            "dispatcher_binding": "orchestrator-hosted",
        }
    return data


def _profile(role: str) -> str:
    return (
        "---\n"
        f'name: "{role}"\n'
        f'role_id: "{role}"\n'
        f'harness_id: "{HARNESS}"\n'
        f'installation_id: "{INSTALLATION}"\n'
        f'actor_id: "{_actor(role)}"\n'
        'description: "fixture role"\n'
        "---\n"
        f"# Agent Role Passport: {role}\n"
    )


def _manage_data(changes=None) -> dict:
    declared = [
        {
            "kind": "add_role",
            "role_id": role,
            "installation": INSTALLATION,
            "path": f".agents/team/{role}/profile.md",
        }
        for role in ROLES
    ]
    declared.append({"kind": "set_orchestration", "installation": INSTALLATION})
    return {
        "changes": declared if changes is None else changes,
        "scenario": dict(SCENARIO),
        "roles": {"preserved": [], "created": list(ROLES), "adapted": [], "archived": []},
        "bindings": {role: _binding(role) for role in ROLES},
        "launch": {
            "binding": "orchestrator-hosted",
            "models": {role: MODEL for role in ROLES},
            "roles": {
                ROLES[0]: {
                    "session_id": SESSION_ID,
                    "model": MODEL,
                    "activation": "verified",
                    "attempts": 1,
                    "detail": f"ACTIVATED | {_actor(ROLES[0])} | identity=0 errors",
                },
                ROLES[1]: {"model": MODEL, "activation": "skipped"},
            },
        },
    }


class TestFirstDeploymentOrder(audit.TempRootTestCase):
    """The written order of a first deployment, run through the real CLI."""

    def setUp(self):
        super().setUp()
        self.repo = self.sub("repo")

    def _git(self, *args: str) -> None:
        res = audit._git(self.repo, *args)
        self.assertEqual(res.returncode, 0, res.stderr)

    def _write(self, rel: str, text: str) -> None:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def _scaffold(self, *, commit: bool = True) -> None:
        """The state init leaves behind: a passport without a roster and a
        registry without roles."""
        audit._git(self.repo, "init", "-q")
        audit._git(self.repo, "config", "user.email", "test@example.com")
        audit._git(self.repo, "config", "user.name", "Test")
        self._write("README.md", "# fixture project\n")
        self._commit("project code")
        self._write("AGENTS.md", PASSPORT)
        self._write(".agents/project_knowledge/boundaries.md", audit.MINIMAL_BOUNDARIES)
        self._write(".agents/meta-project.json", json.dumps(_registry(False), indent=2))
        if commit:
            self._commit("scaffold")

    def _commit(self, message: str) -> None:
        self._git("add", "-A")
        self._git("commit", "-qm", message)

    def _cli(self, *args: str) -> subprocess.CompletedProcess:
        command = [sys.executable, str(SCRIPT), *args]
        command += ["--repo-root", str(self.repo), "--json"]
        return subprocess.run(command, capture_output=True, text=True, encoding="utf-8")

    def _init(self) -> str:
        scenario = self.root / "scenario.json"
        scenario.write_text(json.dumps(SCENARIO), encoding="utf-8")
        res = self._cli(
            "init", "--action", "create",
            "--installation", INSTALLATION, "--harness", HARNESS,
            "--actor", OPERATOR, "--status", "completed",
            "--scenario-file", str(scenario),
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        return json.loads(res.stdout)["run_id"]

    def _deploy(self, *, commit: bool = True) -> None:
        """What manage does before its report: roles in the registry (Phase
        5.2) and the roster in the passport (Phase 5.6)."""
        self._write(".agents/meta-project.json", json.dumps(_registry(True), indent=2))
        for role in ROLES:
            self._write(f".agents/team/{role}/profile.md", _profile(role))
        self._annotate_roster()
        if commit:
            self._commit("deploy the quad")

    def _annotate_roster(self) -> None:
        passport = (self.repo / "AGENTS.md").read_text(encoding="utf-8")
        roster = "".join(ROSTER_LINE.format(role=role, title=role) for role in ROLES)
        passport = passport.replace("- *(No roles deployed yet.)*\n", roster)
        self._write("AGENTS.md", passport)

    def _manage(self, init_run_id: str, changes=None) -> subprocess.CompletedProcess:
        data = self.root / f"manage-{init_run_id}.json"
        data.write_text(json.dumps(_manage_data(changes)), encoding="utf-8")
        return self._cli(
            "manage", "--action", "create",
            "--installation", INSTALLATION, "--harness", HARNESS,
            "--actor", OPERATOR, "--init-run-id", init_run_id,
            "--status", "completed", "--data-file", str(data),
        )

    def _manage_reports(self) -> list:
        folder = self.repo / ".agents" / "reports" / INSTALLATION / "manage"
        return sorted(p.name for p in folder.glob("manage-*.json")) if folder.is_dir() else []

    def test_the_roster_edit_stales_the_init_report_even_when_committed(self):
        self._scaffold()
        init_run_id = self._init()
        self._deploy()  # passport and registry both committed
        res = self._manage(init_run_id)
        self.assertNotEqual(res.returncode, 0, res.stdout)
        self.assertIn(STALE_PASSPORT, res.stderr)
        self.assertNotIn(NO_BASELINE, res.stderr)
        self.assertEqual(self._manage_reports(), [], "a refused intake wrote a report")

    def test_the_declared_delta_is_checked_against_the_committed_scaffold(self):
        # In the refused pass the registry delta is still verified against
        # the committed scaffold: an undeclared role is named.
        self._scaffold()
        init_run_id = self._init()
        self._deploy()
        partial = [c for c in _manage_data()["changes"] if c.get("role_id") != ROLES[0]]
        res = self._manage(init_run_id, changes=partial)
        self.assertNotEqual(res.returncode, 0, res.stdout)
        self.assertIn(ROLES[0], res.stderr)

    def test_an_uncommitted_scaffold_cannot_anchor_the_registry_delta(self):
        self._scaffold(commit=False)
        init_run_id = self._init()
        self._deploy(commit=False)
        res = self._manage(init_run_id)
        self.assertNotEqual(res.returncode, 0, res.stdout)
        self.assertIn(STALE_PASSPORT, res.stderr)
        self.assertIn(NO_BASELINE, res.stderr)

    def test_a_repeat_init_run_after_the_roster_edit_admits_the_report(self):
        self._scaffold()
        self._init()
        self._deploy()
        fresh_run_id = self._init()  # Scenario 3: zero scaffolding changes
        res = self._manage(fresh_run_id)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        saved = json.loads(res.stdout)
        report = json.loads(Path(saved["report_path"]).read_text(encoding="utf-8"))
        self.assertEqual(report["init_run_id"], fresh_run_id)
        self.assertEqual(report["launch"]["roles"][ROLES[0]]["session_id"], SESSION_ID)
        self.assertEqual(len(self._manage_reports()), 1)

    def test_the_repeat_init_must_come_after_the_roster_edit(self):
        # A repeat init run before the roster edit certifies the old passport:
        # the later roster edit stales that report again.
        self._scaffold()
        self._deploy()
        early_run_id = self._init()
        passport_path = self.repo / "AGENTS.md"
        passport_path.write_text(
            passport_path.read_text(encoding="utf-8")
            + "\n*(binding annotated after the repeat init run)*\n",
            encoding="utf-8",
        )
        res = self._manage(early_run_id)
        self.assertNotEqual(res.returncode, 0, res.stdout)
        self.assertIn(STALE_PASSPORT, res.stderr)
        self.assertEqual(self._manage_reports(), [])


if __name__ == "__main__":
    unittest.main()
