#!/usr/bin/env python3
"""test_api_contract.py — signature-freeze drift guard for the public API.

Task T-VHAPI.3: ``api_contract.json`` pins the frozen shape of every name in
:data:`einvoice.__all__` (function signatures via ``inspect.signature``, the
``Result`` member surface, the ``NotWellFormed`` base + init, the ``validate``
submodule name). This test recomputes all of it LIVE from the imported package
on every run — independently of the generator's own logic — and asserts it
matches the committed artifact, so no signature/field change can ship without
a visible, reviewed diff.

If this test fails, that is a DELIBERATE-REGENERATION event per API.md's
"Stability policy": rerun ``python3 gen_api_contract.py``, review the diff
against the policy (the ten names are back-compat within a report schema
version), and document the change — NEVER loosen or skip this test.

Fast, stdlib-only, saxonche-free, offline:  python3 test_api_contract.py
"""

import inspect
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import einvoice  # noqa: E402  (the nested einvoice/einvoice/ package)

CONTRACT_PATH = os.path.join(HERE, "api_contract.json")

#: Appended to every drift assertion so the maintainer knows the ONE correct
#: response (regenerate + document), and what is forbidden (loosening).
DRIFT_HOWTO = (
    "\n\nThis is a public-API drift guard. A mismatch means the embedding "
    "contract changed. Per API.md 'Stability policy' this is a "
    "deliberate-regeneration event: rerun `python3 gen_api_contract.py`, "
    "review the resulting api_contract.json diff against the policy, and "
    "document the change in API.md. Do NOT loosen, skip, or special-case "
    "this test."
)


def _live_public_members(cls):
    """Sorted public members of ``cls`` — same definition the generator uses
    (class-body names plus class-level ``__annotations__``), spelled out here
    independently so the test cannot inherit a generator bug."""
    names = {k for k in vars(cls) if not k.startswith("_")}
    names |= {k for k in getattr(cls, "__annotations__", {})
              if not k.startswith("_")}
    return sorted(names)


def _live_shape(obj):
    """Recompute the frozen shape of one public object via ``inspect``."""
    if inspect.ismodule(obj):
        return {"kind": "module", "module": obj.__name__}
    if inspect.isclass(obj):
        if issubclass(obj, BaseException):
            return {
                "kind": "exception",
                "base": obj.__mro__[1].__name__,
                "init": str(inspect.signature(obj.__init__)),
            }
        return {
            "kind": "class",
            "init": str(inspect.signature(obj.__init__)),
            "public_members": _live_public_members(obj),
        }
    return {"kind": "function", "signature": str(inspect.signature(obj))}


