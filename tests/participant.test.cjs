const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const storage=new Map();
const scope={crypto:require('node:crypto').webcrypto, TextEncoder,
  localStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}};
const file=name=>fs.readFileSync(__dirname+'/../participant/'+name,'utf8');
vm.runInNewContext(file('model.js'),scope);
const cards=scope.catalogue(require('../data/base-set.json'));
test('participant catalogue covers all decks and preserves fixture IDs',()=>{
  for(const script of ['site.js','events.js','claims.js','drop-admin.js']){
    new vm.Script(file(script),{filename:script});
  }
  new vm.Script(fs.readFileSync(__dirname+'/../renderer/pvm-binder.js','utf8'),{filename:'pvm-binder.js'});
  assert.equal(new Set(cards.map(c=>c.id)).size,280);
  assert.equal(cards[208].id,'base-209');
  assert.equal(cards[208].name,'TzKal-Zuk');
  assert.equal(cards[278].deck,'Prismatic');
});
test('sample snapshot provides pack origins, active viewers and recent pulls',async()=>{
  const demo=await scope.sample(cards), snap=demo.snapshot();
  assert.ok(snap.packs.every(p=>p.encounter&&p.dropItem));
  assert.ok(Array.isArray(snap.scores.viewers)&&snap.scores.viewers.length>=1);
  assert.equal(snap.scores.viewers[0].name,'Noir');
  assert.ok(Array.isArray(snap.scores.recentPulls)&&snap.scores.recentPulls.length>=1);
  assert.ok(typeof snap.scores.teams[0].bosses==='number');
});
test('sample opening updates personal and shared collections once',async()=>{
  const demo=await scope.sample(cards), before=demo.snapshot();
  const id=before.packs[0].id;
  demo.open(id);demo.open(id);
  const after=demo.snapshot();
  for(const k of ['personal','team'])assert.equal(after[k].length,before[k].length+1);
  assert.equal(after.packs.length,before.packs.length-1);
  demo.reset();
  assert.equal(demo.snapshot().packs.length,before.packs.length);
});
test('practice and server agree on standard-v1 vectors',async()=>{
  const seed=Uint8Array.from({length:32},(_,i)=>i);
  const numbers=await Promise.all([0,1,2,3,4].map(n=>scope.practiceDraw(seed,'fixture',n)));
  assert.deepEqual(numbers,[54,105,208,56,25]);
});
test('reset and reload preserve rewards even in reverse order',async()=>{
  storage.clear();
  const demo=await scope.sample(cards);
  const expected=new Map(demo.snapshot().packs.map(p=>[p.id,demo.open(p.id).copies[0]]));
  demo.reset();
  const restored=await scope.sample(cards);
  for(const p of restored.snapshot().packs.reverse()){
    const reward=restored.open(p.id).copies[0];
    assert.deepEqual(reward,expected.get(p.id));
    assert.equal(reward.earnedAt,p.earnedAt);
  }
});
test('upgrading preserves previously opened practice packs',async()=>{
  storage.clear();
  storage.set('pvm-preview-1','[209]');
  const demo=await scope.sample(cards);
  assert.equal(demo.snapshot().personal.at(-1).designId,'base-209');
  demo.reset();
  assert.equal(demo.open(209).copies[0].designId,'base-209');
});
test('catalogue order, names and ranks do not define card identity',()=>{
  const set=structuredClone(require('../data/base-set.json'));
  set.designs=Object.fromEntries(Object.entries(set.designs).reverse());
  set.encounters.araxxor='Renamed';
  set.designs['base-009'].rank='Changed';
  const byId=new Map(scope.catalogue(set).map(c=>[c.id,c]));
  assert.equal(byId.get('base-009').name,'Renamed');
  assert.equal(byId.get('base-262').name,'Araxxor');
  assert.equal(byId.get('base-275').name,'Liberation of Mazcab');
});
