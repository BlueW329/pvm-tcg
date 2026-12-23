import { $, api, esc, heading, isDemo, num, state, utc } from './navigation.js';

function agoLabel(seconds){
  if(seconds==null||seconds<45)return 'just now';
  const mins=Math.floor(seconds/60);
  return mins<1?'<1m ago':mins+'m ago';
}
function tierBadges(tiers){
  if(!tiers)return '';
  const order=['Prismatic','Dragon','Rune','Mithril','Steel','Bronze'];
  const badges=order.filter(t=>tiers[t]).map(t=>`<span class="tierChip ${t}">${tiers[t]} ${t}</span>`);
  return badges.length?`<div class="tierChips">${badges.join('')}</div>`:'';
}
export function syncHiscorePresence(){
  clearInterval(state.hiscoreTimer);
  state.hiscoreTimer=0;
  if(state.section!=='scores'||isDemo())return;
  const ping=async()=>{
    if(state.busy||document.hidden||state.section!=='scores'||!state.user?.character)return;
    try{
      state.data.scores=await api('hiscores');
      if(state.section==='scores'&&!$('modal').open)scores();
    }catch{}
  };
  ping();
  state.hiscoreTimer=setInterval(ping,45000);
}
export function scores(){
  const {event,viewers=[],recentPulls=[]}=state.data.scores;
  const rows=state.data.scores[state.group]||[];
  const board=state.group==='teams' && state.data.scores.visibility;
  const presenceHtml=`<div class="presenceBar" aria-label="Active spectators">
    <span class="liveDot" aria-hidden="true"></span>
    <strong>Watching now <small>(last 10m)</small>:</strong>
    ${viewers.length?`<div class="viewerChips">${viewers.map(v=>`<span class="viewerChip${v.mine?' mine':''}"><b>${esc(v.name)}</b>${v.mine?' <em>(you)</em>':''}${v.team?' · '+esc(v.team):''} <small>${agoLabel(v.secondsAgo)}</small></span>`).join('')}</div>`:'<span class="mutedText">Just you right now</span>'}
  </div>`;
  const pullsHtml=recentPulls.length?`<section class="panel pullsFeed">
    <small>LIVE CLAN ACTIVITY</small>
    <h3>Recent pulls</h3>
    <ul class="pullList">${recentPulls.map(p=>`<li class="pullItem ${esc(p.material)}">
      <span class="tierChip ${esc(p.material)}">${esc(p.material)}</span>
      <div><b>${esc(p.title)}</b> ${p.sealed?'<small>· VEILED</small>':`<small>#${num(p.number)}</small>`}<br><span>Pulled by <b>${esc(p.collector)}</b>${p.team?' · '+esc(p.team):''} · ${utc(p.obtainedAt)}</span></div>
    </li>`).join('')}</ul>
  </section>`:'';
  $('main').innerHTML=heading()+`<section class="panel scoresPanel">
    <small>${event?utc(event.start)+' – '+utc(event.end):'ALL TIME'}</small>
    <h2>${event?esc(event.name):'Collection standings'}</h2><p>${board?'Team totals include binder points, bonuses and settled hands.':'Unique standard cards determine rank. Boss bingo coverage and Jokers are tracked alongside.'}</p>
    ${presenceHtml}
    <div class="tabs">${['players','teams'].map(k=>`<button data-group="${k}" aria-pressed="${state.group===k}">${k==='teams'?'Teams':'Players'}</button>`).join('')}</div>
    ${board?competitiveBoard(rows,board,state.data.scores.organiser):`<table><thead><tr><th>Rank</th><th>${state.group==='players'?'Player':'Team'}</th><th>Bosses</th><th>Cards</th><th>Jokers</th></tr></thead>
    <tbody>${!rows.length?`<tr><td colspan="5">${state.group==='teams'?'No assigned teams yet':'No registrations yet'}</td></tr>`:''}${rows.map(row=>{
      const bosses=row.bosses??Math.min(52,row.standard);
      const pct=Math.min(100,Math.round((bosses/52)*100));
      return `<tr class="${row.mine?'mine':''}"><td>#${row.position}</td><td><div class="rankEntry"><strong>${esc(row.name)}${row.mine?' ✦':''}</strong><div class="raceBar" aria-hidden="true"><span style="width:${pct}%"></span></div>${tierBadges(row.tiers)}</div></td><td>${bosses}<small>/52</small></td><td>${row.standard}</td><td>${row.joker}</td></tr>`;
    }).join('')}</tbody></table>`}</section>${pullsHtml}`;
}

// The API supplies only the fields this viewer may see.
export function competitiveBoard(rows, display, admin) {
  const mode = {hidden:'Scores hidden',positions:'Positions only',full:'Scores published'}[display.mode];
  return `<div class="competitionBoard">
    <small>${admin?'ORGANISER VIEW · ':''}${mode}</small>
    ${rows.map(row=>`<div class="scoreRow ${row.mine?'mine':''}">
      <span>${row.position?'#'+row.position:'—'}</span>
      <b>${esc(row.team)}${row.mine?' ✦':''}</b>
      <strong>${row.total??'Hidden'}</strong>
      ${row.slots?`<div><small>${row.base} slot points · ${row.bonus} completion · ${row.jokerPoints} Joker · ${row.poker} poker</small>
        ${tierBadges(Object.fromEntries(['Bronze','Steel','Mithril','Rune','Dragon'].map((tier,i)=>[tier,row.slots[i]])))}</div>`:''}
      </div>`).join('') || '<p>No assigned teams yet.</p>'}
    </div>`;
}
