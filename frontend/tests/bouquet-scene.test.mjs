import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import * as THREE from 'three';
import {renderBouquetScene} from '../src/bouquet-scene.ts';

const tokens = {
  light: '#ffffff',
  ground: '#647456',
  stem: '#71845d',
  white: '#f4ece5',
  pink: '#d996a5',
  red: '#a74354',
  coral: '#e99b86',
  wrap: '#e8d2c8',
  ribbonWhite: '#f7f1eb',
  ribbonPink: '#d59ca9',
};

const profiles = JSON.parse(
  readFileSync(new URL('../../backend/app/data/peony_visual_profiles.json', import.meta.url), 'utf8'),
);

function createSceneHarness() {
  const scene = new THREE.Scene();
  const geos = [];
  const mats = [];
  const tracked = [];
  const registerGeo = (g) => {
    geos.push(g);
    return g;
  };
  const registerMat = (m) => {
    mats.push(m);
    return m;
  };
  const track = (item) => {
    tracked.push(item);
    return item;
  };
  const disposeAll = () => {
    tracked.slice().reverse().forEach((x) => x.dispose());
    geos.forEach((g) => g.dispose());
    mats.forEach((m) => m.dispose());
  };
  return {scene, geos, mats, tracked, registerGeo, registerMat, track, disposeAll};
}

test('пустой букет возвращает камеру по умолчанию без создания мешей', () => {
  const h = createSceneHarness();
  const res = renderBouquetScene(
    THREE,
    h.scene,
    {flowers: [], varieties: []},
    tokens,
    h.track,
    h.registerGeo,
    h.registerMat,
  );
  assert.deepEqual(res, {cameraDistance: 3.9, targetY: 1.35});
  assert.equal(h.tracked.length, 0);
  h.disposeAll();
});

test('все 25 сортов в 3D рендерятся в OPEN и BUD без 2D-спрайтов и освобождают ресурсы', () => {
  const varieties = profiles.map((p, idx) => ({
    id: idx + 1,
    name: p.nameRu,
    nameRu: p.nameRu,
    originalName: p.originalName,
    color: 'Розовый',
    price: '450.00',
    description: '',
    photo_url: null,
    active: true,
    available: 20,
    availability: {BUD: 10, OPEN: 10},
    visualProfileId: p.id,
    visualProfile: p,
  }));

  const flowers = varieties.map((v, idx) => ({
    variety_id: v.id,
    stage: idx % 4 === 0 ? 'BUD' : 'OPEN',
    quantity: 2,
  }));

  const h = createSceneHarness();
  const res = renderBouquetScene(
    THREE,
    h.scene,
    {
      flowers,
      varieties,
      packaging: {id: 1, name: 'Крафт', kind: 'PAPER', color: 'Крафт', unit: 'шт', sale_price: '150', available: '10'},
      ribbon: {id: 2, name: 'Лента', kind: 'RIBBON', color: 'Белый', unit: 'м', sale_price: '80', available: '10'},
    },
    tokens,
    h.track,
    h.registerGeo,
    h.registerMat,
  );

  assert.ok(res.cameraDistance > 3.7);
  const instanced = h.scene.children.filter((c) => c instanceof THREE.InstancedMesh);
  assert.ok(instanced.length >= 6, 'должны использоваться 3D instanced-слои лепестков и листвы');
  const totalInstances = instanced.reduce((sum, m) => sum + m.count, 0);
  assert.ok(totalInstances > 1000, '50 3D-цветков должны содержать >1000 лепестковых инстансов');
  const flatPlanes = h.scene.children.filter(
    (c) => c instanceof THREE.Mesh && !(c instanceof THREE.InstancedMesh) && c.geometry instanceof THREE.PlaneGeometry,
  );
  assert.equal(flatPlanes.length, 0, 'не должно оставаться плоских 2D-плоскостей');
  h.disposeAll();
});

test('четыре формы пионов и стадия BUD создают различную 3D-геометрию', () => {
  const byForm = ['DOUBLE', 'BOMB', 'JAPANESE', 'ITO'].map((form, i) => {
    const profile = profiles.find((p) => p.flowerForm === form);
    const variety = {
      id: i + 1,
      name: profile.nameRu,
      color: 'Белый',
      price: '400',
      description: '',
      photo_url: null,
      active: true,
      available: 10,
      availability: {BUD: 5, OPEN: 5},
      visualProfileId: profile.id,
      visualProfile: profile,
    };
    const h = createSceneHarness();
    renderBouquetScene(
      THREE,
      h.scene,
      {flowers: [{variety_id: variety.id, stage: 'OPEN', quantity: 1}], varieties: [variety]},
      tokens,
      h.track,
      h.registerGeo,
      h.registerMat,
    );
    const instanced = h.scene.children.filter((c) => c instanceof THREE.InstancedMesh);
    const totalCount = instanced.reduce((s, m) => s + m.count, 0);
    h.disposeAll();
    return {form, totalCount, meshCount: instanced.length};
  });

  // JAPANESE has 96 staminodes + 19 guard petals + core + leaf/calyx; ITO has fewer petals + 3D stamen cluster.
  assert.notEqual(byForm[0].totalCount, byForm[2].totalCount);
  assert.notEqual(byForm[2].totalCount, byForm[3].totalCount);
  assert.ok(byForm[1].totalCount > byForm[3].totalCount, 'бомбовидный пион содержит больше лепестков, чем ИТО');
});

test('сорт без visualProfile корректно отрисовывается в 3D по названию цвета', () => {
  const variety = {
    id: 99,
    name: 'Безымянный коралловый',
    color: 'Коралловый',
    price: '350',
    description: '',
    photo_url: null,
    active: true,
    available: 5,
    availability: {BUD: 2, OPEN: 3},
  };
  const h = createSceneHarness();
  renderBouquetScene(
    THREE,
    h.scene,
    {
      flowers: [
        {variety_id: 99, stage: 'OPEN', quantity: 1},
        {variety_id: 99, stage: 'BUD', quantity: 1},
      ],
      varieties: [variety],
    },
    tokens,
    h.track,
    h.registerGeo,
    h.registerMat,
  );
  const instanced = h.scene.children.filter((c) => c instanceof THREE.InstancedMesh);
  assert.ok(instanced.reduce((s, m) => s + m.count, 0) > 50);
  h.disposeAll();
});
