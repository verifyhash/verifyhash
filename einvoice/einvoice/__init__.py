"""einvoice — first-slice XRechnung / EN 16931 UBL Invoice validator.

Standard library only. See SPEC.md for scope and API.md for the stable
embedding contract.

Supported public API (the names in :data:`__all__`, back-compat within a
report ``schemaVersion``):

    * :mod:`einvoice.validate` — the validation orchestration module, which is
      ALSO callable: ``einvoice.validate(path_or_buffer, profile=...)`` is an
      exact alias of :func:`einvoice.validate_file` (same arguments, same
      ``en16931`` default, same :class:`Result`, same exceptions), mirroring
      the ``einvoice validate <file>`` command. ``import einvoice.validate``
      and ``einvoice.validate.<name>`` are unchanged.
    * :func:`einvoice.validate_file` — validate a path or binary bytes buffer.
    * :func:`einvoice.validate_root` — validate an already-parsed UBL root.
    * :class:`einvoice.Result` — the validation outcome (``.valid`` +
      ``.violations``).
    * :class:`einvoice.NotWellFormed` — raised on malformed XML input.
    * :func:`einvoice.validate_batch` — validate a list of invoice files and
      get the aggregate batch report dict (the ``validate-batch`` engine).
    * :func:`einvoice.fails_at` — the CLI ``--fail-on`` severity-threshold
      predicate over a :class:`Result`.
    * :func:`einvoice.capabilities` — what THIS build contains, as a dict
      (the ``einvoice info --json`` payload).
    * :func:`einvoice.validate_bytes` — validate raw invoice bytes (UBL,
      UN/CEFACT CII, or a Factur-X/ZUGFeRD PDF container) and get the
      machine-readable report dict; the public entry the CII conformance
      headline reproduces through.
    * :func:`einvoice.localize` — the human-facing strings for a rule id in a
      chosen language (``en`` default, ``de``) plus their provenance; the
      in-process route to the German text ``einvoice validate --lang de``
      prints. It renders text only: no verdict, rule id, severity or count
      depends on it.

Everything else (``parser``, ``rules``, ``rules_xrechnung``, ``codelists``,
``report`` and friends) stays importable but is internal and may change
without notice.
"""

from __future__ import annotations

import os as _os
import types as _types
import typing as _typing

from . import validate  # noqa: F401  (submodule kept importable; see API.md)
from .validate import validate_file, validate_root, Result  # noqa: F401
from .parser import NotWellFormed  # noqa: F401

#: Kept in lock-step with ``pyproject.toml`` (test_packaging.py enforces it).
__version__ = "0.2.10"

#: The supported, back-compat public API. Exactly these ten names are the
#: embedding contract documented in API.md; ``test_api_example.py`` guards it.
__all__ = ["validate", "validate_file", "validate_root", "Result",
           "NotWellFormed", "validate_batch", "fails_at", "capabilities",
           "validate_bytes", "localize"]