class ApiContractTest(unittest.TestCase):
    """Committed api_contract.json ⇔ live package, both directions."""

    @classmethod
    def setUpClass(cls):
        with open(CONTRACT_PATH, "rb") as fh:
            cls.raw = fh.read()
        cls.doc = json.loads(cls.raw.decode("utf-8"))

    # ---------------------------------------------------------------- shape
    def test_document_structure(self):
        """The artifact has the expected top-level structure + policy note."""
        self.assertEqual(sorted(self.doc), ["_contract", "api"])
        meta = self.doc["_contract"]
        self.assertIsInstance(meta.get("version"), int)
        self.assertIn("API.md 'Stability policy'", meta.get("policy", ""),
                      "the artifact must point maintainers at API.md's "
                      "stability policy" + DRIFT_HOWTO)

    def test_key_set_equals_all_both_directions(self):
        """Every export is pinned; every pinned name is still exported.

        Direction 1 (missing pin): a NEW name added to einvoice.__all__ cannot
        ship unpinned. Direction 2 (stale pin): a name removed from __all__
        (itself a breaking change) leaves a stale artifact entry behind.
        """
        pinned = set(self.doc["api"])
        exported = set(einvoice.__all__)
        self.assertEqual(
            sorted(exported - pinned), [],
            "einvoice.__all__ exports NOT pinned in api_contract.json "
            "(a new public name must be frozen before it ships)" + DRIFT_HOWTO)
        self.assertEqual(
            sorted(pinned - exported), [],
            "api_contract.json pins names NO LONGER in einvoice.__all__ "
            "(removing a public name is a breaking change)" + DRIFT_HOWTO)
        # And __all__ still has exactly the ten documented names (nine until
        # T-VHLANG.1 added ``localize``; repointed, never loosened).
        self.assertEqual(len(exported), 10,
                         "einvoice.__all__ changed size" + DRIFT_HOWTO)

    # ------------------------------------------------------- live recompute
    def test_every_shape_matches_live_package(self):
        """Structural equality: committed shape == inspect-recomputed shape,
        name by name, with a per-name diff on failure."""
        for name in sorted(einvoice.__all__):
            with self.subTest(name=name):
                live = _live_shape(getattr(einvoice, name))
                self.assertEqual(
                    self.doc["api"].get(name), live,
                    "public API drift for %r:\n  committed: %r\n  live:      %r"
                    % (name, self.doc["api"].get(name), live) + DRIFT_HOWTO)

    def test_function_signatures_verbatim(self):
        """Belt-and-braces: every callable's committed signature string equals
        the exact live ``str(inspect.signature(...))`` (no normalisation)."""
        for name, shape in sorted(self.doc["api"].items()):
            if shape.get("kind") != "function":
                continue
            with self.subTest(name=name):
                self.assertEqual(
                    shape["signature"],
                    str(inspect.signature(getattr(einvoice, name))),
                    "signature drift for einvoice.%s" % name + DRIFT_HOWTO)

    # -------------------------------------------------------- byte identity
    def test_byte_identical_to_regeneration(self):
        """The committed file is byte-identical to what the generator emits
        NOW (sorted keys, 2-space indent, trailing newline) — catches
        formatting drift and hand-edits, not just semantic drift."""
        import gen_api_contract
        self.assertEqual(
            self.raw, gen_api_contract.render_contract().encode("utf-8"),
            "api_contract.json is not byte-identical to a fresh "
            "`python3 gen_api_contract.py` run" + DRIFT_HOWTO)
        self.assertTrue(self.raw.endswith(b"\n"),
                        "artifact must end with a trailing newline")


# --------------------------------------------------------------------------
# T-VHPROF.3: the batch doors' default-profile asymmetry, pinned to the CODE.
#
# API.md used to say `einvoice.validate_batch(paths)` was "the same engine and
# shape as `einvoice validate-batch --json`" full stop. The engine and schema
# do match; the DEFAULTS do not. Every expected value below is read off the
# live signatures (and, for the CLI, off a live run) — never off a hard-coded
# copy of the documentation sentence — so if a default moves in the code and
# the prose is left behind, this fails.
# --------------------------------------------------------------------------

API_MD_PATH = os.path.join(HERE, "API.md")

DOC_HOWTO = (
    "\n\nAPI.md documents the batch/single-file default-profile asymmetry. "
    "If a default moved in the code, move the prose in the SAME diff — do "
    "not relax this test."
)


def _default_profile(fn):
    """The live default of ``fn``'s ``profile`` parameter, read off the code."""
    return inspect.signature(fn).parameters["profile"].default


def _api_md_lines():
    with open(API_MD_PATH, encoding="utf-8") as fh:
        return fh.read().splitlines()


def _validate_batch_section(lines):
    """The body between the ``### `einvoice.validate_batch(...)``` heading and
    the next ``### `` heading — the same slice the task's awk gate takes."""
    start = None
    for i, line in enumerate(lines):
        if line.startswith("### ") and "validate_batch" in line:
            start = i + 1
            break
    if start is None:
        raise AssertionError("no `### einvoice.validate_batch` heading in API.md")
    end = len(lines)
    for j in range(start, len(lines)):
        if lines[j].startswith("### "):
            end = j
            break
    return lines[start:end]


def _row_containing(lines, needle):
    """The single Markdown table row holding ``needle`` (asserts uniqueness)."""
    hits = [ln for ln in lines if ln.startswith("|") and needle in ln]
    if len(hits) != 1:
        raise AssertionError(
            "expected exactly 1 table row containing %r in API.md, found %d"
            % (needle, len(hits)))
    return hits[0]


