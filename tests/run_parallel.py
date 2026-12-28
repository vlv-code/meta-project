#!/usr/bin/env python3
"""High-performance parallel test runner for Meta-Project test suite.

Features:
- Zero external dependencies: Python 3.10+ standard library only.
- Process-level isolation using concurrent.futures.ProcessPoolExecutor.
- LPT (Longest Processing Time) class scheduling: executes heavier classes first.
- Real-time progress indicators, timing summaries, and failure isolation.
- Exit code parity: 0 for all passed/skipped, 1 on any failure or error.
- Test-suite write guard (tests/_write_guard.py) in every worker process plus
  a git-status tree snapshot before/after the run; any mutation of the real
  repository tree is reported and exits with code 3. Disable with
  --no-write-guard or META_PROJECT_TEST_WRITE_GUARD=0.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import importlib
import io
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
TESTS_DIR = REPO_ROOT / "tests"
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

TREE_MUTATION_HEADER = "[TREE-MUTATION] The test suite modified the real repository tree:"
DELETED_MARKER = "<deleted>"


def _write_guard_enabled(flag_disabled: bool = False) -> bool:
    """True unless disabled via --no-write-guard or META_PROJECT_TEST_WRITE_GUARD=0."""
    if flag_disabled:
        return False
    return os.environ.get("META_PROJECT_TEST_WRITE_GUARD", "1") != "0"


def _inside_git_worktree(repo_root: Path) -> bool:
    """True when repo_root sits inside a git work tree (git missing -> False)."""
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=str(repo_root),
            capture_output=True,
            text=True, encoding="utf-8",
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0 and proc.stdout.strip() == "true"


def _hash_repo_path(repo_root: Path, rel_path: str) -> str:
    """sha256 hex of a repo file's bytes, or <deleted> when it is missing."""
    full = os.path.join(str(repo_root), *rel_path.split("/"))
    try:
        with open(full, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return DELETED_MARKER


def _tree_snapshot(repo_root: Path) -> Dict[str, str]:
    """Map every path git status reports to the sha256 of its bytes.

    Runs ``git status --porcelain=v1 -z --untracked-files=all`` with
    cwd=repo_root; both sides of a rename are mapped. When git is missing or
    the command fails, returns {} so the check is skipped silently.
    """
    try:
        proc = subprocess.run(
            ["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"],
            cwd=str(repo_root),
            capture_output=True,
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {}
    if proc.returncode != 0:
        return {}
    snapshot: Dict[str, str] = {}
    fields = proc.stdout.split(b"\0")
    idx = 0
    while idx < len(fields):
        raw = fields[idx]
        idx += 1
        if not raw:
            continue
        entry = os.fsdecode(raw)
        if len(entry) < 4:  # "XY " + at least one path character
            continue
        status = entry[:2]
        path = entry[3:]
        snapshot[path] = _hash_repo_path(repo_root, path)
        # In -z format, rename/copy entries carry the original path as an
        # extra NUL-terminated field right after the destination path.
        if status[:1] in ("R", "C") and idx < len(fields):
            orig = os.fsdecode(fields[idx])
            idx += 1
            if orig:
                snapshot[orig] = _hash_repo_path(repo_root, orig)
    return snapshot


def _snapshot_diff(before: Dict[str, str], after: Dict[str, str]) -> Dict[str, List[str]]:
    """Sorted added/removed/changed path lists between two tree snapshots."""
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    changed = sorted(p for p in set(before) & set(after) if before[p] != after[p])
    return {"added": added, "removed": removed, "changed": changed}


def _run_test_case_class(
    test_module_name: str,
    test_class_name: str,
    failfast: bool = False,
) -> Dict[str, Any]:
    """Worker task: execute all tests in a single TestCase class."""
    start_time = time.perf_counter()
    if _write_guard_enabled():
        # Must be installed BEFORE the test module is imported, exactly once
        # per worker process (install() itself is idempotent).
        import _write_guard

        _write_guard.install(REPO_ROOT)
    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()

    old_stdout = sys.stdout
    old_stderr = sys.stderr

    try:
        sys.stdout = stdout_buf
        sys.stderr = stderr_buf

        mod = importlib.import_module(test_module_name)
        cls = getattr(mod, test_class_name)
        suite = unittest.TestLoader().loadTestsFromTestCase(cls)

        result = unittest.TestResult()
        result.failfast = failfast
        suite.run(result)

        elapsed = time.perf_counter() - start_time

        failures = [(str(t), err) for t, err in result.failures]
        errors = [(str(t), err) for t, err in result.errors]
        skipped = [(str(t), reason) for t, reason in result.skipped]

        return {
            "module": test_module_name,
            "class": test_class_name,
            "tests_run": result.testsRun,
            "failures": failures,
            "errors": errors,
            "skipped": skipped,
            "elapsed": elapsed,
            "stdout": stdout_buf.getvalue(),
            "stderr": stderr_buf.getvalue(),
            "success": result.wasSuccessful(),
        }
    except Exception as exc:
        elapsed = time.perf_counter() - start_time
        import traceback

        tb = traceback.format_exc()
        return {
            "module": test_module_name,
            "class": test_class_name,
            "tests_run": 0,
            "failures": [],
            "errors": [(f"{test_module_name}.{test_class_name}", f"{exc}\n{tb}")],
            "skipped": [],
            "elapsed": elapsed,
            "stdout": stdout_buf.getvalue(),
            "stderr": stderr_buf.getvalue(),
            "success": False,
        }
    finally:
        sys.stdout = old_stdout
        sys.stderr = old_stderr


def discover_test_classes(
    tests_dir: Path, pattern: str = "test_*.py"
) -> List[Tuple[str, str, int]]:
    """Discover all TestCase classes and sort by estimated execution weight (LPT)."""
    loader = unittest.TestLoader()
    suite = loader.discover(str(tests_dir), pattern=pattern)

    classes_map: Dict[Tuple[str, str], int] = {}

    def _extract_tests(item: Any) -> None:
        if isinstance(item, unittest.TestCase):
            key = (item.__class__.__module__, item.__class__.__name__)
            classes_map[key] = classes_map.get(key, 0) + 1
        elif isinstance(item, unittest.TestSuite):
            for sub in item:
                _extract_tests(sub)

    _extract_tests(suite)

    def _weight(entry: Tuple[Tuple[str, str], int]) -> int:
        (mod, cls), count = entry
        score = count
        lower_name = f"{mod}.{cls}".lower()
        if "update" in lower_name:
            score += 200
        elif "manage" in lower_name:
            score += 80
        elif "acceptance" in lower_name:
            score += 50
        elif "boundaries" in lower_name:
            score += 30
        return score

    sorted_classes = sorted(classes_map.items(), key=_weight, reverse=True)
    return [(mod, cls, count) for (mod, cls), count in sorted_classes]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Parallel stdlib test runner for Meta-Project"
    )
    parser.add_argument(
        "--workers",
        "-w",
        type=int,
        default=min(8, os.cpu_count() or 4),
        help="Number of parallel worker processes (default: min(8, cpu_count))",
    )
    parser.add_argument(
        "--pattern",
        "-p",
        default="test_*.py",
        help="Pattern to match test files (default: test_*.py)",
    )
    parser.add_argument(
        "--failfast",
        "-f",
        action="store_true",
        help="Stop on first failure or error",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Verbose output",
    )
    parser.add_argument(
        "--no-write-guard",
        action="store_true",
        help=(
            "Disable the test-suite write guard and the repository "
            "tree-mutation snapshot check (same as "
            "META_PROJECT_TEST_WRITE_GUARD=0)"
        ),
    )
    args = parser.parse_args(argv)

    # Bytecode cache writes are disabled for the whole battery: on a cold
    # checkout the first import of a scripts/* module writes
    # scripts/__pycache__/*.pyc INSIDE the repository, which the write
    # guard rightly refuses (tests must write to a temp directory). The
    # parent stops writing .pyc directly; workers inherit the env flag
    # through ProcessPoolExecutor.
    sys.dont_write_bytecode = True
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

    if args.no_write_guard:
        # Propagate the switch to worker processes, which inherit this env.
        os.environ["META_PROJECT_TEST_WRITE_GUARD"] = "0"
    guard_enabled = _write_guard_enabled(args.no_write_guard)
    before_snapshot: Optional[Dict[str, str]] = None
    if guard_enabled and _inside_git_worktree(REPO_ROOT):
        before_snapshot = _tree_snapshot(REPO_ROOT)

    print(
        f"==> Discovering test suites in '{TESTS_DIR}' (pattern: '{args.pattern}')..."
    )
    class_items = discover_test_classes(TESTS_DIR, pattern=args.pattern)

    total_classes = len(class_items)
    estimated_tests = sum(c[2] for c in class_items)
    print(
        f"==> Scheduled {estimated_tests} tests across {total_classes} TestCase classes on {args.workers} worker(s) (LPT priority queue)."
    )

    start_wall = time.perf_counter()

    results: List[Dict[str, Any]] = []
    total_run = 0
    total_failures: List[Tuple[str, str, str]] = []
    total_errors: List[Tuple[str, str, str]] = []
    total_skipped: List[Tuple[str, str, str]] = []

    with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as executor:
        future_to_cls = {
            executor.submit(
                _run_test_case_class, mod, cls, args.failfast
            ): (mod, cls)
            for mod, cls, _ in class_items
        }

        for future in concurrent.futures.as_completed(future_to_cls):
            mod, cls = future_to_cls[future]
            try:
                res = future.result()
            except Exception as e:
                import traceback

                res = {
                    "module": mod,
                    "class": cls,
                    "tests_run": 0,
                    "failures": [],
                    "errors": [(f"{mod}.{cls}", f"Executor exception: {e}\n{traceback.format_exc()}")],
                    "skipped": [],
                    "elapsed": 0.0,
                    "stdout": "",
                    "stderr": "",
                    "success": False,
                }

            results.append(res)
            total_run += res["tests_run"]

            for tname, trace in res["failures"]:
                total_failures.append((res["module"], tname, trace))
            for tname, trace in res["errors"]:
                total_errors.append((res["module"], tname, trace))
            for tname, reason in res["skipped"]:
                total_skipped.append((res["module"], tname, reason))

            if args.verbose:
                status = "PASS" if res["success"] else "FAIL"
                print(
                    f"[{status}] {res['module']}.{res['class']} ({res['tests_run']} tests, {res['elapsed']:.2f}s)"
                )
            else:
                if not res["success"]:
                    sys.stdout.write("F" if res["failures"] else "E")
                elif res["skipped"]:
                    sys.stdout.write("s")
                else:
                    sys.stdout.write(".")
                sys.stdout.flush()

            if args.failfast and not res["success"]:
                print("\n[FAILFAST] Aborting remaining jobs due to failure.")
                executor.shutdown(wait=False, cancel_futures=True)
                break

    if not args.verbose:
        sys.stdout.write("\n")
        sys.stdout.flush()

    total_wall = time.perf_counter() - start_wall

    # Print failures and errors
    if total_failures or total_errors:
        print("\n" + "=" * 70)
        print("FAILURES AND ERRORS:")
        print("=" * 70)
        for mod, tname, trace in total_failures:
            print(f"\nFAIL: {tname} ({mod})")
            print("-" * 70)
            print(trace)
        for mod, tname, trace in total_errors:
            print(f"\nERROR: {tname} ({mod})")
            print("-" * 70)
            print(trace)

    print("\n" + "=" * 70)
    print("TEST EXECUTION SUMMARY:")
    print("=" * 70)
    print(f"Total Tests Run   : {total_run}")
    print(f"Classes Executed  : {len(results)} / {total_classes}")
    print(f"Failures          : {len(total_failures)}")
    print(f"Errors            : {len(total_errors)}")
    print(f"Skipped           : {len(total_skipped)}")
    print(f"Wall-Clock Time   : {total_wall:.2f}s")
    if class_items:
        cumulative_time = sum(r["elapsed"] for r in results)
        speedup = cumulative_time / max(0.001, total_wall)
        print(f"Cumulative CPU Time: {cumulative_time:.2f}s ({speedup:.1f}x parallel speedup)")

    # Print top 5 slowest classes
    slowest = sorted(results, key=lambda r: r["elapsed"], reverse=True)[:5]
    print("\nTop 5 Slowest TestCase Classes:")
    for i, s in enumerate(slowest, 1):
        print(f"  {i}. {s['module']}.{s['class']} ({s['tests_run']} tests) - {s['elapsed']:.2f}s")
    print("=" * 70)

    is_success = len(total_failures) == 0 and len(total_errors) == 0
    if is_success:
        print("[OK] All tests passed.")
    else:
        print("[FAIL] Test battery finished with errors.")

    if guard_enabled and before_snapshot is not None:
        after_snapshot = _tree_snapshot(REPO_ROOT)
        diff = _snapshot_diff(before_snapshot, after_snapshot)
        if diff["added"] or diff["removed"] or diff["changed"]:
            print()
            print(TREE_MUTATION_HEADER)
            for kind in ("added", "removed", "changed"):
                print(f"{kind}:")
                for path in diff[kind]:
                    print(f"  {path}")
            return 3

    return 0 if is_success else 1


if __name__ == "__main__":
    sys.exit(main())
