# Conformance report schema (`einvoice-conformance-report/v1`)

`python3 -m einvoice.report` emits a single, versioned JSON document that is a
deterministic projection of the validator's outcome. It is meant to drop
straight into a CI step: the JSON goes to **stdout**, the **exit code** gates
the build. The report re-implements **no** rule logic — every business rule
(BR-\*, S-\*, BR-DE-\*) is evaluated by `einvoice.validate.validate_file`; this
layer only maps and counts the resulting violations.

The machine-readable form of this contract lives in the `REPORT_SCHEMA`
constant in `einvoice/report.py`; this file is its human companion.

A **machine-checkable** JSON Schema (draft 2020-12) for this document is
committed alongside it at [`report.schema.json`](report.schema.json). It pins
the version by requiring `schema` == `"einvoice-conformance-report/v1"` (a JSON
Schema `const`) and `report_version` == `1`, and describes both the core
`violations` array and the `syntax_bindings` block. `test_report_schema.py`
validates REAL `build_report` output (valid + invalid, UBL + CII) against it.
Because the plain-XML UBL path additionally carries the `syntax_bindings` block
while the Factur-X/CII and not-well-formed paths do not, those three keys are
OPTIONAL in the schema and the nine core fields are required.

**Stability / versioning policy.** The schema `$id` and the `schema` const are
STABLE within v1: additive, backward-compatible fields may be introduced
without changing them. Any BREAKING change to the report shape bumps the id
(and the const) to `.../v2` — consumers should match on the `schema` string,
not on `report_version` alone.

**Which entry point emits this document.** This contract describes
`python3 -m einvoice.report --format json` (equivalently, `build_report` output).
The **console script** form — `einvoice validate --format json`, and its alias
`einvoice validate --json` — emits that surface's OWN historical JSON shape, and
it does **not** carry the four versioning/aggregate fields: no `schema`, no
`report_version`, no `fatal_count`, no `warning_count`. It does carry the
findings themselves (`source`, `valid`, `violation_count`, `violations`,
`syntax_bindings`, `syntax_binding_fatal_count`,
`syntax_binding_warning_count`) **and `profile`**, the record of which rule set
graded the run, stamped by the same `einvoice.report.envelope_metadata` header
builder this document's own header comes from.

The four that stay behind are deliberate, not a gap, and they travel together
for a reason: `cli.py` freezes `OUTPUT_FORMATS = ("text", "json")` on the shape
shipped before the versioned report existed, so that no historical byte moves
under pipelines already parsing it (`test_golden_snapshot.py`, `test_cli.py` and
`test_json_surface_parity.py` hold that line), and that shape carries no
precomputed severity split. Since this schema makes `fatal_count` and
`warning_count` REQUIRED, a document without them must not claim the
`einvoice-conformance-report/v1` `schema` id — so the console script does not
claim it, and does not carry `report_version` either. The "match on the `schema`
string" rule above therefore applies to `einvoice.report` output; a consumer
handed console-script JSON will find no `schema` key to match on, and should
either treat its absence as "console-script shape" or re-run the capture through
`python3 -m einvoice.report --format json`.

A concrete consequence of `profile` being shared: a baseline captured with
`einvoice validate --json` **is** profile-checkable, so a CI recipe never has to
leave the console script for the capture step.
`einvoice validate --profile <p> --baseline <that file>` diffs as before when the
profiles agree, and is refused outright (exit `2`, one `error:` line naming both)
when they do not, rather than quietly diffing two different rule sets — the same
guard a `python3 -m einvoice.report --profile <p> --format json` capture has
always had. Honest limit: that key on the console-script capture is unreleased
tree state, so a baseline file written by the published 0.2.10 wheel carries no
`profile` and still degrades to one stderr `note:` plus a correct-but-unchecked
diff; re-capture it once on the newer engine to get the check. See **Baseline
diff mode** below and [`REPORT-FORMATS.md`](REPORT-FORMATS.md).

## Invocation

```
python3 -m einvoice.report [--profile en16931|xrechnung] [--format json|junit|sarif|html|badge] [--pretty] [--baseline <prev-report.json>] <invoice.xml>
```

- `--profile` — `xrechnung` (default) or `en16931`. `xrechnung` adds the German
  national CIUS layer (BR-DE-\*) on top of the EN 16931 core.
- `--format` — `json` (default), `junit`, `sarif`, `html`, or `badge`. `junit`
  emits a JUnit XML document (see **JUnit output** below); `sarif` emits a SARIF
  2.1.0 document (see **SARIF output** below) for GitHub code-scanning; `badge`
  emits a shields.io endpoint-badge JSON (see **Badge output** below); `html`
  emits a
  single self-contained shareable HTML report (see **HTML output** below). All
  are projections of the same findings and share the JSON path's exit-code
  contract. None is compatible with `--baseline`.
- `--pretty` — indent the JSON (with sorted keys) instead of the default
  compact single line. Ignored when `--format junit`/`sarif`/`html` is in effect
  (each renders its own document; the `badge` document is always pretty-printed).
- `--baseline <prev-report.json>` — switch to **baseline diff mode** (see
  **Baseline diff mode** below). Fails the build only on a *new* regression
  relative to a captured prior report, not on pre-existing violations.

Programmatic entry point: `einvoice.report.build_report(path, profile='xrechnung') -> dict`.

## Top-level fields

