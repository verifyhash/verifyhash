#!/usr/bin/env bash
# npm-stranger-check.sh — look at this estate the way a STRANGER does: from
# outside the git tree, through the public npm registry and the public web
# server, and print what they see beside what this repository has committed.
#
# STRATEGIST/OWNER-FACING, READ-ONLY, and safe for anyone to run at any time.
# It measures; it changes nothing, anywhere. It has no write path into the
# repository at all: no privilege escalation, no release command, no tag, no
# remote git write, no global install, no file-creating redirect inside the
# tree, and no HTTP method other than GET. The only bytes it writes go into a
# `mktemp -d` scratch directory that is removed on exit, and every external
# command it runs is executed with that scratch directory as its working
# directory so nothing can leak into the tree. `git status --porcelain` is
# byte-identical before and after a run.
#
# WHY THIS SCRIPT EXISTS
# ---------------------------------------------------------------------------
# Every automated check on this estate reads the repository. That is a blind
# spot with a known cost: test/npm-metadata.test.js asserts that homepage,
# repository, bugs and keywords are present on both manifests — and it passes,
# because it reads package.json. Measured from outside on 2026-07-31,
# `npm view verifyhash homepage repository bugs keywords` printed NOTHING: the
# published 0.1.8 predates the fix, and npm versions are immutable, so that
# metadata reaches npmjs.com only when a NEW version number is published. A
# guard that reads the working tree structurally cannot see that gap. It went
# unseen from 2026-07-06 to 2026-07-31 for exactly that reason.
#
# So the PUBLISHED version is itself one of the rows below. It is not noise: it
# is the row that says whether the fix has actually reached a stranger yet, and
# it is the only row that can say so.
#
# WHAT IT CHECKS
#   JOB 1  published-vs-committed drift, for BOTH published packages
#          (verifyhash and verify-vh), across version, homepage, repository,
#          bugs and keywords. Committed side: `node -p` on the located
#          manifest. Published side: `npm view <pkg> --json`, which is a READ.
#   JOB 2  cross-channel digest truth for the standalone verifier: the sha256
#          recomputed from the repository, the digest in the committed .sha256
#          sidecar, and the digest the live site serves — three channels that
#          are supposed to agree and that nothing else here compares.
#
# IT REPORTS, IT DOES NOT FIX. It never edits a manifest, never bumps a
# version, never regenerates a sidecar, and never releases anything. Bumping
# and releasing to npm is the owner's decision and happens elsewhere.
#
# HONEST DEGRADATION IS LOAD-BEARING, exactly as in the sibling
# einvoice/tools/golive-status.sh: when a probe fails, times out, or returns a
# body this script cannot parse, that row prints `unreachable` — NEVER a
# cached, guessed or remembered value. A remembered digest printed as if it
# were measured would be worse than no report at all, because the whole point
# of the row is that it was fetched. Every network call is time-boxed so an
# unreachable endpoint cannot hang a run. A partial report is still a report,
# so the script exits 0 whenever it produced one, INCLUDING when rows are
# flagged: flags are the finding, not an error. A nonzero exit means a usage
# error or a missing prerequisite, nothing else.
#
# THIS IS NOT A GATE, and must not be wired into one. It talks to a third-party
# registry and to the public internet; a gate that can go red because npmjs.com
# blinked is a gate that gets weakened later to make it pass. It is an audit
# instrument the strategist runs, like golive-status.sh next door.
#
# Usage:
#   bash tools/npm-stranger-check.sh          # takes no arguments

set -u

# --- fixed, read-only inputs -------------------------------------------------
REPO="/home/loopdev/verifyhash"
PACKAGES="verifyhash verify-vh"
FIELDS="version homepage repository bugs keywords"

CURL_MAX_TIME=20          # hard wall-clock bound on each HTTP GET
NPM_MAX_TIME=45           # hard wall-clock bound on each registry read
NPM_FETCH_MS=15000        # npm's own socket timeout, retries disabled

STANDALONE_REL="verifier/dist/verify-vh-standalone.js"
SIDECAR_REL="verifier/dist/verify-vh-standalone.js.sha256"
SERVED_URL="https://verifyhash.com/verify-vh-standalone.js.sha256"

