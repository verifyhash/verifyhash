#!/usr/bin/env python3
"""test_web_lang.py — the zero-install browser validator must be able to hand a
German buyer a GERMAN conformance report (T-VHWEB.10).

THE GAP THIS CLOSES
-------------------
``www/validate/`` is the one einvoice surface a German buyer can use with no
install at all, and until this task it could only produce an ENGLISH document.
The engine was never the problem: ``report.build_html(report, lang="de")`` has
shipped all along and the browser mounts that very module. Only the CALL SITE
was English — the Pyodide bridge projected the report exactly once, through the
one-argument ``build_html(_rep)``.

So this file guards a CALL-SITE WIDENING, and it guards it from both ends:

  * STRUCTURAL, against the emitted ``www/validate/index.html``: the English
    default must not have moved, the German projection must be a SIBLING of it
    on the SAME already-built report dict (one validation run, not two), and
    the page must expose exactly one accessible control for choosing which of
    the two documents the download anchor points at.
  * FUNCTIONAL, against the COMMITTED bundle under ``www/validate/engine/``:
    the engine bytes the browser actually fetches are copied into a temp dir,
    imported there as a package named ``einvoice``, and run on a corpus
    fixture. ``build_html(rep, "de")`` must really produce ``<html lang="de">``
    with German ``Behebung`` fix hints, and ``build_html(rep)`` must really
    still produce ``<html lang="en">`` with none. A structural grep alone would
    happily pass on a bundle whose German catalog had been stripped.

The functional half deliberately runs in a SUBPROCESS with the temp dir as its
working directory. Importing ``einvoice`` in-process here would pick up the
repository package (``./einvoice/``), not the bundle, and — worse — importing
the bundle in place would write ``www/validate/engine/__pycache__/``, which
makes ``gen_site.py`` die with ``IsADirectoryError`` and fails both
``test_site.py`` and ``test_web_bundle.py`` ("engine dir contains
subdirectories"). Nothing under ``www/`` is imported, written or byte-compiled
by this test; the temp dir is removed on every exit path.

WHAT IS DELIBERATELY *NOT* ASSERTED
-----------------------------------
That the PAGE is German. It is not, and must not become German: check (e)
pins ``<html lang="en">`` and the English ``Findings for `` heading. This task
translates the DOWNLOADED DOCUMENT only, and the honest limit that goes with
it (``message_de`` covers 50 rules; ``title_de``/``fix_de`` cover all 297) is
owned by ``test_lang.py``, not re-litigated here.

Standard library only; no network; no browser. Run from the einvoice dir:

    python3 test_web_lang.py

Exit code 0 = every check held, non-zero = at least one failed (each failure
is printed on its own ``!!`` line).
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE_PATH = os.path.join(HERE, "www", "validate", "index.html")
ENGINE_DIR = os.path.join(HERE, "www", "validate", "engine")
# A fixture that really fires rules, so the German document has fix blocks to
# render at all: an all-green report would pass "no Behebung" vacuously.
FIXTURE = os.path.join(HERE, "corpus", "synthetic", "synth-cii-bad-export.xml")

# The one-argument English projection, verbatim. test_site.py:1008 pins this
# same substring and test_report_html.py proves the one-argument call really
# returns English; both are load-bearing and neither may be weakened.
ENGLISH_CALL = '_einvoice_report.build_html(_rep)'
# The German sibling, in either accepted spelling.
GERMAN_CALL_RE = re.compile(r'build_html\(_rep,\s*(?:lang=)?"de"\)')
# Exactly one engine run per validation.
BUILD_REPORT_CALL = "build_report(path, profile=profile)"

# Run inside the temp dir, where `einvoice` IS the copied browser bundle.
PROBE = r'''
import json, sys
from einvoice import report
rep = report.build_report(sys.argv[1])
de = report.build_html(rep, "de")
en = report.build_html(rep)
sys.stdout.write(json.dumps({
    "de_html_lang": '<html lang="de">' in de,
    "de_behebung": de.count("Behebung"),
    "de_title": "<title>einvoice Konformit" in de,
    "en_html_lang": '<html lang="en">' in en,
    "en_behebung": en.count("Behebung"),
    "en_is_de": '<html lang="de">' in en,
    "engine_version": getattr(__import__("einvoice"), "__version__", ""),
}))
'''


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _strip_tags(html):
    return re.sub(r"<[^>]+>", " ", html)


def main():
    failures = []

    def check(cond, msg):
        if not cond:
            failures.append(msg)

    if not os.path.isfile(PAGE_PATH):
        sys.stderr.write("WEB LANG TEST: FAIL (www/validate/index.html is "
                         "missing — run gen_site.py)\n")
        return 1
    page = _read(PAGE_PATH)

    # ---- (a) the ENGLISH DEFAULT MUST NOT MOVE -----------------------------
    check(ENGLISH_CALL in page,
          "validate page no longer carries the verbatim one-argument English "
          "projection %s — the English default moved" % ENGLISH_CALL)

    # ---- (b) a GERMAN SIBLING projection exists ----------------------------
    check(GERMAN_CALL_RE.search(page) is not None,
          'validate page has no German projection build_html(_rep, "de") — '
          "the browser can only hand a German buyer an English document")
    check('"html_de"' in page,
          "validate page does not carry the German document on the payload "
          "as html_de")
    check("payload.html_de" in page,
          "the German projection is never read back off the payload on the "
          "JS side, so it can never reach the download link")

    # ---- (c) ONE validation run, three projections -------------------------
    n_runs = page.count(BUILD_REPORT_CALL)
    check(n_runs == 1,
          "validate page calls %s %d time(s), expected exactly 1 — the German "
          "document must be a second PROJECTION of one run, never a second "
          "run" % (BUILD_REPORT_CALL, n_runs))
    # No second engine invocation smuggled in under another spelling either
    # (the bare "build_report()" in the bridge's own comment is not a call).
    n_calls = page.count("_einvoice_report.build_report(")
    check(n_calls == 1,
          "validate page contains %d qualified build_report call sites, "
          "expected 1" % n_calls)
    # And no second file read / re-upload for the German pass.
    check(page.count("validateFn(") == 1,
          "validate page invokes the bridge %d times, expected 1"
          % page.count("validateFn("))

    # ---- (d) ONE accessible control, defaulting to English -----------------
    check('sel.id = "report-lang"' in page,
          'validate page mints no <select> with id "report-lang"')
    check('lbl.htmlFor = "report-lang"' in page,
          'the language <select> has no <label> bound to it via '
          'htmlFor = "report-lang" (an unlabelled select is a screen-reader '
          "dead end)")
    check(page.count('"report-lang"') == 2,
          "expected exactly 2 mentions of the report-lang id (the select id "
          "and the label's htmlFor), found %d — one control, not several"
          % page.count('"report-lang"'))
    check('"Deutsch"' in page,
          "the language control offers no German option")
    check('lang: "de"' in page and 'lang: "en"' in page,
          "the language control does not enumerate both en and de documents")
    check("-einvoice-report.de.html" in page,
          "the German document has no distinct download filename "
          "(*-einvoice-report.de.html)")
    check("-einvoice-report.html" in page,
          "the English document lost its download filename")
    # The label must name the REPORT's language, not the page's.
    lbl = re.search(r'lbl\.textContent\s*=\s*"([^"]*)"', page)
    check(lbl is not None, "the language label has no visible text")
    if lbl:
        text = lbl.group(1).lower()
        check("report" in text and "language" in text,
              "the language label text %r does not name the REPORT language; "
              "a reader will take it for a page-language switch"
              % lbl.group(1))
    # English is the default: the anchor is pointed at docs[0] before any
    # change event can fire, and docs[0] is the one-argument projection.
    check("showDoc(docs[0]);" in page,
          "the download anchor is not initialised from docs[0], so the "
          "English default is not proven to be the default")

    # ---- (d2) NO OBJECT-URL LEAK -------------------------------------------
    check("var reportUrls = []" in page,
          "the page does not hold ALL minted object URLs for the current "
          "result (a single reportUrl var leaks the other language document)")
    check("while (reportUrls.length) { URL.revokeObjectURL(reportUrls.pop());"
          in page,
          "revokeReportUrl() does not revoke EVERY minted object URL")
    n_mint = page.count("URL.createObjectURL(")
    check(n_mint == 1,
          "expected exactly 1 URL.createObjectURL( call site (the shared "
          "mintReportUrl helper, which registers every URL for revocation), "
          "found %d — an unregistered mint is a leak" % n_mint)
    # renderReport revokes on EVERY path, including the not-well-formed early
    # return: the revoke call sits above that return, at the top of the
    # function. Prove the ordering rather than mere presence.
    body = page.split("function renderReport(", 1)
    check(len(body) == 2, "renderReport() is missing from the validate page")
    if len(body) == 2:
        rr = body[1]
        i_revoke = rr.find("revokeReportUrl();")
        i_return = rr.find("return;")
        check(0 <= i_revoke < i_return,
              "renderReport() does not revoke the previous result's object "
              "URLs before its first early return — the not-well-formed path "
              "leaks a whole report document")

    # ---- (e) THE PAGE ITSELF STAYS ENGLISH ---------------------------------
    check('<html lang="en">' in page,
          "the validate page is no longer declared <html lang=\"en\">")
    check('<html lang="de">' not in page,
          "the validate page declares itself German — this task translates "
          "the DOWNLOADED document only")
    check('"Findings for " + displayName' in page,
          "the English \"Findings for \" result heading was translated")
    check("Findings for " in page,
          'the literal English heading "Findings for " is gone from the page')
    # The on-page findings table keeps its English column headings.
    check('["Severity", "Rule", "Message"]' in page,
          "the findings table's English column headings were translated")

    # ---- (f) FUNCTIONAL PROOF against the COMMITTED bundle -----------------
    # Everything above is a grep. This is the part that would catch a bundle
    # whose German catalog had been stripped: the exact bytes the browser
    # fetches are run, out-of-tree, on a real fixture.
    check(os.path.isdir(ENGINE_DIR), "www/validate/engine/ is missing")
    check(os.path.isfile(FIXTURE), "fixture %s is missing" % FIXTURE)
    if os.path.isdir(ENGINE_DIR) and os.path.isfile(FIXTURE):
        tmp = tempfile.mkdtemp(prefix="einvoice-web-lang-")
        try:
            shutil.copytree(ENGINE_DIR, os.path.join(tmp, "einvoice"))
            env = dict(os.environ)
            # Do NOT let the repository checkout shadow the bundle.
            env.pop("PYTHONPATH", None)
            proc = subprocess.run(
                [sys.executable, "-c", PROBE, os.path.abspath(FIXTURE)],
                cwd=tmp, env=env, capture_output=True, text=True)
            check(proc.returncode == 0,
                  "the committed engine bundle failed to render a report in a "
                  "temp copy (rc=%d): %s"
                  % (proc.returncode, (proc.stderr or "").strip()[-600:]))
            if proc.returncode == 0:
                import json as _json
                got = _json.loads(proc.stdout)
                check(got["de_html_lang"],
                      'build_html(rep, "de") does not declare '
                      '<html lang="de">')
                check(got["de_title"],
                      'build_html(rep, "de") has no German <title> '
                      "(einvoice Konformitätsbericht)")
                check(got["de_behebung"] > 0,
                      'build_html(rep, "de") rendered 0 German "Behebung" fix '
                      "blocks — the German fix hints did not survive into the "
                      "browser bundle")
                check(got["en_html_lang"],
                      "build_html(rep) no longer declares <html lang=\"en\">")
                check(not got["en_is_de"],
                      "build_html(rep) declares <html lang=\"de\"> — the "
                      "English default MOVED")
                check(got["en_behebung"] == 0,
                      'build_html(rep) leaked %d German "Behebung" block(s) '
                      "into the English document" % got["en_behebung"])
                check(bool(got["engine_version"]),
                      "the bundled engine exposes no __version__")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ---- hygiene: nothing under www/ was byte-compiled by this run ---------
    stray = []
    www = os.path.join(HERE, "www")
    for root, dirs, _files in os.walk(www):
        for d in dirs:
            if d == "__pycache__":
                stray.append(os.path.join(root, d))
    check(not stray,
          "__pycache__ directories exist under www/: %r — importing the "
          "engine in place breaks gen_site.py and test_web_bundle.py" % stray)
    check(not os.path.isdir(os.path.join(ENGINE_DIR, "__pycache__")),
          "www/validate/engine/__pycache__ exists")

    # ---- honesty of the prose that sits next to the control ----------------
    # If the page explains the German download, it must not imply the whole
    # page becomes German, and it must not conflate message_de (50) with
    # title_de/fix_de (297). See README.md:843-855.
    text = _strip_tags(page)
    if "Language of the downloaded report" in text:
        check("297" in text and "50" in text,
              "the prose next to the language control states neither the 297 "
              "German title/fix rules nor the 50 official-German message "
              "rules — those counts are exactly what must not be conflated")

    for f in failures:
        sys.stderr.write("!! %s\n" % f)
    if failures:
        sys.stderr.write("WEB LANG TEST: FAIL (%d)\n" % len(failures))
        return 1
    sys.stdout.write(
        "WEB LANG TEST: OK — one validation run, English default intact, "
        "German sibling projection proven against the committed bundle.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
