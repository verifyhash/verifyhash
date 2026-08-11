#!/usr/bin/env python3
"""test_profile_notice.py — the profile-declaration notice fires exactly where a
false pass is possible, and NOWHERE else (T-VHPROF.2).

WHAT IS BEING GUARDED
---------------------
The two profiles this tool grades with are NESTED: ``xrechnung`` is ``en16931``
plus the German BR-DE-* CIUS layer (``einvoice.validate.validate_root`` appends
the CIUS rules AFTER the core rules, never instead of them). So a document whose
own BT-24 ``CustomizationID`` declares the XRechnung CIUS, graded under
``--profile en16931``, has the BR-DE-* rules IT ASKED FOR silently dropped.

Measured in this tree on ``examples/01-missing-fields/broken.xml``, whose BT-24
is ``urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0``:

    --profile en16931     valid=True,  violation_count=0, exit 0
    --profile xrechnung   valid=False, fatal_count=2 (BR-DE-2, BR-DE-15), exit 1

Before this task the ``en16931`` run said nothing at all about that gap — the
word "xrechnung" appeared zero times across stdout+stderr. The notice closes
that. It is ADVISORY: it must not switch the profile, must not move ``valid``,
must not move a count, must not move an exit code.

The risk a notice like this carries is NOISE. A warning that fires on documents
where nothing is wrong gets muted, and a muted warning is worse than none. So
the bulk of this file is a corpus sweep in BOTH directions:

  * 32 CEN EN 16931 example documents (17 UBL + 15 CII) that declare plain
    EN 16931 or nothing -> the key must be ABSENT at BOTH profiles;
  * 66 KoSIT XRechnung test-suite business cases that declare the CIUS -> the
    key must be PRESENT under ``en16931`` and ABSENT under ``xrechnung``.

and a VERDICT-UNMOVED sweep over those same 98 documents at both profiles: for
each report, ``valid`` / ``fatal_count`` / ``warning_count`` /
``violation_count`` are RE-DERIVED here straight from the untouched engine
(``validate.validate_root`` + ``report.syntax_binding_section``) — i.e. by
recomputing exactly the expression ``build_report`` used BEFORE the notice
existed — and compared against what ``build_report`` returns now. 196 reports,
none of them allowed to have moved.

HONEST LIMITS
-------------
  * The verdict re-derivation reuses the same engine ``build_report`` calls, so
    it proves the NOTICE changed nothing; it is not an independent conformance
    oracle (``conformance.py`` and ``test_testsuite_conformance.py`` own that).
  * The sweep reads the packaged modules from the source tree, not from a built
    wheel (``test_json_surface_parity.py`` covers the wheel surfaces).
  * The notice can only see what BT-24 DECLARES. A document that omits BT-24, or
    declares a CIUS this build's URN mapper does not recognise, gets no notice —
    tested below as the deliberate silent case, not as a miss.

Stdlib only, offline, no pytest. ~200 in-process report builds, a few seconds.
Exits 1 on failure.
"""

from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from einvoice import report as R                       # noqa: E402
from einvoice.validate import validate_root            # noqa: E402
from einvoice.parser import parse_file                 # noqa: E402
from einvoice._xmlsec import _safe_fromstring          # noqa: E402

KEY = R.PROFILE_NOTICE_KEY

BROKEN = os.path.join(HERE, "examples", "01-missing-fields", "broken.xml")

#: The literal BT-24 of BROKEN, read off disk below and asserted to be this, so
#: the "the notice names the URN verbatim" claim is checked against the DOCUMENT
#: rather than against the notice's own output.
XR_URN = ("urn:cen.eu:en16931:2017#compliant#"
          "urn:xeinkauf.de:kosit:xrechnung_3.0")

CEN_GLOBS = ("corpus/cen-en16931/ubl/examples/*.xml",
             "corpus/cen-en16931/cii/examples/*.xml")
XR_GLOB = "corpus/xrechnung-testsuite/src/test/business-cases/standard/*.xml"

PROFILES = ("en16931", "xrechnung")

#: A minimal, well-formed UBL invoice with NO cbc:CustomizationID at all. Not a
#: conformant invoice (it fires plenty of BR-* rules) — it does not need to be:
#: its only job is to be a document the notice must stay silent about, at both
#: profiles, because it declares nothing.
NO_BT24_UBL = b"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2">
  <cbc:ID>NO-BT24-1</cbc:ID>
  <cbc:IssueDate>2026-01-15</cbc:IssueDate>
  <cbc:InvoiceTypeCode>380</cbc:InvoiceTypeCode>
  <cbc:DocumentCurrencyCode>EUR</cbc:DocumentCurrencyCode>
