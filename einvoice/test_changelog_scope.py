#!/usr/bin/env python3
"""test_changelog_scope.py — check the SCOPE claims made by the markdown under
``einvoice/`` against git, instead of trusting them.

WHAT IT SCANS (widened — it is no longer one filename)
------------------------------------------------------
The structural tests (1, 2, 4) are about the changelog's own layout and stay
pinned to ``einvoice/CHANGELOG.md``. The two tests that check *claims about how
much code is in scope* — test 3 (absolutist scope claims) and test 5 (``..HEAD``
measurements) — sweep a GLOB over ``einvoice/*.md``, so a NEW document is
covered the day it lands rather than the day someone remembers to add it here.

That widening is the fix for a real escape: this guard checked a filename, so
when ``REPUBLISH-PYPI.md`` — the publish runbook the owner actually reads before
spending an immutable version number — carried the same falsehood the changelog
had been cured of, nothing went red.

THE CLASS OF DEFECT THIS CLOSES
-------------------------------
*A release note whose every sentence about the code is true, and whose sentence
about how much code is being released is false.*

The instance that motivated it: the ``[0.2.10]`` entry opened by calling itself
a one-commit release and pinned "the wheel-side payload" to a single commit.
Both were true on the day the entry was written. Twenty commits and eleven
engine files later they were still sitting there, in a document that ships
inside the artifact, above a version number that had not moved. PyPI versions
are immutable, so the moment that build is published the understatement is
permanent. Nothing in the suite noticed, because every *behavioural* claim in
the entry — 297 rules, the German provenance fix, the reproduction command —
was and is correct. There was no false sentence about the engine. The false
sentence was about the size of the diff, and no test read the diff.

WHY THE NEIGHBOURING GATES DO NOT SEE IT
----------------------------------------
* ``test_release_discipline.py`` pins that ``CHANGELOG.md``, ``pyproject.toml``
  and ``__init__.py`` agree on the version STRING. All three agreeing on
  ``0.2.10`` is exactly the state this defect lives in — the number is
  consistent, the prose under it is not.
* ``test_doc_recipe_exec.py`` executes ``EXIT-CODES.md``'s fenced recipes and
  compares the outcome to the prose beside them. Same idea, different document,
  and it reads behaviour rather than repository history.
* ``test_packaging.py`` / ``test_www_claims.py`` never open the changelog's
  scope prose at all.

WHAT IT ASSERTS, AND IN WHICH DIRECTION
---------------------------------------
Deliberately asymmetric, so that it is a scope gate and not a treadmill:

1. A ``## [Unreleased]`` heading exists, exactly once, carries no version
   number, and sits above the first released entry — the Keep a Changelog 1.1.0
   convention this file's own header declares it follows.
2. If git shows engine commits after the cut the top released entry names, that
   ``[Unreleased]`` section must be non-empty and must name the cut. An entry
   may not silently absorb later work.
3. Absolutist single-commit scope claims ("one-commit release", "exactly one
   commit") are allowed ONLY if git agrees the count really is one.
4. Every fenced ``git diff --stat A..B -- <path>`` recipe with a FIXED pair of
   revisions must still reproduce the insertion/deletion figures quoted beside
   it. Those ranges cannot go stale, so this is an equality check.
5. Every fenced ``…<sha>..HEAD…`` measurement may only UNDERSTATE nothing: the
   quoted figure must be >= 1 and <= what git reports today. As commits land,
   the document's numbers age downward into "at least this much", which is
   still honest; the day someone writes a number SMALLER than reality — the
   V55 defect — this goes red. Re-running it after a batch of engine work and
   refreshing the figures is the intended maintenance, not a failure.

HONEST LIMITS
-------------
It reads *this* checkout's git history; it proves nothing about what a
published wheel contains. It cannot tell whether the prose in ``[Unreleased]``
DESCRIBES those commits accurately — only that the section exists, is
substantial, and that the counted claims are not understatements. And it is
silent about every entry below the top released one; release history is not
rewritten, so old entries are read as historical statements, not live claims.

LOCATION DISCIPLINE (A234)
--------------------------
Everything is found by SEARCH — heading regexes and fenced-command regexes —
never by line number. Re-flowing or re-ordering the file does not break it.
"""

import glob as _glob
import os
import re
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CHANGELOG = os.path.join(HERE, "CHANGELOG.md")
# Claim-level tests sweep every markdown document beside the changelog, so a
# new runbook is covered the day it lands. A filename is what let the last
# instance of this defect through.
MD_GLOB = os.path.join(HERE, "*.md")

