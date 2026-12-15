"""
Wave S lane S4 — the `zcode-session` provider and the dispatcher loop
(plan docs/superpowers/plans/2026-12-07-wave-s-native-session-orchestration.md,
section 3.6).

Sender-side verb (at-least-once: a packet is sent before it is delivered):

  python scripts/handoff_channel.py delivered --from-actor <sender actor_id> \\
      --role <to_role> --packet <id> --via zcode-session [--json]

  - the gates of `send`: relay enabled, admitted actor, registered role;
  - `--via` is required and must be a sender-side provider (closed set);
  - `zcode-session` is allowed only where the sender's installation declares
    `orchestrator-hosted`;
  - the packet must be pending in the role's inbox, addressed to that role and
    sent by the caller: only the sender marks its own packet delivered;
  - the packet file moves unchanged; the packet format is not touched.

`doctor` states the dispatcher binding of the actor's installation, the native
session provider it enables, and the chats manage launched (the `launch.roles`
of the latest manage report). Read-only in every state.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import tests.test_handoff_channel as base  # noqa: E402  (fixture helpers only)
from scripts import handoff_channel  # noqa: E402
from scripts._report_models import validate_report  # noqa: E402
from scripts.inspect_meta_project import resolve_orchestration  # noqa: E402

PROJECT_ID = base.PROJECT_ID
INSTALLATION = "cc-main"
SENDER = base.ACTOR_ALPHA
RECEIVER = base.ACTOR_BETA
TO_ROLE = "agent-beta"
MODEL = "account:plan/Model-Flash$low"
SESSION_ID = "sess_01234567-89ab-cdef-0123-456789abcdef"
REFUSED = "HANDOFF_RELAY_REFUSED"
HOSTED = {"native_orchestrator": True, "dispatcher_binding": "orchestrator-hosted"}

SKILL = REPO_ROOT / "skills" / "relay-handoff" / "SKILL.md"
LOOP = REPO_ROOT / "skills" / "relay-handoff" / "references" / "dispatcher-loop.md"
PROTOCOL = REPO_ROOT / "skills" / "relay-handoff" / "references" / "channel-protocol.md"
MANIFEST = REPO_ROOT / "templates" / "release_manifest.json"


def _set_binding(root: Path, block=HOSTED) -> None:
    """Declare the installation's orchestration block; None removes it."""
    path = root / base.REGISTRY_REL
    registry = json.loads(path.read_text(encoding="utf-8"))
    if block is None:
        registry["installations"][INSTALLATION].pop("orchestration", None)
    else:
        registry["installations"][INSTALLATION]["orchestration"] = block
    path.write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8", newline="\n")


def _send(root: Path) -> str:
    res = base._run_cli(
        [
            "send",
            "--from-actor",
            SENDER,
            "--to-role",
            TO_ROLE,
            "--subject",
            "Wave S packet",
            "--body",
            "body text",
            "--json",
        ],
        cwd=root,
    )
    if res.returncode != 0:
        raise AssertionError(f"fixture packet was not sent: {res.stdout}{res.stderr}")
    return json.loads(res.stdout)["packet_id"]


def _names(directory: Path):
    return sorted(p.name for p in directory.glob("*.json")) if directory.is_dir() else []


def _manage_report(activation="verified", session_id=SESSION_ID):
    """A valid manage report whose launch section recorded one role chat."""
    role_entry = {
        "session_id": session_id,
        "model": MODEL,
        "activation": activation,
        "attempts": 1,
        "detail": f"ACTIVATED | {RECEIVER}",
    }
    if activation == "skipped":
        role_entry["attempts"] = 0
    return {
        "schema_version": "1.1.0",
        "report_type": "manage",
        "project_id": PROJECT_ID,
        "installation_id": INSTALLATION,
        "harness_id": "claude-code",
        "actor_id": SENDER,
        "run_id": "manage-wave-s-1",
        "init_run_id": "init-wave-s-1",
        "status": "awaiting_decision",
        "git_state": {"is_clean": True, "commit_sha": "unknown", "branch": "dev"},
        "scenario": {
            "profile": "active_development",
            "collaboration_model": "quad",
            "verification_policy": "strict_independent",
            "unresolved_questions": [],
        },
        "roles": {"preserved": [], "created": [TO_ROLE], "adapted": [], "archived": []},
        "bindings": {
            TO_ROLE: {
                INSTALLATION: {
                    "status": "active",
                    "actor_id": RECEIVER,
                    "profile_path": ".agents/team/agent-beta/profile.md",
                }
            }
        },
        "launch": {
            "binding": "orchestrator-hosted",
            "models": {TO_ROLE: MODEL},
            "roles": {TO_ROLE: role_entry},
        },
    }


