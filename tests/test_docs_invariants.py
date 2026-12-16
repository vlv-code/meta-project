#!/usr/bin/env python3
"""Wave T (Lane T3): Canonical documentation invariants, parity, and anchor integrity.

Replaces the 8 historical fragile doc-lock files (ewave_c, gwave_d, iwave_d,
iwave_it, jwave_d, jwave_p, jwave_r, pwave_r) with dynamic invariants:
- README & CONTRIBUTING line count parity and internal anchor integrity;
- SemVer versioning policy and CHANGELOG release heading parser compatibility;
- Root metadata patterns (.gitattributes, .gitignore, LICENSE) in boundaries templates;
- Dynamic ADR and skills count validation (no hardcoded frozen ranges);
- Repository boundary tree audit (100% coverage) and CODEOWNERS validity.

Zero external dependencies: Python 3.10+ standard library only.
"""

from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from tests import _dogfood  # noqa: E402  (the one dogfood sentinel of the test suite)


def _heading_to_anchor(heading: str) -> str:
    """GitHub Flavored Markdown anchor generation: strip punctuation, replace spaces with hyphens."""
    h = heading.strip().lower()
    h = re.sub(r"[^\w\s\-]", "", h)
    h = h.replace(" ", "-")
    return h


class TestReadmeParityAndIntegrity(unittest.TestCase):
    """Verify README.md and README.ru.md line parity, structure, and anchors."""

    def setUp(self):
        self.en_readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.ru_readme = (REPO_ROOT / "README.ru.md").read_text(encoding="utf-8")

    def test_line_count_parity(self):
        en_lines = len(self.en_readme.splitlines())
        ru_lines = len(self.ru_readme.splitlines())
        self.assertEqual(
            en_lines,
            ru_lines,
            f"Line count parity failure: README.md ({en_lines}) != README.ru.md ({ru_lines})",
        )

    def test_internal_anchor_integrity_en(self):
        self._verify_internal_anchors(self.en_readme, "README.md")

    def test_internal_anchor_integrity_ru(self):
        self._verify_internal_anchors(self.ru_readme, "README.ru.md")

    def _verify_internal_anchors(self, content: str, filename: str) -> None:
        headings = re.findall(r"^#+\s+(.+)$", content, re.MULTILINE)
        anchors = {_heading_to_anchor(h) for h in headings}
        links = re.findall(r"\[.*?\]\(#([a-zA-Z0-9_\-]+)\)", content)
        for link in links:
            self.assertIn(
                link,
                anchors,
                f"Broken internal anchor link #{link} in {filename}",
            )

    def test_core_sections_present_in_both(self):
        for text, name in [(self.en_readme, "README.md"), (self.ru_readme, "README.ru.md")]:
            self.assertIn("META-PROJECT:ENTRY:BEGIN", text, f"Missing entry badge in {name}")
            self.assertIn("META-PROJECT:ENTRY:END", text, f"Missing entry badge in {name}")
            self.assertTrue(
                re.search(r"^##\s+.*(?:installation|установка)", text, re.MULTILINE | re.IGNORECASE),
                f"Missing Installation section in {name}",
            )
            self.assertTrue(
                re.search(r"^##\s+.*(?:glossary|глоссарий)", text, re.MULTILINE | re.IGNORECASE),
                f"Missing Glossary section in {name}",
            )

    def test_tier_0_micro_mode_documented_in_both_readmes(self):
        """P1.3: Tier 0 Micro mode must be documented in both README.md and README.ru.md."""
        for text, name in [(self.en_readme, "README.md"), (self.ru_readme, "README.ru.md")]:
            self.assertTrue(
                re.search(r"Tier 0.*(?:Micro|микро)", text, re.IGNORECASE),
                f"Missing Tier 0 (Micro) mention in {name}",
            )
            self.assertTrue(
                re.search(r"(?:Developer|разработчик)\s*.*(?:Inspector|Guardian|инспектор)", text, re.IGNORECASE),
                f"Missing Developer -> Inspector/Guardian duo mention in {name}",
            )
            self.assertIn(
                "manage-meta-project",
                text,
                f"Missing manage-meta-project reference in {name}",
            )

    def test_readme_links_to_english_decisions_canonical(self):
        """P1.4: Both READMEs must reference docs/decisions_and_roadmap.en.md in documentation section."""
        for text, name in [(self.en_readme, "README.md"), (self.ru_readme, "README.ru.md")]:
            self.assertIn(
                "docs/decisions_and_roadmap.en.md",
                text,
                f"Missing link to docs/decisions_and_roadmap.en.md in {name}",
            )


