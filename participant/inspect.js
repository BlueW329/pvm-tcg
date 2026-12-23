'use strict';
// Only request private metadata when an admin opens the inspector.
async function inspectUID(output,uid,expected){
  const key=Symbol();
  output.requestKey=key;
  output.textContent='Checking card UID…';
  try{
    const r=await api('admin/cards/'+encodeURIComponent(uid));
    if(!output.isConnected||output.requestKey!==key)return;
    const design=cards.find(c=>c.id===r.designId);
    const matches=design&&design.number===r.number&&design.deck===r.material&&design.slot===r.slot&&
      (!expected||expected.id===r.designId);
    const who=(name,id)=>name?esc(name)+'<code>'+esc(id)+'</code>':'<code>'+esc(id)+'</code>';
    const fields=[
      ['Card UID',recordId(r.copyId)],['Design ID',recordId(r.designId)],
      ['Binder',esc(r.material)+' · Slot '+r.slot],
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
function inspectorPanel(){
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
function inspect(c,copies,reveal=false,uid=null,fromSpread=false){
  const found=copies.get(c.id)||[];
  const badge=found.length===1?'NEW DESIGN':'DUPLICATE';
  const remaining=data?.packs?.length||0;
  show(`<div id="reward" class="${c.deck}">
    <small class="result">${reveal?badge+' · '+c.deck.toUpperCase():c.deck.toUpperCase()+' · #'+num(c.number)}</small>
    <h2>${esc(c.name)}</h2>
    ${found.length?`<button id="flip" aria-label="Flip card" aria-pressed="false">${art(c,1,'front')}<span class="reverse${c.installed?' custom':''}">${c.installed?'<img alt="" src="/data/designs/'+esc(c.id)+'/back">':'✧<br>PvM TCG'}</span></button>`:'<div class="empty">♢</div>'}
    ${reveal?'<div id="reveal" hidden><button class="gold">Reveal card</button><button class="skip">Skip animation</button></div>':''}
    <div class="info"><p>${c.deck} · ${c.rank==='Joker'?'Joker':c.rank+' of '+c.suit} · #${num(c.number)}</p>
    <p>${found.length?found.length+' owned · Hover or drag to tilt · Tap to flip':'Missing from this binder'}</p>
    <div id="origin"></div><div class="history">${found.map((x,i)=>`<button data-copy="${i}">${x.reforged?'⚒ Reforged · ':''}${esc(x.collector||(x.ownerId===user.playerId?user.character:demo?x.ownerId:'Teammate'))} · ${utc(x.obtainedAt||x.earnedAt)}</button>`).join('')}</div>
    ${user.eventOrganizer&&found.length?'<details id="copyInspector"><summary>Card inspector</summary><div id="copyResult" class="copyRecord" role="status"></div></details>':''}
    ${reveal?`<div class="revealActions">${remaining?`<button class="gold" id="openNext">Open next pack (${remaining})</button>`:''}<button class="${remaining?'secondaryBtn':'gold'}" id="find">View in binder</button></div>`:''}</div></div>`);
  const flip=$('flip');
  if(flip){
    flip.onclick=()=>flip.setAttribute('aria-pressed',String(flip.getAttribute('aria-pressed')!=='true'));
    if(typeof PvMBinder!=='undefined'&&PvMBinder?.holo)PvMBinder.holo(flip,c.deck,motion);
    const rows=detail.querySelectorAll('[data-copy]');
    const inspector=$('copyInspector'),output=$('copyResult');
    let activeCopy;
    if(inspector)inspector.ontoggle=()=>{
      if(inspector.open)inspectUID(output,activeCopy.id,c);
    };
    function select(i){
      const copy=found[i];
      activeCopy=copy;
      if(inspector){
        inspector.querySelector('summary').textContent='Card inspector · Copy '+(i+1)+' of '+found.length;
        if(inspector.open)inspectUID(output,copy.id,c);
      }
      if(c.installed)PvMBinder.stamp(flip.querySelector('.card'),copy);
      $('origin').textContent=[copy.reforged&&("⚒ Reforged · "+copy.reforged+" · Cannot upgrade again"),copy.event,copy.source,copy.dropItem,copy.verifiedBy&&('Verified by '+copy.verifiedBy+' · '+utc(copy.verifiedAt)),copy.submissionId&&('Submission '+copy.submissionId)].filter(Boolean).join(' · ');
      rows.forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)));
    }
    const index=uid?found.findIndex(x=>x.id===uid):-1;
    select(index>=0?index:reveal?found.length-1:0);
    rows.forEach((b,i)=>b.onclick=()=>select(i));
  }
  if(reveal&&flip&&!fromSpread)stageReveal(flip,c);
  if(reveal){
    $('find').onclick=()=>{
      if(eventOnly&&!personalCopies().get(c.id)?.some(copy=>copy.id===uid))eventOnly=false;
      modal.close();deck=c.deck;page=Math.floor((c.slot-1)/pages());go('personal')};
    if($('openNext'))$('openNext').onclick=()=>run(async()=>{
      const nextPack=data.packs[0];
      if(nextPack)await openPackAndInspect(nextPack);
    });
  }
}
