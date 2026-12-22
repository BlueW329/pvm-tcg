"""Opt-in local fixture sync. A source must prove coverage before claiming completeness."""
import asyncio
import json
import logging
import sqlite3
from contextlib import asynccontextmanager
from time import time

from fastapi import Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from backend.synthetic import award, validate_drop
from backend.collection import OutsideRoster


def read_feed(path):
    try:
        with path.open('rb') as stream:
            raw = stream.read(2_000_001)
        if len(raw) <= 2_000_000:
            data = json.loads(raw)
            if isinstance(data, dict):
                return data
    except (OSError, ValueError, RecursionError):
        pass
    return {}


def prepare(batch, character, issues):
    """Reject both sides of conflicting identities before any rewards are issued."""
    if not isinstance(batch, dict):
        issues.append("Fixture unavailable")
        return 0, {}
    end, rows = batch.get('through'), batch.get('records')
    if type(end) is not int or not 0 <= end <= 2**53-1 or not isinstance(rows, list) or len(rows)>1000:
        issues.append("Invalid fixture window")
        return 0, {}
    valid, identities, blocked = {}, {}, set()
    for row in rows:
        seq = row.get('seq') if isinstance(row, dict) else None
        if type(seq) is not int or not 1 <= seq <= end:
            issues.append("Invalid record sequence")
            continue
        try:
            drop = validate_drop({k:v for k,v in row.items() if k != 'seq'})
            if drop['characterId'] != character or drop['quantity'] > 2**63-1:
                raise ValueError
        except ValueError:
            issues.append(f"Check record {seq}")
            blocked.add(seq)
            continue
        other = identities.setdefault(drop['sourceId'], seq)
        if other != seq or valid.setdefault(seq, drop) != drop:
            issues.append(f"Conflicting record {seq}")
            blocked.update((seq,other))
    return end, {n:d for n,d in valid.items() if n not in blocked}


class Tracker:
    def __init__(self, store, path, event=None):
        self.store, self.path, self.event = store, path, event

    def _apply(self, db, character, batch, previous, now):
        issues = []
        end, records = prepare(batch, character, issues)
        through = max(previous.get('through', 0), end)
        if end < through:
            issues.append("History ends before the last known record")
        skipped=set(previous.get("outsideRoster",[]))
        added = 0
        for seq, drop in sorted(records.items()):
            db.execute("SAVEPOINT candidate")
            try:
                existing = db.execute("SELECT id FROM drops WHERE source=? AND sourceId=?",
                                      (drop['source'], drop['sourceId'])).fetchone()
                event = self.event
                name = event['name'] if event and event['start'] <= drop['occurredAt'] < event['end'] else None
                pack = award(self.store, drop, event=name, db=db)
                prior = db.execute("SELECT packId FROM fixture_receipts WHERE characterId=? AND seq=?",
                                   (character, seq)).fetchone()
                if prior and prior[0] != pack['id']:
                    raise ValueError
                if not prior:
                    db.execute("INSERT INTO fixture_receipts VALUES(?,?,?)", (character,seq,pack['id']))
                skipped.discard(seq)
                added += int(existing is None)
            except OutsideRoster:
                db.execute("ROLLBACK TO candidate")
                if db.execute("SELECT 1 FROM fixture_receipts WHERE characterId=? AND seq=?",(character,seq)).fetchone():
                    issues.append(f"Conflicting record {seq}")
                else:
                    skipped.add(seq)
            except (ValueError, sqlite3.IntegrityError):
                db.execute("ROLLBACK TO candidate")
                issues.append(f"Check identity or item mapping at record {seq}")
            finally:
                db.execute("RELEASE candidate")

        count = db.execute("SELECT count(*) FROM fixture_receipts WHERE characterId=?", (character,)).fetchone()[0]
        missing = through-count-len(skipped)
        first = None
        if missing:
            first = 1
            for row in db.execute("SELECT seq FROM fixture_receipts WHERE characterId=? ORDER BY seq", (character,)):
                while first in skipped:
                    first+=1
                if row[0] != first:
                    break
                first += 1
            while first in skipped:
                first+=1
        next_check = now + (300 if missing or issues else 14400)
        report = dict(outsideRoster=sorted(skipped),through=through, missing=missing, firstMissing=first, added=added,
                      issues=issues[:10], issueCount=len(issues), checkedAt=now, nextCheck=next_check)
        db.execute("""INSERT INTO fixture_sync VALUES(?,?,?)
                      ON CONFLICT(characterId) DO UPDATE SET report=excluded.report,nextCheck=excluded.nextCheck""",
                   (character,next_check,json.dumps(report)))
        return report

    def sync(self, player, *, now=None, feed=None, scheduled=False):
        now = int(time()) if now is None else now
        feed = read_feed(self.path) if feed is None else feed
        with self.store.connect(write=True) as db:
            row = db.execute("""
                SELECT c.id,s.nextCheck,s.report FROM characters c
                LEFT JOIN fixture_sync s ON s.characterId=c.id
                WHERE c.playerId=? AND (c.id IN ('character-a','character-b')
                  OR EXISTS (SELECT 1 FROM verified_names v WHERE v.characterId=c.id))
            """, (player,)).fetchone()
            if not row or (row['id'] not in feed and not row['report']):
                if scheduled:
                    return
                raise HTTPException(404, "No test feed configured for this character")
            if scheduled and row['nextCheck'] and row['nextCheck'] > now:
                return
            return self._apply(db, row['id'], feed.get(row['id']), json.loads(row['report'] or '{}'), now)

    def poll(self, now=None):
        now = int(time()) if now is None else now
        feed = read_feed(self.path)
        with self.store.connect() as db:
            players = [r[0] for r in db.execute("""
                SELECT c.playerId,c.id,s.nextCheck FROM characters c
                LEFT JOIN fixture_sync s ON s.characterId=c.id WHERE s.nextCheck IS NULL OR s.nextCheck<=?
            """, (now,)) if r[1] in feed or r[2] is not None]
        for player in players:
            self.sync(player, now=now, feed=feed, scheduled=True)

    @asynccontextmanager
    async def lifespan(self, app):
        async def loop():
            while True:
                try:
                    await run_in_threadpool(self.poll)
                except sqlite3.Error:
                    logging.exception("Fixture polling failed, retrying in one minute")
                await asyncio.sleep(60)
        task = asyncio.create_task(loop())
        try:
            yield
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def install_tracker(app, tracker, identify):
    @app.get('/api/v1/tracker')
    def status(player: str = Depends(identify)):
        with tracker.store.connect() as db:
            row = db.execute("""SELECT report FROM fixture_sync s
                                JOIN characters c ON c.id=s.characterId WHERE c.playerId=?""", (player,)).fetchone()
        return json.loads(row[0]) if row else None

    @app.post('/api/v1/tracker/sync')
    async def refresh(request: Request, player: str = Depends(identify)):
        if await request.body():
            raise HTTPException(422, "Sync takes no input")
        return await run_in_threadpool(tracker.sync, player)
