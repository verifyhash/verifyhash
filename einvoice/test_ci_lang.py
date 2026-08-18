#!/usr/bin/env python3
"""test_ci_lang.py — the ci/ recipes' OUTPUT-LANGUAGE claims are re-derived,
not restated (T-VHACTLANG.1).

The defect this closes is a disclosure hole, not a bug. `einvoice validate
--lang de` has shipped for months and the German landing page sells CI hardest,
yet before this task `grep -rn lang einvoice/ci/` returned ZERO hits across all
five recipe files: a German team reading the CI docs could only conclude the
tool has no German output. ci/README.md now has an "Output language" section
that says where German actually lives — and every factual claim in that section
is EXECUTED here rather than trusted.

What is re-derived (each check runs the real engine and compares to the file):

  1. LANGUAGE-NEUTRALITY. The section's central claim is that the machine
     formats are byte-identical in every language, which is *why* there is no
     language knob on the gate. This runs `einvoice validate --format json` and
     `--format junit` on the committed fixture twice — once plain, once with
     `--lang de` — and asserts byte equality. If the engine ever starts
     translating a machine format, this goes red and the README sentence is
     known to be false the same day.

  2. THE VERBATIM REFUSAL. `python3 -m einvoice.report` refuses `--lang` on
     document modes with a specific one-line error. That line is QUOTED in the
     README, so it is re-derived from the engine and required to appear in the
     file character for character — the quote cannot drift from the code.

  3. THE TRANSCRIPT. The German console command shown in the README is parsed
     out of the README's own ```sh block, executed, and every non-empty line of
     its stdout must appear in the README's ```text transcript block IN ORDER.
     Neither the command nor the expected output is hand-copied into this file.

  4. COVERAGE + SHAPE. All five files under ci/ must name `--lang de` (the hole
     that started this task), and both YAML recipes must still parse.

Deliberately NOT checked here: prose quality, wording or section ordering. This
file checks that the claims are TRUE, not that they are well phrased.

Offline and stdlib-only. PyYAML is used only when it happens to be installed,
as a bonus stricter parse; the structural YAML check below always runs and
needs nothing but the standard library.

---------------------------------------------------------------------------
GATE REACHABILITY — READ THIS BEFORE TRUSTING A GREEN RUN

This file is NOT reachable from any registered gate, in the same honest sense
as test_docs_example_output.py's note. The registered verifyhash python gates
are `python3 test_xrechnung.py`, `python3 test_packaging.py` and
`python3 conformance.py`; none of the three executes or even names this file,
and ci/README.md is not in test_docs_example_output.py's DOCS tuple either, so
no other doc guard covers it. The only gate string that runs this file today is
the per-task gate of T-VHACTLANG.1 (and of its follow-up T-VHACTLANG.2, which
threads `lang` through action/action.yml — the action/ half is deliberately not
in this file's scope).

Concretely: a run that touches no ci/ task will not notice if the engine stops
being language-neutral, and ci/README.md's "byte-identical in every language"
sentence can go stale on a fully green board. Wiring `python3 test_ci_lang.py`
into a registered gate closes that. Until someone does, "the language claims
are green" is something you have to RUN, never infer.
---------------------------------------------------------------------------
"""

import os
import re
import shlex
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CI_DIR = os.path.join(HERE, "ci")
README = os.path.join(CI_DIR, "README.md")

#: The five files the disclosure hole was measured across.
CI_FILES = (
    "README.md",
    "github-actions.yml",
    "gitlab-ci.yml",
    "validate-invoices.sh",
    "pre-commit-einvoice.sh",
)

YAML_RECIPES = ("github-actions.yml", "gitlab-ci.yml")

#: The committed fixture every claim is derived on (relative, as the docs
#: write it — so the transcript stays path-invariant).
FIXTURE = os.path.join("examples", "01-missing-fields", "broken.xml")

#: Machine formats the README calls language-neutral. Only the two the task
#: pins byte-for-byte are listed; the README says the other five behave the
#: same and this file does not claim to have checked them.
NEUTRAL_FORMATS = ("json", "junit")

