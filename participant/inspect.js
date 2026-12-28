import { $, api, auditTime, esc, go, isDemo, motion, num, pages, run, show, state, utc } from './navigation.js';
import { SEALED_JOKER_CARD, SEALED_JOKER_ID, SEALED_VEIL_LINE, finishClasses, finishLabel, sealedMonolithHtml, stageSealedRefusal, variationSummary } from './finishes.js';
import { art, personalCopies } from './binder.js';
import { openPackAndInspect, stageReveal } from './packs.js';

// Only request private metadata when an admin opens the inspector.
export async function inspectUID(output,uid,expected){
  const key=Symbol();
  output.requestKey=key;
  output.textContent='Checking card UID…';
  try{
    const r=await api('admin/cards/'+encodeURIComponent(uid));
    if(!output.isConnected||output.requestKey!==key)return;
    const design=state.cards.find(c=>c.id===r.designId);
    const matches=r.sealed||(design&&design.number===r.number&&design.deck===r.material&&design.slot===r.slot&&
      (!expected||expected.id===r.designId));
    const who=(name,id)=>name?esc(name)+'<code>'+esc(id)+'</code>':'<code>'+esc(id)+'</code>';
    const fields=[
      ['Card UID',recordId(r.copyId)],['Design ID',r.sealed?'Sealed until organiser release':recordId(r.designId)],
      ['Binder',r.sealed?'Prismatic · Sealed wildcard':esc(r.material)+' · Slot '+r.slot],
      ['Original collector',who(r.collector,r.collectorId)],
      ['Current owner',r.reversedAt?'None · award reversed':r.consumedBy?'Consumed':r.teamCopy?esc(r.owner?'Team · '+r.owner:'No active team'):who(r.owner,r.ownerId)],
      ['Event',esc(r.eventName||r.recordedEvent||'No recorded event')+(r.eventId?recordId(r.eventId):'')],
      ['Source pack ID',recordId(r.packId)],['Pack earned',auditTime(r.earnedAt)],['Card obtained',auditTime(r.obtainedAt)]
    ];
    if(r.personalPackId)fields.push(['Linked personal pack',recordId(r.personalPackId)]);
    if(r.ingredients)fields.push(['Reforged from',r.ingredients.map(recordId).join('<br>')]);
    if(r.consumedBy)fields.push(['Reforged into',recordId(r.consumedBy)]);
    if(r.reversedAt)fields.push(['Reversed',auditTime(r.reversedAt)]);
    output.innerHTML=`<b>#${num(r.number)} · ${esc(r.title)}</b>
      <p class="${matches?'match':'mismatch'}">${matches?'Binder mapping verified':'Check mapping · database and catalogue disagree'}</p>
      <dl>${fields.map(([name,value])=>`<dt>${name}</dt><dd>${value}</dd>`).join('')}</dl>`;
    function recordId(value){return '<code>'+esc(value)+'</code>'}
  }catch(error){
    if(output.requestKey===key)output.textContent=error.message;
  }
}
export function inspectorPanel(){
  show(`<section class="review"><h2>Card inspector</h2>
    <form id="lookupCopy"><label>Card UID<input name="uid" required maxlength="120" autocomplete="off"></label>
    <button class="gold">Inspect copy</button></form>
    <div class="copyRecord" id="copyResult" role="status"></div></section>`);
  $('lookupCopy').onsubmit=e=>{
    e.preventDefault();
    const uid=e.target.elements.uid.value.trim();
    if(uid)inspectUID($('copyResult'),uid);
  };
}
function inspectSealed(copies,reveal=false,uid=null){
  const found=copies.get(SEALED_JOKER_ID)||[];
  const remaining=state.data?.packs?.length||0;
  show(`<div id="reward" class="Prismatic sealedJokerView">
    <small class="result">PRISMATIC · SEALED</small>
    <h2>Sealed Prismatic</h2>
    <button id="flip" aria-label="Sealed Prismatic sleeve" aria-pressed="false">${sealedMonolithHtml(1)}<span class="reverse">✦<br>VEILED</span></button>
    ${reveal?'<div id="reveal" hidden><button class="gold">Reveal card</button><button class="skip">Skip animation</button></div>':''}
    <div class="info">
      <p class="veilQuote">${esc(SEALED_VEIL_LINE)}</p>
      <p>${found.length} sealed ${found.length===1?'wildcard':'wildcards'} held · Locked until the organiser releases Jokers</p>
      <div id="origin"></div>
      <div class="history">${found.map((x,i)=>`<button data-copy="${i}">${esc(x.collector||(x.ownerId===state.user.playerId?state.user.character:'Teammate'))} · ${utc(x.obtainedAt||x.earnedAt)}</button>`).join('')}</div>
      ${reveal?`<div class="revealActions">${remaining?`<button class="gold" id="openNext">Open next pack (${remaining})</button>`:''}<button class="${remaining?'secondaryBtn':'gold'}" id="find">View in binder</button></div>`:''}
    </div></div>`);
  const flip=$('flip');
  const rows=$('detail').querySelectorAll('[data-copy]');
  function select(i){
    const copy=found[i];
    if(!copy)return;
    $('origin').textContent=[copy.event,copy.source,copy.dropItem,copy.verifiedBy&&('Verified by '+copy.verifiedBy+' · '+utc(copy.verifiedAt))].filter(Boolean).join(' · ');
    rows.forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)));
  }
  const index=uid?found.findIndex(x=>x.id===uid):-1;
  if(found.length)select(index>=0?index:reveal?found.length-1:0);
  rows.forEach((b,i)=>b.onclick=()=>select(i));
  if(reveal&&flip)stageSealedRefusal(flip);
  if(reveal){
    $('find').onclick=()=>{ $('modal').close();state.deck='Prismatic';state.page=0;go('personal')};
    if($('openNext'))$('openNext').onclick=()=>run(async()=>{
      const nextPack=state.data.packs[0];
      if(nextPack)await openPackAndInspect(nextPack);
    });
  }
}
export function inspect(c,copies,reveal=false,uid=null,fromSpread=false){
  if(!c||c.sealed||c.id===SEALED_JOKER_ID)return inspectSealed(copies,reveal,uid);
  const found=copies.get(c.id)||[];
  const badge=found.length===1?'NEW DESIGN':'DUPLICATE';
  const remaining=state.data?.packs?.length||0;
  const metaMap=copies===state.data?.team?state.data?.teamMeta?.variations:state.data?.personalMeta?.variations;
  const variations=variationSummary(c.id,found,metaMap);
  const rev=c.assetRev?'?v='+encodeURIComponent(c.assetRev):'';
  const demo=isDemo();
  show(`<div id="reward" class="${c.deck}">
    <small class="result">${reveal?badge+' · '+c.deck.toUpperCase():c.deck.toUpperCase()+' · #'+num(c.number)}</small>
    <h2>${esc(c.name)}</h2>
    ${found.length?`<button id="flip" aria-label="Flip card" aria-pressed="false">${art(c,1,'front',found[0])}<span class="reverse${c.installed?' custom':''}">${c.installed?'<img alt="" src="/data/designs/'+esc(c.id)+'/back'+rev+'">':'✧<br>PvM TCG'}</span></button>`:'<div class="empty">♢</div>'}
    ${reveal?'<div id="reveal" hidden><button class="gold">Reveal card</button><button class="skip">Skip animation</button></div>':''}
    <div class="info"><p>${c.deck} · ${c.rank==='Joker'?'Joker':c.rank+' of '+c.suit} · #${num(c.number)}</p>
    <p id="finishBadge" class="finishBadge" hidden></p>
    ${variations?`<p class="variationsCount">Variations obtained: <b>${variations.obtained} / ${variations.total}</b></p>`:''}
    <p>${found.length?found.length+' owned · Hover or drag to tilt · Tap to flip':'Missing from this binder'}</p>
    <div id="origin"></div><div class="history">${found.map((x,i)=>{
      const fTag=finishLabel(x.finish);
      return `<button data-copy="${i}">${x.exhausted?'✦ Exhausted R'+x.exhausted+' · ':''}${x.reforged?'⚒ Reforged · ':''}${fTag?esc(fTag)+' · ':''}${esc(x.collector||(x.ownerId===state.user.playerId?state.user.character:demo?x.ownerId:'Teammate'))} · ${utc(x.obtainedAt||x.earnedAt)}</button>`;
    }).join('')}</div>
    ${state.user.eventOrganizer&&found.length?'<details id="copyInspector"><summary>Card inspector</summary><div id="copyResult" class="copyRecord" role="status"></div></details>':''}
    ${reveal?`<div class="revealActions">${remaining?`<button class="gold" id="openNext">Open next pack (${remaining})</button>`:''}<button class="${remaining?'secondaryBtn':'gold'}" id="find">View in binder</button></div>`:''}</div></div>`);
  const flip=$('flip');
  if(flip){
    flip.onclick=()=>flip.setAttribute('aria-pressed',String(flip.getAttribute('aria-pressed')!=='true'));
    const holoCtrl=(typeof globalThis.PvMBinder!=='undefined'&&globalThis.PvMBinder?.holo)?globalThis.PvMBinder.holo(flip,c.deck,motion,found[0]?.finish):null;
    const rows=$('detail').querySelectorAll('[data-copy]');
    const inspector=$('copyInspector'),output=$('copyResult'),fBadge=$('finishBadge');
    let activeCopy;
    if(inspector)inspector.ontoggle=()=>{
      if(inspector.open)inspectUID(output,activeCopy.id,c);
    };
    function select(i){
      const copy=found[i];
      activeCopy=copy;
      if(holoCtrl?.setFinish)holoCtrl.setFinish(copy.finish||null);
      const cardEl=flip.querySelector('.card');
      if(cardEl){
        cardEl.className='card '+c.deck+(c.installed?' custom':'')+finishClasses(copy.finish)+(copy.exhausted?' exhaustedCard':'');
      }
      if(fBadge){
        const label=finishLabel(copy.finish);
        fBadge.textContent=label+(copy.exhausted?(label?' · ':'')+'Exhausted in Round '+copy.exhausted:'');
        fBadge.hidden=!fBadge.textContent;
      }
      if(inspector){
        inspector.querySelector('summary').textContent='Card inspector · Copy '+(i+1)+' of '+found.length;
        if(inspector.open)inspectUID(output,copy.id,c);
      }
      if(c.installed)globalThis.PvMBinder.stamp(flip.querySelector('.card'),copy);
      $('origin').textContent=[copy.exhausted&&('Exhausted in Round '+copy.exhausted+' · Retains binder credit'),copy.reforged&&("⚒ Reforged · "+copy.reforged+" · Cannot upgrade again"),copy.event,copy.source,copy.dropItem,copy.verifiedBy&&('Verified by '+copy.verifiedBy+' · '+utc(copy.verifiedAt)),copy.submissionId&&('Submission '+copy.submissionId)].filter(Boolean).join(' · ');
      rows.forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)));
    }
    const index=uid?found.findIndex(x=>x.id===uid):-1;
    select(index>=0?index:reveal?found.length-1:0);
    rows.forEach((b,i)=>b.onclick=()=>select(i));
  }
  if(reveal&&flip&&!fromSpread)stageReveal(flip,c);
  if(reveal){
    $('find').onclick=()=>{
      if(state.eventOnly&&!personalCopies().get(c.id)?.some(copy=>copy.id===uid))state.eventOnly=false;
      $('modal').close();state.deck=c.deck;state.page=Math.floor((c.slot-1)/pages());go('personal')};
    if($('openNext'))$('openNext').onclick=()=>run(async()=>{
      const nextPack=state.data.packs[0];
      if(nextPack)await openPackAndInspect(nextPack);
    });
  }
}
