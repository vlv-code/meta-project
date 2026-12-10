"""Ledger stage 1, second half (Step 189): the distribution mirror made
reproducible, and the dogfood contracts sentinelled by a file.

Guardian F1 of Step 186 (2026-12-09): an acceptance copy of the tree built
by deleting files left empty ``.agents/skills`` and ``.agents/team``
directories behind. The mirror contracts ask "does the directory exist?"
before they run, so ten of them ran in that copy and failed on missing
files — failures the distribution itself never shows, because git carries no
empty directory.

Three parts:

* ``scripts/dist_battery.py`` — builds the mirror from the working tree
  restricted to the distribution paths of ``sync_dist_branch``, commits it
  in a scratch repository outside the real one and runs the battery there;
  only directories that hold a file are ever created. The real repository is
  read, never written.
* ``tests/_dogfood.py`` — the live self-installation is recognised by its
  registry file; a hygiene test keeps every test module from gating a
  contract on a directory under ``.agents``.
* ``sync_templates.sync_skill_mirroring`` — an empty mirror skeleton is no
  installation for ``--check``; ``--write`` still fills an existing empty
  directory.
"""

from __future__ import annotations

import ast
import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

try:  # the tool under test (RED until scripts/dist_battery.py exists)
    from scripts import dist_battery
except ImportError:
    dist_battery = None
try:  # the one dogfood sentinel of the test suite
    import tests._dogfood as _dogfood
except ImportError:
    _dogfood = None
from scripts import sync_templates  # noqa: E402

TESTS_DIR = REPO_ROOT / "tests"
REFUSED = "DIST_BATTERY_REFUSED"
REFUSAL_PREFIX = f"dist-battery: {REFUSED} "
# What a test asks of a directory to learn whether the installation is there
GATE_ATTRIBUTES = ("is_dir", "exists")

# Stands in for tests/run_parallel.py inside the fixture: records where it
# ran and with which arguments, prints one line and exits with the code the
# test asks for.
RUNNER_STUB = (
    "import os, sys\n"
    "with open('ran_here.txt', 'w', encoding='utf-8') as fh:\n"
    "    fh.write(os.getcwd() + '\\n' + ' '.join(sys.argv[1:]) + '\\n')\n"
    "print('stub runner output')\n"
    "sys.exit(int(os.environ.get('STUB_RC', '0')))\n"
)

# A repository shaped like the framework: distribution paths, the
# self-installation state that never ships, and working documents.
FIXTURE = {
    ".gitignore": "__pycache__/\n",
    "AGENTS.md": "# passport\n",
    "scripts/tool.py": "print('tool')\n",
    "skills/demo/SKILL.md": "# demo\n",
    "templates/t.md": "template\n",
    "tests/run_parallel.py": RUNNER_STUB,
    "tests/test_smoke.py": "import unittest\n",
    "docs/decisions_and_roadmap.md": "roadmap\n",
    "docs/superpowers/plans/p.md": "plan\n",
    "download/x.md": "download\n",
    ".agents/plugins/marketplace.json": "{}\n",
    ".agents/meta-project.json": "{}\n",
    ".agents/team/agent-dev-lead/profile.md": "# profile\n",
}
DIST_ONLY = ("scripts/tool.py", "skills/demo/SKILL.md", "templates/t.md")
NEVER_MIRRORED = (
    "docs/superpowers",
    "download",
    ".agents/meta-project.json",
    ".agents/team",
)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-c", "user.name=fixture", "-c", "user.email=fixture@localhost",
         "-c", "commit.gpgsign=false", *args],
        cwd=str(root), capture_output=True, text=True, encoding="utf-8",
    )


def _repo(root: Path) -> Path:
    for rel, text in FIXTURE.items():
        _write(root / rel, text)
    assert _git(root, "init", "-q").returncode == 0
    assert _git(root, "add", "-A").returncode == 0
    assert _git(root, "commit", "-q", "-m", "fixture").returncode == 0
    return root


