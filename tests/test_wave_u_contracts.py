"""
Wave U — text contracts for the skill lanes (plan
docs/superpowers/plans/2026-12-07-wave-u-interaction-topologies.md).

U2  init-meta-project: the interaction-mode question rides the dispatcher
    binding, carries the owner's cost disclosure, records the answer for
    manage and promises no capability that init cannot observe.

U3  manage-meta-project: the mode is recorded and evidenced at launch (the
    stored prompts are checked before any chat sees one, the role chats
    declare their session tools, a shortfall falls back to route with an
    explicit message), the template tells every chat to read the mode at
    runtime, and the dispatcher row of the competency catalog follows.
"""
from __future__ import annotations

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INIT_SKILL = REPO_ROOT / "skills" / "init-meta-project" / "SKILL.md"
INIT_SCENARIOS = (
    REPO_ROOT / "skills" / "init-meta-project" / "references" / "scenarios.md"
)
INIT_MIRROR = REPO_ROOT / ".agents" / "skills" / "init-meta-project" / "SKILL.md"
SCENARIOS_MIRROR = (
    REPO_ROOT / ".agents" / "skills" / "init-meta-project" / "references" / "scenarios.md"
)
DOGFOOD = REPO_ROOT / ".agents" / "meta-project.json"

MANAGE_SKILL_DIR = REPO_ROOT / "skills" / "manage-meta-project"
MANAGE_SKILL = MANAGE_SKILL_DIR / "SKILL.md"
LAUNCH_REFERENCE = MANAGE_SKILL_DIR / "references" / "session-launch.md"
COMPETENCIES = MANAGE_SKILL_DIR / "references" / "competencies.md"
MANAGE_MIRROR_DIR = REPO_ROOT / ".agents" / "skills" / "manage-meta-project"
TEMPLATE_PROMPT = REPO_ROOT / "templates" / "team" / "system_prompt.md"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _assert_phrases(test, text, phrases, label):
    for phrase in phrases:
        test.assertIn(phrase, text, f"{label} must contain {phrase!r}")


def _phase(text: str, start: str, end: str) -> str:
    return text.split(start, 1)[1].split(end, 1)[0]


class TestInitSkillWaveU(unittest.TestCase):
    """Lane U2."""

    @classmethod
    def setUpClass(cls):
        cls.text = _text(INIT_SKILL)
        cls.phase2 = _phase(
            cls.text, "### Phase 2:", "#### Core Invariants of Scenario Agreement"
        )
        cls.phase4 = _phase(cls.text, "### Phase 4:", "### Finalization")

    def _binding_item(self) -> str:
        return self.phase2.split("**dispatcher binding:**", 1)[1]

    def test_the_question_rides_the_dispatcher_binding(self):
        # The plan left the placement to the lane. A seventh dimension would
        # move the dimension lock for a question that only exists under the
        # hosted binding, so it rides dimension 6 as a sub-item.
        self.assertIn("across 6 dimensions", self.phase2)
        self.assertNotIn("across 7 dimensions", self.text)
        _assert_phrases(
            self,
            self._binding_item(),
            ["**interaction mode", "`route`", "`chain`"],
            "the dispatcher-binding item",
        )

    def test_cost_disclosure_is_the_owner_s_wording(self):
        # Owner decision U1: no neutral presentation — the trade-off is the
        # decision criterion.
        _assert_phrases(
            self,
            self._binding_item(),
            ["recommended default", "slow and token-heavy", "fast, less controllable", "cheaper"],
            "the interaction-mode question",
        )

    def test_the_question_is_asked_only_for_the_hosted_binding(self):
        _assert_phrases(
            self,
            self._binding_item(),
            ["when the user chooses `orchestrator-hosted`", "Not asked for `standalone`"],
            "the interaction-mode question",
        )

    def test_the_answer_is_recorded_for_manage_under_the_engine_rules(self):
        # Lane U1: the init report refuses `chain` without the hosted
        # recommendation and an enabled relay in the agreed scenario.
        _assert_phrases(
            self,
            self._binding_item(),
            [
                "recommendations_for_manage.interaction_mode",
                "refused by the report engine",
                "`orchestrator-hosted`",
                "`handoff_relay: enabled`",
            ],
            "the interaction-mode question",
        )
        _assert_phrases(
            self,
            self.phase4,
            ["recommendations_for_manage.interaction_mode", "absent means `route`"],
            "init Phase 4",
        )

    def test_init_promises_no_capability_it_cannot_observe(self):
        # No role chat exists at init, so the live check belongs to the
        # launch (Wave U plan, section 3.6).
        _assert_phrases(
            self,
            self.phase4,
            ["no role chat exists yet", "at launch", "falls back to `route`", "explicit message"],
            "init Phase 4",
        )

    def test_the_reference_carries_the_note(self):
        _assert_phrases(
            self,
            _text(INIT_SCENARIOS),
            ["### Interaction Mode", "`route`", "`chain`", "at launch", "set_orchestration"],
            "references/scenarios.md",
        )

    def test_mirrors_are_identical(self):
        # The .agents/skills mirrors exist only on the dogfood tree.
        if not DOGFOOD.is_file():
            self.skipTest(
                "dogfood-branch contract: requires the live meta-project installation"
            )
        self.assertEqual(_text(INIT_SKILL), _text(INIT_MIRROR))
        self.assertEqual(_text(INIT_SCENARIOS), _text(SCENARIOS_MIRROR))