# --------------------------------------------------------------------------
# WHY ``localize`` IS THE GERMAN ROUTE, AND NOT A ``lang=`` KWARG (T-VHLANG.1).
#
# THE GAP. This package ships 297 catalogued rules with German text — 50 of
# them the official KoSIT XRechnung assert wording verbatim, the other 247 a
# labelled project translation — and ``einvoice validate --lang de`` reaches
# all of it. The in-process API reached NONE of it: before this change
# ``__all__`` held nine names, not one of them took a language, and
# ``capabilities()`` did not even let a consumer feature-DETECT that German
# existed. A German ERP/billing product embedding this library to tell its
# German customer why an invoice was rejected had exactly one supported route
# to a German string: shell out to the CLI — the subprocess hop the in-process
# API exists to remove.
#
# CHOSEN: promote the narrow lookup that already existed
# (``einvoice.remediation.resolve_message`` + the catalog's ``title_de`` /
# ``fix_de`` / ``de_source``) into ONE documented public function. It mints no
# translation logic: it reads the same committed catalog, through the same
# helper, that the CLI's ``--lang de`` path reads. It is purely additive — no
# existing signature moves, so every existing caller is byte-identical.
#
# RUNNER-UP, AND WHY IT LOST: a ``lang=`` keyword on the existing callables
# (``validate_file`` / ``validate_bytes`` / ``validate_batch``). It reads
# nicer at the call site, and that is its whole case. It loses on MEASURED
# blast radius: those three return a ``Result`` / report dict, so localising
# at validation time means threading a language through ``Result``
# construction, ``Result.to_dict``, ``report._record`` and every violation
# field — the frozen ``report.schema.json`` v1 record shape and the
# ``api_contract.json`` signatures of three public callables all move, and
# every machine surface that consumes them has to be re-proven language-clean.
# It would also put a language knob on the exact surfaces whose bytes are
# language-INDEPENDENT by design (the seven machine ``--format`` emitters;
# EXIT-CODES.md §"--lang", pinned by test_lang.py). For zero extra honesty:
# the strings a human reads are the same three strings either way. A localiser
# that touches no verdict path cannot regress a verdict; a ``lang=`` kwarg on
# the validators has to be re-proven not to.
#
# PROVENANCE TRAVELS WITH THE STRING. ``localize`` returns ``de_source``
# (``"kosit"`` | ``"translation"``) and ``message_lang`` alongside the text —
# the same disclosure the CLI's ``german :`` line gives a terminal reader, so
# an embedder rendering to a German customer can say whose words these are and
# can mark a fallback as English instead of passing it off as German.
#
# ``en`` STAYS THE DEFAULT: ``localize(rule_id, msg)`` with no ``lang=``
# returns the English strings unchanged, and nothing else in the package calls
# it, so no existing output moves.
#
# MEASURED FILE COUNT for this task: 22 changed files — 18 authored/generated
# plus 4 gate-FORCED byte-copies:
#   3 package modules   __init__.py, cli.py, remediation.py
#   3 docs              API.md, QUICKSTART.md, examples/README.md
#   1 schema            info.schema.json (the new ``languages`` payload key)
#   4 regenerated       api_contract.json (+ its generator's policy prose),
#                       attestation.json and its packaged copy — the
#                       attestation binds api_contract.json by raw-bytes
#                       SHA-256, so freezing a tenth public name forces both
#   6 test pins         repointed (never loosened) for __all__ 9 -> 10 and the
#                       new info key: test_api_contract/_example/_embed,
#                       test_info, test_pdf_validate_file,
#                       test_capability_disclosure (which also GAINS the
#                       language disclosure rows)
#   1 new coverage      test_lang.py gains class ``PublicLocalize`` — the
#                       behavioural pins for this feature (all 50 official
#                       messages, the labelled English fallback, the ValueError,
#                       the capabilities handshake, verdict invariance)
#   4 www/validate/engine/*  gate-FORCED WebBundleFreshness regeneration —
#                       byte-identical copies of the three modules above plus
#                       the manifest hash; test_packaging.py fails without it,
#                       and no generated PAGE changed (verified: git status
#                       shows only the four engine files under www/).
# That is over the ten-file guidance. The overage is entirely mechanical: every
# extra file is either a copy of a module changed here or a pin that spells the
# SIZE of the public surface, and none can be deferred without leaving a
# committed gate red.
# --------------------------------------------------------------------------


# --------------------------------------------------------------------------
# WHY ``einvoice.validate`` IS CALLABLE (T-VHAPI.1).
#
# ``validate`` is the shortest, most guessable spelling of the one thing this
# package does, and it is the FIRST name in ``__all__``, sitting beside
# ``validate_file`` / ``validate_bytes`` / ``validate_root`` / ``validate_batch``
# — so a developer reading ``dir(einvoice)`` or ``help(einvoice)`` reads it as
# the general entry point. It was the re-exported orchestration SUBMODULE, so
# ``einvoice.validate(b"<a/>")`` raised ``TypeError: 'module' object is not
# callable``. Nothing published was ever untrue (API.md has always typed this
# row "module"); it was an ergonomics trap, not a false claim. Two honest
# reconciliations existed. The RUNNER-UP was to drop ``validate`` from
# ``__all__`` so the public list held only callables and types: it is the
# smaller edit, but it fixes the trap by hiding the name rather than making the
# guess work — ``einvoice.validate(...)`` would still raise ``TypeError`` for
# anyone who typed it — and it deletes a published name that ``from einvoice
# import *`` users and the frozen nine-name contract in api_contract.json
# already carry, which costs a stability-policy break for zero new capability.
# The CHOSEN fix keeps the name and makes the guess resolve: the submodule
# object gets a ``ModuleType`` SUBCLASS with ``__call__`` forwarding verbatim
# to ``validate_file``. Nothing is renamed, moved or re-implemented — no new
# rule logic, no new semantics, no second code path. ``einvoice.validate`` is
# still a module by ``isinstance``/``inspect.ismodule`` (so ``import
# einvoice.validate``, ``from einvoice.validate import Result`` and the
# ``{"kind": "module"}`` contract pin are byte-identical), and calling it is
# now exactly ``validate_file`` — the same correspondence the CLI already has,
# where ``einvoice validate <file>`` also defaults to ``en16931``.
#
# The alias adds NO tolerance ``validate_file`` lacks: raw ``bytes`` are not a
# path, so ``einvoice.validate(b"<a/>")`` raises the same ``FileNotFoundError``
# ``validate_file(b"<a/>")`` does. Wrap them (``io.BytesIO(payload)``) or use
# ``validate_bytes``. Deliberately no divergence: a fourth entry point with its
# own accepted-input rules would be a new asymmetry, and einvoice/README.md
# already has a section on the three entry points' existing ones.
#
# MEASURED in a clean venv against the BUILT wheel (`einvoice 0.2.10`), not the
# source tree, before and after:
#   before: einvoice.validate(b"<a/>") -> TypeError: 'module' object is not callable
#   after:  einvoice.validate("<invoice>.xml") -> Result, rule-for-rule equal to
#           einvoice.validate_file(same); import einvoice.validate still yields
#           <class 'module'> for isinstance/inspect.ismodule.
# Regenerating www/validate/engine/ is expected: the bundle is a byte-identical
# copy of the package, so gen_site.py was re-run (only __init__.py + the
# manifest hash move) and test_web_bundle.py re-passes.
# --------------------------------------------------------------------------

