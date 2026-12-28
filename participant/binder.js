import { $, activeEvent, decks, esc, heading, icon, motion, num, pages, run, standardTiers, state } from './navigation.js';
import { SEALED_JOKER_CARD, SEALED_JOKER_ID, finishClasses, sealedMonolithHtml } from './finishes.js';
import { inspect } from './inspect.js';
import { eventsPanel } from './events.js';

export function art(c,count=1,face='thumb',copy=null){
  if(c?.sealed||c?.id===SEALED_JOKER_ID||copy?.sealed)return sealedMonolithHtml(count);
  const cls=finishClasses(copy?.finish)+(copy?.exhausted?' exhaustedCard':'');
  const rev=c.assetRev?'?v='+encodeURIComponent(c.assetRev):'';
  if(c.installed)return `<span class="card ${c.deck} custom${cls}">
    <img alt="" draggable="false" src="/data/designs/${esc(c.id)}/${face}${rev}">
    ${count>1?'<strong>×'+count+'</strong>':''}</span>`;

  const x=(c.art%4)*100/3,y=Math.floor(c.art/4)*50;
  return `<span class="card ${c.deck}${cls}" style="--pos:${x}% ${y}%">
    <i>${c.rank==='Joker'?'★':c.rank.length>2?c.rank[0]:c.rank}<br>${c.symbol}</i>
    ${count>1?'<strong>×'+count+'</strong>':''}<span>${esc(c.name)}</span></span>`;
}
function buildBinderEntries(owned){
  const cards=state.cards;
  if(state.deck!=='All'){
    const list=cards.filter(c=>c.deck===state.deck).sort((a,b)=>a.slot-b.slot).map(c=>{
      const copies=owned.get(c.id)||[];
      return {card:c,slotNumber:c.number,count:copies.length,isOwned:copies.length>0,ownedTiers:null,leadCopy:copies[0]||null};
    });
    if(state.deck==='Prismatic'&&owned.has(SEALED_JOKER_ID)){
      const sealedCopies=owned.get(SEALED_JOKER_ID)||[];
      list.unshift({card:SEALED_JOKER_CARD,slotNumber:0,count:sealedCopies.length,isOwned:true,ownedTiers:null,leadCopy:sealedCopies[0]||null});
    }
    return list;
  }
  const entries=[];
  for(let slot=1;slot<=52;slot++){
    const variants=standardTiers.map(t=>cards.find(c=>c.deck===t&&c.slot===slot)).filter(Boolean);
    const base=variants.at(-1);
    const best=variants.find(v=>owned.has(v.id));
    const card=best||base;
    const ownedTiers=decks.filter(t=>t==='Prismatic'
      ?cards.some(jc=>jc.deck==='Prismatic'&&jc.encounter_ids.some(eid=>base.encounter_ids.includes(eid))&&owned.has(jc.id))
      :variants.some(v=>v.deck===t&&owned.has(v.id)));
    const copies=best?(owned.get(best.id)||[]):[];
    entries.push({card,slotNumber:slot,count:copies.length,isOwned:!!best,ownedTiers,leadCopy:copies[0]||null});
  }
  return entries;
}
export function personalCopies(active=activeEvent()){
  if(!state.eventOnly||!active)return state.data.personal;
  // Event names can repeat. Match the same UTC earn window as team standings.
  const start=Date.parse(active.start),end=Date.parse(active.end);
  const result=new Map();
  for(const [design,copies] of state.data.personal){
    const matches=copies.filter(copy=>{
      const earned=Date.parse(copy.earnedAt);
      return start<=earned&&earned<end;
    });
    if(matches.length)result.set(design,matches);
  }
  return result;
}
export function binder(){
  const main=$('main'),cards=state.cards;
  const active=activeEvent();
  const owned=state.section==='personal'?personalCopies(active):state.data.team;
  if(state.section==='team'&&active&&(active.banned||!active.team)){
    const message=active.banned?'Competition access revoked':!active.submitted?
      (active.open?'Register to join a team':'You did not register for this event'):'Waiting for team assignment';
    main.innerHTML=heading()+`<section class="panel"><small>${esc(active.name)}</small><h2>${message}</h2>
      <p>Your personal collection stays in My binder.</p><button class="gold" id="browseEvents">Browse events</button></section>`;
    $('browseEvents').onclick=()=>run(eventsPanel);
    return;
  }
  const rawEntries=buildBinderEntries(owned);
  const collected=rawEntries.filter(e=>e.isOwned).length;
  const missingCount=rawEntries.length-collected;
  const queryNorm=state.binderQuery.trim().toLowerCase();
  const list=rawEntries.filter(e=>
    (state.binderFilter==='all'||(state.binderFilter==='owned'?e.isOwned:!e.isOwned))&&
    (!queryNorm||e.card.name.toLowerCase().includes(queryNorm))
  );
  const size=pages(), total=Math.max(1,Math.ceil(list.length/size));
  state.page=Math.max(0,Math.min(state.page,total-1));
  const standard=cards.filter(c=>c.number<=260&&owned.has(c.id)).length;
  const revealedJokers=cards.filter(c=>c.number>260&&owned.has(c.id)).length;
  const sealedCount=owned.get(SEALED_JOKER_ID)?.length||0;
  const bossesCovered=new Set(cards.filter(c=>c.number<=260&&owned.has(c.id)).map(c=>c.slot)).size;
  const progressLabel=state.deck==='All'
    ?`<span><b>${bossesCovered}</b> / 52 bosses · <b>${standard}</b> / 260 cards</span><meter min="0" max="52" value="${bossesCovered}"></meter>`
    :`<span><b>${standard}</b> / 260 collected</span><meter min="0" max="260" value="${standard}"></meter>`;
  const deckOptions=['All',...decks];
  const scope=state.section==='personal'&&active?`<div class="filterPills" role="group" aria-label="Collection period">
    <button data-period="all" aria-pressed="${!state.eventOnly}">All events</button>
    <button data-period="event" aria-pressed="${state.eventOnly}">This event</button></div>`:'';
  const personalLabel=state.eventOnly&&active?esc(active.name)+' · Earned during this event':'All events · Cards you currently hold';
  const jokerNote=revealedJokers+' Jokers'+(sealedCount?' · '+sealedCount+' Sealed':'');
  const hiddenMeta=state.section==='team'?state.data.teamMeta:null;
  const spoilerNote=hiddenMeta?.hiddenCount
    ?` · <span class="spoilerNote">${hiddenMeta.hiddenCount} of your unopened team ${hiddenMeta.hiddenCount===1?'card':'cards'} hidden (Team total: ${hiddenMeta.actualStandardDesigns} / 260)</span>`:'';
  main.innerHTML=heading(`<div class="progress">${progressLabel}</div>`)+
    `<p class="scopeHint">${state.section==='personal'?personalLabel:active?esc(active.team)+' · '+esc(active.name)+(active.dual?' · Credited on approval':' · Earned during this event'):'Shared team collection'} · ${jokerNote}${state.deck==='All'?' · Highest owned tier shown per boss':''}${spoilerNote}</p>
    ${scope}<div class="toolbar">
      <label class="picker ${state.deck}"><i>◆</i><select aria-label="Deck" id="deck">${deckOptions.map(d=>`<option value="${d}" ${d===state.deck?'selected':''}>${d==='All'?'All Tiers (Bingo)':d}</option>`).join('')}</select>${icon('down')}</label>
      <div class="filterPills" role="group" aria-label="Filter slots">
        <button type="button" data-filter="all" aria-pressed="${state.binderFilter==='all'}">All (${rawEntries.length})</button>
        <button type="button" data-filter="missing" aria-pressed="${state.binderFilter==='missing'}">Missing (${missingCount})</button>
        <button type="button" data-filter="owned" aria-pressed="${state.binderFilter==='owned'}">Owned (${collected})</button>
      </div>
      <input id="bossFilter" class="bossSearch" type="search" maxlength="40" placeholder="Find boss…" aria-label="Find boss" value="${esc(state.binderQuery)}">
      <div class="pages"><button aria-label="Previous page" data-turn="-1" ${state.page===0?'disabled':''}>${icon('left')}</button>
      <span>Page ${state.page+1} of ${total}</span><button aria-label="Next page" data-turn="1" ${state.page===total-1?'disabled':''}>${icon('right')}</button></div>
    </div>
    <div id="book" aria-label="${state.deck==='All'?'All Tiers':state.deck} binder"><div class="rings">${'<i></i>'.repeat(6)}</div></div>`;
  for(const button of main.querySelectorAll('[data-period]')){
    button.onclick=()=>{
      state.eventOnly=button.dataset.period==='event';
      if(state.binderFilter!=='all'||state.binderQuery)state.page=0;
      binder();
      main.querySelector('[data-period="'+button.dataset.period+'"]').focus();
    };
  }
  $('deck').onchange=e=>{state.deck=e.target.value;state.page=0;binder();$('deck').focus()};
  for(const pill of main.querySelectorAll('[data-filter]')){
    pill.onclick=()=>{state.binderFilter=pill.dataset.filter;state.page=0;binder()};
  }
  const searchInput=$('bossFilter');
  searchInput.oninput=e=>{
    state.binderQuery=e.target.value;state.page=0;
    const pos=searchInput.selectionStart;
    binder();
    const nextInput=$('bossFilter');
    if(nextInput){nextInput.focus();nextInput.setSelectionRange(pos,pos)}
  };
  const book=$('book');
  function sheet(offset){
    const leaf=document.createElement('div'); leaf.className='leaf';
    let html='',present=0,ownedHere=0;
    for(let i=0;i<9;i++){
      const entry=list[offset+i];
      if(!entry){html+='<div class="blank">✧</div>';continue}
      present++;
      const c=entry.card,count=entry.count;
      if(entry.isOwned)ownedHere++;
      const pips=entry.ownedTiers?`<em class="tierPips" aria-hidden="true">${decks.map(t=>`<u class="${t}${entry.ownedTiers.includes(t)?' on':''}"></u>`).join('')}</em>`:'';
      const missingFace=`<span class="missing"><i>${c.symbol}</i><b class="missingBoss">${esc(c.name)}</b><small>#${num(entry.slotNumber)}</small></span>`;
      html+=`<button class="slot${entry.isOwned?' owned':''}${c.sealed?' sealedSlot':''}" data-card="${esc(c.id)}" aria-label="${esc(c.name)} ${entry.isOwned?'× '+count+' ('+c.deck+')':'missing'}">${entry.isOwned?art(c,count,'thumb',entry.leadCopy)+pips:missingFace}</button>`;
    }
    if(state.binderFilter==='all'&&!queryNorm&&present===9&&ownedHere===9){
      leaf.classList.add('complete');
      html+=`<b class="sheetBadge">✦ Sheet complete</b>`;
    }
    leaf.innerHTML=html;
    for(const node of leaf.querySelectorAll('.custom')){
      const id=node.parentElement.dataset.card;
      const copyList=owned.get(id);
      if(copyList?.length)globalThis.PvMBinder.stamp(node,copyList[0]);
    }
    return leaf;
  }
  book.append(sheet(state.page*size));if(size===18)book.append(sheet(state.page*size+9));
  let drag=null, block=false;
  function paint(dir,amount){
    const leaf=dir>0?book.lastElementChild:book.children[1];
    if(!motion()||!leaf)return;
    for(const n of book.querySelectorAll('.leaf'))if(n!==leaf)n.removeAttribute('style');
    leaf.style.transformOrigin=dir>0?'left':'right';
    leaf.style.transform='rotateY('+(-dir*amount*88)+'deg)';
    return leaf;
  }
  function turn(dir,amount=0,cancel=false){
    if(state.turning)return;
    if(state.page+dir<0||state.page+dir>=total)cancel=true;
    const leaf=paint(dir,amount);
    const finish=()=>{state.turning=false;if(!book.isConnected)return;if(cancel){leaf?.removeAttribute('style');return}
      state.page+=dir;binder();const next=main.querySelector('[data-turn="'+dir+'"]');
      if(!next.disabled)next.focus({preventScroll:true});
    };
    if(!leaf)return finish();
    state.turning=true;
    const anim=leaf.animate([{transform:leaf.style.transform},{transform:'rotateY('+(cancel?0:-dir*90)+'deg)'}],
      {duration:cancel?130:210,easing:'ease-in',fill:'forwards'});
    anim.onfinish=()=>{anim.cancel();if(!book.isConnected){state.turning=false;return}finish();
      if(!cancel&&$('book')&&motion()){
        const next=dir>0?$('book').children[1]:$('book').lastElementChild;
        next.animate([{transform:'rotateY('+dir*88+'deg)'},{transform:'rotateY(0deg)'}],
          {duration:210,easing:'ease-out'});
        next.style.transformOrigin=dir>0?'right':'left';
      }};
  }
  for(const btn of main.querySelectorAll('[data-turn]'))btn.onclick=()=>turn(Number(btn.dataset.turn));
  book.onpointerdown=e=>{
    if(!e.isPrimary||e.button!==0||state.turning)return;
    block=false;drag={x:e.clientX,y:e.clientY,id:e.pointerId};
    e.target.setPointerCapture(e.pointerId);
  };
  book.onpointermove=e=>{
    if(drag?.id!==e.pointerId||!e.buttons)return;
    const dx=drag.x-e.clientX;
    if(!block&&(Math.abs(dx)<9||Math.abs(dx)<Math.abs(drag.y-e.clientY)))return;
    block=true;
    drag.dir=dx>=0?1:-1;drag.amount=Math.min(.95,Math.abs(dx)/(book.clientWidth*.44));
    paint(drag.dir,drag.amount);
  };
  book.onpointerup=book.onpointercancel=book.onlostpointercapture=e=>{
    if(drag?.id!==e.pointerId)return;
    const d=drag;drag=null;
    if(block)turn(d.dir,d.amount,e.type!=='pointerup'||d.amount<.21);
  };
  book.onclick=e=>{
    const slot=e.target.closest('[data-card]');
    if(!slot||block&&e.detail)return;
    const targetCard=slot.dataset.card===SEALED_JOKER_ID?SEALED_JOKER_CARD:cards.find(c=>c.id===slot.dataset.card);
    if(targetCard)inspect(targetCard,owned);
  };
}
