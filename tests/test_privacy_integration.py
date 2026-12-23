"""Integration contracts — Assignment 13 wave 2 (packet h-49de78a7a3db).

Lane P3: every ledger writer passes its free text through
``scripts/_privacy.py`` before writing. A BLOCK-severity secret refuses
the write — the target stays byte-identical and no message ever echoes
the matched value — while identifiers and machine paths redact and the
write proceeds with the technical content preserved. On top of the
writer gate:

- the update report's ``approved_plan_file`` becomes a
  ``{"name", "sha256"}`` record and neither the framework lock nor the
  update report carries an absolute local path;
- ``manage_reports.py verify`` fails a report whose text carries a
  BLOCK-severity finding, and reports REVIEW/INFO findings without
  failing the verdict.

RED first: every test here fails against the ungated tools (the wave-1
state where ``_privacy`` exists but nothing imports it).
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "tests"))

from scripts import record_obs, record_step, triage_incident
from scripts._privacy import PrivacyRefusal
from scripts.update_meta_project import main as update_main
from tests._git_fixtures import (
    ACTOR_ID,
    INSTALLATION_ID,
    _make_cache_dir,
    _make_origin_repo,
    _make_target,
)
from tests.test_record_step import ACTOR_A, PROFILE_RELS, TASKS_REL, _build_repo
from tests.test_triage_incident import ACTOR as TRIAGE_ACTOR
from tests.test_triage_incident import _run_triage

# A BLOCK-severity credential fixture and a machine-specific home path:
# the secret must refuse every gated write, the home path must redact.
FIXTURE_SECRET = "S3CRET-VALUE-9f8e7d6c5b4a"  # PRIVACY-WAIVE: CREDENTIAL
USER_HOME = r"C:\Users\fixture-user\workdir"  # PRIVACY-WAIVE: LOCAL_USER_PATH

# Any drive-letter absolute path — the regression shape the packet names.
ABS_PATH_RE = re.compile(r"[A-Za-z]:[/\\]")

MANAGE_SCRIPT = REPO_ROOT / "scripts" / "manage_reports.py"


class TestObservationGate(unittest.TestCase):
    """record_obs: --issue/--solution/--path through sanitize_or_refuse."""

    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="privacy_int_obs_")
        self.root = Path(self._tmp).resolve()
        self.obs = self.root / "observations.md"
        self.obs.write_text("# Observation Base\n\n", encoding="utf-8")
        self.before = self.obs.read_bytes()

    def tearDown(self):
        shutil.rmtree(self._tmp, ignore_errors=True)

    def _record(self, issue, solution, path="scripts/demo.py"):
        return record_obs.record_observation(
            category="runtime",
            path=path,
            issue=issue,
            solution=solution,
            obs_file=self.obs,
            date_str="2026-12-17",
            actor_id=ACTOR_A,
        )

    def test_secret_in_observation_refuses_and_ledger_stays_byte_identical(self):
        with self.assertRaises(PrivacyRefusal):
            self._record(
                issue=f"connector died: password={FIXTURE_SECRET} in the config",
                solution="rotate the credential",
            )
        self.assertEqual(self.obs.read_bytes(), self.before)

    def test_cli_refusal_is_nonzero_safe_and_leaves_the_slice_untouched(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = record_obs.main([
                "--category", "runtime",
                "--path", "scripts/demo.py",
                "--issue", f"connector died: password={FIXTURE_SECRET}",
                "--solution", "rotate the credential",
                "--obs-file", str(self.obs),
                "--date", "2026-12-17",
            ])
        combined = out.getvalue() + err.getvalue()
        self.assertNotEqual(rc, 0, "a BLOCK secret must refuse the write")
        self.assertIn("[PRIVACY-REFUSAL]", combined)
        self.assertNotIn(FIXTURE_SECRET, combined, "the refusal must not echo the value")
        self.assertEqual(self.obs.read_bytes(), self.before)

    def test_redacted_observation_keeps_technical_content_loses_identifiers(self):
        issue = (
            "TimeoutError in step 3 of the sync: the connector to 192.168.50.7 "  # PRIVACY-WAIVE: INTERNAL_IP
            "dropped; log at " + USER_HOME + r"\app.log; session sess_abc123def456 gone"  # PRIVACY-WAIVE: SESSION_ID
        )
        solution = (
            "restart the connector service; the pre-fix backup digest "
            "9f8e7d6c5b4a0123 still verifies; retested clean"
        )
        self._record(issue=issue, solution=solution)
        text = self.obs.read_text(encoding="utf-8")
        # Cause, steps, solution and the verification material survive.
        self.assertIn("TimeoutError", text)
        self.assertIn("step 3", text)
        self.assertIn("restart the connector service", text)
        self.assertIn("9f8e7d6c5b4a0123", text)
        self.assertIn("app.log", text, "the technical tail of a path survives redaction")
        # Every identifier is gone; placeholders take its place.
        self.assertNotIn("192.168.50.7", text)  # PRIVACY-WAIVE: INTERNAL_IP
        self.assertNotIn(USER_HOME, text)
        self.assertNotIn("sess_abc123def456", text)  # PRIVACY-WAIVE: SESSION_ID
        self.assertIn("<LOCAL_USER_HOME>", text)
        self.assertIn("<SERVER_", text)
        self.assertIn("<SESSION_", text)

    def test_clean_observation_passes_through_unchanged(self):
        self._record(
            issue="connector dropped after step 3 of the sync",
            solution="restart the service; retested clean",
        )
        text = self.obs.read_text(encoding="utf-8")
        self.assertIn("connector dropped after step 3 of the sync", text)
        self.assertIn("restart the service; retested clean", text)


class TestObservationAliasPreservation(unittest.TestCase):
    """Record-write alias preservation (packet h-f33867db1673, WS2;
    REVIEW.md section 3 check 13). ONE shared alias table across all
    fields of a single record write: the same object gets one designation
    everywhere, different objects get different designations — while
    separate events keep independent identity: resubmission still dedups
    (idempotency stays) and two different incidents NEVER merge. The
    pre-fix defect: record_obs sanitized path/issue/solution in three
    separate sanitize_or_refuse calls, each with a FRESH positional alias
    table, so distinct hostnames collapsed onto coinciding designations
    and the exact-duplicate suppression merged two different incidents
    whose sanitized rows coincide. The dispatcher's pinned repro: four
    distinct hostnames across the issue and solution fields ALL redacted
    to <SERVER_01>.

    The fixture hostnames are synthetic INTERNAL_DNS-shape data: the tests
    need hostnames the redactor actually aliases, so they carry per-line
    PRIVACY-WAIVE: INTERNAL_DNS markers under the tests/ waiver predicate
    (packet h-f33867db1673, WS1b)."""

    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="privacy_int_alias_")
        self.root = Path(self._tmp).resolve()
        self.obs = self.root / "observations.md"
        self.obs.write_text("# Observation Base\n\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self._tmp, ignore_errors=True)

    def _record(self, issue, solution, path="scripts/demo.py"):
        return record_obs.record_observation(
            category="runtime",
            path=path,
            issue=issue,
            solution=solution,
            obs_file=self.obs,
            date_str="2026-12-17",
            actor_id=ACTOR_A,
        )

    @staticmethod
    def _rows(text):
        return [ln for ln in text.splitlines() if ln.startswith("| 2026")]

    @staticmethod
    def _aliases(text):
        return set(re.findall(r"<SERVER_[A-Za-z0-9]+>", text))

    def test_four_distinct_hostnames_get_four_distinct_aliases(self):
        self._record(
            issue="the link to node-a.corp.internal dropped at step 3",  # PRIVACY-WAIVE: INTERNAL_DNS
            solution=(
                "failover node-b.corp.internal, then node-c.corp.internal "  # PRIVACY-WAIVE: INTERNAL_DNS
                "and node-d.corp.internal"  # PRIVACY-WAIVE: INTERNAL_DNS
            ),
        )
        text = self.obs.read_text(encoding="utf-8")
        self.assertEqual(
            len(self._aliases(text)), 4,
            "four distinct hostnames must keep four distinct designations",
        )
        for host in ("node-a.corp.internal", "node-b.corp.internal",  # PRIVACY-WAIVE: INTERNAL_DNS
                     "node-c.corp.internal", "node-d.corp.internal"):  # PRIVACY-WAIVE: INTERNAL_DNS
            self.assertNotIn(host, text)

    def test_two_same_wording_incidents_yield_two_rows(self):
        self._record(
            issue="link node-a.corp.internal flaps",  # PRIVACY-WAIVE: INTERNAL_DNS
            solution="reset node-b.corp.internal",  # PRIVACY-WAIVE: INTERNAL_DNS
        )
        self._record(
            issue="link node-c.corp.internal flaps",  # PRIVACY-WAIVE: INTERNAL_DNS
            solution="reset node-d.corp.internal",  # PRIVACY-WAIVE: INTERNAL_DNS
        )
        rows = self._rows(self.obs.read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 2, "two different incidents must never merge")

    def test_resubmission_of_the_same_record_still_dedups(self):
        row = self._record(
            issue="link node-a.corp.internal flaps",  # PRIVACY-WAIVE: INTERNAL_DNS
            solution="reset node-b.corp.internal",  # PRIVACY-WAIVE: INTERNAL_DNS
        )
        again = self._record(
            issue="link node-a.corp.internal flaps",  # PRIVACY-WAIVE: INTERNAL_DNS
            solution="reset node-b.corp.internal",  # PRIVACY-WAIVE: INTERNAL_DNS
        )
        self.assertEqual(row, again, "resubmission returns the same row")
        self.assertEqual(len(self._rows(self.obs.read_text(encoding="utf-8"))), 1)

    def test_one_object_keeps_one_designation_across_fields(self):
        self._record(
            issue="link node-a.corp.internal flaps",  # PRIVACY-WAIVE: INTERNAL_DNS
            solution="reset node-a.corp.internal",  # PRIVACY-WAIVE: INTERNAL_DNS
        )
        text = self.obs.read_text(encoding="utf-8")
        self.assertEqual(
            len(self._aliases(text)), 1,
            "the same object keeps one designation everywhere in the record",
        )

    def test_the_row_keeps_its_technical_content(self):
        self._record(
            issue="link node-a.corp.internal flaps at step 3",  # PRIVACY-WAIVE: INTERNAL_DNS
            solution="reset the service; retested clean",
        )
        text = self.obs.read_text(encoding="utf-8")
        self.assertIn("flaps at step 3", text)
        self.assertIn("retested clean", text)
        self.assertNotIn("node-a.corp.internal", text)  # PRIVACY-WAIVE: INTERNAL_DNS


class TestRecordStepGate(unittest.TestCase):
    """record_step: --title/--goal/--next/--summary + telemetry through the gate."""

    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="privacy_int_step_")
        self.root = Path(self._tmp).resolve()
        _build_repo(self.root)
        self.tasks = self.root / TASKS_REL
        self.tasks_before = self.tasks.read_bytes()
        self.profiles_before = {
            rel: (self.root / rel).read_bytes()
            for rel in PROFILE_RELS.values()
            if (self.root / rel).is_file()
        }

    def tearDown(self):
        shutil.rmtree(self._tmp, ignore_errors=True)

    def _main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = record_step.main(argv + ["--repo-root", str(self.root)])
        return rc, out.getvalue(), err.getvalue()

    def _open_step(self, title="Fix loader", goal="g", next_text="n"):
        return self._main([
            "--actor-id", ACTOR_A, "--open",
            "--title", title, "--goal", goal, "--next", next_text,
            "--at", "2026-12-01 09:00",
        ])

    def _assert_untouched(self):
        self.assertEqual(self.tasks.read_bytes(), self.tasks_before)
        for rel, before in self.profiles_before.items():
            self.assertEqual((self.root / rel).read_bytes(), before)

    def test_secret_in_title_refuses_and_ledger_stays_byte_identical(self):
        rc, out, err = self._open_step(
            title=f"Fix loader with password={FIXTURE_SECRET}"
        )
        combined = out + err
        self.assertNotEqual(rc, 0, "a BLOCK secret must refuse the write")
        self.assertIn("[PRIVACY-REFUSAL]", combined)
        self.assertNotIn(FIXTURE_SECRET, combined)
        self._assert_untouched()

    def test_identifier_in_goal_and_next_redacts_and_the_write_proceeds(self):
        rc, out, err = self._open_step(
            goal="profile at " + USER_HOME, next_text="step at " + USER_HOME
        )
        self.assertEqual(rc, 0, err + out)
        text = self.tasks.read_text(encoding="utf-8")
        self.assertIn("Fix loader", text)
        self.assertIn("<LOCAL_USER_HOME>", text)
        self.assertNotIn(USER_HOME, text)

    def test_secret_in_close_summary_refuses_and_telemetry_stays_untouched(self):
        rc, _out, err = self._open_step()
        self.assertEqual(rc, 0, err)
        match = re.search(r"Step (\d+): Fix loader", self.tasks.read_text(encoding="utf-8"))
        self.assertIsNotNone(match, "the opened step row must exist")
        step = match.group(1)
        tasks_before = self.tasks.read_bytes()
        profiles_before = dict(self.profiles_before)

        rc, out, err = self._main([
            "--actor-id", ACTOR_A, "--close", step,
            "--summary", f"loader fixed password={FIXTURE_SECRET}",
            "--at", "2026-12-01 10:00",
        ])
        combined = out + err
        self.assertNotEqual(rc, 0, "a BLOCK secret must refuse the close")
        self.assertNotIn(FIXTURE_SECRET, combined)
        self.assertEqual(self.tasks.read_bytes(), tasks_before)
        for rel, before in profiles_before.items():
            self.assertEqual((self.root / rel).read_bytes(), before)

    def test_telemetry_summary_identifiers_redact_and_the_close_proceeds(self):
        rc, _out, err = self._main([
            "--actor-id", ACTOR_A, "--open", "--title", "Fix loader",
            "--goal", "g", "--next", "n",
            "--decided", "the connector restart procedure works",
            "--at", "2026-12-01 09:00",
        ])
        self.assertEqual(rc, 0, err)
        match = re.search(r"Step (\d+): Fix loader", self.tasks.read_text(encoding="utf-8"))
        self.assertIsNotNone(match)
        step = match.group(1)

        rc, out, err = self._main([
            "--actor-id", ACTOR_A, "--close", step,
            "--summary", "loader fixed at " + USER_HOME + ", retested clean",
            "--at", "2026-12-01 10:00",
        ])
        self.assertEqual(rc, 0, err + out)
        ledger = self.tasks.read_text(encoding="utf-8")
        for rel in PROFILE_RELS.values():
            profile = self.root / rel
            if profile.is_file():
                ledger += "\n" + profile.read_text(encoding="utf-8")
        self.assertIn("<LOCAL_USER_HOME>", ledger)
        self.assertNotIn(USER_HOME, ledger)
        self.assertIn("loader fixed", ledger)
        self.assertIn("the connector restart procedure works", ledger)


DISPATCHER_ACTOR = "acme/app::antigravity::ag-main::agent-intake-dispatcher"
DISPATCHER_PROFILE_REL = ".agents/team/agent-intake-dispatcher/profile.md"


class TestRecordStepPlanGate(unittest.TestCase):
    """P3b adjudication 3: record_step --plan (the Assignment-row text)
    through the writer gate — --assignment-open requires the dispatcher
    binding, which the test adds to the fixture registry."""

    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="privacy_int_plan_")
        self.root = Path(self._tmp).resolve()
        _build_repo(self.root)
        registry_path = self.root / ".agents" / "meta-project.json"
        data = json.loads(registry_path.read_text(encoding="utf-8"))
        data["roles"]["agent-intake-dispatcher"] = {
            "bindings": {
                "ag-main": {
                    "actor_id": DISPATCHER_ACTOR,
                    "status": "active",
                    "profile_path": DISPATCHER_PROFILE_REL,
                }
            }
        }
        registry_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        profile = self.root / DISPATCHER_PROFILE_REL
        profile.parent.mkdir(parents=True, exist_ok=True)
        profile.write_text(
            "---\nname: \"agent-intake-dispatcher\"\n---\n# Dispatcher\n",
            encoding="utf-8",
        )
        self.tasks = self.root / TASKS_REL
        self.tasks_before = self.tasks.read_bytes()

    def tearDown(self):
        shutil.rmtree(self._tmp, ignore_errors=True)

    def _main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = record_step.main(argv + ["--repo-root", str(self.root)])
        return rc, out.getvalue(), err.getvalue()

    def test_secret_in_plan_refuses_and_the_ledger_stays_byte_identical(self):
        # --plan is a validated path: the fixture is an EXISTING file whose
        # name carries the secret shape, so the path check passes and the
        # writer gate is what refuses.
        secret_name = f"notes/password={FIXTURE_SECRET}.json"
        (self.root / "notes").mkdir()
        (self.root / secret_name).write_text("{}", encoding="utf-8")
        rc, out, err = self._main([
            "--actor-id", DISPATCHER_ACTOR, "--assignment-open",
            "--title", "Wave plan",
            "--plan", secret_name,
            "--at", "2026-12-17 11:00",
        ])
        combined = out + err
        self.assertNotEqual(rc, 0, "a BLOCK secret must refuse the assignment-open")
        self.assertIn("[PRIVACY-REFUSAL]", combined)
        self.assertNotIn(FIXTURE_SECRET, combined)
        self.assertEqual(self.tasks.read_bytes(), self.tasks_before)

    def test_identifier_in_plan_redacts_and_the_assignment_opens(self):
        # --plan is a validated repository-relative path or URL — the fixture
        # path itself carries the machine-identifier shape, so what the gate
        # redacts is exactly what the Assignment row records.
        plan_rel = "sess_abc123def456/plan.json"  # PRIVACY-WAIVE: SESSION_ID
        (self.root / "sess_abc123def456").mkdir()  # PRIVACY-WAIVE: SESSION_ID
        (self.root / plan_rel).write_text("{}", encoding="utf-8")
        rc, out, err = self._main([
            "--actor-id", DISPATCHER_ACTOR, "--assignment-open",
            "--title", "Wave plan",
            "--plan", plan_rel,
            "--at", "2026-12-17 11:00",
        ])
        self.assertEqual(rc, 0, err + out)
        text = self.tasks.read_text(encoding="utf-8")
        self.assertIn("<SESSION_", text)
        self.assertNotIn("sess_abc123def456", text)  # PRIVACY-WAIVE: SESSION_ID
        self.assertIn("Wave plan", text)


class TestTriageGate(unittest.TestCase):
    """triage_incident: record-evidence/probe text + the artifact meta shape."""

    SEED = (
        "# Current and Active Project Tasks\n\n"
        "## Execution Plan and Checklist\n"
        "- [x] [acme/app::antigravity::ag-main::agent-other @ 2026-11-24 09:00] "
        "Keep me verbatim\n\n"
        "---\n\n"
        "## Delegated Subtasks and Blockers\n"
    )

    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="privacy_int_triage_")
        self.root = Path(self._tmp).resolve()
        self.tasks = self.root / "tasks.md"
        self.tasks.write_text(self.SEED, encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self._tmp, ignore_errors=True)

    def _run(self, *args):
        return _run_triage([str(a) for a in args], cwd=self.root)

    def _probe(self, entry_id, hypothesis="H1: the cached stub overwrote the build"):
        return self._run(
            "probe", "--tasks", self.tasks, "--actor", TRIAGE_ACTOR,
            "--id", entry_id,
            "--symptom", "The hook sees no session id",
            "--hypothesis", hypothesis,
            "--discriminator", "Capture one payload",
        )

    def test_extract_artifact_meta_shape_has_no_absolute_path(self):
        artifact = self.root / "capture.log"
        payload = b"capture-bytes-v1"
        artifact.write_bytes(payload)
        meta = triage_incident._extract_artifact_meta(artifact)
        self.assertEqual(
            set(meta.keys()), {"name", "sha256", "size_bytes", "mtime_utc", "path"}
        )
        self.assertEqual(meta["name"], "capture.log")
        self.assertEqual(meta["path"], "<LOCAL_ARTIFACT>")
        self.assertEqual(meta["sha256"], hashlib.sha256(payload).hexdigest())
        self.assertEqual(meta["size_bytes"], len(payload))

    def test_artifact_row_carries_placeholder_name_and_sha_and_no_absolute_path(self):
        res = self._probe("INC-201")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        artifact = self.root / "capture.log"
        payload = b"capture-bytes-v1"
        artifact.write_bytes(payload)
        res = self._run(
            "record-evidence", "--tasks", self.tasks, "--actor", TRIAGE_ACTOR,
            "--id", "INC-201",
            "--command", "python capture.py",
            "--observed", "exit=0 the payload carries the id",
            "--artifact", artifact,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        text = self.tasks.read_text(encoding="utf-8")
        self.assertIn("<LOCAL_ARTIFACT>", text)
        self.assertIn(hashlib.sha256(payload).hexdigest(), text)
        self.assertIn("capture.log", text, "the artifact name stays identifiable")
        self.assertIn("size_bytes=16", text)
        self.assertNotIn(str(artifact), text, "the absolute artifact path must not persist")
        self.assertNotIn(str(self.root), text, "no temp-root path may persist in the ledger")

    def test_secret_in_probe_text_refuses_and_ledger_stays_byte_identical(self):
        before = self.tasks.read_bytes()
        res = self._probe("INC-202", hypothesis=f"H1 password={FIXTURE_SECRET}")
        self.assertNotEqual(res.returncode, 0, "a BLOCK secret must refuse the probe")
        self.assertNotIn(FIXTURE_SECRET, res.stdout + res.stderr)
        self.assertEqual(self.tasks.read_bytes(), before)

    def test_clean_evidence_row_survives_unchanged(self):
        res = self._probe("INC-203")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        res = self._run(
            "record-evidence", "--tasks", self.tasks, "--actor", TRIAGE_ACTOR,
            "--id", "INC-203",
            "--command", "python capture.py",
            "--observed", "exit=0 ok",
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        text = self.tasks.read_text(encoding="utf-8")
        self.assertIn("cmd=`python capture.py`", text)
        self.assertIn("observed=`exit=0 ok`", text)

    # -- P3b adjudication 3: the extended surfaces -------------------------

    def _seeded_probe_with_evidence(self, entry_id):
        res = self._probe(entry_id)
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        artifact = self.root / "capture.log"
        artifact.write_bytes(b"capture-bytes-v1")
        res = self._run(
            "record-evidence", "--tasks", self.tasks, "--actor", TRIAGE_ACTOR,
            "--id", entry_id,
            "--command", "python capture.py",
            "--observed", "exit=0 ok",
            "--artifact", artifact,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        return artifact

    def test_secret_in_promote_root_cause_refuses_and_ledger_stays_untouched(self):
        self._seeded_probe_with_evidence("INC-301")
        before = self.tasks.read_bytes()
        res = self._run(
            "promote", "--tasks", self.tasks, "--actor", TRIAGE_ACTOR,
            "--id", "INC-301", "--target-role", "agent-devops",
            "--root-cause", f"the stub overwrote the config password={FIXTURE_SECRET}",
            "--fix-scope", "the connector restart procedure",
        )
        self.assertNotEqual(res.returncode, 0, "a BLOCK secret must refuse the promote")
        self.assertNotIn(FIXTURE_SECRET, res.stdout + res.stderr)
        self.assertEqual(self.tasks.read_bytes(), before)

    def test_identifier_in_promote_fix_scope_redacts_and_the_write_proceeds(self):
        self._seeded_probe_with_evidence("INC-302")
        res = self._run(
            "promote", "--tasks", self.tasks, "--actor", TRIAGE_ACTOR,
            "--id", "INC-302", "--target-role", "agent-devops",
            "--root-cause", "the cached stub overwrote the build config",
            "--fix-scope", "rebuild the bundle stored at " + USER_HOME,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        text = self.tasks.read_text(encoding="utf-8")
        self.assertIn("<LOCAL_USER_HOME>", text)
        self.assertNotIn(USER_HOME, text)
        self.assertIn("rebuild the bundle stored at", text)

    def test_secret_in_close_conclusion_refuses_and_ledger_stays_untouched(self):
        artifact = self._seeded_probe_with_evidence("INC-303")
        before = self.tasks.read_bytes()
        res = self._run(
            "close-probe", "--tasks", self.tasks, "--actor", TRIAGE_ACTOR,
            "--id", "INC-303",
            "--conclusion", f"confirmed: the payload carries the id password={FIXTURE_SECRET}",
            "--evidence-ref", "observations.md rows of the run",
            "--artifact", artifact,
        )
        self.assertNotEqual(res.returncode, 0, "a BLOCK secret must refuse the close")
        self.assertNotIn(FIXTURE_SECRET, res.stdout + res.stderr)
        self.assertEqual(self.tasks.read_bytes(), before)

    def test_identifier_in_close_conclusion_redacts_and_the_close_proceeds(self):
        artifact = self._seeded_probe_with_evidence("INC-304")
        res = self._run(
            "close-probe", "--tasks", self.tasks, "--actor", TRIAGE_ACTOR,
            "--id", "INC-304",
            "--conclusion", "confirmed: the capture lives at " + USER_HOME + r"\capture.log",
            "--evidence-ref", "observations.md rows of the run",
            "--artifact", artifact,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        text = self.tasks.read_text(encoding="utf-8")
        self.assertIn("<LOCAL_USER_HOME>", text)
        self.assertNotIn(USER_HOME, text)
        self.assertIn("closure", text)


def _run_update_main(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = update_main(argv)
    return rc, out.getvalue(), err.getvalue()


def _apply_with_plan_file(tmp: Path):
    """A full plan+apply round trip on fixture repos; returns (target, plan_file)."""
    origin, first_sha = _make_origin_repo(tmp)
    target = _make_target(tmp)
    cache = _make_cache_dir(tmp / "cache", first_sha)
    rc, out, err = _run_update_main([
        "plan", "--repo-root", str(target), "--source", str(origin),
        "--ref", "main", "--cache-dir", str(cache),
    ])
    assert rc == 0, f"plan must succeed: {err}"
    plan_file = tmp / "approved-plan.json"
    plan_file.write_text(out, encoding="utf-8")
    rc, _out, err = _run_update_main([
        "apply", "--repo-root", str(target), "--source", str(origin),
        "--ref", "main", "--plan-file", str(plan_file),
        "--installation", INSTALLATION_ID, "--actor", ACTOR_ID,
    ])
    assert rc == 0, f"apply must succeed: {err}"
    return target, plan_file


def _latest_update_report(target: Path):
    report_dir = target / ".agents" / "reports" / INSTALLATION_ID / "update"
    candidates = [
        p for p in sorted(report_dir.glob("*.json")) if p.name != "latest.json"
    ]
    assert candidates, f"no update report written in {report_dir}"
    path = candidates[-1]
    return path, json.loads(path.read_text(encoding="utf-8"))


class TestUpdateReportPlanFile(unittest.TestCase):
    """The update engine: approved_plan_file becomes name+sha256; the report
    and the framework lock carry no absolute local path."""

    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="privacy_int_update_")
        self.tmp = Path(self._tmp).resolve()

    def tearDown(self):
        shutil.rmtree(self._tmp, ignore_errors=True)

    def test_approved_plan_file_carries_name_and_sha_and_no_absolute_path(self):
        target, plan_file = _apply_with_plan_file(self.tmp)
        path, report = _latest_update_report(target)
        apf = report["approved_plan_file"]
        self.assertIsInstance(
            apf, dict, "approved_plan_file must be a name+sha record, not a path"
        )
        self.assertEqual(apf["name"], plan_file.name)
        self.assertEqual(
            apf["sha256"], hashlib.sha256(plan_file.read_bytes()).hexdigest()
        )
        report_text = path.read_text(encoding="utf-8")
        self.assertNotIn(str(plan_file), report_text)
        self.assertIsNone(
            ABS_PATH_RE.search(report_text),
            "the update report must carry no absolute local path",
        )

    def test_framework_lock_and_report_carry_no_absolute_local_paths(self):
        target, _plan_file = _apply_with_plan_file(self.tmp)
        path, _report = _latest_update_report(target)
        lock_text = (target / ".agents" / "framework-lock.json").read_text(
            encoding="utf-8"
        )
        # P3b adjudication 1: the provenance transform landed — NO lock field
        # carries an absolute local path (the wave-2 single-field exclusion
        # for source.repository is gone).
        self.assertIsNone(
            ABS_PATH_RE.search(lock_text),
            "the framework lock must carry no absolute local path",
        )
        self.assertIsNone(
            ABS_PATH_RE.search(path.read_text(encoding="utf-8")),
            "the update report must carry no absolute local path",
        )

    def test_apply_without_plan_file_keeps_approved_plan_file_null(self):
        origin, _first_sha = _make_origin_repo(self.tmp)
        target = _make_target(self.tmp)
        rc, _out, err = _run_update_main([
            "apply", "--repo-root", str(target), "--source", str(origin),
            "--ref", "main",
            "--installation", INSTALLATION_ID, "--actor", ACTOR_ID,
        ])
        self.assertEqual(rc, 0, err)
        _path, report = _latest_update_report(target)
        self.assertIsNone(report["approved_plan_file"])

    def test_apply_stdout_result_payload_carries_no_absolute_plan_file(self):
        """A13-P5 (weak_spots:65 residual 2): the apply-result payload's
        approved_plan_file is the portable {name, sha256} record — the same
        form the report carries — NOT the raw absolute plan_file path. The
        transient stdout leaks no machine-local path."""
        origin, first_sha = _make_origin_repo(self.tmp)
        target = _make_target(self.tmp)
        cache = _make_cache_dir(self.tmp / "cache", first_sha)
        rc, out, err = _run_update_main([
            "plan", "--repo-root", str(target), "--source", str(origin),
            "--ref", "main", "--cache-dir", str(cache),
        ])
        self.assertEqual(rc, 0, err)
        plan_file = self.tmp / "approved-plan.json"
        plan_file.write_text(out, encoding="utf-8")
        rc, out, err = _run_update_main([
            "apply", "--repo-root", str(target), "--source", str(origin),
            "--ref", "main", "--plan-file", str(plan_file),
            "--installation", INSTALLATION_ID, "--actor", ACTOR_ID,
        ])
        self.assertEqual(rc, 0, err)
        result = json.loads(out)
        apf = result["approved_plan_file"]
        self.assertIsInstance(
            apf, dict,
            "approved_plan_file must be the portable {name, sha256} record, "
            "not the raw absolute path",
        )
        self.assertEqual(apf["name"], plan_file.name)
        self.assertNotIn(
            str(plan_file), out,
            "the apply-result stdout must not echo the raw plan_file path "
            "(the approved_plan_file record carries the name+sha, not the "
            "absolute local path)",
        )

    def test_apply_stdout_result_payload_carries_no_absolute_report_path(self):
        """A66 Leg 1 (the report_path residual - the A13-P5 disclosure's
        follow-up, the owner's SANITIZE word): the apply-result payload's
        report_path is the repo-relative portable form (the payload's own
        RELPATH convention - journal/lock are relative), so the transient
        stdout leaks no machine-specific path; the operational utility
        survives - the relative form still locates the saved report."""
        origin, first_sha = _make_origin_repo(self.tmp)
        target = _make_target(self.tmp)
        cache = _make_cache_dir(self.tmp / "cache", first_sha)
        rc, out, err = _run_update_main([
            "plan", "--repo-root", str(target), "--source", str(origin),
            "--ref", "main", "--cache-dir", str(cache),
        ])
        self.assertEqual(rc, 0, err)
        plan_file = self.tmp / "approved-plan.json"
        plan_file.write_text(out, encoding="utf-8")
        rc, out, err = _run_update_main([
            "apply", "--repo-root", str(target), "--source", str(origin),
            "--ref", "main", "--plan-file", str(plan_file),
            "--installation", INSTALLATION_ID, "--actor", ACTOR_ID,
        ])
        self.assertEqual(rc, 0, err)
        result = json.loads(out)
        report_rel = result["report_path"]
        self.assertIsInstance(report_rel, str)
        self.assertTrue(
            report_rel, "the report was saved - report_path is not None")
        self.assertIsNone(
            ABS_PATH_RE.search(report_rel),
            "report_path must be the repo-relative form, not the absolute "
            "machine-local path (the owner's SANITIZE decision on the "
            "A13-P5 disclosed residual)",
        )
        self.assertNotIn(
            "Users", report_rel, "no machine username in the payload")
        self.assertTrue(
            (target / report_rel).is_file(),
            "the relative form must still locate the saved report - the "
            "operational utility the disclosure preserved",
        )
        self.assertIsNone(
            ABS_PATH_RE.search(out),
            "the apply stdout carries no absolute local path at all - the "
            "zero-absolute-paths contract of the A13-P5 disclosure",
        )

    def test_apply_refused_stderr_carries_no_absolute_plan_file(self):
        """A13-P5 (weak_spots:65 residual 1): the --plan path-validation
        refusal (the APPLY_REFUSED envelope + its [APPLY-REFUSED] line) does
        not echo the raw absolute plan_file path on stderr."""
        target = _make_target(self.tmp)
        bad_plan = self.tmp / "bad-plan.json"
        bad_plan.write_text(json.dumps({"not": "a plan"}), encoding="utf-8")
        rc, _out, err = _run_update_main([
            "apply", "--repo-root", str(target),
            "--plan-file", str(bad_plan),
            "--installation", INSTALLATION_ID, "--actor", ACTOR_ID,
        ])
        self.assertEqual(rc, 1, "a non-plan file must be refused")
        self.assertIn("APPLY_REFUSED", err)
        self.assertNotIn(
            str(bad_plan), err,
            "the refusal must not echo the absolute plan_file path",
        )
        self.assertIsNone(
            ABS_PATH_RE.search(err),
            "the refusal must carry no absolute local path on stderr",
        )


class TestLockProvenanceTransform(unittest.TestCase):
    """P3b adjudication 1: the lock's source.repository form — URL-like
    values stay verbatim; any other value becomes <LOCAL_SOURCE>#<sha256[:12]>.
    """

    def test_url_like_values_stay_verbatim(self):
        from scripts.update_meta_project import _provenance_repository

        self.assertEqual(
            _provenance_repository("https://github.com/vlv-code/meta-project"),
            "https://github.com/vlv-code/meta-project",
        )
        self.assertEqual(
            _provenance_repository("file:///srv/framework-cache"),
            "file:///srv/framework-cache",
        )

    def test_local_path_becomes_a_traced_placeholder(self):
        import hashlib as _h

        from scripts.update_meta_project import _provenance_repository

        value = r"C:\Users\somebody\origin-repo"  # PRIVACY-WAIVE: LOCAL_USER_PATH
        expected = "<LOCAL_SOURCE>#" + _h.sha256(value.encode("utf-8")).hexdigest()[:12]
        self.assertEqual(_provenance_repository(value), expected)
        self.assertNotIn("Users", _provenance_repository(value))

    def test_transform_is_idempotent_and_passes_sentinels(self):
        from scripts.update_meta_project import _provenance_repository

        once = _provenance_repository(r"/srv/origin-repo")
        self.assertEqual(_provenance_repository(once), once)
        self.assertEqual(_provenance_repository("unknown"), "unknown")
        self.assertEqual(_provenance_repository(""), "")

    def test_windows_drive_file_url_is_transformed_not_verbatim(self):
        """A13-P5 (weak_spots:64): a file:// URL carrying a WINDOWS DRIVE
        path is not portable — it leaks the machine path (the very class this
        transform exists to remove). It converts to the traced placeholder
        like a bare local path; a POSIX file:// URL stays verbatim (the
        pinned contract above), as does every non-file scheme."""
        import hashlib as _h

        from scripts.update_meta_project import _provenance_repository

        value = "file:///C:/Users/somebody/framework-cache"  # PRIVACY-WAIVE: LOCAL_USER_PATH
        result = _provenance_repository(value)
        self.assertEqual(
            result,
            "<LOCAL_SOURCE>#"
            + _h.sha256(value.encode("utf-8")).hexdigest()[:12],
            "a Windows-drive file:// URL must convert to the traced placeholder",
        )
        self.assertNotIn("Users", result)
        self.assertIsNone(ABS_PATH_RE.search(result))
        # The POSIX file:// URL stays verbatim (the pinned contract).
        self.assertEqual(
            _provenance_repository("file:///srv/framework-cache"),
            "file:///srv/framework-cache",
        )


class TestManageReportsVerifyPrivacy(unittest.TestCase):
    """manage_reports verify: BLOCK findings fail; REVIEW/INFO are reported."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.mkdtemp(prefix="privacy_int_verify_")
        cls.tmp = Path(cls._tmp).resolve()
        cls.target, _plan_file = _apply_with_plan_file(cls.tmp)
        cls.report_path, cls.clean_report = _latest_update_report(cls.target)
        cls.clean_text = cls.report_path.read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls._tmp, ignore_errors=True)

    def setUp(self):
        self._var_tmp = tempfile.mkdtemp(prefix="privacy_int_verify_var_")
        self.var_root = Path(self._var_tmp).resolve()

    def tearDown(self):
        shutil.rmtree(self._var_tmp, ignore_errors=True)

    def _variant(self, name, origin_text):
        data = json.loads(self.clean_text)
        data["source"]["origin"] = origin_text
        path = self.var_root / name
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return path

    def _verify(self, report_path, *extra):
        return subprocess.run(
            [
                sys.executable, str(MANAGE_SCRIPT), "verify",
                "--report", str(report_path), "--type", "update",
                "--repo-root", str(self.target), "--json", *extra,
            ],
            capture_output=True, text=True, encoding="utf-8",
            cwd=str(self.var_root),
        )

    def test_block_finding_fails_verify_and_echoes_no_value(self):
        path = self._variant("block.json", f"upstream password={FIXTURE_SECRET}")
        res = self._verify(path)
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        combined = res.stdout + res.stderr
        self.assertNotIn(FIXTURE_SECRET, combined, "verify must not echo the value")
        payload = json.loads(res.stdout)
        self.assertFalse(payload["valid"])
        joined = " ".join(payload["errors"])
        self.assertIn("privacy", joined.lower())
        self.assertIn("CREDENTIAL", joined)

    def test_review_finding_is_reported_but_not_fatal(self):
        path = self._variant("review.json", "upstream contact ivan.petrov@pec-corp.ru")  # PRIVACY-WAIVE: EMAIL
        res = self._verify(path)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        combined = res.stdout + res.stderr
        self.assertNotIn("ivan.petrov@pec-corp.ru", combined)  # PRIVACY-WAIVE: EMAIL
        payload = json.loads(res.stdout)
        self.assertTrue(payload["valid"])
        privacy = payload.get("privacy") or {}
        findings = privacy.get("findings") or []
        self.assertTrue(
            any(f["category"] == "EMAIL" for f in findings),
            f"the REVIEW email must be reported: {privacy}",
        )

    def test_clean_report_has_no_privacy_findings(self):
        res = self._verify(self.report_path)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        payload = json.loads(res.stdout)
        self.assertTrue(payload["valid"])
        privacy = payload.get("privacy") or {}
        self.assertEqual(privacy.get("block", 0), 0)
        self.assertEqual(privacy.get("review", 0), 0)

    def test_block_without_type_still_fails(self):
        path = self._variant("block-notype.json", f"upstream password={FIXTURE_SECRET}")
        res = subprocess.run(
            [
                sys.executable, str(MANAGE_SCRIPT), "verify",
                "--report", str(path), "--repo-root", str(self.target), "--json",
            ],
            capture_output=True, text=True, encoding="utf-8",
            cwd=str(self.var_root),
        )
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertNotIn(FIXTURE_SECRET, res.stdout + res.stderr)


if __name__ == "__main__":
    unittest.main()