<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import VarietyCard from "../components/VarietyCard.vue";
import { categoryLabel, localTodayIso, matchesVariety } from "../visual-ui.mjs";
import { request } from "../api.mjs";
import { russianDateToIso } from "../russian-date.mjs";
import { useCart } from "../stores/cart";
import { useFavorites } from "../stores/favorites";
import type { Bouquet, Variety } from "../types";

const varieties = ref<Variety[]>([]);
const bouquets = ref<
  {
    id: number;
    name: string;
    price: string;
    photo_url: string | null;
    description: string;
    flowers: Bouquet["flowers"];
  }[]
>([]);
const error = ref("");
const loading = ref(true);
const bouquetLoading = ref(true);
const bouquetError = ref("");
const search = ref("");
const color = ref("");
const available = ref(false);
const desiredDate = ref("");
const tab = ref<"flowers" | "bouquets">("flowers");
const category = ref("");
const added = ref("");
const dateText = ref("");
watch(dateText, (value) => {
  desiredDate.value = russianDateToIso(value);
});

const cart = useCart();
const favorites = useFavorites();

async function toggleFavorite(id: number) {
  try {
    await favorites.toggle(id);
  } catch {
    /* Error message is stored in favorites.error. */
  }
}

const filtered = computed(() =>
  varieties.value.filter(
    (v) =>
      matchesVariety(v, search.value) &&
      (!category.value || v.visualProfile?.category === category.value) &&
      (!color.value || v.color === color.value) &&
      (!available.value || v.available > 0),
  ),
);

const colors = computed(() => [
  ...new Set(varieties.value.map((v) => v.color).filter(Boolean)),
]);

let requestVersion = 0;
async function loadVarieties() {
  const version = ++requestVersion;
  loading.value = true;
  error.value = "";
  const query = desiredDate.value
    ? `?desired_date=${encodeURIComponent(desiredDate.value)}`
    : "";
  try {
    const result = await request(`/catalog/varieties${query}`);
    if (version === requestVersion) varieties.value = result;
  } catch (e) {
    if (version === requestVersion) error.value = (e as Error).message;
  } finally {
    if (version === requestVersion) loading.value = false;
  }
}

onMounted(() => {
  void loadVarieties();
  void request("/catalog/bouquets")
    .then((rows) => {
      bouquets.value = rows;
    })
    .catch((e) => {
      bouquetError.value = (e as Error).message;
    })
    .finally(() => {
      bouquetLoading.value = false;
    });
});

watch(desiredDate, loadVarieties, { flush: "sync" });

function addVariety(payload: {
  variety: Variety;
  stage: "BUD" | "OPEN";
  quantity: number;
}) {
  if (loading.value || error.value) return;
  cart.add({
    kind: "STEMS",
    source: "CATALOG",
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
        <h1>Каталог пионов</h1>
        <p>Выберите сорта или готовую композицию.</p>
      </div>
      <RouterLink class="button secondary" to="/constructor"
        >Собрать букет</RouterLink
      >
    </div>

    <div class="tabs">
      <button
        type="button"
        :class="{ active: tab === 'flowers' }"
        @click="tab = 'flowers'"
      >
        Пионы
      </button>
      <button
        type="button"
        :class="{ active: tab === 'bouquets' }"
        @click="tab = 'bouquets'"
      >
        Готовые букеты
      </button>
    </div>

    <div v-if="tab === 'flowers'">
      <p v-if="favorites.error" class="error" role="alert">
        {{ favorites.error }}
      </p>
      <p v-if="added" role="status" class="status-banner">
        {{ added }} <RouterLink to="/cart">Перейти в корзину</RouterLink>
      </p>

      <div class="filter-row">
        <label>
          Поиск
          <input v-model="search" type="search" placeholder="Название сорта" />
        </label>
        <label>
          Группа
          <select v-model="category">
            <option value="">Все группы</option>
            <option
              v-for="group in ['LIGHT', 'PINK', 'RED', 'OTHER']"
              :key="group"
              :value="group"
            >
              {{ categoryLabel(group) }}
            </option>
          </select>
        </label>
        <label>
          Цвет
          <select v-model="color">
            <option value="">Все цвета</option>
            <option v-for="c in colors" :key="c" :value="c">{{ c }}</option>
          </select>
        </label>
        <label class="date-filter">
          Желаемая дата получения
          <input
            v-model="dateText"
            type="text"
            inputmode="numeric"
            placeholder="ДД.ММ.ГГГГ"
            maxlength="10"
          />
        </label>
        <label class="check">
          <input v-model="available" type="checkbox" />
          Только в наличии
        </label>
      </div>

      <p v-if="loading" role="status">Загружаем каталог…</p>
      <p v-else-if="error" class="error" role="alert">{{ error }}</p>
      <p v-else-if="!filtered.length" class="empty">
        Подходящих сортов пока нет.
      </p>
      <div v-else class="product-grid variety-grid">
        <VarietyCard
          v-for="v in filtered"
          :key="v.id"
          :variety="v"
          :is-favorite="favorites.has(v.id)"
          @toggle-favorite="toggleFavorite"
          @add-to-cart="addVariety"
        />
      </div>
    </div>

    <div v-else>
      <p v-if="bouquetLoading" role="status">Загружаем букеты…</p>
      <p v-else-if="bouquetError" class="error" role="alert">
        {{ bouquetError }}
      </p>
      <p v-else-if="!bouquets.length" class="empty">
        Готовых букетов пока нет.
      </p>
      <div v-else class="product-grid">
        <article v-for="b in bouquets" :key="b.id" class="product">
          <img v-if="b.photo_url" :src="b.photo_url" :alt="b.name" />
          <div v-else class="photo-empty">Фото пока нет</div>
          <div class="product-content">
            <h2>{{ b.name }}</h2>
            <p>{{ b.description }}</p>
            <div class="product-bottom">
              <strong>{{ b.price }} ₽</strong>
              <button
                type="button"
                class="button"
                @click="
                  cart.add({
                    kind: 'READY',
                    source: 'CATALOG',
                    template_id: b.id,
                    flowers: b.flowers,
                  })
                "
              >
                В корзину
              </button>
            </div>
          </div>
        </article>
      </div>
    </div>
  </div>
</template>