| field             | type        | meaning |
|-------------------|-------------|---------|
| `report_version`  | int         | Starts at **1**; incremented only on a breaking change to this shape. |
| `schema`          | string      | Stable schema id: `einvoice-conformance-report/v1`. Match on this to stay robust across tool versions. |
| `source`          | string/null | The invoice path/label that was validated. |
| `profile`         | string      | `en16931` or `xrechnung`. |
| `valid`           | bool        | `true` iff there are **zero fatal** violations **and zero fatal syntax-binding findings**. Follows the official Schematron `flag` semantics — warnings/information do **not** invalidate. |
| `fatal_count`     | int         | Number of `fatal` **business-rule** violations (excludes syntax-binding findings, which are counted separately). |
| `warning_count`   | int         | Number of `warning` **business-rule** violations. |
| `violation_count` | int         | Total business-rule violations of every severity. |
| `violations`      | list        | Business-rule violation records (below). Empty when the invoice is clean. |
| `syntax_bindings` | list        | *(additive, `v1`)* Findings of the distinct **`syntax-binding`** category — the data-driven UBL absence-restriction asserts (`UBL-CR-*`/`UBL-DT-*`/`UBL-SR-*`) the restricted `einvoice.syntax_binding_eval` engine implements and differential-proves against the official CEN EN16931-UBL Schematron. Each carries `id`, `category` (`"syntax-binding"`), `severity` (mirrors the official `@flag`), `flag`, `message`, `element`. Kept **out of** `violations`/its counts so existing consumers are unchanged. Present on the plain single-file XML report. |
| `syntax_binding_fatal_count`   | int | *(additive, `v1`)* Number of `fatal` syntax-binding findings. A nonzero value makes `valid` false and drives a nonzero exit code, exactly like a fatal violation; `warning` findings never affect the exit code. |
| `syntax_binding_warning_count` | int | *(additive, `v1`)* Number of `warning` syntax-binding findings (reported, non-blocking). |
| `error`           | string      | Present **only** when the input is not well-formed XML: the code `not-well-formed`. `valid` is then `false` and `violations` is empty. |
| `message`         | string      | Present **only** alongside `error`: the parser's human message. |
| `profile_declaration_notice` | object | *(additive, `v1`)* Present **only** when the document's own BT-24 `CustomizationID` declares the XRechnung CIUS while the run graded it under `--profile en16931`. See below. |

### Optional `profile_declaration_notice` (additive, `v1`)

The two profiles are **nested**, not alternative: `xrechnung` is `en16931` *plus*
the German BR-DE-\* CIUS layer. So grading a document that declares XRechnung in
its own BT-24 under `--profile en16931` silently drops the rules the document
asked for, and the report can then say `"valid": true` for an invoice a German
receiver will reject. Measured on `examples/01-missing-fields/broken.xml`, whose
BT-24 is `urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0`:

| invocation | `valid` | `violation_count` | exit |
|------------|---------|-------------------|------|
| `--profile en16931`   | `true`  | 0 | 0 |
| `--profile xrechnung` | `false` | 2 (`BR-DE-2`, `BR-DE-15`) | 1 |

This key is the sentence that makes that difference visible. It fires **only** in
that direction. The reverse — a document declaring plain EN 16931 graded under
`--profile xrechnung` — only *adds* findings, which are already visible in
`violations` and can never hide a failure, so it stays silent.

```json
"profile_declaration_notice": {
  "declared_customization_id": "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0",
  "declared_profile": "xrechnung",
  "profile_used": "en16931",
  "message": "document declares CustomizationID urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0, which is the XRechnung CIUS, but this run graded it under profile en16931 — ..."
}
```

| field | type | meaning |
|-------|------|---------|
| `declared_customization_id` | string | The BT-24 URN **verbatim**, as the document wrote it. |
| `declared_profile` | string | The profile that URN maps to, in the `--profile` vocabulary. Always `xrechnung` today. |
| `profile_used` | string | The profile the run actually graded with. Always `en16931` while this key is present. |
| `message` | string | One human sentence naming both, and the re-run that applies the declared rule set. |

**It is advisory and nothing more.** It does **not** switch the profile, does not
change `valid`, does not change any count, and does not move any exit code — an
exit code is a CI contract, and a run that started grading with a larger rule set
because of a string inside the document would break builds just as silently as
the false pass it is warning about. Honest limit: the notice can only see what
BT-24 *declares*. A document that omits BT-24 entirely, or declares a CIUS this
build does not recognise, gets no notice — silence here means "nothing detected",
not "nothing wrong".

The same key, with the identical value, is emitted by:

* `python3 -m einvoice.report --format json` (and inside each `files[]` entry of
  the batch document);
* `einvoice validate --json`;
* the Factur-X/ZUGFeRD PDF path, whose embedded CII carries its own BT-24;

and `--format text` renders it as one indented `note:` line under the verdict.
`einvoice validate` without `--json` prints it as a single `note:` line on
**stderr**, so stdout still begins with `PASS:`/`FAIL:` and stays parseable.

### Syntax-binding fields on `einvoice validate --json`

The same three additive fields — `syntax_bindings`, `syntax_binding_fatal_count`,
`syntax_binding_warning_count`, with the identical per-finding shape (`id`,
`category` = `"syntax-binding"`, `severity`, `flag`, `message`, `element`) — are
also emitted by the plain **`einvoice validate --json`** CLI (see the repository
README §3). They are produced by the SAME `einvoice.syntax_binding_eval`
evaluator this report uses (via `einvoice.report.syntax_binding_section`), so a
`--json` consumer can read the category from either surface with one parser.

