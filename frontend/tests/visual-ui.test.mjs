import {test} from 'node:test';
import assert from 'node:assert/strict';
import {matchesVariety, categoryLabel, serializeDraft, loadDraft, saveDraft} from '../src/visual-ui.mjs';

test('search finds Russian and original names regardless of case', () => {
  const variety={name:'Боул оф Крим',nameRu:'Боул оф Крим',originalName:'Bowl of Cream'};
  assert.equal(matchesVariety(variety,'КРИМ'),true);
  assert.equal(matchesVariety(variety,'bOwL OF'),true);
  assert.equal(matchesVariety(variety,'Ширли'),false);
});
test('labels expose Russian category names', () => {
  assert.equal(categoryLabel('LIGHT'),'Пионы светлых тонов');
  assert.equal(categoryLabel('PINK'),'Пионы розовых тонов');
  assert.equal(categoryLabel('RED'),'Пионы красных тонов');
  assert.equal(categoryLabel('OTHER'),'Пионы других тонов');
});
test('draft retains IDs and stage without storing prices and restores on reload', () => {
  const state={flowers:[{variety_id:33,stage:'OPEN',quantity:2,price:999}],packaging:4,ribbon:7};
  const expected={version:1,flowers:[{variety_id:33,stage:'OPEN',quantity:2}],packaging:4,ribbon:7};
  let value='';const storage={setItem(_k,v){value=v;},getItem(){return value;}};
  assert.deepEqual(serializeDraft(state),expected);saveDraft(storage,state);assert.deepEqual(loadDraft(storage),expected);
});
test('invalid or corrupted drafts are ignored', () => {
  assert.equal(loadDraft({getItem(){return '{broken';}}),null);
  assert.equal(loadDraft({getItem(){return JSON.stringify({version:1,flowers:[{variety_id:0,stage:'OPEN',quantity:1}]});}}),null);
});