</Invoice>
"""


def _files(pattern):
    found = sorted(glob.glob(os.path.join(HERE, pattern)))
    if not found:
        raise AssertionError("corpus glob matched nothing: %s" % pattern)
    return found


def _expected_verdict(path, profile):
    """Recompute ``valid`` and the three counts the way ``build_report`` did
    BEFORE the profile-declaration notice existed.

    This is the pre-change expression verbatim: the engine's own violations,
    severity-mapped through ``report._record``, plus the syntax-binding fatal
    gate on ``valid``. Nothing here consults the notice, so if the notice had
    perturbed anything on the way through, these numbers would disagree.
    """
    root = parse_file(path)
    result = validate_root(root, profile=profile)
    catalog = R._remediation_catalog()
    records = [R._record(v, catalog) for v in result.violations]
    fatal = sum(1 for r in records if r["severity"] == "fatal")
    warning = sum(1 for r in records if r["severity"] == "warning")
    sb = R.syntax_binding_section(root)
    return {
        "valid": result.ok and sb["syntax_binding_fatal_count"] == 0,
        "fatal_count": fatal,
        "warning_count": warning,
        "violation_count": len(records),
    }


class NoticeFires(unittest.TestCase):
    """The one case that can produce a FALSE PASS."""

    def test_broken_xml_really_does_declare_the_xrechnung_cius(self):
        # Read the claim off the document, not off our own output.
        with open(BROKEN, "rb") as fh:
            raw = fh.read()
        self.assertIn(XR_URN.encode("ascii"), raw,
                      "the fixture this whole test rests on no longer carries "
                      "the XRechnung CustomizationID")

    def test_the_false_pass_this_notice_exists_for_is_real(self):
        # If this ever stops holding, the notice has lost its reason to exist
        # and this file should be reconsidered rather than patched.
        lax = R.build_report(BROKEN, profile="en16931")
        strict = R.build_report(BROKEN, profile="xrechnung")
        self.assertTrue(lax["valid"])
        self.assertEqual(lax["violation_count"], 0)
        self.assertFalse(strict["valid"])
        self.assertEqual(strict["fatal_count"], 2)
        self.assertEqual(
            sorted(v["rule"] for v in strict["violations"]
                   if v["severity"] == "fatal"),
            ["BR-DE-15", "BR-DE-2"])

    def test_notice_present_under_en16931(self):
        rep = R.build_report(BROKEN, profile="en16931")
        self.assertIn(KEY, rep)
        notice = rep[KEY]
        self.assertEqual(set(notice), {"declared_customization_id",
                                       "declared_profile", "profile_used",
                                       "message"})
        self.assertEqual(notice["declared_customization_id"], XR_URN)
        self.assertEqual(notice["declared_profile"], "xrechnung")
        self.assertEqual(notice["profile_used"], "en16931")

    def test_notice_names_the_urn_verbatim_and_the_profile_used(self):
        notice = R.build_report(BROKEN, profile="en16931")[KEY]
        self.assertIn(XR_URN, notice["message"])
        self.assertIn("en16931", notice["message"])
        # And across the WHOLE serialised object, not only the sentence.
        blob = json.dumps(notice)
        self.assertIn(XR_URN, blob)
        self.assertIn("en16931", blob)

    def test_notice_does_not_move_the_verdict_on_this_file(self):
        rep = R.build_report(BROKEN, profile="en16931")
        for field, value in _expected_verdict(BROKEN, "en16931").items():
            self.assertEqual(rep[field], value, field)

    def test_text_format_renders_one_indented_note_line(self):
        text = R.build_text(R.build_report(BROKEN, profile="en16931"))
        lines = text.splitlines()
        self.assertTrue(lines[0].startswith("PASS "),
                        "the verdict must stay the first line: %r" % lines[0])
        notes = [ln for ln in lines if ln.strip().startswith("note:")]
        self.assertEqual(len(notes), 1, "expected exactly one note line")
        self.assertTrue(notes[0].startswith("  "),
                        "the note must be INDENTED so ^PASS/^FAIL greps keep "
                        "their meaning: %r" % notes[0])
        self.assertIn(XR_URN, notes[0])


class NoticeSilent(unittest.TestCase):
    """Every direction that CANNOT hide a failure stays quiet."""

    def test_absent_under_xrechnung_on_the_same_file(self):
        self.assertNotIn(KEY, R.build_report(BROKEN, profile="xrechnung"))

    def test_document_without_bt24_is_silent_at_both_profiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "no-bt24.xml")
            with open(path, "wb") as fh:
                fh.write(NO_BT24_UBL)
            for profile in PROFILES:
                rep = R.build_report(path, profile=profile)
                self.assertNotIn(KEY, rep, profile)
                # It is not silent because it failed to parse — it really was
                # graded, and it really has findings.
                self.assertNotIn("error", rep, profile)
                self.assertGreater(rep["violation_count"], 0, profile)

    def test_decision_function_is_silent_on_a_plain_en16931_declaration(self):
        # The reverse direction: a plain EN 16931 document graded under the
        # STRICTER profile only gains visible findings, so there is nothing to
        # warn about.
        plain = "urn:cen.eu:en16931:2017"
        self.assertIsNone(R.profile_declaration_notice(plain, "en16931"))
        self.assertIsNone(R.profile_declaration_notice(plain, "xrechnung"))
        self.assertIsNone(R.profile_declaration_notice(XR_URN, "xrechnung"))
        self.assertIsNotNone(R.profile_declaration_notice(XR_URN, "en16931"))

    def test_decision_function_is_silent_on_nothing_and_on_gibberish(self):
        for value in (None, "", "urn:example:not-a-known-cius"):
            for profile in PROFILES:
                self.assertIsNone(
                    R.profile_declaration_notice(value, profile),
                    "%r/%s" % (value, profile))

    def test_no_second_urn_mapper_was_written(self):
        # The decision reuses pdf_container's canonical mapper by IDENTITY, not
        # by copy — that is the whole "one implementation" rule of this task.
        from einvoice import pdf_container
        self.assertIs(pdf_container.canonical_profile,
                      pdf_container._canonical_profile)
        self.assertEqual(pdf_container.canonical_profile(XR_URN), "XRECHNUNG")


class CorpusNoNoise(unittest.TestCase):
    """32 plain-EN-16931 documents: absent at BOTH profiles."""

    def test_cen_examples_never_produce_a_notice(self):
        seen = 0
        offenders = []
        for pattern in CEN_GLOBS:
            for path in _files(pattern):
                seen += 1
                for profile in PROFILES:
                    if KEY in R.build_report(path, profile=profile):
                        offenders.append((os.path.basename(path), profile))
        self.assertEqual(seen, 32,
                         "expected the 17 UBL + 15 CII CEN examples, saw %d"
                         % seen)
        self.assertEqual(offenders, [], "notice fired on plain EN 16931 docs")


class CorpusXRechnung(unittest.TestCase):
    """66 XRechnung business cases: present under en16931, absent under xrechnung."""

    def test_every_xrechnung_business_case_is_warned_about_under_en16931(self):
        paths = _files(XR_GLOB)
        self.assertEqual(len(paths), 66,
                         "expected 66 KoSIT standard business cases, saw %d"
                         % len(paths))
        missing, spurious = [], []
        for path in paths:
            lax = R.build_report(path, profile="en16931")
            strict = R.build_report(path, profile="xrechnung")
            if KEY not in lax:
                missing.append(os.path.basename(path))
            else:
                # The URN it names must be the one the DOCUMENT declares.
                declared = lax[KEY]["declared_customization_id"]
                with open(path, "rb") as fh:
                    self.assertIn(declared.encode("utf-8"), fh.read(),
                                  os.path.basename(path))
            if KEY in strict:
                spurious.append(os.path.basename(path))
        self.assertEqual(missing, [])
        self.assertEqual(spurious, [])


class VerdictUnmoved(unittest.TestCase):
    """196 reports; adding a notice moved no verdict and no count."""

    def test_counts_and_validity_match_the_pre_notice_computation(self):
        paths = []
        for pattern in CEN_GLOBS:
            paths.extend(_files(pattern))
        paths.extend(_files(XR_GLOB))
        self.assertEqual(len(paths), 98)
        checked = 0
        for path in paths:
            for profile in PROFILES:
                rep = R.build_report(path, profile=profile)
                want = _expected_verdict(path, profile)
                for field, value in want.items():
                    self.assertEqual(
                        rep[field], value,
                        "%s (%s): %s moved" % (os.path.basename(path),
                                               profile, field))
                checked += 1
        self.assertEqual(checked, 196)


class BytesPathCarriesIt(unittest.TestCase):
    """The Factur-X/ZUGFeRD + validate_bytes path shares the one code path."""

    def test_report_from_invoice_bytes_carries_the_notice(self):
        with open(BROKEN, "rb") as fh:
            raw = fh.read()
        lax = R._report_from_invoice_bytes(raw, "mem", "en16931")
        strict = R._report_from_invoice_bytes(raw, "mem", "xrechnung")
        self.assertIn(KEY, lax)
        self.assertEqual(lax[KEY]["declared_customization_id"], XR_URN)
        self.assertNotIn(KEY, strict)

    def test_bytes_path_agrees_with_the_file_path_byte_for_byte(self):
        with open(BROKEN, "rb") as fh:
            raw = fh.read()
        from_file = R.build_report(BROKEN, profile="en16931")[KEY]
        from_bytes = R._report_from_invoice_bytes(raw, "mem", "en16931")[KEY]
        self.assertEqual(from_file, from_bytes)

    def test_cii_declaration_is_read_from_its_own_bt24(self):
        # A CII document declares BT-24 in ExchangedDocumentContext, not in
        # cbc:CustomizationID; the SAME helper must find it.
        cii = None
        for path in _files("corpus/xrechnung-testsuite/src/test/"
                           "business-cases/standard/*.xml"):
            with open(path, "rb") as fh:
                head = fh.read(4096)
            if b"CrossIndustryInvoice" in head:
                cii = path
                break
        if cii is None:
            self.skipTest("no CII business case in the standard corpus")
        with open(cii, "rb") as fh:
            root = _safe_fromstring(fh.read())
        self.assertEqual(R.declared_customization_id(root),
                         R.build_report(cii, profile="en16931")
                         [KEY]["declared_customization_id"])


class CliSurfaces(unittest.TestCase):
    """The two shipped entry points, driven as subprocesses."""

    def _run(self, argv):
        proc = subprocess.run([sys.executable] + argv, cwd=HERE,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return (proc.returncode,
                proc.stdout.decode("utf-8", "replace"),
                proc.stderr.decode("utf-8", "replace"))

    def test_validate_note_on_stderr_stdout_still_starts_with_pass(self):
        rc, out, err = self._run(
            ["einvoice.py", "validate", "--profile", "en16931", BROKEN])
        self.assertEqual(rc, 0, err)
        self.assertTrue(out.startswith("PASS:"), repr(out[:80]))
        self.assertNotIn(XR_URN, out)
        self.assertNotIn("XRechnung", out)
        note = [ln for ln in err.splitlines() if ln.startswith("note:")]
        self.assertEqual(len(note), 1, err)
        self.assertIn(XR_URN, note[0])
        self.assertIn("en16931", note[0])

    def test_validate_json_carries_the_key_only_under_en16931(self):
        rc, out, _ = self._run(
            ["einvoice.py", "validate", "--json", "--profile", "en16931",
             BROKEN])
        self.assertEqual(rc, 0)
        self.assertIn(KEY, json.loads(out))
        rc, out, _ = self._run(
            ["einvoice.py", "validate", "--json", "--profile", "xrechnung",
             BROKEN])
        self.assertEqual(rc, 1)
        self.assertNotIn(KEY, json.loads(out))

    def test_report_module_exit_codes_are_unchanged(self):
        rc, out, _ = self._run(
            ["-m", "einvoice.report", "--profile", "en16931", BROKEN])
        self.assertEqual(rc, 0, "the notice must not move an exit code")
        self.assertIn(KEY, json.loads(out))
        rc, out, _ = self._run(
            ["-m", "einvoice.report", "--profile", "xrechnung", BROKEN])
        self.assertEqual(rc, 1)
        self.assertNotIn(KEY, json.loads(out))

    def test_the_word_xrechnung_now_appears_where_it_appeared_zero_times(self):
        # The measured defect, restated as an assertion.
        for argv in (["-m", "einvoice.report", "--profile", "en16931", BROKEN],
                     ["einvoice.py", "validate", "--profile", "en16931",
                      BROKEN]):
            rc, out, err = self._run(argv)
            self.assertEqual(rc, 0)
            self.assertIn("xrechnung", (out + err).lower(), " ".join(argv))


class SchemaDeclaresIt(unittest.TestCase):
    """The key is DECLARED in all three places, and the $id did not move."""

    def test_json_schema_declares_the_key_without_bumping_the_id(self):
        with open(os.path.join(HERE, "report.schema.json"), "rb") as fh:
            schema = json.load(fh)
        self.assertIn(KEY, schema["properties"])
        self.assertNotIn(KEY, schema["required"],
                         "the notice is conditional; requiring it would break "
                         "every report it does not apply to")
        self.assertEqual(
            schema["$id"],
            "https://verifyhash.com/schemas/einvoice-conformance-report/v1/"
            "report.schema.json",
            "an ADDITIVE field must not bump the schema id")
        prop = schema["properties"][KEY]
        self.assertEqual(set(prop["required"]),
                         {"declared_customization_id", "declared_profile",
                          "profile_used", "message"})

    def test_python_schema_dict_and_markdown_declare_the_key(self):
        self.assertIn(KEY, R.REPORT_SCHEMA["fields"])
        with open(os.path.join(HERE, "REPORT-SCHEMA.md"), encoding="utf-8") as fh:
            self.assertIn(KEY, fh.read())


if __name__ == "__main__":
    unittest.main(verbosity=1)
