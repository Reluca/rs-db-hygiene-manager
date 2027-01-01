"""Inkrementelle Attribut-Analyse liefert dasselbe wie ein vollständiger Lauf."""
import os
import random
import sqlite3
import time

import pytest

import analyse
import loeschen
import main

TAG = 86400


def _recorder(pfad):
    with sqlite3.connect(pfad) as db:
        db.executescript("""
            CREATE TABLE states (state_id INTEGER PRIMARY KEY, metadata_id INTEGER, last_updated_ts REAL, attributes_id INTEGER);
            CREATE TABLE states_meta (metadata_id INTEGER PRIMARY KEY, entity_id TEXT);
            CREATE TABLE state_attributes (attributes_id INTEGER PRIMARY KEY, shared_attrs TEXT);
            CREATE TABLE statistics (start_ts REAL);
            CREATE TABLE statistics_short_term (start_ts REAL);
            CREATE TABLE events (time_fired_ts REAL);
        """)
        db.executemany("INSERT INTO states_meta VALUES (?,?)", ((m, f"sensor.t{m}") for m in range(1, 7)))
        db.executemany("INSERT INTO state_attributes VALUES (?,?)", ((a, "x" * a) for a in range(1, 61)))


def _states(pfad, zufall, von, anzahl, start):
    """Zeit wächst mit der state_id; wenige geteilte und viele eigene Attributzeilen."""
    with sqlite3.connect(pfad) as db:
        db.executemany("INSERT INTO states VALUES (?,?,?,?)", (
            (i, mid, start + (i - von) * 3600 * 7, None if zufall.random() < 0.05 else
             zufall.choice((1, 2, 3, mid * 8 + zufall.randrange(8), zufall.randrange(1, 61))))
            for i in range(von, von + anzahl) for mid in [zufall.randrange(1, 7)]))


def _ergebnis(attr, arten=("erst", "letzt", "frei")):
    with sqlite3.connect(attr) as db:
        return sorted(r for r in db.execute("SELECT metadata_id, tag, art, zeilen, bytes FROM attr_tage") if r[2] in arten)


@pytest.mark.parametrize("seed", range(8))
def test_wie_vollstaendig(tmp_path, monkeypatch, seed):
    monkeypatch.setattr(analyse, "ATTR_SEITEN", 7)
    zufall = random.Random(seed)
    quelle, attr, ganz = str(tmp_path / "r.db"), str(tmp_path / "a.db"), str(tmp_path / "v.db")
    _recorder(quelle)
    start = time.time() - 200 * TAG
    _states(quelle, zufall, 1, 150, start)
    assert analyse.attribut_analyse(quelle, attr, voll=False)["status"] == "complete"     # ohne Vorlauf vollständig
    voll_zeit = analyse.attribut_voll_zeit(attr)

    _states(quelle, zufall, 151, 120, start + 160 * 7 * 3600)
    assert analyse.attribut_analyse(quelle, attr, voll=False)["status"] == "complete"
    assert analyse.attribut_status(attr)["state_rows"] == 120                               # nur die neuen gelesen
    analyse.attribut_analyse(quelle, ganz)
    assert _ergebnis(attr) == _ergebnis(ganz)
    assert analyse.attribut_voll_zeit(attr) == voll_zeit

    with sqlite3.connect(quelle) as db:      # alte Daten gelöscht, eine Entität ganz
        db.execute("DELETE FROM states WHERE last_updated_ts < ? OR metadata_id = 4", (start + 130 * 7 * 3600,))
    assert analyse.attribut_analyse(quelle, attr, voll=False)["status"] == "complete"
    analyse.attribut_analyse(quelle, ganz)
    assert _ergebnis(attr, ("letzt", "frei")) == _ergebnis(ganz, ("letzt", "frei"))


def test_unterbrochen_und_fortgesetzt(tmp_path, monkeypatch):
    monkeypatch.setattr(analyse, "ATTR_SEITEN", 7)
    zufall = random.Random(99)
    quelle, attr, ganz = str(tmp_path / "r.db"), str(tmp_path / "a.db"), str(tmp_path / "v.db")
    _recorder(quelle)
    start = time.time() - 200 * TAG
    _states(quelle, zufall, 1, 60, start)
    analyse.attribut_analyse(quelle, attr)
    _states(quelle, zufall, 61, 60, start + 70 * 7 * 3600)

    assert analyse.attribut_analyse(quelle, attr, voll=False, budget_s=-1) == {"status": "paused"}
    assert analyse.attribut_voll_zeit(attr) is not None
    for _ in range(100):
        if analyse.attribut_analyse(quelle, attr, voll=False, budget_s=-1)["status"] == "complete":
            break
    analyse.attribut_analyse(quelle, ganz)
    assert _ergebnis(attr) == _ergebnis(ganz)


