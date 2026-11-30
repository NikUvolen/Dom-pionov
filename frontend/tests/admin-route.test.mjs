import {test} from 'node:test';import assert from 'node:assert/strict';import {initialAdminTab} from '../src/admin-route.mjs';
test('прямая ссылка настроек открывает сорта, а ссылка склада — остатки',()=>{assert.equal(initialAdminTab('settings'),'varieties');assert.equal(initialAdminTab('inventory'),'inventory');assert.equal(initialAdminTab('orders'),'orders');});
