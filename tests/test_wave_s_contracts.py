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
Step 175 (Wave S follow-up): every stored role prompt carries every
    rule of the system-prompt template.
"""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import sync_templates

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
TEMPLATE_PROMPT = REPO_ROOT / "templates" / "team" / "system_prompt.md"
STORED_PROMPTS = REPO_ROOT / ".agents" / "team"
RULES_HEADING = "## Systemic Rules and Behavioral Regulations"
RULE_LINE = re.compile(r"^(\d+)\. \*\*(.+?):\*\*(.*)$")


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _assert_phrases(test, text, phrases, label):
    for phrase in phrases:
        test.assertIn(phrase, text, f"{label} must contain {phrase!r}")


def _systemic_rules(text):
    """The numbered rules of one system prompt: (number, title, words).

    A rule is its heading line plus the indented lines under it. The
    protocol list above the section carries no bold title and is skipped.
    """
    section = re.split(r"\n#{1,2} ", text.split(RULES_HEADING, 1)[1], maxsplit=1)[0]
    rules, current = [], None
    for line in section.splitlines():
        match = RULE_LINE.match(line)
        if match:
            current = [int(match.group(1)), match.group(2), match.group(3).split()]
            rules.append(current)
        elif current is not None and line[:1] in (" ", "\t"):
            current[2].extend(line.split())
        elif line.strip():
            current = None
    return rules


def _drift(template_text, stored_text):
    """How one stored prompt drifted from the template, or None when it is
    in sync.

    W9 ruling 1 — the one verdict: this lock defers to the mechanism
    (`scripts.sync_templates.prompt_drift`), so the check, the lock and the
    launch precondition (`session-launch.md`, precondition 6, which runs the
    check) can never disagree. Exact match: a stored rule equals the template rule
    modulo the placeholder substitutions — the role's own words are findings
    unless they sit in a marked `local-additions` block. The subsequence
    reading this lock used to carry (a role may insert a clause of its own,
    invisibly) was the Step 194 defect.
    """
    findings = sync_templates.prompt_drift(template_text, stored_text)
    return "; ".join(findings) if findings else None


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

    def test_antigravity_two_phase_launch_and_return_channel(self):
        # Assignment 9, Lane F2: codify two-phase Antigravity launch, direct
        # read_file of system_prompt.md, send_message return path, and
        # antigravity/default model placeholder.
        _assert_phrases(
            self,
            self.text,
            [
                "Phase A",
                "Phase B",
                "read_file",
                ".agents/team/<role_id>/system_prompt.md",
                "send_message",
                "session_tools=none",
                "antigravity/default",
            ],
            "session-launch.md",
        )

    def test_antigravity_hybrid_single_phase_launch(self):
        # Assignment 10, Lane H3: single-phase Antigravity launch via
        # conv-create-idle -> manage report -> push --conversation, keeping
        # two-phase as fallback when ConversationService is unavailable.
        _assert_phrases(
            self,
            self.text,
            [
                "conv-create-idle",
                "agentapi send-message",
                "--title",
                "ConversationService",
            ],
            "session-launch.md",
        )

    def test_the_three_session_states_and_the_readiness_gate(self):
        # W10 (Assignment 53, ruling 7): the three contract states stage in
        # the reference — created (the recorded session_id), accepting
        # messages (OpenSession ok — the readiness gate before the first
        # SendToSession), role confirmed (the verdict line + activation).
        # The sessionNotFound discipline: the exact recorded id, a bounded
        # readiness retry, exhaustion to needs_attention, and no flooding.
        _assert_phrases(
            self,
            self.text,
            [
                "Session states and the readiness gate",
                "**Created** — `CreateSession` returned",
                "The `session_id` recorded in `launch.roles` is the record of this state",
                "**Accepting messages** — `OpenSession` on that exact recorded id succeeded",
                "The readiness gate before the first `SendToSession`",
                "**Role confirmed** — the `ACTIVATED |` verdict line arrived",
                "the exact `session_id` from the RECORD",
                "bounded at three rounds in total",
                "the role records `needs_attention` and the launch stops",
                "A retry opens the recorded chat, never creates",
                "creation is once per launch batch",
            ],
            "session-launch.md",
        )

    def test_the_inherited_permission_mode_is_not_a_confirmation_choice(self):
        # W10 (Assignment 53, ruling 8-i): the child chat's permission mode
        # is inherited at creation — a harness fact, not a launcher choice;
        # confirmation neither changes nor approves it; the launcher-never-
        # approves rule stands. No new field.
        _assert_phrases(
            self,
            self.text,
            [
                "A child chat's permission mode is inherited at creation",
                "Confirmation neither changes nor approves it",
                "the never-approve rule above stands",
            ],
            "session-launch.md",
        )

    def test_the_observed_model_field_and_the_detection_rule(self):
        # W10 (Assignment 53, rulings 9/10): the launch section documents the
        # additive observed_model field (the observed modelName or the token
        # 'unknown' — the contract's «неизвестно» is the prose), the
        # requested model stays in `model`, and on a successful activation
        # the requested-vs-observed discrepancy is surfaced in the detail,
        # never silent. The refusal path is unchanged.
        _assert_phrases(
            self,
            self.text,
            [
                "`observed_model` is optional and additive",
                "else the token `unknown`",
                "«неизвестно» is the prose, `unknown` is the token the record carries",
                "The requested model stays in `model`; the observed one never replaces it",
                "the engine does not distinguish a placeholder from a real id",
                "whose `observed_model` differs from `model`",
                "names both and the discrepancy — surfaced, never silent",
                "The refusal path is unchanged",
                '"observed_model": "<observed modelName or unknown>"',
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

    def test_relaunch_covers_antigravity_archive_and_list(self):
        # Assignment 10, Lane H3: relaunch-team parity for Antigravity.
        _assert_phrases(
            self,
            self.text,
            ["conv-update", "--archive", "conv-list", "--include-archived"],
            "relaunch-team SKILL.md",
        )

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
        # Wave U lane U7 appended ADR #27 (Step 234); the E4 docs tail
        # (cleanup plan lane C3) appended ADR #28: the heading names them.
        self.assertIn(
            "## 1. Core Architectural Decisions "
            "(ADR #14–#23, ADR #25, ADR #26, ADR #27, ADR #28)",
            text,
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
        for phrase in (
            "`launch`",
            "`SetSessionArchived`",
            "never act on a chat title",
            "conv-update",
            "--archive",
        ):
            self.assertIn(phrase, text, f"decommission-meta-project must contain {phrase!r}")

    def test_dispatcher_loop_covers_conv_status_and_path_only(self):
        text = _text(REPO_ROOT / "skills" / "relay-handoff" / "references" / "dispatcher-loop.md")
        for phrase in ("conv-status", "runState", "BLOCKED", "ACTIVATION_FAILED", "--path-only"):
            self.assertIn(phrase, text, f"dispatcher-loop.md must contain {phrase!r}")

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
        # Lane U5 Tier 1: the line is mode-qualified. `route` keeps the Wave S
        # sentence; `chain` opens exactly four tools to roster peers, and
        # creating, forking, interrupting and scheduling stay with the
        # dispatcher in every mode.
        for path in SYSTEM_PROMPTS:
            with self.subTest(path=path.relative_to(REPO_ROOT).as_posix()):
                text = _text(path)
                self.assertIn("only by the intake dispatcher", text)
                self.assertIn("stay with the intake dispatcher in every mode", text)
                self.assertIn("exactly four session tools and no others", text)
                # Lane N3 item 2 (D6): the line names both carriers — the
                # ZCode session tools and the Antigravity agentapi commands —
                # behind one wording.
                self.assertIn(
                    "the `agentapi` commands (`new-conversation`, `send-message`)",
                    text,
                )

    def test_system_prompt_copies_are_identical(self):
        self.assertEqual(_text(SYSTEM_PROMPTS[0]), _text(SYSTEM_PROMPTS[1]))

    def test_dispatcher_catalog_entry_states_the_monopoly(self):
        # Wave U lane U3: under `chain` the exclusivity narrows to creation
        # and arbitrary targets; a role reaches recorded roster peers only.
        catalog = _text(COMPETENCIES)
        self.assertIn("the only role that creates role chats", catalog)
        self.assertIn("only to its recorded roster peers", catalog)
        self.assertNotIn("creates or writes to role chats", catalog)


class TestStoredRolePrompts(unittest.TestCase):
    """Step 175: a launched chat sees only its stored `system_prompt.md`
    (`session-launch.md`, step 1), so every rule of the template has to be
    in every stored prompt. Found 2026-12-08: all eight stored prompts
    predated rule 5 (Session Tools Monopoly) and nothing compared them.
    """

    def test_every_stored_prompt_carries_every_template_rule(self):
        # The .agents/team prompts exist only on the dogfood tree.
        if not (REPO_ROOT / ".agents" / "meta-project.json").is_file():
            self.skipTest(
                "dogfood-branch contract: requires the live meta-project installation"
            )
        template = _text(TEMPLATE_PROMPT)
        # A renamed heading or format must turn the lock red, not leave it
        # green with nothing checked.
        numbers = [number for number, _, _ in _systemic_rules(template)]
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))
        drifted = {}
        for path in sorted(STORED_PROMPTS.glob("*/system_prompt.md")):
            how = _drift(template, _text(path))
            if how:
                drifted[path.parent.name] = how
        self.assertEqual(drifted, {}, "stored role prompts that drifted from the template")


# --- Lane C11: the Step D path of the stored prompts --------------------------
# Found 2026-12-14 (cleanup plan, section 1 item 11): the template rendered the
# telemetry destination through the role id, and the stored prompt of
# agent-intake-dispatcher-zc named the ag-main profile while the registry
# binds the zc one. The profile belongs to the binding of the actor a prompt
# declares, never to its role id.

STEP_D_LABEL = "*Step D (Telemetry Closeout):*"
STEP_D_ACTOR_RE = re.compile(r"actor identity `([^`]+)`")
STEP_D_PROFILE_RE = re.compile(r"`(\.agents/team/[^`]+/profile\.md)`")


def _binding_profile_path(registry: dict, actor_id: str, label: str) -> str:
    """The `profile_path` the registry binds to the actor a prompt declares;
    a LookupError when the id names no binding, no role or no registry entry —
    the lock fails closed, it never skips silently."""
    parts = actor_id.split("::")
    binding = None
    if len(parts) == 4:
        binding = (
            registry.get("roles", {}).get(parts[3], {}).get("bindings", {}).get(parts[2])
        )
    profile_path = binding.get("profile_path") if isinstance(binding, dict) else None
    if not profile_path:
        raise LookupError(
            f"{label}: actor {actor_id!r} names no binding profile_path in the registry"
        )
    return profile_path


def _step_d_profile_path(prompt_text: str, label: str) -> str:
    """The one profile path the Step D line of a prompt names; a ValueError
    when the prompt carries no Step D line or names no single profile path."""
    lines = [line for line in prompt_text.split("\n") if STEP_D_LABEL in line]
    if len(lines) != 1:
        raise ValueError(f"{label}: expected exactly one Step D line, found {len(lines)}")
    paths = STEP_D_PROFILE_RE.findall(lines[0])
    if len(paths) != 1:
        raise ValueError(
            f"{label}: the Step D line names {len(paths)} profile paths, expected 1"
        )
    return paths[0]


def _step_d_mismatch(label: str, prompt_text: str, registry: dict):
    """None when the Step D line of a prompt names the profile of its own
    binding, else the mismatch naming file, expected path and found path."""
    actors = STEP_D_ACTOR_RE.findall(prompt_text)
    if len(actors) != 1:
        raise ValueError(
            f"{label}: expected exactly one declared actor id, found {len(actors)}"
        )
    expected = _binding_profile_path(registry, actors[0], label)
    found = _step_d_profile_path(prompt_text, label)
    if found == expected:
        return None
    return f"{label}: Step D names {found!r}, its binding names {expected!r}"


class TestStepDProfilePath(unittest.TestCase):
    """Lane C11 (cleanup plan section 4): Step D of every stored prompt names
    the telemetry table through the profile_path of the binding the prompt
    itself declares — its rendered actor id. A missing Step D, a missing
    binding or another role's profile fails the lock closed."""

    def test_step_d_of_every_stored_prompt_names_its_own_binding_profile(self):
        if not (REPO_ROOT / ".agents" / "meta-project.json").is_file():
            self.skipTest(
                "dogfood-branch contract: requires the live meta-project installation"
            )
        registry = json.loads(
            (REPO_ROOT / ".agents" / "meta-project.json").read_text(encoding="utf-8")
        )
        paths = sorted(STORED_PROMPTS.glob("*/system_prompt.md"))
        self.assertEqual(
            len(paths),
            8,
            "the eight stored prompts; a topology change moves this count with it",
        )
        for path in paths:
            with self.subTest(prompt=path.parent.name):
                label = path.relative_to(REPO_ROOT).as_posix()
                mismatch = _step_d_mismatch(label, _text(path), registry)
                self.assertIsNone(mismatch, mismatch)

    def test_a_step_d_naming_another_roles_profile_is_a_mismatch(self):
        registry = {
            "roles": {
                "agent-alpha": {
                    "bindings": {
                        "zc-main": {
                            "actor_id": "p::zcode::zc-main::agent-alpha",
                            "profile_path": ".agents/team/agent-alpha/profile.md",
                        }
                    }
                },
                "agent-beta": {
                    "bindings": {
                        "zc-main": {
                            "actor_id": "p::zcode::zc-main::agent-beta",
                            "profile_path": ".agents/team/agent-beta/profile.md",
                        }
                    }
                },
            }
        }
        prompt = (
            "You are a specialized repository agent with actor identity "
            "`p::zcode::zc-main::agent-alpha`.\n"
            "   - *Step D (Telemetry Closeout):* Add the entry to "
            "`.agents/team/agent-beta/profile.md` upon closeout.\n"
        )
        mismatch = _step_d_mismatch("synthetic", prompt, registry)
        self.assertIsNotNone(mismatch)
        self.assertIn(".agents/team/agent-beta/profile.md", mismatch)
        self.assertIn(".agents/team/agent-alpha/profile.md", mismatch)

    def test_an_actor_without_a_binding_fails_closed(self):
        prompt = (
            "with actor identity `p::zcode::zc-main::ghost-role`\n"
            "   - *Step D (Telemetry Closeout):* Add the entry to "
            "`.agents/team/ghost-role/profile.md`.\n"
        )
        with self.assertRaises(LookupError):
            _step_d_mismatch("synthetic", prompt, {"roles": {}})

    def test_a_prompt_without_step_d_fails_closed(self):
        prompt = "with actor identity `p::zcode::zc-main::agent-alpha`\nno step here.\n"
        registry = {
            "roles": {
                "agent-alpha": {
                    "bindings": {
                        "zc-main": {"profile_path": ".agents/team/agent-alpha/profile.md"}
                    }
                }
            }
        }
        with self.assertRaises(ValueError):
            _step_d_mismatch("synthetic", prompt, registry)