FAILURES = []


def check(cond, msg):
    """Print + record. A failed check exits 1 IMMEDIATELY (repo convention for
    the plain-script tests: the first failure is the one worth reading)."""
    if cond:
        print("  ok: %s" % msg)
        return True
    print("  FAIL: %s" % msg)
    FAILURES.append(msg)
    print("\nFAIL: %s" % msg)
    sys.exit(1)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def run(argv, **kw):
    """Run a command from the package root, offline, capturing text output."""
    return subprocess.run(argv, cwd=HERE, capture_output=True, text=True,
                          timeout=180, **kw)


def run_console(*args):
    """`einvoice …` — the console script, driven as `python3 -m einvoice`
    (pyproject maps the `einvoice` entry point to einvoice.cli:main, so these
    are the same program; -m needs no installed script on PATH)."""
    return run([sys.executable, "-m", "einvoice", *args])


def run_report(*args):
    """`python3 -m einvoice.report …` — the entry point the recipes drive."""
    return run([sys.executable, "-m", "einvoice.report", *args])


# ---------------------------------------------------------------------------
# ```fence``` extraction — the commands and expected output come out of the
# README, never out of a literal in this file.
# ---------------------------------------------------------------------------

FENCE = re.compile(r"^```(\w*)\s*$")


def fenced_blocks(text):
    """Yield (info-string, [lines]) for every fenced block, in document order."""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = FENCE.match(lines[i])
        if not m:
            i += 1
            continue
        info = m.group(1)
        body = []
        i += 1
        while i < len(lines) and not FENCE.match(lines[i]):
            body.append(lines[i])
            i += 1
        i += 1                                  # skip the closing fence
        yield info, body


def readme_german_command(text):
    """The `einvoice validate … --lang de <fixture>` line the README tells a
    reader to run, parsed out of a ```sh block."""
    for info, body in fenced_blocks(text):
        if info != "sh":
            continue
        for line in body:
            line = line.strip()
            if (line.startswith("einvoice validate")
                    and "--lang de" in line
                    and line.endswith(FIXTURE)):
                return line
    return None


def readme_transcript(text):
    """The ```text block showing that command's output (the one that opens with
    the fixture's FAIL: line)."""
    want = "FAIL: %s" % FIXTURE
    for info, body in fenced_blocks(text):
        if info == "text" and body and body[0].strip() == want:
            return [ln for ln in body if ln.strip()]
    return None


def readme_refusal_quote(text):
    """The ```text block that quotes einvoice.report's --lang refusal."""
    for info, body in fenced_blocks(text):
        if info != "text":
            continue
        for line in body:
            if line.startswith("error: --lang applies only to --explain"):
                return line
    return None


# ---------------------------------------------------------------------------
# Structure-agnostic YAML sanity — stdlib only, no dependency.
#
# This does not build a document tree. It checks the two things a hand-edited
# YAML file actually breaks on: a TAB used for indentation (illegal in YAML
# indentation, and invisible in a diff), and an indent that matches no open
# level (the classic "pasted a step one space off" bug). Lines inside a block
# scalar (`|`, `|-`, `>`) are content, not structure, and are skipped.
# ---------------------------------------------------------------------------

BLOCK_SCALAR = re.compile(r":\s*[|>][-+0-9]*\s*(#.*)?$")


def yaml_structure_errors(path):
    errs = []
    lines = read(path).splitlines()
    stack = [0]                                  # open indentation levels
    scalar_indent = None                         # inside a block scalar?
    for n, raw in enumerate(lines, 1):
        if not raw.strip():
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        if scalar_indent is not None:
            if indent > scalar_indent:
                continue                         # block-scalar content
            scalar_indent = None
        if "\t" in raw[:indent]:
            errs.append("%s:%d tab character used for indentation" % (path, n))
            continue
        if raw.lstrip().startswith("#"):
            continue                             # comments float freely
        if indent > stack[-1]:
            stack.append(indent)
        else:
            while stack and indent < stack[-1]:
                stack.pop()
            if not stack or indent != stack[-1]:
                errs.append("%s:%d indent %d matches no open level %r"
                            % (path, n, indent, stack))
                stack.append(indent)
        if BLOCK_SCALAR.search(raw):
            scalar_indent = indent
    return errs


