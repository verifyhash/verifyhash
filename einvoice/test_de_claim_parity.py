#!/usr/bin/env python3
"""test_de_claim_parity.py — EN/DE landing-page CLAIM PARITY (T-VHTRUTH.4).

THE FAILURE THIS GATE EXISTS FOR
--------------------------------
This lane has shipped TWO false limitation claims to prospective buyers:

  * the "no UBL CreditNote support" denial (the engine validates a UBL 2.1
    CreditNote through the same ``rules.ALL_RULES`` core it runs an Invoice
    through), and
  * "noch nicht auf PyPI" (the distribution ``verifyhash-einvoice`` had been
    serving releases the whole time).

Both passed every internal test. The reason is structural, not sloppiness:
each was a NEGATIVE claim that existed ONLY in German prose. Nothing on the
English side could contradict a German sentence that had no English
counterpart, and no engine test can read prose, so the falsehood sat on the
highest-intent sales page until a human happened to notice. ``test_www_claims``
now catches those two *specific* denials by probing the engine — but only
because someone already knew to write the probe. This test attacks the CLASS.

WHAT IT ASSERTS
---------------
``gen_site.py`` emits every limitation / capability claim on the two landing
pages through ``gen_site._claim()``, which wraps it in the site's existing
``<span data-claim="…">`` convention (the same one ``render_compare`` uses to
bind engine figures back to the live registries) and gives an English claim and
its German twin the SAME slug. This module then:

  1. collects the ``data-claim`` slug set of ``www/index.html`` and
     ``www/de/index.html`` and asserts the two sets are EQUAL in BOTH
     directions — an identity comparison on slugs, never a prose heuristic;
  2. permits a genuinely locale-specific claim ONLY if it is declared in
     :data:`LOCALE_ONLY_CLAIMS` below, where every entry carries a written
     reason. An UNDECLARED asymmetry fails and names the slug and the page it
     is missing from;
  3. refuses stale allowlist entries (a declared locale-only slug that is no
     longer on the page it was excused for), so the allowlist cannot rot into
     a blanket exemption;
  4. binds the emitted slugs back to ``gen_site.LANDING_CLAIMS`` in both
     directions, so an unregistered slug or a registered-but-unused one fails;
  5. keeps a floor on how many claims each landing page carries, so "make the
     test pass" can never mean "stop tagging claims".

It does NOT judge whether a claim is true — that is ``test_www_claims.py``'s
job (executable probes against the shipped engine). This one guarantees that a
German claim always has an English counterpart to be judged AGAINST.

Offline, standard-library only, no network, no child processes, no writes;
runs in well under a second. Run: ``python3 test_de_claim_parity.py``
"""

from __future__ import annotations

import html as _html
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import gen_site as _gen  # noqa: E402

WWW_DIR = os.path.join(HERE, "www")
CATALOG_PATH = os.path.join(HERE, "remediation_catalog.json")
DE_WALK_PAGE = "de/walkthrough/index.html"

# The two pages in scope. Deliberately ONLY these: the landing pair is where
# the German limitation prose lives and where the EN/DE pairing is meaningful.
# (www/compare/ is English-only by design and carries its own claims-drift
# guard in test_site.py; the rule pages are catalog-generated.)
EN_PAGE = "index.html"
DE_PAGE = "de/index.html"

# ---------------------------------------------------------------------------
# LOCALE_ONLY_CLAIMS — the ONLY sanctioned asymmetries.
#
# slug -> "en" or "de": the single page the claim is allowed to appear on.
# EVERY entry carries a one-line reason. Adding an entry is a deliberate,
# reviewable act; forgetting to write the twin is not.
# ---------------------------------------------------------------------------
LOCALE_ONLY_CLAIMS = {
    # DE only: a statement about the German surface itself — there are no
    # per-rule German pages (the anti-thin-content line). The English landing
    # makes no such claim because it has nothing to concede here.
    "no-german-rule-pages": "de",
    # DE only: the German mandate reader is about to submit to a Rechnungs-
    # eingangsportal, so the DE quickstart names the "run your receiver's
    # official validator too" limit inline; the EN landing routes that same
    # guidance to compare/index.html instead of stating it here.
    "receiver-validator-still-required": "de",
    # EN only: the untrusted-input / XXE hardening section exists only on the
    # English landing (the DE page is quickstart-shaped and links across), so
    # its no-external-entity-resolution claim has no DE landing counterpart.
    "no-external-entity-resolution": "en",
}

