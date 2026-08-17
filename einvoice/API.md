# Embed einvoice as a library

`einvoice` is a zero-dependency, standard-library-only EN 16931 / XRechnung UBL
Invoice validator. Besides the `einvoice validate ...` command line, it exposes
a small, stable **Python embedding API** you can call directly from your own
code — a web upload handler, a message-queue consumer, a batch job, a test.

This document pins that contract: the exact names you may depend on, the shape
of what they return, and the stability guarantee around them.

## The 60-second example

```python
import io
import einvoice

# An EN 16931 UBL invoice you already have in memory as raw bytes. In your app
# this is whatever you received: an HTTP upload, a queue message, a file you
# read yourself. Here we read one of the project's known-good corpus invoices.
with open("corpus/xrechnung-testsuite/src/test/business-cases/"
          "standard/01.01a-INVOICE_ubl.xml", "rb") as fh:
    payload = fh.read()          # -> bytes

# validate_file() accepts a filesystem path OR any binary file-like object
# (anything with .read()), so bytes validate without a temp file.
result = einvoice.validate_file(io.BytesIO(payload), profile="en16931")

print("valid:", result.valid, "  violations:", len(result.violations))
for v in result.violations:
    line = "" if v.source_line is None else " (line %d)" % v.source_line
    print("  %s [%s] %s%s" % (v.rule_id, v.severity, v.message, line))
```

For the clean invoice above this prints `valid: True   violations: 0`.

Break the invoice — drop its invoice number (`BT-1`) — and the same code reports
the failing rule:

```python
broken = payload.replace(b"<cbc:ID>", b"<cbc:XX>", 1).replace(b"</cbc:ID>",
                                                              b"</cbc:XX>", 1)
result = einvoice.validate_file(io.BytesIO(broken), profile="en16931")

assert result.valid is False
assert any(v.rule_id == "BR-02" for v in result.violations)
# -> BR-02 [fatal] An Invoice shall have an Invoice number (BT-1).
```

Malformed XML (as opposed to a well-formed invoice that breaks a rule) raises
`NotWellFormed` — catch it to distinguish "not even XML" from "invalid invoice":

```python
try:
    einvoice.validate_file(io.BytesIO(b"<Invoice><broken"))
except einvoice.NotWellFormed as exc:
    print("not well-formed:", exc)   # e.g. "unclosed token: line 1, column 9"
```

If you already have a parsed UBL root (for example from
`einvoice.parser.parse_file(...)`), skip the parse step and call
`einvoice.validate_root(root, profile="xrechnung")` instead — it takes the
element and returns the same `Result`.

## The public API

Exactly ten names make up the supported surface. They are re-exported at the
package top level and listed in `einvoice.__all__`:

