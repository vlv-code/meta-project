#!/usr/bin/env python3
"""Canonical domain tests for release manifests, plugin manifests, and skill packaging.
Consolidated from test_dwave_k.py, test_pwave_p.py, and test_pwave_f.py.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys
import unittest
from typing import Optional, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
ROOT_DIR = REPO_ROOT
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests import _layer_graph  # noqa: E402  (the shared W11 resolution helper, A57)

MANIFEST_PATH = REPO_ROOT / "templates" / "release_manifest.json"
RELEASE_MANIFEST = MANIFEST_PATH
CLAUDE_PLUGIN_MANIFEST = REPO_ROOT / ".claude-plugin" / "plugin.json"
MARKETPLACE_MANIFEST = REPO_ROOT / ".claude-plugin" / "marketplace.json"
AGENT_PLUGIN_MANIFEST = REPO_ROOT / "plugin.json"
CODEX_MARKETPLACE_MANIFEST = REPO_ROOT / ".agents" / "plugins" / "marketplace.json"
CURSOR_PLUGIN_MANIFEST = REPO_ROOT / ".cursor-plugin" / "plugin.json"
CURSOR_MARKETPLACE_MANIFEST = REPO_ROOT / ".cursor-plugin" / "marketplace.json"
GEMINI_EXTENSION_MANIFEST = REPO_ROOT / "gemini-extension.json"
ZCODE_PLUGIN_MANIFEST = REPO_ROOT / ".zcode-plugin" / "plugin.json"
UPDATER_PATH = "scripts/update_meta_project.py"
SKILLS_DIR = ROOT_DIR / "skills"
EXPECTED_SKILL_COUNT = 12  # + relay-handoff (Wave R) and relaunch-team (Wave S S6), optional skills
WAVE_P_SKILLS = (
    "decommission-meta-project",
    "ground-meta-project",
    "init-meta-project",
    "manage-meta-project",
    "record-observation",
    "scan-meta-project",
    "sync-architecture",
    "tune-meta-project",
    "update-meta-project",
)
EXPECTED_LICENSE = "MIT"
EXPECTED_COMPAT_SUBSTR = "Python 3.10+"

# Scripts mirrored to the dist branch but deliberately NOT declared as update
# components: upstream maintainer automation with no role in a downstream
# repository. An entry must exist in scripts/ and stay out of the manifest, or
# TestScriptInventoryLock fails (Step 146, 2026-12-07).
DIST_ONLY_SCRIPTS = frozenset({"scripts/sync_dist_branch.py", "scripts/dist_battery.py", "scripts/matrix_assemble.py"})

_SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
)

AGENT_PLUGINS_SCHEMA_URL = (
    "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
)
AGENT_PLUGINS_ALLOWED_KEYS = {
    "$schema",
    "name",
    "version",
    "description",
    "author",
    "homepage",
    "repository",
    "license",
    "keywords",
    "extensions",
}
AGENT_PLUGINS_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{0,63}$")
CLAUDE_PLUGIN_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def _component_paths(components):
    """Paths as the engine sees them."""
    return [str(c.get("path", "")) for c in components if str(c.get("path", ""))]


def recursive_tree_scripts(repo_root: Path) -> "list[str]":
    """Every .py file under ``scripts/`` AND the root ``adapters/`` at ANY
    depth, posix-relative to the repo root (A57 audit §3: the
    non-recursive ``glob("*.py")`` missed a nested ``scripts/_adapters/
    harness.py`` — skipped while undeclared, misreported as MISSING once
    declared; the W15 P2-1 promotion moved the adapter domain to the root
    ``adapters/`` — the walk covers it there, a missing directory scans
    as empty). ``__pycache__`` is never source. The fate of a future
    ``__init__.py``: treated like any other .py — a manifest component
    (kind script) or an explicit DIST_ONLY_SCRIPTS entry; the lock admits
    no silent third state."""
    found: "list[str]" = []
    for directory in (repo_root / "scripts", repo_root / "adapters"):
        if not directory.is_dir():
            continue
        found.extend(
            path.relative_to(repo_root).as_posix()
            for path in directory.rglob("*.py")
            if "__pycache__" not in path.parts
        )
    return sorted(found)


def _script_inventory_delta(components, tree_scripts, dist_only=frozenset()):
    """Compare the manifest's script components under the LOCKED ROOTS
    (``scripts/`` and the root ``adapters/`` — the W15 P2-1 promotion) with
    the tree.

    Returns ``(undeclared, declared_missing, wrong_kind)``: tree scripts that
    are neither declared nor listed in ``dist_only``; declared scripts absent
    from the tree; ``.py`` paths under the locked roots declared with a kind
    other than ``script``. Paths outside the locked roots and non-Python
    resources under them are none of this lock's business.
    """
    by_path = {str(c.get("path", "")): c for c in components}
    under_scripts = {
        p for p in by_path if p.startswith(("scripts/", "adapters/"))
    }
    declared = {
        p for p in under_scripts if by_path[p].get("kind") == "script"
    }
    # Any component entry counts as "declared": a mislabelled one is reported
    # once, as wrong_kind.
    undeclared = sorted(set(tree_scripts) - under_scripts - set(dist_only))
    declared_missing = sorted(declared - set(tree_scripts))
    wrong_kind = sorted(
        p for p in under_scripts if p.endswith(".py") and p not in declared
    )
    return undeclared, declared_missing, wrong_kind


def _load_json(path: Path) -> object:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


class CanonicalManifestContract(unittest.TestCase):
    """Contract on the CANONICAL templates/release_manifest.json."""

    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        cls.components = cls.manifest.get("components") or []
        cls.paths = _component_paths(cls.components)

    def test_every_component_is_file_kind(self):
        """No directory-kind entries remain (D4): no trailing slash, and
        each path resolves to an actual file in the repo tree."""
        dir_kind = [p for p in self.paths if p.endswith("/")]
        self.assertEqual(
            dir_kind, [], f"directory-kind components remain in manifest: {dir_kind}"
        )

    def test_updater_is_registered_component(self):
        """D5: the update engine ships as a manifest component."""
        self.assertIn(
            UPDATER_PATH,
            self.paths,
            f"{UPDATER_PATH} missing from canonical manifest components",
        )

    def test_framework_version_is_semver(self):
        version = str(self.manifest.get("framework_version", ""))
        self.assertIsNotNone(
            _SEMVER_RE.match(version),
            f"framework_version {version!r} does not parse as semver 2.0.0",
        )

    def test_all_component_paths_exist_in_repo_tree(self):
        missing = [p for p in self.paths if not (REPO_ROOT / p).is_file()]
        self.assertEqual(
            missing, [], f"manifest component paths absent from repo tree: {missing}"
        )


class TestScriptInventoryLock(unittest.TestCase):
    """Release manifest vs ``scripts/``: no script may reach the tree undeclared.

    The updater arrived without a manifest entry (D5) and so did
    ``scripts/sync_dist_branch.py`` (audit 2026-12-07): nothing tied the
    manifest's script set to the directory. The lock admits one kind of
    exception only, an explicit ``DIST_ONLY_SCRIPTS`` entry.
    """

    @classmethod
    def setUpClass(cls):
        cls.components = (
            json.loads(MANIFEST_PATH.read_text(encoding="utf-8")).get("components") or []
        )
        cls.tree_scripts = recursive_tree_scripts(REPO_ROOT)

    def _declared_scripts(self):
        by_path = {str(c.get("path", "")): c for c in self.components}
        return {
            path
            for path in by_path
            if path.startswith(("scripts/", "adapters/"))
            and by_path[path].get("kind") == "script"
        }

    # -- live contract --------------------------------------------------------

    def test_no_script_reaches_the_tree_undeclared(self):
        undeclared, declared_missing, wrong_kind = _script_inventory_delta(
            self.components, self.tree_scripts, DIST_ONLY_SCRIPTS
        )
        self.assertEqual(
            undeclared,
            [],
            "scripts/ files are neither manifest components nor DIST_ONLY_SCRIPTS "
            f"(declare them or record the exception): {undeclared}",
        )
        self.assertEqual(
            declared_missing, [], f"manifest scripts absent from the tree: {declared_missing}"
        )
        self.assertEqual(
            wrong_kind, [], f".py components under scripts/ not declared as scripts: {wrong_kind}"
        )

    def test_dist_only_scripts_are_exactly_the_undeclared_tree_files(self):
        """The exception list may not go stale in either direction."""
        for path in sorted(DIST_ONLY_SCRIPTS):
            with self.subTest(path=path):
                self.assertIn(
                    path,
                    self.tree_scripts,
                    "dist-only script no longer exists in scripts/: drop the entry",
                )
                self.assertNotIn(
                    path,
                    self._declared_scripts(),
                    "dist-only script is declared in the manifest: drop the entry",
                )
        undeclared_without_exception, _, _ = _script_inventory_delta(
            self.components, self.tree_scripts
        )
        self.assertEqual(
            sorted(DIST_ONLY_SCRIPTS),
            undeclared_without_exception,
            "DIST_ONLY_SCRIPTS must list exactly the tree scripts the manifest leaves out",
        )

    # -- the comparison itself (synthetic inputs) -----------------------------

    def test_detector_reports_a_tree_script_missing_from_the_manifest(self):
        delta = _script_inventory_delta(
            [{"path": "scripts/a.py", "kind": "script"}],
            ["scripts/a.py", "scripts/b.py"],
        )
        self.assertEqual(delta, (["scripts/b.py"], [], []))

    def test_detector_reports_a_declared_script_absent_from_the_tree(self):
        components = [
            {"path": "scripts/a.py", "kind": "script"},
            {"path": "scripts/b.py", "kind": "script"},
        ]
        delta = _script_inventory_delta(components, ["scripts/a.py"])
        self.assertEqual(delta, ([], ["scripts/b.py"], []))

    def test_detector_reports_a_script_declared_with_the_wrong_kind(self):
        delta = _script_inventory_delta(
            [{"path": "scripts/a.py", "kind": "resource"}], ["scripts/a.py"]
        )
        self.assertEqual(delta, ([], [], ["scripts/a.py"]))

    def test_the_inventory_walks_nested_directories(self):
        """Audit §3 (line 50): the inventory used the non-recursive
        glob("*.py") — a nested scripts/_adapters/harness.py was skipped
        while undeclared, and misreported as MISSING once declared. The
        builder walks recursively; __pycache__ is never source; the W15
        P2-1 promotion added the root ``adapters/`` to the walk."""
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts" / "_adapters").mkdir(parents=True)
            (root / "scripts" / "__pycache__").mkdir()
            (root / "scripts" / "a.py").write_text("")
            (root / "scripts" / "_adapters" / "harness.py").write_text("")
            (root / "scripts" / "__pycache__" / "stray.py").write_text("")
            (root / "adapters").mkdir()
            (root / "adapters" / "relay.py").write_text("")
            self.assertEqual(
                [
                    "adapters/relay.py",
                    "scripts/_adapters/harness.py",
                    "scripts/a.py",
                ],
                recursive_tree_scripts(root),
            )

    def test_the_three_nested_states(self):
        """Audit line 52: «файл есть, декларации нет» / «заявлен и
        существует» / «заявлен и отсутствует» — the delta sees all three
        at nested depth (the pure comparison; the builder feeds it the
        recursive walk)."""
        nested = {"path": "scripts/_adapters/harness.py", "kind": "script"}
        declared = [{"path": "scripts/a.py", "kind": "script"}, nested]
        delta = _script_inventory_delta(
            declared, ["scripts/a.py", "scripts/_adapters/harness.py"]
        )
        self.assertEqual(delta, ([], [], []))
        delta = _script_inventory_delta(
            [{"path": "scripts/a.py", "kind": "script"}],
            ["scripts/a.py", "scripts/_adapters/harness.py"],
        )
        self.assertEqual(delta, (["scripts/_adapters/harness.py"], [], []))
        delta = _script_inventory_delta(declared, ["scripts/a.py"])
        self.assertEqual(delta, ([], ["scripts/_adapters/harness.py"], []))

    def test_detector_exempts_only_the_listed_dist_only_script(self):
        components = [{"path": "scripts/a.py", "kind": "script"}]
        delta = _script_inventory_delta(
            components,
            ["scripts/a.py", "scripts/b.py", "scripts/c.py"],
            {"scripts/b.py"},
        )
        self.assertEqual(delta, (["scripts/c.py"], [], []))

    def test_detector_ignores_paths_outside_scripts_and_non_python_resources(self):
        components = [
            {"path": "hooks/dispatch.py", "kind": "script"},
            {"path": "scripts/README.md", "kind": "resource"},
            {"path": "templates/AGENTS.md", "kind": "template"},
        ]
        delta = _script_inventory_delta(components, [])
        self.assertEqual(delta, ([], [], []))

    def test_detector_reports_sorted_lists(self):
        components = [
            {"path": "scripts/z.py", "kind": "resource"},
            {"path": "scripts/a.py", "kind": "resource"},
        ]
        undeclared, _, wrong_kind = _script_inventory_delta(
            components, ["scripts/m.py", "scripts/b.py"]
        )
        self.assertEqual(undeclared, ["scripts/b.py", "scripts/m.py"])
        self.assertEqual(wrong_kind, ["scripts/a.py", "scripts/z.py"])

class WavePManifestTestBase(unittest.TestCase):
    """Shared skip-guarded manifest loading for Wave P contract tests."""

    def _load(self, path: Path):
        if not path.is_file():
            self.skipTest(f"manifest not created yet: {path.relative_to(REPO_ROOT)}")
        return _load_json(path)


class TestFrameworkVersionLock(WavePManifestTestBase):
    """Version lock: both plugin manifests track framework_version."""

    def _framework_version(self) -> str:
        return _load_json(RELEASE_MANIFEST)["framework_version"]

    def test_claude_plugin_manifest_version_is_locked(self):
        framework_version = self._framework_version()
        manifest = self._load(CLAUDE_PLUGIN_MANIFEST)
        self.assertEqual(
            manifest.get("version"),
            framework_version,
            ".claude-plugin/plugin.json 'version' must equal "
            "templates/release_manifest.json 'framework_version'",
        )

    def test_agent_plugin_manifest_version_is_locked(self):
        framework_version = self._framework_version()
        manifest = self._load(AGENT_PLUGIN_MANIFEST)
        self.assertEqual(
            manifest.get("version"),
            framework_version,
            "root plugin.json 'version' must equal "
            "templates/release_manifest.json 'framework_version'",
        )


class TestZCodePluginManifest(unittest.TestCase):
    """A72 wave-1: the ZCode marketplace manifest (.zcode-plugin/plugin.json).

    Schema source (cited, not guessed): the official ZCode plugin spec
    (the plugin-creator skill's references/plugin-json-spec.md — the manifest
    is {name, version, description, author:{name}} plus the OPTIONAL component
    pointers {skills, commands, hooks, mcpServers}, "only declare real
    resources") and the locally installed official examples (plugin-creator +
    android-emulator, which carry `license`). The localization field
    `description_i18n` belongs to the marketplace CATALOG ENTRY (the official
    zcode-plugins-official/marketplace.json carries it on all 74 entries; the
    spec's marketplace example shows it there) — NOT to the plugin manifest.
    Not skip-guarded: the contract is RED until the manifest exists.
    """

    REQUIRED_FIELDS = ("name", "version", "description", "author", "license", "skills")

    def _framework_version(self) -> str:
        return _load_json(RELEASE_MANIFEST)["framework_version"]

    def _manifest(self) -> dict:
        self.assertTrue(
            ZCODE_PLUGIN_MANIFEST.is_file(),
            ".zcode-plugin/plugin.json must exist (the ZCode marketplace manifest)",
        )
        return json.loads(ZCODE_PLUGIN_MANIFEST.read_text(encoding="utf-8"))

    def _assert_schema(self, manifest: dict) -> None:
        for field in self.REQUIRED_FIELDS:
            self.assertIn(field, manifest, f"the ZCode manifest is missing the required field {field!r}")
        author = manifest.get("author")
        self.assertIsInstance(author, dict, "author must be an object")
        self.assertTrue(author.get("name"), "author.name is required")
        self.assertTrue(manifest.get("description"), "description is required")
        self.assertEqual(
            manifest.get("skills"), "skills",
            "the skills pointer must name the repository skills directory",
        )
        self.assertNotIn(
            "description_i18n", manifest,
            "description_i18n belongs to the marketplace catalog ENTRY, not the plugin manifest",
        )

    def _assert_version_locked(self, manifest: dict, framework_version: str) -> None:
        self.assertEqual(
            manifest.get("version"), framework_version,
            ".zcode-plugin/plugin.json 'version' must equal "
            "templates/release_manifest.json 'framework_version' (the bump coupling)",
        )

    def test_the_manifest_exists_and_is_valid_json(self):
        self.assertIsInstance(self._manifest(), dict)

    def test_the_required_fields_match_the_upstream_schema(self):
        manifest = self._manifest()
        self.assertEqual(manifest.get("name"), "meta-project")
        self.assertEqual(manifest.get("author", {}).get("name"), "vlv-code")
        self.assertEqual(manifest.get("license"), "MIT")
        self._assert_schema(manifest)

    def test_the_version_is_locked_to_framework_version(self):
        self._assert_version_locked(self._manifest(), self._framework_version())

    def test_the_skills_pointer_resolves_to_a_real_directory(self):
        manifest = self._manifest()
        skills_rel = manifest.get("skills")
        self.assertIsInstance(skills_rel, str)
        self.assertTrue(
            (REPO_ROOT / skills_rel).is_dir(),
            "the manifest declares only real resources: the skills pointer must resolve to a directory",
        )

    # ---- adversarial (the packet: malformed JSON, version drift, missing description_i18n) ----
    def test_malformed_json_is_rejected(self):
        with self.assertRaises(json.JSONDecodeError):
            json.loads("{ this is not valid json")

    def test_a_drifted_version_fails_the_lock(self):
        with self.assertRaises(AssertionError):
            self._assert_version_locked({"version": "9.9.9"}, self._framework_version())

    def test_a_manifest_missing_required_fields_fails_the_schema(self):
        with self.assertRaises(AssertionError):
            self._assert_schema({"name": "meta-project"})

    def test_description_i18n_in_the_manifest_fails_the_schema(self):
        # the boundary case: description_i18n belongs to the marketplace entry;
        # a manifest carrying it deviates from the upstream schema.
        with self.assertRaises(AssertionError):
            self._assert_schema({
                "name": "meta-project", "version": "1.0.5", "description": "x",
                "author": {"name": "vlv-code"}, "license": "MIT", "skills": "skills",
                "description_i18n": {"zh-CN": "описание"},
            })


class TestAgentPluginsContract(WavePManifestTestBase):
    """Agent Plugins 1.0.0 contract for the root plugin.json."""

    def _manifest(self) -> dict:
        manifest = self._load(AGENT_PLUGIN_MANIFEST)
        self.assertIsInstance(manifest, dict, "root plugin.json must be a JSON object")
        return manifest

    def test_schema_is_pinned_to_100(self):
        manifest = self._manifest()
        self.assertEqual(manifest.get("$schema"), AGENT_PLUGINS_SCHEMA_URL)

    def test_name_required_and_matches_pattern(self):
        manifest = self._manifest()
        name = manifest.get("name")
        self.assertIsInstance(name, str, "'name' is required and must be a string")
        self.assertRegex(name, AGENT_PLUGINS_NAME_RE)

    def test_top_level_keys_are_closed(self):
        manifest = self._manifest()
        unexpected = sorted(set(manifest) - AGENT_PLUGINS_ALLOWED_KEYS)
        self.assertEqual(
            unexpected,
            [],
            f"root plugin.json top-level keys are closed to "
            f"{sorted(AGENT_PLUGINS_ALLOWED_KEYS)}; found extra: {unexpected}",
        )


class TestClaudePluginContract(WavePManifestTestBase):
    """Claude plugin manifest contract for .claude-plugin/plugin.json."""

    def _manifest(self) -> dict:
        manifest = self._load(CLAUDE_PLUGIN_MANIFEST)
        self.assertIsInstance(
            manifest, dict, ".claude-plugin/plugin.json must be a JSON object"
        )
        return manifest

    def test_name_required_kebab_case(self):
        manifest = self._manifest()
        name = manifest.get("name")
        self.assertIsInstance(name, str, "'name' is required and must be a string")
        self.assertRegex(name, CLAUDE_PLUGIN_NAME_RE)

    def test_author_name_required(self):
        manifest = self._manifest()
        author = manifest.get("author")
        self.assertIsInstance(author, dict, "'author' is required and must be an object")
        self.assertIsInstance(
            author.get("name"), str, "'author.name' is required and must be a string"
        )
        self.assertTrue(author["name"].strip(), "'author.name' must be non-empty")

    def test_recommended_fields_present(self):
        manifest = self._manifest()
        for field in ("version", "homepage", "repository", "license"):
            self.assertIn(field, manifest, f"'{field}' must be present")


class TestMarketplaceContract(WavePManifestTestBase):
    """Marketplace manifest contract for .claude-plugin/marketplace.json."""

    def _manifest(self) -> dict:
        manifest = self._load(MARKETPLACE_MANIFEST)
        self.assertIsInstance(
            manifest, dict, ".claude-plugin/marketplace.json must be a JSON object"
        )
        return manifest

    def test_marketplace_name_required(self):
        manifest = self._manifest()
        name = manifest.get("name")
        self.assertIsInstance(name, str, "'name' is required and must be a string")
        self.assertTrue(name.strip(), "'name' must be non-empty")

    def test_owner_name_required(self):
        manifest = self._manifest()
        owner = manifest.get("owner")
        self.assertIsInstance(owner, dict, "'owner' is required and must be an object")
        self.assertIsInstance(
            owner.get("name"), str, "'owner.name' is required and must be a string"
        )
        self.assertTrue(owner["name"].strip(), "'owner.name' must be non-empty")

    def test_plugins_list_entries_have_name_and_source(self):
        manifest = self._manifest()
        plugins = manifest.get("plugins")
        self.assertIsInstance(plugins, list, "'plugins' is required and must be a list")
        self.assertTrue(plugins, "'plugins' must register at least one plugin")
        for index, entry in enumerate(plugins):
            with self.subTest(index=index):
                self.assertIsInstance(entry, dict, "each plugins[] entry must be an object")
                self.assertIsInstance(entry.get("name"), str, "entry 'name' required")
                self.assertIsInstance(entry.get("source"), str, "entry 'source' required")
                self.assertTrue(entry["source"], "entry 'source' must be non-empty")

def read_frontmatter(text: str):
    """Return the raw frontmatter block (between the opening and closing
    --- delimiter lines), or None if absent/malformed."""
    match = re.match(r"^---[ \t]*\n(.*?)\n---[ \t]*\n", text, re.DOTALL)
    return match.group(1) if match else None


def top_level_scalar(frontmatter: str, key: str):
    """Return the single-line scalar value of a top-level `key: value`
    frontmatter entry (column-0 key only), or None. Surrounding quotes
    are stripped; the raw text form is the caller's concern."""
    match = re.search(
        rf"^{re.escape(key)}:[ \t]*(.+?)[ \t]*$", frontmatter, re.MULTILINE
    )
    if not match:
        return None
    value = match.group(1)
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return value


def description_block(frontmatter: str) -> str:
    """Extract the raw description entry chunk: the `description:` line plus
    every following continuation line (indented or blank, folded-block style)
    up to the next top-level key or the end of the frontmatter block."""
    captured = []
    in_block = False
    for line in frontmatter.split("\n"):
        if line.startswith("description:"):
            in_block = True
            captured.append(line)
            continue
        if in_block:
            if line == "" or line[0] in " \t":
                captured.append(line)
            else:
                break
    return "\n".join(captured)


def metadata_version_present(frontmatter: str) -> bool:
    """True if the frontmatter declares a version under a `metadata:` block —
    either block-style (indented sub-keys) or inline flow-style."""
    lines = frontmatter.split("\n")
    in_metadata = False
    for line in lines:
        if re.match(r"^metadata:[ \t]*$", line):
            in_metadata = True
            continue
        if re.match(r"^metadata:[ \t]*\{", line):
            # inline flow-style mapping: look for a version key on the line
            if re.search(r"[{,]\s*['\"]?version['\"]?\s*:", line):
                return True
            continue
        if in_metadata:
            if line == "" or line[0] in " \t":
                if re.match(r"^[ \t]+['\"]?version['\"]?[ \t]*:", line):
                    return True
            else:
                break  # next top-level key: metadata block ended
    return False


def head_text(relpath: str) -> str:
    """Return file content at git HEAD via `git show HEAD:<relpath>`."""
    result = subprocess.run(
        ["git", "show", f"HEAD:{relpath}"],
        cwd=str(ROOT_DIR),
        capture_output=True,
    )
    if result.returncode != 0:
        raise AssertionError(
            f"git show HEAD:{relpath} failed: "
            f"{result.stderr.decode('utf-8', errors='replace')}"
        )
    return result.stdout.decode("utf-8")

class TestSkillInventory(unittest.TestCase):
    def test_skill_glob_is_exactly_twelve(self):
        skill_files = sorted(SKILLS_DIR.glob("*/SKILL.md"))
        self.assertEqual(
            len(skill_files),
            EXPECTED_SKILL_COUNT,
            "The packaging frontmatter contract is scoped to exactly "
            f"{EXPECTED_SKILL_COUNT} skills; found {len(skill_files)}: "
            f"{[str(p.relative_to(ROOT_DIR)) for p in skill_files]}",
        )


class TestPackagingFrontmatter(unittest.TestCase):
    def test_every_skill_has_license_and_compatibility(self):
        for skill_file in sorted(SKILLS_DIR.glob("*/SKILL.md")):
            with self.subTest(skill=skill_file.parent.name):
                frontmatter = read_frontmatter(
                    skill_file.read_text(encoding="utf-8")
                )
                self.assertIsNotNone(
                    frontmatter,
                    f"{skill_file}: missing or malformed frontmatter",
                )
                license_value = top_level_scalar(frontmatter, "license")
                self.assertIsNotNone(
                    license_value,
                    f"{skill_file}: top-level frontmatter key 'license' missing",
                )
                self.assertEqual(
                    license_value,
                    EXPECTED_LICENSE,
                    f"{skill_file}: license must be {EXPECTED_LICENSE!r}",
                )
                compat_value = top_level_scalar(frontmatter, "compatibility")
                self.assertIsNotNone(
                    compat_value,
                    f"{skill_file}: top-level frontmatter key 'compatibility' missing",
                )
                self.assertIn(
                    EXPECTED_COMPAT_SUBSTR,
                    compat_value,
                    f"{skill_file}: compatibility must mention "
                    f"{EXPECTED_COMPAT_SUBSTR!r}",
                )

    def test_no_frontmatter_metadata_version_block(self):
        for skill_file in sorted(SKILLS_DIR.glob("*/SKILL.md")):
            with self.subTest(skill=skill_file.parent.name):
                frontmatter = read_frontmatter(
                    skill_file.read_text(encoding="utf-8")
                )
                self.assertIsNotNone(frontmatter, f"{skill_file}: no frontmatter")
                self.assertFalse(
                    metadata_version_present(frontmatter),
                    f"{skill_file}: frontmatter carries a version under a "
                    "'metadata:' block — version is single-sourced in "
                    "templates/release_manifest.json; do not duplicate it",
                )

    def test_descriptions_byte_identical_to_head(self):
        if not (REPO_ROOT / ".git").exists():
            # W8.1 commit discipline: the staged-tree battery runs on a git
            # archive snapshot, which carries no git metadata; the guard
            # mirrors TestDistBatteryOnTheRealRepository's (the suite idiom).
            self.skipTest(
                "git-metadata test: the tree carries no git metadata "
                "(an archive snapshot of the staged tree); the working-tree "
                "battery and CI run this test"
            )
        for skill_name in WAVE_P_SKILLS:
            skill_file = SKILLS_DIR / skill_name / "SKILL.md"
            relpath = skill_file.relative_to(ROOT_DIR).as_posix()
            with self.subTest(skill=skill_name):
                working = read_frontmatter(
                    skill_file.read_text(encoding="utf-8")
                )
                self.assertIsNotNone(working, f"{skill_file}: no frontmatter")
                head = read_frontmatter(head_text(relpath))
                self.assertIsNotNone(
                    head, f"HEAD:{relpath}: no frontmatter at HEAD"
                )
                self.assertEqual(
                    description_block(working),
                    description_block(head),
                    f"{relpath}: description entry diverged from git HEAD — "
                    "Wave PF must add packaging keys without touching "
                    "descriptions",
                )

class TestVendorMarketplaceManifests(unittest.TestCase):
    """Lane Z2-C: Vendor marketplace manifests for Codex, Cursor, and Gemini."""

    def _framework_version(self) -> str:
        return _load_json(RELEASE_MANIFEST)["framework_version"]

    def test_codex_marketplace_manifest_contract(self):
        self.assertTrue(
            CODEX_MARKETPLACE_MANIFEST.is_file(),
            f"Missing Codex marketplace manifest: {CODEX_MARKETPLACE_MANIFEST}",
        )
        data = _load_json(CODEX_MARKETPLACE_MANIFEST)
        self.assertIsInstance(data, dict)
        self.assertEqual(data.get("name"), "meta-project")
        self.assertIn("interface", data)
        self.assertIsInstance(data["interface"], dict)
        self.assertTrue(data["interface"].get("displayName"))
        self.assertIn("plugins", data)
        self.assertIsInstance(data["plugins"], list)
        self.assertTrue(len(data["plugins"]) >= 1)
        plugin = data["plugins"][0]
        self.assertEqual(plugin.get("name"), "meta-project")
        self.assertIsInstance(plugin.get("source"), dict)
        self.assertEqual(plugin["source"].get("source"), "local")
        self.assertEqual(plugin["source"].get("path"), "./")
        self.assertIsInstance(plugin.get("policy"), dict)
        self.assertEqual(plugin["policy"].get("installation"), "AVAILABLE")
        self.assertEqual(plugin["policy"].get("authentication"), "ON_INSTALL")
        self.assertEqual(plugin.get("category"), "Developer Tools")

    def test_cursor_plugin_manifest_contract(self):
        self.assertTrue(
            CURSOR_PLUGIN_MANIFEST.is_file(),
            f"Missing Cursor plugin manifest: {CURSOR_PLUGIN_MANIFEST}",
        )
        data = _load_json(CURSOR_PLUGIN_MANIFEST)
        self.assertIsInstance(data, dict)
        self.assertEqual(data.get("name"), "meta-project")
        self.assertEqual(data.get("version"), self._framework_version())
        for field in ("description", "author", "homepage", "repository", "license", "keywords"):
            self.assertIn(field, data, f"Missing field '{field}' in Cursor plugin manifest")
        self.assertEqual(data.get("license"), "MIT")

    def test_claude_marketplace_manifest_has_homepage(self):
        claude_mkt = REPO_ROOT / ".claude-plugin" / "marketplace.json"
        self.assertTrue(claude_mkt.is_file(), f"Missing {claude_mkt}")
        data = _load_json(claude_mkt)
        self.assertIn("plugins", data)
        self.assertTrue(len(data["plugins"]) >= 1)
        plugin = data["plugins"][0]
        self.assertEqual(plugin.get("homepage"), "https://github.com/vlv-code/meta-project")

    def test_cursor_marketplace_manifest_contract(self):
        self.assertTrue(
            CURSOR_MARKETPLACE_MANIFEST.is_file(),
            f"Missing Cursor marketplace manifest: {CURSOR_MARKETPLACE_MANIFEST}",
        )
        data = _load_json(CURSOR_MARKETPLACE_MANIFEST)
        self.assertIsInstance(data, dict)
        self.assertEqual(data.get("name"), "meta-project")
        self.assertIsInstance(data.get("owner"), dict)
        self.assertTrue(data["owner"].get("name"))
        self.assertIsInstance(data.get("plugins"), list)
        self.assertTrue(len(data["plugins"]) >= 1)
        self.assertEqual(data["plugins"][0].get("name"), "meta-project")
        self.assertEqual(data["plugins"][0].get("source"), "./")

    def test_gemini_extension_manifest_contract(self):
        self.assertTrue(
            GEMINI_EXTENSION_MANIFEST.is_file(),
            f"Missing Gemini extension manifest: {GEMINI_EXTENSION_MANIFEST}",
        )
        data = _load_json(GEMINI_EXTENSION_MANIFEST)
        self.assertIsInstance(data, dict)
        self.assertEqual(data.get("name"), "meta-project")
        self.assertEqual(data.get("version"), self._framework_version())
        self.assertTrue(data.get("description"))


class TestSyncDistBranchFiltering(unittest.TestCase):
    """Lane Z2-C: Distribution sync branch path filtering."""

    def test_dist_paths_include_vendor_manifests(self):
        from scripts.sync_dist_branch import DIST_PATHS
        self.assertIn(".agents/plugins", DIST_PATHS)
        self.assertIn(".cursor-plugin", DIST_PATHS)
        self.assertIn("gemini-extension.json", DIST_PATHS)

    def test_dist_paths_cover_every_dist_surface(self):
        """A72 wave-1 FIX (dist run 52311699108): the dist mirror carries
        ONLY the DIST_PATHS content — wave 1 added `.zcode-plugin` +
        `README_CN.md` to the source branch but not to the list, so the
        mirrored battery failed all 8 new wave-1 tests on the two stripped
        surfaces. This lock fails loudly if ANY dist surface (harness
        manifests + READMEs) is dropped — adversarial, not skip-guarded."""
        from scripts.sync_dist_branch import DIST_PATHS
        expected = {
            # harness manifests
            "plugin.json",
            ".claude-plugin",
            ".cursor-plugin",
            ".zcode-plugin",
            "gemini-extension.json",
            # READMEs
            "README.md",
            "README.ru.md",
            "README_CN.md",
        }
        missing = expected - set(DIST_PATHS)
        self.assertEqual(
            missing, set(),
            f"DIST_PATHS misses dist surface(s) {sorted(missing)} — the dist "
            "mirror would strip them and the mirrored battery fails there",
        )

    def test_dist_paths_include_the_root_adapters_package(self):
        """W15 P2-1: the promotion's DIST prerequisite (the W12 rejection
        ground #2, resolved) — the dist mirror ships the root package."""
        from scripts.sync_dist_branch import DIST_PATHS
        self.assertIn("adapters", DIST_PATHS)

    def test_security_policy_and_github_templates_reach_dist(self):
        """Review LINK-2 (2026-12-16): GitHub reads SECURITY.md from the
        default branch (main), so the dist mirror must carry it; leaving it
        off DIST_PATHS strands the security policy on dev. The owner-commit
        issue-form configuration rides the existing `.github` entry, and the
        canonical templates ride `templates`."""
        from scripts.sync_dist_branch import DIST_PATHS, _is_dist_allowed

        self.assertIn("SECURITY.md", DIST_PATHS)
        self.assertTrue(_is_dist_allowed("SECURITY.md"))
        self.assertIn(".github", DIST_PATHS)
        self.assertTrue(_is_dist_allowed(".github/ISSUE_TEMPLATE/config.yml"))
        self.assertTrue(_is_dist_allowed("templates/project_knowledge/boundaries.md"))
        self.assertTrue(_is_dist_allowed("templates/AGENTS.md"))

    def test_dist_filtering_allows_plugins_and_excludes_all_dogfooding(self):
        from scripts.sync_dist_branch import _is_dist_allowed
        # Allowed files
        allowed = [
            ".agents/plugins/marketplace.json",
            ".cursor-plugin/plugin.json",
            ".cursor-plugin/marketplace.json",
            "gemini-extension.json",
            "skills/init-meta-project/SKILL.md",
            "README.md",
            "scripts/inspect_meta_project.py",
        ]
        for path in allowed:
            self.assertTrue(_is_dist_allowed(path), f"Expected {path} to be allowed in dist")

        # Excluded dogfooding files
        excluded = [
            ".agents/project_knowledge/boundaries.md",
            ".agents/project_knowledge/tasks.md",
            ".agents/team/agent-dev-lead/profile.md",
            ".agents/reports/ag-main/init/init-1.json",
            ".agents/skills/init-meta-project/SKILL.md",
            ".agents/meta-project.json",
            ".agents/framework-lock.json",
            ".agents/update-engine.lock",
            ".agents/random-file.txt",
            ".agents/foo/bar.json",
            "docs/superpowers/plan.md",
            "docs/archive/old.md",
            "download/binary.bin",
        ]
        for path in excluded:
            self.assertFalse(_is_dist_allowed(path), f"Expected {path} to be excluded from dist")


class TestWaveZ3HooksManifestAndPackaging(unittest.TestCase):
    """Contracts for Wave Z3: hooks/ distribution and release_manifest.json registration."""

    def test_hooks_registered_in_release_manifest(self):
        manifest_path = REPO_ROOT / "templates" / "release_manifest.json"
        self.assertTrue(manifest_path.is_file(), "templates/release_manifest.json must exist")
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        components = {c["path"]: c for c in data.get("components", [])}

        # 1. hooks/dispatch.py (script)
        self.assertIn("hooks/dispatch.py", components)
        disp = components["hooks/dispatch.py"]
        self.assertEqual(disp.get("kind"), "script")
        # Wave U tasks T7 and T7b (Step 234): the guard resolves four more
        # helpers by name (_load_shared); a subset deployment that selects
        # the dispatcher must select them too. W12: the detection adapter
        # joins the list (the dispatcher's static import + loader fallback).
        self.assertEqual(
            disp.get("requires"),
            [
                "scripts/check_boundaries.py",
                "scripts/inspect_meta_project.py",
                "scripts/compact_memory.py",
                "scripts/triage_incident.py",
                "scripts/verify_identity.py",
                "scripts/handoff_channel.py",
                "scripts/_report_intake.py",
                "scripts/record_step.py",
                "adapters/harness.py",
            ],
        )
        # W12: _common left the hard list with the detection import — the
        # remaining consumption is the dynamic loader (getattr-degrading),
        # declared lazy: a hard companion excluded from the requires graph
        # (the phantom-edge lock rejects a hard requires without a static
        # import; the verify_identity/_report_intake pair is the precedent).
        self.assertEqual(
            disp.get("lazy_requires"),
            ["scripts/_common.py"],
        )

        # 2. hooks/install.py (script)
        self.assertIn("hooks/install.py", components)
        inst = components["hooks/install.py"]
        self.assertEqual(inst.get("kind"), "script")
        # W12 (Q-C): the dead detection import is gone — scripts/_common.py
        # was its sole consumer and left the list with it.
        self.assertEqual(
            inst.get("requires"),
            [
                "hooks/dispatch.py",
                "scripts/check_boundaries.py",
            ],
        )

        # 3. hooks/hooks.json (resource)
        self.assertIn("hooks/hooks.json", components)
        hjson = components["hooks/hooks.json"]
        self.assertEqual(hjson.get("kind"), "resource")
        self.assertEqual(hjson.get("requires"), ["hooks/dispatch.py"])

        # 4. hooks/README.md (resource)
        self.assertIn("hooks/README.md", components)
        readme = components["hooks/README.md"]
        self.assertEqual(readme.get("kind"), "resource")
        self.assertEqual(readme.get("requires"), ["hooks/install.py"])

    def test_hooks_in_dist_paths_and_allowed(self):
        from scripts.sync_dist_branch import DIST_PATHS, _is_dist_allowed

        self.assertIn("hooks", DIST_PATHS)
        self.assertIn("hooks.json", DIST_PATHS)
        self.assertTrue(_is_dist_allowed("hooks.json"))
        self.assertTrue(_is_dist_allowed("hooks/dispatch.py"))
        self.assertTrue(_is_dist_allowed("hooks/install.py"))
        self.assertTrue(_is_dist_allowed("hooks/hooks.json"))
        self.assertTrue(_is_dist_allowed("hooks/README.md"))

    def test_root_hooks_json_is_plugin_dist_only_not_in_release_manifest(self):
        manifest_path = REPO_ROOT / "templates" / "release_manifest.json"
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        paths = {c["path"] for c in data.get("components", [])}
        self.assertNotIn("hooks.json", paths)


def _module_to_component(module: str, by_path: dict) -> Optional[str]:
    """Map an imported module name to a manifest component path, if any.

    Delegates to the SHARED resolution helper since the A57 remediation
    (audit §1: one helper for both test modules) — tests/_layer_graph.py
    carries the contract: both ADR #22 mirror forms, the
    ``from scripts import X`` package-submodule class, nested-package
    paths preserved, dotted foreign names refused (the last-word match
    that minted phantom edges is gone), relative imports yielding no
    edge (the census found none; the layer lock pins their absence).
    """
    return _layer_graph.module_to_component(module, by_path)


def _import_edges(
    requirer: str, source: str, by_path: dict
) -> Set[Tuple[str, str]]:
    """Every import edge of one component file, at ANY ast depth.

    ``ast.walk`` descends into function bodies: the conversation edge
    (verify_identity -> _report_intake) lives inside a function-local
    deferred import, and a module-top-level-only view of the source never
    sees it — that is the class the packet asked the lock to gain
    (h-f33867db1673, WS3).

    The declaration lock kept a STATIC-ONLY scope through the shared
    helper (``include_load_shared=False``) under the A57 scope. The W13a
    parity flip (2026-12-22, Assignment 62, packet h-0496d0e7d229)
    switches it to ``True``: the dynamic ``_load_shared`` edges join the
    declaration question. Measured before the flip: +5 unique dynamic
    edges, ALL ``dispatch ➔ {_common, _report_intake, handoff_channel,
    record_step, verify_identity}``, all declared — green on arrival;
    the union (``requires ∪ lazy_requires ∪ optional_requires``) covers
    them per the ruling (the strictness variant was NOT taken).
    """
    return _layer_graph.import_edges(
        requirer, source, by_path, include_load_shared=True
    )


class TestImporterEdgeLock(unittest.TestCase):
    """The importer-edge lock (packet h-f33867db1673, WS3).

    Every import edge between manifest components — at ANY ast depth,
    function-local imports included — must be declared by the requiring
    component in ``requires``, ``lazy_requires`` or ``optional_requires``.

    The three declaration fields carry distinct engine semantics:
    ``requires`` — a hard companion: ``_filter_bundle`` refuses a subset
    that leaves it unselected; ``lazy_requires`` — a hard companion
    reached through a deferred (function-local) import: refused like a
    hard companion, but EXCLUDED from the requires graph, so the hard
    graph stays acyclic when the companion itself hard-requires the
    requirer (the _report_intake <-> verify_identity pair);
    ``optional_requires`` — a degrading companion: a module-level
    try/except ImportError that falls back to None by design, with no
    engine enforcement (the degradation is the intended behavior).
    """

    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        cls.components = cls.manifest.get("components") or []
        cls.by_path = {
            str(c.get("path", "")): c for c in cls.components
            if isinstance(c, dict) and str(c.get("path", "")).endswith(".py")
        }
        cls.edges: Set[Tuple[str, str]] = set()
        for path in sorted(cls.by_path):
            source = (REPO_ROOT / path).read_text(encoding="utf-8")
            cls.edges |= _import_edges(path, source, cls.by_path)

    def _declared(self, requirer: str) -> Set[str]:
        entry = self.by_path[requirer]
        declared: Set[str] = set()
        for field in ("requires", "lazy_requires", "optional_requires"):
            declared.update(str(r) for r in (entry.get(field) or []))
        return declared

    def test_every_import_edge_is_declared(self):
        undeclared = sorted(
            f"{r} -> {t}" for r, t in self.edges if t not in self._declared(r)
        )
        self.assertEqual(
            undeclared, [],
            "import edges absent from the manifest (declare each in "
            "requires / lazy_requires / optional_requires of the requirer): "
            + "; ".join(undeclared),
        )

    def test_the_scan_sees_function_local_imports(self):
        # The discriminator for the missed class: the resolver's lazy
        # companion edge lives inside a function body (verify_identity.py
        # resolve_conversation_identity); the raw scan must see it
        # whatever the declaration says — a module-top-level-only view
        # would not, which is how the defect shipped.
        self.assertIn(
            ("scripts/verify_identity.py", "scripts/_report_intake.py"),
            self.edges,
        )

    def test_the_conversation_edge_is_declared_lazy_not_hard(self):
        entry = self.by_path["scripts/verify_identity.py"]
        self.assertEqual(
            entry.get("lazy_requires"), ["scripts/_report_intake.py"],
            "the deferred import must be declared as lazy_requires",
        )
        self.assertNotIn(
            "scripts/_report_intake.py", entry.get("requires") or [],
            "a hard edge here would cycle the requires graph: "
            "_report_intake already hard-requires verify_identity",
        )

    def test_the_degrading_edges_are_declared_optional(self):
        expected = {
            "scripts/manage_reports.py",
            "scripts/verify_identity.py",
            "scripts/check_boundaries.py",
        }
        for path in ("scripts/update_meta_project.py", "scripts/_update_merge.py"):
            self.assertEqual(
                set(self.by_path[path].get("optional_requires") or []), expected,
                f"{path} degrades these companions to None by design "
                "(module-level try/except ImportError) - they must be "
                "declared optional_requires, never hard requires",
            )


class TestImporterEdgeLockForms(unittest.TestCase):
    """Audit §1 in the declaration lock: the ``from scripts import X``
    form must yield the SAME declared edge the lock checks — a component
    that grows the form without declaring the companion reddens the
    lock — and a dotted foreign package must NOT mint a phantom edge
    through the last word. Since this remediation the lock and the layer
    lock share ONE resolution helper (tests/_layer_graph.py)."""

    BY_PATH = {
        "scripts/_privacy.py": {},
        "scripts/manage_reports.py": {},
        "scripts/_adapters/harness.py": {},
    }

    def test_the_direct_package_form_is_captured(self):
        edges = _import_edges(
            "scripts/_privacy.py",
            "from scripts import manage_reports\n",
            self.BY_PATH,
        )
        self.assertEqual(
            {("scripts/_privacy.py", "scripts/manage_reports.py")}, edges
        )

    def test_a_dotted_foreign_package_yields_no_edge(self):
        edges = _import_edges(
            "scripts/_privacy.py",
            "import other_package.manage_reports\n",
            self.BY_PATH,
        )
        self.assertEqual(set(), edges)

    def test_the_nested_package_form_is_captured(self):
        edges = _import_edges(
            "hooks/dispatch.py",
            "from scripts._adapters import harness\n",
            self.BY_PATH,
        )
        self.assertEqual(
            {("hooks/dispatch.py", "scripts/_adapters/harness.py")}, edges
        )


class TestW13aManifestEntries(unittest.TestCase):
    """The W13a manifest contract (packet h-0496d0e7d229): the two core
    data leaves exist as components (kind script, layer core, requires
    []), the classifier dissolved mixed ➔ runtime declaring its
    harness-configs companion, and the inspector declares the
    foreign-rules companion. RED-first: the manifest still carries the
    pre-transfer state."""

    @classmethod
    def setUpClass(cls):
        data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        cls.components = {
            str(c.get("path", "")): c for c in data.get("components", [])
        }

    def test_the_two_core_leaves_exist(self):
        for path in (
            "scripts/_foreign_rules.py",
            "scripts/_harness_configs.py",
        ):
            with self.subTest(path=path):
                entry = self.components.get(path)
                self.assertIsNotNone(
                    entry, "the W13a core leaf is missing from the manifest"
                )
                self.assertEqual(entry.get("kind"), "script")
                self.assertEqual(entry.get("layer"), "core")
                self.assertEqual(entry.get("requires"), [])

    def test_the_classifier_dissolved_to_runtime_with_its_companion(self):
        entry = self.components["scripts/_inspect_classifier.py"]
        self.assertEqual(entry.get("layer"), "runtime")
        self.assertIn(
            "scripts/_harness_configs.py", entry.get("requires") or [],
            "the scan loop consumes the core leaf — the hard edge is declared",
        )

    def test_the_inspector_declares_the_foreign_rules_leaf(self):
        entry = self.components["scripts/inspect_meta_project.py"]
        self.assertIn(
            "scripts/_foreign_rules.py", entry.get("requires") or [],
            "the ladder's first rung consumes the core leaf — declared",
        )


class TestW13cManifestEntries(unittest.TestCase):
    """The W13c manifest contract (adjudication h-5e3b45304b2d, option (a)):
    the carrier adapter component exists with its engine companions declared,
    and the engine dissolved mixed ➔ runtime — the mixed set reaches ZERO."""

    @classmethod
    def setUpClass(cls):
        data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        cls.components = {
            str(c.get("path", "")): c for c in data.get("components", [])
        }

    def test_the_relay_component_exists(self):
        entry = self.components.get("adapters/relay.py")
        self.assertIsNotNone(
            entry, "the W13c carrier adapter is missing from the manifest"
        )
        self.assertEqual(entry.get("kind"), "script")
        self.assertEqual(entry.get("layer"), "adapter")
        requires = entry.get("requires") or []
        self.assertIn(
            "scripts/handoff_channel.py", requires,
            "the carrier imports the engine (adapter ➔ runtime) — declared",
        )
        self.assertIn(
            "scripts/_common.py", requires,
            "the carrier's main uses the _common error envelope — declared",
        )

    def test_the_engine_dissolved_to_runtime(self):
        entry = self.components["scripts/handoff_channel.py"]
        self.assertEqual(
            entry.get("layer"), "runtime",
            "the engine is runtime/Handoff once the carrier has left (D2 resolved)",
        )


class TestQ10ManifestAreas(unittest.TestCase):
    """The W14 Q10 contract (packet h-5664767b2a72 — the owner's
    «да, делаем» 2026-12-23): the manifest carries the `area` field —
    the domain-map axis, an ADDITIVE consistency-checked copy of the
    register's sub-area column (no schema_version bump — the layer
    pattern: absent passes, the vocabulary is closed, the dash rows
    carry no field)."""

    AREA_VOCAB = frozenset((
        "Knowledge", "Ledger", "Roles", "Reports", "Update",
        "Boundaries", "Privacy", "Handoff", "Adapters/Common",
        "Adapters/Claude-Code", "spans",
    ))
    # The four genuinely cross-cutting rows (docs/layering.md sub-area
    # "—"): no area field.
    NO_AREA = frozenset((
        "scripts/_common.py",
        "scripts/_inspect_classifier.py",
        "scripts/sync_templates.py",
        "templates/release_manifest.json",
    ))

    @classmethod
    def setUpClass(cls):
        data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        cls.components = data.get("components", [])
        cls.schema_version = data.get("schema_version")

    def test_the_area_vocabulary_is_closed(self):
        unknown = sorted({
            c.get("area") for c in self.components
            if c.get("area") is not None
            and c.get("area") not in self.AREA_VOCAB
        })
        self.assertEqual(
            [], unknown,
            "area values outside the closed vocabulary — the register's "
            "sub-area column is the source (docs/layering.md §2)",
        )

    def test_the_absent_set_is_exactly_the_four_dash_rows(self):
        absent = sorted(c["path"] for c in self.components if "area" not in c)
        self.assertEqual(sorted(self.NO_AREA), absent)
        nulled = sorted(
            c["path"] for c in self.components
            if "area" in c and c.get("area") is None
        )
        self.assertEqual(
            [], nulled,
            "a dash row must carry NO area field — absent, not null",
        )

    def test_the_population_sums_to_the_register(self):
        self.assertEqual(74, len(self.components))
        with_area = sum(1 for c in self.components if "area" in c)
        self.assertEqual(
            70, with_area,
            "74 components minus the 4 dash rows: 70 carry the area field",
        )

    def test_the_schema_version_did_not_bump(self):
        self.assertEqual(
            "1.0.0", self.schema_version,
            "Q10 is additive — the layer pattern (absent passes, no "
            "bump); a bump would break old-manifest tolerance",
        )


if __name__ == '__main__':
    unittest.main()