# Floor on tagged claims per landing page. Both pages carry more than this
# today; the floor stops a future edit from "fixing" a parity failure by
# deleting tags instead of writing the missing twin.
MIN_CLAIMS_PER_PAGE = 5

_CLAIM_RE = re.compile(r'data-claim="([^"]+)"')


def _slugs(rel_path):
    """The set of data-claim slugs on one generated page."""
    path = os.path.join(WWW_DIR, *rel_path.split("/"))
    if not os.path.exists(path):
        raise AssertionError(
            "www/%s does not exist — run `python3 gen_site.py` first"
            % rel_path)
    with open(path, encoding="utf-8") as fh:
        return set(_CLAIM_RE.findall(fh.read()))


class ClaimParity(unittest.TestCase):
    """Every German limitation claim has an English twin, and vice versa."""

    @classmethod
    def setUpClass(cls):
        cls.en = _slugs(EN_PAGE)
        cls.de = _slugs(DE_PAGE)

    # -- the core invariant, both directions --------------------------------

    def test_every_de_claim_has_an_en_twin(self):
        missing = sorted(
            s for s in self.de - self.en
            if LOCALE_ONLY_CLAIMS.get(s) != "de")
        self.assertEqual(
            missing, [],
            "German landing claim(s) with NO English counterpart: %s.\n"
            "Each of these is tagged on www/%s but MISSING from www/%s. This "
            "is exactly how the CreditNote denial and 'noch nicht auf PyPI' "
            "shipped: a negative claim in German prose that no English-side "
            "assertion could contradict.\n"
            "Fix it by tagging the English twin with the SAME slug in "
            "gen_site.render_landing(), or — if the claim is genuinely "
            "German-only — add it to LOCALE_ONLY_CLAIMS with a written "
            "reason." % (", ".join(missing), DE_PAGE, EN_PAGE))

    def test_every_en_claim_has_a_de_twin(self):
        missing = sorted(
            s for s in self.en - self.de
            if LOCALE_ONLY_CLAIMS.get(s) != "en")
        self.assertEqual(
            missing, [],
            "English landing claim(s) with NO German counterpart: %s.\n"
            "Each of these is tagged on www/%s but MISSING from www/%s — the "
            "German reader is being shown a page that silently drops a limit "
            "the English page states.\n"
            "Fix it by tagging the German twin with the SAME slug in "
            "gen_site.render_de(), or add it to LOCALE_ONLY_CLAIMS with a "
            "written reason." % (", ".join(missing), EN_PAGE, DE_PAGE))

    def test_claim_sets_are_equal_modulo_the_allowlist(self):
        """The same invariant stated once more as a set identity.

        Redundant with the two directional tests on purpose: this is the
        one-line statement of the contract, and it fails with both sides
        printed so a reviewer can see the shape of the drift at a glance.
        """
        en_only_ok = {s for s, loc in LOCALE_ONLY_CLAIMS.items()
                      if loc == "en"}
        de_only_ok = {s for s, loc in LOCALE_ONLY_CLAIMS.items()
                      if loc == "de"}
        self.assertEqual(
            self.en - en_only_ok, self.de - de_only_ok,
            "landing claim slug sets differ after the allowlist.\n"
            "  www/%s: %s\n  www/%s: %s"
            % (EN_PAGE, sorted(self.en), DE_PAGE, sorted(self.de)))

    # -- the allowlist itself cannot rot ------------------------------------

    def test_allowlist_entries_are_live_and_one_sided(self):
        """A declared locale-only slug must actually be on its page — and
        nowhere else. A stale entry would silently excuse a future claim that
        happens to reuse the slug."""
        pages = {"en": (EN_PAGE, self.en), "de": (DE_PAGE, self.de)}
        for slug, locale in sorted(LOCALE_ONLY_CLAIMS.items()):
            self.assertIn(
                locale, pages,
                "LOCALE_ONLY_CLAIMS[%r] = %r is not 'en' or 'de'"
                % (slug, locale))
            rel, here = pages[locale]
            other_locale = "de" if locale == "en" else "en"
            other_rel, there = pages[other_locale]
            self.assertIn(
                slug, here,
                "stale allowlist entry: %r is excused as %s-only but is no "
                "longer emitted on www/%s — delete the LOCALE_ONLY_CLAIMS "
                "entry" % (slug, locale, rel))
            self.assertNotIn(
                slug, there,
                "%r is declared %s-only but ALSO appears on www/%s — it is a "
                "paired claim now, so remove it from LOCALE_ONLY_CLAIMS"
                % (slug, locale, other_rel))

    def test_allowlist_stays_small(self):
        """A guard whose allowlist swallows the claim set proves nothing."""
        self.assertLess(
            len(LOCALE_ONLY_CLAIMS), min(len(self.en), len(self.de)),
            "LOCALE_ONLY_CLAIMS (%d entries) has grown to rival the tagged "
            "claim sets (en=%d, de=%d) — the parity guard is being hollowed "
            "out one exemption at a time"
            % (len(LOCALE_ONLY_CLAIMS), len(self.en), len(self.de)))

    # -- binding back to the generator's own registry -----------------------

    def test_every_emitted_slug_is_registered_in_gen_site(self):
        unregistered = sorted((self.en | self.de) - set(_gen.LANDING_CLAIMS))
        self.assertEqual(
            unregistered, [],
            "landing page(s) emit data-claim slug(s) %s that gen_site."
            "LANDING_CLAIMS does not describe — register them (a slug with no "
            "written meaning cannot be reviewed for truth)"
            % (", ".join(unregistered),))

    def test_no_registered_slug_has_fallen_off_both_pages(self):
        unused = sorted(set(_gen.LANDING_CLAIMS) - (self.en | self.de))
        self.assertEqual(
            unused, [],
            "gen_site.LANDING_CLAIMS registers %s, but no landing page emits "
            "them any more — a claim was deleted or untagged; drop the "
            "registry entry deliberately if that was intended"
            % (", ".join(unused),))

    def test_registry_descriptions_are_substantive(self):
        for slug, why in sorted(_gen.LANDING_CLAIMS.items()):
            self.assertTrue(
                isinstance(why, str) and len(why.strip()) >= 20,
                "gen_site.LANDING_CLAIMS[%r] has no usable description "
                "(%r) — the description is what a reviewer checks the prose "
                "against" % (slug, why))

    # -- floors --------------------------------------------------------------

    def test_both_pages_carry_a_meaningful_number_of_claims(self):
        for rel, slugs in ((EN_PAGE, self.en), (DE_PAGE, self.de)):
            self.assertGreaterEqual(
                len(slugs), MIN_CLAIMS_PER_PAGE,
                "www/%s carries only %d data-claim slug(s); at least %d of "
                "its limitation/capability claims must stay machine-paired"
                % (rel, len(slugs), MIN_CLAIMS_PER_PAGE))

    def test_the_two_historically_false_claims_are_tagged_on_both_pages(self):
        """The two claims that actually shipped false are pinned by name, on
        both pages, so this guard can never be satisfied while the exact prose
        that burned us goes back to being invisible."""
        for slug in ("creditnote-validated", "pypi-published"):
            self.assertIn(slug, self.en,
                          "www/%s no longer tags %r — that claim shipped "
                          "FALSE once already" % (EN_PAGE, slug))
            self.assertIn(slug, self.de,
                          "www/%s no longer tags %r — that claim shipped "
                          "FALSE once already" % (DE_PAGE, slug))

    # -- the wrapper itself --------------------------------------------------

    def test_claim_helper_rejects_an_unregistered_slug(self):
        """gen_site._claim() is the only way a slug reaches a page, and it
        refuses one that is not in LANDING_CLAIMS — so a typo is a render-time
        error, not a silent unpaired claim discovered here."""
        with self.assertRaises(KeyError):
            _gen._claim("definitely-not-a-registered-slug", "x")
        self.assertEqual(
            _gen._claim("no-xsd", "text"),
            '<span data-claim="no-xsd">text</span>',
            "gen_site._claim no longer emits the site's data-claim wrapper "
            "convention")


