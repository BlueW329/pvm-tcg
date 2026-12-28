import { $, api, esc, isDemo, refresh, run, show, state, utc } from './navigation.js';
import { SEALED_JOKER_ID } from './finishes.js';
import { competitiveBoard } from './hiscores.js';
import { forgePanel } from './reforge.js';

// Keep concrete copy IDs for commands. Count duplicates once per panel load.
export function leagueGroups(league) {
  const groups = new Map();
  for (const c of league.cards) {
    // Shared-copy events require captains to choose a particular owner's card.
    const key = league.dual ? c.design : c.id;
    if (!groups.has(key)) groups.set(key, {
      design:c.design, total:0, spent:0, reserved:0, cooling:0, reforged:0,
      ready:0, next:null, trades:new Map()
    });
    const g = groups.get(key);
    g.total++;
    if (c.sealed) { g.sealed=true; continue; }
    if (c.reforged) g.reforged++;
    const cooling = c.until && c.until >= league.round;
    if (!c.reserved && !c.exhausted && (!league.scored || !cooling)) {
      // Natural and reforged copies have different future reforge eligibility.
      const kind = c.reforged ? 'Reforged' : 'Natural';
      if (!g.trades.has(kind)) g.trades.set(kind, {id:c.id, count:0});
      g.trades.get(kind).count++;
    }
    if (c.exhausted) g.spent++;
    else if (cooling) g.cooling++;
    else if (c.reserved && !league.hand?.ids.includes(c.id)) g.reserved++;
    else {
      g.ready++;
      // Keep the submitted copy when editing, otherwise spare natural ingredients.
      if (!g.next || league.hand?.ids.includes(c.id) ||
          (c.reforged && !g.next.reforged && !league.hand?.ids.includes(g.next.id))) g.next = c;
    }
  }
  return [...groups.values()];
}

