# einvoice — Schnellstart auf Deutsch

> **Zurück zur englischen Doku:** der ausführliche, testausgeführte Quickstart
> ist [`QUICKSTART.md`](QUICKSTART.md); die vollständige Referenz (CLI-Vertrag,
> Abdeckungs- und Sicherheitsdetails) ist [`README.md`](README.md).

**einvoice** validiert elektronische Rechnungen offline gegen die
Geschäftsregeln von **EN 16931** und der deutschen **XRechnung** — auf der
Kommandozeile, ohne Cloud-Dienst, ohne Netzwerkzugriff, mit null
Laufzeitabhängigkeiten (reine Python-3-Standardbibliothek: kein Java, kein
Saxon, keine Schematron-Toolchain). Geprüft werden UBL-2.1-`Invoice`- und
UN/CEFACT-CII-Dateien, wahlweise im Profil `en16931` (europäischer Kern) oder
`xrechnung` (Kern plus die deutsche KoSIT-Schicht mit den `BR-DE-*`-Regeln:
Käuferreferenz/Leitweg-ID, Verkäuferkontakt, Zahlungsangaben, Skonto). Ein
UBL-2.1-`CreditNote` (Wurzel `CreditNote-2:CreditNote`) wird durch dieselbe
EN-16931-Engine wie eine `Invoice` validiert.

**Kommando-Parität, maschinell erzwungen:** jeder Befehl in einem Code-Block
dieser Seite ist **byte-identisch** mit einem Befehl aus den englischen,
gegen die echte Engine testausgeführten Anleitungen (`QUICKSTART.md` /
`README.md`). Der Paritäts-Test in `test_install_command_drift.py` schlägt
fehl, sobald hier ein Kommando auftaucht, das dort nicht steht — die deutsche
und die englische Anleitung können bei den Kommandos also nicht
auseinanderlaufen. Übersetzt ist auf dieser Seite nur die Prosa; amtliche
Regel- und Korrekturtexte werden **nicht** übersetzt (den deutschen
KoSIT-Originaltext liefert die CLI selbst, siehe `--lang de` unten).

## Was ein grünes Ergebnis ehrlich bedeutet

Der Prüfer setzt **297 Geschäftsregeln** durch; jede ist differentiell gegen
die offiziellen CEN-/KoSIT-Schematron-Artefakte bewiesen. Das maßgebliche,
maschinell geprüfte Regelinventar — mit jeder dokumentierten Ausnahme und
wörtlichen Artefakt-Belegen — ist [`COVERAGE.md`](COVERAGE.md); jede Zahl in
diesem Abschnitt lässt sich dort nachrechnen. Exit-Code `0` heißt: *keine
implementierte fatale Regel hat ausgelöst*. Es heißt **nicht**
„rechtsverbindlich konforme XRechnung“. Die wichtigsten Grenzen:

- **8** offizielle `BR-CL-*`-Codelisten-Prüfungen sind bewusst zurückgestellt
  und als dokumentierte Ausnahmen geführt — nicht als Abdeckung gezählt.
- Eine strukturelle **XSD-Validierung findet nicht statt**; geprüft werden
  die Geschäftsregeln, nicht das Schema.
- **50 Regeln** tragen einen amtlichen deutschen Meldungstext aus dem
  mitgelieferten KoSIT-Artefakt; die CLI zeigt ihn unter `--lang de` wörtlich —
  nie eine maschinelle Übersetzung, die als amtlicher Text ausgegeben würde.
  Alle übrigen Regeln melden bewusst englisch (es existiert schlicht kein
  amtlicher deutscher Text zum Zitieren).

Lassen Sie vor dem tatsächlichen Einreichen trotzdem den offiziellen
Validator Ihres Empfängers laufen — dieses Werkzeug ist der schnelle
Vorab-Check, der die typischen Fehler früh und offline fängt.

## 1. Installieren bzw. direkt starten

Alles Folgende läuft aus dem Verzeichnis `einvoice/` eines
Repository-Checkouts (die relativen Pfade unten setzen das voraus). Die zwei
Beispielrechnungen liegen im Repository und werden in
[`examples/README.md`](examples/README.md) Feld für Feld erklärt:
`fixed.xml` ist eine gültige XRechnung, `broken.xml` dieselbe Datei ohne
Käuferreferenz (BT-10) und ohne Verkäuferkontakt (BG-6).

