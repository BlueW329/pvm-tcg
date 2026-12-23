import { $, activeEvent, api, esc, heading, isDemo, isPilot, motion, packControlsBusy, refresh, run, show, state, status, utc } from './navigation.js';
import { SEALED_JOKER_CARD, SEALED_JOKER_ID } from './finishes.js';
import { art } from './binder.js';
import { inspect } from './inspect.js';
import { emporium } from './emporium.js';

let pendingBatch;
// The server has already committed the reward. All reveal controls are local.
export function packFoil(subtitle='BASE SET'){
  return `<span class="foil" aria-hidden="true">
    <span class="pouch"><span class="crest">✦</span>PvM TCG<small>${esc(subtitle)}</small></span>
    <span class="seal"></span><span class="seam"></span></span>`;
}
function packSparks(sparkCount){
  const particles=document.createElement('span');
  particles.className='sparks';
  particles.setAttribute('aria-hidden','true');

  for(let i=0;i<sparkCount;i++){
    const spark=document.createElement('i');
    spark.style.setProperty('--angle',Math.round(i*(360/sparkCount))+'deg');
    spark.style.setProperty('--radius',(52+(i*19)%38)+'cqw');
    particles.append(spark);
  }
  return particles;
}
export function stageReveal(flip,c){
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
  const particles=packSparks(c.deck==='Prismatic'?32:c.deck==='Dragon'?26:20);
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
export async function openPackAndInspect(pack){
  const result=isDemo()?state.preview.open(pack.id):await api('packs/'+encodeURIComponent(pack.id)+'/open',null);
  await refresh();
  if(result.copies.length>1){
    showSpread(result);
    return;
  }
  const firstCopy=result.copies[0];
  const c=(firstCopy.sealed||firstCopy.designId===SEALED_JOKER_ID)?SEALED_JOKER_CARD:state.cards.find(x=>x.id===firstCopy.designId);
  if(c){inspect(c,state.data.personal,true,firstCopy.id);$('modal').scrollTop=0}
}
function pilotPacks(){
  const e=activeEvent();
  const hint=!e?'No competition scheduled.':e.banned?'Competition access revoked.':
    !e.submitted?'Registration is required for this event.':state.data.claimed?'Your ten packs for this event have been issued.':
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
export function packs(){
  const main=$('main');
  const dual=activeEvent()?.dual;
  const testing=!dual&&!isDemo()&&document.documentElement.dataset.testPacks==='enabled';
  main.innerHTML=heading(`<span>${state.data.packs.length} unopened</span>`)+
    emporium.launch()+
    (dual?'<p class="scopeHint">Your team receives eligible cards on approval. Open your personal packs whenever you like.</p>':isPilot()?pilotPacks():'')+
    (testing?`<section class="packTester"><div><small>TEST DISPENSER</small>
      <p>All six tiers. Opened cards count in both binders and hiscores.</p></div>
      <button class="gold" id="spawnPacks">Spawn 10 test packs</button></section>`:'')+
    (state.data.packs.length?`<div class="packs">${state.data.packs.map((p,i)=>`<article>${packFoil(p.spotlight?'✦ SPOTLIGHT':p.encounter||'BASE SET')}
    ${p.count?`<small>${p.count} cards${p.spotlight?' · Boosted fourth card':''}</small>`:''}
    ${packOriginLabel(p)}
    <p>Earned ${utc(p.earnedAt)}</p><button class="gold" data-open="${i}">Open pack</button></article>`).join('')}</div>`:
    '<div class="panel"><h2>No unopened packs</h2><p>New packs will appear here when you earn them.</p><button data-back>My binder</button></div>');
  main.querySelector('[data-emporium]').onclick=()=>emporium.open();
  packControlsBusy(state.busy);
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
      if(pendingBatch?.owner!==state.user.playerId)pendingBatch={owner:state.user.playerId,id:crypto.randomUUID()};
      await api('test-packs/'+pendingBatch.id,null);
      await refresh();
      pendingBatch=null;
      status('Ten test packs issued. The loot goblin has been notified.');
    }finally{button.disabled=false}
  });
  main.querySelectorAll('[data-open]').forEach(btn=>btn.onclick=()=>run(async()=>{
    const pack=state.data.packs[btn.dataset.open];btn.disabled=true;btn.textContent='Opening…';
    try{
      await openPackAndInspect(pack);
    }finally{btn.disabled=false;btn.textContent='Open pack'}
  }));
}

