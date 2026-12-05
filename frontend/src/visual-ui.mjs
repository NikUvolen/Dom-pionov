const KEY='dom-pionov-constructor-draft-v1';
const CATEGORIES={LIGHT:'Пионы светлых тонов',PINK:'Пионы розовых тонов',RED:'Пионы красных тонов',OTHER:'Пионы других тонов'};
const UNCONFIRMED_ORIGINAL_NAMES=new Set(['pv-004:White','pv-007:Argentina','pv-009:Zura Hayes','pv-016:Double Pink']);
export const categoryLabel = value => CATEGORIES[value] || 'Другие сорта';
export function matchesVariety(variety, query) {
 const term=String(query||'').trim().toLocaleLowerCase('ru');
 return !term || [variety.nameRu,variety.name,variety.originalName].some(value=>String(value||'').toLocaleLowerCase('ru').includes(term));
}
export function confirmedOriginalName(variety){
 const orig=typeof variety?.originalName==='string'?variety.originalName.trim():'';
 if(!orig)return '';
 const ru=typeof (variety?.nameRu||variety?.name)==='string'?(variety.nameRu||variety.name).trim():'';
 if(orig.toLocaleLowerCase('ru')===ru.toLocaleLowerCase('ru'))return '';
 if(variety?.visualProfileId&&UNCONFIRMED_ORIGINAL_NAMES.has(`${variety.visualProfileId}:${orig}`))return '';
 return orig;
}
export function stageAvailabilityFor(variety,stage){
 const key=stage==='BUD'?'BUD':'OPEN';
 const info=variety?.stage_availability?.[key];
 if(info&&typeof info==='object'){
  const stock=Math.max(0,Number(info.stock)||0);
  const preorder=Math.max(0,Number(info.preorder)||0);
  const status=info.status||(stock>0?'IN_STOCK':preorder>0?'PREORDER':'UNAVAILABLE');
  return {stock,preorder,status};
 }
 const stock=Math.max(0,Number(variety?.availability?.[key])||0);
 return {stock,preorder:0,status:stock>0?'IN_STOCK':'UNAVAILABLE'};
}
export function availabilityLabel(stageInfo){
 if(stageInfo?.status==='IN_STOCK'&&stageInfo.stock>0)return `В наличии: ${stageInfo.stock} шт.`;
 if(stageInfo?.status==='PREORDER')return 'Доступен предзаказ';
 return 'Нет в наличии';
}
export function localTodayIso(now=new Date()){
 return now.toLocaleDateString('en-CA',{timeZone:'Asia/Irkutsk'});
}
export function serializeDraft(draft){
 if (!draft||!Array.isArray(draft.flowers)) throw Error('Некорректный черновик');
 const flowers=draft.flowers.map(f=>{
  if(!Number.isSafeInteger(f.variety_id)||f.variety_id<=0||!Number.isSafeInteger(f.quantity)||f.quantity<=0||!['BUD','OPEN'].includes(f.stage))throw Error('Некорректный состав');
  return {variety_id:f.variety_id,stage:f.stage,quantity:f.quantity};
 });
 const result={version:1,flowers};
 for(const field of ['packaging','ribbon']) if(Number.isSafeInteger(draft[field])&&draft[field]>0)result[field]=draft[field];
 return result;
}
export function loadDraft(storage){try{const raw=storage.getItem(KEY);if(!raw)return null;const item=JSON.parse(raw);return item.version===1?serializeDraft(item):null;}catch{return null;}}
export function saveDraft(storage,draft){try{storage.setItem(KEY,JSON.stringify(serializeDraft(draft)));return true;}catch{return false;}}
export function clearDraft(storage){try{storage.removeItem(KEY);}catch{}}