class TestContributingParityAndPolicy(unittest.TestCase):
    """Verify CONTRIBUTING.md and CONTRIBUTING.ru.md parity and SemVer policy."""

    def setUp(self):
        self.en_contrib = (REPO_ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
        self.ru_contrib = (REPO_ROOT / "CONTRIBUTING.ru.md").read_text(encoding="utf-8")

    def test_line_count_parity(self):
        en_lines = len(self.en_contrib.splitlines())
        ru_lines = len(self.ru_contrib.splitlines())
        self.assertEqual(
            en_lines,
            ru_lines,
            f"Line count parity failure: CONTRIBUTING.md ({en_lines}) != CONTRIBUTING.ru.md ({ru_lines})",
        )

    def test_versioning_policy_declared(self):
        policy_tokens = ("`1.0.0-alpha.*`", "`1.0.0-beta.*`", "`>=1.0.0`")
        for text, name in [(self.en_contrib, "CONTRIBUTING.md"), (self.ru_contrib, "CONTRIBUTING.ru.md")]:
            self.assertIn("SemVer", text, f"SemVer policy not declared in {name}")
            for token in policy_tokens:
                self.assertIn(token, text, f"Missing token {token} in {name}")


class TestChangelogFormatting(unittest.TestCase):
    """Verify CHANGELOG.md SemVer policy and heading parser compatibility."""

    def setUp(self):
        self.changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")

    def test_header_states_policy(self):
        self.assertIn("Keep a Changelog", self.changelog)
        self.assertTrue(
            "Семантического версионирования" in self.changelog or "Semantic Versioning" in self.changelog
        )
        policy_tokens = ("`1.0.0-alpha.*`", "`1.0.0-beta.*`", "`>=1.0.0`")
        for token in policy_tokens:
            self.assertIn(token, self.changelog)

    def test_release_headings_parsable(self):
        headings = re.findall(r"^##\s+\[(.*?)\](?:\s+-\s+(\d{4}-\d{2}-\d{2}))?", self.changelog, re.MULTILINE)
        self.assertTrue(len(headings) >= 1, "No release headings found in CHANGELOG.md")
        for tag, date in headings:
            if tag.lower() == "unreleased":
                continue
            self.assertTrue(
                re.match(r"^v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.\-]+)?$", tag),
                f"Malformed version tag heading: '{tag}' in CHANGELOG.md",
            )


class TestBoundariesTemplateRootPatterns(unittest.TestCase):
    """Verify template boundaries zone placement of essential root VCS files.

    Owner decision 2026-12-16: `.gitignore` and `LICENSE` belong to the
    template's Red Zone (an agent must not autonomously rewrite the user
    project's license or ignore rules); `.gitattributes` stays Green. The
    classifier-level lock lives in tests.test_check_boundaries.
    TestCanonicalTemplateZones; this one locks the raw template text.
    """

    def test_template_root_files_zone_placement(self):
        tpl_path = REPO_ROOT / "templates" / "project_knowledge" / "boundaries.md"
        content = tpl_path.read_text(encoding="utf-8")

        self.assertIn(".gitattributes", content)
        self.assertIn(".gitignore", content)
        self.assertIn("LICENSE", content)

        # `.gitattributes` remains Green: never in the Red Zone section.
        red_section = content.split("## Red Zone")[1].split("## ")[0] if "## Red Zone" in content else ""
        self.assertNotIn("`.gitattributes`", red_section)
        # Owner decision: `.gitignore` and `LICENSE` are Red Zone entries.
        self.assertIn("`.gitignore`", red_section)
        self.assertIn("`LICENSE`", red_section)


class TestDynamicAdrAndSkillsCounts(unittest.TestCase):
    """Dynamically verify ADR and skills alignment without frozen historical strings."""

    def test_skills_count_matches_actual_filesystem(self):
        skills_dir = REPO_ROOT / "skills"
        actual_skills = [
            d.name
            for d in skills_dir.iterdir()
            if d.is_dir() and (d / "SKILL.md").is_file()
        ]
        self.assertTrue(len(actual_skills) >= 10, f"Expected >= 10 skills, found {len(actual_skills)}")

        # Verify skills are mirrored in .agents/skills on the live installation
        agents_skills = REPO_ROOT / ".agents" / "skills"
        if _dogfood.is_dogfood():
            for s in actual_skills:
                self.assertTrue(
                    (agents_skills / s / "SKILL.md").is_file(),
                    f"Skill '{s}' missing mirror in .agents/skills/",
                )

    def test_highest_adr_matches_roadmap_contents(self):
        roadmap = (REPO_ROOT / "docs" / "decisions_and_roadmap.md").read_text(encoding="utf-8")
        adr_numbers = [
            int(m)
            for m in re.findall(r"ADR\s*#?(\d+)", roadmap)
        ]
        # Also parse ranges like ADR #14–#23
        for start, end in re.findall(r"ADR\s*#?(\d+)[–\-]#?(\d+)", roadmap):
            adr_numbers.extend([int(start), int(end)])
        self.assertTrue(len(adr_numbers) > 0, "No ADR headings found in roadmap")
        max_adr = max(adr_numbers)
        self.assertTrue(max_adr >= 23, f"Expected highest ADR >= 23, found {max_adr}")


class TestCodeownersAndAuditTree(unittest.TestCase):
    """Verify boundary audit tree 100% coverage and CODEOWNERS sanction integrity."""

    def test_repository_tree_audit_passes_100_percent(self):
        boundaries_path = REPO_ROOT / ".agents" / "project_knowledge" / "boundaries.md"
        if not boundaries_path.is_file():
            self.skipTest("dogfood-branch contract: requires live .agents/project_knowledge/boundaries.md")
        cmd = [
            sys.executable,
            str(SCRIPTS_DIR / "check_boundaries.py"),
            "--boundaries",
            str(boundaries_path),
            "--audit-tree",
        ]
        res = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"Boundary audit failed: {res.stderr or res.stdout}")
        self.assertIn("100% boundary coverage", res.stdout)

    def test_codeowners_file_present_and_valid(self):
        codeowners_path = REPO_ROOT / ".github" / "CODEOWNERS"
        self.assertTrue(codeowners_path.is_file(), "Missing .github/CODEOWNERS")
        content = codeowners_path.read_text(encoding="utf-8")
        self.assertIn("@vlv-code", content)

    def test_ci_declares_pyflakes_step(self):
        ci_path = REPO_ROOT / ".github" / "workflows" / "ci.yml"
        self.assertTrue(ci_path.is_file(), "Missing .github/workflows/ci.yml")
        content = ci_path.read_text(encoding="utf-8")
        self.assertIn("pyflakes", content)