# One canonicaliser, used for BOTH sides of every comparison, so that a
# difference in a row can only come from the data and never from two different
# renderings of the same value. Objects are rendered key-sorted, arrays are
# joined, and any embedded tab/newline is folded to a space because the caller
# reads these back as a two-column tab-separated table.
NODE_CANON='
const fs = require("fs");
const src = process.argv[1];
let obj;
try { obj = JSON.parse(fs.readFileSync(src, "utf8") || "{}"); }
catch (e) { process.exit(3); }
if (obj === null || typeof obj !== "object" || Array.isArray(obj)) process.exit(3);
const canon = (v) => {
  if (v === undefined || v === null) return "";
  if (Array.isArray(v)) return v.map(canon).join(", ");
  if (typeof v === "object") {
    return Object.keys(v).sort().map((k) => k + "=" + canon(v[k])).join("; ");
  }
  return String(v).trim();
};
for (const f of ["version", "homepage", "repository", "bugs", "keywords"]) {
  console.log(f + "\t" + canon(obj[f]).replace(/[\r\n\t]+/g, " "));
}
'

# --- usage / prerequisites ---------------------------------------------------
if [ "$#" -gt 0 ]; then
  printf 'npm-stranger-check.sh takes no arguments; it is a read-only report.\n' >&2
  printf 'Usage: bash tools/npm-stranger-check.sh\n' >&2
  exit 2
fi

for tool in node npm curl sha256sum timeout mktemp; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    printf 'FATAL: required tool %s not found on PATH.\n' "$tool" >&2
    exit 2
  fi
done

if ! cd "$REPO"; then
  printf 'FATAL: repository %s not found.\n' "$REPO" >&2
  exit 2
fi

SCRATCH=$(mktemp -d 2>/dev/null) || SCRATCH=""
if [ -z "$SCRATCH" ] || [ ! -d "$SCRATCH" ]; then
  printf 'FATAL: could not create a scratch directory.\n' >&2
  exit 2
fi
cleanup() { rm -rf "$SCRATCH"; }
trap cleanup EXIT INT TERM

# --- counters ----------------------------------------------------------------
N_OK=0
N_FLAG=0
N_UNREACH=0

ST_OK='[ OK ]'
ST_FLAG='[FLAG]'
ST_UNK='[ ?? ]'

# --- helpers -----------------------------------------------------------------

# lookup TABLE FIELD -> the canonical value recorded for FIELD, or empty
lookup() {
  awk -F'\t' -v want="$2" '$1 == want { print $2; exit }' "$1" 2>/dev/null
}

# show VALUE -> the value, or an explicit placeholder; never a remembered value
show() {
  if [ -z "$1" ]; then printf '(empty)'; else printf '%s' "$1"; fi
}

# row FIELD STATUS COMMITTED PUBLISHED
row() {
  printf '  %-11s %-6s committed: %s\n' "$1" "$2" "$(show "$3")"
  printf '  %-11s %-6s published: %s\n' '' '' "$(show "$4")"
}

# first_field LINE -> the first whitespace-delimited token (a sha256sum digest)
first_field() {
  set -- $1
  if [ "$#" -ge 1 ]; then printf '%s' "$1"; fi
}

# is_digest VALUE -> success when VALUE looks like a lowercase sha256 hex digest
is_digest() {
  case "$1" in
    *[!0-9a-f]* | '') return 1 ;;
  esac
  [ "${#1}" -eq 64 ]
}

# locate_manifest PKG -> repo-relative path of the package.json whose "name"
# field is PKG. The paths are DISCOVERED, never assumed: a manifest that moved
# must make this script say so, not make it silently read the wrong file.
locate_manifest() {
  local want="$1" candidate found=""
  while IFS= read -r candidate; do
    [ -n "$candidate" ] || continue
    local name
    name=$(node -p 'try{JSON.parse(require("fs").readFileSync(process.argv[1],"utf8")).name||""}catch(e){""}' \
             "$REPO/$candidate" 2>/dev/null)
    if [ "$name" = "$want" ]; then found="$candidate"; break; fi
  done <<EOF
$(find . -maxdepth 3 -name package.json -not -path '*/node_modules/*' 2>/dev/null | sed -e 's|^\./||' | sort)
EOF
  printf '%s' "$found"
}

