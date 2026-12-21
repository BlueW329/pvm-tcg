const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const window={};
new Function('window',fs.readFileSync(path.join(__dirname,'../studio/gif.js'),'utf8'))(window);

// Read GIF sub-blocks with an independent variable-width LZW decoder.
function decode(bytes){
 let bit=0,width=9,dict,previous;
 const output=[];
 while(bit+width<=bytes.length*8){
  let code=0;
  for(let i=0;i<width;i++,bit++)code|=((bytes[bit>>3]>>(bit%8))&1)<<i;
  if(code===257)return output;
  if(code===256){
   dict=Array.from({length:258},(_,i)=>[i]);width=9;previous=null;continue;
  }
  const value=code===dict.length?previous.concat(previous[0]):dict[code];
  output.push(...value);
  if(previous){
   dict.push(previous.concat(value[0]));
   if(dict.length===2**width&&width<12)width++;
  }
  previous=value;
 }
 throw Error('Missing end code');
}
test('GIF loops, preserves timings and survives LZW dictionary resets',()=>{
 const w=360,h=480;
 let seed=5;
 const make=()=>{
  const p=new Uint8Array(w*h*4);
  for(let i=0;i<p.length;i+=4){
   seed=seed*16807%2147483647;
   p[i]=(seed%32)*8+4;p[i+1]=(seed%8)*32+4;p[i+2]=4;p[i+3]=255;
  }
  return p;
 };
 const frames=[make(),make(),new Uint8Array(w*h*4).fill(4)];
 const gif=window.PvMGif.writer(w,h,frames);
 frames.forEach((f,i)=>gif.add(f,7+i));
 const data=Uint8Array.from(gif.finish().flatMap(b=>Array.from(b)));
 assert.equal(String.fromCharCode(...data.slice(0,6)),'GIF89a');
 assert.equal(String.fromCharCode(...data.slice(784,795)),'NETSCAPE2.0');
 assert.equal(data[797]+data[798],0);
 let off=800;
 frames.forEach((frame,i)=>{
  assert.equal(data[off+4],7+i);
  assert.equal(data[off+8],44);
  assert.equal(data[off+18],8);
  off+=19;
  const bytes=[];
  while(data[off]){
   const len=data[off++];bytes.push(...data.slice(off,off+len));off+=len;
  }
  off++;
  const indices=decode(bytes);
  assert.equal(indices.length,w*h);
  indices.forEach((n,j)=>assert.equal(data[13+n*3],frame[j*4]));
 });
 assert.equal(data[off],59);
});
