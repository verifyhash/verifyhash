#!/usr/bin/env python3
"""validate_in_process.py — grade the walkthrough's invoices from inside Python.

The rest of this directory drives the command line. This file is the same
walkthrough with the subprocess removed: it `import einvoice` and calls
`validate_file()` in the running interpreter, which is what a billing or ERP
backend embedding the checker actually does — no JVM, no CLI hop, no upload.

Run it from the `einvoice/` directory with no arguments:

    $ python3 examples/validate_in_process.py

It validates `examples/01-missing-fields/broken.xml` (the invoice the README's
first example fails on) and then `examples/01-missing-fields/fixed.xml` (the
corrected one), printing each result. It is a DEMONSTRATION, not a gate: it
always exits 0, even though the first invoice is invalid, so you can run it and
read it rather than debug it.

The `profile="xrechnung"` argument below is deliberate and is the one thing to
copy: it selects the German XRechnung CIUS, so the national `BR-DE-*` rules run.
The default is `profile="en16931"`, plain EN 16931, under which this same
invoice is valid — the two missing fields are only required by the German
national rules. See ../API.md for the full embedding contract.

Stdlib only, offline. `examples/README.md` shows this script's real output, and
`test_examples_embed.py` re-runs it and fails the build if the two disagree.
"""

import os
import sys

# Import the package from this repository checkout, whether or not `einvoice`
# is pip-installed: examples/ lives inside the package directory, so the repo
# root is two levels up.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import einvoice  # noqa: E402  (after the sys.path bootstrap above)

#: The two invoices the README's `01-missing-fields/` example walks through,
#: both already committed to this repository. Paths are relative to `einvoice/`.
INVOICES = (
    ("the broken invoice", "examples/01-missing-fields/broken.xml"),
    ("the corrected invoice", "examples/01-missing-fields/fixed.xml"),
)

#: The German XRechnung CIUS. Passed explicitly so the `BR-DE-*` rules run —
#: exactly what the CLI walkthrough in README.md checks these files against.
PROFILE = "xrechnung"


def report(label, path):
    """Validate one invoice in this process and print what came back."""
    result = einvoice.validate_file(path, profile=PROFILE)
    print("%s: %s  (profile=%s)" % (label, path, PROFILE))
    print("  valid: %s   violations: %d" % (result.valid, len(result.violations)))
    for violation in result.violations:
        print("  - %s [%s] %s" % (violation.rule_id, violation.severity,
                                  violation.message))
    if not result.violations:
        print("  - (none)")


def main():
    for label, path in INVOICES:
        if not os.path.exists(path):
            sys.stderr.write(
                "run this from the einvoice/ directory: %s not found\n" % path)
            return 1
        report(label, path)
        print("")
    print("Both results came from einvoice.validate_file() in this process — no")
    print("subprocess, no service call. Contract: ../API.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
