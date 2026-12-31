"""Einfache Ansicht: Checkliste „Dein nächster Schritt“, Vorlagen und Klartext zum Löschen.

Alle Zahlen kommen aus dem Probelauf bzw. dem Löschplan der App – hier wird nur zusammengefasst, nichts geschätzt.
Nichts in diesem Modul löscht Daten oder schaltet das Löschen frei.
"""
import copy
import hashlib
import json
import os
import time

import regeln as rg

# „Wie lange möchtest du Details sehen?“ – Tage für die Auffangregel HA:standard. Die Stundenwerte bleiben in jeder Vorlage.
PROFILE = {"vorsichtig": 365, "ausgewogen": 90, "sparsam": 30}
VORGABE = "vorsichtig"
# Ab hier gilt eine Datenbank als groß: Analyse und Löschen dauern dann voraussichtlich Stunden (Erfahrungswerte, keine Messung)
GROSS_ZEILEN = 50_000_000
GROSS_BYTES = 10_000_000_000
BACKUP_GUELTIG_S = 7 * 86400
ANALYSE_FRISCH_S = 26 * 3600
SCHRITTE = ("datenbank", "analyse", "regeln", "backup", "probelauf", "freigabe")
BESTAETIGBAR = ("regeln", "backup", "probelauf")


def vorlage_regeln(daten, profil):
    """Regelwerk mit der Vorlage: nur HA:standard wird aktiv und bekommt die Tage des Profils; Stundenwerte unbegrenzt.
    Alle anderen Regeln bleiben unverändert (sie gehen HA:standard vor). Speichert nichts."""
    tage = PROFILE[profil]
    neu = copy.deepcopy(daten)
    rest = [r for r in neu.get("regeln") or [] if r.get("id") != rg.HA_STANDARD_ID]
    neu["regeln"] = [*rest, rg.ha_standard(f"{tage}d", True, "unbegrenzt")]
    return rg.normalisiere(neu)


def wirkung(pl):
    """Was die Regeln eines Probelaufs bewirken: je Regel, die kürzer aufbewahrt als der Recorder (purge_keep_days),
    die Zahl der Entitäten und die Zeilen, die jetzt wegfielen. Geschützte Entitäten fallen nie darunter."""
    pkd = int(pl["stand"]["purge_keep_days"])
    gruppen = {}

    def gruppe(art, rid, tage):
        return gruppen.setdefault((art, rid, tage), {"art": art, "regel": rid, "tage": tage, "entitaeten": 0, "zeilen": 0,
                                                     "ohne_eigene_regel": rid == rg.HA_STANDARD_ID})

    for e in pl.get("entitaeten") or []:
        if e.get("schutz"):
            continue
        werte, weg = e.get("werte") or {}, e.get("loeschbar") or {}
        k = werte.get("kurzzeit") or {}
        if k.get("regel") and k.get("tage") is not None and k["tage"] < pkd:
            g = gruppe("einzel", k["regel"], k["tage"])
            g["entitaeten"] += 1
            g["zeilen"] += (weg.get("states") or 0)
            if weg.get("kurz"):
                f = gruppe("fuenfmin", k["regel"], k["tage"])
                f["entitaeten"] += 1
                f["zeilen"] += weg["kurz"]
        lz = werte.get("langzeit") or {}
        if lz.get("regel") and lz.get("tage") is not None and weg.get("lts"):
            g = gruppe("stunden", lz["regel"], lz["tage"])
            g["entitaeten"] += 1
            g["zeilen"] += weg["lts"]
    for ev in pl.get("events") or []:    # HA:standard gilt auch für Ereignisse
        if ev.get("regel") and ev["wert"] != "global" and ev["tage"] < pkd and ev["loeschbar"]:
            g = gruppe("events", ev["regel"], ev["tage"])
            g["entitaeten"] += 1
            g["zeilen"] += ev["loeschbar"]
    liste = sorted(gruppen.values(), key=lambda g: (("einzel", "fuenfmin", "stunden", "events").index(g["art"]), not g["ohne_eigene_regel"], g["regel"]))
    return {"pkd": pkd, "gruppen": liste,
            "zeilen": {a: sum(g["zeilen"] for g in liste if g["art"] == a) for a in ("einzel", "fuenfmin", "stunden", "events")}}