// Reuse the participant session and selected competition. The server owns all decisions.
export async function leaguePanel(leagueState = null, spoilers = false) {
  const event = state.selectedEvent;
  const wantSpoilers = leagueState ? !!leagueState.spoilers : !!spoilers;
  const league = leagueState || await api('league' + (wantSpoilers ? '?spoilers=true' : ''));
  if (event !== state.selectedEvent || (state.busy && state.dismissedSeq === state.actionSeq)) return;
  const demo = isDemo();
  const detail = $('detail');
  const designs = new Map(state.cards.map(c => [c.id, c]));
  const name = id => {
    if (id === SEALED_JOKER_ID) return 'Prismatic · Sealed wildcard';
    const card = designs.get(id);
    return card ? `${card.deck} ${card.rank}${card.symbol} · #${card.number}` : id;
  };
  const hand = h => h ? esc(((h.value??h.bandPoints)?(h.value??h.bandPoints)+' pts · ':'') + h.label + ' · ' + h.designs.map(name).join(' / ')) : 'None';
  const options = entries => entries.map(([id, label]) =>
    `<option value="${esc(id)}">${esc(label)}</option>`).join('');
  const canPlay = league.captain && league.round;
  const runCommand = (action, body = {}) => run(async () => {
    try {
      if (event !== state.selectedEvent) throw Error('Competition changed. Reopen the league.');
      const next = await api('league', {action, round: league.round || 0, spoilers:!!league.spoilers, ...body});
      if (['accept','visibility','settle'].includes(action)) await refresh();
      await leaguePanel(next);
    } catch (error) {
      if ($('leagueMessage')) $('leagueMessage').textContent = error.message;
      else throw error;
    }
  });
  const title = `<small>EXPERIMENTAL · ${esc(state.eventList.find(e => e.id === event)?.name)}</small>
    <h2>Team league</h2>${demo?'<p>Practice only · Use organiser controls to end a round, reveal scores or release the Jokers. Try the incoming offer below. Outgoing offers expire at round end.</p>':''}<p id="leagueMessage" role="alert"></p>`;
  if (!league.enabled) {
    show(`<section class="review league">${title}${league.admin ? `
      <p>Enable once for this event. Only new qualifying rewards enter the league.
      Captains can exchange team members’ cards. Review the rules with players first.</p>
      <p>Each boss row sets rank, card count, minimum tier (0–4), five material weights and bonus Joker probability. An optional sixth value multiplies the card count.</p>
      <textarea aria-label="League rules" rows="14" id="leagueRules">${league.scored ? `Bronze → Dragon
Slot points · ${league.rules.weights.join(' / ')}
Full binders · ${league.rules.bonuses.join(' / ')}
First Joker · +${league.rules.joker}

Bronze hands · high card through royal flush score 1–10. Five of a kind scores 14. Add 4 per tier above Bronze. One Joker maximum.` : esc(JSON.stringify(league.rules,null,2))}</textarea>
      <button class="gold" id="enableLeague">Enable and freeze rules</button>` :
      'The organiser has not enabled league play.'}</section>`);
    if ($('enableLeague')) $('enableLeague').onclick = () => {
      try {
        const rules = JSON.parse($('leagueRules').value);
        if (confirm('Enable these rules permanently for this event?')) runCommand('enable', {rules});
      } catch (error) { $('leagueMessage').textContent = error.message; }
    };
    return;
  }
  const picked = (league.hand?.ids || []).filter(id=>league.cards.some(c=>c.id===id));
  const groups = leagueGroups(league);
  const available = groups.flatMap(g => [...g.trades].map(([kind, {id,count}]) =>
    ({id,design:g.design,label:name(g.design)+' · '+kind+' ×'+count+(league.dual?'':' · '+id.slice(-6))})));
  const tradeOption = c => [c.id, c.label];
  const confirmTrade = (id,incoming) => {
    if (!league.scored) return true;
    const before = league.cards.map(c=>c.design);
    const after = league.cards.filter(c=>c.id!==id).map(c=>c.design).concat(incoming);
    return confirm(`Trade ${name(league.cards.find(c=>c.id===id).design)} for ${name(incoming)}? ${league.hiddenCount?"Visible cards only":"Team binder at current holdings"} · ${binderValue(league,designs,before)} → ${binderValue(league,designs,after)} pts. Both teams spend one token on acceptance.`);
  };
  const spoilerBanner = league.collector && (league.captain || league.admin) && (league.hiddenCount > 0 || league.spoilers)
    ? `<div class="spoilerBox">
        <span>${league.spoilers
          ? 'Spoiler view active: showing your unopened personal pack pulls in the team pool. Sealed Jokers remain concealed.'
          : `${league.hiddenCount} of your own unopened team ${league.hiddenCount===1?'card is':'cards are'} hidden to avoid pack spoilers.`}</span>
        <button type="button" id="toggleSpoilers" class="secondaryBtn">${league.spoilers ? 'Hide my unopened cards' : 'Reveal team cards (spoilers)'}</button>
      </div>`
    : (league.collector && league.hiddenCount > 0
      ? `<p class="spoilerNote">${league.hiddenCount} of your own unopened team ${league.hiddenCount===1?'card is':'cards are'} hidden until you open your personal packs.</p>` : '');
  const exchange = league.offers.slice().reverse().map(o => {
    const incoming = o.dst === league.team;
    const matches = available.filter(c => c.design === o.want);
    return `<article><b>${esc(o.src)} → ${esc(o.dst)}</b> · ${esc(o.status)}
      <p>${esc(name(o.design))}${o.reforged?' · ⚒ Reforged':''} for ${esc(name(o.want))}</p>
      ${canPlay && o.status === 'open' && (incoming || o.src === league.team) ? `
        ${incoming && matches.length ? `<select aria-label="Return copy" id="return${o.id}">${options(matches.map(tradeOption))}</select>
        <button data-answer="accept" data-id="${o.id}">Accept</button>` : ''}
        <button data-answer="${incoming?'reject':'cancel'}" data-id="${o.id}">${incoming?'Reject':'Cancel'}</button>` : ''}
      </article>`;
  }).join('');
  show(`<section class="review league">${title}
    <p>${esc(league.team || (league.registered?'Awaiting team':'Organiser'))} · ${league.round ? 'Round '+league.round+' closes '+utc(league.deadline) : 'Outside play window'}
    <button id="reloadLeague">Refresh</button></p>
    ${league.round && (league.team || league.registered) ? '<button id="openForge" class="gold">⚒ Reforge my cards</button>' : ''}
    ${canPlay && league.dual ? '<button id="teamForge" class="gold">⚒ Reforge team cards</button>' : ''}
    ${league.scored ? `
      ${league.admin?'<details><summary>Organiser controls</summary>'+leagueControls(league)+'</details>':''}
      ${competitiveBoard(league.standings,league.visibility,league.admin&&!demo)}
      ${leagueHistory(league,name)}
      <h3>Blind poker</h3>
      <p>Five cards · lowest ordinary tier sets points. ${league.rules.exhaustAll?'Each team copy plays once per event. Spent copies keep binder points but cannot be traded or reforged.':'Played copies rest next round. Each Joker can play once.'} Edit until the deadline.</p>` :
      league.collector ? '<h3>Collector preview · band scoring</h3><p>Settled copies are spent for this event.</p>' :
      league.dual ? '<p>Personal upgrades only affect your binder. Captains share team cards and trade tokens.</p><h3>Practice hand · unscored</h3><p>Submitted cards stay reserved until withdrawal or round close.</p>' : '<h3>Blind poker</h3>'}
    <p>Last played · ${hand(league.previous)}</p><p>Submitted · ${hand(league.hand)}</p>
    ${canPlay ? `<div class="slots" id="picks"></div>
      <p role="status" id="evaluation"></p>
      <button class="gold" id="playHand">Submit hand</button>
      ${league.hand ? '<button id="clearHand">Withdraw</button>' : ''}` : ''}
    ${spoilerBanner}
    ${league.suggestedHand ? `<p class="suggestRow"><button type="button" id="useSuggested" class="secondaryBtn">Suggested: ${esc(league.suggestedHand.label)} (${league.suggestedHand.value ?? league.suggestedHand.bandPoints} pts)</button></p>` : ''}
    <h3>Team cards · ${league.cards.length}</h3>
    <input id="findCard" aria-label="Filter cards" placeholder="Search material, rank or number">
    <div id="pool"></div>
    <h3>Exchange · ${league.tokens} ${league.tokens===1?'token':'tokens'} available</h3>
    ${league.scored ? `<div class="scoreNote"><strong>${league.wallet.ordinary} / ${league.rules.cap}</strong> ordinary · +${league.rules.tokens} daily
      ${league.wallet.nextRefill?`<br><small>Next refill · ${utc(league.wallet.nextRefill)}</small>`:''}
      <br>${league.wallet.expires.length} recovery · spent first
      ${league.wallet.expires.map(t=>`<br><small>1 expires ${utc(t)}</small>`).join('')}</div>`:''}
    ${canPlay && available.length && league.teams.length > 1 ? `
      <p>Offers expire at round close. One token per team. ${league.scored?'Only your card is reserved. Both balances are checked when the trade is accepted.':'The offer holds your token and card until resolved.'} Requested designs may be fulfilled with a reforged copy.</p>
      <label>To team<select id="recipient">${options(league.teams.filter(t=>t!==league.team).map(t=>[t,t]))}</select></label>
      <label>Give<select id="give">${options(available.map(tradeOption))}</select></label>
      <label>Request<select id="want">${options(state.cards.filter(c=>league.jokersReleased!==false || c.deck!=='Prismatic').map(c=>[c.id,name(c.id)]))}</select></label>
      <button id="sendOffer">Reserve and offer</button>` : ''}
    ${exchange || '<p>No offers yet.</p>'}
    ${league.scored ? '' : league.dual && !league.collector ? '<p>See Hiscores for current binder standings.</p>' : `
    <h3>Standings</h3>
    <table><thead><tr><th>Team</th><th>Poker</th><th>Unique</th><th>Total</th></tr></thead>
    <tbody>${league.standings.map(s=>`<tr><td>${esc(s.team)}</td><td>${s.poker}</td><td>${s.unique}</td><td>${s.total}</td></tr>`).join('')}</tbody></table>
    <details><summary>Round history</summary>${league.history.map(h=>`<p>R${h.round} · ${esc(h.team)} +${h.points}<br>${hand(h)}</p>`).join('')}</details>`}
    <details><summary>Event rules</summary><pre>${league.scored ? `Bronze → Dragon
Slot points · ${league.rules.weights.join(' / ')}
Full binders · ${league.rules.bonuses.join(' / ')}
First Joker · +${league.rules.joker}

Bronze hands · high card through royal flush score 1–10. Five of a kind scores 14. Add 4 per tier above Bronze. One Joker maximum.` : esc(JSON.stringify(league.rules,null,2))}</pre></details>
    ${league.admin && !demo ? `<details><summary>${league.scored?"Captain assignments":"Organiser controls"}</summary>
      ${Object.entries(league.roster).map(([id,t])=>`<p>${esc(t)} · ${esc(league.names[id] || id)}
      <button data-role="${esc(id)}">${league.roles[id]?'Revoke':'Appoint captain'}</button></p>`).join('')}
      ${Object.entries(league.submissions).map(([team,h])=>`<p>${esc(team)} · ${hand(h)}</p>`).join('')}</details>` : ''}
    </section>`);
  if ($('scheduleOdds')) $('scheduleOdds').onsubmit=e=>{
    e.preventDefault();
    const f=new FormData(e.target);
    run(async()=>{
      if (event!==state.selectedEvent) throw Error('Competition changed. Reopen the league.');
      const out=$('revisionResult');
      try {
        const revision=await api('events/'+event+'/reward-revisions',{
          effective:f.get('effective')+':00Z',reason:f.get('reason')});
        out.textContent='Revision '+revision.revision+' scheduled for '+utc(revision.effective);
      } catch (error) { out.textContent=error.message; }
    });
  };
  if ($('applyBoard')) $('applyBoard').onclick = () => {
    const mode=$('boardMode').value;
    if (confirm('Change leaderboard visibility to '+mode+' for all players?')) {
      runCommand('visibility',{mode,breakdown:$('showBreakdown').checked});
    }
  };
  if ($('settleHands')) $('settleHands').onclick = () => runCommand('settle');
  if ($('toggleSpoilers')) $('toggleSpoilers').onclick = () => {
    if (!league.spoilers && !confirm('Reveal team copies from your unopened personal packs? This may spoil cards before you open them.')) return;
    run(() => leaguePanel(null, !league.spoilers));
  };
  if ($('releaseJokers')) $('releaseJokers').onclick = () => {
    const reason = demo ? (confirm('Release the practice Jokers and celebrate in the Emporium?')?'Preview':null) : prompt('Audit reason for releasing all sealed Prismatic Jokers in this event:', 'Official Joker reveal');
    if (!reason || !reason.trim()) return;
    run(async () => {
      await api('events/' + encodeURIComponent(event) + '/release-jokers', {reason: reason.trim()});
      await refresh();
      await leaguePanel(null, !!league.spoilers);
    });
  };
  if ($('openForge')) $('openForge').onclick = () =>
    forgePanel(league.dual ? {...league, cards:league.personal} : league, event, designs, name);
  if ($('teamForge')) $('teamForge').onclick = () => forgePanel(league, event, designs, name, 'team');
  $('reloadLeague').onclick = () => run(() => leaguePanel(null, !!league.spoilers));
  detail.querySelectorAll('[data-role]').forEach(b => b.onclick = () =>
    runCommand('role', {player:b.dataset.role, grant:!league.roles[b.dataset.role]}));
  detail.querySelectorAll('[data-answer]').forEach(b => b.onclick = () => {
    const id = Number(b.dataset.id);
    if (b.dataset.answer==='accept' && !confirmTrade($('return'+id).value,league.offers.find(o=>o.id===id).design)) return;
    runCommand(b.dataset.answer, {offer:id, ids:b.dataset.answer==='accept'?[$('return'+id).value]:[]});
  });
  if ($('sendOffer')) $('sendOffer').onclick = () => confirmTrade($('give').value,$('want').value) && runCommand('offer',
    {target:$('recipient').value, ids:[$('give').value], want:$('want').value});
  if ($('clearHand')) $('clearHand').onclick = () => runCommand('withdraw');
  if (canPlay) $('playHand').onclick = () => runCommand('submit', {ids:picked});
  const byId = new Map(league.cards.map(c => [c.id, c]));
  if ($('useSuggested')) $('useSuggested').onclick = () => {
    picked.splice(0, picked.length, ...league.suggestedHand.ids.filter(id => byId.has(id)));
    update();
  };
  const pool = $('pool');
  function filter() {
    const q = $('findCard').value.toLowerCase();
    const selected = new Set(picked.map(id => byId.get(id).design));
    pool.innerHTML = groups.map(g => {
      const chosen = selected.has(g.design);
      const ready = g.ready - Number(picked.includes(g.next?.id));
      const label = [
        name(g.design) + ' ×' + g.total, g.sealed?'Sealed':ready+' ready',
        chosen && 'Selected', g.spent && g.spent+' exhausted',
        g.reserved && g.reserved+' reserved', g.cooling && g.cooling+' cooling',
        g.reforged && g.reforged+' Reforged', !league.dual && g.next?.id.slice(-6)
      ].filter(Boolean).join(' · ');
      if (!label.toLowerCase().includes(q)) return '';
      return `<button data-copy="${esc(g.next?.id || '')}" ${!canPlay || chosen || !ready || picked.length===5?'disabled':''}>${esc(label)}</button>`;
    }).join('') || '<p>No matching cards.</p>';
  }
  $('findCard').oninput = filter;
  pool.onclick = e => {
    if (e.target.dataset.copy) { picked.push(e.target.dataset.copy); update(); }
  };
  let revision = 0;
  async function update() {
    filter();
    if (!canPlay) return;
    const current = ++revision;
    $('picks').innerHTML = Array.from({length:5}, (_,i) => picked[i] ?
      `<button data-slot="${i}">${esc(name(byId.get(picked[i]).design))} ×</button>` : '<span>+</span>').join('');
    $('picks').querySelectorAll('button').forEach(b => b.onclick = () => {
      picked.splice(Number(b.dataset.slot),1); update();
    });
    const output = $('evaluation');
    $('playHand').disabled = true;
    output.textContent = picked.length ? 'Checking…' : 'Choose up to five team cards.';
    if (league.scored && picked.length<5) {
      output.textContent = 'Select '+(5-picked.length)+' more · five cards required';
      return;
    }
    if (!picked.length) return;
    try {
      const result = await api('league', {action:'preview', ids:picked, round:league.round});
      if (revision !== current || !output.isConnected) return;
      output.textContent = league.scored ?
        `${result.material} ${result.label} · +${result.value} pts · ${league.rules.exhaustAll?'all five copies spent on settlement':'unavailable next round'+(result.tiers.includes(5)?' · Joker spent for event':'')}` :
        league.collector ? `${result.band} ${result.label} · +${result.bandPoints} pts` :
        result.label + ' · ' + result.score.slice(1).join(' / ');
      $('playHand').disabled = false;
    } catch (error) { if (revision === current) output.textContent = error.message; }
  }
  await update();
}

