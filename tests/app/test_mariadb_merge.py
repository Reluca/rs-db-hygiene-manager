"""Funktionen aus dem Original, die die laufende Datenbank lesen, mit MariaDB."""
import db_pruefung
import datenbank
import backupquelle
import wiederherstellung as wh


class Adapter(datenbank.DatabaseAdapter):
    def execute(self, sql, params=()):
        assert "PRAGMA" not in sql, sql
        raise AssertionError(sql)

    def close(self):
        pass

    def columns(self, table):
        return {"metadata_id", "start_ts", "mean"}


def test_spalten_ohne_pragma():
    assert wh._spalten(Adapter(), "statistics") == {"metadata_id", "start_ts", "mean"}


def test_keine_beiseitegelegte_datei():
    assert backupquelle.beiseitegelegt("mariadb") == []


def test_pruefung_hebt_alten_dateischaden_auf(tmp_path, monkeypatch):
    merker = tmp_path / "db_pruefung.json"
    merker.write_text('{"schaden": {"text": "x", "zeit": 1}}', encoding="utf-8")
    monkeypatch.setattr(db_pruefung.datenbank, "verbindungsstatus", lambda _db: {"ok": True, "schema": 53})
    db_pruefung.pruefe("mariadb", str(merker), True)
    assert db_pruefung.schaden(str(merker)) is None


def test_einrichtung_meldet_bei_mariadb_keine_sqlite_maengel():
    import warnungen
    recorder = {"block": True, "gesetzt": ["auto_purge", "purge_keep_days", "db_url"], "auto_purge": False,
                "purge_keep_days": 3650, "db_url": "mysql://ha@host/ha"}
    assert warnungen.einrichtung_pruefung(recorder) is None
