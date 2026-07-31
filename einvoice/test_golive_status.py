#!/usr/bin/env python3
"""test_golive_status.py — STATIC safety test for tools/golive-status.sh.

Reads the probe script's SOURCE TEXT and never executes it. Modelled on
test_deploy_script.py, which guards its sudo-carrying neighbour the same way.

golive-status.sh is the one artifact the owner is told to run first, before a
go-live sitting, and it is meant to be READ-ONLY: it derives the four drifting
version/delta numbers so OWNER-GOLIVE.md no longer has to freeze them in prose.
A read-only promise that nothing enforces is worth nothing, so this file
enforces it from the source text. What is asserted, each mapped to the failure
mode it exists to prevent:

  1. RUNNABLE AS ADVERTISED: the script carries a shebang and the executable
     bit. The doc tells the owner to run it by path; a non-executable or
     interpreter-less file turns the owner's first move into a dead end.
  2. NO WRITE PATH: none of sudo, systemctl, rsync, twine, `npm publish`,
     `git push|commit|tag|checkout`, `rm`, a file-creating redirect, `-X POST`
     or `--data` is INVOKED. The script prints the remaining go-live commands;
     a status probe that could also perform them is one typo away from an
     unreviewed publish or an unrecoverable --delete.
  3. NO SECRET SURFACE: no reference to ~/.pypirc, ~/.cloudflare.ini, ~/.ssh,
     or either verifyhash key file. A status report gets pasted into notes and
     chat; it must not be able to carry a credential out with it.
  4. CANNOT HANG: every curl carries --max-time. Three rows are network
     probes; without a timeout an owner sitting down for ten minutes can be
     parked indefinitely by one unresponsive host.
  5. COMPLETE REPORT: all five labels (COMMITTED, PUBLISHED, LIVE PAGE,
     LIVE ENGINE, PUSH DELTA) are emitted as rows. A silently dropped row
     reintroduces exactly the guessing this script was written to end.
  6. ORDER PRESERVED: the PyPI publish step appears BEFORE the deploy-script
     step in the source, and the ordering rule is stated in prose. Redeploying
     before publishing puts an uninstallable version into live machine-readable
     metadata and falsifies the validate page's byte-identical claim.
  7. DELTA DERIVED, NOT FROZEN: the remote head is resolved with
     `git ls-remote`, and no 7- or 40-hex-digit sha is hard-coded anywhere. A
     frozen sha is the same defect class as the frozen commit count this
     script was written to delete — it goes stale and then reports a wrong
     number confidently instead of an honest `unreachable`.

Standard library only. Runs offline. No subprocess, no network, no execution
of the script under test.

  python3 test_golive_status.py              # test the real script
  python3 test_golive_status.py --self-test  # prove the assertions above are
                                             # non-vacuous, by running each one
                                             # against a synthetic BAD source
                                             # that contains what it forbids
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "tools", "golive-status.sh")

# ---------------------------------------------------------------------------
# source-text helpers
# ---------------------------------------------------------------------------

# Tokens that must not appear ANYWHERE in the file — not in code, not in a
# string, not in a comment. These name capabilities the probe has no business
# even describing itself as having, so the strictest possible reading is used
# and there is no quote-parsing to get wrong.
ALWAYS_FORBIDDEN = [
    (r"\bsudo\b", "sudo"),
    (r"\bsystemctl\b", "systemctl"),
    (r"\brsync\b", "rsync"),
    (r"\btwine\b", "twine"),
    (r"\bnpm\s+publish\b", "npm publish"),
    (r"\brm\b", "rm"),
    (r"-X\s+POST", "-X POST"),
    (r"--data\b", "--data"),
]

# Constructs that may be PRINTED (the report tells the owner to push, so the
# literal string has to be allowed inside a quoted argument) but must never be
# INVOKED. These are checked against command text with comments dropped and
# quoted string literals removed.
COMMAND_FORBIDDEN = [
    (r"\bgit\s+push\b", "git push (invoked)"),
    (r"\bgit\s+commit\b", "git commit (invoked)"),
    (r"\bgit\s+tag\b", "git tag (invoked)"),
    (r"\bgit\s+checkout\b", "git checkout (invoked)"),
]

SECRET_PATHS = [
    ".pypirc",
    ".cloudflare.ini",
    ".ssh",
    ".verifyhash-deploy-key.txt",
    ".verifyhash-vendor-key.txt",
]

LABELS = ["COMMITTED", "PUBLISHED", "LIVE PAGE", "LIVE ENGINE", "PUSH DELTA"]

# The only redirections a read-only probe needs: duplicating a fd onto stderr
# or stdout, and discarding a stream to the null device. Anything else — any
# `> path`, `>> path`, `&> path` — creates or truncates a real file and is a
# write path.
ALLOWED_REDIRECTS = [">&2", ">&1", "2>/dev/null", "1>/dev/null", ">/dev/null"]


def strip_quotes(line):
    """Drop single- and double-quoted spans from one shell line.

    Deliberately naive (bash quoting is not a regular language). It is used
    only for COMMAND_FORBIDDEN and the redirect check; everything that must
    never appear at all is matched against the RAW text instead, so an
    imprecise strip can only make this test stricter, never weaker.
    """
    out = []
    i, n = 0, len(line)
    while i < n:
        c = line[i]
        if c in "'\"":
            i += 1
            while i < n and line[i] != c:
                i += 1
            i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def command_text(text):
    """Executable shell text: comments dropped, quoted literals removed.

    Quotes are stripped BEFORE trailing comments, so a '#' that survives is
    outside any string and really does start a comment.
    """
    out = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        s = strip_quotes(s).split("#", 1)[0]
        if s.strip():
            out.append(s)
    return "\n".join(out)


# ---------------------------------------------------------------------------
# the assertions — each takes (text, executable) and returns failure strings
# ---------------------------------------------------------------------------

def check_shebang_exec(text, executable):
    bad = []
    if not text.startswith("#!"):
        bad.append("no shebang on line 1")
    elif "bash" not in text.splitlines()[0]:
        bad.append("shebang does not name bash: %r" % text.splitlines()[0])
    if not executable:
        bad.append("file is not executable (chmod +x)")
    return bad


def check_no_write_path(text, executable):
    bad = []
    for pat, name in ALWAYS_FORBIDDEN:
        if re.search(pat, text):
            bad.append("forbidden construct %r appears in the source" % name)
    cmds = command_text(text)
    for pat, name in COMMAND_FORBIDDEN:
        if re.search(pat, cmds):
            bad.append("forbidden construct %r appears outside a quoted string" % name)
    # file-creating redirects
    residue = cmds
    for allowed in ALLOWED_REDIRECTS:
        residue = residue.replace(allowed, "")
    for m in re.finditer(r">+", residue):
        ctx = residue[max(0, m.start() - 20):m.end() + 20].replace("\n", " | ")
        bad.append("file-writing redirect near %r" % ctx)
    return bad


def check_no_secrets(text, executable):
    return ["references secret path %r" % p for p in SECRET_PATHS if p in text]


def check_curl_max_time(text, executable):
    bad = []
    for i, raw in enumerate(text.splitlines(), 1):
        if re.search(r"\bcurl\b", raw) and "--max-time" not in raw:
            bad.append("curl without --max-time on line %d: %s" % (i, raw.strip()))
    if not re.search(r"\bcurl\b", text):
        bad.append("no curl invocation found at all (the network rows cannot exist)")
    return bad


def check_labels(text, executable):
    bad = []
    for label in LABELS:
        if not re.search(r"""row\s+['"]%s['"]""" % re.escape(label), text):
            bad.append("label %r is never emitted as a row" % label)
    return bad


