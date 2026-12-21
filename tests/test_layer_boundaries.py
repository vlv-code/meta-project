"""Layer-boundary direction lock (W11, Assignment 55, branch `w11-layers`).

Every component of `templates/release_manifest.json` carries a `layer`
label — `core` / `runtime` / `adapter`, plus the interim `mixed` for the
components whose content spans layers (Q6/Q7 of the routing packet:
`_common`, `_inspect_classifier`, `sync_templates`, `handoff_channel`,
the system-prompt pair, `session-launch`). The field is additive, an
absent label passes for old manifests, and the schema_version stays
( W8.5 precedent, Q3).

The direction the owner's reference tree locks (adjudicated 2026-12-21):

    adapter ➔ runtime ➔ core        — allowed
    every reverse direction         — forbidden

`mixed` is ranked CONSERVATIVELY as adapter for the direction: a mixed
component may import anything, nothing below it may import it, until the
per-content labels land with the transfers. That is what makes the Q4
edge (verify_identity ➔ detection content inside `_common`) and the
`_common` ambiguity part of the measured set instead of invisible.

The grandfather list VIOLATIONS is DATA (option b, Q1 CONFIRMED): every
direction-breaking edge that exists today is named there with its
reason. Staleness is RED — an entry whose edge no longer exists reddens
the run and forces the shrink at every transfer. TDD shape per the
packet: the list shipped EMPTY and its failure output IS the measured
violation inventory; the list was then filled from that capture.

Scope: the import edges BETWEEN manifest components at any ast depth
(the TestImporterEdgeLock idiom of `tests/test_manifests_and_packaging.py`
— function-local imports included), both mirror forms (`scripts.X` and
bare `X`) normalized, plus the dynamic `_load_shared("name")` edges.
Test modules and the DIST_ONLY scripts are not components and carry no
direction; their imports are out of scope. Import direction only — path
zones stay `check_boundaries.py`'s axis.
"""

import ast
import json
import re
import unittest
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = REPO_ROOT / "templates" / "release_manifest.json"
LAYERING_DOC = REPO_ROOT / "docs" / "layering.md"

# The classification table's row shape: | <number> | <component path> |
# <layer> | ... — parsed BY SHAPE, not position: any table row whose
# second cell is a component path and whose third cell is a layer-enum
# token. The pin survives a doc re-flow (whitespace, padding, notes
# edits); it does NOT survive a column reordering — it keys on the
# path-then-layer adjacency (the mechanism, flagged in the report).
DOC_ROW = re.compile(
    r"^\|\s*\d+\s*\|\s*(?P<path>[^|]+?)\s*\|\s*"
    r"(?P<layer>core|runtime|adapter|mixed)\s*\|",
    re.MULTILINE,
)

VALID_LAYERS = ("core", "runtime", "adapter", "mixed")

# Conservative direction ranking — mixed ranks as adapter (see docstring).
RANKS = {"core": 0, "runtime": 1, "adapter": 2, "mixed": 2}

# The Privacy leaf (components 18/19): stdlib and each other, nothing else.
PRIVACY_COMPONENTS = frozenset({"scripts/_privacy.py", "scripts/check_privacy.py"})

# The adjudicated tally of the manifest labels (routing packet, 2026-12-21:
# Q6 keeps handoff_channel mixed, the F1 extension is rejected engine-only —
# core 27 / runtime 31 / adapter 4 / mixed 7 = 69).
ADJUDICATED_TALLY = {"core": 27, "runtime": 31, "adapter": 4, "mixed": 7}

