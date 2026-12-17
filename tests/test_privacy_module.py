#!/usr/bin/env python3
"""Lane P1 (Assignment 13, plan 2026-12-17 section 4): the privacy module
contract — ``scripts/_privacy.py``.

RED first, per the wave-1 packet: the PEC-like secret scenarios (key header,
password= in a URL, token=, .env values), both Windows path styles with
spaces and unicode, UNC with IP, ``sess_*`` ids, ``DOMAIN\\user``, RFC1918
ranges, emails, internal DNS suffixes; the false-positive control (ordinary
ledger prose, identifiers like ``user_path``); the no-raw-value contract;
alias stability; refuse-on-secret.

The locked API: ``classify(text, *, categories=None) -> list[Finding]``,
``redact(text) -> (text, findings)`` with stable per-call aliases,
``sanitize_or_refuse(text, *, context)`` raising ``PrivacyRefusal`` on
BLOCK-severity secrets with a message that echoes no value. A Finding
carries category, severity, line, column, digest8 — NEVER the raw matched
value. Zero-dependency: Python 3.10+ stdlib only.
"""
from __future__ import annotations

import dataclasses
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts._privacy import (  # noqa: E402
    CATEGORY_SEVERITY,
    Finding,
    PrivacyRefusal,
    classify,
    redact,
    sanitize_or_refuse,
)

PEM = (
    "-----BEGIN OPENSSH PRIVATE KEY-----\n"  # PRIVACY-WAIVE: PRIVATE_KEY
    "b3BlbnNzaC1rZXktdjEAAAAA\n"
    "-----END OPENSSH PRIVATE KEY-----"
)
SECRETS_SUBSTRINGS = (
    "OPENSSH",
    "b3BlbnNzaC1rZXktdjEAAAAA",
    "hunter2xyz",
    "adm_zhuravlev",
    "alice",
    "bob",
    "sess_55af",
    "pec-corp",
    "S3cr3t-pass",
)


class TestSecretsAreBlock(unittest.TestCase):
    """BLOCK-severity secrets: refused at the writer, echoed nowhere."""

    def test_pem_private_key_header_is_block_and_refused(self):
        findings = classify(PEM)
        cats = {f.category for f in findings}
        self.assertIn("PRIVATE_KEY", cats)
        for f in findings:
            if f.category == "PRIVATE_KEY":
                self.assertEqual(f.severity, "BLOCK")
        with self.assertRaises(PrivacyRefusal) as ctx:
            sanitize_or_refuse(PEM, context="record_obs --issue")
        msg = str(ctx.exception)
        for secret in ("OPENSSH", "b3BlbnNzaC1rZXktdjEAAAAA", "PRIVATE KEY-----"):
            self.assertNotIn(secret, msg, "the refusal must echo no value")

    def test_password_in_url_is_credential_block(self):
        text = "https://svc-bot:S3cr3t-pass@db-host/meta-project/x"  # PRIVACY-WAIVE: CREDENTIAL
        findings = classify(text)
        self.assertEqual(
            [f.category for f in findings], ["CREDENTIAL"],
            "the credential URL is the finding; the overlapping nested spans "
            "are subsumed by the higher-priority category",
        )
        self.assertEqual(findings[0].severity, "BLOCK")
        out, _ = redact(text)
        self.assertNotIn("S3cr3t-pass", out)
        self.assertIn("<CREDENTIAL>", out)

    def test_token_assignment_is_credential_block(self):
        text = "token=ghp_16C7e42F292c6912E7710c838347Ae172B7x and pwd: hunter2xyz"  # PRIVACY-WAIVE: CREDENTIAL
        findings = [f for f in classify(text) if f.category == "CREDENTIAL"]
        self.assertEqual(len(findings), 2, "token= and pwd: both are credentials")
        self.assertTrue(all(f.severity == "BLOCK" for f in findings))

    def test_env_style_key_values_are_credential_block(self):
        text = "API_KEY=sk_live_4eC39HqLyjWDarjtT1zdp7dc\nDB_PASSWORD=hunter2-xyz\n"  # PRIVACY-WAIVE: CREDENTIAL
        findings = [f for f in classify(text) if f.category == "CREDENTIAL"]
        self.assertEqual(len(findings), 2, "both .env-style lines are credentials")

    def test_refusal_never_echoes_the_value(self):
        with self.assertRaises(PrivacyRefusal) as ctx:
            sanitize_or_refuse("password=hunter2xyz", context="record_step --summary")  # PRIVACY-WAIVE: CREDENTIAL
        msg = str(ctx.exception)
        self.assertNotIn("hunter2xyz", msg)
        self.assertNotIn("password=", msg)
        self.assertIn("record_step --summary", msg, "the context is the caller's label")