class TestManageSkillWaveU(unittest.TestCase):
    """Lane U3."""

    @classmethod
    def setUpClass(cls):
        cls.text = _text(MANAGE_SKILL)
        cls.phase4 = _phase(cls.text, "### Phase 4:", "### Phase 5:")
        cls.phase5 = _phase(cls.text, "### Phase 5:", "### Phase 6:")

    def test_phase_4_carries_the_interaction_mode(self):
        # What init recommended (lane U2) is agreed here and written in Phase 5.
        _assert_phrases(
            self,
            self.phase4,
            [
                "**Interaction mode**",
                "recommendations_for_manage.interaction_mode",
                "`route`",
                "`chain`",
                "absent means `route`",
                "`handoff_relay: enabled`",
            ],
            "manage Phase 4",
        )

    def test_the_registry_write_names_the_mode(self):
        _assert_phrases(
            self,
            self.phase5,
            [
                "`native_orchestrator`, `dispatcher_binding`, `interaction_mode`",
                "set_orchestration",
            ],
            "manage Phase 5",
        )

    def test_the_launch_echoes_the_mode_it_launched(self):
        self.assertIn("`launch.interaction_mode`", self.phase5)

    def test_the_stored_prompt_stores_no_binding_and_no_mode(self):
        # A line appended per binding could never reach an existing chat after
        # a mid-life switch (owner decision U8); the template's rule is read
        # at runtime instead, and a prompt behind the template is repaired by
        # the mechanism, never by hand.
        self.assertNotIn("Role-to-role dispatch follows", self.text)
        _assert_phrases(
            self, self.phase5, ["stores no binding and no mode", "never by hand"], "manage Phase 5"
        )

    def test_the_launch_checks_the_prompts_and_the_tools(self):
        # No role chat exists at init, so the capability evidence for `chain`
        # is taken at launch (plan section 3.6).
        _assert_phrases(
            self,
            _text(LAUNCH_REFERENCE),
            [
                "sync_templates.py --check --prompts",
                "sync_templates.py --write --prompts",
                "inspect_meta_project.py --json",
                "never the raw registry key",
                "session_tools=",
                "`SendToSession`",
                "`OpenSession`",
                "`WaitSessions`",
                "`ReadSession`",
                "falls back to `route`",
                "remaining_manual_actions",
                "unavailable on this installation",
            ],
            "session-launch.md",
        )

    def test_the_launch_section_documents_the_mode(self):
        _assert_phrases(
            self,
            _text(LAUNCH_REFERENCE),
            ['"interaction_mode"', "actually launched"],
            "session-launch.md",
        )

    def test_a_mode_switch_needs_no_relaunch(self):
        _assert_phrases(
            self,
            _text(LAUNCH_REFERENCE),
            ["`set_orchestration`", "needs no relaunch", "finishes under the mode it started with"],
            "session-launch.md",
        )

    def test_the_template_tells_every_chat_to_read_the_mode(self):
        # One line for both modes: the mode is read, never hardcoded, so a
        # switch reaches an existing chat without a regeneration.
        _assert_phrases(
            self,
            _text(TEMPLATE_PROMPT),
            [
                "**Interaction Mode Is Read, Never Assumed:**",
                "stores no dispatcher binding and no interaction mode",
                "first handoff packet",
                "`.agents/meta-project.json`",
                "absent means `route`",
                "is not a mode switch: stop and escalate to the intake dispatcher",
            ],
            "templates/team/system_prompt.md",
        )

    def test_the_dispatcher_row_narrows_the_monopoly_and_lists_the_new_duties(self):
        # Owner instruction U9: the catalog follows the dispatcher's new duties.
        _assert_phrases(
            self,
            _text(COMPETENCIES),
            [
                "the only role that creates role chats",
                "arbitrary role chats",
                "recorded roster peers",
                "`relay-handoff`",
                "recovery ladder",
                "stale session id",
            ],
            "references/competencies.md",
        )

    def test_mirrors_are_identical(self):
        # The .agents/skills mirrors exist only on the dogfood tree.
        if not DOGFOOD.is_file():
            self.skipTest(
                "dogfood-branch contract: requires the live meta-project installation"
            )
        for relative in ("SKILL.md", "references/session-launch.md", "references/competencies.md"):
            self.assertEqual(
                _text(MANAGE_SKILL_DIR / relative),
                _text(MANAGE_MIRROR_DIR / relative),
                relative,
            )


if __name__ == "__main__":
    unittest.main()
