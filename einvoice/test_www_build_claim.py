#!/usr/bin/env python3
"""Invariant: the browser validator's build-integrity paragraph must stay TRUE.

The "Prefer the terminal?" / "Lieber im Terminal?" paragraph on
``www/validate/index.html`` and ``www/de/validate/index.html`` is the sentence a
no-install evaluator reads to decide whether the in-browser result is worth
trusting. Until 2026-08-13 it said the ``engine/`` copies were "byte-identical
to the released package" / "byte-identisch mit dem veroeffentlichten Paket".
That was FALSE on both live URLs, and falsifiable in three commands: against
released ``verifyhash-einvoice==0.2.9``, 13 of the 20 bundled files hashed equal
and 6 differed (``__init__.py``, ``cli.py``, ``parser_cii.py``,
``pdf_container.py``, ``report.py``, ``validate.py``), while
``cii_locations.py`` was in the browser bundle and not in the released package
at all — a set difference no version bump can close.

Nine audits missed it because the obvious check passes: the LIVE manifest's
sha256 entries match the LIVE bytes 20/20. The integrity mechanism is sound; it
was the *scope* of the sentence built on top of it that was wrong. The site and
PyPI are published on separate schedules, so ANY assertion of identity between
the two goes false again one commit after it is made. The paragraph therefore
claims the mechanism (same source tree, byte-for-byte copy, sha256 pin the
loader enforces) and names the build it actually carries, instead.

This gate is the registered inline check, committed so it cannot silently
regress. It asserts, on the COMMITTED rendered pages:

  1. neither page revives the byte-identity-with-the-release claim, in either
     language;
  2. both paragraphs name the live ``einvoice.__version__`` (proving the number
     is interpolated on render, not hand-typed and left to rot); and
  3. the German paragraph is not materially shorter than the English one
     (>=70% of its tag-stripped length) — a translated surface is not a
     translated product, and length is the cheapest measurement of whether the
     German reader got the same correction or an abridged one.

It deliberately does NOT pin the prose word-for-word: test_site.py already
guards byte-equality with the generator, and a golden pin here would only make
honest rewording expensive. Offline, standard-library only; the one non-stdlib
import is the shipped ``einvoice`` package itself, which is the product under
test. No network, no child processes, no file writes.
"""

import html
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from einvoice import __version__ as ENGINE_VERSION  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
EN_PAGE = os.path.join(HERE, "www", "validate", "index.html")
DE_PAGE = os.path.join(HERE, "www", "de", "validate", "index.html")

EN_ANCHOR = "Prefer the terminal?"
DE_ANCHOR = "Lieber im Terminal?"

#: The exact retired falsehoods, in both languages. Substring-free regex so a
#: reworded revival ("byte-identical to the released build") still trips it.
BANNED = re.compile(
    r"byte-identical to the released|byte-identisch mit dem ver", re.I)

#: How the reader is told to compare the two builds. Both halves must survive:
#: the warning that the browser can be AHEAD, and the command that shows the
#: installed side of the comparison.
CLI_VERSION_CMD = "einvoice --version"


def paragraph_after(path, anchor):
    """Tag-stripped, entity-decoded text of the first <p> after ``anchor``."""
    with open(path, encoding="utf-8") as fh:
        doc = fh.read()
    idx = doc.find(anchor)
    assert idx >= 0, "anchor missing: %s (%s)" % (anchor, path)
    match = re.search(r"<p>(.*?)</p>", doc[idx:idx + 3000], re.S)
    assert match, "no <p> after anchor: %s" % path
    text = re.sub(r"<[^>]+>", "", match.group(1))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


class BuildClaimTruth(unittest.TestCase):
    """The three assertions above, run against the committed pages."""

    def setUp(self):
        self.en = paragraph_after(EN_PAGE, EN_ANCHOR)
        self.de = paragraph_after(DE_PAGE, DE_ANCHOR)

    def test_no_byte_identity_with_the_release_claim(self):
        """Neither page may claim the bundle IS the released package.

        It is not: the tree ships whatever ``einvoice.__version__`` says while
        PyPI holds whatever the last publish left there. That gap is a standing
        condition of separate publish schedules, not a transient one, so no
        version bump retires this test.
        """
        for name, text in (("EN", self.en), ("DE", self.de)):
            hit = BANNED.search(text)
            self.assertIsNone(
                hit,
                "%s /validate/ revived the byte-identity-with-the-release "
                "claim (%r). The engine/ copies come from the same SOURCE "
                "TREE as the package and are sha256-pinned in a committed "
                "manifest — that is the true and provable statement. Identity "
                "with the PyPI RELEASE is false whenever the tree is ahead of "
                "the last publish, which is most of the time."
                % (name, hit.group(0) if hit else None))

    def test_both_paragraphs_name_the_live_engine_build(self):
        """The build number must be the one the engine bundle actually is.

        gen_site.py interpolates ``einvoice.__version__`` (the same value that
        lands in engine/manifest.json's "version" and that the page's own JS
        shows in its "Validator ready (engine ...)" status), so a hand-typed
        or stale number fails here on the next bump.
        """
        for name, text in (("EN", self.en), ("DE", self.de)):
            self.assertIn(
                ENGINE_VERSION, text,
                "%s /validate/ terminal paragraph does not name the engine "
                "build %s it serves; regenerate with gen_site.py so the "
                "number is interpolated rather than hand-typed. Paragraph: %r"
                % (name, ENGINE_VERSION, text))

    def test_both_paragraphs_tell_the_reader_how_to_compare(self):
        """`einvoice --version` is the installed half of the comparison.

        Naming the browser build is only useful if the reader is told what to
        compare it against; without this the correction is half-made.
        """
        for name, text in (("EN", self.en), ("DE", self.de)):
            self.assertIn(
                CLI_VERSION_CMD, text,
                "%s /validate/ terminal paragraph names the browser build but "
                "never tells the reader to compare it with %r"
                % (name, CLI_VERSION_CMD))

    def test_german_paragraph_is_not_materially_shorter(self):
        """A translated surface is not a translated product.

        Both halves carried the same falsehood; both must carry the same
        correction. 70% is a floor for German-vs-English prose, not a target —
        German is normally the LONGER of the two here (before this fix: 207
        chars DE vs 190 EN).
        """
        self.assertGreaterEqual(
            len(self.de), 0.70 * len(self.en),
            "the German build-integrity paragraph (%d chars) is an abridged "
            "version of the English one (%d chars); the German reader must "
            "get the same correction, not a shorter one"
            % (len(self.de), len(self.en)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
