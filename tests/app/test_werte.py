import werte


class _Result:
    def __init__(self, row=None):
        self.row = row

    def fetchone(self):
        return self.row

    def fetchall(self):
        return []


class _Adapter:
    def __init__(self, dialect):
        self.dialect = dialect
        self.queries = []

    def execute(self, sql, _params=()):
        self.queries.append(sql)
        if "FROM statistics_meta WHERE statistic_id" in sql:
            return _Result((1, "°C"))
        if "FROM states_meta WHERE entity_id" in sql:
            return _Result((2,))
        return _Result()

    def close(self):
        pass


def test_entity_value_query_uses_backend_compatible_numeric_filter(monkeypatch):
    adapter = _Adapter("mariadb")
    monkeypatch.setattr(werte.analyse, "oeffne_ha_db", lambda _path: adapter)

    werte.lies("mariadb", "sensor.temperature", tage=1)

    state_query = next(sql for sql in adapter.queries if "FROM states " in sql)
    assert "REGEXP '[0-9]'" in state_query
    assert "GLOB" not in state_query


def test_sqlite_entity_value_query_keeps_existing_numeric_filter(monkeypatch):
    adapter = _Adapter("sqlite")
    monkeypatch.setattr(werte.analyse, "oeffne_ha_db", lambda _path: adapter)

    werte.lies("/tmp/recorder.db", "sensor.temperature", tage=1)

    state_query = next(sql for sql in adapter.queries if "FROM states " in sql)
    assert "GLOB '*[0-9]*'" in state_query