def _store_manage_report(root: Path, report) -> None:
    reports = root / ".agents" / "reports" / INSTALLATION / "manage"
    reports.mkdir(parents=True)
    (reports / "manage-1.json").write_text(json.dumps(report), encoding="utf-8")
    (reports / "latest.json").write_text(
        json.dumps(
            {
                "run_id": report["run_id"],
                "status": report["status"],
                "created_at": "2026-12-07T00:00:00Z",
                "report_type": "manage",
                "installation_id": INSTALLATION,
                "path": "manage-1.json",
            }
        ),
        encoding="utf-8",
    )


class TestDeliveredVerb(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="wave_s_relay_")).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        base._build_repo(self.root)  # relay enabled, both actors active
        _set_binding(self.root)
        self.inbox = self.root / ".agents" / "handoffs" / TO_ROLE / "inbox"
        self.delivered_dir = self.root / ".agents" / "handoffs" / TO_ROLE / "delivered"

    def delivered(self, packet, *, sender=SENDER, role=TO_ROLE, via="zcode-session"):
        args = ["delivered", "--from-actor", sender, "--role", role, "--packet", packet]
        if via is not None:
            args += ["--via", via]
        return base._run_cli(args, cwd=self.root)

    def _one_pending(self, packet):
        pending = _names(self.inbox)
        self.assertEqual(len(pending), 1, f"fixture: expected one pending packet, got {pending}")
        self.assertIn(packet, pending[0])
        return self.inbox / pending[0]

    def test_moves_the_packet_unchanged_and_writes_nothing_else(self):
        packet = _send(self.root)
        source = self._one_pending(packet)
        before = source.read_bytes()

        res = self.delivered(packet)

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn(f"[OK] Packet {packet} delivered via zcode-session", res.stdout)
        self.assertEqual(_names(self.inbox), [])
        target = self.delivered_dir / source.name
        self.assertTrue(target.is_file())
        self.assertEqual(target.read_bytes(), before, "the packet file must move unchanged")
        handoffs = self.root / ".agents" / "handoffs"
        self.assertEqual(
            [p.relative_to(handoffs).as_posix() for p in handoffs.rglob("*") if p.is_file()],
            [f"{TO_ROLE}/delivered/{source.name}"],
        )

    def test_json_output_names_the_packet_and_the_provider(self):
        packet = _send(self.root)

        res = self.delivered(packet)

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertNotIn("{", res.stdout)

        second = _send(self.root)
        second_source = self._one_pending(second)
        res_json = base._run_cli(
            [
                "delivered",
                "--from-actor",
                SENDER,
                "--role",
                TO_ROLE,
                "--packet",
                second,
                "--via",
                "zcode-session",
                "--json",
            ],
            cwd=self.root,
        )

        self.assertEqual(res_json.returncode, 0, res_json.stdout + res_json.stderr)
        data = json.loads(res_json.stdout)
        self.assertEqual(data["ok"], True)
        self.assertEqual(data["via"], "zcode-session")
        self.assertEqual(Path(data["path"]).name, second_source.name)
        self.assertEqual(Path(data["path"]).parent.name, "delivered")

    def test_via_is_required(self):
        packet = _send(self.root)
        res = self.delivered(packet, via=None)
        self.assertEqual(res.returncode, 2)
        self.assertIn("--via", res.stderr)
        self._one_pending(packet)
        self.assertFalse(self.delivered_dir.exists())

    def test_unknown_provider_is_refused_and_named(self):
        packet = _send(self.root)
        res = self.delivered(packet, via="carrier-pigeon")
        self.assertEqual(res.returncode, 2)
        self.assertIn(REFUSED, res.stderr)
        self.assertIn("zcode-session", res.stderr)
        self._one_pending(packet)
        self.assertFalse(self.delivered_dir.exists())

    def test_undeclared_binding_refuses_zcode_session(self):
        packet = _send(self.root)
        _set_binding(self.root, block=None)

        res = self.delivered(packet)

        self.assertEqual(res.returncode, 2)
        self.assertIn("requires dispatcher binding 'orchestrator-hosted'", res.stderr)
        self._one_pending(packet)
        self.assertFalse(self.delivered_dir.exists())

    def test_declared_standalone_binding_refuses_zcode_session(self):
        packet = _send(self.root)
        _set_binding(
            self.root,
            block={"native_orchestrator": True, "dispatcher_binding": "standalone"},
        )

        res = self.delivered(packet)

        self.assertEqual(res.returncode, 2)
        self.assertIn("requires dispatcher binding 'orchestrator-hosted'", res.stderr)
        self._one_pending(packet)

    def test_unknown_packet_is_refused(self):
        packet = _send(self.root)
        res = self.delivered("h-000000000000")
        self.assertEqual(res.returncode, 2)
        self.assertIn(REFUSED, res.stderr)
        self.assertIn("unknown packet", res.stderr)
        self._one_pending(packet)
        self.assertFalse(self.delivered_dir.exists())

    def test_already_delivered_is_refused_once(self):
        packet = _send(self.root)
        first = self.delivered(packet)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)

        again = self.delivered(packet)

        self.assertEqual(again.returncode, 2)
        self.assertIn("already delivered", again.stderr)
        self.assertEqual(_names(self.inbox), [])
        self.assertEqual(len(_names(self.delivered_dir)), 1)

    def test_only_the_sender_marks_it_delivered(self):
        packet = _send(self.root)

        res = self.delivered(packet, sender=RECEIVER)  # admitted, not the sender

        self.assertEqual(res.returncode, 2)
        self.assertIn("only the sender", res.stderr)
        self._one_pending(packet)
        self.assertFalse(self.delivered_dir.exists())

    def test_packet_kept_in_another_role_s_inbox_is_refused(self):
        packet = _send(self.root)

        res = self.delivered(packet, role="agent-alpha")

        self.assertEqual(res.returncode, 2)
        self.assertIn("unknown packet", res.stderr)
        self._one_pending(packet)

    def test_tampered_addressee_is_refused(self):
        packet = _send(self.root)
        source = self._one_pending(packet)
        data = json.loads(source.read_text(encoding="utf-8"))
        data["to"]["role"] = "agent-alpha"
        source.write_text(json.dumps(data, indent=2), encoding="utf-8")

        res = self.delivered(packet)

        self.assertEqual(res.returncode, 2)
        self.assertIn("only the sender", res.stderr)
        self._one_pending(packet)

    def test_relay_disabled_refuses_and_moves_nothing(self):
        packet = _send(self.root)
        base._build_repo(self.root, handoff_relay="disabled")
        _set_binding(self.root)

        res = self.delivered(packet)

        self.assertEqual(res.returncode, 2)
        self.assertIn("not enabled", res.stderr)
        self._one_pending(packet)
        self.assertFalse(self.delivered_dir.exists())

    def test_unadmitted_sender_is_refused(self):
        packet = _send(self.root)
        base._build_repo(self.root, alpha_status="inactive")
        _set_binding(self.root)

        res = self.delivered(packet)

        self.assertEqual(res.returncode, 2)
        self.assertIn(REFUSED, res.stderr)
        self._one_pending(packet)


