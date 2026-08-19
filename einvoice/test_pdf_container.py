"""test_pdf_container.py — prove the Factur-X/ZUGFeRD PDF-container extraction.

Fast, stdlib-only, saxonche-free, offline. Exercises
:mod:`einvoice.pdf_container` (the zero-dependency embedded-XML extractor) and
its wiring into :mod:`einvoice.report`, against tiny committed PDF fixtures that
wrap EXISTING corpus CrossIndustryInvoice invoices.

What is asserted (mirrors the task acceptance criteria):

  1. import einvoice.pdf_container works and extracts the embedded XML bytes
     byte-for-byte (both /FlateDecode and unfiltered streams).
  2. `python3 -m einvoice.report <valid-facturx.pdf>` exits 0 and its fired
     rule ids EQUAL validating the embedded CII XML directly through the CII
     engine (parser_cii + rules.ALL_RULES + rules_xrechnung.evaluate_cii).
  3. `python3 -m einvoice.report <bad-facturx.pdf>` exits non-zero (1) with the
     SAME fatal CII rule findings as validating its inner XML directly.
  4. An unsupported PDF (no /EmbeddedFiles, or /Encrypt) yields an explicit
     'unsupported-container' non-pass report (valid=false + message), never a
     traceback and never exit 0.
  5. The committed fixtures are byte-reproducible from the stdlib generator.
  6. T-VHERG.5, driven through the `einvoice` entry point across a real process
     boundary: single-file `einvoice validate <container.pdf>` grades the
     container (exit 0 on the default en16931 profile, 1 under xrechnung) with
     a verdict identical to validating the extracted XML alone; `--json` on a
     PDF carries the SAME top-level and per-violation key set as `--json` on an
     XML file (no second output shape); an unreachable container keeps exit 3
     naming the literal `unsupported-container` token; a delegated `--format`
     renders a container; and non-PDF/non-XML input keeps its own hint.

Run: python3 test_pdf_container.py
"""

import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from einvoice import pdf_container  # noqa: E402
from einvoice import report  # noqa: E402
from einvoice import parser_cii, rules, rules_xrechnung  # noqa: E402
from einvoice.validate import _severity  # noqa: E402

PDF_DIR = os.path.join(HERE, "corpus", "pdf")
CII_DIR = os.path.join(HERE, "corpus", "cen-en16931", "cii", "examples")
SYNTH_DIR = os.path.join(HERE, "corpus", "synthetic")

VALID_PDF = os.path.join(PDF_DIR, "facturx-valid.pdf")
# The full-shape synthetic CII invoice wrapped in a MATCHING Factur-X container
# (T-VHR.23): the SAME invoice pinned as raw CII (synth-cii-good-fullshape) here
# traverses the PDF-container e2e path and must validate identically.
FULLSHAPE_PDF = os.path.join(PDF_DIR, "facturx-fullshape.pdf")
FULLSHAPE_INNER_XML = os.path.join(SYNTH_DIR, "synth-cii-good-fullshape.xml")
VALID_PDF_RAW = os.path.join(PDF_DIR, "facturx-valid-uncompressed.pdf")
BAD_PDF = os.path.join(PDF_DIR, "facturx-bad.pdf")
NO_EMBED_PDF = os.path.join(PDF_DIR, "no-embedded.pdf")
ENCRYPTED_PDF = os.path.join(PDF_DIR, "encrypted.pdf")

# FX-CONTAINER-* mismatch fixtures (each forges exactly one container defect).
AFREL_BAD_PDF = os.path.join(PDF_DIR, "facturx-afrel-bad.pdf")
AF_MISSING_PDF = os.path.join(PDF_DIR, "facturx-af-missing.pdf")
XMP_MISSING_PDF = os.path.join(PDF_DIR, "facturx-xmp-missing.pdf")
XMP_MISMATCH_PDF = os.path.join(PDF_DIR, "facturx-xmp-mismatch.pdf")
# XMP present with a valid Factur-X profile but NO PDF/A-3 pdfaid identity.
PDFA3_MISSING_PDF = os.path.join(PDF_DIR, "facturx-pdfa3-missing.pdf")

# The matching container fixtures (no FX-CONTAINER-* finding expected).
MATCHING_PDFS = (VALID_PDF, VALID_PDF_RAW, BAD_PDF, FULLSHAPE_PDF)

VALID_INNER_XML = os.path.join(CII_DIR, "CII_example5.xml")
BAD_INNER_XML = os.path.join(CII_DIR, "CII_example6.xml")


def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


def _direct_cii_fired(xml_path, profile):
    """Fired ``(rule_id, severity)`` pairs of validating a CII XML DIRECTLY
    through the shipped CII engine — the reference the PDF path must match."""
    root = parser_cii.parse_file(xml_path)
    inv = parser_cii.build_model(root)
    violations = [v for v in (fn(inv) for fn in rules.ALL_RULES) if v is not None]
    if profile == "xrechnung":
        violations.extend(rules_xrechnung.evaluate_cii(inv))
    return sorted({(v.rule_id, _severity(v)) for v in violations})


def _report_fired(report_dict):
    return sorted({(v["rule"], v["severity"])
                   for v in report_dict.get("violations", [])})


