const fields={plots:['code','note','active'],bushes:['code','plot_id','variety_id','active'],forecasts:['variety_id','plot_id','stage','start_date','end_date','quantity'],materials:['name','kind','color','unit','sale_price']};
export function editPayload(kind,row){if(!fields[kind])throw Error('Неизвестный справочник');return Object.fromEntries(fields[kind].map(key=>[key,row[key]??null]));}
export function recoveryPayload(mode,data){return mode==='request'?{phone:data.phone}:{token:data.token,password:data.password};}
export function customizeItem(item){const {template_id,...rest}=item;return {...rest,kind:'CUSTOM',source:'MANUAL'};}
export function recoveryTokenFromHash(hash){return new URLSearchParams(hash.startsWith('#')?hash.slice(1):hash).get('token')||'';}
