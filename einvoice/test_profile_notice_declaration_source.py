#!/usr/bin/env python3
"""test_profile_notice_declaration_source.py — the profile-declaration notice
reads the BT-24 the document ACTUALLY declares, and stays advisory (T-VHPROF.3).

WHY THIS FILE EXISTS
--------------------
Two separate near-misses, both of which look like bugs and neither of which is.

1. THE COMMENTED-OUT URN (the "false bug report" guard).

   ``corpus/cen-en16931/cii/examples/XRechnung-O.xml`` is NAMED XRechnung and
   its raw bytes DO contain

       urn:cen.eu:en16931:2017#compliant#urn:xoev-de:kosit:standard:xrechnung_2.0

   ...inside an XML COMMENT. Its one live
   ``ram:GuidelineSpecifiedDocumentContextParameter/ram:ID`` says plain
   ``urn:cen.eu:en16931:2017``. So the document declares EN 16931, is graded
   under EN 16931, and the notice is CORRECTLY silent — there is no mismatch and
   no false pass to warn about.

   Any tool that looks for the URN with ``grep`` (or with a raw-bytes scan)
   instead of with the XML parser concludes the opposite and files a bug. The
   tempting "fix" for that non-bug — scan the bytes for a CIUS URN — would make
   this tool fire a scary notice on a document that is exactly what it claims to
   be, and would read XML that a conformant parser must ignore. THAT is the
   regression these tests exist to catch. ``test_profile_notice.py`` sweeps this
   file as one of 32 CEN examples and asserts silence; here the SAME file is
   pinned by name, with the reason stated, so a future reader who re-derives the
   bug report finds the answer instead of "fixing" it.

2. AUTO-SELECTION WOULD MOVE AN EXIT CODE (the "why not just switch" guard).

   The obvious stronger behaviour — when BT-24 declares the XRechnung CIUS, just
   GRADE with it — is measured here and rejected. Sweeping every corpus document
   the notice fires on and grading each at both profiles finds a document whose
   verdict FLIPS: ``corpus/synthetic/synth-ubl-bad-missing-buyerref.xml`` is
   valid under ``en16931`` and invalid under ``xrechnung`` (BR-DE-15, missing
   BT-10 Buyer reference). Auto-selecting would turn that document's exit 0 into
   exit 1 with no flag change — a green CI build going red because of a string
   inside an input file. The notice therefore stays ADVISORY, and this file pins
   the measurement so the trade-off is re-checked, not re-argued, if the corpus
   grows.

WHAT IS NOT CLAIMED
-------------------
  * Silence on XRechnung-O.xml is correct ONLY because its live BT-24 is plain
    EN 16931. It is not a claim that the notice may skip real CIUS documents —
    ``test_profile_notice.py`` pins the 66 KoSIT cases where it MUST fire.
  * The flip sweep proves auto-selection is unsafe on THIS corpus; it is not a
    proof that no other behaviour could ever be safe.

Stdlib only, offline, no pytest. Exits 1 on failure.
"""

from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from einvoice import report as R                       # noqa: E402
from einvoice.parser import parse_file                 # noqa: E402
from einvoice.validate import validate_root            # noqa: E402

KEY = R.PROFILE_NOTICE_KEY
PROFILES = ("en16931", "xrechnung")

#: The CII CEN example whose XRechnung URN lives in a COMMENT.
XR_O = os.path.join(HERE, "corpus", "cen-en16931", "cii", "examples",
                    "XRechnung-O.xml")

#: The URN that appears in XR_O's bytes but NOT in its element tree.
COMMENTED_URN = ("urn:cen.eu:en16931:2017#compliant#"
                 "urn:xoev-de:kosit:standard:xrechnung_2.0")

#: What XR_O's one live BT-24 element actually says.
LIVE_URN = "urn:cen.eu:en16931:2017"

#: The corpus document whose verdict flips between the two profiles.
FLIPPER = os.path.join(HERE, "corpus", "synthetic",
                       "synth-ubl-bad-missing-buyerref.xml")

CII_NS = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": ("urn:un:unece:uncefact:data:standard:"
            "ReusableAggregateBusinessInformationEntity:100"),
}