def _run_cli(*args):
    proc = subprocess.run(
        [sys.executable, "-m", "einvoice.report", *args],
        cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return proc.returncode, proc.stdout.decode(), proc.stderr.decode()


class TestImportable(unittest.TestCase):
    def test_module_importable(self):
        mod = importlib.import_module("einvoice.pdf_container")
        self.assertTrue(hasattr(mod, "extract_invoice_xml"))
        self.assertTrue(hasattr(mod, "UnsupportedContainer"))


class TestExtraction(unittest.TestCase):
    def test_magic_detection_reads_bytes_not_extension(self):
        self.assertTrue(pdf_container.is_pdf_file(VALID_PDF))
        # An XML corpus file is not a PDF even though it is a real file.
        self.assertFalse(pdf_container.is_pdf_file(VALID_INNER_XML))

    def test_flate_roundtrip_is_byte_exact(self):
        got = pdf_container.extract_invoice_xml(VALID_PDF)
        self.assertEqual(got, _read(VALID_INNER_XML))

    def test_unfiltered_stream_roundtrip(self):
        got = pdf_container.extract_invoice_xml(VALID_PDF_RAW)
        self.assertEqual(got, _read(VALID_INNER_XML))

    def test_extracted_xml_is_a_cross_industry_invoice(self):
        xml = pdf_container.extract_invoice_xml(BAD_PDF)
        self.assertIn(b"CrossIndustryInvoice", xml)

    def test_no_embedded_files_is_unsupported(self):
        with self.assertRaises(pdf_container.UnsupportedContainer):
            pdf_container.extract_invoice_xml(NO_EMBED_PDF)

    def test_encrypted_is_unsupported(self):
        with self.assertRaises(pdf_container.UnsupportedContainer) as cm:
            pdf_container.extract_invoice_xml(ENCRYPTED_PDF)
        self.assertIn("encrypt", str(cm.exception).lower())

    def test_non_pdf_bytes_is_unsupported(self):
        with self.assertRaises(pdf_container.UnsupportedContainer):
            pdf_container.extract_invoice_xml_from_bytes(b"<xml/>not a pdf")


class TestReportWiringValid(unittest.TestCase):
    def test_valid_pdf_passes_and_matches_direct_xml(self):
        """The container fixture wraps CII_example5.xml, which is EN-core
        clean; under the xrechnung profile it fires the fatal BR-TMP-3 since
        the CVD/TMP family landed (gross BasisQuantity '1.1' != net '1' —
        mirroring the official KoSIT CII artifact, which fires BR-TMP-3 on
        this file too), and since the T-VHCIIDE.1 payment-means group landed
        also the fatal BR-DE-23-b (document-level CreditorReferenceID +
        DirectDebitMandateID = BG-19 next to a code-58 credit-transfer means)
        plus the BR-DE-19 warning (both code-58 IBANs fail mod-97), and since
        the T-VHCIIDE.2 direct-debit pair landed also the fatal BR-DE-31
        (BG-19 present via BT-89 + BT-90 but no debited-account IBAN BT-91;
        BR-DE-30 holds) — the official artifact fires all of these on this
        file (differential LEG 4). The invariant under test is unchanged: the
        PDF path must equal validating the inner XML directly, per profile."""
        for profile in ("xrechnung", "en16931"):
            rep = report.build_report(VALID_PDF, profile=profile)
            self.assertNotIn("error", rep,
                             "valid PDF must not be an unsupported container")
            self.assertEqual(_report_fired(rep),
                             _direct_cii_fired(VALID_INNER_XML, profile),
                             "PDF fired ids must equal validating inner XML "
                             "directly (%s)" % profile)
            if profile == "en16931":
                self.assertTrue(rep["valid"], (profile, rep))
                self.assertEqual(rep["fatal_count"], 0)
            else:
                self.assertFalse(rep["valid"], (profile, rep))
                fatals = [v["rule"] for v in rep["violations"]
                          if v["severity"] == "fatal"]
                self.assertEqual(fatals,
                                 ["BR-DE-23-b", "BR-DE-31", "BR-TMP-3"], rep)

    def test_valid_pdf_cli_exits_zero(self):
        # EN-core profile: the embedded invoice is clean -> exit 0.
        code, out, err = _run_cli("--profile", "en16931", VALID_PDF)
        self.assertEqual(code, 0, err)
        self.assertIn('"valid":true', out)
        # Default (xrechnung) profile: the fatal BR-TMP-3 -> exit 1, same as
        # validating the inner XML directly.
        code, out, err = _run_cli(VALID_PDF)
        self.assertEqual(code, 1, err)
        self.assertIn('"valid":false', out)
        self.assertIn("BR-TMP-3", out)


class TestFullShapeContainerE2E(unittest.TestCase):
    """T-VHR.23: the full-shape CII invoice through the PDF-CONTAINER path.

    The container promise: validating the full-shape invoice via its Factur-X
    PDF container must be IDENTICAL to validating the embedded inner XML
    (corpus/synthetic/synth-cii-good-fullshape.xml) directly through the CII
    path, and a valid full-shape Factur-X container must PASS. This mirrors the
    MATCHING_PDFS fired-id equivalence for the distinct full-shape document."""

    def test_fullshape_container_extraction_byte_exact(self):
        self.assertEqual(pdf_container.extract_invoice_xml(FULLSHAPE_PDF),
                         _read(FULLSHAPE_INNER_XML))

    def test_fullshape_container_has_no_container_findings(self):
        # A conformant container (XMP EN 16931 profile + PDF/A-3 pdfaid identity
        # + /AFRelationship + /AF) -> no FX-CONTAINER-*/FX-PDFA3-* finding.
        self.assertEqual(
            [f.rule_id
             for f in pdf_container.inspect_container(FULLSHAPE_PDF).findings],
            [])

    def test_fullshape_container_equals_direct_inner_xml_and_passes(self):
        # Under BOTH profiles the container's fired ids EQUAL validating the
        # embedded inner XML directly through the CII engine, and the valid
        # full-shape container PASSES (no fatal) under each.
        for profile in ("en16931", "xrechnung"):
            rep = report.build_report(FULLSHAPE_PDF, profile=profile)
            self.assertNotIn("error", rep,
                             "valid full-shape PDF must not be an unsupported "
                             "container (%s)" % profile)
            self.assertEqual(_report_fired(rep),
                             _direct_cii_fired(FULLSHAPE_INNER_XML, profile),
                             "container fired ids must equal validating the "
                             "inner XML directly (%s)" % profile)
            self.assertTrue(rep["valid"], (profile, rep))
            self.assertEqual(rep["fatal_count"], 0, (profile, rep))
        # Under the EN 16931 core profile the full-shape invoice is fully clean:
        # zero fired rules over the container, exactly as over the raw XML.
        rep_en = report.build_report(FULLSHAPE_PDF, profile="en16931")
        self.assertEqual(_report_fired(rep_en), [])
        self.assertEqual(_direct_cii_fired(FULLSHAPE_INNER_XML, "en16931"), [])


class TestReportWiringBad(unittest.TestCase):
    def test_bad_pdf_has_fatal_findings_from_cii_engine(self):
        rep = report.build_report(BAD_PDF, profile="xrechnung")
        self.assertNotIn("error", rep)
        self.assertFalse(rep["valid"])
        self.assertGreater(rep["fatal_count"], 0)
        # Same rule findings as validating the embedded XML directly.
        self.assertEqual(_report_fired(rep),
                         _direct_cii_fired(BAD_INNER_XML, "xrechnung"))
        # The fatals are real CII BR-DE rules, not a generic S-ROOT bailout.
        fatal_rules = {v["rule"] for v in rep["violations"]
                       if v["severity"] == "fatal"}
        self.assertNotIn("S-ROOT", fatal_rules)
        self.assertTrue(any(r.startswith("BR-DE-") for r in fatal_rules),
                        fatal_rules)

    def test_bad_pdf_cli_exits_one(self):
        code, out, err = _run_cli(BAD_PDF)
        self.assertEqual(code, 1, err)
        self.assertIn('"valid":false', out)


class TestReportWiringUnsupported(unittest.TestCase):
    def test_no_embedded_is_explicit_non_pass(self):
        rep = report.build_report(NO_EMBED_PDF, profile="xrechnung")
        self.assertFalse(rep["valid"])
        self.assertEqual(rep["error"], "unsupported-container")
        self.assertIn("unsupported container", rep["message"].lower())
        self.assertEqual(rep["violations"], [])

    def test_encrypted_is_explicit_non_pass(self):
        rep = report.build_report(ENCRYPTED_PDF, profile="xrechnung")
        self.assertFalse(rep["valid"])
        self.assertEqual(rep["error"], "unsupported-container")

    def test_unsupported_cli_never_exits_zero_never_crashes(self):
        for pdf in (NO_EMBED_PDF, ENCRYPTED_PDF):
            code, out, err = _run_cli(pdf)
            self.assertNotEqual(code, 0, (pdf, out))
            self.assertEqual(err, "", (pdf, err))  # no traceback on stderr
            self.assertIn("unsupported-container", out, (pdf, out))


class TestXmlPathMatchesContainerPath(unittest.TestCase):
    """The plain-XML path and the PDF-container path must agree on the same
    CII payload. Since T-VHCII3.1 both reach the CII engine through the ONE
    ``einvoice.validate.validate_root`` dispatch, so validating the extracted
    inner XML directly fires exactly the rule ids the container path fires,
    minus the container-only FX-CONTAINER-* records (which are a property of
    the PDF wrapper, not of the invoice). Before that fix the XML path answered
    the identical bytes with a structural S-ROOT refusal — the disagreement
    this class now forbids."""

    def test_raw_cii_xml_is_graded_not_refused(self):
        rep = report.build_report(VALID_INNER_XML, profile="en16931")
        rules_fired = {v["rule"] for v in rep["violations"]}
        self.assertNotIn("S-ROOT", rules_fired)
        # CII_example5.xml is EN-core clean (same fact the container leg pins).
        self.assertTrue(rep["valid"], rep["violations"])
        self.assertEqual(rep["fatal_count"], 0)

    def test_raw_xml_and_container_fire_the_same_business_rules(self):
        for profile in ("en16931", "xrechnung"):
            with self.subTest(profile=profile):
                pdf_rep = report.build_report(VALID_PDF, profile=profile)
                xml_rep = report.build_report(VALID_INNER_XML, profile=profile)
                self.assertEqual(
                    {v["rule"] for v in xml_rep["violations"]},
                    {v["rule"] for v in pdf_rep["violations"]
                     if not v["rule"].startswith("FX-CONTAINER-")},
                    "raw-XML and PDF-container paths must grade the same "
                    "payload identically (%s)" % profile)


class TestContainerDeclarationChecks(unittest.TestCase):
    """FX-CONTAINER-* container-declaration checks (task T-VHP.2): each defect
    fixture fires its one stable finding; the matching fixtures fire none."""

    def _finding_ids(self, pdf_path):
        insp = pdf_container.inspect_container(pdf_path)
        return [f.rule_id for f in insp.findings]

    def test_matching_fixtures_have_no_container_findings(self):
        for pdf in MATCHING_PDFS:
            self.assertEqual(self._finding_ids(pdf), [], pdf)

    def test_afrelationship_defect_fires_only_its_id(self):
        self.assertEqual(self._finding_ids(AFREL_BAD_PDF),
                         ["FX-CONTAINER-AFRELATIONSHIP"])

    def test_af_array_defect_fires_only_its_id(self):
        self.assertEqual(self._finding_ids(AF_MISSING_PDF), ["FX-CONTAINER-AF"])

    def test_absent_xmp_is_explicit_finding_not_a_crash(self):
        # Absent XMP -> explicit non-pass finding, NEVER a traceback/false pass.
        self.assertEqual(self._finding_ids(XMP_MISSING_PDF), ["FX-CONTAINER-XMP"])

    def test_profile_mismatch_fires_only_its_id(self):
        self.assertEqual(self._finding_ids(XMP_MISMATCH_PDF),
                         ["FX-CONTAINER-PROFILE"])

    def test_pdfa3_missing_fires_exactly_the_two_pdfa3_ids(self):
        # XMP is PRESENT (valid Factur-X profile) but carries no pdfaid identity
        # schema -> exactly the two FX-PDFA3-* findings and nothing else. No
        # FX-CONTAINER-XMP (profile IS declared), no double-report.
        self.assertEqual(self._finding_ids(PDFA3_MISSING_PDF),
                         ["FX-PDFA3-PART", "FX-PDFA3-CONFORMANCE"])

    def test_matching_fixtures_have_no_pdfa3_finding(self):
        # The valid fixtures declare pdfaid:part=3 + pdfaid:conformance=B, so no
        # FX-PDFA3-* fires (keeps test_matching_fixtures_have_no_container...
        # green — they carry NO container finding at all).
        for pdf in MATCHING_PDFS:
            fx = [i for i in self._finding_ids(pdf) if i.startswith("FX-PDFA3-")]
            self.assertEqual(fx, [], pdf)

    def test_absent_xmp_does_not_double_report_pdfa3(self):
        # When the XMP stream is entirely absent, only FX-CONTAINER-XMP fires —
        # NOT also FX-PDFA3-* for the same root cause.
        ids = self._finding_ids(XMP_MISSING_PDF)
        self.assertEqual(ids, ["FX-CONTAINER-XMP"])
        self.assertFalse([i for i in ids if i.startswith("FX-PDFA3-")])

    def test_pdfa3_findings_are_warnings_with_message_and_element(self):
        for f in pdf_container.inspect_container(PDFA3_MISSING_PDF).findings:
            self.assertTrue(f.rule_id.startswith("FX-PDFA3-"), f.rule_id)
            self.assertEqual(f.severity, "warning")
            self.assertTrue(f.message and f.element)
            self.assertIn("pdfaid", f.element)

    def test_pdfa3_defect_does_not_corrupt_extracted_xml(self):
        self.assertEqual(pdf_container.extract_invoice_xml(PDFA3_MISSING_PDF),
                         _read(VALID_INNER_XML))

    def test_findings_have_stable_namespace_and_warning_severity(self):
        for pdf in (AFREL_BAD_PDF, AF_MISSING_PDF, XMP_MISSING_PDF,
                    XMP_MISMATCH_PDF):
            for f in pdf_container.inspect_container(pdf).findings:
                self.assertTrue(f.rule_id.startswith("FX-CONTAINER-"), f.rule_id)
                self.assertEqual(f.severity, "warning")
                self.assertTrue(f.message and f.element)

    def test_extraction_still_byte_exact_on_defect_fixtures(self):
        # Container defects must NOT corrupt the extracted invoice XML.
        ref = _read(VALID_INNER_XML)
        for pdf in (AFREL_BAD_PDF, AF_MISSING_PDF, XMP_MISSING_PDF,
                    XMP_MISMATCH_PDF):
            self.assertEqual(pdf_container.extract_invoice_xml(pdf), ref, pdf)


class TestContainerFindingsInReport(unittest.TestCase):
    """The FX-CONTAINER-* findings surface as first-class report records on the
    PDF path, without disturbing the XML-input contract."""

    def test_mismatch_fixtures_surface_expected_id_in_report(self):
        expect = {
            AFREL_BAD_PDF: "FX-CONTAINER-AFRELATIONSHIP",
            AF_MISSING_PDF: "FX-CONTAINER-AF",
            XMP_MISSING_PDF: "FX-CONTAINER-XMP",
            XMP_MISMATCH_PDF: "FX-CONTAINER-PROFILE",
        }
        for pdf, rule_id in expect.items():
            rep = report.build_report(pdf, profile="en16931")
            self.assertNotIn("error", rep, pdf)
            fired = {v["rule"] for v in rep["violations"]}
            self.assertIn(rule_id, fired, (pdf, fired))

    def test_pdfa3_missing_surfaces_both_ids_as_report_records(self):
        # The FX-PDFA3-* findings ride the same container_findings list and
        # surface as first-class report records (non-pass, never a crash).
        rep = report.build_report(PDFA3_MISSING_PDF, profile="en16931")
        self.assertNotIn("error", rep)
        fired = {v["rule"] for v in rep["violations"]}
        self.assertIn("FX-PDFA3-PART", fired)
        self.assertIn("FX-PDFA3-CONFORMANCE", fired)
        for v in rep["violations"]:
            if v["rule"].startswith("FX-PDFA3-"):
                self.assertEqual(v["severity"], "warning")

    def test_matching_pdf_report_has_no_fx_pdfa3_records(self):
        rep = report.build_report(VALID_PDF, profile="xrechnung")
        fx = [v["rule"] for v in rep["violations"]
              if v["rule"].startswith("FX-PDFA3-")]
        self.assertEqual(fx, [])

    def test_matching_pdf_report_has_no_fx_container_records(self):
        # The valid PDF must carry NO FX-CONTAINER-* record (keeps the fired-id
        # equality with validating the inner XML directly intact).
        rep = report.build_report(VALID_PDF, profile="xrechnung")
        fx = [v["rule"] for v in rep["violations"]
              if v["rule"].startswith("FX-CONTAINER-")]
        self.assertEqual(fx, [])

    def test_container_findings_are_warnings_not_fatal(self):
        # A pure container defect (valid inner XML) does not flip fatal_count.
        rep = report.build_report(AFREL_BAD_PDF, profile="en16931")
        fx = [v for v in rep["violations"]
              if v["rule"].startswith("FX-CONTAINER-")]
        self.assertTrue(fx)
        for v in fx:
            self.assertEqual(v["severity"], "warning")

    def test_raw_xml_path_never_gets_fx_container_records(self):
        rep = report.build_report(VALID_INNER_XML, profile="en16931")
        fx = [v["rule"] for v in rep["violations"]
              if v["rule"].startswith("FX-CONTAINER-")]
        self.assertEqual(fx, [])


def _load_fixture_generator():
    """Load corpus/pdf/make_pdf_fixtures.py (the stdlib Factur-X builder) via
    importlib — the same pattern TestFixturesReproducible uses."""
    gen_path = os.path.join(PDF_DIR, "make_pdf_fixtures.py")
    spec = importlib.util.spec_from_file_location("_make_pdf_fixtures",
                                                  gen_path)
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    return gen


class TestGermanRulesThroughContainer(unittest.TestCase):
    """T-VHCIIDE.4: the new German CII rules fire END-TO-END through the
    Factur-X PDF-container path (extract -> parse -> CII_DE_RULES), the way
    real ZUGFeRD/Factur-X adopters actually ship invoices.

    An in-test Factur-X PDF (built with the committed stdlib generator, never
    written to corpus/) embeds a CII invoice violating BOTH:

      * BR-DE-19 (warning) — the code-58 payee IBAN's mod-97 check fails
        (``DE79...91``, the exact bad value of the T-VHCIIDE.1 unit fixture
        ``test_de19_positive_bad_check_digits``), and
      * BR-DE-18 (fatal)   — the BT-20 payment-terms Description carries the
        malformed Skonto line ``#SKONTO#TAGE=14#PROZENT=2#`` (PROZENT lacks
        the mandatory two decimals — the exact bad value of the T-VHCIIDE.3
        unit fixture ``test_missing_two_decimals_fires``).

    Base payload: the XRechnung testsuite CII invoice 01.02a — the SAME
    BR-DE-clean base every CII BR-DE unit fixture mutates. It fires ZERO
    rules under the xrechnung profile, so it doubles as the wrapped-identical
    control. (The existing valid fixture's CII_example5.xml payload cannot
    serve here: MEASURED, it already fires BR-DE-19 UNMUTATED under
    xrechnung — both its code-58 IBANs fail mod-97 — so a control asserting
    the absence of BR-DE-19 would be impossible on it.)

    The container is MATCHING: 01.02a's CustomizationID is the XRechnung
    CIUS URN, so the XMP declares ConformanceLevel XRECHNUNG — otherwise the
    generator's "EN 16931" default would fire FX-CONTAINER-PROFILE on the
    PDF path only and break the fired-id parity with direct XML validation.
    """

    # The clean XRechnung CII base the per-rule unit fixtures mutate
    # (test_xrechnung.py XR_CII_BASE).
    BASE_XML = os.path.join(HERE, "corpus", "xrechnung-testsuite", "src",
                            "test", "business-cases", "standard",
                            "01.02a-INVOICE_uncefact.xml")
    GOOD_IBAN = b"DE79000000001234567890"   # mod-97 valid (the base's value)
    BAD_IBAN = b"DE79000000001234567891"    # last digit flipped -> BR-DE-19
    # 01.02a's full BT-20 prose Description (unique in the file) ...
    PROSE_TERMS = ("Bitte überweisen Sie den Betrag innerhalb von 14 Tagen "
                   "auf unten stehendes Konto. Das Rechnungsdatum entspricht "
                   "dem Versanddatum.").encode("utf-8")
    # ... replaced by the malformed Skonto grammar -> BR-DE-18.
    BAD_SKONTO = b"#SKONTO#TAGE=14#PROZENT=2#"

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="einvoice-pdf-de-")
        gen = _load_fixture_generator()
        base = _read(cls.BASE_XML)
        # Guard the mutation surfaces: each target string must be present
        # EXACTLY once, or the byte-level mutation would silently miss.
        assert base.count(cls.GOOD_IBAN) == 1, "base IBAN surface drifted"
        assert base.count(cls.PROSE_TERMS) == 1, "base BT-20 surface drifted"
        mutated = base.replace(cls.GOOD_IBAN, cls.BAD_IBAN)
        mutated = mutated.replace(cls.PROSE_TERMS, cls.BAD_SKONTO)
        assert mutated.count(cls.BAD_IBAN) == 1
        assert mutated.count(cls.BAD_SKONTO) == 1

        def _write(name, data):
            path = os.path.join(cls._tmp.name, name)
            with open(path, "wb") as fh:
                fh.write(data)
            return path

        cls.mutated_xml = _write("de-violating.xml", mutated)
        cls.bad_pdf = _write(
            "facturx-de-violating.pdf",
            gen.build_facturx_pdf(mutated, xmp_conformance_level="XRECHNUNG"))
        # Control: the SAME payload unmutated, wrapped IDENTICALLY.
        cls.control_pdf = _write(
            "facturx-de-control.pdf",
            gen.build_facturx_pdf(base, xmp_conformance_level="XRECHNUNG"))

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_violating_pdf_fires_both_german_rules_via_report(self):
        rep = report.build_report(self.bad_pdf, profile="xrechnung")
        self.assertNotIn("error", rep,
                         "the violating PDF is a supported container")
        fired = {v["rule"]: v["severity"] for v in rep["violations"]}
        self.assertIn("BR-DE-19", fired, fired)
        self.assertIn("BR-DE-18", fired, fired)
        # Severities as registered from the official artifact.
        self.assertEqual(fired["BR-DE-19"], "warning")
        self.assertEqual(fired["BR-DE-18"], "fatal")
        # BR-DE-18 is fatal -> the report is a non-pass.
        self.assertFalse(rep["valid"], rep)
        self.assertGreater(rep["fatal_count"], 0)

    def test_violating_pdf_cli_exits_nonzero(self):
        code, out, err = _run_cli("--profile", "xrechnung", self.bad_pdf)
        self.assertNotEqual(code, 0, out)
        self.assertEqual(err, "", err)  # a rule failure, not a traceback
        self.assertIn('"valid":false', out)
        self.assertIn("BR-DE-19", out)
        self.assertIn("BR-DE-18", out)

    def test_violating_pdf_equals_direct_xml_validation(self):
        # The established parity invariant: PDF-path fired (id, severity)
        # pairs EQUAL validating the same mutated XML directly through the
        # CII engine.
        rep = report.build_report(self.bad_pdf, profile="xrechnung")
        self.assertEqual(_report_fired(rep),
                         _direct_cii_fired(self.mutated_xml, "xrechnung"))

    def test_control_unmutated_payload_does_not_fire_the_german_pair(self):
        # The SAME base payload, wrapped identically: neither target id
        # fires through the PDF path (assert absence of the two ids, per
        # spec — not a blanket exit-0 claim).
        rep = report.build_report(self.control_pdf, profile="xrechnung")
        self.assertNotIn("error", rep)
        fired_ids = {v["rule"] for v in rep["violations"]}
        self.assertNotIn("BR-DE-19", fired_ids, fired_ids)
        self.assertNotIn("BR-DE-18", fired_ids, fired_ids)
        # And the control keeps the parity invariant with its own direct
        # XML validation.
        self.assertEqual(_report_fired(rep),
                         _direct_cii_fired(self.BASE_XML, "xrechnung"))


