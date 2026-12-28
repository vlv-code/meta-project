#!/usr/bin/env python3
"""Adversarial tests for the test-suite write guard.

Covers two layers:
- ``tests/_write_guard.py``: a permanent per-process ``sys.addaudithook`` that
  refuses any mutation of the real repository tree from test code. Because an
  audit hook can never be removed, every probe below runs in a SUBPROCESS
  (``python -X utf8 -c``) so this test process itself never gets a hook.
- ``tests/run_parallel.py`` snapshot machinery: ``_tree_snapshot``,
  ``_snapshot_diff``, and the ``META_PROJECT_TEST_WRITE_GUARD`` /
  ``--no-write-guard`` switch.

Background (2026-11-30 incident): one unit test called a script in apply mode
without pinning its input path and rotated rows out of the real
``.agents/project_knowledge/tasks.md``. These tests pin the guard that makes
such a regression fail immediately.

Zero-dependency: Python 3.10+ stdlib only.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent
GUARD_ENV_VAR = "META_PROJECT_TEST_WRITE_GUARD"
GIT_MISSING = shutil.which("git") is None

if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

import run_parallel  # noqa: E402  (TESTS_DIR path setup must run first)
import _write_guard  # noqa: E402  (pure functions only — install() is never called here)


def _run_probe(code: str, probe_args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    """Run a guard probe in a fresh interpreter.

    Audit hooks are process-wide and permanent, so the guard under test must
    only ever be imported and installed inside short-lived subprocesses.
    """
    env = dict(os.environ)
    env["PYTHONPATH"] = str(TESTS_DIR) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-c", code, *probe_args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=180,
    )


def _probe_results(proc: subprocess.CompletedProcess) -> dict:
    """Parse the ``RESULT {json}`` line a probe prints on success."""
    for line in proc.stdout.splitlines():
        if line.startswith("RESULT "):
            return json.loads(line[len("RESULT "):])
    raise AssertionError(
        "probe produced no RESULT line\n"
        f"rc={proc.returncode}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    )


# Shared probe prelude: import the guard, expose repo via argv[1], and provide
# an ``attempt`` helper that classifies each operation. Note the classification
# contract: only RuntimeError with the guard prefix counts as "blocked";
# reaching the syscall (OSError, e.g. FileExistsError) proves the guard did
# NOT intercept the event.
_PROBE_HELPERS = r'''
import json, os, sys
import _write_guard
repo = sys.argv[1]
RESULTS = {}
_write_guard.install(repo)

def attempt(label, fn):
    try:
        fn()
        RESULTS[label] = "allowed"
    except RuntimeError as exc:
        message = str(exc)
        is_guard = message.startswith("test-suite write guard:")
        RESULTS[label] = "blocked" if is_guard else "runtime-error"
        RESULTS[label + " msg"] = message
    except OSError:
        # the syscall itself failed: the guard did not intercept the event
        RESULTS[label] = "oserror-unblocked"
'''

_PROBE_OPEN_WRITE_UNCAUGHT = r'''
import os, sys
import _write_guard
repo = sys.argv[1]
target = os.path.join(repo, "victim.txt")
_write_guard.install(repo)
with open(target, "w", encoding="utf-8") as fh:
    fh.write("must not land")
print("WROTE")
'''

_PROBE_TEMP_OK = _PROBE_HELPERS + r'''
outside = sys.argv[2]
attempt("out-write", lambda: open(os.path.join(outside, "scratch.txt"), "w", encoding="utf-8").write("temp writes are fine"))
attempt("repo-read", lambda: open(os.path.join(repo, "readme.txt"), encoding="utf-8").read())
attempt("repo-read-binary", lambda: open(os.path.join(repo, "readme.txt"), "rb").read())
print("RESULT " + json.dumps(RESULTS))
'''

_PROBE_PYCACHE = _PROBE_HELPERS + r'''
attempt("pycache-root-pyc", lambda: open(os.path.join(repo, "__pycache__", "x.pyc"), "wb").close())
attempt("pycache-nested-pyc", lambda: open(os.path.join(repo, "pkg", "__pycache__", "mod.cpython-312.pyc"), "wb").close())
attempt("pycache-txt", lambda: open(os.path.join(repo, "__pycache__", "notes.txt"), "w").close())
attempt("mkdir-pycache-again", lambda: os.mkdir(os.path.join(repo, "__pycache__")))
print("RESULT " + json.dumps(RESULTS))
'''

_PROBE_MUTATIONS = _PROBE_HELPERS + r'''
outside = sys.argv[2]
attempt("remove-repo-file", lambda: os.remove(os.path.join(repo, "f.txt")))
attempt("rename-into-repo", lambda: os.rename(os.path.join(outside, "g.txt"), os.path.join(repo, "moved_in.txt")))
attempt("replace-inside-repo", lambda: os.replace(os.path.join(repo, "f.txt"), os.path.join(repo, "f2.txt")))
attempt("mkdir-inside-repo", lambda: os.mkdir(os.path.join(repo, "newdir")))
attempt("rename-out-of-repo", lambda: os.rename(os.path.join(repo, "f.txt"), os.path.join(outside, "out.txt")))
attempt("rmtree-inside-repo", lambda: __import__("shutil").rmtree(os.path.join(repo, "sub")))
RESULTS["exists_f.txt"] = os.path.exists(os.path.join(repo, "f.txt"))
RESULTS["exists_moved_in.txt"] = os.path.exists(os.path.join(repo, "moved_in.txt"))
RESULTS["exists_f2.txt"] = os.path.exists(os.path.join(repo, "f2.txt"))
RESULTS["exists_newdir"] = os.path.exists(os.path.join(repo, "newdir"))
RESULTS["exists_out.txt"] = os.path.exists(os.path.join(outside, "out.txt"))
RESULTS["exists_sub"] = os.path.exists(os.path.join(repo, "sub"))
print("RESULT " + json.dumps(RESULTS))
'''

_PROBE_CWD_RESOLUTION = _PROBE_HELPERS + r'''
# Launched with cwd OUTSIDE the repo on purpose: if a buggy implementation
# resolved relative paths against the cwd captured at install() time instead
# of at event time, these relative writes would land outside and be allowed.
os.chdir(repo)
attempt("rel-open-root", lambda: open("relative.txt", "w").close())
os.chdir(os.path.join(repo, "sub"))
attempt("rel-open-sub", lambda: open("relative.txt", "w").close())
print("RESULT " + json.dumps(RESULTS))
'''

_PROBE_SIBLING = _PROBE_HELPERS + r'''
sibling = sys.argv[2]
attempt("sibling-write", lambda: open(os.path.join(sibling, "file.txt"), "w").close())
attempt("sibling-mkdir", lambda: os.mkdir(os.path.join(sibling, "deeper")))
attempt("repo-control-blocked", lambda: open(os.path.join(repo, "nope.txt"), "w").close())
print("RESULT " + json.dumps(RESULTS))
'''

_PROBE_DIR_FD_TEMP_OUTSIDE = _PROBE_HELPERS + r'''
outside = sys.argv[2]
entry = os.path.join(outside, "scratch_entry.txt")
with open(entry, "w", encoding="utf-8") as fh:
    fh.write("temp")
fd = os.open(outside, os.O_RDONLY)
try:
    attempt("dirdfd-temp-outside", lambda: os.unlink("scratch_entry.txt", dir_fd=fd))
finally:
    os.close(fd)
print("RESULT " + json.dumps(RESULTS))
'''

_PROBE_DIR_FD_INSIDE = _PROBE_HELPERS + r'''
# No setup here: the .agents ledger fixture is created by the PARENT test
# before this process exists — the guard installs first (via _PROBE_HELPERS)
# and an in-repo mutation from inside a guarded probe is itself the
# violation class under test (CI run 50008443301 red: the probe's own
# os.makedirs of .agents raised the guard's RuntimeError uncaught and the
# probe died before printing RESULT). The probe only performs the recorded
# dir_fd attempts and read-only opens.
ledger = os.path.join(sys.argv[1], ".agents", "project_knowledge")
fd = os.open(ledger, os.O_RDONLY)
try:
    attempt("dirdfd-ledger-removal", lambda: os.unlink("tasks.md", dir_fd=fd))
finally:
    os.close(fd)
fd2 = os.open(sys.argv[1], os.O_RDONLY)
try:
    attempt("dirdfd-mkdir-into-repo", lambda: os.mkdir("newdir", dir_fd=fd2))
finally:
    os.close(fd2)
print("RESULT " + json.dumps(RESULTS))
'''

_PROBE_DIR_FD_UNRESOLVABLE = _PROBE_HELPERS + r'''
# cwd is OUTSIDE the repo on purpose: today the relative name resolves
# against the cwd (outside) and the event is allowed; with the fix the
# unresolvable dir_fd makes the event a violation (fail closed).
attempt("dirdfd-bogus-relative", lambda: os.unlink("whatever.txt", dir_fd=987654))
print("RESULT " + json.dumps(RESULTS))
'''

_PROBE_DIR_FD_NO_FD = _PROBE_HELPERS + r'''
attempt("nodfd-relative-in-repo", lambda: os.unlink("readme.txt"))
fd = os.open(sys.argv[2], os.O_RDONLY)
try:
    target = os.path.join(sys.argv[2], "abs_entry.txt")
    with open(target, "w", encoding="utf-8") as fh:
        fh.write("x")
    attempt("abs-path-ignores-dirdfd", lambda: os.unlink(target, dir_fd=fd))
finally:
    os.close(fd)
print("RESULT " + json.dumps(RESULTS))
'''

_PROBE_SINGLE_INSTALL = r'''
import os, sys
import _write_guard
repo = sys.argv[1]
real_add = sys.addaudithook
registrations = []
def counting_add(hook):
    registrations.append(hook)
    real_add(hook)
# sys.addaudithook is looked up on the sys module at call time, so patching it
# here counts exactly how many hooks install() registers in this process.
sys.addaudithook = counting_add
r1 = _write_guard.install(repo)
r2 = _write_guard.install(repo)
sys.addaudithook = real_add
try:
    with open(os.path.join(repo, "readme.txt"), "w", encoding="utf-8") as fh:
        fh.write("x")
    outcome = "allowed"
except RuntimeError as exc:
    outcome = "blocked"
print("R1", r1)
print("R2", r2)
print("REGISTRATIONS", len(registrations))
print("OUT", "open-write", outcome)
'''


class WriteGuardProbeTests(unittest.TestCase):
    """The guard hook itself, exercised only in subprocesses."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wg_probe_")
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        (self.repo / "readme.txt").write_text("read only content\n", encoding="utf-8")

    def test_open_write_inside_repo_is_blocked_with_nonzero_rc(self) -> None:
        proc = _run_probe(_PROBE_OPEN_WRITE_UNCAUGHT, [str(self.repo)], cwd=self.repo)
        self.assertNotEqual(proc.returncode, 0, msg=proc.stdout)
        self.assertNotIn("WROTE", proc.stdout)
        expected = (
            "RuntimeError: test-suite write guard: open on "
            f"{self.repo / 'victim.txt'} is inside the repository ({self.repo}); "
            "tests must write to a temp directory"
        )
        runtime_lines = [
            line for line in proc.stderr.splitlines() if line.startswith("RuntimeError: ")
        ]
        self.assertEqual(runtime_lines, [expected], msg=proc.stderr)
        self.assertFalse((self.repo / "victim.txt").exists())

    def test_temp_write_and_repo_read_are_allowed(self) -> None:
        outside = self.base / "outside"
        outside.mkdir()
        proc = _run_probe(_PROBE_TEMP_OK, [str(self.repo), str(outside)], cwd=self.repo)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        results = _probe_results(proc)
        self.assertEqual(results["out-write"], "allowed")
        self.assertEqual(results["repo-read"], "allowed")
        self.assertEqual(results["repo-read-binary"], "allowed")
        self.assertTrue((outside / "scratch.txt").exists())

    def test_pycache_allowlist(self) -> None:
        (self.repo / "__pycache__").mkdir()
        (self.repo / "pkg" / "__pycache__").mkdir(parents=True)
        proc = _run_probe(_PROBE_PYCACHE, [str(self.repo)], cwd=self.repo)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        results = _probe_results(proc)
        self.assertEqual(results["pycache-root-pyc"], "allowed")
        self.assertEqual(results["pycache-nested-pyc"], "allowed")
        self.assertEqual(results["pycache-txt"], "blocked")
        self.assertEqual(results["mkdir-pycache-again"], "oserror-unblocked")
        self.assertTrue((self.repo / "__pycache__" / "x.pyc").exists())
        self.assertTrue((self.repo / "pkg" / "__pycache__" / "mod.cpython-312.pyc").exists())
        self.assertFalse((self.repo / "__pycache__" / "notes.txt").exists())

    def test_destructive_events_are_blocked(self) -> None:
        outside = self.base / "outside"
        outside.mkdir()
        (self.repo / "f.txt").write_text("data", encoding="utf-8")
        (self.repo / "sub").mkdir()
        (self.repo / "sub" / "inner.txt").write_text("inner", encoding="utf-8")
        (outside / "g.txt").write_text("g", encoding="utf-8")
        proc = _run_probe(
            _PROBE_MUTATIONS, [str(self.repo), str(outside)], cwd=self.repo
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        results = _probe_results(proc)
        for label in (
            "remove-repo-file",
            "rename-into-repo",
            "replace-inside-repo",
            "mkdir-inside-repo",
            "rename-out-of-repo",
            "rmtree-inside-repo",
        ):
            self.assertEqual(results[label], "blocked", msg=label)
        # Nothing may have moved: blocked events must leave the tree intact.
        self.assertTrue(results["exists_f.txt"])
        self.assertFalse(results["exists_moved_in.txt"])
        self.assertFalse(results["exists_f2.txt"])
        self.assertFalse(results["exists_newdir"])
        self.assertFalse(results["exists_out.txt"])
        self.assertTrue(results["exists_sub"])

    def test_relative_path_resolved_against_cwd_at_event_time(self) -> None:
        (self.repo / "sub").mkdir()
        # cwd=self.base: outside the repo at install() time on purpose (see probe).
        proc = _run_probe(_PROBE_CWD_RESOLUTION, [str(self.repo)], cwd=self.base)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        results = _probe_results(proc)
        self.assertEqual(results["rel-open-root"], "blocked")
        self.assertEqual(results["rel-open-sub"], "blocked")
        self.assertIn("relative.txt", results["rel-open-root msg"])
        self.assertFalse((self.repo / "relative.txt").exists())
        self.assertFalse((self.repo / "sub" / "relative.txt").exists())

    def test_sibling_directory_with_similar_name_is_not_inside(self) -> None:
        repo = self.base / "watched"
        repo.mkdir()
        (repo / "readme.txt").write_text("x\n", encoding="utf-8")
        sibling = self.base / "watched_other"
        sibling.mkdir()
        proc = _run_probe(_PROBE_SIBLING, [str(repo), str(sibling)], cwd=repo)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        results = _probe_results(proc)
        self.assertEqual(results["sibling-write"], "allowed")
        self.assertEqual(results["sibling-mkdir"], "allowed")
        self.assertEqual(results["repo-control-blocked"], "blocked")
        self.assertTrue((sibling / "file.txt").exists())
        self.assertTrue((sibling / "deeper").is_dir())

    def test_install_is_idempotent_and_registers_exactly_one_hook(self) -> None:
        proc = _run_probe(_PROBE_SINGLE_INSTALL, [str(self.repo)], cwd=self.repo)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        lines: dict[str, str] = {}
        for line in proc.stdout.splitlines():
            key, _, value = line.partition(" ")
            lines[key] = value
        self.assertEqual(lines.get("R1"), "True", msg="first install() must return True")
        self.assertEqual(lines.get("R2"), "False", msg="second install() must return False")
        self.assertEqual(
            lines.get("REGISTRATIONS"),
            "1",
            msg="install() must register exactly one audit hook per process",
        )
        self.assertEqual(lines.get("OUT"), "open-write blocked")


class DirFdPayloadTests(unittest.TestCase):
    """Lane G (defect 10): the pure dir_fd layer of the guard, exercised
    in-process — only the pure functions are called, no hook is installed.

    Contract: an audit event that CARRIES a dir_fd resolves its relative
    candidate against the directory the descriptor points at (CPython audit
    table: removal family (path, dir_fd); os.mkdir/os.chmod (path, mode,
    dir_fd); os.rename/os.link (src, dst, src_dir_fd, dst_dir_fd);
    os.symlink (src, dst, dir_fd)); an absolute path ignores the descriptor
    as the OS does; a descriptor that cannot be resolved makes the event a
    violation — a false alarm, never a blind eye; events without a
    descriptor keep the cwd semantics (pinned by the probes below).
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wg_payload_")
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()
        self.root_norm = _write_guard._normalize(str(self.repo))
        self.dir_names = frozenset({"__pycache__"})
        self.suffixes = frozenset({".pyc"})

    def _violation(self, event: str, args: tuple):
        return _write_guard._evaluate(
            event, args, self.root_norm, self.dir_names, self.suffixes, str(self.repo)
        )

    def test_candidate_pairs_carry_the_documented_dir_fd_positions(self) -> None:
        self.assertEqual(
            _write_guard._candidates_with_dir_fds("os.remove", ("f.txt", 7)),
            [("f.txt", 7)],
        )
        self.assertEqual(
            _write_guard._candidates_with_dir_fds("os.rmdir", ("d", 7)),
            [("d", 7)],
        )
        self.assertEqual(
            _write_guard._candidates_with_dir_fds("os.mkdir", ("d", 0o755, 8)),
            [("d", 8)],
        )
        self.assertEqual(
            _write_guard._candidates_with_dir_fds("os.chmod", ("f", 0o644, 8)),
            [("f", 8)],
        )
        self.assertEqual(
            _write_guard._candidates_with_dir_fds("os.rename", ("a", "b", 9, 10)),
            [("a", 9), ("b", 10)],
        )
        self.assertEqual(
            _write_guard._candidates_with_dir_fds("os.link", ("a", "b", 9, 10)),
            [("b", 10)],
        )
        self.assertEqual(
            _write_guard._candidates_with_dir_fds("os.symlink", ("s", "d", 11)),
            [("d", 11)],
        )
        self.assertEqual(
            _write_guard._candidates_with_dir_fds("open", ("f", "w", 2)),
            [("f", None)],
        )
        self.assertEqual(
            _write_guard._candidates_with_dir_fds("os.remove", ("f.txt", None)),
            [("f.txt", None)],
        )
        self.assertEqual(_write_guard._candidates_with_dir_fds("web.visit", ("x",)), [])

    def test_unresolvable_dir_fd_is_treated_as_inside(self) -> None:
        message = self._violation("os.remove", ("whatever.txt", 987654))
        self.assertIsNotNone(message, "an unresolvable dir_fd must fail closed")
        self.assertIn("could not be resolved", message)
        self.assertTrue(message.startswith("test-suite write guard:"))

    def test_absolute_path_ignores_the_descriptor(self) -> None:
        outside = str(Path(self._tmp.name) / "outside.txt")
        self.assertIsNone(self._violation("os.remove", (outside, 987654)))

    def test_dir_fd_none_keeps_plain_cwd_resolution(self) -> None:
        # No descriptor: the pair carries None and resolution stays cwd-based.
        # The cwd is pinned to the watched repo so the relative name resolves
        # inside it regardless of where the battery was launched from.
        old_cwd = os.getcwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, old_cwd)
        self.assertEqual(
            _write_guard._candidates_with_dir_fds("os.remove", ("f.txt", None)),
            [("f.txt", None)],
        )
        message = self._violation("os.remove", ("relative_probe.txt", None))
        self.assertIsNotNone(message, "a cwd-relative name inside the repo keeps today's semantics")


@unittest.skipUnless(
    sys.platform.startswith("linux"),
    "Lane G: dir_fd events are POSIX-only; the CI Linux leg runs these",
)
class DirFdProbeTests(unittest.TestCase):
    """Lane G (defect 10) end-to-end: real dir_fd syscalls in subprocesses.

    RED (today, on Linux): the temp-entry removal outside the repo is
    resolved against the cwd (inside the repo) and blocked — a false alarm
    that breaks legitimate tests; the unresolvable descriptor from a cwd
    outside the repo is allowed — a blind eye. Both flip with the fix.
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wg_dirdfd_")
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        (self.repo / "readme.txt").write_text("read only content\n", encoding="utf-8")
        self.outside = self.base / "outside"
        self.outside.mkdir()

    def test_temp_entry_removal_outside_repo_via_dir_fd_is_not_a_violation(self) -> None:
        proc = _run_probe(
            _PROBE_DIR_FD_TEMP_OUTSIDE, [str(self.repo), str(self.outside)], cwd=self.repo
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        results = _probe_results(proc)
        self.assertEqual(results["dirdfd-temp-outside"], "allowed", msg=results)
        self.assertFalse((self.outside / "scratch_entry.txt").exists())

    def test_dir_fd_mutations_inside_repo_are_violations(self) -> None:
        # The ledger fixture is created HERE, in the unguarded parent
        # process, pinned to the temp directory: the probe installs the
        # guard before anything else, so the fixture cannot be created
        # inside it — that mutation is the violation class under test (the
        # CI red of run 50008443301 was the probe's own guarded os.makedirs
        # of .agents escaping uncaught).
        ledger = self.repo / ".agents" / "project_knowledge"
        ledger.mkdir(parents=True)
        (ledger / "tasks.md").write_text("- [x] Step 1\n", encoding="utf-8")
        proc = _run_probe(_PROBE_DIR_FD_INSIDE, [str(self.repo)], cwd=self.repo)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        results = _probe_results(proc)
        self.assertEqual(results["dirdfd-ledger-removal"], "blocked", msg=results)
        self.assertEqual(results["dirdfd-mkdir-into-repo"], "blocked", msg=results)
        self.assertTrue((self.repo / ".agents" / "project_knowledge" / "tasks.md").exists())
        self.assertFalse((self.repo / "newdir").exists())

    def test_unresolvable_dir_fd_is_a_violation_even_from_outside_cwd(self) -> None:
        proc = _run_probe(
            _PROBE_DIR_FD_UNRESOLVABLE, [str(self.repo)], cwd=self.outside
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        results = _probe_results(proc)
        self.assertEqual(results["dirdfd-bogus-relative"], "blocked", msg=results)

    def test_no_dir_fd_events_keep_cwd_semantics_and_absolute_paths_pass(self) -> None:
        proc = _run_probe(
            _PROBE_DIR_FD_NO_FD, [str(self.repo), str(self.outside)], cwd=self.repo
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        results = _probe_results(proc)
        self.assertEqual(results["nodfd-relative-in-repo"], "blocked", msg=results)
        self.assertEqual(results["abs-path-ignores-dirdfd"], "allowed", msg=results)
        self.assertFalse((self.outside / "abs_entry.txt").exists())


@unittest.skipIf(GIT_MISSING, "git executable unavailable")
class TreeSnapshotTest(unittest.TestCase):
    """run_parallel._tree_snapshot on a throwaway git repository."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wg_snapshot_")
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self._blank_git_config = root / "blank-gitconfig"
        self._blank_git_config.write_text("", encoding="utf-8")
        repo = root / "snaprepo"
        repo.mkdir()
        self._git(repo, "init", "-q", "-b", "main")
        self._git(repo, "config", "user.email", "write-guard@example.invalid")
        self._git(repo, "config", "user.name", "Write Guard Fixture")
        self._git(repo, "config", "commit.gpgsign", "false")
        (repo / "tracked_a.txt").write_text("v1\n", encoding="utf-8")
        (repo / "tracked_b.txt").write_text("v1\n", encoding="utf-8")
        self._git(repo, "add", "-A")
        self._git(repo, "commit", "-qm", "seed")
        self.repo = repo

    def _git(self, repo: Path, *args: str) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        # Deterministic fixture: ignore machine-global git configuration.
        env["GIT_CONFIG_GLOBAL"] = str(self._blank_git_config)
        env["GIT_CONFIG_SYSTEM"] = str(self._blank_git_config)
        proc = subprocess.run(
            ["git", *args],
            cwd=str(repo),
            capture_output=True,
            text=True, encoding="utf-8",
            env=env,
            timeout=120,
        )
        self.assertEqual(proc.returncode, 0, msg=f"git {args} failed: {proc.stderr}")
        return proc

    def test_tree_snapshot_detects_untracked_modified_deleted(self) -> None:
        # Make both tracked files dirty first: the BEFORE snapshot must
        # already report them, so the later deletion lands in "changed".
        (self.repo / "tracked_a.txt").write_text("v2\n", encoding="utf-8")
        (self.repo / "tracked_b.txt").write_text("v2\n", encoding="utf-8")
        before = run_parallel._tree_snapshot(self.repo)
        self.assertEqual(set(before), {"tracked_a.txt", "tracked_b.txt"})
        self.assertRegex(before["tracked_a.txt"], r"^[0-9a-f]{64}$")

        # AFTER: the already-modified tracked file changes again, another
        # tracked file is deleted, and a new untracked file appears.
        (self.repo / "tracked_a.txt").write_text("v3\n", encoding="utf-8")
        os.remove(self.repo / "tracked_b.txt")
        (self.repo / "untracked_new.txt").write_text("new\n", encoding="utf-8")

        after = run_parallel._tree_snapshot(self.repo)
        diff = run_parallel._snapshot_diff(before, after)
        self.assertEqual(diff["added"], ["untracked_new.txt"])
        self.assertEqual(diff["removed"], [])
        self.assertEqual(diff["changed"], ["tracked_a.txt", "tracked_b.txt"])
        self.assertEqual(after["tracked_b.txt"], "<deleted>")


class SnapshotDiffTest(unittest.TestCase):
    def test_added_removed_changed_lists_are_sorted(self) -> None:
        before = {"z.txt": "h-z", "a.txt": "h-a", "keep.txt": "h-k1"}
        after = {"a.txt": "h-a", "keep.txt": "h-k2", "m.txt": "h-m", "b.txt": "h-b"}
        diff = run_parallel._snapshot_diff(before, after)
        self.assertEqual(
            diff,
            {
                "added": ["b.txt", "m.txt"],
                "removed": ["z.txt"],
                "changed": ["keep.txt"],
            },
        )


class WriteGuardSwitchTest(unittest.TestCase):
    """The small helper that decides whether the guard is enabled."""

    def test_env_var_and_flag_disable_the_guard(self) -> None:
        self.addCleanup(os.environ.pop, GUARD_ENV_VAR, None)
        os.environ.pop(GUARD_ENV_VAR, None)
        # Default is ON.
        self.assertTrue(run_parallel._write_guard_enabled())
        self.assertTrue(run_parallel._write_guard_enabled(False))
        os.environ[GUARD_ENV_VAR] = "0"
        self.assertFalse(run_parallel._write_guard_enabled())
        self.assertFalse(run_parallel._write_guard_enabled(True))
        os.environ[GUARD_ENV_VAR] = "1"
        self.assertTrue(run_parallel._write_guard_enabled())
        # Explicit --no-write-guard always wins.
        self.assertFalse(run_parallel._write_guard_enabled(True))


if __name__ == "__main__":
    unittest.main()
