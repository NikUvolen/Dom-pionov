import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import ts from 'typescript';
import {createPinia, setActivePinia} from 'pinia';
import {loadGuestFavorites, saveGuestFavorites} from '../src/favorites-storage.mjs';

const storage = () => {
  const values = new Map();
  return {getItem: key => values.get(key) ?? null, setItem: (key, value) => values.set(key, value), removeItem: key => values.delete(key)};
};
const deferred = () => {
  let resolve;
  const promise = new Promise(done => { resolve = done; });
  return {promise, resolve};
};
async function storeFor(request, local) {
  globalThis.window = {localStorage: local};
  globalThis.__favoriteRequest = request;
  const source = await readFile(new URL('../src/stores/favorites.ts', import.meta.url), 'utf8');
  const js = ts.transpile(source.replace("import { request } from '../api.mjs';", "const request = globalThis.__favoriteRequest;"), {module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022});
  const data = js.replace("'pinia'", JSON.stringify(import.meta.resolve('pinia'))).replace("'../cart-storage.mjs'", JSON.stringify(new URL('../src/cart-storage.mjs', import.meta.url).href))
    .replace("'../favorites-storage.mjs'", JSON.stringify(new URL('../src/favorites-storage.mjs', import.meta.url).href));
  setActivePinia(createPinia());
  const module = await import('data:text/javascript;base64,' + Buffer.from(data).toString('base64') + '#' + Math.random());
  return module.useFavorites();
}
test('запоздавшее избранное предыдущего пользователя не возвращается после выхода', async () => {
  const response = deferred();
  const local = storage();
  const store = await storeFor(() => response.promise, local);
  const old = store.syncForUser({id: 10});
  await store.syncForUser(null);
  response.resolve([7]);
  await old;
  assert.equal(store.userId, null);
  assert.deepEqual(store.ids, []);
});
test('ошибка слияния сохраняет локальные сорта для повтора', async () => {
  const local = storage();
  saveGuestFavorites(local, [1, 2]);
  let offline = true;
  const remote = new Set();
  const store = await storeFor(async (url, opts) => {
    if (opts?.method === 'POST') {
      if (offline) throw Error('Нет сети');
      remote.add(Number(url.split('/').pop()));
      return;
    }
    return [...remote];
  }, local);
  await store.syncForUser({id: 10});
  assert.deepEqual(loadGuestFavorites(local), [1, 2]);
  offline = false;
  await store.syncForUser({id: 10});
  assert.deepEqual(store.ids, [1, 2]);
  assert.deepEqual(loadGuestFavorites(local), []);
});
