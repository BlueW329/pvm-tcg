// Only bundled into the offline HTML. No credentials, uploads or server calls.
import { $, decks, esc, refresh, run, show, state } from './navigation.js';
import { SEALED_JOKER_CARD, SEALED_JOKER_ID } from './finishes.js';
import { binderValue, leaguePanel } from './league.js';
import { practiceHand } from './preview.js';

const seed=JSON.parse(document.getElementById('fixtures').textContent);
const {roster,assets,images,event,rules,recipes}=seed;
const teams=Object.keys(seed.shared);
const key='pvm-showcase-2-'+event.id;
const fresh=()=>({
  name:'Noir',round:2,opened:[],released:false,claims:structuredClone(seed.claims),
  history:structuredClone(seed.history),visibility:seed.visibility,changes:[],hands:{},
  tokens:Object.fromEntries(teams.map(t=>[t,rules.cap])),offers:[],spent:[],added:[],moves:{}
});
let session=fresh();
try{session=JSON.parse(localStorage.getItem(key))||session}catch{}
function save(){
  try{localStorage.setItem(key,JSON.stringify(session))}catch{}
}
const name=()=>session.name;
const team=()=>roster[name()][0];
const role=()=>roster[name()][1];
const admin=()=>role()==='Organiser';
const waiting=()=>session.claims.filter(c=>['pending','escalated'].includes(c.status));
const stamp=days=>new Date(Date.parse(event.start)+86400000*days).toISOString();
const now=()=>stamp(Math.min(14,(session.round-1)*3+1));
const unopened=id=>seed.packs.some(p=>p.id===id)&&!session.opened.includes(id);
function credited(id){
  const claim=session.claims.find(c=>c.packId===id);
  return !claim||claim.status==='approved';
}
const faces=new Map();
function inventory(owner,includePending=false){
  const personal=Object.hasOwn(roster,owner);
  const copies=personal?seed.personal[owner]:Object.values(seed.shared).flat();
  return copies.concat(session.added).filter(c=>{
    if((session.moves[c.id]||c.ownerId)!==owner||session.spent.includes(c.id))return false;
    const pack=c.personalPack||c.packId;
    if(!credited(pack))return false;
    return includePending||!unopened(pack)||(!personal&&c.collector!==name());
  }).map(c=>{
    const row={...c,ownerId:owner,exhausted:session.history.find(h=>h.ids.includes(c.id))?.round};
    if(!session.released&&faces.get(c.designId).deck==='Prismatic')
      Object.assign(row,{designId:SEALED_JOKER_ID,sealed:true,finish:null});
    return row;
  });
}
function board(){
  const {mode,breakdown}=session.visibility;
  const rows=teams.map(t=>{
    const ids=new Set(inventory(t,true).map(c=>c.designId));
    const slots=decks.slice(0,5).map(d=>[...ids].filter(k=>faces.get(k).deck===d).length);
    const poker=session.history.filter(h=>h.team===t).reduce((n,h)=>n+h.points,0);
    const binder=binderValue({rules},faces,ids);
    const base=slots.reduce((n,x,i)=>n+x*rules.weights[i],0);
    const jokerPoints=[...ids].some(k=>faces.get(k).deck==='Prismatic')?rules.joker:0;
    return {team:t,mine:t===team(),slots,poker,base,bonus:binder-base-jokerPoints,jokerPoints,total:binder+poker};
  }).sort((a,b)=>mode==='hidden'?a.team.localeCompare(b.team):b.total-a.total);
  return rows.map(r=>{
    const position=mode==='hidden'?null:rows.findIndex(x=>x.total===r.total)+1;
    return r.mine||mode==='full'&&breakdown?{...r,position}:{team:r.team,position,total:mode==='full'?r.total:null};
  });
}
function snapshot(){
  const players=Object.keys(roster).map(player=>{
    const owned=[...new Set(inventory(player).map(c=>c.designId))].map(k=>faces.get(k));
    const tiers=Object.fromEntries(decks.map(d=>[d,owned.filter(c=>c.deck===d).length]));
    return {name:player,mine:player===name(),tiers,standard:owned.length-tiers.Prismatic,
      joker:tiers.Prismatic,bosses:new Set(owned.filter(c=>c.slot).map(c=>c.slot)).size};
  }).sort((a,b)=>b.standard-a.standard);
  players.forEach(p=>p.position=players.findIndex(x=>x.standard===p.standard)+1);
  const shared=inventory(team()),all=inventory(team(),true);
  const recentPulls=shared.slice(-6).reverse().map(c=>{
    const card=faces.get(c.designId);
    return {team:team(),collector:c.collector,title:card.name,material:card.deck,number:card.number,
      sealed:c.sealed,obtainedAt:c.obtainedAt};
  });
  return {packs:seed.packs.filter(p=>p.playerId===name()&&unopened(p.id)&&credited(p.id))
      .sort((a,b)=>b.count-a.count),personal:inventory(name()),team:shared,
    teamMeta:{hiddenCount:all.length-shared.length,actualStandardDesigns:new Set(all.filter(c=>faces.get(c.designId).number<=260&&!c.sealed).map(c=>c.designId)).size},
    scores:{event:{...event,team:team(),jokersReleased:session.released},players,teams:board(),
      visibility:session.visibility,recentPulls,viewers:[{name:name(),team:team(),mine:true}]}};
}
function league(spoilers){
  const t=team(),all=inventory(t,true),shown=spoilers?all:inventory(t);
  const hand=session.hands[t], round=session.round<=5?session.round:null;
  const reserved=new Set([...(hand?.ids||[]),...session.offers.filter(o=>o.status==='open').map(o=>o.offered)]);
  const entry=c=>({id:c.id,design:c.designId,sealed:c.sealed,reforged:c.reforged,exhausted:!!c.exhausted,
    reserved:reserved.has(c.id),forgeable:!reserved.has(c.id)&&!c.reforged&&!c.exhausted&&!c.sealed&&faces.get(c.designId).number<=208});
  const cards=shown.map(entry),distinct=new Map();
  for(const c of cards){
    const slot=faces.get(c.design).slot;
    if(!c.reserved&&!c.exhausted&&!c.sealed&&!distinct.has(slot))distinct.set(slot,c);
  }
  const candidate=[...distinct.values()].sort((a,b)=>faces.get(a.design).number-faces.get(b.design).number).slice(0,5);
  const tokens=session.tokens[t];
  return {enabled:true,dual:true,scored:true,collector:true,admin:admin(),captain:role()==='Captain',registered:true,
    jokersReleased:session.released,spoilers,hiddenCount:all.length-shown.length,team:t,teams,round,
    deadline:stamp(Math.min(session.round*3,14)),day:Math.min(14,(session.round-1)*3+2),
    rules,recipes,cards,personal:inventory(name()).map(entry),hand,previous:session.history.filter(h=>h.team===t).at(-1),
    suggestedHand:round&&role()==='Captain'&&candidate.length===5?practiceHand(candidate,faces):null,
    offers:session.offers,history:session.history,standings:board(),visibility:session.visibility,
    changes:session.changes,names:{},tokens,wallet:{ordinary:tokens,expires:[]}};
}
function check(condition,message='This action is unavailable for this persona.'){
  if(!condition)throw Error(message);
}
function command(path,body={}){
  if(path.startsWith('claims?')){
    const view=new URLSearchParams(path.split('?')[1]).get('view');
    const mine=session.claims.filter(c=>c.player===name());
    return {event,bosses:seed.bosses,now:now(),reviewer:admin(),waiting:admin()?waiting().length:0,
      items:!admin()||view==='mine'?mine:view==='queue'?waiting():session.claims};
  }
  if(path.startsWith('claims/image/')){
    const uri=images[path.split('/').pop().split('?')[0]];
    return new Blob([Uint8Array.from(atob(uri.split(',')[1]),x=>x.charCodeAt(0))],{type:'image/png'});
  }
  if(path.startsWith('claims/detail/')){
    const c=session.claims.find(x=>x.id===path.split('/')[2]);
    return {...c,mine:c.player===name(),canReview:admin()&&waiting().includes(c)};
  }
  if(path.endsWith('/review')){
    const c=waiting().find(x=>x.id===path.split('/')[1]);
    check(admin()&&c&&body.revision===c.revision);
    c.status={approve:'approved',reject:'rejected',escalate:'escalated'}[body.action];
    c.revision++;
    c.history.push({actorName:name(),action:c.status,created:now(),reason:body.reason});
    save();
    return c;
  }
  if(path.endsWith('/release-jokers')){
    check(admin());session.released=true;save();return;
  }
  check(path.startsWith('league'));
  const spoilers=!!body.spoilers||path.endsWith('?spoilers=true');
  const view=league(spoilers), t=team();
  if(!body.action)return view;
  const {action,ids=[],recipe}=body;
  const personal=body.inventory==='personal';
  if(['settle','visibility'].includes(action))check(admin());
  else check(view.round&&(view.captain||action==='reforge'&&personal));
  const pool=personal?view.personal:view.cards;
  const selected=pool.filter(x=>ids.includes(x.id));
  const offer=session.offers.find(o=>o.id===body.offer&&o.status==='open');
  const available=c=>c&&!c.exhausted&&!c.sealed&&!c.reserved;
  let receipt;
  switch(action){
    case 'preview':
    case 'submit': {
      check(selected.length===5&&selected.every(c=>available(c)||view.hand?.ids.includes(c.id)),'Choose five available cards.');
      const hand=practiceHand(selected,faces);
      if(action==='preview')return hand;
      session.hands[t]=hand; break;
    }
    case 'withdraw': delete session.hands[t];break;
    case 'settle':
      check(view.round);
      for(const [team,h] of Object.entries(session.hands))
        session.history.push({...h,team,round:view.round,points:h.value});
      session.hands={};
      session.round++;
      for(const o of session.offers)if(o.status==='open')o.status='expired';
      for(const team of teams)session.tokens[team]=Math.min(rules.cap,session.tokens[team]+3*rules.tokens);
      break;
    case 'visibility':
      session.visibility={mode:body.mode,breakdown:body.breakdown};
      session.changes.push({...session.visibility,actor:name(),created:now()});break;
    case 'reforge': {
      const first=faces.get(selected[0]?.design);
      check(first&&selected.length===recipes[recipe]&&selected.every(c=>c.forgeable&&
        (recipe==='targeted'?c.design===first.id:faces.get(c.design).deck===first.deck)),'Choose eligible ingredients.');
      const n=first.number+52+(recipe==='random'?Math.floor(Math.random()*52)+1-first.slot:0);
      receipt={id:'forge-'+session.added.length,design:state.cards[n-1].id};
      session.spent.push(...ids);
      session.added.push({id:receipt.id,designId:receipt.design,ownerId:personal?name():t,collector:name(),
        event:event.name,reforged:recipe,earnedAt:now(),obtainedAt:now(),openedAt:now()});break;
    }
    case 'offer':
      check(available(selected[0]));
      session.offers.push({id:session.offers.length+1,src:t,dst:body.target,status:'open',
        offered:selected[0].id,design:selected[0].design,want:body.want});break;
    case 'accept':
      check(offer?.dst===t&&available(selected[0])&&offer.want===selected[0].design&&
        session.tokens[t]&&session.tokens[offer.src],'Check the cards and both token balances.');
      session.moves[offer.offered]=t;
      session.moves[selected[0].id]=offer.src;
      session.tokens[t]--;session.tokens[offer.src]--;offer.status='accepted';break;
    case 'reject':
    case 'cancel':
      check(offer&&(action==='cancel'?offer.src:offer.dst)===t);
      offer.status=action==='cancel'?'cancelled':'rejected';break;
    default: throw Error('This action requires the local server.');
  }
  save();
  return {...league(spoilers),receipt};
}
export function practiceEvent(cards){
  for(const c of cards){
    faces.set(c.id,c);
    if(assets[c.id])Object.assign(c,{installed:true,offline:assets[c.id]});
  }
  faces.set(SEALED_JOKER_ID,SEALED_JOKER_CARD);
  state.finishCatalogue=seed.finishes;
  return {snapshot,command,
    get user(){return {character:name(),username:name(),playerId:name()}},
    open(id){
      const pack=seed.packs.find(p=>p.id===id&&p.playerId===name());
      check(pack&&credited(id));
      if(!session.opened.includes(id))session.opened.push(id);
      save();
      return {pack,copies:inventory(name()).filter(c=>c.packId===id)};
    },
    reset(){session=fresh();save()}
  };
}
export function practiceBar(){
  const bar=$('eventBar');
  state.dropBadge=admin()?waiting().length:0;
  bar.hidden=false;
  bar.innerHTML='<div class="practiceIdentity"><small>OFFLINE SHOWCASE · '+
    (session.round<=5?'ROUND '+session.round+' / 5':'FINAL')+'</small><strong>'+esc(event.name)+'</strong></div>'+
    '<select aria-label="Switch persona" id="persona">'+Object.entries(roster).map(([p,[t,r]])=>
      '<option value="'+p+'">'+p+' · '+r+' · '+t+'</option>').join('')+'</select>'+
    '<button id="leagueOpen" class="gold">League</button><button id="practiceGuide">Guide</button>';
  $('persona').value=name();
  $('persona').onchange=e=>run(async()=>{
    session.name=e.target.value;save();
    Object.assign(state,{mainDropView:'mine',mainDropOffset:0,deck:'Bronze',page:0,binderQuery:'',binderFilter:'all'});
    await refresh();
  });
  $('leagueOpen').onclick=()=>run(()=>leaguePanel());
  $('practiceGuide').onclick=()=>show('<section class="review"><small>OFFLINE · SAMPLE DATA</small><h2>Winter Clan League</h2>'+
    '<p>Round 1 is settled. Pick a player above the binder. Your four personas share this event on this device.</p>'+
    '<h3>Noir and Ember · Captains</h3><p>Open a spotlight pack, submit a hand in League or offer a trade. Switch captains to answer it.</p>'+
    '<h3>Mimi · Organiser</h3><p>Open Drops → Review queue and approve Ash’s screenshot. In League, expand Organiser controls to settle hands or reveal Jokers.</p>'+
    '<h3>Ash · Player</h3><p>Open the Sword piece pack after approval. Try reforging duplicates in League.</p>'+
    '<p>Use your profile to reset all four personas. Use the local server for your own uploads and full admin tools.</p></section>');
}
