import { test } from 'node:test';
import assert from 'node:assert/strict';
import { request } from '../src/api.mjs';
import { russianDateToIso } from '../src/russian-date.mjs';
test('серверная ошибка доступности показывается покупателю', async () => {
  globalThis.fetch = async () => ({ ok:false, status:409, json:async()=>({detail:'Нет в наличии'}) });
  await assert.rejects(request('/orders'), /Нет в наличии/);
});
test('запрос изменения отправляет cookie и CSRF', async () => {
  globalThis.document = {cookie:'csrf_token=abc'};
  let options;
  globalThis.fetch = async (_, value) => { options = value; return {ok:true,status:200,json:async()=>({})}; };
  await request('/orders', {method:'POST',body:'{}'});
  assert.equal(options.credentials,'include');
  assert.equal(options.headers.get('X-CSRF-Token'),'abc');
});
test('дата проверяется и преобразуется в формат сервера', () => {
  assert.equal(russianDateToIso('29.02.2028'),'2028-02-29');
  assert.equal(russianDateToIso('29.02.2027'),'');
  assert.equal(russianDateToIso('2028-02-29'),'');
});
