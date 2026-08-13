#!/usr/bin/env python3
"""test_default_profile_isolation.py — keep the CLI's DEFAULT profile a
one-line decision instead of a property of a dozen unrelated harnesses.

Two kinds of test invoke this CLI, and conflating them is what made the
default profile un-moveable:

  * PROFILE_EXPLICIT_HARNESSES grade FIXTURES. Their subject is "does this
    invoice get the right verdict under rule book X" — the rule book is part
    of the question, so they must SAY it on the argv. When they instead
    inherit whatever the console script defaults to, every one of them
    silently re-grades itself the day the default moves; a measurement on
    2026-08-13 flipped only ``cli.py``'s ``resolve(profile_flag, "profile",
    ...)`` to ``xrechnung`` and got 7 hard fails in conformance.py, 5 failures
    in test_cli.py, 2 in test_exit_codes.py, 5 in test_cli_batch.py and 2
    drifted goldens — none of which were about the default at all.

  * DEFAULT_CONTRACT_PINS are the tests whose subject IS the default (or a
    command taught verbatim in a doc, which is the same promise). They must
    stay profile-less: they are the intended, reviewable cost of changing the
    default, and the named set is exactly what a future default flip has to
    repin.

This file guards the split in both directions. LEG 1 reads the harness sources
and asserts the profile-explicit ones really do carry an explicit
``--profile`` on every ``validate`` / ``validate-batch`` argv literal inside
the previously-failing tests, and that the single pin of the current default
(``test_cli_default_profile_unchanged`` in test_xrechnung.py) still exists —
so a later run cannot "fix" a default flip by deleting the pin instead of
repinning it. LEG 2 proves the insulation dynamically, with no source
mutation, using only the shipped documented config surface.

Stdlib only, offline, fast.
"""

import ast
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))

# Harnesses that grade fixtures: the rule book must be on the argv.
PROFILE_EXPLICIT_HARNESSES = (
    "conformance.py",
    "test_cli.py",
    "test_exit_codes.py",
    "test_cli_batch.py",
    "test_golden_snapshot.py",
)

# Tests whose subject IS the default (or a doc-taught command): profile-less
# on purpose. This tuple is the repin list for any future default change.
DEFAULT_CONTRACT_PINS = (
    "test_xrechnung.py",
    "test_api_contract.py",
    "test_typing.py",
    "test_cli_api_acceptance_parity.py",
    "test_cli_command_primacy.py",
)

# The exact functions that broke under the 2026-08-13 default-flip probe (plus
# the two module-level drivers behind the conformance and golden failures).
# {harness file: (function names that must now be profile-explicit,)}
PROBE_CASUALTIES = {
    "conformance.py": ("run_cli",),
    "test_golden_snapshot.py": ("_batch_cli",),
    "test_cli.py": (
        "test_0_pass",
        "test_pass_summary_shape",
        "test_quiet_pass_emits_no_human_stdout_exit0",
        "test_stdin_pass_matches_file",
        "test_stdin_subprocess_module",
    ),
    "test_exit_codes.py": (
        "test_pass_returncode_and_message",
        "test_pass_and_fail_via_module",
    ),
    "test_cli_batch.py": (
        "test_explain_hint_uses_a_real_violated_rule",
        "test_validate_single_file_pass",
        "test_all_pass_dir_exit_zero",
        "test_dir_summary_and_exit_code_fatal",
        "test_only_error_no_fatal_exit_parse",
    ),
}

VALIDATE_VERBS = ("validate", "validate-batch")


def _find_function(tree, name):
    """Return the FunctionDef named ``name`` anywhere in ``tree``, else None."""
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    return None


def _direct_strings(node):
    """String constants that are DIRECT children of one argv literal.

    An argv is written either as a list (``_Capture(["validate", ...])``) or as
    the positional args of a runner call (``_run("validate-batch", ...)``), so
    only those two node shapes are considered, and only their immediate string
    elements — a nested list is its own separate argv.
    """
    if isinstance(node, (ast.List, ast.Tuple)):
        items = node.elts
    elif isinstance(node, ast.Call):
        items = node.args
    else:
        return None
    return [x.value for x in items
            if isinstance(x, ast.Constant) and isinstance(x.value, str)]


def _validate_argvs(func_node):
    """Every argv literal inside ``func_node`` that names a validate verb."""
    found = []
    for node in ast.walk(func_node):
        strings = _direct_strings(node)
        if strings and any(v in strings for v in VALIDATE_VERBS):
            found.append(strings)
    return found


