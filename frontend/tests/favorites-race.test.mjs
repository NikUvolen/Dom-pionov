import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import ts from 'typescript';
import {createPinia, setActivePinia} from 'pinia';
import {loadGuestFavorites} from '../src/favorites-storage.mjs';
const storage = () => { const values = new Map(); return {getItem: key => values.get(key) ?? null, setItem: (key, value) => values.set(key, value), removeItem: key => values.delete(key)}; };
async function storeFor(local) {
  globalThis.window = {localStorage: local};
  const source = await readFile(new URL('../src/stores/favorites.ts', import.meta.url), 'utf8');
  const js = ts.transpile(source, {module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022});
  const data = js.replace("'pinia'", JSON.stringify(import.meta.resolve('pinia'))).replace("'../cart-storage.mjs'", JSON.stringify(new URL('../src/cart-storage.mjs', import.meta.url).href)).replace("'../favorites-storage.mjs'", JSON.stringify(new URL('../src/favorites-storage.mjs', import.meta.url).href));
  setActivePinia(createPinia());
  const module = await import('data:text/javascript;base64,' + Buffer.from(data).toString('base64') + '#' + Math.random());
  return module.useFavorites();
}
test('избранное сохраняется на устройстве и не отправляется на сервер', async () => {
  const local = storage();
  const store = await storeFor(local);
  globalThis.fetch = () => { throw Error('Запросы избранного не предусмотрены'); };
  await store.toggle(4);
  await store.syncForUser({id: 10});
  assert.deepEqual(store.ids, [4]);
  assert.deepEqual(loadGuestFavorites(local), [4]);
  await store.toggle(4);
  assert.deepEqual(loadGuestFavorites(local), []);
});