| Name | Kind | What it is |
| --- | --- | --- |
| `einvoice.validate(path_or_buffer, profile="en16931")` | callable module | The validation orchestration module (houses the two callables and `Result`), which is **also callable as an exact alias of `validate_file`** — same accepted inputs, same `en16931` default, same `Result`, same `NotWellFormed`, no extra rule logic — so the guessable short spelling resolves to the right function instead of raising `TypeError: 'module' object is not callable`. It mirrors the CLI, where `einvoice validate <file>` also defaults to `en16931`. It is still a module (`isinstance(einvoice.validate, types.ModuleType)` is true), so `import einvoice.validate` and `from einvoice.validate import Result` are unchanged. It inherits `validate_file`'s limits exactly: raw `bytes` are not a path, so `einvoice.validate(b"<Invoice/>")` raises `FileNotFoundError` — wrap them in `io.BytesIO(...)`, or use `validate_bytes`. |
| `einvoice.validate_file(path_or_buffer, profile="en16931")` | function | Parse a path **or** a binary file-like/bytes buffer and validate it. The content may be UBL/CII XML **or** a Factur-X/ZUGFeRD **PDF** container, whose embedded invoice XML is extracted (same `pdf_container` route `validate_bytes` uses) and graded in its place. Returns `Result`. Raises `NotWellFormed` on malformed XML, and — since `Result` has no error channel — also on a container the zero-dependency extractor cannot open (encrypted, cross-reference-stream, no `/EmbeddedFiles` tree, truncated), with the literal token `unsupported-container` and the reason in the message; an unreadable container is never a passing `Result`. **The container-declaration findings (`FX-CONTAINER-*`, `FX-PDFA3-*`) are not in `Result.violations`**: they are report-layer entries keyed `rule`, with no `Violation` (keyed `rule_id`) representation, so a container `Result` carries exactly the embedded XML's rule ids and the container-declaration layer stays reachable via `validate_bytes` / `einvoice.report`. Measured on `corpus/pdf/facturx-af-missing.pdf` at `profile="xrechnung"`: `validate_file` → `BR-DE-19, BR-DE-23-b, BR-DE-31, BR-DE-21, BR-TMP-3`; `validate_bytes` → the same five **plus** `FX-CONTAINER-AF`. Container support is unreleased tree state — the published wheel (0.2.9) raises `NotWellFormed` on a PDF here. |
| `einvoice.validate_root(root, profile="en16931")` | function | Validate an already-parsed UBL `Invoice` element. Returns `Result`. Raises `ValueError` on an unknown profile. |
| `einvoice.Result` | class | The validation outcome (see below). |
| `einvoice.NotWellFormed` | exception | Raised by `validate_file` when the input is not well-formed XML. |
| `einvoice.validate_batch(paths, profile="xrechnung")` | function | Validate a list of invoice files; returns the aggregate batch report `dict` — the same rule engine and the same schema (`einvoice-conformance-batch/v1`) as `einvoice validate-batch --json`, but **not the same default profile**. Called with no `profile=`, this function grades under `xrechnung`; the `validate-batch` CLI with no `--profile`, and `validate_file` / `validate_root` with no `profile=`, all grade under `en16931`. Same bytes, different rule set, opposite verdicts — see the section below before you wire either into CI. |
| `einvoice.fails_at(result, level)` | function | The CLI `--fail-on` severity threshold as a pure predicate over a `Result`. Returns `bool`. Raises `ValueError` on an unknown level. |
| `einvoice.capabilities()` | function | What this build contains, as a `dict` — the exact `einvoice info --json` payload. |
| `einvoice.localize(rule_id, message=None, lang="en")` | function | The human-facing strings for one rule id in `lang` (`"en"` default, `"de"`), as a `dict`, plus their provenance — the in-process route to the German text `einvoice validate --lang de` prints, with no subprocess. Returns `lang`, `message`, `message_lang`, `title`, `fix_hint`, `de_source`. Text only: it runs no rule and moves no verdict, rule id, severity, count or exit code. Raises `ValueError` on a language this build cannot render. |
| `einvoice.validate_bytes(data, filename=None, profile="xrechnung")` | function | Validate raw invoice **bytes** — UBL, UN/CEFACT CII (`CrossIndustryInvoice`), or a Factur-X/ZUGFeRD **PDF** container — and return the machine-readable report `dict` (keys `valid`, `fatal_count`, `warning_count`, `violations`, plus the other report fields). The public counterpart of `einvoice.report.build_report` for an in-memory buffer, and the entry point the CII test-suite conformance headline (39/39 `*_uncefact.xml` accepted) reproduces through. Adds no rule logic; parses through the same XXE-hardened guard. |

`profile` is `"en16931"` (the EN 16931 core rules only) or `"xrechnung"` (the
core rules plus the German CIUS layer, `BR-DE-*`).

### The `Result` shape

`validate_file` and `validate_root` both return a `Result`:

- **`result.valid`** — `bool`. `True` iff the document has **no `fatal`
  violation**. This follows the official Schematron `flag` semantics: `warning`
  and `information` findings (which only the `xrechnung` profile emits) are
  reported but do **not** make `valid` false. `result.ok` is a back-compat
  alias of `result.valid`.