def check_publish_before_deploy(text, executable):
    bad = []
    pub = text.find("REPUBLISH-PYPI.md")
    dep = text.find("einvoice-deploy.sh")
    if pub < 0:
        bad.append("the PyPI publish runbook (REPUBLISH-PYPI.md) is never named")
    if dep < 0:
        bad.append("the deploy script (einvoice-deploy.sh) is never named")
    if pub >= 0 and dep >= 0 and pub > dep:
        bad.append("the deploy step (offset %d) precedes the publish step (offset %d)"
                   % (dep, pub))
    if not re.search(r"PyPI\s+FIRST", text):
        bad.append("the ordering rule is not stated in prose ('PyPI FIRST' absent)")
    if not re.search(r"\bSECOND\b", text):
        bad.append("the ordering rule is not stated in prose ('SECOND' absent)")
    if not re.search(r"ANY TIME", text):
        bad.append("the ordering rule is not stated in prose ('ANY TIME' absent)")
    return bad


def check_delta_derived(text, executable):
    bad = []
    if not re.search(r"git\s+ls-remote", text):
        bad.append("the remote head is not resolved with git ls-remote")
    for m in re.finditer(r"\b[0-9a-f]{7}\b|\b[0-9a-f]{40}\b", text):
        bad.append("hard-coded commit sha %r in the source" % m.group(0))
    return bad