// The sleeve is a local joke. It never submits a command or changes a copy.
const veilLight=`<span class="veilLight" aria-hidden="true">
  <span class="pillar"></span><span class="orbit"></span><span class="nova"></span>
</span>`;
const veilMilestones=new Map([
  [0,'Something stirs beyond the veil. It does not yet deem you worthy of an audience.'],
  [1,'Something stirs beyond the veil.'],
  [2,'It heard you.'],
  [3,'It does not yet deem you worthy of an audience.'],
  [4,'Have you tried being worthier?'],
  [5,'Perhaps a Treasure Hunter key would help.'],
  [6,'The veil checks your inventory.'],
  [7,'The veil checks your wallet.'],
  [8,'BUY KEYS'],
  [10,'You are two clicks away from a free click.'],
  [12,'You have exhausted your daily allowance of disappointment.'],
  [15,'Unlock unlimited disappointment with Premier Membership.'],
  [18,'Your free trial of hope has ended.'],
  [20,'Congratulations! You’ve unlocked the ability to purchase more keys.'],
  [25,'Please rate your experience from one to five bonds.'],
  [30,'Your feedback is important to us.'],
  [35,'We have forwarded your concerns to a small goblin.'],
  [40,'We are listening.'],
  [42,'The goblin has resigned.'],
  [45,'Wait. Did you hear that?'],
  [48,'The seal begins to crack.'],
  [49,'One more.'],
  [50,'BUY KEYS'],
  [60,'You thought that was it, didn’t you?'],
  [69,'Nice.'],
  [70,'The Elder Gods have asked us to move on.'],
  [80,'BUY MTX'],
  [90,'Only ten clicks until a completely arbitrary milestone.'],
  [99,'Congratulations! You can now wear the Clicking cape.'],
  [100,'You could have killed Amascut by now.'],
  [120,'True skill mastery. Still sealed.'],
  [150,'Bad luck mitigation begins on your next purchase.'],
  [200,'An integrity poll has been scheduled regarding your behaviour.'],
  [210,'The poll has closed.'],
  [220,'97% voted to remove the seal.'],
  [230,'We’re delighted to announce a new seal.'],
  [250,'Quarter of the way there. To what? Excellent question.'],
  [300,'Your captain has marked you as AFK.'],
  [333,'One third of a key. Two thirds of a problem.'],
  [400,'Your mouse has requested a team transfer.'],
  [404,'Error 404. Reward not found.'],
  [420,'The veil is currently too high level for you.'],
  [450,'Your free key is ready. Please purchase a key to collect it.'],
  [499,'A concerned elder approaches.'],
  [500,'Please seek professional help.'],
  [510,'The professional recommends a different mouse.'],
  [550,'You’ve spent longer here than your team spent at Raids.'],
  [600,'Ten minutes at one click per second. How’s the wrist?'],
  [650,'Amascut has put you on her slayer task.'],
  [666,'Zamorak thinks this is a bit much.'],
  [690,'Nice, but ten times.'],
  [700,'An archaeologist has dated your first click to the Third Age.'],
  [750,'You’ve unlocked a second page of terms and conditions.'],
  [777,'JACKPOT! Three matching padlocks.'],
  [800,'The seal has added you to its ignore list.'],
  [850,'The goblin is back. He’s brought a union rep.'],
  [900,'The final hundred. Surely we planned something.'],
  [950,'Somebody wake up the achievement designer.'],
  [980,'He’s looking for a pen.'],
  [990,'He’s found a pen.'],
  [999,'He’s out of ink.'],
  [1000,'Achievement unlocked — A Sense of Pride and Accomplishment.'],
  [1010,'Reward claimed. You may now click in prestige mode.'],
  [1337,'The veil respects your technique.'],
  [2000,'Double XP weekend has ended. You still have zero XP.'],
  [10000,'Your clicks have been added to the historical record. Why?']
]);
const veilRotation=[
  'A key drops to the floor. It belongs to another player.',
  'Your legendary pet has brought you a receipt.',
  'The seal is free to play. Opening it is members only.',
  'A dwarf offers to trim your credit card.',
  'Your daily keys have been converted into oddments.',
  'Your oddments have been converted into fewer oddments.',
  'Your bank is full. The disappointment goes straight to your inventory.',
  'You roll a rare purple. It’s a cabbage in a partyhat.',
  'Double keys! Zero multiplied by two is still zero.',
  'The Grand Exchange has rejected your offer of exposure.',
  'You attempt to pick the lock. The lock picks your pocket.',
  'The Wise Old Man recommends a sensible savings account.',
  'You pray for better odds. Your prayer drains faster.',
  'You receive a cosmetic override for the back of this card.',
  'You already own this cosmetic override.',
  'Your luck ring glows faintly. It’s a low battery warning.',
  'A mimic appears. It’s another shop.',
  'Your familiar has returned to the spirit plane out of embarrassment.',
  'The seal dodges your click. Try using an accuracy aura.',
  'You surge directly into the paywall.',
  'Your captain asks if you’re coming to AoD.',
  'A broadcast announces that somebody else got the drop.',
  'You examine the seal. “Probably opens from the other side.”',
  'Death offers to reclaim your time. You can’t afford it.',
  'You dismantle a key and receive three useless components.',
  'A spider drops a rare hint. It rolls under the sofa.',
  'The Giant Mole has tunnelled under the paywall.',
  'Croesus has grown over the unsubscribe button.',
  'Your account qualifies for a personalised full-price offer.',
  'Your loyalty points have unlocked a longer queue.',
  'You have found a free spin. The card rotates once in spirit.',
  'You have been selected for a very short 83-question survey.',
  'The seal has reached level 99 Defence.',
  'Your loot beam was visible from Falador. Awkward.',
  'Your next click is 50% off. Both halves sold separately.',
  'An imp has stolen the skip button. He puts it back.',
  'A tiny voice whispers, “Have you tried buying keys?”',
  'The real treasure was the clicks we made along the way.',
  'A bond would look lovely in that empty slot.',
  'We’ve moved the goalposts closer to the shop.'
];

