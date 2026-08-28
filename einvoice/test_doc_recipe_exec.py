#!/usr/bin/env python3
"""test_doc_recipe_exec.py — EXECUTE the copy-paste CI recipe that
``EXIT-CODES.md`` hands a reader, and prove it does what the prose wrapped
around it promises.

THE CLASS OF DEFECT THIS CLOSES
-------------------------------
*A fenced command block that does not do what the prose around it promises.*
Not a false sentence — a true document whose runnable block lands somewhere
other than where the paragraph two lines below it says it lands. That is the
species: every claim in the section can be independently true while the two
lines a CI engineer actually pastes into a pipeline miss the guard the same
section sells them. It is invisible to prose-level checking because there is no
sentence to falsify; you have to run the block and compare the outcome to the
promise.

WHY NO EXISTING SUITE SAW IT
----------------------------
Three gates sit next to this one and each stops one step short:

* ``test_exit_codes.py::test_cli_capture_is_profile_checkable`` pins the
  BEHAVIOUR (capture records ``profile``; a cross-profile gate is refused with
  exit 2) — but it drives the engine with HAND-WRITTEN argv. It would stay green
  if the document's own capture line were edited into a spelling that never
  reaches that behaviour, because it never reads the document.
* ``test_doc_commands_from_wheel.py`` reads the fenced blocks of the CLI docs,
  but is STATIC and says so in its own header: "CLASSIFICATION (static
  inspection only — nothing is executed)" and "It is static. 'Resolves in the
  image' is not 'produces the documented …'". It proves the command would
  RESOLVE on a wheel-only install; it never runs it and never looks at what it
  writes.
* ``test_www_claims.py`` scans published surfaces for false SENTENCES — a
  negative phrase paired with a probe that shows the capability is real. A
  recipe that under-delivers contains no denial, so nothing there matches.

So: behaviour was pinned without the document, the document was parsed without
the behaviour, and the prose was audited without either. This test is the tie —
it takes the flags from the document (never hand-writes them), runs them, and
asserts the outcome the SAME section promises, including the exit code read out
of the section's own table row.

WHAT IT DOES *NOT* COVER — read this before trusting it
-------------------------------------------------------
Only the ``--baseline`` section of ``einvoice/EXIT-CODES.md``: two fenced
blocks, four documented outcomes. Everything else in that file, and every other
document, remains unexecuted. In particular ``QUICKSTART.md`` — 58,984 bytes and
41 fenced blocks on this tree — is the named next target: today it has the
static wheel-resolution gate above, plus ``test_quickstart.py``, which does run
its ``sh`` blocks but asserts a hand-picked set of outcomes (exit codes, that
the broken fixture names BR-DE-2, the ``--json`` key set) rather than checking
each block against the prose beside it. This test also proves nothing about the
PUBLISHED wheel:
it runs the tree. The section's "Honest limit" paragraph is the authority on
what 0.2.10-and-earlier does, and it is not exercised here.

HOW THE BLOCKS ARE LOCATED (A234)
---------------------------------
By SEARCH, never by line number: the ``## `` heading whose text contains
``--baseline``, then the fenced blocks inside that section, selected by the
flags their lines carry. If the document is re-ordered, re-flowed or grown, this
still finds the recipe; if the recipe is deleted or duplicated, the "exactly
one" assertions go red instead of silently checking nothing.

Fast, stdlib-only, offline, saxonche-free. Reuses ``fixtures/sb-pass-clean_cii``
``.xml`` — a fixture that carries pre-existing XRechnung fatals, which is
exactly the legacy-corpus situation the section is written for.
"""

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DOC = os.path.join(HERE, "EXIT-CODES.md")
FIXTURE = os.path.join(HERE, "fixtures", "sb-pass-clean_cii.xml")

#: The two profiles the CLI documents. Used only to pick "the OTHER one" than
#: the profile the document's own capture line names; both spellings are
#: asserted to be present in the section's exit-2 row, so a rename of either
#: cannot leave this test quietly comparing a profile to itself.
DOCUMENTED_PROFILES = ("en16931", "xrechnung")

