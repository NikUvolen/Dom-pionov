let refreshInFlight;
function headersFor(options,method){
  const csrf=typeof document==='undefined'?'':document.cookie.split('; ').find(v=>v.startsWith('csrf_token='))?.slice(11)||'';
  const headers=new Headers(options.headers||{});
  if(!(options.body instanceof FormData)&&!headers.has('Content-Type'))headers.set('Content-Type','application/json');
  if(!['GET','HEAD'].includes(method)&&csrf)headers.set('X-CSRF-Token',decodeURIComponent(csrf));
  const result=Object.fromEntries(headers.entries());if(result['x-csrf-token']){result['X-CSRF-Token']=result['x-csrf-token'];delete result['x-csrf-token'];}if(result['idempotency-key']){result['Idempotency-Key']=result['idempotency-key'];delete result['idempotency-key'];}return result;
}
async function send(path,options){const method=(options.method||'GET').toUpperCase();try{return await fetch('/api/v1'+path,{...options,method,credentials:'include',headers:headersFor(options,method)});}catch{throw new Error('Не удалось связаться с сервером. Проверьте подключение.');}}
export async function request(path,options={}){
  let response=await send(path,options);
  if(response.status===401&&!['/auth/login','/auth/register','/auth/refresh','/auth/recovery/request','/auth/recovery/complete'].includes(path)){
    if(!refreshInFlight)refreshInFlight=send('/auth/refresh',{method:'POST'}).then(r=>r.ok).catch(()=>false).finally(()=>{refreshInFlight=undefined;});
    if(await refreshInFlight)response=await send(path,options);
  }
  if(!response.ok){let data;try{data=await response.json();}catch{}const error=new Error(typeof data?.detail==='string'?data.detail:`Ошибка сервера (${response.status})`);error.status=response.status;throw error;}
  return response.status===204?null:response.json();
}
