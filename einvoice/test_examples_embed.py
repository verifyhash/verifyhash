#!/usr/bin/env python3
"""test_examples_embed.py — the in-process example runs, and its README block is real.

`examples/README.md` gained a section ("Example: `validate_in_process.py` — the
same invoice, no subprocess") that shows a Python `import einvoice` route past
the CLI walkthroughs, together with a literal output block. Nothing else in the
repo pins that block: `test_doc_refs_resolvable.py` and
`test_docs_example_output.py` both cover other documents (their DOCS tuples do
not list `examples/README.md`), and `test_examples.py` only asserts the README
file exists. Without this guard the shown output would rot the first time a rule
message, a severity, or the script's own formatting changed.

What this asserts:

  1. `examples/validate_in_process.py` runs from the `einvoice/` directory with
     NO arguments and exits 0 — it is a demonstration, not a gate, so exit 0 is
     the contract even though the first invoice it grades is invalid.
  2. The ```text block that `examples/README.md` shows under that script's
     ```console command equals that run's real stdout.

COMPARISON MODE: byte-exact. The block is a full literal transcript, not an
excerpt. (A line-subset mode is implemented for the case where a future edit
abridges the block with a `...` / `…` line, so abridging degrades the check
rather than silently disabling it — but the block as shipped is compared
character for character.)

The block is located structurally, not by copying it here: the test walks the
README's fenced blocks in order, finds the ```console block whose command names
`validate_in_process.py`, and takes the next fenced block as its claimed
output. So the test fails if EITHER the doc block or the script's real output
drifts — and it fails loudly if the section is deleted or renamed, rather than
passing vacuously.

Path-invariance is asserted too: the script is documented as runnable with
relative paths from `einvoice/`, so no output line may leak $HOME, the absolute
repo path, or the running username.

Plain python3: stdlib only, offline, no pytest.
"""

import getpass
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT_REL = os.path.join("examples", "validate_in_process.py")
SCRIPT = os.path.join(HERE, SCRIPT_REL)
README = os.path.join(HERE, "examples", "README.md")

#: Marks an abridged block. If a future edit shortens the shown transcript with
#: one of these on its own line, comparison degrades to "every shown line
#: present, in order" instead of silently passing.
ELLIPSES = ("...", "…")

_FENCE = re.compile(r"^```(\w*)\s*$")


def fenced_blocks(text):
    """Yield (language, body_lines) for every ``` fence in document order."""
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        opened = _FENCE.match(lines[i])
        if opened is None:
            i += 1
            continue
        lang = opened.group(1)
        body = []
        i += 1
        while i < len(lines) and not _FENCE.match(lines[i]):
            body.append(lines[i])
            i += 1
        i += 1  # step past the closing fence
        yield lang, body


def shown_block():
    """Return (command_lines, expected_lines) for the script's README block.

    Locates the ```console block whose command names the script, then returns
    the NEXT fenced block as the output that README claims the script prints.
    """
    with open(README, "r", encoding="utf-8") as fh:
        blocks = list(fenced_blocks(fh.read()))
    for index, (lang, body) in enumerate(blocks):
        if lang != "console":
            continue
        if not any("validate_in_process.py" in line for line in body):
            continue
        if index + 1 >= len(blocks):
            raise AssertionError(
                "examples/README.md shows the validate_in_process.py command "
                "but no output block follows it")
        return body, blocks[index + 1][1]
    raise AssertionError(
        "examples/README.md no longer shows a ```console block running "
        "%s — the in-process section was renamed or removed, so its output "
        "would go unchecked" % SCRIPT_REL)


def run_script():
    """Run the example exactly as README documents it: from einvoice/, no args."""
    return subprocess.run(
        [sys.executable, SCRIPT_REL],
        cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def strip_trailing_blanks(lines):
    while lines and lines[-1].strip() == "":
        lines.pop()
    return lines


class TestExamplesEmbed(unittest.TestCase):

    def test_script_exists_and_is_at_examples_root(self):
        self.assertTrue(
            os.path.isfile(SCRIPT),
            "%s is missing — the in-process example is the only Python entry "
            "point in examples/" % SCRIPT_REL)

    def test_script_runs_from_einvoice_dir_and_exits_zero(self):
        proc = run_script()
        self.assertEqual(
            proc.returncode, 0,
            "%s must exit 0 (it is a demonstration, not a gate); got %d\n"
            "stderr:\n%s" % (SCRIPT_REL, proc.returncode,
                             proc.stderr.decode("utf-8")))
        self.assertEqual(
            proc.stderr.decode("utf-8"), "",
            "%s wrote to stderr" % SCRIPT_REL)

    def test_script_reports_the_two_german_fatal_rules(self):
        """The point of profile="xrechnung": BR-DE-2 and BR-DE-15 must appear."""
        out = run_script().stdout.decode("utf-8")
        for rule_id in ("BR-DE-2", "BR-DE-15"):
            self.assertIn(
                rule_id, out,
                "%s no longer reports %s on 01-missing-fields/broken.xml — "
                "check it still passes profile=\"xrechnung\" explicitly "
                "(under the default en16931 profile that invoice is valid)"
                % (SCRIPT_REL, rule_id))

    def test_readme_command_is_the_documented_invocation(self):
        command_lines, _ = shown_block()
        commands = [line[1:].strip() for line in command_lines
                    if line.startswith("$")]
        self.assertIn(
            "%s %s" % ("python3", SCRIPT_REL), commands,
            "examples/README.md should show `python3 %s` (run from einvoice/, "
            "no arguments); it shows %r" % (SCRIPT_REL, commands))

    def test_readme_block_matches_the_real_run(self):
        _, expected = shown_block()
        proc = run_script()
        self.assertEqual(proc.returncode, 0, "script failed; see other test")
        actual = proc.stdout.decode("utf-8").split("\n")

        expected = strip_trailing_blanks(list(expected))
        actual = strip_trailing_blanks(list(actual))
        self.assertTrue(expected, "the README output block is empty")

        abridged = any(line.strip() in ELLIPSES for line in expected)
        drift = ("examples/README.md's shown output for %s no longer matches "
                 "what it prints. Re-run it and paste the real output — never "
                 "hand-edit the block to match, and never delete this test.\n"
                 "--- README claims ---\n%s\n--- actually printed ---\n%s"
                 % (SCRIPT_REL, "\n".join(expected), "\n".join(actual)))

        if not abridged:
            # BYTE-EXACT: the shipped block is a full literal transcript.
            self.assertEqual(expected, actual, drift)
        else:
            # LINE-SUBSET fallback for a block abridged with an ellipsis line.
            cursor = 0
            for line in expected:
                if line.strip() in ELLIPSES:
                    continue
                while cursor < len(actual) and actual[cursor] != line:
                    cursor += 1
                self.assertLess(
                    cursor, len(actual),
                    "abridged block line %r not found in order.\n%s"
                    % (line, drift))
                cursor += 1

    def test_output_leaks_no_absolute_paths(self):
        out = run_script().stdout.decode("utf-8")
        for needle in (HERE, os.path.expanduser("~")):
            self.assertNotIn(
                needle, out,
                "%s leaked an absolute path (%r) — the example is documented "
                "as running with relative paths from einvoice/" % (
                    SCRIPT_REL, needle))
        try:
            user = getpass.getuser()
        except Exception:               # pragma: no cover - no passwd entry
            user = ""
        if user:
            self.assertNotIn(user, out,
                             "%s leaked the running username" % SCRIPT_REL)


if __name__ == "__main__":
    unittest.main()