One deliberate difference from the packaged report above: on the `validate` CLI a
syntax-binding finding is **always** treated as a non-blocking warning — it
**never** flips `valid` and **never** changes the CLI's exit code, which stays
driven solely by fatal `BR-*` business-rule violations (CLI exit contract:
`0`/`1`/`2`/`3` per the README, unchanged by this category). The CLI validates
UBL `Invoice` documents, so it surfaces the UBL syntax-binding ids
(`UBL-CR-*`/`UBL-DT-*`/`UBL-SR-*`); the CII binding's findings surface through the
report/library path.

## Violation record

Each entry of `violations` has these nine **always-present** keys, plus two
OPTIONAL ones (`source_line` and `insertion_point_line`, described below —
never both on the same record). The first four are the
**identity** fields taken verbatim from the validator; the next four are
**additive remediation** fields (added in `v1`, backward-compatible — see
**Versioning**) that are **relayed** from the committed remediation catalog
(`remediation_catalog.json`, via `einvoice.remediation.load_catalog`) keyed by
rule id. The report layer authors **none** of the remediation wording — it only
projects the already-committed, Schematron-traceable catalog data.

| field      | source                          | meaning |
|------------|---------------------------------|---------|
| `rule`     | `Violation.rule_id`             | The rule id, e.g. `BR-DE-15`. |
| `severity` | `validate._severity`            | `fatal` \| `warning` \| `information`. |
| `message`  | `Violation.message`             | The human/Schematron rule message. |
| `field`    | `Violation.element`             | The offending element / path. |
| `title`    | catalog `title`                 | Plain-language rule title. `null` if the rule has no catalog entry. |
| `fix_hint` | catalog `fix`                   | One-line "how to fix" guidance. `null` if uncatalogued. |
| `terms`    | catalog `bt_bg`                 | List of the `BT-`/`BG-` business-term ids the rule touches; `[]` if none. |
| `location` | catalog `location_hint`         | The XML location/path hint for the finding. `null` if uncatalogued. |
| `element`  | `Violation.element`             | The offending element / path — **the same value as `field`**, under the name `einvoice validate --json` uses. Added in 0.2.7, additive on the same `v1` id. |

The four remediation fields **degrade gracefully**: a rule id absent from the
catalog yields `title`/`fix_hint`/`location` = `null` and `terms` = `[]` — never
an error. (In practice the consistency test `test_remediation_catalog.py` proves
every fireable rule has an entry, so this is only a safety fallback.) The
baseline-diff identity key remains **`(rule, field, message, severity)`** — the
additive fields do **not** affect diffing.

### The same record on `einvoice validate --json` / `validate-batch --json`

The CLI's own `--json` result (`validate.Result.to_dict`, the shape the README
§3 documents) carries **the same remediation half**, relayed through the same
`einvoice.remediation.remediation_fields()` helper from the same
`remediation_catalog.json` — one catalog, one loader, one process-wide cache, so
the two surfaces cannot report different guidance for the same rule id.

Two names for one datum, kept for backward compatibility rather than tidiness:
the CLI record has always called the offending path **`element`**, while the
report record calls it **`field`**. As of **0.2.7 both keys are on both
records** and are **always equal** (each is literally `Violation.element`), so a
consumer can read either name on either surface with one code path. Nothing was
renamed or removed: a script written against the original
`{rule, message, element, severity}` CLI record, or against a `field`-only
report record, keeps working byte-for-byte.

So a violation record on **any** of the three JSON surfaces has the same nine
always-present keys —

```
rule, message, element, severity, field, title, fix_hint, terms, location
```

— plus the optional `source_line` / `insertion_point_line` below. That includes
`validate-batch --json`:
it aggregates per-file reports through `einvoice.report`, so its per-file
`violations[]` **are** report records, and before 0.2.7 they were the one
surface missing `element` — a nightly directory run and a pre-commit single-file
run handed a CI consumer different violation objects. `test_json_surface_parity.py`
now measures all three surfaces against each other, so that cannot silently
recur.

### Optional `source_line` (additive, `v1`)

| field         | source                       | meaning |
|---------------|------------------------------|---------|
| `source_line` | `Violation.source_line` (int)| The **1-based parser line** of the offending element in the source document. |

`source_line` is **optional** and **only present when the violation is
attributable to a concrete source position** — i.e. a rule that held the actual
offending `Element` (currently the present-but-invalid header code-list rules
**BR-CL-01** (BT-3), **BR-CL-04** (BT-5) and **BR-CL-05** (BT-6)). It is the
1-based line reported by the standard-library expat parser for that element's
start tag (stamped by `einvoice._xmlsec`).

