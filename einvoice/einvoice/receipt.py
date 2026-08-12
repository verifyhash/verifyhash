"""Deterministic EN 16931 / XRechnung conformance receipts.

A *conformance receipt* is a small, canonical, byte-stable JSON document that
attests the outcome of validating one invoice. It is the bridge between the
einvoice validator and verifyhash's tamper-evidence thesis: because the receipt
is fully deterministic, two parties can re-run the validation and get a
byte-identical receipt with an identical content hash — so a receipt can be
anchored / compared without trusting the party that produced it.

What the receipt attests (the "body"):

    * ``tool``               the validator name and version (the version is the
                             package's single source of truth, ``__version__`` —
                             never a second hardcoded copy).
    * ``profile``            the rule-set id used (``en16931`` core, or
                             ``xrechnung`` = core + the German BR-DE-* CIUS).
    * ``verdict``            ``PASS`` iff no *fatal* rule failed, else ``FAIL``
                             (the official Schematron ``flag`` semantics: only
                             fatal violations invalidate a document).
    * ``well_formed``        whether the input parsed as well-formed XML.
    * ``failed_fatal_rules`` the fatal rule ids that failed, each with its
                             message, taken from ``Result.to_dict()`` in rule
                             evaluation order.
    * ``input_sha256``       SHA-256 of the input document's raw bytes — the
                             bytes of the file the caller handed us, always,
                             including when that file is a PDF container (see
                             ``container`` below).
    * ``container``          OPTIONAL, present only when the input was a
                             Factur-X / ZUGFeRD PDF whose embedded invoice XML
                             was extracted and graded. It names the subject
                             ``input_sha256`` hashed and carries the SHA-256 of
                             the extracted XML that the verdict describes.

The emitted document wraps that body together with ``content_sha256`` — the
SHA-256 of the *canonicalized* body. Canonical form is
``json.dumps(..., sort_keys=True, separators=(",", ":"))`` (UTF-8 encoded).

DETERMINISM IS THE PRODUCT. Identical input bytes + identical profile always
yield a byte-identical receipt and an identical content hash, on every run and
regardless of the file's path or the current time. There is no wall-clock
timestamp unless a caller passes ``issued_at`` explicitly — and when they do,
it becomes part of the hashed body (a different timestamp is, honestly, a
different receipt).

Standard library only (``hashlib``, ``json``).
"""

from __future__ import annotations

import hashlib
import io
import json

from . import __version__
from . import pdf_container
from .parser import NotWellFormed
from .validate import validate_file

#: Import-package / console-script name. The tool's identity in the receipt.
TOOL_NAME = "einvoice"

#: Version of the *receipt format itself* (bump only on a breaking layout
#: change), so a consumer can tell how to read an older receipt.
RECEIPT_FORMAT = "einvoice-conformance-receipt/1"

# Well-formedness failures are reported under the same id the CLI already uses
# (``cli.py`` prints "S-WF: input is not well-formed XML").
_WF_RULE_ID = "S-WF"

#: Value of ``container["kind"]`` for a Factur-X / ZUGFeRD PDF/A-3 container.
_CONTAINER_KIND_PDF = "pdf"

#: Value of ``container["hashed"]``: WHICH byte string ``input_sha256`` covers.
#: The only value emitted today — the container file exactly as handed to the
#: tool (see the "which subject" paragraph in :func:`build_receipt`).
_HASHED_CONTAINER_FILE = "container-file"


def canonical_json(obj):
    """Canonical serialization used for hashing AND for CLI output.

    Deterministic by construction: keys sorted, no insignificant whitespace.
    Returns a ``str`` (UTF-8 when encoded).
    """
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _sha256_hex(data):
    """Lowercase hex SHA-256 of ``data`` (bytes)."""
    return hashlib.sha256(data).hexdigest()


def _unsupported_container_reason(exc):
    """The tail of the S-WF message for a PDF whose container we cannot open.

    Wording is deliberately the same family the CLI already uses for the same
    condition ("unsupported container — could not extract embedded invoice
    XML: <detail>", cli._report_unsupported_container / report.py's
    ``unsupported-container`` token), so the surfaces name one failure one way.
    Derived only from the exception text, so it stays deterministic.
    """
    detail = str(exc)
    if detail.startswith("unsupported container:"):
        detail = detail[len("unsupported container:"):].strip()
    return ("unsupported container — could not extract embedded invoice XML: %s"
            % detail)


