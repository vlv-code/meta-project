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

U7  the doc tail of the wave (plan row T10): the two guards of
    hooks/dispatch.py (tasks T7 and T7b), the ledger engine of Step 230,
    ADR #27, the weak_spots closures and the manifest edge of the hook.

E4  the TDD-First North Star (entry condition E4, owner confirmation of
    2026-12-14): the bullet the owner confirmed, word for word, in every
    copy of the passport, right before the unchanged Adversarial Testing
    Invariant.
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
    "A task without an Assignment row takes its mode from the installation's "
    "effective mode; a mode stated nowhere — no Assignment row, no declared "
    "installation mode — means `route`. No packet is a mode source: the `mode` "
    "field of the intake dispatcher's first handoff packet is recorded metadata "
    "that repeats the Assignment's line, and the guard reads no mode from any "
    "packet.",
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
            ["`set_orchestration`", "needs no relaunch", "finishes under its line whatever the installation becomes"],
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
             "`ReadSession`", "`proto.sessionNotFound`", "mode-gated Workflow family"],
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

    def test_the_skill_states_which_path_reads_the_csrf_token(self):
        """C3 (plan 2026-12-16, wave 2): the two-path token wording — the
        `agentapi` child reads its own environment, the `conv-*` loopback
        commands read the token in memory alone, for the request header. The
        wording landed with the documentation branch merge (d470a05, replacing
        the pre-C3 single-path sentence); this lock keeps it. Names and
        presence only — no token value appears here or anywhere in a lane."""
        text = _text(RELAY_SKILL)
        _assert_phrases(
            self,
            text,
            [
                "never reads the CSRF token",
                "the `agentapi` child reads its own",
                "read the token in",
                "never print or log it",
            ],
            "relay-handoff SKILL.md",
        )
        self.assertNotIn(
            "never read or printed by the tool",
            text,
            "the pre-C3 single-path wording must not come back",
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
        # Wave U (d) follow-up (owner «делаем» 2026-12-28): the red line
        # carries the mode-gated Workflow family beside the four tools. The
        # family sentence sits AFTER the clause's full stop — the extraction
        # above still names exactly four — and opens with "Under `chain`":
        # the mode-branch framing test_the_line_names_no_mode_as_the_one_in_force
        # pins for every `chain` mention. A regression to the pre-(d) wording
        # fails these assertions.
        self.assertIn("Under `chain` the mode-gated Workflow family", self.rule)
        self.assertIn("rides the same no-target admission", self.rule)
        self.assertIn("Nothing beyond the four tools and the family rides the chain", self.rule)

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
        # A launched chat sees only its stored prompt. Since W9 (ruling 1)
        # the drift lock defers to the mechanism's exact-match verdict: a
        # stored rule equals the template rule modulo the placeholder
        # substitutions, and the role's own words are findings unless they
        # sit in a marked local-additions block. This line-for-line
        # comparison of the amended rule stands as a second net beside that
        # verdict.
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

    def test_the_red_line_names_both_carriers_behind_one_wording(self):
        # Lane N3 item 2 (D6): the monopoly names both carriers — the ZCode
        # session tools and the Antigravity agentapi commands — behind one
        # wording, and the route branch denies the carrier commands to a
        # role too; the D5 guard keys on the same monopoly.
        _assert_phrases(
            self,
            self.rule,
            [
                "through the session carrier of the harness",
                "on ZCode the session tools (`CreateSession`, `SendToSession`, `InterruptSession` and their like)",
                "on Antigravity the `agentapi` commands (`new-conversation`, `send-message`)",
                "On Antigravity the monopoly binds the carrier commands the same way: a role never runs `agentapi new-conversation` or `agentapi send-message` — the dispatcher alone starts and addresses conversations.",
            ],
            "rule 5",
        )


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
        # W8.3 (Assignment 47): no packet is a mode source — a task without an
        # Assignment row takes the installation's effective mode, and route is
        # what a task gets when no mode is stated anywhere. The first packet's
        # `mode` field is recorded metadata that repeats the Assignment's line.
        self.assertIn(
            "A task without an Assignment row takes its mode from the installation's effective mode; a mode stated nowhere — no Assignment row, no declared installation mode — means `route`. No packet is a mode source: the `mode` field of the intake dispatcher's first handoff packet is recorded metadata that repeats the Assignment's line, and the guard reads no mode from any packet.",
            self.rule,
        )
        self.assertNotIn("absent means", self.rule)

    def test_only_the_dispatcher_s_first_packet_states_a_mode(self):
        # W8.3: no packet states a mode — the rule names a packet with a
        # `mode` field exactly once, the intake dispatcher's own first packet,
        # as recorded metadata; a peer's packet is listed with what is not a
        # mode switch.
        packets = "packet (`mode`)"
        own = "intake dispatcher's first handoff packet (`mode`)"
        self.assertEqual(self.rule.count(packets), 1)
        self.assertEqual(self.rule.count(own), self.rule.count(packets))
        # Teeth of the reading: a peer's packet named as a source is seen.
        peer = self.rule.replace("takes its mode from", "takes its mode from a peer's packet (`mode`) or from", 1)
        self.assertEqual(peer.count(packets), 2)
        self.assertEqual(peer.count(own), 1)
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


# ---------------------------------------------------------------------------
# Lane U7 (plan row T10, Step 234): the doc tail of the wave. A shipped copy
# is read always; a mirror or a live slice only on the self-installation (the
# distribution carries no `.agents/`).
# ---------------------------------------------------------------------------
ROOT_PASSPORT = REPO_ROOT / "AGENTS.md"
TEMPLATE_PASSPORT = REPO_ROOT / "templates" / "AGENTS.md"
INIT_PASSPORT = REPO_ROOT / "skills" / "init-meta-project" / "resources" / "AGENTS.md"
INIT_PASSPORT_MIRROR = (
    REPO_ROOT / ".agents" / "skills" / "init-meta-project" / "resources" / "AGENTS.md"
)
PASSPORT_COPIES = (ROOT_PASSPORT, TEMPLATE_PASSPORT, INIT_PASSPORT)
TASKS_TEMPLATE = REPO_ROOT / "templates" / "project_knowledge" / "tasks.md"
TASKS_RESOURCE = REPO_ROOT / "skills" / "init-meta-project" / "resources" / "tasks.md"
TASKS_MIRROR = (
    REPO_ROOT / ".agents" / "skills" / "init-meta-project" / "resources" / "tasks.md"
)
TRIAGE_SKILL_DIR = REPO_ROOT / "skills" / "triage-incident"
TRIAGE_SKILL = TRIAGE_SKILL_DIR / "SKILL.md"
TRIAGE_SKILL_MIRROR = REPO_ROOT / ".agents" / "skills" / "triage-incident" / "SKILL.md"
HOOKS_README = REPO_ROOT / "hooks" / "README.md"
HOOK_DISPATCH = REPO_ROOT / "hooks" / "dispatch.py"
# The working plans stay on the dogfooding branch.
WAVE_U_PLAN = (
    REPO_ROOT / "docs" / "superpowers" / "plans"
    / "2026-12-07-wave-u-interaction-topologies.md"
)
DECISIONS_EN = REPO_ROOT / "docs" / "decisions_and_roadmap.en.md"
LIVE_SLICES = REPO_ROOT / ".agents" / "project_knowledge"
DISPATCHER_PASSPORT_ZC = (
    REPO_ROOT / ".agents" / "team" / "agent-intake-dispatcher-zc" / "profile.md"
)
TRIAGE_VERBS = "probe|record-evidence|promote|close-probe|check-tasks|artifact"
CLOSURE_EXAMPLE = (
    "- closure [{{ACTOR_ID}} @ {{CURRENT_DATE}}]: "
    "conclusion=<what the evidence confirmed> | "
    "evidence_ref=<command output/path> | "
    "sha256=<digest the recorded evidence holds>"
)


def _shipped_and_mirror(test, source: Path, mirror: Path, label: str) -> list:
    """The shipped copy always; on the self-installation the mirror too, and
    equal in text — the pair is checked, not trusted."""
    if not DOGFOOD.is_file():
        return [source]
    test.assertEqual(
        _text(mirror), _text(source), f"{label}: the mirror drifts from the shipped copy"
    )
    return [source, mirror]


def _skip_unless_dogfood(test, what: str) -> None:
    if not DOGFOOD.is_file():
        test.skipTest(
            "dogfood-branch contract: "
            f"{what} exists only on the live meta-project installation"
        )


def _line_starting(text: str, start: str, label: str) -> str:
    """The one line of `text` that starts with `start`."""
    lines = [line for line in text.split("\n") if line.startswith(start)]
    if len(lines) != 1:
        raise AssertionError(
            f"{label}: expected exactly one line starting with {start!r}, "
            f"found {len(lines)}"
        )
    return lines[0]


class TestLaneU7GuardDocs(unittest.TestCase):
    """Lane U7, family a: the two guards of `hooks/dispatch.py` as tasks T7
    and T7b built them, written where a reader looks for them."""

    def test_chain_protocol_names_the_hook_as_the_first_reader_and_bans_hand_writes(self):
        # Step 227, open item 1: precondition 1 already names the line as the
        # single source for every role; it also says what the hook does with
        # it and that a role chat does not write the ledger.
        mirror = RELAY_MIRROR_DIR / "references" / "chain-protocol.md"
        for path in _shipped_and_mirror(self, CHAIN_PROTOCOL, mirror, "chain-protocol.md"):
            flat = _flat(_text(path))
            precondition = flat.split("1. The task runs as `chain`:", 1)[1]
            precondition = precondition.split("2. The scenario", 1)[0]
            for phrase in (
                "The hook reads the line first",
                "the Tier 2 guard of `hooks/dispatch.py`",
                "from the `mode:` line of the newest open Assignment, read on every call",
                "falls back to the installation's effective mode; no packet is a source",
                "is `route` for the guard",
                "A role chat does not edit `.agents/project_knowledge/tasks.md` by hand",
                "written by `scripts/record_step.py` alone",
                "a write tool called on it from a launched role chat is denied by the hook",
                "a correction of the file itself goes to the intake dispatcher",
            ):
                self.assertIn(
                    phrase, precondition, f"chain-protocol.md precondition 1 must state {phrase!r}"
                )

    def _readme_item(self, start: str, end: str) -> str:
        return _flat(_text(HOOKS_README)).split(start, 1)[1].split(end, 1)[0]

    def test_hooks_readme_states_the_mode_source_order(self):
        # W8.3 (Assignment 47 leg 2.5): the Assignment mode line is the single
        # source; with no open Assignment the installation's effective mode
        # through the resolver is the confirmed basis; no packet is a source.
        item = self._readme_item(
            "8. **Session-Tool Guard (Wave U, Tier 2):**", "## 4. Red-Zone Policy"
        )
        line = (
            "the `mode:` line of the newest open Assignment in "
            "`.agents/project_knowledge/tasks.md` is the single source of "
            "the mode of a task"
        )
        installation = (
            "with no open Assignment, the installation's effective mode "
            "through the resolver"
        )
        no_packet = (
            "No packet is a mode source: the `mode` of the intake dispatcher's "
            "first packet is recorded metadata that repeats the Assignment's line"
        )
        for phrase in (line, installation, no_packet,
                       "since W8.3 Direction A `_roster_peers` resolves the peers from the launch record alone"):
            self.assertIn(phrase, item, f"hooks/README.md item 8 must state {phrase!r}")
        sources = [item.index(line), item.index(installation)]
        self.assertEqual(
            sources,
            sorted(sources),
            "hooks/README.md item 8 must give the mode sources in the order the guard reads them",
        )
        self.assertNotIn(
            "with no open Assignment, the `mode` of the intake dispatcher's first packet",
            item,
            "hooks/README.md item 8 still names a packet as a mode source",
        )
        for phrase in (
            "read on every call",
            "parsed with `find_assignment_rows` and `assignment_mode` of "
            "`scripts/record_step.py`",
            "must be exactly `route` or `chain`",
            "a ledger that exists but cannot be read, is `route` for the guard",
        ):
            self.assertIn(phrase, item, f"hooks/README.md item 8 must state {phrase!r}")

    def test_hooks_readme_states_the_ledger_rule_and_the_unobserved_key(self):
        # The second rule of the guard (T7b), the payload key that is tested
        # and never seen live, and no live claim for either rule.
        item = self._readme_item(
            "8. **Session-Tool Guard (Wave U, Tier 2):**", "## 4. Red-Zone Policy"
        )
        for phrase in (
            "**No hand writes to the ledger:**",
            "`scripts/record_step.py` alone",
            "under any spelling of the path (absolute, relative to the call's working "
            "directory, through a link)",
            "`Bash` stays the tool path",
            "a correction of the file itself goes to the intake dispatcher",
            "`conversationId` is tested and was never seen on a live call",
            "from the release that carries them, after the plugin is updated",
        ):
            self.assertIn(phrase, item, f"hooks/README.md item 8 must state {phrase!r}")

    def test_hooks_readme_states_the_workflow_family_mode_gate(self):
        # Wave U (d) (owner word «делаем тоже», 2026-12-27): the Workflow
        # family is mode-gated — route-deny with the owner-word reason,
        # chain-admit on the RIDE-like no-target admission; the D-residuals
        # (SendMessage, OffPeak*) stay unclassified (negative locks in
        # TestWaveUTier2GuardWorkflowFamily).
        item = self._readme_item(
            "8. **Session-Tool Guard (Wave U, Tier 2):**", "## 4. Red-Zone Policy"
        )
        for phrase in (
            "the Workflow family rides the same no-target admission in `chain`",
            "owner decision «делаем тоже», 2026-12-27",
        ):
            self.assertIn(phrase, item, f"hooks/README.md item 8 must state {phrase!r}")

    def test_hooks_readme_states_the_precompact_check_by_form(self):
        # Step 230, part b: the advisory reads the form of a row through the
        # tool, never a `DIAG-*` mention.
        item = self._readme_item("3. **Pre-Compact & Grounding:**", "4. **Codex CLI Trust:**")
        self.assertIn("by their form, through `scripts/triage_incident.py`", item)
        self.assertIn("never a row that merely names a `DIAG-*` id", item)
        self.assertNotIn(
            "checks for unverified open diagnostic probes (`DIAG-*`)",
            item,
            "hooks/README.md still describes the advisory as keyed on a DIAG mention",
        )

    def test_hooks_readme_states_the_project_hook_trust_gate(self):
        # Owner routing of 2026-12-13: zcode-guide 0.3.0 says configuration
        # hooks have no trust gate; untrue for project hooks on Desktop
        # 4.2.0 build f472766a (observations, 2026-12-12).
        item = self._readme_item("5. **ZCode Verification:**", "6. **Antigravity Schema")
        for phrase in (
            "one-time trust",
            "ZCode Desktop 4.2.0 build `f472766a`",
            "`zcode-guide` skill (0.3.0) says configuration hooks have no trust gate",
            "untrue for project hooks on that build",
            "the upstream plugin fix is the owner's word",
        ):
            self.assertIn(phrase, item, f"hooks/README.md item 5 must state {phrase!r}")

    def test_the_plan_states_the_mode_source_order(self):
        # Step 227, open item 1: section 3.7 opened with the first packet.
        if not WAVE_U_PLAN.is_file():
            self.skipTest("the working plans do not ship with the distribution")
        flat = _flat(_text(WAVE_U_PLAN))
        tier2 = flat.split("- **Tier 2 (hook, mode-aware", 1)[1]
        tier2 = tier2.split("- **`doctor:`**", 1)[0]
        for phrase in (
            "the `mode:` line of the newest open Assignment of the ledger first",
            "with no open Assignment, the first packet's `mode` field for the current chain",
            "then the registry `interaction_mode`",
            "a write tool called on the ledger from a governed role chat is denied",
        ):
            self.assertIn(phrase, tier2, f"plan section 3.7 must state {phrase!r}")
        self.assertNotIn(
            "reads the ACTIVE mode — the first packet's `mode` field",
            tier2,
            "plan section 3.7 still opens with the first packet",
        )
        # Section 3.2 describes the packet field through the same order.
        field = flat.split("- `mode` (optional, first packet only)", 1)[1]
        field = field.split("- `kind` gains", 1)[0]
        self.assertIn(
            "reads the mode of a task from the `mode:` line of its Assignment first", field
        )
        self.assertNotIn(
            "reads the active chain's mode from this field, falling back to the registry",
            field,
            "plan section 3.2 still names the packet field as the source of the mode",
        )

    def test_architecture_states_the_guards_and_the_engine_additions(self):
        # The boundary gate reported architecture drift on the four code
        # paths until this entry landed; the slice describes what they do.
        _skip_unless_dogfood(self, "the architecture slice")
        flat = _flat(_text(LIVE_SLICES / "architecture.md"))
        dispatch = flat.split("`hooks/dispatch.py` — unified stdlib event dispatcher", 1)[1]
        dispatch = dispatch.split("`hooks/install.py` — zero-dependency CLI utility", 1)[0]
        for phrase in (
            "Wave U Tier 2 (2026-12-13, tasks T7 and T7b)",
            "the `mode:` line of the newest open Assignment of the ledger",
            "No packet is a mode source",
            "then the installation's `interaction_mode`",
            "The ledger guard denies a write tool called on "
            "`.agents/project_knowledge/tasks.md`",
            "`record_step.py` alone writes it",
            "`Bash` stays the tool path",
            "one classification for the Epistemic Alert and the advisory",
            "`triage_incident.open_unverified_items`",
        ):
            self.assertIn(phrase, dispatch, f"architecture.md must state {phrase!r} of the hook")
        common = flat.split("`scripts/_common.py` — shared helpers module", 1)[1]
        common = common.split("`scripts/triage_incident.py` —", 1)[0]
        for phrase in (
            "`_local_now_hm`",
            "the author stamp of every ledger row",
            "imported by `record_step.py` (through `resolve_stamp`) and by "
            "`triage_incident.py`",
        ):
            self.assertIn(phrase, common, f"architecture.md must state {phrase!r} of _common.py")
        triage = flat.split(
            "`scripts/triage_incident.py` — zero-dependency CLI for split-runtime epistemic "
            "triage",
            1,
        )[1]
        triage = triage.split("`scripts/verify_identity.py` —", 1)[0]
        for phrase in (
            "`close-probe`",
            "closes a verified PROBE in place",
            "classifies by form, never by a mention",
            "`classify_task_blocks`",
            "`open_unverified_items`",
        ):
            self.assertIn(phrase, triage, f"architecture.md must state {phrase!r} of the tool")


class TestLaneU7EngineDocs(unittest.TestCase):
    """Lane U7, family b: the ledger engine polish II (Step 230) in the
    passports, the triage skill, the READMEs and the ledger template."""

    def test_every_passport_names_close_probe_in_the_triage_entry(self):
        for path in PASSPORT_COPIES:
            with self.subTest(passport=path.relative_to(REPO_ROOT).as_posix()):
                self.assertIn(
                    f"python scripts/triage_incident.py [{TRIAGE_VERBS}]",
                    _text(path),
                    f"{path} must name every subcommand of the triage tool",
                )
        if DOGFOOD.is_file():
            self.assertEqual(_text(INIT_PASSPORT_MIRROR), _text(TEMPLATE_PASSPORT))

    def test_the_triage_skill_closes_a_verified_probe(self):
        # Step 230, part a: promote is no longer the only exit of a verified
        # probe; a confirmed fact is closed in place.
        closing = "### Phase 6: Closing a Verified Probe (`close-probe`)"
        for path in _shipped_and_mirror(
            self, TRIAGE_SKILL, TRIAGE_SKILL_MIRROR, "triage-incident SKILL.md"
        ):
            text = _text(path)
            self.assertIn(closing, text, f"{path} must carry the closing phase")
            flat = _flat(text)
            self.assertLess(
                flat.index("### Phase 5: Gated Promotion to `FIX` (`promote`)"),
                flat.index(closing),
                "the closing phase follows the promotion",
            )
            phase = flat.split(closing, 1)[1]
            for phrase in (
                "triage_incident.py close-probe",
                "close the probe in place instead of promoting it",
                "its open mark becomes a closed mark",
                "one closure line (conclusion, evidence reference, digest)",
                "`[EVIDENCE_REQUIRED]`",
                "`[EVIDENCE_MISMATCH]`",
                "exactly one of the two",
            ):
                self.assertIn(phrase, phase, f"the closing phase must state {phrase!r}")

    def test_the_triage_skill_audits_by_form(self):
        # Step 230, part b: one classification for the three surfaces.
        for path in _shipped_and_mirror(
            self, TRIAGE_SKILL, TRIAGE_SKILL_MIRROR, "triage-incident SKILL.md"
        ):
            phase0 = _flat(_text(path)).split("### Phase 0:", 1)[1]
            phase0 = phase0.split("### Step 1:", 1)[0]
            for phrase in (
                "classifies by form, never by a mention",
                "a step row that merely names a diagnostic id is never one",
                "the SessionStart banner and the pre-compact advisory read the same "
                "classification",
            ):
                self.assertIn(phrase, phase0, f"triage-incident Phase 0 must state {phrase!r}")

    def test_both_readmes_name_every_subcommand_of_the_triage_tool(self):
        for name in ("README.md", "README.ru.md"):
            line = _line_starting(
                _text(REPO_ROOT / name), "  - `scripts/triage_incident.py`", name
            )
            for verb in TRIAGE_VERBS.split("|"):
                self.assertIn(f"`{verb}`", line, f"{name} must name the subcommand {verb}")

    def test_ledger_rule_6_shows_the_closure_line(self):
        # Step 230, open item 1: a fresh project sees the form of a closure.
        copies = _shipped_and_mirror(self, TASKS_TEMPLATE, TASKS_RESOURCE, "tasks.md")
        if DOGFOOD.is_file():
            self.assertEqual(_text(TASKS_MIRROR), _text(TASKS_TEMPLATE))
            copies.append(TASKS_MIRROR)
        for path in copies:
            text = _text(path)
            rule = _line_starting(text, "6. **Epistemic Triage", "tasks.md")
            self.assertIn("`scripts/triage_incident.py close-probe`", rule)
            block = text.split("6. **Epistemic Triage", 1)[1].split("7. **Assignments", 1)[0]
            self.assertIn("closed in place by `close-probe`", block)
            self.assertIn(CLOSURE_EXAMPLE, block, f"{path} must show the closure line")


class TestLaneU7PlanRow(unittest.TestCase):
    """Lane U7, family c: ADR #27, the weak_spots closures, the passport
    lines, the dispatcher passport, the manifest and the catalog row."""

    ADR27 = "### ADR #27: Interaction Topologies: `route` and `chain`"
    ADR28 = "### ADR #28: TDD-First North Star (RED Before GREEN)"

    def test_adr_27_records_the_wave(self):
        # `required_adrs` (tests/test_docs_invariants.py) asks only whether
        # the roadmap names the ADR anywhere: its section heading alone
        # satisfies it — a teeth mutant that renumbered this entry survived
        # that lock. The entry heading is pinned here, as ADR #26 is in
        # tests/test_wave_s_contracts.py.
        text = _text(DECISIONS_EN)
        # The E4 docs tail (cleanup plan lane C3) appended ADR #28: the
        # section heading names it, as it names #27.
        self.assertIn(
            "## 1. Core Architectural Decisions "
            "(ADR #14–#23, ADR #25, ADR #26, ADR #27, ADR #28)",
            text,
        )
        self.assertIn(self.ADR27, text, "docs/decisions_and_roadmap.en.md must carry ADR #27")
        body = text.split(self.ADR27, 1)[1]
        body = re.split(r"\n#{2,3} ", body, maxsplit=1)[0]
        for label in ("- **Context:**", "- **Decision:**", "- **Decision-RTL:**"):
            self.assertIn(label, body, f"ADR #27 must carry {label}")
        for phrase in (
            "`orchestrator-hosted`",
            "the `mode:` line of its Assignment row",
            "the intake dispatcher alone",
            "3 fix rounds",
            "recovery ladder",
            "Tier 1",
            "Tier 2",
            "hooks/dispatch.py",
            "denies a hand write of the ledger",
            "they stay on the owner's schedule",
        ):
            self.assertIn(phrase, body, f"ADR #27 must state {phrase!r}")
        for field in (
            "`Goal:`",
            "`Affected North Stars:`",
            "`Rationale:`",
            "`Risks & Trade-offs:`",
            "`Verification Result & Impact:`",
        ):
            self.assertIn(field, body, f"the Decision-RTL of ADR #27 must carry {field}")
        # The live acceptance (Q1-Q5) and the cost measurement are not done:
        # no doc claims them.
        self.assertIn("not done", body)

    def test_adr_28_records_tdd_first(self):
        # Lane C3 of the 2026-12-14 cleanup plan (owner gate G3): the
        # TDD-First North Star (entry condition E4, landed Step 251,
        # `fa13821`) gains an ADR of its own. As with #27, the entry
        # heading is pinned here: `required_adrs` is a presence check that
        # the section heading alone satisfies.
        text = _text(DECISIONS_EN)
        self.assertIn(self.ADR28, text, "docs/decisions_and_roadmap.en.md must carry ADR #28")
        body = text.split(self.ADR28, 1)[1]
        body = re.split(r"\n#{2,3} ", body, maxsplit=1)[0]
        for label in ("- **Context:**", "- **Decision:**", "- **Decision-RTL:**"):
            self.assertIn(label, body, f"ADR #28 must carry {label}")
        for phrase in (
            "Step 251",
            "`fa13821`",
            "owner decision Q8",
            "failing test",
            "exempt where no testable contract exists",
            "Adversarial Testing Invariant",
            "not built",
        ):
            self.assertIn(phrase, body, f"ADR #28 must state {phrase!r}")
        for field in (
            "`Goal:`",
            "`Affected North Stars:`",
            "`Rationale:`",
            "`Risks & Trade-offs:`",
            "`Verification Result & Impact:`",
        ):
            self.assertIn(field, body, f"the Decision-RTL of ADR #28 must carry {field}")

    def test_weak_spots_close_the_wave_u_entry_and_record_the_residuals(self):
        # The entry opened with "Close with the guard": the guard landed, the
        # mode source stands, DIAG-2 was closed by the tool and the audit
        # classifies by form. What T7b and the engine leave open is recorded.
        _skip_unless_dogfood(self, "the weak_spots slice")
        text = _text(LIVE_SLICES / "weak_spots.md")
        self.assertNotIn(
            "`[OPEN 2026-12-09, Wave U]`",
            text,
            "the Wave U entry still reads open although the guard landed",
        )
        closed = _line_starting(
            text,
            "- `[RESOLVED 2026-12-13, Wave U tasks T7 and T7b]`",
            "weak_spots.md",
        )
        for phrase in ("the guard landed", "closed by the tool", "classifies by form"):
            self.assertIn(phrase, closed, f"the closed Wave U entry must state {phrase!r}")
        residuals = _line_starting(
            text,
            "- `[OPEN 2026-12-13, Wave U tail: tasks T7, T7b and the ledger engine "
            "polish II]`",
            "weak_spots.md",
        )
        for phrase in (
            "forge",
            "`Bash` stays the tool path",
            "`conversationId` is tested and was never observed on a live call",
            "OffPeak",
            "artifact digest",
            "neither PROBE nor FIX",
            "leaves its `status:` line stale",
            "follows the installed plugin",
        ):
            self.assertIn(phrase, residuals, f"the residuals entry must record {phrase!r}")
        # The sentences the landed guard made false.
        for stale in (
            "what still does not enforce it is the hook",
            "the red line is text only until Tier 2",
            "Close with the guard.",
            "until the hook-level guard lands the session-tools red line is text only",
        ):
            self.assertNotIn(stale, text, f"weak_spots.md still carries {stale!r}")
        self.assertIn("denies `CreateSession` in every mode", text)
        self.assertIn(
            "the guard admits the dispatcher's recorded chat beside the roster peers", text
        )
        # The deferred-debt note names the range the English reference holds.
        self.assertIn("canonical English reference for ADRs (#14–#23, #25–#28)", text)

    def test_the_passports_name_the_topology_and_the_launched_chats(self):
        # Plan section 3.8: AGENTS sections 6 and 7 carry one line each.
        topology_lines = []
        for path in PASSPORT_COPIES:
            text = _text(path)
            label = path.relative_to(REPO_ROOT).as_posix()
            section6 = text.split("## 6. Base Working Protocol", 1)[1]
            section6 = section6.split("## 7. Project Agent Team", 1)[0]
            topology = _line_starting(section6, "- **Interaction topology", f"{label}: section 6")
            for phrase in (
                "`orchestrator-hosted`",
                "`mode:` line of its Assignment row",
                "`route`",
                "`chain`",
                "skills/relay-handoff/references/chain-protocol.md",
            ):
                self.assertIn(phrase, topology, f"{label} section 6 must state {phrase!r}")
            section7 = text.split("## 7. Project Agent Team", 1)[1]
            section7 = section7.split("## 8. ", 1)[0]
            chats = _line_starting(section7, "- **Launched Role Chats", f"{label}: section 7")
            for phrase in (
                "latest manage report's `launch` section",
                "`ACTIVATED | <actor_id> | ...` verdict line",
                "never a chat title",
                "four session tools",
            ):
                self.assertIn(phrase, chats, f"{label} section 7 must state {phrase!r}")
            self.assertEqual(section6.count("- **Interaction topology"), 1, label)
            self.assertEqual(section7.count("- **Launched Role Chats"), 1, label)
            topology_lines.append(topology)
        self.assertEqual(len(set(topology_lines)), 1, "one line, the same in every passport")
        if DOGFOOD.is_file():
            self.assertEqual(_text(INIT_PASSPORT_MIRROR), _text(TEMPLATE_PASSPORT))

    def test_the_dispatcher_passport_names_the_new_duties(self):
        # Owner instruction U9 (plan section 3.9): the catalog row carries the
        # new duties; the passport follows with one content line of section 1.
        # The Antigravity copy of this passport belongs to that installation
        # and is never modified from zc-main (the Parallel Deployment Note).
        _skip_unless_dogfood(self, "the role passports")
        text = _text(DISPATCHER_PASSPORT_ZC)
        line = _line_starting(text, "- **Competencies (Wave U", "the dispatcher passport")
        for phrase in (
            "`route` loop",
            "proposes the chain",
            "egress cross-check",
            "`mode:` line of its Assignment row",
            "consolidates escalations",
            "recovery ladder",
            "skills/manage-meta-project/references/competencies.md",
        ):
            self.assertIn(phrase, line, f"the competencies line must name {phrase!r}")
        # A content line above the telemetry table, said once.
        self.assertLess(text.index(line), text.index("## 5. Role Invocation Log"))
        self.assertEqual(text.count("- **Competencies (Wave U"), 1)

    def test_the_manifest_declares_every_helper_the_hook_loads(self):
        # Step 227, open item 1: the hook resolves its framework helpers by
        # name, which the import graph of the scripts cannot see. The whole
        # set is locked, in both directions. W12 evolution: the declaration
        # set is the HARD-companion buckets (requires ∪ lazy_requires — the
        # loader-resolved _common moved to lazy_requires when the detection
        # pair left _common and the phantom-edge lock rejected a hard
        # requires without a static import), and the dotted loader name
        # (_adapters.harness at W12, adapters.harness after the P2-1
        # promotion) is captured and path-converted like the flat ones —
        # the new resolution site is locked like the old ones.
        manifest = json.loads(_text(MANIFEST))
        by_path = {component["path"]: component for component in manifest["components"]}
        entry = by_path["hooks/dispatch.py"]
        declared = set(entry["requires"]) | set(entry.get("lazy_requires") or [])
        loaded = set(
            re.findall(
                r'_load_shared\(\s*"([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)*)"',
                _text(HOOK_DISPATCH),
            )
        )
        self.assertTrue(
            {"verify_identity", "handoff_channel", "_report_intake", "record_step"} <= loaded,
            f"the hook no longer loads the four helpers of T7b by name: {sorted(loaded)}",
        )
        for name in sorted(loaded):
            flat = name.replace(".", "/")
            component_path = (
                flat + ".py"
                if name.startswith("adapters.")
                else "scripts/" + flat + ".py"
            )
            self.assertIn(
                component_path,
                declared,
                f"hooks/dispatch.py loads {name} through _load_shared; the manifest must "
                f"declare {component_path} in requires/lazy_requires",
            )
        for required in declared:
            self.assertIn(
                required, by_path, f"hooks/dispatch.py declares {required}, not a component"
            )

    def test_the_dispatcher_row_reads_the_mode_from_the_assignment_line(self):
        # The catalog row was written in lane U3 with the first packet as the
        # source of the mode; the owner moved the source to the Assignment
        # line (2026-12-10) and the passport line follows the row.
        row = _line_starting(
            _text(COMPETENCIES), "| `agent-intake-dispatcher` |", "competencies.md"
        )
        self.assertIn(
            "reads the mode of a task from the `mode:` line of its Assignment row", row
        )
        self.assertNotIn(
            "reads the active mode from the first packet's `mode` field",
            row,
            "the catalog row still names the first packet as the source of the mode",
        )
        self.assertNotIn(
            "the first packet's `mode` field and the registry as the fallback "
            "for a task without an Assignment",
            row,
            "the catalog row still names the first packet as a mode fallback — "
            "retired by W8.3, no packet is a mode source",
        )


# ---------------------------------------------------------------------------
# The TDD-First North Star (Wave U entry condition E4; the owner confirmed the
# wording on 2026-12-14). The bullet is a sub-bullet of the North Stars list of
# section 1, the line right before the Adversarial Testing Invariant, which
# stays as it was.
# ---------------------------------------------------------------------------
NORTH_STAR_INDENT = "  "
TDD_FIRST_BULLET = (
    "- **TDD-First:** Implementation work starts from a failing test: the "
    "contract is written RED before implementation code exists, adversarial "
    "cases ride the same phase, and GREEN is reached only by making the test "
    "pass - no implementation lands without a test that failed first. Docs-only "
    "and records work are exempt where no testable contract exists."
)
ADVERSARIAL_TESTING_INVARIANT = (
    "- **Adversarial Testing Invariant:** When applying TDD, write "
    "negative/adversarial tests (boundary conditions, malformed input, failure "
    "modes) and confirm RED before writing implementation code to transition "
    "to GREEN."
)


class TestTddFirstNorthStar(unittest.TestCase):
    """Entry condition E4: the TDD-First bullet in the four copies of the
    passport, word for word and at the place the owner chose. A shipped copy
    is read always; the mirror only on the self-installation."""

    def test_every_copy_carries_the_bullet_once_word_for_word(self):
        line = NORTH_STAR_INDENT + TDD_FIRST_BULLET
        for path in PASSPORT_COPIES:
            with self.subTest(passport=path.relative_to(REPO_ROOT).as_posix()):
                self.assertEqual(
                    _text(path).split("\n").count(line),
                    1,
                    f"{path} must carry the TDD-First North Star once, word for word",
                )
        if DOGFOOD.is_file():
            self.assertEqual(_text(INIT_PASSPORT_MIRROR), _text(TEMPLATE_PASSPORT))

    def test_the_bullet_stands_right_before_the_unchanged_adversarial_invariant(self):
        bullet = NORTH_STAR_INDENT + TDD_FIRST_BULLET
        adversarial = NORTH_STAR_INDENT + ADVERSARIAL_TESTING_INVARIANT
        for path in PASSPORT_COPIES:
            with self.subTest(passport=path.relative_to(REPO_ROOT).as_posix()):
                lines = _text(path).split("\n")
                self.assertEqual(
                    lines.count(bullet), 1, f"{path} must carry the TDD-First North Star once"
                )
                self.assertEqual(
                    lines.count(adversarial),
                    1,
                    f"{path}: the Adversarial Testing Invariant must stand once, as it was",
                )
                self.assertEqual(
                    lines[lines.index(bullet) + 1],
                    adversarial,
                    f"{path}: the TDD-First North Star must stand immediately before the "
                    "Adversarial Testing Invariant",
                )


class TestAntigravityChainAndLaunchCanon(unittest.TestCase):
    """Assignment 26 Lane W3: Antigravity two-phase launch canon, conv-create-idle
    limitation, and native Antigravity chain via built-in send_message."""

    def test_session_launch_documents_two_phase_canon_idle_limit_and_chain(self):
        text = _text(LAUNCH_REFERENCE)
        _assert_phrases(
            self,
            text,
            [
                "agentapi new-conversation",
                "conv-create-idle",
                "--as-user",
                "session_tools=send_message",
            ],
            "session-launch.md",
        )
        self.assertNotIn(
            "`chain` stays a ZCode session-tools topology until a live run evidences otherwise",
            _flat(text),
        )

    def test_chain_protocol_documents_antigravity_carrier_section(self):
        text = _text(CHAIN_PROTOCOL)
        _assert_phrases(
            self,
            text,
            [
                "## The chain on the Antigravity carrier",
                "send_message",
                "agentapi",
                "ConversationService",
            ],
            "chain-protocol.md",
        )

    def test_template_rule_5_permits_antigravity_chain_send_message_within_roster(self):
        rule5 = _rule(_text(TEMPLATE_PROMPT), 5)
        _assert_phrases(
            self,
            rule5,
            [
                "Under `chain` on Antigravity",
                "send_message",
                "roster",
            ],
            "template rule 5",
        )


if __name__ == "__main__":
    unittest.main()
