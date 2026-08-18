#!/usr/bin/env python3
"""test_report_usage_exit.py — a mistyped command must answer with a TYPO
error, never with an invoice-rejected verdict (T-VHEXIT.1).

WHY THIS FILE EXISTS — MEASURED, NOT HYPOTHETICAL.
This wheel ships two command lines, and the CI documentation teaches the SECOND
one: ``python3 -m einvoice.report`` is the form in REPORT-FORMATS.md,
REPORT-SCHEMA.md and all three ``ci/`` recipes. Until 2026-08-12 that entry
point answered EVERY refusal with exit ``1`` — the code EXIT-CODES.md reserves
for "at least one implemented FATAL rule failed" — and the branch that catches
an unrecognised flag printed a bare usage banner with **no ``error:`` line at
all**. Measured on the vendored third-party Mustangproject container
``corpus/pdf/thirdparty/EN16931_1_Teilrechnung.pdf``, which is COMPLETELY CLEAN
under ``en16931``:

    invocation              console script        module (before)
    (control)               0                     0
    --fail-on warning       0                     1   <- FALSE FAILURE
    --fail-on info          2 + helpful error     1   <- FALSE FAILURE
    --totally-bogus         2                     1   <- FALSE FAILURE
    --quiet                 0                     1   <- FALSE FAILURE

An ERP team that carried its console-script flags across to the documented
module form got a RED BUILD whose exit code asserted their invoice had been
rejected. The invoice was fine. They would have debugged the invoice — and CI
is precisely where nobody reads the prose on stderr, so nothing would have
corrected them.

WHAT IS PINNED HERE, in three legs:

  (a) AGREEMENT — for an invocation BOTH entry points refuse, the two exit
      codes must be equal, and equal to ``EXIT_USAGE`` (2). Same bad argv, same
      answer, whichever command the reader copied.
  (b) DECLARED DIVERGENCE — ``--quiet``/``--json``/``--fail-on <valid level>``
      are console-script flags that this module deliberately does NOT accept
      (``cli.ENTRY_POINT_CAPABILITIES``). That refusal is DESIGN and this file
      does not widen it: what is pinned is that the refusal is spelt as a USAGE
      error with a reason, never as ``EXIT_FAIL``. The two surfaces are allowed
      to differ here; they are not allowed to differ by dressing a typo up as a
      verdict.
  (c) THE VALID SIDE IS UNMOVED — the control run is still 0 on both, and the
      SAME container under ``--profile xrechnung`` (a real fatal verdict, the
      BR-DE-* layer) is still 1 on both.

PUBLISHING LAW 15 — ``--profile`` IS PINNED IN EVERY SINGLE ROW, including the
clean ones, and that is not decoration. The two entry points have deliberately
different profile DEFAULTS (console script ``en16931``, this module
``xrechnung`` — row "profile" of ``cli.ENTRY_POINT_CAPABILITIES``), and this
container legitimately FAILS under ``xrechnung``. An earlier pass at this same
matrix omitted the flag; every module cell then read ``1``, which looks like a
far larger bug than exists and would have encoded that confound forever. Any
row added below MUST carry a profile.

Standard library only, offline, no network, saxonche-free. Each row is a real
subprocess, so what is measured is the process exit code a CI runner sees —
never an in-process return value.
Run: python3 test_report_usage_exit.py
"""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import einvoice.cli as cli                                       # noqa: E402
from einvoice.report import (                                    # noqa: E402
    EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_PARSE, CLI_ONLY_FLAGS, REPORT_FLAGS)

#: The vendored third-party Mustangproject container. Chosen on purpose: it is
#: NOT one of our own fixtures, and it is completely clean under ``en16931``, so
#: a non-zero code on it can only come from the invocation.
PDF = os.path.join(HERE, "corpus", "pdf", "thirdparty",
                   "EN16931_1_Teilrechnung.pdf")

#: A path that cannot exist. Never created, never written.
GHOST = os.path.join(HERE, "zz-fictional-no-such-invoice-EXIT.xml")

CLEAN_PROFILE = "en16931"     # this container passes here
FATAL_PROFILE = "xrechnung"   # ... and legitimately fails here (BR-DE-* layer)


def run_module(extra, profile=CLEAN_PROFILE, path=PDF):
    """``python3 -m einvoice.report <path> --profile <p> [extra…]``."""
    argv = [sys.executable, "-m", "einvoice.report", path,
            "--profile", profile] + list(extra)
    proc = subprocess.run(argv, cwd=HERE, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=300)
    return proc.returncode, proc.stdout, proc.stderr


