import pytest
from sqlalchemy.exc import OperationalError

from custom_components.rs_db_hygiene import _Db


class _Session:
    def __init__(self):
        self.rollbacks = 0

    def rollback(self):
        self.rollbacks += 1


def _lock_error(code):
    original = Exception(code, "lock failure")
    return OperationalError("DELETE", {}, original)


def test_mariadb_lock_errors_retry_with_bounded_backoff(monkeypatch):
    session = _Session()
    db = _Db(session, mariadb=True)
    sleeps = []
    calls = []
    monkeypatch.setattr("custom_components.rs_db_hygiene.time.sleep", sleeps.append)

    def operation():
        calls.append(1)
        if len(calls) < 3:
            raise _lock_error(1213)
        return "committed"

    assert db.retry(operation) == "committed"
    assert len(calls) == 3
    assert session.rollbacks == 2
    assert sleeps == [0.25, 0.5]


def test_retry_does_not_mask_other_or_sqlite_errors():
    session = _Session()
    db = _Db(session, mariadb=False)
    calls = []

    def operation():
        calls.append(1)
        raise _lock_error(1213)

    with pytest.raises(OperationalError):
        db.retry(operation)
    assert len(calls) == 1
    assert session.rollbacks == 0
