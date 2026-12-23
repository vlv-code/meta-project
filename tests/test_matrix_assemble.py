"""A25 (packet h-325fca616bd6): the matrix pilot — the read-only assembler
contract and the assembled-vs-locks diff harness.

The harness is the diff: it extracts, at runtime, every rule phrase the
existing contract locks pin for dispatcher-loop.md (the wave-U sync locks and
the wave-S rule-presence assertions, via the lock modules themselves), and
asserts that the assembled matrix output for the corresponding selection
carries every one of them. Inclusion only — the locks are never edited. A
locked rule with no natural block goes in the EXEMPT table below (the
executable residue of the report); an exemption no lock pins anymore turns
red, so the table cannot go stale silently.

The assembler unit tests run on synthetic temp stores: selection by
role/situation/phase, requires resolution with cycle and unknown-id
detection, provenance, the read-only guarantee (the tree is byte-identical
around a run) and the refusal envelopes.
"""

from __future__ import annotations

import ast
import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import tests._dogfood as _dogfood
except ImportError:  # the helper ships with the test tree
    _dogfood = None

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "matrix_assemble.py"
STORE_REL = "skills/relay-handoff/references/matrix/dispatcher-loop.blocks.json"
STORE_PATH = REPO_ROOT / STORE_REL
WU_LOCK = REPO_ROOT / "tests" / "test_wave_u_contracts.py"
WS_LOCK = REPO_ROOT / "tests" / "test_wave_s_relay.py"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _flat(text: str) -> str:
    """The lock idiom: a phrase may wrap in the file, not in the lock."""
    return " ".join(text.split())


def _run(*extra: str, repo_root=None, timeout: int = 60):
    cmd = [sys.executable, "-B", str(SCRIPT_PATH)]
    if repo_root is not None:
        cmd += ["--repo-root", str(repo_root)]
    cmd += list(extra)
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8",
        cwd=str(repo_root) if repo_root is not None else str(REPO_ROOT),
        timeout=timeout,
    )


# ---------------------------------------------------------------------------
# The lock extraction: what the existing contract locks pin for
# dispatcher-loop.md. Read from the lock modules themselves, so a lock that
# grows a phrase grows the harness obligation with it.
# ---------------------------------------------------------------------------

def _extract_wave_u_phrases() -> list:
    """Every phrase the TestDispatcherLoopWaveU locks pin (label-filtered:
    dispatcher-loop.md and the recovery ladder, never chain-protocol.md)."""
    tree = ast.parse(WU_LOCK.read_text(encoding="utf-8"))
    out = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.ClassDef) and node.name == "TestDispatcherLoopWaveU"):
            continue
        for call in ast.walk(node):
            if not isinstance(call, ast.Call):
                continue
            name = getattr(call.func, "id", getattr(call.func, "attr", ""))
            if name != "_assert_phrases" or len(call.args) < 4:
                continue
            label = call.args[3]
            if not (isinstance(label, ast.Constant) and isinstance(label.value, str)):
                continue
            if "dispatcher-loop" not in label.value and "recovery ladder" not in label.value:
                continue
            phrases = call.args[2]
            if isinstance(phrases, (ast.List, ast.Tuple)):
                out.extend(
                    e.value for e in phrases.elts
                    if isinstance(e, ast.Constant) and isinstance(e.value, str)
                )
    return out


def _extract_wave_s_phrases() -> list:
    """Every phrase the TestDispatcherLoopReference locks pin (wave S)."""
    tree = ast.parse(WS_LOCK.read_text(encoding="utf-8"))
    out = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.ClassDef) and node.name == "TestDispatcherLoopReference"):
            continue
        for call in ast.walk(node):
            if not isinstance(call, ast.Call):
                continue
            if getattr(call.func, "attr", "") != "_assert_phrases":
                continue
            for arg in call.args:
                if isinstance(arg, (ast.List, ast.Tuple)):
                    out.extend(
                        e.value for e in arg.elts
                        if isinstance(e, ast.Constant) and isinstance(e.value, str)
                    )
    return out


