#!/usr/bin/env python3
"""Lane A (Assignment 12, defect 02): one lock protocol, and a lock file that
is never removed after release.

The contract (plan section 4, Lane A):
1. One implementation of the file lock for every writer of the shared ledger
   files (observations.md, tasks.md, the archive files): record_obs.py,
   record_step.py, triage_incident.py, compact_memory.py. No private copies.
   It lives in scripts/_common.py — a registered manifest component whose
   requires edges already name it from all four writers (ADR #22).
2. A writer never removes a lock file after releasing it. The file stays on
   disk and outside the Git index (this repository ignores *.lock).
3. The read-modify-write cycle stays under one lock, as today. What
   disappears is the window in which two writers hold two different lock
   files with the same name (the auditor's Linux stress: 200/300 records
   survived; the same code with the unlink disabled: 300/300).
4. W10 (Assignment 53): the ledger writers serialise on one name —
   tasks.md.lock through file_lock — and record_step.py is the sole
   recounter: every one of its writes re-tallies every Assignment of the
   live ledger (each write makes every line true again, whichever unit it
   writes in). compact_memory.py shares the lock but writes no status
   line, so a stale status waits for the next record_step write. Under
   the lock a concurrent modification refuses the write — record_step's
   changed-refusal overwrites nothing and writes nothing (pinned by
   TestConcurrentWriterRefusal in tests/test_ledger_assignments.py).

The pre-fix Windows stress number (recorded in the ledger row, Step 376):
250/300 markers survived exactly once, 0 duplicated, one of six processes
died with OSError [Errno 36] Resource deadlock avoided — the msvcrt LK_LOCK
retry exhaustion (10 retries at 1s). Rework round 1, item 1 (packet
h-e8ab85950f96) replaces those Windows semantics: a blocking acquisition
now WAITS — a retry loop on LK_NBLCK with a short, slightly jittered sleep
and one generous deadline (120 s, the patchable module constant
_LOCK_WAIT_DEADLINE_SECONDS), after which the same fail-closed OSError is
raised. The 6x50 stress runs on Windows and must reach 300 of 300
(TestBlockingWaitRework); the Linux variant stays as it is.

Zero-dependency: Python 3.10+ stdlib only.
"""
from __future__ import annotations

import ast
import contextlib
import inspect
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = REPO_ROOT / "scripts"
sys.path[:0] = [str(REPO_ROOT), str(REPO_ROOT / "tests")]

from scripts import _common, compact_memory, record_obs, record_step, triage_incident  # noqa: E402

WRITER_SCRIPTS = (
    "record_obs.py",
    "record_step.py",
    "compact_memory.py",
    "triage_incident.py",
)


class TestOneLockImplementation(unittest.TestCase):
    """Contract 1: one implementation, every writer uses it, no private copy."""

    def test_every_writer_locks_through_the_common_module(self):
        for mod in (record_obs, record_step, compact_memory, triage_incident):
            with self.subTest(module=mod.__name__):
                self.assertIs(
                    mod.file_lock,
                    _common.file_lock,
                    "the writer must lock through the single implementation",
                )

    def test_no_script_defines_a_private_lock_copy(self):
        for name in WRITER_SCRIPTS:
            source = (SCRIPTS / name).read_text(encoding="utf-8")
            with self.subTest(script=name):
                self.assertNotIn("def file_lock", source, "a private copy of the lock")
                self.assertNotIn("_unlink_lock_file", source, "a private unlink helper")

    def test_no_unlink_call_targets_a_lock_path(self):
        # The lock of its own: no script of the four unlinks a lock path —
        # not now, not ever (defect 02 was exactly this unlink).
        for name in WRITER_SCRIPTS:
            source = (SCRIPTS / name).read_text(encoding="utf-8")
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                fn = node.func
                is_unlink = (isinstance(fn, ast.Attribute) and fn.attr == "unlink") or (
                    isinstance(fn, ast.Name) and fn.id == "unlink"
                )
                if not is_unlink:
                    continue
                for arg in list(node.args) + [kw.value for kw in node.keywords]:
                    seg = ast.get_source_segment(source, arg) or ""
                    with self.subTest(script=name, arg=seg):
                        self.assertNotIn(
                            "lock", seg.lower(), "a writer never unlinks a lock path"
                        )

    def test_the_repository_ignores_lock_files(self):
        # Contract 2's other half: the lock file stays on disk AND outside
        # the Git index — this repository already ignores *.lock. Read-only
        # check of the fact; .gitignore itself is never touched by the lane.
        content = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        patterns = [line.strip() for line in content.splitlines()]
        self.assertIn("*.lock", patterns, "the repository must ignore *.lock")