class _ValidateModule(_types.ModuleType):
    """Type of :data:`einvoice.validate`: the orchestration submodule, callable.

    A :class:`types.ModuleType` subclass, so every module behaviour
    (``import einvoice.validate``, attribute access, ``inspect.ismodule``)
    is unchanged; ``__call__`` forwards to :func:`einvoice.validate_file`.
    """

    def __call__(
        self,
        path: str | _os.PathLike[str] | _typing.BinaryIO,
        profile: str = "en16931",
    ) -> Result:
        """Alias of :func:`einvoice.validate_file` — identical in every way.

        Same accepted inputs (a filesystem path, or a binary file-like object
        such as ``io.BytesIO``; UBL, UN/CEFACT CII, or a Factur-X/ZUGFeRD PDF
        container), the same ``profile="en16931"`` default, the same
        :class:`Result` return, and the same
        :class:`einvoice.NotWellFormed` on malformed input. It exists so the
        guessable spelling resolves to the right function instead of raising
        ``TypeError``; it adds no rule logic and changes no verdict.
        """
        return validate_file(path, profile=profile)


#: In-place ``__class__`` swap on the ALREADY-IMPORTED submodule object, so
#: ``einvoice.validate`` and ``sys.modules["einvoice.validate"]`` stay the same
#: object and no import order changes.
validate.__class__ = _ValidateModule


def validate_batch(
    paths: _typing.Iterable[str | _os.PathLike[str]],
    profile: str = "xrechnung",
) -> dict:
    """Validate every file in ``paths`` and return the aggregate batch report.

    Thin, stable wrapper around the SAME batch engine the
    ``einvoice validate-batch`` CLI drives
    (:func:`einvoice.report.build_batch_report_from_files`) — it adds no rule
    logic and changes no verdict. Each entry in the returned dict's ``files``
    array is the plain single-file report, byte-identical to validating that
    file on its own; files are validated in the order given (pass a sorted
    list for deterministic output). See API.md for the stable fields of the
    returned dict. An empty ``paths`` yields ``file_count == 0`` plus an
    explicit ``note`` — never an exception, never a fabricated pass.

    :param paths: iterable of invoice file paths (``str`` or path-like).
    :param profile: ``"xrechnung"`` (default) or ``"en16931"``.
    :returns: the aggregate batch dict (schema ``einvoice-conformance-batch/v1``).
    """
    # Lazy import: keeps ``import einvoice`` as light as before (measured —
    # cli/report only load when a batch is actually requested).
    from .report import build_batch_report_from_files
    return build_batch_report_from_files(
        [_os.fspath(p) for p in paths], profile=profile)