#: Placeholders the document uses, mapped onto real paths at run time. We never
#: rewrite flags — only these operands.
INVOICE_PLACEHOLDER = "invoice.xml"
BASELINE_PLACEHOLDER = "baseline.json"


# --------------------------------------------------------------------------
# document parsing — search only, no line numbers
# --------------------------------------------------------------------------

def read_doc_lines():
    with open(DOC, encoding="utf-8") as fh:
        return fh.read().splitlines()


def baseline_section(lines):
    """Return (heading_count, section_lines) for the ``--baseline`` section.

    Located by searching the ``## `` headings for one naming ``--baseline``;
    the section runs to the next ``## `` heading (or EOF).
    """
    starts = [i for i, ln in enumerate(lines)
              if ln.startswith("## ") and "--baseline" in ln]
    if not starts:
        return 0, []
    start = starts[0]
    end = next((j for j in range(start + 1, len(lines))
                if lines[j].startswith("## ")), len(lines))
    return len(starts), lines[start:end]


def fenced_blocks(lines):
    """Every ``` ``` ```-fenced block in *lines*, as lists of content lines."""
    blocks, cur = [], None
    for ln in lines:
        if ln.startswith("```"):
            if cur is None:
                cur = []
            else:
                blocks.append(cur)
                cur = None
        elif cur is not None:
            cur.append(ln)
    return blocks


def console_recipe_blocks(section):
    """Blocks whose FIRST line carries ``--json`` and SECOND ``--baseline``."""
    out = []
    for b in fenced_blocks(section):
        body = [ln for ln in b if ln.strip()]
        if len(body) >= 2 and "--json" in body[0] and "--baseline" in body[1]:
            out.append(body)
    return out


def module_capture_blocks(section):
    """Blocks that spell the capture as ``python3 -m einvoice.report``."""
    out = []
    for b in fenced_blocks(section):
        body = [ln for ln in b if ln.strip()]
        if len(body) == 1 and "einvoice.report" in body[0] \
                and "--format json" in body[0]:
            out.append(body)
    return out


def mismatch_row(section):
    """The exit-code table row that promises the cross-profile refusal."""
    return [ln for ln in section
            if ln.startswith("|") and "was captured under profile" in ln]


def documented_code(row):
    """The exit code a table row promises, read out of its first cell."""
    first = row.split("|")[1].strip()
    m = re.fullmatch(r"`(\d+)`", first)
    assert m, "table row's code cell is not a plain `<n>`: %r" % (first,)
    return int(m.group(1))


# --------------------------------------------------------------------------
# turning a documented line into a runnable argv
# --------------------------------------------------------------------------

def parse_command(line, invoice, baseline):
    """Split a documented command line into (argv, redirect_path).

    Comments (`# once`, `# in CI`) are dropped by shlex. The console script
    ``einvoice`` and the interpreter ``python3`` are translated to the running
    interpreter — the SAME translation test_exit_codes.py's SubprocessSpotCheck
    uses — so no wheel install is needed. Flags are taken verbatim from the
    document; only the two path placeholders are substituted.
    """
    tokens = shlex.split(line, comments=True)
    argv, redirect, i = [], None, 0
    while i < len(tokens):
        if tokens[i] == ">":
            assert i + 1 < len(tokens), "dangling redirect in %r" % (line,)
            redirect = tokens[i + 1]
            i += 2
            continue
        argv.append(tokens[i])
        i += 1
    subs = {INVOICE_PLACEHOLDER: invoice, BASELINE_PLACEHOLDER: baseline}
    argv = [subs.get(a, a) for a in argv]
    if redirect is not None:
        redirect = subs.get(redirect, redirect)
    assert argv, "empty command in %r" % (line,)
    if argv[0] == "einvoice":
        argv = [sys.executable, "-m", "einvoice"] + argv[1:]
    elif argv[0] == "python3":
        argv = [sys.executable] + argv[1:]
    else:
        raise AssertionError("unrecognised program %r in %r" % (argv[0], line))
    return argv, redirect


def named_profile(argv):
    for i, a in enumerate(argv):
        if a == "--profile" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--profile="):
            return a.split("=", 1)[1]
    return None


