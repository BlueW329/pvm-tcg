const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const set = require('../data/base-set.json');

test('five full decks and twenty bonus cards', () => {
  assert.deepEqual(set.slots.map(r=>r.rank), 'Ace King Queen Jack 10 9 8 7 6 5 4 3 2'.split(' '));
  assert.deepEqual(set.suits, ['Spades','Diamonds','Hearts','Clubs']);
  const names = set.slots.flatMap(row=>{
    assert.equal(row.encounters.length,4);
    return row.encounters;
  });
  assert.equal(new Set(names).size,52);
  assert.equal(names[0],'TzKal-Zuk');
  assert.deepEqual(Object.keys(set.materials),['Bronze','Steel','Mithril','Rune','Dragon']);
  assert.deepEqual(Object.keys(set.jokers).map(Number),Array.from({length:20},(_,i)=>261+i));
  assert.equal(set.jokers[279],'TzKal-Zuk');
  assert.equal(new Set(Object.values(set.jokers)).size,20);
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
