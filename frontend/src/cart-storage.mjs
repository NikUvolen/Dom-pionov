const KEY='dom-pionov-cart-v1';
export function serializeBouquet(item){
 if(!item||!['STEMS','READY','CUSTOM'].includes(item.kind)||!['CATALOG','QUIZ','CONSTRUCTOR','MANUAL'].includes(item.source)||!Array.isArray(item.flowers)||!item.flowers.length)throw Error('Некорректный состав');
 const flowers=item.flowers.map(f=>{if(!Number.isInteger(f.variety_id)||f.variety_id<=0||!Number.isInteger(f.quantity)||f.quantity<=0||!['BUD','OPEN'].includes(f.stage))throw Error('Некорректный состав');return {variety_id:f.variety_id,stage:f.stage,quantity:f.quantity};});
 const result={kind:item.kind,source:item.source,flowers};for(const key of ['template_id','packaging_id','ribbon_id','recommendation_id'])if(Number.isInteger(item[key])&&item[key]>0)result[key]=item[key];return result;
}
export function loadCart(storage){try{const value=JSON.parse(storage.getItem(KEY)||'[]');return Array.isArray(value)?value.map(serializeBouquet):[];}catch{return [];}}
export function saveCart(storage,items){try{storage.setItem(KEY,JSON.stringify(items.map(serializeBouquet)));}catch{ /* Cart remains available in memory if storage is blocked. */ }}
export function safeStorage(host){try{return host?.localStorage??null;}catch{return null;}}