# =============================================================================
# JOB 1 — PUBLISHED vs COMMITTED
# =============================================================================
printf '== npm stranger check — measured %s ==\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
printf 'Read-only. Every value below was measured just now; none is typed into this file.\n'
printf 'A row reading `unreachable` was NOT measured — do not substitute a remembered value.\n'
printf 'Flags are findings, not errors: this script always exits 0 once it has produced a report.\n'

printf '\n--- JOB 1: published npm record vs committed manifest ------------------------\n'
printf 'The published `version` row is part of the answer: npm versions are immutable, so\n'
printf 'corrected metadata can only reach a stranger attached to a NEW version number.\n'

for pkg in $PACKAGES; do
  manifest=$(locate_manifest "$pkg")
  committed_tbl="$SCRATCH/committed.tbl"
  published_tbl="$SCRATCH/published.tbl"
  : > "$committed_tbl"
  : > "$published_tbl"

  committed_ok=0
  if [ -n "$manifest" ] && [ -f "$REPO/$manifest" ]; then
    if node -p "$NODE_CANON" "$REPO/$manifest" > "$committed_tbl" 2>/dev/null; then
      committed_ok=1
    fi
  fi

  # Published side. npm runs with the scratch directory as its cwd — a stranger
  # has no checkout, and this also makes it impossible for npm to touch the
  # tree. `npm view` is a read: it fetches metadata and installs nothing.
  pub_state="unreachable"
  npm_out="$SCRATCH/npm.json"
  npm_err="$SCRATCH/npm.err"
  ( cd "$SCRATCH" && timeout "$NPM_MAX_TIME" npm view "$pkg" --json \
      --fetch-retries=0 \
      --fetch-timeout="$NPM_FETCH_MS" \
      --fetch-retry-maxtimeout="$NPM_FETCH_MS" ) > "$npm_out" 2> "$npm_err"
  npm_rc=$?

  if [ "$npm_rc" -eq 0 ] && [ -s "$npm_out" ]; then
    if node -p "$NODE_CANON" "$npm_out" > "$published_tbl" 2>/dev/null; then
      pub_state="ok"
    else
      pub_state="unparseable"
    fi
  elif grep -q 'E404' "$npm_err" 2>/dev/null; then
    pub_state="absent"
  fi

  printf '\n%s\n' "$pkg"
  if [ "$committed_ok" -eq 1 ]; then
    printf '  manifest  %s\n' "$manifest"
  else
    printf '  manifest  NOT FOUND — no package.json in this tree declares name %s\n' "$pkg"
  fi
  case "$pub_state" in
    ok)          printf '  registry  npm view %s --json  (read)\n' "$pkg" ;;
    absent)      printf '  registry  npm view %s --json  ->  E404, this name is not published\n' "$pkg" ;;
    unparseable) printf '  registry  npm view %s --json  ->  answered, but the body did not parse\n' "$pkg" ;;
    *)           printf '  registry  npm view %s --json  ->  unreachable (timed out or refused)\n' "$pkg" ;;
  esac

  for field in $FIELDS; do
    committed_val=""
    [ "$committed_ok" -eq 1 ] && committed_val=$(lookup "$committed_tbl" "$field")

    case "$pub_state" in
      ok)
        published_val=$(lookup "$published_tbl" "$field")
        if [ -z "$published_val" ]; then
          N_FLAG=$((N_FLAG + 1))
          row "$field" "$ST_FLAG" "$committed_val" ""
        elif [ "$published_val" = "$committed_val" ]; then
          N_OK=$((N_OK + 1))
          row "$field" "$ST_OK" "$committed_val" "$published_val"
        else
          N_FLAG=$((N_FLAG + 1))
          row "$field" "$ST_FLAG" "$committed_val" "$published_val"
        fi
        ;;
      absent)
        N_FLAG=$((N_FLAG + 1))
        row "$field" "$ST_FLAG" "$committed_val" "(not published)"
        ;;
      *)
        N_UNREACH=$((N_UNREACH + 1))
        row "$field" "$ST_UNK" "$committed_val" "unreachable"
        ;;
    esac
  done

  if [ "$committed_ok" -eq 0 ]; then
    printf '  note      the committed column above is empty because the manifest was not located.\n'
  fi
done

