'use strict';
// A parody dialog only. No forms, payment SDKs, network requests or rewards.
const emporium=(()=>{
  const offers=[
    ['Starter Scam','1 key for 99 bonds.','SALE','99 bonds'],
    ['Best Value™','10 keys for the price of 20.','200% MORE','20 keys'],
    ['Premier Disappointment','Unlimited access to fuck all.','VIP ONLY','∞ bonds'],
    ['Bad Luck Mitigation','Removes the money, not the bad luck.','HOT DEAL','All your luck'],
    ['Ultimate Whale Bundle','Includes a complimentary financial intervention.','MYTHIC','Your house']
  ];
  const insults=[
    "Your wallet isn't a combat style, you absolute weapon.",
    'Fuck off and kill a boss.',
    "Congratulations, you've unlocked the premium privilege of getting fuck all.",
    "We don't accept financial stupidity as payment."
  ];
  const merchants=['Visa','Mastercard','PayPal','Apple Pay','Google Pay'];
  const victory='Management has caved. Take your fucking key.';
  const celebrations=new Set();
  const storageKey=id=>'pvm-goblin-party:'+id;
  function released(event){
    if(!event)return false;
    if(event.jokersReleased||celebrations.has(event.id))return true;
    try{return localStorage.getItem(storageKey(event.id))==='1'}catch{return false}
  }
  // An invitation only affects the joke in this browser. Never use it to
  // authorise an action, reveal a card or claim anything from the server.
  function celebrate(event){
    celebrations.add(event.id);
    for(const button of document.querySelectorAll('[data-party-id]')){
      if(button.dataset.partyId===event.id)button.querySelector('span').textContent='Union victory';
    }
    try{localStorage.setItem(storageKey(event.id),'1')}catch{}
  }
  function followInvitation(){
    if(!location.hash.startsWith('#goblin-party='))return;
    const event=eventList.find(e=>e.dual&&location.hash==='#goblin-party='+encodeURIComponent(e.id));
    if(!event)return;
    history.replaceState(history.state,'',location.pathname+location.search);
    celebrate(event);
    const shop=$('emporium');
    if(shop){
      shop.addEventListener('close',()=>open(event),{once:true});
      shop.close();
    }else open(event);
  }
  function launch(event=activeEvent()){
    return `<button type="button" class="geLaunch" data-emporium data-party-id="${esc(event?.id||'')}">
      ✦ Goblin's Treasure Emporium™ <span>${released(event)?'Union victory':'Parody shop'}</span></button>`;
  }
  let previous=-1;
  function heckle(){
    const i=previous<0?Math.floor(Math.random()*insults.length):
      (previous+1+Math.floor(Math.random()*(insults.length-1)))%insults.length;
    previous=i;
    return insults[i];
  }
  function open(event=activeEvent(),preview=false){
    if($('emporium'))return;
    const dlg=document.createElement('dialog');
    dlg.id='emporium';
    dlg.setAttribute('aria-label',"Goblin's Treasure Emporium™");
    const q=s=>dlg.querySelector(s);
    const won=preview||released(event);
    let timer,impact;
    const buy=(text,action)=>`<button type="button" data-gag="${esc(action)}">${esc(text)}</button>`;
    dlg.innerHTML=`
      <button type="button" class="geClose" aria-label="Close shop" autofocus>×</button>
      <svg class="geDefs" aria-hidden="true">${goblinArt.defs}</svg>
      <div class="geStore${won?' geUnion':''}">
        <div class="geHero">
          <div class="geTitle">
            <div class="geEyebrow">✦ &nbsp; ${won?'Local 777 • On strike no more':'Absolutely fake • Est. Third Age'} &nbsp; ✦</div>
            <h2>Goblin's Treasure<br><strong>Emporium<sup>™</sup></strong></h2>
            <div class="geRating"><span aria-hidden="true">★★★★★★★</span> 7/5 stars <small>• Customer satisfaction</small></div>
          </div>
          ${goblinArt.merchant(won)}
        </div>
        ${won?`<div class="geStrip">✦ Union victory! ✦</div>
          <div class="geParty">
            <div class="geConfetti" aria-hidden="true">${Array.from({length:28},(_,i)=>
            `<i style="left:${(i*37)%100}%;top:${(i*23)%100}%;rotate:${i*71}deg;animation-delay:-${i%7*.45}s"></i>`).join('')}</div>
          ${goblinArt.icon(0)}
            <h3>“${victory}”</h3>
            <p>One free imaginary key. Courtesy of the Goblin Workers’ Union.</p>
            ${buy('Take my free key','Union dividend')}
          </div>`:`
          <div class="geStrip"><b>⚡ Flash sale</b><span>Ends in <time>00:09</time></span><i>Until it starts again.</i></div>
          <div class="geShelf">${offers.map(([title,desc,tag,price],i)=>`
            <div class="geProduct">
              <strong class="geTag">${tag}</strong>
              <div class="gePrize">${goblinArt.icon(i)}</div>
              <h3>${title}</h3><p>${desc}</p>
              ${buy('Buy · '+price,title)}
            </div>`).join('')}</div>
          <div class="geMethods"><b>Fake checkout</b>${merchants.map(m=>buy(m,m)).join('')}</div>`}
        <div class="geFine">No refunds. No purchases. No fucking keys.</div>
        ${event?.dual&&user?.eventOrganizer&&!preview?`<details class="geAdmin"><summary>Organiser · Joker release party</summary>
          <p>${esc(event.name)} · Share this link when you release the Jokers. It switches the shop on each browser that opens it. It cannot release cards.</p>
          <button type="button" class="geInvite">${won?'Show union party link':'Start cosmetic party and show link'}</button><code></code>
        </details>`:''}
        ${demo?`<button class="gePreview" type="button">${won?'Back to shop':'Preview union victory'}</button>`:''}
      </div>
      <div class="geStage" hidden>
        <div class="geTheatre">
          <div class="geEyebrow"></div>
          <div class="geCounter">${goblinArt.merchant(won)}<span aria-hidden="true">${won?'✦':'SLAM!'}</span></div>
          <div class="geMeter"></div>
          <h3 role="status"></h3>
          <button type="button" class="geAgain">Back to shop</button>
        </div>
      </div>`;
    document.body.append(dlg);
    const store=q('.geStore'),stage=q('.geStage'),again=q('.geAgain');
    const close=()=>dlg.close();
    q('.geClose').onclick=close;
    dlg.addEventListener('close',()=>{
      clearInterval(timer);
      clearTimeout(impact);
      dlg.remove();
    },{once:true});
    dlg.onclick=e=>{
      if(e.target===dlg)close();
    };
    if(q('.gePreview'))q('.gePreview').onclick=()=>{
      dlg.addEventListener('close',()=>open(event,!won),{once:true});
      close();
    };
    if(q('.geInvite'))q('.geInvite').onclick=()=>{
      if(!won){
        celebrate(event);
        dlg.addEventListener('close',()=>{
          open(event);
          const shop=$('emporium');
          shop.querySelector('.geAdmin').open=true;
          shop.querySelector('.geInvite').click();
          shop.querySelector('code').scrollIntoView({block:'nearest'});
        },{once:true});
        close();
        return;
      }
      q('.geAdmin code').textContent=location.origin+location.pathname+'#goblin-party='+encodeURIComponent(event.id);
    };
    if(!won){
      const start=Date.now();
      timer=setInterval(()=>{
        q('time').textContent='00:0'+(9-Math.floor((Date.now()-start)/1000)%10);
      },1000);
    }
    function gag(button){
      if(!stage.hidden)return;
      const scroll=dlg.scrollTop;
      store.hidden=true;
      stage.hidden=false;
      dlg.scrollTop=0;
      stage.classList.toggle('geFree',won);
      const animated=motion();
      stage.classList.toggle('geWindup',animated);
      q('.geTheatre .geEyebrow').textContent=won?'✦ Union dividend ✦':'Fake checkout · '+button.dataset.gag;
      const output=q('.geTheatre h3');
      output.textContent=won?'Negotiating with management…':'Assessing your life choices…';
      const line=won?victory:heckle();
      function slam(){
        stage.classList.add('geImpact');
        output.textContent='“'+line+'”';
      }
      if(animated)impact=setTimeout(slam,1250);
      else slam();
      again.onclick=()=>{
        clearTimeout(impact);
        stage.hidden=true;
        stage.classList.remove('geImpact','geWindup');
        store.hidden=false;
        dlg.scrollTop=scroll;
        button.focus({preventScroll:true});
      };
      again.focus({preventScroll:true});
    }
    for(const button of dlg.querySelectorAll('[data-gag]'))button.onclick=()=>gag(button);
    dlg.showModal();
  }
  return {open,launch,followInvitation};
})();
