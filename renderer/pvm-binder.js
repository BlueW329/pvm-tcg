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
  const TIER_HOLO={
    Bronze:{colors:['#f59e0b','#fde68a','#b45309'],foil:24,glare:28},
    Steel:{colors:['#94a3b8','#f8fafc','#7dd3fc'],foil:32,glare:34},
    Mithril:{colors:['#6366f1','#a5b4fc','#38bdf8','#818cf8'],foil:42,glare:42},
    Rune:{colors:['#2dd4bf','#99f6e4','#38bdf8','#34d399'],foil:56,glare:50},
    Dragon:{colors:['#ef4444','#fbbf24','#f97316','#fde047'],foil:70,glare:60},
    Prismatic:{colors:['#f472b6','#fde047','#34d399','#38bdf8','#c084fc'],foil:86,glare:72}
  };
  function drawPattern(g,pattern,seed,a,b,u,v){
    let s=(Number(seed)||1337)>>>0;
    const rnd=()=>{s=(s*1664525+1013904223)>>>0;return s/4294967296};
    g.save();
    g.globalCompositeOperation='overlay';
    if(pattern==='cracked-ice'){
      for(let i=0;i<26;i++){
        const x=rnd()*180,y=rnd()*240,r=18+rnd()*26,ang=rnd()*6.28;
        const shine=0.08+0.26*Math.abs(Math.sin(ang+u*2.4-v*1.9));
        g.fillStyle=`rgba(255,255,255,${shine.toFixed(3)})`;
        g.beginPath();
        g.moveTo(x+Math.cos(ang)*r,y+Math.sin(ang)*r);
        g.lineTo(x+Math.cos(ang+2.1)*r*.8,y+Math.sin(ang+2.1)*r*.8);
        g.lineTo(x+Math.cos(ang+4.2)*r*.9,y+Math.sin(ang+4.2)*r*.9);
        g.closePath();g.fill();
      }
    }else if(pattern==='galaxy'){
      for(let i=0;i<34;i++){
        const x=rnd()*180,y=rnd()*240,tw=0.2+0.75*Math.abs(Math.cos(i+u*3.1+v*2.7));
        const rad=0.9+rnd()*2.2;
        g.fillStyle=`rgba(255,252,235,${tw.toFixed(3)})`;
        g.beginPath();g.arc(x,y,rad,0,6.283);g.fill();
        if(i%4===0){
          g.strokeStyle=`rgba(255,255,255,${(tw*.7).toFixed(3)})`;g.lineWidth=0.9;
          g.beginPath();g.moveTo(x-rad*2.6,y);g.lineTo(x+rad*2.6,y);
          g.moveTo(x,y-rad*2.6);g.lineTo(x,y+rad*2.6);g.stroke();
        }
      }
    }else if(pattern==='etched'){
      g.strokeStyle='rgba(255,255,255,0.2)';g.lineWidth=0.8;
      for(let k=-240;k<240;k+=6){
        g.beginPath();g.moveTo(k,0);g.lineTo(k+180,240);g.stroke();
        g.beginPath();g.moveTo(180-k,0);g.lineTo(-k,240);g.stroke();
      }
    }else if(pattern==='gilded'){
      g.strokeStyle='rgba(254,240,138,0.52)';g.lineWidth=1.5;
      g.strokeRect(10,10,160,220);g.strokeRect(15,15,150,210);
      for(let y=24;y<220;y+=24){
        g.beginPath();g.arc(14,y,5,0,6.283);g.arc(166,y,5,0,6.283);g.stroke();
      }
    }else if(pattern==='ripple'){
      g.strokeStyle='rgba(255,255,255,0.24)';g.lineWidth=1.2;
      for(let r=12;r<220;r+=13){
        g.beginPath();g.arc(a,b,r,0,6.283);g.stroke();
      }
    }else if(pattern==='textured'){
      g.strokeStyle='rgba(255,255,255,0.22)';g.lineWidth=1;
      for(let y=8;y<244;y+=12){
        for(let x=(y%24?7:0);x<186;x+=14){
          g.beginPath();g.arc(x,y,6,0.25,2.89);g.stroke();
        }
      }
    }else if(pattern==='double-rainbow'){
      const g2=g.createLinearGradient(180-a-60,b-70,180-a+60,b+70);
      ['#f472b6','#fde047','#34d399','#38bdf8','#c084fc'].forEach((c,i)=>g2.addColorStop(i/4,c));
      g.globalAlpha=0.38;g.fillStyle=g2;g.fillRect(0,0,180,240);
    }else if(pattern==='rune-sigil'){
      g.strokeStyle='rgba(255,244,204,0.34)';g.lineWidth=1.1;
      for(let y=22;y<230;y+=34){
        for(let x=22;x<170;x+=34){
          const pulse=0.18+0.32*Math.abs(Math.sin((x+y)*0.05+u*2.5-v*2.2));
          g.strokeStyle=`rgba(255,244,204,${pulse.toFixed(3)})`;
          g.beginPath();
          g.moveTo(x,y-8);g.lineTo(x+7,y);g.lineTo(x,y+8);g.lineTo(x-7,y);g.closePath();
          g.moveTo(x,y-11);g.lineTo(x,y+11);g.stroke();
        }
      }
    }else{
      g.strokeStyle='rgba(255,255,255,0.16)';g.lineWidth=1;
      for(let k=-180;k<260;k+=14){g.beginPath();g.moveTo(k,0);g.lineTo(k+140,240);g.stroke()}
    }
    g.restore();
  }
  function applyCoverageMask(g,coverage,fullArt){
    if(!coverage||coverage==='full'){
      // Keep top-left rank banner and bottom title strip legible.
      g.save();
      g.globalCompositeOperation='destination-out';
      g.fillStyle='rgba(0,0,0,0.68)';
      g.fillRect(6,0,34,42);
      g.fillRect(10,196,160,36);
      g.restore();
      return;
    }
    const wx=fullArt?10:18,wy=fullArt?14:28,ww=fullArt?160:144,wh=fullArt?178:148;
    g.save();
    if(coverage==='holo'){
      g.globalCompositeOperation='destination-in';
      g.fillStyle='#000';
      g.fillRect(wx,wy,ww,wh);
    }else if(coverage==='reverse'){
      g.globalCompositeOperation='destination-out';
      g.fillStyle='#000';
      g.fillRect(wx,wy,ww,wh);
      g.fillStyle='rgba(0,0,0,0.72)';
      g.fillRect(6,0,34,42);
      g.fillRect(10,196,160,36);
    }
    g.restore();
  }
  function holo(button,tier,canAnimate,initialFinish=null){
    const front=button?.querySelector('.card');
    if(!front)return;
    front.querySelector('.pvm-foil')?.remove();
    let finish=initialFinish;
    const fx=document.createElement('canvas');
    fx.className='pvm-foil';fx.width=180;fx.height=240;
    fx.setAttribute('aria-hidden','true');
    const g=fx.getContext('2d');
    let raf=0,last=-100,u=0,v=0,dragging=false,startX=0,startY=0,moved=false;
    function reset(){
      if(raf){cancelAnimationFrame(raf);raf=0}
      fx.remove();
      button.style.removeProperty('--tilt-x');
      button.style.removeProperty('--tilt-y');
      button.classList.remove('tilting');
    }
    function paint(t){
      raf=0;
      if(!button.isConnected||document.hidden||!canAnimate()||button.closest('.sealed'))return reset();
      if(t-last<30){raf=requestAnimationFrame(paint);return}
      last=t;
      const turned=button.getAttribute('aria-pressed')==='true';
      button.classList.add('tilting');
      button.style.setProperty('--tilt-x',(-v*13).toFixed(2)+'deg');
      button.style.setProperty('--tilt-y',(u*16).toFixed(2)+'deg');
      if(turned||finish?.coverage==='normal'){fx.remove();return}
      const basePreset=TIER_HOLO[tier]||TIER_HOLO.Bronze;
      const colors=finish?.pattern==='gilded'?['#fef08a','#f59e0b','#fde047','#b45309']:
        finish?.pattern==='double-rainbow'?['#f472b6','#fde047','#34d399','#38bdf8','#c084fc']:basePreset.colors;
      const foilBoost=finish?.coverage==='full'?12:finish?.coverage==='reverse'?8:0;
      const a=90-u*48,b=120-v*44,mag=Math.hypot(u,v);
      g.clearRect(0,0,180,240);
      const grad=g.createLinearGradient(a-78,b-56,a+78,b+56);
      grad.addColorStop(0,'transparent');
      colors.forEach((c,i)=>grad.addColorStop((i+1)/(colors.length+1),c));
      grad.addColorStop(1,'transparent');
      g.globalAlpha=Math.min(0.92,(basePreset.foil+foilBoost)/100*(0.26+Math.min(0.46,mag*0.36)));
      g.fillStyle=grad;g.fillRect(0,0,180,240);
      drawPattern(g,finish?.pattern||'traditional',finish?.seed,a,b,u,v);
      const spot=g.createRadialGradient(a,b,0,a,b,86);
      spot.addColorStop(0,'rgba(255,255,255,0.95)');
      spot.addColorStop(0.45,'rgba(255,255,255,0.28)');
      spot.addColorStop(1,'transparent');
      g.globalAlpha=basePreset.glare/100*(0.16+mag*0.34);
      g.fillStyle=spot;g.fillRect(0,0,180,240);
      g.globalAlpha=1;
      if(finish?.coverage)applyCoverageMask(g,finish.coverage,!!finish.fullArt);
      if(!fx.parentNode)front.append(fx);
    }
    function update(e){
      if(!canAnimate()||button.closest('.sealed'))return;
      const r=button.getBoundingClientRect();
      if(!r.width||!r.height)return;
      u=Math.max(-1,Math.min(1,(e.clientX-r.left)*2/r.width-1));
      v=Math.max(-1,Math.min(1,(e.clientY-r.top)*2/r.height-1));
      if(!raf)raf=requestAnimationFrame(paint);
    }
    button.addEventListener('pointerdown',e=>{
      if(e.button!==0||!e.isPrimary||!canAnimate()||button.closest('.sealed'))return;
      dragging=true;moved=false;startX=e.clientX;startY=e.clientY;
      if(e.pointerType!=='mouse'){button.setPointerCapture(e.pointerId);update(e)}
    });
    button.addEventListener('pointermove',e=>{
      if(dragging&&Math.hypot(e.clientX-startX,e.clientY-startY)>8)moved=true;
      if(e.pointerType==='mouse'||dragging)update(e);
    });
    button.addEventListener('pointerleave',()=>{if(!dragging)reset()});
    button.addEventListener('pointerup',()=>{dragging=false;reset()});
    button.addEventListener('pointercancel',()=>{dragging=false;reset()});
    button.addEventListener('click',e=>{
      if(moved&&e.detail){moved=false;e.stopImmediatePropagation();e.preventDefault();return}
      moved=false;reset();
    },true);
    reset.setFinish=next=>{finish=next;reset()};
    return reset;
  }
  window.PvMBinder={mount,validate,stamp,holo}
})();