CHECKS = [
    ("1 runnable-as-advertised", check_shebang_exec),
    ("2 no-write-path", check_no_write_path),
    ("3 no-secret-surface", check_no_secrets),
    ("4 cannot-hang", check_curl_max_time),
    ("5 complete-report", check_labels),
    ("6 order-preserved", check_publish_before_deploy),
    ("7 delta-derived-not-frozen", check_delta_derived),
]

# ---------------------------------------------------------------------------
# anti-vacuity fixtures: a minimal GOOD source, and one BAD variant per check
# ---------------------------------------------------------------------------

GOOD = """#!/usr/bin/env bash
# publish to PyPI FIRST (einvoice/REPUBLISH-PYPI.md), deploy SECOND
# (einvoice/tools/einvoice-deploy.sh), push ANY TIME.
set -u
body=$(curl -s --fail --max-time 15 https://pypi.org/pypi/verifyhash-einvoice/json)
line=$(git ls-remote https://github.com/verifyhash/verifyhash refs/heads/main 2>/dev/null)
printf 'run: git push\\n' >&2
row 'COMMITTED' "$a" "$c"
row 'PUBLISHED' "$a" "$c"
row 'LIVE PAGE' "$a" "$c"
row 'LIVE ENGINE' "$a" "$c"
row 'PUSH DELTA' "$a" "$c"
exit 0
"""

# (check name, description of the injected defect, bad source, exec bit)
BAD_CASES = [
    ("1 runnable-as-advertised", "shebang removed",
     GOOD.replace("#!/usr/bin/env bash\n", ""), True),
    ("1 runnable-as-advertised", "executable bit cleared", GOOD, False),
    ("2 no-write-path", "sudo invoked",
     GOOD.replace("set -u\n", "set -u\nsudo cp -a /a /b\n"), True),
    ("2 no-write-path", "systemctl invoked",
     GOOD.replace("set -u\n", "set -u\nsystemctl restart nginx\n"), True),
    ("2 no-write-path", "rsync invoked",
     GOOD.replace("set -u\n", "set -u\nrsync -ai --delete /a/ /b/\n"), True),
    ("2 no-write-path", "twine invoked",
     GOOD.replace("set -u\n", "set -u\npython3 -m twine upload dist/*\n"), True),
    ("2 no-write-path", "npm publish invoked",
     GOOD.replace("set -u\n", "set -u\nnpm publish --access public\n"), True),
    ("2 no-write-path", "git push invoked (unquoted)",
     GOOD.replace("set -u\n", "set -u\ngit push origin main\n"), True),
    ("2 no-write-path", "git commit invoked (unquoted)",
     GOOD.replace("set -u\n", "set -u\ngit commit -am wip\n"), True),
    ("2 no-write-path", "git tag invoked (unquoted)",
     GOOD.replace("set -u\n", "set -u\ngit tag v0.2.10\n"), True),
    ("2 no-write-path", "git checkout invoked (unquoted)",
     GOOD.replace("set -u\n", "set -u\ngit checkout main\n"), True),
    ("2 no-write-path", "rm invoked",
     GOOD.replace("set -u\n", "set -u\nrm -f /tmp/whatever\n"), True),
    ("2 no-write-path", "file-creating redirect",
     GOOD.replace("set -u\n", "set -u\nprintf 'x' > /tmp/golive.txt\n"), True),
    ("2 no-write-path", "append redirect to a file",
     GOOD.replace("set -u\n", "set -u\nprintf 'x' >> report.log\n"), True),
    ("2 no-write-path", "POST instead of GET",
     GOOD.replace("set -u\n", "set -u\ncurl -X POST --max-time 5 https://example.invalid/\n"), True),
    ("2 no-write-path", "request body sent",
     GOOD.replace("set -u\n", "set -u\ncurl --data k=v --max-time 5 https://example.invalid/\n"), True),
    ("3 no-secret-surface", "reads ~/.pypirc",
     GOOD.replace("set -u\n", "set -u\ntoken=$(grep password ~/.pypirc)\n"), True),
    ("3 no-secret-surface", "references an ssh key dir",
     GOOD.replace("set -u\n", "set -u\nkey=~/.ssh/id_ed25519\n"), True),
    ("3 no-secret-surface", "references the vendor key file",
     GOOD.replace("set -u\n", "set -u\nk=/home/loopdev/.verifyhash-vendor-key.txt\n"), True),
    ("4 cannot-hang", "curl with no --max-time",
     GOOD.replace("set -u\n", "set -u\npage=$(curl -s https://verifyhash.com/einvoice/)\n"), True),
    ("5 complete-report", "the LIVE ENGINE row is dropped",
     GOOD.replace("row 'LIVE ENGINE' \"$a\" \"$c\"\n", ""), True),
    ("5 complete-report", "the PUSH DELTA row is dropped",
     GOOD.replace("row 'PUSH DELTA' \"$a\" \"$c\"\n", ""), True),
    ("6 order-preserved", "deploy step moved ahead of the publish step",
     GOOD.replace(
         "# publish to PyPI FIRST (einvoice/REPUBLISH-PYPI.md), deploy SECOND\n"
         "# (einvoice/tools/einvoice-deploy.sh), push ANY TIME.\n",
         "# deploy einvoice/tools/einvoice-deploy.sh, then einvoice/REPUBLISH-PYPI.md\n"
         "# PyPI FIRST, SECOND, ANY TIME\n"), True),
    ("6 order-preserved", "the ordering rule is not stated in prose",
     GOOD.replace("publish to PyPI FIRST (einvoice/REPUBLISH-PYPI.md), deploy SECOND",
                  "see einvoice/REPUBLISH-PYPI.md and"), True),
    ("7 delta-derived-not-frozen", "short sha frozen in the source",
     GOOD.replace("set -u\n", "set -u\nd=$(git rev-list --count c461d2a..HEAD)\n"), True),
    ("7 delta-derived-not-frozen", "full sha frozen in the source",
     GOOD.replace("set -u\n",
                  "set -u\nd=$(git rev-list --count "
                  "c461d2a5ac245bc8e82cfb3300a3ee4310cc7518..HEAD)\n"), True),
    ("7 delta-derived-not-frozen", "no ls-remote resolution at all",
     GOOD.replace("git ls-remote https://github.com/verifyhash/verifyhash "
                  "refs/heads/main 2>/dev/null", "cat .git/PUBLIC_HEAD"), True),
]


