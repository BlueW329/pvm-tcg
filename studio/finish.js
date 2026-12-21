// Original procedural foil patterns. All expensive operations run on edits only.
(()=>{
'use strict';
const colors={
 'Classic · Starlight':['#8cafff','#fff2c2','#f4beff','#87fff0'],
 'Classic · Galaxy swirl':['#5d6eff','#97fcff','#fff6c4','#e995ff'],
 'Modern · Double star':['#82ebff','#fffbe1','#ffc2ef','#acf5ff'],
 'Modern · Etched full art':['#67ffed','#a9aeff','#ff9bae','#ffed95','#a9ffce'],
 'Modern · Confetti':['#e776ff','#93caff','#89ffbd','#ffde73','#ff94ae']
};
function pattern(t,name,etch,sparkle,rand){
 if(!Object.hasOwn(colors,name))return false;
 const inks=colors[name];
 t.save();
 function star(x,y,r){
  t.beginPath();
  for(let j=0;j<8;j++){
   const angle=j*Math.PI/4,d=j%2?r*.23:r;
   t.lineTo(x+Math.cos(angle)*d,y+Math.sin(angle)*d*1.35);
  }
  t.closePath();t.fill();
 }
 if(name.endsWith('Etched full art')){
  for(let j=-15;j<96;j++){
   t.lineWidth=.85;t.globalAlpha=etch/110;
   t.strokeStyle=j%2?'#ffffff':'#261049';t.beginPath();
   for(let x=0;x<=242;x+=2){
    const y=4*j+17*Math.sin(x/34+j*.12)+9*Math.sin(x/17-j*.09);
    t.lineTo(x,y);
   }
   t.stroke();
  }
 }
 for(let i=0;i<sparkle*4;i++){
  const x=rand()*240,y=rand()*320,r=.65+rand()**3*5;
  t.fillStyle=inks[i%inks.length];t.globalAlpha=.35+rand()*.65;
  if(name.endsWith('Galaxy swirl')){
   const a=i*.23,d=i%72*.49;
   t.beginPath();t.arc(i<72?155+Math.cos(a)*d:x,i<72?114+Math.sin(a)*d:y,i<72?1.4:r*.69,0,Math.PI*2);t.fill();
  }else if(name.endsWith('Confetti')){
   t.save();t.translate(x,y);t.rotate(rand()*Math.PI);t.fillRect(-r,-r/2,r*2,r);t.restore();
  }else{
   star(x,y,r);
   if(name.endsWith('Double star'))star(x+r*1.14,y-r*.87,r*.55);
  }
 }
 t.restore();return true;
}
// Two opposing grazing lights from a luminance height field. Blend at runtime.
function relief(context,layer,depth){
 if(!depth)return null;
 const w=240,h=320,p=context.getImageData(0,0,w,h).data;
 const height=new Float32Array(w*h);
 for(let i=0;i<height.length;i++)height[i]=.21*p[i*4]+.72*p[i*4+1]+.07*p[i*4+2];
 return [-1,1].map(side=>{
  const canvas=layer(),g=canvas.getContext('2d'),im=g.createImageData(w,h);
  for(let y=1;y<h-1;y++)for(let x=1;x<w-1;x++){
   const i=y*w+x;
   const slope=(height[i-1]-height[i+1])*.65+(height[i-w]-height[i+w])*.85;
   const tone=side*slope>0?255:0;
   im.data.fill(tone,i*4,i*4+3);
   im.data[i*4+3]=Math.min(218,Math.abs(slope)*2.1)*depth/100;
  }
  g.putImageData(im,0,0);return canvas;
 });
}
function paint(ctx,f,u,v,sweep){
 ctx.clearRect(0,0,240,320);
 const {palette,foil,glare,texture,alpha,relief}=f;
 if(!palette.length)return;
 const a=120-u*200+sweep*235,b=160+v*210+sweep*190;
 ctx.save();
 const g=ctx.createLinearGradient(a-98,b-66,a+98,b+66);
 g.addColorStop(0,'transparent');g.addColorStop(1,'transparent');
 palette.forEach((c,i)=>g.addColorStop((i+1)/(palette.length+1),c));
 ctx.globalAlpha=foil/100*(.23+Math.min(.4,Math.hypot(u,v)));
 ctx.fillStyle=g;ctx.fillRect(0,0,240,320);ctx.drawImage(texture,0,0);
 const light=ctx.createRadialGradient(a,b,0,a,b,108);
 light.addColorStop(0,'white');light.addColorStop(1,'transparent');
 ctx.globalAlpha=glare/100*(.15+Math.min(.55,Math.hypot(u,v)));
 ctx.fillStyle=light;ctx.fillRect(0,0,240,320);
 if(relief){
  const direction=Math.tanh(.58+u*3-v*2+sweep*2);
  ctx.globalAlpha=Math.abs(direction);
  ctx.drawImage(relief[direction>0?1:0],0,0);
 }
 ctx.globalAlpha=1;ctx.globalCompositeOperation='destination-in';ctx.drawImage(alpha,0,0);
 ctx.restore();
}
window.PvMFinish={colors,pattern,relief,paint};
})();