**a) Direkt aus dem Checkout — nichts zu installieren:**

```sh
python3 einvoice.py validate --profile xrechnung examples/01-missing-fields/fixed.xml
```

**b) Per `pip` installieren**, wer das `einvoice`-Kommando im `PATH` will
(null Laufzeitabhängigkeiten, `dependencies = []` in `pyproject.toml`;
derselbe Codepfad wie Form a, per `test_packaging.py` bewiesen):

```sh
python3 -m pip install .
einvoice validate --profile xrechnung examples/01-missing-fields/fixed.xml
```

**c) Aus PyPI installieren**, wenn Sie gar keinen Checkout wollen — das
veröffentlichte Paket heißt `verifyhash-einvoice`:

```sh
python3 -m pip install verifyhash-einvoice
```

Achtung beim Namen: ein bloßes `pip install` mit dem kurzen Namen `einvoice`
holt ein **fremdes, gleichnamiges PyPI-Paket** — genau davor schützt der
Drift-Test (`test_install_command_drift.py`). Form b (`pip install .`)
installiert dagegen genau den Checkout, den Sie vor sich haben: der Weg für
air-gapped Rechner oder wenn Sie einen exakten Stand reproduzierbar pinnen
wollen. Alle drei Formen fahren denselben Codepfad.

Warum `--profile xrechnung`? Die zwei fehlenden Pflichtangaben sind deutsche
`BR-DE-*`-Regeln aus der XRechnung-Schicht, nicht aus dem EN-16931-Kern —
unter dem Standardprofil `en16931` besteht die kaputte Datei.

## 2. Eine Rechnung prüfen: der Exit-Code ist der Vertrag

Die gültige Rechnung endet mit Exit-Code **0**:

```sh
python3 einvoice.py validate --profile xrechnung examples/01-missing-fields/fixed.xml; echo "exit=$?"
```

druckt nach der menschenlesbaren Zusammenfassung die Zeile `exit=0`. Die
kaputte Rechnung fällt mit Exit-Code **1** durch. Die Ausgabe führt die erste
verletzte fatale Regel ausführlich auf — mit betroffenem XML-Element und den
beiden Wegen zu ihrer Erklärung —, nennt danach die Gesamtzahl der Befunde und
listet unter `also violated:` jede weitere Regel, die derselbe Lauf verletzt
hat. Diese Datei löst drei Befunde auf einmal aus — zwei fatale
Regelverletzungen und einen nicht-fatalen Hinweis —, und ein einziger Lauf
zeigt alle drei:

```sh
python3 einvoice.py validate --profile xrechnung examples/01-missing-fields/broken.xml
```

```text
FAIL: examples/01-missing-fields/broken.xml
  BR-DE-2: The group 'SELLER CONTACT' (BG-6) must be transmitted.
  offending element: cac:AccountingSupplierParty/cac:Party/cac:Contact (insertion point examples/01-missing-fields/broken.xml:28)
  how to fix: einvoice --explain BR-DE-2
  rule page:  https://verifyhash.com/einvoice/rules/BR-DE-2/
  3 finding(s) total: 2 fatal, 1 non-fatal (--format json carries every field of each)
  also violated:
    [fatal] BR-DE-15: The element 'Buyer reference' (BT-10) must be transmitted.
    [information] BR-DE-TMP-32: The invoice should state the delivery/service date: BT-72 'Actual delivery date', BG-14 'Invoicing period', or BG-26 'Invoice line period' on every line.
Syntax-binding warnings: 0
```

Sie müssen also nicht Regel für Regel neu prüfen: ein Lauf nennt alles, was zu
reparieren ist. Die `also violated:`-Liste ist bei 10 Zeilen gedeckelt; bei
mehr Befunden sagt die Ausgabe, wie viele sie ausgelassen hat, und verweist auf
`--format json`, das nie kürzt. Element und Fix-Wege bekommt nur die Kopfregel;
dieselbe Tiefe zu jeder weiteren Regel liefert `einvoice --explain BR-DE-15`.