# The grandfather list — DATA, staleness RED. TDD: shipped empty; the
# failure output of the empty run WAS the measured violation inventory;
# filled from that capture (2026-12-21, the clean RED of this wave —
# 14 edges over 21 component sources / 54 edges scanned). Every entry
# names its reason; the list shrinks at every transfer (staleness RED).
_MIXED_Q7 = (
    "_common keeps the interim mixed label (Q7) — its core mechanics "
    "(envelope, clock, lock, scenario tables) are consumed from below; "
    "mixed ranks conservatively as adapter; per-content labels land with "
    "the transfers"
)
VIOLATIONS = [  # (src_path, dst_path, reason)
    ("scripts/_report_intake.py", "scripts/_common.py", _MIXED_Q7),
    ("scripts/_report_models.py", "scripts/_common.py", _MIXED_Q7),
    ("scripts/_update_merge.py", "scripts/_common.py", _MIXED_Q7),
    ("scripts/check_boundaries.py", "scripts/_common.py", _MIXED_Q7),
    ("scripts/compact_memory.py", "scripts/_common.py", _MIXED_Q7),
    (
        "scripts/inspect_meta_project.py",
        "scripts/_common.py",
        _MIXED_Q7 + "; the aliased P1/P2 (HOST_HARNESS_SIGNATURES + "
        "detect_host_harness) are register participants of the first transfer",
    ),
    (
        "scripts/inspect_meta_project.py",
        "scripts/_inspect_classifier.py",
        "the classifier keeps the interim mixed label (runtime ladder + "
        "the P4/P5 adapter content); the inspector consumes the ladder; "
        "per-content labels land at the P4/P5 cut (Q5: a later cut)",
    ),
    ("scripts/manage_reports.py", "scripts/_common.py", _MIXED_Q7),
    ("scripts/record_obs.py", "scripts/_common.py", _MIXED_Q7),
    ("scripts/record_step.py", "scripts/_common.py", _MIXED_Q7),
    (
        "scripts/record_step.py",
        "scripts/verify_identity.py",
        "the F1 engine flip — record_step is core per the tree (Ledger "
        "whole in Core); its fail-closed actor admission consumes the "
        "runtime registry; named by the routing packet; resolved at the "
        "transfer (admission injection or a label refinement)",
    ),
    ("scripts/triage_incident.py", "scripts/_common.py", _MIXED_Q7),
    ("scripts/update_meta_project.py", "scripts/_common.py", _MIXED_Q7),
    (
        "scripts/verify_identity.py",
        "scripts/_common.py",
        _MIXED_Q7 + "; Q4 — the mismatch warning consumes "
        "detect_host_harness (adapter content); resolution deferred to "
        "the transfer (injection recommended, grandfather is the bounded "
        "stopgap)",
    ),
]


def _module_to_component(module, by_path):
    """Map an imported module name to a manifest component path, if any.

    The ADR #22 dual-mirror idiom, re-implemented to keep this module
    self-contained: the package-style ``scripts._privacy`` and the
    direct-script bare ``_privacy`` resolve to the same component;
    anything else (stdlib — ``__future__`` included — third-party, a
    package without a file component) returns None.
    """
    rel = module.replace(".", "/")
    for candidate in (f"{rel}.py", rel):
        if candidate in by_path:
            return candidate
    tail = rel.rsplit("/", 1)[-1]
    prefixed = f"scripts/{tail}.py"
    return prefixed if prefixed in by_path else None


def _import_edges(requirer, source, by_path):
    """Every import edge of one component file, at ANY ast depth.

    Static ``Import`` / ``ImportFrom`` (relative imports skipped — not
    component edges) plus the dynamic ``_load_shared("name")`` calls of
    the hooks, whose constant string argument is the component name.
    """
    edges = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # relative import: not a component edge
                continue
            names = [node.module or ""]
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_load_shared"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            names = [node.args[0].value]
        else:
            continue
        for name in names:
            target = _module_to_component(name, by_path)
            if target and target != requirer:
                edges.add((requirer, target))
    return edges


def scan_component_edges(by_path):
    """The full component-to-component edge set of the working tree."""
    edges = set()
    for path in sorted(by_path):
        source = (REPO_ROOT / path).read_text(encoding="utf-8")
        edges |= _import_edges(path, source, by_path)
    return edges


def find_violations(edges, layers, grandfathered):
    """Split the measured edge set against the grandfather data.

    Returns ``(violations, stale)``: ``violations`` — the direction-
    breaking edges NOT covered by the list (RED until filled);
    ``stale`` — list entries whose edge no longer exists (RED until the
    list shrinks; this is the transfer-time tightening). An edge breaks
    the direction when its source ranks below its target (adapter 2 may
    import everything; mixed ranks as adapter).
    """
    measured = set()
    for src, dst in edges:
        src_layer = layers.get(src)
        dst_layer = layers.get(dst)
        if src_layer is None or dst_layer is None:
            continue  # label presence is its own assertion below
        if RANKS[src_layer] < RANKS[dst_layer]:
            measured.add((src, dst))
    granted = {(src, dst) for src, dst, _ in grandfathered}
    return measured - granted, granted - measured


