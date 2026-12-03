import {test} from 'node:test';
import assert from 'node:assert/strict';
import {renderFlowerSvg, flowerInstanceVariation, flowerDiameterScale, flowerVisualSource} from '../src/flower-visuals.mjs';

const profile = {id:'pv-001', primaryColor:'#F4E8CF', secondaryColors:['#FFF9ED'],flowerForm:'DOUBLE',petalShape:'BROAD',petalDensity:150,centerType:'CLOSED',centerColor:'#FFF9ED',diameterCm:20,bloomStage:'OPEN',colorPattern:'NONE',visualVariants:[{id:'v0',seed:1101},{id:'v1',seed:1102},{id:'v2',seed:1103}],shape:{outerPetals:12,layers:8,ruffle:.4,cup:.6,petalWidth:.9,centerRadius:.35}};
test('flower uses transparent SVG with curved layered petals and safe palette',()=>{const svg=renderFlowerSvg(profile,{stage:'OPEN',seed:10});assert.match(svg,/<svg[^>]*viewBox=/);assert.match(svg,/<path/g);assert.match(svg,/gradient/i);assert.ok((svg.match(/<path/g)||[]).length>40);assert.doesNotMatch(svg,/<rect[^>]*width=["'](?:100%|512)["']/);assert.doesNotMatch(renderFlowerSvg({...profile,primaryColor:'"><script>alert(1)</script>'},{stage:'OPEN',seed:1}),/<script>/);});
test('forms and stages produce distinct morphology',()=>{const values=['DOUBLE','BOMB','JAPANESE','ITO'].map(form=>renderFlowerSvg({...profile,flowerForm:form,centerType:form==='JAPANESE'?'STAMINODES':form==='ITO'?'STAMENS':'CLOSED'},{stage:'OPEN',seed:4}));assert.equal(new Set(values).size,4);assert.notEqual(renderFlowerSvg(profile,{stage:'BUD',seed:4}),values[0]);assert.notEqual(renderFlowerSvg({...profile,colorPattern:'FLECKS'},{stage:'OPEN',seed:4}),values[0]);});
test('deterministic variation and correct relative diameters',()=>{assert.deepEqual(flowerInstanceVariation('pv-001','OPEN',4),flowerInstanceVariation('pv-001','OPEN',4));assert.notDeepEqual(flowerInstanceVariation('pv-001','OPEN',4),flowerInstanceVariation('pv-001','OPEN',5));assert.equal(renderFlowerSvg(profile,{stage:'OPEN',seed:9}),renderFlowerSvg(profile,{stage:'OPEN',seed:9}));assert.notEqual(renderFlowerSvg(profile,{stage:'OPEN',seed:9}),renderFlowerSvg(profile,{stage:'OPEN',seed:10}));assert.ok(flowerDiameterScale({...profile,diameterCm:25})>flowerDiameterScale({...profile,diameterCm:15}));});

test('all 25 configured profiles produce stable distinct portraits and four structural forms',async()=>{
 const {readFile}=await import('node:fs/promises');
 const profiles=JSON.parse(await readFile(new URL('../../backend/app/data/peony_visual_profiles.json',import.meta.url),'utf8'));
 assert.equal(profiles.length,25);
 assert.equal(new Set(profiles.map(p=>p.id)).size,25);
 assert.equal(new Set(profiles.map(p=>renderFlowerSvg(p,{stage:'OPEN',seed:42}))).size,25);
 assert.ok(new Set(profiles.map(p=>p.flowerForm)).size>=4);
 assert.ok(profiles.every(p=>renderFlowerSvg(p,{stage:'OPEN',seed:42}).startsWith('<svg')));
});
test('optional asset source rejects unsafe schemes',async()=>{
 const {flowerVisualSource}=await import('../src/flower-visuals.mjs');
 assert.equal(flowerVisualSource({...profile,visualAsset:'/assets/peony.png'},{}),'/assets/peony.png');
 assert.match(flowerVisualSource({...profile,visualAsset:'javascript:alert(1)'},{}),/^data:image\/svg\+xml/);
});
test('asset selection follows bloom stage without reusing open image for buds',async()=>{
 const {flowerVisualSource}=await import('../src/flower-visuals.mjs');
 const value={...profile,visualAsset:'/assets/peonies/pv-001-open.webp',visualAssetBud:'/assets/peonies/pv-001-bud.webp'};
 assert.equal(flowerVisualSource(value,{stage:'OPEN'}),value.visualAsset);
 assert.equal(flowerVisualSource(value,{stage:'BUD'}),value.visualAssetBud);
 assert.match(flowerVisualSource({...value,visualAssetBud:null},{stage:'BUD'}),/^data:image\/svg\+xml/);
});
test('editable morphology can override stored photographic assets explicitly', () => {
 const original={id:'pv-mode',primaryColor:'#FFEEDD',secondaryColors:['#FFFFFF'],visualAsset:'/assets/open.webp',visualAssetBud:'/assets/bud.webp',renderMode:'PARAMETRIC'};
 const first=flowerVisualSource(original,{stage:'OPEN',seed:1});
 const changed=flowerVisualSource({...original,primaryColor:'#882244'},{stage:'OPEN',seed:1});
 assert.match(first,/^data:image\/svg\+xml/);
 assert.notEqual(first,changed);
 assert.match(flowerVisualSource(original,{stage:'BUD',seed:1}),/^data:image\/svg\+xml/);
});
