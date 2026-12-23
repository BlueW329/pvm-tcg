'use strict';
// Reuse the participant session and selected competition. The server owns all decisions.
async function leaguePanel(state = null) {
  const event = selectedEvent;
  const league = state || await api('league');
  if (event !== selectedEvent || (busy && dismissedSeq === actionSeq)) return;
  const designs = new Map(cards.map(c => [c.id, c]));
  const name = id => {
    const card = designs.get(id);
    return card ? `${card.deck} ${card.rank}${card.symbol} · #${card.number}` : id;
  };
  const hand = h => h ? esc(h.label + ' · ' + h.designs.map(name).join(' / ')) : 'None';
  const options = entries => entries.map(([id, label]) =>
    `<option value="${esc(id)}">${esc(label)}</option>`).join('');
  const canPlay = league.captain && league.round;
  const runCommand = (action, body = {}) => run(async () => {
    try {
      if (event !== selectedEvent) throw Error('Competition changed. Reopen the league.');
      const next = await api('league', {action, round: league.round || 0, ...body});
      if (action === 'accept') await refresh();
      await leaguePanel(next);
    } catch (error) {
      if ($('leagueMessage')) $('leagueMessage').textContent = error.message;
      else throw error;
    }
  });
  const title = `<small>EXPERIMENTAL · ${esc(eventList.find(e => e.id === event)?.name)}</small>
    <h2>Team league</h2><p id="leagueMessage" role="alert"></p>`;
  if (!league.enabled) {
    show(`<section class="review league">${title}${league.admin ? `
      <p>Enable once for this event. Only new qualifying rewards enter the league.
      Captains can exchange team members’ cards. Review the rules with players first.</p>
      <p>Each boss row sets rank, card count, minimum tier (0–4), five material weights and bonus Joker probability. An optional sixth value multiplies the card count.</p>
      <textarea aria-label="League rules" rows="14" id="leagueRules">${esc(JSON.stringify(league.rules,null,2))}</textarea>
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
  const picked = [...(league.hand?.ids || [])];
  const available = league.cards.filter(c => !c.reserved);
  const own = c => [c.id, name(c.design) + (c.reforged ? ' · ⚒ Reforged' : '') + ' · ' + c.id.slice(-6)];
  const exchange = league.offers.slice().reverse().map(o => {
    const incoming = o.dst === league.team;
    const matches = available.filter(c => c.design === o.want);
    return `<article><b>${esc(o.src)} → ${esc(o.dst)}</b> · ${esc(o.status)}
      <p>${esc(name(o.design))}${o.reforged?' · ⚒ Reforged':''} for ${esc(name(o.want))}</p>
      ${canPlay && o.status === 'open' && (incoming || o.src === league.team) ? `
        ${incoming && matches.length ? `<select aria-label="Return copy" id="return${o.id}">${options(matches.map(own))}</select>
        <button data-answer="accept" data-id="${o.id}">Accept</button>` : ''}
        <button data-answer="${incoming?'reject':'cancel'}" data-id="${o.id}">${incoming?'Reject':'Cancel'}</button>` : ''}
      </article>`;
  }).join('');
  show(`<section class="review league">${title}
    <p>${esc(league.team || (league.registered?'Awaiting team':'Organiser'))} · ${league.round ? 'Round '+league.round+' closes '+utc(league.deadline) : 'Outside play window'}
    <button id="reloadLeague">Refresh</button></p>
    ${league.round && (league.team || league.registered) ? '<button id="openForge" class="gold">⚒ Reforge my cards</button>' : ''}
    ${canPlay && league.dual ? '<button id="teamForge" class="gold">⚒ Reforge team cards</button>' : ''}
    ${league.dual ? '<p>Personal upgrades only affect your binder. Captains share team cards and trade tokens.</p><h3>Practice hand · unscored</h3><p>Submitted cards stay reserved until withdrawal or round close.</p>' : '<h3>Blind poker</h3>'}
    <p>Last played · ${hand(league.previous)}</p><p>Submitted · ${hand(league.hand)}</p>
    ${canPlay ? `<div class="slots" id="picks"></div>
      <p role="status" id="evaluation"></p>
      <button class="gold" id="playHand">Submit hand</button>
      ${league.hand ? '<button id="clearHand">Withdraw</button>' : ''}` : ''}
    <h3>Team cards · ${league.cards.length}</h3>
    <input id="findCard" aria-label="Filter cards" placeholder="Search material, rank or number">
    <div id="pool"></div>
    <h3>Exchange · ${league.tokens} ${league.tokens===1?'token':'tokens'} available</h3>
    ${canPlay && available.length && league.teams.length > 1 ? `
      <p>Offers expire at round close. One token per team. The offer holds your token and card until resolved. Requested designs may be fulfilled with a reforged copy.</p>
      <label>To team<select id="recipient">${options(league.teams.filter(t=>t!==league.team).map(t=>[t,t]))}</select></label>
      <label>Give<select id="give">${options(available.map(own))}</select></label>
      <label>Request<select id="want">${options(cards.map(c=>[c.id,name(c.id)]))}</select></label>
      <button id="sendOffer">Reserve and offer</button>` : ''}
    ${exchange || '<p>No offers yet.</p>'}
    ${league.dual ? '<p>See Hiscores for current binder standings.</p>' : `
    <h3>Standings</h3>
    <table><thead><tr><th>Team</th><th>Poker</th><th>Unique</th><th>Total</th></tr></thead>
    <tbody>${league.standings.map(s=>`<tr><td>${esc(s.team)}</td><td>${s.poker}</td><td>${s.unique}</td><td>${s.total}</td></tr>`).join('')}</tbody></table>
    <details><summary>Round history</summary>${league.history.map(h=>`<p>R${h.round} · ${esc(h.team)} +${h.points}<br>${hand(h)}</p>`).join('')}</details>`}
    <details><summary>Event rules</summary><pre>${esc(JSON.stringify(league.rules,null,2))}</pre></details>
    ${league.admin ? `<details><summary>Organiser controls</summary>
      ${Object.entries(league.roster).map(([id,t])=>`<p>${esc(t)} · ${esc(league.names[id] || id)}
      <button data-role="${esc(id)}">${league.roles[id]?'Revoke':'Appoint captain'}</button></p>`).join('')}
      ${Object.entries(league.submissions).map(([team,h])=>`<p>${esc(team)} · ${hand(h)}</p>`).join('')}</details>` : ''}
    </section>`);
  if ($('openForge')) $('openForge').onclick = () =>
    forgePanel(league.dual ? {...league, cards:league.personal} : league, event, designs, name);
  if ($('teamForge')) $('teamForge').onclick = () => forgePanel(league, event, designs, name, 'team');
  $('reloadLeague').onclick = () => run(() => leaguePanel());
  detail.querySelectorAll('[data-role]').forEach(b => b.onclick = () =>
    runCommand('role', {player:b.dataset.role, grant:!league.roles[b.dataset.role]}));
  detail.querySelectorAll('[data-answer]').forEach(b => b.onclick = () => {
    const id = Number(b.dataset.id);
    runCommand(b.dataset.answer, {offer:id, ids:b.dataset.answer==='accept'?[$('return'+id).value]:[]});
  });
  if ($('sendOffer')) $('sendOffer').onclick = () => runCommand('offer',
    {target:$('recipient').value, ids:[$('give').value], want:$('want').value});
  if ($('clearHand')) $('clearHand').onclick = () => runCommand('withdraw');
  if (canPlay) $('playHand').onclick = () => runCommand('submit', {ids:picked});
  const byId = new Map(league.cards.map(c => [c.id, c]));
  const pool = $('pool');
  function filter() {
    const q = $('findCard').value.toLowerCase();
    const matches = league.cards.filter(c => own(c)[1].toLowerCase().includes(q));
    pool.innerHTML = matches.map(c => {
      const reason = picked.includes(c.id) ? 'Selected' : c.until >= league.round && c.until ? 'Cooling through R'+c.until :
        c.reserved && !league.hand?.ids.includes(c.id) ? 'Reserved' : '';
      return `<button data-copy="${esc(c.id)}" ${!canPlay || reason || picked.length===5?'disabled':''}>${esc(own(c)[1])} ${reason}</button>`;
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
    if (!picked.length) return;
    try {
      const result = await api('league', {action:'preview', ids:picked, round:league.round});
      if (revision !== current || !output.isConnected) return;
      output.textContent = result.label + ' · ' + result.score.slice(1).join(' / ');
      $('playHand').disabled = false;
    } catch (error) { if (revision === current) output.textContent = error.message; }
  }
  await update();
}
