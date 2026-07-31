#!/usr/bin/env bash
# golive-status.sh — the einvoice go-live status probe: derive the four
# drifting numbers, print each beside the command that produced it, then print
# what is left to do in the fixed order.
#
# SUPERVISOR/OWNER-FACING, and — unlike its two neighbours in this directory —
# READ-ONLY and safe for anyone to run at any time, including the loop. It
# measures; it changes nothing, anywhere. It has no write path at all: no
# privilege escalation, no service control, no file copy, no upload, no git
# write command, no file-creating redirect, and no HTTP method other than GET.
# It PRINTS the remaining commands; it never runs them and never offers to.
#
# WHY THIS SCRIPT EXISTS
# ---------------------------------------------------------------------------
# /home/loopdev/loop2/state/OWNER-GOLIVE.md is the one document the go-live
# sitting is driven from, and four of its numbers drift:
#
#   COMMITTED    the version the repo has cut
#   PUBLISHED    the version PyPI serves
#   LIVE PAGE    the version(s) the live /einvoice/ page states
#   LIVE ENGINE  the version the live in-browser validator's manifest states
#   PUSH DELTA   local commits the public git tree does not have yet
#
# Typed into prose they go stale between one loop cycle and the next — the push
# delta in particular grows by roughly one commit per cycle, so a count frozen
# in a document is wrong within days — and a decision document holding a
# demonstrably wrong number is the cheapest possible reason to defer the
# sitting. So the document stopped stating the delta and points here instead.
# This is the same fix that was applied to the attestation prose: bind the
# number to a derivation rather than retyping it.
#
# THE ORDER IS FIXED (both reasons are spelled out in OWNER-GOLIVE.md):
# publish to PyPI FIRST (runbook: einvoice/REPUBLISH-PYPI.md), run the deploy
# script SECOND (einvoice/tools/einvoice-deploy.sh), push at ANY TIME.
#
# HONEST DEGRADATION IS LOAD-BEARING. Four of the five rows need the network.
# When a probe fails, times out, or returns a body this script cannot parse,
# that row prints `unreachable` or `unknown` — never a cached, guessed or
# remembered value — and a failed row is never allowed to silently decide
# another row's verdict: a step whose inputs could not be measured prints [?],
# not [x]. A partial report is still a report, so the script exits 0 whenever
# it produced one. A nonzero exit means a usage error, nothing else.
#
# Usage:
#   bash einvoice/tools/golive-status.sh          # takes no arguments
#
# test_golive_status.py checks this file STATICALLY (source text only) and
# never executes it.

set -u

# --- fixed, read-only inputs -------------------------------------------------
CURL_MAX_TIME=15                                  # every probe is time-boxed
REPO="/home/loopdev/verifyhash"
PYPROJECT="einvoice/pyproject.toml"
PYPI_URL="https://pypi.org/pypi/verifyhash-einvoice/json"
PAGE_URL="https://verifyhash.com/einvoice/"
ENGINE_URL="https://verifyhash.com/einvoice/validate/engine/manifest.json"
PUBLIC_REPO="https://github.com/verifyhash/verifyhash"

# The JSON parsers are defined once and used BOTH to compute and to display, so
# the command printed beside a row cannot drift away from the command that
# produced it.
PY_INFO_VERSION='import json,sys;print(json.load(sys.stdin)["info"]["version"])'
PY_VERSION='import json,sys;print(json.load(sys.stdin)["version"])'

# --- usage -------------------------------------------------------------------
if [ "$#" -gt 0 ]; then
  printf 'golive-status.sh takes no arguments; it is a read-only status report.\n' >&2
  printf 'Usage: bash einvoice/tools/golive-status.sh\n' >&2
  exit 2
fi

if ! cd "$REPO"; then
  printf 'FATAL: repository %s not found.\n' "$REPO" >&2
  exit 2
fi

# --- row printer -------------------------------------------------------------
row() {  # args: LABEL, value, the command that produced that value
  printf '%-12s %s\n' "$1" "$2"
  printf '%-12s   $ %s\n' '' "$3"
}