def run_console(extra, profile=CLEAN_PROFILE, path=PDF):
    """``python3 -m einvoice validate <path> --profile <p> [extra…]``."""
    argv = [sys.executable, "-m", "einvoice", "validate", path,
            "--profile", profile] + list(extra)
    proc = subprocess.run(argv, cwd=HERE, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=300)
    return proc.returncode, proc.stdout, proc.stderr


class Preconditions(unittest.TestCase):
    """If these fail, every row below is measuring the wrong thing."""

    def test_the_container_is_vendored_and_present(self):
        self.assertTrue(os.path.isfile(PDF), PDF)

    def test_the_ghost_path_really_does_not_exist(self):
        self.assertFalse(os.path.exists(GHOST), GHOST)

    def test_exit_usage_is_two_and_in_lock_step_with_the_console_script(self):
        """Acceptance criterion 1: the constant exists, is 2, and is the SAME
        number the console script has always used — a second, drifting usage
        code would be worse than none."""
        self.assertEqual(EXIT_USAGE, 2)
        self.assertEqual(EXIT_USAGE, cli.EXIT_USAGE)
        self.assertEqual((EXIT_OK, EXIT_FAIL, EXIT_PARSE), (0, 1, 3))
        self.assertEqual(len({EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_PARSE}), 4)


class BothEntryPointsAgreeOnABadInvocation(unittest.TestCase):
    """Leg (a). Same bad argv on both commands -> same code, and that code is
    the usage code. This is the whole point: a reader who copied the wrong one
    of two documented commands must not get a different story."""

    #: (label, extra argv, profile). Every row pins --profile (LAW 15).
    ROWS = (
        ("unknown flag", ["--totally-bogus"], CLEAN_PROFILE),
        ("unknown flag, joined form", ["--totally-bogus=7"], CLEAN_PROFILE),
        ("misspelt --fail-on value", ["--fail-on", "info"], CLEAN_PROFILE),
        ("unknown --format value", ["--format", "yaml"], CLEAN_PROFILE),
        ("--format with no value", ["--format"], CLEAN_PROFILE),
    )

    def test_rows_agree_and_land_on_the_usage_code(self):
        for label, extra, profile in self.ROWS:
            with self.subTest(row=label):
                rc_m, out_m, err_m = run_module(extra, profile)
                rc_c, _out_c, err_c = run_console(extra, profile)
                self.assertEqual(
                    rc_m, rc_c,
                    "%s: the two entry points disagree — module=%r "
                    "console=%r\nmodule stderr: %s" % (label, rc_m, rc_c, err_m))
                self.assertEqual(rc_m, EXIT_USAGE, "%s: %s" % (label, err_m))
                # It must never be spelt as a verdict. This is the defect.
                self.assertNotEqual(rc_m, EXIT_FAIL, label)
                # And it must SAY something: stdout empty, one error: line.
                self.assertEqual(out_m, "", "%s: stdout not empty" % label)
                self.assertTrue(err_m.startswith("error: "),
                                "%s: module stderr does not open with an "
                                "error: line: %r" % (label, err_m[:200]))
                self.assertTrue(err_c.startswith("error: "),
                                "%s: console stderr: %r" % (label, err_c[:200]))
                self.assertNotIn("Traceback", err_m)

    def test_a_bad_profile_agrees(self):
        """An unknown ``--profile`` value is named outright by EXIT-CODES.md's
        code-`2` row, so both surfaces owe the same number and the same set."""
        rc_m, _out, err_m = run_module([], profile="bogusprof")
        rc_c, _out_c, err_c = run_console([], profile="bogusprof")
        self.assertEqual(rc_m, EXIT_USAGE, err_m)
        self.assertEqual(rc_c, EXIT_USAGE, err_c)
        for err in (err_m, err_c):
            self.assertIn("bogusprof", err)
            self.assertIn("en16931, xrechnung", err)

    def test_a_nonexistent_input_agrees(self):
        """"a named input file that does not exist on disk" — EXIT-CODES.md's
        code-`2` row, verbatim, and the reason this row moved off 1."""
        rc_m, out_m, err_m = run_module([], path=GHOST)
        rc_c, _out_c, err_c = run_console([], path=GHOST)
        self.assertEqual(rc_m, EXIT_USAGE, err_m)
        self.assertEqual(rc_c, EXIT_USAGE, err_c)
        self.assertEqual(out_m, "")
        self.assertIn("no such file", err_m)
        self.assertIn(GHOST, err_m)