**Absence of the key means "not attributable to a source position"** — an
absence / document-level rule (e.g. `BR-16` "no invoice line", `BR-05` "no
currency code") never emits it, and neither does any finding without a proven
element. It is therefore purely additive: a consumer that ignores it reads a
byte-identical record, so — exactly like `title`/`fix_hint`/`terms`/`location`
before it — it is added on the **same** `einvoice-conformance-report/v1` schema
id and does **not** bump `report_version` (see **Versioning**). It also does
**not** participate in the baseline-diff identity key. It is a distinct concept
from the catalog `location` hint above: `location` is a static XML-path string
from the remediation catalog, whereas `source_line` is the concrete line number
in *this* document. The same optional key also appears in the `einvoice
validate --json` per-violation records.

**Where it is rendered.** Every surface that can carry a position does, and none
of them invents one. Machine surfaces: `json` (`source_line`), `sarif`
(`physicalLocation.region.startLine`), `github` (`line=`), `azure`
(`linenumber=`), `gitlab` (`location.lines.begin`). Human surfaces: the text
report and the `einvoice validate` default output append ` at <path>:<line>` to
the finding, and the `junit` `<failure>` body ends with the same fragment — the
`file:line` shape a terminal and an editor linkify. A finding **without** a
`source_line` renders exactly as it did before the position existed: no
placeholder, no `:0`, no `:1`.

### Optional `insertion_point_line` (additive, `v1`)

| field                  | source                                | meaning |
|------------------------|---------------------------------------|---------|
| `insertion_point_line` | `Violation.insertion_point_line` (int)| The **1-based parser line** of the deepest element of the finding's path that the document actually contains — **where the missing thing should go**. |

**This is an insertion point, NOT the site of an error.** Nothing on that line is
wrong. It answers *"where does the fix go?"*, not *"what is broken?"* — the
opposite of `source_line`, which is the line of a thing that IS wrong. A tool
presenting it must not call it an error location.

Most findings on a real German invoice are absences: a required group or element
is simply not there, so there is no offending element and no `source_line`.
Worked example — `examples/01-missing-fields/broken.xml` at `--profile
xrechnung` fires three findings, all absences:

| rule | path | anchored? |
|------|------|-----------|
| `BR-DE-2` | `cac:AccountingSupplierParty/cac:Party/cac:Contact` | **yes, line 28** — the supplier party and its `<cac:Party>` exist, only `<cac:Contact>` is missing, so line 28 is the `<cac:Party>` the contact must be added to |
| `BR-DE-15` | `cbc:BuyerReference` | no — the only named segment is the missing leaf itself |
| `BR-DE-TMP-32` | `cac:Delivery/cbc:ActualDeliveryDate` | no — `cac:Delivery` is absent too, so no named ancestor resolves |

Resolution walks the finding's `element` path (falling back to the catalog
`location` hint when `element` is empty) from the document root, matching
segments **namespace-tolerantly by localname**, and takes the last segment that
resolves to a real element. Both absolute (`/ubl:Invoice/cac:…`) and
root-relative (`cac:…`, `cbc:BuyerReference`) paths are handled, in UBL and CII
alike (one post-pass in `einvoice.validate.validate_root` serves both syntaxes).

**The key is ABSENT — never `0`, never the document root, never a guess —
whenever:**

* the finding already carries a `source_line`. The two are **mutually
  exclusive**: no record ever has both;
* **no** named segment below the root resolves (`BR-DE-15`, `BR-DE-TMP-32`
  above). "Insert it somewhere in the invoice" is not attribution;
* the path **fully** resolves. Then the named element exists and the finding is
  about its value, so a line for it would be an error site, not an insertion
  point;
* a segment matches **more than one** child — any `cac:InvoiceLine/…` path on a
  multi-line invoice, or `cac:TaxTotal/cac:TaxSubtotal/…` when there are two VAT
  breakdowns. The path does not say which occurrence, and the shared parent
  would be a guess. This is the largest honest gap in coverage today;
* the path cannot be fully parsed (predicates, wildcards, `//`, attribute steps,
  the XPath fragments some catalog `location` hints carry), or the resolved
  element carries no parser line stamp.

Like `source_line`, it is purely additive on the **same**
`einvoice-conformance-report/v1` schema id, does **not** bump `report_version`,
and does **not** participate in the baseline-diff identity key. It is appended
after every existing key, so a consumer that ignores it reads a byte-identical
record.

**Where it is rendered.** Only the two JSON surfaces so far — `einvoice
validate --json` and the `json` report (hence `validate-batch --json`, whose
per-file entries are those records). The text, `junit`, `sarif`, `github`,
`azure`, `gitlab` and `html` surfaces do **not** show it yet; wiring it into
them, with the "insertion point, not an error" wording preserved, is tracked
separately.

## Exit codes

Mirrors `einvoice.cli` so a build fails exactly when the invoice does:

| code | meaning |
|------|---------|
| `0`  | No fatal violations — the invoice is valid. |
| `1`  | At least one fatal violation. |
| `3`  | Input not well-formed XML (report carries `error`, `valid=false`). |

## JUnit output (`--format junit`)

`--format junit` is an **additional projection** of the exact same validator
outcome — it changes no rule logic and does **not** alter the JSON schema or
`REPORT_VERSION` (the JSON contract above is unchanged; JUnit is a separate
rendering meant for CI dashboards that already understand JUnit XML, e.g.
GitLab CI, Jenkins, GitHub Actions test reporters).

Standard library only (`xml.sax.saxutils` for escaping); no `lxml`, no new
dependency. The document goes to **stdout**; the **exit code is identical to
the JSON path** (`0` valid / `1` fatal / `3` not-well-formed).

Shape:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<testsuites name="einvoice-conformance" tests="N" failures="F" errors="E">
  <testsuite name="<profile>" tests="N" failures="F" errors="E">
    <testcase name="BR-DE-15" classname="<profile>">
      <failure message="&lt;Schematron message&gt;">fatal: &lt;offending field/XPath&gt;</failure>
    </testcase>
    <testcase name="BR-XX" classname="<profile>">
      <system-out>warning: &lt;message&gt; (&lt;field&gt;)</system-out>
    </testcase>
  </testsuite>