def _cli(*args):
    """Run the shipped CLI in a child process; return (rc, stdout, stderr)."""
    proc = subprocess.run(
        [sys.executable, "-m", "einvoice", "validate"] + list(args),
        cwd=HERE, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


class CommentedOutUrnIsNotADeclaration(unittest.TestCase):
    """XRechnung-O.xml declares EN 16931. The bytes only LOOK like XRechnung."""

    def test_the_urn_is_present_in_the_bytes(self):
        # If this ever fails the corpus file changed and the rest of this class
        # is guarding nothing — so assert the premise before relying on it.
        with open(XR_O, "rb") as fh:
            raw = fh.read()
        self.assertIn(COMMENTED_URN.encode("ascii"), raw,
                      "corpus file no longer contains the commented URN; "
                      "this whole test class needs revisiting")

    def test_but_it_is_inside_a_comment_not_an_element(self):
        root = ET.parse(XR_O).getroot()
        ids = [(e.text or "").strip() for e in root.findall(
            "rsm:ExchangedDocumentContext/"
            "ram:GuidelineSpecifiedDocumentContextParameter/ram:ID", CII_NS)]
        # Exactly ONE live BT-24, and it is the plain EN 16931 URN. ElementTree
        # discards comments, which is precisely the behaviour under test: a
        # commented URN is not a declaration.
        self.assertEqual(ids, [LIVE_URN])
        self.assertNotIn(COMMENTED_URN, ids)

    def test_declared_customization_id_reads_the_element_not_the_bytes(self):
        root = parse_file(XR_O)
        self.assertEqual(R.declared_customization_id(root), LIVE_URN,
                         "BT-24 must come from the parsed element; a raw-bytes "
                         "scan would return the commented XRechnung URN")

    def test_no_notice_because_declared_and_graded_profile_agree(self):
        root = parse_file(XR_O)
        for profile in PROFILES:
            self.assertIsNone(R.profile_notice_for_root(root, profile), profile)
            self.assertNotIn(KEY, R.build_report(XR_O, profile=profile),
                             profile)

    def test_cli_default_run_is_green_and_says_nothing_about_xrechnung(self):
        rc, out, err = _cli(XR_O)
        self.assertEqual(rc, 0, err)
        self.assertTrue(out.startswith("PASS:"), out)
        # The notice must NOT fire here. Guarding on the word keeps the check
        # honest even if the sentence is reworded later.
        self.assertNotIn("xrechnung", err.lower(),
                         "notice fired on a document that declares EN 16931")

    def test_cli_json_carries_no_notice_key(self):
        rc, out, err = _cli("--json", XR_O)
        self.assertEqual(rc, 0, err)
        doc = json.loads(out)
        self.assertEqual(doc["profile"], "en16931")
        self.assertNotIn(KEY, doc)


class AutoSelectionWouldMoveAnExitCode(unittest.TestCase):
    """Measured reason the notice stays advisory instead of switching profile."""

    def test_at_least_one_corpus_document_flips_verdict(self):
        flips = []
        for path in sorted(glob.glob(os.path.join(HERE, "corpus", "**",
                                                  "*.xml"), recursive=True)):
            try:
                root = parse_file(path)
            except Exception:
                continue                     # not an invoice; not this test's job
            if R.profile_notice_for_root(root, "en16931") is None:
                continue                     # notice silent -> nothing to switch
            try:
                lax = validate_root(root, "en16931").ok
                strict = validate_root(root, "xrechnung").ok
            except Exception:
                continue
            if lax != strict:
                flips.append(os.path.relpath(path, HERE))
        self.assertTrue(
            flips,
            "no corpus document changes verdict under its declared profile — "
            "the case against auto-selection rests on this measurement, so "
            "re-run it before changing the behaviour")
        self.assertIn(os.path.relpath(FLIPPER, HERE), flips)

    def test_the_flipper_really_does_change_exit_code_between_profiles(self):
        rc_default, out_default, _ = _cli(FLIPPER)
        rc_strict, out_strict, _ = _cli("--profile", "xrechnung", FLIPPER)
        self.assertEqual(rc_default, 0, out_default)
        self.assertEqual(rc_strict, 1, out_strict)
        self.assertIn("BR-DE-15", out_strict)

    def test_default_run_notices_but_does_not_switch_profile(self):
        rc, out, err = _cli("--json", FLIPPER)
        doc = json.loads(out)
        # The notice fires...
        self.assertIn(KEY, doc)
        self.assertEqual(doc[KEY]["declared_profile"], "xrechnung")
        # ...and the run is STILL graded, and still reports, as en16931.
        self.assertEqual(doc["profile"], "en16931")
        self.assertEqual(doc[KEY]["profile_used"], "en16931")
        self.assertTrue(doc["valid"])
        self.assertEqual(rc, 0, err)


if __name__ == "__main__":
    unittest.main(verbosity=1)
