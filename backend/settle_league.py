"""Optional scheduler entry point. Prints only the number of hands settled."""
from argparse import ArgumentParser
from pathlib import Path

from backend import events
from backend.collection import Collection
from backend.league import play


def settle(store):
    with store.connect(write=True) as db:
        keys = db.execute("""SELECT DISTINCT event FROM league_hands WHERE points IS NULL
            UNION SELECT event FROM league_offers WHERE status='open'
            UNION SELECT event FROM team_offers WHERE status='open'""").fetchall()
        if not keys:
            return 0
        admin = db.execute("SELECT playerId FROM competition_admins LIMIT 1").fetchone()
        if not admin:
            raise RuntimeError("No competition organiser configured")

        def settled():
            return db.execute("SELECT count(*) FROM league_hands WHERE points IS NOT NULL").fetchone()[0]

        before = settled()
        for key, in keys:
            play(db, events.lookup(db, key), admin[0], settle=True)
        return settled() - before


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    path = parser.parse_args().database
    if not path.is_file():
        parser.error("Choose an existing rehearsal database")
    print(settle(Collection(path)))