class TestPathsAndIdentifiers(unittest.TestCase):
    """REDACT-at-writer / BLOCK-at-checker identifier categories."""

    def test_windows_slash_user_path_redacts_the_home_prefix(self):
        text = "C:/Users/adm_zhuravlev/Documents/antigravity/meta-project/scripts/x.py"  # PRIVACY-WAIVE: LOCAL_USER_PATH
        findings = classify(text)
        self.assertEqual([f.category for f in findings], ["LOCAL_USER_PATH"])
        out, _ = redact(text)
        self.assertEqual(
            out, "<LOCAL_USER_HOME>/Documents/antigravity/meta-project/scripts/x.py",
            "the home prefix is replaced; the technical tail is preserved",
        )
        self.assertNotIn("adm_zhuravlev", out)

    def test_windows_backslash_temp_path_with_spaces_and_shortname(self):
        text = r"C:\Users\ADM ZH~1\AppData\Local\Temp\tmpaa3iws2i\held.lock"  # PRIVACY-WAIVE: LOCAL_TEMP_PATH
        findings = classify(text)
        self.assertEqual([f.category for f in findings], ["LOCAL_TEMP_PATH"])
        out, _ = redact(text)
        self.assertEqual(out, "<LOCAL_TEMP>")
        self.assertNotIn("ADM", out)

    def test_posix_tmp_is_local_temp(self):
        text = "the run wrote /tmp/tmpaa3iws2i/observations.md and stopped"  # PRIVACY-WAIVE: LOCAL_TEMP_PATH
        findings = classify(text)
        self.assertEqual([f.category for f in findings], ["LOCAL_TEMP_PATH"])
        out, _ = redact(text)
        self.assertIn("<LOCAL_TEMP>", out)
        self.assertNotIn("tmpaa3iws2i", out)

    def test_unicode_user_path(self):
        text = "report at C:/Users/Юзер/Отчёт.md ready"  # PRIVACY-WAIVE: LOCAL_USER_PATH
        findings = classify(text)
        self.assertEqual([f.category for f in findings], ["LOCAL_USER_PATH"])
        out, _ = redact(text)
        self.assertEqual(out, "report at <LOCAL_USER_HOME>/Отчёт.md ready")

    def test_unc_path_with_ip_is_one_unc_finding(self):
        text = r"copy from \\192.168.1.10\share\data.csv now"  # PRIVACY-WAIVE: UNC_PATH
        findings = classify(text)
        self.assertEqual([f.category for f in findings], ["UNC_PATH"],
                         "the nested internal IP is subsumed by the UNC match")
        out, _ = redact(text)
        self.assertIn("<UNC_SHARE>", out)
        self.assertNotIn("192.168", out)

    def test_domain_account_aliases_are_stable_per_call(self):
        text = r"logged in as CORP\alice from CORP\alice, then CORP\bob joined"  # PRIVACY-WAIVE: DOMAIN_ACCOUNT
        findings = classify(text)
        self.assertEqual([f.category for f in findings], ["DOMAIN_ACCOUNT"] * 3)
        out, _ = redact(text)
        self.assertEqual(out.count("<USER_01>"), 2, "the same account keeps one alias")
        self.assertEqual(out.count("<USER_02>"), 1)
        self.assertNotIn("alice", out)
        self.assertNotIn("bob", out)

    def test_session_id_alias(self):
        text = "session sess_55af3c9d12ab41 opened the ledger"  # PRIVACY-WAIVE: SESSION_ID
        findings = classify(text)
        self.assertEqual([f.category for f in findings], ["SESSION_ID"])
        self.assertEqual(
            findings[0].severity, "REVIEW",
            "plan amendment 1 (packet h-7fe9f41e1ab0): SESSION_ID is REVIEW",
        )
        out, _ = redact(text)
        self.assertIn("<SESSION_01>", out)
        self.assertNotIn("sess_55af", out)

    def test_rfc1918_hits_and_documentation_ip_allowlist(self):
        internal = "hosts 192.168.1.55, 10.0.0.7 and 172.16.4.9 are internal"  # PRIVACY-WAIVE: INTERNAL_IP
        findings = classify(internal)
        self.assertEqual([f.category for f in findings], ["INTERNAL_IP"] * 3)
        out, _ = redact(internal)
        self.assertNotIn("192.168", out)
        safe = ("docs 192.0.2.1, 198.51.100.4, 203.0.113.9, 127.0.0.1 and "
                "localhost are safe")
        self.assertEqual(classify(safe), [],
                         "RFC5737 documentation IPs, loopback and localhost "
                         "are allowlisted")

    def test_internal_dns_suffixes_hit_and_public_domains_do_not(self):
        hits = "names build-agent.internal, nas.lan, printer.local, dc01.corp hit"  # PRIVACY-WAIVE: INTERNAL_DNS
        findings = classify(hits)
        self.assertEqual([f.category for f in findings], ["INTERNAL_DNS"] * 4)
        misses = "example.com, dc01.corp.example.com and files.lan.example.net miss"
        self.assertEqual(classify(misses), [],
                         "a public domain merely containing an internal suffix "
                         "as a label is not a finding")

    def test_hostname_best_effort_desktop_laptop(self):
        text = "the run died on DESKTOP-QR4T2ZB again"  # PRIVACY-WAIVE: HOSTNAME
        findings = classify(text)
        self.assertEqual([f.category for f in findings], ["HOSTNAME"])
        out, _ = redact(text)
        self.assertIn("<SERVER_01>", out)
        self.assertNotIn("DESKTOP-QR4T2ZB", out)  # PRIVACY-WAIVE: HOSTNAME
        self.assertEqual(classify("a laptop bag and DESKTOP alone"), [])

    def test_bare_server_token_after_unc_uses_the_server_alias(self):
        text = r"the share \\SRV01\data and later SRV01 itself"  # PRIVACY-WAIVE: HOSTNAME, PRIVACY-WAIVE: UNC_PATH
        findings = classify(text)
        self.assertEqual(
            sorted(f.category for f in findings), ["HOSTNAME", "UNC_PATH"],
            "the bare repeat of a UNC server is a host reference",
        )
        out, _ = redact(text)
        self.assertIn("<UNC_SHARE>", out)
        self.assertEqual(out.count("<SERVER_01>"), 1)
        self.assertNotIn("SRV01", out)  # PRIVACY-WAIVE: HOSTNAME


