// Catalogue and isolated preview data. Only the API can issue participant copies.
export function catalogue(set) {
  const symbols={Spades:'♠',Diamonds:'♦',Hearts:'♥',Clubs:'♣',Wildcard:'✦'};
  return Object.entries(set.designs).map(([id,d])=>({
    ...d,id,deck:d.material,name:d.title||set.encounters[d.encounter_ids[0]],symbol:symbols[d.suit]
  })).sort((a,b)=>a.number-b.number);
}
// Practice only. Real player seeds and draws never leave the server.
export async function practiceDraw(seed,source,id){
  const key=await crypto.subtle.importKey('raw',seed,{name:'HMAC',hash:'SHA-256'},false,['sign']);
  for(let attempt=0;;attempt++){
    const message=JSON.stringify(['standard-v1',source,String(id),0,attempt]);
    const bytes=await crypto.subtle.sign('HMAC',key,new TextEncoder().encode(message));
    const value=new DataView(bytes).getUint32(0);
    if(value>=Math.floor(2**32/5200)*5200)continue;
    const weight=Math.floor(value%5200/52);
    return 1+52*[50,77,92,98].filter(n=>weight>=n).length+value%52;
  }
}
export async function sample(cards) {
  const storage='pvm-preview-1';
  const picks=[3,8,14,24,209]; // Stable practice pack IDs from the original preview.
  let opened=[],state;
  try {
    opened=[...new Set(JSON.parse(localStorage.getItem(storage)||'[]').filter(n=>picks.includes(n)))];
    state=JSON.parse(localStorage.getItem('pvm-practice-seed'));
  } catch {}
  if(!Array.isArray(state?.seed)||state.seed.length!==32){
    // Retain every reward already revealed in the old, fixed demo.
    state={seed:Array.from(crypto.getRandomValues(new Uint8Array(32))),legacy:opened.slice()};
    try { localStorage.setItem('pvm-practice-seed',JSON.stringify(state)); } catch {}
  }
  const rewards=new Map(await Promise.all(picks.map(async id=>[id,
    state.legacy.includes(id)?id:await practiceDraw(new Uint8Array(state.seed),'preview',id)])));
  const original=[1,2,4,5,6,7,9,10,11,12,16,18,21,28,30,41,53,56,58,66,106,109,158,210,262];
  const extra=[3,8,13,14,19,25,55,61,72,107,114,135,157,164,188,209,211,269];
  const date=n=>new Date(Date.UTC(2026,11,20,8,n*7%720)).toISOString();
  const byNumber=new Map(cards.map(c=>[c.number,c.id]));
  const copy=(n,owner='Noir')=>({designId:byNumber.get(n),ownerId:owner,earnedAt:date(n),openedAt:date(n)});
  const reward=id=>({...copy(rewards.get(id)),earnedAt:date(id),openedAt:date(id)});
  const packOrigins={
    3:{encounter:'Araxxi',dropItem:'Spider leg top',verifiedBy:'Ember'},
    8:{encounter:'Nex, Angel of Death',dropItem:'Wand of the praesul',verifiedBy:'Vela'},
    14:{encounter:'Kerapac',dropItem:'Fractured Staff piece',verifiedBy:'Ember'},
    24:{encounter:'Raksha',dropItem:'Greater Ricochet codex',verifiedBy:'Vela'},
    209:{encounter:'TzKal-Zuk',dropItem:'zekKiln cape',verifiedBy:'Ember'}
  };
  const byId=new Map(cards.map(c=>[c.id,c]));
  function tally(numbers){
    const unique=[...new Set(numbers)];
    const tiers={};
    const bosses=new Set();
    for(const n of unique){
      const c=cards.find(x=>x.number===n);
      if(!c)continue;
      tiers[c.deck]=(tiers[c.deck]||0)+1;
      if(n<=260)bosses.add(c.slot);
    }
    return {standard:unique.filter(n=>n<=260).length,joker:unique.filter(n=>n>260).length,bosses:bosses.size,tiers};
  }
  function snapshot() {
    const mine=original.concat(opened.map(id=>rewards.get(id))), team=[...mine,...extra];
    function scores(name,list,others) {
      const myStats=tally(list);
      const rows=[{name,...myStats,mine:true},
        ...others.map(([n,standard,joker,bosses,tiers])=>({name:n,standard,joker,bosses,tiers}))].sort((a,b)=>b.standard-a.standard);
      rows.forEach(r=>r.position=rows.findIndex(x=>x.standard===r.standard)+1);
      return rows;
    }
    const personal=original.map(n=>copy(n)).concat(opened.map(reward));
    const allTeam=personal.concat(extra.map(n=>copy(n,'Ash')));
    const recentPulls=allTeam.slice(-6).reverse().map(cp=>{
      const c=byId.get(cp.designId);
      return {collector:cp.ownerId,team:'Nightfall',title:c?.name||'Card',material:c?.deck||'Bronze',
        kind:c?.number>260?'joker':'standard',number:c?.number||1,obtainedAt:cp.openedAt};
    });
    return {packs:picks.filter(n=>!opened.includes(n)).map(id=>({id,earnedAt:date(id),...packOrigins[id]})),
      personal,team:allTeam,
      scores:{event:{name:'Winter Clan League',start:'2026-12-18T00:00:00Z',end:'2026-12-25T00:00:00Z'},
        players:scores('Noir',mine,[
          ['Ember',32,1,24,{Dragon:2,Rune:5,Mithril:8,Steel:8,Bronze:9,Prismatic:1}],
          ['Vela',27,0,21,{Dragon:1,Rune:4,Mithril:6,Steel:7,Bronze:9}],
          ['Ash',17,1,15,{Dragon:2,Rune:1,Mithril:2,Steel:3,Bronze:9,Prismatic:1}],
          ['Oak',16,0,14,{Rune:2,Mithril:3,Steel:5,Bronze:6}],
          ['Zephyr',11,0,10,{Mithril:2,Steel:3,Bronze:6}]
        ]),
        teams:scores('Nightfall',team,[
          ['Dawn Guard',44,1,33,{Prismatic:1,Dragon:4,Rune:7,Mithril:10,Steel:11,Bronze:12}],
          ['Frostborne',26,0,20,{Dragon:1,Rune:3,Mithril:6,Steel:7,Bronze:9}]
        ]),
        recentPulls,
        viewers:[
          {name:'Noir',team:'Nightfall',mine:true,secondsAgo:0},
          {name:'Ember',team:'Dawn Guard',mine:false,secondsAgo:95},
          {name:'Vela',team:'Dawn Guard',mine:false,secondsAgo:340}
        ]}};
  }
  return {snapshot,open(id){
    if (!picks.includes(id)) throw Error('Unknown preview pack');
    if(!opened.includes(id)) opened.push(id);
    try { localStorage.setItem(storage,JSON.stringify(opened)); } catch {}
    return {copies:[reward(id)]};
  },reset(){opened=[];try{localStorage.removeItem(storage)}catch{}}};
}
