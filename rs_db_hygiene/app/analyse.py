"""Analyse der Recorder-Datenbank – ausschließlich lesend.

Liest home-assistant_v2.db mit mode=ro und schreibt die Kennzahlen in einen eigenen Cache
(SQLite unter /data). Der Cache wird als neue Datei aufgebaut und erst am Ende ausgetauscht,
damit die GUI während eines Laufs den alten Stand weiter anzeigen kann.

Nur Standardbibliothek, damit das Modul auch ohne Add-on (z. B. per SSH) testbar ist:
    python3 analyse.py --db /homeassistant/home-assistant_v2.db --cache /tmp/cache.db \
        --registry /homeassistant/.storage/core.entity_registry --states states.json
"""
import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
import time
import uuid
import urllib.request

import bestand
import attr_inkrementell
import datenbank
import struktur
import zuwachs

_LOG = logging.getLogger("analyse")
TAG = 86400
# Version des Cache-Aufbaus; ältere Caches werden beim Start neu analysiert (2 = mit Herkunft; 3 = Events je Typ;
# 4 = exakte erste/letzte Zeitstempel von 5-Min-Statistik und Langzeit;
# 5 = Tage als lokale Kalendertage statt UTC-Tage;
# 6 = Status deaktiviert, Klasse/Einheit deaktivierter Entitäten aus der Registry;
# 7 = Integration (platform der Registry) je Entität für den Regeltyp herkunft;
# 8 = Entitäten in HA mit reiner Langzeitstatistik in entitaet, lts_ohne_entitaet nur noch nicht in HA mit Status)
CACHE_VERSION = 8

CACHE_SCHEMA = """
CREATE TABLE info (schluessel TEXT PRIMARY KEY, wert TEXT);
CREATE TABLE entitaet (
  entity_id TEXT PRIMARY KEY, metadata_id INTEGER, domain TEXT,
  rows INTEGER, first_ts REAL, last_ts REAL, rows_24h INTEGER,
  in_registry INTEGER, has_state INTEGER, status TEXT,
  state_class TEXT, device_class TEXT, unit TEXT,
  lts_id INTEGER, lts_rows INTEGER, lts_first_ts REAL, lts_last_ts REAL, kurz_rows INTEGER,
  herkunft_art TEXT, herkunft TEXT, herkunft_info TEXT, device_id TEXT,
  kurz_first_ts REAL, kurz_last_ts REAL, plattform TEXT);
CREATE TABLE st_tage (metadata_id INTEGER, tag INTEGER, n INTEGER, PRIMARY KEY (metadata_id, tag));
CREATE TABLE lts_tage (lts_id INTEGER, tag INTEGER, n INTEGER, PRIMARY KEY (lts_id, tag));
CREATE TABLE kurz_tage (lts_id INTEGER, tag INTEGER, n INTEGER, PRIMARY KEY (lts_id, tag));
-- Nur Statistiken, deren Entität es in HA nicht mehr gibt (status verwaist_geloescht oder verwaist);
-- in_registry bleibt für ältere Abfragen und ist hier immer 0. has_sum = Zähler (Summe), kurz_rows = 5-Min-Zeilen.
CREATE TABLE lts_ohne_entitaet (statistic_id TEXT PRIMARY KEY, source TEXT, rows INTEGER, in_registry INTEGER,
  status TEXT, kurz_rows INTEGER, has_sum INTEGER);
-- Events je Typ und Tag (für Vorhaltezeiten je Event-Typ)
CREATE TABLE ev_tage (event_type TEXT, tag INTEGER, n INTEGER, PRIMARY KEY (event_type, tag));
"""

ATTR_SCHEMA = """
CREATE TABLE info (schluessel TEXT PRIMARY KEY, wert TEXT);
-- art 'erst' = Tag der ersten Verwendung (Zuwachs), 'letzt' = Tag der letzten Verwendung (löschbar ab),
-- 'frei' = wie 'letzt', aber nur Attributzeilen, die beim Abtrennen wirklich frei werden
CREATE TABLE attr_tage (metadata_id INTEGER, tag INTEGER, art TEXT, zeilen INTEGER, bytes INTEGER,
                        PRIMARY KEY (metadata_id, tag, art));
"""

ATTR_SEITEN = 2000
ATTR_BUDGET_S = 180
_ATTR_LOCK = threading.Lock()
PORTION_IDS = 50   # metadata_id je Abfrage in den Tageszahlen (nur MariaDB)
_ATTR_PHASE = {
    "states": "States-Attribute lesen",
    "entities": "Neueste States je Entität lesen",
    "aggregate": "Zuordnungen auswerten (Durchgang 1 von 2)",
    "free": "Freie Attribute ermitteln (Durchgang 2 von 2)",
    "neu": "Neue States lesen",
    "alt": "Gelöschte Daten abgleichen",
    "save": "Ergebnis speichern",
    "publish": "Ergebnis bereitstellen",
}
_ATTR_JOB_SCHEMA = """
CREATE TABLE IF NOT EXISTS job (
    id INTEGER PRIMARY KEY CHECK (id = 1), run_id TEXT NOT NULL, fingerprint TEXT NOT NULL,
    status TEXT NOT NULL, phase TEXT NOT NULL, mode TEXT NOT NULL,
    high_state INTEGER NOT NULL, state_cursor INTEGER NOT NULL, state_rows INTEGER NOT NULL, state_pages INTEGER NOT NULL,
    high_entity INTEGER NOT NULL, entity_cursor INTEGER NOT NULL, entity_rows INTEGER NOT NULL,
    group_aid INTEGER NOT NULL, group_mid INTEGER NOT NULL, group_rows INTEGER NOT NULL, group_total INTEGER NOT NULL,
    output_cursor INTEGER NOT NULL, output_rows INTEGER NOT NULL,
    offsets TEXT NOT NULL, chunk_size INTEGER NOT NULL,
    started REAL NOT NULL, heartbeat REAL NOT NULL, resume_count INTEGER NOT NULL,
    error_code TEXT
);
CREATE TABLE IF NOT EXISTS attr_groups (
    attributes_id INTEGER NOT NULL, metadata_id INTEGER NOT NULL,
    first_ts REAL NOT NULL, last_ts REAL NOT NULL, bytes INTEGER NOT NULL,
    PRIMARY KEY (attributes_id, metadata_id)
);
CREATE TABLE IF NOT EXISTS attr_usage (attributes_id INTEGER PRIMARY KEY, users INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS latest (metadata_id INTEGER PRIMARY KEY, attributes_id INTEGER);
CREATE TABLE IF NOT EXISTS aggregate (
    aggregate_id INTEGER PRIMARY KEY AUTOINCREMENT,
    metadata_id INTEGER, tag INTEGER NOT NULL, art TEXT NOT NULL, zeilen INTEGER NOT NULL, bytes INTEGER NOT NULL,
    UNIQUE (metadata_id, tag, art)
);
"""


class AttributeAnalysisAborted(Exception):
    """The user deliberately stopped the resumable attribute analysis."""


def _attr_fingerprint(db_pfad):
    if db_pfad == "mariadb":
        settings = datenbank.optionen()["settings"]
        target = {key: settings.get(key) for key in ("db_host", "db_port", "db_name", "db_socket", "db_tls", "db_tls_ca")}
        target["backend"] = "mariadb"
    else:
        target = {"backend": "sqlite", "path": os.path.realpath(db_pfad)}
    return hashlib.sha256(json.dumps(target, sort_keys=True).encode()).hexdigest()


def _attr_job_path(attr_pfad):
    return attr_pfad + ".resume.db"


