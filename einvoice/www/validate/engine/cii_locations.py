"""UBL element path -> CII (UN/CEFACT) location, for findings on a CII document.

Why this module exists
----------------------
The EN 16931 business rules in :mod:`einvoice.rules` are *syntax-agnostic*: one
rule function grades the normalized model that EITHER parser produces, so a
``CrossIndustryInvoice`` (Factur-X / ZUGFeRD / XRechnung-CII) is graded by the
same 297 rule functions a UBL ``Invoice`` is. That is the design that keeps the
two syntaxes from drifting into different verdicts — and it is right.

What each rule ALSO carries, though, is a breadcrumb: ``Violation.element``, the
path a human is supposed to open their file at. Those strings were written once,
in UBL (``cbc:DocumentCurrencyCode``). On a CII document that breadcrumb names an
element that **cannot exist** — there is no ``cbc:`` or ``cac:`` namespace
anywhere in a ``CrossIndustryInvoice``. A pointer to a nonexistent element is
worse than no pointer: it sends a Factur-X evaluator hunting through their file
for something that was never there.

This module is the ONE syntax-aware translation that fixes that, applied at the
single CII evaluation seam (:func:`einvoice.validate.cii_violations`). No rule
function is edited; no verdict, rule id, severity or substituted message value
changes. Only the breadcrumb is re-pointed at the syntax the document is
actually written in.

How the table was derived
-------------------------
EVERY entry below is derived from :mod:`einvoice.parser_cii` — from the BT ->
CII location table in its module docstring and, more importantly, from the real
``ram:``/``rsm:`` paths ``build_model()`` walks to populate the model attribute
the rule reads. Nothing here is typed from memory of the standard. Each entry
carries the model attribute or the ``build_model`` context comment it was read
off, so a reviewer can re-derive it with one ``grep``.

Path style follows the parser: a path is written ABSOLUTE (from the
``rsm:CrossIndustryInvoice`` root, starting ``rsm:SupplyChainTradeTransaction/``)
when ``build_model`` anchors it absolutely, and CONTEXT-RELATIVE (starting at the
official Schematron context element) when ``build_model`` matches it at any depth
with ``.//``. That is the same convention the UBL strings already use, and it
means a path that is absolute really is resolvable from the root — which lets
``einvoice.validate._insertion_point_line`` anchor the finding as it does for
UBL.

Honest limits
-------------
* Some rules test a DISJUNCTION (BR-CO-26: seller id **or** global id **or**
  legal-org id **or** VA tax registration). The UBL breadcrumb names exactly one
  of the disjuncts (BT-29's location); the CII breadcrumb here names the same
  business term's CII location, so the two syntaxes are equally specific — but
  neither is the whole test. The rule message is the authority.
* Where a CII binding's context is genuinely broader than a single named path —
  BR-CL-10 and BR-CL-11 are evaluated over *any* ``ram:GlobalID[@schemeID]`` /
  ``ram:ID[@schemeID]`` outside ``ram:SpecifiedTaxRegistration``, at any depth —
  the entry names that context node and nothing more precise. Inventing a deeper
  ``ram:`` path there would be a fabrication.
* When a finding's element is not in the table at all, :func:`translate` does NOT
  guess a path. It falls back to the finding's business terms (``"BT-5"``), taken
  from the committed remediation catalog — a concept, never a UBL path and never
  an invented ``ram:`` one. See :func:`fallback_terms`.

How much of the catalog this covers (RE-DERIVED, NOT GUESSED)
-------------------------------------------------------------
:func:`coverage_summary` counts, at run time, what the ``location`` of a CII
finding actually becomes for each of the committed catalog's entries. Measured
on the catalog and table as committed here:

    rules 297 · already_cii 3 · mapped 14 · degraded_terms 240 ·
    degraded_none 40 · cii_address 17

So 17 of 297 rules hand a CII reader a real address in their own syntax; 280
degrade — 240 to the rule's BT/BG business terms, 40 (the ``BR-CL-*`` code-list
family, which the catalog gives no ``bt_bg``) to no address at all. Those six
numbers are ASSERTED against :func:`coverage_summary` by
``test_thirdparty_pdf.TestCiiAddressCoverageIsMeasured``, so this paragraph
cannot drift from the code; it is recorded rather than merely computed so a
reviewer sees the scale without running anything.

That ratio is the honest one and it is not a bug to be fixed by typing more
rows: the table has 30 keys against 294 UBL hints because every row must be
readable off a line of :mod:`einvoice.parser_cii`. Bulk-translating the
remaining 264 from the standard, from memory or from an LLM's recollection of
UN/CEFACT would produce confident, unverifiable, wrong addresses — strictly
worse than the honest "no pointer" the degradation gives. The table grows one
proven row at a time.
"""

