"""Erkennung, Fehlermeldungen, Attribut-Analyse, Fortschritt und Zeitplan des Forks."""
import os
import sqlite3
import time

import pytest

import analyse
import datenbank
import nachtplan
import recorder_config


def _config(tmp_path, text):
    (tmp_path / "configuration.yaml").write_text(text, encoding="utf-8")
    return str(tmp_path / "configuration.yaml")


def test_include_dirs_behave_like_home_assistant(tmp_path):
    for name in ("liste", "paket"):
        (tmp_path / name / "unter").mkdir(parents=True)
    (tmp_path / "liste" / "a.yaml").write_text("- platform: x\n", encoding="utf-8")
    (tmp_path / "liste" / "zuordnung.yaml").write_text("sensor: {}\n", encoding="utf-8")
    (tmp_path / "liste" / "leer.yaml").write_text("", encoding="utf-8")
    (tmp_path / "paket" / "unter" / "r.yaml").write_text("recorder:\n  db_url: mysql://u:p@db/ha\n", encoding="utf-8")
    (tmp_path / "paket" / "liste.yaml").write_text("- 1\n", encoding="utf-8")
    path = _config(tmp_path, "template: !include_dir_merge_list liste\nsensor: !include_dir_list liste\n"
                             "other: !include_dir_merge_named paket\n"
                             "homeassistant:\n  packages: !include_dir_named paket\n")

    found = recorder_config.detect(path)

    assert found["status"] == "detected"
    assert found["backend"] == "mariadb"
    assert found["settings"]["db_host"] == "db"


def test_complete_manual_mariadb_settings_hide_the_detection_warning(tmp_path):
    missing = str(tmp_path / "missing.yaml")
    assert recorder_config.resolve({"db_typ": "auto"}, missing)["status"] == "manual"
    assert recorder_config.resolve({"db_typ": "mariadb"}, missing)["status"] == "manual"
    manual = recorder_config.resolve({"db_typ": "mariadb", "db_host": "db", "db_name": "ha"}, missing)
    assert manual["status"] == "configured"


@pytest.mark.parametrize(("age", "opens"), [(None, False), (7 * 86400, False), (60, True)])
def test_unreadable_configuration_uses_sqlite_only_when_the_file_is_in_use(tmp_path, monkeypatch, age, opens):
    path = str(tmp_path / "home-assistant_v2.db")
    if age is not None:
        sqlite3.connect(path).close()
        os.utime(path, (time.time() - age, time.time() - age))
    monkeypatch.setattr(recorder_config, "DEFAULT_DB_PATH", path)
    monkeypatch.setattr(datenbank, "optionen", lambda: {
        "backend": "sqlite", "requested": "auto", "status": "manual", "settings": {"db_pfad": path}})

    if opens:
        datenbank.oeffne(path).close()
    else:
        with pytest.raises(sqlite3.OperationalError, match="Recorder-Konfiguration nicht lesbar"):
            datenbank.oeffne(path)


def test_time_limit_error_names_the_option():
    assert "mariadb_timeout_s" in str(datenbank._abfragefehler(1969, "check privileges."))
    assert str(datenbank._abfragefehler(1142, "check privileges.")) == "MariaDB query failed (error 1142); check privileges."


def test_attribute_analysis_continues_from_checkpoint_after_database_error(tmp_path, monkeypatch):
    source, cache = tmp_path / "recorder.db", tmp_path / "attribute.db"
    with sqlite3.connect(source) as db:
        db.executescript("""
            CREATE TABLE states (state_id INTEGER PRIMARY KEY, metadata_id INTEGER, last_updated_ts REAL, attributes_id INTEGER);
            CREATE TABLE states_meta (metadata_id INTEGER PRIMARY KEY, entity_id TEXT);
            CREATE TABLE state_attributes (attributes_id INTEGER PRIMARY KEY, shared_attrs TEXT);
            CREATE TABLE statistics (start_ts REAL);
            CREATE TABLE statistics_short_term (start_ts REAL);
            CREATE TABLE events (time_fired_ts REAL);
            INSERT INTO states_meta VALUES (1, 'sensor.a'), (2, 'sensor.b');
            INSERT INTO state_attributes VALUES (10, 'x'), (11, 'y');
            INSERT INTO states VALUES (1, 1, 1700000000, 10), (2, 1, 1700000100, 11), (3, 2, 1700000200, 10);
        """)
    monkeypatch.setattr(analyse, "ATTR_SEITEN", 2)
    real_open = analyse.oeffne_ha_db

    class Broken:
        def __init__(self):
            self.db = real_open(str(source))

        def execute(self, sql, params=()):
            if "FROM states_meta WHERE metadata_id >" in sql:
                raise sqlite3.DatabaseError("MariaDB query exceeded the time limit (error 1969)")
            return self.db.execute(sql, params)

        def close(self):
            self.db.close()

    monkeypatch.setattr(analyse, "oeffne_ha_db", lambda _path: Broken())
    with pytest.raises(sqlite3.DatabaseError):
        analyse.attribut_analyse(str(source), str(cache))
    assert analyse.attribut_status(str(cache))["resumable"]
    assert not analyse.attribut_resume_verfuegbar(str(source), str(cache))   # kein automatischer Wiederholungsversuch

    monkeypatch.setattr(analyse, "oeffne_ha_db", real_open)
    assert analyse.attribut_analyse(str(source), str(cache))["status"] == "complete"
    checkpoint = analyse.attribut_status(str(cache))
    assert (checkpoint["state_rows"], checkpoint["resume_count"]) == (3, 1)


def test_progress_contains_portion_only_during_mariadb_portions(monkeypatch):
    seen = []

    class Recorder:
        def __init__(self, dialect):
            self.dialect = dialect
            self.db = sqlite3.connect(":memory:")
            self.db.execute("CREATE TABLE states (metadata_id INTEGER, last_updated_ts REAL)")
            self.db.executemany("INSERT INTO states VALUES (?, 1700000000)", [(1,), (60,), (120,)])

        def execute(self, sql, params=()):
            if params:
                seen.append((analyse.FORTSCHRITT.get("portion"), analyse.FORTSCHRITT.get("portionen")))
            return self.db.execute(sql, params)

    abschnitte = [[0, 2_000_000_000, 0]]
    analyse.FORTSCHRITT.clear()
    analyse._tage(Recorder("sqlite"), "states", "last_updated_ts", abschnitte, "states_tage")
    assert "portion" not in analyse.FORTSCHRITT
    analyse._tage(Recorder("mariadb"), "states", "last_updated_ts", abschnitte, "states_tage")
    assert seen == [(1, 3), (2, 3), (3, 3)]
    analyse._schritt_fertig("states_tage", 2, 0.0)
    assert "portion" not in analyse.FORTSCHRITT and "portionen" not in analyse.FORTSCHRITT


@pytest.mark.parametrize(("options", "hhmm", "job"), [
    ({}, "23:55", "beide"), ({}, "23:54", None),
    ({"analyse_nachts": False}, "23:55", None),
    ({"attribut_analyse_nachts": False}, "23:55", "analyse"),
    ({"analyse_uhrzeit": "02:30"}, "02:30", "beide"), ({"analyse_uhrzeit": "02:30"}, "23:55", None),
    ({"analyse_uhrzeit": "quatsch"}, "23:55", "beide"),
])
def test_nightly_schedule(options, hhmm, job):
    assert nachtplan.auftrag(options, hhmm) == job
