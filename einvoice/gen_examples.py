#!/usr/bin/env python3
"""gen_examples.py — (re)generate the committed JSON reports for every
onboarding example under einvoice/examples/.

The committed reports are NEVER hand-written. This generator drives the SAME
entry point an end user runs —

    python3 -m einvoice.report <input> [--profile <p>] --format json

— captures its exact JSON, and writes it (pretty-printed, key-sorted, so the
file is diff-stable and readable) next to the example. Because the report is
produced by the real engine, the committed file cannot silently drift from
what the tool actually emits: test_examples.py re-runs the engine and fails if
any committed report differs from live output.

TWO KINDS OF EXAMPLE, and a directory declares which one it is by the files it
contains:

  * BREAK/FIX (``broken.xml`` + ``fixed.xml``) — the original shape. One
    committed ``report.json``, generated from ``broken.xml`` under the report
    surface's default profile. `01-missing-fields/` and `02-cii-missing-fields/`
    are these.

  * PROFILE-CONTRAST (``example.json`` manifest, no ``broken.xml``) — added for
    `03-pdf-en16931-vs-xrechnung/`, where the input is a REAL, VALID
    third-party invoice that is not broken in any way and must not be mutated.
    The manifest names one input file and two or more profiles; this script
    writes one ``report.<profile>.json`` per profile, so the same bytes are
    shown answering to two rule sets. The manifest's ``source`` is a path
    RELATIVE TO THE PACKAGE ROOT (not to the example dir), so a large or
    vendored input is referenced in place instead of being duplicated into
    examples/ where the two copies could drift apart.

No new dependencies (standard library only), no network. Run from anywhere:

    python3 gen_examples.py            # rewrite every committed report
    python3 gen_examples.py --check    # exit 1 if any committed report is stale

See examples/README.md for the human walkthrough. Provenance: every break/fix
fixture is a minimal mutation of a real, valid corpus document whose exact
source path is recorded in that fixture's own comment header (they do not all
come from the same corpus subtree — the UBL and CII examples are drawn from
different ones); every profile-contrast input is an unmodified file whose
provenance is recorded where it is vendored (for the PDF example, in
corpus/pdf/thirdparty/PROVENANCE.md).
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLES_DIR = os.path.join(HERE, "examples")


#: Marker filenames that make a directory an example, one per kind.
BREAK_FIX_MARKER = "broken.xml"
MANIFEST_NAME = "example.json"

KIND_BREAK_FIX = "break-fix"
KIND_PROFILE_CONTRAST = "profile-contrast"


def example_kind(d):
    """Return the kind of example directory ``d`` is, or None if it is not one.

    A directory is an example if it carries exactly one of the two marker
    files. Anything else (a recipe dir such as ``ci-github/``, or a directory
    carrying both markers) is not an example and is skipped rather than
    guessed at.
    """
    has_break_fix = os.path.isfile(os.path.join(d, BREAK_FIX_MARKER))
    has_manifest = os.path.isfile(os.path.join(d, MANIFEST_NAME))
    if has_break_fix and has_manifest:
        raise SystemExit(
            "gen_examples: %s carries BOTH %s and %s — an example directory is "
            "one kind or the other, never both"
            % (os.path.relpath(d, HERE), BREAK_FIX_MARKER, MANIFEST_NAME))
    if has_break_fix:
        return KIND_BREAK_FIX
    if has_manifest:
        return KIND_PROFILE_CONTRAST
    return None


def find_example_dirs():
    """Return the sorted list of example directories, of EITHER kind.

    A break/fix directory is recognised by its ``broken.xml``; a
    profile-contrast directory by its ``example.json`` manifest.
    """
    if not os.path.isdir(EXAMPLES_DIR):
        return []
    dirs = []
    for name in sorted(os.listdir(EXAMPLES_DIR)):
        d = os.path.join(EXAMPLES_DIR, name)
        if os.path.isdir(d) and example_kind(d) is not None:
            dirs.append(d)
    return dirs


def load_manifest(d):
    """Read and validate a profile-contrast ``example.json``.

    Returns the parsed dict. Rejects anything the generator cannot act on
    loudly, so a typo'd manifest fails the run instead of silently producing no
    report (which a `--check` run would then read as "current").
    """
    path = os.path.join(d, MANIFEST_NAME)
    rel = os.path.relpath(path, HERE)
    with open(path, encoding="utf-8") as fh:
        manifest = json.load(fh)

    kind = manifest.get("kind")
    if kind != KIND_PROFILE_CONTRAST:
        raise SystemExit(
            "gen_examples: %s declares kind %r; the only manifest kind this "
            "generator knows is %r" % (rel, kind, KIND_PROFILE_CONTRAST))

    source = manifest.get("source")
    if not isinstance(source, str) or not source or os.path.isabs(source):
        raise SystemExit(
            "gen_examples: %s needs a non-empty relative \"source\" path "
            "(relative to the package root), got %r" % (rel, source))
    if not os.path.isfile(os.path.join(HERE, source)):
        raise SystemExit(
            "gen_examples: %s names source %r, which does not exist under %s"
            % (rel, source, HERE))

    profiles = manifest.get("profiles")
    if (not isinstance(profiles, list) or len(profiles) < 2
            or not all(isinstance(p, str) and p for p in profiles)
            or len(set(profiles)) != len(profiles)):
        raise SystemExit(
            "gen_examples: %s needs a \"profiles\" list of >=2 distinct "
            "profile names — a contrast needs at least two verdicts to "
            "contrast — got %r" % (rel, profiles))
    return manifest


def report_filename(profile=None):
    """Committed filename for a report: report.json, or report.<profile>.json."""
    return "report.json" if profile is None else "report.%s.json" % profile


def example_outputs(d):
    """Return [(committed_report_path, input_rel_path, profile_or_None), ...].

    The single definition of what a given example directory must have on disk,
    shared by main() and test_examples.py so the generator and its drift guard
    cannot disagree about which files are expected.
    """
    kind = example_kind(d)
    if kind == KIND_BREAK_FIX:
        broken_rel = os.path.relpath(
            os.path.join(d, BREAK_FIX_MARKER), HERE)
        return [(os.path.join(d, report_filename()), broken_rel, None)]
    if kind == KIND_PROFILE_CONTRAST:
        manifest = load_manifest(d)
        return [(os.path.join(d, report_filename(p)), manifest["source"], p)
                for p in manifest["profiles"]]
    raise SystemExit("gen_examples: %s is not an example directory"
                     % os.path.relpath(d, HERE))


def live_report_json(input_path, profile=None):
    """Drive the real CLI on input_path and return its parsed JSON report.

    Invoked exactly as a user would: ``python3 -m einvoice.report <file>
    [--profile <p>] --format json``. The working directory is pinned to the
    package root and the path is passed RELATIVE to it, so the report's
    ``source`` field (and therefore the committed file) is stable regardless of
    where this script is run from. ``profile`` is omitted entirely when None,
    so break/fix examples keep running under the report surface's own default
    and their committed bytes do not move. A non-zero exit code is expected
    (the broken invoices fail; so does the PDF example under ``xrechnung``) and
    is NOT treated as an error here — the JSON on stdout is the artifact.
    """
    rel = os.path.relpath(os.path.join(HERE, input_path), HERE)
    cmd = [sys.executable, "-m", "einvoice.report", rel, "--format", "json"]
    if profile is not None:
        cmd += ["--profile", profile]
    proc = subprocess.run(
        cmd, cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out = proc.stdout.decode("utf-8")
    if not out.strip():
        raise SystemExit(
            "gen_examples: engine produced no JSON for %s%s\n%s"
            % (rel, "" if profile is None else " (--profile %s)" % profile,
               proc.stderr.decode("utf-8")))
    return json.loads(out)


def render(report):
    """Canonical, diff-stable serialization of a report dict for committing."""
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    check_only = "--check" in argv

    dirs = find_example_dirs()
    if not dirs:
        sys.stderr.write("gen_examples: no example directories found under %s\n"
                         % EXAMPLES_DIR)
        return 1

    stale = []
    for d in dirs:
        for report_path, input_rel, profile in example_outputs(d):
            text = render(live_report_json(input_rel, profile))
            if check_only:
                current = None
                if os.path.isfile(report_path):
                    with open(report_path, encoding="utf-8") as fh:
                        current = fh.read()
                if current != text:
                    stale.append(os.path.relpath(report_path, HERE))
            else:
                with open(report_path, "w", encoding="utf-8") as fh:
                    fh.write(text)
                sys.stdout.write("wrote %s\n"
                                 % os.path.relpath(report_path, HERE))

    if check_only:
        if stale:
            sys.stderr.write(
                "gen_examples: STALE report(s) — re-run `python3 "
                "gen_examples.py`:\n  " + "\n  ".join(stale) + "\n")
            return 1
        sys.stdout.write("gen_examples: all committed reports are current\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
