import { $, api, decks, esc, refresh, run, show, state } from './navigation.js';
import { inspect } from './inspect.js';
import { binderValue, leaguePanel } from './league.js';

// Group copies for discovery, but always show and submit the selected physical UIDs.
export function forgeChoices(league, designs, recipe, tier, selected) {
  const available = league.cards.filter(c => c.forgeable && designs.get(c.design).deck === tier);
  const counts = new Map();
  for (const c of available) counts.set(c.design, (counts.get(c.design) || 0) + 1);
  const need = league.recipes[recipe];
  return available.filter(c => recipe === 'random' ||
    (counts.get(c.design) >= need && (!selected.length || selected[0].design === c.design)))
    .sort((a,b) => counts.get(b.design) - counts.get(a.design) || a.design.localeCompare(b.design));
}

export function forgePanel(league, event, designs, name, inventory='personal') {
  const team=inventory==='team';
  const scope=team?'team':league.dual?'personal':'my';
  const tiers = decks.slice(0,4);
  const eligible = league.cards.filter(c => c.forgeable);
  const count = tier => eligible.filter(c => designs.get(c.design).deck === tier).length;
  const initial = tiers.find(tier => forgeChoices(league, designs, 'targeted', tier, []).length)
    || tiers.find(tier => count(tier) >= league.recipes.random) || tiers.find(count) || tiers[0];
  const label = c => name(c.design) + ' · ' + c.id.slice(-8);
  show(`<section class="review league forge">
    <small>${esc(league.team||'Personal')} · ROUND ${league.round}</small>
    <h2>Reforge ${scope} cards</h2>
    <p>Spend natural ${team?"team":"personal"} copies for one card of the next material.
      ${league.dual&&!team?'Only your personal binder changes.':'The result can be traded.'} No second upgrade. You can spend the last copy of a design.</p>
    <label>Recipe<select id="forgeRecipe">
      <option value="targeted">${league.recipes.targeted} identical → same rank and suit</option>
      <option value="random">${league.recipes.random} of one material → random rank and suit</option>
    </select></label>
    <label>Material<select id="forgeTier">${tiers.map((t,i) =>
      `<option value="${t}">${t} → ${decks[i+1]} · ${count(t)} available</option>`).join('')}</select></label>
    <p>Reserved, exhausted and cooling cards are excluded. Targeted mode shows complete sets only.</p>
    <input id="forgeSearch" aria-label="Filter ingredients" placeholder="Search by rank, number or copy ID">
    <div id="ingredients"></div>
    <h3 id="forgeCount"></h3><div id="forgeSelected"></div>
    <p role="status" id="forgePreview"></p>
    <p role="alert" id="reviewStatus"></p>
    <button id="leaveForge">Back to league</button>
    <button class="gold" disabled id="commitForge">Reforge</button>
  </section>`);
  if (!$('forgeTier')) return;
  $('forgeTier').value = initial;
  const recipe = $('forgeRecipe');
  recipe.value = forgeChoices(league, designs, 'targeted', initial, []).length ? 'targeted' : 'random';
  let selected = [];
  const submit = $('commitForge');
  const search = $('forgeSearch');
  const source = $('forgeTier');
  const result = () => {
    const next = decks[tiers.indexOf(source.value)+1];
    if (recipe.value === 'random' || !selected.length) return 'Random ' + next + ' card';
    const first = designs.get(selected[0].design);
    return name(state.cards.find(c => c.deck === next && c.rank === first.rank && c.suit === first.suit).id);
  };
  function render() {
    const need = league.recipes[recipe.value];
    const query = search.value.toLowerCase();
    const pool = forgeChoices(league, designs, recipe.value, source.value, selected)
      .filter(c => !selected.includes(c) && (label(c)+' '+c.id).toLowerCase().includes(query));
    $('ingredients').innerHTML = pool.map((c,i) =>
      `<button data-add="${i}" ${selected.length >= need ? 'disabled' : ''}>+ ${esc(label(c))}</button>`
    ).join('') || '<p>No more matching copies.</p>';
    $('ingredients').onclick = e => {
      const index = e.target.dataset.add;
      if (index !== undefined && selected.length < need) { selected.push(pool[index]); render(); }
    };
    $('forgeCount').textContent = 'Selected ' + selected.length + ' / ' + need;
    $('forgeSelected').innerHTML = selected.map((c,i) =>
      `<button data-remove="${i}">× ${esc(label(c))}</button>`).join('');
    $('forgeSelected').onclick = e => {
      const index = e.target.dataset.remove;
      if (index !== undefined) { selected.splice(Number(index), 1); render(); }
    };
    $('forgePreview').textContent = !selected.length && recipe.value === 'targeted'
      ? 'Choose a set to preview the upgrade.' : 'You will receive one ' + result() + '.';
    submit.disabled = selected.length !== need;
    if (team && league.scored && !submit.disabled) {
      const remaining=league.cards.filter(c=>!selected.includes(c)).map(c=>c.design);
      const lost=new Set(selected.map(c=>c.design).filter(d=>!remaining.includes(d)));
      const tier=tiers.indexOf(source.value)+1;
      const outputs=state.cards.filter(c=>c.deck===decks[tier] && (recipe.value==='random'||name(c.id)===result()));
      const after=outputs.map(c=>binderValue(league,designs,[...remaining,c.id]));
      const before=binderValue(league,designs,league.cards.map(c=>c.design));
      $('forgePreview').textContent += ` Binder · ${before} → ${Math.min(...after)}–${Math.max(...after)} pts. ${lost.size} last copies spent.`;
    }
  }
  search.oninput = render;
  recipe.onchange = source.onchange = () => { selected = []; search.value = ''; render(); };
  $('leaveForge').onclick = () => run(() => leaguePanel(null, !!league.spoilers));
  submit.onclick = () => run(async () => {
    if (event !== state.selectedEvent) throw Error('Competition changed. Reopen the league.');
    const lines = selected.map(label).join('\n');
    const allowLast = team && league.scored && selected.some(c=>
      !league.cards.some(other=>other.design===c.design && !selected.includes(other)));
    const warning = allowLast ? 'Spend the LAST team copy of a design? '+$('forgePreview').textContent+'\n' : '';
    if (!confirm(`${warning}Permanently consume these ${selected.length} ${scope} copies?\n\n${lines}\n\nReceive one ${result()}. This cannot be undone.`)) return;
    submit.disabled = true;
    const next = await api('league', {action:'reforge', inventory, recipe:recipe.value,
      round:league.round, allowLast:!!allowLast, spoilers:!!league.spoilers, ids:selected.map(c => c.id)});
    const receipt = next.receipt;
    let synced = true;
    try { await refresh(); } catch { synced = false; }
    if (!$('modal').open || state.selectedEvent !== event) return;
    show(`<section class="review league forge"><small>⚒ REFORGED</small>
      <h2>${esc(name(receipt.design))}</h2>
      <p>${esc(designs.get(receipt.design).name)} · Copy ${esc(receipt.id.slice(-8))}</p>
      <p>${synced ? team?'Added to the team binder.':'Added to your binder.' : 'Reforging succeeded. Refresh your binder to see the new card.'}
        This copy has reached its final tier.</p>
      <button id="afterForge">Back to league</button>
      ${synced ? '<button class="gold" id="inspectForge">Inspect card</button>' : ''}</section>`);
    $('afterForge').onclick = () => run(() => leaguePanel(next, !!league.spoilers));
    if ($('inspectForge')) $('inspectForge').onclick = () =>
      inspect(designs.get(receipt.design), team?state.data.team:state.data.personal, false, receipt.id);
  });
  render();
}
