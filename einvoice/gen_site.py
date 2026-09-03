#!/usr/bin/env python3
"""Build the static per-rule reference site (``einvoice/www/rules/``).

For every rule the einvoice engine can fire, this writes ONE self-contained,
offline-openable HTML page at ``einvoice/www/rules/<RULE-ID>/index.html``. Each
page carries that rule's full English remediation-catalog entry: the rule id,
its title, what it requires, the EN 16931 BT/BG business terms it touches, the
XML location hint, the one-line fix, the engine severity, and the Schematron
provenance (source key + the verbatim official assert).

Each page is ALSO bilingual: the catalog's German ``title_de`` and ``fix_de``
are rendered alongside the English strings, each inside an element carrying the
correct ``lang="de"`` attribute (English stays canonical/primary, German is
additive). The German text is honestly labelled by its ``de_source``: an
official KoSIT assert text ("Amtlicher KoSIT-Text") vs. a clearly-marked
translation of the same BT/BG semantics ("Übersetzung") — a translation is
never presented as the official assert. Because EN and DE share ONE URL, we do
NOT emit ``<link rel=alternate hreflang>`` to nonexistent per-language URLs;
language is marked at the element level with ``lang=`` and the document stays
``lang="en"`` primary.

Per-page SEO metadata is derived from the same single source of truth: a
distinct ``<title>`` and ``<meta name=description>`` per rule, one absolute
``<link rel=canonical>`` built from the single :data:`BASE_URL` constant (a
documented placeholder bound at deploy, VHW.5), and one schema.org
``TechArticle`` JSON-LD block built with :func:`json.dumps` (every ``<`` in the
serialized JSON is replaced with ``\\u003c`` so it can never break out of the
``<script>`` element). VHW.3 made the surface INDEXABLE (it ships
``sitemap.xml`` + ``robots.txt``, and a noindexed surface with a sitemap would
be self-contradictory); T-VHCRAWL.1 then narrowed WHICH pages ask to be
indexed. The landing, the German landing, the compare / licensing / validate /
walkthrough / German-walkthrough pages and the rule index hub are
unconditionally indexable and unconditionally sitemapped. A per-rule page is
indexable only if it clears :data:`RULE_PAGE_DISTINCTIVENESS_FLOOR` AND is not
a collapsed near-twin of a sibling that clears it too (T-VHCRAWL.3's
:data:`RULE_PAGE_SIMILARITY_CEILING`); the rest
carry ``<meta name="robots" content="noindex,follow">`` and are left out of
``sitemap.xml``, while still being generated, linked and reachable. Both
decisions read the ONE predicate :func:`indexable_rule_ids`, so the meta and
the sitemap cannot disagree. The canonical ``<link>`` and every sitemap
``<loc>`` are built from the SAME :data:`BASE_URL`, so they can never disagree
either — and a noindexed page keeps its own self-referential canonical (a
cross-page canonical on top of noindex would be a conflicting signal).

Beyond the per-rule pages this generator also emits, from the same catalog:

* a LANDING page at ``www/index.html`` — plain-language what/who/on-ramp;
* a RULE INDEX HUB at ``www/rules/index.html`` — every rule grouped by family,
  reusing :func:`gen_rules_doc.family_of` and its ``FAMILY_LABELS`` (no second
  hand-authored copy of the family labels);
* a LICENSING page at ``www/licensing/index.html`` — dual-license terms that
  sell honestly (Apache-2.0 open source and free for everyone incl. closed-source
  embedding; an optional $29/$290 commercial license adds support and
  rule-corpus update notices) with a self-serve checkout sourced
  from the committed CHECKOUT_URL placeholder + hello@verifyhash.com contact
  (T-BUY.1, superseding the no-prices T-VHR.5 copy);
* ``www/sitemap.xml`` (landing + hub + every rule page) and ``www/robots.txt``
  (allow-all, with a ``Sitemap:`` line pointing at ``BASE_URL/sitemap.xml``).

Single source of truth — exactly like ``gen_rules_doc.py``: every per-rule
string is read from ``remediation_catalog.json`` via
:func:`einvoice.remediation.load_catalog`; nothing is authored from memory. The
catalog is fully populated (all fields present for every rule), so there is one
page per rule with NO omission branch: the set of generated page directories is
exactly ``set(einvoice.remediation.load_catalog().keys())``.

Self-containment (hard requirement): every catalog-derived string is escaped
through :func:`html.escape` before it reaches the markup — :func:`_h`
(quote=True) everywhere, and :func:`_ht` (quote=False, ``&``/``<``/``>`` still
escaped) for the handful of German text nodes whose catalogue wording quotes a
business-term name and must stay greppable against the catalogue — and the
only styling is one inline ``<style>`` block. There are NO external CSS/JS/CDN
references, no web fonts, no ``<script>``, no ``<img>``, no analytics — each
page opens offline with zero network requests.

Standard library only; no network.

    python3 gen_site.py            # (re)write einvoice/www/rules/<ID>/index.html
    python3 gen_site.py --check    # fail if any committed page is stale/missing/orphan
"""

from __future__ import annotations

import ast
import difflib
import hashlib
import html
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "einvoice"))

from einvoice import remediation as _remediation  # noqa: E402
# The engine-bundle manifest's "version" field is READ from the package —
# never hardcoded — so a version bump can't leave a stale manifest behind
# (test_web_bundle.py binds manifest["version"] to einvoice.__version__).
from einvoice import __version__ as _ENGINE_VERSION  # noqa: E402
# The version a READER can actually install, which is normally one release
# BEHIND the checkout (T-VHSITEVER.1). _ENGINE_VERSION answers "what is in
# this working tree"; _PUBLISHED_VERSION answers "what does `pip install
# verifyhash-einvoice` hand you", and every machine-readable surface that a
# search engine or an AI assistant quotes back at a stranger — the JSON-LD
# softwareVersion and the share-card facts line — MUST use the latter, or the
# page names a version its own install command cannot deliver. Single source
# of truth in published_version.py; nothing here restates the literal.
from published_version import PUBLISHED_VERSION as _PUBLISHED_VERSION  # noqa: E402,E501
# LIVE registries for the comparison page (T-VHCMP.1): every engine fact the
# compare page states (rule count, Peppol-subset size, report formats, exit
# codes) is read from these at render time — NO hand-typed figure in the
# template, so the page can never silently drift from the engine.
from einvoice import coverage as _coverage        # noqa: E402
from einvoice import cli as _cli                  # noqa: E402
from einvoice.report import REPORT_FORMATS as _REPORT_FORMATS  # noqa: E402
# The CII document root localname, read from the ONE dispatch seam
# (einvoice.validate) rather than hand-typed: the compare page states which
# input syntaxes the engine accepts, and that claim carries a
# data-claim="cii-root" attribute test_site.py binds back to this constant.
from einvoice.validate import CII_ROOT_LOCALNAME as _CII_ROOT  # noqa: E402
# Reuse the ONE family grouping + family-label source of truth (do NOT
# hand-author a second copy of the family labels — constitution §7 / VHW.3 AC5).
# family_of() classifies a rule id; FAMILY_LABELS holds the explanatory intro
# per family. Both are imported from gen_rules_doc — never re-authored here.
from gen_rules_doc import (  # noqa: E402
    FAMILY_LABELS as _FAMILY_LABELS,
    family_of as _family_of,
)
# The share-card renderer (T-VHSHARE.4). Standard library only — see
# og_card.py's module docstring for why a hand-authored stroke font in Python
# source is the whole "font stack" here.
import og_card as _og_card  # noqa: E402
# The attestation-backed capability payload `einvoice info --json` prints. The
# share card states a rule count and an engine version; BOTH are read from
# here at render time, so the card cannot outlive the numbers it advertises.
from einvoice import capabilities as _capabilities  # noqa: E402

# --------------------------------------------------------------------------- #
# The MINIMUM PYTHON VERSION the site is allowed to state — ONE value, derived  #
# from the package's own `requires-python`, never hand-typed at a page.         #
# --------------------------------------------------------------------------- #
# Every page that tells a reader which interpreter they need (the landing
# on-ramp, both walkthroughs, both validator fallbacks, and the JSON-LD
# operatingSystem string) renders _MIN_PYTHON. Before this was derived the file
# carried eight hand-typed copies of the fact and five of them had drifted to
# "3.10+", excluding readers on pinned enterprise images (Ubuntu 20.04 = 3.8,
# Debian 11 = 3.9, RHEL 8 = 3.8) whom the package actually supports.
# test_www_claims.py re-reads pyproject.toml at test time and fails on any page
# that states a different minimum.
PYPROJECT_TOML = os.path.join(HERE, "pyproject.toml")


def _min_python_from_pyproject(path=PYPROJECT_TOML):
    """Return the site's minimum-Python string (e.g. ``"3.8+"``).

    Reads `[project] requires-python` out of pyproject.toml with a regex
    rather than a TOML parser: this host is on 3.10, which has no `tomllib`,
    and the zero-dependency contract forbids `tomli`. Comment lines cannot
    match (`^\\s*requires-python` never matches a line whose first non-space
    character is `#`), and only the `>=X.Y` shape this project actually
    declares is accepted — anything else is a hard error rather than a
    silently wrong claim on five live pages.
    """
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    m = re.search(r'^\s*requires-python\s*=\s*"([^"]+)"', text, re.M)
    if not m:
        raise SystemExit("gen_site: no requires-python in %s" % path)
    spec = m.group(1).strip()
    floor = re.match(r"^>=\s*(\d+\.\d+)$", spec)
    if not floor:
        raise SystemExit(
            "gen_site: requires-python is %r; only a plain '>=X.Y' floor can "
            "be rendered as a minimum-version claim — teach "
            "_min_python_from_pyproject() the new shape before shipping it"
            % spec)
    return floor.group(1) + "+"


_MIN_PYTHON = _min_python_from_pyproject()
# The same value with the site's non-breaking space, for the prose that keeps
# "Python" and the number on one line.
_MIN_PYTHON_NBSP = "Python&nbsp;" + _MIN_PYTHON

# The generated site tree lives under einvoice/www/rules/<RULE-ID>/index.html.
SITE_DIR = os.path.join(HERE, "www")
RULES_DIR = os.path.join(SITE_DIR, "rules")

# The worked walkthrough page is emitted at the stable canonical path
# www/walkthrough/index.html. Its content is derived from the committed
# onboarding example under examples/01-missing-fields/ — the deliberately-broken
# invoice, the REAL engine report it produces (report.json, itself regenerated
# from the live engine by gen_examples.py and drift-guarded by test_examples.py),
# and the corrected invoice. Nothing on the page is authored from memory.
WALKTHROUGH_DIR = os.path.join(SITE_DIR, "walkthrough")

# The licensing page is emitted at the stable canonical path
# www/licensing/index.html (T-VHR.5). Same template contract as every other
# surface page: inline CSS only, no <script>, canonical from BASE_URL.
LICENSING_DIR = os.path.join(SITE_DIR, "licensing")

# The honest comparison page (T-VHCMP.1) is emitted at the stable canonical
# path www/compare/index.html. It answers the #1 German-ERP-developer
# evaluation question ("why not the free official KoSIT validator, or
# Mustangproject?") strictly factually: both alternatives are free, KoSIT is
# the official reference implementation, and this page concedes plainly where
# they do more (XSD schema validation, full Peppol BIS ecosystems, writing
# ZUGFeRD PDFs). ENGLISH-only by design (VHDE cap) — no /de/ variant. Every
# engine figure on the page is rendered from the live registries imported
# above and carries a data-claim attribute that test_site.py binds to the same
# registries (claims-drift guard).
COMPARE_DIR = os.path.join(SITE_DIR, "compare")

# The German-language product/quickstart page (T-VHDE.1) is emitted at the
# stable canonical path www/de/index.html. It is ORIGINAL German prose (what
# the tool is, the honest coverage story, install + validate + CI wiring) —
# NOT a translation of the English landing page, and there are deliberately NO
# per-rule German pages (the thin-content line: official German remediation
# text stays the vendored --lang de surface / the lang="de" islands on the
# per-rule pages). The page and the English landing carry hreflang alternates
# in BOTH directions.
DE_DIR = os.path.join(SITE_DIR, "de")
# The German-language worked walkthrough (T-VHDE.3) is emitted at the stable
# canonical path www/de/walkthrough/index.html. It mirrors the English
# render_walkthrough() over the SAME live-engine finding data (broken_xml,
# fixed_xml, report from _walkthrough_inputs()) but carries ORIGINAL German
# adoption prose — never a machine translation of the English page. The two
# walkthroughs carry hreflang alternates in BOTH directions.
DE_WALKTHROUGH_DIR = os.path.join(DE_DIR, "walkthrough")
# The German edition of the in-browser validator (T-VHDEV.1) at
# www/de/validate/index.html. It is ONE FILE: the engine bundle stays at
# www/validate/engine/ and the rule pages stay at www/rules/, and the
# German page reaches both through ../../ (see _VALIDATE_JS_STRINGS).
# Copying either tree under www/de/ is forbidden — test_site.py asserts
# www/de/validate/ holds exactly index.html.
DE_VALIDATE_DIR = os.path.join(DE_DIR, "validate")
# The German edition of the licensing page (T-VHDEV.3) at
# www/de/licensing/index.html. Same TERMS as the English page, in German:
# Apache-2.0 for everyone (closed-source embedding included, free), plus an
# OPTIONAL commercial license at the SAME published prices ($29 single
# developer / $290 vendor team) that buys support and prioritised
# rule-corpus update notices — never permission and never compliance. It is
# not a plain translation: beyond the English page's argument it also carries
# a German-only "Woher die Dateien kommen" provenance section. The TERMS,
# however, are identical in both editions: no German-only price, discount,
# deadline or urgency may ever appear here, and the empty-CHECKOUT_URL
# fallback renders in German rather than a dead or invented checkout link.
# The two licensing pages carry hreflang alternates in BOTH directions.
DE_LICENSING_DIR = os.path.join(DE_DIR, "licensing")

# ---------------------------------------------------------------------------
# In-browser validator ENGINE BUNDLE (T-VHWEB.1) — www/validate/engine/.
#
# A BYTE-IDENTICAL copy of every einvoice package module (.py) the validate
# path transitively imports PLUS the package's declared data files (see
# ENGINE_DATA_FILES below), plus a manifest.json (sorted file list, sha256
# per file, package version). The bundle is what the Pyodide page
# (T-VHWEB.2) loads to validate an invoice fully in the browser with zero
# install; the byte-identity drift guard in test_web_bundle.py means the
# browser can never run a stale or divergent engine.
#
# The module set is NOT hand-listed: :func:`engine_bundle_modules` traces
# import statements (via ``ast``, so function-level imports count too) from
# the seeds ``__init__`` + ``validate`` to a transitive closure over the
# package. As of T-VHWEB.1 that closure is every package module EXCEPT
# ``__main__`` (nothing in the closure imports it — it exists only for
# ``python -m einvoice``). Files are copied as raw BYTES — never re-encoded
# or rewritten — and the manifest is rendered with sort_keys, so emission is
# deterministic and the run-twice byte-identity check in test_site.py holds.
#
# DATA FILES (T-VHWHEEL.5). An import trace can only ever see ``.py`` files,
# so a pure-DATA dependency is structurally invisible to it and has to be
# DECLARED. ``remediation_catalog.json`` is exactly that: ``report._record()``
# relays each finding's ``title``/``fix_hint``/``terms``/``location`` from it,
# and ``remediation.default_catalog_path()`` resolves the copy sitting next to
# the package modules FIRST — which, once mounted, is
# ``/engine/einvoice/remediation_catalog.json``. Without it in the bundle the
# browser validator silently degrades to bare rule ids with no fix guidance
# (measured: engine/remediation_catalog.json -> 404 while manifest.json ->
# 200). It is emitted byte-identically and sha256-pinned like every module,
# and the Pyodide loader writes EVERY manifest entry to /engine/einvoice/
# with no extension filter — do not add one.
# ---------------------------------------------------------------------------
VALIDATE_DIR = os.path.join(SITE_DIR, "validate")
ENGINE_DIR = os.path.join(VALIDATE_DIR, "engine")
# The source package the bundle mirrors.
PKG_DIR = os.path.join(HERE, "einvoice")
# Trace roots: the package init (public API) + the validate module itself.
ENGINE_SEEDS = ("__init__", "validate")
# Non-.py package data the validate path reads at RUNTIME. Declared here
# because no import trace can discover it; each name is a file that must
# exist under PKG_DIR (the packaged copy, i.e. what the wheel ships).
# test_web_bundle.py pins this set: the manifest may carry .py files plus
# EXACTLY these names and nothing else.
ENGINE_DATA_FILES = ("remediation_catalog.json",)

EXAMPLE_DIR = os.path.join(HERE, "examples", "01-missing-fields")
EX_BROKEN = os.path.join(EXAMPLE_DIR, "broken.xml")
EX_FIXED = os.path.join(EXAMPLE_DIR, "fixed.xml")
EX_REPORT = os.path.join(EXAMPLE_DIR, "report.json")
# The example directory path as it appears in the report's ``source`` field and
# in the CLI commands shown on the page (relative to the package root).
EX_REL = os.path.relpath(EXAMPLE_DIR, HERE)

# ---------------------------------------------------------------------------
# BASE_URL — the ONE documented placeholder origin for the whole surface.
#
# It is a PLACEHOLDER, bound by the human/supervisor at deploy time (T-VHW.5,
# the human-gated deploy decision per constitution §6). The canonical <link>
# on every page AND every <loc> in sitemap.xml are built from THIS single
# constant, so canonical and sitemap can never disagree. robots.txt's Sitemap:
# line is likewise built from it.
#
#   HUMAN DEPLOY EDIT (one line): if the site is deployed somewhere other than
#   the placeholder below — a subdomain (https://einvoice.verifyhash.com), a
#   different subpath, or its own domain — change ONLY this one string (no
#   trailing slash) and re-run `python3 gen_site.py`. Everything downstream
#   (canonicals, sitemap, robots) follows automatically. See www/robots.txt.
#
# No live DNS is pointed and nothing is deployed by this generator; it only
# writes files under einvoice/www/.
BASE_URL = "https://verifyhash.com/einvoice"

# ---------------------------------------------------------------------------
# ANALYTICS BEACON (2026-09-03). MEASURED THAT DAY: only 8 of the 315 live pages
# on verifyhash.com carried the counter, and all 8 were hand-written top-level
# pages. Every one of the 307 pages this generator emits carried NONE —
# INCLUDING /einvoice/, the product's own indexable front door, which is listed
# in sitemap.xml. So the estate booked this property at "11 pageviews, 0
# referrals" and ranked work against that number, while 97.5% of the property
# was not instrumented at all. The zero was a fact about eight blockchain pages,
# not about the e-invoice product.
#
# Same origin and snippet as the rest of the estate, so the counts are
# comparable: stats.dankdev.com, async, no cookies, no PII.
#
# ⛔ DELIBERATELY NOT ON THE TWO WALKTHROUGH TEMPLATES. Those pages state, in
# their own generator comments, "No external CSS/JS/CDN/font/script —
# offline-openable", and the live site promises a reader can open this material
# "offline out of an archive folder in five years". An external beacon would
# make that claim false. Measurement does not outrank a published promise: the
# walkthroughs stay uninstrumented ON PURPOSE, and that is a known, chosen gap
# rather than an oversight. [REVIEW 2027-01-01]
_ANALYTICS = ('<script data-goatcounter="https://stats.dankdev.com/count"'
              ' async src="https://stats.dankdev.com/count.js"></script>')


# SITE_LASTMOD — the deterministic content-revision date emitted as <lastmod>
# on every sitemap <url>. It is a FIXED constant (never datetime.now()/today())
# so `gen_site.py` stays byte-for-byte reproducible and the regeneration-
# determinism check in test_site.py stays green. Hand-bump this ISO-8601 date
# whenever the rule surface (rule pages / landing / hub / walkthrough /
# licensing) materially changes, so crawlers see an accurate last-modified.
SITE_LASTMOD = "2026-07-22"

# SITE_NAME — the name of this surface as it is ALREADY written everywhere on
# it: the landing page's <h1>, the first breadcrumb crumb on every page, the
# "— einvoice" suffix carried by the <title> of every surface page, the Python
# package directory (einvoice/) and the distribution name
# (verifyhash-einvoice). It is deliberately NOT a new/marketing name invented
# for link previews: og:site_name must say what the site already calls itself.
SITE_NAME = "einvoice"

# ---------------------------------------------------------------------------
# Pyodide CDN pin (T-VHWEB.2) — the in-browser validator page's ONLY external
# resource, and it is NEVER fetched on page load: the generated
# www/validate/index.html injects this <script> dynamically, on an explicit
# button click, with the SRI integrity attribute below and
# crossorigin="anonymous". EXACT version pin (never @latest / a range) so the
# integrity hash can never silently stop matching.
#
# Pyodide is MPL-2.0, so it is deliberately NOT vendored into this repo (the
# vendoring policy is MIT/Apache/BSD only); only the URL + hash live here.
# The SRI hash below is the real sha384 of the pinned file, computed once at
# build time from the exact bytes jsDelivr serves for this immutable version:
#
#   curl -sS https://cdn.jsdelivr.net/pyodide/v314.0.2/full/pyodide.js \
#     | openssl dgst -sha384 -binary | openssl base64 -A
#
# To bump the version: change PYODIDE_VERSION, recompute the hash with the
# command above, paste it, re-run `python3 gen_site.py`. A mismatched hash
# makes the browser refuse to execute the script (that is the point).
# ---------------------------------------------------------------------------
PYODIDE_VERSION = "314.0.2"
PYODIDE_JS_URL = ("https://cdn.jsdelivr.net/pyodide/v%s/full/pyodide.js"
                  % PYODIDE_VERSION)
PYODIDE_INDEX_URL = ("https://cdn.jsdelivr.net/pyodide/v%s/full/"
                     % PYODIDE_VERSION)
PYODIDE_SRI = ("sha384-"
               "Y0xVpf8xnYY2wjyRPIe9ZRoE61jRI5ihohgCmZlml2k7pWtPdL7ebjaNml0Esgzg")
# Honest download figure shown on the load button: the pinned Pyodide runtime
# (pyodide.js ~19 KB + pyodide.asm.wasm ~9.6 MB + python_stdlib.zip ~2.5 MB +
# pyodide-lock.json ~0.1 MB) is ~12.2 MB of that. The engine bundle is the
# rest: ~1.5 MB since T-VHWHEEL.5 added the ~0.5 MB remediation_catalog.json
# (the traced .py closure alone is ~1.0 MB). Uncompressed that totals
# ~13.7 MB, so the page's rounded "~13 MB" is a runtime-dominated figure that
# still sits on the safe side of what a visitor actually pays: jsDelivr
# serves the runtime compressed, and the catalog is highly compressible JSON.
# Revisit this constant if the engine bundle ever grows past ~2 MB.
PYODIDE_APPROX_MB = 13

# CHECKOUT_URL — the ONE committed placeholder for the commercial-license
# self-serve checkout (T-BUY.1). It is intentionally EMPTY in the repo: no
# live payment link is committed. When empty, render_licensing() emits an
# HONEST fallback line ("Checkout opening shortly — email hello@verifyhash.com")
# instead of a dead/broken link. When the human/supervisor pastes the real
# hosted-checkout URL here (one line) and re-runs `python3 gen_site.py`, the
# licensing page renders a real "buy" button pointing at it. Nothing else in
# the page changes. This mirrors the BASE_URL placeholder discipline: one
# committed constant, bound at deploy, no secret and no live endpoint here.
CHECKOUT_URL = ""

# The single private commercial contact for license buyers (replaces the old
# public-GitHub-issue-only route). Kept as one constant so the generated page
# and any future copy stay in sync.
COMMERCIAL_EMAIL = "hello@verifyhash.com"

# ---------------------------------------------------------------------------
# DE_COMMANDS — every shell command shown on the German page (T-VHDE.1), each
# BYTE-IDENTICAL to a command the committed English docs already carry and
# test-pin (QUICKSTART.md is parsed and executed by test_quickstart.py;
# ci/README.md's recipe files are executed by test_ci_recipe.py). The German
# page NEVER invents a command: each tuple is (command, doc-relative-path) and
# test_site.py asserts the command string appears verbatim BOTH in that doc and
# on the rendered German page — so a command edit in the docs that is not
# mirrored here (or vice versa) fails the guard.
# ---------------------------------------------------------------------------
#
# CONSOLE-SCRIPT PRIMACY (T-VHERG.10): the first-use section teaches the
# INSTALLED entry point `einvoice …`, because the install line this page shows
# is `python3 -m pip install verifyhash-einvoice` and the wheel ships the
# `einvoice` package only — no `einvoice.py` wrapper and no `examples/` tree
# (see pyproject.toml `packages = ["einvoice"]`). A reader who pip-installs and
# then copies `python3 einvoice.py …` gets "No such file or directory", so the
# checkout form survives in exactly ONE place, next to DE_CHECKOUT_NOTE, which
# says in German where those files come from. test_site.DE_CONSOLE_SCRIPT_PRIMACY
# pins that ordering so it cannot silently regress.
DE_COMMANDS = (
    ("python3 -m pip install verifyhash-einvoice",
     os.path.join("ci", "README.md")),
    ("einvoice validate --profile xrechnung invoice.xml", "QUICKSTART.md"),
    ("einvoice validate --profile xrechnung broken.xml", "QUICKSTART.md"),
    ("einvoice --explain BR-DE-15 --lang=de", "QUICKSTART.md"),
    ("einvoice validate --json --profile xrechnung broken.xml",
     "QUICKSTART.md"),
    ("python3 einvoice.py validate --profile xrechnung "
     "examples/01-missing-fields/fixed.xml", "QUICKSTART.md"),
    ("python3 -m pip install ./third_party/einvoice",
     os.path.join("ci", "README.md")),
    ("sh third_party/einvoice/ci/validate-invoices.sh invoices/",
     os.path.join("ci", "README.md")),
)

# The ONE German sentence that keeps the repository-checkout form honest: it
# names the context in which `python3 einvoice.py …` is the right answer
# (working from a checkout, air-gapped, pinning an exact tree) AND states that
# the `examples/` fixtures are repository files, not wheel contents. Rendered
# verbatim immediately before the single checkout command; test_site asserts
# both the adjacency and the "not in the wheel" claim.
DE_CHECKOUT_NOTE = (
    "Aus einem <strong>Repository-Checkout</strong> &mdash; air-gapped, oder "
    "wenn Sie einen exakten Stand pinnen wollen &mdash; l&auml;uft derselbe "
    "Code auch ganz ohne Installation, direkt &uuml;ber den Wrapper im "
    "<code>einvoice/</code>-Verzeichnis. Beachten Sie: dieser Wrapper und die "
    "Beispieldateien unter <code>examples/</code> liegen nur im Repository "
    "und sind <strong>nicht im Paket <code>verifyhash-einvoice</code> "
    "enthalten</strong> &mdash; das Wheel enth&auml;lt ausschlie&szlig;lich "
    "den Validator."
)

# ---------------------------------------------------------------------------
# LANDING_CLAIMS (T-VHTRUTH.4) — the machine-checkable pairing between the two
# LANDING pages: the English www/index.html and the German www/de/index.html.
#
# THE BUG CLASS THIS CLOSES. This lane has shipped TWO false limitation claims
# to prospective buyers — the "no UBL CreditNote support" denial and "noch nicht
# auf PyPI" — and BOTH survived every internal test, because each was a NEGATIVE
# claim that existed only in German prose. A sentence with no English
# counterpart cannot be contradicted by any English-side assertion, so no test
# could see it. The German landing page carries most of this lane's limitation
# prose (no XSD validation, the KoSIT-vendored Peppol subset, zero
# dependencies, green != rechtsverbindlich konform), which is exactly where a
# new asymmetry appears unnoticed after a German rewrite.
#
# THE FIX IS STRUCTURAL. Every limitation / capability claim on either landing
# page is emitted through :func:`_claim`, which wraps it in the same
# ``<span data-claim="…">`` convention :func:`render_compare` already uses for
# its engine figures, and the SLUG is the pairing key: an EN claim and its DE
# twin carry the SAME slug. ``test_de_claim_parity.py`` then compares the two
# pages' slug SETS in both directions — an identity comparison, not a prose
# heuristic — so a German claim with no English twin (or an English claim the
# German page silently dropped) fails loudly instead of shipping unread.
# Genuinely locale-specific claims stay legal, but must be declared in that
# test's LOCALE_ONLY_CLAIMS allowlist with a written per-entry reason.
#
# Each value below is the one-line description of what the slug asserts. It is
# documentation for the next editor AND the registry the parity test binds to:
# a slug emitted on a landing page but absent here, or registered here but no
# longer emitted anywhere, is a failure.
# ---------------------------------------------------------------------------
LANDING_CLAIMS = {
    # --- claims that MUST appear on both landing pages ---------------------
    "zero-deps":
        "runs on the Python 3 standard library alone: no lxml, no Java, no "
        "Saxon, no Schematron toolchain, no network access",
    "no-xsd":
        "structural XSD/schema validation is NOT performed — business rules "
        "only",
    "peppol-subset":
        "only the 21 PEPPOL-EN16931-R* rules KoSIT vendors inside the "
        "official XRechnung artifact are implemented; this is NOT Peppol BIS "
        "Billing 3.0 support",
    "green-not-legal-conformance":
        "a green result means 'no implemented fatal rule fired', NOT "
        "'certified legally conformant'",
    "tautology-exclusions":
        "BR-CO-05..BR-CO-08 ship as literal test=\"true()\" tautologies in "
        "the CEN artifacts, so they can never fire and cannot be "
        "differentially proven",
    "creditnote-validated":
        "a UBL 2.1 CreditNote (root CreditNote-2:CreditNote) IS validated, "
        "through the same EN 16931 engine as an Invoice (the first shipped "
        "falsehood — an affirmation, kept paired so its denial cannot return)",
    "pypi-published":
        "the distribution IS published on PyPI as verifyhash-einvoice (the "
        "second shipped falsehood, likewise kept paired)",
    "invoice-never-uploaded":
        "the in-browser validator never uploads the invoice; only the "
        "WebAssembly runtime is fetched, after an explicit click",
    "batch-and-fail-on":
        "CI-policy ergonomics, one slug for the pair: `validate-batch "
        "<dir|glob>` grades a whole directory tree (or glob) into ONE "
        "aggregate verdict — an aggregate shape that exists for json, junit "
        "and text only — and `--fail-on=fatal|warning|information` moves the "
        "severity at which the exit code turns non-zero, so a team adopting "
        "the checker over an existing archive picks its own gate height "
        "instead of inheriting ours. Stated with its load-bearing limit: a "
        "corpus is gated FILE-BY-FILE, because `--baseline` is refused on "
        "`validate-batch` (exit 2) — see cli.py's baseline dispatch guard",
    "conformance-receipt":
        "the conformance receipt, one slug for the pair: `einvoice receipt "
        "<invoice.xml>` emits a compact deterministic JSON document pinning "
        "WHICH invoice bytes were graded (`input_sha256`), under which "
        "profile and which engine version, to what verdict and with which "
        "fatal rule ids fired, wrapped with a `content_sha256` taken over "
        "its own canonical body — and `einvoice receipt --verify "
        "<receipt.json>` recomputes and compares that digest in ONE offline "
        "command, no server, nothing uploaded. Stated with the limits that "
        "make it honest: it is tamper-EVIDENT only, because `content_sha256` "
        "covers the BODY and is not part of its own pre-image, so a "
        "coordinated body-and-hash rewrite verifies clean (remedy: an "
        "external anchor, or re-running validation on the original bytes — "
        "RECEIPT-VERIFICATION.md, checkout-only, never linked); it is a "
        "record and not a certificate of any kind; and it carries no "
        "wall-clock time by default, which is what makes it byte-reproducible",
    "german-html-report":
        "the German archivable conformance report, one slug for the two "
        "flags that make it: `einvoice validate --profile xrechnung "
        "--lang de --format html <invoice.xml>` writes ONE self-contained "
        "HTML document — inline <style>, no script, no image, no web font, "
        "no CDN, no tracker, no wall-clock timestamp — so it still renders "
        "offline out of an archive folder years later and two runs over the "
        "same invoice are byte-identical; and `--lang de` renders it AS a "
        "German document: German title, headings, status banner and labels, "
        "`<html lang=\"de\">`, and on every finding a German rule TITLE and "
        "a German `Behebung` FIX INSTRUCTION. It carries a provenance "
        "footer — engine version, asserted rule count, and the full 64-hex "
        "attestation digest, never abbreviated — read from the same payload "
        "`einvoice info --json` prints, so the RECIPIENT can recompute the "
        "numbers on their own installation instead of trusting ours. "
        "Stated with the coverage that makes it honest, and the two counts "
        "must never be flattened into one: EXACTLY 50 of the 297 rules "
        "carry the OFFICIAL KoSIT German assert text (`message_de`, the "
        "catalog entries with `de_source == \"kosit\"`), and a finding "
        "outside that set keeps its authoritative English sentence VISIBLY "
        "marked `[en]` rather than machine-translated; German rule TITLES "
        "and FIX HINTS exist for all 297, and the document marks PER RULE "
        "whether that German is official KoSIT wording or a translation "
        "this project wrote (README.md's `--lang` section, EXIT-CODES.md)",
    "pdf-container-input":
        "a ZUGFeRD 2.x / Factur-X hybrid PDF is accepted DIRECTLY as input to "
        "`einvoice validate` (and to `validate-batch`): the embedded "
        "`rsm:CrossIndustryInvoice` attachment is extracted by "
        "`einvoice.pdf_container` using the Python standard library ALONE "
        "(no PyPDF, no Ghostscript, no network) and graded by the identical "
        "`rules.ALL_RULES` core, the same `--profile` values and the same "
        "exit codes a raw CII `.xml` gets — one engine, two packagings, NOT "
        "a second engine. The limits are part of the claim and may never be "
        "dropped from either page: the extractor reads the CLASSIC PDF "
        "layout only, so an encrypted PDF (`/Encrypt`), a cross-reference-"
        "stream / object-stream file (PDF 1.5+ with no classic `trailer`), a "
        "truncated file and an unknown stream filter are REFUSED with exit "
        "code 3, the literal token `unsupported-container` and one line "
        "naming the concrete cause — never a guess and never a false 0; only "
        "the FIRST embedded invoice file specification is read; and the "
        "`FX-CONTAINER-*` checks grade the PACKAGING, not the invoice, and "
        "surface in the report surface / `validate-batch` / `validate "
        "--format <fmt>`, not in single-file `validate`'s default text "
        "output or its `--json` (QUICKSTART.md \"PDF invoices\" section, "
        "QUICKSTART.de.md section 3, EXIT-CODES.md)",
    "project-config-file":
        "project-level configuration, the capability that stops a team's "
        "conformance policy from drifting between CI, the pre-commit hook "
        "and a developer's shell: a `.einvoice.toml` in the project root — "
        "or a `[tool.einvoice]` table in the `pyproject.toml` the repo "
        "already has — sets the defaults for EXACTLY three keys, `format`, "
        "`fail-on` and `lang` (einvoice/config.py's RECOGNIZED_KEYS, which "
        "is literally `(\"fail-on\", \"format\", \"lang\")`), so the "
        "repository owns the policy once instead of every caller retyping "
        "it; and `einvoice --show-config` prints the resolved value of each "
        "key TOGETHER WITH WHERE IT CAME FROM (`flag` / the config filename "
        "/ `default`) while reading no invoice and running no validation. "
        "Four limits are load-bearing and may not be dropped from either "
        "page, because a reader who guesses any of them wrong loses an hour: "
        "(i) when BOTH files exist `.einvoice.toml` WINS OUTRIGHT — the "
        "`pyproject.toml` table is not merged and not even consulted, so a "
        "broken table beside a good `.einvoice.toml` changes nothing "
        "(test_config_file.py's EinvoiceTomlBeatsPyproject); (ii) the config "
        "layer is the `einvoice` CONSOLE SCRIPT only — the "
        "`einvoice.report` entry point never imports einvoice.config and so "
        "reads no config file and no `[tool.einvoice]` table, which matters "
        "because the recommended `--baseline` capture runs on exactly that "
        "entry point; (iii) a misconfigured file (unknown key, non-string "
        "value, unparseable file) is a usage error, exit 2, never a silent "
        "fallback to the built-in defaults; (iv) an explicit command-line "
        "flag still overrides the file — precedence is flag > config file > "
        "built-in default (README.md's `--show-config` entry, QUICKSTART.md "
        "section 6, EXIT-CODES.md; pinned by test_config_file.py and "
        "test_show_config.py)",
    "baseline-regression-gate":
        "REGRESSION-GATE mode, the CI capability the 'ergonomics + CI' "
        "argument actually rests on: `einvoice validate --baseline "
        "<prev-report.json> --profile <p> <invoice.xml>` validates the "
        "invoice now, diffs the findings against a JSON report captured "
        "earlier, and turns the exit code non-zero ONLY on a violation that "
        "is NEW since that baseline (exit 0 = nothing got worse, exit 1 = at "
        "least one new fatal, and the `einvoice-conformance-diff/v1` "
        "document with its `new_violations` / `resolved_violations` arrays is "
        "printed either way). That is what lets a team switch the checker on "
        "over an invoice archive that already fails without a red build on "
        "day one. The RECOMMENDED capture is `python3 -m einvoice.report "
        "--profile <p> --format json <invoice.xml>`, because that entry "
        "point records `profile` in the report it writes — a `validate "
        "--json` capture records none, and a baseline that declares no "
        "profile still diffs but can only print one `note:` line on stderr "
        "saying the profile could not be checked; the exit-2 refusal is "
        "simply unavailable (EXIT-CODES.md). The capture exits 1 on a "
        "failing invoice "
        "and still writes the report; that non-zero capture exit is the "
        "expected outcome, not a failure. Capture and gate must name the "
        "SAME `--profile`: a mismatch is a hard exit-2 refusal naming both "
        "profiles, because the two rule sets would grade a flag change as a "
        "regression. Two limits are load-bearing and may not be dropped from "
        "either page: (i) the diff TOLERATES pre-existing fatals BY DESIGN, "
        "so a green `--baseline` run means 'nothing got worse', never 'this "
        "invoice conforms' — a baseline is a MIGRATION tool, not a "
        "conformance verdict, and the conformance verdict is the same run "
        "WITHOUT the flag; (ii) it diffs ONE invoice against ONE stored "
        "report, so `validate-batch --baseline` is REFUSED with exit 2 "
        "(`error: --baseline diffs one invoice against one stored report and "
        "is only valid for validate`) and a legacy corpus is therefore gated "
        "FILE-BY-FILE in a CI loop, one stored report per invoice — there is "
        "no single call that freezes a whole archive. Complements, and never "
        "contradicts, the `batch-and-fail-on` claim, which states the same "
        "file-by-file limit from the batch side (EXIT-CODES.md's "
        "`--baseline` section, README.md; pinned by test_report_diff.py and "
        "test_report_diff_golden.py)",
    # --- deliberately single-locale (declared in the parity allowlist) -----
    "no-german-rule-pages":
        "DE only: there are deliberately no per-rule German pages; the "
        "German text lives on each rule page and under --lang de",
    "receiver-validator-still-required":
        "DE only: run your receiver's official validator before actually "
        "submitting — this tool is the fast pre-check",
    "no-external-entity-resolution":
        "EN only: no external entity and no external DTD is ever resolved, "
        "so XXE reads and fetches nothing",
}


def _claim(slug, inner_html):
    """Wrap already-rendered HTML in the site-wide ``data-claim`` convention.

    Identical attribute contract to the engine figures :func:`render_compare`
    emits (``<span data-claim="…">…</span>``); here the slug pairs an English
    landing claim with its German twin. The slug MUST be registered in
    :data:`LANDING_CLAIMS`, so a typo raises at render time instead of quietly
    producing an unpaired claim.
    """
    if slug not in LANDING_CLAIMS:
        raise KeyError(
            "unregistered landing claim slug %r — register it in "
            "LANDING_CLAIMS and give its EN/DE twin the SAME slug (or declare "
            "it locale-only in test_de_claim_parity.LOCALE_ONLY_CLAIMS)"
            % (slug,))
    return '<span data-claim="%s">%s</span>' % (slug, inner_html)


# The one and only stylesheet: inline, tiny, no external references.
_STYLE = """
:root { color-scheme: light dark; }
* { box-sizing: border-box; }
body { font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
  line-height: 1.5; margin: 0; padding: 2rem 1rem; color: #1f2328;
  background: #ffffff; }
main { max-width: 46rem; margin: 0 auto; }
a { color: #0969da; }
a:hover { text-decoration: none; }
.crumb { color: #57606a; font-size: .8rem; text-transform: uppercase;
  letter-spacing: .04em; margin: 0 0 .5rem; }
.crumb a { color: inherit; text-decoration: none; }
.crumb a:hover { text-decoration: underline; }
.lead { font-size: 1.05rem; color: #24292f; }
.fam { margin: 2rem 0 0; }
.fam h2 { font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 1.25rem; margin: 0 0 .2rem; }
.fam .intro { color: #57606a; font-size: .92rem; margin: 0 0 .6rem; }
ul.rules { list-style: none; padding: 0; margin: 0; display: grid;
  gap: .3rem; }
ul.rules code { font-size: .85em; }
.toc { columns: 2; column-gap: 2rem; font-size: .95rem; }
.onramp { border: 1px solid #d0d7de; border-radius: .6rem; padding: 1rem 1.2rem;
  margin: 1.5rem 0; }
.onramp h2 { margin-top: 0; }
.page-cta { border: 1px solid #d0d7de; border-radius: .6rem;
  padding: .9rem 1.1rem; margin: 1.75rem 0 0; font-size: .95rem; }
.page-cta p { margin: 0 0 .5rem; color: #57606a; }
.page-cta ul.rules { gap: .45rem; }
h1 { font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 1.9rem; margin: 0; }
.title { font-size: 1.15rem; margin: .35rem 0 .3rem; color: #24292f; }
.title-de { font-size: 1.05rem; margin: 0 0 .35rem; color: #57606a; }
.prov-de { font-size: .78rem; color: #57606a; margin: 0 0 1.5rem; }
[lang="de"] { }
.sev { display: inline-block; font-size: .8rem; font-weight: 700;
  padding: .1rem .5rem; border-radius: .5rem; border: 1px solid #d0d7de; }
dl { display: grid; grid-template-columns: max-content 1fr; gap: .55rem 1rem;
  margin: 0; }
dt { font-weight: 700; color: #57606a; }
dd { margin: 0; }
code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  background: #f6f8fa; padding: .1rem .3rem; border-radius: .3rem;
  font-size: .92em; overflow-wrap: anywhere; }
pre { background: #f6f8fa; border: 1px solid #d0d7de; border-radius: .5rem;
  padding: .7rem .9rem; overflow-x: auto; font-size: .82rem; line-height: 1.5;
  margin: .6rem 0; }
pre code { background: none; padding: 0; overflow-wrap: normal;
  white-space: pre; }
.assert { border-left: 3px solid #d0d7de; padding-left: .8rem; margin: 0;
  color: #24292f; }
.terms code { margin-right: .3rem; }
footer { color: #57606a; font-size: .8rem; margin-top: 2.5rem;
  border-top: 1px solid #d0d7de; padding-top: 1rem; }
@media (max-width: 480px) {
  dl { grid-template-columns: 1fr; gap: .15rem 0; }
  dl dt { margin-top: .55rem; }
  dl dt:first-child { margin-top: 0; }
}
@media (prefers-color-scheme: dark) {
  body { color: #e6edf3; background: #0d1117; }
  .title, .assert, dd, .lead { color: #e6edf3; }
  .crumb, dt, footer, .title-de, .prov-de, .fam .intro { color: #8b949e; }
  code { background: #161b22; }
  pre { background: #161b22; border-color: #30363d; }
  .sev, .assert, footer, .onramp, .page-cta { border-color: #30363d; }
  .page-cta p { color: #8b949e; }
  a { color: #4493f8; }
}
""".strip()


# Absolute canonical/sitemap URL builders — all derived from the SINGLE
# BASE_URL constant so canonical <link> and sitemap <loc> can never disagree.
def _url_landing():
    """Absolute URL of the landing page (BASE_URL root)."""
    return BASE_URL + "/"


def _url_hub():
    """Absolute URL of the rule index hub."""
    return BASE_URL + "/rules/"


def _url_rule(rule_id):
    """Absolute URL of one rule page (distinct by rule id)."""
    return BASE_URL + "/rules/" + rule_id + "/"


def _url_walkthrough():
    """Absolute URL of the worked 'failing CI to fixed invoice' walkthrough."""
    return BASE_URL + "/walkthrough/"


def _url_licensing():
    """Absolute URL of the licensing (dual-license terms) page."""
    return BASE_URL + "/licensing/"


def _url_compare():
    """Absolute URL of the honest KoSIT/Mustangproject comparison page."""
    return BASE_URL + "/compare/"


def _url_validate():
    """Absolute URL of the in-browser validator page (T-VHWEB.2)."""
    return BASE_URL + "/validate/"


def _url_de():
    """Absolute URL of the German-language product/quickstart page."""
    return BASE_URL + "/de/"


def _url_de_walkthrough():
    """Absolute URL of the German-language worked walkthrough."""
    return BASE_URL + "/de/walkthrough/"


def _url_de_validate():
    """Absolute URL of the German edition of the browser validator."""
    return BASE_URL + "/de/validate/"


def _url_de_licensing():
    """Absolute URL of the German edition of the licensing page."""
    return BASE_URL + "/de/licensing/"


def _url_sitemap():
    """Absolute URL of the sitemap (used only in robots.txt)."""
    return BASE_URL + "/sitemap.xml"


# GitHub repo home of this subproject — the free on-ramp the landing links to.
# These are plain anchor targets (navigated on click), NOT resources the page
# fetches, so they do not break offline-openability; they are also not .css/.js.
_REPO_URL = "https://github.com/verifyhash/verifyhash"
_REPO_README = _REPO_URL + "/blob/main/einvoice/README.md"
_REPO_CI = _REPO_URL + "/tree/main/einvoice/ci"
_REPO_ACTION = _REPO_URL + "/tree/main/einvoice/action"
_REPO_COVERAGE = _REPO_URL + "/blob/main/einvoice/COVERAGE.md"
_REPO_SECURITY = _REPO_URL + "/blob/main/einvoice/SECURITY.md"
_REPO_REMEDIATION = _REPO_URL + "/blob/main/einvoice/remediation_catalog.json"
_REPO_PROVE = _REPO_URL + "/blob/main/einvoice/prove.py"
_REPO_LICENSE = _REPO_URL + "/blob/main/LICENSE"
_REPO_NOTICE = _REPO_URL + "/blob/main/einvoice/NOTICE"
_REPO_ISSUES = _REPO_URL + "/issues"

# Honest, human-visible German-provenance labels keyed by the catalog's
# ``de_source``. 'kosit' => the German is the official KoSIT assert text;
# 'translation' => a clearly-labelled translation of the same BT/BG semantics.
# A translation is NEVER presented as the official assert (constitution §7).
_DE_NOTE = {
    "kosit": ("Deutsche Fassung: Amtlicher KoSIT-Text "
              "(official KoSIT assert text)."),
    "translation": ("Deutsche Fassung: Übersetzung der gleichen "
                    "BT/BG-Semantik (translation — not the official assert)."),
}
# The provenance token each de_source must surface (asserted by the test).
_DE_TOKEN = {"kosit": "Amtlicher KoSIT-Text", "translation": "Übersetzung"}

# German-only variant of _DE_NOTE for the German walkthrough's finding cards,
# where an English parenthetical would be noise. Same vocabulary (_DE_TOKEN's
# two tokens) and the same discipline, but split per FIELD, because a finding
# card shows BOTH the title and the fix hint and their provenance differs:
# for a 'kosit' rule the catalog's title_de is the KoSIT <sch:assert> text
# verbatim while fix_de is project-authored around it (the same distinction
# einvoice.report.GERMAN_PROVENANCE['de'] draws for `--explain --lang de`).
# The "" key covers a catalog entry with no German at all — the card then falls
# back to the engine's English strings and must SAY so rather than imply German.
_DE_NOTE_WALK = {
    "kosit": ("Deutsche Fassung: Titel = Amtlicher KoSIT-Text, wortgleich aus "
              "dem offiziellen XRechnung-Schematron; Korrekturhinweis = "
              "Übersetzung dieses Projekts."),
    "translation": ("Deutsche Fassung: Übersetzung dieses Projekts — für "
                    "diese Regel liefert das KoSIT-Artefakt keinen amtlichen "
                    "deutschen Text."),
    "": ("Keine deutsche Fassung im Katalog — Titel und Korrekturhinweis "
         "stehen oben unverändert auf Englisch."),
}


# ---------------------------------------------------------------------------
# PER-RULE SYNTAX BINDING (T-VHRULE.1)
# ---------------------------------------------------------------------------
#
# THE GAP THIS CLOSES. XRechnung has two official syntaxes. A rule page used to
# answer "does this rule apply to MY invoice?" for exactly one of them, silently:
# it published a Location hint that is a UBL path on 294 of the 297 rules and
# never named a syntax at all, so a developer holding a ZUGFeRD / Factur-X
# (UN/CEFACT CII) document could not tell whether the rule was theirs.
#
# WHERE THE ANSWER COMES FROM — AND WHERE IT DOES NOT. ``remediation_catalog``
# .json, the catalog every rule page renders from, has NO syntax field. The
# generated, committed export ``einvoice/export/rules.json`` (built by
# gen_export.py from coverage_matrix.json, which in turn is built from the
# vendored official Schematron artifacts) does: per rule ``syntax`` ("both" /
# "ubl" / "cii") and ``bindings`` carrying, per syntax, the ``suite`` and
# ``version`` of the artifact the binding is differentially proven against.
# That export is joined here on rule id. NOTHING per-syntax is synthesised:
# there is no per-rule CII XPath anywhere in this repository, so the pages say
# so in words instead of inventing one.
EXPORT_RULES_JSON = os.path.join(HERE, "export", "rules.json")


def _load_export_rules():
    """Map ``rule_id -> export entry`` from the committed export/rules.json."""
    with open(EXPORT_RULES_JSON, "r", encoding="utf-8") as fh:
        doc = json.load(fh)
    return {r["id"]: r for r in doc.get("rules", [])}


# Loaded once: a pure read of a committed generated file, so render_page()
# stays deterministic (test_site.py regenerates every page in memory and
# asserts byte equality with the tree).
_EXPORT_RULES = _load_export_rules()


# ---------------------------------------------------------------------------
# SYNTAX-BINDING COVERAGE FIGURES — ONE derivation, BOTH languages
# ---------------------------------------------------------------------------
#
# The English landing carries a section titled "Reproduce these numbers
# yourself" whose opening sentence is "nothing here is a hand-typed figure".
# Directly above it, the syntax-binding sentence used to hand-type
# the proven/total pairs for both syntaxes as four decimal literals. Both
# halves of every one of those four integers are already in committed JSON in
# this directory, so the honest fix is to read them:
#
#   syntax_binding_catalog.json -> ["accounting"]["ubl"|"cii"]["total"]
#       the DENOMINATORS: how many syntax-binding asserts (UBL-CR-*/UBL-DT-*/
#       UBL-SR-* and CII-DT-*/CII-SR-*) the two official CEN artifacts carry.
#   known_open_audit.json -> ["entries"]
#       the SUBTRAHENDS: the machine-listed known-open asserts, one entry per
#       assert, each carrying the syntax it belongs to in its "binding" field.
#       (The file's top-level ["counts"] is a split by *class*
#       — needs-general-xpath / needs-external-codelist — NOT by syntax, so
#       the per-syntax split has to come from the entries themselves.)
#
# proven = total - known_open, per syntax. Nothing here is a literal, and both
# the English and the German landing render from this ONE value, so the two
# pages cannot drift apart or away from the artifacts.
SYNTAX_BINDING_CATALOG_JSON = os.path.join(HERE, "syntax_binding_catalog.json")
KNOWN_OPEN_AUDIT_JSON = os.path.join(HERE, "known_open_audit.json")

# The two ``binding`` values known_open_audit.json uses, mapped to the
# syntax_binding_catalog.json accounting key they subtract from.
_KNOWN_OPEN_BINDINGS = {"UBL": "ubl", "CII": "cii"}


def _load_syntax_binding_coverage():
    """The four syntax-binding integers, derived from committed JSON.

    Returns a dict with ``ubl_total``/``ubl_open``/``ubl_proven`` and the CII
    triple, plus ``open_total``. Raises rather than guessing if either file
    has drifted into a shape this derivation would silently mis-read.
    """
    with open(SYNTAX_BINDING_CATALOG_JSON, "r", encoding="utf-8") as fh:
        catalog = json.load(fh)
    with open(KNOWN_OPEN_AUDIT_JSON, "r", encoding="utf-8") as fh:
        audit = json.load(fh)

    accounting = catalog["accounting"]
    entries = audit["entries"]
    if not isinstance(entries, list):
        raise ValueError(
            "known_open_audit.json['entries'] is %s, expected a list of "
            "per-assert entries" % type(entries).__name__)

    open_counts = {key: 0 for key in _KNOWN_OPEN_BINDINGS.values()}
    for entry in entries:
        binding = entry.get("binding")
        key = _KNOWN_OPEN_BINDINGS.get(binding)
        if key is None:
            raise ValueError(
                "known_open_audit.json entry %r has binding %r, which is not "
                "one of %s — the per-syntax split cannot be derived"
                % (entry.get("id"), binding,
                   sorted(_KNOWN_OPEN_BINDINGS)))
        open_counts[key] += 1

    figures = {"open_total": len(entries)}
    for key in ("ubl", "cii"):
        total = int(accounting[key]["total"])
        known_open = open_counts[key]
        if not 0 <= known_open <= total:
            raise ValueError(
                "%s known-open count %d is not within its total %d"
                % (key.upper(), known_open, total))
        figures[key + "_total"] = total
        figures[key + "_open"] = known_open
        figures[key + "_proven"] = total - known_open
    return figures


# Loaded once at import, like _EXPORT_RULES above: a pure read of committed
# generated files, so render_page() stays deterministic and test_site.py's
# byte-equality regeneration still holds.
_SYNTAX_BINDING = _load_syntax_binding_coverage()

# HOW THE TWO SYNTAXES ARE SPELLED ON A RULE PAGE, AND WHY THE HYPHENS.
# The site's comparison page names them "UBL 2.1 Invoice / CreditNote" and
# "UN/CEFACT CII"; these pages join the words with hyphens instead, and that is
# a deliberate, load-bearing choice rather than a typo:
#
#   rule_page_distinctiveness() below scores a page by how many of its visible
#   tokens are RARE across the 297-page family (document frequency <= 29), and
#   indexable_rule_ids() indexes only pages scoring >= 30. Today the bare
#   tokens "ubl" (4 pages) and "cii" (5 pages) are rare — they come from rule
#   TITLES such as BR-CL-06's "restriction of UNTDID 2005 (UBL) / UNTDID 2475
#   (CII)". Printing either bare word on every page would push both document
#   frequencies to ~297, i.e. STRIP two distinctive tokens from BR-CL-06,
#   whose score is exactly 30 — flipping a currently-indexed page to
#   noindex and rewriting sitemap.xml as a side effect of a wording choice.
#   Keeping "UBL" and "CII" inside the single tokens "ubl-2.1" and
#   "un/cefact-cii" leaves every existing document frequency untouched, so the
#   crawl curation is byte-identical before and after this feature.
#
# Retuning the floor, the ratio or the tokenizer to allow prettier spacing is
# NOT the trade to make: the curation is a published crawl contract and the
# hyphen costs the reader nothing.
_SYNTAX_NAME = {
    "ubl": "UBL-2.1 Invoice / CreditNote",
    "cii": "UN/CEFACT-CII",
}
# Short forms for the Location label and the binding sentences, where the full
# "Invoice / CreditNote" enumeration would only add noise.
_SYNTAX_SHORT = {"ubl": "UBL-2.1", "cii": "UN/CEFACT-CII"}

# The ONE style rule the syntax note needs, appended to the shared _STYLE on
# rule pages only — the eight hand-built surface pages share _STYLE and have no
# .syntax-note element, so they stay byte-identical.
_RULE_PAGE_STYLE = """
.syntax-note { font-size: .85rem; color: #57606a;
  margin: 1.25rem 0 0; }
@media (prefers-color-scheme: dark) {
  .syntax-note { color: #8b949e; }
}
"""

# Which syntax a catalog location_hint is WRITTEN IN, decided by the namespace
# prefixes actually present in the string — never assumed. 294 hints use the
# UBL prefixes, 2 (BR-DEX-15, BR-TMP-3) are genuine CII paths taken from the
# CII artifact, and 1 (PEPPOL-EN16931-R008, `//*[not(*) and ...]`) carries no
# prefix at all and is therefore left unlabelled rather than mislabelled.
_LOC_CII_PREFIX_RE = re.compile(r"\b(?:rsm|ram|udt|qdt):")
_LOC_UBL_PREFIX_RE = re.compile(r"\b(?:ubl|cac|cbc|ext):")


def _location_syntax(location):
    """Return "cii" / "ubl" / "" for the syntax a location hint is written in."""
    if _LOC_CII_PREFIX_RE.search(location):
        return "cii"
    if _LOC_UBL_PREFIX_RE.search(location):
        return "ubl"
    return ""


def _syntax_sentence(syntax):
    """The one sentence naming the syntaxes a rule binds (pure).

    Driven by THIS rule's own ``syntax`` value, so the three populations read
    differently: 281 rules bind both syntaxes, 12 bind UBL only and 4 bind CII
    only (counts as published in export/rules.json). Returns "" for a rule the
    export does not cover, so a page never invents a binding.
    """
    if syntax == "both":
        return ("Binds the %s syntax and the %s syntax"
                % (_SYNTAX_NAME["ubl"], _SYNTAX_NAME["cii"]))
    if syntax in _SYNTAX_NAME:
        return "Binds the %s syntax" % _SYNTAX_NAME[syntax]
    return ""


def _syntax_cell(syntax):
    """The compact Syntax value for one rule index row (pure).

    Same vocabulary as :func:`_syntax_sentence` on the per-rule pages — the
    short :data:`_SYNTAX_SHORT` spellings, joined by the same "and" the
    sentence uses for the "both" population — so the hub cell and the rule page
    cannot drift into two different names for one syntax. A rule the export
    does not cover renders the page's neutral placeholder rather than a guess.
    """
    if syntax == "both":
        return "%s and %s" % (_SYNTAX_SHORT["ubl"], _SYNTAX_SHORT["cii"])
    if syntax in _SYNTAX_SHORT:
        return _SYNTAX_SHORT[syntax]
    return "—"


def _binding_artifact(binding):
    """``"<suite> <version>"`` read VERBATIM from one bindings entry."""
    return " ".join(part for part in ((binding.get("suite") or "").strip(),
                                      (binding.get("version") or "").strip())
                    if part)


def _syntax_note(location, bindings):
    """The note under the <dl> (pure): three clauses, all data-driven.

    1. WHICH SYNTAX THE LOCATION VALUE IS WRITTEN IN, decided by
       :func:`_location_syntax` from the hint itself. On the 294 rules whose
       hint carries UBL prefixes it also states the honest limit — this
       repository publishes no CII path for the rule — because there is no
       per-rule CII XPath anywhere in the corpus and a CII reader deserves to
       be told that rather than left to assume the UBL path is theirs. On the
       2 rules whose hint IS a CII path (BR-DEX-15, BR-TMP-3) that limit is
       false and is therefore not printed; on the 1 prefix-free hint the whole
       clause is dropped.
    2. THAT FIX / FIX (DEUTSCH) ARE THE CATALOG'S OWN STRINGS, not reworded
       here — which is exactly what render_page does with them.
    3. THE PROVEN BINDING, with the ``suite`` and ``version`` of the official
       artifact copied VERBATIM out of ``bindings`` (never typed here).

    Clauses are joined with semicolons rather than split into sentences on
    purpose: every sentence-final word becomes a second, distinct token to
    :func:`_visible_tokens` ("path" and "path."), and each extra token shared
    across the family pushes sibling pages closer to
    :data:`RULE_PAGE_SIMILARITY_CEILING`. Same words, fewer tokens, identical
    crawl curation. The small populations (12 UBL-only, 4 CII-only) are worded
    as strict SUBSETS of the 281-rule wording for the mirror-image reason: a
    token appearing on only 12 or 4 pages would be *rare*, would raise those
    pages' distinctiveness scores, and could flip a noindexed page into the
    sitemap. Reword with both effects in mind or not at all.
    """
    loc_syntax = _location_syntax(location)
    cii = bindings.get("cii") or {}
    ubl = bindings.get("ubl") or {}
    clauses = []
    if loc_syntax == "cii":
        clauses.append("The Location above is a %s path"
                       % _SYNTAX_SHORT["cii"])
    elif loc_syntax:
        clauses.append("The Location above is a %s path, and no %s path "
                       "for this rule is published here"
                       % (_SYNTAX_SHORT[loc_syntax], _SYNTAX_SHORT["cii"]))
    else:
        clauses.append("No %s path for this rule is published here"
                       % _SYNTAX_SHORT["cii"])
    clauses.append("Fix and Fix (Deutsch), verbatim from "
                   "remediation_catalog.json and not reworded here")
    proven = "cii" if cii else ("ubl" if ubl else "")
    if proven:
        clauses.append(
            "the %s binding of this rule is differentially proven against the "
            "official %s Schematron"
            % (_SYNTAX_SHORT[proven], _binding_artifact(bindings[proven])))
    return "; ".join(clauses) + "."


def _description(rule_id, title, fix):
    """A genuinely-distinct, honest meta description for one rule.

    The rule id leads the string and rule ids are unique, so the description is
    unique per page regardless of any truncation. Derived only from catalog
    fields (no authored marketing copy).
    """
    desc = "%s (EN 16931 / XRechnung rule): %s" % (rule_id, title)
    if fix and fix != title:
        desc += " Fix: " + fix
    # Trim to a sane meta length; the unique rule-id prefix is always preserved.
    return desc[:300].rstrip()


def _jsonld(rule_id, title, title_de, fix, description):
    """Serialize ONE honest schema.org TechArticle block for the rule.

    Built with :func:`json.dumps` so every value is properly JSON-escaped, then
    every ``<`` is replaced with ``\\u003c`` (valid JSON that ``json.loads``
    decodes back to ``<``) so the serialized JSON can never contain a literal
    ``</script>`` that would break out of the enclosing ``<script>`` element.
    ``@context`` is the schema.org namespace IRI — an identifier, not a fetched
    resource, so it does not make the page require the network.
    """
    ld = {
        "@context": "https://schema.org",
        "@type": "TechArticle",
        "headline": "%s — %s" % (rule_id, title),
        "alternativeHeadline": title_de,
        "identifier": rule_id,
        "about": {"@type": "Thing", "name": rule_id},
        "description": description,
        "articleBody": fix or title,
        "inLanguage": ["en", "de"],
        "isPartOf": "einvoice EN 16931 / XRechnung rule reference",
    }
    return json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c")


def _h(value):
    """HTML-escape any catalog-derived value for safe markup.

    Wraps :func:`html.escape` (quote=True, so ``"`` and ``'`` are encoded) and
    coerces ``None``/non-strings to a string first, so a missing field renders
    empty rather than raising. EVERY catalog string passes through here — there
    is no raw interpolation of catalog text into the document.
    """
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def _ht(value):
    """HTML-escape for a TEXT NODE — like :func:`_h` but keeps ``"`` and ``'``.

    ``&``, ``<`` and ``>`` are still escaped, so nothing catalog-derived can
    open an element or an entity; only the two quote characters are left as
    themselves. That is safe *because the caller places the result between
    tags, never inside an attribute value* — inside a text node a quote
    terminates nothing. Do NOT use this for an attribute; use :func:`_h`.

    WHY IT EXISTS (T-VHDEWALK.1). The German catalogue strings quote EN 16931
    business-term names inline — ``Das Element "Buyer reference" (BT-10) muss
    übermittelt werden.`` — so ``quote=True`` ships them as
    ``&quot;Buyer reference&quot;`` and the rendered German is no longer a
    substring of ``remediation_catalog.json``'s ``title_de``. The German
    walkthrough's parity pin (``test_de_claim_parity.WalkthroughGermanText``)
    compares the page against the catalogue byte for byte, and a reader who
    greps the shipped page for the KoSIT sentence should find it as written.
    """
    if value is None:
        return ""
    return html.escape(str(value), quote=False)


def render_page(rule_id, entry, indexable=True):
    """Render ONE rule's full HTML page as a ``str``.

    Pure and deterministic: the output depends only on ``rule_id``, its
    catalog ``entry``, ``indexable`` and the committed syntax-binding export
    :data:`_EXPORT_RULES` (no clock, no environment, stable ordering), so
    ``test_site.py`` can regenerate every page in memory and assert byte
    equality with the committed tree.

    ``indexable`` changes ONLY ``<head>`` ``<meta>`` lines, never the body:

    * ``indexable=False`` adds ``<meta name="robots" content="noindex,follow">``;
    * ``indexable=True`` adds the :func:`_share_meta` link-preview block.

    Same URL, same self-referential canonical, same links, same body either
    way. See :data:`RULE_PAGE_DISTINCTIVENESS_FLOOR` for who gets which and why.
    Because both variations are ``<meta>`` elements and the distinctiveness
    measure strips ALL markup before tokenising visible text, neither can feed
    back into the score that decides which one a page gets — the fixed point
    :func:`rule_page_distinctiveness` relies on holds for both.
    """
    title = entry.get("title", "")
    title_de = entry.get("title_de", "")
    requires = entry.get("requires", "")
    bt_bg = entry.get("bt_bg") or []
    location = entry.get("location_hint", "")
    fix = entry.get("fix", "")
    fix_de = entry.get("fix_de", "")
    de_source = entry.get("de_source", "")
    severity = entry.get("severity", "")
    prov = entry.get("provenance") or {}
    prov_source = prov.get("source", "")
    prov_assert = (prov.get("assert", "") or "")

    # Syntax binding, joined on rule id from the committed export (see
    # _load_export_rules above). The catalog entry itself carries no syntax
    # field, and nothing here is derived from the location hint.
    export = _EXPORT_RULES.get(rule_id) or {}
    syntax_sentence = _syntax_sentence(export.get("syntax", ""))
    syntax_note = _syntax_note(location, export.get("bindings") or {})
    # The Location value is a path in ONE syntax; label it so a reader holding
    # the other syntax is not misled into treating it as theirs.
    loc_syntax = _location_syntax(location)
    location_label = ("Location (%s path)" % _SYNTAX_SHORT[loc_syntax]
                      if loc_syntax else "Location")

    de_note = _DE_NOTE.get(de_source, _DE_NOTE["translation"])
    description = _description(rule_id, title, fix)
    canonical = _url_rule(rule_id)
    # The one string this page puts in <title>, built once so the <title>
    # element and the link-preview card below cannot drift apart.
    page_title = "%s — %s — einvoice rule reference" % (rule_id, title)
    ld_json = _jsonld(rule_id, title, title_de, fix, description)

    if bt_bg:
        terms_html = " ".join("<code>%s</code>" % _h(t) for t in bt_bg)
    else:
        terms_html = "<span>— (no single business term)</span>"

    p = []
    w = p.append
    w("<!doctype html>")
    w('<html lang="en">')
    w("<head>")
    w('<meta charset="utf-8">')
    w('<meta name="viewport" content="width=device-width, initial-scale=1">')
    # Crawl directive (T-VHCRAWL.1, extended by T-VHCRAWL.3). A rule page
    # scoring below RULE_PAGE_DISTINCTIVENESS_FLOOR, or collapsed as a near-twin
    # by RULE_PAGE_SIMILARITY_CEILING, is asked NOT to be indexed — but it stays
    # on disk, stays linked from the hub, stays a first-class destination for
    # humans and deep links, and keeps its OWN canonical below. "follow" (never
    # "nofollow") is deliberate: link equity must keep flowing through this page
    # to the licensing / quickstart / hub targets it points at.
    if not indexable:
        w('<meta name="robots" content="noindex,follow">')
    w("<title>%s</title>" % _h(page_title))
    w('<meta name="description" content="%s">' % _h(description))
    # Single absolute canonical built from BASE_URL (same source as the sitemap
    # <loc>). EN and DE share this one URL, so no per-language hreflang.
    w('<link rel="canonical" href="%s">' % _h(canonical))
    # Link-preview card (Open Graph / Twitter) — T-VHSHARE.3. Emitted ONLY on
    # the pages that ask to be indexed, i.e. exactly the ones sitemap.xml
    # lists, from the SAME title / description / canonical / lang this head
    # already emitted above. Keeping it tied to `indexable` (the one predicate
    # indexable_rule_ids() drives) makes "listed in the sitemap <=> carries a
    # share card" an exact, self-maintaining invariant: retune
    # RULE_PAGE_DISTINCTIVENESS_FLOOR and both sides move together. A noindexed
    # page is still shareable as a plain link; it just does not advertise a card
    # for a URL we are explicitly asking search engines to skip.
    if indexable:
        w(_share_meta(page_title, description, canonical, lang="en"))
    w("<style>%s%s</style>" % (_STYLE, _RULE_PAGE_STYLE))
    # One honest schema.org TechArticle block; JSON is dumps-built and its '<'
    # chars are neutralised so it cannot break out of the <script> element.
    w('<script type="application/ld+json">%s</script>' % ld_json)
    w(_ANALYTICS)
    w("</head>")
    w("<body>")
    w("<main>")
    # Breadcrumb links back up the surface (relative, offline-resolvable):
    # this page is www/rules/<id>/index.html, so the hub is ../ and the
    # landing is ../../.
    w('<p class="crumb"><a href="../../index.html">einvoice</a> / '
      '<a href="../index.html">EN 16931 / XRechnung rule reference</a></p>')
    w("<h1>%s</h1>" % _h(rule_id))
    w('<p class="title">%s</p>' % _h(title))
    # German title (additive; English above stays canonical/primary). Carries
    # a stable id="de" so the page CTA can anchor at the in-page German
    # remediation (title_de/fix_de) without inventing a separate German page.
    w('<p class="title-de" lang="de" id="de">%s</p>' % _h(title_de))
    w('<p class="prov-de">%s</p>' % _h(de_note))
    w("<dl>")
    w("<dt>Requires</dt><dd>%s</dd>" % _h(requires))
    w('<dt>Business terms</dt><dd class="terms">%s</dd>' % terms_html)
    if syntax_sentence:
        w("<dt>Syntax</dt><dd>%s</dd>" % _h(syntax_sentence))
    w("<dt>%s</dt><dd><code>%s</code></dd>"
      % (_h(location_label), _h(location)))
    w("<dt>Fix</dt><dd>%s</dd>" % _h(fix))
    w('<dt>Fix (Deutsch)</dt><dd lang="de">%s</dd>' % _h(fix_de))
    w('<dt>Severity</dt><dd><span class="sev">%s</span></dd>' % _h(severity))
    w("<dt>Provenance source</dt><dd><code>%s</code></dd>" % _h(prov_source))
    w("<dt>Provenance assert</dt><dd><p class=\"assert\">%s</p></dd>"
      % _h(prov_assert))
    w("</dl>")
    if syntax_note:
        w('<p class="syntax-note">%s</p>' % _h(syntax_note))
    # ---- Honest, non-pressuring page CTA (T-BUY.2) -------------------------
    # Exactly one <div class="page-cta"> per page with three links, each to an
    # already-generated target (relative, offline-resolvable, NO external
    # http(s) resource — keeps test_site.py's no-external invariant intact):
    #   (1) the licensing page (../../licensing/index.html);
    #   (2) the in-page German remediation section (the lang="de" id="de" block
    #       above), which the CLI surfaces via --lang de — NOT a new page;
    #   (3) the landing page's free on-ramp (../../index.html#onramp).
    # Self-serve only: no urgency, no fear, no "required for compliance" framing.
    w('<div class="page-cta">')
    w("<p>Everything here is free and open source — pick up whatever helps, at "
      "your own pace:</p>")
    w('<ul class="rules">')
    w('<li><a href="../../licensing/index.html">Licensing</a> — Apache-2.0 for '
      "everyone, including closed-source embedding; an optional $29 / $290 "
      "commercial license adds support and rule-corpus update notices.</li>")
    w('<li><a href="#de">German remediation (<code>--lang de</code>)</a> '
      "— the German fix for this rule is in the section above; the CLI surfaces "
      "it in place of the English message with <code>--lang de</code>.</li>")
    w('<li><a href="../../index.html#onramp">Quickstart / free on-ramp</a> — '
      "the README, a copy-paste CI-gate recipe, and a 5-minute worked "
      "walkthrough.</li>")
    w("</ul>")
    w("</div>")
    w("<footer>")
    w("Rendered verbatim from <code>remediation_catalog.json</code> "
      "(single source of truth); regenerate with <code>gen_site.py</code>. "
      "This page is self-contained and opens offline with no network requests.")
    w("</footer>")
    w("</main>")
    w("</body>")
    w("</html>")
    return "\n".join(p) + "\n"


# ---------------------------------------------------------------------------
# Crawl-surface distinctiveness (T-VHCRAWL.1)
# ---------------------------------------------------------------------------
#
# The rule pages are ONE template family: identical <head> skeleton, identical
# breadcrumb, identical <dl> labels, identical three-link CTA, identical
# footer. Only a handful of catalog strings actually vary per page (title,
# title_de, fix, fix_de, location hint, provenance source/assert, business
# terms). Asking a search engine to index all 297 of them is asking it to index
# 297 near-duplicates of one template — exactly the thin/near-duplicate pattern
# this project refuses to publish — and it is what our own declared crawl
# surface did: 297 of 305 sitemap URLs were rule pages, and in nine days live
# that family earned zero search-referred URLs.
#
# The fix is NOT deletion. Every page is still generated, still linked, still
# reachable, still canonical to itself; the low-distinctiveness ones simply
# stop *asking* to be indexed (noindex,FOLLOW) and drop out of sitemap.xml.
#
# MEASUREMENT THAT MOTIVATED THE FLOOR — offline analysis, run 329, quoted
# verbatim: "median 26 distinctive tokens, 136/297 below 25, 269/297 below 40,
# worst offenders BR-01 / BR-02 / BR-06 / PEPPOL-EN16931-R001 at 8-9, sampled
# pairwise Jaccard 0.857-0.881".
#
# WHAT THIS FILE MEASURES, at generation time, every run (so the floor tracks
# the pages as they actually render rather than a stale offline snapshot):
# each page's visible text (markup, <script> and <style> removed, entities
# unescaped) is tokenised case-folded; a token is DISTINCTIVE when it occurs on
# at most _RULE_PAGE_RARE_DF_RATIO of the family (10% => at most 29 of the 297
# pages); a page's score is how many distinctive tokens it carries.
#
# This in-tree measure is stricter than the run-329 one (it counts each token
# once per page and drops <script>/<style>), so its absolute numbers sit lower
# on the same shape. As generated today: median 16, min 4, max 101; BR-01 5,
# BR-02 4, BR-06 4, PEPPOL-EN16931-R001 7 (the same four worst offenders
# run 329 named); sampled pairwise Jaccard 0.437-0.914, mean 0.606 — i.e. a
# typical pair of rule pages shares 60% of its vocabulary.
#
# CHOSEN FLOOR: 30 distinctive tokens — inside the 25-40 band the run-329
# numbers imply, and on this measure it is "at least twice the family median
# (16)", which is the line where a page stops being template and starts being
# content. It excludes 273 of 297 rule pages and KEEPS 24 — and the ceiling
# below then collapses those 24 to 16, so sitemap.xml goes from 305 URLs to 24
# (8 hand-built surface pages + 16 rule pages). Raise the floor to shrink the
# candidate set further; lower it to widen — nothing else changes, because
# indexable_rule_ids() below is the single consumer.
RULE_PAGE_DISTINCTIVENESS_FLOOR = 30

# ---------------------------------------------------------------------------
# WHY A SECOND, PAIRWISE GATE — RULE_PAGE_SIMILARITY_CEILING (T-VHCRAWL.3).
#
# The floor above is a per-page property: it asks "does THIS page carry enough
# rare vocabulary to be worth reading". That question is blind to SIBLINGS. A
# page can be rich in rare tokens (a long XPath location hint, several BT
# references, a detailed German fix) and still be a 95%-identical restatement
# of the page next to it, because the rare tokens it carries are the SAME rare
# tokens its sibling carries. VAT-category rules are exactly that shape: the
# "-08" family is one sentence per category code (AE reverse charge, E exempt,
# G export, IC intra-community, O out-of-scope, S standard, Z zero-rated, AF/AG
# the Spanish IGIC/IPSI twins) over the same taxable-amount arithmetic.
#
# MEASUREMENT THAT MOTIVATED THE CEILING — run 335, this generator's OWN
# tokenizer, over the 24 pages the floor kept, quoted verbatim:
# "BR-AF-08/BR-AG-08/BR-S-08 at Jaccard 0.950-0.955, and
#  BR-AE-08/BR-O-08/BR-IC-08/BR-Z-08 a full clique at 0.932-0.942, plus
#  BR-CL-10/BR-CL-11 at 0.953."
# Reproduced here at the same run: of the 276 pairs among those 24 pages the
# median is 0.474, the minimum 0.333, the maximum 0.955.
#
# THE MEASURE: Jaccard similarity |A n B| / |A u B| over _visible_tokens() of
# the RENDERED page — the SAME tokenizer and the same rendered input the floor
# uses, never a second one. Note this is *set* Jaccard over visible text, so it
# is markup-blind and repetition-blind: two pages that differ only in a rule id
# and a category letter land near 1.0, which is precisely the class of page
# Constitution rule 7 forbids publishing.
#
# CHOSEN CEILING: 0.85. It sits 0.376 above the median pair and 0.13 below the
# lowest genuine-cluster edge (0.927), so it is nowhere near a typical sibling
# pair: at 0.85 exactly 19 of the 276 pairs are over the line, and they are not
# scattered — they form three connected components covering 11 pages:
#   * BR-AF-08 / BR-AG-08 / BR-S-08                (0.950-0.955)
#   * BR-CL-10 / BR-CL-11                          (0.953)
#   * BR-AE-08 / BR-E-08 / BR-G-08 / BR-IC-08 /
#     BR-O-08  / BR-Z-08                           (0.860-0.942)
# The third component is LARGER than the four-way clique run 335 named: at 0.85
# BR-E-08 and BR-G-08 (0.927 to each other, 0.860-0.873 to the clique) join it.
# That is the intended behaviour — they are the same one-sentence-per-category
# family — and it is stated here rather than hidden, because the cluster shape,
# not just the number, is what a future reader needs to re-derive.
#
# The next pair below the line is 0.837, and the gap 0.837 -> 0.860 is the only
# place in the distribution where a small nudge changes the outcome; anywhere
# in 0.84-0.85 gives the same three components. A ceiling of 0.96 or above
# collapses NOTHING (the maximum pair is 0.955) and would be a no-op dressed up
# as a policy — do not raise it there. Lowering the FLOOR to compensate for a
# tighter ceiling is likewise forbidden: the two gates answer different
# questions and must not trade against each other.
#
# WHAT THE CEILING DOES: nothing is deleted. All 297 rule pages are still
# generated, still linked from the hub, still reachable, still canonical to
# themselves. Within each over-ceiling cluster exactly ONE representative keeps
# asking to be indexed; its near-twins get noindex,follow and drop out of
# sitemap.xml — the identical treatment T-VHCRAWL.1 gave sub-floor pages.
RULE_PAGE_SIMILARITY_CEILING = 0.85

# A token is "distinctive" when at most this fraction of the rule-page family
# contains it. 10% of 297 pages = 29.7, i.e. document frequency <= 29.
_RULE_PAGE_RARE_DF_RATIO = 0.10

# Markup stripper: whole <script>/<style> ELEMENTS (content and all — inline
# JSON-LD and CSS are not visible page content), then any remaining tag. Tag
# attributes go with their tag, so meta/canonical/href values never count as
# text the reader can see.
_RULE_PAGE_MARKUP_RE = re.compile(r"(?is)<(script|style)\b.*?</\1\s*>|<[^>]*>")

# Token: a run starting with an alphanumeric, allowing the punctuation that
# holds real identifiers together (BR-01, cac:taxtotal, bt-112, 16931-1,
# remediation_catalog.json), so rule ids and XPath-ish location hints stay
# single tokens instead of shattering into shared fragments.
_RULE_PAGE_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9._/:-]*")


def _visible_tokens(page_html):
    """Set of visible-text tokens in one rendered page (pure)."""
    text = html.unescape(_RULE_PAGE_MARKUP_RE.sub(" ", page_html))
    return set(_RULE_PAGE_TOKEN_RE.findall(text.lower()))


def rule_page_distinctiveness(catalog):
    """Map ``rule_id -> distinctive-token count`` across the rule family (pure).

    Document frequency is computed over the WHOLE family, so the score is a
    property of a page *relative to its siblings*, not of the page alone: a
    token every rule page repeats (``severity``, ``licensing``, ``invoice``)
    contributes nothing, a token only this page carries contributes 1.

    Scoring is INDEPENDENT of the ``indexable`` flag, which is what makes the
    whole thing a fixed point: the only things that flag changes are ``<meta>``
    elements (``robots`` one way, the Open Graph / Twitter card the other), and
    :func:`_visible_tokens` deletes every tag — attributes included — before
    tokenising. So neither the robots meta nor the share card can change the
    score that decided to emit it.
    """
    tokens = {rid: _visible_tokens(render_page(rid, catalog[rid]))
              for rid in catalog}
    df = {}
    for toks in tokens.values():
        for tok in toks:
            df[tok] = df.get(tok, 0) + 1
    limit = len(tokens) * _RULE_PAGE_RARE_DF_RATIO
    return {rid: sum(1 for tok in toks if df[tok] <= limit)
            for rid, toks in tokens.items()}


def rule_page_similarity(catalog, rule_ids):
    """Map ``(a, b) -> Jaccard`` for every unordered pair in ``rule_ids`` (pure).

    Keys are tuples ``(a, b)`` with ``a`` before ``b`` in ``rule_ids`` order,
    so each pair appears exactly once. Similarity is
    ``|A n B| / |A u B|`` over :func:`_visible_tokens` of the RENDERED page —
    the same tokenizer and the same rendered input :func:`rule_page_distinctiveness`
    scores, never a second implementation.

    Like the distinctiveness score this is INDEPENDENT of the ``indexable``
    flag: the flag only toggles ``<meta>`` elements and ``_visible_tokens()``
    strips all markup, so the measurement cannot be perturbed by the decision
    it feeds. Pages are rendered with the default flag for that reason.

    An empty page (no visible tokens at all) would give ``0/0``; that pair is
    reported as ``0.0`` rather than raising, because "no shared vocabulary" is
    the honest reading and a rendering regression that empties a page is
    already a loud failure in ``test_site.py``.
    """
    ids = list(rule_ids)
    tokens = {rid: _visible_tokens(render_page(rid, catalog[rid]))
              for rid in ids}
    out = {}
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            union = tokens[a] | tokens[b]
            out[(a, b)] = (len(tokens[a] & tokens[b]) / len(union)
                           if union else 0.0)
    return out


def near_duplicate_clusters(catalog, rule_ids):
    """Group ``rule_ids`` into near-duplicate clusters (pure, deterministic).

    Two ids are joined when their :func:`rule_page_similarity` STRICTLY exceeds
    :data:`RULE_PAGE_SIMILARITY_CEILING`; clusters are the connected components
    of that graph. Transitive closure — not cliques — is deliberate: A~B and
    B~C with A~C just under the line still means three pages a reader cannot
    tell apart, and component membership is order-independent, which cliques
    (whose enumeration depends on a tie-breaking rule) are not.

    Returns only components of size >= 2, each as a list in ``rule_ids`` order,
    the components themselves ordered by their first member. Singletons are
    omitted because they are exactly the ids nothing happens to.
    """
    ids = list(rule_ids)
    rank = {rid: i for i, rid in enumerate(ids)}
    parent = {rid: rid for rid in ids}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for (a, b), sim in rule_page_similarity(catalog, ids).items():
        if sim > RULE_PAGE_SIMILARITY_CEILING:
            ra, rb = find(a), find(b)
            if ra != rb:
                # Union toward the lower-ranked root purely so the structure is
                # deterministic; the root is never used as the representative.
                lo, hi = (ra, rb) if rank[ra] < rank[rb] else (rb, ra)
                parent[hi] = lo

    groups = {}
    for rid in ids:
        groups.setdefault(find(rid), []).append(rid)
    return [members for _, members in sorted(groups.items(),
                                            key=lambda kv: rank[kv[1][0]])
            if len(members) > 1]


def indexable_rule_ids(catalog):
    """THE single source of truth for which rule pages ask to be indexed.

    Two gates, in order, both measured on the pages as they actually render:

    1. FLOOR (T-VHCRAWL.1) — keep the ids scoring at or above
       :data:`RULE_PAGE_DISTINCTIVENESS_FLOOR`. This is a per-page question:
       does this page carry enough rare vocabulary to be worth reading.
    2. CEILING (T-VHCRAWL.3) — among the survivors, group ids whose pairwise
       similarity exceeds :data:`RULE_PAGE_SIMILARITY_CEILING` into clusters
       (:func:`near_duplicate_clusters`) and keep exactly ONE representative
       per cluster. This is the sibling question a floor structurally cannot
       answer: three pages can each clear the floor and still be 95% the same
       page.

    REPRESENTATIVE CHOICE, deterministic and re-derivable: the cluster member
    with the HIGHEST distinctiveness score wins; ties break toward the earlier
    catalog position. Highest score is the defensible pick because it is the
    same measure gate 1 already trusts to rank "worth reading", so the page
    that survives a cluster is the one carrying the most rare vocabulary of the
    group. Catalog order is a total order over ids, so the outcome is unique —
    there is no hidden dependence on dict iteration or set ordering.

    Returns rule ids in catalog order (stable). Both consumers go through here
    — :func:`render_all` (which pages get ``noindex,follow``) and
    :func:`render_sitemap` (which pages get a ``<loc>``) — so the meta and the
    sitemap cannot disagree by construction.

    NOTHING IS DELETED by either gate. Every rule page is still generated,
    still linked from the hub, still reachable, still canonical to itself; the
    ones outside this list simply stop *asking* to be indexed.
    """
    scores = rule_page_distinctiveness(catalog)
    order = {rid: i for i, rid in enumerate(catalog)}
    passing = [rid for rid in catalog
               if scores[rid] >= RULE_PAGE_DISTINCTIVENESS_FLOOR]

    collapsed = set()
    for cluster in near_duplicate_clusters(catalog, passing):
        keep = max(cluster, key=lambda rid: (scores[rid], -order[rid]))
        collapsed.update(rid for rid in cluster if rid != keep)

    return [rid for rid in passing if rid not in collapsed]


def render_all(catalog):
    """Map ``rule_id -> rendered HTML`` for the whole catalog (pure).

    EVERY catalog rule is rendered — nothing is skipped or dropped. The only
    per-page difference is the crawl directive: pages outside
    :func:`indexable_rule_ids` carry ``<meta name="robots" content="noindex,
    follow">``.
    """
    indexable = set(indexable_rule_ids(catalog))
    return {rid: render_page(rid, catalog[rid], indexable=rid in indexable)
            for rid in catalog}


# ---------------------------------------------------------------------------
# Link-preview metadata (Open Graph / Twitter) — T-VHSHARE.5.
#
# LinkedIn, XING, Slack, Reddit, Discord, iMessage, X and the ActivityPub
# fediverse clients all render a shared link as a CARD built from these <meta>
# tags; without them the same URL unfurls as bare text. (Wording note: the
# fediverse is named by its PROTOCOL rather than by its best-known client
# because that client's name happens to embed the placeholder marker the repo's
# unfinished-work greps look for in this generator, and a false positive there
# costs a real gate its signal. Nothing factual changed: ActivityPub clients
# are exactly the ones meant.)
# This is the ONE shared emitter for that block: every
# indexable page routes through _share_meta() — the 8 hand-built surface pages
# via _doc_head()/render_validate() and, since T-VHSHARE.3, the indexable rule
# pages via render_page() — so a card can never drift from the page it
# advertises, and "in sitemap.xml <=> carries a card" holds exactly.
# test_share_metadata.py enforces that pairing against the generated tree.
#
# DERIVED, NEVER INVENTED. og:title / twitter:title are the SAME string the
# page already puts in <title>; og:description / twitter:description are the
# SAME string it already puts in <meta name="description">; og:url is the SAME
# canonical string handed to <link rel="canonical"> (built from the single
# BASE_URL constant via the _url_*() helpers), so canonical, og:url and the
# sitemap <loc> cannot disagree. There is no separate marketing copy to keep in
# sync, and the card therefore cannot over- or under-claim relative to the page.
#
# Deliberately NOT here: application/ld+json (the rule pages' structured data
# is emitted elsewhere).
#
# og:locale is derived from the document's own <html lang> rather than passed
# per call site, so the two can never contradict each other.
_OG_LOCALE = {"en": "en_US", "de": "de_DE"}

# ---------------------------------------------------------------------------
# THE SHARE CARD IMAGE — T-VHSHARE.4.
#
# Until this section existed the card was image-less (twitter:card "summary"),
# which on LinkedIn/XING/Reddit is a one-line text strip; with an image it is a
# 1.91:1 tile several times the size. The blocker was never the markup — the
# nine text tags have shipped since T-VHSHARE.5/.3 — it was that an image meant
# either a new dependency (Pillow), a vendored font binary, or a hand-made blob
# nobody could regenerate. og_card.py removes that trade: it draws the card
# from a stroke font written in Python source and writes the PNG with
# zlib/struct/binascii, so the asset is BUILD OUTPUT like every page under
# www/, is pruned and refreshed by write()/check() like every other surface
# file, and is byte-reproducible (no tIME/tEXt chunk, no clock, no randomness).
#
# WHAT THE CARD IS ALLOWED TO SAY. Only claims this site already makes, and the
# numbers are READ, not typed: the rule count and the engine version both come
# from einvoice.capabilities() — the very payload `einvoice info --json` prints
# and the attestation backs — so a rule landing or a version bump moves the
# card automatically and a stale figure cannot survive a regeneration. The
# wording "business rules" is the landing page's own. The eyebrow is BASE_URL
# with its scheme stripped, i.e. where the card actually lives.
#
# og:image:alt is the card's text content, in reading order, so a screen-reader
# user on a social client gets exactly what a sighted user sees — it is built
# from the same four strings that are drawn, not written a second time.
CARD_FILENAME = "og-card.png"
CARD_PATH = os.path.join(SITE_DIR, CARD_FILENAME)

# The one standards line the card carries. It is the phrase the landing page,
# the <title> of every surface page and the German page all already use.
CARD_STANDARD = "EN 16931 / XRechnung conformance"

# Rendering the card costs ~2s of pure-Python rasterising, and render_surface()
# is called more than once per test run (test_site.py regenerates twice into
# temp dirs). Cache the bytes for the life of the process. This is NOT what
# makes the output deterministic — og_card.render_card() is a pure function of
# its four arguments — it only keeps the gates fast; the cross-process
# byte-identity check in the task gates still compares two separate runs.
_CARD_CACHE = {}


def _card_strings():
    """(source, title, standard, facts) — every string the card draws.

    ``rule_count`` is read from :func:`einvoice.capabilities` — the
    attestation-backed number of asserted business rules. The VERSION is
    deliberately NOT ``caps["version"]``: this string is a PUBLIC claim (it is
    drawn into www/og-card.png and repeated verbatim as og:image:alt, which is
    what crawlers and AI assistants quote), so it names the release a reader
    can install, ``_PUBLISHED_VERSION``, not the unreleased checkout. Nothing
    here is a literal figure; both numbers are derived.
    """
    caps = _capabilities()
    source = BASE_URL.split("://", 1)[-1]
    facts = ("%d business rules · engine %s"
             % (caps["rule_count"], _PUBLISHED_VERSION))
    return (source, SITE_NAME, CARD_STANDARD, facts)


def _card_bytes():
    """The card PNG, rendered once per process (see _CARD_CACHE)."""
    if "png" not in _CARD_CACHE:
        source, title, standard, facts = _card_strings()
        _CARD_CACHE["png"] = _og_card.render_card(
            title, standard, facts, source)
    return _CARD_CACHE["png"]


def _card_alt():
    """The card's text content as one sentence, for og:image:alt."""
    source, title, standard, facts = _card_strings()
    return "%s: %s. %s." % (title, standard, facts)


def _share_meta(title, description, canonical, lang="en"):
    """The shared Open Graph / Twitter <head> lines for one page.

    ``title``, ``description`` and ``canonical`` MUST be the very strings the
    caller already emits as ``<title>``, ``<meta name="description">`` and
    ``<link rel="canonical">``; ``lang`` MUST be the value the caller puts on
    ``<html lang>``. Returns the meta lines joined by newlines (no trailing
    newline), every value HTML-escaped through :func:`_h`.

    Raises ``ValueError`` on an unmapped language or an empty title /
    description / canonical: a preview card with a blank field is worse than a
    loud build failure, and a new language must add its Open Graph locale here
    consciously rather than silently inherit English.
    """
    if lang not in _OG_LOCALE:
        raise ValueError(
            "no og:locale mapping for <html lang=%r>; add one to _OG_LOCALE"
            % (lang,))
    for field, value in (("title", title), ("description", description),
                         ("canonical", canonical)):
        if not value or not str(value).strip():
            raise ValueError("share metadata %s is empty" % field)
    m = []
    w = m.append
    # Attribute order is fixed (property=/name= first, content= second) so the
    # gates — and any later structural guard — can match deterministically.
    w('<meta property="og:type" content="website">')
    w('<meta property="og:site_name" content="%s">' % _h(SITE_NAME))
    w('<meta property="og:title" content="%s">' % _h(title))
    w('<meta property="og:description" content="%s">' % _h(description))
    w('<meta property="og:url" content="%s">' % _h(canonical))
    w('<meta property="og:locale" content="%s">' % _h(_OG_LOCALE[lang]))
    # The image block. og:image is ABSOLUTE (LinkedIn and X will not resolve a
    # relative one) and is built from the same BASE_URL as og:url, so the card
    # cannot point at a different origin than the page it advertises. Declaring
    # width/height lets a crawler reserve the tile before it has fetched the
    # bytes; both are read from the renderer's own constants, never typed.
    w('<meta property="og:image" content="%s">'
      % _h("%s/%s" % (BASE_URL.rstrip("/"), CARD_FILENAME)))
    w('<meta property="og:image:width" content="%d">' % _og_card.CARD_WIDTH)
    w('<meta property="og:image:height" content="%d">' % _og_card.CARD_HEIGHT)
    w('<meta property="og:image:alt" content="%s">' % _h(_card_alt()))
    # Twitter/X reads name=, not property=. "summary_large_image" is the
    # full-bleed card type and is only correct BECAUSE a real 1200x630 raster
    # ships at the URL above; if the image were ever dropped this must go back
    # to "summary", or X renders an empty tile.
    w('<meta name="twitter:card" content="summary_large_image">')
    w('<meta name="twitter:title" content="%s">' % _h(title))
    w('<meta name="twitter:description" content="%s">' % _h(description))
    w('<meta name="twitter:image" content="%s">'
      % _h("%s/%s" % (BASE_URL.rstrip("/"), CARD_FILENAME)))
    return "\n".join(m)


# Structured data (schema.org JSON-LD) for the SEVEN selling surfaces —
# T-VHSHARE.2. The 297 rule pages (TechArticle, _jsonld()) and the browser
# validator (WebApplication, render_validate()) already emit their own single
# block; this section covers the pages that emitted NONE.
#
# Same DERIVED, NEVER INVENTED contract as _share_meta(): `name` is the string
# the page already put in <title>, `description` the one it already put in
# <meta name="description">, and `url` / every breadcrumb `item` are built from
# the _url_*() helpers that produce the <link rel="canonical"> and the sitemap
# <loc>. There is no second copy of any claim to drift.
#
# Deliberately NOT here, and never to be added: AggregateRating, Review,
# ratingValue, reviewCount, an authored datePublished/author, or an `offers`
# block with an availability implying purchasability. The product has zero
# customers and CHECKOUT_URL is empty (the licensing page says so in words) —
# structured data asserting otherwise would be a fabricated claim, and
# structured data describing content a human cannot see on the page is
# cloaking. Every field below is either read from the repo
# (_PUBLISHED_VERSION, the Apache-2.0 license the package actually ships) or
# is a verbatim reuse of a string the page itself renders.
#
# EXACTLY ONE <script type="application/ld+json"> per page: where a page needs
# more than one node they go into ONE array inside that single element.

# The license the package actually ships: pyproject.toml carries the classifier
# "License :: OSI Approved :: Apache Software License" and the repo root holds
# the Apache-2.0 LICENSE file that _REPO_LICENSE links to. SPDX short id, so
# the value is machine-comparable and cannot be mistaken for a bespoke licence.
_LD_LICENSE_ID = "Apache-2.0"

# operatingSystem, honestly. We do NOT enumerate platforms we have not run on;
# what the repo actually guarantees is pyproject.toml's requires-python
# (">=3.8") plus the zero-third-party-dependency property the whole product is
# built around. The German string uses the same terms the German page itself
# renders ("reine Python-3-Standardbibliothek", "null Abhaengigkeiten") — it is
# not a machine translation of a new English sentence.
_LD_OPERATING_SYSTEM = {
    "en": ("Any operating system with a Python " + _MIN_PYTHON + " interpreter"
           " — pure Python standard library, zero third-party dependencies "
           "(no Java, no Saxon, no network access)"),
    "de": ("Jedes Betriebssystem mit Python " + _MIN_PYTHON + " — reine "
           "Python-3-Standardbibliothek, null Abhängigkeiten (kein Java, "
           "kein Saxon, kein Netzwerkzugriff)"),
}


def _ld_script(ld):
    """Serialize ``ld`` as the page's ONE inline application/ld+json element.

    ``ld`` is a dict (one node) or a list of dicts (several nodes in a single
    element). Serialized with :func:`json.dumps` so every value is properly
    JSON-escaped, then every ``<`` becomes ``\\u003c`` — valid JSON that
    ``json.loads`` decodes back to ``<``, and which therefore can never contain
    a literal ``</script>`` that breaks out of the enclosing element. This is
    the identical escaping discipline used by :func:`_jsonld` for rule pages.
    """
    body = json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c")
    return '<script type="application/ld+json">%s</script>' % body


def _ld_software_application(title, description, canonical, lang="en"):
    """The landing pages' SoftwareApplication node — every value repo-derived.

    ``title`` / ``description`` / ``canonical`` MUST be the very strings the
    caller already emitted as ``<title>``, ``<meta name="description">`` and
    ``<link rel="canonical">``, exactly as for :func:`_share_meta`.
    ``softwareVersion`` is read from the imported ``_PUBLISHED_VERSION`` (the
    newest release on PyPI), never hard-coded, so a version bump cannot leave a
    stale number in the SERP. It is deliberately NOT ``_ENGINE_VERSION``: this
    node is the answer an assistant reads out when somebody asks "what version
    is verifyhash-einvoice", and it has to agree with what the
    ``pip install verifyhash-einvoice`` line on the SAME page delivers.
    ``test_site.py`` binds it to ``published_version.PUBLISHED_VERSION`` and
    additionally refuses to let it run ahead of ``einvoice.__version__``.

    ``isAccessibleForFree`` is true because the engine is Apache-2.0 and the
    validator, the rule reference and the CI recipe cost nothing; the optional
    $29/$290 commercial license adds support and update notices, it does not
    gate the software. No ``offers`` node is emitted anywhere on this page.
    """
    if lang not in _LD_OPERATING_SYSTEM:
        raise ValueError(
            "no operatingSystem wording for <html lang=%r>; add one to "
            "_LD_OPERATING_SYSTEM" % (lang,))
    return {
        "@context": "https://schema.org",
        "@type": "SoftwareApplication",
        "name": title,
        "description": description,
        "url": canonical,
        "applicationCategory": "DeveloperApplication",
        "operatingSystem": _LD_OPERATING_SYSTEM[lang],
        "softwareVersion": _PUBLISHED_VERSION,
        "license": _LD_LICENSE_ID,
        "isAccessibleForFree": True,
    }


def _ld_breadcrumb(trail):
    """A BreadcrumbList built from ``(name, absolute-url)`` pairs.

    Every ``item`` URL comes from an ``_url_*()`` helper — the same source as
    the page's canonical and the sitemap <loc> — and the LAST pair is always
    the page's own canonical, so the trail terminates where the reader is.
    Every ``name`` is a verbatim label from the page's own visible
    ``<p class="crumb">`` line (test_site.py re-checks that), so the structured
    trail and the rendered trail cannot disagree.
    """
    if not trail:
        raise ValueError("breadcrumb trail is empty")
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i, "name": name, "item": url}
            for i, (name, url) in enumerate(trail, 1)
        ],
    }


def _doc_head(title, description, canonical, style_extra="", lang="en",
              alternates=(), ld=None):
    """Shared <head> lines for the landing + hub pages (indexable, no noindex).

    Same self-containment contract as the rule pages: one inline <style>, an
    absolute canonical from BASE_URL, no external CSS/JS/CDN/font, no <script>.

    ``lang`` sets the document language on ``<html>`` (the German page passes
    ``"de"``). ``alternates`` is an iterable of ``(hreflang, absolute-url)``
    pairs emitted as ``<link rel="alternate" hreflang=...>`` right after the
    canonical — used ONLY by the landing/German pair (both directions), never
    by pages without a language counterpart. These are navigational/SEO link
    elements (not fetched resources), built from the same BASE_URL as the
    canonical, so canonical/hreflang/sitemap can never disagree.

    ``ld`` is the page's structured-data payload (a dict, or a list of nodes to
    put in the SAME element) built by the call site from
    :func:`_ld_software_application` / :func:`_ld_breadcrumb`. When None, no
    ld+json element is emitted. At most ONE element is ever produced here.
    """
    h = []
    w = h.append
    w("<!doctype html>")
    w('<html lang="%s">' % _h(lang))
    w("<head>")
    w('<meta charset="utf-8">')
    w('<meta name="viewport" content="width=device-width, initial-scale=1">')
    # INDEXABLE (VHW.3): deliberately NO robots:noindex on landing/hub.
    w("<title>%s</title>" % _h(title))
    w('<meta name="description" content="%s">' % _h(description))
    w('<link rel="canonical" href="%s">' % _h(canonical))
    for hl, href in alternates:
        w('<link rel="alternate" hreflang="%s" href="%s">'
          % (_h(hl), _h(href)))
    # Link-preview card (Open Graph / Twitter), derived from the SAME title /
    # description / canonical / lang this head already emitted above.
    w(_share_meta(title, description, canonical, lang=lang))
    # Structured data (schema.org JSON-LD), from the SAME title / description /
    # canonical this head already emitted. One element at most, no exceptions.
    if ld is not None:
        w(_ld_script(ld))
    # ONE inline <style> element (the self-containment contract): any
    # page-specific rules are APPENDED inside the same block, never a second
    # <style> and never an external sheet. style_extra is empty for every page
    # except the licensing page (its small buy-button/tier styling).
    w("<style>%s%s</style>" % (_STYLE, style_extra))
    w(_ANALYTICS)
    w("</head>")
    return "\n".join(h)


def render_landing():
    """The landing page (``www/index.html``) — pure, deterministic.

    Plain-language explanation of what EN 16931 / XRechnung conformance IS, who
    it is for, and the FREE on-ramp (repo README + CI recipe + GitHub Action),
    plus a link to the rule index hub. Honest scope, no fabricated claims.
    """
    title = ("EN 16931 / XRechnung conformance for German ERP & billing "
             "developers — einvoice")
    description = ("A free, zero-dependency EN 16931 / XRechnung conformance "
                   "validator for German ERP and billing developers: 297 "
                   "differentially-proven business rules, what conformance "
                   "is, who needs it, and how to wire the CI gate or GitHub "
                   "Action in minutes.")
    p = []
    w = p.append
    # hreflang alternates BOTH directions (T-VHDE.1): the English landing and
    # the German product/quickstart page reference each other (plus the
    # required self-referencing entry and an x-default pointing at English).
    # Structured data: the product itself. This page IS the software's home,
    # so SoftwareApplication (not a breadcrumb — the landing page is the root).
    w(_doc_head(title, description, _url_landing(),
                alternates=(("en", _url_landing()), ("de", _url_de()),
                            ("x-default", _url_landing())),
                ld=_ld_software_application(title, description,
                                            _url_landing(), lang="en")))
    w("<body>")
    w("<main>")
    w('<p class="crumb">einvoice — EN 16931 / XRechnung conformance</p>')
    w("<h1>einvoice</h1>")
    w('<p class="lead">A zero-dependency, self-hostable conformance validator '
      "for <strong>EN 16931</strong> electronic invoices, targeting the German "
      "<strong>XRechnung</strong> CIUS. Both official XRechnung syntaxes are "
      "validated <strong>directly</strong>: UBL 2.1 (<code>ubl:Invoice</code> "
      "or <code>CreditNote</code>) and UN/CEFACT CII "
      "(<code>rsm:CrossIndustryInvoice</code> — the syntax ZUGFeRD and "
      "Factur-X carry), through the same rule engine — the same "
      "syntax-agnostic EN&nbsp;16931 core plus the German <code>BR-DE-*</code> "
      "CIUS layer — the same <code>--profile</code> values and the same exit "
      "codes. Dispatch is on the root element: no syntax flag to pass, and a "
      "raw CII <code>.xml</code> needs no PDF container. "
      "It asserts <strong>297 business rules</strong>, "
      "each differentially proven against the official Schematron artifacts, "
      "and runs offline against a vendored copy of the official rule corpus — "
      + _claim("zero-deps",
               "no lxml, no Java, no Saxon, no Schematron toolchain, no "
               "network calls")
      + ". Pure Python&nbsp;3 standard library, so the same check runs "
      "unchanged in any CI job.</p>")

    w("<h2>What EN 16931 / XRechnung conformance means</h2>")
    w("<p><strong>EN 16931</strong> is the European standard that defines the "
      "semantic data model of an electronic invoice — the business terms "
      "(<code>BT-</code>) and business term groups (<code>BG-</code>) an "
      "invoice must carry, and the arithmetic and code-list rules those values "
      "must satisfy. <strong>XRechnung</strong> is the German national "
      "<em>CIUS</em> (Core Invoice Usage Specification): it keeps the EN 16931 "
      "core and adds ~30 German-specific asserts (the <code>BR-DE-*</code> "
      "rules from KoSIT — BuyerReference, seller contact, payment-means "
      "grouping, Skonto/discount grammar, IBAN checks). An invoice is "
      "<em>conformant</em> when it violates none of the <em>fatal</em> rules of "
      "the profile you validate against.</p>")
    w("<p>Concretely, a rule like <code>BR-DE-15</code> requires the buyer "
      "reference (<code>BT-10</code>) to be present; if it is missing, a "
      "conformance validator reports that rule ID and the invoice is rejected "
      "by the receiver's portal. This site documents every rule this engine "
      "checks, one page each, in English and German.</p>")

    w("<h2>Who this is for</h2>")
    w("<p>German (and EU) <strong>ERP, billing and accounts-payable "
      "developers</strong> who issue or receive structured e-invoices and need "
      "to know <em>before</em> they send that an invoice will pass. Since "
      "1 January 2025 every German business must be able to receive EN 16931 "
      "invoices, with the obligation to issue phasing in through 2027–2028; "
      "France, Belgium and others are on similar timelines. If you generate "
      "XRechnung or ZUGFeRD/Factur-X from an ERP, this is the gate that tells "
      "you whether the output is valid.</p>")

    w("<h2>What is proven — the current coverage numbers</h2>")
    w("<p>The engine asserts <strong>297 business rules</strong>: 219 of the "
      "223 official EN 16931 <code>BR-*</code> rule ids per CEN syntax "
      "universe (UBL and CII), the complete German XRechnung CIUS + extension "
      "layer (<code>BR-DE-*</code>, <code>BR-DEX-*</code>, "
      "<code>BR-DE-CVD-*</code>, <code>BR-TMP-*</code>), and the 21 "
      "<code>PEPPOL-EN16931-R*</code> rules KoSIT ships inside the official "
      "XRechnung Schematron artifact — "
      + _claim("peppol-subset",
               "the KoSIT-vendored subset only, <em>not</em> "
               "Peppol&nbsp;BIS Billing&nbsp;3.0 support")
      + ". The "
      "machine-checked <strong>fireable-missing count is 0 in both CEN "
      "EN&nbsp;16931 universes</strong>: every official <code>BR-*</code> "
      "assert that can actually fire is either asserted by the engine or a "
      "documented deliberate exclusion. That is deliberately <em>not</em> an "
      "uncaveated 100&nbsp;% claim: "
      + _claim("tautology-exclusions",
               "4 official ids "
               "(<code>BR-CO-05</code>&#8211;<code>BR-CO-08</code>) are "
               'shipped as literal <code>test="true()"</code> tautologies in '
               "the CEN artifacts — asserts that can never fire, in either "
               "universe, so implementing them with a differential proof is "
               "impossible by construction")
      + ".</p>")
    w("<p>The last admitted gap in the KoSIT XRechnung artifact — the "
      "Clean-Vehicle-Directive family (<code>BR-DE-CVD-*</code>, "
      "<code>BR-TMP-*</code>) — is <strong>closed with differential proof in "
      "both bindings</strong>. Proof parity between the two syntaxes is "
      "machine-tracked rather than frozen in prose: a test recomputes the "
      "worklist live from the coverage matrix and the vendored CII "
      "Schematron. That worklist is now <strong>closed</strong>: 281 of the "
      "297 asserted rules are differential-proven on both UBL and CII, 12 are "
      "officially UBL-only and 4 are CII-only, with <strong>0 rules left on the "
      "cii-fireable worklist</strong> — every UBL-only rule is resolved with "
      "verbatim artifact evidence (4 cii-artifact-defective, 8 "
      "binding-inapplicable). All differential legs run at <strong>0 "
      "divergences</strong> against the official Schematron.</p>")
    w("<p>Beyond the business rules, the two CEN artifacts also carry "
      "<em>syntax-binding</em> asserts (<code>UBL-CR-*</code>/<code>CII-*</code>) "
      "— pure syntax-layer restrictions like &ldquo;this element must not "
      "appear&rdquo; or &ldquo;at most one of X&rdquo;. A restricted data-driven "
      "evaluator mirrors "
      "<strong>%(ubl_proven)d of %(ubl_total)d UBL + %(cii_proven)d of "
      "%(cii_total)d CII</strong> of these per binding, "
      "each differential-proven against the official Schematron at "
      "<strong>0 divergences</strong>; the remaining %(open_total)d "
      "(%(ubl_open)d UBL + %(cii_open)d CII) are "
      "machine-listed as known-open in <code>COVERAGE.md</code>, never guessed. "
      "They surface under a distinct <code>syntax_bindings</code> category in "
      "the <code>--json</code> output as advisory warnings that never change the "
      "exit code, kept strictly separate from the 297 business-rule count.</p>"
      % _SYNTAX_BINDING)
    w('<ul class="rules">')
    w('<li><a href="%s">Coverage matrix (COVERAGE.md)</a> — the authoritative '
      "per-rule inventory: every asserted rule, the syntax it is proven in, "
      "its severity, and every deliberate exclusion with verbatim artifact "
      "evidence.</li>" % _h(_REPO_COVERAGE))
    w('<li><a href="%s">Remediation catalog</a> — 297 machine-readable '
      "entries (rule, plain-language fix, XML location, severity, English and "
      "German), the single source of truth these rule pages are generated "
      "from.</li>" % _h(_REPO_REMEDIATION))
    w("</ul>")

    w('<h2>Reproduce these numbers yourself</h2>')
    w("<p>Every count on this page is rebuilt from the vendored official "
      "artifacts by a single committed entrypoint &mdash; nothing here is a "
      "hand-typed figure. From a checkout of <code>einvoice/</code>, run the "
      "exact command the repository README documents:</p>")
    w('<pre><code>%s</code></pre>'
      % _h("PYTHONPATH=$HOME/.local/lib/python3.10/site-packages "
           "python3 prove.py"))
    w('<p><a href="%s"><code>prove.py</code></a> re-runs the full differential '
      "harness over every leg plus the conformance corpus, asserts the "
      "divergence count against the official CEN / KoSIT Schematron, and "
      "prints the coverage headline recomputed live this run (it reads no "
      "number from a string literal, so a stale figure cannot slip through). "
      "It exits non-zero on any failure and takes a few minutes. The "
      "authoritative per-rule inventory those figures roll up from is the "
      '<a href="%s">coverage matrix (COVERAGE.md)</a>; consult it rather than '
      "any digit copied into prose here, which could drift.</p>"
      % (_h(_REPO_PROVE), _h(_REPO_COVERAGE)))

    w('<h2>Honest scope</h2>')
    w("<p>Auditable, but not a legal guarantee. "
      + _claim("green-not-legal-conformance",
               "A green result means &ldquo;no implemented fatal rule "
               "fired&rdquo;, not &ldquo;certified legally conformant&rdquo;")
      + ": every fireable official "
      "<code>BR-CL-*</code> code-list check is now implemented in both "
      "syntaxes (the ids the engine does not assert are documented deliberate "
      "exclusions — never-firing <code>test=\"true()\"</code> tautologies), "
      + _claim("no-xsd", "structural XSD validation is not performed")
      + ", and "
      + _claim("creditnote-validated",
               "a UBL 2.1 <code>CreditNote</code> (root "
               "<code>CreditNote-2:CreditNote</code>) is validated through "
               "the same EN 16931 engine as an <code>Invoice</code>")
      + ". The exact implemented set and its limits "
      "are written up in the repository README, <code>COVERAGE.md</code> and "
      "<code>CORRECTNESS.md</code>.</p>")
    w("<p>Weighing this against the free official toolchain? Read the honest "
      '<a href="compare/index.html">comparison with the official KoSIT '
      "validator and Mustangproject</a> — what each is best at, and exactly "
      "when to prefer them over this tool.</p>")

    w('<div class="onramp" id="onramp">')
    w("<h2>Free on-ramp</h2>")
    w("<p>New here? The fastest way in is the "
      '<a href="walkthrough/index.html">5-minute worked walkthrough</a>: it '
      "takes a broken XRechnung invoice, runs the checker, shows the real "
      "report it prints, and applies the two-element fix until the invoice "
      "passes.</p>")
    # FIRST-USE snippet (T-VHERG.9): the landing taught no command at all, so
    # an arriving evaluator had nothing to copy.
    #
    # T-VHOUT.1 — SHOW WHAT THE TOOL SAYS BACK, NOT JUST WHAT TO TYPE.
    # Re-measured on the LIVE page 2026-08-13: https://verifyhash.com/einvoice/
    # served 200 / 41,554 B with 8 <pre> blocks; extracting every block,
    # stripping tags, unescaping and classifying each line by its first token
    # gave 8 COMMANDS and 0 OUTPUTS. The entire product IS the report it emits,
    # so a page that shows only the commands inverts the order a German
    # evaluator compares in: the KoSIT validator's output is five seconds of
    # searching away, ours required an install first.
    #
    # The defect is the RATIO, not the count. This stays the 2nd of 8 blocks
    # and NO 9th block is added — the one block a first-time evaluator actually
    # reads simply gains the engine's real answer, so the page goes from
    # 8 blocks / 0 outputs to 8 blocks / 1 output without getting longer in
    # commands.
    #
    # PROVENANCE — nothing below is hand-typed. The PASS body is lifted
    # verbatim from QUICKSTART.md:182-183 and the FAIL body from
    # QUICKSTART.md:207-214. That donor is not prose someone once pasted: it is
    # pinned character-for-character against the live engine by
    # test_docs_example_output.py, which replays QUICKSTART's own
    # `cat > invoice.xml <<'XML'` heredoc plus the `sed … > broken.xml`
    # derivation inside a tempdir OUTSIDE the repo and byte-compares stdout to
    # the shown block; test_quickstart.py additionally re-runs the commands.
    # So this block cannot drift from the engine without a registered gate
    # going red. QUICKSTART's filenames are already this page's own
    # placeholders (invoice.xml / broken.xml), and QUICKSTART never mentions
    # `examples/`, so the checkout-labelling rule in
    # test_site_command_truth.py cannot fire on it.
    #
    # NOT captured by driving the CLI at render time: `grep -n
    # 'subprocess\|check_output' gen_site.py` returns ZERO hits — this
    # generator has no process-execution machinery — and adding some would make
    # site generation depend on a working install of the package it documents,
    # to duplicate a guarantee two registered gates already provide.
    #
    # The install line keeps the exact spelling www/validate/index.html ships
    # (render_validate's pip-install fallback): one taught first run across the
    # site, no second spelling to drift. The block is deliberately no longer
    # BYTE-IDENTICAL to that one, because only this one carries the verdicts.
    w("<p>Or go straight to a verdict on an invoice of your own &mdash; "
      + _MIN_PYTHON_NBSP + ", zero dependencies. Here is the whole first run, "
      "including what the checker prints back:</p>")
    w("<pre><code>$ python3 -m pip install verifyhash-einvoice\n"
      "$ einvoice validate --profile xrechnung invoice.xml\n"
      "PASS: invoice.xml (all implemented fatal rules, profile=xrechnung)\n"
      "Syntax-binding warnings: 0\n"
      "\n"
      "$ sed '/BuyerReference/d' invoice.xml &gt; broken.xml\n"
      "$ einvoice validate --profile xrechnung broken.xml; echo \"exit=$?\"\n"
      "FAIL: broken.xml\n"
      "  BR-DE-15: The element 'Buyer reference' (BT-10) must be "
      "transmitted.\n"
      "  offending element: cbc:BuyerReference\n"
      "  how to fix: einvoice --explain BR-DE-15\n"
      "  rule page:  https://verifyhash.com/einvoice/rules/BR-DE-15/\n"
      "  1 finding(s) total: 1 fatal, 0 non-fatal (--format json carries "
      "every field of each)\n"
      "Syntax-binding warnings: 0\n"
      "exit=1</code></pre>")
    w("<p><strong>That is real output, not a mock-up.</strong> Both verdict "
      "bodies are lifted character-for-character from the "
      "repository&rsquo;s <code>QUICKSTART.md</code>, where a build gate "
      "replays the same commands in a scratch directory and byte-compares the "
      "engine&rsquo;s stdout against them, so they cannot drift out of date "
      "silently. They were produced by a repository checkout at "
      "<strong>einvoice&nbsp;%s</strong>, running on the minimal sample "
      "invoice QUICKSTART writes out &mdash; not on a customer file. This "
      "site and the PyPI wheel publish on separate schedules, so the build "
      "<code>pip install</code> hands you can be older than the one above: on "
      "2026-08-13 the newest release on PyPI was 0.2.9. Run "
      "<code>einvoice --version</code> against your own install before "
      "assuming these bytes reproduce character-for-character.</p>"
      % _h(_ENGINE_VERSION))
    w("<p>The exit code is the contract a CI gate should read, not the summary "
      "text: 0 means no implemented fatal rule fired, 1 means at least one "
      "did, 3 means the file could not be read as XML. "
      "<code>--profile xrechnung</code> adds the German KoSIT layer on top of "
      "EN&nbsp;16931; drop it for the European core rules alone, but note the "
      "asymmetry &mdash; a clean <code>en16931</code> run says nothing about "
      "the German layer. Add <code>--format json</code> for the full finding "
      "list. Every failure prints both routes to a fix: "
      "<code>einvoice --explain BR-DE-15</code> gives the remediation entry "
      "offline for any rule id you get back, and the <code>rule page:</code> "
      'URL resolves to <a href="rules/BR-DE-15/index.html">the BR-DE-15 '
      "page</a> here &mdash; the rule text, the official German KoSIT "
      "wording, the business term it binds (BT-10) and the fix.</p>")
    # ZUGFeRD / FACTUR-X PDF CONTAINER AS INPUT (T-VHDE.2). This route was
    # UNTAGGED prose on this page and entirely ABSENT from the German page —
    # www/de/'s only zugferd sentence was "eine rohe CII-.xml braucht keinen
    # PDF-Container", which a German buyer reads as a REFUSAL. Because the
    # English sentence carried no data-claim slug, test_de_claim_parity.py
    # could not see the asymmetry at all: registering the slug is what makes
    # the guard bind. ZUGFeRD is a GERMAN standard, so this is a top-three
    # question on the German surface, not a footnote.
    #
    # The limits below are NOT decoration: they are re-measured on the
    # fixtures that ship in this repository (corpus/pdf/), and the honest
    # limit prose here is the English twin of QUICKSTART.de.md section 3 —
    # neither page may keep the capability sentence while dropping them.
    # ZUGFeRD is written "2.x" deliberately (c&d 90): 2.5 shipped and
    # falsifies nothing here, and pinning a minor version would age into a
    # lie. Nothing in this block may be phrased so that CII reads as being
    # supported ONLY through a PDF container — raw CII .xml is first-class
    # and the lead paragraph above says so (test_www_claims.py's
    # CII_ABSENCE_DENIALS).
    w("<p><strong>A ZUGFeRD 2.x / Factur-X PDF is valid input.</strong> "
      "The hybrid container is not a separate product to us: a PDF/A-3 "
      "e-invoice carries the very same <code>rsm:%s</code> XML as an embedded "
      "attachment, so you hand the container to the command you already "
      "know. "
      % _h(_CII_ROOT)
      + _claim("pdf-container-input",
               "<code>einvoice validate invoice.pdf</code> pulls that "
               "attachment out <strong>with the Python standard library "
               "alone</strong> &mdash; no PyPDF, no Ghostscript, no network "
               "&mdash; and grades it under <em>exactly</em> the rules it "
               "would apply to the same XML on its own. It is <strong>not a "
               "second engine</strong>: the extracted CII runs through the "
               "identical <code>rules.ALL_RULES</code> core, with the same "
               "<code>--profile</code> values and the same exit codes as a "
               "loose <code>.xml</code>. <code>validate-batch</code> walks "
               "PDFs the same way")
      + ":</p>")
    w("<pre><code>einvoice validate --profile xrechnung invoice.pdf</code>"
      "</pre>")
    w("<p>On the Factur-X fixture that ships in this repository "
      "(<code>corpus/pdf/facturx-valid.pdf</code>, a repository checkout "
      "file, not a wheel file), <code>einvoice validate</code> exits "
      "<strong>0</strong> under the CLI&rsquo;s default <code>en16931</code> "
      "profile and <strong>1</strong> with <code>--profile xrechnung</code> "
      "&mdash; three fatal violations (<code>BR-DE-23-b</code>, "
      "<code>BR-DE-31</code>, <code>BR-TMP-3</code>) and two warnings. The "
      "German CIUS layer applies to a container&rsquo;s payload exactly as it "
      "does to loose XML; the packaging changes nothing about which rules "
      "fire.</p>")
    w("<p>The extractor is a PDF reader for the <strong>classic case</strong>, "
      "and it says so instead of guessing. An encrypted PDF "
      "(<code>/Encrypt</code>), a cross-reference-stream / object-stream "
      "layout (PDF&nbsp;1.5+ with no classic <code>trailer</code>), a "
      "truncated file and an unknown stream filter cannot be opened: each of "
      "those runs ends with <strong>exit code 3</strong>, the literal token "
      "<code>unsupported-container</code>, and one line naming the concrete "
      "cause &mdash; never a guess, and never a false <code>0</code>. In "
      "practice the PDF/A-3 files real ERP exporters write are the classic "
      "case; a PDF rewritten by an optimiser may not be. Two further limits "
      "worth knowing before you wire this into CI: only the "
      "<strong>first</strong> embedded invoice file specification is read, "
      "and the <code>FX-CONTAINER-*</code> checks "
      "(<code>/AFRelationship</code>, <code>/AF</code>, the XMP Factur-X "
      "profile and whether it agrees with the CII&rsquo;s "
      "<code>CustomizationID</code>, the PDF/A-3 marker) grade the "
      "<em>packaging</em> rather than the invoice &mdash; they are reported "
      "by <code>python3 -m einvoice.report &lt;invoice.pdf&gt;</code>, by "
      "<code>validate-batch</code> and by <code>einvoice validate --format "
      "&lt;fmt&gt; &lt;invoice.pdf&gt;</code>, but not in single-file "
      "<code>validate</code>&rsquo;s default text output or its "
      "<code>--json</code>, which carry the invoice verdict.</p>")
    # CI-POLICY CAPABILITY (T-VHSELL.1): the argument that beats a free
    # official validator on ergonomics — gate a legacy corpus without a
    # day-one red build — was unstated on every page. ONE claim covers the
    # pair (validate-batch + --fail-on); its limits are load-bearing, not a
    # footnote: --baseline is REFUSED on validate-batch (exit 2, measured), so
    # a corpus is gated FILE-BY-FILE and nothing here may imply otherwise.
    # Every `einvoice validate-batch` spelling on the page carries
    # --profile xrechnung, because batch obeys the default profile (en16931)
    # exactly like `validate` does.
    w("<p>Turning the checker on over invoices you <em>already</em> have is a "
      "different job from validating one new file, and two mechanisms exist "
      "for it. "
      + _claim("batch-and-fail-on",
               "The <code>validate-batch</code> subcommand takes a directory "
               "or a glob, walks it recursively, validates every "
               "<code>.xml</code> and <code>.pdf</code> invoice it finds "
               "(dotfiles and dot-directories skipped) and prints <strong>one "
               "aggregate verdict</strong> &mdash; a "
               "<code>PASS</code>/<code>FAIL</code>/<code>ERROR</code> line "
               "per file, the totals, and a &ldquo;most violated "
               "rules&rdquo; ranking &mdash; while "
               "<code>--fail-on=fatal|warning|information</code> sets the "
               "severity at which the exit code turns non-zero, so your team "
               "picks its own gate height instead of inheriting ours")
      + " (<code>fatal</code> is the default: warnings and information "
      "findings are reported but do not fail the build; the other two values "
      "make them fail it):</p>")
    w("<pre><code>einvoice validate-batch --profile xrechnung "
      "--fail-on=fatal invoices/</code></pre>")
    w("<p>Three things to know before you write that job. "
      "<code>--profile xrechnung</code> is not decoration &mdash; batch obeys "
      "the same default profile as every other subcommand "
      "(<code>en16931</code>), so omitting it grades the European core rules "
      "without the German KoSIT layer. The aggregate shape exists for "
      "<code>json</code>, <code>junit</code> and <code>text</code> "
      "<em>only</em>; the other six formats describe a single invoice, and "
      "asking for one over a directory is refused with exit&nbsp;2 and a "
      "message naming the three &mdash; exactly the split "
      "<code>einvoice --help</code> prints. And a legacy corpus is gated "
      "<strong>file-by-file</strong> in a CI loop: <code>--baseline</code>, "
      "the regression diff that fails a run only on findings that are "
      "<em>new</em> since a stored report, is deliberately refused on the "
      "batch subcommand (exit&nbsp;2 &mdash; one stored single-invoice report "
      "has nothing to diff against an aggregate), so there is no single call "
      "that freezes a whole archive. Loop "
      "<code>einvoice validate --baseline prev.json invoice.xml</code> per "
      "file if you want that, or hold the batch gate at "
      "<code>--fail-on=fatal</code> and raise it once the backlog is clean. "
      + _claim("green-not-legal-conformance",
               "Either way, a green aggregate means &ldquo;no implemented "
               "fatal rule fired&rdquo;, not &ldquo;certified legally "
               "conformant&rdquo;")
      + ".</p>")
    # REGRESSION-GATE MODE (T-VHGATE.2). The batch paragraph above names
    # --baseline only to say where it is REFUSED; the capability itself was
    # never stated on any page we own, which left "we win on ergonomics + CI"
    # an UNDERCLAIM on our own highest-intent surfaces. ONE claim slug,
    # emitted TWICE here (a claim span cannot straddle two paragraphs) and
    # paired on the German landing page by the same slug.
    #
    # NOTHING HERE IS NEW BEHAVIOUR. The exit rows are EXIT-CODES.md's
    # `--baseline` table, the capture is the RECOMMENDED one T-VHGATE.8 moved
    # onto `python3 -m einvoice.report --profile <p> --format json` (the only
    # capture that records `profile`, so the profile check is not silently
    # skipped), and BOTH shown lines carry the SAME --profile because a
    # mismatch is a hard exit-2 refusal. Both limits are load-bearing and may
    # not be dropped to make the claim cleaner: pre-existing fatals are
    # TOLERATED by design (migration tool, not a conformance verdict), and
    # `validate-batch --baseline` is refused (exit 2), so a corpus is gated
    # FILE-BY-FILE — the same limit the batch claim above already states, from
    # the other side, never contradicted here.
    w("<p><strong>Freeze what is already broken; fail on what breaks "
      "next.</strong> That file-by-file loop deserves a closer look, because "
      "it is the mechanism that makes an existing archive adoptable at all. "
      + _claim("baseline-regression-gate",
               "<code>--baseline &lt;prev-report.json&gt;</code> turns "
               "<code>einvoice validate</code> into a <strong>regression "
               "gate</strong>: it validates the invoice now, diffs the "
               "findings against a JSON report you captured earlier, and "
               "turns the exit code non-zero <em>only</em> for a violation "
               "that is <strong>new</strong> since that report. Nothing new "
               "&mdash; exit&nbsp;0, even if the invoice still carries every "
               "fatal it carried yesterday. One new fatal &mdash; "
               "exit&nbsp;1, and the "
               "<code>einvoice-conformance-diff/v1</code> document names it "
               "in <code>new_violations</code>; the findings you fixed show "
               "up in <code>resolved_violations</code>, so progress is "
               "visible in the same artifact")
      + ". A supplier archive that fails four rules per invoice can go into "
      "CI this afternoon and still block the fifth:</p>")
    w("<pre><code>python3 -m einvoice.report --profile xrechnung "
      "--format json invoice.xml &gt; prev-report.json\n"
      "einvoice validate --baseline prev-report.json --profile xrechnung "
      "invoice.xml</code></pre>")
    w("<p>"
      + _claim("baseline-regression-gate",
               "Three details about those two lines, then the two limits "
               "that decide whether this is the right tool. The capture runs "
               "<code>python3 -m einvoice.report</code> rather than "
               "<code>einvoice validate --json</code> because only that "
               "entry point writes <code>profile</code> into the report it "
               "produces &mdash; a baseline that declares none still diffs, "
               "but a profile mismatch can no longer be caught: you get one "
               "<code>note:</code> line on stderr saying the profile could "
               "not be checked, not the refusal. That capture "
               "<strong>exits&nbsp;1</strong> "
               "on an invoice that fails and writes the full report anyway; "
               "the non-zero capture exit is the expected outcome, not an "
               "error, so do not let a <code>set -e</code> shell swallow the "
               "run. And both lines carry the same "
               "<code>--profile xrechnung</code>: capture and gate must "
               "agree, or the run is refused with <strong>exit&nbsp;2</strong> "
               "naming both profiles, rather than grading your flag change "
               "as a regression. Now the limits. The diff "
               "<strong>tolerates pre-existing fatals by design</strong> "
               "&mdash; that is the entire point of the flag &mdash; so a "
               "green <code>--baseline</code> run means &ldquo;nothing got "
               "worse&rdquo;, never &ldquo;this invoice conforms&rdquo;: it "
               "is a <em>migration</em> instrument, and the conformance "
               "verdict is the same command with the flag left off. And it "
               "diffs <strong>one</strong> invoice against <strong>one</strong> "
               "stored report: <code>validate-batch --baseline</code> is "
               "refused with exit&nbsp;2, so a legacy corpus is gated "
               "file-by-file in a CI loop with one stored report per "
               "invoice &mdash; there is no single call that freezes a whole "
               "archive")
      + ".</p>")
    # PROJECT CONFIG FILE (T-VHDE.3 half B, from T-VHCFG.1(a)). The feature
    # that most shortens "embedding took minutes instead of an afternoon" was
    # documented in README.md / QUICKSTART.md / EXIT-CODES.md and advertised
    # on the PyPI storefront, but had NEVER been mentioned on any page of the
    # site — so a prospect comparing us against KoSIT (configured through XML
    # scenario files) could not learn we have it at all. ONE claim slug covers
    # the pair (the file + --show-config), emitted TWICE on this page: once
    # for the capability, once for the four limits, because a claim span
    # cannot straddle two paragraphs and the limits are not decoration.
    #
    # NO BEHAVIOUR IS DESCRIBED HERE THAT config.py DOES NOT ALREADY HAVE.
    # The key list is config.RECOGNIZED_KEYS verbatim (exactly three), the
    # precedence sentence is config.py's own, and `einvoice --show-config` is
    # spelled the way README.md and cli.USAGE spell it (test_site_command_
    # truth.py checks the shown command line against cli.COMMAND_SURFACE).
    # The einvoice.report limit is stated because T-VHGATE.8 put the
    # RECOMMENDED baseline capture on that entry point — the one place a
    # reader would most reasonably expect the config file to apply, and the
    # one place it does not.
    w("<p><strong>Pin the policy once, in the repository.</strong> The same "
      "three choices &mdash; output form, gate height, message language "
      "&mdash; end up typed in three places: the CI job, the pre-commit "
      "hook, and whatever a developer runs locally. They drift, and the "
      "first symptom is a build that fails on a machine where it passed. "
      + _claim("project-config-file",
               "Drop a <code>.einvoice.toml</code> in the project root "
               "&mdash; or add a <code>[tool.einvoice]</code> table to the "
               "<code>pyproject.toml</code> you already have &mdash; and it "
               "sets the defaults for <strong>exactly three keys</strong>: "
               "<code>format</code>, <code>fail-on</code> and "
               "<code>lang</code>. Those three are the whole vocabulary; "
               "there is no fourth key and no key that turns rules on or "
               "off. <code>einvoice --show-config</code> then prints each "
               "resolved value <em>together with where it came from</em> "
               "&mdash; <code>flag</code>, the config filename, or "
               "<code>default</code> &mdash; reading no invoice and running "
               "no validation")
      + ", so &ldquo;why is CI stricter than my laptop?&rdquo; is one "
      "command to settle:</p>")
    w("<pre><code>einvoice --show-config</code></pre>")
    w("<p>On a project with no config file that prints "
      "<code>format: text (source: default)</code>, "
      "<code>fail-on: fatal (source: default)</code> and "
      "<code>lang: en (source: default)</code>; a two-line "
      "<code>.einvoice.toml</code> containing <code>lang = \"de\"</code> is "
      "enough to make a flagless <code>einvoice validate --profile "
      "xrechnung invoice.xml</code> report its findings in German. "
      + _claim("project-config-file",
               "Four limits are worth knowing before you commit the file. "
               "When <strong>both</strong> files exist, "
               "<code>.einvoice.toml</code> <strong>wins outright</strong> "
               "&mdash; the <code>[tool.einvoice]</code> table is not merged "
               "into it and is not even read, so a broken table sitting "
               "beside a good <code>.einvoice.toml</code> changes nothing "
               "and fixing the table changes nothing either. The config "
               "layer belongs to the <code>einvoice</code> console script "
               "<em>only</em>: <code>python3 -m einvoice.report</code> "
               "reads no <code>.einvoice.toml</code> and no "
               "<code>[tool.einvoice]</code> table at all, which is worth "
               "saying out loud because the recommended way to capture a "
               "<code>--baseline</code> report runs on exactly that entry "
               "point &mdash; pass those settings on its command line. A "
               "<em>misconfigured</em> file is a usage error, "
               "<strong>exit&nbsp;2</strong>, naming the offending file and "
               "key: an unknown key, a non-string value or an unparseable "
               "file stops the run rather than quietly falling back to the "
               "built-in defaults. And an explicit flag on the command line "
               "still wins: the order is <strong>flag &gt; config file &gt; "
               "built-in default</strong>, so the file changes what you get "
               "when you say nothing, never what you get when you say "
               "something")
      + ".</p>")
    # CONFORMANCE RECEIPT (T-VHRCPT.1): the one capability here that is not a
    # faster copy of a free official validator — a compact, recomputable
    # document that pins WHICH bytes were graded to WHAT verdict — was
    # unstated on every page we own. ONE claim slug covers the pair (emit +
    # --verify). Both limits below are load-bearing, not decoration: the
    # digest covers the BODY and is not self-covering
    # (RECEIPT-VERIFICATION.md), and the receipt records no time by default
    # (receipt.py: determinism is the product). Nothing here may read as a
    # legal or archiving certificate — the green-verdict meaning is the
    # EXISTING green-not-legal-conformance wording, reused, not a second one.
    w("<p><strong>A receipt for the verdict.</strong> A validation run is "
      "ephemeral: the exit code scrolls past, and nothing is left beside the "
      "archived invoice recording what was actually checked. "
      + _claim("conformance-receipt",
               "<code>einvoice receipt &lt;invoice.xml&gt;</code> emits a "
               "small deterministic JSON document that pins <em>which "
               "bytes</em> were graded &mdash; <code>input_sha256</code>, the "
               "SHA-256 of the input document's raw bytes &mdash; under which "
               "profile and which engine version, to what verdict, with the "
               "id and message of every fatal rule that fired, all wrapped "
               "with a <code>content_sha256</code> taken over the "
               "canonicalised body; and <code>einvoice receipt --verify "
               "&lt;receipt.json&gt;</code> recomputes that digest and "
               "compares it in one command, offline, with no server and "
               "nothing uploaded")
      + ":</p>")
    w("<pre><code>einvoice receipt invoice.xml &gt; receipt.json\n"
      "einvoice receipt --verify receipt.json</code></pre>")
    w("<p>Read that as <strong>tamper-evident</strong>, and no stronger. "
      "<code>content_sha256</code> is a digest of the body <em>only</em> and "
      "is not part of its own pre-image, so editing any body field &mdash; or "
      "corrupting the stored hash itself &mdash; is caught, while a "
      "coordinated rewrite that edits the body <em>and</em> recomputes the "
      "hash over the forgery is internally consistent and verifies clean. "
      "Closing that gap needs an anchor outside the document: compare "
      "<code>content_sha256</code> against an independently held copy of it, "
      "or re-run validation on the original bytes the receipt identifies via "
      "<code>input_sha256</code> and check the body matches. The exact "
      "recompute recipe, in any language, is written out in "
      "<code>RECEIPT-VERIFICATION.md</code> in a source checkout. The "
      "document deliberately carries no wall-clock time by default: identical "
      "input bytes and profile produce a byte-identical receipt on every run, "
      "so it records <em>what</em> was graded, not when. "
      + _claim("green-not-legal-conformance",
               "And it is a record, not a certificate &mdash; a green verdict "
               "inside it means &ldquo;no implemented fatal rule fired&rdquo;, "
               "not &ldquo;certified legally conformant&rdquo;")
      + ".</p>")
    # GERMAN ARCHIVABLE CONFORMANCE REPORT (T-VHDE.4). The one artifact we
    # make that a German company actually forwards to a second person — a
    # single self-contained HTML file, written in German, with a footer the
    # recipient can recompute — was stated on NEITHER landing page: `--lang
    # de` appeared only inside the per-rule CLI-message sentence. The two
    # German counts below are load-bearing and must never be merged: 50 is
    # the number of OFFICIAL KoSIT `message_de` strings; 297 is the number
    # of German rule TITLES and FIX HINTS. Different fields, different
    # numbers — conflating them is the exact falsehood four earlier commits
    # had to delete (see README.md's `--lang` section). The green-verdict
    # meaning REUSES the existing green-not-legal-conformance slug; it is
    # never restated in fresh words. Nothing here may be read as a claim
    # about the in-browser validator, which does not render German reports.
    w("<p><strong>A report you can forward.</strong> The terminal summary is "
      "for you. The person who has to act on it is usually someone else "
      "&mdash; the supplier who sent the file, or the accountant who has to "
      "file it &mdash; and neither of them is going to run a CLI. "
      + _claim("german-html-report",
               "<code>--format html</code> turns the same run into a "
               "<em>self-contained</em> conformance document: one HTML file "
               "on stdout with all of its styling inline and <strong>no "
               "external reference at all</strong> &mdash; no script, no "
               "image, no web font, no CDN, no tracker &mdash; and no "
               "wall-clock timestamp, so it renders the same way offline out "
               "of an archive folder in five years, and two runs over the "
               "same invoice produce byte-identical files. Add "
               "<code>--lang de</code> and it is a <em>German</em> document: "
               "German title, headings, status banner and field labels, "
               "<code>&lt;html lang=\"de\"&gt;</code> so the declaration "
               "matches the content, and on every finding a German rule "
               "title and a German <code>Behebung</code> fix instruction. "
               "Its footer records the provenance of the verdict &mdash; the "
               "engine version, the number of business rules asserted, and "
               "the full 64-character attestation digest, never truncated, "
               "because a shortened hash cannot be recomputed &mdash; and "
               "those values are not typed into the report but read from the "
               "same payload <code>einvoice info --json</code> prints, so "
               "the recipient runs <code>einvoice info --json</code> on "
               "their own installation and checks the numbers instead of "
               "trusting ours. A value a build genuinely cannot determine is "
               "left out as a whole line rather than filled in with "
               "&ldquo;unknown&rdquo;: the footer gets shorter, never wrong")
      + ":</p>")
    w("<pre><code>einvoice validate --profile xrechnung --lang de "
      "--format html invoice.xml &gt; bericht.html</code></pre>")
    w("<p>Two different numbers govern how German that document is, and they "
      "are about two different fields. <strong>Exactly 50 of the 297 "
      "rules</strong> carry an <em>official</em> German message: the "
      "catalog entries tagged <code>de_source == \"kosit\"</code>, whose "
      "vendored KoSIT <code>&lt;sch:assert&gt;</code> text is itself German "
      "(the German-authored <code>BR-DE-*</code> / <code>BR-DE-CVD-*</code> "
      "/ <code>BR-TMP-*</code> / <code>BR-DEX</code> family), taken over "
      "word for word. A finding outside those 50 keeps the authoritative "
      "English sentence and <em>says so</em>: the paragraph is marked "
      "<code>[en]</code>, tagged <code>lang=\"en\"</code>, and a note in the "
      "document explains the marker &mdash; showing the binding original is "
      "more honest than inventing a German sentence for a rule the standard "
      "never wrote one for. The rule <strong>titles</strong> and the "
      "<code>Behebung</code> <strong>fix hints</strong> are a separate "
      "matter: those are German for <strong>all 297</strong> rules, and the "
      "report records <em>per rule</em> where that German came from &mdash; "
      "official KoSIT wording for the 50, a translation this project wrote "
      "for the remaining 247 (every one of the 297 fix hints is ours, the "
      "50 included). That per-rule marking is the whole point: our prose is "
      "never handed to a reader as the standard's. "
      + _claim("green-not-legal-conformance",
               "And a green report is not legal conformance &mdash; it means "
               "&ldquo;no implemented fatal rule fired&rdquo;, not "
               "&ldquo;certified legally conformant&rdquo;")
      + ".</p>")
    w("<p>Everything is free and open source (Apache-2.0). Start here:</p>")
    w('<ul class="rules">')
    w('<li><a href="%s">Repository README</a> — install '
      "(%s, or "
      "<code>pip install .</code> / copy the package dir from a checkout when "
      "you need an offline, exactly-pinned copy), the CLI, and the full "
      "honest scope.</li>"
      % (_h(_REPO_README),
         _claim("pypi-published",
                "<code>pip install verifyhash-einvoice</code> from PyPI")))
    w('<li><a href="%s">CI conformance gate recipe</a> '
      "(<code>einvoice/ci/</code>) — copy-paste POSIX&nbsp;sh + GitHub&nbsp;"
      "Actions / GitLab&nbsp;CI that fails a build on any non-conformant "
      "invoice and names the violated rule ID.</li>" % _h(_REPO_CI))
    w('<li><a href="%s">GitHub Action</a> (<code>einvoice/action/</code>) — a '
      "<code>uses:</code>-pinnable composite action that surfaces each finding "
      "as an inline PR annotation via SARIF.</li>" % _h(_REPO_ACTION))
    w("</ul>")
    w("</div>")

    w("<h2>Try it in your browser — zero install</h2>")
    w("<p>Want a verdict before installing anything? The "
      '<a href="validate/index.html">in-browser validator</a> runs the same '
      "engine on your machine via WebAssembly (Pyodide): drop an XRechnung "
      "XML or a ZUGFeRD/Factur-X PDF and read the findings, each linked to "
      "its rule page. %s — after an explicit "
      "one-time runtime download (~%d&nbsp;MB), validation happens entirely "
      "in your browser.</p>"
      % (_claim("invoice-never-uploaded",
                "The invoice is never uploaded"), PYODIDE_APPROX_MB))

    w("<h2>Browse the rules</h2>")
    w('<p>Every rule the engine can fire has its own reference page — what it '
      "requires, the BT/BG terms it touches, the XML location, a one-line fix, "
      "the severity, and the verbatim official Schematron assert (English and "
      'German). Start at the <a href="rules/index.html">rule index, grouped by '
      "family</a>.</p>")

    w("<h2>Safe on untrusted input</h2>")
    w("<p>The invoices you validate arrive from <strong>untrusted "
      "suppliers</strong>, so the XML parser is hardened against the classic "
      "entity attacks. It uses only the Python standard library "
      "(<code>xml.etree</code> / expat, no <code>lxml</code>, no "
      "<code>defusedxml</code>): a <code>&lt;!DOCTYPE&gt;</code> — internal or "
      "external subset — is rejected before any entity can be defined, so "
      "entity <em>definition</em> and <em>expansion</em> never happen "
      "(billion-laughs and quadratic-blowup payloads abort in constant time "
      "and memory instead of exploding), and %s. "
      "A hostile document is folded into the engine's ordinary "
      "<em>not-well-formed</em> outcome (its own report finding, CLI exit "
      "code&nbsp;3) — a bounded, actionable result, never a crash, a hang, or "
      "a silent pass — and this adds <strong>zero runtime dependencies</strong>. "
      'This is documented in the &ldquo;Untrusted input / XML entity '
      'handling&rdquo; section of <a href="%s">SECURITY.md</a> and proven '
      "end-to-end by <code>test_security.py</code> and "
      "<code>test_robustness.py</code>.</p>"
      % (_claim("no-external-entity-resolution",
                "no external entity or external DTD is ever resolved — expat "
                "opens no <code>file://</code> or <code>http://</code> URL, "
                "so an <code>XXE</code> pointed at <code>/etc/passwd</code> "
                "or an internal host reads and fetches nothing"),
         _h(_REPO_SECURITY)))

    # ---- German landing section (lang="de") --------------------------------
    # Full content parity with the English sections above: same facts, same
    # numbers, same caveats, same cross-links — honestly written German, not a
    # thin teaser. The site's bilingual model is per-page (matching the rule
    # pages and the licensing page), so the German landing lives here.
    w('<section lang="de">')
    w("<h2>Auf Deutsch: EN-16931-/XRechnung-Konformit&auml;t</h2>")
    w('<p><strong><a href="de/index.html">Deutschsprachige Produkt- und '
      "Schnellstart-Seite</a></strong> &mdash; was das Werkzeug ist, was es "
      "ehrlich abdeckt (und was nicht), Installation, erste Pr&uuml;fung und "
      "CI-Anbindung, komplett auf Deutsch.</p>")
    w("<p><strong>einvoice</strong> ist ein Konformit&auml;tspr&uuml;fer ohne "
      "Abh&auml;ngigkeiten (reine Python-3-Standardbibliothek — kein Java, "
      "kein Saxon, keine Schematron-Toolchain, keine Netzwerkzugriffe) "
      "f&uuml;r elektronische Rechnungen nach <strong>EN&nbsp;16931</strong>, "
      "mit Fokus auf die deutsche <strong>XRechnung</strong> (UBL&nbsp;2.1 "
      "<code>Invoice</code> und UN/CEFACT CII). Er l&auml;uft offline gegen "
      "eine mitgelieferte, auditierbare Kopie des offiziellen Regelwerks — "
      "und damit unver&auml;ndert in jeder CI-Pipeline.</p>")
    w("<p>Der Pr&uuml;fer setzt <strong>297 Gesch&auml;ftsregeln</strong> "
      # 219 + the 4 deliberate test="true()" exclusions = 223, per CEN
      # universe — the figure COVERAGE.md ("en16931-ubl / en16931-cii: 219
      # implemented + 4 excluded + 0 missing = 223") and the English prose 25
      # lines above both carry. This German sentence still said "215", which
      # is stale AND arithmetically impossible next to the "4 Tautologien"
      # sentence it sits beside (215 + 4 = 219, not 223): a German-only
      # figure with no English twin, i.e. the exact asymmetry class this page
      # is now data-claim-guarded against. Corrected under T-VHTRUTH.4.
      "durch: 219 der 223 offiziellen EN-16931-<code>BR-*</code>-Regeln je "
      "CEN-Syntax-Universum (UBL und CII), die vollst&auml;ndige deutsche "
      "XRechnung-Schicht (<code>BR-DE-*</code>, <code>BR-DEX-*</code>, "
      "<code>BR-DE-CVD-*</code>, <code>BR-TMP-*</code>) sowie die 21 "
      "<code>PEPPOL-EN16931-R*</code>-Regeln, die KoSIT im offiziellen "
      "XRechnung-Schematron-Artefakt mitliefert — nur diese von KoSIT "
      "mitgelieferte Teilmenge, <em>keine</em> Unterst&uuml;tzung f&uuml;r "
      "Peppol&nbsp;BIS Billing&nbsp;3.0. Die maschinell gepr&uuml;fte "
      "L&uuml;cke (&bdquo;fireable-missing&ldquo;) ist in beiden "
      "CEN-Universen <strong>0</strong>: Jede offizielle "
      "<code>BR-*</code>-Regel, die tats&auml;chlich ausl&ouml;sen kann, wird "
      "entweder durchgesetzt oder ist eine dokumentierte, begr&uuml;ndete "
      "Ausnahme. Das ist bewusst <em>keine</em> pauschale "
      "100-%-Behauptung: 4 offizielle Regeln (<code>BR-CO-05</code>&#8211;"
      "<code>BR-CO-08</code>) sind in den CEN-Artefakten als w&ouml;rtliche "
      '<code>test="true()"</code>-Tautologien ausgeliefert — sie k&ouml;nnen '
      "nie ausl&ouml;sen, ein differentieller Beweis ist f&uuml;r sie "
      "konstruktionsbedingt unm&ouml;glich.</p>")
    w("<p>Die letzte eingestandene L&uuml;cke im KoSIT-XRechnung-Artefakt — "
      "die Clean-Vehicle-Directive-Familie (<code>BR-DE-CVD-*</code>, "
      "<code>BR-TMP-*</code>) — ist mit differentiellem Beweis in beiden "
      "Syntaxen <strong>geschlossen</strong>. Die Beweis-Parit&auml;t "
      "zwischen UBL und CII wird maschinell nachgehalten und von einem Test "
      "live neu berechnet, statt in Prosa eingefroren zu werden (Stand "
      "2026-07-23: 281 von 297 Regeln auf beiden Syntaxen bewiesen, 0 "
      "CII-ausl&ouml;sbare Regeln auf der Arbeitsliste). Alle "
      "Differentiall&auml;ufe gegen das offizielle Schematron laufen mit "
      "<strong>0 Abweichungen</strong>.</p>")
    w("<p>Ehrlicher Geltungsbereich: Ein gr&uuml;nes Ergebnis bedeutet "
      "&bdquo;keine implementierte fatale Regel hat ausgel&ouml;st&ldquo;, "
      "nicht &bdquo;rechtsverbindlich konform&ldquo; — jede ausl&ouml;sbare "
      "offizielle <code>BR-CL-*</code>-Codelisten-Pr&uuml;fung ist in beiden "
      "Syntaxen implementiert, eine XSD-Strukturvalidierung findet nicht statt. "
      'Details und Einstieg: die <a href="%s">Abdeckungsmatrix '
      "(COVERAGE.md)</a> als ma&szlig;gebliches Regelinventar, der "
      '<a href="%s">Korrektur-Katalog (remediation_catalog.json)</a> mit 297 '
      'maschinenlesbaren Eintr&auml;gen, das <a href="%s">CI-Rezept</a> '
      "(POSIX&nbsp;sh + GitHub&nbsp;Actions / GitLab&nbsp;CI) und die "
      '<a href="licensing/index.html">Lizenzseite</a> (Apache-2.0 f&uuml;r '
      "alle; kommerzielle Lizenz auf Anfrage). Jede Regel hat eine eigene "
      '<a href="rules/index.html">Referenzseite</a> auf Englisch und '
      "Deutsch.</p>"
      % (_h(_REPO_COVERAGE), _h(_REPO_REMEDIATION), _h(_REPO_CI)))
    w("<h2>Sicher bei nicht vertrauensw&uuml;rdigen Eingaben</h2>")
    w("<p>Die gepr&uuml;ften Rechnungen stammen von <strong>nicht "
      "vertrauensw&uuml;rdigen Lieferanten</strong>, daher ist der XML-Parser "
      "gegen die klassischen Entity-Angriffe geh&auml;rtet. Er nutzt "
      "ausschlie&szlig;lich die Python-Standardbibliothek "
      "(<code>xml.etree</code> / expat, kein <code>lxml</code>, kein "
      "<code>defusedxml</code>): Ein <code>&lt;!DOCTYPE&gt;</code> — interne "
      "oder externe Teilmenge — wird abgewiesen, bevor eine Entity definiert "
      "werden kann, sodass Entity-<em>Definition</em> und -<em>Expansion</em> "
      "gar nicht erst stattfinden (Billion-Laughs- und "
      "Quadratic-Blowup-Angriffe brechen in konstanter Zeit und konstantem "
      "Speicher ab), und keine externe Entity und kein externes DTD wird je "
      "aufgel&ouml;st — expat &ouml;ffnet keine <code>file://</code>- oder "
      "<code>http://</code>-URL, ein <code>XXE</code> auf "
      "<code>/etc/passwd</code> oder einen internen Host liest und l&auml;dt "
      "nichts. Eine b&ouml;sartige Eingabe f&auml;llt in das gew&ouml;hnliche "
      "<em>not-well-formed</em>-Ergebnis (eigener Report-Befund, CLI-Exit-Code "
      "3) — ein begrenztes, verwertbares Resultat, nie ein Absturz, ein "
      "H&auml;nger oder ein stilles Durchwinken — und das ohne <strong>jede "
      "zus&auml;tzliche Laufzeitabh&auml;ngigkeit</strong>. Dokumentiert im "
      "Abschnitt &bdquo;Untrusted input / XML entity handling&ldquo; der "
      '<a href="%s">SECURITY.md</a>, end-to-end belegt durch '
      "<code>test_security.py</code> und <code>test_robustness.py</code>.</p>"
      % _h(_REPO_SECURITY))
    w("</section>")

    w("<footer>")
    w('Free and open source under Apache-2.0 for everyone; closed-source '
      'vendors who need commercial terms can read the '
      '<a href="licensing/index.html">licensing page</a>; evaluators can read '
      'the honest <a href="compare/index.html">KoSIT / Mustangproject '
      'comparison</a>. ')
    w("Generated from <code>remediation_catalog.json</code> (single source of "
      "truth) by <code>gen_site.py</code>. Self-contained: this page opens "
      "offline with no network requests.")
    w("</footer>")
    w("</main>")
    w("</body>")
    w("</html>")
    return "\n".join(p) + "\n"


# Licensing-only styling, appended inside the single shared <style> block (no
# second stylesheet) so it never touches any other page. ONE constant shared by
# the English and the German licensing page: the two editions must look the
# same, and a style tweak may never land on only one of them.
_LICENSING_STYLE = (
    "\n.tiers { border: 1px solid #d0d7de; border-radius: .6rem;"
    " padding: 1rem 1.2rem; margin: 1.2rem 0; }"
    "\n.tiers h3 { margin: 0 0 .2rem; font-size: 1.05rem; }"
    "\n.tiers .price { font-weight: 700; font-size: 1.15rem; }"
    "\n.buy { display: inline-block; background: #1f883d; color: #ffffff;"
    " padding: .55rem 1.1rem; border-radius: .5rem; text-decoration: none;"
    " font-weight: 700; margin: .4rem 0; }"
    "\n.buy:hover { background: #1a7f37; text-decoration: none; }"
    "\n.buy-fallback { font-weight: 600; }"
    "\n@media (prefers-color-scheme: dark) {"
    " .tiers { border-color: #30363d; } }")

# hreflang alternates for the licensing PAGE PAIR (T-VHDEV.3). One tuple
# consumed by BOTH renderers, so the English and the German edition are
# guaranteed to declare the identical en/de/x-default set and can never drift
# apart. x-default points at the English edition (the canonical language),
# exactly as the landing / walkthrough / validator pairs already do.
def _licensing_alternates():
    return (("en", _url_licensing()),
            ("de", _url_de_licensing()),
            ("x-default", _url_licensing()))


def render_licensing():
    """The licensing page (``www/licensing/index.html``) — pure, deterministic.

    Dual-license terms that SELL honestly (T-BUY.1): the einvoice engine is
    open source under Apache-2.0 for everyone (repo LICENSE linked). Because
    Apache-2.0 already permits closed-source embedding at no cost, the paid
    commercial license does NOT sell permission or "compliance" — it sells
    support and prioritised rule-corpus updates, at a published, self-serve
    price ($29 single developer, $290 whole vendor team).
    HONESTY LINES enforced in the text itself: state plainly that you do NOT
    need this to embed the engine; NO fear/compliance-pressure, NO
    sales-call/negotiated-contract/metered-API language. The checkout link is
    sourced from the single committed CHECKOUT_URL placeholder — when empty (as
    committed) an honest "Checkout opening shortly — email hello@verifyhash.com"
    fallback renders instead of a dead link. Same self-containment contract as
    every other surface page: one inline <style>, absolute canonical from
    BASE_URL, no <script>, no external CSS/JS/CDN/font. Includes a short German
    summary section (``lang="de"``), matching the site's additive-German style,
    which links on to the FULL German edition at ``www/de/licensing/`` — the
    same page pair the ``en``/``de``/``x-default`` hreflang alternates in the
    head declare (:func:`_licensing_alternates`, T-VHDEV.3).
    """
    title = ("Licensing — Apache-2.0 open source, $29 / $290 commercial "
             "license — einvoice")
    description = ("How the einvoice EN 16931 / XRechnung validator is "
                   "licensed: Apache-2.0 open source and free for everyone, "
                   "including closed-source embedding. A $29 (single "
                   "developer) or $290 (whole vendor team) commercial license "
                   "adds support and prioritised rule-corpus updates — never "
                   "required to use the engine.")
    style_extra = _LICENSING_STYLE
    p = []
    w = p.append
    # Structured data: the visible "einvoice / Licensing" trail, nothing more.
    # NO `offers` node: CHECKOUT_URL is empty and the page says in words that
    # checkout is not open, so no availability could be stated honestly.
    w(_doc_head(title, description, _url_licensing(), style_extra=style_extra,
                alternates=_licensing_alternates(),
                ld=_ld_breadcrumb((("einvoice", _url_landing()),
                                   ("Licensing", _url_licensing())))))
    w("<body>")
    w("<main>")
    # Breadcrumb (relative, offline-resolvable): this page is
    # www/licensing/index.html, so the landing is ../index.html.
    w('<p class="crumb"><a href="../index.html">einvoice</a> / Licensing</p>')
    w("<h1>Licensing</h1>")
    w('<p class="lead">The <code>einvoice</code> EN&nbsp;16931 / XRechnung '
      "conformance engine is <strong>open source under the Apache License "
      "2.0</strong> — free for everyone, including embedding it inside a "
      "closed-source product. An optional <strong>commercial license</strong> "
      "(<strong>$29</strong> for one developer, <strong>$290</strong> for a "
      "whole vendor team) adds support and prioritised rule-corpus updates. "
      "It buys convenience, not permission — you "
      "never need it to run or embed the engine.</p>")

    w("<h2>Open source for everyone (Apache-2.0)</h2>")
    w("<p>Every part of the engine — the validator package, the vendored rule "
      "corpus integration, the CI recipes, the GitHub Action and this "
      "reference site generator — is licensed under the "
      '<a href="%s">Apache License 2.0</a> (the <code>LICENSE</code> file at '
      "the repository root). That grant is the same for a hobbyist, a "
      "consultancy and a commercial ERP vendor: you may use, modify, embed "
      "and redistribute the code, including inside closed-source products, "
      "at no cost.</p>" % _h(_REPO_LICENSE))
    w("<p>The Apache-2.0 conditions are the usual ones: keep the license text "
      "and the attribution in the "
      '<a href="%s"><code>einvoice/NOTICE</code></a> file with any '
      "redistribution, and mark files you changed. The license also contains "
      "an express patent grant and — like all open-source licenses — provides "
      "the software <em>as is</em>, with no warranty and no indemnity.</p>"
      % _h(_REPO_NOTICE))

    w("<h2>Commercial license — $29 and $290</h2>")
    w("<p>Apache-2.0 already lets you embed, modify and ship the engine inside "
      "a closed-source product at no cost, so the commercial license is not "
      "about permission and it is not a compliance requirement. It is a small, "
      "self-serve purchase that adds the practical extras a running product "
      "wants: a person to email and a heads-up when the rule corpus changes. "
      "Two flat prices, "
      "one-time, no contract to negotiate and no call to book:</p>")

    w('<div class="tiers">')
    w("<h3>Single developer &mdash; <span class=\"price\">$29</span></h3>")
    w("<p>For one developer embedding <code>einvoice</code> in a product. "
      "Covers:</p>")
    w('<ul class="rules">')
    w("<li><strong>Email support</strong> from the maintainer for integration "
      "questions (best-effort, typically same working day).</li>")
    w("<li><strong>Rule-corpus update notices</strong> — a heads-up when the "
      "EN&nbsp;16931 / XRechnung rule set changes, so your validation stays "
      "current.</li>")
    w("</ul>")
    w("<h3>Vendor team &mdash; <span class=\"price\">$290</span></h3>")
    w("<p>The same two things, but for an <strong>entire company / vendor "
      "team</strong> (any number of developers) rather than one person, plus "
      "priority on support replies and corpus-update notices. If your ERP, "
      "billing or e-invoicing platform ships <code>einvoice</code>, this is "
      "the one to buy.</p>")
    w('</div>')

    # Checkout: sourced from the single committed CHECKOUT_URL placeholder. When
    # empty (as committed) an HONEST fallback renders — never a dead link. When
    # the human pastes the hosted-checkout URL into CHECKOUT_URL and re-runs the
    # generator, a real self-serve "buy" button renders instead.
    if CHECKOUT_URL:
        w('<p><a class="buy" href="%s">Buy a commercial license '
          "&mdash; secure checkout</a></p>" % _h(CHECKOUT_URL))
    else:
        w('<p class="buy-fallback">Checkout is not open yet &mdash; we are not '
          "taking payments while the sales setup is completed. Email "
          "%s with questions, or to be notified the moment licensing opens; "
          "the published prices above are the prices you&rsquo;ll pay.</p>"
          % _h(COMMERCIAL_EMAIL))

    w("<p>What the price is <em>not</em>: it is not a fee for using the engine, "
      "not tied to any legal or tax &ldquo;compliance&rdquo; obligation, and "
      "not metered by request volume. You can use, embed and redistribute "
      "<code>einvoice</code> forever under Apache-2.0 without paying anything. "
      "The commercial license simply buys you the support and update notices "
      "described above.</p>")

    w("<h2>The free official tools</h2>")
    w("<p>So the picture is complete: the "
      '<a href="%s">KoSIT validator</a> is the <strong>official</strong> '
      "reference implementation for XRechnung checking, and it is free and "
      'open source; <a href="%s">Mustangproject</a> is free open-source '
      "software too. Both cost you nothing, and no license on this page "
      "replaces them or is required by them. Which tool is right for which "
      "job &mdash; including the points where the other two do more (XSD "
      "schema validation, complete Peppol BIS ecosystems, writing ZUGFeRD "
      'PDFs) &mdash; is set out in the honest <a href="../compare/index.html">'
      "comparison</a>.</p>" % (_h(_KOSIT_VALIDATOR_URL), _h(_MUSTANG_URL)))

    w("<h2>Questions, or want to know when checkout opens?</h2>")
    w("<p>Email <a href=\"mailto:%s\">%s</a> &mdash; the private commercial "
      "contact for licensing; you do not have to open a public issue. Ask "
      "anything, or just say &ldquo;tell me when I can buy&rdquo; and "
      "you&rsquo;ll hear back when checkout opens. "
      "The <a href=\"%s\">source and issue tracker</a> stay on GitHub for "
      "bugs and code.</p>" % (_h(COMMERCIAL_EMAIL), _h(COMMERCIAL_EMAIL),
                              _h(_REPO_ISSUES)))

    w('<section lang="de">')
    w("<h2>Kurzfassung (Deutsch)</h2>")
    w("<p>Der <code>einvoice</code>-Konformit&auml;tspr&uuml;fer f&uuml;r "
      "EN&nbsp;16931 / XRechnung ist f&uuml;r alle Open Source unter der "
      "Apache-Lizenz&nbsp;2.0 &mdash; kostenlose Nutzung, Einbettung und "
      "Weitergabe, auch kommerziell und auch in Closed-Source-Produkten, "
      "sofern die Apache-2.0-Bedingungen eingehalten werden (Lizenztext und "
      "<code>NOTICE</code>-Hinweis beilegen, &Auml;nderungen kennzeichnen). "
      "Die Apache-2.0-Lizenz erlaubt das Einbetten in Closed-Source-Produkte "
      "bereits kostenlos; die kommerzielle Lizenz ist daher keine "
      "Nutzungserlaubnis und keine Compliance-Pflicht, sondern kauft nur "
      "Support und bevorzugte Hinweise auf Regel-Updates. "
      "Zwei feste Preise, einmalig, ohne Vertragsverhandlung: "
      "<strong>$29</strong> f&uuml;r einen einzelnen Entwickler, "
      "<strong>$290</strong> f&uuml;r ein ganzes Anbieter-Team. Der Checkout "
      "ist noch nicht ge&ouml;ffnet &mdash; Fragen und Kaufinteresse: "
      "<a href=\"mailto:%s\">%s</a>.</p>" % (_h(COMMERCIAL_EMAIL),
                                             _h(COMMERCIAL_EMAIL)))
    # Full German edition of THIS page (T-VHDEV.3) — same terms, same prices,
    # in German. Declared as an hreflang alternate in the head above; this is
    # the human-visible way there.
    w("<p>Die vollst&auml;ndige deutsche Fassung dieser Seite: "
      "<a href=\"../de/licensing/index.html\">Lizenzierung auf Deutsch</a> "
      "&mdash; dieselben Bedingungen, dieselben Preise.</p>")
    w("</section>")

    w("<footer>")
    w("Generated by <code>gen_site.py</code>. Self-contained: this page opens "
      "offline with no network requests. The authoritative license text is "
      "the repository <code>LICENSE</code> file; this page is a plain-language "
      "summary, not a replacement for it.")
    w("</footer>")
    w("</main>")
    w("</body>")
    w("</html>")
    return "\n".join(p) + "\n"



def render_de_licensing():
    """German edition of the licensing page (``www/de/licensing/index.html``).

    A TRANSLATION of :func:`render_licensing`'s argument, never a stronger or
    different one (T-VHDEV.3). The terms it states are the SAME terms: the
    engine is Apache-2.0 open source and free for everyone, closed-source
    embedding included; the OPTIONAL commercial license adds email support and
    prioritised rule-corpus update notices at the SAME published prices,
    ``$29`` for one developer and ``$290`` for a whole vendor team. Nothing
    German-specific may appear here — no EUR price, no local discount, no
    deadline, no urgency, no compliance pressure, no sales call, no negotiated
    contract. The German mandate is what creates this reader; it is NOT an
    argument for buying a license, and this page never uses it as one.

    Checkout follows the same single committed :data:`CHECKOUT_URL`
    placeholder as the English page: when it is empty (as committed) the
    honest German "checkout is not open yet" fallback renders instead of a
    dead or invented link, and when a human pastes a real hosted-checkout URL
    both editions grow a real button from the same constant.

    The free official alternatives (KoSIT validator, Mustangproject) are named
    as plainly here as the English surface names them: both are free and open
    source, and KoSIT's is the official reference implementation. Same
    self-containment contract as every surface page: one inline <style> (the
    shared :data:`_LICENSING_STYLE`), absolute canonical from BASE_URL,
    hreflang alternates BOTH directions with the English page, no <script>, no
    external CSS/JS/CDN/font.
    """
    title = ("Lizenzierung — Apache-2.0 Open Source, kommerzielle Lizenz "
             "$29 / $290 — einvoice")
    description = ("Wie der einvoice-Konformitätsprüfer für EN 16931 / "
                   "XRechnung lizenziert ist: Apache-2.0, Open Source und für "
                   "alle kostenlos — auch für die Einbettung in "
                   "Closed-Source-Produkte. Die optionale kommerzielle Lizenz "
                   "($29 für einen Entwickler, $290 für ein ganzes "
                   "Anbieter-Team) kauft Support und bevorzugte Hinweise auf "
                   "Regel-Updates, nie die Nutzungserlaubnis.")
    p = []
    w = p.append
    # Structured data: the visible German trail, nothing more. NO `offers`
    # node — CHECKOUT_URL is empty and this page says so in words, exactly
    # like the English edition.
    w(_doc_head(title, description, _url_de_licensing(), lang="de",
                style_extra=_LICENSING_STYLE,
                alternates=_licensing_alternates(),
                ld=_ld_breadcrumb((("einvoice", _url_landing()),
                                   ("Deutsch", _url_de()),
                                   ("Lizenzierung", _url_de_licensing())))))
    w("<body>")
    w("<main>")
    # Breadcrumb (relative, offline-resolvable): this page is
    # www/de/licensing/index.html.
    w('<p class="crumb"><a href="../../index.html">einvoice</a> / '
      '<a href="../index.html">Deutsch</a> / Lizenzierung</p>')
    w("<h1>Lizenzierung</h1>")
    w('<p class="lead">Der <code>einvoice</code>-Konformit&auml;tspr&uuml;fer '
      "f&uuml;r EN&nbsp;16931 / XRechnung ist <strong>Open Source unter der "
      "Apache-Lizenz&nbsp;2.0</strong> &mdash; kostenlos f&uuml;r alle, auch "
      "f&uuml;r die Einbettung in ein Closed-Source-Produkt. Eine optionale "
      "<strong>kommerzielle Lizenz</strong> (<strong>$29</strong> f&uuml;r "
      "einen Entwickler, <strong>$290</strong> f&uuml;r ein ganzes "
      "Anbieter-Team) kauft zus&auml;tzlich Support und bevorzugte Hinweise "
      "auf &Auml;nderungen am Regelbestand. Sie kauft Bequemlichkeit, nicht "
      "die Erlaubnis &mdash; zum Ausf&uuml;hren oder Einbetten der Engine "
      "brauchen Sie sie nie.</p>")

    w("<h2>Open Source f&uuml;r alle (Apache-2.0)</h2>")
    w("<p>Alle Bestandteile &mdash; das Pr&uuml;fpaket, die Einbindung des "
      "mitgelieferten Regelbestands, die CI-Rezepte, die GitHub-Action und "
      "der Generator dieser Website &mdash; stehen unter der "
      '<a href="%s">Apache-Lizenz&nbsp;2.0</a> (Datei <code>LICENSE</code> im '
      "Wurzelverzeichnis des Repositorys). Diese Rechteeinr&auml;umung ist "
      "f&uuml;r einen Hobbyisten, ein Beratungshaus und einen kommerziellen "
      "ERP-Anbieter dieselbe: Sie d&uuml;rfen den Code kostenlos nutzen, "
      "&auml;ndern, einbetten und weitergeben &mdash; auch innerhalb eines "
      "Closed-Source-Produkts.</p>" % _h(_REPO_LICENSE))
    w("<p>Die Bedingungen der Apache-2.0 sind die &uuml;blichen: Bei jeder "
      "Weitergabe den Lizenztext und den Urhebervermerk aus der Datei "
      '<a href="%s"><code>einvoice/NOTICE</code></a> beilegen und '
      "ge&auml;nderte Dateien kennzeichnen. Die Lizenz enth&auml;lt "
      "au&szlig;erdem eine ausdr&uuml;ckliche Patentlizenz und stellt die "
      "Software &mdash; wie jede Open-Source-Lizenz &mdash; <em>wie "
      "besehen</em> zur Verf&uuml;gung, ohne Gew&auml;hrleistung und ohne "
      "Freistellung.</p>" % _h(_REPO_NOTICE))

    w("<h2>Woher die Dateien kommen</h2>")
    w("<p>Der Download &auml;ndert sich durch einen Kauf nicht. Das Paket "
      "hei&szlig;t auf <strong>PyPI</strong> "
      "<code>verifyhash-einvoice</code>; Quellcode, Regelbestand und "
      "CI-Rezepte liegen &ouml;ffentlich im "
      '<a href="%s">GitHub-Repository</a>, die Installationsbefehle stehen '
      'im <a href="../index.html">deutschen Schnellstart</a>. Es gibt keinen '
      "gesonderten, &bdquo;lizenzierten&ldquo; Build und keinen Downloadbereich "
      "hinter einer Bezahlschranke: Vor, w&auml;hrend und nach einem Kauf "
      "holen Sie exakt dieselben Dateien von exakt denselben zwei "
      "Stellen.</p>" % _h(_REPO_URL))

    w("<h2>Kommerzielle Lizenz &mdash; $29 und $290</h2>")
    w("<p>Die Apache-2.0-Lizenz erlaubt das Einbetten, &Auml;ndern und "
      "Ausliefern der Engine in einem Closed-Source-Produkt bereits "
      "kostenlos. Die "
      "kommerzielle Lizenz ist deshalb <strong>keine Nutzungserlaubnis</strong> "
      "und <strong>keine Compliance-Pflicht</strong>. Sie ist ein kleiner "
      "Selbstbedienungskauf, der die praktischen Zugaben eines laufenden "
      "Produkts hinzuf&uuml;gt: jemanden, dem Sie schreiben k&ouml;nnen, und "
      "eine Vorwarnung, wenn sich der Regelbestand &auml;ndert. Zwei feste "
      "Preise, einmalig, ohne Vertragsverhandlung und ohne Termin, den Sie "
      "buchen m&uuml;ssen:</p>")

    w('<div class="tiers">')
    w("<h3>Einzelner Entwickler &mdash; <span class=\"price\">$29</span></h3>")
    w("<p>F&uuml;r eine einzelne Person, die <code>einvoice</code> in ein "
      "Produkt einbettet. Enthalten:</p>")
    w('<ul class="rules">')
    w("<li><strong>E-Mail-Support</strong> vom Maintainer bei "
      "Integrationsfragen (nach bestem Bem&uuml;hen, in der Regel am selben "
      "Werktag).</li>")
    w("<li><strong>Hinweise auf Regel-Updates</strong> &mdash; eine "
      "Vorwarnung, wenn sich der Regelbestand von EN&nbsp;16931 / XRechnung "
      "&auml;ndert, damit Ihre Pr&uuml;fung aktuell bleibt.</li>")
    w("</ul>")
    w("<h3>Anbieter-Team &mdash; <span class=\"price\">$290</span></h3>")
    w("<p>Dieselben zwei Dinge, aber f&uuml;r ein <strong>ganzes Unternehmen "
      "bzw. Anbieter-Team</strong> (beliebig viele Entwickler) statt f&uuml;r "
      "eine einzelne Person, dazu Vorrang bei Support-Antworten und bei den "
      "Update-Hinweisen. Wenn Ihre ERP-, Abrechnungs- oder "
      "E-Rechnungs-Plattform <code>einvoice</code> mit ausliefert, ist das "
      "die passende Variante.</p>")
    w('</div>')

    # Checkout: the SAME single committed CHECKOUT_URL placeholder the English
    # page reads. Empty (as committed) => honest German fallback, never a dead
    # link and never an invented URL.
    if CHECKOUT_URL:
        w('<p><a class="buy" href="%s">Kommerzielle Lizenz kaufen '
          "&mdash; sicherer Checkout</a></p>" % _h(CHECKOUT_URL))
    else:
        w('<p class="buy-fallback">Der Checkout ist noch nicht ge&ouml;ffnet '
          "&mdash; solange die Verkaufsabwicklung eingerichtet wird, nehmen "
          "wir keine Zahlungen an. Schreiben Sie an %s, wenn Sie Fragen haben "
          "oder benachrichtigt werden m&ouml;chten, sobald die Lizenzierung "
          "&ouml;ffnet; die oben genannten Preise sind die Preise, die Sie "
          "dann zahlen.</p>" % _h(COMMERCIAL_EMAIL))

    w("<p>Was der Preis <em>nicht</em> ist: keine Geb&uuml;hr f&uuml;r die "
      "Nutzung der Engine, an keine rechtliche oder steuerliche "
      "&bdquo;Compliance&ldquo;-Pflicht gekn&uuml;pft und nicht nach "
      "Anfragevolumen abgerechnet. Sie d&uuml;rfen <code>einvoice</code> "
      "unter Apache-2.0 dauerhaft nutzen, einbetten und weitergeben, ohne "
      "irgendetwas zu bezahlen. Die kommerzielle Lizenz kauft ausschlie&szlig;"
      "lich den oben beschriebenen Support und die Update-Hinweise.</p>")

    w("<h2>Die kostenlosen offiziellen Werkzeuge</h2>")
    w("<p>Damit die Einordnung stimmt: Der "
      '<a href="%s">KoSIT-Validator</a> ist die <strong>offizielle</strong> '
      "Referenzimplementierung f&uuml;r die XRechnung-Pr&uuml;fung und ist "
      'kostenlos und quelloffen; auch <a href="%s">Mustangproject</a> ist '
      "kostenlose Open-Source-Software. Beide kosten Sie nichts, und keine "
      "Lizenz auf dieser Seite ersetzt sie oder wird von ihnen verlangt. "
      "Welches Werkzeug wof&uuml;r taugt &mdash; einschlie&szlig;lich der "
      "Punkte, an denen die beiden anderen mehr k&ouml;nnen (XSD-Pr&uuml;fung, "
      "vollst&auml;ndige Peppol-BIS-&Ouml;kosysteme, das Schreiben von "
      "ZUGFeRD-PDFs) &mdash; steht im ehrlichen "
      '<a href="../../compare/index.html">Vergleich</a> '
      "(englischsprachig).</p>" % (_h(_KOSIT_VALIDATOR_URL), _h(_MUSTANG_URL)))

    w("<h2>Fragen, oder Bescheid bekommen, wenn der Checkout &ouml;ffnet?</h2>")
    w("<p>Schreiben Sie an <a href=\"mailto:%s\">%s</a> &mdash; das ist der "
      "private kommerzielle Kontakt f&uuml;r Lizenzfragen; Sie m&uuml;ssen "
      "daf&uuml;r kein &ouml;ffentliches Issue anlegen. Fragen Sie, was Sie "
      "wollen, oder sagen Sie einfach &bdquo;bitte Bescheid geben, wenn ich "
      "kaufen kann&ldquo;. F&uuml;r Fehler und Code bleiben "
      "<a href=\"%s\">Quellcode und Issue-Tracker</a> auf GitHub. "
      "Die englische Fassung dieser Seite: "
      "<a href=\"../../licensing/index.html\">Licensing</a> &mdash; "
      "dieselben Bedingungen, dieselben Preise.</p>"
      % (_h(COMMERCIAL_EMAIL), _h(COMMERCIAL_EMAIL), _h(_REPO_ISSUES)))

    w("<footer>")
    w("Generiert von <code>gen_site.py</code>. Diese Seite ist "
      "eigenst&auml;ndig und &ouml;ffnet offline ohne Netzwerkzugriffe. "
      "Ma&szlig;geblich ist der Lizenztext in der Datei <code>LICENSE</code> "
      "des Repositorys; diese Seite ist eine Zusammenfassung in einfacher "
      "Sprache und ersetzt ihn nicht. Sie ist auch keine Rechtsberatung.")
    w("</footer>")
    w("</main>")
    w("</body>")
    w("</html>")
    return "\n".join(p) + "\n"


# External anchor targets for the comparison page — the two alternatives'
# public homes plus the official Schematron artifact our differential proof
# runs against. Plain navigated anchors (never fetched resources), exactly
# like the _REPO_* links above.
_KOSIT_VALIDATOR_URL = "https://github.com/itplr-kosit/validator"
_KOSIT_SCHEMATRON_URL = "https://github.com/itplr-kosit/xrechnung-schematron"
_MUSTANG_URL = "https://github.com/ZUGFeRD/mustangproject"


def render_compare():
    """The honest comparison page (``www/compare/index.html``) — pure.

    Answers the evaluator question "why not the free official KoSIT validator,
    or Mustangproject?" strictly factually (T-VHCMP.1). HARD HONESTY LINES,
    enforced in the copy itself: both alternatives are FREE; the KoSIT
    validator is the OFFICIAL reference implementation; our own correctness
    claim DERIVES FROM their Schematron artifact (stated explicitly); and a
    "when to prefer them" section concedes what they do that we do not (XSD
    schema validation, full Peppol BIS ecosystems, writing ZUGFeRD PDFs). No
    FUD, no fabricated figures.

    DATA DISCIPLINE: every figure about OUR engine is computed at render time
    from the live registries (``coverage.engine_fireable_ids()``, the Peppol
    id sets, ``report.REPORT_FORMATS``, the ``cli`` exit-code constants) and
    is wrapped in a ``data-claim`` attribute; test_site.py re-reads the same
    registries and fails if any emitted figure disagrees (claims-drift guard).
    NO hand-typed engine figure appears in this template.

    ENGLISH-only by design (the VHDE thin-content cap) — deliberately no
    ``/de/`` variant and no hreflang pair. Same self-containment contract as
    every surface page: one inline <style>, absolute canonical from BASE_URL,
    no <script>, no external CSS/JS/CDN/font.
    """
    n_rules = len(_coverage.engine_fireable_ids())
    n_peppol = len(_coverage.peppol_ubl_rule_ids()
                   | _coverage.peppol_cii_rule_ids())
    # German-coverage counts for the "Report language" row (T-VHCMP.1), read
    # from the live remediation catalog rather than typed, and kept as TWO
    # DISTINCT numbers because they measure two different fields:
    #   n_catalog_rules  — entries carrying a German title_de + fix_de (all)
    #   n_kosit_german   — entries whose de_source == "kosit", i.e. the ones
    #                      whose OFFICIAL KoSIT <sch:assert> text is itself
    #                      German and is quoted verbatim as message_de.
    # Flattening these into one number is the exact falsehood README.md's
    # `--lang` section and EXIT-CODES.md go out of their way to prevent.
    _cat = _remediation.load_catalog()
    n_catalog_rules = sum(1 for e in _cat.values()
                          if e.get("title_de") and e.get("fix_de"))
    n_kosit_german = sum(1 for e in _cat.values()
                         if e.get("de_source") == "kosit")
    formats = _REPORT_FORMATS
    formats_html = ", ".join('<code data-claim="report-format">%s</code>'
                             % _h(f) for f in formats)
    exit_ok = _cli.EXIT_OK
    exit_fail = _cli.EXIT_FAIL
    exit_usage = _cli.EXIT_USAGE
    exit_parse = _cli.EXIT_PARSE

    title = ("einvoice vs. the official KoSIT validator and Mustangproject — "
             "an honest comparison")
    description = ("Should you use the free official KoSIT validator, "
                   "Mustangproject, or einvoice for EN 16931 / XRechnung "
                   "checking? An honest comparison: what each tool is best "
                   "at, %d differentially-proven business rules, %d CI output "
                   "formats, and exactly when to prefer the alternatives."
                   % (n_rules, len(formats)))
    # Comparison-table styling only, appended inside the single shared <style>
    # block (no second stylesheet, no external sheet).
    style_extra = (
        # The 4-column table is intrinsically wider than a phone viewport;
        # the scroll wrapper confines the overflow to the table itself
        # (horizontal pan inside the box) instead of widening the whole
        # document, which is what a 390px render check flags.
        "\n.cmp-scroll { overflow-x: auto; -webkit-overflow-scrolling: touch;"
        " margin: 1.2rem 0; max-width: 100%; }"
        "\ntable.cmp { border-collapse: collapse; width: 100%;"
        " min-width: 34rem; margin: 0; font-size: .9rem; }"
        "\ntable.cmp th, table.cmp td { border: 1px solid #d0d7de;"
        " padding: .45rem .6rem; text-align: left; vertical-align: top; }"
        "\ntable.cmp th { background: #f6f8fa; }"
        "\n@media (prefers-color-scheme: dark) {"
        " table.cmp th, table.cmp td { border-color: #30363d; }"
        " table.cmp th { background: #161b22; } }")
    p = []
    w = p.append
    # Structured data: the visible "einvoice / Comparison" trail.
    w(_doc_head(title, description, _url_compare(), style_extra=style_extra,
                ld=_ld_breadcrumb((("einvoice", _url_landing()),
                                   ("Comparison", _url_compare())))))
    w("<body>")
    w("<main>")
    # Breadcrumb (relative, offline-resolvable): this page is
    # www/compare/index.html, so the landing is ../index.html.
    w('<p class="crumb"><a href="../index.html">einvoice</a> / Comparison</p>')
    w("<h1>Why not KoSIT or Mustangproject?</h1>")
    w('<p class="lead">Fair question — it is the first one every German ERP '
      "developer should ask. The <strong>official KoSIT validator</strong> and "
      "<strong>Mustangproject</strong> are both free, mature, and in wide "
      "production use; for several jobs they are the better choice, and this "
      "page says exactly which jobs those are. <code>einvoice</code> earns its "
      "place on one axis only: it is a <strong>zero-dependency, pure-Python, "
      "CI-native</strong> conformance gate — no Java, no Saxon, no Schematron "
      "toolchain — whose correctness is differentially proven "
      "<em>against</em> the official KoSIT artifact.</p>")

    # ---- What each tool is (strictly factual) ------------------------------
    w("<h2>What each tool is</h2>")
    w("<p><strong><a href=\"%s\">KoSIT validator</a></strong> — the official "
      "validation tool from the Koordinierungsstelle f&uuml;r IT-Standards "
      "(KoSIT), the body that publishes the XRechnung standard itself. It is "
      "the <strong>reference implementation</strong>: a Java tool that runs "
      "the official XSD schema validation <em>and</em> the official "
      "Schematron business rules via an XSLT pipeline. Free and open source. "
      "When the KoSIT validator and anything else disagree, the KoSIT "
      "validator is right by definition.</p>" % _h(_KOSIT_VALIDATOR_URL))
    w("<p><strong><a href=\"%s\">Mustangproject</a></strong> — a free, "
      "open-source Java library and CLI centred on "
      "<strong>ZUGFeRD&nbsp;/&nbsp;Factur-X</strong>: hybrid e-invoices that "
      "embed the structured XML inside a PDF/A-3. Its standout capability is "
      "that it <strong>writes</strong> invoices, not just validates them — it "
      "can create a ZUGFeRD PDF from your data or embed XML into an existing "
      "PDF, and it validates what it reads. If you need to <em>produce</em> "
      "hybrid PDF invoices from Java, it is the obvious tool.</p>"
      % _h(_MUSTANG_URL))
    w("<p><strong><code>einvoice</code></strong> (this project) — a "
      "validation-only conformance gate in <strong>pure Python&nbsp;3 "
      "standard library</strong> (zero runtime dependencies, fully offline). "
      'It asserts <strong><span data-claim="rule-count">%d</span> EN&nbsp;'
      "16931 / XRechnung business rules</strong>, each differentially proven "
      "at <strong>0 divergences</strong> against the official "
      '<a href="%s">KoSIT XRechnung Schematron artifact</a> — see the honest '
      "dependency note below. It emits %s reports, ships a "
      '<code>uses:</code>-pinnable <a href="%s">GitHub Action</a> and a '
      "pre-commit hook, and documents every rule on a per-rule reference "
      "page in English and German.</p>"
      % (n_rules, _h(_KOSIT_SCHEMATRON_URL), formats_html,
         _h(_REPO_ACTION)))

    # ---- Our correctness claim DERIVES FROM their artifact -----------------
    w("<h2>Our correctness claim derives from KoSIT&rsquo;s artifact</h2>")
    w("<p>Being explicit about the relationship: <code>einvoice</code> is not "
      "an independent reading of the EN&nbsp;16931 specification. Its "
      "correctness claim <strong>derives from the official KoSIT/CEN "
      "Schematron artifacts</strong> — a differential harness runs this "
      "engine and the official Schematron side by side over generated and "
      "official test invoices and requires <strong>0 divergences</strong> on "
      "every proven rule, in both the UBL and CII syntax bindings. The "
      "official artifact is the ground truth; this engine is a re-"
      "implementation proven equivalent against it, rule by rule. Without "
      "KoSIT&rsquo;s published artifact that proof would be impossible, "
      "which is one more reason this page has no interest in talking the "
      "official toolchain down.</p>")

    # ---- Side-by-side table (strictly factual) -----------------------------
    w("<h2>Side by side</h2>")
    w('<div class="cmp-scroll">')
    w('<table class="cmp">')
    w("<tr><th></th><th><code>einvoice</code></th><th>KoSIT validator</th>"
      "<th>Mustangproject</th></tr>")
    w("<tr><th>Runtime</th>"
      "<td>Pure Python&nbsp;3 standard library — zero dependencies, no "
      "toolchain</td>"
      "<td>Java (JRE) + Saxon XSLT pipeline</td>"
      "<td>Java (JRE), library or CLI</td></tr>")
    w("<tr><th>Official status</th>"
      "<td>Independent; proven against the official artifact</td>"
      "<td><strong>The official reference implementation</strong></td>"
      "<td>Community open source, widely used</td></tr>")
    w("<tr><th>Price</th>"
      "<td>Free (Apache-2.0); optional $29&nbsp;/&nbsp;$290 support "
      "license</td>"
      "<td>Free, open source</td>"
      "<td>Free, open source</td></tr>")
    w("<tr><th>XSD schema validation</th>"
      "<td><strong>No</strong> — business rules only</td>"
      "<td>Yes</td>"
      "<td>Yes (ZUGFeRD&nbsp;/&nbsp;Factur-X focus)</td></tr>")
    w("<tr><th>EN 16931 / XRechnung business rules</th>"
      '<td><span data-claim="rule-count">%d</span> rules, differential-proven '
      "at 0 divergences</td>"
      "<td>Yes — runs the official Schematron itself</td>"
      "<td>Yes, for the profiles it targets</td></tr>" % n_rules)
    # Input syntaxes (T-VHCIISELL.1; hybrid-PDF input added T-VHCMP.1).
    # Strictly factual, and NOT a competitor claim. The einvoice cell is the
    # dispatch seam einvoice.validate actually implements (root localname from
    # _CII_ROOT, carried in a data-claim so test_site.py binds it back to the
    # engine) PLUS the Factur-X / ZUGFeRD PDF/A-3 route, worded off the
    # PUBLISHED CLI's own `einvoice --help`: "validate <invoice.xml|
    # invoice.pdf|->  ... a UBL/CII XML file, a Factur-X/ZUGFeRD PDF/A-3
    # container (the embedded XML is extracted and graded)". READING a hybrid
    # PDF is not exclusive to Mustangproject and this row no longer implies it
    # is; WRITING one still is, which the "Writes / creates invoices" row below
    # says plainly and which this cell points at. The KoSIT cell only restates
    # what this page already asserts above — that the official Schematron
    # artifact carries both a UBL and a CII binding (the two legs our own
    # differential proof runs against). Nothing negative about either
    # alternative.
    w("<tr><th>Input syntaxes accepted</th>"
      "<td>Both XRechnung syntaxes, <strong>directly</strong>: UBL&nbsp;2.1 "
      "<code>Invoice</code>&nbsp;/&nbsp;<code>CreditNote</code> and UN/CEFACT "
      'CII <code data-claim="cii-root">rsm:%s</code> — dispatched on the root '
      "element, no syntax flag, no wrapper needed for a raw "
      "<code>.xml</code>. <strong>Also a Factur-X&nbsp;/&nbsp;ZUGFeRD "
      "PDF/A-3 container</strong>: <code>einvoice validate invoice.pdf</code> "
      "extracts the embedded XML and grades it with the same rules and the "
      "same exit codes</td>"
      "<td>The same two syntaxes — the official Schematron artifact carries "
      "both a UBL and a CII binding (the two legs our differential proof runs "
      "against, above)</td>"
      "<td>The same two syntaxes, and the ZUGFeRD&nbsp;/&nbsp;Factur-X "
      "hybrid PDFs that are its documented focus — of the three it is the "
      "only one that also <em>writes</em> them, two rows below</td></tr>"
      % _h(_CII_ROOT))
    w("<tr><th>Peppol BIS Billing 3.0</th>"
      '<td><strong>No</strong> — only the <span data-claim="peppol-count">'
      "%d</span> <code>PEPPOL-EN16931-R*</code> rules KoSIT vendors inside "
      "the XRechnung artifact</td>"
      "<td>Validates whatever scenario/artifact you configure; the official "
      "ecosystem covers more here</td>"
      "<td>Broader e-invoicing ecosystem support</td></tr>" % n_peppol)
    w("<tr><th>Writes / creates invoices</th>"
      "<td><strong>No</strong> — validation only</td>"
      "<td>No — validation only</td>"
      "<td><strong>Yes</strong> — creates ZUGFeRD PDFs and embeds XML into "
      "PDF/A-3</td></tr>")
    w("<tr><th>CI reports</th>"
      "<td>%s</td>"
      "<td>XML / HTML validation report</td>"
      "<td>Java API and CLI output</td></tr>" % formats_html)
    # REGRESSION GATE (T-VHGATE.2). The capability row behind this page's
    # "ergonomics + CI" argument, which the page previously never named. The
    # einvoice cell states the flag and points at the two limits spelled out
    # in the bullet below; the other two cells state NON-VERIFICATION rather
    # than a guessed absence — this page does not assert a competitor lacks a
    # feature it has not checked for.
    w("<tr><th>Regression gate against a stored report</th>"
      "<td><strong>Yes</strong> &mdash; <code>einvoice validate --baseline "
      "&lt;prev-report.json&gt; --profile &lt;p&gt; &lt;invoice.xml&gt;</code> "
      "fails only on findings that are <strong>new</strong> since a captured "
      "report, so an archive that already fails can be gated today. Two "
      "limits below, both load-bearing</td>"
      "<td><strong>Not verified.</strong> It produces a verdict per run; we "
      "have not checked whether it ships a diff-against-a-stored-report mode, "
      "and this page does not guess one either way</td>"
      "<td><strong>Not verified</strong> &mdash; same, for the same "
      "reason</td></tr>")
    # REPORT LANGUAGE (T-VHCMP.1). The row exists to stop a German reader
    # inferring an English-only limitation that does not exist. It is PARITY,
    # NOT AN ADVANTAGE, and says so in words: KoSIT is the German standards
    # body's own tool and German is its native output — in fact the German
    # assert text we quote is THEIRS. The two counts are read from the live
    # catalog above and must never be flattened into one (50 official KoSIT
    # message_de vs. German titles/fix hints on all catalogued rules); the
    # wording follows README.md's `--lang de` section and EXIT-CODES.md.
    # Nothing here says anything about the in-browser validator, which does
    # NOT render German reports.
    w("<tr><th>Report language</th>"
      "<td>English by default. <code>--lang de</code> swaps the "
      "human-facing text: the terminal summary and the <code>text</code> "
      "report carry the German message, and <code>--lang de --format "
      "html</code> produces a German document &mdash; "
      "<code>&lt;html lang=\"de\"&gt;</code>, German headings, and on every "
      "finding a German rule title plus a German <code>Behebung</code> fix "
      "hint, which the catalog carries for all <strong>%d</strong> rules. "
      "The <em>official</em> KoSIT German assert text is quoted verbatim on "
      "the <strong>%d</strong> rules that publish one "
      "(<code>de_source == \"kosit\"</code>); the other %d keep their "
      "authoritative English assert sentence rather than a machine "
      "translation, marked <code>[en]</code> in the HTML report with a note "
      "explaining the marker. The seven machine report bodies are "
      "byte-identical with and without the flag. <strong>This is parity "
      "with KoSIT, not an advantage over it.</strong></td>"
      "<td><strong>German, natively</strong> &mdash; it is the German "
      "standards body&rsquo;s own tool, and the official German assert text "
      "quoted in our %d-rule column is <em>theirs</em>, taken from the "
      "artifact they publish</td>"
      "<td><strong>Not verified.</strong> We have not checked which report "
      "languages Mustangproject offers, so this page states nothing about "
      "it</td></tr>"
      % (n_catalog_rules, n_kosit_german, n_catalog_rules - n_kosit_german,
         n_kosit_german))
    w("</table>")
    w("</div>")
    w("<p>A caution about the table: the <code>einvoice</code> column is "
      "machine-derived from this engine&rsquo;s own registries; the other two "
      "columns state only what those tools are publicly known for, and where "
      "we were not confident of a detail we described the ecosystem rather "
      "than guessing a feature. Check their documentation for anything "
      "load-bearing.</p>")

    # ---- Where einvoice earns its keep -------------------------------------
    w("<h2>Where <code>einvoice</code> earns its keep</h2>")
    w('<ul class="rules">')
    w("<li><strong>No Java/Saxon toolchain in CI.</strong> The whole engine "
      "is Python&nbsp;3 standard library — <code>dependencies = []</code> — "
      "so the gate runs in any CI image that has <code>python3</code>, "
      "offline, with nothing to install or license.</li>")
    w("<li><strong>CI-native outputs.</strong> One flag switches the report "
      "between %s — SARIF gives inline PR annotations, the GitLab and JUnit "
      "forms surface findings as native CI results.</li>" % formats_html)
    w("<li><strong>A stable exit-code contract.</strong> "
      '<code data-claim="exit-code-ok">%d</code> = no implemented fatal rule '
      'fired, <code data-claim="exit-code-fail">%d</code> = at least one '
      'fatal violation, <code data-claim="exit-code-usage">%d</code> = usage '
      'error, <code data-claim="exit-code-parse">%d</code> = not well-formed '
      "XML. That is the entire integration surface a CI gate needs.</li>"
      % (exit_ok, exit_fail, exit_usage, exit_parse))
    # REGRESSION-GATE CAPABILITY (T-VHGATE.2). Emitted through _claim() with
    # the SAME slug the two landing pages carry, so the registry description
    # and the EN/DE landing pair govern this sentence too. That is additive:
    # test_de_claim_parity.py scopes the landing PAIR only, and this slug IS
    # paired there, so nothing here can become an unpaired landing claim.
    # The command is spelled the way the CLI accepts it (einvoice.cli.USAGE),
    # and BOTH honest limits travel with the claim.
    w("<li><strong>A gate you can switch on over an archive that already "
      "fails.</strong> "
      + _claim("baseline-regression-gate",
               "<code>einvoice validate --baseline &lt;prev-report.json&gt; "
               "--profile &lt;p&gt; &lt;invoice.xml&gt;</code> validates the "
               "invoice now, diffs the findings against a report captured "
               "earlier with <code>python3 -m einvoice.report --profile "
               "&lt;p&gt; --format json</code> (the same "
               "<code>--profile</code> in both &mdash; a mismatch is refused "
               "with exit&nbsp;2 rather than graded as a regression), and "
               "returns a non-zero exit code <em>only</em> for a violation "
               "that is <strong>new</strong> since that report. Two limits "
               "come with it and neither is a footnote. It "
               "<strong>tolerates pre-existing fatals by design</strong> "
               "&mdash; that is the point &mdash; so a green "
               "<code>--baseline</code> run means &ldquo;nothing got "
               "worse&rdquo;, never &ldquo;this invoice conforms&rdquo;: it "
               "is a <em>migration</em> instrument, not a conformance "
               "verdict, and the verdict is the same command without the "
               "flag. And it diffs one invoice against one stored report "
               "&mdash; <code>validate-batch --baseline</code> is refused "
               "with exit&nbsp;2 &mdash; so a legacy corpus is gated "
               "<strong>file-by-file</strong> in a CI loop, one stored "
               "report per invoice")
      + ".</li>")
    w('<li><strong>Pinnable automation.</strong> A <code>uses:</code>-'
      'pinnable <a href="%s">GitHub Action</a>, a copy-paste '
      '<a href="%s">CI recipe</a> (POSIX&nbsp;sh + GitHub&nbsp;Actions / '
      "GitLab&nbsp;CI) and a pre-commit hook ship in the repository.</li>"
      % (_h(_REPO_ACTION), _h(_REPO_CI)))
    w('<li><strong>Per-rule reference pages.</strong> Every asserted rule has '
      'its own page — requirement, BT/BG terms, XML location, one-line fix, '
      "severity, verbatim official assert — in English and German: the "
      '<a href="../rules/index.html">rule index</a>.</li>')
    w("<li><strong>A person to email.</strong> An optional commercial license "
      "($29 single developer / $290 vendor team) adds maintainer support and "
      "rule-corpus update notices — see <a href=\"../licensing/index.html\">"
      "licensing</a>. It is never required to use or embed the engine.</li>")
    w("</ul>")

    # ---- The two categories a real search returns (T-VHCMP.2) -------------
    # The rest of this page compares two Java projects, but a German- or
    # English-language search for an XRechnung check mostly returns two OTHER
    # categories of tool. Naming them is decision support, not marketing.
    # HONESTY LINE, enforced by the task gates: state each category
    # NEUTRALLY, then state OUR property; never a vendor name, never a claim
    # about anyone else's data handling, rule coverage, speed or correctness,
    # and each category gets the case where it is the better answer.
    w("<h2>Two other kinds of alternative you will find</h2>")
    w("<p>The rest of this page compares two Java projects, because those "
      "are the things an EN&nbsp;16931 engine is usually measured against. A "
      "search in German or English mostly returns two different categories, "
      "and you should know where they fit before you decide anything:</p>")
    w('<ul class="rules">')
    w("<li><strong>Free hosted validators you use online.</strong> Web forms "
      "that check an invoice with nothing to install &mdash; along with the "
      "self-hosted and containerised validation services in the same family. "
      "We have measured none of them, so this page makes no claim whatsoever "
      "about what any of them checks or how well. The only thing we can "
      "state is our own side: the <code>einvoice</code> CLI opens no network "
      "connection at runtime, and the "
      '<a href="../validate/index.html">in-browser validator</a> runs the '
      "engine inside your own tab, so the invoice is never uploaded. When "
      "you have one invoice to check by hand, with no CI to wire up, nothing "
      "to install and no repository to touch, you are "
      "<strong>genuinely better served</strong> by a hosted form than by "
      "adding a dependency &mdash; go and use one.</li>")
    w("<li><strong>Desktop, graphical and command-line front-ends around the "
      "official KoSIT validator.</strong> These put a window, a drop area or "
      "a single shell command in front of the official reference "
      "implementation. Read that as a trade running both ways: such a "
      "front-end <em>inherits the official validator&rsquo;s correctness "
      "authority</em> &mdash; the verdict it prints is the official one, "
      "which is exactly what this page tells you to get before an invoice "
      "goes to a portal &mdash; and it equally inherits the Java runtime "
      "that validator needs on the machine. <code>einvoice</code> sits on "
      "the other side of the same trade: no JVM to install, but a "
      "differentially-proven pre-flight rather than the official verdict. "
      "Neither side of that trade is a win; it is a choice about which cost "
      "you would rather pay. If you are not a developer and what you want is "
      "a window and a button, a GUI is <strong>the right choice</strong> and "
      "nothing on this page is meant to argue you out of it.</li>")
    w("</ul>")

    # ---- When to prefer them (the honest concessions) ----------------------
    w("<h2>When to prefer them</h2>")
    w("<p>Honestly, in several situations you should not use "
      "<code>einvoice</code> at all, or should use it only alongside the "
      "official tool:</p>")
    w('<ul class="rules">')
    w("<li><strong>You need the official verdict.</strong> The KoSIT "
      "validator is the official reference implementation from the body that "
      "publishes XRechnung. Before an invoice actually goes to a government "
      "portal, run the official validator (or your receiver&rsquo;s): its "
      "answer is the one that counts. <code>einvoice</code> is the fast "
      "pre-flight in CI, not the final word.</li>")
    w("<li><strong>You need XSD schema validation.</strong> We do "
      "<strong>not</strong> perform structural XSD validation — only the "
      "business rules. The KoSIT validator runs the official XSD schemas as "
      "part of its pipeline; if schema-level structure is in question, use "
      "it.</li>")
    w("<li><strong>You need full Peppol BIS Billing 3.0.</strong> We assert "
      "only the KoSIT-vendored <code>PEPPOL-EN16931-R*</code> subset "
      '(<span data-claim="peppol-count">%d</span> rules). The KoSIT and '
      "Mustangproject ecosystems do more here; for real Peppol network "
      "validation use tooling built for it.</li>" % n_peppol)
    w("<li><strong>You need to <em>create</em> ZUGFeRD / Factur-X PDFs.</strong> "
      "Mustangproject writes them — builds the PDF/A-3, embeds the XML. "
      "<code>einvoice</code> is validation-only and will never produce an "
      "invoice.</li>")
    w("</ul>")
    w("<p>The honest summary: use the official KoSIT validator as your "
      "authority, Mustangproject when Java or PDF-writing is in play, and "
      "<code>einvoice</code> when you want the same business-rule verdict as "
      "a zero-dependency Python gate inside every CI run and pre-commit — "
      "cheap enough to run on every push, proven against the artifact the "
      "official tool runs.</p>")

    # ---- Hands-on next step (T-VHWEB.3): the zero-install evaluation ------
    w("<p>Want to try that verdict before wiring anything into CI? The "
      '<a href="../validate/index.html">in-browser validator</a> runs the '
      'same <span data-claim="rule-count">%d</span>-rule engine in your '
      "browser via WebAssembly (Pyodide) &mdash; drop an XRechnung XML or a "
      "ZUGFeRD/Factur-X PDF and read the findings; the invoice never leaves "
      "your machine.</p>" % n_rules)

    w("<footer>")
    w("Every engine figure on this page &mdash; rule count, Peppol subset, "
      "report formats, exit codes, and the two German-coverage counts in the "
      "report-language row &mdash; is rendered from the live registries by "
      "<code>gen_site.py</code>; the first four are additionally "
      "drift-guarded by <code>test_site.py</code>. No hand-typed numbers. "
      "Self-contained: "
      "this page opens offline with no network requests. "
      '<a href="../index.html">Back to the overview</a>.')
    w("</footer>")
    w("</main>")
    w("</body>")
    w("</html>")
    return "\n".join(p) + "\n"


def render_de():
    """The German product/quickstart page (``www/de/index.html``) — pure.

    ORIGINAL German prose written for the German reader (T-VHDE.1) — a
    quickstart-shaped page (install -> erste Pr&uuml;fung -> CI-Anbindung),
    deliberately NOT a translation of the explainer-shaped English landing
    page. HONESTY CONTRACT: every coverage/limit statement mirrors what the
    committed conformance artifacts and the guarded English prose already
    claim (297 rules, every fireable BR-CL check implemented, no XSD
    validation, green != legal conformance) — no claim appears here first,
    and the honest-alternatives section ("Die kostenlosen offiziellen
    Werkzeuge") is mirrored word-for-word in voice and substance from the
    German licensing page and the English /compare/ page. Every shell command is one of
    :data:`DE_COMMANDS`, byte-identical to the test-pinned English docs
    (test_site.py asserts this both ways); this page invents NO command.
    Same self-containment contract as every surface page: one inline <style>,
    absolute canonical from BASE_URL, hreflang alternates to/from the English
    landing, exactly one <script> — the JSON-LD structured-data block, no
    executable script — and no external CSS/JS/CDN/font.
    """
    (cmd_pip_pypi, cmd_validate_ok, cmd_validate_broken, cmd_explain_de,
     cmd_json, cmd_checkout, cmd_pip_vendor,
     cmd_gate) = (c for c, _doc in DE_COMMANDS)

    title = ("E-Rechnung offline validieren: XRechnung / EN 16931 "
             "Schnellstart auf Deutsch — einvoice")
    description = ("XRechnung und EN 16931 E-Rechnungen offline prüfen, "
                   "ohne Java, Saxon oder sonstige Abhängigkeiten: "
                   "Installation, erste Prüfung mit Exit-Code, "
                   "CI-Anbindung und die ehrliche Abdeckung der 297 "
                   "Geschäftsregeln — der deutschsprachige Schnellstart "
                   "für einvoice.")
    p = []
    w = p.append
    # hreflang alternates BOTH directions: this German page references the
    # English landing (and itself); the landing carries the mirror links.
    # Structured data: the same product node as the English landing, with the
    # German page's OWN title/description/canonical (nothing translated here).
    w(_doc_head(title, description, _url_de(), lang="de",
                alternates=(("de", _url_de()), ("en", _url_landing()),
                            ("x-default", _url_landing())),
                ld=_ld_software_application(title, description, _url_de(),
                                            lang="de")))
    w("<body>")
    w("<main>")
    w('<p class="crumb"><a href="../index.html">einvoice</a> / Deutsch</p>')
    w("<h1>E-Rechnungen offline validieren</h1>")
    w('<p class="lead"><strong>einvoice</strong> pr&uuml;ft elektronische '
      "Rechnungen gegen die Gesch&auml;ftsregeln von <strong>EN&nbsp;16931"
      "</strong> und der deutschen <strong>XRechnung</strong> &mdash; als "
      "Kommandozeilenwerkzeug, komplett offline, mit <strong>null "
      "Abh&auml;ngigkeiten</strong> ("
      + _claim("zero-deps",
               "reine Python-3-Standardbibliothek: kein Java, kein Saxon, "
               "keine Schematron-Toolchain, kein Netzwerkzugriff")
      + "). "
      "Diese Seite ist der deutschsprachige Schnellstart: was das Werkzeug "
      "ist, was es ehrlich abdeckt, und wie Sie es installieren, eine erste "
      "Rechnung pr&uuml;fen und als CI-Gate verdrahten.</p>")

    # ---- Was ist das Werkzeug? --------------------------------------------
    w("<h2>Was das Werkzeug ist</h2>")
    # Beide XRechnung-Syntaxen (T-VHCIISELL.1/.2): substanzgleich mit der
    # englischen Startseite (dieselbe Regel-Engine / dasselbe --profile /
    # dieselben Exit-Codes / Erkennung am Wurzelelement / kein Syntax-Schalter)
    # &mdash; keine Aussage, die dort nicht auch steht.
    w("<p>Ein Konformit&auml;tspr&uuml;fer f&uuml;r E-Rechnungen. Beide "
      "zul&auml;ssigen XRechnung-Syntaxen werden <strong>direkt</strong> "
      "gepr&uuml;ft: UBL&nbsp;2.1 (<code>ubl:Invoice</code> oder "
      "<code>CreditNote</code>) und UN/CEFACT&nbsp;CII "
      "(<code>rsm:CrossIndustryInvoice</code> &mdash; die Syntax, die ZUGFeRD "
      "und Factur-X tragen). Beide laufen durch dieselbe Regel-Engine &mdash; denselben "
      "syntaxunabh&auml;ngigen EN&nbsp;16931-Kern plus die deutsche "
      "<code>BR-DE-*</code>-CIUS-Schicht &mdash;, dasselbe "
      "<code>--profile</code> und dieselben Exit-Codes. Die Erkennung "
      "geschieht am Wurzelelement: es gibt keinen Syntax-Schalter, und eine "
      "rohe CII-<code>.xml</code> braucht keinen PDF-Container. "
      "Zur Verf&uuml;gung stehen die "
      "Profile <code>en16931</code> (europ&auml;ischer Kern) und "
      "<code>xrechnung</code> (Kern plus die deutsche KoSIT-Schicht: "
      "<code>BR-DE-*</code>-Regeln wie Leitweg-ID/K&auml;uferreferenz, "
      "Verk&auml;uferkontakt, Zahlungsangaben, Skonto-Grammatik). Insgesamt "
      "setzt der Pr&uuml;fer <strong>297 Gesch&auml;ftsregeln</strong> durch; "
      "jede ist differentiell gegen die offiziellen "
      "CEN-/KoSIT-Schematron-Artefakte bewiesen, mit 0 Abweichungen. Das "
      "Ergebnis kommt vierfach: als menschenlesbare Zusammenfassung, als "
      "<strong>Exit-Code</strong> (das, worauf ein CI-Gate reagiert), als "
      "<code>--json</code>-Maschinenprotokoll und &mdash; mit "
      "<code>--format html</code> &mdash; als weiterleitbares "
      "Berichtsdokument (weiter unten).</p>")
    w("<p>Die Fehlermeldungen gibt es auch auf Deutsch: mit "
      "<code>--lang de</code> zeigt die CLI zu jeder Regel den deutschen "
      "Korrekturtext &mdash; wo das offizielle KoSIT-Artefakt einen deutschen "
      "Text mitliefert, exakt diesen; sonst eine klar als &Uuml;bersetzung "
      "gekennzeichnete Fassung, die nie als amtlicher Text ausgegeben "
      "wird.</p>")

    # DER GESETZLICHE ZEITPLAN (T-VHDE.3) — deutsche Fassung EXAKT des Satzes,
    # den die englische Startseite unter "Who this is for" bereits fuehrt
    # (render_landing, "Since 1 January 2025 ... phasing in through
    # 2027-2028"): EINE Tatsache, auf beiden Flaechen dieselbe, hier nur in
    # der Sprache der Leserin, die als einzige komplett INNERHALB dieser
    # Pflicht sitzt. Sie stand bisher nur auf Englisch.
    #
    # BEWUSSTE AUSLASSUNGEN, und sie sind der eigentliche Inhalt dieses
    # Absatzes: KEINE Umsatzschwelle, KEINE Sanktion/Bussgeld, KEINE
    # Vorsteuer-Folge, KEIN Rat, was die Leserin nun zu tun habe, und KEINE
    # Berufung auf eine Quelle, die wir nicht selbst gelesen haben. Auf einem
    # Konformitaetsprodukt waere eine falsche Rechtsaussage die schaedlichste
    # Unwahrheit, die wir ausliefern koennten (Verfassung Sec. 7) — genannt
    # werden deshalb nur die drei Stichtage und nichts sonst.
    #
    # KEIN data-claim-Slug: data-claim kennzeichnet PRODUKT-Faehigkeiten und
    # -Grenzen, die ein Test ausfuehren kann (test_www_claims.py fuehrt zu
    # jedem Slug eine Sonde gegen die echte Engine). Ein Datum im Gesetz ist
    # keine Faehigkeit dieses Programms und liesse sich von keiner Sonde
    # bestaetigen; ein Slug hier waere eine Attrappe von Beweisbarkeit.
    w("<p><strong>Der zeitliche Rahmen.</strong> Seit dem "
      "<strong>1.&nbsp;Januar 2025</strong> muss jedes deutsche Unternehmen "
      "E-Rechnungen nach <strong>EN&nbsp;16931</strong> "
      "<strong>empfangen</strong> k&ouml;nnen. Die Pflicht, sie selbst zu "
      "<strong>stellen</strong>, wird gestaffelt eingef&uuml;hrt: Sie "
      "beginnt am <strong>1.&nbsp;Januar 2027</strong>, und ab dem "
      "<strong>1.&nbsp;Januar 2028</strong> gilt sie f&uuml;r alle "
      "&uuml;brigen Unternehmen. Welche Unternehmen in die erste Stufe "
      "fallen, sagt diese Seite bewusst nicht: Das steht im Gesetz, wir "
      "erteilen hier keine Rechtsauskunft, und eine ungenaue Angabe dazu "
      "w&auml;re schlimmer als gar keine. Was in diesem Zeitraum praktisch "
      "gebraucht wird, ist etwas anderes &mdash; eine Antwort auf die Frage, "
      "ob die Datei, die Ihr System erzeugt, beim Empf&auml;nger durchgeht, "
      "und zwar <em>bevor</em> sie gesendet wird. Genau daf&uuml;r ist "
      "dieses Werkzeug da.</p>")

    # ZUGFeRD-/FACTUR-X-PDF ALS EINGABE (T-VHDE.2) — deutsche Fassung des
    # englischen Absatzes, GLEICHER Claim-Slug, damit die Paritaetspruefung
    # greift. Der Anlass: die einzige zugferd-Erwaehnung auf dieser Seite war
    # bisher der Halbsatz "eine rohe CII-.xml braucht keinen PDF-Container"
    # direkt darueber — als Zusage gemeint, als ABSAGE lesbar. ZUGFeRD ist ein
    # deutscher Standard; "koennt ihr ZUGFeRD-PDFs pruefen?" gehoert zu den
    # drei haeufigsten Fragen auf genau dieser Seite.
    #
    # UEBERSETZTE PROSA, kein neuer deutscher REGELTEXT (c&d 14): Wortlaut und
    # Zahlen sind aus QUICKSTART.de.md Abschnitt 3 uebernommen, das T-VHDE.1
    # bereits gelandet hat — es wird hier KEINE zweite deutsche Darstellung
    # derselben Grenzen erfunden. "ZUGFeRD 2.x" bleibt versionsagnostisch
    # (c&d 90). Es darf keine Formulierung entstehen, nach der CII NUR ueber
    # einen PDF-Container ginge (test_www_claims.CII_ABSENCE_DENIALS) — der
    # Absatz darueber sagt ausdruecklich das Gegenteil.
    w("<p><strong>PDF-Rechnungen (ZUGFeRD 2.x / Factur-X): dieselbe CII, "
      "nur verpackt.</strong> Eine hybride PDF/A-3-Rechnung tr&auml;gt genau "
      "dasselbe <code>rsm:%s</code>-XML als eingebetteten Anhang. Sie "
      "k&ouml;nnen den Container deshalb <strong>direkt</strong> demselben "
      "Kommando &uuml;bergeben, das Sie ohnehin benutzen: "
      % _h(_CII_ROOT)
      + _claim("pdf-container-input",
               "<code>einvoice validate invoice.pdf</code> holt den Anhang "
               "<strong>allein mit der Standardbibliothek</strong> heraus "
               "(kein PyPDF, kein Ghostscript, kein Netzzugriff) und bewertet "
               "ihn nach exakt denselben Regeln, die es auf dieses XML allein "
               "anwenden w&uuml;rde. Es ist also <strong>keine zweite "
               "Engine</strong>, sondern derselbe Pr&uuml;flauf mit einer "
               "anderen Verpackung: derselbe "
               "<code>rules.ALL_RULES</code>-Kern, dieselben "
               "<code>--profile</code>-Werte, dieselben Exit-Codes. Auch "
               "<code>validate-batch</code> l&auml;uft &uuml;ber PDFs")
      + ". Am mitgelieferten Factur-X-Fixture aus dem Repository "
      "(<code>corpus/pdf/facturx-valid.pdf</code> &mdash; eine Datei des "
      "Repository-Checkouts, nicht des Wheels) endet der Lauf mit "
      "Exit-Code&nbsp;<code>0</code> unter dem Standardprofil "
      "<code>en16931</code> und mit <code>1</code> unter <code>--profile "
      "xrechnung</code>: 3 fatale Verletzungen (<code>BR-DE-23-b</code>, "
      "<code>BR-DE-31</code>, <code>BR-TMP-3</code>) und 2 Warnungen. Die "
      "deutsche KoSIT-Schicht greift auf den Inhalt eines Containers also "
      "genauso wie auf loses XML.</p>")
    w("<p>Ehrliche Grenzen, die Sie kennen sollten, bevor Sie das in CI "
      "verdrahten: Der Extraktor ist ein PDF-Leser f&uuml;r den "
      "<strong>klassischen Fall</strong>. Verschl&uuml;sselte PDFs "
      "(<code>/Encrypt</code>), Cross-Reference-Stream-/"
      "Object-Stream-Layouts (PDF&nbsp;1.5+ ohne klassischen "
      "<code>trailer</code>), abgeschnittene Dateien und unbekannte "
      "Stream-Filter lassen sich nicht &ouml;ffnen. Diese F&auml;lle enden "
      "mit <strong>Exit-Code&nbsp;<code>3</code></strong>, dem "
      "w&ouml;rtlichen Token <code>unsupported-container</code> und einer "
      "Zeile, die den konkreten Grund benennt &mdash; nie eine Vermutung und "
      "nie eine falsche <code>0</code>. In der Praxis sind die "
      "PDF/A-3-Dateien, die echte ERP-Exporter erzeugen, der klassische Fall; "
      "ein von einem Optimierer neu geschriebenes PDF m&ouml;glicherweise "
      "nicht. Gelesen wird nur die <strong>erste</strong> eingebettete "
      "Rechnungs-Dateispezifikation. Und die "
      "<code>FX-CONTAINER-*</code>-Pr&uuml;fungen "
      "(<code>/AFRelationship</code>, <code>/AF</code>, das "
      "XMP-Factur-X-Profil und seine &Uuml;bereinstimmung mit der "
      "<code>CustomizationID</code> der CII, die PDF/A-3-Kennzeichnung) "
      "pr&uuml;fen die <em>Verpackung</em>, nicht die Rechnung: Berichtet "
      "werden sie von der Report-Oberfl&auml;che (<code>python3 -m "
      "einvoice.report &lt;invoice.pdf&gt;</code>), von "
      "<code>validate-batch</code> und von <code>einvoice validate --format "
      "&lt;fmt&gt; &lt;invoice.pdf&gt;</code> &mdash; <strong>nicht</strong> "
      "in der Standard-Textausgabe und nicht im <code>--json</code> des "
      "Einzeldatei-<code>validate</code>, das das Rechnungsurteil "
      "ausgibt.</p>")

    # ---- Ehrliche Abdeckung ------------------------------------------------
    w("<h2>Ehrliche Abdeckung: was ein gr&uuml;nes Ergebnis bedeutet</h2>")
    w("<p>"
      + _claim("green-not-legal-conformance",
               "Ein gr&uuml;nes Ergebnis hei&szlig;t: <em>keine "
               "implementierte fatale Regel hat ausgel&ouml;st</em>. Es "
               "hei&szlig;t nicht &bdquo;rechtsverbindlich konforme "
               "XRechnung&ldquo;")
      + ". Die Grenzen im Einzelnen:</p>")
    w('<ul class="rules">')
    w("<li>Jede ausl&ouml;sbare offizielle <code>BR-CL-*</code>-Codelisten-"
      "Pr&uuml;fung ist in beiden Syntaxen (UBL und CII) implementiert &mdash; "
      "die <code>BR-CL-*</code>-Klasse enth&auml;lt keine "
      "zur&uuml;ckgestellten Pr&uuml;fungen mehr.</li>")
    w("<li>"
      + _claim("no-xsd",
               "Eine strukturelle <strong>XSD-Validierung findet nicht "
               "statt</strong>; gepr&uuml;ft werden die "
               "Gesch&auml;ftsregeln, nicht das Schema")
      + ". "
      + _claim("creditnote-validated",
               "Ein UBL-2.1-<code>CreditNote</code> (Wurzel "
               "<code>CreditNote-2:CreditNote</code>) wird durch dieselbe "
               "EN-16931-Engine wie eine <code>Invoice</code> validiert")
      + ".</li>")
    w("<li>"
      + _claim("tautology-exclusions",
               "4 offizielle Regeln (<code>BR-CO-05</code>&#8211;"
               "<code>BR-CO-08</code>) sind in den CEN-Artefakten selbst als "
               '<code>test="true()"</code>-Tautologien ausgeliefert — sie '
               "k&ouml;nnen nie ausl&ouml;sen und sind deshalb nicht "
               "implementierbar")
      + "; jede "
      "andere ausl&ouml;sbare offizielle <code>BR-*</code>-Regel ist "
      "implementiert oder eine dokumentierte, begr&uuml;ndete Ausnahme "
      "(maschinell gepr&uuml;fte L&uuml;cke: 0 in beiden "
      "CEN-Syntax-Universen).</li>")
    w("<li>"
      + _claim("peppol-subset",
               "Von den <code>PEPPOL-EN16931-R*</code>-Regeln ist genau die "
               "Teilmenge implementiert, die KoSIT im offiziellen "
               "XRechnung-Artefakt mitliefert (21 Regeln) &mdash; das ist "
               "<em>keine</em> Peppol-BIS-Billing-3.0-Unterst&uuml;tzung")
      + ".</li>")
    w("</ul>")
    w("<p>Nichts davon m&uuml;ssen Sie glauben: Das ma&szlig;gebliche "
      "Regelinventar mit jeder Ausnahme und w&ouml;rtlichen Artefakt-Belegen "
      'ist die <a href="%s">Abdeckungsmatrix (COVERAGE.md)</a> im Repository, '
      "und jede Zahl auf dieser Seite l&auml;sst sich dort nachrechnen. "
      "%s.</p>"
      % (_h(_REPO_COVERAGE),
         _claim("receiver-validator-still-required",
                "Lassen Sie vor dem tats&auml;chlichen Einreichen trotzdem "
                "den offiziellen Validator Ihres Empf&auml;ngers laufen "
                "&mdash; dieses Werkzeug ist der schnelle Vorab-Check, der "
                "die typischen Fehler fr&uuml;h f&auml;ngt")))

    # ---- ... und wie Sie genau das selbst nachrechnen ----------------------
    #
    # KEIN neues <h2>: das hier VERLAENGERT den Abschnitt "Ehrliche Abdeckung"
    # um seinen fehlenden letzten Schritt. Der Absatz darueber endet mit einem
    # Verweis auf ein DOKUMENT (COVERAGE.md) — das ist ein Zeigefinger, kein
    # Beweis. Der deutsche Leser vergleicht dieses Paket mit dem KOSTENLOSEN
    # amtlichen KoSIT-Validator; genau er braucht deshalb den ausfuehrbaren
    # Gegenbeweis, den die englische Startseite unter "Reproduce these numbers
    # yourself" laengst anbietet und den die deutsche Seite bisher nirgends
    # gemacht hat. ORIGINAL DEUTSCH, keine Uebersetzung des englischen
    # Abschnitts: die englische Fassung argumentiert gegen "warum einem
    # privaten Paket trauen", die deutsche gegen "warum nicht einfach den
    # amtlichen Validator".
    #
    # KEIN _claim()-Wrapper: die Slug-Mengen beider Startseiten muessen
    # identisch bleiben (test_de_claim_parity), und diese Absaetze sind keine
    # Limitationsaussage, sondern eine Anleitung. Plain HTML haelt die
    # Paritaet unberuehrt.
    #
    # KEINE ZWEITE ZIFFER: alle vier Zahlen kommen aus _SYNTAX_BINDING, also
    # aus denselben zwei committeten JSONs, aus denen der englische Absatz
    # rendert. Ein Auseinanderdriften der beiden Sprachen ist damit
    # konstruktiv ausgeschlossen.
    w("<p>Und &bdquo;nachrechnen&ldquo; ist hier w&ouml;rtlich gemeint. "
      "Nehmen Sie die gr&ouml;&szlig;te Zahl dieser Seite, die niemand "
      "auswendig pr&uuml;fen kann: die <em>Syntaxbindung</em>. Neben den 297 "
      "Gesch&auml;ftsregeln tragen die beiden CEN-Artefakte eine zweite, weit "
      "gr&ouml;&szlig;ere Schicht rein syntaktischer Einschr&auml;nkungen "
      "(<code>UBL-CR-*</code>, <code>UBL-DT-*</code>, <code>UBL-SR-*</code> "
      "beziehungsweise <code>CII-DT-*</code>, <code>CII-SR-*</code>) &mdash; "
      "S&auml;tze der Art &bdquo;dieses Element darf hier nicht "
      "stehen&ldquo; oder &bdquo;h&ouml;chstens eines von X&ldquo;. Davon "
      "bildet die Engine <strong>%(ubl_proven)d von %(ubl_total)d in "
      "UBL</strong> und <strong>%(cii_proven)d von %(cii_total)d in "
      "CII</strong> nach, jede einzelne differenziell gegen das amtliche "
      "Schematron gepr&uuml;ft, mit <strong>0 Abweichungen</strong>.</p>"
      % _SYNTAX_BINDING)
    w("<p>Die verbleibenden %(open_total)d (%(ubl_open)d UBL + %(cii_open)d "
      "CII) sind weder geraten noch stillschweigend unterschlagen: sie stehen "
      "maschinell aufgelistet als <em>known-open</em> in der "
      'Abdeckungsmatrix, mit dem Grund je Eintrag. Sie sind au&szlig;erdem '
      "strikt von den 297 Gesch&auml;ftsregeln getrennt gehalten. Befunde aus "
      "dieser Schicht erscheinen im <code>--json</code>-Bericht unter der "
      "eigenen Kategorie <code>syntax_bindings</code> und sind <em>beratende "
      "Warnungen</em>: sie &auml;ndern den Exit-Code nie. Ihr CI-Gate kippt "
      "also nicht dadurch, dass diese Schicht w&auml;chst &mdash; und ein "
      "gr&uuml;nes Ergebnis bedeutet unver&auml;ndert genau das, was oben "
      "steht.</p>"
      % _SYNTAX_BINDING)
    w("<p>Diese vier Zahlen m&uuml;ssen Sie uns nicht abnehmen, und Sie "
      "m&uuml;ssen daf&uuml;r auch keine Abdeckungsmatrix lesen. Aus einem "
      "<strong>Repository-Checkout</strong> des Verzeichnisses "
      "<code>einvoice/</code> baut ein einziges eingechecktes Skript sie aus "
      "den mitgelieferten amtlichen Artefakten neu auf:</p>")
    w("<pre><code>%s</code></pre>"
      % _h("PYTHONPATH=$HOME/.local/lib/python3.10/site-packages "
           "python3 prove.py"))
    w('<p><a href="%s"><code>prove.py</code></a> f&auml;hrt den '
      "vollst&auml;ndigen Differenzialvergleich &uuml;ber alle Zweige plus "
      "das Konformit&auml;tskorpus, pr&uuml;ft die Abweichungszahl gegen das "
      "amtliche CEN-/KoSIT-Schematron und druckt am Ende die "
      "Abdeckungs-Kennzahlen, die es in genau diesem Lauf frisch errechnet "
      "hat &mdash; keine davon liest es aus einem String im Quelltext, eine "
      "veraltete Zahl kann also nicht durchrutschen. Bei jedem Fehlschlag "
      "endet es mit Exit-Code ungleich&nbsp;0. Zwei ehrliche Hinweise dazu: "
      "es l&auml;uft einige Minuten, und der <em>Beweislauf</em> setzt Java "
      "und Saxon voraus &mdash; er f&uuml;hrt das amtliche Schematron im "
      "Original aus, um sich Regel f&uuml;r Regel damit zu vergleichen; genau "
      "darauf zeigt das <code>PYTHONPATH=</code> am Zeilenanfang. Das "
      "<em>Pr&uuml;fen</em> Ihrer eigenen Rechnung ist davon unber&uuml;hrt "
      "und braucht weiterhin weder Java noch Saxon noch Netzzugriff.</p>"
      % _h(_REPO_PROVE))

    # ---- Installation + erste Pruefung ------------------------------------
    w("<h2>Installation und erste Pr&uuml;fung</h2>")
    w("<p>Zuerst installieren: "
      + _claim("pypi-published",
               "das auf <strong>PyPI</strong> ver&ouml;ffentlichte Paket "
               "hei&szlig;t <code>verifyhash-einvoice</code> (nicht "
               "<code>einvoice</code> &mdash; das ist ein fremdes Paket)")
      + " und zieht "
      "<strong>keine einzige Abh&auml;ngigkeit</strong> nach "
      "(<code>dependencies = []</code> in <code>pyproject.toml</code>, "
      + _MIN_PYTHON_NBSP + "). Kein Java, kein Saxon, kein Netzzugriff beim "
      "Pr&uuml;fen:</p>")
    w("<pre><code>%s</code></pre>" % _h(cmd_pip_pypi))
    w("<p>Das legt das Kommando <code>einvoice</code> in den PATH &mdash; "
      "die drei Schritte unten sind genau das, was Sie danach tippen. "
      "<code>invoice.xml</code> ist dabei Ihre eigene Rechnung (UBL oder "
      "CII, XRechnung oder EN&nbsp;16931); <code>broken.xml</code> ist "
      "dieselbe Datei mit einer entfernten Pflichtangabe &mdash; der "
      "K&auml;uferreferenz <code>BT-10</code> &mdash;, damit Sie einmal "
      "sehen, wie ein Fehlschlag aussieht, bevor Ihr Empf&auml;nger ihn "
      "Ihnen zeigt.</p>")
    w("<h3>1. Erste Pr&uuml;fung einer g&uuml;ltigen Rechnung</h3>")
    w("<pre><code>%s</code></pre>" % _h(cmd_validate_ok))
    w("<p>Ausgabe <code>PASS: invoice.xml</code>, <strong>Exit-Code 0</strong> "
      "&mdash; keine implementierte fatale Regel hat ausgel&ouml;st. "
      "<code>--profile xrechnung</code> ist f&uuml;r deutsche "
      "Rechnungsempf&auml;nger der entscheidende Schalter: die Voreinstellung "
      "ist <code>en16931</code> (der europ&auml;ische Kern), erst "
      "<code>xrechnung</code> schaltet die deutsche CIUS-Schicht mit den "
      "<code>BR-DE-*</code>- und <code>BR-DEX-*</code>-Regeln dazu. Ein "
      "gr&uuml;nes Ergebnis unter <code>en16931</code> sagt &uuml;ber die "
      "deutsche Schicht nichts aus &mdash; das ist die h&auml;ufigste "
      "&Uuml;berraschung hier.</p>")
    w("<h3>2. Eine kaputte Rechnung f&auml;llt durch &mdash; mit Regel-ID</h3>")
    w("<pre><code>%s</code></pre>" % _h(cmd_validate_broken))
    w("<p>Exit-Code <strong>1</strong>; die Ausgabe nennt die verletzte "
      "fatale Regel (<code>BR-DE-15</code>, fehlende K&auml;uferreferenz "
      "<code>BT-10</code>) samt betroffenem Element "
      "(<code>cbc:BuyerReference</code>) &mdash; und danach zwei Zeilen, die "
      "genau diese Regel erkl&auml;ren: <code>how to fix: einvoice --explain "
      "BR-DE-15</code> und die <code>rule page:</code>-URL derselben Regel "
      "auf dieser Seite. Die Exit-Codes sind der ganze Vertrag, den "
      "ein CI-Gate braucht: <code>0</code> = keine implementierte fatale "
      "Regel verletzt, <code>1</code> = mindestens eine fatale Verletzung, "
      "<code>2</code> = Bedienfehler, <code>3</code> = kein wohlgeformtes "
      "XML.</p>")
    w("<p>Diese Erkl&auml;rung gibt es auch auf Deutsch, offline und ohne "
      "Rechnungsdatei &mdash; <code>--lang=de</code> zieht f&uuml;r die "
      "<code>BR-DE-*</code>-Familie den amtlichen KoSIT-Text heran (der "
      "<code>fix:</code>-Satz ist eine als solche gekennzeichnete "
      "&Uuml;bersetzung, nie amtlicher Text). Dasselbe Flag wirkt auch bei "
      "<code>einvoice validate --lang de</code>:</p>")
    w("<pre><code>%s</code></pre>" % _h(cmd_explain_de))
    w("<h3>3. Maschinenlesbar: <code>--json</code></h3>")
    w("<pre><code>%s</code></pre>" % _h(cmd_json))
    w("<p>Gibt das vollst&auml;ndige Ergebnis als JSON auf stdout aus "
      "(Exit-Code unver&auml;ndert <code>1</code>): "
      "<code>&quot;valid&quot;: false</code>, "
      "<code>&quot;violation_count&quot;: 1</code> und "
      "der Befund zu <code>BR-DE-15</code> mit <code>element</code>, "
      "<code>severity</code>, <code>fix_hint</code> und den betroffenen "
      "Gesch&auml;ftsbegriffen (<code>terms: [&quot;BT-10&quot;]</code>). "
      "<code>valid</code> spiegelt exakt den Exit-Code und kippt nur bei "
      "<code>fatal</code>-Befunden &mdash; beratende "
      "<code>warning</code>/<code>information</code>-Eintr&auml;ge bewegen "
      "ihn nie. Verlassen Sie sich in Skripten auf <code>valid</code> oder "
      "den Exit-Code, nicht auf den menschenlesbaren Text.</p>")
    w("<p>%s</p>" % DE_CHECKOUT_NOTE)
    w("<pre><code>%s</code></pre>" % _h(cmd_checkout))

    # ---- CI-Anbindung ------------------------------------------------------
    w("<h2>CI-Anbindung: kein Build mit kaputter Rechnung</h2>")
    w("<p>F&uuml;r ein Repository voller Rechnungen gibt es ein fertiges "
      "Gate-Skript (POSIX&nbsp;sh, keine Abh&auml;ngigkeiten au&szlig;er "
      "<code>python3</code>): Es pr&uuml;ft rekursiv jede "
      "<code>*.xml</code>-Datei, l&auml;sst den Build bei jeder fatalen "
      "Verletzung mit der Regel-ID im Log fehlschlagen und schreibt pro "
      "Rechnung einen JUnit-Report, den CI-Oberfl&auml;chen als Testergebnis "
      "anzeigen. Im CI-Job installieren Sie den Validator mit demselben "
      "Befehl wie oben &mdash; ein Schritt, kein Cache-Aufbau, keine "
      "transitiven Pakete:</p>")
    w("<pre><code>%s</code></pre>" % _h(cmd_pip_pypi))
    w("<p><strong>Offline-Alternative</strong> f&uuml;r Runner ohne "
      "PyPI-Zugriff (air-gapped) oder wenn Sie einen exakten Stand "
      "reproduzierbar pinnen wollen: das Produktverzeichnis vendoren "
      "(z.&nbsp;B. nach <code>third_party/einvoice/</code>) und die "
      "vendorte Kopie installieren &mdash; derselbe Code, nur ohne "
      "Paketindex:</p>")
    w("<pre><code>%s</code></pre>" % _h(cmd_pip_vendor))
    w("<p>Dann das Gate &uuml;ber Ihre Rechnungsdateien laufen lassen. Das "
      "Gate-Skript selbst kopieren Sie mit ins Repository (der Pfad im "
      "Beispiel zeigt auf die vendorte Ablage; es ruft nur "
      "<code>python3 -m einvoice.report</code> auf, egal woher der "
      "Validator installiert wurde):</p>")
    w("<pre><code>%s</code></pre>" % _h(cmd_gate))
    w("<p>Kopierfertige GitHub-Actions- und GitLab-CI-Definitionen liegen "
      'daneben im <a href="%s">CI-Rezept (einvoice/ci/)</a>; eine '
      '<code>uses:</code>-pinnbare <a href="%s">GitHub Action</a> annotiert '
      "Befunde per SARIF direkt im Pull Request. Jedes Kommando auf dieser "
      "Seite ist byte-identisch mit den englischen Anleitungen, deren "
      "Kommandos die Testsuite gegen die echte Engine ausf&uuml;hrt &mdash; "
      "die Doku kann nicht von dem abdriften, was das Werkzeug wirklich "
      "tut.</p>" % (_h(_REPO_CI), _h(_REPO_ACTION)))

    # CI-POLICY CAPABILITY (T-VHSELL.1) — deutsche Fassung des englischen
    # Absatzes: EIN Claim fuer das Paar (validate-batch + --fail-on), mit
    # derselben tragenden Grenze (Datei fuer Datei, weil --baseline auf
    # validate-batch abgelehnt wird). Uebersetzte PROSA, kein KoSIT-Regeltext;
    # jede gezeigte validate-batch-Schreibweise fuehrt --profile xrechnung.
    w("<p><strong>Bestand statt gr&uuml;ner Wiese:</strong> Wer den "
      "Pr&uuml;fer &uuml;ber ein bestehendes Rechnungsarchiv einf&uuml;hrt, "
      "das heute schon durchfallen w&uuml;rde, braucht kein rotes Build am "
      "ersten Tag &mdash; und genau daf&uuml;r gibt es zwei Mechanismen. "
      + _claim("batch-and-fail-on",
               "Das Unterkommando <code>validate-batch</code> nimmt ein "
               "Verzeichnis oder ein Glob-Muster, l&auml;uft rekursiv "
               "hindurch, pr&uuml;ft jede gefundene <code>.xml</code>- und "
               "<code>.pdf</code>-Rechnung und gibt <strong>ein einziges "
               "aggregiertes Ergebnis</strong> aus &mdash; eine Zeile pro "
               "Datei, die Gesamtz&auml;hlung und eine Rangliste der "
               "h&auml;ufigsten Regelverst&ouml;&szlig;e &mdash;, und "
               "<code>--fail-on=fatal|warning|information</code> legt fest, "
               "ab welcher Schwere der Exit-Code von 0 abweicht: Ihr Team "
               "w&auml;hlt die H&ouml;he seiner eigenen Schwelle, statt "
               "unsere zu erben")
      + " (<code>fatal</code> ist die Voreinstellung &mdash; Warnungen und "
      "Hinweise werden gemeldet, lassen den Build aber nicht scheitern). "
      "Die Aufrufform lautet <code>einvoice validate-batch --profile xrechnung "
      "&lt;Verzeichnis&gt;</code>: Auch der Stapellauf folgt dem "
      "Standardprofil, ohne <code>--profile xrechnung</code> pr&uuml;ft er "
      "nur die europ&auml;ischen Kernregeln ohne die deutsche "
      "KoSIT-Schicht.</p>")
    w("<p>Drei Grenzen, bevor Sie den CI-Job schreiben. Die aggregierte Form "
      "gibt es nur f&uuml;r <code>json</code>, <code>junit</code> und "
      "<code>text</code>; die anderen sechs Ausgabeformate beschreiben genau "
      "<em>eine</em> Rechnung, und ein solches Format &uuml;ber ein "
      "Verzeichnis wird mit Exit-Code&nbsp;2 abgelehnt, statt still etwas "
      "anderes zu bedeuten. Ein Altbestand wird <strong>Datei f&uuml;r "
      "Datei</strong> in einer CI-Schleife abgesichert: "
      "<code>--baseline</code> &mdash; der Regressionsvergleich, der nur bei "
      "Befunden fehlschl&auml;gt, die gegen&uuml;ber einem gespeicherten "
      "Bericht <em>neu</em> sind &mdash; wird auf dem Stapelkommando bewusst "
      "abgelehnt (Exit-Code&nbsp;2: ein gespeicherter Einzelbericht "
      "l&auml;sst sich nicht gegen ein Aggregat vergleichen). Es gibt also "
      "keinen einzelnen Aufruf, der ein ganzes Archiv einfriert; daf&uuml;r "
      "rufen Sie <code>einvoice validate --baseline prev.json invoice.xml</code> "
      "pro Datei auf, oder Sie halten das Stapel-Gate bei "
      "<code>--fail-on=fatal</code> und ziehen die Schwelle an, sobald der "
      "R&uuml;ckstand abgearbeitet ist. Und drittens: "
      + _claim("green-not-legal-conformance",
               "Auch ein gr&uuml;nes Aggregat hei&szlig;t nur <em>keine "
               "implementierte fatale Regel hat ausgel&ouml;st</em> &mdash; "
               "nicht &bdquo;rechtsverbindlich konforme XRechnung&ldquo;")
      + ".</p>")

    # REGRESSIONS-GATE (T-VHGATE.2) — deutsche Fassung des englischen
    # Absatzpaars, GLEICHER Claim-Slug in beiden Spans, damit
    # test_de_claim_parity.py die Paritaet erzwingt. UEBERSETZTE PROSA, keine
    # neue Aussage: Exit-Codes, empfohlene Aufzeichnung, Profilgleichheit und
    # beide Grenzen stehen wortgleich auf der englischen Startseite und
    # stammen aus EXIT-CODES.md. Ein deutsches ERP-Team mit Altbestand ist
    # genau der Leser, fuer den dieser Schalter gebaut ist. Die
    # Kommandozeilen stehen inline, wie in den beiden Absaetzen davor und
    # danach; die <pre>-Bloecke dieser Seite gehoeren DE_COMMANDS.
    w("<p><strong>Einfrieren, was schon kaputt ist &mdash; scheitern an dem, "
      "was neu kaputtgeht.</strong> Diese Schleife Datei f&uuml;r Datei "
      "verdient einen zweiten Blick, denn sie ist der Mechanismus, der ein "
      "bestehendes Rechnungsarchiv &uuml;berhaupt einf&uuml;hrbar macht. "
      + _claim("baseline-regression-gate",
               "<code>--baseline &lt;vorheriger-bericht.json&gt;</code> "
               "macht aus <code>einvoice validate</code> ein "
               "<strong>Regressions-Gate</strong>: Es pr&uuml;ft die "
               "Rechnung jetzt, vergleicht die Befunde mit einem "
               "fr&uuml;her aufgezeichneten JSON-Bericht und setzt den "
               "Exit-Code <em>nur</em> dann auf ungleich&nbsp;0, wenn ein "
               "Versto&szlig; gegen&uuml;ber diesem Bericht "
               "<strong>neu</strong> ist. Nichts Neues &mdash; "
               "Exit-Code&nbsp;0, auch wenn die Rechnung weiterhin jeden "
               "fatalen Befund von gestern tr&auml;gt. Ein neuer fataler "
               "Befund &mdash; Exit-Code&nbsp;1, und das Dokument "
               "<code>einvoice-conformance-diff/v1</code> nennt ihn unter "
               "<code>new_violations</code>; was Sie behoben haben, "
               "erscheint unter <code>resolved_violations</code>, der "
               "Fortschritt steht also im selben Artefakt")
      + ". Ein Lieferantenarchiv, das pro Rechnung an vier Regeln "
      "scheitert, kann damit heute in die CI &mdash; und blockiert die "
      "f&uuml;nfte. Aufgezeichnet wird mit <code>python3 -m einvoice.report "
      "--profile xrechnung --format json invoice.xml &gt; "
      "prev-report.json</code>, gepr&uuml;ft im CI-Job mit "
      "<code>einvoice validate --baseline prev-report.json --profile "
      "xrechnung invoice.xml</code>.</p>")
    w("<p>"
      + _claim("baseline-regression-gate",
               "Drei Hinweise zu diesen beiden Zeilen, danach die zwei "
               "Grenzen, an denen sich entscheidet, ob das der richtige "
               "Schalter ist. Aufgezeichnet wird mit <code>python3 -m "
               "einvoice.report</code> und nicht mit <code>einvoice "
               "validate --json</code>, weil nur dieser Einstiegspunkt "
               "<code>profile</code> in den erzeugten Bericht schreibt "
               "&mdash; ein Bericht ohne Profilangabe wird zwar weiterhin "
               "verglichen, aber ein Profilunterschied f&auml;llt dann nicht "
               "mehr auf: Sie erhalten eine <code>note:</code>-Zeile auf "
               "stderr, dass das Profil nicht gepr&uuml;ft werden konnte, "
               "nicht die Ablehnung. Die "
               "Aufzeichnung endet bei einer fehlerhaften Rechnung mit "
               "<strong>Exit-Code&nbsp;1</strong> und schreibt den "
               "vollst&auml;ndigen Bericht trotzdem; dieser Exit-Code ist "
               "das erwartete Ergebnis und kein Fehler &mdash; eine Shell "
               "mit <code>set -e</code> darf den Lauf hier nicht "
               "abbrechen. Und beide Zeilen f&uuml;hren dasselbe "
               "<code>--profile xrechnung</code>: Aufzeichnung und "
               "Pr&uuml;fung m&uuml;ssen dasselbe Profil nennen, sonst wird "
               "der Lauf mit <strong>Exit-Code&nbsp;2</strong> unter "
               "Nennung beider Profile abgelehnt, statt Ihren "
               "Schalterwechsel als Regression zu werten. Nun die Grenzen. "
               "Der Vergleich <strong>toleriert bereits vorhandene fatale "
               "Befunde bewusst</strong> &mdash; genau daf&uuml;r ist der "
               "Schalter da &mdash;, ein gr&uuml;ner "
               "<code>--baseline</code>-Lauf hei&szlig;t also &bdquo;nichts "
               "ist schlechter geworden&ldquo;, nie &bdquo;diese Rechnung "
               "ist konform&ldquo;: Es ist ein <em>Migrations</em>werkzeug, "
               "und das Konformit&auml;tsurteil liefert derselbe Aufruf "
               "ohne den Schalter. Und verglichen wird <strong>eine</strong> "
               "Rechnung gegen <strong>einen</strong> gespeicherten Bericht: "
               "<code>validate-batch --baseline</code> wird mit "
               "Exit-Code&nbsp;2 abgelehnt, ein Altbestand wird also Datei "
               "f&uuml;r Datei in einer CI-Schleife abgesichert, mit einem "
               "gespeicherten Bericht je Rechnung &mdash; es gibt keinen "
               "einzelnen Aufruf, der ein ganzes Archiv einfriert")
      + ".</p>")

    # PROJEKT-KONFIGURATIONSDATEI (T-VHDE.3 Haelfte B, aus T-VHCFG.1(a)) —
    # deutsche Fassung des englischen Absatzpaars, GLEICHER Claim-Slug in
    # beiden Spans, damit test_de_claim_parity.py die Paritaet erzwingt.
    # UEBERSETZTE PROSA, keine neue Aussage: Schluesselliste, Vorrangregel,
    # Exit-Code und die einvoice.report-Grenze stehen wortgleich auf der
    # englischen Startseite und stammen aus einvoice/config.py bzw. README.md.
    # Es wird KEIN Verhalten beschrieben, das der Konfigurationslayer nicht
    # schon hat, und kein Schluessel und kein Schalter erfunden.
    w("<p><strong>Einmal festlegen, im Repository.</strong> Dieselben drei "
      "Entscheidungen &mdash; Ausgabeform, Schwellenh&ouml;he, Sprache der "
      "Meldungen &mdash; werden am Ende an drei Stellen getippt: im CI-Job, "
      "im Pre-Commit-Hook und in dem, was eine Entwicklerin lokal aufruft. "
      "Sie driften auseinander, und das erste Symptom ist ein Build, der "
      "dort scheitert, wo er eben noch durchlief. "
      + _claim("project-config-file",
               "Legen Sie eine <code>.einvoice.toml</code> in das "
               "Projektverzeichnis &mdash; oder erg&auml;nzen Sie eine "
               "<code>[tool.einvoice]</code>-Tabelle in der "
               "<code>pyproject.toml</code>, die es ohnehin schon gibt "
               "&mdash;, und sie setzt die Voreinstellungen f&uuml;r "
               "<strong>genau drei Schl&uuml;ssel</strong>: "
               "<code>format</code>, <code>fail-on</code> und "
               "<code>lang</code>. Diese drei sind das gesamte Vokabular; "
               "es gibt keinen vierten Schl&uuml;ssel und keinen, der "
               "Regeln an- oder abschaltet. <code>einvoice "
               "--show-config</code> gibt anschlie&szlig;end jeden "
               "aufgel&ouml;sten Wert aus &mdash; <em>zusammen damit, woher "
               "er stammt</em>: <code>flag</code>, der Dateiname der "
               "Konfiguration oder <code>default</code> &mdash;, liest dabei "
               "keine Rechnung und f&uuml;hrt keine Pr&uuml;fung aus")
      + ". Ohne Konfigurationsdatei steht dort <code>format: text (source: "
      "default)</code>, <code>fail-on: fatal (source: default)</code> und "
      "<code>lang: en (source: default)</code>. Eine zweizeilige "
      "<code>.einvoice.toml</code> mit <code>lang = \"de\"</code> reicht "
      "aus, damit ein <code>einvoice validate --profile xrechnung "
      "invoice.xml</code> ganz ohne Schalter auf Deutsch berichtet.</p>")
    w("<p>"
      + _claim("project-config-file",
               "Vier Grenzen sollten Sie kennen, bevor Sie die Datei "
               "einchecken. Wenn <strong>beide</strong> Dateien vorliegen, "
               "<strong>gewinnt <code>.einvoice.toml</code> vollst&auml;ndig"
               "</strong>: Die <code>[tool.einvoice]</code>-Tabelle wird "
               "nicht hinzugemischt und nicht einmal gelesen &mdash; eine "
               "kaputte Tabelle neben einer guten <code>.einvoice.toml</code> "
               "&auml;ndert nichts, und sie zu reparieren ebenso wenig. Der "
               "Konfigurationslayer geh&ouml;rt <em>allein</em> dem "
               "Konsolenprogramm <code>einvoice</code>: <code>python3 -m "
               "einvoice.report</code> liest weder eine "
               "<code>.einvoice.toml</code> noch eine "
               "<code>[tool.einvoice]</code>-Tabelle. Das geh&ouml;rt "
               "ausdr&uuml;cklich gesagt, weil der empfohlene Weg, einen "
               "<code>--baseline</code>-Bericht aufzuzeichnen, genau "
               "&uuml;ber diesen Einstiegspunkt l&auml;uft &mdash; dort "
               "geben Sie die Einstellungen weiterhin auf der "
               "Kommandozeile mit. Eine <em>fehlerhafte</em> "
               "Konfigurationsdatei ist ein Bedienfehler, "
               "<strong>Exit-Code&nbsp;2</strong>, mit Nennung der Datei und "
               "des Schl&uuml;ssels: ein unbekannter Schl&uuml;ssel, ein "
               "Wert, der keine Zeichenkette ist, oder eine unlesbare Datei "
               "brechen den Lauf ab, statt still auf die eingebauten "
               "Voreinstellungen zur&uuml;ckzufallen. Und ein ausdr&uuml;ckl"
               "icher Schalter auf der Kommandozeile gewinnt weiterhin: Die "
               "Reihenfolge ist <strong>Schalter &gt; Konfigurationsdatei "
               "&gt; eingebaute Voreinstellung</strong>. Die Datei "
               "&auml;ndert also, was Sie bekommen, wenn Sie nichts sagen "
               "&mdash; nie das, was Sie bekommen, wenn Sie etwas sagen")
      + ".</p>")

    # KONFORMITAETSBELEG (T-VHRCPT.1) — deutsche Fassung des englischen
    # Absatzes: EIN Claim fuer das Paar (receipt + --verify), mit denselben
    # tragenden Grenzen (nur manipulations-ERKENNEND, weil content_sha256 den
    # Rumpf abdeckt und sich nicht selbst deckt; keine Uhrzeit; kein
    # Zertifikat). Uebersetzte PROSA, kein KoSIT-Regeltext; die gezeigten
    # Befehlsschreibweisen sind byte-identisch mit README.md. Die Datei
    # RECEIPT-VERIFICATION.md wird benannt, nie verlinkt.
    w("<p><strong>Ein Beleg zum Pr&uuml;fergebnis.</strong> Ein "
      "Validierungslauf ist fl&uuml;chtig: Der Exit-Code scrollt vorbei, und "
      "neben der archivierten Rechnung bleibt nichts liegen, was festh&auml;lt, "
      "was &uuml;berhaupt gepr&uuml;ft wurde. "
      + _claim("conformance-receipt",
               "<code>einvoice receipt invoice.xml</code> schreibt ein "
               "kleines, deterministisches JSON-Dokument, das festh&auml;lt, "
               "<em>welche Bytes</em> gepr&uuml;ft wurden &mdash; "
               "<code>input_sha256</code>, der SHA-256-Wert der rohen "
               "Eingabedatei &mdash;, unter welchem Profil und mit welcher "
               "Programmversion, mit welchem Ergebnis und welche fatalen "
               "Regel-IDs ausgel&ouml;st haben, umschlossen von einem "
               "<code>content_sha256</code> &uuml;ber den kanonisierten Rumpf "
               "des Dokuments selbst; <code>einvoice receipt --verify "
               "receipt.json</code> rechnet genau diesen Wert mit einem "
               "einzigen Befehl nach, offline, ohne Server und ohne dass "
               "irgendetwas hochgeladen wird")
      + ".</p>")
    w("<p>Das hei&szlig;t: Manipulationen werden <strong>erkennbar</strong>, "
      "nicht verhindert. <code>content_sha256</code> deckt <em>nur</em> den "
      "Rumpf ab und ist nicht Teil seines eigenen Hash-Eingangs. Jede "
      "&Auml;nderung an einem Rumpffeld &mdash; und ebenso ein "
      "verf&auml;lschter <code>content_sha256</code> selbst &mdash; wird "
      "erkannt; wer dagegen Rumpf <em>und</em> Hash gemeinsam neu schreibt, "
      "erh&auml;lt einen in sich stimmigen, aber gef&auml;lschten Beleg, der "
      "sauber durch die Pr&uuml;fung geht. Dagegen hilft nur ein Anker "
      "au&szlig;erhalb des Dokuments: den <code>content_sha256</code> mit "
      "einem unabh&auml;ngig aufbewahrten Wert vergleichen, oder die "
      "Validierung auf den Originalbytes wiederholen, die der Beleg &uuml;ber "
      "<code>input_sha256</code> benennt, und den Rumpf vergleichen. Das "
      "Nachrechen-Rezept f&uuml;r beliebige Sprachen steht in "
      "<code>RECEIPT-VERIFICATION.md</code> im Quell-Checkout. Eine Uhrzeit "
      "tr&auml;gt der Beleg standardm&auml;&szlig;ig bewusst nicht: Gleiche "
      "Eingabebytes und gleiches Profil ergeben bei jedem Lauf ein "
      "byte-identisches Dokument, der Beleg h&auml;lt also fest, <em>was</em> "
      "gepr&uuml;ft wurde, nicht wann. "
      + _claim("green-not-legal-conformance",
               "Und er ist ein Protokoll, kein Zertifikat: Ein "
               "gr&uuml;nes Ergebnis darin hei&szlig;t nur <em>keine "
               "implementierte fatale Regel hat ausgel&ouml;st</em> &mdash; "
               "nicht &bdquo;rechtsverbindlich konforme XRechnung&ldquo;")
      + ".</p>")

    # DEUTSCHER, ARCHIVIERBARER KONFORMITAETSBERICHT (T-VHDE.4) — deutsche
    # Fassung des englischen Absatzes, gleicher Claim-Slug. UEBERSETZTE
    # PROSA, kein neuer deutscher REGELTEXT (c&d 14): jede Zahl und jede
    # Aussage steht so bereits in QUICKSTART.de.md / README.md /
    # EXIT-CODES.md. Die beiden Zahlen sind tragend und duerfen NIE
    # vermischt werden: 50 = amtlicher KoSIT-Meldungstext (message_de),
    # 297 = deutsche Regeltitel und Behebungshinweise. Der gruene Befund
    # nutzt den BESTEHENDEN Slug green-not-legal-conformance. Ueber den
    # Browser-Validator wird hier nichts behauptet.
    w("<p><strong>Ein Bericht zum Weiterleiten.</strong> Die Terminalausgabe "
      "ist f&uuml;r Sie. Wer die Rechnung korrigieren muss, ist meist jemand "
      "anderes &mdash; der Lieferant, der sie geschickt hat, oder die "
      "Steuerberatung, die sie ablegt &mdash;, und keiner von beiden startet "
      "daf&uuml;r eine Kommandozeile. "
      + _claim("german-html-report",
               "<code>--format html</code> macht aus demselben Lauf ein "
               "<em>in sich geschlossenes</em> Konformit&auml;tsdokument: "
               "eine einzige HTML-Datei auf der Standardausgabe, das "
               "gesamte Styling eingebettet und <strong>keine einzige "
               "externe Ressource</strong> &mdash; kein Skript, kein Bild, "
               "keine Web-Schrift, kein CDN, kein Tracking &mdash; und kein "
               "Zeitstempel, also stellt sie sich offline aus einem "
               "Archivordner in f&uuml;nf Jahren noch genauso dar, und zwei "
               "L&auml;ufe &uuml;ber dieselbe Rechnung liefern "
               "byte-identische Dateien. Mit <code>--lang de</code> ist es "
               "ein <em>deutsches</em> Dokument: Titel, &Uuml;berschriften, "
               "Statusbanner und Feldbeschriftungen deutsch, die "
               "Deklaration <code>&lt;html lang=\"de\"&gt;</code>, und zu "
               "jedem Befund ein deutscher Regeltitel und ein deutscher "
               "Korrekturhinweis unter der &Uuml;berschrift "
               "<code>Behebung</code>. Der Fu&szlig;bereich belegt die "
               "Herkunft des Ergebnisses &mdash; Engine-Version, Zahl der "
               "durchgesetzten Gesch&auml;ftsregeln und der vollst&auml;ndige "
               "64-stellige Attestierungs-Hash, nie abgek&uuml;rzt, denn ein "
               "gek&uuml;rzter Hash l&auml;sst sich nicht nachrechnen. Diese "
               "Werte werden nicht in den Bericht getippt, sondern aus "
               "derselben Nutzlast gelesen, die <code>einvoice info "
               "--json</code> ausgibt: Der Empf&auml;nger f&uuml;hrt "
               "<code>einvoice info --json</code> auf seiner eigenen "
               "Installation aus und vergleicht die Zahlen, statt uns zu "
               "glauben. Was ein Build nicht ermitteln kann, l&auml;sst der "
               "Fu&szlig;bereich als ganze Zeile weg, statt "
               "&bdquo;unbekannt&ldquo; hinzuschreiben &mdash; er wird "
               "k&uuml;rzer, nie falsch")
      + ". Der Befehl lautet <code>einvoice validate --profile xrechnung "
      "--lang de --format html invoice.xml</code>, wortgleich so, wie ihn "
      "<code>QUICKSTART.md</code> f&uuml;hrt.</p>")
    w("<p>Wie deutsch dieses Dokument ist, bestimmen <strong>zwei "
      "verschiedene Zahlen &uuml;ber zwei verschiedene Felder</strong>. "
      "<strong>Genau 50 der 297 Regeln</strong> tragen einen "
      "<em>amtlichen</em> deutschen Meldungstext: die Katalogeintr&auml;ge "
      "mit <code>de_source == \"kosit\"</code>, deren vendorierter "
      "KoSIT-<code>&lt;sch:assert&gt;</code>-Text selbst deutsch ist (die "
      "deutsch verfasste Familie <code>BR-DE-*</code>, "
      "<code>BR-DE-CVD-*</code>, <code>BR-TMP-*</code>, <code>BR-DEX</code>), "
      "Wort f&uuml;r Wort &uuml;bernommen. Ein Befund au&szlig;erhalb dieser "
      "50 beh&auml;lt den ma&szlig;geblichen englischen Originalsatz und "
      "<em>sagt das auch</em>: Der Absatz ist sichtbar mit "
      "<code>[en]</code> markiert, mit <code>lang=\"en\"</code> "
      "ausgezeichnet, und eine Anmerkung im Dokument erkl&auml;rt die "
      "Markierung &mdash; den verbindlichen Wortlaut zu zeigen ist "
      "ehrlicher, als f&uuml;r eine Regel einen deutschen Satz zu erfinden, "
      "den die Norm nie geschrieben hat. Die <strong>Regeltitel</strong> und "
      "die <strong>Behebungshinweise</strong> sind eine andere Sache: Sie "
      "sind f&uuml;r <strong>alle 297</strong> Regeln deutsch, und der "
      "Bericht vermerkt <em>pro Regel</em>, woher dieses Deutsch stammt "
      "&mdash; amtlicher KoSIT-Wortlaut bei den 50, eine &Uuml;bersetzung "
      "dieses Projekts bei den &uuml;brigen 247 (alle 297 "
      "Korrekturhinweise sind projekteigen formuliert, die 50 "
      "eingeschlossen). Genau diese Kennzeichnung ist der Punkt: "
      "Projektprosa wird einem Leser nie als Wortlaut der Norm "
      "untergeschoben. "
      + _claim("green-not-legal-conformance",
               "Und ein gr&uuml;ner Bericht ist keine Rechtskonformit&auml;t "
               "&mdash; er hei&szlig;t &bdquo;keine implementierte fatale "
               "Regel hat ausgel&ouml;st&ldquo;, nicht "
               "&bdquo;rechtsverbindlich konforme XRechnung&ldquo;")
      + ".</p>")

    # The honest-alternatives disclosure, MIRRORED (not invented) from the
    # German licensing page's "Die kostenlosen offiziellen Werkzeuge" section
    # and from the English /compare/ page: same voice, same concessions, no
    # claim appears here first. Placed before the closing "Weiterfuehrend"
    # block so a German reader still evaluating the tool meets it.
    w("<h2>Die kostenlosen offiziellen Werkzeuge</h2>")
    w("<p>Damit die Einordnung stimmt: Der "
      '<a href="%s">KoSIT-Validator</a> ist die <strong>offizielle</strong> '
      "Referenzimplementierung f&uuml;r die XRechnung-Pr&uuml;fung und ist "
      'kostenlos und quelloffen; auch <a href="%s">Mustangproject</a> ist '
      "kostenlose Open-Source-Software. Beide kosten Sie nichts, und nichts "
      "auf dieser Seite ersetzt sie oder wird von ihnen verlangt. Welches "
      "Werkzeug wof&uuml;r taugt &mdash; einschlie&szlig;lich der Punkte, an "
      "denen die beiden anderen mehr k&ouml;nnen (XSD-Pr&uuml;fung, "
      "vollst&auml;ndige Peppol-BIS-&Ouml;kosysteme, das Schreiben von "
      "ZUGFeRD-PDFs) &mdash; steht im ehrlichen "
      '<a href="../compare/index.html">Vergleich</a> '
      "(englischsprachig).</p>" % (_h(_KOSIT_VALIDATOR_URL), _h(_MUSTANG_URL)))

    # ---- Weiterfuehrend ----------------------------------------------------
    w("<h2>Weiterf&uuml;hrend</h2>")
    w('<ul class="rules">')
    w('<li><a href="validate/index.html">Im Browser validieren</a> '
      "&mdash; dieselbe Engine l&auml;uft per WebAssembly (Pyodide) direkt "
      "im Browser: Rechnung ausw&auml;hlen, Befunde lesen, nichts "
      "installieren. "
      + _claim("invoice-never-uploaded",
               "Die Rechnung verl&auml;sst Ihren Rechner nie")
      + "; nur die "
      "Laufzeit wird nach einem Klick einmalig geladen (~13&nbsp;MB).</li>")
    w('<li><a href="../rules/index.html">Regel-Referenz</a> &mdash; jede der '
      "297 Regeln mit eigener Seite: Anforderung, BT-/BG-Begriffe, "
      "XML-Position, Korrekturhinweis auf Englisch und Deutsch, w&ouml;rtlicher "
      "offizieller Schematron-Assert. "
      + _claim("no-german-rule-pages",
               "Eigene deutsche Regelseiten gibt es bewusst nicht")
      + " &mdash; der deutsche Text steht auf jeder Regelseite und "
      "in der CLI unter <code>--lang de</code>.</li>")
    w('<li><a href="walkthrough/index.html">Praxisbeispiel &mdash; Schritt '
      "f&uuml;r Schritt</a> &mdash; dieselbe kaputte Rechnung von oben, vom "
      "roten CI-Lauf zur bestandenen Pr&uuml;fung, auf Deutsch "
      '(auch als <a href="../walkthrough/index.html">englische Fassung</a>).'
      "</li>")
    # Licensing: the GERMAN edition (T-VHDEV.3) — the money page must not
    # switch this reader into English the moment they ask what it costs. The
    # English page stays one click away from there (hreflang alternates both
    # directions plus a visible link at the bottom of each edition).
    w('<li><a href="licensing/index.html">Lizenz</a> &mdash; Apache-2.0 '
      "f&uuml;r alle, auch f&uuml;r Closed-Source-Einbettung; die optionale "
      "kommerzielle Lizenz ($29&nbsp;/&nbsp;$290) kauft Support und "
      "Update-Hinweise, nie die Nutzungserlaubnis "
      '(auch als <a href="../licensing/index.html">englische Fassung</a>).'
      "</li>")
    w('<li><a href="../index.html">English overview</a> &mdash; die '
      "ausf&uuml;hrliche englische Produktseite mit der vollst&auml;ndigen "
      "Abdeckungs-Geschichte und den Sicherheitsdetails zum Parsen nicht "
      "vertrauensw&uuml;rdiger XML-Eingaben.</li>")
    w("</ul>")

    w("<footer>")
    w("Generiert von <code>gen_site.py</code>; alle Kommandos byte-identisch "
      "mit den testgepr&uuml;ften englischen Anleitungen "
      "(<code>QUICKSTART.md</code>, <code>ci/README.md</code>). Diese Seite "
      "ist eigenst&auml;ndig und &ouml;ffnet offline ohne Netzwerkzugriffe.")
    w("</footer>")
    w("</main>")
    w("</body>")
    w("</html>")
    return "\n".join(p) + "\n"


# The two conformance profiles a catalog rule can belong to. A rule's profile
# is DERIVED from the catalog's own ``provenance.source`` (the Schematron
# artifact the assert was lifted from) by taking the part before the syntax
# suffix — ``en16931-ubl`` -> ``en16931``; ``xrechnung-ubl`` / ``xrechnung-cii``
# -> ``xrechnung``. That is a mechanical split, not a hand-authored per-rule
# table, so a new rule (or a new syntax binding of an existing profile) needs no
# edit here; an UNKNOWN profile raises rather than silently rendering a wrong
# cell.
_RULE_PROFILES = ("en16931", "xrechnung")


def _profile_of(rule_id, entry):
    """Conformance profile of one catalog rule, derived from its provenance.

    ``provenance.source`` names the official artifact the assert came from
    (``en16931-ubl``, ``xrechnung-ubl``, ``xrechnung-cii``). The profile is the
    segment before the first ``-``; anything outside :data:`_RULE_PROFILES` is a
    catalog change this renderer has not been taught, and fails loudly here
    instead of publishing an invented value.
    """
    source = (entry.get("provenance") or {}).get("source") or ""
    profile = source.split("-", 1)[0]
    if profile not in _RULE_PROFILES:
        raise ValueError(
            "rule %s: provenance.source %r yields profile %r, which is not one "
            "of %r — teach _profile_of() before regenerating the site"
            % (rule_id, source, profile, list(_RULE_PROFILES)))
    return profile


# Extra styling for the rule-index hub only (the reference table). Kept OUT of
# the shared _STYLE so the 297 committed rule pages are untouched by it; it is
# appended inside the hub's single <style> element by _doc_head(style_extra=).
# Inline CSS only — this page family carries no JavaScript, and the only
# <script> on the hub is its application/ld+json block.
_HUB_STYLE = """
main { max-width: 62rem; }
.tw { overflow-x: auto; margin: 0 0 .3rem; }
table.ruletab { border-collapse: collapse; width: 100%; font-size: .82rem;
  line-height: 1.4; }
table.ruletab th, table.ruletab td { border: 1px solid #d0d7de;
  padding: .3rem .5rem; text-align: left; vertical-align: top; }
table.ruletab thead th { background: #f6f8fa; font-size: .72rem;
  text-transform: uppercase; letter-spacing: .03em; color: #57606a;
  white-space: nowrap; }
table.ruletab th[scope="row"] { font-weight: 400; white-space: nowrap; }
table.ruletab td.loc code, table.ruletab td.terms { font-size: .95em; }
table.ruletab td.terms, table.ruletab td.sevcell, table.ruletab td.profcell,
table.ruletab td.famcell { white-space: nowrap; }
table.ruletab tbody tr:target { outline: 2px solid #0969da;
  background: #fff8c5; }
@media (prefers-color-scheme: dark) {
  table.ruletab th, table.ruletab td { border-color: #30363d; }
  table.ruletab thead th { background: #161b22; color: #8b949e; }
  table.ruletab tbody tr:target { background: #2d2a1a; }
}
""".strip()

# Column headers of the rule table, in render order. One place to change, used
# for the <thead> row of EVERY family section.
_HUB_COLUMNS = ("Rule", "Requirement", "Severity", "Profile", "Family",
                "Syntax", "BT/BG terms", "XML location")


def render_hub(catalog):
    """The rule index hub (``www/rules/index.html``) — pure, deterministic.

    Since the crawl consolidation (T-VHCRAWL.1) this is the ONE rule URL the
    sitemap asks Google to index, so it has to be the one destination a support
    reply, a forum answer or a CI log can deep-link INTO. It therefore renders a
    real reference ``<table>`` per rule family — one row per asserted rule,
    every row carrying a stable ``id`` equal to its rule id, so
    ``…/einvoice/rules/#BR-DE-15`` lands on that rule's row.

    Every cell is READ from ``remediation_catalog.json`` (the same catalog the
    engine and the per-rule pages render from): title, severity, BT/BG terms and
    XML location verbatim, profile derived by :func:`_profile_of`, family by
    gen_rules_doc's ``family_of()`` + ``FAMILY_LABELS`` (imported — never a
    second hand-authored copy). Nothing on this page is hand-typed per rule, so
    it cannot drift from the engine.

    Cells are deliberately COMPACT (no ``fix`` / ``fix_de`` prose): the row is a
    lookup line, the linked per-rule page is the full article. That also keeps
    the hub far away from ``RULE_PAGE_SIMILARITY_CEILING`` against the rule
    pages that are still sitemapped.

    OUT OF SCOPE ON PURPOSE (T-VHCRAWL.4): the URL the CLI prints for
    ``--explain`` (see einvoice/cli.py, T-VHUX2.1) is NOT repointed at an anchor
    on this page. The per-rule page is the richer destination, it still resolves
    live, and repointing it would force a golden-snapshot regeneration for no
    user gain.
    """
    # Group rule ids by family using gen_rules_doc.family_of() (the ONE family
    # classifier). Families appear in first-seen catalog order; rules keep their
    # catalog order within a family — the same canonical order gen_rules_doc
    # renders RULES.md in.
    order = []
    buckets = {}
    for rid in catalog:
        fam = _family_of(rid)
        if fam not in buckets:
            buckets[fam] = []
            order.append(fam)
        buckets[fam].append(rid)
    groups = [(fam, buckets[fam]) for fam in order]
    n = len(catalog)
    fatal = sum(1 for e in catalog.values() if e.get("severity") == "fatal")
    warn = sum(1 for e in catalog.values() if e.get("severity") == "warning")
    info = sum(1 for e in catalog.values()
               if e.get("severity") == "information")
    # Profile split, DERIVED (never restated by hand) — this also validates
    # every rule's provenance.source before a single row is emitted.
    profiles = {rid: _profile_of(rid, entry) for rid, entry in catalog.items()}
    n_en = sum(1 for v in profiles.values() if v == "en16931")
    n_xr = sum(1 for v in profiles.values() if v == "xrechnung")
    # Syntax split, DERIVED at render time by joining export/rules.json on rule
    # id (the ONE place the per-syntax binding is published; the remediation
    # catalog carries no syntax field). Never typed as a literal, so the
    # sentence below and the Syntax column cannot disagree with the export.
    syntaxes = {rid: (_EXPORT_RULES.get(rid) or {}).get("syntax", "")
                for rid in catalog}
    n_both = sum(1 for v in syntaxes.values() if v == "both")
    n_ubl = sum(1 for v in syntaxes.values() if v == "ubl")
    n_cii = sum(1 for v in syntaxes.values() if v == "cii")

    title = "EN 16931 / XRechnung rule index — einvoice rule reference"
    description = ("Every EN 16931 / XRechnung business rule the einvoice "
                   "validator checks (%d rules across %d families) in one "
                   "table: severity, profile, BT/BG terms and XML location, "
                   "each row linking to that rule's reference page."
                   % (n, len(groups)))
    p = []
    w = p.append
    # Structured data: the visible "einvoice / EN 16931 / XRechnung rule
    # reference" trail (the 297 rule pages carry their own TechArticle block).
    w(_doc_head(title, description, _url_hub(), style_extra=_HUB_STYLE,
                ld=_ld_breadcrumb((
                    ("einvoice", _url_landing()),
                    ("EN 16931 / XRechnung rule reference", _url_hub())))))
    w("<body>")
    w("<main>")
    w('<p class="crumb"><a href="../index.html">einvoice</a> / '
      "EN 16931 / XRechnung rule reference</p>")
    w("<h1>Rule index</h1>")
    w('<p class="lead">Every EN 16931 / XRechnung business rule the einvoice '
      "engine can fire, grouped by rule family, one row per rule. The row gives "
      "you the answer most lookups actually need — engine severity, profile, "
      "the BT/BG business terms the rule touches and the XML location it points "
      "at. The rule id links to that rule's own page, which adds the one-line "
      "fix in English and German and the verbatim official Schematron "
      "assert.</p>")
    w("<p><strong>%d rules</strong> in total — %d fatal, %d warning, "
      "%d information — across %d families. Family headings are the standard "
      "EN 16931 / XRechnung rule-family labels; every cell below is rendered "
      "from the remediation catalog the engine itself validates against. "
      "The bindings are not uniform: %d of the %d bind both invoice syntaxes, "
      "%d of the %d bind %s only and %d of the %d bind %s only, as published "
      "per rule id in <code>export/rules.json</code> and shown in the Syntax "
      "column. "
      '<a href="../index.html">Back to the overview</a>.</p>'
      % (n, fatal, warn, info, len(groups),
         n_both, n, n_ubl, n, _SYNTAX_SHORT["ubl"], n_cii, n,
         _SYNTAX_SHORT["cii"]))
    # How to READ the table, plus the one thing a reader cannot derive from the
    # cells: where the profile column comes from. Counts are derived above.
    w("<p><strong>Profile</strong> says which artifact asserts the rule: "
      "<code>en16931</code> for the %d rules that come from the EN 16931 UBL "
      "Schematron (they fire for any EN 16931 invoice), <code>xrechnung</code> "
      "for the %d that come from the German KoSIT XRechnung Schematron (they "
      "fire only when the invoice claims an XRechnung customization). "
      "<strong>Severity</strong> is what the engine does: <code>fatal</code> "
      "fails the run, <code>warning</code> and <code>information</code> are "
      "reported without failing it unless you raise the threshold. "
      "<strong>Syntax</strong> is which invoice syntax the rule binds, joined "
      "on rule id from <code>export/rules.json</code>: a cell naming both "
      "%s and %s means the rule fires against either, a cell naming one means "
      "it fires only against that one — so a shop that emits a single syntax "
      "can see which rows are its own. "
      "<strong>XML location</strong> is the element the rule is anchored to, "
      "written as the UBL/CII path fragment the report prints.</p>"
      % (n_en, n_xr, _SYNTAX_SHORT["ubl"], _SYNTAX_SHORT["cii"]))
    # Deep-linking is the whole point of the consolidation: say it once, plainly.
    w("<p>Every row has a stable anchor equal to its rule id, so "
      "<code>%s#BR-DE-15</code> opens this page at that rule — usable in a "
      "support reply, a ticket or a CI log.</p>" % _h(_url_hub()))

    # Family table of contents (in-page anchors to the <section> ids below;
    # rule rows carry their own anchors inside each section).
    w('<nav class="toc">')
    w('<ul class="rules">')
    for fam, ids in groups:
        w('<li><a href="#%s">%s</a> (%d)</li>'
          % (_h(fam), _h(fam), len(ids)))
    w("</ul>")
    w("</nav>")

    # One section per family: real explanatory intro + the family's rule table.
    for fam, ids in groups:
        label = _FAMILY_LABELS.get(fam, "%s rules." % fam)
        w('<section class="fam" id="%s">' % _h(fam))
        w("<h2>%s <small>(%d)</small></h2>" % (_h(fam), len(ids)))
        w('<p class="intro">%s</p>' % _h(label))
        w('<div class="tw">')
        w('<table class="ruletab">')
        w("<thead>")
        # Column headers use <th scope="col">; the id cell of each row uses
        # <th scope="row"> so a screen reader announces the rule id as the row
        # header for every other cell.
        w("<tr>" + "".join('<th scope="col">%s</th>' % _h(c)
                           for c in _HUB_COLUMNS) + "</tr>")
        w("</thead>")
        w("<tbody>")
        for rid in ids:
            entry = catalog[rid]
            rtitle = entry.get("title", "")
            sev = entry.get("severity", "")
            terms = ", ".join(entry.get("bt_bg") or []) or "—"
            loc = entry.get("location_hint", "")
            loc_cell = ("<code>%s</code>" % _h(loc)) if loc else "—"
            # ONE <tr> per line (the site gates count rows by line) and the row
            # id IS the catalog rule id, so the anchor cannot drift from the
            # catalog. The link is relative: the hub is www/rules/index.html and
            # the rule page is www/rules/<id>/index.html, so it also resolves
            # offline.
            w('<tr id="%s">'
              '<th scope="row"><a href="%s/index.html"><code>%s</code></a></th>'
              '<td>%s</td>'
              '<td class="sevcell">%s</td>'
              '<td class="profcell">%s</td>'
              '<td class="famcell"><a href="#%s">%s</a></td>'
              '<td class="syncell">%s</td>'
              '<td class="terms">%s</td>'
              '<td class="loc">%s</td>'
              "</tr>"
              % (_h(rid), _h(rid), _h(rid), _h(rtitle), _h(sev),
                 _h(profiles[rid]), _h(fam), _h(fam),
                 _h(_syntax_cell(syntaxes[rid])), _h(terms), loc_cell))
        w("</tbody>")
        w("</table>")
        w("</div>")
        w("</section>")

    w("<footer>")
    w("Generated from <code>remediation_catalog.json</code> (single source of "
      "truth) by <code>gen_site.py</code>, reusing the family grouping and "
      "labels of <code>gen_rules_doc.py</code>. Self-contained: this page opens "
      "offline with no network requests.")
    w("</footer>")
    w("</main>")
    w("</body>")
    w("</html>")
    return "\n".join(p) + "\n"


# Extra styling for the walkthrough page only (code blocks + finding cards).
# Kept in a SEPARATE constant so the shared _STYLE (and therefore the 200+
# committed rule pages) is not touched by adding this one page.
_WALK_STYLE = """
pre { background: #f6f8fa; border: 1px solid #d0d7de; border-radius: .5rem;
  padding: .8rem 1rem; overflow-x: auto; font-size: .78rem; line-height: 1.45;
  margin: .6rem 0; }
.step { margin: 2.2rem 0 0; }
.step h2 { margin-bottom: .3rem; }
.finding { border: 1px solid #d0d7de; border-radius: .6rem;
  padding: .7rem 1rem; margin: .8rem 0; }
.finding .fhead { display: flex; flex-wrap: wrap; gap: .5rem; align-items: center;
  margin: 0 0 .35rem; }
.finding .fhead code { font-size: .9em; }
.finding h3 { margin: .3rem 0; font-size: 1.02rem; }
.finding .hint { color: #57606a; font-size: .92rem; margin: .35rem 0 0; }
.pass { border-left: 4px solid #1a7f37; padding-left: .9rem; margin: 1rem 0; }
.summary code { font-weight: 700; }
@media (prefers-color-scheme: dark) {
  pre { background: #161b22; border-color: #30363d; color: #e6edf3; }
  .finding { border-color: #30363d; }
  .finding .hint { color: #8b949e; }
}
""".strip()


def _strip_leading_comment(xml):
    """Drop the first ``<!-- ... -->`` block (the provenance header) from an XML
    string so a body diff shows ONLY invoice-content changes, not the differing
    provenance comments of broken.xml vs fixed.xml."""
    return re.sub(r"<!--.*?-->\n?", "", xml, count=1, flags=re.S)


def _body_diff(broken_xml, fixed_xml):
    """Unified diff of the two invoice BODIES (provenance comments stripped).

    For this example the diff is exactly the two restored elements
    (``<cbc:BuyerReference>`` and the seller ``<cac:Contact>`` group), so it is
    an honest, derived picture of the fix — never hand-authored.
    """
    b = _strip_leading_comment(broken_xml).splitlines()
    f = _strip_leading_comment(fixed_xml).splitlines()
    return "\n".join(difflib.unified_diff(
        b, f, fromfile="broken.xml", tofile="fixed.xml", lineterm=""))


def _walkthrough_inputs():
    """Read the committed example corpus (broken/fixed XML + the live report).

    The report is the REAL engine output committed at
    examples/01-missing-fields/report.json — regenerated from the engine by
    gen_examples.py and asserted current by test_examples.py, so it can never
    silently drift from what the tool emits. This function never runs the engine
    itself (gen_site stays offline/deterministic); the anti-drift guarantee is
    provided by test_walkthrough.py, which re-runs the LIVE engine and fails if
    the rendered report content disagrees.
    """
    with open(EX_BROKEN, encoding="utf-8") as fh:
        broken = fh.read()
    with open(EX_FIXED, encoding="utf-8") as fh:
        fixed = fh.read()
    with open(EX_REPORT, encoding="utf-8") as fh:
        report = json.load(fh)
    return broken, fixed, report


def render_walkthrough(catalog):
    """The worked walkthrough page (``www/walkthrough/index.html``) — pure.

    A 5-minute quickstart: (a) a deliberately-broken XRechnung invoice, (b) the
    REAL conformance report the engine produces for it (each finding's rule id
    linked to its per-rule reference page, plain-language title, EN 16931 BT/BG
    terms and the fix hint — straight from the committed live report.json), and
    (c) the corrected invoice, shown as the exact element diff, which the engine
    then accepts. Every invoice/report-derived string is HTML-escaped; the page
    is self-contained and opens offline with no network requests.
    """
    broken_xml, fixed_xml, report = _walkthrough_inputs()
    source = report.get("source", "")
    profile = report.get("profile", "")
    violations = report.get("violations") or []
    fatal_count = report.get("fatal_count", 0)
    warning_count = report.get("warning_count", 0)
    violation_count = report.get("violation_count", len(violations))
    n_fatal = sum(1 for v in violations if v.get("severity") == "fatal")
    body_diff = _body_diff(broken_xml, fixed_xml)

    title = ("From a failing CI check to a passing e-invoice — a worked "
             "EN 16931 / XRechnung walkthrough — einvoice")
    description = ("A 5-minute worked example: a deliberately-broken XRechnung "
                   "UBL invoice, the real conformance report einvoice produces "
                   "(%d findings, %d fatal), and the exact two-element fix that "
                   "makes it pass." % (violation_count, n_fatal))
    canonical = _url_walkthrough()

    p = []
    w = p.append
    w("<!doctype html>")
    w('<html lang="en">')
    w("<head>")
    w('<meta charset="utf-8">')
    w('<meta name="viewport" content="width=device-width, initial-scale=1">')
    # INDEXABLE (VHW.3): no robots:noindex — this page is in the sitemap.
    w("<title>%s</title>" % _h(title))
    w('<meta name="description" content="%s">' % _h(description))
    w('<link rel="canonical" href="%s">' % _h(canonical))
    # hreflang alternates BOTH directions with the German walkthrough (T-VHDE.3):
    # this English page references itself (en) and the German page (de); x-default
    # points at the English (canonical-language) walkthrough. These are absolute
    # BASE_URL link elements (navigational/SEO, not fetched resources), built
    # from the same origin as the canonical so they can never disagree.
    w('<link rel="alternate" hreflang="en" href="%s">' % _h(_url_walkthrough()))
    w('<link rel="alternate" hreflang="de" href="%s">'
      % _h(_url_de_walkthrough()))
    w('<link rel="alternate" hreflang="x-default" href="%s">'
      % _h(_url_walkthrough()))
    # Link-preview card (Open Graph / Twitter) from the same title/description/
    # canonical this head already emitted; lang matches <html lang="en"> above.
    w(_share_meta(title, description, canonical, lang="en"))
    # Structured data: the visible "einvoice / rule reference / Walkthrough"
    # trail, item URLs from the same _url_*() helpers as the canonical above.
    w(_ld_script(_ld_breadcrumb((
        ("einvoice", _url_landing()),
        ("EN 16931 / XRechnung rule reference", _url_hub()),
        ("Walkthrough", canonical)))))
    # One inline <style> block: the shared base plus the walkthrough-only extra.
    # No external CSS/JS/CDN/font/script — offline-openable.
    w("<style>%s\n%s</style>" % (_STYLE, _WALK_STYLE))
    w("</head>")
    w("<body>")
    w("<main>")
    # Breadcrumb up to the landing + rule hub (relative, offline-resolvable):
    # this page is www/walkthrough/index.html.
    w('<p class="crumb"><a href="../index.html">einvoice</a> / '
      '<a href="../rules/index.html">EN 16931 / XRechnung rule reference</a> / '
      "Walkthrough</p>")
    w("<h1>From failing CI to a fixed invoice</h1>")
    w('<p class="lead">A five-minute worked example. We take a real German '
      "<strong>XRechnung</strong> (EN 16931 UBL) invoice with two required "
      "things removed, run the <code>einvoice</code> conformance checker exactly "
      "as a CI gate would, read the actual report it prints, and apply the fix "
      "until the invoice passes. Every finding below is produced by the real "
      "engine — the report is regenerated from the tool and a test fails the "
      "build if this page ever drifts from live output.</p>")
    w("<p>The engine behind this walkthrough asserts <strong>297 EN 16931 / "
      "XRechnung business rules</strong> — every official EN 16931 "
      "<code>BR-*</code> rule that can actually fire in either CEN syntax "
      "universe (UBL and CII) — every fireable code-list check now included, "
      "the complete German KoSIT layer including the Clean-Vehicle-Directive "
      "family, and the 21 <code>PEPPOL-EN16931-R*</code> rules KoSIT vendors "
      "(that subset only, not Peppol BIS Billing 3.0) — each rule "
      "differentially proven against the official Schematron artifacts at 0 "
      "divergences. The per-rule inventory and its honest limits live in "
      "<code>COVERAGE.md</code> in the repository.</p>")
    # First-use section: the console script `pip install verifyhash-einvoice`
    # puts on PATH is the PRIMARY taught form from here down. The example
    # invoices are NOT in the wheel, so this paragraph carries the plain
    # rendered phrase "repository checkout" that the repo's doc convention
    # (test_doc_commands_from_wheel.py) uses for exactly that situation, and
    # test_site_command_truth.py re-checks it for this page.
    w("<p>You can reproduce every step yourself. One install puts the "
      "<code>einvoice</code> console script on your PATH — "
      + _MIN_PYTHON_NBSP + ", "
      "zero dependencies, no network at validation time:</p>")
    w("<pre><code>python3 -m pip install verifyhash-einvoice\n"
      "einvoice validate --profile xrechnung invoice.xml</code></pre>")
    w("<p>Every command below is that same console script. The two invoice "
      "files it is pointed at (<code>%s/broken.xml</code> and "
      "<code>%s/fixed.xml</code>) live in the <strong>repository "
      "checkout</strong> — the PyPI wheel deliberately ships only the "
      "<code>einvoice</code> package, not the examples — so clone the "
      "repository if you want to run these exact paths, and run the commands "
      "from its <code>einvoice/</code> directory. Against an invoice of your "
      "own, every command works unchanged straight from the pip install.</p>"
      % (_h(EX_REL), _h(EX_REL)))
    # A pip-install-only reader must be able to finish the checker step with
    # nothing but this page: step 1 prints broken.xml IN FULL, so the reader
    # saves that block under a name of their own and step 2 shows the same
    # command against that name. No download link, no new URL — the file the
    # reader needs is already on the page. (Deliberately scoped to step 2:
    # steps 4-5 still use the checkout's fixed.xml.)
    w("<p>You do not have to clone anything to get as far as a real failure "
      "report, though. Step 1 below prints the broken invoice in full: save "
      "that block to a file of your own and run step 2 against your own "
      "filename.</p>")

    # ---- Step 1: the broken invoice ---------------------------------------
    w('<section class="step">')
    w("<h2>1. The broken invoice</h2>")
    w("<p>A supplier exported this UBL invoice, but two mandatory items are "
      "missing: the <strong>Buyer reference</strong> "
      "(<code>BT-10</code>, the <em>Leitweg-ID</em> routing id a German public "
      "buyer requires) and the <strong>SELLER CONTACT</strong> group "
      "(<code>BG-6</code>, a <code>cac:Contact</code> under the supplier "
      "party). Everything else is a byte-for-byte copy of a valid KoSIT test "
      "document, so these two omissions are the <em>only</em> reason it fails. "
      "The full file is <code>%s/broken.xml</code> in the repository "
      "checkout:</p>" % _h(EX_REL))
    w("<pre>%s</pre>" % _h(broken_xml))
    w("<p><strong>Working from the pip install alone?</strong> Select that "
      "whole block, save it as a file of your own — call it whatever you "
      "like, say <code>broken-invoice.xml</code>, in any directory — and use "
      "that filename wherever step 2 says "
      "<code>%s/broken.xml</code>. Neither the directory nor the filename is "
      "part of any rule: the checker reads the document, not where it is "
      "kept, so you get the same report shown in step 3.</p>" % _h(EX_REL))
    w("</section>")

    # ---- Step 2: run the checker (the CI gate) ----------------------------
    w('<section class="step">')
    w("<h2>2. Run the checker (this is your CI gate)</h2>")
    w("<p>Point the console script at the invoice (paths relative to the "
      "<code>einvoice/</code> directory of the repository checkout). In a CI "
      "pipeline this is the command whose non-zero exit fails the build "
      "&mdash; and this is the verdict it prints back:</p>")
    w("<pre>$ einvoice validate --profile xrechnung %s/broken.xml</pre>"
      % _h(EX_REL))
    # T-VHOUT2.1 — SHOW THE VERDICT, DO NOT DESCRIBE IT.
    #
    # This step used to open with the command and then spend a 60+ word
    # paragraph narrating output it never printed ("prints a human verdict:
    # FAIL: with the first fatal rule id, ... then two lookup lines ..."). The
    # page carried 7 <pre> blocks and ZERO transcripts, so a reader who ran
    # step 2 in their own shell had nothing to compare their screen against.
    # The defect is the RATIO, so the narrating sentences are DELETED below
    # rather than kept alongside the block — and NO new `$ einvoice` command
    # block is added, because commands already outnumbered outputs here.
    #
    # PROVENANCE — nothing in the block is hand-typed. It is lifted verbatim
    # from QUICKSTART.md's "Broken fixture -> non-zero exit code, naming the
    # rule" section (the identical block also stands in QUICKSTART.de.md,
    # which test_install_command_drift.py pins byte-identical to the English
    # source). Both files are registered in test_docs_example_output.py — with
    # the "fail" pin — which RE-DERIVES the block by running the shipped
    # engine (`validate --profile xrechnung
    # examples/01-missing-fields/broken.xml`) and byte-comparing stdout, so
    # this transcript cannot drift from the product without a registered gate
    # going red. It is also the SAME FILE this page's step 1 shows and its
    # step 2 command names (EX_REL/broken.xml), so command and answer match.
    #
    # No escaping is applied because none is needed: the donor bytes contain
    # no <, > or & (asserted when the literal was generated). Wrapped across
    # source lines only for readability — the rendered bytes are the donor's.
    w("<pre>"
      "FAIL: examples/01-missing-fields/broken.xml\n"
      "  BR-DE-2: The group 'SELLER CONTACT' (BG-6) must be transmitted.\n"
      "  offending element: cac:AccountingSupplierParty/cac:Party/cac:Contact"
      " (insertion point examples/01-missing-fields/broken.xml:28)\n"
      "  how to fix: einvoice --explain BR-DE-2\n"
      "  rule page:  https://verifyhash.com/einvoice/rules/BR-DE-2/\n"
      "  3 finding(s) total: 2 fatal, 1 non-fatal (--format json carries "
      "every field of each)\n"
      "  also violated:\n"
      "    [fatal] BR-DE-15: The element 'Buyer reference' (BT-10) must be "
      "transmitted.\n"
      "    [information] BR-DE-TMP-32: The invoice should state the "
      "delivery/service date: BT-72 'Actual delivery date', BG-14 'Invoicing "
      "period', or BG-26 'Invoice line period' on every line.\n"
      "Syntax-binding warnings: 0"
      "</pre>")
    w("<p><strong>That is real output, not a mock-up.</strong> Every byte of "
      "it is lifted character-for-character from <code>QUICKSTART.md</code> "
      "in the repository, where the build gate "
      "<code>test_docs_example_output.py</code> re-runs the engine on this "
      "same file and byte-compares its stdout against the block &mdash; so "
      "the transcript cannot drift away from what the tool does without a "
      "registered test going red. It was produced by a checkout at "
      "<strong>einvoice&nbsp;%s</strong>. This site and the PyPI wheel "
      "publish on separate schedules, so the build <code>pip install</code> "
      "hands you can be older than the one above: on 2026-08-18 the newest "
      "release on PyPI was 0.2.9. Run <code>einvoice --version</code> against "
      "your own install before assuming these bytes reproduce exactly.</p>"
      % _h(_ENGINE_VERSION))
    w("<p>The <code>rule page:</code> line is a real URL, not decoration: it "
      'resolves to <a href="../rules/BR-DE-2/index.html">the BR-DE-2 page</a> '
      "on this site, and the <code>BR-DE-15</code> named under "
      "<code>also violated:</code> has "
      '<a href="../rules/BR-DE-15/index.html">one as well</a>. Honest limit: '
      "that line is printed only for rules the shipped remediation catalogue "
      "covers, while <code>how to fix: einvoice --explain &lt;id&gt;</code> "
      "works offline for any rule id the run hands back.</p>")
    w("<p>Saved the block from step 1 under a name of your own instead? Then "
      "point the same command at that name — everything after the flags is "
      "just a path, so this is the whole command a pip-install reader "
      "types:</p>")
    w("<pre>$ einvoice validate --profile xrechnung broken-invoice.xml</pre>")
    w("<p><code>--profile xrechnung</code> is not optional here: the console "
      "script defaults to <code>--profile en16931</code> (the European core "
      "rule set), and under that profile this file <em>passes</em> — both "
      "missing fields are German <code>BR-DE-*</code> requirements. The run "
      "above exits <strong>1</strong> &mdash; that integer, not the summary "
      "text, is the contract a CI gate should read. For the whole "
      "finding list — what CI wants to archive — ask for JSON:</p>")
    w("<pre>$ einvoice validate --profile xrechnung --format json "
      "%s/broken.xml</pre>" % _h(EX_REL))
    w("<p>Same exit code, every finding in one array. Only <code>fatal</code> "
      "findings make an invoice invalid (mirroring the official Schematron "
      "<code>flag</code> semantics); <code>warning</code> and "
      "<code>information</code> findings are advisory and do not fail the "
      "build.</p>")
    # The module entry point is RETAINED (not deprecated, not disparaged): it
    # is what ci/validate-invoices.sh and action/run.py actually drive, and its
    # JSON envelope is the object the finding cards below are rendered from.
    w("<p>The older module form, "
      "<code>python3 -m einvoice.report %s/broken.xml --format json</code>, "
      "is fully supported and does the same work — it is the entry point the "
      "shipped CI gate script <code>ci/validate-invoices.sh</code> and the "
      "GitHub Action drive, it already defaults to "
      "<code>--profile xrechnung</code> (the console script defaults to "
      "<code>en16931</code>), and its JSON wraps the same findings in a "
      "versioned envelope with <code>report_version</code>, "
      "<code>schema</code>, <code>profile</code>, <code>fatal_count</code> and "
      "<code>warning_count</code>. That envelope is what the summary and the "
      "finding cards below are rendered from.</p>" % _h(EX_REL))
    w("</section>")

    # ---- Step 3: read the real report -------------------------------------
    w('<section class="step">')
    w("<h2>3. Read the report</h2>")
    w('<p class="summary">The engine reports <code>valid: %s</code> for '
      "<code>%s</code> under profile <code>%s</code>: "
      "<code>%d</code> findings in total, <code>%d</code> fatal and "
      "<code>%d</code> warning. Each finding names the violated rule, the "
      "EN 16931 business terms it touches, and a concrete fix hint. The rule id "
      "links to its full reference page.</p>"
      % (_h(json.dumps(report.get("valid"))), _h(source), _h(profile),
         violation_count, fatal_count, warning_count))

    for v in violations:
        rule = v.get("rule", "")
        severity = v.get("severity", "")
        vtitle = v.get("title", "")
        hint = v.get("fix_hint", "")
        terms = v.get("terms") or []
        terms_html = " ".join("<code>%s</code>" % _h(t) for t in terms)
        # Link the rule id back to its per-rule reference page when that page
        # exists (it always does for catalog rules; the guard keeps the link
        # from ever dangling). Relative path resolves offline: this page is
        # www/walkthrough/index.html, the rule page is www/rules/<id>/index.html.
        if rule in catalog:
            rule_html = ('<a href="../rules/%s/index.html"><code>%s</code></a>'
                         % (_h(rule), _h(rule)))
        else:
            rule_html = "<code>%s</code>" % _h(rule)
        w('<div class="finding">')
        w('<p class="fhead">%s <span class="sev">%s</span> %s</p>'
          % (rule_html, _h(severity), terms_html))
        w("<h3>%s</h3>" % _h(vtitle))
        w('<p class="hint">%s</p>' % _h(hint))
        w("</div>")

    w("<p>The two <code>fatal</code> findings (<code>BR-DE-15</code> and "
      "<code>BR-DE-2</code>) are why the invoice is rejected. The "
      "<code>information</code> finding is advisory — we leave it as-is so this "
      "stays a minimal two-field fix. For a full remediation write-up of any "
      "rule id you see in a failure, run "
      "<code>einvoice --explain BR-DE-15</code> — it reads no invoice and "
      "prints what the rule requires, its BT/BG terms, the XML location, the "
      "one-line fix and the verbatim official Schematron assert "
      "(<code>--lang de</code> for the German text).</p>")
    w("</section>")

    # ---- Step 4: the fix ---------------------------------------------------
    w('<section class="step">')
    w("<h2>4. Apply the fix</h2>")
    w("<p>Restore the two missing elements. This is the exact diff from "
      "<code>broken.xml</code> to the corrected <code>fixed.xml</code> "
      "(the provenance comment headers are omitted; the invoice bodies differ "
      "by nothing else):</p>")
    w("<pre>%s</pre>" % _h(body_diff))
    w("<p>A <code>cac:Contact</code> needs at least a name, telephone and/or "
      "e-mail; the buyer reference is the routing id your buyer gives you.</p>")
    w("</section>")

    # ---- Step 5: it passes -------------------------------------------------
    w('<section class="step">')
    w("<h2>5. The corrected invoice passes</h2>")
    w("<p>Re-run the same command on the corrected file "
      "(<code>%s/fixed.xml</code>, also from the repository checkout):</p>"
      % _h(EX_REL))
    w("<pre>$ einvoice validate --profile xrechnung --format json "
      "%s/fixed.xml</pre>" % _h(EX_REL))
    w('<p class="pass">It now exits <strong>0</strong> and reports '
      "<code>&quot;valid&quot;: true</code> with no fatal finding left — the "
      "advisory <code>BR-DE-TMP-32</code> is still listed, which is exactly "
      "why the verdict keys on severity rather than on the finding count. Both "
      "<code>BR-DE-*</code> fatals are gone and the invoice would pass this "
      "pre-flight. (This page&rsquo;s test re-runs the live engine on "
      "<code>fixed.xml</code> and fails the build unless it really passes with "
      "zero fatal findings.)</p>")
    w("<p><strong>Honest limit:</strong> a green result means &ldquo;no "
      "implemented <em>fatal</em> rule fired&rdquo; &mdash; advisory findings "
      "may still be listed, as above &mdash; not &ldquo;certified legally "
      "conformant&rdquo;. This is a fast pre-flight that catches the mistakes "
      "which trip up most first submissions — still run your buyer&rsquo;s "
      "official validator before you file.</p>")
    w("</section>")

    w('<section class="step">')
    w("<h2>Next</h2>")
    w('<p>Browse every rule the engine checks in the '
      '<a href="../rules/index.html">rule index</a>, or start from the '
      '<a href="../index.html">overview</a> for install and the CI-gate '
      "recipe.</p>")
    w("</section>")

    w("<footer>")
    w("The report on this page is rendered from "
      "<code>examples/01-missing-fields/report.json</code> — real engine output "
      "regenerated by <code>gen_examples.py</code> and drift-guarded by "
      "<code>test_examples.py</code> / <code>test_walkthrough.py</code>. "
      "Self-contained: this page opens offline with no network requests.")
    w("</footer>")
    w("</main>")
    w("</body>")
    w("</html>")
    return "\n".join(p) + "\n"


def render_de_walkthrough(catalog):
    """The German-language worked walkthrough (``www/de/walkthrough/``) — pure.

    Same live-engine source and same finding SET as :func:`render_walkthrough`
    (it calls :func:`_walkthrough_inputs` for the identical broken/fixed XML +
    report, and iterates the same violations in the same order), but wrapped in
    ORIGINAL German adoption prose written for a German reader — NOT a
    machine translation of the English page. The per-finding data (rule id,
    severity, BT/BG terms, the engine's title and fix hint) is the live report
    output verbatim; nothing about a rule is authored from memory, so this page
    can neither drop, invent, nor rename a finding. Every shell command is
    byte-identical to the English walkthrough's (drift-guarded by
    test_walkthrough.py). Same self-containment contract: one inline <style>
    (reusing the walkthrough-only _WALK_STYLE), an absolute self-referential
    canonical, hreflang alternates BOTH directions with the English walkthrough,
    no <script>, no external CSS/JS/CDN/font — offline-openable.

    Relative links resolve offline from ``www/de/walkthrough/index.html``: the
    landing/hub/rule pages are two levels up (``../../``), the German product
    page one level up (``../``).
    """
    broken_xml, fixed_xml, report = _walkthrough_inputs()
    source = report.get("source", "")
    profile = report.get("profile", "")
    violations = report.get("violations") or []
    fatal_count = report.get("fatal_count", 0)
    warning_count = report.get("warning_count", 0)
    violation_count = report.get("violation_count", len(violations))
    n_fatal = sum(1 for v in violations if v.get("severity") == "fatal")
    fatal_rules = [v.get("rule", "") for v in violations
                   if v.get("severity") == "fatal"]
    body_diff = _body_diff(broken_xml, fixed_xml)

    title = ("Vom roten CI-Lauf zur bestandenen E-Rechnung — ein "
             "XRechnung-/EN-16931-Praxisbeispiel Schritt für Schritt — einvoice")
    description = ("Durchgerechnetes Beispiel auf Deutsch: eine absichtlich "
                   "fehlerhafte XRechnung (UBL), der echte Konformitätsbericht "
                   "von einvoice (%d Befunde, %d fatal) und die exakte "
                   "Zwei-Element-Korrektur, die sie besteht."
                   % (violation_count, n_fatal))
    canonical = _url_de_walkthrough()

    p = []
    w = p.append
    w("<!doctype html>")
    w('<html lang="de">')
    w("<head>")
    w('<meta charset="utf-8">')
    w('<meta name="viewport" content="width=device-width, initial-scale=1">')
    # INDEXABLE: no robots:noindex — this page is in the sitemap.
    w("<title>%s</title>" % _h(title))
    w('<meta name="description" content="%s">' % _h(description))
    w('<link rel="canonical" href="%s">' % _h(canonical))
    # hreflang alternates BOTH directions with the English walkthrough: this
    # German page references itself (de) and the English page (en); x-default
    # points at the English (canonical-language) walkthrough. Absolute BASE_URL
    # link elements, same origin as the canonical.
    w('<link rel="alternate" hreflang="en" href="%s">' % _h(_url_walkthrough()))
    w('<link rel="alternate" hreflang="de" href="%s">'
      % _h(_url_de_walkthrough()))
    w('<link rel="alternate" hreflang="x-default" href="%s">'
      % _h(_url_walkthrough()))
    # Link-preview card (Open Graph / Twitter) from the same German title/
    # description/canonical above; lang matches <html lang="de"> -> de_DE.
    w(_share_meta(title, description, canonical, lang="de"))
    # Structured data: the visible German trail ("einvoice / Deutsch /
    # EN 16931 / XRechnung Regel-Referenz / Praxisbeispiel"). The labels are
    # the page's own rendered crumb words — nothing new was translated.
    w(_ld_script(_ld_breadcrumb((
        ("einvoice", _url_landing()),
        ("Deutsch", _url_de()),
        ("EN 16931 / XRechnung Regel-Referenz", _url_hub()),
        ("Praxisbeispiel", canonical)))))
    # Reuse the walkthrough-only inline style (same block as the English page).
    w("<style>%s\n%s</style>" % (_STYLE, _WALK_STYLE))
    w("</head>")
    w("<body>")
    w("<main>")
    # Breadcrumb up to the landing + rule hub (relative, offline-resolvable):
    # this page is www/de/walkthrough/index.html.
    w('<p class="crumb"><a href="../../index.html">einvoice</a> / '
      '<a href="../index.html">Deutsch</a> / '
      '<a href="../../rules/index.html">EN 16931 / XRechnung Regel-Referenz</a>'
      " / Praxisbeispiel</p>")
    w("<h1>Vom roten CI-Lauf zur bestandenen Rechnung</h1>")
    w('<p class="lead">Ein durchgerechnetes Beispiel in f&uuml;nf Minuten. '
      "Wir nehmen eine echte deutsche <strong>XRechnung</strong> "
      "(EN&nbsp;16931, UBL), entfernen zwei Pflichtangaben, lassen den "
      "<code>einvoice</code>-Konformit&auml;tspr&uuml;fer genau so laufen, wie "
      "es ein CI-Gate t&auml;te, lesen den tats&auml;chlich ausgegebenen "
      "Bericht und korrigieren die Rechnung, bis sie besteht. Jeder Befund "
      "unten stammt aus der echten Engine &mdash; der Bericht wird aus dem "
      "Werkzeug neu erzeugt, und ein Test l&auml;sst den Build fehlschlagen, "
      "sobald diese Seite von der Live-Ausgabe abweicht.</p>")
    w("<p>Die Engine hinter diesem Beispiel setzt <strong>297 "
      "Gesch&auml;ftsregeln aus EN&nbsp;16931 und XRechnung</strong> durch &mdash; "
      "jede ausl&ouml;sbare offizielle <code>BR-*</code>-Regel in beiden "
      "CEN-Syntaxwelten (UBL und CII) &mdash; jetzt einschlie&szlig;lich jeder "
      "ausl&ouml;sbaren Codelisten-Pr&uuml;fung, die komplette deutsche "
      "KoSIT-Schicht und die "
      "21 <code>PEPPOL-EN16931-R*</code>-Regeln, die KoSIT im offiziellen "
      "XRechnung-Artefakt mitliefert (nur diese Teilmenge, nicht Peppol BIS "
      "Billing&nbsp;3.0) &mdash; jede differentiell gegen die offiziellen "
      "Schematron-Artefakte bewiesen, mit 0 Abweichungen. Das vollst&auml;ndige "
      "Regelinventar samt ehrlicher Grenzen steht in <code>COVERAGE.md</code> "
      "im Repository.</p>")
    # Erste Verwendung / first-use section, mirroring the English page: the
    # console script is the PRIMARY taught form. "Repository-Checkout" is the
    # German rendering of the repo's "repository checkout" doc convention (the
    # German product page already uses that word) — checked by
    # test_site_command_truth.py.
    w("<p>Sie k&ouml;nnen jeden Schritt selbst nachvollziehen. Eine "
      "Installation legt das Kommandozeilenwerkzeug <code>einvoice</code> in "
      "Ihren PATH &mdash; " + _MIN_PYTHON_NBSP
      + ", keine Abh&auml;ngigkeiten, bei "
      "der Pr&uuml;fung kein Netz:</p>")
    w("<pre><code>python3 -m pip install verifyhash-einvoice\n"
      "einvoice validate --profile xrechnung invoice.xml</code></pre>")
    w("<p>Alle Befehle unten sind genau dieses Werkzeug. Die beiden "
      "Rechnungsdateien, auf die es gerichtet wird "
      "(<code>%s/broken.xml</code> und <code>%s/fixed.xml</code>), liegen im "
      "<strong>Repository-Checkout</strong> &mdash; das PyPI-Wheel enth&auml;lt "
      "bewusst nur das Paket <code>einvoice</code>, nicht die Beispiele. "
      "Klonen Sie also das Repository, wenn Sie genau diese Pfade nachfahren "
      "wollen, und f&uuml;hren Sie die Befehle aus dessen Verzeichnis "
      "<code>einvoice/</code> aus. Auf eine eigene Rechnung angewandt "
      "funktioniert jeder Befehl unver&auml;ndert direkt nach der "
      "pip-Installation.</p>" % (_h(EX_REL), _h(EX_REL)))
    # Parity with the English page: the pip-install-only reader is told that
    # step 1 prints the invoice in full and can be saved under a name of their
    # own. Same three placements, same scope (step 2 only).
    w("<p>Bis zu einem echten Fehlerbericht m&uuml;ssen Sie daf&uuml;r aber "
      "nichts klonen: Schritt 1 druckt die kaputte Rechnung vollst&auml;ndig "
      "ab &mdash; speichern Sie diesen Block in eine eigene Datei und "
      "f&uuml;hren Sie Schritt 2 gegen Ihren eigenen Dateinamen aus.</p>")

    # ---- Schritt 1: die kaputte Rechnung ----------------------------------
    w('<section class="step">')
    w("<h2>1. Die kaputte Rechnung</h2>")
    w("<p>Ein Lieferant hat diese UBL-Rechnung exportiert, aber zwei "
      "Pflichtangaben fehlen: die <strong>K&auml;uferreferenz</strong> "
      "(<code>BT-10</code>, die <em>Leitweg-ID</em> &mdash; die Routing-Kennung, "
      "die ein deutscher &ouml;ffentlicher Auftraggeber verlangt) und die "
      "Gruppe <strong>SELLER CONTACT</strong> (<code>BG-6</code>, ein "
      "<code>cac:Contact</code> unter der Lieferantenpartei). Alles &Uuml;brige "
      "ist eine byteweise Kopie eines g&uuml;ltigen KoSIT-Testdokuments, sodass "
      "diese zwei Auslassungen der <em>einzige</em> Grund f&uuml;r das "
      "Durchfallen sind. Die vollst&auml;ndige Datei ist "
      "<code>%s/broken.xml</code> aus dem Repository-Checkout:</p>"
      % _h(EX_REL))
    w("<pre>%s</pre>" % _h(broken_xml))
    w("<p><strong>Sie haben nur die pip-Installation zur Hand?</strong> "
      "Markieren Sie den gesamten Block, speichern Sie ihn als eigene Datei "
      "&mdash; der Name ist frei w&auml;hlbar, etwa "
      "<code>broken-invoice.xml</code>, in einem beliebigen Verzeichnis "
      "&mdash; und verwenden Sie diesen Dateinamen &uuml;berall dort, wo "
      "Schritt 2 <code>%s/broken.xml</code> schreibt. Weder Verzeichnis noch "
      "Dateiname sind Teil einer Regel: der Pr&uuml;fer liest das Dokument, "
      "nicht seinen Ablageort &mdash; Sie erhalten denselben Bericht wie in "
      "Schritt 3.</p>" % _h(EX_REL))
    w("</section>")

    # ---- Schritt 2: den Pruefer laufen lassen (das CI-Gate) ---------------
    w('<section class="step">')
    w("<h2>2. Den Pr&uuml;fer laufen lassen (das ist Ihr CI-Gate)</h2>")
    w("<p>Richten Sie das Werkzeug auf die Rechnung (die Pfade sind relativ "
      "zum Verzeichnis <code>einvoice/</code> des Repository-Checkouts). In "
      "einer CI-Pipeline ist das der Befehl, dessen Exit-Code ungleich null "
      "den Build fehlschlagen l&auml;sst:</p>")
    w("<pre>$ einvoice validate --profile xrechnung %s/broken.xml</pre>"
      % _h(EX_REL))
    w("<p>Sie haben den Block aus Schritt 1 stattdessen unter einem eigenen "
      "Namen gespeichert? Dann richten Sie denselben Befehl auf diesen Namen "
      "&mdash; alles nach den Optionen ist nur ein Pfad, und das ist der "
      "vollst&auml;ndige Befehl f&uuml;r eine reine pip-Installation:</p>")
    w("<pre>$ einvoice validate --profile xrechnung broken-invoice.xml</pre>")
    w("<p><code>--profile xrechnung</code> ist hier nicht optional: das "
      "Kommandozeilenwerkzeug arbeitet standardm&auml;&szlig;ig mit "
      "<code>--profile en16931</code> (dem europ&auml;ischen Kernregelsatz), "
      "und unter diesem Profil <em>besteht</em> die Datei &mdash; beide "
      "fehlenden Angaben sind deutsche <code>BR-DE-*</code>-Anforderungen. Der "
      "Befehl endet mit <strong>1</strong> und gibt ein knappes Urteil aus: "
      "<code>FAIL:</code> mit der <em>ersten</em> fatalen Regel-ID, ihrer "
      "Meldung und dem betroffenen Element &mdash; danach zwei Zeilen, die "
      "genau zu dieser Regel f&uuml;hren: <code>how to fix: einvoice --explain "
      "BR-DE-2</code> und die <code>rule page:</code>-URL derselben Regel auf "
      "dieser Website. Beide stammen aus der Regel, die dieser Lauf "
      "tats&auml;chlich getroffen hat; die Seitenzeile erscheint nur f&uuml;r "
      "Regeln, die der mitgelieferte Remediation-Katalog f&uuml;hrt. Die "
      "vollst&auml;ndige Befundliste &mdash; das, was "
      "die CI archivieren will &mdash; liefert JSON:</p>")
    w("<pre>$ einvoice validate --profile xrechnung --format json "
      "%s/broken.xml</pre>" % _h(EX_REL))
    w("<p>Gleicher Exit-Code, alle Befunde in einem Array. Nur "
      "<code>fatal</code>-Befunde machen eine Rechnung ung&uuml;ltig (das "
      "spiegelt die <code>flag</code>-Semantik des offiziellen Schematron); "
      "<code>warning</code>- und <code>information</code>-Befunde sind beratend "
      "und lassen den Build nicht scheitern.</p>")
    # Same retained-module-form sentence as the English page; the report
    # command string itself is byte-identical (test_walkthrough.py check 10).
    w("<p>Die &auml;ltere Modulform "
      "<code>python3 -m einvoice.report %s/broken.xml --format json</code> "
      "wird weiterhin voll unterst&uuml;tzt und leistet dasselbe: Sie ist der "
      "Einstiegspunkt, den das mitgelieferte CI-Gate-Skript "
      "<code>ci/validate-invoices.sh</code> und die GitHub-Action aufrufen, "
      "sie verwendet bereits standardm&auml;&szlig;ig "
      "<code>--profile xrechnung</code> (das Kommandozeilenwerkzeug dagegen "
      "<code>en16931</code>), und ihr JSON legt um dieselben Befunde einen "
      "versionierten Umschlag mit <code>report_version</code>, "
      "<code>schema</code>, <code>profile</code>, <code>fatal_count</code> und "
      "<code>warning_count</code>. Aus diesem Umschlag sind die "
      "Zusammenfassung und die Befundkarten unten gerendert.</p>" % _h(EX_REL))
    w("</section>")

    # ---- Schritt 3: den echten Bericht lesen ------------------------------
    w('<section class="step">')
    w("<h2>3. Den Bericht lesen</h2>")
    w('<p class="summary">Die Engine meldet <code>valid: %s</code> f&uuml;r '
      "<code>%s</code> unter dem Profil <code>%s</code>: insgesamt "
      "<code>%d</code> Befunde, davon <code>%d</code> fatal und "
      "<code>%d</code> Warnung. Jeder Befund nennt die verletzte Regel, die "
      "betroffenen EN-16931-Gesch&auml;ftsbegriffe und einen konkreten "
      "Korrekturhinweis. Die Regel-ID f&uuml;hrt zur ausf&uuml;hrlichen "
      "Referenzseite.</p>"
      % (_h(json.dumps(report.get("valid"))), _h(source), _h(profile),
         violation_count, fatal_count, warning_count))

    # Per-card German provenance, counted off the catalog at generation time
    # (same shape as the landing page's n_kosit_german computation) so the
    # sentence below the cards can never drift from what the cards show.
    n_cards_kosit = 0
    for v in violations:
        rule = v.get("rule", "")
        severity = v.get("severity", "")
        # GERMAN TEXT, FROM THE CATALOG — not from the English report.json.
        # This is the exact pair render_page() renders as <p class="title-de">
        # and <dt>Fix (Deutsch)</dt> on all 297 rule pages; on a German page
        # the same two strings are the primary wording, not an addendum.
        # (einvoice.remediation.resolve_message()/official_message() were the
        # obvious reuse but they resolve `message_de` — the KoSIT assert
        # sentence used by the CLI report — and expose no title_de/fix_de
        # resolver, so the entry keys are read here the way render_page does.)
        entry = catalog.get(rule) or {}
        title_de = entry.get("title_de") or ""
        fix_de = entry.get("fix_de") or ""
        # FALLBACK: a catalog silent on German keeps the engine's English
        # string rather than blanking the card. NOTHING is translated here.
        vtitle = title_de or v.get("title", "")
        hint = fix_de or v.get("fix_hint", "")
        de_source = entry.get("de_source", "") if (title_de or fix_de) else ""
        de_note = _DE_NOTE_WALK.get(de_source, _DE_NOTE_WALK["translation"])
        if de_source == "kosit":
            n_cards_kosit += 1
        terms = v.get("terms") or []
        terms_html = " ".join("<code>%s</code>" % _h(t) for t in terms)
        # Link the rule id back to its per-rule reference page (relative, resolves
        # offline: this page is www/de/walkthrough/index.html, the rule page is
        # www/rules/<id>/index.html). The guard keeps the link from dangling.
        if rule in catalog:
            rule_html = ('<a href="../../rules/%s/index.html"><code>%s</code>'
                         "</a>" % (_h(rule), _h(rule)))
        else:
            rule_html = "<code>%s</code>" % _h(rule)
        w('<div class="finding">')
        w('<p class="fhead">%s <span class="sev">%s</span> %s</p>'
          % (rule_html, _h(severity), terms_html))
        # _ht (not _h): text nodes, and the catalog's German quotes business
        # term names inline — see _ht's docstring.
        w('<h3 lang="de">%s</h3>' % _ht(vtitle))
        w('<p class="hint" lang="de">%s</p>' % _ht(hint))
        w('<p class="prov-de">%s</p>' % _ht(de_note))
        w("</div>")

    # Catalog-wide German provenance, counted here (not hard-coded) so this
    # sentence stays true through any regeneration of remediation_catalog.json.
    # Both counts are restricted to entries that ACTUALLY carry German, so
    # "%d von %d" can never report a subset larger than its superset.
    _de_entries = [e for e in catalog.values()
                   if e.get("title_de") and e.get("fix_de")]
    n_cat_de = len(_de_entries)
    n_cat_kosit = sum(1 for e in _de_entries if e.get("de_source") == "kosit")
    w("<p>Titel und Korrekturhinweis oben stehen auf Deutsch, weil sie aus "
      "dem Regelkatalog stammen (<code>title_de</code> / <code>fix_de</code>) "
      "&mdash; derselben Quelle, aus der die CLI mit <code>--lang de</code> "
      "und die Regel-Referenzseiten sch&ouml;pfen. Bei <code>%d</code> der "
      "<code>%d</code> Befunde oben ist der deutsche Titel der amtliche "
      "KoSIT-Wortlaut; katalogweit gilt das f&uuml;r <code>%d</code> von "
      "<code>%d</code> Regeln, die &uuml;brigen <code>%d</code> tragen eine "
      "als solche gekennzeichnete &Uuml;bersetzung dieses Projekts. Die Zeile "
      "unter jeder Karte sagt, welcher Fall vorliegt. Die beiden "
      "fatalen Befunde (%s) sind der Grund f&uuml;r die Ablehnung. Der "
      "<code>information</code>-Befund ist beratend &mdash; wir lassen ihn "
      "stehen, damit dies eine minimale Zwei-Feld-Korrektur bleibt. F&uuml;r "
      "die vollst&auml;ndige Erl&auml;uterung einer Regel-ID aus einem "
      "Fehlschlag dient <code>einvoice --explain BR-DE-15</code> &mdash; das "
      "liest keine Rechnung und zeigt Anforderung, BT-/BG-Begriffe, "
      "XML-Position, den Ein-Zeilen-Fix und den w&ouml;rtlichen offiziellen "
      "Schematron-Assert (<code>--lang de</code> f&uuml;r den deutschen "
      "Text).</p>"
      % (n_cards_kosit, len(violations), n_cat_kosit, n_cat_de,
         n_cat_de - n_cat_kosit,
         " und ".join("<code>%s</code>" % _h(r) for r in fatal_rules)))
    w("</section>")

    # ---- Schritt 4: die Korrektur -----------------------------------------
    w('<section class="step">')
    w("<h2>4. Die Korrektur anwenden</h2>")
    w("<p>Stellen Sie die zwei fehlenden Elemente wieder her. Das ist der exakte "
      "Diff von <code>broken.xml</code> zur korrigierten <code>fixed.xml</code> "
      "(die Provenienz-Kommentark&ouml;pfe sind weggelassen; die "
      "Rechnungsr&uuml;mpfe unterscheiden sich sonst durch nichts):</p>")
    w("<pre>%s</pre>" % _h(body_diff))
    w("<p>Ein <code>cac:Contact</code> braucht mindestens einen Namen, eine "
      "Telefonnummer und/oder eine E-Mail-Adresse; die K&auml;uferreferenz ist "
      "die Routing-Kennung (Leitweg-ID), die Ihnen Ihr Empf&auml;nger "
      "vorgibt.</p>")
    w("</section>")

    # ---- Schritt 5: sie besteht -------------------------------------------
    w('<section class="step">')
    w("<h2>5. Die korrigierte Rechnung besteht</h2>")
    w("<p>Denselben Befehl noch einmal auf der korrigierten Datei laufen lassen "
      "(<code>%s/fixed.xml</code>, ebenfalls aus dem Repository-Checkout):</p>"
      % _h(EX_REL))
    w("<pre>$ einvoice validate --profile xrechnung --format json "
      "%s/fixed.xml</pre>" % _h(EX_REL))
    w('<p class="pass">Sie endet jetzt mit <strong>0</strong> und meldet '
      "<code>&quot;valid&quot;: true</code>, ohne verbleibenden fatalen "
      "Befund &mdash; der beratende <code>BR-DE-TMP-32</code> steht weiterhin "
      "in der Liste, und genau deshalb h&auml;ngt das Urteil am Schweregrad "
      "und nicht an der Anzahl der Befunde. Beide "
      "<code>BR-DE-*</code>-Fatalbefunde sind weg, und die Rechnung "
      "best&uuml;nde diesen Vorab-Check. (Der Test dieser Seite l&auml;sst die "
      "echte Engine erneut auf <code>fixed.xml</code> laufen und l&auml;sst den "
      "Build scheitern, wenn sie nicht wirklich mit null fatalen Befunden "
      "besteht.)</p>")
    w("<p><strong>Ehrliche Grenze:</strong> Ein gr&uuml;nes Ergebnis "
      "hei&szlig;t &bdquo;keine implementierte <em>fatale</em> Regel hat "
      "ausgel&ouml;st&ldquo; &mdash; beratende Befunde k&ouml;nnen wie oben "
      "weiterhin in der Liste stehen &mdash;, "
      "nicht &bdquo;rechtsverbindlich konform zertifiziert&ldquo;. Das ist ein "
      "schneller Vorab-Check, der die Fehler f&auml;ngt, an denen die meisten "
      "Ersteinreichungen scheitern &mdash; lassen Sie vor dem tats&auml;chlichen "
      "Einreichen trotzdem den offiziellen Validator Ihres Empf&auml;ngers "
      "laufen.</p>")
    w("</section>")

    w('<section class="step">')
    w("<h2>Weiter</h2>")
    w('<p>Alle gepr&uuml;ften Regeln stehen im '
      '<a href="../../rules/index.html">Regel-Index</a>; Installation, '
      "erste Pr&uuml;fung und das CI-Gate-Rezept auf Deutsch stehen im "
      '<a href="../index.html">deutschen Schnellstart</a>.</p>')
    w("</section>")

    w("<footer>")
    w("Der Bericht auf dieser Seite wird aus "
      "<code>examples/01-missing-fields/report.json</code> gerendert &mdash; "
      "echte Engine-Ausgabe, neu erzeugt von <code>gen_examples.py</code> und "
      "drift-gesch&uuml;tzt durch <code>test_examples.py</code> / "
      "<code>test_walkthrough.py</code>. Eigenst&auml;ndig: Diese Seite "
      "&ouml;ffnet offline ohne Netzwerkzugriffe.")
    w("</footer>")
    w("</main>")
    w("</body>")
    w("</html>")
    return "\n".join(p) + "\n"


# ---------------------------------------------------------------------------
# In-browser validator PAGE (T-VHWEB.2) — www/validate/index.html.
#
# The zero-install conversion moment: a visitor drags an XRechnung XML or a
# ZUGFeRD/Factur-X PDF onto the page and the REAL engine (the byte-identical
# bundle under www/validate/engine/, T-VHWEB.1) grades it in their browser via
# Pyodide. Protocol lines this template enforces BY CONSTRUCTION:
#
#   * NOTHING external is fetched on page load. The static HTML carries no
#     <script src=...>, no external <link>, no external resource at all. The
#     ONE external script (the pinned Pyodide loader) is injected dynamically,
#     only after the visitor clicks the load button, with the exact-version
#     URL + SRI sha384 integrity + crossorigin="anonymous" pinned in
#     PYODIDE_JS_URL / PYODIDE_SRI above.
#   * The invoice never leaves the browser: the file is read with FileReader,
#     written into Pyodide's in-memory filesystem, and validated there. No
#     request ever carries its bytes (the only network traffic is downloading
#     the runtime + engine files themselves).
#   * Render only engine output: the findings table is built verbatim from
#     report.build_report()'s JSON (severity / rule / message, plus its own
#     fatal/warning counts, plus the catalog-relayed `title` and `fix_hint`
#     when the report carries them). Nothing is authored client-side — the
#     only strings this page contributes are the column headers and the
#     "Fix:" label; every hint is the committed catalog's own wording.
#   * Honest failure: if the CDN, WebAssembly, or the engine mount fails, the
#     page says so and shows the pip-install fallback — never a fake result.
#
# All JS is inline and assembled with .replace() tokens (no %-formatting, so
# JS percent signs can never collide with Python formatting). Deterministic:
# every input is a module constant or the sorted catalog id list.
# ---------------------------------------------------------------------------

_VALIDATE_JS = r"""
"use strict";
(function () {
  var PYODIDE_JS_URL = "@@PYODIDE_JS_URL@@";
  var PYODIDE_INDEX_URL = "@@PYODIDE_INDEX_URL@@";
  var PYODIDE_SRI = "@@PYODIDE_SRI@@";
  // Rule ids that have a generated reference page under ../rules/<id>/ —
  // emitted from the same catalog the site is generated from, so a finding
  // links out only when the target page really exists.
  var RULE_PAGES = @@RULE_PAGES_JSON@@;
  var RULE_SET = {};
  for (var i = 0; i < RULE_PAGES.length; i++) { RULE_SET[RULE_PAGES[i]] = 1; }

  var loadBtn = document.getElementById("load-btn");
  var statusEl = document.getElementById("status");
  var fallbackEl = document.getElementById("fallback");
  var pickerEl = document.getElementById("picker");
  var dropzoneEl = document.getElementById("dropzone");
  var fileInput = document.getElementById("file-input");
  var profileSel = document.getElementById("profile");
  var resultEl = document.getElementById("result");

  var pyodide = null;
  var validateFn = null;
  var engineVersion = "";
  // EVERY object URL minted for the CURRENTLY rendered result — one per
  // language of the downloadable report, all minted up front by
  // reportDownload(). Held as a list so that ALL of them are revoked before
  // a new result mints new ones; revoking only the currently selected one
  // would park a whole report document in the tab for as long as it stays
  // open, which is the leak this array exists to close.
  var reportUrls = [];

  function setStatus(text, cls) {
    statusEl.textContent = text;
    statusEl.className = "status" + (cls ? " " + cls : "");
  }

  function fail(message) {
    setStatus(message, "err");
    fallbackEl.hidden = false;
    loadBtn.disabled = false;
    loadBtn.hidden = false;
  }

  function bufToHex(buf) {
    var bytes = new Uint8Array(buf);
    var out = "";
    for (var j = 0; j < bytes.length; j++) {
      out += (bytes[j] < 16 ? "0" : "") + bytes[j].toString(16);
    }
    return out;
  }

  function injectPyodideScript() {
    return new Promise(function (resolve, reject) {
      var s = document.createElement("script");
      s.integrity = PYODIDE_SRI;
      s.crossOrigin = "anonymous";
      s.onload = function () { resolve(); };
      s.onerror = function () {
        reject(new Error(@@S_CDN_FAIL_1@@ +
                         @@S_CDN_FAIL_2@@));
      };
      s.src = PYODIDE_JS_URL;
      document.head.appendChild(s);
    });
  }

  async function mountEngine() {
    var resp = await fetch(@@ENGINE_MANIFEST_URL@@);
    if (!resp.ok) {
      throw new Error(@@S_MANIFEST_FAIL@@ +
                      resp.status + ")");
    }
    var manifest = await resp.json();
    engineVersion = String(manifest.version || "");
    var files = manifest.files || [];
    // EVERY manifest entry is mounted, with NO extension filter: the bundle
    // is the traced .py closure plus declared data files (currently
    // remediation_catalog.json, which remediation.default_catalog_path()
    // resolves right here at /engine/einvoice/). Filtering by extension
    // would silently strip the fix hints.
    pyodide.FS.mkdirTree("/engine/einvoice");
    for (var k = 0; k < files.length; k++) {
      var fn = files[k];
      setStatus(@@S_MOUNT_FILE_1@@ + (k + 1) + @@S_MOUNT_FILE_2@@ + files.length +
                @@S_MOUNT_FILE_3@@ + fn + @@S_MOUNT_FILE_4@@);
      var r = await fetch(@@ENGINE_BASE@@ + fn);
      if (!r.ok) {
        throw new Error(@@S_ENGINE_LABEL@@ + fn + @@S_LOAD_FAIL@@ +
                        r.status + ")");
      }
      var buf = await r.arrayBuffer();
      // Verify each module against the manifest's sha256 pin when the
      // browser exposes WebCrypto (secure contexts); a mismatch is a hard
      // stop, never a silent run of drifted code.
      if (window.crypto && window.crypto.subtle && manifest.sha256 &&
          manifest.sha256[fn]) {
        var digest = await window.crypto.subtle.digest("SHA-256", buf);
        if (bufToHex(digest) !== manifest.sha256[fn]) {
          throw new Error(@@S_ENGINE_LABEL@@ + fn +
                          @@S_SHA_MISMATCH@@);
        }
      }
      pyodide.FS.writeFile("/engine/einvoice/" + fn, new Uint8Array(buf));
    }
    // ONE validation run, THREE projections. build_report() is called exactly
    // once; the HTML the visitor downloads is the engine's OWN build_html()
    // projection of that same dict — never a second, JS-side renderer, which
    // is precisely how the CLI and the page would drift apart. The file is
    // not re-read and the engine is not re-run for the download.
    // The German document is a SIBLING projection of the very same _rep:
    // build_html(_rep, "de") is the engine's own catalog resolver, the same
    // one `einvoice validate --format html --lang de` goes through, so every
    // German string in the downloaded file comes from remediation_catalog
    // and the vendored KoSIT Schematron — there is no second translation
    // table and no JS-side string mapping anywhere on this page. The
    // one-argument call below stays exactly as it was and still produces the
    // ENGLISH document (report.build_html's lang= defaults to "en", pinned
    // by test_report_html.py); the English default does not move.
    // The engine echoes the CALLER'S spelling of a path back into every
    // finding position (report.py's contract, pinned by test_report_html.py:
    // a CLI user who typed ``broken.xml`` reads "insertion point
    // broken.xml:28"). So Python is parked in the upload mount ONCE, here,
    // and validateFile() hands it the BARE sanitised filename — the report a
    // visitor forwards to their accountant then cites "Rechnung.xml:28"
    // rather than "/work/Rechnung.xml:28", a Pyodide-internal mount point
    // that exists on no machine on earth. One string, produced once by the
    // engine; the returned HTML is never post-processed on the JS side.
    pyodide.runPython(
      'import sys, json, os\n' +
      'sys.path.insert(0, "/engine")\n' +
      'os.makedirs("/work", exist_ok=True)\n' +
      'os.chdir("/work")\n' +
      'from einvoice import report as _einvoice_report\n' +
      'def _browser_validate(path, profile):\n' +
      '    _rep = _einvoice_report.build_report(path, profile=profile)\n' +
      '    return json.dumps({"report": _rep,\n' +
      '                       "html": _einvoice_report.build_html(_rep),\n' +
      '                       "html_de": ' +
      '_einvoice_report.build_html(_rep, "de")})\n');
    validateFn = pyodide.globals.get("_browser_validate");
  }

  async function loadValidator() {
    loadBtn.disabled = true;
    fallbackEl.hidden = true;
    try {
      setStatus(@@S_ST_FETCH_1@@ +
                @@S_ST_FETCH_2@@);
      await injectPyodideScript();
      setStatus(@@S_ST_START_1@@ +
                @@S_ST_START_2@@);
      pyodide = await loadPyodide({ indexURL: PYODIDE_INDEX_URL });
      setStatus(@@S_ST_MOUNT@@);
      await mountEngine();
      loadBtn.hidden = true;
      pickerEl.hidden = false;
      fileInput.disabled = false;
      setStatus(@@S_READY_1@@ + engineVersion + @@S_READY_2@@ +
                @@S_READY_3@@ +
                @@S_READY_4@@, "ok");
    } catch (e) {
      fail(@@S_FAIL_1@@ + (e && e.message ? e.message :
           String(e)) + @@S_FAIL_2@@ +
           @@S_FAIL_3@@ +
           @@S_FAIL_4@@);
    }
  }

  function severityCell(sev) {
    var td = document.createElement("td");
    var span = document.createElement("span");
    span.className = "sev";
    span.textContent = sev;
    td.appendChild(span);
    return td;
  }

  // A catalog-relayed string is usable only when it really is a non-empty
  // string. The enrichment keys (title / fix_hint / location / terms) are
  // null whenever the remediation catalog is unreachable or has no entry for
  // the rule, so every use goes through this guard and the page renders
  // exactly as it did before the catalog shipped.
  function catalogText(value) {
    if (typeof value !== "string") { return ""; }
    var s = value.trim();
    return s === "" ? "" : value;
  }

  // A line number is usable only when it really is a 1-based integer. The
  // SAME bool/int >= 1 check report.py:_position_suffix applies, restated in
  // JS terms: `source_line` is frequently ABSENT from the record entirely
  // (undefined), may be null, and a hand-edited or third-party report could
  // carry `true`, `0` or "28". Every one of those degrades to "no position".
  // No placeholder, no :0, no :1 fallback — an invented line number sends the
  // reader to an innocent element and quietly discredits the tool.
  function usableLine(value) {
    return typeof value === "number" && isFinite(value) &&
           Math.floor(value) === value && value >= 1;
  }

  // The finding's position, in the TWO deliberately distinct vocabularies the
  // CLI's human surfaces already use (report.py:_position_suffix and
  // report.py:_insertion_point_suffix) — not a third phrasing invented here,
  // and never one shape doing both jobs:
  //
  //   source_line          -> "at line 28"                  the error IS here
  //   insertion_point_line -> "(insertion point line 28)"   the missing thing
  //                                                          GOES here
  //
  // The bare "line N" forms are the ones those helpers degrade to when there
  // is no usable source path, and that is what this on-page table wants: the
  // filename is already stated ONCE, in the result heading above the table
  // (renderReport is handed file.name), so repeating it on every row would be
  // noise, not an address. (The DOWNLOADED report is the engine's own
  // build_html() projection and does carry the name — mountEngine parks
  // Python in /work so the engine is handed the visitor's own filename, not
  // the mount path.)
  //
  // PRECEDENCE mirrors the CLI call sites' `_position_suffix(...) or
  // _insertion_point_suffix(...)`: a proven error site always wins over a
  // guessed-at destination if a record somehow carries both.
  function positionNode(v) {
    var el = document.createElement("div");
    el.className = "pos";
    if (usableLine(v.source_line)) {
      el.textContent = @@S_AT_LINE@@ + v.source_line;
      return el;
    }
    if (usableLine(v.insertion_point_line)) {
      el.className = "pos ins";
      el.textContent = @@S_INS_LINE@@ + v.insertion_point_line +
                       ")";
      return el;
    }
    return null;
  }

  // Wrap the engine's OWN build_html() projection of this very report in a
  // Blob and hand it to the visitor as a file they can keep, forward to the
  // accountant who owns the Leitweg-ID, or attach to an ERP ticket. The blob:
  // URL is same-document and local; nothing is uploaded and no request is
  // made. Returns null when there is no HTML to offer.
  // Both language documents are minted up front, from the two projections
  // the single validation run already returned, and the <select> only swaps
  // the anchor between two blobs that already exist: changing the language
  // re-runs nothing, re-reads nothing and fetches nothing.
  function mintReportUrl(html) {
    var url = URL.createObjectURL(new Blob([html], { type: "text/html" }));
    reportUrls.push(url);
    return url;
  }

  function reportDownload(html, htmlDe, safeName) {
    if (typeof html !== "string" || html === "") { return null; }
    var base = String(safeName || "invoice").replace(/\.[A-Za-z0-9]+$/, "");
    if (!base) { base = "invoice"; }
    revokeReportUrl();
    var docs = [{
      lang: "en",
      label: "English",
      name: base + "-einvoice-report.html",
      url: mintReportUrl(html)
    }];
    if (typeof htmlDe === "string" && htmlDe !== "") {
      docs.push({
        lang: "de",
        label: "Deutsch",
        name: base + "-einvoice-report.de.html",
        url: mintReportUrl(htmlDe)
      });
    }
    var p = document.createElement("p");
    var a = document.createElement("a");
    function showDoc(doc) {
      a.href = doc.url;
      a.download = doc.name;
      a.textContent = @@S_DOWNLOAD@@ + a.download + ")";
    }
    // English is the default and stays the default: docs[0] is always the
    // one-argument build_html(_rep) projection.
    showDoc(docs[0]);
    if (docs.length > 1) {
      var lbl = document.createElement("label");
      lbl.htmlFor = "report-lang";
      // Names the REPORT, not the page: this control translates the
      // downloaded document only; it never changes the language of the
      // page around it (in either language edition of this page).
      lbl.textContent = @@S_REPORT_LANG_LABEL@@;
      var sel = document.createElement("select");
      sel.id = "report-lang";
      for (var i = 0; i < docs.length; i++) {
        var o = document.createElement("option");
        o.value = docs[i].lang;
        o.textContent = docs[i].label;
        if (i === 0) { o.selected = true; }
        sel.appendChild(o);
      }
      sel.addEventListener("change", function () {
        for (var j = 0; j < docs.length; j++) {
          if (docs[j].lang === sel.value) { showDoc(docs[j]); return; }
        }
      });
      p.appendChild(lbl);
      p.appendChild(sel);
      p.appendChild(document.createTextNode(" "));
    }
    p.appendChild(a);
    p.appendChild(document.createTextNode(
      @@S_DL_NOTE_1@@ +
      @@S_DL_NOTE_2@@));
    return p;
  }

  function revokeReportUrl() {
    while (reportUrls.length) { URL.revokeObjectURL(reportUrls.pop()); }
  }

  function ruleCell(ruleId, title) {
    var td = document.createElement("td");
    var code = document.createElement("code");
    code.textContent = ruleId;
    if (RULE_SET[ruleId]) {
      var a = document.createElement("a");
      a.href = @@RULES_BASE@@ + encodeURIComponent(ruleId) + "/";
      a.appendChild(code);
      td.appendChild(a);
    } else {
      td.appendChild(code);
    }
    // Plain-language label for the id, verbatim from the catalog entry.
    var label = catalogText(title);
    if (label) {
      var t = document.createElement("div");
      t.textContent = label;
      td.appendChild(t);
    }
    return td;
  }

  function renderReport(report, displayName, html, htmlDe, safeName) {
    resultEl.textContent = "";
    // The previous result (and its download link) has just left the DOM, so
    // ALL of its object URLs — one per offered language — are revoked here,
    // before any new one is created, and on EVERY path including the
    // not-well-formed early return below.
    revokeReportUrl();
    var h = document.createElement("h2");
    h.textContent = @@S_FINDINGS_FOR@@ + displayName;
    resultEl.appendChild(h);

    var summary = document.createElement("p");
    summary.className = "verdict " + (report.valid ? "pass" : "failv");
    if (report.error) {
      summary.textContent = @@S_NOT_VALIDATED_1@@ + report.error + @@S_NOT_VALIDATED_2@@ +
        (report.message || "");
      resultEl.appendChild(summary);
      return;
    }
    summary.textContent = (report.valid
      ? @@S_VERDICT_PASS@@
      : @@S_VERDICT_FAIL@@) +
      report.violation_count + @@S_N_FINDINGS@@ + report.fatal_count +
      @@S_N_FATAL@@ + report.warning_count + @@S_N_WARNING@@ +
      report.profile + ".";
    resultEl.appendChild(summary);

    // Offered on BOTH outcomes: a green report is exactly the artifact an
    // evaluator forwards. Deliberately NOT offered above, on the
    // report.error early return — there is no conformance verdict to keep.
    var dl = reportDownload(html, htmlDe, safeName);
    if (dl) { resultEl.appendChild(dl); }

    var v = report.violations || [];
    if (v.length === 0) { return; }
    var wrap = document.createElement("div");
    wrap.className = "cmp-scroll";
    var table = document.createElement("table");
    table.className = "cmp";
    var thead = document.createElement("thead");
    var hr = document.createElement("tr");
    [@@S_TH_SEVERITY@@, @@S_TH_RULE@@, @@S_TH_MESSAGE@@].forEach(function (label) {
      var th = document.createElement("th");
      th.scope = "col";
      th.textContent = label;
      hr.appendChild(th);
    });
    thead.appendChild(hr);
    table.appendChild(thead);
    var tbody = document.createElement("tbody");
    for (var m = 0; m < v.length; m++) {
      var tr = document.createElement("tr");
      tr.appendChild(severityCell(v[m].severity));
      tr.appendChild(ruleCell(v[m].rule, v[m].title));
      var msg = document.createElement("td");
      var msgText = document.createElement("div");
      msgText.textContent = v[m].message;
      msg.appendChild(msgText);
      // Position, when (and only when) the record carries a usable one. A
      // finding with neither line appends NOTHING and its row is
      // byte-for-byte what it was before this shipped.
      var pos = positionNode(v[m]);
      if (pos) { msg.appendChild(pos); }
      // The catalog's own one-line fix guidance, relayed VERBATIM (no
      // wording is authored here). Absent/null -> nothing is added and the
      // row is byte-for-byte what it was before.
      var hint = catalogText(v[m].fix_hint);
      if (hint) {
        var fix = document.createElement("p");
        fix.className = "assert";
        var lbl = document.createElement("strong");
        lbl.textContent = @@S_FIX_LABEL@@;
        fix.appendChild(lbl);
        fix.appendChild(document.createTextNode(hint));
        msg.appendChild(fix);
      }
      tr.appendChild(msg);
      tbody.appendChild(tr);
    }
    table.appendChild(tbody);
    wrap.appendChild(table);
    resultEl.appendChild(wrap);
  }

  async function validateFile(file) {
    if (!validateFn || !file) { return; }
    setStatus(@@S_VALIDATING_1@@ + file.name + @@S_VALIDATING_2@@);
    try {
      var buf = await file.arrayBuffer();
      var safe = (file.name || "invoice").replace(/[^A-Za-z0-9._-]/g, "_");
      if (!safe) { safe = "invoice"; }
      pyodide.FS.mkdirTree("/work");
      pyodide.FS.writeFile("/work/" + safe, new Uint8Array(buf));
      // ONE engine call; the payload carries the report dict AND the
      // engine's own HTML projections of it, English and German (see
      // mountEngine). The argument is the BARE name, not "/work/" + safe:
      // mountEngine() already chdir'd Python into the mount, and the engine
      // quotes whatever spelling it was given into each finding's position —
      // so BOTH documents cite "Rechnung.xml:28", produced once, by the
      // engine.
      var payload = JSON.parse(validateFn(safe, profileSel.value));
      renderReport(payload.report, file.name || safe, payload.html,
                   payload.html_de, safe);
      setStatus(@@S_DONE@@, "ok");
    } catch (e) {
      setStatus(@@S_ERRORED@@ + (e && e.message ? e.message :
                String(e)), "err");
    }
  }

  loadBtn.addEventListener("click", loadValidator);
  fileInput.addEventListener("change", function () {
    if (fileInput.files && fileInput.files[0]) {
      validateFile(fileInput.files[0]);
    }
  });
  dropzoneEl.addEventListener("dragover", function (ev) {
    ev.preventDefault();
    if (!fileInput.disabled) { dropzoneEl.classList.add("drag"); }
  });
  dropzoneEl.addEventListener("dragleave", function () {
    dropzoneEl.classList.remove("drag");
  });
  dropzoneEl.addEventListener("drop", function (ev) {
    ev.preventDefault();
    dropzoneEl.classList.remove("drag");
    if (fileInput.disabled) { return; }
    if (ev.dataTransfer && ev.dataTransfer.files &&
        ev.dataTransfer.files[0]) {
      validateFile(ev.dataTransfer.files[0]);
    }
  });
})();
""".strip()


# ---------------------------------------------------------------------------
# LANGUAGE STRING TABLES for the in-browser validator (T-VHDEV.1).
#
# The validator page ships in TWO language editions from ONE renderer:
#   www/validate/index.html        (lang="en")
#   www/de/validate/index.html     (lang="de")
# and they share EVERYTHING that is not words: the same _VALIDATE_JS blob, the
# SINGLE engine bundle under www/validate/engine/, and the SINGLE per-rule page
# tree under www/rules/. Nothing is duplicated on disk — the German edition
# reaches both through the relative bases below, which is the only reason a
# second copy is not needed.
#
# _VALIDATE_JS_STRINGS holds every user-visible literal that used to sit inside
# the script blob, plus the three path bases the blob resolves against. Each key
# is substituted for its ``@@KEY@@`` placeholder as a JSON-encoded *string
# literal*, so the emitted JavaScript is byte-for-byte what a hand-written
# literal would have been. The English column is therefore, deliberately, the
# exact wording that shipped before this table existed: this is a translation
# task, not a rewrite of the English surface.
#
# Interpolated messages are split into fragments (…_1, …_2, …) at the points
# where the script concatenates a runtime value. German word order is preserved
# by choosing where each fragment ends, e.g.
#   "Engine-Datei " + 3 + " / " + 24 + " wird eingebunden (" + "report.py" + ")…"
_VALIDATE_JS_STRINGS = {
    "en": {
        # Path bases. English page: engine/ and ../rules/ are siblings.
        "ENGINE_BASE": "engine/",
        "ENGINE_MANIFEST_URL": "engine/manifest.json",
        "RULES_BASE": "../rules/",
        # Display label for the bundle directory inside error messages. Kept
        # short and identical in both editions: it names the bundle the way the
        # reader sees it in the docs, not the relative URL the fetch used.
        "S_ENGINE_LABEL": "engine/",
        "S_CDN_FAIL_1": "could not fetch the Pyodide runtime from the CDN ",
        "S_CDN_FAIL_2": "(offline, blocked, or an integrity mismatch)",
        "S_MANIFEST_FAIL": "engine/manifest.json failed to load (HTTP ",
        "S_MOUNT_FILE_1": "Mounting engine file ",
        "S_MOUNT_FILE_2": " / ",
        "S_MOUNT_FILE_3": " (",
        "S_MOUNT_FILE_4": ")…",
        "S_LOAD_FAIL": " failed to load (HTTP ",
        "S_SHA_MISMATCH": " does not match its manifest sha256 pin",
        "S_ST_FETCH_1": "Fetching the Pyodide runtime from jsDelivr ",
        "S_ST_FETCH_2": "(exact pinned version, integrity-checked)…",
        "S_ST_START_1": "Starting the Python runtime (WebAssembly)… this is ",
        "S_ST_START_2": "the slow part on a first visit.",
        "S_ST_MOUNT": "Mounting the engine modules…",
        "S_READY_1": "Validator ready (engine ",
        "S_READY_2": ", running ",
        "S_READY_3": "locally in your browser). Drop an invoice below — it ",
        "S_READY_4": "will not be uploaded anywhere.",
        "S_FAIL_1": "The validator could not load: ",
        "S_FAIL_2": " Your invoice was NOT read or sent anywhere. You ",
        "S_FAIL_3": "can run the identical engine locally instead — see the ",
        "S_FAIL_4": "command below.",
        "S_AT_LINE": "at line ",
        "S_INS_LINE": "(insertion point line ",
        "S_DOWNLOAD": "Download this report (",
        "S_REPORT_LANG_LABEL": "Language of the downloaded report: ",
        "S_DL_NOTE_1": (" — one self-contained HTML file, generated here "
                        "in your browser. "),
        "S_DL_NOTE_2": "Your invoice is not uploaded.",
        "S_FINDINGS_FOR": "Findings for ",
        "S_NOT_VALIDATED_1": "Not validated (",
        "S_NOT_VALIDATED_2": "): ",
        "S_VERDICT_PASS": "PASS — no fatal rule fired. ",
        "S_VERDICT_FAIL": "FAIL — at least one fatal rule fired. ",
        "S_N_FINDINGS": " finding(s): ",
        "S_N_FATAL": " fatal, ",
        "S_N_WARNING": " warning, profile ",
        "S_TH_SEVERITY": "Severity",
        "S_TH_RULE": "Rule",
        "S_TH_MESSAGE": "Message",
        "S_FIX_LABEL": "Fix: ",
        "S_VALIDATING_1": "Validating ",
        "S_VALIDATING_2": " locally…",
        "S_DONE": "Done — validated locally; nothing was uploaded.",
        "S_ERRORED": "Validation errored: ",
    },
    "de": {
        # German page lives one level deeper (www/de/validate/), so it reaches
        # the ONE engine bundle and the ONE rule-page tree by walking back up.
        # No second copy of either exists, or may ever exist, on disk.
        "ENGINE_BASE": "../../validate/engine/",
        "ENGINE_MANIFEST_URL": "../../validate/engine/manifest.json",
        "RULES_BASE": "../../rules/",
        "S_ENGINE_LABEL": "engine/",
        "S_CDN_FAIL_1": ("Die Pyodide-Laufzeitumgebung konnte nicht vom CDN "
                         "geladen werden "),
        "S_CDN_FAIL_2": ("(offline, blockiert oder Integritätsprüfung "
                         "fehlgeschlagen)"),
        "S_MANIFEST_FAIL": ("engine/manifest.json konnte nicht geladen werden "
                            "(HTTP "),
        "S_MOUNT_FILE_1": "Engine-Datei ",
        "S_MOUNT_FILE_2": " / ",
        "S_MOUNT_FILE_3": " wird eingebunden (",
        "S_MOUNT_FILE_4": ")…",
        "S_LOAD_FAIL": " konnte nicht geladen werden (HTTP ",
        "S_SHA_MISMATCH": (" stimmt nicht mit dem sha256-Pin im Manifest "
                           "überein"),
        "S_ST_FETCH_1": ("Die Pyodide-Laufzeitumgebung wird von jsDelivr "
                         "geladen "),
        "S_ST_FETCH_2": ("(exakt gepinnte Version, Integrität geprüft)"
                         "…"),
        "S_ST_START_1": ("Die Python-Laufzeit (WebAssembly) startet… das "
                         "ist "),
        "S_ST_START_2": "beim ersten Besuch der langsame Teil.",
        "S_ST_MOUNT": "Die Engine-Module werden eingebunden…",
        "S_READY_1": "Validator bereit (Engine ",
        "S_READY_2": ", läuft ",
        "S_READY_3": ("lokal in Ihrem Browser). Legen Sie unten eine Rechnung "
                      "ab — sie "),
        "S_READY_4": "wird nirgendwohin hochgeladen.",
        "S_FAIL_1": "Der Validator konnte nicht geladen werden: ",
        "S_FAIL_2": (" Ihre Rechnung wurde NICHT gelesen und nirgendwohin "
                     "gesendet. Sie "),
        "S_FAIL_3": ("können dieselbe Engine stattdessen lokal ausführen "
                     "— siehe den "),
        "S_FAIL_4": "Befehl unten.",
        "S_AT_LINE": "in Zeile ",
        "S_INS_LINE": "(Einfügepunkt Zeile ",
        "S_DOWNLOAD": "Diesen Bericht herunterladen (",
        "S_REPORT_LANG_LABEL": "Sprache des heruntergeladenen Berichts: ",
        "S_DL_NOTE_1": (" — eine einzige, in sich geschlossene HTML-Datei, "
                        "hier in Ihrem Browser erzeugt. "),
        "S_DL_NOTE_2": "Ihre Rechnung wird nicht hochgeladen.",
        "S_FINDINGS_FOR": "Befunde für ",
        "S_NOT_VALIDATED_1": "Nicht validiert (",
        "S_NOT_VALIDATED_2": "): ",
        "S_VERDICT_PASS": "BESTANDEN — keine fatale Regel ausgelöst. ",
        "S_VERDICT_FAIL": ("DURCHGEFALLEN — mindestens eine fatale Regel "
                           "ausgelöst. "),
        "S_N_FINDINGS": " Befund(e): ",
        "S_N_FATAL": " fatal, ",
        "S_N_WARNING": " Warnung, Profil ",
        "S_TH_SEVERITY": "Schweregrad",
        "S_TH_RULE": "Regel",
        "S_TH_MESSAGE": "Meldung",
        "S_FIX_LABEL": "Behebung: ",
        "S_VALIDATING_1": "Validierung von ",
        "S_VALIDATING_2": " läuft lokal…",
        "S_DONE": "Fertig — lokal validiert; nichts wurde hochgeladen.",
        "S_ERRORED": "Validierung fehlgeschlagen: ",
    },
}


# The page chrome around the script blob, per language. Same discipline as
# above: the English column is the wording that already shipped, character for
# character, and the German column is a TRANSLATION of it — never a new or a
# stronger claim. Both editions keep the honest "the first start can take about
# a minute" warning and phrase "the invoice is never uploaded" with identical
# force, because the request log supports exactly that and nothing more.
#
# Relative hrefs differ between the two editions only because the German page
# sits one directory deeper: it links to the German landing (../index.html) and
# the German walkthrough (../walkthrough/index.html), and reaches the
# English-only rule index, comparison and licensing pages through ../../ — each
# of those three links says, in the German prose, that the target is English.
_VALIDATE_TEXT = {
    "en": {
        "url": _url_validate,
        "title": ("Validate an XRechnung / ZUGFeRD invoice in your browser — "
                  "no install, no upload — einvoice"),
        "description": ("Drag an XRechnung XML (UBL or UN/CEFACT CII) or a "
                        "ZUGFeRD/Factur-X PDF onto "
                        "this page and the real %d-rule EN 16931 engine grades it "
                        "in your browser via Pyodide (WebAssembly). Nothing is "
                        "installed and the invoice is never uploaded — validation "
                        "runs locally after a one-time ~%d MB runtime download."),
        "ld_name": "einvoice in-browser XRechnung / EN 16931 validator",
        "ld_os": ("Any browser with WebAssembly; the invoice is "
                  "processed locally and never uploaded"),
        "crumb": ('<p class="crumb"><a href="../index.html">einvoice</a> / '
                  "Browser validator</p>"),
        "h1": "<h1>Validate an invoice in your browser</h1>",
        "lead": ('<p class="lead">Drop an <strong>XRechnung</strong> XML &mdash; UBL or '
                 "UN/CEFACT&nbsp;CII, both official syntaxes &mdash; or a "
                 "<strong>ZUGFeRD&nbsp;/&nbsp;Factur-X</strong> PDF here and the same "
                 '<strong><span data-claim="rule-count">%d</span>-rule</strong> '
                 "EN&nbsp;16931 engine that powers the CLI grades it — no account, no "
                 "install. The engine runs <em>inside your browser</em> (CPython on "
                 "WebAssembly via Pyodide), so the invoice itself is never uploaded: "
                 "after the one-time runtime download, validation makes no network "
                 "request that carries your file.</p>"),
        "h2_step1": "<h2>Step 1 — load the validator</h2>",
        "step1_para": ("<p>Nothing is fetched until you click. The button downloads the "
                       "pinned Pyodide runtime from the jsDelivr CDN (exact version "
                       "<code>%s</code>, subresource-integrity checked) plus the engine "
                       "modules from this site — about %d&nbsp;MB uncompressed, less on the "
                       "wire. On a slow connection the first start can take a minute; "
                       "afterwards your browser cache makes it quick.</p>"),
        "load_btn": ('<p><button id="load-btn" type="button" class="load">'
                     "Load validator (~%d&nbsp;MB)</button></p>"),
        "fallback_para": ("<p>No browser run today? The identical engine is a pip install away "
                          "(" + _MIN_PYTHON_NBSP + ", zero dependencies):</p>"),
        "h2_step2": "<h2>Step 2 — pick an invoice</h2>",
        "dropzone": ('<label class="dropzone" id="dropzone" for="file-input">'
                     "Drag &amp; drop an invoice here, or click to choose a file "
                     "(<code>.xml</code> XRechnung in UBL <em>or</em> CII, or a "
                     "ZUGFeRD/Factur-X <code>.pdf</code>)</label>"),
        "picker_controls": ('<p><input type="file" id="file-input" '
                            'accept=".xml,.pdf,application/xml,text/xml,application/pdf" disabled> '
                            '<label for="profile">Profile:</label> '
                            '<select id="profile">'
                            '<option value="xrechnung" selected>xrechnung (EN 16931 + German '
                            "CIUS)</option>"
                            '<option value="en16931">en16931 (core only)</option>'
                            "</select></p>"),
        "h2_limits": "<h2>What you get, and honest limits</h2>",
        "limits_p1": ("<p>The output is the engine&rsquo;s own conformance report: a "
                      "pass/fail verdict (fail means a <em>fatal</em> rule fired), the fatal "
                      "and warning counts, and one row per finding with its severity, rule "
                      "id and message. Where the bundled remediation catalog has an entry "
                      "for the rule, the row also carries that entry&rsquo;s plain-language "
                      "title and its one-line <em>Fix</em> hint &mdash; the same wording the "
                      "CLI&rsquo;s <code>--json</code> report and the rule pages use, "
                      "relayed verbatim, never rephrased in the browser. Every rule id that "
                      "has a reference page links to it &mdash; the same pages under "
                      "<a href=\"../rules/index.html\">the rule index</a>, with the official "
                      "Schematron assert, the BT/BG terms and a concrete fix in English and "
                      "German.</p>"),
        "limits_p2": ("<p>Where the engine could place a finding in the file, the row also "
                      "carries a line number &mdash; in one of two deliberately different "
                      "shapes, because they mean different things. "
                      "<code>at line 28</code> means the offending element <em>is</em> on "
                      "line&nbsp;28. <code>(insertion point line 28)</code> means the "
                      "opposite: nothing on line&nbsp;28 is wrong, that is simply where the "
                      "<em>missing</em> element would go &mdash; the wording matches the "
                      "CLI&rsquo;s text report exactly. Findings the engine cannot place "
                      "honestly carry no line at all rather than a guessed one; the "
                      "<code>0</code>-th line and a &ldquo;:1&rdquo; fallback are both "
                      "worse than silence.</p>"),
        "limits_p3": ("<p>Every result &mdash; pass or fail &mdash; also offers a "
                      "<strong>Download this report</strong> link. That file is the same "
                      "single self-contained HTML document <code>einvoice validate "
                      "--format html</code> writes on the command line: no script, no "
                      "external stylesheet, no web font, nothing to fetch, so it opens the "
                      "same way in five years or behind a corporate proxy. It is built by "
                      "the engine <em>in this tab</em> from the validation you just ran and "
                      "handed to you as a local <code>blob:</code> file &mdash; your invoice "
                      "is still not uploaded, and neither is the report. Forward it to "
                      "whoever owns the Leitweg-ID, or attach it to the ERP ticket.</p>"),
        "limits_p4": ("<p>Next to that link, a <strong>Language of the downloaded "
                      "report</strong> selector switches that one file between English "
                      "(the default) and German &mdash; both are built by the engine from "
                      "the same single validation run, so switching re-validates nothing "
                      "and uploads nothing. Stated exactly: the German file carries German "
                      "rule titles and German <code>Behebung</code> fix hints on all "
                      "297&nbsp;catalogued rules, plus the official KoSIT German "
                      "<code>&lt;sch:assert&gt;</code> wording on the 50 rules that publish "
                      "one; an EN&nbsp;16931 core rule with no official German keeps its "
                      "English message, which the engine itself marks <code>[en]</code> and "
                      "explains in a note rather than machine-translating. The page you are "
                      "reading stays in English either way.</p>"),
        "limits_p5": ("<p>Same limits as the CLI, stated plainly: no XSD structural "
                      "validation; UBL <code>Invoice</code> and UBL 2.1 <code>CreditNote</code> "
                      "are both validated through the same EN 16931 engine, and so is "
                      "UN/CEFACT&nbsp;CII &mdash; both as a plain <code>.xml</code> file "
                      "whose root element is <code>CrossIndustryInvoice</code> "
                      "(XRechnung&rsquo;s second official syntax, and what ZUGFeRD and "
                      "Factur-X carry) and as the XML embedded in a ZUGFeRD/Factur-X "
                      "<code>.pdf</code>, which the page extracts for you before grading. "
                      "Any other root element is still refused up front with the structural "
                      "<code>S-ROOT</code> fatal rather than half-graded. Every "
                      "fireable official <code>BR-CL-*</code> code-list check is now "
                      "implemented in both syntaxes. A green result means &ldquo;no implemented fatal rule "
                      "fired&rdquo;, not &ldquo;certified legally conformant&rdquo;. "
                      "Browser-specific: the ~%d&nbsp;MB runtime is real — on a metered or "
                      "very slow connection the terminal route below is the better tool. "
                      "Encrypted or exotic PDF containers the zero-dependency extractor "
                      "cannot open are reported honestly as "
                      "<code>unsupported-container</code>, never silently passed.</p>"),
        "h2_terminal": "<h2>Prefer the terminal?</h2>",
        # The version is INTERPOLATED from the imported _ENGINE_VERSION (see
        # the write site below), never hand-typed: this paragraph is the
        # sentence that tells a no-install evaluator the browser result can be
        # trusted, so every factual half of it has to be re-derived on each
        # render. It deliberately claims the mechanism (same source tree,
        # byte-for-byte copy, sha256 pin the loader enforces) and deliberately
        # does NOT claim identity with the PyPI release — the site and PyPI are
        # published on separate schedules, so that identity is false whenever
        # the tree is ahead of the last publish.
        "terminal_p1": ("<p>The browser page and the package run the <em>same</em> engine "
                        "modules: the copies under <code>engine/</code> are generated from "
                        "the same source tree as the package, copied byte for byte by "
                        "<code>gen_site.py</code>, and every one of them is pinned by sha256 "
                        "in the committed <code>engine/manifest.json</code>. Your browser "
                        "re-hashes each module against that pin before running it and hard-"
                        "stops on a mismatch, so what executes here is what the manifest "
                        "names. What that does <em>not</em> promise is that this page and "
                        "PyPI sit at the same release: the site and the package are "
                        "published on separate schedules, so the browser build can be "
                        "<em>ahead</em> of what <code>pip install</code> gives you. The build "
                        "served here is <strong>%s</strong> — the loader repeats the same "
                        "number in its &ldquo;Validator ready (engine &hellip;)&rdquo; status "
                        "line once it is up. Compare it against <code>einvoice --version</code> "
                        "after installing; if the two differ, upgrade before you treat a "
                        "terminal result and a browser result as the same run. Locally that "
                        "is:</p>"),
        "terminal_p2": ("<p>Start with the <a href=\"../walkthrough/index.html\">5-minute "
                        "worked walkthrough</a>, or read the honest "
                        "<a href=\"../compare/index.html\">comparison with the official KoSIT "
                        "validator and Mustangproject</a>.</p>"),
        "footer": ("Free and open source (Apache-2.0); see "
                   '<a href="../licensing/index.html">licensing</a>. '
                   "Generated by <code>gen_site.py</code>. This page itself loads with no "
                   "network requests; clicking &ldquo;Load validator&rdquo; downloads the "
                   "pinned Pyodide runtime (<code>%s</code>, MPL-2.0, not vendored) from "
                   "jsDelivr and the engine modules from this site — your invoice is "
                   "never uploaded."),
    },
    "de": {
        "url": _url_de_validate,
        # <title> / <meta description> / JSON-LD are TEXT nodes and attribute
        # values that go through _h(), so they carry literal Unicode here —
        # never HTML entities, which _h() would escape into visible mojibake.
        "title": ("XRechnung oder ZUGFeRD im Browser prüfen — ohne "
                  "Installation, ohne Upload — einvoice"),
        "description": ("Ziehen Sie eine XRechnung-XML (UBL oder UN/CEFACT CII) "
                        "oder ein ZUGFeRD/Factur-X-PDF auf diese Seite: die "
                        "echte EN-16931-Engine mit %d Regeln bewertet sie per "
                        "Pyodide (WebAssembly) direkt in Ihrem Browser. Nichts "
                        "wird installiert, und die Rechnung wird nie "
                        "hochgeladen — die Prüfung läuft lokal, "
                        "nach einem einmaligen Download der Laufzeitumgebung "
                        "von rund %d MB."),
        "ld_name": ("einvoice — XRechnung-/EN-16931-Prüfung im "
                    "Browser"),
        "ld_os": ("Jeder Browser mit WebAssembly; die Rechnung wird lokal "
                  "verarbeitet und nie hochgeladen"),
        "crumb": ('<p class="crumb"><a href="../index.html">einvoice</a> / '
                  "Im Browser pr&uuml;fen</p>"),
        "h1": "<h1>Rechnung im Browser pr&uuml;fen</h1>",
        "lead": ('<p class="lead">Legen Sie hier eine '
                 "<strong>XRechnung</strong>-XML ab &mdash; UBL oder "
                 "UN/CEFACT&nbsp;CII, beide offiziellen Syntaxen &mdash; oder "
                 "ein <strong>ZUGFeRD&nbsp;/&nbsp;Factur-X</strong>-PDF: "
                 "dieselbe EN&nbsp;16931-Engine, die auch die Kommandozeile "
                 "antreibt, bewertet sie mit ihren "
                 '<strong><span data-claim="rule-count">%d</span>&nbsp;Regeln'
                 "</strong> &mdash; ohne Konto, ohne Installation. Die Engine "
                 "l&auml;uft "
                 "<em>in Ihrem Browser</em> (CPython auf WebAssembly via "
                 "Pyodide), die Rechnung selbst wird also nie hochgeladen: "
                 "nach dem einmaligen Laden der Laufzeitumgebung stellt die "
                 "Pr&uuml;fung keine Netzwerkanfrage mehr, die Ihre Datei "
                 "&uuml;bertr&auml;gt.</p>"),
        "h2_step1": "<h2>Schritt 1 &mdash; Validator laden</h2>",
        "step1_para": ("<p>Bis zu Ihrem Klick wird nichts geladen. Der Knopf "
                       "holt die gepinnte Pyodide-Laufzeit vom jsDelivr-CDN "
                       "(exakte Version <code>%s</code>, per Subresource "
                       "Integrity gepr&uuml;ft) und die Engine-Module von "
                       "dieser Website &mdash; rund %d&nbsp;MB unkomprimiert, "
                       "weniger auf der Leitung. Bei langsamer Verbindung "
                       "kann der erste Start etwa eine Minute dauern; danach "
                       "macht der Browser-Cache es schnell.</p>"),
        "load_btn": ('<p><button id="load-btn" type="button" class="load">'
                     "Validator laden (~%d&nbsp;MB)</button></p>"),
        "fallback_para": ("<p>Heute lieber nicht im Browser? Dieselbe Engine "
                          "ist einen pip-Install entfernt "
                          "(" + _MIN_PYTHON_NBSP
                          + ", keine Abh&auml;ngigkeiten):</p>"),
        "h2_step2": "<h2>Schritt 2 &mdash; Rechnung ausw&auml;hlen</h2>",
        "dropzone": ('<label class="dropzone" id="dropzone" for="file-input">'
                     "Rechnung hierher ziehen &amp; ablegen oder klicken, um "
                     "eine Datei zu w&auml;hlen (<code>.xml</code>-XRechnung "
                     "in UBL <em>oder</em> CII, oder ein "
                     "ZUGFeRD/Factur-X-<code>.pdf</code>)</label>"),
        "picker_controls": ('<p><input type="file" id="file-input" '
                            'accept=".xml,.pdf,application/xml,text/xml,application/pdf" disabled> '
                            '<label for="profile">Profil:</label> '
                            '<select id="profile">'
                            '<option value="xrechnung" selected>xrechnung '
                            "(EN 16931 + deutsche CIUS)</option>"
                            '<option value="en16931">en16931 (nur Kern)</option>'
                            "</select></p>"),
        "h2_limits": "<h2>Was Sie bekommen &mdash; und die ehrlichen Grenzen</h2>",
        "limits_p1": ("<p>Ausgegeben wird der Konformit&auml;tsbericht der "
                      "Engine selbst: ein Urteil bestanden/durchgefallen "
                      "(durchgefallen hei&szlig;t, dass eine <em>fatale</em> "
                      "Regel ausgel&ouml;st hat), die Z&auml;hler f&uuml;r "
                      "fatale Befunde und Warnungen sowie eine Zeile je Befund "
                      "mit Schweregrad, Regel-ID und Meldung. Wo der "
                      "mitgelieferte Korrekturkatalog einen Eintrag zur Regel "
                      "hat, tr&auml;gt die Zeile zus&auml;tzlich dessen "
                      "allgemeinverst&auml;ndlichen Titel und den einzeiligen "
                      "<em>Behebung</em>-Hinweis &mdash; genau den Wortlaut, "
                      "den auch der <code>--json</code>-Bericht der "
                      "Kommandozeile und die Regelseiten verwenden, "
                      "w&ouml;rtlich weitergereicht, im Browser nie "
                      "umformuliert. Jede Regel-ID mit eigener Referenzseite "
                      "wird verlinkt &mdash; auf dieselben Seiten unter "
                      '<a href="../../rules/index.html">dem Regelverzeichnis'
                      "</a> (englischsprachig), mit dem offiziellen "
                      "Schematron-Assert, den BT-/BG-Begriffen und einer "
                      "konkreten Korrektur auf Englisch und Deutsch.</p>"),
        "limits_p2": ("<p>Wo die Engine einen Befund in der Datei verorten "
                      "kann, tr&auml;gt die Zeile auch eine Zeilennummer "
                      "&mdash; in einer von zwei bewusst verschiedenen "
                      "Formen, weil sie Verschiedenes bedeuten. "
                      "<code>in Zeile 28</code> hei&szlig;t: das beanstandete "
                      "Element <em>steht</em> in Zeile&nbsp;28. "
                      "<code>(Einf&uuml;gepunkt Zeile 28)</code> hei&szlig;t "
                      "das Gegenteil: in Zeile&nbsp;28 ist nichts falsch, "
                      "dort geh&ouml;rt lediglich das <em>fehlende</em> "
                      "Element hin &mdash; die Unterscheidung entspricht "
                      "genau dem Textbericht der Kommandozeile. Befunde, die "
                      "die Engine nicht ehrlich verorten kann, tragen gar "
                      "keine Zeilennummer statt einer geratenen; eine "
                      "<code>0</code>-te Zeile und ein "
                      "&bdquo;:1&ldquo;-Notbehelf sind beide schlechter als "
                      "Schweigen.</p>"),
        "limits_p3": ("<p>Jedes Ergebnis &mdash; bestanden wie durchgefallen "
                      "&mdash; bietet zus&auml;tzlich den Link "
                      "<strong>Diesen Bericht herunterladen</strong>. Diese "
                      "Datei ist dasselbe einzelne, in sich geschlossene "
                      "HTML-Dokument, das <code>einvoice validate --format "
                      "html</code> auf der Kommandozeile schreibt: kein "
                      "Skript, kein externes Stylesheet, keine Webschrift, "
                      "nichts nachzuladen &mdash; sie &ouml;ffnet sich in "
                      "f&uuml;nf Jahren genauso wie hinter einem "
                      "Firmen-Proxy. Sie wird von der Engine <em>in diesem "
                      "Tab</em> aus der soeben gelaufenen Pr&uuml;fung gebaut "
                      "und Ihnen als lokale <code>blob:</code>-Datei "
                      "&uuml;bergeben &mdash; Ihre Rechnung wird weiterhin "
                      "nicht hochgeladen, der Bericht ebenso wenig. Leiten "
                      "Sie ihn an die Stelle weiter, der die Leitweg-ID "
                      "geh&ouml;rt, oder h&auml;ngen Sie ihn ans "
                      "ERP-Ticket.</p>"),
        "limits_p4": ("<p>Neben diesem Link schaltet das Auswahlfeld "
                      "<strong>Sprache des heruntergeladenen Berichts</strong> "
                      "genau diese eine Datei zwischen Englisch "
                      "(Voreinstellung) und Deutsch um &mdash; beide baut die "
                      "Engine aus derselben einen Pr&uuml;fung, das Umschalten "
                      "validiert also nichts neu und l&auml;dt nichts hoch. "
                      "Genau gesagt: die deutsche Datei tr&auml;gt deutsche "
                      "Regeltitel und deutsche <code>Behebung</code>-Hinweise "
                      "zu allen 297&nbsp;katalogisierten Regeln, dazu den "
                      "offiziellen deutschen KoSIT-Wortlaut des "
                      "<code>&lt;sch:assert&gt;</code> bei den 50&nbsp;Regeln, "
                      "die einen ver&ouml;ffentlichen; eine "
                      "EN&nbsp;16931-Kernregel ohne offizielles Deutsch "
                      "beh&auml;lt ihre englische Meldung, was die Engine "
                      "selbst mit <code>[en]</code> kennzeichnet und in einer "
                      "Anmerkung erkl&auml;rt, statt maschinell zu "
                      "&uuml;bersetzen. Voreingestellt ist das englische "
                      "Dokument; w&auml;hlen Sie &bdquo;Deutsch&ldquo;, wenn "
                      "Sie die deutsche Fassung brauchen. Die Seite, die Sie "
                      "gerade lesen, bleibt in beiden F&auml;llen deutsch.</p>"),
        "limits_p5": ("<p>Dieselben Grenzen wie auf der Kommandozeile, klar "
                      "gesagt: keine strukturelle XSD-Validierung; UBL "
                      "<code>Invoice</code> und UBL 2.1 "
                      "<code>CreditNote</code> laufen beide durch dieselbe "
                      "EN-16931-Engine, ebenso UN/CEFACT&nbsp;CII &mdash; "
                      "sowohl als reine <code>.xml</code>-Datei mit dem "
                      "Wurzelelement <code>CrossIndustryInvoice</code> (die "
                      "zweite offizielle XRechnung-Syntax, und das, was "
                      "ZUGFeRD und Factur-X transportieren) als auch als das "
                      "in einem ZUGFeRD-/Factur-X-<code>.pdf</code> "
                      "eingebettete XML, das die Seite vor der Bewertung "
                      "f&uuml;r Sie extrahiert. Jedes andere Wurzelelement "
                      "wird weiterhin vorab mit der strukturellen fatalen "
                      "Regel <code>S-ROOT</code> abgelehnt statt halb "
                      "bewertet. Jede ausl&ouml;sbare offizielle "
                      "<code>BR-CL-*</code>-Codelistenpr&uuml;fung ist "
                      "inzwischen in beiden Syntaxen implementiert. Ein "
                      "gr&uuml;nes Ergebnis bedeutet &bdquo;keine "
                      "implementierte fatale Regel hat ausgel&ouml;st&ldquo;, "
                      "nicht &bdquo;rechtsverbindlich konform "
                      "zertifiziert&ldquo;. Browser-spezifisch: die rund "
                      "%d&nbsp;MB Laufzeitumgebung sind real &mdash; bei "
                      "getaktetem oder sehr langsamem Netz ist der Weg "
                      "&uuml;ber das Terminal weiter unten das bessere "
                      "Werkzeug. Verschl&uuml;sselte oder exotische "
                      "PDF-Container, die der abh&auml;ngigkeitsfreie "
                      "Extraktor nicht &ouml;ffnen kann, werden ehrlich als "
                      "<code>unsupported-container</code> gemeldet, nie "
                      "stillschweigend durchgewunken.</p>"),
        "h2_terminal": "<h2>Lieber im Terminal?</h2>",
        # Mirrors the English paragraph claim for claim, at full length — the
        # German reader gets the same correction, not a shortened one. Same
        # %s interpolation of _ENGINE_VERSION at the shared write site.
        "terminal_p1": ("<p>Browser-Seite und Paket f&uuml;hren <em>dieselben"
                        "</em> Engine-Module aus: die Kopien unter "
                        "<code>engine/</code> stammen aus demselben Quellbaum "
                        "wie das Paket, werden von <code>gen_site.py</code> "
                        "Byte f&uuml;r Byte kopiert, und jede einzelne ist per "
                        "sha256 in der mitversionierten "
                        "<code>engine/manifest.json</code> gepinnt. Ihr "
                        "Browser hasht jedes Modul vor der Ausf&uuml;hrung "
                        "erneut gegen diesen Pin und bricht bei Abweichung "
                        "hart ab &mdash; was hier l&auml;uft, ist also genau "
                        "das, was das Manifest benennt. Was das <em>nicht</em> "
                        "zusichert: dass diese Seite und PyPI auf demselben "
                        "Release-Stand sind. Website und Paket werden "
                        "unabh&auml;ngig voneinander ver&ouml;ffentlicht, die "
                        "Browser-Version kann dem, was <code>pip install</code> "
                        "liefert, also <em>voraus</em> sein. Hier ausgeliefert "
                        "wird Build <strong>%s</strong> &mdash; der Loader "
                        "wiederholt dieselbe Nummer nach dem Start in seiner "
                        "Statuszeile &bdquo;Validator bereit (Engine "
                        "&hellip;)&ldquo;. Vergleichen Sie sie nach der "
                        "Installation mit <code>einvoice --version</code>; "
                        "weichen beide ab, aktualisieren Sie zuerst, bevor Sie "
                        "ein Terminal-Ergebnis und ein Browser-Ergebnis als "
                        "denselben Lauf behandeln. Lokal ist das:</p>"),
        "terminal_p2": ('<p>Fangen Sie mit dem <a href="../walkthrough/'
                        'index.html">Praxisbeispiel in f&uuml;nf Minuten</a> '
                        "an, oder lesen Sie den ehrlichen "
                        '<a href="../../compare/index.html">Vergleich mit dem '
                        "offiziellen KoSIT-Validator und Mustangproject</a> "
                        "(englischsprachig).</p>"),
        "footer": ("Freie Open-Source-Software (Apache-2.0); siehe "
                   '<a href="../../licensing/index.html">Lizenzseite</a> '
                   "(englischsprachig). Erzeugt von <code>gen_site.py</code>. "
                   "Diese Seite selbst l&auml;dt ohne jede Netzwerkanfrage; "
                   "ein Klick auf &bdquo;Validator laden&ldquo; l&auml;dt die "
                   "gepinnte Pyodide-Laufzeit (<code>%s</code>, MPL-2.0, "
                   "nicht mitgeliefert) von jsDelivr und die Engine-Module "
                   "von dieser Website &mdash; Ihre Rechnung wird nie "
                   "hochgeladen."),
    },
}


def render_validate(catalog, lang="en"):
    """The in-browser validator page, in ``lang`` — pure.

    ``lang="en"`` renders ``www/validate/index.html`` and ``lang="de"``
    renders ``www/de/validate/index.html``. ONE renderer, ONE script blob, ONE
    engine bundle, ONE rule-page tree: the German edition differs only in the
    string tables above (:data:`_VALIDATE_TEXT` for the page chrome,
    :data:`_VALIDATE_JS_STRINGS` for the runtime messages and the three
    relative path bases). Nothing under ``www/validate/engine/`` and nothing
    under ``www/rules/`` is copied — the German page fetches the very same
    bytes through ``../../``.

    See the block comment above for the protocol lines. Deterministic: the
    only inputs are module constants, the live rule-count registry (same
    data-claim discipline as :func:`render_compare`) and the sorted catalog
    id list (which rules get a hyperlink).
    """
    if lang not in _VALIDATE_TEXT:
        raise KeyError(
            "no validator string table for lang=%r; add one to "
            "_VALIDATE_TEXT and _VALIDATE_JS_STRINGS (and give it an "
            "_OG_LOCALE entry) rather than falling back to English" % (lang,))
    T = _VALIDATE_TEXT[lang]
    n_rules = len(_coverage.engine_fireable_ids())
    title = T["title"]
    description = T["description"] % (n_rules, PYODIDE_APPROX_MB)
    canonical = T["url"]()
    ld = {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": T["ld_name"],
        "url": canonical,
        "description": description,
        "applicationCategory": "DeveloperApplication",
        "operatingSystem": T["ld_os"],
        "isAccessibleForFree": True,
    }
    ld_json = json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c")

    rule_pages_json = json.dumps(sorted(catalog),
                                 separators=(",", ":")).replace("<", "\\u003c")
    js = (_VALIDATE_JS
          .replace("@@PYODIDE_JS_URL@@", PYODIDE_JS_URL)
          .replace("@@PYODIDE_INDEX_URL@@", PYODIDE_INDEX_URL)
          .replace("@@PYODIDE_SRI@@", PYODIDE_SRI)
          .replace("@@RULE_PAGES_JSON@@", rule_pages_json))
    # Every localised literal is injected as a JSON-encoded STRING LITERAL, so
    # the emitted script is exactly what a hand-typed literal would have been.
    # '<' is refused outright rather than escaped: no message on this page has
    # any business carrying markup, and a '</script>' smuggled through a
    # translation would end the inline block early.
    for token in sorted(_VALIDATE_JS_STRINGS[lang]):
        value = _VALIDATE_JS_STRINGS[lang][token]
        if "<" in value:
            raise ValueError("validator string %r contains '<': %r"
                             % (token, value))
        js = js.replace("@@%s@@" % token,
                        json.dumps(value, ensure_ascii=False))
    left = [tok for tok in ("@@S_", "@@ENGINE_", "@@RULES_") if tok in js]
    if left:
        raise ValueError("unsubstituted validator placeholder(s) %r for "
                         "lang=%r" % (left, lang))

    style_extra = (
        "\nbutton.load { font: inherit; font-weight: 700; cursor: pointer;"
        " padding: .55rem 1.1rem; border-radius: .5rem;"
        " border: 1px solid #0969da; background: #0969da; color: #ffffff; }"
        "\nbutton.load[disabled] { opacity: .6; cursor: wait; }"
        "\n.status { border-left: 3px solid #d0d7de; padding-left: .8rem;"
        " min-height: 1.2rem; }"
        "\n.status.err { border-color: #cf222e; color: #cf222e; }"
        "\n.status.ok { border-color: #1a7f37; }"
        "\n.dropzone { display: block; border: 2px dashed #d0d7de;"
        " border-radius: .6rem; padding: 1.6rem 1rem; text-align: center;"
        " cursor: pointer; margin: 1rem 0 .6rem; }"
        "\n.dropzone.drag { border-color: #0969da; }"
        "\n.verdict { font-weight: 700; }"
        "\n.verdict.pass { color: #1a7f37; }"
        "\n.verdict.failv { color: #cf222e; }"
        "\n.cmp-scroll { overflow-x: auto; -webkit-overflow-scrolling: touch;"
        " margin: 1.2rem 0; max-width: 100%; }"
        "\ntable.cmp { border-collapse: collapse; width: 100%;"
        " min-width: 30rem; margin: 0; font-size: .9rem; }"
        "\ntable.cmp th, table.cmp td { border: 1px solid #d0d7de;"
        " padding: .45rem .6rem; text-align: left; vertical-align: top; }"
        "\ntable.cmp th { background: #f6f8fa; }"
        # Spacing only, applied to the EXISTING .assert class, for the
        # catalog fix line rendered under a finding's message.
        "\ntable.cmp .assert { margin: .45rem 0 0; }"
        # The finding's position line. Monospaced so 'at line 28' reads as an
        # address; the insertion-point variant is italic so the two kinds are
        # distinguishable at a glance as well as in wording.
        "\ntable.cmp .pos { margin: .3rem 0 0; color: #57606a;"
        " font-family: ui-monospace, SFMono-Regular, Menlo, monospace;"
        " font-size: .85em; }"
        "\ntable.cmp .pos.ins { font-style: italic; }"
        "\n@media (prefers-color-scheme: dark) {"
        " table.cmp th, table.cmp td { border-color: #30363d; }"
        " table.cmp th { background: #161b22; }"
        " table.cmp .pos { color: #8b949e; }"
        " .dropzone { border-color: #30363d; }"
        " .status { border-color: #30363d; } }")

    p = []
    w = p.append
    # Head is hand-built (like the rule pages) so the honest JSON-LD block can
    # live in <head> next to the canonical; same self-containment contract —
    # one inline <style>, absolute canonical from BASE_URL, and NO external
    # resource in the static document (the Pyodide loader is injected by the
    # inline script only after the explicit button click).
    w("<!doctype html>")
    w('<html lang="%s">' % lang)
    w("<head>")
    w('<meta charset="utf-8">')
    w('<meta name="viewport" content="width=device-width, initial-scale=1">')
    w("<title>%s</title>" % _h(title))
    w('<meta name="description" content="%s">' % _h(description))
    w('<link rel="canonical" href="%s">' % _h(canonical))
    # hreflang alternates BOTH directions with the other-language validator
    # (T-VHDEV.2). ONE renderer emits ONE triple for BOTH languages: the set of
    # alternates is a property of the PAGE PAIR, not of the edition being
    # rendered, so the English page and the German page are guaranteed to
    # declare the identical en/de/x-default set and can never drift apart.
    # x-default points at the English edition (the canonical language).
    # Absolute BASE_URL link elements from the same _url_*() helpers that build
    # the canonical above and every sitemap <loc>, so canonical, sitemap and
    # alternates cannot disagree; navigational/SEO markup, not fetched
    # resources, so the offline-openability contract is untouched.
    for _hl, _href in (("en", _url_validate()),
                       ("de", _url_de_validate()),
                       ("x-default", _url_validate())):
        w('<link rel="alternate" hreflang="%s" href="%s">'
          % (_h(_hl), _h(_href)))
    # Link-preview card (Open Graph / Twitter) from the same title/description/
    # canonical this head already emitted; lang matches <html lang> above.
    w(_share_meta(title, description, canonical, lang=lang))
    w("<style>%s%s</style>" % (_STYLE, style_extra))
    w('<script type="application/ld+json">%s</script>' % ld_json)
    w(_ANALYTICS)
    w("</head>")
    w("<body>")
    w("<main>")
    w(T["crumb"])
    w(T["h1"])
    w(T["lead"] % n_rules)

    w(T["h2_step1"])
    w(T["step1_para"] % (_h(PYODIDE_VERSION), PYODIDE_APPROX_MB))
    w(T["load_btn"] % PYODIDE_APPROX_MB)
    w('<p id="status" class="status" role="status" aria-live="polite"></p>')

    w('<div id="fallback" hidden>')
    w(T["fallback_para"])
    # Shell commands are NEVER translated: they are the literal bytes a reader
    # types, pinned against the docs by test_site_command_truth.py.
    w("<pre><code>python3 -m pip install verifyhash-einvoice\n"
      "einvoice validate --profile xrechnung invoice.xml</code></pre>")
    w("</div>")

    w('<div id="picker" hidden>')
    w(T["h2_step2"])
    w(T["dropzone"])
    w(T["picker_controls"])
    w("</div>")

    w('<div id="result" aria-live="polite"></div>')

    w(T["h2_limits"])
    w(T["limits_p1"])
    w(T["limits_p2"])
    w(T["limits_p3"])
    w(T["limits_p4"])
    w(T["limits_p5"] % PYODIDE_APPROX_MB)

    w(T["h2_terminal"])
    # The build number in this paragraph is READ from the package on every
    # render (same source as manifest.json's "version"), so the page can never
    # name a build the engine/ bundle beside it is not.
    w(T["terminal_p1"] % _h(_ENGINE_VERSION))
    w("<pre><code>python3 -m pip install verifyhash-einvoice\n"
      "einvoice validate --profile xrechnung invoice.xml\n"
      "einvoice validate --json --profile xrechnung invoice.xml</code></pre>")
    w(T["terminal_p2"])

    w("<footer>")
    w(T["footer"] % _h(PYODIDE_VERSION))
    w("</footer>")
    w("</main>")
    w("<script>%s</script>" % js)
    w("</body>")
    w("</html>")
    return "\n".join(p) + "\n"


def render_sitemap(catalog):
    """XML sitemap listing EXACTLY the canonical page set — pure, deterministic.

    The URL set is: landing + rule index hub + the worked walkthrough + the
    licensing page + the comparison page + the German product/quickstart page
    + every INDEXABLE rule page, each <loc> built from the SAME BASE_URL as the
    canonical <link>s, so canonical and sitemap can never disagree. Rule
    order follows the catalog (stable).

    The eight surface pages above are unconditionally listed. The rule pages
    come from :func:`indexable_rule_ids` — the SAME predicate
    :func:`render_all` uses to decide the ``noindex,follow`` meta, so a page
    can never be sitemapped and noindexed at once (T-VHCRAWL.1). Rule pages
    below the floor, and near-twins collapsed by
    :data:`RULE_PAGE_SIMILARITY_CEILING` (T-VHCRAWL.3), are still generated and
    still linked from the hub; they are simply not advertised for indexing.
    """
    locs = [_url_landing(), _url_hub(), _url_walkthrough(), _url_licensing(),
            _url_compare(), _url_validate(), _url_de(), _url_de_walkthrough(),
            _url_de_validate(), _url_de_licensing()]
    locs += [_url_rule(rid) for rid in indexable_rule_ids(catalog)]
    lines = []
    w = lines.append
    w('<?xml version="1.0" encoding="UTF-8"?>')
    w('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">')
    for loc in locs:
        w("  <url><loc>%s</loc><lastmod>%s</lastmod></url>" % (_h(loc), SITE_LASTMOD))
    w("</urlset>")
    return "\n".join(lines) + "\n"


def render_robots():
    """robots.txt for the surface — allow all crawling, point at the sitemap.

    The ``Sitemap:`` line is built from the same BASE_URL as the canonicals and
    sitemap <loc> URLs. A one-line BASE_URL edit at deploy (see gen_site.py's
    BASE_URL comment / T-VHW.5) re-derives this automatically.
    """
    lines = [
        "# einvoice EN 16931 / XRechnung rule reference — crawl allowed.",
        "# The Sitemap: URL and every page canonical are built from the single",
        "# BASE_URL constant in gen_site.py; to move the site to a different",
        "# origin (subpath / subdomain / own domain), edit that ONE line and",
        "# re-run `python3 gen_site.py` (human-gated deploy, T-VHW.5).",
        "User-agent: *",
        "Allow: /",
        "Sitemap: %s" % _url_sitemap(),
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Engine bundle (T-VHWEB.1): import tracing + deterministic emission.
# ---------------------------------------------------------------------------

def _pkg_module_names():
    """Set of top-level module names in the einvoice package (``foo.py`` ->
    ``foo``). Sorted access only ever happens downstream; this is a set."""
    return {fn[:-3] for fn in os.listdir(PKG_DIR)
            if fn.endswith(".py") and
            os.path.isfile(os.path.join(PKG_DIR, fn))}


def _module_internal_deps(name, mods):
    """Package-internal modules ``name`` imports, found by AST walk.

    Uses ``ast`` (not a regex) so function-level imports count — e.g. the
    lazy ``from .cli import ...`` inside ``__init__.validate_batch`` — and so
    a string that merely LOOKS like an import can never register. Only
    RELATIVE imports (level >= 1) can reference a package sibling; absolute
    imports are stdlib by the package's zero-dependency contract (enforced
    separately by test_web_bundle.py's self-containment audit).
    """
    with open(os.path.join(PKG_DIR, name + ".py"), "rb") as fh:
        tree = ast.parse(fh.read())
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.level or 0) >= 1:
            if node.module:
                top = node.module.split(".")[0]
                if top in mods:
                    out.add(top)
            else:
                # ``from . import X`` — X is a submodule (or, like
                # ``from . import __version__``, an attribute of the package
                # init, which the else-branch below accounts for).
                out.add("__init__")
            for alias in node.names:
                if alias.name in mods:
                    out.add(alias.name)
    return out


def engine_bundle_modules():
    """Sorted transitive import closure from ENGINE_SEEDS over the package.

    This is the ``.py`` HALF of the bundle's file set: the bundle is this
    traced closure PLUS the declared data files in :data:`ENGINE_DATA_FILES`
    (plus manifest.json). An import trace sees ``.py`` modules only, so a
    pure-data dependency such as ``remediation_catalog.json`` can never show
    up here and is declared separately — see :func:`render_engine`.

    Deterministic: the closure is a fixed point of
    :func:`_module_internal_deps` and the result is sorted. Modules outside
    the closure (as of T-VHWEB.1: only ``__main__``) are provably never
    imported by the validate path — the only exclusion ground the task
    allows.
    """
    mods = _pkg_module_names()
    seen = set()
    frontier = set(ENGINE_SEEDS)
    while frontier:
        m = frontier.pop()
        seen.add(m)
        frontier |= _module_internal_deps(m, mods) - seen
    return sorted(seen)


def render_engine():
    """Map absolute path -> raw BYTES for www/validate/engine/ (pure).

    The bundle is the traced ``.py`` closure (:func:`engine_bundle_modules`)
    PLUS the declared data files (:data:`ENGINE_DATA_FILES`) — currently the
    one file ``remediation_catalog.json``, which the import trace cannot see
    but which ``report._record()`` reads at runtime to attach each finding's
    title/fix hint/terms/location.

    Every file — module or data — is copied byte-identically from ``PKG_DIR``
    (read ``rb``, emitted ``wb`` — no decode/re-encode, no newline
    translation, no rewriting) and gets a sha256 entry, because the browser
    loader hard-stops on a pin mismatch. manifest.json carries the sorted
    file list, a sha256 per file, and the package version read live from
    ``einvoice.__version__``. Rendered with ``sort_keys=True`` + fixed
    indent, so it is byte-deterministic.
    """
    out = {}
    files = []
    hashes = {}
    bundled = [mod + ".py" for mod in engine_bundle_modules()]
    bundled += list(ENGINE_DATA_FILES)
    for fn in bundled:
        with open(os.path.join(PKG_DIR, fn), "rb") as fh:
            data = fh.read()
        out[os.path.join(ENGINE_DIR, fn)] = data
        files.append(fn)
        hashes[fn] = hashlib.sha256(data).hexdigest()
    manifest = {
        "files": sorted(files),
        "sha256": hashes,
        "version": _ENGINE_VERSION,
    }
    out[os.path.join(ENGINE_DIR, "manifest.json")] = (
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    return out


# Paths of the surface-level (non-per-rule) generated files.
LANDING_PATH = os.path.join(SITE_DIR, "index.html")
HUB_PATH = os.path.join(RULES_DIR, "index.html")
WALKTHROUGH_PATH = os.path.join(WALKTHROUGH_DIR, "index.html")
LICENSING_PATH = os.path.join(LICENSING_DIR, "index.html")
COMPARE_PATH = os.path.join(COMPARE_DIR, "index.html")
VALIDATE_PATH = os.path.join(VALIDATE_DIR, "index.html")
DE_PATH = os.path.join(DE_DIR, "index.html")
DE_WALKTHROUGH_PATH = os.path.join(DE_WALKTHROUGH_DIR, "index.html")
DE_VALIDATE_PATH = os.path.join(DE_VALIDATE_DIR, "index.html")
DE_LICENSING_PATH = os.path.join(DE_LICENSING_DIR, "index.html")
SITEMAP_PATH = os.path.join(SITE_DIR, "sitemap.xml")
ROBOTS_PATH = os.path.join(SITE_DIR, "robots.txt")


def render_surface(catalog):
    """Map absolute path -> rendered content for the surface files (pure).

    Landing, rule index hub, worked walkthrough, licensing page, comparison
    page, the in-browser validator page (T-VHWEB.2), the German
    product/quickstart page, sitemap.xml, robots.txt, and
    the validator engine bundle (T-VHWEB.1). Values are ``str`` for the
    rendered text pages and raw ``bytes`` for the byte-identical engine
    files; :func:`check` and :func:`write` branch on the type.
    """
    surface = {
        LANDING_PATH: render_landing(),
        HUB_PATH: render_hub(catalog),
        WALKTHROUGH_PATH: render_walkthrough(catalog),
        LICENSING_PATH: render_licensing(),
        COMPARE_PATH: render_compare(),
        VALIDATE_PATH: render_validate(catalog),
        DE_PATH: render_de(),
        DE_WALKTHROUGH_PATH: render_de_walkthrough(catalog),
        # Same renderer, same script blob, same engine bundle — German
        # strings only (T-VHDEV.1).
        DE_VALIDATE_PATH: render_validate(catalog, lang="de"),
        # Same terms and the same published prices as LICENSING_PATH, in
        # German (T-VHDEV.3). Registered HERE and nowhere else, so write()
        # emits it and check() byte-compares it against a fresh render.
        DE_LICENSING_PATH: render_de_licensing(),
        SITEMAP_PATH: render_sitemap(catalog),
        ROBOTS_PATH: render_robots(),
        # The link-preview card (bytes, like the engine bundle) — registered
        # here and NOWHERE else, so write() emits it, check() byte-compares it
        # against a fresh render, and it can never become a hand-placed blob
        # the generator does not account for.
        CARD_PATH: _card_bytes(),
    }
    surface.update(render_engine())
    return surface


def _page_path(rule_id):
    return os.path.join(RULES_DIR, rule_id, "index.html")


def _committed_rule_dirs():
    """Set of rule-id directory names currently present under www/rules/."""
    if not os.path.isdir(RULES_DIR):
        return set()
    return {d for d in os.listdir(RULES_DIR)
            if os.path.isdir(os.path.join(RULES_DIR, d))}


def _read_or_none(path):
    return (open(path, encoding="utf-8").read()
            if os.path.exists(path) else None)


def _read_bytes_or_none(path):
    """Raw bytes of ``path`` (engine-bundle comparisons are byte-exact)."""
    if not os.path.exists(path):
        return None
    with open(path, "rb") as fh:
        return fh.read()


def check(pages, surface):
    """Staleness gate: 0 iff the committed tree matches ``pages`` + ``surface``.

    Fails (returns 1, with a diagnostic on stderr) if any expected per-rule
    page is missing/drifted, if there is an orphan rule directory with no
    catalog entry, OR if any surface file (landing, rule index hub,
    walkthrough, licensing, sitemap.xml, robots.txt) is missing or
    byte-drifted from a fresh render. ``surface`` maps absolute path ->
    expected text.
    """
    want = set(pages)
    have = _committed_rule_dirs()

    missing = sorted(want - have)
    orphan = sorted(have - want)
    stale = []
    for rid in sorted(want & have):
        path = _page_path(rid)
        cur = _read_or_none(path)
        if cur != pages[rid]:
            stale.append(rid)

    # Surface files (landing / hub / sitemap / robots / engine bundle) —
    # missing or drifted. Engine-bundle entries are bytes: compared raw.
    surface_bad = []
    for path, text in surface.items():
        cur = (_read_bytes_or_none(path) if isinstance(text, bytes)
               else _read_or_none(path))
        if cur != text:
            surface_bad.append(os.path.relpath(path, HERE))

    # Orphan engine files: anything under www/validate/engine/ that a fresh
    # render would NOT emit is drift (e.g. a module removed from the package
    # whose stale copy lingers in the bundle).
    expected_engine = {os.path.basename(p) for p in surface
                       if os.path.dirname(p) == ENGINE_DIR}
    if os.path.isdir(ENGINE_DIR):
        for fn in sorted(os.listdir(ENGINE_DIR)):
            if fn not in expected_engine:
                surface_bad.append(
                    os.path.relpath(os.path.join(ENGINE_DIR, fn), HERE)
                    + " (orphan engine file)")

    if missing or orphan or stale or surface_bad:
        sys.stderr.write("stale site (re-run gen_site.py):\n")
        if missing:
            sys.stderr.write("  missing pages: %s\n" % missing[:10])
        if orphan:
            sys.stderr.write("  orphan dirs:   %s\n" % orphan[:10])
        if stale:
            sys.stderr.write("  drifted pages: %s\n" % stale[:10])
        if surface_bad:
            sys.stderr.write("  stale surface: %s\n" % surface_bad)
        return 1
    print("site up to date (%d rule pages + landing + hub + walkthrough + licensing + compare + validate + de + sitemap + robots + engine bundle)"
          % len(want))
    return 0


def write(pages, surface, out_dir=None):
    """(Re)write the whole site tree, pruning orphan rule dirs.

    ``out_dir`` (T-VHSITEDET.1): when given, the IDENTICAL tree is written
    under that directory instead of the committed ``www/`` — the surface
    paths (keyed on :data:`SITE_DIR`) are re-rooted with ``os.path.relpath``.
    Used by ``test_site.py`` to regenerate twice into two temp directories
    and assert byte-identity WITHOUT dirtying the committed tree. The default
    (``None``) writes exactly where it always did.
    """
    site_dir = SITE_DIR if out_dir is None else out_dir
    rules_dir = os.path.join(site_dir, "rules")
    os.makedirs(rules_dir, exist_ok=True)
    # Prune orphan rule directories so the tree never drifts from the catalog.
    # The rule index hub is a FILE (index.html) directly under www/rules/, not
    # a directory, so the listing never sees it as an orphan.
    for d in os.listdir(rules_dir):
        if os.path.isdir(os.path.join(rules_dir, d)) and d not in pages:
            shutil.rmtree(os.path.join(rules_dir, d))
    for rid, text in pages.items():
        d = os.path.join(rules_dir, rid)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(text)
    # Surface files: landing, rule index hub, walkthrough, sitemap, robots,
    # and the engine bundle. Ensure each parent dir exists (the walkthrough
    # and engine live in their own subdirs). Engine entries are BYTES and are
    # written raw ("wb") so the copies stay byte-identical to the package
    # sources; text pages keep their utf-8 text path.
    for path, text in surface.items():
        dest = (path if out_dir is None
                else os.path.join(out_dir, os.path.relpath(path, SITE_DIR)))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if isinstance(text, bytes):
            with open(dest, "wb") as fh:
                fh.write(text)
        else:
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write(text)
    # Prune orphan engine files (a module dropped from the traced closure
    # must not linger as a stale bundled copy).
    engine_dir = os.path.join(site_dir, "validate", "engine")
    expected_engine = {os.path.basename(p) for p in surface
                       if os.path.dirname(p) == ENGINE_DIR}
    if os.path.isdir(engine_dir):
        for fn in os.listdir(engine_dir):
            if fn not in expected_engine:
                os.remove(os.path.join(engine_dir, fn))
    print("wrote %d rule pages + landing + hub + walkthrough + licensing + compare + validate + de + sitemap + robots + engine bundle under %s"
          % (len(pages), os.path.relpath(site_dir, HERE)))
    return 0


def main(argv):
    catalog = _remediation.load_catalog()
    pages = render_all(catalog)
    surface = render_surface(catalog)
    if "--check" in argv:
        return check(pages, surface)
    return write(pages, surface)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
