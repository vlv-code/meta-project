#!/usr/bin/env python3
"""Wave W3 (stable release 1.0.0): landing page invariants for docs/index.html.

Locks the GitHub Pages landing to the truth of the code:
- the hero version token equals templates/release_manifest.json framework_version;
- the hero and skills-section counts equal the skills/ filesystem and the
  packaging constant (tests.test_manifests_and_packaging.EXPECTED_SKILL_COUNT);
- every harness-count claim equals the --harness choices of hooks/install.py;
- the page loads no external resource beyond the set already loaded at the
  baseline commit 541ba05;
- every relative link resolves to a file shipped on the distribution branch
  (dev-only paths such as docs/superpowers/** must not be linked relatively).

Zero external dependencies: Python 3.10+ standard library only.
"""

from __future__ import annotations

import ast
import re
import tempfile
import unittest
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

from tests.test_manifests_and_packaging import EXPECTED_SKILL_COUNT

REPO_ROOT = Path(__file__).resolve().parents[1]
LANDING = REPO_ROOT / "docs" / "index.html"
RELEASE_MANIFEST = REPO_ROOT / "templates" / "release_manifest.json"
INSTALLER = REPO_ROOT / "hooks" / "install.py"

# External/loaded-resource allow-list: the exact resource set the page loaded
# at the baseline commit 541ba05 (same-origin favicon only; no script src,
# no img src, no CDN, no analytics).
ALLOWED_RESOURCE_URLS = {"logo.svg"}

# link rel values that make the browser fetch a resource. Metadata-only rels
# (canonical, alternate) never trigger a request and are not resources.
FETCHABLE_LINK_RELS = {
    "stylesheet", "icon", "shortcut icon", "apple-touch-icon",
    "preload", "prefetch", "preconnect", "dns-prefetch", "manifest",
}

# Distribution-branch-only content is excluded from docs/** by
# scripts/sync_dist_branch.py; a relative link through these directories is
# dead on main and must be an absolute dev-branch URL instead.
DEV_ONLY_DOC_DIRS = ("superpowers", "archive")

_VERSION_TOKEN_RE = re.compile(
    r"\bv?(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z.\-]+)?\b"
)

_EN_HARNESS_CLAIM_RE = re.compile(r"([0-9]+|[Ss]ix|[Ss]even)\s+harnesses")
_RU_HARNESS_CLAIM_RE = re.compile(
    r"([0-9]+|[Шш]есть|[Шш]ести|[Сс]емь|[Сс]еми)\s+харнес"
)
_EN_NUMBER_WORDS = {"six": 6, "seven": 7}
_RU_NUMBER_WORDS = {
    "шесть": 6, "шести": 6, "Шесть": 6, "Шести": 6,
    "семь": 7, "семи": 7, "Семь": 7, "Семи": 7,
}
_ZH_HARNESS_CLAIM_RE = re.compile(r"([0-9]+|[六七])\s*个运行环境")
_ZH_NUMBER_WORDS = {"六": 6, "七": 7}


def _landing_html() -> str:
    return LANDING.read_text(encoding="utf-8")


def _framework_version() -> str:
    import json

    data = json.loads(RELEASE_MANIFEST.read_text(encoding="utf-8"))
    version = data.get("framework_version")
    if not isinstance(version, str) or not version:
        raise AssertionError(
            f"templates/release_manifest.json carries no framework_version: {RELEASE_MANIFEST}"
        )
    return version


