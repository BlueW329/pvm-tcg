import { sample } from './model.js';
import { $, api, esc, go, hasDropsTab, isDemo, isDiscordEnabled, isPilot, loadCatalogue, login, refresh, run, show, state, status, viewRegistry } from './navigation.js';
import { binder } from './binder.js';
import { inspectorPanel } from './inspect.js';
import { scores } from './hiscores.js';
import { competitionPanel, reviewAwards, trackerPanel } from './admin.js';
import { recoveryPanel } from './events.js';
import { handleDropPaste, releaseDropImages } from './claims.js';
import { practiceEvent } from './preview.js';

const main=$('main'), modal=$('modal'), detail=$('detail');
const narrow=matchMedia('(max-width: 720px)');

modal.addEventListener('close',()=>{
  modal.classList.remove('wide');
  releaseDropImages(detail);
  detail.replaceChildren();
});
document.addEventListener('paste',handleDropPaste);
$('close').onclick=()=>{state.dismissedSeq=state.actionSeq;modal.close()};
$('lite').onclick=()=>{
  state.lite=!state.lite;
  document.body.classList.toggle('lite',state.lite);
  $('lite').setAttribute('aria-pressed',String(state.lite));
};
$('profile').onclick=()=>{
  const demo=isDemo(),discordEnabled=isDiscordEnabled(),user=state.user;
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
  if($('reviewTeam'))$('reviewTeam').onclick=()=>reviewAwards();
  $('exit').onclick=()=>run(async()=>{
    modal.close();state.page=0;state.deck='Bronze';state.section='personal';state.binderFilter='all';state.binderQuery='';
    if(!demo&&location.hash)history.replaceState(null,'',location.pathname+location.search);
    if(demo){state.preview.reset();await refresh()}else{await api('logout',null);state.token='';state.user=null;state.data=null;login()}
  });
};
$('nav').onclick=e=>{const key=e.target.closest('button')?.dataset.nav;if(key)go(key)};
main.addEventListener('click',e=>{
  const b=e.target.closest('button');
  if(!b)return;
  if(b.id==='refresh')run(refresh);
  if(b.hasAttribute('data-back'))go('personal');
  if(b.dataset.group){state.group=b.dataset.group;scores()}
});
document.addEventListener('keydown',e=>{
  if($('emporium')||modal.open||!$('book')||e.target.matches('input,select,textarea')||e.altKey||e.ctrlKey)return;
  const dir={ArrowLeft:-1,ArrowRight:1}[e.key];
  if(dir)main.querySelector('[data-turn="'+dir+'"]').click();
});
window.addEventListener('popstate',()=>{
  if(!state.user?.character||!state.data)return;
  state.dismissedSeq=state.actionSeq;
  $('emporium')?.close();
  if(modal.open)modal.close();
  const views=viewRegistry();
  const key=location.hash.slice(1)||'personal';
  const next=views[key]&&(key!=='drops'||hasDropsTab())?key:'personal';
  state.suppressHash=true;
  go(next,false);
  state.suppressHash=false;
});
narrow.onchange=()=>{if($('book')){state.page=narrow.matches?state.page*2:Math.floor(state.page/2);binder()}};
$('mode').textContent=isDemo()?'Practice event · Saved in this browser':isPilot()?'Private pilot · Test cards only':'PvM TCG · Local server';
run(async()=>{
  await loadCatalogue();
  if(isDemo()){state.preview=practiceEvent(state.cards,await sample(state.cards));await refresh();return}
  const discordEnabled=isDiscordEnabled();
  const outcome=new URLSearchParams(location.search).get('discord');
  if(discordEnabled&&outcome){
    history.replaceState(null,'',location.pathname+location.hash);
    if(outcome==='finish'){
      try{
        state.token=(await api('discord/finish',null)).token||'';
        await refresh();return;
      }catch{state.token=''}
    }
    status(outcome==='invite'?'Private pilot. Ask the organiser to invite your Discord account.':'Discord sign-in failed or expired. Try again.',true);
  }else if(discordEnabled){
    const res=await fetch('/api/v1/me',{headers:{'X-PvM-Login':'discord'},cache:'no-store'});
    if(res.ok){await refresh(await res.json());return}
  }
  login();
});
