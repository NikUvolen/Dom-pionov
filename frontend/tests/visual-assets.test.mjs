import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {flowerVisualSource} from '../src/flower-visuals.mjs';

const profiles=JSON.parse(readFileSync(new URL('../../backend/app/data/peony_visual_profiles.json',import.meta.url)));
const names=['Боул оф Крим','Класс Акт','Фестива Максима','Уайт','Дюшес де Немур','Ширли Темпл','Аргентина','Марилла Бьюти','Зура Хайес','Примавера','Букет Перфект','Глори Аллилуйя','Энджел Чикс','Сюзетт','Александр Флеминг','Дабл Пинк','Москвич','Памяти Гагарина','Эдулис Суперба','Канзас','Команд Перформанс','Ред Грейс','Ред Мэджик','Уайт Кэп','Бартзелла'];

test('all 25 user-specified Russian names have stable distinct profiles',()=>{
 assert.deepEqual(profiles.map(p=>p.nameRu),names);
 assert.equal(new Set(profiles.map(p=>p.id)).size,25);
 assert.ok(profiles.every(p=>p.originalName && p.originalName!==p.id));
});

test('Armani has distinct transparent stage assets selected by its profile',()=>{
 const profile={id:'pv-026',renderMode:'ASSET',visualAsset:'/assets/peonies/pv-026-open.webp',visualAssetBud:'/assets/peonies/pv-026-bud.webp'};
 const hashes=[];
 for(const [stage,path] of [['OPEN',profile.visualAsset],['BUD',profile.visualAssetBud]]){
  assert.equal(flowerVisualSource(profile,{stage}),path);
  const bytes=readFileSync(new URL(`../public${path}`,import.meta.url));
  assert.equal(bytes.toString('ascii',0,4),'RIFF');
  assert.equal(bytes.toString('ascii',8,12),'WEBP');
  assert.equal(bytes.toString('ascii',12,16),'VP8X');
  assert.ok(bytes[20]&0x10,`${path}: transparent alpha channel`);
  const width=bytes.readUIntLE(24,3)+1,height=bytes.readUIntLE(27,3)+1;
  assert.ok(width>=512 && height>=512 && width<=1024 && height<=1024,`${path}: display resolution`);
  assert.ok(bytes.length<512*1024,`${path}: compressed download budget`);
  hashes.push(createHash('sha256').update(bytes).digest('hex'));
 }
 assert.notEqual(hashes[0],hashes[1],'separate bloom stages');
});

test('every cultivar has separate transparent, bounded-size open and bud assets',()=>{
 const hashes=new Set();let total=0;
 for(const profile of profiles)for(const path of [profile.visualAsset,profile.visualAssetBud]){
  assert.match(path,/^\/assets\/peonies\/pv-\d{3}-(open|bud)\.webp$/);
  const bytes=readFileSync(new URL(`../public${path}`,import.meta.url));
  assert.equal(bytes.toString('ascii',0,4),'RIFF',path);
  assert.equal(bytes.toString('ascii',8,12),'WEBP',path);
  assert.equal(bytes.toString('ascii',12,16),'VP8X',`${path}: alpha-capable WebP`);
  assert.ok(bytes[20]&0x10,`${path}: transparent alpha channel`);
  const width=bytes.readUIntLE(24,3)+1,height=bytes.readUIntLE(27,3)+1;
  assert.ok(width>=512 && height>=512 && width<=1024 && height<=1024,`${path}: display resolution`);
  assert.ok(bytes.length<512*1024,`${path}: compressed download budget`);
  hashes.add(createHash('sha256').update(bytes).digest('hex'));total+=bytes.length;
 }
 assert.equal(hashes.size,50,'individual artwork, separate bloom stages');
 assert.ok(total<12*1024*1024,'entire collection fits the image budget');
});
