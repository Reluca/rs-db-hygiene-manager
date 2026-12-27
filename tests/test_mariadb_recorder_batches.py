import sqlite3

from custom_components.rs_db_hygiene import kern


class _MariaBatchDb:
    """SQLite-backed stand-in that exercises the MariaDB explicit-ID batch path."""

    mariadb = True

    def __init__(self, connection):
        self.connection = connection
        self.batch_sizes = []
        self.fail_once = False
        self.retries = 0

    def query(self, sql, params=None):
        return self.connection.execute(sql, params or {}).fetchall()

    def execute(self, sql, params=None):
        if sql.startswith("DELETE FROM statistics WHERE id IN") and self.fail_once:
            self.fail_once = False
            raise sqlite3.OperationalError("1213 simulated deadlock")
        if sql.startswith("DELETE FROM statistics WHERE id IN"):
            self.batch_sizes.append(sql.count(",") + 1)
        return self.connection.execute(sql, params or {}).rowcount

    def commit(self):
        self.connection.commit()

    def retry(self, operation):
        for attempt in range(3):
            try:
                return operation()
            except sqlite3.OperationalError as err:
                if "1213" not in str(err) or attempt == 2:
                    raise
                self.retries += 1
                self.connection.rollback()


class _SQLiteBatchDb:
    def __init__(self, connection):
        self.connection = connection

    def query(self, sql, params=None):
        return self.connection.execute(sql, params or {}).fetchall()

    def execute(self, sql, params=None):
        return self.connection.execute(sql, params or {}).rowcount

    def commit(self):
        self.connection.commit()


def _database():
    connection = sqlite3.connect(":memory:")
    connection.executescript(
        "CREATE TABLE statistics_meta (id INTEGER PRIMARY KEY, statistic_id TEXT);"
        "CREATE TABLE statistics (id INTEGER PRIMARY KEY, metadata_id INTEGER, start_ts REAL);"
        "CREATE TABLE statistics_short_term (id INTEGER PRIMARY KEY, metadata_id INTEGER, start_ts REAL);"
        "INSERT INTO statistics_meta VALUES (1, 'sensor.temperature');"
    )
    connection.executemany("INSERT INTO statistics VALUES (?, 1, 1)", ((i,) for i in range(1, 6)))
    connection.commit()
    return connection


def test_dry_run_counts_without_mutating_mariadb_target():
    connection = _database()
    db = _MariaBatchDb(connection)

    result = kern.loesche(db, "statistics", ["sensor.temperature"], 10, max_zeilen=4,
                          nur_zaehlen=True, batch_size=2)

    assert result["vorher"] == 5
    assert result["geloescht"] == 0
    assert result["rest"] == 5
    assert connection.execute("SELECT COUNT(*) FROM statistics").fetchone()[0] == 5


def test_explicit_id_batches_obey_chunk_limit_and_retry_deadlock():
    connection = _database()
    db = _MariaBatchDb(connection)
    db.fail_once = True

    result = kern.loesche(db, "statistics", ["sensor.temperature"], 10, max_zeilen=3,
                          batch_size=2)

    assert result["geloescht"] == 3
    assert result["rest"] == 2
    assert db.retries == 1
    assert db.batch_sizes == [2, 1]
    assert connection.execute("SELECT COUNT(*) FROM statistics").fetchone()[0] == 2


def test_unknown_ids_never_delete_rows():
    connection = _database()
    db = _MariaBatchDb(connection)

    result = kern.loesche(db, "statistics", ["sensor.missing"], 10, max_zeilen=3, batch_size=1)

    assert result["unbekannt"] == ["sensor.missing"]
    assert result["geloescht"] == 0
    assert connection.execute("SELECT COUNT(*) FROM statistics").fetchone()[0] == 5


def test_sqlite_path_keeps_default_batch_size_and_delete_semantics():
    connection = _database()
    db = _SQLiteBatchDb(connection)

    result = kern.loesche(db, "statistics", ["sensor.temperature"], 10, max_zeilen=3)

    assert result["geloescht"] == 3
    assert result["rest"] == 2
    assert connection.execute("SELECT COUNT(*) FROM statistics").fetchone()[0] == 2
