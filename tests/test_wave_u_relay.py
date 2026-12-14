"""Wave U lanes U4/U6 — the chain protocol in the relay engine.

Contracts of ``scripts/handoff_channel.py`` behind the chain protocol
(``skills/relay-handoff/references/chain-protocol.md``):

* ``send --kind handoff|escalation|rework`` — three kinds of packets. An
  escalation is a stop signal addressed to the intake dispatcher and never
  carries execute authority. A rework carries its ``attempt``; from a role
  that is not the dispatcher it also rides a ``--roster``.
* ``--attempt`` — the fix round of a verdict. A first packet is no fix
  round, so the flag rides a rework or an escalation only. The budget is
  three rounds; the fourth is refused with the escalation named as the next
  step. An escalation reports the overflow, so it carries any round from one.
* ``--roster`` — the role chats of a task, each equal to the latest manage
  report's ``launch.roles`` record; the target is one of them.
* ``--mode route|chain`` — admitted from the actor the registry binds to
  the dispatcher role on the sender's installation only (rule T2);
  ``chain`` needs the ``orchestrator-hosted`` binding and a roster (T3).
  A mode is a field of the packet, never a registry edit.
* ``read --json`` — the whole packet, for a role that reads its envelope.
* ``doctor`` — the effective interaction mode and the mode of the latest
  launch record; a difference is reported, never repaired.

A packet that names none of the new fields is the Wave S packet: the new
keys are written only when supplied.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import tests.test_handoff_channel as base  # noqa: E402  (fixture helpers only)
from scripts import handoff_channel  # noqa: E402

PROJECT_ID = base.PROJECT_ID
INSTALLATION = "cc-main"
DISPATCHER_ROLE = "agent-intake-dispatcher"
DISPATCHER = f"{PROJECT_ID}::claude-code::cc-main::{DISPATCHER_ROLE}"
ALPHA = base.ACTOR_ALPHA
BETA = base.ACTOR_BETA
REFUSED = "HANDOFF_RELAY_REFUSED"
MODEL = "account:plan/Model-Flash$low"
RUN_ID = "manage-wave-u-1"
PROFILE_DISPATCHER = f".agents/team/{DISPATCHER_ROLE}/profile.md"

SESSION = {
    "agent-alpha": "sess_00000000-0000-4000-8000-000000000001",
    "agent-beta": "sess_00000000-0000-4000-8000-000000000002",
    DISPATCHER_ROLE: "sess_00000000-0000-4000-8000-000000000003",
}
ACTORS = {"agent-alpha": ALPHA, "agent-beta": BETA, DISPATCHER_ROLE: DISPATCHER}
PEER_ROSTER = [
    {"role": "agent-alpha", "session_id": SESSION["agent-alpha"]},
    {"role": "agent-beta", "session_id": SESSION["agent-beta"]},
]
CHAIN = {
    "native_orchestrator": True,
    "dispatcher_binding": "orchestrator-hosted",
    "interaction_mode": "chain",
}
# chain declared on an installation where it cannot run (rule T3)
STANDALONE_CHAIN = {
    "native_orchestrator": False,
    "dispatcher_binding": "standalone",
    "interaction_mode": "chain",
}
ROUTE = {
    "native_orchestrator": True,
    "dispatcher_binding": "orchestrator-hosted",
    "interaction_mode": "route",
}
_NO_BLOCK = object()
_NO_LAUNCH = object()


def _manage_report(mode: Optional[str]) -> Dict[str, Any]:
    """A valid manage report whose launch section recorded every role chat
    of the fixture under ``mode`` (None: the key is absent, which is route)."""
    roles: Dict[str, Any] = {}
    bindings: Dict[str, Any] = {}
    models: Dict[str, Any] = {}
    for role_id, actor in ACTORS.items():
        roles[role_id] = {
            "session_id": SESSION[role_id],
            "model": MODEL,
            "activation": "verified",
            "attempts": 1,
            "detail": f"ACTIVATED | {actor}",
        }
        bindings[role_id] = {
            INSTALLATION: {
                "status": "active",
                "actor_id": actor,
                "profile_path": f".agents/team/{role_id}/profile.md",
            }
        }
        models[role_id] = MODEL
    launch: Dict[str, Any] = {
        "binding": "orchestrator-hosted",
        "models": models,
        "roles": roles,
    }
    if mode is not None:
        launch["interaction_mode"] = mode
    return {
        "schema_version": "1.1.0",
        "report_type": "manage",
        "project_id": PROJECT_ID,
        "installation_id": INSTALLATION,
        "harness_id": "claude-code",
        "actor_id": DISPATCHER,
        "run_id": RUN_ID,
        "init_run_id": "init-wave-u-1",
        "status": "awaiting_decision",
        "git_state": {"is_clean": True, "commit_sha": "unknown", "branch": "dev"},
        "scenario": {
            "profile": "active_development",
            "collaboration_model": "quad",
            "verification_policy": "strict_independent",
            "unresolved_questions": [],
        },
        "roles": {"preserved": [], "created": list(ACTORS), "adapted": [], "archived": []},
        "bindings": bindings,
        "launch": launch,
    }


def _store_launch(root: Path, report: Dict[str, Any]) -> None:
    reports = root / ".agents" / "reports" / INSTALLATION / "manage"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "manage-1.json").write_text(json.dumps(report), encoding="utf-8")
    (reports / "latest.json").write_text(
        json.dumps(
            {
                "run_id": report["run_id"],
                "status": report["status"],
                "created_at": "2026-12-09T00:00:00Z",
                "report_type": "manage",
                "installation_id": INSTALLATION,
                "path": "manage-1.json",
            }
        ),
        encoding="utf-8",
    )


def _build_repo(
    root: Path,
    *,
    relay: Any = "enabled",
    block: Any = CHAIN,
    launch: Any = "chain",
    delegation_level: Any = "controlled",
) -> None:
    """The Wave S fixture plus the intake dispatcher, an orchestration block
    on the installation and a manage report that launched every role chat.
    ``launch=None`` stores no report; ``launch="absent"`` stores a report
    whose launch section names no mode."""
    base._build_repo(
        root,
        handoff_relay=relay,
        delegation_level=delegation_level,
        skills=["python-pro"],
    )
    path = root / base.REGISTRY_REL
    registry = json.loads(path.read_text(encoding="utf-8"))
    registry["roles"][DISPATCHER_ROLE] = {
        "bindings": {
            INSTALLATION: {
                "actor_id": DISPATCHER,
                "status": "active",
                "profile_path": PROFILE_DISPATCHER,
            }
        }
    }
    if block is not _NO_BLOCK:
        registry["installations"][INSTALLATION]["orchestration"] = block
    base._write_text(path, json.dumps(registry, indent=2) + "\n")
    base._write_text(root / PROFILE_DISPATCHER, base._profile_text(DISPATCHER_ROLE, DISPATCHER))
    if launch is not None:
        _store_launch(root, _manage_report(None if launch == "absent" else launch))


class _RelayCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="wave_u_relay_")).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def _run(self, *args: str):
        return base._run_cli(list(args), cwd=self.root)

    def _send(self, *extra: str, actor: str = BETA, to: str = "agent-alpha"):
        return self._run(
            "send",
            "--from-actor",
            actor,
            "--to-role",
            to,
            "--subject",
            "Wave U packet",
            "--body",
            "body text",
            "--json",
            *extra,
        )

    def _refused(self, res, reason: str) -> None:
        """A refusal is exit code 2 with its reason in the envelope on stderr
        (a parser error is also exit code 2, but prints no envelope)."""
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        self.assertIn(f"[{REFUSED}] ", res.stderr)
        self.assertIn(reason, res.stderr)

    def _packet(self, res, role: str = "agent-alpha") -> Dict[str, Any]:
        """The single packet a successful send wrote into ``role``'s inbox."""
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        files = self._inbox(role)
        self.assertEqual(len(files), 1, [p.name for p in files])
        return json.loads(files[0].read_text(encoding="utf-8"))

    def _inbox(self, role: str) -> List[Path]:
        directory = self.root / ".agents" / "handoffs" / role / "inbox"
        return sorted(directory.glob("*.json")) if directory.is_dir() else []

    def _tree(self) -> List[str]:
        return sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))


