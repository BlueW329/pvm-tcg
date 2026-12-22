'use strict';
// Blobs are fetched with the same private session and event header as the binder.
const screenshotURLs=new Set();
// Release browser-held files when the dialog closes or its contents change.
// Otherwise repeated reviews can retain dozens of large screenshots.
function forgetImages(){
  for(const url of screenshotURLs)URL.revokeObjectURL(url);
  screenshotURLs.clear();
}
function screenshotURL(file){
  const url=URL.createObjectURL(file);
  screenshotURLs.add(url);
  return url;
}
document.getElementById('modal').addEventListener('close',forgetImages);
function dropScreen(title,html,message=''){
  forgetImages();
  show(`<section class="review events drops"><h2>${esc(title)}</h2>
    <p id="reviewStatus" role="status">${esc(message)}</p>${html}</section>`);
}
const dropClick=(id,fn)=>{if($(id))$(id).onclick=()=>run(fn)};
const claimStatus=r=>r.revoked?'Revoked':({pending:'Pending review',requested:'More evidence needed',
  approved:'Approved · 1 pack',escalated:'Admin review',rejected:'Rejected'})[r.status];
function pager(offset,more,step,render){
  const node=$('dropPager');
  node.innerHTML=(offset?'<button id="prevDrop">Previous</button>':'')+(more?'<button id="nextDrop">Next</button>':'');
  dropClick('prevDrop',()=>render(offset-step));
  dropClick('nextDrop',()=>render(offset+step));
}
async function dropPanel(view='mine',offset=0,message=''){
  const d=await api('claims?view='+view+'&offset='+offset);
  const tabs={mine:'My submissions',...(d.reviewer?{queue:'Review queue ('+d.waiting+')',history:'All submissions'}:{})};
  // Mirror the server's 12-hour grace period for new submissions. Requested
  // follow-ups start from the existing claim and have no such cutoff.
  const live=d.now>=d.event.start&&Date.parse(d.now)<Date.parse(d.event.end)+43200000;
  dropScreen('Drops · '+d.event.name,`
    <div class="dropActions">${Object.entries(tabs).map(([v,label])=>`<button data-claims="${v}" aria-pressed="${v===view}">${label}</button>`).join('')}
    ${d.admin?'<button id="verifiers">Manage verifiers</button>':''}</div>
    ${view==='mine'?d.registered&&live?'<button id="submitDrop" class="gold">Submit drop</button>':
      '<p>'+(!d.registered?'Register for this event to submit drops.':d.now<d.event.start?'Submission opens at '+utc(d.event.start):'New submissions have closed.')+'</p>':''}
    ${d.items.map(r=>`<button class="dropRow" data-claim="${r.id}"><strong>${esc(r.item)} × ${r.quantity}</strong>
      <span>${claimStatus(r)}</span><small>${esc(r.player)} · ${esc(r.boss)} · ${utc(r.occurredAt)}</small>
      ${r.duplicate?'<b class="alert">Identical screenshot in another submission</b>':''}</button>`).join('')||'<p>No submissions here yet.</p>'}
    <div id="dropPager"></div><button id="reloadDrops">Refresh</button>`,message);
  const back=()=>dropPanel(view,offset);
  detail.querySelectorAll('[data-claims]').forEach(b=>b.onclick=()=>run(()=>dropPanel(b.dataset.claims)));
  detail.querySelectorAll('[data-claim]').forEach(b=>b.onclick=()=>run(()=>readDrop(b.dataset.claim,d,back)));
  dropClick('verifiers',()=>dropAdmin());
  dropClick('submitDrop',()=>dropForm(d));
  dropClick('reloadDrops',back);
  pager(offset,d.more,20,n=>dropPanel(view,n));
}

function dropForm(d,row=null){
  const files=[];
  // Generate the ID once per form so retrying after a lost response cannot
  // create another claim. Follow-ups keep the original ID and revision.
  const id=row?.id||crypto.randomUUID().replaceAll('-','');
  // The event end is exclusive. A late submission defaults to the last
  // eligible second and the player can enter the actual UTC drop time.
  const end=Math.min(Date.parse(d.event.end)-1000,Date.parse(d.now));
  const when=new Date(end).toISOString().slice(0,19);
  dropScreen(row?'Add evidence':'Submit drop',`
    <button id="dropBack">Back to submissions</button>
    <p>${esc(user.character)} · ${esc(d.event.name)} · One pack per approved drop, regardless of stack size.</p>
    <form id="dropForm">${row?'<p>'+esc(row.item)+' · '+utc(row.occurredAt)+'</p>':`
    <label>Boss<select required name="encounter"><option value="">Select encounter</option>
      ${Object.entries(d.bosses).map(([id,b])=>`<option value="${esc(id)}">${esc(b)}</option>`).join('')}</select></label>
    <label>Drop name<input name="item" maxlength="120" required></label>
    <label>Quantity<input name="quantity" type="number" min="1" max="1000000000" value="1" required></label>
    <label>Drop time (UTC)<input type="datetime-local" step="1" name="occurredAt" min="${d.event.start.slice(0,19)}" max="${d.event.end.slice(0,19)}" value="${when}" required></label>`}
    <label>Notes (optional)<textarea name="notes" maxlength="500"></textarea></label>
    <label id="dropZone">Paste with Ctrl+V, drop screenshots here or choose photos
      <input id="chooseImages" type="file" accept="image/png,image/webp,image/jpeg,image/heic,image/heif,.heic,.heif" multiple>
    </label><p>Up to 3 images, 50 MiB each. Crop private chats before uploading. Originals remain available to event reviewers until the admin deletes them after the event.</p>
    <div id="attachments"></div><button class="gold" type="submit">Send for review</button></form>`);
  dropClick('dropBack',()=>dropPanel());
  const form=$('dropForm'),zone=$('dropZone'),msg=$('reviewStatus');
  function render(){
    forgetImages();
    $('attachments').innerHTML=files.map((f,i)=>`<div><img src="${screenshotURL(f)}" alt="Screenshot ${i+1}">
      <span>${esc(f.name)} · ${(f.size/1048576).toFixed(1)} MiB</span><button type="button" data-remove="${i}">Remove</button></div>`).join('');
    form.querySelectorAll('[data-remove]').forEach(b=>b.onclick=()=>{files.splice(+b.dataset.remove,1);render()});
  }
  function add(incoming){
    if(busy)return;
    if(files.length+incoming.length>3||incoming.some(f=>!f.size||f.size>50*1048576)){
      msg.textContent='Choose up to 3 images of 50 MiB each.';msg.scrollIntoView();return;
    }
    files.push(...incoming);render();
  }
  $('chooseImages').onchange=e=>{add([...e.target.files]);e.target.value=''};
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
      await dropPanel('mine',0,result.duplicate?'Submitted with a warning. An identical screenshot is already on file.':'Sent for review.');
    });
  };
  form.addFiles=add;
}
// Listen on the document so pasting works regardless of focus. Leave text
// pastes and all other dialogs alone.
document.addEventListener('paste',e=>{
  const form=document.getElementById('dropForm');
  if(form?.closest('dialog[open]')&&e.clipboardData?.files.length){
    e.preventDefault();form.addFiles([...e.clipboardData.files]);
  }
});