`einvoice --explain BR-DE-2 --lang de` gibt denselben Katalogeintrag mit dem
amtlichen deutschen Wortlaut aus (`--lang de` färbt auch die Meldung in der
zweiten Zeile oben ein); die `rule page` ist dieselbe Regel als Webseite. Die
Regel-ID stammt immer aus **diesem** Lauf, und die `rule page`-Zeile erscheint
nur für Regeln, die der mitgelieferte Remediation-Katalog wirklich führt.

So sieht dieser Aufruf wirklich aus — die Regel-ID aus der `how to fix:`-Zeile
oben, unverändert zurück an die CLI gereicht:

```sh
einvoice --explain BR-DE-2 --lang de
```

```text
BR-DE-2  Die Gruppe "SELLER CONTACT" (BG-6) muss übermittelt werden.

  requires : Die Gruppe "SELLER CONTACT" (BG-6) muss übermittelt werden.
  BT/BG    : BG-6
  location : /ubl:Invoice/cac:AccountingSupplierParty (UBL-2.1-Pfad)
  fix      : Ergänzen Sie das erforderliche Element bei `/ubl:Invoice/cac:AccountingSupplierParty`: Die Gruppe "SELLER CONTACT" (BG-6) muss übermittelt werden.
  severity : fatal
  source   : xrechnung-ubl (Schematron)
  syntax   : Die Adressen in „location“ und „fix“ sind UBL-2.1-Pfade; in UN/CEFACT-CII (ZUGFeRD/Factur-X) adressiert dieselbe Regel `rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeAgreement/ram:SellerTradeParty`
  german   : Titel/„requires“ = amtlicher KoSIT-XRechnung-Text aus <sch:assert> (wortgleich übernommen); „fix“ = Übersetzung dieses Projekts
  assert   : Die Gruppe "SELLER CONTACT" (BG-6) muss übermittelt werden.
  rule page: https://verifyhash.com/einvoice/rules/BR-DE-2/
```

Der Aufruf liest keine Rechnung und prüft nichts: er schlägt ausschließlich im
mitgelieferten Katalog nach, läuft deshalb offline und aus jedem Verzeichnis und
endet mit `0`, wenn die ID katalogisiert ist. Lesen Sie die elf Zeilen so:
`location` ist die Stelle, an der Sie im Dokument nachsehen, `fix` die konkrete
Änderung, `BT/BG` sind die EN-16931-Geschäftsbegriffe (in der Norm und im
Feld-Mapping Ihres ERP suchbar), `assert` ist der normative Originalsatz aus dem
KoSIT-Schematron und `rule page` dieselbe Regel als Webseite.

Die `syntax`-Zeile beantwortet die Frage, die `location` bisher offen ließ:
XRechnung hat **zwei** zulässige XML-Syntaxen, und die Adresse oben existiert
nur in einer davon. Bei `BR-DE-2` ist es ein UBL-2.1-Pfad — halten Sie eine
ZUGFeRD- oder Factur-X-Datei (UN/CEFACT-CII) in der Hand, kann Ihr Dokument
`/ubl:Invoice/cac:AccountingSupplierParty` gar nicht enthalten, und die Zeile
nennt Ihnen stattdessen die CII-Adresse. Sie wird je Regel aus deren eigener
Schematron-Herkunft abgeleitet; wo dieses Projekt keinen **belegten** CII-Pfad
hat, sagt es das und nennt die Geschäftsbegriffe, statt eine Adresse zu
erfinden. Bei 2 der 297 katalogisierten Regeln (`BR-DEX-15`, `BR-TMP-3`) ist es
umgekehrt: dort ist `location` selbst ein CII-Pfad, und auch das steht da.

