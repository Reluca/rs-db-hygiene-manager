"""Inkrementelle Attribut-Analyse: rechnet den Zwischenstand des letzten Laufs fort, statt alle States neu zu lesen.

Der Zwischenstand (attr_groups, attr_usage, latest, aggregate) bleibt nach einem Lauf erhalten. Neue States kommen
hinzu, Zuordnungen, deren letzte Verwendung vor dem ältesten noch vorhandenen State ihrer Entität liegt, fallen weg.
Jede Änderung zieht den alten Beitrag der betroffenen Zuordnungen ab und zählt den neuen dazu.

Grenzen (bis zum nächsten vollständigen Lauf): Aus der Mitte gelöschte States fallen nicht auf; der „erst“-Tag einer
teilweise gelöschten Zuordnung bleibt stehen.
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS stand (id INTEGER PRIMARY KEY CHECK (id = 1), voll_zeit REAL NOT NULL);
-- von der App gelöschte Attributzeilen (auch abgetrennte, deren States bleiben): beim nächsten Lauf abziehen
CREATE TABLE IF NOT EXISTS entfernt (metadata_id INTEGER NOT NULL, tag INTEGER NOT NULL);
"""
INDEX = "attr_groups_mid"
PORTION = 50


def _platzhalter(n):
    return ",".join("?" * n)


