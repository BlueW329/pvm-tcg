// Offline GIF89a writer. One median-cut palette for the loop prevents frame flicker.
(()=>{
'use strict';
const key=(p,i)=>(p[i]>>3)<<10|(p[i+1]>>3)<<5|p[i+2]>>3;
function palette(samples){
 const counts=new Uint32Array(32768);
 for(const p of samples)for(let i=0;i<p.length;i+=4)counts[key(p,i)]++;
 const points=[];
 counts.forEach((n,k)=>{if(n)points.push([(k>>10)*8+4,((k>>5)&31)*8+4,(k&31)*8+4,n])});
 function box(list){
  let axis=0,range=-1,weight=0;
  for(const p of list)weight+=p[3];
  for(let i=0;i<3;i++){
   let lo=256,hi=0;
   for(const p of list){lo=Math.min(lo,p[i]);hi=Math.max(hi,p[i])}
   if(hi-lo>range){range=hi-lo;axis=i}
  }
  return {list,axis,weight,score:range*Math.sqrt(weight)};
 }
 const boxes=[box(points)];
 while(boxes.length<256){
  const best=boxes.reduce((a,b)=>a.score>b.score?a:b);
  if(!best.score)break;
  const {list,axis,weight}=best;
  list.sort((a,b)=>a[axis]-b[axis]);
  let sum=0,n=0;
  while(n<list.length-1&&sum<weight/2)sum+=list[n++][3];
  boxes.splice(boxes.indexOf(best),1,box(list.slice(0,n)),box(list.slice(n)));
 }
 const rgb=new Uint8Array(768);
 boxes.forEach(({list,weight},j)=>{
  for(let c=0;c<3;c++)rgb[j*3+c]=Math.round(list.reduce((s,p)=>s+p[c]*p[3],0)/weight);
 });
 const cache=new Int16Array(32768).fill(-1);
 function index(p,i){
  const k=key(p,i);
  if(cache[k]>=0)return cache[k];
  let nearest=0,min=Infinity;
  for(let j=0;j<boxes.length;j++){
   const d=2*(p[i]-rgb[j*3])**2+3*(p[i+1]-rgb[j*3+1])**2+(p[i+2]-rgb[j*3+2])**2;
   if(d<min){nearest=j;min=d}
  }
  return cache[k]=nearest;
 }
 return {rgb,index};
}
function writer(width,height,samples){
 const {rgb,index}=palette(samples),parts=[];
 const word=n=>[n&255,n>>8];
 const ascii=s=>Array.from(s,c=>c.charCodeAt(0));
 const push=(...bytes)=>parts.push(Uint8Array.from(bytes));
 push(...ascii('GIF89a'),...word(width),...word(height),247,0,0,...rgb,
      33,255,11,...ascii('NETSCAPE2.0'),3,1,0,0,0);
 function add(p,delay){
  if(p.length!==width*height*4)throw Error('Incorrect GIF frame size');
  push(33,249,4,4,...word(delay),0,0,44,0,0,0,0,...word(width),...word(height),0,8);
  const codes=new Map(),data=[];
  let bits=9,next=258,buffer=0,used=0;
  function emit(code){
   buffer|=code<<used;used+=bits;
   while(used>=8){data.push(buffer&255);buffer>>>=8;used-=8}
   // The decoder learns each new dictionary entry one code later.
   if(next===(1<<bits)&&bits<12)bits++;
  }
  emit(256);
  let prefix=index(p,0);
  for(let i=4;i<p.length;i+=4){
   const pixel=index(p,i),pair=prefix*256+pixel,found=codes.get(pair);
   if(found!==undefined){prefix=found;continue}
   emit(prefix);
   if(next<4096)codes.set(pair,next++);
   else{emit(256);codes.clear();bits=9;next=258}
   prefix=pixel;
  }
  emit(prefix);emit(257);
  if(used)data.push(buffer&255);
  const bytes=new Uint8Array(data.length+Math.ceil(data.length/255)+1);
  for(let i=0,j=0;i<data.length;i+=255){
   const size=Math.min(255,data.length-i);
   bytes[j++]=size;bytes.set(data.slice(i,i+size),j);j+=size;
  }
  parts.push(bytes);
 }
 return {add,finish(){push(59);return parts}};
}
window.PvMGif={writer};
})();
