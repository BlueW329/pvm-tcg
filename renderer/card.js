(()=>{'use strict';
const palettes=window.PvMFrames;
function cropArt(c,img,x,y,w,h,mode,crops){
 const opts=crops[mode],k=Math.max(w/img.width,h/img.height)*opts.scaleArt/100;
 c.save();c.beginPath();c.rect(x,y,w,h);c.clip();c.drawImage(img,x+(w-img.width*k)*opts.panX/100,y+(h-img.height*k)*opts.panY/100,img.width*k,img.height*k);c.restore();
}
function cover(c,img,x,y,w,h){const s=Math.max(w/img.width,h/img.height);c.save();c.beginPath();c.rect(x,y,w,h);c.clip();c.drawImage(img,x+(w-img.width*s)/2,y+(h-img.height*s)/2,img.width*s,img.height*s);c.restore()}
      function makeCanvas(w, h) {
        const c = document.createElement('canvas');
        c.width = w;
        c.height = h;
        return c;
      }
      function front(D,frame,layout='window',art=null,crops={window:{panX:50,panY:50,scaleArt:100},bleed:{panX:50,panY:50,scaleArt:100}}) {
        const w = 600, h = 800;
        const c = makeCanvas(w, h);
        const ctx = c.getContext('2d');

        // Outer Prismatic Metallic Border
        const theme=palettes[frame],rainbow=frame==='Prismatic';
        const borderGrad = ctx.createLinearGradient(0, 0, w, h);
        borderGrad.addColorStop(0, '#f472b6');
        borderGrad.addColorStop(0.22, '#fde047');
        borderGrad.addColorStop(0.45, '#34d399');
        borderGrad.addColorStop(0.7, '#38bdf8');
        borderGrad.addColorStop(1, '#c084fc');
        const metal=ctx.createLinearGradient(0,0,490,800);
        [0,.16,.34,.53,.74,.91,1].forEach((v,i)=>metal.addColorStop(v,theme[[0,1,2,1,0,1,2][i]]));
        ctx.fillStyle = rainbow?borderGrad:metal;
        ctx.fillRect(0, 0, w, h);

        // Dark Obsidian Inner Body
        ctx.fillStyle = '#0d0e17';
        ctx.beginPath();
        ctx.roundRect(14, 14, w - 28, h - 28, 20);
        ctx.fill();

        // Ornate Rune Side Rails
        ctx.strokeStyle = rainbow?borderGrad:metal;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.roundRect(22, 22, w - 44, h - 44, 14);
        ctx.stroke();

        // Top Header Banner
        ctx.fillStyle = '#161426';
        ctx.beginPath();
        ctx.roundRect(34, 34, w - 68, 76, 12);
        ctx.fill();
        ctx.strokeStyle = 'rgba(250, 204, 21, 0.45)';
        ctx.lineWidth = 1.5;
        ctx.stroke();

        // Left JOKER Emblem
        ctx.fillStyle = theme[0];
        ctx.beginPath();
        ctx.roundRect(42, 42, 36, 60, 8);
        ctx.fill();
        ctx.strokeStyle = theme[1];
        ctx.stroke();
        ctx.fillStyle = '#fde047';
        ctx.font = 'bold 17px sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText(D.symbol, 60, 58, 30);
        ctx.fillStyle = '#ffffff';
        ctx.font = 'bold 10px Cinzel, serif';
        ctx.fillText(D.badge, 60, 82, 32);

        // Title Text
        ctx.fillStyle = '#f8fafc';
        ctx.font = '800 30px Cinzel, serif';
        ctx.textAlign = 'center';
        ctx.fillText(D.title, w / 2 + 4, 70, 384);

        // Subtitle Ribbon
        const subGrad = ctx.createLinearGradient(150, 80, 450, 80);
        subGrad.addColorStop(0, '#7e22ce');
        subGrad.addColorStop(0.5, '#0284c7');
        subGrad.addColorStop(1, '#db2777');
        ctx.fillStyle = rainbow?subGrad:theme[0];
        ctx.beginPath();
        ctx.roundRect(156, 80, 296, 22, 11);
        ctx.fill();
        ctx.fillStyle = '#ffffff';
        ctx.font = '700 11px Inter, sans-serif';
        ctx.fillText(D.subtitle, w / 2 + 4, 95, 284);

        // Right Corner Badge
        ctx.fillStyle = '#1e1b2e';
        ctx.beginPath();
        ctx.roundRect(w - 90, 42, 48, 60, 8);
        ctx.fill();
        ctx.strokeStyle = '#fbbf24';
        ctx.stroke();
        ctx.fillStyle = '#fde047';
        ctx.font = 'bold 20px sans-serif';
        ctx.fillText(D.emblem, w - 66, 68, 40);
        ctx.font = 'bold 9px Inter, sans-serif';
        ctx.fillText(D.type, w - 66, 90, 42);

        // ================= CENTRAL ART WINDOW (x:34, y:122, w:532, h:390) =================
        ctx.save();
        ctx.beginPath();
        ctx.roundRect(34, 122, 532, 390, 12);
        ctx.clip();

        if(art) cropArt(ctx,art,34,122,532,390,"window",crops);else {
        const vx = ctx.createRadialGradient(300, 315, 20, 300, 315, 310);
        vx.addColorStop(0, '#4ade80');
        vx.addColorStop(0.45, '#15803d');
        vx.addColorStop(1, '#052e16');
        ctx.fillStyle = vx;
        ctx.fillRect(34, 122, 532, 390);

        // Vortex Rings
        ctx.strokeStyle = 'rgba(134, 239, 172, 0.35)';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.ellipse(300, 315, 250, 150, 0, 0, Math.PI * 2);
        ctx.stroke();
        ctx.beginPath();
        ctx.ellipse(300, 315, 195, 115, 0, 0, Math.PI * 2);
        ctx.stroke();

        // Phase 7 Floating Sandstone Arena
        ctx.fillStyle = '#292524';
        ctx.beginPath();
        ctx.moveTo(118, 224); ctx.lineTo(482, 224); ctx.lineTo(526, 476); ctx.lineTo(74, 476);
        ctx.closePath();
        ctx.fill();

        const sand = ctx.createLinearGradient(0, 230, 0, 466);
        sand.addColorStop(0, '#d6b888');
        sand.addColorStop(1, '#8c6d46');
        ctx.fillStyle = sand;
        ctx.beginPath();
        ctx.moveTo(128, 232); ctx.lineTo(472, 232); ctx.lineTo(510, 464); ctx.lineTo(90, 464);
        ctx.closePath();
        ctx.fill();

        // Arena Floor Glyph
        ctx.strokeStyle = 'rgba(120, 53, 15, 0.5)';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.ellipse(300, 345, 125, 72, 0, 0, Math.PI * 2);
        ctx.stroke();

        // Amascut Silhouette
        ctx.save();
        ctx.translate(300, 220);
        ctx.fillStyle = '#111827';
        ctx.strokeStyle = '#facc15';
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.moveTo(-28, 18); ctx.lineTo(28, 18); ctx.lineTo(40, 95); ctx.lineTo(0, 82); ctx.lineTo(-40, 95);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();

        // Emerald Robe Center
        ctx.fillStyle = '#10b981';
        ctx.beginPath();
        ctx.moveTo(-14, 22); ctx.lineTo(14, 22); ctx.lineTo(8, 78); ctx.lineTo(-8, 78);
        ctx.closePath();
        ctx.fill();

        // Feline Head & Ears
        ctx.fillStyle = '#111827';
        ctx.beginPath();
        ctx.moveTo(-18, -26); ctx.lineTo(-12, -52); ctx.lineTo(-2, -28);
        ctx.moveTo(18, -26); ctx.lineTo(12, -52); ctx.lineTo(2, -28);
        ctx.fill();
        ctx.stroke();
        ctx.beginPath();
        ctx.ellipse(0, -14, 20, 22, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        // Glowing Emerald Eyes
        ctx.fillStyle = '#4ade80';
        ctx.beginPath();
        ctx.ellipse(-8, -16, 4.5, 2.5, 0, 0, Math.PI * 2);
        ctx.ellipse(8, -16, 4.5, 2.5, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();

        // Purple-Green Energy Orb
        const orb = ctx.createRadialGradient(300, 315, 6, 300, 315, 52);
        orb.addColorStop(0, '#bbf7d0');
        orb.addColorStop(0.4, '#a855f7');
        orb.addColorStop(1, 'rgba(88, 28, 135, 0)');
        ctx.fillStyle = orb;
        ctx.beginPath();
        ctx.arc(300, 315, 52, 0, Math.PI * 2);
        ctx.fill();

        // Left Player in Intercept Bubble
        ctx.save();
        ctx.translate(165, 405);
        ctx.fillStyle = '#166534';
        ctx.beginPath();
        ctx.roundRect(-14, -14, 28, 36, 8);
        ctx.fill();
        ctx.fillStyle = '#fcd34d';
        ctx.beginPath();
        ctx.arc(0, -28, 14, 0, Math.PI * 2);
        ctx.fill();
        const bub = ctx.createRadialGradient(-12, -16, 5, 0, -4, 54);
        bub.addColorStop(0, 'rgba(245, 208, 254, 0.55)');
        bub.addColorStop(0.7, 'rgba(168, 85, 247, 0.2)');
        bub.addColorStop(1, 'rgba(232, 121, 249, 0.85)');
        ctx.fillStyle = bub;
        ctx.beginPath();
        ctx.arc(0, -4, 54, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = '#f0abfc';
        ctx.lineWidth = 3;
        ctx.stroke();
        ctx.restore();

        // Purple Intercept Lightning Tether
        ctx.strokeStyle = '#e879f9';
        ctx.lineWidth = 6;
        ctx.beginPath();
        ctx.moveTo(218, 400); ctx.lineTo(270, 386); ctx.lineTo(310, 404); ctx.lineTo(360, 380); ctx.lineTo(410, 396);
        ctx.stroke();
        ctx.strokeStyle = '#ffffff';
        ctx.lineWidth = 2;
        ctx.stroke();

        // Right Blasted Knight in Crater
        ctx.save();
        ctx.translate(430, 405);
        const blast = ctx.createRadialGradient(0, 24, 4, 0, 24, 48);
        blast.addColorStop(0, '#fef08a');
        blast.addColorStop(0.5, '#f97316');
        blast.addColorStop(1, 'rgba(249,115,22,0)');
        ctx.fillStyle = blast;
        ctx.beginPath();
        ctx.ellipse(0, 24, 48, 18, 0, 0, Math.PI * 2);
        ctx.fill();

        ctx.rotate(0.24);
        ctx.fillStyle = '#475569';
        ctx.beginPath();
        ctx.roundRect(-14, -14, 28, 36, 6);
        ctx.fill();
        ctx.fillStyle = '#fed7aa';
        ctx.beginPath();
        ctx.arc(0, -28, 14, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();

        } ctx.restore(); // End Art Window clip

        // Art Window Frame Border
        ctx.strokeStyle = theme[1];
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.roundRect(34, 122, 532, 390, 12);
        ctx.stroke();

        // ================= MIDDLE PRISMATIC RIBBON =================
        const ribGrad = ctx.createLinearGradient(34, 524, 566, 524);
        ribGrad.addColorStop(0, '#c084fc');
        ribGrad.addColorStop(0.5, '#38bdf8');
        ribGrad.addColorStop(1, '#f472b6');
        ctx.fillStyle = rainbow?ribGrad:theme[1];
        ctx.beginPath();
        ctx.roundRect(34, 524, 532, 34, 17);
        ctx.fill();
        ctx.fillStyle = '#090a0f';
        ctx.font = '800 14px Inter, sans-serif';
        ctx.textAlign = 'center';
ctx.fillText([D.material,D.rarity,D.rank,D.points && D.points+' PTS'].filter(Boolean).join('   •   ').toUpperCase(),300,546,500);

        // ================= BOTTOM DARK METADATA & LORE BOX =================
        ctx.fillStyle = '#090a12';
        ctx.beginPath();
        ctx.roundRect(34, 570, 532, 176, 12);
        ctx.fill();
        ctx.strokeStyle = theme[2];
        ctx.lineWidth = 1.5;
        ctx.stroke();

        ctx.textAlign = 'left';
        ctx.font = '700 13px Inter, sans-serif';
        const rows=[['COLLECTOR',D.collector,'SOURCE',D.source],['EVENT',D.event,'SUIT',D.suit],['TIMESTAMP',D.timestamp,'CARD RANK',D.rank]];
        rows.forEach((r, idx) => {
          const y = 602 + idx * 26;
          ctx.fillStyle = '#fcd34d';
          ctx.fillText(r[0], 54, y);
          ctx.fillStyle = '#e2e8f0';
          if(r[1]!=null)ctx.fillText('• ' + r[1], 144, y, 166);
          ctx.fillStyle = '#fcd34d';
          ctx.fillText(r[2], 324, y);
          ctx.fillStyle = '#e2e8f0';
          if(r[3]!=null)ctx.fillText('• ' + r[3], 416, y, 133);
        });

        // Divider + Flavor Quote
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.12)';
        ctx.beginPath();
        ctx.moveTo(54, 676); ctx.lineTo(546, 676);
        ctx.stroke();

        ctx.textAlign = 'center';
        ctx.fillStyle = '#cbd5e1';
        ctx.font = 'italic 15px Georgia, serif';
const words=D.flavour.split(/\s+/);let lines=[''];
for(const word of words){
  let i=lines.length-1;
  if(lines[i] && ctx.measureText(lines[i]+' '+word).width>490 && i<2)lines.push(word);
  else lines[i]+=(lines[i]?' ':'')+word;
}
lines.forEach((line,i)=>ctx.fillText(line,300,715+(i-(lines.length-1)/2)*18,492));

        // Footer
        ctx.fillStyle = '#94a3b8';
        ctx.font = '600 11px Inter, sans-serif';
        ctx.textAlign = 'left';
ctx.fillText('PvM TCG • '+D.edition.toUpperCase(),40,770,350);
        ctx.textAlign = 'right';
        ctx.fillStyle = '#fde68a';
ctx.fillText('CARD '+D.number,560,770,150);

        // Edge-to-edge version uses the same original, with its own focal point.
        if(layout==='bleed'){
          const result=makeCanvas(600,800),g=result.getContext('2d');
          g.fillStyle='#10101a';g.fillRect(0,0,600,800);
          if(art)cropArt(g,art,0,0,600,800,'bleed',crops);else g.drawImage(c,145,124,290,386,0,0,600,800);
          const shade=g.createLinearGradient(0,0,0,800);
          [0,.25,.5,.75,1].forEach((u,i)=>shade.addColorStop(u,['#050510ed','#05051000','#05051000','#050510e9','#050510fc'][i]));
          g.fillStyle=shade;g.fillRect(0,0,600,800);
          g.strokeStyle=rainbow?borderGrad:metal;g.lineWidth=7;g.beginPath();g.roundRect(6,6,588,788,20);g.stroke();
          g.drawImage(c,40,40,40,64,24,24,40,64);
          g.fillStyle=theme[1];g.font='bold 34px Georgia';g.textAlign='center';g.fillText(D.title,322,55,477);
          g.font='bold 13px sans-serif';g.fillStyle='white';g.fillText(D.subtitle,322,79,470);
          g.drawImage(c,32,522,536,40,32,522,536,40);
          g.drawImage(c,32,566,536,184,32,566,536,184);
          g.font='bold 12px sans-serif';g.textAlign='left';g.fillText('PvM TCG • '+D.edition,36,772,360);g.textAlign='right';g.fillText('CARD '+D.number,564,772,150);
          return result
        }
        return c;
      }

      function back(D) {
        const w = 600, h = 800;
        const c = makeCanvas(w, h);
        const ctx = c.getContext('2d');

        const bg = ctx.createRadialGradient(300, 400, 40, 300, 400, 440);
        bg.addColorStop(0, '#2e1065');
        bg.addColorStop(0.55, '#0f111c');
        bg.addColorStop(1, '#07080d');
        ctx.fillStyle = bg;
        ctx.fillRect(0, 0, w, h);

        // Ornate Gold Frame
        ctx.strokeStyle = '#eab308';
        ctx.lineWidth = 6;
        ctx.beginPath();
        ctx.roundRect(22, 22, w - 44, h - 44, 20);
        ctx.stroke();

        ctx.strokeStyle = 'rgba(168, 85, 247, 0.5)';
        ctx.lineWidth = 2;
        ctx.setLineDash([10, 8]);
        ctx.beginPath();
        ctx.roundRect(38, 38, w - 76, h - 76, 14);
        ctx.stroke();
        ctx.setLineDash([]);

        // Concentric Rune Circles
        ctx.strokeStyle = 'rgba(250, 204, 21, 0.65)';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.arc(300, 400, 175, 0, Math.PI * 2);
        ctx.stroke();

        ctx.strokeStyle = 'rgba(56, 189, 248, 0.45)';
        ctx.setLineDash([16, 10]);
        ctx.beginPath();
        ctx.arc(300, 400, 145, 0, Math.PI * 2);
        ctx.stroke();
        ctx.setLineDash([]);

        // Center Crest
        ctx.fillStyle = '#111322';
        ctx.strokeStyle = '#facc15';
        ctx.lineWidth = 4;
        ctx.beginPath();
        ctx.arc(300, 400, 105, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        ctx.fillStyle = '#fde047';
        ctx.font = '800 44px Cinzel, serif';
        ctx.textAlign = 'center';
        ctx.fillText('PvM', 300, 392);
        ctx.fillStyle = '#f8fafc';
        ctx.font = '700 28px Cinzel, serif';
        ctx.fillText('TCG', 300, 430);
        ctx.fillStyle = '#c084fc';
        ctx.font = '700 13px Inter, sans-serif';
        ctx.fillText(D.back, 300, 460, 252);

        // Corner Suits
        ctx.font = '38px serif';
        ctx.fillStyle = '#fde047'; ctx.fillText('♠', 76, 98);
        ctx.fillStyle = '#f472b6'; ctx.fillText('♥', w - 76, 98);
        ctx.fillStyle = '#38bdf8'; ctx.fillText('♦', 76, h - 68);
        ctx.fillStyle = '#fde047'; ctx.fillText('♣', w - 76, h - 68);

        return c;
      }
      

// The frame is independent of the card's material, catalogue key and owner.
function runedFrame(){
 const image=makeCanvas(600,800),g=image.getContext('2d');
 const foil=g.createLinearGradient(0,0,320,500);
 for(let i=0;i<=24;i++)foil.addColorStop(i/24,['#fff3c8','#f091c9','#ad93fa','#b1ffff','#82afeb','#fff'][i%6]);
 const metal=g.createLinearGradient(0,0,600,0);
 ['#202439','#573766','#191729','#283145','#16182b','#37305c','#151429'].forEach((v,i)=>metal.addColorStop(i/6,v));
 function plate(path,fill=metal,width=2){
  const p=new Path2D(path);
  g.fillStyle=fill;g.fill(p);g.strokeStyle='#09091b';g.lineWidth=width+4;g.stroke(p);
  g.strokeStyle=foil;g.lineWidth=width;g.stroke(p);
 }
 function jewel(x,y,r){
  g.save();g.translate(x,y);
  plate('M0 '+(-r)+' L'+r+' 0 0 '+r+' '+(-r)+' 0Z','#292044',3);
  g.scale(r*.73,r*.73);
  for(const color of ['#97fbff','#ad7aff','#ffacdf','#ffeab7']){
   g.fillStyle=color;g.beginPath();g.moveTo(0,0);g.lineTo(1,0);g.lineTo(0,1);g.fill();g.rotate(Math.PI/2);
  }
  g.restore();
 }
 plate('M20 20H580V780H20Z M46 46V756H554V46Z',metal,5);
 plate('M46 550H554V772H46Z','#151623');
 plate('M60 587H540V752H60Z');
 plate('M67 605L79 591H521L533 605V733L521 746H79L67 733Z','#161927',1);
 plate('M49 42Q300 17 551 42V112Q300 74 49 112Z');
 plate('M135 111Q300 73 465 111L449 136Q300 103 151 136Z','#3c3254');
 plate('M59 46H105V215L82 240L59 215Z');
 plate('M477 46H540V118L508 139L477 118Z');
 plate('M19 560L34 545H566L581 560L566 575H34Z');
 plate('M111 560L129 539H471L489 560L471 581H129Z','#54426b',4);
 g.textAlign='center';g.font='bold 20px Georgia';g.fillStyle='#ffefd7';
 g.fillText('PRISMATIC TIER • SECRET RARE',300,567,316);
 g.font='bold 11px Georgia';g.fillText('PvM TCG • PRISMATIC EDITION',196,770);
 g.fillStyle=foil;g.fillRect(106,700,160,1);g.fillRect(334,700,160,1);
 g.font='bold 12px Georgia';g.fillText('PvM TCG',300,704);
 for(const x of [33,567]){
  g.font='16px serif';g.fillStyle='#ffd598';g.shadowBlur=6;g.shadowColor='#ff6296';
  for(let i=0;i<30;i++)if(i!==14&&i!==20)g.fillText('ᚠᛟᚱᚷᛞᛗᛉᚢ'[i%8],x,72+i*23);
  g.shadowBlur=0;
  for(const y of [34,400,766])jewel(x,y,21);
 }
 for(const y of [28,530,594,759])jewel(300,y,14);
 jewel(82,64,23);
 return image;
}
function runedFront(D,layout,art,crops,border){
 const out=makeCanvas(600,800),g=out.getContext('2d');
 g.fillStyle='#0c0d19';g.fillRect(0,0,600,800);
 g.save();g.beginPath();g.rect(40,74,520,484);g.clip();
 if(art){
  if(layout==='bleed')cropArt(g,art,0,0,600,800,layout,crops);
  else cropArt(g,art,40,74,520,484,layout,crops);
 }else g.drawImage(front(D,'Prismatic'),36,124,528,386,40,74,520,484);
 g.restore();
 g.drawImage(border,0,0,600,800);
 function label(value,x,y,width,size,align='center',color='#fff1db',style='bold'){
  if(value==null)return;
  g.font=style+' '+size+'px Georgia, serif';g.textAlign=align;
  g.fillStyle=color;g.shadowColor='#050414';g.shadowBlur=3;g.fillText(value,x,y,width);
 }
 label(D.title,300,82,311,31);
 label(D.subtitle,300,110,220,12);
 const rank=Array.from(D.rank||D.badge||'').slice(0,8);
 rank.forEach((v,i)=>label(v.toUpperCase(),82,151+(i-(rank.length-1)/2)*Math.min(24,118/rank.length),28,22));
 label(D.emblem,508,86,44,31);label(D.type,508,111,46,12);
 label([D.symbol,D.badge].join(' '),65,565,65,13);
 label(D.points?D.points+' PTS':D.type,536,565,65,13);
 g.fillStyle="#161927";g.fillRect(69,588,462,82);
 // Keep the binder's provenance baselines fixed on neutral exports.
 [['COLLECTOR',D.collector,'SOURCE',D.source],['EVENT',D.event,'SUIT',D.suit],['TIMESTAMP',D.timestamp,'CARD RANK',D.rank]].forEach(([a,b,c,d],i)=>{
  const y=602+i*26;
  label(a,72,y,66,11,'left','#e4c898');label(b==null?null:'• '+b,144,y,166,13,'left');
  label(c,324,y,82,11,'left','#e4c898');label(d==null?null:'• '+d,416,y,112,13,'left');
 });
 label(D.flavour,300,735,434,14,'center','#fff3df','italic');
 label('CARD '+D.number,471,770,109,12);
 return out;
}
window.PvMRender={runedFrame,runedFront,front,back,makeCanvas,cover};
})();