class TestEnglishDecisionsAndRoadmapCanon(unittest.TestCase):
    """P1.4: Canonical English reference for ADRs and Lessons Learned."""

    def setUp(self):
        self.en_doc_path = REPO_ROOT / "docs" / "decisions_and_roadmap.en.md"

    def test_english_decisions_file_exists_and_has_content(self):
        self.assertTrue(
            self.en_doc_path.is_file(),
            f"Missing canonical English documentation: {self.en_doc_path}",
        )
        content = self.en_doc_path.read_text(encoding="utf-8")
        lines = content.splitlines()
        self.assertGreaterEqual(
            len(lines),
            50,
            f"docs/decisions_and_roadmap.en.md is too short: {len(lines)} lines",
        )

    def test_english_decisions_contains_key_adrs(self):
        self.assertTrue(self.en_doc_path.is_file(), "docs/decisions_and_roadmap.en.md does not exist")
        content = self.en_doc_path.read_text(encoding="utf-8")
        required_adrs = [
            "ADR #14", "ADR #15", "ADR #16", "ADR #17", "ADR #18",
            "ADR #19", "ADR #20", "ADR #21", "ADR #22", "ADR #23",
            "ADR #25", "ADR #26", "ADR #27", "ADR #28",
        ]
        for adr in required_adrs:
            self.assertIn(adr, content, f"Missing {adr} in docs/decisions_and_roadmap.en.md")

    def test_english_decisions_contains_key_lessons_learned(self):
        self.assertTrue(self.en_doc_path.is_file(), "docs/decisions_and_roadmap.en.md does not exist")
        content = self.en_doc_path.read_text(encoding="utf-8")
        required_lessons = [
            "Polyglot Monorepo Incident",
            "External Audit",
            "Split-Runtime",
        ]
        for lesson in required_lessons:
            self.assertTrue(
                re.search(lesson, content, re.IGNORECASE),
                f"Missing lesson '{lesson}' in docs/decisions_and_roadmap.en.md",
            )

    def test_english_decisions_cross_links_to_russian_provenance(self):
        self.assertTrue(self.en_doc_path.is_file(), "docs/decisions_and_roadmap.en.md does not exist")
        content = self.en_doc_path.read_text(encoding="utf-8")
        self.assertIn(
            "decisions_and_roadmap.md",
            content,
            "docs/decisions_and_roadmap.en.md must link to decisions_and_roadmap.md for provenance",
        )

    def test_weak_spots_reflects_english_adr_canon(self):
        weak_spots_path = REPO_ROOT / ".agents" / "project_knowledge" / "weak_spots.md"
        if not weak_spots_path.is_file():
            self.skipTest("dogfood-branch contract: requires live weak_spots.md")
        content = weak_spots_path.read_text(encoding="utf-8")
        self.assertIn(
            "decisions_and_roadmap.en.md",
            content,
            "weak_spots.md must reference docs/decisions_and_roadmap.en.md",
        )