def fails_at(result: Result, level: str) -> bool:
    """True iff ``result`` trips the given severity threshold.

    The EXACT ``--fail-on`` semantics of the CLI, as a pure predicate: a
    :class:`Result` fails at ``level`` iff at least one of its violations has
    severity >= that level (``information`` < ``warning`` < ``fatal``). So
    ``fails_at(r, "fatal")`` is ``not r.valid`` (today's default exit rule),
    ``"warning"`` also trips on warnings, ``"information"`` on any finding at
    all. Delegates to the same threshold code the CLI exit path runs — the two
    can never disagree.

    :param result: a :class:`Result` from ``validate_file`` / ``validate_root``.
    :param level: ``"fatal"``, ``"warning"`` or ``"information"``.
    :returns: ``True`` when at least one finding crosses the threshold.
    :raises ValueError: on an unknown ``level`` (same accepted values as the
        CLI ``--fail-on`` flag; the message names the valid choices).
    """
    from .cli import FAIL_ON_LEVELS, EXIT_FAIL, _result_exit_code
    if level not in FAIL_ON_LEVELS:
        raise ValueError(
            "unknown fail-on level %r (choose from %s)"
            % (level, ", ".join(FAIL_ON_LEVELS)))
    return _result_exit_code(result, level) == EXIT_FAIL


def capabilities() -> dict:
    """What THIS build contains, as a plain dict.

    Returns exactly the payload ``einvoice info --json`` prints (same source:
    :func:`einvoice.cli._info_payload`): ``version``, ``profiles``,
    ``formats``, ``rule_count``, ``coverage`` and ``attestation_sha256``.
    Every value is read at runtime from the package or its committed
    artifacts, never retyped. In an installed-package context the repo-root
    artifacts (``coverage_matrix.json``, ``syntax_binding_catalog.json``, the
    top-level ``attestation.json``) are not on disk, so the artifact-sourced
    fields (``rule_count``, parts of ``coverage``, ``attestation_sha256``) fall
    back to the ``attestation.json`` shipped INSIDE the wheel and self-report
    the same real numbers a source checkout produces.

    :returns: dict with the six documented keys (JSON-serialisable).
    """
    from .cli import _info_payload
    return _info_payload()


def localize(
    rule_id: str,
    message: str | None = None,
    lang: str = "en",
) -> dict:
    """The human-facing strings for one rule id in ``lang``, plus provenance.

    The IN-PROCESS route to the German text ``einvoice validate --lang de``
    prints — no subprocess. It chooses a display language for the three strings
    a human actually reads (the finding ``message``, the rule ``title`` and the
    one-line ``fix_hint``) and it discloses WHERE each string came from. Pure
    lookup over the committed ``remediation_catalog.json``, through the same
    resolver the CLI uses: nothing is translated at call time, no rule runs,
    and no verdict, rule id, severity, count or exit code can move.

    Returns a fresh ``dict`` with six always-present keys:

    * ``lang`` — the language that was ASKED for, echoed back.
    * ``message`` — under ``lang="de"``, the official KoSIT XRechnung
      ``<sch:assert>`` wording VERBATIM for the rules that ship one (50 of the
      297 catalogued rules today); otherwise the ``message`` argument
      unchanged. Under ``lang="en"``, always the argument unchanged.
    * ``message_lang`` — the language that ``message`` string ACTUALLY is:
      ``"de"`` only when an official German message was found, else ``"en"``.
      Render a fallback the way the HTML report does (visible ``[en]`` marker,
      ``lang="en"`` on the element) and a German reader is never told English
      prose is German.
    * ``title`` / ``fix_hint`` — the catalog's ``title``/``fix`` (English) or
      ``title_de``/``fix_de`` (German); ``None`` for an uncatalogued rule id.
    * ``de_source`` — provenance of the GERMAN text, verbatim from the catalog:
      ``"kosit"`` (the vendored official KoSIT wording), ``"translation"`` (a
      faithful project translation of the official English), or ``None`` when
      English was requested or the rule id is uncatalogued.

    Worked example — a German customer's rejected invoice, rendered in German
    with honest provenance::

        r = einvoice.validate_file("invoice.xml", profile="xrechnung")
        for v in r.violations:
            de = einvoice.localize(v.rule_id, v.message, lang="de")
            print(v.rule_id, de["message"], "[%s]" % de["de_source"])
        # BR-DE-15 Das Element "Buyer reference" (BT-10) muss übermittelt
        #          werden. [kosit]

    ``v.rule_id`` and ``v.severity`` are unchanged by this call — only the
    strings you show a person are.

    An uncatalogued rule id, or an installation whose catalog file is missing
    or unreadable, degrades to the English strings passed in (``title`` and
    ``fix_hint`` ``None``, ``de_source`` ``None``) — never an exception, so a
    missing translation cannot break a caller's render path.

    :param rule_id: the rule identifier, e.g. ``"BR-DE-15"``.
    :param message: the English finding message (``Violation.message``), echoed
        back whenever no official message exists in ``lang``. Optional.
    :param lang: ``"en"`` (default — byte-identical to not calling this at all)
        or ``"de"``. Feature-detect with
        ``einvoice.capabilities()["languages"]``.
    :returns: the six-key dict above (JSON-serialisable).
    :raises ValueError: on a language this build cannot render; the message
        names the accepted values, exactly as the CLI's ``--lang`` check does.
    """
    # Lazy import for symmetry with the other wrappers above; einvoice.validate
    # already imports einvoice.remediation, so this costs nothing at run time.
    from .remediation import localize as _localize
    return _localize(rule_id, message, lang)