def build_receipt(path, profile="en16931", issued_at=None):
    """Validate ``path`` and return the full conformance-receipt dict.

    The returned dict is ``{"receipt": <body>, "content_sha256": <hex>}`` where
    ``content_sha256`` is the SHA-256 of the canonicalized ``body``. Reads the
    file's raw bytes for ``input_sha256`` and re-parses them through the normal
    validator, so a not-well-formed input yields a ``FAIL`` receipt (with an
    ``S-WF`` entry) rather than an exception — the receipt is still emitted.

    ``issued_at`` is optional and, when given, is copied verbatim into the
    hashed body. When ``None`` (the default) the receipt carries no timestamp
    and is fully deterministic.

    A Factur-X / ZUGFeRD PDF container is reduced to its embedded invoice XML
    first, so the receipt describes the INVOICE and not the wrapper — see the
    two decision paragraphs below.

    WHERE THE CONTAINER HOP LIVES (and the runner-up). The hop is HERE, inside
    ``build_receipt``, not at the CLI call site in ``cli.py``. A conformance
    receipt is the one artifact this product builds to be handed to somebody
    ELSE as proof, so the guarantee "the verdict describes the invoice you gave
    me" has to hold for whoever produces the receipt — the console script, an
    ERP importing ``einvoice.receipt``, ``receipt_json`` — not only for the one
    caller that happens to be our own ``main()``. The runner-up was the CLI call
    site (``cli.py``, where ``validate`` already extracts before grading): it
    has the smaller blast radius and it mirrors an existing shape, but it leaves
    ``build_receipt`` itself still sealing a falsehood for every direct caller,
    and the receipt module is exactly where "what did we actually grade?" has to
    be answered because it is the module that writes the answer down. Doing it
    here also lets the file be read ONCE — the bytes we hash are literally the
    bytes we extract from (``extract_invoice_xml_from_bytes``), so no second
    read can slip a different document between the hash and the verdict, which
    a call-site hop (hash in ``receipt.py``, extract in ``cli.py``) could not
    promise. Nothing in :mod:`einvoice.pdf_container` changes: this only CALLS
    the shipped zero-dependency extractor from an entry point that never did.
    ``einvoice.validate.validate_file`` has since grown the same hop (it
    extracts a container and grades the embedded XML too), so the extraction
    below is now belt-and-braces for the verdict — but it is still load-bearing
    for the RECEIPT, because only doing it here yields the
    ``embedded_xml_sha256`` the body records and the single read that ties the
    hashed bytes to the graded bytes.

    WHICH SUBJECT ``input_sha256`` HASHES (and the runner-up). It stays the
    SHA-256 of the FILE THE CALLER HANDED US — the PDF's own bytes — and the
    receipt now SAYS so: when extraction happened, the body carries
    ``container = {"kind": "pdf", "hashed": "container-file",
    "embedded_xml_sha256": <hex>}``. Reason: the artifact that travels between
    the two parties is the PDF. A counterparty who receives ``invoice.pdf`` +
    ``receipt.json`` can recompute ``sha256(invoice.pdf)`` with ``sha256sum``
    and nothing else; a hash of the embedded XML would be a hash of bytes they
    do not hold and cannot reproduce without running OUR extractor at OUR
    version, which would quietly move the receipt's trust root from "these
    bytes" to "our code". It also keeps the field's meaning identical for every
    receipt ever issued. The runner-up — hashing the extracted XML, i.e. the
    bytes actually graded — is the more literal answer to "what did you grade?"
    and was rejected only for that reproducibility reason; it is NOT discarded,
    it is recorded as ``container.embedded_xml_sha256``, so both subjects are in
    the receipt and neither is ambiguous. The key is absent for XML input, where
    file and graded document are the same bytes and there is nothing to
    disambiguate — which is also why every existing .xml receipt is
    byte-identical to before.
    """
    with open(path, "rb") as fh:
        raw = fh.read()
    input_sha256 = _sha256_hex(raw)

    # The document to grade, and (for a container) what we extracted from it.
    source = path
    container = None
    unsupported = None
    if pdf_container.looks_like_pdf(raw):
        try:
            embedded_xml = pdf_container.extract_invoice_xml_from_bytes(raw)
        except pdf_container.UnsupportedContainer as exc:
            # A container this engine cannot open (encrypted, no /EmbeddedFiles
            # name tree, cross-reference-stream layout, truncated, unknown
            # filter chain). It stays a FAIL receipt with a fatal entry — a
            # receipt is always emitted and a document we could not read is
            # never a pass. No new rule id and no new token is minted: "%PDF-"
            # bytes really are not well-formed XML, so the existing S-WF id is
            # accurate; only the MESSAGE is corrected to name the real reason
            # instead of an expat column number.
            unsupported = exc
        else:
            source = io.BytesIO(embedded_xml)
            container = {
                "kind": _CONTAINER_KIND_PDF,
                "hashed": _HASHED_CONTAINER_FILE,
                "embedded_xml_sha256": _sha256_hex(embedded_xml),
            }

    if unsupported is not None:
        well_formed = False
        verdict = "FAIL"
        failed_fatal = [{
            "rule": _WF_RULE_ID,
            "message": "input is not well-formed XML: %s"
                       % _unsupported_container_reason(unsupported),
        }]
    else:
        try:
            result = validate_file(source, profile=profile)
        except NotWellFormed as exc:
            # Plain XML input that does not parse — or a container that DID
            # open but carries ill-formed XML, in which case ``container`` is
            # set and the receipt says so.
            well_formed = False
            verdict = "FAIL"
            failed_fatal = [{
                "rule": _WF_RULE_ID,
                "message": "input is not well-formed XML: %s" % exc,
            }]
        else:
            well_formed = True
            verdict = "PASS" if result.ok else "FAIL"
            # Fatal rule ids (with messages) straight from Result.to_dict(), in
            # the validator's deterministic rule-evaluation order.
            failed_fatal = [
                {"rule": v["rule"], "message": v["message"]}
                for v in result.to_dict()["violations"]
                if v["severity"] == "fatal"
            ]

    body = {
        "format": RECEIPT_FORMAT,
        "tool": {"name": TOOL_NAME, "version": __version__},
        "profile": profile,
        "well_formed": well_formed,
        "verdict": verdict,
        "input_sha256": input_sha256,
        "failed_fatal_rules": failed_fatal,
    }
    if container is not None:
        body["container"] = container
    if issued_at is not None:
        body["issued_at"] = issued_at

    content_sha256 = _sha256_hex(canonical_json(body).encode("utf-8"))
    return {"receipt": body, "content_sha256": content_sha256}


def receipt_json(path, profile="en16931", issued_at=None):
    """Return the canonical JSON text of the receipt for ``path``.

    Byte-stable: identical input bytes + profile (+ ``issued_at``) always
    produce the exact same string.
    """
    return canonical_json(build_receipt(path, profile=profile, issued_at=issued_at))
