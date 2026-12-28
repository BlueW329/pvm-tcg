import { $, activeStatusNode, api, esc, go, loadCatalogue, refresh, run, show, state, utc } from './navigation.js';
import { dropPanel } from './claims.js';
import { leaguePanel } from './league.js';
import { competitionPanel } from './admin.js';

export function eventControlsBusy(loading){
  for(const button of $('eventBar').querySelectorAll('button'))button.disabled=loading;
}
export function eventBar(){
  const bar=$('eventBar'),active=state.eventList.find(e=>e.id===state.selectedEvent);
  bar.hidden=false;
  bar.innerHTML=`<button id="eventsOpen">Events</button>
    ${active&&!active.banned?'<button id="dropsOpen">Drops</button>':''}
    ${active&&!active.banned&&(!active.dual||active.submitted||state.user.eventOrganizer)?'<button id="leagueOpen">League</button>':''}
    <span>${active?esc(active.name)+' · '+esc(active.banned?'Disqualified':active.team||(active.submitted?'Awaiting team':'Not registered')):'Collection'}</span>
    ${active?.spotlight?'<span>Spotlight · '+esc(active.spotlight.join(' + '))+'</span>':''}
    ${state.eventList.some(e=>e.open&&!e.submitted&&!e.banned)?'<button id="registerOpen" class="gold">Register</button>':''}`;
  eventControlsBusy(state.busy);
  // Participants and verifiers share the same entry point. The claims API
  // returns the actions available to this account in the selected event.
  if($('dropsOpen'))$('dropsOpen').onclick=()=>run(()=>dropPanel('mine',0,'',$('detail')));
  if($('leagueOpen'))$('leagueOpen').onclick=()=>run(()=>leaguePanel());
  $('eventsOpen').onclick=()=>run(eventsPanel);
  if($('registerOpen'))$('registerOpen').onclick=()=>run(()=>{
    const open=state.eventList.filter(e=>e.open&&!e.submitted&&!e.banned);
    return open.length===1?registration(open[0].id):eventsPanel();
  });
}
export async function loadEvents(){
  const result=await api('events');
  if(result.events.some(e=>e.collector && state.eventList.find(old=>old.id===e.id)?.jokersReleased!==e.jokersReleased)){
    await loadCatalogue();
  }
  state.eventList=result.events.map(e=>({...e,open:e.closes>result.now,live:e.start<=result.now&&result.now<e.end,ended:e.end<=result.now}));
  if(!state.selectedEvent){
    const current=state.eventList.find(e=>e.start<=result.now&&result.now<e.end);
    state.selectedEvent=current?.id||state.eventList.filter(e=>e.start>result.now).at(-1)?.id||state.eventList[0]?.id||'';
    if(state.selectedEvent)state.user=await api('me');
  }
  eventBar();
}
export async function eventsPanel(){
  await loadEvents();
  const detail=$('detail');
  show(`<section class="review ledger events"><h2>Events</h2>
    ${state.user.eventOrganizer?'<button class="gold" id="createEvent">Create competition</button>':''}
    <p id="reviewStatus" role="status"></p>
    ${state.eventList.map(e=>`<section class="eventRow"><h3>${esc(e.name)}${e.dual?' · Two packs':''}</h3>
      <p>${utc(e.start)} – ${utc(e.end)}</p>
      <p>${e.banned?'Disqualified':e.submitted?'Registered · '+esc(e.team||'Awaiting team assignment'):'Not registered'}
        <br>Registration ${e.open?'closes':'closed'} ${utc(e.closes)}</p>
      ${e.open&&!e.banned?`<button class="gold" data-register="${e.id}">${e.submitted?'Edit registration':'Register'}</button>`:''}
      <button data-view="${e.id}">${state.selectedEvent===e.id?'Viewing this event':'View event'}</button>
      ${state.user.eventOrganizer&&!e.banned?`<button data-manage="${e.id}">Manage</button>
        <button data-export="${e.id}">Download registrations (.json)</button>`:''}</section>`).join('')||'<p>No competitions scheduled.</p>'}
    </section>`);
  if($('createEvent'))$('createEvent').onclick=createEvent;
  detail.querySelectorAll('[data-register]').forEach(b=>b.onclick=()=>run(()=>registration(b.dataset.register)));
  detail.querySelectorAll('[data-export]').forEach(b=>b.onclick=()=>run(async()=>{
    const id=b.dataset.export;
    const file=await api('events/'+id+'/registrations.json');
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([JSON.stringify(file,null,2)],{type:'application/json'}));
    a.download='registrations-'+id+'.json';a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),10000);
  }));
  detail.querySelectorAll('[data-view],[data-manage]').forEach(b=>b.onclick=()=>run(async()=>{
    state.selectedEvent=b.dataset.view||b.dataset.manage;
    await refresh();
    if(b.dataset.manage)await competitionPanel();
    else{$('modal').close();go('scores')}
  }));
}
function createEvent(){
  show(`<section class="review events"><h2>Create competition</h2>
    <p>All times in UTC. Registration opens when you publish and must close by the start. Check the dates and questions before publishing.</p>
    <form id="newEvent"><label>Competition name<input required maxlength="80" name="title"></label>
    <label>Registration closes<input type="datetime-local" required name="closes"></label>
    <label>Starts<input type="datetime-local" required name="start"></label>
    <label>Ends<input type="datetime-local" required name="end"></label>
    <label>Inventory<select name="inventory">
      <option value="dual">Two packs · automatic team credit</option>
      <option value="legacy">Shared copies · league rehearsal</option>
    </select></label>
    <fieldset id="tradeSettings"><legend>Team trading</legend>
      <label>Tokens per day<input type="number" required name="dailyTokens" min="1" max="15" value="3"></label>
      <label>Ordinary token cap<input type="number" required name="tokenCap" min="1" max="100" value="12"></label>
      <label>Recovery lifetime in hours<input type="number" required name="refundHours" min="1" max="720" value="72"></label>
      <p>Fixed at publication. Captains share one balance. Each side pays one token when the trade completes.</p>
      <p>Binder points and 72-hour hands count. Each Joker can play once. Scores start hidden. Use League → Organiser controls to reveal them.</p>
    </fieldset>
    <label>Registration questions (optional)<textarea name="questions" rows="4" placeholder="One question per line"></textarea></label>
    <p>Each line adds a required text answer. Leave blank for one-click confirmation.</p>
    <button class="gold">Publish competition</button></form>
    <p id="reviewStatus" role="status"></p></section>`);
  $('newEvent').elements.inventory.onchange=e=>{
    $('tradeSettings').disabled=$('tradeSettings').hidden=e.target.value!=='dual';
  };
  $('newEvent').onsubmit=e=>{
    e.preventDefault();
    const f=new FormData(e.target),date=k=>f.get(k)+':00Z';
    run(async()=>{
      const created=await api('events',{name:f.get('title'),closes:date('closes'),start:date('start'),end:date('end'),
        ...(f.get('inventory')==='dual'?{dual:true,dailyTokens:Number(f.get('dailyTokens')),
          tokenCap:Number(f.get('tokenCap')),refundHours:Number(f.get('refundHours'))}:{dual:false}),questions:f.get('questions').split('\n').map(s=>s.trim()).filter(Boolean)});
      state.selectedEvent=created.id;
      await refresh();await eventsPanel();
    });
  };
}
async function registration(id){
  const {event,questions,answers}=await api('events/'+id+'/form');
  show(`<section class="review events"><h2>${esc(event.name)}</h2>
    <button id="backEvents">Back to events</button>
    <p>Register as <b>${esc(state.user.character)}</b> by ${utc(event.closes)}. Organisers can export your answers to balance teams.</p>
    <form id="signUp">${questions.map(q=>`<label>${esc(q.label)}
       <input name="${q.id}" required maxlength="500" value="${esc(answers[q.id]||'')}"></label>`).join('')}
    <button class="gold">Save registration</button></form><p id="reviewStatus" role="status"></p></section>`);
  $('backEvents').onclick=()=>run(eventsPanel);
  $('signUp').onsubmit=e=>{
    e.preventDefault();
    const answers=Object.fromEntries(new FormData(e.target));
    run(async()=>{
      await api('events/'+id+'/register',{answers});
      state.selectedEvent=id;await refresh();await eventsPanel();
      activeStatusNode().textContent='Registration saved for '+event.name+'.';
    });
  };
}
export async function recoveryPanel(){
  const entries=await api('recovery/history');
  show(`<section class="review events"><h2>Recover Discord access</h2>
    <p>Only accept a code sent privately in RuneScape by the verified character. Check the sender yourself. Both sessions will be revoked. Existing admin rights, competition bans and inventory stay with the player.</p>
    <form id="recover"><label>Verified in-game sender<input name="name" required maxlength="12"></label>
    <label>Recovery code<input name="code" required maxlength="16" autocomplete="off"></label>
    <label>Reason<input name="reason" required maxlength="500"></label>
    <button>Replace Discord login</button></form><p id="reviewStatus" role="status"></p>
    <h3>Recent login changes</h3>${entries.map(r=>`<p>#${r.id} · ${esc(r.name)} · by ${esc(r.admin)} · ${utc(r.created)}<br>${esc(r.reason)}</p>`).join('')||'<p>No changes yet.</p>'}</section>`);
  $('recover').onsubmit=e=>{
    e.preventDefault();
    const body=Object.fromEntries(new FormData(e.target));
    if(!confirm('Replace the Discord login for '+body.name+' and sign out both accounts?'))return;
    run(async()=>{
      await api('recovery/confirm',body);await recoveryPanel();
      activeStatusNode().textContent='Login replaced. Ask the player to sign in again.';
    });
  };
}
