#!/usr/bin/env python3
"""test_examples.py — prove the onboarding examples corpus is real and current.

Fast, stdlib-only, saxonche-free, offline. It drives the REAL einvoice.report
engine (the same entry point gen_examples.py drives and an end user runs) over
every example directory under einvoice/examples/. There are TWO kinds, and each
gets the assertions that make sense for it.

BREAK/FIX examples (01-missing-fields, 02-cii-missing-fields):

  1. broken.xml, fixed.xml and report.json all exist.
  2. The committed report.json equals live engine output field-for-field
     (json.loads), i.e. gen_examples.py has been run and is not stale — the
     committed report can never silently drift from what the tool emits.
  3. broken.xml is genuinely non-conformant: the engine reports at least one
     fatal (or error) finding.
  4. fixed.xml is the correction: the engine reports valid:true with
     fatal_count == 0.
  5. The report's source path is the relative example path (not an absolute /
     machine-specific path baked into the committed file).

PROFILE-CONTRAST examples (03-pdf-en16931-vs-xrechnung): the input is a REAL,
UNMODIFIED, VALID invoice, so there is no broken.xml and no fixed.xml to
assert — mutating a vendored third-party file to force it into the break/fix
mould would be fabrication. What is asserted instead is the contrast itself:

  1. example.json manifests the input and >= 2 profiles, and one committed
     report.<profile>.json exists per profile.
  2. Each committed report equals live engine output for that profile,
     byte-for-byte as gen_examples.py renders it (no drift, no hand-edit), and
     declares the profile it was asked for.
  3. The verdicts genuinely DIFFER — at least one profile says valid:true and
     at least one says valid:false. An example that stopped contrasting
     (because a rule set moved) fails here instead of quietly becoming a
     duplicate.
  4. Exit codes match the verdicts: 0 where valid, 1 where invalid.
  5. The input is referenced in place, NOT duplicated into the example
     directory — the manifest source resolves outside the example dir, and no
     copy of it sits inside.

Provenance: each broken.xml is a MINIMAL mutation of a real, valid corpus
document whose exact path is recorded in that fixture's own comment header
(corpus/vendored/valid/xr-01.01a_ubl.xml for the UBL example 01-missing-fields;
corpus/xrechnung-testsuite/.../01.01a-INVOICE_uncefact.xml, the CII rendering
of the same KoSIT business case, for 02-cii-missing-fields), and each fixed.xml
restores exactly the removed element(s) — see the comment header inside every
example XML file. The profile-contrast input is vendored unmodified with its
sha256 and licence recorded in corpus/pdf/thirdparty/PROVENANCE.md.

Run:  python3 test_examples.py
"""

import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from gen_examples import (  # noqa: E402
    find_example_dirs, live_report_json, render, example_kind, example_outputs,
    load_manifest, EXAMPLES_DIR, KIND_BREAK_FIX, KIND_PROFILE_CONTRAST,
)


