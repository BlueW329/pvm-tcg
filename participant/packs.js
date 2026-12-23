'use strict';
let pendingBatch;
// The server has already committed the reward. All reveal controls are local.
function packFoil(subtitle='BASE SET'){
  return `<span class="foil" aria-hidden="true">
    <span class="pouch"><span class="crest">✦</span>PvM TCG<small>${esc(subtitle)}</small></span>
    <span class="seal"></span><span class="seam"></span></span>`;
}
function stageReveal(flip,c){
  if(!motion())return;
  const scene=$('reward');
  scene.classList.add('sealed');
  const highTier=c.deck==='Prismatic'||c.deck==='Dragon'||c.deck==='Rune';
  if(highTier)scene.classList.add('rarePull');
  const normalFlip=flip.onclick;
  const back=flip.querySelector('.reverse');
  back.style.transition='none';
  flip.setAttribute('aria-label','Reveal card');
  flip.insertAdjacentHTML('beforeend',packFoil());
  const prompt=$('reveal');
  prompt.hidden=false;
  const particles=document.createElement('span');
  particles.className='sparks';
  particles.setAttribute('aria-hidden','true');
  const sparkCount=c.deck==='Prismatic'?32:c.deck==='Dragon'?26:20;
  for(let i=0;i<sparkCount;i++){
    const spark=document.createElement('i');
    spark.style.setProperty('--angle',Math.round(i*(360/sparkCount))+'deg');
    spark.style.setProperty('--radius',(52+(i*19)%38)+'cqw');
    particles.append(spark);
  }
  flip.append(particles);
  function reveal(skip){
    if(!scene.classList.contains('sealed'))return;
    scene.classList.remove('sealed');
    prompt.remove();
    flip.querySelector('.foil').remove();
    flip.setAttribute('aria-label','Flip '+c.name);
    if(!skip&&motion())scene.classList.add('unveiling');
    flip.onclick=()=>{
      scene.classList.remove('unveiling');
      back.style.removeProperty('transition');
      normalFlip();
    };
    flip.focus({preventScroll:true});
  }
  flip.onclick=prompt.querySelector('.gold').onclick=()=>reveal(false);
  prompt.querySelector('.skip').onclick=()=>reveal(true);
  flip.focus({preventScroll:true});
}
async function openPackAndInspect(pack){
  const result=demo?preview.open(pack.id):await api('packs/'+encodeURIComponent(pack.id)+'/open',null);
  await refresh();
  if(result.copies.length>1){
    const rewards=result.copies.map(copy=>copy.sealed||copy.designId===SEALED_JOKER_ID
      ?SEALED_JOKER_CARD:cards.find(card=>card.id===copy.designId));
    const hasSealed=result.copies.some(cp=>cp.sealed);
    show(`<section class="review packSpreadView"><small>PACK OPENED${result.copies.length===4?' · SPOTLIGHT BONUS':''}</small>
      <h2>${rewards.length} cards revealed</h2>
      ${hasSealed?`<p class="veilNotice">✦ One Prismatic pull remains veiled: <em>${esc(SEALED_VEIL_LINE)}</em></p>`:''}
      <div class="packSpread">${rewards.map((c,i)=>{
        const cp=result.copies[i];
        const fTag=cp.sealed?'Matte-Black Veil':finishLabel(cp.finish);
        return `<button type="button" class="spreadCard ${esc(c.deck)}${cp.sealed?' isSealed':''}${i===3?' spotlightSlot':''}" data-reward="${i}">
          <span class="spreadPreview">${art(c,1,'thumb',cp)}</span>
          <strong>${cp.sealed?'Sealed Prismatic':esc(c.deck+' · '+c.rank+c.symbol)}</strong>
          <span>${cp.sealed?'Refuses to unveil':esc(c.name)}</span>
          ${fTag?`<small class="spreadFinish">${esc(fTag)}</small>`:''}
        </button>`;
      }).join('')}</div>
      <div class="revealActions">
        ${data.packs.length?`<button id="openNext" class="gold">Open next pack (${data.packs.length})</button>`:''}
        <button id="closeSpread" class="${data.packs.length?'secondaryBtn':'gold'}">View My binder</button>
      </div></section>`,true);
    detail.querySelectorAll('[data-reward]').forEach(button=>button.onclick=()=>{
      const i=Number(button.dataset.reward);
      inspect(rewards[i],data.personal,true,result.copies[i].id);
    });
    if($('openNext'))$('openNext').onclick=()=>run(()=>openPackAndInspect(data.packs[0]));
    if($('closeSpread'))$('closeSpread').onclick=()=>{modal.close();go('personal')};
    return;
  }
  const firstCopy=result.copies[0];
  const c=(firstCopy.sealed||firstCopy.designId===SEALED_JOKER_ID)?SEALED_JOKER_CARD:cards.find(x=>x.id===firstCopy.designId);
  if(c){inspect(c,data.personal,true,firstCopy.id);modal.scrollTop=0}
}
function pilotPacks(){
  const e=activeEvent();
  const hint=!e?'No competition scheduled.':e.banned?'Competition access revoked.':
    !e.submitted?'Registration is required for this event.':data.claimed?'Your ten packs for this event have been issued.':
    e.ended?'This event has ended.':!e.live?'Claim opens '+utc(e.start)+'.':'';
  return `<section class="packTester"><div><small>PRIVATE PILOT</small>
    <p>${hint||'One batch per player for this event.'} These are test cards. Live RuneScape drops are off.</p></div>
    ${hint?'':'<button id="claimPilot" class="gold">Claim 10 packs</button>'}</section>`;
}
function packOriginLabel(p){
  if(p.testTier)return `<strong class="testTier" data-tier="${esc(p.testTier)}">${esc(p.testTier)} · Test pack</strong>`;
  if(!p.encounter&&!p.dropItem)return '';
  const parts=[p.encounter,p.dropItem].filter(Boolean).map(esc).join(' · ');
  return `<strong class="packOrigin">${parts}</strong>${p.verifiedBy?`<small class="packVerifier">Verified by ${esc(p.verifiedBy)}</small>`:''}`;
}
function packs(){
  const dual=activeEvent()?.dual;
  const testing=!dual&&!demo&&document.documentElement.dataset.testPacks==='enabled';
  main.innerHTML=heading(`<span>${data.packs.length} unopened</span>`)+
    (dual?'<p class="scopeHint">Your team receives eligible cards on approval. Your own unopened pulls stay hidden in Team binder until you open them here (Hiscores shows live aggregate team totals).</p>':pilot?pilotPacks():'')+
    (testing?`<section class="packTester"><div><small>TEST DISPENSER</small>
      <p>All six tiers. Opened cards count in both binders and hiscores.</p></div>
      <button class="gold" id="spawnPacks">Spawn 10 test packs</button></section>`:'')+
    (data.packs.length?`<div class="packs">${data.packs.map((p,i)=>`<article>${packFoil(p.encounter||'BASE SET')}
    ${packOriginLabel(p)}
    <p>Earned ${utc(p.earnedAt)}</p><button class="gold" data-open="${i}">Open pack</button></article>`).join('')}</div>`:
    '<div class="panel"><h2>No unopened packs</h2><p>New packs will appear here when you earn them.</p><button data-back>My binder</button></div>');
  packControlsBusy(busy);
  if($('claimPilot'))$('claimPilot').onclick=()=>run(async()=>{
    await api('pilot/packs',null);
    await refresh();
    status('Pilot packs issued. Pick a pack to open.');
  });
  if(testing)$('spawnPacks').onclick=()=>run(async()=>{
    const button=$('spawnPacks');
    button.disabled=true;
    try{
      // Reuse the same operation ID when a request or its refresh fails.
      if(pendingBatch?.owner!==user.playerId)pendingBatch={owner:user.playerId,id:crypto.randomUUID()};
      await api('test-packs/'+pendingBatch.id,null);
      await refresh();
      pendingBatch=null;
      status('Ten test packs issued. The loot goblin has been notified.');
    }finally{button.disabled=false}
  });
  main.querySelectorAll('[data-open]').forEach(btn=>btn.onclick=()=>run(async()=>{
    const pack=data.packs[btn.dataset.open];btn.disabled=true;btn.textContent='Opening…';
    try{
      await openPackAndInspect(pack);
    }finally{btn.disabled=false;btn.textContent='Open pack'}
  }));
}
