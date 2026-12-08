"""
Wave S — text contracts for the skill lanes (plan
docs/superpowers/plans/2026-12-07-wave-s-native-session-orchestration.md).

S3  init-meta-project:  the session-tool probe, the mode question, `quad`,
    the report fields that carry the choice to manage.
S2  manage-meta-project: `quad`, the one-time role-to-model agreement, the
    launch step and the shared procedure in references/session-launch.md.
S5  Tier 1:             the red line that keeps session tools with the
    dispatcher.
S6  relaunch-team:      recreates only the recorded role chats.
S7  lifecycle skills:   ADR #26 and the relaunch lines in ground and
    decommission.
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INIT_SKILL = REPO_ROOT / "skills" / "init-meta-project" / "SKILL.md"
INIT_SCENARIOS = REPO_ROOT / "skills" / "init-meta-project" / "references" / "scenarios.md"
MANAGE_SKILL = REPO_ROOT / "skills" / "manage-meta-project" / "SKILL.md"
LAUNCH_REFERENCE = (
    REPO_ROOT / "skills" / "manage-meta-project" / "references" / "session-launch.md"
)
RELAUNCH_SKILL = REPO_ROOT / "skills" / "relaunch-team" / "SKILL.md"
RELAUNCH_MIRROR = REPO_ROOT / ".agents" / "skills" / "relaunch-team" / "SKILL.md"
REGISTRIES = (
    REPO_ROOT / "AGENTS.md",
    REPO_ROOT / "templates" / "AGENTS.md",
    REPO_ROOT / "README.md",
    REPO_ROOT / "README.ru.md",
)
DECISIONS_EN = REPO_ROOT / "docs" / "decisions_and_roadmap.en.md"
LIFECYCLE_SKILLS = ("ground-meta-project", "decommission-meta-project")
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

    def test_canonical_ignore_block_carries_every_path_the_prose_names(self):
        # Live run 2026-12-08: the prose of SKILL.md listed .agents/handoffs/,
        # the canonical block in references/scenarios.md did not. One list in
        # two places: the block must never fall behind the prose.
        prose = next(line for line in self.text.splitlines() if "hygiene block" in line)
        named = set(re.findall(r"`([^`]+)`", prose.split("ignored by VCS", 1)[1]))
        block = _text(INIT_SCENARIOS).split("```gitignore", 1)[1].split("```", 1)[0]
        listed = {
            line.strip()
            for line in block.splitlines()
            if line.strip() and not line.strip().startswith("#")
        }
        self.assertTrue(named, "the prose no longer names the ignored hygiene paths")
        self.assertEqual(named - listed, set(), "paths the prose ignores but the block lacks")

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

    def test_phase_6_renews_the_init_report_after_a_roster_edit(self):
        # Live run 2026-12-08: the roster edit of Phase 5 staled the init
        # report and the intake refused the manage report twice. The engine
        # stays strict; the order lives here (tests/test_first_deployment_intake.py).
        _assert_phrases(
            self,
            self.text,
            [
                "re-run `init-meta-project`",
                "AFTER the last passport edit",
                "essential input changed since report: AGENTS.md",
                "not found in the git tree at report commit",
                "Never assemble the report by hand",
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

    def test_a_refused_model_is_recorded_not_replaced(self):
        # Observed 2026-12-07: ListModels lists plan rows that CreateSession
        # refuses. The launch must fail loudly for that role, not pick another.
        _assert_phrases(
            self,
            self.text,
            [
                "Model selection is missing or ambiguous",
                "even if `ListModels` lists it",
                "record the role as `failed` with the refusal text",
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


class TestRelaunchSkill(unittest.TestCase):
    """Lane S6: the relaunch flow recreates only the recorded role chats."""

    @classmethod
    def setUpClass(cls):
        cls.text = _text(RELAUNCH_SKILL)

    def test_frontmatter_declares_an_optional_wave_s_skill(self):
        frontmatter = self.text.split("---")[1]
        for phrase in (
            "name: relaunch-team",
            "license: MIT",
            "Python 3.10+",
            "OPTIONAL",
            "`orchestrator-hosted`",
            "`handoff_relay`",
        ):
            self.assertIn(phrase, frontmatter)

    def test_only_recorded_chats_are_archived_after_confirmation(self):
        _assert_phrases(
            self,
            self.text,
            ["`launch.roles`", "never by title", "`SetSessionArchived`", "confirm"],
            "relaunch-team SKILL.md",
        )

    def test_relaunch_reuses_the_shared_launch_procedure_and_models(self):
        _assert_phrases(
            self,
            self.text,
            [
                "handoff_channel.py doctor",
                "`manage-meta-project/references/session-launch.md`",
                "recorded model defaults",
                "never pick another model",
            ],
            "relaunch-team SKILL.md",
        )

    def test_empty_changes_report_needs_a_fresh_init_report(self):
        # Measured 2026-12-07 on the engine: changes=[] is admitted only when
        # the registry is unchanged since the referenced init report.
        _assert_phrases(
            self,
            self.text,
            [
                "empty `changes[]`",
                "repeat run of `init-meta-project`",
                "stale report",
                "manage_reports.py manage --action create",
            ],
            "relaunch-team SKILL.md",
        )

    def test_touches_no_record_of_its_own(self):
        self.assertIn("Touches neither registry, passports, telemetry nor tasks", self.text)

    def test_declared_in_the_release_manifest(self):
        manifest = json.loads(
            (REPO_ROOT / "templates" / "release_manifest.json").read_text(encoding="utf-8")
        )
        by_path = {c["path"]: c for c in manifest["components"]}
        skill = by_path["skills/relaunch-team/SKILL.md"]
        self.assertEqual(skill["kind"], "skill")
        for requirement in (
            "skills/manage-meta-project/references/session-launch.md",
            "scripts/handoff_channel.py",
            "scripts/manage_reports.py",
        ):
            self.assertIn(requirement, skill["requires"])

    def test_registered_in_passport_readme_and_mirror(self):
        if not (REPO_ROOT / ".agents" / "meta-project.json").is_file():
            self.skipTest(
                "dogfood-branch contract: requires the live meta-project installation"
            )
        for path in REGISTRIES[:2]:
            self.assertIn("`relaunch-team`", _text(path), path.name)
        for path in REGISTRIES[2:]:
            self.assertIn("skills/relaunch-team/", _text(path), path.name)
        self.assertEqual(_text(RELAUNCH_SKILL), _text(RELAUNCH_MIRROR))


class TestLaneS7(unittest.TestCase):
    """Lane S7: ADR #26 and the two lifecycle skills that meet a launched chat."""

    ADR_HEADING = "### ADR #26: Native Session Orchestration"

    def test_adr_26_records_the_wave(self):
        text = _text(DECISIONS_EN)
        self.assertIn(
            "## 1. Core Architectural Decisions (ADR #14–#23, ADR #25, ADR #26)", text
        )
        self.assertIn(self.ADR_HEADING, text)
        body = text.split(self.ADR_HEADING, 1)[1]
        body = re.split(r"\n#{2,3} ", body, maxsplit=1)[0]
        for phrase in (
            "`orchestrator-hosted`",
            "`zcode-session`",
            "sent before it is delivered",
            "only its sender",
            "never by title",
            "Tier 1",
            "Tier 2",
            "`PreToolUse`",
            "the packet format is unchanged",
        ):
            self.assertIn(phrase, body, f"ADR #26 must state {phrase!r}")
        self.assertIn("- **Context:**", body)
        self.assertIn("- **Decision:**", body)

    def test_ground_covers_a_relaunched_chat(self):
        text = _text(REPO_ROOT / "skills" / "ground-meta-project" / "SKILL.md")
        for phrase in ("`relaunch-team`", "only the chat did", "is archived"):
            self.assertIn(phrase, text, f"ground-meta-project must contain {phrase!r}")

    def test_decommission_archives_a_launched_chat(self):
        text = _text(REPO_ROOT / "skills" / "decommission-meta-project" / "SKILL.md")
        for phrase in ("`launch`", "`SetSessionArchived`", "never act on a chat title"):
            self.assertIn(phrase, text, f"decommission-meta-project must contain {phrase!r}")

    def test_lifecycle_skill_mirrors_are_identical(self):
        # The .agents/skills mirrors exist only on the dogfood tree.
        if not (REPO_ROOT / ".agents" / "meta-project.json").is_file():
            self.skipTest(
                "dogfood-branch contract: requires the live meta-project installation"
            )
        for name in LIFECYCLE_SKILLS:
            canonical = _text(REPO_ROOT / "skills" / name / "SKILL.md")
            mirror = _text(REPO_ROOT / ".agents" / "skills" / name / "SKILL.md")
            self.assertEqual(canonical, mirror, name)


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