class TestLockFileNeverRemoved(unittest.TestCase):
    """Contract 2: the lock file survives the release — the unlink window
    between two writers was the lost-record mechanism of defect 02."""

    def test_the_lock_file_survives_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "ledger.lock"
            with _common.file_lock(lock):
                self.assertTrue(lock.exists())
            self.assertTrue(lock.exists(), "the lock file must survive the release")

    def test_the_lock_file_survives_repeated_acquisition(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "ledger.lock"
            for _ in range(3):
                with _common.file_lock(lock):
                    self.assertTrue(lock.exists())
            self.assertTrue(lock.exists())

    def test_record_observation_leaves_the_lock_file_behind(self):
        with tempfile.TemporaryDirectory() as tmp:
            obs = Path(tmp) / "observations.md"
            record_obs.record_observation(
                "runtime", "demo.py", "issue text", "solution text", obs_file=obs
            )
            self.assertTrue(obs.exists(), "the row was not recorded")
            self.assertTrue(
                Path(str(obs) + ".lock").exists(),
                "record_observation removed the lock file after release",
            )

    def test_the_cleanup_parameter_is_gone(self):
        params = set(inspect.signature(_common.file_lock).parameters)
        self.assertEqual(params, {"target", "blocking"})
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(TypeError):
                with _common.file_lock(Path(tmp) / "x.lock", cleanup=True):
                    pass


class TestConcurrentWriters(unittest.TestCase):
    """Contract 3: the read-modify-write cycle stays under one lock."""

    def test_three_writers_append_without_loss(self):
        # A third writer while a second is already waiting: with the lock
        # file never removed there is one inode, one lock, no double entry.
        with tempfile.TemporaryDirectory() as tmp:
            obs = Path(tmp) / "observations.md"
            errors: list = []

            def writer(i: int) -> None:
                try:
                    for k in range(10):
                        record_obs.record_observation(
                            "runtime", "demo.py", f"row#{i}-{k}", "solution", obs_file=obs
                        )
                except Exception as exc:  # recorded for the assertion below
                    errors.append(f"writer {i}: {type(exc).__name__}: {exc}")

            threads = [threading.Thread(target=writer, args=(i,)) for i in range(3)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=120)
            self.assertEqual(errors, [], "every writer must succeed")
            self.assertFalse(any(t.is_alive() for t in threads), "no writer may hang")
            content = obs.read_text(encoding="utf-8")
            for i in range(3):
                for k in range(10):
                    with self.subTest(writer=i, row=k):
                        self.assertEqual(content.count(f"row#{i}-{k} "), 1,
                                         "every record exactly once")

    def test_compaction_and_append_at_the_same_time(self):
        # The compaction rewrite and an observation append race for the same
        # lock: both succeed, and no record is lost between the two files.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            obs = root / "observations.md"
            arch = root / "archive"
            for k in range(8):
                record_obs.record_observation(
                    "runtime", "old.py", f"oldrow#{k}", "solution",
                    obs_file=obs, date_str=f"2020-01-{k + 1:02d}",
                )
            errors: list = []

            def appender() -> None:
                try:
                    for k in range(5):
                        record_obs.record_observation(
                            "runtime", "new.py", f"newrow#{k}", "solution", obs_file=obs
                        )
                except Exception as exc:  # recorded for the assertion below
                    errors.append(f"appender: {type(exc).__name__}: {exc}")

            t = threading.Thread(target=appender)
            t.start()
            # The incident of 2026-12-16 (dispatcher escalation h-b1b67cf40328):
            # this call once passed no --tasks, so compact_memory compacted the
            # REAL .agents/project_knowledge/tasks.md (default relative to the
            # cwd) and wrote the archive chunk into the temporary directory.
            # Every path of a mutating CLI is pinned to the temporary
            # directory — the rule of the escalation, step 2.
            tasks_file = root / "tasks.md"
            tasks_file.write_text(
                "# Tasks\n\n- [x] Step 1: an old closed row\n", encoding="utf-8"
            )
            comp = subprocess.run(
                [sys.executable, "-X", "utf8", str(SCRIPTS / "compact_memory.py"),
                 "--observations", str(obs), "--tasks", str(tasks_file),
                 "--archive-dir", str(arch),
                 "--max-observations", "5", "--keep-observations", "3"],
                cwd=str(REPO_ROOT), capture_output=True, text=True,
                encoding="utf-8", timeout=120,
            )
            t.join(timeout=120)
            self.assertEqual(errors, [], "the appender must succeed")
            self.assertEqual(comp.returncode, 0, f"compaction failed: {comp.stderr}")
            both = obs.read_text(encoding="utf-8")
            archived = "".join(
                p.read_text(encoding="utf-8") for p in arch.glob("*.md")
            ) if arch.exists() else ""
            for k in range(5):
                with self.subTest(row=k):
                    self.assertEqual(
                        both.count(f"newrow#{k} ") + archived.count(f"newrow#{k} "),
                        1, "no appended record lost between obs and archive",
                    )

    @unittest.skipUnless(
        sys.platform.startswith("linux"), "Linux concurrent writer test"
    )
    def test_stress_six_writers_fifty_each(self):
        # The auditor's test_02, mirrored: six processes, fifty observations
        # each, through record_observation — all 300 unique records present
        # exactly once. Pre-fix on Linux the auditor measured 200/300 (and
        # 52/150 with three writers); the same code with the unlink disabled
        # kept 300/300.
        code = (
            "import sys\n"
            "from pathlib import Path\n"
            "from scripts.record_obs import record_observation\n"
            "for k in range(50):\n"
            "    record_observation('runtime', 'demo.py', f'event#{int(sys.argv[2])*50+k:03d}#',\n"
            "                       'resolve', obs_file=Path(sys.argv[1]))\n"
        )
        import os as _os

        env = {
            k: v
            for k, v in _os.environ.items()
            if not k.startswith(("GIT_", "ANTIGRAVITY_", "META_PROJECT_", "PYTHONPATH"))
        }
        env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "observations.md"
            with contextlib.ExitStack() as stack:
                children = [
                    stack.enter_context(subprocess.Popen(
                        [sys.executable, "-B", "-c", code, str(target), str(i)],
                        cwd=str(REPO_ROOT), env=env,
                    ))
                    for i in range(6)
                ]
                codes = [p.wait(timeout=120) for p in children]
            self.assertEqual(codes, [0] * 6, f"a writer died: {codes}")
            body = target.read_text(encoding="utf-8")
            self.assertEqual(
                sum(body.count(f"event#{i:03d}#") == 1 for i in range(300)),
                300, "all 300 unique records must survive exactly once",
            )


class TestBlockingWaitRework(unittest.TestCase):
    """Rework round 1, item 1 (packet h-e8ab85950f96): the Windows blocking
    acquisition WAITS until it gets the lock.

    Plan Lane A contract 3: a retry loop on LK_NBLCK with a short, slightly
    jittered sleep and one generous deadline (120 s — the module constant
    ``_LOCK_WAIT_DEADLINE_SECONDS``, patchable because the public signature
    is locked to {target, blocking} by test_the_cleanup_parameter_is_gone);
    after the deadline the same fail-closed OSError is raised as today. A
    non-blocking acquisition is unchanged. POSIX is unchanged. The
    pre-rework Windows semantics (LK_LOCK: 10 retries at 1 s) killed a
    writer of six under the 6x50 stress with 50 of the 300 records unwritten.
    """

    def test_stress_six_writers_fifty_each_on_every_platform(self):
        # (a) The 6x50 stress as a test that RUNS on Windows (not
        # skipUnless linux): today 250 of 300 with a dead writer; expected
        # 300 of 300, every child rc 0. The Linux variant in
        # TestConcurrentWriters stays exactly as it is (the auditor mirror).
        # Same children, same env scrub, same pins: the observation file is
        # the only path the children touch, and it is under the temp dir.
        code = (
            "import sys\n"
            "from pathlib import Path\n"
            "from scripts.record_obs import record_observation\n"
            "for k in range(50):\n"
            "    record_observation('runtime', 'demo.py', f'event#{int(sys.argv[2])*50+k:03d}#',\n"
            "                       'resolve', obs_file=Path(sys.argv[1]))\n"
        )
        import os as _os

        env = {
            k: v
            for k, v in _os.environ.items()
            if not k.startswith(("GIT_", "ANTIGRAVITY_", "META_PROJECT_", "PYTHONPATH"))
        }
        env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "observations.md"
            with contextlib.ExitStack() as stack:
                children = [
                    stack.enter_context(subprocess.Popen(
                        [sys.executable, "-B", "-c", code, str(target), str(i)],
                        cwd=str(REPO_ROOT), env=env,
                    ))
                    for i in range(6)
                ]
                # 300 s (not the Linux variant's 120 s): under the retry
                # loop a contended acquisition waits in 50-100 ms steps up
                # to the 120 s deadline, so a dying child must be given
                # room to finish its loop and report its real rc.
                codes = [p.wait(timeout=300) for p in children]
            self.assertEqual(codes, [0] * 6, f"a writer died: {codes}")
            body = target.read_text(encoding="utf-8")
            self.assertEqual(
                sum(body.count(f"event#{i:03d}#") == 1 for i in range(300)),
                300, "all 300 unique records must survive exactly once",
            )

    def test_a_waiter_gets_the_lock_after_a_holder_of_eleven_seconds(self):
        # (b) SLOW TEST (~12 s wall) — stated here per the rework packet: a
        # waiter acquires after a holder that holds longer than ten seconds.
        # Under the pre-rework Windows semantics the waiter's LK_LOCK gave
        # up after 10 retries at 1 s and died with the record unwritten;
        # the contract is that the blocking acquisition simply waits.
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "shared.lock"
            errors: list = []
            holder_got = threading.Event()
            waiter_acquired = threading.Event()
            waiter_done = threading.Event()
            started: list = []
            acquired_at: list = []

            def holder() -> None:
                with _common.file_lock(lock, blocking=True):
                    holder_got.set()
                    time.sleep(11.0)

            def waiter() -> None:
                try:
                    started.append(time.monotonic())
                    with _common.file_lock(lock, blocking=True):
                        acquired_at.append(time.monotonic())
                        waiter_acquired.set()
                except Exception as exc:  # recorded for the assertion below
                    errors.append(f"waiter: {type(exc).__name__}: {exc}")
                finally:
                    waiter_done.set()

            th = threading.Thread(target=holder)
            tw = threading.Thread(target=waiter)
            th.start()
            self.assertTrue(holder_got.wait(timeout=30), "the holder never got the lock")
            tw.start()
            self.assertTrue(waiter_done.wait(timeout=90), "the waiter never returned")
            th.join(timeout=30)
            self.assertFalse(th.is_alive(), "the holder must release")
            self.assertEqual(errors, [], "the blocking waiter must not be raised at")
            self.assertTrue(waiter_acquired.is_set(), "the waiter never got the lock")
            self.assertGreaterEqual(
                acquired_at[0] - started[0], 10.0,
                "the holder held 11 s - the waiter must have waited past ten",
            )

    def test_the_deadline_raises_the_fail_closed_oserror(self):
        # (c) The deadline: a holder that never releases, a waiter patched
        # to a tiny deadline, the fail-closed OSError, nothing written. The
        # deadline is the module constant _LOCK_WAIT_DEADLINE_SECONDS
        # (120 s in production) — the public signature is locked to
        # {target, blocking}, so the constant is what the tests patch.
        # Platform scope — the DECLARED contract (_common.py section
        # comment): the deadline bounds the WINDOWS retry loop, "POSIX
        # fcntl.flock (LOCK_EX) is unchanged: blocking waits", and the
        # constant is itself documented as the deadline of a blocking
        # WINDOWS acquisition. The Windows leg locks the raise; the POSIX
        # leg locks the declared asymmetry — a patched tiny deadline must
        # NOT cut a blocking wait short, the waiter acquires when the
        # holder releases. The CI red of run 50008443301 ("OSError not
        # raised" on ubuntu) was this test's premise assuming the Windows
        # deadline on Linux; packet h-c3ed889f0f4e item 2 adjudicated the
        # premise wrong, not the code.
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "held.lock"
            holder_got = threading.Event()
            release = threading.Event()
            errors: list = []

            def holder() -> None:
                try:
                    with _common.file_lock(lock, blocking=True):
                        holder_got.set()
                        release.wait(timeout=60)
                except Exception as exc:  # recorded for the assertion below
                    errors.append(f"holder: {type(exc).__name__}: {exc}")

            th = threading.Thread(target=holder, daemon=True)
            th.start()
            self.assertTrue(holder_got.wait(timeout=30), "the holder never got the lock")
            self.assertEqual(errors, [], "the holder itself must not fail")
            try:
                with mock.patch.object(_common, "_LOCK_WAIT_DEADLINE_SECONDS", 0.3):
                    if sys.platform == "win32":
                        with self.assertRaises(OSError):
                            with _common.file_lock(lock, blocking=True):
                                pass  # never entered: the acquisition must fail closed
                    else:
                        # POSIX: the blocking wait is unbounded by the
                        # deadline constant (declared contract). Release the
                        # holder shortly so the wait completes instead of
                        # idling for the holder's 60 s timeout.
                        threading.Timer(0.6, release.set).start()
                        with _common.file_lock(lock, blocking=True):
                            pass  # entered: the blocking acquisition waited
                self.assertEqual(
                    lock.stat().st_size, 0,
                    "the lock file stays empty — the acquisition path never "
                    "writes, refused or granted",
                )
            finally:
                # The holder must be released even when the assertion above
                # fails — otherwise its open handle defeats the temp-dir
                # cleanup (WinError 32) and buries the real error.
                release.set()
                th.join(timeout=15)
            self.assertFalse(th.is_alive(), "the holder must be released")
            self.assertEqual(errors, [])

    def test_two_waiters_behind_one_holder_both_get_through(self):
        # (d) Adversarial: two waiters behind one holder both get through,
        # in some order, no record lost. The holder keeps the lock 1.5 s —
        # a serialization lock (it holds under the old semantics too; the
        # RED drivers of this item are (a), (b) and (c)).
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "shared.lock"
            markers = Path(tmp) / "markers.txt"
            errors: list = []
            holder_got = threading.Event()

            def holder() -> None:
                with _common.file_lock(lock, blocking=True):
                    holder_got.set()
                    time.sleep(1.5)

            def waiter(name: str) -> None:
                try:
                    with _common.file_lock(lock, blocking=True):
                        with open(markers, "a", encoding="utf-8") as fh:
                            fh.write(name + "\n")
                except Exception as exc:  # recorded for the assertion below
                    errors.append(f"waiter {name}: {type(exc).__name__}: {exc}")

            th = threading.Thread(target=holder)
            th.start()
            self.assertTrue(holder_got.wait(timeout=30), "the holder never got the lock")
            ws = [threading.Thread(target=waiter, args=(n,)) for n in ("A", "B")]
            for w in ws:
                w.start()
            th.join(timeout=30)
            for w in ws:
                w.join(timeout=60)
            self.assertFalse(th.is_alive(), "the holder must release")
            self.assertFalse(any(w.is_alive() for w in ws), "no waiter may hang")
            self.assertEqual(errors, [], "no waiter may be raised at")
            lines = markers.read_text(encoding="utf-8").split()
            self.assertEqual(
                sorted(lines), ["A", "B"],
                "both waiters get through exactly once, in some order",
            )


class TestAdversarialLockCases(unittest.TestCase):
    """The adversarial cases of the plan, in the same RED phase."""

    def test_a_stale_lock_file_without_a_holder_is_acquired(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "stale.lock"
            lock.write_text("stale bytes from a dead run\n", encoding="utf-8")
            with _common.file_lock(lock, blocking=False):
                pass
            self.assertEqual(
                lock.read_text(encoding="utf-8"), "stale bytes from a dead run\n",
                "the lock never truncates the file it guards",
            )

    def test_the_lock_file_deleted_by_a_third_party_while_held(self):
        # A writer never unlinks the lock file (contract 2) — an EXTERNAL
        # actor can still delete it, and a name-based advisory lock cannot
        # prevent that on POSIX: the next acquirer opens a fresh inode. On
        # Windows the OS blocks the deletion while a handle is open (the
        # scenario cannot arise — an even stronger guarantee). The declared
        # boundary, stated here so no one reads exclusivity as a guarantee
        # against outside deletion.
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "shared.lock"
            acquired = threading.Event()
            errors: list = []
            external: list = []

            def holder() -> None:
                try:
                    with _common.file_lock(lock, blocking=False):
                        acquired.set()
                        threading.Event().wait(0.4)
                except Exception as exc:  # recorded for the assertion below
                    errors.append(f"holder: {type(exc).__name__}: {exc}")

            t = threading.Thread(target=holder)
            t.start()
            self.assertTrue(acquired.wait(timeout=30), "the holder never acquired")
            try:
                lock.unlink()  # the third party — never a writer of the protocol
                external.append("deleted")
            except PermissionError:
                external.append("blocked")
            t.join(timeout=30)
            self.assertEqual(errors, [], "the holder must not raise")
            if external[0] == "deleted":
                self.assertFalse(lock.exists(), "POSIX: the deleted inode stays gone")
            # A fresh writer after the release: POSIX recreates the file,
            # Windows locks the survivor — neither crashes, both end with
            # the lock file on disk.
            with _common.file_lock(lock, blocking=False):
                pass
            self.assertTrue(lock.exists(), "the lock file is on disk after the run")

    def test_a_holder_dying_inside_the_critical_section_releases_the_lock(self):
        # The OS releases the lock with the process: a dead holder leaves the
        # (stale) lock file behind, and the next writer acquires it.
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "dying.lock"
            code = (
                "import sys, os\n"
                f"sys.path.insert(0, {str(REPO_ROOT)!r})\n"
                "from scripts._common import file_lock\n"
                f"f = open({str(lock)!r}, 'a+b')\n"
                "ctx = file_lock(f)\n"
                "ctx.__enter__()\n"
                "os._exit(1)\n"
            )
            dead = subprocess.run(
                [sys.executable, "-B", "-c", code],
                cwd=str(REPO_ROOT), capture_output=True, timeout=60,
            )
            self.assertNotEqual(dead.returncode, 0, "the holder must die holding")
            done = threading.Event()

            def next_writer() -> None:
                with _common.file_lock(lock, blocking=True):
                    done.set()

            t = threading.Thread(target=next_writer)
            t.start()
            self.assertTrue(done.wait(timeout=30), "the next writer must not block forever")
            t.join(timeout=10)
            self.assertTrue(lock.exists(), "the stale lock file stays on disk")

    def test_record_step_and_triage_incident_write_tasks_at_once(self):
        # Two different tools, one tasks.md, one lock protocol: both writes
        # land, and the ledger lock survives the run. record_step carries a
        # concurrent-writer guard (a refusal, rc 2, re-runs safely) — the
        # retry keeps the test about the lock, not about the timing.
        from test_record_step import ACTOR_A, TASKS_REL, _build_repo

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp).resolve()
            _build_repo(repo)
            tasks = repo / TASKS_REL
            rs_cmd = [
                sys.executable, "-X", "utf8", str(SCRIPTS / "record_step.py"),
                "--repo-root", str(repo), "--actor-id", ACTOR_A,
                "--open", "--title", "Concurrent lane row", "--goal", "g", "--next", "n",
            ]
            tri_cmd = [
                sys.executable, "-X", "utf8", str(SCRIPTS / "triage_incident.py"),
                "probe", "--tasks", str(tasks), "--actor", ACTOR_A,
                "--id", "INC-901", "--symptom", "s", "--hypothesis", "h",
                "--discriminator", "d",
            ]
            tri = subprocess.Popen(tri_cmd, cwd=str(REPO_ROOT),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, encoding="utf-8")
            rs = subprocess.Popen(rs_cmd, cwd=str(REPO_ROOT),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, encoding="utf-8")
            tri_out = tri.communicate(timeout=120)
            # The call drains the pipes (a returncode check before it can
            # block); the first run's output is unused — the refusal branch
            # below asserts on the re-run's stderr.
            rs.communicate(timeout=120)
            self.assertEqual(tri.returncode, 0, f"triage failed: {tri_out}")
            if rs.returncode != 0:
                # the concurrent-writer refusal: re-run, the guard is the
                # protocol working, not a loss.
                rs2 = subprocess.run(rs_cmd, cwd=str(REPO_ROOT),
                                     capture_output=True, text=True, encoding="utf-8",
                                     timeout=120)
                self.assertEqual(rs2.returncode, 0, f"record_step failed: {rs2.stderr}")
            text = tasks.read_text(encoding="utf-8")
            self.assertIn("Concurrent lane row", text, "the record_step row is missing")
            self.assertIn("INC-901", text, "the triage probe block is missing")
            self.assertTrue(
                tasks.with_name(tasks.name + ".lock").exists(),
                "the ledger lock must survive the run",
            )

    def test_the_lock_cannot_be_created_the_declared_semantics(self):
        # Today's declared semantics stay: a lock file that cannot be
        # created fails closed — the OSError propagates, nothing is written.
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "blocker.lock"
            blocker.mkdir()
            with self.assertRaises(OSError):
                with _common.file_lock(blocker):
                    pass


if __name__ == "__main__":
    unittest.main()