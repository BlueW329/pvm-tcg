import { $, activeEvent, decks, esc, go, heading, refresh, run, show, state } from './navigation.js';
import { SEALED_JOKER_CARD, SEALED_JOKER_ID } from './finishes.js';
import { eventControlsBusy } from './events.js';
import { binderValue, leaguePanel } from './league.js';

// Browser-only rehearsal. The server never accepts preview IDs, scores or rolls.
export function practiceEvent(catalogueCards,archive){
  const key='pvm-event-preview-1';
  const team='Nightfall', rival='Dawn Guard';
  const rules={weights:[3,4,5,7,9],bonuses:[5,8,12,16,25],joker:5,tokens:3,cap:12,refundHours:72,exhaustAll:true};
  const recipes={targeted:3,random:5};
  const byId=new Map(catalogueCards.map(c=>[c.id,c]));
  const design=n=>catalogueCards[n-1].id;
  const stamp=day=>new Date(Date.UTC(2026,11,21+day)).toISOString();
  const event={id:'practice',name:'Winter Clan League',team,dual:true,collector:true,submitted:true,
    start:stamp(0),end:stamp(14),spotlight:['Amascut','Nex, Angel of Death']};
  const packs=[
    ['Amascut','Devourer’s Guard',[1,57,110,261]],
    ['Kerapac','Fractured Staff piece',[9,9,9]],
    ['Nex, Angel of Death','Wand of the praesul',[6,56,107,210]],
    ['Raksha','Greater Ricochet codex',[10,11,12]]
  ].map(([encounter,dropItem,numbers],i)=>({id:'practice-'+i,encounter,dropItem,numbers,
    verifiedBy:'Ember',eventId:event.id,earnedAt:stamp(i%2),spotlight:numbers.length===4}));
  const fresh=()=>({round:1,opened:[],released:false,approved:false,submitted:null,history:[],
    spent:[],added:[],visibility:{mode:'hidden',breakdown:false},changes:[],tokens:3,
    offers:[{id:1,src:rival,dst:team,design:design(158),want:design(5),status:'open'}]});
  let localState=fresh();
  try{Object.assign(localState,JSON.parse(localStorage.getItem(key)))}catch{}
  function save(){try{localStorage.setItem(key,JSON.stringify(localState))}catch{}}
  const availablePacks=()=>packs.slice(0,localState.approved?4:3);
  const finishes=[['holo','galaxy'],['reverse','etched'],['full','gilded'],['full','double-rainbow']];
  function copy(n,id,ownerId,slot,pack){
    const sealed=n>260&&!localState.released;
    const [coverage,pattern]=finishes[slot%finishes.length];
    const fullArt=n===1&&slot===0&&!!pack;
    const earnedAt=pack?.earnedAt||stamp(0);
    return {id,ownerId,collector:ownerId,event:event.name,source:pack?.encounter||'Practice collection',
      earnedAt,openedAt:earnedAt,dropItem:pack?.dropItem,verifiedBy:pack?.verifiedBy,verifiedAt:earnedAt,
      designId:sealed?SEALED_JOKER_ID:design(n),sealed,
      finish:sealed?null:{id:(fullArt?'full-art':coverage)+'-'+pattern,coverage,pattern,fullArt}};
  }
  function contents(pack,side){
    return pack.numbers.map((n,i)=>({...copy(n,side+'-'+pack.id+'-'+i,'Noir',i,pack),pack:pack.id}));
  }
  function inventory(side){
    const base=[1,2,3,4,5,5,5,13,17,21,54,59,109,160,209];
    const rows=base.map((n,i)=>copy(n,side+'-start-'+i,'Noir',i));
    if(side==='team')rows.push(...[8,14,62,120,164].map((n,i)=>copy(n,'ash-'+i,'Ash',i)));
    for(const pack of availablePacks()){
      if(side==='team'||localState.opened.includes(pack.id))rows.push(...contents(pack,side));
    }
    const exhausted=new Map(localState.history.flatMap(h=>h.ids.map(id=>[id,h.round])));
    return rows.concat(localState.added.filter(c=>c.side===side)).filter(c=>!localState.spent.includes(c.id))
      .map(c=>({...c,exhausted:exhausted.get(c.id)}));
  }
  const visible=c=>!c.pack||localState.opened.includes(c.pack);
  function board(all){
    const ids=new Set(all.map(c=>c.designId));
    const slots=decks.slice(0,5).map(t=>catalogueCards.filter(c=>c.deck===t&&ids.has(c.id)).length);
    const poker=localState.history.reduce((sum,h)=>sum+h.points,0);
    const binder=binderValue({rules},byId,ids);
    const base=slots.reduce((sum,n,i)=>sum+n*rules.weights[i],0);
    const jokerPoints=all.some(c=>c.sealed||byId.get(c.designId)?.deck==='Prismatic')?5:0;
    const rows=[{team,mine:true,slots,poker,base,bonus:binder-base-jokerPoints,jokerPoints,total:binder+poker},
      {team:rival,slots:[9,7,4,3,1],poker:0,base:105,bonus:0,jokerPoints:0,total:105}];
    const {mode,breakdown}=localState.visibility;
    if(mode==='hidden')rows.sort((a,b)=>a.team.localeCompare(b.team));
    else rows.sort((a,b)=>b.total-a.total);
    return rows.map(r=>{
      const position=mode==='hidden'?null:rows.findIndex(x=>x.total===r.total)+1;
      if(r.mine||mode==='full'&&breakdown)return {...r,position};
      return {team:r.team,position,total:mode==='full'?r.total:null};
    });
  }
  function snapshot(){
    const old=archive.snapshot(),all=inventory('team'),teamCards=all.filter(visible),mine=inventory('personal');
    const ids=new Set(mine.map(c=>c.designId));
    const owned=catalogueCards.filter(c=>ids.has(c.id));
    const tiers=Object.fromEntries(decks.map(t=>[t,owned.filter(c=>c.deck===t).length]));
    const stats={name:'Noir',mine:true,tiers,standard:owned.length-tiers.Prismatic,joker:tiers.Prismatic,
      bosses:new Set(owned.filter(c=>c.deck!=='Prismatic').map(c=>c.slot)).size};
    const players=[stats,...old.scores.players.filter(r=>!r.mine)].sort((a,b)=>b.standard-a.standard);
    players.forEach(r=>r.position=players.findIndex(x=>x.standard===r.standard)+1);
    const recentPulls=teamCards.slice(-6).reverse().map(c=>{
      const face=c.sealed?SEALED_JOKER_CARD:byId.get(c.designId);
      return {team,collector:c.ownerId,title:face.name,material:face.deck,number:face.number,sealed:c.sealed,obtainedAt:c.earnedAt};
    });
    const current={...event,jokersReleased:localState.released};
    return {packs:availablePacks().filter(p=>!localState.opened.includes(p.id)).map(({numbers,...p})=>({...p,count:numbers.length})),
      personal:old.personal.concat(mine),team:teamCards,approved:localState.approved,
      teamMeta:{hiddenCount:all.length-teamCards.length,actualStandardDesigns:new Set(all.filter(c=>!c.sealed&&byId.get(c.designId).number<=260).map(c=>c.designId)).size},
      scores:{event:current,players,teams:board(all),visibility:localState.visibility,recentPulls,viewers:old.scores.viewers}};
  }
  function league(spoilers=false){
    const all=inventory('team'),shown=all.filter(c=>spoilers||visible(c));
    const reserved=new Set([...(localState.submitted?.ids||[]),...localState.offers.filter(o=>o.status==='open').map(o=>o.offered)]);
    const entry=c=>({id:c.id,design:c.designId,sealed:c.sealed,reforged:c.reforged,exhausted:!!c.exhausted,
      reserved:reserved.has(c.id),forgeable:!reserved.has(c.id)&&!c.reforged&&!c.exhausted&&!c.sealed&&byId.get(c.designId).number<=208});
    const cards=shown.map(entry),round=localState.round<=5?localState.round:null;
    const pool=cards.filter(c=>!c.sealed&&!c.reserved&&!c.exhausted);
    const faces=new Map();
    for(const c of pool){
      const face=byId.get(c.design);
      const faceKey=face.deck==='Prismatic'?'wild':face.slot;
      if(!faces.has(faceKey))faces.set(faceKey,c);
    }
    // The fixture starts with four aces. Put the released wildcard first.
    const wild=faces.get('wild');
    faces.delete('wild');
    const suggestion=(wild?[wild]:[]).concat([...faces.values()]).slice(0,5);
    return {enabled:true,dual:true,scored:true,collector:true,admin:true,captain:true,registered:true,
      jokersReleased:localState.released,spoilers,hiddenCount:all.length-shown.length,team,teams:[team,rival],
      round,deadline:stamp(Math.min(localState.round*3,14)),day:Math.min(14,(localState.round-1)*3+1),
      rules,recipes,cards,personal:inventory('personal').map(entry),hand:localState.submitted,previous:localState.history.at(-1),
      suggestedHand:round&&suggestion.length===5?practiceHand(suggestion,byId):null,
      offers:localState.offers,history:localState.history,standings:board(all),visibility:localState.visibility,
      changes:localState.changes,names:{},tokens:localState.tokens,wallet:{ordinary:localState.tokens,expires:[]}};
  }
  function command(path,body={}){
    if(path==='events/practice/release-jokers'){
      localState.released=true;
      save();
      return;
    }
    if(!['league','league?spoilers=true'].includes(path))throw Error('This action requires a signed-in event.');
    const spoilers=body.spoilers||path.endsWith('?spoilers=true');
    const view=league(spoilers);
    if(!body.action)return view;
    const {action,ids=[],recipe}=body;
    if(!view.round&&!['visibility','settle'].includes(action))throw Error('Practice finished. Reset the preview to play again.');
    const selected=(body.inventory==='personal'?view.personal:view.cards).filter(c=>ids.includes(c.id));
    const offer=localState.offers.find(o=>o.id===body.offer&&o.status==='open');
    let receipt;
    switch(action){
      case 'preview':
      case 'submit': {
        // A captain may edit cards already reserved by their own hand.
        const pool=action==='preview'?league(true).cards.filter(c=>ids.includes(c.id)):selected;
        if(pool.length!==5||pool.some(c=>c.sealed||c.exhausted||c.reserved&&!localState.submitted?.ids.includes(c.id)))throw Error('Choose five available cards.');
        const hand=practiceHand(pool,byId);
        if(action==='preview')return hand;
        localState.submitted=hand;
        break;
      }
      case 'withdraw': localState.submitted=null;break;
      case 'settle':
        if(!view.round)break;
        if(localState.submitted)localState.history.push({...localState.submitted,round:view.round,team,points:localState.submitted.value});
        localState.submitted=null;
        for(const o of localState.offers)if(o.status==='open')o.status='expired';
        localState.round++;
        if(localState.round<=5)localState.tokens=Math.min(rules.cap,localState.tokens+rules.tokens*3);
        break;
      case 'visibility':
        localState.visibility={mode:body.mode,breakdown:body.breakdown};
        localState.changes.push({...localState.visibility,actor:'Noir',created:stamp(view.day-1)});
        break;
      case 'reforge': {
        const first=byId.get(selected[0]?.design);
        if(selected.length!==recipes[recipe]||!first||selected.some(c=>!c.forgeable||
          (recipe==='targeted'?c.design!==first.id:byId.get(c.design).deck!==first.deck)))throw Error('Choose eligible ingredients.');
        const n=first.number+52+(recipe==='random'?Math.floor(Math.random()*52)+1-first.slot:0);
        const result={...copy(n,'forge-'+localState.added.length,'Noir',2),side:body.inventory,reforged:recipe};
        localState.spent.push(...ids);
        localState.added.push(result);
        receipt={id:result.id,design:result.designId};
        break;
      }
      case 'offer':
      case 'accept': {
        const c=selected[0];
        if(!c||c.reserved||c.exhausted||c.sealed)throw Error('Choose an available team card.');
        if(action==='offer'){
          localState.offers.push({id:localState.offers.length+1,src:team,dst:rival,status:'open',offered:c.id,design:c.design,want:body.want});
        }else{
          if(!offer||offer.want!==c.design||!localState.tokens)throw Error('Check the requested card and token balance.');
          localState.tokens--;
          offer.status='accepted';
          localState.spent.push(c.id);
          localState.added.push({...copy(byId.get(offer.design).number,'trade-'+offer.id,'Ember',1),side:'team'});
        }
        break;
      }
      case 'cancel':
      case 'reject':
        if(offer)offer.status=action==='cancel'?'cancelled':'rejected';
        break;
      default: throw Error('This action requires a signed-in event.');
    }
    save();
    return {...league(spoilers),receipt};
  }
  return {snapshot,command,
    approve(){localState.approved=true;save()},
    open(id){
      const pack=availablePacks().find(p=>p.id===id);
      if(!pack)throw Error('Unknown practice pack');
      if(!localState.opened.includes(id))localState.opened.push(id);
      save();
      return {pack,copies:contents(pack,'personal')};
    },
    reset(){localState=fresh();save();archive.reset()}
  };
}

