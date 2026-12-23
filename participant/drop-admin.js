import { $, api, esc, refresh, run, state, utc } from './navigation.js';
import { dropPanel, dropView, readDrop } from './claims.js';
import { teamImpact } from './admin.js';

export async function dropAdmin(offset=0,message='',root=$('detail')){
  const {current,dropScreen,dropClick,dropNode,pager}=dropView(root);
  const d=await api('claims/admin?offset='+offset);
  if(!current())return;
  const event=state.eventList.find(x=>x.id===state.selectedEvent);
  dropScreen('Drop administration',`
    <p>${esc(event.name)} · Self-approval is enabled. Every decision is logged.</p>
    <button id="reviewQueue">Open review queue</button>
    <h3>Drop verifiers</h3>
    <p>Verifiers can review submissions across all teams in this event. Removing access preserves past approvals. Competition bans block verification immediately.</p>
    <label>Registered player or past reviewer<select id="reviewer"><option value="">Select a character</option>
      ${d.players.map((p,i)=>`<option value="${i}">${esc(p.name)} · ${p.banned?'Banned':p.admin?'Admin':p.granted?'Verifier':'Participant'} · ${p.approvals} active</option>`).join('')}</select></label>
    <div id="reviewerActions"></div>
    <h3>Evidence retention</h3>
    ${!d.ended?'<p>Protected until '+utc(event.end)+'. Files are never deleted automatically.</p>':`
    <p>Only approved or rejected submissions are eligible. Open cases stay protected. Oldest submissions first.</p>
    <label>Batch size<select id="cleanupLimit">${[10,25,100,500,0].map(n=>`<option value="${n}">${n||'All eligible'} submissions</option>`).join('')}</select></label>
    <button class="danger" id="cleanup">Preview permanent deletion</button>`}
    ${d.pending?'<button id="retryFiles">Retry failed file deletions ('+d.pending+')</button>':''}
    <h3>Drop activity</h3>
    ${d.actions.map(h=>`<details><summary>${esc(h.actorName)} · ${esc(h.action)} ${h.targetName?'· '+esc(h.targetName):''}<br>
      <small>${utc(h.created)}</small></summary><p>${esc(h.reason)}</p>
      ${h.claimId?`<button data-audit-claim="${h.claimId}">Inspect submission</button>`:''}
      <p class="refs">${esc(JSON.stringify(h.details))}</p></details>`).join('')||'<p>No activity.</p>'}
    <div id="dropPager"></div>`,message);
  dropClick('reviewQueue',()=>dropPanel('queue',0,'',root));
  dropClick('cleanup',()=>batchPreview({action:'delete',limit:Number(dropNode('#cleanupLimit').value)},event.name,root));
  dropClick('retryFiles',async()=>{
    const r=await api('claims/retry-cleanup',{});
    if(!current())return;
    await dropAdmin(0,r.failed?'Some files could not be deleted. Check file permissions.':'Cleanup complete.',root);
  });
  for(const b of root.querySelectorAll('[data-audit-claim]'))b.onclick=()=>run(async()=>{
    const claims=await api('claims');
    if(!current()||!b.isConnected)return;
    await readDrop(b.dataset.auditClaim,claims,()=>dropAdmin(offset,'',root),'history',root);
  });
  // Role changes affect future reviews. Keep the historical correction action
  // available even for a banned player or someone whose grant was removed.
  dropNode('#reviewer').onchange=e=>{
    const p=d.players[e.target.value],node=dropNode('#reviewerActions');
    node.replaceChildren();
    if(!p)return;
    if(!p.admin&&(!p.banned||p.granted)){
      const b=document.createElement('button');
      b.textContent=p.granted?'Remove verifier access':'Grant verifier access';
      b.onclick=()=>run(async()=>{
        const reason=prompt(b.textContent+' for '+p.name+' in '+event.name+'? Enter an audit reason.');
        if(!reason?.trim())return;
        await api('claims/role/'+p.id,{grant:!p.granted,reason});
        if(!current())return;
        await dropAdmin(0,'Verifier access updated for '+p.name+'.',root);
      });
      node.append(b);
    }
    if(p.approvals){
      const b=document.createElement('button');
      b.className='danger';b.textContent='Review revocation of '+p.approvals+' approvals';
      b.onclick=()=>run(()=>batchPreview({action:'revoke',target:p.id},event.name,root));node.append(b);
    }
  };
  pager(offset,d.more,25,n=>dropAdmin(n,'',root));
}

// Use the server's impact report and confirmation phrase. The limit counts
// submissions, while the deletion confirmation counts individual images.
async function batchPreview(body,eventName,root=$('detail')){
  const detail=$('detail');
  const {current,dropScreen,dropClick,dropNode}=dropView(root);
  const res=await api('claims/batch',body),del=body.action==='delete',s=res.summary;
  if(!current())return;
  if(!res.count)return dropAdmin(0,'No eligible records remain.',root);
  const impact=del?`Permanently delete ${s.images} original screenshots and their previews from ${s.submissions} submissions (${(s.bytes/1048576).toFixed(1)} MiB of originals). This cannot be undone. Cards, decisions and hashes remain. Copies in separate backups are unaffected.`:
    `Revoke ${s.packs} awards verified by ${s.verifier}, including ${s.cards} opened cards across ${s.players} collectors. Undo ${s.trades} trades and issue ${s.compensation} compensation credits. ${teamImpact(s.impact)} This removes their verifier grant. Admin permissions are unchanged. This cannot be undone.`;
  dropScreen(del?'Delete original evidence?':'Revoke verified awards?',`
    <p>${esc(eventName)}</p><p class="alert">${esc(impact)}</p>
    <button id="cancelBatch">Cancel and go back</button>
    <form id="confirmBatch"><label>Audit reason<input name="reason" maxlength="500" required></label>
    <label>Type <b>${esc(res.phrase)}</b> to continue<input name="confirmation" required autocomplete="off"></label>
    <button class="danger" disabled>${del?'Delete permanently':'Revoke awards'}</button></form>`);
  dropClick('cancelBatch',()=>dropAdmin(0,'',root));
  const form=dropNode('#confirmBatch');
  form.oninput=()=>form.querySelector('button').disabled=form.elements.confirmation.value!==res.phrase||!form.elements.reason.value.trim();
  form.onsubmit=e=>{
    e.preventDefault();
    run(async()=>{
      if(!confirm(eventName+'\n'+impact+'\nProceed permanently?'))return;
      // Send the preview token with the original scope. If the affected records
      // changed, the server refuses the batch and requires a fresh preview.
      const result=await api('claims/batch',{...body,token:res.token,...Object.fromEntries(new FormData(form))});
      await refresh(null,{redraw:current()&&root===detail});
      if(!current()||!form.isConnected)return;
      await dropAdmin(0,result.failed?'Some files could not be removed. Retry cleanup below.':del?'Evidence deleted.':'Awards revoked.',root);
    });
  };
}