def _snapshot(root: Path):
    """Every path of the working tree with its size, mtime and kind (``.git``
    is git's own state and is not part of the claim)."""
    items = []
    for path in sorted(root.rglob("*")):
        if ".git" in path.relative_to(root).parts:
            continue
        stat = path.stat()
        items.append(
            (path.relative_to(root).as_posix(), stat.st_size, stat.st_mtime_ns, path.is_dir())
        )
    return items


def _empty_directories(root: Path):
    """Directories of the mirror's tree that hold no file anywhere below
    (``.git`` is the scratch repository's own state, not the tree)."""
    return sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if ".git" not in path.relative_to(root).parts
            and path.is_dir()
            and not any(p.is_file() for p in path.rglob("*"))
        )


def _is_agents_part(expr: ast.expr) -> bool:
    """``".agents"`` or ``".agents/…"``: a path part of the self-installation."""
    return (
        isinstance(expr, ast.Constant)
        and isinstance(expr.value, str)
        and (expr.value == ".agents" or expr.value.startswith((".agents/", ".agents\\")))
    )


def _from_file(expr: ast.expr, roots: set) -> bool:
    """The value is a path derived from ``__file__``, or from such a name."""
    return any(
        isinstance(node, ast.Name) and (node.id == "__file__" or node.id in roots)
        for node in ast.walk(expr)
    )


def _under_agents(expr: ast.expr, roots: set, paths: set) -> bool:
    """The value is a path under ``.agents`` of the repository under test: a
    ``/`` chain with such a part, rooted at the repository (``REPO_ROOT`` and
    friends, never at a fixture's ``self.repo``), or a name bound to such a
    path."""
    if isinstance(expr, ast.Name):
        return expr.id in paths
    if not (isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Div)):
        return False
    parts = []
    node = expr
    while isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        parts.append(node.right)
        node = node.left
    rooted = node.id in roots if isinstance(node, ast.Name) else _from_file(node, roots)
    return rooted and any(
        _is_agents_part(part) or (isinstance(part, ast.Name) and part.id in paths)
        for part in (node, *parts)
    )


def _asks_directory(expr: ast.expr, roots: set, paths: set) -> bool:
    """The value answers whether a directory of the installation exists."""
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Not):
        return _asks_directory(expr.operand, roots, paths)
    if isinstance(expr, ast.BoolOp):
        return any(_asks_directory(value, roots, paths) for value in expr.values)
    if not (
        isinstance(expr, ast.Call)
        and isinstance(expr.func, ast.Attribute)
        and expr.func.attr in GATE_ATTRIBUTES
    ):
        return False
    return _under_agents(expr.func.value, roots, paths)


