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
import tempfile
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


class TestReadmeCnAndDependenciesSection(unittest.TestCase):
    """A72 wave-1: the Simplified-Chinese mirror + the Dependencies & Permissions section.

    README_CN.md renders the README structure (the level-2 section count mirrors
    README.md), is UTF-8 (the encoding adversarial case), and mirrors the Status
    badge — a bump surface locked to framework_version. The Dependencies &
    Permissions section (the honest zero-dependency inventory: Python 3.10+
    stdlib only, local hooks, optional opt-in network, no telemetry by default)
    carries its heading in all three READMEs; the section body is honest
    drafting flagged for owner review, so the contract locks the structure,
    not the prose. Not skip-guarded: RED until the files/sections exist.
    """

    DEPS_HEADING = ("Dependencies & Permissions", "Зависимости и разрешения", "依赖与权限")

    def setUp(self):
        self.en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.ru = (REPO_ROOT / "README.ru.md").read_text(encoding="utf-8")

    def _framework_version(self) -> str:
        import json
        return json.loads(
            (REPO_ROOT / "templates" / "release_manifest.json").read_text(encoding="utf-8")
        )["framework_version"]

    def test_readme_cn_exists_and_is_utf8(self):
        path = REPO_ROOT / "README_CN.md"
        self.assertTrue(path.is_file(), "README_CN.md must exist (the Simplified-Chinese mirror)")
        raw = path.read_bytes()
        text = raw.decode("utf-8")  # adversarial: a non-UTF-8 (e.g. GBK) file raises here
        self.assertTrue(text.strip(), "README_CN.md must not be empty")

    def test_readme_cn_mirrors_the_readme_section_structure(self):
        path = REPO_ROOT / "README_CN.md"
        self.assertTrue(path.is_file(), "README_CN.md must exist")
        cn = path.read_text(encoding="utf-8")
        self.assertEqual(
            len(re.findall(r"^##\s+", cn, re.MULTILINE)),
            len(re.findall(r"^##\s+", self.en, re.MULTILINE)),
            "README_CN.md must render the README structure (the level-2 section count mirrors README.md)",
        )

    def test_readme_cn_badge_is_locked_to_framework_version(self):
        path = REPO_ROOT / "README_CN.md"
        self.assertTrue(path.is_file(), "README_CN.md must exist")
        cn = path.read_text(encoding="utf-8")
        badges = re.findall(r"Status-([0-9.]+)-orange", cn)
        self.assertTrue(badges, "README_CN.md must mirror the Status badge (a bump surface)")
        for version in badges:
            self.assertEqual(
                version, self._framework_version(),
                f"README_CN.md Status badge {version!r} must equal framework_version {self._framework_version()!r}",
            )

    def test_dependencies_section_heading_in_all_three_readmes(self):
        en_heading, ru_heading, cn_heading = self.DEPS_HEADING
        self.assertIn(en_heading, self.en, "README.md is missing the Dependencies & Permissions heading")
        self.assertIn(ru_heading, self.ru, "README.ru.md is missing the Зависимости и разрешения heading")
        path = REPO_ROOT / "README_CN.md"
        self.assertTrue(path.is_file(), "README_CN.md must exist")
        cn = path.read_text(encoding="utf-8")
        self.assertIn(cn_heading, cn, "README_CN.md is missing the 依赖与权限 heading")

    def test_the_quickstart_command_blocks_are_zh(self):
        """A74 wave-3: the README_CN quickstart command blocks carry the ZH
        imperative (the RU README translates them too — own-language-primary);
        the four skill names stay verbatim inside each block."""
        cn = (REPO_ROOT / "README_CN.md").read_text(encoding="utf-8")
        quickstart = cn[cn.index("## 快速启动"):]
        blocks = re.findall(r"```text\n(.*?)```", quickstart, re.DOTALL)
        skill_blocks = [
            b for b in blocks
            if re.search(r"(init|manage|decommission|ground)-meta-project", b)
        ]
        self.assertEqual(
            len(skill_blocks), 4,
            "the quickstart must carry the four skill command blocks "
            "(init / manage / decommission / ground)",
        )
        for block in skill_blocks:
            with self.subTest(block=block.strip()[:40]):
                self.assertRegex(
                    block, r"[\u4e00-\u9fff]",
                    "the command block must be ZH — the ZH audience reads ZH "
                    "(the RU README translates these blocks too)",
                )
        joined = "\n".join(skill_blocks)
        for skill in (
            "init-meta-project", "manage-meta-project",
            "decommission-meta-project", "ground-meta-project",
        ):
            self.assertIn(skill, joined, f"the skill name {skill} stays verbatim")

    def test_the_recovery_prompt_is_zh_primary_with_an_en_gloss(self):
        """A74 wave-3: the own-language-primary pattern — the ZH README gives
        the ZH recovery prompt + the EN gloss and drops the RU gloss (an
        irrelevant gloss for a ZH audience). The ZH phrasing reuses the
        landing's resume prompt."""
        cn = (REPO_ROOT / "README_CN.md").read_text(encoding="utf-8")
        self.assertIn(
            "使用 ground-meta-project 恢复上下文。我们上次停在哪里，已经验证了什么，接下来做什么？",
            cn,
            "the recovery prompt must be ZH-primary, reusing the landing phrasing",
        )
        self.assertIn(
            "Recover the context via ground-meta-project",
            cn,
            "the EN gloss stays (the EN README gives EN + RU gloss; the ZH README gives ZH + EN)",
        )
        self.assertNotIn(
            "Восстанови контекст через ground-meta-project",
            cn,
            "the RU gloss must be dropped — irrelevant to a ZH audience",
        )

    def test_readme_cn_uses_the_natural_skill_counter(self):
        """A74 wave-3: 个 is the natural counter for 技能 — README_CN uses it
        and never the old 项 counter (harmonized across the ZH surfaces)."""
        cn = (REPO_ROOT / "README_CN.md").read_text(encoding="utf-8")
        self.assertNotIn("项技能", cn, "README_CN must use the natural 个技能 counter")
        self.assertIn("个技能", cn, "the natural counter 个技能 must be present")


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
        res = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8")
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


