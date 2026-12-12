<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { request } from "../api.mjs";
import { russianDateToIso } from "../russian-date.mjs";
import {
  recommendationBouquet,
  recommendationDifferences,
} from "../recommendation.mjs";
import { validateBudget } from "../checkout.mjs";
import { safeStorage } from "../cart-storage.mjs";
import { saveDraft } from "../visual-ui.mjs";
import { useCart } from "../stores/cart";
import type { Bouquet, Flower, Material, Variety } from "../types";
import BouquetPreview from "../components/BouquetPreview.vue";
import FlowerPortrait from "../components/FlowerPortrait.vue";

interface CandidateFlower {
  variety_id: number;
  name?: string;
  stage: "BUD" | "OPEN";
  quantity: number;
  color?: string;
}

interface Candidate {
  title?: string;
  composition_type?: "MONO" | "MIX";
  variety_id: number;
  stage: "BUD" | "OPEN";
  quantity: number;
  price: string;
  color: string;
  flowers?: CandidateFlower[];
  quantity_difference?: number;
  price_difference?: string;
  date_difference_days?: number;
}

interface RecommendationResult {
  id: number;
  items: Candidate[];
  total: string | null;
  alternatives: Candidate[];
  status_reason?: string | null;
  message?: string | null;
  available_colors?: string[];
  suggested_stage?: "BUD" | "OPEN" | null;
  min_budget_required?: string | null;
}

const OCCASIONS = [
  "День рождения",
  "Свидание",
  "Подарок",
  "Для дома",
  "Другой повод",
];
const MOODS = [
  { value: "Нежное", hint: "Светлые и пастельные тона" },
  { value: "Яркое", hint: "Контрастные оттенки и миксы" },
  { value: "Спокойное", hint: "Сдержанные моно-композиции" },
];
const COLOR_PRESETS = [
  { label: "Любая (под настроение)", value: "Любая" },
  { label: "Белые и кремовые", value: "Белые и кремовые" },
  { label: "Розовые и пудровые", value: "Розовые и пудровые" },
  { label: "Красные и бордовые", value: "Красные и бордовые" },
  { label: "Жёлтые и коралловые", value: "Жёлтые и коралловые" },
];
const SIZE_PRESETS = [5, 9, 15, 25, 51];
const BUDGET_PRESETS = ["2000", "3500", "5000", "8000", "12000"];