# `## [Unreleased]` exactly, nothing else on the line.
RE_UNRELEASED = re.compile(r"^## \[Unreleased\][ \t]*$", re.M)
# `## [0.2.10] - 2026-07-30`
RE_RELEASED = re.compile(r"^## \[(\d+\.\d+\.\d+)\][^\n]*$", re.M)
# Any `## ` heading, for section slicing.
RE_ANY_H2 = re.compile(r"^## ", re.M)

# `git diff --stat 61430aa..ba568ea -- einvoice/einvoice/   # report.py, +117/-35`
RE_DIFFSTAT_INLINE = re.compile(
    r"^\s*git diff\s+--stat\s+([0-9a-f]{7,40})\.\.([0-9a-f]{7,40}|HEAD)"
    r"\s+--\s+(\S+)[^\n#]*#\s*([^\n]*)$",
    re.M,
)
# Two-line form: the command, then a `# …` line carrying the reading.
RE_DIFFSTAT_BLOCK = re.compile(
    r"^\s*git diff\s+--stat\s+([0-9a-f]{7,40})\.\.(HEAD)"
    r"\s+--\s+(\S+)[^\n#]*\n\s*#\s*([^\n]*)$",
    re.M,
)
RE_LOGCOUNT_BLOCK = re.compile(
    r"^\s*git log\s+--oneline\s+([0-9a-f]{7,40})\.\.(HEAD)"
    r"\s+--\s+(\S+)\s*\|\s*wc -l\s*\n\s*#\s*(\d+)\s*$",
    re.M,
)

RE_PLUS_MINUS = re.compile(r"\+([\d,]+)\s*/\s*-([\d,]+)")
RE_STAT_FILES = re.compile(r"(\d[\d,]*)\s+files? changed")
RE_STAT_INS = re.compile(r"(\d[\d,]*)\s+insertions?\(\+\)")
RE_STAT_DEL = re.compile(r"(\d[\d,]*)\s+deletions?\(-\)")

SINGLE_COMMIT_CLAIMS = (
    "one-commit release",
    "exactly one commit",
    "the single commit",
    "attestation figure moved",
)

# A backticked short-or-full sha, e.g. `ba568ea`.
RE_TICKED_SHA = re.compile(r"`([0-9a-f]{7,40})`")
# Sentence boundary: `. ` / `.\n` and friends. Applied to whitespace-normalised
# text, so a claim that markdown hard-wrapped across two lines still reads as
# one sentence.
RE_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def _int(text):
    return int(str(text).replace(",", ""))


def _raw_git(cwd, *args):
    try:
        proc = subprocess.run(
            ("git", "-C", cwd) + args,
            capture_output=True,
            text=True,
            timeout=60,
        )
        return proc.returncode, proc.stdout
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def _repo_root():
    """The worktree root. The pathspecs quoted in CHANGELOG.md
    (``einvoice/einvoice/``) are repo-relative, i.e. spelled the way a reader
    standing at the root would type them, so every command must run there."""
    rc, out = _raw_git(HERE, "rev-parse", "--show-toplevel")
    return out.strip() if rc == 0 and out.strip() else None


ROOT = _repo_root()


def _git(*args):
    """Run git at the repository root. Returns (rc, stdout)."""
    if ROOT is None:
        return 1, ""
    return _raw_git(ROOT, *args)


def _git_available():
    return ROOT is not None


def _known(rev):
    rc, _ = _git("rev-parse", "--verify", "--quiet", rev + "^{commit}")
    return rc == 0


def _commit_count(base, head, path):
    rc, out = _git("log", "--oneline", "%s..%s" % (base, head), "--", path)
    if rc != 0:
        return None
    return len([ln for ln in out.splitlines() if ln.strip()])


def _diffstat(base, head, path):
    """Return (files, insertions, deletions) for the range, or None."""
    rc, out = _git("diff", "--stat", "%s..%s" % (base, head), "--", path)
    if rc != 0:
        return None
    lines = [ln for ln in out.splitlines() if ln.strip()]
    if not lines:
        return (0, 0, 0)
    summary = lines[-1]
    files = RE_STAT_FILES.search(summary)
    ins = RE_STAT_INS.search(summary)
    dels = RE_STAT_DEL.search(summary)
    return (
        _int(files.group(1)) if files else 0,
        _int(ins.group(1)) if ins else 0,
        _int(dels.group(1)) if dels else 0,
    )


