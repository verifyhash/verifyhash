"""Command-line interface for the einvoice validator.

Usage:
    einvoice validate <invoice.xml|invoice.pdf|-> [--json] [--format=<fmt>] [--quiet] [--profile=en16931|xrechnung] [--lang=en|de]
    einvoice validate-batch <dir|glob> [--json] [--format=<fmt>] [--quiet] [--profile=en16931|xrechnung] [--lang=en|de]
    einvoice --explain <RULE-ID> [--lang=en|de]
    einvoice receipt  <invoice.xml> [--profile=en16931|xrechnung] [--issued-at=<value>]
    einvoice receipt  --verify <receipt.json>
    einvoice info [--json]
    einvoice --show-config
    einvoice --version

(also reachable as ``python3 -m einvoice ...`` and, from a source checkout,
``python3 einvoice.py ...`` — all three are the same entry point.)

Global flags:
    --version  print the packaged ``einvoice.__version__`` and exit 0. Takes
               precedence over everything else — no subcommand or file needed.
    --show-config
               READ-ONLY observability dry run: resolve the EFFECTIVE
               ``format`` / ``fail-on`` / ``lang`` / ``profile`` exactly as a real
               ``validate`` run would (explicit flag > config file > built-in
               default) and print each with its SOURCE — one of ``flag`` / the
               config filename (``.einvoice.toml`` | ``pyproject.toml``) /
               ``default`` — then exit 0. Reads NO input file and runs NO
               validation; like ``info`` it writes only stdout, nothing on
               stderr on success. A misconfigured file still errors (exit 2)
               with the same message a real run would give — the resolution and
               vocabulary checks are shared, not re-implemented. Purely
               additive: an ordinary ``validate`` run with the flag absent is
               byte-identical to today.
    --fail-on  OPT-IN exit-code severity threshold for ``validate`` /
               ``validate-batch`` (accepts ``--fail-on X`` and ``--fail-on=X``):
               choose which finding severity trips exit code 1. This is a pure
               POST-validation exit-code knob — it changes NEITHER the findings,
               the validation logic, the ``--json`` payload nor the human
               summary text; ONLY the process exit code. Values:
                 ``fatal``        (DEFAULT — exit 1 iff >=1 fatal finding; this
                                  is byte-identical to today, so OMITTING the
                                  flag is exactly the historical contract and
                                  the change is NON-BREAKING);
                 ``warning``      exit 1 iff >=1 fatal OR >=1 warning finding;
                 ``information``  strict: exit 1 iff >=1 finding of ANY severity.
               The threshold is measured over the validation findings (a
               Violation's ``severity``); it never affects the ``receipt``
               subcommand, and an invalid value is a usage error (exit 2). For
               ``validate-batch`` it is applied across the aggregate: exit 1 if
               ANY file crosses the chosen threshold; the parse-only ``3`` rule
               (some file only errored, none crossed) is left intact.
    --format   select the OUTPUT SHAPE of ``validate`` / ``validate-batch``
               (accepts ``--format X`` and ``--format=X``). The vocabulary is
               ``einvoice.report.REPORT_FORMATS`` — the identical nine names
               ``einvoice info`` advertises and ``einvoice.capabilities()``
               returns, read from that registry rather than a second list, so a
               newly registered emitter is reachable here the same day:
                 ``text``   the human summary — the DEFAULT, unchanged;
                 ``json``   an EXACT alias for ``--json`` (same code path, so
                            byte-identical output; no drift is possible);
                 ``junit`` / ``sarif`` / ``gitlab`` / ``github`` / ``azure`` /
                 ``html`` / ``badge``
                            rendered by ``einvoice.report.render_report`` — the
                            SAME single emitter dispatch
                            ``python3 -m einvoice.report --format <fmt>`` uses,
                            not a copy, so the bytes agree by construction.
               MEASURED gap this closes (T-VHERG.4): ``info``/``capabilities()``
               advertised all nine formats while the console script accepted
               none of them, so seven of the nine were unreachable from the one
               binary ``pip install`` puts on an adopter's PATH — the SARIF file
               GitHub code scanning wants most of all among them.
               The verdict and the EXIT CODE are unaffected: the delegated
               formats are graded by THIS subcommand's rules (profile default
               ``en16931``, ``--profile``/``--fail-on`` honoured, syntax-binding
               findings non-blocking exactly as in the text/JSON forms) — the
               report module's own ``xrechnung`` default never leaks in.
               ``validate-batch`` accepts the aggregate-capable subset
               (``einvoice.report.BATCH_FORMATS``: json, junit, text); the other
               six describe ONE invoice, so asking for them on a directory is an
               actionable usage error (2) naming the per-file command instead of
               inventing an aggregate shape. An unknown name is a usage error
               (2) listing the valid ones; ``--format`` together with ``--json``,
               or twice with conflicting values, is likewise a usage error (2)
               rather than a silent last-wins surprise. ``--quiet`` only
               suppresses the human summary, so it never changes a format body
               (identical to how it behaves with ``--json`` today). ``--lang``
               reaches the two HUMAN formats — ``html`` and ``text``, the
               members of ``einvoice.report.LOCALISED_FORMATS`` — and NOTHING
               else: the seven machine bodies named in
               ``einvoice.report.LANGUAGE_NEUTRAL_FORMATS`` (json, junit, sarif,
               gitlab, github, azure, badge) are byte-identical with and without
               ``--lang de``: their consumers key on the rule id, and the
               ``json`` document is DIFFED by ``--baseline`` on a key that
               includes the message, so localising it would score every finding
               as resolved-plus-new on a locale change.
    --lang     language of HUMAN-facing text only: ``en`` (default, unchanged
               behaviour) or ``de``. Honoured on ``validate``,
               ``validate-batch`` and ``--explain`` — on ``validate-batch`` it
               translates the message on each finding line of the ``text``
               summary, through the same resolver the single-file command uses,
               and leaves every verdict, count and machine format untouched.
               Under ``de`` a violated rule that carries an
               OFFICIAL German message (the BR-DE family, whose vendored KoSIT
               XRechnung ``<sch:assert>`` text is German) is shown with that
               verbatim German string; every other rule keeps its English
               message. It applies to the terminal summary AND to the two human
               report formats: ``--format html`` renders a German document —
               German title, headings, banner and labels, and ``<html
               lang="de">`` so the declaration matches the content — while
               ``--format text`` swaps the message on each finding line. A
               finding whose rule has NO official German text stays English and
               is marked ``[en]`` in the HTML; that fallback is about the assert
               MESSAGE only — the German rule title and ``Behebung`` fix hint
               still render, on all 297 catalogued rules, with ``de_source``
               recording per rule whether that German is official KoSIT wording
               or a project translation. On ``--explain`` the block additionally
               swaps in the catalog's ``title_de`` / ``fix_de`` and prints a
               ``german`` line naming the provenance of what it just showed
               (official KoSIT text vs. project-authored translation) — see
               EXIT-CODES.md for the measured coverage. ``--lang`` never affects
               ``--json`` output, any machine format body (see ``--format``),
               rule ids, severities or which rules fire — only displayed text,
               and nothing is translated at run time: every German byte is a
               string already committed in ``remediation_catalog.json``.

Config file (opt-in defaults — see ``einvoice/config.py``):
    A ``.einvoice.toml`` in the current working directory, else a
    ``[tool.einvoice]`` table in ``./pyproject.toml`` (``.einvoice.toml``
    WINS when both exist), may set DEFAULTS for exactly three keys:
    ``format`` (``text``|``json`` — ``json`` is as if ``--json`` were
    passed), ``fail-on`` and ``lang``. Precedence: explicit CLI flag >
    config file > built-in default. Resolution happens ONCE at arg-parse
    level (below), so ``validate`` and ``validate-batch`` behave
    identically. An unknown key or non-string value is an actionable usage
    error (exit 2) naming the key and the accepted set; an invalid VALUE
    for a recognized key flows through the SAME vocabulary checks a bad
    flag hits — one shared error path, nothing silently swallowed. With no
    config file present, behavior is byte-identical to a build without
    this feature.

Subcommands:
    validate   report conformance (human summary, or --json full result).
               A source of ``-`` reads the invoice XML from stdin (the bytes
               are staged to a temp file and validated through the identical
               DTD/XXE/resource-hardened parser — the hardening is NOT relaxed
               for stdin). ``--quiet`` suppresses the human PASS/FAIL/warnings
               summary on stdout without changing the exit code; when combined
               with --json the JSON is still emitted (quiet only silences the
               human summary). --quiet has no effect on ``receipt``.
    validate-batch
               validate a WHOLE BATCH of invoices in one run. The argument is
               EITHER a directory (every ``*.xml`` / ``*.pdf`` invoice file
               under it, recursively, dotfiles skipped) OR a shell-style glob
               (e.g. ``invoices/*.xml`` or ``**/*.xml`` for a recursive match).
               Every file is validated through the SAME DTD/XXE/resource-
               hardened parser and rule engine ``validate`` uses — a hostile
               DOCTYPE/entity file is reported as an ERROR (never parsed, never
               aborts the batch). The directory and glob forms produce
               byte-identical aggregate counts over the same file set. This
               subcommand REUSES the batch engine in ``einvoice.report``
               (build_batch_report / build_batch_report_from_files /
               batch_exit_code / build_batch_text) verbatim — it re-implements
               no aggregation or rule logic; see that module for the aggregate
               ``einvoice-conformance-batch/v1`` schema. Prints a per-file
               PASS/FAIL/ERROR line that NAMES the rule ids behind its counts
               (``[fatal] BR-DE-2: ...``, every severity, capped by
               ``einvoice.report._BATCH_RULE_LIST_CAP`` with an explicit
               "N more not shown" disclosure), then the aggregate tally, a
               'most violated rules' block (rule id + how many files it broke,
               same cap) and ONE ``einvoice --explain <RULE-ID>`` line whose id
               is taken from a rule this run actually violated — never a
               hard-coded example. With --json the aggregate batch dict is
               emitted instead, byte-unchanged. ``--quiet`` suppresses the
               human summary but preserves the exit code (and still emits the
               JSON when --json is set). A zero-match glob / empty directory is
               reported honestly as ``file_count: 0`` with a note, exit 0 — not
               a traceback. Exit code (the report.py precedence, fatal outranks
               parse): 0 when every file passes, 1 if ANY file has a fatal
               violation, 3 if some file only errored (not-well-formed /
               unsupported container) and none had a fatal.
    info       READ-ONLY build introspection: print what THIS build contains —
               package version, profiles, report format names, implemented
               business-rule count, the frozen syntax-binding coverage
               headline, and the attestation content hash. Takes no input
               file, validates nothing, always exits 0 (or 2 on extra
               arguments). Every value is read at runtime from the package
               itself or its committed artifacts (export/rules.json,
               attestation.json, the syntax-binding catalog) — nothing is
               hardcoded. ``--json`` emits one sorted-keys JSON object
               instead of the human ``key: value`` lines.
    receipt    emit a CANONICAL, DETERMINISTIC JSON conformance receipt: a
               byte-stable attestation of the outcome (tool+version, profile,
               verdict, failed fatal rule ids, input-document SHA-256, and a
               SHA-256 content hash of the receipt body). Re-running on the
               same bytes yields byte-identical output — the tamper-evidence
               bridge. See ``einvoice/receipt.py``.
               ``receipt --verify <receipt.json> [--json]`` is the symmetric
               CHECK: it re-hashes an existing receipt's canonical body (reusing
               the very canonicalizer that built it) and compares to the stored
               ``content_sha256`` — prints ``VERIFIED`` (exit 0) on a match,
               ``TAMPERED`` (exit 1) when the body no longer matches its hash,
               and a usage error (exit 2) on a non-JSON / non-receipt file. It
               validates nothing and changes no verdict. With ``--json`` it
               emits one sorted-keys JSON object (``verdict`` / ``match`` /
               ``recomputed`` / ``stored`` / ``path`` / ``display_path``)
               instead of the human lines; the exit code is unchanged, and the
               usage-error leg still emits only its ``error:`` stderr line.
               ``receipt --issued-at <value>`` (or ``--issued-at=<value>``)
               records a CALLER-SUPPLIED grading timestamp as the optional
               ``issued_at`` body field. The tool never invents one and never
               reads a clock: the value is whatever the caller passes (e.g. the
               CI job's own recorded start time), which is exactly what makes it
               checkable by the recipient. It is hashed into the body like every
               other field, so it changes ``content_sha256``; omit the flag and
               the receipt is byte-identical to before, with no ``issued_at``
               key at all. Valid only when BUILDING a receipt — a usage error
               (exit 2) on any other subcommand and alongside ``--verify``.

Profiles:
    en16931 (default)  the EN 16931 core business rules
    xrechnung          core rules PLUS the German national CIUS layer
                       (BR-DE-*). Warnings/information are reported, but only
                       *fatal* violations make the invoice invalid (exit 1) —
                       the official Schematron ``flag`` semantics.

Exit codes (stable contract):
    0  the invoice passes every implemented fatal rule (``validate-batch``:
       every file passed, or the directory/glob matched no invoice files)
    1  at least one implemented fatal rule failed (``validate-batch``: ANY file
       has a fatal violation — fatal outranks a parse error)
    2  usage error — bad argv, or an OS-level input problem on the single-file
       subcommands: the named path is nonexistent, unreadable (e.g. a
       permission-denied open), a directory, or a dangling symlink; also
       ``validate -`` when stdin is closed/unreadable. Each prints one
       actionable ``error: ...`` line naming the path and the reason —
       never a traceback (see EXIT-CODES.md).
    3  input is not well-formed XML / parse error (``validate`` only; the
       ``receipt`` subcommand folds this into a FAIL receipt, exit 1;
       ``validate-batch`` returns 3 when some file only errored — not-well-
       formed / unsupported container — and no file had a fatal)
  141  broken pipe — the stdout consumer closed early (``... | head``, a dying
       ``jq``); 128+SIGPIPE, the shell convention. The CLI exits quietly with
       no traceback and writes nothing further; the verdict for that run is
       simply unavailable (the reader walked away). Purely additive — codes
       0/1/2/3 are untouched.
  130  interrupted — SIGINT / Ctrl-C aborted the run mid-validation;
       128+SIGINT, the shell convention. Quiet exit: no traceback, nothing
       further written, and the ``validate -`` stdin temp file is cleaned up
       (KeyboardInterrupt propagates through the cleanup ``finally`` before
       being caught at the entry point). Purely additive.
  143  terminated — SIGTERM aborted the run; 128+SIGTERM, the shell
       convention. The entry point converts the signal into an exception so
       the SAME temp-file cleanup runs (default signal death skips ``finally``
       and measurably leaked a stray ``einvoice-stdin-*.xml``), then exits
       quietly with this code. Purely additive.

Default output on failure: a headline detailing one fatal violation (its rule
id, a human message, the offending element and the two remediation routes),
then the total finding count and EVERY other rule the run violated, one
indented ``[severity] RULE: message`` line each, capped at
``_NON_FATAL_LIST_CAP`` with an explicit "N more not shown" line when a
document exceeds it. With --json, the full result (all violations, each with
its severity and every structured field) is emitted.

Standard library only.
"""

import glob
import io
import json
import os
import signal
import sys
import tempfile

from . import __version__
from .validate import validate_file, PROFILES, _severity
from .parser import NotWellFormed, parse_file
from .receipt import build_receipt, canonical_json, _sha256_hex
from .report import (
    syntax_binding_section, envelope_metadata,
    profile_notice_for_root, PROFILE_NOTICE_KEY,
    build_batch_report, build_batch_report_from_files,
    batch_exit_code, build_batch_text,
    REPORT_FORMATS, BATCH_FORMATS,
    rule_page_url,
    _position_suffix,
    _insertion_point_suffix,
)
from .remediation import resolve_message, SUPPORTED_LANGS, entry_for
from .config import load_config_with_source, ConfigError
from . import pdf_container
from .pdf_container import is_pdf_file

#: The ONE program token this CLI teaches — the name of the console script
#: ``pyproject.toml`` installs on a user's PATH (``[project.scripts] einvoice``).
#: EVERYTHING the tool tells a user to TYPE is built from this constant: the
#: :data:`USAGE` synopsis below and the wrong-file-type hint in :func:`_main`.
#: They therefore cannot drift apart, and neither can advertise a program name
#: this package does not install.
#:
#: MEASURED defect this exists to prevent (T-VHUX2.3, reproduced 2026-07-25):
#: ``einvoice validate <not-xml>`` answered with a hint that routed the user to
#: ``python3 -m einvoice.report <invoice.pdf>`` for the Factur-X/ZUGFeRD
#: PDF-container capability — a capability ``einvoice validate`` has owned
#: NATIVELY since T-VHERG.4/.5 (``einvoice validate corpus/pdf/facturx-valid.pdf``
#: exits 0 with a PASS line). The single binary the project puts on a stranger's
#: PATH was underclaiming itself and sending first-run users to a longer command
#: they did not need. ``test_cli_command_primacy.py`` is the standing guard: it
#: asserts the hint's program token is THIS constant (imported, never re-spelled)
#: and it EXECUTES the command the hint teaches.
#:
#: This is NOT a blanket ban on naming the sibling entry point. ``python3 -m
#: einvoice.report`` is real and still genuinely owns ``--baseline`` /
#: ``--pretty`` / explicit recursion, so the :data:`HELP` epilogue keeps its
#: pointer — a true pointer to a capability this CLI does not have is help, not
#: misdirection. What was wrong was pointing there for something this CLI does.
PROG = "einvoice"