from __future__ import annotations

from . import remediation as _remediation

#: Path prefixes that make a breadcrumb UBL-shaped (and so impossible in CII).
#: ``ubl:`` is here because the catalog's XRechnung-UBL location hints are
#: sometimes written absolute from the document element
#: (``/ubl:Invoice/cac:AccountingSupplierParty``, BR-DE-2's hint) — every one of
#: those also carries ``cac:``/``cbc:``, so listing it changes no decision today,
#: but the predicate now states the whole invariant instead of two thirds of it.
UBL_PREFIXES = ("cbc:", "cac:", "ubl:")

#: Absolute prefix of the transaction subtree, as ``build_model`` walks it
#: (``root.find("rsm:SupplyChainTradeTransaction")``).
_TXN = "rsm:SupplyChainTradeTransaction"
_AGREEMENT = _TXN + "/ram:ApplicableHeaderTradeAgreement"
_SETTLEMENT = _TXN + "/ram:ApplicableHeaderTradeSettlement"

#: UBL element path (as authored in :mod:`einvoice.rules`) -> CII location.
#:
#: Keys are matched EXACTLY, and additionally as the tail of a line-scoped
#: breadcrumb (``ram:IncludedSupplyChainTradeLineItem[1] id='1'/<key>``); see
#: :func:`translate`.
CII_ELEMENT_MAP = {

    # -- Document header ---------------------------------------------------
    # BT-5. build_model: settlement.find("ram:InvoiceCurrencyCode") ->
    # inv.document_currency_code. (BR-05)
    "cbc:DocumentCurrencyCode":
        _SETTLEMENT + "/ram:InvoiceCurrencyCode",

    # -- Seller (BG-4) -----------------------------------------------------
    # BT-29 Seller identifier. build_model walks the seller party as
    # _seller_path = "ram:ApplicableHeaderTradeAgreement/ram:SellerTradeParty/"
    # relative to the transaction; BR-CO-26's CII context is
    # //ram:SellerTradeParty with the four-disjunct existence test
    # (ram:ID | ram:GlobalID | ram:SpecifiedLegalOrganization/ram:ID |
    #  ram:SpecifiedTaxRegistration/ram:ID[@schemeID='VA']).
    # As on the UBL side, the breadcrumb names the first disjunct's location.
    "cac:AccountingSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID":
        _AGREEMENT + "/ram:SellerTradeParty/ram:ID",

    # BT-31 Seller VAT identifier. build_model:
    # inv.seller_has_vat_scheme_company_id = _has_tax_reg(seller, ("VA",)),
    # which scans seller.findall("ram:SpecifiedTaxRegistration/ram:ID").
    # (BR-S-02, BR-IC-02, and the other category-VAT rules.)
    "cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID":
        _AGREEMENT
        + "/ram:SellerTradeParty/ram:SpecifiedTaxRegistration"
          "/ram:ID[@schemeID='VA']",

    # -- Seller tax representative (BG-11/BG-12) ---------------------------
    # build_model context: .//ram:SellerTaxRepresentativeTradeParty, from which
    # it reads ram:Name (BR-18), ram:PostalTradeAddress (BR-19),
    # ram:PostalTradeAddress/ram:CountryID (BR-20) and the VA-scheme
    # ram:SpecifiedTaxRegistration/ram:ID (BR-56).
    "cac:TaxRepresentativeParty/cac:PartyName/cbc:Name":               # BT-62
        "ram:SellerTaxRepresentativeTradeParty/ram:Name",
    "cac:TaxRepresentativeParty/cac:PostalAddress":                    # BG-12
        "ram:SellerTaxRepresentativeTradeParty/ram:PostalTradeAddress",
    "cac:TaxRepresentativeParty/cac:PostalAddress/cac:Country"
    "/cbc:IdentificationCode":                                         # BT-69
        "ram:SellerTaxRepresentativeTradeParty/ram:PostalTradeAddress"
        "/ram:CountryID",
    "cac:TaxRepresentativeParty/cac:PartyTaxScheme/cbc:CompanyID":     # BT-63
        "ram:SellerTaxRepresentativeTradeParty/ram:SpecifiedTaxRegistration"
        "/ram:ID[@schemeID='VA']",

    # -- Payee (BG-10) -----------------------------------------------------
    # BT-59. build_model iterates root for ram:PayeeTradeParty and reads its
    # ram:Name children. (BR-17)
    "cac:PayeeParty/cac:PartyName/cbc:Name":
        "ram:PayeeTradeParty/ram:Name",

    # -- Payment means (BG-16) ---------------------------------------------
    # BT-81. build_model: .//ram:SpecifiedTradeSettlementPaymentMeans, test
    # (ram:TypeCode). Same node set feeds inv.payment_means_codes via
    # ".//ram:SpecifiedTradeSettlementPaymentMeans/ram:TypeCode". (BR-49)
    "cac:PaymentMeans/cbc:PaymentMeansCode":
        "ram:SpecifiedTradeSettlementPaymentMeans/ram:TypeCode",

    # -- References --------------------------------------------------------
    # BT-122 supporting document reference. build_model context:
    # .//ram:AdditionalReferencedDocument, test on ram:IssuerAssignedID —
    # header AND line references, hence context-relative. (BR-52)
    "cac:AdditionalDocumentReference/cbc:ID":
        "ram:AdditionalReferencedDocument/ram:IssuerAssignedID",

    # BT-25 preceding invoice reference. build_model walks the ABSOLUTE
    # rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement/
    # ram:InvoiceReferencedDocument and tests ram:IssuerAssignedID. (BR-55)
    "cac:BillingReference/cac:InvoiceDocumentReference/cbc:ID":
        _SETTLEMENT + "/ram:InvoiceReferencedDocument/ram:IssuerAssignedID",

    # -- Document totals (BG-22) -------------------------------------------
    # BT-115. build_model: summation.find("ram:DuePayableAmount"), where
    # summation = settlement.find(
    #     "ram:SpecifiedTradeSettlementHeaderMonetarySummation"). (BR-CO-16)
    "cac:LegalMonetaryTotal/cbc:PayableAmount":
        _SETTLEMENT + "/ram:SpecifiedTradeSettlementHeaderMonetarySummation"
                      "/ram:DuePayableAmount",

    # -- VAT breakdown (BG-23) ---------------------------------------------
    # build_model: breakdown = settlement.findall("ram:ApplicableTradeTax"),
    # normalized by _build_trade_tax_subtotal, whose field map is
    # BasisAmount=BT-116, CalculatedAmount=BT-117, CategoryCode=BT-118,
    # RateApplicablePercent=BT-119, ExemptionReason=BT-120. The document-level
    # rows are addressed absolutely so they are not confused with the
    # line-level ram:ApplicableTradeTax.
    "cac:TaxTotal/cac:TaxSubtotal/cbc:TaxableAmount":                 # BT-116
        _SETTLEMENT + "/ram:ApplicableTradeTax/ram:BasisAmount",
    "cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount":                     # BT-117
        _SETTLEMENT + "/ram:ApplicableTradeTax/ram:CalculatedAmount",
    "cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:ID":            # BT-118
        _SETTLEMENT + "/ram:ApplicableTradeTax/ram:CategoryCode",
    "cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:Percent":       # BT-119
        _SETTLEMENT + "/ram:ApplicableTradeTax/ram:RateApplicablePercent",
    "cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:TaxExemptionReason":
        _SETTLEMENT + "/ram:ApplicableTradeTax/ram:ExemptionReason",  # BT-120

    # -- Document allowance / charge (BG-20/BG-21) -------------------------
    # BT-95 / BT-102 category code. build_model, over
    # settlement.findall("ram:SpecifiedTradeAllowanceCharge"):
    # ac_el.find("ram:CategoryTradeTax/ram:CategoryCode"). (BR-S-03/04 etc.)
    "cac:AllowanceCharge/cac:TaxCategory/cbc:ID":
        _SETTLEMENT + "/ram:SpecifiedTradeAllowanceCharge"
                      "/ram:CategoryTradeTax/ram:CategoryCode",

    # -- Invoice line (BG-25) ----------------------------------------------
    # BT-130 invoiced quantity unit code. build_model, per line:
    # ln_el.findall("ram:SpecifiedLineTradeDelivery/ram:BilledQuantity") and
    # the @unitCode existence test. Reached as the TAIL of the CII line label
    # (see CIILine.label), so the line breadcrumb survives. (BR-23)
    "cbc:InvoicedQuantity/@unitCode":
        "ram:SpecifiedLineTradeDelivery/ram:BilledQuantity/@unitCode",

    # -- Item (BG-31/BG-32) ------------------------------------------------
    # BG-32 item attribute. build_model context:
    # .//ram:ApplicableProductCharacteristic, test (ram:Description) and
    # (ram:Value). (BR-54)
    "cac:AdditionalItemProperty":
        "ram:ApplicableProductCharacteristic",

    # BT-157-1 item standard identifier scheme. build_model, per line:
    # ram:SpecifiedTradeProduct/ram:GlobalID with the @schemeID test.
    # (BR-64, BR-CL-21)
    "cac:StandardItemIdentification/cbc:ID/@schemeID":
        "ram:SpecifiedTradeProduct/ram:GlobalID/@schemeID",

    # BT-158-1 item classification scheme. build_model comment:
    # "BR-CL-13 context = ram:ClassCode[@listID]", populated from
    # root.findall(".//ram:ClassCode") filtered on @listID.
    "cbc:ItemClassificationCode/@listID":
        "ram:ClassCode/@listID",

    # BT-159 item origin country. build_model:
    # root.findall(".//ram:OriginTradeCountry/ram:ID") — explicitly NOT a
    # ram:CountryID. (BR-CL-15)
    "cac:OriginCountry/cbc:IdentificationCode":
        "ram:OriginTradeCountry/ram:ID",

    # -- Scheme-identifier code lists (broader CII contexts) ---------------
    # BR-CL-10. build_model comment: "CEN BR-CL-10 shares this exact generic-
    # GlobalID context" — every ram:GlobalID[@schemeID] that is NOT under
    # ram:SpecifiedTradeProduct and NOT under ram:ShipToTradeParty, at any
    # depth. There is no single deeper path that is true, so the context node
    # is what we name.
    "cac:PartyIdentification/cbc:ID/@schemeID":
        "ram:GlobalID/@schemeID",

    # BR-CL-11. build_model comment: "CEN BR-CL-11 shares this exact
    # non-tax-registration ram:ID context (the @schemeID='VA' VAT ids live
    # under ram:SpecifiedTaxRegistration and are excluded)". Same reasoning as
    # BR-CL-10: the context node, not an invented deeper path.
    "cac:PartyLegalEntity/cbc:CompanyID/@schemeID":
        "ram:ID/@schemeID",

    # -- German CIUS repair addresses (T-VHCIIREM.1) -----------------------
    # The five below are keyed by a catalog ``location_hint`` rather than by a
    # rule's ``element``, because the catalog hint is what the report's
    # ``location`` / ``fix_hint`` fields quote. Same provenance contract: each
    # names the ``parser_cii.build_model`` read it was taken off. These are the
    # rules a REAL third-party ZUGFeRD invoice fires — measured on
    # corpus/pdf/thirdparty/EN16931_1_Teilrechnung.pdf, which fires exactly
    # BR-DE-1, BR-DE-2, BR-DE-15 and BR-DE-21 — plus BR-DE-TMP-32, the third
    # finding of examples/02-cii-missing-fields.

    # BT-10 Buyer reference (BR-DE-15). build_model, in the
    # "-- SupplyChainTradeTransaction" block:
    #     agreement = txn.find("ram:ApplicableHeaderTradeAgreement")
    #     inv.buyer_reference = _text(agreement.find("ram:BuyerReference"))
    # `agreement` is anchored on the transaction, so the path is absolute.
    "cbc:BuyerReference":
        _AGREEMENT + "/ram:BuyerReference",

    # BT-24 Specification identifier (BR-DE-21, BR-DE-17). build_model:
    #     inv.customization_id = _text(root.find(
    #         "rsm:ExchangedDocumentContext/"
    #         "ram:GuidelineSpecifiedDocumentContextParameter/ram:ID"))
    # — read from the ROOT, outside rsm:SupplyChainTradeTransaction (the same
    # path build_model re-walks for inv.guideline_ids, with the comment "the
    # ExchangedDocumentContext lives outside rsm:SupplyChainTradeTransaction"),
    # so this one is absolute from a different top-level child.
    "cbc:CustomizationID":
        "rsm:ExchangedDocumentContext"
        "/ram:GuidelineSpecifiedDocumentContextParameter/ram:ID",

    # BG-16 PAYMENT INSTRUCTIONS, the GROUP node (BR-DE-1) — distinct from the
    # BT-81 type code two entries above, which is context-relative because its
    # rule matches at any depth. build_model:
    #     settlement = txn.find("ram:ApplicableHeaderTradeSettlement")
    #     inv.has_payment_means = (
    #         settlement.find("ram:SpecifiedTradeSettlementPaymentMeans")
    #         is not None)   # comment: "BR-DE-1: PAYMENT INSTRUCTIONS (BG-16)"
    # Anchored on the header settlement, hence absolute.
    "cac:PaymentMeans":
        _SETTLEMENT + "/ram:SpecifiedTradeSettlementPaymentMeans",

    # BG-6 SELLER CONTACT (BR-DE-2). The UBL hint names the party the contact
    # is missing FROM, not the contact itself, so the CII address names the CII
    # party node. build_model:
    #     seller = agreement.find("ram:SellerTradeParty")
    #     inv.seller_party_present = True
    #     inv.seller_has_defined_trade_contact = (
    #         seller.find("ram:DefinedTradeContact") is not None)
    # (The finding's own ``element`` stays the more precise
    # ram:SellerTradeParty/ram:DefinedTradeContact the CII rule authors.)
    "/ubl:Invoice/cac:AccountingSupplierParty":
        _AGREEMENT + "/ram:SellerTradeParty",

    # BT-72 Actual delivery date (BR-DE-TMP-32). build_model:
    #     delivery = txn.find("ram:ApplicableHeaderTradeDelivery")
    #     inv.has_actual_delivery_date = (
    #         delivery.find("ram:ActualDeliverySupplyChainEvent"
    #                       "/ram:OccurrenceDateTime") is not None)
    # and the same path spelled out absolutely a few hundred lines earlier for
    # inv.cii_delivery_datetime_string_present:
    #     "rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeDelivery/
    #      ram:ActualDeliverySupplyChainEvent/ram:OccurrenceDateTime/
    #      udt:DateTimeString"
    # — the udt: leaf is the date VALUE; the element a reader adds is the
    # ram:OccurrenceDateTime the rule tests.
    "cac:Delivery/cbc:ActualDeliveryDate":
        _TXN + "/ram:ApplicableHeaderTradeDelivery"
             + "/ram:ActualDeliverySupplyChainEvent/ram:OccurrenceDateTime",
}


