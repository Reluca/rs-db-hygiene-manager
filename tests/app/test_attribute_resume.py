import sqlite3
import threading
import time

import pytest

import analyse


def _recorder(path):
    now = time.time()
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE states (state_id INTEGER PRIMARY KEY, metadata_id INTEGER, last_updated_ts REAL, attributes_id INTEGER);
            CREATE TABLE states_meta (metadata_id INTEGER PRIMARY KEY, entity_id TEXT);
            CREATE TABLE state_attributes (attributes_id INTEGER PRIMARY KEY, shared_attrs TEXT);
            CREATE TABLE statistics (start_ts REAL);
            CREATE TABLE statistics_short_term (start_ts REAL);
            CREATE TABLE events (time_fired_ts REAL);
        """)
        db.executemany("INSERT INTO states_meta VALUES (?,?)",
                       ((mid, f"sensor.test_{mid}") for mid in range(1, 5)))
        db.executemany("INSERT INTO state_attributes VALUES (?,?)",
                       ((aid, '{"value":"x"}') for aid in (10, 11, 12, 13, 20)))
        db.executemany("INSERT INTO states VALUES (?,?,?,?)", [
            (1, 1, now - 10 * 86400, 10),
            (2, 1, now - 9 * 86400, 11),
            (3, 1, now - 86400, 10),
            (4, 2, now - 5 * 86400, 12),
            (5, 2, now, 13),
            (6, 3, now, 20),
            (7, 4, now, 20),
        ])


def test_attribute_analysis_resumes_after_page_checkpoint(tmp_path, monkeypatch):
    source, cache = tmp_path / "recorder.db", tmp_path / "attribute.db"
    _recorder(source)
    monkeypatch.setattr(analyse, "ATTR_SEITEN", 2)

    first = analyse.attribut_analyse(str(source), str(cache), budget_s=-1)
    assert first == {"status": "paused"}
    checkpoint = analyse.attribut_status(str(cache))
    assert checkpoint["status"] == "paused"
    assert checkpoint["state_rows"] == 2
    assert checkpoint["state_pages"] == 1
    assert checkpoint["heartbeat"] > 0
    with sqlite3.connect(source) as db:
        db.execute("INSERT INTO states VALUES (8,1,?,11)", (time.time() + 1,))

    result = analyse.attribut_analyse(str(source), str(cache))
    assert result["status"] == "complete"
    assert result["zuordnungen"] == 6
    checkpoint = analyse.attribut_status(str(cache))
    assert checkpoint["status"] == "complete"
    assert checkpoint["resume_count"] == 1
    assert checkpoint["state_rows"] == 7

    with sqlite3.connect(cache) as db:
        info = dict(db.execute("SELECT schluessel, wert FROM info"))
        free_rows = db.execute("SELECT SUM(zeilen) FROM attr_tage WHERE art='frei'").fetchone()[0]
    assert info["zuordnungen"] == "6"
    assert free_rows == 2


def test_attribute_analysis_abort_is_not_automatically_resumable(tmp_path, monkeypatch):
    source, cache = tmp_path / "recorder.db", tmp_path / "attribute.db"
    _recorder(source)
    monkeypatch.setattr(analyse, "ATTR_SEITEN", 2)
    abort = threading.Event()
    abort.set()

    result = analyse.attribut_analyse(str(source), str(cache), abbruch_event=abort)
    assert result["status"] == "aborted"
    assert analyse.attribut_status(str(cache))["status"] == "aborted"
    assert not analyse.attribut_resume_verfuegbar(str(source), str(cache))

    result = analyse.attribut_analyse(str(source), str(cache))
    assert result["zuordnungen"] == 6
    assert result["resume_count"] == 1


def test_attribute_analysis_rejects_parallel_run(tmp_path):
    source, cache = tmp_path / "recorder.db", tmp_path / "attribute.db"
    _recorder(source)
    assert analyse._ATTR_LOCK.acquire(blocking=False)
    try:
        with pytest.raises(RuntimeError, match="läuft bereits"):
            analyse.attribut_analyse(str(source), str(cache))
    finally:
        analyse._ATTR_LOCK.release()


def test_attribute_analysis_does_not_resume_database_errors(tmp_path, monkeypatch):
    source, cache = tmp_path / "recorder.db", tmp_path / "attribute.db"
    _recorder(source)
    real_open = analyse.oeffne_ha_db

    class BrokenReader:
        def __init__(self):
            self.db = real_open(str(source))

        def execute(self, sql, params=()):
            if "SELECT s.state_id" in sql:
                raise sqlite3.OperationalError("synthetic read failure")
            return self.db.execute(sql, params)

        def close(self):
            self.db.close()

    monkeypatch.setattr(analyse, "oeffne_ha_db", lambda _path: BrokenReader())
    with pytest.raises(sqlite3.OperationalError, match="synthetic read failure"):
        analyse.attribut_analyse(str(source), str(cache))
    checkpoint = analyse.attribut_status(str(cache))
    assert checkpoint["status"] == "failed"
    assert checkpoint["error_code"] == "OperationalError"
    assert not analyse.attribut_resume_verfuegbar(str(source), str(cache))
