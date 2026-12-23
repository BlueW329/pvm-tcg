'use strict';
modal.addEventListener('close',()=>{modal.classList.remove('wide');detail.replaceChildren()});
$('close').onclick=()=>{dismissedSeq=actionSeq;modal.close()};
$('lite').onclick=()=>{
  lite=!lite;
  document.body.classList.toggle('lite',lite);
  $('lite').setAttribute('aria-pressed',String(lite));
};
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
    modal.close();page=0;deck='Bronze';section='personal';binderFilter='all';binderQuery='';
    if(!demo&&location.hash)history.replaceState(null,'',location.pathname+location.search);
    if(demo){preview.reset();await refresh()}else{await api('logout',null);token='';user=null;data=null;login()}
  });
};
$('nav').onclick=e=>{const key=e.target.closest('button')?.dataset.nav;if(key)go(key)};
main.addEventListener('click',e=>{
  const b=e.target.closest('button');
  if(!b)return;
  if(b.id==='refresh')run(refresh);
  if(b.hasAttribute('data-back'))go('personal');
  if(b.dataset.group){group=b.dataset.group;scores()}
});
document.addEventListener('keydown',e=>{
  if($('emporium')||modal.open||!$('book')||e.target.matches('input,select,textarea')||e.altKey||e.ctrlKey)return;
  const dir={ArrowLeft:-1,ArrowRight:1}[e.key];
  if(dir)main.querySelector('[data-turn="'+dir+'"]').click();
});
window.addEventListener('popstate',()=>{
  if(!user?.character||!data)return;
  dismissedSeq=actionSeq;
  $('emporium')?.close();
  if(modal.open)modal.close();
  const views=viewRegistry();
  const key=location.hash.slice(1)||'personal';
  const next=views[key]&&(key!=='drops'||hasDropsTab())?key:'personal';
  suppressHash=true;
  go(next,false);
  suppressHash=false;
});
narrow.onchange=()=>{if($('book')){page=narrow.matches?page*2:Math.floor(page/2);binder()}};
$('mode').textContent=demo?'Practice event · Saved in this browser':pilot?'Private pilot · Test cards only':'PvM TCG · Local server';
async function loadCatalogue(){
  const r=await fetch('/data/base-set.json',{cache:'no-store'});
  if(!r.ok)throw Error('Catalogue unavailable');
  const setJson=await r.json();
  finishCatalogue=setJson.finishes||null;
  cards=catalogue(setJson);
}
run(async()=>{
  await loadCatalogue();
  if(demo){preview=practiceEvent(cards,await sample(cards));await refresh();return}
  const outcome=new URLSearchParams(location.search).get('discord');
  if(discordEnabled&&outcome){
    history.replaceState(null,'',location.pathname+location.hash);
    if(outcome==='finish'){
      try{
        token=(await api('discord/finish',null)).token||'';
        await refresh();return;
      }catch{token=''}
    }
    status(outcome==='invite'?'Private pilot. Ask the organiser to invite your Discord account.':'Discord sign-in failed or expired. Try again.',true);
  }else if(discordEnabled){
    const res=await fetch('/api/v1/me',{headers:{'X-PvM-Login':'discord'},cache:'no-store'});
    if(res.ok){await refresh(await res.json());return}
  }
  login();
});