#: Built from :data:`PROG`; the rendered bytes are pinned by
#: ``test_cli_help.py`` (the help constant must equal what ``--help`` prints).
USAGE = ("usage: %(p)s validate <invoice.xml|invoice.pdf|-> "
         "[--json] [--format=<fmt>] [--quiet] "
         "[--profile=en16931|xrechnung] [--lang=en|de] "
         "[--fail-on=fatal|warning|information] "
         "[--baseline=<prev-report.json>]\n"
         "       %(p)s validate-batch <dir|glob> "
         "[--json] [--format=<fmt>] [--quiet] [--profile=en16931|xrechnung] "
         "[--lang=en|de] [--fail-on=fatal|warning|information]\n"
         "       %(p)s receipt <invoice.xml> "
         "[--profile=en16931|xrechnung] [--issued-at=<value>]\n"
         "       %(p)s receipt --verify <receipt.json> [--json]\n"
         "       %(p)s info [--json]\n"
         "       %(p)s --explain <RULE-ID> [--lang=en|de]\n"
         "       %(p)s --show-config\n"
         "       %(p)s --version\n"
         "       %(p)s --help") % {"p": PROG}

#: The valid top-level subcommands, in one place so the dispatch membership
#: test and the unknown-subcommand error message can never drift apart. Note
#: ``validate-batch`` (and ``info``/``--show-config``/``--version``) are
#: dispatched a few lines EARLIER than the single-file ``validate``/``receipt``
#: leg; this tuple names the file-driven set an ERP adopter is choosing from.
VALID_SUBCOMMANDS = ("validate", "validate-batch", "receipt")

#: The DOCUMENTED command surface: everything a first-run user may legitimately
#: type at this entry point. ``VALID_SUBCOMMANDS`` above is the DISPATCH set
#: (the file-driven leg of the argv parser); this tuple is the DOCUMENTATION set
#: and additionally names the informational commands, which are dispatched
#: earlier and are therefore absent from the dispatch tuple.
#:
#: MEASURED defect this fixes: the ``unknown subcommand`` banner listed only the
#: dispatch set, so a user who typed ``einvoice explain BR-DE-1`` was told to
#: "choose from validate, validate-batch, receipt" — ``info`` and
#: ``--show-config`` exist and were simply never mentioned. Both the banner and
#: ``test_cli_help.py``'s completeness guard read THIS tuple, so the error
#: banner and ``--help`` can no longer drift apart. Adding a command means
#: adding it here, and the help guard then fails until ``HELP`` describes it.
#:
#: ``--explain`` joined the surface in T-VHERG.3 for the same reason, one step
#: worse: the remediation catalog it prints is this tool's differentiator over
#: the free official KoSIT validator, yet the single most natural keystroke
#: after reading ``BR-CO-15`` in a failure — ``einvoice --explain BR-CO-15`` —
#: answered ``error: unknown subcommand '--explain'`` (exit 2) because the
#: lookup only ever existed on the ``python3 -m einvoice.report`` entry point.
COMMAND_SURFACE = VALID_SUBCOMMANDS + ("info", "--explain", "--show-config",
                                       "--version", "--help")

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2
EXIT_PARSE = 3
#: 128 + SIGPIPE(13) — the shell convention for "killed by a broken pipe".
#: Returned when the stdout consumer closes early (e.g. ``... --json | head``)
#: and a write raises BrokenPipeError: the CLI exits QUIETLY with this code
#: instead of dumping a traceback. Purely additive — no existing code (0/1/2/3)
#: is ever repurposed; see EXIT-CODES.md.
EXIT_PIPE = 141
#: 128 + SIGINT(2) — the shell convention for "interrupted" (Ctrl-C / SIGINT).
#: MEASURED defect this fixes: an unhandled KeyboardInterrupt mid-run dumped a
#: raw multi-frame traceback on stderr (runpy + cli frames) before the process
#: died — crash-looking output for a routine operator abort. Now :func:`main`
#: catches KeyboardInterrupt exactly like BrokenPipeError and returns this
#: code QUIETLY. The interrupt propagates as a normal exception first, so the
#: ``finally`` in :func:`_main` still unlinks the ``validate -`` stdin temp
#: file. Purely additive — codes 0/1/2/3/141 are untouched; see EXIT-CODES.md.
EXIT_INT = 130
#: 128 + SIGTERM(15) — the shell convention for "terminated". MEASURED defect
#: this fixes: default SIGTERM disposition kills the process instantly, so NO
#: ``finally`` runs — a SIGTERM landing while ``validate -`` is validating its
#: staged stdin bytes left a stray ``einvoice-stdin-*.xml`` in the temp dir
#: (confirmed live before this handler existed). :func:`main` now converts
#: SIGTERM into the :class:`_Terminated` exception so the same cleanup path
#: runs, then returns this code quietly. Purely additive; see EXIT-CODES.md.
EXIT_TERM = 143

#: Accepted ``--fail-on`` values (the codebase severity vocabulary). The
#: DEFAULT is ``fatal`` — i.e. omitting the flag is byte-identical to today.
FAIL_ON_LEVELS = ("fatal", "warning", "information")

#: The output forms this CLI writes with its OWN writers, and — unchanged — the
#: accepted values for the config-file ``format`` key: ``text`` (the human
#: summary, the built-in default) and ``json`` (identical to passing ``--json``).
#: ``--format text`` / ``--format json`` are therefore exact aliases of the
#: default form and of ``--json``: they take the very same code path, so not one
#: byte of the historical output changes.
#:
#: The config FILE vocabulary stays these two on purpose. A config key is a
#: project-wide default that also applies to ``info`` / ``receipt --verify``,
#: where a SARIF or HTML body is meaningless; the seven single-invoice report
#: bodies are an explicit per-invocation choice, so they live on the flag only.
OUTPUT_FORMATS = ("text", "json")

#: The ``--format`` names this CLI serves by DELEGATING to
#: :func:`einvoice.report.render_report` — the registry minus the two forms above.
#: DERIVED from ``REPORT_FORMATS``, never retyped, so registering a new emitter in
#: :mod:`einvoice.report` reaches this console script and its ``--help`` in the
#: same commit (``test_cli_help.py`` fails if any registry name goes unnamed in
#: the help text).
#:
#: MEASURED defect this closes (T-VHERG.4, 2026-07-25): ``einvoice info`` has
#: always advertised all nine registry formats as this build's capabilities, and
#: ``einvoice.capabilities()['formats']`` returned the same nine-element list —
#: yet ``einvoice validate --format sarif x.xml`` answered ``error: unexpected
#: argument '--format'`` (exit 2). Seven of the nine advertised outputs were
#: unreachable from the ONE binary a ``pip install`` puts on an adopter's PATH.
DELEGATED_FORMATS = tuple(sorted(set(REPORT_FORMATS) - set(OUTPUT_FORMATS)))


# --------------------------------------------------------------------------- #
# ENTRY-POINT CAPABILITY MATRIX (T-VHGATE.1)
# --------------------------------------------------------------------------- #
#: The two command-line entry points this wheel installs. ``einvoice`` is the
#: console script on an adopter's PATH (this module); ``einvoice.report`` is the
#: sibling module surface (``python3 -m einvoice.report``, :mod:`einvoice.report`).
ENTRY_POINTS = ("einvoice", "einvoice.report")

#: WHY THIS EXISTS. The two entry points have always accepted DIFFERENT flag
#: sets, and until now that difference was an accident of two hand-rolled argv
#: loops rather than a decision anyone had written down. The measured cost
#: (2026-07-29): the flag that converts a cautious ERP evaluator — a regression
#: gate that fails only on a NEW fatal — was reachable only as
#: ``python3 -m einvoice.report --baseline ...``; typing it on the command the
#: docs actually teach answered ``error: unexpected argument`` (exit 2), and
#: ``einvoice --help`` did not mention it once. Nobody had decided that; it was
#: simply never noticed.
#:
#: So every long option either entry point accepts now has a row here saying
#: WHICH entry points accept it and WHY the asymmetric ones are asymmetric.
#: ``test_entry_point_matrix.py`` DERIVES the real per-entry-point flag sets from
#: the two parsers' own acceptance expressions and fails if a flag is accepted by
#: one surface, absent from the other, and has no row — so the next divergence
#: has to be argued for in this table instead of discovered by a user.
#:
#: Keys are long-option names WITHOUT the leading dashes on purpose: a source
#: literal of the dashed form in this file would be indistinguishable from a
#: parser dispatch literal to ``test_cli_docs_parity.dispatch_flags_from_source``,
#: which scans this module for exactly that shape. A declaration must not be
#: mistaken for an implementation.
#:
#: ``accepted_by`` is the PARSER-level truth (the flag is consumed, not left as a
#: stray positional). A flag can be parsed by both and still be refused for a
#: particular MODE of one of them — that is what ``why`` is for.
ENTRY_POINT_CAPABILITIES = {
    "baseline": {
        "accepted_by": ("einvoice", "einvoice.report"),
        "why": (
            "Both, since T-VHGATE.1. On the console script it is restricted to "
            "the validate subcommand and DELEGATES to einvoice.report's diff "
            "code path (load_baseline / build_diff) — one implementation, one "
            "einvoice-conformance-diff/v1 document, one exit rule (1 only on a "
            "NEW fatal; pre-existing fatals exit 0). It is refused on "
            "validate-batch / receipt / info because a diff compares ONE "
            "invoice against ONE stored report, exactly as a delegated "
            "--format is refused outside the validating subcommands."),
    },
    "issued-at": {
        "accepted_by": ("einvoice",),
        "why": (
            "Console script ONLY, since T-VHRCPT.2. It records the "
            "CALLER-supplied grading timestamp as the receipt body's optional "
            "issued_at field (einvoice.receipt.build_receipt has taken it "
            "since the receipt shape was defined; this is the argv door to "
            "it). einvoice.report does not accept it because it emits "
            "conformance REPORTS and diffs, never a receipt — there is no "
            "hashed body for the value to live in. Narrower still on this "
            "surface: it is refused on validate / validate-batch / info and "
            "alongside receipt --verify (which only re-hashes an existing "
            "document and must change no field), in the same voice the "
            "--baseline row above uses. No clock is ever consulted and no "
            "default is generated: a receipt that stamped itself would prove "
            "nothing to the recipient, so the value is the caller's or it is "
            "absent."),
    },
    "explain": {
        "accepted_by": ("einvoice", "einvoice.report"),
        "why": ("Both; the console script delegates a normalised argv to "
                "einvoice.report so one catalog renderer serves both."),
    },
    "format": {
        "accepted_by": ("einvoice", "einvoice.report"),
        "why": ("Both, over the same REPORT_FORMATS registry, but with ONE "
                "documented asymmetry. The DELEGATED_FORMATS bodies are "
                "rendered by einvoice.report's emitters on both surfaces, so "
                "they are byte-identical. The two OUTPUT_FORMATS values -- "
                "text and json -- are written by this console script itself "
                "and differ: text differs only in human wording (no machine "
                "contract), while json is a materially different MACHINE "
                "document. The console script's json carries source, valid, "
                "violation_count, violations and the syntax_bindings block "
                "with its two counts, but NOT the five versioning/aggregate "
                "fields einvoice.report --format json adds (schema, "
                "report_version, profile, fatal_count, warning_count), so it "
                "is not the versioned einvoice-conformance-report/v1 "
                "envelope. Deliberate: OUTPUT_FORMATS is frozen on the shape "
                "shipped before that envelope existed so no historical byte "
                "moves under pipelines already parsing it. Practical "
                "consequence: because profile is one of the five, a baseline "
                "captured with `einvoice validate --json` cannot be "
                "profile-checked and the gate can only note that, not refuse "
                "-- capture with einvoice.report for the hard check. Both "
                "shapes are documented at https://verifyhash.com/einvoice/"),
    },
    "profile": {
        "accepted_by": ("einvoice", "einvoice.report"),
        "why": ("Both. Deliberate divergence in the DEFAULT only: the console "
                "script defaults to en16931, einvoice.report to xrechnung. "
                "That default is load-bearing for both surfaces' published "
                "output and is documented rather than silently reconciled."),
    },
    "help": {
        "accepted_by": ("einvoice", "einvoice.report"),
        "why": ("Both, and deliberately not shared text: each prints its OWN "
                "synopsis to stdout and exits 0, because each accepts a "
                "different flag set — that is what this table records."),
    },
    "lang": {
        "accepted_by": ("einvoice", "einvoice.report"),
        "why": (
            "Parsed by both, but einvoice.report ACCEPTS it only for its "
            "--explain catalog lookup and refuses it for every report mode "
            "with a reasoned message ('a report document is machine-facing "
            "and language-neutral'). That refusal is correct and is pinned "
            "verbatim: a language flag that a machine-facing document "
            "silently swallows is how a user comes to believe a translation "
            "happened. The console script applies it to every HUMAN surface it "
            "owns: the validate summary and the two formats in "
            "einvoice.report.LOCALISED_FORMATS (html, text). The other seven "
            "formats are einvoice.report.LANGUAGE_NEUTRAL_FORMATS and are "
            "byte-identical in every language, which is what makes accepting "
            "the flag on --format honest rather than a second silent swallow. "
            "For the same reason it is refused alongside --baseline on the "
            "console script: a diff document has no human surface."),
    },
    "json": {
        "accepted_by": ("einvoice",),
        "why": (
            "Console script only, and only as the historical exact alias for "
            "the json output form. On einvoice.report the output IS a "
            "document and json is already its default, so a second spelling "
            "would buy nothing and give one command two names for one thing."),
    },
    "quiet": {
        "accepted_by": ("einvoice",),
        "why": (
            "Console script only. It silences the HUMAN validate summary; "
            "einvoice.report emits no human summary, so there is nothing for "
            "it to silence. (It is already a no-op on the console script's "
            "own machine forms, for the same reason.)"),
    },
    "fail-on": {
        "accepted_by": ("einvoice",),
        "why": (
            "Console script only. It is a threshold over a VERDICT, and the "
            "console script is the surface that owns the verdict-to-exit-code "
            "mapping. einvoice.report's exit codes are per-document-mode "
            "contracts published in the report-schema and CI-recipe "
            "documentation (including the diff's new-fatal-only rule); a "
            "threshold flag there would silently redefine a shipped CI "
            "contract, so the threshold stays on the command that owns it. "
            "For the same reason an EXPLICIT threshold is refused alongside "
            "--baseline: the diff's exit rule is the diff's own, and a "
            "threshold that quietly did nothing would be worse than an "
            "error."),
    },
    "verify": {
        "accepted_by": ("einvoice",),
        "why": (
            "Console script only. It re-hashes a conformance RECEIPT, and "
            "receipts are a console-script subcommand; einvoice.report has no "
            "receipt surface to verify against."),
    },
    "show-config": {
        "accepted_by": ("einvoice",),
        "why": (
            "Console script only, because the config layer itself is console "
            "script only: einvoice.report reads no .einvoice.toml and no "
            "[tool.einvoice] table (verified — it never imports "
            "einvoice.config), so it has no resolved settings to report and a "
            "flag there would print a fiction."),
    },
    "version": {
        "accepted_by": ("einvoice",),
        "why": (
            "Console script only. Stated honestly rather than dressed up: "
            "this is a ROUGH EDGE, not a principled refusal — "
            "python3 -m einvoice.report treats the token as a file path and "
            "answers 'no such file'. It is declared here so it is a known "
            "gap instead of a surprise; the question it answers ('which wheel "
            "is on my PATH') is a console-script question, and "
            "'einvoice info --json' answers it in full for both surfaces."),
    },
    "pretty": {
        "accepted_by": ("einvoice.report",),
        "why": (
            "einvoice.report only, deliberately. The console script's json "
            "output is a byte-pinned machine contract (test_golden_snapshot, "
            "test_json_surface_parity); an indentation switch would give one "
            "command two byte-shapes for the same document, and any consumer "
            "that wants indentation already has python3 -m json.tool. On "
            "einvoice.report the emitted artifact is the deliverable, so a "
            "human-readable spelling of it earns its place."),
    },
    "recurse": {
        "accepted_by": ("einvoice.report",),
        "why": (
            "einvoice.report only, deliberately. The console script already "
            "expresses directory work as its own subcommand, validate-batch "
            "<dir|glob>, which emits the aggregate "
            "einvoice-conformance-batch/v1 document. A second spelling of the "
            "same capability on validate would be two doors into one room, "
            "which is the class of divergence this table exists to prevent."),
    },
}

