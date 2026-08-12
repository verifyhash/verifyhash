# Third-party Factur-X containers — provenance

Two **unmodified** Factur-X/ZUGFeRD PDF containers vendored from the test
resources of the leading Java e-invoicing library, so that this engine's
PDF-container reader is proven against bytes **nobody here produced**.

Every other PDF under `corpus/pdf/` is written by our own
`corpus/pdf/make_pdf_fixtures.py`. A reader is entitled to ask whether an
extractor that only ever sees its author's own output can read the files a real
toolchain emits. These two files answer that question, and
`einvoice/test_thirdparty_pdf.py` re-asks it on every run.

## Upstream

| | |
|---|---|
| Upstream repository | <https://github.com/ZUGFeRD/mustangproject> |
| Pinned commit sha | `857552e17c4d9341f1ced7933dc3dd9795de1937` (`master` HEAD at retrieval, committed 2026-08-11T19:26:26Z) |
| Path in upstream tree | `library/src/test/resources/` |
| Licence | **Apache-2.0** — reported by `api.github.com/repos/ZUGFeRD/mustangproject/license` as `spdx_id: Apache-2.0`; licence text at <https://github.com/ZUGFeRD/mustangproject/blob/master/LICENSE> |
| Retrieved | **2026-08-12** |

Both files were fetched from the **pinned commit**, not from a moving branch:

```
https://raw.githubusercontent.com/ZUGFeRD/mustangproject/857552e17c4d9341f1ced7933dc3dd9795de1937/library/src/test/resources/EN16931_Einfach.pdf
https://raw.githubusercontent.com/ZUGFeRD/mustangproject/857552e17c4d9341f1ced7933dc3dd9795de1937/library/src/test/resources/EN16931_1_Teilrechnung.pdf
```

Measured on 2026-08-12: the bytes at those two pinned URLs are identical
(`cmp`, byte for byte) to the same two paths on `master` at retrieval time. The
last upstream commits that touched each file are older than the pin —
`678d3ba6a184f05256a10d579b29bd0446bdb35d` (2024-11-13T22:04:59Z) for
`EN16931_Einfach.pdf` and `c5f5581aa85c63967f575cb6484d2cb0bd487d0a`
(2024-11-25T10:02:26Z) for `EN16931_1_Teilrechnung.pdf` — so the pinned tree
and those commits carry the same content.

## Vendored files (sizes measured off disk on 2026-08-12)

| file | bytes | sha256 |
|---|---|---|
| `EN16931_Einfach.pdf` | 37897 | `05b5a382db8fdc60d1e9ec31fef7fb09c91d68413b9187f7ca116aed116ed1d0` |
| `EN16931_1_Teilrechnung.pdf` | 42572 | `95f99e97fcb67a628077f54b2a20c7dbfc738de337106b4262f6f46228a869d3` |

The bytes are **not** modified in any way — no re-save, no re-compression, no
metadata edit. `test_thirdparty_pdf.py` re-measures both sizes and both digests
against this table on every run, so a silent re-fetch or an accidental edit
fails the build rather than quietly changing what the proof proves.

## What these files are (measured, not assumed)

Facts read out of the vendored bytes themselves on 2026-08-12:

* header `%PDF-1.6`; a **classic** cross-reference table (one `trailer`
  keyword, zero `/XRef` and zero `/ObjStm` occurrences) — i.e. the container
  layout `einvoice.pdf_container` supports, which is also what PDF/A-3 practice
  produces (PDF/A-1 forbids cross-reference streams outright).
* XMP metadata declaring `pdfaid:part 3` + `pdfaid:conformance B` (PDF/A-3B)
  and the Factur-X extension schema with `ConformanceLevel EN 16931`,
  `DocumentType INVOICE`, `DocumentFileName factur-x.xml`.
* one embedded file, `factur-x.xml`, with `/AFRelationship /Alternative`;
  extracted payloads are 13,397 bytes (`EN16931_Einfach`) and 19,424 bytes
  (`EN16931_1_Teilrechnung`), both `rsm:CrossIndustryInvoice`.
* the PDF page content was rendered by WeasyPrint and the container assembled
  by pypdf (per each file's `/Producer` and `pdf:Producer`). Worth stating
  plainly: these are the invoices Mustangproject **publishes and tests
  against**, not proof of what its PDF *writer* emits. The honest claim is the
  narrow one — this reader handles real, externally-produced EN 16931 Factur-X
  containers from the incumbent's own corpus.

## Verdicts this engine gives them (measured 2026-08-12)

Both files, from a repository checkout:

```
python3 einvoice.py validate corpus/pdf/thirdparty/EN16931_Einfach.pdf
  -> exit 0, PASS (all implemented fatal rules, profile=en16931)

python3 einvoice.py validate corpus/pdf/thirdparty/EN16931_Einfach.pdf --profile xrechnung
  -> exit 1, FAIL: BR-DE-1, BR-DE-2, BR-DE-15 (fatal) + BR-DE-21 (warning)
```

`EN16931_1_Teilrechnung.pdf` gives the identical verdict on both profiles. No
`FX-CONTAINER-*` / `FX-PDFA3-*` container-declaration finding fires on either
file — the containers are internally consistent, and the test asserts that
absence rather than inventing a warning.

That split is the point, and it is not a defect in these invoices: they are
**EN 16931** invoices, and they conform to EN 16931. The German XRechnung CIUS
adds national requirements on top (payment instructions, a seller contact
group, a buyer reference, the XRechnung specification identifier) that a plain
EN 16931 invoice is not obliged to carry.

## Licence and attribution

Copyright the Mustangproject contributors. Licensed under the Apache License,
Version 2.0 — <https://www.apache.org/licenses/LICENSE-2.0>, upstream copy at
<https://github.com/ZUGFeRD/mustangproject/blob/master/LICENSE>. The files are
redistributed here unmodified, for testing, with attribution; Apache-2.0 §4
permits redistribution provided the licence and attribution travel with the
copies, which is what this file is.