class BatchProfileAsymmetryDocumented(unittest.TestCase):
    """API.md's two `validate_batch` surfaces state the real default profiles."""

    @classmethod
    def setUpClass(cls):
        cls.lines = _api_md_lines()
        cls.section = _validate_batch_section(cls.lines)
        cls.batch_default = _default_profile(einvoice.validate_batch)
        cls.file_default = _default_profile(einvoice.validate_file)
        cls.root_default = _default_profile(einvoice.validate_root)

    def test_defaults_are_plain_strings_from_the_signatures(self):
        """Guard the guard: every expected value below must be a real default
        read off the code, not an ``inspect`` sentinel."""
        for name, value in (("validate_batch", self.batch_default),
                            ("validate_file", self.file_default),
                            ("validate_root", self.root_default)):
            with self.subTest(name=name):
                self.assertIsInstance(
                    value, str,
                    "einvoice.%s has no string `profile` default" % name)
                self.assertNotEqual(value, "", "empty default for " + name)

    def test_single_file_doors_still_agree_with_each_other(self):
        self.assertEqual(
            self.file_default, self.root_default,
            "validate_file and validate_root no longer share a default "
            "profile; API.md groups them in one row" + DOC_HOWTO)

    def test_the_asymmetry_the_docs_describe_still_exists(self):
        """If the two doors are ever unified, API.md's warning becomes false
        and must be deleted in the SAME diff that unifies them."""
        self.assertNotEqual(
            self.batch_default, self.file_default,
            "validate_batch and validate_file now share default profile %r — "
            "API.md's 'different default profile' section is now WRONG and "
            "must be removed in this diff" % (self.batch_default,) + DOC_HOWTO)

    def test_overview_row_names_both_defaults_and_drops_the_bare_claim(self):
        row = _row_containing(self.lines,
                              "`einvoice.validate_batch(paths, profile=")
        self.assertIn(
            'profile="%s"' % self.batch_default, row,
            "the API.md overview row spells a `profile=` default that is not "
            "the live one (%r)" % (self.batch_default,) + DOC_HOWTO)
        self.assertIn(
            self.file_default, row,
            "the API.md overview row never names %r, the default the CLI and "
            "the single-file doors use" % (self.file_default,) + DOC_HOWTO)
        self.assertNotIn(
            "the same engine and shape as", row,
            "the overview row is back to asserting an unqualified equivalence "
            "with `einvoice validate-batch --json`, which is false at the "
            "default profile" + DOC_HOWTO)

    def test_section_body_explains_the_two_rule_sets(self):
        body = "\n".join(self.section)
        self.assertIn(
            self.file_default, body,
            "the `### einvoice.validate_batch` section never names %r"
            % (self.file_default,) + DOC_HOWTO)
        self.assertIn(
            self.batch_default, body,
            "the `### einvoice.validate_batch` section never names %r"
            % (self.batch_default,) + DOC_HOWTO)
        self.assertIn(
            "different default profile", body.lower(),
            "the section no longer says the doors' default profiles differ"
            + DOC_HOWTO)

    def test_section_table_rows_match_the_live_defaults(self):
        for needle, expected in (
                ("`einvoice.validate_batch(paths)`", self.batch_default),
                ("`einvoice.validate_file(path)`", self.file_default)):
            with self.subTest(door=needle):
                row = _row_containing(self.section, needle)
                self.assertIn(
                    "`%s`" % expected, row,
                    "API.md's door table gives %s a default other than the "
                    "live %r" % (needle, expected) + DOC_HOWTO)

    def test_cli_batch_row_matches_a_live_cli_run(self):
        """The CLI's own default is not in a signature, so read it off a real
        no-flag run rather than trusting the prose."""
        proc = subprocess.run(
            [sys.executable, "-m", "einvoice", "validate-batch",
             os.path.join("examples", "01-missing-fields"), "--json"],
            cwd=HERE, capture_output=True, text=True, timeout=180)
        self.assertTrue(proc.stdout.strip(),
                        "CLI validate-batch printed nothing: " + proc.stderr)
        cli_default = json.loads(proc.stdout)["profile"]
        row = _row_containing(self.section,
                              "`einvoice validate-batch <dir> --json`")
        self.assertIn(
            "`%s`" % cli_default, row,
            "API.md says the `validate-batch` CLI defaults to something other "
            "than the %r a real no-flag run just reported"
            % (cli_default,) + DOC_HOWTO)


if __name__ == "__main__":
    unittest.main(verbosity=2)