def is_ubl_shaped(element) -> bool:
    """True iff ``element`` names a UBL ``cbc:``/``cac:`` path.

    This is the predicate the invariant is stated in: no finding produced from a
    ``CrossIndustryInvoice`` may satisfy it.
    """
    return any(p in (element or "") for p in UBL_PREFIXES)


def fallback_terms(rule_id, catalog=None):
    """Business terms of ``rule_id`` as an honest, syntax-free breadcrumb.

    Used only when :data:`CII_ELEMENT_MAP` has no entry for a finding's element:
    rather than guess a ``ram:`` path (a fabrication) or keep a UBL one (a lie),
    the finding names the CONCEPT — e.g. ``"BT-5"``, or ``"BT-29, BT-30,
    BT-31"`` for a rule about a set of terms. Returns ``""`` when the committed
    remediation catalog lists no terms for the rule, which is the engine's
    existing "position unknown" state.

    :param catalog: optional pre-loaded catalog, so a batch resolves it once.
    """
    if catalog is None:
        catalog = _remediation.cached_catalog()
    terms = _remediation.remediation_fields(rule_id, catalog).get("terms") or []
    return ", ".join(terms)


def translate(element, rule_id=None, catalog=None):
    """Re-point one finding's ``element`` breadcrumb at the CII syntax.

    * An element that is already CII-shaped (or empty) is returned UNCHANGED —
      ``ram:SubjectCode`` and the ``ram:IncludedSupplyChainTradeLineItem[…]``
      line labels the CII parser already produces are correct today.
    * An exact :data:`CII_ELEMENT_MAP` key becomes its CII location.
    * A LINE-SCOPED breadcrumb — the CII line label from
      ``einvoice.parser_cii.CIILine.label`` followed by ``/`` and a UBL tail,
      e.g. ``ram:IncludedSupplyChainTradeLineItem[1] id='1'/cbc:InvoicedQuantity
      /@unitCode`` — keeps its label and has only the tail translated, so the
      "which line" half of the breadcrumb survives.
    * Anything else falls back to :func:`fallback_terms` (a business term, never
      a path). The result NEVER contains ``cbc:`` or ``cac:``.

    :param element: the finding's current element path (may be ``None``).
    :param rule_id: the finding's rule id, used only for the terms fallback.
    :param catalog: optional pre-loaded remediation catalog.
    :returns: the CII breadcrumb (possibly ``""``).
    """
    if not element or not is_ubl_shaped(element):
        return element

    mapped = CII_ELEMENT_MAP.get(element)
    if mapped is not None:
        return mapped

    # Line-scoped: "<CII label>/<UBL tail>". Walk the separators left to right
    # and translate the first tail we know, provided the head we would keep is
    # itself free of UBL prefixes.
    idx = element.find("/")
    while idx != -1:
        head, tail = element[:idx], element[idx + 1:]
        if not is_ubl_shaped(head):
            mapped = CII_ELEMENT_MAP.get(tail)
            if mapped is not None:
                return head + "/" + mapped
        idx = element.find("/", idx + 1)

    return fallback_terms(rule_id, catalog)