class Leg1HarnessesAreProfileExplicit(unittest.TestCase):
    """Static: every probe casualty now states its rule book on the argv."""

    def test_every_probe_casualty_names_its_profile(self):
        for filename, funcs in PROBE_CASUALTIES.items():
            self.assertIn(filename, PROFILE_EXPLICIT_HARNESSES, filename)
            path = os.path.join(HERE, filename)
            with open(path, "r", encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), filename=path)
            for fname in funcs:
                func = _find_function(tree, fname)
                self.assertIsNotNone(
                    func, "%s no longer defines %s() — the guard has gone "
                          "blind; update PROBE_CASUALTIES deliberately"
                          % (filename, fname))
                argvs = _validate_argvs(func)
                self.assertTrue(
                    argvs, "%s:%s() drives no validate/validate-batch argv "
                           "literal any more — this check has no teeth"
                           % (filename, fname))
                for argv in argvs:
                    self.assertTrue(
                        any(s.startswith("--profile") for s in argv),
                        "%s:%s() invokes %r with NO explicit --profile: it "
                        "grades a fixture under whatever the CLI happens to "
                        "default to, so a default change silently re-grades "
                        "it" % (filename, fname, argv))

    def test_named_harness_and_pin_files_all_exist(self):
        for filename in PROFILE_EXPLICIT_HARNESSES + DEFAULT_CONTRACT_PINS:
            self.assertTrue(os.path.isfile(os.path.join(HERE, filename)),
                            "missing %s" % filename)

    def test_the_two_sets_are_disjoint(self):
        overlap = set(PROFILE_EXPLICIT_HARNESSES) & set(DEFAULT_CONTRACT_PINS)
        self.assertEqual(overlap, set(),
                         "a file cannot both grade fixtures and pin the "
                         "default: %s" % sorted(overlap))

    def test_the_single_default_pin_still_exists(self):
        """test_cli_default_profile_unchanged is the ONE test that pins the
        current default. A future default flip must REPIN it, not delete it."""
        path = os.path.join(HERE, "test_xrechnung.py")
        with open(path, "r", encoding="utf-8") as fh:
            source = fh.read()
        self.assertIn("def test_cli_default_profile_unchanged", source,
                      "test_xrechnung.py no longer pins the CLI default "
                      "profile — the default is now unguarded")
        func = _find_function(ast.parse(source, filename=path),
                              "test_cli_default_profile_unchanged")
        self.assertIsNotNone(func)
        for argv in _validate_argvs(func):
            self.assertFalse(
                any(s.startswith("--profile") for s in argv),
                "the default pin %r passes an explicit --profile, so it no "
                "longer tests the DEFAULT at all" % (argv,))


class Leg2DefaultIsOverridable(unittest.TestCase):
    """Dynamic: with the default moved (via the shipped ``.einvoice.toml``
    surface, no source mutation), a profile-LESS run flips its verdict while an
    explicit ``--profile en16931`` run does not. That is the property the
    harnesses above now rely on."""

    FIXTURE = os.path.join(HERE, "examples", "01-missing-fields", "broken.xml")

    def _run_in(self, cwd, *args):
        env = dict(os.environ)
        env["PYTHONPATH"] = HERE + os.pathsep + env.get("PYTHONPATH", "")
        return subprocess.run(
            [sys.executable, "-m", "einvoice", "validate"] + list(args),
            cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True)

    def test_fixture_exists(self):
        self.assertTrue(os.path.isfile(self.FIXTURE), self.FIXTURE)

    def test_config_moves_the_profileless_verdict_but_not_the_explicit_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, ".einvoice.toml"), "w",
                      encoding="utf-8") as fh:
                fh.write('profile = "xrechnung"\n')

            # (a) No --profile: the config-supplied default decides, and this
            # XRechnung-declaring fixture is REJECTED by the BR-DE-* layer.
            loose = self._run_in(tmp, self.FIXTURE)
            self.assertEqual(loose.returncode, 1, loose.stderr)
            self.assertTrue(loose.stdout.startswith("FAIL:"),
                            "profile-less run did not follow the moved "
                            "default; stdout=%r" % (loose.stdout[:200],))

            # (b) Same bytes, same directory, explicit rule book: the flag
            # outranks the config, so the verdict does NOT move.
            pinned = self._run_in(tmp, "--profile", "en16931", self.FIXTURE)
            self.assertEqual(pinned.returncode, 0, pinned.stderr)
            self.assertTrue(pinned.stdout.startswith("PASS:"),
                            "an explicit --profile did not survive a config "
                            "file default; stdout=%r" % (pinned.stdout[:200],))
            self.assertIn("profile=en16931", pinned.stdout)

    def test_control_no_config_file_means_no_flip(self):
        """Same fixture, same runner, empty directory: the flip in the test
        above is caused by the config file and nothing else."""
        with tempfile.TemporaryDirectory() as tmp:
            bare = self._run_in(tmp, self.FIXTURE)
            self.assertEqual(bare.returncode, 0, bare.stderr)
            self.assertTrue(bare.stdout.startswith("PASS:"), bare.stdout[:200])


if __name__ == "__main__":
    unittest.main()
