#!/usr/bin/env python3
"""test_thirdparty_pdf.py — the container reader is proven on FOREIGN bytes.

WHY THIS EXISTS (the measured gap)
----------------------------------
Every other PDF under ``corpus/pdf/`` is written by this repository's own
``corpus/pdf/make_pdf_fixtures.py`` (12 files, measured). ``test_pdf_container.py``
proves a great deal about them — but an extractor that has only ever been shown
its author's own output is not evidence for the question a prospect actually
asks: *does it read the files my toolchain makes?*

So this file drives the SHIPPED engine over two **unmodified** Factur-X
containers vendored from the test resources of the leading Java e-invoicing
library, Mustangproject (Apache-2.0; upstream URL, pinned commit sha, retrieval
date and per-file byte size in ``corpus/pdf/thirdparty/PROVENANCE.md``).

WHAT IS ASSERTED, per vendored container
----------------------------------------
  (a) BYTES ARE THE VENDORED BYTES — on-disk size AND sha256 equal the values
      PROVENANCE.md publishes, so a silent re-fetch, a re-save or an edit fails
      the build instead of quietly changing what this proof proves.
  (b) THE CONTAINER OPENS — ``einvoice.pdf_container`` extracts the embedded
      ``rsm:CrossIndustryInvoice`` XML; no ``UnsupportedContainer``, and through
      the CLI no exit 3 and no ``unsupported-container`` token anywhere in the
      output.
  (c) PASS UNDER en16931 — ``einvoice.py validate <pdf>`` exits 0 with a
      ``PASS:`` verdict and zero violations.
  (d) FAIL UNDER xrechnung — exit 1, and the fired ``(rule id, severity)`` set
      EQUALS the set measured on 2026-08-12: BR-DE-1, BR-DE-2, BR-DE-15 fatal
      plus BR-DE-21 warning. Asserted as an exact set, so both a lost rule and
      a new spurious one break this test.
  (e) NO INVENTED CONTAINER WARNING — no ``FX-CONTAINER-*`` / ``FX-PDFA3-*``
      finding fires on either file (measured: none does), asserted as an
      absence rather than fabricated.
  (f) THE PROVENANCE FILE ITSELF carries what a redistributor owes: upstream
      repo URL, a 40-hex pinned commit sha, the Apache-2.0 licence, the
      retrieval date, and one row per vendored file.

Offline and stdlib-only: nothing here fetches anything. The vendored bytes are
committed; re-fetching is a human act recorded in PROVENANCE.md.

Run: python3 test_thirdparty_pdf.py
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from einvoice import pdf_container  # noqa: E402

THIRDPARTY_DIR = os.path.join(HERE, "corpus", "pdf", "thirdparty")
PROVENANCE = os.path.join(THIRDPARTY_DIR, "PROVENANCE.md")

VENDORED = ("EN16931_Einfach.pdf", "EN16931_1_Teilrechnung.pdf")

UPSTREAM_REPO = "https://github.com/ZUGFeRD/mustangproject"

# Measured 2026-08-12 by driving `einvoice.py validate ... --profile xrechnung`
# over BOTH vendored containers: identical finding set for both files.
EXPECTED_XRECHNUNG_FINDINGS = frozenset((
    ("BR-DE-1", "fatal"),
    ("BR-DE-2", "fatal"),
    ("BR-DE-15", "fatal"),
    ("BR-DE-21", "warning"),
))

# `| `NAME.pdf` | 37897 | <sha256> |`
ROW_RE = re.compile(
    r"^\|\s*`(?P<name>[A-Za-z0-9_.\-]+\.pdf)`\s*\|\s*(?P<bytes>\d+)\s*\|\s*"
    r"`(?P<sha>[0-9a-f]{64})`\s*\|\s*$", re.MULTILINE)

SHA40_RE = re.compile(r"\b[0-9a-f]{40}\b")


def _provenance_text():
    with open(PROVENANCE, encoding="utf-8") as fh:
        return fh.read()


def _provenance_rows():
    """``{filename: (declared_bytes, declared_sha256)}`` parsed out of the
    PROVENANCE.md table — the published claim this test measures against."""
    return {m.group("name"): (int(m.group("bytes")), m.group("sha"))
            for m in ROW_RE.finditer(_provenance_text())}


def _path(name):
    return os.path.join(THIRDPARTY_DIR, name)


def _run_cli(*args):
    """Drive the REAL entry point across a process boundary, from einvoice/."""
    proc = subprocess.run([sys.executable, "einvoice.py", *args],
                          cwd=HERE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE)
    return proc.returncode, proc.stdout.decode(), proc.stderr.decode()


def _fired(report_dict):
    return frozenset((v["rule"], v["severity"])
                     for v in report_dict.get("violations", []))


class TestVendoredBytes(unittest.TestCase):
    """(a) the committed bytes are exactly what PROVENANCE.md publishes."""

    def test_directory_holds_exactly_the_two_files_plus_provenance(self):
        entries = sorted(e for e in os.listdir(THIRDPARTY_DIR)
                         if not e.startswith(".") and e != "__pycache__")
        self.assertEqual(entries,
                         sorted(list(VENDORED) + ["PROVENANCE.md"]),
                         "thirdparty/ must hold exactly the two vendored "
                         "containers and their PROVENANCE.md")

    def test_sizes_and_digests_match_provenance(self):
        rows = _provenance_rows()
        self.assertEqual(sorted(rows), sorted(VENDORED),
                         "PROVENANCE.md must publish one row per vendored file")
        for name in VENDORED:
            declared_size, declared_sha = rows[name]
            with open(_path(name), "rb") as fh:
                blob = fh.read()
            self.assertEqual(len(blob), declared_size,
                             "%s: on-disk size %d != PROVENANCE.md %d"
                             % (name, len(blob), declared_size))
            self.assertEqual(hashlib.sha256(blob).hexdigest(), declared_sha,
                             "%s: sha256 differs from PROVENANCE.md — the "
                             "vendored bytes changed" % name)
            self.assertTrue(blob.startswith(b"%PDF-"), "%s: not a PDF" % name)

    def test_bytes_are_not_ours(self):
        """The whole point: these are NOT written by make_pdf_fixtures.py."""
        gen = os.path.join(HERE, "corpus", "pdf", "make_pdf_fixtures.py")
        self.assertTrue(os.path.exists(gen))
        with open(gen, encoding="utf-8") as fh:
            src = fh.read()
        for name in VENDORED:
            self.assertNotIn(name, src,
                             "%s must come from upstream, not from our own "
                             "fixture generator" % name)


class TestProvenanceFile(unittest.TestCase):
    """(f) a redistributor's obligations are actually on the page."""

    def setUp(self):
        self.text = _provenance_text()

    def test_names_upstream_repo(self):
        self.assertIn(UPSTREAM_REPO, self.text)

    def test_pins_a_full_commit_sha_and_fetches_from_it(self):
        shas = SHA40_RE.findall(self.text)
        self.assertTrue(shas, "PROVENANCE.md pins no 40-hex commit sha")
        pinned = [s for s in shas
                  if "raw.githubusercontent.com/ZUGFeRD/mustangproject/%s/" % s
                  in self.text]
        self.assertTrue(pinned,
                        "no pinned sha appears in the raw URL actually used — "
                        "a pin nobody fetched from is not a pin")
        for name in VENDORED:
            self.assertIn("library/src/test/resources/%s" % name, self.text,
                          "%s: PROVENANCE.md does not give the raw URL path"
                          % name)

    def test_states_licence_and_links_upstream_licence_text(self):
        self.assertIn("Apache-2.0", self.text)
        self.assertIn("%s/blob/master/LICENSE" % UPSTREAM_REPO, self.text)

    def test_states_retrieval_date(self):
        self.assertTrue(re.search(r"\b20\d\d-\d\d-\d\d\b", self.text),
                        "PROVENANCE.md states no ISO retrieval date")


