"""test_pdf_validate_file.py — pin `validate_file` on a Factur-X/ZUGFeRD PDF.

Fast, stdlib-only, saxonche-free, offline. Companion to `test_pdf_container.py`
(which pins the extractor and the `einvoice.report` / CLI wiring); this file
pins the LIBRARY entry point `einvoice.validate_file`, which until now answered
a PDF invoice on disk with `NotWellFormed: not well-formed (invalid token):
line 1, column 8` — the documented "pick this one when the invoice is on disk"
call failing on the file format German e-invoicing actually ships.

What is asserted:

  1. Container parity. `validate_file(<facturx>.pdf)` returns a `Result` whose
     `.valid` matches `validate_bytes` on the same bytes and whose sorted
     `rule_id` list equals `validate_bytes`' non-`FX-CONTAINER-*` rule list —
     under BOTH profiles, over every openable committed container fixture.
  2. Return type. It is still a `Result`, never a dict. The `Result` /
     `dict` asymmetry with `validate_bytes` is documented and deliberate.
  3. `FX-CONTAINER-*` findings stay OUT of `Result.violations` (they are
     report-layer dicts keyed `rule`; `Violation` is keyed `rule_id` and has no
     seat for them) and stay reachable through `validate_bytes`. Pinned on
     `facturx-af-missing.pdf`, which really does fire `FX-CONTAINER-AF`.
  4. Every input form works and agrees: path str, `os.PathLike`, `io.BytesIO`,
     open binary file object. The `%PDF-` sniff must not eat a caller's stream.
  5. Unopenable container (truncated / encrypted / no `/EmbeddedFiles`) raises
     `NotWellFormed` carrying the literal `unsupported-container` token — never
     a passing `Result`, never a traceback, never a dict.
  6. Non-regression: the XML paths are unchanged. Same verdict and same
     violation list as before this change, across all four input forms, on a
     UBL fixture and a CII fixture; malformed XML still raises `NotWellFormed`;
     a missing path still raises `FileNotFoundError` (a usage error, not a
     conformance verdict).
  7. The public surface did not move: `einvoice.__all__` is still exactly the
     documented names (ten since T-VHLANG.1 added the text-only `localize`)
     and no new exception class appeared.

Run: python3 test_pdf_validate_file.py
"""

import io
import os
import pathlib
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import einvoice  # noqa: E402
from einvoice import NotWellFormed  # noqa: E402
from einvoice.validate import Result  # noqa: E402

PDF_DIR = os.path.join(HERE, "corpus", "pdf")

#: Committed containers the zero-dependency extractor CAN open. Each wraps a
#: real corpus CrossIndustryInvoice; the differences between them are in the
#: PDF wrapper's declarations (relationship, /AFRelationship, XMP), which is
#: exactly the layer that must NOT leak into `Result`.
OPENABLE = (
    "facturx-valid.pdf",
    "facturx-valid-uncompressed.pdf",
    "facturx-fullshape.pdf",
    "facturx-af-missing.pdf",
    "facturx-afrel-bad.pdf",
    "facturx-pdfa3-missing.pdf",
    "facturx-xmp-mismatch.pdf",
    "facturx-xmp-missing.pdf",
    "facturx-bad.pdf",
)

#: Containers the extractor cannot reduce to embedded XML. Each must RAISE.
UNOPENABLE = ("facturx-truncated.pdf", "encrypted.pdf", "no-embedded.pdf")

PROFILES = ("en16931", "xrechnung")

#: XML fixtures used for the non-regression pins: one UBL (fires BR-DE-* under
#: the xrechnung profile) and one CII (the other supported syntax).
UBL_BROKEN = os.path.join(HERE, "examples", "01-missing-fields", "broken.xml")


def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


def _ids(result):
    return sorted(v.rule_id for v in result.violations)


#: The two prefixes the container-declaration layer uses. `FX-CONTAINER-*` is
#: the attachment/XMP/profile family; `FX-PDFA3-*` is the PDF/A-3 part and
#: conformance-level family. Both are report-layer entries keyed `rule` with no
#: `Violation` representation, so neither may appear in `Result.violations`.
CONTAINER_PREFIXES = ("FX-CONTAINER-", "FX-PDFA3-")


