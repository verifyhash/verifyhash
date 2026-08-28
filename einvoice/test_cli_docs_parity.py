#!/usr/bin/env python3
"""test_cli_docs_parity.py — CLI ↔ docs command/flag/exit-code parity guard
(T-VHDOCV.1).

MEASURE-FIRST result (why this file is new, not a duplicate). The adjacent
CLI/doc guards each pin a *slice*, and none pins the full three-legged
command/flag/exit-code surface against what the docs advertise:

  * test_cli.py            — ergonomics (--version/--quiet/--json/stdin) in
                             isolation; it never cross-checks the doc files.
  * test_exit_codes.py     — drives exit codes 0/1/2/3 (and pins the 130/143
                             *constants*), but does NOT enumerate every CLI
                             flag/subcommand nor assert each is documented, and
                             does not check for phantom (doc-only) flags.
  * test_stranger_journey.py — walks the documented QUICKSTART/report path and
                             checks EXIT-CODES.md constants equal the CLI
                             constants; it does not assert that *every* accepted
                             subcommand + flag (e.g. `receipt --verify`,
                             `--show-config`, `--fail-on`, `info`) appears in a
                             doc, nor that every doc-advertised runnable token is
                             actually accepted by the parser.
  * test_install_command_drift.py — pins the `pip install` package name and
                             German command byte-parity only.

So the specific gap this closes: there was NO test asserting the CLI's real
command/flag surface (as parsed from `einvoice/cli.py`'s USAGE constant and its
dispatch string literals) matches what README.md / QUICKSTART.md / EXIT-CODES.md
/ RECEIPT-VERIFICATION.md advertise — including the newly landed
`receipt --verify` (EPIC-VHRVFY) and the receipt/schema docs (EPIC-VHSCHEMA2).

The surface is DERIVED from the real module, never hand-listed:
  * accepted flags come from parsing `einvoice.cli.USAGE` AND are cross-checked
    against the flag string literals in the dispatch source, so a stale USAGE
    or a new dispatch branch is caught;
  * accepted subcommands come from parsing `einvoice.cli.USAGE`;
  * returnable exit codes come from the `EXIT_*` constants the source actually
    `return`s.

Three legs, exactly as the task specifies:
  (a) every accepted subcommand + flag (incl. `receipt --verify`) is documented
      in at least one of the four doc files;
  (b) every flag/subcommand token the docs advertise as a *runnable* einvoice
      command (extracted from fenced code blocks, excluding the separate
      `python3 -m einvoice.report` entry point) is actually accepted by the CLI
      — driven through `main()`, asserting it is not rejected as an unknown
      positional / usage error;
  (c) every exit code enumerated in EXIT-CODES.md is one the CLI source can
      actually return, and the ordinary 0/1/2/3 codes are driven live.

Fast, stdlib-only, offline. Adds no product behaviour and changes no validation.
Run: python3 test_cli_docs_parity.py
"""

import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import einvoice.cli as cli  # noqa: E402
from einvoice.cli import (  # noqa: E402
    main,
    EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_PARSE,
    EXIT_PIPE, EXIT_INT, EXIT_TERM,
)

# The four user-facing docs that make up the CLI's documented surface.
DOC_FILES = ("README.md", "QUICKSTART.md", "EXIT-CODES.md",
             "RECEIPT-VERIFICATION.md")

# Committed fixtures reused verbatim from test_cli.py / test_exit_codes.py — no
# new corpus data is introduced here.
PASS_FIXTURE = os.path.join(HERE, "corpus", "vendored", "valid",
                            "cen-bis3-positive_ubl.xml")
FAIL_FIXTURE = os.path.join(HERE, "fixtures",
                            "creditnote-invalid-typecode_ubl.xml")
MALFORMED_XML = b"<Invoice><never-closed>"

# The valued flags of THIS CLI (they consume the next argv token when given in
# space form). Derived below from the dispatch source too; listed here only to
# drive the recognized-ness probe, and asserted equal to the source in
# test_valued_flags_match_source.
_VALUED_FLAGS = ("--profile", "--lang", "--fail-on")