def translate_violations(violations):
    """Apply :func:`translate` to every finding in ``violations``.

    Returns a NEW list in the SAME order, with the same rule ids, messages,
    severities and position fields; only ``element`` may differ, and only where
    it was UBL-shaped. A finding whose namedtuple cannot be ``_replace``d (a
    test double, say) is passed through untouched.
    """
    catalog = None
    out = []
    for v in violations:
        element = getattr(v, "element", None)
        if not element or not is_ubl_shaped(element):
            out.append(v)
            continue
        if catalog is None:
            catalog = _remediation.cached_catalog()
        new = translate(element, getattr(v, "rule_id", None), catalog)
        if new == element or not hasattr(v, "_replace"):
            out.append(v)
            continue
        out.append(v._replace(element=new))
    return out


# --------------------------------------------------------------------------- #
# The catalog-derived repair ADDRESS (T-VHCIIREM.1).                           #
# --------------------------------------------------------------------------- #
# Everything above re-points ``Violation.element``. That was only ever HALF the
# breadcrumb a reader sees: the machine record also carries the committed
# catalog's ``location_hint`` (as ``location``) and its one-line ``fix``/
# ``fix_de`` (as ``fix_hint``), and 294 of the catalog's 297 entries write that
# address in UBL — including inside the fix sentence, e.g. BR-DE-1's
# "Add the required element at `cac:PaymentMeans`: …". On a
# CrossIndustryInvoice that sentence sends the reader to an element their file
# cannot contain, and examples/README.md sells ``fix_hint`` as a string an
# integrator may "surface directly to a user", so the wrong address lands in a
# German ERP vendor's own UI.
#
# WHY THE DEGRADATION IS THE BUSINESS TERM, AND WHAT THE RUNNER-UP WAS.
# The map covers 30 UBL paths; the catalog quotes 294. A complete translation is
# not available and inventing one would be a fabrication (see the provenance
# contract in the module docstring), so most rules MUST degrade. Two honest
# degradations were on the table. The RUNNER-UP was to keep the UBL address and
# LABEL it ("UBL path; this document is CII — see element above"): it preserves
# a precise pointer, but it publishes a nonexistent element path in a field
# typed as a location, and the label is prose that has to be authored twice (en
# and de) and would have to survive every downstream renderer that reads
# ``location`` as an XPath (the GitLab/SARIF/HTML writers do). CHOSEN instead:
# the same degradation :func:`translate` has always applied to ``element`` —
# the finding's BT/BG business terms ("BG-16"), a concept, never a path and
# never a lie — and ``None`` when the catalog lists no terms for the rule. One
# rule for all four fields, already precedented in this module, nothing
# authored, and a reader who loses a pointer never gets a wrong one.
#
# Nothing here is syntax SNIFFING: ``Violation`` is a namedtuple with no syntax
# field and ``fallback_terms`` already emits non-path breadcrumbs on CII, so
# "this string does not look UBL" cannot detect a CII document. The syntax is
# threaded down from ``validate.validate_root``, the one place that dispatched
# on the root element (``Result._syntax`` -> ``remediation.remediation_fields``).
#
# BUNDLE NOTE: ``www/validate/engine/{cii_locations,remediation,report,
# validate}.py`` + ``manifest.json`` are the in-browser MIRROR of these same four
# package modules, which ``test_packaging.WebBundleFreshness`` requires to stay
# byte-identical — so this package change FORCES one ``python3 gen_site.py`` run.
# Nothing presentational moved by it: no HTML, CSS or rule page changed, only the
# four copied ``.py`` files and their four sha256 rows in the manifest.