async function readDrop(key,d,back){
  const r=await api('claims/detail/'+key);
  dropScreen(r.item+' × '+r.quantity,`
    <button id="dropBack">Back</button>
    <p>${esc(r.player)} · ${esc(r.team||'Unassigned')} · ${esc(d.bosses[r.encounterId])} · ${claimStatus(r)}</p>
    <p>Dropped ${utc(r.occurredAt)} · Submitted ${utc(r.submittedAt)}</p>
    ${r.revoked?'<p>Reversed '+utc(r.revoked.reversedAt)+'</p>':''}
    ${r.duplicate?`<p class="alert">Identical screenshot in another submission. Check before awarding a second pack.</p>
      ${r.matches.map(k=>`<button data-match="${k}">Check match ${esc(k.slice(0,8))}</button>`).join('')}`:''}
    <div id="proofs">${r.images.map((f,i)=>f.removed?'<p>Image deleted '+utc(f.removed)+'</p>':`
      <figure><button data-zoom="${f.id}" aria-label="Zoom screenshot ${i+1}"><img alt="Loading screenshot ${i+1}"></button>
      <button data-file="${f.id}">Download original · ${(f.bytes/1048576).toFixed(1)} MiB</button></figure>`).join('')}</div>
    ${r.history.map(h=>`<p><b>${esc(h.actorName)}</b> · ${esc(h.action)} · ${utc(h.created)}<br>${esc(h.reason)}</p>`).join('')}
    ${r.mine&&r.status==='requested'?'<button class="gold" id="moreProof">Add evidence</button>':''}
    ${r.canReview?`<form id="judge"><label>Review note (required except for approval)<textarea maxlength="500" name="reason"></textarea></label>
      ${r.duplicate?'<label><input type="checkbox" name="ack"> I checked the duplicate warning</label>':''}
      <div class="dropActions"><button class="gold" value="approve">Approve · 1 pack</button>
      <button value="request">Request evidence</button><button value="reject">Reject</button>
      ${r.status==='pending'?'<button value="escalate">Escalate</button>':''}</div></form>`:''}
      <small>Submission ${esc(key)}</small>`);
  dropClick('dropBack',back);
  dropClick('moreProof',()=>dropForm(d,r));
  const path='claims/image/'+key+'/';
  for(const b of detail.querySelectorAll('[data-match]'))b.onclick=()=>run(()=>readDrop(b.dataset.match,d,()=>readDrop(key,d,back)));
  for(const b of detail.querySelectorAll('[data-file]'))b.onclick=()=>run(async()=>{
    const file=await api(path+b.dataset.file+'?original=true',undefined,true);
    const a=document.createElement('a');
    a.href=screenshotURL(file);
    a.download=b.dataset.file+'.'+r.images.find(i=>i.id===b.dataset.file).format.toLowerCase();a.click();
  });
  const judge=$('judge');
  const actions=judge?.querySelectorAll('button')||[];
  for(const button of actions)button.disabled=true;
  if(judge)judge.onsubmit=e=>{
    e.preventDefault();
    run(async()=>{
      const action=e.submitter.value;
      // Send the revision shown with these images. Never retry a conflict
      // against a newer revision without giving the reviewer another look.
      const body={action,revision:r.revision,reason:judge.elements.reason.value,acknowledge:!!judge.elements.ack?.checked};
      if(action==='approve'&&!confirm('Award one pack to '+r.player+' for '+r.item+'?'))return;
      await api('claims/'+key+'/review',body);
      await refresh();
      await back();
    });
  };
  // Fetch previews sequentially to limit concurrent downloads on mobile.
  // Keep decisions disabled if any download fails. Originals load on demand.
  for(const b of detail.querySelectorAll('[data-zoom]')){
    b.onclick=()=>b.classList.toggle('zoom');
    const blob=await api(path+b.dataset.zoom,undefined,true);
    if(!b.isConnected||!modal.open)return;
    b.firstElementChild.src=screenshotURL(blob);
    b.firstElementChild.alt='Screenshot · tap to zoom';
  }
  for(const button of actions)button.disabled=false;
}
