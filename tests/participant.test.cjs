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
const MODULES=[
  'model.js','finishes.js','navigation.js','binder.js','inspect.js','goblin-art.js','emporium.js','packs.js',
  'hiscores.js','admin.js','events.js','claims.js','drop-admin.js','reforge.js','league.js','preview.js','site.js'
];
test('participant catalogue covers all decks, scripts compile and load in dependency order',()=>{
  const html=file('index.html');
  let previous=-1;
  for(const script of MODULES){
    const source=file(script);
    new vm.Script(source,{filename:script});
    const position=html.indexOf('/participant/'+script);
    assert.ok(position>previous, 'Missing or out-of-order script: '+script);
    previous=position;
  }
  new vm.Script(fs.readFileSync(__dirname+'/../renderer/pvm-binder.js','utf8'),{filename:'pvm-binder.js'});
  assert.equal(new Set(cards.map(c=>c.id)).size,280);
  assert.equal(cards[208].id,'base-209');
  assert.equal(cards[208].name,'TzKal-Zuk');
  assert.equal(cards[278].deck,'Prismatic');
});
function dropsHarness(){
  const nodes=new Map();
  function makeEl(id){
    return {
      id,value:'',innerHTML:'',textContent:'',hidden:false,open:false,scrollTop:0,isConnected:true,
      dataset:{mode:'server'},style:{setProperty(){},removeProperty(){}},
      classList:{toggle(){},add(){},remove(){},contains(){return false}},
      setAttribute(){},addEventListener(){},replaceChildren(){this.innerHTML=''},
      insertAdjacentHTML(_,h){this.innerHTML+=h},
      showModal(){this.open=true},close(){this.open=false},
      querySelector(sel){
        if(sel==='#dropsWorkspace')return nodes.get('dropsWorkspace');
        if(sel==='#reviewStatus')return {textContent:'',scrollIntoView(){}};
        return null;
      },
      querySelectorAll(){return []}
    };
  }
  for(const id of ['main','modal','detail','nav','profile','eventBar','status','close','lite','mode']){
    nodes.set(id,makeEl(id));
  }
  const env={
    crypto:require('node:crypto').webcrypto,TextEncoder,URL,URLSearchParams,FormData:class{},
    setTimeout:()=>1,clearTimeout(){},setInterval:()=>1,clearInterval(){},
    location:{search:'',hash:'#drops',pathname:'/',assign(){}},
    history:{pushState(){},replaceState(){}},
    window:{addEventListener(){}},
    matchMedia:()=>({matches:false,onchange:null}),
    document:{
      documentElement:{dataset:{mode:'server'}},
      body:{classList:{toggle(){}}},
      hidden:false,
      getElementById:id=>{
        if(!nodes.has(id))nodes.set(id,makeEl(id));
        return nodes.get(id);
      },
      querySelector:()=>null,
      addEventListener(){}
    },
    fetch:async url=>{
      const body=url.includes('/events')?{now:'2026-12-22T12:00:00Z',events:[{id:'ev1',name:'Bingo',start:'2026-12-20T00:00:00Z',end:'2026-12-25T00:00:00Z',closes:'2026-12-19T00:00:00Z',submitted:'2026-12-18T00:00:00Z',team:'North',banned:false}]}:
        url.includes('/me')?{username:'u1',playerId:'p1',character:'Noir'}:
        url.includes('/packs')?[]:
        url.includes('/binder')?{copies:[]}:
        url.includes('/hiscores')?{event:null,players:[],teams:[],viewers:[],recentPulls:[]}:
        url.includes('/claims')?{event:{id:'ev1',name:'Bingo',start:'2026-12-20T00:00:00Z',end:'2026-12-25T00:00:00Z'},admin:false,reviewer:true,registered:true,now:'2026-12-22T12:00:00Z',items:[{id:'c1',item:'Wand of the praesul',quantity:1,occurredAt:'2026-12-22T10:00:00Z',status:'pending',player:'Noir',boss:'Nex, Angel of Death',revoked:0,duplicate:false}],more:false,waiting:1,bosses:{}}:
        {};
      return {ok:true,status:200,json:async()=>body};
    }
  };
  for(const script of ['model.js','finishes.js','navigation.js','binder.js','inspect.js','goblin-art.js','emporium.js','packs.js','hiscores.js','admin.js','events.js','claims.js','drop-admin.js','reforge.js','league.js']){
    vm.runInNewContext(file(script),env,{filename:script});
  }
  vm.runInNewContext(`cards = ${JSON.stringify(cards.slice(0,5))};`,env);
  return {env,nodes,makeEl};
}