Ehrlich zur Version: Der Block oben stammt aus einem Lauf gegen den
Repository-Stand. Die derzeit veröffentlichte Version 0.2.9 gibt acht dieser
elf Zeilen zeichengleich aus; drei weichen ab. Die `syntax`-Zeile druckt 0.2.9
noch gar nicht. Bei `location` druckt sie nur den nackten Pfad, ohne die
`(UBL-2.1-Pfad)`-Kennzeichnung dahinter. Und die `german`-Zeile, die die
Herkunft der Texte erklärt, druckt sie noch auf Englisch (`title/requires =
official KoSIT XRechnung <sch:assert> text (verbatim); fix = project
translation`); der hier gezeigte deutsche Wortlaut genau dieser einen Zeile ist
der, den die nächste veröffentlichte Version ausgibt. Inhaltlich sagen beide
Fassungen dasselbe — Regel-ID, Feldwerte, `rule page` und Exit-Code sind schon
in 0.2.9 exakt die gezeigten; neu ist nur, dass dieser Build Ihnen dazusagt, in
welcher der beiden Syntaxen die Adressen stehen.

Was hier amtlich ist und was nicht: Das mitgelieferte deutsche Regelwerk ist das
KoSIT-XRechnung-Schematron **2.5.0**, das der CIUS **XRechnung 3.0.2**
entspricht — jeder `BR-DE-*`-Befund dieses Builds ist die Aussage genau dieser
veröffentlichten Fassung, eine andere XRechnung-Version ist nicht impliziert.
Amtlichen deutschen Wortlaut, wortgleich aus `<sch:assert>` übernommen, tragen
**50 von 297** katalogisierten Regeln — im Katalog als `de_source: "kosit"`
markiert. Alle 50 stammen aus den deutsch verfassten Familien `BR-DE-*`,
`BR-DEX-*` und `BR-TMP-*` (dazu gehört auch das oben gezeigte `BR-DE-2`);
umgekehrt gilt das aber nicht: von den 57 Regeln dieser Familien haben 7 —
sämtlich `BR-DEX-*`, etwa `BR-DEX-04` — im KoSIT-Schematron einen englisch
formulierten `<sch:assert>`, es gibt für sie also gar keinen amtlichen
deutschen Satz zu zitieren. Titel und Fix-Hinweis liegen zwar bei allen 297
Regeln auf Deutsch vor, bei den übrigen 247 aber als Übersetzung dieses
Projekts und nicht von der KoSIT; welcher Fall vorliegt, sagt die
`german`-Zeile pro Regel. Die Regel-für-Regel-Tabelle steht in
[`COVERAGE.md`](COVERAGE.md).

Der komplette Vertrag für Skripte und CI-Gates: `0` = keine implementierte
fatale Regel verletzt, `1` = mindestens eine fatale Verletzung, `2` =
Bedienfehler, `3` = kein wohlgeformtes XML — die vollständige, testgeprüfte
Tabelle steht in [`EXIT-CODES.md`](EXIT-CODES.md).

Maschinenlesbar wird das Ergebnis mit `--json` (Exit-Code unverändert `1`,
alle Befunde inklusive Regel-ID, Meldung, Element und Schweregrad):

```sh
python3 einvoice.py validate --json --profile xrechnung examples/01-missing-fields/broken.xml
```

Verlassen Sie sich in Skripten auf den Exit-Code oder das JSON-Feld `valid`,
nie auf den menschenlesbaren Text. Deutsche Fehlermeldungen — für die 50
Regeln mit amtlichem KoSIT-Text — liefert die Option `--lang de`; sie ändert
ausschließlich den Meldungstext, nie Befunde, Exit-Codes oder das
`--json`-Ergebnis (Details: Abschnitt „German-language messages“ in
[`README.md`](README.md)).

## 3. PDF-Rechnungen (ZUGFeRD / Factur-X): dieselbe CII, nur verpackt

Eine hybride PDF/A-3-Rechnung trägt genau dasselbe
`rsm:CrossIndustryInvoice`-XML als eingebetteten Anhang. Sie können den
Container deshalb direkt demselben Kommando übergeben, das Sie oben schon
benutzt haben: `einvoice validate invoice.pdf` holt den Anhang **allein mit
der Standardbibliothek** heraus (kein PyPDF, kein Ghostscript, kein
Netzzugriff) und bewertet ihn nach exakt denselben Regeln, die es auf dieses
XML allein anwenden würde. Es ist also **keine zweite Engine**, sondern
derselbe Prüflauf mit einer anderen Verpackung. Am mitgelieferten Fixture aus
diesem Repository:

| Kommando | Exit | Warum |
| --- | --- | --- |
| `einvoice validate corpus/pdf/facturx-valid.pdf` | `0` | konform unter dem Standardprofil `en16931` der CLI |
| `einvoice validate --profile xrechnung corpus/pdf/facturx-valid.pdf` | `1` | 3 fatale Verletzungen (`BR-DE-23-b`, `BR-DE-31`, `BR-TMP-3`) + 2 Warnungen |
| `einvoice validate corpus/pdf/no-embedded.pdf` | `3` | ein PDF ohne Embedded-Files-Namensbaum → `unsupported-container` |

Ehrliche Grenzen, die Sie kennen sollten, bevor Sie das in CI verdrahten:

- Der Extraktor ist ein PDF-Leser für den **klassischen Fall**. Verschlüsselte
  PDFs, Cross-Reference-Stream-/Object-Stream-Layouts (PDF 1.5+ ohne
  klassischen `trailer`), abgeschnittene Dateien und unbekannte Stream-Filter
  lassen sich nicht öffnen. Diese Fälle enden mit Exit-Code `3`, dem
  wörtlichen Token `unsupported-container` und einer Zeile, die den konkreten
  Grund benennt — nie eine Vermutung und nie eine falsche `0`. In der Praxis
  sind die PDF/A-3-Dateien, die echte ERP-Exporter erzeugen, der klassische
  Fall; ein von einem Optimierer neu geschriebenes PDF möglicherweise nicht.
- Gelesen wird nur die **erste** eingebettete Rechnungs-Dateispezifikation.
- Die `FX-CONTAINER-*`-Prüfungen (`/AFRelationship`, `/AF`, das
  XMP-Factur-X-Profil und seine Übereinstimmung mit der `CustomizationID` der
  CII, die PDF/A-3-Kennzeichnung) prüfen die *Verpackung*, nicht die Rechnung.
  Berichtet werden sie von der Report-Oberfläche
  (`python3 -m einvoice.report <invoice.pdf>`), von `validate-batch` und von
  `einvoice validate --format <fmt> <invoice.pdf>` — **nicht** in der
  Standard-Textausgabe und nicht im `--json` des Einzeldatei-`validate`, das
  das Rechnungsurteil ausgibt. Wer die Konformität der Verpackung braucht,
  nimmt die Report-Oberfläche.

## 4. Was steckt in diesem Build?

Bevor Sie einem grünen Ergebnis trauen, fragen Sie das Werkzeug selbst, was
es implementiert (nur lesend, Exit-Code `0`):

```
python3 -m einvoice info
```

nennt Version, Profile, Report-Formate, die Regelzahl und den
Attestierungs-Hash — jede Zahl wird zur Laufzeit aus denselben committeten
Artefakten gelesen, gegen die auch die Testsuite prüft. Als CI-Fähigkeits-Gate
vor dem eigentlichen Validieren (bricht ab, bevor eine Rechnung angefasst
wird, falls dem installierten Build ein benötigtes Profil oder Format fehlt):

```
python3 -m einvoice info --json | python3 -c "import json,sys; d=json.load(sys.stdin); assert 'xrechnung' in d['profiles'] and 'sarif' in d['formats']"
```

## 5. Ein weiterleitbarer Bericht auf Deutsch: `--format html` + `--lang de`

Die Terminalausgabe ist für Sie. Für die Steuerberatung, die Buchhaltung oder
den Lieferanten, der die Rechnung geschickt hat, erzeugt dieselbe CLI statt
dessen ein Dokument. Der Befehl steht wörtlich so in
[`QUICKSTART.md`](QUICKSTART.md):
`einvoice validate --profile xrechnung --lang de --format html invoice.xml`

**Was dabei herauskommt.** Ein einziges, in sich geschlossenes HTML-Dokument
auf der Standardausgabe — leiten Sie es in eine Datei um, um es abzulegen oder
an eine Mail zu hängen. Es lädt **keine externe Ressource** nach: das gesamte
Styling steckt in einem eingebetteten `<style>`-Block, es gibt kein `<script>`,
kein Bild, keine Web-Schrift, kein CDN, kein Tracking. Die Datei stellt sich
also offline und in einem Archivordner in fünf Jahren noch genauso dar wie
heute. Regel-IDs mit veröffentlichter Referenzseite sind als gewöhnliche Links
hinterlegt; ein Link fordert nichts an, solange ihn niemand anklickt. Der
Bericht enthält keinen Zeitstempel und keine unsortierte Aufzählung — zwei
Läufe desselben Builds über dieselbe Rechnung liefern byte-identische Dateien.