def _is_container_rule(rule):
    return str(rule).startswith(CONTAINER_PREFIXES)


def _report_ids(report, drop_container=True):
    out = []
    for v in report["violations"]:
        rule = str(v["rule"])
        if drop_container and _is_container_rule(rule):
            continue
        out.append(rule)
    return sorted(out)


def _declared_container_rule_ids(path):
    """The container-declaration rule ids the extractor itself reports for
    ``path`` — the authoritative definition of "the wrapper layer", read from
    :mod:`einvoice.pdf_container` rather than from a prefix guess."""
    from einvoice import pdf_container
    inspection = pdf_container.inspect_container_from_bytes(_read(path))
    return sorted(f.rule_id for f in inspection.findings)


def _find_cii_fixture():
    """Any committed CII (`CrossIndustryInvoice`) XML file, for form 6."""
    for root, _dirs, files in os.walk(os.path.join(HERE, "corpus")):
        for name in sorted(files):
            if not name.endswith(".xml"):
                continue
            path = os.path.join(root, name)
            try:
                head = _read(path)[:4096]
            except OSError:
                continue
            if b"CrossIndustryInvoice" in head:
                return path
    return None


class ContainerParity(unittest.TestCase):
    """`validate_file` on a PDF == `validate_bytes` on the same bytes, minus
    the container-declaration layer that a `Result` structurally cannot hold."""

    def test_every_openable_container_matches_validate_bytes(self):
        for name in OPENABLE:
            path = os.path.join(PDF_DIR, name)
            data = _read(path)
            for profile in PROFILES:
                with self.subTest(fixture=name, profile=profile):
                    result = einvoice.validate_file(path, profile=profile)
                    report = einvoice.validate_bytes(
                        data, filename=path, profile=profile)
                    self.assertIsInstance(result, Result)
                    self.assertNotIsInstance(result, dict)
                    self.assertEqual(bool(result.valid), bool(report["valid"]))
                    self.assertEqual(_ids(result), _report_ids(report))

    def test_valid_containers_are_valid_instead_of_raising(self):
        # The headline regression: before this change these raised
        # NotWellFormed("not well-formed (invalid token): line 1, column 8").
        for name in ("facturx-valid.pdf", "facturx-fullshape.pdf"):
            with self.subTest(fixture=name):
                result = einvoice.validate_file(
                    os.path.join(PDF_DIR, name), profile="en16931")
                self.assertIsInstance(result, Result)
                self.assertIs(result.valid, True)
                self.assertEqual(_ids(result), [])

    def test_a_failing_container_still_fails_with_the_inner_rule_ids(self):
        # Parity must not be "everything passes": the xrechnung profile really
        # does fire on the embedded CII of the valid-wrapper fixture.
        result = einvoice.validate_file(
            os.path.join(PDF_DIR, "facturx-valid.pdf"), profile="xrechnung")
        self.assertFalse(result.valid)
        self.assertTrue(_ids(result), "fixture lost its BR-DE-* findings")
        for rule_id in _ids(result):
            self.assertFalse(_is_container_rule(rule_id))


class ContainerFindingsStayInTheReportLayer(unittest.TestCase):
    """`FX-CONTAINER-*` has no `Violation` representation, so it cannot and
    must not appear in `Result.violations` — and must still be reachable."""

    FIXTURE = "facturx-af-missing.pdf"

    def test_fx_container_finding_is_absent_from_result_but_present_in_report(self):
        path = os.path.join(PDF_DIR, self.FIXTURE)
        report = einvoice.validate_bytes(
            _read(path), filename=path, profile="xrechnung")
        container_ids = [str(v["rule"]) for v in report["violations"]
                         if _is_container_rule(v["rule"])]
        # Guard the guard: if the fixture stopped firing a container finding
        # this test would pass vacuously.
        self.assertIn("FX-CONTAINER-AF", container_ids)
        # ...and the prefix filter must agree with the extractor's own list.
        self.assertEqual(sorted(container_ids),
                         _declared_container_rule_ids(path))

        result = einvoice.validate_file(path, profile="xrechnung")
        self.assertNotIn("FX-CONTAINER-AF", _ids(result))
        self.assertEqual(_ids(result), _report_ids(report))
        # And the Result is strictly the embedded XML's verdict, so it is
        # exactly the report's list minus the container layer — no more, no
        # fewer.
        self.assertEqual(
            sorted(_ids(result) + container_ids),
            _report_ids(report, drop_container=False))

    def test_violation_namedtuple_has_no_container_field(self):
        # Pins the "do not invent a new Violation field for it" decision.
        result = einvoice.validate_file(
            os.path.join(PDF_DIR, self.FIXTURE), profile="xrechnung")
        self.assertTrue(result.violations)
        fields = set(result.violations[0]._fields)
        self.assertIn("rule_id", fields)
        for banned in ("container", "container_findings", "rule"):
            self.assertNotIn(banned, fields)