// Only for the offline hand preview. Slot order is Ace through Two, four suits per rank.
function practiceHand(entries,byId){
  const cards=entries.map(c=>byId.get(c.design));
  const ordinary=cards.filter(c=>c.deck!=='Prismatic');
  const slots=ordinary.map(c=>c.slot);
  if(new Set(slots).size!==slots.length||slots.length<4)throw Error('Use distinct faces and at most one Joker.');
  const rank=s=>14-Math.floor((s-1)/4);
  function category(faces){
    const ranks=faces.map(rank);
    const unique=[...new Set(ranks)].sort((a,b)=>a-b);
    const counts=unique.map(r=>ranks.filter(n=>n===r).length).sort((a,b)=>b-a);
    const flush=faces.every(s=>s%4===faces[0]%4);
    const straight=unique.length===5&&(unique[4]-unique[0]===4||unique.join()==='2,3,4,5,14');
    if(straight&&flush)return unique[0]===10?9:8;
    if(counts[0]===4)return 7;
    if(counts[0]===3&&counts[1]===2)return 6;
    if(flush)return 5;
    if(straight)return 4;
    return counts[0]===3?3:counts[1]===2?2:counts[0]===2?1:0;
  }
  const score=slots.length===5?category(slots):new Set(slots.map(rank)).size===1?10:
    Math.max(...Array.from({length:52},(_,i)=>i+1).filter(n=>!slots.includes(n)).map(n=>category([...slots,n])));
  const tiers=cards.map(c=>decks.indexOf(c.deck));
  const tier=Math.min(...tiers);
  const label=['High card','Pair','Two pair','Three of a kind','Straight','Flush','Full house','Four of a kind','Straight flush','Royal flush','Five of a kind'][score];
  return {ids:entries.map(c=>c.id),designs:entries.map(c=>c.design),tiers,label,material:decks[tier],value:(score===10?14:score+1)+4*tier};
}

