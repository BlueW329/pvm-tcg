'use strict';
// Catalogue and isolated preview data. Only the API can issue participant copies.
function catalogue(set) {
  const decks = [...Object.keys(set.materials), 'Prismatic'];
  return Array.from({length:280}, (_,i)=>{
    const slot=i%52, row=set.slots[Math.floor(slot/4)], joker=i>=260;
    return {number:i+1, id:'base-'+String(i+1).padStart(3,'0'), deck:decks[Math.floor(i/52)],
      name:joker?set.jokers[i+1]:row.encounters[i%4], symbol:joker?'✦':'♠♦♥♣'[i%4],
      rank:joker?'Joker':row.rank, suit:joker?'Wildcard':set.suits[i%4], art:joker?i%12:slot===15?7:slot===17?2:slot%12};
  });
}
// Practice only. Real player seeds and draws never leave the server.
async function practiceDraw(seed,source,id){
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
async function sample(cards) {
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
  const copy=(n,owner='Noir')=>({designId:cards[n-1].id,ownerId:owner,earnedAt:date(n),openedAt:date(n)});
  const reward=id=>({...copy(rewards.get(id)),earnedAt:date(id),openedAt:date(id)});
  function snapshot() {
    const mine=original.concat(opened.map(id=>rewards.get(id))), team=[...mine,...extra];
    function scores(name,list,others) {
      const unique=[...new Set(list)];
      const rows=[{name,standard:unique.filter(n=>n<=260).length,joker:unique.filter(n=>n>260).length,mine:true},
        ...others.map(([name,standard,joker])=>({name,standard,joker}))].sort((a,b)=>b.standard-a.standard);
      rows.forEach((r,i)=>r.position=rows.findIndex(x=>x.standard===r.standard)+1);
      return rows;
    }
    const personal=original.map(n=>copy(n)).concat(opened.map(reward));
    return {packs:picks.filter(n=>!opened.includes(n)).map(id=>({id,earnedAt:date(id)})),
      personal,team:personal.concat(extra.map(n=>copy(n,'Ash'))),
      scores:{event:{name:'Winter Clan League',start:'2026-12-18T00:00:00Z',end:'2026-12-25T00:00:00Z'},
        players:scores('Noir',mine,[['Ember',32,1],['Vela',27,0],['Ash',17,1],['Oak',16,0],['Zephyr',11,0]]),
        teams:scores('Nightfall',team,[['Dawn Guard',44,1],['Frostborne',26,0]])}};
  }
  return {snapshot,open(id){
    if (!picks.includes(id)) throw Error('Unknown preview pack');
    if(!opened.includes(id)) opened.push(id);
    try { localStorage.setItem(storage,JSON.stringify(opened)); } catch {}
    return {copies:[reward(id)]};
  },reset(){opened=[];try{localStorage.removeItem(storage)}catch{}}};
}