def yaml_top_level_keys(path):
    keys = []
    scalar_indent = None
    for raw in read(path).splitlines():
        if not raw.strip():
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        if scalar_indent is not None:
            if indent > scalar_indent:
                continue
            scalar_indent = None
        if raw.startswith((" ", "#", "\t")):
            if BLOCK_SCALAR.search(raw):
                scalar_indent = indent
            continue
        m = re.match(r'^([^\s:#][^:]*):', raw)
        if m:
            keys.append(m.group(1).strip().strip('"\''))
        if BLOCK_SCALAR.search(raw):
            scalar_indent = indent
    return keys


# ---------------------------------------------------------------------------


def main():
    readme = read(README)

    print("1. the machine formats really are language-neutral "
          "(the reason there is no language knob on the gate)")
    for fmt in NEUTRAL_FORMATS:
        en = run_console("validate", "--profile", "xrechnung",
                         "--format", fmt, FIXTURE)
        de = run_console("validate", "--profile", "xrechnung",
                         "--format", fmt, "--lang", "de", FIXTURE)
        check(en.stdout != "", "--format %s produced output" % fmt)
        check(en.returncode == de.returncode,
              "--format %s: exit code identical with and without --lang de "
              "(%d)" % (fmt, en.returncode))
        check(en.stdout == de.stdout,
              "--format %s: stdout BYTE-IDENTICAL with and without --lang de "
              "(%d bytes)" % (fmt, len(en.stdout.encode("utf-8"))))

    print("\n2. einvoice.report refuses --lang on a document mode, and "
          "ci/README.md quotes that refusal verbatim")
    proc = run_report("--profile", "xrechnung", "--format", "text",
                      "--lang", "de", FIXTURE)
    check(proc.returncode != 0,
          "report --format text --lang de exits non-zero (%d)"
          % proc.returncode)
    first = (proc.stderr.splitlines() or [""])[0]
    check(first.startswith("error: --lang applies only to --explain"),
          "first stderr line is the --lang refusal: %r" % first)
    check(first in readme,
          "ci/README.md contains that refusal line VERBATIM")
    quoted = readme_refusal_quote(readme)
    check(quoted is not None,
          "ci/README.md quotes the refusal inside a ```text block")
    check(quoted == first,
          "the quoted block matches the engine character for character")

    print("\n3. the README's German command really produces the README's "
          "transcript")
    cmd = readme_german_command(readme)
    check(cmd is not None,
          "ci/README.md shows an `einvoice validate … --lang de %s` command"
          % FIXTURE)
    argv = shlex.split(cmd)
    check(argv[0] == "einvoice", "the shown command is the console script")
    check("--profile" in argv and "xrechnung" in argv,
          "the shown command names --profile xrechnung")
    proc = run_console(*argv[1:])
    check(proc.returncode == 1,
          "the shown command exits 1 on the broken fixture (got %d)"
          % proc.returncode)
    live = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    check(bool(live), "the shown command printed a summary")
    shown = readme_transcript(readme)
    check(shown is not None,
          "ci/README.md shows a ```text transcript opening with 'FAIL: %s'"
          % FIXTURE)
    # Every live line appears in the shown block, IN ORDER.
    pos = 0
    for ln in live:
        try:
            pos = shown.index(ln, pos) + 1
        except ValueError:
            check(False,
                  "README transcript is missing (or misorders) the live line "
                  "%r" % ln)
    check(True, "all %d live output lines appear in the README transcript, "
                "in order" % len(live))
    # The German is really there — not an English block under a German heading.
    check(any("muss übermittelt werden" in ln for ln in live),
          "the live German output carries the official KoSIT German wording")
    check(any(ln.strip().startswith("[fatal] BR-DE-15:") for ln in live),
          "the live output carries the `also violated:` BR-DE-15 line")
    check(any("BR-DE-TMP-32" in ln for ln in live),
          "the live output carries the BR-DE-TMP-32 line")

    print("\n4. the disclosure hole is closed: every ci/ file names the route")
    for name in CI_FILES:
        path = os.path.join(CI_DIR, name)
        check(os.path.isfile(path), "ci/%s exists" % name)
        check("--lang de" in read(path), "ci/%s mentions `--lang de`" % name)
    present = sorted(os.listdir(CI_DIR))
    check(set(CI_FILES) <= set(present),
          "the five checked files are the ci/ recipe set (dir holds %r)"
          % (present,))

    print("\n5. the shell scripts document the route WITHOUT inventing a knob")
    for name in ("validate-invoices.sh", "pre-commit-einvoice.sh"):
        body = read(os.path.join(CI_DIR, name))
        check("EINVOICE_LANG" not in body,
              "ci/%s adds no EINVOICE_LANG env knob" % name)
        head = body.split("\nset -u", 1)[0]
        check("--lang de" in head,
              "ci/%s names the route in its header comment block" % name)
        check("Output language" in head,
              "ci/%s header has an `Output language` note" % name)
    check("EINVOICE_LANG" not in readme,
          "ci/README.md invents no EINVOICE_LANG knob either")

    print("\n6. both YAML recipes still parse, and each carries an explicitly "
          "non-gating German step")
    for name in YAML_RECIPES:
        path = os.path.join(CI_DIR, name)
        errs = yaml_structure_errors(path)
        check(not errs, "ci/%s: indentation is structurally sound%s"
                        % (name, ("" if not errs else " — %r" % errs)))
        keys = yaml_top_level_keys(path)
        check(bool(keys), "ci/%s: has top-level mapping keys %r" % (name, keys))
        # Bonus strictness only when PyYAML happens to be installed. Never
        # required: this test must pass on a bare stdlib interpreter.
        try:
            import yaml                                   # noqa: F401
        except ImportError:
            print("  note: PyYAML absent — structural check only for ci/%s"
                  % name)
        else:
            doc = yaml.safe_load(read(path))
            check(isinstance(doc, dict),
                  "ci/%s: PyYAML parses it to a mapping" % name)

    gha = read(os.path.join(CI_DIR, "github-actions.yml"))
    check("continue-on-error: true" in gha,
          "ci/github-actions.yml marks the German step continue-on-error")
    check(re.search(r"continue-on-error: true\n(.*\n)*?\s*run: \|",
                    gha) is not None,
          "…and that step is the one that runs the German summary")
    check("optional" in gha.lower() and "German" in gha,
          "ci/github-actions.yml calls the step optional and German")

    gl = read(os.path.join(CI_DIR, "gitlab-ci.yml"))
    check("allow_failure: true" in gl,
          "ci/gitlab-ci.yml marks the German job allow_failure")
    check("invoice-conformance-de-summary" in yaml_top_level_keys(
              os.path.join(CI_DIR, "gitlab-ci.yml")),
          "…as a real top-level job, not a comment")
    check("optional" in gl.lower() and "German" in gl,
          "ci/gitlab-ci.yml calls the job optional and German")

    print("\n7. the README states the honest limits")
    for needle, what in (
            ("offending element:", "frame label `offending element:`"),
            ("also violated:", "frame label `also violated:`"),
            ("Syntax-binding warnings:", "frame label `Syntax-binding warnings:`"),
            ("KoSIT", "the KoSIT provenance of the BR-DE-* German"),
            ("--explain", "the --explain --lang de route"),
            ("--format html", "the --format html --lang de route"),
    ):
        check(needle in readme, "ci/README.md names %s" % what)

    print("\nPASS: every output-language claim in ci/ was re-derived from the "
          "engine (%d formats byte-compared, %d live transcript lines pinned, "
          "%d files carry the route)"
          % (len(NEUTRAL_FORMATS), len(live), len(CI_FILES)))


if __name__ == "__main__":
    main()
