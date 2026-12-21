const test = require('node:test');
const assert = require('node:assert/strict');
const set = require('../data/base-set.json');
const example = require('./fixtures/collection.json');

// These guard the example against catalogue drift. Backend behaviour needs integration tests.
test('sample design resolves to Dragon Zuk in the existing catalogue', () => {
  const d = example.design;
  const design=set.designs[d.id];
  assert.equal(design.number,d.setNumber);
  assert.equal(design.material,d.material);
  assert.equal(design.rank,d.rank);
  assert.equal(design.suit,d.suit);
  assert.equal(set.encounters[design.encounter_ids[0]],d.encounter);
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