class TestRuleLockTeeth(unittest.TestCase):
    """The drift lock fails on each kind of drift — and, since W9 ruling 1,
    on the role's own words too: the lock defers to the mechanism's exact
    match, so a clause of the role's own is a finding unless it sits in a
    marked `local-additions` block. The role-clause tolerance this class
    used to pin was the Step 194 defect, pinned as a defect now."""

    TEMPLATE = (
        "## Systemic Rules and Behavioral Regulations\n"
        "1. **First:** Write the log to `.agents/team/{{ROLE_ID}}/profile.md` atomically.\n"
        "2. **Second:** Ask who authoritatively owns this state:\n"
        "   - *Truth:* The single source.\n"
        "3. **Third:** Stop and report.\n"
    )

    def test_a_substituted_placeholder_passes(self):
        stored = self.TEMPLATE.replace("{{ROLE_ID}}", "agent-dev-lead")
        self.assertIsNone(_drift(self.TEMPLATE, stored))

    def test_a_role_clause_is_now_a_finding(self):
        stored = self.TEMPLATE.replace(
            "Ask who authoritatively owns this state:\n",
            "Ask who authoritatively owns this state: in this repository first.\n",
        )
        how = _drift(self.TEMPLATE, stored)
        self.assertIsNotNone(how)
        self.assertIn("carries local words", how)
        self.assertIn("in this repository first.", how)

    def test_a_marked_clause_of_the_role_s_own_passes(self):
        # W9 ruling 2: the marked block below the rule is the sanctioned
        # home of the role's own words — the verdict excludes it.
        stored = self.TEMPLATE.replace(
            "   - *Truth:* The single source.\n",
            "   - *Truth:* The single source.\n"
            "<!-- local-additions: begin -->\n"
            "(in this repository first)\n"
            "<!-- local-additions: end -->\n",
        )
        self.assertIsNone(_drift(self.TEMPLATE, stored))

    def test_the_lock_and_the_mechanism_render_one_verdict(self):
        # Ruling 1's one authority: None exactly when the mechanism finds
        # nothing, on every input this class tries.
        for stored in (
            self.TEMPLATE.replace("{{ROLE_ID}}", "agent-dev-lead"),
            self.TEMPLATE.replace("authoritatively", "authoratively"),
            self.TEMPLATE.replace(
                "Ask who authoritatively owns this state:\n",
                "Ask who authoritatively owns this state: of this installation.\n",
            ),
            self.TEMPLATE.replace("3. **Third:**", "4. **Third:**"),
        ):
            with self.subTest(stored=stored.splitlines()[1][:48]):
                how = _drift(self.TEMPLATE, stored)
                findings = sync_templates.prompt_drift(self.TEMPLATE, stored)
                self.assertEqual(bool(findings), how is not None)

    def test_a_dropped_rule_fails(self):
        stored = self.TEMPLATE.replace(
            "2. **Second:** Ask who authoritatively owns this state:\n"
            "   - *Truth:* The single source.\n",
            "",
        )
        how = _drift(self.TEMPLATE, stored)
        self.assertIsNotNone(how)
        self.assertIn("is missing", how)

    def test_shifted_numbering_fails(self):
        stored = self.TEMPLATE.replace("3. **Third:**", "4. **Third:**")
        how = _drift(self.TEMPLATE, stored)
        self.assertIsNotNone(how)
        self.assertIn("numbered", how)

    def test_a_changed_word_fails(self):
        # Measured 2026-12-08 in agent-quality-guardian-zc: "authoratively".
        stored = self.TEMPLATE.replace("authoritatively", "authoratively")
        how = _drift(self.TEMPLATE, stored)
        self.assertIsNotNone(how)
        self.assertIn("lost or changed template words", how)

    def test_a_dropped_continuation_line_fails(self):
        stored = self.TEMPLATE.replace("   - *Truth:* The single source.\n", "")
        how = _drift(self.TEMPLATE, stored)
        self.assertIsNotNone(how)
        self.assertIn("lost or changed template words", how)

    def test_a_placeholder_does_not_excuse_a_dropped_neighbour(self):
        stored = self.TEMPLATE.replace(
            "`.agents/team/{{ROLE_ID}}/profile.md` atomically.",
            "`.agents/team/agent-dev-lead/profile.md`.",
        )
        how = _drift(self.TEMPLATE, stored)
        self.assertIsNotNone(how)
        self.assertIn("lost or changed template words", how)

    def test_a_header_marker_and_a_marked_block_leave_the_verdict_silent(self):
        # W9 unit B: the carrier lives outside the rules section — invisible
        # to the verdict — and a marked local-additions block is excluded
        # (ruling 2). The lock defers to the mechanism; both are silent here.
        stored = (
            "<!-- prompt-template:\n"
            "First | tpl=000000000000 | stored=111111111111\n"
            "-->\n"
            + self.TEMPLATE.replace(
                "   - *Truth:* The single source.\n",
                "   - *Truth:* The single source.\n"
                "<!-- local-additions: begin -->\n"
                "(in this repository first)\n"
                "<!-- local-additions: end -->\n",
            )
        )
        self.assertIsNone(_drift(self.TEMPLATE, stored))


if __name__ == "__main__":
    unittest.main()
