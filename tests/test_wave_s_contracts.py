"""
Wave S — text contracts for the skill lanes (plan
docs/superpowers/plans/2026-12-07-wave-s-native-session-orchestration.md).

S3  init-meta-project:  the session-tool probe, the mode question, `quad`,
    the report fields that carry the choice to manage.
S2  manage-meta-project: `quad`, the one-time role-to-model agreement, the
    launch step and the shared procedure in references/session-launch.md.
S5  Tier 1:             the red line that keeps session tools with the
    dispatcher.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INIT_SKILL = REPO_ROOT / "skills" / "init-meta-project" / "SKILL.md"
MANAGE_SKILL = REPO_ROOT / "skills" / "manage-meta-project" / "SKILL.md"
LAUNCH_REFERENCE = (
    REPO_ROOT / "skills" / "manage-meta-project" / "references" / "session-launch.md"
)
SYSTEM_PROMPTS = (
    REPO_ROOT / "skills" / "manage-meta-project" / "resources" / "system_prompt.md",
    REPO_ROOT / "templates" / "team" / "system_prompt.md",
)
COMPETENCIES = REPO_ROOT / "skills" / "manage-meta-project" / "references" / "competencies.md"
SESSION_TOOLS = (
    "ListProjects",
    "ListModels",
    "CreateSession",
    "SendToSession",
    "WaitSessions",
    "ReadSession",
    "InterruptSession",
)


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _assert_phrases(test, text, phrases, label):
    for phrase in phrases:
        test.assertIn(phrase, text, f"{label} must contain {phrase!r}")


class TestInitSkillWaveS(unittest.TestCase):
    """Lane S3."""

    @classmethod
    def setUpClass(cls):
        cls.text = _text(INIT_SKILL)

    def test_phase_1_probes_the_session_tools(self):
        _assert_phrases(
            self,
            self.text,
            [*SESSION_TOOLS, "never an inference from the harness name"],
            "init SKILL.md",
        )

    def test_scenario_menu_lists_quad(self):
        self.assertIn("`quad`", self.text)

    def test_mode_question_offers_both_bindings_and_the_relay_precondition(self):
        _assert_phrases(
            self,
            self.text,
            ["orchestrator-hosted", "`standalone`", "`handoff_relay`", "`enabled`"],
            "init SKILL.md",
        )

    def test_report_fields_carry_the_choice_to_manage(self):
        _assert_phrases(
            self,
            self.text,
            [
                "environment.capabilities.native_sessions",
                "recommendations_for_manage.dispatcher_binding",
            ],
            "init SKILL.md",
        )


class TestManageSkillWaveS(unittest.TestCase):
    """Lane S2."""

    @classmethod
    def setUpClass(cls):
        cls.text = _text(MANAGE_SKILL)

    def test_topology_mapping_lists_quad(self):
        self.assertIn("`quad`", self.text)

    def test_model_agreement_is_one_time_and_honest(self):
        _assert_phrases(
            self,
            self.text,
            [
                "role-to-model defaults",
                "never substituted silently",
                "provider and plan names",
            ],
            "manage SKILL.md",
        )

    def test_launch_step_points_at_the_shared_procedure(self):
        _assert_phrases(
            self,
            self.text,
            [
                "`references/session-launch.md`",
                "created by the agent running manage",
                "`launch`",
                "entry point",
            ],
            "manage SKILL.md",
        )

    def test_stays_within_the_line_budget(self):
        self.assertLessEqual(len(self.text.splitlines()), 240)


class TestLaunchReference(unittest.TestCase):
    """Lane S2: one launch algorithm, three callers (manage, relaunch, dispatcher)."""

    @classmethod
    def setUpClass(cls):
        cls.text = _text(LAUNCH_REFERENCE)

    def test_names_its_callers_and_preconditions(self):
        _assert_phrases(
            self,
            self.text,
            [
                "Callers",
                "Preconditions",
                "`orchestrator-hosted`",
                "`system_prompt.md`",
            ],
            "session-launch.md",
        )

    def test_describes_the_loop_with_every_tool(self):
        _assert_phrases(
            self,
            self.text,
            [
                "`CreateSession`",
                "`WaitSessions`",
                "`ReadSession`",
                "`SendToSession`",
                "`needs_attention`",
            ],
            "session-launch.md",
        )

    def test_activation_block_and_rules(self):
        _assert_phrases(
            self,
            self.text,
            [
                "verify_identity.py --check --actor",
                "ACTIVATED |",
                "ACTIVATION_FAILED |",
                "never approve a permission for another chat",
                "never infer identity from a title",
            ],
            "session-launch.md",
        )

    def test_declared_in_the_release_manifest(self):
        manifest = json.loads(
            (REPO_ROOT / "templates" / "release_manifest.json").read_text(encoding="utf-8")
        )
        matches = [
            component
            for component in manifest["components"]
            if component.get("path") == "skills/manage-meta-project/references/session-launch.md"
        ]
        self.assertEqual(len(matches), 1, "session-launch.md must be one manifest component")
        self.assertEqual(matches[0].get("kind"), "resource")
        self.assertEqual(
            matches[0].get("requires"), ["skills/manage-meta-project/SKILL.md"]
        )


class TestSessionToolsRedLine(unittest.TestCase):
    """Lane S5, Tier 1."""

    def test_system_prompt_template_carries_the_red_line(self):
        for path in SYSTEM_PROMPTS:
            with self.subTest(path=path.relative_to(REPO_ROOT).as_posix()):
                self.assertIn("only by the intake dispatcher", _text(path))

    def test_system_prompt_copies_are_identical(self):
        self.assertEqual(_text(SYSTEM_PROMPTS[0]), _text(SYSTEM_PROMPTS[1]))

    def test_dispatcher_catalog_entry_states_the_monopoly(self):
        self.assertIn("creates or writes to role chats", _text(COMPETENCIES))


if __name__ == "__main__":
    unittest.main()