class TestDoctorStatesTheNativeProvider(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="wave_s_doctor_")).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        base._build_repo(self.root)

    def _doctor(self, actor=SENDER, cwd=None, extra=()):
        return base._run_cli(
            ["doctor", "--from-actor", actor, *extra], cwd=cwd or self.root
        )

    def _tree(self):
        return sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))

    def test_fixture_reports_are_valid(self):
        self.assertEqual(validate_report(_manage_report(), expected_type="manage"), [])
        self.assertEqual(
            validate_report(_manage_report("skipped", session_id=None), expected_type="manage"),
            [],
        )
        self.assertTrue(
            validate_report(_manage_report("ok"), expected_type="manage"),
            "fixture: activation 'ok' must be invalid",
        )

    def test_binding_present_names_provider_and_recorded_chats(self):
        _set_binding(self.root)
        _store_manage_report(self.root, _manage_report())

        res = self._doctor()

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn(
            "Dispatcher binding: orchestrator-hosted (installation cc-main, source: registry)",
            res.stdout,
        )
        self.assertIn("Native session provider: zcode-session", res.stdout)
        self.assertIn("Recorded chats (latest manage report, installation cc-main):", res.stdout)
        self.assertIn(f"{TO_ROLE}  {SESSION_ID}  verified", res.stdout)

    def test_skipped_role_is_listed_without_a_chat(self):
        _set_binding(self.root)
        _store_manage_report(self.root, _manage_report("skipped", session_id=None))

        res = self._doctor()

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn(f"{TO_ROLE}  (no chat: skipped)", res.stdout)
        self.assertNotIn(SESSION_ID, res.stdout)

    def test_binding_absent_states_standalone_and_no_provider(self):
        res = self._doctor()

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn(
            "Dispatcher binding: standalone (installation cc-main, source: default)", res.stdout
        )
        self.assertIn("Native session provider: none", res.stdout)
        self.assertNotIn("zcode-session", res.stdout)
        self.assertIn("Recorded chats: none", res.stdout)

    def test_unreadable_launch_report_is_reported_not_raised(self):
        _set_binding(self.root)
        _store_manage_report(self.root, _manage_report("ok"))

        res = self._doctor()

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("Native session provider: zcode-session", res.stdout)
        self.assertIn("Recorded chats: none", res.stdout)
        self.assertNotIn(SESSION_ID, res.stdout)

    def test_unresolved_actor_states_unknown(self):
        res = self._doctor(actor=base.UNKNOWN_ACTOR)

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("Dispatcher binding: unknown", res.stdout)
        self.assertIn("Native session provider: none", res.stdout)
        self.assertIn("Recorded chats: none", res.stdout)

    def test_without_a_repository_states_unknown(self):
        empty = Path(tempfile.mkdtemp(prefix="wave_s_norepo_")).resolve()
        self.addCleanup(shutil.rmtree, empty, ignore_errors=True)

        walked = self._doctor(cwd=empty)
        explicit = self._doctor(cwd=empty, extra=["--repo-root", str(empty)])

        for res in (walked, explicit):
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("Dispatcher binding: unknown", res.stdout)
            self.assertIn("Recorded chats: none", res.stdout)

    def test_doctor_creates_no_files(self):
        _set_binding(self.root)
        _store_manage_report(self.root, _manage_report())
        before = self._tree()

        res = self._doctor()

        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(self._tree(), before)
        self.assertFalse((self.root / ".agents" / "handoffs").exists())


