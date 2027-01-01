"""Read-only Home Assistant Recorder access; app-owned caches remain SQLite."""
from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import logging
import os
import re
import sqlite3
import time
from typing import Any
from urllib.parse import quote

import recorder_config

_LOG = logging.getLogger("datenbank")
_FIXED_OPTIONS: ContextVar[dict[str, Any] | None] = ContextVar("rs_db_hygiene_database_options", default=None)
RECORDER_TABLES = frozenset({
    "states", "states_meta", "state_attributes", "events", "event_data", "event_types",
    "statistics", "statistics_meta", "statistics_short_term", "statistics_runs",
    "recorder_runs", "schema_changes", "migration_changes",
})


@contextmanager
def feste_optionen(options: dict[str, Any]):
    token = _FIXED_OPTIONS.set(dict(options))
    try:
        yield
    finally:
        _FIXED_OPTIONS.reset(token)


def optionen() -> dict[str, Any]:
    fixed = _FIXED_OPTIONS.get()
    if fixed is not None:
        return recorder_config.resolve(fixed)
    path = os.path.join(os.environ.get("DBH_DATA", "/data"), "options.json")
    try:
        with open(path, encoding="utf-8") as stream:
            raw = json.load(stream)
    except FileNotFoundError:
        raw = {}
    except (OSError, ValueError) as err:
        _LOG.warning("App-Datenbankoptionen konnten nicht gelesen werden (%s)", type(err).__name__)
        raw = {}
    return recorder_config.resolve(raw)


def ziel(options: dict[str, Any] | None = None) -> str:
    resolved = recorder_config.resolve(options or {})
    return "mariadb" if resolved["backend"] == "mariadb" else str(resolved["settings"]["db_pfad"])


class DatabaseAdapter(ABC):
    """Common read-only contract for Recorder diagnostics and analysis."""

    dialect: str

    @abstractmethod
    def execute(self, sql: str, params: Any = ()) -> Any:
        raise NotImplementedError

    def execute_limited(self, sql: str, params: Any = (), timeout_s: int = 5) -> Any:
        """Execute one bounded read; SQLite relies on the caller's page size."""
        return self.execute(sql, params)

    @abstractmethod
    def close(self) -> None:
        raise NotImplementedError

    def tables(self) -> set[str]:
        raise NotImplementedError

    def columns(self, table: str) -> set[str]:
        raise NotImplementedError

    def sizes(self) -> dict[str, dict[str, Any]]:
        raise NotImplementedError

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()