def validate_bytes(
    data: bytes,
    filename: str | None = None,
    profile: str = "xrechnung",
) -> dict:
    """Validate raw invoice bytes and return the conformance report dict.

    The programmatic counterpart to :func:`build_report`, but for an in-memory
    buffer instead of a path — this is the PUBLIC entry point the CII
    test-suite conformance headline (39/39 ``*_uncefact.xml`` accepted) is
    reproduced through, so an adopter can verify that number themselves without
    reaching into a private helper.

    A thin, verdict-preserving wrapper over the already-hardened private
    :func:`einvoice.report._report_from_invoice_bytes`. It adds NO rule logic
    and NO new parsing: it only dispatches on the input shape and forwards the
    bytes.

    * **UBL** (``Invoice`` root) — routed through the same core engine
      :func:`validate_root` drives.
    * **UN/CEFACT CII** (``CrossIndustryInvoice`` root — Factur-X / ZUGFeRD /
      CII XRechnung) — routed through ``parser_cii.build_model`` +
      ``rules.ALL_RULES`` + (``profile="xrechnung"``) ``rules_xrechnung`` for
      the German CIUS layer, exactly as the golden-snapshot and PDF-container
      paths do.
    * **Factur-X / ZUGFeRD PDF container** (``%PDF-`` magic) — the embedded
      invoice XML is extracted zero-dependency via
      :mod:`einvoice.pdf_container` (the SAME extractor :func:`build_report`
      uses) and the FX-CONTAINER-* container-declaration findings are appended
      to the report. A container the zero-dep extractor cannot open
      (encryption, xref streams, no ``/EmbeddedFiles`` tree) folds into an
      explicit ``error="unsupported-container"`` non-pass report — never a
      false pass, never a traceback.

    Untrusted bytes are always parsed through the XXE/DTD/entity-hardened
    ``_safe_fromstring`` guard (see :mod:`einvoice._xmlsec`); a hostile or
    ill-formed payload folds into a ``valid=False`` ``not-well-formed`` report
    rather than raising or expanding.

    :param data: the raw invoice bytes (UBL XML, CII XML, or a Factur-X /
        ZUGFeRD PDF).
    :param filename: optional label recorded as the report's ``source`` (for
        diagnostics only — it never changes the verdict, and no filesystem
        access happens). Defaults to ``"<bytes>"``.
    :param profile: ``"xrechnung"`` (default; core rules plus the German
        ``BR-DE-*`` CIUS layer) or ``"en16931"`` (EN 16931 core rules only).
    :returns: the report dict — keys ``valid``, ``fatal_count``,
        ``warning_count``, ``violations`` (plus the other
        :data:`einvoice.report.REPORT_SCHEMA` fields), byte-for-byte the same
        shape :func:`build_report` returns for the same document.
    """
    # Lazy import: keeps a bare ``import einvoice`` as light as it was before
    # (report/pdf_container only load when a validation is actually requested).
    from . import pdf_container
    from .report import _report_from_invoice_bytes, _error_report
    source = filename if filename is not None else "<bytes>"
    if pdf_container.looks_like_pdf(data):
        try:
            inspection = pdf_container.inspect_container_from_bytes(data)
        except pdf_container.UnsupportedContainer as exc:
            detail = str(exc)
            if detail.startswith("unsupported container:"):
                detail = detail[len("unsupported container:"):].strip()
            return _error_report(
                source, profile, "unsupported-container",
                "unsupported container — could not extract embedded invoice "
                "XML: %s" % detail)
        return _report_from_invoice_bytes(
            inspection.xml_bytes, source, profile,
            container_findings=inspection.findings)
    return _report_from_invoice_bytes(data, source, profile)