def _load_manifest():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    components = manifest.get("components") or []
    layers = {str(c.get("path", "")): c.get("layer") for c in components}
    by_path = {
        str(c.get("path", "")): c
        for c in components
        if isinstance(c, dict) and str(c.get("path", "")).endswith(".py")
    }
    return components, layers, by_path


def _doc_layer_table(doc_text):
    """The {path: layer} table parsed out of docs/layering.md."""
    table = {}
    for match in DOC_ROW.finditer(doc_text):
        table[match.group("path").strip().strip("`")] = match.group("layer")
    return table


class TestLayerLabels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.components, cls.layers, _ = _load_manifest()

    def test_every_component_carries_a_label(self):
        missing = sorted(p for p, layer in self.layers.items() if layer is None)
        self.assertEqual(
            [], missing, "manifest components without a layer label"
        )

    def test_labels_are_from_the_adjudicated_enum(self):
        bad = sorted(
            (p, layer)
            for p, layer in self.layers.items()
            if layer is not None and layer not in VALID_LAYERS
        )
        self.assertEqual([], bad, "layer labels outside core/runtime/adapter/mixed")

    def test_the_adjudicated_tally(self):
        tally = Counter(layer for layer in self.layers.values() if layer)
        self.assertEqual(
            ADJUDICATED_TALLY,
            dict(sorted(tally.items())),
            "the label tally moved — a transfer landed or a label changed; "
            "the adjudicated state is core 27 / runtime 31 / adapter 4 / mixed 7",
        )


class TestDirectionLock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.layers, cls.by_path = _load_manifest()
        cls.edges = scan_component_edges(cls.by_path)

    def test_no_direction_violation_outside_the_grandfather_list(self):
        violations, _ = find_violations(self.edges, self.layers, VIOLATIONS)
        if violations:
            lines = [
                f"  {src} -> {dst}  ({self.layers[src]} -> {self.layers[dst]})"
                for src, dst in sorted(violations)
            ]
            self.fail(
                "direction violations are not in the grandfather list:\n"
                + "\n".join(lines)
                + f"\n(scanned {len(self.by_path)} component sources, "
                f"{len(self.edges)} edges; VIOLATIONS holds {len(VIOLATIONS)})"
            )

    def test_the_grandfather_list_carries_no_stale_entries(self):
        _, stale = find_violations(self.edges, self.layers, VIOLATIONS)
        if stale:
            lines = [f"  {src} -> {dst}" for src, dst in sorted(stale)]
            self.fail(
                "stale grandfather entries — the edge no longer exists, "
                "shrink the list (the staleness RED forces the shrink at "
                "every transfer):\n" + "\n".join(lines)
            )


class TestPrivacyLeaf(unittest.TestCase):
    """The cheap sub-area constraint of the tree: the Privacy leaf (Q15-era
    refinement §4 of the addendum) — components 18/19 import stdlib and
    each other, never runtime, adapter or mixed."""

    @classmethod
    def setUpClass(cls):
        _, _, cls.by_path = _load_manifest()
        cls.edges = scan_component_edges(cls.by_path)

    def test_the_privacy_components_import_only_stdlib_and_each_other(self):
        for src, dst in sorted(self.edges):
            if src in PRIVACY_COMPONENTS:
                self.assertIn(
                    dst,
                    PRIVACY_COMPONENTS,
                    f"{src} imports {dst} — the Privacy leaf is not a leaf",
                )


class TestRegisterDocDrift(unittest.TestCase):
    """The drift pin (follow-up ruling 2, packet h-e3816aa23f1f):
    docs/layering.md is the durable classification register — its table's
    layer column must equal the manifest `layer` field for every
    component, in BOTH directions (no undocumented component, no
    undocumented row, no mismatched cell). The doc can never disagree
    with the manifest."""

    def test_the_layering_doc_table_matches_the_manifest(self):
        self.assertTrue(
            LAYERING_DOC.is_file(),
            "docs/layering.md — the durable classification register — "
            "is missing",
        )
        doc_table = _doc_layer_table(LAYERING_DOC.read_text(encoding="utf-8"))
        _, layers, _ = _load_manifest()
        manifest_table = {
            path: layer for path, layer in layers.items() if layer
        }
        mismatches = sorted(
            (path, manifest_table.get(path), doc_table.get(path))
            for path in set(manifest_table) | set(doc_table)
            if manifest_table.get(path) != doc_table.get(path)
        )
        self.assertEqual(
            [],
            mismatches,
            "docs/layering.md disagrees with the manifest layer field — "
            "(path, manifest layer, doc layer)",
        )


