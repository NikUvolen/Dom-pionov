/** Safe, deterministic flower portraits shared by catalog and bouquet preview. */
const clamp=(v,min,max,fallback)=>Number.isFinite(Number(v))?Math.max(min,Math.min(max,Number(v))):fallback;
const color=(v,fallback)=>typeof v==='string' && /^#[\da-f]{6}$/i.test(v)?v:fallback;
const hash=(value)=>{let h=2166136261;for(const c of String(value)){h^=c.charCodeAt(0);h=Math.imul(h,16777619);}return h>>>0;};
const random=(seed,n)=>{let x=Math.sin((seed+1)*12.9898+n*78.233)*43758.5453;return x-Math.floor(x);};
const n=(x)=>Math.round(x*100)/100;
const mix=(hex,target,amount)=>{const a=parseInt(hex.slice(1),16),b=parseInt(target.slice(1),16);return '#'+[16,8,0].map(shift=>Math.round(((a>>shift)&255)*(1-amount)+((b>>shift)&255)*amount).toString(16).padStart(2,'0')).join('');};
export function flowerInstanceVariation(profileId,stage,occurrence){
 const seed=hash(`${profileId||'unknown'}:${stage}:${occurrence}`);
 return {seed,variant:seed%3,rotation:(random(seed,1)-.5)*.8,scale:.94+random(seed,2)*.12,opening:.93+random(seed,3)*.14};
}
export function flowerDiameterScale(profile){return clamp(profile?.diameterCm,8,28,17)/18;}
export function renderFlowerSvg(profile={}, options={}){
 const id=typeof profile.id==='string'?profile.id:'unprofiled';
 const stage=options.stage==='BUD'?'BUD':'OPEN';
 const seed=Number.isFinite(Number(options.seed))?Number(options.seed):hash(id);
 const primary=color(profile.primaryColor,'#e6c1ca');
 const secondary=color(profile.secondaryColors?.[0],primary);
 const center=color(profile.centerColor,secondary);
 const shape=profile.shape && typeof profile.shape==='object'?profile.shape:{};
 const form=['DOUBLE','BOMB','JAPANESE','ITO'].includes(profile.flowerForm)?profile.flowerForm:'DOUBLE';
 const pattern=['FLECKS','BLUSH','BASE_FLARES','BANDED','PALE_EDGE'].includes(profile.colorPattern)?profile.colorPattern:'NONE';
 const tipColor=(pattern==='BLUSH'||pattern==='PALE_EDGE')?mix(primary,secondary,.36):mix(primary,'#fffaf5',.09);
 const baseColor=mix(primary,'#392b2b',.19);
 const outer=Math.round(clamp(shape.outerPetals,7,18,11));
 const layers=Math.round(clamp(shape.layers,2,13,7));
 const ruffle=clamp(shape.ruffle,0,1,.4), width=clamp(shape.petalWidth,.45,1.35,.9), cup=clamp(shape.cup,0,1,.55);
 const centerRadius=clamp(shape.centerRadius,.2,.6,.35);
 const petalShape=['BROAD','ROUNDED','RUFFLED','WAVY'].includes(profile.petalShape)?profile.petalShape:'ROUNDED';
 const uid=`f${hash(`${id}:${seed}:${stage}`)}`;
 const density=clamp(profile.petalDensity,20,220,130);
 const parts=[];
 // A softly shaded center closes the gaps under the innermost petals.
 parts.push(`<circle r="45" fill="url(#${uid}b)"/>`);
 const petal=(angle,dist,len,w,layer,j,fill,opacity=1)=>{
  const a=angle+(random(seed,layer*101+j*7)-.5)*.19;
  const r=dist+(random(seed,layer*331+j*19)-.5)*8;
  const edge=(random(seed,layer*743+j*13)-.5)*ruffle*12;
  const tip=(random(seed,layer*123+j*29)-.5)*(ruffle+(petalShape==='WAVY'?.35:petalShape==='RUFFLED'?.5:0))*8;
  const l=len*(.88+random(seed,layer*173+j*5)*.23)*(1-cup*.035), half=w*(.91+random(seed,layer*71+j*23)*.18)*(petalShape==='BROAD'?1.1:1);
  const path=`M 0 0 C ${n(-half*.42)} ${n(-l*.12)}, ${n(-half*1.1)} ${n(-l*.50)}, ${n(-half*.82)} ${n(-l*.79)} C ${n(-half*.74)} ${n(-l*.99-edge)}, ${n(-half*.52)} ${n(-l*1.02+tip)}, ${n(-half*.33)} ${n(-l*.96)} C ${n(-half*.22)} ${n(-l*.90-edge)}, ${n(-half*.12)} ${n(-l*1.05+tip)}, 0 ${n(-l*.99)} C ${n(half*.14)} ${n(-l*.93+edge)}, ${n(half*.23)} ${n(-l*1.03-tip)}, ${n(half*.39)} ${n(-l*.97)} C ${n(half*.59)} ${n(-l*.9+edge)}, ${n(half*.78)} ${n(-l*.99-tip)}, ${n(half*.84)} ${n(-l*.78)} C ${n(half*1.02)} ${n(-l*.48)}, ${n(half*.42)} ${n(-l*.11)}, 0 0 Z`;
  const tint=Math.floor(random(seed,layer*83+j*47)*3);
  const petalFill=fill===`${uid}p`?`${fill}${tint}`:fill;
  return `<g transform="rotate(${n(a*180/Math.PI)}) translate(0 ${n(-r)})"><path d="${path}" fill="url(#${petalFill})" opacity="${opacity}" filter="url(#${uid}s)"/><path d="M 0 -2 C ${n(-half*.12)} ${n(-l*.3)}, ${n(half*.1)} ${n(-l*.66)}, ${n(tip*.2)} ${n(-l*.91)}" fill="none" stroke="${secondary}" stroke-opacity=".24" stroke-width=".7"/><path d="M ${n(-half*.2)} ${n(-l*.2)} Q ${n(-half*.45)} ${n(-l*.55)} ${n(-half*.35)} ${n(-l*.82)} M ${n(half*.2)} ${n(-l*.2)} Q ${n(half*.45)} ${n(-l*.55)} ${n(half*.35)} ${n(-l*.82)}" fill="none" stroke="${secondary}" stroke-opacity=".13" stroke-width=".65"/></g>`;
 };
 // outer-to-inner rings overlap; each silhouette is irregular but repeatable.
 const rings=stage==='BUD'?Math.max(3,Math.floor(layers*.65)):layers;
 const isJapanese=form==='JAPANESE', isIto=form==='ITO', bomb=form==='BOMB';
 const totalRings=isJapanese?1:isIto?Math.min(rings,3):rings;
 for(let layer=0;layer<totalRings;layer++){
  const t=totalRings===1?0:layer/(totalRings-1);
  const count=Math.max(6,Math.round(outer+(density/100)*Math.sin(t*Math.PI)*2+(bomb && t>.4?3:0)));
  const dist=stage==='BUD'?6+(1-t)*29:2+(1-t)*49;
  const len=stage==='BUD'?32+(1-t)*96:36+(1-t)*110;
  const petalWidth=(stage==='BUD'?27:30)*width+(1-t)*52*width*(isJapanese||isIto?1.1:1);

  for(let j=0;j<count;j++){
   const angle=2*Math.PI*j/count+layer*.52+random(seed,layer*17)*.2;
   const fill=(pattern==='BLUSH'&&layer>totalRings*.5)||(pattern==='BANDED'&&layer>totalRings*.52)?`${uid}b`:`${uid}p`;
   parts.push(petal(angle,dist,len,petalWidth,layer,j,fill,1));
   if(pattern==='BASE_FLARES' && layer===totalRings-1)parts.push(`<path transform="rotate(${n(angle*180/Math.PI)})" d="M -8 -34 Q -9 -46 -4 -54 Q 0 -48 3 -57 Q 9 -46 8 -34 Q 3 -26 0 -25 Q -4 -27 -8 -34 Z" fill="${secondary}" opacity=".82"/>`);
  }
 }
 if(stage==='OPEN' && (isJapanese || profile.centerType==='STAMINODES')){
  // Dense curled staminodes: tapered, filled ribbons with individually bent tips.
  parts.push(`<circle r="68" fill="${center}" opacity=".96"/>`);
  const count=Math.round(90+density*.35);
  for(let j=0;j<count;j++){
   const a=j*2.399963+(random(seed,j+700)-.5)*.25;
   const rad=2+Math.sqrt((j+.5)/count)*68;
   const length=23+random(seed,j+550)*31;
   const bend=(random(seed,j+650)-.5)*15;
   const w=4+random(seed,j+90)*4;
   parts.push(`<path transform="rotate(${n(a*180/Math.PI)}) translate(0 ${n(-rad)})" d="M ${n(-w)} 0 Q ${n(-w+bend)} ${n(-length*.48)} ${n(bend*.4)} ${n(-length)} Q ${n(w+bend)} ${n(-length*.6)} ${n(w)} 0 Z" fill="url(#${uid}ivory)" filter="url(#${uid}s)"/>`);
  }
 } else if(stage==='OPEN' && (isIto || profile.centerType==='STAMENS')){
  for(let j=0;j<68;j++){
   const a=j*2.399963,rad=12+Math.sqrt((j+1)/68)*42,x=Math.cos(a)*rad,y=Math.sin(a)*rad;
   const ex=x+Math.cos(a)*(10+random(seed,j+72)*13),ey=y+Math.sin(a)*(10+random(seed,j+25)*13);
   parts.push(`<path d="M ${n(x)} ${n(y)} Q ${n(x+3)} ${n(y-6)} ${n(ex)} ${n(ey)}" fill="none" stroke="#c49a30" stroke-width="1.7"/><ellipse cx="${n(ex)}" cy="${n(ey)}" rx="3" ry="2" fill="#e6ba3e"/>`);
  }
 } else if(stage==='OPEN' && ['LEMON','LAYERED'].includes(profile.centerType)){
  for(let j=0;j<36;j++){
   const a=j*2.399963,r=6+Math.sqrt(j/36)*38;
   parts.push(petal(a,r,46,15,20,j,`${uid}c`,.97));
  }
 }
 if(stage==='OPEN' && !isJapanese && !isIto && !['LEMON','LAYERED','STAMENS','STAMINODES'].includes(profile.centerType)) {
  for(let j=0;j<20;j++){const a=j*2.399963;const r=4+Math.sqrt(j/20)*22;parts.push(petal(a,r,46,22,23,j,`${uid}p`,.98));}
 }
 if(stage==='OPEN'&&pattern==='FLECKS')for(let j=0;j<11;j++){
  const a=random(seed,j+800)*Math.PI*2,r=25+random(seed,j+801)*47,x=Math.cos(a)*r,y=Math.sin(a)*r;
  parts.push(`<path d="M ${n(x)} ${n(y)} q 3 -8 6 -4 q -1 5 -5 7 Z" fill="${secondary}" opacity=".88"/>`);
 }
 if(stage==='BUD'){
  // Leaves form a restrained calyx without hiding the wrapped petals.
  for(let j=0;j<5;j++){let a=j*72+seed%23;parts.unshift(`<path transform="rotate(${a})" d="M 0 8 Q -28 -55 -8 -155 Q 2 -126 13 -92 Q 25 -40 0 8Z" fill="#667853" opacity=".67"/>`);}
 }
 const shadow=stage==='BUD'?'.75':(bomb?'1.5':'1.1');
 return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512"><defs>${[0,1,2].map(i=>`<linearGradient id="${uid}p${i}" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="${mix(baseColor,'#392b2b',i*.045)}"/><stop offset=".48" stop-color="${mix(primary,'#fffaf5',i*.035)}"/><stop offset="1" stop-color="${tipColor}"/></linearGradient>`).join('')}<linearGradient id="${uid}b" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="${primary}"/><stop offset="1" stop-color="${secondary}"/></linearGradient><linearGradient id="${uid}ivory" x1="0" y1="1" x2="0" y2="0"><stop stop-color="${mix(center,'#756b52',.36)}"/><stop offset=".6" stop-color="${center}"/><stop offset="1" stop-color="${mix(center,'#ffffff',.2)}"/></linearGradient><linearGradient id="${uid}c" x1="0" y1="0" x2="0" y2="1"><stop stop-color="${center}"/><stop offset="1" stop-color="${primary}"/></linearGradient><filter id="${uid}s" x="-30%" y="-30%" width="160%" height="160%"><feDropShadow dx="0" dy="${shadow}" stdDeviation="1.8" flood-color="#463b35" flood-opacity=".25"/></filter></defs><g transform="translate(256 256) scale(${stage==='BUD'?.78:1} ${stage==='BUD'?.85:1})">${parts.join('')}</g></svg>`;
}
export function flowerSvgDataUri(profile,options){return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(renderFlowerSvg(profile,options))}`;}

/** Allow only HTTP(S) or root-relative picture assets supplied by the catalog. */
export function flowerVisualSource(profile,options){
 if(profile?.renderMode==='PARAMETRIC')return flowerSvgDataUri(profile,options);
 const asset=options?.stage==='BUD'?profile?.visualAssetBud:profile?.visualAsset;
 const value=typeof asset==='string'?asset.trim():'';
 if (/^https:\/\//i.test(value) || (/^\/(?!\/)/.test(value) && !/[\x00-\x20<>"']/.test(value))) return value;
 return flowerSvgDataUri(profile,options);
}
