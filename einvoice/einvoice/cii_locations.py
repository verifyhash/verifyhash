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
"""

from __future__ import annotations

from . import remediation as _remediation

#: Path prefixes that make a breadcrumb UBL-shaped (and so impossible in CII).
UBL_PREFIXES = ("cbc:", "cac:")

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
