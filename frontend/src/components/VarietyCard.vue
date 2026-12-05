<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import FlowerPortrait from './FlowerPortrait.vue';
import {
  availabilityLabel,
  categoryLabel,
  confirmedOriginalName,
  stageAvailabilityFor,
} from '../visual-ui.mjs';
import type { Variety } from '../types';

const props = defineProps<{
  variety: Variety;
  isFavorite: boolean;
  favoriteBusy?: boolean;
}>();

const emit = defineEmits<{
  toggleFavorite: [varietyId: number];
  addToCart: [payload: { variety: Variety; stage: 'BUD' | 'OPEN'; quantity: number }];
}>();

function initialStage(v: Variety): 'BUD' | 'OPEN' {
  const bud = stageAvailabilityFor(v, 'BUD');
  const open = stageAvailabilityFor(v, 'OPEN');
  if (bud.status !== 'UNAVAILABLE') return 'BUD';
  if (open.status !== 'UNAVAILABLE') return 'OPEN';
  return 'OPEN';
}

const stage = ref<'BUD' | 'OPEN'>(initialStage(props.variety));
const quantity = ref(1);

const colorGroup = computed(() =>
  props.variety.visualProfile?.category
    ? categoryLabel(props.variety.visualProfile.category)
    : props.variety.color,
);

const russianName = computed(() => props.variety.nameRu || props.variety.name);
const originalName = computed(() => confirmedOriginalName(props.variety));
const stageInfo = computed(() => stageAvailabilityFor(props.variety, stage.value));
const canOrder = computed(() => stageInfo.value.status !== 'UNAVAILABLE');
const maxQuantity = computed(() => {
  const limit = stageInfo.value.stock + stageInfo.value.preorder;
  return limit > 0 ? limit : 0;
});

watch([stage, () => props.variety.stage_availability, () => props.variety.available], () => {
  if (maxQuantity.value > 0 && quantity.value > maxQuantity.value) {
    quantity.value = maxQuantity.value;
  } else if (quantity.value < 1) {
    quantity.value = 1;
  }
});

const unitPrice = computed(() => {
  const n = Number(props.variety.price);
  return Number.isFinite(n) ? n : 0;
});

const totalPrice = computed(() => unitPrice.value * quantity.value);

function formatPrice(value: number): string {
  const hasDecimals = Math.round(value * 100) % 100 !== 0;
  return new Intl.NumberFormat('ru-RU', {
    minimumFractionDigits: hasDecimals ? 2 : 0,
    maximumFractionDigits: 2,
  }).format(value);
}

function decrease() {
  if (quantity.value > 1) quantity.value -= 1;
}

function increase() {
  if (!canOrder.value) return;
  if (maxQuantity.value > 0 && quantity.value >= maxQuantity.value) return;
  quantity.value += 1;
}

function submit() {
  if (!canOrder.value) return;
  emit('addToCart', {
    variety: props.variety,
    stage: stage.value,
    quantity: quantity.value,
  });
}
</script>

<template>
  <article class="product variety-card">
    <div class="variety-showcase">
      <div class="variety-top">
        <span class="variety-group">{{ colorGroup }}</span>
        <button
          type="button"
          class="fav-heart-btn"
          :class="{ active: isFavorite }"
          :disabled="favoriteBusy"
          :aria-pressed="isFavorite"
          :aria-label="isFavorite ? `Убрать ${russianName} из избранного` : `Добавить ${russianName} в избранное`"
          @click="emit('toggleFavorite', variety.id)"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path
              d="M12 20.5s-7.5-4.7-9.6-9.1C.8 8.1 2.6 4.5 6.3 4.5c2.1 0 4 1.1 5.7 3 1.7-1.9 3.6-3 5.7-3 3.7 0 5.5 3.6 3.9 6.9-2.1 4.4-9.6 9.1-9.6 9.1Z"
              stroke="currentColor"
              stroke-width="1.6"
              stroke-linecap="round"
              stroke-linejoin="round"
              :fill="isFavorite ? 'currentColor' : 'none'"
            />
          </svg>
        </button>
      </div>

      <div class="variety-media">
        <Transition name="bloom-fade">
          <FlowerPortrait
            :key="`${variety.id}-${stage}`"
            :variety="variety"
            :stage="stage"
            class="variety-portrait"
          />
        </Transition>
      </div>
    </div>

    <div class="stage-tabs" role="tablist" :aria-label="`Стадия раскрытия: ${russianName}`">
      <button
        type="button"
        role="tab"
        class="stage-tab"
        :aria-selected="stage === 'BUD'"
        :class="{ active: stage === 'BUD' }"
        @click="stage = 'BUD'"
      >
        Бутон
      </button>
      <button
        type="button"
        role="tab"
        class="stage-tab"
        :aria-selected="stage === 'OPEN'"
        :class="{ active: stage === 'OPEN' }"
        @click="stage = 'OPEN'"
      >
        Раскрытый цветок
      </button>
    </div>

    <div class="variety-body">
      <div class="variety-heading">
        <h2>{{ russianName }}</h2>
        <p v-if="originalName" class="variety-latin">{{ originalName }}</p>
      </div>

      <p v-if="variety.description" class="variety-description">{{ variety.description }}</p>

      <div class="variety-footer">
        <p
          class="variety-availability"
          :class="{
            'is-in-stock': stageInfo.status === 'IN_STOCK',
            'is-preorder': stageInfo.status === 'PREORDER',
            'is-unavailable': stageInfo.status === 'UNAVAILABLE',
          }"
        >
          {{ availabilityLabel(stageInfo) }}
        </p>

        <div class="variety-price-row">
          <strong class="variety-unit-price">{{ formatPrice(unitPrice) }} ₽ / стебель</strong>
        </div>

        <div class="variety-actions">
          <div class="qty-stepper" aria-label="Количество стеблей">
            <button
              type="button"
              class="qty-btn"
              aria-label="Уменьшить количество"
              :disabled="!canOrder || quantity <= 1"
              @click="decrease"
            >
              −
            </button>
            <span class="qty-value">{{ quantity }} шт.</span>
            <button
              type="button"
              class="qty-btn"
              aria-label="Увеличить количество"
              :disabled="!canOrder || (maxQuantity > 0 && quantity >= maxQuantity)"
              @click="increase"
            >
              +
            </button>
          </div>

          <button
            type="button"
            class="button variety-add-btn"
            :disabled="!canOrder"
            @click="submit"
          >
            В корзину · {{ formatPrice(totalPrice) }} ₽
          </button>
        </div>
      </div>
    </div>
  </article>
</template>