class TestBindingReadAgreesWithInspector(unittest.TestCase):
    """The relay tool must read the declared binding exactly as the inspector
    does (resolve_orchestration is the published reading)."""

    SHAPES = [
        {},
        {"cc-main": {}},
        {"cc-main": {"orchestration": None}},
        {"cc-main": {"orchestration": "x"}},
        {"cc-main": {"orchestration": {"dispatcher_binding": "bogus"}}},
        {"cc-main": {"orchestration": {"dispatcher_binding": "standalone"}}},
        {"cc-main": {"orchestration": HOSTED}},
    ]

    def test_same_answer_as_the_inspector(self):
        for installations in self.SHAPES:
            expected = resolve_orchestration(installations, INSTALLATION)
            binding, source = handoff_channel._declared_dispatcher_binding(
                {"installations": installations}, INSTALLATION
            )
            if expected is None:  # the installation itself does not resolve
                self.assertEqual((binding, source), ("standalone", "default"), installations)
            elif expected["dispatcher_binding_source"] == "invalid":
                self.assertEqual((binding, source), ("invalid", "invalid"), installations)
            else:
                self.assertEqual(
                    (binding, source),
                    (expected["dispatcher_binding"], expected["dispatcher_binding_source"]),
                    installations,
                )

    def test_missing_installations_never_read_as_hosted(self):
        for registry in ({}, {"installations": None}, {"installations": ["cc-main"]}):
            binding, source = handoff_channel._declared_dispatcher_binding(registry, INSTALLATION)
            self.assertEqual((binding, source), ("standalone", "default"), registry)
        binding, _ = handoff_channel._declared_dispatcher_binding(
            {"installations": {"cc-main": {"orchestration": HOSTED}}},
            "nowhere",
        )
        self.assertEqual(binding, "standalone")

    def test_sender_side_providers_are_a_closed_tuple(self):
        self.assertEqual(
            handoff_channel.SENDER_DELIVERY_PROVIDERS,
            ("zcode-session", "antigravity-agentapi"),
        )