test('refreshing while on Drops does not deadlock on busy lock',async()=>{
  const {env,nodes}=dropsHarness();
  // First refresh sets up #drops from location.hash while run() holds busy=true.
  await env.run(()=>env.refresh());
  assert.ok(!nodes.get('dropsWorkspace').innerHTML.includes('Loading event drops'),
    'Initial load under run(refresh) must not leave Drops stuck loading');
  assert.ok(nodes.get('dropsWorkspace').innerHTML.includes('Wand of the praesul'));
  // Second explicit refresh while already on Drops must also reload cleanly under busy=true.
  nodes.delete('dropsWorkspace');
  await env.run(()=>env.refresh());
  assert.ok(nodes.get('dropsWorkspace').innerHTML.includes('Wand of the praesul'),
    'Refreshing on Drops tab must complete dropPanel load under busy lock');
});
// Hold just the first request. The next visit can finish before the first
// response returns, even though both workspaces use the same DOM id.
test('late Drops responses cannot reopen a dialog or overwrite a later visit',async()=>{
  for(const destination of ['away','return','return-error']){
    const {env,nodes,makeEl}=dropsHarness();
    await env.run(()=>env.refresh());
    const fetch=env.fetch;
    let finish;
    env.fetch=url=>new Promise((resolve,reject)=>{
      finish=()=>destination==='return-error'?reject(Error('stale failure')):resolve(fetch(url));
    });
    const first=env.dropsMain();
    assert.equal(typeof finish,'function');
    const old=nodes.get('dropsWorkspace');
    old.isConnected=false;
    nodes.set('dropsWorkspace',null);
    env.fetch=fetch;
    if(destination!=='away'){
      nodes.set('dropsWorkspace',makeEl('dropsWorkspace'));
      await env.dropsMain();
      nodes.get('dropsWorkspace').innerHTML='New review in progress';
    }
    finish();
    await first;
    assert.equal(nodes.get('modal').open,false);
    if(destination!=='away')assert.equal(nodes.get('dropsWorkspace').innerHTML,'New review in progress');
  }
});

