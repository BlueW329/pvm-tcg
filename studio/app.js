(()=>{'use strict';
const $=id=>document.getElementById(id),click=(id,fn)=>$(id).onclick=fn,pressed=(id,b)=>$(id).setAttribute('aria-pressed',b);
let timer;function say(t){$('notice').textContent=t;clearTimeout(timer);timer=setTimeout(()=>$('notice').textContent='',3500)}
const sample={title:'Amascut, the Devourer',subtitle:'The Devourer • Elder God Joker',material:'Prismatic',rarity:'Secret Rare',rank:'Joker',points:'50',number:'278/260',edition:'Prismatic Edition',collector:'Noir',event:'Winter Clan League',timestamp:'21 Dec 2026 • 19:42 UTC',source:'The Devourer (P7)',suit:'Wildcard',flavour:'“Relax, I’ll Intercept you!” — He did not have Barricade either.',symbol:'✦',badge:'JKR',emblem:'⚔',type:'Wild',back:'Clan Edition'};
let D={...sample},art=null;
let reverseArt=null;
const neutral=()=>({panX:50,panY:50,scaleArt:100});
let crops={window:neutral(),bleed:neutral()};
const palettes=window.PvMFrames;
const {makeCanvas,cover}=window.PvMRender;
function layoutName(){return $('placement').value}
function computeAutoLuminanceMask() {
        const thresh = Number(document.getElementById('luma-thresh').value) / 100;
        const contrast = Number(document.getElementById('luma-contrast').value) / 100;
        const src = sourceCtx.getImageData(0, 0, MASK_W, MASK_H);
        const out = maskCtx.createImageData(MASK_W, MASK_H);
        const s = src.data;
        const o = out.data;

        for (let i = 0; i < s.length; i += 4) {
          const r = s[i] / 255;
          const g = s[i + 1] / 255;
          const b = s[i + 2] / 255;
          const luma = 0.299 * r + 0.587 * g + 0.114 * b;
          const maxC = Math.max(r, g, b);
          const minC = Math.min(r, g, b);
          const sat = maxC > 0 ? (maxC - minC) / maxC : 0;

          // Combine luminance + chromatic vibrancy so glowing runes/effects catch foil cleanly
          const energy = luma * 0.72 + sat * 0.35;
          const mapped = Math.max(0, Math.min(1, (energy - thresh) * contrast + 0.5));
          const val = Math.round(mapped * 255);
          o[i] = val;
          o[i + 1] = val;
          o[i + 2] = val;
          o[i + 3] = 255;
        }
        maskCtx.putImageData(out, 0, 0);
        cacheMask();
      }

      function generatePresetMask(mode) {
        const sx = MASK_W / 600;
        const sy = MASK_H / 800;
        maskCtx.save();
        maskCtx.fillStyle = '#000000';
        maskCtx.fillRect(0, 0, MASK_W, MASK_H);
        maskCtx.scale(sx, sy);

        if(decorated()&&['pvm-frame','art-window','reverse-holo-mask'].includes(mode)){
          // Use the border's transparency so the sweep follows the gems and runes.
          maskCtx.fillStyle=mode==='art-window'?'white':mode==='pvm-frame'?'#222':'black';
          maskCtx.fillRect(40,74,520,484);
          maskCtx.fillStyle=mode==='art-window'?'black':'white';
          // Repaint through the actual frame alpha on a separate transparent layer.
          maskCtx.globalCompositeOperation='source-over';
          const silhouette=layer(),g=silhouette.getContext('2d');
          g.drawImage(selectedArt(),0,0,240,320);
          g.globalCompositeOperation='source-in';g.fillStyle=maskCtx.fillStyle;g.fillRect(0,0,240,320);
          maskCtx.drawImage(silhouette,0,0,600,800);
          maskCtx.fillStyle='black';maskCtx.fillRect(63,587,474,163);
        } else if (mode === 'pvm-frame') {
          maskCtx.fillStyle = '#ffffff';
          maskCtx.fillRect(0, 0, 600, 800);

          maskCtx.fillStyle = '#222222';
          maskCtx.beginPath();
          maskCtx.roundRect(28, 28, 544, 744, 14);
          maskCtx.fill();

          maskCtx.fillStyle = '#d8d8d8';
          maskCtx.beginPath();
          maskCtx.roundRect(34, 34, 532, 76, 12);
          maskCtx.fill();

          maskCtx.fillStyle = '#c8c8c8';
          maskCtx.beginPath();
          maskCtx.roundRect(34, 122, 532, 390, 12);
          maskCtx.fill();

          maskCtx.fillStyle = '#ffffff';
          maskCtx.beginPath();
          maskCtx.roundRect(34, 524, 532, 34, 17);
          maskCtx.fill();

          // Mask OUT bottom dark text box for razor-sharp readability
          maskCtx.fillStyle = '#0a0a0a';
          maskCtx.beginPath();
          maskCtx.roundRect(38, 574, 524, 168, 10);
          maskCtx.fill();
        } else if (mode === 'art-window') {
          maskCtx.fillStyle = '#ffffff';
          maskCtx.beginPath();
          maskCtx.roundRect(34, 122, 532, 390, 12);
          maskCtx.fill();
        } else if (mode === 'full-art') {
          maskCtx.fillStyle = '#ffffff';
          maskCtx.fillRect(0, 0, 600, 800);
          maskCtx.fillStyle = '#484848';
          maskCtx.beginPath();
          maskCtx.roundRect(38, 574, 524, 168, 10);
          maskCtx.fill();
        } else if (mode === 'reverse-holo-mask') {
          maskCtx.fillStyle = '#ffffff';
          maskCtx.fillRect(0, 0, 600, 800);
          maskCtx.fillStyle = '#000000';
          maskCtx.beginPath();
          maskCtx.roundRect(34, 122, 532, 390, 12);
          maskCtx.fill();
        } else if (mode === 'auto-luma') {
          maskCtx.restore();
          computeAutoLuminanceMask();
          return;
        }
        maskCtx.restore();
        cacheMask();
      }

      const piece=$('piece'),fx=$('fx'),ctx=fx.getContext('2d'),MASK_W=240,MASK_H=320,layer=()=>makeCanvas(240,320),maskCanvas=layer(),maskCtx=maskCanvas.getContext('2d',{willReadFrequently:true}),alpha=layer(),source=layer(),sourceCtx=source.getContext('2d',{willReadFrequently:true}),texture=layer(),custom=layer(),painted=layer();
const ranges=[],num=id=>Number($(id).value);
function range(parent,id,name,value,min=0,max=100){
 const lab=document.createElement('label');lab.innerHTML=name+'<output></output><input type="range" id="'+id+'" min="'+min+'" max="'+max+'" value="'+value+'">';$(parent).append(lab);ranges.push(id);
 $(id).oninput=()=>{lab.firstElementChild.value=$(id).value;if(parent==='luma')mask();else if(parent==='lighting'){if(id==='depth')updateRelief();else pattern();shine()}};
 lab.firstElementChild.value=value
}
for(const [id,n,v] of [['foil','Foil intensity',64],['etch','Etching',42],['sparkle','Sparkle density',44],['glare','Glare',55],['depth','3D surface relief',0]])range('lighting',id,n,v)
range('luma','luma-thresh','Threshold',42);range('luma','luma-contrast','Contrast (%)',180,50,350);range('size','radius','Brush diameter',36,4,110);
const colors={'Prismatic Secret':['#ff89ba','#ffeb87','#54ffd6','#6dbaff','#d894ff'],'Cosmos Galaxy':['#4554e3','#e486f9','#81eaff'],'Cracked Ice':['#7fcaff','#eefbff','#87fff8'],'Radiant Hatch':['#ffbc82','#fbff89','#83d7fb'],'Gold Hyper Rare':['#ce7827','#fff381','#ffd34d'],'Dragon Foil':['#ef1433','#ff9950','#ffe695'],'Reverse Holo':['#7ecbff','#d987ff','#ffd692'],...window.PvMFinish.colors,Off:[]};
for(const name of Object.keys(colors))$('preset').add(new Option(name,name))
let base,back,preview=false,painting=false,erase=false,auto=false,flipped=false,x=0,y=0,z=1,tx=0,ty=0,drag=null,req=0,last=-100,dirty=0;
const mode=()=>$('mode').value,clamp=(n,a,b)=>Math.max(a,Math.min(n,b));

let lastBorder,imported=null,runed=null,glintStart=null,sweep=0;
function decorated(){
 return $('frame').value==='Prismatic'&&$('border').value!=='classic'&&['window','bleed'].includes(layoutName());
}
function selectedArt(){
 return $('border').value==='custom'?imported:(runed??=window.PvMRender.runedFrame());
}
function renderFace(fields){
 return decorated()?window.PvMRender.runedFront(fields,layoutName(),art,crops,selectedArt()):
  window.PvMRender.front(fields,$('frame').value,layoutName(),art,crops);
}
const reduced=window.matchMedia?.('(prefers-reduced-motion: reduce)');
const period=()=>$('loop').value==='slow'?4800:2400;
function replay(manual=false){
 glintStart=null;sweep=0;
 if((!reduced?.matches||manual)&&colors[$('preset').value].length)glintStart=performance.now();
 wake();
}
reduced?.addEventListener?.('change',()=>replay());
$('loop').onchange=()=>{if($('loop').value==='once'){glintStart=null;sweep=0;shine()}else replay()};
click('playFinish',()=>{flat();replay(true)});
function selectBorder(name){
 if(!['classic','runed','custom'].includes(name)||name==='custom'&&!imported)throw Error('Import a transparent border first');
 $('border').value=name;
 if(name!=='classic'){
  if($('frame').value!=='Prismatic')setFrame('Prismatic');
  if(!['window','bleed'].includes(layoutName()))layout('window');
 }
 flat();redraw();replay();
}
function checkBorder(img){
 if(Math.abs(img.width/img.height-.75)>.02||img.getContext('2d').getImageData(img.width>>1,img.height>>1,1,1).data[3]>32)
  throw Error('Use a 3:4 frame with a transparent centre.');
}
async function setBorderImage(file){
 if(!file)return;
 const img=await decode(file,1200);
 checkBorder(img);imported=img;$('customBorder').disabled=false;
 selectBorder('custom');
}
$('border').onchange=()=>selectBorder($('border').value);
click('glint',()=>{flat();replay(true)});
picker('borderImage',setBorderImage);
function draw(){
 dirty=0; base=renderFace(D);
 $('glint').disabled=!decorated();

 if(art&&['full','overlay'].includes(layoutName())){
  const face=makeCanvas(600,800),c=face.getContext('2d');c.fillStyle='#111';c.fillRect(0,0,600,800);
  const k=Math.min(600/art.width,800/art.height);c.drawImage(art,(600-art.width*k)/2,(800-art.height*k)/2,art.width*k,art.height*k);
  if($('placement').value==='overlay')c.drawImage(base,34,567,532,181,34,567,532,181);base=face
 }
 $('front').replaceChildren(base,fx);base.setAttribute('aria-label',D.title+' · '+D.collector+' · '+D.number);
 back=reverseArt||window.PvMRender.back(D);$('rear').replaceChildren(back);
 sourceCtx.drawImage(base,0,0,240,320);updateRelief();
 const current=decorated()?selectedArt():null;
 if(mode()==='auto-luma'||lastBorder!==current)mask();else shine();
 lastBorder=current;
}
function redraw(){if(!dirty)dirty=requestAnimationFrame(draw)}
// Work at a fixed resolution, with no masks or image encodings in the tilt loop.
function cacheMask(){
 const im=maskCtx.getImageData(0,0,240,320),a=im.data;
 for(let i=0;i<a.length;i+=4)a[i+3]=(a[i]*.3+a[i+1]*.59+a[i+2]*.11)*a[i+3]/255;
 alpha.getContext('2d').putImageData(im,0,0);shine()
}
function mask(){
 const m=mode();$('luma').hidden=m!=='auto-luma';$('brush').hidden=m!=='brush';$('uploadMask').hidden=m!=='custom';
 if(['brush','custom'].includes(m)){maskCtx.clearRect(0,0,240,320);maskCtx.drawImage(m==='brush'?painted:custom,0,0);cacheMask()}else generatePresetMask(m)
}
function pattern(){
 const t=texture.getContext('2d'),p=$('preset').value;
 let seed=341,rand=()=>((seed=seed*16807%2147483647)/2147483647);
 t.clearRect(0,0,240,320);
 if(window.PvMFinish.pattern(t,p,num('etch'),num('sparkle'),rand))return;
 t.strokeStyle='#fff';t.globalAlpha=num('etch')/290;t.lineWidth=.55;t.beginPath();
 for(let i=-320;i<560;i+=5){
 if(p==='Cracked Ice'){t.moveTo(rand()*240,rand()*320);t.lineTo(rand()*240,rand()*320)}
 else if(p==='Radiant Hatch'){t.moveTo(120,160);t.lineTo(120+260*Math.cos(i),160+260*Math.sin(i))}
 else {t.moveTo(i,0);t.bezierCurveTo(i+160,100,i-50,220,i+170,320)}
 }t.stroke();t.fillStyle='white';
 for(let i=0;i<num('sparkle')*(p==='Cosmos Galaxy'?18:5);i++){t.globalAlpha=rand();const u=rand()*240,v=rand()*320;t.fillRect(u,v,1,1);if(i%15===0){t.fillRect(u-2,v,5,.65);t.fillRect(u,v-2,.65,5)}}
}
let relief=null;
function updateRelief(){relief=window.PvMFinish.relief(sourceCtx,layer,num('depth'))}
function finish(){
 return {palette:colors[$('preset').value],foil:num('foil'),glare:num('glare'),texture,alpha,relief};
}
function webTexture(face){
 if(!num('depth'))return texture.toDataURL();
 const out=layer(),g=out.getContext('2d');
 g.drawImage(face,0,0,240,320);
 const lights=window.PvMFinish.relief(g,layer,num('depth'));
 g.clearRect(0,0,240,320);g.drawImage(texture,0,0);g.drawImage(lights[1],0,0);
 return out.toDataURL();
}
function shine(){
 ctx.clearRect(0,0,240,320);
 if(preview||painting){ctx.globalAlpha=painting?.67:1;ctx.drawImage(maskCanvas,0,0);ctx.globalAlpha=1;return}
 window.PvMFinish.paint(ctx,finish(),Math.sin(y*Math.PI/180),Math.sin(x*Math.PI/180),sweep);
}
function pose(){piece.style.transform='scale('+z+') rotateX('+x+'deg) rotateY('+y+'deg)';shine()}
// No permanent frame loop. Pointer activity or an explicit auto tilt wakes the renderer.
function wake(){if(!req&&!document.hidden)req=requestAnimationFrame(tick)}
function tick(t){
 req=0;if(document.hidden)return;
 const ms=1000/num('fps');if(t-last<ms-.6)return wake();
 const dt=Math.min(70,t-last);last=t;
 if(auto){tx=10*Math.sin(t/850);ty=+flipped*180+16*Math.cos(t/1000)}
 let k=1-Math.exp(-dt/65);x+=(tx-x)*k;y+=(ty-y)*k;
 if(glintStart!==null){
  const progress=Math.max(0,(t-glintStart)/period());
  sweep=Math.sin(2*Math.PI*progress);
  if(progress>=1&&($('loop').value==='once'||reduced?.matches)){sweep=0;glintStart=null}
 }
 const active=glintStart!==null||auto||Math.abs(tx-x)+Math.abs(ty-y)>.06;
 if(!active){x=tx;y=ty}pose();
 const label=active?'● '+num('fps')+' fps cap':'● Idle';if($('status').textContent!==label)$('status').textContent=label;
 if(active)wake()
}
document.addEventListener('visibilitychange',()=>{if(document.hidden){cancelAnimationFrame(req);req=0}else wake()})
function stop(){auto=false;pressed('auto',false)}
function flat(){stop();flipped=false;x=y=tx=ty=0;z=1;pose();wake()}
function edit(on,remove=false){painting=on;erase=remove;pressed('paint',on&&!remove);pressed('erase',on&&remove);$('hint').textContent=on?'Paint mask · Select Done to inspect':'Drag to tilt · Double-click to flip · Scroll to zoom';if(on)flat();shine()}
function setPreview(v){preview=v;pressed('preview',v);shine()}
function flip(){if(painting)return;stop();flipped=!flipped;tx=0;ty=flipped?180:0;wake()}
function zoom(delta){if(!painting){z=clamp(z+delta,.55,2);pose()}}
click('flip',flip);click('reset',flat);click('minus',()=>zoom(-.1));click('plus',()=>zoom(.1));
click('auto',()=>{edit(false);auto=!auto;pressed('auto',auto);if(!auto){tx=0;ty=+flipped*180}wake()});
piece.onwheel=e=>{e.preventDefault();zoom(-Math.sign(e.deltaY)*.08)};
piece.ondblclick=flip;piece.onkeydown=e=>{if(e.key==='Enter')flip();if(e.key.startsWith('Arrow')){e.preventDefault();stop();ty+=e.key==='ArrowRight'?6:e.key==='ArrowLeft'?-6:0;tx+=e.key==='ArrowDown'?-6:e.key==='ArrowUp'?6:0;wake()}}
function stroke(e){
 const r=drag.rect,u=(e.clientX-r.left)*240/r.width,v=(e.clientY-r.top)*320/r.height,t=painted.getContext('2d');
 t.strokeStyle=erase?'black':'white';t.lineWidth=num('radius')*.6;t.lineCap='round';t.beginPath();t.moveTo(drag.u??u-.01,drag.v??v);t.lineTo(u,v);t.stroke();drag.u=u;drag.v=v;
 if(!drag.pending){drag.pending=true;requestAnimationFrame(()=>{if(drag)drag.pending=false;mask()})}
}
piece.onpointerdown=e=>{if(drag||e.button!==0)return;stop();piece.setPointerCapture(e.pointerId);drag={id:e.pointerId,x:e.clientX,y:e.clientY,a:x,b:y,rect:piece.getBoundingClientRect()};if(painting)stroke(e)};
piece.onpointermove=e=>{if(!drag||drag.id!==e.pointerId)return;if(painting)return stroke(e);
 let free=$('motion').value==='Free spin',center=+flipped*180;
 tx=clamp(drag.a-(e.clientY-drag.y)*.19,free?-85:-24,free?85:24);
 ty=drag.b+(e.clientX-drag.x)*(free?.68:.21);if(!free)ty=clamp(ty,center-30,center+30);wake()};
piece.onlostpointercapture=()=>{if(!drag)return;drag=null;if(painting)mask();else if($('motion').value==='Tilt'){tx=0;ty=+flipped*180;wake()}else flipped=Math.cos(ty*Math.PI/180)<0};
$('motion').onchange=flat;$('preset').onchange=()=>{if($('preset').value==='Reverse Holo')$('mode').value='reverse-holo-mask';else if(mode()==='reverse-holo-mask')$('mode').value='pvm-frame';edit(false);pattern();mask();replay()};
$('mode').onchange=()=>{if(mode()==='brush')painted.getContext('2d').drawImage(maskCanvas,0,0);edit(mode()==='brush');mask()};
click('paint',()=>edit(true));click('erase',()=>edit(true,true));click('done',()=>{edit(false);setPreview(false)});click('preview',()=>setPreview(!preview));
for(const id of ['empty','fill','invert'])click(id,()=>{const t=painted.getContext('2d');t.save();if(id==='invert')t.globalCompositeOperation='difference';t.fillStyle=id==='empty'?'black':'white';t.fillRect(0,0,240,320);t.restore();mask()})
const inputs={},get=()=>({...D});
function validate(v){
 if(!v||typeof v!=='object'||Array.isArray(v))throw Error('Expected a JSON record');
 const patch={};for(const [k,val] of Object.entries(v)){
 if(!Object.hasOwn(sample,k)||!['number','string'].includes(typeof val)||String(val).length>300)throw Error('Invalid field: '+k);
 patch[k]=String(val)}return patch
}
// Field updates are validated atomically, batched into one redraw and sent to subscribers.
function set(v){
 const patch=validate(v),keys=Object.keys(patch).filter(k=>D[k]!==patch[k]);if(!keys.length)return get();
 Object.assign(D,patch);keys.forEach(k=>inputs[k].value!==D[k]&&(inputs[k].value=D[k]));redraw();
 window.dispatchEvent(new CustomEvent('pvm:change',{detail:{card:get(),keys}}));return get()
}
function onChange(fn){const cb=e=>fn(e.detail.card,e.detail.keys);window.addEventListener('pvm:change',cb);return ()=>window.removeEventListener('pvm:change',cb)}
function bind(k,target){
 const node=typeof target==='string'?document.querySelector(target):target;
 if(!node||!Object.hasOwn(D,k))throw Error('Unknown field or selector');
 const apply=()=>{if('value' in node){if(node.value!==D[k])node.value=D[k]}else node.textContent=D[k]};
 const update=()=>set({[k]:node.value});apply();if('value' in node)node.addEventListener('input',update);
 const off=onChange((_,keys)=>{if(keys.includes(k))apply()});return ()=>{off();node.removeEventListener('input',update)}
}
for(const [group,lines] of Object.entries({'Card identity':['title','subtitle','material rarity','rank points','number edition'],'Acquisition':['collector event','timestamp','source suit','flavour'],'Badges and reverse':['symbol badge','emblem type','back']})){
 const h=document.createElement('h3');h.textContent=group;$('form').append(h);
 for(const fields of lines){const row=document.createElement('div');row.className='row';$('form').append(row);
 for(const k of fields.split(' ')){const l=document.createElement('label'),input=document.createElement(k==='flavour'?'textarea':'input');l.textContent=({number:'Set number',timestamp:'Server time (UTC)',flavour:'Flavour text',back:'Back inscription',type:'Emblem label'})[k]||k[0].toUpperCase()+k.slice(1);
 inputs[k]=input;input.maxLength=300;input.dataset.field=k;input.value=D[k];input.oninput=()=>set({[k]:input.value});l.append(input);row.append(l)}
 }}
function sync(){$('json').value=JSON.stringify(D,null,2)}
for(const b of document.querySelectorAll('nav button'))b.onclick=()=>{for(const t of document.querySelectorAll('nav button')){t.setAttribute('aria-pressed',t===b);$(t.dataset.tab).hidden=t!==b}if(b.dataset.tab!=='effects'){edit(false);setPreview(false)}if(b.dataset.tab==='data')sync()};
click('sync',sync);click('defaults',()=>set(sample));click('apply',()=>{try{set(JSON.parse($('json').value));sync();say('Fields applied')}catch(e){say(e.message)}});
async function copy(s){try{await navigator.clipboard.writeText(s);say('Copied')}catch{prompt('Copy this text',s)}}
click('copy',()=>copy(JSON.stringify(D,null,2)));click('css',()=>{let a=colors[$('preset').value];copy('.pvm-foil { pointer-events:none; opacity:'+num('foil')/200+'; background:'+(a.length?'linear-gradient(115deg, transparent,'+a.join(',')+',transparent)':'none')+'; mask-image:url('+alpha.toDataURL()+'); mask-size:100% 100%; }')});
function placement(){
 const style=layoutName();pressed('windowBtn',style==='window');pressed('bleedBtn',style==='bleed');
 $('cropdetails').hidden=!crops[style];
 if(crops[style])for(const [id,v] of Object.entries(crops[style])){$(id).value=v;$(id).previousElementSibling.value=v}

 const m=$('placement').value;$('info').textContent=!art?'Paste on the visible side. Flip to replace the back.':m==='full'?'Scan mode shows the original pixels. Switch to Artwork window to display all edits.':m==='overlay'?'Only the six record fields and flavour text cover the scan. Use a matching 3:4 layout.':m==='bleed'?'Full art · Move the focal point under Position & crop.':'Framed art · Move the focal point under Position & crop.';redraw()
}
$('placement').onchange=placement;
async function decode(file,limit){
 if(!file||!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>20000000)throw Error('Choose a PNG, JPEG or WebP under 20 MB');
 const img=await createImageBitmap(file),r=Math.min(1,limit/Math.max(img.width,img.height)),out=makeCanvas(Math.max(1,Math.round(img.width*r)),Math.max(1,Math.round(img.height*r)));out.getContext('2d').drawImage(img,0,0,out.width,out.height);img.close();return out
}
async function setArtwork(file,where='window'){
 if(!['window','bleed','full','overlay'].includes(where))throw Error('Invalid placement');
 art=file?await decode(file,1600):null;crops={window:neutral(),bleed:neutral()};$('placement').value=where;placement()
}
const safe=fn=>async(...args)=>{try{await fn(...args)}catch(e){say(e.message)}};
function picker(id,cb){click(id,()=>{const f=document.createElement('input');f.type='file';f.accept=['load','loadCatalogue'].includes(id)?'.json':'image/png,image/webp,image/jpeg';f.onchange=safe(()=>cb(f.files[0]));f.click()})}
picker('upload',file=>setArtwork(file,$('placement').value));click('clearArt',()=>setArtwork(null));
picker('uploadMask',async file=>{const img=await decode(file,640),c=custom.getContext('2d');c.fillStyle='black';c.fillRect(0,0,240,320);c.drawImage(img,0,0,240,320);mask()});
window.ondragover=e=>e.preventDefault();window.ondrop=safe(e=>{e.preventDefault();return receive(e.dataTransfer.files[0])});
function download(blob,name){const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='PvM-'+name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)}
click('png',()=>{if(dirty){cancelAnimationFrame(dirty);draw()}const c=makeCanvas(600,800),t=c.getContext('2d'),rear=Math.cos(y*Math.PI/180)<0;t.drawImage(rear?back:base,0,0);if(!rear&&!preview&&!painting)t.drawImage(fx,0,0,600,800);c.toBlob(blob=>download(blob,rear?'back.png':'front.png'))});

// Snapshot the layers before yielding, so edits cannot alter a partial GIF.
async function exportGif(progress=()=>{}){
 if(dirty){cancelAnimationFrame(dirty);draw()}
 const f=finish();
 if(!f.palette.length||(!f.foil&&!f.glare&&!f.relief))throw Error('Choose a visible foil finish first.');
 function copyLayer(c){const out=layer();out.getContext('2d').drawImage(c,0,0);return out}
 f.alpha=copyLayer(f.alpha);f.texture=copyLayer(f.texture);
 const face=base,overlay=layer(),g=overlay.getContext('2d');
 const w=360,h=480,card=makeCanvas(w,h),out=card.getContext('2d',{willReadFrequently:true});
 const duration=period(),count=duration===4800?48:36;
 function pixels(i){
  window.PvMFinish.paint(g,f,0,0,Math.sin(2*Math.PI*i/count));
  out.fillStyle='#10121c';out.fillRect(0,0,w,h);
  out.drawImage(face,0,0,w,h);out.drawImage(overlay,0,0,w,h);
  return out.getImageData(0,0,w,h).data;
 }
 const writer=window.PvMGif.writer(w,h,[0,1,2,-1,-2].map(n=>pixels(n*count/12)));
 const time=i=>Math.round(i*duration/count/10);
 for(let i=0;i<count;i++){
  writer.add(pixels(i),time(i+1)-time(i));
  progress(i+1,count);
  await new Promise(resolve=>setTimeout(resolve,0));
 }
 return new Blob(writer.finish(),{type:'image/gif'});
}
click('gif',safe(async()=>{
 const button=$('gif');button.disabled=true;
 try{
  button.textContent='Preparing…';
  const blob=await exportGif((i,n)=>{button.textContent=Math.round(100*i/n)+'%'});
  download(blob,'shimmer.gif');
 }finally{button.disabled=false;button.textContent='Export GIF'}
}));

// Project snapshots are self-contained. No external URLs or executable data are imported.
const options=['loop','frame','preset','mode','motion','fps','placement',...ranges.filter(id=>!Object.hasOwn(neutral(),id))];
function snapshot(){return {version:2,border:$('border').value,borderImage:$('border').value==='custom'?imported.toDataURL():undefined,crops:structuredClone(crops),reverse:reverseArt?.toDataURL(),fields:get(),options:Object.fromEntries(options.map(id=>[id,$(id).value])),art:art?.toDataURL(),mask:mode()==='brush'?painted.toDataURL():mode()==='custom'?custom.toDataURL():null}}
click('save',()=>{download(new Blob([JSON.stringify(snapshot())],{type:'application/json'}),'project.json')});
async function readImage(data){if(!data)return null;if(!/^data:image\/png;base64,[A-Za-z0-9+/=]+$/.test(data))throw Error('Invalid project image');return decode(await (await fetch(data)).blob(),1600)}
picker('load',async file=>{
 if(file.size>24000000)throw Error('Project exceeds 24 MB');
 const data=JSON.parse(await file.text());
 if(['pvm-web-1','pvm-design-1'].includes(data.format))throw Error('Open the editable project JSON here. Use web files in the binder.');
 if([1,2].includes(data.version)){
 if(data.version===1)data.options.frame='Prismatic';
 const fields=validate(data.fields),o={loop:'once',depth:'0',...data.options};
 if(!Number.isFinite(+o.depth)||+o.depth<0||+o.depth>100)throw Error('Invalid relief depth');
 for(const id of options)if(!ranges.includes(id)&&![...$(id).options].some(opt=>opt.value===o[id]))throw Error('Unknown option: '+id);
 const img=await readImage(data.art),map=await readImage(data.mask);
 const rev=await readImage(data.reverse);
 const border=data.border??'classic';
 if(!['classic','runed','custom'].includes(border))throw Error('Invalid border');
 if(border==='custom'){
  const frame=await readImage(data.borderImage);
  if(!frame)throw Error('Missing border artwork');
  checkBorder(frame);imported=frame;$('customBorder').disabled=false;
 }
 $('border').value=border;
 reverseArt=rev;art=img;crops={window:neutral(),bleed:neutral()};
 for(const [side,v] of Object.entries(crops))for(const id of Object.keys(v)){
 const n=data.crops?.[side]?.[id];if(Number.isFinite(n))v[id]=clamp(n,+$(id).min,+$(id).max)}
 for(const id of options){$(id).value=o[id];if(ranges.includes(id))$(id).previousElementSibling.value=$(id).value}
 for(const layer of [painted,custom]){const c=layer.getContext('2d');c.clearRect(0,0,240,320);if(map)c.drawImage(map,0,0,240,320)}
 edit(false);setPreview(false);set({...sample,...fields});highlight();flat();placement();pattern();mask();replay()
 }else set(data);sync();say('Loaded')
});
function layout(key){
 if(!['window','bleed','full','overlay'].includes(key))throw Error('Unknown layout');
 $('placement').value=key;placement();flat()
}
click('windowBtn',()=>layout('window'));click('bleedBtn',()=>layout('bleed'));click('loadTop',()=>$('load').click())
for(const [id,title,start,min,max] of [['panX','Horizontal focus',50,0,100],['panY','Vertical focus',50,0,100],['scaleArt','Magnification (%)',100,100,250]]){
 range('crop',id,title,start,min,max);$(id).oninput=()=>{crops[layoutName()][id]=num(id);$(id).previousElementSibling.value=num(id);redraw()}
}
click('resetCrop',()=>{crops[layoutName()]=neutral();placement()});
const tierButtons=new Map();
function highlight(){$('prismTools').hidden=$('frame').value!=='Prismatic';for(const [key,b] of tierButtons)b.setAttribute('aria-pressed',key===$('frame').value)}
function setFrame(key){
 if(!Object.hasOwn(palettes,key))throw Error('Unknown frame');
 const [,,color,rarity,preset,foil]=palettes[key];
 $('frame').value=key;$('preset').value=preset;$('foil').value=foil;$('foil').previousElementSibling.value=foil;
 highlight();set({material:key==='Prismatic'?'Elder God':key,rarity});pattern();redraw();replay()
}
for(const [key,pal] of Object.entries(palettes)){
 const b=document.createElement('button');b.style.setProperty('--ink',pal[1]);b.textContent=key;b.onclick=()=>setFrame(key);tierButtons.set(key,b);$('tiers').append(b)
}
$('frame').value='Prismatic';highlight()
async function setBack(file){
 if(!file)reverseArt=null;
 else{const im=await decode(file,1200);reverseArt=makeCanvas(600,800);cover(reverseArt.getContext('2d'),im,0,0,600,800)}
 redraw()
}
function showBack(){flat();flipped=true;y=ty=180;pose()}
picker('backImage',async file=>{await setBack(file);showBack()});
click('defaultBack',()=>{setBack(null);showBack()})
async function receive(file){
 if(!file)return;
 if(Math.cos(y*Math.PI/180)<0){await setBack(file);say('Back updated')}
 else{await setArtwork(file,crops[layoutName()]?layoutName():'window');say('Front updated · Switch between Framed and Full art')}
}
document.addEventListener('paste',safe(async e=>{
 const item=Array.from(e.clipboardData?.items||[]).find(i=>i.kind==='file'&&i.type.startsWith('image/'));
 if(!item)return;
 e.preventDefault();await receive(item.getAsFile())
}))
function compact(img,width,q=.91){
 const c=makeCanvas(width,width*4/3),g=c.getContext('2d');g.imageSmoothingQuality='high';g.drawImage(img,0,0,c.width,c.height);return c.toDataURL('image/webp',q)
}
function exportWeb(){
 if(dirty){cancelAnimationFrame(dirty);draw()}
 const mark=layer(),g=mark.getContext('2d');g.fillStyle='black';g.fillRect(0,0,240,320);g.drawImage(maskCanvas,0,0);
 return {format:'pvm-web-1',fields:get(),frame:$('frame').value,layout:layoutName(),
  front:compact(base,600,.94),thumb:compact(base,270),back:compact(back,450),
  finish:{preset:$('preset').value,colors:[...colors[$('preset').value]],foil:num('foil'),glare:num('glare'),etch:num('etch'),sparkle:num('sparkle'),mask:mark.toDataURL(),texture:webTexture(base)}}
}
click('web',()=>{const card=exportWeb();download(new Blob([JSON.stringify(card)],{type:'application/json'}),(D.number+'-'+card.frame+'-'+card.layout).replace(/[^a-z0-9-]/gi,'-')+'.web.json');say('Web card exported · Open it in the binder')})

let catalogue;
async function lookupDesign(){
 if(!catalogue){
  if(location.protocol==='file:')throw Error('Choose base-set.json using Load catalogue first.');
  const response=await fetch('../data/base-set.json');
  if(!response.ok)throw Error('Catalogue unavailable');
  catalogue=await response.json();
 }
 const number=Number($('lookupNumber').value), material=$('frame').value;
 const match=Object.entries(catalogue.designs).find(([,d])=>
   d.material===material&&(d.slot===number||d.number===number));
 if(!match)throw Error('Choose a matching set number or a slot in this material.');
 const [designId,d]=match;
 return {...d,designId,title:d.title||catalogue.encounters[d.encounter_ids[0]]};
}
picker('loadCatalogue',async file=>{
 if(!file)return;
 const data=JSON.parse(await file.text());
 if(!data.designs||!data.encounters)throw Error('Choose data/base-set.json');
 catalogue=data;say('Catalogue loaded');
});
click('lookup',safe(async()=>{
 const d=await lookupDesign();
 const [symbol,type]=({Spades:['♠','Melee'],Diamonds:['♦','Ranged'],Hearts:['♥','Magic'],
   Clubs:['♣','Necro'],Wildcard:['✦','Wild']})[d.suit];
 set({title:d.title,number:d.number+'/260',rank:d.rank,suit:d.suit,symbol,type,
   badge:d.rank==='Joker'?'JKR':d.rank.length>2?d.rank[0]:d.rank,
   flavour:d.flavour,subtitle:'',points:'',edition:'Base set'});
 say('Loaded '+d.designId+' · '+d.title);
}));
function exportDesign(design){
 if(!design||design.material!==$('frame').value||D.rank!==design.rank||D.suit!==design.suit||
    Number(D.number.split('/')[0])!==design.number)throw Error('Load the matching card number and frame first.');
 if(!['window','bleed'].includes(layoutName()))throw Error('Neutral exports require framed or full art. Scans may contain personal data.');
 const fields=get();
 for(const key of ['collector','event','timestamp','source'])delete fields[key];
 const neutral=renderFace(fields);
 const card=exportWeb();
 if(num('depth'))card.finish.texture=webTexture(neutral);
 if(mode()==='auto-luma'){
  try{
   sourceCtx.drawImage(neutral,0,0,240,320);mask();
   card.finish.mask=maskCanvas.toDataURL();
  }finally{sourceCtx.drawImage(base,0,0,240,320);mask()}
 }
 return {...card,format:'pvm-design-1',designId:design.designId,fields,
  front:compact(neutral,600,.94),thumb:compact(neutral,270)};
}
click('design',safe(async()=>{
 const card=exportDesign(await lookupDesign());
 download(new Blob([JSON.stringify(card)],{type:'application/json'}),card.designId+'.design.json');
 say('Neutral design exported');
}));

pattern();draw();mask();sync();placement();
window.PvMCard=Object.freeze({get,set,onChange,bind,setArtwork,setBack,setFrame,selectBorder,setBorderImage,layout,snapshot,exportGif,exportWeb,lookupDesign,exportDesign});
window.addEventListener('pvm:set',e=>{try{set(e.detail)}catch(err){say(err.message)}});
if(window.PVM_CARD)set(window.PVM_CARD);
window.dispatchEvent(new CustomEvent('pvm:ready',{detail:window.PvMCard}));
})();