def _read():
    with open(CHANGELOG, encoding="utf-8") as fh:
        return fh.read()


def _md_files():
    """Every markdown document beside the changelog, changelog first."""
    paths = sorted(_glob.glob(MD_GLOB))
    return sorted(paths, key=lambda p: os.path.basename(p) != "CHANGELOG.md")


def _read_path(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _flat(text):
    """Whitespace-normalised text. Markdown hard-wraps prose, so 'the single
    commit' may live across a line break; a phrase probe that does not
    normalise would miss exactly the sentence it exists to catch."""
    return re.sub(r"\s+", " ", text)


def _claim_sentences(text, claim):
    """Every whitespace-normalised sentence of ``text`` containing ``claim``."""
    return [s for s in RE_SENTENCE_SPLIT.split(_flat(text)) if claim in s]


def _sha_in_claim_sentence(text, claim):
    """The backticked sha a claim sentence pins itself to, or None.

    For a non-changelog document there is no `## [x.y.z]` entry to read a cut
    revision out of, so an absolutist claim has to carry its own range: the
    sha named in the same sentence as the claim."""
    for sentence in _claim_sentences(text, claim):
        m = RE_TICKED_SHA.search(sentence)
        if m:
            return m.group(1)
    return None


def _section_after(text, start):
    """Body of the `## ` section whose heading starts at ``start``."""
    body_start = text.index("\n", start) + 1
    nxt = RE_ANY_H2.search(text, body_start)
    return text[body_start : nxt.start() if nxt else len(text)]


def _top_released(text):
    """(version, body) of the newest released entry, or (None, None)."""
    m = RE_RELEASED.search(text)
    if not m:
        return None, None
    return m.group(1), _section_after(text, m.start())


def _cut_revision(body):
    """The revision the top released entry pins itself to: the right-hand end
    of its own fixed-range reproduction command."""
    for m in RE_DIFFSTAT_INLINE.finditer(body or ""):
        if m.group(2) != "HEAD":
            return m.group(2)
    return None


@unittest.skipUnless(_git_available(), "not a git checkout")
class ChangelogScopeAgreesWithGit(unittest.TestCase):
    def setUp(self):
        self.text = _read()

    # ---- 1. the convention the file declares it follows -----------------
    def test_unreleased_heading_present_once_and_carries_no_version(self):
        hits = RE_UNRELEASED.findall(self.text)
        self.assertEqual(
            1,
            len(hits),
            "CHANGELOG.md must carry exactly one bare '## [Unreleased]' "
            "heading (Keep a Changelog 1.1.0, which line 6 of the file "
            "declares this project follows); found %d" % len(hits),
        )
        heading = RE_UNRELEASED.search(self.text).group(0)
        self.assertNotRegex(
            heading,
            r"\d",
            "the [Unreleased] heading must not name a version — which number "
            "unreleased work ships under is a release decision, not a "
            "changelog edit; got %r" % heading,
        )

    def test_unreleased_sits_above_the_first_released_entry(self):
        unreleased = RE_UNRELEASED.search(self.text)
        released = RE_RELEASED.search(self.text)
        self.assertIsNotNone(unreleased, "no '## [Unreleased]' heading found")
        self.assertIsNotNone(released, "no released '## [x.y.z]' entry found")
        self.assertLess(
            unreleased.start(),
            released.start(),
            "[Unreleased] must sit above the newest released entry",
        )

    # ---- 2. an entry may not silently absorb later work -----------------
    def test_unreleased_holds_the_work_that_landed_after_the_cut(self):
        version, body = _top_released(self.text)
        self.assertIsNotNone(version, "no released entry to scope")
        cut = _cut_revision(body)
        if cut is None or not _known(cut):
            self.skipTest("top released entry pins no reachable revision")
        landed = _commit_count(cut, "HEAD", "einvoice/einvoice/")
        self.assertIsNotNone(landed, "git log failed for the cut range")
        if landed == 0:
            return  # nothing after the cut; an empty [Unreleased] is honest
        heading = RE_UNRELEASED.search(self.text)
        self.assertIsNotNone(
            heading,
            "git shows %d engine commit(s) after the [%s] cut %s, but there "
            "is no '## [Unreleased]' section to hold them"
            % (landed, version, cut),
        )
        section = _section_after(self.text, heading.start())
        self.assertGreater(
            len(section.strip()),
            400,
            "git shows %d engine commit(s) after the [%s] cut %s, so "
            "[Unreleased] must actually describe them, not stand empty"
            % (landed, version, cut),
        )
        self.assertIn(
            cut,
            section,
            "[Unreleased] must name the cut it is measured from (%s) so a "
            "reader can re-take the range themselves" % cut,
        )

    # ---- 3. absolutist scope claims must be true ------------------------
    def test_single_commit_claims_are_backed_by_git(self):
        for path in _md_files():
            name = os.path.basename(path)
            text = _read_path(path)
            is_changelog = name == "CHANGELOG.md"
            found = [c for c in SINGLE_COMMIT_CLAIMS if c in _flat(text)]
            if not found:
                continue

            for claim in found:
                if is_changelog:
                    # The changelog pins its scope in the top entry's own
                    # fixed-range reproduction command.
                    version, body = _top_released(text)
                    cut = _cut_revision(body)
                    label = "CHANGELOG.md [%s]" % (version,)
                    why = (
                        "CHANGELOG.md claims %r but pins no revision range "
                        "that could support it" % (claim,)
                    )
                else:
                    # Any other document has no release entry to read a cut
                    # out of, so the claim must carry its own range.
                    cut = _sha_in_claim_sentence(text, claim)
                    label = name
                    why = (
                        "%s makes the absolutist scope claim %r, but that "
                        "sentence pins no revision. An absolutist scope claim "
                        "must pin a range: name the cut as a backticked sha "
                        "in the same sentence (e.g. \"the payload is the "
                        "single commit `abc1234`\") so this guard can "
                        "re-count it against HEAD, or drop the absolutism."
                        % (name, claim)
                    )

                self.assertIsNotNone(cut, why)
                if not _known(cut):
                    continue  # shallow clone: cannot count, do not guess
                landed = _commit_count(cut, "HEAD", "einvoice/einvoice/")
                self.assertEqual(
                    1,
                    landed,
                    "%s claims %r against %s, but git counts %d engine "
                    "commits in %s..HEAD — the claim understates what a "
                    "build from this tree would contain"
                    % (label, claim, cut, landed, cut),
                )

    # ---- 4. fixed-range recipes must still reproduce exactly ------------
    def test_fixed_range_diffstat_recipes_still_reproduce(self):
        checked = 0
        for m in RE_DIFFSTAT_INLINE.finditer(self.text):
            base, head, path, comment = m.groups()
            if head == "HEAD":
                continue  # moving target — covered by the inequality test
            pm = RE_PLUS_MINUS.search(comment)
            if not pm:
                continue
            if not (_known(base) and _known(head)):
                continue
            actual = _diffstat(base, head, path)
            self.assertIsNotNone(actual, "git diff failed for %s..%s" % (base, head))
            _, ins, dels = actual
            self.assertEqual(
                (_int(pm.group(1)), _int(pm.group(2))),
                (ins, dels),
                "CHANGELOG.md quotes '+%s/-%s' for `git diff --stat %s..%s -- "
                "%s`, but git reports +%d/-%d"
                % (pm.group(1), pm.group(2), base, head, path, ins, dels),
            )
            checked += 1
        self.assertGreater(
            checked,
            0,
            "expected at least one fixed-range `git diff --stat A..B` recipe "
            "in CHANGELOG.md to execute; found none (was the reproduction "
            "command removed?)",
        )

    # ---- 5. ..HEAD measurements may age, but never understate -----------
    def test_head_range_measurements_never_understate_the_tree(self):
        for doc in _md_files():
            name = os.path.basename(doc)
            text = _read_path(doc)

            for m in RE_LOGCOUNT_BLOCK.finditer(text):
                base, _head, path, quoted = m.groups()
                if not _known(base):
                    continue
                actual = _commit_count(base, "HEAD", path)
                self.assertIsNotNone(actual)
                quoted_n = _int(quoted)
                self.assertGreaterEqual(
                    quoted_n, 1, "a quoted commit count of 0 says nothing"
                )
                self.assertLessEqual(
                    quoted_n,
                    actual,
                    "%s quotes %d commits for `git log --oneline "
                    "%s..HEAD -- %s`, but git counts %d — a document may lag "
                    "the tree, it may never claim LESS than the tree contains"
                    % (name, quoted_n, base, path, actual),
                )

            for m in RE_DIFFSTAT_BLOCK.finditer(text):
                base, _head, path, comment = m.groups()
                if not _known(base):
                    continue
                actual = _diffstat(base, "HEAD", path)
                self.assertIsNotNone(actual)
                a_files, a_ins, a_dels = actual
                for regex, quoted_name, actual_value in (
                    (RE_STAT_FILES, "files changed", a_files),
                    (RE_STAT_INS, "insertions", a_ins),
                    (RE_STAT_DEL, "deletions", a_dels),
                ):
                    q = regex.search(comment)
                    if not q:
                        continue
                    self.assertLessEqual(
                        _int(q.group(1)),
                        actual_value,
                        "%s quotes %s %s for `git diff --stat %s..HEAD "
                        "-- %s`, but git reports %d — the document may lag "
                        "the tree, it may never understate it"
                        % (name, q.group(1), quoted_name, base, path,
                           actual_value),
                    )


class DocsNeverCallTheCurrentVersionPublished(unittest.TestCase):
    """The tree's own version number is, by definition, not yet on PyPI.

    ``pyproject.toml`` names the version this tree WOULD be cut as. Until the
    owner runs ``REPUBLISH-PYPI.md``, PyPI serves the version before it. Any
    ``einvoice/*.md`` sentence that calls the tree's own version "the published
    wheel" is therefore false against the code sitting beside it, and it is
    false in the most expensive direction: a reader trusts it, does not
    re-capture a baseline, and hits the behaviour the docs attributed to a
    different build.

    The instance that motivated this: six sentences across ``EXIT-CODES.md``,
    ``REPORT-FORMATS.md`` and ``REPORT-SCHEMA.md`` described "the published
    0.2.10 wheel" on a tree that IS 0.2.10 and whose newest PyPI release was
    0.2.9. ``EXIT-CODES.md`` contradicted itself as a result: one line said the
    console script writes a top-level ``profile`` key (true on this tree), the
    other said "the published 0.2.10 wheel writes none".

    It is a glob, so a new document is covered the day it lands. It is keyed on
    ``pyproject.toml``, so a bump to 0.2.11 re-arms it on the new number and
    stops flagging 0.2.10 — which by then really will be published.

    What it deliberately does NOT flag: talking about publishing the current
    version in the FUTURE tense. ``REPUBLISH-PYPI.md`` is a runbook for
    uploading it and ``PROVENANCE.md`` says it "is prepared and not yet
    uploaded"; both are true and must stay legal.
    """

    def _current_version(self):
        path = os.path.join(HERE, "pyproject.toml")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        m = re.search(r"^version\s*=\s*[\"']([^\"']+)[\"']", text, re.M)
        self.assertIsNotNone(
            m, "pyproject.toml carries no `version = \"x.y.z\"` line"
        )
        return m.group(1)

    def test_no_md_calls_current_version_published(self):
        version = self._current_version()
        v = re.escape(version)
        # Each probe is a shape that asserts the version is ALREADY on PyPI.
        probes = (
            (r"\bpublished\s+%s\b" % v,
             "calls this tree's own version the published one"),
            (r"\breleased\s+%s\b" % v,
             "calls this tree's own version already released"),
            (r"\b%s\s+or\s+earlier\b" % v,
             "treats this tree's own version as an older, shipped build"),
            (r"\b%s\b[^.]{0,60}?\b(?:is|was|are|were|has\s+been|have\s+been)"
             r"\s+(?:already\s+)?(?:published|released|uploaded|on\s+PyPI)\b"
             % v,
             "states this tree's own version is published/released/uploaded"),
            (r"\bPyPI\s+(?:currently\s+|now\s+)?serves\s+%s\b" % v,
             "says PyPI already serves this tree's own version"),
            (r"\b%s\s+is\s+the\s+(?:latest|current|newest)\s+"
             r"(?:published|release)\b" % v,
             "calls this tree's own version the latest release"),
        )
        offences = []
        for path in _md_files():
            name = os.path.basename(path)
            flat = _flat(_read_path(path))
            for pattern, why in probes:
                for m in re.finditer(pattern, flat, re.I):
                    start = max(0, m.start() - 90)
                    offences.append(
                        "%s: %s — ...%s..."
                        % (name, why, flat[start:m.end() + 90])
                    )
        self.assertEqual(
            [],
            offences,
            "pyproject.toml says this tree is %s, so %s is NOT on PyPI yet — "
            "the newest published wheel is the version before it. These "
            "sentences describe %s as already published:\n  %s"
            % (version, version, version, "\n  ".join(offences)),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
