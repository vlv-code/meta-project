"""
Wave S lane S1 — report engine contracts
(plan docs/superpowers/plans/2026-12-07-wave-s-native-session-orchestration.md,
sections 3.2 and 3.5). Everything here is additive: reports created before the
wave stay valid.

Init report (both optional):
  environment.capabilities.native_sessions
      {"status": "available" | "unavailable" | "untested", "detail": "<text>"}
      status "available" requires a non-empty "detail".
  recommendations_for_manage.dispatcher_binding
      "standalone" | "orchestrator-hosted"; "orchestrator-hosted" is legal only
      when native_sessions.status is "available" in the same report.

Manage report (optional):
  launch = {
    "binding": "orchestrator-hosted",
    "models": {"<role_id>": "<model id>"},
    "roles": {"<role_id>": {"session_id", "model", "activation", "attempts", "detail"}},
  }
  Closed key sets, activation enum, session-id pattern, model ids equal to the
  defaults, every launched role bound on the report's installation.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import _common, _report_models, verify_identity  # noqa: E402
from scripts._report_models import validate_report  # noqa: E402

ABSENT = object()
PROJECT_ID = "acme/app"
INSTALLATION = "zc-main"
ACTOR = f"{PROJECT_ID}::zcode::{INSTALLATION}::agent-dev-lead"
ROLE = "agent-dev-lead"
SESSION_ID = "sess_01234567-89ab-cdef-0123-456789abcdef"
MODEL = "account:plan/Model-Flash$low"
SCENARIO = {
    "profile": "active_development",
    "collaboration_model": "quad",
    "verification_policy": "strict_independent",
    "unresolved_questions": [],
}
GIT_STATE = {"is_clean": True, "commit_sha": "unknown", "branch": "dev"}


def _init_report(capabilities=ABSENT, binding=ABSENT):
    report = {
        "schema_version": "1.1.0",
        "report_type": "init",
        "project_id": PROJECT_ID,
        "installation_id": INSTALLATION,
        "harness_id": "zcode",
        "actor_id": ACTOR,
        "run_id": "init-wave-s-1",
        "status": "awaiting_decision",
        "git_state": dict(GIT_STATE),
        "scenario": dict(SCENARIO),
        "next_step_readiness": {"ready": True},
    }
    if capabilities is not ABSENT:
        report["environment"] = {"capabilities": capabilities}
    if binding is not ABSENT:
        report["recommendations_for_manage"] = {
            "target_topology": "quad",
            "dispatcher_binding": binding,
        }
    return report


def _native(status="available", detail="zcode: ListProjects, CreateSession"):
    capability = {"status": status}
    if detail is not ABSENT:
        capability["detail"] = detail
    return capability


def _manage_report(launch=ABSENT):
    report = {
        "schema_version": "1.1.0",
        "report_type": "manage",
        "project_id": PROJECT_ID,
        "installation_id": INSTALLATION,
        "harness_id": "zcode",
        "actor_id": ACTOR,
        "run_id": "manage-wave-s-1",
        "init_run_id": "init-wave-s-1",
        "status": "awaiting_decision",
        "git_state": dict(GIT_STATE),
        "scenario": dict(SCENARIO),
        "roles": {"preserved": [], "created": [ROLE], "adapted": [], "archived": []},
        "bindings": {
            ROLE: {
                INSTALLATION: {
                    "status": "active",
                    "actor_id": f"{PROJECT_ID}::zcode::{INSTALLATION}::{ROLE}",
                    "profile_path": ".agents/team/agent-dev-lead/profile.md",
                }
            }
        },
    }
    if launch is not ABSENT:
        report["launch"] = launch
    return report


def _launch(**overrides):
    """A valid launch section; overrides patch it (role_* patch the role entry,
    a value of ABSENT removes the key)."""
    role_entry = {
        "session_id": SESSION_ID,
        "model": MODEL,
        "activation": "verified",
        "attempts": 1,
        "detail": "ACTIVATED | acme/app::zcode::zc-main::agent-dev-lead",
    }
    launch = {
        "binding": "orchestrator-hosted",
        "models": {ROLE: MODEL},
        "roles": {ROLE: role_entry},
    }
    for key, value in overrides.items():
        target = role_entry if key.startswith("role_") else launch
        name = key[5:] if key.startswith("role_") else key
        if value is ABSENT:
            target.pop(name, None)
        else:
            target[name] = value
    return launch


def _errors(report, expected_type):
    return validate_report(report, expected_type=expected_type)


def _named(errors, *needles):
    return [err for err in errors if all(needle in err for needle in needles)]


class TestNativeSessionsCapability(unittest.TestCase):
    def test_absent_and_old_style_reports_pass(self):
        self.assertEqual(_errors(_init_report(), "init"), [])
        self.assertEqual(
            _errors(_init_report({"hooks": {"status": "unavailable"}}), "init"), []
        )

    def test_every_valid_status_passes(self):
        for status in ("available", "unavailable", "untested"):
            with self.subTest(status=status):
                errors = _errors(_init_report({"native_sessions": _native(status)}), "init")
                self.assertEqual(errors, [])

    def test_other_capabilities_are_not_policed(self):
        errors = _errors(_init_report({"hooks": {"status": "whatever"}}), "init")
        self.assertEqual(errors, [])

    def test_non_object_is_refused_and_named(self):
        for value in ("available", True, ["available"], None):
            with self.subTest(value=value):
                errors = _errors(_init_report({"native_sessions": value}), "init")
                self.assertTrue(_named(errors, "native_sessions"), errors)

    def test_invalid_status_is_refused_and_named(self):
        errors = _errors(_init_report({"native_sessions": _native("ready")}), "init")
        self.assertTrue(_named(errors, "native_sessions", "status"), errors)

    def test_available_requires_a_non_empty_detail(self):
        for detail in (ABSENT, "", "   ", 5, None):
            with self.subTest(detail=detail):
                errors = _errors(
                    _init_report({"native_sessions": _native("available", detail)}), "init"
                )
                self.assertTrue(_named(errors, "native_sessions", "detail"), errors)
        self.assertEqual(
            _errors(_init_report({"native_sessions": _native("unavailable", ABSENT)}), "init"),
            [],
        )


class TestDispatcherBindingRecommendation(unittest.TestCase):
    def test_valid_pairs_pass(self):
        cases = [
            ({"native_sessions": _native("available")}, "orchestrator-hosted"),
            ({"native_sessions": _native("available")}, "standalone"),
            ({"native_sessions": _native("unavailable")}, "standalone"),
            ({"hooks": {"status": "available"}}, "standalone"),
            (ABSENT, "standalone"),
        ]
        for capabilities, binding in cases:
            with self.subTest(capabilities=capabilities, binding=binding):
                self.assertEqual(_errors(_init_report(capabilities, binding), "init"), [])

    def test_invalid_value_is_refused_and_named(self):
        for binding in ("hosted", "ORCHESTRATOR-HOSTED", "", True, None):
            with self.subTest(binding=binding):
                errors = _errors(
                    _init_report({"native_sessions": _native("available")}, binding), "init"
                )
                self.assertTrue(
                    _named(errors, "recommendations_for_manage.dispatcher_binding"), errors
                )

    def test_orchestrator_hosted_requires_the_observed_capability(self):
        # The capability counts as observed only under its own key: a status
        # sitting directly on environment.capabilities is not an observation.
        for capabilities in (
            ABSENT,
            {"native_sessions": _native("unavailable")},
            {"native_sessions": _native("untested")},
            {"native_sessions": "available"},
            {"native_sessions": None},
            {"hooks": {}},
            _native("available"),
        ):
            with self.subTest(capabilities=capabilities):
                errors = _errors(_init_report(capabilities, "orchestrator-hosted"), "init")
                self.assertTrue(_named(errors, "orchestrator-hosted", "native_sessions"), errors)


class TestLaunchSection(unittest.TestCase):
    def test_valid_launch_and_absent_launch_pass(self):
        self.assertEqual(_errors(_manage_report(), "manage"), [])
        self.assertEqual(_errors(_manage_report(_launch()), "manage"), [])
        # A skipped role was never launched: no chat, hence no session id.
        self.assertEqual(
            _errors(_manage_report(_launch(role_activation="skipped", role_session_id=ABSENT)), "manage"),
            [],
        )
        self.assertEqual(
            _errors(_manage_report(_launch(role_activation="skipped", role_session_id=None)), "manage"),
            [],
        )
        errors = _errors(_manage_report(_launch(role_activation="skipped")), "manage")
        self.assertTrue(_named(errors, ROLE, "session_id"), errors)

    def test_non_object_is_refused_and_named(self):
        for value in ("yes", [], True, "orchestrator-hosted"):
            with self.subTest(value=value):
                errors = _errors(_manage_report(value), "manage")
                self.assertTrue(_named(errors, "launch"), errors)

    def test_binding_other_than_orchestrator_hosted_is_refused(self):
        for binding in ("standalone", "hosted", "", None):
            with self.subTest(binding=binding):
                errors = _errors(_manage_report(_launch(binding=binding)), "manage")
                self.assertTrue(_named(errors, "launch.binding"), errors)
        errors = _errors(_manage_report(_launch(binding=ABSENT)), "manage")
        self.assertTrue(_named(errors, "launch.binding"), errors)

    def test_unknown_keys_are_refused_at_both_levels(self):
        errors = _errors(_manage_report(_launch(extra="x")), "manage")
        self.assertTrue(_named(errors, "launch", "extra"), errors)
        errors = _errors(_manage_report(_launch(role_extra="x")), "manage")
        self.assertTrue(_named(errors, ROLE, "extra"), errors)

    def test_activation_enum(self):
        for activation in ("verified", "needs_attention", "failed", "skipped"):
            with self.subTest(activation=activation):
                launch = _launch(role_activation=activation)
                if activation == "skipped":
                    launch["roles"][ROLE].pop("session_id")
                self.assertEqual(_errors(_manage_report(launch), "manage"), [])
        for activation in ("ok", "VERIFIED", "", None, 1):
            with self.subTest(activation=activation):
                errors = _errors(_manage_report(_launch(role_activation=activation)), "manage")
                self.assertTrue(_named(errors, ROLE, "activation"), errors)

    def test_session_id_pattern_and_presence(self):
        for session_id in (SESSION_ID, "session_abc.DEF-123"):
            with self.subTest(session_id=session_id):
                self.assertEqual(
                    _errors(_manage_report(_launch(role_session_id=session_id)), "manage"), []
                )
        for session_id in ("", "abc", "sess_", "sess_has space", 5, None, ABSENT):
            with self.subTest(session_id=session_id):
                errors = _errors(_manage_report(_launch(role_session_id=session_id)), "manage")
                self.assertTrue(_named(errors, ROLE, "session_id"), errors)

    def test_model_ids(self):
        for model in ("", "   ", " padded", "padded ", 5, None, "x" * 4097):
            with self.subTest(model=model):
                errors = _errors(_manage_report(_launch(models={ROLE: model}, role_model=model)), "manage")
                self.assertTrue(errors, f"model id {model!r} must be refused")
        self.assertEqual(
            _errors(_manage_report(_launch(models={ROLE: "x" * 4096}, role_model="x" * 4096)), "manage"),
            [],
        )
        for models in ({}, "a=b", [MODEL], None, {"": MODEL}, {5: MODEL}):
            with self.subTest(models=models):
                errors = _errors(_manage_report(_launch(models=models)), "manage")
                self.assertTrue(_named(errors, "launch.models"), errors)

    def test_role_model_equals_the_default(self):
        errors = _errors(_manage_report(_launch(role_model="account:plan/Other")), "manage")
        self.assertTrue(_named(errors, ROLE, "model"), errors)

    def test_models_and_roles_cover_the_same_roles(self):
        other = "agent-quality-guardian"
        launch = _launch()
        launch["models"][other] = MODEL
        errors = _errors(_manage_report(launch), "manage")
        self.assertTrue(_named(errors, "launch.models", "launch.roles"), errors)
        launch = _launch()
        launch["roles"][other] = dict(launch["roles"][ROLE])
        errors = _errors(_manage_report(launch), "manage")
        self.assertTrue(_named(errors, "launch.models", "launch.roles"), errors)

    def test_every_launched_role_is_bound_on_this_installation(self):
        other = "agent-quality-guardian"
        launch = _launch()
        launch["models"][other] = MODEL
        launch["roles"][other] = dict(launch["roles"][ROLE])
        errors = _errors(_manage_report(launch), "manage")
        self.assertTrue(_named(errors, other, "bindings"), errors)

    def test_attempts(self):
        for attempts in (1, 3, 0, ABSENT):
            with self.subTest(attempts=attempts):
                self.assertEqual(
                    _errors(
                        _manage_report(
                            _launch(
                                role_attempts=attempts,
                                role_activation="skipped",
                                role_session_id=ABSENT,
                            )
                        ),
                        "manage",
                    ),
                    [],
                )
        for attempts in (True, -1, "1", 1.5):
            with self.subTest(attempts=attempts):
                errors = _errors(_manage_report(_launch(role_attempts=attempts)), "manage")
                self.assertTrue(_named(errors, ROLE, "attempts"), errors)
        errors = _errors(_manage_report(_launch(role_attempts=0)), "manage")
        self.assertTrue(_named(errors, ROLE, "attempts"), errors)

    def test_the_observed_model_field_is_additive(self):
        # W10 (Assignment 53, ruling 10): observed_model — the observed
        # modelName when non-empty, else the token 'unknown'. Additive both
        # directions: absent passes (old records read as they are) and a
        # present, well-shaped value passes; the field is never equalized
        # against the requested model.
        self.assertEqual(
            _errors(_manage_report(_launch(role_observed_model="unknown")), "manage"),
            [],
        )
        self.assertEqual(
            _errors(_manage_report(_launch(role_observed_model=MODEL)), "manage"),
            [],
        )
        self.assertEqual(_errors(_manage_report(_launch()), "manage"), [])

    def test_a_malformed_observed_model_is_refused_and_named(self):
        # The defect pin: at HEAD any present observed_model is refused as an
        # unsupported field; once the field is additive, only the malformed
        # shape is refused — and the refusal names the shape, not the closed
        # key set.
        for observed in ("", "   ", " padded", "padded ", 5, None, "x" * 4097):
            with self.subTest(observed=observed):
                errors = _errors(
                    _manage_report(_launch(role_observed_model=observed)), "manage"
                )
                self.assertTrue(_named(errors, ROLE, "observed_model"), errors)
                self.assertFalse(
                    any("unsupported field" in e for e in errors),
                    f"the field must be allowed, only the shape refused: {errors}",
                )


class TestBindingsTableSingleSource(unittest.TestCase):
    def test_one_table_object_shared_by_all_three_modules(self):
        table = _common.VALID_DISPATCHER_BINDINGS
        self.assertEqual(table, ("standalone", "orchestrator-hosted"))
        self.assertIs(verify_identity.VALID_DISPATCHER_BINDINGS, table)
        self.assertIs(_report_models.VALID_DISPATCHER_BINDINGS, table)

    def test_wave_s_enums(self):
        self.assertEqual(
            _report_models.VALID_NATIVE_SESSION_STATUSES,
            {"available", "unavailable", "untested"},
        )
        self.assertEqual(
            _report_models.VALID_LAUNCH_ACTIVATIONS,
            {"verified", "needs_attention", "failed", "skipped"},
        )


class TestManageReportBuilderAndCli(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="wave_s_reports_")
        self.root = Path(self.temp_dir).resolve()

    def tearDown(self):
        import shutil

        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create(self, launch=ABSENT):
        from scripts._report_intake import create_manage_report

        kwargs = {} if launch is ABSENT else {"launch": launch}
        return create_manage_report(
            repo_root=self.root,
            installation_id=INSTALLATION,
            harness_id="zcode",
            actor_id=ACTOR,
            project_id=PROJECT_ID,
            init_run_id="init-wave-s-1",
            status="awaiting_decision",
            scenario=dict(SCENARIO),
            roles={"preserved": [], "created": [ROLE], "adapted": [], "archived": []},
            bindings=_manage_report()["bindings"],
            **kwargs,
        )

    def test_builder_carries_launch_and_adds_nothing_without_it(self):
        launch = _launch()
        self.assertEqual(self._create(launch)["launch"], launch)
        self.assertNotIn("launch", self._create())

    def _write_and(self, report, *args):
        path = self.root / "report.json"
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        command = [
            sys.executable,
            str(REPO_ROOT / "scripts" / "manage_reports.py"),
            *args,
            "--report",
            str(path),
        ]
        return subprocess.run(command, capture_output=True, text=True, encoding="utf-8")

    def test_verify_cli_accepts_and_refuses(self):
        ok = self._write_and(_manage_report(_launch()), "verify")
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        bad = self._write_and(_manage_report(_launch(role_activation="ok")), "verify")
        self.assertNotEqual(bad.returncode, 0, bad.stdout)
        self.assertIn("launch", bad.stdout + bad.stderr)

    def test_cli_wires_launch_from_the_data_file(self):
        source = (REPO_ROOT / "scripts" / "manage_reports.py").read_text(encoding="utf-8")
        self.assertIn('launch=extra_data.get("launch")', source)

    def test_latest_json_exposes_the_launch_section(self):
        reports = self.root / ".agents" / "reports" / INSTALLATION / "manage"
        reports.mkdir(parents=True)
        report = _manage_report(_launch())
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
        proc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "manage_reports.py"),
                "latest",
                "--installation",
                INSTALLATION,
                "--type",
                "manage",
                "--json",
                "--repo-root",
                str(self.root),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

        def contains(obj, target):
            if isinstance(obj, dict):
                return obj == target or any(contains(v, target) for v in obj.values())
            if isinstance(obj, list):
                return any(contains(v, target) for v in obj)
            return False

        self.assertTrue(
            contains(json.loads(proc.stdout), _launch()),
            f"latest --json must carry the launch section; got: {proc.stdout[:600]}",
        )


# ---------------------------------------------------------------------------
# Lane N2 (Assignment 8): binding and identity for Antigravity conversations.
# D3 (the binding) and D4 (identity by conversation id) of plan section 10.10.
# No live Antigravity call; the conversation ids are fixtures.
# ---------------------------------------------------------------------------
AG_INSTALLATION = "ag-main"
AG_ROLE = "agent-dev-lead"
AG_ACTOR = f"{PROJECT_ID}::antigravity::{AG_INSTALLATION}::{AG_ROLE}"
AG_CONV_ID = "891c42af-9268-4ddd-a8ad-0d37c6dcb8d8"  # a conversation id (UUID)


def _ag_report(launch=ABSENT, *, installation=AG_INSTALLATION, harness="antigravity",
               actor=AG_ACTOR, role=AG_ROLE):
    report = {
        "schema_version": "1.1.0",
        "report_type": "manage",
        "project_id": PROJECT_ID,
        "installation_id": installation,
        "harness_id": harness,
        "actor_id": actor,
        "run_id": f"manage-n2-{installation}-1",
        "init_run_id": "init-wave-s-1",
        "status": "awaiting_decision",
        "git_state": dict(GIT_STATE),
        "scenario": dict(SCENARIO),
        "roles": {"preserved": [], "created": [role], "adapted": [], "archived": []},
        "bindings": {
            role: {
                installation: {
                    "status": "active",
                    "actor_id": actor,
                    "profile_path": ".agents/team/agent-dev-lead/profile.md",
                }
            }
        },
    }
    if launch is not ABSENT:
        report["launch"] = launch
    return report


def _ag_launch(conv_id=AG_CONV_ID, role=AG_ROLE, **overrides):
    role_entry = {
        "session_id": conv_id,
        "model": MODEL,
        "activation": "verified",
        "attempts": 1,
        "detail": f"ACTIVATED | {AG_ACTOR}",
    }
    launch = {
        "binding": "orchestrator-hosted",
        "models": {role: MODEL},
        "roles": {role: role_entry},
    }
    for key, value in overrides.items():
        target = role_entry if key.startswith("role_") else launch
        name = key[5:] if key.startswith("role_") else key
        if value is ABSENT:
            target.pop(name, None)
        else:
            target[name] = value
    return launch


class TestAntigravityBinding(unittest.TestCase):
    def test_a_hosted_binding_validates_on_an_antigravity_installation(self):
        # D3: native_orchestrator reads the same on antigravity; the existing
        # rule already accepts a hosted binding on any harness.
        block = {
            "native_orchestrator": True,
            "dispatcher_binding": "orchestrator-hosted",
            "interaction_mode": "route",
        }
        self.assertEqual(verify_identity.validate_orchestration_block(AG_INSTALLATION, block), [])

    def test_a_hosted_binding_without_native_orchestrator_is_refused(self):
        block = {"dispatcher_binding": "orchestrator-hosted", "interaction_mode": "route"}
        errors = verify_identity.validate_orchestration_block(AG_INSTALLATION, block)
        self.assertTrue(any("native_orchestrator" in e for e in errors), errors)


class TestAntigravityLaunchConversationId(unittest.TestCase):
    def test_a_conversation_id_is_accepted_on_an_antigravity_installation(self):
        errors = _errors(_ag_report(_ag_launch()), "manage")
        self.assertEqual(errors, [])

    def test_an_empty_conversation_id_is_refused(self):
        errors = _errors(_ag_report(_ag_launch(conv_id="")), "manage")
        self.assertTrue(_named(errors, AG_ROLE, "session_id"), errors)

    def test_a_zcode_session_id_is_refused_on_an_antigravity_installation(self):
        errors = _errors(_ag_report(_ag_launch(conv_id=SESSION_ID)), "manage")
        self.assertTrue(_named(errors, AG_ROLE, "session_id"), errors)

    def test_a_conversation_id_is_refused_on_a_zcode_installation(self):
        errors = _errors(_manage_report(_launch(role_session_id=AG_CONV_ID)), "manage")
        self.assertTrue(_named(errors, ROLE, "session_id"), errors)


def _write_manage_report(repo: Path, report: dict) -> None:
    """Write a manage report into the report dir of its installation; no
    latest.json pointer, so find_latest_report falls back to newest-by-mtime."""
    from scripts._report_intake import get_report_dir

    target = get_report_dir(repo, report["installation_id"], "manage")
    target.mkdir(parents=True, exist_ok=True)
    (target / f"{report['run_id']}.json").write_text(
        json.dumps(report, ensure_ascii=False), encoding="utf-8"
    )


class TestInspectorAntigravityTruth(unittest.TestCase):
    def test_resolve_orchestration_reads_an_antigravity_hosted_binding(self):
        # The inspector resolves an orchestration block harness-agnostically, so
        # an antigravity hosted binding reads truthfully (no new classifier
        # branch): binding, native orchestrator and source.
        from scripts.inspect_meta_project import resolve_orchestration

        installations = {
            AG_INSTALLATION: {
                "harness_id": "antigravity",
                "orchestration": {
                    "native_orchestrator": True,
                    "dispatcher_binding": "orchestrator-hosted",
                    "interaction_mode": "route",
                },
            }
        }
        orch = resolve_orchestration(installations, AG_INSTALLATION)
        self.assertEqual(orch["dispatcher_binding"], "orchestrator-hosted")
        self.assertEqual(orch["native_orchestrator"], True)
        self.assertEqual(orch["dispatcher_binding_source"], "registry")


class TestResolveConversationIdentity(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="n2_identity_")).resolve()
        (self.root / ".agents").mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)

    def _registry(self, installations):
        reg = {
            "schema_version": "1.1.0",
            "project_id": PROJECT_ID,
            "installations": installations,
            "roles": {AG_ROLE: {"bindings": {}}},
            "scenario": {"profile": "active_development"},
        }
        (self.root / ".agents" / "meta-project.json").write_text(
            json.dumps(reg, ensure_ascii=False), encoding="utf-8"
        )
        return reg

    def _bind(self, installation, harness, actor, role=AG_ROLE):
        reg = json.loads((self.root / ".agents" / "meta-project.json").read_text(encoding="utf-8"))
        reg["roles"][role]["bindings"][installation] = {
            "actor_id": actor,
            "status": "active",
            "profile_path": ".agents/team/agent-dev-lead/profile.md",
        }
        (self.root / ".agents" / "meta-project.json").write_text(
            json.dumps(reg, ensure_ascii=False), encoding="utf-8"
        )

    def test_a_recorded_conversation_id_resolves_to_its_role_and_actor(self):
        self._registry({AG_INSTALLATION: {"harness_id": "antigravity", "status": "active"}})
        self._bind(AG_INSTALLATION, "antigravity", AG_ACTOR)
        _write_manage_report(self.root, _ag_report(_ag_launch()))
        role, inst, actor = verify_identity.resolve_conversation_identity(self.root, AG_CONV_ID)
        self.assertEqual((role, inst, actor), (AG_ROLE, AG_INSTALLATION, AG_ACTOR))

    def test_an_unrecorded_id_is_refused(self):
        self._registry({AG_INSTALLATION: {"harness_id": "antigravity", "status": "active"}})
        self._bind(AG_INSTALLATION, "antigravity", AG_ACTOR)
        _write_manage_report(self.root, _ag_report(_ag_launch()))
        with self.assertRaises(ValueError):
            verify_identity.resolve_conversation_identity(self.root, "00000000-0000-0000-0000-000000000000")

    def test_an_id_on_two_roles_is_refused(self):
        self._registry({AG_INSTALLATION: {"harness_id": "antigravity", "status": "active"}})
        self._bind(AG_INSTALLATION, "antigravity", AG_ACTOR)
        launch = _ag_launch()
        second = "agent-quality-guardian"
        launch["roles"][second] = dict(launch["roles"][AG_ROLE], session_id=AG_CONV_ID)
        launch["models"][second] = MODEL
        _write_manage_report(self.root, _ag_report(launch))
        with self.assertRaises(ValueError):
            verify_identity.resolve_conversation_identity(self.root, AG_CONV_ID)

    def test_an_id_on_two_installations_is_refused(self):
        self._registry({
            AG_INSTALLATION: {"harness_id": "antigravity", "status": "active"},
            "ag-two": {"harness_id": "antigravity", "status": "active"},
        })
        self._bind(AG_INSTALLATION, "antigravity", AG_ACTOR)
        self._bind("ag-two", "antigravity", AG_ACTOR, )
        _write_manage_report(self.root, _ag_report(_ag_launch()))
        _write_manage_report(
            self.root,
            _ag_report(_ag_launch(), installation="ag-two", actor=AG_ACTOR),
        )
        with self.assertRaises(ValueError):
            verify_identity.resolve_conversation_identity(self.root, AG_CONV_ID)

    def test_an_id_on_a_non_antigravity_harness_is_refused(self):
        self._registry({"zc-two": {"harness_id": "zcode", "status": "active"}})
        zc_actor = f"{PROJECT_ID}::zcode::zc-two::{AG_ROLE}"
        self._bind("zc-two", "zcode", zc_actor)
        _write_manage_report(
            self.root,
            _ag_report(
                _ag_launch(conv_id=AG_CONV_ID),
                installation="zc-two",
                harness="zcode",
                actor=zc_actor,
            ),
        )
        with self.assertRaises(ValueError):
            verify_identity.resolve_conversation_identity(self.root, AG_CONV_ID)


if __name__ == "__main__":
    unittest.main()
