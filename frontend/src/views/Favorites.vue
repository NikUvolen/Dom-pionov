<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import VarietyCard from '../components/VarietyCard.vue';
import { request } from '../api.mjs';
import { russianDateToIso } from '../russian-date.mjs';
import { useCart } from '../stores/cart';
import { useFavorites } from '../stores/favorites';
import type { Variety } from '../types';

const varieties = ref<Variety[]>([]);
const loading = ref(true);
const error = ref('');
const added = ref('');
const desiredDate = ref('');
const dateText = ref('');
watch(dateText, value => { desiredDate.value = russianDateToIso(value); });

const cart = useCart();
const favorites = useFavorites();

const favoriteVarieties = computed(() =>
  varieties.value.filter((v) => favorites.has(v.id)),
);

let requestVersion = 0;
async function loadVarieties() {
  const version = ++requestVersion;
  loading.value = true;
  error.value = '';
  try {
    const query = desiredDate.value
      ? `?desired_date=${encodeURIComponent(desiredDate.value)}`
      : '';
    const result = await request(`/catalog/varieties${query}`);
    if (version === requestVersion) varieties.value = result;
  } catch (e) {
    if (version === requestVersion) error.value = (e as Error).message;
  } finally {
    if (version === requestVersion) loading.value = false;
  }
}

onMounted(loadVarieties);
watch(desiredDate, loadVarieties);

async function toggleFavorite(id: number) {
  try {
    await favorites.toggle(id);
  } catch {
    /* Error message is exposed on favorites.error. */
  }
}

function addToCart(payload: { variety: Variety; stage: 'BUD' | 'OPEN'; quantity: number }) {
  cart.add({
    kind: 'STEMS',
    source: 'CATALOG',
    flowers: [
      {
        variety_id: payload.variety.id,
        stage: payload.stage,
        quantity: payload.quantity,
      },
    ],
  });
  if (desiredDate.value) {
    cart.setPreferredDate(desiredDate.value);
  }
  added.value = `${payload.variety.nameRu || payload.variety.name} (${payload.quantity} шт.) добавлен в корзину.`;
}
</script>

<template>
  <div class="wrap section">
    <div class="page-head">
      <div>
        <h1>Избранные сорта</h1>
        <p>Сохранённые пионы для быстрого заказа и сборки букета.</p>
      </div>
      <div class="actions">
        <RouterLink class="button secondary" to="/catalog">В каталог</RouterLink>
        <RouterLink class="button secondary" to="/constructor">Собрать букет</RouterLink>
      </div>
    </div>

    <div class="filter-row">
      <label class="date-filter">
        Дата получения
        <input v-model="dateText" type="text" inputmode="numeric" placeholder="ДД.ММ.ГГГГ" maxlength="10" />
      </label>
      <button
        v-if="desiredDate"
        type="button"
        class="link-button"
        @click="dateText = ''"
      >
        Сбросить дату
      </button>
    </div>

    <p v-if="favorites.error" class="error" role="alert">{{ favorites.error }}</p>
    <p v-if="added" role="status" class="status-banner">
      {{ added }} <RouterLink to="/cart">Перейти в корзину</RouterLink>
    </p>

    <p v-if="loading" role="status">Загружаем избранные сорта…</p>
    <p v-else-if="error" class="error" role="alert">{{ error }}</p>
    <div v-else-if="!favoriteVarieties.length" class="empty">
      <p>В избранном пока нет сортов.</p>
      <RouterLink class="button" to="/catalog">Перейти в каталог</RouterLink>
    </div>
    <div v-else class="product-grid variety-grid">
      <VarietyCard
        v-for="v in favoriteVarieties"
        :key="v.id"
        :variety="v"
        :is-favorite="favorites.has(v.id)"
        @toggle-favorite="toggleFavorite"
        @add-to-cart="addToCart"
      />
    </div>
  </div>
</template>