def _roster(entries: Sequence[Dict[str, str]] = PEER_ROSTER) -> str:
    return json.dumps(list(entries))


class TestPacketKinds(_RelayCase):
    def test_a_plain_send_is_the_wave_s_packet(self) -> None:
        _build_repo(self.root)

        packet = self._packet(self._send())

        self.assertEqual(set(packet), base.EXPECTED_PACKET_KEYS)
        self.assertEqual(packet["kind"], "handoff")
        self.assertEqual(packet["authority"], "notify_only")

    def test_an_escalation_stops_the_dispatcher_under_notify_only(self) -> None:
        _build_repo(self.root, delegation_level="autonomous")

        packet = self._packet(
            self._send("--kind", "escalation", "--attempt", "4", to=DISPATCHER_ROLE),
            role=DISPATCHER_ROLE,
        )

        self.assertEqual(packet["kind"], "escalation")
        self.assertEqual(packet["to"], {"role": DISPATCHER_ROLE})
        self.assertEqual(packet["authority"], "notify_only")
        self.assertEqual(packet["attempt"], 4)
        self.assertNotIn("roster", packet)
        self.assertNotIn("mode", packet)

    def test_an_escalation_to_another_role_is_refused_and_writes_nothing(self) -> None:
        _build_repo(self.root)
        before = self._tree()

        res = self._send("--kind", "escalation", actor=ALPHA, to="agent-beta")

        self._refused(res, "--kind escalation addresses the intake dispatcher only")
        self.assertIn(DISPATCHER_ROLE, res.stderr)
        self.assertEqual(self._tree(), before)

    def test_an_escalation_carries_no_roster(self) -> None:
        _build_repo(self.root)

        res = self._send("--kind", "escalation", "--roster", _roster(), to=DISPATCHER_ROLE)

        self._refused(res, "--kind escalation carries no roster")

    def test_a_rework_from_a_peer_rides_a_roster_and_its_attempt(self) -> None:
        _build_repo(self.root)

        packet = self._packet(self._send("--kind", "rework", "--attempt", "2", "--roster", _roster()))
        bare = self._send("--kind", "rework", "--attempt", "2")
        unnumbered = self._send("--kind", "rework", "--roster", _roster())

        self.assertEqual(packet["kind"], "rework")
        self.assertEqual(packet["attempt"], 2)
        self.assertEqual(packet["roster"], PEER_ROSTER)
        self.assertEqual(packet["authority"], "notify_only")
        self._refused(
            bare,
            "--kind rework from a role that is not the dispatcher requires --roster",
        )
        self._refused(unnumbered, "--kind rework requires --attempt")

    def test_the_dispatcher_sends_a_rework_to_a_launched_role_without_a_roster(self) -> None:
        _build_repo(self.root)

        packet = self._packet(self._send("--kind", "rework", "--attempt", "2", actor=DISPATCHER))

        self.assertEqual(packet["kind"], "rework")
        self.assertEqual(packet["attempt"], 2)
        self.assertEqual(packet["from"]["role"], DISPATCHER_ROLE)
        self.assertNotIn("roster", packet)

    def test_the_fourth_fix_round_is_refused_with_the_escalation_as_next_step(self) -> None:
        _build_repo(self.root)
        fourth = []

        for actor, extra in ((BETA, ("--roster", _roster())), (DISPATCHER, ())):
            res = self._send("--kind", "rework", "--attempt", "4", *extra, actor=actor)
            self._refused(res, "--attempt exceeds the fix budget")
            fourth.append(res)
        last = self._packet(self._send("--kind", "rework", "--attempt", "3", actor=DISPATCHER))
        overflow = self._packet(
            self._send("--kind", "escalation", "--attempt", "4", to=DISPATCHER_ROLE),
            role=DISPATCHER_ROLE,
        )

        for res in fourth:
            self.assertIn("escalation", res.stderr)
        self.assertEqual(last["attempt"], 3)
        self.assertEqual(overflow["attempt"], 4)

    def test_an_attempt_rides_a_rework_or_an_escalation_never_a_handoff(self) -> None:
        # The first packet of a task is not a fix round: an attempt on it
        # would silently spend the budget before the first verdict.
        _build_repo(self.root)
        before = self._tree()

        res = self._send("--attempt", "1", actor=DISPATCHER)

        self._refused(res, "--attempt rides a rework or an escalation")
        self.assertEqual(self._tree(), before)

    def test_an_attempt_below_one_or_not_an_integer_is_refused(self) -> None:
        _build_repo(self.root)
        before = self._tree()

        for raw in ("0", "-1", "two", "1.5"):
            with self.subTest(raw=raw):
                self._refused(
                    self._send("--kind", "rework", "--attempt", raw, actor=DISPATCHER),
                    "--attempt must be a positive integer",
                )

        self.assertEqual(self._tree(), before)

    def test_an_unknown_kind_is_refused_by_the_parser(self) -> None:
        _build_repo(self.root)

        res = self._send("--kind", "verdict", actor=DISPATCHER)

        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        self.assertIn("invalid choice", res.stderr)
        self.assertNotIn(REFUSED, res.stderr)
        self.assertEqual(self._inbox("agent-alpha"), [])