def _installer_harnesses() -> list[str]:
    """Harness ids the installer accepts, read from its single source:
    the ALL_HARNESSES literal that feeds the argparse --harness choices."""
    tree = ast.parse(INSTALLER.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "ALL_HARNESSES":
                    harnesses = ast.literal_eval(node.value)
                    if not isinstance(harnesses, list) or not harnesses:
                        raise AssertionError(
                            "ALL_HARNESSES in hooks/install.py must be a non-empty list"
                        )
                    return [str(h) for h in harnesses]
    raise AssertionError("ALL_HARNESSES assignment not found in hooks/install.py")


def _dq_i18n_values(html: str, key: str) -> list[str]:
    """Values of `key: "..."` entries of the inline I18N dictionary (double-quoted)."""
    return re.findall(rf"\b{re.escape(key)}:\s*\"([^\"]*)\"", html)


class TestLandingHeroNumbers(unittest.TestCase):
    """The hero counts and version must equal the code they describe."""

    def setUp(self):
        self.html = _landing_html()
        self.version = _framework_version()
        self.skill_count = self._skills_on_filesystem()
        self.eyebrows = _dq_i18n_values(self.html, "eyebrow")

    @staticmethod
    def _skills_on_filesystem() -> int:
        skills_dir = REPO_ROOT / "skills"
        return sum(
            1
            for d in skills_dir.iterdir()
            if d.is_dir() and (d / "SKILL.md").is_file()
        )

    def test_hero_version_matches_release_manifest(self):
        self.assertEqual(
            len(self.eyebrows),
            3,
            "hero.eyebrow must exist exactly three times in the I18N dictionary (en, ru and zh)",
        )
        for eyebrow in self.eyebrows:
            tokens = _VERSION_TOKEN_RE.findall(eyebrow)
            self.assertEqual(
                len(tokens),
                1,
                f"hero eyebrow must carry exactly one version token, got {tokens} in {eyebrow!r}",
            )
            self.assertEqual(
                tokens[0].lstrip("v"),
                self.version,
                f"hero version token {tokens[0]!r} must equal "
                f"templates/release_manifest.json framework_version {self.version!r}",
            )

    def test_static_hero_eyebrow_matches_dictionary(self):
        """The static (crawler-visible) hero text is the en dictionary value:
        one truth, no second drift-prone copy."""
        match = re.search(
            r'class="hero-eyebrow"[^>]*>([^<]+)</p>', self.html
        )
        self.assertIsNotNone(match, "static hero eyebrow paragraph not found")
        self.assertEqual(
            len(self.eyebrows),
            3,
            "hero.eyebrow must exist exactly three times in the I18N dictionary (en, ru and zh)",
        )
        self.assertIn(
            unescape(match.group(1)).strip(),
            [e.strip() for e in self.eyebrows],
            "static hero eyebrow text must equal the I18N en hero.eyebrow value",
        )

    def test_hero_skill_count_matches_skills_directory(self):
        self.assertEqual(
            len(self.eyebrows), 3, "hero.eyebrow must exist exactly three times (en, ru and zh)"
        )
        for eyebrow in self.eyebrows:
            claims = re.findall(r"(\d+)\s+(?:skills|скиллов|个技能)", eyebrow)
            self.assertEqual(
                claims,
                [str(self.skill_count)],
                f"hero eyebrow {eyebrow!r} must name {self.skill_count} skills",
            )
        rows = self.html.count('class="skill-row"')
        self.assertEqual(
            rows,
            EXPECTED_SKILL_COUNT,
            f"skills section must list {EXPECTED_SKILL_COUNT} skill rows "
            f"(tests.test_manifests_and_packaging.EXPECTED_SKILL_COUNT)",
        )
        self.assertEqual(
            self.skill_count,
            EXPECTED_SKILL_COUNT,
            "skills/ filesystem count drifted from EXPECTED_SKILL_COUNT",
        )
        filter_all = _dq_i18n_values(self.html, "filterAll")
        self.assertEqual(
            set(filter_all),
            {f"All ({self.skill_count})", f"Все ({self.skill_count})", f"全部 ({self.skill_count})"},
            f"skills filter tabs must read All ({self.skill_count}) / Все ({self.skill_count}) / 全部 ({self.skill_count})",
        )

    def test_linked_installation_guides_describe_full_package(self):
        """The dependency split belongs to the two linked guides."""
        expected = self.skill_count - 1
        for guide, wording, eleven in (
            ("README.md", r"other (eleven|\d+) require", "eleven"),
            ("README.ru.md", r"остальные (одиннадцать|\d+) требуют", "одиннадцать"),
        ):
            with self.subTest(guide=guide):
                self.assertIn(f"/blob/main/{guide}", self.html)
                content = (REPO_ROOT / guide).read_text(encoding="utf-8")
                claims = re.findall(wording, content)
                self.assertTrue(claims)
                for count in claims:
                    self.assertEqual(11 if count == eleven else int(count), expected)
                note = next(line for line in content.splitlines() if re.search(wording, line))
                for part in ("`sync-architecture`", "`scripts/`", "`templates/`"):
                    self.assertIn(part, note)

    def test_quickstart_prompts_install_whole_plugin_then_init_then_manage(self):
        start = self.html.index('id="quickstart"')
        end = self.html.index("</section>", start)
        quickstart = self.html[start:end]
        self.assertIn('id="manage"', quickstart)
        self.assertNotIn("data-step=", self.html)
        ids = ("install-prompt", "init-prompt", "manage-prompt")
        self.assertEqual(re.findall(r'data-copy="([^"]+)"', quickstart), list(ids))
        self.assertNotRegex(quickstart, r"git clone|npx skills add|hooks/install\.py|/SKILL\.md")
        for key, required in zip(ids, ("https://github.com/vlv-code/meta-project",
                                       "init-meta-project", "manage-meta-project")):
            match = re.search(
                rf'<p id="{key}" data-ru="([^"]+)" data-zh="([^"]+)">([^<]+)</p>',
                quickstart,
            )
            self.assertIsNotNone(match, key)
            ru, zh, en = match.groups()
            for prompt in (ru, zh, en):
                self.assertIn(required, prompt)
            if key == "install-prompt":
                self.assertIn("плагин", ru)
                self.assertIn("целиком", ru)
                self.assertIn("完整插件", zh)
                self.assertIn("full plugin", en)
            if key == "manage-prompt":
                self.assertIn("промпт", ru)
                self.assertIn("提示词", zh)
                self.assertIn("prompt", en)

    def test_team_setup_is_optional_in_both_languages(self):
        step = self.html.split('id="manage"', 1)[1].split('</h3>', 1)[0]
        self.assertIn("по желанию", step.lower())
        self.assertIn("optional", step.lower())

    def test_second_environment_registers_before_binding_roles(self):
        guide = self.html.split('id="connect"', 1)[1].split('</details>', 1)[0]
        instructions = re.search(r'<p data-ru="([^"]+)" data-zh="([^"]+)">([^<]+)</p>', guide)
        self.assertIsNotNone(instructions)
        for language, text in zip(("ru", "zh", "en"), instructions.groups()):
            with self.subTest(language=language):
                self.assertRegex(text, r"init-meta-project.*manage-meta-project")

    def test_resuming_work_identifies_the_role_before_grounding(self):
        start = self.html.index('id="capabilities"')
        memory = self.html[start:self.html.index("</section>", start)]
        manual, _, dispatcher = memory.partition('id="resume-dispatcher"')
        guidance = manual.split('data-copy="resume-prompt"')[0]
        for term in ("manage-meta-project", "промпт роли", "role prompt"):
            self.assertIn(term, guidance)
        for client in ("Antigravity", "ZCode"):
            self.assertIn(client, dispatcher)
        for section, prompt_id in ((manual, "resume-prompt"), (dispatcher, "dispatcher-prompt")):
            self.assertIn(f'data-copy="{prompt_id}"', section)
            match = re.search(
                rf'<p id="{prompt_id}" data-ru="([^"]+)" data-zh="([^"]+)">([^<]+)</p>',
                section,
            )
            self.assertIsNotNone(match)
            ru, zh, en = match.groups()
            for prompt in (ru, zh, en):
                self.assertIn("ground-meta-project", prompt)
                self.assertNotIn("relaunch-team", prompt)  # Do not replace every role chat.
            if section == manual:
                self.assertRegex(ru, r"рол\w*.*уточни.*ground-meta-project")
                self.assertRegex(zh, r"角色.*ground-meta-project")
                self.assertRegex(en, r"role.*ask.*ground-meta-project")
            else:
                self.assertIn("[название роли]", ru)
                self.assertIn("[角色名称]", zh)
                self.assertIn("[role name]", en)
                self.assertRegex(ru, r"промпт.*ground-meta-project")
                self.assertRegex(zh, r"提示词.*ground-meta-project")
                self.assertRegex(en, r"prompt.*ground-meta-project")

    def test_maintenance_distinguishes_plugin_update_from_project_update(self):
        for prompt_id, keyword in (
            ("tune-prompt", "tune-meta-project"),
            ("plugin-update-prompt", "https://github.com/vlv-code/meta-project"),
            ("update-prompt", "update-meta-project"),
        ):
            self.assertIn(f'data-copy="{prompt_id}"', self.html)
            match = re.search(
                rf'<p id="{prompt_id}" data-ru="([^"]+)" data-zh="([^"]+)">([^<]+)</p>',
                self.html,
            )
            self.assertIsNotNone(match)
            for prompt in match.groups():
                self.assertIn(keyword, prompt)
        self.assertLess(self.html.index('id="plugin-update-prompt"'), self.html.index('id="update-prompt"'))
        self.assertIn("agent-meta-guardian", self.html)


class TestLandingHarnessClaims(unittest.TestCase):
    """Every harness-count claim on the page equals the installer's choices."""

    def setUp(self):
        self.html = _landing_html()
        self.harnesses = _installer_harnesses()

    def test_harness_count_claims_match_installer(self):
        en_claims = _EN_HARNESS_CLAIM_RE.findall(self.html)
        self.assertTrue(
            en_claims,
            "no '<n> harnesses' claim found in docs/index.html",
        )
        for claim in en_claims:
            value = _EN_NUMBER_WORDS.get(claim.lower())
            if value is None:
                value = int(claim)
            self.assertEqual(
                value,
                len(self.harnesses),
                f"page claims {value} harnesses; hooks/install.py --harness "
                f"accepts {len(self.harnesses)}: {self.harnesses}",
            )
        ru_claims = _RU_HARNESS_CLAIM_RE.findall(self.html)
        self.assertTrue(
            ru_claims,
            "no '<n> харнесов' claim found in docs/index.html",
        )
        for claim in ru_claims:
            value = _RU_NUMBER_WORDS.get(claim)
            if value is None:
                value = int(claim)
            self.assertEqual(
                value,
                len(self.harnesses),
                f"page claims {value} харнесов; hooks/install.py --harness "
                f"accepts {len(self.harnesses)}: {self.harnesses}",
            )
        zh_claims = _ZH_HARNESS_CLAIM_RE.findall(self.html)
        self.assertTrue(
            zh_claims,
            "no '<n> 个运行环境' claim found in docs/index.html",
        )
        for claim in zh_claims:
            value = _ZH_NUMBER_WORDS.get(claim)
            if value is None:
                value = int(claim)
            self.assertEqual(
                value,
                len(self.harnesses),
                f"page claims {value} 个运行环境; hooks/install.py --harness "
                f"accepts {len(self.harnesses)}: {self.harnesses}",
            )

    def test_only_field_verified_clients_feature_in_chat_automation(self):
        for eyebrow in _dq_i18n_values(self.html, "eyebrow"):
            self.assertNotRegex(eyebrow, r"harnesses|харнес")
        self.assertNotRegex(self.html, r"Supported environments|Поддерживаемые среды|75\s*%")
        start = self.html.index('id="compatibility"')
        more = self.html.index('id="other-environments"', start)
        end = self.html.index('id="quickstart"', more)
        verified = self.html[start:more]
        others = self.html[more:end]
        ids = r'data-env="([a-z-]+)"'
        self.assertCountEqual(re.findall(ids, verified), ["antigravity", "zcode"])
        self.assertCountEqual(re.findall(ids, others), ["claude-code", "gemini", "copilot", "codex", "cursor"])
        for group, clients in (("untested", ["claude-code", "gemini", "copilot"]),
                               ("unconfirmed", ["codex", "cursor"])):
            row = re.search(rf'<div data-status="{group}">(.*?)</div>', others, re.DOTALL)
            self.assertIsNotNone(row)
            self.assertCountEqual(re.findall(ids, row.group(1)), clients)
        self.assertTrue(_EN_HARNESS_CLAIM_RE.search(others))
        self.assertTrue(_RU_HARNESS_CLAIM_RE.search(others))

    def test_chat_launch_distinguishes_automation_from_manual_fallback(self):
        launch = self.html.split('<div class="launch">', 1)[1].split("</div>", 1)[0]
        for client in ("Antigravity", "ZCode"):
            self.assertGreaterEqual(launch.count(client), 2)
        for word in ("Вручную", "Manually", "диспетчер", "dispatcher"):
            self.assertIn(word, launch)

    def test_configured_harnesses_and_linked_hook_instructions(self):
        """All harnesses appear on the landing and in the manual setup reference."""
        self.assertIn("/blob/main/hooks/README.md", self.html)
        guide = (REPO_ROOT / "hooks" / "README.md").read_text(encoding="utf-8")
        self.assertRegex(guide, r"python hooks/install\.py install --harness claude-code\b")
        matrix_ids = set(re.findall(r"^\| `([a-z-]+)` \|", guide, re.MULTILINE))
        configured = re.findall(r'data-env="([a-z-]+)"', self.html)
        self.assertCountEqual(configured, self.harnesses)
        for harness in self.harnesses:
            self.assertIn(harness, matrix_ids)


def _live_boundaries_present(repo_root: Path = REPO_ROOT) -> bool:
    """True when the live boundaries slice exists under ``repo_root``.

    The distribution mirror excludes ``.agents/`` by contract, so
    TestLandingZoneChecker — which parses the LIVE boundaries to compare
    against the docs island — can only run on a tree that carries them.
    The condition is a plain function so the guard itself is unit-testable
    (TestLandingZoneGuardCondition above); its dev-tree assertion is the
    anti-emasculation lock: where the slice exists the contract test runs.
    """
    return (repo_root / ".agents" / "project_knowledge" / "boundaries.md").is_file()


def _dev_tree_discriminator_present(repo_root: Path = REPO_ROOT) -> bool:
    """True when ``repo_root`` carries the dev-tree discriminator.

    The marker is ``docs/superpowers`` — the working-documents directory
    that scripts/sync_dist_branch.py excludes from every distribution build
    (DIST_EXCLUDE_PREFIXES, enforced by _is_dist_allowed), so neither
    construction of the mirror carries it: the CI sync-dist leg tests a
    synced main checkout (no docs/superpowers, no .agents), and
    scripts/dist_battery.py builds its scratch mirror through the same
    filter. Chosen by evidence (packet h-cb86e27e3051, item 2): NOT the
    file under test (boundaries.md), so deleting the slice leaves the lock
    RUNNING and RED — requirement (c); and NOT ``.git``, which the
    dist_battery mirror commits (commit_mirror) and the sync-dist checkout
    carries, so .git exists in the mirror's environment and would defeat
    the lock.
    """
    return (repo_root / "docs" / "superpowers").is_dir()


class TestLandingZoneGuardCondition(unittest.TestCase):
    """The mirror-guard condition function, tested in both directions.

    The dist mirror excludes .agents/ by contract, so TestLandingZoneChecker
    (which parses the LIVE boundaries) can only run where the slice exists.
    The condition is a plain function precisely so that this guard itself is
    unit-testable — and the dev-tree assertion below is the anti-emasculation
    lock: on this tree the guard must be True, so the contract test runs
    here and stays locked.
    """

    def test_absent_tree_yields_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(_live_boundaries_present(Path(tmp)))

    def test_partial_tree_without_the_slice_yields_false(self):
        # .agents/project_knowledge/ exists but boundaries.md does not:
        # still False — the guard keys on the file the checker actually
        # reads, not on the directory.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".agents" / "project_knowledge").mkdir(parents=True)
            self.assertFalse(_live_boundaries_present(root))

    def test_present_slice_yields_true(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            slice_path = root / ".agents" / "project_knowledge" / "boundaries.md"
            slice_path.parent.mkdir(parents=True)
            slice_path.write_text("# boundaries\n", encoding="utf-8")
            self.assertTrue(_live_boundaries_present(root))

    @unittest.skipUnless(
        _dev_tree_discriminator_present(),
        "dist mirror: the dev-tree discriminator (docs/superpowers) is absent "
        "— the lock applies to dev trees only",
    )
    def test_dev_tree_carries_the_live_boundaries(self):
        # Anti-emasculation lock (packet h-c3ed889f0f4e, item 1; made
        # mirror-safe by packet h-cb86e27e3051, item 2): on a dev tree the
        # condition must be True — the mirror guard is compatibility, not
        # emasculation. The skip rides the docs/superpowers discriminator,
        # NOT the file under test, so a dev tree whose boundaries.md
        # disappears still RUNS this lock and goes RED (requirement (c)).
        self.assertTrue(_live_boundaries_present())

    def test_discriminator_present_yields_true(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs" / "superpowers").mkdir(parents=True)
            self.assertTrue(_dev_tree_discriminator_present(root))

    def test_discriminator_absent_yields_false(self):
        # The mirror condition: a tree without the working-documents
        # directory (scripts/sync_dist_branch.py excludes docs/superpowers/
        # from every distribution build; the CI sync-dist leg tests a
        # synced main checkout) skips the lock instead of running it.
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(_dev_tree_discriminator_present(Path(tmp)))

    @unittest.skipUnless(
        _live_boundaries_present(),
        "the live slice is absent (mirror or a tree without it): the marker "
        "health check applies to dev-tree sessions only",
    )
    def test_dev_tree_carries_the_discriminator(self):
        # Marker health (packet h-cb86e27e3051, item 2): on a session whose
        # tree carries the live slice, the discriminator must ALSO be
        # present — otherwise the lock above would skip exactly where it
        # must run. Conditioned on the SLICE, not the marker, so the mirror
        # (slice absent) skips this too; and independent of the marker, so
        # a dev tree that loses docs/superpowers fails this test loudly
        # instead of silently disabling the lock.
        self.assertTrue(_dev_tree_discriminator_present())


@unittest.skipUnless(
    _live_boundaries_present(),
    "live .agents/project_knowledge/boundaries.md is absent (the dist mirror "
    "excludes .agents/ by contract): the island-vs-live comparison has no "
    "live zones to check against — runs on the dev tree",
)
class TestLandingZoneChecker(unittest.TestCase):
    """The landing zone checker must illustrate THIS repository's live policy.

    docs/index.html embeds a JSON island (``id="zone-policy-data"``) carrying:
    - the zone pattern lists exactly as scripts/check_boundaries.parse_boundaries
      parses them out of the live .agents/project_knowledge/boundaries.md;
    - a table of worked (path, zone) examples;
    - the sample-path presets the interactive checker renders as chips.
    The page's classifier evaluates those patterns, so every claim on the page
    is locked here to the real Python classifier against the real zones.
    """

    LIVE_BOUNDARIES = REPO_ROOT / ".agents" / "project_knowledge" / "boundaries.md"
    # check_boundaries.classify_path names the unmapped zone "black";
    # the landing calls the same zone "deny" (DEFAULT DENY verdict).
    ZONE_ALIASES = {"black": "deny"}

    REQUIRED_EXAMPLE_PATHS = (
        "SECURITY.md",
        "AGENTS.md",
        "LICENSE",
        ".gitignore",
        ".github/FUNDING.yml",
        ".github/ISSUE_TEMPLATE/config.yml",
        ".github/workflows/ci.yml",
        "docs/secrets.md",
        "scripts/check_boundaries.py",
        ".agents/handoffs/x.json",
        "templates/AGENTS.md",
        "templates/project_knowledge/boundaries.md",
    )

    def setUp(self):
        import json
        import sys

        self.html = _landing_html()
        scripts_dir = str(REPO_ROOT / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        from check_boundaries import classify_path, parse_boundaries

        self._classify_path = classify_path
        self.zones = parse_boundaries(self.LIVE_BOUNDARIES.read_text(encoding="utf-8"))
        match = re.search(
            r'<script[^>]*id="zone-policy-data"[^>]*>(.*?)</script>',
            self.html,
            re.DOTALL,
        )
        self.assertIsNotNone(
            match,
            'docs/index.html must embed a JSON island <script type="application/json" '
            'id="zone-policy-data"> with the live zone patterns, worked examples '
            "and checker presets",
        )
        self.data = json.loads(match.group(1))

    def _expected_zone(self, path: str) -> str:
        zone, _reason = self._classify_path(path, self.zones)
        return self.ZONE_ALIASES.get(zone, zone)

    def test_island_zone_patterns_equal_live_boundaries_parse(self):
        for zone in ("green", "yellow", "red"):
            self.assertEqual(
                self.data.get("zones", {}).get(zone),
                self.zones[zone],
                f"landing zone-pattern list '{zone}' must equal parse_boundaries() "
                f"of the live {self.LIVE_BOUNDARIES.relative_to(REPO_ROOT).as_posix()} — "
                "the page illustrates THIS repository's policy",
            )

    def test_worked_examples_match_the_real_classifier(self):
        examples = self.data.get("examples")
        self.assertIsInstance(
            examples, list, "the island must carry a worked-examples list"
        )
        self.assertGreaterEqual(
            len(examples), 12, "at least twelve worked examples are required"
        )
        paths = [example.get("path") for example in examples]
        for required in self.REQUIRED_EXAMPLE_PATHS:
            self.assertIn(
                required,
                paths,
                f"worked examples must cover {required} (review WRONG-1 row)",
            )
        declared_zones = set()
        for example in examples:
            path = example.get("path")
            zone = example.get("zone")
            with self.subTest(path=path):
                self.assertEqual(
                    self._expected_zone(path),
                    zone,
                    f"worked example {path!r} must be zone {self._expected_zone(path)!r} "
                    "per scripts/check_boundaries.classify_path on the live zones",
                )
            declared_zones.add(zone)
        self.assertEqual(
            declared_zones,
            {"green", "yellow", "red", "deny"},
            "worked examples must cover every zone including DEFAULT DENY",
        )

    def test_checker_presets_are_worked_examples(self):
        presets = self.data.get("presets")
        self.assertIsInstance(presets, list, "the island must carry checker presets")
        self.assertTrue(presets, "the checker needs at least one preset path")
        example_paths = {example.get("path") for example in self.data.get("examples", [])}
        for preset in presets:
            self.assertIn(
                preset,
                example_paths,
                f"checker preset {preset!r} must be one of the worked examples",
            )

    def test_classifier_is_pattern_driven_without_invented_rules(self):
        """classifyPath evaluates the island patterns; no hardcoded rule may
        invent a policy row the live boundaries.md does not have."""
        start = self.html.find("function classifyPath")
        self.assertGreaterEqual(start, 0, "classifyPath function not found on the page")
        end = self.html.find("\n      function ", start + 1)
        self.assertGreater(end, start, "could not delimit classifyPath body")
        body = self.html[start:end]
        for invented in ("secrets", "migrations", ".env"):
            self.assertNotIn(
                invented,
                body,
                f"classifyPath must not carry an invented '{invented}' rule — "
                "the live boundaries.md has no such pattern",
            )
        self.assertIn(
            "globToRegex(",
            body,
            "classifyPath must evaluate the island patterns through globToRegex",
        )
        self.assertIn(
            "ZONE_DATA",
            body,
            "classifyPath must read its zone patterns from the island data (ZONE_DATA)",
        )


class TestLandingResourcesAndLinks(unittest.TestCase):
    """No new external resources; relative links resolve on the dist branch."""

    def setUp(self):
        self.html = _landing_html()

    def _collect(self) -> tuple[list[str], list[str]]:
        resource_urls: list[str] = []
        hrefs: list[str] = []

        class Collector(HTMLParser):
            def handle_starttag(self, tag, attrs):
                d = dict(attrs)
                if tag in ("script", "img") and d.get("src"):
                    resource_urls.append(d["src"].strip())
                if tag == "link" and d.get("href"):
                    rels = (d.get("rel") or "").lower().split()
                    is_fetchable = not rels or any(r in FETCHABLE_LINK_RELS for r in rels)
                    if is_fetchable:
                        resource_urls.append(d["href"].strip())
                    hrefs.append(d["href"].strip())
                if tag == "a" and d.get("href"):
                    hrefs.append(d["href"].strip())

        parser = Collector()
        parser.feed(self.html)
        parser.close()
        return resource_urls, hrefs

    def test_no_external_resources_beyond_baseline(self):
        resource_urls, _ = self._collect()
        self.assertTrue(resource_urls, "resource link collection found nothing")
        for url in resource_urls:
            self.assertIn(
                url,
                ALLOWED_RESOURCE_URLS,
                f"docs/index.html loads {url!r}, which is not in the "
                f"baseline resource set {sorted(ALLOWED_RESOURCE_URLS)} "
                "(zero-external-request invariant)",
            )
            self.assertFalse(
                url.startswith(("http://", "https://", "//")),
                f"absolute resource URL {url!r} breaks the zero-external-request invariant",
            )

    def test_relative_links_resolve_on_distribution_branch(self):
        _, hrefs = self._collect()
        self.assertTrue(hrefs, "anchor collection found nothing")
        checked = 0
        for href in hrefs:
            if href.startswith(("http://", "https://", "mailto:", "data:")):
                continue
            target = href.split("#", 1)[0].strip()
            if not target or target == ".":
                continue
            resolved = (REPO_ROOT / "docs" / target).resolve()
            rel = resolved.relative_to(REPO_ROOT).as_posix()
            for dev_only in DEV_ONLY_DOC_DIRS:
                self.assertNotIn(
                    f"/docs/{dev_only}/",
                    "/" + rel,
                    f"relative link {href!r} points into docs/{dev_only}/**, "
                    "which is excluded from the distribution branch; use the "
                    "absolute dev-branch URL instead",
                )
            self.assertTrue(
                resolved.is_file(),
                f"relative link {href!r} does not resolve to a file shipped on "
                f"the distribution branch: {rel}",
            )
            checked += 1
        self.assertGreaterEqual(
            checked, 1, "no relative link was checked; the invariant is vacuous"
        )

    def test_landing_file_ends_with_newline(self):
        raw = LANDING.read_bytes()
        self.assertTrue(
            raw.endswith(b"\n"),
            "docs/index.html must end with a newline",
        )
        self.assertNotIn(
            b"\r\n",
            raw,
            "docs/index.html must use LF line endings",
        )


class TestLandingNewInList(unittest.TestCase):
    """Rework round 1, item 3 (Lane F5, packet h-e8ab85950f96); A73 wave-2
    widened it three ways: the "New in 1.0.0" list carries the same number
    of items in all three dictionaries — every ``hero.newN`` list item of
    the HTML resolves in the en, ru and zh dictionaries exactly once, and
    the counts are equal (the landing lock: every data-i18n key resolves,
    en equals ru equals zh).
    """

    LI_RE = re.compile(r'<li data-i18n-html="hero\.new(\d+)">')
    KEY_RE = re.compile(r'(?<![\w.])new(\d+):')

    def test_the_new_in_list_is_equal_in_all_three_dictionaries(self):
        html = LANDING.read_text(encoding="utf-8")
        li_keys = set(self.LI_RE.findall(html))
        dict_keys = self.KEY_RE.findall(html)
        self.assertGreaterEqual(
            len(li_keys), 1, "the new-in list is not vacuous"
        )
        for key in sorted(set(dict_keys)):
            with self.subTest(key="hero.new" + key):
                self.assertEqual(
                    dict_keys.count(key), 3,
                    "every hero.newN key must exist exactly three times in "
                    "the inline dictionaries — once in en, once in ru, once in zh",
                )
        self.assertEqual(
            li_keys, set(dict_keys),
            "every HTML list item resolves in the dictionaries and back",
        )


class TestLandingSections(unittest.TestCase):
    """A70 landing rework — the owner's review IS the spec.

    Locks the why-layer the owner asked for, in the 9-section order: the
    issues block (the owner's 6-row table, RU canonical verbatim + a faithful
    EN mirror), the hero copy (the owner's verbatim lead + subline), the
    concrete before/after example, the memory mechanics (the five slices,
    selective reading, opportunistic refresh, fingerprints, compaction
    restoration, the journal), the control discipline (triage/evidence,
    Circuit Breaker, hooks, drift), the solo-first team framing (the team
    optional + the route/chain disclosure) and the section ORDER (the
    why-layer sits between the hero and the quickstart). The owner's RU copy
    is canonical verbatim; the EN mirrors are faithful, not machine-literal.
    """

    def setUp(self):
        self.html = _landing_html()

    def _section(self, anchor: str) -> str:
        """The chunk from an anchor id to the section end — a clean RED
        (assertIn, not IndexError) when the section does not exist yet."""
        self.assertIn(
            f'id="{anchor}"', self.html,
            f'the landing must carry a section with id="{anchor}" '
            "(the owner's 9-section plan)",
        )
        start = self.html.index(f'id="{anchor}"')
        return self.html[start:self.html.index("</section>", start)]

    def _both(self, section: str, ru: str, en: str, where: str) -> None:
        with self.subTest(where=where):
            self.assertIn(ru, section, f"RU copy missing: {ru!r}")
            self.assertIn(en, section, f"EN mirror missing: {en!r}")

    def test_the_issues_block_is_the_owner_table_in_both_languages(self):
        section = self._section("problems")
        self._both(section, "Обычная работа с ИИ",
                   "Working with AI the usual way", "header-left")
        self._both(section, "С Meta-Project", "With Meta-Project", "header-right")
        rows = (
            ("Новый чат — заново объясняешь проект",
             "A new chat — explain the project from scratch"),
            ("Агент восстанавливает состояние из репозитория",
             "The agent restores the state from the repository"),
            ("Агент повторяет прошлые ошибки",
             "The agent repeats past mistakes"),
            ("Проверенные решения сохраняются в журнале",
             "Verified solutions are kept in the journal"),
            ("Контекст забивается документацией",
             "Context fills up with documentation"),
            ("Знания подгружаются по необходимости",
             "Knowledge loads on demand"),
            ("Агент начинает чинить предполагаемую причину",
             "The agent starts fixing an assumed cause"),
            ("Сначала проверяет гипотезу",
             "It verifies the hypothesis first"),
            ("Агент случайно меняет критичный файл",
             "The agent accidentally edits a critical file"),
            ("Хуки проверяют полномочия",
             "Hooks check the permissions"),
            ("При смене модели теряется история работы",
             "Switching models loses the work history"),
            ("Знания остаются в проекте",
             "The knowledge stays in the project"),
        )
        for ru, en in rows:
            self._both(section, ru, en, ru[:24])

    def test_the_hero_lead_carries_the_owner_copy(self):
        lead = re.search(
            r'<p class="lead"[^>]*data-ru="([^"]+)"[^>]*>([^<]+)</p>', self.html
        )
        self.assertIsNotNone(lead, "the hero lead paragraph was not found")
        ru, en = lead.groups()
        for phrase in ("помнит принятые решения", "учитывает прошлые ошибки"):
            self.assertIn(phrase, ru, f"the owner's RU lead phrase is missing: {phrase!r}")
        for phrase in ("remembers accepted decisions", "learns from past mistakes"):
            self.assertIn(phrase, en, f"the EN lead mirror is missing: {phrase!r}")
        sub = re.search(
            r'<p class="lead-sub"[^>]*data-ru="([^"]+)"[^>]*>([^<]+)</p>', self.html
        )
        self.assertIsNotNone(sub, "the hero subline paragraph was not found")
        sru, sen = sub.groups()
        self.assertIn("Знания хранятся в вашем репозитории", sru)
        self.assertIn("stored in your repository", sen)
        self.assertIn("verified through Git", sen)

    def test_the_before_after_section_is_a_grounded_scenario(self):
        section = self._section("example")
        self.assertIn("«Продолжи разбор дублей в заказах»", section)
        self.assertIn("duplicate orders", section)
        self.assertIn("tasks.md", section)
        self._both(section, "Без записей о задаче", "Without a task record", "without")
        self._both(section, "С Meta-Project", "With Meta-Project", "with")

    def test_the_memory_section_discloses_the_mechanics(self):
        section = self._section("capabilities")
        for ru, en, where in (
            ("пять срезов", "five slices", "slices"),
            ("читает только нужный срез", "reads only the relevant slice", "selective"),
            ("по ходу работы", "as it works", "opportunistic-refresh"),
            ("отпечатки", "fingerprints", "fingerprints"),
            ("ground-meta-project", "ground-meta-project", "compaction-restoration"),
            ("observations.md", "observations.md", "journal"),
        ):
            with self.subTest(where=where):
                self.assertIn(ru, section, f"RU memory term missing: {ru!r}")
                self.assertIn(en, section, f"EN memory term missing: {en!r}")

    def test_the_control_section_discloses_the_discipline(self):
        section = self._section("zones")
        for ru, en, where in (
            ("triage-incident", "triage-incident", "triage"),
            ("Circuit Breaker", "Circuit Breaker", "circuit-breaker"),
            ("доказательства", "evidence", "evidence"),
            ("хуки", "hooks", "hooks"),
            ("ground-meta-project", "ground-meta-project", "drift"),
        ):
            with self.subTest(where=where):
                self.assertIn(ru, section, f"RU control term missing: {ru!r}")
                self.assertIn(en, section, f"EN control term missing: {en!r}")

    def test_the_team_section_is_solo_first(self):
        section = self._section("team")
        self._both(section, "не обязательна", "optional", "team-optional")
        for term in ("route", "chain"):
            self.assertIn(term, section, f"the {term} mode disclosure is missing")

    def test_the_why_layer_sits_between_the_hero_and_the_quickstart(self):
        anchors = (
            'class="hero"', 'id="problems"', 'id="example"', 'id="capabilities"',
            'id="zones"', 'id="team"', 'id="compatibility"', 'id="quickstart"',
            'id="maintenance"',
        )
        positions = []
        for anchor in anchors:
            self.assertIn(anchor, self.html, f"the landing must carry {anchor}")
            positions.append(self.html.index(anchor))
        self.assertEqual(
            positions, sorted(positions),
            "the 9-section order is broken (the why-layer must precede the install)",
        )


class TestLandingZhI18n(unittest.TestCase):
    """A73 wave-2: the ZH (zh-CN) i18n dimension of the landing page.

    The zh layer mirrors the existing EN/RU mechanism: every data-ru
    element carries a data-zh sibling (the switcher JS renders
    ``el.dataset[lang]``), the languages dictionary carries a zh block
    with the en/ru key set, the switcher offers 中文, the lang resolution
    accepts "zh", and the install prompt has a zh branch. The locks are
    adversarial: a missing or empty data-zh, a dropped zh dictionary key,
    a non-Chinese data-zh value, or a structurally broken attribute (a
    stray quote) fails loudly.
    """

    _RU_ATTR_RE = re.compile(r'data-ru="[^"]*"')
    _ZH_ATTR_RE = re.compile(r'data-zh="[^"]*"')
    _PAIR_RE = re.compile(r'data-ru="[^"]*" data-zh="[^"]*"')

    DICT_KEYS = (
        "title", "eyebrow", "filterAll", "new1", "new2", "new3",
        "copied", "copyManually", "verdict", "empty",
        "green", "yellow", "red", "deny",
    )

    def setUp(self):
        self.html = _landing_html()

    def _dict_block(self, lang: str) -> str:
        """The brace-matched `languages.<lang> {...}` block of the dictionary."""
        base = self.html.find("const languages = {")
        self.assertGreaterEqual(base, 0, "the languages dictionary was not found")
        m = re.search(rf"\b{lang}: \{{", self.html[base:])
        self.assertIsNotNone(m, f"the languages dictionary has no {lang} block")
        start = base + m.end() - 1
        depth = 0
        for i in range(start, len(self.html)):
            ch = self.html[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return self.html[start:i + 1]
        self.fail(f"unbalanced braces in the languages.{lang} block")

    def test_every_data_ru_element_also_carries_data_zh(self):
        ru_count = len(self._RU_ATTR_RE.findall(self.html))
        zh_count = len(self._ZH_ATTR_RE.findall(self.html))
        pair_count = len(self._PAIR_RE.findall(self.html))
        self.assertGreater(ru_count, 0, "the data-ru surface is vacuous")
        self.assertEqual(
            ru_count, zh_count,
            f"every data-ru element must carry a data-zh sibling: "
            f"{ru_count} data-ru vs {zh_count} data-zh",
        )
        self.assertEqual(
            pair_count, ru_count,
            f"every data-ru must be immediately followed by its data-zh "
            f"(the authoring convention): {pair_count} adjacent pairs vs "
            f"{ru_count} data-ru",
        )

    def test_the_zh_attributes_survive_html_parsing(self):
        """Adversarial (stray quote / missing / empty / non-Chinese): an
        HTMLParser walk catches structural divergence — the parsed element
        count must equal the raw regex count, and every parsed data-zh must
        be non-empty and carry at least one CJK character."""
        class Walker(HTMLParser):
            def __init__(self):
                super().__init__(convert_charrefs=True)
                self.pairs = []

            def handle_starttag(self, tag, attrs):
                d = dict(attrs)
                if "data-ru" in d or "data-zh" in d:
                    self.pairs.append((d.get("data-ru"), d.get("data-zh")))

        walker = Walker()
        walker.feed(self.html)
        walker.close()
        ru_count = len(self._RU_ATTR_RE.findall(self.html))
        self.assertEqual(
            len(walker.pairs), ru_count,
            "the parsed data-ru/data-zh element count diverges from the raw "
            "count — an attribute is structurally broken (a stray quote?)",
        )
        for ru, zh in walker.pairs:
            self.assertIsNotNone(ru)
            self.assertIsNotNone(zh, f"element with data-ru={ru!r} has no parsed data-zh")
            self.assertTrue(
                zh.strip(), f"empty data-zh on the element with data-ru={ru!r}"
            )
            self.assertRegex(
                zh, r"[\u4e00-\u9fff]",
                f"data-zh={zh!r} carries no CJK character — it is not Chinese",
            )

    def test_languages_dictionary_carries_a_zh_block_with_key_parity(self):
        for lang in ("en", "ru", "zh"):
            with self.subTest(lang=lang):
                block = self._dict_block(lang)
                for key in self.DICT_KEYS:
                    self.assertEqual(
                        len(re.findall(rf"\b{key}:", block)), 1,
                        f"languages.{lang} must carry the key {key!r} exactly "
                        "once (recursive key parity with the other languages)",
                    )

    def test_zh_switcher_button_and_lang_resolution_accept_zh(self):
        self.assertIn(
            '<button data-lang="zh" aria-pressed="false" lang="zh-CN">中文</button>',
            self.html,
            "the language switcher must offer the 中文 button",
        )
        self.assertIn('stored === "zh"', self.html, "localStorage must accept zh")
        self.assertIn('requested === "zh"', self.html, "?lang= must accept zh")
        self.assertIn(
            'startsWith("zh")', self.html,
            "navigator.language must resolve a zh* locale to zh",
        )

    def test_install_prompt_has_a_zh_branch(self):
        slot = "我当前的运行环境"
        self.assertIn(
            f'text.replace("{slot}", name)',
            self.html,
            "the install prompt must have a zh branch injecting the env name",
        )
        self.assertRegex(
            self.html,
            rf'data-zh="[^"]*{re.escape(slot)}[^"]*"',
            f"the zh install prompt must carry the env slot {slot!r}",
        )

    def test_the_landing_uses_the_natural_skill_counter(self):
        """A74 wave-3: 个 is the natural counter for 技能 — harmonized with
        README_CN (the old 项 counter is gone from every ZH surface)."""
        self.assertNotIn(
            "项技能", self.html,
            "the landing must use the natural 个技能 counter "
            "(the README_CN harmonization)",
        )
        self.assertIn(
            "12 个技能", self.html,
            "the zh eyebrow and the skills heading use 12 个技能",
        )

    def test_data_zh_href_points_at_readme_cn_where_a_cn_guide_exists(self):
        """The two doc links whose CN guide exists (README_CN.md) carry a
        data-zh-href; the links without a CN guide keep the EN fallback."""
        zh_hrefs = re.findall(r'data-zh-href="([^"]+)"', self.html)
        self.assertEqual(
            len(zh_hrefs), 2,
            "exactly two links have a CN guide to point at (README_CN.md)",
        )
        for href in zh_hrefs:
            self.assertIn("README_CN.md", href)
        self.assertIn(
            'lang === "zh" && el.dataset.zhHref',
            self.html,
            "the href switcher must render data-zh-href only for zh and only when present",
        )


if __name__ == "__main__":
    unittest.main()
