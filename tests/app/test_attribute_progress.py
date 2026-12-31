"""Fortschrittsanzeige der Attribut-Analyse und Seitenabfrage auf attr_groups."""
import sqlite3

import pytest

import analyse


def _checkpoint(tmp_path, **werte):
    basis = dict(id=1, run_id="r", fingerprint="f", status="running", phase="states", mode="attribute",
                 high_state=100, state_cursor=100, state_rows=100, state_pages=1, high_entity=10, entity_cursor=10,
                 entity_rows=10, group_aid=0, group_mid=0, group_rows=0, group_total=0, output_cursor=0,
                 output_rows=0, offsets="[]", chunk_size=2, started=1.0, heartbeat=2.0, resume_count=0, error_code=None)
    basis.update(werte)
    attr = str(tmp_path / "attribute.db")
    con = sqlite3.connect(analyse._attr_job_path(attr))
    con.executescript(analyse._ATTR_JOB_SCHEMA)
    con.execute("INSERT INTO job (%s) VALUES (%s)" % (",".join(basis), ",".join("?" * len(basis))), tuple(basis.values()))
    con.commit()
    con.close()
    return attr


@pytest.mark.parametrize(("phase", "werte", "prozent", "durchgang"), [
    ("aggregate", {"group_rows": 250, "group_total": 1000}, 25, "Durchgang 1 von 2"),
    ("free", {"group_rows": 500, "group_total": 1000}, 50, "Durchgang 2 von 2"),
    ("free", {"group_rows": 1000, "group_total": 1000}, 99, "Durchgang 2 von 2"),
])
def test_status_names_pass_and_percent(tmp_path, phase, werte, prozent, durchgang):
    status = analyse.attribut_status(_checkpoint(tmp_path, phase=phase, **werte))
    assert status["percent"] == prozent
    assert durchgang in status["phase_text"]


def test_log_line_counts_what_is_running():
    f = {"phase": "free", "schritt": "X", "zeilen": 100, "cursor": 100, "limit": 100, "gruppen": 500, "gruppen_gesamt": 2000}
    assert analyse.attribut_fortschritt_text(f, str) == "X: 500 von 2000 Zuordnungen (25 %)"
    f.update(phase="save", output=30, gruppen_gesamt=40)
    assert analyse.attribut_fortschritt_text(f, str) == "X: 30 von 40 Ergebniszeilen (75 %)"
    f.update(phase="states", seiten=1, cursor=50)
    assert analyse.attribut_fortschritt_text(f, str) == "X: 100 States in 1 Seiten (50 %)"


def test_paging_seeks_in_primary_key_and_keeps_checkpoint_order():
    """Gleiche Reihenfolge und gleicher Cursor wie die frühere OR-Form (laufende Zwischenstände bleiben gültig)."""
    con = sqlite3.connect(":memory:")
    con.executescript(analyse._ATTR_JOB_SCHEMA)
    paare = [(a, m) for a in range(1, 40) for m in (-1, 3, 8)]
    con.executemany("INSERT INTO attr_groups VALUES (?,?,0,0,0)", paare)
    sql = ("SELECT attributes_id, metadata_id FROM attr_groups WHERE (attributes_id, metadata_id) > (?, ?) "
           "ORDER BY attributes_id, metadata_id LIMIT ?")
    plan = " ".join(str(z) for z in con.execute("EXPLAIN QUERY PLAN " + sql, (5, 3, 7)).fetchall())
    assert "SEARCH attr_groups" in plan
    alt = ("SELECT attributes_id, metadata_id FROM attr_groups WHERE attributes_id > ? OR (attributes_id = ? AND metadata_id > ?) "
           "ORDER BY attributes_id, metadata_id LIMIT ?")
    for a, m in ((0, 0), (5, -1), (5, 3), (5, 8), (39, 8)):
        assert con.execute(sql, (a, m, 7)).fetchall() == con.execute(alt, (a, a, m, 7)).fetchall()