def with_profile(argv, profile):
    out = list(argv)
    for i, a in enumerate(out):
        if a == "--profile" and i + 1 < len(out):
            out[i + 1] = profile
            return out
        if a.startswith("--profile="):
            out[i] = "--profile=" + profile
            return out
    raise AssertionError("no --profile to substitute in %r" % (argv,))


def run(argv, redirect=None):
    proc = subprocess.run(argv, cwd=HERE, capture_output=True, text=True)
    if redirect is not None:
        with open(redirect, "w", encoding="utf-8") as fh:
            fh.write(proc.stdout)
    return proc


def other_profile(profile):
    others = [p for p in DOCUMENTED_PROFILES if p != profile]
    assert len(others) == 1, "cannot pick the other profile for %r" % (profile,)
    return others[0]


# --------------------------------------------------------------------------


class DocRecipeShape(unittest.TestCase):
    """The blocks this test executes are findable, and findable UNIQUELY."""

    def setUp(self):
        self.lines = read_doc_lines()
        self.n_headings, self.section = baseline_section(self.lines)

    def test_exactly_one_baseline_section(self):
        self.assertEqual(self.n_headings, 1,
                         "expected exactly one '## ' heading naming --baseline")
        self.assertTrue(self.section)

    def test_exactly_one_console_recipe_block(self):
        blocks = console_recipe_blocks(self.section)
        self.assertEqual(len(blocks), 1,
                         "expected exactly one fenced block whose first line "
                         "carries --json and second --baseline; got %d"
                         % len(blocks))
        self.assertEqual(len(blocks[0]), 2, blocks[0])

    def test_exactly_one_module_capture_block(self):
        blocks = module_capture_blocks(self.section)
        self.assertEqual(len(blocks), 1,
                         "expected exactly one fenced `python3 -m "
                         "einvoice.report --format json` block; got %d"
                         % len(blocks))

    def test_exit_two_row_is_readable_and_names_both_profiles(self):
        rows = mismatch_row(self.section)
        self.assertEqual(len(rows), 1,
                         "expected exactly one table row promising the "
                         "cross-profile refusal")
        # The promised code is READ, not hardcoded, and is reused by the
        # execution tests below.
        self.assertEqual(documented_code(rows[0]), 2)
        for p in DOCUMENTED_PROFILES:
            self.assertIn(p, rows[0],
                          "the exit-2 row no longer names profile %r" % (p,))