export function veilLine(count){
  return veilMilestones.get(count) ||
    (count%10===0 ? veilRotation[(count/10)%veilRotation.length] : null);
}

function bindSleeve(scene,button,sleeveState){
  const output=scene.querySelector('.spreadResult');
  function display(){
    output.textContent=sleeveState.line;
    output.classList.toggle('keyPitch',sleeveState.line==='BUY KEYS'||sleeveState.line==='BUY MTX');
  }
  display();
  let charging=false;
  button.onclick=()=>{
    const line=veilLine(++sleeveState.count);
    if(line)sleeveState.line=line;
    if(sleeveState.count===50&&motion()){
      charging=true;
      output.textContent='The veil parts…';
      button.insertAdjacentHTML('beforeend',veilLight);
      const light=button.querySelector('.veilLight');
      // Keep counting during the fake-out. Put the punchline on the sleeve
      // itself so rapid clicks cannot skip it or erase later milestones.
      function endCharge(){
        light.remove();
        if(!button.isConnected)return;
        charging=false;
        display();
        const pitch=document.createElement('span');
        pitch.className='sleevePitch';
        pitch.textContent='BUY KEYS';
        button.append(pitch);
        setTimeout(()=>pitch.remove(),1600);
      }
      const animation=light.getAnimations()[0];
      if(animation)animation.finished.then(endCharge,endCharge);
      else endCharge();
    }else if(line&&!charging)display();
  };
}

