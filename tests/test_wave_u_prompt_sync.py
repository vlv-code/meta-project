"""
Wave U, lane U3 — the stored-prompt re-sync mechanism
(plan docs/superpowers/plans/2026-12-07-wave-u-interaction-topologies.md,
sections 3.7 and 6).

A launched chat sees only its own stored `.agents/team/<role>/system_prompt.md`
(`skills/manage-meta-project/references/session-launch.md`, step 1), and no
step regenerated those files after a template edit: on 2026-12-08 all eight
stored prompts predated rule 5, and Step 175 synced them by hand. From this
lane on the mechanism is the only sanctioned way — a hand edit is forbidden.

The oracle for "in sync" is the drift lock of Step 175
(`tests.test_wave_s_contracts._drift`), imported here on purpose: the
mechanism has to see exactly what the contract test sees.
"""
from __future__ import annotations

import contextlib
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
    elif choice == 4:  # a clause of the role's own: allowed, must stay in sync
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
        self.assertEqual(self._stored(), _bytes(_render(TEMPLATE)))
        self.assertIn('inserted rule 2 "Definition of Done" (3 lines)', out)
        self.assertIn('renumbered rule 3 "Target State Audit" from 2', out)
        self.assertIn(
            'renumbered rule 4 "Role and Qualified Identity Invariance" from 3', out
        )

    def test_a_role_clause_survives_a_template_amendment(self):
        # The contract allows a role its own clause (subsequence, not
        # equality); the merge adds the template's words and keeps the clause.
        amended = TEMPLATE.replace("Ask who authoritatively", "Ask first who authoritatively")
        stored = _render(TEMPLATE).replace(
            "Ask who authoritatively owns this state.",
            "Ask who authoritatively owns this state. In this repository today.",
        )
        self._repo(stored={ROLE_DIR: stored}, template=amended)
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn(
            "3. **Target State Audit:** Ask first who authoritatively owns this "
            "state. In this repository today.",
            self._text(),
        )
        self.assertIsNone(_drift(amended, self._text()))
        self.assertIn('rule 3 "Target State Audit": added "first"', out)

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

    def test_an_amended_step_is_merged_in_place_and_a_role_step_is_kept(self):
        # Step B gained a word; the role added a step of its own below it.
        own_step = "   - Keep a private scratch list.\n"
        grown = TEMPLATE.replace(STEP_B, STEP_B.replace("Add one entry", "Add exactly one entry"))
        stored = _render(TEMPLATE.replace(STEP_B, STEP_B + own_step))
        self._repo(stored={ROLE_DIR: stored}, template=grown)
        rc, out, err = self._run("--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn(
            "Add exactly one entry under `acme/app::zcode::zc-main::agent-dev-lead`.",
            self._text(),
        )
        self.assertIn(own_step, self._text())
        self.assertIsNone(_drift(grown, self._text()))
        self.assertIn('kept stored line "- Keep a private scratch list."', out)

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
        self.assertEqual(data.count(b"\r\n"), _render(TEMPLATE).count("\n"))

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
        # Every kind of drift but the role clause is seen as drift by both.
        self.assertEqual(outcomes, {kind: 0 if kind == 4 else 100 for kind in range(7)})

    def test_a_filling_neither_oracle_judges(self):
        # The lock accepts any word under a placeholder, so a wrong filling is
        # invisible to it — the reason the mechanism never rewrites a kept
        # line and takes the prompt's own filling for a new one.
        misfilled = _render(TEMPLATE).replace("under `" + ACTOR + "`", "under `zz`")
        self.assertEqual(sync_templates.prompt_drift(TEMPLATE, misfilled), [])
        self.assertIsNone(_drift(TEMPLATE, misfilled))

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
                text.endswith(before.rstrip("\n") + "\n" + NEW_RULE.replace("{{ROLE_ID}}", role_id)),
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
        # Rule 15 is the only change: a kept line is never rewritten, whatever
        # way the copy fills its placeholders.
        self.assertEqual([line for line in out.splitlines() if "replaced" in line], [])

    # --- the real command line -------------------------------------------------

    def test_cli_exit_codes_and_help(self):
        self._repo()
        command = [sys.executable, str(SYNC_SCRIPT), "--repo-root", str(self.root)]

        def run(*args):
            return subprocess.run(command + list(args), capture_output=True, text=True)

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
        self.assertEqual(text, render)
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
        self.assertEqual((root / PROMPT).read_bytes(), _bytes(render))

    def test_a_sentence_added_by_hand_is_invisible_to_the_lock_and_left_alone(self):
        # The drift lock asks only whether the words of the template are all
        # there, in order. A copy that names a peer's packet as a mode source
        # passes it, and the mechanism leaves the file alone — the reason lane
        # U5 compares the two amended rules line for line on the real tree
        # (tests/test_wave_u_contracts.py).
        render = _render(self.template)
        added = render.replace(
            "takes its mode from the intake dispatcher's first handoff packet",
            "takes its mode from a peer's packet (`mode`) or from the intake "
            "dispatcher's first handoff packet",
        )
        self.assertNotEqual(added, render)
        root = _scratch(self, self.template, {ROLE_DIR: added})
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("already carry every template rule", out)
        self.assertEqual((root / PROMPT).read_bytes(), _bytes(added))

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
            self.assertEqual(path.read_bytes(), _bytes(text), name)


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
        # The word lock is green: every word of the amended rule is still there.
        self.assertEqual(sync_templates.prompt_drift(RULE_3_AMENDED, self._text(root)), [])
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
        self.assertEqual((root / PROMPT).read_bytes(), _bytes(_render(RULE_3_AMENDED)))
        self.assertNotIn("authoritatively", self._text(root))

    def test_a_clause_of_the_role_s_own_stays_and_its_line_is_no_retired_line(self):
        stored = _render(TEMPLATE).replace(AUDIT_SENTENCE, AUDIT_SENTENCE + " In this repository today.")
        root = _scratch(self, RULE_3_AMENDED, {ROLE_DIR: stored})
        with _reading_previous(TEMPLATE):
            rc, out, err = _run_on(root, "--check", "--prompts")
            self.assertEqual((rc, err), (0, ""))
            rc, out, err = _run_on(root, "--write", "--prompts")
            self.assertEqual((rc, err), (0, ""))
        # Not word for word the previous line: nothing is replaced, the clause
        # stays, and the retired word stays with it — such a line is what the
        # line-for-line locks of the amended rules are for.
        self.assertEqual((root / PROMPT).read_bytes(), _bytes(stored))

    def test_a_word_changed_by_hand_inside_a_line_keeps_the_line(self):
        edited = _render(TEMPLATE).replace(AUDIT_SENTENCE, "Ask who authoritatively owns this mutable state.")
        root = _scratch(self, RULE_3_AMENDED, {ROLE_DIR: edited})
        with _reading_previous(TEMPLATE):
            rc, out, err = _run_on(root, "--write", "--prompts")
            self.assertEqual((rc, err), (0, ""))
            self.assertIn("already carry every template rule", out)
        self.assertEqual((root / PROMPT).read_bytes(), _bytes(edited))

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
        self.assertEqual((root / PROMPT).read_bytes(), _bytes(_render(TEMPLATE)))
        self.assertIn("Write the log to `.agents/team/agent-dev-lead/profile.md`.", self._text(root))

    def test_a_renamed_rule_takes_its_new_title_and_its_new_line(self):
        previous = TEMPLATE.replace("**Target State Audit:**", "**Target State Owner:**")
        root = _scratch(self, RULE_3_AMENDED, {ROLE_DIR: _render(previous)})
        with _reading_previous(previous):
            rc, out, err = _run_on(root, "--write", "--prompts")
            self.assertEqual((rc, err), (0, ""))
        self.assertIn("3. **Target State Audit:** Ask who owns this state.", self._text(root))
        self.assertNotIn("Target State Owner", self._text(root))

    def test_a_step_the_template_dropped_stays_a_line_of_the_role_s_own(self):
        # Nothing in the template takes its place, so the stored line is kept:
        # the mechanism replaces a line by the template's, it deletes none.
        previous = TEMPLATE.replace(STEP_B, STEP_B + "   - Log the verdict as well.\n")
        root = _scratch(self, TEMPLATE, {ROLE_DIR: _render(previous)})
        with _reading_previous(previous):
            rc, out, err = _run_on(root, "--check", "--prompts")
            self.assertEqual((rc, err), (0, ""))
            rc, out, err = _run_on(root, "--write", "--prompts")
            self.assertEqual((rc, err), (0, ""))
        self.assertIn("Log the verdict as well.", self._text(root))

    def test_without_a_previous_template_the_retired_words_stay(self):
        # A scratch directory has no commit: no previous line to recognise.
        root = _scratch(self, RULE_3_AMENDED, {ROLE_DIR: _render(TEMPLATE)})
        self.assertIsNone(sync_templates._previous_template(root))
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("already carry every template rule", out)
        self.assertIn("authoritatively", self._text(root))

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
        self.assertEqual(sync_templates.prompt_drift(template, stored), [])
        root = _scratch(self, template, {ROLE_DIR: stored})
        with _reading_previous(previous):
            rc, out, err = _run_on(root, "--check", "--prompts")
            self.assertEqual((rc, err), (0, ""))
            rc, out, err = _run_on(root, "--write", "--prompts")
            self.assertEqual((rc, err), (0, ""))
            self.assertIn("already carry every template rule", out)
        self.assertEqual((root / PROMPT).read_bytes(), _bytes(stored))

    def test_an_unamended_template_reports_no_retired_line(self):
        # The commit and the working tree hold the same template: no line is
        # retired, and an in-sync prompt is left alone.
        root = _scratch(self, TEMPLATE, {ROLE_DIR: _render(TEMPLATE)})
        _commit(self, root, "the template, unchanged since")
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("already carry every template rule", out)
        self.assertEqual((root / PROMPT).read_bytes(), _bytes(_render(TEMPLATE)))

    def test_the_previous_version_is_the_template_of_the_last_commit(self):
        root = _scratch(self, TEMPLATE, {ROLE_DIR: _render(TEMPLATE)})
        _commit(self, root, "the template before the amendment")
        (root / "templates" / "team" / "system_prompt.md").write_bytes(_bytes(RULE_3_AMENDED))
        self.assertEqual(sync_templates._previous_template(root), TEMPLATE)
        rc, out, err = _run_on(root, "--check", "--prompts")
        self.assertEqual(rc, 1)
        rc, out, err = _run_on(root, "--write", "--prompts")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual((root / PROMPT).read_bytes(), _bytes(_render(RULE_3_AMENDED)))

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


if __name__ == "__main__":
    unittest.main()
