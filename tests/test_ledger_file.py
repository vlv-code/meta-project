"""The ledger-file module contract — α.1 extraction, α.3 resolution (D1).

The ledger-FILE mechanics live in ``scripts/_ledger_file.py`` (core, α.1); the
core module imports NO runtime module and the component is declared. The α.1
bridge (the engine re-export shims) is RESOLVED at α.3 (GO item 2, option (b),
full resolution): record_step imports exactly its ENGINE consumption from
core, the inspector consumes the core home directly (the degrading companion),
and the manifest declares the new companion. The flip clauses (engines
runtime, grandfather empty, tally 28/40/6/0) landed at α.2 — asserted in
tests/test_layer_boundaries.py (TestW15Alpha2EngineFlip) + the count pin below.
"""
from __future__ import annotations

import ast
import importlib
import json
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "templates" / "release_manifest.json"
LAYER_FILE_PATH = REPO_ROOT / "scripts" / "_ledger_file.py"

# The 35 ledger-FILE names that move to core (R2/R3/R5 approved mapping).
FILE_NAMES = [
    "RecordStepRefusal",
    # the 4 named journal ops
    "find_insert_index", "find_task_insert_index", "find_telemetry_append_index",
    "reconcile_title_step",
    # the 4 builders
    "build_task_row", "build_assignment_row", "build_telemetry_row",
    "build_checkpoint_lines",
    # the unnamed pure journal/line ops
    "find_step_row_numbers", "next_step_number", "next_assignment_number",
    "step_number_recorded", "find_step_rows", "replace_checkpoint_lines",
    "assignment_of_row", "find_assignment_rows", "assignment_unit_end",
    "assignment_open_work", "assignment_status", "set_assignment_status",
    "assignment_status_line", "recount_assignment_status", "assignment_mode",
    "set_assignment_mode", "telemetry_mentions_label",
    "locate_telemetry_section", "telemetry_mentions_step", "_validate_text",
    "resolve_stamp", "_subline_block_end", "_replace_lines", "_insert_lines",
    "_read_text_or_refuse", "_recount_change_line",
]

# Modules a core ledger-file module must NEVER import (runtime now, or the
# engines that flip to runtime at α.2 — so the edge stays legal after the flip).
FORBIDDEN_IMPORTS = {
    "verify_identity", "triage_incident", "compact_memory", "record_step",
    "update_meta_project", "inspect_meta_project", "manage_reports",
    "handoff_channel", "sync_templates", "_inspect_classifier", "_report_intake",
    "_report_models", "_update_bundle", "_update_merge", "dispatch", "install",
}


class TestLedgerFileModuleContract(unittest.TestCase):
    def _mod(self):
        return importlib.import_module("scripts._ledger_file")

    def test_every_file_name_present(self):
        mod = self._mod()
        missing = [n for n in FILE_NAMES if not hasattr(mod, n)]
        self.assertEqual(missing, [], f"_ledger_file missing: {missing}")

    def test_moved_regexes_are_compiled(self):
        mod = self._mod()
        for name in ("_STEP_STAMP_RE", "_TOP_TASK_RE"):
            rx = getattr(mod, name, None)
            self.assertIsNotNone(rx, f"_ledger_file missing {name}")
            self.assertTrue(hasattr(rx, "match"), f"{name} is not a compiled regex")

    def test_build_task_row_format(self):
        row = self._mod().build_task_row(
            ">", "vlv-code/meta-project::zcode::zc-main::agent-dev-lead",
            "2026-12-23 10:00", 7, "Do the thing",
        )
        self.assertEqual(
            row,
            "- [>] [vlv-code/meta-project::zcode::zc-main::agent-dev-lead @ "
            "2026-12-23 10:00] Step 7: Do the thing",
        )

    def test_record_step_refusal_carries_the_five_fields(self):
        exc = self._mod().RecordStepRefusal(
            ".agents/project_knowledge/tasks.md", "reason", "expected", "actual", "next step"
        )
        self.assertEqual(exc.file_ref, ".agents/project_knowledge/tasks.md")
        self.assertEqual(exc.reason, "reason")
        self.assertEqual(exc.expected, "expected")
        self.assertEqual(exc.actual, "actual")
        self.assertEqual(exc.next_step, "next step")
        self.assertEqual(exc.details, [])