class AllFourInputFormsAgree(unittest.TestCase):
    """The `%PDF-` sniff must not consume a caller's stream, for either route."""

    def _forms(self, path):
        yield "str", path
        yield "PathLike", pathlib.Path(path)
        yield "BytesIO", io.BytesIO(_read(path))
        yield "open-file", open(path, "rb")

    def _check(self, path, profile):
        baseline = einvoice.validate_file(path, profile=profile)
        for label, source in self._forms(path):
            with self.subTest(form=label):
                try:
                    result = einvoice.validate_file(source, profile=profile)
                finally:
                    if hasattr(source, "close"):
                        source.close()
                self.assertIsInstance(result, Result)
                self.assertEqual(bool(result.valid), bool(baseline.valid))
                self.assertEqual(_ids(result), _ids(baseline))

    def test_container_all_forms(self):
        for name in ("facturx-valid.pdf", "facturx-af-missing.pdf"):
            for profile in PROFILES:
                with self.subTest(fixture=name, profile=profile):
                    self._check(os.path.join(PDF_DIR, name), profile)

    def test_xml_all_forms(self):
        for profile in PROFILES:
            with self.subTest(fixture="ubl", profile=profile):
                self._check(UBL_BROKEN, profile)
        cii = _find_cii_fixture()
        self.assertIsNotNone(cii, "no CrossIndustryInvoice fixture found")
        for profile in PROFILES:
            with self.subTest(fixture="cii", profile=profile):
                self._check(cii, profile)

    def test_bytesio_container_is_fully_consumed_not_half_eaten(self):
        # A half-eaten stream would hand the parser a buffer missing its head,
        # which is precisely the bug class this sniff could introduce.
        data = _read(os.path.join(PDF_DIR, "facturx-valid.pdf"))
        buf = io.BytesIO(data)
        result = einvoice.validate_file(buf, profile="en16931")
        self.assertIs(result.valid, True)
        self.assertEqual(buf.read(), b"", "input stream left unread at the end")


class UnopenableContainerNeverPasses(unittest.TestCase):
    """`Result` has no error channel, so an unreadable PDF must RAISE."""

    def test_raises_not_well_formed_with_the_unsupported_container_token(self):
        for name in UNOPENABLE:
            path = os.path.join(PDF_DIR, name)
            for profile in PROFILES:
                with self.subTest(fixture=name, profile=profile):
                    with self.assertRaises(NotWellFormed) as ctx:
                        einvoice.validate_file(path, profile=profile)
                    message = str(ctx.exception)
                    self.assertIn("unsupported-container", message)
                    # The reason must survive, not just the token: a bare token
                    # tells an ERP developer nothing about WHY.
                    self.assertGreater(
                        len(message), len("unsupported-container") + 20,
                        "message carries the token but no reason: %r" % message)

    def test_never_returns_a_passing_result(self):
        for name in UNOPENABLE:
            path = os.path.join(PDF_DIR, name)
            with self.subTest(fixture=name):
                try:
                    result = einvoice.validate_file(path)
                except NotWellFormed:
                    continue
                self.fail("unsupported container returned %r (valid=%r) "
                          "instead of raising" % (type(result), result.valid))

    def test_validate_bytes_agrees_it_is_unsupported(self):
        # The two surfaces must name ONE failure ONE way: dict-shaped
        # error="unsupported-container" there, the same literal token in the
        # exception message here.
        for name in UNOPENABLE:
            path = os.path.join(PDF_DIR, name)
            with self.subTest(fixture=name):
                report = einvoice.validate_bytes(_read(path), filename=path)
                self.assertFalse(report["valid"])
                self.assertEqual(report.get("error"), "unsupported-container")


