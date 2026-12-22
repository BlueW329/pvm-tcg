import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from backend.collection import Collection
from backend.local import FIXTURE, make_app, record_drop, seed
from backend.moderation import set_role


class ModerationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Collection(Path(tmp.name) / "test.sqlite")
        seed(self.store)
        with self.store.connect(write=True) as db:
            db.execute("INSERT INTO teams VALUES('other')")
            db.execute("INSERT INTO players VALUES('player-c','other')")
            db.execute("INSERT INTO characters VALUES('character-c','player-c')")
            for suffix in 'abc':
                db.execute("INSERT INTO verified_names VALUES(?,?,0)",
                           ('Hero ' + suffix, 'character-' + suffix))
        self.tokens = {s: 'player-' + s for s in 'abc'}
        self.client = TestClient(make_app(self.store, self.tokens), base_url='http://localhost/api/v1/')
        self.pack = record_drop(self.store, FIXTURE['drop'])
        self.key = self.pack['id']
        self.path = 'moderation/awards/' + self.key + '/reverse'
        set_role(self.store, 'Hero b', 'moderator')
        set_role(self.store, 'Hero c', 'moderator')

    def request(self, who, path, body=None):
        headers = {'Authorization': 'Bearer ' + who}
        if body is None:
            return self.client.get(path, headers=headers)
        return self.client.post(path, headers=headers, json=body)

    def test_scope_and_validation(self):
        for who, status in [('a', 403), ('c', 404)]:
            self.assertEqual(self.request(who, self.path, {'reason':'duplicate'}).status_code, status)
        self.assertEqual(self.request('a', 'moderation/awards').status_code, 403)
        self.assertEqual(self.request('c', 'moderation/awards').json(), [])
        self.assertEqual(self.client.get('moderation/awards').status_code, 401)
        self.assertEqual(self.client.post('packs/' + self.key + '/open',
                         headers={'Authorization':'Bearer b'}).status_code, 404)
        for body in [{'reason':'  '}, {'reason':'bad', 'actor':'a'}, {'reason':'a'*501}]:
            self.assertEqual(self.request('b', self.path, body).status_code, 422)
        set_role(self.store, 'Hero b', 'member')
        self.assertEqual(self.request('b', self.path, {'reason':'error'}).status_code, 403)
        self.assertEqual(self.store.pending('player-a'), [self.pack])

    def test_pending_reversal_survives_retry_and_restart(self):
        def reverse(_):
            return self.request('b', self.path, {'reason':' Duplicate log '}).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(reverse, range(2))), [200, 409])
        reopened = Collection(self.store.path)
        self.assertEqual(reopened.pending('player-a'), [])
        with self.assertRaises(LookupError):
            reopened.open_pack('player-a', self.key)
        replay = record_drop(reopened, FIXTURE['drop'])
        self.assertEqual((replay['id'], replay['state']), (self.key, 'reversed'))
        self.assertEqual(reopened.pending('player-a'), [])
        row, = self.request('b', 'moderation/awards?q=' + self.key).json()
        self.assertEqual(row['reason'], 'Duplicate log')
        self.assertEqual(row['actor'], 'player-b')
        self.assertTrue(row['reversedAt'].endswith('Z'))

    def test_opened_reversal(self):
        copy, = self.store.open_pack('player-a', self.key)['copies']
        def score():
            scores = self.request('a', 'hiscores').json()
            return next(t['standard'] + t['joker'] for t in scores['teams'] if t['mine'])
        self.assertEqual(score(), 1)
        self.assertEqual(self.request('b', self.path, {'reason':'wrong character'}).status_code, 200)
        self.assertEqual(score(), 0)
        self.assertFalse(self.request('a', 'binder').json()['copies'])
        self.assertFalse(self.request('b', 'team/binder').json()['copies'])
        row, = self.request('b', 'moderation/awards?q=Hero%20a').json()
        self.assertEqual(row['copies'][0]['copyId'], copy['id'])
        self.assertEqual(row['drops'][0]['sourceId'], FIXTURE['drop']['sourceId'])
        self.assertEqual(row['earnedAt'], self.pack['earnedAt'])
        with self.assertRaises(LookupError):
            self.store.open_pack('player-a', self.key)