class TestAdr23ClosureMarkers(unittest.TestCase):
    """Guardian restoration (2026-12-01): the ADR #23 closure-marker lock was
    lost in the a1c523f domain consolidation (its home, tests/test_jwave_p.py,
    was removed entirely). The lock asserts the owner decision of 2026-11-23
    stayed CLOSED: no `[OPEN 2026-11-23]` scope question remains in the ADR
    #23 body, and the closures for the scaffolding scope (`docs/superpowers`
    working documents) and the release-tag placement (`v1.0.0-alpha.7` on the
    mirrored `main` commit) are recorded under `[ЗАКРЫТО 2026-11-23]`."""

    @staticmethod
    def _adr_body(number: str) -> str:
        """Lines of the numbered ADR entry: from its heading to the next
        numbered ADR heading or the next `##`/`###` section heading."""
        roadmap = REPO_ROOT / "docs" / "decisions_and_roadmap.md"
        lines = roadmap.read_text(encoding="utf-8").splitlines()
        start = end = None
        for i, line in enumerate(lines):
            if re.match(rf"^{number}\. \*\*", line):
                start = i
                continue
            if start is not None:
                if re.match(r"^\d+\. \*\*", line) or re.match(r"^#{2,3} ", line):
                    end = i
                    break
        if start is None or end is None:
            raise AssertionError(f"ADR entry {number} bounds not found in the roadmap")
        return "\n".join(lines[start:end])

    def test_no_open_scope_question_remains(self):
        body = self._adr_body("23")
        # Bracket-free literal: a flip of "[ЗАКРЫТО 2026-11-23, ...]" to
        # "[OPEN 2026-11-23, ...]" must also be caught (the closing bracket
        # after the date would be replaced by the continuation text).
        self.assertNotIn(
            "[OPEN 2026-11-23",
            body,
            "scope questions must be closed by the owner decision, not left open",
        )

    def test_closures_record_scope_and_tag_placement(self):
        body = self._adr_body("23")
        closed = [line for line in body.splitlines() if "[ЗАКРЫТО 2026-11-23" in line]
        self.assertTrue(
            closed, "ADR #23 carries no [ЗАКРЫТО 2026-11-23] closure markers"
        )
        self.assertTrue(
            any("docs/superpowers/plans" in line for line in closed),
            "the scaffolding-scope closure is not recorded",
        )
        self.assertTrue(
            any("v1.0.0-alpha.7" in line for line in closed),
            "the release-tag placement closure is not recorded",
        )

    def test_owner_definition_present(self):
        body = self._adr_body("23")
        self.assertIn("*Определение владельца (2026-11-23):*", body)
        self.assertIn("полное зеркалирование за исключением обвязки", body)


if __name__ == "__main__":
    unittest.main()