class TheFailOnErrorNamesTheAcceptedValues(unittest.TestCase):
    """The error line copies the shipped voice instead of inventing one: name
    the offender AND the accepted set, exactly as ``cli`` does for a bad
    ``--fail-on`` (``choose from fatal, warning, information``) and as the
    config loader does for an unknown ``.einvoice.toml`` key."""

    def test_module_lists_the_severity_vocabulary(self):
        rc, _out, err = run_module(["--fail-on", "info"])
        self.assertEqual(rc, EXIT_USAGE, err)
        self.assertIn("--fail-on", err)
        self.assertIn("fatal, warning, information", err)

    def test_console_script_still_says_it_its_own_way(self):
        """Pinned so the fix above cannot drift the CLI's long-standing line."""
        rc, _out, err = run_console(["--fail-on", "info"])
        self.assertEqual(rc, EXIT_USAGE, err)
        self.assertIn(
            "error: unknown --fail-on value 'info' "
            "(choose from fatal, warning, information)", err)

    def test_an_unknown_flag_is_told_what_this_surface_takes(self):
        rc, _out, err = run_module(["--totally-bogus"])
        self.assertEqual(rc, EXIT_USAGE, err)
        self.assertIn("error: unexpected argument '--totally-bogus'", err)
        for flag in REPORT_FLAGS:
            self.assertIn("--" + flag, err,
                          "the refusal does not name --%s, which this entry "
                          "point does accept" % flag)


class ConsoleOnlyFlagsAreRefusedAsUsageNotAsAVerdict(unittest.TestCase):
    """Leg (b) — THE DECLARED DIVERGENCE, NOT WIDENED.

    ``--quiet`` / ``--json`` / ``--fail-on <level>`` are console-script flags;
    ``cli.ENTRY_POINT_CAPABILITIES`` says so and says WHY, and this module's own
    help says so. Nothing here makes the module accept them — the refusal is
    right. What was wrong was the CODE: refusing with ``1`` told a CI runner the
    invoice had failed. These rows therefore assert a DIFFERENCE between the two
    surfaces (the console script accepts the flag and returns its real verdict)
    plus a fixed shape for the module's refusal.
    """

    ROWS = (
        ("--quiet", ["--quiet"], EXIT_OK),
        ("--json", ["--json"], EXIT_OK),
        ("--fail-on with a VALID level", ["--fail-on", "warning"], EXIT_OK),
    )

    def test_module_refuses_with_usage_console_script_validates(self):
        for label, extra, console_rc in self.ROWS:
            with self.subTest(row=label):
                rc_c, _out_c, _err_c = run_console(extra)
                self.assertEqual(
                    rc_c, console_rc,
                    "%s: the console script's own behaviour moved — this row "
                    "only means something while the flag really is valid "
                    "there" % label)
                rc_m, out_m, err_m = run_module(extra)
                self.assertEqual(rc_m, EXIT_USAGE, "%s: %s" % (label, err_m))
                self.assertNotEqual(
                    rc_m, EXIT_FAIL,
                    "%s: the module answered a REFUSED flag with the "
                    "fatal-violation code on a conformant invoice" % label)
                self.assertEqual(out_m, "")
                self.assertTrue(err_m.startswith("error: "), err_m[:200])
                # The refusal points somewhere instead of only saying no.
                self.assertIn("einvoice", err_m)

    def test_the_reasoned_lang_refusal_keeps_its_wording(self):
        """The one refusal whose SENTENCE is pinned elsewhere
        (test_lang.py, test_entry_point_matrix.py). Only its code moved."""
        rc, out, err = run_module(["--lang", "de", "--format", "html"])
        self.assertEqual(rc, EXIT_USAGE, err)
        self.assertIn("--lang applies only to --explain", err)
        self.assertIn("machine-facing and language-neutral", err)
        self.assertEqual(out, "")