class TestEmail(unittest.TestCase):
    def test_email_is_review_and_example_domains_are_allowlisted(self):
        text = ("write ivan.petrov@pec-corp.ru or dev@example.com, "  # PRIVACY-WAIVE: EMAIL
                "team@example.org, root@example.net")
        findings = classify(text)
        self.assertEqual([f.category for f in findings], ["EMAIL"])
        self.assertEqual(findings[0].severity, "REVIEW")
        out, _ = redact(text)
        self.assertIn("<EMAIL_01>", out)
        self.assertNotIn("ivan.petrov", out)
        self.assertIn("dev@example.com", out, "the allowlisted domain is untouched")

    def test_rfc2606_reserved_tlds_are_allowlisted(self):
        # Plan amendment 2 (packet h-7fe9f41e1ab0): the reserved TLDs
        # (.invalid, .test, .example) beside example.com/org/net — the
        # fixture and CI emails stop reporting; a real-TLD email still
        # reports.
        safe = ("fixtures tests@meta-project.invalid and ci@smoke.test and "
                "demo@placeholder.example report nothing")
        self.assertEqual(classify(safe), [])
        real = classify("contact ops@pec-corp.ru today")  # PRIVACY-WAIVE: EMAIL
        self.assertEqual([f.category for f in real], ["EMAIL"],
                         "a real-TLD address still reports")


