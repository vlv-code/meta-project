#!/usr/bin/env python3
"""Distribution mirror battery: a maintainer's tool (dist-only, no role in a
downstream repository).

Builds, in a scratch directory OUTSIDE the repository, exactly what the
distribution branch will hold — the working tree restricted to the
distribution paths of ``sync_dist_branch`` — commits it there as one clean
commit and runs the test battery inside it. The report is written next to
the scratch directory, never into it. The real repository is read, never
written.

Why a tool (Guardian F1 of Step 186): an acceptance copy built by deleting
files keeps empty directories behind, and a directory that exists is not a
tree that was installed. This mirror creates a directory only to hold a
file, so no skeleton can exist, and every role builds the same tree.

Zero-dependency (Python 3.10+ stdlib + git). The tool imports nothing from
the update graph (no ``_common``, no manifest component): like
``sync_dist_branch`` it is maintainer automation, its refusals are plain
lines with exit code 2.

Usage:
  python scripts/dist_battery.py --dry-run                 # what the mirror would hold
  python scripts/dist_battery.py                           # build, commit, run
  python scripts/dist_battery.py --keep                    # keep a green mirror too
  python scripts/dist_battery.py --scratch <dir> --report <file>

Exit codes: the battery's own; 2 on a refusal (nothing is created).

The tree must be a git repository: the file list is git's (tracked,
untracked, never ignored). A plain export has none — ``git init`` it first.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
from typing import Dict, List, Optional

try:  # the distribution paths live with the tool that mirrors the branch
    from scripts.sync_dist_branch import DIST_PATHS, _is_dist_allowed
except ImportError:  # direct script execution: python scripts/dist_battery.py
    from sync_dist_branch import DIST_PATHS, _is_dist_allowed

REFUSED_CODE = "DIST_BATTERY_REFUSED"
RUNNER = "tests/run_parallel.py"
DEFAULT_WORKERS = 8
SUMMARY_PREFIXES = ("Failures", "Errors", "Skipped", "Wall-Clock")
SUMMARY_MARKERS = ("All tests passed", "TREE-MUTATION")


class DistBatteryRefusal(Exception):
    """Fail-closed refusal carrying the ADR error envelope fields (exit code 2)."""

    def __init__(
        self,
        file_ref: str,
        reason: str,
        expected: str,
        actual: str,
        next_step: str,
    ) -> None:
        super().__init__(reason)
        self.file_ref = file_ref
        self.reason = reason
        self.expected = expected
        self.actual = actual
        self.next_step = next_step


def resolve_repo_root(explicit: Optional[str]) -> Optional[Path]:
    """--repo-root, or the nearest directory above the current one with a ``.git``."""
    if explicit:
        root = Path(explicit).resolve()
        return root if (root / ".git").exists() else None
    current = Path.cwd().resolve()
    while True:
        if (current / ".git").exists():
            return current
        if current.parent == current:
            return None
        current = current.parent


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise DistBatteryRefusal(
            str(cwd),
            f"git {args[0]} failed",
            "a git command that succeeds",
            (proc.stderr or proc.stdout).strip()[:400],
            "fix the git state named above and re-run",
        )
    return proc.stdout


def dist_files(repo_root: Path) -> List[str]:
    """The files of the working tree under the distribution paths, as they
    lie in the working tree: tracked and untracked, never ignored. A tracked
    file deleted from the working tree is not part of the mirror."""
    listed = _git(
        repo_root,
        "ls-files", "-z", "--cached", "--others", "--exclude-standard",
        "--", *DIST_PATHS,
    )
    files: List[str] = []
    for rel in sorted(path for path in listed.split("\0") if path and _is_dist_allowed(path)):
        if (repo_root / rel).is_file():
            files.append(rel)
    return files


def _group(rel: str) -> str:
    """The distribution path an entry ships under (``.agents/plugins`` for
    the marketplace manifest, ``scripts`` for a script, and so on)."""
    best = ""
    for entry in DIST_PATHS:
        if rel == entry or rel.startswith(entry + "/"):
            if len(entry) > len(best):
                best = entry
    return best or rel.split("/", 1)[0]


def _groups(files: List[str]) -> Dict[str, int]:
    groups: Dict[str, int] = {}
    for rel in files:
        key = _group(rel)
        groups[key] = groups.get(key, 0) + 1
    return groups


def build_mirror(repo_root: Path, scratch: Path, files: List[str]) -> int:
    """Copy the files into the scratch directory; a directory is created
    only to hold a file."""
    for rel in files:
        target = scratch / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo_root / rel, target)
    return len(files)


def commit_mirror(scratch: Path) -> str:
    """One clean commit, so the tests see a real repository."""
    _git(scratch, "init", "-q")
    _git(scratch, "add", "-A")
    _git(
        scratch,
        "-c", "user.name=dist-battery",
        "-c", "user.email=dist-battery@localhost",
        "commit", "-q", "-m", "distribution mirror",
    )
    return _git(scratch, "rev-parse", "--short", "HEAD").strip()


def run_battery(scratch: Path, workers: int, report: Path) -> int:
    """Run the battery inside the mirror; its output goes to the report."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    with open(report, "w", encoding="utf-8", errors="replace", newline="\n") as out:
        proc = subprocess.run(
            [sys.executable, "-B", RUNNER, "--workers", str(workers)],
            cwd=str(scratch),
            stdout=out,
            stderr=subprocess.STDOUT,
            env=env,
        )
    return proc.returncode