# --------------------------------------------------------------------------- #
# In-process driver (identical shape to test_cli._Capture).
# --------------------------------------------------------------------------- #
class _Capture:
    def __init__(self, argv):
        self.argv = argv
        self.rc = None
        self.out = ""
        self.err = ""

    def __enter__(self):
        self._out, self._err = sys.stdout, sys.stderr
        sys.stdout = io.StringIO()
        sys.stderr = io.StringIO()
        self.rc = main(self.argv)
        self.out = sys.stdout.getvalue()
        self.err = sys.stderr.getvalue()
        return self

    def __exit__(self, *exc):
        sys.stdout, sys.stderr = self._out, self._err
        return False


def drive(argv):
    """Drive the real CLI entry point on ``argv``; return (rc, stdout, stderr)."""
    with _Capture(argv) as cap:
        return cap.rc, cap.out, cap.err


# --------------------------------------------------------------------------- #
# Surface derivation — parse the REAL cli.py, never a hand-kept parallel list.
# --------------------------------------------------------------------------- #
def _norm_token(tok):
    """Strip shell/markdown wrappers ([], <>, quotes, backticks) from a token."""
    return tok.strip("[](){}<>`\"'")


def usage_surface():
    """Parse ``einvoice.cli.USAGE`` into (subcommands, flags).

    Each USAGE line has the shape ``einvoice <sub-or-global-flag> ...``: the
    token right after ``einvoice`` is a subcommand when it is a bare word, or a
    global flag when it starts with ``--``; every ``--`` token on the line is a
    flag (``=value`` suffix and surrounding brackets stripped).
    """
    subs, flags = set(), set()
    for line in cli.USAGE.splitlines():
        toks = line.split()
        if "einvoice" not in toks:
            continue
        idx = toks.index("einvoice")
        # Token immediately after the program name.
        if idx + 1 < len(toks):
            head = _norm_token(toks[idx + 1])
            if head and not head.startswith("--") and re.match(
                    r"^[a-z][a-z-]*$", head):
                subs.add(head)
        for tok in toks:
            n = _norm_token(tok)
            if n.startswith("--"):
                flags.add(n.split("=", 1)[0])
    return subs, flags


def dispatch_flags_from_source():
    """Every ``--flag`` string LITERAL in the cli.py dispatch source.

    Matches only a ``--`` that immediately follows an opening double quote — i.e.
    a genuine parser literal like ``"--profile"`` / ``"--fail-on="`` — so RST
    docstring text (```` ``--json`` ````) and the bracketed USAGE placeholders
    (``[--json]``) are not counted.
    """
    src = _cli_source()
    return {m for m in re.findall(r'"(--[a-z][a-z-]+)', src)}


def _cli_source():
    with open(cli.__file__, encoding="utf-8") as fh:
        return fh.read()


def returnable_exit_codes():
    """The set of exit-code VALUES the cli.py source actually ``return``s,
    resolved from the ``EXIT_*`` constant names to their imported values."""
    src = _cli_source()
    names = set(re.findall(r"return\s+(EXIT_[A-Z]+)", src))
    const = {
        "EXIT_OK": EXIT_OK, "EXIT_FAIL": EXIT_FAIL, "EXIT_USAGE": EXIT_USAGE,
        "EXIT_PARSE": EXIT_PARSE, "EXIT_PIPE": EXIT_PIPE, "EXIT_INT": EXIT_INT,
        "EXIT_TERM": EXIT_TERM,
    }
    return {const[n] for n in names if n in const}