class TestRoster(_RelayCase):
    def test_roster_entries_equal_the_launch_record(self) -> None:
        _build_repo(self.root)
        drifted = [dict(PEER_ROSTER[0], session_id="sess_ffffffff-ffff-4fff-8fff-ffffffffffff")]
        drifted.append(PEER_ROSTER[1])

        res = self._send("--roster", _roster(drifted), actor=DISPATCHER)
        packet = self._packet(self._send("--roster", _roster(), actor=DISPATCHER))

        self._refused(res, "--roster session id differs from the launch record")
        self.assertIn("agent-alpha", res.stderr)
        self.assertIn("sess_ffffffff-ffff-4fff-8fff-ffffffffffff", res.stderr)
        self.assertEqual(packet["roster"], PEER_ROSTER)

    def test_the_target_is_a_roster_member(self) -> None:
        _build_repo(self.root)
        only_beta = [PEER_ROSTER[1]]

        res = self._send("--roster", _roster(only_beta), actor=DISPATCHER)
        packet = self._packet(
            self._send("--roster", _roster(only_beta), actor=DISPATCHER, to="agent-beta"),
            role="agent-beta",
        )

        self._refused(res, "--to-role is not a member of --roster")
        self.assertIn("agent-alpha", res.stderr)
        self.assertEqual(packet["to"], {"role": "agent-beta"})
        self.assertEqual(packet["roster"], only_beta)

    def test_roster_shape_is_closed_unique_and_non_empty(self) -> None:
        _build_repo(self.root)
        stale = dict(PEER_ROSTER[0], session_id="sess_ffffffff-ffff-4fff-8fff-ffffffffffff")
        bad = {
            "an object, not an array": '{"role": "agent-alpha"}',
            "empty": "[]",
            "an entry with an extra key": _roster([dict(PEER_ROSTER[0], extra="x")]),
            "an entry without a session id": '[{"role": "agent-alpha"}]',
            "an entry without a role": _roster([{"session_id": SESSION["agent-alpha"]}]),
            "a role named twice": _roster([PEER_ROSTER[0], PEER_ROSTER[0]]),
            "not JSON": '[{"role": ',
            "an unregistered role": _roster([dict(PEER_ROSTER[0], role="agent-ghost")]),
            "a role that was not launched": _roster([stale]),
        }

        for label, raw in bad.items():
            with self.subTest(label=label):
                self._refused(self._send("--roster", raw, actor=DISPATCHER), "--roster")

        # Each malformed shape is refused by its own guard, in its own words.
        reasons = {
            "an object, not an array": "--roster must be a non-empty JSON array",
            "empty": "--roster must be a non-empty JSON array",
            "not JSON": "--roster is not valid JSON",
            "an entry with an extra key": "--roster entry 0 must be an object",
            "an entry without a session id": "--roster entry 0 must be an object",
            "an entry without a role": "--roster entry 0 must be an object",
            "a role named twice": "--roster names role 'agent-alpha' twice",
            "an unregistered role": "unknown role for --roster entry",
            "a role that was not launched": "--roster session id differs from the launch record",
        }
        self.assertEqual(set(reasons), set(bad))
        for label, reason in reasons.items():
            with self.subTest(label=label):
                self._refused(
                    self._send("--roster", bad[label], actor=DISPATCHER), reason
                )
        ghost = self._send("--roster", bad["an unregistered role"], actor=DISPATCHER)
        self.assertIn("agent-ghost", ghost.stderr)
        self.assertEqual(self._inbox("agent-alpha"), [])
        self.assertEqual(self._inbox("agent-beta"), [])

    def test_a_roster_needs_a_launch_record(self) -> None:
        _build_repo(self.root, launch=None)

        res = self._send("--roster", _roster(), actor=DISPATCHER)

        self._refused(res, "--roster needs a manage report with a launch record")

    def test_a_roster_is_an_inline_array_or_a_path(self) -> None:
        _build_repo(self.root)
        path = self.root / "roster.json"
        path.write_text(_roster(), encoding="utf-8")

        for raw in (_roster(), str(path), "roster.json"):
            with self.subTest(raw=raw):
                shutil.rmtree(self.root / ".agents" / "handoffs", ignore_errors=True)
                packet = self._packet(self._send("--roster", raw, actor=DISPATCHER))
                self.assertEqual(packet["roster"], PEER_ROSTER)

    def test_a_roster_file_that_is_not_utf8_is_refused(self) -> None:
        _build_repo(self.root)
        path = self.root / "roster.json"
        path.write_bytes(b"\xff\xfe[]")

        res = self._send("--roster", str(path), actor=DISPATCHER)

        self._refused(res, "--roster file is not readable UTF-8")