#: How many non-fatal findings a PASS summary lists inline before it truncates
#: (T-VHUX2). A conformant invoice normally carries 0-2 advisories, so this cap
#: is not reached in practice; it exists so a pathological document cannot turn
#: a one-line green verdict into a screenful. When it IS reached the summary
#: says how many were omitted and names ``--format json``, which carries every
#: finding — the human summary truncates, it never silently drops.
_NON_FATAL_LIST_CAP = 10

#: The ``--help`` / ``-h`` text: the machine-readable ``USAGE`` synopsis PLUS a
#: one-line-per-command description block. Every entry names a real command so
#: an ERP adopter's first ``einvoice --help`` explains what each does rather
#: than erroring. The command names here MUST cover every ``COMMAND_SURFACE``
#: entry (the dispatch subcommands plus ``info`` / ``--show-config`` /
#: ``--version`` / ``--help``); ``test_cli_help.py`` is a completeness guard
#: that fails if a command is added to that tuple but not documented here.
#:
#: Every trailing format line is REGISTRY-SOURCED so it can never advertise
#: something that does not exist: ``OUTPUT_FORMATS`` for the two forms this CLI
#: writes itself, ``DELEGATED_FORMATS`` for the ones it renders through
#: :mod:`einvoice.report`, and ``BATCH_FORMATS`` for the aggregate-capable subset.
#: The ``python3 -m einvoice.report`` pointer stays — that entry point is real,
#: still works, and is still the only place ``--pretty`` and ``--recurse`` live —
#: but it is no longer presented as the ONLY route to the CI formats (T-VHERG.4),
#: to a Factur-X/ZUGFeRD PDF container (T-VHERG.5) or to a ``--baseline``
#: regression diff (T-VHGATE.1), because it is none of those. What each entry
#: point accepts, and why, is declared once in
#: :data:`ENTRY_POINT_CAPABILITIES`. Every reference is a URL, never a repo
#: file the wheel does not ship.
HELP = (
    USAGE + "\n\n"
    "Commands:\n"
    "  validate <invoice.xml|invoice.pdf|->\n"
    "                             validate one EN 16931 / XRechnung invoice:\n"
    "                             a UBL/CII XML file, a Factur-X/ZUGFeRD\n"
    "                             PDF/A-3 container (the embedded XML is\n"
    "                             extracted and graded), or '-' for stdin;\n"
    "                             exit 0 = conformant, 1 = findings,\n"
    "                             3 = unreadable input\n"
    "  validate-batch <dir|glob>  validate every matching invoice and summarise\n"
    "  receipt <invoice.xml>      emit a JSON conformance receipt for one invoice\n"
    "                             (receipt --verify <receipt.json> re-checks one).\n"
    "                             --issued-at <value> records a CALLER-supplied\n"
    "                             grading timestamp in the hashed body; no clock\n"
    "                             is read and none is invented, and omitting it\n"
    "                             leaves the receipt exactly as before\n"
    "  info                       print read-only build/version metadata; run nothing\n"
    "  --explain <RULE-ID>        print the remediation-catalog entry for ONE rule\n"
    "                             id seen in a failure (what it requires, the BT/BG\n"
    "                             terms, where in the XML, the one-line fix, the\n"
    "                             Schematron it comes from). Reads no invoice;\n"
    "                             exit 0 found, 1 unknown rule id. --lang de shows\n"
    "                             the catalog's German and names its provenance\n"
    "  --show-config              resolve and print the effective config; run nothing\n"
    "  --version                  print the packaged einvoice version and exit\n"
    "  --help, -h                 show this help and exit\n\n"
    "Output form (validate / validate-batch): --format <fmt> selects any of\n"
    "  %s\n"
    "  e.g. einvoice validate --format sarif invoice.xml > results.sarif\n"
    "%s are written by this CLI itself: text is the default summary and\n"
    "--json is an exact alias for --format json. The other seven\n"
    "  %s\n"
    "are rendered by einvoice.report's emitters, so those bodies are\n"
    "byte-identical to that module's for the same invoice and profile.\n"
    "validate-batch has an aggregate shape for %s only; the other six\n"
    "describe ONE invoice, so run them per file.\n"
    "The sibling entry point still works and still owns two flags this one\n"
    "does not have: --pretty (indented JSON) and --recurse (explicit\n"
    "recursion; this CLI spells directory work 'validate-batch'). It no\n"
    "longer owns the Factur-X/ZUGFeRD PDF-container route: since 0.2.7\n"
    "'einvoice validate invoice.pdf' extracts and grades the embedded XML\n"
    "itself, with the same extractor and the same rules. Nor does it own\n"
    "baseline diffing: 'einvoice validate --baseline prev.json invoice.xml'\n"
    "runs the same diff and exits 1 only on a NEW fatal (pre-existing fatals\n"
    "are tolerated, exit 0).\n"
    "  python3 -m einvoice.report --format <fmt> <invoice.xml|invoice.pdf>\n"
    "Careful: it defaults to --profile xrechnung, this CLI to en16931.\n"
    "Full flag set and documentation: https://verifyhash.com/einvoice/\n"
    "This CLI validates; it never sends your invoice anywhere."
    % (", ".join(REPORT_FORMATS), " and ".join(OUTPUT_FORMATS),
       ", ".join(DELEGATED_FORMATS), ", ".join(BATCH_FORMATS)))

#: Severity ordering used to decide whether a finding CROSSES a chosen
#: ``--fail-on`` threshold: a finding crosses iff its rank is >= the threshold's
#: rank. So ``information`` (1) catches every severity, ``warning`` (2) catches
#: warning + fatal, and ``fatal`` (3) catches only fatal (today's default).
#: Any unknown severity is treated as ``fatal`` (matching ``validate._severity``).
_SEVERITY_RANK = {"information": 1, "warning": 2, "fatal": 3}


def _crosses_threshold(severity, fail_on):
    """True iff a finding of ``severity`` should trip exit 1 at ``fail_on``."""
    return (_SEVERITY_RANK.get(severity, _SEVERITY_RANK["fatal"])
            >= _SEVERITY_RANK[fail_on])


def _result_exit_code(result, fail_on):
    """Exit code for a single ``validate`` result under a ``--fail-on`` level.

    Layered on the EXISTING result (findings unchanged): EXIT_FAIL iff at least
    one finding crosses the chosen threshold, else EXIT_OK. With the default
    ``fatal`` this is exactly ``EXIT_OK if result.ok else EXIT_FAIL`` — byte-
    identical to the historical contract.
    """
    crosses = any(_crosses_threshold(_severity(v), fail_on)
                  for v in result.violations)
    return EXIT_FAIL if crosses else EXIT_OK


def _report_crosses(report, fail_on):
    """True iff a batch per-file report dict crosses the ``--fail-on`` level.

    Operates on the report's own ``violations`` records (each carrying a
    ``severity``) — an errored (not-well-formed / unsupported-container) file
    has no findings and therefore never crosses, so the parse-only ``EXIT_PARSE``
    rule is left to :func:`einvoice.report.batch_exit_code`.
    """
    return any(_crosses_threshold(v.get("severity"), fail_on)
               for v in report.get("violations", []))