def _extract_superseded_exclusions() -> list:
    """The old wording the one-role-limitation lock forbids (assertNotIn
    family): extracted from the lock's own tuple so it cannot go stale."""
    tree = ast.parse(WU_LOCK.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "test_the_one_role_limitation_is_gone":
            for sub in ast.walk(node):
                if isinstance(sub, ast.For) and isinstance(sub.iter, (ast.List, ast.Tuple)):
                    return [
                        e.value for e in sub.iter.elts
                        if isinstance(e, ast.Constant) and isinstance(e.value, str)
                    ]
    return []


def _wave_u_module():
    import tests.test_wave_u_contracts as wu
    return wu


# ---------------------------------------------------------------------------
# A41 (packet h-ea322983eb53): the observational-source lock family. The
# month archive is the preserved observational history and a W7-carried
# path by design (--rebind relocated the cited parts exactly as the
# resolver contract prescribes), so the observational half of the
# harness-surface lock accepts the FAMILY — the primary OR any
# archive/observations_*.md — while the weak_spots half stays strict on
# the primary. The helper answers the whole lock as a question, so the
# pins can turn its rejections against synthetic sets
# (TestObservationalSourceLockFamily).
# ---------------------------------------------------------------------------

OBSERVATIONS_PRIMARY = ".agents/project_knowledge/observations.md"
WEAK_SPOTS_PRIMARY = ".agents/project_knowledge/weak_spots.md"
_OBSERVATIONS_ARCHIVE_PREFIX = ".agents/project_knowledge/archive/observations_"


def _is_observations_family(path: str) -> bool:
    """True for the primary observations.md or any month archive of the
    family (.agents/project_knowledge/archive/observations_*.md)."""
    return path == OBSERVATIONS_PRIMARY or (
        path.startswith(_OBSERVATIONS_ARCHIVE_PREFIX) and path.endswith(".md")
    )


def _observational_sources_hold(sources) -> bool:
    """The observational half of the harness-surface source lock (roadmap
    12.2), as a question: at least one cited path in the observations
    family AND the weak_spots primary cited. It REJECTS the code-only set
    (the failure mode the lock exists for), an observations-family set
    without weak_spots, and the empty set; it ACCEPTS the pre-apply shape
    (primary cited) and the post-apply shape (month archive cited)."""
    return (
        any(_is_observations_family(path) for path in sources)
        and WEAK_SPOTS_PRIMARY in sources
    )


class _StoreBuilder:
    """A synthetic block store for the assembler unit tests."""

    @staticmethod
    def block(block_id: str, text: str = "rule text", phase: str = "rules",
              roles=None, situations=None, requires=None, sources=None,
              owner: str = "framework", revision: int = 1) -> dict:
        return {
            "id": block_id,
            "revision": revision,
            "phase": phase,
            "applies_to": {
                "roles": list(roles or []),
                "situations": list(situations or []),
            },
            "requires": list(requires or []),
            "text": text,
            "sources": sources if sources is not None else [
                {"path": "skills/relay-handoff/references/dispatcher-loop.md",
                 "lines": "1-2"}
            ],
            "owner": owner,
        }

    @staticmethod
    def write(root: Path, blocks: list, **top) -> Path:
        store = {
            "schema_version": "1.0.0",
            "store": top.get("store", "synthetic"),
            "blocks": blocks,
        }
        path = root / "blocks.json"
        path.write_text(json.dumps(store, ensure_ascii=False), encoding="utf-8")
        return path


class MatrixAssemblerTest(unittest.TestCase):
    """The assembler contract: selection, requires resolution, provenance,
    refusals and the read-only guarantee. Zero dependencies, prints only."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def _run_store(self, *extra: str):
        return _run("--store", str(self.root / "blocks.json"), *extra,
                    repo_root=self.root)

    def test_selects_every_block_by_default_in_id_order(self):
        _StoreBuilder.write(self.root, [
            _StoreBuilder.block("DL-02", text="second"),
            _StoreBuilder.block("DL-01", text="first"),
        ])
        res = self._run_store("--json")
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        payload = json.loads(res.stdout)
        self.assertEqual(payload["selected"], ["DL-01", "DL-02"])
        self.assertIn("first", payload["text"])
        # the assembled order is the id order, not the store order
        self.assertLess(payload["text"].index("first"), payload["text"].index("second"))

    def test_role_and_situation_filters_and_the_universal_default(self):
        _StoreBuilder.write(self.root, [
            _StoreBuilder.block("DL-01", text="universal rule"),          # applies to all
            _StoreBuilder.block("DL-02", text="dispatcher rule",
                                roles=["agent-intake-dispatcher"],
                                situations=["route"]),
            _StoreBuilder.block("DL-03", text="chain rule",
                                roles=["agent-quality-guardian"],
                                situations=["chain"]),
        ])
        payload = json.loads(self._run_store("--json").stdout)
        self.assertEqual(payload["selected"], ["DL-01", "DL-02", "DL-03"])
        res = self._run_store("--json", "--role", "agent-intake-dispatcher")
        self.assertEqual(json.loads(res.stdout)["selected"], ["DL-01", "DL-02"])
        res = self._run_store("--json", "--role", "agent-dev-lead")
        self.assertEqual(json.loads(res.stdout)["selected"], ["DL-01"])
        res = self._run_store("--json", "--situation", "chain")
        self.assertEqual(json.loads(res.stdout)["selected"], ["DL-01", "DL-03"])

    def test_phase_filter(self):
        _StoreBuilder.write(self.root, [
            _StoreBuilder.block("DL-01", phase="watch", text="watch rule"),
            _StoreBuilder.block("DL-02", phase="rules", text="rules rule"),
        ])
        payload = json.loads(self._run_store("--json", "--phase", "watch").stdout)
        self.assertEqual(payload["selected"], ["DL-01"])

    def test_requires_pulls_in_blocks_the_filters_exclude(self):
        _StoreBuilder.write(self.root, [
            _StoreBuilder.block("DL-01", text="requirer", roles=["agent-intake-dispatcher"]),
            _StoreBuilder.block("DL-02", text="required", roles=["agent-quality-guardian"],
                                requires=[]),
            _StoreBuilder.block("DL-03", text="other"),
        ])
        # DL-02 does not require DL-01 here; rewire: DL-01 requires DL-02,
        # and DL-03 belongs to a role the filter excludes
        _StoreBuilder.write(self.root, [
            _StoreBuilder.block("DL-01", text="requirer", roles=["agent-intake-dispatcher"],
                                requires=["DL-02"]),
            _StoreBuilder.block("DL-02", text="required", roles=["agent-quality-guardian"]),
            _StoreBuilder.block("DL-03", text="other", roles=["agent-dev-lead"]),
        ])
        res = self._run_store("--json", "--role", "agent-intake-dispatcher")
        payload = json.loads(res.stdout)
        # DL-02 matches no filter yet rides in through the requires edge
        self.assertEqual(payload["selected"], ["DL-01", "DL-02"])
        self.assertIn("required", payload["text"])

    def test_requires_resolves_transitively(self):
        _StoreBuilder.write(self.root, [
            _StoreBuilder.block("DL-01", requires=["DL-02"]),
            _StoreBuilder.block("DL-02", requires=["DL-03"]),
            _StoreBuilder.block("DL-03", text="deep"),
        ])
        payload = json.loads(self._run_store("--json").stdout)
        self.assertEqual(payload["selected"], ["DL-01", "DL-02", "DL-03"])

    def test_unknown_requires_id_is_refused_fail_closed(self):
        _StoreBuilder.write(self.root, [
            _StoreBuilder.block("DL-01", requires=["DL-99"]),
        ])
        res = self._run_store()
        self.assertEqual(res.returncode, 2, f"stdout={res.stdout!r}")
        self.assertIn("[MATRIX_REFUSED]", res.stderr)
        self.assertIn("DL-99", res.stderr)
        self.assertEqual(res.stdout, "")

    def test_requires_cycle_is_refused_and_names_the_cycle(self):
        _StoreBuilder.write(self.root, [
            _StoreBuilder.block("DL-01", requires=["DL-02"]),
            _StoreBuilder.block("DL-02", requires=["DL-01"]),
        ])
        res = self._run_store()
        self.assertEqual(res.returncode, 2, f"stdout={res.stdout!r}")
        self.assertIn("[MATRIX_REFUSED]", res.stderr)
        self.assertIn("cycle", res.stderr.lower())
        self.assertEqual(res.stdout, "")

    def test_missing_and_malformed_stores_are_refused(self):
        res = self._run_store()
        self.assertEqual(res.returncode, 1, f"stdout={res.stdout!r}")
        self.assertIn("[MATRIX_UNREADABLE]", res.stderr)
        self.assertEqual(res.stdout, "")
        # malformed JSON
        (self.root / "blocks.json").write_text("{not json", encoding="utf-8")
        res = self._run_store()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[MATRIX_UNREADABLE]", res.stderr)
        # a block missing a required field
        (self.root / "blocks.json").write_text(json.dumps({
            "schema_version": "1.0.0", "store": "synthetic",
            "blocks": [{"id": "DL-01", "phase": "rules", "sources": [], "owner": "framework"}],
        }), encoding="utf-8")
        res = self._run_store()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[MATRIX_UNREADABLE]", res.stderr)
        # duplicate ids
        _StoreBuilder.write(self.root, [
            _StoreBuilder.block("DL-01"), _StoreBuilder.block("DL-01"),
        ])
        res = self._run_store()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[MATRIX_UNREADABLE]", res.stderr)

    def test_provenance_lists_every_selected_block_with_its_sources(self):
        _StoreBuilder.write(self.root, [
            _StoreBuilder.block("DL-01", sources=[
                {"path": "skills/relay-handoff/references/dispatcher-loop.md", "lines": "3-22"},
                ".agents/project_knowledge/observations.md",
            ]),
            _StoreBuilder.block("DL-02"),
        ])
        payload = json.loads(self._run_store("--json").stdout)
        prov = {e["id"]: e for e in payload["provenance"]}
        self.assertEqual(set(prov), {"DL-01", "DL-02"})
        first = prov["DL-01"]["sources"]
        self.assertEqual(first[0], {"path": "skills/relay-handoff/references/dispatcher-loop.md",
                                    "lines": "3-22"})
        self.assertEqual(first[1], {"path": ".agents/project_knowledge/observations.md",
                                    "lines": None})
        self.assertEqual(payload["selected"], ["DL-01", "DL-02"])

    def test_text_mode_renders_the_blocks_and_the_provenance_footer(self):
        _StoreBuilder.write(self.root, [
            _StoreBuilder.block("DL-01", text="the rule text", phase="watch"),
        ])
        res = self._run_store()
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertIn("[DL-01]", res.stdout)
        self.assertIn("the rule text", res.stdout)
        self.assertIn("PROVENANCE", res.stdout)
        self.assertIn("dispatcher-loop.md", res.stdout)

    def test_the_assembler_is_read_only_and_writes_nothing(self):
        _StoreBuilder.write(self.root, [_StoreBuilder.block("DL-01")])

        def digest() -> str:
            h = hashlib.sha256()
            for path in sorted(self.root.rglob("*")):
                if path.is_file():
                    h.update(str(path.relative_to(self.root)).encode("utf-8"))
                    h.update(path.read_bytes())
            return h.hexdigest()

        before = digest()
        res = self._run_store()
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        self.assertEqual(digest(), before, "the assembler must not touch the tree")
        # and the assembly path itself carries no write flag: the resolver's write modes are the separate gated --bind / --rebind subcommands
        help_res = _run("--help", repo_root=self.root)
        self.assertEqual(help_res.returncode, 0)
        self.assertNotIn("--out", help_res.stdout)
        self.assertNotIn("--write", help_res.stdout)

    def test_json_payload_shape_is_locked(self):
        _StoreBuilder.write(self.root, [_StoreBuilder.block("DL-01")])
        payload = json.loads(self._run_store("--json").stdout)
        self.assertEqual(
            set(payload),
            {"store", "selected", "text", "provenance"},
        )
        self.assertEqual(payload["store"], "synthetic")


class LocksDiffHarness(unittest.TestCase):
    """The assembled-vs-locks diff: every rule phrase the existing contract
    locks pin for dispatcher-loop.md must appear in the assembled output for
    the corresponding selection. Inclusion only - the locks are never edited.

    A locked rule with no natural block goes in EXEMPT with its reason (the
    executable residue of the A25 report); an exemption no lock pins anymore
    turns red, so the table cannot go stale silently."""

    #: phrase -> reason. Expected EMPTY for the pilot: every locked phrase
    #: has a natural block. The table exists so the next locked rule that
    #: resists blockhood becomes a reportable, visible decision - never a
    #: silently weakened lock and never a forced block.
    EXEMPT = {}

    @classmethod
    def setUpClass(cls):
        cls.wu = _wave_u_module()
        cls.locked = sorted(
            set(_extract_wave_u_phrases()) | set(_extract_wave_s_phrases())
        )
        cls.exclusions = sorted(
            set(_extract_superseded_exclusions()) | set(cls.wu.RULE_15_SUPERSEDED)
        )
        res = _run("--json")
        if res.returncode != 0:  # pragma: no cover - diagnostics for RED
            raise AssertionError(
                f"the assembler refuses the real store: {res.stderr!r}"
            )
        cls.payload = json.loads(res.stdout)
        cls.assembled = cls.payload["text"]
        cls.flat = _flat(cls.assembled)

    def _assemble(self, *extra: str) -> str:
        res = _run("--json", *extra)
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        return _flat(json.loads(res.stdout)["text"])

    def test_the_lock_extraction_sees_the_real_locks(self):
        # The harness discriminates: if the extraction ever finds nothing
        # (renamed class, moved call), the inclusion test below would pass
        # vacuously - this lock fails first.
        self.assertGreater(len(self.locked), 40,
                           f"only {len(self.locked)} phrases extracted - "
                           "the lock extraction went blind")
        for probe in ("3 fix rounds", "handoff_channel.py doctor", "Egress cross-check"):
            self.assertIn(probe, self.locked)
        self.assertGreater(len(self.exclusions), 3)

    def test_every_locked_phrase_appears_in_the_assembled_output(self):
        missing = [
            phrase for phrase in self.locked
            if phrase not in self.flat and phrase not in self.EXEMPT
        ]
        stale = [phrase for phrase in self.EXEMPT if phrase not in self.locked]
        self.assertEqual(
            stale, [],
            "EXEMPT carries phrases no lock pins anymore - drop them",
        )
        self.assertEqual(
            missing, [],
            "locked rule phrases the assembled matrix output does not carry "
            "(force a block or move the phrase to EXEMPT with a reason)",
        )

    def test_the_rule_15_agreement_lock_holds_on_the_assembled_output(self):
        # The lock's own checker, run against the matrix output: the
        # assembled text carries every sentence of template rule 15 and none
        # of the superseded wording.
        self.wu._assert_rule_15_agreement(
            self, self.assembled, "assembled dispatcher-loop matrix (A25)"
        )

    def test_the_ordering_locks_hold_on_the_assembled_output(self):
        flat = self.flat
        self.assertLess(flat.index("--assignment-open"),
                        flat.index("confirmed by the user"))
        change = flat.index("--assignment-mode <N> --mode <route|chain> --summary")
        self.assertLess(change, flat.index(self.wu.IN_FLIGHT))
        self.assertLess(flat.index(self.wu.IN_FLIGHT),
                        flat.index("reaches every role of the chain"))
        self.assertEqual(flat.count(self.wu.IN_FLIGHT), 1, "said once")
        # the recovery ladder keeps its rung order inside the assembled output
        ladder = self._assemble("--phase", "recovery")
        self.assertLess(ladder.index("up to 3"), ladder.index("`ground-meta-project`"))
        self.assertLess(ladder.index("`ground-meta-project`"), ladder.index("variant C"))

    def test_the_superseded_wording_stays_out_of_the_assembled_output(self):
        for old in self.exclusions:
            self.assertNotIn(old, self.flat,
                             f"the assembly resurrects superseded wording {old!r}")

    def test_the_situation_selections_carry_their_own_rules(self):
        # route: the routing rule qualifies the monopoly and the relay duty
        route = self._assemble("--situation", "route")
        self.assertIn("never sent role to role", route)
        # chain: the roster-peer routing and the chain pointer ride along
        chain = self._assemble("--situation", "chain")
        self.assertIn("roster peers", chain)
        self.assertIn("`chain-protocol.md`", chain)
        # the watch phase carries the ack-first discipline and the format set
        watch = self._assemble("--phase", "watch")
        self.assertIn("ack", watch)
        self.assertIn("body_chars", watch)

    def test_template_rules_classification_is_complete_and_disjoint(self):
        # The eight-stored-prompts family pins every template rule; for the
        # dispatcher-loop pilot the rules split into those with a natural
        # block and those reported without one. The classification covers
        # all 16 template rules exactly once - a rule moving between the
        # lists turns this lock, so the split cannot rot silently.
        covered = {5, 15}
        report_only = {1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13, 14, 16}
        self.assertEqual(covered | report_only, set(range(1, 17)))
        self.assertEqual(covered & report_only, set())
        # rule 15 rides the agreement lock (above); rule 5 rides its
        # substance phrases in the assembled output
        for phrase in (
            "the report doorbell (Rule 5's one exception",
            "never `CreateSession`, `ForkSession`, `InterruptSession` or `Cron*`",
            "a role conversation never runs `agentapi new-conversation` or `agentapi send-message`",
        ):
            self.assertIn(phrase, self.flat, f"rule 5 substance missing: {phrase!r}")
        # The report-only rules (with the Step D telemetry path and the
        # eight-prompt drift mechanism) are carried in the A25 report
        # packet - not forced into blocks (the packet's do-not-force rule).

    def test_the_harness_surface_blocks_cite_the_observational_sources(self):
        # Roadmap 12.2: observations.md and weak_spots.md are first-class
        # sources of the R-blocks - the harness-surface fact class was found
        # only by probes and lives nowhere in the instruction docs.
        # A41: the expectation moved, not the rebind - the observational
        # half accepts the FAMILY (the primary OR any month archive, the
        # preserved observational history a sanctioned --rebind relocated
        # the cited parts to), the weak_spots half stays strict on the
        # primary. The helper's rejections are pinned adversarially in
        # TestObservationalSourceLockFamily.
        sources = {
            s["path"] if isinstance(s, dict) else s
            for e in self.payload["provenance"] for s in e["sources"]
        }
        self.assertTrue(
            _observational_sources_hold(sources),
            f"the observational sources are missing from the harness-surface "
            f"provenance union ({len(sources)} paths: {sorted(sources)})",
        )
        self.assertIn(WEAK_SPOTS_PRIMARY, sources)


class TestObservationalSourceLockFamily(unittest.TestCase):
    """A41 (packet h-ea322983eb53) pins — the six cases of the
    observational-source helper's contract, adversarially. REJECT: the
    empty set, a code-only source set (the failure mode the lock exists
    for), an observations-family set without weak_spots. ACCEPT: the
    pre-apply shape (the primary cited), the post-apply shape (the month
    archive cited) and the family beyond the current month. The two
    accepted shapes also run through synthetic _StoreBuilder payloads
    assembled through the CLI, so the union computation from the
    provenance payload is pinned, not only the predicate."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def _union_through_a_store(self, paths) -> set:
        """The lock's own union computation over a synthetic store: build,
        assemble through --json, extract the provenance union."""
        blocks = [
            _StoreBuilder.block("DL-90", sources=[
                {"path": path, "lines": "1-2"} for path in paths
            ]),
        ]
        _StoreBuilder.write(self.root, blocks)
        res = _run("--json", "--store", str(self.root / "blocks.json"),
                   repo_root=self.root)
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        return {
            s["path"] if isinstance(s, dict) else s
            for e in payload["provenance"] for s in e["sources"]
        }

    def test_rejects_the_empty_set(self):
        self.assertFalse(_observational_sources_hold(set()))

    def test_rejects_a_code_only_source_set(self):
        # the failure mode the lock exists for: the harness-surface fact
        # class found only by probes, cited by nothing observational
        code_only = {
            "AGENTS.md",
            "scripts/record_step.py",
            "skills/relay-handoff/references/dispatcher-loop.md",
        }
        self.assertFalse(_observational_sources_hold(code_only))

    def test_rejects_an_observations_family_set_without_weak_spots(self):
        for sources in (
            {".agents/project_knowledge/archive/observations_202612.md"},
            {OBSERVATIONS_PRIMARY},
            {".agents/project_knowledge/archive/observations_202611.md",
             OBSERVATIONS_PRIMARY},
        ):
            with self.subTest(sources=sorted(sources)):
                self.assertFalse(_observational_sources_hold(sources))

    def test_accepts_the_pre_apply_shape(self):
        # direct: the primary cited — the pre-compaction shape
        primary_shape = {OBSERVATIONS_PRIMARY, WEAK_SPOTS_PRIMARY}
        self.assertTrue(_observational_sources_hold(primary_shape))
        # ... and through a synthetic store's assembled provenance union
        union = self._union_through_a_store(sorted(primary_shape))
        self.assertEqual(union, primary_shape)
        self.assertTrue(_observational_sources_hold(union))

    def test_accepts_the_post_apply_shape(self):
        # direct: the month archive cited — the post-rebind shape
        archive_shape = {
            ".agents/project_knowledge/archive/observations_202612.md",
            WEAK_SPOTS_PRIMARY,
        }
        self.assertTrue(_observational_sources_hold(archive_shape))
        # ... and through a synthetic store's assembled provenance union
        union = self._union_through_a_store(sorted(archive_shape))
        self.assertEqual(union, archive_shape)
        self.assertTrue(_observational_sources_hold(union))

    def test_accepts_the_family_beyond_the_current_month(self):
        # the family is the glob, not the month: a prior month's archive
        # satisfies the observational half exactly like the current one
        self.assertTrue(_observational_sources_hold({
            ".agents/project_knowledge/archive/observations_202611.md",
            WEAK_SPOTS_PRIMARY,
        }))


class ConventionsBlocksTest(unittest.TestCase):
    """W2 (packet h-bd9bf4300c5e): the conventions phase — DL-30/31/32.

    The three convention gaps the pilot's C-regime runs flagged: ledger rows
    without an open Assignment, the release-scoped CHANGELOG, and the
    architecture-refresh duty. Selection runs through the assembler's public
    surface; the source lock is RANGE-ONLY by design — a cited span must be
    in range of its file, never text-equal (reference docs legitimately move
    lines, and the pilot proved spans go stale silently; only a missing file
    or an out-of-range span fails the lock).
    """

    EXPECTED_IDS = ["DL-30", "DL-31", "DL-32"]

    def _store(self) -> dict:
        return json.loads(STORE_PATH.read_text(encoding="utf-8"))

    def _blocks(self) -> dict:
        return {b["id"]: b for b in self._store()["blocks"]}

    def _store_phases(self) -> list:
        return sorted({b["phase"] for b in self._store()["blocks"]})

    def test_the_conventions_phase_selects_exactly_the_three_blocks(self):
        res = _run("--json", "--phase", "conventions")
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        payload = json.loads(res.stdout)
        self.assertEqual(payload["selected"], self.EXPECTED_IDS)
        for block_id in self.EXPECTED_IDS:
            self.assertIn(f"[{block_id}]", payload["text"])

    def test_each_conventions_block_is_schema_valid(self):
        blocks = self._blocks()
        for block_id in self.EXPECTED_IDS:
            with self.subTest(block=block_id):
                self.assertIn(block_id, blocks)
        for block_id in self.EXPECTED_IDS:
            with self.subTest(block=block_id):
                block = blocks[block_id]
                self.assertEqual(
                    set(block),
                    {"id", "revision", "phase", "applies_to", "requires",
                     "text", "sources", "owner"},
                )
                self.assertEqual(block["id"], block_id)
                self.assertEqual(block["revision"], 1)
                self.assertEqual(block["phase"], "conventions")
                self.assertEqual(
                    block["applies_to"], {"roles": [], "situations": []}
                )
                self.assertEqual(block["requires"], [])
                self.assertEqual(block["owner"], "agent-intake-dispatcher")
                self.assertIsInstance(block["text"], str)
                self.assertTrue(block["text"].strip())
                self.assertIsInstance(block["sources"], list)
                self.assertTrue(block["sources"])

    # The dist-excluded citation families (sync-dist.yml paths-ignore plus
    # the ADR #23 whitelist): a distribution mirror carries none of them,
    # so an unresolved citation of these families is accepted there only.
    DIST_EXCLUDED_PREFIXES = (".agents/", "docs/superpowers/", "docs/archive/")

    def test_every_conventions_source_exists_and_its_spans_are_in_range(self):
        blocks = self._blocks()
        # The distribution mirror (main) carries no knowledge slices and no
        # working docs by contract, so citations into those trees cannot
        # resolve there; the lock stays full-strength on a development tree
        # and, on a mirror, only accepts unresolved citations of the
        # dist-excluded families above. The mirror context is answered by
        # the registry FILE (tests/_dogfood.py — the dogfood sentinel
        # forbids gating a contract on a directory under .agents).
        self.assertIsNotNone(_dogfood, "tests/_dogfood.py does not exist")
        dist_mirror = not _dogfood.is_dogfood()
        for block_id in self.EXPECTED_IDS:
            block = blocks[block_id]  # a missing block fails here, by design
            for source in block["sources"]:
                with self.subTest(block=block_id, source=source):
                    self.assertIsInstance(source, dict)
                    self.assertIsInstance(source.get("path"), str)
                    path = REPO_ROOT / source["path"]
                    if dist_mirror and not path.is_file():
                        self.assertTrue(
                            source["path"].startswith(self.DIST_EXCLUDED_PREFIXES),
                            f"mirror tree is missing source {source['path']} "
                            "outside the dist-excluded families",
                        )
                        continue
                    self.assertTrue(
                        path.is_file(), f"missing source: {source['path']}"
                    )
                    total = len(
                        path.read_text(
                            encoding="utf-8", errors="replace"
                        ).splitlines()
                    )
                    spec = source.get("lines")
                    if spec is None:
                        continue  # a whole-file citation is in range by definition
                    for part in str(spec).split(","):
                        part = part.strip()
                        if part.startswith(("OBS-", "SEC-", "SYM-")):
                            continue  # W7.2 ID + W7.3 anchor citations — the resolver classifies them; the range lock owns line spans
                        bounds = [int(x) for x in part.split("-")]
                        start, end = bounds[0], bounds[-1]
                        self.assertGreaterEqual(
                            start, 1, f"span {part!r} below line 1"
                        )
                        self.assertLessEqual(
                            end, total,
                            f"span {part!r} past the end of {source['path']} "
                            f"({total} lines)",
                        )
                        self.assertLessEqual(start, end, f"span {part!r} inverted")

    def test_help_discovers_the_phases_the_store_carries(self):
        # The --phase flag is free-form, so its discoverability rides on the
        # help: the assembler reads the store and lists the phases in it.
        res = _run("--help")
        self.assertEqual(res.returncode, 0, f"stderr={res.stderr}")
        phases = self._store_phases()
        self.assertIn("conventions", phases)
        for phase in phases:
            self.assertIn(phase, res.stdout, f"--help does not discover {phase!r}")


# ---------------------------------------------------------------------------
# W7.1 (packet h-9b3fdc5a213c): the citation resolver — --check classifies
# every cited fragment, --bind backfills the fingerprints, --rebind
# relocates the pure moves. The tests drive the CLI through the _run idiom
# on temp trees OUTSIDE the repository; the fragment oracle below is an
# independent restatement of contract 2, never the implementation's path.
# ---------------------------------------------------------------------------

def _oracle_fragment(lines) -> str:
    """Contract 2, restated: the lines joined with LF, each with its
    trailing spaces and tabs removed."""
    return "\n".join(line.rstrip(" \t") for line in lines)


def _oracle_fp(lines) -> str:
    return hashlib.sha256(_oracle_fragment(lines).encode("utf-8")).hexdigest()


class _ResolverTree(unittest.TestCase):
    """A temp tree with a synthetic store and one cited source, driven
    through the resolver CLI."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.store_path = self.root / "blocks.json"
        self.source_rel = "source.md"
        self.source = self.root / self.source_rel
        self.write_source(["alpha", "beta", "gamma"])

    def write_source(self, lines, *, eol="\n", decorate=None) -> None:
        out = []
        for i, line in enumerate(lines):
            if decorate and i in decorate:
                line = line + decorate[i]
            out.append(line)
        self.source.write_bytes((eol.join(out) + "\n").encode("utf-8"))

    def write_store(self, blocks, *, schema="1.0.0") -> None:
        store = {"schema_version": schema, "store": "synthetic",
                 "blocks": blocks}
        self.store_path.write_text(
            json.dumps(store, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8", newline="\n",
        )

    def cite(self, lines_spec, fingerprints=None, path=None):
        source = {"path": path or self.source_rel}
        if lines_spec is not None:
            source["lines"] = lines_spec
        if fingerprints is not None:
            source["fingerprints"] = fingerprints
        return source

    def block(self, sources, block_id="DL-90"):
        return _StoreBuilder.block(block_id, sources=sources)

    def run_tool(self, *extra):
        return _run(*extra, "--store", str(self.store_path), repo_root=self.root)

    def check(self, *extra):
        return self.run_tool("--check", *extra)

    def store_bytes(self):
        return self.store_path.read_bytes()

    def store_source(self, block_index=0, source_index=0):
        store = json.loads(self.store_path.read_text(encoding="utf-8"))
        return store["blocks"][block_index]["sources"][source_index]


class TestFingerprintSchema(unittest.TestCase):
    """Contract 1: schema 1.1.0 — a source with lines carries one full
    sha256 hex fingerprint per comma-separated part; the loader is
    fail-closed on a count mismatch or a non-hex entry, and a 1.0.0 store
    still assembles unchanged."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.store_path = self.root / "blocks.json"

    def _store(self, source, schema="1.1.0"):
        store = {"schema_version": schema, "store": "synthetic",
                 "blocks": [_StoreBuilder.block("DL-90", sources=[source])]}
        self.store_path.write_text(
            json.dumps(store, ensure_ascii=False), encoding="utf-8")

    def _run(self, *extra):
        return _run(*extra, "--store", str(self.store_path), repo_root=self.root)

    def test_a_110_store_with_fingerprints_loads(self):
        self._store({"path": "anywhere.md", "lines": "1,2",
                     "fingerprints": ["a" * 64, "b" * 64]})
        res = self._run("--json")
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_a_fingerprint_count_mismatch_is_refused(self):
        self._store({"path": "anywhere.md", "lines": "1,2",
                     "fingerprints": ["a" * 64]})
        res = self._run("--json")
        self.assertEqual(res.returncode, 1)
        self.assertIn("MATRIX_UNREADABLE", res.stderr)

    def test_a_non_hex_fingerprint_is_refused(self):
        self._store({"path": "anywhere.md", "lines": "1",
                     "fingerprints": ["z" * 64]})
        res = self._run("--json")
        self.assertEqual(res.returncode, 1)
        self.assertIn("MATRIX_UNREADABLE", res.stderr)

    def test_a_100_store_still_assembles_unchanged(self):
        self._store({"path": "anywhere.md", "lines": "1-2"}, schema="1.0.0")
        res = self._run("--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["selected"], ["DL-90"])

    def test_fingerprints_without_lines_are_refused(self):
        self._store({"path": "anywhere.md", "fingerprints": ["a" * 64]})
        res = self._run("--json")
        self.assertEqual(res.returncode, 1)
        self.assertIn("MATRIX_UNREADABLE", res.stderr)


class TestFragmentNormalization(_ResolverTree):
    """Contract 2: the fragment normalization (LF endings, trailing spaces
    and tabs removed) and the per-part comparison of a composite citation —
    never one glued fragment."""

    def test_crlf_and_trailing_whitespace_do_not_change_a_fingerprint(self):
        self.write_store([self.block([self.cite("1-3")])])
        res = self.run_tool("--bind")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        # the same content, spelled CRLF with trailing spaces and tabs
        self.write_source(["alpha", "beta", "gamma"], eol="\r\n",
                          decorate={0: "  ", 1: "\t", 2: " \t "})
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("FRESH", res.stdout)

    def test_a_composite_citation_is_compared_per_part(self):
        self.write_store([self.block([self.cite("1,3")])])
        res = self.run_tool("--bind")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        fps = self.store_source()["fingerprints"]
        self.assertEqual(len(fps), 2, "one fingerprint per part, never glued")
        # the glued text of the two parts occurs nowhere: line 2 changed
        self.write_source(["alpha", "beta-X", "gamma"])
        res = self.check("--json")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(
            [p["classification"] for p in payload["parts"]],
            ["FRESH", "FRESH"],
        )


class TestCheckClasses(_ResolverTree):
    """Contract 3: the classification of every cited part — FRESH, MOVED,
    AMBIGUOUS, GONE, UNBOUND, OUT_OF_RANGE — with the summary, the JSON
    shape, the exit codes and the read-only guarantee."""

    def _bind_beta(self):
        """Cite the beta line (2-2) of the default source and bind it."""
        self.write_store([self.block([self.cite("2-2")])])
        res = self.run_tool("--bind")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_a_bound_fresh_part_is_fresh(self):
        self._bind_beta()
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("[DL-90] source.md:2 FRESH", res.stdout)
        self.assertIn("summary:", res.stdout)

    def test_moved_inside_the_same_file_reports_the_new_place(self):
        self._bind_beta()
        self.write_source(["new0", "alpha", "beta", "gamma"])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("MOVED", res.stdout)
        self.assertIn("source.md:3", res.stdout)

    def test_moved_into_the_archive_family_reports_the_archive_path(self):
        obs_rel = ".agents/project_knowledge/observations.md"
        pk = self.root / ".agents" / "project_knowledge"
        pk.mkdir(parents=True)
        (pk / "observations.md").write_text(
            "row-1\nrow-2\nrow-3\nrow-4\n", encoding="utf-8")
        self.write_store([self.block([self.cite("2-2", path=obs_rel)])])
        res = self.run_tool("--bind")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        # the rotation: the cited row leaves the primary, lands in the month
        # archive — the citation stays in range and points at another row
        archive = pk / "archive"
        archive.mkdir()
        (archive / "observations_202612.md").write_text(
            "# Archived\n\nrow-2\n", encoding="utf-8")
        (pk / "observations.md").write_text(
            "row-1\nrow-3\nrow-4\n", encoding="utf-8")
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("MOVED", res.stdout)
        self.assertIn(
            ".agents/project_knowledge/archive/observations_202612.md:3",
            res.stdout,
        )

    def test_gone_by_an_in_place_edit(self):
        self._bind_beta()
        self.write_source(["alpha", "BETA!", "gamma"])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("GONE", res.stdout)
        self.assertIn("--re-fingerprint", res.stdout,
                      "the printed remedy names the review path")

    def test_gone_remedy_text_aligns_with_the_revision_pin(self):
        """OBS-0187: the GONE_REMEDY prose aligns with the committed schema
        pin (ConventionsBlocksTest: every conventions block pins revision
        == 1) - the 'bump its revision' advice is gone (the W15-alpha.1
        battery-#3 red: a bumped revision reddens the pin) and the
        revision-stays-1 fact is stated. The A66 ruling re-pointed the
        review path to the sanctioned GONE writer (--re-fingerprint, the
        class-to-writer symmetry) - the THREE remedy assertions (the
        Guardian's NOTE-2) pin the new token in stdout."""
        from scripts.matrix_assemble import GONE_REMEDY

        self.assertNotIn(
            "bump its revision", GONE_REMEDY,
            "the remedy must not advise the revision bump that the "
            "committed schema pin locks out (OBS-0187)",
        )
        self.assertIn(
            "--re-fingerprint", GONE_REMEDY,
            "the sanctioned GONE writer is the named review path "
            "(the A66 ruling's re-point)",
        )
        self.assertNotIn(
            "--bind", GONE_REMEDY,
            "the re-point is clean - no dual naming: --bind is the "
            "UNBOUND writer (the class-to-writer symmetry)",
        )
        self.assertIn(
            "STAYS 1", GONE_REMEDY,
            "the remedy states the revision-stays-1 fact (the pin's rule)",
        )

    def test_gone_by_deletion(self):
        self._bind_beta()
        self.write_source(["alpha", "gamma"])  # the beta line deleted
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("GONE", res.stdout)

    def test_ambiguous_reports_the_count_and_the_places(self):
        self._bind_beta()
        self.write_source(["beta", "two", "beta"])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("AMBIGUOUS", res.stdout)
        self.assertIn("2 places", res.stdout)
        self.assertIn("source.md:1", res.stdout)
        self.assertIn("source.md:3", res.stdout)

    def test_unbound(self):
        self.write_store([self.block([self.cite("2-2")])])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("UNBOUND", res.stdout)

    def test_out_of_range_variants(self):
        for spec in ("4-4", "0-1", "3-1"):
            with self.subTest(part=spec):
                self.write_store([self.block([self.cite(spec)])])
                res = self.check()
                self.assertEqual(res.returncode, 2)
                self.assertIn("OUT_OF_RANGE", res.stdout)
        with self.subTest(part="missing file"):
            self.write_store([self.block([self.cite("1-1", path="absent.md")])])
            res = self.check()
            self.assertEqual(res.returncode, 2)
            self.assertIn("OUT_OF_RANGE", res.stdout)

    def test_a_whole_file_source_only_needs_its_path(self):
        self.write_store([self.block([self.cite(None)])])
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.write_store([self.block([self.cite(None, path="absent.md")])])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("OUT_OF_RANGE", res.stdout)

    def test_summary_json_shape_and_read_only(self):
        self._bind_beta()
        self.write_source(["new0", "alpha", "beta", "gamma"])  # MOVED
        before_store = self.store_bytes()
        before_source = self.source.read_bytes()
        res = self.check("--json")
        self.assertEqual(res.returncode, 2)
        payload = json.loads(res.stdout)
        self.assertEqual(
            [p["classification"] for p in payload["parts"]], ["MOVED"])
        self.assertEqual(payload["summary"], {
            "FRESH": 0, "MOVED": 1, "AMBIGUOUS": 0,
            "GONE": 0, "UNBOUND": 0, "OUT_OF_RANGE": 0,
        })
        self.assertFalse(payload["all_fresh"])
        self.assertEqual(self.store_bytes(), before_store,
                         "--check writes nothing")
        self.assertEqual(self.source.read_bytes(), before_source)
        self.assertFalse((self.root / "blocks.json.tmp").exists())

    def test_an_unreadable_store_is_rc_1(self):
        self.store_path.write_text("{not json", encoding="utf-8")
        res = self.check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("MATRIX_UNREADABLE", res.stderr)


class TestBind(_ResolverTree):
    """Contract 4: --bind fills the unbound parts, never overwrites a bound
    fingerprint, refuses an OUT_OF_RANGE part writing nothing, writes the
    store atomically in its format and is a no-op on the second run."""

    def test_bind_fills_only_the_unbound_parts(self):
        stale = ["a" * 64]
        self.write_store([
            self.block([self.cite("2-2")], block_id="DL-90"),
            _StoreBuilder.block("DL-91", sources=[
                self.cite("2-2", fingerprints=stale)]),
        ])
        res = self.run_tool("--bind")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(
            self.store_source(0)["fingerprints"], [_oracle_fp(["beta"])],
            "the unbound part took its fragment's hash",
        )
        self.assertEqual(
            self.store_source(1)["fingerprints"], stale,
            "an existing fingerprint is never overwritten",
        )
        self.assertIn("bound", res.stdout)

    def test_bind_sets_the_schema_and_preserves_the_format(self):
        self.write_store([self.block([self.cite("1-3")])])
        res = self.run_tool("--bind")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        text = self.store_path.read_text(encoding="utf-8")
        store = json.loads(text)
        self.assertEqual(store["schema_version"], "1.1.0")
        self.assertTrue(text.endswith("\n"), "a trailing newline")
        self.assertIn('\n  "blocks"', text, "indent 2")
        self.assertIn('"store": "synthetic"', text)

    def test_bind_is_idempotent(self):
        self.write_store([self.block([self.cite("1-3")])])
        self.assertEqual(self.run_tool("--bind").returncode, 0)
        first = self.store_bytes()
        res = self.run_tool("--bind")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(self.store_bytes(), first,
                         "the second run writes nothing")

    def test_bind_refuses_an_out_of_range_part_writing_nothing(self):
        self.write_store([self.block([self.cite("9-9")])])
        before = self.store_bytes()
        res = self.run_tool("--bind")
        self.assertEqual(res.returncode, 2)
        self.assertIn("MATRIX_REFUSED", res.stderr)
        self.assertEqual(self.store_bytes(), before, "a refusal writes nothing")


class TestRebind(_ResolverTree):
    """Contract 5: --rebind moves the MOVED parts (the fingerprint is
    unchanged by a relocation — only path and lines), refuses GONE /
    AMBIGUOUS / UNBOUND / OUT_OF_RANGE and a split across two files writing
    nothing, and leaves --check green afterwards."""

    def _refuses(self, res):
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        self.assertIn("MATRIX_REFUSED", res.stderr)

    def test_rebind_relocates_a_same_file_move(self):
        self.write_store([self.block([self.cite("2-2")])])
        self.assertEqual(self.run_tool("--bind").returncode, 0)
        fingerprints_before = self.store_source()["fingerprints"]
        self.write_source(["new0", "alpha", "beta", "gamma"])
        res = self.run_tool("--rebind")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        source = self.store_source()
        self.assertEqual(source["lines"], "3")
        self.assertEqual(source["fingerprints"], fingerprints_before,
                         "the fingerprint is unchanged by a relocation")
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_rebind_relocates_into_the_archive_family(self):
        obs_rel = ".agents/project_knowledge/observations.md"
        pk = self.root / ".agents" / "project_knowledge"
        pk.mkdir(parents=True)
        (pk / "observations.md").write_text(
            "row-1\nrow-2\nrow-3\n", encoding="utf-8")
        self.write_store([self.block([self.cite("2-2", path=obs_rel)])])
        self.assertEqual(self.run_tool("--bind").returncode, 0)
        archive = pk / "archive"
        archive.mkdir()
        (archive / "observations_202612.md").write_text(
            "hdr\n\nrow-2\n", encoding="utf-8")
        (pk / "observations.md").write_text("row-1\nrow-3\n", encoding="utf-8")
        res = self.run_tool("--rebind")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        source = self.store_source()
        self.assertEqual(
            source["path"],
            ".agents/project_knowledge/archive/observations_202612.md")
        self.assertEqual(source["lines"], "3")
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_rebind_refuses_gone_ambiguous_unbound_and_out_of_range(self):
        # each scenario: build a bound store on one shape of the tree, then
        # move it into the refused class and rebind
        scenarios = {
            "gone": ("edit", ["alpha", "BETA!", "gamma"]),
            "ambiguous": ("duplicate", ["beta", "two", "beta"]),
            "unbound": ("no-bind", ["new0", "alpha", "beta", "gamma"]),
            "out_of_range": ("re-cite", None),
        }
        for name, (mutation, lines) in scenarios.items():
            with self.subTest(scenario=name):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    store_path = root / "blocks.json"
                    (root / "source.md").write_text(
                        "\n".join(["alpha", "beta", "gamma"]) + "\n",
                        encoding="utf-8")
                    block = _StoreBuilder.block(
                        "DL-90", sources=[{"path": "source.md", "lines": "2-2"}])
                    store_path.write_text(json.dumps({
                        "schema_version": "1.0.0", "store": "synthetic",
                        "blocks": [block]}, ensure_ascii=False),
                        encoding="utf-8")

                    def run(*extra):
                        return _run(*extra, "--store", str(store_path),
                                    repo_root=root)

                    if mutation != "no-bind":
                        self.assertEqual(run("--bind").returncode, 0)
                    if mutation == "edit":
                        (root / "source.md").write_text(
                            "\n".join(lines) + "\n", encoding="utf-8")
                    elif mutation == "duplicate":
                        (root / "source.md").write_text(
                            "\n".join(lines) + "\n", encoding="utf-8")
                    elif mutation == "re-cite":
                        store = json.loads(store_path.read_text(encoding="utf-8"))
                        store["blocks"][0]["sources"][0]["lines"] = "9-9"
                        store_path.write_text(
                            json.dumps(store, ensure_ascii=False),
                            encoding="utf-8")
                    before = store_path.read_bytes()
                    self._refuses(run("--rebind"))
                    self.assertEqual(store_path.read_bytes(), before,
                                     "a refusal writes nothing")

    def test_rebind_refuses_a_split_across_two_files(self):
        obs_rel = ".agents/project_knowledge/observations.md"
        pk = self.root / ".agents" / "project_knowledge"
        pk.mkdir(parents=True)
        (pk / "observations.md").write_text(
            "row-1\nrow-2\nrow-3\n", encoding="utf-8")
        self.write_store([self.block([self.cite("1,2", path=obs_rel)])])
        self.assertEqual(self.run_tool("--bind").returncode, 0)
        archive = pk / "archive"
        archive.mkdir()
        (archive / "observations_202611.md").write_text(
            "old\n\nrow-1\n", encoding="utf-8")
        (archive / "observations_202612.md").write_text(
            "hdr\n\nrow-2\n", encoding="utf-8")
        (pk / "observations.md").write_text("row-3\nrow-4\n", encoding="utf-8")
        before = self.store_bytes()
        res = self.run_tool("--rebind")
        self._refuses(res)
        self.assertIn("split that source by hand", res.stderr)
        self.assertIn("2 files", res.stderr)
        self.assertIn("observations_202611.md", res.stderr)
        self.assertIn("observations_202612.md", res.stderr)
        self.assertEqual(self.store_bytes(), before, "a refusal writes nothing")


# ---------------------------------------------------------------------------
# W14 item (b) (packet h-5664767b2a72): the THIRD resolver writer —
# --re-fingerprint, for the GONE class. The W13c gap, verbatim: --rebind
# refuses GONE ("rebind relocates pure moves only"), --bind never
# overwrites, so a deliberate content change had no sanctioned writer.
# The adjudicated mode: GONE-only, re-resolve + recompute over the
# current fragment with the same normalization --check uses, overwrite the
# fingerprint, write NOTHING else; --reason mandatory, echoed, never
# persisted; all-or-nothing against any non-GONE red class; a clean store
# is a zero-write no-op. RED written before the implementation exists.
# Synthetic fixtures only: the repository's block store is NEVER touched.
# ---------------------------------------------------------------------------

class TestReFingerprint(_ResolverTree):
    """The third writer over line parts: the guard, the content-follow,
    the atomicity, the no-op and the composition with --rebind."""

    def _refuses(self, res):
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        self.assertIn("MATRIX_REFUSED", res.stderr)

    def _bound_gone(self):
        self.write_store([self.block([self.cite("2-2")])])
        self.assertEqual(self.run_tool("--bind").returncode, 0)
        self.write_source(["alpha", "BETA!", "gamma"])
        res = self.check()
        self.assertEqual(res.returncode, 2, "the edit must land as GONE")

    def test_reason_is_mandatory_and_non_empty(self):
        self._bound_gone()
        before = self.store_bytes()
        for extra in (
            ("--re-fingerprint",),
            ("--re-fingerprint", "--reason", ""),
            ("--re-fingerprint", "--reason", "   "),
        ):
            with self.subTest(extra=extra):
                res = self.run_tool(*extra)
                self._refuses(res)
                self.assertIn("--reason", res.stderr)
                self.assertEqual(self.store_bytes(), before,
                                 "a refused run writes nothing")

    def test_follows_content_and_check_turns_fresh(self):
        self._bound_gone()
        before = self.store_source()["fingerprints"]
        res = self.run_tool("--re-fingerprint", "--reason",
                            "W14 test: deliberate content change")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("re-fingerprinted", res.stdout)
        self.assertIn("W14 test: deliberate content change", res.stdout,
                      "the reason is echoed, never silent")
        after = self.store_source()["fingerprints"]
        self.assertNotEqual(after, before)
        self.assertEqual(len(after[0]), 64)
        self.assertTrue(all(c in "0123456789abcdef" for c in after[0]))
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_refuses_non_gone_red_classes_writing_nothing(self):
        # a GONE source AND an UNBOUND source in one store: the run
        # refuses wholesale — the GONE part is NOT rewritten
        self.write_store([self.block([self.cite("2-2")])])
        self.assertEqual(self.run_tool("--bind").returncode, 0)
        store = json.loads(self.store_path.read_text(encoding="utf-8"))
        self.write_source(["alpha", "BETA!", "gamma"])
        store["blocks"].append(self.block([self.cite("3-3")],
                                          block_id="DL-91"))
        self.write_store(store["blocks"], schema="1.1.0")
        before = self.store_bytes()
        res = self.run_tool("--re-fingerprint", "--reason", "mixed store")
        self._refuses(res)
        self.assertIn("UNBOUND", res.stderr)
        self.assertEqual(self.store_bytes(), before,
                         "the refusal is all-or-nothing")

    def test_clean_store_is_a_zero_write_no_op(self):
        self.write_store([self.block([self.cite("2-2")])])
        self.assertEqual(self.run_tool("--bind").returncode, 0)
        before = self.store_bytes()
        res = self.run_tool("--re-fingerprint", "--reason", "clean sweep")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("0 GONE parts", res.stdout)
        self.assertEqual(self.store_bytes(), before,
                         "the no-op writes nothing — not even the bytes")

    def test_moved_parts_pass_through_and_rebind_finishes_the_store(self):
        # one MOVED part (rebind territory) + one GONE part in one source:
        # the GONE is re-fingerprinted, the MOVED keeps fingerprint AND
        # position; --rebind then relocates it and the store goes green
        self.write_store([self.block([self.cite("2-2,3-3")])])
        self.assertEqual(self.run_tool("--bind").returncode, 0)
        before = self.store_source()["fingerprints"]
        self.write_source(["new0", "alpha", "beta", "GAMMA!"])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("MOVED", res.stdout)
        self.assertIn("GONE", res.stdout)
        res = self.run_tool("--re-fingerprint", "--reason", "mixed parts")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        after = self.store_source()["fingerprints"]
        self.assertEqual(after[0], before[0], "the MOVED part is untouched")
        self.assertNotEqual(after[1], before[1], "the GONE part follows")
        self.assertEqual(self.store_source()["lines"], "2-2,3-3",
                         "re-fingerprint writes no positions")
        res = self.run_tool("--rebind")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


# ---------------------------------------------------------------------------
# W7.2 leg 1 (packet h-7dd04cb37ce4, item 3): the resolver's ID-citation
# mode — a part of the form OBS-NNNN cites an observation record BY ID.
# RED written before the implementation exists. Synthetic fixtures only:
# the repository's block store is NEVER touched by this suite.
# ---------------------------------------------------------------------------

class _ObsCitationTree(unittest.TestCase):
    """A temp tree carrying the observational family — the live primary and
    the month archives under .agents/project_knowledge/ — with a synthetic
    store at the root, driven through the resolver CLI exactly like
    _ResolverTree."""

    OBS_REL = ".agents/project_knowledge/observations.md"
    ARCHIVE_202611_REL = (
        ".agents/project_knowledge/archive/observations_202611.md")
    ARCHIVE_202612_REL = (
        ".agents/project_knowledge/archive/observations_202612.md")
    ROW1 = "| 2026-11-05 | [init] | a.py | old | done [OBS-0001] |"
    ROW2 = "| 2026-12-01 | [runtime] | b.py | mid | done [OBS-0002] |"
    ROW7 = ("| 2026-12-18 | [env] | hooks.json | matcher semantics "
            "| pinned by the harness [OBS-0007] |")
    ROW8 = "| 2026-12-19 | [runtime] | scripts/x.py | boom | fixed [OBS-0008] |"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.pk = self.root / ".agents" / "project_knowledge"
        self.archive_dir = self.pk / "archive"
        self.archive_dir.mkdir(parents=True)
        self.store_path = self.root / "blocks.json"
        self.write_live([self.ROW7, self.ROW8])
        self.write_archive("observations_202611.md", [self.ROW1])
        self.write_archive("observations_202612.md", [self.ROW2])

    def write_live(self, rows):
        (self.pk / "observations.md").write_text(
            "# Agent Observations Base\n\n"
            + "".join(r + "\n" for r in rows), encoding="utf-8")

    def write_archive(self, name, rows):
        (self.archive_dir / name).write_text(
            "# Archived\n\n" + "".join(r + "\n" for r in rows),
            encoding="utf-8")

    def write_store(self, blocks, *, schema="1.0.0"):
        store = {"schema_version": schema, "store": "synthetic",
                 "blocks": blocks}
        self.store_path.write_text(
            json.dumps(store, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8", newline="\n")

    def block(self, sources, block_id="DL-90"):
        return _StoreBuilder.block(block_id, sources=sources)

    def cite(self, lines_spec, fingerprints=None, path=None):
        source = {"path": path or self.OBS_REL}
        if lines_spec is not None:
            source["lines"] = lines_spec
        if fingerprints is not None:
            source["fingerprints"] = fingerprints
        return source

    def run_tool(self, *extra):
        return _run(*extra, "--store", str(self.store_path),
                    repo_root=self.root)

    def check(self, *extra):
        return self.run_tool("--check", *extra)

    def store_bytes(self):
        return self.store_path.read_bytes()

    def store_source(self, block_index=0, source_index=0):
        store = json.loads(self.store_path.read_text(encoding="utf-8"))
        return store["blocks"][block_index]["sources"][source_index]


class TestIdCitations(_ObsCitationTree):
    """The W7.2 leg 1 resolver contract: a part of the form OBS-NNNN (bare,
    inside the comma-separated lines list) cites an observation record BY
    ID — the check resolves the id to its row (the cited file first, then
    the month-archive family in name order) and classifies the resolved
    row; the fingerprint covers the RESOLVED row under the W7.1
    normalization (LF, trailing spaces and tabs stripped, sha256); an id in
    no observational source fails loud and named (ID_UNKNOWN), a collision
    fails ID_AMBIGUOUS; relocation is inherent for ids — a row the
    compaction rotated into an archive still resolves and stays FRESH."""

    def test_an_id_part_resolves_to_its_row_and_classifies_fresh(self):
        self.write_store([self.block([
            self.cite("OBS-0007", [_oracle_fp([self.ROW7])])])])
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn(
            f"[DL-90] {self.OBS_REL}:OBS-0007 FRESH", res.stdout)

    def test_an_unbound_id_part_binds_from_the_resolved_row(self):
        self.write_store([self.block([self.cite("OBS-0007")])])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("UNBOUND", res.stdout)
        res = self.run_tool("--bind")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(
            self.store_source()["fingerprints"], [_oracle_fp([self.ROW7])],
            "the bind hashes the resolved row")
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("FRESH", res.stdout)

    def test_an_id_in_no_observation_source_fails_loudly_named(self):
        self.write_store([self.block([self.cite("OBS-9999")])])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("ID_UNKNOWN", res.stdout)
        self.assertIn("OBS-9999", res.stdout)
        before = self.store_bytes()
        res = self.run_tool("--bind")
        self.assertEqual(res.returncode, 2)
        self.assertIn("MATRIX_REFUSED", res.stderr)
        self.assertEqual(self.store_bytes(), before,
                         "a refused bind writes nothing")

    def test_a_collided_id_is_ambiguous(self):
        self.write_store([self.block([
            self.cite("OBS-0007", [_oracle_fp([self.ROW7])])])])
        # a manual edit plants the same id in a second place
        self.write_archive("observations_202612.md", [self.ROW2, self.ROW7])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("ID_AMBIGUOUS", res.stdout)
        self.assertIn("2 places", res.stdout)
        before = self.store_bytes()
        res = self.run_tool("--bind")
        self.assertEqual(res.returncode, 2)
        self.assertEqual(self.store_bytes(), before,
                         "a refused bind writes nothing")

    def test_an_id_citation_survives_the_rotation_fresh(self):
        """The W7.2 value proposition: the compaction rotates the row from
        the live primary into a month archive — an ID citation resolves in
        the archive and stays FRESH (relocation is inherent: no MOVED, no
        rebind round), and the resolved place is reported."""
        self.write_store([self.block([
            self.cite("OBS-0008", [_oracle_fp([self.ROW8])])])])
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        # the rotation: ROW8 leaves the live primary, lands in the archive
        self.write_live([self.ROW7])
        self.write_archive("observations_202612.md", [self.ROW2, self.ROW8])
        res = self.check("--json")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        payload = json.loads(res.stdout)
        # no MOVED, no rebind round: the part is FRESH and everything is
        # (the raw-stdout wording cannot carry the assertion — the JSON
        # summary names every class, MOVED among them, at zero)
        self.assertEqual(payload["parts"][0]["classification"], "FRESH")
        self.assertTrue(payload["all_fresh"])
        self.assertEqual(payload["summary"]["MOVED"], 0)
        self.assertEqual(
            payload["parts"][0]["location"]["path"],
            self.ARCHIVE_202612_REL,
            "the resolved place is reported")

    def test_content_drift_under_an_id_is_gone(self):
        self.write_store([self.block([
            self.cite("OBS-0007", [_oracle_fp([self.ROW7])])])])
        edited = self.ROW7.replace("matcher semantics", "matcher EDITED")
        self.write_live([edited, self.ROW8])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("GONE", res.stdout)
        self.assertIn("--re-fingerprint", res.stdout,
                      "the printed remedy names the review path")

    def test_malformed_id_parts_stay_out_of_range(self):
        for spec in ("OBS-", "OBS-abc", "obs-0007", "OBS-7"):
            with self.subTest(part=spec):
                self.write_store([self.block([self.cite(spec)])])
                res = self.check()
                self.assertEqual(res.returncode, 2)
                self.assertIn("OUT_OF_RANGE", res.stdout)

    def test_mixed_line_and_id_parts_classify_per_part(self):
        self.write_store([self.block([self.cite(
            "1,OBS-0007",
            [_oracle_fp(["# Agent Observations Base"]),
             _oracle_fp([self.ROW7])])])])
        res = self.check("--json")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(
            [p["classification"] for p in payload["parts"]],
            ["FRESH", "FRESH"])
        # no id class was reached: the summary keeps its six base keys
        self.assertEqual(set(payload["summary"]), {
            "FRESH", "MOVED", "AMBIGUOUS", "GONE", "UNBOUND",
            "OUT_OF_RANGE"})

    def test_the_summary_gains_id_keys_only_when_nonzero(self):
        self.write_store([self.block([self.cite(
            "OBS-0007,OBS-9999",
            [_oracle_fp([self.ROW7]), _oracle_fp([self.ROW7])])])])
        res = self.check("--json")
        self.assertEqual(res.returncode, 2)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["summary"], {
            "FRESH": 1, "MOVED": 0, "AMBIGUOUS": 0,
            "GONE": 0, "UNBOUND": 0, "OUT_OF_RANGE": 0,
            "ID_UNKNOWN": 1,
        })
        res = self.check()
        self.assertIn("ID_UNKNOWN=1", res.stdout,
                      "the text summary carries the id class too")

    def test_id_resolution_honors_the_row_normalization(self):
        self.write_store([self.block([
            self.cite("OBS-0007", [_oracle_fp([self.ROW7])])])])
        # the same row spelled CRLF with trailing spaces and tabs
        live = self.pk / "observations.md"
        text = live.read_text(encoding="utf-8")
        text = text.replace(self.ROW7, self.ROW7 + "  \t")
        live.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("FRESH", res.stdout)

    def test_an_archive_cited_id_part_resolves_once(self):
        """Citing an archive file directly: the row is found in the cited
        file itself and the family scan does not double-count it."""
        self.write_store([self.block([self.cite(
            "OBS-0002", [_oracle_fp([self.ROW2])],
            path=self.ARCHIVE_202612_REL)])])
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("FRESH", res.stdout)

    def test_rebind_leaves_id_parts_untouched(self):
        self.write_store([self.block([
            self.cite("OBS-0007", [_oracle_fp([self.ROW7])])])])
        res = self.run_tool("--rebind")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("nothing to rebind", res.stdout)
        source = self.store_source()
        self.assertEqual(source["lines"], "OBS-0007")
        self.assertEqual(source["path"], self.OBS_REL)
        self.assertEqual(source["fingerprints"], [_oracle_fp([self.ROW7])],
                         "the id part and its fingerprint are untouched")

    def test_rebind_relocates_line_parts_and_keeps_id_parts(self):
        """A mixed source: the line part relocates (rebind rewrites it),
        the id part passes through untouched and never joins the split
        check (relocation is inherent for ids)."""
        self.write_store([self.block([self.cite(
            "4,OBS-0007",
            [_oracle_fp([self.ROW8]), _oracle_fp([self.ROW7])])])])
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        # the rotation shifts the live rows: part "4" now sits on ROW7,
        # and ROW8 (the stored fragment) moved to line 3
        self.write_live([self.ROW8, self.ROW7, "| extra | row |"])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("MOVED", res.stdout)
        res = self.run_tool("--rebind")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        source = self.store_source()
        self.assertEqual(source["lines"], "3,OBS-0007")
        self.assertEqual(
            source["fingerprints"],
            [_oracle_fp([self.ROW8]), _oracle_fp([self.ROW7])],
            "the fingerprints are unchanged by a relocation")
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_rebind_refuses_an_unknown_id_writing_nothing(self):
        self.write_store([self.block([self.cite("OBS-9999")])])
        before = self.store_bytes()
        res = self.run_tool("--rebind")
        self.assertEqual(res.returncode, 2)
        self.assertIn("MATRIX_REFUSED", res.stderr)
        self.assertIn("ID_UNKNOWN", res.stderr)
        self.assertEqual(self.store_bytes(), before,
                         "a refusal writes nothing")


# ---------------------------------------------------------------------------
# W7.3 leg 1 (packet h-0493f3caca5b): the anchor grammar - document SECTION
# anchors (proposal a), code/test SYMBOL anchors (proposal b) and the
# @L<n> navigation HINTS (proposal c). RED written before the
# implementation exists; synthetic fixtures only: the repository's store
# is NEVER touched. Every class states the proposal it rides.
# ---------------------------------------------------------------------------

class _AnchorTree(unittest.TestCase):
    """A temp tree with a synthetic document (headings, a fenced block),
    synthetic Python sources and a synthetic store."""

    DOC_REL = "doc.md"
    PY_REL = "sym.py"

    DOC_LINES = [
        "# Guide",                    # 1
        "",                           # 2
        "intro text",                 # 3
        "",                           # 4
        "## Alpha",                   # 5
        "alpha body one",             # 6
        "alpha body two",             # 7
        "",                           # 8
        "## Beta",                    # 9
        "beta body",                  # 10
        "",                           # 11
        "```",                        # 12
        "# fenced fake heading",      # 13
        "```",                        # 14
        "",                           # 15
        "## Gamma",                   # 16
        "gamma body",                 # 17
    ]
    PY_CLEAN = [
        "def plain(a):",              # 1
        "    return a",               # 2
        "",                           # 3
        "@deco_one",                  # 4
        "@deco_two",                  # 5
        "def decorated(b):",          # 6
        "    return b + 1",           # 7
        "",                           # 8
        "class K:",                   # 9
        "    def method(self):",      # 10
        "        return 2",           # 11
    ]
    PY_DUP = [
        "def dup(a):",                # 1
        "    return a",               # 2
        "",                           # 3
        "def dup(a):",                # 4
        "    return a",               # 5
    ]

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.store_path = self.root / "blocks.json"
        self.write_doc(self.DOC_LINES)
        self.write_py(self.PY_CLEAN)

    def write_doc(self, lines):
        (self.root / self.DOC_REL).write_text(
            "\n".join(lines) + "\n", encoding="utf-8")

    def write_py(self, lines):
        (self.root / self.PY_REL).write_text(
            "\n".join(lines) + "\n", encoding="utf-8")

    def write_store(self, blocks, *, schema="1.0.0"):
        store = {"schema_version": schema, "store": "synthetic",
                 "blocks": blocks}
        self.store_path.write_text(
            json.dumps(store, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8", newline="\n")

    def block(self, sources, block_id="DL-90"):
        return _StoreBuilder.block(block_id, sources=sources)

    def cite(self, lines_spec, fingerprints=None, path=None):
        source = {"path": path or self.DOC_REL}
        if lines_spec is not None:
            source["lines"] = lines_spec
        if fingerprints is not None:
            source["fingerprints"] = fingerprints
        return source

    def run_tool(self, *extra):
        return _run(*extra, "--store", str(self.store_path),
                    repo_root=self.root)

    def check(self, *extra):
        return self.run_tool("--check", *extra)

    def bind(self):
        return self.run_tool("--bind")

    def store_bytes(self):
        return self.store_path.read_bytes()

    def store_source(self, block_index=0, source_index=0):
        store = json.loads(self.store_path.read_text(encoding="utf-8"))
        return store["blocks"][block_index]["sources"][source_index]

    def fp(self, lines):
        """The independent oracle over the given source lines."""
        return _oracle_fp(lines)


class TestSectionAnchors(_AnchorTree):
    """Proposal (a): the document section anchor. A part of the form
    SEC-<slug> cites a heading section of a markdown document; the slug is
    the heading text normalized (lowercased, every run of non-alphanumerics
    folded to one hyphen, trimmed); the fingerprint covers the section -
    the heading line through the line before the next same-or-higher-level
    heading, or EOF - under the W7.1 normalization. Fenced code blocks
    never carry headings. RED rides the proposal exactly as stated."""

    def test_a_section_part_binds_and_classifies_fresh(self):
        self.write_store([self.block([self.cite("SEC-alpha")])])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("UNBOUND", res.stdout)
        res = self.bind()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(
            self.store_source()["fingerprints"],
            [self.fp(self.DOC_LINES[4:8])],
            "the fingerprint covers the heading line through the line "
            "before the next same-level heading")
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("[DL-90] doc.md:SEC-alpha FRESH", res.stdout)

    def test_an_unknown_section_fails_loudly_named(self):
        self.write_store([self.block([self.cite("SEC-nope")])])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("SEC_UNKNOWN", res.stdout)
        self.assertIn("SEC-nope", res.stdout)
        before = self.store_bytes()
        res = self.bind()
        self.assertEqual(res.returncode, 2)
        self.assertIn("MATRIX_REFUSED", res.stderr)
        self.assertEqual(self.store_bytes(), before,
                         "a refused bind writes nothing")

    def test_a_duplicate_heading_slug_is_ambiguous(self):
        self.write_doc([
            "# Guide", "", "## Alpha", "first alpha body", "",
            "## Beta", "beta body", "", "## Alpha", "second alpha body",
        ])
        self.write_store([self.block([self.cite("SEC-alpha")])])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("SEC_AMBIGUOUS", res.stdout)
        self.assertIn("2 places", res.stdout)
        self.assertIn("doc.md:3", res.stdout)
        self.assertIn("doc.md:9", res.stdout)

    def test_heading_rewording_reddens_the_anchor(self):
        self.write_store([self.block([self.cite("SEC-alpha")])])
        self.assertEqual(self.bind().returncode, 0,
                         "the anchor binds while the heading stands")
        self.write_doc([
            "# Guide", "", "## Alpha renamed", "alpha body one",
            "alpha body two", "", "## Beta", "beta body", "", "## Gamma",
            "gamma body",
        ])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("SEC_UNKNOWN", res.stdout,
                      "a reworded heading is a new slug - loud, with the "
                      "rebind remedy")

    def test_section_content_drift_is_gone(self):
        self.write_store([self.block([self.cite("SEC-alpha")])])
        self.assertEqual(self.bind().returncode, 0)
        drifted = list(self.DOC_LINES)
        drifted[5] = "alpha body one EDITED"
        self.write_doc(drifted)
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("GONE", res.stdout)
        self.assertIn("--re-fingerprint", res.stdout,
                      "the printed remedy names the review path")

    def test_a_fenced_heading_like_line_is_not_a_heading(self):
        self.write_store([self.block([
            self.cite("SEC-fenced-fake-heading")])])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("SEC_UNKNOWN", res.stdout)
        # the fence lives INSIDE Beta's span: its fingerprint covers the
        # fenced block verbatim
        self.write_store([self.block([self.cite("SEC-beta")])])
        self.assertEqual(self.bind().returncode, 0)
        self.assertEqual(
            self.store_source()["fingerprints"],
            [self.fp(self.DOC_LINES[8:15])])

    def test_slug_normalization_and_the_h1_span(self):
        self.write_doc([
            "# Guide", "", "intro", "",
            "## Delta — `thing` handling", "delta body", "",
            "## Gamma", "gamma body",
        ])
        doc = ["# Guide", "", "intro", "",
               "## Delta — `thing` handling", "delta body", "",
               "## Gamma", "gamma body"]
        self.write_store([self.block([
            self.cite("SEC-delta-thing-handling")])])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("UNBOUND", res.stdout)
        self.assertEqual(self.bind().returncode, 0)
        self.assertEqual(
            self.store_source()["fingerprints"],
            [self.fp(["## Delta — `thing` handling", "delta body", ""])],
            "the slug folds the em dash and the backticks; the span runs "
            "to the next same-level heading")
        # an H1 anchor spans to EOF (no same-or-higher-level heading after)
        self.write_store([self.block([self.cite("SEC-guide")])])
        self.assertEqual(self.bind().returncode, 0)
        self.assertEqual(
            self.store_source()["fingerprints"], [self.fp(doc)],
            "the H1 section runs to the end of the document")


class TestReFingerprintSection(_AnchorTree):
    """The section-anchor face (the W13c class): a whole-section content
    change re-fingerprints over the RESOLVED heading span under the
    classifier's own normalization — the written fingerprint is the
    independent oracle's hash of the current span."""

    def test_section_drift_re_fingerprints_to_fresh(self):
        self.write_store([self.block([self.cite("SEC-alpha")])])
        self.assertEqual(self.bind().returncode, 0)
        drifted = list(self.DOC_LINES)
        drifted[5] = "alpha body one EDITED"
        self.write_doc(drifted)
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("GONE", res.stdout)
        res = self.run_tool("--re-fingerprint", "--reason",
                            "W14 test: section content change")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(
            self.store_source()["fingerprints"],
            [self.fp(drifted[4:8])],
            "the fingerprint follows the content under the classifier's "
            "own normalization")
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


class TestSymbolAnchors(_AnchorTree):
    """Proposal (b): the code and test symbol anchor. A part of the form
    SYM-<dotted name> cites a symbol of a Python file (top-level def/class
    or one level of nesting - Class.method); extraction is stdlib ast;
    the fingerprint covers the symbol's full source span - the FIRST
    DECORATOR line through end_lineno - under the W7.1 normalization.
    RED rides the proposal exactly as stated."""

    def _cite_py(self, spec, fingerprints=None):
        return self.cite(spec, fingerprints, path=self.PY_REL)

    def test_a_symbol_part_binds_and_classifies_fresh(self):
        self.write_store([self.block([self._cite_py("SYM-plain")])])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("UNBOUND", res.stdout)
        res = self.bind()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(
            self.store_source()["fingerprints"],
            [self.fp(self.PY_CLEAN[0:2])],
            "the fingerprint covers the symbol span")
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("[DL-90] sym.py:SYM-plain FRESH", res.stdout)

    def test_a_renamed_symbol_fails_loudly_named(self):
        self.write_store([self.block([self._cite_py("SYM-plain")])])
        self.assertEqual(self.bind().returncode, 0)
        renamed = list(self.PY_CLEAN)
        renamed[0] = "def plain_renamed(a):"
        self.write_py(renamed)
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("SYM_UNKNOWN", res.stdout)
        before = self.store_bytes()
        res = self.run_tool("--rebind")
        self.assertEqual(res.returncode, 2)
        self.assertEqual(self.store_bytes(), before,
                         "a refusal writes nothing")

    def test_a_redefined_symbol_is_ambiguous(self):
        self.write_py(self.PY_DUP)
        self.write_store([self.block([self._cite_py("SYM-dup")])])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("SYM_AMBIGUOUS", res.stdout)
        self.assertIn("2 places", res.stdout)
        self.assertIn("sym.py:1", res.stdout)
        self.assertIn("sym.py:4", res.stdout)

    def test_a_method_is_cited_dotted_and_a_class_by_name(self):
        self.write_store([self.block([
            self._cite_py("SYM-K.method"), self._cite_py("SYM-K")])])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        # the count pins the PART lines, not the summary token (the same
        # lesson as the JSON summary key in the W7.2 leg)
        self.assertEqual(res.stdout.count("UNBOUND (no fingerprint)"), 2)
        res = self.bind()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(
            self.store_source(0)["fingerprints"],
            [self.fp(self.PY_CLEAN[9:11])],
            "the method span is its own lines")
        self.assertEqual(
            self.store_source(0, 1)["fingerprints"],
            [self.fp(self.PY_CLEAN[8:11])],
            "the class span covers its body")
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_decorators_are_covered_by_the_fingerprint(self):
        self.write_store([self.block([self._cite_py("SYM-decorated")])])
        self.assertEqual(self.bind().returncode, 0)
        self.assertEqual(
            self.store_source()["fingerprints"],
            [self.fp(self.PY_CLEAN[3:7])],
            "the span starts at the FIRST DECORATOR line, not at the def")
        self.assertNotEqual(
            self.store_source()["fingerprints"][0],
            self.fp(self.PY_CLEAN[5:7]),
            "the def-only span must not hash the same")

    def test_a_symbol_part_on_a_non_python_file_is_loud(self):
        self.write_store([self.block([
            self.cite("SYM-plain", path=self.DOC_REL)])])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("SYM_UNKNOWN", res.stdout)


class TestNavigationHints(_AnchorTree):
    """Proposal (c): line numbers demoted to navigation hints. The optional
    @L<n> suffix on an ANCHOR part is a hint: --check never validates it,
    so a stale hint never reddens a wave; the part label renders the raw
    part (hint included), so a hint-less store prints byte-identically to
    the W7.1/W7.2 output. A hint on a line range or a malformed @ suffix
    is outside the grammar - loud. RED rides the proposal as stated."""

    def test_a_stale_hint_never_reddens(self):
        self.write_store([self.block([self.cite("SEC-alpha@L999")])])
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertIn("UNBOUND", res.stdout)
        self.assertEqual(self.bind().returncode, 0)
        res = self.check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("[DL-90] doc.md:SEC-alpha@L999 FRESH", res.stdout)

    def test_the_json_carries_the_hint_or_null(self):
        self.write_store([self.block([self.cite("SEC-alpha")])])
        self.assertEqual(self.bind().returncode, 0)
        payload = json.loads(self.check("--json").stdout)
        self.assertIsNone(payload["parts"][0]["hint"])
        self.write_store([self.block([self.cite("SEC-alpha@L5")])])
        self.assertEqual(self.bind().returncode, 0)
        payload = json.loads(self.check("--json").stdout)
        self.assertEqual(payload["parts"][0]["hint"], 5)

    def test_malformed_anchors_and_hints_are_loud(self):
        for spec in ("SEC-", "SYM-", "SYM-plain@L", "SYM-plain@X",
                     "5@L5", "SEC-alpha@"):
            with self.subTest(part=spec):
                self.write_store([self.block([self.cite(spec)])])
                res = self.check()
                self.assertEqual(res.returncode, 2)
                self.assertIn("OUT_OF_RANGE", res.stdout)


class TestAnchorSchema(_AnchorTree):
    """Proposal (e): no schema bump - the anchor forms live INSIDE the
    opaque part strings, the loader's count-and-hex validation is
    unchanged, and an older reader degrades loud (OUT_OF_RANGE), never
    silent. Plus the identity-anchor pass-through of --rebind (proposals
    a/b: an anchor never relocates - its identity IS the resolution) and
    the mixed-part classification. RED rides as stated."""

    def test_anchor_parts_load_under_110_and_the_count_lock_holds(self):
        self.write_store(
            [self.block([self.cite("SEC-alpha,SYM-plain")])],
            schema="1.1.0")
        res = self.check()
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout.count("UNBOUND"), 2)
        # the fingerprint count lock still binds anchor parts: two parts,
        # one fingerprint, refused
        self.write_store(
            [self.block([self.cite("SEC-alpha,SYM-plain", ["a" * 64])])],
            schema="1.1.0")
        res = self.check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("MATRIX_UNREADABLE", res.stderr)

    def test_the_summary_gains_anchor_keys_only_when_nonzero(self):
        self.write_store([self.block([self.cite("SEC-nope")])])
        payload = json.loads(self.check("--json").stdout)
        self.assertEqual(payload["summary"], {
            "FRESH": 0, "MOVED": 0, "AMBIGUOUS": 0,
            "GONE": 0, "UNBOUND": 0, "OUT_OF_RANGE": 0,
            "SEC_UNKNOWN": 1,
        })
        self.write_store([self.block([self.cite("SEC-alpha")])])
        self.assertEqual(self.bind().returncode, 0)
        payload = json.loads(self.check("--json").stdout)
        self.assertEqual(set(payload["summary"]), {
            "FRESH", "MOVED", "AMBIGUOUS", "GONE", "UNBOUND",
            "OUT_OF_RANGE"},
            "an anchor-free summary keeps the six-key shape W7.1 locked")

    def test_rebind_passes_anchor_parts_through_untouched(self):
        self.write_store([self.block([self.cite("SEC-alpha")])])
        self.assertEqual(self.bind().returncode, 0)
        before = self.store_source()
        res = self.run_tool("--rebind")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("nothing to rebind", res.stdout)
        after = self.store_source()
        self.assertEqual(after["lines"], before["lines"])
        self.assertEqual(after["fingerprints"], before["fingerprints"])

    def test_mixed_parts_classify_per_part(self):
        self.write_store([self.block([self.cite(
            "1,SEC-alpha",
            [self.fp(["# Guide"]), self.fp(self.DOC_LINES[4:8])])])])
        res = self.check("--json")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(
            [p["classification"] for p in payload["parts"]],
            ["FRESH", "FRESH"])


class TestAssemblyUnchanged(_ResolverTree):
    """Contract 6: without the three flags the assembly is exactly as
    today — the provenance prints path:lines, with no fingerprints in the
    text footer nor in the JSON provenance dicts."""

    def test_the_provenance_carries_no_fingerprints(self):
        self.write_store([self.block([self.cite("1-3")])])
        self.assertEqual(self.run_tool("--bind").returncode, 0)
        res = self.run_tool()
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("[DL-90] <- source.md:1-3", res.stdout)
        self.assertNotIn("fingerprints", res.stdout)
        payload = json.loads(self.run_tool("--json").stdout)
        self.assertEqual(
            set(payload), {"store", "selected", "text", "provenance"})
        self.assertEqual(
            payload["provenance"][0]["sources"][0],
            {"path": "source.md", "lines": "1-3"},
            "the JSON provenance dicts stay exactly as today",
        )


class TestLiveCitationLock(unittest.TestCase):
    """The live lock: --check on the real store leaves no red part on a
    development tree, and the conventions range lock generalized over ALL
    blocks. On a distribution mirror (no knowledge slices) a red part is
    accepted only when its path belongs to the dist-excluded families —
    the conventions range lock's own tolerance, answered by the registry
    FILE (tests/_dogfood.py)."""

    DIST_EXCLUDED = ConventionsBlocksTest.DIST_EXCLUDED_PREFIXES

    def _live_store(self):
        return json.loads(STORE_PATH.read_text(encoding="utf-8"))

    def test_check_on_the_real_store_leaves_no_red_part(self):
        self.assertIsNotNone(_dogfood, "tests/_dogfood.py does not exist")
        res = _run("--check", "--json")
        self.assertIn(res.returncode, (0, 2))
        payload = json.loads(res.stdout)
        red = [p for p in payload["parts"]
               if p["classification"] != "FRESH"]
        if _dogfood.is_dogfood():
            self.assertEqual(res.returncode, 0, res.stdout)
            self.assertTrue(payload["all_fresh"])
            self.assertEqual(red, [])
        else:
            for part in red:
                self.assertTrue(
                    part["path"].startswith(self.DIST_EXCLUDED),
                    f"mirror tree carries a red part outside the "
                    f"dist-excluded families: {part}",
                )

    def test_every_block_source_exists_and_its_spans_are_in_range(self):
        dist_mirror = not _dogfood.is_dogfood()
        for block in self._live_store()["blocks"]:
            for source in block["sources"]:
                with self.subTest(block=block["id"]):
                    if isinstance(source, str):
                        source = {"path": source}
                    path = REPO_ROOT / source["path"]
                    if dist_mirror and not path.is_file():
                        self.assertTrue(
                            source["path"].startswith(self.DIST_EXCLUDED),
                            f"mirror tree is missing source "
                            f"{source['path']} outside the dist-excluded "
                            "families",
                        )
                        continue
                    self.assertTrue(
                        path.is_file(), f"missing source: {source['path']}"
                    )
                    total = len(path.read_text(
                        encoding="utf-8", errors="replace").splitlines())
                    spec = source.get("lines")
                    if spec is None:
                        continue  # a whole-file citation is in range
                    for part in str(spec).split(","):
                        part = part.strip()
                        if part.startswith(("OBS-", "SEC-", "SYM-")):
                            continue  # W7.2 ID + W7.3 anchor citations — the resolver classifies them; the range lock owns line spans
                        bounds = [int(x) for x in part.split("-")]
                        self.assertGreaterEqual(
                            bounds[0], 1, f"span {part!r} below line 1")
                        self.assertLessEqual(
                            bounds[-1], total,
                            f"span {part!r} past the end of "
                            f"{source['path']} ({total} lines)",
                        )
                        self.assertLessEqual(
                            bounds[0], bounds[-1], f"span {part!r} inverted")


# ---------------------------------------------------------------------------
# W14 item (a) (packet h-5664767b2a72): the matrix assembler's INCLUSION
# INTO UPDATES — the post-apply verification hook in
# update_meta_project. Existence-gated (no live store = not a framework
# install = silent skip), read-only, FAIL-OPEN (citation drift never
# hard-fails an apply), surfaced on stderr (stdout stays the JSON
# channel), OUTSIDE the engine lock. The hook reports and names the
# sanctioned repair (GONE -> --re-fingerprint --reason, MOVED ->
# --rebind); it NEVER auto-re-fingerprints — the update flow reports, a
# human repairs. RED written before the implementation exists.
# ---------------------------------------------------------------------------

class TestUpdateFlowMatrixHook(unittest.TestCase):
    """The post-apply verification hook: skip, fresh, gone, moved,
    unreadable, and the apply_updates wiring."""

    STORE_REL = ("skills/relay-handoff/references/matrix/"
                 "dispatcher-loop.blocks.json")
    TOOL_REL = "scripts/matrix_assemble.py"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        (self.root / "scripts").mkdir()
        shutil.copy(REPO_ROOT / self.TOOL_REL, self.root / self.TOOL_REL)
        self.store = self.root / self.STORE_REL
        self.store.parent.mkdir(parents=True)
        self.write_source("alpha", "beta", "gamma")

    def write_source(self, *lines):
        body = """
"""
        text = body.join(lines) + body
        (self.root / "source.md").write_text(text, encoding="utf-8")

    def write_store(self, lines_spec="2-2"):
        block = _StoreBuilder.block(
            "DL-90", sources=[{"path": "source.md", "lines": lines_spec}])
        payload = json.dumps({
            "schema_version": "1.1.0", "store": "synthetic",
            "blocks": [block]}, ensure_ascii=False, indent=2)
        self.store.write_text(payload, encoding="utf-8", newline="\n")

    def bind(self):
        res = subprocess.run(
            [sys.executable, "-X", "utf8", "-B",
             str(self.root / self.TOOL_REL), "--store", str(self.store),
             "--repo-root", str(self.root), "--bind"],
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def hook(self):
        """Run the hook with stderr captured; return (result, stderr)."""
        from scripts import update_meta_project as ump
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            result = ump._matrix_citations_check(self.root)
        return result, buf.getvalue()

    def test_missing_store_skips_silently(self):
        result, err = self.hook()
        self.assertIsNone(result, "no store = not a framework install")
        self.assertEqual(err, "", "the skip is silent")

    def test_missing_tool_skips_silently(self):
        self.write_store()
        (self.root / self.TOOL_REL).unlink()
        result, err = self.hook()
        self.assertIsNone(result)
        self.assertEqual(err, "")

    def test_clean_store_reports_fresh(self):
        self.write_store()
        self.bind()
        result, err = self.hook()
        self.assertEqual(result["status"], "fresh", result)
        self.assertIn("[OK] matrix citations FRESH", err)
        self.assertIn("1 parts", err)

    def test_gone_store_names_the_repair(self):
        self.write_store()
        self.bind()
        self.write_source("alpha", "BETA!", "gamma")
        result, err = self.hook()
        self.assertEqual(result["status"], "red", result)
        self.assertIn("GONE", err)
        self.assertIn("--re-fingerprint", err)
        self.assertIn("[DL-90]", err)
        self.assertIn("source.md", err)

    def test_moved_store_names_rebind(self):
        self.write_store()
        self.bind()
        self.write_source("new0", "alpha", "beta", "gamma")
        result, err = self.hook()
        self.assertEqual(result["status"], "red", result)
        self.assertIn("MOVED", err)
        self.assertIn("--rebind", err)

    def test_unreadable_store_fails_open(self):
        self.store.write_text("not json{{{", encoding="utf-8")
        result, err = self.hook()
        self.assertEqual(result["status"], "unavailable", result)
        self.assertIn("[WARN]", err)

    def test_apply_updates_wires_the_hook(self):
        from scripts import update_meta_project as ump
        self.write_store()
        self.bind()
        (self.root / ".agents").mkdir()
        original = ump._apply_updates_locked
        calls = []

        def fake_apply(*args, **kwargs):
            calls.append(args[0])
            return {"applied": True}

        ump._apply_updates_locked = fake_apply
        self.addCleanup(setattr, ump, "_apply_updates_locked", original)
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            result = ump.apply_updates(
                self.root, {}, "acme/app::zcode::w::agent-x", "w")
        self.assertEqual(result, {"applied": True})
        self.assertEqual(calls, [self.root],
                         "the hook follows a successful apply")
        self.assertIn("[OK] matrix citations FRESH", buf.getvalue())


if __name__ == "__main__":
    unittest.main()