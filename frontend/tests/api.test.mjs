import { test } from 'node:test';
import assert from 'node:assert/strict';
import { request } from '../src/api.mjs';
test('сообщает об ошибке сервера вместо успешного результата', async () => {
  globalThis.fetch = async () => ({ ok: false, status: 409, json: async () => ({ detail: 'Нет в наличии' }) });
  await assert.rejects(request('/orders'), /Нет в наличии/);
});
test('отправляет cookies и CSRF при изменении данных', async () => {
  globalThis.document = { cookie: 'csrf_token=abc' };
  let options;
  globalThis.fetch = async (_, o) => { options = o; return { ok: true, status: 200, json: async () => ({}) }; };
  await request('/orders', { method: 'POST', body: '{}' });
  assert.equal(options.credentials, 'include');
  assert.equal(options.headers['X-CSRF-Token'], 'abc');
});
test('одновременные истёкшие запросы обновляют сессию один раз и повторяют POST с прежним ключом', async () => {
  let refreshes=0, calls=0; const options=[];
  globalThis.document={cookie:'csrf_token=old'};
  globalThis.fetch=async (url,o)=>{if(url.endsWith('/auth/refresh')){refreshes++;await new Promise(r=>setTimeout(r,10));globalThis.document.cookie='csrf_token=new';return {ok:true,status:200,json:async()=>({})};}calls++;options.push(o);return calls<=2?{ok:false,status:401,json:async()=>({detail:'Истекла сессия'})}:{ok:true,status:200,json:async()=>({ok:true})};};
  const input={method:'POST',headers:{'Idempotency-Key':'original-key'},body:'{"value":1}'};
  await Promise.all([request('/orders',input),request('/orders',input)]);
  assert.equal(refreshes,1);assert.equal(calls,4);assert.equal(options[2].headers['Idempotency-Key'],'original-key');assert.equal(options[2].headers['X-CSRF-Token'],'new');assert.equal(options[2].body,input.body);
});
test('ошибка входа не запускает обновление сессии',async()=>{let calls=0;globalThis.fetch=async()=>{calls++;return {ok:false,status:401,json:async()=>({detail:'Неверный пароль'})};};await assert.rejects(request('/auth/login',{method:'POST',body:'{}'}),/Неверный пароль/);assert.equal(calls,1);});
test('недействительная ссылка восстановления не вызывает refresh и показывает ошибку',async()=>{let count=0;globalThis.fetch=async()=>{count++;return {ok:false,status:401,json:async()=>({detail:'Ссылка истекла'})};};await assert.rejects(request('/auth/recovery/complete',{method:'POST',body:'{}'}),/Ссылка истекла/);assert.equal(count,1);});