class ConsoleScriptRecipeExecutes(unittest.TestCase):
    """HALF A — run the two lines the document actually ships, unedited."""

    def setUp(self):
        lines = read_doc_lines()
        _, self.section = baseline_section(lines)
        blocks = console_recipe_blocks(self.section)
        self.assertEqual(len(blocks), 1, "recipe block not uniquely locatable")
        self.capture_line, self.gate_line = blocks[0]
        rows = mismatch_row(self.section)
        self.assertEqual(len(rows), 1)
        self.promised_code = documented_code(rows[0])
        self.promised_row = rows[0]

    def test_recipe_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = os.path.join(tmp, "baseline.json")

            # ---- A1: the document's OWN capture line writes a checkable
            # baseline, and the profile it records is the profile the line
            # itself names.
            cap_argv, redirect = parse_command(
                self.capture_line, FIXTURE, baseline)
            self.assertEqual(redirect, baseline,
                             "capture line no longer redirects to the "
                             "baseline placeholder")
            cap = run(cap_argv, redirect)
            # The fixture carries pre-existing XRechnung fatals — exactly the
            # legacy corpus the section is written for — so the capture may
            # exit 1. What matters is the artefact it wrote.
            self.assertIn(cap.returncode, (0, 1), cap.stderr)
            with open(baseline, encoding="utf-8") as fh:
                doc = json.load(fh)
            self.assertIsInstance(doc, dict)
            self.assertIn("profile", doc,
                          "the documented capture line wrote a baseline with "
                          "no top-level 'profile' key, so the cross-profile "
                          "guard the same section sells is OFF for anyone who "
                          "pastes this recipe. Keys: %s"
                          % sorted(doc))
            captured_under = named_profile(cap_argv)
            self.assertIn(captured_under, DOCUMENTED_PROFILES)
            self.assertEqual(doc["profile"], captured_under,
                             "baseline records a profile other than the one "
                             "the document's capture line names")

            # ---- A2: the SECOND documented line, unchanged, passes on an
            # unchanged invoice — and says nothing. Silence must not mean
            # 'not checked': A3 proves the same line refuses a mismatch.
            gate_argv, gate_redirect = parse_command(
                self.gate_line, FIXTURE, baseline)
            self.assertIsNone(gate_redirect,
                              "the CI line is not supposed to redirect")
            same = run(gate_argv)
            self.assertEqual(same.returncode, 0, same.stderr)
            notes = [ln for ln in same.stderr.splitlines()
                     if ln.startswith("note:")]
            self.assertEqual(notes, [],
                             "the gate degraded to note-and-continue instead "
                             "of really reading the baseline's profile: %r"
                             % (same.stderr,))
            diff = json.loads(same.stdout)
            self.assertEqual(diff.get("baseline_profile"), captured_under,
                             "diff document does not echo the baseline "
                             "profile, so it was not actually read")

            # ---- A3: change --profile, as a CI engineer eventually does, and
            # the build must STOP. The expected code is read from the
            # section's own exit-2 table row (self.promised_code), not chosen
            # here.
            gates_with = other_profile(captured_under)
            cross = run(with_profile(gate_argv, gates_with))
            self.assertEqual(cross.returncode, self.promised_code,
                             "documented row promises exit %d; got %d. stderr=%r"
                             % (self.promised_code, cross.returncode,
                                cross.stderr))
            self.assertEqual(cross.stdout, "",
                             "stdout must stay completely empty so no "
                             "half-written diff can reach a parser; got %r"
                             % (cross.stdout,))
            first = cross.stderr.splitlines()[0]
            self.assertTrue(first.startswith("error: baseline"), first)
            self.assertIn(captured_under, first)
            self.assertIn(gates_with, first)
            # The row's own wording, reached for real.
            self.assertIn("was captured under profile", cross.stderr)


class ModuleCaptureRecipeExecutes(unittest.TestCase):
    """HALF B — the section's own second recipe, the one its prose offers as
    'the module spelling … still works and records the same profile'."""

    def setUp(self):
        lines = read_doc_lines()
        _, self.section = baseline_section(lines)
        mod = module_capture_blocks(self.section)
        self.assertEqual(len(mod), 1, "module capture block not unique")
        self.capture_line = mod[0][0]
        con = console_recipe_blocks(self.section)
        self.assertEqual(len(con), 1)
        self.gate_line = con[0][1]
        rows = mismatch_row(self.section)
        self.assertEqual(len(rows), 1)
        self.promised_code = documented_code(rows[0])

    def test_module_capture_is_gated_the_same_way(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = os.path.join(tmp, "baseline.json")
            cap_argv, redirect = parse_command(
                self.capture_line, FIXTURE, baseline)
            self.assertEqual(redirect, baseline)
            cap = run(cap_argv, redirect)
            self.assertIn(cap.returncode, (0, 1), cap.stderr)
            with open(baseline, encoding="utf-8") as fh:
                doc = json.load(fh)
            self.assertIn("profile", doc,
                          "the module capture recorded no 'profile'; keys: %s"
                          % sorted(doc))
            captured_under = named_profile(cap_argv)
            self.assertIn(captured_under, DOCUMENTED_PROFILES)
            self.assertEqual(doc["profile"], captured_under)

            gate_argv, _ = parse_command(self.gate_line, FIXTURE, baseline)
            same = run(with_profile(gate_argv, captured_under))
            self.assertEqual(same.returncode, 0, same.stderr)
            self.assertEqual(
                [ln for ln in same.stderr.splitlines()
                 if ln.startswith("note:")], [], same.stderr)

            gates_with = other_profile(captured_under)
            cross = run(with_profile(gate_argv, gates_with))
            self.assertEqual(cross.returncode, self.promised_code, cross.stderr)
            self.assertEqual(cross.stdout, "")
            first = cross.stderr.splitlines()[0]
            self.assertTrue(first.startswith("error: baseline"), first)
            self.assertIn(captured_under, first)
            self.assertIn(gates_with, first)


if __name__ == "__main__":
    unittest.main()