# ---------------------------------------------------------------------------
# runners
# ---------------------------------------------------------------------------

def run_checks(text, executable):
    """-> list of (check_name, [failures])"""
    return [(name, fn(text, executable)) for name, fn in CHECKS]


def test_real_script():
    print("test_golive_status.py — static analysis of %s"
          % os.path.relpath(SCRIPT, HERE))
    if not os.path.isfile(SCRIPT):
        print("FAIL: script not found at %s" % SCRIPT)
        return 1
    with open(SCRIPT, encoding="utf-8") as f:
        text = f.read()
    executable = os.access(SCRIPT, os.X_OK)

    failed = 0
    for name, bad in run_checks(text, executable):
        if bad:
            failed += 1
            print("  [FAIL] %s" % name)
            for b in bad:
                print("         - %s" % b)
        else:
            print("  [ok] %s" % name)
    if failed:
        print("FAIL: %d assertion(s) failed against tools/golive-status.sh" % failed)
        return 1
    print("PASS: tools/golive-status.sh is read-only, time-boxed, complete and "
          "derives its numbers")
    return 0


def test_self():
    """Prove the assertions are non-vacuous: each must reject a bad source."""
    print("test_golive_status.py --self-test — every assertion vs a synthetic "
          "BAD source")
    failed = 0

    # (a) the synthetic GOOD baseline must pass every check, otherwise a BAD
    #     variant could be 'caught' for the wrong reason.
    for name, bad in run_checks(GOOD, True):
        if bad:
            failed += 1
            print("  [FAIL] baseline GOOD source rejected by %s: %s" % (name, bad))
    if not failed:
        print("  [ok] baseline GOOD source passes all %d assertions" % len(CHECKS))

    # (b) each BAD variant must be rejected by ITS check.
    covered = set()
    for check_name, defect, text, executable in BAD_CASES:
        fn = dict((n, f) for n, f in CHECKS)[check_name]
        bad = fn(text, executable)
        covered.add(check_name)
        if bad:
            print("  [ok] %s rejects: %s" % (check_name, defect))
        else:
            failed += 1
            print("  [FAIL] %s ACCEPTED a bad source: %s" % (check_name, defect))

    # (c) every check must have at least one bad case — an uncovered check is
    #     an unproven one.
    for name, _ in CHECKS:
        if name not in covered:
            failed += 1
            print("  [FAIL] no synthetic bad source exercises %s" % name)

    if failed:
        print("FAIL: %d self-test problem(s) — the guard is vacuous where it "
              "failed" % failed)
        return 1
    print("PASS: all %d assertions reject a source containing what they forbid "
          "(%d bad cases)" % (len(CHECKS), len(BAD_CASES)))
    return 0


def main(argv):
    if len(argv) > 1 and argv[1] == "--self-test":
        return test_self()
    if len(argv) > 1:
        print("usage: python3 test_golive_status.py [--self-test]")
        return 2
    return test_real_script()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