class TestLaneFDocumentsTellTheTruth(unittest.TestCase):
    """Lane F (plan 2026-12-16, wave 2): the documents tell the truth.

    F1: the Invisible Overlay is experimental — it keeps `AGENTS.md` and
    `.agents/` out of Git, but the scaffold also edits `.gitignore` and
    deploys `scripts/`, which stay visible. The landing (docs/index.html)
    carries no overlay or exclude wording in either dictionary (verified by
    search over overlay/оверлей/невидим/exclude/git-info/local-machine),
    so its part is a verified no-op and both dictionaries stay equal.
    F2: every relative markdown link outside a fenced code block of a
    packaged passport resolves on the distribution branch — the target must
    be covered by DIST_PATHS (the distribution carries no `.agents/team/`
    and no `.agents/project_knowledge/`, only `.agents/plugins`).
    F3: the Repository Inspection documentation states the distribution
    notice of a run inside the framework's own checkout, and keeps the
    CONTEXT_UNRESOLVED answer for a target repository.
    F5 (rework round 1, item 3): the release notes name what this
    Assignment closed — the lock-protocol defect and the restore defect,
    in the words of the plan's evidence table — and reference the plan by
    the absolute dev-branch URL (docs/superpowers/** is dev-only).
    """

    PASSPORTS = (
        REPO_ROOT / "AGENTS.md",
        REPO_ROOT / "templates" / "AGENTS.md",
        REPO_ROOT / "skills" / "init-meta-project" / "resources" / "AGENTS.md",
    )

    LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")

    def _unfenced(self, content: str) -> str:
        # The canonical badge block lives inside a fenced code block: it is
        # template text for downstream READMEs, not a live link of the
        # passport itself.
        return re.sub(r"^```.*?^```", "", content, flags=re.MULTILINE | re.DOTALL)

    def test_f1_overlay_promise_corrected_in_both_readmes(self):
        expectations = (
            (
                REPO_ROOT / "README.md",
                ("experimental", "stay visible", ".git/info/exclude"),
                ("keeping Git commits completely clean",),
            ),
            (
                REPO_ROOT / "README.ru.md",
                ("экспериментальн", "остаются видимыми", ".git/info/exclude"),
                ("кристально чистым",),
            ),
        )
        for path, needles, stale in expectations:
            with self.subTest(readme=path.name):
                text = path.read_text(encoding="utf-8")
                for needle in needles:
                    self.assertIn(
                        needle, text,
                        f"{path.name}: the corrected overlay promise must contain {needle!r}",
                    )
                for old in stale:
                    self.assertNotIn(
                        old, text,
                        f"{path.name}: the over-promise {old!r} must be gone",
                    )

    def test_f2_packaged_passport_links_resolve_on_distribution(self):
        from sync_dist_branch import DIST_PATHS

        entries = tuple(str(e).rstrip("/") for e in DIST_PATHS)
        for passport in self.PASSPORTS:
            content = self._unfenced(passport.read_text(encoding="utf-8"))
            for target in self.LINK_RE.findall(content):
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                rel = target.split("#")[0]
                if not rel:
                    continue
                norm = rel.lstrip("./")
                with self.subTest(passport=str(passport.relative_to(REPO_ROOT)), target=target):
                    self.assertTrue(
                        any(norm == e or norm.startswith(e + "/") for e in entries),
                        f"the relative link {target!r} does not resolve on the "
                        "distribution branch (DIST_PATHS); use an absolute "
                        "dev-branch URL for dev-only content",
                    )

    def test_f3_inspection_section_states_the_distribution_notice(self):
        for path in (REPO_ROOT / "README.md", REPO_ROOT / "README.ru.md"):
            with self.subTest(readme=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertIn(
                    "distribution_notice", text,
                    f"{path.name}: the inspection documentation must state the "
                    "distribution notice of a run inside the framework's own checkout",
                )
                self.assertIn(
                    "CONTEXT_UNRESOLVED", text,
                    f"{path.name}: the CONTEXT_UNRESOLVED answer for a target "
                    "repository must stay documented",
                )


    def test_f5_release_notes_name_the_closed_defects(self):
        # Rework round 1, item 3 (packet h-e8ab85950f96): the release notes
        # carry a short plain list of what this Assignment closed, in the
        # words of the plan's evidence table. The lock names the two
        # defects the packet singles out — the lock protocol (records lost
        # under concurrent writers) and the restore (reports restored while
        # the installed skill stays) — plus the section itself and the
        # absolute dev-branch reference to the plan (a relative link into
        # docs/superpowers/** would be dead on the distribution branch).
        text = (REPO_ROOT / "docs" / "release_notes_v1.0.0.md").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            "## Что закрыл внешний аудит",
            text,
            "the release notes must carry the closed-defects section",
        )
        self.assertIn(
            "Записи терялись при конкурентных писателях",
            text,
            "the lock-protocol defect must be named in the words of the "
            "plan's evidence table",
        )
        self.assertIn(
            "докладывал `restored`",
            text,
            "the restore defect must be named in the words of the plan's "
            "evidence table",
        )
        self.assertIn(
            "blob/dev/docs/superpowers/plans/2026-12-16-auditor-defects-before-1.0.0.md",
            text,
            "the plan reference must be the absolute dev-branch URL",
        )


