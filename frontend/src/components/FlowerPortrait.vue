<script setup lang="ts">
import {computed, ref, watch} from 'vue';
import {flowerVisualSource, flowerSvgDataUri} from '../flower-visuals.mjs';
import type {Variety} from '../types';

const props = withDefaults(defineProps<{variety: Variety; stage?: 'BUD'|'OPEN'; variant?: number}>(), {stage: 'OPEN', variant: 0});
const failed = ref(false);
watch(() => [props.variety, props.stage, props.variant], () => { failed.value = false; }, {deep: true});
const src = computed(() => {
  const profile = props.variety.visualProfile;
  const key = props.variety.visualProfileId || profile?.id || `unprofiled-${props.variety.id}`;
  const seed = Number(profile?.visualVariants?.[Math.abs(Math.trunc(props.variant)) % 3]?.seed) || Math.abs(Math.trunc(props.variant)) + 1;
  const resolved = profile || {id: key, primaryColor: '#e5c4ca', secondaryColors: ['#f4e3e5']};
  return failed.value ? flowerSvgDataUri(resolved, {stage: props.stage, seed}) : flowerVisualSource(resolved, {stage: props.stage, seed});
});
</script>

<template>
  <img :src="src" :alt="`${variety.nameRu || variety.name}, ${stage === 'BUD' ? 'бутон' : 'раскрытый цветок'}`" title="Визуализация сорта" loading="lazy" @error="failed = true">
</template>
