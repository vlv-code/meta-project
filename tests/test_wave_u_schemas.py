"""
Wave U, lane U1 — the interaction mode in the registry and the reports
(plan docs/superpowers/plans/2026-12-07-wave-u-interaction-topologies.md,
section 3.1 and rule T3).

`route` is the shipped Wave S loop and the fail-closed default: an absent
key means route in all three places — the registry block, the init
recommendation and the launch echo of a manage report — so a project from
before the wave validates exactly as before. `chain` is admitted only next
to `orchestrator-hosted` and an enabled relay, and a declaration that
cannot run resolves to route with a note.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import tests.test_wave_s_reports as wave_s
from scripts import _common, _report_intake, _report_models, verify_identity
from scripts._report_models import validate_report
from scripts.verify_identity import validate_orchestration_block

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI = REPO_ROOT / "scripts" / "manage_reports.py"
INSTALLATION = wave_s.INSTALLATION
ABSENT = wave_s.ABSENT
ROUTE = "route"
CHAIN = "chain"
HOSTED = "orchestrator-hosted"


def _registry(mode=ABSENT, binding=HOSTED, relay="enabled"):
    """A registry whose one installation declares the given mode."""
    block = {"native_orchestrator": True}
    if binding is not ABSENT:
        block["dispatcher_binding"] = binding
    if mode is not ABSENT:
        block["interaction_mode"] = mode
    scenario = {"profile": "active_development"}
    if relay is not ABSENT:
        scenario["handoff_relay"] = relay
    return {
        "schema_version": "1.1.0",
        "project_id": wave_s.PROJECT_ID,
        "scenario": scenario,
        "installations": {
            INSTALLATION: {
                "harness_id": "zcode",
                "status": "active",
                "orchestration": block,
            }
        },
    }


def _init(mode, binding, relay=ABSENT):
    """An init report that observed the session tools and recommends a mode."""
    report = wave_s._init_report(
        capabilities={"native_sessions": wave_s._native()}, binding=binding
    )
    if relay is not ABSENT:
        report["scenario"]["handoff_relay"] = relay
    if mode is not ABSENT:
        report.setdefault("recommendations_for_manage", {})["interaction_mode"] = mode
    return report


def _manage(mode):
    """A manage report whose launch carries the given echo."""
    launch = wave_s._launch()
    if mode is not ABSENT:
        launch["interaction_mode"] = mode
    return wave_s._manage_report(launch)


def _resolve(registry):
    return verify_identity.resolve_interaction_mode(registry, INSTALLATION)


def _echo_errors(report, registry):
    return _report_intake.launch_mode_errors(report, registry)


class TestInteractionModeTable(unittest.TestCase):
    def test_one_table_shared_by_the_three_modules(self):
        table = getattr(_common, "VALID_INTERACTION_MODES", None)
        self.assertIsNotNone(table, "_common must define VALID_INTERACTION_MODES")
        self.assertEqual(tuple(table), (ROUTE, CHAIN))
        self.assertIs(getattr(verify_identity, "VALID_INTERACTION_MODES", None), table)
        self.assertIs(getattr(_report_models, "VALID_INTERACTION_MODES", None), table)


class TestOrchestrationBlock(unittest.TestCase):
    def test_route_and_chain_are_valid_declarations(self):
        for mode in (ROUTE, CHAIN):
            with self.subTest(mode=mode):
                self.assertEqual(
                    validate_orchestration_block(
                        INSTALLATION,
                        {
                            "native_orchestrator": True,
                            "dispatcher_binding": HOSTED,
                            "interaction_mode": mode,
                        },
                    ),
                    [],
                )

    def test_nothing_else_is_a_mode(self):
        for value in ("hub", "relay", "", None, True, ["chain"]):
            with self.subTest(value=value):
                errors = validate_orchestration_block(
                    INSTALLATION, {"interaction_mode": value}
                )
                self.assertTrue(errors, "the block must be refused")
                self.assertTrue(
                    all("interaction_mode" in error for error in errors), errors
                )

    def test_a_block_from_before_the_wave_is_still_valid(self):
        self.assertEqual(
            validate_orchestration_block(
                INSTALLATION, {"native_orchestrator": True, "dispatcher_binding": HOSTED}
            ),
            [],
        )
        self.assertEqual(validate_orchestration_block(INSTALLATION, {}), [])

    def test_the_refusal_of_another_key_names_the_new_one(self):
        errors = validate_orchestration_block(INSTALLATION, {"hub": True})
        self.assertEqual(len(errors), 1)
        self.assertIn("interaction_mode", errors[0])


class TestEffectiveMode(unittest.TestCase):
    """T3: chain runs only under orchestrator-hosted with the relay on."""

    def test_absent_everywhere_is_route_by_default(self):
        for registry in (None, "text", {}, {"installations": {}}, _registry()):
            with self.subTest(registry=registry):
                self.assertEqual(
                    _resolve(registry), {"mode": ROUTE, "source": "default", "note": ""}
                )

    def test_a_declared_route_is_the_registry_s_word(self):
        self.assertEqual(
            _resolve(_registry(ROUTE)), {"mode": ROUTE, "source": "registry", "note": ""}
        )

    def test_chain_needs_the_hosted_binding_and_the_relay(self):
        self.assertEqual(
            _resolve(_registry(CHAIN)), {"mode": CHAIN, "source": "registry", "note": ""}
        )

    def test_chain_falls_back_to_route_with_a_note(self):
        for registry, needle in (
            (_registry(CHAIN, binding="standalone"), "dispatcher_binding"),
            (_registry(CHAIN, binding=ABSENT), "dispatcher_binding"),
            (_registry(CHAIN, relay="disabled"), "handoff_relay"),
            (_registry(CHAIN, relay=ABSENT), "handoff_relay"),
        ):
            with self.subTest(block=registry["installations"][INSTALLATION]["orchestration"]):
                resolved = _resolve(registry)
                self.assertEqual((resolved["mode"], resolved["source"]), (ROUTE, "fallback"))
                self.assertIn(needle, resolved["note"])

    def test_a_bad_declaration_never_resolves_to_chain(self):
        for value in ("hub", None, True):
            with self.subTest(value=value):
                self.assertEqual(_resolve(_registry(value))["mode"], ROUTE)


class TestInitRecommendation(unittest.TestCase):
    def _errors(self, report):
        return validate_report(report, expected_type="init")

    def test_reports_from_before_the_wave_stay_valid(self):
        self.assertEqual(self._errors(wave_s._init_report()), [])
        self.assertEqual(self._errors(_init(ROUTE, HOSTED)), [])

    def test_chain_is_recommended_only_with_the_hosted_binding_and_the_relay(self):
        self.assertEqual(self._errors(_init(CHAIN, HOSTED, relay="enabled")), [])

    def test_chain_without_the_relay_is_refused_and_named(self):
        for relay in (ABSENT, "disabled"):
            with self.subTest(relay=relay):
                errors = self._errors(_init(CHAIN, HOSTED, relay=relay))
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("interaction_mode", errors[0])
                self.assertIn("handoff_relay", errors[0])

    def test_chain_without_the_hosted_recommendation_is_refused_and_named(self):
        for binding in (ABSENT, "standalone"):
            with self.subTest(binding=binding):
                errors = self._errors(_init(CHAIN, binding, relay="enabled"))
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("interaction_mode", errors[0])
                self.assertIn("dispatcher_binding", errors[0])

    def test_nothing_else_is_a_recommendation(self):
        errors = self._errors(_init("hub", HOSTED, relay="enabled"))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("interaction_mode", errors[0])


class TestLaunchEcho(unittest.TestCase):
    """The schema of the echo; whether it matches the registry is the next class."""

    def _errors(self, report):
        return validate_report(report, expected_type="manage")

    def test_a_launch_from_before_the_wave_stays_valid(self):
        self.assertEqual(self._errors(wave_s._manage_report(wave_s._launch())), [])

    def test_route_and_chain_are_valid_echoes(self):
        for mode in (ROUTE, CHAIN):
            with self.subTest(mode=mode):
                self.assertEqual(self._errors(_manage(mode)), [])

    def test_nothing_else_is_an_echo(self):
        for value in ("hub", None, True):
            with self.subTest(value=value):
                errors = self._errors(_manage(value))
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("launch.interaction_mode", errors[0])

    def test_the_refusal_of_another_key_names_the_new_one(self):
        errors = self._errors(wave_s._manage_report(wave_s._launch(hub="x")))
        self.assertTrue(errors)
        self.assertTrue(any("interaction_mode" in error for error in errors), errors)


class TestLaunchEchoAgainstRegistry(unittest.TestCase):
    """The echo tells what was launched; the registry must say the same."""

    def test_a_report_without_an_echo_adds_nothing(self):
        for registry in (None, _registry(CHAIN)):
            with self.subTest(registry=registry):
                self.assertEqual(
                    _echo_errors(wave_s._manage_report(wave_s._launch()), registry), []
                )

    def test_the_echo_must_equal_the_effective_mode(self):
        self.assertEqual(_echo_errors(_manage(CHAIN), _registry(CHAIN)), [])
        self.assertEqual(_echo_errors(_manage(ROUTE), _registry(ROUTE)), [])
        for report, registry in (
            (_manage(CHAIN), _registry()),  # route by default
            (_manage(CHAIN), _registry(CHAIN, relay="disabled")),  # declared, cannot run
            (_manage(ROUTE), _registry(CHAIN)),
            (_manage(CHAIN), None),  # nothing proves a chain
        ):
            echo = report["launch"]["interaction_mode"]
            with self.subTest(echo=echo, registry=registry):
                errors = _echo_errors(report, registry)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("launch.interaction_mode", errors[0])
                self.assertIn(echo, errors[0])

    def test_a_route_echo_needs_no_registry(self):
        self.assertEqual(_echo_errors(_manage(ROUTE), None), [])

    def test_without_the_identity_engine_an_echo_is_refused(self):
        original = _report_intake.resolve_interaction_mode
        _report_intake.resolve_interaction_mode = None
        try:
            errors = _echo_errors(_manage(ROUTE), _registry(ROUTE))
        finally:
            _report_intake.resolve_interaction_mode = original
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("unavailable", errors[0])


class TestSaveAndVerify(unittest.TestCase):
    """`save_report` and both `verify` paths apply the same check, fail closed,
    and leave no report behind."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="wave_u_schemas_")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        (self.root / ".agents").mkdir()

    def _write_registry(self, registry):
        (self.root / ".agents" / "meta-project.json").write_text(
            json.dumps(registry), encoding="utf-8"
        )

    def _save(self, mode):
        return _report_intake.save_report(self.root, INSTALLATION, "manage", _manage(mode))

    def _saved_reports(self):
        folder = self.root / ".agents" / "reports" / INSTALLATION / "manage"
        return sorted(p.name for p in folder.glob("manage-*.json"))

    VERIFY_PATHS = (("verify",), ("manage", "--action", "verify"))

    def _verify(self, prefix, mode):
        """`prefix` is the argument list up to --report for one of the two
        verify paths of the CLI."""
        path = self.root / f"{len(prefix)}-{mode}.json"
        path.write_text(json.dumps(_manage(mode)), encoding="utf-8")
        command = [
            sys.executable, str(CLI), *prefix, "--report", str(path),
            "--repo-root", str(self.root), "--json",
        ]
        return subprocess.run(command, capture_output=True, text=True, encoding="utf-8")

    def test_save_admits_a_matching_echo(self):
        self._write_registry(_registry(CHAIN))
        self.assertTrue(self._save(CHAIN).is_file())

    def test_save_refuses_a_mismatching_echo_and_writes_nothing(self):
        self._write_registry(_registry())
        with self.assertRaises(ValueError) as caught:
            self._save(CHAIN)
        self.assertIn("launch.interaction_mode", str(caught.exception))
        self.assertEqual(self._saved_reports(), [])

    def test_save_refuses_chain_when_there_is_no_registry(self):
        with self.assertRaises(ValueError) as caught:
            self._save(CHAIN)
        self.assertIn("launch.interaction_mode", str(caught.exception))
        self.assertEqual(self._saved_reports(), [])

    def test_save_admits_a_report_from_before_the_wave_without_a_registry(self):
        path = _report_intake.save_report(
            self.root, INSTALLATION, "manage", wave_s._manage_report(wave_s._launch())
        )
        self.assertTrue(path.is_file())

    def test_both_verify_paths_refuse_a_chain_echo_over_a_route_registry(self):
        self._write_registry(_registry())
        for prefix in self.VERIFY_PATHS:
            with self.subTest(path=prefix):
                refused = self._verify(prefix, CHAIN)
                self.assertNotEqual(refused.returncode, 0, refused.stdout)
                self.assertIn("launch.interaction_mode", refused.stdout + refused.stderr)
                admitted = self._verify(prefix, ROUTE)
                self.assertEqual(admitted.returncode, 0, admitted.stdout + admitted.stderr)

    def test_both_verify_paths_admit_a_chain_echo_over_a_chain_registry(self):
        self._write_registry(_registry(CHAIN))
        for prefix in self.VERIFY_PATHS:
            with self.subTest(path=prefix):
                admitted = self._verify(prefix, CHAIN)
                self.assertEqual(admitted.returncode, 0, admitted.stdout + admitted.stderr)

    def test_verify_without_repo_root_reads_the_registry_of_the_working_directory(self):
        # The Wave S callers pass no --repo-root; the default must keep working.
        self._write_registry(_registry())
        path = self.root / "echo.json"
        path.write_text(json.dumps(_manage(CHAIN)), encoding="utf-8")
        command = [sys.executable, str(CLI), "verify", "--report", path.name, "--json"]
        refused = subprocess.run(
            command, cwd=self.root, capture_output=True, text=True, encoding="utf-8"
        )
        self.assertNotEqual(refused.returncode, 0, refused.stdout)
        self.assertIn("launch.interaction_mode", refused.stdout + refused.stderr)


if __name__ == "__main__":
    unittest.main()