def cii_address(location_hint, rule_id=None, catalog=None):
    """The CII repair address to publish for a catalog ``location_hint``.

    * A hint that is already CII-shaped — the three catalog entries whose
      ``location_hint`` is a ``rsm:``/``ram:`` path (BR-DEX-15, BR-TMP-3) or the
      syntax-free XPath predicate of PEPPOL-EN16931-R008 — is returned
      UNCHANGED.
    * A hint :data:`CII_ELEMENT_MAP` covers becomes its proven CII path.
    * Anything else degrades to :func:`fallback_terms` (``"BG-16"``), or to
      ``None`` when the rule carries no business terms.

    The result NEVER contains ``cbc:``, ``cac:`` or ``ubl:``.
    """
    if not location_hint:
        return location_hint
    if not is_ubl_shaped(location_hint):
        return location_hint
    mapped = CII_ELEMENT_MAP.get(location_hint)
    if mapped is not None:
        return mapped
    return fallback_terms(rule_id, catalog) or None


def retarget_fix(text, location_hint, address):
    """Re-point the address quoted inside a one-line ``fix`` / ``fix_de``.

    ``gen_remediation.derive_fix`` composes every fix sentence as
    ``"<verb> `<location_hint>` <requirement>"`` — MEASURED on the committed
    catalog: of the 297 entries, every ``fix``/``fix_de`` that contains a UBL
    prefix contains the entry's own ``location_hint`` in backticks, exactly
    once. So swapping that one backticked token is a total, unambiguous rewrite
    of the address and touches no other word of the sentence.

    :param text: the catalog's fix sentence (``None`` passes through).
    :param location_hint: the catalog address the sentence quotes.
    :param address: what :func:`cii_address` resolved it to; ``None`` means no
        honest address exists, and the whole sentence is dropped (returns
        ``None``) rather than published with an element the document cannot
        contain. The reader keeps ``title``, ``message`` and ``terms``, which
        already carry the requirement and the concept.
    """
    if not text or not location_hint:
        return text
    token = "`%s`" % location_hint
    if token not in text:
        # Not the composed shape (or an address quoted differently). Keep the
        # sentence only if it is free of UBL paths; otherwise drop it.
        return None if is_ubl_shaped(text) else text
    if not address:
        return None
    return text.replace(token, "`%s`" % address, 1)