class TestAllowlistAndControls(unittest.TestCase):
    """False-positive control: the module must not eat ordinary content."""

    def test_already_redacted_placeholders_are_never_findings(self):
        text = ("<LOCAL_USER_HOME>/Documents/x.md <LOCAL_TEMP> <UNC_SHARE> "
                "<USER_01> <SERVER_02> <SESSION_01> <EMAIL_01> "
                "%LOCALAPPDATA% %APPDATA%")
        self.assertEqual(classify(text), [])

    def test_ordinary_ledger_prose_is_clean(self):
        prose = (
            "- [x] Step 390: the lock protocol fixed; numstat removals = the "
            "sanctioned baseline set; cause: msvcrt LK_LOCK exhaustion (10 "
            "retries at 1 s); solution: retry loop with a 120 s deadline; "
            "sha256 9f2c1ab3; size 4096 bytes; verify: python tests/run_parallel.py "
            "rc=0; author stamp 2026-12-17 10:06; assignment 12; route mode."
        )
        self.assertEqual(classify(prose), [])

    def test_identifier_controls_are_clean(self):
        controls = (
            "the user_path and user_home identifiers; the Users guide; "
            "myserver.example.com; token: the usual flow; password strength "
            "matters; secret sauce; C:/Users alone is not a match; "
            "the token: the bearer flow applies"
        )
        self.assertEqual(classify(controls), [])