def attribut_status(attr_pfad):
    """Public, credential-free checkpoint status for the app API and UI."""
    pfad = _attr_job_path(attr_pfad)
    if not os.path.exists(pfad):
        return None
    con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True, timeout=5)
    try:
        con.row_factory = sqlite3.Row
        row = con.execute("SELECT * FROM job WHERE id = 1").fetchone()
        if row is None:
            return None
        state = dict(row)
    finally:
        con.close()
    phase = state["phase"]
    pct = None
    if phase == "states" and state["high_state"]:
        pct = min(99, int(100 * state["state_cursor"] / state["high_state"]))
    elif phase == "neu" and state["high_state"] > state["group_mid"]:    # group_mid = Stand des letzten Laufs
        pct = min(99, int(100 * (state["state_cursor"] - state["group_mid"]) / (state["high_state"] - state["group_mid"])))
    elif phase in ("entities", "alt") and state["high_entity"]:
        pct = min(99, int(100 * state["entity_cursor"] / state["high_entity"]))
    elif phase in ("aggregate", "free", "save") and state["group_total"]:
        done = state["output_rows"] if phase == "save" else state["group_rows"]
        pct = min(99, int(100 * done / state["group_total"]))
    return {
        "run_id": state["run_id"], "mode": state["mode"], "status": state["status"],
        "phase": phase, "phase_text": _ATTR_PHASE.get(phase, phase),
        "state_rows": state["state_rows"], "state_pages": state["state_pages"],
        "state_cursor": state["state_cursor"], "state_limit": state["high_state"],
        "entity_rows": state["entity_rows"], "entity_cursor": state["entity_cursor"],
        "entity_limit": state["high_entity"], "group_rows": state["group_rows"],
        "group_total": state["group_total"], "output_rows": state["output_rows"],
        "percent": pct, "started": state["started"], "heartbeat": state["heartbeat"],
        "resume_count": state["resume_count"], "error_code": state["error_code"],
        "resumable": _fortsetzbar(state["status"], state["error_code"]),
    }


def attribut_fortschritt_text(f, zahl):
    """Fortschritt der Attribut-Analyse für die Protokollzeile. f = FORTSCHRITT, zahl = Zahlformat.

    Je Phase zählt, was gerade läuft: beim Lesen die States, beim Auswerten die Zuordnungen, beim Speichern die
    Ergebniszeilen – sonst stünde dort während der Auswertung dauerhaft „99 %“ der längst gelesenen States."""
    phase, schritt = f.get("phase"), f.get("schritt", "")
    if phase in ("aggregate", "free"):
        fertig, gesamt, was = f.get("gruppen") or 0, f.get("gruppen_gesamt") or 0, "Zuordnungen"
    elif phase in ("save", "publish"):
        fertig, gesamt, was = f.get("output") or 0, f.get("gruppen_gesamt") or 0, "Ergebniszeilen"
    elif phase == "neu":
        return f"{schritt}: {zahl(f.get('zeilen') or 0)} neue States"
    elif phase == "alt":
        fertig, gesamt, was = f.get("entities") or 0, 0, "Entitäten"
    elif phase == "entities":
        fertig, gesamt, was = f.get("entities") or 0, 0, "Entitäten"
    else:
        text = f"{schritt}: {zahl(f.get('zeilen') or 0)} States in {zahl(f.get('seiten') or 0)} Seiten"
        if f.get("limit"):
            text += f" ({min(99, 100 * (f.get('cursor') or 0) // f['limit'])} %)"
        return text
    if not gesamt:
        return f"{schritt}: {zahl(fertig)} {was}"
    return f"{schritt}: {zahl(fertig)} von {zahl(gesamt)} {was} ({min(99, 100 * fertig // gesamt)} %)"


def attribut_resume_verfuegbar(db_pfad, attr_pfad):
    state = attribut_status(attr_pfad)
    return bool(state and state["status"] in ("running", "paused")
                and _attr_fingerprint(db_pfad) == _attr_fingerprint_from_file(attr_pfad))


def _attr_fingerprint_from_file(attr_pfad):
    pfad = _attr_job_path(attr_pfad)
    con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True, timeout=5)
    try:
        row = con.execute("SELECT fingerprint FROM job WHERE id = 1").fetchone()
        return row[0] if row else ""
    finally:
        con.close()


def _attr_query(ha, sql, params=()):
    limited = getattr(ha, "execute_limited", None)
    return limited(sql, params, timeout_s=getattr(ha, "timeout_s", 5)) if limited else ha.execute(sql, params)


