"""Große Löschungen: Etappen, Wiederholung nach Stillstand und Verbindungsabriss."""
import sqlite3
import time

import pytest

import loeschen


class Welt:
    """Datenbank und Recorder: je ein Wert pro Stunde, der Dienst löscht bis zum Zeitpunkt."""

    def __init__(self, tmp_path, stunden=1000):
        self.db = str(tmp_path / "ha.db")
        self.jetzt = time.time()
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE states (metadata_id INTEGER, last_updated_ts REAL)")
        con.executemany("INSERT INTO states VALUES (1, ?)", [(self.jetzt - 3600 * h,) for h in range(1, stunden + 1)])
        con.commit()
        con.close()
        self.aufrufe = []
        self.stoerung = []
        self.zeit = 0.0

    def dienst(self, ids, tage, token, vor_ts=None):
        self.aufrufe.append(vor_ts)
        art = self.stoerung.pop(0) if self.stoerung else None
        if art == "verbindung":
            raise OSError("weg")
        if art == "verloren":
            return
        con = sqlite3.connect(self.db)
        con.execute("DELETE FROM states WHERE last_updated_ts < ?", (vor_ts,))
        con.commit()
        con.close()

    def schlafe(self, s):
        self.zeit += s

    def lauf(self, tmp_path):
        plan = {"nur_regel": None, "grenze": 5_000_000, "purge_keep_days": 365, "kennung": "k", "exakt": True,
                "summe": {"zeilen": 0, "aufrufe": 1}, "gruppen": [], "auftraege_b": []}
        return loeschen.Lauf(plan, self.db, str(tmp_path / "laeufe"), "t", "manuell", dienst=self.dienst, schlafe=self.schlafe,
                             uhr=lambda: self.zeit, backup=lambda: (False, ""))


@pytest.fixture
def klein(monkeypatch):
    monkeypatch.setattr(loeschen, "ETAPPE_ZEILEN", 300)


def _loesche(welt, tmp_path, grenze_ts):
    lauf, eintrag = welt.lauf(tmp_path), {}
    vorher = loeschen._zaehle(welt.db, [1], grenze_ts)
    return lauf._loesche_states(["sensor.a"], 1, grenze_ts, vorher, eintrag), eintrag


def test_etappen_vom_aeltesten_an_nie_ueber_die_grenze(tmp_path, klein):
    welt = Welt(tmp_path)
    grenze = welt.jetzt - 3600 * 100
    (rest, ergebnis), eintrag = _loesche(welt, tmp_path, grenze)
    assert ergebnis == "fertig" and rest == {1: 0}
    assert welt.aufrufe == sorted(welt.aufrufe) and len(welt.aufrufe) == 3 and welt.aufrufe[-1] == grenze
    assert [e["geloescht"] for e in eintrag["etappen"]] and sum(e["geloescht"] for e in eintrag["etappen"]) == 900
    assert loeschen._zaehle(welt.db, [1], welt.jetzt)[1] == 100


@pytest.mark.parametrize("stoerung", ["verloren", "verbindung"])
def test_verlorener_auftrag_wird_erneut_angestossen(tmp_path, klein, stoerung):
    welt = Welt(tmp_path)
    welt.stoerung = [None, stoerung]
    (rest, ergebnis), eintrag = _loesche(welt, tmp_path, welt.jetzt)
    assert ergebnis == "fertig" and rest == {1: 0}
    assert welt.aufrufe[1] == welt.aufrufe[2]
    assert eintrag["etappen"][1]["wiederholt"] == 1


def test_ohne_fortschritt_endet_der_lauf_mit_ursache(tmp_path, klein):
    welt = Welt(tmp_path)
    welt.stoerung = ["verloren"] * 10
    (rest, ergebnis), _ = _loesche(welt, tmp_path, welt.jetzt)
    assert rest == {1: 1000} and ergebnis.startswith("Stillstand. Prüfe")
    assert len(welt.aufrufe) == loeschen.WIEDERHOLUNGEN + 1