function localTodayIso(): string {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

const router = useRouter();
const cart = useCart();
const storage = safeStorage(typeof window === "undefined" ? undefined : window);
const todayIso = localTodayIso();

const step = ref(0);
const occasion = ref("");
const mood = ref("");
const color = ref("Любая");
const size = ref(9);
const budget = ref("3500");
const packaging = ref<number | undefined>();
const desired_date = ref(todayIso.split("-").reverse().join("."));
const stage = ref<"BUD" | "OPEN">("OPEN");

const error = ref("");
const busy = ref(false);
const added = ref(false);
const selectedIndex = ref(0);
const result = ref<RecommendationResult | null>(null);
const materials = ref<Material[]>([]);
const varieties = ref<Variety[]>([]);

const packagingOptions = computed(() =>
  materials.value.filter((m) =>
    ["FILM", "PAPER"].includes(m.kind_code ?? m.kind),
  ),
);
const availableInCatalog = computed(() =>
  varieties.value.filter((v) => v.available > 0),
);
const availableColorsSummary = computed(() => {
  const seen = new Set<string>();
  for (const v of availableInCatalog.value) {
    if (v.color) seen.add(v.color);
  }
  return Array.from(seen);
});
const allCandidates = computed<Candidate[]>(() =>
  result.value ? [...result.value.items, ...result.value.alternatives] : [],
);
const activeCandidate = computed<Candidate | null>(
  () =>
    allCandidates.value[selectedIndex.value] || allCandidates.value[0] || null,
);
const activeFlowers = computed<Flower[]>(() => {
  const c = activeCandidate.value;
  if (!c) return [];
  if (Array.isArray(c.flowers) && c.flowers.length) {
    return c.flowers.map((f) => ({
      variety_id: f.variety_id,
      stage: f.stage || c.stage,
      quantity: f.quantity,
    }));
  }
  return [{ variety_id: c.variety_id, stage: c.stage, quantity: c.quantity }];
});
const selectedPackaging = computed(() =>
  materials.value.find((m) => m.id === packaging.value),
);

onMounted(async () => {
  try {
    [materials.value, varieties.value] = await Promise.all([
      request("/catalog/materials"),
      request("/catalog/varieties"),
    ]);
  } catch (e) {
    error.value = (e as Error).message;
  }
});

function next() {
  error.value = "";
  if (
    (step.value === 0 && !occasion.value) ||
    (step.value === 1 && !mood.value) ||
    (step.value === 2 && !color.value.trim()) ||
    (step.value === 3 && (!Number.isInteger(size.value) || size.value < 1)) ||
    (step.value === 4 && !validateBudget(String(budget.value)))
  ) {
    error.value = "Заполните поле, чтобы продолжить.";
    return;
  }
  step.value++;
}

async function submit() {
  error.value = "";
  added.value = false;
  const validDate = russianDateToIso(desired_date.value);
  if (!validDate) {
    error.value = "Укажите дату в формате ДД.ММ.ГГГГ.";
    return;
  }
  if (packaging.value && Number(selectedPackaging.value?.available || 0) <= 0) {
    result.value = {
      id: 0,
      items: [],
      alternatives: [],
      total: null,
      status_reason: "PACKAGING_OUT_OF_STOCK",
      message: "Выбранного оформления пока нет в наличии.",
    };
    return;
  }
  const term = color.value.toLowerCase();
  const colorWords = term.includes("бел")
    ? ["бел", "крем"]
    : term.includes("розов")
      ? ["розов", "пудр"]
      : term.includes("красн")
        ? ["красн", "бордо"]
        : term.includes("жёлт")
          ? ["жёлт", "желт", "коралл"]
          : [term];
  const tones =
    mood.value === "Яркое"
      ? /крас|малин|борд|желт|жёлт|корал/i
      : mood.value === "Спокойное"
        ? /бел|крем|блед/i
        : /роз|крем|бел/i;
  const preference = (v: Variety) =>
    Number(tones.test(v.color)) * 4 +
    Number(
      /Свидание|Подарок/.test(occasion.value) && /роз|крас/i.test(v.color),
    ) *
      2 +
    Number(occasion.value === "Для дома" && /бел|крем/i.test(v.color));
  const candidates = varieties.value
    .filter((v) => (v.availability?.[stage.value] || 0) >= size.value)
    .filter(
      (v) =>
        term === "любая" ||
        colorWords.some((word) => v.color.toLowerCase().includes(word)),
    )
    .sort((a, b) => preference(b) - preference(a))
    .map((v) => ({
      variety_id: v.id,
      stage: stage.value,
      quantity: size.value,
      color: v.color,
      title: v.nameRu || v.name,
      price: String(
        Number(v.price) * size.value +
          Number(selectedPackaging.value?.sale_price || 0) *
            Number(selectedPackaging.value?.per_bouquet || 1),
      ),
    }))
    .filter((v) => Number(v.price) <= Number(budget.value));
  result.value = {
    id: 0,
    items: candidates.slice(0, 1),
    alternatives: candidates.slice(1, 5),
    total: candidates[0]?.price || null,
    message:
      "По выбранным условиям букет не найден. Попробуйте изменить размер, бюджет или оттенок.",
  };
  selectedIndex.value = 0;
}

function add(item: Candidate) {
  cart.add(recommendationBouquet(item, packaging.value) as Bouquet);
  const date = russianDateToIso(desired_date.value);
  if (date) cart.setPreferredDate(date);
  added.value = true;
}

function openInConstructor(item: Candidate) {
  if (storage) {
    const flowers =
      Array.isArray(item.flowers) && item.flowers.length
        ? item.flowers.map((f) => ({
            variety_id: f.variety_id,
            stage: f.stage || item.stage,
            quantity: f.quantity,
          }))
        : [
            {
              variety_id: item.variety_id,
              stage: item.stage,
              quantity: item.quantity,
            },
          ];
    saveDraft(storage, { flowers, packaging: packaging.value });
  }
  router.push("/constructor");
}

function varietyById(id: number): Variety | undefined {
  return varieties.value.find((v) => v.id === id);
}

function formatMoney(value: string | number): string {
  const num = Number(value);
  return Number.isFinite(num)
    ? `${num.toFixed(2).replace(".", ",")} ₽`
    : `${value} ₽`;
}

function retryWithColor(nextColor: string) {
  color.value = nextColor;
  submit();
}

function retryWithStage(nextStage: "BUD" | "OPEN") {
  stage.value = nextStage;
  submit();
}

function retryWithoutPackaging() {
  packaging.value = undefined;
  submit();
}
</script>

<template>
  <div class="wrap section">
    <div class="page-head">
      <div>
        <h1>Подберём ваш букет</h1>
        <p>
          Ответьте на 6 вопросов — соберём композицию из пионов, доступных
          сейчас.
        </p>
      </div>
    </div>

    <div class="builder" :class="{ suggested: activeCandidate }">
      <form
        class="form-stack quiz-form"
        @submit.prevent="step < 5 ? next() : submit()"
      >
        <div class="quiz-steps" role="tablist" aria-label="Шаги подбора">
          <button
            v-for="idx in 6"
            :key="idx"
            type="button"
            class="quiz-step-pill"
            :class="{ active: step === idx - 1, done: step > idx - 1 }"
            :disabled="idx - 1 > step"
            @click="step = idx - 1"
          >
            {{ idx }}
          </button>
        </div>

        <p class="quiz-summary" v-if="occasion || mood">
          <span v-if="occasion">{{ occasion }}</span>
          <span v-if="mood"> · {{ mood }}</span>
          <span v-if="step > 2 && color"> · {{ color }}</span>
          <span v-if="step > 3"> · {{ size }} шт.</span>
          <span v-if="step > 4 && budget"> · до {{ budget }} ₽</span>
        </p>

        <div v-if="step === 0" class="quiz-block">
          <label>
            Повод
            <select v-model="occasion" required>
              <option value="">Выберите повод</option>
              <option v-for="o in OCCASIONS" :key="o" :value="o">
                {{ o }}
              </option>
            </select>
          </label>
          <div class="chip-grid">
            <button
              v-for="o in OCCASIONS"
              :key="o"
              type="button"
              class="chip"
              :class="{ selected: occasion === o }"
              @click="occasion = o"
            >
              {{ o }}
            </button>
          </div>
        </div>

        <div v-if="step === 1" class="quiz-block">
          <label>
            Настроение
            <select v-model="mood" required>
              <option value="">Выберите настроение</option>
              <option v-for="m in MOODS" :key="m.value" :value="m.value">
                {{ m.value }}
              </option>
            </select>
          </label>
          <div class="mood-list">
            <button
              v-for="m in MOODS"
              :key="m.value"
              type="button"
              class="chip-card"
              :class="{ selected: mood === m.value }"
              @click="mood = m.value"
            >
              <strong>{{ m.value }}</strong>
              <small>{{ m.hint }}</small>
            </button>
          </div>
        </div>

        <div v-if="step === 2" class="quiz-block">
          <div class="chip-grid">
            <button
              v-for="preset in COLOR_PRESETS"
              :key="preset.value"
              type="button"
              class="chip"
              :class="{ selected: color === preset.value }"
              @click="color = preset.value"
            >
              {{ preset.label }}
            </button>
          </div>
          <label>
            Или укажите конкретный оттенок
            <input
              v-model="color"
              required
              placeholder="Например: кремовый, розовый, бордовый"
            />
          </label>
          <p v-if="availableColorsSummary.length" class="quiz-hint">
            Сейчас на складе есть оттенки:
            {{ availableColorsSummary.join(", ") }}.
          </p>
        </div>

        <div v-if="step === 3" class="quiz-block">
          <label>
            Сколько стеблей
            <input
              v-model.number="size"
              type="number"
              min="1"
              max="10000"
              required
            />
          </label>
          <div class="chip-grid">
            <button
              v-for="n in SIZE_PRESETS"
              :key="n"
              type="button"
              class="chip"
              :class="{ selected: size === n }"
              @click="size = n"
            >
              {{ n }} шт.
            </button>
          </div>
        </div>

        <div v-if="step === 4" class="quiz-block">
          <label>
            Бюджет, ₽
            <input v-model="budget" type="number" min="1" step="1" required />
          </label>
          <div class="chip-grid">
            <button
              v-for="b in BUDGET_PRESETS"
              :key="b"
              type="button"
              class="chip"
              :class="{ selected: String(budget) === b }"
              @click="budget = b"
            >
              до {{ b }} ₽
            </button>
          </div>
        </div>

        <div v-if="step === 5" class="quiz-block">
          <label>
            Оформление
            <select v-model="packaging">
              <option :value="undefined">Без упаковки</option>
              <option v-for="m in packagingOptions" :key="m.id" :value="m.id">
                {{ m.name }} ({{ m.sale_price }} ₽/{{ m.unit }}){{
                  Number(m.available) <= 0 ? " — нет на складе" : ""
                }}
              </option>
            </select>
          </label>
          <label>
            Дата получения
            <input
              v-model="desired_date"
              type="text"
              inputmode="numeric"
              placeholder="ДД.ММ.ГГГГ"
              maxlength="10"
              required
            />
          </label>
          <label>
            Раскрытие бутонов
            <select v-model="stage">
              <option value="OPEN">Раскрытый (пышный цветок)</option>
              <option value="BUD">Бутон (дольше простоит)</option>
            </select>
          </label>
        </div>

        <p v-if="error" class="error" role="alert">{{ error }}</p>

        <div class="actions">
          <button
            v-if="step"
            type="button"
            class="button secondary"
            @click="step--"
          >
            Назад
          </button>
          <button class="button" :disabled="busy">
            {{ busy ? "Подбираем…" : step < 5 ? "Далее" : "Найти букет" }}
          </button>
        </div>
      </form>

      <div class="quiz-result">
        <div class="notice">
          <h2>Ваш вариант</h2>
          <p v-if="!result">
            Заполните 6 шагов — мы подберём букет из доступных сортов и покажем
            3D-превью.
          </p>

          <template v-else-if="!activeCandidate">
            <p class="quiz-empty-reason" role="status">
              {{
                result.message ||
                "На выбранную дату и параметры подходящих вариантов нет."
              }}
            </p>
            <div class="actions quiz-recovery">
              <button
                v-if="
                  result.status_reason === 'NO_STOCK_FOR_STAGE' &&
                  result.suggested_stage
                "
                type="button"
                class="button secondary"
                @click="retryWithStage(result.suggested_stage)"
              >
                Попробовать
                {{
                  result.suggested_stage === "BUD" ? "«Бутон»" : "«Раскрытый»"
                }}
              </button>
              <button
                v-if="result.status_reason === 'PACKAGING_OUT_OF_STOCK'"
                type="button"
                class="button secondary"
                @click="retryWithoutPackaging"
              >
                Подобрать без упаковки
              </button>
              <button
                v-if="
                  result.status_reason === 'NO_MATCHING_COLOR' &&
                  result.available_colors?.length
                "
                v-for="availCol in result.available_colors.slice(0, 4)"
                :key="availCol"
                type="button"
                class="chip"
                @click="retryWithColor(availCol)"
              >
                Подобрать: {{ availCol }}
              </button>
            </div>
          </template>

          <template v-else>
            <BouquetPreview
              :flowers="activeFlowers"
              :varieties="varieties"
              :packaging="selectedPackaging"
            />

            <div class="quiz-chosen">
              <h3>
                {{
                  activeCandidate.title ||
                  varietyById(activeCandidate.variety_id)?.name ||
                  "Пионы"
                }}
              </h3>
              <p class="quiz-hint">
                Стоимость и наличие будут проверены при оформлении заказа.
              </p>
              <p class="quiz-meta">
                <strong>{{ activeCandidate.quantity }} шт.</strong> ·
                {{ activeCandidate.color }} ·
                <strong>{{ formatMoney(activeCandidate.price) }}</strong>
              </p>

              <ul class="quiz-composition">
                <li
                  v-for="fl in activeFlowers"
                  :key="`${fl.variety_id}-${fl.stage}`"
                >
                  <FlowerPortrait
                    v-if="varietyById(fl.variety_id)"
                    :variety="varietyById(fl.variety_id)!"
                    :stage="fl.stage"
                    class="quiz-portrait"
                  />
                  <div>
                    <strong>{{
                      varietyById(fl.variety_id)?.nameRu ||
                      varietyById(fl.variety_id)?.name ||
                      "Пион"
                    }}</strong>
                    <small>
                      {{ fl.quantity }} шт. ·
                      {{ fl.stage === "BUD" ? "бутон" : "раскрытый" }}
                    </small>
                  </div>
                </li>
              </ul>

              <p
                v-for="difference in recommendationDifferences(activeCandidate)"
                :key="difference"
                class="quiz-diff"
              >
                {{ difference }}
              </p>

              <div class="actions">
                <button
                  type="button"
                  class="button"
                  @click="add(activeCandidate)"
                >
                  Добавить в корзину
                </button>
                <button
                  type="button"
                  class="button secondary"
                  @click="openInConstructor(activeCandidate)"
                >
                  Доработать в 3D
                </button>
              </div>
              <p v-if="added" role="status">
                Букет добавлен.
                <RouterLink to="/cart">Перейти в корзину</RouterLink>
              </p>
            </div>

            <div v-if="allCandidates.length > 1" class="quiz-alternatives">
              <h3>Другие варианты</h3>
              <button
                v-for="(item, idx) in allCandidates"
                :key="idx"
                type="button"
                class="quiz-alt-card"
                :class="{ selected: idx === selectedIndex }"
                @click="
                  selectedIndex = idx;
                  added = false;
                "
              >
                <strong>{{
                  item.title || varietyById(item.variety_id)?.name || "Вариант"
                }}</strong>
                <span
                  >{{ item.quantity }} шт. · {{ formatMoney(item.price) }}</span
                >
              </button>
            </div>
          </template>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
@media (min-width: 950px) {
  .builder.suggested {
    grid-template-columns: minmax(310px, 0.72fr) minmax(560px, 1.28fr);
  }
  .suggested .quiz-result > .notice {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(225px, 1fr);
    gap: 14px;
    align-items: start;
  }
  .suggested .quiz-result h2,
  .suggested .quiz-alternatives {
    grid-column: 1/-1;
  }
  .suggested .quiz-result .quiz-chosen {
    margin: 0;
    padding: 0;
  }
  .suggested .quiz-chosen .actions {
    display: grid;
    gap: 8px;
  }
}

.quiz-form {
  align-content: start;
}
.quiz-steps {
  display: flex;
  gap: 8px;
}
.quiz-step-pill {
  width: 36px;
  height: 36px;
  border-radius: 999px;
  border: 1px solid var(--rule);
  background: var(--surface);
  color: var(--ink);
  font-weight: 600;
}
.quiz-step-pill.active {
  background: var(--rose);
  border-color: var(--rose);
  color: var(--white);
}
.quiz-step-pill.done {
  background: var(--rose-soft);
  border-color: var(--rose);
}
.quiz-step-pill:disabled {
  opacity: 0.45;
  cursor: default;
}
.quiz-summary {
  margin: 0;
  font-size: 13px;
  color: var(--muted);
}
.quiz-block {
  display: grid;
  gap: 14px;
}
.chip-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.chip {
  padding: 8px 14px;
  border-radius: 999px;
  border: 1px solid var(--rule);
  background: var(--surface);
  color: var(--ink);
  font-size: 14px;
}
.chip.selected {
  background: var(--rose-soft);
  border-color: var(--rose);
  font-weight: 600;
}
.mood-list {
  display: grid;
  gap: 10px;
}
.chip-card {
  display: grid;
  gap: 2px;
  text-align: left;
  padding: 12px 16px;
  border-radius: 12px;
  border: 1px solid var(--rule);
  background: var(--surface);
  color: var(--ink);
}
.chip-card small {
  color: var(--muted);
  font-size: 13px;
}
.chip-card.selected {
  background: var(--rose-soft);
  border-color: var(--rose);
}
.quiz-hint {
  margin: 0;
  font-size: 13px;
  color: var(--muted);
}
.quiz-chosen {
  margin-top: 16px;
  display: grid;
  gap: 12px;
}
.quiz-chosen h3 {
  margin: 0;
}
.quiz-meta {
  margin: 0;
}
.quiz-composition {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 8px;
}
.quiz-composition li {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: 10px;
}
.quiz-composition li div {
  display: grid;
}
.quiz-composition li small {
  color: var(--muted);
  font-size: 13px;
}
.quiz-portrait {
  width: 44px;
  height: 44px;
  object-fit: contain;
  flex: none;
}
.quiz-diff {
  margin: 0;
  font-size: 13px;
  color: var(--muted);
}
.quiz-alternatives {
  margin-top: 20px;
  display: grid;
  gap: 8px;
}
.quiz-alternatives h3 {
  margin: 0 0 4px;
  font-size: 16px;
}
.quiz-alt-card {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border-radius: 10px;
  border: 1px solid var(--rule);
  background: var(--surface);
  color: var(--ink);
  text-align: left;
}
.quiz-alt-card.selected {
  background: var(--rose-soft);
  border-color: var(--rose);
}
.quiz-empty-reason {
  color: var(--ink);
  font-weight: 500;
}
.quiz-recovery {
  margin-top: 12px;
}
</style>