</testsuites>
```

- Each **reported** violation becomes one `<testcase>` whose `name` is the rule
  id (`BR-*`, `S-*`, `BR-DE-*`, `BR-DEX-*`) and whose `classname` is the profile.
- A `fatal` violation renders a `<failure>`: the Schematron message is the
  `message` attribute, the offending field/XPath is the failure body — so CI
  shows both *what* and *where*.
- A non-fatal violation (`warning` / `information`) renders a `<system-out>`
  note and **no** `<failure>`; it does not fail the build.
- Passing / absent-violation rules are **not** emitted individually, but the
  `tests` / `failures` / `errors` counts are accurate: `tests` = number of
  reported violations, `failures` = number of `fatal` violations, `errors` = 0.
- Not-well-formed XML emits a single `<testcase name="not-well-formed">` with an
  `<error>` (so `errors="1"`, `tests="1"`, `failures="0"`) and exits `3`.

All text is XML-escaped with `xml.sax.saxutils`.

## SARIF output (`--format sarif`)

[SARIF](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html) (Static
Analysis Results Interchange Format) is the JSON format GitHub code-scanning
ingests to render **inline PR annotations**: upload the file with the
`github/codeql-action/upload-sarif` action and each finding shows up as a comment
on the offending line. `--format sarif` is a **pure projection** of the exact
same `build_report()` findings — it adds no rule logic and invents no wording;
every human string is either the validator message/field or a field already
committed in `remediation_catalog.json`.

The document conforms to OASIS **SARIF 2.1.0** (`version` `"2.1.0"`, `$schema`
the OASIS raw-schema URL — a string literal, never fetched), with one `runs`
element. Mapping:

- `runs[0].tool.driver.name` = `"einvoice"`, `informationUri` = the repo URL.
- `tool.driver.rules[]` — one `reportingDescriptor` per **fired** rule id
  (deduplicated by id): `id`/`name` = the rule id, `shortDescription.text` = the
  catalog `title`, `fullDescription.text` = the catalog `fix` hint, `help.text` =
  the fix hint plus a line listing the rule's `BT-`/`BG-` business terms.
- `runs[0].results[]` — one `result` per reported violation: `ruleId` = the rule
  id (every result's `ruleId` is a declared driver rule — no orphans),
  `message.text` = the violation message (falling back to the catalog title), and
  a `locations[]` entry when a location is known (omitted otherwise). That
  entry carries both halves:
  - `logicalLocations[]` (`kind: "member"`) naming the offending
    field/XPath;
  - `physicalLocation.artifactLocation.uri` = the invoice path exactly as you
    typed it on the command line, URI-shaped (forward slashes; percent-encoded
    only where a character is illegal in a URI reference — see
    [REPORT-FORMATS.md](REPORT-FORMATS.md) "Path echo"), plus
    `region.startLine` — the 1-based source line — **only** for a finding the
    parser could attribute to a concrete element. An absence rule such as
    BR-16 gets the `artifactLocation` and no `region`; there is never a
    guessed line 1 and never a `startLine` of `0`. Both members are what
    GitHub code scanning reads to place the inline annotation.
- `results[].partialFingerprints["einvoice/v1"]` = a SHA-256 over the rule id
  and the logical location **only** — deliberately not the source line, so a
  finding that moves to a new line still de-duplicates against the previous
  run.
- Severity → SARIF `level`: `fatal` → `error`, `warning` → `warning`, everything
  else (`information`) → `note`.
- Not-well-formed XML emits a single `error`-level result whose `ruleId` is
  `not-well-formed` and exits `3`; the exit code otherwise matches the JSON path
  (`0` valid / `1` fatal).

Honest scope note: the SARIF document reflects **this one report run** against
the invoice you passed — it is not a standing rule inventory. Only rules that
actually fired appear in `tool.driver.rules`, so a clean invoice yields an empty
`rules`/`results` pair. Standard-library `json` only; no new dependency, no
network.

## Badge output (`--format badge`)

`--format badge` emits a [shields.io **endpoint badge**](https://shields.io/badges/endpoint-badge)
JSON object — the small schema shields.io reads when you point a badge at a
committed or hosted JSON file with `?url=`. Like the JUnit/SARIF/HTML paths it is
a **pure projection** of the same `build_report()` findings: no rule logic, no
invented wording, and the badge state is derived from the very same
`fatal_count` / `warning_count` counts (and the not-well-formed `error` flag)
that drive the JSON verdict and the process exit code.

The emitted object is the documented endpoint minimum — only these four keys
(optional endpoint keys such as `labelColor`, `namedLogo`, `isError`, `style`,
`cacheSeconds` are intentionally omitted to keep it zero-dependency and stable):

```json
{
  "schemaVersion": 1,
  "label": "XRechnung",
  "message": "conformant",
  "color": "brightgreen"
}
```

The `label` names **the standard the run was actually graded under**, taken from
the report's `profile`: `--profile xrechnung` (the `python3 -m einvoice.report`
default) labels the badge `"XRechnung"`, `--profile en16931` (the `einvoice
validate` console-script default) labels it `"EN 16931"`. That matters because
the XRechnung CIUS adds the `BR-DE-*` / `BR-DEX-*` rules on top of EN 16931, so
a badge that said `"EN 16931"` after a CIUS run both named the wrong standard
and hid the stricter grading it passed. An unrecognised profile falls back to
`"EN 16931"` — the base standard every profile is a CIUS on top of — rather
than putting a bare profile id on a public README.

State mapping (message and color; unchanged by the profile in effect):

- **zero fatal, zero warning** → `message` `"conformant"`, `color`
  `"brightgreen"`.
- **zero fatal, ≥1 warning** → `message` `"conformant (N warnings)"` (N = the
  warning count), `color` `"yellow"` — it clears the fatal gate but is not clean.
- **≥1 fatal** → `message` `"N issue(s)"` where **N is the FATAL count** (the
  same count that determines the exit code, not the total finding count),
  `color` `"red"`.
- **not-well-formed XML** → `message` `"not well-formed"`, `color` `"red"`,
  exit `3` — mirroring the JSON/JUnit/SARIF/HTML not-well-formed contract.

The exit code is identical to the JSON path (`0` valid / `1` fatal / `3`
not-well-formed), so `--format badge` composes in CI: fail the job on the exit
code, and commit the JSON so a README badge can render the last verdict.

Honest scope note: the badge reflects **THIS committed report run**, not a live
hosted service. shields.io fetches whatever JSON URL you give it, so the badge is
only as fresh as the JSON you commit or publish — regenerate and commit it in the
same CI step that runs the report. Standard-library `json` only; no new
dependency, no network.

Copy-paste README snippet (commit `badge.json` next to your invoice, then have
shields.io consume it via the raw file URL):

```sh
# in CI, regenerate the committed badge from the authoritative report run
python3 -m einvoice.report --profile xrechnung --format badge invoice.xml > badge.json
```

```markdown
![XRechnung conformance](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/OWNER/REPO/BRANCH/badge.json)
```

## HTML output (`--format html`)

`--format html` renders a **single self-contained static HTML document** (full
`<!doctype html>` … `</html>`) meant to be shared or archived as a build
artifact — attach it to a CI run, email it to a supplier, open it offline. Like
the JUnit/SARIF paths it is a **pure projection** of the same `build_report()`
findings: no rule logic, no invented wording. Layout:

- a pass/fail **banner** ("Conformant" vs "Not conformant") built from the same
  `valid` / `fatal_count` / `warning_count` / `violation_count` summary fields
  the JSON path exposes;
- one **card per violation** carrying the rule id, a severity pill
  (fatal/warning/information), the remediation `title`, the violation `message`,
  and a definition list of the catalog `fix` hint, the `BT-`/`BG-` business
  terms, the offending `field`, and the `location` hint;
- not-well-formed XML renders a single **error row** with the `not-well-formed`
  code + the parser message and exits `3` — mirroring the JSON/JUnit/SARIF
  not-well-formed contract; the exit code otherwise matches the JSON path
  (`0` valid / `1` fatal).

Self-containment is a hard guarantee: the only styling is one inline `<style>`
block — **no external CSS/JS/CDN, no `<img>`, no web fonts, no analytics** — so
the file opens with **zero network requests**. Every invoice- and catalog-derived
string is HTML-escaped (`html.escape`, quotes included) before it reaches the
markup, so a value containing `<script>` cannot inject anything. Honest scope: the
document reflects **this one report run** against the invoice you passed — it is a
static snapshot, not a live dashboard. `--pretty` is ignored (the HTML layout is
fixed), and `--baseline` is not combinable with `--format html`.

## Baseline diff mode (`--baseline <prev-report.json>`)

An **adoption on-ramp** for teams inheriting a non-conformant invoice pipeline.
A hard gate ("any fatal fails the build") is often too strict to switch on when
there are already dozens of known violations. Baseline diff mode instead fails
the build **only on a new regression** — a fatal violation that was *not* in a
captured baseline — while tolerating the pre-existing backlog. Point CI at a
baseline report captured once (a normal `--format json` run committed to the
repo), and the build turns red the day someone makes conformance *worse*, not
before.

```
# capture a baseline once (commit the JSON):
python3 -m einvoice.report --format json invoice.xml > baseline.json
# then gate every build against it:
python3 -m einvoice.report --baseline baseline.json invoice.xml
```

The baseline is any prior report of schema `einvoice-conformance-report/v1`
(it must be a JSON object with a `violations` array of
`{rule, field, severity, message}` records). The tool **re-validates** the
current invoice with `einvoice.validate` — it adds **no** rule logic — and
**diffs** the two violation sets by the stable key
**`(rule, field, message, severity)`**, respecting multiplicity.

The diff is emitted to **stdout** as its **own versioned document**, schema
`einvoice-conformance-diff/v1`. This is a distinct shape from the plain report,
so adding it leaves the plain report's `report_version` at **1**; the diff
document carries its own `report_version` (also starting at 1) and moves on its
own cadence. Programmatic entry points:
`einvoice.report.load_baseline(path) -> dict` and
`einvoice.report.build_diff(invoice_path, baseline_dict, profile=..., baseline_path=...) -> dict`.

### Diff document fields

| field                  | type        | meaning |
|------------------------|-------------|---------|
| `report_version`       | int         | The diff document's own version (starts at **1**). |
| `schema`               | string      | `einvoice-conformance-diff/v1`. |
| `mode`                 | string      | The literal `diff`. |
| `source`               | string      | The current invoice path that was validated. |
| `baseline`             | string/null | The `--baseline` file path supplied on the CLI. |
| `baseline_source`      | string/null | The `source` field recorded *inside* the baseline report. |
| `profile`              | string      | `en16931` or `xrechnung`. |
| `baseline_profile`     | string      | *(additive, `v1`)* Present **only** when the baseline document itself declares a `profile`. Always equal to `profile`: a baseline declaring a *different* profile is refused before any diff is computed (`einvoice validate --baseline` exits `2`), because the two profiles are different rule sets and the diff would otherwise grade a `--profile` change as a regression. A baseline declaring none diffs as before and the key is absent — one `note:` line on stderr records that the profile could not be checked. |
| `new_violations`       | list        | Violation records present **now** but absent in the baseline. Same four-key shape as `violations` above. |
| `resolved_violations`  | list        | Violation records present in the **baseline** but absent now. |
| `new_count`            | int         | `len(new_violations)`. |
| `resolved_count`       | int         | `len(resolved_violations)`. |
| `unchanged_count`      | int         | Violations present in both (with multiplicity). |
| `new_fatal_count`      | int         | `new_violations` whose `severity` is `fatal`. **Drives the exit code.** |
| `baseline_fatal_count` | int         | Fatal violations in the baseline. |
| `current_fatal_count`  | int         | Fatal violations in the current invoice. |
| `error`                | string      | Present **only** when the current invoice is not well-formed XML: `not-well-formed`. The diff lists are then empty. |
| `message`              | string      | Present **only** alongside `error`: the parser's human message. |

### Diff exit codes

Deliberately **more lenient** than plain mode — a pre-existing failure does not
break the build, only a regression does:

| code | meaning |
|------|---------|
| `0`  | **Zero** new fatal violations vs the baseline (pre-existing fatals are tolerated). |
| `1`  | At least one **new** fatal violation appeared — a regression. |
| `3`  | The current input is not well-formed XML (diff carries `error`, lists empty). |

A malformed, unreadable, or wrong-shape baseline file is reported with a clear
`error:` line on **stderr** and a nonzero exit — never a traceback.

## Versioning

`report_version` and `schema` move together. A **backward-compatible** addition
(a new optional top-level field, or an **additive** violation-record key that
consumers can ignore) leaves both unchanged. A **breaking** change
(renaming/removing a field, changing a field's type, or removing/renaming a
violation-record key) bumps `report_version` to 2 and mints a new `schema` id
(`einvoice-conformance-report/v2`). Consumers that pin on `schema` therefore
never silently mis-read a newer report.

The `title`, `fix_hint`, `terms` and `location` violation-record fields were
added this way; the OPTIONAL `source_line` and `insertion_point_line` fields and
the always-present
`element` field (0.2.7) follow the identical pattern: they are **additive** on
the **same** `einvoice-conformance-report/v1`
schema id. The original `rule`/`severity`/`message`/`field` keys are unchanged
and remain first, so existing consumers keep working untouched; the schema id
and `report_version` are deliberately **not** revved. (`source_line` and
`insertion_point_line` go
further than the remediation keys — each is present only on the subset of
violations it can honestly describe — but both are still
strictly additive: a record without them is byte-identical to the previous
shape.)

## Integrator export contract (`export/rules.json` + `export/coverage.json`)

An ERP integrator who wants a stable artifact to pin against — to map their own
internal checks to the engine's rule set, or to CI-gate on the published
coverage headline — should consume the two files under `einvoice/export/`
rather than reading engine internals or scraping `COVERAGE.md`:

- **`export/rules.json`** — one entry per business-rule id the engine actually
  fires (currently **288**). Each entry carries only what the engine already
  proves: `id`, `title`, `family` (`core` / `xrechnung-cius` /
  `xrechnung-extension` / `xrechnung-cvd-tmp` / `peppol-kosit-vendored`),
  `syntax` (`both` / `ubl` / `cii`), `severity` (`fatal` blocks validity;
  `warning` does not), the proven `bindings` (the `ubl` / `cii` syntax
  binding(s) it is differentially proven to fire in, each with its source
  Schematron artifact), and — where present — the verbatim `remediation`
  (`title` + `fix`).
- **`export/coverage.json`** — the honest headline numbers: `business_rules`
  total, the `syntax_binding` UBL/CII `proven`/`total` figures, and the
  per-`universes` implemented/excluded/missing counts.

Both files are **generated, never hand-maintained**: `einvoice/gen_export.py`
derives them from the committed machine sources (`coverage_matrix.json`,
`syntax_binding_catalog.json`, `remediation_catalog.json`, `cii_parity.json`).
The two syntax-binding *proven* counts are re-derived exactly as
`differential.py`'s `sb` / `sbcii` legs compute them — no number is a typed
literal. `test_export.py` pins byte-reproducibility (re-running the generator
must leave the committed files byte-identical) and pins every headline count to
the `COVERAGE.md` headline, so the export can never silently diverge.

**Versioning / stability policy.** Both files carry an integer top-level
`schemaVersion` (currently **1**). An **additive** change — a new optional
top-level field, or a new optional per-rule key that consumers can ignore —
leaves `schemaVersion` unchanged. A **breaking** change — renaming or removing a
field, or changing a field's type — bumps `schemaVersion` to `2`. The *values*
(rule set, counts) track the engine and move without a version bump; the
`schemaVersion` governs only the artifact **shape**, so an integrator can pin
`schemaVersion == 1` and safely re-pull the numbers. (The coverage prose itself
lives only in `COVERAGE.md`; it is intentionally not restated here to avoid
drift.)

## Conformance receipt schema (`einvoice-conformance-receipt/1`)

The `report` document above is the rich, CI-facing projection of a validation.
The **conformance receipt** is a different, smaller artifact with a different
job: a canonical, **byte-stable** attestation of one validation outcome, meant
to be hashed, anchored, and re-derived by an untrusting third party.
`python3 -m einvoice receipt <invoice.xml>` / `einvoice.receipt.build_receipt`
emits an envelope

```json
{"receipt": { ...body... }, "content_sha256": "<hex>"}
```

where `content_sha256` is the SHA-256 of the canonicalized body
(`json.dumps(body, sort_keys=True, separators=(",",":"))`, UTF-8). The body
carries no rule logic of its own — `verdict` / `well_formed` /
`failed_fatal_rules` are a deterministic projection of
`einvoice.validate.validate_file`. Determinism is the product: identical input
bytes + profile always yield a byte-identical receipt and content hash, with no
wall-clock leak (the only timestamp, `issued_at`, appears **only** if a caller
passes it, and is then part of the hashed body).

A **machine-checkable** JSON Schema (draft 2020-12) for this envelope is
committed at [`receipt.schema.json`](receipt.schema.json), with the stable
`$id` `https://verifyhash.com/schemas/einvoice-conformance-receipt/v1/receipt.schema.json`.