**Deutsch, mit `--lang de`.** Titel, Überschriften, Statusbanner und
Feldbeschriftungen sind deutsch, die Deklaration lautet `<html lang="de">`, und
jeder Befund trägt seinen Korrekturhinweis unter der Überschrift `Behebung`.
Der Empfänger kann damit arbeiten, ohne Englisch lesen zu müssen.

**Der Fußbereich belegt die Herkunft.** Er nennt die Engine-Version, die Zahl
der geprüften Geschäftsregeln (Regelzahl) und den vollständigen 64-stelligen
Attestierungs-Hash (SHA-256) — nie abgekürzt, denn ein gekürzter Hash lässt
sich nicht nachrechnen. Diese Angaben werden nicht in den Bericht getippt,
sondern aus derselben Nutzlast gelesen, die `einvoice info --json` ausgibt: Der
Empfänger führt `einvoice info --json` auf seiner eigenen Installation aus und
vergleicht. Stimmen die Werte überein, stammt der Bericht aus demselben Build,
den er selbst laufen lässt; ein abweichender Attestierungs-Hash bedeutet einen
anderen Build, nicht eine andere Rechnung. Was ein Build nicht ermitteln kann
(der In-Browser-Validator etwa führt keine Attestierung mit), lässt der
Fußbereich als Zeile weg, statt „unbekannt“ zu schreiben — er wird kürzer, nie
falsch.

**Vier ehrliche Grenzen**, dieselben, die [`README.md`](README.md) und
[`EXIT-CODES.md`](EXIT-CODES.md) führen:

- **Genau 50 der 297 Regeln tragen einen amtlichen deutschen Meldungstext**
  (`message_de`) — die Katalogeinträge mit `de_source == "kosit"`, also die
  Regeln, deren KoSIT-`<sch:assert>`-Text selbst deutsch ist (die deutsch
  verfasste Familie `BR-DE-*`, `BR-DE-CVD-*`, `BR-TMP-*`, `BR-DEX`). Dieser
  amtliche Satz wird Wort für Wort übernommen; maschinell übersetzt wird nichts.
- **Ein Befund ohne amtlichen deutschen Satz behält seinen englischen
  Originalsatz — sichtbar mit `[en]` markiert.** Sein Absatz ist zusätzlich mit
  `lang="en"` ausgezeichnet, und eine Anmerkung im Dokument erklärt die
  Markierung. Den maßgeblichen englischen Wortlaut zu zeigen ist ehrlicher, als
  einen deutschen zu erfinden — ein unmarkierter englischer Satz mitten in
  einem deutschen Dokument wäre das eigentliche Problem.
- **Regeltitel und `Behebung`-Hinweise sind für alle 297 Regeln deutsch.** Die
  Rückfallebene oben betrifft ausschließlich den Meldungstext. Der Bericht
  vermerkt dabei **pro Regel**, woher das Deutsche stammt: bei 50 Regeln ist es
  amtlicher KoSIT-Wortlaut, bei 247 eine Übersetzung dieses Projekts aus
  unserer eigenen englischen Katalogzeile; alle 297 Korrekturhinweise sind
  projekteigen formuliert, die 50 KoSIT-Regeln eingeschlossen. Erst diese
  Kennzeichnung macht die Aussage belastbar — projekteigener Wortlaut wird nie
  als der der Norm ausgegeben.
- **Ein grüner Bericht ist keine Rechtskonformität.** Er heißt: keine
  implementierte fatale Regel hat ausgelöst. Er heißt nicht „rechtsverbindlich
  konforme XRechnung“ — der offizielle Validator des Empfängers bleibt der
  letzte Schritt vor dem Einreichen.

## 6. CI-Anbindung: kein Build mit kaputter Rechnung