class TestMutationProof(unittest.TestCase):
    """The checker proven against synthetic data — the wave's mutation
    proofs made permanent: a fake upward edge reddens, a dropped
    grandfather entry reddens, a stale entry reddens, the mixed rank is
    conservative, and the scan captures both mirror forms, the
    function-local form, the dynamic _load_shared form — and neither the
    stdlib __future__ noise nor a relative import."""

    SYNTHETIC_LAYERS = {
        "a.py": "core",
        "b.py": "runtime",
        "c.py": "adapter",
        "d.py": "mixed",
    }
    SYNTHETIC_EDGES = {
        ("a.py", "b.py"),  # core -> runtime: forbidden
        ("b.py", "c.py"),  # runtime -> adapter: forbidden
        ("c.py", "a.py"),  # adapter -> core: allowed
        ("d.py", "a.py"),  # mixed -> core: allowed (mixed ranks as adapter)
    }

    def test_a_fake_upward_edge_is_flagged(self):
        violations, stale = find_violations(
            self.SYNTHETIC_EDGES, self.SYNTHETIC_LAYERS, []
        )
        self.assertEqual({("a.py", "b.py"), ("b.py", "c.py")}, violations)
        self.assertEqual(set(), stale)

    def test_dropping_a_grandfather_entry_turns_its_edge_red(self):
        full = [("a.py", "b.py", "reason one"), ("b.py", "c.py", "reason two")]
        violations, stale = find_violations(
            self.SYNTHETIC_EDGES, self.SYNTHETIC_LAYERS, full[:1]
        )
        self.assertEqual({("b.py", "c.py")}, violations)
        self.assertEqual(set(), stale)

    def test_a_stale_entry_is_flagged(self):
        entries = [
            ("a.py", "b.py", "reason one"),
            ("b.py", "c.py", "reason two"),
            ("x.py", "y.py", "the edge is gone"),
        ]
        violations, stale = find_violations(
            self.SYNTHETIC_EDGES, self.SYNTHETIC_LAYERS, entries
        )
        self.assertEqual(set(), violations)
        self.assertEqual({("x.py", "y.py")}, stale)

    def test_mixed_is_ranked_conservatively_as_adapter(self):
        layers = {"a.py": "core", "b.py": "runtime", "d.py": "mixed"}
        edges = {
            ("a.py", "d.py"),  # core -> mixed: forbidden (conservative)
            ("b.py", "d.py"),  # runtime -> mixed: forbidden (conservative)
            ("d.py", "a.py"),  # mixed -> core: allowed
            ("d.py", "b.py"),  # mixed -> runtime: allowed
        }
        violations, stale = find_violations(edges, layers, [])
        self.assertEqual({("a.py", "d.py"), ("b.py", "d.py")}, violations)
        self.assertEqual(set(), stale)

    def test_the_scan_captures_both_forms_local_and_dynamic_and_skips_noise(self):
        source = (
            "from __future__ import annotations\n"
            "from scripts._common import _error_envelope\n"
            "import _privacy\n"
            "from . import sibling\n"
            "\n"
            "def f():\n"
            "    from scripts.verify_identity import load_registry\n"
            "    relay = _load_shared(\"handoff_channel\")\n"
        )
        by_path = {
            "scripts/_common.py": {},
            "scripts/_privacy.py": {},
            "scripts/verify_identity.py": {},
            "scripts/handoff_channel.py": {},
        }
        edges = _import_edges("scripts/x.py", source, by_path)
        self.assertEqual(
            {
                ("scripts/x.py", "scripts/_common.py"),
                ("scripts/x.py", "scripts/_privacy.py"),
                ("scripts/x.py", "scripts/verify_identity.py"),
                ("scripts/x.py", "scripts/handoff_channel.py"),
            },
            edges,
        )


if __name__ == "__main__":
    unittest.main()