def localize_remediation(fields, rule_id=None, catalog=None):
    """Re-point one :func:`einvoice.remediation.remediation_fields` dict at CII.

    Takes and returns the SAME four keys in the same order (``title``,
    ``fix_hint``, ``terms``, ``location``); only ``location`` and ``fix_hint``
    can change, and only when ``location`` was UBL-shaped. ``title`` and
    ``terms`` are returned verbatim — ``terms`` is syntax-free by construction,
    and a handful of catalog TITLES do quote a UBL path, but as DESCRIPTIVE
    PROSE naming the rule's context in the syntax the official Schematron is
    written in (BR-DEC-25's title names both syntaxes side by side: "over
    ``cbc:BaseAmount`` (UBL) / ``../ram:BasisAmount`` (CII)"). A title is not a
    repair address, and mechanically rewriting official rule descriptions would
    be exactly the fabrication this module refuses.
    """
    address = cii_address(fields.get("location"), rule_id, catalog)
    out = dict(fields)
    out["fix_hint"] = retarget_fix(
        fields.get("fix_hint"), fields.get("location"), address)
    out["location"] = address
    return out


def coverage_summary(catalog=None):
    """RUNTIME coverage of the committed catalog by :data:`CII_ELEMENT_MAP`.

    Counts, over every entry of the committed remediation catalog, what a CII
    finding's ``location`` actually becomes. Derived on the spot from the two
    committed artifacts — no number is typed in. Returns a dict:

    ``rules``            catalog entries counted;
    ``already_cii``      hints that were never UBL-shaped (published as-is);
    ``mapped``           UBL hints :data:`CII_ELEMENT_MAP` translates to a
                         proven ``ram:``/``rsm:`` address;
    ``degraded_terms``   UBL hints with no map entry, published as the rule's
                         BT/BG business terms;
    ``degraded_none``    UBL hints with neither a map entry nor business terms,
                         published as ``None``;
    ``cii_address``      ``already_cii + mapped`` — findings that hand the
                         reader a real address in their own syntax.

    ``mapped + degraded_terms + degraded_none + already_cii == rules``, which is
    what ``test_thirdparty_pdf.TestCiiAddressCoverageIsMeasured`` asserts, so
    the numbers quoted in this module's docstring cannot silently rot.
    """
    if catalog is None:
        catalog = _remediation.cached_catalog()
    out = {"rules": 0, "already_cii": 0, "mapped": 0,
           "degraded_terms": 0, "degraded_none": 0}
    for rule_id, entry in catalog.items():
        out["rules"] += 1
        hint = entry.get("location_hint")
        if not hint or not is_ubl_shaped(hint):
            out["already_cii"] += 1
        elif CII_ELEMENT_MAP.get(hint) is not None:
            out["mapped"] += 1
        elif fallback_terms(rule_id, catalog):
            out["degraded_terms"] += 1
        else:
            out["degraded_none"] += 1
    out["cii_address"] = out["already_cii"] + out["mapped"]
    return out