# --------------------------------------------------------------------------- #
# Doc parsing.
# --------------------------------------------------------------------------- #
def doc_text(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as fh:
        return fh.read()


def combined_docs():
    return "\n".join(doc_text(n) for n in DOC_FILES)


def fenced_lines(text):
    """Content lines inside ``` fenced code blocks (fence markers dropped)."""
    out, in_fence = [], False
    for raw in text.splitlines():
        if raw.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            out.append(raw)
    return out


# Entry points for the einvoice CLI proper, ANCHORED at the start of a
# (prompt-stripped) command line. Anchoring excludes a Python ``from einvoice
# import ...`` embed line and any mid-line mention. Deliberately excludes
# ``python3 -m einvoice.report`` (a SEPARATE entry point with its own flags such
# as --format/--pretty/--recurse): after ``einvoice`` must come whitespace, so
# ``einvoice.report`` / ``einvoice.py`` never match the module/console forms.
_ENTRY_RE = re.compile(
    r"(?:python3\s+-m\s+einvoice(?=\s)"
    r"|python3\s+einvoice\.py(?=\s)"
    r"|einvoice(?=\s))")
_PROMPT_RE = re.compile(r"^\s*\$\s*")

_SHELL_SEP = ("#", "|", ";", ">", "&&", "&")


def advertised_surface():
    """(subcommands, flags) the docs advertise as RUNNABLE einvoice commands.

    Only fenced code blocks are considered (a runnable command is a full command
    line, not an inline mention). For each line that invokes the einvoice CLI
    (not ``einvoice.report``), the argument tail is tokenised: the first bare
    word is the subcommand, every ``--`` token is a flag; the value of a
    space-form valued flag (``--profile xrechnung``) is skipped so it is not
    misread as a subcommand.
    """
    subs, flags = set(), set()
    for name in DOC_FILES:
        for line in fenced_lines(doc_text(name)):
            stripped = _PROMPT_RE.sub("", line)
            m = _ENTRY_RE.match(stripped)
            if not m:
                continue
            tail = stripped[m.end():]
            for sep in _SHELL_SEP:
                tail = tail.split(sep, 1)[0]
            prev_valued = False
            sub_found = False
            for tok in tail.split():
                n = _norm_token(tok)
                if not n:
                    continue
                if n.startswith("--"):
                    flag = n.split("=", 1)[0]
                    flags.add(flag)
                    prev_valued = (flag in _VALUED_FLAGS and "=" not in n)
                    continue
                if prev_valued:
                    prev_valued = False
                    continue
                prev_valued = False
                if not sub_found and re.match(r"^[a-z][a-z-]*$", n):
                    subs.add(n)
                    sub_found = True
    return subs, flags


# --------------------------------------------------------------------------- #
# Recognized-ness probes (leg b) — drive the real parser.
# --------------------------------------------------------------------------- #
def flag_is_recognized(flag):
    """True iff the CLI parser RECOGNIZES ``flag`` (consumes it) rather than
    leaving it as an unknown positional.

    Probe harness: ``einvoice info <flag>``. ``info`` accepts only global flags
    (all stripped before dispatch) and rejects ANY leftover positional with
    ``error: info takes no arguments``. So:
      * a recognized boolean/global flag is stripped -> ``info`` runs -> exit 0;
      * a recognized valued flag given bare (``--profile``) hits its own
        ``error: --profile needs a value`` -> also proves recognition;
      * a phantom flag survives into ``info`` -> ``takes no arguments`` -> NOT
        recognized.
    """
    rc, _out, err = drive(["info", flag])
    if "takes no arguments" in err:
        return False
    return rc == EXIT_OK or "needs a value" in err


def subcommand_is_accepted(sub):
    """True iff ``sub`` is a real subcommand the dispatcher branches on.

    Probe: ``einvoice <sub> <pass-fixture>``. A real subcommand either runs
    (exit 0: validate / validate-batch / receipt on a passing invoice) or emits
    its OWN actionable ``error:`` line (``info`` rejects the extra arg). An
    unknown subcommand falls through to the top-level dispatch, which — since
    T-VHUX.1 (990b508) — names it with ``error: unknown subcommand ...`` (it
    used to write only the bare ``usage:`` banner, which is what this probe's
    original ``"error:" in err`` fallback keyed on; that heuristic stopped
    discriminating the day the dispatcher's message became actionable, so the
    negative discriminator is checked first — same pattern as
    ``flag_is_recognized`` above).
    """
    rc, _out, err = drive([sub, PASS_FIXTURE])
    if "unknown subcommand" in err:
        return False
    return rc == EXIT_OK or "error:" in err


# --------------------------------------------------------------------------- #
# Preconditions.
# --------------------------------------------------------------------------- #
class Fixtures(unittest.TestCase):
    def test_fixtures_and_docs_present(self):
        self.assertTrue(os.path.isfile(PASS_FIXTURE), PASS_FIXTURE)
        self.assertTrue(os.path.isfile(FAIL_FIXTURE), FAIL_FIXTURE)
        for name in DOC_FILES:
            self.assertTrue(os.path.isfile(os.path.join(HERE, name)), name)


class SurfaceDerivation(unittest.TestCase):
    """The derived surface is non-empty and comes from the real module."""

    def test_usage_surface_nonempty(self):
        subs, flags = usage_surface()
        # The four documented subcommands and the global flags must all be
        # discoverable from USAGE (sanity that the parse is not vacuous).
        self.assertEqual(subs, {"validate", "validate-batch", "receipt", "info"},
                         "USAGE subcommand parse drifted: %r" % subs)
        for f in ("--json", "--quiet", "--profile", "--lang", "--fail-on",
                  "--verify", "--show-config", "--version"):
            self.assertIn(f, flags, "USAGE is missing flag %s" % f)

    def test_usage_flags_match_dispatch_source(self):
        # The authoritative surface is USAGE AND the dispatch logic; pin them
        # together so a new dispatch branch or a stale USAGE line is caught.
        _subs, usage_flags = usage_surface()
        self.assertEqual(
            usage_flags, dispatch_flags_from_source(),
            "cli.USAGE flags disagree with the parser's dispatch string "
            "literals (one of them drifted)")

    def test_valued_flags_match_source(self):
        # The space-form valued flags used by the leg-(b) probe are exactly the
        # ones the source parses with a following value token.
        src = _cli_source()
        parsed_valued = set()
        for f in ("--profile", "--lang", "--fail-on"):
            if ('a == "%s"' % f) in src and ('"%s="' % f) in src:
                parsed_valued.add(f)
        self.assertEqual(parsed_valued, set(_VALUED_FLAGS),
                         "valued-flag set drifted from cli.py: %r" % parsed_valued)


# --------------------------------------------------------------------------- #
# Leg (a): every accepted subcommand + flag is documented somewhere.
# --------------------------------------------------------------------------- #
class LegADocumented(unittest.TestCase):
    def test_every_accepted_flag_is_documented(self):
        docs = combined_docs()
        _subs, flags = usage_surface()
        self.assertTrue(flags)
        for flag in sorted(flags):
            self.assertIn(
                flag, docs,
                "accepted CLI flag %s is not documented in any of %s"
                % (flag, ", ".join(DOC_FILES)))

    def test_every_accepted_subcommand_is_documented(self):
        docs = combined_docs()
        subs, _flags = usage_surface()
        self.assertTrue(subs)
        for sub in sorted(subs):
            self.assertRegex(
                docs, r"\b%s\b" % re.escape(sub),
                "accepted subcommand %r is not documented" % sub)

    def test_receipt_verify_pair_is_documented(self):
        # The newly landed compound command must be documented as such (not just
        # `receipt` and `--verify` separately).
        docs = combined_docs()
        self.assertIn(
            "receipt --verify", docs,
            "the `receipt --verify` command is not documented in any doc file")
        # And it must be a real accepted combination: receipt + --verify.
        subs, flags = usage_surface()
        self.assertIn("receipt", subs)
        self.assertIn("--verify", flags)


# --------------------------------------------------------------------------- #
# Leg (b): every doc-advertised runnable token is accepted (no phantom).
# --------------------------------------------------------------------------- #
class LegBNoPhantom(unittest.TestCase):
    def test_advertised_flags_are_accepted(self):
        subs, flags = advertised_surface()
        self.assertTrue(flags, "no runnable einvoice flags found in fenced docs")
        _usub, real_flags = usage_surface()
        for flag in sorted(flags):
            with self.subTest(flag=flag):
                # Driven through the real parser (not just set membership).
                self.assertTrue(
                    flag_is_recognized(flag),
                    "doc-advertised flag %s is a PHANTOM — the CLI rejects it "
                    "as unknown" % flag)
                # And it is genuinely part of the parser's surface.
                self.assertIn(
                    flag, real_flags,
                    "doc-advertised flag %s is not in the CLI's accepted flag "
                    "surface" % flag)

    def test_advertised_subcommands_are_accepted(self):
        subs, _flags = advertised_surface()
        self.assertTrue(subs, "no runnable einvoice subcommands in fenced docs")
        real_subs, _rf = usage_surface()
        for sub in sorted(subs):
            with self.subTest(sub=sub):
                self.assertTrue(
                    subcommand_is_accepted(sub),
                    "doc-advertised subcommand %r is a PHANTOM — the CLI does "
                    "not accept it" % sub)
                self.assertIn(
                    sub, real_subs,
                    "doc-advertised subcommand %r is not in the CLI surface"
                    % sub)

    def test_a_fake_flag_is_detected_as_phantom(self):
        # Non-vacuity: the phantom detector genuinely rejects an unknown flag,
        # so a green run of the two tests above means something.
        self.assertFalse(flag_is_recognized("--definitely-not-a-flag"))

    def test_a_fake_subcommand_is_detected_as_phantom(self):
        self.assertFalse(subcommand_is_accepted("frobnicate"))


# --------------------------------------------------------------------------- #
# Leg (c): every exit code in EXIT-CODES.md is reachable by a tested path.
# --------------------------------------------------------------------------- #
def documented_exit_codes():
    """Integers from the main EXIT-CODES.md code table (rows ``| `N` | ...``)."""
    text = doc_text("EXIT-CODES.md")
    return {int(n) for n in re.findall(r"^\|\s*`(\d+)`\s*\|", text, re.M)}


class LegCExitCodes(unittest.TestCase):
    def test_documented_codes_are_returnable_by_the_cli(self):
        doc_codes = documented_exit_codes()
        # The table documents at minimum the full 0/1/2/3 + signal/pipe family.
        self.assertTrue({0, 1, 2, 3, 141, 130, 143} <= doc_codes,
                        "EXIT-CODES.md table lost a documented code: %r"
                        % doc_codes)
        reachable = returnable_exit_codes()
        for code in sorted(doc_codes):
            self.assertIn(
                code, reachable,
                "EXIT-CODES.md documents exit code %d but nothing in cli.py "
                "returns it" % code)

    def test_ordinary_codes_are_driven_live(self):
        # 0 / 1 / 2 / 3 are cheap to reach in-process — prove each concretely.
        rc0, _o, _e = drive(["validate", PASS_FIXTURE])
        self.assertEqual(rc0, EXIT_OK)

        rc1, _o, _e = drive(["validate", FAIL_FIXTURE])
        self.assertEqual(rc1, EXIT_FAIL)

        rc2, _o, err2 = drive(["validate", "does-not-exist.xml"])
        self.assertEqual(rc2, EXIT_USAGE)
        self.assertIn("error:", err2)

        fd, tmp = tempfile.mkstemp(suffix=".xml")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(MALFORMED_XML)
            rc3, _o, _e = drive(["validate", tmp])
            self.assertEqual(rc3, EXIT_PARSE)
        finally:
            os.unlink(tmp)

    def test_signal_and_pipe_codes_are_distinct_constants(self):
        # 141/130/143 are exercised end-to-end by test_pipe_discipline.py /
        # test_interrupt.py; here confirm they are the returnable constants the
        # doc rows enumerate, distinct from the ordinary codes.
        self.assertEqual((EXIT_PIPE, EXIT_INT, EXIT_TERM), (141, 130, 143))
        self.assertEqual(len({EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_PARSE,
                              EXIT_PIPE, EXIT_INT, EXIT_TERM}), 7)

    def test_every_producible_code_is_a_documented_table_row(self):
        """T-VHDOCV.5 reverse direction. The leg-(c) test above proves
        documented ⊆ producible, and its minimum-set check pins today's seven
        literal codes — but nothing yet bound the DERIVED producible set to
        the table: a newly minted-and-returned ``EXIT_NEW`` constant would
        ship undocumented without tripping anything. This closes that: every
        ``return EXIT_*`` site in cli.py is resolved to its value via the live
        module (so an unresolvable name errors loudly rather than being
        silently dropped, unlike returnable_exit_codes()'s fixed dict) and
        each value must be a row in the EXIT-CODES.md main code table."""
        src = _cli_source()
        names = set(re.findall(r"return\s+(EXIT_[A-Z_]+)", src))
        # Non-vacuity anchor: all seven known constants are still returned
        # directly (a refactor to sys.exit()-style would blind this guard —
        # fail loudly instead of silently shrinking the producible set).
        self.assertTrue(
            {"EXIT_OK", "EXIT_FAIL", "EXIT_USAGE", "EXIT_PARSE",
             "EXIT_PIPE", "EXIT_INT", "EXIT_TERM"} <= names,
            "cli.py no longer returns a known EXIT_* constant directly — "
            "update this guard's derivation alongside the refactor: %r"
            % sorted(names))
        producible = {getattr(cli, n) for n in names}
        doc_rows = documented_exit_codes()
        for code in sorted(producible):
            self.assertIn(
                code, doc_rows,
                "cli.py can return exit code %d but the EXIT-CODES.md main "
                "table has no `%d` row — add the row (doc change only; "
                "never remove the return path to satisfy the doc)"
                % (code, code))


# --------------------------------------------------------------------------- #
# Leg (d): every fenced JSON *output* example in the docs has the key set the
# CLI really prints (T-VHRCPTJSON.1).
#
# Why this leg exists. Legs (a)-(c) pin the INPUT surface (subcommands, flags,
# exit codes); nothing pinned the OUTPUT surface. RECEIPT-VERIFICATION.md's
# `receipt --verify --json` example advertised a `content_sha256` key that
# `_run_receipt_verify` has never emitted (its object is display_path / match /
# path / recomputed / stored / verdict), so a CI engineer following the doc got
# `null` out of `jq -r .content_sha256` on the first run. test_receipt_verify.py
# asserts the emitted keys are *sorted* but never WHICH keys, and the two doc
# parity guards never parsed the fenced object at all — hence this leg parses
# the example and compares its key set against a live run of the real CLI.
# --------------------------------------------------------------------------- #
def fenced_json_output_examples(text):
    """Fenced ``$ einvoice …`` command lines paired with their JSON output.

    Returns a list of ``(command_line, raw_json_line, parsed_object)`` for every
    line inside a fenced block that parses as a JSON *object*, tagged with the
    most recent ``$``-prompted command line in the same block. Schematic
    examples that use ``…``/``...`` placeholders as structure (rather than as
    string values) do not parse and are skipped — only literal, copy-pasteable
    output is checked here.
    """
    out, in_fence, last_cmd = [], False, None
    for raw in text.splitlines():
        if raw.lstrip().startswith("```"):
            in_fence = not in_fence
            last_cmd = None
            continue
        if not in_fence:
            continue
        line = raw.strip()
        if line.startswith("$"):
            last_cmd = line.lstrip("$ ").strip()
            continue
        if not (line.startswith("{") and line.endswith("}")):
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            out.append((last_cmd, line, obj))
    return out


def live_receipt_verify_json_keys():
    """Key set the REAL CLI emits for ``receipt --verify --json`` on a freshly
    built receipt. Derived by driving the CLI in-process twice (build, then
    verify) over the committed pass fixture — no new corpus data, and no
    hand-listed expectation."""
    rc, built, err = drive(["receipt", PASS_FIXTURE])
    assert rc == EXIT_OK, "building the receipt fixture failed: %r" % err
    tmpdir = tempfile.mkdtemp()
    try:
        path = os.path.join(tmpdir, "receipt.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(built)
        rc, out, err = drive(["receipt", "--verify", "--json", path])
        assert rc == EXIT_OK, "verifying a fresh receipt failed: %r" % err
        obj = json.loads(out.strip())
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return obj


class LegDJsonOutputShape(unittest.TestCase):
    # Commands whose fenced JSON output this leg knows how to check live.
    CHECKED = {"einvoice receipt --verify --json receipt.json":
               live_receipt_verify_json_keys}

    def _receipt_verify_examples(self):
        return [(cmd, raw, obj) for (cmd, raw, obj)
                in fenced_json_output_examples(
                    doc_text("RECEIPT-VERIFICATION.md"))
                if cmd and "receipt --verify --json" in cmd]

    def test_the_example_is_present_and_parses(self):
        """Non-vacuity anchor: if the example ever stops being a literal JSON
        object (or is deleted), this leg must fail loudly rather than pass by
        finding nothing to check."""
        found = self._receipt_verify_examples()
        self.assertEqual(
            len(found), 1,
            "expected exactly ONE literal `receipt --verify --json` output "
            "example in RECEIPT-VERIFICATION.md, found %d" % len(found))

    def test_documented_keys_equal_the_live_cli_keys(self):
        (_cmd, raw, documented), = self._receipt_verify_examples()
        live = live_receipt_verify_json_keys()
        self.assertEqual(
            sorted(documented), sorted(live),
            "RECEIPT-VERIFICATION.md's `receipt --verify --json` example "
            "advertises keys %r but the CLI really prints %r — fix the DOC to "
            "match the program (never change the program to make the doc "
            "true). Documented line: %s"
            % (sorted(documented), sorted(live), raw))
        # The documented verdict/match pair must be the one a VERIFIED run
        # really produces, not just the right key names.
        self.assertEqual(documented["verdict"], live["verdict"])
        self.assertIs(documented["match"], live["match"])

    def test_a_phantom_key_would_be_detected(self):
        """Non-vacuity: the comparison genuinely rejects an extra key. This is
        the historical defect (`content_sha256` in the doc, never in the
        output) reproduced against the same comparator."""
        live = live_receipt_verify_json_keys()
        doctored = dict(live)
        doctored["content_sha256"] = "…"
        self.assertNotEqual(sorted(doctored), sorted(live))
        # ...and a dropped key is caught too.
        short = dict(live)
        short.pop("display_path")
        self.assertNotEqual(sorted(short), sorted(live))

    def test_every_literal_json_output_example_is_checked(self):
        """Closes the class rather than the line: any doc file that pastes a
        literal (fully parseable) JSON output object under an `$ einvoice`
        command must be covered by a live comparison above. A new unchecked
        example fails here until it is registered."""
        unchecked = []
        for name in DOC_FILES:
            for cmd, raw, _obj in fenced_json_output_examples(doc_text(name)):
                if cmd is None:
                    continue
                if cmd not in self.CHECKED:
                    unchecked.append("%s: `%s` -> %s" % (name, cmd, raw[:80]))
        self.assertEqual(
            unchecked, [],
            "these fenced JSON output examples are not compared against the "
            "live CLI — add a live check to LegDJsonOutputShape.CHECKED "
            "instead of trusting the prose: %s" % unchecked)


# --------------------------------------------------------------------------- #
# Leg (e): the PROSE claims about this command's input surface are driven too
# (T-VHRCPTJSON.1, second class).
#
# Why this leg exists. Leg (d) pins the fenced JSON *object*, but the sentence
# next to it is just as load-bearing and was just as unchecked: an earlier pass
# at this very paragraph replaced a false key claim with a false *input* claim
# ("`-` for stdin"), and every gate stayed green because nothing drove `-`
# against the receipt subcommand. It does not work: `receipt --verify -` hits
# the generic path triage in cli._main and exits EXIT_USAGE with
# "no such file: -", because the stdin staging block is gated on
# `path == "-" and subcommand == "validate"`. So a CI engineer piping a receipt
# into the verifier — the exact scenario this document exists for — fails on the
# first run. This leg drives the real CLI for that claim and pins the document's
# wording to what the program actually says.
# --------------------------------------------------------------------------- #
def drive_with_stdin(argv, data):
    """Drive the real CLI with ``data`` (bytes) presented on stdin.

    cli._main reads stdin via ``sys.stdin.buffer.read()``; a TextIOWrapper over
    a BytesIO exposes exactly that, so the `-` path is exercised for real
    instead of being asserted about.
    """
    real_stdin = sys.stdin
    sys.stdin = io.TextIOWrapper(io.BytesIO(data))
    try:
        return drive(argv)
    finally:
        sys.stdin = real_stdin


def doc_paragraphs(name):
    """Blank-line-separated paragraphs of a doc file, whitespace collapsed."""
    return [" ".join(p.split())
            for p in doc_text(name).split("\n\n") if p.strip()]


def mentions_stdin(paragraph):
    """True when a paragraph makes a claim about the stdin / `-` input form."""
    return "stdin" in paragraph.lower()


class LegEReceiptStdinClaim(unittest.TestCase):
    DOC = "RECEIPT-VERIFICATION.md"

    def test_receipt_really_rejects_dash(self):
        """Live behaviour: `-` is NOT an input form for the receipt subcommand,
        with or without --verify / --json. This is the fact the document's
        prose is allowed to state."""
        receipt_bytes = drive(["receipt", PASS_FIXTURE])[1].encode("utf-8")
        for argv in (["receipt", "--verify", "--json", "-"],
                     ["receipt", "--verify", "-"],
                     ["receipt", "-"]):
            rc, _out, err = drive_with_stdin(argv, receipt_bytes)
            self.assertEqual(
                rc, EXIT_USAGE,
                "`einvoice %s` exited %d; if the receipt subcommand grew a "
                "stdin form, %s must be updated to document it"
                % (" ".join(argv), rc, self.DOC))
            self.assertIn("no such file: -", err)

    def test_validate_really_accepts_dash(self):
        """The other half of the documented carve-out: `-` works for validate.
        Without this, the doc's 'only validate reads -' would be unpinned."""
        with open(PASS_FIXTURE, "rb") as fh:
            xml = fh.read()
        rc, _out, err = drive_with_stdin(["validate", "-"], xml)
        self.assertEqual(rc, EXIT_OK, err)

    def test_doc_quotes_the_real_refusal(self):
        """The document names the exit code and the stderr text a reader will
        actually see. Both come from the program, not from prose: if either
        changes, this fails and the doc must be re-synced."""
        text = doc_text(self.DOC)
        rc, _out, err = drive_with_stdin(["receipt", "--verify", "-"], b"{}")
        self.assertEqual(rc, EXIT_USAGE)
        self.assertIn(
            err.strip().replace("error: ", ""), text,
            "%s should quote the real refusal text %r" % (self.DOC, err.strip()))
        self.assertIn("exits `%d`" % EXIT_USAGE, text,
                      "%s should name the real exit code for `receipt "
                      "--verify -` (%d)" % (self.DOC, EXIT_USAGE))

    def test_stdin_claims_carry_the_validate_carve_out(self):
        """Class-closing rule for the prose. This document is entirely about
        the `receipt` subcommand, which has no stdin form — so any paragraph
        that mentions stdin must also name `validate`, the one subcommand that
        does accept `-`. A bare "`-` for stdin" aside (the previous defect)
        fails here."""
        offenders = [p for p in doc_paragraphs(self.DOC)
                     if mentions_stdin(p) and "validate" not in p]
        self.assertEqual(
            offenders, [],
            "%s is a `receipt` document and `receipt` does not accept `-`; "
            "these paragraphs mention stdin without the `validate`-only "
            "carve-out: %r" % (self.DOC, offenders))

    def test_the_stdin_rule_is_not_vacuous(self):
        """Anchor 1: the document does discuss stdin, so the rule above has
        something to police (it cannot pass by finding nothing)."""
        self.assertTrue(
            any(mentions_stdin(p) for p in doc_paragraphs(self.DOC)),
            "%s no longer mentions stdin at all — either restore the "
            "`validate`-only note or delete this leg deliberately" % self.DOC)

    def test_the_stdin_rule_rejects_the_historical_defect(self):
        """Anchor 2: the exact paragraph shipped by the previous attempt is
        rejected by the comparator, proving the rule can fail."""
        bad = ("Those six keys are the whole object (`jq -e '.match'` is the "
               "pass/fail read): `path` is the file as given on the command "
               "line, `display_path` the label used in messages — `-` for "
               "stdin.")
        self.assertTrue(mentions_stdin(bad) and "validate" not in bad)


if __name__ == "__main__":
    unittest.main(verbosity=2)
