"""Zeitlimit-Option und Portionierung von states_tage (MariaDB)."""
import sqlite3
import sys
from types import SimpleNamespace

import pytest

import analyse
import datenbank
import recorder_config


@pytest.mark.parametrize(("value", "expected"), [
    (None, 120), ("x", 120), (5, 120), (600, 600), ("900", 900), (99999, 3600),
])
def test_timeout_option_is_bounded(tmp_path, value, expected):
    options = {"db_typ": "mariadb"}
    if value is not None:
        options["mariadb_timeout_s"] = value
    resolved = recorder_config.resolve(options, str(tmp_path / "configuration.yaml"))
    assert resolved["timeout_s"] == expected


def test_timeout_option_reaches_connection_session_and_limited_queries(monkeypatch):
    seen, statements = {}, []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return None

        def execute(self, sql, params=()):
            statements.append(sql)

        def fetchone(self):
            return ("11.4.2-MariaDB",)

        def close(self):
            pass

    def connect(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(open=True, cursor=lambda *_args: Cursor(), rollback=lambda: None, close=lambda: None)

    monkeypatch.setitem(sys.modules, "pymysql", SimpleNamespace(
        MySQLError=type("MySQLError", (Exception,), {}), connect=connect, cursors=SimpleNamespace(SSCursor=object)))

    with datenbank.feste_optionen({"db_typ": "mariadb", "mariadb_timeout_s": 600}):
        adapter = datenbank.oeffne("mariadb")

    assert seen["read_timeout"] == 610
    assert "SET SESSION max_statement_time = 600" in statements
    adapter.execute_limited("SELECT 1", timeout_s=600)
    assert statements[-1] == "SET STATEMENT max_statement_time=600 FOR SELECT 1"
    with pytest.raises(ValueError, match="between 1 and 600"):
        adapter.execute_limited("SELECT 1", timeout_s=601)


class _Recorder:
    """SQLite-Daten, wahlweise als MariaDB ausgegeben, damit der Portionsweg läuft."""

    def __init__(self, dialect, rows):
        self.dialect = dialect
        self.queries = []
        self.connection = sqlite3.connect(":memory:")
        self.connection.execute("CREATE TABLE states (metadata_id INTEGER, last_updated_ts REAL)")
        self.connection.executemany("INSERT INTO states VALUES (?,?)", rows)

    def execute(self, sql, params=()):
        self.queries.append(sql)
        return self.connection.execute(sql, params)


def _rows():
    ids = [1, 2, 49, 50, 51, 52, 101, 400, None]   # Portionsgrenzen, Lücken, Zeilen ohne metadata_id
    return [(mid, 1_700_000_000 + index * 3600 * 7 + n) for n, mid in enumerate(ids) for index in range(20)]


def _sorted(rows):
    return sorted(rows, key=lambda r: (r[0] is not None, r[0] or 0, r[1]))


@pytest.mark.parametrize("rows", [_rows(), [], [(None, 1_700_000_000.0)]])
def test_portioned_states_query_matches_single_query(rows):
    abschnitte = [[0, 1_700_100_000, 3600], [1_700_100_000, 2_000_000_000, 7200]]
    single, portioned = _Recorder("sqlite", rows), _Recorder("mariadb", rows)

    expected = analyse._tage(single, "states", "last_updated_ts", abschnitte, "states_tage")

    assert _sorted(analyse._tage(portioned, "states", "last_updated_ts", abschnitte, "states_tage")) == _sorted(expected)
    assert len(single.queries) == 1
