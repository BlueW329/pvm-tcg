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
function sample(cards) {
  const storage='pvm-preview-1';
  const picks=[3,8,14,24,209];
  let opened=[];
  try { opened=JSON.parse(localStorage.getItem(storage)||'[]').filter(n=>picks.includes(n)); } catch {}
  const original=[1,2,4,5,6,7,9,10,11,12,16,18,21,28,30,41,53,56,58,66,106,109,158,210,262];
  const extra=[3,8,13,14,19,25,55,61,72,107,114,135,157,164,188,209,211,269];
  const date=n=>new Date(Date.UTC(2026,11,20,8,n*7%720)).toISOString();
  const copy=(n,owner='Noir')=>({designId:cards[n-1].id,ownerId:owner,earnedAt:date(n),openedAt:date(n)});
  function snapshot() {
    const mine=original.concat(opened), team=[...mine,...extra];
    function scores(name,list,others) {
      const unique=[...new Set(list)];
      const rows=[{name,standard:unique.filter(n=>n<=260).length,joker:unique.filter(n=>n>260).length,mine:true},
        ...others.map(([name,standard,joker])=>({name,standard,joker}))].sort((a,b)=>b.standard-a.standard);
      rows.forEach((r,i)=>r.position=rows.findIndex(x=>x.standard===r.standard)+1);
      return rows;
    }
    return {packs:picks.filter(n=>!opened.includes(n)).map(id=>({id,earnedAt:date(id)})),
      personal:mine.map(n=>copy(n)),team:mine.map(n=>copy(n)).concat(extra.map(n=>copy(n,'Ash'))),
      scores:{event:{name:'Winter Clan League',start:'2026-12-18T00:00:00Z',end:'2026-12-25T00:00:00Z'},
        players:scores('Noir',mine,[['Ember',32,1],['Vela',27,0],['Ash',17,1],['Oak',16,0],['Zephyr',11,0]]),
        teams:scores('Nightfall',team,[['Dawn Guard',44,1],['Frostborne',26,0]])}};
  }
  return {snapshot,open(id){
    if (!picks.includes(id)) throw Error('Unknown preview pack');
    if(!opened.includes(id)) opened.push(id);
    try { localStorage.setItem(storage,JSON.stringify(opened)); } catch {}
    return {copies:[copy(id)]};
  },reset(){opened=[];try{localStorage.removeItem(storage)}catch{}}};
}
