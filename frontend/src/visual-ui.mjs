const KEY='dom-pionov-constructor-draft-v1';
const CATEGORIES={LIGHT:'Пионы светлых тонов',PINK:'Пионы розовых тонов',RED:'Пионы красных тонов',OTHER:'Пионы других тонов'};
export const categoryLabel = value => CATEGORIES[value] || 'Другие сорта';
export function matchesVariety(variety, query) {
 const term=String(query||'').trim().toLocaleLowerCase('ru');
 return !term || [variety.nameRu,variety.name,variety.originalName].some(value=>String(value||'').toLocaleLowerCase('ru').includes(term));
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