- **Envelope** (`additionalProperties: false`): requires `receipt` (the body
  object) and `content_sha256` (hex string).
- **Body** (`additionalProperties: false`): requires the seven core fields —
  `format`, `tool` (`{name, version}`), `profile`, `well_formed`, `verdict`,
  `input_sha256`, `failed_fatal_rules` (array of `{rule, message}`). `profile`
  is an enum `["en16931", "xrechnung"]`; `verdict` is an enum `["PASS",
  "FAIL"]`. `issued_at` is the one OPTIONAL body field.
- **Version binding.** The body `format` **const** is
  `"einvoice-conformance-receipt/1"`, bound to the `RECEIPT_FORMAT` constant in
  `einvoice/receipt.py`. `test_receipt_schema.py` imports `RECEIPT_FORMAT` and
  asserts the schema const equals it, so bumping the format without bumping the
  schema (or vice versa) turns the suite red — the same drift discipline the
  report schema uses for its `schema` const.

`test_receipt_schema.py` also validates REAL `build_receipt` output over the
committed golden fixtures (a valid + an invalid UBL and a valid + an invalid
CII/Factur-X invoice) against the schema, and asserts four malformed receipts
(flipped `verdict`, missing `content_sha256`, an unexpected extra body key, a
wrong `format` const) are rejected — using the same stdlib-only recursive
checker `test_report_schema.py` uses, so no runtime dependency is added.

