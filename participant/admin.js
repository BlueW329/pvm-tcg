import { $, activeStatusNode, api, auditTime, esc, num, refresh, run, show, state, status, utc } from './navigation.js';
import { dropAdmin } from './drop-admin.js';

export function teamImpact(plan){
  if(!plan)return '';
  return `Undo ${plan.trades.length} team trades and ${plan.forges.length} team upgrades. Release ${plan.offers.length} offers and ${plan.hands.length} hands. Each undone trade refunds both teams.`;
}
function auditEntry(e){
  const trade=e.kind==='trade'||e.kind==='undo';
  const label={forge:e.undone?'Team upgrade reversed':'Team upgrade',move:'Team move',ban:'Competition ban',pack:'Pack reversed',trade:'Trade kept',undo:'Trade reversed',release:'Jokers released'}[e.kind];
  const parties=esc(e.first)+(e.kind==='move'?' · '+esc(e.fromTeam||'Unassigned')+' → '+esc(e.toTeam):'')+(trade?' ↔ '+esc(e.second):'');
  const cause=e.teamAction?'team correction':e.ban?'Ban #'+esc(e.ban):'Pack correction';
  const credit=e.credits.map(name=>esc(name)+' +1 token').join(' · ');
  const cardLines=e.cards.map((c,i)=>`<li>
    ${trade?esc(i?e.second:e.first)+' offered ':e.kind==='forge'?c.copyId===e.output?'Output · ':'Input · ':''}<b>${esc(c.title)}</b> · ${esc(c.material)} ${c.sealed?'(Veiled)':'#'+num(c.number)}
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
    <option value="trade">Kept trades</option><option value="forge">Team upgrades</option><option value="release">Joker releases</option></select></label><button class="gold">Search</button></form>
    <p id="reviewStatus" role="status"></p><div id="auditRows"></div>
    <button id="auditMore" hidden>Show older records</button>
    <button id="auditBack">Back to competition admin</button></section>`,true);
  const form=$('auditSearch'),rows=$('auditRows'),more=$('auditMore'),message=activeStatusNode();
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
      <div id="signupAnswers"></div>
      <label>Destination<select name="destination" required disabled></select></label>
      <label id="newTeamLabel" hidden>New team name<input maxlength="32" name="newTeam" disabled></label>
      <p id="moveImpact"></p>
      <label>Reason for move<input name="reason" required maxlength="500"></label>
      <button class="gold" disabled>Confirm team move</button>
    </form>
    <p id="reviewStatus" role="status"></p><button id="teamsBack">Back to competition admin</button></section>`,true);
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
    $('signupAnswers').innerHTML=(p?.responses||[]).map(r=>`<p><b>${esc(r.question)}</b><br>${esc(r.answer)}</p>`).join('');
    destination.disabled=!p;
    destination.innerHTML='<option value="">Choose a team</option>'+teams.map((t,i)=>
      t.id===p?.teamId?'':`<option value="${i}">${esc(t.id)} · ${t.size} members</option>`).join('')+
      '<option value="new">Create a new team…</option>';
    reason.value=newTeam.value='';
    destination.onchange();
    $('moveImpact').textContent=p&&!p.teamId?'First assignment includes cards already earned in this event.':p?
      'Earlier cards stay personal. Only packs earned and trades received after this move count for the new team. '+
      (event.id?'This ends any captain role for this event.':
      (p.admin?'Competition admin rights remain.':p.moderator?'Their team moderator access will be removed.':'')):'';
  };
  form.onsubmit=e=>{
    e.preventDefault();
    const p=selected(),toTeam=creating()?newTeam.value.trim():teams[destination.value]?.id;
    if(!p||!toTeam||!reason.value.trim())return;
    const reasonText=reason.value.trim();
    run(async()=>{
      submit.disabled=true;
      try{
        const path='competition/moves/'+encodeURIComponent(p.id);
        const impact=event.dual?await api(path):undefined;
        if(!confirm('Move '+p.name+' from '+(p.teamId||'Unassigned')+' to '+toTeam+'? '+teamImpact(impact)))return;
        await api(path,{impact,
          fromTeam:p.teamId,toTeam,create:creating(),version:p.version,reason:reasonText,
          start:event.start,end:event.end});
        await refresh();
        if(form.isConnected){
          await manageTeams();
          activeStatusNode().textContent=p.name+' moved from '+(p.teamId||'Unassigned')+' to '+toTeam+'.';
        }
      }finally{submit.disabled=false}
    });
  };
  $('teamsBack').onclick=()=>run(competitionPanel);
}
export async function competitionPanel(){
  const {event,players,actor}=await api('competition/roster');
  show(`<section class="review"><h2>Competition admin</h2>
    <p>${esc(event.name)} · ${utc(event.start)} – ${utc(event.end)}</p>
    <p id="reviewStatus" role="status"></p>
    <div class="adminGrid">
      <button class="gold" id="teamsOpen">Manage teams</button>
      <button id="auditOpen">View competition audit</button>
      ${event.id?'<button id="claimAdmin">Drop verifiers &amp; evidence</button>':''}
      <button id="reviewEvent" class="gold">Review event awards</button>
      ${event.collector&&!event.jokersReleased?'<button id="adminReleaseJokers" class="gold">Release sealed Jokers</button>':''}
    </div>
    <h3>Disqualification review</h3><label>Participant<select id="target"><option value="">Select a character</option>
    ${players.filter(p=>p.id!==actor).map(p=>`<option value="${esc(p.id)}">${esc(p.name)} · ${esc(p.teamId||'Unassigned')}${p.created?' · Banned':''}</option>`).join('')}</select></label>
    <div id="impact"></div></section>`,true);
  const target=$('target'),impact=$('impact');
  if($('claimAdmin'))$('claimAdmin').onclick=()=>run(()=>dropAdmin(0,'',$('detail')));
  if($('adminReleaseJokers'))$('adminReleaseJokers').onclick=()=>{
    const reason=prompt('Audit reason for releasing all sealed Prismatic Jokers in '+event.name+':','Official Joker reveal');
    if(!reason||!reason.trim())return;
    run(async()=>{
      await api('events/'+encodeURIComponent(event.id)+'/release-jokers',{reason:reason.trim()});
      await refresh();
      await competitionPanel();
      activeStatusNode().textContent='Prismatic Jokers unveiled for '+event.name+'.';
    });
  };
  $('reviewEvent').hidden=!event.id;
  $('reviewEvent').onclick=()=>reviewAwards(event);
  $('teamsOpen').onclick=()=>run(manageTeams);
  $('auditOpen').onclick=()=>run(()=>auditPanel(event));
  target.onchange=()=>{
    impact.replaceChildren();
    activeStatusNode().textContent='';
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
          <p>${plan.packs} packs including ${plan.copies} opened cards${plan.teamCopies!=null?' · '+plan.teamCopies+' team cards':''} · ${plan.trades} trades to undo · ${plan.bonuses} bonus tokens</p>
          <p>${esc(teamImpact(plan.impact))}</p>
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
              $('modal').close();
              await refresh();
              status(result.name+' disqualified · '+result.packs+' packs reversed · '+result.bonuses+' bonus tokens');
            }finally{target.disabled=false}
          });
        };
      }finally{target.disabled=false}
    });
  };
}
export function reviewAwards(event=null){
  const scoped=!!event?.id;
  show(`<section class="review"><h2>${scoped?'Event awards':'Team awards'}</h2>
    ${scoped?'<p>'+esc(event.name)+' · All registered players</p><button id="awardBack">Back to competition admin</button>':''}
    <form id="lookupAward"><label>Character, drop, pack or copy ID
      <input name="query" maxlength="100" placeholder="Leave blank for recent awards">
    </label><button class="gold">Search</button></form>
    <p id="reviewStatus" role="status"></p><div id="awards"></div></section>`,true);
  if(scoped)$('awardBack').onclick=()=>run(competitionPanel);
  const form=$('lookupAward'),list=$('awards'),message=activeStatusNode();
  async function search(){
    const query=form.elements.query.value.trim();
    message.textContent='Checking team awards…';
    list.replaceChildren();
    const rows=await api('moderation/awards?q='+encodeURIComponent(query));
    message.textContent=rows.length?'Showing '+rows.length+' of up to 50 recent matches.':'No matching awards.';
    for(const row of rows){
      const entry=document.createElement('details');
      const rowState=row.reversedAt?'Reversed':row.openedAt?'Opened':'Pending';
      entry.innerHTML=`<summary><b>${esc(row.collector)}</b> · ${rowState}<br>
        <small>${esc(utc(row.earnedAt))} · ${esc(row.drops[0]?.encounter||'Unknown')}</small></summary>
        ${row.reversedAt?`<p><b>Reversed by ${esc(row.actorName)}</b> · ${auditTime(row.reversedAt)}<br>${esc(row.reason)}</p>`:''}
        <p>Earned ${auditTime(row.earnedAt)} · ${esc(row.event||'No event')}
        ${row.openedAt?'<br>Opened '+auditTime(row.openedAt):''}</p>
        ${row.copies.map(c=>{
          const design=state.cards.find(d=>d.id===c.designId);
          return '<p>'+esc(design?design.name+' · '+design.deck+' #'+num(design.number):c.designId)+'</p>';
        }).join('')}
        ${row.drops.map(d=>`<p>${esc(d.source)} · ${esc(d.quantity)} × item ${esc(d.itemId)}<br>
          Received ${auditTime(d.receivedAt)} · ${esc(d.evidence)}</p>`).join('')}
        <div class="refs"><p>Pack: ${esc(row.id)} · Rule: ${esc(row.rule)}
        ${row.actor?'<br>Reviewer ID: '+esc(row.actor):''}
        ${row.drops.map(d=>'<br>Drop: '+esc(d.sourceId)+' · '+esc(d.occurredAt)).join('')}
        ${(row.teamCopies||[]).map(c=>'<br>Team pack '+esc(c.packId)+' · '+esc(c.ownerId||'No active team')+'<br>Team copy '+esc(c.copyId)+' · '+esc(c.designId)).join('')}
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

        run(async()=>{
          const path='moderation/awards/'+encodeURIComponent(row.id);
          const impact=event?.dual?await api(path+'/impact'):undefined;
          if(!confirm('Reverse the award for '+row.collector+' earned '+utc(row.earnedAt)+'? '+teamImpact(impact)))return;
          await api(path+'/reverse',{reason,impact});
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
export function trackerPanel(){
  const output=$('syncReport'),button=$('syncDrops');
  const stamp=seconds=>utc(new Date(seconds*1000).toISOString());
  function report(r){
    if(!r){output.textContent='No checks yet.';return}
    const lines=[r.added+' new packs · '+r.missing+' missing',
      'Checked '+stamp(r.checkedAt),'Next check '+stamp(r.nextCheck)];
    if(r.firstMissing)lines.push('First missing record '+r.firstMissing);
    if(r.outsideRoster?.length)lines.push(r.outsideRoster.length+' outside the event roster');
    if(r.issueCount)lines.push(r.issueCount+' to review',...r.issues);
    output.textContent=lines.join('\n');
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