# ---------------------------------------------------------------------------
# SYNTAX-BINDING PROOF PARITY (T-VHDEPROOF.1).
#
# THE FAILURE THIS ADDS. The slug parity above guards CLAIMS — the sentences
# wrapped in data-claim. It says nothing about the strongest ARGUMENT on the
# English landing, which carries no claim tag at all: the syntax-binding
# coverage figures plus the "reproduce these numbers yourself" route (the
# prove.py command and a link to it). For a German reader that argument is the
# whole sale, because the incumbent they are comparing against is a FREE
# artifact issued by their own government (the KoSIT validator) — "run one
# committed script and recompute our numbers" is the only answer to "why trust
# a private package over the official one?". Measured before this pin existed,
# www/de/index.html contained NONE of the four figures and no mention of
# prove.py, while www/index.html carried each of them. An argument written
# only on the channel the buyer does not read is an argument not made.
#
# HOW IT IS ASSERTED, AND WHY NO DIGIT APPEARS BELOW. This module hard-codes
# no coverage figure. It reads BOTH pages at test time and, separately,
# re-derives the figures the way gen_site now does — from
# syntax_binding_catalog.json and known_open_audit.json, via
# gen_site._SYNTAX_BINDING. It then (a) cross-checks the derivation against
# the integers the ENGLISH page actually prints in its syntax-binding
# sentence, so the derivation cannot silently disagree with the shipped page,
# and (b) requires each of those integers, plus the prove.py route, on the
# GERMAN page. Recomputing the artifacts (new CEN release, a known-open entry
# closed) moves every number on both pages and in this test together; hard-
# coding one here would have been the defect's next generation.
# ---------------------------------------------------------------------------

