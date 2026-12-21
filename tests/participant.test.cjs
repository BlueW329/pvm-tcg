const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const scope={};
const file=name=>fs.readFileSync(__dirname+'/../participant/'+name,'utf8');
vm.runInNewContext(file('model.js'),scope);
const cards=scope.catalogue(require('../data/base-set.json'));
test('participant catalogue covers all decks and preserves fixture IDs',()=>{
  new vm.Script(file('site.js'));
  assert.equal(new Set(cards.map(c=>c.id)).size,280);
  assert.equal(cards[208].id,'base-209');
  assert.equal(cards[208].name,'TzKal-Zuk');
  assert.equal(cards[278].deck,'Prismatic');
});
test('sample opening updates personal and shared collections once',()=>{
  const demo=scope.sample(cards), before=demo.snapshot();
  const id=before.packs[0].id;
  demo.open(id);demo.open(id);
  const after=demo.snapshot();
  for(const k of ['personal','team'])assert.equal(after[k].length,before[k].length+1);
  assert.equal(after.packs.length,before.packs.length-1);
  demo.reset();
  assert.equal(demo.snapshot().packs.length,before.packs.length);
});
