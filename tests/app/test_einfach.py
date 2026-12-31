"""Einfache Ansicht: Vorlagen, Klartext-Zahlen, Checkliste und Bestätigungspflicht."""
import asyncio
import json
import sqlite3
from types import SimpleNamespace

import pytest

import einfach
import probelauf
import regeln as rg

HEUTE = probelauf.heute_lokal()


def _cache(tmp_path, pkd=365):
    """Zwei Entitäten mit je 10 States je Tag für 0..399 Tage alt; eine hat 2 Stundenwerte je Tag."""
    pfad = str(tmp_path / "cache.db")
    con = sqlite3.connect(pfad)
    con.executescript("""
        CREATE TABLE info (schluessel TEXT, wert TEXT);
        CREATE TABLE entitaet (entity_id TEXT, metadata_id INTEGER, lts_id INTEGER, domain TEXT, status TEXT, rows INTEGER,
            first_ts REAL, last_ts REAL, rows_24h REAL, state_class TEXT, device_class TEXT, unit TEXT, lts_rows INTEGER,
            lts_first_ts REAL, kurz_rows INTEGER);
        CREATE TABLE st_tage (metadata_id INTEGER, tag INTEGER, n INTEGER);
        CREATE TABLE lts_tage (lts_id INTEGER, tag INTEGER, n INTEGER);
        CREATE TABLE kurz_tage (lts_id INTEGER, tag INTEGER, n INTEGER);
        CREATE TABLE ev_tage (event_type TEXT, tag INTEGER, n INTEGER);
    """)
    con.executemany("INSERT INTO info VALUES (?,?)", [("heute_tag", str(HEUTE)), ("purge_keep_days", str(pkd)), ("analyse_zeit", "1"), ("db_bytes", "1000000")])
    for mid, eid, lid, sc in ((1, "sensor.strom", 7, "total_increasing"), (2, "switch.licht", None, "")):
        con.execute("INSERT INTO entitaet VALUES (?,?,?,?,'aktiv',4000,1,2,10,?,'','',?,1,0)",
                    (eid, mid, lid, eid.split(".")[0], sc, 800 if lid else 0))
        con.executemany("INSERT INTO st_tage VALUES (?,?,?)", [(mid, HEUTE - alt, 10) for alt in range(400)])
    con.executemany("INSERT INTO lts_tage VALUES (7,?,2)", [(HEUTE - alt,) for alt in range(400)])
    con.executemany("INSERT INTO ev_tage VALUES ('call_service',?,5)", [(HEUTE - alt,) for alt in range(400)])
    con.commit()
    con.close()
    return pfad


def _regeln(**extra):
    return rg.normalisiere({"regeln": [rg.ha_standard("10d", False)], "events": {}, **extra})


def _wirkung(tmp_path, profil):
    pl = probelauf.rechne(_cache(tmp_path), None, einfach.vorlage_regeln(_regeln(), profil))
    return einfach.wirkung(pl)


def test_default_is_cautious():
    assert einfach.VORGABE == "vorsichtig"
    assert einfach.PROFILE["vorsichtig"] > einfach.PROFILE["ausgewogen"] > einfach.PROFILE["sparsam"]


@pytest.mark.parametrize("profil", list(einfach.PROFILE))
def test_template_only_touches_ha_standard_and_keeps_hourly_values(profil):
    eigene = {"id": "R01", "typ": "glob", "muster": ["sensor.*"], "kurzzeit": "7d", "aktiv": False}
    alt = rg.normalisiere({"regeln": [eigene, rg.ha_standard("10d", False)], "events": {}})
    neu = einfach.vorlage_regeln(alt, profil)
    je = {r["id"]: r for r in neu["regeln"]}
    assert je["R01"] == alt["regeln"][0]
    assert je[rg.HA_STANDARD_ID]["aktiv"] is True
    assert je[rg.HA_STANDARD_ID]["kurzzeit"] == f"{einfach.PROFILE[profil]}d"
    assert je[rg.HA_STANDARD_ID]["langzeit"] == "unbegrenzt"
    assert alt["regeln"][1]["aktiv"] is False      # Eingabe unverändert


def test_cautious_template_deletes_nothing_when_recorder_keeps_a_year(tmp_path):
    assert _wirkung(tmp_path, "vorsichtig")["gruppen"] == []


def test_numbers_come_from_the_dry_run(tmp_path):
    w = _wirkung(tmp_path, "sparsam")
    je = {g["art"]: g for g in w["gruppen"]}
    # 30 Tage: 400 - 1 - 30 volle Tage sind älter (10 States je Tag und Entität, 5 Events je Tag)
    assert je["einzel"] == {"art": "einzel", "regel": rg.HA_STANDARD_ID, "tage": 30, "entitaeten": 2, "zeilen": 2 * 369 * 10,
                            "ohne_eigene_regel": True}
    assert je["events"]["zeilen"] == 369 * 5
    assert "stunden" not in je and w["pkd"] == 365