# The English landing's syntax-binding sentence, in the shape gen_site emits:
# "<strong>P of T UBL + P of T CII</strong>". Read out of the VISIBLE text
# (tags dropped) so the markup around it may be restyled freely.
_EN_SYNTAX_BINDING_RE = re.compile(
    r"(\d+)\s+of\s+(\d+)\s+UBL\s*\+\s*(\d+)\s+of\s+(\d+)\s+CII")

# The reproduce entrypoint, as a bare filename and as a link target.
_PROVE_SCRIPT = "prove.py"
_PROVE_HREF_RE = re.compile(r'href="[^"]*prove\.py"')


def _page(rel_path):
    """Raw HTML of one generated page."""
    path = os.path.join(WWW_DIR, *rel_path.split("/"))
    if not os.path.exists(path):
        raise AssertionError(
            "www/%s does not exist — run `python3 gen_site.py` first"
            % rel_path)
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class SyntaxBindingProofParity(unittest.TestCase):
    """The German landing states every syntax-binding figure the English one
    states, and offers the same executable-proof route."""

    @classmethod
    def setUpClass(cls):
        cls.en_raw = _page(EN_PAGE)
        cls.de_raw = _page(DE_PAGE)
        cls.en_text = _text(cls.en_raw)
        cls.de_text = _text(cls.de_raw)
        cls.figures = _gen._SYNTAX_BINDING

    def _derived(self):
        """The four integers, keyed by the role they play in the sentence."""
        f = self.figures
        return (
            ("UBL proven", f["ubl_proven"]),
            ("UBL total", f["ubl_total"]),
            ("CII proven", f["cii_proven"]),
            ("CII total", f["cii_total"]),
        )

    # -- the derivation must agree with what the English page prints --------

    def test_english_page_prints_the_derived_syntax_binding_figures(self):
        """gen_site derives these from two committed JSONs; the English page
        is the shipped rendering of that derivation. If they ever disagree,
        the German assertions below would be pinning the wrong numbers."""
        found = _EN_SYNTAX_BINDING_RE.search(self.en_text)
        self.assertIsNotNone(
            found,
            "www/%s no longer carries a syntax-binding sentence of the shape "
            "'<P> of <T> UBL + <P> of <T> CII'. Either the sentence was "
            "reworded (update _EN_SYNTAX_BINDING_RE) or the strongest "
            "argument on the landing page was deleted." % EN_PAGE)
        printed = tuple(int(g) for g in found.groups())
        derived = tuple(value for _label, value in self._derived())
        self.assertEqual(
            printed, derived,
            "www/%s prints syntax-binding figures %r, but the derivation "
            "from syntax_binding_catalog.json + known_open_audit.json yields "
            "%r. A page rendered from a literal has drifted from the "
            "artifacts." % (EN_PAGE, printed, derived))

    def test_derivation_is_internally_consistent(self):
        """proven + known-open == total, per syntax, and the two known-open
        halves account for every audited entry. This is what stops the helper
        from returning a plausible-looking but wrong split."""
        f = self.figures
        for syntax in ("ubl", "cii"):
            self.assertEqual(
                f[syntax + "_proven"] + f[syntax + "_open"],
                f[syntax + "_total"],
                "%s syntax-binding accounting does not add up" % syntax.upper())
        self.assertEqual(
            f["ubl_open"] + f["cii_open"], f["open_total"],
            "the per-syntax known-open split does not sum to the number of "
            "entries in known_open_audit.json")

    # -- the pin the German page was missing --------------------------------

    def test_german_page_states_every_syntax_binding_figure(self):
        """Each integer the English landing states must also appear on the
        German landing. Read off both pages, never typed here."""
        for label, value in self._derived():
            with self.subTest(figure=label):
                self.assertRegex(
                    self.de_text, r"(?<!\d)%d(?!\d)" % value,
                    "www/%s does not state the %s syntax-binding figure "
                    "(%d) that www/%s states. The German landing is the "
                    "surface that argues against the free official KoSIT "
                    "validator; leaving the coverage numbers off it means "
                    "the argument was never made to the buyer who reads "
                    "that page." % (DE_PAGE, label, value, EN_PAGE))

    def test_german_page_offers_the_prove_route(self):
        """The figures alone are a claim. The reproduce entrypoint is what
        turns them into something the reader can check without trusting us."""
        self.assertIn(
            _PROVE_SCRIPT, self.en_text,
            "www/%s no longer names %s — this pin compares the German page "
            "AGAINST the English one, so the English side must still offer "
            "the route." % (EN_PAGE, _PROVE_SCRIPT))
        self.assertIn(
            _PROVE_SCRIPT, self.de_text,
            "www/%s never mentions %s. The English landing hands the reader "
            "a single committed command that recomputes every figure on the "
            "page; the German landing must hand over the same command."
            % (DE_PAGE, _PROVE_SCRIPT))
        self.assertRegex(
            self.de_raw, _PROVE_HREF_RE.pattern,
            "www/%s names %s but does not LINK to it. A filename the reader "
            "cannot click is a citation they cannot follow."
            % (DE_PAGE, _PROVE_SCRIPT))

    def test_the_pin_itself_hard_codes_no_coverage_figure(self):
        """Guard on this file: the whole point is that it reads the numbers
        rather than snapshotting them. A future edit that pastes a figure in
        here to 'make it pass' recreates the defect one layer down."""
        with open(os.path.abspath(__file__), encoding="utf-8") as fh:
            source = fh.read()
        for _label, value in self._derived():
            self.assertNotRegex(
                source, r"(?<!\d)%d(?!\d)" % value,
                "%s hard-codes the coverage figure %d. Derive it from "
                "gen_site._SYNTAX_BINDING or read it off the English page "
                "instead — a snapshot here goes stale the moment the CEN "
                "artifacts are re-measured."
                % (os.path.basename(__file__), value))


