import sqlite3
import sys
from types import SimpleNamespace

import pytest

import datenbank


class _MySQLError(Exception):
    pass


class _Cursor:
    def __init__(self):
        self.rows = []
        self.statements = []

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return None

    def execute(self, sql, params=()):
        self.statements.append((sql, params))
        self.rows = [("11.4.2-MariaDB",)] if sql == "SELECT VERSION()" else [(42,)]

    def fetchone(self):
        return self.rows.pop(0) if self.rows else None

    def fetchall(self):
        rows, self.rows = self.rows, []
        return rows

    def close(self):
        pass


class _Connection:
    def __init__(self):
        self.open = True
        self.statements = []

    def cursor(self, *_args):
        cursor = _Cursor()
        self.statements.append(cursor)
        return cursor

    def rollback(self):
        pass

    def close(self):
        self.open = False


def _fake_pymysql(monkeypatch, connect):
    monkeypatch.setitem(sys.modules, "pymysql", SimpleNamespace(
        MySQLError=_MySQLError, connect=connect, cursors=SimpleNamespace(SSCursor=object)
    ))


def test_sqlite_adapter_remains_read_only(tmp_path):
    path = tmp_path / "recorder.db"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE example (value INTEGER)")
        connection.execute("INSERT INTO example VALUES (7)")

    adapter = datenbank.SqliteAdapter(str(path))
    try:
        assert adapter.dialect == "sqlite"
        assert adapter.execute("SELECT value FROM example").fetchone() == (7,)
        with pytest.raises(sqlite3.OperationalError):
            adapter.execute("DELETE FROM example")
    finally:
        adapter.close()


def test_mariadb_adapter_is_read_only_and_uses_streamed_selects(monkeypatch):
    connection = _Connection()
    _fake_pymysql(monkeypatch, lambda **_kwargs: connection)
    adapter = datenbank.MariaDbAdapter({"db_host": "db", "db_name": "ha", "db_benutzer": "reader"})
    try:
        assert adapter.dialect == "mariadb"
        assert adapter.execute("SELECT value FROM example WHERE id = ?", (1,)).fetchone() == (42,)
        executed = [sql for cursor in connection.statements for sql, _ in cursor.statements]
        assert any("SET SESSION TRANSACTION READ ONLY" in sql for sql in executed)
        assert any("SELECT value FROM example WHERE id = %s" in sql for sql in executed)
        with pytest.raises(sqlite3.DatabaseError, match="SELECT queries only"):
            adapter.execute("DELETE FROM example")
        assert adapter.execute_limited("SELECT value FROM example", timeout_s=5).fetchone() == (42,)
        limited = [sql for cursor in connection.statements for sql, _ in cursor.statements]
        assert any("SET STATEMENT max_statement_time=5 FOR SELECT value FROM example" in sql for sql in limited)
        with pytest.raises(ValueError, match="between 1 and 120"):
            adapter.execute_limited("SELECT value FROM example", timeout_s=0)
    finally:
        adapter.close()


def test_mariadb_table_sizes_use_information_schema_estimates(monkeypatch):
    class SizeCursor(_Cursor):
        def execute(self, sql, params=()):
            self.statements.append((sql, params))
            if sql == "SELECT VERSION()":
                self.rows = [("11.4.2-MariaDB",)]
            elif "information_schema.TABLES" in sql:
                self.rows = [("states", 100, 40, 12, 500)]
            else:
                self.rows = [(42,)]

    class SizeConnection(_Connection):
        def cursor(self, *_args):
            cursor = SizeCursor()
            self.statements.append(cursor)
            return cursor

    connection = SizeConnection()
    _fake_pymysql(monkeypatch, lambda **_kwargs: connection)
    adapter = datenbank.MariaDbAdapter({"db_host": "db", "db_name": "ha"})
    try:
        assert adapter.sizes() == {
            "states": {"daten": 100, "indizes": 40, "index": {}, "fragmentierung": 12,
                       "zeilen_geschaetzt": 500, "geschaetzt": True}
        }
    finally:
        adapter.close()


def test_mariadb_rejects_non_mariadb_server_and_hides_connection_errors(monkeypatch):
    connection = _Connection()
    cursor = _Cursor()
    cursor.execute = lambda *_args, **_kwargs: setattr(cursor, "rows", [("8.0.36",)])
    connection.cursor = lambda *_args: cursor
    _fake_pymysql(monkeypatch, lambda **_kwargs: connection)
    with pytest.raises(sqlite3.DatabaseError, match="non-MariaDB"):
        datenbank.MariaDbAdapter({"db_host": "db", "db_name": "ha"})

    def denied(**_kwargs):
        raise _MySQLError("password=must-not-appear")

    _fake_pymysql(monkeypatch, denied)
    with pytest.raises(sqlite3.DatabaseError) as err:
        datenbank.MariaDbAdapter({"db_host": "db", "db_name": "ha", "db_passwort": "secret"})
    assert "must-not-appear" not in str(err.value)
    assert "secret" not in str(err.value)


def test_sql_translation_preserves_literals_and_converts_sqlite_casts():
    query = "SELECT CAST((value + ?) / 86400 AS INTEGER), json_extract(data, '$.x'), '50%' FROM events"
    translated = datenbank.sql_mariadb(query)
    assert "TRUNCATE((value + %s) / 86400, 0)" in translated
    assert "JSON_UNQUOTE(JSON_EXTRACT(data, '$.x'))" in translated
    assert "'50%%'" in translated