# =============================================================================
# JOB 2 — CROSS-CHANNEL DIGEST TRUTH
#
# Three independent channels carry the same sha256 of the standalone verifier:
# the file itself, the sidecar a downloader is told to check it against, and
# the digest the website serves to someone who never clones anything. If any
# two disagree, at least one audience is being handed a digest that does not
# describe the bytes it is supposed to describe. Nothing else on this estate
# compares all three. All three are derived here; none is written down.
# =============================================================================
printf '\n--- JOB 2: standalone verifier sha256, three channels -------------------------\n'

recomputed=""
if [ -f "$STANDALONE_REL" ]; then
  sum_line=$(sha256sum "$STANDALONE_REL" 2>/dev/null)
  candidate=$(first_field "$sum_line")
  is_digest "$candidate" && recomputed="$candidate"
fi

sidecar=""
if [ -f "$SIDECAR_REL" ]; then
  side_line=$(head -n 1 "$SIDECAR_REL" 2>/dev/null)
  candidate=$(first_field "$side_line")
  is_digest "$candidate" && sidecar="$candidate"
fi

served=""
served_state="unreachable"
served_body=$( cd "$SCRATCH" && curl -fsS --max-time "$CURL_MAX_TIME" "$SERVED_URL" 2>/dev/null )
if [ -n "$served_body" ]; then
  served_state="unparseable"
  candidate=$(first_field "$(printf '%s' "$served_body" | head -n 1)")
  if is_digest "$candidate"; then
    served="$candidate"
    served_state="ok"
  fi
fi

printf '  recomputed  %s\n' "$(show "$recomputed")"
printf '                $ sha256sum %s\n' "$STANDALONE_REL"
printf '  sidecar     %s\n' "$(show "$sidecar")"
printf '                $ head -n 1 %s\n' "$SIDECAR_REL"
if [ "$served_state" = "ok" ]; then
  printf '  served      %s\n' "$served"
else
  printf '  served      unreachable\n'
fi
printf '                $ curl -fsS --max-time %s %s\n' "$CURL_MAX_TIME" "$SERVED_URL"
printf '\n'

# The recomputed digest is the reference the other two channels are judged
# against. If it could not be produced, neither comparison was measured, and
# both rows say so rather than inventing a verdict.
if [ -z "$recomputed" ]; then
  N_UNREACH=$((N_UNREACH + 2))
  printf '  %-11s %-6s %s\n' 'sidecar' "$ST_UNK" \
    "not measured: could not recompute the digest from $STANDALONE_REL"
  printf '  %-11s %-6s %s\n' 'served' "$ST_UNK" \
    "not measured: no local reference digest to compare against"
else
  if [ -z "$sidecar" ]; then
    N_FLAG=$((N_FLAG + 1))
    printf '  %-11s %-6s %s\n' 'sidecar' "$ST_FLAG" \
      "no readable digest in $SIDECAR_REL"
  elif [ "$sidecar" = "$recomputed" ]; then
    N_OK=$((N_OK + 1))
    printf '  %-11s %-6s %s\n' 'sidecar' "$ST_OK" 'matches the recomputed digest'
  else
    N_FLAG=$((N_FLAG + 1))
    printf '  %-11s %-6s %s\n' 'sidecar' "$ST_FLAG" \
      'DIFFERS from the recomputed digest — the sidecar does not describe the file'
  fi

  if [ "$served_state" != "ok" ]; then
    N_UNREACH=$((N_UNREACH + 1))
    printf '  %-11s %-6s %s\n' 'served' "$ST_UNK" \
      'unreachable — the live digest was not measured this run'
  elif [ "$served" = "$recomputed" ]; then
    N_OK=$((N_OK + 1))
    printf '  %-11s %-6s %s\n' 'served' "$ST_OK" 'matches the recomputed digest'
  else
    N_FLAG=$((N_FLAG + 1))
    printf '  %-11s %-6s %s\n' 'served' "$ST_FLAG" \
      'DIFFERS from the recomputed digest — the site serves a stale or wrong digest'
  fi
fi

# =============================================================================
# verdict
# =============================================================================
N_ROWS=$((N_OK + N_FLAG + N_UNREACH))
printf '\n'
printf 'VERDICT: %d OK / %d FLAGGED / %d UNREACHABLE (of %d rows) — report only, nothing was changed.\n' \
  "$N_OK" "$N_FLAG" "$N_UNREACH" "$N_ROWS"
exit 0