class TestExtraction(unittest.TestCase):
    """(b) + (e) the container opens and declares itself consistently."""

    def test_embedded_cii_is_extracted(self):
        for name in VENDORED:
            xml = pdf_container.extract_invoice_xml(_path(name))
            self.assertIsInstance(xml, bytes)
            self.assertIn(b"CrossIndustryInvoice", xml,
                          "%s: extracted payload is not a CII invoice" % name)
            self.assertGreater(len(xml), 1000, name)

    def test_recognised_as_pdf_by_magic(self):
        for name in VENDORED:
            self.assertTrue(pdf_container.is_pdf_file(_path(name)), name)

    def test_no_container_declaration_finding_fires(self):
        """Measured: neither file trips an FX-CONTAINER-*/FX-PDFA3-* check."""
        for name in VENDORED:
            inspection = pdf_container.inspect_container(_path(name))
            ids = [f.rule_id for f in (inspection.findings or [])]
            self.assertEqual(ids, [],
                             "%s: unexpected container finding(s) %r" % (name, ids))


class TestVerdicts(unittest.TestCase):
    """(c) + (d) the SHIPPED CLI grades foreign containers as measured."""

    def test_pass_under_en16931(self):
        for name in VENDORED:
            code, out, err = _run_cli("validate",
                                      "corpus/pdf/thirdparty/%s" % name)
            self.assertEqual(code, 0,
                             "%s: expected exit 0 under en16931, got %d\n%s%s"
                             % (name, code, out, err))
            self.assertIn("PASS:", out, name)
            self.assertNotIn("unsupported-container", out + err, name)

    def test_en16931_json_has_no_violations(self):
        for name in VENDORED:
            code, out, _ = _run_cli("validate",
                                    "corpus/pdf/thirdparty/%s" % name,
                                    "--format", "json")
            self.assertEqual(code, 0, name)
            data = json.loads(out)
            self.assertTrue(data["valid"], name)
            self.assertEqual(_fired(data), frozenset(), name)

    def test_fail_under_xrechnung_with_the_measured_rule_ids(self):
        for name in VENDORED:
            code, out, err = _run_cli("validate",
                                      "corpus/pdf/thirdparty/%s" % name,
                                      "--profile", "xrechnung")
            self.assertEqual(code, 1,
                             "%s: expected exit 1 under xrechnung, got %d\n%s%s"
                             % (name, code, out, err))
            self.assertIn("FAIL:", out, name)
            self.assertNotIn("unsupported-container", out + err, name)

    def test_xrechnung_finding_set_is_exact(self):
        for name in VENDORED:
            code, out, _ = _run_cli("validate",
                                    "corpus/pdf/thirdparty/%s" % name,
                                    "--profile", "xrechnung",
                                    "--format", "json")
            self.assertEqual(code, 1, name)
            data = json.loads(out)
            self.assertEqual(_fired(data), EXPECTED_XRECHNUNG_FINDINGS,
                             "%s: xrechnung finding set drifted" % name)
            self.assertEqual(data["violation_count"],
                             len(EXPECTED_XRECHNUNG_FINDINGS), name)
            # No container-integrity finding hides inside the German set.
            self.assertEqual(
                [v["rule"] for v in data["violations"]
                 if v["rule"].startswith(("FX-CONTAINER-", "FX-PDFA3-"))],
                [], name)

    def test_both_files_get_the_same_verdict(self):
        """The claim is about the reader, not about one lucky file."""
        sets = []
        for name in VENDORED:
            _, out, _ = _run_cli("validate",
                                 "corpus/pdf/thirdparty/%s" % name,
                                 "--profile", "xrechnung", "--format", "json")
            sets.append(_fired(json.loads(out)))
        self.assertEqual(sets[0], sets[1])


class TestOwnCorpusUntouched(unittest.TestCase):
    """The vendored evidence is ADDITIVE: our own 12 fixtures still stand."""

    def test_own_pdf_corpus_still_holds_twelve_files(self):
        own = [e for e in os.listdir(os.path.join(HERE, "corpus", "pdf"))
               if e.endswith(".pdf")]
        self.assertEqual(len(own), 12,
                         "the hand-built PDF corpus must stay at 12 files "
                         "(vendored evidence lives in thirdparty/), got %r"
                         % sorted(own))


if __name__ == "__main__":
    unittest.main(verbosity=2)
