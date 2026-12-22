"""Read-only pilot monitoring. Never expose player names, feed data or credentials."""
import json
from contextlib import closing
from time import time

from backend.recovery import open_readonly
from backend.tracker import read_feed


def health(path, feed=None, *, now=None):
    now = int(time()) if now is None else now
    with closing(open_readonly(path)) as db:
        db.execute("BEGIN")
        pending = db.execute("SELECT COUNT(*) FROM active_packs WHERE openedAt IS NULL").fetchone()[0]
        rows = db.execute("SELECT characterId,nextCheck,report FROM fixture_sync").fetchall()
        linked = {row[0] for row in db.execute("""
            SELECT id FROM characters WHERE id IN ('character-a','character-b')
            OR id IN (SELECT characterId FROM verified_names)
        """)}
    tracked = {row[0] for row in rows}
    configured = set(read_feed(feed)) if feed is not None else tracked
    missing = issues = overdue = 0
    for _, due, payload in rows:
        report = json.loads(payload)
        missing += report["missing"]
        issues += report["issueCount"]
        # The local poller runs once a minute.
        overdue += int(now > due + 60)
    warnings = dict(
        missing=missing, issues=issues, overdue=overdue,
        unchecked=len((configured & linked) - tracked),
        absent=len(tracked - configured), unlinked=len((configured | tracked) - linked),
        feedUnavailable=feed is not None and not configured,
    )
    status = "attention" if any(warnings.values()) else ("ok" if tracked else "idle")
    return dict(status=status, tracked=len(tracked), pendingPacks=pending, **warnings)
