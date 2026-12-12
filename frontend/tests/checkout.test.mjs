import {test} from 'node:test';
import assert from 'node:assert/strict';
import {validateBouquet,validateBudget} from '../src/checkout.mjs';
test('букет содержит положительное целое количество каждого сорта',()=>{assert.equal(validateBouquet([{variety_id:1,stage:'BUD',quantity:0}]),false);assert.equal(validateBouquet([{variety_id:1,stage:'BUD',quantity:2}]),true);});
test('бюджет должен быть положительным числом',()=>{assert.equal(validateBudget('0'),false);assert.equal(validateBudget('foo'),false);assert.equal(validateBudget('1000'),true);});