export function practiceBar(){
  const event=activeEvent(),bar=$('eventBar');
  bar.hidden=false;
  bar.innerHTML=`<div class="practiceIdentity"><small>CAPTAIN PREVIEW · ${esc(event.team)}</small>
    <strong>${esc(event.name)}</strong></div>
    <span class="practiceSpot">✦ Spotlight · ${esc(event.spotlight.join(' + '))}</span>
    <button id="leagueOpen" class="gold">League</button>
    <button id="practiceGuide" aria-label="Preview guide">Guide</button>`;
  $('leagueOpen').onclick=()=>run(()=>leaguePanel());
  $('practiceGuide').onclick=()=>show(`<section class="review">
    <small>LOCAL PREVIEW · NO LIVE REWARDS</small><h2>Winter Clan League</h2>
    <p>Play as Noir, captain of Nightfall. Your practice event is saved in this browser.</p>
    <h3>1 · Collect</h3><p>Approve a sample in Drops. Team cards arrive immediately. Open your own packs to see the same rolls, inspect foil variations and try the spotlight sleeve.</p>
    <h3>2 · Compete</h3><p>Try the incoming trade or reforge three identical cards. Submit a suggested hand in League, then end the round in organiser controls. Spent copies keep their binder points.</p>
    <h3>3 · Reveal</h3><p>Publish scores or release Jokers in organiser controls, then visit the Emporium. Reset the preview from your profile to start over.</p>
    <p>These are staged rewards. Live registration, evidence uploads, moderation and private odds require the account-backed site.</p>
  </section>`);
  eventControlsBusy(state.busy);
}
export function practiceDrops(){
  $('main').innerHTML=heading()+`<section class="panel"><small>PRACTICE DROP · NIGHTFALL</small>
    <h2>Greater Ricochet codex</h2><p>Raksha · Noir · ${state.data.approved?'Approved':'Awaiting review'}</p>
    <p>${state.data.approved?'Three team cards credited. Your personal pack is independent.':'Try both sides of a drop review with a sample claim. No screenshot or account required.'}</p>
    <button id="practiceClaim" class="gold">${state.data.approved?'View packs':'Approve sample drop'}</button></section>`;
  $('practiceClaim').onclick=()=>run(async()=>{
    if(state.data.approved){go('packs');return}
    state.preview.approve();
    await refresh();
  });
}