function leagueControls(league) {
  const {visibility, day, changes, names, rules} = league;
  const demo = isDemo();
  return `<div class="controlBox">
    ${league.collector ? (league.jokersReleased ? 'Prismatic Jokers · Released' : '<button type="button" class="gold" id="releaseJokers">Release sealed Jokers</button>') : ''}
    <h3>Public leaderboard</h3>
    ${day>=9 && visibility.mode==='hidden'?'<p class="scoreNote">Day 9 reveal window. Reveal after the third hand closes to leave two public rounds.</p>':''}
    <label>What teams see<select id="boardMode">
      ${[['hidden','Hidden · alphabetical'],['positions','Positions only'],['full','Full scores']].map(([value,label])=>
        `<option value="${value}" ${value===visibility.mode?'selected':''}>${label}</option>`).join('')}
    </select></label>
    <label><input id="showBreakdown" type="checkbox" ${visibility.breakdown?'checked':''}> Include breakdowns with full scores</label>
    <p>Teams always see their own points. Settled hands are public in every mode.</p>
    <button id="applyBoard">Apply visibility</button>
    ${demo ? (league.round?'<button id="settleHands">End practice round</button>':'Practice complete') : `<button id="settleHands">Settle closed rounds</button>
    <details><summary>Schedule reward changes</summary>
      <p>Load the private settings already prepared on the server. Use a future UTC time within this event. Earlier drops keep their odds.</p>
      <form id="scheduleOdds">
        <label>Effective time (UTC)<input type="datetime-local" name="effective" required></label>
        <label>Reason<input name="reason" maxlength="500" required></label>
        <button>Schedule changes</button>
        <p id="revisionResult" role="status"></p>
      </form>
    </details>`}
    <details><summary>Visibility log · ${changes.length}</summary>${changes.map(c=>
      `<p>${utc(c.created)} · ${esc(names[c.actor]||c.actor)} · ${esc(c.mode)}${c.breakdown?' + breakdown':''}</p>`).join('')}</details>
    <p>Fixed for this event · ${rules.tokens} tokens daily, cap ${rules.cap}, refunds last ${rules.refundHours}h. ${rules.exhaustAll?'All played copies exhaust for the event.':'One round of cooldown. Each Joker plays once.'}</p>
    </div>`;
}

function leagueHistory(league, name) {
  return `<details><summary>Played hands · ${league.history.length}</summary>
    ${league.history.slice().reverse().map(h=>`<article>
      <b>Round ${h.round} · ${esc(h.team)}</b>
      <p>${esc(h.material)} ${esc(h.label)} · ${h.points?'+'+h.points+' pts':'Voided'}</p>
      <div class="historyCards">${h.designs.map(id=>`<span>${esc(name(id))}</span>`).join('')}</div>
    </article>`).join('')||'<p>Hands appear when each round closes.</p>'}</details>`;
}

// Recalculate from distinct designs so losing the last copy includes a lost completion bonus.
export function binderValue(league, designs, ids) {
  const count = new Map();
  for (const id of new Set(ids)) {
    const tier = id === SEALED_JOKER_ID ? 'Prismatic' : designs.get(id).deck;
    count.set(tier,(count.get(tier)||0)+1);
  }
  const r=league.rules;
  return ['Bronze','Steel','Mithril','Rune','Dragon'].reduce((sum,t,i)=>{
    const n=count.get(t)||0;
    return sum+n*r.weights[i]+(n===52?r.bonuses[i]:0);
  },count.has('Prismatic')?r.joker:0);
}
