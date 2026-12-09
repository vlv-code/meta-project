"""
Wave U — text contracts for the skill lanes (plan
docs/superpowers/plans/2026-12-07-wave-u-interaction-topologies.md).

U2  init-meta-project: the interaction-mode question rides the dispatcher
    binding, carries the owner's cost disclosure, records the answer for
    manage and promises no capability that init cannot observe.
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


if __name__ == "__main__":
    unittest.main()
