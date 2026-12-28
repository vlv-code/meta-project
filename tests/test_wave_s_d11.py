"""
Wave S — lane D11: the handoff relay folder is mapped and ignored.

`relay-handoff` writes packets to `.agents/handoffs/<role>/inbox/` and moves
them to the sibling `delivered/`. Before the first packet is written, that
folder must be a mapped path (Green: local working state) and ignored by VCS
in this repository (plan
docs/superpowers/plans/2026-12-07-wave-s-native-session-orchestration.md, D11).
"""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import check_boundaries  # noqa: E402

SHIPPED = {
    "template": REPO_ROOT / "templates" / "project_knowledge" / "boundaries.md",
    "resource": REPO_ROOT / "skills" / "init-meta-project" / "resources" / "boundaries.md",
}
LIVE = REPO_ROOT / ".agents" / "project_knowledge" / "boundaries.md"
RESOURCE_MIRROR = (
    REPO_ROOT / ".agents" / "skills" / "init-meta-project" / "resources" / "boundaries.md"
)
PACKETS = (
    ".agents/handoffs/agent-dev-lead/inbox/7f3a.json",
    ".agents/handoffs/agent-dev-lead/delivered/7f3a.json",
)
# Look-alike paths: the mapping is one folder, not a name prefix.
NEIGHBOURS = (".agents/handoffs-archive/7f3a.json", ".agents/handoff/7f3a.json")
IGNORE_RULE = ".agents/handoffs/"


def _zones(path: Path):
    return check_boundaries.parse_boundaries(path.read_text(encoding="utf-8"))


def _require_live_tree(test):
    if not (REPO_ROOT / ".agents" / "meta-project.json").is_file():
        test.skipTest(
            "dogfood-branch contract: requires the live meta-project installation"
        )


def _require_git_tree(test):
    # W8.1 commit discipline: the staged-tree battery runs on a git archive
    # snapshot, which carries no git metadata; the guard mirrors
    # TestDistBatteryOnTheRealRepository's (the suite idiom).
    if not (REPO_ROOT / ".git").exists():
        test.skipTest(
            "git-metadata test: the tree carries no git metadata "
            "(an archive snapshot of the staged tree); the working-tree "
            "battery and CI run this test"
        )


def _assert_relay_folder_mapped(test, label, zones):
    for packet in PACKETS:
        with test.subTest(file=label, path=packet):
            zone, reason = check_boundaries.classify_path(packet, zones)
            test.assertEqual(zone, "green", reason)
    for neighbour in NEIGHBOURS:
        with test.subTest(file=label, path=neighbour):
            test.assertEqual(check_boundaries.classify_path(neighbour, zones)[0], "black")


class TestRelayFolderIsMapped(unittest.TestCase):
    def test_shipped_boundaries_files_map_relay_packets_green(self):
        for label, path in SHIPPED.items():
            with self.subTest(file=label):
                _assert_relay_folder_mapped(self, label, _zones(path))

    def test_live_boundaries_files_map_relay_packets_green(self):
        _require_live_tree(self)
        _assert_relay_folder_mapped(self, "live", _zones(LIVE))
        _assert_relay_folder_mapped(self, "resource mirror", _zones(RESOURCE_MIRROR))


class TestRelayFolderIsIgnored(unittest.TestCase):
    def test_packets_are_ignored_by_one_scoped_rule(self):
        _require_live_tree(self)
        _require_git_tree(self)
        for packet in PACKETS:
            with self.subTest(path=packet):
                res = subprocess.run(
                    ["git", "check-ignore", "-v", packet],
                    cwd=str(REPO_ROOT),
                    capture_output=True,
                    text=True, encoding="utf-8",
                )
                self.assertEqual(res.returncode, 0, f"{packet} is not ignored")
                source, _line, rule = res.stdout.split("\t", 1)[0].split(":", 2)
                self.assertEqual(source, ".gitignore", res.stdout)
                self.assertEqual(rule, IGNORE_RULE, res.stdout)
        neighbour = ".agents/handoffs-archive/keep.json"
        res = subprocess.run(
            ["git", "check-ignore", "-q", neighbour],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True, encoding="utf-8",
        )
        self.assertEqual(res.returncode, 1, f"{neighbour} must stay visible to VCS")


if __name__ == "__main__":
    unittest.main()
