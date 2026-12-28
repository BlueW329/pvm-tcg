import { $, api, esc, refresh, run, show, state, utc } from './navigation.js';
import { dropAdmin } from './drop-admin.js';

// A dialog can sit over a full-page submission. Each owns its own controls
// and preview URLs, so closing the dialog cannot break the form behind it.
const dropImages=new WeakMap();
export function releaseDropImages(root){
  const urls=dropImages.get(root);
  if(!urls)return;
  for(const url of urls)URL.revokeObjectURL(url);
  dropImages.delete(root);
}

export function dropView(root){
  const detail=$('detail');
  const event=state.selectedEvent;
  const started=state.actionSeq;
  // Capture the actual element before awaiting the server. Returning to Drops
  // creates another element with the same ID. Never redirect a late page result
  // into that replacement or into the shared dialog.
  function current(){
    if(event!==state.selectedEvent)return false;
    if(root===detail)return state.dismissedSeq!==started;
    return root.isConnected && root===$('dropsWorkspace');
  }
  function screenshotURL(file){
    const url=URL.createObjectURL(file);
    if(!dropImages.has(root))dropImages.set(root,new Set());
    dropImages.get(root).add(url);
    return url;
  }
  function dropScreen(title,html,message=''){
    releaseDropImages(root);
    const content=`<section class="review events drops"><h2>${esc(title)}</h2>
      <p id="reviewStatus" role="status">${esc(message)}</p>${html}</section>`;
    if(root===detail)show(content,true);
    else{
      root.innerHTML=content;
      root.scrollTop=0;
    }
  }
  const dropNode=sel=>root.querySelector(sel);
  function dropClick(id,fn){
    const el=dropNode('#'+id);
    if(el)el.onclick=()=>run(fn);
  }
  function pager(offset,more,step,render){
    const node=dropNode('#dropPager');
    if(!node)return;
    node.innerHTML=(offset?'<button id="prevDrop">Previous</button>':'')+(more?'<button id="nextDrop">Next</button>':'');
    dropClick('prevDrop',()=>render(offset-step));
    dropClick('nextDrop',()=>render(offset+step));
  }
  return {current,dropScreen,dropNode,dropClick,pager,screenshotURL};
}
const claimStatus=r=>r.revoked?'Revoked':({pending:'Pending review',requested:'More evidence needed',
  approved:'Approved · 1 pack',escalated:'Admin review',rejected:'Rejected'})[r.status];
export async function dropPanel(view='mine',offset=0,message='',root=$('detail')){
  const {current,dropScreen,dropClick,pager}=dropView(root);
  if(root!==$('detail')){
    state.mainDropView=view;
    state.mainDropOffset=offset;
  }
  const d=await api('claims?view='+view+'&offset='+offset);
  if(!current())return;
  state.dropBadge=(d.waiting||0)+(view==='mine'?(d.items||[]).filter(i=>i.status==='requested').length:0);
  const navDrop=document.querySelector('[data-nav="drops"]');
  if(navDrop){
    const old=navDrop.querySelector('b');
    if(state.dropBadge){
      if(old)old.textContent=state.dropBadge;
      else navDrop.insertAdjacentHTML('beforeend','<b>'+state.dropBadge+'</b>');
    }else old?.remove();
  }
  const tabs={mine:'My submissions',...(d.reviewer?{queue:'Review queue ('+d.waiting+')',history:'All submissions'}:{})};
  // Mirror the server's 12-hour grace period for new submissions. Requested
  // follow-ups start from the existing claim and have no such cutoff.
  const live=d.now>=d.event.start&&Date.parse(d.now)<Date.parse(d.event.end)+43200000;
  dropScreen('Drops · '+d.event.name,`
    <div class="dropActions">${Object.entries(tabs).map(([v,label])=>`<button data-claims="${v}" aria-pressed="${v===view}">${label}</button>`).join('')}
    ${d.admin?'<button id="verifiers">Manage verifiers</button>':''}</div>
    ${view==='mine'?d.registered&&live?'<button id="submitDrop" class="gold">Submit drop</button>':
      '<p>'+(!d.registered?'Register for this event to submit drops.':d.now<d.event.start?'Submission opens at '+utc(d.event.start):'New submissions have closed.')+'</p>':''}
    ${d.items.map(r=>`<button class="dropRow" data-claim="${r.id}"><div class="dropRowTop"><strong>${esc(r.item)}${r.quantity>1?' × '+r.quantity:''}</strong>
      <span class="statusPill status-${esc(r.revoked?'revoked':r.status)}">${claimStatus(r)}</span></div><small>${esc(r.player)} · ${esc(r.boss)} · ${utc(r.occurredAt)}</small>
      ${r.duplicate?'<b class="alert">Identical screenshot in another submission</b>':''}</button>`).join('')||'<p>No submissions here yet.</p>'}
    <div id="dropPager"></div><button id="reloadDrops">Refresh</button>`,message);
  const back=()=>dropPanel(view,offset,'',root);
  root.querySelectorAll('[data-claims]').forEach(b=>b.onclick=()=>run(()=>dropPanel(b.dataset.claims,0,'',root)));
  root.querySelectorAll('[data-claim]').forEach(b=>b.onclick=()=>run(()=>readDrop(b.dataset.claim,d,back,view,root)));
  dropClick('verifiers',()=>dropAdmin(0,'',root));
  dropClick('submitDrop',()=>dropForm(d,null,root));
  dropClick('reloadDrops',back);
  pager(offset,d.more,20,n=>dropPanel(view,n,'',root));
}