class TestFalsePositiveClasses(unittest.TestCase):
    """The repository-wide audit-tree run of 2026-12-17 exposed three
    false-positive classes in the first pattern set (roughly 900 BLOCK hits
    where the plan section 2 baseline holds a handful): C-escape sequences
    read as DOMAIN\\user, JS/regex double-backslash literals read as UNC,
    and the Windows extended-length prefixes read as UNC. Each class is a
    lock now — and the true positives must survive the fix."""

    BS = chr(92)  # built with chr(92): no escape ambiguity in the fixture

    def test_backslash_escape_sequences_are_not_domain_accounts(self):
        BS = self.BS
        texts = [
            'write_text("# Passport' + BS + 'n", encoding="utf-8")',
            "two lines" + BS + "n and one more" + BS + "n",
            "cmd=edited" + BS + "nline text",
            "a" + BS + "tb" + BS + "rc",
            "u" + BS + "x41y value",
        ]
        for text in texts:
            with self.subTest(text=text[:34]):
                cats = [f.category for f in classify(text)
                        if f.category == "DOMAIN_ACCOUNT"]
                self.assertEqual(cats, [], "escape sequences are not accounts")

    def test_double_backslash_literals_are_not_unc(self):
        BS = self.BS
        texts = [
            'var pat = pattern.trim().split("' + BS + BS + '").join("/");',
            'x.replace(/[.*+?^${}()|[\\]' + BS + BS + '-]/g, "' + BS + BS + '$&");',
            'prefix = "' + BS + BS + '";',
        ]
        for text in texts:
            with self.subTest(text=text[:40]):
                self.assertEqual(classify(text), [], "code literals are not paths")

    def test_windows_extended_length_prefix_is_not_unc(self):
        BS = self.BS
        for text in (
            '_WIN_PREFIX = "' + BS * 4 + "?" + BS * 2 + '"',
            '_WIN_UNC_PREFIX = "' + BS * 4 + "?UNC" + BS * 2 + '"',
        ):
            with self.subTest(text=text[:30]):
                self.assertEqual(classify(text), [],
                                 "the extended-length prefix is a path form, "
                                 "not a share")

    def test_the_true_positives_still_hit_after_the_fix(self):
        BS = self.BS
        self.assertIn(
            "DOMAIN_ACCOUNT",
            [f.category for f in classify("logged in as CORP" + BS + "alice")],
        )
        self.assertIn(
            "DOMAIN_ACCOUNT",
            [f.category for f in classify("then CORP" + BS + "bob joined")],
            "an account starting with a letter that is also an escape "
            "(\\b, \\f, \\v) must still be found",
        )
        unc = classify(
            "copy from " + BS * 2 + "192.168.1.10" + BS + "share"  # PRIVACY-WAIVE: INTERNAL_IP
            + BS + "data.csv now"
        )
        self.assertIn("UNC_PATH", [f.category for f in unc])

    # -- the residual audit-tree classes of the same run (2026-12-17) -------

    def test_single_letter_escape_values_are_not_accounts(self):
        # Regex escapes after a word character (\s+ \d \b os\.): the
        # one-letter "user" part is the discriminator — a real account is
        # two or more letters (CORP\bob survives; \b stays out of the  # PRIVACY-WAIVE: DOMAIN_ACCOUNT
        # escape-letter exclusion for that reason).
        BS = self.BS
        texts = (
            'pattern = r"' + BS + 'bif' + BS + 's+defined' + BS + 's+" + name',
            '_RE = re.compile(r"<!--' + BS + 's*red-zone-policy' + BS
            + 's*:(.*?)-->")',
            'parts = r"' + BS + 's+in' + BS + 's+(?:os' + BS + '.)?environ'
            + BS + 'b"',
        )
        for text in texts:
            with self.subTest(text=text[:40]):
                cats = [f.category for f in classify(text)
                        if f.category == "DOMAIN_ACCOUNT"]
                self.assertEqual(cats, [], "regex escapes are not accounts")

    def test_code_assignments_are_not_credentials(self):
        # `token = <identifier>` and `token = hashlib.sha256(...)` are code;
        # and the key/value separator must never cross a newline (the
        # audit's cross-line FP: "if not secret:" plus the next line).
        for text in (
            "token = _failure_window_token(repo_root, payload)",
            "token = hashlib.sha256(str(repo_root).encode()).hexdigest()[:16]",
            "if not secret:\n    return False",
            "secret = compute_key(repo)",
        ):
            with self.subTest(text=text[:40]):
                cats = [f.category for f in classify(text)
                        if f.category == "CREDENTIAL"]
                self.assertEqual(cats, [], "code assignments are not secrets")

    def test_quoted_and_mixed_values_are_still_credentials(self):
        for text in (
            'token = "hunter2xyz"',  # PRIVACY-WAIVE: CREDENTIAL
            "token=abcdef123",  # PRIVACY-WAIVE: CREDENTIAL
            "API_KEY=sk_live_4eC39HqLyjWDarjtT1zdp7dc",  # PRIVACY-WAIVE: CREDENTIAL
        ):
            with self.subTest(text=text[:30]):
                cats = [f.category for f in classify(text)
                        if f.category == "CREDENTIAL"]
                self.assertTrue(cats, "a quoted or digit-bearing value is a secret")

    def test_regex_escape_pipes_are_not_unc(self):
        BS = self.BS
        text = 'parts = re.split(r"(?<!' + BS + BS + ')' + BS + '|", last_line)'
        self.assertEqual(classify(text), [],
                         "a regex lookbehind escape is not a share path")

    def test_deterministic_tmp_names_are_not_local_temp(self):
        # The mktemp shape (a random ephemeral directory) is the leak class;
        # deterministic CI names like /tmp/trusted_gate are portable content.
        for text in (
            "mkdir -p /tmp/trusted_gate",
            'git show "$BASE_SHA:scripts/x.py" > /tmp/trusted_gate/check.py',
        ):
            with self.subTest(text=text[:40]):
                self.assertEqual(classify(text), [],
                                 "deterministic CI temp names are portable")
        cats = [f.category for f in classify("/tmp/tmpaa3iws2i/observations.md")]  # PRIVACY-WAIVE: LOCAL_TEMP_PATH
        self.assertIn("LOCAL_TEMP_PATH", cats, "the mktemp shape still hits")

    # -- the second residual round of the full-tree audit ------------------

    def test_dunder_placeholder_constants_are_not_credentials(self):
        text = 'var ZERO_DEPTH_TOKEN = "__ZERO_DEPTH_DIR__";'
        cats = [f.category for f in classify(text)
                if f.category == "CREDENTIAL"]
        self.assertEqual(cats, [], "a placeholder constant is not a secret")

    def test_lowercase_path_fragments_are_not_domain_accounts(self):
        BS = self.BS
        for text in (
            "installPath under cache" + BS + "meta-project" + BS + "me",
            "resources" + BS + "glm" + BS + "zcode.cjs",
            "under ..." + BS + "meta-project" + BS + "meta-project"
            + BS + "1.0.0-beta.7",
        ):
            with self.subTest(text=text[:40]):
                cats = [f.category for f in classify(text)
                        if f.category == "DOMAIN_ACCOUNT"]
                self.assertEqual(cats, [],
                                 "relative path fragments are not accounts")

    def test_markdown_escaped_underscores_are_not_domain_accounts(self):
        BS = self.BS
        text = "ложится в существующий delegation" + BS + "_level."
        cats = [f.category for f in classify(text)
                if f.category == "DOMAIN_ACCOUNT"]
        self.assertEqual(cats, [], "a markdown escape is not an account")

    def test_python_attribute_access_is_not_internal_dns(self):
        text = ("clock.datetime.now.side_effect = lambda tz=None: self.UTC "
                "if tz is not None else self.LOCAL")
        self.assertEqual(classify(text), [],
                         "an uppercase attribute access is not a DNS name")