# The dead-token invariant (W15 P2-2, the ruling h-d94b467921bc): the
# operational surfaces must never name the pre-promotion adapter path —
# the W15-P2-1 promotion (5fb9a06) moved the domain to the root adapters/.
DEAD_ADAPTER_PATH = "scripts/_adapters"
# The store citation family — Q6-excluded (the ruling's unchanged
# constraint): the dispatcher's serialized touch owns that text
# (blocks.json + dispatcher-loop.md + the mirror); the matrix/ directory
# is outside the glob by construction.
_STORE_CITATION_SUFFIX = "references/dispatcher-loop.md"


def _dead_token_hits(root: Path = REPO_ROOT) -> list:
    """Every operational-surface file carrying the dead token, repo-relative.

    The surfaces: AGENTS.md, hooks/README.md, the canonical skills tree
    (SKILL.md + references/*.md — the matrix/ directory is outside the
    glob) and the .agents/skills mirrors. The store citation family is
    skipped BY NAME (the Q6 exclusion — the ruling's literal surface list
    would otherwise scan the dispatcher's serialized text). Zero external
    dependencies; a missing directory globs as empty (the hermetic
    companion relies on it).
    """
    paths = [root / "AGENTS.md", root / "hooks" / "README.md"]
    for pattern in (
        "skills/**/SKILL.md",
        "skills/**/references/*.md",
        ".agents/skills/**/SKILL.md",
        ".agents/skills/**/references/*.md",
    ):
        paths.extend(sorted(root.glob(pattern)))
    hits = []
    for p in paths:
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if rel.endswith(_STORE_CITATION_SUFFIX):
            continue
        if DEAD_ADAPTER_PATH in p.read_text(encoding="utf-8"):
            hits.append(rel)
    return hits


