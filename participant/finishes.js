import { $, motion, state } from './navigation.js';
import { packFoil } from './packs.js';

// Cosmetic finish labels, variation counters and sealed matte-black Prismatic presentation.
export const SEALED_JOKER_ID='joker-sealed';
export const SEALED_VEIL_LINE='Something stirs beyond the veil. It does not yet deem you worthy of an audience.';
export const SEALED_JOKER_CARD=Object.freeze({
  id:SEALED_JOKER_ID,
  deck:'Prismatic',
  material:'Prismatic',
  rank:'Joker',
  suit:'Wildcard',
  symbol:'✦',
  number:0,
  slot:0,
  name:'Sealed Prismatic',
  sealed:true
});

const COVERAGE_NAMES={
  normal:'Normal',
  holo:'Holo',
  reverse:'Reverse Holo',
  full:'Full Holo'
};
const PATTERN_NAMES={
  none:'',
  traditional:'Traditional',
  'cracked-ice':'Cracked Ice',
  galaxy:'Galaxy',
  etched:'Etched',
  gilded:'Gilded',
  ripple:'Ripple',
  textured:'Textured',
  'double-rainbow':'Double Rainbow',
  'rune-sigil':'Rune Sigil'
};

export function finishLabel(finish){
  if(!finish||!finish.coverage)return '';
  const cov=COVERAGE_NAMES[finish.coverage]||finish.coverage;
  const pat=finish.coverage==='normal'?'':(PATTERN_NAMES[finish.pattern]||finish.pattern||'');
  const base=pat?cov+' · '+pat:cov;
  return finish.fullArt?'Full Art · '+base:base;
}

export function finishClasses(finish){
  if(!finish||!finish.coverage)return '';
  const list=['cov-'+finish.coverage];
  if(finish.pattern&&finish.pattern!=='none')list.push('pat-'+finish.pattern);
  if(finish.fullArt)list.push('fullArt');
  return ' '+list.join(' ');
}

export function variantTotalFor(cardId){
  if(!cardId||cardId===SEALED_JOKER_ID)return 0;
  const meta=state.finishCatalogue;
  const numId=Number(String(cardId).split('-')[1]||0);
  if(numId>260)return meta?.joker?.length||5;
  const base=meta?.standard?.length||10;
  const chase=meta?.bronzeFullArt?.includes(cardId)?(meta?.bronzeChase?.length||5):0;
  return base+chase;
}

export function variationSummary(cardId,copiesList,metaMap){
  if(!cardId||cardId===SEALED_JOKER_ID)return null;
  const entry=metaMap?.[cardId];
  const total=entry?.total||variantTotalFor(cardId);
  if(!total)return null;
  const seen=new Set(entry?.variants||[]);
  for(const cp of (copiesList||[])){
    if(!cp.sealed&&cp.finish?.id)seen.add(cp.finish.id);
  }
  return {obtained:entry?Math.max(entry.obtained,seen.size):seen.size,total};
}

export function sealedMonolithHtml(count=1){
  return `<span class="card Prismatic sealedMonolith">
    <span class="sealedGlint" aria-hidden="true"></span>
    ${count>1?'<strong>×'+count+'</strong>':''}
    <span class="sealedGlyph" aria-hidden="true">✦</span>
  </span>`;
}

export function stageSealedRefusal(flip){
  const scene=$('reward');
  if(!scene||!flip)return;
  scene.classList.add('sealedRefusal');
  if(!motion()){
    scene.classList.add('refused');
    return;
  }
  const prompt=$('reveal');
  if(!prompt)return;
  scene.classList.add('sealed','rarePull');
  flip.insertAdjacentHTML('beforeend',packFoil('PRISMATIC VEIL'));
  prompt.hidden=false;
  const sparks=document.createElement('span');
  sparks.className='sparks';
  sparks.setAttribute('aria-hidden','true');
  for(let i=0;i<28;i++){
    const s=document.createElement('i');
    s.style.setProperty('--angle',Math.round(i*(360/28))+'deg');
    s.style.setProperty('--radius',(48+(i*17)%34)+'cqw');
    sparks.append(s);
  }
  flip.append(sparks);
  function refuse(skip){
    if(!scene.classList.contains('sealed'))return;
    scene.classList.remove('sealed');
    prompt.remove();
    flip.querySelector('.foil')?.remove();
    scene.classList.add('refused');
    if(!skip&&motion())scene.classList.add('veilSnap');
    flip.setAttribute('aria-label','Sealed Prismatic sleeve');
    flip.focus({preventScroll:true});
  }
  flip.onclick=prompt.querySelector('.gold').onclick=()=>refuse(false);
  prompt.querySelector('.skip').onclick=()=>refuse(true);
  flip.focus({preventScroll:true});
}