**Note on the CII path.** `build_receipt` validates through the same
`validate_file` entry point every other surface uses, and since 0.2.7 that entry
point routes a `CrossIndustryInvoice` root to the CII engine — so a raw
CII/Factur-X XML yields a genuinely graded receipt, not a structural refusal.
Measured on `corpus/synthetic/synth-cii-good-fullshape.xml`: `verdict: PASS`,
`well_formed: true`, `failed_fatal_rules: []`, and `receipt --verify` reports
VERIFIED for it. A CII document that breaks a rule carries that rule's id in
`failed_fatal_rules`, exactly as a UBL one does. The deterministic `S-ROOT` FAIL
receipt (`well_formed: true`, one `S-ROOT` fatal) is still reachable — for a root
in neither syntax — and the schema accepts that shape too.

**Stability / versioning policy.** The `$id` and the `format` const are STABLE
within v1: additive, backward-compatible fields (like the optional `issued_at`)
may appear without changing them. Any BREAKING change to the receipt shape bumps
both `RECEIPT_FORMAT` and the schema `$id` to `.../v2` — consumers should match
on the `format` string.

## Conformance attestation schema (`einvoice-conformance-attestation/1`)

The receipt above attests validating **one** invoice. The **conformance
attestation** attests the **tool's own published conformance claim** — the rule
set, the coverage headline, the test-suite pass rates and the pinned corpus
content hashes — so a skeptical procurement evaluator can independently confirm
none of them have drifted since publication.
`python3 gen_attestation.py` / `einvoice.gen_attestation.build_attestation`
emits an envelope