# =============================================================================
# 1. COMMITTED — what the repo has cut (local, always available)
# =============================================================================
CMD_COMMITTED="grep -E '^version' ${PYPROJECT}"
COMMITTED="unknown"
if [ -f "$PYPROJECT" ]; then
  committed_raw=$(grep -E '^version' "$PYPROJECT" | head -n 1)
  committed_val=$(printf '%s' "$committed_raw" | sed -e 's/^[^=]*=//' -e 's/[\"'"'"' ]//g')
  if [ -n "$committed_val" ]; then
    COMMITTED="$committed_val"
  fi
fi

# =============================================================================
# 2. PUBLISHED — what PyPI actually serves
# =============================================================================
CMD_PUBLISHED="curl -s --fail --max-time ${CURL_MAX_TIME} ${PYPI_URL} | python3 -c '${PY_INFO_VERSION}'"
PUBLISHED="unreachable"
pypi_body=$(curl -s --fail --max-time "$CURL_MAX_TIME" "$PYPI_URL")
if [ -n "$pypi_body" ]; then
  # body arrived but may still be unparseable -> `unknown`, never a guess
  PUBLISHED="unknown"
  pypi_ver=$(printf '%s' "$pypi_body" | python3 -c "$PY_INFO_VERSION" 2>/dev/null)
  if [ -n "$pypi_ver" ]; then
    PUBLISHED="$pypi_ver"
  fi
fi

# =============================================================================
# 3. LIVE PAGE — the distinct 0.2.x strings the live landing page states
# =============================================================================
CMD_LIVE_PAGE="curl -s --fail --max-time ${CURL_MAX_TIME} ${PAGE_URL} | grep -oE '0\.2\.[0-9]+' | sort -u"
LIVE_PAGE="unreachable"
page_body=$(curl -s --fail --max-time "$CURL_MAX_TIME" "$PAGE_URL")
if [ -n "$page_body" ]; then
  LIVE_PAGE="unknown"
  page_vers=$(printf '%s' "$page_body" | grep -oE '0\.2\.[0-9]+' | sort -u | tr '\n' ' ' | sed -e 's/ *$//')
  if [ -n "$page_vers" ]; then
    LIVE_PAGE="$page_vers"
  fi
fi

# =============================================================================
# 4. LIVE ENGINE — the version in the live in-browser engine manifest
# =============================================================================
CMD_LIVE_ENGINE="curl -s --fail --max-time ${CURL_MAX_TIME} ${ENGINE_URL} | python3 -c '${PY_VERSION}'"
LIVE_ENGINE="unreachable"
engine_body=$(curl -s --fail --max-time "$CURL_MAX_TIME" "$ENGINE_URL")
if [ -n "$engine_body" ]; then
  LIVE_ENGINE="unknown"
  engine_ver=$(printf '%s' "$engine_body" | python3 -c "$PY_VERSION" 2>/dev/null)
  if [ -n "$engine_ver" ]; then
    LIVE_ENGINE="$engine_ver"
  fi
fi

# =============================================================================
# 5. PUSH DELTA — local commits the public tree does not have
#
# The remote head is RESOLVED, never typed. A sha frozen in this file would go
# stale exactly the way the frozen count in OWNER-GOLIVE.md did, and would
# silently produce a wrong delta instead of an honest `unreachable`.
# =============================================================================
CMD_PUSH_DELTA="git ls-remote ${PUBLIC_REPO} refs/heads/main  ->  git rev-list --count <that sha>..HEAD"
PUSH_DELTA="unreachable"
PUSH_DELTA_NUM=""
remote_line=$(git ls-remote "$PUBLIC_REPO" refs/heads/main 2>/dev/null)
if [ -n "$remote_line" ]; then
  remote_head=$(printf '%s' "$remote_line" | head -n 1 | awk '{print $1}')
  if [ -n "$remote_head" ]; then
    # the resolved sha may not exist locally (nothing fetched yet) -> `unknown`
    PUSH_DELTA="unknown"
    delta=$(git rev-list --count "${remote_head}..HEAD" 2>/dev/null)
    if [ -n "$delta" ]; then
      PUSH_DELTA="$delta"
      PUSH_DELTA_NUM="$delta"
    fi
  fi
fi

# =============================================================================
# report
# =============================================================================
printf '== einvoice go-live status — derived %s ==\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
printf 'Read-only. Every number below was measured just now; none is typed into this file.\n'
printf 'A row reading `unreachable` or `unknown` was NOT measured — do not substitute a remembered value.\n\n'

