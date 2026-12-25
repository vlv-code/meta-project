"""Layer-boundary direction lock (W11, Assignment 55, branch `w11-layers`).

Every component of `templates/release_manifest.json` carries a `layer`
label — `core` / `runtime` / `adapter`, plus the interim `mixed` for the
components whose content spans layers. The W13b transfer (2026-12-22)
dissolved the mixed set down to its last member WITHOUT moving imports:
`_common` wholesale➔core (Q7 resolved — the inert validation tables +
the envelope/lock family are core, the D5 mismatch stated),
`sync_templates`➔runtime (operational machinery, pin-only) and the docs
38/40/65➔runtime (policy/procedure content — D5: procedural documents
retain runtime). `_inspect_classifier` dissolved to runtime at W13a (its
two inert data blocks moved to the core leaves `scripts/_foreign_rules.py`
and `scripts/_harness_configs.py`, Position B: zero degradation).
`handoff_channel` (Q6) is the last mixed — W13c splits the carrier: the
engine dissolves to runtime and `scripts/_adapters/relay.py` joins as the
adapter component, so the mixed set reaches ZERO (73 components). The
field is additive, an absent label passes for old manifests, and the
schema_version stays ( W8.5 precedent, Q3).

The direction the owner's reference tree locks (adjudicated 2026-12-21):

    adapter ➔ runtime ➔ core        — allowed
    every reverse direction         — forbidden

`mixed` is ranked CONSERVATIVELY as adapter for the direction: a mixed
component may import anything, nothing below it may import it, until the
per-content labels land with the transfers. That is what makes the Q4
edge (verify_identity ➔ detection content inside `_common`) and the
`_common` ambiguity part of the measured set instead of invisible. The
W12 transfer (2026-12-22) resolved the Q4 edge: the detection pair moved
to `scripts/_adapters/harness.py` and the runtime consumers receive the
result by injection — no runtime ➔ adapter edge is created.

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
import sys
import unittest
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests import _layer_graph  # noqa: E402  (the shared W11 resolution helper, A57)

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
# core 27 / runtime 31 / adapter 4 / mixed 7 = 69). The W12 transfer adds
# scripts/_adapters/harness.py (adapter) — the detection pair moved out of
# the mixed `_common`: core 27 / runtime 31 / adapter 5 / mixed 7 = 70.
# The W13a transfer (2026-12-22) adds the two core data leaves
# (scripts/_foreign_rules.py, scripts/_harness_configs.py — the P4/P5
# blocks out of the classifier) and dissolves the classifier mixed ➔
# runtime: core 29 / runtime 32 / adapter 5 / mixed 6 = 72.
# The W13b transfer (2026-12-22) relabels WITHOUT moving imports:
# _common wholesale➔core, sync_templates➔runtime, the docs 38/40/65➔
# runtime — the mixed set's last member is handoff_channel (W13c):
# core 30 / runtime 36 / adapter 5 / mixed 1 = 72.
# The W13c transfer (2026-12-22) splits the carrier out of handoff_channel
# (the owner's (a) choice): the engine dissolves mixed➔runtime and the new
# adapter component scripts/_adapters/relay.py joins — the mixed set reaches
# ZERO: core 30 / runtime 37 / adapter 6 / mixed 0 = 73.
# The W15-α.1 transfer (2026-12-23, A65 ruling R5 cut (a)) EXTRACTS the
# ledger-FILE mechanics out of record_step into a new core component
# (scripts/_ledger_file.py — the journal ops, the builders, RecordStepRefusal
# + the 5-field envelope, the task-row/author-stamp regexes from triage);
# the engines keep physical re-export shims and STAY core until the F1
# flip (α.2): core 31 / runtime 37 / adapter 6 / mixed 0 = 74.
# The W15-α.2 transfer (2026-12-23, A65 GO) LANDS the F1 flip: the engines
# record_step / triage_incident / compact_memory leave core for runtime —
# the D1 design point's engine side (the FILE mechanics already live in
# core, physically split at α.1); labels move, imports do not (every edge
# stays declared — the declaration lock's dynamic parity holds):
# core 28 / runtime 40 / adapter 6 / mixed 0 = 74.
ADJUDICATED_TALLY = {"core": 28, "runtime": 40, "adapter": 6, "mixed": 0}

# The grandfather list — DATA, staleness RED. TDD: shipped empty; the
# failure output of the empty run WAS the measured violation inventory;
# filled from that capture (2026-12-21, the clean RED of this wave —
# 14 edges over 21 component sources / 54 edges scanned). Every entry
# names its reason; the list shrinks at every transfer (staleness RED).
# The W13a transfer shrank it to 13 (24 component sources / 56 edges
# scanned): the `inspect ➔ _inspect_classifier` entry went stale — the
# classifier dissolved to runtime, runtime ➔ runtime is legal — and the
# two new runtime ➔ core edges (inspect ➔ _foreign_rules, classifier ➔
# _harness_configs) are legal on arrival.
# The W13b transfer shrank it to 1: the relabel legalized all 12
# `_common` entries at once (runtime ➔ core, core ➔ core) — demonstrated
# in-memory BEFORE the shrink (the staleness RED fires on exactly those
# 12 while the list still holds them). The survivor is the F1 edge.
# The W13b transfer retired _MIXED_Q7 with its 12 users: `_common` is
# core now (wholesale, not split — the ruling), every `_common` edge is
# legal, and the staleness RED is what forced the shrink (demonstrated
# in-memory before the entries left: all 12 stale at once).
# The W15-α.2 transfer (2026-12-23, A65 GO) EMPTIES the list: the F1 flip
# moves record_step to runtime, so the survivor edge record_step ➔
# verify_identity becomes runtime ➔ runtime legal — the staleness RED
# fired on exactly it (demonstrated in-memory BEFORE the shrink, the W13b
# convention: flipped layers + the 1-entry list → stale = the survivor,
# violations = ∅). The first empty list since 2026-12-21.
VIOLATIONS = [  # (src_path, dst_path, reason)
]


# Resolution + scan live in ONE shared helper since the A57 remediation
# (audit §1: one helper for both test modules) — tests/_layer_graph.py
# serves this module and the declaration lock in
# tests/test_manifests_and_packaging.py. The contract: both mirror forms,
# package+submodule candidates (`from scripts import X` included), nested
# paths preserved, dotted foreign names refused (the last-word match is
# gone), relative imports skipped and pinned absent, the _load_shared
# edges behind a flag — all documented in the helper's docstring.
_module_to_component = _layer_graph.module_to_component
_import_edges = _layer_graph.import_edges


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


def doc_drift_findings(doc_text, manifest_layers):
    """(mismatches, duplicates) between the doc's classification table and
    the manifest's layer field.

    ``mismatches`` — (path, manifest layer, doc layer) for every component
    whose two layers differ (either side absent). ``duplicates`` —
    (path, first layer, second layer) for a component path stated in more
    than one table row: the parse keys by path, so a second row silently
    overwrote the first and the pin PASSED (audit §2, line 46 — the
    auditor's experiment). A duplicate is a finding, never an overwrite.
    """
    pairs = [
        (m.group("path").strip().strip("`"), m.group("layer"))
        for m in DOC_ROW.finditer(doc_text)
    ]
    table = {}
    duplicates = []
    for path, layer in pairs:
        if path in table:
            duplicates.append((path, table[path], layer))
        else:
            table[path] = layer
    mismatches = sorted(
        (path, manifest_layers.get(path), table.get(path))
        for path in set(manifest_layers) | set(table)
        if manifest_layers.get(path) != table.get(path)
    )
    return mismatches, duplicates


# W14 Q10 (packet h-5664767b2a72 — the owner's «да, делаем» 2026-12-23):
# the area axis — the doc's sub-area cell ↔ the manifest `area` field,
# identity after the §7 normalization. DOC_ROW_AREA extends DOC_ROW with
# the sub-area cell group; the helper mirrors doc_drift_findings' rules
# (a "—" cell expects NO area field; duplicates are findings, never
# overwrites).
DOC_ROW_AREA = re.compile(
    r"^\|\s*\d+\s*\|\s*(?P<path>[^|]+?)\s*\|\s*"
    r"(?P<layer>core|runtime|adapter|mixed)\s*\|\s*"
    r"(?P<area>[^|]*?)\s*\|",
    re.MULTILINE,
)

AREA_VOCAB = (
    "Knowledge", "Ledger", "Roles", "Reports", "Update", "Boundaries",
    "Privacy", "Handoff", "Adapters/Common", "Adapters/Claude-Code",
    "spans",
)

# The four genuinely cross-cutting rows (the _common helpers, the
# dissolved classifier, sync_templates, the manifest itself): the doc
# cell is "—" and the manifest carries NO area field.
NO_AREA_PATHS = frozenset((
    "scripts/_common.py",
    "scripts/_inspect_classifier.py",
    "scripts/sync_templates.py",
    "templates/release_manifest.json",
))


def doc_area_findings(doc_text, manifest_areas):
    """(mismatches, duplicates) between the doc's sub-area cells and the
    manifest `area` field (W14 Q10). ``manifest_areas`` maps path -> area
    (None when the field is absent). A "—" doc cell expects NO area
    field; every other cell expects the identity value."""
    pairs = [
        (m.group("path").strip().strip("`"), m.group("area"))
        for m in DOC_ROW_AREA.finditer(doc_text)
    ]
    table = {}
    duplicates = []
    for path, area in pairs:
        if path in table:
            duplicates.append((path, table[path], area))
        else:
            table[path] = area
    mismatches = []
    for path in sorted(set(manifest_areas) | set(table)):
        doc_cell = table.get(path)
        manifest_area = manifest_areas.get(path)
        expected = None if doc_cell in (None, "—") else doc_cell
        if manifest_area != expected:
            mismatches.append((path, manifest_area, doc_cell))
    return mismatches, duplicates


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
        observed = dict(sorted(tally.items()))
        # The W13c pin spells the empty set explicitly (mixed: 0 — the
        # lane's goal): a zero-count layer normalizes to its pin value,
        # while any layer OUTSIDE the pin still reddens.
        for layer in ADJUDICATED_TALLY:
            observed.setdefault(layer, 0)
        unexpected = set(observed) - set(ADJUDICATED_TALLY)
        self.assertEqual(unexpected, set(), f"unadjudicated layer(s): {unexpected}")
        self.assertEqual(
            ADJUDICATED_TALLY,
            observed,
            "the label tally moved — a transfer landed or a label changed; "
            "the adjudicated state is core 28 / runtime 40 / adapter 6 / mixed 0",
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


class TestW15Alpha2EngineFlip(unittest.TestCase):
    """The α.2 flip contract (A65 R5 + GO h-d202f274efcb): the three F1
    engines leave core for runtime — the manifest cells AND the §2 doc
    cells; the measured tally is the flipped adjudication; the grandfather
    list is EMPTY (the survivor edge record_step ➔ verify_identity becomes
    runtime ➔ runtime legal — the D1 note's own prediction: "the engines
    flip back and the staleness RED of the grandfather entry names the
    move"). The flip moves LABELS, not imports: every engine edge stays
    declared — the declaration lock's dynamic parity (include_load_shared
    =True) holds across the flipped layers (tested in
    test_manifests_and_packaging)."""

    ENGINES = (
        "scripts/record_step.py",
        "scripts/triage_incident.py",
        "scripts/compact_memory.py",
    )
    FLIPPED_TALLY = {"core": 28, "runtime": 40, "adapter": 6, "mixed": 0}

    @classmethod
    def setUpClass(cls):
        cls.components, cls.layers, cls.by_path = _load_manifest()
        cls.edges = scan_component_edges(cls.by_path)

    def test_the_three_engines_are_runtime_in_the_manifest(self):
        for path in self.ENGINES:
            with self.subTest(component=path):
                self.assertEqual(
                    self.layers.get(path), "runtime",
                    "the α.2 flip: the F1 engine leaves core for runtime "
                    "(the manifest cell)",
                )

    def test_the_three_engine_cells_are_runtime_in_the_doc(self):
        table = _doc_layer_table(LAYERING_DOC.read_text(encoding="utf-8"))
        for path in self.ENGINES:
            with self.subTest(component=path):
                self.assertEqual(
                    table.get(path), "runtime",
                    "the α.2 flip: the §2 cell must mirror the manifest "
                    "(the drift pin checks both directions)",
                )

    def test_the_measured_tally_is_the_flipped_adjudication(self):
        tally = Counter(layer for layer in self.layers.values() if layer)
        observed = dict(sorted(tally.items()))
        for layer in self.FLIPPED_TALLY:
            observed.setdefault(layer, 0)
        self.assertEqual(
            observed, self.FLIPPED_TALLY,
            "the α.2 flip: core 31 ➔ 28, runtime 37 ➔ 40, the total stays "
            "74 (cells flip, no rows move)",
        )

    def test_the_grandfather_list_is_empty(self):
        self.assertEqual(
            VIOLATIONS, [],
            "the α.2 flip empties the grandfather list — the staleness RED "
            "forces the shrink at the transfer (the survivor edge became "
            "legal)",
        )

    def test_no_measured_direction_violations_remain(self):
        # computed against the EMPTY list: the contract is the fully clean
        # post-flip state — pre-flip this REDs on the survivor itself
        # (core ➔ runtime), which is exactly the move the staleness RED
        # names.
        violations, stale = find_violations(self.edges, self.layers, [])
        self.assertEqual(
            (sorted(violations), sorted(stale)), ([], []),
            "the flip leaves the direction lock fully clean — no "
            "violations, no stale entries",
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

    def test_the_leaf_rejects_external_import_names(self):
        """Audit §1 last bullet (W11.1 review, 2026-12-22): the synthetic
        third-party import passed the profile tests because the scan
        looked only at KNOWN components. The promise is «stdlib + the
        two Privacy modules» — every stated import name is checked
        against sys.stdlib_module_names too (the shared helper carries
        the scan)."""
        from tests import _layer_graph

        by_path = {"scripts/_privacy.py": {}, "scripts/manage_reports.py": {}}
        external = _layer_graph.unscoped_external_names(
            "import requests\nfrom scripts import manage_reports\n", by_path
        )
        self.assertEqual(
            {"requests"},
            external,
            "the external name must be flagged; the component-resolvable "
            "form belongs to the edge scan, not to this check",
        )

    def test_the_privacy_components_state_no_external_names(self):
        from tests import _layer_graph

        _, _, by_path = _load_manifest()
        for path in sorted(PRIVACY_COMPONENTS):
            source = (REPO_ROOT / path).read_text(encoding="utf-8")
            self.assertEqual(
                set(),
                _layer_graph.unscoped_external_names(source, by_path),
                f"{path} states an import name outside stdlib and the leaf",
            )


class TestImportFormParity(unittest.TestCase):
    """Audit §1 (W11.1 review): one import written two ways, only one
    checked. ``from scripts import manage_reports`` keeps the bound name
    in ``node.names`` — reading only ``node.module`` (the value
    ``scripts``) dropped the edge, and the bypass passed the full
    battery. The parity contract: EVERY form that binds a component
    yields the SAME detected edge — ``as`` aliases, multiple names,
    function-local imports included — with NO dependence on a paired
    fallback import. And a dotted FOREIGN package yields no edge at all:
    the last-word match that minted phantom edges is removed."""

    BY_PATH = {
        "scripts/_privacy.py": {},
        "scripts/manage_reports.py": {},
        "scripts/record_obs.py": {},
        "scripts/_adapters/harness.py": {},
    }
    REQUIRER = "scripts/_privacy.py"
    TARGET = "scripts/manage_reports.py"

    CASES = (
        ("direct-package", "from scripts import manage_reports\n"),
        ("direct-package-alias", "from scripts import manage_reports as mr\n"),
        (
            "direct-package-multi",
            "from scripts import record_obs, manage_reports\n",
            {
                ("scripts/_privacy.py", "scripts/record_obs.py"),
                ("scripts/_privacy.py", "scripts/manage_reports.py"),
            },
        ),
        ("dotted-module", "from scripts.manage_reports import validate_report\n"),
        ("bare-mirror", "from manage_reports import validate_report\n"),
        ("plain-import", "import scripts.manage_reports\n"),
        (
            "function-local",
            "def w11_test_import():\n"
            "    from scripts import manage_reports\n"
            "    return manage_reports.__name__\n",
        ),
    )

    def test_every_form_yields_the_same_detected_edge(self):
        for name, source, *expected in self.CASES:
            want = expected[0] if expected else {(self.REQUIRER, self.TARGET)}
            with self.subTest(form=name):
                self.assertEqual(
                    want,
                    _import_edges(self.REQUIRER, source, self.BY_PATH),
                    "the form must yield the same edge as the direct form, "
                    "independent of any paired fallback import",
                )

    def test_a_dotted_foreign_package_yields_no_edge(self):
        source = (
            "import other_package.manage_reports\n"
            "from other_package import manage_reports\n"
            "import other_package._privacy\n"
        )
        self.assertEqual(
            set(),
            _import_edges(self.REQUIRER, source, self.BY_PATH),
            "a foreign dotted name must not resolve through the last word",
        )

    def test_the_nested_package_forms_preserve_the_path(self):
        """Audit §3 last bullet: the forms of the future scripts/_adapters/
        layout must keep the nested package path — all of them yield an
        EMPTY edge set today."""
        cases = (
            ("dynamic _load_shared", 'x = _load_shared("_adapters.harness")\n'),
            ("dotted bare module", "from _adapters.harness import detect\n"),
            ("package + submodule", "from scripts._adapters import harness\n"),
            ("full dotted module", "from scripts._adapters.harness import detect\n"),
        )
        by_path = {"scripts/_adapters/harness.py": {}}
        for label, source in cases:
            with self.subTest(form=label):
                self.assertEqual(
                    {("hooks/dispatch.py", "scripts/_adapters/harness.py")},
                    _import_edges("hooks/dispatch.py", source, by_path),
                )

    def test_no_component_uses_a_relative_import(self):
        """The census of 2026-12-22 (audit §1): NO component uses a
        relative import — so the recorded decision is FORBID, not
        resolve: the scanner skips relative forms (node.level > 0) and
        this pin keeps the skip from becoming a blind spot. A component
        that grows one reddens here and forces an explicit decision."""
        _, _, by_path = _load_manifest()
        offenders = []
        for path in sorted(by_path):
            tree = ast.parse((REPO_ROOT / path).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.level:
                    offenders.append(f"{path}:{node.lineno}")
        self.assertEqual(
            [],
            offenders,
            "relative imports in components are forbidden by the A57 "
            "decision — resolve them explicitly or remove them",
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
        doc_text = LAYERING_DOC.read_text(encoding="utf-8")
        _, layers, _ = _load_manifest()
        manifest_table = {
            path: layer for path, layer in layers.items() if layer
        }
        mismatches, duplicates = doc_drift_findings(doc_text, manifest_table)
        self.assertEqual(
            [],
            duplicates,
            "docs/layering.md carries a duplicate classification row — "
            "the same component path in two rows (path, first layer, "
            "second layer)",
        )
        self.assertEqual(
            [],
            mismatches,
            "docs/layering.md disagrees with the manifest layer field — "
            "(path, manifest layer, doc layer)",
        )

    def test_duplicate_rows_are_rejected(self):
        """Audit §2 (line 46): the parse keys the table by path — a second
        row for the same component with a DIFFERENT layer silently
        overwrote the first and the pin PASSED. The fixture is the
        audit's experiment: the duplicate must be a finding, not an
        overwrite."""
        text = (
            "| 1 | `scripts/a.py` | adapter | x |\n"
            "| 1 | `scripts/a.py` | core | x |\n"
        )
        mismatches, duplicates = doc_drift_findings(
            text, {"scripts/a.py": "core"}
        )
        self.assertEqual(
            [("scripts/a.py", "adapter", "core")],
            duplicates,
            "the same path in two rows is a duplicate finding",
        )


    def test_the_area_field_matches_the_doc_sub_area_cells(self):
        """W14 Q10 (packet h-5664767b2a72): the manifest `area` field is
        the ADDITIVE, consistency-checked copy of the doc's sub-area
        cell — identity both directions after the §7 normalization (the
        provisional Reports* markers retire, the Q12 rows become Update).
        The dash rows — the four genuinely cross-cutting components —
        carry NO area field. The layer DIRECTION lock still consumes the
        layer axis only: area pins the domain-map axis to the doc, never
        the direction rule."""
        doc_text = LAYERING_DOC.read_text(encoding="utf-8")
        data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        manifest_areas = {
            str(c.get("path", "")): c.get("area")
            for c in data.get("components", [])
        }
        mismatches, duplicates = doc_area_findings(doc_text, manifest_areas)
        self.assertEqual([], duplicates, "duplicate classification rows")
        self.assertEqual(
            [], mismatches,
            "docs/layering.md sub-area cells disagree with the manifest "
            "area field — (path, manifest area, doc cell)",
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


# ---------------------------------------------------------------------------
# C1 — the detection-consumer pin (audit «Дополнительная проверка», lines
# 65-67 of the W11.1 review): exactly the two names the register moves at
# the first transfer — detect_host_harness and HOST_HARNESS_SIGNATURES.
# The audit explicitly calls a full per-symbol allowlist overkill; the pin
# is BOUNDED to these two, the list shrinks at transfer time (staleness is
# symmetric — a vanished consumer reddens too), and the mechanism is the
# data-pin precedent (the grandfather list, the ADJUDICATED_TALLY): a NEW
# consumer site reddens the pin and forces an explicit update.
#
# Usage = code, surveyed by AST over scripts/, hooks/ and tests/: import
# aliases, Name references, Attribute attributes — plus EXACT string
# constants in production sources only (hooks/dispatch's getattr fallback
# is a real resolution site; test-module reason text, comments, docstrings
# and method names are never consumers). The source-scan pins that name
# the tokens as TEXT (test_verify_identity's TestSingleHostDetectionSource)
# stay register participants of the transfer (docs/layering.md §5, the
# path-referencing pins) — the suite itself catches them when the tokens
# move; this pin is the code-consumer inventory.
# ---------------------------------------------------------------------------

DETECTION_NAMES = ("detect_host_harness", "HOST_HARNESS_SIGNATURES")

# file -> the detection names it uses as code. TDD: shipped EMPTY; the
# failure output of the empty run WAS the survey of the real tree (the
# capture of 2026-12-22, C:/tmp/a57_c1_red.txt); filled from it. The
# transfer SHRINKS this list: each moved consumer leaves the table and
# the staleness leg of the pin reddens until it does. The W12 transfer
# landed that shrink — 7 entries to 4: the runtime consumers left by
# injection, install's dead import dropped, the adapter module joined as
# the single source (its usage = the annotation target + the loop Name;
# the def line is a definition, not a usage).
DETECTION_CONSUMERS = {
    "hooks/dispatch.py": ("detect_host_harness",),
    "adapters/harness.py": ("HOST_HARNESS_SIGNATURES",),
    "tests/test_inspect_meta_project.py": ("detect_host_harness",),
    "tests/test_verify_identity.py": ("detect_host_harness",),
}


def _detection_usage(source, production):
    """The detection names one source uses as code (see the block above)."""
    used = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            used.update(
                alias.name
                for alias in node.names
                if alias.name in DETECTION_NAMES
            )
        elif isinstance(node, ast.Name) and node.id in DETECTION_NAMES:
            used.add(node.id)
        elif isinstance(node, ast.Attribute) and node.attr in DETECTION_NAMES:
            used.add(node.attr)
        elif (
            production
            and isinstance(node, ast.Constant)
            and node.value in DETECTION_NAMES
        ):
            used.add(node.value)
    return used


def _detection_consumer_table():
    """The surveyed file -> names table over scripts/, hooks/, adapters/
    and tests/ (the W15 P2-1 promotion moved the adapter domain to the
    root; a missing directory scans as empty)."""
    table = {}
    for directory in ("scripts", "hooks", "adapters", "tests"):
        directory_root = REPO_ROOT / directory
        if not directory_root.is_dir():
            continue
        for path in sorted(directory_root.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            used = _detection_usage(
                path.read_text(encoding="utf-8"),
                production=directory in ("scripts", "hooks", "adapters"),
            )
            if used:
                table[
                    path.relative_to(REPO_ROOT).as_posix()
                ] = tuple(sorted(used))
    return table


class TestDetectionConsumerPin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.surveyed = _detection_consumer_table()

    def test_the_consumer_pin_matches_the_survey(self):
        expected = {
            path: set(names) for path, names in DETECTION_CONSUMERS.items()
        }
        actual = {path: set(names) for path, names in self.surveyed.items()}
        changed = sorted(
            path
            for path in set(expected) | set(actual)
            if expected.get(path) != actual.get(path)
        )
        if changed:
            lines = [
                f"  {path}: pin={sorted(expected.get(path) or [])} "
                f"tree={sorted(actual.get(path) or [])}"
                for path in changed
            ]
            self.fail(
                "the detection-consumer pin disagrees with the tree — a "
                "consumer moved (new site, lost site or changed names); "
                "update DETECTION_CONSUMERS explicitly; the transfer "
                "shrinks the list:\n" + "\n".join(lines)
            )

    def test_the_survey_finds_the_post_transfer_participants(self):
        """The pin's floor, re-pointed at the W12 post-transfer surface:
        the adapter consumer (hooks/dispatch.py — the direct import, the
        Name use and the loader getattr) and the single source itself
        (adapters/harness.py) must be in the survey — if the scan
        ever stopped seeing them, the pin above could pass on an empty
        table. The former register participants (verify_identity,
        inspect_meta_project, install) left the consumer set BY DESIGN:
        the runtime files receive the detection result by injection and
        install's dead import is gone."""
        expected = {
            "hooks/dispatch.py": {"detect_host_harness"},
            "adapters/harness.py": {"HOST_HARNESS_SIGNATURES"},
        }
        for path, names in expected.items():
            with self.subTest(path=path):
                self.assertIn(path, self.surveyed)
                self.assertTrue(
                    names <= set(self.surveyed[path]),
                    f"{path}: expected {sorted(names)} in the survey",
                )


class TestRootAdaptersPromotion(unittest.TestCase):
    """W15 phase 2 P2-1 (A67): the root adapters/ promotion — the §6
    namespace mechanism executed at the root (the W12 rejection grounds
    resolved: the boundaries mapping + the DIST_PATHS entry). The RED
    contract: the layout, the manifest, the resolver coverage, the
    declaration parity and the boundary mapping — the locks must SEE the
    moved edges (the blind-spot failure mode is worse than a red), and
    the OLD scripts/_adapters paths are REFUSED."""

    @classmethod
    def setUpClass(cls):
        _, cls.layers, cls.by_path = _load_manifest()

    def test_the_root_layout_holds_the_two_modules(self):
        self.assertTrue(
            (REPO_ROOT / "adapters" / "harness.py").is_file(),
            "adapters/harness.py must exist at the root",
        )
        self.assertTrue(
            (REPO_ROOT / "adapters" / "relay.py").is_file(),
            "adapters/relay.py must exist at the root",
        )
        self.assertFalse(
            (REPO_ROOT / "scripts" / "_adapters").exists(),
            "scripts/_adapters/ must be GONE entirely (the promotion)",
        )

    def test_the_manifest_declares_the_root_paths(self):
        self.assertIn("adapters/harness.py", self.by_path)
        self.assertIn("adapters/relay.py", self.by_path)
        self.assertEqual(
            [p for p in self.by_path if p.startswith("scripts/_adapters/")],
            [],
            "no manifest component may keep an old scripts/_adapters path",
        )
        for path in ("adapters/harness.py", "adapters/relay.py"):
            self.assertEqual(self.by_path[path].get("kind"), "script", path)
            self.assertEqual(self.by_path[path].get("layer"), "adapter", path)

    def test_the_resolver_covers_the_root_domain(self):
        self.assertEqual(
            _module_to_component("adapters.harness", self.by_path),
            "adapters/harness.py",
        )
        self.assertEqual(
            _module_to_component("adapters.relay", self.by_path),
            "adapters/relay.py",
        )

    def test_the_old_paths_are_refused(self):
        """Adversarial: the old dotted forms resolve to NOTHING once the
        components moved, and the bare leg stays scripts-only — no
        bare-side rule for the root domain (measured at the promotion:
        no consumer writes a bare adapter import; the semantics are
        locked, not accidental)."""
        self.assertIsNone(
            _module_to_component("_adapters.harness", self.by_path),
            "the old bare-dotted form must be refused",
        )
        self.assertIsNone(
            _module_to_component("scripts._adapters.harness", self.by_path),
            "the old prefixed-dotted form must be refused",
        )
        self.assertIsNone(
            _module_to_component("harness", self.by_path),
            "no bare-side rule: a bare name resolves through scripts/ only",
        )
        self.assertIsNone(
            _module_to_component("relay", self.by_path),
            "no bare-side rule for the carrier either",
        )

    def test_the_locks_see_the_moved_dispatch_edge(self):
        source = (REPO_ROOT / "hooks" / "dispatch.py").read_text(encoding="utf-8")
        edges = _import_edges("hooks/dispatch.py", source, self.by_path)
        self.assertIn(
            ("hooks/dispatch.py", "adapters/harness.py"), edges,
            "the static form + the dynamic _load_shared edge must resolve "
            "to the root component (the declaration-lock coverage)",
        )
        entry = self.by_path["hooks/dispatch.py"]
        declared = (
            set(entry.get("requires") or [])
            | set(entry.get("lazy_requires") or [])
            | set(entry.get("optional_requires") or [])
        )
        self.assertIn(
            "adapters/harness.py", declared,
            "the moved edge must stay declared (declaration parity)",
        )

    def test_the_boundary_gate_maps_the_root_package(self):
        """Q4: adapters/** maps YELLOW — the promotion's boundary
        prerequisite (the W12 rejection ground #1, resolved)."""
        boundaries_path = (
            REPO_ROOT / ".agents" / "project_knowledge" / "boundaries.md"
        )
        if not boundaries_path.is_file():
            # ADR #23 mirror guard (A68): the dist mirror carries
            # .agents/plugins only - the live boundary policy is dev-only,
            # so the read below would ERROR on the mirror. The idiom is the
            # suite's: the sibling skipTest guards in test_docs_invariants
            # (the audit-tree and weak_spots pins read the same slices).
            self.skipTest(
                "dogfood-branch contract (ADR #23): requires live "
                ".agents/project_knowledge/boundaries.md"
            )
        text = boundaries_path.read_text(encoding="utf-8")
        yellow = text.split("## Yellow Zone")[1].split("## Red Zone")[0]
        self.assertIn(
            "`adapters/**`", yellow,
            "the Yellow zone must map adapters/** (the Default Deny "
            "prerequisite of the promotion)",
        )


if __name__ == "__main__":
    unittest.main()