```json
{"attestation": { ...body... }, "content_sha256": "<hex>"}
```

with the same canonicalization as the receipt (`json.dumps(body,
sort_keys=True, separators=(",",":"))`, UTF-8) and, deliberately, **no**
wall-clock timestamp: identical source artifacts always yield a byte-identical
attestation and content hash, which is exactly what lets a third party recompute
and compare.

A **machine-checkable** JSON Schema (draft 2020-12) for this envelope is
committed at [`attestation.schema.json`](attestation.schema.json), with the
stable `$id`
`https://verifyhash.com/schemas/einvoice-conformance-attestation/v1/attestation.schema.json`.

- **Envelope** (`additionalProperties: false`): requires `attestation` (the body
  object) and `content_sha256` (hex string).
- **Body** (`additionalProperties: false`): requires six sections — `format`,
  `rules` (`{by_family, count, rulesets}`), `coverage`
  (`{business_rules_total_asserted, syntax_binding{cii, ubl}}`),
  `testsuite_conformance` (`{cii, ubl}` each `{accepted, total}`), `corpus`
  (array of `{name, path, sha256, version}`), and `artifacts` (an open map of
  repo-relative path → hex SHA-256 string).
- **Version binding.** The body `format` **const** is
  `"einvoice-conformance-attestation/1"`, bound to the `ATTESTATION_FORMAT`
  constant in `einvoice/gen_attestation.py`. `test_attestation_schema.py`
  imports `ATTESTATION_FORMAT` and asserts the schema const equals it, so
  bumping the format without bumping the schema (or vice versa) turns the suite
  red — the same drift discipline the receipt and report schemas use.

`test_attestation_schema.py` also validates the committed `attestation.json` and
fresh `build_attestation()` output against the schema, and asserts malformed
attestations (wrong `format` const, missing `content_sha256`, an unexpected
extra body key, a wrong-typed `coverage` count, a corpus entry missing its
`sha256`) are rejected — using the same stdlib-only recursive checker the
receipt/report schema tests use, so no runtime dependency is added.

**Stability / versioning policy.** The `$id` and the `format` const are STABLE
within v1; any BREAKING layout change bumps both `ATTESTATION_FORMAT` and the
schema `$id` to `.../v2`.