def _artifact_json(name):
    """Load a committed repo-root JSON artifact that sits NEXT TO the package
    directory in a source checkout (``<repo>/attestation.json``,
    ``<repo>/export/rules.json``, ...). Returns the parsed object, or ``None``
    when the file is not reachable (e.g. an installed-package context, where
    only the ``einvoice/`` package itself ships) or unparsable — ``info`` then
    falls back to the packaged attestation (see :func:`_packaged_attestation`)
    or reports ``null`` for that field instead of crashing."""
    path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), name)
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _packaged_attestation():
    """Load ``attestation.json`` shipped INSIDE the package (the ``package-data``
    trust proof) — the copy that travels in the wheel, distinct from the
    source-tree copy next to the package that :func:`_artifact_json` reads.

    In a source checkout the two are byte-identical (``test_attestation.py``
    guards that), so reading this copy yields the same numbers. In an installed
    wheel the source-tree artifacts (``coverage_matrix.json``,
    ``syntax_binding_catalog.json``, the top-level ``attestation.json``) are NOT
    shipped — only this packaged attestation is — so it is the sole on-disk
    source the installed artifact can self-report from. Returns the parsed
    object, or ``None`` if it is somehow absent/unparsable."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "attestation.json")
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _info_payload():
    """Assemble the ``einvoice info`` fields.

    SOURCING RULE (deliberate — the whole point of the command): every value
    is read or recomputed AT RUNTIME from the same source the test suite
    asserts, never retyped:

      * ``version``            ``einvoice.__version__`` (the packaged attribute).
      * ``profiles``           ``einvoice.validate.PROFILES`` (the dispatch tuple).
      * ``formats``            the ``einvoice.report.REPORT_FORMATS`` constant —
                               the exact vocabulary the ``--format`` check
                               enforces — plus the default ``text``.
      * ``rule_count``         the committed ``coverage_matrix.json`` via
                               :func:`einvoice.coverage.load_matrix` — the SAME
                               source ``gen_export.py`` builds
                               ``export/rules.json['rule_count']`` from (the
                               generator asserts the two agree).
      * ``coverage``           proven syntax-binding counts RECOMPUTED live via
                               ``einvoice.syntax_binding_eval.implemented_ids``
                               / ``cii_implemented_ids`` and the catalog's own
                               accounting totals — exactly the calls
                               ``gen_export.py`` makes for
                               ``export/coverage.json``; ``business_rules``
                               mirrors ``rule_count``.
      * ``attestation_sha256`` ``content_sha256`` from the committed
                               ``attestation.json`` (a generated hash — it has
                               no in-module recompute by design).
      * ``languages``          ``einvoice.remediation.SUPPORTED_LANGS`` — the
                               SAME tuple this module's ``--lang`` check
                               accepts and :func:`einvoice.localize` renders
                               from, sorted. Read at runtime, never retyped, so
                               a build that gains or loses a language cannot
                               advertise the wrong set. It is the feature-detect
                               handshake for the German text: a consumer asks
                               ``"de" in capabilities()["languages"]`` instead
                               of guessing. HONEST LIMIT — it says which
                               languages this build can RENDER human text in,
                               not that every rule has official text in each:
                               under ``de``, 50 of 297 rules carry the official
                               KoSIT message and the rest fall back (see
                               ``localize()``'s ``message_lang``/``de_source``).

    In an installed-wheel context the source-tree artifacts above are absent,
    so ``rule_count``, the ``syntax_binding`` counts and ``attestation_sha256``
    fall back to the packaged ``attestation.json`` (the ``package-data`` trust
    proof shipped inside the wheel) and self-report the same real numbers a
    checkout produces — never ``None``/0. The fallback is purely additive: with
    the source artifacts present it never fires, so test_info.py + the registry
    gates (which assert artifact equality from the source checkout) still hold,
    and test_wheel_self_report.py pins the wheel-only path.
    """
    # Local imports: only the info path needs the coverage-matrix loader and
    # the syntax-binding evaluator; every other CLI path is left untouched.
    from . import coverage as _coverage
    from . import syntax_binding_eval as _sbe
    from .report import REPORT_FORMATS

    # WHEEL-CARRIED FALLBACK (additive, source-tree behaviour unchanged).
    # The primary sources — coverage_matrix.json, syntax_binding_catalog.json,
    # the top-level attestation.json — sit next to the package in a checkout but
    # are NOT shipped in the wheel; only the package-data attestation.json
    # travels inside the installed package. Each field below resolves from its
    # primary source first and only falls back to that packaged attestation when
    # the primary is genuinely absent (installed-wheel context). In a source
    # checkout every primary source is present, so no fallback fires and the
    # payload is byte-identical to before (test_info.py + the registry gates
    # pin that); in a wheel the artifact self-reports its real numbers instead
    # of null/0.
    packaged = _packaged_attestation()
    att_body = (packaged or {}).get("attestation") or {}

    try:
        matrix = _coverage.load_matrix()
        rule_count = int(matrix["rule_count"])
    except (OSError, KeyError, TypeError, ValueError):
        rule_count = None
    if rule_count is None:
        fallback_rc = (att_body.get("rules") or {}).get("count")
        if fallback_rc is not None:
            rule_count = int(fallback_rc)

    catalog = _sbe.load_catalog()
    if catalog is not None:
        # Source checkout: live-recompute the proven counts + read the catalog's
        # own totals (the exact calls gen_export.py makes) — unchanged path.
        acct = catalog.get("accounting", {})

        def _total(syntax):
            total = acct.get(syntax, {}).get("total")
            return int(total) if total is not None else None

        syntax_binding = {
            "ubl": {"proven": len(_sbe.implemented_ids()),
                    "total": _total("ubl")},
            "cii": {"proven": len(_sbe.cii_implemented_ids()),
                    "total": _total("cii")},
        }
    else:
        # Installed wheel: the catalog is absent, so the restricted evaluator has
        # nothing to recompute from; take the proven/total figures the packaged
        # attestation already carries (the same numbers a checkout produces).
        att_sb = (att_body.get("coverage") or {}).get("syntax_binding") or {}

        def _leg(syntax):
            leg = att_sb.get(syntax) or {}
            proven = leg.get("proven")
            total = leg.get("total")
            return {
                "proven": int(proven) if proven is not None else 0,
                "total": int(total) if total is not None else None,
            }

        syntax_binding = {"ubl": _leg("ubl"), "cii": _leg("cii")}

    coverage = {
        "business_rules": {"total_asserted": rule_count},
        "syntax_binding": syntax_binding,
    }

    # attestation_sha256: prefer the source-tree copy (byte-identical to the
    # packaged one in a checkout), fall back to the packaged copy in a wheel.
    attestation = _artifact_json("attestation.json") or packaged
    attestation_sha256 = (attestation or {}).get("content_sha256")

    return {
        "version": __version__,
        "profiles": sorted(PROFILES),
        "formats": sorted(set(REPORT_FORMATS) | {"text"}),
        "rule_count": rule_count,
        "coverage": coverage,
        "attestation_sha256": attestation_sha256,
        "languages": sorted(SUPPORTED_LANGS),
    }


def _info_lines(payload, prefix=""):
    """Flatten the info payload into stable, sorted ``key: value`` lines
    (nested objects become dotted keys, lists comma-joined)."""
    lines = []
    for key in sorted(payload):
        value = payload[key]
        full = prefix + key
        if isinstance(value, dict):
            lines.extend(_info_lines(value, prefix=full + "."))
        elif isinstance(value, (list, tuple)):
            lines.append("%s: %s" % (full, ", ".join(str(v) for v in value)))
        else:
            lines.append("%s: %s" % (full, value))
    return lines


def _run_info(as_json):
    """Drive ``einvoice info``: read-only, no input, nothing on stderr.

    ``--json``: exactly one ``json.dumps(..., sort_keys=True)`` object on
    stdout. Human form: the same payload flattened to sorted ``key: value``
    lines. Exit 0 either way.
    """
    payload = _info_payload()
    if as_json:
        sys.stdout.write(json.dumps(payload, sort_keys=True) + "\n")
    else:
        sys.stdout.write("\n".join(_info_lines(payload)) + "\n")
    return EXIT_OK


def _run_explain(args):
    """Drive ``einvoice --explain <RULE-ID>``: a read-only catalog lookup.

    ROUTING, NOT A FORK. This function parses the flag and then hands the work
    to :func:`einvoice.report.main` — the entry point that has always owned
    ``--explain`` — with a normalised ``["--explain", <rule-id>]`` argv. So the
    rendering (``einvoice.report.format_explain``), the catalog-loading path and
    the exit codes are literally the same code, not a second implementation that
    can drift: ``einvoice --explain BR-CO-15`` is byte-identical on stdout to
    ``python3 -m einvoice.report --explain BR-CO-15``, and an unknown rule id
    exits 1 on BOTH surfaces. No explanation text, no catalog and no exit code
    is invented here.

    Exit contract (all three MEASURED against the existing implementation, none
    newly minted):

      * 0  the id is in ``remediation_catalog.json`` — its block goes to stdout;
      * 1  the id is not catalogued (or this installation has no readable
           catalog at all) — one ``error:`` line on stderr, empty stdout. This
           is ``einvoice.report``'s shipped behaviour and is deliberately NOT
           re-coded as a usage error: an undeclared divergence between the two
           surfaces is exactly the defect this task exists to close;
      * 2  argv is wrong for THIS entry point — no rule id after ``--explain``,
           or something else on the command line alongside it. That is the CLI's
           own long-standing usage code, reached before any catalog work.

    The wording of the missing-value line deliberately matches the
    ``--profile``/``--lang``/``--fail-on`` family ("needs a value"), which is
    also what ``test_cli_docs_parity.py``'s flag-recognition probe keys on.
    """
    # Local import to keep the flag's cost off every other CLI path; the module
    # is already a module-level dependency of this file, so nothing new is
    # pulled in.
    from .report import main as _report_main

    def _needs_value():
        sys.stderr.write(
            "error: --explain needs a value: the rule id to explain, "
            "e.g. BR-CO-15\n" + USAGE + "\n")
        return EXIT_USAGE

    rule_id = None
    lang = None
    rest = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--explain":
            if i + 1 >= len(args):
                return _needs_value()
            rule_id = args[i + 1]
            i += 2
            continue
        if a.startswith("--explain="):
            rule_id = a.split("=", 1)[1]
            i += 1
            continue
        # ``--lang`` in BOTH spellings, exactly as ``validate`` accepts it —
        # the whole point of T-VHERG.6 is that the German a reader just saw in
        # a `validate --lang de` summary can be expanded in German too.
        if a == "--lang":
            if i + 1 >= len(args):
                sys.stderr.write("error: --lang needs a value\n" + USAGE + "\n")
                return EXIT_USAGE
            lang = args[i + 1]
            i += 2
            continue
        if a.startswith("--lang="):
            lang = a.split("=", 1)[1]
            i += 1
            continue
        rest.append(a)
        i += 1
    if not rule_id:
        # Only reachable via the ``--explain=`` form with an empty value.
        return _needs_value()
    if rest:
        sys.stderr.write(
            "error: --explain takes only a rule id and reads no invoice; "
            "unexpected argument %s\n%s\n"
            % (", ".join(repr(a) for a in rest), USAGE))
        return EXIT_USAGE
    if lang is not None and lang not in SUPPORTED_LANGS:
        # The IDENTICAL line and exit code ``validate --lang=fr`` produces
        # (test_config_file.py pins that shape) — one vocabulary error, not a
        # second dialect of it.
        sys.stderr.write("error: unknown lang %r (choose from %s)\n%s\n"
                         % (lang, ", ".join(SUPPORTED_LANGS), USAGE))
        return EXIT_USAGE
    # The delegation stays a NORMALISED argv, so the two entry points keep
    # rendering the same bytes from the same renderer. Omitting the flag when
    # the user omitted it keeps the English path literally the historical call.
    argv = ["--explain", rule_id]
    if lang is not None:
        argv += ["--lang", lang]
    return _report_main(argv)


def _resolve_output_settings(cfg, cfg_source, fail_on_flag, lang_flag, json_flag,
                             format_flag=None, profile_flag=None):
    """Resolve the effective ``format`` / ``fail-on`` / ``lang`` / ``profile``
    AND the SOURCE of each, using the ONE precedence rule the CLI has always
    applied: explicit CLI flag > config file > built-in default.

    ``profile`` joined this seam in T-VHPROF.5 and is the ODD ONE OUT: the other
    three shape OUTPUT, while ``profile`` selects the RULE SET and therefore
    changes the verdict. It is resolved here anyway — and nowhere else — because
    the precedence rule is the same one, and a second copy of it is exactly how
    ``--show-config`` would start lying about what a real run uses. The applied
    value flows into ``validate`` / ``validate-batch`` / ``receipt`` from the
    single ``profile`` local in :func:`_main`, so all three subcommands honour a
    config-file profile identically.

    This is the SINGLE resolution seam. The real ``validate`` / ``validate-batch``
    dispatch in :func:`_main` reads its effective settings from here, and the
    read-only ``--show-config`` view (:func:`_run_show_config`) reports the very
    same triples — so a reported source can never drift from the value a run
    actually uses (there is no second copy of this precedence logic).

    Parameters are the RAW inputs already parsed from argv:

      * ``fail_on_flag`` / ``lang_flag`` / ``profile_flag`` — the flag value, or
        ``None`` when the flag was absent on the command line;
      * ``format_flag`` — the ``--format`` value, or ``None`` when the flag was
        absent;
      * ``json_flag`` — ``True`` iff ``--json`` was passed. ``--json`` is the
        boolean spelling of ``--format json``, so it resolves ``format`` to
        ``json`` with source ``flag`` (and, as today, the config ``format`` key is
        not even consulted in that case). The two spellings are mutually
        exclusive at the parse level in :func:`_main` — a usage error, never a
        silent precedence puzzle here — so at most one of ``format_flag`` /
        ``json_flag`` is ever set when this is called.

    ``cfg`` / ``cfg_source`` come from
    :func:`einvoice.config.load_config_with_source`; ``cfg_source`` is the config
    filename (``.einvoice.toml`` / ``pyproject.toml``) or ``None`` when no config
    file contributed.

    Returns a list of ``(name, value, source)`` triples in a stable DISPLAY order
    (``format``, ``fail-on``, ``lang``, ``profile``), where ``source`` is one of
    ``'flag'`` / the config filename / ``'default'``. ``profile`` is APPENDED
    last so the three historical lines of ``--show-config`` keep their exact
    order and position.
    """
    def resolve(flag_value, key, default):
        if flag_value is not None:
            return flag_value, "flag"
        if key in cfg:
            return cfg[key], cfg_source
        return default, "default"

    fmt_value, fmt_source = resolve(
        format_flag if format_flag is not None else ("json" if json_flag else None),
        "format", "text")
    fail_on_value, fail_on_source = resolve(fail_on_flag, "fail-on", "fatal")
    lang_value, lang_source = resolve(lang_flag, "lang", "en")
    profile_value, profile_source = resolve(profile_flag, "profile", "en16931")
    return [
        ("format", fmt_value, fmt_source),
        ("fail-on", fail_on_value, fail_on_source),
        ("lang", lang_value, lang_source),
        ("profile", profile_value, profile_source),
    ]


def _run_show_config(resolved):
    """Drive ``einvoice --show-config``: a READ-ONLY dry run of the config layer.

    Prints the EFFECTIVE ``format`` / ``fail-on`` / ``lang`` / ``profile`` and
    the SOURCE of each (``flag`` / a config filename / ``default``), one per
    line, then exits 0.
    Reads NO input file and runs NO validation — it mirrors the read-only,
    stderr-clean discipline of ``info``: everything goes to stdout, nothing to
    stderr on success.

    ``resolved`` is the exact list of ``(name, value, source)`` triples
    :func:`_resolve_output_settings` produced for this run, so every value and
    its source attribution is identical to what a real ``validate`` run would use.
    """
    for name, value, source in resolved:
        sys.stdout.write("%s: %s (source: %s)\n" % (name, value, source))
    return EXIT_OK


def _invoice_input(path, pdf_xml):
    """The invoice this run grades, in a shape :func:`validate_file` and
    :func:`parse_file` already accept — and a FRESH reader on every call.

    ``pdf_xml is None`` means plain XML input: ``path`` is returned unchanged,
    so the XML path opens the file exactly as it always has and not one byte of
    its behaviour moves. For a Factur-X/ZUGFeRD container ``pdf_xml`` holds the
    embedded invoice XML already extracted by :mod:`einvoice.pdf_container`,
    and each call wraps it in a NEW :class:`io.BytesIO` — the two consumers
    (``validate_file``, then the syntax-binding re-parse) both read from
    position 0, so a single shared stream would hand the second one an empty
    buffer and silently drop every syntax-binding finding.

    This is the whole of the PDF seam: one function, no second parser, and the
    container is read from disk exactly once.
    """
    return path if pdf_xml is None else io.BytesIO(pdf_xml)


def _report_unsupported_container(display_path, exc, as_json, profile):
    """Answer a PDF whose container the zero-dependency extractor cannot reach
    (encrypted, no ``/EmbeddedFiles`` name tree, cross-reference-stream layout,
    truncated, unknown filter chain) — and return :data:`EXIT_PARSE`.

    Deliberately mints NO new exit code and NO new error token: the outcome is
    the existing "could not reduce the input to a validatable invoice" family
    (3), carrying the literal ``unsupported-container`` token that
    :func:`einvoice.report.build_report` has always used for the same
    condition, so the two surfaces name the same failure the same way. Never
    exit 0 — a container we cannot open is never a false pass.

    The ``--json`` body is the ``source``/``profile``/``valid``/``error``/
    ``message`` error object the not-well-formed arm already emits, with a
    different ``error`` value; no second JSON shape is introduced. The leading
    ``source``/``profile`` pair comes from :func:`einvoice.report.
    envelope_metadata`, the same header stamper the graded documents use, so
    the run discloses which rule set it was configured with even when it never
    got as far as grading (``einvoice.report``'s own error reports have always
    carried ``profile`` for exactly this reason).
    """
    detail = str(exc)
    if detail.startswith("unsupported container:"):
        detail = detail[len("unsupported container:"):].strip()
    message = ("unsupported container — could not extract embedded invoice "
               "XML: %s" % detail)
    if as_json:
        sys.stdout.write(json.dumps({
            **envelope_metadata(display_path, profile, versioned=False),
            "valid": False,
            "error": "unsupported-container",
            "message": message,
        }, indent=2) + "\n")
    else:
        # The human line leads with the literal token so grepping stderr and
        # grepping the --json body find the SAME string.
        sys.stderr.write(
            "S-CONTAINER: unsupported-container — could not extract the "
            "embedded invoice XML from this PDF: %s\n" % detail)
        sys.stderr.write(
            "  hint: this file is a PDF, but not a Factur-X/ZUGFeRD container "
            "this build can open. Re-export it as PDF/A-3 with the invoice XML "
            "attached, remove the encryption, or validate the embedded XML on "
            "its own with 'einvoice validate <invoice.xml>'\n")
    return EXIT_PARSE


def _run_validate_format(path, display_path, fmt, profile, fail_on, lang="en"):
    """Drive ``einvoice validate --format <fmt>`` for one of the seven
    :data:`DELEGATED_FORMATS` (junit/sarif/gitlab/github/azure/html/badge).

    ROUTING, NOT A FORK — the same shape :func:`_run_explain` uses for
    ``--explain``. The report body comes from
    :func:`einvoice.report.render_report`, the ONE emitter dispatch that
    ``python3 -m einvoice.report --format <fmt>`` itself writes, over a report
    dict from the ONE builder :func:`einvoice.report.build_report`. No renderer,
    no format name and no severity mapping is reimplemented here, so the two
    entry points cannot drift a byte apart.

    WHAT THIS FUNCTION *DOES* OWN — and why it exists instead of a one-line
    ``report.main([...])`` call. The two entry points have deliberately different
    defaults and different exit rules, both MEASURED on this tree (2026-07-25):

      1. DEFAULT PROFILE. ``einvoice validate`` defaults to ``en16931``;
         ``einvoice.report`` defaults to ``xrechnung``. On
         ``examples/01-missing-fields/broken.xml`` that is the difference between
         PASS/exit 0 and 2 fatals (BR-DE-2, BR-DE-15)/exit 1. So the profile
         ``validate`` RESOLVED for this run is passed in explicitly and is what
         grades the invoice — a bare delegation would have silently flipped the
         verdict of every ``--format`` run that did not spell ``--profile``.
      2. SYNTAX-BINDING FINDINGS. ``report.main`` folds
         ``syntax_binding_fatal_count`` into its exit code; ``einvoice validate``
         documents syntax-binding findings as NON-blocking and never has. On this
         corpus the two rules disagree on 25 (file, profile) pairs — e.g.
         ``corpus/vendored/syntax-binding/sb-viol-UBL-SR-01_ubl.xml`` under
         ``en16931``: ``validate`` exits 0, ``report`` exits 1. The exit code
         below is therefore computed from the report's own ``violations`` records
         with :func:`_report_crosses` — the identical threshold helper
         ``validate-batch`` uses — so ``--format sarif`` returns exactly the code
         the same command without ``--format`` would.

    Exit contract, unchanged from ``validate``'s (EXIT-CODES.md): ``EXIT_PARSE``
    (3) when the input could not be reduced to a validatable invoice (the report
    still goes to stdout carrying its ``error`` field — a machine consumer gets a
    document, not a bare stderr line), ``EXIT_FAIL`` (1) when a finding crosses
    ``fail_on`` (default ``fatal``), else ``EXIT_OK`` (0).

    ``--quiet`` is deliberately not a parameter: exactly as with ``--json``
    today, the document IS the output of the run, so quiet has nothing to
    suppress.

    ``--lang`` IS a parameter (T-VHRPTH.4), and it is the resolved value —
    flag, config file or default — not the raw flag. Six of the seven formats
    routed here are machine documents and ignore it by construction
    (``einvoice.report.LANGUAGE_NEUTRAL_FORMATS`` is consulted inside
    ``render_report``, so their bytes are identical in every language); the
    seventh, ``html``, is the ONE artifact a German company forwards to its
    accountant, and it renders the official KoSIT German rule text and German
    chrome under ``de``. Before this it was accepted and silently dropped, so a
    user who typed ``--lang de --format html`` got an English document that
    declared ``<html lang="en">`` and had no way to notice.
    """
    # Local import, mirroring _run_explain: the module is already a module-level
    # dependency of this file, so nothing new is pulled in and the cost stays off
    # every other CLI path.
    from .report import build_report, render_report

    report = build_report(path, profile=profile)
    # ``validate -`` stages stdin bytes in a temp file; the report must name what
    # the USER named ("-"), never the throwaway path — same rule the text/JSON
    # forms already follow via ``display_path``.
    if display_path != path:
        report["source"] = display_path
    sys.stdout.write(render_report(report, fmt, lang=lang))
    if report.get("error"):
        return EXIT_PARSE
    if _report_crosses(report, fail_on):
        return EXIT_FAIL
    return EXIT_OK


def _run_validate_baseline(path, baseline_path, profile, format_flag):
    """Drive ``einvoice validate --baseline <prev-report.json>`` — REGRESSION
    DIFF mode — by delegating to :func:`einvoice.report.main`, and translate
    the ONE outcome class the two entry points disagree about.

    ONE IMPLEMENTATION. Nothing about the diff is computed here: no
    ``load_baseline``, no ``_multiset_diff``, no ``build_diff``, no exit-code
    arithmetic, and not one of report.py's refusal checks is repeated. A
    NORMALISED argv goes to ``einvoice.report``'s own ``main()`` — the same
    delegation shape :func:`_run_explain` uses — so the console script and
    ``python3 -m einvoice.report`` emit the same einvoice-conformance-diff/v1
    bytes by construction rather than by two implementations agreeing.

    ``--profile`` is always passed: the two entry points have different profile
    DEFAULTS (en16931 here, xrechnung there), so an omitted profile would
    silently regrade the invoice. ``--format`` is passed only when the user
    actually typed one; otherwise report's own default (json) applies, which is
    the only form a diff has.

    WHAT THIS FUNCTION OWNS — the exit-code DIALECT, and nothing else.
    ``einvoice.report`` is an older entry point that spends a single code (`1`)
    on two unrelated meanings: "I validated and found a NEW fatal" and "you
    invoked me wrong and I validated nothing". This console script's versioned
    contract (EXIT-CODES.md) separates them — `1` is a verdict, `2` is "invoked
    wrong / a named input file that does not exist". MEASURED defect this fixes
    (2026-07-29, T-VHGATE.3): all four first-run ``--baseline`` mistakes — a
    missing baseline path, an unreadable one, a baseline that is not JSON (or
    not a report), a directory passed as the baseline, and ``--baseline``
    combined with an incompatible ``--format`` — exited `1`, i.e. a CI job
    adopting the regression gate got a red build that blamed the customer's
    invoice for OUR setup error, while a sibling usage error on the very same
    command (``--bogusflag``) already exited `2`.

    THE DISCRIMINATOR IS THE DOCUMENT, NOT A COPY OF THE CHECKS. Every refusal
    in report.py happens BEFORE it writes anything to stdout; every validation
    outcome writes the complete diff document to stdout and only then picks its
    code. So "the delegate returned without emitting a document" IS "the
    delegate refused" — one observation of the delegate's own behaviour, which
    stays correct if report.py grows a refusal we have never heard of. Hence
    stdout/stderr are captured across the call and replayed:

      * document present -> VALIDATION outcome: the bytes and the delegate's
        own code pass through untouched (`0` when only pre-existing fatals
        remain, `1` on a NEW fatal, `3` when the current invoice cannot be
        parsed). The three success rows are byte-identical to before.
      * no document -> USAGE outcome: :data:`EXIT_USAGE` (2), the delegate's
        ``error:`` line kept (it names the real cause: the baseline path and
        the OS reason, the JSON syntax error, the incompatible format), and its
        ``usage: python3 -m einvoice.report …`` banner replaced by THIS entry
        point's :data:`USAGE` — a user who typed ``einvoice validate`` was
        being shown the syntax of a command they never ran, advertising
        ``--pretty`` / ``--recurse``, two flags ``einvoice validate`` does not
        accept. No line naming the sibling entry point survives.

    ``einvoice.report``'s OWN exit codes are deliberately NOT changed by any of
    this: ``python3 -m einvoice.report --bogusflag <file>`` still exits `1`.
    That legacy convention belongs to that entry point; the translation lives
    here, at the boundary, where the dialects meet.
    """
    # Local import, mirroring _run_explain / _run_validate_format: the module
    # is already a module-level dependency of this file, so nothing new is
    # pulled in.
    from . import report as _report

    report_argv = ["--baseline", baseline_path, "--profile", profile]
    if format_flag is not None:
        report_argv += ["--format", format_flag]
    report_argv.append(path)

    out, err = io.StringIO(), io.StringIO()
    real_out, real_err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = out, err
    try:
        code = _report.main(report_argv)
    finally:
        sys.stdout, sys.stderr = real_out, real_err
    document, diagnostics = out.getvalue(), err.getvalue()

    if document:
        # VALIDATION outcome. Replayed verbatim, INSIDE the caller's try, so a
        # consumer that closed the pipe still lands on the BrokenPipeError arm
        # (141) exactly as it did when report.main wrote to the real stdout.
        sys.stdout.write(document)
        if diagnostics:
            sys.stderr.write(diagnostics)
        return code

    # USAGE outcome. Drop the delegate's banner (one constant, substituted —
    # not re-typed), then drop any remaining line that names the sibling entry
    # point: those sentences are written for a command this user did not type.
    detail = "\n".join(
        line for line in diagnostics.replace(_report.USAGE, "").splitlines()
        if line.strip() and "einvoice.report" not in line)
    if detail:
        sys.stderr.write(detail + "\n")
    sys.stderr.write(USAGE + "\n")
    return EXIT_USAGE


def _run_validate_batch(rest, profile, as_json, quiet, fail_on="fatal",
                        fmt="text", lang="en"):
    """Drive ``einvoice validate-batch <dir|glob>``.

    REUSES the batch engine in :mod:`einvoice.report` verbatim — no aggregation
    or rule logic is re-implemented here:

      * a directory argument goes through :func:`einvoice.report.build_batch_report`
        (which walks it via ``collect_invoice_files`` and aggregates through the
        shared file-list helper), exactly as ``python3 -m einvoice.report <dir>``
        does;
      * anything else is treated as a shell-style glob, expanded with the stdlib
        :mod:`glob` module (``recursive=True`` so ``**`` matches across
        directories), filtered to regular files, sorted deterministically, and
        aggregated through the SAME
        :func:`einvoice.report.build_batch_report_from_files` helper — so the
        aggregate dict is byte-identical to the directory form over the same set
        of files.

    Every batched file flows through the identical ``build_report`` ->
    ``validate_file`` / ``parse_file`` path, so the DTD/XXE/resource hardening
    applies to every input unchanged (a hostile DOCTYPE file becomes an ERROR
    entry, never a parse or a crash). Prints the human per-file summary — which
    since T-VHUX2.4 names the rule ids behind each file's counts, ranks the most
    violated rules across the run, and points at ``einvoice --explain`` with a
    rule id from this very run — via
    :func:`einvoice.report.build_batch_text` — passing the resolved ``lang``, so
    ``--lang de`` swaps the German assert into each finding line exactly as
    ``validate --lang de`` does, and NOTHING else moves — unless ``--quiet``;
    with ``--json``
    emits the aggregate batch dict as ``json.dumps(batch, indent=2)`` (still
    emitted under ``--quiet``). Returns
    :func:`einvoice.report.batch_exit_code` (0 all-pass; 1 if any file has a
    fatal; 3 if some file only errored and none fatal). A zero-match glob /
    empty directory yields ``file_count: 0`` + a note, exit 0 — never a
    traceback.

    ``fmt`` is the RESOLVED ``--format`` (default ``text``) and must be one of
    :data:`einvoice.report.BATCH_FORMATS`. ``json`` keeps the historical
    ``--json`` bytes exactly (same aggregate dict, same ``indent=2``, same
    ``file_count``/``failed_file_count``/``files``/... envelope keys), ``text``
    the historical human summary, and ``junit`` routes to ``einvoice.report``'s
    aggregate emitter via :func:`einvoice.report.render_batch`. Anything else is
    a usage error (2) — see the check below.
    """
    if len(rest) != 1:
        sys.stderr.write(
            "error: validate-batch takes exactly one <dir|glob> argument\n"
            + USAGE + "\n")
        return EXIT_USAGE

    # ``--format`` on a BATCH is limited to the aggregate-capable subset
    # (einvoice.report.BATCH_FORMATS: json, junit, text). The other six emitters
    # describe ONE invoice — a single SARIF run over one artifact, one
    # Code-Quality array, one HTML page, one badge — so rather than invent an
    # aggregate shape for them (a new format, which this task must not add) the
    # request is refused with the per-file command that DOES work. Checked before
    # any file is read, so nothing is validated on a usage error.
    if fmt not in BATCH_FORMATS:
        sys.stderr.write(
            "error: --format %s describes a single invoice; validate-batch can "
            "emit %s. Run it per file instead, e.g. einvoice validate "
            "--format=%s <invoice.xml>\n%s\n"
            % (fmt, ", ".join(BATCH_FORMATS), fmt, USAGE))
        return EXIT_USAGE

    target = rest[0]
    if os.path.isdir(target):
        batch = build_batch_report(target, profile=profile)
    else:
        # Not an existing directory -> a shell-style glob. Expand it with the
        # stdlib glob module (recursive ** allowed), keep only regular files,
        # and sort so the batch output is deterministic across filesystems.
        matches = sorted(
            p for p in glob.glob(target, recursive=True) if os.path.isfile(p))
        batch = build_batch_report_from_files(
            matches, profile=profile, root=target)

    if fmt == "junit":
        # The aggregate JUnit document (one <testsuite> per file) from
        # einvoice.report's own batch emitter dispatch — reused, never copied.
        # Like --json it IS the output of the run, so --quiet has nothing to
        # suppress and the document is still written.
        from .report import render_batch
        sys.stdout.write(render_batch(batch, "junit"))
    elif as_json:
        sys.stdout.write(json.dumps(batch, indent=2) + "\n")
    elif not quiet:
        # ``lang`` reaches the HUMAN text and nothing else: the batch DICT above
        # (what --json dumps and what render_batch feeds to junit) is built
        # before this point and is never handed a language, so the machine
        # documents stay byte-identical in every locale — see the --format prose
        # at the top of this module for why that is deliberate.
        sys.stdout.write(build_batch_text(batch, lang))
    # Exit code, layered on the SAME aggregate (the printed report/JSON is
    # untouched): if ANY file crosses the chosen threshold, EXIT_FAIL; otherwise
    # defer to the existing report.py precedence (which yields EXIT_PARSE=3 for an
    # error-only, no-fatal batch, else EXIT_OK). With the default ``fatal`` this
    # is byte-identical to ``batch_exit_code(batch)``: the only files that cross a
    # fatal threshold are exactly the files ``batch_exit_code`` already fails on.
    if any(_report_crosses(r, fail_on) for r in batch.get("files", [])):
        return EXIT_FAIL
    return batch_exit_code(batch)


def _run_receipt_verify(path, display_path=None, as_json=False):
    """Drive ``einvoice receipt --verify <receipt.json>``: the one-command
    integrity check for a conformance receipt.

    The check IS recompute-and-compare, and it REUSES the receipt's own
    canonicalization — :func:`einvoice.receipt.canonical_json` +
    :func:`einvoice.receipt._sha256_hex`, exactly what ``build_receipt`` used to
    produce ``content_sha256`` — so there is no second, drifting canonicalizer.
    It re-hashes the receipt *body* (``doc["receipt"]``) and compares the result
    to the stored ``doc["content_sha256"]``. It validates NOTHING and changes no
    verdict; it only re-hashes bytes already in the receipt.

    Exit codes (all drawn from the existing documented taxonomy — see
    EXIT-CODES.md; no new code is minted):

      * ``EXIT_OK`` (0)    — recomputed hash == stored hash: **VERIFIED**.
      * ``EXIT_FAIL`` (1)  — recomputed hash != stored hash: **TAMPERED**. The
                             receipt body no longer matches its own content hash
                             (some field was altered, or ``content_sha256`` was
                             corrupted). This mirrors ``receipt`` build's use of
                             exit 1 for a non-clean outcome.
      * ``EXIT_USAGE`` (2) — the file is not a readable conformance receipt: not
                             valid JSON (garbage / truncated), or valid JSON that
                             is not a receipt document (missing the ``receipt`` /
                             ``content_sha256`` keys). One actionable ``error:``
                             line, never a traceback — the same class the OS-error
                             / bad-input taxonomy already uses. (A nonexistent /
                             unreadable / directory path is triaged to EXIT_USAGE
                             by the caller before this function runs.)

    ``display_path`` is what appears in the messages (defaults to ``path``).

    ``as_json`` (the global ``--json`` flag): when set, emit exactly ONE
    ``json.dumps(..., sort_keys=True)`` object on stdout INSTEAD of the human
    ``VERIFIED:`` / ``TAMPERED:`` lines — mirroring :func:`_run_info` /
    :func:`_run_validate_batch`. The object carries only values this code path
    already computes (``verdict`` / ``match`` / ``path`` / ``display_path`` /
    ``recomputed`` / ``stored``); the exit code is UNCHANGED (0 / 1). The
    usage-error legs (malformed / not-a-receipt) emit their actionable
    ``error:`` stderr line and NO JSON body — exactly like every other
    subcommand's usage-error path.
    """
    shown = display_path if display_path is not None else path
    # open() may raise OSError (e.g. a mid-run permission change); that
    # propagates to the OSError arm in _main, which reports EXIT_USAGE — the same
    # OS-error handling every single-file subcommand shares.
    with open(path, "rb") as fh:
        raw = fh.read()

    try:
        doc = json.loads(raw)
    except ValueError as exc:
        # Non-JSON / garbage / truncated receipt file: actionable, no traceback.
        sys.stderr.write(
            "error: not a valid receipt: %s is not JSON (%s)\n" % (shown, exc))
        return EXIT_USAGE

    if (not isinstance(doc, dict)
            or "receipt" not in doc or "content_sha256" not in doc):
        # Valid JSON, but not a conformance-receipt document.
        sys.stderr.write(
            "error: not a conformance receipt: %s lacks the required "
            "\"receipt\" and \"content_sha256\" fields\n" % shown)
        return EXIT_USAGE

    body = doc["receipt"]
    stored = doc["content_sha256"]
    # Recompute over the canonical body using the SAME functions build_receipt
    # used — reuse, not a parallel canonicalizer.
    recomputed = _sha256_hex(canonical_json(body).encode("utf-8"))

    match = recomputed == stored
    verdict = "VERIFIED" if match else "TAMPERED"

    if as_json:
        sys.stdout.write(json.dumps({
            "verdict": verdict,
            "match": match,
            "path": path,
            "display_path": shown,
            "recomputed": recomputed,
            "stored": stored,
        }, sort_keys=True) + "\n")
        return EXIT_OK if match else EXIT_FAIL

    if match:
        sys.stdout.write(
            "VERIFIED: %s\n  content_sha256 = %s\n" % (shown, recomputed))
        return EXIT_OK
    sys.stdout.write(
        "TAMPERED: %s\n  recomputed = %s\n  stored     = %s\n"
        % (shown, recomputed, stored))
    return EXIT_FAIL


def _main(argv=None):
    """Run the CLI. Returns the process exit code (see module docstring).

    This is the real dispatcher; :func:`main` wraps it ONLY to convert three
    abort conditions into quiet, documented exits: BrokenPipeError (stdout
    consumer closed early, e.g. ``... | head``) -> ``EXIT_PIPE`` (141),
    KeyboardInterrupt (SIGINT / Ctrl-C) -> ``EXIT_INT`` (130), and SIGTERM
    (via the handler main installs) -> ``EXIT_TERM`` (143). Nothing else is
    added.
    """
    if argv is None:
        argv = sys.argv[1:]
    args = list(argv)

    # --version takes precedence over everything: no subcommand or file needed.
    # Print the packaged version (never a hardcoded literal) and exit 0.
    if "--version" in args:
        sys.stdout.write("einvoice %s\n" % __version__)
        return EXIT_OK

    # --help / -h is an informational precedence flag, mirroring --version:
    # handled BEFORE any subcommand or file dispatch, printed to STDOUT (not
    # stderr), exit 0. Purely additive — it does NOT touch the unknown-subcommand
    # / bare-usage error paths below, so a genuinely mistyped subcommand (e.g.
    # ``bogus x.xml``, no -h/--help present) still exits 2 as before.
    if "--help" in args or "-h" in args:
        sys.stdout.write(HELP + "\n")
        return EXIT_OK

    # ``--explain <RULE-ID>`` is a standalone CATALOG LOOKUP, not a validation
    # run: it reads no invoice, resolves no config and touches no verdict, so it
    # is dispatched here beside --version/--help rather than through the
    # file-driven subcommand parser below. The work itself is routed straight to
    # ``einvoice.report`` — see :func:`_run_explain` for the exit contract.
    if "--explain" in args or any(a.startswith("--explain=") for a in args):
        return _run_explain(args)

    as_json = False
    if "--json" in args:
        as_json = True
        args = [a for a in args if a != "--json"]

    # --quiet silences the human-readable validate summary on stdout; it never
    # changes the exit code and never suppresses --json output.
    quiet = False
    if "--quiet" in args:
        quiet = True
        args = [a for a in args if a != "--quiet"]

    # --verify switches the ``receipt`` subcommand from BUILD mode (validate an
    # invoice and emit a fresh receipt) to CHECK mode: read an existing receipt
    # JSON document and recompute-and-compare its content hash. It is a pure
    # re-hash of the receipt body — it validates nothing and touches no verdict.
    # Parsed like the other global booleans; it is a usage error on any
    # subcommand other than ``receipt`` (checked at dispatch below).
    verify = False
    if "--verify" in args:
        verify = True
        args = [a for a in args if a != "--verify"]

    # --show-config is a READ-ONLY dry run of the config layer: it resolves the
    # effective format/fail-on/lang/profile exactly as a real validate run would, prints
    # each with its SOURCE (flag / config filename / default), and exits 0 —
    # reading no input file and running no validation. Parsed like the other
    # global booleans; dispatched below, AFTER config resolution + the vocabulary
    # checks (so a misconfigured file surfaces the same exit-2 error a real run
    # would, never a false "config OK" report).
    show_config = False
    if "--show-config" in args:
        show_config = True
        args = [a for a in args if a != "--show-config"]

    # --profile selects the RULE SET the invoice is graded against. ``None`` =
    # "not given on the command line": the single config-file resolution below
    # then fills in the config ``profile`` key or the built-in default
    # 'en16931', so an EXPLICIT flag always wins over a config file and a repo
    # with no config file keeps today's behaviour byte-for-byte.
    profile = None
    # --lang selects the language of the HUMAN-facing message only. 'en'
    # (default) keeps today's behaviour byte-for-byte; 'de' swaps a violation's
    # message to the official German KoSIT XRechnung <sch:assert> text where one
    # exists (falling back to English otherwise). It NEVER touches --json output,
    # rule ids, severities or which rules fire.
    # ``None`` = "not given on the command line": the single config-file
    # resolution below then fills in the config value or the built-in default
    # 'en', so an EXPLICIT flag always wins over a config file.
    lang = None
    # --fail-on is an OPT-IN post-validation exit-code threshold. The default
    # 'fatal' reproduces today's contract byte-for-byte (exit 1 iff >=1 fatal);
    # it never touches the findings, --json payload or human summary — only the
    # process exit code. Parsed globally (like --profile/--lang) but APPLIED only
    # to validate / validate-batch. ``None`` = "not given on the command line"
    # (the config value or the built-in 'fatal' fills it in below).
    fail_on = None
    # --format selects the OUTPUT SHAPE from einvoice.report.REPORT_FORMATS (the
    # same nine names ``info`` advertises). Every occurrence is collected rather
    # than last-wins-overwritten so that two conflicting spellings can be
    # reported as the usage error they are instead of silently resolving to
    # whichever came last. ``None`` after the loop = flag absent, and the config
    # value or the built-in 'text' fills it in.
    format_flags = []
    # --baseline switches ``validate`` into REGRESSION-DIFF mode: grade the
    # invoice now, compare against a stored json report, and fail ONLY on a
    # fatal that was not already there. The work is not done here — it is
    # DELEGATED to einvoice.report's load_baseline/build_diff at dispatch, the
    # same way --explain delegates (see :func:`_run_explain`) — so there is
    # exactly one diff implementation and one einvoice-conformance-diff/v1
    # document in the wheel. Parsed globally like --profile/--lang, RESTRICTED
    # to ``validate`` below. See :data:`ENTRY_POINT_CAPABILITIES`.
    baseline_path = None
    # --issued-at carries the CALLER's grading timestamp into the receipt body
    # as the already-defined optional ``issued_at`` field (see
    # einvoice.receipt.build_receipt). Deliberately caller-supplied: a receipt
    # that stamped itself with its own wall clock would tell the recipient
    # nothing, while a value taken from the CI job's own clock record is a
    # claim the recipient can check against something else. So NOTHING here
    # reads a clock, and there is no "use now" spelling — ``None`` means the
    # flag was absent and the receipt keeps today's exact bytes (no key at
    # all). Parsed globally like --baseline, RESTRICTED to ``receipt`` BUILD
    # below. The value is passed through verbatim: this repo has no timestamp
    # convention to impose, so only an empty/missing value is refused (it
    # would put an empty string in a hashed body and mean nothing).
    issued_at = None
    # Did the USER type --lang / --fail-on on this command line? The resolved
    # values below always have a value (config or built-in default), so these
    # two booleans are the only way to tell "asked for" from "defaulted" — and
    # that distinction is what lets --baseline refuse an EXPLICIT --lang or
    # --fail-on (neither means anything to a machine-facing diff document)
    # without breaking a project whose .einvoice.toml happens to set them.
    saw_lang_flag = False
    saw_fail_on_flag = False
    rest = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--baseline":
            if i + 1 >= len(args):
                sys.stderr.write(
                    "error: --baseline needs a value: the path of a stored "
                    "json report to diff against\n" + USAGE + "\n")
                return EXIT_USAGE
            baseline_path = args[i + 1]
            i += 2
            continue
        if a.startswith("--baseline="):
            baseline_path = a.split("=", 1)[1]
            i += 1
            continue
        # Both spellings, exactly as --baseline above: the space form and the
        # ``=`` form must be interchangeable, so a Makefile and a shell script
        # produce the same receipt bytes.
        if a == "--issued-at":
            if i + 1 >= len(args):
                sys.stderr.write(
                    "error: --issued-at needs a value: the grading timestamp "
                    "to record in the receipt body (you supply it — the tool "
                    "never reads a clock), e.g. einvoice receipt --issued-at "
                    "2026-01-02T03:04:05Z invoice.xml\n" + USAGE + "\n")
                return EXIT_USAGE
            issued_at = args[i + 1]
            i += 2
            continue
        if a.startswith("--issued-at="):
            issued_at = a.split("=", 1)[1]
            i += 1
            continue
        if a == "--format":
            if i + 1 >= len(args):
                sys.stderr.write(
                    "error: --format needs a value: one of %s\n%s\n"
                    % (", ".join(REPORT_FORMATS), USAGE))
                return EXIT_USAGE
            format_flags.append(args[i + 1])
            i += 2
            continue
        if a.startswith("--format="):
            format_flags.append(a.split("=", 1)[1])
            i += 1
            continue
        if a == "--fail-on":
            if i + 1 >= len(args):
                sys.stderr.write(
                    "error: --fail-on needs a value\n" + USAGE + "\n")
                return EXIT_USAGE
            fail_on = args[i + 1]
            saw_fail_on_flag = True
            i += 2
            continue
        if a.startswith("--fail-on="):
            fail_on = a.split("=", 1)[1]
            saw_fail_on_flag = True
            i += 1
            continue
        if a == "--profile":
            if i + 1 >= len(args):
                sys.stderr.write("error: --profile needs a value\n" + USAGE + "\n")
                return EXIT_USAGE
            profile = args[i + 1]
            i += 2
            continue
        if a.startswith("--profile="):
            profile = a.split("=", 1)[1]
            i += 1
            continue
        if a == "--lang":
            if i + 1 >= len(args):
                sys.stderr.write("error: --lang needs a value\n" + USAGE + "\n")
                return EXIT_USAGE
            lang = args[i + 1]
            saw_lang_flag = True
            i += 2
            continue
        if a.startswith("--lang="):
            lang = a.split("=", 1)[1]
            saw_lang_flag = True
            i += 1
            continue
        rest.append(a)
        i += 1
    args = rest

    # Config-file defaults (.einvoice.toml first, else [tool.einvoice] in
    # ./pyproject.toml — einvoice/config.py). Resolved exactly ONCE, here at
    # arg-parse level, so validate and validate-batch (and every other
    # subcommand) share a single resolution — never per-subcommand copies.
    # Precedence: explicit CLI flag > config file > built-in default. A config
    # problem (unknown key, non-string value, unreadable file) is the SAME
    # usage error a bad flag is: one actionable ``error:`` line on stderr,
    # exit 2, never silently swallowed. An invalid VALUE for a recognized key
    # ('lang'/'fail-on') deliberately falls through to the very vocabulary
    # checks below that a bad flag hits, so both sources share one error path.
    # With no config file, cfg == {} and every default below is byte-identical
    # to the historical contract.
    try:
        cfg, cfg_source = load_config_with_source()
    except ConfigError as exc:
        sys.stderr.write("error: %s\n%s\n" % (exc, USAGE))
        return EXIT_USAGE
    # --format / --json are two spellings of ONE setting, so they are resolved to
    # a single value — but only after the two ways of asking for two different
    # things at once are refused outright. Neither is allowed to become a silent
    # last-wins surprise: a CI author who writes both meant one of them, and
    # guessing which would corrupt an artifact quietly.
    format_flag = None
    if format_flags:
        distinct = sorted(set(format_flags))
        if len(distinct) > 1:
            sys.stderr.write(
                "error: conflicting --format values (%s) — pass it once\n%s\n"
                % (", ".join(repr(v) for v in distinct), USAGE))
            return EXIT_USAGE
        format_flag = distinct[0]
        if as_json:
            sys.stderr.write(
                "error: --json and --format cannot be combined; --json is the "
                "alias for --format json, so pass one of them\n%s\n" % USAGE)
            return EXIT_USAGE
    # ONE resolution seam (flag > config > default), shared with --show-config:
    # the effective value AND its source for each of format/fail-on/lang/profile
    # come from the same helper, so an observability report can never drift from
    # what a real run uses. ``as_json`` here is the raw --json flag (True iff
    # passed); it is REASSIGNED below to the resolved format.
    resolved = _resolve_output_settings(cfg, cfg_source, fail_on, lang, as_json,
                                        format_flag, profile)
    _resolved_by_name = {name: (value, source)
                         for name, value, source in resolved}
    fmt = _resolved_by_name["format"][0]
    fail_on = _resolved_by_name["fail-on"][0]
    lang = _resolved_by_name["lang"][0]
    # ONE ``profile`` local, resolved once here, is what validate /
    # validate-batch / receipt each read below — so the config-file ``profile``
    # key reaches all three subcommands without a second lookup in any of them.
    profile = _resolved_by_name["profile"][0]
    # Vocabulary check for the output form. Two sources, two vocabularies, one
    # exit code (2) and one shape of actionable message:
    #
    #   * an explicit ``--format`` is checked against the FULL registry
    #     ``einvoice.report.REPORT_FORMATS`` — the identical nine-name list
    #     ``einvoice info`` advertises and ``report.py``'s own --format validates
    #     against, read from that registry so a newly registered emitter needs no
    #     edit here and a format can never be advertised but unaccepted;
    #   * the config-FILE ``format`` key keeps its historical two-value
    #     vocabulary (OUTPUT_FORMATS) and its historical message naming the
    #     config as the source: a project-wide default also applies to ``info``
    #     and ``receipt --verify``, where a SARIF body is meaningless.
    #
    # An explicit ``--json`` resolves 'json'/flag with format_flag None, so it
    # takes the config arm and passes, exactly as before.
    if format_flag is not None:
        if fmt not in REPORT_FORMATS:
            sys.stderr.write(
                "error: unknown format %r (choose from %s)\n%s\n"
                % (fmt, ", ".join(REPORT_FORMATS), USAGE))
            return EXIT_USAGE
    elif fmt not in OUTPUT_FORMATS:
        sys.stderr.write(
            "error: unknown format %r in config (choose from %s)\n%s\n"
            % (fmt, ", ".join(OUTPUT_FORMATS), USAGE))
        return EXIT_USAGE
    as_json = fmt == "json"

    if profile not in PROFILES:
        sys.stderr.write("error: unknown profile %r (choose from %s)\n%s\n"
                         % (profile, ", ".join(PROFILES), USAGE))
        return EXIT_USAGE
    if lang not in SUPPORTED_LANGS:
        sys.stderr.write("error: unknown lang %r (choose from %s)\n%s\n"
                         % (lang, ", ".join(SUPPORTED_LANGS), USAGE))
        return EXIT_USAGE
    if fail_on not in FAIL_ON_LEVELS:
        sys.stderr.write("error: unknown --fail-on value %r (choose from %s)\n%s\n"
                         % (fail_on, ", ".join(FAIL_ON_LEVELS), USAGE))
        return EXIT_USAGE

    # ``--show-config`` prints the resolved settings + their source and exits 0.
    # Dispatched HERE — after config resolution and every vocabulary check above
    # (so a bad config still errors exit 2, exactly as a real run would) but
    # BEFORE any subcommand/file handling — so it reads no input file, validates
    # nothing, and takes NO subcommand argument. Read-only, stderr-clean; mirrors
    # ``info``. ``resolved`` is the shared triple list, so its reported values and
    # sources are byte-for-byte what a real validate run would use.
    if show_config:
        return _run_show_config(resolved)

    # A DELEGATED format (sarif/junit/gitlab/github/azure/html/badge) is a
    # CONFORMANCE REPORT of an invoice, so it only means something on the two
    # validating subcommands. Asking ``info`` or ``receipt`` for one used to be
    # impossible (the flag did not exist); now that it does, say so instead of
    # silently falling back to that subcommand's own output — the same discipline
    # ``--verify`` already applies outside ``receipt``. ``text``/``json`` are NOT
    # restricted: they are the output forms every subcommand has always had, and
    # ``--format json`` must stay an exact alias of ``--json`` everywhere.
    if (format_flag is not None and fmt in DELEGATED_FORMATS
            and not (args and args[0] in ("validate", "validate-batch"))):
        sys.stderr.write(
            "error: --format %s emits a conformance report and is only valid "
            "for validate / validate-batch\n%s\n" % (fmt, USAGE))
        return EXIT_USAGE

    # ``--baseline`` is the SAME discipline one notch narrower: a regression
    # diff compares ONE invoice against ONE stored report, so it means
    # something only on ``validate``. ``validate-batch`` grades many files into
    # an aggregate document with no single baseline to diff, and ``receipt`` /
    # ``info`` produce no conformance findings at all. Say so at EXIT_USAGE in
    # the voice the DELEGATED_FORMATS refusal above already uses — one error
    # dialect, not two — instead of silently ignoring the flag.
    if baseline_path is not None and not (args and args[0] == "validate"):
        sys.stderr.write(
            "error: --baseline diffs one invoice against one stored report "
            "and is only valid for validate\n%s\n" % USAGE)
        return EXIT_USAGE

    # ``--issued-at`` is the same discipline again, one subcommand over: the
    # value becomes a field of a receipt BODY, so it means something only where
    # a body is being built. Refused — never swallowed — on validate /
    # validate-batch / info (none of which emit a receipt) and, below, on
    # ``receipt --verify``. Both refusals name the flag AND the one place it
    # belongs, so the reader is told where to move it rather than just that
    # they were wrong.
    if issued_at is not None and not (args and args[0] == "receipt"):
        sys.stderr.write(
            "error: --issued-at stamps the caller-supplied grading timestamp "
            "into a receipt body and is only valid for receipt\n%s\n" % USAGE)
        return EXIT_USAGE

    # ``receipt --verify`` is a pure recompute-and-compare over a document that
    # already exists: it changes no field, so a value to WRITE into a body has
    # no meaning there. Accepting it silently would be worse than refusing —
    # the caller would believe a stamp landed on a receipt that was only read.
    if issued_at is not None and verify:
        sys.stderr.write(
            "error: --issued-at applies to building a receipt, not to receipt "
            "--verify, which only re-hashes an existing receipt and changes no "
            "field (drop --verify to build a stamped receipt)\n%s\n" % USAGE)
        return EXIT_USAGE

    # An empty value would put an empty string in the hashed body and assert
    # nothing. Refuse it here rather than inventing a date FORMAT to validate
    # against: this repo has no timestamp convention, and imposing one would be
    # policy the receipt shape never declared.
    if issued_at is not None and not issued_at.strip():
        sys.stderr.write(
            "error: --issued-at needs a non-empty value: the grading timestamp "
            "to record in the receipt body (you supply it — the tool never "
            "reads a clock), e.g. einvoice receipt --issued-at "
            "2026-01-02T03:04:05Z invoice.xml\n%s\n" % USAGE)
        return EXIT_USAGE

    # Flags that mean nothing to a machine-facing diff document are REFUSED,
    # never swallowed (:data:`ENTRY_POINT_CAPABILITIES`). Only an EXPLICIT flag
    # is refused: a project whose .einvoice.toml sets lang/fail-on for its
    # ordinary runs must not be locked out of --baseline by its own config.
    #   * --lang translates the HUMAN summary; a diff document has none. This
    #     is the console-script half of the reasoning einvoice.report already
    #     applies to --lang on a report document.
    #   * --fail-on is a threshold over a verdict; the diff's exit rule is its
    #     own (1 only on a NEW fatal), so a threshold here would do nothing.
    if baseline_path is not None and saw_lang_flag:
        sys.stderr.write(
            "error: --lang applies to the human summary; a --baseline diff is "
            "a machine-facing document and language-neutral (drop --lang, or "
            "drop --baseline for a German summary)\n%s\n" % USAGE)
        return EXIT_USAGE
    if baseline_path is not None and saw_fail_on_flag:
        sys.stderr.write(
            "error: --fail-on does not apply to a --baseline diff: the diff "
            "has its own exit rule (1 only on a NEW fatal, 0 when only "
            "pre-existing fatals remain)\n%s\n" % USAGE)
        return EXIT_USAGE

    # ``info`` is a read-only build introspection: no input file, no
    # validation. Dispatched before the file-driven subcommands; it reuses
    # the already-parsed global ``--json`` flag and accepts NOTHING else —
    # any extra argument or unknown flag is a usage error (exit 2),
    # consistent with the existing argv discipline.
    if args and args[0] == "info":
        if len(args) != 1:
            sys.stderr.write(
                "error: info takes no arguments (got %r)\n%s\n"
                % (" ".join(args[1:]), USAGE))
            return EXIT_USAGE
        return _run_info(as_json)

    # ``validate-batch`` has its own dir|glob dispatch (no stdin, no on-disk
    # single-file check). Handle it before the single-file subcommand parsing
    # so the ``validate``/``receipt`` path below stays byte-for-byte unchanged.
    # It reuses the SAME already-parsed --json/--quiet/--profile flags.
    if args and args[0] == "validate-batch":
        return _run_validate_batch(args[1:], profile, as_json, quiet, fail_on,
                                   fmt, lang)

    if len(args) < 2 or args[0] not in VALID_SUBCOMMANDS:
        # Distinguish a genuine MISTYPED subcommand (name it + the valid set,
        # the actionable first-run message) from the bare no-subcommand or
        # valid-subcommand-with-missing-file case (unchanged: plain USAGE, no
        # false "unknown subcommand"). The choice list is COMMAND_SURFACE (the
        # DOCUMENTED set, same source ``--help`` is guarded against), not the
        # narrower dispatch tuple: a user who mistyped needs to see that ``info``
        # and ``--show-config`` exist too. Membership below stays on
        # VALID_SUBCOMMANDS — that is dispatch, and it is untouched.
        # ``validate-batch``/``info`` are already
        # dispatched above, so a token in VALID_SUBCOMMANDS reaching here is
        # ``validate``/``receipt`` with a missing file argument.
        if args and args[0] not in VALID_SUBCOMMANDS:
            sys.stderr.write(
                "error: unknown subcommand %r (choose from %s)\n%s\n"
                % (args[0], ", ".join(COMMAND_SURFACE), USAGE))
        else:
            sys.stderr.write(USAGE + "\n")
        return EXIT_USAGE
    if len(args) > 2:
        # Name the offending token(s). A mistyped flag (e.g. ``--badflag``)
        # is the common ERP first-run slip: it is not consumed by the global
        # flag parser and lands here as a stray positional, so surface any
        # flag-looking leftovers first, else the surplus positional args.
        leftover = args[1:]
        unknown_flags = [a for a in leftover if a.startswith("-") and a != "-"]
        offending = unknown_flags if unknown_flags else args[2:]
        if not unknown_flags and args[0] == "validate":
            # SURPLUS POSITIONALS ON ``validate`` ARE ALMOST ALWAYS THE BATCH
            # COMMAND SPELLED THE NATURAL WAY. ``einvoice validate *.xml`` is
            # what a shell user types first; until now it answered a bare
            # ``error: unexpected argument 'fixed.xml'`` plus ten lines of
            # USAGE and never said the word ``validate-batch`` once — the same
            # dead end this module already diagnosed for ``--baseline``
            # (see ENTRY_POINTS above): nobody decided it, it was simply never
            # noticed. So say WHY and point somewhere, exactly like the
            # ``--explain`` diagnostic. What does NOT change: the stream
            # (stderr), the ``error: `` prefix, the exit code (EXIT_USAGE), the
            # USAGE block, and ``validate`` itself, which still takes exactly
            # ONE invoice — the aggregate-output contract stays
            # ``validate-batch``'s alone.
            sys.stderr.write(
                "error: validate takes one invoice; use validate-batch to "
                "check several in one run; unexpected argument %s\n%s\n"
                % (", ".join(repr(a) for a in offending), USAGE))
            return EXIT_USAGE
        sys.stderr.write(
            "error: unexpected argument %s\n%s\n"
            % (", ".join(repr(a) for a in offending), USAGE))
        return EXIT_USAGE

    subcommand = args[0]
    path = args[1]

    # ``--verify`` is meaningful ONLY for ``receipt`` (it re-checks a receipt
    # document); on any other subcommand it is a usage error, never silently
    # ignored.
    if verify and subcommand != "receipt":
        sys.stderr.write(
            "error: --verify is only valid for the receipt subcommand\n"
            + USAGE + "\n")
        return EXIT_USAGE

    # ``validate -`` reads the invoice XML from stdin. The bytes are staged to a
    # temp file and validated through validate_file/parse_file exactly as any
    # on-disk invoice would be — the SAME DTD/XXE/resource-hardened parser
    # (einvoice._xmlsec) applies unchanged; stdin does not get a relaxed path.
    # ``display_path`` is what appears in the report/summary ("-" for stdin);
    # ``path`` is the real filesystem path handed to the validator.
    display_path = path
    tmp_path = None
    if path == "-" and subcommand == "validate":
        # MEASURED defect this guards (2026-07-17): with fd 0 closed at
        # startup (`einvoice validate - 0<&-`) CPython sets ``sys.stdin`` to
        # None, so ``sys.stdin.buffer`` raised an AttributeError traceback
        # with Python's generic exit 1. Both stdin failure modes (no stdin at
        # all, or a read that fails at the OS level) are now the same
        # actionable usage error naming ``-`` and the reason.
        if sys.stdin is None:
            sys.stderr.write("error: cannot read -: stdin is closed\n")
            return EXIT_USAGE
        try:
            data = sys.stdin.buffer.read()
        except OSError as exc:
            sys.stderr.write("error: cannot read -: %s\n"
                             % (exc.strerror or exc))
            return EXIT_USAGE
        fd, tmp_path = tempfile.mkstemp(suffix=".xml", prefix="einvoice-stdin-")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
        except BaseException:
            os.unlink(tmp_path)
            raise
        path = tmp_path
    # OS-level input triage for the single-file subcommands (validate/receipt
    # only — validate-batch has its own resilience-tested dispatch above).
    # ``os.path.isfile`` is False for all three states below, but each gets
    # its ACCURATE reason: before this split, a directory or a dangling
    # symlink was reported as "no such file" — non-zero and traceback-free,
    # but naming the wrong cause. All three stay on the documented usage
    # code (2): the tool was pointed at something that cannot be an invoice
    # file, and no validation happened.
    elif os.path.isdir(path):
        sys.stderr.write(
            "error: is a directory (expected a single invoice file; "
            "use validate-batch for directories): %s\n" % display_path)
        return EXIT_USAGE
    elif os.path.islink(path) and not os.path.exists(path):
        sys.stderr.write(
            "error: dangling symlink (its target does not exist): %s\n"
            % display_path)
        return EXIT_USAGE
    elif not os.path.isfile(path):
        sys.stderr.write("error: no such file: %s\n" % display_path)
        return EXIT_USAGE

    try:
        if subcommand == "receipt":
            # ``receipt --verify <receipt.json>`` is CHECK mode: re-hash an
            # existing receipt document and compare, changing no verdict. It is
            # dispatched BEFORE the build path so the byte-for-byte build
            # behaviour below is untouched when --verify is absent.
            if verify:
                return _run_receipt_verify(path, display_path, as_json=as_json)
            # A conformance receipt always emits a canonical JSON document (the
            # receipt IS the output); the exit code mirrors the verdict so it can
            # gate a build. Not-well-formed input is folded into a FAIL receipt by
            # build_receipt, so nothing here raises NotWellFormed. --quiet does
            # not apply to receipt (the receipt is the whole output).
            # ``issued_at=None`` (the flag absent) is the historical call
            # verbatim: build_receipt omits the key entirely, so the bytes and
            # the content_sha256 are unchanged. A supplied value goes into the
            # canonical body and therefore into the hash — which is the point.
            #
            # NO CONTAINER BRANCH HERE, DELIBERATELY (T-VHPDF.1): a Factur-X /
            # ZUGFeRD PDF is reduced to its embedded invoice XML INSIDE
            # build_receipt, not at this call site the way the ``validate``
            # branch below does it. A receipt is the artifact handed to a third
            # party as proof, so "the verdict describes the invoice you gave me"
            # has to hold for every caller of einvoice.receipt, not only for
            # this one — see the two decision paragraphs in einvoice/receipt.py
            # (where the hop lives, and which subject input_sha256 hashes). A
            # container this extractor cannot open still lands here as a FAIL
            # receipt with exit 1: receipt never mints the exit-3 row.
            receipt = build_receipt(path, profile=profile, issued_at=issued_at)
            sys.stdout.write(canonical_json(receipt) + "\n")
            return (EXIT_OK if receipt["receipt"]["verdict"] == "PASS"
                    else EXIT_FAIL)

        # ``validate --format <fmt>`` for one of the seven DELEGATED_FORMATS is
        # rendered by einvoice.report's single emitter dispatch, graded by THIS
        # subcommand's resolved profile and --fail-on threshold. Dispatched INSIDE
        # this try so the BrokenPipeError (141) and OS-read-error (2) arms below
        # cover it exactly as they cover the text/JSON forms. The text and json
        # forms fall through to the untouched code below, so with --format absent
        # — or set to text/json — not a byte of the historical behaviour changes.
        #
        # PDFs GO THROUGH HERE TOO (T-VHERG.5). ``report.build_report`` already
        # dispatches on the ``%PDF-`` magic and extracts the Factur-X/ZUGFeRD
        # container zero-dependency, so a container reaching this delegation is
        # graded and rendered by exactly the code that grades and renders one on
        # the ``python3 -m einvoice.report`` surface — nothing is reimplemented
        # here. (Until T-VHERG.5 a PDF was excluded from this branch to keep it
        # on the old XML-only exit-3 row; that exclusion is gone with the
        # single-file refusal it existed to protect.)
        # ``validate --baseline <prev-report.json>`` is REGRESSION-DIFF mode.
        # Dispatched here, ahead of the delegated-format branch, so that an
        # incompatible ``--format`` reaches einvoice.report's OWN refusal
        # (report.py rejects --baseline with every non-json form) instead of
        # being answered twice in two dialects — the refusal is TRANSLATED
        # into this entry point's dialect by :func:`_run_validate_baseline`,
        # never re-derived here.
        if baseline_path is not None:
            return _run_validate_baseline(path, baseline_path, profile,
                                          format_flag)

        if fmt in DELEGATED_FORMATS:
            return _run_validate_format(path, display_path, fmt, profile,
                                        fail_on, lang)

        # Factur-X / ZUGFeRD PDF/A-3 container (T-VHERG.5). The dominant
        # delivery form under the German mandate is EN 16931 XML wrapped in a
        # PDF/A-3, and it is the first file an ERP developer hands this binary;
        # until now `einvoice validate invoice.pdf` read the container bytes as
        # XML and died on the S-WF exit-3 row while the very same wheel graded
        # that file correctly via `einvoice.report` and `validate-batch`.
        #
        # ONE SEAM, NO SECOND READER: reduce the container to its embedded
        # invoice XML AS EARLY AS POSSIBLE with the already-shipped zero-dep
        # extractor, then hand those bytes to the UNTOUCHED code below via
        # :func:`_invoice_input`. From that line on a PDF *is* an ordinary
        # graded invoice — the default text summary, ``--json`` and every
        # delegated format are produced by the same statements that produce
        # them for an XML file, so no second output shape can appear and the
        # PDF path cannot drift from the XML path. No new dependency, no new
        # parser, no rule change: identical bytes in, identical verdict out
        # (asserted against direct XML validation in test_pdf_container.py).
        pdf_xml = None
        if is_pdf_file(path):
            try:
                pdf_xml = pdf_container.extract_invoice_xml(path)
            except pdf_container.UnsupportedContainer as exc:
                return _report_unsupported_container(
                    display_path, exc, as_json=as_json, profile=profile)

        try:
            result = validate_file(_invoice_input(path, pdf_xml),
                                   profile=profile)
        except NotWellFormed as exc:
            if as_json:
                sys.stdout.write(json.dumps({
                    **envelope_metadata(display_path, profile,
                                        versioned=False),
                    "valid": False,
                    "error": "not-well-formed",
                    "message": str(exc),
                }, indent=2) + "\n")
            else:
                # First-run ergonomics (T-VHUX.4, measured 2026-07-22): the most
                # common wrong-file-type mistake landed on the bare parser
                # detail with no route forward — a JSON/CSV export fed to
                # `validate` learned nothing about the shapes this tool takes.
                # The first line is byte-identical to before (its prefix is
                # pinned by test_exit_codes.py / test_stdout_purity.py), the
                # --json payload keeps every key and value it carried (T-VHPROFDISC.1
                # only PREPENDED the shared `profile` disclosure), and the exit
                # code stays the documented EXIT_PARSE=3.
                #
                # Since T-VHERG.5 a PDF no longer reaches this arm as a
                # *container* problem — an unreadable container is answered by
                # _report_unsupported_container above. Reaching here WITH a PDF
                # input means the container opened but the XML it carries is
                # itself ill-formed, so say exactly that instead of sending the
                # user to a sibling command that would fail identically.
                #
                # T-VHUX2.3 (measured 2026-07-25): the non-PDF arm below used to
                # teach the PDF route as `python3 -m einvoice.report
                # <invoice.pdf>`. That was stale by two tasks — `einvoice
                # validate <invoice.pdf>` opens the container itself since
                # T-VHERG.5 and returns PASS/exit 0 on corpus/pdf/
                # facturx-valid.pdf — so the tool was routing first-run users
                # off the console script it installs, for a capability that
                # script already has. Both accepted input shapes are now named
                # as commands the installed binary can actually execute, and
                # both program tokens come from PROG so they track the console
                # script's real name. Unchanged on purpose: the leading
                # "S-WF: input is not well-formed XML" line (pinned by
                # test_exit_codes.py / test_stdout_purity.py), the
                # "not a PDF container either" discriminator (asserted present
                # here and ABSENT on the PDF arm by test_robustness.py), every
                # key the --json payload already carried (T-VHPROFDISC.1 only
                # PREPENDED `profile`), and EXIT_PARSE=3.
                sys.stderr.write(
                    "S-WF: input is not well-formed XML: %s\n" % exc)
                if pdf_xml is not None:
                    sys.stderr.write(
                        "  hint: this file is a PDF whose Factur-X/ZUGFeRD "
                        "container opened, but the invoice XML embedded in it "
                        "is not well-formed — the defect is in the attachment, "
                        "not in the PDF wrapper\n")
                else:
                    sys.stderr.write(
                        "  hint: not a PDF container either — supported "
                        "inputs are a UBL/CII e-invoice as well-formed XML "
                        "('%(p)s validate <invoice.xml>') or a "
                        "Factur-X/ZUGFeRD PDF/A-3 container "
                        "('%(p)s validate <invoice.pdf>')\n" % {"p": PROG})
            return EXIT_PARSE

        # Surface the distinct 'syntax-binding' category (the UBL
        # absence-restriction / cardinality / existence asserts of
        # einvoice.syntax_binding_eval) via the SAME projection report.py uses —
        # reused verbatim, no evaluator re-implementation. These findings are
        # reported as WARNINGS and NEVER change `valid` or the process exit code:
        # exit stays driven solely by fatal business-rule violations,
        # byte-identical to today. validate_file already parsed this file cleanly
        # above, so this re-parse through the identical hardened parser cannot
        # raise NotWellFormed. _invoice_input hands it a FRESH reader over the
        # same bytes, so a PDF container is re-read from the already-extracted
        # attachment rather than from disk (the file is opened exactly once).
        root = parse_file(_invoice_input(path, pdf_xml))
        sb = syntax_binding_section(root)

        # PROFILE-DECLARATION NOTICE (T-VHPROF.2). Computed by the SINGLE
        # decision function in einvoice.report — the whole point of that task
        # was that this entry point and `python3 -m einvoice.report` disagreed
        # about a document declaring the XRechnung CIUS while being graded under
        # --profile en16931, so there is no second implementation here, only a
        # call. Advisory only: it does not touch `result`, `valid` or the exit
        # code, which stay driven solely by fatal business-rule violations.
        profile_notice = profile_notice_for_root(root, profile)

        # HUMAN SURFACE: exactly ONE line, on STDERR, following the precedent
        # report.BASELINE_PROFILE_UNCHECKED already set for "we could not check
        # what you probably meant". STDERR is deliberate and not squeamishness:
        # test_stdout_purity.py pins stdout as a parseable document per format,
        # and the verdict line must stay the first thing on stdout and must
        # still start with "PASS:". It is NOT suppressed by --quiet: --quiet
        # silences the human SUMMARY on stdout, and a CI run that opted into
        # quiet is precisely the run that would otherwise never learn its
        # invoice asked for a rule set that was never applied.
        if profile_notice is not None and not as_json:
            sys.stderr.write("note: %s\n" % profile_notice["message"])

        if as_json:
            # WHICH RULE SET GRADED THE RUN (T-VHPROFDISC.1). Until now this
            # document said `valid: false` without ever saying what it was
            # measured against, so a `validate --json` capture could not be fed
            # back through `--baseline` as a profile-checkable baseline: the
            # gate degraded to a stderr `note:` and every documented CI recipe
            # had to drop out to `python3 -m einvoice.report` for the capture
            # step alone.
            #
            # `profile` comes from report.envelope_metadata — the SAME function
            # that stamps the header of `python3 -m einvoice.report --format
            # json` and of every per-file entry of `validate-batch --json`.
            # There is no second serialiser: change the key there and all three
            # surfaces move together.
            #
            # `versioned=False` is deliberate and is explained in full at
            # envelope_metadata: this surface carries no `fatal_count` /
            # `warning_count`, which report.schema.json makes REQUIRED of an
            # `einvoice-conformance-report/v1` document, so claiming the schema
            # id here would publish a document that fails its own schema. The
            # four aggregate/versioning fields therefore stay report-only and
            # remain declared divergences in test_json_surface_parity.py.
            #
            # DISCLOSURE ONLY: `profile` is the profile this run ALREADY
            # resolved (flag, config file, or the unchanged default) — recorded,
            # never chosen. `valid`, the violations array and the exit code
            # below are untouched.
            out = envelope_metadata(display_path, profile, versioned=False)
            # `to_dict` re-states `source` with the identical value, so the
            # merge cannot change it; it only fixes the key ORDER as
            # source, profile, valid, ... — the same order the versioned report
            # uses after its two header keys.
            out.update(result.to_dict(source=display_path))
            # Adds the `syntax_bindings` array + its two count fields to the
            # existing result shape; the original keys and their values stay
            # byte-identical.
            out.update(sb)
            # Same conditional key, same dict, same sentence as the report
            # document carries — so one consumer parser reads either surface
            # (pinned by test_json_surface_parity.py).
            if profile_notice is not None:
                out[PROFILE_NOTICE_KEY] = profile_notice
            sys.stdout.write(json.dumps(out, indent=2) + "\n")
        elif not quiet:
            if result.ok:
                non_fatal = len(result.violations)
                suffix = (" — %d non-fatal warning(s) reported" % non_fatal
                          if non_fatal else "")
                sys.stdout.write("PASS: %s (all implemented fatal rules, "
                                 "profile=%s)%s\n"
                                 % (display_path, profile, suffix))
                # MEASURED defect this fixes (T-VHUX2, 2026-07-25): the line
                # above announced "N non-fatal warning(s) reported" and then
                # refused to say WHAT they were, even though --json had carried
                # the whole finding all along. A green build that hides its own
                # advisories reads as untrustworthy, and the reader's only
                # recourse was to re-run with another flag.
                #
                # The listing is strictly additive and cannot be mistaken for a
                # FAIL: the verdict line still comes first and still starts with
                # "PASS:", every added line is INDENTED (so the stdout-purity
                # prefix guard and any `grep '^FAIL'` keep their meaning), and
                # the exit code below is untouched — result.ok is not consulted
                # here beyond choosing this branch.
                if non_fatal:
                    # The label is careful about the exit code: these findings
                    # never move the VERDICT (it stays PASS by construction —
                    # result.ok is what selected this branch), but --fail-on
                    # warning/information deliberately DOES gate the exit code
                    # on them, so claiming "never changes the exit code" here
                    # would be false for exactly the users who opted into that.
                    sys.stdout.write(
                        "  non-fatal findings (advisory — verdict stays PASS; "
                        "only --fail-on gates on them):\n")
                for v in result.violations[:_NON_FATAL_LIST_CAP]:
                    # Same message resolution as the FAIL path, so --lang de
                    # keeps surfacing the official German text where the rule
                    # carries one — and the same position convention
                    # (T-VHLOC.3 `file:line`, T-VHLOC.6 insertion point). All
                    # three line-bearing rules (BR-CL-01 / -04 / -05) are FATAL
                    # today, so no advisory finding reaches this branch with a
                    # source line; an advisory ABSENCE can be anchored though
                    # (BR-DE-TMP-32 is information-severity), so this arm does
                    # render an insertion point when one resolves.
                    sys.stdout.write(
                        "    [%s] %s: %s%s\n"
                        % (_severity(v), v.rule_id,
                           resolve_message(v.rule_id, v.message, lang),
                           _position_suffix(
                               display_path, getattr(v, "source_line", None))
                           or _insertion_point_suffix(
                               display_path,
                               getattr(v, "insertion_point_line", None))))
                if non_fatal > _NON_FATAL_LIST_CAP:
                    # Honest about the truncation AND about the exact flag that
                    # shows everything — never a vague "see the JSON output".
                    sys.stdout.write(
                        "    ... %d more not shown — use --format json for "
                        "all %d\n"
                        % (non_fatal - _NON_FATAL_LIST_CAP, non_fatal))
            else:
                v = next(x for x in result.violations
                         if _severity(x) == "fatal")
                # --lang de surfaces the official German message where the rule
                # carries one (BR-DE family); every other rule keeps its English
                # message. Only the DISPLAY string changes — rule_id/element and
                # the exit code are untouched.
                message = resolve_message(v.rule_id, v.message, lang)
                # MEASURED defect this fixes (T-VHLOC.3, 2026-07-26): the
                # headline named the offending element as an XPath and stopped
                # there, while the engine had already stamped the concrete
                # 1-based `source_line` for attributable findings (T-VHDIAG.1)
                # and json/sarif/github/azure/gitlab were all rendering it. An
                # XPath is a structural address; `file:line` is the one an
                # editor and a terminal linkify, so the position is APPENDED to
                # the existing "offending element" line — no new line, no new
                # section. A finding the engine could not attribute prints the
                # historic bytes exactly (`_position_suffix` returns ""); a
                # guessed line 0/1 would be worse than none.
                #
                # T-VHLOC.6 completes that line for the OTHER half of the
                # findings. An absence has no offending element to attribute
                # (its XPath names something that is NOT there), so when the
                # engine resolved an insertion point it is rendered here in its
                # own distinctly worded shape — "(insertion point
                # broken.xml:28)", never "at broken.xml:28", because 28 is
                # where the fix GOES and nothing on it is wrong. Worked example,
                # the file our own onboarding docs tell a stranger to run:
                #   FAIL: examples/01-missing-fields/broken.xml
                #     BR-DE-2: The group 'SELLER CONTACT' (BG-6) must be …
                #     offending element: cac:AccountingSupplierParty/cac:Party/
                #     cac:Contact (insertion point …/broken.xml:28)
                sys.stdout.write(
                    "FAIL: %s\n  %s: %s\n  offending element: %s%s\n"
                    % (display_path, v.rule_id, message, v.element,
                       _position_suffix(display_path,
                                        getattr(v, "source_line", None))
                       or _insertion_point_suffix(
                           display_path,
                           getattr(v, "insertion_point_line", None))))
                # MEASURED defect this fixes (T-VHUX2, 2026-07-25): the failure
                # output handed over a rule id and stopped, while this very
                # wheel ships `--explain` (the EN+DE remediation catalog) and
                # the 297 indexable rule pages — and named neither. The reader
                # was left to guess what BR-DE-2 wants.
                #
                # Both routes are derived from the violation IN HAND, never
                # from a hard-coded example id, so they can never point at a
                # rule the run did not actually hit.
                #
                # The rule page is offered ONLY when the catalog really has an
                # entry for this id (the page surface is generated from that
                # same catalog), so we never advertise a URL that 404s. The
                # lookup is wrapped because a wheel shipped WITHOUT the packaged
                # catalog must degrade to "--explain only", never to a
                # traceback on a verdict path (see remediation.cached_catalog's
                # note on the 0.4.2 wheel).
                try:
                    catalogued = bool(entry_for(v.rule_id))
                except (OSError, ValueError, KeyError):
                    catalogued = False
                sys.stdout.write("  how to fix: einvoice --explain %s\n"
                                 % v.rule_id)
                if catalogued:
                    # ONE origin for the whole codebase: report.rule_page_url(),
                    # which spells SARIF_RULE_HELP_BASE_URL + id + "/" — the
                    # identical string gen_site.py builds its rule-page URLs
                    # from (BASE_URL + "/rules/"). No second origin literal and
                    # no second concatenation are introduced here, and gen_site
                    # is deliberately NOT imported — it is not part of the wheel.
                    sys.stdout.write(
                        "  rule page:  %s\n" % rule_page_url(v.rule_id))
                # MEASURED defect this fixes (T-VHFULL.1, 2026-07-25): the
                # headline above is the whole default report, so a run that had
                # already computed 12 findings printed exactly ONE of them and
                # exited. examples/01-missing-fields/broken.xml is the small
                # case: --format json carries BR-DE-2, BR-DE-15 and
                # BR-DE-TMP-32, `validate-batch` counts "2 fatal", and the
                # default text said "BR-DE-2" and nothing else. Since
                # --format text is byte-identical to the default there was no
                # human-readable route to finding two at all, which turned one
                # validation into a fix-and-re-run round trip per rule.
                #
                # Nothing above this point changed: the verdict line is still
                # first and still the ONLY line starting with "FAIL", the rule
                # id / message / offending element / how-to-fix / rule-page
                # block is byte-identical, every line added here is INDENTED
                # (so the stdout-purity prefix guard and any `grep '^FAIL'`
                # keep their meaning), and the exit code is decided far below
                # from `result`, not from anything rendered here.
                #
                # Shape, cap and truncation wording are DELIBERATELY the PASS
                # path's (see ~40 lines up): one convention for "here is a
                # finding", one `_NON_FATAL_LIST_CAP`, one honest sentence that
                # names the exact flag carrying everything.
                total = len(result.violations)
                fatal_total = sum(1 for x in result.violations
                                  if _severity(x) == "fatal")
                sys.stdout.write(
                    "  %d finding(s) total: %d fatal, %d non-fatal "
                    "(--format json carries every field of each)\n"
                    % (total, fatal_total, total - fatal_total))
                # `is not v` — identity, not equality: two findings of the same
                # rule on different lines must both survive, and only the ONE
                # object already detailed in the headline is dropped.
                others = [x for x in result.violations if x is not v]
                if others:
                    sys.stdout.write("  also violated:\n")
                for x in others[:_NON_FATAL_LIST_CAP]:
                    # Same message resolution as the headline, so --lang de
                    # surfaces the official German text on these lines too —
                    # and the same position convention (T-VHLOC.3 `file:line`
                    # for a proven error site, T-VHLOC.6 "(insertion point
                    # file:line)" for an anchorable absence), so a reader does
                    # not have to re-run the tool per rule to learn where the
                    # second finding lives. Findings the engine could place
                    # neither way keep their exact previous bytes.
                    sys.stdout.write(
                        "    [%s] %s: %s%s\n"
                        % (_severity(x), x.rule_id,
                           resolve_message(x.rule_id, x.message, lang),
                           _position_suffix(
                               display_path, getattr(x, "source_line", None))
                           or _insertion_point_suffix(
                               display_path,
                               getattr(x, "insertion_point_line", None))))
                if len(others) > _NON_FATAL_LIST_CAP:
                    # Identical honesty to the PASS path: say how many were
                    # omitted and name the flag that shows all of them. "all %d"
                    # is the TOTAL, not len(others), because that is what
                    # --format json actually carries — the headline violation is
                    # in the JSON too, and quoting 13 next to a "14 finding(s)"
                    # line one row up would read as a discrepancy.
                    sys.stdout.write(
                        "    ... %d more not shown — use --format json for "
                        "all %d\n"
                        % (len(others) - _NON_FATAL_LIST_CAP, total))
            # Syntax-binding warnings are a separate, non-blocking category —
            # print the count on its own line so the exit-driving FAIL/PASS
            # verdict above stays unambiguous.
            sys.stdout.write("Syntax-binding warnings: %d\n"
                             % sb["syntax_binding_warning_count"])

        # Exit code ONLY (the JSON payload / human summary above are already
        # written and untouched by --fail-on). Default 'fatal' == today's
        # ``EXIT_OK if result.ok else EXIT_FAIL``; a lower threshold trips
        # EXIT_FAIL on warning/information findings too.
        return _result_exit_code(result, fail_on)
    except BrokenPipeError:
        # An early-closed stdout consumer keeps its own documented contract
        # (EXIT_PIPE=141, handled in main()); it must never be folded into
        # the OS-input arm below even though BrokenPipeError is an OSError.
        raise
    except OSError as exc:
        # MEASURED defect this fixes (2026-07-17): an invoice file that
        # exists but cannot be READ (e.g. chmod 000) passed the isfile()
        # check, then open() inside validate_file/build_receipt raised
        # PermissionError — a raw multi-frame traceback on stderr with
        # Python's generic exit 1, indistinguishable from a FAIL verdict.
        # This arm catches exactly the OSError family (FileNotFoundError /
        # PermissionError / IsADirectoryError / ...) that an OS-level input
        # failure raises at this boundary — never a bare except, and never a
        # verdict change: no validation happened, so the honest code is the
        # documented usage error (2), same as a nonexistent path. The message
        # names the offending path AND the OS reason (exc.strerror, e.g.
        # "Permission denied").
        sys.stderr.write("error: cannot read %s: %s\n"
                         % (display_path, exc.strerror or exc))
        return EXIT_USAGE
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


class _Terminated(BaseException):
    """SIGTERM, converted to an exception by the handler :func:`main` installs.
    Raising (instead of dying at the default disposition) lets every
    ``try/finally`` on the stack run — most importantly the ``validate -``
    stdin temp-file unlink in :func:`_main` — before :func:`main` catches it
    and returns the quiet, documented ``EXIT_TERM`` (143).

    It deliberately subclasses ``BaseException``, NOT ``Exception``, for the
    same reason CPython gives ``KeyboardInterrupt`` and ``SystemExit`` that
    base: a shutdown request is not a failure some layer may handle, so no
    defensive ``except Exception`` is allowed to swallow it. When it did
    subclass ``Exception``, the signal landing inside the broad handler in
    ``report.declared_customization_id`` (which wraps the per-file model build
    — the most expensive operation on the batch hot path) was eaten silently:
    ``validate-batch`` ignored the SIGTERM about 20-40% of the time, finished
    the whole corpus and exited 0, the CI SUCCESS code, on a cancelled run.
    :func:`main` catches this class and ``KeyboardInterrupt`` by name, so both
    documented codes (143 and 130) are unaffected by the wider base."""


def _raise_terminated(signum, frame):
    """SIGTERM handler: surface the signal as :class:`_Terminated` at the
    current execution point so cleanup ``finally`` blocks run."""
    raise _Terminated()


def main(argv=None):
    """CLI entry point: :func:`_main` + broken-pipe totality (EXIT_PIPE=141)
    + clean interrupt/termination abort (EXIT_INT=130, EXIT_TERM=143).

    When the stdout consumer exits early (``einvoice validate-batch ... | head``,
    a dying ``jq``, a closed CI log pipe), a stdout write past the OS pipe
    buffer raises BrokenPipeError. Without handling, that surfaces as a raw
    traceback on stderr plus Python's generic exit 1 — indistinguishable from a
    crash. Here it becomes a QUIET exit with the documented ``EXIT_PIPE`` (141
    = 128+SIGPIPE, the shell convention for a pipe-killed process).

    The handler follows the stdlib-recommended pattern (python.org "Note on
    SIGPIPE"): duplicate an ``os.devnull`` fd onto stdout's fd so the
    interpreter-shutdown flush of the buffered stream cannot raise a SECONDARY
    BrokenPipeError traceback, write nothing further, and return 141. The
    ``sys.stdout.flush()`` INSIDE the ``try`` forces any buffered broken-pipe
    write to surface here (not at shutdown), so the exit code is deterministic
    even when the report fits Python's userspace buffer.

    Interrupt/termination (both MEASURED live before the fix, see
    EXIT-CODES.md):

    * SIGINT (Ctrl-C) raised KeyboardInterrupt, which nothing caught — a raw
      multi-frame traceback on stderr for a routine operator abort. Now it is
      caught HERE, exactly mirroring the BrokenPipeError pattern below, and
      becomes a quiet, documented ``EXIT_INT`` (130 = 128+SIGINT). Because
      KeyboardInterrupt propagates as a normal exception, the ``finally`` in
      :func:`_main` has already unlinked the ``validate -`` stdin temp file by
      the time it reaches this handler.
    * SIGTERM's DEFAULT disposition kills the process with no ``finally``
      cleanup at all — measured to leak a stray ``einvoice-stdin-*.xml`` temp
      file when the signal landed while ``validate -`` was mid-validation. So
      a handler installed here converts SIGTERM to :class:`_Terminated`; the
      cleanup runs and the exit is the quiet, documented ``EXIT_TERM``
      (143 = 128+SIGTERM). The previous SIGTERM disposition is restored on
      the way out, so an in-process caller's signal handling is untouched.

    Neither abort path writes anything further: like a broken pipe, an
    interrupt is the operator's plumbing, not a validation outcome — the
    verdict for the aborted run is simply unavailable.

    This wrapper changes NOTHING else: no validation logic, no report bytes,
    no verdicts, and every existing exit code (0/1/2/3/141) is returned
    untouched.
    """
    try:
        # Convert SIGTERM into an exception so cleanup ``finally`` blocks run
        # (the ValueError arm: signal handlers can only be installed in the
        # main thread — an in-process harness on another thread just keeps
        # the default disposition, exactly as before this handler existed).
        _previous_sigterm = signal.signal(signal.SIGTERM, _raise_terminated)
        _restore_sigterm = True
    except ValueError:
        _restore_sigterm = False
    try:
        code = _main(argv)
        sys.stdout.flush()
        return code
    except KeyboardInterrupt:
        # SIGINT / Ctrl-C: quiet documented abort — no traceback, nothing
        # further written. _main's finally already removed any stdin temp file.
        return EXIT_INT
    except _Terminated:
        # SIGTERM, post-cleanup (the handler raised, so every finally ran).
        return EXIT_TERM
    except BrokenPipeError:
        # Point stdout's fd at devnull BEFORE returning: Python flushes
        # sys.stdout at interpreter shutdown, and flushing a broken pipe there
        # would print the classic "Exception ignored ... BrokenPipeError"
        # secondary traceback that this handler exists to prevent.
        try:
            devnull_fd = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull_fd, sys.stdout.fileno())
        except (OSError, ValueError):
            # No real fd behind sys.stdout (e.g. an in-process StringIO
            # harness) — nothing to redirect, and nothing left to flush.
            pass
        return EXIT_PIPE
    finally:
        # Leave the process's SIGTERM disposition exactly as we found it —
        # in-process callers (tests, embedding harnesses) keep their own
        # handler once main() returns.
        if _restore_sigterm and _previous_sigterm is not None:
            signal.signal(signal.SIGTERM, _previous_sigterm)


if __name__ == "__main__":
    sys.exit(main())
