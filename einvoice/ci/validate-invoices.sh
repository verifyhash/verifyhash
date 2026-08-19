#!/bin/sh
# validate-invoices.sh — CI conformance gate for EN 16931 / XRechnung invoices.
#
# Drives the REAL conformance-report entrypoint `python3 -m einvoice.report`
# (json/junit, versioned schema) — NOT the legacy single-invoice validate CLI.
# For every *.xml invoice it writes a per-invoice JUnit report (so your CI can
# render/upload it as a test report) and fails the build (exit 1) if ANY
# invoice has a FATAL violation, printing the violated rule ID (e.g. BR-DE-15)
# for each failing invoice. Copy-paste into any CI system; POSIX sh, no
# bash-isms, no dependencies beyond python3.
#
# Usage:
#   sh ci/validate-invoices.sh <file-or-dir> [<file-or-dir> ...]
#     Directories are searched recursively for *.xml.
#
# Environment:
#   EINVOICE_PROFILE      validation profile: xrechnung (default) | en16931
#   EINVOICE_CMD          override the report command, e.g.
#                         "python3 -m einvoice.report" (word-split on purpose).
#                         It MUST invoke the report entrypoint — the gate
#                         appends `--profile <p> --format junit <file>` to it.
#                         Default resolution order:
#                           1. $EINVOICE_CMD
#                           2. `python3 -m einvoice.report` (package importable)
#   EINVOICE_RESULTS_DIR  where to write the per-invoice JUnit XML files. When
#                         set, the files are KEPT (point your CI's test-report
#                         upload at this dir). When unset, a throwaway temp dir
#                         is used and removed on exit.
#   EINVOICE_ALLOW_EMPTY  set to 1 to pass when no *.xml files are found
#                         (default: an empty gate is a broken gate -> exit 2)
#
# Output language: there is deliberately NO language variable here. Everything
# this gate emits for a machine — the per-invoice JUnit XML and the rule IDs in
# the summary — is language-NEUTRAL by design and byte-identical in every
# language (`cmp` of a --format junit run with and without --lang de exits 0),
# which is why `python3 -m einvoice.report` refuses --lang on document modes
# rather than swallow a flag it cannot honour. For a German summary a human can
# read, run the console script alongside this gate, not instead of it:
#   einvoice validate --profile xrechnung --lang de invoice.xml
# BR-DE-* come back in the official KoSIT German; core EN 16931 rules keep
# their binding English text and the frame labels / FAIL: verdict stay English.
# See ci/README.md §"Output language" for the full transcript and limits.
#
# Exit codes (mirror the report entrypoint's 0 = no fatal / non-zero = fatal):
#   0  every invoice passed every implemented FATAL rule
#   1  at least one invoice has a fatal violation (rule IDs printed) or is not
#      well-formed XML
#   2  gate misconfigured (no validator, no input files, bad usage/profile)
#
# Adoption on-ramp: to gate only on NEW regressions vs a captured baseline
# (tolerating a pre-existing backlog) drive `einvoice validate --baseline`
# per invoice instead of this hard gate — see ci/README.md and T-VH.22:
#   einvoice validate --profile xrechnung --json invoice.xml > baseline.json
#   einvoice validate --profile xrechnung --baseline baseline.json invoice.xml
# (--baseline exits 1 only on a new fatal; pre-existing fatals are tolerated.)
# Both lines are the same binary: `einvoice validate --json` records the
# `profile` it graded with, which is what makes the capture checkable below.
# The module spelling of the capture still works and records the same profile,
# and additionally writes the versioned conformance document (schema,
# report_version, fatal_count, warning_count) — use it if you archive the
# baseline as a report in its own right:
#   python3 -m einvoice.report --profile xrechnung --format json invoice.xml > baseline.json
# Run the FIRST line once and commit baseline.json; only the second belongs in
# CI. The capture exits 1 when the invoice already has fatals — that is the
# backlog you are baselining, not an error.
# Pass the SAME --profile on both lines, and match $PROFILE below (xrechnung by
# default, EINVOICE_PROFILE to override): xrechnung is en16931 plus the BR-DE-*
# layer, so a cross-profile diff scores a flag change as a regression. Because
# the capture above records its profile, that mistake is refused outright (exit
# 2, nothing on stdout, one `error:` line naming both profiles) instead of
# misgrading your invoices.
# LEGACY BASELINES still work, softly: one captured before 2026-07-29, or by an
# `einvoice validate --json` from engine 0.2.10 or earlier (that build wrote no
# profile field), so the gate instead prints one `note:` line on stderr each run
# saying the profile could not be checked — expect it; it is not a failure.
# Re-capture with either line above whenever you want the flag mismatch caught
# for you.

set -u

PROFILE="${EINVOICE_PROFILE:-xrechnung}"

case "$PROFILE" in
    xrechnung|en16931) ;;
    *)
        echo "error: EINVOICE_PROFILE must be 'xrechnung' or 'en16931' (got: $PROFILE)" >&2
        exit 2
        ;;
esac