class TestShimResolution(unittest.TestCase):
    """The α.3 RESOLVED design (A65 GO h-c6c38f31374a item 2 — option (b),
    full resolution).

    The α.1 bridge is gone: ``record_step`` imports from core EXACTLY its
    ENGINE consumption (the 30 names its own code uses — an ast Load census);
    the bridge re-export surface retires with it. The inspector consumes the
    ledger-FILE mechanics from the core home directly (the degrading-companion
    pattern maps 1:1 to ``optional_requires``). Engine-behaviour refs (writer
    identity, refusal flow, stamp semantics) legitimately keep the engine
    handle — every such name is ENGINE-consumed, so it stays bound."""

    # The 30 names the record_step ENGINE consumes (ast Load census, α.3):
    # 28 FILE functions + the two shared path constants.
    ENGINE_SUBSET = {
        "RecordStepRefusal", "TASKS_REF", "DEFAULT_TASKS_REL",
        "find_insert_index", "find_task_insert_index", "find_telemetry_append_index",
        "reconcile_title_step", "build_task_row", "build_assignment_row",
        "build_telemetry_row", "build_checkpoint_lines", "next_step_number",
        "next_assignment_number", "step_number_recorded", "find_step_rows",
        "replace_checkpoint_lines", "find_assignment_rows", "assignment_open_work",
        "assignment_mode", "recount_assignment_status", "set_assignment_mode",
        "telemetry_mentions_label", "telemetry_mentions_step", "_validate_text",
        "resolve_stamp", "_subline_block_end", "_replace_lines", "_insert_lines",
        "_read_text_or_refuse", "_recount_change_line",
    }

    @staticmethod
    def _names_imported_from(path, suffix):
        """Every name ``path`` imports from a module whose last component is
        ``suffix`` (both mirror forms; any ast depth — the dual-form imports
        live in Try nodes)."""
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) \
                    and (node.module or "").split(".")[-1] == suffix:
                names.update(a.name for a in node.names)
        return names

    def test_record_step_consumes_core_directly_and_only_its_engine_subset(self):
        rs = importlib.import_module("scripts.record_step")
        lf = importlib.import_module("scripts._ledger_file")
        imported = self._names_imported_from(
            REPO_ROOT / "scripts" / "record_step.py", "_ledger_file")
        self.assertEqual(
            imported, self.ENGINE_SUBSET,
            "the resolved engine imports EXACTLY its consumption from core — "
            "the α.1 bridge surface (49 names) is retired",
        )
        # the engine bindings survive the resolution — identity is genuine for
        # function/class objects (the OBS-0184 vacuity is re.compile-caching-
        # specific and does not transfer).
        for name in ("find_insert_index", "build_task_row", "RecordStepRefusal",
                     "recount_assignment_status", "find_task_insert_index"):
            self.assertIs(getattr(rs, name), getattr(lf, name),
                          f"the engine must bind core's {name}")

    def test_the_inspector_consumes_the_core_home_directly(self):
        src = (REPO_ROOT / "scripts" / "inspect_meta_project.py").read_text(
            encoding="utf-8")
        tree = ast.parse(src)
        record_step_consumed = set()
        ledger_file_bound = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
                    and node.value.id == "record_step":
                record_step_consumed.add(node.attr)
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                names = [a.name for a in node.names]
                if mod.split(".")[-1] == "record_step" or "record_step" in names:
                    record_step_consumed.add(mod or "record_step")
                if mod.split(".")[-1] == "_ledger_file" or "_ledger_file" in names:
                    ledger_file_bound = True
            elif isinstance(node, ast.Import):
                for a in node.names:
                    if a.name.split(".")[-1] == "record_step":
                        record_step_consumed.add(a.name)
                    if a.name.split(".")[-1] == "_ledger_file":
                        ledger_file_bound = True
        self.assertEqual(
            record_step_consumed, set(),
            "the inspector consumes the ledger-FILE mechanics from the CORE "
            "home directly — no record_step handle (the α.3 resolution)",
        )
        self.assertTrue(
            ledger_file_bound,
            "the inspector must bind scripts._ledger_file (the core home)",
        )

    def test_manifest_declares_the_inspectors_degrading_companions(self):
        m = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        by_path = {c["path"]: c for c in m["components"]}
        entry = by_path["scripts/inspect_meta_project.py"]
        self.assertEqual(
            entry.get("optional_requires"),
            ["scripts/_ledger_file.py", "scripts/triage_incident.py"],
            "the degrading companion pair: the ledger-FILE core home + the "
            "triage parser (the record_step companion left with the re-point)",
        )

    def test_triage_imports_the_moved_regexes_from_core(self):
        # re.compile caches by (pattern, flags), so object identity would pass
        # even if triage still defined its OWN copies — the identity check is
        # vacuous here. Verify the PHYSICAL rewiring instead: triage must
        # IMPORT the two regexes (from core) and must NOT redefine them.
        # The import lives in the dual-form try/except (ADR #22) — a Try
        # node, not a direct child of the module body — so collect imports
        # at ANY depth; the redefinition check stays at module top level
        # (where the moved regexes were defined).
        ti_src = (REPO_ROOT / "scripts" / "triage_incident.py").read_text(encoding="utf-8")
        tree = ast.parse(ti_src)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                imported.update(a.name for a in node.names)
        defined = set()
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        defined.add(t.id)
        for rx in ("_STEP_STAMP_RE", "_TOP_TASK_RE"):
            self.assertNotIn(rx, defined, f"triage must not redefine {rx} (moved to core)")
            self.assertIn(rx, imported, f"triage must import {rx} from core")

    def test_existing_import_path_still_works(self):
        # the α.1 bridge contract, superseded by the resolved design: the
        # engine path still resolves because the ENGINE CONSUMES these names
        # (subset membership pinned above) — asserted BY USE (pyflakes
        # ignores noqa; R7 step 2): identity is genuine for function/class
        # objects (the OBS-0184 vacuity is re.compile-caching-specific).
        import scripts._ledger_file as ledger_file
        from scripts.record_step import (
            find_insert_index, build_task_row, RecordStepRefusal,
        )
        self.assertIs(find_insert_index, ledger_file.find_insert_index)
        self.assertIs(build_task_row, ledger_file.build_task_row)
        self.assertIs(RecordStepRefusal, ledger_file.RecordStepRefusal)