class TestModeField(_RelayCase):
    def test_the_recorded_dispatcher_sets_the_mode_of_a_task(self) -> None:
        _build_repo(self.root)
        roster = _roster([PEER_ROSTER[0]])

        packet = self._packet(self._send("--mode", "chain", "--roster", roster, actor=DISPATCHER))

        self.assertEqual(packet["mode"], "chain")
        self.assertEqual(packet["from"]["role"], DISPATCHER_ROLE)
        self.assertEqual(packet["roster"], [PEER_ROSTER[0]])
        self.assertNotIn("attempt", packet)

    def test_a_mode_from_any_other_sender_is_refused(self) -> None:
        _build_repo(self.root)
        before = self._tree()

        for actor, to in ((ALPHA, "agent-beta"), (BETA, "agent-alpha")):
            with self.subTest(actor=actor):
                res = self._send("--mode", "chain", "--roster", _roster(), actor=actor, to=to)
                self._refused(res, "--mode is admitted from the recorded dispatcher only")

        self.assertEqual(self._tree(), before)

    def test_chain_needs_the_hosted_binding(self) -> None:
        _build_repo(self.root, block=STANDALONE_CHAIN)

        res = self._send("--mode", "chain", "--roster", _roster(), actor=DISPATCHER)
        packet = self._packet(self._send("--mode", "route", actor=DISPATCHER))

        self._refused(res, "--mode chain requires dispatcher binding 'orchestrator-hosted'")
        self.assertEqual(packet["mode"], "route")

    def test_chain_needs_a_roster(self) -> None:
        _build_repo(self.root)

        res = self._send("--mode", "chain", actor=DISPATCHER)

        self._refused(res, "--mode chain requires --roster")

    def test_the_mode_rides_a_handoff_packet_only(self) -> None:
        _build_repo(self.root)

        res = self._send("--kind", "rework", "--attempt", "2", "--mode", "chain", actor=DISPATCHER)

        self._refused(res, "--mode rides a handoff packet")

    def test_a_mode_is_a_packet_field_never_a_registry_edit(self) -> None:
        _build_repo(self.root)
        registry_path = self.root / base.REGISTRY_REL
        before = registry_path.read_bytes()

        packet = self._packet(self._send("--mode", "route", actor=DISPATCHER))

        self.assertEqual(packet["mode"], "route")
        self.assertEqual(registry_path.read_bytes(), before)

    def test_an_unknown_mode_is_refused_by_the_parser(self) -> None:
        _build_repo(self.root)

        res = self._send("--mode", "hub", "--roster", _roster(), actor=DISPATCHER)

        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        self.assertIn("invalid choice", res.stderr)
        self.assertEqual(self._inbox("agent-alpha"), [])

    def test_the_send_output_names_the_new_fields(self) -> None:
        _build_repo(self.root)
        roster = _roster([PEER_ROSTER[0]])

        chain = json.loads(
            self._send("--mode", "chain", "--roster", roster, actor=DISPATCHER).stdout
        )
        rework = json.loads(
            self._send("--kind", "rework", "--attempt", "2", actor=DISPATCHER).stdout
        )
        escalation = json.loads(self._send("--kind", "escalation", to=DISPATCHER_ROLE).stdout)

        self.assertEqual((chain["kind"], chain["mode"]), ("handoff", "chain"))
        self.assertNotIn("attempt", chain)
        self.assertEqual((rework["kind"], rework["attempt"]), ("rework", 2))
        self.assertNotIn("mode", rework)
        self.assertEqual(escalation["kind"], "escalation")

    def test_a_mode_is_refused_when_the_dispatcher_binding_is_not_active(self) -> None:
        # The helper behind rule T2: an inactive or absent binding of the
        # dispatcher role names no recorded dispatcher.
        binding = {"actor_id": DISPATCHER, "status": "inactive"}
        registry = {"roles": {DISPATCHER_ROLE: {"bindings": {INSTALLATION: binding}}}}

        self.assertIsNone(handoff_channel._recorded_dispatcher_actor(registry, INSTALLATION))
        binding["status"] = "active"
        self.assertEqual(
            handoff_channel._recorded_dispatcher_actor(registry, INSTALLATION), DISPATCHER
        )
        self.assertIsNone(handoff_channel._recorded_dispatcher_actor(registry, "cc-other"))
        self.assertIsNone(handoff_channel._recorded_dispatcher_actor({}, INSTALLATION))
        self.assertIsNone(
            handoff_channel._recorded_dispatcher_actor({"roles": []}, INSTALLATION)
        )