def run_report(rel_path, profile=None):
    """Drive `python3 -m einvoice.report <rel_path> --format json` from HERE."""
    cmd = [sys.executable, "-m", "einvoice.report", rel_path,
           "--format", "json"]
    if profile is not None:
        cmd += ["--profile", profile]
    proc = subprocess.run(
        cmd, cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    return proc


class ExamplesCorpusTest(unittest.TestCase):
    def test_at_least_one_example(self):
        self.assertTrue(
            find_example_dirs(),
            "expected at least one example dir with broken.xml under %s"
            % EXAMPLES_DIR)

    def test_readme_exists(self):
        self.assertTrue(
            os.path.isfile(os.path.join(EXAMPLES_DIR, "README.md")),
            "examples/README.md walkthrough is required")

    def test_both_kinds_are_present(self):
        """The corpus really exercises both example shapes.

        Without this the profile-contrast branch below could silently stop
        running (e.g. a manifest renamed) and the suite would still be green.
        """
        kinds = {example_kind(d) for d in find_example_dirs()}
        self.assertIn(KIND_BREAK_FIX, kinds)
        self.assertIn(KIND_PROFILE_CONTRAST, kinds)

    def test_each_example(self):
        for d in find_example_dirs():
            rel = os.path.relpath(d, HERE)
            if example_kind(d) != KIND_BREAK_FIX:
                continue
            with self.subTest(example=rel):
                broken = os.path.join(d, "broken.xml")
                fixed = os.path.join(d, "fixed.xml")
                report_path = os.path.join(d, "report.json")

                # (1) all three files present.
                self.assertTrue(os.path.isfile(broken), "%s/broken.xml" % rel)
                self.assertTrue(os.path.isfile(fixed), "%s/fixed.xml" % rel)
                self.assertTrue(os.path.isfile(report_path),
                                "%s/report.json (run gen_examples.py)" % rel)

                # (2) committed report.json == live engine output (no drift).
                live = live_report_json(broken)
                with open(report_path, encoding="utf-8") as fh:
                    committed_text = fh.read()
                committed = json.loads(committed_text)
                self.assertEqual(
                    committed, live,
                    "%s/report.json is STALE vs live engine output — run "
                    "`python3 gen_examples.py`" % rel)
                # And the committed serialization is exactly what the generator
                # writes (byte-for-byte), so a hand-edit is caught too.
                self.assertEqual(
                    committed_text, render(live),
                    "%s/report.json serialization differs from gen_examples "
                    "output — run `python3 gen_examples.py`" % rel)

                # (2b) the report describes the broken invoice, and its source
                # is the relative path (never absolute).
                self.assertEqual(committed["source"],
                                 os.path.relpath(broken, HERE))
                self.assertFalse(os.path.isabs(committed["source"]))

                # (3) broken.xml is genuinely non-conformant: >=1 fatal/error.
                fatal_like = [v for v in live.get("violations", [])
                              if v.get("severity") in ("fatal", "error")]
                self.assertGreaterEqual(
                    len(fatal_like), 1,
                    "%s/broken.xml fired no fatal/error finding — it is not "
                    "actually non-conformant" % rel)
                self.assertFalse(live["valid"], "%s/broken.xml" % rel)
                self.assertGreaterEqual(live["fatal_count"], 1)

                # broken CLI exits non-zero (fatal contract).
                self.assertEqual(run_report(
                    os.path.relpath(broken, HERE)).returncode, 1)

                # (4) fixed.xml passes: valid:true, fatal_count == 0, exit 0.
                fixed_proc = run_report(os.path.relpath(fixed, HERE))
                self.assertEqual(
                    fixed_proc.returncode, 0,
                    "%s/fixed.xml did not pass:\n%s" % (
                        rel, fixed_proc.stdout.decode("utf-8")))
                fixed_report = json.loads(fixed_proc.stdout.decode("utf-8"))
                self.assertTrue(fixed_report["valid"],
                                "%s/fixed.xml valid:false" % rel)
                self.assertEqual(fixed_report["fatal_count"], 0,
                                 "%s/fixed.xml has fatal findings" % rel)


class ProfileContrastExamplesTest(unittest.TestCase):
    """The `same bytes, two profiles, two verdicts` examples."""

    def contrast_dirs(self):
        return [d for d in find_example_dirs()
                if example_kind(d) == KIND_PROFILE_CONTRAST]

    def test_each_contrast_example(self):
        for d in self.contrast_dirs():
            rel = os.path.relpath(d, HERE)
            with self.subTest(example=rel):
                manifest = load_manifest(d)
                outputs = example_outputs(d)
                self.assertGreaterEqual(
                    len(outputs), 2,
                    "%s must contrast at least two profiles" % rel)

                # (5) the input is referenced IN PLACE, never duplicated into
                # the example dir: exactly one copy exists in the repository.
                source_rel = manifest["source"]
                self.assertFalse(os.path.isabs(source_rel))
                source_abs = os.path.join(HERE, source_rel)
                self.assertTrue(os.path.isfile(source_abs),
                                "%s: manifest source %s missing"
                                % (rel, source_rel))
                self.assertFalse(
                    os.path.abspath(source_abs).startswith(
                        os.path.abspath(d) + os.sep),
                    "%s: the input must live outside the example directory so "
                    "there is one copy of it, not two" % rel)
                copied = [n for n in os.listdir(d)
                          if n == os.path.basename(source_rel)]
                self.assertEqual(
                    copied, [],
                    "%s: %r is duplicated into the example directory — point "
                    "the manifest at the single vendored copy instead"
                    % (rel, copied))

                verdicts = {}
                for report_path, input_rel, profile in outputs:
                    self.assertEqual(input_rel, source_rel)
                    self.assertTrue(
                        os.path.isfile(report_path),
                        "%s (run gen_examples.py)"
                        % os.path.relpath(report_path, HERE))

                    # (2) committed == live engine output, byte-for-byte as
                    # the generator renders it (catches drift AND hand-edits).
                    live = live_report_json(source_rel, profile)
                    with open(report_path, encoding="utf-8") as fh:
                        committed_text = fh.read()
                    committed = json.loads(committed_text)
                    self.assertEqual(
                        committed, live,
                        "%s is STALE vs live engine output — run `python3 "
                        "gen_examples.py`" % os.path.relpath(report_path, HERE))
                    self.assertEqual(
                        committed_text, render(live),
                        "%s serialization differs from gen_examples output — "
                        "run `python3 gen_examples.py`"
                        % os.path.relpath(report_path, HERE))

                    # the report names the profile it was asked for, and the
                    # source path stays relative (never machine-specific).
                    self.assertEqual(committed["profile"], profile)
                    self.assertEqual(committed["source"], source_rel)
                    self.assertFalse(os.path.isabs(committed["source"]))

                    # (4) exit code matches the verdict.
                    proc = run_report(source_rel, profile)
                    self.assertEqual(
                        proc.returncode, 0 if committed["valid"] else 1,
                        "%s --profile %s: exit code contradicts valid=%r"
                        % (source_rel, profile, committed["valid"]))
                    if not committed["valid"]:
                        self.assertGreaterEqual(committed["fatal_count"], 1)
                    else:
                        self.assertEqual(committed["fatal_count"], 0)

                    verdicts[profile] = committed["valid"]

                # (3) the example still CONTRASTS: both answers occur.
                self.assertEqual(
                    set(verdicts.values()), {True, False},
                    "%s no longer contrasts — verdicts %r. The whole point of "
                    "this example kind is that one profile passes the bytes "
                    "the other rejects." % (rel, verdicts))


if __name__ == "__main__":
    unittest.main()
