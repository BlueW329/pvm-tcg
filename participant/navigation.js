'use strict';
const $=id=>document.getElementById(id);
const main=$('main'), modal=$('modal'), detail=$('detail');
const pilot=document.documentElement.dataset.pilot==='enabled';
const demo=document.documentElement.dataset.mode==='demo';
const discordEnabled=document.documentElement.dataset.discord==='enabled';
const narrow=matchMedia('(max-width: 720px)'), reduced=matchMedia('(prefers-reduced-motion: reduce)');

let token='', user, cards, preview, data, page=0, deck='Bronze', section='personal', group='players';
let lite=false, busy=false, notice, turning=false;
let binderFilter='all', binderQuery='', dropBadge=0, suppressHash=false, hiscoreTimer=0;
let mainDropView='mine', mainDropOffset=0, actionSeq=0, dismissedSeq=-1;

const icons={
  personal:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  team:'M16 21v-2a6 6 0 0 0-12 0v2 M10 3a4 4 0 1 0 .01 0 M17 4q6 3 0 7m1 3q4 1 4 7',
  packs:'M4 3h16v18H4z M4 6h16M4 18h16M12 8l3 4-3 4-3-4z',
  drops:'M12 3l4 7h5l-4 5 2 6-7-4-7 4 2-6-4-5h5z',
  scores:'M7 3h10v6a5 5 0 0 1-10 0zM7 5H3q0 7 5 7m9-7h4q0 7-5 7m-4 2v6m-5 1h10',
  left:'M15 5l-7 7 7 7', right:'M9 5l7 7-7 7', down:'M6 9l6 6 6-6',
  refresh:'M20 10a8 8 0 1 0 0 5M20 4v6h-6'
};
const icon=k=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[k]}"/></svg>`;
const esc=v=>String(v).replace(/[&<>"']/g,x=>'&#'+x.charCodeAt(0)+';');
const utc=v=>v.slice(0,16).replace('T',' ')+' UTC';
const num=n=>String(n).padStart(3,'0');
const auditTime=v=>esc(v.slice(0,19).replace('T',' '))+' UTC';
const decks=['Bronze','Steel','Mithril','Rune','Dragon','Prismatic'];
const standardTiers=['Dragon','Rune','Mithril','Steel','Bronze'];
const pages=()=>narrow.matches?9:18;
const motion=()=>!lite&&!reduced.matches;

function activeEvent(){
  return eventList.find(e=>e.id===selectedEvent);
}
function hasDropsTab(){
  const active=activeEvent();
  return !!(active&&active.id&&!active.banned);
}
function status(msg,isError=false){
  clearTimeout(notice);
  const el=$('status');
  el.textContent=msg;
  el.classList.toggle('error',!!isError);
  el.hidden=false;
  notice=setTimeout(()=>el.hidden=true,4200);
}
function show(html,wide=false){
  if(!modal.open&&busy&&dismissedSeq===actionSeq)return;
  detail.innerHTML=html;
  modal.classList.toggle('wide',!!wide||!!detail.querySelector('.review,.ledger,.events,.drops'));
  modal.setAttribute('aria-label',detail.querySelector('h2')?.textContent||'Details');
  if(!modal.open)modal.showModal();
  modal.scrollTop=0;
}
function activeStatusNode(){
  const root=modal.open?detail:main;
  return root.querySelector('#reviewStatus');
}
async function api(path,body,blob=false){
  if(demo)return preview.command(path,body);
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
// A refresh can publish the new event before it finishes loading inventory.
// Controls rendered in that gap must not offer clicks that run() would ignore.
function packControlsBusy(loading){
  for(const button of main.querySelectorAll('#claimPilot,#spawnPacks,[data-open]')){
    button.disabled=loading;
  }
}
async function run(action){
  if(busy)return;
  busy=true;
  actionSeq++;
  eventControlsBusy(true);
  packControlsBusy(true);
  const controls=['profile','reviewTeam','exit','refresh'].map($).filter(Boolean);
  for(const control of controls)control.disabled=true;
  try{await action()}catch(error){
    const msgNode=activeStatusNode();
    if(msgNode){msgNode.textContent=error.message;msgNode.scrollIntoView({block:'nearest'})}
    else status(error.message,true);
  }finally{
    busy=false;
    eventControlsBusy(false);
    packControlsBusy(false);
    for(const id of ['profile','reviewTeam','exit','refresh']){
      const el=$(id);
      if(el)el.disabled=false;
    }
  }
}
function discordStart(){
  run(async()=>{
    const result=await api(('discord/start'+($('rememberDiscord').checked?'?remember=true':'')),null);
    location.assign(result.url);
  });
}
function login(){
  releaseDropImages($('dropsWorkspace'));
  clearInterval(hiscoreTimer);hiscoreTimer=0;
  eventOnly=false;selectedEvent='';eventList=[];$('eventBar').hidden=true;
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
    if(!name)return status('Enter your verified RuneScape name first.',true);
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
function viewRegistry(){
  return {
    personal:['My binder',binder],
    team:['Team binder',binder],
    packs:['Packs',packs],
    drops:['Drops',dropsMain],
    scores:['Hiscores',scores]
  };
}
function heading(right=''){
  const views=viewRegistry();
  return `<div class="heading"><h1>${views[section][0]}</h1>${right}<button id="refresh" ${busy?'disabled ':''}title="Refresh" aria-label="Refresh">${icon('refresh')}</button></div>`;
}
function drawNav(){
  const views=viewRegistry();
  const visibleViews=Object.entries(views).filter(([k])=>k!=='drops'||hasDropsTab());
  $('nav').innerHTML=visibleViews.map(([k,[title]])=>{
    const badge=k==='packs'&&data?.packs?.length?data.packs.length:k==='drops'&&dropBadge?dropBadge:0;
    return `<button data-nav="${k}" aria-current="${section===k?'page':'false'}">${icon(k)}${title}${badge?'<b>'+badge+'</b>':''}</button>`;
  }).join('');
}
async function draw(){
  releaseDropImages($('dropsWorkspace'));
  drawNav();
  await viewRegistry()[section][1]();
}
// Do not call run() inside dropsMain(): refresh() already holds the busy lock,
// so re-entering run() would silently skip loading and leave the placeholder stuck.
async function dropsMain(){
  if(demo)return practiceDrops();
  if(!hasDropsTab()){go('personal');return}
  main.innerHTML=heading()+`<div id="dropsWorkspace" class="panel workspacePanel"><p>Loading event drops…</p></div>`;
  const host=$('dropsWorkspace');
  const event=selectedEvent;
  try{
    await dropPanel(mainDropView,mainDropOffset,'',host);
  }catch(error){
    // A previous visit must not replace a newer workspace with a retry message.
    if(host && host===$('dropsWorkspace') && event===selectedEvent){
      host.innerHTML=`<p id="reviewStatus" role="status">${esc(error.message)}</p><button id="retryDrops" class="gold">Retry</button>`;
      $('retryDrops').onclick=()=>run(()=>dropsMain());
    }
  }
}
async function refresh(existingUser=null,options={}){
  const {redraw=true}=options;
  user=demo?{character:'Noir',username:'Noir',playerId:'Noir'}:existingUser||await api('me');
  const name=user.character||user.username;
  $('profile').hidden=false;
  $('profile').innerHTML=`<b>${esc(name[0])}</b><span>${esc(name)}</span>${icon('down')}`;
  if(!user.character)return link();
  const firstLoad=!data;
  if(demo){
    data=preview.snapshot();
    eventList=[data.scores.event];
    selectedEvent=eventList[0].id;
    if(firstLoad&&Object.hasOwn(viewRegistry(),location.hash.slice(1)))section=location.hash.slice(1);
    dropBadge=data.approved?0:1;
    practiceBar();
  }else{
    await loadEvents();
    const hiscorePath=section==='scores'?'hiscores':'hiscores?background=true';
    const [packsList,personal,team,scoresData,claimSummary]=await Promise.all([
      api('packs'),
      api('binder'),
      api('team/binder'),
      api(hiscorePath),
      hasDropsTab()?api('claims?view=mine').catch(()=>null):Promise.resolve(null)
    ]);
    dropBadge=claimSummary?(claimSummary.waiting||0)+(claimSummary.items||[]).filter(i=>i.status==='requested').length:0;
    if(firstLoad){
      const views=viewRegistry();
      const hashKey=location.hash.slice(1);
      const ids=new Set(personal.copies.map(copy=>copy.designId));
      const first=cards.find(c=>ids.has(c.id));
      if(first){deck=first.deck;page=Math.floor((first.slot-1)/pages())}
      else if(packsList.length)section='packs';
      if(views[hashKey]&&(hashKey!=='drops'||hasDropsTab()))section=hashKey;
    }
    if(section==='drops'&&!hasDropsTab())section='personal';
    const claimed=pilot&&selectedEvent?(await api('pilot/packs')).claimed:false;
    data={
      packs:packsList,
      personal:personal.copies,
      team:team.copies,
      personalMeta:{variations:personal.variations||{}},
      teamMeta:{
        variations:team.variations||{},
        hiddenCount:team.hiddenCount||0,
        actualStandardDesigns:team.actualStandardDesigns,
        actualJokerDesigns:team.actualJokerDesigns,
        sealedJokers:team.sealedJokers||0,
        jokersReleased:team.jokersReleased
      },
      scores:scoresData,
      claimed
    };
  }
  data.personal=indexCopies(data.personal);
  data.team=indexCopies(data.team);
  if(redraw)await draw();
  else drawNav();
}
function go(key,pushHistory=true){
  const views=viewRegistry();
  if(!views[key]||(key==='drops'&&!hasDropsTab()))key='personal';
  section=key;
  binderFilter='all';
  binderQuery='';
  if(key==='drops'){
    mainDropView='mine';
    mainDropOffset=0;
  }else if(key==='team'){
    const owned=data.team;
    const firstStd=cards.find(c=>c.number<=260&&owned?.has(c.id));
    const onlyJoker=!firstStd&&(cards.find(c=>c.number>260&&owned?.has(c.id))||(owned?.has(SEALED_JOKER_ID)?{slot:1}:null));
    if(onlyJoker){
      deck='Prismatic';
      page=Math.floor((onlyJoker.slot-1)/pages());
    }else{
      deck='All';
      if(firstStd){
        const hasOnPage=cards.some(c=>c.number<=260&&Math.floor((c.slot-1)/pages())===page&&owned.has(c.id));
        if(!hasOnPage)page=Math.floor((firstStd.slot-1)/pages());
      }else page=0;
    }
  }else if(key==='personal'&&data.personal?.size){
    const owned=personalCopies();
    if(deck==='All'){
      const firstStd=cards.find(c=>c.number<=260&&owned.has(c.id));
      if(firstStd&&!cards.some(c=>c.number<=260&&Math.floor((c.slot-1)/pages())===page&&owned.has(c.id))){
        page=Math.floor((firstStd.slot-1)/pages());
      }
    }else{
      const first=cards.find(c=>owned.has(c.id)&&c.deck===deck)||cards.find(c=>owned.has(c.id));
      if(first&&!cards.some(c=>c.deck===deck&&Math.floor((c.slot-1)/pages())===page&&owned.has(c.id))){
        deck=first.deck;page=Math.floor((first.slot-1)/pages());
      }
    }
  }
  if(pushHistory&&!suppressHash&&location.hash!=='#'+key){
    history.pushState({section:key},'','#'+key);
  }
  draw();
  syncHiscorePresence();
}