Für ein Repository voller Rechnungen liegt ein fertiges Gate-Skript bei
(POSIX `sh`, keine Abhängigkeiten außer `python3`): es prüft rekursiv jede
`*.xml`-Datei, lässt den Build bei jeder fatalen Verletzung mit der Regel-ID
im Log fehlschlagen und schreibt pro Rechnung einen JUnit-Report. Im CI-Job
wird der Validator aus PyPI installiert —

```sh
python3 -m pip install verifyhash-einvoice
```

— oder, als **Offline-Alternative** für Runner ohne Zugriff auf einen
Paketindex (air-gapped) bzw. wenn Sie den Stand reproduzierbar pinnen wollen,
das Produktverzeichnis vendoren (z. B. nach `third_party/einvoice/`) und die
vendorte Kopie installieren:

```sh
python3 -m pip install ./third_party/einvoice        # vendored copy; zero deps
```

Dann das Gate über die eigenen Rechnungsdateien laufen lassen (das Gate-Skript
selbst kopieren Sie mit ins Repository; der Pfad unten zeigt auf die vendorte
Ablage):

```sh
sh third_party/einvoice/ci/validate-invoices.sh invoices/
```

Kopierfertige GitHub-Actions- und GitLab-CI-Definitionen (inklusive
SARIF-Annotationen direkt im Pull Request) stehen in
[`ci/README.md`](ci/README.md) — diese Seite dupliziert sie bewusst nicht.

## 7. Ein ganzes Verzeichnis in einem Lauf: `validate-batch`

Wenn nicht eine Rechnung, sondern ein Ordner geprüft werden soll, nimmt
`validate-batch` ein Verzeichnis oder ein Glob und schreibt einen
Sammelbericht. Die gängigste CI-Form ist JUnit, weil jeder Runner sie als
Testergebnis anzeigt:

```sh
einvoice validate-batch --format junit invoices/ > junit.xml
```

Der Exit-Code des Laufs aggregiert die Einzelergebnisse: hat **irgendeine**
Datei eine fatale Verletzung, ist er `1`; gab es ausschließlich Fehler ohne
fatale Verletzung (nicht wohlgeformtes XML, nicht lesbarer Container), ist er
`3`; bestehen alle Dateien — oder passt das Muster auf keine einzige Datei —,
ist er `0`. Die vollständige, gegen die echte CLI gemessene Tabelle mit allen
Codes steht in [`EXIT-CODES.md`](EXIT-CODES.md); diese Seite wiederholt sie
bewusst nicht.

Zwei ehrliche Grenzen:

- **`validate-batch` akzeptiert nur `json`, `junit` und `text`.** Die übrigen
  sechs Formate beschreiben *eine* Rechnung — ein SARIF-Lauf über ein
  Artefakt, ein Code-Quality-Array, eine HTML-Seite, ein Badge —, deshalb ist
  ein Verzeichnis unter diesen Formaten ein Bedienfehler (Exit-Code `2`),
  dessen Meldung das Kommando für die Einzeldatei nennt, statt eine
  Aggregatform zu erfinden.
- **`--baseline` wird auf `validate-batch` bewusst abgelehnt** (Exit-Code `2`,
  mit der Meldung, dass der Diff genau eine Rechnung gegen genau einen
  gespeicherten Report vergleicht und nur bei `validate` gilt). Ein Korpus
  wird deshalb Datei für Datei in einer CI-Schleife gegated, nicht in einem
  Batch-Lauf.

## Weiterführend (englisch)

- [`QUICKSTART.md`](QUICKSTART.md) — derselbe Ablauf ausführlicher, jedes
  Kommando von `test_quickstart.py` gegen die echte Engine ausgeführt.
- [`README.md`](README.md) — CLI-Vertrag, `--json`-Form, `--lang de`,
  Sicherheitsdetails zum Parsen nicht vertrauenswürdiger XML-Eingaben.
- [`COVERAGE.md`](COVERAGE.md) — das ehrliche Regelinventar: jede Regel, ihr
  Beweis, jede Ausnahme.
- [`examples/README.md`](examples/README.md) — die kaputte Rechnung von oben
  Schritt für Schritt reparieren.
- [`API.md`](API.md) — den Prüfer als Python-Bibliothek in die eigene
  Testsuite einbetten.