class TestDeadTokenScan(unittest.TestCase):
    """W15 P2-2 (A67): the dead-token invariant — the operational surfaces
    must name the LIVE carrier path.

    HISTORY (the record): the W15-P2-1 promotion (5fb9a06) moved the adapter
    domain to the root adapters/; the P2-2 sweep (2026-12-24, the ruling
    h-d94b467921bc adopting the proposal) swept the 13 stale
    ``scripts/_adapters`` tokens from the 11 operational files + the
    weak_spots pointer — the per-site inventory is the GREEN report
    h-3bf822ce653f §1. The contract watched executing manually becomes the
    permanent invariant: the next stale-path introduction fails the battery
    instead of waiting for the next sweep.
    """

    def test_no_operational_surface_names_the_dead_adapter_path(self):
        self.assertEqual(
            _dead_token_hits(), [],
            "the operational surfaces (AGENTS.md, the skills trees, "
            "hooks/README.md) must name the LIVE carrier path "
            "(adapters/relay.py) — the dead ``scripts/_adapters`` token is "
            "the swept-away path (see the class docstring); the store "
            "citation family stays Q6-excluded (the dispatcher's "
            "serialized touch owns that text)",
        )

    def test_the_dead_token_scanner_sees_synthetic_stale_surfaces(self):
        """The hermetic adversarial companion — the RED proof that cannot
        replay against the live tree (the sweep already cleaned it): a
        stale fixture fires, the clean surfaces pass, and the Q6-excluded
        store-citation family is skipped BY CONSTRUCTION (the empty
        exclusion list that cannot rot)."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "skills" / "demo").mkdir(parents=True)
            (root / "skills" / "demo" / "SKILL.md").write_text(
                "push via `python scripts/_adapters/relay.py push`\n",
                encoding="utf-8",
            )
            (root / "skills" / "demo" / "references").mkdir()
            (root / "skills" / "demo" / "references" / "dispatcher-loop.md").write_text(
                "the store text mentions scripts/_adapters — Q6-excluded\n",
                encoding="utf-8",
            )
            (root / "hooks").mkdir()
            (root / "hooks" / "README.md").write_text(
                "the carrier: `python adapters/relay.py serve`\n",
                encoding="utf-8",
            )
            (root / "AGENTS.md").write_text("# passport\n", encoding="utf-8")
            self.assertEqual(
                _dead_token_hits(root),
                ["skills/demo/SKILL.md"],
                "the stale SKILL.md fires; the clean surfaces pass; the "
                "store-citation family is excluded by construction",
            )


if __name__ == "__main__":
    unittest.main()
