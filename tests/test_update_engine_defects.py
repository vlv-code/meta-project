#!/usr/bin/env python3
"""Lane B (Assignment 12, defects 01, 05, 06, 07): the update engine tells
the truth.

The contracts (plan section 4, Lane B):
- B1: the journal records the resolved ``target`` next to the logical
  ``path``; restore reads ``target`` when it is there; an old journal
  without ``target`` resolves the runtime target with the same mapping
  before it says "target absent". A target that cannot be resolved with
  certainty gives an explicit partial state — a status other than
  ``restored``, the entry named, the framework lock kept.
- B2: a registry that exists and does not parse stops every engine action
  that admits an actor BEFORE any write to a component, the journal or a
  report, and names the unreadable registry. A missing registry (first
  installation) and a valid registry without roles keep today's behavior.
- B3: ``skills/<name>/references/**`` install to
  ``.agents/skills/<name>/references/**`` when the runtime layout is
  active, like ``resources/**``. An update of an installation whose lock
  holds the old root-level path leaves no second diverging copy: what the
  engine installed and nobody edited since is moved; what the user edited
  is kept and reported. Restore removes both layouts.
- B4: apply and plan refuse a subset with unmet ``requires`` before any
  write and name the missing companions transitively; ADR #22 stands as
  written. DECISION (reported): the refusal fires on DELIVERY-FAMILY
  edges — a missing companion in the same top-level directory as its
  requirer (scripts->scripts helpers per ADR #22; references/resources ->
  their own SKILL.md). Cross-family edges (a skill naming the script it
  uses) are documented runtime dependencies: refusing on them would
  refuse the auditor's own test_06 deployment set (skills/* alone), which
  the acceptance requires to pass. A cycle in ``requires`` does not hang.

Zero-dependency: Python 3.10+ stdlib only.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "tests"))

from scripts._update_bundle import ApplyError, UpdateEngineError, _filter_bundle  # noqa: E402
from scripts._update_merge import _actor_admission_denial  # noqa: E402
from scripts.update_meta_project import (  # noqa: E402
    apply_updates,
    load_bundle,
    plan_updates,
    read_lock,
    resolve_source,
    restore_updates,
)
from tests._git_fixtures import (  # noqa: E402
    ACTOR_ID,
    INSTALLATION_ID,
    _git_ok,
    _sha,
    _write_tree,
)

JOURNAL_REL = ".agents/update-journal.json"
LOCK_REL = ".agents/framework-lock.json"

SKILL_V1 = b"# Skill demo v1\n\nDemo v1 content.\n"
SKILL_V2 = b"# Skill demo v2\n\nDemo v2 content (upstream).\n"
REF_V1 = b"# Demo reference v1\n\nRef v1.\n"
REF_V2 = b"# Demo reference v2\n\nRef v2 (upstream).\n"


def _manifest(components: list) -> dict:
    return {
        "schema_version": "1.0.0",
        "framework_version": "1.0.0-laneB",
        "channel": "preview",
        "components": components,
        "migrations": [],
    }


def _comp(path: str, kind: str, requires=()) -> dict:
    return {"path": path, "kind": kind, "requires": list(requires)}


def _make_origin(tmp: Path, manifest: dict, files: dict) -> Path:
    origin = tmp / "origin"
    origin.mkdir(parents=True, exist_ok=True)
    _write_tree(origin, manifest, files)
    _git_ok(origin, "init", "-q", "-b", "main")
    _git_ok(origin, "add", "-A")
    _git_ok(origin, "commit", "-qm", "lane B fixture")
    return origin


def _make_app(tmp: Path, *, runtime_layout: bool = True) -> Path:
    app = tmp / "app"
    app.mkdir(parents=True, exist_ok=True)
    if runtime_layout:
        (app / ".agents" / "skills").mkdir(parents=True)
    return app


def _plan_and_apply(app: Path, origin: Path) -> dict:
    pin = resolve_source(str(origin), "main")
    bundle = load_bundle(pin, None)
    plan = plan_updates(app, bundle, read_lock(app))
    return apply_updates(app, plan, ACTOR_ID, INSTALLATION_ID)


def _journal(app: Path) -> dict:
    return json.loads((app / JOURNAL_REL).read_text(encoding="utf-8"))


def _lock(app: Path) -> dict:
    return json.loads((app / LOCK_REL).read_text(encoding="utf-8"))


def _strip_journal_targets(app: Path) -> None:
    """Age the journal: drop the recorded ``target`` from every entry, the
    shape an old journal has."""
    path = app / JOURNAL_REL
    journal = _journal(app)
    for entry in journal.get("entries") or []:
        if isinstance(entry, dict):
            entry.pop("target", None)
    path.write_text(json.dumps(journal, indent=2) + "\n", encoding="utf-8")


# The CLI-capture decoding contract (packet h-bd64a53c1944): the child's
# piped streams are LOCALE-encoded on the runner image (en-US Windows ->
# cp1252) — the refusal's em dash U+2014 leaves the child as the single
# byte 0x97, and a strict utf-8 decode kills the reader thread, leaving
# the stream None in CompletedProcess with the exception unpropagated.
# errors="replace" keeps the stream ALWAYS a str; the content assertions
# stay byte-exact because every asserted path and marker is ASCII. The
# audited sibling sites decode children that emit ASCII-only output (the
# ASCII fixture children, the ASCII-hyphen warning format of
# _write_unmet_runtime_warnings, and JSON-escaped stdout) and keep their
# explicit kwargs.
_CLI_CAPTURE_KWARGS = {
    "capture_output": True,
    "text": True,
    "encoding": "utf-8",
    "errors": "replace",
}


def _joined_cli_output(res: subprocess.CompletedProcess) -> str:
    """Join a CLI result's streams for content assertions, None-safe.

    The verified None mechanism (packet h-bd64a53c1944, superseding the
    "runner patch level" reading of packet h-cb86e27e3051 item 1): a
    decode error in the CHILD's piped output killed the reader thread.
    The en-US runner locale-encodes the child's piped stderr (cp1252),
    the refusal's em dash U+2014 arrives as the single byte 0x97, the
    parent's strict utf-8 decode dies in _readerthread, and the stream
    stays None in CompletedProcess with the exception unpropagated (the
    runner ran the same 3.12.10 as the green local environment — the
    version was never the delta). The module's capture contract (the
    _CLI_CAPTURE_KWARGS constant above) now tolerates the child's locale
    encoding; the helper stays the safety net: if a None ever appears
    again it fires meaningfully instead of a bare TypeError. Empty
    strings stay strings and flow into the content assertions, which
    still fail loudly when the refusal text is genuinely absent — never
    a silent pass.
    """
    for stream in ("stdout", "stderr"):
        value = getattr(res, stream, None)
        if not isinstance(value, str):
            raise AssertionError(
                f"the CLI result's {stream} is {type(value).__name__}, not str: "
                "a decode error in the child's piped output killed the reader "
                "thread and left the stream unset — the capture must tolerate "
                "the child's locale encoding (errors='replace', see "
                "_CLI_CAPTURE_KWARGS)"
            )
    return res.stderr + res.stdout


class LaneBFixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="lane_b_")
        self.tmp = Path(self._tmp.name).resolve()

    def tearDown(self):
        self._tmp.cleanup()


class TestB1RestoreTellsTheTruth(LaneBFixture):
    """Defect 01: restore reported ``restored`` and removed the lock while
    the installed skill stayed — the journal recorded the logical path and
    the file lives at the resolved target."""

    def test_the_journal_records_the_resolved_target(self):
        origin = _make_origin(
            self.tmp,
            _manifest([_comp("skills/demo/SKILL.md", "skill")]),
            {"skills/demo/SKILL.md": SKILL_V1},
        )
        app = _make_app(self.tmp)
        _plan_and_apply(app, origin)
        entries = _journal(app)["entries"]
        skill = [e for e in entries if e.get("path") == "skills/demo/SKILL.md"]
        self.assertEqual(len(skill), 1, "the skill entry is missing")
        self.assertEqual(
            skill[0].get("target"), ".agents/skills/demo/SKILL.md",
            "the journal entry must record the resolved target",
        )

    def test_restore_removes_the_runtime_skill_and_the_lock(self):
        origin = _make_origin(
            self.tmp,
            _manifest([_comp("skills/demo/SKILL.md", "skill")]),
            {"skills/demo/SKILL.md": SKILL_V1},
        )
        app = _make_app(self.tmp)
        _plan_and_apply(app, origin)
        runtime = app / ".agents" / "skills" / "demo" / "SKILL.md"
        self.assertTrue(runtime.is_file())
        result = restore_updates(app)
        self.assertEqual(result["status"], "restored", result)
        self.assertFalse(runtime.exists(), "the runtime file survived restore")
        self.assertFalse((app / LOCK_REL).exists(), "the lock survived restore")

    def test_restore_of_an_old_journal_resolves_the_runtime_target(self):
        origin = _make_origin(
            self.tmp,
            _manifest([_comp("skills/demo/SKILL.md", "skill")]),
            {"skills/demo/SKILL.md": SKILL_V1},
        )
        app = _make_app(self.tmp)
        _plan_and_apply(app, origin)
        _strip_journal_targets(app)
        result = restore_updates(app)
        self.assertEqual(result["status"], "restored", result)
        self.assertFalse(
            (app / ".agents" / "skills" / "demo" / "SKILL.md").exists(),
            "an old journal must resolve the runtime target before restore",
        )
        self.assertFalse((app / LOCK_REL).exists())

    def test_restore_unresolvable_old_journal_gives_a_partial_state(self):
        origin = _make_origin(
            self.tmp,
            _manifest([_comp("skills/demo/SKILL.md", "skill")]),
            {"skills/demo/SKILL.md": SKILL_V1},
        )
        app = _make_app(self.tmp)
        _plan_and_apply(app, origin)
        _strip_journal_targets(app)
        (app / ".agents" / "skills" / "demo" / "SKILL.md").unlink()
        result = restore_updates(app)
        self.assertNotEqual(result["status"], "restored", result)
        named = json.dumps(result.get("unresolved") or [])
        self.assertIn("skills/demo/SKILL.md", named, "the entry must be named")
        self.assertTrue(
            (app / LOCK_REL).exists(),
            "a partial restore keeps the framework lock",
        )

    def test_restore_keeps_third_party_edits(self):
        origin = _make_origin(
            self.tmp,
            _manifest([_comp("skills/demo/SKILL.md", "skill")]),
            {"skills/demo/SKILL.md": SKILL_V1},
        )
        app = _make_app(self.tmp)
        _plan_and_apply(app, origin)
        runtime = app / ".agents" / "skills" / "demo" / "SKILL.md"
        user_bytes = SKILL_V1 + b"\n# user edit\n"
        runtime.write_bytes(user_bytes)
        result = restore_updates(app)
        self.assertEqual(runtime.read_bytes(), user_bytes, "the edit must survive")
        kept = json.dumps(result.get("kept") or [])
        self.assertIn("skills/demo/SKILL.md", kept, "the kept entry must be named")

    def test_restore_after_a_mid_operation_failure(self):
        origin = _make_origin(
            self.tmp,
            _manifest([_comp("scripts/a.py", "script"), _comp("scripts/b.py", "script")]),
            {"scripts/a.py": b"A = 1\n", "scripts/b.py": b"B = 1\n"},
        )
        app = _make_app(self.tmp, runtime_layout=False)
        pin = resolve_source(str(origin), "main")
        bundle = load_bundle(pin, None)
        plan = plan_updates(app, bundle, read_lock(app))
        from scripts import update_meta_project as ump

        real_write = ump._atomic_write_bytes
        calls = {"n": 0}

        def flaky_write(path, data):
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("simulated mid-operation failure")
            return real_write(path, data)

        with mock.patch.object(ump, "_atomic_write_bytes", flaky_write):
            with self.assertRaises(Exception):
                apply_updates(app, plan, ACTOR_ID, INSTALLATION_ID)
        result = restore_updates(app)
        self.assertEqual(result["status"], "restored", result)
        self.assertFalse((app / "scripts" / "a.py").exists(), "a.py must be reverted")
        self.assertFalse((app / "scripts" / "b.py").exists(), "b.py was never written")


class TestB2CorruptedRegistry(LaneBFixture):
    """Defect 05: a corrupted registry was treated as a first installation."""

    def _corrupt_app(self) -> Path:
        app = _make_app(self.tmp, runtime_layout=False)
        (app / ".agents").mkdir(parents=True, exist_ok=True)
        (app / ".agents" / "meta-project.json").write_text(
            '{"schema_version":', encoding="utf-8"
        )
        return app

    def test_the_unit_denial_names_the_unreadable_registry(self):
        app = self._corrupt_app()
        denial = _actor_admission_denial(app, "fixture-app/alpha::antigravity::ag-main::ghost")
        self.assertIsNotNone(denial, "a corrupted registry must deny admission")
        self.assertIn("registry", denial.lower())

    def test_missing_and_roleless_registries_keep_today(self):
        missing = _make_app(self.tmp, runtime_layout=False)
        self.assertIsNone(_actor_admission_denial(missing, ACTOR_ID))
        roleless = _make_app(self.tmp / "roleless", runtime_layout=False)
        (roleless / ".agents").mkdir(parents=True, exist_ok=True)
        (roleless / ".agents" / "meta-project.json").write_text(
            json.dumps({"schema_version": "1.1.0", "roles": {}}), encoding="utf-8"
        )
        self.assertIsNone(
            _actor_admission_denial(roleless, ACTOR_ID),
            "a valid registry without roles is the bootstrap state",
        )

    def test_corrupted_registry_refuses_apply_with_nothing_written(self):
        app = self._corrupt_app()
        origin = _make_origin(
            self.tmp,
            _manifest([_comp("scripts/x.py", "script")]),
            {"scripts/x.py": b"X = 1\n"},
        )
        with self.assertRaises(Exception) as ctx:
            _plan_and_apply(app, origin)
        self.assertIn("registry", str(ctx.exception).lower())
        self.assertFalse((app / "scripts" / "x.py").exists(), "a component was written")
        self.assertFalse((app / JOURNAL_REL).exists(), "the journal was written")
        self.assertFalse((app / LOCK_REL).exists(), "the lock was written")


class TestB3SkillReferences(LaneBFixture):
    """Defect 06: references installed outside the runtime directory."""

    def test_references_install_under_the_runtime_layout(self):
        manifest = _manifest([
            _comp("skills/demo/SKILL.md", "skill"),
            _comp("skills/demo/references/ref.md", "resource",
                  ["skills/demo/SKILL.md"]),
        ])
        origin = _make_origin(
            self.tmp, manifest,
            {"skills/demo/SKILL.md": SKILL_V1, "skills/demo/references/ref.md": REF_V1},
        )
        app = _make_app(self.tmp)
        _plan_and_apply(app, origin)
        self.assertTrue(
            (app / ".agents" / "skills" / "demo" / "references" / "ref.md").is_file(),
            "the reference must install under the runtime layout",
        )
        self.assertFalse(
            (app / "skills" / "demo" / "references" / "ref.md").exists(),
            "the reference landed at the root skills/",
        )

    def _old_installation(self, root_bytes: bytes, *, runtime: bool = True):
        """An installation of the OLD engine: the reference lives at the
        root level, the lock records the root target and the engine bytes."""
        app = _make_app(self.tmp, runtime_layout=runtime)
        ref_rel = "skills/demo/references/ref.md"
        (app / ref_rel).parent.mkdir(parents=True, exist_ok=True)
        (app / ref_rel).write_bytes(root_bytes)
        (app / ".agents" / "framework-lock.json").write_text(json.dumps({
            "schema_version": "1.0.0",
            "source": {
                "repository": "https://example.invalid/fixture/origin",
                "ref": "main", "commit_sha": "0" * 40,
                "origin": "upstream", "channel": "preview",
            },
            "components": [{
                "path": ref_rel,
                "kind": "resource",
                "base_sha256": _sha(root_bytes),
                "installed_sha256": _sha(REF_V1),
                "target": ref_rel,
            }],
            "installed_at": "2026-11-15T00:00:00Z",
        }), encoding="utf-8")
        return app

    def test_update_of_an_old_lock_moves_the_unedited_copy(self):
        origin = _make_origin(
            self.tmp,
            _manifest([_comp("skills/demo/references/ref.md", "resource")]),
            {"skills/demo/references/ref.md": REF_V2},
        )
        app = self._old_installation(REF_V1)
        _plan_and_apply(app, origin)
        self.assertFalse(
            (app / "skills" / "demo" / "references" / "ref.md").exists(),
            "the unedited old copy must be moved away, not left diverging",
        )
        moved = app / ".agents" / "skills" / "demo" / "references" / "ref.md"
        self.assertTrue(moved.is_file(), "the moved copy is missing")
        self.assertEqual(moved.read_bytes(), REF_V2)
        entry = _lock(app)["components"][0]
        self.assertEqual(entry.get("target"), ".agents/skills/demo/references/ref.md")

    def test_an_edited_old_copy_is_kept_and_reported(self):
        origin = _make_origin(
            self.tmp,
            _manifest([_comp("skills/demo/references/ref.md", "resource")]),
            {"skills/demo/references/ref.md": REF_V2},
        )
        user_bytes = REF_V1 + b"\n# user annotation\n"
        app = self._old_installation(user_bytes)
        pin = resolve_source(str(origin), "main")
        bundle = load_bundle(pin, None)
        plan = plan_updates(app, bundle, read_lock(app))
        kept_notes = json.dumps(plan.get("stale_kept") or [])
        self.assertIn(
            "skills/demo/references/ref.md", kept_notes,
            "the kept old copy must be reported",
        )
        apply_updates(app, plan, ACTOR_ID, INSTALLATION_ID)
        self.assertEqual(
            (app / "skills" / "demo" / "references" / "ref.md").read_bytes(),
            user_bytes,
            "the user-edited old copy must be kept",
        )
        self.assertEqual(
            (app / ".agents" / "skills" / "demo" / "references" / "ref.md").read_bytes(),
            REF_V2,
            "the update must land at the runtime target",
        )

    def test_an_edit_between_plan_and_apply_is_refused_not_absorbed(self):
        """A12-F1 (the stale --plan-file TOCTOU, weak_spots:59): an edit made
        to the old root-level copy BETWEEN plan and apply must NOT be silently
        absorbed into the baseline (the old copy unlinked, the edit surviving
        only in the journal's before_b64). The target-state guard never reads
        the old copy (the runtime target is absent until the migrate writes
        it), so apply re-verifies the migrate_from sha the plan recorded and
        REFUSES with ZERO writes — the edited copy survives, the runtime
        target stays unwritten, no journal is created, and the operator is
        told to re-plan. The bare-CLI path already re-plans; this is the
        --plan-file path the plan pins."""
        origin = _make_origin(
            self.tmp,
            _manifest([_comp("skills/demo/references/ref.md", "resource")]),
            {"skills/demo/references/ref.md": REF_V2},
        )
        app = self._old_installation(REF_V1)
        ref_rel = "skills/demo/references/ref.md"
        runtime_rel = ".agents/skills/demo/references/ref.md"
        pin = resolve_source(str(origin), "main")
        bundle = load_bundle(pin, None)
        plan = plan_updates(app, bundle, read_lock(app))
        self.assertEqual(
            sum(1 for a in plan["actions"] if a.get("op") == "migrate"), 1,
            "the fixture must produce exactly one migrate action (the old copy "
            "was unedited at plan time)",
        )
        # THE TOCTOU window: the user edits the old copy after the plan.
        edited = REF_V1 + b"\n# user annotation after plan\n"
        (app / ref_rel).write_bytes(edited)
        with self.assertRaises(ApplyError) as ctx:
            apply_updates(app, plan, ACTOR_ID, INSTALLATION_ID)
        self.assertIn(
            ref_rel, str(ctx.exception),
            "the refusal must name the migrate_from path",
        )
        # ZERO writes: the edited copy survives, the target is unwritten.
        self.assertEqual(
            (app / ref_rel).read_bytes(), edited,
            "the edited old copy must survive a refused apply — the edit is "
            "never absorbed into the baseline",
        )
        self.assertFalse(
            (app / runtime_rel).exists(),
            "a refused apply writes nothing at the runtime target",
        )
        self.assertFalse(
            (app / JOURNAL_REL).exists(),
            "a refused apply creates no journal (the guard precedes it)",
        )

    def test_a_deleted_old_copy_between_plan_and_apply_is_refused(self):
        """A12-F1 boundary case (symmetric with the target-drift guard, which
        refuses an absent target): the old copy is DELETED between plan and
        apply. The plan pinned a migrate from a source that no longer exists,
        so apply refuses (zero writes) rather than acting on a stale plan —
        the operator re-plans (a fresh plan sees no old copy and installs
        without a migrate op)."""
        origin = _make_origin(
            self.tmp,
            _manifest([_comp("skills/demo/references/ref.md", "resource")]),
            {"skills/demo/references/ref.md": REF_V2},
        )
        app = self._old_installation(REF_V1)
        ref_rel = "skills/demo/references/ref.md"
        pin = resolve_source(str(origin), "main")
        bundle = load_bundle(pin, None)
        plan = plan_updates(app, bundle, read_lock(app))
        (app / ref_rel).unlink()
        with self.assertRaises(ApplyError):
            apply_updates(app, plan, ACTOR_ID, INSTALLATION_ID)
        self.assertFalse(
            (app / ".agents" / "skills" / "demo" / "references" / "ref.md").exists(),
            "a refused apply on a deleted source writes nothing",
        )


class TestCliOutputJoinContract(unittest.TestCase):
    """The None-safe join of a CLI result's streams (packet h-cb86e27e3051,
    item 1): the windows-runner-3.12 leg raised a bare TypeError on
    ``res.stderr + res.stdout``; the stdlib contract guarantees both streams
    are ``str`` under ``capture_output=True``, so a non-string stream must
    surface as a meaningful FAILURE naming the stream and its type — never a
    TypeError, never a silent pass that could turn a missing-output
    regression green. Empty strings stay strings and flow into the content
    assertions, which still fail loudly when the refusal text is absent."""

    @staticmethod
    def _result(stdout, stderr):
        return subprocess.CompletedProcess(
            args=["cli"], returncode=1, stdout=stdout, stderr=stderr
        )

    def test_normal_streams_join_in_order(self):
        # The original join order at both call sites: stderr + stdout.
        self.assertEqual(_joined_cli_output(self._result("out", "err")), "errout")

    def test_empty_stderr_stays_a_string_and_flows_through(self):
        blob = _joined_cli_output(self._result("scripts/_common.py refused", ""))
        self.assertEqual(blob, "scripts/_common.py refused")
        self.assertIn("scripts/_common.py", blob)

    def test_none_stderr_fails_meaningfully_never_typeerror(self):
        with self.assertRaises(AssertionError) as caught:
            _joined_cli_output(self._result("out", None))
        message = str(caught.exception)
        self.assertIn("stderr", message)
        self.assertIn("NoneType", message)

    def test_none_stdout_fails_meaningfully_never_typeerror(self):
        with self.assertRaises(AssertionError) as caught:
            _joined_cli_output(self._result(None, "err"))
        message = str(caught.exception)
        self.assertIn("stdout", message)
        self.assertIn("NoneType", message)

    def test_a_result_without_the_streams_fails_meaningfully(self):
        class Bare:  # not a CompletedProcess at all
            returncode = 1

        with self.assertRaises(AssertionError) as caught:
            _joined_cli_output(Bare())
        self.assertIn("NoneType", str(caught.exception))


class TestRunnerLocaleReproRegression(unittest.TestCase):
    """The runner's locale condition, pinned (packet h-bd64a53c1944).

    The en-US Windows runner LOCALE-encodes the child's PIPED stderr
    (cp1252): the refusal's em dash U+2014 leaves the child as the single
    byte 0x97, the parent's strict utf-8 decode kills the reader thread,
    and the stream stays None in CompletedProcess with the exception
    unpropagated — the exact windows-leg failure (run 50021342083),
    reproduced byte-for-byte locally pre-fix (0x97 at positions 450/192
    in the two refusal tests, each with an Exception in thread line). The
    module's capture contract (_CLI_CAPTURE_KWARGS) carries errors=
    "replace" so the stream is ALWAYS a str on every platform; these
    tests force the runner condition with a cp1252 child and pin the
    fixed pattern — the content assertions stay byte-exact because every
    asserted path and marker is ASCII.
    """

    @staticmethod
    def _cp1252_child():
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "cp1252"
        code = (
            "import sys\n"
            "sys.stderr.write('refusal ' + chr(8212) + ' scripts/_common.py companion\\n')\n"
        )
        return [sys.executable, "-B", "-c", code], env

    def test_the_capture_contract_carries_errors_replace(self):
        self.assertEqual(_CLI_CAPTURE_KWARGS.get("errors"), "replace")
        self.assertEqual(_CLI_CAPTURE_KWARGS.get("encoding"), "utf-8")
        self.assertTrue(_CLI_CAPTURE_KWARGS.get("capture_output"))
        self.assertTrue(_CLI_CAPTURE_KWARGS.get("text"))

    def test_the_fixed_capture_survives_the_runner_condition(self):
        args, env = self._cp1252_child()
        res = subprocess.run(args, env=env, timeout=60, **_CLI_CAPTURE_KWARGS)
        self.assertIsInstance(res.stderr, str, "the stream must always arrive")
        self.assertIn("\ufffd", res.stderr, "the em dash must land as U+FFFD")
        self.assertNotIn("\u2014", res.stderr)
        self.assertIn(
            "scripts/_common.py", _joined_cli_output(res),
            "the ASCII companion path survives byte-exact",
        )


class TestB4ComponentsRequires(LaneBFixture):
    """Defect 07: --components installed a component without its requires."""

    MANIFEST = _manifest([
        _comp("scripts/insp.py", "script", ["scripts/_common.py", "scripts/_rep.py"]),
        _comp("scripts/_rep.py", "script", ["scripts/_common.py"]),
        _comp("scripts/_common.py", "script", []),
    ])
    FILES = {
        "scripts/insp.py": (
            b"#!/usr/bin/env python3\n"
            b"import argparse\n"
            b"from _common import stamp\n"
            b"parser = argparse.ArgumentParser(prog='insp')\n"
            b"parser.add_argument('--demo', action='store_true')\n"
            b"args = parser.parse_args()\n"
            b"print(stamp() if args.demo else 'insp ready')\n"
        ),
        "scripts/_rep.py": b"from _common import stamp\nVALUE = stamp()\n",
        "scripts/_common.py": b"def stamp():\n    return 'common ok'\n",
    }

    def _origin(self) -> Path:
        return _make_origin(self.tmp, self.MANIFEST, self.FILES)

    def test_the_filter_refuses_a_subset_and_names_the_companions(self):
        bundle = {"manifest": self.MANIFEST, "files": {}, "base": {}}
        with self.assertRaises(UpdateEngineError) as ctx:
            _filter_bundle(bundle, ["scripts/insp.py"])
        message = str(ctx.exception)
        self.assertIn("scripts/_common.py", message, "the companion must be named")
        self.assertIn("scripts/_rep.py", message, "the transitive companion must be named")
        full = {"manifest": self.MANIFEST, "files": {}, "base": {}}
        _filter_bundle(full, [c["path"] for c in self.MANIFEST["components"]])

    def test_a_requires_cycle_does_not_hang(self):
        manifest = _manifest([
            _comp("scripts/a.py", "script", ["scripts/b.py"]),
            _comp("scripts/b.py", "script", ["scripts/a.py"]),
        ])
        bundle = {"manifest": manifest, "files": {}, "base": {}}
        done = threading.Event()
        outcome: list = []

        def refuse():
            try:
                _filter_bundle(bundle, ["scripts/a.py"])
            except UpdateEngineError as exc:
                outcome.append(str(exc))
            except Exception as exc:  # noqa: BLE001 - recorded for the assertion
                outcome.append(f"{type(exc).__name__}: {exc}")
            finally:
                done.set()

        t = threading.Thread(target=refuse)
        t.start()
        self.assertTrue(done.wait(timeout=20), "the cycle walk must terminate")
        self.assertTrue(
            outcome and "scripts/b.py" in outcome[0],
            "the cycle must refuse and name the companion, not hang or pass",
        )

    def test_cross_family_edges_are_not_delivery_companions(self):
        # The scoping decision: a skill naming the script it uses is a
        # documented runtime dependency — refusing on it would refuse the
        # auditor's own test_06 deployment set (skills/* alone).
        manifest = _manifest([
            _comp("skills/demo/SKILL.md", "skill", ["scripts/tool.py"]),
            _comp("scripts/tool.py", "script", []),
        ])
        bundle = {"manifest": manifest, "files": {}, "base": {}}
        _filter_bundle(bundle, ["skills/demo/SKILL.md"])

    def test_the_cli_apply_includes_the_closure_by_default(self):
        # A12-B4 (Q3, weak_spots:60): closure inclusion is the DEFAULT — a
        # bare --components subset deploys its transitive requires closure,
        # no refusal. _filter_bundle's same-family refusal still guards
        # DIRECT callers (test_the_filter_refuses_a_subset_and_names_the_
        # companions), but the CLI completes the selection first, so the
        # subset installs working — the auditor's test_07 shape: a script
        # and its helpers arrive together, the consumer runs.
        origin = self._origin()
        app = _make_app(self.tmp, runtime_layout=False)
        res = subprocess.run(
            [sys.executable, "-B", str(REPO_ROOT / "scripts" / "update_meta_project.py"),
             "apply", "--source", str(origin), "--ref", "main",
             "--repo-root", str(app), "--components", "scripts/insp.py",
             "--installation", "local", "--actor", ACTOR_ID],
            **_CLI_CAPTURE_KWARGS, timeout=120,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        for rel in ("scripts/insp.py", "scripts/_rep.py", "scripts/_common.py"):
            self.assertTrue((app / rel).is_file(), f"{rel} must install (the closure)")
        run = subprocess.run(
            [sys.executable, "-B", str(app / "scripts" / "insp.py"), "--demo"],
            capture_output=True, text=True, encoding="utf-8", cwd=str(app), timeout=60,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("common ok", run.stdout, "the companion _common arrived")

    def test_the_cli_plan_includes_the_closure_by_default(self):
        # A12-B4 (Q3): plan --components a subset now plans its FULL closure
        # (the selection is completed before planning), so the bare subset no
        # longer refuses — it plans insp + its transitive companions.
        origin = self._origin()
        app = _make_app(self.tmp, runtime_layout=False)
        res = subprocess.run(
            [sys.executable, "-B", str(REPO_ROOT / "scripts" / "update_meta_project.py"),
             "plan", "--source", str(origin), "--ref", "main",
             "--repo-root", str(app), "--components", "scripts/insp.py"],
            **_CLI_CAPTURE_KWARGS, timeout=120,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        paths = {a["path"] for a in json.loads(res.stdout)["actions"]}
        self.assertEqual(
            paths, {"scripts/insp.py", "scripts/_rep.py", "scripts/_common.py"},
            "the plan must carry the full closure of the selected subset",
        )

    def test_the_complete_selection_installs_a_working_cli(self):
        origin = self._origin()
        app = _make_app(self.tmp, runtime_layout=False)
        paths = ",".join(c["path"] for c in self.MANIFEST["components"])
        res = subprocess.run(
            [sys.executable, "-B", str(REPO_ROOT / "scripts" / "update_meta_project.py"),
             "apply", "--source", str(origin), "--ref", "main",
             "--repo-root", str(app), "--components", paths,
             "--installation", "local", "--actor", ACTOR_ID],
            capture_output=True, text=True, encoding="utf-8", timeout=120,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        help_run = subprocess.run(
            [sys.executable, "-B", str(app / "scripts" / "insp.py"), "--help"],
            capture_output=True, text=True, encoding="utf-8",
            cwd=str(app), timeout=60,
        )
        self.assertEqual(help_run.returncode, 0, help_run.stderr)


class TestLazyRequiresSelection(unittest.TestCase):
    """WS3 (packet h-f33867db1673): ``lazy_requires`` is a delivery companion
    for selection purposes.

    The engine refuses BEFORE any write a subset that selects a component
    whose lazy companion is unselected — the refusal that replaces the
    auditor's incomplete-installation ModuleNotFoundError. The lazy edge is
    excluded from the requires graph (the manifest's hard graph stays
    acyclic when the companion hard-requires the requirer back), but the
    selection walk sees it, and the walk's ``seen`` set keeps a lazy/hard
    pair from hanging.
    """

    def test_the_real_manifest_pair_refuses_an_incomplete_selection(self):
        manifest = json.loads(
            (REPO_ROOT / "templates" / "release_manifest.json").read_text(
                encoding="utf-8"
            )
        )
        bundle = {"manifest": manifest, "files": {}, "base": {}}
        with self.assertRaises(UpdateEngineError) as ctx:
            _filter_bundle(
                bundle, ["scripts/verify_identity.py", "scripts/_common.py"]
            )
        self.assertIn("scripts/_report_intake.py", str(ctx.exception))
        # The complete conversation closure selects cleanly.
        _filter_bundle(bundle, [
            "scripts/verify_identity.py", "scripts/_common.py",
            "scripts/_report_intake.py", "scripts/_report_models.py",
        ])

    def test_a_lazy_edge_refuses_like_a_hard_one_and_the_walk_terminates(self):
        manifest = _manifest([
            {"path": "scripts/a.py", "kind": "script", "requires": [],
             "lazy_requires": ["scripts/b.py"]},
            {"path": "scripts/b.py", "kind": "script",
             "requires": ["scripts/a.py"], "lazy_requires": []},
        ])
        bundle = {"manifest": manifest, "files": {}, "base": {}}
        with self.assertRaises(UpdateEngineError) as ctx:
            _filter_bundle(bundle, ["scripts/a.py"])
        self.assertIn("scripts/b.py", str(ctx.exception))
        # Both selected: the lazy edge forward and the hard edge back are
        # satisfied; the walk terminates through `seen` and the selection
        # installs cleanly.
        _filter_bundle(bundle, ["scripts/a.py", "scripts/b.py"])


class TestB4VisibilityRework(LaneBFixture):
    """A12-B4 (Q3, weak_spots:60): cross-family requires are AUTO-INCLUDED.

    Rework round 1 (packet h-e8ab85950f96) made an unmet cross-family edge
    VISIBLE — a warning line + the ``unmet_runtime_requires`` JSON list, rc 0
    — because refusing it would refuse the auditor's skill-only deployments.
    A12-B4 supersedes that advisory for the CLI --components path: the
    requires closure is now included BY DEFAULT, so selecting a skill deploys
    it WITH the scripts it names — nothing is unmet, no warning fires, and the
    skill never dies at import for a missing script. The advisory machinery
    (``unmet_runtime_requires``, ``_filter_bundle``'s same-family refusal) is
    unchanged for DIRECT callers and the edge cases they guard; only the CLI
    completes the selection before planning/applying."""

    SKILL = "skills/relay-demo/SKILL.md"
    MANIFEST = _manifest([
        _comp(SKILL, "skill", ["scripts/tool.py", "scripts/helper.py"]),
        _comp("scripts/tool.py", "script", []),
        _comp("scripts/helper.py", "script", []),
        _comp("docs/guide.md", "doc", []),
    ])
    FILES = {
        SKILL: SKILL_V1,
        "scripts/tool.py": b"print('tool')\n",
        "scripts/helper.py": b"print('helper')\n",
        "docs/guide.md": b"# Guide\n",
    }

    def _origin(self) -> Path:
        return _make_origin(self.tmp, self.MANIFEST, self.FILES)

    def test_plan_includes_the_cross_family_closure_by_default(self):
        # A12-B4 (Q3, weak_spots:60): the cross-family edges (a skill naming
        # the scripts it runs) are AUTO-INCLUDED — the closure deploys them,
        # so nothing is unmet and no warning fires. This is the auditor's
        # test_06 shape: a skill subset installs together with its scripts.
        origin = self._origin()
        app = _make_app(self.tmp, runtime_layout=True)
        res = subprocess.run(
            [sys.executable, "-B", str(REPO_ROOT / "scripts" / "update_meta_project.py"),
             "plan", "--source", str(origin), "--ref", "main",
             "--repo-root", str(app), "--components", self.SKILL],
            capture_output=True, text=True, encoding="utf-8", timeout=120,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertNotIn("[UNMET-RUNTIME-REQUIRES]", res.stderr,
                         "the closure includes the scripts — nothing unmet")
        data = json.loads(res.stdout)
        self.assertEqual(
            data.get("unmet_runtime_requires"), [],
            "no cross-family edge is left unmet",
        )
        paths = {a["path"] for a in data["actions"]}
        self.assertEqual(
            paths, {self.SKILL, "scripts/tool.py", "scripts/helper.py"},
            "the plan carries the skill + its cross-family scripts",
        )

    def test_apply_includes_the_cross_family_closure_and_installs(self):
        # A12-B4 (Q3): apply --components a skill deploys its cross-family
        # scripts too (the closure), no warning — the skill never dies at
        # import for a missing script (the defect auto-inclusion fixes).
        origin = self._origin()
        app = _make_app(self.tmp, runtime_layout=True)
        res = subprocess.run(
            [sys.executable, "-B", str(REPO_ROOT / "scripts" / "update_meta_project.py"),
             "apply", "--source", str(origin), "--ref", "main",
             "--repo-root", str(app), "--components", self.SKILL,
             "--installation", "local", "--actor", ACTOR_ID],
            capture_output=True, text=True, encoding="utf-8", timeout=120,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertNotIn("[UNMET-RUNTIME-REQUIRES]", res.stderr,
                         "the closure includes the scripts — nothing unmet")
        self.assertEqual(
            json.loads(res.stdout).get("unmet_runtime_requires"), [],
            "no cross-family edge is left unmet",
        )
        self.assertTrue(
            (app / ".agents" / "skills" / "relay-demo" / "SKILL.md").is_file(),
            "the selected skill must install",
        )
        self.assertTrue((app / "scripts" / "tool.py").is_file(),
                        "the cross-family script must install (the closure)")
        self.assertTrue((app / "scripts" / "helper.py").is_file(),
                        "the cross-family script must install (the closure)")

    def test_no_warning_when_the_companions_are_selected(self):
        # Adversarial: the same selection with the scripts selected is
        # silent — no warning line, an empty list in the JSON.
        origin = self._origin()
        app = _make_app(self.tmp, runtime_layout=True)
        paths = ",".join([self.SKILL, "scripts/tool.py", "scripts/helper.py"])
        res = subprocess.run(
            [sys.executable, "-B", str(REPO_ROOT / "scripts" / "update_meta_project.py"),
             "apply", "--source", str(origin), "--ref", "main",
             "--repo-root", str(app), "--components", paths,
             "--installation", "local", "--actor", ACTOR_ID],
            capture_output=True, text=True, encoding="utf-8", timeout=120,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertNotIn("[UNMET-RUNTIME-REQUIRES]", res.stderr,
                         "a satisfied selection is silent")
        data = json.loads(res.stdout)
        self.assertEqual(data.get("unmet_runtime_requires"), [])

    def test_no_warning_for_a_component_without_cross_family_edges(self):
        # Adversarial: a component with no cross-family edges never warns.
        origin = self._origin()
        app = _make_app(self.tmp, runtime_layout=True)
        res = subprocess.run(
            [sys.executable, "-B", str(REPO_ROOT / "scripts" / "update_meta_project.py"),
             "plan", "--source", str(origin), "--ref", "main",
             "--repo-root", str(app), "--components", "docs/guide.md"],
            capture_output=True, text=True, encoding="utf-8", timeout=120,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertNotIn("[UNMET-RUNTIME-REQUIRES]", res.stderr,
                         "a component without cross-family edges is silent")
        data = json.loads(res.stdout)
        self.assertEqual(data.get("unmet_runtime_requires"), [])


if __name__ == "__main__":
    unittest.main()