def _attr_tag(ts, abschnitte):
    offset = abschnitte[0][2]
    for start, _end, kandidat in abschnitte[1:]:
        if ts < start:
            break
        offset = kandidat
    return int((ts + offset) // TAG)


def attribut_abbrechen(attr_pfad):
    """Persist the user's abort choice so process restart does not silently resume it."""
    pfad = _attr_job_path(attr_pfad)
    if not os.path.exists(pfad):
        return None
    con = sqlite3.connect(pfad, timeout=10)
    try:
        con.execute("UPDATE job SET status = 'aborted', heartbeat = ? WHERE id = 1 AND status IN ('running', 'paused')",
                    (time.time(),))
        con.commit()
    finally:
        con.close()
    return attribut_status(attr_pfad)


def versatz_abschnitte(von_ts, bis_ts):
    """Lückenlose Abschnitte [beginn, ende, versatz_s] mit gleichem UTC-Versatz der Ortszeit
    (Sommer-/Winterzeit), Grenzen auf UTC-Tagesbeginn. Die Umstellung liegt nachts (1–3 Uhr) und nie an einer lokalen
    Tagesgrenze; für die Zuordnung zum Kalendertag genügt deshalb der Versatz um 12 Uhr UTC des jeweiligen Tages."""
    out = []
    for t in range(int(von_ts // TAG), int(bis_ts // TAG) + 2):
        v = time.localtime(t * TAG + TAG // 2).tm_gmtoff
        if out and out[-1][2] == v:
            out[-1][1] = (t + 1) * TAG
        else:
            out.append([t * TAG, (t + 1) * TAG, v])
    return out


def tag_sql(ausdruck, abschnitte):
    """SQL für den lokalen Kalendertag (Tage seit 1.1.1970, Ortszeit) eines Zeitstempels. Statt strftime(…, 'localtime')
    (gemessen +45 % Laufzeit) ein Versatz je Abschnitt; die jüngsten Abschnitte zuerst, dort liegen die meisten Zeilen."""
    if len(abschnitte) == 1:
        return f"CAST(({ausdruck} + {abschnitte[0][2]}) / 86400 AS INTEGER)"
    faelle = " ".join(f"WHEN {ausdruck} >= {a[0]} THEN {a[2]}" for a in reversed(abschnitte[1:]))
    return f"CAST(({ausdruck} + CASE {faelle} ELSE {abschnitte[0][2]} END) / 86400 AS INTEGER)"


def lokaler_tag(ts):
    """Lokaler Kalendertag (Tage seit 1.1.1970, Ortszeit) – passend zu tag_sql()."""
    return int((ts + time.localtime(ts).tm_gmtoff) // TAG)


def _abschnitte_fuer(ha, jetzt):
    """Versatz-Abschnitte vom ältesten Zeitstempel der Recorder-Tabellen bis heute (MIN über die Zeitindizes, schnell)."""
    von = [ha.execute(f"SELECT MIN({sp}) FROM {tab}").fetchone()[0] for tab, sp in
           (("states", "last_updated_ts"), ("statistics", "start_ts"), ("statistics_short_term", "start_ts"), ("events", "time_fired_ts"))]
    von = [v for v in von if v]
    return versatz_abschnitte(min(von) if von else jetzt, jetzt)


def _tage(ha, tabelle, spalte, abschnitte, name):
    """Zeilen, erster und letzter Zeitstempel je metadata_id und lokalem Tag einer Recorder-Tabelle.

    SQLite: eine Abfrage. MariaDB: Portionen nach metadata_id (Index metadata_id, Zeitstempel), damit bei sehr
    großen Tabellen keine einzelne Abfrage ins Zeitlimit läuft; jede Gruppe liegt ganz in einer Portion."""
    auswahl = (f"SELECT metadata_id, {tag_sql(spalte, abschnitte)}, COUNT(*), "
               f"MIN({spalte}), MAX({spalte}) FROM {tabelle}")
    gruppe = " GROUP BY 1, 2"
    if ha.dialect != "mariadb":
        return ha.execute(auswahl + gruppe).fetchall()
    von, bis = ha.execute(f"SELECT MIN(metadata_id), MAX(metadata_id) FROM {tabelle}").fetchone()
    zeilen = ha.execute(auswahl + " WHERE metadata_id IS NULL" + gruppe).fetchall()
    starts = range(int(von), int(bis) + 1, PORTION_IDS) if von is not None else range(0)
    laengste = 0.0
    for nr, start in enumerate(starts, 1):
        FORTSCHRITT.update(portion=nr, portionen=len(starts))
        t = time.time()
        zeilen += ha.execute(auswahl + " WHERE metadata_id >= ? AND metadata_id < ?" + gruppe,
                             (start, start + PORTION_IDS)).fetchall()
        laengste = max(laengste, time.time() - t)
    _LOG.info("Analyse: %s in %d Portionen, längste %.1f s", name, len(starts), laengste)
    return zeilen


def _neueste_attribute(ha, mids, high_state):
    """(metadata_id, attributes_id) des neuesten States je Entität.

    MariaDB: je Entität ein Zugriff über den Index (metadata_id, last_updated_ts) statt eines GROUP BY über alle
    States der Seite – das lief bei großen Tabellen ins Zeitlimit."""
    if getattr(ha, "dialect", "sqlite") == "mariadb":
        zeilen = []
        for mid in mids:
            zeilen += _attr_query(
                ha, "SELECT metadata_id, attributes_id FROM states WHERE metadata_id = ? AND state_id <= ? "
                    "ORDER BY last_updated_ts DESC, state_id DESC LIMIT 1", (mid, high_state)).fetchall()
        return zeilen
    placeholders = ",".join("?" for _ in mids)
    return _attr_query(ha,
        "SELECT s.metadata_id, s.attributes_id FROM states s JOIN "
        "(SELECT s1.metadata_id, MAX(s1.state_id) AS state_id FROM states s1 JOIN "
        f"(SELECT metadata_id, MAX(last_updated_ts) AS last_ts FROM states "
        f"WHERE state_id <= ? AND metadata_id IN ({placeholders}) GROUP BY metadata_id) q "
        "ON s1.metadata_id=q.metadata_id AND s1.last_updated_ts=q.last_ts "
        "GROUP BY s1.metadata_id) latest ON s.state_id=latest.state_id",
        [high_state, *mids]).fetchall()


def _fortsetzbar(status, error_code):
    """Checkpoint, ab dem ein neuer Start weiterliest. Nach einem Datenbankfehler (z. B. Zeitlimit) ebenfalls:
    jede Seite wird mit ihrem Cursor gemeinsam gespeichert."""
    return status in ("running", "paused", "aborted") or (status == "failed" and error_code in ("DatabaseError", "OperationalError"))


def oeffne_ha_db(pfad):
    """Öffnet die HA-Datenbank strikt lesend."""
    return datenbank.oeffne(pfad)


def db_belegt_bytes(pfad):
    """Dateigröße ohne freie Seiten (freelist) – so groß wäre die Datei nach einem Repack. Ohne lesbare Kopfdaten die rohe Dateigröße."""
    if pfad == "mariadb":
        return datenbank.groesse(pfad)
    groesse = os.path.getsize(pfad)
    try:
        con = oeffne_ha_db(pfad)
        try:
            seite, frei = con.execute("PRAGMA page_size").fetchone()[0], con.execute("PRAGMA freelist_count").fetchone()[0]
        finally:
            con.close()
        return max(groesse - seite * frei, 0)
    except sqlite3.Error:
        return groesse


def lies_registry(pfad):
    """Liefert (aktive entity_ids, gelöschte entity_ids) aus core.entity_registry."""
    with open(pfad, encoding="utf-8") as f:
        daten = json.load(f)["data"]
    aktiv = {e["entity_id"] for e in daten.get("entities", [])}
    geloescht = {e["entity_id"] for e in daten.get("deleted_entities", [])}
    return aktiv, geloescht


def lies_registry_details(pfad):
    """Je Entität in der Registry {deaktiviert, device_class, state_class, unit}.

    Zustandslose Entitäten (deaktivierte) haben keine Attribute; die Klasse kommt dann aus der Registry – die eigene
    Einstellung device_class vor original_device_class, die state_class aus capabilities."""
    with open(pfad, encoding="utf-8") as f:
        daten = json.load(f)["data"]
    out = {e["entity_id"]: {"deaktiviert": bool(e.get("disabled_by")),
                            "device_class": e.get("device_class") or e.get("original_device_class") or "",
                            "state_class": (e.get("capabilities") or {}).get("state_class") or "",
                            "unit": e.get("unit_of_measurement") or "", "plattform": e.get("platform") or ""}
           for e in daten.get("entities", [])}
    # Integration auch für gelöschte Einträge – nur dieses Feld
    for e in daten.get("deleted_entities", []):
        out.setdefault(e["entity_id"], {"plattform": e.get("platform") or ""})
    return out


# Einheiten der device_class data_size → Bytes
_BYTES_JE = {"B": 1, "kB": 1e3, "KB": 1e3, "MB": 1e6, "GB": 1e9, "TB": 1e12, "PB": 1e15,
             "KiB": 2**10, "MiB": 2**20, "GiB": 2**30, "TiB": 2**40, "PiB": 2**50,
             "bit": 1 / 8, "kbit": 1e3 / 8, "Mbit": 1e6 / 8, "Gbit": 1e9 / 8}


def historie_groesse(db_pfad, registry_pfad, tage=730):
    """Bisherige DB-Größe aus der Langzeitstatistik des eigenen Sensors „DB-Größe“ (unique_id
    rs_db_hygiene_db_groesse), ein Wert je Tag (Mittel der Stundenwerte) über höchstens `tage` Tage.

    Liefert {entity_id, punkte: [[Tagesbeginn UTC in s, Bytes], …]} oder {entity_id, punkte: [], grund}."""
    with open(registry_pfad, encoding="utf-8") as f:
        ents = json.load(f)["data"].get("entities", [])
    eid = next((e["entity_id"] for e in ents if e.get("platform") == "rs_db_hygiene"
                and e.get("unique_id") == "rs_db_hygiene_db_groesse"), None)
    if not eid:
        return {"entity_id": None, "punkte": [], "grund": "Sensor „DB-Größe“ der Integration nicht gefunden"}
    con = oeffne_ha_db(db_pfad)
    try:
        meta = con.execute("SELECT id, unit_of_measurement FROM statistics_meta WHERE statistic_id = ?", (eid,)).fetchone()
        if not meta:
            return {"entity_id": eid, "punkte": [], "grund": "keine Langzeitstatistik"}
        faktor = _BYTES_JE.get(meta[1] or "GB")
        if not faktor:
            return {"entity_id": eid, "punkte": [], "grund": f"unbekannte Einheit {meta[1]}"}
        ab = time.time() - tage * 86400
        zeilen = con.execute("SELECT CAST(start_ts / 86400 AS INTEGER) AS tag, AVG(mean) FROM statistics "
                             "WHERE metadata_id = ? AND start_ts >= ? AND mean IS NOT NULL GROUP BY tag ORDER BY tag",
                             (meta[0], ab)).fetchall()
    finally:
        con.close()
    return {"entity_id": eid, "punkte": [[t * 86400, round(m * faktor)] for t, m in zeilen if m and m > 0]}


def hole_zustaende(url="http://supervisor/core/api/states", token=None):
    """Aktuelle Zustände über die HA-API (im Add-on mit SUPERVISOR_TOKEN)."""
    token = token or os.environ.get("SUPERVISOR_TOKEN")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def lies_purge_keep_days(config_pfad):
    """purge_keep_days aus dem recorder-Block der configuration.yaml (HA-Standard: 10)."""
    return lies_recorder(config_pfad)["purge_keep_days"]


def _ja(wert):
    return wert.lower() not in ("false", "no", "off", "0")


_INCLUDE = re.compile(r"^!(include|include_dir_named|include_dir_merge_named)[ \t]+['\"]?([^'\"\s#]+)['\"]?[ \t]*(?:#.*)?$")


def _lies(pfad):
    with open(pfad, encoding="utf-8") as f:
        return f.read()


def _ausruecken(text):
    """Block auf Einrückung 0 bringen, damit er wie eine eigene Datei gelesen werden kann."""
    zeilen = text.splitlines()
    tiefen = [len(z) - len(z.lstrip()) for z in zeilen if z.strip() and not z.lstrip().startswith("#")]
    n = min(tiefen, default=0)
    return "\n".join(z[n:] for z in zeilen) + "\n"


def _schluessel(text, name):
    """Wert eines Schlüssels der obersten Ebene: ("block", Text darunter), (Include-Art, Pfad) oder None."""
    m = re.search(rf"^{re.escape(name)}:[ \t]*(.*)$", text, re.M)
    if not m:
        return None
    wert = m.group(1).strip()
    inc = _INCLUDE.match(wert)
    if inc:
        return inc.group(1), inc.group(2)
    if wert and not wert.startswith("#"):
        return None   # Wert in derselben Zeile ({…}, Anker) wertet die App nicht aus
    block = re.match(r"(?:[ \t]+.*\n|[ \t]*\n|#.*\n)*", text[m.end() + 1:] + "\n")
    return "block", block.group(0)


def _yaml_dateien(verz, erg):
    """*.yaml eines Include-Verzeichnisses rekursiv und sortiert, ohne versteckte Einträge und secrets.yaml."""
    erg["dateien"].append(verz)                # neue Dateien ändern die mtime des Verzeichnisses
    for wurzel, verzeichnisse, dateien in os.walk(verz):
        verzeichnisse[:] = sorted(d for d in verzeichnisse if not d.startswith("."))
        if wurzel != verz:
            erg["dateien"].append(wurzel)
        for name in sorted(dateien):
            if name.endswith(".yaml") and not name.startswith(".") and name != "secrets.yaml":
                yield os.path.join(wurzel, name)


def _paket_liste(text, basis, pfad, erg):
    """Pakete aus einer Zuordnung Paketname → Inhalt (inline oder `name: !include datei.yaml`)."""
    for m in re.finditer(r"^([^\s#][^:]*):", text, re.M):
        w = _schluessel(text, m.group(1))
        if w is None:
            continue
        if w[0] == "block":
            yield _ausruecken(w[1]), basis, pfad
        elif w[0] == "include":
            datei = os.path.join(basis, w[1])
            erg["dateien"].append(datei)
            yield _lies(datei), os.path.dirname(datei), datei


def _pakete(text, basis, pfad, erg):
    """Pakete aus `homeassistant: packages:` als (Text, Verzeichnis für Includes, Datei)."""
    ha = _schluessel(text, "homeassistant")
    if ha is None:
        return
    if ha[0] == "include":
        pfad = os.path.join(basis, ha[1])
        erg["dateien"].append(pfad)
        text, basis = _lies(pfad), os.path.dirname(pfad)
    elif ha[0] == "block":
        text = _ausruecken(ha[1])
    else:
        return
    p = _schluessel(text, "packages")
    if p is None:
        return
    art, wert = p
    if art == "block":
        yield from _paket_liste(_ausruecken(wert), basis, pfad, erg)
    elif art == "include":
        datei = os.path.join(basis, wert)
        erg["dateien"].append(datei)
        yield from _paket_liste(_lies(datei), os.path.dirname(datei), datei, erg)
    else:
        for datei in _yaml_dateien(os.path.join(basis, wert), erg):
            erg["dateien"].append(datei)
            if art == "include_dir_named":
                yield _lies(datei), os.path.dirname(datei), datei
            else:
                yield from _paket_liste(_lies(datei), os.path.dirname(datei), datei, erg)


def _recorder_block(text, basis, pfad, erg):
    """(eingerückter Inhalt, Datei) des Schlüssels recorder: auf oberster Ebene oder None."""
    w = _schluessel(text, "recorder")
    if w is None:
        return None
    if w[0] == "block":
        return w[1], pfad
    if w[0] != "include":
        return None
    datei = os.path.join(basis, w[1])
    erg["dateien"].append(datei)
    return re.sub(r"^", "  ", _lies(datei), flags=re.M) + "\n", datei   # wie ein eingerückter Block lesen


def recorder_aufbewahrung(recorder):
    """Tage, die der Recorder erkennbar aufbewahrt, sonst None (Datei nicht auswertbar, oder HA löscht selbst nicht
    und purge_keep_days fehlt – dann bleibt alles liegen)."""
    if recorder.get("unklar"):
        return None
    if not recorder.get("auto_purge", True) and "purge_keep_days" not in recorder.get("gesetzt", []):
        return None
    tage = int(recorder.get("purge_keep_days") or 0)
    return tage if tage >= 1 else None


def lies_recorder(config_pfad):
    """Recorder-Einstellungen aus der configuration.yaml oder einem Paket (`homeassistant: packages:`);
    fehlende Einträge = HA-Standard (purge_keep_days 10, auto_purge und auto_repack an, db_url = SQLite
    home-assistant_v2.db).

    Zusätzlich welche Einträge gesetzt sind („gesetzt“), ob ein Block gefunden wurde („block“), die Datei mit dem
    Block („quelle“, relativ zum Konfigurationsordner) und alle gelesenen Dateien und Verzeichnisse („dateien“,
    für die Erkennung von Änderungen). „include“ ist die Datei mit dem Block, wenn es nicht die configuration.yaml ist.
    """
    erg = {"purge_keep_days": 10, "auto_purge": True, "auto_repack": True, "db_url": None,
           "unklar": False, "gesetzt": [], "block": False, "include": None, "quelle": None, "dateien": [config_pfad]}
    basis = os.path.dirname(config_pfad)
    try:
        text = _lies(config_pfad)
        treffer = _recorder_block(text, basis, config_pfad, erg)
        if treffer is None:
            treffer = next((t for paket in _pakete(text, basis, config_pfad, erg)
                            if (t := _recorder_block(*paket, erg)) is not None), None)
    except (OSError, UnicodeDecodeError):
        erg["unklar"] = True
        return erg
    if treffer is None:
        # Schlüssel vorhanden, aber nicht auswertbar (z. B. Wert in derselben Zeile)
        erg["unklar"] = bool(re.search(r"^recorder:", text, re.M))
        return erg
    inhalt, datei = treffer
    erg["block"] = True
    erg["quelle"] = os.path.relpath(datei, basis).replace(os.sep, "/")
    if os.path.normpath(datei) != os.path.normpath(config_pfad):
        erg["include"] = datei
    m = re.search(r"^\s+purge_keep_days:\s*(\d+)", inhalt, re.M)
    if m:
        erg["purge_keep_days"] = int(m.group(1))
        erg["gesetzt"].append("purge_keep_days")
    for k in ("auto_purge", "auto_repack"):
        m = re.search(rf"^\s+{k}:\s*(\w+)", inhalt, re.M)
        if m:
            erg[k] = _ja(m.group(1))
            erg["gesetzt"].append(k)
    m = re.search(r"^\s+db_url:\s*['\"]?([^'\"\s#]+)", inhalt, re.M)
    if m:
        erg["db_url"] = m.group(1)
        erg["gesetzt"].append("db_url")
    return erg


def _ersetze_datei(neu, ziel):
    for endung in ("-wal", "-shm"):
        if os.path.exists(ziel + endung):
            os.remove(ziel + endung)
    os.replace(neu, ziel)


# Fortschritt für den Herzschlag im App-Log (main._herzschlag)
FORTSCHRITT = {}
ANALYSE_SCHRITTE = ("states_meta", "states_tage", "states_24h", "statistics", "statistics_short_term", "events", "struktur")


def _schritt_fertig(name, nr, dauer):
    _LOG.info("Analyse: Schritt %d/%d %s fertig (%.1f s)", nr, len(ANALYSE_SCHRITTE), name, dauer)
    FORTSCHRITT.pop("portion", None)
    FORTSCHRITT.pop("portionen", None)
    if nr < len(ANALYSE_SCHRITTE):
        FORTSCHRITT.update(nr=nr + 1, schritt=ANALYSE_SCHRITTE[nr])


def analyse(db_pfad, cache_pfad, zustaende, registry, geloescht, purge_keep_days, herkunft=None, reg_details=None,
            zuwachs_pfad=None, zuwachs_monate=None, struktur_pfad=None, bestand_pfad=None):
    """Vollanalyse von states, statistics und statistics_short_term (ohne Attribute).

    herkunft: Ergebnis von herkunft.ermittle() – {entity_id: {art, text, info, device_id}}.
    reg_details: Ergebnis von lies_registry_details: Status deaktiviert und Klasse ohne Zustand.
    zuwachs_pfad: wenn gesetzt, schreibt zuwachs.fortschreiben() danach die Tageswerte in diese Datei fort (nie neu aufgebaut).
    zuwachs_monate: Speicherdauer dieser Tageswerte in Monaten (None = Vorgabe von zuwachs.py).
    struktur_pfad: wenn gesetzt, schreibt struktur.erfasse den Tagesstand der Tabellen dorthin (gleiche Speicherdauer).
    bestand_pfad: wenn gesetzt, hält bestand.erfasse den Bestand je Entität dort fest (gleiche Speicherdauer wie der Zuwachs).
    Dauer bei 22 GB / 73 Mio. States ca. 1–2 min.
    """
    herkunft = herkunft or {}
    reg_details = reg_details or {}
    start = time.time()
    jetzt = time.time()
    heute = lokaler_tag(jetzt)        # Lokaler Kalendertag, nicht UTC-Tag
    schritte = {}
    FORTSCHRITT.clear()
    FORTSCHRITT.update(art="analyse", nr=1, von=len(ANALYSE_SCHRITTE), schritt=ANALYSE_SCHRITTE[0])

    ha = oeffne_ha_db(db_pfad)
    abschnitte = _abschnitte_fuer(ha, jetzt)
    t = time.time()
    meta = dict(ha.execute("SELECT metadata_id, entity_id FROM states_meta"))
    schritte["states_meta"] = time.time() - t
    _schritt_fertig("states_meta", 1, schritte["states_meta"])

    t = time.time()
    st_tage = _tage(ha, "states", "last_updated_ts", abschnitte, "states_tage")
    schritte["states_tage"] = time.time() - t
    _schritt_fertig("states_tage", 2, schritte["states_tage"])

    # Zuwachs je Tag = Mittel der 7 vollen Kalendertage vor heute (fest ÷ 7, auch bei jüngeren
    # Entitäten), aus den Tageszeilen statt einer eigenen Abfrage der letzten 24 h. Feldname rows_24h bleibt.
    t = time.time()
    summe7 = {}
    for mid, tag, n, _mn, _mx in st_tage:
        if heute - 7 <= tag < heute:
            summe7[mid] = summe7.get(mid, 0) + n
    st_24h = {mid: round(n / 7) for mid, n in summe7.items()}
    schritte["states_24h"] = time.time() - t
    _schritt_fertig("states_24h", 3, schritte["states_24h"])

    t = time.time()
    lts_meta = ha.execute("SELECT id, statistic_id, source FROM statistics_meta").fetchall()
    lts_summe = {sid for (sid,) in ha.execute("SELECT statistic_id FROM statistics_meta WHERE has_sum")}   # Zähler
    # mit exaktem erstem und letztem start_ts je Tag
    lts_tage = _tage(ha, "statistics", "start_ts", abschnitte, "statistics")
    schritte["statistics"] = time.time() - t
    _schritt_fertig("statistics", 4, schritte["statistics"])

    t = time.time()
    kurz_tage = _tage(ha, "statistics_short_term", "start_ts", abschnitte, "statistics_short_term")
    schritte["statistics_short_term"] = time.time() - t
    _schritt_fertig("statistics_short_term", 5, schritte["statistics_short_term"])

    t = time.time()
    events_7d = ha.execute("SELECT COUNT(*) FROM events WHERE time_fired_ts >= ?", (jetzt - 7 * TAG,)).fetchone()[0]
    ev_tage = ha.execute(
        f"SELECT t.event_type, {tag_sql('e.time_fired_ts', abschnitte)}, COUNT(*) FROM events e "
        "JOIN event_types t ON e.event_type_id = t.event_type_id GROUP BY 1, 2").fetchall()
    schritte["events"] = time.time() - t
    _schritt_fertig("events", 6, schritte["events"])

    # Tagesstand der Tabellen für den Reiter Dashboard; die großen Zeilenzahlen kommen aus den Tageszahlen oben
    t = time.time()
    if struktur_pfad:
        try:
            struktur.erfasse(ha, struktur_pfad,
                             zeilen={"states": sum(r[2] for r in st_tage), "statistics": sum(r[2] for r in lts_tage),
                                     "statistics_short_term": sum(r[2] for r in kurz_tage), "events": sum(r[2] for r in ev_tage)},
                             extra={"kurz_ids": len({r[0] for r in kurz_tage}), "lts_ids": len({r[0] for r in lts_tage})},
                             monate=zuwachs_monate, tag=heute)   # Tag des Analysestarts
        except Exception:  # noqa: BLE001 – Zusatzanzeige, die Analyse soll trotzdem fertig werden
            _LOG.exception("Struktur der Datenbank konnte nicht erfasst werden")
    schritte["struktur"] = time.time() - t
    _schritt_fertig("struktur", 7, schritte["struktur"])
    ha.close()

    # Aggregation pro Entität
    info = {}
    for mid, tag, n, mn, mx in st_tage:
        i = info.setdefault(mid, [0, mn, mx])
        i[0] += n
        i[1] = min(i[1], mn)
        i[2] = max(i[2], mx)

    lts_id_von = {sid: lid for lid, sid, _src in lts_meta}
    lts_sum, kurz_sum = {}, {}
    lts_first, lts_last, kurz_first, kurz_last = {}, {}, {}, {}
    for lid, tag, n, mn, mx in lts_tage:          # exakte Zeitstempel statt Tagesbeginn
        lts_sum[lid] = lts_sum.get(lid, 0) + n
        lts_first[lid] = min(lts_first.get(lid, mn), mn)
        lts_last[lid] = max(lts_last.get(lid, mx), mx)
    for lid, tag, n, mn, mx in kurz_tage:
        kurz_sum[lid] = kurz_sum.get(lid, 0) + n
        kurz_first[lid] = min(kurz_first.get(lid, mn), mn)
        kurz_last[lid] = max(kurz_last.get(lid, mx), mx)

    zust = {z["entity_id"]: z.get("attributes", {}) for z in zustaende}

    neu = cache_pfad + ".neu"
    if os.path.exists(neu):
        os.remove(neu)
    c = sqlite3.connect(neu)
    c.executescript(CACHE_SCHEMA)

    def status_von(eid):
        """Status in HA: aktiv / deaktiviert (Registry, abgeschaltet, ohne Zustand) / verwaist_geloescht
        (nur noch unter den gelöschten Registry-Einträgen) / verwaist (keine Spur mehr in HA)."""
        if eid in registry or eid in zust:
            return "deaktiviert" if (reg_details.get(eid) or {}).get("deaktiviert") and eid not in zust else "aktiv"
        return "verwaist_geloescht" if eid in geloescht else "verwaist"

    def zeile(mid, eid):
        n, mn, mx = info.get(mid, (0, None, None)) if mid is not None else (0, None, None)
        in_reg = eid in registry
        hat_state = eid in zust
        rd = reg_details.get(eid) or {}
        status = status_von(eid)
        a = zust.get(eid) or {"state_class": rd.get("state_class"), "device_class": rd.get("device_class"),
                              "unit_of_measurement": rd.get("unit")}                                         # ohne Zustand aus der Registry
        lid = lts_id_von.get(eid)
        h = herkunft.get(eid) or ({"art": "verwaist", "text": "verwaist, ohne Spur in der Registry", "info": ""}
                                  if status.startswith("verwaist") else {"art": "", "text": "", "info": ""})
        return (
            eid, mid, eid.split(".", 1)[0], n, mn, mx, st_24h.get(mid, 0) if mid is not None else 0,
            int(in_reg), int(hat_state), status,
            a.get("state_class") or "", a.get("device_class") or "", a.get("unit_of_measurement") or "",
            lid, lts_sum.get(lid, 0) if lid else 0,
            lts_first.get(lid), lts_last.get(lid),
            kurz_sum.get(lid, 0) if lid else 0,
            h.get("art", ""), h.get("text", ""), h.get("info", ""), h.get("device_id"),
            kurz_first.get(lid), kurz_last.get(lid), rd.get("plattform") or "")

    zeilen = [zeile(mid, eid) for mid, eid in meta.items()]
    # Statistiken (source recorder) ohne Zeile in states_meta. Gibt es die Entität in HA (Registry,
    # aktiv oder deaktiviert, oder ein Zustand), steht sie wie jede andere im Reiter Entitäten – ohne States (metadata_id NULL),
    # nur mit 5-Min- und Langzeitstatistik. Nur was es in HA nicht mehr gibt, kommt nach lts_ohne_entitaet.
    bekannte = set(meta.values())
    ohne = []
    for lid, sid, src in lts_meta:
        if src != "recorder" or sid in bekannte:
            continue
        if sid in registry or sid in zust:
            zeilen.append(zeile(None, sid))
        else:
            ohne.append((sid, src, lts_sum.get(lid, 0), 0, status_von(sid), kurz_sum.get(lid, 0), int(sid in lts_summe)))
    c.executemany("INSERT INTO entitaet VALUES (" + ",".join("?" * 25) + ")", zeilen)
    c.executemany("INSERT INTO st_tage VALUES (?,?,?)", ((m, t_, n) for m, t_, n, _a, _b in st_tage))
    c.executemany("INSERT INTO lts_tage VALUES (?,?,?)", ((m, t_, n) for m, t_, n, _a, _b in lts_tage))
    c.executemany("INSERT INTO kurz_tage VALUES (?,?,?)", ((m, t_, n) for m, t_, n, _a, _b in kurz_tage))

    c.executemany("INSERT INTO lts_ohne_entitaet VALUES (?,?,?,?,?,?,?)", ohne)
    c.executemany("INSERT OR REPLACE INTO ev_tage VALUES (?,?,?)", ev_tage)

    dauer = time.time() - start
    werte = {
        "analyse_zeit": jetzt, "analyse_dauer_s": round(dauer, 1), "heute_tag": heute,
        "db_bytes": db_belegt_bytes(db_pfad), "purge_keep_days": purge_keep_days,
        "events_pro_tag": round(events_7d / 7), "entitaeten": len(zeilen), "cache_version": CACHE_VERSION,
        "schritte": json.dumps({k: round(v, 1) for k, v in schritte.items()}),
    }
    c.executemany("INSERT INTO info VALUES (?,?)", ((k, str(v)) for k, v in werte.items()))
    c.commit()
    c.close()
    _ersetze_datei(neu, cache_pfad)
    _LOG.info("Analyse fertig in %.1f s: %s", dauer, werte["schritte"])
    if zuwachs_pfad:
        try:
            zuwachs.fortschreiben(zuwachs_pfad, cache_pfad, db_pfad, meta, heute,
                                  zuwachs.ZUWACHS_MONATE if zuwachs_monate is None else zuwachs_monate)
        except Exception:  # noqa: BLE001 – Zusatzstatistik, die Analyse ist bereits fertig
            _LOG.exception("Zuwachs-Statistik konnte nicht fortgeschrieben werden")
    if bestand_pfad:
        try:
            bestand.erfasse(bestand_pfad, cache_pfad, os.path.join(os.path.dirname(cache_pfad), "attribute.db"), zuwachs_pfad, heute,
                            zuwachs.ZUWACHS_MONATE if zuwachs_monate is None else zuwachs_monate)
        except Exception:  # noqa: BLE001 – Zusatzstatistik, die Analyse ist bereits fertig
            _LOG.exception("Bestand konnte nicht erfasst werden")
    return werte


def _basis_pfad(attr_pfad):
    """Arbeitsdatei des letzten fertigen Laufs, solange ein neuer vollständiger Lauf noch nicht fertig ist."""
    return _attr_job_path(attr_pfad) + ".basis"


def attribut_voll_zeit(attr_pfad):
    """Beginn des letzten vollständigen Laufs, auf dem ein inkrementeller aufsetzen kann; sonst None."""
    return _voll_zeit(_attr_job_path(attr_pfad)) or _voll_zeit(_basis_pfad(attr_pfad))


def _voll_zeit(pfad):
    if not os.path.exists(pfad):
        return None
    try:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True, timeout=5)
        try:
            job = con.execute("SELECT status, phase, started, error_code FROM job WHERE id=1").fetchone()
            if not job or (job[0] != "complete" and not (job[1] in ("neu", "alt") and _fortsetzbar(job[0], job[3]))):
                return None
            hat = con.execute("SELECT 1 FROM sqlite_master WHERE name='stand'").fetchone()
            r = con.execute("SELECT voll_zeit FROM stand WHERE id=1").fetchone() if hat else None
            return r[0] if r else job[2]
        finally:
            con.close()
    except sqlite3.Error:
        return None


def attribut_entfernt_vermerken(attr_pfad, eintraege):
    """Von der App gelöschte Attributzeilen [(metadata_id, erster behaltener Tag)] für den nächsten inkrementellen Lauf."""
    for pfad in (_attr_job_path(attr_pfad), _basis_pfad(attr_pfad)):
        if not eintraege or not os.path.exists(pfad):
            continue
        con = sqlite3.connect(pfad, timeout=30)
        try:
            con.executescript(attr_inkrementell.SCHEMA)
            con.executemany("INSERT INTO entfernt VALUES (?,?)", eintraege)
            con.commit()
        finally:
            con.close()


def _attr_basis_wechseln(attr_pfad, *, voll, neu_beginnen, verwerfen):
    """Vor dem Lauf die Arbeitsdatei wählen: Ein neuer vollständiger Lauf legt den fertigen Stand beiseite, statt ihn zu
    leeren; „nur neue Daten“ holt ihn zurück, wenn der vollständige Lauf nicht fertig geworden ist."""
    pfad, basis = _attr_job_path(attr_pfad), _basis_pfad(attr_pfad)
    job = None
    if os.path.exists(pfad):
        con = sqlite3.connect(pfad, timeout=30)
        try:
            job = con.execute("SELECT status, phase, error_code FROM job WHERE id=1").fetchone()
        except sqlite3.Error:
            pass
        finally:
            con.close()
    offen = bool(job and _fortsetzbar(job[0], job[2]))
    tragfaehig = bool(job and (job[0] == "complete" or (job[1] in ("neu", "alt") and offen)))
    if voll:
        if tragfaehig and (neu_beginnen or not offen or job[1] in ("neu", "alt")):
            os.replace(pfad, basis)
        elif job and neu_beginnen:
            os.remove(pfad)
    elif os.path.exists(basis) and not tragfaehig and (verwerfen or not offen):
        os.replace(basis, pfad)


def attribut_analyse(db_pfad, attr_pfad, *, budget_s=None, abbruch_event=None, mode="attribute", voll=True,
                     neu_beginnen=False, teil_verwerfen=False):
    """Attribut-Volumen pro Entität und Tag (erste/letzte Verwendung je Attributzeile).

    Liest die Recorder-DB strikt lesend in wiederaufnehmbaren state_id-Seiten. Aggregationen
    und Cursor liegen in einer app-eigenen SQLite-Datei neben dem Attributcache.
    """
    if not _ATTR_LOCK.acquire(blocking=False):
        raise RuntimeError("Attribut-Analyse läuft bereits")
    start = time.time()
    checkpoint_path = _attr_job_path(attr_pfad)
    neu = attr_pfad + ".neu"
    abbruch_event = abbruch_event or threading.Event()
    ha = None
    c = None
    try:
        ha = oeffne_ha_db(db_pfad)
        fingerprint = _attr_fingerprint(db_pfad)
        _attr_basis_wechseln(attr_pfad, voll=voll, neu_beginnen=neu_beginnen, verwerfen=teil_verwerfen)
        c = sqlite3.connect(checkpoint_path, timeout=30)
        c.executescript(_ATTR_JOB_SCHEMA)
        c.executescript(attr_inkrementell.SCHEMA)
        c.row_factory = sqlite3.Row
        row = c.execute("SELECT * FROM job WHERE id = 1").fetchone()
        passt = bool(row and row["fingerprint"] == fingerprint)
        resume = bool(passt and not neu_beginnen and _fortsetzbar(row["status"], row["error_code"])
                      and not (voll and row["phase"] in ("neu", "alt")))   # „vollständig“ ersetzt einen offenen Teil-Lauf
        # Aufsetzen nur auf einem fertigen Lauf derselben Datenbank; ist die höchste state_id kleiner, wurde sie ersetzt
        hoechste = None
        if not voll and not resume and passt and row["status"] == "complete":
            hoechste = ha.execute("SELECT MAX(state_id) FROM states").fetchone()[0] or 0
        inkrementell = hoechste is not None and hoechste >= row["high_state"]
        if inkrementell:
            c.execute(f"CREATE INDEX IF NOT EXISTS {attr_inkrementell.INDEX} ON attr_groups(metadata_id, last_ts)")
            c.execute("INSERT OR IGNORE INTO stand VALUES (1, ?)", (row["started"],))
            alte = json.loads(row["offsets"])
            high_entity = ha.execute("SELECT MAX(metadata_id) FROM states_meta").fetchone()[0] or 0
            if os.path.exists(neu):
                os.remove(neu)
            c.execute("UPDATE job SET run_id=?, status='running', phase='neu', mode=?, high_state=?, state_cursor=?, state_rows=0, "
                      "state_pages=0, high_entity=?, entity_cursor=0, entity_rows=0, group_mid=?, group_rows=0, group_total=0, "
                      "output_cursor=0, output_rows=0, offsets=?, chunk_size=?, started=?, heartbeat=?, resume_count=0, error_code=NULL",
                      (uuid.uuid4().hex, mode, hoechste, row["high_state"], high_entity, row["high_state"],
                       json.dumps(versatz_abschnitte(alte[0][0], time.time())), ATTR_SEITEN, time.time(), time.time()))
            c.commit()
            _LOG.info("Attribut-Analyse gestartet (nur neue Daten)")
        elif resume:
            state = dict(row)
            if state["phase"] == "publish":
                if os.path.exists(attr_pfad):
                    try:
                        with sqlite3.connect(f"file:{attr_pfad}?mode=ro", uri=True) as existing:
                            info = dict(existing.execute("SELECT schluessel, wert FROM info"))
                        if info.get("analyse_run_id") == state["run_id"]:
                            c.execute("UPDATE job SET status='complete', heartbeat=? WHERE id=1", (time.time(),))
                            c.commit()
                            return {"status": "complete", "dauer_s": round(time.time() - state["started"], 1),
                                    "zuordnungen": c.execute("SELECT COUNT(*) FROM attr_groups").fetchone()[0],
                                    "resume_count": state["resume_count"]}
                    except sqlite3.Error:
                        pass
            if state["phase"] in ("save", "publish") and not os.path.exists(neu):
                with sqlite3.connect(neu) as output:
                    output.executescript(ATTR_SCHEMA)
                c.execute("UPDATE job SET phase='save', output_cursor=0, output_rows=0 WHERE id=1")
                c.commit()
            resume_count = state["resume_count"] + 1
            c.execute("UPDATE job SET status='running', heartbeat=?, resume_count=?, error_code=NULL WHERE id=1",
                      (time.time(), resume_count))
            c.commit()
            _LOG.info("Attribut-Analyse wird ab Checkpoint fortgesetzt (Resume %d)", resume_count)
        else:
            c.executescript("DELETE FROM attr_groups; DELETE FROM attr_usage; DELETE FROM latest; DELETE FROM aggregate;")
            c.executescript(f"DROP INDEX IF EXISTS {attr_inkrementell.INDEX}; DELETE FROM stand; DELETE FROM entfernt;")
            if os.path.exists(neu):
                os.remove(neu)
            high_state = ha.execute("SELECT MAX(state_id) FROM states").fetchone()[0] or 0
            high_entity = ha.execute("SELECT MAX(metadata_id) FROM states_meta").fetchone()[0] or 0
            abschnitte = _abschnitte_fuer(ha, time.time())
            initial = (uuid.uuid4().hex, fingerprint, "running", "states", mode, high_state, 0, 0, 0,
                       high_entity, 0, 0, 0, 0, 0, 0, 0, 0, json.dumps(abschnitte), ATTR_SEITEN,
                       time.time(), time.time(), 0)
            c.execute("INSERT OR REPLACE INTO job VALUES (1," + ",".join("?" for _ in initial) + ",NULL)", initial)
            c.commit()
            _LOG.info("Attribut-Analyse gestartet; Seitenlimit %d", ATTR_SEITEN)
        abschnitte = json.loads(c.execute("SELECT offsets FROM job WHERE id=1").fetchone()[0])
        rechner = attr_inkrementell.Rechner(c, lambda ts: _attr_tag(ts, abschnitte))

        def speichern(phase=None, **werte):
            if phase is not None:
                werte["phase"] = phase
            werte["heartbeat"] = time.time()
            if werte:
                set_sql = ", ".join(f"{key}=?" for key in werte)
                c.execute(f"UPDATE job SET {set_sql} WHERE id=1", tuple(werte.values()))
                c.commit()
            status = dict(c.execute("SELECT * FROM job WHERE id=1").fetchone())
            FORTSCHRITT.clear()
            FORTSCHRITT.update(
                art="attribute", status=status["status"], schritt=_ATTR_PHASE.get(status["phase"], status["phase"]),
                phase=status["phase"], zeilen=status["state_rows"], seiten=status["state_pages"],
                cursor=status["state_cursor"], limit=status["high_state"], entities=status["entity_rows"],
                entity_cursor=status["entity_cursor"], entity_limit=status["high_entity"],
                gruppen=status["group_rows"], gruppen_gesamt=status["group_total"],
                output=status["output_rows"], resume_count=status["resume_count"],
                heartbeat=status["heartbeat"], run_id=status["run_id"])
            return status

        def pause_or_abort():
            if abbruch_event.is_set():
                c.execute("UPDATE job SET status='aborted', heartbeat=? WHERE id=1", (time.time(),))
                c.commit()
                speichern()
                raise AttributeAnalysisAborted()
            if budget_s is not None and time.time() - start >= budget_s:
                c.execute("UPDATE job SET status='paused', heartbeat=? WHERE id=1", (time.time(),))
                c.commit()
                speichern()
                return True
            return False

        while True:
            state = speichern()
            phase = state["phase"]
            if phase == "states":
                rows = _attr_query(ha,
                    "SELECT s.state_id, s.metadata_id, s.last_updated_ts, LENGTH(a.shared_attrs), s.attributes_id "
                    "FROM states s LEFT JOIN state_attributes a ON a.attributes_id=s.attributes_id "
                    "WHERE s.state_id > ? AND s.state_id <= ? ORDER BY s.state_id LIMIT ?",
                    (state["state_cursor"], state["high_state"], state["chunk_size"])).fetchall()
                if not rows:
                    speichern("entities")
                    continue
                c.execute("BEGIN")
                for _sid, mid, ts, size, aid in rows:
                    if aid is None:
                        continue
                    group_mid = -1 if mid is None else mid
                    c.execute("""INSERT INTO attr_groups VALUES (?,?,?,?,?)
                        ON CONFLICT(attributes_id, metadata_id) DO UPDATE SET
                        first_ts=MIN(first_ts, excluded.first_ts), last_ts=MAX(last_ts, excluded.last_ts)""",
                        (aid, group_mid, ts or 0, ts or 0, size or 0))
                c.execute("UPDATE job SET state_cursor=?, state_rows=state_rows+?, state_pages=state_pages+1, heartbeat=? WHERE id=1",
                          (rows[-1][0], len(rows), time.time()))
                c.commit()
                if pause_or_abort():
                    return {"status": "paused"}
                continue

            if phase == "neu":
                rows = _attr_query(ha,
                    "SELECT s.state_id, s.metadata_id, s.last_updated_ts, LENGTH(a.shared_attrs), s.attributes_id "
                    "FROM states s LEFT JOIN state_attributes a ON a.attributes_id=s.attributes_id "
                    "WHERE s.state_id > ? AND s.state_id <= ? ORDER BY s.state_id LIMIT ?",
                    (state["state_cursor"], state["high_state"], state["chunk_size"])).fetchall()
                if not rows:
                    speichern("alt", entity_cursor=0, entity_rows=0)
                    continue
                c.execute("BEGIN")
                rechner.seite(rows)
                c.execute("UPDATE job SET state_cursor=?, state_rows=state_rows+?, state_pages=state_pages+1, heartbeat=? WHERE id=1",
                          (rows[-1][0], len(rows), time.time()))
                c.commit()
                if pause_or_abort():
                    return {"status": "paused"}
                continue

            if phase == "alt":
                mids = attr_inkrementell.naechste_entitaeten(c, state["entity_cursor"])
                if not mids:
                    speichern("save", group_total=c.execute("SELECT COUNT(*) FROM aggregate WHERE zeilen > 0").fetchone()[0],
                              output_cursor=0, output_rows=0)
                    if os.path.exists(neu):
                        os.remove(neu)
                    with sqlite3.connect(neu) as output:
                        output.executescript(ATTR_SCHEMA)
                    continue
                aeltester = attr_inkrementell.aelteste(lambda sql, werte: _attr_query(ha, sql, werte), mids)
                c.execute("BEGIN")
                rechner.abgleich(mids, aeltester, state["chunk_size"])
                c.execute("UPDATE job SET entity_cursor=?, entity_rows=entity_rows+?, heartbeat=? WHERE id=1",
                          (mids[-1], len(mids), time.time()))
                c.commit()
                if pause_or_abort():
                    return {"status": "paused"}
                continue

            if phase == "entities":
                rows = _attr_query(ha,
                    "SELECT metadata_id FROM states_meta WHERE metadata_id > ? AND metadata_id <= ? "
                    "ORDER BY metadata_id LIMIT ?", (state["entity_cursor"], state["high_entity"], state["chunk_size"])).fetchall()
                if not rows:
                    total = c.execute("SELECT COUNT(*) FROM attr_groups").fetchone()[0]
                    speichern("aggregate", group_total=total, group_aid=0, group_mid=0, group_rows=0)
                    continue
                mids = [row[0] for row in rows]
                newest = _neueste_attribute(ha, mids, state["high_state"])
                c.execute("BEGIN")
                c.executemany("INSERT OR REPLACE INTO latest VALUES (?,?)", newest)
                c.execute("UPDATE job SET entity_cursor=?, entity_rows=entity_rows+?, heartbeat=? WHERE id=1",
                          (mids[-1], len(mids), time.time()))
                c.commit()
                if pause_or_abort():
                    return {"status": "paused"}
                continue

            if phase in ("aggregate", "free"):
                rows = c.execute(
                    "SELECT attributes_id, metadata_id, first_ts, last_ts, bytes FROM attr_groups "
                    # Row-Value-Vergleich: SQLite springt damit im Primärschlüssel direkt zum Cursor. Die frühere
                    # OR-Form las den Index bei jeder Seite von vorn (bei Millionen Zuordnungen quadratischer Aufwand).
                    "WHERE (attributes_id, metadata_id) > (?, ?) "
                    "ORDER BY attributes_id, metadata_id LIMIT ?",
                    (state["group_aid"], state["group_mid"], state["chunk_size"])).fetchall()
                if not rows:
                    if phase == "aggregate":
                        speichern("free", group_aid=0, group_mid=0, group_rows=0)
                    else:
                        speichern("save", group_total=c.execute("SELECT COUNT(*) FROM aggregate").fetchone()[0],
                                  output_cursor=0, output_rows=0)
                        if os.path.exists(neu):
                            os.remove(neu)
                        with sqlite3.connect(neu) as output:
                            output.executescript(ATTR_SCHEMA)
                    continue
                c.execute("BEGIN")
                for aid, mid, first_ts, last_ts, size in rows:
                    if phase == "aggregate":
                        for art, ts in (("erst", first_ts), ("letzt", last_ts)):
                            tag = _attr_tag(ts, abschnitte)
                            c.execute("""INSERT INTO aggregate(metadata_id,tag,art,zeilen,bytes) VALUES (?,?,?,1,?)
                                ON CONFLICT(metadata_id,tag,art) DO UPDATE SET
                                zeilen=zeilen+1, bytes=bytes+excluded.bytes""", (mid, tag, art, size))
                        c.execute("""INSERT INTO attr_usage VALUES (?,1)
                            ON CONFLICT(attributes_id) DO UPDATE SET users=users+1""", (aid,))
                    else:
                        usage = c.execute("SELECT users FROM attr_usage WHERE attributes_id=?", (aid,)).fetchone()
                        latest = c.execute("SELECT attributes_id FROM latest WHERE metadata_id=?", (mid,)).fetchone()
                        if usage and usage[0] == 1 and (not latest or latest[0] != aid):
                            tag = _attr_tag(last_ts, abschnitte)
                            c.execute("""INSERT INTO aggregate(metadata_id,tag,art,zeilen,bytes) VALUES (?,?,'frei',1,?)
                                ON CONFLICT(metadata_id,tag,art) DO UPDATE SET
                                zeilen=zeilen+1, bytes=bytes+excluded.bytes""", (mid, tag, size))
                last_aid, last_mid = rows[-1][0], rows[-1][1]
                c.execute("UPDATE job SET group_aid=?, group_mid=?, group_rows=group_rows+?, heartbeat=? WHERE id=1",
                          (last_aid, last_mid, len(rows), time.time()))
                c.commit()
                if pause_or_abort():
                    return {"status": "paused"}
                continue

            if phase == "save":
                rows = c.execute(
                    "SELECT aggregate_id, metadata_id, tag, art, zeilen, bytes FROM aggregate "
                    "WHERE aggregate_id > ? AND zeilen > 0 ORDER BY aggregate_id LIMIT ?",
                    (state["output_cursor"], state["chunk_size"])).fetchall()
                if not rows:
                    dauer = time.time() - state["started"]
                    # Ohne Eintrag war es ein vollständiger Lauf
                    c.execute("INSERT OR IGNORE INTO stand VALUES (1, ?)", (state["started"],))
                    voll_zeit = c.execute("SELECT voll_zeit FROM stand WHERE id=1").fetchone()[0]
                    c.commit()
                    with sqlite3.connect(neu) as output:
                        output.executemany("INSERT OR REPLACE INTO info VALUES (?,?)", [
                            ("voll_zeit", str(voll_zeit)),
                            ("analyse_zeit", str(time.time())), ("analyse_dauer_s", str(round(dauer, 1))),
                            ("zuordnungen", str(c.execute("SELECT COUNT(*) FROM attr_groups").fetchone()[0])),
                            ("mit_frei", "1"),
                            ("analyse_run_id", state["run_id"])])
                    speichern("publish")
                    continue
                with sqlite3.connect(neu) as output:
                    output.executemany("INSERT OR REPLACE INTO attr_tage VALUES (?,?,?,?,?)",
                               ((None if r[1] == -1 else r[1], r[2], r[3], r[4], r[5]) for r in rows))
                c.execute("UPDATE job SET output_cursor=?, output_rows=output_rows+?, heartbeat=? WHERE id=1",
                          (rows[-1][0], len(rows), time.time()))
                c.commit()
                if pause_or_abort():
                    return {"status": "paused"}
                continue

            if phase == "publish":
                _ersetze_datei(neu, attr_pfad)
                speichern(status="complete", error_code=None)
                if os.path.exists(_basis_pfad(attr_pfad)):
                    os.remove(_basis_pfad(attr_pfad))
                dauer = time.time() - state["started"]
                _LOG.info("Attribut-Analyse fertig in %.1f s (%d Zuordnungen, Resume %d)",
                          dauer, c.execute("SELECT COUNT(*) FROM attr_groups").fetchone()[0], state["resume_count"])
                return {"status": "complete", "dauer_s": round(dauer, 1),
                        "zuordnungen": c.execute("SELECT COUNT(*) FROM attr_groups").fetchone()[0],
                        "resume_count": state["resume_count"]}

            raise RuntimeError("Ungültiger Attribut-Analyse-Checkpoint")
    except AttributeAnalysisAborted:
        return {"status": "aborted"}
    except Exception as error:
        if c is not None:
            c.rollback()   # eine halbe Seite darf ohne ihren Cursor nicht gespeichert werden
            c.execute("UPDATE job SET status='failed', heartbeat=?, error_code=? WHERE id=1",
                      (time.time(), type(error).__name__[:80]))
            c.commit()
        raise
    finally:
        if c is not None:
            c.close()
        if ha is not None:
            ha.close()
        _ATTR_LOCK.release()


if __name__ == "__main__":
    import argparse
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--db", required=True)
    p.add_argument("--cache", required=True)
    p.add_argument("--registry", required=True)
    p.add_argument("--states", required=True, help="JSON-Datei mit /api/states")
    p.add_argument("--config", default="/homeassistant/configuration.yaml")
    p.add_argument("--attribute", help="Pfad für den Attribut-Cache (startet die schwere Attribut-Analyse)")
    arg = p.parse_args()
    import herkunft as hk
    reg, gel = lies_registry(arg.registry)
    with open(arg.states, encoding="utf-8") as f:
        zs = json.load(f)
    hku = hk.ermittle(os.path.dirname(arg.config), zs)
    print(json.dumps(analyse(arg.db, arg.cache, zs, reg, gel, lies_purge_keep_days(arg.config), hku), indent=1))
    if arg.attribute:
        print(json.dumps(attribut_analyse(arg.db, arg.attribute), indent=1))
