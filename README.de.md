# DB Hygiene MariaDB Edition

[English](README.md) · **Deutsch**

Hält die Datenbank von Home Assistant schlank und gesund: eigene Aufbewahrungszeiten je Entität, Wiederherstellung von Langzeitdaten und Prüfung auf Schäden.

> **DB Hygiene MariaDB Edition** ist eine eigenständige Edition mit MariaDB-Unterstützung für große Datenbanken und eigenen Versionsnummern ab 1.0.0. Sie baut auf dem [RS DB Hygiene Manager](https://github.com/Raketenschnecke/rs-db-hygiene-manager) von Andreas Felsch (MIT) und auf der MariaDB-Arbeit von [seebaer1976](https://github.com/seebaer1976/rs-db-hygiene-manager) auf. Probleme bitte [hier](https://github.com/Reluca/rs-db-hygiene-manager/issues) melden, nicht beim Originalprojekt.
>
> Sie nutzt dieselben technischen IDs (`rs_db_hygiene`) wie das Original, Regeln, Einstellungen und Entitäts-IDs bleiben also erhalten. **Original und Edition lassen sich nicht nebeneinander installieren.** Versionsnummern 0.x in dieser Dokumentation meinen das Originalprojekt.

<a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/00-data-retention.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/00-data-retention.png" alt="Vergleich: Home Assistant allein löscht die Details aller Entitäten nach 10 Tagen und behält die Langzeitstatistik für immer; mit DB Hygiene MariaDB Edition kann jede Entität eigene Aufbewahrungszeiten haben" width="100%"></a>

*So funktioniert die Aufbewahrung: Home Assistant im Vergleich mit DB Hygiene MariaDB Edition (Bild auf Englisch, wie alle Bildschirmfotos)*

## So arbeiten App und Integration zusammen

DB Hygiene MariaDB Edition besteht aus zwei Teilen: der App und der Integration.

**Die App macht die eigentliche Arbeit.** Sie analysiert die Datenbank, verwaltet deine Regeln, zeigt vorab, was gelöscht würde, und steuert den Löschlauf. Sie stellt außerdem Langzeitdaten wieder her und prüft die Datenbank auf Schäden. Alles bedienst du in ihrer Weboberfläche.

**Ein Werkzeug für den Maschinenraum.** Einmal eingerichtet, arbeitet die App still im Hintergrund, am besten nur von deinen Automationen gesteuert. Deshalb liegen alle Auswertungen und Diagramme in der App, nicht auf deinen Dashboards.

**Die Integration verbindet App und Home Assistant** in beide Richtungen:

- **Von der App zu Home Assistant:** Die App liest die Datenbank nur und schreibt nie hinein. Beim Löschlauf gibt sie die Aufträge an die Integration, und Home Assistant löscht die Daten.
- **Von Home Assistant zur App:** Über die Integration steuerst du die App aus Home Assistant, zum Beispiel mit einer Automation, die jede Nacht den Löschlauf startet. Ihre Sensoren melden Status und Ergebnis.

**Installiere beide Teile.** Ohne Integration kann die App nur States löschen, keine 5-Minuten-Statistik, Langzeitstatistik oder Events, und Automationen können sie nicht steuern. Ohne App hat die Integration nichts zu tun.

Sie werden an verschiedenen Stellen installiert: die App über den App Store, die Integration über den Marketplace. Siehe [Installation](#installation).

## Auf einen Blick

**Voraussetzungen:** Home Assistant OS oder Supervised ab 2026.10 (die App braucht den Supervisor, Home Assistant Container und Core können sie nicht ausführen), Recorder mit SQLite oder MariaDB, 64-Bit-System (`amd64` oder `aarch64`, zum Beispiel Raspberry Pi 4/5 mit 64-Bit-Home-Assistant-OS, Home Assistant Green/Yellow oder ein Apple-Silicon-Mac mit Home Assistant OS in einer VM). Zu kleinen Geräten siehe [Hardware](#hardware).

**Sprachen:** App, Statusbericht und Integration gibt es auf Deutsch und Englisch. Die App folgt der Sprache deines Benutzerprofils in Home Assistant, der Statusbericht der Systemsprache (oder dem Feld `sprache`).

**Design:** Zwei Designs, `rs-classic` (Vorgabe) und `rs-aura`, jeweils hell und dunkel. Siehe [Designs](#designs).

**Qualität:** Die Integration erfüllt die Anforderungen der Stufe **Bronze** der [Integration Quality Scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/) von Home Assistant. Das ist unsere eigene Einschätzung anhand der veröffentlichten Kriterien, keine offizielle Bewertung; der Stand jeder Regel steht in [`quality_scale.yaml`](custom_components/rs_db_hygiene/quality_scale.yaml).

## Wie es innen funktioniert

**Interaktive Modulkarte (des Originalprojekts):** [Deutsch](https://raketenschnecke.github.io/rs-db-hygiene-manager/module-map.de.html) · [English](https://raketenschnecke.github.io/rs-db-hygiene-manager/module-map.html)

Sie zeigt, welches Modul welches nutzt, wo App, Integration und Home Assistant sich treffen, und die wichtigsten Abläufe Schritt für Schritt.

## Bildschirmfotos

Ein Klick öffnet das Bild in voller Größe. Alle Standbilder zeigen Version 1.3.0 mit erzeugten Testdaten, in englischer Sprache. Diese Bilder zeigen das Design `rs-classic`; dieselben Ansichten im neuen Design stehen unter [Designs](#designs).

<table>
  <tr>
    <td width="50%" align="center"><a href="docs/screenshots/01-cockpit.png"><img src="docs/screenshots/01-cockpit.png" alt="Cockpit"></a><br><sub>Cockpit: aktueller Bestand, jetzt löschbar und Prognose je Tabelle; Datenmenge nach Integration, Gerät und Entität</sub></td>
    <td width="50%" align="center"><a href="docs/screenshots/02-recommendations.png"><img src="docs/screenshots/02-recommendations.png" alt="Empfehlungen"></a><br><sub>Empfehlungen: „Wer schreibt am meisten?“ und vorgeschlagene Regeln</sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><a href="docs/screenshots/03-events.png"><img src="docs/screenshots/03-events.png" alt="Reiter Events"></a><br><sub>Events: Aufbewahrung, Zuwachs und Bestand je Event-Typ</sub></td>
    <td width="50%" align="center"><a href="docs/screenshots/04-rules-check.png"><img src="docs/screenshots/04-rules-check.png" alt="Reiter Regeln mit Regelwerk-Check"></a><br><sub>Regeln mit Regelwerk-Check, Aufbewahrungszeiten, Treffern und Empfehlungen</sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><a href="docs/screenshots/05-forecast-per-rule.png"><img src="docs/screenshots/05-forecast-per-rule.png" alt="Prognose je Regel"></a><br><sub>Prognose je Regel: Wirkung, Ersparnis und Bestand</sub></td>
    <td width="50%" align="center"><a href="docs/screenshots/06-growth-forecast-active.png"><img src="docs/screenshots/06-growth-forecast-active.png" alt="Wachstumsprognose"></a><br><sub>Wachstumsprognose der Datenbank mit und ohne Regeln</sub></td>
  </tr>
</table>

## Designs

**`rs-aura`** ist ein ruhiges Soft-UI in Graustufen mit einer Akzentfarbe, angelehnt an [Aura domu](https://github.com/krystianokris/aura-domu) (MIT). Das bisherige Aussehen heißt `rs-classic` und bleibt die Vorgabe.

Zum Umschalten öffne Einstellungen → Apps → DB Hygiene MariaDB Edition → Konfiguration, setze die Option `design` auf `rs-aura` und starte die App neu. Hell oder dunkel folgt in beiden Designs der Einstellung deines Geräts.

<table>
  <tr>
    <td width="50%" align="center"><a href="docs/screenshots/rs-aura-light/01-cockpit.png"><img src="docs/screenshots/rs-aura-light/01-cockpit.png" alt="Cockpit in rs-aura, hell"></a><br><sub>rs-aura hell</sub></td>
    <td width="50%" align="center"><a href="docs/screenshots/rs-aura-dark/01-cockpit.png"><img src="docs/screenshots/rs-aura-dark/01-cockpit.png" alt="Cockpit in rs-aura, dunkel"></a><br><sub>rs-aura dunkel</sub></td>
  </tr>
</table>

<details>
<summary>Weitere Ansichten in rs-aura, hell und dunkel</summary>

<table>
  <tr>
    <td width="50%" align="center"><a href="docs/screenshots/rs-aura-light/02-recommendations.png"><img src="docs/screenshots/rs-aura-light/02-recommendations.png" alt="Empfehlungen in rs-aura, hell"></a><br><sub>Empfehlungen, hell</sub></td>
    <td width="50%" align="center"><a href="docs/screenshots/rs-aura-dark/02-recommendations.png"><img src="docs/screenshots/rs-aura-dark/02-recommendations.png" alt="Empfehlungen in rs-aura, dunkel"></a><br><sub>Empfehlungen, dunkel</sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><a href="docs/screenshots/rs-aura-light/03-events.png"><img src="docs/screenshots/rs-aura-light/03-events.png" alt="Events in rs-aura, hell"></a><br><sub>Events, hell</sub></td>
    <td width="50%" align="center"><a href="docs/screenshots/rs-aura-dark/03-events.png"><img src="docs/screenshots/rs-aura-dark/03-events.png" alt="Events in rs-aura, dunkel"></a><br><sub>Events, dunkel</sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><a href="docs/screenshots/rs-aura-light/04-rules-check.png"><img src="docs/screenshots/rs-aura-light/04-rules-check.png" alt="Regeln mit Regelwerk-Check in rs-aura, hell"></a><br><sub>Regeln mit Regelwerk-Check, hell</sub></td>
    <td width="50%" align="center"><a href="docs/screenshots/rs-aura-dark/04-rules-check.png"><img src="docs/screenshots/rs-aura-dark/04-rules-check.png" alt="Regeln mit Regelwerk-Check in rs-aura, dunkel"></a><br><sub>Regeln mit Regelwerk-Check, dunkel</sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><a href="docs/screenshots/rs-aura-light/05-forecast-per-rule.png"><img src="docs/screenshots/rs-aura-light/05-forecast-per-rule.png" alt="Prognose je Regel in rs-aura, hell"></a><br><sub>Prognose je Regel, hell</sub></td>
    <td width="50%" align="center"><a href="docs/screenshots/rs-aura-dark/05-forecast-per-rule.png"><img src="docs/screenshots/rs-aura-dark/05-forecast-per-rule.png" alt="Prognose je Regel in rs-aura, dunkel"></a><br><sub>Prognose je Regel, dunkel</sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><a href="docs/screenshots/rs-aura-light/06-growth-forecast-active.png"><img src="docs/screenshots/rs-aura-light/06-growth-forecast-active.png" alt="Wachstumsprognose in rs-aura, hell"></a><br><sub>Wachstumsprognose, hell</sub></td>
    <td width="50%" align="center"><a href="docs/screenshots/rs-aura-dark/06-growth-forecast-active.png"><img src="docs/screenshots/rs-aura-dark/06-growth-forecast-active.png" alt="Wachstumsprognose in rs-aura, dunkel"></a><br><sub>Wachstumsprognose, dunkel</sub></td>
  </tr>
</table>

</details>

**Einfache Ansicht** mit dem nächsten Schritt und die Rückfrage vor einer Attribut-Analyse:

<a href="docs/screenshots/09-simple-view.png"><img src="docs/screenshots/09-simple-view.png" alt="Einfache Ansicht mit nächstem Schritt und drei Aufbewahrungsvorlagen" width="100%"></a>

<a href="docs/screenshots/08-analysis-dialog.png"><img src="docs/screenshots/08-analysis-dialog.png" alt="Dialog der Attribut-Analyse: vollständig oder nur neue Daten" width="100%"></a>

Alle Bilder: [`rs-aura-light`](docs/screenshots/rs-aura-light), [`rs-aura-dark`](docs/screenshots/rs-aura-dark).

## Installation

Die beiden Teile werden an verschiedenen Stellen installiert. Zuerst die App, dann die Integration.

| Teil | Installation über | Zweck |
|---|---|---|
| **App** „DB Hygiene MariaDB Edition“ | **App Store** von Home Assistant (Repository-Adresse unten hinzufügen), **nicht** über den Marketplace | Weboberfläche, Analyse, Regeln, Löschlauf |
| **Integration** „DB Hygiene MariaDB Edition“ | **Marketplace** (früher HACS) | Gerät mit Sensoren, Knöpfen und Aktionen für Automationen |

1. **App (über den App Store, nicht den Marketplace):** Einstellungen → Apps → App Store → ⋮ → Repositories → `https://github.com/Reluca/rs-db-hygiene-manager#mariadb-hybrid-adapter` hinzufügen. Dann die App „DB Hygiene MariaDB Edition“ installieren und starten.

   Oder mit diesem Knopf:

   [![App-Repository zu Home Assistant hinzufügen](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FReluca%2Frs-db-hygiene-manager%23mariadb-hybrid-adapter)

2. **Integration (über den Marketplace):** Einstellungen → Marketplace → ⋮ → Benutzerdefinierte Repositories, `https://github.com/Reluca/rs-db-hygiene-manager` mit Typ „Integration“ hinzufügen und „DB Hygiene MariaDB Edition“ herunterladen. Wähle nicht den Suchtreffer „RS DB Hygiene Manager“: Das ist das Originalprojekt. Der Marketplace installiert nur die Integration, nicht die App. Nach dem Herunterladen Home Assistant neu starten. Sobald die App läuft, meldet sie sich per Discovery; bestätige die Integration unter Einstellungen → Geräte & Dienste. Unter Home Assistant 2026.10 (vor dem Marketplace) geht dasselbe über HACS.

   Oder mit diesem Knopf:

   [![Repository im Marketplace öffnen](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Reluca&repository=rs-db-hygiene-manager&category=integration)

## Schnellstart

**Von Hand:**
Datenbank analysieren lassen → Ergebnisse in den Reitern „Entitäten“ und „Events“ ansehen und Löschregeln ableiten (oder Vorschläge aus dem Reiter „Empfehlungen“ übernehmen) → die erwartete Wirkung im Reiter „Prognose“ (Unterreiter „Tabelle“) prüfen → im Reiter „Löschen“ den Löschlauf starten → fertig.

**Automatisch:**
In HA eine Automation anlegen, die über die Integration DB Hygiene MariaDB Edition einen Löschlauf startet (Aktion `rs_db_hygiene.loeschlauf_starten`) → fertig.

Gelöscht wird nur, wenn „Löschen freigegeben“ (Hauptschalter) in der App-Konfiguration eingeschaltet ist; für die Steuerung durch eine Automation muss zusätzlich „Automatik freigegeben“ an sein.

## Einrichtung der Recorder-Datenbank (SQLite und MariaDB)

Öffne **Einstellungen → Apps → DB Hygiene MariaDB Edition → Konfiguration**. Die Option `db_typ` steht auf `auto`: Die App liest `recorder.db_url` aus `/homeassistant/configuration.yaml` (auch aus Packages) und versteht `!include` und `!secret`. Wird MariaDB erkannt, zeigt die App das erkannte Ziel ohne Geheimnisse als Vorschlag; alle Werte lassen sich in der App-Konfiguration überschreiben. Include-Verzeichnisse werden wie von Home Assistant gelesen. Lässt sich die Konfiguration nicht lesen, ein Secret nicht auflösen oder widersprechen sich mehrere Recorder-Adressen, warnt die App und bittet um manuelle Eingabe; die Standard-SQLite-Datei nutzt sie nur, wenn der Recorder in den letzten 24 Stunden hineingeschrieben hat.

Mit `sqlite` oder `mariadb` in `db_typ` überschreibst du die Erkennung. Nicht leere Werte in `db_host`, `db_port`, `db_name`, `db_benutzer`, `db_passwort`, `db_socket`, `db_tls` und `db_tls_ca` haben Vorrang; `db_port` ist 3306. Mit `db_analyse_benutzer` und `db_analyse_passwort` nutzt du ein eigenes Analyse-Konto. Leere Felder übernehmen die erkannte Recorder-Einstellung. `db_pfad` bleibt der Pfad zur SQLite-Datei.

Vor jedem echten Löschlauf prüft die App Verbindung, Recorder-Schema und die nötigen `SELECT`-Rechte; eine fehlgeschlagene Prüfung verhindert das Löschen. Analyse und Probelauf lesen nur. Die MariaDB-Verbindung ist schreibgeschützt; alle Löschungen laufen über die Warteschlange des Recorders, nicht über eigenes SQL der App. Vor dem Löschen prüft die Integration, dass Datenbank, Server-ID, Host und Port zur analysierten Datenbank passen.

**Große MariaDB-Datenbanken:** Bricht die Analyse mit MariaDB-Fehler 1969 ab, erhöhe `mariadb_timeout_s` (120–3600 Sekunden, Vorgabe 120). Die Tageszahlen von `states`, `statistics` und `statistics_short_term` werden in Portionen zu 50 `metadata_id`s gelesen.

**Sehr große Datenbanken (ab 100 Millionen States):** Plane lange Läufe und spürbare Last auf dem Datenbankserver ein. In einem Test mit rund 129 Millionen States auf MariaDB war die Attribut-Analyse nach mehr als drei Stunden nicht fertig. Gib dem Datenbankserver genug Arbeitsspeicher, erhöhe `mariadb_timeout_s`, starte zu einer ruhigen Zeit und überlege, `attribut_analyse_nachts` abzuschalten.

**Einfache Ansicht:** Die App startet mit einer kurzen Checkliste („dein nächster Schritt“), drei Aufbewahrungsvorlagen und Warnungen in einfacher Sprache, bevor etwas gelöscht wird. Alle anderen Reiter sind einen Klick entfernt („Expertenansicht“). Ohne deine Bestätigung wird nichts gelöscht oder freigegeben.

**Geplante Analysen:** Analyse und Attribut-Analyse lassen sich getrennt ein- und ausschalten und nach Wochentag und Uhrzeit planen (`analyse_*`, `attribut_analyse_*`).

**Inkrementelle Attribut-Analyse:** Statt alle States neu zu lesen, kann die Attribut-Analyse nur die seit dem letzten Lauf hinzugekommenen lesen (`attribut_analyse_art` oder Auswahl beim Start).

**Sichere Standardregel:** `HA:standard` folgt bei Neuinstallationen der Aufbewahrung des Recorders. Auf einen kürzeren Wert wird hingewiesen, er muss bestätigt werden, bevor automatische Läufe damit löschen.

**Große Löschungen:** Sie laufen in Etappen, werden nach Stillstand oder Verbindungsabriss erneut angestoßen und nennen die wahrscheinliche Ursache.

**MariaDB-Rechte:** Das Analyse-Konto braucht nur `SELECT` auf der Recorder-Datenbank (einschließlich der Sicht in `information_schema`). `INSERT`, `UPDATE`, `DELETE`, `CREATE`, `ALTER`, `DROP`, `LOCK TABLES` und `PROCESS` braucht es nicht. Geschrieben wird weiterhin mit dem Konto, das der Recorder selbst nutzt. Am sichersten ist ein eigener Benutzer mit reinen Leserechten in `db_analyse_benutzer` / `db_analyse_passwort`.

Tabellen- und Indexgrößen, die InnoDB-Freiraum-Schätzung und die exakten Zeilenzahlen der Analyse werden getrennt angezeigt; `information_schema.TABLES.TABLE_ROWS` und `DATA_FREE` sind Schätzwerte, keine genaue Messung der Fragmentierung. Lösch-Pakete umfassen 1.000 Zeilen (`mariadb_batch_size`, 100–10.000). Die Warteschlange des Recorders arbeitet sie nacheinander ab, mit kurzem Sperr-Zeitlimit und begrenzten Wiederholungen bei Deadlocks.

**Wartung hängt von der Datenbank ab:** Den Repack (`VACUUM`) gibt es nur mit SQLite. Die App führt kein `OPTIMIZE TABLE` aus. Der angezeigte InnoDB-Freiraum dient nur der Information. Ein Tabellenneuaufbau kann lange sperren und braucht viel Platz; wenn du ihn selbst startest, prüfe vorher Backup und Plattenplatz und plane eine Auszeit ein. Halte die Wartung von MariaDB getrennt von Repack-Automationen für SQLite.

### Lange Attribut-Analyse: Fortschritt und Fortsetzen

Die Attribut-Analyse liest in Seiten zu 2.000 States; bei MariaDB gilt das Zeitlimit `mariadb_timeout_s`. Die Anzeige nennt Phase, verarbeitete Seiten und Zeilen, Dauer, letzten Checkpoint und die Zahl der Fortsetzungen und läuft nach einem Neuladen weiter. Jede Seite wird zusammen mit ihrer Position gespeichert.

Checkpoint und Zwischenergebnisse liegen in `/data/attribute.db.resume.db`. Sie enthalten Zählwerte, numerische Recorder-Kennungen, Positionen und einen Einweg-Fingerabdruck des Datenbankziels, aber keine Zugangsdaten, Rohwerte oder SQL-Fehlertexte. Bei geändertem Datenbankziel wird der alte Checkpoint nicht fortgesetzt.

Nach jeweils drei Minuten pausiert die App kurz und macht automatisch weiter. Nach einem App-Neustart wird ein unterbrochener Lauf ab der letzten gespeicherten Seite fortgesetzt. Ein von dir gestoppter Lauf bleibt erhalten, startet aber nicht von selbst; beim nächsten Start bietet der Dialog „Fortsetzen“ oder „Neu beginnen“. Fehler werden gemeldet und nicht automatisch wiederholt.

## Empfohlene Einrichtung

Die Idee: Home Assistant behält standardmäßig alles lange, und die App kürzt gezielt, was du nicht so lange brauchst. Das sind drei Schritte (der dritte nur mit SQLite).

### 1. Recorder in `configuration.yaml`

```yaml
recorder:
  purge_keep_days: 3650   # Beispiel und Empfehlung: 10 Jahre als Obergrenze für alles ohne eigene Regel (bis 7300 möglich)
  auto_purge: false       # HAs nächtliches Aufräumen aus – gelöscht wird nur nach deinen Regeln
  auto_repack: false      # HAs monatlicher Repack aus – das übernimmt die Automation „Repack“
```

- **`purge_keep_days`** ist die längste Aufbewahrung. Alles ohne eigene Regel („global“) bleibt so lange in der Datenbank. Regeln können nur verkürzen; eine längere Regel wird auf diesen Wert begrenzt.
- **`auto_purge: false`** schaltet HAs eigenes Aufräumen um 04:12 Uhr ab.
- **`auto_repack: false`** schaltet HAs Repack am 2. Sonntag im Monat ab.
- Wichtig: `auto_repack` erst abschalten, wenn die Automation „Repack“ eingerichtet ist, sonst wird die Datei nach Löschläufen nie kleiner. Nach der Änderung die Konfiguration prüfen und HA neu starten.

Mit MariaDB entfällt der Repack, dort genügt `auto_purge: false`.

**Entitäts-IDs:** Jede Entität der Integration hat eine feste ID `<domain>.rs_db_hygiene_<schlüssel>`, unabhängig von Systemsprache und Gerätename, zum Beispiel `sensor.rs_db_hygiene_status`, `sensor.rs_db_hygiene_geplante_zeilen`, `sensor.rs_db_hygiene_fortschritt`, `sensor.rs_db_hygiene_letzter_lauf`, `sensor.rs_db_hygiene_letzter_lauf_geloescht`, `sensor.rs_db_hygiene_db_groesse`, `sensor.rs_db_hygiene_repack_potenzial`, `sensor.rs_db_hygiene_prognose`, `sensor.rs_db_hygiene_analyse_stand`, `sensor.rs_db_hygiene_letzte_attribut_analyse`, `sensor.rs_db_hygiene_version_integration`, `sensor.rs_db_hygiene_tote_muster`, `sensor.rs_db_hygiene_regelcheck_rot`, `sensor.rs_db_hygiene_neu_ohne_regel`, `sensor.rs_db_hygiene_ampel`, `binary_sensor.rs_db_hygiene_laeuft`, `button.rs_db_hygiene_loeschlauf_starten`, `button.rs_db_hygiene_analyse_starten`, `button.rs_db_hygiene_attribut_analyse_starten`, `button.rs_db_hygiene_abbrechen`. Bestehende Entitäten behalten ihre IDs. Wurde die Integration früher eingerichtet, können sie abweichen (z. B. `sensor.rs_db_hygiene_manager_status` oder englische Namen wie `sensor.rs_db_hygiene_manager_planned_rows`); du findest sie unter Einstellungen → Geräte & Dienste → Geräte → DB Hygiene MariaDB Edition.

### 2. Automation „Löschlauf“

Startet jede Nacht um 00:30 Uhr einen Löschlauf. Die App analysiert unmittelbar vor dem Löschen; läuft die nächtliche Analyse (23:55) noch, wartet die Automation darauf.

Beispiel-YAML: [`docs/example_automation_deletion_run.yaml`](docs/example_automation_deletion_run.yaml) – unter Einstellungen → Automationen & Szenen → neue Automation → „Als YAML bearbeiten“ einfügen (Kommentare auf Englisch und Deutsch).

- Gibt es nichts zu löschen (Status `nichts_zu_tun`), endet sie still. Sonst zeigt eine Benachrichtigung das Ergebnis oder den Grund. Die Variable `sprache` (`en`/`de`) legt deren Sprache fest.
- Den Status `bereit` von `sensor.rs_db_hygiene_status` zeigt die Oberfläche übersetzt an; in Automationen gilt immer der interne Wert `bereit`.
- Das Ereignis `rs_db_hygiene_lauf_beendet` liefert `status`, `geloescht`, `attributzeilen`, `dauer_s`, `umfang` und `fehler`.

### 3. Automation „Repack“ (nur SQLite)

**Warum ein Repack?** SQLite gibt gelöschten Platz nicht an das Dateisystem zurück. Die Datei `home-assistant_v2.db` bleibt nach einem Löschlauf so groß wie vorher. Erst ein Repack (`VACUUM`) schreibt sie lückenlos neu.

Sinnvoll vor allem:

- **nach großen Löschläufen**, sonst bleibt der Speicher belegt,
- **für Backups:** Eine kleinere Datei macht jedes Backup kleiner und schneller,
- **gegen Fragmentierung:** Abfragen für Verlauf und Statistik werden oft wieder schneller.

Bleibt die Datenbank etwa gleich groß, genügt einmal im Monat. Wie viel ein Repack jetzt freigeben würde, zeigt `sensor.rs_db_hygiene_repack_potenzial`.

Beispiel-YAML: [`docs/example_automation_repack.yaml`](docs/example_automation_repack.yaml) – sonntags um 04:00 Uhr mit Abstand zum Löschlauf. Für einen monatlichen Repack die vorbereitete Bedingung aktivieren. Läuft noch ein Löschlauf, wartet sie bis zu 3 Stunden. Nach dem Repack analysiert die App neu.

- Home Assistant hat keine eigene Aktion nur für den Repack; er läuft über `recorder.purge` mit `repack: true`. Ohne `keep_days` löscht die Aktion nur, was älter als `purge_keep_days` ist.
- Während des Repacks ist der Recorder einige Minuten gesperrt, bei großen Datenbanken länger; neue Werte puffert er.
- Er braucht vorübergehend so viel freien Platz, wie die Datenbank groß ist. Nicht gleichzeitig mit einem Backup ausführen.

## Langzeitdaten wiederherstellen und umziehen

Zu viel gelöscht, einen Sensor getauscht oder eine Lücke in der Statistik? Die App ergänzt die fehlenden Stunden, ohne das ganze Backup einzuspielen.

<a href="docs/screenshots/07-restore-workflow.gif"><img src="docs/screenshots/07-restore-workflow.gif" alt="Wiederherstellung in sechs Schritten (Bild aus dem Originalprojekt, englisch)" width="800"></a>

- **Aus einem Backup:** Entitäten im Reiter „Entitäten“ wählen, „Wiederherstellen …“ und ein Backup aussuchen, verschlüsselt oder nicht. Auch eine einzelne Datenbankdatei im Ordner `share` geht. Ist sie beschädigt, liest die App heraus, was noch lesbar ist.
- **Eigene Daten importieren:** Langzeitdaten aus beliebiger Quelle als CSV-Datei in festem Format, auch aus der Zeit vor deiner Installation.
- **Auf einen neuen Sensor umziehen:** Der neue Sensor übernimmt die Langzeitdaten des alten, ohne Backup, wenn sie noch in Home Assistant liegen.
- **Fehlerhafte Werte ersetzen:** Vorhandene Werte bleiben, außer du wählst in der Vorschau, sie zu ersetzen. Die App sichert sie vorher; rückgängig geht das für die letzten 20 Wiederherstellungen.
- **Prüfung vor Änderungen:** Vor jedem Löschlauf und jeder Wiederherstellung prüft die App die Datenbank. Findet sie ein Problem, ändert sie nichts.

**Abgedeckt:** Stundenwerte von Messwerten, Zählern (Energie, Gas, Wasser), Winkeln (braucht die Integration) und externen Statistiken. Einheiten werden umgerechnet.

**Nicht möglich:** Kurzzeitdaten wie „Licht an/aus“. Ergänzte Stunden lassen sich nicht rückgängig machen, mach also zuerst ein Backup. Überblick: [Was sich wiederherstellen lässt und was nicht](rs_db_hygiene/DOCS.de.md#was-sich-wiederherstellen-lässt-und-was-nicht).

Dafür braucht die App Zugriff auf deine Backups, siehe [Sicherheit und Berechtigungen](#sicherheit-und-berechtigungen). Einzelheiten: [Dokumentation der App](rs_db_hygiene/DOCS.de.md#langzeitdaten-wiederherstellen-und-umziehen).

## Auf eine beschädigte Datenbank prüfen

**Nur SQLite** (mit MariaDB prüft die App Verbindung, Schema und Leserechte). Vor jedem Löschlauf und jeder Wiederherstellung prüft die App die Datenbankdatei nur lesend. Findet sie einen Schaden, stoppt sie beides, zeigt ein rotes Banner und mit der Integration eine Meldung unter Einstellungen → System → Reparaturen. Sie repariert die Datenbank nicht.

Diese Fälle wurden im Originalprojekt getestet. Die Schäden wurden absichtlich erzeugt, außer beim Produktivsystem:

| Art des Schadens | Teilprüfung | Vollprüfung | Als Importquelle |
|---|---|---|---|
| Index zeigt auf falsche Zeilen | **nicht erkannt** | erkannt | Rest lesbar |
| Indexseiten zerstört | erkannt | erkannt | Rest lesbar |
| Datenseiten zerstört | erkannt | erkannt | Rest lesbar |
| Dateianfang zerstört | erkannt | erkannt | Rest lesbar |
| Datei abgeschnitten | erkannt | erkannt | Rest lesbar |
| Datei im laufenden Betrieb kopiert und daher inkonsistent | erkannt | erkannt | Rest lesbar |
| Beschädigte Datenbank eines Produktivsystems | erkannt | erkannt | angenommen |
| Intakte SQLite-Datenbank | kein Schaden | kein Schaden | angenommen |

Die Datenbank des Produktivsystems war 33 GB groß; der Schaden war dort von selbst entstanden. Verlauf, 5-Minuten-Statistik und einige Indizes waren beschädigt, die Langzeitdaten intakt.

Bei einer Importquelle prüft die App nur die Langzeitdaten. „Rest lesbar“ heißt: Jede Stunde, die nicht auf einer zerstörten Seite lag, wird herausgelesen. Andere Schadensarten sind möglich; die Prüfung ist keine Garantie.

Die Teilprüfung läuft vor Löschläufen und Wiederherstellungen aus der App. Die Vollprüfung läuft vor Löschläufen aus Home Assistant und nachts, wenn in den letzten 24 Stunden keine stattfand; auf schwacher Hardware lässt sie sich abschalten. Einzelheiten: [Dokumentation der App](rs_db_hygiene/DOCS.de.md#auf-eine-beschädigte-datenbank-prüfen).

## Statusbericht (wöchentliche Mail)

Die App fasst zusammen, wie gut deine Regeln noch wirken, während sich Entitäten ändern: Ampel (grün/gelb/rot) mit Begründung, Abdeckung, Abweichungen (tote Muster, vermutete Umbenennungen, Sprünge der Schreibrate), Wirkung (Datenbankgröße, Zuwachs gegenüber Prognose, gelöschte Zeilen), Läufe und Empfehlungen. Rot heißt immer, dass Regeln ungewollt Daten löschen könnten; alles andere ist gelb. Die App berechnet den Bericht nach jeder Analyse und sendet nichts ins Netz. Die Mail verschickt Home Assistant selbst über die [SMTP-Integration](https://www.home-assistant.io/integrations/smtp/).

- Die Aktion `rs_db_hygiene.bericht_erstellen` liefert den Bericht als Antwortdaten (`zeitraum_tage` 1–30 oder `vergleich_monate` 1–24, `top_n`, `details`, `sprache`).
- Die Antwort enthält die fertige Mail in `mail.betreff`, `mail.text` und `mail.html`; die Automation verschickt sie nur, z. B. mit `smtp.send_message` und `title: "{{ b.mail.betreff }}"`, `message: "{{ b.mail.text }}"`, `html: "{{ b.mail.html }}"`. Die Sprache folgt der Systemsprache (Deutsch bei `de`, sonst Englisch), `sprache` legt sie fest.
- Für den Vergleich speichert die App nach jeder Analyse einen Tagesstand (letzte 31 Tage und den letzten Stand der 25 Monate davor). Bei einem Vergleich zeigt der Bericht eine Tabelle „damals – heute – Änderung“ (Block `vergleich`).
- Sensoren für Alarme: `sensor.rs_db_hygiene_tote_muster`, `sensor.rs_db_hygiene_regelcheck_rot`, `sensor.rs_db_hygiene_neu_ohne_regel`, `sensor.rs_db_hygiene_ampel`.
- Beispiel-YAML: [`docs/example_automation_status_report.yaml`](docs/example_automation_status_report.yaml) – sonntags um 05:30 Uhr; ersetze `notify.recipient` durch die Notify-Entität deiner SMTP-Integration. Optionale Schwellen sind die App-Optionen `bericht_*`.
- Datenschutz: Der Inhalt der Mail erreicht deinen Mailanbieter. Die Mail listet keine Entitäten, nur Zahlen und Links in die App. `details: ids` ergänzt Entitäts- und Regel-IDs; die Vorgabe `details: zahlen` enthält keine.

## Aktionen

Alle Aktionen der Integration brauchen einen Administrator; Automationen rufen sie wie gewohnt auf.

| Aktion | Wirkung |
|---|---|
| `rs_db_hygiene.loeschlauf_starten` | Startet einen Löschlauf mit allen aktiven Regeln oder nur mit der in `regel` genannten. Braucht „Löschen freigegeben“ und „Automatik freigegeben“. |
| `rs_db_hygiene.analyse_starten` | Startet die Analyse (nur lesend). |
| `rs_db_hygiene.attribut_analyse_starten` | Startet die Attribut-Analyse (nur lesend, Minuten bis viele Stunden je nach Datenbankgröße). |
| `rs_db_hygiene.bericht_erstellen` | Liefert den Statusbericht, siehe [Statusbericht](#statusbericht-wöchentliche-mail). |
| `rs_db_hygiene.purge` | Löscht Zeilen der 5-Minuten-Statistik, Langzeitstatistik oder Events für die Namen in `namen`. Ruft die App beim Löschlauf auf. |
| `rs_db_hygiene.purge_states` | Löscht die States der genannten Entitäten vor einem exakten Zeitpunkt (`vor_ts`). Ruft die App beim Löschlauf auf. |
| `rs_db_hygiene.winkel_importieren` | Importiert stündliche Langzeitstatistik von Winkeln und überschreibt vorhandene Stunden. Ruft die App bei der Wiederherstellung auf. |

> **Vorsicht:** `purge` und `purge_states` löschen sofort und endgültig, ohne die Regeln, Grenzen und Sperren der App. Für den normalen Betrieb musst du sie nicht selbst aufrufen; mit `nur_zaehlen: true` zählt `purge` nur.

## Aktualisierungen

- **App:** erscheint als Update im App Store oder unter Einstellungen → Updates.
- **Integration:** erscheint im Marketplace oder unter Einstellungen → Updates; danach Home Assistant neu starten.
- App und Integration tragen dieselbe Versionsnummer. Aktualisiere beide zusammen.
- Die Änderungen stehen in [`rs_db_hygiene/CHANGELOG.md`](rs_db_hygiene/CHANGELOG.md).

## Entfernen

> **Bevor du die App entfernst, prüfe `recorder:` in `configuration.yaml`.** Das Entfernen der App ändert diese Datei nicht.
>
> - **Du entfernst `purge_keep_days` und `auto_purge: false`:** Nach dem nächsten Neustart gilt die Vorgabe von Home Assistant. Das nächtliche Aufräumen löscht dann endgültig alles, was älter als **10 Tage** ist, auch was deine Regeln länger behalten haben.
> - **Du lässt beide Zeilen stehen:** Es wird nichts mehr gelöscht, die Datenbank wächst weiter.
> - **Home Assistant soll aufräumen, aber mehr als 10 Tage behalten:** Setze zuerst deinen eigenen Wert, zum Beispiel `purge_keep_days: 90` mit `auto_purge: true` und `auto_repack: true`.
>
> Die Langzeitstatistik ist nicht betroffen.

1. **Integration:** Einstellungen → Geräte & Dienste → DB Hygiene MariaDB Edition → Drei-Punkte-Menü → Löschen. Die Entitäten verschwinden sofort, die Aktionen `rs_db_hygiene.*` nach dem nächsten Neustart. Danach im Marketplace deinstallieren, wenn du die Dateien nicht mehr willst.
2. **App:** unter Einstellungen → Apps stoppen und deinstallieren. Dabei entfernt Home Assistant auch den Datenordner mit deinen Regeln; exportiere sie vorher, wenn du sie behalten willst.
3. **Optional:** die Datei `rs_db_hygiene_kompatibilitaet.json` im Konfigurationsordner löschen, falls du sie angelegt hast.

Bereits gelöschte Zeilen kommen durch das Entfernen nicht zurück. Stelle sie aus einem Backup wieder her; Langzeitstatistik einzelner Entitäten geht auch [in der App](#langzeitdaten-wiederherstellen-und-umziehen).

## Hinweise

- Löschläufe sind nur mit eingeschaltetem Hauptschalter möglich.
- `purge_keep_days` bestimmt die längste Aufbewahrung von States und 5-Minuten-Werten. Schaltest du `auto_purge` ab, übernimmt die App oder eine Automation die Verwaltung der Recorder-Daten.

## Hardware

Die App läuft auf `amd64` und `aarch64` (64-Bit-ARM). 32-Bit-Systeme (`armv7`, `armhf`, `i386`) werden nicht unterstützt. Der `aarch64`-Build wird automatisch auf GitHub getestet, aber nicht auf echten Geräten.

Ob ein kleines Gerät genügt, entscheidest du. Zu bedenken:

- Analyse und Löschläufe lesen und schreiben große Teile der Datenbank. Auf einem Raspberry Pi mit SD-Karte kann das viel länger dauern und Home Assistant bremsen.
- Ein Repack braucht etwa so viel freien Platz, wie die Datenbank groß ist.
- Fang bei einer großen Datenbank mit kleineren Grenzen je Lauf an (`loeschen_max_zeilen`, `loeschen_max_zeilen_b`, `loeschen_max_zeilen_attr`) und plane Läufe nachts.

## Herkunft und Unterstützung

Diese Edition baut auf dem [RS DB Hygiene Manager](https://github.com/Raketenschnecke/rs-db-hygiene-manager) von Andreas Felsch auf, veröffentlicht unter der MIT-Lizenz. Der ursprüngliche Autor prüft, testet und unterstützt diese Edition nicht. Probleme bitte im [Issue-Tracker dieses Repositorys](https://github.com/Reluca/rs-db-hygiene-manager/issues) melden.

## Sicherheit und Berechtigungen

**Schutzmaßnahmen**

- Ohne „Löschen freigegeben“ wird nichts gelöscht. Läufe aus Automationen brauchen zusätzlich „Automatik freigegeben“.
- Jeder Lauf hat Grenzen für die Zeilenzahl und wird protokolliert. Geschützte Entitäten bleiben außen vor, und vor einem manuellen Lauf zeigt die App die Risiken.
- Die App schreibt nie selbst in die Datenbank. Löschen und Ergänzen geschehen in Home Assistant.
- Die Weboberfläche ist nur über Home Assistant (Ingress) erreichbar. Die Integration verbindet sich mit einem zufälligen Schlüssel, der auf deinem System erzeugt wird.
- Im Betrieb spricht die App nur mit Home Assistant und dem Supervisor. Sie sendet nichts ins Internet und holt nichts von dort.

**Berechtigungen der App**

| Berechtigung | Wofür |
|---|---|
| Home-Assistant-API (`homeassistant_api`) | States und Statistiken lesen, Aktionen des Recorders und der Integration aufrufen |
| Supervisor-API (`hassio_api`) | Informationen über System, laufende Backups und die App; Verbindung zur Integration |
| Supervisor-Rolle `backup` | Backups auflisten und das gewählte lesen |
| Konfigurationsordner, nur lesend | Datenbank, Entitätsliste und Prüfung, wo Entitäten verwendet werden |
| Ordner `share`, nur lesend | Backup-, Datenbank- und CSV-Dateien zum Importieren |

**Zur Rolle `backup`:** Technisch erlaubt sie auch Anlegen, Löschen und Einspielen von Backups, weil Home Assistant keine reine Leserolle bietet. Die App nutzt das nicht: Alle Anfragen außer Liste, Details und Herunterladen sind im Code gesperrt, und ein automatischer Test prüft das bei jeder Änderung.

**Beim Lesen eines Backups oder einer Datenbankdatei** legt die App nur die Datenbank in ihren Datenordner. Dafür braucht es so viel freien Platz, wie die Datenbank groß ist, plus 1 GB. Die Kopie ist dort nicht verschlüsselt, ist von Backups ausgenommen und wird 2 Stunden nach der letzten Nutzung oder beim Neustart der App gelöscht. Der Schlüssel eines Backups wird weder gespeichert noch protokolliert.

**Fremde Bausteine:** `aiohttp`, `securetar` (aus dem Home-Assistant-Projekt, auf eine feste Version und Prüfsumme festgelegt) sowie `cryptography` und `PyNaCl`, die `securetar` braucht. Die Weboberfläche nutzt keine fremden Bibliotheken und lädt nichts von außen; ein Symbol stammt aus den Material Design Icons.

## Lizenz

MIT, siehe [LICENSE](LICENSE).
