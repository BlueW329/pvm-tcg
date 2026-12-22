/* PvM TCG binder. Load once, then call PvMBinder.mount(element, webCards).
   One shared foil layer per binder, never an animation loop per card. */
(() => {
  const sheets = new WeakMap();
  const cap = n => Math.max(0, Math.min(100, Number(n)||0));
  const imageURL = s => typeof s === 'string' && /^data:image\/(webp|png|jpeg);base64,[a-zA-Z0-9+/=]+$/.test(s);
  function validate(c) {
    if (!['pvm-web-1','pvm-design-1'].includes(c?.format) || !c.fields || !c.finish ||
      ![c.front,c.thumb,c.back,c.finish.mask,c.finish.texture].every(imageURL) ||
      !Array.isArray(c.finish.colors) || c.finish.colors.length>12 ||
      !c.finish.colors.every(s=>/^#[0-9a-f]{6}$/i.test(s))) throw Error('Choose a .web.json made with Export web.');
    return c;
  }
  // Only the four variable values occupy this transparent strip. The image
  // remains shared by every copy, at both thumbnail and inspection sizes.
  function stamp(front,copy){
    front.querySelector('.pvm-stamp')?.remove();
    if(!copy)return;
    const canvas=document.createElement('canvas');
    canvas.className='pvm-stamp';
    canvas.width=420;canvas.height=80;
    canvas.style.cssText='position:absolute;left:23.333%;top:73%;width:70%;height:10%;pointer-events:none';
    const ctx=canvas.getContext('2d');
    ctx.fillStyle='#e2e8f0';ctx.font='700 13px Inter, sans-serif';
    const time=copy.obtainedAt||copy.openedAt;
    const when=time?time.slice(0,16).replace('T',' ')+' UTC':copy.timestamp;
    const values=[copy.collector,copy.event,when,copy.source];
    values.forEach((value,i)=>ctx.fillText('• '+(value||'—'),i===3?276:4,i===3?18:18+i*26,i===3?133:166));
    // Stamp the reviewer on this copy so trading preserves its provenance
    // without changing the shared design or its other copies.
    if(copy.verifiedBy){
      const label='Verified by '+copy.verifiedBy;
      ctx.fillText(label,276,44,133);
      values.push(label);
    }
    canvas.setAttribute('aria-label',values.filter(Boolean).join(' · '));
    front.append(canvas);
  }
  function mount(root, cards, options={}) {
    if (!root || !Array.isArray(cards) || cards.length>18) throw Error('Use up to 18 cards per page.');
    cards.forEach(validate);
    sheets.get(root)?.destroy();
    const make = (tag,cls,parent,label) => {
      const n=document.createElement(tag); n.className=cls;
      if (tag==='button') n.type='button';
      if (label!=null) n.textContent=label;
      if (parent) parent.append(n); return n;
    };
    const grid=make('div','pvm-grid',root);
    const dialog=make('dialog','pvm-dialog',root);
    const panel=make('div','pvm-focus',dialog);
    const close=make('button','pvm-close',dialog,'Close ×');
    const fx=make('canvas','pvm-foil'); fx.width=180;fx.height=240;
    const g=fx.getContext('2d'), mask=make('canvas','');mask.width=180;mask.height=240;
    const m=mask.getContext('2d',{willReadFrequently:true});
    const motion=matchMedia('(prefers-reduced-motion: reduce)');
    let lite=!!options.lite,active=null,frame=0,last=-100,loaded=null,texture,token=0,pressed=null,u=0,v=0;
    function leave(){
      token++;cancelAnimationFrame(frame);frame=0;fx.remove();
      if(active) active.inner.style.transform='';
      active=null;pressed=null;
    }
    function render(t){
      frame=0;if(!active||document.hidden)return;
      if(t-last<32){frame=requestAnimationFrame(render);return}
      last=t;
      const {inner,back,card}=active;
      inner.style.transform='rotateX('+(-v*13)+'deg) rotateY('+((back?180:0)+u*17)+'deg)';
      const f=card.finish;
      if(back||loaded!==f||!f.colors.length)return;
      const a=90-u*46,b=120-v*42;
      g.clearRect(0,0,180,240);
      const grad=g.createLinearGradient(a-74,b-50,a+74,b+50);
      grad.addColorStop(0,'transparent');grad.addColorStop(1,'transparent');
      f.colors.forEach((c,i)=>grad.addColorStop((i+1)/(f.colors.length+1),c));
      g.globalAlpha=cap(f.foil)/100*(.23+Math.min(.4,Math.hypot(u,v)*.31));
      g.fillStyle=grad;g.fillRect(0,0,180,240);g.drawImage(texture,0,0,180,240);
      const spot=g.createRadialGradient(a,b,0,a,b,81);spot.addColorStop(0,'white');spot.addColorStop(1,'transparent');
      g.globalAlpha=cap(f.glare)/100*(.15+Math.hypot(u,v)*.30);g.fillStyle=spot;g.fillRect(0,0,180,240);
      g.globalAlpha=1;g.globalCompositeOperation='destination-in';g.drawImage(mask,0,0);g.globalCompositeOperation='source-over';
      if(!fx.parentNode)active.front.append(fx);
    }
    function schedule(){if(!frame)frame=requestAnimationFrame(render)}
    async function prepare(f){
      if(loaded===f||!f.colors.length)return;
      const current=++token;
      const img=new Image(),tex=new Image();img.src=f.mask;tex.src=f.texture;
      try{await Promise.all([img.decode(),tex.decode()])}catch{return}
      if(current!==token||!active)return;
      m.drawImage(img,0,0,180,240);
      const im=m.getImageData(0,0,180,240),p=im.data;
      for(let i=0;i<p.length;i+=4)p[i+3]=p[i]*.3+p[i+1]*.59+p[i+2]*.11;
      m.putImageData(im,0,0);texture=tex;loaded=f;schedule()
    }
    function move(c,e){
      if(lite||motion.matches||pressed&&pressed.c!==c)return;
      if(active!==c){leave();active=c;c.rect=c.hit.getBoundingClientRect();if(!c.back)prepare(c.card.finish)}
      const r=c.rect,unit=n=>Math.max(-1,Math.min(1,n));
      u=unit((e.clientX-r.left)*2/r.width-1);v=unit((e.clientY-r.top)*2/r.height-1);schedule()
    }
    function flip(c){
      leave(); c.back=!c.back;
      if(c.back&&!c.reverse.src)c.reverse.src=c.card.back;
      c.inner.classList.toggle('pvm-turned',c.back);
      c.hit.setAttribute('aria-pressed',String(c.back));
    }
    function cardView(parent,card,large=false,copy=null){
      const cell=make('div','pvm-cell',parent),hit=make('button','pvm-hit',cell);
      const inner=make('span','pvm-inner',hit),front=make('span','pvm-front',inner);
      const img=make('img','',front),reverse=make('img','pvm-reverse',inner);
      img.alt=reverse.alt='';img.draggable=reverse.draggable=false;img.decoding='async';
      img.loading=large?'eager':'lazy';img.src=large?card.front:card.thumb;
      if(card.format==='pvm-design-1')stamp(front,copy);
      const name=String(card.fields.title||'Untitled');
      hit.setAttribute('aria-label','Flip '+name+' · '+card.frame);hit.setAttribute('aria-pressed','false');
      const c={inner,front,hit,reverse,card,back:false};
      let moved=false;
      hit.onpointerdown=e=>{
        if(e.button!==0||!e.isPrimary)return;
        moved=false;move(c,e);pressed={c,x:e.clientX,y:e.clientY};hit.setPointerCapture(e.pointerId)
      };
      hit.onpointermove=e=>{
        if(pressed?.c===c&&Math.hypot(e.clientX-pressed.x,e.clientY-pressed.y)>6)moved=true;
        if(e.pointerType==='mouse'||pressed?.c===c)move(c,e)
      };
      hit.onpointerleave=()=>{if(!pressed&&active===c)leave()};
      hit.onpointerup=hit.onpointercancel=()=>{if(pressed?.c===c)leave()};
      hit.onclick=e=>{if(!moved||!e.detail)flip(c);moved=false};
      const meta=make('div','pvm-meta',cell);make('strong','',meta,card.frame);
      if(!large){
        const inspect=make('button','pvm-inspect',meta,'Inspect ↗');
        inspect.setAttribute('aria-label','Inspect '+name);
        inspect.onclick=()=>{leave();panel.replaceChildren();cardView(panel,card,true,copy);dialog.showModal()}
      }else make('span','',meta,card.fields.number)
    }
    close.onclick=()=>dialog.close();
    dialog.onclose=()=>{leave();panel.replaceChildren()};
    dialog.onclick=e=>{if(e.target===dialog)dialog.close()};
    cards.forEach((c,i)=>{
      const copy=options.copies?.[i];
      if(copy&&copy.designId!==c.designId)throw Error('Copy does not match design');
      cardView(grid,c,false,copy);
    });
    function setLite(b){leave();lite=!!b;root.classList.toggle('pvm-lite',lite)}
    setLite(lite);
    document.addEventListener('visibilitychange',leave);
    const api={setLite,destroy(){leave();document.removeEventListener('visibilitychange',leave);dialog.remove();grid.remove();root.classList.remove('pvm-lite');sheets.delete(root)}};
    sheets.set(root,api);return api
  }
  window.PvMBinder={mount,validate,stamp}
})();