test('the explicit Drops dialog still works above the full-page workspace',async()=>{
  const {env,nodes}=dropsHarness();
  await env.run(()=>env.refresh());
  const page=nodes.get('dropsWorkspace');
  const before=page.innerHTML;
  await env.run(()=>env.dropPanel('queue',0,'',nodes.get('detail')));
  assert.equal(nodes.get('modal').open,true);
  assert.match(nodes.get('detail').innerHTML,/Review queue/);
  assert.equal(page.innerHTML,before);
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

test('forge filters unavailable copies and distinguishes matching sets from random recipes',()=>{
  const {env}=dropsHarness();
  const designs=new Map(cards.map(c=>[c.id,c]));
  const rows=['001','001','001','002','003','053'].map((n,i)=>({design:'base-'+n,forgeable:true,id:String(i)}));
  const league={cards:[...rows,{design:'base-001',forgeable:false}],recipes:{targeted:3,random:5}};
  assert.equal(env.forgeChoices(league,designs,'targeted','Bronze',[]).length,3);
  assert.equal(env.forgeChoices(league,designs,'random','Bronze',[]).length,5);
  assert.equal(env.forgeChoices(league,designs,'targeted','Steel',[]).length,0);
});

test('reforge preview, cancellation and server receipt for a non-captain',async()=>{
  const {env,nodes}=dropsHarness();
  env.allCards=cards;
  vm.runInNewContext("cards=allCards; selectedEvent='e';",env);
  const items=['a','b','c'].map(id=>({design:'base-001',id,forgeable:true}));
  const league={round:1,team:'West',cards:items,recipes:{targeted:3,random:5}};
  let calls=0;
  env.api=async(path,body)=>{
    calls++;
    assert.equal(path,'league');
    assert.equal(body.recipe,'targeted');
    assert.deepEqual(Array.from(body.ids),['a','b','c']);
    return {receipt:{id:'out',design:'base-053'}};
  };
  env.refresh=async()=>{};
  env.forgePanel(league,'e',new Map(cards.map(c=>[c.id,c])),id=>id);
  const submit=nodes.get('commitForge');
  assert.equal(submit.disabled,true);
  for(let i=0;i<3;i++)nodes.get('ingredients').onclick({target:{dataset:{add:'0'}}});
  assert.match(nodes.get('forgePreview').textContent,/base-053/);
  assert.equal(submit.disabled,false);
  env.confirm=()=>false;
  await submit.onclick();
  assert.equal(calls,0);
  env.confirm=()=>true;
  await submit.onclick();
  assert.equal(calls,1);
  assert.match(nodes.get('detail').innerHTML,/REFORGED/);
});

test('personal event filter scopes copies by earn time and preserves all-time inventory',()=>{
  const {env}=dropsHarness();
  const active={name:'Repeated name',start:'2090-01-01T00:00:00Z',end:'2090-01-15T00:00:00Z'};
  const copies=[
    {designId:'a',id:'late-open',earnedAt:'2089-12-31T23:59:59Z',openedAt:active.start,event:active.name},
    {designId:'a',id:'start',earnedAt:active.start},
    {designId:'b',id:'end',earnedAt:active.end,event:active.name},
    {designId:'c',id:'last',earnedAt:'2090-01-14T23:59:59.999Z'}
  ];
  env.personal=env.indexCopies(copies);
  vm.runInNewContext('data={personal};',env);
  assert.equal(env.personalCopies(active),env.personal);
  vm.runInNewContext('eventOnly=true;',env);
  const filtered=env.personalCopies(active);
  assert.deepEqual([...filtered.keys()],['a','c']);
  assert.equal(filtered.get('a').length,1);
  assert.equal(filtered.get('a')[0].id,'start');
  assert.equal(env.personalCopies(null),env.personal);
  assert.equal(env.personal.get('a').length,2);
});

test('league groups thousands of copies and keeps trades and hand edits on eligible IDs',()=>{
  const context={};
  vm.runInNewContext(file('league.js'),context);
  const copies=Array.from({length:5000},(_,i)=>({id:String(i),design:'base-001',until:0}));
  copies[0].exhausted=true;
  copies[1].reserved=true;
  copies[2].until=2;
  copies[4].reforged='targeted';
  const event={cards:copies,scored:true,dual:true,round:2};
  const groups=context.leagueGroups(event);
  assert.equal(groups.length,1);
  const [g]=groups;
  assert.equal(g.ready,4997);
  assert.equal(g.spent,1);
  assert.equal(g.reserved,1);
  assert.equal(g.cooling,1);
  assert.equal(g.next.id,'4');
  assert.equal(g.trades.size,2);
  assert.equal(g.trades.get('Natural').id,'3');
  assert.equal(g.trades.get('Natural').count,4996);
  assert.equal(g.trades.get('Reforged').id,'4');
  event.hand={ids:['1']};
  const [edit]=context.leagueGroups(event);
  assert.equal(edit.next.id,'1');
  assert.equal(edit.trades.get('Natural').id,'3');
  assert.equal(edit.ready,4998);
});

test('sealed Joker has frequent dialogue even after the achievement',()=>{
  const context={};
  vm.runInNewContext(file('packs.js'),context);
  const line=context.veilLine;
  assert.equal(line(50),'BUY KEYS');
  assert.equal(line(69),'Nice.');
  assert.match(line(1000),/Pride and Accomplishment/);
  let previous=0,last;
  for(let i=1;i<=20000;i++){
    const text=line(i);
    if(!text)continue;
    assert.ok(i-previous<=10);
    assert.notEqual(text,last);
    previous=i;
    last=text;
  }
  assert.equal(previous,20000);
});
test('cosmetic finish labels, variation counters and sealed matte-black Jokers stay spoiler-safe',()=>{
  const {env}=dropsHarness();
  const baseSet=require('../data/base-set.json');
  vm.runInNewContext(`finishCatalogue = ${JSON.stringify({
    version:'finish-v1',
    bronzeFullArt:['base-001','base-029'],
    standard:Array.from({length:10},(_,i)=>({id:'s'+i})),
    bronzeChase:Array.from({length:5},(_,i)=>({id:'c'+i})),
    joker:Array.from({length:5},(_,i)=>({id:'j'+i}))
  })};`,env);
  assert.equal(env.finishLabel({coverage:'reverse',pattern:'rune-sigil',fullArt:false}),'Reverse Holo · Rune Sigil');
  assert.equal(env.finishLabel({coverage:'holo',pattern:'galaxy',fullArt:true}),'Full Art · Holo · Galaxy');
  assert.equal(env.finishLabel({coverage:'normal',pattern:'none',fullArt:false}),'Normal');
  const copies=[
    {id:'1',designId:'base-001',finish:{id:'s0',coverage:'normal',pattern:'none'}},
    {id:'2',designId:'base-001',finish:{id:'s0',coverage:'normal',pattern:'none'}},
    {id:'3',designId:'base-001',finish:{id:'c1',coverage:'holo',pattern:'traditional',fullArt:true}}
  ];
  const summary=env.variationSummary('base-001',copies,{});
  assert.deepEqual(JSON.parse(JSON.stringify(summary)),{obtained:2,total:15});
  assert.equal(env.variationSummary('joker-sealed',[{id:'j1',designId:'joker-sealed',sealed:true}],{}),null);
  const sealedHtml=env.art(env.SEALED_JOKER_CARD,2,'thumb',{sealed:true});
  assert.match(sealedHtml,/sealedMonolith/);
  assert.doesNotMatch(sealedHtml,/base-2[678]/);
  const installedCard={...scope.catalogue(baseSet)[0],installed:true,assetRev:'deadbeef1234'};
  assert.match(env.art(installedCard,1,'front'),/\?v=deadbeef1234"/);
});

test('sealed Jokers count once in trade projections and cannot be offered or played',()=>{
  const context={SEALED_JOKER_ID:'joker-sealed'};
  vm.runInNewContext(file('league.js'),context);
  const event={scored:true,dual:true,round:1,rules:{joker:5,weights:[3,4,5,7,9]},
    cards:[1,2].map(id=>({id,design:'joker-sealed',sealed:true}))};
  const [group]=context.leagueGroups(event);
  assert.equal(group.ready,0);
  assert.equal(group.trades.size,0);
  assert.equal(context.binderValue(event,new Map(),event.cards.map(c=>c.design)),5);
});

async function eventFixture(){
  const env={...scope};
  vm.runInNewContext("const decks=['Bronze','Steel','Mithril','Rune','Dragon','Prismatic'];"+file('finishes.js')+file('league.js')+file('preview.js'),env);
  return env.practiceEvent(cards,await scope.sample(cards));
}
test('practice approvals credit separate copies, preserve spoilers and reveal without rerolling',async()=>{
  storage.clear();
  const demo=await eventFixture();
  const before=demo.snapshot();
  assert.equal(before.teamMeta.hiddenCount,11);
  demo.approve();
  demo.approve();
  assert.equal(demo.snapshot().teamMeta.hiddenCount,14);
  const approved=demo.snapshot();
  assert.equal(approved.scores.teams.find(r=>r.mine).total,before.scores.teams.find(r=>r.mine).total+9);
  const inbox=approved.packs;
  assert.deepEqual([...inbox.map(p=>p.count)],[4,3,4,3]);
  const all=demo.command('league?spoilers=true');
  const sealed=all.cards.find(c=>c.sealed);
  assert.equal(sealed.design,'joker-sealed');
  const result=demo.open(inbox[0].id);
  assert.ok(result.pack.spotlight);
  assert.equal(result.copies[3].sealed,true);
  assert.deepEqual(demo.open(inbox[0].id),result);
  const opened=demo.snapshot();
  assert.equal(opened.personal.length,before.personal.length+4);
  assert.equal(opened.team.length,before.team.length+4);
  assert.equal(opened.scores.teams.find(r=>r.mine).total,approved.scores.teams.find(r=>r.mine).total);
  assert.notEqual(opened.team.at(-1).id,opened.personal.at(-1).id);
  demo.command('events/practice/release-jokers',{});
  const restored=await eventFixture();
  assert.equal(restored.snapshot().personal.at(-1).designId,'base-261');
  assert.equal(restored.snapshot().personal.at(-1).id,result.copies[3].id);
  const {suggestedHand}=restored.command('league');
  assert.equal(suggestedHand.value,14);
  restored.command('league',{action:'submit',ids:suggestedHand.ids});
  const settled=restored.command('league',{action:'settle'});
  assert.equal(settled.cards.filter(c=>c.exhausted).length,5);
  assert.equal(settled.history[0].points,14);
  assert.throws(()=>restored.command('league',{action:'submit',ids:suggestedHand.ids}));
  assert.ok(!restored.snapshot().personal.some(c=>c.exhausted));
  assert.throws(()=>restored.command('competition/admin'));
});
test('practice reforge, trade and score reveal stay in their own inventories',async()=>{
  storage.clear();
  const demo=await eventFixture();
  const initial=demo.command('league');
  const set=list=>list.filter(c=>c.design==='base-005').map(c=>c.id);
  const personal=demo.command('league',{action:'reforge',inventory:'personal',recipe:'targeted',ids:set(initial.personal)});
  assert.equal(personal.receipt.design,'base-057');
  assert.equal(set(personal.cards).length,3);
  assert.equal(set(personal.personal).length,0);
  const payment=set(personal.cards)[0];
  const traded=demo.command('league',{action:'accept',offer:1,ids:[payment]});
  assert.equal(traded.tokens,2);
  assert.equal(set(traded.cards).length,2);
  assert.equal(traded.standings.find(r=>!r.mine).total,null);
  demo.command('league',{action:'visibility',mode:'full',breakdown:true});
  assert.equal(demo.snapshot().scores.teams.find(r=>!r.mine).total,105);
  demo.reset();
  assert.equal(demo.command('league').tokens,3);
  assert.equal(demo.snapshot().scores.visibility.mode,'hidden');
});