class TestRelaySkillWaveS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SKILL.read_text(encoding="utf-8")
        cls.lines = cls.text.splitlines()

    def test_provider_catalog_names_the_native_provider(self):
        for phrase in ("`zcode-session`", "`orchestrator-hosted`", "`references/dispatcher-loop.md`"):
            self.assertIn(phrase, self.text)

    def test_every_sender_side_provider_is_named(self):
        for provider in handoff_channel.SENDER_DELIVERY_PROVIDERS:
            self.assertIn(f"`{provider}`", self.text)

    def test_sender_marks_delivery_after_pushing_the_text(self):
        heading = next(
            i for i, line in enumerate(self.lines) if line.startswith("#") and "zcode-session" in line
        )
        push = next(i for i, line in enumerate(self.lines) if "`SendToSession`" in line and i > heading)
        mark = next(i for i, line in enumerate(self.lines) if "handoff_channel.py delivered --from-actor" in line)
        self.assertLess(heading, push)
        self.assertLess(push, mark)
        self.assertIn("--via zcode-session", self.lines[mark])
        self.assertIn("sent before it is delivered", self.text)
        self.assertIn("only the sender", self.text)


class TestDispatcherLoopReference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = LOOP.read_text(encoding="utf-8")

    def _assert_phrases(self, phrases):
        for phrase in phrases:
            self.assertIn(phrase, self.text, f"dispatcher-loop.md must contain {phrase!r}")

    def test_names_its_preconditions(self):
        self._assert_phrases(("`orchestrator-hosted`", "`handoff_relay`", "handoff_channel.py doctor"))

    def test_describes_the_loop_with_every_tool_and_verb(self):
        self._assert_phrases(
            (
                "handoff_channel.py send",
                "`SendToSession`",
                "`WaitSessions`",
                "`ReadSession`",
                "handoff_channel.py delivered --from-actor",
                "--via zcode-session",
            )
        )

    def test_wait_budget_and_escalation(self):
        self._assert_phrases(("5 waits × 5 minutes", "`needs_attention`", "продолжай", "`CronCreate`"))

    def test_rules_keep_the_human_gates(self):
        self._assert_phrases(
            (
                "one task in flight",
                "never sent role to role",
                "never approve a permission for another chat",
                "`summary`",
            )
        )


class TestProviderTableAndManifest(unittest.TestCase):
    def test_provider_table_lists_zcode_session(self):
        rows = [line for line in PROTOCOL.read_text(encoding="utf-8").splitlines() if line.startswith("|")]
        self.assertTrue(any(row.startswith("| `zcode-session` |") for row in rows))

    def test_manifest_declares_the_loop_reference(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        by_path = {c["path"]: c for c in manifest["components"]}
        loop = by_path["skills/relay-handoff/references/dispatcher-loop.md"]
        self.assertEqual(loop["kind"], "resource")
        self.assertEqual(loop["requires"], ["skills/relay-handoff/SKILL.md"])
        self.assertIn(
            "skills/relay-handoff/references/dispatcher-loop.md",
            by_path["skills/relay-handoff/SKILL.md"]["requires"],
        )

    def test_manifest_declares_the_report_dependency_of_the_relay_tool(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        tool = next(c for c in manifest["components"] if c["path"] == "scripts/handoff_channel.py")
        self.assertIn("scripts/_report_intake.py", tool["requires"])


if __name__ == "__main__":
    unittest.main()