class TestFixturesReproducible(unittest.TestCase):
    def test_fixtures_are_byte_reproducible_from_generator(self):
        gen = _load_fixture_generator()
        for name, builder in gen.FIXTURES.items():
            committed = _read(os.path.join(PDF_DIR, name))
            self.assertEqual(builder(), committed,
                             "%s drifted from its stdlib generator" % name)


class TestValidateSubcommandTakesContainers(unittest.TestCase):
    """T-VHERG.5: the SINGLE-FILE ``einvoice validate`` surface accepts a
    Factur-X/ZUGFeRD container.

    Driven through the ``einvoice`` entry point across a real process boundary
    (not the library), because the defect being pinned was a CLI dispatch gap:
    the wheel graded these exact files correctly via ``einvoice.report`` and
    ``validate-batch`` while ``einvoice validate invoice.pdf`` exited 3 on the
    not-well-formed row. Offline, stdlib-only, seconds.
    """

    #: A well-formed XML fixture — specifically the very CII invoice embedded in
    #: VALID_PDF, so "same shape" comparisons are same-invoice comparisons.
    XML_REFERENCE = VALID_INNER_XML

    def _validate(self, *args):
        proc = subprocess.run(
            [sys.executable, "-m", "einvoice", "validate", *args],
            cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return (proc.returncode, proc.stdout.decode("utf-8"),
                proc.stderr.decode("utf-8"))

    # (a) verdicts ---------------------------------------------------------
    def test_valid_container_exits_zero_on_default_profile(self):
        rc, out, err = self._validate(VALID_PDF)
        self.assertEqual(rc, 0,
                         "a valid Factur-X container must PASS under the CLI "
                         "default en16931 profile\nstdout=%s\nstderr=%s"
                         % (out, err))
        self.assertIn("PASS", out)
        self.assertNotIn("not well-formed", err)
        self.assertNotIn("Traceback", err)

    def test_valid_container_exits_one_under_xrechnung(self):
        rc, out, err = self._validate("--profile=xrechnung", VALID_PDF)
        self.assertEqual(rc, 1, (out, err))
        self.assertIn("FAIL", out)
        self.assertNotIn("Traceback", err)

    def test_container_verdict_equals_the_embedded_xml_validated_alone(self):
        """The whole point of the one-seam design: extracting the attachment
        and validating it as a plain file must give the SAME answer, byte for
        byte, on both profiles."""
        for profile in ("en16931", "xrechnung"):
            with tempfile.TemporaryDirectory() as td:
                inner = os.path.join(td, "inner.xml")
                with open(inner, "wb") as fh:
                    fh.write(pdf_container.extract_invoice_xml(VALID_PDF))
                rc_x, out_x, _ = self._validate(
                    "--json", "--profile=" + profile, inner)
            rc_p, out_p, _ = self._validate(
                "--json", "--profile=" + profile, VALID_PDF)
            self.assertEqual(rc_p, rc_x, profile)
            doc_p, doc_x = json.loads(out_p), json.loads(out_x)
            # `source` legitimately differs (the two inputs have two paths);
            # everything that is a VERDICT must be identical.
            for key in ("valid", "violations", "syntax_bindings"):
                self.assertEqual(doc_p.get(key), doc_x.get(key),
                                 "%s diverged on %r" % (profile, key))

    # (b) no second JSON shape --------------------------------------------
    def test_json_key_sets_equal_those_of_an_xml_run(self):
        """--json on a PDF must carry the SAME top-level and per-violation key
        set as --json on an XML file — a container must not smuggle in the
        report-schema envelope as a second output shape."""
        # xrechnung so BOTH runs actually carry violation records to compare.
        rc_p, out_p, err_p = self._validate(
            "--json", "--profile=xrechnung", VALID_PDF)
        rc_x, out_x, err_x = self._validate(
            "--json", "--profile=xrechnung", self.XML_REFERENCE)
        doc_p = json.loads(out_p)   # must parse at all
        doc_x = json.loads(out_x)
        self.assertEqual(set(doc_p), set(doc_x),
                         "top-level --json keys diverge: pdf-only=%s xml-only=%s"
                         % (sorted(set(doc_p) - set(doc_x)),
                            sorted(set(doc_x) - set(doc_p))))
        # The report-schema envelope must NOT have leaked in.
        self.assertNotIn("report_version", doc_p)
        self.assertNotIn("schema", doc_p)
        self.assertTrue(doc_p["violations"],
                        "fixture must produce violations for a key comparison")
        keys_p = {frozenset(v) for v in doc_p["violations"]}
        keys_x = {frozenset(v) for v in doc_x["violations"]}
        self.assertEqual(keys_p, keys_x,
                         "per-violation --json keys diverge: %s vs %s"
                         % (keys_p, keys_x))
        self.assertEqual(err_p, err_x, "stderr shapes diverge")
        self.assertEqual(rc_p, rc_x)

    # (c) unreadable containers stay an honest exit 3 ----------------------
    def test_unreadable_containers_exit_three_naming_the_token(self):
        for pdf in (NO_EMBED_PDF, ENCRYPTED_PDF):
            rc, out, err = self._validate(pdf)
            self.assertEqual(rc, 3, "%s must keep exit 3, got %d\nstderr=%s"
                             % (pdf, rc, err))
            self.assertIn("unsupported-container", err,
                          "%s must name the documented error token" % pdf)
            self.assertNotIn("Traceback", err)
            self.assertEqual(out, "", "stdout must stay clean on stderr errors")

    def test_unreadable_container_json_is_the_shared_error_object(self):
        # REPINNED by T-VHPROFDISC.1: the error object gained `profile`, the
        # same grading disclosure the graded `validate --json` document and
        # `einvoice.report`'s own error reports carry, from the same
        # report.envelope_metadata stamper. The exit code, the `error` token
        # and `valid` are unchanged, and the key set is still exact — a second
        # error shape would still fail this assertion.
        rc, out, err = self._validate("--json", "--profile", "xrechnung",
                                      NO_EMBED_PDF)
        self.assertEqual(rc, 3, err)
        doc = json.loads(out)
        self.assertEqual(set(doc),
                         {"source", "profile", "valid", "error", "message"})
        self.assertEqual(doc["profile"], "xrechnung", doc)
        self.assertEqual(doc["error"], "unsupported-container")
        self.assertFalse(doc["valid"])

    # (d) delegated formats work on a container ---------------------------
    def test_delegated_format_renders_a_container(self):
        rc, out, err = self._validate("--format", "sarif", VALID_PDF)
        self.assertEqual(rc, 0, err)
        self.assertNotIn("Traceback", err)
        doc = json.loads(out)          # non-empty, real SARIF
        self.assertIn("runs", doc)
        self.assertTrue(out.strip())

    # non-regression: non-PDF, non-XML input keeps its own route ------------
    def test_non_pdf_non_xml_still_gets_the_wrong_file_type_hint(self):
        with tempfile.TemporaryDirectory() as td:
            junk = os.path.join(td, "export.json")
            with open(junk, "wb") as fh:
                fh.write(b'{"invoice": 1}\n')
            rc, out, err = self._validate(junk)
        self.assertEqual(rc, 3, err)
        self.assertIn("S-WF: input is not well-formed XML", err)
        self.assertIn("not a PDF container either", err)
        # T-VHUX2.3: the hint must name BOTH accepted input shapes as commands
        # the installed console script can run. It previously sent the reader to
        # `python3 -m einvoice.report <invoice.pdf>` for the container route,
        # which `einvoice validate` has handled natively since T-VHERG.5 — an
        # underclaim of the one binary on the user's PATH. Assertion widened,
        # never loosened.
        self.assertIn("einvoice validate <invoice.xml>", err)
        self.assertIn("einvoice validate <invoice.pdf>", err)
        self.assertNotIn("einvoice.report <invoice.pdf>", err)
        self.assertNotIn("Traceback", err)


QUICKSTART_MD = os.path.join(HERE, "QUICKSTART.md")

#: The one format that names no rule id on ANY surface — it renders a
#: shields.io endpoint object ({"label", "message": "3 issues", ...}), i.e. a
#: COUNT. QUICKSTART's FX-CONTAINER bullet says exactly that and therefore
#: leaves it out of its per-format table. The test below does not take that on
#: trust: it re-measures badge on both surfaces and fails if it ever starts
#: naming rule ids, because at that moment the bullet's parenthetical is wrong.
COUNT_ONLY_FORMAT = "badge"

FX_ID_RE = re.compile(r"FX-CONTAINER-[A-Z0-9]+")


class TestQuickstartContainerFormatTableIsTrue(unittest.TestCase):
    """T-VHFXDOC.1 — keep QUICKSTART's per-format wrapper-findings claim honest.

    The `FX-CONTAINER-*` bullet in QUICKSTART.md used to say the wrapper checks
    were reported "by `einvoice validate --format <fmt>`" and not by "single-file
    `validate`'s default text or `--json` output". That was TRUE when written and
    was later made false by a change nobody re-read: `--format json` is a
    byte-identical alias for `--json` and `--format text` IS the default summary,
    so two of the nine advertised formats carry nothing while the other six
    (badge aside) do. A CI author who picked the obvious machine format got a
    report silently missing a finding they could have gated on.

    So this test DERIVES the truth instead of restating it. It reads the
    advertised format list out of the tool, measures which of those formats
    actually name an `FX-CONTAINER-*` id for the mismatch fixture, parses the
    table out of the QUICKSTART bullet, and asserts the two agree exactly. The
    list is never written down twice: if a future change makes `--format json`
    carry the findings, this goes red on the DOCUMENT, not on the code.

    Costs ~1 s: nine short subprocess runs over one 3 KB fixture, offline.
    """

    PROFILE = "xrechnung"
    FIXTURE = XMP_MISMATCH_PDF

    # ---- measurement -----------------------------------------------------
    def _run(self, module, *args):
        proc = subprocess.run([sys.executable, "-m", module, *args],
                              cwd=HERE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE)
        self.assertNotIn(b"Traceback", proc.stderr, (module, args))
        return proc.stdout.decode("utf-8")

    def _advertised_formats(self):
        doc = json.loads(self._run("einvoice", "info", "--json"))
        fmts = doc["formats"]
        self.assertTrue(fmts, "einvoice info must advertise formats")
        return sorted(fmts)

    def _validate_fx_ids(self, fmt):
        out = self._run("einvoice", "validate", "--profile", self.PROFILE,
                        "--format", fmt, self.FIXTURE)
        return set(FX_ID_RE.findall(out))

    def _report_fx_ids(self, fmt):
        out = self._run("einvoice.report", "--profile", self.PROFILE,
                        "--format", fmt, self.FIXTURE)
        return set(FX_ID_RE.findall(out))

    # ---- the document ----------------------------------------------------
    @staticmethod
    def _bullet():
        """The FX-CONTAINER bullet, located by TEXT (never by line number)."""
        with open(QUICKSTART_MD, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        starts = [i for i, l in enumerate(lines)
                  if l.startswith("- The `FX-CONTAINER-*`")]
        if len(starts) != 1:
            raise AssertionError(
                "expected exactly one `- The `FX-CONTAINER-*`` bullet in "
                "QUICKSTART.md, found %d" % len(starts))
        out = [lines[starts[0]]]
        for line in lines[starts[0] + 1:]:
            if line.strip() and not line.startswith("  "):
                break          # de-dented: the list item has ended
            out.append(line)
        return "\n".join(out)

    @classmethod
    def _doc_table(cls, bullet):
        """{format -> set of FX ids the doc claims that format names}."""
        fences = re.findall(r"```text\n(.*?)```", bullet, re.DOTALL)
        if len(fences) != 1:
            raise AssertionError(
                "the FX-CONTAINER bullet must carry exactly one ```text table, "
                "found %d" % len(fences))
        table = {}
        for raw in fences[0].splitlines():
            line = raw.strip()
            if not line:
                continue
            fmt = line.split()[0]
            if fmt in table:
                raise AssertionError("duplicate row for %r in the table" % fmt)
            table[fmt] = set(FX_ID_RE.findall(line))
        return table

    # ---- the assertions --------------------------------------------------
    def test_quickstart_container_format_table_matches_a_live_measurement(self):
        formats = self._advertised_formats()
        measured = {f: self._validate_fx_ids(f) for f in formats}
        carrying = {f for f, ids in measured.items() if ids}
        silent = {f for f, ids in measured.items() if not ids}
        self.assertTrue(carrying, "no --format carries the wrapper findings at "
                                  "all — the whole bullet would be wrong")

        # `badge` is excused by the bullet ONLY because it names no rule id on
        # either surface. Re-derive that; never assume it.
        self.assertEqual(
            self._validate_fx_ids(COUNT_ONLY_FORMAT), set(),
            "--format badge now names rule ids on `validate`; QUICKSTART's "
            "'names no rule id on any surface' parenthetical is now false")
        self.assertEqual(
            self._report_fx_ids(COUNT_ONLY_FORMAT), set(),
            "--format badge now names rule ids on `einvoice.report`; "
            "QUICKSTART's parenthetical is now false")

        bullet = self._bullet()
        table = self._doc_table(bullet)

        # (1) the table must cover every advertised format except the excused
        #     count-only one — no silent omissions, no invented names.
        self.assertEqual(
            set(table), set(formats) - {COUNT_ONLY_FORMAT},
            "QUICKSTART's table rows and `einvoice info --json` formats "
            "disagree: doc-only=%s tool-only=%s"
            % (sorted(set(table) - set(formats)),
               sorted(set(formats) - {COUNT_ONLY_FORMAT} - set(table))))

        # (2) the set the doc says carries the findings must BE the measured
        #     set, and nothing else.
        doc_carrying = {f for f, ids in table.items() if ids}
        self.assertEqual(
            doc_carrying, carrying - {COUNT_ONLY_FORMAT},
            "QUICKSTART names the wrong `einvoice validate --format` set as "
            "carrying FX-CONTAINER findings.\n  doc says carry : %s\n  "
            "measured carry: %s\nFix the DOCUMENT (the console --format json "
            "shape is pinned by test_report_formats.py)."
            % (sorted(doc_carrying), sorted(carrying - {COUNT_ONLY_FORMAT})))
        doc_silent = {f for f, ids in table.items() if not ids}
        self.assertEqual(
            doc_silent, silent - {COUNT_ONLY_FORMAT},
            "QUICKSTART names the wrong set as NOT carrying them.\n  doc: %s\n"
            "  measured: %s"
            % (sorted(doc_silent), sorted(silent - {COUNT_ONLY_FORMAT})))

        # (3) every id the doc prints in a row must actually be fired there.
        for fmt, ids in table.items():
            self.assertEqual(ids, ids & measured[fmt],
                             "QUICKSTART's %r row names %s, measured %s"
                             % (fmt, sorted(ids), sorted(measured[fmt])))

        # (4) the prose must still name the droppers explicitly, and must still
        #     send a CI author to a format that really works.
        for fmt in sorted(doc_silent):
            self.assertIn("`--format %s`" % fmt, bullet,
                          "the bullet must name --format %s as a surface that "
                          "drops the wrapper findings" % fmt)
        recommended = re.search(r"take `--format (\w+)`", bullet)
        self.assertIsNotNone(
            recommended, "the bullet must point a CI author at a concrete "
                         "`--format <fmt>` that reports wrapper conformance")
        self.assertIn(recommended.group(1), doc_carrying,
                      "the bullet recommends --format %s, which does not carry "
                      "the wrapper findings" % recommended.group(1))

    def test_quickstart_report_and_batch_credit_still_holds(self):
        """The half of the bullet that was TRUE must stay true: the report
        surface and `validate-batch` carry the wrapper findings where
        single-file `validate` does not."""
        bullet = self._bullet()
        table = self._doc_table(bullet)

        # `einvoice.report` on all eight tabled formats — including the json and
        # text where single-file validate is silent.
        for fmt in sorted(table):
            self.assertTrue(
                self._report_fx_ids(fmt),
                "`python3 -m einvoice.report --format %s` no longer names an "
                "FX-CONTAINER id; QUICKSTART claims all eight do" % fmt)
        self.assertIn("einvoice.report", bullet)

        # `validate-batch` on the three formats it accepts.
        self.assertIn("validate-batch", bullet)
        with tempfile.TemporaryDirectory() as td:
            shutil.copy(self.FIXTURE, td)
            for fmt in ("json", "junit", "text"):
                out = self._run("einvoice", "validate-batch", "--profile",
                                self.PROFILE, "--format", fmt, td)
                self.assertTrue(
                    FX_ID_RE.findall(out),
                    "`validate-batch --format %s` no longer names an "
                    "FX-CONTAINER id; QUICKSTART claims all three do" % fmt)

    def test_quickstart_exit_code_caveat_is_true(self):
        """The bullet warns that FX-CONTAINER findings are warnings, so the
        fixture still exits 0 under the default profile — gate on the rule id,
        not the exit code. Verify that, so the caveat cannot rot either."""
        proc = subprocess.run(
            [sys.executable, "-m", "einvoice", "validate", self.FIXTURE],
            cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(
            proc.returncode, 0,
            "QUICKSTART says this fixture still exits 0 under the default "
            "en16931 profile; got %d\n%s"
            % (proc.returncode, proc.stderr.decode("utf-8")))
        self.assertIn("still exits `0`", self._bullet())


if __name__ == "__main__":
    unittest.main(verbosity=2)
