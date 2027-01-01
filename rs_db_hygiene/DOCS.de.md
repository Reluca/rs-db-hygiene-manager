# DB Hygiene MariaDB Edition

[English](DOCS.md) · **Deutsch**

Aufbewahrungszeiten je Entität und je Event-Typ für die Recorder-Datenbank von Home Assistant (SQLite oder MariaDB).
Die App analysiert die Datenbank, lässt dich Regeln festlegen, zeigt in einer Prognose, was die Regeln löschen würden, und führt die Löschung aus.

Vollständige Dokumentation, Bildschirmfotos und Beispiel-Automationen: [README auf GitHub](https://github.com/Reluca/rs-db-hygiene-manager/blob/mariadb-hybrid-adapter/README.de.md).

Dies ist ein Fork mit MariaDB-Unterstützung für große Datenbanken; das Originalprojekt ist [Raketenschnecke/rs-db-hygiene-manager](https://github.com/Raketenschnecke/rs-db-hygiene-manager) (MIT).

## Bevor du anfängst

- Recorder mit **SQLite** oder **MariaDB** (MySQL und PostgreSQL werden nicht unterstützt). Siehe [MariaDB](#mariadb).
- Installiere auch die **Integration** „DB Hygiene MariaDB Edition“ (Einstellungen → Marketplace). Die App allein kann nur States löschen.
  Statistiken, Events und Löschläufe aus Automationen brauchen die Integration. Nach dem Start der App meldet sich die Integration
  unter Einstellungen → Geräte & Dienste; bestätige sie dort.
- Mach zuerst ein Backup. Gelöschte Zeilen lassen sich ohne Backup nicht zurückholen.

## Erste Schritte

1. App starten und über die Seitenleiste öffnen („DB Hygiene“).
2. Datenbank analysieren lassen. Dann die Reiter „Entitäten“, „Events“ und „Empfehlungen“ ansehen und Regeln anlegen.
3. Die Wirkung im Reiter „Prognose“ prüfen.
4. In der Konfiguration der App **Löschen freigegeben** einschalten und im Reiter „Löschen“ einen Löschlauf starten.

Ohne den Hauptschalter **Löschen freigegeben** löscht die App nie etwas.

## Konfiguration

| Option | Bedeutung |
|---|---|
| `db_pfad` | Pfad der Recorder-Datenbank. Wird nur lesend geöffnet; Vorgabe `/homeassistant/home-assistant_v2.db`. |
| `loeschen_freigegeben` | **Löschen freigegeben** (Hauptschalter). Nur wenn er an ist, kann ein Löschlauf starten. |
| `automatik_freigegeben` | **Automatik freigegeben.** Erlaubt Löschläufe aus Home Assistant (Knopf, Aktion `rs_db_hygiene.loeschlauf_starten`, Automationen). Braucht zusätzlich den Hauptschalter. |
| `vollpruefung` | **Vollprüfung der Datenbank** (Vorgabe: an). Aus: Löschläufe aus Home Assistant machen nur die Teilprüfung, nachts wird nicht geprüft. Siehe [Auf eine beschädigte Datenbank prüfen](#auf-eine-beschädigte-datenbank-prüfen). |
| `loeschen_max_zeilen` | Höchstzahl gelöschter States je Lauf; der Rest folgt im nächsten Lauf. |
| `loeschen_max_zeilen_b` | Eigene Grenze für 5-Minuten-Statistik, Langzeitstatistik und Events (über die Integration). |
| `loeschen_max_zeilen_attr` | Eigene Grenze für Attribut-Regeln. |
| `protokoll_tage` | Aufbewahrung des Löschprotokolls in Tagen; 0 = unbegrenzt. |
| `zuwachs_monate` | Aufbewahrung der täglichen Zuwachswerte in Monaten (1–240, Vorgabe 24). |
| `prognose_jahre` | Prognosezeitraum des Sensors „Prognose“ und des Statusberichts in Jahren (0,5–20, Vorgabe 1). |
| `bericht_*` | Optionale Schwellen des Statusberichts (Sprung der Schreibrate, Zuwachs gegenüber Prognose, Rangliste, tote Muster) und die Adresse für seine Links. |
| `regelcheck_kaum_volumen_mb` | Regelwerk-Check: Unterhalb dieses Volumens wird eine kürzere Regel nur grau angezeigt (Vorgabe 20 MB, 0 = aus). |
| `design` | Aussehen der Oberfläche: `rs-classic` (Vorgabe) oder `rs-aura`, ein ruhiges Soft-UI in Graustufen. Hell oder dunkel folgt dem System. Das Design rs-aura ist angelehnt an [Aura domu](https://github.com/krystianokris/aura-domu) von krystianokris (MIT-Lizenz). |

Jede Option ist auch im Konfigurationsreiter der App erklärt. Geänderte Optionen wirken erst nach einem Neustart der App; das gilt auch für das Ausschalten von „Löschen freigegeben“.

## MariaDB

Die App liest die Verbindung aus der Recorder-Konfiguration (`db_typ: auto`). Gelingt das nicht, zeigt sie eine Warnung; setze dann `db_typ` auf
`mariadb` und trage Host, Datenbank, Benutzer und Passwort ein. Für die Analyse genügt ein Benutzer mit reinen Leserechten (`db_analyse_benutzer`).

| Option | Bedeutung |
|---|---|
| `mariadb_timeout_s` | Zeitlimit je Analyse-Abfrage in Sekunden (120–3600, Vorgabe 120). Bei Fehler 1969 erhöhen. |
| `mariadb_batch_size` | Zeilen je Lösch-Paket des Recorders (100–10000, Vorgabe 1000). |

- Die Tageszahlen von `states`, `statistics` und `statistics_short_term` werden in Portionen zu 50 `metadata_id`s gelesen; der Fortschritt zeigt die Portion.
- Die Attribut-Analyse sucht den neuesten State jeder Entität über den Index und nutzt dasselbe Zeitlimit. Nach einem Datenbankfehler setzt sie
  beim nächsten Start ab dem letzten Checkpoint fort.
- Mit MariaDB gibt es keinen Repack: Die App führt nie `OPTIMIZE TABLE` aus. Die Wiederherstellung aus einer einzelnen Datenbankdatei geht nur mit SQLite-Dateien.
- Mit `db_typ: auto` weicht eine nicht lesbare Konfiguration nicht mehr auf eine ungenutzte SQLite-Datei aus; die App meldet stattdessen das Problem.
- Bekannte Grenzen bei sehr großen Datenbanken: Nur die Tageszahlen von `states` und den Statistiktabellen werden in Portionen gelesen, andere Abfragen
  (zum Beispiel Events) laufen an einem Stück. Lösch-Anweisungen der Integration haben ein festes Zeitlimit von 30 Sekunden, das `mariadb_timeout_s` nicht ändert.

### Was mit welcher Datenbank geht

| Funktion | SQLite | MariaDB |
|---|---|---|
| Analyse, Attribut-Analyse, Regeln, Regelwerk-Check, Löschläufe | ja | ja |
| Wiederherstellung aus anderer Entität, Backup, Datenbankdatei oder CSV-Datei in die laufende Datenbank | ja | ja |
| Backups von Home Assistant als Quelle | ja | nur Backups, die eine SQLite-Datenbank enthalten |
| Beschädigte Datenbankdatei als Quelle, Hinweis auf eine umbenannte Datenbank | ja | nur Datei als Quelle |
| Prüfung der Datenbankdatei auf Schäden | ja | nein (nur Verbindung, Schema und Rechte) |
| Repack | Home Assistant | nicht vorhanden |

## Große Löschläufe

Mit der Integration werden mehr als 250.000 States eines Pakets in Etappen gelöscht, die ältesten zuerst, mit einer kurzen Pause dazwischen. Die App löscht nie
über die im Plan gezeigte Grenze hinaus. Bewegt sich 10 Minuten lang nichts oder reißt die Verbindung ab, wartet die App bis zu 15 Minuten auf die Datenbank und
stößt den Rest erneut an; nach zwei Versuchen ohne jeden Fortschritt endet der Lauf mit einer Meldung, die die wahrscheinliche Ursache nennt. Abbrechen kannst du jederzeit.

Der Recorder selbst löscht bereits in kleinen Paketen, die Etappen senken den Speicherbedarf des Datenbankservers also nicht. Wird der Server wegen
Speichermangels beendet (unter Linux: OOM-Killer), gib ihm mehr Arbeitsspeicher oder einen kleineren `innodb_buffer_pool_size`. Ein Buffer Pool, der mehr als etwa
die Hälfte des Speichers eines kleinen Containers belegt, ist eine häufige Ursache.

## Geplante Analysen

| Option | Bedeutung |
|---|---|
| `analyse_nachts` | Analyse nach Zeitplan ausführen (Vorgabe: an). |
| `analyse_uhrzeit` | Uhrzeit als `HH:MM` (Vorgabe `23:55`). |
| `analyse_tage` | Wochentage (`mo`, `di`, `mi`, `do`, `fr`, `sa`, `so`); leer = täglich. |
| `attribut_analyse_nachts` | Attribut-Analyse nach Zeitplan ausführen (Vorgabe: an). Sie liest alle States und dauert bei großen Datenbanken lange. |
| `attribut_analyse_uhrzeit` | Eigene Uhrzeit der Attribut-Analyse. |
| `attribut_analyse_tage` | Eigene Wochentage der Attribut-Analyse; leer = täglich (wenn sie eine eigene Uhrzeit hat). |

- Ohne eigene Uhrzeit und eigene Wochentage startet die Attribut-Analyse wie bisher direkt nach der Analyse.
- Mit eigener Uhrzeit oder eigenen Wochentagen läuft sie unabhängig, auch wenn die Analyse abgeschaltet ist. Fehlt die eigene Uhrzeit, gilt `analyse_uhrzeit`.
- Die Attribut-Analyse braucht keine aktuelle Analyse.
- Ein geplanter Lauf, der in einen anderen Auftrag fällt (auch in einen Löschlauf), startet nach dessen Ende. Dieser Wartezustand geht bei einem Neustart der App verloren.
- Eine geplante Attribut-Analyse setzt eine unfertige fort, auch eine von dir gestoppte. Eine durch einen Neustart unterbrochene wird beim Start der App fortgesetzt.
- Der Knopf „Analyse starten“ führt nur die Analyse aus; die Attribut-Analyse hat einen eigenen Knopf.

## Inkrementelle Attribut-Analyse

| Option | Bedeutung |
|---|---|
| `attribut_analyse_art` | `vollstaendig` (Vorgabe) liest alle States, `inkrementell` nur die neuen. Gilt für geplante Läufe und Starts aus Home Assistant. |
| `attribut_analyse_voll_tage` | Bei `inkrementell`: wieder vollständig, wenn der letzte vollständige Lauf älter als so viele Tage ist (Vorgabe 30, 0 = nie). |

Der Knopf fragt jedes Mal. Ein inkrementeller Lauf baut auf dem letzten fertigen Lauf auf; ohne einen solchen, oder nachdem die Datenbank geändert oder ersetzt wurde, läuft er vollständig.
Er liest die neuen States und prüft dann den ältesten verbliebenen State jeder Entität, damit vom Recorder-Purge oder von dieser App gelöschte Daten herausfallen.
Bis zum nächsten vollständigen Lauf gilt: States, die auf anderem Weg mitten aus einem Zeitraum gelöscht wurden, werden noch mitgezählt, und der Tag der ersten Verwendung einer teilweise gelöschten Attributzeile bleibt stehen.
Die Zahlen sind dann zu hoch, nicht zu niedrig; ein Löschlauf zählt vor dem Löschen neu. Der erste inkrementelle Lauf legt in der eigenen Arbeitsdatei der App einen Index an, das braucht bei großen Datenbanken Zeit und Platz.
Die normale Analyse ist immer vollständig.

Während ein neuer vollständiger Lauf läuft, behält die App die Daten des letzten fertigen, sodass „Nur neue Daten“ auch nach einem Abbruch verfügbar bleibt.
Dafür braucht die Arbeitsdatei in dieser Zeit den doppelten Platz. Ist noch ein Lauf offen, bietet der Knopf „Fortsetzen“ oder „Neu beginnen“ an.

## Standardregel `HA:standard`

Bei einer Neuinstallation und nach „Auf Startregeln zurücksetzen“ übernimmt `HA:standard` die Aufbewahrung des Recorders (`purge_keep_days`). Lässt sie sich nicht
erkennen (Konfiguration nicht lesbar oder `auto_purge: false` ohne `purge_keep_days`), bleibt die Regel passiv. Vorhandene Regeln werden nie stillschweigend geändert.
Bewahrt die Regel Daten kürzer auf als der Recorder, zeigt die App einen Hinweis mit der betroffenen Menge und bietet an, sie anzugleichen (die Regeln werden vorher gesichert)
oder so zu lassen. Bis du eines von beidem getan hast, starten Läufe aus Home Assistant, die `HA:standard` enthalten, nicht.

### Einfache Ansicht und „Nächster Schritt“

Die App startet in der einfachen Ansicht: Übersicht, Vorschläge, Löschen und Hilfe. Die **Expertenansicht** (oben rechts) zeigt alle Reiter und technischen Einzelheiten.

- Die **Übersicht** führt durch sechs Schritte (Datenbank verbunden, Analyse fertig, Regeln geprüft, Backup vorhanden, Probelauf angesehen, Löschen freigegeben) mit genau einem Knopf für den nächsten. Die Checkliste führt nur: Sie sperrt nichts und gibt nichts frei. Die Backup-Bestätigung gilt sieben Tage; die Bestätigungen zu Regeln und Probelauf enden, wenn sich die Regeln ändern.
- **Vorlagen** (vorsichtig = 1 Jahr, Vorgabe; ausgewogen = 3 Monate; schlank = 1 Monat) setzen nur die Regel `HA:standard`; Stundenwerte bleiben erhalten und deine eigenen Regeln haben Vorrang. Eine Vorlage gilt erst nach Bestätigung, die aktuellen Regeln werden vorher gesichert. Achtung: Ist „Automatik freigegeben“ an, löscht der nächste Lauf aus Home Assistant nach den neuen Regeln.
- Vor dem Löschen sagt die App in einfachen Worten, was verschwindet und wie lange Home Assistant es heute aufbewahrt.
- Begriffe: Einzelwerte = States, 5-Minuten-Werte = Kurzzeitstatistik, Stundenwerte = Langzeitstatistik.

### Sehr große Datenbanken

**Ab etwa 100 Millionen States:** Plane lange Läufe und spürbare Last auf dem Datenbankserver ein. In einem Test mit rund 129 Millionen States auf MariaDB war die Attribut-Analyse nach mehr als drei Stunden nicht fertig. Während sie läuft, können Abfragen von Home Assistant (Verlauf, Logbuch) langsamer werden, ein Server mit wenig Speicher kann an seine Grenzen kommen, und einzelne Abfragen können ins Zeitlimit laufen und die Analyse stoppen. Die Analyse liest nur. Bevor du startest: Gib dem Datenbankserver genug Arbeitsspeicher, erhöhe `mariadb_timeout_s`, starte zu einer ruhigen Zeit und überlege, `attribut_analyse_nachts` abzuschalten, damit sich der Lauf nicht jede Nacht wiederholt.

## Automationen und Statusbericht

Beispiel-Automationen für den nächtlichen Löschlauf, den Repack und den wöchentlichen Statusbericht liegen im
[Ordner `docs/` auf GitHub](https://github.com/Reluca/rs-db-hygiene-manager/tree/mariadb-hybrid-adapter/docs).

## Langzeitdaten wiederherstellen und umziehen

Wähle Entitäten im Reiter „Entitäten“ und klick auf **Wiederherstellen …**. Die App ergänzt fehlende Stundenwerte (Langzeitstatistik) einer
vorhandenen Entität, entweder aus einem Backup von Home Assistant, aus einer einzelnen Datenbankdatei, aus einer CSV-Datei mit eigenen Daten oder aus einer anderen Entität der laufenden Datenbank, zum Beispiel nach
einem Sensortausch. Vorhandene Werte bleiben unverändert, außer du wählst in der Vorschau einer einzelnen Entität, sie zu ersetzen. Messwerte, Zähler (Energie, Gas, Wasser …), Winkel wie die Windrichtung und externe Statistiken werden unterstützt, Kurzzeit-States nicht.
Die Werte schreibt Home Assistant selbst; die App übergibt sie nur.

- Die Entität braucht noch keine Langzeitdaten: Bei einem Sensor mit Messwerten (`state_class: measurement`)
  legt Home Assistant die Statistik bei der Wiederherstellung an, auch wenn der Sensor gerade `unknown` meldet.
- **Andere Einheit:** Die App rechnet mit denselben Faktoren wie Home Assistant um, zum Beispiel von Wh nach kWh. Nicht umrechenbare Einheiten werden abgelehnt.
- **Winkel** brauchen eine Version der Integration DB Hygiene MariaDB Edition mit der Aktion `rs_db_hygiene.winkel_importieren`. Winkel und normale Mittelwerte lassen sich nicht mischen.
- **Gelöschte Entitäten und externe Statistiken:** Nach dem Lesen eines Backups oder einer Datenbankdatei listet „Ohne Entität in HA …“ alle Statistiken darin, zu denen es keine Entität gibt, zum Beispiel
  die von Tibber. Home Assistant legt die Langzeitdaten wieder an, aber nicht die Entität. Eine Regel für gelöschte Entitäten kann die Daten später wieder löschen.
- **Backups:** Die App listet alle Backups mit Datenbank, die Home Assistant kennt, lokal oder auf Netzwerkspeicher. Backups, die nur in der
  Cloud liegen, musst du zuerst herunterladen; leg die Datei in den Ordner `share` oder binde Netzwerkspeicher mit der Verwendung „Freigabe“ ein.
- **Datenbankdatei:** Leg `home-assistant_v2.db` in den Ordner `share`, dann steht sie neben den Backups. Die App liest sie nur und arbeitet auf einer
  Kopie, wenn genug Platz ist. Der Name darf Zusätze haben, etwa `home-assistant_v2.db.old`. Nicht nutzbare Dateien stehen mit Begründung in der Liste. Kopiere die Datei, während Home Assistant gestoppt ist. Liegt daneben eine Datei mit der Endung `-wal`, kopiere sie immer mit; sie enthält die letzten Änderungen.
- **CSV-Datei mit eigenen Daten:** Leg eine CSV-Datei in den Ordner `share`, um Langzeitdaten aus beliebiger Quelle zu importieren, auch aus der Zeit vor deiner Home-Assistant-Installation. Es gibt
  ein festes Format mit den Spaltennamen der Langzeitstatistik: `statistic_id`, `unit`, `start`, dann `mean`, `min`, `max`, `mean_weight` für Messwerte und Winkel oder
  `state`, `sum`, `delta`, `last_reset` für Zähler. `start` ist immer der Beginn der Stunde: 14:00 steht für 14:00 bis 15:00, ein Zählerstand ist der am Ende dieser Stunde. Die App bietet eine Vorlage zum
  Herunterladen an, ihre Hilfe erklärt jede Spalte. Ist eine Zeile falsch, wird nichts aus der Datei importiert, und die Fehler werden mit Zeilennummern aufgeführt.
- **Datenbank neu begonnen:** Bei manchen Schäden benennt Home Assistant die Datenbank selbst um (`home-assistant_v2.db.corrupt.<Zeit>`) und beginnt mit einer leeren.
  Die App zeigt einen Hinweis und listet die alte Datei als Importquelle. Ist auch deren Langzeitteil beschädigt, liest die App heraus, was noch lesbar ist. War schon ein Schaden gemeldet, prüft sie die neue Datenbank sofort und hebt die Sperre auf, wenn diese in Ordnung ist.
- **Speicherplatz:** Die App legt eine Kopie der Datenbank in ihren Datenordner. Dafür braucht es so viel freien Platz, wie die Datenbank groß ist, plus 1 GB; in einem
  Backup ist die Datenbank größer als die gepackte Datei. Reicht der Platz deutlich nicht, sagt die Auswahl das. Läuft Home Assistant in einer VM, ist es am einfachsten, deren Festplatte zu vergrößern.
  Andernfalls wird eine einzelne Datenbankdatei
  ohne Kopie direkt aus ihrem Ordner gelesen; das kann je nach Netzwerk viel länger dauern, also lass die Datei dort, bis du fertig bist. Mit einer `-wal`-Datei daneben geht das nicht.
  Ist ein Backup zu groß zum Entpacken: Lade das Backup in Home Assistant herunter und entpacke es auf deinem PC. Die Datei home-assistant_v2.db liegt in homeassistant.tar.gz im Ordner data. Leg sie auf Netzwerkspeicher, der mit der Verwendung „Freigabe“ an Home Assistant angebunden ist. Wähle sie dann in der Wiederherstellung als Datenbankdatei; die App liest sie direkt von dort. Die Kopie der App wird 2 Stunden nach der
  letzten Nutzung, beim Neustart der App oder beim Lesen eines anderen Backups gelöscht und ist von Backups von Home Assistant ausgenommen. Der Verschlüsselungsschlüssel wird weder gespeichert noch protokolliert; nur der offene
  Browser-Tab merkt ihn sich, bis du „Fertig“ wählst oder die Seite neu lädst.
- „Daten von“ bietet nur passende Entitäten an: dieselbe Art von Daten und dieselbe oder eine umrechenbare Einheit.
- **Vorschau:** Mausrad oder „+“ und „−“ zoomen in das Diagramm. Das ändert nur die Ansicht, nicht den Zeitraum der Wiederherstellung.
- **Fehlerhafte Werte ersetzen:** Zeitraum in der Vorschau wählen und „Vorhandene Werte in diesem Zeitraum ersetzen“ einschalten. Die App sichert die alten Werte
  vorher; „Rückgängig …“ schreibt sie zurück: in der Meldung nach der Wiederherstellung oder später unter „Frühere Wiederherstellungen und Rückgängig“ (die letzten 20).
- Stoppt die App während einer Wiederherstellung, bleiben die schon ergänzten Stunden. Wiederhole sie einfach; nur die fehlenden Stunden werden ergänzt.
- Ergänzte Stunden lassen sich nicht rückgängig machen. Mach zuerst ein Backup.

### Was sich wiederherstellen lässt und was nicht

| Daten | Wiederherstellbar? |
|---|---|
| Stundenwerte von Messwerten (Mittel, Minimum, Maximum) | ja |
| Zähler: Energie, Gas, Wasser | ja, sobald der Zähler etwa fünf Minuten in Home Assistant läuft |
| Winkel wie die Windrichtung | ja, mit der Integration ab 1.3.0 |
| Gelöschte Entitäten, externe Statistiken | ja, die Langzeitdaten, aber nicht die Entität selbst |
| Deaktivierte Entität ohne Langzeitdaten | erst nach dem Aktivieren |
| Kurzzeitdaten: einzelne States, Attribute, Events, 5-Minuten-Werte | nein |
| Stunden auf zerstörten Seiten einer beschädigten Datenbank | nein, die App liest nur heraus, was noch lesbar ist |

Mögliche Quellen: ein Backup von Home Assistant, eine einzelne Datenbankdatei (ab Home Assistant 2023.3), eine beschädigte Datenbankdatei, eine CSV-Datei oder eine andere Entität der laufenden Datenbank.
Solange die laufende Datenbank selbst beschädigt ist, sind alle Wiederherstellungen gesperrt. Ob lesbare Werte richtig sind, kann die App nicht erkennen, prüfe also die Vorschau.

## Auf eine beschädigte Datenbank prüfen

**Nur SQLite.** Mit MariaDB gibt es keine Datenbankdatei zu prüfen: Vor einem Löschlauf oder einer Wiederherstellung prüft die App Verbindung,
Recorder-Schema und `SELECT`-Rechte, und die Option `vollpruefung` wirkt nicht. Schäden innerhalb von MariaDB sind Sache des Datenbankservers
(zum Beispiel `CHECK TABLE` oder `mariadb-check`).

Mit SQLite prüfen jeder Löschlauf und jede Wiederherstellung die Datenbankdatei von Home Assistant zuerst auf Schäden (nur lesend) und machen nur weiter, wenn die Prüfung gut ist.

| Wann | Prüfung |
|---|---|
| Löschlauf aus Home Assistant (Automation, Aktion, Knopf) | voll (`PRAGMA integrity_check`, findet auch Schäden, die nur einen Index betreffen) |
| Löschlauf oder Wiederherstellung aus der App | teilweise (`PRAGMA quick_check`) |
| Nachts nach der Analyse, wenn in den letzten 24 Stunden kein Löschlauf voll geprüft hat | voll |
| Nach einem Schaden: Knopf „Datenbank erneut prüfen“ im roten Banner | voll |

Findet die App einen Schaden, stoppt sie Löschläufe und Wiederherstellungen, zeigt ein rotes Banner und mit der Integration eine Meldung unter Einstellungen → System → Reparaturen.
Kopiere am besten zuerst die beschädigte Datenbank (`home-assistant_v2.db`) an einen anderen Ort. Spiele dann ein Backup von vor dem Schaden ein und klick im Banner auf „Datenbank erneut prüfen“. Nur eine gute Vollprüfung hebt die Sperre auf; danach
startet die App eine neue Analyse. Klickst du nicht, prüft die App nachts selbst. Die Beispiel-Automation „Repack“ lässt
den Repack aus, solange die Datenbank beschädigt ist oder die App nicht antwortet; nutzt du sie schon, ergänze die neue Bedingung. Eine aus einem Backup gezogene Datenbank wird direkt nach dem Lesen geprüft.
Die Prüfung gilt nur der Datei, nicht der Richtigkeit der Werte, und die App repariert nichts.

**Vollprüfung abschalten:** Bei großen Datenbanken oder schwacher Hardware (z. B. Raspberry Pi mit SD-Karte) kann die Vollprüfung lange dauern und
das System stark belasten. Die Option `vollpruefung` schaltet sie ab. Löschläufe aus Home Assistant machen dann nur die Teilprüfung, und
nachts wird nicht geprüft. Manche Schäden an einem Index bleiben unentdeckt, und die App löscht trotzdem; dieses Risiko nimmst du bewusst in Kauf. Die Teilprüfung
lässt sich nicht abschalten. Der Knopf „Datenbank erneut prüfen“ im Schadensbanner macht trotzdem eine Vollprüfung, und nur er hebt dann eine Sperre auf.

## Sicherheit

- Die Weboberfläche ist nur über Home Assistant (Ingress) erreichbar.
- Der Konfigurationsordner von Home Assistant ist nur lesend eingebunden; die App löscht nur über den Recorder von Home Assistant.
- Die App hat die Supervisor-Rolle `backup`, um deine Backups zu listen und zu lesen. Diese Rolle würde auch Löschen und Einspielen erlauben; Home Assistant
  bietet keine reine Leserolle. Die App nutzt nur die Liste (und lässt sie aktualisieren), die Details und das Herunterladen, und ein automatischer Test sichert das ab.
- `/share` ist nur lesend eingebunden, allein für die Wiederherstellung. Die App öffnet dort `.tar`-, SQLite- und CSV-Dateien, um
  Backups, Datenbanken des Recorders und deine eigenen Daten zu finden.

## Entfernen

**Bevor du die App entfernst, prüfe `recorder:` in `configuration.yaml`.** Das Entfernen der App ändert diese Datei nicht:

- Entfernst du `purge_keep_days` und `auto_purge: false`, gilt nach dem nächsten Neustart die Vorgabe von Home Assistant: Jede Nacht um 04:12 Uhr werden
  alle States, 5-Minuten-Statistiken und Events, die älter als **10 Tage** sind, endgültig gelöscht, auch alles, was deine Regeln länger behalten haben.
- Lässt du beide Zeilen stehen, wird nichts mehr gelöscht und die Datenbank wächst weiter.
- Soll Home Assistant aufräumen, aber mehr als 10 Tage behalten, setze zuerst deinen eigenen Wert, zum Beispiel `purge_keep_days: 90` mit `auto_purge: true`
  und `auto_repack: true`.

Die Langzeitstatistik ist nicht betroffen; Home Assistant löscht sie nie von selbst.

Stoppe und deinstalliere die App unter Einstellungen → Apps. Home Assistant entfernt dabei auch den Datenordner der App mit deinen Regeln,
exportiere sie also vorher, wenn du sie behalten willst. Die Integration entfernst du unter Einstellungen → Geräte & Dienste.

## Unterstützung

Probleme mit dieser Edition bitte im [Issue-Tracker dieses Repositorys](https://github.com/Reluca/rs-db-hygiene-manager/issues) melden. Das Originalprojekt nimmt Fehlerberichte nur für seine eigenen Versionen an.