class BothEntryPointsAgreeOnAnUnusableBaseline(unittest.TestCase):
    """Leg (d), added by T-VHGATE2.1 (2026-08-18). The LAST place in the product
    where "2 is the setup error, 1 is the verdict" did not hold.

    Measured before the fix, from this directory:

        python3 -m einvoice.report --baseline /nonexistent/b.json \\
            examples/01-missing-fields/broken.xml      -> rc=1, stdout 0 bytes
        python3 einvoice.py validate --baseline /nonexistent/b.json \\
            examples/01-missing-fields/broken.xml      -> rc=2

    A German ERP team wiring the regression gate into CI exactly as the compare
    page teaches, whose baseline path typos or whose stored artifact goes stale,
    got a RED BUILD asserting the invoice had been REJECTED — by a run that
    loaded no baseline, validated nothing against it and wrote no diff document.

    The rows are driven through BOTH entry points and the two exit codes are
    compared TO EACH OTHER, never to a hard-coded module number: this file's
    whole reason to exist is that a divergence between the two surfaces is the
    defect shape, and pinning only "the module returns 2" would let the console
    script drift away unnoticed. The shared value is then checked to be the
    usage code, and explicitly NOT the verdict code.
    """

    #: One temp dir for the whole class: capturing a real baseline means
    #: validating the vendored container, so it is done ONCE, not per row.
    #: Nothing is written into the repo or into /tmp by hand (tempfile only) —
    #: the same idiom as test_exit_codes.py's ``_baseline_from`` helper.
    _tmp = None

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = cls._tmp.name

        # (1) a path that is never created.
        cls.missing = os.path.join(tmp, "never-written-baseline.json")

        # (2) valid UTF-8, not valid JSON.
        cls.not_json = os.path.join(tmp, "not-json-baseline.json")
        with open(cls.not_json, "w", encoding="utf-8") as fh:
            fh.write("this is a build log, not a report {\n")

        # (3) a REAL report captured under the OTHER profile. Not hand-written:
        #     it is whatever the shipped --format json emitter produces, so the
        #     row cannot pass on a fixture the engine would reject for a
        #     different reason.
        cls.other_profile = os.path.join(tmp, "captured-under-xrechnung.json")
        rc, out, err = run_module(["--format", "json"], profile=FATAL_PROFILE)
        assert '"profile"' in out, (
            "fixture drift: the report emitter no longer declares a profile, "
            "so the mismatch row would test nothing\n%s%s" % (out[:400], err))
        assert '"xrechnung"' in out, out[:400]
        with open(cls.other_profile, "w", encoding="utf-8") as fh:
            fh.write(out)
        assert rc == EXIT_FAIL, rc      # container really does fail xrechnung

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _rows(self):
        return (
            ("baseline path does not exist", self.missing,
             "cannot read baseline"),
            ("baseline is not valid JSON", self.not_json,
             "is not valid JSON"),
            ("baseline declares a different profile", self.other_profile,
             "was captured under profile"),
        )

    def test_the_two_entry_points_return_the_SAME_code_on_every_refusal(self):
        for label, base, fragment in self._rows():
            with self.subTest(row=label):
                rc_m, out_m, err_m = run_module(["--baseline", base])
                rc_c, out_c, err_c = run_console(["--baseline", base])
                # THE assertion: the two surfaces, compared to each other.
                self.assertEqual(
                    rc_m, rc_c,
                    "%s: the two entry points disagree — module=%r "
                    "console=%r\nmodule stderr: %s\nconsole stderr: %s"
                    % (label, rc_m, rc_c, err_m, err_c))
                # ... and the number they agree on is the setup error.
                self.assertEqual(rc_m, EXIT_USAGE, "%s: %s" % (label, err_m))
                self.assertNotEqual(
                    rc_m, EXIT_FAIL,
                    "%s: an unusable baseline was spelt as a REJECTED invoice, "
                    "on a run that validated nothing against it" % label)
                # No half-written document may reach a parser on either side.
                self.assertEqual(out_m, "", "%s: module stdout not empty" % label)
                self.assertEqual(out_c, "", "%s: console stdout not empty" % label)
                # It must say WHY, in the engine's own words, with no traceback.
                self.assertTrue(err_m.startswith("error: "),
                                "%s: %r" % (label, err_m[:200]))
                self.assertIn(fragment, err_m, "%s: %r" % (label, err_m[:300]))
                self.assertIn(fragment, err_c, "%s: %r" % (label, err_c[:300]))
                self.assertNotIn("Traceback", err_m)
                self.assertNotIn("Traceback", err_c)

    def test_a_USABLE_baseline_still_produces_a_verdict_on_both(self):
        """The control for the row above: without it, refusing every baseline
        outright would turn this class green and the feature off."""
        base = os.path.join(self._tmp.name, "captured-under-en16931.json")
        rc, out, err = run_module(["--format", "json"])
        self.assertEqual(rc, EXIT_OK, err)
        with open(base, "w", encoding="utf-8") as fh:
            fh.write(out)
        rc_m, out_m, err_m = run_module(["--baseline", base])
        rc_c, out_c, err_c = run_console(["--baseline", base])
        self.assertEqual(rc_m, rc_c, "module=%r console=%r" % (rc_m, rc_c))
        self.assertEqual(rc_m, EXIT_OK, err_m)
        self.assertIn("einvoice-conformance-diff/v1", out_m, err_m)
        self.assertIn("einvoice-conformance-diff/v1", out_c, err_c)


