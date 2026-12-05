<script setup lang="ts">
import {computed, onMounted, onUnmounted, ref, watch} from 'vue';
import {createPreview, PreviewLifecycle, trackInstances} from '../preview.mjs';
import type {Flower, Material, Variety} from '../types';
import FlowerPortrait from './FlowerPortrait.vue';

const props = defineProps<{
  flowers: Flower[];
  varieties: Variety[];
  packaging?: Material;
  ribbon?: Material;
}>();

const canvas = ref<HTMLCanvasElement | null>(null);
const fallback = ref(false);
const canReset = ref(false);
const lifecycle = new PreviewLifecycle();
const fallbackFlowers = computed(() => {
  const result: {variety: Variety; stage: 'BUD' | 'OPEN'; variant: number}[] = [];
  for (const flower of props.flowers) {
    const variety = props.varieties.find(v => v.id === flower.variety_id);
    if (!variety) continue;
    for (let i = 0; i < flower.quantity && result.length < 20; i++) result.push({variety, stage: flower.stage, variant: i});
    if (result.length >= 20) break;
  }
  return result;
});
let resetViewHandler: (() => void) | null = null;
let updateDecoration: (() => void) | null = null;
let renderRevision = 0;

function resetView() {
  resetViewHandler?.();
}

async function render() {
  const el = canvas.value;
  if (!el) return;
  const revision = ++renderRevision;
  const snapshot = JSON.parse(
    JSON.stringify({
      flowers: props.flowers,
      varieties: props.varieties,
    }),
  );

  const result = await lifecycle.run(() =>
    createPreview(async (onDispose: (fn: () => void) => void) => {
      const [THREE, {OrbitControls}, {renderBouquetScene}] = await Promise.all([
        import('three'),
        import('three/examples/jsm/controls/OrbitControls.js'),
        import('../bouquet-scene'),
      ]);
      if (revision !== renderRevision) return;

      const token = (name: string) =>
        getComputedStyle(document.documentElement).getPropertyValue(name).trim();
      const track = trackInstances(onDispose);

      const renderer = new THREE.WebGLRenderer({canvas: el, antialias: true, alpha: true});
      onDispose(() => renderer.dispose());
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
      renderer.setSize(el.clientWidth || 320, 340, false);
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.08;

      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(36, (el.clientWidth || 320) / 340, 0.1, 100);
      const controls = new OrbitControls(camera, el);
      onDispose(() => controls.dispose());
      controls.enableDamping = false;
      controls.minDistance = 1.8;
      controls.maxDistance = 7.5;
      controls.maxPolarAngle = Math.PI * 0.72;

      const geometries: {dispose: () => void}[] = [];
      const materials: {dispose: () => void}[] = [];
      onDispose(() => {
        resetViewHandler = null;
        updateDecoration = null;
        canReset.value = false;
        geometries.forEach((g) => g.dispose());
        materials.forEach((m) => m.dispose());
      });

      const registerGeo = <T extends {dispose: () => void}>(g: T) => {
        geometries.push(g);
        return g;
      };
      const registerMat = <T extends {dispose: () => void}>(m: T) => {
        materials.push(m);
        return m;
      };

      const draw = () => renderer.render(scene, camera);
      const {cameraDistance, targetY, updateDecoration: updateSceneDecoration} = renderBouquetScene(
        THREE,
        scene,
        {...snapshot, packaging: props.packaging, ribbon: props.ribbon},
        {
          light: token('--scene-light'),
          ground: token('--scene-ground'),
          stem: token('--scene-stem'),
          white: token('--scene-white'),
          pink: token('--scene-pink'),
          red: token('--scene-red'),
          coral: token('--scene-coral'),
          wrap: token('--scene-wrap'),
          ribbon: token('--scene-ribbon'),
        },
        track,
        registerGeo,
        registerMat,
        draw,
      );

      const applyDefaultCamera = () => {
        camera.position.set(0.2, targetY + cameraDistance * 0.78, cameraDistance * 0.69);
        controls.target.set(0, targetY, 0);
        controls.update();
      };

      controls.addEventListener('change', draw);
      resetViewHandler = applyDefaultCamera;
      updateDecoration = () => {
        updateSceneDecoration(props.packaging, props.ribbon);
        draw();
      };
      canReset.value = snapshot.flowers.some((f: Flower) => f.quantity > 0);
      applyDefaultCamera();
      draw();
    }),
  );

  if (result) fallback.value = result.mode === 'fallback';
}

onMounted(render);
watch(() => [props.flowers, props.varieties], render, {deep: true});
watch(() => [props.packaging, props.ribbon], () => updateDecoration?.(), {deep: true});
onUnmounted(() => {
  renderRevision++;
  lifecycle.stop();
});
</script>

<template>
  <div class="preview">
    <canvas
      v-show="!fallback"
      ref="canvas"
      aria-label="Приблизительная трёхмерная модель букета"
    ></canvas>
    <div v-if="fallback" class="preview-fallback">
      <strong>Предварительный состав</strong>
      <div class="fallback-blooms" aria-hidden="true">
        <FlowerPortrait v-for="(flower, i) in fallbackFlowers" :key="i" :variety="flower.variety" :stage="flower.stage" :variant="flower.variant" class="fallback-flower" />
      </div>
      <p v-for="flower in flowers" :key="flower.variety_id">
        {{ varieties.find((v) => v.id === flower.variety_id)?.name || 'Пион' }}:
        {{ flower.quantity }} шт.
      </p>
      <p v-if="packaging">
        Упаковка: {{ packaging.name }}
        <span v-if="packaging.color_ref" class="material-swatch" :style="{backgroundColor: packaging.color_ref.hex_code}" aria-hidden="true"></span>
      </p>
      <p v-if="ribbon">
        Лента: {{ ribbon.name }}
        <span v-if="ribbon.color_ref" class="material-swatch" :style="{backgroundColor: ribbon.color_ref.hex_code}" aria-hidden="true"></span>
      </p>
    </div>
    <p>Предварительный вид. Цвет и раскрытие могут отличаться.</p>
    <p v-if="!fallback && canReset">
      <button type="button" class="link-button" @click="resetView">Сбросить вид</button>
    </p>
    <p v-if="flowers.reduce((n, f) => n + f.quantity, 0) > 51">
      Показана часть композиции; количество в заказе сохранится полностью.
    </p>
  </div>
</template>

<style scoped>
.fallback-flower { width: 52px; height: 52px; object-fit: contain; }
.material-swatch { display: inline-block; width: .9em; height: .9em; border: 1px solid var(--rule); border-radius: 50%; vertical-align: middle; }
</style>