class TestReadJson(_RelayCase):
    def test_read_json_prints_the_whole_packet(self) -> None:
        _build_repo(self.root)
        chain = json.loads(
            self._send(
                "--mode",
                "chain",
                "--roster",
                _roster([PEER_ROSTER[0]]),
                "--plan-ref",
                "docs/plan.md",
                actor=DISPATCHER,
            ).stdout
        )["packet_id"]
        rework = json.loads(
            self._send("--kind", "rework", "--attempt", "2", actor=DISPATCHER).stdout
        )["packet_id"]

        first = self._run("read", "--role", "agent-alpha", "--packet", chain, "--json")
        second = self._run("read", "--role", "agent-alpha", "--packet", rework, "--json")

        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        whole = json.loads(first.stdout)
        for key in base.EXPECTED_PACKET_KEYS | {"mode", "roster"}:
            self.assertIn(key, whole)
        self.assertEqual(whole["kind"], "handoff")
        self.assertEqual(whole["mode"], "chain")
        self.assertEqual(whole["roster"], [PEER_ROSTER[0]])
        self.assertEqual(whole["plan_ref"], "docs/plan.md")
        self.assertEqual(whole["authority"], "approved_plan")
        self.assertNotIn("attempt", whole)
        fix = json.loads(second.stdout)
        self.assertEqual((fix["kind"], fix["attempt"]), ("rework", 2))
        self.assertNotIn("mode", fix)

    def test_plain_read_stays_the_body_and_an_unknown_packet_is_refused(self) -> None:
        _build_repo(self.root)
        sent = json.loads(self._send().stdout)

        plain = self._run("read", "--role", "agent-alpha", "--packet", sent["packet_id"])
        unknown = self._run("read", "--role", "agent-alpha", "--packet", "h-ffffffffffff", "--json")

        self.assertEqual(plain.returncode, 0, plain.stdout + plain.stderr)
        self.assertEqual(plain.stdout, "body text\n")
        self._refused(unknown, "unknown packet")