# ---------------------------------------------------------------------------
# The German walkthrough's finding cards (T-VHDEWALK.1).
#
# Same class of failure as the one above, one page over: a German page that
# silently serves ENGLISH. www/de/walkthrough/ is the German developer's first
# ten minutes, and for a year its three finding cards printed the engine's
# English `title` / `fix_hint` while remediation_catalog.json already held a
# German `title_de` / `fix_de` for every one of those rule ids — 50 of them
# lifted VERBATIM from the official KoSIT XRechnung Schematron. The named
# incumbent (the KoSIT validator) is German by construction, so the page lost
# on the exact axis it is differentiated on, and no test noticed because no
# test read the two sides against each other.
#
# This pin reads BOTH sides at test time — it parses the generated page and
# loads the catalog — and hard-codes NO German whatsoever, so regenerating
# remediation_catalog.json cannot turn it into a stale snapshot assertion.
# ---------------------------------------------------------------------------

_FINDING_RE = re.compile(r'<div class="finding">(.*?)</div>', re.S)
_FIRST_CODE_RE = re.compile(r"<code>([^<]+)</code>")
_H3_RE = re.compile(r"<h3\b[^>]*>(.*?)</h3>", re.S)
_HINT_RE = re.compile(r'<p class="hint"[^>]*>(.*?)</p>', re.S)
_PROV_RE = re.compile(r'<p class="prov-de"[^>]*>(.*?)</p>', re.S)