def _remove_tree(path: Path) -> None:
    """Remove the mirror. git stores its objects read-only, and a plain
    removal refuses such files on Windows, so every file is made writable
    first."""
    for root, _dirs, files in os.walk(path, topdown=False):
        for name in files:
            target = os.path.join(root, name)
            os.chmod(target, stat.S_IWRITE)
            os.unlink(target)
        for name in _dirs:
            os.rmdir(os.path.join(root, name))
    os.rmdir(path)


def _summary_lines(report: Path) -> List[str]:
    try:
        lines = report.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return [
        line.rstrip()
        for line in lines
        if line.startswith(SUMMARY_PREFIXES) or any(m in line for m in SUMMARY_MARKERS)
    ]


def _require_outside(inner: Path, path: Path, flag: str) -> None:
    """`path` is never written inside `inner`."""
    if path == inner or inner in path.parents:
        raise DistBatteryRefusal(
            str(path),
            f"{flag} lies inside {inner}",
            f"a path outside {inner}",
            str(path),
            f"pass {flag} a path outside the repository, and never inside the mirror",
        )


def _run(args: argparse.Namespace) -> int:
    repo_root = resolve_repo_root(args.repo_root)
    if repo_root is None:
        raise DistBatteryRefusal(
            ".git",
            "repository root not found",
            "a directory with a .git at or above the current directory",
            f"--repo-root={args.repo_root!r}" if args.repo_root else "no .git on the upward walk",
            "run inside the repository or pass --repo-root explicitly",
        )
    files = dist_files(repo_root)
    summary = "Distribution mirror: {} files ({})".format(
        len(files), ", ".join(f"{group}: {count}" for group, count in sorted(_groups(files).items()))
    )
    if args.dry_run:
        print(summary)
        return 0

    if args.scratch:
        scratch = Path(args.scratch).resolve()
        if scratch.exists() and (not scratch.is_dir() or any(scratch.iterdir())):
            raise DistBatteryRefusal(
                str(scratch),
                "--scratch exists and is not an empty directory",
                "a path that does not exist, or an empty directory",
                f"--scratch={args.scratch!r}",
                "remove the directory, choose another path, or drop --scratch",
            )
    else:
        scratch = Path(tempfile.mkdtemp(prefix="meta-project-dist-")).resolve()
    report = Path(args.report).resolve() if args.report else scratch.parent / f"{scratch.name}.log"
    _require_outside(repo_root, scratch, "--scratch")
    _require_outside(scratch, report, "--report")
    if RUNNER not in files:
        raise DistBatteryRefusal(
            RUNNER,
            f"the tree carries no {RUNNER}",
            f"a working tree with {RUNNER}",
            f"{len(files)} distribution files, none at {RUNNER}",
            "run inside the framework repository",
        )

    built = build_mirror(repo_root, scratch, files)
    commit = commit_mirror(scratch)
    print(summary)
    print(f"Mirror: {scratch} (commit {commit}, {built} files)")
    code = run_battery(scratch, args.workers, report)
    for line in _summary_lines(report):
        print(line)
    print(f"Battery exit code {code}; report: {report}")
    if code == 0 and not args.keep:
        try:
            _remove_tree(scratch)
        except OSError as exc:
            print(f"Mirror could not be removed ({exc}); remove it by hand: {scratch}")
        else:
            print("Mirror removed after a green run; pass --keep to keep it.")
    else:
        print("Mirror kept for inspection.")
    return code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Build the distribution mirror of the working tree in a scratch "
            "directory outside the repository and run the battery inside it."
        )
    )
    parser.add_argument("--repo-root", default=None, help="Repository root path")
    parser.add_argument(
        "--scratch",
        default=None,
        help="Directory for the mirror (must not exist or be empty); default: "
        "a new temporary directory outside the repository",
    )
    parser.add_argument(
        "--report",
        default=None,
        help="File for the battery output; default: <scratch>.log, next to the mirror",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help=f"Battery workers (default: {DEFAULT_WORKERS})",
    )
    parser.add_argument(
        "--keep", action="store_true", help="Keep the mirror after a green run too"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Print what the mirror would hold; create nothing"
    )
    return parser


def _print_refusal(
    file_ref: str, reason: str, expected: str, actual: str, next_step: str
) -> None:
    """A refusal on stderr in the plain style of ``sync_dist_branch``."""
    print(f"dist-battery: {REFUSED_CODE} {file_ref}: {reason}", file=sys.stderr)
    print(f"  expected: {expected}", file=sys.stderr)
    print(f"  actual:   {actual}", file=sys.stderr)
    print(f"  next:     {next_step}", file=sys.stderr)


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    args = build_parser().parse_args(argv)
    try:
        return _run(args)
    except DistBatteryRefusal as exc:
        _print_refusal(
            exc.file_ref, exc.reason, exc.expected, exc.actual, exc.next_step
        )
        return 2
    except OSError as exc:
        _print_refusal(
            ".",
            "the mirror could not be built or run",
            "writable scratch and report paths",
            f"{type(exc).__name__}: {exc}",
            "fix the paths named above and re-run",
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