// A replay or a return from inspection reuses this receipt without another open.
export function showSpread(result,animate=motion(),focusIndex=0,sleeveState={count:0,line:veilLine(0)}){
  const {copies,pack}=result;
  const rewards=copies.map(copy=>copy.sealed||copy.designId===SEALED_JOKER_ID ? SEALED_JOKER_CARD : state.cards.find(c=>c.id===copy.designId));
  const spotlight=pack.spotlight===true;
  const veil=spotlight&&!!rewards[3]?.sealed;
  const sourceEvent=veil&&state.eventList.find(e=>e.id===pack.eventId);
  const deal=rewards.map((c,i)=>{
    const special=spotlight&&i===3, black=special&&veil;
    const turn=1650+Math.min(i,5)*340+(black?1990:special?590:0);
    const tier=black?'Prismatic':c.deck;
    const label=black?'Sealed':c.rank+c.symbol+' · '+tier;
    return `<button class="pull ${tier}${special?' promoted':''}${black?' veiled':''}"
        data-reward="${i}" style="--deal:${1000+Math.min(i,5)*85}ms;--turn:${turn}ms;--offset:${(rewards.length-1-2*i)*54}%"
        ${black?'aria-label="Knock on the sealed card"':''}>
      <span class="pullFrame">
        <span class="pullBack" aria-hidden="true"><span class="crest">✦</span></span>
        ${black?'<span class="blackSleeve"></span>':art(c,1,'front',copies[i])}
      </span>
      ${animate&&black?veilLight:''}
      <span class="pullLabel">${special?'<b>✦ Spotlight</b>':''}${esc(label)}</span>
    </button>`;
  }).join('');
  show(`<section class="spread${animate?' dealing sealed':''}">
    <small>✦ &nbsp; ${spotlight?'Spotlight pack':'Pack opened'} &nbsp; ✦</small>
    <h2>${esc(pack.encounter||copies[0].source||'Base set')}</h2>
    <div class="dealTable">
      <div class="pulls" ${animate?'inert':''}>${deal}</div>
      ${animate?packFoil(spotlight?'SPOTLIGHT':'BASE SET'):''}
    </div>
    <div class="spreadResult" role="status">${veil?'':'Choose a card to inspect it.'}</div>
    <div class="spreadActions">
      ${animate?'<button id="skipDeal">Skip animation</button>':''}
      ${state.data.packs.length?`<button id="openNext" class="gold">Open next pack (${state.data.packs.length})</button>`:'<button class="gold" id="finishDeal">Done</button>'}
      <button id="replayDeal">Replay</button>
      ${veil?emporium.launch(sourceEvent):''}
    </div></section>`,true);
  const detail=$('detail');
  const scene=detail.querySelector('.spread');
  if(!scene)return;
  if(veil)scene.querySelector('[data-emporium]').onclick=()=>emporium.open(sourceEvent);
  const pulls=[...scene.querySelectorAll('[data-reward]')];
  pulls.forEach((button,i)=>{
    if(animate)button.querySelector('.pullFrame').append(packSparks(i===3&&spotlight?28:12));
    if(veil&&i===3)return bindSleeve(scene,button,sleeveState);
    button.onclick=()=>{
      inspect(rewards[i],state.data.personal,true,copies[i].id,true);
      const back=document.createElement('button');
      back.textContent='← Back to pack';
      back.id='backToPack';
      back.onclick=()=>showSpread(result,false,i,sleeveState);
      detail.querySelector('.revealActions').prepend(back);
      $('flip')?.focus({preventScroll:true});
    };
  });
  if($('openNext'))$('openNext').onclick=()=>run(()=>openPackAndInspect(state.data.packs[0]));
  if($('finishDeal'))$('finishDeal').onclick=()=>$('modal').close();
  $('replayDeal').hidden=!motion();
  $('replayDeal').onclick=()=>showSpread(result,motion(),0,sleeveState);
  const focusCard=()=>pulls[focusIndex].focus({preventScroll:true});
  if(!animate){focusCard();return}
  const skip=$('skipDeal');
  function finish(){
    if(!scene.isConnected||!scene.classList.contains('dealing'))return;
    const refocus=document.activeElement===skip;
    scene.classList.remove('dealing','sealed');
    scene.querySelector('.pulls').inert=false;
    scene.querySelectorAll('.foil,.sparks,.veilLight').forEach(el=>el.remove());
    $('replayDeal').hidden=!motion();
    skip.remove();
    if(refocus)focusCard();
  }
  skip.onclick=finish;
  skip.focus({preventScroll:true});
  // Cancel also handles a change to reduced motion during the reveal.
  const last=pulls.at(-1).querySelector('.pullLabel');
  const animation=last.getAnimations()[0];
  if(animation)animation.finished.then(finish,finish);
  else finish();
}
