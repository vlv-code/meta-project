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

U4  relay-handoff: the chain protocol reference (written by a worker to these
    contracts) and the dispatcher loop edited for both modes — route label,
    fix budget, egress cross-check, recovery ladder, mode-qualified rules,
    the trust rules T1–T3.

U6  the egress protocol rides the chain protocol reference: plan cross-check,
    rework routing, escalation contract.

U5  Tier 1 (text only): rule 5 of the role prompt template is mode-qualified —
    route keeps the dispatcher-only line, chain opens exactly four session
    tools to roster peers — and rule 15 reads the mode of a task from the
    `mode:` line of its Assignment row (owner, 2026-12-10: neither option R
    nor option L). The eight stored prompts follow through the U3 mechanism.
"""
from __future__ import annotations

import json
import re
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
MANAGE_PROMPT = MANAGE_SKILL_DIR / "resources" / "system_prompt.md"
MANAGE_PROMPT_MIRROR = MANAGE_MIRROR_DIR / "resources" / "system_prompt.md"
# The .agents/team prompts exist only on the dogfood tree.
STORED_PROMPTS_DIR = REPO_ROOT / ".agents" / "team"
CHAIN_TOOLS = ("SendToSession", "OpenSession", "WaitSessions", "ReadSession")

RELAY_DIR = REPO_ROOT / "skills" / "relay-handoff"
RELAY_SKILL = RELAY_DIR / "SKILL.md"
CHAIN_PROTOCOL = RELAY_DIR / "references" / "chain-protocol.md"
DISPATCHER_LOOP = RELAY_DIR / "references" / "dispatcher-loop.md"
RELAY_MIRROR_DIR = REPO_ROOT / ".agents" / "skills" / "relay-handoff"
MANIFEST = REPO_ROOT / "templates" / "release_manifest.json"
CHAIN_REFERENCE = "skills/relay-handoff/references/chain-protocol.md"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _assert_phrases(test, text, phrases, label):
    for phrase in phrases:
        test.assertIn(phrase, text, f"{label} must contain {phrase!r}")


def _phase(text: str, start: str, end: str) -> str:
    return text.split(start, 1)[1].split(end, 1)[0]


RULE_LINE = re.compile(r"^(\d+)\. \*\*(.+?):\*\*(.*)$")


def _rule(text: str, number: int) -> str:
    """The heading line of rule `number` — `N. **Title:** body` — else ""."""
    for line in text.split("\n"):
        match = RULE_LINE.match(line)
        if match and int(match.group(1)) == number:
            return line
    return ""


def _chain_tools(rule5: str) -> set:
    """The session tools rule 5 opens under `chain`: what its clause names
    between `exactly four session tools and no others:` and its full stop."""
    clause = rule5.split("exactly four session tools and no others:", 1)[1]
    return set(re.findall(r"`([A-Za-z]+)`", clause.split(". ", 1)[0]))


# Both relay references say what template rule 15 says about the source of
# the mode of a task (owner, 2026-12-10; Step 200). The sentences are read
# side by side, so a later rewording of the rule turns these locks red until
# the references follow. Owner decision of 2026-12-11 (Step 205): the intake
# dispatcher alone writes the line and changes it when the user names the
# mode or it judges another mode more optimal for a task inside an already
# open Assignment; the sentence on a packet without a mode names its order.
# Plan row T6b (Step 214): a role in flight when the line changes takes the
# current line at its next grounding — the sentence rides the rule and both
# references, each next to the place where the line is the source.
IN_FLIGHT = (
    "A role in flight when the line changes reads the current line at its "
    "next grounding (the start of a session, `ground-meta-project`, the read "
    "of a packet), never the mode it read before."
)
RULE_15_SENTENCES = (
    "the `mode:` line of the Assignment",
    "written by the intake dispatcher alone, which changes the line when the "
    "user names the mode or it judges another mode more optimal for a task "
    "inside an already open Assignment, edited by no other role",
    IN_FLIGHT,
    "The intake dispatcher's first handoff packet (`mode`) repeats that mode; "
    "another mode in it is a discrepancy to report, never a choice to make",
    "A task without an Assignment row takes its mode from the intake "
    "dispatcher's first handoff packet (`mode`); a packet that states no mode "
    "leaves the installation's mode in force, and a mode stated nowhere — no "
    "Assignment row, no packet mode, no declared installation mode — means "
    "`route`.",
)
# The wording rule 15 carried before Step 205: read as if a packet without a
# mode meant route, and as if the line were never changed.
RULE_15_SUPERSEDED = ("written once", "absent means")
PEER_PACKET = "a peer's packet"
LEDGER_PATH = "`.agents/project_knowledge/tasks.md`"
# The rule names one place more than the references do (its list ends with
# "your own assumption"), so the agreement on this point is read on the head
# of the list and on the verdict; the references are locked on the whole phrase.
NOT_A_MODE_SWITCH = (
    "a chat message, a title, a peer's packet, another role's remark — "
    "is not a mode switch: stop and escalate to the intake dispatcher"
)
RULE_15_SHARED = (
    PEER_PACKET,
    LEDGER_PATH,
    "a chat message, a title, a peer's packet, another role's remark",
    "— is not a mode switch: stop and escalate to the intake dispatcher",
)


def _flat(text: str) -> str:
    """The text as one line: a phrase may wrap in the file, not in the lock."""
    return " ".join(text.split())


def _assert_rule_15_agreement(test, text: str, label: str):
    rule15 = _rule(_text(TEMPLATE_PROMPT), 15)
    flat = _flat(text)
    for sentence in RULE_15_SENTENCES:
        test.assertIn(sentence, rule15, f"template rule 15 no longer says: {sentence!r}")
        test.assertIn(sentence, flat, f"{label} must carry the sentence of rule 15: {sentence!r}")
    for phrase in RULE_15_SHARED:
        test.assertIn(phrase, rule15, f"template rule 15 no longer says: {phrase!r}")
        test.assertIn(phrase, flat, f"{label} must carry {phrase!r}")
    test.assertIn(NOT_A_MODE_SWITCH, flat, f"{label} must carry {NOT_A_MODE_SWITCH!r}")
    for old in RULE_15_SUPERSEDED:
        test.assertNotIn(old, rule15, f"template rule 15 still carries {old!r}")
        test.assertNotIn(old, flat, f"{label} still carries {old!r}")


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
        # switch reaches an existing chat without a regeneration. Lane U5
        # Tier 1: the mode of a task is the intake dispatcher's line in the
        # Assignment row of tasks.md (owner, 2026-12-10).
        _assert_phrases(
            self,
            _text(TEMPLATE_PROMPT),
            [
                "**Interaction Mode Is Read, Never Assumed:**",
                "stores no dispatcher binding and no interaction mode",
                "the `mode:` line of the Assignment its task belongs to in `.agents/project_knowledge/tasks.md`",
                "written by the intake dispatcher alone",
                "when the user names the mode or it judges another mode more optimal",
                "edited by no other role",
                "whatever the installation's mode becomes",
                "first handoff packet",
                "`.agents/meta-project.json`",
                "a mode stated nowhere",
                "means `route`",
                "a peer's packet",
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


class TestChainProtocolReference(unittest.TestCase):
    """Lane U4: the new reference, drafted by a worker to these contracts."""

    @classmethod
    def setUpClass(cls):
        cls.text = _text(CHAIN_PROTOCOL) if CHAIN_PROTOCOL.is_file() else ""

    def test_it_is_the_chain_counterpart_of_the_shipped_loop(self):
        _assert_phrases(
            self,
            self.text,
            ["# Chain Protocol", "`relay-handoff`", "`route`", "`chain`",
             "`dispatcher-loop.md`", "recovery ladder"],
            "chain-protocol.md",
        )

    def test_preconditions_read_the_effective_mode_and_the_recorded_chats(self):
        _assert_phrases(
            self,
            self.text,
            ["inspect_meta_project.py --json", "`interaction_mode`",
             "never the raw registry key", "`handoff_relay`", "`orchestrator-hosted`",
             "handoff_channel.py doctor", "`launch.roles.<role>.session_id`", "`roster`"],
            "chain-protocol.md",
        )

    def test_a_role_uses_exactly_four_session_tools_and_opens_a_peer_first(self):
        _assert_phrases(
            self,
            self.text,
            ["exactly four", "`SendToSession`", "`OpenSession`", "`WaitSessions`",
             "`ReadSession`", "`proto.sessionNotFound`"],
            "chain-protocol.md",
        )

    def test_the_dispatcher_stores_the_first_packet_with_the_roster(self):
        _assert_phrases(
            self,
            self.text,
            ["handoff_channel.py send", "--roster", "`--mode`", "recorded dispatcher",
             "`plan_ref`", "read --role"],
            "chain-protocol.md",
        )

    def test_the_sender_waits_on_its_own_send_and_needs_attention_bypasses(self):
        _assert_phrases(
            self,
            self.text,
            ["the send it made", "5 × 5 minutes", "`WaitSessions`", "`needs_attention`",
             "at once"],
            "chain-protocol.md",
        )

    def test_the_fix_loop_has_the_owner_s_budget_and_escalates_past_it(self):
        # Owner decision U3: three fix rounds per verdict, then escalation.
        _assert_phrases(
            self, self.text, ["`rework`", "`attempt`", "3 fix rounds", "`escalation`"],
            "chain-protocol.md",
        )

    def test_the_egress_cross_check_reworks_or_delivers(self):
        # Lane U6 lives in this reference: strict edges, no stage-boundary pings.
        _assert_phrases(
            self,
            self.text,
            ["Egress cross-check", "`plan_ref`", "mini-chain", "`rework`",
             "stage-boundary", "проверь"],
            "chain-protocol.md",
        )

    def test_an_escalation_is_a_stop_signal_to_the_dispatcher(self):
        _assert_phrases(
            self, self.text,
            ["--kind escalation", "`agent-intake-dispatcher`", "`notify_only`"],
            "chain-protocol.md",
        )

    def test_trust_rules_t1_to_t3(self):
        _assert_phrases(
            self,
            self.text,
            ["T1", "T2", "T3", "own inbox", "admitted only from the recorded dispatcher",
             "fails closed to `route`"],
            "chain-protocol.md",
        )

    def test_a_stale_chat_is_never_re_pointed(self):
        _assert_phrases(
            self,
            self.text,
            ["stale session id", "stop-and-escalate", "never re-point", "`relaunch-team`",
             "new tasks"],
            "chain-protocol.md",
        )

    def test_the_receiver_reads_the_packet_fields_and_the_verdict_text(self):
        # `read` prints the body only; roster, mode and attempt ride the JSON.
        _assert_phrases(
            self, self.text, ["--json", "`messages`", "never reconstructed"], "chain-protocol.md"
        )

    def test_the_human_gates_stay(self):
        _assert_phrases(
            self,
            self.text,
            ["`CreateSession`", "`InterruptSession`", "`Cron`",
             "never approve a permission for another chat", "never infer identity from a title",
             "one task in flight", "role ← dispatcher only", "roster peers"],
            "chain-protocol.md",
        )

    def test_the_mode_of_a_task_comes_from_its_assignment_row(self):
        # Owner decision of 2026-12-10 (weak_spots, the Wave U lane U4 entry)
        # and template rule 15 (Step 194): the Assignment row is the single
        # source, the dispatcher's first packet repeats it, a peer's packet
        # is never a source.
        _assert_rule_15_agreement(self, self.text, "chain-protocol.md")
        _assert_phrases(
            self,
            _flat(self.text),
            [
                "single source for every role of the task, whatever the installation's mode becomes",
                "carries no `mode` and is never a source",
                "reaches every role of the chain",
                "each one reads the same Assignment row",
                "needs no switch of the installation",
                "is the dispatcher's as well",
                "single source of the mode of a task, which the packet's field repeats",
            ],
            "chain-protocol.md",
        )

    def test_the_assignment_row_is_named_before_any_packet(self):
        precondition = _flat(self.text).split("1. The task runs as `chain`:", 1)[1]
        precondition = precondition.split("2. The scenario", 1)[0]
        self.assertLess(
            precondition.index("`mode:` line of the Assignment"),
            precondition.index("first handoff packet"),
        )

    def test_a_peer_s_packet_carries_no_mode_and_the_line_is_repeated(self):
        _assert_phrases(
            self,
            _flat(self.text),
            [
                "`--mode` carries the mode written in the `mode:` line of that Assignment",
                "the `plan:` link of the Assignment of the task",
                "it repeats the line and never replaces it",
                "the `mode` only on the dispatcher's first packet",
                "a peer's packet carries none, and the mode of the task is read from the Assignment row",
            ],
            "chain-protocol.md",
        )

    def test_a_role_in_flight_reads_the_current_line(self):
        # Plan row T6b (Step 214): the sentence rides the single source,
        # before any packet is spoken of, as in rule 15.
        flat = _flat(self.text)
        self.assertIn(IN_FLIGHT, flat)
        source = flat.index("single source for every role of the task, whatever the installation's mode becomes.")
        self.assertLess(source, flat.index(IN_FLIGHT))
        self.assertLess(flat.index(IN_FLIGHT), flat.index("first handoff packet"))
        self.assertEqual(flat.count(IN_FLIGHT), 1, "said once")

    def test_the_one_role_limitation_is_gone(self):
        for old in (
            "reaches one role",
            "needs `chain` on the installation",
            "or the `mode` of its first packet (T2)",
            "`--mode` overrides the mode for this task only",
            "the `roster`, the `mode` and the `attempt`",
        ):
            self.assertNotIn(old, _flat(self.text), f"chain-protocol.md still carries {old!r}")


class TestDispatcherLoopWaveU(unittest.TestCase):
    """Lane U4: the shipped loop, edited for both modes (plan section 4, item 1)."""

    @classmethod
    def setUpClass(cls):
        cls.text = _text(DISPATCHER_LOOP)

    def test_the_loop_is_labelled_route_and_points_at_the_chain(self):
        _assert_phrases(self, self.text, ["`route`", "`chain`", "`chain-protocol.md`"],
                        "dispatcher-loop.md")

    def test_the_loop_carries_the_fix_budget_and_the_egress_cross_check(self):
        _assert_phrases(self, self.text, ["3 fix rounds", "`rework`", "`escalation`",
                                          "Egress cross-check"], "dispatcher-loop.md")

    def test_the_recovery_ladder_is_ordered_and_needs_attention_bypasses_it(self):
        ladder = self.text.split("## Recovery ladder", 1)[1].split("\n## ", 1)[0]
        ping = ladder.index("up to 3")
        ground = ladder.index("`ground-meta-project`")
        human = ladder.index("variant C")
        self.assertLess(ping, ground, "pings come before the forced ground")
        self.assertLess(ground, human, "the forced ground comes before the human decision")
        _assert_phrases(self, ladder, ["`WaitSessions`", "stop-and-escalate", "the user decides"],
                        "the recovery ladder")
        _assert_phrases(self, self.text, ["`needs_attention`", "at once", "never enters the ladder"],
                        "dispatcher-loop.md")

    def test_rules_are_mode_qualified_and_carry_the_trust_rules(self):
        _assert_phrases(self, self.text,
                        ["roster peers", "`OpenSession`", "T1", "T2", "T3", "`CreateSession`",
                         "`InterruptSession`"], "dispatcher-loop.md")

    def test_intake_suggests_a_task_scoped_mode_only_on_an_obvious_mismatch(self):
        # Owner decision U4: the hybrid — the installation default stays
        # authoritative; a suggestion only on an obvious mismatch.
        _assert_phrases(self, self.text, ["single-role", "3 or more", "`--mode`",
                                          "confirmed by the user"], "dispatcher-loop.md")

    def test_a_repeated_stop_enters_the_ladder(self):
        _assert_phrases(self, self.text, ["продолжай", "per packet", "enters the recovery ladder"],
                        "dispatcher-loop.md")

    def test_the_dispatcher_opens_the_assignment_before_the_first_packet(self):
        # One Assignment per large change (ledger rule 7): the tasks the
        # dispatcher routes land under it, and a prompt names it, because a
        # row without --assignment falls under the newest open Assignment.
        _assert_phrases(
            self,
            _flat(self.text),
            [
                "opens one Assignment per large change, before the first packet",
                "record_step.py --actor-id <dispatcher actor_id> --assignment-open",
                "[--plan <path|url>] [--mode route|chain]",
                "every task it routes lands under the open Assignment it belongs to",
                "names that Assignment (`--assignment <N>` of the ledger commands)",
                "falls under the newest open Assignment",
            ],
            "dispatcher-loop.md",
        )
        loop = _flat(self.text)
        self.assertLess(loop.index("--assignment-open"), loop.index("confirmed by the user"))

    def test_the_dispatcher_changes_the_mode_line_of_an_open_assignment(self):
        # Owner decision of 2026-12-11 (weak_spots, the Step 200 entry): the
        # dispatcher writes the task and knows of a mode conflict; for a task
        # inside an Assignment already open it changes the line, and the first
        # packet repeats the line as for any task.
        _assert_phrases(
            self,
            _flat(self.text),
            [
                "When the switch is confirmed by the user, a new Assignment is opened with that mode",
                "for a task inside an Assignment already open the dispatcher changes its `mode:` line instead",
                "record_step.py --actor-id <dispatcher actor_id> --assignment-mode <N> --mode <route|chain> --summary",
                "because the user named the mode or the dispatcher judges it more optimal",
                "the first packet of the task carries `--mode` with the same value",
            ],
            "dispatcher-loop.md",
        )

    def test_the_loop_agrees_with_template_rule_15(self):
        _assert_rule_15_agreement(self, self.text, "dispatcher-loop.md")
        _assert_phrases(
            self,
            _flat(self.text),
            [
                "The mode of a task comes from its Assignment row",
                "the single source for every role, whatever the installation's mode becomes",
                "the line is the single source",
                "reaches every role of the chain",
                "each one reads the same Assignment row",
                "needs no switch of the installation",
                "carries `--mode` with the same value",
            ],
            "dispatcher-loop.md",
        )

    def test_the_loop_says_what_a_role_in_flight_reads_after_the_line_changes(self):
        # Plan row T6b (Step 214): the sentence follows the already-open case,
        # where the dispatcher changes the line under roles that may be in
        # flight, and comes before the chain sentence that closes the case.
        flat = _flat(self.text)
        self.assertIn(IN_FLIGHT, flat)
        change = flat.index("--assignment-mode <N> --mode <route|chain> --summary")
        self.assertLess(change, flat.index(IN_FLIGHT))
        self.assertLess(flat.index(IN_FLIGHT), flat.index("reaches every role of the chain"))
        self.assertEqual(flat.count(IN_FLIGHT), 1, "said once")

    def test_the_one_role_limitation_is_gone(self):
        for old in (
            "reaches one role",
            "needs `chain` on the installation",
            "the first packet of this task carries `--mode` with the suggested value",
            "a chat message, a title, another role's remark — is not a mode switch.",
        ):
            self.assertNotIn(old, _flat(self.text), f"dispatcher-loop.md still carries {old!r}")


class TestRelaySkillWaveU(unittest.TestCase):
    """Lane U4: the skill points at the new reference and documents the new flags."""

    def test_the_skill_points_at_the_chain_protocol_and_documents_the_new_flags(self):
        _assert_phrases(
            self,
            _text(RELAY_SKILL),
            ["`references/chain-protocol.md`", "--roster", "--attempt", "--mode", "--kind"],
            "relay-handoff SKILL.md",
        )

    def test_the_manifest_declares_the_chain_protocol(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        by_path = {component["path"]: component for component in manifest["components"]}
        chain = by_path[CHAIN_REFERENCE]
        self.assertEqual(chain["kind"], "resource")
        self.assertEqual(chain["requires"], ["skills/relay-handoff/SKILL.md"])
        self.assertIn(
            CHAIN_REFERENCE, by_path["skills/relay-handoff/SKILL.md"]["requires"]
        )

    def test_mirrors_are_identical(self):
        # The .agents/skills mirrors exist only on the dogfood tree.
        if not DOGFOOD.is_file():
            self.skipTest(
                "dogfood-branch contract: requires the live meta-project installation"
            )
        for relative in ("SKILL.md", "references/chain-protocol.md",
                         "references/dispatcher-loop.md"):
            self.assertEqual(
                _text(RELAY_DIR / relative),
                _text(RELAY_MIRROR_DIR / relative),
                relative,
            )


class TestTier1RedLine(unittest.TestCase):
    """Lane U5 Tier 1 (plan section 3.7): rule 5 of the role prompt template,
    text only. The Tier 2 guard is a separate lane and waits for E3."""

    @classmethod
    def setUpClass(cls):
        cls.rule = _rule(_text(TEMPLATE_PROMPT), 5)

    def test_route_keeps_the_dispatcher_only_line(self):
        # The Wave S sentence stays, scoped to route: it stands after the
        # route branch and before the chain branch, never for every mode.
        _assert_phrases(
            self,
            self.rule,
            [
                "Under `route` (the mode read by rule 15)",
                "session tools may be used only by the intake dispatcher, and any other role never calls them — hand work over by a Handoff Packet instead.",
            ],
            "rule 5",
        )
        self.assertLess(self.rule.index("Under `route`"), self.rule.index("session tools may be used only"))
        self.assertLess(self.rule.index("session tools may be used only"), self.rule.index("Under `chain`"))

    def test_chain_opens_exactly_four_tools(self):
        self.assertIn(
            "Under `chain` a role chat may call exactly four session tools and no others:",
            self.rule,
        )
        self.assertEqual(_chain_tools(self.rule), set(CHAIN_TOOLS))
        # Teeth of the reading: a fifth tool in the clause is seen.
        fifth = self.rule.replace("`ReadSession` read-only", "`ReadSession` and `ListSessions` read-only")
        self.assertEqual(_chain_tools(fifth), set(CHAIN_TOOLS) | {"ListSessions"})

    def test_every_chain_tool_carries_its_qualifier(self):
        _assert_phrases(
            self,
            self.rule,
            [
                "`SendToSession` and `OpenSession` to session ids present in the active roster only",
                "packet-driven",
                "`OpenSession` before the first send to a peer",
                "`WaitSessions` on its own sends only",
                "`ReadSession` read-only",
            ],
            "rule 5",
        )

    def test_creating_forking_interrupting_and_scheduling_stay_denied_in_every_mode(self):
        self.assertIn(
            "`CreateSession`, `ForkSession`, `InterruptSession` and `Cron*` stay with the intake dispatcher in every mode.",
            self.rule,
        )
        denied = {"CreateSession", "ForkSession", "InterruptSession", "Cron"}
        self.assertTrue(denied.isdisjoint(_chain_tools(self.rule)))

    def test_the_monopoly_narrows_to_arbitrary_chats(self):
        # Owner instruction U9 (plan section 3.9): the exclusivity does not
        # dissolve under chain, it narrows to creation and arbitrary targets.
        _assert_phrases(
            self,
            self.rule,
            [
                "creating, writing to or interrupting arbitrary chats",
                "is reserved for the intake dispatcher and for the deployment flows",
            ],
            "rule 5",
        )
        self.assertNotIn("interrupting other chats", self.rule)

    def test_a_role_never_writes_outside_the_roster(self):
        self.assertIn("A role never writes to the user or to an unrecorded session.", self.rule)

    def test_needs_attention_and_the_ladder_belong_to_the_dispatcher(self):
        _assert_phrases(
            self,
            self.rule,
            [
                "A chat in `needs_attention` is escalated to the intake dispatcher at once",
                "the recovery ladder is started by the intake dispatcher only — a role never starts it for itself",
            ],
            "rule 5",
        )

    def test_the_line_names_no_mode_as_the_one_in_force(self):
        # Both modes are branches of one line: the prompt says nowhere that
        # this installation runs chain.
        for match in re.finditer(r"`chain`", self.rule):
            self.assertEqual(self.rule[match.start() - 6 : match.start()], "Under ")

    def test_the_manage_resource_and_its_mirror_carry_the_line(self):
        if not DOGFOOD.is_file():
            self.skipTest(
                "dogfood-branch contract: requires the live meta-project installation"
            )
        for path in (MANAGE_PROMPT, MANAGE_PROMPT_MIRROR):
            self.assertEqual(_text(path), _text(TEMPLATE_PROMPT), path.relative_to(REPO_ROOT).as_posix())

    def test_every_stored_prompt_carries_the_line_as_the_template_has_it(self):
        # A launched chat sees only its stored prompt. The drift lock asks
        # whether the words of the template are all there, in order; it does
        # not see a sentence added by hand or one the template dropped, so
        # the amended rule is compared line for line.
        stored = sorted(STORED_PROMPTS_DIR.glob("*/system_prompt.md"))
        if not stored:
            self.skipTest(
                "dogfood-branch contract: requires the live meta-project installation"
            )
        self.assertIn("exactly four session tools and no others", self.rule)
        self.assertEqual(len(stored), 8)
        for path in stored:
            with self.subTest(prompt=path.parent.name):
                self.assertEqual(_rule(_text(path), 5), self.rule)


class TestRule15ReadsTheAssignmentRow(unittest.TestCase):
    """Lane U5 Tier 1: the mode of a task is the intake dispatcher's `mode:`
    line in its Assignment row (owner, 2026-12-10 — neither option R nor
    option L); the dispatcher's first packet repeats it and a peer's packet
    never carries it. The mechanics are recorded in the ledger, Step 194."""

    @classmethod
    def setUpClass(cls):
        cls.rule = _rule(_text(TEMPLATE_PROMPT), 15)

    def test_the_task_mode_comes_from_the_assignment_row(self):
        # Owner decision of 2026-12-11 (Step 205): the intake dispatcher alone
        # writes the line, and may change it; no other role edits it.
        _assert_phrases(
            self,
            self.rule,
            [
                "the active mode of a task from the `mode:` line of the Assignment its task belongs to in `.agents/project_knowledge/tasks.md`",
                "written by the intake dispatcher alone, which changes the line when the user names the mode or it judges another mode more optimal for a task inside an already open Assignment, edited by no other role",
            ],
            "rule 15",
        )
        self.assertNotIn("written once", self.rule)

    def test_the_assignment_line_outlives_a_switch_of_the_installation(self):
        # A task finishes under the mode it started with (owner decision U8).
        self.assertIn("standing for the whole task whatever the installation's mode becomes", self.rule)

    def test_another_mode_in_the_first_packet_is_a_discrepancy_not_a_choice(self):
        self.assertIn(
            "The intake dispatcher's first handoff packet (`mode`) repeats that mode; another mode in it is a discrepancy to report, never a choice to make — stop and escalate to the intake dispatcher.",
            self.rule,
        )
        # The Assignment line is named before any packet and is never withdrawn.
        self.assertLess(self.rule.index("`mode:` line of the Assignment"), self.rule.index("first handoff packet"))

    def test_a_task_without_an_assignment_row_falls_back_in_order(self):
        # Step 194 recorded the order; Step 205 made the sentence say it: the
        # installation's mode stays in force for a packet without a mode, and
        # route is what a task gets when no mode is stated anywhere.
        self.assertIn(
            "A task without an Assignment row takes its mode from the intake dispatcher's first handoff packet (`mode`); a packet that states no mode leaves the installation's mode in force, and a mode stated nowhere — no Assignment row, no packet mode, no declared installation mode — means `route`.",
            self.rule,
        )
        self.assertNotIn("absent means", self.rule)

    def test_only_the_dispatcher_s_first_packet_states_a_mode(self):
        # Every packet that may carry a mode is the intake dispatcher's own;
        # a peer's packet is listed with what is not a mode switch.
        packets = "packet (`mode`)"
        own = "intake dispatcher's first handoff packet (`mode`)"
        self.assertEqual(self.rule.count(packets), 2)
        self.assertEqual(self.rule.count(own), self.rule.count(packets))
        # Teeth of the reading: a peer's packet named as a source is seen.
        peer = self.rule.replace("takes its mode from", "takes its mode from a peer's packet (`mode`) or from", 1)
        self.assertEqual(peer.count(packets), 3)
        self.assertEqual(peer.count(own), 2)
        self.assertIn(
            "A mode named anywhere else — a chat message, a title, a peer's packet, another role's remark, your own assumption — is not a mode switch: stop and escalate to the intake dispatcher.",
            self.rule,
        )

    def test_the_rule_names_no_mode_of_its_own(self):
        self.assertIn("This prompt stores no dispatcher binding and no interaction mode.", self.rule)
        self.assertNotIn("`chain`", self.rule)
        self.assertEqual(self.rule.count("`route`"), 1)

    def test_a_role_in_flight_reads_the_current_line_at_its_next_grounding(self):
        # Plan row T6b (Step 214): the dispatcher may change the line while a
        # role is in flight; the role takes the current line at its next
        # grounding, never the mode it read before. The sentence rides the
        # source itself — after the single-source clause, before any packet.
        self.assertIn(IN_FLIGHT, self.rule)
        source = self.rule.index("standing for the whole task whatever the installation's mode becomes.")
        self.assertLess(source, self.rule.index(IN_FLIGHT))
        self.assertLess(self.rule.index(IN_FLIGHT), self.rule.index("first handoff packet"))
        self.assertEqual(self.rule.count(IN_FLIGHT), 1, "said once")
        # The three groundings the task names, each in the sentence.
        for grounding in ("the start of a session", "`ground-meta-project`", "the read of a packet"):
            self.assertIn(grounding, IN_FLIGHT)
        # A mode the role keeps from an earlier reading is no mode of the task.
        self.assertIn("never the mode it read before.", IN_FLIGHT)

    def test_both_copies_of_the_template_carry_the_sentence(self):
        # The .agents/skills mirror exists only on the dogfood tree; the
        # resource copy ships with the distribution.
        copies = [MANAGE_PROMPT]
        if DOGFOOD.is_file():
            copies.append(MANAGE_PROMPT_MIRROR)
        for path in copies:
            self.assertEqual(_rule(_text(path), 15), self.rule, str(path))

    def test_every_stored_prompt_carries_the_line_as_the_template_has_it(self):
        stored = sorted(STORED_PROMPTS_DIR.glob("*/system_prompt.md"))
        if not stored:
            self.skipTest(
                "dogfood-branch contract: requires the live meta-project installation"
            )
        self.assertIn("`mode:` line of the Assignment", self.rule)
        for path in stored:
            with self.subTest(prompt=path.parent.name):
                self.assertEqual(_rule(_text(path), 15), self.rule)


if __name__ == "__main__":
    unittest.main()