class TestContract(unittest.TestCase):
    """The locked shape: no raw values, stable aliases, portable forms."""

    MIXED = (
        PEM + "\n"
        "password=hunter2xyz\n"  # PRIVACY-WAIVE: CREDENTIAL
        "C:/Users/adm_zhuravlev/x.log\n"  # PRIVACY-WAIVE: LOCAL_USER_PATH
        r"CORP\alice sess_55af3c9d12ab" + "\n"  # PRIVACY-WAIVE: DOMAIN_ACCOUNT, PRIVACY-WAIVE: SESSION_ID
        "ivan@pec-corp.ru"  # PRIVACY-WAIVE: EMAIL
    )

    def test_findings_carry_no_raw_value(self):
        findings = classify(self.MIXED)
        self.assertTrue(findings, "the mixed fixture must produce findings")
        names = {f.name for f in dataclasses.fields(Finding)}
        for f in findings:
            self.assertEqual(
                names, {"category", "severity", "line", "column", "digest8"},
                "the Finding dataclass carries no raw-value field",
            )
            self.assertRegex(f.digest8, r"^[0-9a-f]{8}$")
            for value in dataclasses.asdict(f).values():
                text = str(value)
                for secret in SECRETS_SUBSTRINGS:
                    self.assertNotIn(secret, text,
                                     "a finding field echoes a raw value")
        # Findings arrive in document order.
        keyed = [(f.line, f.column) for f in findings]
        self.assertEqual(keyed, sorted(keyed))
        out, _ = redact(self.MIXED)
        for secret in SECRETS_SUBSTRINGS:
            self.assertNotIn(secret, out, "the redacted text echoes a raw value")

    def test_a_private_key_block_is_fully_redacted_not_just_its_header(self):
        # The fixture above proves the point: a redactor that replaces only
        # the BEGIN header leaves the key material and the END line behind.
        out, findings = redact(PEM)
        self.assertEqual(out, "<PRIVATE_KEY>")
        self.assertTrue(any(f.category == "PRIVATE_KEY" for f in findings))
        for secret in ("OPENSSH", "b3BlbnNzaC1rZXktdjEAAAAA"):
            self.assertNotIn(secret, out)

    def test_line_and_column_are_one_based(self):
        text = "first line clean\nsecond has token=abcdef123 now\nthird clean"  # PRIVACY-WAIVE: CREDENTIAL
        findings = [f for f in classify(text) if f.category == "CREDENTIAL"]
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].line, 2)
        self.assertEqual(findings[0].column, 12)

    def test_alias_stability_across_one_call(self):
        text = (
            r"accounts CORP\alice and CORP\bob; then CORP\alice again;"  # PRIVACY-WAIVE: DOMAIN_ACCOUNT
            r" share \\SRV01\data and later SRV01; session sess_aaa111bbb222"  # PRIVACY-WAIVE: HOSTNAME, PRIVACY-WAIVE: SESSION_ID, PRIVACY-WAIVE: UNC_PATH
            r" twice sess_aaa111bbb222; mail a@x-corps.ru and a@x-corps.ru"  # PRIVACY-WAIVE: EMAIL, PRIVACY-WAIVE: SESSION_ID
        )
        out, findings = redact(text)
        self.assertEqual(out.count("<USER_01>"), 2)
        self.assertEqual(out.count("<USER_02>"), 1)
        self.assertIn("<UNC_SHARE>", out)
        self.assertEqual(out.count("<SERVER_01>"), 1, "the bare server repeat")
        self.assertEqual(out.count("<SESSION_01>"), 2)
        self.assertEqual(out.count("<EMAIL_01>"), 2)
        for secret in ("alice", "bob", "SRV01", "sess_aaa", "x-corps.ru"):  # PRIVACY-WAIVE: HOSTNAME
            self.assertNotIn(secret, out)
        again, _ = redact(text)
        self.assertEqual(out, again, "the aliases are deterministic per call")
        self.assertTrue(findings)

    def test_appdata_segments_map_to_portable_forms(self):
        out, _ = redact("C:/Users/alice/AppData/Local/pip/cache-9f2")  # PRIVACY-WAIVE: LOCAL_USER_PATH
        self.assertEqual(out, "<LOCAL_USER_HOME>/%LOCALAPPDATA%/pip/cache-9f2")
        out2, _ = redact(r"C:\Users\b\AppData\Roaming\Microsoft\x")  # PRIVACY-WAIVE: LOCAL_USER_PATH
        self.assertEqual(out2, r"<LOCAL_USER_HOME>\%APPDATA%\Microsoft\x")

    def test_categories_filter_and_unknown_category_raises(self):
        only = classify(self.MIXED, categories=["CREDENTIAL"])
        self.assertTrue(only)
        self.assertEqual([f.category for f in only], ["CREDENTIAL"])
        with self.assertRaises(ValueError):
            classify(self.MIXED, categories=["NO_SUCH_CATEGORY"])

    def test_sanitize_or_refuse_returns_redacted_text_for_clean_input(self):
        out = sanitize_or_refuse(
            "run at C:/Users/bob/x.log; the cause was the lock", context="probe"  # PRIVACY-WAIVE: LOCAL_USER_PATH
        )
        self.assertEqual(out, "run at <LOCAL_USER_HOME>/x.log; the cause was the lock")

    def test_category_severity_map_is_complete(self):
        self.assertEqual(
            set(CATEGORY_SEVERITY),
            {
                "PRIVATE_KEY", "CREDENTIAL", "LOCAL_USER_PATH", "LOCAL_TEMP_PATH",
                "UNC_PATH", "SESSION_ID", "INTERNAL_IP", "INTERNAL_DNS",
                "DOMAIN_ACCOUNT", "HOSTNAME", "EMAIL",
            },
        )
        self.assertEqual(
            sorted(c for c, s in CATEGORY_SEVERITY.items() if s == "REVIEW"),
            ["EMAIL", "SESSION_ID"],
            "plan amendment 1 (packet h-7fe9f41e1ab0): SESSION_ID is REVIEW "
            "— the manage reports and the launch verdicts exist to record "
            "session ids; BLOCK would make compliant artifacts non-compliant "
            "and synthetic fixtures would block forever",
        )
        for category, severity in CATEGORY_SEVERITY.items():
            if category not in ("EMAIL", "SESSION_ID"):
                self.assertEqual(severity, "BLOCK", category)


if __name__ == "__main__":
    unittest.main()