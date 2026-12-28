"""
Wave U, lane U3 — the stored-prompt re-sync mechanism
(plan docs/superpowers/plans/2026-12-07-wave-u-interaction-topologies.md,
sections 3.7 and 6).

A launched chat sees only its own stored `.agents/team/<role>/system_prompt.md`
(`skills/manage-meta-project/references/session-launch.md`, step 1), and no
step regenerated those files after a template edit: on 2026-12-08 all eight
stored prompts predated rule 5, and Step 175 synced them by hand. From this
lane on the mechanism is the only sanctioned way — a hand edit is forbidden.

The oracle for "in sync" is one verdict (W9 ruling 1): `prompt_drift`
below. The drift lock of Step 175 (`tests.test_wave_s_contracts`) defers
to it and the launch precondition (`session-launch.md`, precondition 6)
runs the check — so the mechanism, the contract test and the launch gate
can never disagree. Exact match: a stored rule equals the template rule
modulo the placeholder substitutions; the role's own words are findings
unless they sit in a marked `local-additions` block.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import tests.test_wave_s_contracts as wave_s_contracts
from scripts import sync_templates

_drift = wave_s_contracts._drift
SYNC_SCRIPT = REPO_ROOT / "scripts" / "sync_templates.py"
REAL_TEMPLATE = REPO_ROOT / "templates" / "team" / "system_prompt.md"
REAL_PROMPTS = sorted((REPO_ROOT / ".agents" / "team").glob("*/system_prompt.md"))
ROLE_DIR = "agent-dev-lead"
PROMPT = f".agents/team/{ROLE_DIR}/system_prompt.md"
NEW_RULE = (
    "15. **Interaction Mode:** Read the mode for `{{ROLE_ID}}` from the first packet.\n"
)
# W9 ruling 2: the sanctioned home of a role's own words — a marked block.
# Standalone, the block sits below its rule: the begin marker (a non-
# indented line) ends the rule for the reading, so the block's lines carry
# no rule words and land in the rule's tail, which the merge keeps verbatim.
# An inline span (begin ... end on one line) is stripped before the rules
# are read. The reading itself lives in scripts/sync_templates.py.
MARKER_BEGIN = "<!-- local-additions: begin -->"
MARKER_END = "<!-- local-additions: end -->"


def _fp(words):
    """The test-side recomputation of a marker fingerprint — it pins the
    normalization contract: sha256 of the space-joined words, first 12 hex
    (the matrix idiom, W9 ruling 6)."""
    return hashlib.sha256(" ".join(words).encode("utf-8")).hexdigest()[:12]


def _without_marker(text: str) -> str:
    """The text without its header marker block — the test-side companion
    of the stamp. The pins that compare the artifact keep comparing the
    rules and the body; the marker itself has its own pins."""
    lines = text.split("\n")
    start = next(
        (i for i, line in enumerate(lines) if line.startswith("<!-- prompt-template:")),
        None,
    )
    if start is None:
        return text
    end = next(
        (i for i in range(start + 1, len(lines)) if lines[i].strip() == "-->"), None
    )
    if end is None:
        return text
    return "\n".join(lines[:start] + lines[end + 1 :])

ACTOR = "acme/app::zcode::zc-main::agent-dev-lead"
VALUES = {
    "ROLE_TITLE": "agent-dev-lead (Lead Developer)",
    "ACTOR_ID": ACTOR,
    "ROLE_ID": "agent-dev-lead",
    "HARNESS_ID": "zcode",
    "INSTALLATION_ID": "zc-main",
    "ROLE_SCOPE": "Core utilities and scripts",
    "ROLE_SKILLS": "- `clean-code`\n- `python-pro`",
    "GREEN_ZONE_ACTIONS": "Feature implementation",
    "YELLOW_ZONE_ACTIONS": "Skills logic",
    "RED_ZONE_ACTIONS": "CI/CD workflows",
}

RULE_1 = "1. **User-Driven Passivity:** Act strictly upon direct user requests.\n"
RULE_2 = "2. **Definition of Done:** Close the task silently:\n"
STEP_A = (
    "   - *Step A (Architecture Sync):* Write the log to "
    "`.agents/team/{{ROLE_ID}}/profile.md`.\n"
)
STEP_B = "   - *Step B (Telemetry Closeout):* Add one entry under `{{ACTOR_ID}}`.\n"
RULE_3 = "3. **Target State Audit:** Ask who authoritatively owns this state.\n"
RULE_4 = (
    "4. **Role and Qualified Identity Invariance:** You operate under "
    "`{{ACTOR_ID}}`, registered in `.agents/meta-project.json`.\n"
)
TEMPLATE = (
    "# Initial System Prompt: {{ROLE_TITLE}} (`{{ACTOR_ID}}`)\n"
    "\n"
    "You are a specialized repository agent: **{{ROLE_TITLE}}** with actor "
    "identity `{{ACTOR_ID}}` (logical role: `{{ROLE_ID}}`, harness: "
    "`{{HARNESS_ID}}::{{INSTALLATION_ID}}`).\n"
    "Your product scope: {{ROLE_SCOPE}}.\n"
    "\n"
    "---\n"
    "\n"
    "## Connected Skills Stack\n"
    "{{ROLE_SKILLS}}\n"
    "\n"
    "## Authority Boundaries and Decision Making\n"
    "- **Green Zone (autonomous):** {{GREEN_ZONE_ACTIONS}}\n"
    "- **Yellow Zone (mandatory verification required):** {{YELLOW_ZONE_ACTIONS}}\n"
    "- **Red Zone (requires direct user confirmation):** {{RED_ZONE_ACTIONS}}\n"
    "\n"
    "---\n"
    "\n"
    "## Systemic Rules and Behavioral Regulations\n"
    + RULE_1
    + RULE_2
    + STEP_A
    + STEP_B
    + RULE_3
    + RULE_4
)
# The template as it was before rule 2 existed: three rules, their own numbering.
OLD_TEMPLATE = (
    TEMPLATE.split("## Systemic Rules", 1)[0]
    + "## Systemic Rules and Behavioral Regulations\n"
    + RULE_1
    + RULE_3.replace("3. **", "2. **")
    + RULE_4.replace("4. **", "3. **")
)


def _render(template: str = TEMPLATE) -> str:
    """The ideal stored prompt: every placeholder filled from VALUES."""
    for name, value in VALUES.items():
        template = template.replace("{{" + name + "}}", value)
    return template


def _bytes(text: str, eol: str = "\n") -> bytes:
    return text.replace("\n", eol).encode("utf-8")


def _rule_blocks(lines):
    """(start, end) of every rule: its heading and the lines under it."""
    blocks = []
    for index, line in enumerate(lines):
        if re.match(r"^\d+\. \*\*", line):
            if blocks:
                blocks[-1] = (blocks[-1][0], index)
            blocks.append((index, len(lines)))
    return blocks


def _mutate(text: str, seed: int) -> str:
    """One drift of a stored prompt, chosen by the seed."""
    rng = random.Random(seed)
    lines = text.splitlines(keepends=True)
    heads = [i for i, line in enumerate(lines) if re.match(r"^\d+\. \*\*", line)]
    choice = seed % 7
    if choice == 0:  # a dropped rule with its continuation lines
        start = rng.choice(heads)
        end = start + 1
        while end < len(lines) and lines[end][:1] in (" ", "\t"):
            end += 1
        del lines[start:end]
    elif choice == 1:  # shifted numbering, never back onto the same number
        i = rng.choice(heads)
        current = int(re.match(r"^(\d+)", lines[i]).group(1))
        lines[i] = re.sub(
            r"^\d+", str(rng.choice([n for n in range(1, 10) if n != current])), lines[i], count=1
        )
    elif choice == 2:  # a changed word inside a rule that has no placeholder
        plain = [i for i in heads if VALUES["ACTOR_ID"] not in lines[i]]
        i = rng.choice(plain)
        words = lines[i].split()
        k = rng.randrange(len(words))
        words[k] = (words[k] + "ish") if words[k].isalpha() else "zz"
        lines[i] = " ".join(words) + "\n"
    elif choice == 3:  # a dropped continuation line
        body = [i for i, line in enumerate(lines) if line[:1] in (" ", "\t")]
        del lines[rng.choice(body)]
    elif choice == 4:  # a clause of the role's own: a finding since W9 ruling 1
        i = rng.choice(heads)
        lines[i] = lines[i].rstrip("\n") + " In this repository first.\n"
    elif choice == 5:  # two neighbouring rules swapped, numbering included
        blocks = _rule_blocks(lines)
        first = rng.randrange(len(blocks) - 1)
        (a, b), (c, d) = blocks[first], blocks[first + 1]
        lines[a:d] = lines[c:d] + lines[a:b]
    else:  # a rule pasted twice
        blocks = _rule_blocks(lines)
        a, b = rng.choice(blocks)
        lines[a:a] = lines[a:b]
    return "".join(lines)


class TestStoredPromptSync(unittest.TestCase):
    """`python scripts/sync_templates.py --check|--write --prompts`."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="u3-prompt-sync-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _repo(self, stored=None, template=TEMPLATE, eol="\n", with_template=True):
        """`stored` maps a role directory to its prompt text ({} = none);
        the default is one prompt that is a faithful render of the template."""
        if with_template:
            canonical = self.root / "templates" / "team"
            canonical.mkdir(parents=True)
            (canonical / "system_prompt.md").write_bytes(_bytes(template, eol))
        prompts = {ROLE_DIR: _render(template)} if stored is None else stored
        for role_dir, text in prompts.items():
            if text is None:
                continue
            path = self.root / ".agents" / "team" / role_dir / "system_prompt.md"
            path.parent.mkdir(parents=True)
            path.write_bytes(_bytes(text, eol))
        return self.root

    def _run(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = sync_templates.main(["--repo-root", str(self.root), *args])
        return rc, out.getvalue(), err.getvalue()

    def _stored(self, role_dir=ROLE_DIR) -> bytes:
        return (self.root / ".agents" / "team" / role_dir / "system_prompt.md").read_bytes()

    def _text(self, role_dir=ROLE_DIR) -> str:
        return self._stored(role_dir).decode("utf-8").replace("\r\n", "\n")

    # --- check -------------------------------------------------------------

    def test_in_sync_prompts_pass_the_check(self):
        self._repo()
        rc, out, err = self._run("--check", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("Stored role prompts: 0 drift detected.", out)

    def test_check_names_the_file_and_the_missing_rule_and_writes_nothing(self):
        drifted = _render(TEMPLATE.replace(RULE_4, ""))
        self._repo(stored={ROLE_DIR: drifted})
        rc, out, err = self._run("--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn(
            f"[FAIL] {PROMPT}: rule 4 \"Role and Qualified Identity Invariance\" is missing",
            err,
        )
        self.assertEqual(self._stored(), _bytes(drifted))

    # --- write: whole rules --------------------------------------------------

    def test_write_appends_a_missing_rule_with_its_placeholders_filled(self):
        self._repo(stored={ROLE_DIR: _render(TEMPLATE.replace(RULE_4, ""))})
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        rendered = RULE_4.replace("{{ACTOR_ID}}", ACTOR)
        self.assertTrue(self._text().endswith(rendered))
        self.assertNotIn("{{", self._text())
        self.assertIsNone(_drift(TEMPLATE, self._text()))
        self.assertIn('inserted rule 4 "Role and Qualified Identity Invariance" (1 line)', out)

    def test_write_inserts_a_rule_in_the_middle_and_renumbers_the_rest(self):
        # The Step 175 shape: the template gained rule 2 and every later rule
        # moved down by one. The result must be the ideal render, byte for byte.
        self._repo(stored={ROLE_DIR: _render(OLD_TEMPLATE)})
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(_without_marker(self._text()), _render(TEMPLATE))
        self.assertIn('inserted rule 2 "Definition of Done" (3 lines)', out)
        self.assertIn('renumbered rule 3 "Target State Audit" from 2', out)
        self.assertIn(
            'renumbered rule 4 "Role and Qualified Identity Invariance" from 3', out
        )

    def test_a_marked_role_clause_survives_a_template_amendment(self):
        # W9 ruling 2: the role's own clause lives in a marked block below
        # its rule. The verdict excludes the block, the merge rebuilds the
        # rule line from the template's words and keeps the tail verbatim.
        amended = TEMPLATE.replace("Ask who authoritatively", "Ask first who authoritatively")
        stored = _render(TEMPLATE).replace(
            "owns this state.\n",
            "owns this state.\n"
            + MARKER_BEGIN
            + "\n(In this repository today.)\n"
            + MARKER_END
            + "\n",
        )
        self._repo(stored={ROLE_DIR: stored}, template=amended)
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn(
            "3. **Target State Audit:** Ask first who authoritatively owns this state.",
            self._text(),
        )
        self.assertIn("(In this repository today.)", self._text())
        self.assertIn(MARKER_BEGIN, self._text())
        self.assertIn(MARKER_END, self._text())
        self.assertIsNone(_drift(amended, self._text()))
        self.assertIn('rule 3 "Target State Audit": added "first"', out)

    def test_an_unmarked_role_clause_is_a_conflict_and_the_write_refuses(self):
        # W9 ruling 1: exact match. The clause the subsequence lock used to
        # pass invisibly is a conflict now: the check names the lost template
        # word, the write refuses rather than silently keep or silently drop
        # the clause, and the file stays as it is — an unmarked local
        # addition is the operator's decision (mark it or drop it).
        amended = TEMPLATE.replace("Ask who authoritatively", "Ask first who authoritatively")
        stored = _render(TEMPLATE).replace(
            "Ask who authoritatively owns this state.",
            "Ask who authoritatively owns this state. In this repository today.",
        )
        self._repo(stored={ROLE_DIR: stored}, template=amended)
        rc, out, err = self._run("--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn(
            'rule 3 "Target State Audit" lost or changed template words: first', err
        )
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertEqual(self._stored(), _bytes(stored))
        self.assertIn("left as", err)

    def test_a_stored_clause_in_the_way_of_an_amendment_is_replaced_and_reported(self):
        # Both sides changed the same spot: the template wording wins and the
        # dropped clause is named in the output, never lost silently.
        amended = TEMPLATE.replace(
            "Ask who authoritatively owns this state.",
            "Ask who authoritatively owns this state. Name where it persists.",
        )
        stored = _render(TEMPLATE).replace(
            "Ask who authoritatively owns this state.",
            "Ask who authoritatively owns this state. In this repository first.",
        )
        self._repo(stored={ROLE_DIR: stored}, template=amended)
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn(
            "Ask who authoritatively owns this state. Name where it persists.",
            self._text(),
        )
        self.assertIn(
            'replaced "In this repository first." with "Name where it persists."', out
        )

    def test_a_changed_stored_word_is_replaced_not_duplicated(self):
        # Measured 2026-12-08 in agent-quality-guardian-zc: "authoratively".
        self._repo(stored={ROLE_DIR: _render(TEMPLATE).replace("authoritatively", "authoratively")})
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(self._text().count("authoritatively owns"), 1)
        self.assertNotIn("authoratively", self._text())
        self.assertIn('replaced "authoratively" with "authoritatively"', out)

    def test_a_renamed_rule_title_is_taken_from_the_template(self):
        renamed = TEMPLATE.replace("**Target State Audit:**", "**Target State Owner:**")
        self._repo(stored={ROLE_DIR: _render(TEMPLATE)}, template=renamed)
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("3. **Target State Owner:** Ask who", self._text())
        self.assertNotIn("Target State Audit", self._text())
        self.assertIsNone(_drift(renamed, self._text()))

    # --- write: continuation lines -------------------------------------------

    def test_a_new_labelled_step_lands_after_its_predecessor(self):
        step_c = "   - *Step C (Observations):* Log the quirk for `{{ROLE_ID}}`.\n"
        grown = TEMPLATE.replace(STEP_B, step_c + STEP_B)
        self._repo(stored={ROLE_DIR: _render(TEMPLATE)}, template=grown)
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        markers = (
            "*Step A (Architecture Sync):*",
            step_c.replace("{{ROLE_ID}}", "agent-dev-lead").strip(),
            "*Step B (Telemetry Closeout):*",
        )
        positions = [self._text().index(marker) for marker in markers]
        self.assertEqual(positions, sorted(positions))
        self.assertIsNone(_drift(grown, self._text()))

    def test_an_amended_step_is_merged_in_place_and_a_marked_role_step_is_kept(self):
        # Step B gained a word; the role added a step of its own below it,
        # in a marked block (W9 ruling 2 — the sanctioned home of the role's
        # own words). The merge rebuilds the step line from the template's
        # words and keeps the block verbatim.
        grown = TEMPLATE.replace(STEP_B, STEP_B.replace("Add one entry", "Add exactly one entry"))
        own_step = "   - Keep a private scratch list.\n"
        stored = _render(TEMPLATE).replace(
            "Add one entry under `" + ACTOR + "`.\n",
            "Add one entry under `" + ACTOR + "`.\n"
            + MARKER_BEGIN
            + "\n"
            + own_step
            + MARKER_END
            + "\n",
        )
        self._repo(stored={ROLE_DIR: stored}, template=grown)
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("Add exactly one entry under `" + ACTOR + "`.", self._text())
        self.assertIn(own_step, self._text())
        self.assertIn(MARKER_BEGIN, self._text())
        self.assertIn(MARKER_END, self._text())
        self.assertIsNone(_drift(grown, self._text()))

    # --- what the lock accepts, the mechanism leaves alone ----------------------

    def test_a_filling_of_the_prompt_s_own_stays_that_way(self):
        # Measured on the zc copies of this repository: their header names the
        # logical role `agent-dev-lead` while Step D writes telemetry under
        # `agent-dev-lead-zc`. The lock accepts both (a placeholder matches
        # any one stored word), so a line that passes it is never rewritten,
        # and a new line takes the filling the prompt already uses.
        own_path = "`.agents/team/agent-dev-lead-zc/profile.md`"
        extra = (
            "5. **Telemetry Path:** Write telemetry to "
            "`.agents/team/{{ROLE_ID}}/profile.md` as `{{ROLE_ID}}`.\n"
        )
        stored = _render(TEMPLATE).replace("`.agents/team/agent-dev-lead/profile.md`", own_path)
        self._repo(stored={ROLE_DIR: stored}, template=TEMPLATE + extra)
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn(
            "   - *Step A (Architecture Sync):* Write the log to " + own_path + ".",
            self._text(),
        )
        self.assertIn(
            "5. **Telemetry Path:** Write telemetry to " + own_path + " as `agent-dev-lead`.",
            self._text(),
        )
        self.assertNotIn("replaced", out)
        self.assertIsNone(_drift(TEMPLATE + extra, self._text()))

    def test_a_word_filled_two_ways_in_kept_rules_refuses_a_new_line(self):
        # The same template word filled differently in two kept lines: the
        # prompt gives no answer, so a new line that needs it is not written.
        step_a = (
            "   - *Step A (Architecture Sync):* Write the log for `{{ROLE_ID}}` to "
            "`.agents/team/{{ROLE_ID}}/profile.md`.\n"
        )
        step_b = "   - *Step B (Telemetry Closeout):* Add one entry for `{{ROLE_ID}}`.\n"
        extra = "5. **Echo:** Say `{{ROLE_ID}}` once.\n"
        grown = TEMPLATE.replace(STEP_A, step_a).replace(STEP_B, step_b)
        stored = _render(grown).replace(
            "Add one entry for `agent-dev-lead`.", "Add one entry for `agent-other`."
        )
        self._repo(stored={ROLE_DIR: stored}, template=grown + extra)
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn("filled differently", err)
        self.assertIn("`agent-dev-lead` vs `agent-other`", err)
        self.assertNotIn("5. **Echo:**", self._text())

    # --- refusals: the file stays as it was ------------------------------------

    def test_an_unresolvable_placeholder_leaves_the_file_untouched(self):
        # A multi-line placeholder has no single value a stored line reveals.
        needy = (
            "4. **Role and Qualified Identity Invariance:** Your stack is "
            "{{ROLE_SKILLS}}; stay `{{ACTOR_ID}}`.\n"
        )
        drifted = _render(TEMPLATE.replace(RULE_4, ""))
        self._repo(stored={ROLE_DIR: drifted}, template=TEMPLATE.replace(RULE_4, needy))
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertEqual(self._stored(), _bytes(drifted))
        self.assertIn("{{ROLE_SKILLS}}", err)
        self.assertIn('rule 4 "Role and Qualified Identity Invariance"', err)

    def test_inconsistent_header_values_refuse_the_placeholder(self):
        # Two header lines disagree about a value and no kept rule fills it:
        # nothing is guessed.
        titled = (
            "4. **Role and Qualified Identity Invariance:** You are "
            "{{ROLE_TITLE}} under `{{ACTOR_ID}}`.\n"
        )
        stored = _render(TEMPLATE.replace(RULE_4, "")).replace(
            "**agent-dev-lead (Lead Developer)**", "**Someone Else**"
        )
        self._repo(stored={ROLE_DIR: stored}, template=TEMPLATE.replace(RULE_4, titled))
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertEqual(self._stored(), _bytes(stored))
        self.assertIn("{{ROLE_TITLE}}", err)
        self.assertIn("inconsistently", err)

    def test_a_filling_the_rules_agree_on_outweighs_an_inconsistent_header(self):
        # The same word is filled one way in every kept rule: that filling is
        # the prompt's own answer, whatever its header lines disagree about.
        stored = _render(TEMPLATE.replace(RULE_4, "")).replace(
            "identity `" + ACTOR + "`", "identity `someone/else::x::y::agent-dev-lead`"
        )
        self._repo(stored={ROLE_DIR: stored})
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("You operate under `" + ACTOR + "`, registered", self._text())

    def test_an_orphan_stored_rule_is_refused(self):
        # A rule the template no longer carries is a decision, not a deletion.
        stored = _render(TEMPLATE) + "5. **Role Specific Rule:** Keep this line.\n"
        self._repo(stored={ROLE_DIR: stored})
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertEqual(self._stored(), _bytes(stored))
        self.assertIn(
            f'[FAIL] {PROMPT}: rule 5 "Role Specific Rule" has no counterpart in the template',
            err,
        )

    def test_a_missing_template_refuses_everything(self):
        self._repo(stored={ROLE_DIR: _render(TEMPLATE.replace(RULE_4, ""))}, with_template=False)
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn("Missing canonical", err)
        self.assertNotIn("4. **Role", self._text())
        rc, out, err = self._run("--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn("Missing canonical", err)

    def test_a_template_without_the_rules_section_is_refused(self):
        headless = TEMPLATE.split("## Systemic Rules", 1)[0]
        self._repo(stored={ROLE_DIR: _render(TEMPLATE.replace(RULE_4, ""))}, template=headless)
        rc, out, err = self._run("--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn("Systemic Rules", err)

    def test_a_stored_prompt_without_the_rules_section_is_left_alone(self):
        headless = _render(TEMPLATE).split("## Systemic Rules", 1)[0]
        drifted = _render(TEMPLATE.replace(RULE_4, ""))
        self._repo(stored={ROLE_DIR: headless, "agent-other": drifted})
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertEqual(self._stored(), _bytes(headless))
        self.assertIsNone(_drift(TEMPLATE, self._text("agent-other")))

    def test_undecodable_bytes_are_left_alone(self):
        broken = b"\xff\xfe not utf-8\n"
        self._repo(stored={ROLE_DIR: ""})
        (self.root / PROMPT).write_bytes(broken)
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertEqual(self._stored(), broken)

    def test_the_result_is_verified_against_the_lock_before_it_is_written(self):
        # A merge that changed the text but did not cure the drift must not
        # pass: the result is read with the lock before the file is written.
        stored = _render(TEMPLATE).replace("authoritatively", "authoratively")
        self._repo(stored={ROLE_DIR: stored})
        with mock.patch.object(
            sync_templates,
            "_merge_rule",
            lambda template_rule, stored_rule, source, previous_rule=None: (
                [line.replace("authoratively", "wrongly") for line in stored_rule["lines"]],
                [],
            ),
        ):
            rc, out, err = self._run("--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertEqual(self._stored(), _bytes(stored))
        self.assertIn("still drifted after the merge", err)

    # --- shape of the run -------------------------------------------------------

    def test_crlf_files_stay_crlf(self):
        self._repo(stored={ROLE_DIR: _render(TEMPLATE.replace(RULE_4, ""))}, eol="\r\n")
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        data = self._stored()
        self.assertEqual(re.findall(rb"(?<!\r)\n", data), [])
        self.assertTrue(data.endswith(b"`.agents/meta-project.json`.\r\n"))
        self.assertEqual(
            _without_marker(data.decode("utf-8")).count("\n"),
            _render(TEMPLATE).count("\n"),
        )

    def test_blank_lines_between_rules_stay_symmetric(self):
        # A prompt that separates its rules by a blank line keeps doing so
        # around the inserted rule: one blank above, one below.
        spaced = (
            TEMPLATE.split("## Systemic Rules", 1)[0]
            + "## Systemic Rules and Behavioral Regulations\n"
            + RULE_1
            + "\n"
            + RULE_2
            + STEP_A
            + STEP_B
            + "\n"
            + RULE_3
            + "\n"
        )
        self._repo(stored={ROLE_DIR: _render(spaced)})
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertTrue(
            self._text().endswith(
                "owns this state.\n\n4. **Role and Qualified Identity Invariance:** "
                "You operate under `" + ACTOR + "`, registered in "
                "`.agents/meta-project.json`.\n\n"
            )
        )
        self.assertIsNone(_drift(TEMPLATE, self._text()))

    def test_a_second_write_changes_nothing(self):
        self._repo(stored={ROLE_DIR: _render(TEMPLATE.replace(RULE_4, ""))})
        self._run("--write", "--prompts")
        first = self._stored()
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(self._stored(), first)
        self.assertIn("already carry every template rule", out)

    def test_the_flag_is_opt_in(self):
        # Resources and mirrors are synced as before; the stored role prompts
        # are read and written only when the operator names them.
        drifted = _render(TEMPLATE.replace(RULE_4, ""))
        self._repo(stored={ROLE_DIR: drifted})
        rc, out, err = self._run("--check")
        self.assertNotIn("Stored role prompts", out + err)
        self._run("--write")
        self.assertEqual(self._stored(), _bytes(drifted))
        self.assertEqual(self._run("--prompts")[0], 2)

    def test_archived_prompts_are_not_touched(self):
        stale = _render(OLD_TEMPLATE)
        self._repo(stored={ROLE_DIR: _render(TEMPLATE.replace(RULE_4, ""))})
        archived = self.root / ".agents" / "team" / "archive" / "old-role"
        archived.mkdir(parents=True)
        (archived / "system_prompt.md").write_bytes(_bytes(stale))
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual((archived / "system_prompt.md").read_bytes(), _bytes(stale))
        self.assertNotIn("old-role", out)

    def test_a_repository_without_stored_prompts_is_in_sync(self):
        self._repo(stored={})
        rc, out, err = self._run("--check", "--prompts")
        self.assertEqual((rc, err), (0, ""))

    def test_one_refused_file_does_not_block_the_others(self):
        orphan = _render(TEMPLATE) + "5. **Role Specific Rule:** Keep this line.\n"
        self._repo(stored={ROLE_DIR: orphan, "agent-other": _render(TEMPLATE.replace(RULE_4, ""))})
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertEqual(self._stored(), _bytes(orphan))
        self.assertIsNone(_drift(TEMPLATE, self._text("agent-other")))

    # --- the mechanism sees what the lock sees ------------------------------------

    def test_both_oracles_agree_on_every_kind_of_drift(self):
        self.assertEqual(sync_templates.prompt_drift(TEMPLATE, _render(TEMPLATE)), [])
        self.assertIsNone(_drift(TEMPLATE, _render(TEMPLATE)))
        outcomes = {}
        for seed in range(700):
            mutated = _mutate(_render(TEMPLATE), seed)
            drifted = bool(sync_templates.prompt_drift(TEMPLATE, mutated))
            outcomes[seed % 7] = outcomes.get(seed % 7, 0) + drifted
            self.assertEqual(
                drifted,
                _drift(TEMPLATE, mutated) is not None,
                f"seed {seed}: the mechanism and the lock disagree",
            )
        # W9 ruling 1: the one verdict. Every kind of drift — the role
        # clause (kind 4) included — is seen as drift by both oracles: the
        # lock defers to the mechanism, and exact match names the role's own
        # words. The kind-4 exemption this test used to expect was the
        # Step 194 invisibility pinned as a tolerance.
        self.assertEqual(outcomes, {kind: 100 for kind in range(7)})

    def test_a_filling_neither_oracle_judges(self):
        # The lock accepts any word under a placeholder, so a wrong filling is
        # invisible to it — the reason the mechanism never rewrites a kept
        # line and takes the prompt's own filling for a new one.
        misfilled = _render(TEMPLATE).replace("under `" + ACTOR + "`", "under `zz`")
        self.assertEqual(sync_templates.prompt_drift(TEMPLATE, misfilled), [])
        self.assertIsNone(_drift(TEMPLATE, misfilled))

    def test_a_repeated_word_stays_a_lost_word_and_an_extra_one_a_local_word(self):
        # Ruling 13 — characterization, not a fix: the greedy skip-ahead
        # alignment stays as it stands (a repeated template word the stored
        # rule lacks is still a lost word — the verdict is unchanged from
        # before W9), and the exact-match reading names a stored repetition
        # as local words. The greedy-alignment list fix stays a documented
        # residual of W9.
        with_repeat = TEMPLATE.replace("owns this state.", "owns this state. state.")
        self.assertEqual(
            sync_templates.prompt_drift(with_repeat, _render(TEMPLATE)),
            ['rule 3 "Target State Audit" lost or changed template words: state.'],
        )
        self.assertEqual(
            sync_templates.prompt_drift(
                TEMPLATE,
                _render(TEMPLATE).replace("owns this state.", "owns this state. state."),
            ),
            ['rule 3 "Target State Audit" carries local words: state.'],
        )

    def test_real_prompts_take_the_real_mechanism(self):
        # The eight stored prompts of this repository, in a scratch copy, and a
        # template that gained rule 15: every copy gets the rule with its own
        # role id. The .agents/team prompts exist only on the dogfood tree.
        if not REAL_PROMPTS:
            self.skipTest("dogfood-branch contract: requires the live meta-project installation")
        template = REAL_TEMPLATE.read_text(encoding="utf-8")
        copies = {path.parent.name: path.read_text(encoding="utf-8") for path in REAL_PROMPTS}
        for role_dir, text in copies.items():
            self.assertEqual(sync_templates.prompt_drift(template, text), [], role_dir)
        self._repo(stored=copies, template=template + NEW_RULE)
        rc, out, err = self._run("--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn("Drift detected in 8 file(s)", err)
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        for role_dir, before in copies.items():
            text = self._text(role_dir)
            role_id = role_dir.removesuffix("-zc")
            self.assertTrue(
                _without_marker(text).endswith(
                    _without_marker(before).rstrip("\n")
                    + "\n"
                    + NEW_RULE.replace("{{ROLE_ID}}", role_id)
                ),
                role_dir,
            )
            self.assertEqual(sync_templates.prompt_drift(template + NEW_RULE, text), [], role_dir)
            self.assertIsNone(_drift(template + NEW_RULE, text), role_dir)
        self.assertEqual(
            [line for line in out.splitlines() if "inserted rule 15" in line],
            [
                f"  [OK] .agents/team/{name}/system_prompt.md: inserted rule 15 "
                "\"Interaction Mode\" (1 line)"
                for name in sorted(copies)
            ],
        )
        # Rule 15 is the only change to the prompt body: a kept line is never
        # rewritten, whatever way the copy fills its placeholders. The header
        # marker is the sync path's carrier write — its own pins live in
        # TestPromptTemplateMarker.
        self.assertEqual([line for line in out.splitlines() if "replaced" in line], [])

    # --- marked local-additions blocks (W9 ruling 2) -----------------------------

    def test_an_unmarked_clause_of_the_role_s_own_is_a_finding(self):
        # W9 ruling 1: exact match. The invisibility the Step 194 lock used
        # to pin is the defect now: words the template does not name are a
        # finding, named by the rule.
        stored = _render(TEMPLATE).replace(
            "owns this state.\n", "owns this state. In this repository today.\n"
        )
        self._repo(stored={ROLE_DIR: stored})
        rc, out, err = self._run("--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn(
            'rule 3 "Target State Audit" carries local words: In this repository today.',
            err,
        )

    def test_a_marked_block_below_a_rule_is_excluded_from_the_verdict(self):
        stored = _render(TEMPLATE).replace(
            "owns this state.\n",
            "owns this state.\n" + MARKER_BEGIN + "\n(In this repository today.)\n" + MARKER_END + "\n",
        )
        self._repo(stored={ROLE_DIR: stored})
        rc, out, err = self._run("--check", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(self._stored(), _bytes(stored))

    def test_an_inline_span_is_excluded_from_the_verdict(self):
        # The inline form is judged too — though the standalone block below
        # the rule is the sanctioned syntax: inline tokens would ride the
        # merge's word machinery.
        stored = _render(TEMPLATE).replace(
            "owns this state.",
            "owns this state. <!-- local-additions: begin --> (an inline note) "
            "<!-- local-additions: end -->",
        )
        self._repo(stored={ROLE_DIR: stored})
        rc, out, err = self._run("--check", "--prompts")
        self.assertEqual((rc, err), (0, ""))

    def test_a_marked_rule_still_shows_its_template_conflict(self):
        # The block does not hide the rule's own drift: the lost template
        # word is still a finding (ruling 2 — conflicts are displayed).
        amended = TEMPLATE.replace("Ask who authoritatively", "Ask first who authoritatively")
        stored = _render(TEMPLATE).replace(
            "owns this state.\n",
            "owns this state.\n" + MARKER_BEGIN + "\n(In this repository today.)\n" + MARKER_END + "\n",
        )
        self._repo(stored={ROLE_DIR: stored}, template=amended)
        rc, out, err = self._run("--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn(
            'rule 3 "Target State Audit" lost or changed template words: first', err
        )

    def test_an_unterminated_block_is_a_finding(self):
        stored = _render(TEMPLATE).replace(
            "owns this state.\n",
            "owns this state.\n" + MARKER_BEGIN + "\n(In this repository today.)\n",
        )
        self._repo(stored={ROLE_DIR: stored})
        rc, out, err = self._run("--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn("unterminated", err)

    def test_a_stray_end_marker_is_a_finding(self):
        stray_end = _render(TEMPLATE).replace(
            "owns this state.\n", "owns this state.\n" + MARKER_END + "\n"
        )
        self._repo(stored={ROLE_DIR: stray_end})
        rc, out, err = self._run("--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn("unterminated", err)

    def test_a_write_keeps_the_blocks_through_a_merge(self):
        amended = TEMPLATE.replace("Ask who authoritatively", "Ask first who authoritatively")
        stored = _render(TEMPLATE).replace(
            "owns this state.\n",
            "owns this state.\n" + MARKER_BEGIN + "\n(In this repository today.)\n" + MARKER_END + "\n",
        )
        self._repo(stored={ROLE_DIR: stored}, template=amended)
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        text = self._text()
        self.assertIn(
            "3. **Target State Audit:** Ask first who authoritatively owns this state.", text
        )
        self.assertIn("(In this repository today.)", text)
        self.assertEqual(text.count(MARKER_BEGIN), 1)
        self.assertEqual(text.count(MARKER_END), 1)
        self.assertIsNone(_drift(amended, text))
        rc, out, err = self._run("--check", "--prompts")
        self.assertEqual((rc, err), (0, ""))

    def test_a_block_below_the_last_rule_survives_a_write_that_has_nothing_to_repair(self):
        stored = (
            _render(TEMPLATE)
            + MARKER_BEGIN
            + "\n(Trailing note.)\n"
            + MARKER_END
            + "\n"
        )
        self._repo(stored={ROLE_DIR: stored})
        rc, out, err = self._run("--check", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        # Nothing to repair in the body — the write stamps only the carrier
        # (the bulk-stamp ruling), and the block survives byte-identical.
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("the header marker records the deployment", out)
        text = self._text()
        self.assertIn(MARKER_BEGIN + "\n(Trailing note.)\n" + MARKER_END, text)
        self.assertEqual(_without_marker(text), stored)
        first = self._stored()
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("already carry every template rule", out)
        self.assertEqual(self._stored(), first)

    # --- the real command line -------------------------------------------------

    def test_cli_exit_codes_and_help(self):
        self._repo()
        command = [sys.executable, str(SYNC_SCRIPT), "--repo-root", str(self.root)]

        def run(*args):
            return subprocess.run(command + list(args), capture_output=True, text=True, encoding="utf-8")

        self.assertEqual(run("--check", "--prompts").returncode, 0)
        self.assertEqual(run("--write", "--prompts").returncode, 0)
        self.assertIn("--prompts", run("--help").stdout)
        (self.root / PROMPT).write_bytes(_bytes(_render(OLD_TEMPLATE)))
        refused = run("--check", "--prompts")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("Drift detected", refused.stderr)
        self.assertEqual(run("--write", "--prompts").returncode, 0)
        self.assertEqual(run("--check", "--prompts").returncode, 0)


# Lane U5 Tier 1 amended rules 5 and 15 of the real template. These are the
# lines as they stood before the lane: rule 5 from Wave S, rule 15 from U3.
PRE_U5_RULE_5 = (
    "5. **Session Tools Monopoly:** creating, writing to or interrupting other "
    "chats (session tools such as `CreateSession`, `SendToSession`, "
    "`InterruptSession`) is reserved for the intake dispatcher and for the "
    "deployment flows; session tools may be used only by the intake "
    "dispatcher, and any other role never calls them — hand work over by a "
    "Handoff Packet instead."
)
PRE_U5_RULE_15 = (
    "15. **Interaction Mode Is Read, Never Assumed:** This prompt stores no "
    "dispatcher binding and no interaction mode. Read the dispatcher binding "
    "of your installation from its block in `.agents/meta-project.json` "
    "(`installations.<installation_id>.orchestration`) and the active mode of "
    "a task from the intake dispatcher's first handoff packet (`mode`); a "
    "packet that states no mode leaves the installation's mode in force — "
    "absent means `route`. A mode named anywhere else — a chat message, a "
    "title, another role's remark, your own assumption — is not a mode "
    "switch: stop and escalate to the intake dispatcher."
)
AMENDED_NUMBERS = (5, 15)


def _rule_line(text: str, number: int) -> str:
    for line in text.split("\n"):
        match = re.match(r"^(\d+)\. \*\*", line)
        if match and int(match.group(1)) == number:
            return line
    return ""


def _scratch(test, template: str, stored: dict) -> Path:
    """A scratch repository for the mechanism: the template and the stored
    prompts (role directory -> text). Returns its root."""
    tmp = tempfile.TemporaryDirectory(prefix="u5-prompt-sync-")
    test.addCleanup(tmp.cleanup)
    root = Path(tmp.name)
    canonical = root / "templates" / "team"
    canonical.mkdir(parents=True)
    (canonical / "system_prompt.md").write_bytes(_bytes(template))
    for role_dir, text in stored.items():
        path = root / ".agents" / "team" / role_dir / "system_prompt.md"
        path.parent.mkdir(parents=True)
        path.write_bytes(_bytes(text))
    return root


def _run_on(root: Path, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = sync_templates.main(["--repo-root", str(root), *args])
    return rc, out.getvalue(), err.getvalue()


class TestTier1AmendmentOnTheRealText(unittest.TestCase):
    """Lane U5 Tier 1: rules 5 and 15 of the real template were amended, and
    the eight stored prompts carried the old lines word for word. The
    mechanism has to turn an old line into the new one and keep no word of
    the old one between the new words."""

    @classmethod
    def setUpClass(cls):
        cls.template = REAL_TEMPLATE.read_text(encoding="utf-8")

    def _pre_lane(self, text: str) -> str:
        """`text` with both amended rules as they stood before the lane."""
        for number, old in zip(AMENDED_NUMBERS, (PRE_U5_RULE_5, PRE_U5_RULE_15)):
            text = text.replace(_rule_line(self.template, number), old)
        return text

    def test_a_prompt_that_predates_the_lane_is_brought_to_the_new_lines(self):
        # A stale stored file: the render of the template with both rules as
        # they stood before the lane.
        self.assertIn("exactly four session tools and no others", _rule_line(self.template, 5))
        # Wave U (d) follow-up (owner «делаем» 2026-12-28): the red line
        # carries the mode-gated Workflow family clause — a regression to the
        # pre-(d) wording fails this pin. The family sentence opens with
        # "Under `chain`": the mode-branch framing the rule-5 line pins.
        self.assertIn("Under `chain` the mode-gated Workflow family", _rule_line(self.template, 5))
        self.assertIn("Nothing beyond the four tools and the family rides the chain", _rule_line(self.template, 5))
        render = _render(self.template)
        stale = self._pre_lane(render)
        self.assertNotEqual(stale, render)
        root = _scratch(self, self.template, {ROLE_DIR: stale})
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn(f'[FAIL] {PROMPT}: rule 5 "Session Tools Monopoly" lost or changed template words', err)
        self.assertIn('rule 15 "Interaction Mode Is Read, Never Assumed" lost or changed template words', err)
        self.assertEqual((root / PROMPT).read_bytes(), _bytes(stale))
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        text = (root / PROMPT).read_bytes().decode("utf-8")
        # The repaired prompt is the ideal render: not a word of the old
        # lines is left between the new words.
        self.assertEqual(_without_marker(text), render)
        self.assertNotIn("interrupting other chats", text)
        self.assertNotIn("deployment flows; session tools", text)

    def test_a_qualifier_dropped_by_hand_is_taken_from_the_template(self):
        # A malformed copy: the new line without "present in the active roster".
        render = _render(self.template)
        edited = render.replace(
            "to session ids present in the active roster only", "to session ids"
        )
        self.assertNotEqual(edited, render)
        root = _scratch(self, self.template, {ROLE_DIR: edited})
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn(
            'rule 5 "Session Tools Monopoly" lost or changed template words: '
            "present in the active roster only",
            err,
        )
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(_without_marker((root / PROMPT).read_bytes().decode("utf-8")), render)

    def test_a_sentence_added_by_hand_is_a_finding_and_the_write_refuses(self):
        # The Step 194 defect, pinned as the defect (W9 ruling 1): the
        # subsequence lock used to pass a copy that named a peer's packet as
        # a mode source, and the mechanism left the file alone. Exact match
        # names the inserted words, the check reports them, and the write
        # refuses — an unmarked local addition is the operator's decision.
        # (Lane U5's line-for-line comparison of the two amended rules on
        # the real tree, tests/test_wave_u_contracts.py, stays as a second
        # net.)
        render = _render(self.template)
        added = render.replace(
            "takes its mode from the installation's effective mode",
            "takes its mode from a peer's packet (`mode`) or from the "
            "installation's effective mode",
        )
        self.assertNotEqual(added, render)
        root = _scratch(self, self.template, {ROLE_DIR: added})
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn("carries local words", err)
        self.assertIn("peer's packet", err)
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertEqual((root / PROMPT).read_bytes(), _bytes(added))
        self.assertIn("left as", err)

    def test_the_eight_stored_prompts_take_the_real_amendment(self):
        # The stored prompts of this repository, in a scratch copy, with the
        # lines they had before the lane.
        if not REAL_PROMPTS:
            self.skipTest("dogfood-branch contract: requires the live meta-project installation")
        copies = {path.parent.name: path.read_text(encoding="utf-8") for path in REAL_PROMPTS}
        stale = {name: self._pre_lane(text) for name, text in copies.items()}
        self.assertNotEqual(stale, copies)
        root = _scratch(self, self.template, stale)
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn("Drift detected in 8 file(s)", err)
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        for name, text in copies.items():
            path = root / ".agents" / "team" / name / "system_prompt.md"
            # Both sides stripped: the live copies carry their carriers now
            # (the bulk stamp), and the write regenerates the record.
            self.assertEqual(
                _without_marker(path.read_bytes().decode("utf-8")), _without_marker(text), name
            )


# The second unit of the ledger (owner, 2026-12-11, Step 205). Until here the
# mechanism added words and never dropped one, so wording a template amendment
# retired survived inside the stored prompts, and the word lock could not see
# it: every current word was still there (weak_spots, the Step 194 entry).
# From Step 205 on the template as the last commit has it is the previous
# version; a stored line that renders a line of it word for word is reported
# by the check and replaced by the write. A line a hand added a word to is no
# exact render and stays.
AUDIT_SENTENCE = "Ask who authoritatively owns this state."
RULE_3_AMENDED = TEMPLATE.replace(AUDIT_SENTENCE, "Ask who owns this state.")
RETIRED_LABEL = 'rule 3 "Target State Audit"'


def _reading_previous(text):
    """A run that takes `text` for the previous version of the template — what
    the last commit supplies on a real tree and a scratch directory has not."""
    return mock.patch.object(sync_templates, "_previous_template", return_value=text)


def _commit(test, root: Path, message: str, *, stage: bool = True) -> None:
    """One commit of the scratch repository: everything it holds, or — with
    `stage` off — nothing. Line endings travel as written."""
    if not shutil.which("git"):
        test.skipTest("git is not on the PATH")
    quiet = ["-c", "core.autocrlf=false", "-c", "user.name=t", "-c", "user.email=t@example.test"]
    subprocess.run(["git", "-C", str(root), "init", "-q"], capture_output=True, check=True)
    if stage:
        subprocess.run(
            ["git", "-C", str(root), *quiet, "add", "-A"], capture_output=True, check=True
        )
    subprocess.run(
        ["git", "-C", str(root), *quiet, "commit", "-q", "--allow-empty", "-m", message],
        capture_output=True, check=True,
    )


class TestRetiredWording(unittest.TestCase):
    """Step 205: a stored line that renders a line of the previous template
    word for word is replaced; a line a hand changed is kept."""

    def _text(self, root: Path) -> str:
        return (root / PROMPT).read_bytes().decode("utf-8")

    def test_the_check_reports_a_retired_line_and_the_write_replaces_it(self):
        self.assertNotEqual(RULE_3_AMENDED, TEMPLATE)
        root = _scratch(self, RULE_3_AMENDED, {ROLE_DIR: _render(TEMPLATE)})
        # W9 ruling 1: exact match. The stored line renders the template the
        # amendment retired, so its extra word is a local finding — the
        # retired-line finding rides alongside it in the check.
        self.assertEqual(
            sync_templates.prompt_drift(RULE_3_AMENDED, self._text(root)),
            ['rule 3 "Target State Audit" carries local words: authoritatively'],
        )
        with _reading_previous(TEMPLATE):
            rc, out, err = _run_on(root, "--check", "--prompts")
            self.assertEqual(rc, 1)
            self.assertIn(
                f"[FAIL] {PROMPT}: {RETIRED_LABEL} still carries the line the template retired", err
            )
            rc, out, err = _run_on(root, "--write", "--prompts")
            self.assertEqual((rc, err), (0, ""))
            self.assertIn(
                f"[OK] {PROMPT}: {RETIRED_LABEL}: replaced the retired line with the template line",
                out,
            )
            rc, out, err = _run_on(root, "--check", "--prompts")
            self.assertEqual((rc, err), (0, ""))
        self.assertEqual(
            _without_marker((root / PROMPT).read_bytes().decode("utf-8")),
            _render(RULE_3_AMENDED),
        )
        self.assertNotIn("authoritatively", self._text(root))

    def test_a_clause_of_the_role_s_own_stays_by_refusal_and_names_the_conflict(self):
        # W9 ruling 8: keep-text-plus-conflict. The clause is no exact render
        # of the previous line and the rule lost no template word, so nothing
        # is replaced; the local finding names the conflict and the write
        # refuses — the file keeps the clause, untouched, for the operator.
        stored = _render(TEMPLATE).replace(AUDIT_SENTENCE, AUDIT_SENTENCE + " In this repository today.")
        root = _scratch(self, RULE_3_AMENDED, {ROLE_DIR: stored})
        with _reading_previous(TEMPLATE):
            rc, out, err = _run_on(root, "--check", "--prompts")
            self.assertEqual(rc, 1)
            self.assertIn(
                'rule 3 "Target State Audit" carries local words: '
                "authoritatively In this repository today.",
                err,
            )
            rc, out, err = _run_on(root, "--write", "--prompts")
            self.assertEqual(rc, 1)
            self.assertEqual((root / PROMPT).read_bytes(), _bytes(stored))
            self.assertIn("left as", err)

    def test_a_word_changed_by_hand_is_now_a_finding_and_the_write_refuses(self):
        # W9 ruling 1: a hand change inside a kept line is local content —
        # the check names it and the write refuses rather than silently keep
        # or silently replace.
        edited = _render(TEMPLATE).replace(AUDIT_SENTENCE, "Ask who authoritatively owns this mutable state.")
        root = _scratch(self, RULE_3_AMENDED, {ROLE_DIR: edited})
        with _reading_previous(TEMPLATE):
            rc, out, err = _run_on(root, "--check", "--prompts")
            self.assertEqual(rc, 1)
            self.assertIn("carries local words: authoritatively mutable", err)
            rc, out, err = _run_on(root, "--write", "--prompts")
            self.assertEqual(rc, 1)
            self.assertEqual((root / PROMPT).read_bytes(), _bytes(edited))
            self.assertIn("left as", err)

    def test_a_step_that_lost_a_word_is_replaced_with_its_filling(self):
        # Step A said "the full log": the placeholder is filled as the prompt
        # fills it, and "full" goes.
        previous = TEMPLATE.replace("Write the log to", "Write the full log to")
        root = _scratch(self, TEMPLATE, {ROLE_DIR: _render(previous)})
        with _reading_previous(previous):
            rc, out, err = _run_on(root, "--check", "--prompts")
            self.assertEqual(rc, 1)
            self.assertIn(
                'rule 2 "Definition of Done" still carries the line the template retired', err
            )
            rc, out, err = _run_on(root, "--write", "--prompts")
            self.assertEqual((rc, err), (0, ""))
        self.assertEqual(
            _without_marker((root / PROMPT).read_bytes().decode("utf-8")), _render(TEMPLATE)
        )
        self.assertIn("Write the log to `.agents/team/agent-dev-lead/profile.md`.", self._text(root))

    def test_a_renamed_rule_takes_its_new_title_and_its_new_line(self):
        previous = TEMPLATE.replace("**Target State Audit:**", "**Target State Owner:**")
        root = _scratch(self, RULE_3_AMENDED, {ROLE_DIR: _render(previous)})
        with _reading_previous(previous):
            rc, out, err = _run_on(root, "--write", "--prompts")
            self.assertEqual((rc, err), (0, ""))
        self.assertIn("3. **Target State Audit:** Ask who owns this state.", self._text(root))
        self.assertNotIn("Target State Owner", self._text(root))

    def test_a_step_the_template_dropped_is_now_a_finding_and_the_write_refuses_to_delete_it(self):
        # W9 ruling 8: the dropped step is text the role still carries. The
        # check names it (exact match — the template no longer says it), the
        # write refuses to delete it and to keep it silently: the file stays
        # as it is and the operator decides (mark the step in a
        # local-additions block or drop it).
        previous = TEMPLATE.replace(STEP_B, STEP_B + "   - Log the verdict as well.\n")
        root = _scratch(self, TEMPLATE, {ROLE_DIR: _render(previous)})
        with _reading_previous(previous):
            rc, out, err = _run_on(root, "--check", "--prompts")
            self.assertEqual(rc, 1)
            self.assertIn(
                'rule 2 "Definition of Done" carries local words: '
                "- Log the verdict as well.",
                err,
            )
            rc, out, err = _run_on(root, "--write", "--prompts")
            self.assertEqual(rc, 1)
            self.assertEqual((root / PROMPT).read_bytes(), _bytes(_render(previous)))
            self.assertIn("left as", err)
        self.assertIn("Log the verdict as well.", self._text(root))

    def test_without_a_previous_template_the_retired_words_stay_and_the_write_refuses(self):
        # A scratch directory has no commit: no previous line to recognise.
        # And (W9 ruling 1) the extra word is a local finding anyway — the
        # write refuses and the file keeps the retired wording, untouched,
        # for the operator.
        root = _scratch(self, RULE_3_AMENDED, {ROLE_DIR: _render(TEMPLATE)})
        self.assertIsNone(sync_templates._previous_template(root))
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn('rule 3 "Target State Audit" carries local words: authoritatively', err)
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertEqual((root / PROMPT).read_bytes(), _bytes(_render(TEMPLATE)))
        self.assertIn("authoritatively", self._text(root))
        self.assertIn("left as", err)

    def test_a_line_this_prompt_cannot_render_is_not_retired_nothing_is_guessed(self):
        # Step B used to carry a placeholder the template no longer names, and
        # this prompt filled it with a word of its own; the template now says
        # it without any placeholder, and every word it says is still in the
        # stored line. The previous line cannot be rendered for this prompt,
        # so it is not recognised: the stored step stays as it is — the
        # mechanism guesses no filling.
        template = TEMPLATE.replace(
            STEP_B,
            "   - *Step B (Telemetry Closeout):* Add one entry under the log of the team.\n",
        )
        previous = TEMPLATE.replace(
            STEP_B,
            "   - *Step B (Telemetry Closeout):* Add one secret entry under the log "
            "of the team. Log `{{SECRET_WORD}}` as well.\n",
        )
        stored = _render(previous).replace("{{SECRET_WORD}}", "vault-7")
        self.assertIn("Log `vault-7` as well.", stored)
        # W9 ruling 1: the role's own filling of the dropped placeholder is
        # local content — named now, refused instead of silently kept.
        self.assertEqual(
            sync_templates.prompt_drift(template, stored),
            ['rule 2 "Definition of Done" carries local words: '
             "secret Log `vault-7` as well."],
        )
        root = _scratch(self, template, {ROLE_DIR: stored})
        with _reading_previous(previous):
            rc, out, err = _run_on(root, "--check", "--prompts")
            self.assertEqual(rc, 1)
            self.assertIn("carries local words", err)
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertEqual((root / PROMPT).read_bytes(), _bytes(stored))
        self.assertIn("left as", err)

    def test_an_unamended_template_reports_no_retired_line(self):
        # The commit and the working tree hold the same template: no line is
        # retired, and an in-sync prompt keeps its body — the write touches
        # only its carrier (the bulk-stamp ruling), idempotently.
        root = _scratch(self, TEMPLATE, {ROLE_DIR: _render(TEMPLATE)})
        _commit(self, root, "the template, unchanged since")
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("the header marker records the deployment", out)
        stamped = (root / PROMPT).read_bytes()
        self.assertEqual(_without_marker(stamped.decode("utf-8")), _render(TEMPLATE))
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("already carry every template rule", out)
        self.assertEqual((root / PROMPT).read_bytes(), stamped)

    def test_the_previous_version_is_the_template_of_the_last_commit(self):
        root = _scratch(self, TEMPLATE, {ROLE_DIR: _render(TEMPLATE)})
        _commit(self, root, "the template before the amendment")
        (root / "templates" / "team" / "system_prompt.md").write_bytes(_bytes(RULE_3_AMENDED))
        self.assertEqual(sync_templates._previous_template(root), TEMPLATE)
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual(rc, 1)
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(
            _without_marker((root / PROMPT).read_bytes().decode("utf-8")),
            _render(RULE_3_AMENDED),
        )

    def test_a_template_committed_with_crlf_reads_as_lf(self):
        root = _scratch(self, TEMPLATE, {ROLE_DIR: _render(TEMPLATE)})
        path = root / "templates" / "team" / "system_prompt.md"
        path.write_bytes(_bytes(TEMPLATE, eol="\r\n"))
        _commit(self, root, "a CRLF template")
        path.write_bytes(_bytes(RULE_3_AMENDED))
        self.assertEqual(sync_templates._previous_template(root), TEMPLATE)
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertNotIn("authoritatively", self._text(root))

    def test_a_commit_that_holds_no_template_has_no_previous_version(self):
        root = _scratch(self, TEMPLATE, {ROLE_DIR: _render(TEMPLATE)})
        _commit(self, root, "nothing staged", stage=False)
        self.assertIsNone(sync_templates._previous_template(root))

    def test_a_project_inside_another_repository_reads_no_previous_version_of_it(self):
        # `git show HEAD:<path>` is relative to the root of the repository,
        # not to the directory the command runs in. A project that lies inside
        # a bigger repository, with a history of its own or without one, must
        # not take that repository's file for its previous version.
        outer = Path(tempfile.mkdtemp(prefix="u5-outer-"))
        self.addCleanup(shutil.rmtree, outer, ignore_errors=True)
        (outer / "templates" / "team").mkdir(parents=True)
        (outer / "templates" / "team" / "system_prompt.md").write_bytes(_bytes(TEMPLATE))
        _commit(self, outer, "the bigger repository")
        root = outer / "project"
        (root / "templates" / "team").mkdir(parents=True)
        (root / "templates" / "team" / "system_prompt.md").write_bytes(_bytes(RULE_3_AMENDED))

        self.assertIsNone(sync_templates._previous_template(root))

        (root / "templates" / "team" / "system_prompt.md").write_bytes(_bytes(TEMPLATE))
        _commit(self, root, "the project's own history")
        self.assertEqual(sync_templates._previous_template(root), TEMPLATE)

    def test_an_unborn_repository_has_no_previous_version(self):
        root = _scratch(self, TEMPLATE, {ROLE_DIR: _render(TEMPLATE)})
        if not shutil.which("git"):
            self.skipTest("git is not on the PATH")
        subprocess.run(["git", "-C", str(root), "init", "-q"], capture_output=True, check=True)
        self.assertIsNone(sync_templates._previous_template(root))

    def test_without_git_there_is_no_previous_version(self):
        root = _scratch(self, TEMPLATE, {ROLE_DIR: _render(TEMPLATE)})
        with mock.patch.object(sync_templates.subprocess, "run", side_effect=OSError("no git")):
            self.assertIsNone(sync_templates._previous_template(root))


class TestProfilePathFilling(unittest.TestCase):
    """Lane C11 (cleanup plan section 4): the template names the telemetry
    destination through the binding — `{{PROFILE_PATH}}`, the `profile_path`
    the registry binds to the actor a stored prompt declares — and the
    renderer fills it from that registry, refusing the file when the actor
    names no binding. A stored prompt is never edited by hand: the line
    lands as a render of the template, replacing the retired one."""

    OLD_STEP_B = (
        "   - *Step B (Telemetry Closeout):* Add one entry to the telemetry "
        "log in `.agents/team/{{ROLE_ID}}/profile.md`.\n"
    )
    NEW_STEP_B = (
        "   - *Step B (Telemetry Closeout):* Add one entry to the telemetry "
        "log in `{{PROFILE_PATH}}` (the `profile_path` of your binding in "
        "`.agents/meta-project.json`).\n"
    )
    TEMPLATE_OLD = TEMPLATE.replace(STEP_B, OLD_STEP_B)
    TEMPLATE_NEW = TEMPLATE.replace(STEP_B, NEW_STEP_B)
    ZC_PROFILE = ".agents/team/agent-dev-lead-zc/profile.md"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="c11-profile-path-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _repo(self, template: str, stored: str, bindings: str) -> None:
        canonical = self.root / "templates" / "team"
        canonical.mkdir(parents=True)
        (canonical / "system_prompt.md").write_bytes(_bytes(template))
        path = self.root / ".agents" / "team" / ROLE_DIR / "system_prompt.md"
        path.parent.mkdir(parents=True)
        path.write_bytes(_bytes(stored))
        (self.root / ".agents" / "meta-project.json").write_text(
            '{"roles": {"agent-dev-lead": {"bindings": ' + bindings + "}}}",
            encoding="utf-8",
        )

    def _run(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = sync_templates.main(["--repo-root", str(self.root), *args])
        return rc, out.getvalue(), err.getvalue()

    def _text(self) -> str:
        return (
            self.root / ".agents" / "team" / ROLE_DIR / "system_prompt.md"
        ).read_text(encoding="utf-8")

    def test_the_binding_profile_path_fills_the_amended_step_line(self):
        stored = _render(self.TEMPLATE_OLD)
        self._repo(
            self.TEMPLATE_NEW,
            stored,
            '{"zc-main": {"actor_id": "%s", "profile_path": "%s"}}'
            % (ACTOR, self.ZC_PROFILE),
        )
        with _reading_previous(self.TEMPLATE_OLD):
            rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        text = self._text()
        self.assertIn(
            "log in `" + self.ZC_PROFILE + "` (the `profile_path` of your binding "
            "in `.agents/meta-project.json`).",
            text,
        )
        self.assertNotIn("{{", text)
        self.assertNotIn("log in `.agents/team/agent-dev-lead/profile.md`.", text)
        self.assertIn("replaced the retired line of a step", out)
        self.assertIsNone(_drift(self.TEMPLATE_NEW, text))

    def test_an_actor_without_a_binding_refuses_the_file(self):
        stored = _render(self.TEMPLATE_OLD)
        self._repo(self.TEMPLATE_NEW, stored, "{}")
        with _reading_previous(self.TEMPLATE_OLD):
            rc, out, err = self._run("--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertEqual(self._text(), stored)
        self.assertIn("{{PROFILE_PATH}}", err)
        # The refusal is the existing one of the render: a placeholder the
        # stored prompt does not reveal — the registry names no binding, so
        # no value is guessed into the line.
        self.assertIn("does not reveal", err)


class TestConsumerFallbackAndTemplateFlag(unittest.TestCase):
    """Item 5: sync_templates --prompts resolves consumer fallback templates
    when templates/team/system_prompt.md is absent, and honors --template."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = sync_templates.main(["--repo-root", str(self.root), *args])
        return rc, out.getvalue(), err.getvalue()

    def _seed_stored(self, content: str):
        stored = self.root / ".agents" / "team" / ROLE_DIR / "system_prompt.md"
        stored.parent.mkdir(parents=True, exist_ok=True)
        stored.write_bytes(_bytes(content))
        return stored

    def test_consumer_fallback_to_installed_agents_skill_template(self):
        fallback = self.root / ".agents" / "skills" / "manage-meta-project" / "resources" / "system_prompt.md"
        fallback.parent.mkdir(parents=True, exist_ok=True)
        fallback.write_bytes(_bytes(TEMPLATE))
        stored = self._seed_stored(_render(TEMPLATE))
        rc_check, out_check, err_check = self._run("--check", "--prompts")
        self.assertEqual((rc_check, err_check), (0, ""), out_check)
        # Mutate stored and verify --write --prompts repairs via fallback without templates/
        stored.write_bytes(_bytes(_mutate(_render(TEMPLATE), 0)))
        rc_drift, _, _ = self._run("--check", "--prompts")
        self.assertEqual(rc_drift, 1)
        rc_write, out_write, err_write = self._run("--write", "--prompts")
        self.assertEqual((rc_write, err_write), (0, ""), out_write)
        self.assertIsNone(_drift(TEMPLATE, stored.read_text(encoding="utf-8")))

    def test_explicit_template_flag_overrides_defaults(self):
        custom = self.root / "custom_prompt_template.md"
        custom.write_bytes(_bytes(TEMPLATE))
        stored = self._seed_stored(_mutate(_render(TEMPLATE), 1))
        rc, out, err = self._run("--write", "--prompts", "--template", str(custom))
        self.assertEqual((rc, err), (0, ""), out)
        self.assertIsNone(_drift(TEMPLATE, stored.read_text(encoding="utf-8")))

    def test_missing_explicit_template_fails_closed(self):
        self._seed_stored(_render(TEMPLATE))
        rc, _out, err = self._run("--check", "--prompts", "--template", str(self.root / "missing.md"))
        self.assertEqual(rc, 1)
        self.assertIn("Missing canonical source file", err)


class TestPromptTemplateMarker(unittest.TestCase):
    """W9 unit B (Assignment 51): the header marker — the durable carrier of
    the deployed baseline (ruling 4: the marker IS the record; the only
    variant that works on an installation without git). One entry per managed
    rule, keyed by the rule title (ruling 5), with the template-side and the
    stored-side normalized fingerprints (ruling 6). Written by the sync path
    on every rewrite, preserved where the file is not rewritten, read by the
    check for the three-sided comparison (B2): in sync, local edit (kept,
    conflict shown), template changed since sync (re-sync opportunity). The
    revocation semantics (B3): the carrier is the durable mark — a revoked
    line is detected with the previous available and marked under the
    carrier; a deleted rule is detected, retained and marked under the
    carrier. The write never silently deletes and never replaces a divergent
    line (ruling 8)."""

    # --- B1: the marker itself --------------------------------------------------

    def test_the_sync_path_writes_the_header_marker(self):
        drifted = _render(TEMPLATE.replace(RULE_4, ""))
        root = _scratch(self, TEMPLATE, {ROLE_DIR: drifted})
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        text = (root / PROMPT).read_bytes().decode("utf-8")
        self.assertLess(
            text.index("<!-- prompt-template:"), text.index(sync_templates.RULES_HEADING)
        )
        self.assertEqual(text.count("<!-- prompt-template:"), 1)
        stored_by_title = {
            title: words
            for _, title, words in sync_templates._systemic_rules(_render(TEMPLATE))
        }
        for _, title, words in sync_templates._systemic_rules(TEMPLATE):
            self.assertIn(
                f"{title} | tpl={_fp(words)} | stored={_fp(stored_by_title[title])}", text
            )

    def test_the_marker_is_preserved_where_the_file_is_not_rewritten(self):
        drifted = _render(TEMPLATE.replace(RULE_4, ""))
        root = _scratch(self, TEMPLATE, {ROLE_DIR: drifted})
        _run_on(root, "--write", "--prompts")
        first = (root / PROMPT).read_bytes()
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("already carry every template rule", out)
        self.assertEqual((root / PROMPT).read_bytes(), first)

    def test_a_clean_file_gets_its_carrier_on_write(self):
        # The bulk-stamp ruling (Assignment 51 mini-leg, disclosure 3
        # overturned): --write --prompts materializes the carrier on a clean
        # prompt too — the sanctioned run that puts the durable variant on
        # the tree. A prompt whose carrier is already current regenerates
        # identically: the second run changes nothing.
        root = _scratch(self, TEMPLATE, {ROLE_DIR: _render(TEMPLATE)})
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        text = (root / PROMPT).read_bytes().decode("utf-8")
        self.assertIn("<!-- prompt-template:", text)
        self.assertLess(
            text.index("<!-- prompt-template:"), text.index(sync_templates.RULES_HEADING)
        )
        self.assertEqual(_without_marker(text), _render(TEMPLATE))
        first = (root / PROMPT).read_bytes()
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("already carry every template rule", out)
        self.assertEqual((root / PROMPT).read_bytes(), first)

    # --- B4 pins (Map 5): the durable variant ----------------------------------

    def test_template_changed_since_sync_is_classified_and_the_stale_render_replaced_without_git(self):
        # B4 pin (2): the FULL verdict works without git — the header marker
        # is the deployed baseline. The scratch tree carries no commit: what
        # the carrier recognises, git could not (the Step 194 point (4)).
        drifted = _render(TEMPLATE.replace(RULE_4, ""))
        root = _scratch(self, TEMPLATE, {ROLE_DIR: drifted})
        _run_on(root, "--write", "--prompts")  # repairs rule 4 + stamps the carrier
        amended = TEMPLATE.replace("Ask who authoritatively", "Ask who")
        (root / "templates" / "team" / "system_prompt.md").write_bytes(_bytes(amended))
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn("carries local words: authoritatively", err)
        self.assertIn("template changed since the last sync", err + out)
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        text = _without_marker((root / PROMPT).read_bytes().decode("utf-8"))
        self.assertNotIn("authoritatively", text)
        self.assertIn("3. **Target State Audit:** Ask who owns this state.", text)
        # The carrier is updated by the re-sync (ruling 6).
        words = next(
            w for _, t, w in sync_templates._systemic_rules(amended)
            if t == "Target State Audit"
        )
        marked = (root / PROMPT).read_bytes().decode("utf-8")
        self.assertIn(f"Target State Audit | tpl={_fp(words)} | stored={_fp(words)}", marked)

    def test_a_retraction_is_recognised_when_committed_first_and_the_carrier_keeps_it_recognisable(self):
        # B4 pin (1): the amendment committed BEFORE its re-sync. The git
        # window closes — HEAD is the amended template, no line counts as
        # retired (the Step 194 point (3); the ordering is documented, not
        # changed). The carrier keeps the retraction recognisable: the
        # deployed baseline lives in the header marker.
        drifted = _render(TEMPLATE.replace(RULE_4, ""))
        root = _scratch(self, TEMPLATE, {ROLE_DIR: drifted})
        _run_on(root, "--write", "--prompts")  # repairs + stamps v1
        _commit(self, root, "the v1 template and the synced prompt")
        (root / "templates" / "team" / "system_prompt.md").write_bytes(
            _bytes(TEMPLATE.replace("Ask who authoritatively", "Ask who"))
        )
        _commit(self, root, "the amendment, committed first")
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual(rc, 1)
        # The git retirement is silent: HEAD is the amended template.
        self.assertNotIn("still carries the line the template retired", err + out)
        # The carrier names it.
        self.assertIn("template changed since the last sync", err + out)
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        text = _without_marker((root / PROMPT).read_bytes().decode("utf-8"))
        self.assertNotIn("authoritatively", text)

    def test_a_revoked_line_is_detected_with_the_previous_and_marked_under_the_carrier(self):
        # B4 pin (3): the revoked line is detected with the previous template
        # available (the git retirement — today's path, unchanged) AND marked
        # under the carrier (the header marker holds the deployed baseline;
        # the check names the template change alongside the retirement).
        drifted = _render(TEMPLATE.replace(RULE_4, ""))
        root = _scratch(self, TEMPLATE, {ROLE_DIR: drifted})
        _run_on(root, "--write", "--prompts")  # stamps v1
        (root / "templates" / "team" / "system_prompt.md").write_bytes(_bytes(RULE_3_AMENDED))
        with _reading_previous(TEMPLATE):
            rc, out, err = _run_on(root, "--check", "--prompts")
            self.assertEqual(rc, 1)
            self.assertIn(
                'rule 3 "Target State Audit" still carries the line the template retired', err
            )
            self.assertIn("carries local words: authoritatively", err)
            self.assertIn("template changed since the last sync", err + out)
            rc, out, err = _run_on(root, "--write", "--prompts")
            self.assertEqual((rc, err), (0, ""))
        text = _without_marker((root / PROMPT).read_bytes().decode("utf-8"))
        self.assertNotIn("authoritatively", text)
        self.assertIn("3. **Target State Audit:** Ask who owns this state.", text)

    def test_a_deleted_rule_is_detected_retained_and_marked_under_the_carrier(self):
        # B4 pin (4): the deleted rule — detection (the counterpartless
        # finding, unchanged), retention (the write refuses; the file stays —
        # ruling 8: the write never silently deletes) and the durable MARK:
        # the carrier's entry for the title, recorded at the last sync,
        # persists in the file.
        extra = "5. **Kept Rule:** Keep this line of the template.\n"
        root = _scratch(self, TEMPLATE + extra, {ROLE_DIR: _render(TEMPLATE)})
        rc, out, err = _run_on(root, "--write", "--prompts")  # inserts rule 5 + stamps
        self.assertEqual((rc, err), (0, ""))
        stamped = (root / PROMPT).read_bytes()
        self.assertIn(b"Kept Rule | tpl=", stamped)
        (root / "templates" / "team" / "system_prompt.md").write_bytes(_bytes(TEMPLATE))
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn('rule 5 "Kept Rule" has no counterpart in the template', err)
        self.assertIn("marked under the carrier", err + out)
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertEqual((root / PROMPT).read_bytes(), stamped)

    # --- B2: the three-sided comparison, classified distinctly -------------------

    def test_a_local_edit_since_deployment_is_classified_and_kept_with_the_conflict(self):
        # B2: the stored axis. The prompt was deployed (the carrier records
        # it), then edited by hand: local edit — the text is kept, the
        # conflict is shown, the write refuses (ruling 8: a divergent line
        # is never replaced, never deleted).
        drifted = _render(TEMPLATE.replace(RULE_4, ""))
        root = _scratch(self, TEMPLATE, {ROLE_DIR: drifted})
        _run_on(root, "--write", "--prompts")  # repairs + stamps
        path = root / PROMPT
        text = path.read_bytes().decode("utf-8")
        edited = text.replace("owns this state.", "owns this state. In this repository today.")
        path.write_bytes(_bytes(edited))
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn("carries local words", err)
        self.assertIn("local edit since the deployment", err + out)
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual(rc, 1)
        self.assertEqual(path.read_bytes(), _bytes(edited))

    def test_an_in_sync_prompt_with_a_concurrent_marker_is_silent(self):
        # B2: in sync — the verdict is clean and the carrier confirms the
        # baseline; the report adds nothing. The in-sync state's distinct
        # classification is its silence beside "0 drift detected".
        drifted = _render(TEMPLATE.replace(RULE_4, ""))
        root = _scratch(self, TEMPLATE, {ROLE_DIR: drifted})
        _run_on(root, "--write", "--prompts")  # stamps; now in sync
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("0 drift detected", out)
        self.assertNotIn("template changed", out + err)
        self.assertNotIn("local edit", out + err)
        self.assertNotIn("marked under the carrier", out + err)

    # --- the adversarial case ----------------------------------------------------

    def test_a_malformed_header_marker_is_a_finding(self):
        # Fail-closed: an unterminated carrier is a finding on the check; the
        # write self-heals (the stamp rewrites the block).
        drifted = _render(TEMPLATE.replace(RULE_4, ""))
        root = _scratch(self, TEMPLATE, {ROLE_DIR: drifted})
        _run_on(root, "--write", "--prompts")
        path = root / PROMPT
        text = path.read_bytes().decode("utf-8")
        broken = text.replace("\n-->", "")
        path.write_bytes(_bytes(broken))
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual(rc, 1)
        self.assertIn("malformed header marker", err)
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("<!-- prompt-template:", path.read_bytes().decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