class TheValidSideIsUnmoved(unittest.TestCase):
    """Leg (c). Without these the fix could quietly turn a real verdict into a
    usage error and every row above would still be green."""

    def test_control_run_passes_on_both(self):
        rc_m, out_m, err_m = run_module([])
        self.assertEqual(rc_m, EXIT_OK, err_m)
        self.assertTrue(out_m.strip(), "the report document went missing")
        rc_c, _out_c, err_c = run_console([])
        self.assertEqual(rc_c, EXIT_OK, err_c)

    def test_a_real_fatal_verdict_is_still_one_on_both(self):
        """The SAME container under xrechnung: the BR-DE-* layer really does
        fail it. This is the row that would catch an over-eager reclassifier."""
        rc_m, out_m, err_m = run_module([], profile=FATAL_PROFILE)
        self.assertEqual(rc_m, EXIT_FAIL, err_m)
        self.assertTrue(out_m.strip())
        rc_c, _out_c, err_c = run_console([], profile=FATAL_PROFILE)
        self.assertEqual(rc_c, EXIT_FAIL, err_c)

    def test_explain_and_format_json_still_exit_zero(self):
        for extra in (["--format", "json"], ["--format", "junit"],
                      ["--pretty"]):
            with self.subTest(extra=extra):
                rc, out, err = run_module(extra)
                self.assertEqual(rc, EXIT_OK, err)
                self.assertTrue(out.strip())
        proc = subprocess.run(
            [sys.executable, "-m", "einvoice.report", "--explain", "BR-DE-1",
             "--lang", "de"], cwd=HERE, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=300)
        self.assertEqual(proc.returncode, EXIT_OK, proc.stderr)
        self.assertTrue(proc.stdout.strip())

    def test_not_well_formed_input_is_still_the_parse_code(self):
        broken = os.path.join(HERE, "zz-fictional-usage-exit-broken.xml")
        with open(broken, "w", encoding="utf-8") as fh:
            fh.write("<Invoice><never-closed>")
        self.addCleanup(os.remove, broken)
        rc, out, _err = run_module([], path=broken)
        self.assertEqual(rc, EXIT_PARSE, out)


class TheRefusalTableCannotDrift(unittest.TestCase):
    """``report.CLI_ONLY_FLAGS`` exists only to make a refusal point somewhere.
    It is a second copy of a fact ``cli.ENTRY_POINT_CAPABILITIES`` already owns,
    so it is checked against it rather than trusted."""

    def test_every_entry_is_really_console_script_only(self):
        for name in CLI_ONLY_FLAGS:
            with self.subTest(flag=name):
                row = cli.ENTRY_POINT_CAPABILITIES.get(name)
                self.assertIsNotNone(
                    row, "%s has no ENTRY_POINT_CAPABILITIES row" % name)
                self.assertEqual(
                    tuple(row["accepted_by"]), ("einvoice",),
                    "%s is not console-script-only, so report.py must not "
                    "tell a user to go there for it" % name)

    def test_no_report_flag_is_listed_as_console_only(self):
        self.assertEqual(set(REPORT_FLAGS) & set(CLI_ONLY_FLAGS), set())

    def test_report_flags_are_what_the_matrix_says_this_surface_takes(self):
        declared = {name for name, row in cli.ENTRY_POINT_CAPABILITIES.items()
                    if "einvoice.report" in row["accepted_by"]}
        self.assertEqual(
            set(REPORT_FLAGS), declared,
            "report.REPORT_FLAGS drifted from ENTRY_POINT_CAPABILITIES — the "
            "refusal would advertise a flag this surface does not take")


if __name__ == "__main__":
    unittest.main(verbosity=2)