- **`result.violations`** — a `list`, in evaluation order. Each entry is a
  `Violation` namedtuple with these fields:
  - `rule_id` — the rule identifier, e.g. `"BR-02"`, `"BR-DE-15"`.
  - `message` — the human-readable failure text.
  - `element` — the offending element/local name (may be `None` for a
    document-level or absence finding).
  - `severity` — `"fatal"`, `"warning"`, or `"information"`.
  - `source_line` — the 1-based line of the offending element in the source
    XML, or `None` when no concrete element position was proven (added by
    T-VHDIAG.1). It is genuinely optional: absence/document-level findings
    carry `None`.
- **`result.first`** — the first `Violation`, or `None` when the list is empty.
- **`result.to_dict(source=None)`** — the same result as the machine-readable
  JSON record: `{"source", "valid", "violation_count", "violations"}`, where
  each violation is a dict
  `{"rule", "message", "element", "severity", "field", "title", "fix_hint", "terms", "location"}`
  plus `"source_line"` **only when it is present**. This is the shape the
  `einvoice validate --json` CLI emits.
  `field` is the same value as `element` (the report writer's name for it);
  `title`, `fix_hint`, `terms` and `location` are relayed from the committed
  `remediation_catalog.json` via `einvoice.remediation.remediation_fields()`,
  the same helper `einvoice.report` uses, so the two surfaces cannot disagree.
  Those four are always present — a rule id the catalog does not cover yields
  `None` / `None` / `[]` / `None`, never a missing key — so a consumer may
  index them unconditionally. `source_line` remains the one conditional key.

## Batch validation, severity gating, and build introspection

The three CLI capabilities you most often want in code — batch validation,
the `--fail-on` severity gate, and `einvoice info` — are exported as thin
wrappers over the exact code paths the CLI runs, so at the **same profile**
the library and the command line can never disagree (`test_api_embed.py`
proves that equivalence against the live CLI on every run, at an explicitly
pinned `profile=`). The *default* profile is a different question, and for
batch validation the two doors answer it differently — read the next section.
A fourth wrapper on the same principle, `localize()`, exposes the CLI's
`--lang de` German rule text in-process; it closes this section.

### `einvoice.validate_batch(paths, profile="xrechnung") -> dict`

Validate every file in `paths` (an iterable of paths, in the order given —
pass a sorted list for deterministic output) and return an aggregate document
in the same schema `einvoice validate-batch --json` prints,
`einvoice-conformance-batch/v1`, built by the same rule engine.

**Same engine and shape — different default profile.** This is the one place
the batch API and the batch CLI disagree, and it is not guessable. With no
`profile=` and no `--profile`, the doors do not grade alike:

| door | default `profile` | rule set applied |
|---|---|---|
| `einvoice.validate_batch(paths)` | `xrechnung` | EN 16931 **plus the German `BR-DE-*` mandate rules** |
| `einvoice validate-batch <dir> --json` | `en16931` | EN 16931 core only |
| `einvoice.validate_file(path)` / `einvoice.validate_root(root)` | `en16931` | EN 16931 core only |

So the same bytes come back with different findings, and can come back with
the opposite verdict, depending on which door you walked through. Measured in
this tree on `examples/01-missing-fields`, whose `broken.xml` is a clean
EN 16931 invoice missing two fields XRechnung requires (`BR-DE-2` seller
contact, `BR-DE-15` buyer reference):

```console
$ python3 -m einvoice --version
einvoice 0.2.10
$ python3 -m einvoice validate-batch examples/01-missing-fields --json | grep -E '"(profile|failed_file_count)"' | head -2
  "profile": "en16931",
  "failed_file_count": 0,
```

```console
$ python3 -c "
import einvoice
b = einvoice.validate_batch(['examples/01-missing-fields/broken.xml',
                             'examples/01-missing-fields/fixed.xml'])
print(einvoice.capabilities()['version'], b['profile'], b['failed_file_count'],
      [v['rule'] for v in b['files'][0]['violations']])
"
0.2.10 xrechnung 1 ['BR-DE-2', 'BR-DE-15', 'BR-DE-TMP-32']
```

Same two files, same build (0.2.10): the CLI board is green with zero failed
files under `en16931`, the API call reports one failed file under
`xrechnung`. Two consequences worth spelling out. A CI job that shells out to
`einvoice validate-batch invoices/` with no `--profile` is **not** checking
the German mandate, however green it looks; and porting that same job to
`einvoice.validate_batch(paths)` silently switches the German rules on, so
invoices that passed yesterday start failing with `BR-DE-*` ids. Pass the
profile explicitly — `profile="xrechnung"` / `--profile=xrechnung` — on every
batch call, and the asymmetry disappears: at a pinned profile the two doors
agree finding for finding.

Its stable fields:

- **`schema`**, **`report_version`** — the batch schema id and version.
- **`profile`** — the profile every file was validated under.
- **`root`** — the batch label. The CLI records the directory or glob here;
  `validate_batch` records `None` (you supplied an explicit list).
- **`file_count`** — how many files were validated.
- **`fatal_count`** / **`warning_count`** / **`violation_count`** — finding
  totals summed across all files.
- **`failed_file_count`** — files that errored (e.g. not well-formed) OR have
  at least one fatal finding.
- **`files`** — one single-file report dict per input, in order, each
  byte-identical to validating that file alone: `source`, `valid`,
  `fatal_count`, `warning_count`, `violation_count`, `violations` (and an
  `error` string instead of findings when the file could not be parsed —
  a hostile-DOCTYPE or truncated file becomes an ERROR entry, never a crash).
- **`note`** — only present when `paths` was empty (`file_count == 0`):
  `"no invoice files found"`. An empty batch is reported honestly, never as
  a green pass.

```python
import einvoice

batch = einvoice.validate_batch(
    ["invoices/a.xml", "invoices/b.xml"], profile="xrechnung")
print("%d files, %d with problems" % (batch["file_count"],
                                      batch["failed_file_count"]))
for report in batch["files"]:
    print(report["source"], "OK" if report["valid"]
          else report.get("error") or "%d fatal" % report["fatal_count"])
```

### `einvoice.fails_at(result, level) -> bool`

The `--fail-on` threshold rule as a pure predicate: `True` iff at least one
violation in `result` has severity at or above `level`, under the ordering
`information < warning < fatal`. `level` accepts exactly the CLI's values —
`"fatal"`, `"warning"`, `"information"` — and anything else raises
`ValueError` naming the valid choices (the CLI equivalent is a usage error,
exit 2). `fails_at(result, "fatal")` is exactly `not result.valid`, today's
default exit rule; `"warning"` additionally trips on warnings; `"information"`
trips on any finding at all. It delegates to the same threshold code the CLI
exit path runs, so `fails_at(result, level)` always equals
"`einvoice validate --fail-on <level>` would exit 1 on this document".

```python
result = einvoice.validate_file("invoice.xml", profile="xrechnung")
if einvoice.fails_at(result, "warning"):   # stricter than result.valid:
    reject_upload(result.violations)       # warnings block too
```

### `einvoice.capabilities() -> dict`

What this build contains, as a plain JSON-serialisable dict — exactly the
payload `einvoice info --json` prints, from the same runtime sources: the keys
are `version`, `profiles`, `formats`, `languages`, `rule_count`, `coverage`,
and `attestation_sha256`. Useful for feature-gating an integration ("does this
build know the `sarif` format?") without shelling out. Honest limit: the
artifact-sourced fields (`rule_count`, parts of `coverage`,
`attestation_sha256`) are read from the repo's committed artifacts and degrade
to `None` when those files are not on disk — i.e. in an installed-package
context; a source checkout carries them all.

```python
caps = einvoice.capabilities()
print(caps["version"], caps["profiles"])   # e.g. 0.2.0 ['en16931', 'xrechnung']
if "sarif" in caps["formats"]:
    ...  # safe to request --format sarif from this build
if "de" in caps["languages"]:
    ...  # safe to ask localize() / --lang for German text
```

`languages` is the feature-detect handshake for human-facing text: it lists the
language codes this build can render (`['de', 'en']` today), read at runtime
from the same `SUPPORTED_LANGS` tuple the CLI's `--lang` check accepts, so it
cannot drift from what `localize()` will actually do. Honest limit: a language
listed here means the build renders **in** it, not that every rule carries
official text in it — see `localize()` below for what falls back and how to
tell.

### `einvoice.localize(rule_id, message=None, lang="en") -> dict`

Show a German customer why their invoice was rejected — in German, in your own
process. This is the same rule text `einvoice validate --lang de` prints,
reachable without spawning a CLI: it selects the display language for the three
strings a human actually reads (the finding `message`, the rule `title`, the
one-line `fix_hint`) and tells you where each string came from.

```python
result = einvoice.validate_file("broken.xml", profile="xrechnung")
for v in result.violations:
    de = einvoice.localize(v.rule_id, v.message, lang="de")
    print(v.rule_id, "|", de["de_source"], "|", de["message"])
```

Measured on `einvoice/examples/01-missing-fields/broken.xml` (three findings):

```text
BR-DE-2 | kosit | Die Gruppe "SELLER CONTACT" (BG-6) muss übermittelt werden.
BR-DE-15 | kosit | Das Element "Buyer reference" (BT-10) muss übermittelt werden.
BR-DE-TMP-32 | kosit | Eine Rechnung sollte zur Angabe des Liefer-/Leistungsdatums …
```

The returned `dict` always has these six keys:

| Key | What it is |
| --- | --- |
| `lang` | the language you asked for, echoed back |
| `message` | under `lang="de"`, the official KoSIT XRechnung `<sch:assert>` wording **verbatim** where the rule ships one; otherwise the `message` you passed in, unchanged |
| `message_lang` | the language `message` **actually** is — `"de"` only when official German text was found, else `"en"` |
| `title` | the rule's plain-language title (`title_de` under `de`), or `None` for an uncatalogued rule id |
| `fix_hint` | the one-line repair instruction (`fix_de` under `de`), or `None` |
| `de_source` | provenance of the German text: `"kosit"` (the regulator's own wording, vendored), `"translation"` (our faithful translation of the official English), or `None` when you asked for English or the rule id is uncatalogued |

**Honest limits — read these before you render.**

- German coverage is uneven, and the two provenance fields exist so you can say
  so. Of the 297 catalogued rules, **all 297** carry a German `title` and
  `fix_hint`, but only the **50** rules whose official Schematron is itself
  German — the `BR-DE-*` family plus three `BR-TMP-*` — carry an official
  German *message* (`de_source == "kosit"`).
  For the other 247 the `title`/`fix_hint` are our translation
  (`de_source == "translation"`) and the `message` **falls back to English** —
  `message_lang` reports `"en"` when that happens. Example:
  `localize("BR-02", "An Invoice shall have an Invoice number (BT-1).",
  lang="de")` returns the English message with `message_lang="en"` beside a
  German `title` with `de_source="translation"`. Render a fallback the way the
  HTML report does — a visible `[en]` marker and `lang="en"` on the element —
  so a German reader is never told English prose is German.
- It is **text only**. No rule runs, no verdict, rule id, severity, count or
  exit code depends on it, and `lang="en"` (the default) returns exactly the
  strings you passed in. The machine `--format` surfaces (`json`, `sarif`,
  `junit`, `github`, `gitlab`, `azure`, `badge`) are deliberately
  language-independent and are not affected by this call.
- An uncatalogued rule id, or an install whose `remediation_catalog.json` is
  missing, degrades to the English strings you passed in with `title` /
  `fix_hint` / `de_source` `None`. It never raises for missing data — the only
  `ValueError` is a language this build cannot render, which
  `einvoice.capabilities()["languages"]` lets you check first.

## Embed einvoice in your test suite

If your project generates or stores e-invoices, the cheapest regression guard
is a conformance test next to your other tests: validate a committed sample
invoice on every run and fail the build the moment a rule fires. The recipe
below is pytest-style — plain functions with bare `assert`s — but imports
nothing beyond `einvoice` itself, so it also runs under `python3` directly or
under `unittest`-based runners that collect plain functions. Point
`INVOICE_PATH` at your fixture and pick the gate level: `"fatal"` is exactly
`not result.valid` (so the two tests coincide there); `"warning"` or
`"information"` make the second test strictly stricter than the first.

```python
# test_invoice_conformance.py — drop next to your other tests.
import einvoice

INVOICE_PATH = "billing/fixtures/sample-invoice_ubl.xml"  # your invoice under test
FAIL_LEVEL = "fatal"   # gate threshold: "fatal", "warning", or "information"

def test_invoice_is_valid():
    result = einvoice.validate_file(INVOICE_PATH, profile="en16931")
    assert result.valid, [v.rule_id for v in result.violations]

def test_invoice_clears_severity_gate():
    result = einvoice.validate_file(INVOICE_PATH, profile="en16931")
    assert not einvoice.fails_at(result, FAIL_LEVEL), \
        [(v.severity, v.rule_id) for v in result.violations]

if __name__ == "__main__":   # no pytest installed? python3 test_invoice_conformance.py
    test_invoice_is_valid()
    test_invoice_clears_severity_gate()
    print("invoice conformance: OK")
```

The assertion messages carry the violation rule IDs (e.g. `BR-02`,
`BR-CL-01`), so a red build names the broken rule without a re-run. This exact
fenced block is extracted from this page and executed verbatim by
`einvoice/test_api_recipe.py` against the committed corpus — it is proven to
pass on a known-good EN 16931 invoice and to raise `AssertionError` on a
fatally-invalid one. Honest limit: as everywhere in this project, a green test
means "no *implemented* rule fired", not "legally conformant" — see
`COVERAGE.md` before trusting it as a compliance sign-off.

## Stability policy

- **Public names.** The ten names above (`validate`, `validate_file`,
  `validate_root`, `Result`, `NotWellFormed`, `validate_batch`, `fails_at`,
  `capabilities`, `validate_bytes`, `localize`) are the supported API. They will
  not be renamed or removed, and their documented return shape will not change
  in a backward-incompatible way, within a given report schema version.
- **Everything else is internal.** The other importable submodules — `parser`,
  `rules`, `rules_xrechnung`, `codelists`, `report`, `pdf_container`,
  `syntax_binding`, and the rest — remain importable for advanced use, but they
  are **not** part of this contract and may change, move, or disappear without
  notice. Depend on them at your own risk.
- **Report schema versioning.** The machine-readable report
  (`einvoice.report` / `einvoice validate --json`, and its projection via
  `Result.to_dict`) is versioned by a stable `schema` id and a `report_version`
  constant (see `report.schema.json` and `REPORT-SCHEMA.md`). Within a schema
  version (currently `v1`) changes are additive and backward-compatible — new
  optional fields may appear, existing keys keep their meaning. A breaking
  change to the report shape bumps the schema id (`.../v1/...` → `.../v2/...`).
  The ten public names above are back-compat **within a report `schema`
  version** (`validate_batch`'s aggregate dict is versioned by its own
  `einvoice-conformance-batch/v1` schema id, with the same additive-only
  rule).
- **Zero dependencies.** `einvoice` imports nothing outside the Python standard
  library, and `test_packaging.py` enforces that pyproject declares no runtime
  dependencies. Embedding it adds no transitive deps to your project.

The runnable examples on this page are executed end-to-end by
`einvoice/test_api_example.py`, which also asserts every public name is
importable and present in `einvoice.__all__`, so this document cannot silently
drift from the code. `einvoice/test_api_embed.py` additionally proves
`validate_batch`, `fails_at`, and `capabilities` agree with the live CLI
(`validate-batch --json`, `--fail-on`, `info --json`) on the committed
fixtures, and `einvoice/test_api_recipe.py` extracts the test-suite recipe
above from this file and executes it verbatim in both directions.