class Rechner:
    def __init__(self, c, tag_von):
        self.c, self.tag_von = c, tag_von

    def nutzer(self, aid):
        r = self.c.execute("SELECT users FROM attr_usage WHERE attributes_id=?", (aid,)).fetchone()
        return r[0] if r else 0

    def neueste(self, mid):
        r = self.c.execute("SELECT attributes_id FROM latest WHERE metadata_id=?", (mid,)).fetchone()
        return r[0] if r else None

    def gruppe(self, aid, mid):
        return self.c.execute("SELECT first_ts, last_ts, bytes FROM attr_groups WHERE attributes_id=? AND metadata_id=?",
                              (aid, mid)).fetchone()

    def zaehle(self, delta, schluessel, vorzeichen):
        """Beitrag der Zuordnungen zu aggregate (wie die Durchgänge des vollständigen Laufs) in delta sammeln."""
        for aid, mid in schluessel:
            g = self.gruppe(aid, mid)
            if not g:
                continue
            erst, letzt, groesse = self.tag_von(g[0]), self.tag_von(g[1]), g[2]
            arten = [("erst", erst), ("letzt", letzt)]
            if self.nutzer(aid) == 1 and self.neueste(mid) != aid:
                arten.append(("frei", letzt))
            for art, tag in arten:
                z = delta.setdefault((mid, tag, art), [0, 0])
                z[0] += vorzeichen
                z[1] += vorzeichen * groesse

    def speichere(self, delta):
        self.c.executemany(
            "INSERT INTO aggregate(metadata_id,tag,art,zeilen,bytes) VALUES (?,?,?,?,?) "
            "ON CONFLICT(metadata_id,tag,art) DO UPDATE SET zeilen=zeilen+excluded.zeilen, bytes=bytes+excluded.bytes",
            [(*k, n, b) for k, (n, b) in delta.items() if n or b])

    def seite(self, rows):
        """Eine Seite neuer States (state_id, metadata_id, ts, Länge, attributes_id), nach state_id sortiert."""
        neu, neueste = {}, {}
        for _sid, mid, ts, groesse, aid in rows:
            if mid is not None:
                neueste[mid] = aid
            if aid is None:
                continue
            k = (aid, -1 if mid is None else mid)
            erst, letzt, _ = neu.get(k, (ts or 0, ts or 0, 0))
            neu[k] = (min(erst, ts or 0), max(letzt, ts or 0), groesse or 0)

        betroffen = set(neu)
        for k in neu:      # bisher einzige Nutzung einer Attributzeile kann durch eine zweite ihr „frei“ verlieren
            if not self.gruppe(*k) and self.nutzer(k[0]) == 1:
                betroffen.update(self.c.execute("SELECT attributes_id, metadata_id FROM attr_groups WHERE attributes_id=?", (k[0],)))
        for mid, aid in neueste.items():
            betroffen.update((a, mid) for a in (self.neueste(mid), aid) if a is not None)

        delta = {}
        self.zaehle(delta, betroffen, -1)
        for (aid, mid), (erst, letzt, groesse) in neu.items():
            if not self.gruppe(aid, mid):
                self.c.execute("INSERT INTO attr_usage VALUES (?,1) ON CONFLICT(attributes_id) DO UPDATE SET users=users+1", (aid,))
            self.c.execute("INSERT INTO attr_groups VALUES (?,?,?,?,?) ON CONFLICT(attributes_id, metadata_id) DO UPDATE SET "
                           "first_ts=MIN(first_ts, excluded.first_ts), last_ts=MAX(last_ts, excluded.last_ts)",
                           (aid, mid, erst, letzt, groesse))
        self.c.executemany("INSERT OR REPLACE INTO latest VALUES (?,?)", neueste.items())
        self.zaehle(delta, betroffen, 1)
        self.speichere(delta)

    def entferne(self, schluessel):
        betroffen = set(schluessel)
        for aid, mid in schluessel:      # bleibt nur eine Nutzung übrig, wird sie „frei“
            if self.nutzer(aid) > 1:
                rest = self.c.execute("SELECT attributes_id, metadata_id FROM attr_groups WHERE attributes_id=? LIMIT ?",
                                      (aid, len(schluessel) + 2)).fetchall()
                if len(rest) <= len(schluessel) + 1:
                    betroffen.update(rest)
        delta = {}
        self.zaehle(delta, betroffen, -1)
        for aid, mid in schluessel:
            self.c.execute("DELETE FROM attr_groups WHERE attributes_id=? AND metadata_id=?", (aid, mid))
            self.c.execute("UPDATE attr_usage SET users=users-1 WHERE attributes_id=?", (aid,))
        self.zaehle(delta, betroffen, 1)
        self.speichere(delta)

    def abgleich(self, mids, aeltester, seitengroesse):
        """Zuordnungen entfernen, deren States es nicht mehr gibt. aeltester = {metadata_id: ältester Zeitpunkt};
        fehlt eine Entität, hat sie keine States mehr."""
        for mid in mids:
            grenze = aeltester.get(mid)
            vermerk = self.c.execute("SELECT MAX(tag) FROM entfernt WHERE metadata_id=?", (mid,)).fetchone()[0]
            if grenze is None:
                grenze = float("inf")
            while True:
                alt = self.c.execute("SELECT attributes_id, metadata_id FROM attr_groups WHERE metadata_id=? AND last_ts<? LIMIT ?",
                                     (mid, grenze, seitengroesse)).fetchall()
                if not alt:
                    break
                self.entferne(alt)
            if vermerk is not None:
                alt = [(a, m) for a, m, ts in self.c.execute(
                    "SELECT attributes_id, metadata_id, last_ts FROM attr_groups WHERE metadata_id=?", (mid,)).fetchall()
                    if self.tag_von(ts) < vermerk]
                for i in range(0, len(alt), seitengroesse):
                    self.entferne(alt[i:i + seitengroesse])
                self.c.execute("DELETE FROM entfernt WHERE metadata_id=?", (mid,))


def naechste_entitaeten(c, ab):
    return [r[0] for r in c.execute("SELECT DISTINCT metadata_id FROM attr_groups WHERE metadata_id > ? "
                                    "ORDER BY metadata_id LIMIT ?", (ab, PORTION))]


def aelteste(ha_query, mids):
    return {m: ts for m, ts in ha_query(
        f"SELECT metadata_id, MIN(last_updated_ts) FROM states WHERE metadata_id IN ({_platzhalter(len(mids))}) "
        "GROUP BY metadata_id", mids).fetchall() if ts is not None}