class SqliteAdapter(DatabaseAdapter):
    dialect = "sqlite"

    def __init__(self, path: str):
        self.path = path
        uri = f"file:{quote(str(path), safe='/:')}?mode=ro"
        self.connection = sqlite3.connect(uri, uri=True, timeout=60)
        self.connection.execute("PRAGMA query_only = 1")

    def execute(self, sql: str, params: Any = ()):
        return self.connection.execute(sql, params)

    def close(self) -> None:
        self.connection.close()

    def __getattr__(self, name: str):
        return getattr(self.connection, name)

    def tables(self) -> set[str]:
        return {row[0] for row in self.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")}

    def columns(self, table: str) -> set[str]:
        return {row[1] for row in self.execute(f"PRAGMA table_info({table})")}

    def sizes(self) -> dict[str, dict[str, Any]]:
        return {}


def _sql_end(sql: str, start: int) -> int:
    depth, quoted, index = 1, None, start
    while index < len(sql):
        char = sql[index]
        if quoted:
            if char == quoted:
                if index + 1 < len(sql) and sql[index + 1] == quoted:
                    index += 2
                    continue
                quoted = None
        elif char in "'\"`":
            quoted = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index
        index += 1
    raise ValueError("Unbalanced SQL expression")


def sql_mariadb(sql: str) -> str:
    """Translate the bounded SQLite SELECT subset used by the existing Recorder queries."""
    output: list[str] = []
    index = 0
    while index < len(sql):
        char = sql[index]
        if char in "'\"`":
            end = index + 1
            while end < len(sql):
                if sql[end] == char:
                    if end + 1 < len(sql) and sql[end + 1] == char:
                        end += 2
                        continue
                    end += 1
                    break
                end += 1
            output.append(sql[index:end].replace("%", "%%"))
            index = end
            continue
        match = re.match(r"(CAST|json_extract)\s*\(", sql[index:], re.I) if index == 0 or not (sql[index - 1].isalnum() or sql[index - 1] == "_") else None
        if match:
            start = index + match.end()
            end = _sql_end(sql, start)
            inner = sql[start:end]
            if match[1].lower() == "cast":
                cast = re.fullmatch(r"(.*)\s+AS\s+(INTEGER|REAL|BLOB)", inner, re.I | re.S)
                if cast:
                    expr = sql_mariadb(cast[1])
                    kind = cast[2].upper()
                    output.append(f"TRUNCATE({expr}, 0)" if kind == "INTEGER" else
                                  f"CAST({expr} AS {'DOUBLE' if kind == 'REAL' else 'BINARY'})")
                else:
                    output.append("CAST(" + sql_mariadb(inner) + ")")
            else:
                output.append("NULLIF(JSON_UNQUOTE(JSON_EXTRACT(" + sql_mariadb(inner) + ")), 'null')")
            index = end + 1
            continue
        output.append("%s" if char == "?" else "%%" if char == "%" else char)
        index += 1
    return "".join(output)


def _abfragefehler(code: int, sonst: str) -> sqlite3.DatabaseError:
    if code == 1969:
        return sqlite3.DatabaseError("MariaDB query exceeded the time limit (error 1969); raise mariadb_timeout_s in the "
                                     "app configuration. Recorder data was not changed.")
    return sqlite3.DatabaseError(f"MariaDB query failed (error {code}); {sonst}")


class _StreamResult:
    def __init__(self, cursor):
        self.cursor = cursor
        self.started = time.monotonic()

    def fetchone(self):
        import pymysql

        try:
            row = self.cursor.fetchone()
        except pymysql.MySQLError as err:
            code = err.args[0] if err.args and isinstance(err.args[0], int) else 0
            raise _abfragefehler(code, "Recorder data was not changed.") from None
        if row is None:
            self.close()
            return None
        return tuple(value.isoformat(sep=" ") if isinstance(value, datetime)
                     else float(value) if isinstance(value, Decimal) else value for value in row)

    def fetchall(self):
        return list(self)

    def __iter__(self):
        while self.cursor is not None:
            row = self.fetchone()
            if row is None:
                break
            yield row

    def close(self):
        if self.cursor is not None:
            self.cursor.close()
            self.cursor = None


class MariaDbAdapter(DatabaseAdapter):
    dialect = "mariadb"

    def __init__(self, settings: dict[str, Any], timeout_s: int = recorder_config.TIMEOUT_DEFAULT_S):
        import pymysql

        self.timeout_s = timeout_s

        analysis_user = settings.get("db_analyse_benutzer") or ""
        user = analysis_user or settings.get("db_benutzer", "")
        password = settings.get("db_analyse_passwort", "") if analysis_user else settings.get("db_passwort", "")
        # read_timeout liegt 10 s über dem Serverlimit: MariaDB bricht selbst ab (Fehler 1969), nicht der Client
        kwargs: dict[str, Any] = {
            "user": user, "password": password, "database": settings.get("db_name") or "",
            "charset": "utf8mb4", "connect_timeout": 10, "read_timeout": timeout_s + 10,
            "write_timeout": 15, "autocommit": False,
        }
        if settings.get("db_socket"):
            kwargs["unix_socket"] = settings["db_socket"]
        else:
            kwargs.update(host=settings.get("db_host") or "", port=int(settings.get("db_port") or 3306))
        if settings.get("db_tls_ca"):
            kwargs.update(ssl_ca=settings["db_tls_ca"], ssl_verify_cert=True, ssl_verify_identity=True)
        elif settings.get("db_tls"):
            kwargs["ssl"] = {"check_hostname": True}
        self.schema = kwargs["database"]
        self.connection = None
        self.active: _StreamResult | None = None
        try:
            self.connection = pymysql.connect(**kwargs)
            with self.connection.cursor() as cursor:
                cursor.execute("SELECT VERSION()")
                version = str(cursor.fetchone()[0])
                if "mariadb" not in version.lower():
                    self.connection.close()
                    raise sqlite3.DatabaseError("The configured MariaDB adapter reached a non-MariaDB server.")
                cursor.execute("SET SESSION sql_mode = CONCAT_WS(',', @@sql_mode, 'PIPES_AS_CONCAT', 'ONLY_FULL_GROUP_BY')")
                cursor.execute(f"SET SESSION max_statement_time = {int(timeout_s)}")
                cursor.execute("SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED")
                cursor.execute("SET SESSION TRANSACTION READ ONLY")
        except (pymysql.MySQLError, OSError, ValueError):
            if self.connection is not None:
                self.connection.close()
            raise sqlite3.DatabaseError(
                "MariaDB connection failed; check host, credentials, database, socket and TLS settings."
            ) from None

    def execute(self, sql: str, params: Any = ()):
        import pymysql

        if not re.match(r"^\s*SELECT\b", sql, re.I):
            raise sqlite3.DatabaseError("Recorder analysis accepts SELECT queries only.")
        return self._execute_select(sql_mariadb(sql), params)

    def execute_limited(self, sql: str, params: Any = (), timeout_s: int = 5):
        if not re.match(r"^\s*SELECT\b", sql, re.I):
            raise sqlite3.DatabaseError("Recorder analysis accepts SELECT queries only.")
        if not isinstance(timeout_s, int) or not 1 <= timeout_s <= self.timeout_s:
            raise ValueError(f"Query timeout must be between 1 and {self.timeout_s} seconds.")
        limited_sql = f"SET STATEMENT max_statement_time={timeout_s} FOR {sql_mariadb(sql)}"
        return self._execute_select(limited_sql, params)

    def _execute_select(self, sql: str, params: Any):
        import pymysql

        try:
            if self.active is not None:
                self.active.close()
            cursor = self.connection.cursor(pymysql.cursors.SSCursor)
            cursor.execute(sql, params)
            self.active = _StreamResult(cursor)
            return self.active
        except pymysql.MySQLError as err:
            code = err.args[0] if err.args and isinstance(err.args[0], int) else 0
            raise _abfragefehler(code, "check the analysis user's SELECT privileges.") from None

    def close(self) -> None:
        if self.connection is not None and self.connection.open:
            if self.active is not None:
                self.active.close()
            self.connection.rollback()
            self.connection.close()

    def tables(self) -> set[str]:
        return {row[0] for row in self.execute(
            "SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = ? AND TABLE_TYPE = 'BASE TABLE'",
            (self.schema,))}

    def columns(self, table: str) -> set[str]:
        return {row[0] for row in self.execute(
            "SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ?",
            (self.schema, table))}

    def sizes(self) -> dict[str, dict[str, Any]]:
        return {
            name: {"daten": int(data or 0), "indizes": int(indexes or 0), "index": {},
                   "fragmentierung": int(free or 0), "zeilen_geschaetzt": int(rows or 0), "geschaetzt": True}
            for name, data, indexes, free, rows in self.execute(
                "SELECT TABLE_NAME, DATA_LENGTH, INDEX_LENGTH, DATA_FREE, TABLE_ROWS "
                "FROM information_schema.TABLES WHERE TABLE_SCHEMA = ? AND TABLE_TYPE = 'BASE TABLE'",
                (self.schema,))
        }


def _sqlite_aktiv(path: str) -> bool:
    """Schreibt der Recorder in diese Datei? (Änderung an Datei oder WAL in den letzten 24 Stunden)"""
    zeiten = [os.path.getmtime(p) for p in (path, path + "-wal") if os.path.exists(p)]
    return bool(zeiten) and time.time() - max(zeiten) < 86400


def oeffne(target: str | None = None) -> DatabaseAdapter:
    resolved = optionen()
    target = target or ("mariadb" if resolved["backend"] == "mariadb" else resolved["settings"]["db_pfad"])
    if target == "mariadb":
        return MariaDbAdapter(resolved["settings"], resolved["timeout_s"])
    if (target == recorder_config.DEFAULT_DB_PATH and resolved["status"] == "manual" and resolved["requested"] == "auto"
            and not _sqlite_aktiv(target)):
        raise sqlite3.OperationalError(
            "Recorder-Konfiguration nicht lesbar und keine aktive SQLite-Datei gefunden. Bitte Datenbanktyp und "
            "Zugangsdaten in der App-Konfiguration eintragen.")
    return SqliteAdapter(target)


def groesse(target: str) -> int:
    con = oeffne(target)
    try:
        if con.dialect == "mariadb":
            return sum(v["daten"] + v["indizes"] for v in con.sizes().values())
        page = con.execute("PRAGMA page_size").fetchone()[0]
        free = con.execute("PRAGMA freelist_count").fetchone()[0]
        return max(os.path.getsize(target) - page * free, 0)
    finally:
        con.close()


def verbindungsstatus(target: str) -> dict[str, Any]:
    con = oeffne(target)
    try:
        con.execute("SELECT 1").fetchone()
        missing = sorted(RECORDER_TABLES - con.tables())
        rights_missing = []
        if not missing:
            for table in sorted(RECORDER_TABLES):
                try:
                    con.execute(f"SELECT 1 FROM `{table}` LIMIT 0" if con.dialect == "mariadb"
                                else f'SELECT 1 FROM "{table}" LIMIT 0').fetchall()
                except sqlite3.Error:
                    rights_missing.append(table)
        version = None
        entries = 0
        if not missing and not rights_missing:
            entries = con.execute("SELECT COUNT(*) FROM schema_changes").fetchone()[0]
            row = con.execute("SELECT schema_version FROM schema_changes ORDER BY change_id DESC LIMIT 1").fetchone()
            version = int(row[0]) if row and row[0] is not None else None
        ready = not missing and not rights_missing and version is not None
        return {"ok": ready, "connected": True, "schema_ready": ready, "backend": con.dialect,
                "schema": version, "schema_entries": entries, "fehlende_tabellen": missing,
                "fehlende_leserechte": rights_missing, "read_only": True}
    finally:
        con.close()


def neu_gestartet(seit_s: float) -> bool:
    """Läuft der MariaDB-Server erst seit weniger als seit_s Sekunden? Bei SQLite oder ohne Antwort False."""
    try:
        if optionen()["backend"] != "mariadb":
            return False
        con = oeffne("mariadb")
        try:
            zeile = con.execute("SELECT VARIABLE_VALUE FROM information_schema.GLOBAL_STATUS WHERE VARIABLE_NAME = 'UPTIME'").fetchone()
        finally:
            con.close()
        return bool(zeile) and float(zeile[0]) < seit_s
    except (sqlite3.Error, ValueError, OSError):
        return False


def schutzdaten() -> dict[str, Any]:
    resolved = optionen()
    if resolved["backend"] != "mariadb":
        return {}
    settings = resolved["settings"]
    key = hashlib.sha256(json.dumps(
        {name: settings.get(name) for name in ("db_host", "db_port", "db_name", "db_benutzer", "db_passwort",
                                               "db_socket", "db_tls_ca", "db_tls")},
        sort_keys=True).encode()).hexdigest()
    cached = _IDENTITY_CACHE.get(key)
    if cached and time.monotonic() - cached[0] < 60:
        return dict(cached[1])
    con = MariaDbAdapter(settings)
    try:
        database_name, server_id = con.execute("SELECT DATABASE(), @@server_id").fetchone()
        expected_host = "" if settings.get("db_socket") else settings.get("db_host") or ""
        expected_port = 3306 if settings.get("db_socket") else int(settings.get("db_port") or 3306)
        identity = {"erwartete_db": str(database_name), "erwarteter_server": int(server_id),
                    "erwarteter_host": expected_host, "erwarteter_port": expected_port}
        _IDENTITY_CACHE.clear()
        _IDENTITY_CACHE[key] = (time.monotonic(), identity)
        return identity
    finally:
        con.close()


_IDENTITY_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def public_options(options: dict[str, Any]) -> dict[str, Any]:
    return recorder_config.public_options(options)


def konfiguration_status() -> dict[str, Any]:
    config = optionen()
    settings = config["settings"]
    safe_settings = {key: settings[key] for key in (
        "db_pfad", "db_host", "db_port", "db_name", "db_benutzer", "db_socket", "db_tls_ca", "db_tls"
    ) if key in settings}
    safe_settings["passwort_hinterlegt"] = bool(settings.get("db_passwort") or settings.get("db_analyse_passwort"))
    return {"backend": config["backend"], "status": config["status"], "source": config["source"],
            "manual": config["manual"], "settings": safe_settings}
