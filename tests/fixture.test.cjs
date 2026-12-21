const test = require('node:test');
const assert = require('node:assert/strict');
const set = require('../data/base-set.json');
const example = require('./fixtures/collection.json');

// These guard the example against catalogue drift. Backend behaviour needs integration tests.
test('sample design resolves to Dragon Zuk in the existing catalogue', () => {
  const d = example.design;
  const offset = d.setNumber - 1;
  const row = set.slots[Math.floor((offset % 52) / 4)];
  assert.equal(Object.keys(set.materials)[Math.floor(offset / 52)], d.material);
  assert.equal(row.rank, d.rank);
  assert.equal(set.suits[offset % 4], d.suit);
  assert.equal(row.encounters[offset % 4], d.encounter);
  assert.equal(d.encounter, example.drop.encounter);
});

test('sample personal and team views reference the same owned copy', () => {
  const { team, linkedPlayer, drop, design, expected } = example;
  const { copies, pack, binderCopyIds } = expected.afterOpen;
  assert.equal(linkedPlayer.characterId, drop.characterId);
  assert.equal(pack.playerId, linkedPlayer.playerId);
  assert.deepEqual(pack.sourceIds, [drop.sourceId]);
  assert.equal(pack.earnedAt, drop.occurredAt);
  assert.equal(copies.length, 1);
  assert.equal(copies[0].earnedAt, pack.earnedAt);
  assert.equal(copies[0].packId, pack.id);
  assert.equal(copies[0].designId, design.id);
  assert.equal(copies[0].ownerId, pack.playerId);
  assert.deepEqual(binderCopyIds[team.id], [copies[0].id]);
  for (const id of team.members) {
    assert.deepEqual(binderCopyIds[id], id === pack.playerId ? [copies[0].id] : []);
  }
});
