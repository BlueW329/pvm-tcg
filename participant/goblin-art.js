'use strict';
// Local vector artwork. Each repeated prop shares the same metal and gem facets.
const goblinArt=(()=>{
  const use=(id,x=0,y=0,s=1,r=0)=>`<use href="#ge-${id}" transform="translate(${x} ${y}) rotate(${r}) scale(${s})"/>`;
  const defs=`<defs>
    <linearGradient id="ge-gold" x2=".28" y2="1"><stop stop-color="#fffdd5"/><stop offset=".23" stop-color="#ffce42"/><stop offset=".52" stop-color="#de7020"/><stop offset=".7" stop-color="#ffda50"/><stop offset="1" stop-color="#ac420f"/></linearGradient>
    <linearGradient id="ge-coat" x2=".2" y2="1"><stop stop-color="#da67ff"/><stop offset=".36" stop-color="#7f32bb"/><stop offset=".8" stop-color="#401263"/><stop offset="1" stop-color="#210f39"/></linearGradient>
    <radialGradient id="ge-skin" cx=".35" cy=".2" r=".83"><stop stop-color="#edff91"/><stop offset=".37" stop-color="#acd752"/><stop offset=".8" stop-color="#659b34"/><stop offset="1" stop-color="#265534"/></radialGradient>
    <g id="ge-star" stroke="none" fill="#ffffcd"><path d="M0-15 2-3 10 0 2 2 0 15-2 2-10 0-2-3Z"/></g>
    <g id="ge-gem" stroke-width="1.5" stroke="#fff0a5"><path fill="#411783" d="M0-14 11-2 0 14-11-2Z"/><path fill="#e471ff" d="M0-14 11-2 0 4-11-2Z"/><path fill="white" d="M0-14-2-3-11-2Z"/></g>
    <g id="ge-key" stroke-linejoin="round">
      <path d="M-5-7V-72H5V-68H19V-58H12V-53H17V-44H5V-7Z" stroke="#5d230d" stroke-width="5" fill="#fdaa24"/>
      <path d="M-3-12V-70H4V-65H18M5-51H16" fill="none" stroke="#fff391" stroke-width="3"/>
      <path fill="url(#ge-gold)" stroke="#65270e" stroke-width="2" fill-rule="evenodd" d="M-7-16-11-24H11L7-16Q25-13 18 2L22 7 11 15 0 24-11 15-22 7-18 2Q-25-13-7-16M-12 0A12 12 0 1 0 12 0 12 12 0 1 0-12 0"/>
      <path d="M-18 0Q-20-15-6-15M-11-24H11M-8-20H8M-10 14 0 22 9 14" stroke="#fff9ac" stroke-width="3" fill="none"/>
      ${use('gem',0,2,.61)}
    </g>
    <g id="ge-coin" stroke-width="2"><ellipse rx="15" ry="6" cy="4" fill="#b5500c" stroke="#6b270e"/><ellipse rx="15" ry="6" fill="url(#ge-gold)" stroke="#ffe46b"/><ellipse rx="10" ry="3" fill="#b75217"/><path d="M-10 5v3M-5 6v3M4 6v3" stroke="#ffca42"/></g>
    <g id="ge-stack">${Array.from({length:6},(_,i)=>use('coin',i%2*2,-i*6)).join('')}</g>
    <g id="ge-paper"><path fill="#ffe2a0" stroke="#602618" stroke-width="2" d="M0 0H44Q57 0 55 15H44Q39 42 54 62L46 58 41 64 34 60 28 65 21 60 15 64Q-1 35 0 0"/><path fill="none" stroke="#ae7442" stroke-width="3" d="M8 9h28M9 15h15M10 26h11m6 0h8M11 33h11m6 0h8M15 44h23M27 50h12"/></g>
    <g id="ge-crown" stroke-linejoin="round" fill="url(#ge-gold)" stroke="#ffdc79" stroke-width="2">
      <path fill="#bb274c" d="M-37 12Q-44-35 0-27 44-35 37 12Z"/>
      <path d="M-34 16-48-25-22-5 0-39 22-5 48-25 34 16Z"/><path d="M-35 12Q0 5 35 12V24Q0 18-35 24Z"/>
      ${use('gem',0,-2)}${use('gem',-26,3,.45)}${use('gem',26,3,.45)}
      <circle cy="-40" r="5"/><circle cx="-48" cy="-25" r="4"/><circle cx="48" cy="-25" r="4"/>
    </g>
    <g id="ge-luck" fill="url(#ge-skin)" stroke="#dbffa1" stroke-width="2">
      <path d="M-3 0Q-30 20-25 5-57 8-47-10-60-35-27-26ZM3-6Q5-40 24-36 37-54 42-32 64-14 35-12ZM5 4Q48-12 44 14 53 33 30 29 21 42 5 4Z"/>
      <path fill="none" stroke-width="6" d="M1 0Q1 23-22 37"/><path stroke="#ffce4d" stroke-width="5" fill="none" d="M-5-45-17-12 0-20-8 12"/>
    </g>
    <g id="ge-whale" stroke-linejoin="round">
      <path fill="#46baff" stroke="#bafcff" stroke-width="2" d="M-51-9Q-41-42-10-29 6-24 13-7 32 12 43-16 29-20 30-33 42-33 48-24 53-38 66-34 64-19 53-14 48 25 3 28-57 33-51-9"/>
      <path fill="#d2fff9" d="M-49 2Q-11 19 36 10-16 49-49 2"/>
      <circle cx="-31" cy="-7" r="5" fill="#201329"/><circle cx="-32" cy="-9" r="2" fill="white"/>
      <path fill="#246bae" d="M-13 6Q-10 32 13 14L-5 5"/>${use('crown',-9,-27,.37,12)}
    </g>
  </defs>`;
  const ear=`<path fill="url(#ge-skin)" d="M-43 0Q-84-33-140-39L-108-8-118-6Q-88 30-46 26Z"/>
    <path fill="#a2623e" stroke="#45642a" stroke-width="2" d="M-50 9Q-89-21-115-26L-87 1-95 2Q-73 19-51 18Z"/>
    <path fill="none" stroke="#ffcc3a" stroke-width="5" d="M-88 10a9 12 0 1 0 12 5"/>`;
  const fist=`<g class="geFist">
    <path fill="url(#ge-coat)" d="M282 180Q323 121 361 174L375 207H280Z"/>
    <path fill="url(#ge-gold)" d="M305 158Q343 165 351 207L318 209 286 172Z"/>
    <g fill="url(#ge-skin)"><path d="M305 212H263Q241 207 245 184L253 167Q270 147 300 164L318 181 317 204Z"/>
    <path d="M247 205Q237 178 253 182L259 204Q256 216 247 205M259 204Q248 174 266 179L274 205Q268 219 259 204M274 205Q260 173 280 178L289 202Q286 216 274 205M289 202Q275 169 296 179L304 200Q299 212 289 202"/>
    <path d="M311 195Q300 175 290 174L263 183Q251 186 251 173Q264 152 289 158L306 164 318 181"/></g></g>`;
  function merchant(won){
    const piles=[19,48,78,109,145,355,384,420,451,482].map((x,i)=>use('stack',x,213-(i*17)%32,1+(i%3)*.1)).join('');
    return `<svg class="geMerchant" aria-hidden="true" viewBox="0 0 500 245">
    <g stroke="#281324" stroke-width="4" stroke-linejoin="round" stroke-linecap="round">
    ${use('key',74,155,1.3,-27)}${use('key',383,148,1.1,28)}${use('key',414,140,.9,45)}
    <path fill="url(#ge-coat)" d="M115 216Q113 130 196 132L271 128Q340 139 335 216Z"/>
    <path fill="#f5d992" d="M178 134 231 211 289 136Z"/><path fill="#bb234e" d="M229 166 193 153 197 187 228 177 257 190 259 155Z"/>
    <path fill="url(#ge-coat)" stroke="#ffbb3f" d="M213 213 149 168 171 163 151 142 184 131 223 206M240 209 287 133 309 143 296 160 311 165Z"/>
    <g transform="translate(231 94) rotate(-6)">
      ${ear}<g transform="scale(-1 1)">${ear}</g>
      <path fill="url(#ge-skin)" d="M-61-27Q-66-58 0-60 61-61 61-24L56 2Q76 8 45 45 22 80-9 69-30 65-48 38-75 7-57 1Z"/>
      <path fill="#eef997" stroke="none" d="M-56 4Q-48-1-33 11L-44 19ZM41 7 55-1 48 17Z"/>
      <path fill="#ffef99" d="M-50-14Q-41 19-10-2ZM11-4Q40 13 50-21Z"/>
      <path stroke-width="6" d="M-27-6v8M27-10v9M-54-16Q-28-15-10-4M8-7Q32-24 53-22"/>
      <circle cx="33" cy="-6" r="23" stroke="#ffcf4d" fill="#fff5c11f"/>
      <path fill="none" stroke="#ffda76" stroke-width="2" stroke-dasharray="3 4" d="M55-4Q78 42 37 76"/>
      <path fill="#36182c" d="${won?'M-33 42Q-3 23 30 40Q-3 35-33 42':'M-43 19Q-7 41 41 12 19 72-24 45Z'}"/>
      ${won?'':`<path stroke-width="2" fill="#fff6c1" d="M-38 23Q0 40 36 17L26 30Q-3 47-31 32ZM-22 46-24 28-12 49ZM18 44 28 23 29 35Z"/>
      <path fill="#ffb521" stroke-width="1.5" d="M1 28 11 26 10 37 1 39Z"/>`}
      <path fill="url(#ge-skin)" d="M-5-16Q-15-6-18 11-23 23-7 21L11 17Q21 13 9 8L3-6" stroke-width="3"/>
      <path fill="#fff9ad" stroke="none" d="M-13 10-6-3-9 11Z"/>
      <path fill="url(#ge-coat)" d="M-54-30-63-76Q-8-91 51-79L48-33Z"/>
      <path fill="url(#ge-gold)" d="M-55-41-58-55Q-5-68 49-53L48-38Z"/>
      <path fill="url(#ge-coat)" d="M-86-27Q-35-57 76-36 91-25 60-29-1-37-64-18-87-16-86-27Z"/>
      ${use('gem',-8,-51,1.1)}${use('star',-15,-57,.7)}
    </g>
    <path fill="#632e26" d="M0 205H500V246H0Z"/><path stroke="#ffbe58" d="M5 207H495"/>
    ${fist}
    <path fill="url(#ge-skin)" d="M128 193Q133 155 160 165L181 178Q188 202 174 197L170 185Q175 207 160 202L155 187Q160 208 145 199L141 187Q134 211 128 193"/>
    </g>
    <g class="geLoot">${piles}${use('paper',97,153,.87,20)}${use('paper',383,140,1.05,-15)}
      ${use('key',112,207,1.3,70)}${use('key',427,212,1.2,-75)}
      ${Array.from({length:20},(_,i)=>use('coin',10+i*25,222+i*13%21,.88+i%4*.11,i*23%30-15)).join('')}
      ${use('star',48,152)}${use('star',361,175,.75)}${use('star',186,209,.73)}
    </g>${won?'<g class="geGift">'+use('key',231,184,.91,65)+'</g>':''}
    </svg>`;
  }
  function icon(i){
    const images=[use('key',-11,23,1.12,26),
      [-50,-25,0,25,50].map(r=>use('key',r*.31,24,.92,r)).join(''),
      use('crown',0,10,1.08,-9),use('luck',0,5,1.07,-12),use('whale',-5,8,1)];
    return `<svg class="geIcon" aria-hidden="true" viewBox="-80 -60 160 120">
      ${images[i]}${use('star',-50,-22,.75)}${use('star',48,22,.55)}${use('star',35,-40,.5)}</svg>`;
  }
  return {defs,merchant,icon};
})();