def klartext_plan(p):
    """Die Sätze zum Löschplan: was genau dieser Lauf löscht, je Datenart und Regel (dieselben Zahlen wie im Plan)."""
    gruppen = {}

    def add(art, rid, tage, zeilen):
        g = gruppen.setdefault((art, rid, tage), {"art": art, "regel": rid, "tage": tage, "entitaeten": 0, "zeilen": 0,
                                                  "ohne_eigene_regel": rid == rg.HA_STANDARD_ID})
        g["entitaeten"] += 1
        g["zeilen"] += zeilen

    for c in p.get("entitaeten") or []:
        if c.get("keep_days") is not None and c.get("zeilen"):
            add("einzel", c["regel"], c["keep_days"], c["zeilen"])   # Grenze dieses Laufs (bei „teilweise“ älter)
    arten = {"kurz": "fuenfmin", "lts": "stunden", "events": "events", "attr": "attribute"}
    for a in (p.get("auftraege_b") or []) if p.get("stufe_b") else []:
        if a["art"] in arten and a.get("zeilen_lauf"):
            add(arten[a["art"]], a["regel"], a.get("keep_days"), a["zeilen_lauf"])
    reihe = ("einzel", "fuenfmin", "stunden", "events", "attribute")
    return {"pkd": int(p["purge_keep_days"]),
            "gruppen": sorted(gruppen.values(), key=lambda g: (reihe.index(g["art"]), not g["ohne_eigene_regel"], g["regel"]))}


def kuerzer_als_recorder(regel, pkd):
    """Tage der Kurzzeit einer Regel, wenn sie kürzer ist als purge_keep_days, sonst None."""
    w = regel.get("kurzzeit")
    if not w or w == "global" or not pkd:
        return None
    tage = 0 if w == "keine" else rg.in_tagen(w)
    return tage if tage < int(pkd) else None


def fingerabdruck(daten):
    return hashlib.sha1((rg.fingerabdruck(daten) or "").encode()).hexdigest()[:16]


def lies_merker(pfad):
    try:
        with open(pfad, encoding="utf-8") as f:
            m = json.load(f)
        return m if isinstance(m, dict) else {}
    except (OSError, ValueError):
        return {}


def bestaetige(pfad, schritt, fp, jetzt=None):
    """Merkt eine Bestätigung des Nutzers samt Stand der Regeln."""
    if schritt not in BESTAETIGBAR:
        raise ValueError(f"Unbekannter Schritt: {schritt}")
    m = lies_merker(pfad)
    m[schritt] = {"zeit": time.time() if jetzt is None else jetzt, "regeln": fp}
    tmp = pfad + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(m, f)
    os.replace(tmp, pfad)
    return m


def checkliste(datenbank_ok, analyse_zeit, analyse_laeuft, merker, fp, freigegeben, jetzt=None):
    """Zustand der sechs Schritte und der erste offene (None = alles erledigt).

    Regeln und Probelauf gelten nur für den bestätigten Regelstand; ein Backup zählt höchstens sieben Tage.
    Die Checkliste führt nur – sie sperrt und entsperrt nichts."""
    jetzt = time.time() if jetzt is None else jetzt

    def gilt(schritt, mit_regeln):
        m = merker.get(schritt) or {}
        if not m.get("zeit"):
            return False
        return m.get("regeln") == fp if mit_regeln else jetzt - float(m["zeit"]) <= BACKUP_GUELTIG_S

    analyse = bool(analyse_zeit) and not analyse_laeuft and jetzt - float(analyse_zeit) <= ANALYSE_FRISCH_S
    fertig = {"datenbank": bool(datenbank_ok or analyse_zeit), "analyse": analyse, "regeln": gilt("regeln", True),
              "backup": gilt("backup", False), "probelauf": gilt("probelauf", True), "freigabe": bool(freigegeben)}
    offen = next((s for s in SCHRITTE if not fertig[s]), None)
    return {"schritte": [{"id": s, "fertig": fertig[s]} for s in SCHRITTE], "naechster": offen}


def umfang(zeilen, bytes_, dauer_s=None):
    """Größe der Datenbank für den Hinweis vor Analyse und Löschen."""
    gross = (zeilen or 0) >= GROSS_ZEILEN or (bytes_ or 0) >= GROSS_BYTES or (dauer_s or 0) >= 3600
    return {"gross": gross, "zeilen": zeilen, "bytes": bytes_, "dauer_s": dauer_s, "grenze_zeilen": GROSS_ZEILEN, "grenze_bytes": GROSS_BYTES}