if [ "$#" -lt 1 ]; then
    echo "usage: $0 <file-or-dir> [<file-or-dir> ...]" >&2
    exit 2
fi

# --- resolve the report entrypoint ----------------------------------------
if [ -n "${EINVOICE_CMD:-}" ]; then
    RUNNER="$EINVOICE_CMD"
elif python3 -c "import einvoice.report" >/dev/null 2>&1; then
    RUNNER="python3 -m einvoice.report"
else
    echo "error: the einvoice.report entrypoint is not importable." >&2
    echo "  install it from PyPI:  python3 -m pip install verifyhash-einvoice" >&2
    echo "  alternatives (air-gapped): install a checkout / vendored copy:" >&2
    echo "    python3 -m pip install /path/to/einvoice" >&2
    echo "  or install nothing and point the gate at a source dir:" >&2
    echo "    EINVOICE_CMD=\"python3 -m einvoice.report\" PYTHONPATH=/path/to/einvoice" >&2
    exit 2
fi

# --- scratch space (input list, JUnit results dir, stderr capture) ---------
LIST="$(mktemp)" || exit 2
ERRTMP="$(mktemp)" || { rm -f "$LIST"; exit 2; }

CLEAN_RESULTS=0
if [ -n "${EINVOICE_RESULTS_DIR:-}" ]; then
    RESULTS_DIR="$EINVOICE_RESULTS_DIR"
else
    RESULTS_DIR="$(mktemp -d)" || { rm -f "$LIST" "$ERRTMP"; exit 2; }
    CLEAN_RESULTS=1
fi
mkdir -p "$RESULTS_DIR" 2>/dev/null || {
    echo "error: cannot create results dir: $RESULTS_DIR" >&2
    rm -f "$LIST" "$ERRTMP"
    exit 2
}

cleanup() {
    rm -f "$LIST" "$ERRTMP"
    [ "$CLEAN_RESULTS" = 1 ] && rm -rf "$RESULTS_DIR"
    return 0
}
trap cleanup EXIT

# --- collect the invoice files ---------------------------------------------
for arg in "$@"; do
    if [ -d "$arg" ]; then
        find "$arg" -type f -name '*.xml' >> "$LIST"
    elif [ -f "$arg" ]; then
        printf '%s\n' "$arg" >> "$LIST"
    else
        echo "error: no such file or directory: $arg" >&2
        exit 2
    fi
done

sort "$LIST" -o "$LIST"
TOTAL=$(wc -l < "$LIST" | tr -d ' ')

if [ "$TOTAL" -eq 0 ]; then
    if [ "${EINVOICE_ALLOW_EMPTY:-0}" = "1" ]; then
        echo "conformance gate: no *.xml invoices found (EINVOICE_ALLOW_EMPTY=1) — pass"
        exit 0
    fi
    echo "error: no *.xml invoices found under: $*" >&2
    echo "  (a gate that checks nothing proves nothing; set EINVOICE_ALLOW_EMPTY=1 to allow)" >&2
    exit 2
fi

# --- validate each invoice via the report entrypoint (JUnit projection) ----
FAILED=0
N=0
while IFS= read -r f; do
    N=$((N + 1))
    # Stable, collision-free result filename for this invoice.
    SAFE=$(printf '%s' "$f" | tr -c 'A-Za-z0-9._-' '_')
    RESULT="$RESULTS_DIR/${N}_${SAFE}.junit.xml"

    # $RUNNER is word-split on purpose (it may be "python3 -m einvoice.report").
    # JUnit XML -> per-invoice result file; the exit code gates the build.
    $RUNNER --profile "$PROFILE" --format junit "$f" > "$RESULT" 2>"$ERRTMP"
    CODE=$?
    case "$CODE" in
        0)  ;;                      # no fatal violation — conformant
        1|3)                        # fatal violation (1) / not well-formed XML (3)
            FAILED=$((FAILED + 1))
            echo "FAIL: $f"
            # Name each fatal rule id (or 'not-well-formed') from the JUnit doc.
            awk -F'"' '
                /<testcase name=/  { rule = $2 }
                /<failure/         { print "  " rule }
                /<error/           { print "  " rule " (not well-formed XML)" }
            ' "$RESULT"
            echo "  JUnit: $RESULT"
            ;;
        *)                          # usage/config error = the gate itself is broken
            cat "$ERRTMP" >&2
            echo "error: report entrypoint exited $CODE on $f — gate misconfigured" >&2
            exit 2
            ;;
    esac
done < "$LIST"

if [ "$FAILED" -gt 0 ]; then
    echo "conformance gate: $FAILED/$TOTAL invoice(s) NON-CONFORMANT (profile=$PROFILE) — FAIL"
    [ "$CLEAN_RESULTS" = 0 ] && echo "  JUnit reports written to: $RESULTS_DIR"
    exit 1
fi
echo "conformance gate: $TOTAL/$TOTAL invoice(s) conformant (profile=$PROFILE, implemented rules only) — PASS"
[ "$CLEAN_RESULTS" = 0 ] && echo "  JUnit reports written to: $RESULTS_DIR"
exit 0
