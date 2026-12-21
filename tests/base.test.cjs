const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const set = require('../data/base-set.json');

test('five full decks and twenty bonus cards', () => {
  assert.equal(Object.keys(set.encounters).length,52);
  assert.equal(Object.keys(set.designs).length,280);
  const all=Object.values(set.designs);
  assert.equal(new Set(all.map(d=>d.number)).size,280);
  for(const material of [...Object.keys(set.materials),'Prismatic']){
    const deck=all.filter(d=>d.material===material);
    assert.equal(new Set(deck.map(d=>d.slot)).size,material==='Prismatic'?20:52);
    for(const d of deck)for(const id of d.encounter_ids)assert.ok(set.encounters[id]);
  }
  assert.deepEqual(set.designs['base-009'].encounter_ids,set.designs['base-262'].encounter_ids);
  assert.deepEqual(set.designs['base-275'].encounter_ids,['yakamaru','beastmaster-durzag']);
  assert.equal(set.designs['base-279'].encounter_ids[0],'tzkal-zuk');
});

test('standard weights sum to 100 and palettes match', () => {
  assert.equal(Object.values(set.materials).reduce((a,b)=>a+b),100);
  const scope={window:{}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../assets/frames/palettes.js'),'utf8'),scope);
  assert.deepEqual(Object.keys(scope.window.PvMFrames),[...Object.keys(set.materials),'Prismatic']);
});

for (const name of ['studio','website']) test(name+' entry point has local dependencies and valid scripts',()=>{
  const dir=path.join(__dirname,'..',name);
  const html=fs.readFileSync(path.join(dir,'index.html'),'utf8');
  const links=[...html.matchAll(/(?:src|href)="([^"]+)"/g)];
  assert.ok(links.length>=4);
  for (const [,file] of links) {
    const source=fs.readFileSync(path.resolve(dir,file),'utf8');
    if(file.endsWith('.js')) new vm.Script(source,{filename:file});
  }
});