def test_plan_sentences_use_the_plan_numbers():
    p = {"purge_keep_days": 365, "stufe_b": True,
         "entitaeten": [{"regel": rg.HA_STANDARD_ID, "kurzzeit_tage": 10, "keep_days": 10, "zeilen": 5},
                        {"regel": rg.HA_STANDARD_ID, "kurzzeit_tage": 10, "keep_days": None, "zeilen": 0}],
         "auftraege_b": [{"art": "lts", "regel": "R01", "keep_days": 90, "zeilen_lauf": 7},
                         {"art": "kurz", "regel": "R01", "keep_days": 3, "zeilen_lauf": 0}]}
    k = einfach.klartext_plan(p)
    assert [(g["art"], g["entitaeten"], g["zeilen"]) for g in k["gruppen"]] == [("einzel", 1, 5), ("stunden", 1, 7)]
    assert einfach.klartext_plan({**p, "stufe_b": False})["gruppen"] == k["gruppen"][:1]


def test_partial_run_states_the_real_cutoff():
    p = {"purge_keep_days": 365, "entitaeten": [{"regel": "R01", "kurzzeit_tage": 10, "keep_days": 200, "zeilen": 5}]}
    assert einfach.klartext_plan(p)["gruppen"][0]["tage"] == 200


def test_shorter_than_recorder():
    assert einfach.kuerzer_als_recorder({"kurzzeit": "10d"}, 365) == 10
    assert einfach.kuerzer_als_recorder({"kurzzeit": "keine"}, 365) == 0
    assert einfach.kuerzer_als_recorder({"kurzzeit": "1j"}, 365) is None
    assert einfach.kuerzer_als_recorder({"kurzzeit": "global"}, 365) is None


def test_checklist_order_and_expiry(tmp_path):
    pfad = str(tmp_path / "einfach.json")
    jetzt = 1_000_000.0
    lage = lambda fp="a", frei=False, ana=jetzt: einfach.checkliste(True, ana, False, einfach.lies_merker(pfad), fp, frei, jetzt)
    assert einfach.checkliste(False, None, False, {}, "a", False, jetzt)["naechster"] == "datenbank"
    assert lage(ana=jetzt - 27 * 3600)["naechster"] == "analyse"
    assert lage()["naechster"] == "regeln"
    einfach.bestaetige(pfad, "regeln", "a", jetzt)
    einfach.bestaetige(pfad, "backup", "a", jetzt - 8 * 86400)
    assert lage()["naechster"] == "backup"      # zu alt
    einfach.bestaetige(pfad, "backup", "a", jetzt)
    einfach.bestaetige(pfad, "probelauf", "a", jetzt)
    assert lage()["naechster"] == "freigabe"
    assert lage(frei=True)["naechster"] is None
    assert lage(fp="b", frei=True)["naechster"] == "regeln"      # Regeln geändert: neu prüfen
    with pytest.raises(ValueError):
        einfach.bestaetige(pfad, "freigabe", "a")


def test_large_database_notice():
    assert einfach.umfang(129_000_000, None)["gross"]
    assert einfach.umfang(None, 20_000_000_000)["gross"]
    assert not einfach.umfang(1_000_000, 500_000_000)["gross"]


def test_template_needs_explicit_confirmation(tmp_path, monkeypatch):
    main = pytest.importorskip("main")
    monkeypatch.setattr(main, "REGELN", str(tmp_path / "regeln.json"))
    monkeypatch.setattr(main, "SICHERUNGEN", str(tmp_path / "sicherungen"))
    monkeypatch.setattr(main, "MERKER", str(tmp_path / "einfach.json"))
    rg.speichere(main.REGELN, _regeln())

    def ruf(body):
        async def json_():
            return body
        return asyncio.run(main.einfach_vorlage(SimpleNamespace(json=json_)))

    basis = {"profil": "sparsam", "version": main.Z.mtime(main.REGELN)}
    for body in (basis, {**basis, "bestaetigt": "true"}, {**basis, "bestaetigt": True, "profil": "x"},
                 {**basis, "bestaetigt": True, "version": 1}):
        assert ruf(body).status in (400, 409)
        assert rg.lade(main.REGELN)["regeln"][0]["aktiv"] is False
    antwort = ruf({**basis, "bestaetigt": True})
    assert antwort.status == 200 and json.loads(antwort.text)["sicherung"].startswith("regeln_")
    assert rg.lade(main.REGELN)["regeln"][0]["kurzzeit"] == "30d"