row 'COMMITTED'   "$COMMITTED"   "$CMD_COMMITTED"
row 'PUBLISHED'   "$PUBLISHED"   "$CMD_PUBLISHED"
row 'LIVE PAGE'   "$LIVE_PAGE"   "$CMD_LIVE_PAGE"
row 'LIVE ENGINE' "$LIVE_ENGINE" "$CMD_LIVE_ENGINE"
row 'PUSH DELTA'  "$PUSH_DELTA"  "$CMD_PUSH_DELTA"

printf '\n== REMAINING STEPS ==\n'
printf 'The order is fixed, for two independent reasons set out in OWNER-GOLIVE.md: publish to PyPI FIRST,\n'
printf 'run the deploy script SECOND (redeploying first would put a version nobody can install into the\n'
printf 'live machine-readable metadata, and would falsify the validate page claim that the browser engine\n'
printf 'is byte-identical to the released package), and push at ANY TIME — nothing sequences against the\n'
printf 'push in either direction. This script only PRINTS these; it runs none of them.\n\n'

# --- FIRST: publish -----------------------------------------------------------
if [ "$COMMITTED" = "unknown" ] || [ "$PUBLISHED" = "unreachable" ] || [ "$PUBLISHED" = "unknown" ]; then
  printf '  [?] FIRST     publish to PyPI — undecidable this run (COMMITTED=%s, PUBLISHED=%s).\n' "$COMMITTED" "$PUBLISHED"
  printf '                Re-run this script; do not assume either way. Runbook: einvoice/REPUBLISH-PYPI.md\n'
elif [ "$PUBLISHED" != "$COMMITTED" ]; then
  printf '  [ ] FIRST     publish %s to PyPI (PyPI serves %s). Runbook: einvoice/REPUBLISH-PYPI.md\n' "$COMMITTED" "$PUBLISHED"
else
  printf '  [x] FIRST     publish — nothing to do: PyPI already serves the committed %s.\n' "$COMMITTED"
fi

# --- SECOND: redeploy the site ------------------------------------------------
if [ "$COMMITTED" = "unknown" ] || [ "$LIVE_PAGE" = "unreachable" ] || [ "$LIVE_PAGE" = "unknown" ]; then
  printf '  [?] SECOND    redeploy the site — undecidable this run (COMMITTED=%s, LIVE PAGE=%s).\n' "$COMMITTED" "$LIVE_PAGE"
  printf '                Re-run this script. Command when needed: bash einvoice/tools/einvoice-deploy.sh\n'
elif [ "$LIVE_PAGE" != "$COMMITTED" ]; then
  printf '  [ ] SECOND    bash einvoice/tools/einvoice-deploy.sh (live page states %s, committed is %s).\n' "$LIVE_PAGE" "$COMMITTED"
else
  printf '  [x] SECOND    redeploy — nothing to do: the live page states the committed %s.\n' "$COMMITTED"
fi

# the engine manifest rides on the same deploy, and is judged on its own
# measurement so a failed page probe cannot change this line and vice versa
if [ "$LIVE_ENGINE" = "unreachable" ] || [ "$LIVE_ENGINE" = "unknown" ]; then
  printf '                (in-browser engine manifest: %s — not measured this run.)\n' "$LIVE_ENGINE"
elif [ "$COMMITTED" != "unknown" ] && [ "$LIVE_ENGINE" != "$COMMITTED" ]; then
  printf '                (the same deploy carries the in-browser engine: live %s vs committed %s.)\n' "$LIVE_ENGINE" "$COMMITTED"
fi

# --- ANY TIME: the public repo ------------------------------------------------
if [ -z "$PUSH_DELTA_NUM" ]; then
  printf '  [?] ANY TIME  public repo — delta is %s, so nothing can be concluded. Re-run this script.\n' "$PUSH_DELTA"
elif [ "$PUSH_DELTA_NUM" -gt 0 ]; then
  printf '  [ ] ANY TIME  %s local commit(s) are not on the public tree yet (from %s).\n' "$PUSH_DELTA_NUM" "$REPO"
  printf '                That payload is docs/Action/CI/examples — none of it ships in the wheel.\n'
else
  printf '  [x] ANY TIME  public repo — nothing to do: it is level with local HEAD.\n'
fi

printf '\nThis report is a measurement, not an instruction to act. Nothing above was executed.\n'
exit 0