class XmlPathsUnchanged(unittest.TestCase):
    """Non-regression: nothing about the XML route moved."""

    def test_broken_ubl_keeps_its_exact_findings(self):
        result = einvoice.validate_file(UBL_BROKEN, profile="xrechnung")
        self.assertIsInstance(result, Result)
        self.assertFalse(result.valid)
        # The README documents this fixture as firing three violations under
        # the xrechnung profile; pin the count and the ids so a silent change
        # in either direction fails here.
        self.assertEqual(len(result.violations), 3)
        self.assertEqual(_ids(result),
                         ["BR-DE-15", "BR-DE-2", "BR-DE-TMP-32"])
        # ...and the en16931 profile is unaffected by the German layer.
        core = einvoice.validate_file(UBL_BROKEN, profile="en16931")
        for rule_id in _ids(core):
            self.assertFalse(rule_id.startswith("BR-DE-"))

    def test_malformed_xml_still_raises_not_well_formed(self):
        for payload in (b"<not xml at all",
                        b"<Invoice><unclosed></Invoice>",
                        b"",
                        b"not xml, not a pdf, just prose\n"):
            with self.subTest(payload=payload[:20]):
                with self.assertRaises(NotWellFormed):
                    einvoice.validate_file(io.BytesIO(payload))
        with tempfile.TemporaryDirectory() as td:
            junk = os.path.join(td, "junk.xml")
            with open(junk, "wb") as fh:
                fh.write(b'{"invoice": 1}\n')
            with self.assertRaises(NotWellFormed):
                einvoice.validate_file(junk)

    def test_a_pdf_shaped_message_is_not_claimed_for_plain_xml(self):
        # Malformed XML must NOT be mislabelled as a container problem.
        with self.assertRaises(NotWellFormed) as ctx:
            einvoice.validate_file(io.BytesIO(b"<not xml at all"))
        self.assertNotIn("unsupported-container", str(ctx.exception))

    def test_missing_path_still_raises_filenotfounderror(self):
        # A usage error stays a usage error (CLI exit 2), not a conformance
        # verdict and not NotWellFormed.
        with self.assertRaises(FileNotFoundError):
            einvoice.validate_file(os.path.join(HERE, "no", "such", "file.xml"))

    def test_a_known_good_corpus_invoice_still_passes(self):
        good = os.path.join(
            HERE, "corpus", "xrechnung-testsuite", "src", "test",
            "business-cases", "standard", "01.01a-INVOICE_ubl.xml")
        self.assertTrue(os.path.exists(good), good)
        result = einvoice.validate_file(good, profile="en16931")
        self.assertIs(result.valid, True)
        self.assertEqual(_ids(result), [])


class PublicSurfaceUnmoved(unittest.TestCase):

    def test_all_is_still_exactly_the_documented_names(self):
        # REPOINTED (not loosened) by T-VHLANG.1: `localize` was ADDED to the
        # public surface as the in-process route to the German rule text, so
        # the pinned list grew by exactly that one name. Nothing was removed,
        # and the assertion is still an exact set + exact length.
        self.assertEqual(len(einvoice.__all__), 10, einvoice.__all__)
        self.assertEqual(
            sorted(einvoice.__all__),
            sorted(["validate", "validate_file", "validate_root", "Result",
                    "NotWellFormed", "validate_batch", "fails_at",
                    "capabilities", "validate_bytes", "localize"]))

    def test_no_new_public_exception_class_appeared(self):
        exported = [getattr(einvoice, name) for name in einvoice.__all__]
        exceptions = [obj for obj in exported
                      if isinstance(obj, type) and issubclass(obj, BaseException)]
        self.assertEqual(exceptions, [einvoice.NotWellFormed])

    def test_validate_root_signature_is_untouched(self):
        # validate_root takes an already-parsed Element, so a container can
        # never reach it; it is deliberately out of scope for this change.
        import inspect
        params = list(inspect.signature(einvoice.validate_root).parameters)
        self.assertEqual(params, ["root", "profile"])
        params = list(inspect.signature(einvoice.validate_file).parameters)
        self.assertEqual(params, ["path", "profile"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