class TestDistBatteryTool(unittest.TestCase):
    """The tool builds the mirror a distribution checkout will have and runs
    the battery inside it."""

    def setUp(self) -> None:
        if dist_battery is None:
            self.fail("scripts/dist_battery.py does not exist")
        self.tmp = Path(tempfile.mkdtemp(prefix="dist-battery-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = _repo(self.tmp / "repo")
        self.scratch = self.tmp / "mirror"
        self.report = self.tmp / "mirror.log"

    def _main(self, *argv: str) -> tuple:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = dist_battery.main([*argv])
        return code, out.getvalue(), err.getvalue()

    def _run(self, *extra: str, rc_env: str = "0") -> tuple:
        with mock.patch.dict(os.environ, {"STUB_RC": rc_env}):
            return self._main(
                "--repo-root", str(self.repo), "--scratch", str(self.scratch),
                "--report", str(self.report), *extra,
            )

    def test_the_mirror_holds_the_distribution_and_nothing_else(self) -> None:
        code, out, err = self._run("--keep")

        self.assertEqual(code, 0, out + err)
        for rel in (*DIST_ONLY, "tests/run_parallel.py", "tests/test_smoke.py",
                    "docs/decisions_and_roadmap.md", ".agents/plugins/marketplace.json"):
            self.assertTrue((self.scratch / rel).is_file(), f"missing from the mirror: {rel}")
        for rel in NEVER_MIRRORED:
            self.assertFalse((self.scratch / rel).exists(), f"must not ship: {rel}")

    def test_no_empty_directory_is_ever_created(self) -> None:
        code, out, err = self._run("--keep")

        self.assertEqual(code, 0, out + err)
        self.assertEqual(_empty_directories(self.scratch), [])

    def test_the_working_tree_is_taken_as_it_lies(self) -> None:
        _write(self.repo / "scripts/tool.py", "print('edited, not committed')\n")
        _write(self.repo / "scripts/new.py", "print('untracked')\n")
        (self.repo / "templates/t.md").unlink()

        code, out, err = self._run("--keep")

        self.assertEqual(code, 0, out + err)
        self.assertEqual(
            (self.scratch / "scripts/tool.py").read_text(encoding="utf-8"),
            "print('edited, not committed')\n",
        )
        self.assertTrue((self.scratch / "scripts/new.py").is_file())
        self.assertFalse((self.scratch / "templates/t.md").exists())

    def test_ignored_files_stay_out(self) -> None:
        _write(self.repo / "scripts/__pycache__/tool.cpython-314.pyc", "x")

        code, out, err = self._run("--keep")

        self.assertEqual(code, 0, out + err)
        self.assertFalse((self.scratch / "scripts/__pycache__").exists())

    def test_the_mirror_is_one_clean_commit(self) -> None:
        code, out, err = self._run("--keep")

        self.assertEqual(code, 0, out + err)
        self.assertEqual(len(_git(self.scratch, "log", "--oneline").stdout.splitlines()), 1)
        self.assertEqual(_git(self.scratch, "diff", "--quiet", "HEAD").returncode, 0)
        tracked = set(_git(self.scratch, "ls-files").stdout.splitlines())
        self.assertTrue(set(DIST_ONLY) <= tracked)
        self.assertFalse(tracked & set(NEVER_MIRRORED), tracked & set(NEVER_MIRRORED))

    def test_the_repository_is_never_written(self) -> None:
        before = _snapshot(self.repo)
        status_before = _git(self.repo, "status", "--porcelain").stdout

        code, out, err = self._run()

        self.assertEqual(code, 0, out + err)
        self.assertEqual(_snapshot(self.repo), before)
        self.assertEqual(_git(self.repo, "status", "--porcelain").stdout, status_before)

    def test_the_battery_runs_inside_the_mirror_and_its_exit_code_is_passed_through(
        self,
    ) -> None:
        code, out, err = self._run(rc_env="3")

        self.assertEqual(code, 3, out + err)
        ran_here, argv = (
            self.scratch / "ran_here.txt"
        ).read_text(encoding="utf-8").split("\n", 1)
        self.assertEqual(ran_here, str(self.scratch.resolve()))
        self.assertEqual(argv.split(), ["--workers", str(dist_battery.DEFAULT_WORKERS)])

    def test_the_mirror_commit_needs_nothing_from_the_maintainer_s_git(self) -> None:
        hooks = self.tmp / "hooks"
        _write(hooks / "pre-commit", "#!/bin/sh\nexit 1\n")
        os.chmod(hooks / "pre-commit", 0o755)
        empty_global = self.tmp / "gitconfig"
        _write(empty_global, "")
        settings = {
            "GIT_CONFIG_GLOBAL": str(empty_global),
            "GIT_CONFIG_COUNT": "3",
            "GIT_CONFIG_KEY_0": "commit.gpgsign",
            "GIT_CONFIG_VALUE_0": "true",
            "GIT_CONFIG_KEY_1": "user.signingkey",
            "GIT_CONFIG_VALUE_1": "not-a-key",
            "GIT_CONFIG_KEY_2": "core.hooksPath",
            "GIT_CONFIG_VALUE_2": str(hooks),
        }

        with mock.patch.dict(os.environ, {**settings, "STUB_RC": "0"}):
            code, out, err = self._main(
                "--repo-root", str(self.repo), "--scratch", str(self.scratch),
                "--report", str(self.report), "--keep",
            )

        self.assertEqual(code, 0, out + err)
        author = _git(self.scratch, "log", "-1", "--format=%an <%ae>").stdout.strip()
        self.assertEqual(author, "dist-battery <dist-battery@localhost>")

    def test_the_report_lies_outside_the_mirror(self) -> None:
        code, out, err = self._run("--keep")

        self.assertEqual(code, 0, out + err)
        self.assertFalse(self.report.resolve().is_relative_to(self.scratch.resolve()))
        self.assertIn("stub runner output", self.report.read_text(encoding="utf-8"))

    def test_with_neither_scratch_nor_report_the_defaults_stay_outside(self) -> None:
        """The plain ``python scripts/dist_battery.py``: a temporary mirror
        and a report next to it, both outside the repository."""
        real_mkdtemp = tempfile.mkdtemp
        with mock.patch.object(
            tempfile,
            "mkdtemp",
            side_effect=lambda **kw: real_mkdtemp(prefix=kw["prefix"], dir=str(self.tmp)),
        ):
            code, out, err = self._main("--repo-root", str(self.repo))

        self.assertEqual(code, 0, out + err)
        report = Path(out.split("report: ", 1)[1].splitlines()[0])
        self.assertFalse(report.is_relative_to(self.repo))
        self.assertIn("stub runner output", report.read_text(encoding="utf-8"))
        self.assertEqual(
            [path.name for path in self.tmp.iterdir() if path.name.startswith("meta-project-") and path.is_dir()],
            [],
            "the green run removed the default mirror",
        )

    def test_a_failing_battery_keeps_the_mirror_and_a_green_one_removes_it(self) -> None:
        self.assertEqual(self._run(rc_env="1")[0], 1)
        self.assertTrue(self.scratch.is_dir(), "a failed run leaves the mirror for inspection")
        dist_battery._remove_tree(self.scratch)

        self.assertEqual(self._run()[0], 0)
        self.assertFalse(self.scratch.exists(), "a green run removes the mirror")

        self.assertEqual(self._run("--keep")[0], 0)
        self.assertTrue(self.scratch.is_dir(), "--keep leaves the mirror")

    def test_a_scratch_inside_the_repository_is_refused(self) -> None:
        before = _snapshot(self.repo)
        target = self.repo / "mirror"

        code, out, err = self._main(
            "--repo-root", str(self.repo), "--scratch", str(target),
            "--report", str(self.repo / "mirror.log"),
        )

        self.assertEqual(code, 2)
        self.assertIn(REFUSAL_PREFIX, err)
        self.assertFalse(target.exists())
        self.assertEqual(_snapshot(self.repo), before)

    def test_a_report_inside_the_mirror_is_refused(self) -> None:
        code, out, err = self._run_with_report(self.scratch / "battery.log")

        self.assertEqual(code, 2)
        self.assertIn(REFUSAL_PREFIX, err)
        self.assertFalse(self.scratch.exists())

    def test_a_scratch_that_exists_and_is_not_empty_is_refused(self) -> None:
        self.scratch.mkdir()
        _write(self.scratch / "leftover.txt", "x")
        before = _snapshot(self.scratch)

        code, out, err = self._run()

        self.assertEqual(code, 2)
        self.assertIn(REFUSAL_PREFIX, err)
        self.assertEqual(_snapshot(self.scratch), before)

    def test_dry_run_writes_nothing_and_names_the_groups(self) -> None:
        before = _snapshot(self.tmp)

        code, out, err = self._run("--dry-run")

        self.assertEqual(code, 0, out + err)
        self.assertFalse(self.scratch.exists())
        self.assertFalse(self.report.exists())
        self.assertEqual(_snapshot(self.tmp), before)
        self.assertIn("scripts: 1", out)
        self.assertIn("skills: 1", out)
        self.assertIn(".agents/plugins: 1", out)
        self.assertNotIn("superpowers", out)
        self.assertNotIn("download", out)

    def test_a_tree_without_the_runner_is_refused(self) -> None:
        (self.repo / "tests/run_parallel.py").unlink()

        code, out, err = self._run()

        self.assertEqual(code, 2)
        self.assertIn(REFUSAL_PREFIX, err)
        self.assertFalse(self.scratch.exists())

    def _run_with_report(self, report: Path) -> tuple:
        return self._main(
            "--repo-root", str(self.repo), "--scratch", str(self.scratch),
            "--report", str(report),
        )


class TestDistBatteryOnTheRealRepository(unittest.TestCase):
    def setUp(self) -> None:
        if dist_battery is None:
            self.fail("scripts/dist_battery.py does not exist")
        if not (REPO_ROOT / ".git").exists():
            # A plain export (git archive) carries no file list to read.
            self.skipTest("the tree under test is not a git repository")

    def test_dry_run_reads_the_repository_and_writes_nothing(self) -> None:
        out, err = io.StringIO(), io.StringIO()

        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = dist_battery.main(["--repo-root", str(REPO_ROOT), "--dry-run"])

        self.assertEqual(code, 0, err.getvalue())
        for group in ("scripts:", "skills:", "templates:", "tests:", "hooks:", ".agents/plugins: 1"):
            self.assertIn(group, out.getvalue())
        self.assertNotIn("superpowers", out.getvalue())
        self.assertNotIn("download", out.getvalue())


class TestDogfoodSentinel(unittest.TestCase):
    """The live self-installation is recognised by its registry file."""

    def setUp(self) -> None:
        if _dogfood is None:
            self.fail("tests/_dogfood.py does not exist")

    def test_an_empty_directory_skeleton_is_no_installation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / ".agents" / "skills" / "demo").mkdir(parents=True)
            (root / ".agents" / "team" / "agent-dev-lead").mkdir(parents=True)

            self.assertFalse(_dogfood.has_registry(root))

            _write(root / ".agents" / "meta-project.json", "{}\n")
            self.assertTrue(_dogfood.has_registry(root))

    def test_the_helper_answers_for_the_repository_under_test(self) -> None:
        self.assertEqual(
            _dogfood.is_dogfood(),
            (REPO_ROOT / ".agents" / "meta-project.json").is_file(),
        )

    @staticmethod
    def _directory_gates(sources=None):
        """``file:line`` of every condition (``if``, ternary, ``while``,
        ``assert``, comprehension filter, ``skipIf``/``skipUnless`` argument)
        that asks whether a directory of the live installation exists: the
        ``is_dir``/``exists`` call on a path under ``.agents`` of the
        repository under test, or a name bound to such an answer in an
        enclosing scope. ``sources`` are ``(file name, text)`` pairs; by
        default: the test modules."""
        offenders = set()
        pairs = sources if sources is not None else (
            (path.name, path.read_text(encoding="utf-8"))
            for path in sorted(TESTS_DIR.glob("test_*.py"))
        )
        scopes = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
        for name, source in pairs:
            tree = ast.parse(source, filename=name)
            parents = {
                child: parent
                for parent in ast.walk(tree)
                for child in ast.iter_child_nodes(parent)
            }
            conditions = []
            assignments = []  # (value, names it binds, scope that encloses it)
            for node in ast.walk(tree):
                if isinstance(node, (ast.If, ast.IfExp, ast.While, ast.Assert)):
                    conditions.append((node, node.test))
                elif isinstance(node, ast.comprehension):
                    conditions.extend((node, condition) for condition in node.ifs)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    conditions.extend(
                        (decorator, decorator.args[0])
                        for decorator in node.decorator_list
                        if isinstance(decorator, ast.Call) and decorator.args
                    )
                if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    scope = parents.get(node)
                    while scope is not None and not isinstance(scope, scopes):
                        scope = parents.get(scope)
                    assignments.append(
                        (node.value, {t.id for t in targets if isinstance(t, ast.Name)}, scope)
                    )
            by_scope: dict = {}
            for value, bound_names, scope in assignments:
                by_scope.setdefault(scope, []).append((value, bound_names))
            # The repository under test: module-level names of paths derived
            # from __file__. Then the paths under .agents of that repository,
            # and the names bound to them (``sub = team_dir / "profile.md"``).
            roots: set = set()
            path_values: set = set()
            path_names: set = set()
            grown = True
            while grown:
                grown = False
                for value, bound_names, scope in assignments:
                    if (
                        isinstance(scope, (ast.Module, ast.ClassDef))
                        and not roots >= bound_names
                        and _from_file(value, roots)
                    ):
                        roots |= bound_names
                        grown = True
                    if id(value) not in path_values and _under_agents(value, roots, path_names):
                        path_values.add(id(value))
                        path_names |= bound_names
                        grown = True

            def bound(holder, is_one):
                """Names bound, in a scope enclosing ``holder``, to a value
                that ``is_one`` accepts."""
                found = set()
                scope = holder
                while scope is not None:
                    found |= {
                        bound_name
                        for value, names in by_scope.get(scope, ())
                        if is_one(value)
                        for bound_name in names
                    }
                    scope = parents.get(scope)
                return found

            for holder, test in conditions:
                paths = bound(holder, lambda value: id(value) in path_values)
                answers = bound(holder, lambda value: _asks_directory(value, roots, path_names))
                for node in ast.walk(test):
                    if isinstance(node, ast.Name) and node.id in answers:
                        offenders.add(f"{name}:{node.lineno}")
                    if (
                        isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr in GATE_ATTRIBUTES
                        and _under_agents(node.func.value, roots, paths)
                    ):
                        offenders.add(f"{name}:{node.lineno}")
        return sorted(offenders)

    def test_no_test_gates_a_contract_on_a_directory_under_agents(self) -> None:
        # A copy of the tree made by deleting files keeps the directories:
        # a directory sentinel switches the mirror contracts on in such a
        # copy, and they fail on files the distribution never carries.
        self.assertEqual(
            self._directory_gates(), [],
            "a directory under .agents is no installation: gate the contract "
            "on a file (tests/_dogfood.py) instead",
        )

    def test_the_gate_detector_sees_every_shape_of_a_directory_sentinel(self) -> None:
        samples = {
            "test_direct.py": (
                "REPO_ROOT = Path(__file__).resolve().parent.parent\n"
                "def test_x(self):\n"
                "    if (REPO_ROOT / '.agents/skills').is_dir():\n"
                "        self.skipTest('mirror')\n"
                "    if (REPO_ROOT / '.agents/team').exists():\n"
                "        self.skipTest('team')\n"
            ),
            "test_bound_name.py": (
                "REPO_ROOT = Path(__file__).resolve().parent.parent\n"
                "TEAM = REPO_ROOT / '.agents/team'\n"
                "PROMPTS = TEAM / 'prompts'\n"
                "def setUp(self):\n"
                "    if not TEAM.is_dir():\n"
                "        self.skipTest('no team')\n"
                "    if PROMPTS.is_dir():\n"
                "        return None\n"
                "    deployed = not (REPO_ROOT / '.agents/skills').is_dir()\n"
                "    if deployed:\n"
                "        return None\n"
                "    mixed = self.verbose and (REPO_ROOT / '.agents/team').exists()\n"
                "    if mixed:\n"
                "        return None\n"
            ),
            "test_expression.py": (
                "REPO_ROOT = Path(__file__).resolve().parent.parent\n"
                "def test_x(self):\n"
                "    mode = 'mirror' if (REPO_ROOT / '.agents/skills').is_dir() else 'dist'\n"
                "    names = [p.name for p in ROOT.iterdir()\n"
                "             if (REPO_ROOT / '.agents/skills').is_dir()]\n"
                "    return mode, names\n"
            ),
            "test_decorator.py": (
                "REPO_ROOT = Path(__file__).resolve().parent.parent\n"
                "@unittest.skipIf(not (REPO_ROOT / '.agents/skills').is_dir(), 'mirror')\n"
                "def test_x(self):\n"
                "    return None\n"
            ),
        }

        self.assertEqual(
            self._directory_gates(samples.items()),
            [
                "test_bound_name.py:10",
                "test_bound_name.py:13",
                "test_bound_name.py:5",
                "test_bound_name.py:7",
                "test_decorator.py:2",
                "test_direct.py:3",
                "test_direct.py:5",
                "test_expression.py:3",
                "test_expression.py:5",
            ],
        )

    def test_the_gate_detector_leaves_file_sentinels_and_other_paths_alone(self) -> None:
        samples = {
            "test_file.py": (
                "REPO_ROOT = Path(__file__).resolve().parent.parent\n"
                "def test_x(self):\n"
                "    if (REPO_ROOT / '.agents/meta-project.json').is_file():\n"
                "        return\n"
                "    live = (REPO_ROOT / '.agents/meta-project.json').is_file()\n"
                "    if not live:\n"
                "        self.skipTest('no installation')\n"
                "    res = run(['.agents/skills'])\n"
                "    if res is None:\n"
                "        return\n"
                "    build = REPO_ROOT / 'build'\n"
                "    if build.is_dir():\n"
                "        return\n"
                "    folder = self.repo / '.agents' / 'reports'\n"
                "    return sorted(folder.glob('*.json')) if folder.is_dir() else []\n"
            ),
            # The same name, an installation path in one test and a fixture
            # path in another: only the enclosing scope decides.
            "test_scopes.py": (
                "REPO_ROOT = Path(__file__).resolve().parent.parent\n"
                "def test_live(self):\n"
                "    target = REPO_ROOT / '.agents/skills'\n"
                "    return target\n"
                "def test_fixture(self):\n"
                "    target = self.repo / '.agents/skills'\n"
                "    return sorted(target.glob('*')) if target.is_dir() else []\n"
            ),
        }

        self.assertEqual(self._directory_gates(samples.items()), [])


class TestMirrorCheckIgnoresAnEmptySkeleton(unittest.TestCase):
    """``sync_templates --check`` over a mirror directory that holds no
    skill: no installation, no drift. ``--write`` still fills it."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mirror-skeleton-")).resolve()
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        _write(self.tmp / "skills/demo/SKILL.md", "# demo\n")
        # The skeleton an acceptance copy leaves behind: skill directories,
        # no file in them.
        (self.tmp / ".agents/skills/demo/references").mkdir(parents=True)

    def test_check_reports_no_drift_over_the_skeleton(self) -> None:
        self.assertEqual(sync_templates.sync_skill_mirroring(self.tmp), (True, []))

    def test_write_still_fills_an_existing_empty_mirror_directory(self) -> None:
        in_sync, drift = sync_templates.sync_skill_mirroring(self.tmp, write=True)

        self.assertFalse(in_sync, "the write reports the drift it repaired")
        self.assertEqual(
            (self.tmp / ".agents/skills/demo/SKILL.md").read_bytes(),
            b"# demo\n",
        )
        self.assertEqual(sync_templates.sync_skill_mirroring(self.tmp), (True, []))

    def test_check_still_reports_a_missing_mirror_in_a_deployed_installation(self) -> None:
        _write(self.tmp / "skills/other/SKILL.md", "# other\n")
        _write(self.tmp / ".agents/skills/other/SKILL.md", "# other\n")

        in_sync, drift = sync_templates.sync_skill_mirroring(self.tmp)

        self.assertFalse(in_sync)
        self.assertTrue(
            any(str(Path(".agents/skills/demo/SKILL.md")) in message for message in drift),
            drift,
        )


if __name__ == "__main__":
    unittest.main()
