#!/usr/bin/env python3
"""test_receipt_pdf.py — a conformance receipt over a Factur-X / ZUGFeRD PDF
container must describe the INVOICE, not the wrapper.

Why this suite exists (T-VHPDF.1). A receipt is the one artifact this product
builds to be handed to somebody ELSE as proof, and until this change
``einvoice receipt supplier-invoice.pdf`` sealed a falsehood: ``build_receipt``
read the container's raw bytes as XML, so the receipt said
``well_formed: false`` + ``S-WF: input is not well-formed XML`` about a
perfectly valid German e-invoice — a verdict our own ``receipt --verify``
happily certified as intact. ``einvoice validate`` had container-dispatched
since T-VHERG.5; ``receipt`` had not. The hop now lives in
``einvoice.receipt.build_receipt`` itself, so every caller (console script,
``receipt_json``, an ERP importing the module) inherits it.

What is proven here, all against bytes read off disk — never a hand-written
receipt body:

  (1) AGREEMENT. For BOTH vendored third-party containers, under BOTH profiles,
      the fatal rule ids and the pass/fail verdict in the receipt are EXACTLY
      what ``einvoice validate --json`` reports for the same file, and the two
      subcommands exit with the same code. The measured German-profile answer
      (BR-DE-1, BR-DE-2, BR-DE-15 fatal) is additionally pinned literally, so a
      future change that made BOTH surfaces agree on a WRONG answer still fails.
  (2) NO S-WF. Neither receipt contains the ``S-WF`` id or the phrase "not
      well-formed XML" — the specific lie this task removed.
  (3) THE HASH SUBJECT IS UNAMBIGUOUS. ``input_sha256`` is the SHA-256 of the
      PDF FILE as handed to the tool (asserted against a plain sha256 of the
      file's bytes, i.e. what a counterparty gets from ``sha256sum``), and the
      additive ``container`` object states that choice (``hashed`` ==
      "container-file") and carries ``embedded_xml_sha256``, the hash of the
      bytes actually graded (asserted against the extractor's output).
  (4) SHAPE. A container receipt's key paths are EXACTLY the frozen v1 shape
      from test_receipt_version.py plus the three ``container`` paths — no
      other field appears, no field disappears — and it validates against the
      committed receipt.schema.json.
  (5) NOTHING MOVED FOR XML. Every .xml receipt fixture in test_golden_snapshot
      still builds byte-identically to its COMMITTED golden and carries no
      ``container`` key. The deliberately changed golden is named: only
      ``golden/receipt-pdf-container-fullshape.json`` moved in this change (its
      verdict/well_formed/failed_fatal_rules corrected, ``container`` added) —
      and even there ``input_sha256`` is unchanged, because the hashed subject
      did not change.
  (6) AN UNREADABLE CONTAINER IS STILL A FAIL RECEIPT WITH EXIT 1, PROVEN, NOT
      ASSUMED. A PDF 1.5 file with a cross-reference STREAM and an object
      STREAM — built here, byte by byte, carrying a real embedded factur-x.xml
      — is refused by the zero-dependency extractor (that layout is a
      documented, unchanged limit), and ``receipt`` answers with a FAIL receipt
      and exit 1 that names the container reason instead of an expat column
      number. The two committed unreadable fixtures (encrypted, no
      embedded-files name tree) are checked the same way. Such a receipt is
      still a well-formed receipt: ``receipt --verify`` returns 0 on it.

Standard library only, offline, saxonche-free. The CLI legs drive the real
wrapper (``einvoice.py``) as a subprocess.
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from einvoice import pdf_container                                    # noqa: E402
from einvoice.receipt import (                                        # noqa: E402
    build_receipt, canonical_json, receipt_json, _sha256_hex)

# Reused, never re-derived: the frozen receipt shape lives in
# test_receipt_version.py and the schema checker in test_receipt_schema.py, so
# this suite cannot drift from the guards that own those contracts.
from test_receipt_version import key_paths, SHAPE_BY_VERSION          # noqa: E402
from test_receipt_schema import schema_errors, load_schema            # noqa: E402
from test_golden_snapshot import RECEIPT_FIXTURES, GOLDEN_DIR         # noqa: E402

WRAPPER = os.path.join(HERE, "einvoice.py")

#: The two vendored third-party Factur-X containers (see
#: corpus/pdf/thirdparty/PROVENANCE.md). Real files from a real toolchain, not
#: fixtures this repo synthesised.
THIRDPARTY_PDFS = (
    os.path.join(HERE, "corpus/pdf/thirdparty/EN16931_1_Teilrechnung.pdf"),
    os.path.join(HERE, "corpus/pdf/thirdparty/EN16931_Einfach.pdf"),
)

#: Committed PDFs the zero-dependency extractor cannot open (unchanged limits).
UNREADABLE_PDFS = (
    os.path.join(HERE, "corpus/pdf/encrypted.pdf"),
    os.path.join(HERE, "corpus/pdf/no-embedded.pdf"),
)

#: The three additive key paths a CONTAINER receipt carries on top of the
#: frozen v1 shape. Nothing else may appear.
CONTAINER_PATHS = frozenset({
    "receipt.container",
    "receipt.container.kind",
    "receipt.container.hashed",
    "receipt.container.embedded_xml_sha256",
})

#: Measured off disk (both containers, --profile xrechnung): the fatal ids
#: `einvoice validate` reports for these files.
EXPECTED_XRECHNUNG_FATALS = ["BR-DE-1", "BR-DE-2", "BR-DE-15"]


def sha256_of_file(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def run_cli(args):
    """Drive the REAL console entry point; returns the CompletedProcess."""
    return subprocess.run([sys.executable, WRAPPER] + list(args),
                          capture_output=True, text=True)


def validate_fatals(path, profile):
    """The fatal rule ids `einvoice validate --json` reports, plus its exit
    code and its `valid` flag — the independent answer the receipt must match."""
    proc = run_cli(["--json", "validate", path, "--profile", profile])
    doc = json.loads(proc.stdout)
    fatals = [v["rule"] for v in doc.get("violations", [])
              if v["severity"] == "fatal"]
    return fatals, doc["valid"], proc.returncode


# --------------------------------------------------------------------------
# A genuinely unsupported container: PDF 1.5 xref stream + object stream.
# --------------------------------------------------------------------------
#: A minimal but REAL invoice payload for the synthesised container. Its
#: content is irrelevant to the test (the extractor never reaches it); what
#: matters is that the file genuinely carries an embedded factur-x.xml, so the
#: refusal is about the LAYOUT and not about a missing attachment.
_SYNTH_XML = (b'<?xml version="1.0" encoding="UTF-8"?>\n'
              b'<rsm:CrossIndustryInvoice '
              b'xmlns:rsm="urn:un:unece:uncefact:data:standard:'
              b'CrossIndustryInvoice:100"/>\n')


def build_xref_stream_pdf():
    """Return the bytes of a PDF 1.5 whose cross-reference table is a *stream*
    and whose catalog / name tree / filespec live in an *object stream*.

    This is the layout every modern PDF producer emits by default and the one
    documented (SPEC/README/pdf_container's module docstring) as outside the
    zero-dependency extractor: there is no classic ``trailer`` keyword to find
    the ``/Root`` through. Built here rather than committed as a binary so the
    refusal is checked against a file whose every byte is visible in the diff.
    """
    out = bytearray(b"%PDF-1.5\n")
    offsets = {}

    # 4 0 obj — the embedded invoice XML itself (a stream, so it CANNOT live
    # inside an object stream; top-level, Flate-compressed, as producers emit).
    payload = zlib.compress(_SYNTH_XML)
    offsets[4] = len(out)
    out += (b"4 0 obj\n<< /Type /EmbeddedFile /Subtype /text#2Fxml "
            b"/Filter /FlateDecode /Length %d >>\nstream\n" % len(payload))
    out += payload
    out += b"\nendstream\nendobj\n"

    # Objects 1..3 (catalog, /Names tree, filespec) packed into an object
    # stream — none of them is directly addressable in the file.
    members = [
        (1, b"<< /Type /Catalog /Names 2 0 R /AF [3 0 R] >>"),
        (2, b"<< /EmbeddedFiles << /Names [(factur-x.xml) 3 0 R] >> >>"),
        (3, b"<< /Type /Filespec /F (factur-x.xml) /UF (factur-x.xml) "
            b"/AFRelationship /Alternative /EF << /F 4 0 R >> >>"),
    ]
    bodies = bytearray()
    pairs = bytearray()
    for num, body in members:
        pairs += b"%d %d " % (num, len(bodies))
        bodies += body + b"\n"
    objstm_data = bytes(pairs) + bytes(bodies)
    objstm_comp = zlib.compress(objstm_data)
    offsets[5] = len(out)
    out += (b"5 0 obj\n<< /Type /ObjStm /N %d /First %d /Filter /FlateDecode "
            b"/Length %d >>\nstream\n"
            % (len(members), len(pairs), len(objstm_comp)))
    out += objstm_comp
    out += b"\nendstream\nendobj\n"

    # 6 0 obj — the cross-reference STREAM (/W [1 2 1]); replaces both the
    # classic xref table and the classic trailer dictionary.
    xref_offset = len(out)
    offsets[6] = xref_offset

    def entry(type_byte, field2, field3):
        return bytes([type_byte]) + field2.to_bytes(2, "big") + bytes([field3])

    rows = [
        entry(0, 0, 255),          # object 0, the free-list head
        entry(2, 5, 0),            # object 1 -> in object stream 5, index 0
        entry(2, 5, 1),            # object 2 -> in object stream 5, index 1
        entry(2, 5, 2),            # object 3 -> in object stream 5, index 2
        entry(1, offsets[4], 0),
        entry(1, offsets[5], 0),
        entry(1, xref_offset, 0),
    ]
    xref_data = zlib.compress(b"".join(rows))
    out += (b"6 0 obj\n<< /Type /XRef /Size %d /W [1 2 1] /Root 1 0 R "
            b"/Filter /FlateDecode /Length %d >>\nstream\n"
            % (len(rows), len(xref_data)))
    out += xref_data
    out += b"\nendstream\nendobj\n"
    out += b"startxref\n%d\n%%%%EOF\n" % xref_offset
    return bytes(out)


class ContainerReceiptAgreesWithValidate(unittest.TestCase):
    """(1)+(2) The receipt reports what `validate` reports on the same bytes."""

    def test_fixtures_are_present(self):
        for pdf in THIRDPARTY_PDFS:
            self.assertTrue(os.path.isfile(pdf), pdf)

    def test_receipt_matches_validate_on_both_containers(self):
        for pdf in THIRDPARTY_PDFS:
            for profile in ("en16931", "xrechnung"):
                with self.subTest(pdf=os.path.basename(pdf), profile=profile):
                    fatals, valid, validate_rc = validate_fatals(pdf, profile)
                    proc = run_cli(["receipt", pdf, "--profile", profile])
                    doc = json.loads(proc.stdout)
                    body = doc["receipt"]
                    self.assertEqual(
                        [r["rule"] for r in body["failed_fatal_rules"]], fatals,
                        "receipt and validate disagree on the fatal rule ids")
                    self.assertEqual(body["verdict"],
                                     "PASS" if valid else "FAIL")
                    self.assertTrue(body["well_formed"])
                    # Same file, same profile, same exit code from both
                    # subcommands (receipt folds a 3 into 1, but no 3 is
                    # produced here — the container opens).
                    self.assertEqual(proc.returncode, validate_rc)

    def test_measured_german_fatals_are_pinned_literally(self):
        """Agreement alone would survive both surfaces being wrong together."""
        for pdf in THIRDPARTY_PDFS:
            with self.subTest(pdf=os.path.basename(pdf)):
                body = build_receipt(pdf, profile="xrechnung")["receipt"]
                self.assertEqual(
                    [r["rule"] for r in body["failed_fatal_rules"]],
                    EXPECTED_XRECHNUNG_FATALS)
                self.assertEqual(body["verdict"], "FAIL")

    def test_no_s_wf_and_no_not_well_formed_text(self):
        for pdf in THIRDPARTY_PDFS:
            for profile in ("en16931", "xrechnung"):
                with self.subTest(pdf=os.path.basename(pdf), profile=profile):
                    text = receipt_json(pdf, profile=profile)
                    self.assertNotIn("S-WF", text)
                    self.assertNotIn("not well-formed XML", text)


class HashSubjectIsStatedAndTrue(unittest.TestCase):
    """(3) Which bytes were hashed, and which bytes were graded."""

    def test_input_sha256_is_the_file_the_user_handed_us(self):
        for pdf in THIRDPARTY_PDFS:
            with self.subTest(pdf=os.path.basename(pdf)):
                body = build_receipt(pdf, profile="xrechnung")["receipt"]
                self.assertEqual(body["input_sha256"], sha256_of_file(pdf),
                                 "input_sha256 must be sha256sum of the PDF")
                self.assertEqual(body["container"]["hashed"], "container-file")
                self.assertEqual(body["container"]["kind"], "pdf")

    def test_embedded_xml_sha256_is_the_graded_bytes(self):
        for pdf in THIRDPARTY_PDFS:
            with self.subTest(pdf=os.path.basename(pdf)):
                body = build_receipt(pdf, profile="xrechnung")["receipt"]
                extracted = pdf_container.extract_invoice_xml(pdf)
                self.assertEqual(body["container"]["embedded_xml_sha256"],
                                 hashlib.sha256(extracted).hexdigest())
                # The two subjects are genuinely different bytes — otherwise
                # this whole field would be decoration.
                self.assertNotEqual(body["container"]["embedded_xml_sha256"],
                                    body["input_sha256"])

    def test_content_sha256_still_covers_the_whole_body(self):
        doc = build_receipt(THIRDPARTY_PDFS[0], profile="xrechnung")
        self.assertEqual(
            doc["content_sha256"],
            _sha256_hex(canonical_json(doc["receipt"]).encode("utf-8")))


class ContainerReceiptShape(unittest.TestCase):
    """(4) Exactly the frozen shape plus the three container paths."""

    def test_shape_is_v1_plus_container_only(self):
        expected = set(SHAPE_BY_VERSION[1]) | set(CONTAINER_PATHS)
        for pdf in THIRDPARTY_PDFS:
            with self.subTest(pdf=os.path.basename(pdf)):
                actual = key_paths(build_receipt(pdf, profile="xrechnung"))
                self.assertEqual(actual, expected)

    def test_container_receipt_validates_against_the_committed_schema(self):
        schema = load_schema()
        for pdf in THIRDPARTY_PDFS:
            with self.subTest(pdf=os.path.basename(pdf)):
                doc = build_receipt(pdf, profile="xrechnung")
                self.assertEqual(schema_errors(doc, schema), [])

    def test_schema_still_rejects_a_malformed_container_object(self):
        """Non-vacuity: the new optional field is CONSTRAINED, not a hole."""
        schema = load_schema()
        doc = build_receipt(THIRDPARTY_PDFS[0], profile="xrechnung")
        doc["receipt"]["container"]["kind"] = "zip"      # not in the enum
        self.assertTrue(schema_errors(doc, schema))
        doc = build_receipt(THIRDPARTY_PDFS[0], profile="xrechnung")
        doc["receipt"]["container"]["surprise"] = 1      # unknown sub-key
        self.assertTrue(schema_errors(doc, schema))


class XmlReceiptsAreByteIdentical(unittest.TestCase):
    """(5) No XML receipt moved. The ONE deliberately changed golden is
    golden/receipt-pdf-container-fullshape.json (a PDF fixture, excluded here);
    every .xml receipt golden below is untouched by this change, so byte
    identity against the committed file IS the before/after pin."""

    def _xml_fixtures(self):
        return [f for f in RECEIPT_FIXTURES if f["path"].endswith(".xml")]

    def test_there_are_xml_fixtures_to_pin(self):
        self.assertGreaterEqual(len(self._xml_fixtures()), 5)

    def test_every_xml_receipt_still_builds_its_committed_golden(self):
        for fixture in self._xml_fixtures():
            with self.subTest(fixture=fixture["name"]):
                gpath = os.path.join(GOLDEN_DIR, fixture["name"] + ".json")
                with open(gpath, "rb") as fh:
                    golden = fh.read()
                built = (receipt_json(os.path.join(HERE, fixture["path"]),
                                      profile=fixture["profile"])
                         + "\n").encode("utf-8")
                self.assertEqual(built, golden)

    def test_no_xml_receipt_grew_a_container_key(self):
        for fixture in self._xml_fixtures():
            with self.subTest(fixture=fixture["name"]):
                body = build_receipt(os.path.join(HERE, fixture["path"]),
                                     profile=fixture["profile"])["receipt"]
                self.assertNotIn("container", body)
                self.assertEqual(
                    set(body),
                    {"format", "tool", "profile", "well_formed", "verdict",
                     "input_sha256", "failed_fatal_rules"})


class UnreadableContainerStillFailsWithExitOne(unittest.TestCase):
    """(6) The exit-3-collapses-into-a-FAIL-receipt design is unchanged."""

    def _synth_path(self, tmpdir):
        path = os.path.join(tmpdir, "xref-stream.pdf")
        with open(path, "wb") as fh:
            fh.write(build_xref_stream_pdf())
        return path

    def test_synthesised_pdf15_is_genuinely_unsupported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._synth_path(tmp)
            self.assertTrue(pdf_container.is_pdf_file(path))
            with self.assertRaises(pdf_container.UnsupportedContainer) as cm:
                pdf_container.extract_invoice_xml(path)
            self.assertIn("cross-reference stream", str(cm.exception).lower())

    def test_synthesised_pdf15_yields_a_fail_receipt_exit_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._synth_path(tmp)
            proc = run_cli(["receipt", path, "--profile", "xrechnung"])
            self.assertEqual(proc.returncode, 1, proc.stderr)
            body = json.loads(proc.stdout)["receipt"]
            self.assertEqual(body["verdict"], "FAIL")
            self.assertFalse(body["well_formed"])
            # Nothing was extracted, so nothing claims to have been:
            self.assertNotIn("container", body)
            self.assertEqual(len(body["failed_fatal_rules"]), 1)
            message = body["failed_fatal_rules"][0]["message"]
            self.assertIn("unsupported container", message)
            self.assertIn("could not extract embedded invoice XML", message)

    def test_unreadable_receipt_is_still_a_verifiable_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._synth_path(tmp)
            proc = run_cli(["receipt", path])
            rpath = os.path.join(tmp, "receipt.json")
            with open(rpath, "w") as fh:
                fh.write(proc.stdout)
            verify = run_cli(["receipt", "--verify", rpath])
            self.assertEqual(verify.returncode, 0, verify.stderr)
            self.assertIn("VERIFIED", verify.stdout)

    def test_committed_unreadable_fixtures_fail_the_same_way(self):
        for pdf in UNREADABLE_PDFS:
            with self.subTest(pdf=os.path.basename(pdf)):
                proc = run_cli(["receipt", pdf, "--profile", "xrechnung"])
                self.assertEqual(proc.returncode, 1, proc.stderr)
                body = json.loads(proc.stdout)["receipt"]
                self.assertEqual(body["verdict"], "FAIL")
                self.assertNotIn("container", body)
                self.assertIn("unsupported container",
                              body["failed_fatal_rules"][0]["message"])
                self.assertEqual(body["input_sha256"], sha256_of_file(pdf))


class ContainerReceiptEndToEnd(unittest.TestCase):
    """The CLI round trip an ERP team actually runs."""

    def test_build_then_verify_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            for pdf in THIRDPARTY_PDFS:
                with self.subTest(pdf=os.path.basename(pdf)):
                    proc = run_cli(["receipt", pdf, "--profile", "xrechnung"])
                    self.assertEqual(proc.returncode, 1, proc.stderr)
                    self.assertIn("BR-DE-1", proc.stdout)
                    rpath = os.path.join(tmp, "r.json")
                    with open(rpath, "w") as fh:
                        fh.write(proc.stdout)
                    verify = run_cli(["receipt", "--verify", rpath])
                    self.assertEqual(verify.returncode, 0, verify.stderr)
                    self.assertIn("VERIFIED", verify.stdout)

    def test_cli_stdout_is_exactly_the_canonical_receipt(self):
        pdf = THIRDPARTY_PDFS[0]
        proc = run_cli(["receipt", pdf, "--profile", "xrechnung"])
        self.assertEqual(proc.stdout,
                         receipt_json(pdf, profile="xrechnung") + "\n")


class ContainerReceiptDeterminism(unittest.TestCase):
    """Determinism and the no-clock rule survive the container hop."""

    def test_two_builds_are_byte_identical(self):
        pdf = THIRDPARTY_PDFS[0]
        self.assertEqual(receipt_json(pdf, profile="xrechnung"),
                         receipt_json(pdf, profile="xrechnung"))

    def test_no_timestamp_unless_asked(self):
        body = build_receipt(THIRDPARTY_PDFS[0], profile="xrechnung")["receipt"]
        self.assertNotIn("issued_at", body)

    def test_issued_at_is_hashed_into_the_body(self):
        pdf = THIRDPARTY_PDFS[0]
        plain = build_receipt(pdf, profile="xrechnung")
        stamped = build_receipt(pdf, profile="xrechnung",
                                issued_at="2026-01-02T03:04:05Z")
        self.assertEqual(stamped["receipt"]["issued_at"],
                         "2026-01-02T03:04:05Z")
        self.assertNotEqual(stamped["content_sha256"], plain["content_sha256"])
        # …and the container facts are unaffected by the stamp.
        self.assertEqual(stamped["receipt"]["container"],
                         plain["receipt"]["container"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
