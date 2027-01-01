"""Getrennte Zeitpläne für Analyse und Attribut-Analyse."""
import asyncio
import time

import pytest

import main
import nachtplan

MO, SA = 0, 5


@pytest.mark.parametrize(("optionen", "hhmm", "tag", "job"), [
    ({}, "23:55", MO, "beide"),
    ({"analyse_tage": []}, "23:55", SA, "beide"),
    ({"analyse_tage": ["mo"]}, "23:55", SA, None),
    ({"attribut_analyse_tage": ["sa"]}, "23:55", MO, "analyse"),
    ({"attribut_analyse_tage": ["sa"]}, "23:55", SA, "beide"),
    ({"attribut_analyse_uhrzeit": "02:00"}, "23:55", MO, "analyse"),
    ({"attribut_analyse_uhrzeit": "02:00"}, "02:00", MO, "attribute"),
    ({"analyse_nachts": False, "attribut_analyse_uhrzeit": "02:00"}, "02:00", MO, "attribute"),
    ({"analyse_nachts": False, "attribut_analyse_tage": ["sa"]}, "23:55", SA, "attribute"),
    ({"analyse_nachts": False}, "23:55", MO, None),
    ({"attribut_analyse_nachts": False, "attribut_analyse_uhrzeit": "02:00"}, "02:00", MO, None),
])
def test_auftrag(optionen, hhmm, tag, job):
    assert nachtplan.auftrag(optionen, hhmm, tag) == job


def test_faelliges_wartet_auf_laufenden_job(monkeypatch):
    gestartet = []

    async def starte(art, **_kw):
        gestartet.append(art)
        return True

    monkeypatch.setattr(main, "starte_job", starte)
    monkeypatch.setattr(main, "optionen", lambda: {"attribut_analyse_uhrzeit": "02:00"})
    monkeypatch.setattr(main.Z, "job", {"art": "loeschen"})
    faellig = set()
    um_zwei = time.struct_time((2027, 1, 4, 2, 0, 0, MO, 4, 0))
    zuletzt = asyncio.run(main.plan_schritt(um_zwei, None, faellig))
    assert gestartet == [] and faellig == {"attribute"}

    monkeypatch.setattr(main.Z, "job", None)
    asyncio.run(main.plan_schritt(um_zwei, zuletzt, faellig))
    assert gestartet == ["attribute"] and not faellig
    asyncio.run(main.plan_schritt(um_zwei, zuletzt, faellig))
    assert gestartet == ["attribute"]