def test_ersetzte_datenbank_laeuft_vollstaendig(tmp_path):
    zufall = random.Random(1)
    quelle, attr = str(tmp_path / "r.db"), str(tmp_path / "a.db")
    _recorder(quelle)
    _states(quelle, zufall, 1, 40, time.time() - 50 * TAG)
    analyse.attribut_analyse(quelle, attr)
    with sqlite3.connect(quelle) as db:
        db.execute("DELETE FROM states WHERE state_id > 10")
    analyse.attribut_analyse(quelle, attr, voll=False)
    assert analyse.attribut_status(attr)["state_rows"] == 10


def test_eigene_loeschung_wird_abgezogen(tmp_path):
    """Abgetrennte Attribute: die States bleiben, der Vermerk der App zieht die Zuordnungen ab."""
    zufall = random.Random(2)
    quelle, attr = str(tmp_path / "r.db"), str(tmp_path / "a.db")
    _recorder(quelle)
    _states(quelle, zufall, 1, 80, time.time() - 100 * TAG)
    analyse.attribut_analyse(quelle, attr)
    grenze = max(r[1] for r in _ergebnis(attr, ("letzt",)) if r[0] == 1) + 1
    analyse.attribut_entfernt_vermerken(attr, [(1, grenze)])
    analyse.attribut_analyse(quelle, attr, voll=False)
    assert not [r for r in _ergebnis(attr, ("letzt", "frei")) if r[0] == 1]


@pytest.mark.parametrize(("optionen", "alter_tage", "voll"), [
    ({}, 1, True),
    ({"attribut_analyse_art": "inkrementell"}, 1, False),
    ({"attribut_analyse_art": "inkrementell"}, 31, True),
    ({"attribut_analyse_art": "inkrementell", "attribut_analyse_voll_tage": 0}, 400, False),
    ({"attribut_analyse_art": "inkrementell"}, None, True),
])
def test_wann_vollstaendig(optionen, alter_tage, voll):
    voll_zeit = None if alter_tage is None else time.time() - alter_tage * TAG
    assert main._attr_voll(optionen, voll_zeit) is voll


def test_loeschlauf_vermerkt_die_entfernten_attribute(tmp_path):
    attr, cache = str(tmp_path / "a.db"), str(tmp_path / "cache.db")
    zufall = random.Random(3)
    quelle = str(tmp_path / "r.db")
    _recorder(quelle)
    _states(quelle, zufall, 1, 40, time.time() - 50 * TAG)
    analyse.attribut_analyse(quelle, attr)
    with sqlite3.connect(cache) as db:
        db.execute("CREATE TABLE info (schluessel TEXT, wert TEXT)")
        db.execute("CREATE TABLE entitaet (entity_id TEXT, metadata_id INTEGER)")
        db.execute("INSERT INTO info VALUES ('heute_tag', ?)", (str(int(time.time() // TAG)),))
        db.execute("INSERT INTO entitaet VALUES ('sensor.t1', 1)")
    assert loeschen.attr_cache_bereinigen(attr, cache, [("sensor.t1", 1)]) > 0
    with sqlite3.connect(analyse._attr_job_path(attr)) as db:
        assert db.execute("SELECT metadata_id FROM entfernt").fetchall() == [(1,)]


def test_abgebrochener_vollstaendiger_lauf_behaelt_die_grundlage(tmp_path):
    db, attr = str(tmp_path / "r.db"), str(tmp_path / "attribute.db")
    _recorder(db)
    _states(db, random.Random(5), 1, 60, time.time() - 50 * TAG)
    assert analyse.attribut_analyse(db, attr)["status"] == "complete"
    voll = analyse.attribut_voll_zeit(attr)
    assert analyse.attribut_analyse(db, attr, budget_s=0)["status"] == "paused"
    analyse.attribut_abbrechen(attr)
    assert analyse.attribut_voll_zeit(attr) == voll
    assert analyse.attribut_analyse(db, attr, voll=False, teil_verwerfen=True)["status"] == "complete"
    assert analyse.attribut_voll_zeit(attr) == voll and not os.path.exists(analyse._basis_pfad(attr))