class TestDoctorStatesTheMode(_RelayCase):
    def _doctor(self, actor: str = BETA):
        return self._run("doctor", "--from-actor", actor)

    def test_chain_launched_under_chain_is_in_sync(self) -> None:
        _build_repo(self.root)

        res = self._doctor()

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("Interaction mode: chain (installation cc-main, source: registry)", res.stdout)
        self.assertIn(
            f"Launch record: chain (run {RUN_ID}, installation cc-main) - matches the effective mode",
            res.stdout,
        )

    def test_a_launch_under_another_mode_is_reported_in_both_directions(self) -> None:
        for block, launch, effective, recorded in (
            (CHAIN, "route", "chain", "route"),
            (ROUTE, "chain", "route", "chain"),
            (CHAIN, "absent", "chain", "route"),
        ):
            with self.subTest(launch=launch, block=block["interaction_mode"]):
                _build_repo(self.root, block=block, launch=launch)
                before = self._tree()

                res = self._doctor()

                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                self.assertIn(
                    f"Interaction mode: {effective} (installation cc-main, source: registry)",
                    res.stdout,
                )
                self.assertIn(
                    f"Launch record: {recorded} (run {RUN_ID}, installation cc-main) "
                    f"- DIFFERS from the effective mode {effective}",
                    res.stdout,
                )
                self.assertEqual(self._tree(), before, "a mode difference is never repaired")

    def test_a_declared_chain_that_cannot_run_states_the_fallback(self) -> None:
        _build_repo(self.root, block=STANDALONE_CHAIN, launch="route")

        res = self._doctor()

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn(
            "Interaction mode: route (installation cc-main, source: fallback)", res.stdout
        )
        self.assertIn("interaction_mode 'chain' is ignored", res.stdout)
        self.assertNotIn("DIFFERS", res.stdout)

    def test_chain_without_a_launch_record_says_so(self) -> None:
        _build_repo(self.root, launch=None)

        res = self._doctor()

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn(
            "Launch record: none (no manage report for installation cc-main) "
            "- chain needs role chats launched under chain",
            res.stdout,
        )

    def test_an_unreadable_launch_record_is_reported_not_raised(self) -> None:
        _build_repo(self.root)
        _store_launch(self.root, dict(_manage_report("chain"), status="not-a-status"))

        res = self._doctor()

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("Interaction mode: chain (installation cc-main, source: registry)", res.stdout)
        self.assertIn("Launch record: none (the latest manage report is unreadable", res.stdout)

    def test_route_without_a_record_prints_no_launch_record_line(self) -> None:
        _build_repo(self.root, block=ROUTE, launch=None)

        res = self._doctor()

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn(
            "Interaction mode: route (installation cc-main, source: registry)", res.stdout
        )
        self.assertNotIn("Launch record:", res.stdout)

    def test_an_undeclared_mode_is_route_by_default(self) -> None:
        _build_repo(self.root, block=_NO_BLOCK, launch=None)

        res = self._doctor()

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn(
            "Interaction mode: route (installation cc-main, source: default)", res.stdout
        )
        self.assertNotIn("Launch record:", res.stdout)

    def test_an_unresolved_actor_states_the_mode_as_unknown(self) -> None:
        _build_repo(self.root)

        res = self._doctor(actor=base.UNKNOWN_ACTOR)

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("Interaction mode: unknown (actor unresolved)", res.stdout)
        self.assertNotIn("Launch record:", res.stdout)

    def test_without_a_repository_states_the_mode_as_unknown(self) -> None:
        empty = Path(tempfile.mkdtemp(prefix="wave_u_norepo_")).resolve()
        self.addCleanup(shutil.rmtree, empty, ignore_errors=True)

        res = base._run_cli(["doctor", "--from-actor", BETA], cwd=empty)

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("Interaction mode: unknown (no registry)", res.stdout)
        self.assertNotIn("Launch record:", res.stdout)

    def test_the_mode_line_precedes_the_recorded_chats(self) -> None:
        _build_repo(self.root)

        res = self._doctor()

        lines = res.stdout.splitlines()
        binding = lines.index(
            "Dispatcher binding: orchestrator-hosted (installation cc-main, source: registry)"
        )
        mode = next(i for i, line in enumerate(lines) if line.startswith("Interaction mode:"))
        chats = next(i for i, line in enumerate(lines) if line.startswith("Recorded chats"))
        record = next(i for i, line in enumerate(lines) if line.startswith("Launch record:"))
        self.assertLess(binding, mode)
        self.assertLess(mode, chats)
        self.assertLess(chats, record)