function dropForm(d,row=null,root=$('detail')){
  const {current,dropScreen,dropClick,dropNode,screenshotURL}=dropView(root);
  const files=[];
  // Generate the ID once per form so retrying after a lost response cannot
  // create another claim. Follow-ups keep the original ID and revision.
  const id=row?.id||crypto.randomUUID().replaceAll('-','');
  const clampUtc=()=>{
    const nowMs=Date.now();
    const minMs=Date.parse(d.event.start);
    const maxMs=Date.parse(d.event.end)-1000;
    return new Date(Math.max(minMs,Math.min(maxMs,nowMs))).toISOString().slice(0,19);
  };
  const end=Math.min(Date.parse(d.event.end)-1000,Date.parse(d.now));
  const when=new Date(end).toISOString().slice(0,19);
  const bossEntries=Object.entries(d.bosses);
  dropScreen(row?'Add evidence':'Submit drop',`
    <button id="dropBack">Back to submissions</button>
    <p>${esc(state.user.character)} · ${esc(d.event.name)} · One pack per approved drop, regardless of stack size.</p>
    <form id="dropForm">${row?'<p>'+esc(row.item)+' · '+utc(row.occurredAt)+'</p>':`
    <label>Boss
      <input type="search" id="bossSearch" class="bossQuickSearch" placeholder="Type to filter bosses (e.g. Zuk, Raksha, Amascut)…" autocomplete="off">
      <select required name="encounter"><option value="">Select encounter</option>
      ${bossEntries.map(([bid,b])=>`<option value="${esc(bid)}">${esc(b)}</option>`).join('')}</select></label>
    <label>Drop name<input name="item" maxlength="120" required placeholder="e.g. Fractured Staff of Armadyl piece"></label>
    <label>Quantity<input name="quantity" type="number" min="1" max="1000000000" value="1" required></label>
    <label><span class="utcLabelRow"><span>Drop time (UTC / RS Game Time)</span><span class="utcHelper">RS Clock: <b id="rsClock">${utc(d.now)}</b> <button type="button" id="setUtcNow" class="miniBtn">Just now</button></span></span>
      <input type="datetime-local" step="1" name="occurredAt" min="${d.event.start.slice(0,19)}" max="${d.event.end.slice(0,19)}" value="${when}" required></label>`}
    <label>Notes (optional)<textarea name="notes" maxlength="500"></textarea></label>
    <label id="dropZone">Paste with Ctrl+V, drop screenshots here or choose photos
      <input id="chooseImages" type="file" accept="image/png,image/webp,image/jpeg,image/heic,image/heif,.heic,.heif" multiple>
    </label><p>Up to 3 images, 50 MiB each. Crop private chats before uploading. Originals remain available to event reviewers until the admin deletes them after the event.</p>
    <div id="attachments"></div><button class="gold" type="submit">Send for review</button></form>`);
  dropClick('dropBack',()=>dropPanel('mine',0,'',root));
  const form=dropNode('#dropForm'),zone=dropNode('#dropZone'),msg=dropNode('#reviewStatus');
  const bossSearch=dropNode('#bossSearch');
  if(bossSearch){
    const encounterSelect=form.elements.encounter;
    bossSearch.oninput=()=>{
      const q=bossSearch.value.trim().toLowerCase();
      const currentVal=encounterSelect.value;
      const matches=bossEntries.filter(([,b])=>!q||b.toLowerCase().includes(q));
      encounterSelect.innerHTML='<option value="">'+(matches.length?'Select encounter ('+matches.length+')':'No matching boss')+'</option>'+
        matches.map(([bid,b])=>`<option value="${esc(bid)}">${esc(b)}</option>`).join('');
      if(q&&matches.length===1)encounterSelect.value=matches[0][0];
      else if(matches.some(([bid])=>bid===currentVal))encounterSelect.value=currentVal;
    };
  }
  const setNowBtn=dropNode('#setUtcNow');
  if(setNowBtn){
    setNowBtn.onclick=()=>{
      const stamp=clampUtc();
      form.elements.occurredAt.value=stamp;
      const clockEl=dropNode('#rsClock');
      if(clockEl)clockEl.textContent=stamp.slice(0,16).replace('T',' ')+' UTC';
    };
  }
  function render(){
    releaseDropImages(root);
    dropNode('#attachments').innerHTML=files.map((f,i)=>`<div class="attachmentChip"><img src="${screenshotURL(f)}" alt="Screenshot ${i+1}">
      <span>${esc(f.name)} · ${(f.size/1048576).toFixed(1)} MiB</span><button type="button" data-remove="${i}">Remove</button></div>`).join('');
    form.querySelectorAll('[data-remove]').forEach(b=>b.onclick=()=>{files.splice(+b.dataset.remove,1);render()});
  }
  function add(incoming){
    if(state.busy)return;
    if(files.length+incoming.length>3||incoming.some(f=>!f.size||f.size>50*1048576)){
      msg.textContent='Choose up to 3 images of 50 MiB each.';msg.scrollIntoView();return;
    }
    files.push(...incoming);render();
  }
  dropNode('#chooseImages').onchange=e=>{add([...e.target.files]);e.target.value=''};
  zone.ondragover=e=>e.preventDefault();
  zone.ondrop=e=>{e.preventDefault();add([...e.dataTransfer.files])};
  form.onsubmit=e=>{
    e.preventDefault();
    run(async()=>{
      if(!files.length)throw Error('Attach a screenshot first.');
      const fields=Object.fromEntries(new FormData(form));
      // datetime-local has no offset. Treat the typed fields as RuneScape UTC
      // so submitting from another time zone cannot shift the drop window.
      const claim={id,revision:row?.revision||0,encounter:row?.encounterId||fields.encounter,
        item:row?.item||fields.item,quantity:row?.quantity||Number(fields.quantity),notes:fields.notes,
        occurredAt:row?.occurredAt||new Date(fields.occurredAt+'Z').toISOString().slice(0,19)+'Z'};
      const body=new FormData();
      body.append('claim',JSON.stringify(claim));
      for(const file of files)body.append('image',file);
      const submit=form.querySelector('button[type=submit]');
      submit.disabled=true;
      submit.textContent='Uploading…';
      msg.textContent='Uploading screenshots…';msg.scrollIntoView({block:'nearest'});
      let result;
      try{result=await api('claims/upload',body)}
      finally{submit.disabled=false;submit.textContent='Send for review'}
      if(!current()||!form.isConnected)return;
      await dropPanel('mine',0,result.duplicate?'Submitted with a warning. An identical screenshot is already on file.':'Sent for review.',root);
    });
  };
  form.addFiles=add;
}
// Listen on the document so pasting works regardless of focus, both inside the
// dialog and in the full-page Drops workspace.
export function handleDropPaste(e){
  const form=($('modal').open?$('detail'):$('main')).querySelector('#dropForm');
  if(form?.isConnected&&e.clipboardData?.files.length){
    e.preventDefault();form.addFiles([...e.clipboardData.files]);
  }
}

