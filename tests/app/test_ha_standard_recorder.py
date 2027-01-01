"""HA:standard richtet sich nach der Aufbewahrung des Recorders."""
import asyncio
import json

import pytest

import analyse
import main
import regeln as rg


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "HA_CONFIG", str(tmp_path))
    monkeypatch.setattr(main, "REGELN", str(tmp_path / "regeln.json"))
    monkeypatch.setattr(main, "VORLAUF_QUITT", str(tmp_path / "quitt.json"))

    def config(text):
        (tmp_path / "configuration.yaml").write_text(text, encoding="utf-8")
    return config


def _standard():
    with open(main.REGELN, encoding="utf-8") as f:
        return next(r for r in json.load(f)["regeln"] if r["id"] == rg.HA_STANDARD_ID)


@pytest.mark.parametrize("text, tage, aktiv", [
    ("recorder:\n  purge_keep_days: 365\n", "365d", True),
    ("default_config:\n", "10d", True),                                   # Grundeinstellung von HA
    ("recorder:\n  purge_keep_days: 3\n", "3d", True),
    ("recorder:\n  auto_purge: false\n", "10d", False),                   # HA löscht nie → passiv
    ("recorder: {purge_keep_days: 365}\n", "10d", False),                 # nicht auswertbar → passiv
])
def test_erste_anlage(umgebung, text, tage, aktiv):
    umgebung(text)
    main._regeln_anlegen()
    assert (_standard()["kurzzeit"], _standard()["aktiv"]) == (tage, aktiv)


def test_configuration_fehlt(umgebung):
    main._regeln_anlegen()
    assert _standard()["aktiv"] is False


def test_vorhandene_regeln_bleiben(umgebung):
    umgebung("recorder:\n  purge_keep_days: 365\n")
    rg.speichere(main.REGELN, {"regeln": [{**rg.HA_STANDARD, "aktiv": True}]})
    main._regeln_anlegen()
    assert _standard()["kurzzeit"] == "10d"
    k = main._ha_standard_kuerzer()
    assert (k["tage"], k["pkd"], k["bestaetigt"]) == (10, 365, False)
    assert main._hinweis_kuerzer(None)[0]["wert"] == "kuerzer"


def test_bestaetigung_gilt_bis_zur_naechsten_aenderung(umgebung):
    umgebung("recorder:\n  purge_keep_days: 365\n")
    alt = rg.speichere(main.REGELN, {"regeln": [{**rg.HA_STANDARD, "aktiv": True}]})
    main.bericht.schreibe_json(main.VORLAUF_QUITT, {"ha_standard:kuerzer:10": 1.0})
    assert main._ha_standard_kuerzer()["bestaetigt"]
    neu = rg.ha_standard_an_recorder(alt, 30)
    main._std_quittungen_verwerfen(alt, neu)
    assert main._vorlauf_quittiert() == {}


def test_kein_hinweis_ohne_kuerzung(umgebung):
    umgebung("recorder:\n  purge_keep_days: 365\n")
    main._regeln_anlegen()
    assert main._ha_standard_kuerzer() is None


def test_aufbewahrung_erkennbar(tmp_path):
    pfad = tmp_path / "configuration.yaml"
    pfad.write_text("recorder:\n  auto_purge: false\n  purge_keep_days: 7300\n", encoding="utf-8")
    assert analyse.recorder_aufbewahrung(analyse.lies_recorder(str(pfad))) == 7300


def test_angleichen_sichert_und_setzt(umgebung, tmp_path, monkeypatch):
    umgebung("recorder:\n  purge_keep_days: 365\n")
    rg.speichere(main.REGELN, {"regeln": [{**rg.HA_STANDARD, "aktiv": True}]})
    monkeypatch.setattr(main, "SICHERUNGEN", str(tmp_path / "sicherungen"))

    class Anfrage:
        async def json(self):
            return {"version": main.Z.mtime(main.REGELN)}

    antwort = asyncio.run(main.vorlauf_angleichen(Anfrage()))
    assert antwort.status == 200 and _standard()["kurzzeit"] == "365d"
    assert len(list((tmp_path / "sicherungen").iterdir())) == 1
    assert asyncio.run(main.vorlauf_angleichen(Anfrage())).status == 409