class TestLedgerFileBoundary(unittest.TestCase):
    def test_imports_no_runtime_module(self):
        tree = ast.parse(LAYER_FILE_PATH.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[-1])
            elif isinstance(node, ast.Import):
                for a in node.names:
                    imported.add(a.name.split(".")[-1])
        self.assertEqual(
            imported & FORBIDDEN_IMPORTS, set(),
            "_ledger_file (core) must import NO runtime module — zero core→runtime edges",
        )


class TestLedgerFileDeclaration(unittest.TestCase):
    def test_manifest_component_core_ledger(self):
        m = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        comps = {str(c.get("path", "")): c for c in (m.get("components") or [])}
        entry = comps.get("scripts/_ledger_file.py")
        self.assertIsNotNone(entry, "_ledger_file.py must be a declared manifest component")
        self.assertEqual(entry.get("kind"), "script")
        self.assertEqual(entry.get("layer"), "core")
        self.assertEqual(entry.get("area"), "Ledger")

    def test_core_component_count_is_28(self):
        m = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        core = sum(1 for c in (m.get("components") or []) if c.get("layer") == "core")
        self.assertEqual(core, 28, "α.2 flips the engines out of core: 31 → 28 (α.1 had _ledger_file at 31)")


if __name__ == "__main__":
    unittest.main()