export async function readDrop(key,d,back,currentView='mine',root=$('detail')){
  const detail=$('detail');
  const {current,dropScreen,dropClick,dropNode,screenshotURL}=dropView(root);
  const r=await api('claims/detail/'+key);
  if(!current())return;
  dropScreen(r.item+' × '+r.quantity,`
    <button id="dropBack">Back</button>
    <p><b>${esc(r.player)}</b> · ${esc(r.team||'Unassigned')} · ${esc(d.bosses[r.encounterId])} · <span class="statusPill status-${esc(r.revoked?'revoked':r.status)}">${claimStatus(r)}</span></p>
    <p>Dropped ${utc(r.occurredAt)} · Submitted ${utc(r.submittedAt)}</p>
    ${r.revoked?'<p>Reversed '+utc(r.revoked.reversedAt)+'</p>':''}
    ${r.duplicate?`<p class="alert">Identical screenshot in another submission. Check before awarding a second pack.</p>
      ${r.matches.map(k=>`<button data-match="${k}">Check match ${esc(k.slice(0,8))}</button>`).join('')}`:''}
    <div id="proofs">${r.images.map((f,i)=>f.removed?'<p>Image deleted '+utc(f.removed)+'</p>':`
      <figure><button data-zoom="${f.id}" aria-label="Zoom screenshot ${i+1}"><img alt="Loading screenshot ${i+1}"></button>
      <button data-file="${f.id}">Download original · ${(f.bytes/1048576).toFixed(1)} MiB</button></figure>`).join('')}</div>
    ${r.history.map(h=>`<p><b>${esc(h.actorName)}</b> · ${esc(h.action)} · ${utc(h.created)}<br>${esc(h.reason)}</p>`).join('')}
    ${r.mine&&r.status==='requested'?'<button class="gold" id="moreProof">Add evidence</button>':''}
    ${r.canReview?`<form id="judge"><label>Review note (required except for approval)<textarea maxlength="500" name="reason" placeholder="Optional for approvals, required when requesting proof or rejecting"></textarea></label>
      ${r.duplicate?'<label><input type="checkbox" name="ack"> I checked the duplicate warning</label>':''}
      <div class="dropActions">
        <button class="gold" value="approve-next">Approve &amp; Next →</button>
        <button class="gold" value="approve">Approve · 1 pack</button>
        <button value="request">Request evidence</button>
        <button value="reject">Reject</button>
        ${r.status==='pending'?'<button value="escalate">Escalate</button>':''}
      </div></form>`:''}
      <small>Submission ${esc(key)}</small>`);
  dropClick('dropBack',back);
  dropClick('moreProof',()=>dropForm(d,r,root));
  const path='claims/image/'+key+'/';
  for(const b of root.querySelectorAll('[data-match]'))b.onclick=()=>run(()=>readDrop(b.dataset.match,d,()=>readDrop(key,d,back,currentView,root),currentView,root));
  for(const b of root.querySelectorAll('[data-file]'))b.onclick=()=>run(async()=>{
    const file=await api(path+b.dataset.file+'?original=true',undefined,true);
    if(!current()||!b.isConnected)return;
    const a=document.createElement('a');
    a.href=screenshotURL(file);
    a.download=b.dataset.file+'.'+r.images.find(i=>i.id===b.dataset.file).format.toLowerCase();a.click();
  });
  const judge=dropNode('#judge');
  const actions=judge?.querySelectorAll('button')||[];
  for(const button of actions)button.disabled=true;
  if(judge)judge.onsubmit=e=>{
    e.preventDefault();
    run(async()=>{
      const rawAction=e.submitter.value;
      const autoNext=rawAction==='approve-next';
      const action=autoNext?'approve':rawAction;
      // Send the revision shown with these images. Never retry a conflict
      // against a newer revision without giving the reviewer another look.
      const body={action,revision:r.revision,reason:judge.elements.reason.value,acknowledge:!!judge.elements.ack?.checked};
      if(rawAction==='approve'&&!confirm('Award one pack to '+r.player+' for '+r.item+'?'))return;
      await api('claims/'+key+'/review',body);
      // Sync inventories and nav badges without reconstructing the active workspace mid-action.
      await refresh(null,{redraw:current()&&root===detail});
      if(!current()||!judge.isConnected)return;
      if(autoNext){
        const nextQueue=await api('claims?view=queue&offset=0');
        if(!current()||!judge.isConnected)return;
        if(nextQueue.items.length){
          await readDrop(nextQueue.items[0].id,nextQueue,()=>dropPanel('queue',0,'',root),'queue',root);
          if(!current())return;
          const st=dropNode('#reviewStatus');
          if(st)st.textContent='Approved '+r.player+' ('+r.item+'). Loaded next submission ('+nextQueue.waiting+' left).';
          return;
        }
        await dropPanel('queue',0,'Approved '+r.player+'. Review queue is now clear!',root);
        return;
      }
      await back();
    });
  };
  // Fetch previews sequentially to limit concurrent downloads on mobile.
  // Keep decisions disabled if any download fails. Originals load on demand.
  for(const b of root.querySelectorAll('[data-zoom]')){
    b.onclick=()=>b.classList.toggle('zoom');
    const blob=await api(path+b.dataset.zoom,undefined,true);
    if(!b.isConnected||!current()||(root===detail&&!$('modal').open))return;
    b.firstElementChild.src=screenshotURL(blob);
    b.firstElementChild.alt='Screenshot · tap to zoom';
  }
  for(const button of actions)button.disabled=false;
}
