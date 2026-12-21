const $=k=>document.getElementById(k);
// Generate the six demo designs once. Real cards arrive via Export web.
function makeSamples(){
  const {front,back,makeCanvas}=window.PvMRender;
  const mask=makeCanvas(180,240),g=mask.getContext('2d');
  g.fillStyle='white';g.fillRect(0,0,180,240);g.fillStyle='black';g.fillRect(10,171,160,52);
  const texture=makeCanvas(180,240);
  const reverse=back({back:'Clan edition'}).toDataURL('image/webp',.88);
  return Object.entries(window.PvMFrames).map(([frame,p],i)=>{
    const wild=i===5;
    const fields={title:'Amascut, the Devourer',subtitle:'The Devourer',
      rank:wild?'Joker':'Ace',badge:wild?'JKR':'A',symbol:wild?'✦':'♣',
      type:wild?'WILD':'NECRO',emblem:'⚔',suit:wild?'Wildcard':'Clubs',points:'',
      material:wild?'Elder God':frame,rarity:p[3],number:(wild?278:i*52+4)+'/260',
      edition:'Demo',collector:'Noir',source:'The Devourer (P7)',event:'Winter Clan League',
      timestamp:'21 Dec 2026 • 19:42 UTC',flavour:'“Which corner is Het?”',back:'Clan edition'};
    const canvas=front(fields,frame);
    const small=makeCanvas(270,360);small.getContext('2d').drawImage(canvas,0,0,270,360);
    return {format:'pvm-web-1',frame,layout:'window',fields,back:reverse,
      front:canvas.toDataURL('image/webp',.94),thumb:small.toDataURL('image/webp',.9),
      finish:{colors:p.slice(0,3),preset:p[4],foil:p[5],glare:50,mask:mask.toDataURL(),texture:texture.toDataURL()}};
  });
}
const samples=makeSamples();
let cards=[],view;
function display(){
 const n=Number($('count').value);$('binder').classList.toggle('nine',n===9);
 const page=cards.length?cards.slice(0,n):Array.from({length:n},(_,i)=>samples[i%samples.length]);
 if(page.length===1&&page[0].format==='pvm-design-1'){
   const design=page[0];
   const copies=['Noir','Ash'].map((collector,i)=>({collector,designId:design.designId,
     event:i?'Summer League':'Winter League',source:'Preview',timestamp:i?'14 Jun · 08:15 UTC':'21 Dec · 19:42 UTC'}));
   view=PvMBinder.mount($('binder'),[design,design],{lite:$('lite').checked,copies});
   $('msg').textContent='One shared design · Two sample collectors · Preview only';
   return;
 }
 view=PvMBinder.mount($('binder'),page,{lite:$('lite').checked});
 $('msg').textContent=cards.length?'Showing '+page.length+' of '+cards.length+' selected cards':'Demo · Six sample frames repeated to preview '+n+' slots'
}
$('count').onchange=display;$('lite').onchange=()=>view.setLite($('lite').checked);
$('sample').onclick=()=>{cards=[];display()};$('load').onclick=()=>$('files').click();
async function openFiles(files){
 try{
 if(!files.length)return;
 if(files.length>18)throw Error('Choose up to 18 web cards.');
 const next=[];for(const f of files){if(f.size>8000000)throw Error('Choose a design or web card under 8 MB.');next.push(PvMBinder.validate(JSON.parse(await f.text())))}
 cards=next;display()
 }catch(e){$('msg').textContent=e.message}
}
$('files').onchange=()=>{openFiles(Array.from($('files').files));$('files').value=''};
window.ondragover=e=>e.preventDefault();window.ondrop=e=>{e.preventDefault();openFiles([...e.dataTransfer.files])};display()
