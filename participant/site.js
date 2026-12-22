'use strict';
const $=id=>document.getElementById(id);
const main=$('main'), modal=$('modal'), detail=$('detail');
const pilot=document.documentElement.dataset.pilot==='enabled';
const demo=document.documentElement.dataset.mode==='demo';
const narrow=matchMedia('(max-width: 720px)'), reduced=matchMedia('(prefers-reduced-motion: reduce)');
let token='', user, cards, preview, data, page=0, deck='Bronze', section='personal', group='players';
let lite=false, busy=false, notice, turning=false;
const icons={
  personal:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  team:'M16 21v-2a6 6 0 0 0-12 0v2 M10 3a4 4 0 1 0 .01 0 M17 4q6 3 0 7m1 3q4 1 4 7',
  packs:'M4 3h16v18H4z M4 6h16M4 18h16M12 8l3 4-3 4-3-4z',
  scores:'M7 3h10v6a5 5 0 0 1-10 0zM7 5H3q0 7 5 7m9-7h4q0 7-5 7m-4 2v6m-5 1h10',
  left:'M15 5l-7 7 7 7', right:'M9 5l7 7-7 7', down:'M6 9l6 6 6-6',
  refresh:'M20 10a8 8 0 1 0 0 5M20 4v6h-6'
};
const icon=k=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[k]}"/></svg>`;
const esc=v=>String(v).replace(/[&<>"']/g,x=>'&#'+x.charCodeAt(0)+';');
const utc=v=>v.slice(0,16).replace('T',' ')+' UTC';
const num=n=>String(n).padStart(3,'0');
const decks=['Bronze','Steel','Mithril','Rune','Dragon','Prismatic'];
const pages=()=>narrow.matches?9:18;
const motion=()=>!lite&&!reduced.matches;
const views={personal:['My binder',binder],team:['Team binder',binder],packs:['Packs',packs],scores:['Hiscores',scores]};
function status(msg){
  clearTimeout(notice); $('status').textContent=msg; $('status').hidden=false;
  notice=setTimeout(()=>$('status').hidden=true,4200);
}
function show(html){
  detail.innerHTML=html;
  modal.setAttribute('aria-label',detail.querySelector('h2')?.textContent||'Details');
  if(!modal.open)modal.showModal();
  modal.scrollTop=0;
}
$('close').onclick=()=>modal.close();
$('lite').onclick=()=>{
  lite=!lite; document.body.classList.toggle('lite',lite); $('lite').setAttribute('aria-pressed',String(lite));
};
async function api(path,body,blob=false){
  // Let fetch supply the multipart boundary for screenshots. Download private
  // images through this same helper so session and event headers travel with them.
  const multipart=body instanceof FormData;
  const res=await fetch('/api/v1/'+path,{method:body===undefined?'GET':'POST',cache:'no-store',
    headers:{...(selectedEvent?{'X-PvM-Event':selectedEvent}:{}),...(discordEnabled?{'X-PvM-Login':'discord'}:{}),...(token?{Authorization:'Bearer '+token}:{}),...(body&&!multipart?{'Content-Type':'application/json'}:{})},
    body:multipart?body:body?JSON.stringify(body):undefined});
  if(blob&&res.ok)return res.blob();
  if(res.status===204)return;
  const result=await res.json().catch(()=>({detail:'Service unavailable. Try again.'}));
  if(!res.ok){
    if(res.status===401&&(token||user)){token='';user=null;data=null;modal.close();login()}
    throw Error(result.detail||'Request failed');
  }
  return result;
}
async function run(action){
  if(busy)return;
  busy=true;
  eventControlsBusy(true);
  const controls=['profile','reviewTeam','exit'].map($).filter(Boolean);
  for(const control of controls)control.disabled=true;
  try{await action()}catch(error){
    if(modal.open&&$('reviewStatus')){$('reviewStatus').textContent=error.message;$('reviewStatus').scrollIntoView({block:'nearest'})}
    else status(error.message)
  }finally{
    busy=false;
    eventControlsBusy(false);
    for(const control of controls)control.disabled=false;
  }
}
const discordEnabled=document.documentElement.dataset.discord==='enabled';
function discordStart(){
  run(async()=>{
    const result=await api(('discord/start'+($('rememberDiscord').checked?'?remember=true':'')),null);
    location.assign(result.url);
  });
}
const auditTime=v=>esc(v.slice(0,19).replace('T',' '))+' UTC';
function auditEntry(e){
  const trade=e.kind==='trade'||e.kind==='undo';
  const label={move:'Team move',ban:'Competition ban',pack:'Pack reversed',trade:'Trade kept',undo:'Trade reversed'}[e.kind];
  const parties=esc(e.first)+(e.kind==='move'?' · '+esc(e.fromTeam||'Unassigned')+' → '+esc(e.toTeam):'')+(trade?' ↔ '+esc(e.second):'');
  const cause=e.ban?'Ban #'+esc(e.ban):'Pack correction';
  const credit=e.credits.map(name=>esc(name)+' +1 token').join(' · ');
  const cardLines=e.cards.map((c,i)=>`<li>
    ${trade?esc(i?e.second:e.first)+' offered ':''}<b>${esc(c.title)}</b> · ${esc(c.material)} #${num(c.number)}
    <br>Collected by ${esc(c.collector)} · ${c.revoked?'Award revoked':'Valid award'}
    <br><button type="button" data-trace="${esc(c.copyId)}">Trace this copy</button></li>`).join('');
  return `<details data-kind="${e.kind}"><summary><b>${label}${e.kind==='pack'?'':' #'+esc(e.ref)}</b> · ${parties}
    <br><small>${auditTime(e.changed)}${e.moderator?' · by '+esc(e.moderator):''}</small>
    ${e.reason?'<p>'+esc(e.reason)+'</p>':''}</summary>
    ${trade?'<p>Traded '+auditTime(e.created)+(e.kind==='undo'?' · Reversed under '+cause:'')+'</p>':''}
    ${e.kind==='pack'?'<p>Earned '+auditTime(e.created)+(cardLines?'':' · Unopened')+'</p>':''}
    ${cardLines?'<ul>'+cardLines+'</ul>':''}
    ${e.kind==='undo'?'<p class="credits">'+(credit||'No tokens awarded')+'</p>':''}
    <details class="refs"><summary>Record IDs and exact time</summary>
      <p>${esc(e.changed)}<br>Player: ${esc(e.a)}${e.b?'<br>Partner: '+esc(e.b):''}
      ${e.actor?'<br>Admin or moderator: '+esc(e.actor):''}${e.pack?'<br>Pack: '+esc(e.pack):''}</p>
      ${e.cards.map(c=>`<p>Copy: ${esc(c.copyId)}<br>Pack: ${esc(c.packId)}<br>Collector: ${esc(c.collectorId)}</p>`).join('')}
    </details></details>`;
}
async function auditPanel(event){
  show(`<section class="review ledger"><h2>Competition audit</h2>
    <p>${esc(event.name)} · Newest changes first · All teams</p>
    <form id="auditSearch"><label>Player, card, reason or record ID<input name="q" maxlength="100" type="search"></label>
    <label>Activity<select name="kind"><option value="">All activity</option><option value="move">Team moves</option><option value="ban">Bans</option>
    <option value="pack">Reversed packs</option><option value="undo">Reversed trades</option>
    <option value="trade">Kept trades</option></select></label><button class="gold">Search</button></form>
    <p id="reviewStatus" role="status"></p><div id="auditRows"></div>
    <button id="auditMore" hidden>Show older records</button>
    <button id="auditBack">Back to competition admin</button></section>`);
  const form=$('auditSearch'),rows=$('auditRows'),more=$('auditMore'),message=$('reviewStatus');
  let params;
  async function load(reset){
    if(reset){
      params=new URLSearchParams(new FormData(form));
      rows.replaceChildren();
    }
    message.textContent='Checking records…';
    params.set('offset',rows.children.length);
    const result=await api('competition/audit?'+params);
    if(!rows.isConnected)return;
    rows.insertAdjacentHTML('beforeend',result.entries.map(auditEntry).join(''));
    more.hidden=!result.more;
    message.textContent=rows.children.length?'Records shown: '+rows.children.length:'No matching records.';
  }
  form.onsubmit=e=>{e.preventDefault();run(()=>load(true))};
  rows.onclick=e=>{
    const button=e.target.closest('[data-trace]');
    if(button)run(async()=>{
      form.elements.q.value=button.dataset.trace;
      form.elements.kind.value='';
      form.scrollIntoView();
      await load(true);
    });
  };
  more.onclick=()=>run(()=>load(false));
  $('auditBack').onclick=()=>run(competitionPanel);
  await load(true);
}
async function manageTeams(){
  const {event,players,teams}=await api('competition/roster');
  show(`<section class="review ledger"><h2>Manage teams</h2>
    <p>${esc(event.name)} · Current roster</p>
    <p>${teams.map(t=>esc(t.id)+' ('+t.size+')').join(' · ')}</p>
    <form id="movePlayer">
      <label>Player and current team<select name="player" required>
        <option value="">Select a character</option>
        ${players.filter(p=>!p.created).map(p=>`<option value="${esc(p.id)}">${esc(p.name)} · ${esc(p.teamId||'Unassigned')}</option>`).join('')}
      </select></label>
      <label>Destination<select name="destination" required disabled></select></label>
      <label id="newTeamLabel" hidden>New team name<input maxlength="32" name="newTeam" disabled></label>
      <p id="moveImpact"></p>
      <label>Reason for move<input name="reason" required maxlength="500"></label>
      <button class="gold" disabled>Confirm team move</button>
    </form>
    <p id="reviewStatus" role="status"></p><button id="teamsBack">Back to competition admin</button></section>`);
  const form=$('movePlayer'),{player,destination,newTeam,reason}=form.elements;
  const submit=form.querySelector('button');
  const selected=()=>players.find(p=>p.id===player.value);
  const creating=()=>destination.value==='new';
  destination.onchange=()=>{
    $('newTeamLabel').hidden=newTeam.disabled=!creating();
    newTeam.required=creating();
    submit.disabled=!destination.value;
  };
  player.onchange=()=>{
    const p=selected();
    destination.disabled=!p;
    destination.innerHTML='<option value="">Choose a team</option>'+teams.map((t,i)=>
      t.id===p?.teamId?'':`<option value="${i}">${esc(t.id)} · ${t.size} members</option>`).join('')+
      '<option value="new">Create a new team…</option>';
    reason.value=newTeam.value='';
    destination.onchange();
    $('moveImpact').textContent=p&&event.id?'Only this competition changes. The player keeps their cards.':p?'All currently held cards follow this player. Both team binders and standings will update. '+
      (p.admin?'Competition admin rights remain.':p.moderator?'Their team moderator access will be removed.':''):'';
  };
  form.onsubmit=e=>{
    e.preventDefault();
    const p=selected(),toTeam=creating()?newTeam.value.trim():teams[destination.value]?.id;
    if(!p||!toTeam||!reason.value.trim())return;
    if(!confirm('Move '+p.name+' from '+(p.teamId||'Unassigned')+' to '+toTeam+'?'))return;
    run(async()=>{
      submit.disabled=true;
      try{
        await api('competition/moves/'+encodeURIComponent(p.id),{
          fromTeam:p.teamId,toTeam,create:creating(),version:p.version,reason:reason.value.trim(),
          start:event.start,end:event.end});
        await refresh();
        if(form.isConnected){
          await manageTeams();
          $('reviewStatus').textContent=p.name+' moved from '+(p.teamId||'Unassigned')+' to '+toTeam+'.';
        }
      }finally{submit.disabled=false}
    });
  };
  $('teamsBack').onclick=()=>run(competitionPanel);
}
async function competitionPanel(){
  const {event,players,actor}=await api('competition/roster');
  show(`<section class="review"><h2>Competition admin</h2>
    <p>${esc(event.name)} · ${utc(event.start)} – ${utc(event.end)}</p>
    <p id="reviewStatus" role="status"></p>
    <button class="gold" id="teamsOpen">Manage teams</button> <button id="auditOpen">View competition audit</button>
    ${event.id?'<button id="claimAdmin">Drop verifiers &amp; evidence</button>':''}
    <button id="reviewEvent" class="gold">Review event awards</button>
    <h3>Disqualification review</h3><label>Participant<select id="target"><option value="">Select a character</option>
    ${players.filter(p=>p.id!==actor).map(p=>`<option value="${esc(p.id)}">${esc(p.name)} · ${esc(p.teamId||'Unassigned')}${p.created?' · Banned':''}</option>`).join('')}</select></label>
    <div id="impact"></div></section>`);
  const target=$('target'),impact=$('impact');
  if($('claimAdmin'))$('claimAdmin').onclick=()=>run(()=>dropAdmin());
  $('reviewEvent').hidden=!event.id;
  $('reviewEvent').onclick=()=>reviewAwards(event);
  $('teamsOpen').onclick=()=>run(manageTeams);
  $('auditOpen').onclick=()=>run(()=>auditPanel(event));
  target.onchange=()=>{
    impact.replaceChildren();
    $('reviewStatus').textContent='';
    const p=players.find(row=>row.id===target.value);
    if(!p)return;
    if(p.created){
      impact.textContent='Banned '+utc(p.created)+' by '+p.actorName+' · '+p.reason;
      return;
    }
    const path='competition/bans/'+encodeURIComponent(p.id);
    run(async()=>{
      target.disabled=true;
      try{
        const plan=await api(path);
        if(!impact.isConnected)return;
        impact.innerHTML=`<form><b>${esc(p.name)} · ${esc(p.teamId||'Unassigned')}</b>
          <p>${plan.packs} packs including ${plan.copies} opened cards · ${plan.trades} trades to undo · ${plan.bonuses} bonus tokens</p>
          <p>Removes this player's results for the whole event, including late drops. Other dates and account access are preserved. No automatic undo.</p>
          <label>Reason for ban<input name="reason" required maxlength="500"></label>
          <button>Ban from this competition</button></form>`;
        const form=impact.querySelector('form');
        form.onsubmit=e=>{
          e.preventDefault();
          const reason=form.elements.reason.value.trim();
          if(!reason||!confirm('Disqualify '+p.name+' from '+event.name+' and reverse these awards?'))return;
          run(async()=>{
            target.disabled=true;
            try{
              const result=await api(path,{reason,preview:plan});
              modal.close();
              await refresh();
              status(result.name+' disqualified · '+result.packs+' packs reversed · '+result.bonuses+' bonus tokens');
            }finally{target.disabled=false}
          });
        };
      }finally{target.disabled=false}
    });
  };
}
function login(){
  selectedEvent='';eventList=[];$('eventBar').hidden=true;
  $('nav').replaceChildren();$('profile').hidden=true;
  main.innerHTML=`<form><small>${pilot?'PRIVATE PILOT':'CLAN COLLECTION'}</small><h1>Sign in</h1>
    ${pilot?'<p>For invited players. Try test packs, binders and team standings. Live drops are off.</p>':''}
    ${discordEnabled?'<button type="button" class="discord" id="discordStart">Continue with Discord</button><label class="remember"><input type="checkbox" id="rememberDiscord"> Keep me signed in for 14 days on this device</label><p>First visit? Your account will be created automatically.</p>':'<p>Discord sign-in is unavailable. The organiser needs to configure Discord.</p>'}</form>`;
  if($('discordStart'))$('discordStart').onclick=discordStart;
}
function link(){
  main.innerHTML=`<form><h1>Link character</h1><label>RuneScape name<input name="name" required maxlength="12"></label>
  <button class="gold">Get verification code</button><p id="code">Send your code and PvM TCG username privately to the clan admin in-game from this character.</p>
  <button type="button" id="check">Check verification</button>
  <button type="button" id="lostLogin">Recover an existing character</button></form>`;
  $('lostLogin').onclick=()=>run(async()=>{
    const name=main.querySelector('[name=name]').value.trim();
    if(!name)return status('Enter your verified RuneScape name first.');
    const {code}=await api('recovery/request',{name});
    $('code').textContent='Send '+code+' privately in RuneScape as '+name+' to an admin within 15 minutes. After approval, sign in again with this Discord account.';
  });
  main.querySelector('form').onsubmit=e=>{
    e.preventDefault();const name=e.target.elements.name.value;
    run(async()=>{const r=await api('character',{name});$('code').textContent=
      'Message the admin in-game as '+r.name+' with '+user.username+' and code '+r.code+'. Expires in 15 minutes.'});
  };
  $('check').onclick=()=>run(async()=>{
    const me=await api('me');if(me.character)await refresh();else status('Waiting for admin verification.');
  });
}
// Group once per refresh. Keep each copy in its original acquisition order.
function indexCopies(copies){
  const groups=new Map();
  for(const copy of copies){
    if(!groups.has(copy.designId))groups.set(copy.designId,[]);
    groups.get(copy.designId).push(copy);
  }
  return groups;
}
async function refresh(existingUser=null){
  user=demo?{character:'Noir',username:'Noir',playerId:'Noir'}:existingUser||await api('me');
  const name=user.character||user.username;
  $('profile').hidden=false;
  $('profile').innerHTML=`<b>${esc(name[0])}</b><span>${esc(name)}</span>${icon('down')}`;
  if(!user.character)return link();
  if(demo)data=preview.snapshot();
  else{
    await loadEvents();
    const [packs,personal,team,scores]=await Promise.all(['packs','binder','team/binder','hiscores'].map(p=>api(p)));
    if(!data){
      const ids=new Set(personal.copies.map(copy=>copy.designId));
      const first=cards.find(c=>ids.has(c.id));
      if(first){deck=first.deck;page=Math.floor((first.slot-1)/pages())}
      else if(packs.length)section='packs';
    }
    const claimed=pilot&&selectedEvent?(await api('pilot/packs')).claimed:false;
    data={packs,personal:personal.copies,team:team.copies,scores,claimed};
  }
  data.personal=indexCopies(data.personal);
  data.team=indexCopies(data.team);
  draw();
}
function reviewAwards(event=null){
  const scoped=!!event?.id;
  show(`<section class="review"><h2>${scoped?'Event awards':'Team awards'}</h2>
    ${scoped?'<p>'+esc(event.name)+' · All registered players</p><button id="awardBack">Back to competition admin</button>':''}
    <form id="lookupAward"><label>Character, drop, pack or copy ID
      <input name="query" maxlength="100" placeholder="Leave blank for recent awards">
    </label><button class="gold">Search</button></form>
    <p id="reviewStatus" role="status"></p><div id="awards"></div></section>`);
  if(scoped)$('awardBack').onclick=()=>run(competitionPanel);
  const form=$('lookupAward'),list=$('awards'),message=$('reviewStatus');
  async function search(){
    const query=form.elements.query.value.trim();
    message.textContent='Checking team awards…';
    list.replaceChildren();
    const rows=await api('moderation/awards?q='+encodeURIComponent(query));
    message.textContent=rows.length?'Showing '+rows.length+' of up to 50 recent matches.':'No matching awards.';
    for(const row of rows){
      const entry=document.createElement('details');
      const state=row.reversedAt?'Reversed':row.openedAt?'Opened':'Pending';
      entry.innerHTML=`<summary><b>${esc(row.collector)}</b> · ${state}<br>
        <small>${esc(utc(row.earnedAt))} · ${esc(row.drops[0]?.encounter||'Unknown')}</small></summary>
        ${row.reversedAt?`<p><b>Reversed by ${esc(row.actorName)}</b> · ${auditTime(row.reversedAt)}<br>${esc(row.reason)}</p>`:''}
        <p>Earned ${auditTime(row.earnedAt)} · ${esc(row.event||'No event')}
        ${row.openedAt?'<br>Opened '+auditTime(row.openedAt):''}</p>
        ${row.copies.map(c=>{
          const design=cards.find(d=>d.id===c.designId);
          return '<p>'+esc(design?design.name+' · '+design.deck+' #'+num(design.number):c.designId)+'</p>';
        }).join('')}
        ${row.drops.map(d=>`<p>${esc(d.source)} · ${esc(d.quantity)} × item ${esc(d.itemId)}<br>
          Received ${auditTime(d.receivedAt)} · ${esc(d.evidence)}</p>`).join('')}
        <div class="refs"><p>Pack: ${esc(row.id)} · Rule: ${esc(row.rule)}
        ${row.actor?'<br>Reviewer ID: '+esc(row.actor):''}
        ${row.drops.map(d=>'<br>Drop: '+esc(d.sourceId)+' · '+esc(d.occurredAt)).join('')}
        ${row.copies.map(c=>'<br>Copy: '+esc(c.copyId)+' · '+esc(c.designId)).join('')}</p></div>
        ${row.reversedAt?'':
          `<form><label>Reason for reversal<input name="reason" required maxlength="500"></label>
          <p>Removes the pack and its cards from both binders and standings. This action is permanent.</p>
          <button>Reverse award</button></form>`}`;
      const correction=entry.querySelector('form');
      if(correction)correction.onsubmit=e=>{
        e.preventDefault();
        const reason=correction.elements.reason.value.trim();
        if(!reason){message.textContent='Enter a reason.';correction.elements.reason.focus();return}
        if(!confirm('Reverse the award for '+row.collector+' earned '+utc(row.earnedAt)+'?'))return;
        run(async()=>{
          await api('moderation/awards/'+encodeURIComponent(row.id)+'/reverse',{reason});
          correction.remove();
          await refresh();
          if(list.isConnected)await search();
        });
      };
      list.append(entry);
    }
  }
  async function lookup(){
    const submit=form.querySelector('button');
    submit.disabled=true;
    try{await search()}finally{submit.disabled=false}
  }
  form.onsubmit=e=>{e.preventDefault();run(lookup)};
  run(lookup);
}
function trackerPanel(){
  const output=$('syncReport'),button=$('syncDrops');
  const stamp=seconds=>utc(new Date(seconds*1000).toISOString());
  function report(r){
    if(!r){output.textContent='No checks yet.';return}
    const lines=[r.added+' new packs · '+r.missing+' missing',
      'Checked '+stamp(r.checkedAt),'Next check '+stamp(r.nextCheck)];
    if(r.firstMissing)lines.push('First missing record '+r.firstMissing);
    if(r.outsideRoster?.length)lines.push(r.outsideRoster.length+' outside the event roster');
    if(r.issueCount)lines.push(r.issueCount+' to review',...r.issues);
    output.textContent=lines.join('\\n');
  }
  async function check(manual){
    button.disabled=true;
    try{
      const result=await api(manual?'tracker/sync':'tracker',manual?null:undefined);
      if(manual)await refresh();
      if(output.isConnected)report(result);
    }catch(error){output.textContent=error.message}
    finally{button.disabled=false}
  }
  button.onclick=()=>run(()=>check(true));
  check(false);
}
$('profile').onclick=()=>{
  show(`<h2>${esc(user.character||user.username)}</h2><p>${demo?'Sample collection saved in this browser.':'Signed in as '+esc(user.username)}</p>
  ${discordEnabled?'<p>Discord linked</p>':''}
  ${user.eventOrganizer?'<button id="inspectorOpen">Card inspector</button><button id="recoverOpen">Recover Discord access</button>':''}
  ${user.competitionAdmin?'<button class="gold" id="competitionAdmin">Competition admin</button>':''}
  ${user.competitionBanned?'<p>Disqualified from this competition. Other events are unaffected.</p>':''}
  ${user.tradeCredits?'<p>Bonus trade tokens · '+user.tradeCredits+'</p>':''}
  ${user.character&&document.documentElement.dataset.tracker==='fixture'?
    '<section class="syncBox"><b>Drop tracker · Synthetic data</b><p id="syncReport" role="status">Checking…</p><button class="gold" id="syncDrops">Sync drops</button></section>':''}
  ${user.role==='moderator'?'<button id="reviewTeam">Review team awards</button>':''}
  <button class="gold" id="exit">${demo?'Reset preview':'Sign out'}</button>`);
  if($('inspectorOpen'))$('inspectorOpen').onclick=inspectorPanel;
  if($('recoverOpen'))$('recoverOpen').onclick=()=>run(recoveryPanel);
  if($('competitionAdmin'))$('competitionAdmin').onclick=()=>run(competitionPanel);
  if($('syncDrops'))trackerPanel();
  if($('reviewTeam'))$('reviewTeam').onclick=reviewAwards;
  $('exit').onclick=()=>run(async()=>{
    modal.close();page=0;deck='Bronze';section='personal';
    if(demo){preview.reset();await refresh()}else{await api('logout',null); token='';user=null;data=null;login()}
  });
};
function go(key){
  section=key;
  if((key==='team'||key==='personal')&&data[key]?.size){
    const first=cards.find(c=>data[key].has(c.id)&&c.deck===deck)||cards.find(c=>data[key].has(c.id));
    if(first&&!cards.some(c=>c.deck===deck&&Math.floor((c.slot-1)/pages())===page&&data[key].has(c.id))){
      deck=first.deck;page=Math.floor((first.slot-1)/pages());
    }
  }
  draw();
}
function draw(){
  $('nav').innerHTML=Object.entries(views).map(([k,[title]])=>
    `<button data-nav="${k}" aria-current="${section===k?'page':'false'}">${icon(k)}${title}${k==='packs'&&data.packs.length?'<b>'+data.packs.length+'</b>':''}</button>`).join('');
  views[section][1]();
}
$('nav').onclick=e=>{const key=e.target.closest('button')?.dataset.nav;if(key)go(key)};
function heading(right=''){
  return `<div class="heading"><h1>${views[section][0]}</h1>${right}<button id="refresh" title="Refresh" aria-label="Refresh">${icon('refresh')}</button></div>`;
}
function art(c,count=1,face='thumb'){
  if(c.installed)return `<span class="card ${c.deck} custom">
    <img alt="" draggable="false" src="/data/designs/${esc(c.id)}/${face}">
    ${count>1?'<strong>×'+count+'</strong>':''}</span>`;

  const x=(c.art%4)*100/3,y=Math.floor(c.art/4)*50;
  return `<span class="card ${c.deck}" style="--pos:${x}% ${y}%">
    <i>${c.rank==='Joker'?'★':c.rank.length>2?c.rank[0]:c.rank}<br>${c.symbol}</i>
    ${count>1?'<strong>×'+count+'</strong>':''}<span>${esc(c.name)}</span></span>`;
}
function binder(){
  const owned=data[section];
  const active=eventList.find(e=>e.id===selectedEvent);
  if(section==='team'&&active&&(active.banned||!active.team)){
    const message=active.banned?'Competition access revoked':!active.submitted?
      (active.open?'Register to join a team':'You did not register for this event'):'Waiting for team assignment';
    main.innerHTML=heading()+`<section class="panel"><small>${esc(active.name)}</small><h2>${message}</h2>
      <p>Your personal collection stays in My binder.</p><button class="gold" id="browseEvents">Browse events</button></section>`;
    $('browseEvents').onclick=()=>run(eventsPanel);
    return;
  }
  const list=cards.filter(c=>c.deck===deck).sort((a,b)=>a.slot-b.slot);
  const size=pages(), total=Math.ceil(list.length/size);
  page=Math.min(page,total-1);
  const collected=list.filter(c=>owned.has(c.id)).length;
  const standard=cards.filter(c=>c.number<=260&&owned.has(c.id)).length;
  main.innerHTML=heading(`<div class="progress"><span><b>${standard}</b> / 260 collected</span><meter min="0" max="260" value="${standard}"></meter></div>`)+
    `<p class="scopeHint">${section==='personal'?'All events · Cards you currently hold':active?esc(active.team)+' · '+esc(active.name)+' · Earned during this event':'Shared team collection'} · ${owned.size-standard} Jokers</p>
    <div class="toolbar"><label class="picker ${deck}"><i>◆</i><select aria-label="Deck" id="deck">${decks.map(d=>`<option ${d===deck?'selected':''}>${d}</option>`).join('')}</select>${icon('down')}</label>
     <span>${collected} / ${list.length}</span><div class="pages"><button aria-label="Previous page" data-turn="-1" ${page===0?'disabled':''}>${icon('left')}</button>
     <span>Page ${page+1} of ${total}</span><button aria-label="Next page" data-turn="1" ${page===total-1?'disabled':''}>${icon('right')}</button></div></div>
     <div id="book" aria-label="${deck} binder"><div class="rings">${'<i></i>'.repeat(6)}</div></div>`;
  $('deck').onchange=e=>{deck=e.target.value;page=0;binder();$('deck').focus()};
  const book=$('book');
  function sheet(offset){
    const leaf=document.createElement('div'); leaf.className='leaf';
    let html='';
    for(let i=0;i<9;i++){
      const c=list[offset+i];
      if(!c){html+='<div class="blank">✧</div>';continue}
      const count=owned.get(c.id)?.length||0;
      html+=`<button class="slot" data-card="${esc(c.id)}" aria-label="${esc(c.name)} ${count?'× '+count:'missing'}">${count?art(c,count):`<span class="missing"><i>${c.symbol}</i>#${num(c.number)}</span>`}</button>`;
    }
    leaf.innerHTML=html;
    for(const node of leaf.querySelectorAll('.custom')){
      const id=node.parentElement.dataset.card;
      PvMBinder.stamp(node,owned.get(id)[0]);
    }
    return leaf;
  }
  book.append(sheet(page*size));if(size===18)book.append(sheet(page*size+9));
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
    if(turning)return;
    if(page+dir<0||page+dir>=total)cancel=true;
    const leaf=paint(dir,amount);
    const finish=()=>{turning=false;if(!book.isConnected)return;if(cancel){leaf?.removeAttribute('style');return}
      page+=dir;binder();const next=main.querySelector('[data-turn="'+dir+'"]');
      if(!next.disabled)next.focus({preventScroll:true});
    };
    if(!leaf)return finish();
    turning=true;
    const anim=leaf.animate([{transform:leaf.style.transform},{transform:'rotateY('+(cancel?0:-dir*90)+'deg)'}],
      {duration:cancel?130:210,easing:'ease-in',fill:'forwards'});
    anim.onfinish=()=>{anim.cancel();if(!book.isConnected){turning=false;return}finish();
      if(!cancel&&$('book')&&motion()){
        const next=dir>0?$('book').children[1]:$('book').lastElementChild;
        next.animate([{transform:'rotateY('+dir*88+'deg)'},{transform:'rotateY(0deg)'}],
          {duration:210,easing:'ease-out'});
        next.style.transformOrigin=dir>0?'right':'left';
      }};
  }
  for(const btn of main.querySelectorAll('[data-turn]'))btn.onclick=()=>turn(Number(btn.dataset.turn));
  book.onpointerdown=e=>{
    if(!e.isPrimary||e.button!==0||turning)return;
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
    if(slot&&(!block||!e.detail))inspect(cards.find(c=>c.id===slot.dataset.card),owned);
  };
}
// The server has already committed the reward. All reveal controls are local.
function packFoil(){
  return `<span class="foil" aria-hidden="true">
    <span class="pouch"><span class="crest">✦</span>PvM TCG<small>BASE SET</small></span>
    <span class="seal"></span><span class="seam"></span></span>`;
}

function stageReveal(flip, c){
  if(!motion())return;
  const scene=$('reward');
  scene.classList.add('sealed');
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
  for(let i=0;i<20;i++){
    const spark=document.createElement('i');
    spark.style.setProperty('--angle',i*18+'deg');
    spark.style.setProperty('--radius',(52+(i*17)%32)+'cqw');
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
      ['Current owner',r.reversedAt?'None · award reversed':who(r.owner,r.ownerId)],
      ['Event',esc(r.eventName||r.recordedEvent||'No recorded event')+(r.eventId?recordId(r.eventId):'')],
      ['Source pack ID',recordId(r.packId)],['Pack earned',auditTime(r.earnedAt)],['Card obtained',auditTime(r.obtainedAt)]
    ];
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
function inspect(c,copies,reveal=false,uid=null){
  const found=copies.get(c.id)||[];
  const badge=found.length===1?'NEW DESIGN':'DUPLICATE';
  show(`<div id="reward" class="${c.deck}">
    <small class="result">${reveal?badge+' · '+c.deck.toUpperCase():c.deck.toUpperCase()+' · #'+num(c.number)}</small>
    <h2>${esc(c.name)}</h2>
    ${found.length?`<button id="flip" aria-label="Flip card" aria-pressed="false">${art(c,1,'front')}<span class="reverse${c.installed?' custom':''}">${c.installed?'<img alt="" src="/data/designs/'+esc(c.id)+'/back">':'✧<br>PvM TCG'}</span></button>`:'<div class="empty">♢</div>'}
    ${reveal?'<div id="reveal" hidden><button class="gold">Reveal card</button><button class="skip">Skip animation</button></div>':''}
    <div class="info"><p>${c.deck} · ${c.rank==='Joker'?'Joker':c.rank+' of '+c.suit} · #${num(c.number)}</p>
    <p>${found.length?found.length+' owned · Tap card to flip':'Missing from this binder'}</p>
    <div id="origin"></div><div class="history">${found.map((x,i)=>`<button data-copy="${i}">${esc(x.collector||(x.ownerId===user.playerId?user.character:demo?x.ownerId:'Teammate'))} · ${utc(x.obtainedAt||x.earnedAt)}</button>`).join('')}</div>
    ${user.eventOrganizer&&found.length?'<details id="copyInspector"><summary>Card inspector</summary><div id="copyResult" class="copyRecord" role="status"></div></details>':''}
    ${reveal?'<button class="gold" id="find">View in binder</button>':''}</div></div>`);
  const flip=$('flip');
  if(flip){
    flip.onclick=()=>flip.setAttribute('aria-pressed',String(flip.getAttribute('aria-pressed')!=='true'));
    flip.onpointermove=e=>{
      if(!motion()||e.pointerType!=='mouse')return;
      const rect=flip.getBoundingClientRect();
      flip.style.setProperty('--shine',((e.clientX-rect.left)/rect.width*160-30)+'%');
    };
    flip.onpointerleave=()=>flip.style.removeProperty('--shine');
  }
  if(flip){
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
      $('origin').textContent=[copy.event,copy.source,copy.dropItem,copy.verifiedBy&&('Verified by '+copy.verifiedBy+' · '+utc(copy.verifiedAt)),copy.submissionId&&('Submission '+copy.submissionId)].filter(Boolean).join(' · ');
      rows.forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)));
    }
    const index=uid?found.findIndex(x=>x.id===uid):-1;
    select(index>=0?index:reveal?found.length-1:0);
    rows.forEach((b,i)=>b.onclick=()=>select(i));
  }
  if(reveal&&flip)stageReveal(flip,c);
  if(reveal)$('find').onclick=()=>{modal.close();deck=c.deck;page=Math.floor((c.slot-1)/pages());go('personal')};
}
let pendingBatch;
function pilotPacks(){
  const e=eventList.find(e=>e.id===selectedEvent);
  const hint=!e?'No competition scheduled.':e.banned?'Competition access revoked.':
    !e.submitted?'Registration is required for this event.':data.claimed?'Your ten packs for this event have been issued.':
    e.ended?'This event has ended.':!e.live?'Claim opens '+utc(e.start)+'.':'';
  return `<section class="packTester"><div><small>PRIVATE PILOT</small>
    <p>${hint||'One batch per player for this event.'} These are test cards. Live RuneScape drops are off.</p></div>
    ${hint?'':'<button id="claimPilot" class="gold">Claim 10 packs</button>'}</section>`;
}
function packs(){
  const testing=!demo&&document.documentElement.dataset.testPacks==='enabled';
  main.innerHTML=heading(`<span>${data.packs.length} unopened</span>`)+
    (pilot?pilotPacks():'')+
    (testing?`<section class="packTester"><div><small>TEST DISPENSER</small>
      <p>All six tiers. Opened cards count in both binders and hiscores.</p></div>
      <button class="gold" id="spawnPacks">Spawn 10 test packs</button></section>`:'')+
    (data.packs.length?`<div class="packs">${data.packs.map((p,i)=>`<article>${packFoil()}
    ${p.testTier?`<strong class="testTier" data-tier="${esc(p.testTier)}">${esc(p.testTier)} · Test pack</strong>`:''}
    <p>Earned ${utc(p.earnedAt)}</p><button class="gold" data-open="${i}">Open pack</button></article>`).join('')}</div>`:
    '<div class="panel"><h2>No unopened packs</h2><p>New packs will appear here when you earn them.</p><button data-back>My binder</button></div>');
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
      const result=demo?preview.open(pack.id):await api('packs/'+encodeURIComponent(pack.id)+'/open',null);
      await refresh();
      if(result.copies.length>1){
        show(`<section class="review"><small>PACK OPENED</small><h2>${result.copies.length} cards</h2>
          ${result.copies.map((copy,i)=>{
            const c=cards.find(card=>card.id===copy.designId);
            return `<p><button data-reward="${i}">${esc(c.deck)} · ${esc(c.rank)}${esc(c.symbol)} · ${esc(c.name)}</button></p>`;
          }).join('')}</section>`);
        detail.querySelectorAll('[data-reward]').forEach(button=>button.onclick=()=>{
          const copy=result.copies[button.dataset.reward];
          inspect(cards.find(c=>c.id===copy.designId),data.personal,true,copy.id);
        });
        return;
      }
      const c=cards.find(c=>c.id===result.copies[0].designId);
      if(c){inspect(c,data.personal,true,result.copies[0].id);modal.scrollTop=0}
    }finally{btn.disabled=false;btn.textContent='Open pack'}
  }));
}
function scores(){
  const {event}=data.scores;
  main.innerHTML=heading()+`<section class="panel">
    <small>${event?utc(event.start)+' – '+utc(event.end):'ALL TIME'}</small>
    <h2>${event?esc(event.name):'Collection standings'}</h2><p>Unique standard cards determine rank. Jokers are shown separately.</p>
    <div class="tabs">${['players','teams'].map(k=>`<button data-group="${k}" aria-pressed="${group===k}">${k==='teams'?'Teams':'Players'}</button>`).join('')}</div>
    <table><thead><tr><th>Rank</th><th>${group==='players'?'Player':'Team'}</th><th>Cards</th><th>Jokers</th></tr></thead>
    <tbody>${!data.scores[group].length?`<tr><td colspan="4">${group==='teams'?'No assigned teams yet':'No registrations yet'}</td></tr>`:''}${data.scores[group].map(row=>`<tr class="${row.mine?'mine':''}"><td>${row.position}</td><td>${esc(row.name)}${row.mine?' ✦':''}</td><td>${row.standard}</td><td>${row.joker}</td></tr>`).join('')}</tbody></table></section>`;
}
main.addEventListener('click',e=>{
  const b=e.target.closest('button');
  if(!b)return;
  if(b.id==='refresh')run(refresh);
  if(b.hasAttribute('data-back'))go('personal');
  if(b.dataset.group){group=b.dataset.group;scores()}
});
document.addEventListener('keydown',e=>{
  if(modal.open||!$('book')||e.target.matches('input,select')||e.altKey||e.ctrlKey)return;
  const dir={ArrowLeft:-1,ArrowRight:1}[e.key];
  if(dir)main.querySelector('[data-turn="'+dir+'"]').click();
});
narrow.onchange=()=>{if($('book')){page=narrow.matches?page*2:Math.floor(page/2);binder()}};
$('mode').textContent=demo?'Preview · Sample data':pilot?'Private pilot · Test cards only':'PvM TCG · Local server';
run(async()=>{
  const r=await fetch('/data/base-set.json');
  if(!r.ok)throw Error('Catalogue unavailable');
  cards=catalogue(await r.json());
  if(demo){preview=await sample(cards);await refresh();return}
  const outcome=new URLSearchParams(location.search).get('discord');
  if(discordEnabled&&outcome){
    history.replaceState(null,'',location.pathname);
    if(outcome==='finish'){
      try{
        token=(await api('discord/finish',null)).token||'';
        await refresh();return;
      }catch{token=''}
    }
    status(outcome==='invite'?'Private pilot. Ask the organiser to invite your Discord account.':'Discord sign-in failed or expired. Try again.');
  }else if(discordEnabled){
    const res=await fetch('/api/v1/me',{headers:{'X-PvM-Login':'discord'},cache:'no-store'});
    if(res.ok){await refresh(await res.json());return}
  }
  login();
});