def _text(fragment):
    """Visible text of an HTML fragment: tags dropped, entities resolved."""
    return _html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


class GermanWalkthroughFindingCards(unittest.TestCase):
    """Every finding card on www/de/walkthrough/ reads German where the
    catalog has German — and says where that German came from."""

    @classmethod
    def setUpClass(cls):
        path = os.path.join(WWW_DIR, *DE_WALK_PAGE.split("/"))
        if not os.path.exists(path):
            raise AssertionError(
                "www/%s does not exist — run `python3 gen_site.py` first"
                % DE_WALK_PAGE)
        with open(path, encoding="utf-8") as fh:
            cls.page = fh.read()
        with open(CATALOG_PATH, encoding="utf-8") as fh:
            cls.catalog = json.load(fh)["rules"]
        # The English strings that must NOT be showing: the live report the
        # page renders from, keyed by rule id.
        with open(_gen.EX_REPORT, encoding="utf-8") as fh:
            report = json.load(fh)
        cls.english = {v.get("rule", ""): v
                       for v in report.get("violations") or []}
        # (rule_id, heading_text, hint_text, provenance_text) per card.
        cls.cards = []
        for block in _FINDING_RE.findall(cls.page):
            rid = _FIRST_CODE_RE.search(block)
            h3 = _H3_RE.search(block)
            hint = _HINT_RE.search(block)
            prov = _PROV_RE.search(block)
            cls.cards.append((
                rid.group(1).strip() if rid else "",
                _text(h3.group(1)) if h3 else "",
                _text(hint.group(1)) if hint else "",
                _text(prov.group(1)) if prov else "",
            ))

    def test_the_page_has_one_card_per_reported_finding(self):
        """Guards the pin itself: a parser that silently matched nothing would
        make every assertion below vacuously true."""
        self.assertTrue(self.english, "examples report.json has no violations")
        self.assertEqual(
            [c[0] for c in self.cards], list(self.english),
            "www/%s finding cards %r do not match the report's rule ids %r — "
            "the card parser or the page structure changed"
            % (DE_WALK_PAGE, [c[0] for c in self.cards], list(self.english)))

    def test_cards_show_the_catalog_german_not_the_english_machine_output(self):
        """THE PIN. For every card whose rule has a non-empty title_de /
        fix_de, the card must show THAT string — and must not be showing the
        English `title` / `fix_hint` the engine emitted. Where the catalog is
        silent, the English fallback is required instead (never a blank card,
        never an invented translation)."""
        for rule, heading, hint, _prov in self.cards:
            entry = self.catalog.get(rule)
            with self.subTest(rule=rule):
                self.assertIsNotNone(
                    entry, "%s: not in remediation_catalog.json" % rule)
                en = self.english.get(rule) or {}
                for field_de, field_en, shown, label in (
                        ("title_de", "title", heading, "card heading"),
                        ("fix_de", "fix_hint", hint, "card fix hint")):
                    german = (entry.get(field_de) or "").strip()
                    english = (en.get(field_en) or "").strip()
                    if german:
                        self.assertEqual(
                            shown, german,
                            "%s: %s does not show the catalog's %s. The "
                            "German walkthrough must render the catalog's "
                            "German, not the engine's English machine output "
                            "— re-run `python3 gen_site.py` after wiring "
                            "render_de_walkthrough to the catalog."
                            % (rule, label, field_de))
                        if english and english != german:
                            self.assertNotEqual(
                                shown, english,
                                "%s: %s is the ENGLISH %s while the catalog "
                                "has a %s" % (rule, label, field_en, field_de))
                    else:
                        # Catalog silent -> English fallback, never blank.
                        self.assertTrue(
                            shown, "%s: %s is empty" % (rule, label))
                        self.assertEqual(
                            shown, english,
                            "%s: catalog has no %s, so the %s must fall back "
                            "to the engine's English %s verbatim (nothing is "
                            "translated at render time)"
                            % (rule, field_de, label, field_en))

    def test_each_card_states_where_its_german_came_from(self):
        """A reader must be able to tell the official KoSIT wording from a
        translation this project wrote. The expected token is chosen by the
        catalog's own de_source, so a card cannot be relabelled without the
        catalog changing under it."""
        for rule, _heading, _hint, prov in self.cards:
            entry = self.catalog.get(rule) or {}
            with self.subTest(rule=rule):
                self.assertTrue(
                    prov, "%s: finding card carries no <p class=\"prov-de\"> "
                          "provenance line" % rule)
                has_german = bool((entry.get("title_de") or "").strip()
                                  or (entry.get("fix_de") or "").strip())
                if not has_german:
                    continue
                de_source = entry.get("de_source", "")
                token = _gen._DE_TOKEN.get(de_source)
                self.assertIsNotNone(
                    token, "%s: unrecognised de_source %r — gen_site._DE_TOKEN "
                           "has no label for it" % (rule, de_source))
                self.assertIn(
                    token, prov,
                    "%s: de_source is %r but the provenance line does not say "
                    "%r: %r" % (rule, de_source, token, prov))
                if de_source != "kosit":
                    self.assertNotIn(
                        _gen._DE_TOKEN["kosit"], prov,
                        "%s: de_source is %r, but the card presents its "
                        "German as the official KoSIT text (constitution: a "
                        "translation is never labelled official): %r"
                        % (rule, de_source, prov))

    def test_the_page_no_longer_calls_its_findings_english(self):
        """The paragraph under the cards used to open by telling the reader
        the title and fix hint above were unchanged English machine output.
        That sentence is false the moment the cards render German."""
        # The two literals below are a RETIRED claim asserted ABSENT — not a
        # German string the page must contain. An absence assertion cannot rot
        # into a stale snapshot when remediation_catalog.json is regenerated,
        # which is why the pin above hard-codes no German and this one may.
        text = _text(self.page)
        for claim in ("unveränderte Maschinenausgabe (Englisch)",
                      "unveraenderte Maschinenausgabe (Englisch)"):
            self.assertNotIn(
                claim, text,
                "www/%s still claims its findings are unchanged English "
                "machine output, but the cards render German" % DE_WALK_PAGE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
